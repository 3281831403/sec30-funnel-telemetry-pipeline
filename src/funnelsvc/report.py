"""Run summary.

The summary carries exactly the eleven fixed entries below.  Nothing in it
depends on the clock, so two runs over one batch render the same text.
"""

from __future__ import annotations

import json

from . import __version__

FIELDS = ("accepted", "rejected", "reject_reasons", "records", "sessions",
          "queries", "hits", "cache_hits", "cache_misses", "top_channels", "version")

TOP_N = 3


def collect(state):
    """Collect the counters for one run."""
    stats = state["stats"]
    index = state["index"]
    session_counts = index["sessions"]
    ranked = sorted(session_counts.items(), key=lambda item: (-item[1], item[0]))
    return {
        "accepted": int(stats.get("accepted", 0)),
        "rejected": int(stats.get("rejected", 0)),
        "reject_reasons": {
            code: int(count)
            for code, count in sorted(stats.get("reject_reasons", {}).items())
        },
        "records": len(state["records"]),
        "sessions": int(sum(session_counts.values())),
        "queries": int(stats.get("queries", 0)),
        "hits": int(stats.get("hits", 0)),
        "cache_hits": int(state["cache"].hits),
        "cache_misses": int(state["cache"].misses),
        "top_channels": [channel for channel, count in ranked if count][:TOP_N],
        "version": __version__,
    }


def render(report):
    """Render a summary as text."""
    return json.dumps(report, indent=1, sort_keys=True)
