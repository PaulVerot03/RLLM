"""The four traffic scenarios: packets each node offers at every step.

Offered traffic may go above a_max. The upstream limiter (simulation.py) cuts
it down before it reaches the queue. The same seed always gives the same traffic.
"""

import random

STEPS = 4000                       # 10 minutes of 150 ms steps
EVENT_START, EVENT_END = 1500, 2100  # the disturbance, where there is one


def around(rng: random.Random, mean: float) -> int:
    """A random amount between half and one and a half times the mean."""
    return round(rng.uniform(0.5, 1.5) * mean)


def in_event(step: int) -> bool:
    return EVENT_START <= step < EVENT_END


def sudden_surge(rng):
    """Four calm nodes; two of them suddenly send about four times more."""
    def node(surging):
        return [around(rng, 110 if surging and in_event(t) else 30)
                for t in range(STEPS)]
    return [node(True), node(True), node(False), node(False)]


def competing_classes(rng):
    """Two light, steady control nodes beside two heavy on/off nodes."""
    def steady():
        return [around(rng, 10) for _ in range(STEPS)]

    def bursty():
        return [around(rng, 80) if rng.random() < 0.4 else 0 for _ in range(STEPS)]
    return [steady(), steady(), bursty(), bursty()]


def shifting_load(rng):
    """Four nodes whose load climbs slowly from 15 to 65 packets per step."""
    return [[around(rng, 15 + 50 * t / STEPS) for t in range(STEPS)]
            for _ in range(4)]


def node_failure(rng):
    """One node goes silent, then returns and sends what it had stored up."""
    def failing():
        traffic = []
        for t in range(STEPS):
            if in_event(t):
                traffic.append(0)
            elif EVENT_END <= t < EVENT_END + 50:
                traffic.append(around(rng, 120))
            else:
                traffic.append(around(rng, 40))
        return traffic
    return [failing()] + [[around(rng, 40) for _ in range(STEPS)] for _ in range(3)]


SCENARIOS = {
    "sudden surge": sudden_surge,
    "competing classes": competing_classes,
    "shifting load": shifting_load,
    "node failure": node_failure,
}
