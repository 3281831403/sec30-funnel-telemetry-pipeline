"""Funnel tables over the accepted events.

Each session is folded once: the highest step it reached and the channel of its
earliest event decide where it counts.  A session is credited to the channel of
its earliest event; a tie on the stamp falls to the lexicographically smaller
channel name, so arrival order never changes the credit.  A table then holds,
per channel and per step, how many sessions reached that step or a later one,
which is what makes a funnel line fall as the step rises.

The payload is one compact JSON document with a format tag, the accepted rows
as positional arrays over sorted session and player tables, and the wide
tables, so two dumps of one batch are the same bytes.
"""

from __future__ import annotations

import json

from . import CHANNELS, STEPS, Tally

_MAGIC = "FUN1"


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
    counts = {channel: {step: 0 for step in range(1, STEPS + 1)} for channel in CHANNELS}
    sessions = {channel: 0 for channel in CHANNELS}
    for session, top in reached.items():
        channel = credit[session][1]
        sessions[channel] += 1
        table = counts[channel]
        for step in range(1, top + 1):
            table[step] += 1
            tally.add(1)
    return {
        "records": records,
        "counts": counts,
        "sessions": sessions,
        "channels": [channel for channel in CHANNELS if sessions[channel]],
        "reached": reached,
    }


def pack(index):
    """Write the index out as bytes; the bytes must not move between runs."""
    records = index["records"]
    session_names = sorted({record["session"] for record in records})
    player_names = sorted({record["player"] for record in records})
    session_pos = {name: pos for pos, name in enumerate(session_names)}
    player_pos = {name: pos for pos, name in enumerate(player_names)}
    channel_pos = {channel: pos for pos, channel in enumerate(CHANNELS)}
    payload = {
        "m": _MAGIC,
        "s": session_names,
        "p": player_names,
        "r": [
            [row["stamp"], session_pos[row["session"]], row["step"],
             player_pos[row["player"]], channel_pos[row["channel"]]]
            for row in records
        ],
        "c": [
            [index["counts"][channel][step] for step in range(1, STEPS + 1)]
            for channel in CHANNELS
        ],
    }
    return json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")


def unpack(data):
    """Rebuild an index from :func:`pack` output; reject anything else."""
    try:
        payload = json.loads(bytes(data).decode("utf-8"))
    except Exception:
        raise ValueError("damaged payload")
    if not isinstance(payload, dict) or payload.get("m") != _MAGIC:
        raise ValueError("unknown payload")
    session_names = payload.get("s")
    player_names = payload.get("p")
    raw_rows = payload.get("r")
    raw_counts = payload.get("c")
    if (not isinstance(session_names, list) or not isinstance(player_names, list)
            or not isinstance(raw_rows, list) or not isinstance(raw_counts, list)):
        raise ValueError("damaged payload")
    if len(raw_counts) != len(CHANNELS):
        raise ValueError("damaged payload")
    records = []
    for pos, row in enumerate(raw_rows):
        if not isinstance(row, list) or len(row) != 5:
            raise ValueError("damaged payload")
        stamp, session_pos, step, player_pos, channel_pos = row
        if not all(isinstance(value, int) and not isinstance(value, bool)
                   for value in (stamp, session_pos, step, player_pos, channel_pos)):
            raise ValueError("damaged payload")
        if not 0 <= session_pos < len(session_names):
            raise ValueError("damaged payload")
        if not 0 <= player_pos < len(player_names):
            raise ValueError("damaged payload")
        if not 0 <= channel_pos < len(CHANNELS):
            raise ValueError("damaged payload")
        if not 1 <= step <= STEPS:
            raise ValueError("damaged payload")
        records.append({
            "id": pos,
            "stamp": int(stamp),
            "session": session_names[session_pos],
            "step": int(step),
            "player": player_names[player_pos],
            "channel": CHANNELS[channel_pos],
        })
    counts = {}
    for pos, channel in enumerate(CHANNELS):
        values = raw_counts[pos]
        if not isinstance(values, list) or len(values) != STEPS:
            raise ValueError("damaged payload")
        if not all(isinstance(value, int) and not isinstance(value, bool) and value >= 0
                   for value in values):
            raise ValueError("damaged payload")
        counts[channel] = {step: int(values[step - 1]) for step in range(1, STEPS + 1)}
    sessions = {channel: counts[channel][1] for channel in CHANNELS}
    reached = {}
    for record in records:
        session = record["session"]
        if record["step"] > reached.get(session, 0):
            reached[session] = record["step"]
    return {
        "records": records,
        "counts": counts,
        "sessions": sessions,
        "channels": [channel for channel in CHANNELS if sessions[channel]],
        "reached": reached,
    }
