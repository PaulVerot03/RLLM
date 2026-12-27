"""What is run on the emulated network: the setups and the stress traffic."""

import random

from run_all import LIMITS
from stability.margins import LIMITER_RATE, STEP
from stability.policy import Policy
from stability.rules import BacklogRule, NetworkRule

KEEP_EVERY = 5      # every 5th step of a scenario: the same shape in 2 minutes
STRESS_STEPS = 400  # 1 minute
SETUPS = {  # name: (rule, limiter rate in packets per step, policy for stress tests)
    "margins": (NetworkRule(), LIMITER_RATE * STEP, Policy(s_min=10, s_max=200, Q=200)),
    "control": (BacklogRule(), LIMITS.a_max, Policy(s_min=1, s_max=200, Q=200)),
}


def steady(rng: random.Random) -> list[int]:
    """Always more than the limiter allows."""
    return [150] * STRESS_STEPS


def pauses(rng: random.Random) -> list[int]:
    """The same, but silent in one step out of five, so the limiter's burst returns."""
    return [0 if rng.random() < 0.2 else 150 for _ in range(STRESS_STEPS)]


def late_start(rng: random.Random) -> list[int]:
    """Aimed at the late start: go silent until the queue drains slowly, then flood it."""
    traffic = []
    while len(traffic) < STRESS_STEPS:
        traffic += [0] * rng.randint(1, 2) + [300] * rng.randint(2, 4)
    return traffic[:STRESS_STEPS]


STRESS = {"steady": steady, "pauses": pauses, "late start": late_start}
