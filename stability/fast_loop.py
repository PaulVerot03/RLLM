"""The fast loop: choose one of a few preset drain levels at every step.

An agent is a function: Observation and Policy in, level number out. `scripted_agent`
is a simple one; learning/ trains another with PPO.
`safe_drain` is permanent: whatever the agent asks for, it enforces the floor.
"""

from dataclasses import dataclass

from stability.policy import Limits, Policy

LEVEL_COUNT = 10


@dataclass(frozen=True)
class Observation:
    """What an agent sees of its queue at the start of a step."""

    backlog: int
    arrivals: int    # in the last step
    last_drain: int
    price: float     # of reserving one packet of capacity, now


def drain_levels(policy: Policy) -> list[int]:
    """Preset levels from s_min to s_max, evenly spaced on a log scale.

    The two ends are exact. Because the last level is s_max, and a safe policy
    never needs a floor above s_max, some level always meets the floor.
    """
    ratio = policy.s_max / policy.s_min
    last = LEVEL_COUNT - 1
    middle = [round(policy.s_min * ratio ** (k / last)) for k in range(1, last)]
    return [policy.s_min, *middle, policy.s_max]


def choose_level(backlog: int, policy: Policy) -> int:
    """Stand-in agent: the slowest level that would empty the queue."""
    levels = drain_levels(policy)
    for number, level in enumerate(levels):
        if level >= backlog:
            return number
    return len(levels) - 1


def scripted_agent(seen: Observation, policy: Policy) -> int:
    return choose_level(seen.backlog, policy)


def safe_drain(wanted: int, backlog: int, policy: Policy, rule, limits: Limits) -> int:
    """Use the wanted level, or the first level that meets the floor if higher."""
    levels = drain_levels(policy)
    floor = rule.floor(backlog, policy, limits)
    for level in levels[wanted:]:
        if level >= floor:
            return level
    raise RuntimeError(f"no drain level reaches the floor {floor}")
