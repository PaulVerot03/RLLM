"""The data passed around: the fixed limits, the policy, and a proposed change."""

from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict


@dataclass(frozen=True)
class Limits:
    """Facts about one queue's surroundings. Nothing in the system may change them."""

    a_max: int       # most packets that can arrive in one step, enforced upstream
    link_share: int  # most packets this queue may drain in one step
    buffer_max: int  # most packets the switch can physically hold for this queue


class Policy(BaseModel):
    """The rulebook for one queue. The slow loop may propose changes to it."""

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    s_min: int  # slowest drain level, in packets per step
    s_max: int  # fastest drain level, in packets per step
    Q: int      # the backlog must never exceed this


class ProposedChanges(BaseModel):
    """None means: keep the current value."""

    model_config = ConfigDict(strict=True, extra="forbid")

    s_min: int | None = None
    s_max: int | None = None
    Q: int | None = None


class Proposal(BaseModel):
    """What the slow loop sends. The reasoning is kept for people, never used."""

    model_config = ConfigDict(strict=True, extra="forbid")

    reasoning: str
    proposed_changes: ProposedChanges
