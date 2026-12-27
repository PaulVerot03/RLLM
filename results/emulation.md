# Emulated network report

Written by `./run_emulation.sh`. Real Linux queues and packets, emulated hosts.
Every run was repeated with 5 seeds. The bounds were fixed before running.

## With the margins: PASS

87,860 control steps, over all queues.

| What the proof says or assumes | Bound | Worst seen | Violations |
|---|---|---|---|
| **The backlog never exceeds `Q`** | 200 packets | 115 packets | none |
| Backlog at a control step | 169 packets | 113 packets | none |
| Arrivals per step | 100 packets | 94 packets | none |
| Drain missing beyond the allowed loss | 0 packets | 0 packets | none |
| Step longer or shorter than 150 ms | 10 ms | 5.872 ms | none |
| From reading to new drain applied | 20 ms | 17.14 ms | none |

## Each run

The control is the setup before the fixes. It is expected to fail.

| Run | Setup | Highest backlog | Steps over `Q` | Highest at a control step |
|---|---|---|---|---|
| sudden surge | margins | 94 | 0 of 15,980 | 93 |
| competing classes | margins | 100 | 0 of 15,980 | 100 |
| shifting load | margins | 93 | 0 of 15,980 | 91 |
| node failure | margins | 88 | 0 of 15,980 | 86 |
| steady | margins | 113 | 0 of 7,980 | 112 |
| pauses | margins | 114 | 0 of 7,980 | 113 |
| late start | margins | 115 | 0 of 7,980 | 112 |
| pauses | control | 298 | 186 of 7,980 | 298 |
| late start | control | 303 | 456 of 7,980 | 303 |

## How late a queue speeds up

- From 1 packets per step: typically 117 ms, at most 151 ms
- From 10 packets per step: typically 9 ms, at most 14 ms
- From 50 packets per step: typically 6 ms, at most 6 ms

## What the margins cost

Simulated on the same traffic, with the scripted loops.

| Scenario | Reserved before | Reserved now | Loss before | Loss now |
|---|---|---|---|---|
| sudden surge | 55.7 | 54.2 | 3.9% | 6.1% |
| competing classes | 44.5 | 45.0 | 2.4% | 7.7% |
| shifting load | 64.7 | 64.6 | 0.0% | 0.2% |
| node failure | 58.8 | 58.3 | 0.2% | 0.3% |

p95 latency measured with the margins: sudden surge 149 ms, competing classes 162 ms, shifting load 149 ms, node failure 149 ms.

Slow loop proposals: 240 accepted.
Packets dropped by the switch queues themselves: 0.
