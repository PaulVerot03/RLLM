# The learning fast loop (PPO)

**Result: PPO is safe here, but not worth using. It does not beat the scripted loop.**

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

## The plan, written before training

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

## Results

| Fast loop | Mean cost | Against scripted |
|---|---|---|
| Random choices | 117.74 | +58.9% |
| **PPO, mean of 5 agents** | **74.69 ± 0.88** | **+0.8%** |
| Scripted agent | 74.09 | |
| Best fixed policy | 73.45 | -0.9% |
| Lookup table | 73.01 | -1.4% |
| Planner that knows the future | 72.88 | -1.6% |

- **Only 1 of 5 agents beat the scripted agent, by 0.2%.** The worst was 2.8% more
  expensive. None beat the best fixed policy or the lookup table.
- **The agents did learn.** Random choices cost 59% more than the script. PPO closed that
  gap from nothing, but not the last percent.
- **Safety never depended on it.** No step went over `Q`, during learning or testing. The
  highest backlog was 108 of 200, even with random choices.
- **`safe_drain` was needed.** It raised 20% of random choices and 2 to 5% of choices during
  learning. Of the trained agents' choices, it raised none for three agents, 0.05% for
  one and 1.1% for the worst.

**What this means.** With one queue and this cost, the best action depends almost only on
the backlog and the price. That is a small table, which can be computed exactly and read by
a person. Learning would need a problem where the table becomes too large or the traffic
model is unknown, such as queues that share one link.

## Limits

- Simulation only, with made-up traffic. Training and test traffic are different, but come
  from the same four scenarios.
- One set of training settings, chosen in advance. Others might do better. They were not
  tried, because choosing them by test results would make the comparison unfair, and at
  most 1.6% could be gained.
- The "random choices" row was added after the first results, only to show the scale.

## How to run it

```
./run_ppo.sh
```

It trains the 5 agents on this computer's processor and takes about five minutes. The
trained agents are in `results/ppo/`. In the code, read `learning/setup.py`, then
`environment.py`, `train.py`, `references.py` and `compare.py`.
