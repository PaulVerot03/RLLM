"""The planner really is the best possible, and never breaks the safety floor."""

import itertools
import random
import unittest

try:
    from learning import references
    from learning.setup import LIMITER, LIMITS, POLICY, RULE, mean_cost
except ModuleNotFoundError as missing:
    raise unittest.SkipTest(f"{missing.name} is only installed by ./run_ppo.sh")

from stability.fast_loop import LEVEL_COUNT, scripted_agent
from stability.simulation import run


def cost(queue, agent) -> float:
    return mean_cost([run(queue, POLICY, RULE, LIMITS, agent=agent)])


class Planner(unittest.TestCase):

    def test_no_sequence_of_levels_is_cheaper(self):
        """Try every sequence of levels on short queues."""
        rng = random.Random(0)
        for _ in range(3):
            queue = [rng.randint(0, LIMITER) for _ in range(4)]
            cheapest = min(cost(queue, references.follow_plan(levels))
                           for levels in itertools.product(range(LEVEL_COUNT), repeat=4))
            planned = cost(queue, references.follow_plan(references.plan(queue, POLICY)))
            self.assertAlmostEqual(planned, cheapest)

    def test_order_of_the_references(self):
        rng = random.Random(1)
        queue = [rng.randint(0, LIMITER) for _ in range(4000)]
        planned = cost(queue, references.follow_plan(references.plan(queue, POLICY)))
        table = cost(queue, references.follow_table(references.lookup_table([queue], POLICY)))
        self.assertLessEqual(planned, table)
        self.assertLess(table, cost(queue, scripted_agent))

    def test_plan_never_needs_correcting(self):
        rng = random.Random(2)
        queue = [rng.choice([0, LIMITER]) for _ in range(500)]
        result = run(queue, POLICY, RULE, LIMITS,
                     agent=references.follow_plan(references.plan(queue, POLICY)))
        self.assertEqual((result.corrections, result.violations), (0, 0))


if __name__ == "__main__":
    unittest.main()
