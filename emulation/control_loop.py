"""The control loop on the emulated network. Same rule, gate and loops as before."""

import threading
import time
from dataclasses import asdict, dataclass

from emulation.network import NODES, Network
from emulation.units import STEP_SECONDS
from stability import gate
from stability.fast_loop import choose_level, safe_drain
from stability.policy import Limits, Policy
from stability.simulation import SLOW_LOOP_EVERY
from stability.slow_loop import Telemetry, scripted


@dataclass
class Step:
    """One queue at one control step. Amounts are packets, times are seconds."""

    read_at: float      # when the measurement was finished
    read_took: float
    applied_at: float   # when the switch had applied the new drain
    backlog: int
    sent_so_far: int
    dropped_so_far: int
    drain: int          # chosen for this step
    Q: int
    expected: int       # the highest backlog the rule expects to read
    beyond_rule: bool   # backlog so high that no level meets the floor


class BacklogWatcher(threading.Thread):
    """Reads the queues between control steps, to catch peaks inside a step."""

    def __init__(self, network: Network):
        super().__init__(daemon=True)
        self.network, self.running, self.samples = network, True, []

    def run(self) -> None:
        while self.running:
            backlogs = [q for q, _, _ in self.network.read_queues()]
            self.samples.append((time.monotonic(), backlogs))
            time.sleep(0.01)

    def stop(self) -> None:
        self.running = False
        self.join()


def control(network: Network, start: float, steps: int, policy: Policy, rule,
            limits: Limits, use_slow_loop: bool, lazy: bool) -> dict:
    """`lazy` always asks for the slowest level, so only the safety floor acts."""
    policies = [policy] * NODES
    history = [[] for _ in range(NODES)]
    decisions = []
    watcher = BacklogWatcher(network)
    watcher.start()

    for number in range(steps):
        time.sleep(max(0, start + number * STEP_SECONDS - time.monotonic()))
        began = time.monotonic()
        readings = network.read_queues()
        read_at = time.monotonic()

        if use_slow_loop and number > 0 and number % SLOW_LOOP_EVERY == 0:
            for i in range(NODES):
                recent = history[i][-SLOW_LOOP_EVERY:]
                arrivals = arrivals_between(recent)
                answer = scripted(Telemetry(arrivals, [s.backlog for s in recent],
                                            policies[i], limits, "", "", rule.lowest_s_min))
                decision = gate.review(answer.text, policies[i], readings[i][0],
                                       arrivals, rule, limits)
                policies[i] = decision.policy
                decisions.append(decision.reason)

        drains, beyond = [], []
        for (backlog, _, _), current in zip(readings, policies):
            wanted = 0 if lazy else choose_level(backlog, current)
            try:
                drains.append(safe_drain(wanted, backlog, current, rule, limits))
                beyond.append(False)
            except RuntimeError:  # the model says this cannot happen: drain at full speed
                drains.append(current.s_max)
                beyond.append(True)
        network.set_drains(drains)
        applied_at = time.monotonic()

        for i, (backlog, sent, dropped) in enumerate(readings):
            history[i].append(Step(read_at, read_at - began, applied_at, backlog, sent,
                                   dropped, drains[i], policies[i].Q,
                                   rule.highest_start(policies[i]), beyond[i]))
    watcher.stop()
    return {"steps": [[asdict(s) for s in queue] for queue in history],
            "samples": watcher.samples, "decisions": decisions}


def arrivals_between(steps: list[Step]) -> list[int]:
    """Packets that joined the queue between each pair of readings."""
    return [after.backlog + after.sent_so_far + after.dropped_so_far
            - before.backlog - before.sent_so_far - before.dropped_so_far
            for before, after in zip(steps, steps[1:])]
