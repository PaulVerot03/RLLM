"""Small helpers shared by the tests."""

import json

from stability.policy import Limits, Policy
from stability.rules import BacklogRule, OriginalRule

LIMITS = Limits(a_max=100, link_share=200, buffer_max=300)
RULES = [OriginalRule(), BacklogRule()]
SAFE_FOR_BOTH = Policy(s_min=100, s_max=200, Q=200)


def proposal(**changes) -> str:
    return json.dumps({"reasoning": "test", "proposed_changes": changes})
