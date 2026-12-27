"""Run one queue through one traffic list and record what happened."""

import time
from collections import Counter, deque
from dataclasses import dataclass, field

from stability import gate, slow_loop
from stability.fast_loop import choose_level, safe_drain
from stability.policy import Limits, Policy
from stability.queue_model import next_backlog

SLOW_LOOP_EVERY = 200  # steps: 30 seconds of 150 ms steps


@dataclass
class Result:
    backlogs: list[int] = field(default_factory=list)
    drains: list[int] = field(default_factory=list)
    delays: Counter = field(default_factory=Counter)  # steps waited -> packets
    offered: int = 0
    limiter_drops: int = 0
    violations: int = 0
    decisions: list[gate.Decision] = field(default_factory=list)
    gate_seconds: float = 0.0


def run(offered_traffic: list[int], policy: Policy, rule, limits: Limits,
        use_slow_loop: bool) -> Result:
    result = Result()
    backlog = 0
    waiting = deque()  # [arrival step, packets], oldest first
    recent = deque(maxlen=SLOW_LOOP_EVERY)

    for step, offered in enumerate(offered_traffic):
        if use_slow_loop and step > 0 and step % SLOW_LOOP_EVERY == 0:
            proposal = slow_loop.propose(list(recent))
            started = time.perf_counter()
            decision = gate.review(proposal, policy, backlog, list(recent), rule, limits)
            result.gate_seconds += time.perf_counter() - started
            result.decisions.append(decision)
            policy = decision.policy

        # 1. choose the drain, 2. packets leave, 3. packets arrive
        wanted = choose_level(backlog, policy)
        drain = safe_drain(wanted, backlog, policy, rule, limits)
        record_departures(waiting, drain, step, result.delays)
        arrivals = min(offered, limits.a_max)  # the upstream limiter
        backlog = next_backlog(backlog, drain, arrivals)
        waiting.append([step, arrivals])

        recent.append(arrivals)
        result.backlogs.append(backlog)
        result.drains.append(drain)
        result.offered += offered
        result.limiter_drops += offered - arrivals
        result.violations += backlog > policy.Q
    return result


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
