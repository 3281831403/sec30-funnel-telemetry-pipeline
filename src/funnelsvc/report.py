"""Run summary."""

from __future__ import annotations

import json

from . import CHANNELS, __version__

FIELDS = ("accepted", "rejected", "reject_reasons", "records", "sessions",
          "queries", "hits", "cache_hits", "cache_misses", "top_channels", "version")

TOP_N = 3


def _top_channels(state):
    sessions = state["index"]["sessions"]
    ranked = sorted(CHANNELS, key=lambda name: (-sessions.get(name, 0), name))
    return [name for name in ranked if sessions.get(name, 0)][:TOP_N]


def collect(state):
    """Collect the counters for one run."""
    stats = state["stats"]
    sessions = state["index"]["sessions"]
    return {
        "accepted": int(stats.get("accepted", 0)),
        "rejected": int(stats.get("rejected", 0)),
        "reject_reasons": {
            code: int(count)
            for code, count in sorted(stats.get("reject_reasons", {}).items())
        },
        "records": len(state["records"]),
        "sessions": sum(int(sessions.get(channel, 0)) for channel in CHANNELS),
        "queries": int(stats.get("queries", 0)),
        "hits": int(stats.get("hits", 0)),
        "cache_hits": int(state["cache"].hits),
        "cache_misses": int(state["cache"].misses),
        "top_channels": _top_channels(state),
        "version": __version__,
    }


def render(report):
    """Render a summary as text."""
    return json.dumps(report, indent=1, sort_keys=True)
