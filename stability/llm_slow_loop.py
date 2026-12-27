"""The slow loop's LLM version: summarize, ask the model, return its raw text.

Nothing here judges the answer. Reading it strictly is the gate's job.
"""

import http.client
import json
import time
import urllib.request

from stability.policy import Proposal
from stability.slow_loop import Answer, Telemetry

TIMEOUT_SECONDS = 30
INSTRUCTIONS = """You tune one network queue. Every 150 ms step a fast controller picks a \
drain rate from 10 preset levels, spaced on a log scale from s_min to s_max. It picks \
the lowest level that empties the queue. Capacity reserved above what is waiting is \
wasted: when the backlog is below s_min, s_min is still reserved.

Goal: reserve as little capacity as possible while keeping the queue short.

You may change s_min, s_max and Q (whole numbers). Use null to keep a value.
A proposal is rejected unless it obeys all of these:
- 1 <= s_min <= s_max <= {link_share}
- {a_max} <= Q <= {buffer_max}, and Q is not below the current backlog
- {rule_explanation}

Reply with JSON only. Explain briefly in "reasoning", then give "proposed_changes"."""


def average(values: list[int]) -> float:
    return sum(values) / len(values)


def summary(t: Telemetry) -> str:
    """Plain numbers computed by code, because small models are poor at arithmetic."""
    half = len(t.backlogs) // 2
    trend = average(t.backlogs[half:]) - average(t.backlogs[:half])
    near_limit = average([b >= 0.9 * t.policy.Q for b in t.backlogs])
    return "\n".join([
        f"Last {len(t.arrivals)} steps:",
        f"arrivals per step: min {min(t.arrivals)}, mean {average(t.arrivals):.1f}, max {max(t.arrivals)}",
        f"backlog: mean {average(t.backlogs):.1f}, max {max(t.backlogs)}, change between halves {trend:+.1f}",
        f"time spent near Q: {near_limit:.0%}",
        f"current policy: s_min {t.policy.s_min}, s_max {t.policy.s_max}, Q {t.policy.Q}",
        f"your last proposal: {t.last_outcome}",
    ])


class LlmSlowLoop:
    def __init__(self, model: str, url: str, timeout: float = TIMEOUT_SECONDS):
        self.model, self.url, self.timeout = model, url, timeout

    def __call__(self, telemetry: Telemetry) -> Answer:
        started = time.perf_counter()
        try:
            text = self.ask(telemetry)
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):
            text = None  # unreachable, too slow, or not a normal Ollama reply
        return Answer(text, time.perf_counter() - started)

    def ask(self, telemetry: Telemetry) -> str:
        limits = telemetry.limits
        instructions = INSTRUCTIONS.format(
            link_share=limits.link_share, a_max=limits.a_max,
            buffer_max=limits.buffer_max, rule_explanation=telemetry.rule_explanation)
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": instructions},
                         {"role": "user", "content": summary(telemetry)}],
            "format": Proposal.model_json_schema(),  # Ollama forces this shape
            "stream": False,
            "keep_alive": "10m",
            "options": {"temperature": 0, "seed": 0, "num_predict": 300, "num_ctx": 2048},
        }
        request = urllib.request.Request(
            self.url + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            return json.load(response)["message"]["content"]
