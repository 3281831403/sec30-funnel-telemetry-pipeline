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


def _empty_counts():
    return {channel: {step: 0 for step in range(1, STEPS + 1)} for channel in CHANNELS}


def _tables(reached, credit):
    counts = _empty_counts()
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
    credit = {}
    for record in records:
        tally.add(1)
        session = record["session"]
        step = record["step"]
        if step > reached.get(session, 0):
            reached[session] = step
        key = (record["stamp"], record["channel"])
        if session not in credit or key < credit[session]:
            credit[session] = key
    counts = _empty_counts()
    sessions = {channel: 0 for channel in CHANNELS}
    for session, top in reached.items():
        tally.add(1)
        channel = credit[session][1]
        sessions[channel] += 1
        for step in range(1, top + 1):
            counts[channel][step] += 1
    return {
        "records": records,
        "counts": counts,
        "sessions": sessions,
        "channels": [channel for channel in CHANNELS if sessions[channel]],
        "reached": reached,
    }


def pack(index):
    """Write the index out as bytes; the bytes must not move between runs."""
    rows = index["records"]
    session_names = sorted({row["session"] for row in rows})
    player_names = sorted({row["player"] for row in rows})
    session_pos = {name: pos for pos, name in enumerate(session_names)}
    player_pos = {name: pos for pos, name in enumerate(player_names)}
    channel_pos = {name: pos for pos, name in enumerate(CHANNELS)}
    payload = {
        "m": _MAGIC,
        "s": session_names,
        "p": player_names,
        "r": [[int(row["stamp"]), session_pos[row["session"]], int(row["step"]),
               player_pos[row["player"]], channel_pos[row["channel"]]]
              for row in rows],
        "c": [[int(index["counts"][channel][step]) for step in range(1, STEPS + 1)]
              for channel in CHANNELS],
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def unpack(data):
    """Rebuild an index from :func:`pack` output; reject anything else."""
    try:
        payload = json.loads(bytes(data).decode("utf-8"))
    except Exception:
        raise ValueError("damaged payload")
    if not isinstance(payload, dict) or payload.get("m") != _MAGIC:
        raise ValueError("unknown payload")
    try:
        session_names = payload["s"]
        player_names = payload["p"]
        raw_rows = payload["r"]
        raw_counts = payload["c"]
        if not isinstance(session_names, list) or not isinstance(player_names, list):
            raise ValueError
        if not isinstance(raw_rows, list) or not isinstance(raw_counts, list):
            raise ValueError
        if len(raw_counts) != len(CHANNELS):
            raise ValueError
        records = []
        for pos, row in enumerate(raw_rows):
            stamp, si, step, pi, ci = row
            records.append({
                "id": pos,
                "stamp": int(stamp),
                "session": session_names[int(si)],
                "step": int(step),
                "player": player_names[int(pi)],
                "channel": CHANNELS[int(ci)],
            })
        counts = {}
        for pos, channel in enumerate(CHANNELS):
            values = raw_counts[pos]
            if not isinstance(values, list) or len(values) != STEPS:
                raise ValueError
            counts[channel] = {step: int(values[step - 1])
                               for step in range(1, STEPS + 1)}
    except ValueError:
        raise
    except Exception:
        raise ValueError("damaged payload")
    sessions = {channel: counts[channel][1] for channel in CHANNELS}
    reached = {}
    credit = {}
    for record in records:
        session = record["session"]
        reached[session] = max(reached.get(session, 0), record["step"])
        key = (record["stamp"], record["channel"])
        if session not in credit or key < credit[session]:
            credit[session] = key
    return {
        "records": records,
        "counts": counts,
        "sessions": sessions,
        "channels": [channel for channel in CHANNELS if sessions[channel]],
        "reached": reached,
    }
