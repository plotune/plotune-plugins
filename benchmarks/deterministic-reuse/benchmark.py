"""Measure result reuse on top of a warm, revision-aware numeric workflow.

This local fixture is not a production cache. Requires NumPy; run
python benchmarks/deterministic-reuse/benchmark.py --runs 3
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import tempfile
import time

import numpy as np

SCRIPT = Path(__file__).resolve()
SOURCE_SHA = hashlib.sha256(SCRIPT.read_bytes()).hexdigest()
RUNTIME = {"python": platform.python_version(), "numpy": np.__version__,
           "platform": platform.system(), "architecture": platform.machine()}
PHASES = ("input_read", "input_hash_and_key", "cache_lookup", "cache_read_integrity",
          "compute", "output_hash_and_write", "independent_verify", "cache_publish")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def array_bytes(array):
    buf = io.BytesIO()
    np.save(buf, array, allow_pickle=False)
    return buf.getvalue()


def read_array(data):
    return np.load(io.BytesIO(data), allow_pickle=False)


def write_json(path, obj):
    path.write_bytes(canonical(obj))


def read_json(path):
    return json.loads(path.read_bytes())


def write_input(path, seed, size):
    # Plain educational numeric grid; deterministic seed and float64 format.
    path.write_bytes(array_bytes(np.random.default_rng(seed).random((size, size))))


def task(path, seed, *, steps=180, center_weight=0.5, software_revision="r1"):
    return {"path": str(path), "seed": seed, "steps": steps,
            "center_weight": center_weight, "software_revision": software_revision}


def manifest_for(spec, raw):
    # Paths do not affect this particular array computation. Other tools may
    # require path identity, resource settings, complete imported dependencies,
    # locale or more; this local fixture does not establish portable cache keys.
    return {"schema": 1, "input_sha256": digest(raw), "input_bytes": len(raw),
            "input_format": "npy/float64", "seed": spec["seed"],
            "algorithm": "periodic smoothing", "boundary": "periodic",
            "steps": spec["steps"], "center_weight": spec["center_weight"],
            "software_revision": spec["software_revision"], "source_sha256": SOURCE_SHA,
            "runtime": RUNTIME.copy()}


def key_for(manifest):
    return digest(canonical(manifest))


def compute(raw, manifest):
    grid = read_array(raw)
    weight = manifest["center_weight"]
    steps = manifest["steps"]
    if grid.dtype != np.float64 or grid.ndim != 2 or steps < 0 or not 0 <= weight <= 1:
        raise ValueError("invalid input or configuration")
    neighbor = (1 - weight) / 4
    for _ in range(steps):
        grid = weight * grid + neighbor * (
            np.roll(grid, 1, 0) + np.roll(grid, -1, 0)
            + np.roll(grid, 1, 1) + np.roll(grid, -1, 1)
        )
    return array_bytes(grid)


def cache_find(cache, key, manifest):
    """Metadata lookup only; no output content is trusted at this point."""
    entry = cache / key
    try:
        meta = read_json(entry / "record.json")
    except (OSError, ValueError):
        return None, "absent_or_incomplete"
    if (not isinstance(meta, dict) or meta.get("status") != "complete" or meta.get("validation") != "PASS"
            or meta.get("key") != key or meta.get("manifest") != manifest
            or not isinstance(meta.get("output_sha256"), str)
            or not isinstance(meta.get("origin"), str) or not meta["origin"]):
        return None, "stale_or_failed"
    return meta, "candidate"


def cache_read(cache, key, meta):
    try:
        payload = (cache / key / "output.npy").read_bytes()
    except OSError:
        return None, "missing_output"
    if digest(payload) != meta["output_sha256"]:
        return None, "output_hash_mismatch"
    return payload, "hit"


def publish(cache, key, record, payload, origin):
    # Single writer in a private temporary directory. Do not overwrite existing
    # entries (including corrupted/incomplete ones); they stay misses here.
    # This is not a production cache/locking/security protocol.
    if (cache / key).exists():
        return
    with tempfile.TemporaryDirectory(dir=cache, prefix=".candidate-") as tmp:
        staging = Path(tmp) / "entry"
        staging.mkdir()
        (staging / "output.npy").write_bytes(payload)
        write_json(staging / "record.json", {
            **record, "key": key, "status": "complete", "validation": "PASS",
            "origin": origin,
        })
        staging.rename(cache / key)  # publish both files together, after verifier


def oracle(grid, manifest):
    # Independent Fourier solution of the periodic smoothing recurrence, rather
    # than rerunning the producing implementation.
    h, w = grid.shape
    center = manifest["center_weight"]
    factors = center + (1 - center) / 2 * (
        np.cos(2 * np.pi * np.fft.fftfreq(h))[:, None]
        + np.cos(2 * np.pi * np.fft.fftfreq(w))[None, :]
    )
    return np.fft.ifft2(np.fft.fft2(grid) * factors ** manifest["steps"]).real


def verify_job(job):
    manifest = job["record"]["manifest"]
    source = Path(job["path"]).read_bytes()
    output = Path(job["output"]).read_bytes()
    if manifest_for(job["spec"], source) != manifest:
        raise ValueError("input or runtime revision mismatch")
    if digest(output) != job["record"]["output_sha256"]:
        raise ValueError("output hash mismatch")
    grid, actual = read_array(source), read_array(output)
    expected = oracle(grid, manifest)
    if (actual.shape != grid.shape or actual.dtype != np.float64
            or not np.all(np.isfinite(actual))
            or not np.allclose(actual, expected, rtol=2e-12, atol=2e-12)):
        raise ValueError("independent numerical oracle failed")


def verify_batch(path):
    jobs = read_json(path)
    for job in jobs:
        verify_job(job)
    return len(jobs)


def run_batch(specs, folder, cache=None, *, inject_invalid_output=False, observer=None):
    """Both variants use this same already-warm producer and fresh verifier."""
    folder.mkdir()
    times = {phase: 0.0 for phase in PHASES}
    reasons, jobs, pending, results = Counter(), [], [], []
    start = time.perf_counter()
    for ix, spec in enumerate(specs):
        span = observer.begin("prepare_result", f"{folder.name}-{ix}") if observer else None
        key, manifest = None, None
        try:
            t = time.perf_counter()
            raw = Path(spec["path"]).read_bytes()
            times["input_read"] += time.perf_counter() - t
            t = time.perf_counter()
            manifest = manifest_for(spec, raw)
            key = key_for(manifest)
            times["input_hash_and_key"] += time.perf_counter() - t
            payload, origin, reason = None, None, "disabled"
            if cache is not None:
                t = time.perf_counter()
                meta, reason = cache_find(cache, key, manifest)
                times["cache_lookup"] += time.perf_counter() - t
                if meta is not None:
                    t = time.perf_counter()
                    payload, reason = cache_read(cache, key, meta)
                    times["cache_read_integrity"] += time.perf_counter() - t
                    if payload is not None:
                        origin = meta["origin"]
            reasons[reason] += 1
            miss = payload is None
            if miss:
                t = time.perf_counter()
                payload = compute(raw, manifest)
                times["compute"] += time.perf_counter() - t
            if inject_invalid_output:
                payload = array_bytes(np.zeros_like(read_array(raw)))
            t = time.perf_counter()
            output = folder / f"{ix}.npy"
            output.write_bytes(payload)
            record = {"manifest": manifest, "output_sha256": digest(payload)}
            write_json(folder / f"{ix}.json", record)
            times["output_hash_and_write"] += time.perf_counter() - t
            jobs.append({"path": spec["path"], "output": str(output), "spec": spec, "record": record})
            results.append(record)
            # Execution origin is distinct from the scientific result. A hit is not
            # a new computation; the independent checker below still runs.
            origin = origin or f"{folder.name}/{ix}"
            if miss and cache is not None:
                pending.append((key, record, output, origin))
            write_json(folder / f"{ix}.execution.json", {
                "source": "computed" if miss else "reused", "origin": origin,
            })
        except Exception as exc:
            if observer:
                observer.finish(span, outcome="failed", error_kind=type(exc).__name__,
                                revision_sha256=key,
                                input_sha256=manifest["input_sha256"] if manifest else None)
            raise
        if observer:
            observer.finish(span, outcome="output_prepared", revision_sha256=key,
                            input_sha256=manifest["input_sha256"],
                            artifact_sha256=record["output_sha256"],
                            artifact_bytes=len(payload), cache_status=reason)
    check_path = folder / "verify-jobs.json"
    write_json(check_path, jobs)
    checked_set = digest(canonical(results)) if observer else None
    verify_span = observer.begin("independent_verify", f"{folder.name}-verify",
                                 dependencies=[f"{folder.name}-{i}" for i in range(len(jobs))]) if observer else None
    t = time.perf_counter()
    # New process, no producer memory and no cached verdict. Every output is
    # checked including all hits, before any missed result can be published.
    try:
        subprocess.run([sys.executable, str(SCRIPT), "--verify", str(check_path)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    except Exception as exc:
        if observer:
            observer.finish(verify_span, outcome="failed", error_kind=type(exc).__name__,
                            revision_sha256=checked_set)
        raise
    times["independent_verify"] += time.perf_counter() - t
    if observer:
        observer.finish(verify_span, outcome="passed", revision_sha256=checked_set,
                        evidence_sha256=checked_set)
    publish_span = observer.begin("cache_publish", f"{folder.name}-publish",
                                  dependencies=[f"{folder.name}-verify"]) if observer and pending else None
    t = time.perf_counter()
    try:
        for key, record, output, origin in pending:
            publish(cache, key, record, output.read_bytes(), origin)
    except Exception as exc:
        if publish_span is not None:
            observer.finish(publish_span, outcome="failed", error_kind=type(exc).__name__,
                            revision_sha256=checked_set)
        raise
    if pending:
        times["cache_publish"] += time.perf_counter() - t
    if publish_span is not None:
        observer.finish(publish_span, outcome="completed", revision_sha256=checked_set)
    times["wall"] = time.perf_counter() - start
    # Keep provenance separate: original versus reused execution history differs.
    return {"times": times, "reasons": dict(reasons), "results": results,
            "verified": len(jobs)}


def fixture(root):
    paths = []
    for i in range(7):
        path = root / f"grid-{i}.npy"
        write_input(path, i, 384)
        paths.append(path)
    original = [task(path, i) for i, path in enumerate(paths[:6])]
    changed = original[:3] + [
        task(paths[3], 3, software_revision="r2"),
        task(paths[4], 4, steps=181, center_weight=0.55),
        task(paths[6], 6),
    ]
    return {"all_miss": original, "repeated": original, "some_changed": changed}


def workflow(specs, root, *, use_cache, observer=None):
    root.mkdir()
    cache = root / "cache" if use_cache else None
    if cache is not None:
        cache.mkdir()
    return {name: run_batch(batch, root / name, cache, observer=observer)
            for name, batch in specs.items()}


def negative_checks(root):
    """Fast, independent validation of identity and publication boundaries."""
    path = root / "input.npy"
    write_input(path, 12, 16)
    spec = task(path, 12, steps=4)
    raw = path.read_bytes()
    manifest = manifest_for(spec, raw)
    key = key_for(manifest)
    changed_manifests = []
    for field, value in (("software_revision", "r2"), ("source_sha256", "d"*64),
                         ("seed", 13), ("steps", 5), ("center_weight", 0.6)):
        changed = deepcopy(manifest)
        changed[field] = value
        assert key_for(changed) != key, field
        changed_manifests.append(changed)
    changed = deepcopy(manifest)
    changed["runtime"]["numpy"] = "different-fixture-version"
    assert key_for(changed) != key
    changed_manifests.append(changed)
    # Same path, same length, same timestamp, changed bytes must miss.
    import os
    stamp = path.stat()
    write_input(path, 13, 16)
    os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    assert path.stat().st_size == stamp.st_size and path.stat().st_mtime_ns == stamp.st_mtime_ns
    assert key_for(manifest_for(spec, path.read_bytes())) != key
    path.write_bytes(raw)

    cache = root / "cache"
    cache.mkdir()
    initial = run_batch([spec], root / "initial", cache)
    assert run_batch([spec], root / "reuse", cache)["reasons"] == {"hit": 1}
    for changed in changed_manifests:
        assert cache_find(cache, key_for(changed), changed)[1] == "absent_or_incomplete"
    write_input(path, 13, 16)
    os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    same_metadata = run_batch([spec], root / "same_metadata_changed_data", cache)
    assert same_metadata["reasons"] == {"absent_or_incomplete": 1}
    assert same_metadata["results"] != initial["results"]
    path.write_bytes(raw)
    entry = cache / key
    record_path, output_path = entry / "record.json", entry / "output.npy"
    original_record, original_output = record_path.read_bytes(), output_path.read_bytes()
    meta = read_json(record_path)
    assert cache_find(cache, key, manifest)[1] == "candidate"
    meta["status"] = "failed"
    write_json(record_path, meta)
    assert cache_find(cache, key, manifest)[1] == "stale_or_failed"
    fallback = run_batch([spec], root / "failed_entry", cache)
    assert fallback["reasons"] == {"stale_or_failed": 1} and fallback["results"] == initial["results"]
    write_json(record_path, [])
    assert cache_find(cache, key, manifest)[1] == "stale_or_failed"
    record_path.unlink()
    assert cache_find(cache, key, manifest)[1] == "absent_or_incomplete"
    record_path.write_bytes(original_record)
    output_path.unlink()
    meta, _ = cache_find(cache, key, manifest)
    assert cache_read(cache, key, meta)[1] == "missing_output"
    output_path.write_bytes(original_output[:-1] + bytes([original_output[-1] ^ 1]))
    assert cache_read(cache, key, meta)[1] == "output_hash_mismatch"
    fallback = run_batch([spec], root / "tampered_entry", cache)
    assert fallback["reasons"] == {"output_hash_mismatch": 1} and fallback["results"] == initial["results"]
    output_path.write_bytes(original_output)
    meta["manifest"]["steps"] += 1
    write_json(record_path, meta)
    assert cache_find(cache, key, manifest)[1] == "stale_or_failed"
    record_path.write_bytes(original_record)
    # Passing integrity fields are not independent verification: a changed
    # payload with a matching rewritten hash is rejected by the numerical check.
    wrong = array_bytes(np.zeros((16, 16), dtype=np.float64))
    output_path.write_bytes(wrong)
    meta = read_json(record_path)
    meta["output_sha256"] = digest(wrong)
    write_json(record_path, meta)
    try:
        run_batch([spec], root / "wrong_cache", cache)
        raise AssertionError("bad numerical result accepted")
    except subprocess.CalledProcessError:
        pass
    # A verifier failure or failed compute must not publish a new reusable entry.
    invalid = {**spec, "steps": 7}
    invalid_key = key_for(manifest_for(invalid, raw))
    try:
        run_batch([invalid], root / "failed_verify", cache, inject_invalid_output=True)
        raise AssertionError("invalid verifier output accepted")
    except subprocess.CalledProcessError:
        assert not (cache / invalid_key).exists()
    failed = {**spec, "steps": -1}
    try:
        run_batch([failed], root / "failed_compute", cache)
        raise AssertionError("invalid computation accepted")
    except ValueError:
        assert not (cache / key_for(manifest_for(failed, raw))).exists()
    return ["software revision/source, seed, configuration and tool-version identity",
            "same-length/same-mtime input content change",
            "failed, incomplete, missing and stale cache entry rejection",
            "payload hash mismatch rejection", "independent oracle for hit",
            "no publication after verify/compute failure"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--checks-only", action="store_true")
    parser.add_argument("--verify", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.verify:
        verify_batch(args.verify)
        return
    if args.runs < 1:
        parser.error("--runs must be positive")
    with tempfile.TemporaryDirectory(prefix="deterministic-reuse-") as tmp:
        root = Path(tmp)
        check_root = root / "checks"
        check_root.mkdir()
        checks = negative_checks(check_root)
        if args.checks_only:
            print(json.dumps({"checks": checks}, indent=2))
            return
        specs = fixture(root)
        samples = {"warm_no_reuse": [], "warm_with_reuse": []}
        for i in range(args.runs):
            order = ("warm_no_reuse", "warm_with_reuse") if i % 2 == 0 else (
                "warm_with_reuse", "warm_no_reuse")
            pair = {}
            for mode in order:
                pair[mode] = workflow(specs, root / f"{i}-{mode}", use_cache=mode == "warm_with_reuse")
                samples[mode].append(pair[mode])
                print(f"{i+1} {mode}: " + ", ".join(
                    f"{name} {v['times']['wall']:.3f}s" for name, v in pair[mode].items()), flush=True)
            for scenario in specs:
                base, reused = pair["warm_no_reuse"][scenario], pair["warm_with_reuse"][scenario]
                assert base["results"] == reused["results"], (scenario, "nonidentical result bytes/manifest")
                assert base["verified"] == reused["verified"] == 6
            candidate = pair["warm_with_reuse"]
            for scenario, hits in (("all_miss", 0), ("repeated", 6), ("some_changed", 3)):
                assert candidate[scenario]["reasons"].get("hit", 0) == hits
        medians = {mode: {scenario: {phase: statistics.median(
            x[scenario]["times"][phase] for x in runs) for phase in (*PHASES, "wall")}
            for scenario in specs} for mode, runs in samples.items()}
        all_samples = {mode: {scenario: [x[scenario]["times"]["wall"] for x in runs]
                              for scenario in specs} for mode, runs in samples.items()}
        total_wall = {mode: [sum(x[scenario]["times"]["wall"] for scenario in specs)
                             for x in runs] for mode, runs in samples.items()}
        print(json.dumps({
            "runtime": RUNTIME, "shape": [384, 384], "dtype": "float64",
            "tasks_per_scenario": 6, "pairs": args.runs,
            "candidate_hits": {"all_miss": 0, "repeated": 6, "some_changed": 3},
            "seconds_samples": all_samples, "seconds_medians_by_phase": medians,
            "total_sequence_wall_samples": total_wall,
            "total_sequence_wall_medians": {mode: statistics.median(values)
                                            for mode, values in total_wall.items()},
            "checks": checks,
        }, indent=2))


if __name__ == "__main__":
    main()
