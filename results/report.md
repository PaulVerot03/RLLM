# Stability report

Written by `./run.sh`. Simulation only: no real network, LLM or PPO agent.

## Safety: PASS

- Tests: 27 run, 0 failed.
- Backlog above Q in the scenarios: 0 of 1,280,000 steps checked.

## Proposals

| System | Proposals | Accepted | Rejected | Mean gate time |
|---|---|---|---|---|
| original rule + slow loop | 1520 | 0 | 1520 | 0.02 ms |
| backlog rule + slow loop | 1520 | 1520 | 0 | 0.63 ms |

### Why the original rule rejects these proposals

Reasons given by the gate: 1520 x "s_min is below a_max".

The slow loop saves capacity by suggesting an `s_min` below `a_max`. The original
rule forbids exactly that, so every such proposal is unsafe under it by definition
and the gate is right to refuse. Its cheapest safe policy, `s_min = a_max`, is
already the starting one. The same proposals are safe under the backlog rule,
because there the floor rises with the backlog instead of being fixed by `s_min`.

## KPIs

Each cell is compared with the fixed policy. All systems see the same traffic.
Loss is what the upstream limiter cuts off above `a_max`.
Reserved capacity is the cost: lower is better.
Latency is counted in whole 150 ms steps, so differences inside a step are not visible.

### Sudden surge

| KPI | fixed policy | original rule + slow loop | backlog rule + slow loop | backlog rule, hand-tuned, no slow loop |
|---|---|---|---|---|
| p95 latency (ms) | 150.0 | 150.0 (same) | 150.0 (same) | 150.0 (same) |
| packet loss (%) | 4.0 | 4.0 (same) | 4.0 (same) | 4.0 (same) |
| goodput (packets/s per queue) | 230.4 | 230.4 (same) | 230.4 (same) | 230.4 (same) |
| reserved capacity (packets/step) | 100.0 | 100.0 (same) | 42.7 (better) | 40.2 (better) |
| worst recovery (steps) | 0.0 | 0.0 (same) | 0.0 (same) | 0.0 (same) |

### Competing classes

| KPI | fixed policy | original rule + slow loop | backlog rule + slow loop | backlog rule, hand-tuned, no slow loop |
|---|---|---|---|---|
| p95 latency (ms) | 150.0 | 150.0 (same) | 150.0 (same) | 150.0 (same) |
| packet loss (%) | 2.4 | 2.4 (same) | 2.4 (same) | 2.4 (same) |
| goodput (packets/s per queue) | 136.9 | 136.9 (same) | 136.9 (same) | 136.9 (same) |
| reserved capacity (packets/step) | 100.0 | 100.0 (same) | 29.5 (better) | 26.5 (better) |

### Shifting load

| KPI | fixed policy | original rule + slow loop | backlog rule + slow loop | backlog rule, hand-tuned, no slow loop |
|---|---|---|---|---|
| p95 latency (ms) | 150.0 | 150.0 (same) | 150.0 (same) | 150.0 (same) |
| packet loss (%) | 0.0 | 0.0 (same) | 0.0 (same) | 0.0 (same) |
| goodput (packets/s per queue) | 266.4 | 266.4 (same) | 266.4 (same) | 266.4 (same) |
| reserved capacity (packets/step) | 100.0 | 100.0 (same) | 49.1 (better) | 46.9 (better) |

### Node failure

| KPI | fixed policy | original rule + slow loop | backlog rule + slow loop | backlog rule, hand-tuned, no slow loop |
|---|---|---|---|---|
| p95 latency (ms) | 150.0 | 150.0 (same) | 150.0 (same) | 150.0 (same) |
| packet loss (%) | 0.2 | 0.2 (same) | 0.2 (same) | 0.2 (same) |
| goodput (packets/s per queue) | 257.6 | 257.6 (same) | 257.6 (same) | 257.6 (same) |
| reserved capacity (packets/step) | 100.0 | 100.0 (same) | 46.6 (better) | 46.2 (better) |
| worst recovery (steps) | 0.0 | 0.0 (same) | 0.0 (same) | 0.0 (same) |
