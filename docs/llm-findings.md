# What the first LLM test shows

Numbers: [laptop](../results/llm_laptop-nvidia-t500-4gb.md) and
[Radeon desktop](../results/llm_desktop-amd-rx5600-6gb.md).

**The two models are safe to use here, but neither is worth using yet.**

- **Safety held.** The backlog never passed `Q`. The gate refused 28% of the 3B model's
  proposals and 37% of the 7B's. Most would have set `s_max` below `a_max`, although
  the instructions forbid it. This is why the model is never trusted.
- **Both beat the fixed policy, and both lose to simpler choices.** Setting `s_min = 10`
  once by hand reserves the least capacity, followed by the scripted slow loop. The 7B
  is better than the 3B. Latency is the same for all, counted in whole 150 ms steps.
- **The models lower `s_min` slowly or not at all.** They start from 100 and often stop
  at a round number such as 50, well above the quietest traffic they were shown.
- **The 7B is close to the time limit on the laptop.** Its slowest answer took 29.8 s
  of the 30 s allowed. It does not fit fully on the 4 GB graphics card.

## The same 7B on a better graphics card

| | Laptop, NVIDIA T500, 4 GB | Desktop, Radeon RX 5600, 6 GB |
|---|---|---|
| Share of the model on the graphics card | 82% | 100% |
| Typical answer | 18.4 s | 3.4 s |
| Slowest answer | 29.8 s | 4.9 s |
| Accepted by the gate | 63% | 65% |
| Reserved capacity | 54.0 | 52.6 |

**A better card fixes the speed, not the choices.** The time limit is no longer a concern,
which leaves room for a larger model. The proposals are about as good as before, and still
lose to the scripted loop (41.8) and to `s_min = 10` (39.7).

The small difference in reserved capacity means nothing. Only 3 of 152 answers were word
for word the same on both machines, although the model, instructions and seeds were: the two
cards round numbers differently, and each answer changes what the model sees next.

The code was the same as for the laptop. The one difference: the test program ran on the
desktop itself instead of reaching it over the network.

## How far to trust these numbers

- **One run per model and machine:** 8 queues, 152 answers each, made-up traffic. Small differences
  mean nothing.
- **One part was repeated on the laptop.** A network stall lost 7 answers of the 7B model, all in the
  second "competing classes" queue. That queue was run again in full and only the new
  run counts. It came out worse: the scenario went from 39.6 to 49.8 reserved packets
  per step, and the 7B's mean from 51.4 to 54.0. The conclusions are the same either way.
- **The instructions were written once and not tuned.** Better instructions might help.
- **The goal is easy.** In this simulation one fixed low `s_min` is nearly ideal, which
  leaves a slow loop little to gain. It needs a harder goal, such as changing energy
  prices or a real cost for slow draining, before it can prove useful.
