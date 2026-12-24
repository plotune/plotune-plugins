---
name: automotive-signal-backtrace
description: Use when tracing an automotive software signal backward through A2L, Intel HEX and EHB files to find its inputs, its calibration gates and the modules involved. For writing up a finished trace use automotive-signal-trace-report.
---

# Automotive Signal Backtrace

Trace a signal backward to learn where it comes from, what gates it and what that means for the ECU. The scripts collect evidence; the analysis is yours. All names and numbers below are invented.

## Inputs

- `signal`: exact A2L MEASUREMENT name or DISPLAY_IDENTIFIER.
- `max_depth`: a required integer. Ask if it was not given.
- Paths to the A2L, HEX and EHB files.
- Optional group filter: `FID`, `MIL`, a prefix or a signal list.

## 1. Collect evidence

Run from this plugin's folder (see `../../references/automotive-domain/script-catalog.md`):

```bash
python3 scripts/automotive/inspect_a2l.py --a2l file.a2l --symbol MY_SIGNAL
python3 scripts/automotive/inspect_ehb.py --ehb file.ehb --symbol MY_SIGNAL
python3 scripts/automotive/signal_backtrace.py --signal MY_SIGNAL \
  --a2l file.a2l --hex file.hex --ehb file.ehb --max-depth 2 --output out/trace.json
```

## 2. Characterise the start signal

The A2L MEASUREMENT block gives address, display name and description. The FUNCTION blocks that list the signal give its role: IN_MEASUREMENT is an input of that function, OUT_MEASUREMENT and LOC_MEASUREMENT are computed or used there, and DEF_CHARACTERISTIC holds the calibrations that govern it. Say which function owns the signal.

## 3. Learn the project's naming

Names usually encode a module prefix, a quantity and a suffix for the kind of calibration (constant, map, curve, array). These rules differ per project. Derive them from the A2L descriptions and record layouts, or ask for the naming guide, and mark what you only inferred. Then group signals by module prefix.

## 4. Read the graph

- **Direct inputs:** group them by module, say what each group contributes and whether that makes physical sense. Do not just list them.
- **Calibration gates:** group them by namespace. Report raw HEX bytes as an observation, and name what is missing for an interpretation: symbol, address, bytes, byte order or the meaning of the condition.
- **Depth-limited stops:** many of them mean the signal sits in a densely connected function. Name the most connected intermediate signals and suggest a separate trace from one of those rather than more depth.
- **EHB evidence:** see `automotive-ehb-reader`.
- **Group filter with no hits:** this is a finding. State that no direct dependency of that group exists at this depth, and give the number of filtered candidates.

## 5. Report

Write the result with `automotive-signal-trace-report`.

## Do not

- Call an `unresolved` calibration an error, or a route disabled, unless the meaning of its condition is confirmed.
- Claim a physical value from raw bytes without the conversion method.
- Stop at depth 1 when depth 2 was requested.
