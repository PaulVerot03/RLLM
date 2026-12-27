"""The safety rules, behind one interface.

Each rule answers three questions:
  policy_problem(policy, limits)  Why is this policy unsafe? None if it is safe.
  floor(backlog, policy, limits)  What is the least we must drain right now?
  highest_start(policy)           From how high a backlog may this policy take over?

docs/proof.md proves that each keeps the backlog at or below Q: the first two on the
ideal model, the third on a real network whose timing stays within its budgets.
"""

from stability.margins import DRAIN_MARGIN, LOWEST_S_MIN, PEAK_MARGIN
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
    lowest_s_min = 1
    explanation = "s_min must be at least a_max, which is {a_max}"

    def policy_problem(self, policy: Policy, limits: Limits) -> str | None:
        if policy.s_min < limits.a_max:
            return "s_min is below a_max"
        return shared_problem(policy, limits)

    def floor(self, backlog: int, policy: Policy, limits: Limits) -> int:
        return policy.s_min

    def highest_start(self, policy: Policy) -> int:
        return policy.Q


class BacklogRule:
    """Drain just enough that the worst burst would still fit under Q."""

    name = "backlog"
    lowest_s_min = 1
    explanation = "s_max must be at least a_max, which is {a_max}"

    def policy_problem(self, policy: Policy, limits: Limits) -> str | None:
        if policy.s_max < limits.a_max:
            return "s_max is below a_max: a full queue could not be kept under Q"
        return shared_problem(policy, limits)

    def floor(self, backlog: int, policy: Policy, limits: Limits) -> int:
        return max(policy.s_min, backlog + limits.a_max - policy.Q)

    def highest_start(self, policy: Policy) -> int:
        return policy.Q


class NetworkRule:
    """The backlog rule with room for a real network's burst and late drains.

    policy.Q stays the real limit. The rule aims lower, at Q minus both margins.
    """

    name = "network"
    lowest_s_min = LOWEST_S_MIN
    explanation = (f"s_min must be at least {LOWEST_S_MIN}, s_max at least {{a_max}} + {DRAIN_MARGIN}, "
                   f"and Q at least {{a_max}} + {PEAK_MARGIN + DRAIN_MARGIN}")

    def policy_problem(self, policy: Policy, limits: Limits) -> str | None:
        if policy.s_min < LOWEST_S_MIN:
            return f"s_min is below {LOWEST_S_MIN}: the queue would speed up too late"
        if self.aim(policy) < limits.a_max:
            return "Q leaves no room for the safety margin"
        if policy.s_max < limits.a_max + DRAIN_MARGIN:
            return "s_max is too low to make up for a late start"
        return shared_problem(policy, limits)

    def aim(self, policy: Policy) -> int:
        return policy.Q - PEAK_MARGIN - DRAIN_MARGIN

    def floor(self, backlog: int, policy: Policy, limits: Limits) -> int:
        return max(policy.s_min, backlog + limits.a_max - self.aim(policy))

    def highest_start(self, policy: Policy) -> int:
        """Also the highest backlog the control loop should ever read."""
        return policy.Q - PEAK_MARGIN
