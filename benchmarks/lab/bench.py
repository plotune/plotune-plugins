"""Linux, standard library only. Anonymous timings to stdout, no external jobs."""
import json
import math
import os
import resource
import statistics
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

PLUGIN = Path(__file__).resolve().parents[2]/"plugins/plotune-requirements"
sys.path.insert(0, str(PLUGIN/"scripts"))
import lab
import lab_demo
import lab_records as logs

clock = time.perf_counter
require = logs.check


def timed(fn, *args):
    start = clock()
    result = fn(*args)
    return clock()-start, result


def graph():
    plan = json.loads((PLUGIN/"examples/lab-job.json").read_text())
    for j in plan["jobs"]:
        j["value"] = 50000
    more = [dict(j, id=j["id"]+"b", deps=[s+"b" for s in j["deps"]]) for j in plan["jobs"]]
    return dict(plan, jobs=plan["jobs"]+more)


def trial(root, policy, pin, case, fast):
    db = logs.connect(root, True)
    plan = graph()
    run = lab.submit(db, plan, policy, pin)
    args = root, db, policy, pin, 30
    if case == "recovery":
        # Crash at a known boundary after two commits, before the third tool launch.
        launch = lab.launch

        class Loss(Exception):
            pass

        def interrupt(*params):
            if params[3]["name"] == "tableb":
                raise Loss()
            return launch(*params)

        try:
            with patch.object(lab, "launch", interrupt):
                lab.supervise(*args, serial=True, poll=.005)
        except Loss:
            pass
        require([j["state"] for j in lab.jobs(db, run).values()] ==
                ["completed", "checked", "running", "queued"], "crash position")
    t = clock()
    if case == "recovery" and not fast:
        run = lab.submit(db, dict(plan, revision="r2", previous=run), policy, pin)
    lab.supervise(*args, resume=case == "recovery" and fast,
                  serial=case == "recovery" or not fast, poll=.005)
    result = lab.checkpoint(db, root)
    elapsed = clock()-t
    require(len(result) == 4 and all(j["state"] == "checked" for j in result), "bad check")
    artifacts = [lab.artifact(root, j).read_bytes() for j in lab.jobs(db, run).values()]
    require(artifacts == [b"1250025000", b"PASS\n"]*2, "output changed")
    db.close()
    return elapsed


def mixed(db, root, log, batch=None, costs=None):
    start = time.monotonic_ns()
    # Identical computation, serialization and I/O. Observation adds one commit.
    payload = json.dumps([math.sqrt(i) for i in range(75000)]).encode()
    f = root/"values.json"
    f.write_bytes(payload)
    expected = logs.sha(payload)
    require(logs.sha(f.read_bytes()) == expected, "round trip")
    if log:
        started = clock()
        event = dict(run_id="r", task_id="work", operation="mixed", outcome="completed",
                     artifact_sha256=expected, clock_domain="local", utc_ns=time.time_ns(),
                     start_offset_ns=start, elapsed_ns=time.monotonic_ns()-start)
        if batch is None:
            with db:
                logs.record(db, "pilot", event)
        else:
            batch.append(json.dumps(event))
    if log and costs is not None:
        costs.append(clock()-started)
    return expected


def batched(db, root, log):
    batch = []
    costs = []
    outputs = [mixed(db, root, log, batch, costs) for _ in range(8)]
    require(len(set(outputs)) == 1, "mixed outputs")
    if log:
        started = clock()
        require(logs.observe(db, batch, "pilot") == {"added":8}, "lost observation")
        return sum(costs)+clock()-started


def simulated(root):
    db = logs.connect(root, True)
    daily = []
    start = clock()
    for day in range(30):
        lines = []
        for i in range(1000):
            n = day*1000+i
            event = dict(run_id="sim", family="fixture", task_id=f"t{n}", operation="compute",
                         outcome="completed", elapsed_ns=10**9, clock_domain="sim",
                         start_offset_ns=n*2*10**9, utc_ns=(day+1)*logs.DAY+i*10**9)
            lines.append(json.dumps(event))
        require(logs.observe(db, lines, "baseline" if day < 5 else "pilot") == {"added":1000},
                "missing synthetic records")
        t, rows = timed(logs.publish, db, root, "daily", (day+2)*logs.DAY-1)
        require(rows[0]["records"] == 1000, "incomplete day")
        daily.append(t)
        if day == 14:
            db.close()
            db = logs.connect(root)
    full, rows = timed(logs.publish, db, root, "all")
    require(sum(r["records"] for r in rows) == 30000, "lost records")
    require(len(lab.compare(db, "baseline")) == 1, "missing comparison")
    db.close()
    return dict(rows=30000, days=30, seconds=clock()-start, daily_median_s=statistics.median(daily),
                cumulative_s=full, sqlite_bytes=(root/"lab.sqlite").stat().st_size)


def main():
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        policy = lab_demo.demo()
        # Run with LAB_ROLLBACK_JOURNAL=1 for the original SQLite comparison.
        if os.environ.get("LAB_ROLLBACK_JOURNAL") == "1":
            connect = logs.connect
            def rollback(*args):
                connection = connect(*args)
                connection.execute("PRAGMA journal_mode=DELETE")
                return connection
            logs.connect = rollback
        pin = logs.sha(logs.encoded(policy).encode())
        policy_path = root/"policy.json"
        policy_path.write_text(logs.encoded(policy))
        policy = lab.load_policy(policy_path, pin)
        result = dict(python=sys.version.split()[0], trials={})
        db = logs.connect(root/"observations", True)
        for case in ("schedule", "recovery", "observation", "batch"):
            rows = []
            for i in range(17):
                row = {}
                for fast in ([True, False] if i%2 else [False, True]):
                    if case == "batch":
                        t, cost = timed(batched, db, root, fast)
                        if fast:
                            row["record_s"] = round(cost, 7)
                    elif case == "observation":
                        costs = []
                        t, checksum = timed(mixed, db, root, fast, None, costs)
                        if fast:
                            row["record_s"] = round(sum(costs), 7)
                    else:
                        t = trial(root/f"{case}-{i}-{int(fast)}", policy, pin, case, fast)
                    row["candidate" if fast else "baseline"] = round(t, 7)
                if i:
                    rows.append(row)
            result["trials"][case] = rows
        db.close()
        result["simulated"] = simulated(root/"synthetic")
        result["peak_mib"] = [resource.getrusage(k).ru_maxrss/1024 for k in
                              (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)]
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
