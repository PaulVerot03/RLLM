"""Run one queue through one traffic list and record what happened."""

import math
import time
from collections import Counter, deque
from dataclasses import dataclass, field

from stability import gate
from stability.costs import price_at
from stability.fast_loop import Observation, drain_levels, safe_drain, scripted_agent
from stability.policy import Limits, Policy
from stability.queue_model import next_backlog
from stability.slow_loop import Answer, Telemetry

STEP_SECONDS = 0.15
SLOW_LOOP_EVERY = 200  # steps: 30 seconds


@dataclass
class Result:
    backlogs: list[int] = field(default_factory=list)
    drains: list[int] = field(default_factory=list)
    delays: Counter = field(default_factory=Counter)  # steps waited -> packets
    offered: int = 0
    limiter_drops: int = 0
    violations: int = 0
    corrections: int = 0  # steps where the safety floor raised the agent's choice
    answers: list[Answer] = field(default_factory=list)
    decisions: list[gate.Decision] = field(default_factory=list)  # one per answer
    gate_seconds: float = 0.0


def run(offered_traffic: list[int], policy: Policy, rule, limits: Limits,
        slow_loop=None, agent=scripted_agent) -> Result:
    """`slow_loop` is a function from Telemetry to Answer, or None to keep `policy`.
    `agent` is the fast loop: a function from Observation and Policy to a level."""
    result = Result()
    backlog, arrivals, drain = 0, 0, policy.s_min
    waiting = deque()  # [arrival step, packets], oldest first
    recent_arrivals = deque(maxlen=SLOW_LOOP_EVERY)
    recent_backlogs = deque(maxlen=SLOW_LOOP_EVERY)
    answer, due = None, None  # an answer takes effect only once it has arrived
    last_outcome = "none yet"

    for step, offered in enumerate(offered_traffic):
        if slow_loop and step > 0 and step % SLOW_LOOP_EVERY == 0:
            answer = slow_loop(Telemetry(
                list(recent_arrivals), list(recent_backlogs), policy, limits,
                rule.explanation.format(a_max=limits.a_max), last_outcome, rule.lowest_s_min))
            result.answers.append(answer)
            # An answer slower than one slow-loop period is dropped as late.
            due = step + min(math.ceil(answer.seconds / STEP_SECONDS), SLOW_LOOP_EVERY - 1)
        if step == due:
            started = time.perf_counter()
            decision = decide(answer, policy, backlog, list(recent_arrivals), rule, limits)
            result.gate_seconds += time.perf_counter() - started
            result.decisions.append(decision)
            policy = decision.policy
            last_outcome = decision.reason

        # 1. choose the drain, 2. packets leave, 3. packets arrive
        wanted = agent(Observation(backlog, arrivals, drain, price_at(step)), policy)
        drain = safe_drain(wanted, backlog, policy, rule, limits)
        result.corrections += drain != drain_levels(policy)[wanted]
        record_departures(waiting, drain, step, result.delays)
        arrivals = min(offered, limits.a_max)  # the upstream limiter
        backlog = next_backlog(backlog, drain, arrivals)
        waiting.append([step, arrivals])

        recent_arrivals.append(arrivals)
        recent_backlogs.append(backlog)
        result.backlogs.append(backlog)
        result.drains.append(drain)
        result.offered += offered
        result.limiter_drops += offered - arrivals
        result.violations += backlog > policy.Q
    return result


def decide(answer: Answer, policy: Policy, backlog: int,
           recent_arrivals: list[int], rule, limits: Limits) -> gate.Decision:
    """No answer or a late one keeps the policy. The gate judges everything else."""
    if answer.text is None:
        return gate.Decision(False, policy, "no answer")
    if answer.seconds >= SLOW_LOOP_EVERY * STEP_SECONDS:
        return gate.Decision(False, policy, "late answer")
    return gate.review(answer.text, policy, backlog, recent_arrivals, rule, limits)


def record_departures(waiting: deque, drain: int, step: int, delays: Counter) -> None:
    """Remove `drain` packets, oldest first, and note how long each waited."""
    while drain > 0 and waiting:
        arrived, packets = waiting[0]
        leaving = min(drain, packets)
        delays[step - arrived] += leaving
        drain -= leaving
        if leaving == packets:
            waiting.popleft()
        else:
            waiting[0][1] -= leaving
