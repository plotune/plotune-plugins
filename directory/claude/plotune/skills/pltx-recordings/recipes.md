# PLTX recipes

Python, for `pltxfile` 0.5.0. Each one refuses to replace an existing output file.

## Record signals

Replace `poll()` with your source. It commits every second, so a crash loses at most about one second.

```python
import time
import pltxfile

def poll():                                   # replace with your source
    t = time.time()
    return [("supply.voltage", t, 12.1), ("motor.current", t, 1.5)]

channels = [{"name": "supply.voltage", "unit": "V"}, {"name": "motor.current", "unit": "A"},
            {"name": "Notes", "text": True}]
meta = {"rig": "bench 2", "software": "1.4.0", "test": "cold start"}

with pltxfile.Writer("run.pltx", channels, meta=meta) as w:
    w.write_note("Notes", time.time(), "supply switched on")
    batch, last = {}, time.monotonic()
    end = last + 60                               # recording time in seconds
    while time.monotonic() < end:
        for name, t, value in poll():
            ts, vs = batch.setdefault(name, ([], []))
            ts.append(t); vs.append(value)
        time.sleep(0.01)
        if time.monotonic() - last >= 1:              # once a second
            for name, (ts, vs) in batch.items():
                w.write(name, ts, vs)
            w.commit()
            batch, last = {}, time.monotonic()
    for name, (ts, vs) in batch.items():
        w.write(name, ts, vs)
```

A time before the last commit is refused. If values can arrive late or carry another clock's time, stamp them on arrival, or sort them before writing.

## CAN log to PLTX (ASC, BLF, candump .log)

Needs `pip install python-can`. PLTX stores raw frames, so no DBC is needed here; decode later with the DBC.

```python
import sys
import can
import numpy as np
import pltxfile

src, dst = sys.argv[1:3]
opts = {"relative_timestamp": False} if src.lower().endswith(".asc") else {}   # keep the clock of an ASC file
frames, times, skipped = {}, {}, 0
for m in can.LogReader(src, **opts):
    if m.is_remote_frame or m.is_error_frame:
        skipped += 1                               # PLTX holds data frames only
        continue
    name = str(m.channel or 0)
    name = name if name.startswith("can") else f"can{name}"
    r = np.zeros((), dtype=pltxfile.CAN_DTYPE)
    r["id"], r["len"] = m.arbitration_id, len(m.data)
    r["data"][: len(m.data)] = list(m.data)
    r["flags"] = ((0 if m.is_rx else 1) | (2 if m.is_fd else 0)
                  | (4 if m.is_extended_id and m.arbitration_id <= 0x7FF else 0)
                  | (8 if m.bitrate_switch else 0) | (16 if m.error_state_indicator else 0))
    frames.setdefault(name, []).append(r)
    times.setdefault(name, []).append(m.timestamp)

with pltxfile.Writer(dst, [{"name": n, "kind": "can"} for n in frames], meta={"source": src}) as w:
    for n in frames:
        w.write_can(n, times[n], np.array(frames[n]))
print(f"{skipped} remote and error frames left out")
```

Tell the user when frames were left out. Without `relative_timestamp=False`, times of an ASC file start at 0 and the clock time is lost. The start time in an ASC file has no time zone: python-can reads it as the local time of the computer that runs the script.

## MF4 to PLTX

Needs `pip install asammdf`. Loads the numeric channels into memory; for a large file, select the channels you need.

```python
import sys
from asammdf import MDF
import pltxfile

src, dst = sys.argv[1:3]
with MDF(src) as m:
    start = m.header.start_time.timestamp()
    signals = {}
    for s in m.iter_channels(skip_master=True):
        if s.samples.ndim == 1 and s.samples.dtype.kind in "iufb" and len(s):
            name = s.name
            while name in signals:                 # names must be unique in PLTX
                name += "'"
            signals[name] = s

with pltxfile.Writer(dst, [{"name": n, "unit": s.unit} for n, s in signals.items()], meta={"source": src}) as w:
    for name, s in signals.items():
        w.write(name, start + s.timestamps, s.samples)
```

Text channels are left out.

## CSV to PLTX

```sh
pltx import data.csv -o data.pltx
```

The first column is the time, in seconds or ISO 8601. Headers such as `speed [km/h]` give the unit.
