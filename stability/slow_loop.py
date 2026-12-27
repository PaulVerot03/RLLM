"""The slow loop: a scripted stand-in for the LLM of milestone 2.

It suggests lowering or raising s_min to the quietest recent step, so the
preset levels cover the traffic actually seen. It does not know the safety
rule: the gate alone decides whether the idea is acceptable.
"""

import json


def propose(recent_arrivals: list[int]) -> str:
    quietest = max(1, min(recent_arrivals))
    return json.dumps({
        "reasoning": f"quietest recent step had {quietest} arrivals",
        "proposed_changes": {"s_min": quietest, "s_max": None, "Q": None},
    })
