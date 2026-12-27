"""Run one scenario or stress test on the emulated network. Called by run_all.sh.

    python -m emulation.run "sudden surge" SEED margins
    python -m emulation.run "late start" SEED control
"""

import json
import random
import sys
import tempfile
import time

from emulation.control_loop import control
from emulation.network import Network
from emulation.plan import KEEP_EVERY, SETUPS, STRESS
from emulation.units import STEP_SECONDS
from run_all import LIMITS, START
from stability.scenarios import SCENARIOS


def main(name: str, seed: str, setup: str) -> None:
    rng = random.Random(int(seed))
    rule, limiter_rate, stress_policy = SETUPS[setup]
    stress = name in STRESS
    if stress:
        policy = stress_policy
        traffic = [STRESS[name](rng) for _ in range(4)]
    else:
        policy = START
        traffic = [node[::KEEP_EVERY] for node in SCENARIOS[name](rng)]
    steps = len(traffic[0])

    network = Network(limiter_rate, first_drain=policy.s_max)
    try:
        with tempfile.TemporaryDirectory() as folder:
            start = time.monotonic() + 3
            end = start + steps * STEP_SECONDS + 2
            python = f"{sys.executable} -m emulation.traffic"
            processes = [network.sink.popen(f"{python} receive {folder}/latency.json {end}")]
            for i, node in enumerate(network.nodes):
                with open(f"{folder}/{i}.json", "w") as file:
                    json.dump(traffic[i], file)
                begin = start + rng.random() * STEP_SECONDS  # out of step with the control loop
                processes.append(node.popen(f"{python} send {folder}/{i}.json {begin}"))
            result = control(network, start, steps, policy, rule, LIMITS,
                             use_slow_loop=not stress, lazy=stress)
            for process in processes:
                _, errors = process.communicate(timeout=30)
                if process.returncode:
                    raise RuntimeError(errors.decode())
            with open(f"{folder}/latency.json") as file:
                result["latency_ms"] = json.load(file)
    finally:
        network.stop()
    result.update(name=name, setup=setup, offered=[sum(node) for node in traffic])
    with open(f"raw/{name}, {setup}, {seed}.json", "w") as file:
        json.dump(result, file)


if __name__ == "__main__":
    main(*sys.argv[1:])
