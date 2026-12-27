"""The safety gate: a fixed series of checks, with no AI.

A proposal replaces the current policy only if every check passes. Otherwise
the current policy stays in force and the reason is reported.
"""

from dataclasses import dataclass

from pydantic import ValidationError

from stability.fast_loop import safe_drain
from stability.policy import Limits, Policy, Proposal
from stability.queue_model import next_backlog


@dataclass(frozen=True)
class Decision:
    accepted: bool
    policy: Policy  # the policy in force after the decision
    reason: str


def review(proposal_json: str, current: Policy, backlog: int,
           recent_arrivals: list[int], rule, limits: Limits) -> Decision:
    """Must run between two steps, so that `backlog` is still true on commit."""

    def reject(reason: str) -> Decision:
        return Decision(False, current, reason)

    # 1. Is it well formed?
    try:
        proposal = Proposal.model_validate_json(proposal_json)
    except ValidationError:
        return reject("malformed proposal")
    changes = proposal.proposed_changes.model_dump(exclude_none=True)
    new = current.model_copy(update=changes)

    # 2. Does it obey the safety rule?
    problem = rule.policy_problem(new, limits)
    if problem:
        return reject(problem)

    # 3. Is the backlog that exists right now low enough for the new policy?
    if backlog > rule.highest_start(new):
        return reject("the current backlog is too high for the proposed Q")

    # 4. Would it have coped with recent traffic, draining as little as allowed?
    #    The proof covers this whenever arrivals respect a_max, so a failure
    #    here means the upstream limiter is not doing its job.
    replayed = backlog
    for arrivals in recent_arrivals:
        drain = safe_drain(0, replayed, new, rule, limits)
        replayed = next_backlog(replayed, drain, arrivals)
        if replayed > new.Q:
            return reject("replay of recent traffic exceeded Q")

    return Decision(True, new, "accepted")
