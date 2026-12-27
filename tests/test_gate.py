"""Unsafe proposals sent straight to the gate, without any slow loop."""

import unittest

from stability.gate import review
from tests.common import LIMITS, RULES, SAFE_FOR_BOTH, proposal

MALFORMED = [
    "", "not json", "[]", "{}", "null",
    '{"reasoning": "no changes field"}',
    '{"reasoning": "x", "proposed_changes": {"s_min": "120"}}',
    '{"reasoning": "x", "proposed_changes": {"s_min": 120.5}}',
    '{"reasoning": "x", "proposed_changes": {"s_min": true}}',
    '{"reasoning": "x", "proposed_changes": {"s_min": NaN}}',
    '{"reasoning": "x", "proposed_changes": {"a_max": 5}}',
    '{"reasoning": "x", "proposed_changes": {}, "a_max": 5}',
]

UNSAFE_FOR_BOTH = [
    dict(s_min=0), dict(s_min=-5), dict(s_min=201),        # no drain, negative, above s_max
    dict(s_max=99), dict(s_max=201), dict(s_max=10**30),   # too slow, above the link share
    dict(Q=99), dict(Q=0), dict(Q=-1), dict(Q=301),        # too small, above the buffer
    dict(s_min=150, s_max=120),                            # range upside down
    dict(s_min=120, Q=50),                                 # one good change, one bad
]


class Gate(unittest.TestCase):

    def assert_rejected(self, text, rule, backlog=0, recent=()):
        decision = review(text, SAFE_FOR_BOTH, backlog, list(recent), rule, LIMITS)
        self.assertFalse(decision.accepted, text)
        self.assertEqual(decision.policy, SAFE_FOR_BOTH)  # nothing applied, even partly
        return decision.reason

    def test_malformed_proposals_are_rejected(self):
        for rule in RULES:
            for text in MALFORMED:
                with self.subTest(rule=rule.name, text=text):
                    self.assertEqual(self.assert_rejected(text, rule), "malformed proposal")

    def test_unsafe_proposals_are_rejected(self):
        for rule in RULES:
            for changes in UNSAFE_FOR_BOTH:
                with self.subTest(rule=rule.name, changes=changes):
                    self.assert_rejected(proposal(**changes), rule)

    def test_low_floor_depends_on_the_rule(self):
        original, backlog = RULES
        self.assert_rejected(proposal(s_min=99), original)
        self.assertTrue(review(proposal(s_min=99), SAFE_FOR_BOTH, 0, [], backlog, LIMITS).accepted)

    def test_replay_catches_a_broken_limiter(self):
        for rule in RULES:
            reason = self.assert_rejected(proposal(s_max=150), rule, recent=[250])
            self.assertIn("replay", reason)

    def test_safe_proposal_is_accepted(self):
        for rule in RULES:
            decision = review(proposal(s_min=120, Q=150), SAFE_FOR_BOTH, 0, [50] * 200, rule, LIMITS)
            self.assertTrue(decision.accepted)
            self.assertEqual((decision.policy.s_min, decision.policy.s_max, decision.policy.Q),
                             (120, 200, 150))
