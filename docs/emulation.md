# The emulated network

The proof makes assumptions about the network. This test checks them on real Linux
queues carrying real packets between emulated hosts.

```
n1 --limiter--\
n2 --limiter--- switch --[one queue per node]-- sink
n3 --limiter--/          ^                 |
n4 --limiter-/           | drain rates     | backlog
                         +-- control loop <+
                          (every 150 ms, same rule and gate as before)
```

Numbers: [`results/emulation.md`](../results/emulation.md).

## What we learned

**With the safety margins, the backlog never passed `Q`, in any of 35 runs.** The worst
was 115 packets for a limit of 200, over 87,860 control steps. The bound was written down
before the runs, and every assumption behind it held in every step.

**Without the margins, the same traffic still breaks the limit.** The old setup reached
303 packets, and was over the limit in 456 of 7,980 steps of the hostile test. So the
margins made the difference, not easier traffic.

### Why the first version failed

The first test showed two assumptions that do not hold exactly on a real queue:

1. **The limiter let a burst through.** It held the right average, but after a pause it
   allowed 10 packets on top.
2. **A new drain rate could start late.** A queue first sends its next packet at the *old*
   rate. From 1 packet per step that takes up to a full step (151 ms). From 10 per step it
   is at most 16 ms.

### What we changed

| Change | Why |
|---|---|
| The limiter's rate *plus* its burst stays within `a_max` | Arrivals per step stay within what the proof assumes |
| The gate refuses `s_min` below 10 | Keeps the late start short |
| The rule aims below the real `Q` | Absorbs what remains |

The size of each margin is derived in [`proof.md`](proof.md), not fitted to these results.

### What it costs

- **Reserved capacity: almost nothing.** On average 55.5 packets per step instead of 55.9.
- **More packets refused at the entrance: 3.6% instead of 1.6% on average**, and 7.7%
  instead of 2.4% in the worst scenario. The limiter must be slower to leave room for its
  burst: 84 packets per step instead of 100.

These figures are simulated on the same traffic, with the scripted loops.

### How to read this result

- **The bound is cautious.** It assumes that every delay is at its worst, in every step.
  That never happened, so the backlog stayed far below 200. The margins could perhaps be
  smaller, but only with a better argument, not because this test went well.
- **It is not proof that a computer is never late.** The slowest rate change took 17.1 ms
  of the 20 ms allowed. A busier machine could exceed that, and the proof would then say
  nothing about that moment.

## How to run it

```
./run_emulation.sh
```

It takes about 17 minutes and asks for the server's root password, because Open
vSwitch and Mininet need root. First install the packages on the server, once:

```
apt-get install openvswitch-switch mininet
```

and fill in `server/settings` as described in [`server.md`](server.md).

**It does not touch the server's own network.** Each run gets its own network,
processes and private Open vSwitch (`emulation/sandbox.sh`). All of it disappears when
the run ends.

## The runs

- **Four scenarios**, with the scripted fast and slow loops. They use every 5th step of
  the simulated traffic, so 10 minutes fit in 2 with the same shape.
- **Three stress tests**, 1 minute each. Every node sends more than allowed, and the fast
  loop always drains as little as the rule permits. "Late start" is aimed at the weak
  point: silence until the queue drains slowly, then a flood.
- **The control**: two of the stress tests with the old setup, which should fail.
- Each of these is repeated with 5 seeds, 45 runs in all.
- **A drain delay test**, which times how soon a queue really speeds up.

## Units

Every packet is 1000 bytes with headers, so 100 packets per step is 5.33 Mbit/s. All
conversions are in `emulation/units.py`. One trap: the switch's limiter does not count
the 14-byte Ethernet header, but its queues do. Ignoring that lets 1.4% too much in.

## Limits of this test

- One machine, and short runs. Hosts are emulated: no radio, no ESP32.
- The backlog is read about every 10 ms, so a shorter peak could be missed.
- The control loop talks to the switch directly. An OpenFlow controller such as os-ken
  is not used yet, and would probably add delay.
