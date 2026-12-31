"""Measure passive boundary-record overhead on the warm W07 reuse workflow.

Local benchmark only; not a production logging runtime or profiling framework.
Run: python benchmarks/workflow-observability/benchmark.py --runs 5
"""
from __future__ import annotations

import argparse
from collections import Counter
import importlib.util
import json
from pathlib import Path
import platform
import re
import statistics
import subprocess
import tempfile
import time

BASE = Path(__file__).resolve().parents[1] / "deterministic-reuse" / "benchmark.py"
spec = importlib.util.spec_from_file_location("w07_fixture", BASE)
w07 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w07)
OPERATIONS = {
    "prepare_result": ("numpy.periodic-smoothing", w07.RUNTIME["numpy"], "producer"),
    "independent_verify": ("numpy.fourier-oracle", w07.RUNTIME["numpy"], "caller_observed_subprocess"),
    "cache_publish": ("fixture.publish", w07.RUNTIME["python"], "producer"),
}
HASH = re.compile(r"^[0-9a-f]{64}$")
ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
CACHE = {"hit", "disabled", "absent_or_incomplete", "stale_or_failed",
         "missing_output", "output_hash_mismatch"}
OUTCOMES = {"output_prepared", "passed", "failed", "completed"}
ERRORS = {"ValueError", "CalledProcessError", "OSError", "FileNotFoundError"}


def safe_hash(value):
    return value if isinstance(value, str) and HASH.fullmatch(value) else None


def safe_id(value):
    # Fixture-generated pseudonymous IDs, not a sanitizer for arbitrary prompts,
    # file paths or command arguments.
    return value if isinstance(value, str) and ID.fullmatch(value) else None


def rss_high_water_bytes():
    if platform.system() != "Linux":
        return None
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024


class Observer:
    """Single writer, bounded, no additional process, no raw args or prompts."""

    def __init__(self, path, run_id, *, cap=64):
        self.epoch = time.monotonic_ns()
        self.run_id = safe_id(run_id)
        self.cap = cap
        self.count = self.dropped = self.bytes_written = self.call_ns = 0
        self.file = None
        self.unavailable = False
        try:
            self.file = path.open("x", encoding="utf-8")
        except OSError:
            self.unavailable = True

    def begin(self, operation, task_id, *, dependencies=()):
        t = time.perf_counter_ns()
        if self.unavailable or self.count >= self.cap:
            self.dropped += 1
            return None
        # IDs in this fixture are generated from fixed scenario names and index.
        span = {
            "operation": operation if operation in OPERATIONS else "unknown",
            "task_id": safe_id(task_id),
            "dependency_ids": [v for x in dependencies if (v := safe_id(x)) is not None],
            "start_offset_ns": time.monotonic_ns() - self.epoch,
            "cpu_start": time.process_time_ns(),
        }
        self.call_ns += time.perf_counter_ns() - t
        return span

    def finish(self, span, *, outcome, **metadata):
        if span is None:
            return
        t = time.perf_counter_ns()
        end = time.monotonic_ns() - self.epoch
        operation = span["operation"]
        tool, version, observed = OPERATIONS.get(operation, (None, None, "unknown"))
        cache = metadata.get("cache_status")
        error = metadata.get("error_kind")
        nbytes = metadata.get("artifact_bytes")
        record = {
            "schema": 1, "run_id": self.run_id, "worker_id": "fixture-observer",
            "clock_domain": self.run_id, "task_id": span["task_id"],
            "dependency_ids": span["dependency_ids"], "operation": operation,
            "observed_scope": observed, "tool": tool, "tool_version": version,
            "code_sha256": w07.SOURCE_SHA, "revision_sha256": safe_hash(metadata.get("revision_sha256")),
            "input_sha256": safe_hash(metadata.get("input_sha256")),
            "artifact_sha256": safe_hash(metadata.get("artifact_sha256")),
            "evidence_sha256": safe_hash(metadata.get("evidence_sha256")),
            "start_offset_ns": span["start_offset_ns"],
            "elapsed_ns": end - span["start_offset_ns"],
            "outcome": outcome if outcome in OUTCOMES else "unknown",
            "error_kind": error if error in ERRORS else ("other" if error is not None else None),
            "cache_status": cache if cache in CACHE else None,
            "artifact_bytes": nbytes if type(nbytes) is int and nbytes >= 0 else None,
            # Process CPU/high-water only for the producer; no false resource
            # measurements for the child verifier just because its caller waited.
            "producer_cpu_ns": (time.process_time_ns() - span["cpu_start"] if observed == "producer" else None),
            "producer_rss_high_water_bytes": rss_high_water_bytes() if observed == "producer" else None,
            "os_io_bytes": None, "queue_wait_ns": None, "model_turn_ns": None,
        }
        # Allowlisted fields only: not raw command, prompt, exception text,
        # absolute path, raw arguments or arbitrary metadata.
        line = json.dumps(record, separators=(",", ":"), sort_keys=True) + "\n"
        try:
            self.file.write(line)
            self.file.flush()
            self.count += 1
            self.bytes_written += len(line.encode())
        except OSError:
            self.unavailable = True
            self.dropped += 1
        self.call_ns += time.perf_counter_ns() - t

    def close(self):
        if self.file is not None:
            try:
                self.file.close()
            except OSError:
                self.unavailable = True


def read_records(path):
    rows, invalid = [], 0
    for line in path.read_text().splitlines():
        try:
            record = json.loads(line)
            if not isinstance(record, dict):
                raise ValueError("non-record")
            rows.append(record)
        except (ValueError, TypeError):
            invalid += 1
    return rows, invalid


def interval_summary(rows):
    """Fixture summary only. Never combine absolute clocks across machines."""
    elapsed = [r["elapsed_ns"] for r in rows
               if type(r.get("elapsed_ns")) is int and r["elapsed_ns"] >= 0]
    comparable = all(isinstance(r.get("clock_domain"), str)
                     and type(r.get("start_offset_ns")) is int and r["start_offset_ns"] >= 0
                     and type(r.get("elapsed_ns")) is int and r["elapsed_ns"] >= 0
                     for r in rows) and len({r["clock_domain"] for r in rows}) == 1
    covered = None
    if comparable:
        intervals = sorted((r["start_offset_ns"], r["start_offset_ns"] + r["elapsed_ns"]) for r in rows)
        lo, hi = intervals[0]
        covered = 0
        for start, end in intervals[1:]:
            if start > hi:
                covered += hi - lo
                lo, hi = start, end
            else:
                hi = max(hi, end)
        covered += hi - lo
    return {"sum_observed_ns": sum(elapsed), "same_clock_covered_ns": covered,
            "unknown_elapsed_count": len(rows) - len(elapsed)}


def dependency_chain_lower_bound(rows):
    """Only a chain duration lower bound, not a measured wall-time critical path."""
    by_id = {r["task_id"]: r for r in rows}
    if len(by_id) != len(rows):
        return None
    memo, active = {}, set()

    def longest(key):
        if key in memo:
            return memo[key]
        if key in active or key not in by_id:
            raise ValueError("cycle or missing dependency")
        row = by_id[key]
        elapsed = row.get("elapsed_ns")
        if type(elapsed) is not int or elapsed < 0:
            raise ValueError("unknown time")
        active.add(key)
        value = elapsed + max((longest(x) for x in row.get("dependency_ids", [])), default=0)
        active.remove(key)
        memo[key] = value
        return value

    try:
        return max((longest(key) for key in by_id), default=0)
    except ValueError:
        return None


def check_rows(rows, workflow):
    assert Counter(r["operation"] for r in rows) == {
        "prepare_result": 18, "independent_verify": 3, "cache_publish": 2}
    assert len({r["task_id"] for r in rows}) == len(rows)
    assert all(r["worker_id"] == "fixture-observer" for r in rows)
    assert all(r["elapsed_ns"] >= 0 and r["queue_wait_ns"] is None
               and r["model_turn_ns"] is None and r["os_io_bytes"] is None for r in rows)
    by_id = {r["task_id"]: r for r in rows}
    assert sum(r["cache_status"] == "hit" for r in rows) == 9
    for name, batch in workflow.items():
        for i, result in enumerate(batch["results"]):
            r = by_id[f"{name}-{i}"]
            assert r["outcome"] == "output_prepared"  # not independent PASS
            assert r["revision_sha256"] == w07.key_for(result["manifest"])
            assert r["artifact_sha256"] == result["output_sha256"]
            assert r["input_sha256"] == result["manifest"]["input_sha256"]
            assert r["code_sha256"] == w07.SOURCE_SHA
            assert r["producer_cpu_ns"] >= 0
            if platform.system() == "Linux":
                assert r["producer_rss_high_water_bytes"] > 0
        v = by_id[f"{name}-verify"]
        assert v["outcome"] == "passed"
        assert v["observed_scope"] == "caller_observed_subprocess"
        assert v["producer_cpu_ns"] is None and v["producer_rss_high_water_bytes"] is None
        assert v["dependency_ids"] == [f"{name}-{i}" for i in range(6)]
        assert v["evidence_sha256"] == w07.digest(w07.canonical(batch["results"]))
        if name != "repeated":
            p = by_id[f"{name}-publish"]
            assert p["outcome"] == "completed" and p["dependency_ids"] == [v["task_id"]]
    summary = interval_summary(rows)
    assert summary["same_clock_covered_ns"] == summary["sum_observed_ns"]
    return summary


def checks_only(root):
    path = root / "minimal.jsonl"
    ob = Observer(path, "missing-data", cap=1)
    outer_start = time.monotonic_ns()
    span = ob.begin("prepare_result", "missing-fields")
    time.sleep(0.005)  # synthetic timing correctness check, outside timed workload
    ob.finish(span, outcome="output_prepared", artifact_sha256="SECRET_IN_PATH",
              raw_command="SECRET_TOKEN", argv=["SECRET_ARGUMENT"], prompt="SECRET_PROMPT",
              error_kind="SECRET_ERROR_TEXT")
    outer_elapsed = time.monotonic_ns() - outer_start
    ob.finish(ob.begin("prepare_result", "over-cap"), outcome="completed")
    ob.close()
    rows, invalid = read_records(path)
    assert invalid == 0 and ob.count == 1 and ob.dropped == 1
    assert "SECRET" not in path.read_text()
    assert rows[0]["artifact_sha256"] is None and rows[0]["revision_sha256"] is None
    assert 5_000_000 <= rows[0]["elapsed_ns"] <= outer_elapsed
    assert rows[0]["error_kind"] == "other"
    assert rows[0]["queue_wait_ns"] is None and rows[0]["model_turn_ns"] is None
    with path.open("a") as f:
        f.write('{"incomplete"')
    assert read_records(path)[1] == 1
    unavailable = Observer(root / "missing-dir" / "no.jsonl", "unavailable")
    unavailable.finish(unavailable.begin("prepare_result", "x"), outcome="completed")
    assert unavailable.unavailable and unavailable.dropped == 1
    unavailable.close()
    # An unavailable recorder must not interrupt actual work or validation.
    array = root / "input.npy"
    w07.write_input(array, 4, 16)
    job = w07.task(array, 4, steps=4)
    cache = root / "cache"
    cache.mkdir()
    ok = w07.run_batch([job], root / "unlogged", cache, observer=unavailable)
    assert ok["verified"] == 1
    path = root / "failed.jsonl"
    ob = Observer(path, "failed-work")
    try:
        w07.run_batch([{**job, "steps": -1}], root / "bad_compute", cache, observer=ob)
        raise AssertionError("failed compute accepted")
    except ValueError:
        pass
    try:
        w07.run_batch([{**job, "steps": 9}], root / "bad_verify", cache,
                      observer=ob, inject_invalid_output=True)
        raise AssertionError("failed verification accepted")
    except subprocess.CalledProcessError:
        pass
    ob.close()
    rows, invalid = read_records(path)
    assert invalid == 0
    assert [r["outcome"] for r in rows] == ["failed", "output_prepared", "failed"]
    assert rows[0]["error_kind"] == "ValueError"
    assert rows[-1]["operation"] == "independent_verify" and rows[-1]["evidence_sha256"] is None
    assert all(r["operation"] != "cache_publish" for r in rows)
    # Synthetic ns values to test overlap interpretation only; not performance.
    simulated = [
        {"task_id": "a", "dependency_ids": [], "worker_id": "a", "clock_domain": "simulated",
         "start_offset_ns": 0, "elapsed_ns": 4},
        {"task_id": "b", "dependency_ids": [], "worker_id": "b", "clock_domain": "simulated",
         "start_offset_ns": 1, "elapsed_ns": 4},
        {"task_id": "c", "dependency_ids": ["a", "b"], "worker_id": "lead", "clock_domain": "simulated",
         "start_offset_ns": 5, "elapsed_ns": 2},
    ]
    assert interval_summary(simulated) == {
        "sum_observed_ns": 10, "same_clock_covered_ns": 7, "unknown_elapsed_count": 0}
    assert dependency_chain_lower_bound(simulated) == 6
    simulated[1]["clock_domain"] = "different-machine"
    assert interval_summary(simulated)["same_clock_covered_ns"] is None
    simulated[1]["elapsed_ns"] = None
    assert interval_summary(simulated)["unknown_elapsed_count"] == 1
    assert dependency_chain_lower_bound(simulated) is None
    return ["allowlisted metadata/missing data; no raw command, prompt, error text or secret pointer",
            "synthetic duration bounded by independent outer clock",
            "bounded records; malformed/truncated record identified",
            "unavailable recorder does not interrupt work",
            "failed task/verification recorded without evidence or publish",
            "simulated overlapping intervals distinct from summed durations and dependency-chain lower bound",
            "no union across distinct clocks; unknown durations stay unknown"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--checks-only", action="store_true")
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be positive")
    samples = {"warm_reuse": [], "warm_reuse_observed": []}
    with tempfile.TemporaryDirectory(prefix="workflow-observability-") as tmp:
        root = Path(tmp)
        check_root = root / "checks"
        check_root.mkdir()
        checks = checks_only(check_root)
        if args.checks_only:
            print(json.dumps({"checks": checks}, indent=2))
            return
        fixture = w07.fixture(root)
        for i in range(args.runs):
            order = ("warm_reuse", "warm_reuse_observed") if i % 2 == 0 else (
                "warm_reuse_observed", "warm_reuse")
            pair = {}
            for mode in order:
                is_observed = mode == "warm_reuse_observed"
                record_path = root / f"{i}-{mode}.jsonl"
                t = time.perf_counter_ns()
                ob = Observer(record_path, f"pair-{i}") if is_observed else None
                result = w07.workflow(fixture, root / f"{i}-{mode}", use_cache=True, observer=ob)
                if ob:
                    ob.close()
                wall = time.perf_counter_ns() - t
                meta = {"whole_sequence_ns": wall}
                if ob:
                    rows, invalid = read_records(record_path)
                    assert invalid == 0 and not ob.unavailable and ob.dropped == 0
                    summary = check_rows(rows, result)
                    assert summary["same_clock_covered_ns"] <= wall
                    totals = Counter()
                    for record in rows:
                        bucket = record["operation"]
                        if bucket == "prepare_result":
                            bucket += "_hit" if record["cache_status"] == "hit" else "_miss"
                        totals[bucket] += record["elapsed_ns"]
                    meta.update({"observer_call_ns": ob.call_ns, "record_bytes": ob.bytes_written,
                                 "record_count": ob.count, "observed_span_ns": summary["sum_observed_ns"],
                                 "operation_totals_ns": dict(totals)})
                pair[mode] = result
                samples[mode].append(meta)
                print(f"{i+1} {mode}: {wall/1e9:.3f}s", flush=True)
            for name in fixture:
                baseline, observed = pair["warm_reuse"][name], pair["warm_reuse_observed"][name]
                assert baseline["results"] == observed["results"]
                assert baseline["verified"] == observed["verified"] == 6
                assert baseline["reasons"] == observed["reasons"]
                assert baseline["reasons"].get("hit", 0) == {"all_miss": 0, "repeated": 6, "some_changed": 3}[name]
    wall_ns = {mode: [x["whole_sequence_ns"] for x in values] for mode, values in samples.items()}
    paired_delta_ns = [b-a for a,b in zip(wall_ns["warm_reuse"], wall_ns["warm_reuse_observed"])]
    observed = samples["warm_reuse_observed"]
    print(json.dumps({
        "runtime": w07.RUNTIME, "pairs": args.runs, "verified_tasks_per_sequence": 18,
        "candidate_hits_in_both_arms": 9,
        "whole_sequence_seconds": {mode: [x/1e9 for x in values] for mode, values in wall_ns.items()},
        "median_sequence_seconds": {mode: statistics.median(values)/1e9 for mode, values in wall_ns.items()},
        "paired_delta_ms": [x/1e6 for x in paired_delta_ns],
        "median_paired_delta_ms": statistics.median(paired_delta_ns)/1e6,
        "observer_call_ms": [x["observer_call_ns"]/1e6 for x in observed],
        "median_observer_call_ms": statistics.median(x["observer_call_ns"] for x in observed)/1e6,
        "record_counts": [x["record_count"] for x in observed],
        "record_bytes": [x["record_bytes"] for x in observed],
        "observed_span_seconds": [x["observed_span_ns"]/1e9 for x in observed],
        "median_operation_wall_ms_serial_fixture": {
            name: statistics.median(x["operation_totals_ns"][name] for x in observed)/1e6
            for name in observed[0]["operation_totals_ns"]},
        "checks": checks + ["exact output manifest/hash equivalence and identical cache hits",
                            "per-task timing and evidence IDs; caller-observed verifier only"],
    }, indent=2))


if __name__ == "__main__":
    main()
