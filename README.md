# RLLM

An IoT network that tunes itself, with a guarantee that it never lets a queue
overflow as long as arrivals respect a known ceiling. A fast agent adjusts drain rates, a slow local LLM suggests better rules,
and a small mechanical gate refuses any unsafe suggestion.

**Status: milestone 4.** The safety rule is proven, and holds in simulation and on an
emulated network with real queues ([`docs/emulation.md`](docs/emulation.md)). A fast agent
trained with PPO is safe but does not beat the simple script, so the script stays the
default ([`docs/ppo.md`](docs/ppo.md)).

## Run it

```
./run.sh
```

This runs the tests and the four traffic scenarios, then writes
[`results/report.md`](results/report.md). It was tested with Python 3.14. The first run
creates `.venv` and installs the only dependency, Pydantic.

To compare real local models, set up the server ([`docs/server.md`](docs/server.md)),
then run `./run_llm.sh`. It writes a report for that machine, such as
[`results/llm_laptop-nvidia-t500-4gb.md`](results/llm_laptop-nvidia-t500-4gb.md), and
logs every model answer in a `.jsonl` file beside it.
What the results mean: [`docs/llm-findings.md`](docs/llm-findings.md).

To train the learning fast agent and compare it, run `./run_ppo.sh`. It writes
[`results/ppo.md`](results/ppo.md).

To see it all live, build the web page in [`dashboard/`](dashboard/README.md). You type a goal, an
LLM proposes settings, and the gate decides.

To test on real Linux queues, run `./run_emulation.sh`. It writes
[`results/emulation.md`](results/emulation.md).

## How it works

```
   traffic -> limiter -> QUEUE -> drained packets
                         |   ^
                 backlog |   | drain, never below the floor
                         v   |
                       FAST LOOP  (every 150 ms)
                             ^
                             | policy: s_min, s_max, Q
                           GATE  -- unsafe? keep the old policy
                             ^
                             | proposal
                       SLOW LOOP  (every 30 s)
```

- **Limiter:** never lets more than `a_max` packets into the queue in one step.
- **Policy:** the slowest and fastest drain allowed, and the backlog limit `Q`.
- **Fast loop:** picks one of 10 preset drain levels. `safe_drain` raises the choice if
  it is below the safety floor.
- **Slow loop:** proposes policy changes. It is never trusted: an invalid, late or
  missing answer keeps the old policy.
- **Gate:** checks the format, the safety rule, the current backlog, and a replay of
  recent traffic. All must pass.

## The two safety rules

| | Original | Backlog |
|---|---|---|
| Drain at least | `a_max`, always | `q + a_max - Q`: more as the queue fills |
| Backlog stays under `Q` | Yes, proven | Yes, proven |
| The fast loop's choice matters | No: from an empty queue, the backlog is the same whatever it does | Yes |

The project uses the backlog rule. The original stays available for comparison. Both
use the same small interface in `stability/rules.py`, so switching is one word.
The proofs, assumptions and limits are in [`docs/proof.md`](docs/proof.md).

## Where things are

Read the files in this order.

| File in `stability/` | Purpose |
|---|---|
| `queue_model.py` | The one equation |
| `policy.py` | Limits, policy and proposal |
| `rules.py` | The two safety rules, and the one with margins for a real network |
| `margins.py` | The size of those margins |
| `fast_loop.py` | Drain levels and the enforced floor |
| `gate.py` | Accept or reject a proposal |
| `slow_loop.py` | What a slow loop receives and returns, and a scripted one |
| `llm_slow_loop.py` | The LLM version |
| `scenarios.py` | The four traffic patterns |
| `simulation.py` | Puts it all together |
| `kpis.py` | Latency, loss, goodput, cost, recovery |
| `costs.py` | The cost that the learning agent tries to lower |

The learning fast agent is in `learning/`: read `setup.py`, then `environment.py`.
The emulated network is in `emulation/`: read `network.py`, then `control_loop.py`.

Tests are in `tests/`. `test_known_flaws.py` reproduces the flaws found in the first
design.

## What the simulation cannot tell you

- **Latency is counted in whole steps.** A packet that waits 20 ms or 140 ms counts as
  one step, so a slower drain may add real delay that these results do not show.
- **Traffic is made up**, and amounts are packets, not bytes. Goodput is therefore in
  packets per second, not Mbit/s.
- **Cost means reserved capacity.** Energy and changing prices are not modelled.
- **Each queue has a fixed share of the link.** Queues do not lend capacity to each other.
