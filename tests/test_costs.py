"""The cost formula."""

import unittest

from stability.costs import price_at, step_cost, waiting


class CostFormula(unittest.TestCase):

    def test_waiting_matches_a_packet_by_packet_count(self):
        """Watch the queue at 10,000 moments of one step."""
        for backlog, drain in [(30, 30), (30, 100), (80, 50), (0, 10)]:
            moments = 10_000
            seen = sum(max(0, backlog - drain * (i + 0.5) / moments) for i in range(moments))
            self.assertAlmostEqual(waiting(backlog, drain), seen / moments, places=3)

    def test_weights_are_neutral_at_the_normal_price(self):
        """Emptying the queue exactly is cheapest. Leaving packets behind costs the
        same within the step, but those packets go on waiting in the next one."""
        at_once = step_cost(40, 40, price=1.0)
        self.assertTrue(all(step_cost(40, s, price=1.0) > at_once for s in range(41, 201)))
        self.assertTrue(all(step_cost(40, s, price=1.0) == at_once for s in range(1, 40)))

    def test_price_follows_the_announced_cycle(self):
        self.assertEqual([price_at(t) for t in (0, 999, 1000, 2000, 3999, 4000)],
                         [1.0, 1.0, 0.5, 1.0, 2.0, 1.0])


if __name__ == "__main__":
    unittest.main()
