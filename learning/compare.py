"""Compare every fast loop on the test traffic, and write results/ppo.md.

PPO rows appear once agents have been trained (learning/train.py).
"""

from pathlib import Path
from statistics import mean

from learning import references
from learning.setup import LIMITS, POLICY, RULE, TEST_SEEDS, TRAIN_SEEDS, mean_cost, traffic
from stability.simulation import run

SEARCH_SEEDS = TRAIN_SEEDS[:5]


def drive(queues: list, policy, make_agent) -> list:
    """Run every queue. `make_agent` gets the queue, so that the planner can look ahead."""
    return [run(queue, policy, RULE, LIMITS, agent=make_agent(queue)) for queue in queues]


def compare_references(test: dict) -> dict:
    """For each system, its results per scenario."""
    known = [queue for queues in traffic(SEARCH_SEEDS).values() for queue in queues]
    best = references.best_fixed_policy(known)
    table = references.lookup_table(known, POLICY)
    scripted = lambda queue: references.scripted_agent
    systems = {
        "scripted agent": (POLICY, scripted),
        f"scripted agent, best fixed policy ({best.s_min} to {best.s_max})": (best, scripted),
        "lookup table": (POLICY, lambda queue: references.follow_table(table)),
        "planner that knows the future": (
            POLICY, lambda queue: references.follow_plan(references.plan(queue, POLICY))),
    }
    return {name: {scenario: drive(queues, policy, make_agent)
                   for scenario, queues in test.items()}
            for name, (policy, make_agent) in systems.items()}


def table(systems: dict) -> list[str]:
    baseline = mean(mean_cost(results) for results in systems["scripted agent"].values())
    scenarios = list(systems["scripted agent"])
    lines = ["| Fast loop | " + " | ".join(scenarios) + " | Mean | Against scripted | Corrected | Over `Q` |",
             "|---" * (len(scenarios) + 5) + "|"]
    for name, per_scenario in systems.items():
        costs = [mean_cost(results) for results in per_scenario.values()]
        runs = [r for results in per_scenario.values() for r in results]
        steps = sum(len(r.drains) for r in runs)
        lines.append(f"| {name} | " + " | ".join(f"{c:.1f}" for c in costs) +
                     f" | {mean(costs):.2f} | {100 * (mean(costs) / baseline - 1):+.1f}% | "
                     f"{100 * sum(r.corrections for r in runs) / steps:.2f}% | "
                     f"{sum(r.violations for r in runs)} |")
    return lines


def main() -> None:
    systems = compare_references(traffic(TEST_SEEDS))
    lines = ["# Fast loop report", "",
             "Written by `python -m learning.compare`. Simulation only.", "",
             "## Mean cost per step (lower is better)", "", *table(systems)]
    Path("results/ppo.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
