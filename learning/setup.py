"""What every fast loop is compared on: the same traffic, policy, rule and cost."""

import random

from run_all import HAND_TUNED as POLICY, LIMITS
from stability.costs import price_at, step_cost
from stability.margins import LIMITER_RATE, STEP
from stability.rules import NetworkRule
from stability.scenarios import SCENARIOS
from stability.simulation import Result

RULE = NetworkRule()
LIMITER = int(LIMITER_RATE * STEP)  # most packets the limiter passes per step, on average
TRAIN_SEEDS = range(1000, 1020)     # traffic used for learning and searching
TEST_SEEDS = range(5)               # traffic used only for the final comparison


def traffic(seeds) -> dict[str, list[list[int]]]:
    """For each scenario, the packets that reach each queue, after the limiter."""
    return {name: [[min(packets, LIMITER) for packets in node]
                   for seed in seeds for node in make(random.Random(seed))]
            for name, make in SCENARIOS.items()}


def mean_cost(results: list[Result]) -> float:
    """Average cost of one step, over all queues."""
    total = steps = 0
    for result in results:
        before = [0, *result.backlogs[:-1]]  # the cost depends on the backlog being drained
        total += sum(step_cost(q, s, price_at(t))
                     for t, (q, s) in enumerate(zip(before, result.drains)))
        steps += len(before)
    return total / steps
