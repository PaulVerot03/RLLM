"""What PPO is compared with. None of these learns, and all are computed exactly.

- best_fixed_policy: the best s_min and s_max for the scripted agent.
- lookup_table: the best level for each backlog and price, knowing typical traffic only.
- plan: the best possible drains when all future traffic is known. Nobody can beat it.
"""

from collections import Counter

import numpy as np

from learning.setup import LIMITER, LIMITS, RULE, mean_cost
from stability.costs import PRICES, price_at, step_cost
from stability.fast_loop import drain_levels, scripted_agent
from stability.policy import Policy
from stability.simulation import run

DISCOUNT = 0.95  # how much the next step counts compared with this one; same as for PPO


def best_fixed_policy(queues: list[list[int]]) -> Policy:
    candidates = [Policy(s_min=s_min, s_max=s_max, Q=200)
                  for s_min in [10, 12, 15, 20, 30, 50, 100] for s_max in (145, 160, 180, 200)]
    return min(candidates, key=lambda policy: mean_cost(
        [run(queue, policy, RULE, LIMITS) for queue in queues]))


def step_tables(policy: Policy) -> tuple[dict, np.ndarray]:
    """For each level and backlog: the cost at each price, and the packets left behind.
    Levels below the safety floor cost infinity, so they are never chosen."""
    levels = drain_levels(policy)
    backlogs = range(RULE.highest_start(policy) + 1)
    costs = {price: np.array([[step_cost(q, s, price) if s >= RULE.floor(q, policy, LIMITS)
                               else np.inf for q in backlogs] for s in levels])
             for price in set(PRICES)}
    left = np.array([[max(0, q - s) for q in backlogs] for s in levels])
    return costs, left


def plan(queue: list[int], policy: Policy) -> list[int]:
    """The cheapest level at every step. Works backwards from the last step."""
    costs, left = step_tables(policy)
    highest = left.shape[1] - 1
    future = np.zeros(highest + 1)  # cheapest cost from here to the end, for each backlog
    best = []
    for step in reversed(range(len(queue))):
        # Above `highest` only levels below the floor lead, and those cost infinity.
        after = np.minimum(left + queue[step], highest)
        total = costs[price_at(step)] + future[after]
        best.append(total.argmin(axis=0))
        future = total.min(axis=0)
    best.reverse()

    chosen, backlog = [], 0
    for step, arrivals in enumerate(queue):
        level = int(best[step][backlog])
        chosen.append(level)
        backlog = int(left[level, backlog]) + arrivals
    return chosen


def lookup_table(queues: list[list[int]], policy: Policy) -> dict:
    """The best level for each (price, backlog) if every step's arrivals were drawn at
    random from all the traffic in `queues`."""
    seen = Counter(packets for queue in queues for packets in queue)
    chance = np.array([seen[n] for n in range(LIMITER + 1)]) / sum(seen.values())
    costs, left = step_tables(policy)
    highest = left.shape[1] - 1
    after = np.minimum(left[:, :, None] + np.arange(LIMITER + 1), highest)
    table = {}
    for price in costs:
        future = np.zeros(highest + 1)
        for _ in range(200):  # repeat until it no longer changes: 0.95^200 is nearly 0
            total = costs[price] + DISCOUNT * (future[after] @ chance)
            future = total.min(axis=0)
        table[price] = total.argmin(axis=0)
    return table


def follow_plan(levels: list[int]):
    """An agent that plays back planned levels."""
    remaining = iter(levels)
    return lambda seen, policy: next(remaining)


def follow_table(table: dict):
    return lambda seen, policy: int(table[seen.price][seen.backlog])
