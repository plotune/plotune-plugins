import json
import statistics
import sys

data = json.load(sys.stdin)
print(data["python"], data["simulated"], data["peak_mib"])
for name, values in data["trials"].items():
    print(name, len(values))
    medians = []
    for arm in ("baseline", "candidate"):
        times = [pair[arm] for pair in values]
        medians.append(statistics.median(times))
        print(arm, min(times), medians[-1], max(times))
    print("median change (%)", round(100*(medians[1]/medians[0]-1), 2))
    if "record_s" in values[0]:
        print("median recording share (%)", round(100*statistics.median(
            pair["record_s"]/pair["candidate"] for pair in values), 3))
