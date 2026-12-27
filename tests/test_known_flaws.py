"""Each test reproduces a flaw in the first written design."""

import random
import unittest

from stability.fast_loop import LEVEL_COUNT, safe_drain
from stability.gate import review
from stability.policy import Limits, Policy
from stability.queue_model import next_backlog
from stability.rules import BacklogRule, OriginalRule
from tests.common import LIMITS, RULES, SAFE_FOR_BOTH, proposal


def backlogs_with(choose, policy, rule):
    rng, backlog, history = random.Random(0), 0, []
    for _ in range(10_000):
        drain = safe_drain(choose(), backlog, policy, rule, LIMITS)
        backlog = next_backlog(backlog, drain, rng.randint(0, LIMITS.a_max))
        history.append(backlog)
    return history


class KnownFlaws(unittest.TestCase):

    def test_original_rule_makes_the_fast_loop_irrelevant(self):
        """From an empty queue, slowest, fastest and random choices look the same."""
        agent = random.Random(1)
        choices = [lambda: 0, lambda: LEVEL_COUNT - 1, lambda: agent.randrange(LEVEL_COUNT)]
        slow, fast, mixed = (backlogs_with(c, SAFE_FOR_BOTH, OriginalRule()) for c in choices)
        self.assertEqual(slow, fast)
        self.assertEqual(slow, mixed)

        policy = Policy(s_min=1, s_max=200, Q=200)
        slow, fast, _ = (backlogs_with(c, policy, BacklogRule()) for c in choices)
        self.assertNotEqual(slow, fast)

    def test_estimating_a_max_from_recent_traffic_is_unsafe(self):
        """A quiet window makes a dangerous policy look safe."""
        quiet = [40] * 200
        estimated = Limits(a_max=max(quiet), link_share=200, buffer_max=300)
        dangerous = proposal(s_min=40, s_max=40, Q=40)
        for rule in RULES:
            fooled = review(dangerous, SAFE_FOR_BOTH, 0, quiet, rule, estimated)
            self.assertTrue(fooled.accepted)
            backlog = 0
            for _ in range(50):  # a burst that respects the real a_max of 100
                backlog = next_backlog(backlog, 40, 100)
            self.assertGreater(backlog, fooled.policy.Q)

            correct = review(dangerous, SAFE_FOR_BOTH, 0, quiet, rule, LIMITS)
            self.assertFalse(correct.accepted)

    def test_lowering_Q_below_the_current_backlog_is_refused(self):
        """The new policy is safe in itself, but not from where the queue is now."""
        for rule in RULES:
            refused = review(proposal(Q=150), SAFE_FOR_BOTH, 180, [], rule, LIMITS)
            self.assertIn("current backlog", refused.reason)
            self.assertTrue(review(proposal(Q=150), SAFE_FOR_BOTH, 150, [], rule, LIMITS).accepted)
