# Stability report

Written by `./run.sh`. Simulation only: no real network, LLM or PPO agent.

## Safety: PASS

- Tests: 13 run, 0 failed.
- Backlog above Q in the scenarios: 0 of 1,280,000 steps checked.

## Proposals

| System | Proposals | Accepted | Rejected | Mean gate time |
|---|---|---|---|---|
| original rule + slow loop | 1520 | 0 | 1520 | 0.01 ms |
| backlog rule + slow loop | 1520 | 1520 | 0 | 0.31 ms |

## KPIs

Each cell is compared with the fixed policy. All systems see the same traffic.
Loss is what the upstream limiter cuts off above `a_max`.
Reserved capacity is the cost: lower is better.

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
