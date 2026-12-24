---
name: automotive-signal-trace-report
description: Use when turning a finished signal backtrace (trace JSON and EHB evidence) into an engineering report for calibration engineers or software integrators. To make the trace itself use automotive-signal-backtrace.
---

# Automotive Signal Trace Report

The reader needs to know what feeds the signal, what gates it, which modules are involved and what to do next. Interpret the data; tables and counts alone are not a report. All names and numbers below are invented.

## Generate the raw material

Run from this plugin's folder:

```bash
python3 scripts/automotive/signal_trace_report.py \
  --input out/trace.json --output out/trace_report.md \
  --export-dir out/tables --title "MY_SIGNAL, depth 2"
```

Repeat `--input` to combine traces. The script writes Markdown tables and CSV exports.

## Sections

1. **Summary.** One paragraph: what the signal is, how many routes were found, why the others were not followed, and the most important open question.
2. **Trace parameters.** Signal, depth, filter, file names, and the counts of followed and skipped routes, calibrations and EHB entries.
3. **Signal identity.** Physical quantity, owning function, and whether it is an output, an intermediate result or a sub-target.
4. **Direct inputs.** One short paragraph per module group with its count and what it contributes, for example: "**Thermal state (`Thm_`)**, 4 inputs. Coolant and oil temperature raise the target during warm-up."
5. **Calibration gates.** Per namespace: how many constants, maps and arrays, which bytes were resolved, and what needs domain review and why. Example: "`DATA_DemoFn.modeSel_C` has the raw byte `0x02`. It looks like a mode selector; confirm it in the function documentation."
6. **Architecture.** The ratio of second-level to direct inputs, the main contributing modules, cross-module dependencies seen in EHB, and what the depth limit left out.
7. **Group filter**, if one was used. The conclusion first, then the counts.
8. **Next steps.** Each names a signal, calibration or module, has a priority, and says why.
9. **Diagram.** A small Mermaid flowchart with the direct inputs grouped by module and the calibration gates.
10. **Exports.** The CSV files with their row counts.

## Do not

- Paste the full route table, raw JSON or lists of EHB entry paths.
- Call a calibration disabled unless the meaning of its condition is confirmed.
- Give a number of skipped routes without the main reason.
