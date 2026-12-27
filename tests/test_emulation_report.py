"""The emulation report must notice every broken promise. No network is needed."""

import unittest
from collections import Counter

from emulation.report import check, percentile
from emulation.units import LIMITER_SHARE, bits_per_second, packets


def step(at, backlog, sent, drain, dropped=0):
    return {"read_at": at, "read_took": 0.001, "applied_at": at + 0.005, "backlog": backlog,
            "sent_so_far": sent, "dropped_so_far": dropped, "drain": drain, "Q": 200}


def result(steps, samples=()):
    return {"steps": [steps], "samples": [[at, [backlog]] for at, backlog in samples]}


class EmulationReport(unittest.TestCase):

    def test_a_perfect_step(self):
        c = check(result([step(0, 100, 0, 60), step(0.15, 140, 60, 60)]))
        self.assertEqual((c["most arrivals"], c["most missing"], c["over Q by"], c["margin"]),
                         (100, 0, 0, 0))

    def test_too_many_arrivals(self):
        c = check(result([step(0, 0, 0, 60), step(0.15, 101, 0, 60)]))
        self.assertEqual((c["most arrivals"], c["steps above a_max"], c["margin"]), (101, 1, 1))

    def test_missing_drain(self):
        c = check(result([step(0, 100, 0, 60), step(0.15, 150, 50, 60)]))
        self.assertEqual((c["most missing"], c["steps with missing"], c["margin"]), (10, 1, 10))

    def test_peak_inside_a_step(self):
        """Fine at both control steps, but over Q in between."""
        c = check(result([step(0, 190, 0, 90), step(0.15, 200, 90, 90)], [(0.1, 203)]))
        self.assertEqual((c["over Q by"], c["steps over Q"], c["margin"]), (3, 1, 3))

    def test_backlog_left_from_the_step_before_is_not_an_error(self):
        c = check(result([step(0, 180, 0, 180), step(0.15, 50, 180, 180)], [(0.01, 175)]))
        self.assertEqual(c["margin"], 0)


class Units(unittest.TestCase):

    def test_conversions(self):
        self.assertEqual(bits_per_second(100), 5_333_333)  # 100,000 bytes in 0.15 s
        self.assertEqual(packets(3000), 3)
        self.assertRaises(ValueError, packets, 1500)
        self.assertEqual(LIMITER_SHARE, 0.986)

    def test_percentile(self):
        self.assertEqual(percentile(Counter({1: 95, 9: 5}), 0.95), 1)


if __name__ == "__main__":
    unittest.main()
