# LLM slow loop report

Written by `./run_llm.sh`. The models are real; the network is simulated.

- Machine: laptop-nvidia-t500-4gb.
- Safety rule: backlog.
- One run per model: 4 scenarios, 2 queues each, seed 0, temperature 0.
- Backlog above Q: 0 steps, over all systems.

## The models

| Model | Answers | Median time | Slowest | Well formed | Accepted by the gate | Missing or late |
|---|---|---|---|---|---|---|
| qwen2.5:3b-instruct-q4_K_M | 152 | 4.9 s | 7.5 s | 100% | 72% | 0 |
| qwen2.5:7b-instruct-q4_K_M | 152 | 18.4 s | 29.8 s | 100% | 63% | 0 |

## Reserved capacity (packets per step, lower is better)

| System | sudden surge | competing classes | shifting load | node failure | Mean |
|---|---|---|---|---|---|
| fixed policy | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| scripted slow loop | 42.7 | 29.8 | 49.2 | 45.4 | 41.8 |
| hand-set s_min = 10 | 40.2 | 26.8 | 47.1 | 44.9 | 39.7 |
| qwen2.5:3b-instruct-q4_K_M | 62.8 | 71.3 | 92.6 | 56.0 | 70.7 |
| qwen2.5:7b-instruct-q4_K_M | 51.5 | 49.8 | 60.5 | 54.1 | 54.0 |

## Do the models beat the simpler choices?

- qwen2.5:3b-instruct-q4_K_M against fixed policy: yes (70.7 against 100.0).
- qwen2.5:3b-instruct-q4_K_M against scripted slow loop: **no** (70.7 against 41.8).
- qwen2.5:3b-instruct-q4_K_M against hand-set s_min = 10: **no** (70.7 against 39.7).
- qwen2.5:7b-instruct-q4_K_M against fixed policy: yes (54.0 against 100.0).
- qwen2.5:7b-instruct-q4_K_M against scripted slow loop: **no** (54.0 against 41.8).
- qwen2.5:7b-instruct-q4_K_M against hand-set s_min = 10: **no** (54.0 against 39.7).

## p95 latency (ms)

Counted in whole 150 ms steps, so differences inside a step are not visible.

| System | sudden surge | competing classes | shifting load | node failure |
|---|---|---|---|---|
| fixed policy | 150 | 150 | 150 | 150 |
| scripted slow loop | 150 | 150 | 150 | 150 |
| hand-set s_min = 10 | 150 | 150 | 150 | 150 |
| qwen2.5:3b-instruct-q4_K_M | 150 | 150 | 150 | 150 |
| qwen2.5:7b-instruct-q4_K_M | 150 | 150 | 150 | 150 |

## Gate decisions

- qwen2.5:3b-instruct-q4_K_M: 110 x accepted, 34 x s_max is below a_max: a full queue could not be kept under Q, 7 x Q is below a_max: one burst could overflow an empty queue, 1 x need 1 <= s_min <= s_max
- qwen2.5:7b-instruct-q4_K_M: 96 x accepted, 46 x s_max is below a_max: a full queue could not be kept under Q, 10 x Q is below a_max: one burst could overflow an empty queue
