"""Print timings and validation metrics from bench.py JSON on stdin."""
import json
from statistics import median
import sys

data = json.load(sys.stdin)
runs = data.pop("runs")
print(data)
for case, rows in runs.items():
    for mode in ("full", case):
        group = [r for r in rows if r["mode"] == mode]
        times = [r["seconds"] for r in group]
        print(case, mode, len(group), "min/median/max", *(round(f(times), 5)
              for f in (min, median, max)))
        for key in ("field_s", "iterations", "wait_s", "queue_s", "verify_s"):
            print(key, [round(median(r["parts"][i][key] or 0 for r in group), 6)
                        for i in range(2)])
        print("maximum relative error and residual",
              *(max(p[k] for r in group for p in r["parts"])
                for k in ("verified_error", "verified_residual")))
