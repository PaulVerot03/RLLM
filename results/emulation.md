# Emulated network report

Written by `./run_emulation.sh`. Real Linux queues and packets, emulated hosts.
Limits: `a_max` = 100 packets per 150 ms step, `Q` = 200.

## Do the proof's assumptions hold?

| Assumption | Result | Worst case | How often |
|---|---|---|---|
| At most `a_max` arrivals per step | **FAILS** | 109 arrivals | 808 of 19,168 steps (4.2%) |
| The chosen drain really happens | **FAILS** | 110 packets too few | 1,645 of 19,168 steps (8.6%) |
| **Result: the backlog never exceeds `Q`** | **FAILS** | 82 packets over | 145 of 19,168 steps (0.8%) |

## Each run

Margin is how far the backlog went above the model's worst case for that step.
`Q` would have to be set at least that much lower than the real limit.
The four stress runs always drain as little as the safety rule allows.

| Run | Most arrivals | Most missing drain | Over `Q` by | Steps over `Q` | Margin needed |
|---|---|---|---|---|---|
| sudden surge | 109 | 2 | 0 | 0 of 3196 | 9 |
| competing classes | 109 | 1 | 0 | 0 of 3196 | 0 |
| shifting load | 97 | 4 | 0 | 0 of 3196 | 0 |
| node failure | 109 | 55 | 0 | 0 of 3196 | 41 |
| steady stress, s_min = 1 | 106 | 12 | 1 | 2 of 1596 | 10 |
| steady stress, s_min = 10 | 106 | 7 | 6 | 25 of 1596 | 7 |
| stress with pauses, s_min = 1 | 109 | 110 | 82 | 74 of 1596 | 110 |
| stress with pauses, s_min = 10 | 109 | 12 | 9 | 44 of 1596 | 12 |

## Timing

- Step length: 145.6 to 154.0 ms, instead of 150.
- Reading the queues: typically 1.0 ms, at most 6.2 ms.
- From reading to the new drain being applied: typically 3.9 ms, at most 14.6 ms.
- From applied to packets leaving at the new rate, by the drain before the change:
  - 1 per step: typically 116 ms, at most 148 ms
  - 10 per step: typically 12 ms, at most 16 ms
  - 50 per step: typically 6 ms, at most 6 ms

## KPIs in the four scenarios

| Scenario | p95 latency | Loss | Reserved capacity | Proposals accepted |
|---|---|---|---|---|
| sudden surge | 147 ms | 3.9% | 52.4 packets/step | 8 of 12 |
| competing classes | 134 ms | 0.9% | 66.3 packets/step | 6 of 12 |
| shifting load | 148 ms | 0.0% | 59.9 packets/step | 12 of 12 |
| node failure | 148 ms | 0.2% | 54.7 packets/step | 12 of 12 |

Packets dropped by the switch queues themselves, over all runs: 0.
