"""Run the tests and the scenarios, then write results/report.md.

Exit code 0 means every safety check passed. KPIs do not affect it: a KPI that
is not better is a result to report, not a crash to hide.
"""

import random
import sys
import unittest
from collections import Counter
from pathlib import Path

from stability.kpis import summarize
from stability.policy import Limits, Policy
from stability.rules import BacklogRule, OriginalRule
from stability.scenarios import SCENARIOS
from stability.simulation import run
from stability.slow_loop import scripted

LIMITS = Limits(a_max=100, link_share=200, buffer_max=300)
START = Policy(s_min=100, s_max=200, Q=200)       # safe under both rules
HAND_TUNED = Policy(s_min=10, s_max=200, Q=200)   # safe under the backlog rule only
SEEDS = range(5)

BASELINE = "fixed policy"
SYSTEMS = {  # name: (rule, starting policy, slow loop)
    BASELINE: (OriginalRule(), START, None),
    "original rule + slow loop": (OriginalRule(), START, scripted),
    "backlog rule + slow loop": (BacklogRule(), START, scripted),
    "backlog rule, hand-tuned, no slow loop": (BacklogRule(), HAND_TUNED, None),
}
HIGHER_IS_BETTER = {"goodput (packets/s per queue)"}


def run_scenarios() -> dict:
    """Every system sees exactly the same traffic."""
    results = {}
    for scenario, make_traffic in SCENARIOS.items():
        traffic = [node for seed in SEEDS for node in make_traffic(random.Random(seed))]
        for name, (rule, policy, slow_loop) in SYSTEMS.items():
            results[scenario, name] = [
                run(node, policy, rule, LIMITS, slow_loop) for node in traffic]
    return results


def compare(kpi: str, value: float, baseline: float) -> str:
    if value == baseline:
        return "same"
    better = (value > baseline) == (kpi in HIGHER_IS_BETTER)
    return "better" if better else "**worse**"


def kpi_tables(results: dict) -> list[str]:
    lines = []
    for scenario in SCENARIOS:
        kpis = {name: summarize(scenario, results[scenario, name]) for name in SYSTEMS}
        lines += ["", f"### {scenario.capitalize()}", "",
                  "| KPI | " + " | ".join(SYSTEMS) + " |", "|---" * (len(SYSTEMS) + 1) + "|"]
        for kpi, baseline in kpis[BASELINE].items():
            cells = [f"{baseline:.1f}"]
            for name in list(SYSTEMS)[1:]:
                value = kpis[name][kpi]
                cells.append(f"{value:.1f} ({compare(kpi, value, baseline)})")
            lines.append(f"| {kpi} | " + " | ".join(cells) + " |")
    return lines


def governance_table(results: dict) -> list[str]:
    lines = ["| System | Proposals | Accepted | Rejected | Mean gate time |", "|---|---|---|---|---|"]
    for name, (_, _, slow_loop) in SYSTEMS.items():
        if not slow_loop:
            continue
        runs = [r for s in SCENARIOS for r in results[s, name]]
        decisions = [d for r in runs for d in r.decisions]
        accepted = sum(d.accepted for d in decisions)
        gate_ms = 1000 * sum(r.gate_seconds for r in runs) / len(decisions)
        lines.append(f"| {name} | {len(decisions)} | {accepted} | "
                     f"{len(decisions) - accepted} | {gate_ms:.2f} ms |")
    return lines


def why_original_rejects(results: dict) -> list[str]:
    reasons = Counter(d.reason for s in SCENARIOS
                      for r in results[s, "original rule + slow loop"] for d in r.decisions)
    listed = ", ".join(f"{count} x \"{reason}\"" for reason, count in reasons.items())
    return [
        "### Why the original rule rejects these proposals", "",
        f"Reasons given by the gate: {listed}.", "",
        "The slow loop saves capacity by suggesting an `s_min` below `a_max`. The original",
        "rule forbids exactly that, so every such proposal is unsafe under it by definition",
        "and the gate is right to refuse. Its cheapest safe policy, `s_min = a_max`, is",
        "already the starting one. The same proposals are safe under the backlog rule,",
        "because there the floor rises with the backlog instead of being fixed by `s_min`.",
    ]


def main() -> int:
    suite = unittest.defaultTestLoader.discover("tests", top_level_dir=".")
    tests = unittest.TextTestRunner(verbosity=2).run(suite)
    failed = len(tests.failures) + len(tests.errors)
    results = run_scenarios()
    violations = sum(r.violations for runs in results.values() for r in runs)
    checked = sum(len(r.backlogs) for runs in results.values() for r in runs)
    safe = failed == 0 and violations == 0

    lines = [
        "# Stability report", "",
        "Written by `./run.sh`. Simulation only: no real network, LLM or PPO agent.", "",
        f"## Safety: {'PASS' if safe else 'FAIL'}", "",
        f"- Tests: {tests.testsRun} run, {failed} failed.",
        f"- Backlog above Q in the scenarios: {violations} of {checked:,} steps checked.", "",
        "## Proposals", "", *governance_table(results), "",
        *why_original_rejects(results), "",
        "## KPIs", "",
        "Each cell is compared with the fixed policy. All systems see the same traffic.",
        "Loss is what the upstream limiter cuts off above `a_max`.",
        "Reserved capacity is the cost: lower is better.",
        "Latency is counted in whole 150 ms steps, so differences inside a step are not visible.",
        *kpi_tables(results),
    ]
    Path("results").mkdir(exist_ok=True)
    Path("results/report.md").write_text("\n".join(lines) + "\n")
    print(f"\nSafety: {'PASS' if safe else 'FAIL'}. Full report: results/report.md")
    return 0 if safe else 1


if __name__ == "__main__":
    sys.exit(main())
