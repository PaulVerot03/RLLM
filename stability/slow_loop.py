"""The slow loop's scripted version, and the messages every slow loop uses.

A slow loop is a function: Telemetry in, Answer out. It can only suggest. The
gate alone decides, so a wrong, late or missing answer never changes the policy.
"""

import json
from dataclasses import dataclass

from stability.policy import Limits, Policy


@dataclass(frozen=True)
class Telemetry:
    """What a slow loop may look at: the last window of one queue."""

    arrivals: list[int]
    backlogs: list[int]
    policy: Policy
    limits: Limits
    rule_explanation: str
    last_outcome: str
    lowest_s_min: int = 1  # the lowest the rule accepts


@dataclass(frozen=True)
class Answer:
    text: str | None  # None: no answer came back
    seconds: float    # how long the answer took


def scripted(telemetry: Telemetry) -> Answer:
    """Set s_min to the quietest recent step, so the preset levels cover the
    traffic actually seen. Of the safety rule it only knows the lowest s_min."""
    quietest = max(telemetry.lowest_s_min, min(telemetry.arrivals))
    text = json.dumps({
        "reasoning": f"quietest recent step had {quietest} arrivals",
        "proposed_changes": {"s_min": quietest, "s_max": None, "Q": None},
    })
    return Answer(text, seconds=0.0)
