"""Request checking and funnel line assembly.

A request is exactly ``{"channel", "steps", "floor"}``: one acquisition lane,
how many steps the caller wants back and the lowest count worth reporting.  A
refused request is not a query: it moves no counter and warms no entry.

Assembly walks the steps from one upwards and keeps every step whose count is
at least the floor.  Counts never rise with the step, so the floor trims a tail
rather than punching holes and a shorter line is always a prefix of a longer
one.
"""

from __future__ import annotations

from . import CHANNELS, STEPS, Tally

FIELDS = ("channel", "steps", "floor")
FIELDS_SET = frozenset(FIELDS)
FLOOR_MAX = 9999


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def check(spec):
    """Return ``(ok, reason)`` for a request; never touches any state."""
    if not isinstance(spec, dict):
        return False, "bad_spec"
    if set(spec) != FIELDS_SET:
        return False, "bad_fields"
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
    key = (channel, steps, floor)
    cached = store.get(key)
    if cached is not None:
        return cached
    table = index["counts"].get(channel, {})
    points = []
    for step in range(1, steps + 1):
        count = table.get(step, 0)
        tally.add(1)
        if count >= floor:
            points.append({"step": step, "sessions": count})
    store.put(key, points)
    return [dict(point) for point in points]
