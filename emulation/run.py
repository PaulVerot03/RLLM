"""Run one scenario on the emulated network. Called by sandbox.sh, as root.

    python -m emulation.run "sudden surge" OUTPUT.json
    python -m emulation.run "steady stress, s_min = 1" OUTPUT.json
"""

import json
import random
import sys
import tempfile
import time

from emulation.control_loop import control
from emulation.network import Network
from emulation.units import STEP_SECONDS
from run_all import LIMITS, START
from stability.policy import Policy
from stability.rules import BacklogRule
from stability.scenarios import SCENARIOS

KEEP_EVERY = 5      # every 5th step of a scenario: the same shape in 2 minutes
STRESS_STEPS = 400  # 1 minute
STRESS = {  # name: (policy, chance that a node pauses for one step)
    "steady stress, s_min = 1": (Policy(s_min=1, s_max=200, Q=200), 0),
    "steady stress, s_min = 10": (Policy(s_min=10, s_max=200, Q=200), 0),
    "stress with pauses, s_min = 1": (Policy(s_min=1, s_max=200, Q=200), 0.2),
    "stress with pauses, s_min = 10": (Policy(s_min=10, s_max=200, Q=200), 0.2),
}


def main(name: str, output: str) -> None:
    rng = random.Random(0)
    stress = name in STRESS
    if stress:
        # Every node offers more than the limiter allows. After a pause, the
        # limiter lets a small extra burst through.
        policy, pause = STRESS[name]
        traffic = [[0 if rng.random() < pause else 150 for _ in range(STRESS_STEPS)]
                   for _ in range(4)]
    else:
        policy = START
        traffic = [node[::KEEP_EVERY] for node in SCENARIOS[name](rng)]
    steps = len(traffic[0])

    network = Network(LIMITS.a_max, first_drain=policy.s_max)
    try:
        with tempfile.TemporaryDirectory() as folder:
            start = time.monotonic() + 3
            end = start + steps * STEP_SECONDS + 2
            python = f"{sys.executable} -m emulation.traffic"
            processes = [network.sink.popen(f"{python} receive {folder}/latency.json {end}")]
            for i, node in enumerate(network.nodes):
                with open(f"{folder}/{i}.json", "w") as file:
                    json.dump(traffic[i], file)
                processes.append(node.popen(f"{python} send {folder}/{i}.json {start}"))
            result = control(network, start, steps, policy, BacklogRule(), LIMITS,
                             use_slow_loop=not stress, lazy=stress)
            for process in processes:
                _, errors = process.communicate(timeout=30)
                if process.returncode:
                    raise RuntimeError(errors.decode())
            with open(f"{folder}/latency.json") as file:
                result["latency_ms"] = json.load(file)
    finally:
        network.stop()
    result.update(name=name, offered=[sum(node) for node in traffic])
    with open(output, "w") as file:
        json.dump(result, file)


if __name__ == "__main__":
    main(*sys.argv[1:])
