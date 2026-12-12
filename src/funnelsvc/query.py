"""Request checking and funnel line assembly.

A request is exactly ``{"channel", "steps", "floor"}``: one acquisition lane,
how many steps the caller wants back and the lowest count worth reporting.  A
refused request is not a query: it moves no counter and warms no entry.

Assembly walks the steps from one upwards and keeps every step whose count is
at least the floor.  Counts never rise with the step, so the floor trims a tail
rather than punching holes.

The store keeps one growing line per channel: a shorter request is a prefix of
a longer one, and extending a line only bills the steps that were not already
folded.  Every read hands out a fresh copy, so a caller that rewrites what it
received cannot move a later answer, whatever order the requests arrive in.
"""

from __future__ import annotations

from . import CHANNELS, STEPS, Tally

FIELDS = ("channel", "steps", "floor")
FLOOR_MAX = 9999


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def check(spec):
    """Return ``(ok, reason)`` for a request; never touches any state."""
    if not isinstance(spec, dict):
        return False, "bad_spec"
    if set(spec) != set(FIELDS):
        return False, "bad_spec"
    channel = spec["channel"]
    steps = spec["steps"]
    floor = spec["floor"]
    if not isinstance(channel, str) or channel not in CHANNELS:
        return False, "bad_channel"
    if not _is_int(steps) or not 1 <= steps <= STEPS:
        return False, "bad_steps"
    if not _is_int(floor) or not 0 <= floor <= FLOOR_MAX:
        return False, "bad_floor"
    return True, ""


def series(index, store, spec, tally=None):
    """Answer an already checked request from the funnel table."""
    tally = tally if tally is not None else Tally()
    channel = spec["channel"]
    steps = spec["steps"]
    floor = spec["floor"]
    cached = store.get(channel)
    if cached is not None and len(cached) >= steps:
        return [dict(point) for point in cached[:steps]
                if point["sessions"] >= floor]
    tally.add(1)
    table = index["counts"].get(channel, {})
    line = cached if cached is not None else []
    for step in range(len(line) + 1, steps + 1):
        tally.add(1)
        line.append({"step": step, "sessions": table.get(step, 0)})
    store.put(channel, line)
    return [dict(point) for point in line if point["sessions"] >= floor]
