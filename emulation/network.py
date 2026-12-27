"""The emulated network: four nodes, one switch, one receiver.

    n1 --limiter--\\
    n2 --limiter--- switch --[one queue per node]-- sink
    n3 --limiter--/
    n4 --limiter-/

The limiter is Open vSwitch's ingress policer: it drops packets above a rate.
The queues are Open vSwitch QoS queues, which are Linux HTB classes underneath.
"""

import json
import math
import subprocess

from mininet.net import Mininet
from mininet.node import OVSSwitch

from emulation.units import LIMITER_BYTES, bits_per_second, packets
from stability.margins import LIMITER_BURST

NODES = 4
LINK_BITS = 100_000_000
SINK_PORT = f"s1-eth{NODES + 1}"


def run(*command: str) -> str:
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


class Network:
    def __init__(self, limiter_rate: float, first_drain: int):
        """`limiter_rate` is in packets per step."""
        self.net = Mininet(controller=None, switch=OVSSwitch, autoSetMacs=True, autoStaticArp=True)
        switch = self.net.addSwitch("s1", failMode="standalone")
        self.nodes = [self.net.addHost(f"n{i + 1}") for i in range(NODES)]
        self.sink = self.net.addHost("sink")
        for host in [*self.nodes, self.sink]:
            self.net.addLink(host, switch)
            # Without this, hosts send small IPv6 packets of their own.
            host.cmd("sysctl -w net.ipv6.conf.all.disable_ipv6=1")
        self.net.start()
        self.add_limiters(limiter_rate)
        self.add_queues(first_drain)

    def add_limiters(self, packets_per_step: float) -> None:
        """Round down, so the limiter never allows more than asked."""
        rate = math.floor(bits_per_second(packets_per_step, LIMITER_BYTES) / 1000)
        # Open vSwitch counts 1024 bits in a kilobit here, but 1000 for the rate.
        burst = math.floor(LIMITER_BURST * LIMITER_BYTES * 8 / 1024)
        for i in range(NODES):
            run("ovs-vsctl", "set", "interface", f"s1-eth{i + 1}",
                f"ingress_policing_rate={rate}",
                f"ingress_policing_burst={burst}")

    def add_queues(self, drain: int) -> None:
        rate = bits_per_second(drain)
        command = ["ovs-vsctl", "--", "set", "port", SINK_PORT, "qos=@qos",
                   "--", "--id=@qos", "create", "qos", "type=linux-htb",
                   f"other-config:max-rate={LINK_BITS}",
                   *[f"queues:{i + 1}=@q{i + 1}" for i in range(NODES)]]
        for i in range(NODES):
            command += ["--", f"--id=@q{i + 1}", "create", "queue",
                        f"other-config:min-rate={rate}", f"other-config:max-rate={rate}"]
        self.queue_ids = run(*command).split()[1:]  # the first id is the QoS itself
        for i in range(NODES):
            run("ovs-ofctl", "add-flow", "s1", f"in_port={i + 1},actions=set_queue:{i + 1},output:{NODES + 1}")

    def set_drains(self, drains: list[int]) -> None:
        """Returns once the switch has applied the new rates."""
        command = ["ovs-vsctl"]
        for queue_id, drain in zip(self.queue_ids, drains):
            rate = bits_per_second(drain)
            command += ["--", "set", "queue", queue_id,
                        f"other-config:min-rate={rate}", f"other-config:max-rate={rate}"]
        run(*command)

    def read_queues(self) -> list[tuple[int, int, int]]:
        """For each node: packets waiting, packets sent so far, packets dropped so far."""
        classes = {c["handle"]: c["stats"]
                   for c in json.loads(run("tc", "-j", "-s", "class", "show", "dev", SINK_PORT))}
        stats = [classes[f"1:{i + 2:x}"] for i in range(NODES)]  # OVS queue n is class n + 1
        return [(packets(s["backlog"]), packets(s["bytes"]), s["drops"]) for s in stats]

    def stop(self) -> None:
        self.net.stop()
