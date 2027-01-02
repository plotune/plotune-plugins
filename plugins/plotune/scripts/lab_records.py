"""Private, local lab records. Only structured observations enter reports."""
import csv
import datetime as dt
import hashlib
import json
import os
import re
import sqlite3
import statistics
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

DAY = 86400 * 10**9
SCHEMA = """
CREATE TABLE settings (name TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT INTO settings VALUES ('stop','0');
CREATE TABLE runs (
 id TEXT PRIMARY KEY, family TEXT, revision TEXT, stage TEXT, policy TEXT,
 created INTEGER, finished INTEGER, state TEXT, UNIQUE(family, revision));
CREATE UNIQUE INDEX current_run ON runs(family) WHERE state='active';
CREATE TABLE jobs (
 run TEXT, name TEXT, template TEXT, value INTEGER, inputs TEXT, deps TEXT,
 state TEXT, key TEXT, result TEXT, path TEXT, ready INTEGER, attempt INTEGER DEFAULT 0,
 PRIMARY KEY(run,name));
CREATE INDEX reuse_lookup ON jobs(key,state);
CREATE TABLE records (id TEXT PRIMARY KEY, stamp INTEGER, stage TEXT, data TEXT);
CREATE INDEX by_date ON records(stamp);
PRAGMA user_version=1;
"""
OUTCOMES = {"completed", "failed", "blocked", "timeout", "cancelled", "interrupted",
            "stale", "checked", "accepted", "rejected", "unavailable", "recovered",
            "started", "superseded", "gap"}
NUMBERS = ("elapsed_ns", "queue_wait_ns", "producer_cpu_ns", "producer_rss_high_water_bytes",
           "os_io_bytes", "model_turn_ns", "start_offset_ns", "available_memory_bytes",
           "concurrency", "ready_ns", "dispatch_ns", "start_ns", "finish_ns", "rework_ns")
LABELS = ("run_id", "task_id", "worker_id", "revision_ref", "operation", "tool",
          "tool_version", "clock_domain", "observed_scope", "artifact_ref", "evidence_ref",
          "family", "reason", "origin_run", "code_ref", "input_sha256", "artifact_sha256")


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def label(value):
    check(isinstance(value, str) and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}', value),
          "use a short opaque identifier")
    return value


def encoded(data):
    return json.dumps(data, sort_keys=True, separators=(',', ':'), allow_nan=False)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def connect(root, create=False):
    root = root.resolve()
    if create:
        check(not any((p/'.git').exists() for p in [root, *root.parents]),
              "select a private lab outside version control")
        root.mkdir(mode=0o700, parents=True, exist_ok=False)
    if os.name == "posix":
        check(root.stat().st_uid == os.getuid() and not root.stat().st_mode & 0o077,
              "lab must be private to this user")
    file = root/"lab.sqlite"
    check(create or file.is_file(), "initialize a lab first")
    check(not file.is_symlink(), "unexpected database link")
    db = sqlite3.connect(file, timeout=15, isolation_level="IMMEDIATE")
    db.row_factory = sqlite3.Row
    if create:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(SCHEMA)
        (root/"artifacts").mkdir(mode=0o700)
    db.execute("PRAGMA synchronous=FULL")
    check(db.execute("PRAGMA user_version").fetchone()[0] == 1, "unknown lab version")
    return db


def record(db, stage, event, stamp=None):
    check(event.get("schema", 1) == 1 and event["outcome"] in OUTCOMES, "bad record")
    data = {"schema": 1, "outcome": event["outcome"]}
    for k in ("run_id", "task_id", "operation"):
        label(event[k])
    for k in LABELS:
        if event.get(k) is not None:
            data[k] = label(event[k])
    for k in NUMBERS:
        v = event.get(k)
        if v is not None:
            check(type(v) is int and 0 <= v < 2**63, "bad measurement")
            data[k] = v
    if "dependency_ids" in event:
        deps = event["dependency_ids"]
        check(type(deps) is list and len(deps) <= 128, "invalid dependencies")
        data["dependency_ids"] = [label(x) for x in deps]
    if event.get("cache_status") is not None:
        check(event["cache_status"] in ("hit", "miss", "disabled"), "bad cache status")
        data["cache_status"] = event["cache_status"]
    if event["outcome"] == "accepted":
        check(data.get("evidence_ref") and data.get("revision_ref"), "missing acceptance reference")
    stamp = time.time_ns() if stamp is None else stamp
    check(type(stamp) is int and 0 < stamp < 2**63, "bad UTC timestamp")
    ident = label(event["event_id"]) if "event_id" in event else sha(encoded([stage, stamp, data]).encode())
    row = (ident, stamp, label(stage), encoded(data))
    inserted = db.execute("INSERT OR IGNORE INTO records VALUES(?,?,?,?)", row).rowcount
    if not inserted:
        old = db.execute("SELECT stage,data FROM records WHERE id=?", (ident,)).fetchone()
        check(tuple(old) == row[2:], "event ID conflict")
    return inserted


def observe(db, lines, stage):
    counts = Counter()
    # Bound writer lock duration and permit tailing a pipe without holding a
    # transaction across reads. Short final batches commit at EOF.
    from itertools import islice
    stream = iter(lines)
    while batch := list(islice(stream, 128)):
        with db:
            _import_batch(db, batch, stage, counts)
    return dict(counts)


def _import_batch(db, lines, stage, counts):
    for line in lines:
        try:
            check(len(line) <= 16384, "oversize")
            event = json.loads(line)
            check(type(event) is dict, "object required")
            # Old records without UTC remain undated, never assigned an invented day.
            stamp = event.get("utc_ns", 1)
            counts["added" if record(db, stage, event, stamp) else "duplicate"] += 1
        except (ValueError, KeyError, TypeError, RecursionError):
            counts["invalid"] += 1


def union_ns(intervals):
    end = total = 0
    for a, b in sorted(intervals):
        total += max(0, b-max(end, a))
        end = max(end, b)
    return total


def summarize(events):
    intervals, durations = defaultdict(list), defaultdict(list)
    outcomes, cache, reasons = Counter(), Counter(), Counter()
    accepted, queues, rss, cpu, lost = set(), [], [], [], []
    missing = 0
    available, concurrency, lead, recovery, availability, io, models = [], [], [], [], [], [], []
    for e in events:
        outcomes[e["outcome"]] += 1
        if e.get("reason"):
            reasons[e["reason"]] += 1
        if e.get("cache_status"):
            cache[e["cache_status"]] += 1
        if e["outcome"] == "accepted":
            accepted.add((e.get("family", e["run_id"]), e["task_id"], e["revision_ref"]))
        if "ready_ns" in e and e.get("finish_ns", 0) >= e["ready_ns"]:
            lead.append(e["finish_ns"]-e["ready_ns"])
        if "elapsed_ns" in e and e["outcome"] in ("unavailable", "recovered"):
            (availability if e["outcome"] == "unavailable" else recovery).append(e["elapsed_ns"])
        for key, values in (("available_memory_bytes", available), ("concurrency", concurrency),
                            ("os_io_bytes", io), ("model_turn_ns", models), ("queue_wait_ns", queues), ("producer_rss_high_water_bytes", rss),
                            ("producer_cpu_ns", cpu), ("rework_ns", lost)):
            if key in e:
                values.append(e[key])
        if "elapsed_ns" not in e:
            missing += 1
            continue
        duration = e["elapsed_ns"]
        if e["outcome"] in ("completed", "checked") and e.get("cache_status") != "hit":
            durations[e["operation"]].append(duration)
        if "clock_domain" in e and "start_offset_ns" in e:
            a = e["start_offset_ns"]
            intervals[e["clock_domain"]].append((a, a+duration))
    med = lambda xs: statistics.median(xs) if xs else None
    return dict(records=sum(outcomes.values()), accepted=len(accepted), outcomes=dict(outcomes),
                cache=dict(cache), reasons=dict(reasons), missing_elapsed=missing,
                lead_median_ns=med(lead), max_concurrency=max(concurrency, default=None),
                minimum_available_bytes=min(available, default=None),
                recovery_median_ns=med(recovery), unavailable_sum_ns=sum(availability) if availability else None,
                io_sum_bytes=sum(io) if io else None, model_turn_median_ns=med(models),
                queue_median_ns=med(queues), cpu_sum_ns=sum(cpu) if cpu else None,
                peak_rss_bytes=max(rss, default=None), rework_ns=sum(lost) if lost else None,
                operation_median_ns={k: med(v) for k, v in durations.items()},
                observed_union_ns={k: union_ns(v) for k, v in intervals.items()})


def report(db, period="daily", end=None):
    end = time.time_ns() if end is None else end
    start = {"daily": end//DAY*DAY, "weekly": max(0, end//DAY-6)*DAY,
             "all": 0}[period]
    groups, days = defaultdict(list), defaultdict(set)
    undated = Counter()
    rows = db.execute("SELECT stamp,stage,data FROM records WHERE stamp BETWEEN ? AND ?", (max(start, 2) if period != "all" else 0, end))
    for row in rows:
        e = json.loads(row["data"])
        key = row["stage"], e.get("family", "unknown")
        groups[key].append(e)
        if row["stamp"] == 1:
            undated[key] += 1
        else:
            days[key].add(row["stamp"]//DAY)
    return [dict(stage=s, family=f, observed_days=len(days[s, f]), undated=undated[s, f],
                 **summarize(events)) for (s, f), events in sorted(groups.items())]


def atomic(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode='w', encoding="utf-8",
                                     delete=False, newline='') as f:
        f.write(content)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def publish(db, root, period="daily", end=None):
    import io
    end = time.time_ns() if end is None else end
    date = dt.datetime.fromtimestamp(end//10**9, dt.timezone.utc).date()
    folder = root/"reports"
    folder.mkdir(exist_ok=True, mode=0o700)
    check(not folder.is_symlink(), "invalid report directory")
    prefix = folder/f"{date}-{period}"
    rows = report(db, period, end)
    stream = io.StringIO()
    writer = csv.writer(stream)
    fields = ["stage", "family", "observed_days", "undated", "records", "accepted", "queue_median_ns",
              "peak_rss_bytes", "missing_elapsed"]
    writer.writerow(fields)
    md = [f"# {period.title()} through {date} UTC", "",
          "Acceptance counts refer to externally recorded decisions. Missing timings are unknown.",
          "", "|"+"|".join(fields)+"|", "|"+"---|"*len(fields)]
    for row in rows:
        values = [row[k] if row[k] is not None else "" for k in fields]
        writer.writerow(values)
        md.append("|"+"|".join(map(str, values))+"|")
    for ext, content in (("json", json.dumps(rows, indent=2)), ("csv", stream.getvalue()),
                         ("md", "\n".join(md)+"\n")):
        atomic(prefix.with_suffix("."+ext), content)
    return rows
