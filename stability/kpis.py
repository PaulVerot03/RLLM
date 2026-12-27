"""Turn simulation results into the KPIs of the project documents."""

from collections import Counter

from stability.scenarios import EVENT_END, EVENT_START

STEP_MS = 150
DISTURBANCE_END = {"sudden surge": EVENT_END, "node failure": EVENT_END + 50}


def percentile_95(delays: Counter) -> int:
    """The delay, in steps, that 95% of delivered packets did not exceed."""
    needed = 0.95 * sum(delays.values())
    seen = 0
    for delay in sorted(delays):
        seen += delays[delay]
        if seen >= needed:
            return delay
    raise ValueError("no packet was delivered")


def recovery_steps(backlogs: list[int], end: int) -> int:
    """Steps after the disturbance until the backlog is back in its earlier range."""
    usual_peak = max(backlogs[:EVENT_START])
    for step in range(end, len(backlogs)):
        if backlogs[step] <= usual_peak:
            return step - end
    return len(backlogs) - end


def summarize(scenario: str, results: list) -> dict[str, float]:
    """KPIs over all queues and seeds of one scenario."""
    delays = sum((r.delays for r in results), Counter())
    steps = sum(len(r.drains) for r in results)
    kpis = {
        "p95 latency (ms)": percentile_95(delays) * STEP_MS,
        "packet loss (%)": 100 * sum(r.limiter_drops for r in results)
                           / sum(r.offered for r in results),
        "goodput (packets/s per queue)": sum(delays.values()) / (steps * STEP_MS / 1000),
        "reserved capacity (packets/step)": sum(sum(r.drains) for r in results) / steps,
    }
    if scenario in DISTURBANCE_END:
        end = DISTURBANCE_END[scenario]
        kpis["worst recovery (steps)"] = max(recovery_steps(r.backlogs, end) for r in results)
    return kpis
