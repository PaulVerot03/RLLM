# Fast loop report

Written by `python -m learning.compare`. Simulation only.

## Mean cost per step (lower is better)

| Fast loop | sudden surge | competing classes | shifting load | node failure | Mean | Against scripted | Corrected | Over `Q` |
|---|---|---|---|---|---|---|---|---|
| scripted agent | 71.2 | 46.1 | 93.5 | 85.6 | 74.09 | +0.0% | 0.00% | 0 |
| scripted agent, best fixed policy (10 to 160) | 71.0 | 45.4 | 92.5 | 84.9 | 73.45 | -0.9% | 0.00% | 0 |
| lookup table | 70.4 | 45.3 | 91.9 | 84.3 | 73.01 | -1.4% | 0.00% | 0 |
| planner that knows the future | 70.3 | 45.2 | 91.7 | 84.2 | 72.88 | -1.6% | 0.00% | 0 |
