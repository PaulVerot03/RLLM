"""Compare the measurements with the bounds of docs/proof.md: writes results/emulation.md.

    python -m emulation.report RAW_FOLDER

No tolerance is applied. One packet or one millisecond too many counts as a violation.
"""

import json
import random
import sys
from collections import Counter
from pathlib import Path

from emulation.plan import KEEP_EVERY, STRESS
from run_all import LIMITS, START
from stability import margins
from stability.rules import BacklogRule, NetworkRule
from stability.scenarios import SCENARIOS
from stability.simulation import run
from stability.slow_loop import scripted

SEEDS = range(5)
RUNS = [(name, "margins") for name in [*SCENARIOS, *STRESS]] + \
       [("pauses", "control"), ("late start", "control")]


def total(step: dict) -> int:
    """Every packet that has ever joined the queue."""
    return step["backlog"] + step["sent_so_far"] + step["dropped_so_far"]


def check(result: dict) -> dict:
    """The worst value of each quantity, and how often each bound was broken."""
    worst = Counter()
    broken = Counter()

    def compare(name: str, value: float, bound: float) -> None:
        worst[name] = max(worst[name], value)
        broken[name] += value > bound

    for i, steps in enumerate(result["steps"]):
        for now, after, peak in zip(steps, steps[1:], peaks_between(steps, result["samples"], i)):
            broken["steps"] += 1
            left = after["sent_so_far"] - now["sent_so_far"]
            enough = min(now["backlog"], (1 - margins.LOST_SHARE) * now["drain"] - 1)
            length = 1000 * (after["read_at"] - now["read_at"])
            delay = 1000 * (now["applied_at"] - now["read_at"] + now["read_took"])
            compare("arrivals", total(after) - total(now), LIMITS.a_max)
            compare("missing drain", max(0, enough - left), 0)
            compare("step slip", abs(length - margins.STEP), margins.STEP_SLIP)
            compare("apply delay", delay, margins.APPLY_DELAY)
            compare("reading", after["backlog"], now["expected"])
            compare("backlog", max(peak, after["backlog"]), now["Q"])
        broken["switch drops"] += steps[-1]["dropped_so_far"]
    return {"worst": worst, "broken": broken}


def peaks_between(steps: list[dict], samples: list, queue: int) -> list[int]:
    """The highest backlog seen between each pair of control steps."""
    peaks, position = [], 0
    for now, after in zip(steps, steps[1:]):
        peak = 0
        while position < len(samples) and samples[position][0] < after["read_at"]:
            if samples[position][0] > now["read_at"]:
                peak = max(peak, samples[position][1][queue])
            position += 1
        peaks.append(peak)
    return peaks


def combine(checks: list[dict]) -> dict:
    worst, broken = Counter(), Counter()
    for c in checks:
        broken += c["broken"]
        for name, value in c["worst"].items():
            worst[name] = max(worst[name], value)
    return {"worst": worst, "broken": broken}


def percentile(counts: Counter, share: float) -> int:
    needed, seen = share * sum(counts.values()), 0
    for value in sorted(counts):
        seen += counts[value]
        if seen >= needed:
            return value
    raise ValueError("nothing was measured")


def cost_of_margins() -> list[str]:
    """Simulated, so that both rules see exactly the same traffic."""
    lines = []
    per_step = int(margins.LIMITER_RATE * margins.STEP)
    for scenario, make_traffic in SCENARIOS.items():
        queues = [q[::KEEP_EVERY] for seed in SEEDS for q in make_traffic(random.Random(seed))]
        cells = []
        for rule, cap in ((BacklogRule(), LIMITS.a_max), (NetworkRule(), per_step)):
            passed = [[min(packets, cap) for packets in q] for q in queues]
            drains = [d for q in passed for d in run(q, START, rule, LIMITS, scripted).drains]
            loss = 1 - sum(map(sum, passed)) / sum(map(sum, queues))
            cells += [f"{sum(drains) / len(drains):.1f}", f"{100 * loss:.1f}%"]
        lines.append(f"| {scenario} | {cells[0]} | {cells[2]} | {cells[1]} | {cells[3]} |")
    return lines


def main(folder: str) -> None:
    groups, latencies, decisions = {}, {name: Counter() for name in SCENARIOS}, Counter()
    for name, setup in RUNS:
        checks = []
        for seed in SEEDS:
            result = json.loads(Path(folder, f"{name}, {setup}, {seed}.json").read_text())
            checks.append(check(result))
            if name in SCENARIOS:
                decisions.update(result["decisions"])
                for queue in result["latency_ms"].values():
                    latencies[name].update({int(ms): n for ms, n in queue.items()})
        groups[name, setup] = combine(checks)
    delays = json.loads(Path(folder, "drain_delay.json").read_text())
    new = combine([c for (_, setup), c in groups.items() if setup == "margins"])
    steps = new["broken"]["steps"]
    expected = NetworkRule().highest_start(START)

    def row(label: str, name: str, bound: float, unit: str) -> str:
        count = new["broken"][name]
        return (f"| {label} | {bound:g} {unit} | {new['worst'][name]:.4g} {unit} | "
                f"{'none' if count == 0 else f'**{count:,}**'} |")

    lines = [
        "# Emulated network report", "",
        "Written by `./run_emulation.sh`. Real Linux queues and packets, emulated hosts.",
        f"Every run was repeated with {len(SEEDS)} seeds. The bounds were fixed before running.", "",
        f"## With the margins: {'PASS' if new['broken']['backlog'] == 0 else 'FAIL'}", "",
        f"{steps:,} control steps, over all queues.", "",
        "| What the proof says or assumes | Bound | Worst seen | Violations |", "|---|---|---|---|",
        row("**The backlog never exceeds `Q`**", "backlog", START.Q, "packets"),
        row("Backlog at a control step", "reading", expected, "packets"),
        row("Arrivals per step", "arrivals", LIMITS.a_max, "packets"),
        row("Drain missing beyond the allowed loss", "missing drain", 0, "packets"),
        row("Step longer or shorter than 150 ms", "step slip", margins.STEP_SLIP, "ms"),
        row("From reading to new drain applied", "apply delay", margins.APPLY_DELAY, "ms"),
        "", "## Each run", "",
        "The control is the setup before the fixes. It is expected to fail.", "",
        "| Run | Setup | Highest backlog | Steps over `Q` | Highest at a control step |",
        "|---|---|---|---|---|",
        *[f"| {name} | {setup} | {c['worst']['backlog']} | "
          f"{c['broken']['backlog']} of {c['broken']['steps']:,} | {c['worst']['reading']} |"
          for (name, setup), c in groups.items()],
        "", "## How late a queue speeds up", "",
        *[f"- From {slow} packets per step: typically {sorted(d)[len(d) // 2]:.0f} ms, "
          f"at most {max(d):.0f} ms" for slow, d in delays.items()],
        "", "## What the margins cost", "",
        "Simulated on the same traffic, with the scripted loops.", "",
        "| Scenario | Reserved before | Reserved now | Loss before | Loss now |", "|---|---|---|---|---|",
        *cost_of_margins(), "",
        "p95 latency measured with the margins: " +
        ", ".join(f"{name} {percentile(counts, 0.95)} ms" for name, counts in latencies.items()) + ".", "",
        "Slow loop proposals: " + ", ".join(f"{n} {reason}" for reason, n in decisions.most_common()) + ".",
        f"Packets dropped by the switch queues themselves: {new['broken']['switch drops']}.",
    ]
    Path("results/emulation.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main(sys.argv[1])
