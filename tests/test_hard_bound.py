"""Does the backlog really stay at or below Q?"""

import random
import unittest

from stability.fast_loop import LEVEL_COUNT, drain_levels, safe_drain
from stability.gate import review
from stability.policy import Limits, Policy
from stability.queue_model import next_backlog
from stability.rules import BacklogRule
from tests.common import LIMITS, RULES, SAFE_FOR_BOTH, proposal


def small_safe_policies(rule):
    """Every safe policy for every a_max up to 4, in a small world."""
    for a_max in range(1, 5):
        limits = Limits(a_max=a_max, link_share=6, buffer_max=8)
        for s_min in range(0, 8):
            for s_max in range(0, 8):
                for Q in range(0, 10):
                    policy = Policy(s_min=s_min, s_max=s_max, Q=Q)
                    if rule.policy_problem(policy, limits) is None:
                        yield policy, limits


class HardBound(unittest.TestCase):

    def test_every_case_in_a_small_world(self):
        """Every safe policy, backlog, level and arrival, one step at a time."""
        for rule in RULES:
            cases = 0
            for policy, limits in small_safe_policies(rule):
                for backlog in range(policy.Q + 1):
                    for wanted in range(LEVEL_COUNT):
                        drain = safe_drain(wanted, backlog, policy, rule, limits)
                        for arrivals in range(limits.a_max + 1):
                            cases += 1
                            after = next_backlog(backlog, drain, arrivals)
                            self.assertLessEqual(after, policy.Q)
            self.assertGreater(cases, 10_000)

    def test_random_agent_random_proposals_worst_traffic(self):
        """A careless agent and a careless slow loop, for 100,000 steps per rule."""
        rng = random.Random(0)
        for rule in RULES:
            policy, backlog, accepted, rejected = SAFE_FOR_BOTH, 0, 0, 0
            for _ in range(100_000):
                if rng.random() < 0.05:
                    idea = proposal(s_min=rng.randint(-10, 220), s_max=rng.randint(-10, 220),
                                    Q=rng.randint(-10, 320))
                    decision = review(idea, policy, backlog, [], rule, LIMITS)
                    policy = decision.policy
                    accepted += decision.accepted
                    rejected += not decision.accepted
                drain = safe_drain(rng.randrange(LEVEL_COUNT), backlog, policy, rule, LIMITS)
                backlog = next_backlog(backlog, drain, rng.choice([0, 100, 100, 100]))
                self.assertLessEqual(backlog, policy.Q)
            self.assertGreater(accepted, 100)
            self.assertGreater(rejected, 100)

    def test_a_level_always_meets_the_floor(self):
        """Checked for every safe policy and backlog in the small world."""
        for rule in RULES:
            for policy, limits in small_safe_policies(rule):
                for backlog in range(policy.Q + 1):
                    floor = rule.floor(backlog, policy, limits)
                    self.assertGreaterEqual(max(drain_levels(policy)), floor)

    def test_backlog_floor_cannot_be_lowered(self):
        """One packet less than the backlog rule asks for can break Q."""
        policy = Policy(s_min=1, s_max=200, Q=200)
        floor = BacklogRule().floor(180, policy, LIMITS)
        self.assertEqual(next_backlog(180, floor, LIMITS.a_max), policy.Q)
        self.assertGreater(next_backlog(180, floor - 1, LIMITS.a_max), policy.Q)


class AverageBound(unittest.TestCase):

    def test_backlog_rule_average(self):
        """Average backlog <= Q - a_max + average arrivals, with the laziest agent."""
        rng = random.Random(0)
        policy = Policy(s_min=1, s_max=200, Q=200)
        rule, backlog, total_backlog, total_arrivals, steps = BacklogRule(), 0, 0, 0, 50_000
        for _ in range(steps):
            drain = safe_drain(0, backlog, policy, rule, LIMITS)
            arrivals = rng.randint(0, LIMITS.a_max)
            backlog = next_backlog(backlog, drain, arrivals)
            total_backlog += backlog
            total_arrivals += arrivals
        bound = policy.Q - LIMITS.a_max + total_arrivals / steps
        self.assertLessEqual(total_backlog / steps, bound)
        self.assertGreater(total_backlog / steps, 0.8 * bound)  # the bound is not idle
