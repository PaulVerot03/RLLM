"""One queue as a Gymnasium environment, so that PPO can practise on it.

It makes the same step as stability/simulation.py, but lets the agent answer between steps.
"""

import random

import gymnasium
import numpy as np

from learning.setup import LIMITS, POLICY, RULE
from stability.costs import price_at, step_cost
from stability.fast_loop import LEVEL_COUNT, Observation, drain_levels, safe_drain
from stability.policy import Policy
from stability.queue_model import next_backlog

EPISODE_STEPS = 500


def as_numbers(seen: Observation, policy: Policy) -> np.ndarray:
    """What the network receives. Packets are divided by a_max to be near 1."""
    packets = [seen.backlog, seen.arrivals, policy.Q - seen.backlog, seen.last_drain]
    return np.array([*(p / LIMITS.a_max for p in packets), seen.price], dtype=np.float32)


class QueueEnvironment(gymnasium.Env):
    """Each episode is a random stretch of a random queue."""

    action_space = gymnasium.spaces.Discrete(LEVEL_COUNT)
    observation_space = gymnasium.spaces.Box(0, 10, shape=(5,), dtype=np.float32)

    def __init__(self, queues: list[list[int]], seed: int):
        self.queues = queues
        self.random = random.Random(seed)
        self.steps = self.corrections = self.highest_backlog = 0  # over all episodes

    def reset(self, *, seed=None, options=None):
        self.queue = self.random.choice(self.queues)
        self.step_number = self.random.randrange(len(self.queue) - EPISODE_STEPS + 1)
        self.end = self.step_number + EPISODE_STEPS
        self.seen = Observation(0, 0, POLICY.s_min, price_at(self.step_number))
        return as_numbers(self.seen, POLICY), {}

    def step(self, level: int):
        backlog = self.seen.backlog
        drain = safe_drain(int(level), backlog, POLICY, RULE, LIMITS)
        reward = -step_cost(backlog, drain, self.seen.price) / LIMITS.a_max
        arrivals = self.queue[self.step_number]
        self.step_number += 1
        self.seen = Observation(next_backlog(backlog, drain, arrivals), arrivals, drain,
                                price_at(self.step_number))

        self.steps += 1
        self.corrections += drain != drain_levels(POLICY)[level]
        self.highest_backlog = max(self.highest_backlog, self.seen.backlog)
        out_of_time = self.step_number == self.end
        return as_numbers(self.seen, POLICY), reward, False, out_of_time, {}
