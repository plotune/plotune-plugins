# Job file, model file, results

## job.json

Paths are relative to the job file.

```json
{
  "a2l": "motor.a2l",
  "start": "today.dcm",
  "model": "model.py",
  "recordings": "recordings/*.csv",
  "check": ["recordings/run_12.csv", "recordings/run_31.csv"],
  "step_s": 0.5,
  "signals": {"speed": "motor_speed", "current": "i_s", "coolant": "coolant_temp"},
  "compare": {
    "winding": {"channel": "winding_temp", "unit": "K", "tolerance": 3, "max_error": 10}
  },
  "fit": [
    "MT_CTth",
    {"name": "MT_RWdg", "min": 0.005, "max": 0.05},
    {"name": "MT_GMag", "x": [0, 2000, 4000, 6000], "start": 5}
  ]
}
```

| Key | Meaning |
|---|---|
| `start` | DCM 2.0 file with today's values and axis points. Everything the model reads must be here or have a `start` in `fit` |
| `recordings` | One pattern or a list. A CSV file needs one column per channel; Plotune's own signal CSV and `pltx export` write one row per sample, so use the PLTX file instead. Every file needs a name of its own, also across folders |
| `check` | The held-out recordings. If it is missing, the script stops and proposes a random fifth to copy into the job. Pick whole recordings that look like real use, before you look at any result |
| `step_s` | The step time of the ECU function. Faster signals are averaged over a step, slower inputs interpolated. A slower measured output counts only where it has a sample. A larger step makes trials faster; use the real one for the final fit |
| `signals` | Model name to channel name. A name that is in several channel groups of an MF4 file is written with the group: `"2:rpm"`. For gears, states and switches use `{"channel": "gear", "hold": true}`, which keeps the last value until the next one, however long that takes, so signals logged only when they change work too. After a hole in the whole recording (every channel without `hold` misses two samples or more, for longer than `step_s`) such a signal counts as missing until its next sample after the hole, because it may have changed in between; `max_gap_s` sets how long a hole has to be. A state that an MF4 file shows as text comes as its number; in a channel without `hold` that is otherwise numeric, a text such as "SNA" is a missing value. A slow input is interpolated across a hole of up to 5 of its own sample intervals |
| `compare` | What the model computes, and the channel that measured it. `tolerance` is the error you accept; it also balances outputs with different units. Every output counts the same, however often it was logged. An output that is inside it less than half the time rejects the result. `max_error` is optional: one larger error on a held-out recording rejects the result |
| `fit` | Names, or objects with tighter `min` and `max`, or with `start` (and `x`, `y`) when there is no DCM (the report then says that beating the start values proves little). A MAP's `start` is a list per x point; one number fills any table or block. With a DCM, `x` and `y` are needed only for a table that has no axis points in it. Give the axis points the ECU really has: the Calibration panel's import writes the values, not the axes |
| `time` | The time channel of a CSV, in seconds. Default: the first column |
| `max_gap_s` | A longer hole splits the recording; the model starts again after it. Default: 3 steps or 5 sample intervals. The report says when more than 2% of a recording could not be used, and why; `check` stops when it is more than half. When every input is held, a hole in the measured output splits the recording too, so set this for an output that is logged rarely, and for recordings with half of their time or more in holes |
| `out` | Result folder of its own. The script stops when an input file, somebody else's files or the results of another job lie in it. Default: `calibration` |

Supported: VALUE, VAL_BLK, CURVE and MAP with integer or float data and an IDENTICAL, LINEAR or first-order RAT_FUNC conversion. A COMPU_METHOD that is missing from the A2L is refused. Of several MODULEs the first is read. Values are rounded to what the ECU can store before they are scored.

## model.py

Put constants in this file or in a Python file it imports. `check` notices when those change after the fit, but not when a data file that the model reads does.

The script runs many candidates and all recordings at once, so every value is a numpy array. **Use only elementwise operations**: `numpy.where` instead of `if`, `numpy.clip` instead of `min` and `max`, no loops over samples. **Leave out the rounding of the ECU's integer arithmetic**: the search needs an output that changes smoothly with every value. Never change `u`, `x` or a value from `cal` in place (`speed /= 2`); that stops with an error.

| Call | Gives |
|---|---|
| `cal["NAME"]` | a VALUE |
| `cal.curve("NAME", x)` | a CURVE at x, linear, held at the ends |
| `cal.map("NAME", x, y)` | a MAP at x and y, bilinear, held at the edges |
| `cal.block("NAME", 3)` | value 3 of a VAL_BLK, counted from 0 |

**Without a memory** (a torque map, a sensor curve) the model has one function, `predict`. Every sample is scored:

```python
def predict(u, cal):
    return {"torque": cal.map("TQ_Map", u["speed"], u["current"]) - cal.curve("TQ_Friction", u["speed"])}
```

**With a memory** (temperatures, state of charge, filters) it has two, `start` and `step`. `start` gets the first sample of the inputs and of the measured outputs. `step` returns the next state, and the outputs for the current sample, so from the state before this step. The first sample of each output is where the model starts, so it is in no score: an output needs at least one more in every recording that is to say something about it.

```python
def start(u, measured, cal):
    return {"winding": measured["winding"], "housing": u["coolant"]}

def step(u, x, cal, dt):
    loss = cal["MT_RWdg"] * u["current"] ** 2 * (1 + 0.0039 * (x["winding"] - 20))
    flow = cal["MT_GWdg"] * (x["winding"] - x["housing"])
    out = cal["MT_GCol"] * (x["housing"] - u["coolant"])
    return ({"winding": x["winding"] + dt * (loss - flow) / cal["MT_CWdg"],
             "housing": x["housing"] + dt * (flow - out) / cal["MT_CHsg"]},
            {"winding": x["winding"]})
```

The model never sees the measured outputs after `start`, so it cannot copy them.

**Fix one value of every group that only acts as a ratio or a sum.** In the torque example, any curve over speed can move from `TQ_Friction` into `TQ_Map`, so fit only one of the two. In the thermal example, doubling all losses, conductances and heat capacities changes nothing. Leave `MT_CWdg` out of `fit` and the others become clear.

## Results, in the `out` folder

| File | Content |
|---|---|
| `fit.json` | Values, cross-validated errors and what the engineer must check (`flag`: empty, `check`, or `start value` for a value that was not fitted), after `fit` |
| `report.md` | The report, after `check`. A new `fit` removes it and the DCM file |
| `calibration.dcm` or `calibration-rejected.dcm` | The fitted values with their axes, after `check` |
| `check/*.csv` | Inputs, measured, fitted and start-value curves of each held-out recording |
| `result.json`, `looks.json` | All numbers; which versions were scored on each held-out recording. A recording exported again, or another `out` folder, starts a new count |

`check` ends with 0 when accepted, 1 when rejected, 2 on an error. The DCM file is tested with Plotune's Calibration panel, not with INCA or CANape.

## When the fit is poor

| You see | Try |
|---|---|
| Cross-validated error far above the fit error | Fewer values, or coarser tables |
| Error grows during a recording | A missing slow effect: another heat node, a drift, a wrong start state (that also bends the fitted values, without the mark) |
| Error only in one input range | A curve over that input instead of one value |
| Many values marked `!` | Fix the known ones; remove effects the data cannot show |
| A curve is looked up at an input with a fitted gain or offset | Fix the curve or the gain and offset. Fitted together the search can stop one axis point beside the right place, not always with the mark |
| Several values that shape one curve (a tyre formula, `B`, `C` and `E`) | Another combination can fit just as well, not always with the mark: the output is right, the values are no physical constants. Compare fits from other start values, or fix the known ones. The same holds for break points, such as a dead band, that start far from the right place |
| The error stays large in a model with a knee, a break point or an optimum, with values at a limit or marked `!` | The fit can stop at a wrong place. Try other start values for the break point or the optimum |
| "no finite result with the start values" | The model divides by zero there (a speed of 0, for example: guard it with `np.maximum`), or the start values make it unstable: check units and `step_s` |
| Slow | A larger `step_s` for trials, `--quick`, fewer recordings while you look for mistakes. Take limits that the recordings never reach out of `fit`: the search tries many start values for them, with `--quick` too. It does the same for the cells of a large map that lie behind a limit, where only less data helps. A 12x8 map with limit curves and 10 recordings of 2500 steps took between 1.5 and 6 minutes on one core with `--quick`; without a memory, a whole fit with cross-validation took about 1 to 4 minutes on four cores. For each such limit or table the fit prints how many start values it has tried and about how long the rest takes. Other limits and, without `--quick`, the cross-validation fits come on top, and those print nothing: run a long fit in the background and leave it to finish |
