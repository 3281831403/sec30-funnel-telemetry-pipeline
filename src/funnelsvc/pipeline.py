"""End to end wiring for one funnel sweep.

``build`` turns a batch of raw lines into the state every later call works
against; ``funnel`` answers one request; ``summarize`` and ``text`` expose the
run summary.  A refused request never reaches the table stage, so it cannot
move a counter or warm the store.
"""

from __future__ import annotations

from . import Tally
from . import cache as cache_mod
from . import index as index_mod
from . import ingest as ingest_mod
from . import query as query_mod
from . import report as report_mod

DEFAULT_CAPACITY = 4


def build(lines, capacity=DEFAULT_CAPACITY, tally=None):
    """Build the state for a batch of raw lines."""
    tally = tally if tally is not None else Tally()
    if not hasattr(lines, "__len__"):
        lines = list(lines)
    records, reasons = ingest_mod.read(lines, tally)
    index_obj = index_mod.assemble(records, tally)
    capacity = int(capacity)
    return {
        "capacity": capacity,
        "records": records,
        "index": index_obj,
        "cache": cache_mod.Store(capacity),
        "tally": Tally(),
        "stats": {
            "seen": len(lines),
            "accepted": len(records),
            "rejected": len(lines) - len(records),
            "reject_reasons": reasons,
            "queries": 0,
            "hits": 0,
        },
    }


def funnel(state, spec):
    """Answer one request; ``{"ok": bool, "reason": str, "points": [...]}``."""
    ok, reason = query_mod.check(spec)
    if not ok:
        return {"ok": False, "reason": reason, "points": []}
    points = query_mod.series(state["index"], state["cache"], spec, state["tally"])
    state["stats"]["queries"] += 1
    state["stats"]["hits"] += len(points)
    return {"ok": True, "reason": "", "points": points}


def summarize(state):
    """Return the run summary for a state."""
    return report_mod.collect(state)


def text(state):
    """Return the rendered run summary for a state."""
    return report_mod.render(report_mod.collect(state))
