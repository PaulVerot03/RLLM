"""The network rule against the worst network its budgets allow."""

import unittest

from stability import margins
from stability.fast_loop import safe_drain
from stability.gate import review
from stability.policy import Policy
from stability.rules import BacklogRule, NetworkRule
from tests.common import LIMITS, SAFE_FOR_BOTH, proposal

RULE = NetworkRule()


def worst_step(backlog, policy, rule):
    """Highest backlog inside the step and at its end, when everything goes wrong."""
    drain = safe_drain(0, backlog, policy, rule, LIMITS)
    sure_to_leave = max(0, (1 - margins.LOST_SHARE) * drain - 1)
    before_drain_acts = margins.LIMITER_BURST + margins.LIMITER_RATE * margins.LATE_START + 1
    end = max(0, backlog - sure_to_leave) + LIMITS.a_max
    return max(backlog + before_drain_acts, end), end


def safe_policies():
    for s_min in range(1, 201, 3):
        for s_max in range(100, 201, 5):
            for Q in range(150, 301, 7):
                policy = Policy(s_min=s_min, s_max=s_max, Q=Q)
                if RULE.policy_problem(policy, LIMITS) is None:
                    yield policy


class NetworkRuleTest(unittest.TestCase):

    def test_holds_for_every_policy_and_backlog(self):
        policies = list(safe_policies())
        self.assertGreater(len(policies), 1000)
        for policy in policies:
            highest = RULE.highest_start(policy)
            for backlog in range(0, highest + 1, 4):
                self.check_step(policy, backlog, highest)
            self.check_step(policy, highest, highest)

    def check_step(self, policy, backlog, highest):
        peak, end = worst_step(backlog, policy, RULE)
        self.assertLessEqual(peak, policy.Q)
        self.assertLessEqual(end, highest)  # so the next step starts safely too

    def test_the_old_rule_fails_on_the_same_network(self):
        policy, backlog, peaks = Policy(s_min=1, s_max=200, Q=200), 0, []
        for _ in range(20):
            peak, backlog = worst_step(min(backlog, policy.Q), policy, BacklogRule())
            peaks.append(peak)
        self.assertGreater(max(peaks), policy.Q)

    def test_the_limiter_stays_within_a_max_in_the_longest_step(self):
        longest = margins.STEP + margins.STEP_SLIP
        self.assertLessEqual(margins.LIMITER_BURST + margins.LIMITER_RATE * longest, margins.A_MAX)
        self.assertEqual(margins.A_MAX, LIMITS.a_max)

    def test_the_gate_enforces_the_margins(self):
        def accepted(backlog=0, **changes):
            return review(proposal(**changes), SAFE_FOR_BOTH, backlog, [], RULE, LIMITS).accepted
        self.assertTrue(accepted(s_min=10))
        self.assertFalse(accepted(s_min=9))
        self.assertTrue(accepted(Q=176))     # 100 + both margins
        self.assertFalse(accepted(Q=175))
        self.assertTrue(accepted(s_max=145))
        self.assertFalse(accepted(s_max=144))
        self.assertTrue(accepted(Q=190, backlog=159))
        self.assertFalse(accepted(Q=190, backlog=160))


if __name__ == "__main__":
    unittest.main()
