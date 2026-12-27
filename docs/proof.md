# Why the backlog stays under its limit

## The model

At every step, in this order (`stability/queue_model.py`):

1. the fast loop sees the backlog `q` and chooses the drain `s`;
2. up to `s` packets leave;
3. `a` new packets arrive.

```
next q = max(0, q - s) + a
```

The drain is chosen **before** the arrivals are known, so it must be safe for the
worst arrivals possible.

## What we assume

These come from outside. The code cannot prove them.

- **Arrivals never exceed `a_max` in one step.** `a_max` is a fixed limit enforced
  upstream by a limiter. It is not an estimate from recent traffic.
- **The network does what the model says:** the chosen drain is really applied, the
  measured backlog is the real one, and steps are regular.
- **The queue starts at or below `Q`.**

Every accepted policy also has `Q >= a_max`.

## The hard guarantee: `q <= Q`, always

It is enough to show that one step starting at or below `Q` ends at or below `Q`.
Repeating the step then covers all time. There are two ways a step can go.

**The queue empties** (`s >= q`). Only the new arrivals remain, and
`a <= a_max <= Q`. This is the same for both rules.

**The queue does not empty** (`s < q`). Then `next q = q - s + a`.

- *Original rule, `s >= a_max`.* The drain is at least the arrivals, so the backlog
  cannot grow. It was at or below `Q`, so it still is.
- *Backlog rule, `s >= q + a_max - Q`.* Put that into the equation:
  `next q <= q - (q + a_max - Q) + a = Q - a_max + a <= Q`.

Both rules therefore give the hard guarantee. ∎

**The backlog rule asks for no more than necessary.** While the queue is not emptied,
draining one packet less than its floor would let a worst burst pass `Q`.

## A preset level always meets the floor

The fast loop can only pick preset levels, so one of them must reach the floor.

- Original rule: the lowest level is `s_min`, which is the floor.
- Backlog rule: when `q <= Q`, the floor is at most `max(s_min, a_max)`. The highest
  level is exactly `s_max`, and an accepted policy has `s_max >= s_min` and
  `s_max >= a_max`.

If the agent asks for a level under the floor, `safe_drain` moves up to the first
level that meets it.

## Changing the policy

Neither proof uses which policy was active before. A change is safe when the new
policy obeys the rule **and the backlog at that moment is at or below the new `Q`**.
The gate checks both. No waiting time between changes is needed.

## The average backlog

**Original rule.** Once the queue has emptied, which includes starting empty, it
empties at every later step, because `q <= a_max <= s`. The backlog is then simply the
latest arrivals, so its average is the average arrivals. The written `B/ε` bound also
holds, provided the drain has a fixed ceiling for all policies (here `link_share`),
but it is much looser.

> The worked example in the stability framework needs correcting. It uses
> `a_max = 100`, average arrivals of 60 and `B = 50`. But `B` is half the average of
> `s² + a²`, which here is at least `(100² + 60²) / 2 = 6800`. The bound is therefore
> at least `6800 / 40 = 170` packets, not 1.25. The true average is about 60.

**Backlog rule.** The `B/ε` proof does **not** carry over. It needs the drain to beat
average arrivals at every backlog, and this rule allows a slow drain while the queue
is low. A simpler bound replaces it. From the two cases above, every step gives

```
next q <= (Q - a_max) + a
```

Averaging over time, with `Q` constant:

```
average backlog <= Q - (a_max - average arrivals)
```

With the project's `ε = a_max - average arrivals`, that is `Q - ε`. It needs only the
assumptions above and that average arrivals exist; no variance condition is needed.
If `Q` changes over time, use its average.

## Proven, tested, or neither

| Claim | Status |
|---|---|
| `q <= Q` for both rules, with any agent and any accepted policy changes | Proven above. Also checked for every case in a small world, and in long random runs |
| A preset level always meets the floor | Proven above, and checked the same way |
| Average backlog bounds | Proven above. The backlog rule's bound is also checked in one long run |
| The backlog rule reserves less capacity than the fixed policy | Simulated only, on made-up traffic |
| A real limiter and switch queue behave like the model | **Not exactly.** Under stress the backlog passed `Q`. See [`emulation.md`](emulation.md) |
| Real radios and ESP32 nodes behave like the model | **Not tested yet** (milestone 5) |
| The LLM makes good choices | Measured in `results/llm_*.md`. Safety does not depend on it |
| The PPO agent makes good choices | **Not tested yet** (milestone 4). Safety does not depend on it |
