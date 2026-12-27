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

**In the four scenarios the backlog never passed `Q`. In the stress tests it did, by up
to 82 packets.** The proof's algebra is not wrong: two of its assumptions do not hold
exactly on a real queue.

1. **The limiter lets through more than `a_max` in some steps: up to 109 instead of
   100.** It holds the right average, but after a pause it allows a burst of 10 packets
   on top. Any limiter of this common type does this. Clocks also slip by a few
   milliseconds, which moves a packet or two into the next step.
2. **A new drain rate can start late.** The switch applies it in about 4 ms, but a queue
   that was draining very slowly first waits for its next packet to be due at the *old*
   rate. From 1 packet per step that takes up to a full step (148 ms). From 10 per step
   it is at most 16 ms. This caused the worst case: a queue at rate 1 was told to speed
   up, sent 1 packet instead of 111, and reached 282 with a limit of 200.

This can happen in normal use too. In "node failure" the scripted slow loop lowered
`s_min` to 1 while a node was silent, and a later speed-up came 55 packets short. The
backlog stayed under `Q` only because the queue was not nearly full.

**The gate noticed the first problem by itself.** It refused 10 of 48 proposals because
replaying recent traffic, which included steps above 100, would have passed `Q`.

## What would make the guarantee hold

These changes are proposals. They are **not made or tested yet**.

| Change | Why |
|---|---|
| Set the limiter so that its rate *plus* its burst stays within `a_max` | Then arrivals per step stay within what the proof assumes, apart from clock slips |
| Never allow `s_min` below 10 | Keeps the late start to about a tenth of a step |
| Give the rule a `Q` lower than the real limit | Absorbs what remains. With `s_min` = 10 the worst seen was 12 packets, so 188 instead of 200 |

With `s_min` = 1 the margin would have to be 110 packets. `Q` would then be 90, below
`a_max`, which the rule does not allow. So the `s_min` limit is needed, not optional.
The margins are the worst seen in these runs, not proven limits. The proof should be
extended with a late start and a burst before claiming the guarantee for a real network.

## How to run it

```
./run_emulation.sh
```

It takes about four minutes and asks for the server's root password, because Open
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
- **Four stress tests**, 1 minute each. Every node sends more than allowed, with or
  without pauses, and the fast loop always drains as little as the rule permits. This is
  where a weakness shows.
- **A drain delay test**, which times how soon a queue really speeds up.

## Units

Every packet is 1000 bytes with headers, so 100 packets per step is 5.33 Mbit/s. All
conversions are in `emulation/units.py`. One trap: the switch's limiter does not count
the 14-byte Ethernet header, but its queues do. Ignoring that lets 1.4% too much in.

## Limits of this test

- One run of each kind, on one machine. Hosts are emulated: no radio, no ESP32.
- The backlog is read about every 10 ms, so a shorter peak could be missed.
- The control loop talks to the switch directly. An OpenFlow controller such as os-ken
  is not used yet, and would probably add delay.
