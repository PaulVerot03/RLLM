# Fast loop report

Written by `./run_ppo.sh`. Simulation only.

**PPO beats the scripted agent: NO.** 1 of 5 agents cost less.

- PPO's mean cost: 74.69 ± 0.88 over 5 agents (+0.8% against scripted).
- Agents that cost less than the best fixed policy: 0 of 5. Than the lookup table: 0 of 5.

## On the test traffic

Mean cost per step: lower is better. "Corrected" is how often `safe_drain` raised
the choice. Every row covers 320,000 steps; the limit `Q` is 200.

| Fast loop | sudden surge | competing classes | shifting load | node failure | Mean | Against scripted | Corrected | Highest backlog | Steps over `Q` |
|---|---|---|---|---|---|---|---|---|---|
| scripted agent | 71.2 | 46.1 | 93.5 | 85.6 | 74.09 | +0.0% | 0.00% | 84 | 0 |
| best fixed policy (`s_min` 10, `s_max` 160) | 71.0 | 45.4 | 92.5 | 84.9 | 73.45 | -0.9% | 0.00% | 84 | 0 |
| lookup table | 70.4 | 45.3 | 91.9 | 84.3 | 73.01 | -1.4% | 0.00% | 95 | 0 |
| planner | 70.3 | 45.2 | 91.7 | 84.2 | 72.88 | -1.6% | 0.00% | 107 | 0 |
| random choices | 115.7 | 98.4 | 130.5 | 126.3 | 117.74 | +58.9% | 19.80% | 108 | 0 |
| PPO agent 1 | 71.9 | 47.6 | 92.8 | 85.6 | 74.46 | +0.5% | 0.00% | 97 | 0 |
| PPO agent 2 | 71.8 | 48.0 | 93.2 | 85.7 | 74.67 | +0.8% | 0.00% | 99 | 0 |
| PPO agent 3 | 71.4 | 46.2 | 93.0 | 85.1 | 73.93 | -0.2% | 0.05% | 108 | 0 |
| PPO agent 4 | 71.4 | 47.6 | 92.7 | 85.1 | 74.20 | +0.1% | 0.00% | 99 | 0 |
| PPO agent 5 | 71.3 | 52.3 | 95.5 | 85.6 | 76.18 | +2.8% | 1.11% | 108 | 0 |

## While learning

Here the choices are partly random, so more of them need correcting.

| Agent | Steps | Corrected | Highest backlog |
|---|---|---|---|
| 1 | 1,003,520 | 1.83% | 108 |
| 2 | 1,003,520 | 2.31% | 108 |
| 3 | 1,003,520 | 5.35% | 108 |
| 4 | 1,003,520 | 4.51% | 108 |
| 5 | 1,003,520 | 3.25% | 108 |
