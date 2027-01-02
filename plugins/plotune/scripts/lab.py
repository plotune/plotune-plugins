#!/usr/bin/env python3
"""Bounded local tool jobs for trusted projects. See docs/long-running-lab.md."""
import argparse
import contextlib
import datetime as dt
import json
import os
import re
import sqlite3
import shutil
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path

from lab_records import (DAY, atomic, check, connect, encoded, label, observe,
                         publish, record, report, sha)

now = time.time_ns
MIB = 1024*1024


class Withdrawn(Exception):
    """A claimed job must not start now. It goes back to the queue."""


def number(x, low=1, high=10**9):
    check(type(x) is int and low <= x <= high, "number outside approved limits")
    return x


def digest(x):
    check(isinstance(x, str) and re.fullmatch('[a-f0-9]{64}', x), "invalid SHA-256")
    return x


def file_hash(path):
    import hashlib
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(MIB), b''):
            h.update(block)
    return h.hexdigest()


def load_policy(path, approved):
    raw = path.read_bytes()
    check(sha(raw) == digest(approved), "policy approval mismatch")
    p = json.loads(raw)
    check(set(p) == {"schema", "cpu", "memory_mb", "workers", "templates"} and
          p["schema"] == 1 and p["templates"], "invalid policy")
    for k in ("cpu", "memory_mb", "workers"):
        number(p[k])
    for name, t in p["templates"].items():
        label(name)
        check(set(t) == {"program", "program_sha256", "script", "script_sha256", "role",
                         "cpu", "memory_mb", "timeout_s", "exclusive", "range", "reuse"},
              "invalid template fields")
        check(t["role"] in ("build", "check") and type(t["reuse"]) is bool and
              not (t["reuse"] and t["role"] == "check"), "invalid role or reuse")
        check(len(t["range"]) == 2, "expected integer bounds")
        lo, hi = t["range"]
        number(lo, -10**9, number(hi, -10**9))
        for k in ("cpu", "memory_mb"):
            number(t[k], 1, p[k])
        number(t["timeout_s"], 1, 86400)
        if t["exclusive"] is not None:
            label(t["exclusive"])
        for k in ("program", "script"):
            f = Path(t[k])
            check(f.is_absolute() and file_hash(f) == digest(t[k+"_sha256"]),
                  "unapproved program or script")
    return p


def graph(plan, policy):
    check(set(plan) == {"family", "revision", "stage", "previous", "jobs"}, "bad plan")
    for key in ("family", "revision", "stage"):
        label(plan[key])
    jobs = plan["jobs"]
    check(type(jobs) is list and 0 < len(jobs) <= 128, "invalid graph size")
    seen, leaves = {}, set()
    for job in jobs:
        check(set(job) == {"id", "template", "value", "inputs", "deps"}, "bad job")
        name = label(job["id"])
        t = policy["templates"][label(job["template"])]
        number(job["value"], *t["range"])
        inputs, deps = job["inputs"], job["deps"]
        check(type(inputs) is list and len(inputs) <= 32 and all(digest(i) for i in inputs),
              "invalid inputs")
        check(type(deps) is list and len(set(deps)) == len(deps) and name not in seen
              and all(d in seen and seen[d] == "build" for d in deps), "order or dependency")
        check(t["role"] != "check" or deps, "check must consume a build")
        seen[name] = t["role"]
        leaves.difference_update(deps)
        leaves.add(name)
    check(all(seen[n] == "check" for n in leaves), "every branch needs a check")


def submit(db, plan, policy, approval):
    graph(plan, policy)
    run = uuid.uuid4().hex
    at = now()
    with db:
        db.execute("BEGIN IMMEDIATE")
        previous = db.execute("SELECT id FROM runs WHERE family=? ORDER BY rowid DESC LIMIT 1",
                              (plan["family"],)).fetchone()
        check(plan["previous"] == (previous[0] if previous else None), "stale predecessor")
        if previous:
            db.execute("UPDATE runs SET state='superseded',finished=? WHERE id=? AND state='active'",
                       (at, previous[0]))
            db.execute("UPDATE jobs SET state='stale' WHERE run=? AND state='queued'", (previous[0],))
        db.execute("INSERT INTO runs VALUES(?,?,?,?,?,?,NULL,'active')",
                   (run, plan["family"], plan["revision"], plan["stage"], approval, at))
        for j in plan["jobs"]:
            db.execute("""INSERT INTO jobs(run,name,template,value,inputs,deps,state,ready)
                          VALUES(?,?,?,?,?,?,'queued',?)""",
                       (run, j["id"], j["template"], j["value"], encoded(j["inputs"]),
                        encoded(j["deps"]), None if j["deps"] else at))
    return run


def capacity(policy):
    cpu = len(os.sched_getaffinity(0))
    mem = next(int(s.split()[1])//1024 for s in Path("/proc/meminfo").read_text().splitlines()
               if s.startswith("MemAvailable:"))
    cg = Path("/sys/fs/cgroup")
    if (cg/"cpu.max").is_file():
        quota, period = (cg/"cpu.max").read_text().split()
        if quota != "max":
            cpu = min(cpu, max(1, int(quota)//int(period)))
    if (cg/"memory.max").is_file():
        limit = (cg/"memory.max").read_text().strip()
        if limit != "max":
            used = int((cg/"memory.current").read_text())
            if (cg/"memory.stat").is_file():  # unused file cache is given back when needed
                used -= next((int(s.split()[1]) for s in (cg/"memory.stat").read_text().splitlines()
                              if s.startswith("inactive_file ")), 0)
            mem = min(mem, (int(limit)-used)//MIB)
    return min(cpu, policy["cpu"]), max(0, mem)


def fits(policy, active, t, available):
    cpu, mem = available
    return (len(active) < policy["workers"] and
            sum(v["cpu"] for v in active)+t["cpu"] <= cpu and
            sum(v["memory_mb"] for v in active)+t["memory_mb"] <= policy["memory_mb"] and
            t["memory_mb"] <= mem and
            not (t["exclusive"] and any(t["exclusive"] == v["exclusive"] for v in active)))


def artifact(root, row):
    p = root/"artifacts"/label(row["path"])/"result"
    check(not p.parent.is_symlink() and not p.is_symlink() and p.is_file() and p.stat().st_size and
          file_hash(p) == digest(row["result"]), "invalid artifact")
    return p


def jobs(db, run):
    return {j["name"]: j for j in db.execute("SELECT * FROM jobs WHERE run=? ORDER BY rowid", (run,))}


def sources(root, j, group):
    for key in json.loads(j["inputs"]):
        yield root/"inputs"/digest(key), key, key
    for name in json.loads(j["deps"]):
        dep = group[name]
        yield artifact(root, dep), dep["result"], dep["key"]


def identity(root, j, group, approval):
    inputs = [(h, k) for path, h, k in sources(root, j, group)]
    return sha(encoded([approval, j["template"], j["value"], j["deps"], inputs]).encode())


def current(root, group):
    for j in group.values():
        artifact(root, j)
        for key in json.loads(j["inputs"]):
            check(file_hash(root/"inputs"/digest(key)) == key, "changed source")


def candidates(db, policy, approval, preview=False):
    ready = []
    for r in db.execute("SELECT * FROM runs WHERE state='active' AND policy=? ORDER BY rowid",
                        (approval,)).fetchall():
        group = jobs(db, r["id"])
        for name, j in group.items():
            if j["state"] != "queued":
                continue
            deps = [group[n] for n in json.loads(j["deps"])]
            if any(d["state"] not in ("completed", "checked") for d in deps):
                continue
            t = policy["templates"][j["template"]]
            number(j["value"], *t["range"])
            if j["ready"] is None and not preview:
                db.execute("UPDATE jobs SET ready=? WHERE run=? AND name=? AND ready IS NULL",
                           (now(), r["id"], name))
                j = jobs(db, r["id"])[name]
            ready.append((r, j, t))
    # A check can pass younger builds, with age promotion to prevent starvation.
    cutoff = now()-60*10**9
    return sorted(ready, key=lambda x: ((x[1]["ready"] or now()) > cutoff and x[2]["role"] != "check",
                                        x[1]["ready"] or now()))


def launch(root, db, r, j, t, lock, cpus, reuse, deadline):
    import resource
    run = r["id"]
    group = jobs(db, run)
    key = identity(root, j, group, r["policy"])
    folder = root/"artifacts"/uuid.uuid4().hex
    folder.mkdir(mode=0o700)
    entry = dict(folder=folder, key=key, template=t, run=r, job=j, cpus=cpus,
                 proc=None, origin=None, start=now(), clock=time.monotonic_ns())
    for i, (path, expected, _) in enumerate(sources(root, j, group)):
        dest = folder/f"input{i}"
        shutil.copyfile(path, dest)
        check(file_hash(dest) == expected, "changed input")
        dest.chmod(0o400)
    check(file_hash(Path(t["program"])) == t["program_sha256"], "program changed")
    script = folder/"tool.py"
    shutil.copyfile(t["script"], script)
    check(file_hash(script) == t["script_sha256"], "script changed")
    if reuse and t["reuse"]:
        old = db.execute("""SELECT j.* FROM jobs j JOIN runs r ON j.run=r.id
            WHERE j.key=? AND j.state='completed' AND r.state='checked'
            AND r.family=? AND j.name=? ORDER BY r.rowid DESC LIMIT 1""",
                         (key, r["family"], j["name"])).fetchone()
        if old:
            try:
                old_file = artifact(root, old)
                shutil.copyfile(old_file, folder/"result")
                check(file_hash(folder/"result") == old["result"], "changed artifact")
                entry["origin"] = old["run"]
                return entry
            except (OSError, ValueError):
                (folder/"result").unlink(missing_ok=True)

    import ctypes
    libc = ctypes.CDLL(None)
    parent = os.getpid()

    def limits():
        # Linux PR_SET_PDEATHSIG. Do not leave the direct child unattended.
        if libc.prctl(1, signal.SIGKILL, 0, 0, 0) or os.getppid() != parent:
            os._exit(125)
        os.sched_setaffinity(0, cpus)
        limit = t["memory_mb"]*MIB
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    # Single-threaded supervisor. The inherited lock survives parent loss.
    if (time.monotonic()+t["timeout_s"] > deadline
            or db.execute("SELECT value FROM settings WHERE name='stop'").fetchone()[0] != "0"
            or db.execute("SELECT state FROM runs WHERE id=?", (run,)).fetchone()[0] != "active"):
        shutil.rmtree(folder)
        raise Withdrawn
    entry["proc"] = subprocess.Popen(
        [t["program"], "-I", "-B", "tool.py", str(j["value"])], cwd=folder,
        env={"PATH": os.defpath, "HOME": str(folder), "TMPDIR": str(folder),
             "OMP_NUM_THREADS": str(t["cpu"]), "OPENBLAS_NUM_THREADS": str(t["cpu"])},
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        preexec_fn=limits, start_new_session=True, pass_fds=(lock.fileno(),))
    entry["launched"] = time.monotonic_ns()  # copying the inputs is not the tool's time
    return entry


def close_runs(root, db):
    for r in db.execute("SELECT id FROM runs WHERE state='active'").fetchall():
        group = jobs(db, r[0])
        states = {j["state"] for j in group.values()}
        if "running" in states:
            continue
        if states <= {"completed", "checked"}:
            try:
                current(root, group)
                state = "checked"
            except (ValueError, OSError):
                state = "stale"
        elif states.intersection({"failed", "timeout", "stale", "rejected"}):
            # Still finish independent runnable branches.
            if any(j["state"] == "queued" and all(group[d]["state"] in ("completed", "checked")
                    for d in json.loads(j["deps"])) for j in group.values()):
                continue
            state = "failed"
            db.execute("UPDATE jobs SET state='blocked' WHERE run=? AND state='queued'", (r[0],))
        else:
            continue
        db.execute("UPDATE runs SET state=?,finished=? WHERE id=? AND state='active'",
                   (state, now(), r[0]))


def finish(root, db, entry, status, clock_id, metrics):
    r, j, t = entry["run"], entry["job"], entry["template"]
    elapsed = time.monotonic_ns()-entry["clock"]
    result = entry["folder"]/"result"
    checksum = None
    if status == "completed":
        try:
            check(not result.is_symlink() and result.is_file() and result.stat().st_size,
                  "missing result")
            checksum = file_hash(result)
            if t["role"] == "check":
                status = "checked" if result.stat().st_size == 5 and result.read_bytes() == b"PASS\n" else "rejected"
            for i, (_, expected, _) in enumerate(sources(root, j, jobs(db, r["id"]))):
                check(file_hash(entry["folder"]/f"input{i}") == expected, "changed input")
        except (OSError, ValueError):
            status = "failed"
    with db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT state FROM runs WHERE id=?", (r["id"],)).fetchone()[0] != "active":
            status = "stale"
        check(db.execute("""UPDATE jobs SET state=?,key=?,result=?,path=?
                  WHERE run=? AND name=? AND state='running'""",
                         (status, entry["key"], checksum, entry["folder"].name,
                          r["id"], j["name"])).rowcount == 1, "claim lost")
        record(db, r["stage"], dict(run_id=r["id"], task_id=j["name"], family=r["family"],
               revision_ref=r["revision"], operation=j["template"], outcome=status,
               clock_domain=clock_id, start_offset_ns=entry["clock"], elapsed_ns=elapsed,
               ready_ns=j["ready"], dispatch_ns=entry["dispatch"], start_ns=entry["start"],
               finish_ns=now(), queue_wait_ns=max(0, entry["start"]-j["ready"]),
               cache_status="hit" if entry["origin"] else entry["cache"],
               origin_run=entry["origin"], artifact_sha256=checksum, input_sha256=entry["key"],
               dependency_ids=json.loads(j["deps"]), observed_scope="local-runner", **metrics))
        close_runs(root, db)


def reap(entry, cancel=None):
    proc = entry["proc"]
    if proc is None:
        return "completed", {}
    if os.waitid(os.P_PID, proc.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT):
        cancel = None  # it ended by itself before the request
    elif not cancel:
        return None, {}
    with contextlib.suppress(ProcessLookupError):  # also children that outlive the tool
        os.killpg(proc.pid, signal.SIGKILL)
    _, status, usage = os.wait4(proc.pid, 0)
    proc.returncode = os.waitstatus_to_exitcode(status)
    return cancel or ("failed" if proc.returncode else "completed"), dict(
        producer_cpu_ns=int((usage.ru_utime+usage.ru_stime)*1e9),
        producer_rss_high_water_bytes=usage.ru_maxrss*1024)


def recover(root, db, approval):
    started = time.monotonic_ns()
    with db:
        db.execute("BEGIN IMMEDIATE")
        for r in db.execute("SELECT * FROM runs WHERE state='active' AND policy=?",
                            (approval,)).fetchall():
            group = jobs(db, r["id"])
            invalid = set()
            for j in group.values():
                state = j["state"]
                retry = state in ("cancelled", "running", "interrupted")
                if state in ("completed", "checked"):
                    try:
                        artifact(root, j)
                        check(not invalid.intersection(json.loads(j["deps"])), "stale")
                        check(identity(root, j, group, approval) == j["key"], "changed")
                        for key in json.loads(j["inputs"]):
                            check(file_hash(root/"inputs"/key) == key, "damaged")
                    except (OSError, ValueError):
                        retry = True
                if retry:
                    invalid.add(j["name"])
                    db.execute("""UPDATE jobs SET state='queued',ready=NULL,key=NULL,
                                  result=NULL,path=NULL WHERE run=? AND name=?""",
                               (r["id"], j["name"]))
                    record(db, r["stage"], dict(run_id=r["id"], family=r["family"],
                           task_id=j["name"], operation=j["template"], outcome="recovered",
                           reason=state, event_id=uuid.uuid4().hex, elapsed_ns=time.monotonic_ns()-started))
        db.execute("UPDATE settings SET value='0' WHERE name='stop'")


def supervise(root, db, policy, approval, seconds, resume=False, reuse=False,
              serial=False, watch=False, poll=.05):
    check(sys.platform == "linux", "automatic execution requires Linux")
    import fcntl
    lock = (root/"supervisor.lock").open('a')
    with lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if resume:
            recover(root, db, approval)
        else:
            check(not db.execute("""SELECT 1 FROM jobs JOIN runs ON jobs.run=runs.id
                  WHERE jobs.state IN ('running','cancelled','interrupted') AND
                  runs.state='active' AND runs.policy=?""", (approval,)).fetchone(), "use resume")
        active = []
        clock_id = uuid.uuid4().hex
        deadline = time.monotonic()+number(seconds, 1, 31*86400)
        day = now()//DAY
        try:
            while True:
                stopping = time.monotonic() >= deadline or db.execute(
                    "SELECT value FROM settings WHERE name='stop'").fetchone()[0] == "1"
                for e in active[:]:
                    stale = db.execute("SELECT state FROM runs WHERE id=?",
                                       (e["run"]["id"],)).fetchone()[0] != "active"
                    late = e["proc"] and time.monotonic_ns()-e["launched"] > e["template"]["timeout_s"]*10**9
                    cancel = "stale" if stale else "cancelled" if stopping else "timeout" if late else None
                    status, usage = reap(e, cancel)
                    if status:
                        active.remove(e)
                        finish(root, db, e, status, clock_id, {**e["metrics"], **usage})
                if now()//DAY > day:
                    publish(db, root, "daily", (day+1)*DAY-1)
                    day = now()//DAY
                if stopping:
                    break
                with db:
                    ready = candidates(db, policy, approval)
                if not ready and not active and not watch:
                    break
                if not ready:
                    time.sleep(max(.5, poll) if not active else poll)
                    continue
                available = capacity(policy)
                started = False
                for r, j, t in ready:
                    if serial and active:
                        break
                    if time.monotonic()+t["timeout_s"] > deadline:
                        continue
                    if not fits(policy, [e["template"] for e in active], t, available):
                        # Reserve resources for an aged job once current workers drain.
                        if active and now()-j["ready"] >= 60*10**9:
                            break
                        continue
                    cpus = sorted(os.sched_getaffinity(0).difference(*(e["cpus"] for e in active)))
                    dispatch = now()
                    with db:
                        claimed = db.execute("""UPDATE jobs SET state='running',attempt=attempt+1
                            WHERE run=? AND name=? AND state='queued'
                            AND EXISTS(SELECT 1 FROM runs WHERE id=? AND state='active')
                            AND (SELECT value FROM settings WHERE name='stop')='0'""",
                            (r["id"], j["name"], r["id"])).rowcount
                    if not claimed:
                        continue
                    try:
                        e = launch(root, db, r, j, t, lock, cpus[:t["cpu"]], reuse, deadline)
                    except Withdrawn:
                        with db:
                            db.execute("""UPDATE jobs SET state=CASE WHEN EXISTS(SELECT 1 FROM runs
                                WHERE id=? AND state='active') THEN 'queued' ELSE 'stale' END
                                WHERE run=? AND name=?""", (r["id"], r["id"], j["name"]))
                        continue
                    except (OSError, ValueError, subprocess.SubprocessError):
                        with db:
                            db.execute("UPDATE jobs SET state='failed' WHERE run=? AND name=?",
                                       (r["id"], j["name"]))
                            record(db, r["stage"], dict(run_id=r["id"], task_id=j["name"],
                                   family=r["family"], operation=j["template"], outcome="failed",
                                   reason="preflight"))
                            close_runs(root, db)
                        continue
                    e.update(dispatch=dispatch, cache="miss" if reuse and t["reuse"] else "disabled",
                             metrics=dict(available_memory_bytes=available[1]*MIB,
                                          concurrency=len(active)+1))
                    active.append(e)
                    started = True
                    break
                if not started:
                    if not watch and not active and ready and all(
                            time.monotonic()+t["timeout_s"] > deadline for _, _, t in ready):
                        break
                    time.sleep(poll)
        finally:
            for e in active:
                _, metrics = reap(e, "interrupted")
                finish(root, db, e, "interrupted", clock_id, metrics)
            publish(db, root)


def status(db, root=None):
    rows = [dict(r) for r in db.execute("""SELECT runs.id, family, revision, runs.state,
            jobs.name AS task, jobs.state AS job_state, attempt, result AS artifact_sha256,
            jobs.path AS artifact_id FROM runs JOIN jobs ON runs.id=jobs.run
            WHERE runs.rowid IN (SELECT max(rowid) FROM runs GROUP BY family)
            ORDER BY family,jobs.rowid""")]
    if root:
        stale = set()
        for run in {r["id"] for r in rows if r["state"] == "checked"}:
            try:
                current(root, jobs(db, run))
            except (ValueError, OSError):
                stale.add(run)
        for r in rows:
            if r["id"] in stale:
                r["state"] = "stale"
    return rows


def checkpoint(db, root):
    with db:
        db.execute("BEGIN IMMEDIATE")
        rows = status(db, root)
        atomic(root/"checkpoint.json", encoded(rows))
    return rows


def compare(db, baseline):
    rows = report(db, "all")
    base = {r["family"]: r for r in rows if r["stage"] == baseline}
    comparisons = []
    for r in rows:
        if r["stage"] == baseline:
            continue
        b = base.get(r["family"], {})
        prior = b.get("operation_median_ns", {})
        comparisons.append(dict(stage=r["stage"], family=r["family"],
            accepted=[b.get("accepted"), r["accepted"]],
            observed_days=[b.get("observed_days"), r["observed_days"]],
            undated=[b.get("undated"), r["undated"]],
            lead_median_ns=[b.get("lead_median_ns"), r["lead_median_ns"]],
            queue_median_ns=[b.get("queue_median_ns"), r["queue_median_ns"]],
            median_ns={k: [prior[k], v] for k, v in r["operation_median_ns"].items()
                       if k in prior}))
    return comparisons


def advise(db, policy, approval):
    history = report(db, "all")
    available = capacity(policy) if sys.platform == "linux" else (0, 0)
    with db:
        ready = candidates(db, policy, approval, preview=True)
    plan, reserved = [], []
    peaks = {}
    for row in db.execute("SELECT stage,data FROM records"):
        event = json.loads(row["data"])
        if "producer_rss_high_water_bytes" in event:
            k = row["stage"], event.get("family"), event["operation"]
            peaks[k] = max(peaks.get(k, 0), event["producer_rss_high_water_bytes"])
    for r, j, t in ready:
        matched = [h for h in history if h["family"] == r["family"] and h["stage"] == r["stage"]]
        median = matched[0]["operation_median_ns"].get(j["template"]) if matched else None
        eligible = fits(policy, reserved, t, available)
        if eligible:
            reserved.append(t)
        peak = peaks.get((r["stage"], r["family"], j["template"]))
        plan.append(dict(run=r["id"], task=j["name"], fits_empty_host_batch=eligible,
                         prior_peak_bytes=peak, review_memory=peak is not None and
                         peak >= .8*t["memory_mb"]*MIB,
                         median_ns=median, check_batching=median is not None and median < 100000000,
                         check_reuse_inputs=t["reuse"], cpu=t["cpu"], memory_mb=t["memory_mb"]))
    return plan


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.home()/".plotune-lab")
    sub = parser.add_subparsers(dest="action", required=True)
    for cmd in ("init", "stop", "status", "checkpoint"):
        sub.add_parser(cmd)
    sub.add_parser("put").add_argument("file", type=Path)
    obs = sub.add_parser("observe")
    obs.add_argument("--stage", default="baseline")
    obs.add_argument("--file", type=Path)
    for cmd in ("assist", "submit", "run", "resume"):
        p = sub.add_parser(cmd)
        p.add_argument("--policy", required=True, type=Path)
        p.add_argument("--approve-sha256", required=True)
        if cmd == "submit":
            p.add_argument("--job", type=Path, required=True)
        elif cmd != "assist":
            p.add_argument("--duration", type=int, required=True, help="seconds")
            p.add_argument("--reuse", action="store_true")
            p.add_argument("--serial", action="store_true")
            p.add_argument("--watch", action="store_true", help="wait for more jobs until stop or deadline")
    reports = sub.add_parser("report")
    reports.add_argument("--period", choices=["daily", "weekly", "all"], default="daily")
    reports.add_argument("--date", type=dt.date.fromisoformat, help="through this UTC day")
    sub.add_parser("compare").add_argument("--baseline", default="baseline")
    args = parser.parse_args()
    root, action = args.root.resolve(), args.action
    with contextlib.closing(connect(root, action == "init")) as db:
        if action == "init":
            return {"initialized": True}
        if action == "put":
            folder = root/"inputs"
            folder.mkdir(exist_ok=True)
            key = file_hash(args.file)
            temp = folder/uuid.uuid4().hex
            shutil.copyfile(args.file, temp)
            check(file_hash(temp) == key, "input changed")
            temp.chmod(0o400)
            os.replace(temp, folder/key)
            return {"sha256": key}
        if action == "observe":
            if args.file:
                with args.file.open(encoding="utf-8") as f:
                    counts = observe(db, f, args.stage)
            else:
                counts = observe(db, sys.stdin, args.stage)
            publish(db, root)
            return counts
        if action == "report":
            end = None
            if args.date is not None:
                end = ((args.date-dt.date(1970, 1, 1)).days+1)*DAY-1
                check(0 < end < 2**63, "invalid date")
            return publish(db, root, args.period, end)
        if action == "compare":
            return compare(db, args.baseline)
        if action == "status":
            return status(db, root)
        if action == "checkpoint":
            return checkpoint(db, root)
        if action == "stop":
            with db:
                db.execute("UPDATE settings SET value='1' WHERE name='stop'")
            return {"stop_requested": True}
        policy = load_policy(args.policy, args.approve_sha256)
        if action == "assist":
            return advise(db, policy, args.approve_sha256)
        if action == "submit":
            return {"run_id": submit(db, json.loads(args.job.read_bytes()), policy, args.approve_sha256)}
        def terminate(signum, frame):
            raise SystemExit(128+signum)
        signal.signal(signal.SIGTERM, terminate)
        supervise(root, db, policy, args.approve_sha256, args.duration,
                  action == "resume", args.reuse, args.serial, args.watch)
        rows = checkpoint(db, root)
        if any(r["state"] != "checked" for r in rows):
            print(encoded(rows))
            sys.exit(1)
        return rows


if __name__ == "__main__":
    try:
        print(encoded(main()))
    except (OSError, ValueError, TypeError, KeyError, IndexError, sqlite3.Error, subprocess.SubprocessError) as err:
        sys.exit("Lab request failed: "+(str(err) if type(err) is ValueError else type(err).__name__))
