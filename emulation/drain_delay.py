"""How long after a change does a queue really drain at the new rate?

    python -m emulation.drain_delay OUTPUT.json     (called by sandbox.sh)

Fill a queue that drains slowly, speed it up at a random moment, and time the
first packet that leaves after the switch says the new rate is applied.
"""

import json
import random
import sys
import time

from emulation.network import NODES, Network
from emulation.units import STEP_SECONDS

SLOW_DRAINS = [1, 10, 50]
FAST_DRAIN = 200
TRIALS = 10  # per slow drain, on each of the four queues


def main(output: str) -> None:
    rng = random.Random(0)
    network = Network(limiter_rate=100, first_drain=FAST_DRAIN)
    delays = {slow: [] for slow in SLOW_DRAINS}
    try:
        start = time.monotonic() + 1
        # A steady supply of packets keeps every queue from running empty.
        steps = round(len(SLOW_DRAINS) * TRIALS * 1.0 / STEP_SECONDS) + 20
        with open("/run/openvswitch/supply.json", "w") as file:
            json.dump([100] * steps, file)
        for node in network.nodes:
            node.popen(f"{sys.executable} -m emulation.traffic send /run/openvswitch/supply.json {start}")
        time.sleep(1.5)
        for slow in SLOW_DRAINS:
            for _ in range(TRIALS):
                network.set_drains([slow] * NODES)
                time.sleep(0.4 + rng.random() * STEP_SECONDS)
                network.set_drains([FAST_DRAIN] * NODES)
                delays[slow] += time_to_first_packets(network)
                time.sleep(0.3)
    finally:
        network.stop()
    with open(output, "w") as file:
        json.dump(delays, file)


def time_to_first_packets(network: Network) -> list[float]:
    """Milliseconds until each queue has sent something at the new rate."""
    applied = time.monotonic()
    before = [sent for _, sent, _ in network.read_queues()]
    delays = [None] * NODES
    while None in delays and time.monotonic() < applied + 1:
        now = [sent for _, sent, _ in network.read_queues()]
        for i in range(NODES):
            if delays[i] is None and now[i] >= before[i] + 2:
                delays[i] = 1000 * (time.monotonic() - applied)
    if None in delays:
        raise RuntimeError("a queue sent nothing for a second: was it empty?")
    return delays


if __name__ == "__main__":
    main(sys.argv[1])
