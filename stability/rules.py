"""The two safety rules, behind one interface.

Each rule answers two questions:
  policy_problem(policy, limits)  Why is this policy unsafe? None if it is safe.
  floor(backlog, policy, limits)  What is the least we must drain right now?

docs/proof.md proves that both keep the backlog at or below Q.
"""

from stability.policy import Limits, Policy


def shared_problem(policy: Policy, limits: Limits) -> str | None:
    """Conditions that both rules need."""
    if not 1 <= policy.s_min <= policy.s_max:
        return "need 1 <= s_min <= s_max"
    if policy.s_max > limits.link_share:
        return "s_max is above this queue's share of the link"
    if policy.Q < limits.a_max:
        return "Q is below a_max: one burst could overflow an empty queue"
    if policy.Q > limits.buffer_max:
        return "Q is above the physical buffer"
    return None


class OriginalRule:
    """Always drain at least the worst burst."""

    name = "original"
    explanation = "s_min must be at least a_max, which is {a_max}"

    def policy_problem(self, policy: Policy, limits: Limits) -> str | None:
        if policy.s_min < limits.a_max:
            return "s_min is below a_max"
        return shared_problem(policy, limits)

    def floor(self, backlog: int, policy: Policy, limits: Limits) -> int:
        return policy.s_min


class BacklogRule:
    """Drain just enough that the worst burst would still fit under Q."""

    name = "backlog"
    explanation = "s_max must be at least a_max, which is {a_max}"

    def policy_problem(self, policy: Policy, limits: Limits) -> str | None:
        if policy.s_max < limits.a_max:
            return "s_max is below a_max: a full queue could not be kept under Q"
        return shared_problem(policy, limits)

    def floor(self, backlog: int, policy: Policy, limits: Limits) -> int:
        return max(policy.s_min, backlog + limits.a_max - policy.Q)
