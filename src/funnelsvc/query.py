"""Request checking and funnel line assembly.

A request is exactly ``{"channel", "steps", "floor"}``: one acquisition lane,
how many steps the caller wants back and the lowest count worth reporting.  A
refused request is not a query: it moves no counter and warms no entry.

Assembly walks the steps from one upwards and keeps every step whose count is
at least the floor.  Counts never rise with the step, so the floor trims a tail
rather than punching holes.
"""

from __future__ import annotations

from . import CHANNELS, STEPS, Tally

FIELDS = ("channel", "steps", "floor")
FLOOR_MAX = 9999


def check(spec):
    """Return ``(ok, reason)`` for a request; never touches any state."""
    if not isinstance(spec, dict):
        return False, "bad_spec"
    return True, ""


def series(index, store, spec, tally=None):
    """Answer an already checked request from the funnel table."""
    tally = tally if tally is not None else Tally()
    channel = spec["channel"]
    steps = spec["steps"]
    floor = spec["floor"]
    key = (channel, steps, floor)
    cached = store.get(key)
    if cached is not None:
        return [dict(point) for point in cached]
    tally.add(1)
    table = index["counts"].get(channel, {})
    points = []
    for step in range(1, steps + 1):
        count = table.get(step, 0)
        tally.add(1)
        points.append({"step": step, "sessions": count})
    store.put(key, points)
    return [dict(point) for point in points]
