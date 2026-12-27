# The learning fast loop (PPO)

The fast loop picks one of 10 preset drain levels at every step. So far a simple script
did this. Here an agent learns to do it. **Safety does not depend on it:** `safe_drain`
raises any choice that is too low, exactly as before, and the gate is unchanged.

## PPO in one minute

The agent is a small neural network. It sees the state of its queue and gives each level
a probability. At first the choices are random. After each batch of steps, choices that
turned out better than expected become more likely, and worse ones less likely. PPO's
particular idea is to change the network only a little each time, so that one lucky batch
cannot ruin what it has learned.

## What it sees, does and aims for

| | From the project documents | Added here, as assumptions |
|---|---|---|
| Sees | Backlog, arrivals in the last step, room left under `Q`, last drain | The current price. Without it, the agent could not react to it |
| Does | One of 10 levels, log-spaced from `s_min` to `s_max` | |
| Reward | `-(alpha x backlog + beta x cost(rate))` | The exact formula below |
| Network | Stable-Baselines3, two hidden layers of 64 | |

```
cost of one step = 2 x (average packets waiting) + price x (packets reserved)
```

The price is 1, 0.5, 1, then 2, for 2.5 minutes each. The formula, the weight 2 and the
prices were fixed in an earlier study, before any result, and have not been tuned.

Other assumptions: the policy stays fixed at `s_min = 10`, `s_max = 200`, `Q = 200`. The
limiter passes at most 84 packets per step, as the safety margins require.

## The comparison, written before training

Numbers: [`results/ppo.md`](../results/ppo.md).

| Fast loop | What it is | Mean cost | Against scripted |
|---|---|---|---|
| Scripted agent | The slowest level that empties the queue | 74.09 | |
| Best fixed policy | The same, with the best `s_min` and `s_max` found by search | 73.45 | -0.9% |
| Lookup table | The best level for each backlog and price, computed exactly from typical traffic | 73.01 | -1.4% |
| Planner | Knows all future traffic. Nothing with these levels can do better | 72.88 | -1.6% |

**PPO has little to win: at most 1.6%.** The scripted agent is already nearly ideal. And a
lookup table, which needs no learning, gets most of that gain.

**How we will judge it.** PPO beats the scripted agent only if all 5 trained agents have a
lower mean cost on the test traffic. Whatever happens, it is also compared with the best
fixed policy and the table, which are simpler.

**Training plan.** 5 agents, each with its own seed and 1,000,000 steps. They learn on
traffic made with seeds 1000 to 1019, and are tested on seeds 0 to 4. Settings are the
library's defaults, except: 16 queues at a time, 256 steps per batch from each, a discount of
0.95, and episodes of 500 steps. They will not be changed after seeing test results.
