"""Benign, local CadQuery fixture: fresh process vs reused authorized console.

Requires CadQuery (tested with 2.7.0). No network, plugin or paid model needed.
Run: python benchmarks/iterative-cad/benchmark.py --runs 3
The worker protocol is for this fixture only, not a production runtime.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import platform
import runpy
import statistics
import subprocess
import sys
import tempfile
import time

SCRIPT = Path(__file__).resolve()
# Neutral rectangular desk-organizer block, units mm. Ground truth independent
# of the CAD kernel: a rectangular solid's volume is the product of the sides.
DESIGNS = {"d1": [30, 20, 4], "d2": [30, 20, 5]}
COEFFICIENTS = {"s1": 2, "s2": 3}
OPERATIONS = [
    ("design", "d1"), ("geometry", "d1"), ("software", "s1"),
    ("estimate", "d1", "s1"), ("verify", "d1", "s1"),
    ("software", "s2"), ("estimate", "d1", "s1"),  # stale software
    ("estimate", "d1", "s2"), ("verify", "d1", "s2"),
    ("design", "d2"), ("geometry", "d1"),  # stale geometry
    ("estimate", "d2", "s2"),  # no analysis for new geometry
    ("geometry", "d2"), ("estimate", "d2", "s2"), ("verify", "d2", "s2"),
    ("export", "d2"),
]
EXPECTED = {6: "STALE_SOFTWARE", 10: "STALE_GEOMETRY", 11: "MISSING_GEOMETRY"}


def put(folder, name, data):
    path = folder / name
    # Only completed writes become durable records.
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, sort_keys=True) + "\n")
    tmp.replace(path)


def get(folder, name):
    return json.loads((folder / name).read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def volume_record(folder, geometry):
    return get(folder, f"geometry-{geometry}.json")


def reject(reason):
    return {"status": reason}


def run_operation(folder, operation):
    name, *args = operation
    checkpoint = folder / "state.json"
    state = get(folder, "state.json") if checkpoint.exists() else {}
    if name == "design":
        import cadquery as cq  # lazy: no CAD import for software-only operations
        revision = args[0]
        dims = DESIGNS[revision]
        shape = cq.Workplane("XY").box(*dims).val()
        path = folder / f"{revision}.brep"
        shape.exportBrep(str(path))
        put(folder, f"design-{revision}.json", {
            "revision": revision, "dimensions_mm": dims,
            "geometry_sha256": digest(path), "cadquery": cq.__version__,
        })
        state["design"] = revision
        put(folder, "state.json", state)
    elif name == "software":
        revision = args[0]
        source = folder / f"{revision}.py"
        # Fixed trusted synthetic program; no arbitrary input execution.
        source.write_text(f"def estimate(volume_mm3):\n    return volume_mm3 * {COEFFICIENTS[revision]}\n")
        put(folder, f"software-{revision}.json", {
            "revision": revision, "software_sha256": digest(source),
        })
        state["software"] = revision
        put(folder, "state.json", state)
    elif name in {"geometry", "estimate", "verify", "export"}:
        geometry = args[0]
        if state.get("design") != geometry:
            return reject("STALE_GEOMETRY")
        design = get(folder, f"design-{geometry}.json")
        path = folder / f"{geometry}.brep"
        if digest(path) != design["geometry_sha256"]:
            return reject("GEOMETRY_IDENTITY_MISMATCH")
        if name in {"geometry", "export"}:
            # Validate current revisions and durable identities before importing
            # CAD in either mode; negative cases must not inflate cold timings.
            import cadquery as cq
            shape = cq.Shape.importBrep(str(path))
            if name == "geometry":
                put(folder, f"geometry-{geometry}.json", {
                    "design": geometry, "geometry_sha256": digest(path),
                    "volume_mm3": round(shape.Volume(), 9), "cadquery": cq.__version__,
                })
            else:
                step = folder / "final.step"
                shape.exportStep(str(step))
                roundtrip = cq.importers.importStep(str(step)).val()
                bounds = roundtrip.BoundingBox()
                put(folder, "export-check.json", {
                    "design": geometry,
                    "volume_mm3": round(roundtrip.Volume(), 9),
                    "dimensions_mm": [round(v, 9) for v in (bounds.xlen, bounds.ylen, bounds.zlen)],
                })
        else:
            software = args[1]
            if state.get("software") != software:
                return reject("STALE_SOFTWARE")
            software_path = folder / f"{software}.py"
            metadata = get(folder, f"software-{software}.json")
            if digest(software_path) != metadata["software_sha256"]:
                return reject("SOFTWARE_IDENTITY_MISMATCH")
            if not (folder / f"geometry-{geometry}.json").exists():
                return reject("MISSING_GEOMETRY")
            record = volume_record(folder, geometry)
            if record["geometry_sha256"] != digest(path):
                return reject("STALE_ANALYSIS")
            output_name = f"estimate-{geometry}-{software}.json"
            if name == "estimate":
                estimate = runpy.run_path(str(software_path))["estimate"]
                put(folder, output_name, {
                    "design": geometry, "software": software,
                    "geometry_sha256": digest(path), "software_sha256": digest(software_path),
                    "geometry_analysis_sha256": digest(folder / f"geometry-{geometry}.json"),
                    "estimated_quantity": estimate(record["volume_mm3"]),
                })
            else:
                # Separate fresh process, no CAD/worker memory or estimator
                # invocation: compare against independent analytic volume and
                # known requirement fixture coefficient.
                result = get(folder, output_name)
                a, b, c = DESIGNS[geometry]
                expected = a * b * c * COEFFICIENTS[software]
                assert record["volume_mm3"] == a * b * c
                assert result["estimated_quantity"] == expected
                assert result["geometry_sha256"] == digest(path)
                assert result["geometry_analysis_sha256"] == digest(folder / f"geometry-{geometry}.json")
                assert result["software_sha256"] == digest(software_path)
                put(folder, f"verification-{geometry}-{software}.json", {
                    "design": geometry, "software": software, "expected": expected,
                    "actual": result["estimated_quantity"], "result": "PASS",
                })
    else:
        raise ValueError(f"Unknown operation: {name}")
    return {"status": "OK"}


def worker(folder):
    for line in sys.stdin:
        operation = json.loads(line)
        print(json.dumps(run_operation(folder, operation)), flush=True)


def cold(folder, operation):
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--worker", str(folder)],
        input=json.dumps(operation) + "\n", text=True, stdout=subprocess.PIPE,
        check=True, timeout=120,
    )
    return json.loads(result.stdout)


class Console:
    def __init__(self, folder):
        self.proc = subprocess.Popen(
            [sys.executable, "-u", str(SCRIPT), "--worker", str(folder)],
            text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        )

    def invoke(self, operation):
        self.proc.stdin.write(json.dumps(operation) + "\n")
        self.proc.stdin.flush()
        reply = self.proc.stdout.readline()
        if not reply:
            raise RuntimeError("worker ended unexpectedly")
        return json.loads(reply)

    def close(self, *, killed=False):
        if killed:
            self.proc.kill()
        else:
            self.proc.stdin.close()
        self.proc.wait(timeout=120)
        self.proc.stdout.close()
        if not self.proc.stdin.closed:
            self.proc.stdin.close()
        if not killed and self.proc.returncode:
            raise RuntimeError(f"worker exited {self.proc.returncode}")


def execute(folder, mode, *, restart=False):
    start = time.perf_counter()
    console = Console(folder) if mode == "persistent" else None
    status = []
    try:
        for ix, op in enumerate(OPERATIONS):
            if console and restart and ix == 12:
                # Simulate loss after the recorded incomplete-state rejection.
                console.close(killed=True)
                console = Console(folder)  # reads authoritative disk checkpoint
            result = cold(folder, op) if not console or op[0] == "verify" else console.invoke(op)
            actual = result["status"]
            assert actual == EXPECTED.get(ix, "OK"), (ix, op, result)
            status.append(actual)
        if console:
            console.close()
            console = None
    finally:
        if console:
            console.close(killed=True)
    elapsed = time.perf_counter() - start
    export = get(folder, "export-check.json")
    assert export["dimensions_mm"] == DESIGNS["d2"]
    assert export["volume_mm3"] == 30 * 20 * 5
    # STEP header has a timestamp; independently reimported geometry and the
    # emitted export-check record must match instead of comparing timestamps.
    outputs = {p.name: digest(p) for p in folder.iterdir() if p.is_file() and p.name != "final.step"}
    assert len(list(folder.glob("verification-*.json"))) == 3
    return elapsed, outputs, status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()
    if args.worker:
        worker(args.worker)
        return
    if args.runs < 1:
        parser.error("--runs must be positive")
    timings = {"cold": [], "persistent": []}
    with tempfile.TemporaryDirectory(prefix="iterative-cad-") as tmp:
        root = Path(tmp)
        reference = None
        for i in range(args.runs):
            order = ("cold", "persistent") if i % 2 == 0 else ("persistent", "cold")
            for mode in order:
                folder = root / f"{mode}-{i}"
                folder.mkdir()
                seconds, outputs, statuses = execute(folder, mode)
                if reference is None:
                    reference = (outputs, statuses)
                assert reference == (outputs, statuses), (mode, i, "artifact/status mismatch")
                timings[mode].append(seconds)
                print(f"{i+1} {mode}: {seconds:.3f}s", flush=True)
        folder = root / "restart"
        folder.mkdir()
        restart_case_total, outputs, statuses = execute(folder, "persistent", restart=True)
        assert (outputs, statuses) == reference
        # Negative cases: stale inputs reject; tampered software/geometry
        # artifacts are not silently reused even on an otherwise current rev.
        (folder / "s2.py").write_text("def estimate(volume_mm3):\n    return -1\n")
        assert cold(folder, ("estimate", "d2", "s2"))["status"] == "SOFTWARE_IDENTITY_MISMATCH"
        (folder / "d2.brep").write_bytes(b"invalid")
        assert cold(folder, ("geometry", "d2"))["status"] == "GEOMETRY_IDENTITY_MISMATCH"
    import cadquery as cq
    medians = {mode: statistics.median(samples) for mode, samples in timings.items()}
    print(json.dumps({
        "python": platform.python_version(), "cadquery": cq.__version__,
        "platform": platform.platform(), "operations": len(OPERATIONS),
        "wall_seconds": timings, "medians": medians,
        "reduction_pct": 100 * (1 - medians["persistent"] / medians["cold"]),
        "equal_artifacts_excluding_step_header": len(reference[0]),
        "restart_case_total_wall_seconds": restart_case_total,
        "checks": ["stale software", "stale geometry", "missing analysis",
                   "STEP roundtrip", "three independent checks", "killed console restart",
                   "software hash mismatch", "geometry hash mismatch"],
    }, indent=2))


if __name__ == "__main__":
    main()
