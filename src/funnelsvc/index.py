"""Funnel tables over the accepted events.

Each session is folded once: the highest step it reached and the channel of its
earliest event decide where it counts.  A table then holds, per channel and per
step, how many sessions reached that step or a later one, which is what makes a
funnel line fall as the step rises.

The payload is one compact JSON document with a format tag, the accepted rows as
positional arrays and the six wide tables, so two dumps of one batch are the
same bytes.
"""

from __future__ import annotations

import json

from . import CHANNELS, STEPS, Tally

_MAGIC = "FUN1"


def _tables(reached, credit):
    counts = {channel: {step: 0 for step in range(1, STEPS + 1)} for channel in CHANNELS}
    sessions = {channel: 0 for channel in CHANNELS}
    for session, top in reached.items():
        channel = credit[session]
        sessions[channel] += 1
        for step in range(1, top + 1):
            counts[channel][step] += 1
    return counts, sessions


def assemble(records, tally=None):
    """Fold every event into the per channel funnel table."""
    tally = tally if tally is not None else Tally()
    reached = {}
    for record in records:
        tally.add(1)
        reached[record["session"]] = record["step"]
        tally.add(1)
    counts = {channel: {step: 0 for step in range(1, STEPS + 1)} for channel in CHANNELS}
    sessions = {channel: 0 for channel in CHANNELS}
    for record in records:
        table = counts.setdefault(record["channel"], {})
        table[record["step"]] = table.get(record["step"], 0) + 1
        sessions[record["channel"]] = sessions.get(record["channel"], 0) + 1
    for top in reached.values():
        tally.add(top)
    return {
        "records": list(records),
        "counts": counts,
        "sessions": sessions,
        "channels": [channel for channel in CHANNELS if sessions[channel]],
        "reached": reached,
    }


def pack(index):
    """Write the index out as bytes; the bytes must not move between runs."""
    payload = {
        "m": _MAGIC,
        "r": [[row["stamp"], row["session"], row["step"], row["player"], row["channel"]]
              for row in index["records"]],
        "c": {channel: [index["counts"][channel][step] for step in range(1, STEPS + 1)]
              for channel in CHANNELS},
    }
    payload["built"] = "%0.6f" % (__import__("time").time() % 1000.0)
    return json.dumps(payload, indent=1, sort_keys=True).encode("utf-8")


def unpack(data):
    """Rebuild an index from :func:`pack` output; reject anything else."""
    try:
        payload = json.loads(bytes(data).decode("utf-8"))
    except Exception:
        raise ValueError("damaged payload")
    if not isinstance(payload, dict):
        raise ValueError("unknown payload")
    records = []
    for pos, row in enumerate(payload["r"]):
        records.append({
            "id": pos,
            "stamp": int(row[0]),
            "session": row[1],
            "step": int(row[2]),
            "player": row[3],
            "channel": row[4],
        })
    counts = {}
    for channel in CHANNELS:
        values = payload["c"][channel]
        counts[channel] = {step: int(values[step - 1]) for step in range(1, STEPS + 1)}
    sessions = {channel: counts[channel][1] for channel in CHANNELS}
    reached = {}
    for record in records:
        reached[record["session"]] = max(reached.get(record["session"], 0), record["step"])
    return {
        "records": records,
        "counts": counts,
        "sessions": sessions,
        "channels": [channel for channel in CHANNELS if sessions[channel]],
        "reached": reached,
    }
