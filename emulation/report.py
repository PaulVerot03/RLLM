"""Check the proof's assumptions against the measurements: writes results/emulation.md.

    python -m emulation.report RAW_FOLDER

No tolerance is applied. One packet too many counts as a failure.
"""

import json
import sys
from collections import Counter
from pathlib import Path

from emulation.units import STEP_SECONDS
from run_all import LIMITS
from stability.scenarios import SCENARIOS

STRESS = ["steady stress, s_min = 1", "steady stress, s_min = 10",
          "stress with pauses, s_min = 1", "stress with pauses, s_min = 10"]


def total(step: dict) -> int:
    """Every packet that has ever joined the queue."""
    return step["backlog"] + step["sent_so_far"] + step["dropped_so_far"]


def check(result: dict) -> dict:
    """Compare each step with what the model promises for it."""
    arrivals, missing, excess, margins, lengths = [], [], [], [], []
    for i, steps in enumerate(result["steps"]):
        peaks = peaks_between(steps, result["samples"], i)
        for now, after, peak in zip(steps, steps[1:], peaks):
            arrived = total(after) - total(now)
            left = after["sent_so_far"] - now["sent_so_far"]
            promised = min(now["backlog"], now["drain"])
            most = max(0, now["backlog"] - now["drain"]) + LIMITS.a_max
            arrivals.append(arrived)
            missing.append(max(0, promised - left))
            excess.append(max(peak, after["backlog"]) - now["Q"])
            # The model speaks about the end of a step. Inside it, the backlog may
            # also still be as high as it was at the start.
            margins.append(max(after["backlog"] - most, peak - max(now["backlog"], most)))
            lengths.append(1000 * (after["read_at"] - now["read_at"]))
    first_queue = result["steps"][0]  # all queues are read and set together
    return {
        "steps": len(arrivals),
        "most arrivals": max(arrivals),
        "steps above a_max": sum(a > LIMITS.a_max for a in arrivals),
        "most missing": max(missing),
        "steps with missing": sum(m > 0 for m in missing),
        "over Q by": max(0, max(excess)),
        "steps over Q": sum(e > 0 for e in excess),
        "margin": max(0, max(margins)),
        "switch drops": sum(steps[-1]["dropped_so_far"] for steps in result["steps"]),
        "shortest step": min(lengths), "longest step": max(lengths),
        "reading": [1000 * s["read_took"] for s in first_queue],
        "applying": [1000 * (s["applied_at"] - s["read_at"]) for s in first_queue],
    }


def peaks_between(steps: list[dict], samples: list, queue: int) -> list[int]:
    """The highest backlog seen between each pair of control steps."""
    peaks, position = [], 0
    for now, after in zip(steps, steps[1:]):
        peak = 0
        while position < len(samples) and samples[position][0] < after["read_at"]:
            if samples[position][0] > now["applied_at"]:
                peak = max(peak, samples[position][1][queue])
            position += 1
        peaks.append(peak)
    return peaks


def percentile(counts: Counter, share: float) -> int:
    needed, seen = share * sum(counts.values()), 0
    for value in sorted(counts):
        seen += counts[value]
        if seen >= needed:
            return value
    raise ValueError("nothing was measured")


def kpis(result: dict) -> tuple[int, float, float]:
    latency = Counter()
    for queue in result["latency_ms"].values():
        latency.update({int(ms): count for ms, count in queue.items()})
    received, offered = sum(latency.values()), sum(result["offered"])
    drains = [s["drain"] for steps in result["steps"] for s in steps]
    return percentile(latency, 0.95), 100 * (1 - received / offered), sum(drains) / len(drains)


def verdict(holds: bool) -> str:
    return "holds" if holds else "**FAILS**"


def main(folder: str) -> None:
    raw = {name: json.loads(Path(folder, f"{name}.json").read_text())
           for name in [*SCENARIOS, *STRESS]}
    checks = {name: check(result) for name, result in raw.items()}
    delays = json.loads(Path(folder, "drain_delay.json").read_text())
    every = checks.values()

    def worst(key: str) -> int:
        return max(c[key] for c in every)

    def count(key: str) -> str:
        found, steps = sum(c[key] for c in every), sum(c["steps"] for c in every)
        return f"{found:,} of {steps:,} steps ({100 * found / steps:.1f}%)"

    reading = sorted(ms for c in every for ms in c["reading"])
    applying = sorted(ms for c in every for ms in c["applying"])
    lines = [
        "# Emulated network report", "",
        "Written by `./run_emulation.sh`. Real Linux queues and packets, emulated hosts.",
        f"Limits: `a_max` = {LIMITS.a_max} packets per {1000 * STEP_SECONDS:.0f} ms step, `Q` = 200.", "",
        "## Do the proof's assumptions hold?", "",
        "| Assumption | Result | Worst case | How often |", "|---|---|---|---|",
        f"| At most `a_max` arrivals per step | {verdict(worst('steps above a_max') == 0)} | "
        f"{worst('most arrivals')} arrivals | {count('steps above a_max')} |",
        f"| The chosen drain really happens | {verdict(worst('steps with missing') == 0)} | "
        f"{worst('most missing')} packets too few | {count('steps with missing')} |",
        f"| **Result: the backlog never exceeds `Q`** | {verdict(worst('steps over Q') == 0)} | "
        f"{worst('over Q by')} packets over | {count('steps over Q')} |",
        "", "## Each run", "",
        "Margin is how far the backlog went above the model's worst case for that step.",
        "`Q` would have to be set at least that much lower than the real limit.",
        "The four stress runs always drain as little as the safety rule allows.", "",
        "| Run | Most arrivals | Most missing drain | Over `Q` by | Steps over `Q` | Margin needed |",
        "|---|---|---|---|---|---|",
        *[f"| {name} | {c['most arrivals']} | {c['most missing']} | {c['over Q by']} | "
          f"{c['steps over Q']} of {c['steps']} | {c['margin']} |" for name, c in checks.items()],
        "", "## Timing", "",
        f"- Step length: {min(c['shortest step'] for c in every):.1f} to "
        f"{max(c['longest step'] for c in every):.1f} ms, instead of 150.",
        f"- Reading the queues: typically {reading[len(reading) // 2]:.1f} ms, at most {reading[-1]:.1f} ms.",
        f"- From reading to the new drain being applied: typically {applying[len(applying) // 2]:.1f} ms, "
        f"at most {applying[-1]:.1f} ms.",
        "- From applied to packets leaving at the new rate, by the drain before the change:",
        *[f"  - {slow} per step: typically {sorted(d)[len(d) // 2]:.0f} ms, at most {max(d):.0f} ms"
          for slow, d in delays.items()],
        "", "## KPIs in the four scenarios", "",
        "| Scenario | p95 latency | Loss | Reserved capacity | Proposals accepted |", "|---|---|---|---|---|"]
    for name in SCENARIOS:
        latency, loss, reserved = kpis(raw[name])
        decisions = raw[name]["decisions"]
        lines.append(f"| {name} | {latency} ms | {loss:.1f}% | {reserved:.1f} packets/step | "
                     f"{decisions.count('accepted')} of {len(decisions)} |")
    drops = sum(c["switch drops"] for c in every)
    lines += ["", f"Packets dropped by the switch queues themselves, over all runs: {drops}."]
    Path("results/emulation.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main(sys.argv[1])
