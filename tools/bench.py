"""Print the current value of every counted target next to its threshold.

Run from the repository root::

    python tools/bench.py

The batch is generated here, so the numbers move only when the implementation
moves.  Each line is one target: current value, comparison, threshold, verdict.
The last line repeats the readings in machine readable form.
"""

from __future__ import annotations

import json
import random
import re
import sys
import tracemalloc
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from funnelsvc import Tally, index, pipeline  # noqa: E402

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
QUERIES = 34
CAPACITY = 4
LARGE_CORPUS = 4000
LARGE_BAD = 160
LARGE_QUERIES = 340

THRESH = {'ACC_MIN': 0.95, 'SERIES_MAX': 138, 'SERIES_ONE_MAX': 50, 'MISS_MAX': 4, 'WARM_MAX': 0.05, 'BYTES_MAX': 17119, 'INTAKE_MAX': 1680, 'LARGE_SERIES_MAX': 1521, 'LARGE_BYTES_MAX': 170506, 'LARGE_PEAK': 2742398}


def overlap(got, want):
    if got == want:
        return 1.0
    if not want:
        return 0.0 if got else 1.0
    common = sum(1 for left, right in zip(got, want) if left == right)
    return common / max(len(got), len(want))


def measure():
    rows = []
    lines = batch_with_rejects(41, CORPUS, BAD)
    records = parse_reference(lines)

    intake = Tally()
    state = pipeline.build(lines, capacity=CAPACITY, tally=intake)
    report = pipeline.summarize(state)
    rows.append(("intake units", intake.units, "<=", THRESH["INTAKE_MAX"]))
    rows.append(("accepted", report["accepted"], "==", CORPUS - BAD))
    rows.append(("rejected", report["rejected"], "==", BAD))
    rows.append(("payload bytes", len(index.pack(state["index"])), "<=", THRESH["BYTES_MAX"]))

    asked = pipeline.build(lines, capacity=CAPACITY)
    scores = []
    for spec in make_specs(101, QUERIES):
        scores.append(overlap(pipeline.funnel(asked, spec)["points"],
                              reference_points(records, spec)))
    rows.append(("mean overlap", round(sum(scores) / len(scores), 4), ">=", THRESH["ACC_MIN"]))

    counted = pipeline.build(lines, capacity=CAPACITY)
    for spec in make_specs(31, QUERIES):
        pipeline.funnel(counted, spec)
    rows.append(("query units", counted["tally"].units, "<=", THRESH["SERIES_MAX"]))

    short = pipeline.build(lines, capacity=CAPACITY)
    for spec in make_specs(31, QUERIES, steps=2):
        pipeline.funnel(short, spec)
    rows.append(("short units", short["tally"].units, "<=", THRESH["SERIES_ONE_MAX"]))

    warm = pipeline.build(lines, capacity=CAPACITY)
    hot = [spec_at(CHANNELS[i % 4], 3 + i % 4, 0) for i in range(4)]
    before = warm["tally"].units
    first = [pipeline.funnel(warm, spec)["points"] for spec in hot]
    first_cost = warm["tally"].units - before
    before = warm["tally"].units
    second = [pipeline.funnel(warm, spec)["points"] for spec in hot]
    second_cost = warm["tally"].units - before
    ratio = 0.0 if not first_cost else second_cost / first_cost
    rows.append(("warm ratio", round(ratio, 4), "<=", THRESH["WARM_MAX"]))
    rows.append(("warm identical", 1 if first == second else 0, "==", 1))

    big_lines = batch_with_rejects(71, LARGE_CORPUS, LARGE_BAD)
    big_records = parse_reference(big_lines)
    big = pipeline.build(big_lines, capacity=CAPACITY)
    big_scores = []
    for spec in make_specs(201, LARGE_QUERIES):
        big_scores.append(overlap(pipeline.funnel(big, spec)["points"],
                                  reference_points(big_records, spec)))
    rows.append(("tenfold overlap", round(sum(big_scores) / len(big_scores), 4),
                 ">=", THRESH["ACC_MIN"]))
    rows.append(("tenfold units", big["tally"].units, "<=", THRESH["LARGE_SERIES_MAX"]))

    tracemalloc.start()
    heavy = pipeline.build(big_lines, capacity=CAPACITY)
    payload = index.pack(heavy["index"])
    for spec in make_specs(202, 120):
        pipeline.funnel(heavy, spec)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    rows.append(("tenfold payload", len(payload), "<=", THRESH["LARGE_BYTES_MAX"]))
    rows.append(("tenfold peak", peak, "<=", THRESH["LARGE_PEAK"]))

    faulty = pipeline.build(bad_rows(), capacity=CAPACITY)
    broken = pipeline.summarize(faulty)
    rows.append(("faulty refused", broken["rejected"], "==", 16))

    probe = pipeline.build(make_lines(22, 80), capacity=CAPACITY)
    leaked = 0
    for spec in BAD_SPECS[:12]:
        try:
            if pipeline.funnel(probe, spec).get("ok"):
                leaked += 1
        except Exception:
            leaked += 1
    rows.append(("invalid accepted", leaked, "==", 0))

    one = pipeline.build(lines, capacity=CAPACITY)
    two = pipeline.build(lines, capacity=CAPACITY)
    rows.append(("same payload", 1 if index.pack(one["index"]) == index.pack(two["index"]) else 0, "==", 1))
    rows.append(("same summary", 1 if pipeline.text(one) == pipeline.text(two) else 0, "==", 1))
    rows.append(("summary keys", len(pipeline.summarize(one)), "==", 11))
    return rows


def main():
    print("%-20s %14s   %-12s %s" % ("target", "value", "threshold", "verdict"))
    failures = 0
    try:
        measured = measure()
    except Exception as exc:  # pragma: no cover - the shipped build can raise
        print("measurement failed: %r" % (exc,))
        return 1
    metrics = {}
    for name, value, op, limit in measured:
        if op == "<=":
            ok = value <= limit
        elif op == ">=":
            ok = value >= limit
        else:
            ok = value == limit
        failures += 0 if ok else 1
        metrics[name] = value
        print("%-20s %14s   %-12s %s" % (name, value, op + " " + str(limit),
                                         "PASS" if ok else "FAIL"))
    print("\n%d/%d targets met" % (len(measured) - failures, len(measured)))
    print("METRICS " + json.dumps(metrics, sort_keys=True))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
