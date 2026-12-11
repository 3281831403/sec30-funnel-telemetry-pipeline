"""Step funnels over one title's telemetry.

The shapes below are the frozen contract:

    Record  = {"id": int, "stamp": int, "session": str, "step": int,
               "player": str, "channel": str}
    Point   = {"step": int, "sessions": int}
    Request = {"channel": str, "steps": int, "floor": int}

A session is credited to the channel of its earliest event; the tie between two
events stamped alike falls to the lexicographically smaller channel name, so the
credit never depends on the order the lines arrived in.  A session reaches the
highest step any of its events names.

Work is billed to the tally a caller passes; without one the stage bills a
throw-away tally, so no figure survives a call.
"""

from __future__ import annotations

__all__ = ["Tally", "CHANNELS", "STEPS", "__version__"]

__version__ = "4"

CHANNELS = ("organic", "promo", "referral", "event")
STEPS = 6


class Tally:
    """Accumulates abstract work units for one call."""

    __slots__ = ("units",)

    def __init__(self):
        self.units = 0

    def add(self, amount=1):
        amount = int(amount)
        if amount > 0:
            self.units += amount

    def reset(self):
        self.units = 0

    def __repr__(self):  # pragma: no cover - debugging aid
        return "Tally(units=%d)" % self.units
