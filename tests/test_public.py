"""Public checks for sec30-funnel-telemetry-pipeline.

The batch is generated here, so a failure is reproducible.  Nothing here
measures a budget; these checks pin the contract every counted target rests on:
what a batch reports about itself, what a funnel line looks like, that a line
agrees with an independent reading, that a broken line never reaches the
payload, and that the run summary carries every fixed entry.
"""

from __future__ import annotations

import json
import random
import re

from funnelsvc import pipeline

CHANNELS = ("organic", "promo", "referral", "event")
STEPS = 6
SESSIONS = tuple("s-%04d" % n for n in (1204, 1338, 1471, 1502, 1688, 1729, 1815, 1944))
PLAYERS = tuple("u-%04d" % n for n in (4410, 4522, 4703, 4881, 5016, 5150, 5288, 5341))
BAD_CODES = ("bad_fields", "bad_fields", "bad_fields", "bad_stamp", "bad_stamp",
             "bad_stamp", "bad_session", "bad_session", "bad_session", "bad_step",
             "bad_step", "bad_step", "bad_player", "bad_player", "bad_channel",
             "bad_channel")

_SESSION = re.compile(r"s-[0-9]{4}\Z")
_PLAYER = re.compile(r"u-[0-9]{4,6}\Z")


def make_lines(seed, n):
    """Deterministic batch of well formed events."""
    rng = random.Random(seed)
    stamp = 1705000000
    out = []
    for _ in range(n):
        stamp += rng.randint(1, 3)
        session = rng.choice(SESSIONS)
        out.append("%d|%s|%d|%s|%s" % (
            stamp, session, rng.randint(1, 6), rng.choice(PLAYERS),
            rng.choice(CHANNELS)))
    return out


def bad_rows():
    """Sixteen broken lines across the six refusal codes."""
    s = "1705000000"
    b = "s-1204"
    p = "u-4410"
    return [
        "no-pipes-here",
        "%s|%s|3|%s" % (s, b, p),
        "%s|%s|3|%s|promo|extra" % (s, b, p),
        "17050000|%s|3|%s|promo" % (b, p),
        "1950000000|%s|3|%s|promo" % (b, p),
        "17050000x0|%s|3|%s|promo" % (b, p),
        "%s|session-1|3|%s|promo" % (s, p),
        "%s|s-204|3|%s|promo" % (s, p),
        "%s|s-20411|3|%s|promo" % (s, p),
        "%s|%s|0|%s|promo" % (s, b, p),
        "%s|%s|7|%s|promo" % (s, b, p),
        "%s|%s|x|%s|promo" % (s, b, p),
        "%s|%s|3|u-12|promo" % (s, b),
        "%s|%s|3|player-1|promo" % (s, b),
        "%s|%s|3|%s|Promo" % (s, b, p),
        "%s|%s|3|%s|tv" % (s, b, p),
    ]


def batch_with_rejects(seed, total, bad):
    good = make_lines(seed, total - bad)
    half = len(good) // 2
    noisy = [row for row, _ in (list(zip(bad_rows(), BAD_CODES)) * (bad // 16 + 1))[:bad]]
    return good[:half] + noisy + good[half:]


def parse_reference(lines):
    """Independent reading of a batch, used as ground truth."""
    records = []
    for line in lines:
        parts = line.strip().split("|")
        if len(parts) != 5:
            continue
        stamp_text, session, step_text, player, channel = [p.strip() for p in parts]
        if len(stamp_text) != 10 or not stamp_text.isdigit():
            continue
        stamp = int(stamp_text)
        if not 1600000000 <= stamp <= 1900000000:
            continue
        if not _SESSION.match(session):
            continue
        if not step_text.isdigit():
            continue
        step = int(step_text)
        if not 1 <= step <= STEPS:
            continue
        if not _PLAYER.match(player):
            continue
        if channel not in CHANNELS:
            continue
        records.append({"id": len(records), "stamp": stamp, "session": session,
                        "step": step, "player": player, "channel": channel})
    return records


def reference_funnel(records):
    """Funnel counts per channel and step, from the reading."""
    reached = {}
    credit = {}
    for row in records:
        session = row["session"]
        key = (row["stamp"], row["channel"])
        if session not in credit or key < credit[session]:
            credit[session] = key
        reached[session] = max(reached.get(session, 0), row["step"])
    counts = {channel: {step: 0 for step in range(1, STEPS + 1)} for channel in CHANNELS}
    sessions = {channel: 0 for channel in CHANNELS}
    for session, top in reached.items():
        channel = credit[session][1]
        sessions[channel] += 1
        for step in range(1, top + 1):
            counts[channel][step] += 1
    return counts, sessions, reached


def reference_points(records, spec):
    counts, _sessions, _reached = reference_funnel(records)
    table = counts.get(spec["channel"], {})
    return [{"step": step, "sessions": table.get(step, 0)}
            for step in range(1, spec["steps"] + 1)
            if table.get(step, 0) >= spec["floor"]]


def spec_at(channel, steps, floor):
    return {"channel": channel, "steps": steps, "floor": floor}


def make_specs(seed, n, steps=6, floor=0):
    rng = random.Random(seed)
    levels = (3, 4, 5, 6) if steps >= 6 else tuple(range(1, steps + 1))
    return [spec_at(rng.choice(CHANNELS), rng.choice(levels), floor)
            for _ in range(n)]


def busiest(records):
    counts, sessions, _reached = reference_funnel(records)
    return max(sorted(sessions, key=repr), key=lambda name: sessions[name])


def score(got, want):
    """Share of requested points that agree, exact order included."""
    if not want:
        return 1.0 if not got else 0.0
    if got == want:
        return 1.0
    common = 0
    for left, right in zip(got, want):
        if left == right:
            common += 1
    return common / max(len(got), len(want))


BAD_SPECS = [
    "not a request",
    None,
    17,
    {},
    {"channel": CHANNELS[0], "steps": 6},
    {"channel": CHANNELS[0], "steps": 6, "floor": 0, "extra": 1},
    {"channel": "", "steps": 6, "floor": 0},
    {"channel": "Promo", "steps": 6, "floor": 0},
    {"channel": CHANNELS[0], "steps": 0, "floor": 0},
    {"channel": CHANNELS[0], "steps": 7, "floor": 0},
    {"channel": CHANNELS[0], "steps": True, "floor": 0},
    {"channel": CHANNELS[0], "steps": 6, "floor": -1},
    {"channel": CHANNELS[0], "steps": 6, "floor": 10000},
    {"channel": CHANNELS[0], "steps": 6, "floor": True},
    {"channel": 3, "steps": 6, "floor": 0},
    {"channel": CHANNELS[0], "steps": "6", "floor": 0},
]


CORPUS = 400
BAD = 16
CAPACITY = 4


def test_batch_counts_clean_and_broken_lines():
    lines = make_lines(11, 46) + bad_rows()
    state = pipeline.build(lines)
    report = pipeline.summarize(state)
    assert report["accepted"] == 46
    assert report["rejected"] == 16
    assert report["records"] == 46
    assert sum(report["reject_reasons"].values()) == 16


def test_line_shape_and_order():
    lines = make_lines(12, 150)
    records = parse_reference(lines)
    state = pipeline.build(lines)
    channel = busiest(records)
    answer = pipeline.funnel(state, spec_at(channel, 6, 0))
    assert answer["ok"] is True
    points = answer["points"]
    assert isinstance(points, list) and len(points) == 6
    for point in points:
        assert set(point) == {"step", "sessions"}
        assert isinstance(point["step"], int) and not isinstance(point["step"], bool)
        assert isinstance(point["sessions"], int) and not isinstance(point["sessions"], bool)
    assert points == reference_points(records, spec_at(channel, 6, 0))
    assert [point["step"] for point in points] == [1, 2, 3, 4, 5, 6]


def test_lines_follow_independent_reading():
    lines = make_lines(13, 220)
    records = parse_reference(lines)
    state = pipeline.build(lines)
    for channel in CHANNELS:
        for steps in (3, 6):
            spec = spec_at(channel, steps, 0)
            assert pipeline.funnel(state, spec)["points"] == reference_points(records, spec), spec


def test_broken_lines_stay_out_of_the_payload():
    good = make_lines(14, 24)
    poison = "1705000000|s-1204|3|u-4410|promo|zzzpoison"
    lines = good[:12] + [poison] + good[12:] + bad_rows()
    state = pipeline.build(lines)
    report = pipeline.summarize(state)
    assert report["accepted"] == 24
    assert report["rejected"] == 17
    assert report["records"] == 24
    from funnelsvc import index
    assert "zzzpoison" not in index.pack(state["index"]).decode("utf-8", "replace")


def test_summary_column_set():
    lines = make_lines(15, 60)
    state = pipeline.build(lines)
    report = pipeline.summarize(state)
    assert set(report) == {
        "accepted", "rejected", "reject_reasons", "records", "sessions",
        "queries", "hits", "cache_hits", "cache_misses", "top_channels",
        "version",
    }
    assert report["version"] == "4"
    assert report["accepted"] == 60
    assert isinstance(report["top_channels"], list)
    assert len(report["top_channels"]) <= 3
    rendered = pipeline.text(state)
    assert json.loads(rendered)["accepted"] == 60
