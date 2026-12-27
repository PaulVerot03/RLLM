"""The one equation everything rests on.

In every control step, in this order:
  1. the fast loop sees the backlog and chooses how many packets to drain,
  2. those packets leave,
  3. new packets arrive.

All amounts are whole packets, so the arithmetic is exact.
"""


def next_backlog(backlog: int, drain: int, arrivals: int) -> int:
    return max(0, backlog - drain) + arrivals
