"""Collects the five trained agents and their test traffic for the page: agents.json.

python3 agents.py    (needs numpy and pydantic, but not PyTorch)
Also replays the whole test and compares it with results/ppo.md, which PyTorch produced.
"""

import base64
import io
import json
import pickle
import sys
import zipfile
from collections import OrderedDict
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from learning import references                                      # noqa: E402
from learning.setup import LIMITER, LIMITS, POLICY, RULE, TEST_SEEDS, TRAIN_SEEDS, mean_cost, traffic  # noqa: E402
from stability.fast_loop import drain_levels                        # noqa: E402
from stability.simulation import run                                # noqa: E402

LAYERS = ["mlp_extractor.policy_net.0", "mlp_extractor.policy_net.2", "action_net"]


def weights(path: Path) -> dict[str, np.ndarray]:
    """Reads the numbers from a PyTorch file. Refuses anything in it that is not plain data."""
    outer = zipfile.ZipFile(path)
    inner = zipfile.ZipFile(io.BytesIO(outer.read("policy.pth")))
    folder = inner.namelist()[0].split("/")[0]

    class Reader(pickle.Unpickler):
        def find_class(self, module, name):
            known = {("torch._utils", "_rebuild_tensor_v2"): lambda data, start, shape, *_: data[start:start + int(np.prod(shape))].reshape(shape),
                     ("torch", "FloatStorage"): "float32", ("collections", "OrderedDict"): OrderedDict}
            return known[module, name]

        def persistent_load(self, key):
            return np.frombuffer(inner.read(f"{folder}/data/{key[2]}"), dtype=np.float32)

    return Reader(io.BytesIO(inner.read(f"{folder}/data.pkl"))).load()


def agent(layers):
    """The trained network: two layers with tanh, then one score per level. The highest score wins."""
    (w1, b1), (w2, b2), (w3, b3) = layers
    known = {}

    def choose(seen, policy):
        if seen not in known:
            x = np.array([seen.backlog / LIMITS.a_max, seen.arrivals / LIMITS.a_max, (policy.Q - seen.backlog) / LIMITS.a_max,
                          seen.last_drain / LIMITS.a_max, seen.price], dtype=np.float32)
            known[seen] = int((w3 @ np.tanh(w2 @ np.tanh(w1 @ x + b1) + b2) + b3).argmax())
        return known[seen]
    return choose


def text(numbers: np.ndarray) -> str:
    return base64.b64encode(numbers.tobytes()).decode()


agents, tests = {}, traffic(TEST_SEEDS)
report = (REPO / "results/ppo.md").read_text()
for path in sorted((REPO / "results/ppo").glob("*.zip")):
    found = weights(path)
    layers = [(found[f"{name}.weight"], found[f"{name}.bias"]) for name in LAYERS]
    runs = [[run(queue, POLICY, RULE, LIMITS, agent=agent(layers)) for queue in queues] for queues in tests.values()]
    flat, costs = [r for group in runs for r in group], [mean_cost(group) for group in runs]
    steps = sum(len(r.drains) for r in flat)
    row = (f"| PPO agent {path.stem} | " + " | ".join(f"{c:.1f}" for c in costs) + f" | {np.mean(costs):.2f} |",
           f"{100 * sum(r.corrections for r in flat) / steps:.2f}% | {max(max(r.backlogs) for r in flat)} | {sum(r.violations for r in flat)} |")
    line = next(x for x in report.splitlines() if x.startswith(f"| PPO agent {path.stem} "))
    assert line.startswith(row[0]) and line.endswith(row[1]), (line, row)
    print(f"agent {path.stem}: same as results/ppo.md in {steps:,} steps")
    agents[path.stem] = {"weights": text(np.concatenate([part.astype("<f4").ravel() for layer in layers for part in layer])),
                         "cost": round(float(np.mean(costs)), 2), "check": [mean_cost([group[2 if number == 1 else 0]]) for number, group in enumerate(runs)]}

known = [queue for queues in traffic(TRAIN_SEEDS[:5]).values() for queue in queues]
table = references.lookup_table(known, POLICY)
Path(__file__).with_name("agents.json").write_text(json.dumps({
    "levels": drain_levels(POLICY), "limiter": LIMITER, "aim": RULE.aim(POLICY), "Q": POLICY.Q, "burst": LIMITS.a_max,
    "agents": agents,
    "table": {str(price): [int(level) for level in levels[:LIMITER + 25]] for price, levels in table.items()},
    # One queue per scenario, with the first test seed, after the limiter. One byte per step.
    "traffic": {name: text(np.array(queues[2 if name == "competing classes" else 0], dtype=np.uint8)) for name, queues in tests.items()},
}))
