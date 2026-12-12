"""Intake for step events.

One event is one pipe separated line::

    stamp|session|step|player|channel

The stamp is a ten digit epoch reading, the session a four digit handle, the
step the position the player reached, the player a handle and the channel one
of the four acquisition lanes.

A line is taken whole or refused under the code of the first rule it broke.  A
session may send the same step twice; every event is kept because the funnel
only reads the highest step and the earliest stamp of each session.
"""

from __future__ import annotations

import re

from . import CHANNELS, STEPS, Tally

STAMP_LO = 1600000000
STAMP_HI = 1900000000

_SESSION = re.compile(r"s-[0-9]{4}\Z")
_PLAYER = re.compile(r"u-[0-9]{4,6}\Z")


def read(lines, tally=None):
    """Turn raw lines into accepted records; returns ``(records, reasons)``."""
    tally = tally if tally is not None else Tally()
    records = []
    reasons = {}
    for line in lines:
        tally.add(1)
        record, code = judge(line)
        if record is None:
            reasons[code] = reasons.get(code, 0) + 1
            continue
        tally.add(1)
        record["id"] = len(records)
        records.append(record)
    return records, reasons


def judge(line):
    """Read one line; ``(record, "")`` or ``(None, code)``."""
    parts = line.strip().split("|")
    if len(parts) != 5:
        return None, "bad_fields"
    stamp_text, session, step_text, player, channel = [part.strip() for part in parts]
    if len(stamp_text) != 10 or not stamp_text.isdigit():
        return None, "bad_stamp"
    stamp = int(stamp_text)
    if not STAMP_LO <= stamp <= STAMP_HI:
        return None, "bad_stamp"
    if not _SESSION.match(session):
        return None, "bad_session"
    if not step_text.isdigit():
        return None, "bad_step"
    step = int(step_text)
    if not 1 <= step <= STEPS:
        return None, "bad_step"
    if not _PLAYER.match(player):
        return None, "bad_player"
    if not isinstance(channel, str) or channel not in CHANNELS:
        return None, "bad_channel"
    return {
        "stamp": stamp,
        "session": session,
        "step": step,
        "player": player,
        "channel": channel,
    }, ""
