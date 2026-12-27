"""Compare real local models with the simpler slow loops.

Use ./run_llm.sh, which opens the connection to the server first.
Writes results/llm_MACHINE.md, and every model answer to results/llm_MACHINE.jsonl.

Each queue is saved as soon as it is finished. Running again reuses the saved
answers instead of asking the model, so an interrupted comparison can resume.
To ask a model again, delete its lines from the .jsonl file.
"""

import argparse
import json
import random
import urllib.request
from collections import Counter
from pathlib import Path

from pydantic import ValidationError

from run_all import HAND_TUNED, LIMITS, START
from stability.kpis import summarize
from stability.llm_slow_loop import LlmSlowLoop
from stability.policy import Proposal
from stability.rules import BacklogRule, OriginalRule
from stability.scenarios import SCENARIOS
from stability.simulation import run
from stability.slow_loop import Answer, Telemetry, scripted

RULES = {"backlog": BacklogRule(), "original": OriginalRule()}


def pick_queues(scenario: str) -> list[list[int]]:
    """The first and last node: the two kinds of node each scenario has. Seed 0."""
    nodes = SCENARIOS[scenario](random.Random(0))
    return [nodes[0], nodes[-1]]


class SavedAnswers:
    """Finished answers, kept in a file: one line per queue and model."""

    def __init__(self, path: Path):
        self.path = path
        self.lines = [json.loads(line) for line in path.open()] if path.exists() else []

    def find(self, key: dict) -> list[Answer] | None:
        for line in self.lines:
            if all(line[name] == value for name, value in key.items()):
                return [Answer(a["text"], a["seconds"]) for a in line["answers"]]
        return None

    def add(self, key: dict, result) -> None:
        answers = [{"text": a.text, "seconds": a.seconds, "decision": d.reason}
                   for a, d in zip(result.answers, result.decisions)]
        line = {**key, "answers": answers}
        self.lines.append(line)
        with self.path.open("a") as file:
            file.write(json.dumps(line) + "\n")


def replay(answers: list[Answer]):
    """A slow loop that repeats saved answers in order."""
    remaining = iter(answers)
    return lambda telemetry: next(remaining)


def stop_if_disconnected(model: LlmSlowLoop):
    """Ask the model, but end the comparison if the server cannot be reached.

    A lost connection must not be counted as the model failing to answer.
    """
    def ask(telemetry: Telemetry) -> Answer:
        answer = model(telemetry)
        if answer.text is None:
            try:
                urllib.request.urlopen(model.url + "/api/version", timeout=10).close()
            except OSError:
                raise SystemExit("Connection lost. Run again to resume.")
        return answer
    return ask


def warm_up(model: LlmSlowLoop) -> None:
    """Load the model before timing it. Loading may take longer than one period."""
    patient = LlmSlowLoop(model.model, model.url, timeout=300)
    answer = patient(Telemetry([1, 1], [1, 1], START, LIMITS, "none", "none yet"))
    if answer.text is None:
        raise SystemExit(f"{model.model} did not answer: is the server running?")
    print(f"{model.model} ready after {answer.seconds:.0f} s")


def is_well_formed(answer: Answer) -> bool:
    try:
        Proposal.model_validate_json(answer.text or "")
        return True
    except ValidationError:
        return False


def model_row(name: str, results: dict) -> str:
    runs = [r for scenario in SCENARIOS for r in results[scenario, name]]
    answers = [a for r in runs for a in r.answers]
    decisions = [d for r in runs for d in r.decisions]
    times = sorted(a.seconds for a in answers)
    valid = sum(is_well_formed(a) for a in answers)
    accepted = sum(d.accepted for d in decisions)
    late = sum(d.reason in ("no answer", "late answer") for d in decisions)
    return (f"| {name} | {len(answers)} | {times[len(times) // 2]:.1f} s | {times[-1]:.1f} s | "
            f"{valid / len(answers):.0%} | {accepted / len(answers):.0%} | {late} |")


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("models", nargs="+")
    options.add_argument("--machine", required=True, help="public label, used in file names")
    options.add_argument("--url", default="http://127.0.0.1:11435")
    options.add_argument("--rule", choices=RULES, default="backlog")
    args = options.parse_args()

    rule = RULES[args.rule]
    systems = {"fixed policy": (START, None), "scripted slow loop": (START, scripted)}
    if rule.policy_problem(HAND_TUNED, LIMITS) is None:
        systems["hand-set s_min = 10"] = (HAND_TUNED, None)
    for model in args.models:
        systems[model] = (START, LlmSlowLoop(model, args.url))

    saved = SavedAnswers(Path(f"results/llm_{args.machine}.jsonl"))
    results = {}
    for name, (policy, slow_loop) in systems.items():
        warm = False
        for scenario in SCENARIOS:
            results[scenario, name] = []
            for number, queue in enumerate(pick_queues(scenario)):
                key = {"machine": args.machine, "model": name, "rule": args.rule,
                       "scenario": scenario, "queue": number}
                chosen = slow_loop
                if name in args.models:
                    answers = saved.find(key)
                    if answers is None and not warm:
                        warm_up(slow_loop)
                        warm = True
                    chosen = replay(answers) if answers else stop_if_disconnected(slow_loop)
                result = run(queue, policy, rule, LIMITS, chosen)
                results[scenario, name].append(result)
                if name in args.models and answers is None:
                    saved.add(key, result)
            print(f"{name}: {scenario} done", flush=True)

    write_report(args, systems, results)


def write_report(args, systems: dict, results: dict) -> None:
    def cost(scenario, name):
        return summarize(scenario, results[scenario, name])["reserved capacity (packets/step)"]

    costs = {name: [cost(s, name) for s in SCENARIOS] for name in systems}
    means = {name: sum(row) / len(row) for name, row in costs.items()}
    violations = sum(r.violations for runs in results.values() for r in runs)
    lines = [
        "# LLM slow loop report", "",
        "Written by `./run_llm.sh`. The models are real; the network is simulated.", "",
        f"- Machine: {args.machine}.",
        f"- Safety rule: {args.rule}.",
        "- One run per model: 4 scenarios, 2 queues each, seed 0, temperature 0.",
        f"- Backlog above Q: {violations} steps, over all systems.",
        "", "## The models", "",
        "| Model | Answers | Median time | Slowest | Well formed | Accepted by the gate | Missing or late |",
        "|---|---|---|---|---|---|---|",
        *[model_row(model, results) for model in args.models],
        "", "## Reserved capacity (packets per step, lower is better)", "",
        "| System | " + " | ".join(SCENARIOS) + " | Mean |", "|---" * (len(SCENARIOS) + 2) + "|",
        *[f"| {name} | " + " | ".join(f"{c:.1f}" for c in costs[name]) + f" | {means[name]:.1f} |"
          for name in systems],
        "", "## Do the models beat the simpler choices?", ""]
    others = [name for name in systems if name not in args.models]
    for model in args.models:
        for other in others:
            verdict = "yes" if means[model] < means[other] else "**no**"
            lines.append(f"- {model} against {other}: {verdict} "
                         f"({means[model]:.1f} against {means[other]:.1f}).")
    lines += ["", "## p95 latency (ms)", "",
              "Counted in whole 150 ms steps, so differences inside a step are not visible.", "",
              "| System | " + " | ".join(SCENARIOS) + " |", "|---" * (len(SCENARIOS) + 1) + "|"]
    for name in systems:
        cells = [f"{summarize(s, results[s, name])['p95 latency (ms)']:.0f}" for s in SCENARIOS]
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    lines += ["", "## Gate decisions", ""]
    for model in args.models:
        reasons = Counter(d.reason for s in SCENARIOS for r in results[s, model] for d in r.decisions)
        lines.append(f"- {model}: " + ", ".join(f"{n} x {r}" for r, n in reasons.most_common()))
    suffix = "" if args.rule == "backlog" else f"_{args.rule}_rule"
    report = Path(f"results/llm_{args.machine}{suffix}.md")
    report.write_text("\n".join(lines) + "\n")
    print(f"Report: {report}")


if __name__ == "__main__":
    main()
