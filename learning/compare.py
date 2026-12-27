"""Compare every fast loop on the test traffic, and write results/ppo.md.

Run ./run_ppo.sh, which trains the agents first.
"""

import json
import random
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from pathlib import Path
from statistics import mean, stdev

import torch
from stable_baselines3 import PPO

from learning import references
from learning.environment import as_numbers
from learning.setup import LIMITS, POLICY, RULE, TEST_SEEDS, TRAIN_SEEDS, mean_cost, traffic
from learning.train import FOLDER
from stability.fast_loop import LEVEL_COUNT, scripted_agent
from stability.scenarios import SCENARIOS
from stability.simulation import run

SEARCH_SEEDS = TRAIN_SEEDS[:5]  # traffic for the search and the table; never the test traffic
SCRIPTED = "scripted agent"
REFERENCES = [SCRIPTED, "best fixed policy", "lookup table", "planner", "random choices"]


def load_ppo(path: Path):
    """The trained agent, always taking its most likely choice."""
    torch.set_num_threads(1)
    model = PPO.load(path, device="cpu")

    @cache  # the same observation always gives the same choice
    def choose(seen, policy) -> int:
        return int(model.predict(as_numbers(seen, policy), deterministic=True)[0])
    return choose


def evaluate(name: str) -> dict:
    """Run one fast loop over all test traffic."""
    known = [queue for queues in traffic(SEARCH_SEEDS).values() for queue in queues]
    policy, note = POLICY, ""
    make_agent = lambda queue: scripted_agent
    if name == "best fixed policy":
        policy = references.best_fixed_policy(known)
        note = f"`s_min` {policy.s_min}, `s_max` {policy.s_max}"
    elif name == "lookup table":
        table = references.lookup_table(known, POLICY)
        make_agent = lambda queue: references.follow_table(table)
    elif name == "planner":
        make_agent = lambda queue: references.follow_plan(references.plan(queue, POLICY))
    elif name == "random choices":
        rng = random.Random(0)
        make_agent = lambda queue: lambda seen, policy: rng.randrange(LEVEL_COUNT)
    elif name != SCRIPTED:
        ppo = load_ppo(FOLDER / f"{name}.zip")
        make_agent = lambda queue: ppo

    runs = {scenario: [run(queue, policy, RULE, LIMITS, agent=make_agent(queue)) for queue in queues]
            for scenario, queues in traffic(TEST_SEEDS).items()}
    everything = [r for results in runs.values() for r in results]
    steps = sum(len(r.drains) for r in everything)
    return {
        "note": note,
        "costs": [mean_cost(results) for results in runs.values()],
        "steps": steps,
        "corrected": sum(r.corrections for r in everything) / steps,
        "highest": max(max(r.backlogs) for r in everything),
        "violations": sum(r.violations for r in everything),
    }


def row(label: str, result: dict, baseline: float) -> str:
    cost = mean(result["costs"])
    return (f"| {label} | " + " | ".join(f"{c:.1f}" for c in result["costs"]) +
            f" | {cost:.2f} | {100 * (cost / baseline - 1):+.1f}% | {100 * result['corrected']:.2f}% | "
            f"{result['highest']} | {result['violations']} |")


def main() -> None:
    seeds = sorted(path.stem for path in FOLDER.glob("*.zip"))
    names = [*REFERENCES, *seeds]
    with ProcessPoolExecutor(max_workers=6) as pool:
        results = dict(zip(names, pool.map(evaluate, names)))
    training = [json.loads((FOLDER / f"{seed}.json").read_text()) for seed in seeds]

    baseline = mean(results[SCRIPTED]["costs"])
    ppo = [mean(results[seed]["costs"]) for seed in seeds]
    wins = {name: sum(cost < mean(results[name]["costs"]) for cost in ppo) for name in REFERENCES[:3]}
    lines = [
        "# Fast loop report", "",
        "Written by `./run_ppo.sh`. Simulation only.", "",
        f"**PPO beats the scripted agent: {'YES' if wins[SCRIPTED] == len(seeds) else 'NO'}.** "
        f"{wins[SCRIPTED]} of {len(seeds)} agents cost less.", "",
        f"- PPO's mean cost: {mean(ppo):.2f} ± {stdev(ppo):.2f} over {len(seeds)} agents "
        f"({100 * (mean(ppo) / baseline - 1):+.1f}% against scripted).",
        f"- Agents that cost less than the best fixed policy: {wins['best fixed policy']} of "
        f"{len(seeds)}. Than the lookup table: {wins['lookup table']} of {len(seeds)}.", "",
        "## On the test traffic", "",
        "Mean cost per step: lower is better. \"Corrected\" is how often `safe_drain` raised",
        f"the choice. Every row covers {results[SCRIPTED]['steps']:,} steps; the limit `Q` is {POLICY.Q}.", "",
        "| Fast loop | " + " | ".join(SCENARIOS) + " | Mean | Against scripted | Corrected | "
        "Highest backlog | Steps over `Q` |",
        "|---" * (len(SCENARIOS) + 6) + "|",
        *(row(f"{name} ({results[name]['note']})" if results[name]["note"] else name,
              results[name], baseline) for name in REFERENCES),
        *(row(f"PPO agent {seed}", results[seed], baseline) for seed in seeds), "",
        "## While learning", "",
        "Here the choices are partly random, so more of them need correcting.", "",
        "| Agent | Steps | Corrected | Highest backlog |", "|---|---|---|---|",
        *(f"| {seed} | {t['steps']:,} | {100 * t['corrected']:.2f}% | {t['highest_backlog']} |"
          for seed, t in zip(seeds, training)),
    ]
    Path("results/ppo.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
