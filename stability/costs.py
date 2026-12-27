"""What one step costs: packets that wait, and capacity reserved at a changing price.

    cost of one step = WAITING_WEIGHT * waiting + price * drain

The shape comes from the project's reward, -(alpha * q + beta * cost(rate)).
docs/ppo.md lists which choices are assumptions. They were fixed before any result.
"""

PHASE_STEPS = 1000                 # a price lasts 2.5 minutes
PRICES = [1.0, 0.5, 1.0, 2.0]      # normal, cheap, normal, expensive
WAITING_WEIGHT = 2.0


def price_at(step: int) -> float:
    return PRICES[step // PHASE_STEPS % len(PRICES)]


def waiting(backlog: int, drain: int) -> float:
    """Average number of packets waiting during one step, seen from inside it.

    Packets leave one after another at a steady pace. New arrivals join at the
    end of the step, as in queue_model.py.
    """
    if drain >= backlog:
        return backlog * backlog / (2 * drain)  # empties early, then nobody waits
    return backlog - drain / 2


def step_cost(backlog: int, drain: int, price: float) -> float:
    return WAITING_WEIGHT * waiting(backlog, drain) + price * drain

