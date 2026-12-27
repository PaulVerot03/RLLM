"""The emulation report must notice every broken promise. No network is needed."""

import unittest
from collections import Counter

from emulation.report import check, percentile
from emulation.units import LIMITER_BYTES, bits_per_second, packets


def step(at, backlog, sent, drain):
    return {"read_at": at, "read_took": 0.001, "applied_at": at + 0.005, "backlog": backlog,
            "sent_so_far": sent, "dropped_so_far": 0, "drain": drain, "Q": 200, "expected": 169}


def broken(steps, samples=()):
    """The names of the bounds that the report says were broken."""
    found = check({"steps": [steps], "samples": [[at, [backlog]] for at, backlog in samples]})
    return {name for name, count in found["broken"].items() if count and name != "steps"}


class EmulationReport(unittest.TestCase):

    def test_a_good_step(self):
        self.assertEqual(broken([step(0, 100, 0, 60), step(0.15, 140, 60, 60)], [(0.1, 150)]), set())

    def test_one_arrival_too_many(self):
        self.assertEqual(broken([step(0, 0, 0, 60), step(0.15, 101, 0, 60)]), {"arrivals"})

    def test_drain_missing_beyond_the_allowed_loss(self):
        """Of 100 asked, 69 must leave: a 30% loss and one packet are allowed."""
        self.assertEqual(broken([step(0, 100, 0, 100), step(0.15, 31, 69, 60)]), set())
        self.assertEqual(broken([step(0, 100, 0, 100), step(0.15, 32, 68, 60)]), {"missing drain"})

    def test_backlog_bounds(self):
        self.assertEqual(broken([step(0, 169, 0, 90), step(0.15, 170, 90, 90)]), {"reading"})
        self.assertEqual(broken([step(0, 160, 0, 90), step(0.15, 160, 90, 90)], [(0.1, 201)]), {"backlog"})

    def test_timing_budgets(self):
        self.assertEqual(broken([step(0, 0, 0, 60), step(0.161, 0, 0, 60)]), {"step slip"})
        late = {**step(0, 0, 0, 60), "applied_at": 0.021}
        self.assertEqual(broken([late, step(0.15, 0, 0, 60)]), {"apply delay"})


class Units(unittest.TestCase):

    def test_conversions(self):
        self.assertEqual(bits_per_second(100), 5_333_333)  # 100,000 bytes in 0.15 s
        self.assertEqual(packets(3000), 3)
        self.assertRaises(ValueError, packets, 1500)
        self.assertEqual(bits_per_second(100, LIMITER_BYTES), 5_258_667)

    def test_percentile(self):
        self.assertEqual(percentile(Counter({1: 95, 9: 5}), 0.95), 1)


if __name__ == "__main__":
    unittest.main()
