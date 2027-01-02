"""Run python bench.py on Linux. Only stdout is used for the JSON summary."""
import time
START = time.perf_counter()
import json
import multiprocessing
import platform
import resource
import tempfile
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import cadquery as cq
import numpy as np
import scipy
from flow import Duct, build, check, digest
from verify import verify

clock = time.perf_counter
BASE = (Duct(6, 4, 8), Duct(8, 5, 10))
EDIT = (replace(BASE[0], width=6.5), BASE[1])
PRESSURE = tuple(replace(d, gradient=d.gradient*1.02) for d in BASE)


def gate(specs, artifacts, reports):
    check(len(specs) == len(artifacts) == len(reports) == 2, "incomplete")
    for spec, item, report in zip(specs, artifacts, reports):
        check(spec == item.spec and report["identity"] == (
            spec, digest(item.step.read_bytes()), digest(item.field.read_bytes())),
            "stale verification")


def run(pool, folder, specs, prior, mode):
    start = clock()
    artifacts, records, futures = [], [], []

    def dispatch(i):
        records[i]["dispatch"] = clock()
        futures.append(pool.submit(verify, specs[i], artifacts[i]))

    for i, spec in enumerate(specs):
        item, record = build(spec, folder/str(i), prior[i], mode)
        artifacts.append(item)
        records.append(record)
        if mode == "event":
            dispatch(i)
    if mode != "event":
        for i in range(len(specs)):
            dispatch(i)
    reports = [f.result() for f in futures]
    gate(specs, artifacts, reports)
    elapsed = clock()-start
    for record, report in zip(records, reports):
        record.update(wait_s=record["dispatch"]-record["ready"],
                      queue_s=report["start"]-record["dispatch"],
                      verify_s=report["finish"]-report["start"])
        del record["dispatch"], record["ready"]
        for key in ("flow_m3_s", "error", "residual"):
            record["verified_"+key] = report[key]
    return artifacts, dict(mode=mode, seconds=elapsed, parts=records)


def main():
    imported = clock()-START
    with tempfile.TemporaryDirectory() as tmp, ProcessPoolExecutor(
            max_workers=1, mp_context=multiprocessing.get_context("spawn")) as pool:
        root = Path(tmp)
        prior, setup = run(pool, root/"base", BASE, [None]*2, "full")
        results = {}
        for name, specs in (("incremental", EDIT), ("warm", PRESSURE), ("event", EDIT)):
            rows = []
            for i in range(9):
                modes = ("full", name) if i%2 else (name, "full")
                pair = {}
                for mode in modes:
                    folder = root/name/str(i)/mode
                    folder.mkdir(parents=True)
                    pair[mode], row = run(pool, folder, specs, prior, mode)
                    if i:
                        rows.append(row)
                for a, b in zip(pair["full"], pair[name]):
                    x, y = [np.load(p.field, allow_pickle=False) for p in (a, b)]
                    check(np.max(abs(x-y)) <= 2e-8*np.max(x), "field mismatch")
                    if name != "warm":
                        check(a.field_hash == b.field_hash, "nonidentical field")
            results[name] = rows
    print(json.dumps(dict(python=platform.python_version(), numpy=np.__version__,
                          scipy=scipy.__version__, cadquery=cq.__version__,
                          import_s=imported, initial_verified_s=setup["seconds"],
                          total_s=clock()-START, runs=results,
                          peak_MiB=[resource.getrusage(who).ru_maxrss/1024 for who in
                                    (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)]),
                     indent=2))


if __name__ == "__main__":
    main()
