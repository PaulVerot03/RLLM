"""Practising must be the same as the real simulation, and just as safe."""

import random
import unittest

try:
    from learning.environment import EPISODE_STEPS, QueueEnvironment
    from learning.setup import LIMITER, LIMITS, POLICY, RULE, mean_cost
except ModuleNotFoundError as missing:
    raise unittest.SkipTest(f"{missing.name} is only installed by ./run_ppo.sh")

from stability.fast_loop import LEVEL_COUNT
from stability.simulation import run


class Environment(unittest.TestCase):

    def test_same_steps_and_costs_as_the_simulation(self):
        rng = random.Random(0)
        queue = [rng.randint(0, LIMITER) for _ in range(EPISODE_STEPS)]
        levels = [rng.randrange(LEVEL_COUNT) for _ in queue]
        environment = QueueEnvironment([queue], seed=0)
        environment.reset()
        rewards, backlogs = [], []
        for number, level in enumerate(levels, start=1):
            _, reward, _, out_of_time, _ = environment.step(level)
            rewards.append(reward)
            backlogs.append(environment.seen.backlog)
            self.assertEqual(out_of_time, number == EPISODE_STEPS)

        remaining = iter(levels)
        result = run(queue, POLICY, RULE, LIMITS, agent=lambda seen, policy: next(remaining))
        self.assertEqual(backlogs, result.backlogs)
        self.assertEqual(environment.corrections, result.corrections)
        self.assertGreater(result.corrections, 0)  # random choices do need correcting
        self.assertAlmostEqual(-LIMITS.a_max * sum(rewards) / len(rewards), mean_cost([result]))

    def test_the_laziest_agent_is_still_safe(self):
        """Always asking for the slowest drain, under the heaviest traffic."""
        environment = QueueEnvironment([[LIMITS.a_max] * EPISODE_STEPS], seed=0)
        environment.reset()
        for _ in range(EPISODE_STEPS):
            environment.step(0)
        self.assertLessEqual(environment.highest_backlog, RULE.highest_start(POLICY))


if __name__ == "__main__":
    unittest.main()
