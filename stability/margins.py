"""How far a real network can be from the model, and the margin that covers it.

docs/proof.md, "On a real network", derives every formula here. Amounts are packets,
times are milliseconds. Nothing in this file comes from an observed backlog.
"""

import math

# Chosen: we set these ourselves.
STEP = 150
A_MAX = 100
LIMITER_BURST = 10      # packets the limiter lets through at once after a pause
LOWEST_S_MIN = 10       # no policy may drain slower than this

# Time budgets: measured on the test machine, then rounded up. Not guaranteed by it.
STEP_SLIP = 10          # a step may be this much longer or shorter (measured: 5)
APPLY_DELAY = 20        # from reading the backlog to the new rate being set (measured: 19)

# The limiter's rate, so that rate and burst together stay within a_max in the longest step.
LIMITER_RATE = (A_MAX - LIMITER_BURST) / (STEP + STEP_SLIP)  # packets per millisecond

# A new rate starts late: it must be set, and the packet before it was still timed at the
# old rate, which is at least LOWEST_S_MIN packets per step.
LATE_START = APPLY_DELAY + STEP / LOWEST_S_MIN

# Part of a step's drain that may be lost, because of the late start and a short step.
LOST_SHARE = (LATE_START + STEP_SLIP) / STEP

# Packets that may arrive before the new drain has any effect, plus one already leaving.
PEAK_MARGIN = math.ceil(LIMITER_BURST + LIMITER_RATE * LATE_START + 1)

# Extra room so that a drain that loses LOST_SHARE still gets the backlog down in time.
DRAIN_MARGIN = math.ceil((A_MAX + 1) / (1 - LOST_SHARE) - A_MAX)
