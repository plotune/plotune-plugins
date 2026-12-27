#!/usr/bin/env python3
"""Fit the calibration values of an ECU function to bench recordings and write them as a DCM file.

    calfit.py fit   job.json [--quick]   fit on the fit recordings, cross-validate, write <out>/fit.json
    calfit.py check job.json             score the held-out recordings, write the report and the DCM file

The job file, the model file and the results are described in SKILL.md and reference.md beside this script's folder.
Needs Python 3.9+ and numpy. PLTX recordings also need pltxfile, MF4 recordings asammdf.
"""
import argparse
import ast
import csv
import glob
import hashlib
import importlib.util
import json
import os
import random
import re
import sys
import traceback
from concurrent.futures import ProcessPoolExecutor
from itertools import takewhile
from pathlib import Path

for _threads in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ.setdefault(_threads, "1")  # before numpy: there is a process per core already

import numpy as np  # noqa: E402

MIN_CELL_SAMPLES = 20    # a table cell that saw less than this keeps its start value
MIN_CELL_RECORDINGS = 2  # ... and so does one that only one recording reached
UNSETTLED = 0.25         # a value that moves more than this share of itself between fits is flagged
MAX_ITERATIONS = 400
FOLDS = 3


class JobError(Exception):
    """Something in the job, the A2L, the DCM or a recording that the user has to fix."""


# ───────────── A2L (ASAM MCD-2 MC): only what a fit needs ─────────────

class Quoted(str):
    """A quoted token, so a keyword inside a description is never taken for a keyword."""


INT_RANGE = {"UBYTE": (0, 2**8 - 1), "SBYTE": (-2**7, 2**7 - 1), "UWORD": (0, 2**16 - 1), "SWORD": (-2**15, 2**15 - 1),
             "ULONG": (0, 2**32 - 1), "SLONG": (-2**31, 2**31 - 1)}
FLOATS = {"FLOAT16_IEEE": np.float16, "FLOAT32_IEEE": np.float32, "FLOAT64_IEEE": np.float64}
A2L_TOKEN = re.compile(r'/\*.*?\*/|//[^\n]*|"((?:[^"\\]|\\.|"")*)"|((?:(?!/\*|//)[^\s"])+)|(["/].*)', re.S)


def read_text(path):
    data = Path(path).read_bytes()
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):  # Excel's "Unicode Text"
        text = data.decode("utf-16", "replace")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("latin-1")
    return text.replace("\r\n", "\n").replace("\r", "\n")  # and split only there: splitlines() also splits at characters inside a text


def a2l_blocks(text):
    """The file as nested (keyword, tokens, child blocks)."""
    stack, begin, end = [("", [], [])], False, False
    for m in A2L_TOKEN.finditer(text):
        if m.group(3) is not None:
            raise JobError(f"the A2L has a text or a comment that does not end: {m.group(3)[:40]!r}")
        if m.group(2) is None and m.group(1) is None:
            continue
        token = Quoted(re.sub(r'\\(["\\])|""', lambda e: e.group(1) or '"', m.group(1))) if m.group(2) is None else m.group(2)
        if begin:
            stack.append((token, [], []))
            begin = False
        elif end:
            end = False
            if len(stack) > 1:
                block = stack.pop()
                stack[-1][2].append(block)
        elif token == "/begin" and not isinstance(token, Quoted):
            begin = True
        elif token == "/end" and not isinstance(token, Quoted):
            end = True
        else:
            stack[-1][1].append(token)
    if len(stack) > 1:
        raise JobError(f"the A2L has no /end {stack[-1][0]}")
    return stack[0]


def inside(block, keyword):
    """Every block of that keyword at any depth, in file order."""
    for child in block[2]:
        if child[0] == keyword:
            yield child
        yield from inside(child, keyword)


def number(token):
    try:
        return float(token)
    except ValueError:
        return float(int(token, 0))  # 0xFF


def after(tokens, keyword, count=1):
    """The tokens after an unquoted keyword, or None."""
    for i, t in enumerate(tokens):
        if t == keyword and not isinstance(t, Quoted):
            return tokens[i + 1:i + 1 + count]
    return None


class Conversion:
    """COMPU_METHOD: IDENTICAL, LINEAR and the first-order RAT_FUNC. Others cannot be fitted."""

    def __init__(self, tokens):
        self.kind = tokens[2] if len(tokens) > 2 else "without a type"
        self.unit = str(tokens[4]) if len(tokens) > 4 else ""
        try:
            self.c = self._coefficients(tokens)
        except (TypeError, ValueError):  # coefficients missing or unreadable: it matters only if a fit needs them
            self.c, self.kind = None, f"{self.kind} without readable coefficients"

    def _coefficients(self, tokens):
        if self.kind == "LINEAR":
            a, b = map(number, after(tokens, "COEFFS_LINEAR", 2))
            return (1.0, -b, 0.0, a) if a else None          # raw = (phys - b) / a
        elif self.kind == "RAT_FUNC":
            a, b, c, d, e, f = map(number, after(tokens, "COEFFS", 6))
            if a == 0 and d == 0 and b * f != c * e:
                return b, c, e, f                            # raw = (b*phys + c) / (e*phys + f)
        elif self.kind == "IDENTICAL":
            return 1.0, 0.0, 0.0, 1.0
        return None

    def raw(self, phys):
        b, c, e, f = self.c
        with np.errstate(divide="ignore"):
            return (b * phys + c) / (e * phys + f)

    def phys(self, raw):
        b, c, e, f = self.c
        return (c - f * raw) / (e * raw - b)


class Characteristic:
    def __init__(self, tokens, children, conversions, layouts):
        self.name, self.kind = str(tokens[0]), tokens[2]
        self.conversion = conversions.get(tokens[6]) or Conversion(["", "", f"{tokens[6]} (not in the A2L)"])
        try:
            self.lower, self.upper = number(tokens[7]), number(tokens[8])
        except ValueError:
            self.lower = self.upper = np.nan
        self.widest = (self.lower, self.upper)  # what the Calibration panel accepts
        try:
            self.widest = tuple(number(t) for t in after(tokens[9:], "EXTENDED_LIMITS", 2) or self.widest)
        except ValueError:
            pass
        try:
            self.axis_points = [int(number(t[3])) for k, t, _ in children if k == "AXIS_DESCR" and len(t) > 3]  # at most
        except (ValueError, OverflowError):
            self.axis_points = []
        self.data_type = layouts.get(tokens[4], tokens[4])  # some files put the data type where the layout belongs
        self.count, self.matrix = None, False  # of a VAL_BLK
        for keyword, most in (("MATRIX_DIM", 3), ("NUMBER", 1)):
            sizes = [int(t) for t in takewhile(str.isdigit, after(tokens[9:], keyword, most) or [])]
            self.count = int(np.prod(sizes)) or self.count if sizes else self.count
            self.matrix = self.matrix or sum(n > 1 for n in sizes) > 1
        self.read_only = after(tokens, "READ_ONLY", 0) is not None
        unit = after(tokens, "PHYS_UNIT")
        self.unit = str(unit[0]) if unit else self.conversion.unit

    def why_not(self):
        """Why this characteristic cannot be fitted, or None."""
        if self.kind not in ("VALUE", "VAL_BLK", "CURVE", "MAP"):
            return f"{self.kind} is not supported"
        if self.kind == "VAL_BLK" and self.matrix:
            return "a block of rows and columns cannot be fitted"
        if self.read_only:
            return "READ_ONLY in the A2L"
        if self.conversion.c is None:
            return f"conversion {self.conversion.kind} is not supported"
        if self.data_type not in INT_RANGE and self.data_type not in FLOATS:
            return f"data type or record layout {self.data_type} is not supported"
        _, _, e, f = self.conversion.c
        if e and self.lower < -f / e < self.upper:
            return f"its conversion divides by zero at {-f / e:g}, inside the A2L limits"
        if not self.lower < self.upper:
            return f"the A2L limits are {self.lower:g} to {self.upper:g}; give the real ones"
        return None

    def stored(self, values, lower, upper):
        """The physical values the ECU will hold: rounded to the raw step, still inside the limits."""
        values = np.clip(np.asarray(values, float), lower, upper)
        raw = self.conversion.raw(values)
        if self.data_type in FLOATS:
            dtype = FLOATS[self.data_type]
            raw = np.clip(raw, -float(np.finfo(dtype).max), float(np.finfo(dtype).max))
            out = self.conversion.phys(raw.astype(dtype).astype(float))
            # The shortest decimal that reads back as the same float, so 0.1 is written as 0.1.
            if self.conversion.kind == "IDENTICAL":
                out = np.vectorize(lambda v: float(str(dtype(v))), otypes=[float])(out)
            return np.clip(out, lower, upper) + 0.0  # never -0
        low, high = INT_RANGE[self.data_type]
        ends = self.conversion.raw(np.array([lower, upper], float))
        low = max(low, np.ceil(ends.min() - 1e-6))
        high = min(high, np.floor(ends.max() + 1e-6))
        if low > high:
            raise JobError(f"{self.name}: no raw value lies between {lower:g} and {upper:g}")
        out = self.conversion.phys(np.clip(np.rint(raw), low, high)) + 0.0
        return np.clip(np.vectorize(lambda v: float(f"{v:.12g}"), otypes=[float])(out), lower, upper)


def read_a2l(path):
    root = a2l_blocks(read_text(path))
    module = next(inside(root, "MODULE"), root)  # the first one, as in the Calibration panel
    conversions = {t[0]: Conversion(t) for _, t, _ in inside(module, "COMPU_METHOD") if t}
    conversions["NO_COMPU_METHOD"] = Conversion(["", "", "IDENTICAL"])
    layouts = {t[0]: (after(t, "FNC_VALUES", 2) or [None])[-1] for _, t, _ in inside(module, "RECORD_LAYOUT") if t}
    epk = next((str(e[0]) for _, t, _ in inside(module, "MOD_PAR") for e in [after(t, "EPK")] if e), None)
    out = {}
    for _, tokens, children in inside(module, "CHARACTERISTIC"):
        if len(tokens) >= 9:
            c = Characteristic(tokens, children, conversions, layouts)
            out[c.name] = c
    if not out:
        raise JobError(f"{path}: no CHARACTERISTIC found")
    return out, epk


# ───────────── DCM 2.0 text (the format the Calibration panel imports and exports) ─────────────

DCM_KINDS = {"FESTWERT": "VALUE", "FESTWERTEBLOCK": "VAL_BLK", "KENNLINIE": "CURVE", "FESTKENNLINIE": "CURVE",
             "GRUPPENKENNLINIE": "CURVE", "KENNFELD": "MAP", "FESTKENNFELD": "MAP", "GRUPPENKENNFELD": "MAP"}


def read_dcm(path):
    """{name: {"kind", "values", "x", "y"}}; a MAP's values are [x][y]. Verbal values are left out."""
    lines = [line.strip() for line in read_text(path).split("\n")]
    first = next((line for line in lines if line and not line.startswith("*")), "")
    if not re.match(r"KONSERVIERUNG_FORMAT\s+2(\.0)?\s*$", first, re.I):
        raise JobError(f"{path}: not a DCM 2.0 text file")
    out, current = {}, None
    for line in lines:
        words = line.split()
        if not words or line.startswith("*"):
            continue
        tag = words[0].upper()
        if tag in DCM_KINDS and len(words) > 1:
            if current:
                raise JobError(f"{path}: {current['name']} has no END")
            current = {"name": words[1], "kind": DCM_KINDS[tag], "sizes": [int(w) for w in " ".join(words[2:]).replace("@", " ").split() if w.isdigit()],
                       "x": [], "y": [], "values": []}
        elif current is None:
            continue
        elif tag == "END":
            if current["values"]:  # a verbal value has none
                out[current["name"]] = dcm_table(path, **current)
            current = None
        elif tag in ("ST/X", "ST/Y", "WERT"):
            try:
                current[{"ST/X": "x", "ST/Y": "y", "WERT": "values"}[tag]] += [float(w) for w in words[1:]]
            except ValueError as exc:
                raise JobError(f"{path}: {current['name']}: {exc}") from exc
            if tag == "ST/Y" and current["sizes"] and len(current["values"]) != current["sizes"][0] * (len(current["y"]) - 1):
                raise JobError(f"{path}: {current['name']}: the row before ST/Y {words[-1]} does not have {current['sizes'][0]} values")
    if current:
        raise JobError(f"{path}: {current['name']} has no END")
    return out


def dcm_table(path, name, kind, sizes, x, y, values):
    if len(sizes) not in {"VALUE": (0,), "MAP": (2,), "VAL_BLK": (1, 2)}.get(kind, (1,)):
        raise JobError(f"{path}: {name}: its header does not give its size")
    values, want = np.array(values, float), int(np.prod(sizes))
    if values.size != want:
        raise JobError(f"{path}: {name} has {values.size} values, its header says {want}")
    for axis, points, size in zip(("ST/X", "ST/Y"), (x, y), sizes):
        if points and len(points) != size:
            raise JobError(f"{path}: {name} has {len(points)} {axis} points, its header says {size}")
    if kind == "MAP":
        if len(y) != sizes[1]:
            raise JobError(f"{path}: {name} has {len(y)} ST/Y rows, its header says {sizes[1]}")
        values = values.reshape(sizes[1], sizes[0]).T
    return {"kind": kind, "values": values, "x": x, "y": y, "matrix": kind == "VAL_BLK" and len(sizes) == 2}


def write_dcm(path, items, epk, comments):
    """items: [(Characteristic, table)]; a table has "values", "x", "y" and optionally units of the axes."""
    def quoted(s):
        return '"' + re.sub(r"[\r\n]+", " ", str(s)).replace("\\", "\\\\").replace('"', '\\"') + '"'

    def numbers(tag, values):
        values = [f"{v:.17g}" if float(f"{v:.12g}") != v else f"{v:.12g}" for v in values]
        return [f"  {tag} " + " ".join(values[i:i + 6]) for i in range(0, len(values), 6)]

    lines = ["KONSERVIERUNG_FORMAT 2.0"] + [f"* {c}" for c in comments]
    if epk:
        lines.append(f"EPK {quoted(epk)}")
    for c, table in items:
        v = np.asarray(table["values"], float)
        head = {"VALUE": f"FESTWERT {c.name}", "VAL_BLK": f"FESTWERTEBLOCK {c.name} {v.size}",
                "CURVE": f"KENNLINIE {c.name} {v.size}", "MAP": f"KENNFELD {c.name} {len(table['x'])} {len(table['y'])}"}[c.kind]
        lines.append(head)
        if c.unit:
            lines.append(f"  EINHEIT_W {quoted(c.unit)}")
        if c.kind in ("CURVE", "MAP"):
            lines += numbers("ST/X", table["x"])
        if c.kind == "MAP":
            for j, y in enumerate(table["y"]):
                lines += numbers("ST/Y", [y]) + numbers("WERT", v[:, j])
        else:
            lines += numbers("WERT", v.ravel())
        lines.append("END")
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


# ───────────── recordings ─────────────

NO_VALUE = {"#n/a", "#nv", *(f"{sign}1.#{what}" for sign in ("", "-") for what in ("qnan", "qnan0", "snan", "snan0", "ind", "ind00", "inf", "inf00")), "nan(ind)", "-nan(ind)", "nan(snan)", "-nan(snan)", "", "-", "na", "n/a", "null", "none"}


def read_csv(path, channels, job):
    head, _, text = read_text(path).partition("\n")
    if not head.strip():
        raise JobError(f"{path}: the first line has no column names")
    delimiter = max(",;\t", key=head.count)
    names = [n.strip() for n in next(csv.reader([head], delimiter=delimiter))]
    time = job.get("time") or names[0]
    if not time:
        raise JobError(f"{path}: the first column has no name, so it may be a row number; name the time channel as \"time\" in the job. The columns are {', '.join(names[1:])}")
    missing = [c for c in [time, *channels] if c not in names]
    if missing:
        raise JobError(f"{path}: no channel {', '.join(missing)}; it has {', '.join(names)}"
                       + ("; a CSV file needs one column per channel, so record or export this as PLTX" if {"channel", "value"} <= set(names) else ""))
    double = [c for c in [time, *channels] if names.count(c) > 1]
    if double:
        raise JobError(f"{path}: more than one column is called {', '.join(double)}")
    decimal_comma = delimiter != "," and re.search(r"\d,\d", text)
    plain = '"' not in text and not (decimal_comma and "." in text)
    used = lambda row: row.strip() and not row.startswith("#")
    rows = [row for row in text.split("\n") if used(row)]
    line = lambda k: [n for n, row in enumerate(text.split("\n"), 2) if used(row)][k - 2]  # of the file, for messages
    first = next(csv.reader(rows[:1], delimiter=delimiter), [])
    first = first[names.index(time)].strip() if len(first) > names.index(time) else ""
    skipped = 0 if re.match(r"[-+]?[\d.]", first) else 1  # a row with units
    unit = r"((?:m|u|µ|μ|n|milli|micro|mikro|nano)s(?:ec|ek)?(?:ond|und)?(?:e|en|s)?|min|minutes?|minuten?|h|hours?|stunden?)[)\]]?$"
    unit = skipped and re.search(r"(?:^|[\s_/(\[])" + unit, first, re.I) or re.search(r"[\s_/(\[]" + unit, time, re.I)
    if unit:
        raise JobError(f"{path}: {time} is in {unit.group(1)}, it has to be in seconds")

    def fits(k, cells):
        if any(cell.strip() for cell in cells[len(names):]):
            raise JobError(f"{path}, row {line(k)}: more cells than the header has names; are there decimal commas in a comma-separated file?")

    if not rows[skipped:]:
        raise JobError(f"{path}: it has a header but no samples; take it out of the recordings")
    columns = [names.index(c) for c in [time, *channels]]
    unsure = False
    if decimal_comma:  # 1,200 may be a thousand too. One number that can only have a decimal comma settles it for the file
        numbers = (row[c].strip() for row in csv.reader(rows[skipped:], delimiter=delimiter) for c in columns if c < len(row) and "," in row[c])
        first = next(numbers, "")
        thousands = lambda c: re.fullmatch(r"[-+]?[1-9]\d{0,2}(,\d{3})+", c)
        unsure = bool(thousands(first)) and all(map(thousands, numbers))
        if plain:
            rows = [row.replace(",", ".") for row in rows]
    data = None
    if plain:
        for k, row in enumerate(rows[skipped:], 2 + skipped):
            if row.count(delimiter) >= len(names):
                fits(k, row.split(delimiter))
        try:
            data = np.loadtxt(rows[skipped:], delimiter=delimiter, usecols=columns, ndmin=2, comments=None)
        except ValueError:  # empty cells or text
            pass
    if data is None:
        data, commas, points, grouped = [], None, None, True
        reader = csv.reader(rows[skipped:], delimiter=delimiter)
        for k, row in enumerate(reader, 2 + skipped):
            if reader.line_num != k - 1 - skipped:
                raise JobError(f"{path}, row {line(k)}: a quote is not closed, or a cell has a line break in it")
            fits(k, row)
            cells = [row[c].strip() if c < len(row) else "" for c in columns]
            if decimal_comma:
                commas = next((c for c in cells if "," in c), commas)
                points = next((c for c in cells if "." in c and ":" not in c), points)
                if commas and points:
                    raise JobError(f"{path}, row {line(k)}: {commas} has a comma and {points} a point; write all numbers with a decimal point and without thousands separators")
                grouped = grouped and all(re.fullmatch(r"[-+]?[1-9]\d{0,2}(\.\d{3})+", c) for c in cells if "." in c)
                cells = [c.replace(",", ".") for c in cells]
            try:
                data.append([np.nan if c.lower() in NO_VALUE else float(c) for c in cells])
            except ValueError as exc:
                clock = re.search(r"\d:\d", cells[0])
                raise JobError(f"{path}, row {line(k)}: " + (f"the time {cells[0]} is a clock time or a date; it has to be a number of seconds" if clock else str(exc))) from exc
        if points and grouped:
            unsure = points
        data = np.array(data, float).reshape(-1, len(columns))
    if not len(data) or np.isnan(data[:, 0]).all():
        raise JobError(f"{path}: {time} is not a number of seconds")
    if delimiter != "," and not decimal_comma:  # 950 and 1.600 in one column: 1.600 may be a thousand
        pointed, whole = {}, set()
        for row in csv.reader(rows[skipped:], delimiter=delimiter):
            for c in columns:
                cell = row[c].strip() if c < len(row) else ""
                if "." not in cell:
                    whole.add(c if cell else None)
                elif re.fullmatch(r"[-+]?[1-9]\d{0,2}(\.\d{3})+", cell):
                    pointed[c] = cell
                else:
                    break
            else:
                continue
            break
        else:
            unsure = next((cell for c, cell in pointed.items() if c in whole), False)
    out = {c: (data[:, 0], data[:, i + 1]) for i, c in enumerate(channels)}
    if isinstance(unsure, str):
        out[None] = f"the point in numbers such as {unsure} was read as a decimal point; if it separates thousands, write the file without it"
    elif unsure:
        out[None] = "every comma was read as a decimal comma (1,200 is 1.2); if it separates thousands, write the file without it"
    return out


def read_pltx(path, channels, _job):
    try:
        import pltxfile
    except ImportError as exc:
        raise JobError("PLTX recordings need: pip install pltxfile") from exc
    with pltxfile.open(str(path)) as f:
        for c in f.channels:
            if c["name"] in channels and (c.get("text") or c.get("kind") == "can"):
                raise JobError(f"{c['name']} is a channel of {'texts' if c.get('text') else 'CAN frames'}, not of numbers")
        return {c: tuple(np.asarray(a, float) for a in f.read(c)) for c in channels}


def read_mf4(path, channels, job):
    try:
        from asammdf import MDF
    except ImportError as exc:
        raise JobError("MF4 recordings need: pip install asammdf") from exc
    out, remarks = {}, []
    held = {s["channel"] for s in [*job["signals"].values(), *job["compare"].values()] if s.get("hold")}
    with MDF(str(path)) as f:
        for c in channels:
            group, name = re.fullmatch(r"(?:(\d+):)?(.*)", c, re.S).groups()
            places = f.channels_db.get(c) or [p for p in f.channels_db.get(name, ()) if group and p[0] == int(group)]
            if not places:
                raise JobError(f"no channel {c}")
            if len(places) > 1 and len({g for g, _ in places}) == 1:
                raise JobError(f"channel group {places[0][0]} has more than one {name}; export the file with different names")
            if len(places) > 1:
                raise JobError(f"{c} is in the channel groups {', '.join(str(g) for g, _ in places)}; write the one you want as \"{places[0][0]}:{name}\"")
            s = f.get(group=places[0][0], index=places[0][1])
            if (s.master_metadata or ("", 1))[1] not in (0, 1):
                raise JobError(f"{c} is recorded over {s.master_metadata[0]}, not over time")
            if s.samples.ndim > 1 or s.samples.dtype.names:
                raise JobError(f"{c} is an array; write the element you want, such as \"{c}[0]\"")
            v, numeric = s.samples, s.samples.dtype.kind in "fiub"
            if not numeric or np.isnan(v).any():  # text for some numbers or all of them
                raw = f.get(group=places[0][0], index=places[0][1], raw=True)
                blocks = getattr(raw.conversion, "referenced_blocks", None) or {}
                if any(type(b).__name__ == "ChannelConversion" for b in blocks.values()):  # "SNA" in a temperature is no value; "Neutral" in a held gear is 0
                    v = np.asarray(v, float) if numeric else np.full(len(v), np.nan)
                    v = np.where(np.isnan(v), raw.samples, v) if c in held else v
                elif not numeric:  # a state: its number
                    named = np.array([bool(x) for x in v])
                    words = sorted({x.decode("utf-8", "replace") if isinstance(x, bytes) else str(x) for x in v[named]})
                    if c not in held and words and (not named.all() or len(words) == 1):
                        said = f"{c} shows " + ", ".join(repr(w) for w in words[:3]) + (", …" if len(words) > 3 else "")
                        remarks.append(f"{said} in place of numbers; that is taken as " + ('the number behind it; if it means a missing value, leave the recording out' if named.all() else 'no value; if it is a state, give it "hold": true'))
                    v = raw.samples if c in held or named.all() else np.where(named, np.nan, raw.samples)
            if getattr(f.groups[places[0][0]].channels[places[0][1]], "flags", 0) & 1 and f.version >= "4":
                v = np.full(len(v), np.nan)  # the file says that all its samples are invalid
            try:
                out[c] = (np.asarray(s.timestamps, float), np.asarray(v, float))
            except ValueError:
                raise JobError(f"{path}: {c} is a channel of texts, not of numbers") from None
    if remarks:
        out[None] = "; ".join(remarks)
    return out


READERS = {".csv": read_csv, ".tsv": read_csv, ".txt": read_csv, ".pltx": read_pltx, ".mf4": read_mf4, ".mdf": read_mf4}


def clock_noise(times, step):
    """How far apart two equal times can be: Unix time in seconds is only exact to 2.4e-7 s."""
    return max(1e-9 * step, 4 * float(np.spacing(np.nanmax(np.abs(times)))))


def on_grid(t, v, grid, step, hold, max_gap):
    """One channel at the grid times; NaN where the recording has a gap. A held signal may be logged only when it changes."""
    good = np.isfinite(t) & np.isfinite(v)
    t, v = t[good], v[good]
    if len(t) == 0:
        return np.full(len(grid), np.nan)
    noise = clock_noise(grid, step)
    grid, t = grid - t[0], t - t[0]  # the sums below lose digits with Unix time
    if np.any(np.diff(t) < 0):
        raise JobError("time goes backwards")
    spacing = float(np.median(np.diff(t))) if len(t) > 1 else step
    limit = (max_gap or max(3 * step, 5 * spacing)) + noise
    i = np.clip(np.searchsorted(t, grid + noise, "right") - 1, 0, len(t) - 1)
    j = np.minimum(i + 1, len(t) - 1)
    if hold:
        return np.where(grid < t[0] - step / 2, np.nan, v[i])
    out = np.interp(grid, t, v)
    for sample in (v[i], v[j]):  # a logged 90 stays 90, or `T > 90` in a model is a matter of chance
        out = np.where(np.abs(out - sample) <= 1e-9 * np.abs(v[j] - v[i]) + 1e-12 * np.abs(sample), sample, out)
    across = t[j] - t[i] > limit
    if spacing < 0.75 * step:  # faster than the model's step: the mean over the step around each grid time
        # The window is symmetric, also at the ends. Otherwise this channel would be early or late against a slower one.
        after = np.flatnonzero(np.diff(t) > limit) + 1  # the window does not reach into a hole either
        begin, end = t[np.append(0, after)], t[np.append(after - 1, len(t) - 1)]
        k = np.clip(np.searchsorted(begin, grid, "right") - 1, 0, None)
        half = np.clip(np.minimum(grid - begin[k], end[k] - grid), 0, step / 2)
        wide = half > 1e-6 * step
        a, b = grid[wide] - half[wide], grid[wide] + half[wide]
        first, last = (np.clip(np.searchsorted(t, x, "right") - 1, 0, len(t) - 1) for x in (a, b))
        after_a, one = np.minimum(first + 1, len(t) - 1), first == last
        v_a, v_b = np.interp(a, t, v), np.interp(b, t, v)
        # Each window has its own sum: with one running sum, a single 3.4e38 would spoil everything after it.
        area = np.append(np.diff(t) * (v[1:] + v[:-1]) / 2, [0.0, 0.0])
        inner = np.add.reduceat(area, np.stack([after_a, last], 1).ravel())[::2] if len(a) else np.zeros(0)
        mean = np.where(one, (v_a + v_b) / 2, ((t[after_a] - a) * (v[after_a] + v_a) / 2 + np.where(last > after_a, inner, 0) + (b - t[last]) * (v[last] + v_b) / 2) / (b - a))
        changes = np.append(0, np.cumsum(np.diff(v) != 0))
        same = changes[first] == changes[np.searchsorted(t, b, "left").clip(0, len(t) - 1)]
        out[wide] = np.where(same, v[first], mean)
    near = np.minimum(np.abs(grid - t[i]), np.abs(grid - t[j]))
    out[across] = np.where(near > step / 2, np.nan, np.where(grid - t[i] < t[j] - grid, v[i], v[j]))[across]
    out[(grid < t[0] - step / 2) | (grid > t[-1] + step / 2)] = np.nan
    return out


def common(a, b):
    """Where two sorted lists of intervals overlap."""
    first, last = np.searchsorted(b[:, 1], a[:, 0], "right"), np.searchsorted(b[:, 0], a[:, 1], "left")
    n = np.maximum(last - first, 0)
    i = np.repeat(np.arange(len(a)), n)
    j = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n) + first[i]
    return np.stack([np.maximum(a[i, 0], b[j, 0]), np.minimum(a[i, 1], b[j, 1])], 1)


def inside_any(begin, end, size):
    """A mask of `size` that is set from every begin up to its end."""
    end = np.maximum(begin, end)
    return np.cumsum(np.bincount(begin, minlength=size + 1) - np.bincount(end, minlength=size + 1))[:size] > 0


def load_recording(path, job):
    """The parts of a recording without gaps, the share of the time that could be used, and a sentence if that is not all.

    A part is {"name", "file", "t", "u": {signal: v}, "m": {output: v}}."""
    reader = READERS.get(Path(path).suffix.lower())
    if reader is None:
        raise JobError(f"{path}: unknown format; use CSV, PLTX or MF4")
    used = [*job["signals"].values(), *job["compare"].values()]
    channels = sorted({s["channel"] for s in used})
    try:
        data = reader(path, channels, job)
        remark = data.pop(None, None)
        empty = [c for c, (t, v) in data.items() if not (np.isfinite(t) & np.isfinite(v)).any()]
        if empty:
            raise JobError(f"no value of {', '.join(empty)}")
        # The grid covers every channel, so that a channel that starts late or ends early shows up as missing.
        timed = {s["channel"] for s in used if not s.get("hold")} or set(channels)
        start = min(np.nanmin(data[c][0]) for c in timed)
        end = max(np.nanmax(data[c][0]) for c in timed)
        step = job["step_s"]
        times = [data[c][0][np.isfinite(data[c][0]) & np.isfinite(data[c][1])] for c in timed]
        apart = min(float(np.median(np.diff(t))) if len(t) > 1 else np.inf for t in times)
        if 100 * step < apart < np.inf and (end - start) / step > 5e6:
            raise JobError(f"the samples are {apart:g} s apart, but step_s is {step:g}; is the time in seconds?")
        if (end - start) / step > 5e7 or (
                (end - start) / step > 1e6 and np.nanmax(np.diff(np.unique(np.concatenate([data[c][0][np.isfinite(data[c][0])] for c in timed])))) > 0.9 * (end - start)):
            raise JobError(f"its times run from {start:.10g} to {end:.10g} s; is there a stray time stamp? Split the file at a long pause")
        grid = start + step * np.arange(int(np.floor((end - start + clock_noise([start, end], step)) / step)) + 1)
        take = lambda s: on_grid(*data[s["channel"]], grid, step, s.get("hold", False), job.get("max_gap_s"))
        u = {k: take(s) for k, s in job["signals"].items()}
        m = {k: take(s) for k, s in job["compare"].items()}
    except JobError as exc:
        raise JobError(str(exc) if str(path) in str(exc) else f"{path}: {exc}") from exc
    except Exception as exc:  # the readers of the packages have errors of their own
        raise JobError(f"{path}: cannot read ({type(exc).__name__}: {exc})") from exc
    # A hole of the whole recording is where every channel misses two samples or more in a row, for longer than a step;
    # held signals count only if there is nothing else. The wider gap limit of a slow channel in `on_grid` would hide it.
    noise, holes, fastest = clock_noise(grid, step), np.array([[-np.inf, np.inf]]), np.inf
    for c in timed:
        t, v = data[c]
        t = np.unique(t[np.isfinite(t) & np.isfinite(v)])
        # Not the median: samples can come in bursts.
        usual = step
        if len(t) > 1:  # what most samples or half of the time have at most: neither many holes nor a long one count as usual
            gaps = np.sort(np.diff(t))
            usual = float(min(np.percentile(gaps, 95, method="lower"), gaps[np.searchsorted(np.cumsum(gaps), gaps.sum() / 2)]))
        fastest = min(fastest, usual)
        t = np.concatenate([[-np.inf], t, [np.inf]])
        k = np.flatnonzero(np.diff(t) > (job.get("max_gap_s") or max(2.5 * usual, step)) + noise)
        holes = common(holes, np.stack([t[k], t[k + 1]], 1))
    holes = holes[holes[:, 1] - holes[:, 0] > noise]
    present = ~inside_any(np.searchsorted(grid, holes[:, 0] + step / 2, "right"), np.searchsorted(grid, holes[:, 1] - step / 2), len(grid))
    # A state may have changed in a hole of the whole recording, so it is unknown until its next sample.
    for signals, values in ((job["signals"], u), (job["compare"], m)):
        for k in (k for k, s in signals.items() if s.get("hold")):
            t, v = data[signals[k]["channel"]]
            t = np.append(t[np.isfinite(t) & np.isfinite(v)], np.inf)
            # A sample inside may be from before the pause, unless it is right at the end. Before the first hole there was nothing.
            after = np.where(np.isfinite(holes[:, 0]), np.maximum(holes[:, 1] - max(step, fastest), holes[:, 0]), -np.inf) - noise
            following = t[np.searchsorted(t, after).clip(max=len(t) - 1)]
            values[k][inside_any(np.searchsorted(grid, holes[:, 0] + noise), np.searchsorted(grid, following - noise), len(grid))] = np.nan
    seen = [v for signals, values in ((job["signals"], u), (job["compare"], m)) for k, v in values.items() if not signals[k].get("hold")]
    good = (np.any(np.isfinite(seen), axis=0) if seen else present) & np.all([np.isfinite(v) for v in u.values()], axis=0)
    edge = np.diff(np.concatenate([[0], good.astype(int), [0]]))
    begins, ends = np.flatnonzero(edge == 1), np.flatnonzero(edge == -1)
    following = lambda mask: np.append(np.flatnonzero(mask), len(grid))[np.searchsorted(np.flatnonzero(mask), begins)]
    # Between two samples of a slow measured output there is nothing to compare with.
    sampled = {}
    for k, s in job["compare"].items():
        t, v = data[s["channel"]]
        t = t[np.isfinite(t) & np.isfinite(v)]
        j = np.clip(np.searchsorted(t, grid), 1, max(len(t) - 1, 1))
        sampled[k] = np.full(len(grid), True) if s.get("hold") else np.minimum(np.abs(grid - t[j - 1]), np.abs(t[np.minimum(j, len(t) - 1)] - grid)) <= step / 2 + clock_noise(grid, step)
        m[k][inside_any(begins, following(sampled[k]), len(grid))] = np.nan  # nor is a line across a hole a start state
    ready = np.all([np.isfinite(v) for v in m.values()], axis=0)
    parts, name = [], Path(path).name
    for i, stop in zip(following(ready), ends):
        if stop - i >= 10:
            part = name if not parts else f"{name}#{len(parts) + 1}"
            parts.append({"name": part, "file": name, "t": grid[i:stop],
                          "u": {k: v[i:stop] for k, v in u.items()}, "m": {k: v[i:stop] for k, v in m.items()}})
    if not parts:
        if len(grid) < 10:
            raise JobError(f"{path}: only {len(grid)} steps of {step:g} s long, a fit needs 10; is its time in seconds, and is step_s right?")
        gone, rare = max((float(np.mean(np.isnan(v))), signals[k]["channel"]) for signals, values in ((job["signals"], u), (job["compare"], m)) for k, v in values.items())
        raise JobError(f"{path}: no stretch of 10 steps where all signals are present; {rare} is missing most, in {100 * gone:.0f}% of the time. "
                       "If it is logged only once or on change, give it \"hold\": true; a larger max_gap_s bridges pauses between samples")
    kept = sum(int(np.any([np.isfinite(v) for v in p["m"].values()], axis=0).sum()) for p in parts) / len(grid)
    measured = {k: sum(int(np.isfinite(p["m"][k]).sum()) for p in parts) / len(grid) for k in m}
    for p in parts:
        at = np.searchsorted(grid, p["t"][0])
        p["start"] = {k: v[0] for k, v in p["m"].items()}
        p["covered"] = np.any([np.isfinite(v) for v in p["m"].values()], axis=0)  # an input says nothing where no output was measured
        p["m"] = {k: np.where(sampled[k][at:at + len(v)], v, np.nan) for k, v in p["m"].items()}
    notes = [f"{name}: {remark}"] if remark else []
    if 5 * step < apart < np.inf:
        notes.append(f"{name}: the samples are {apart:g} s apart, but step_s is {step:g}; is the time in seconds?")
    for k, s in job["compare"].items():  # the others are used all the same
        if measured[k] < kept - 0.02:
            notes.append(f"{name}: {s['channel']} was measured for only {100 * measured[k]:.0f}% of {len(grid) * step:.0f} s")
    pauses = np.clip(holes, grid[0], grid[-1])[np.isfinite(holes).all(1)]
    stops = pauses[:, 0]
    paused = np.cumsum(np.stack([np.zeros(len(pauses)), pauses[:, 1] - pauses[:, 0]], 1).ravel()) if len(pauses) else np.zeros(1)
    pauses = pauses.ravel() if len(pauses) else np.zeros(1)
    for c in sorted({s["channel"] for s in used if s.get("hold")}):
        t, v = data[c]
        t = t[np.isfinite(t) & np.isfinite(v)]
        whole, usual = grid[-1] - grid[0], np.median(np.diff(t)) if len(t) > 1 else np.inf
        t = np.append(t, max(grid[-1], t[-1]))
        holes = np.diff(t) - np.diff(np.interp(t, pauses, paused))  # in a pause of the whole recording nothing was held
        k = int(np.argmax(holes))
        if holes[k] > min(0.05 * whole, 100 * step) and holes[k] > 20 * usual or holes[-1] > 0.1 * whole:
            k = k if holes[k] > 20 * usual else len(holes) - 1
            stop = stops[(stops >= t[k]) & (stops < t[k + 1])]
            upto = f" up to the pause at {stop[0]:.10g} s" if len(stop) else ""
            notes.append(f"{name}: {c} has no value for {holes[k]:.10g} s after {t[k]:.10g} s and was held{upto}; right only if it is logged on change")
    if kept > 0.98:
        return parts, kept, "; ".join(notes) or None
    named = [*((s["channel"], u[k]) for k, s in job["signals"].items()), *((s["channel"], m[k]) for k, s in job["compare"].items())]
    holes = sorted(((float(np.mean(np.isnan(v))), c) for c, v in named), reverse=True)[:3]
    return parts, kept, "; ".join([*notes, f"{name}: only {100 * kept:.0f}% of {len(grid) * step:.0f} s could be used; "
                         + ("no value of " if holes[0][0] > 0 else "the stretches between the holes are too short")
                         + ", ".join(f"{c} for {100 * h:.0f}%" for h, c in holes if h > 0)
                         + ". max_gap_s sets how long a pause has to be to count as a hole"])


# ───────────── the calibration values a model reads ─────────────

class Cal:
    """What a model gets as `cal`. Axis 0 of every result is the candidate, axis 1 the recording (or the sample)."""

    def __init__(self, tables, free=(), matrix=None, count=None, owner=None):
        rows = 1 if matrix is None else len(matrix)
        self.rows = np.arange(rows)[:, None]
        self.tables, self.v, self.axes = tables, {}, {}  # filled when the model asks: a DCM can hold thousands of other tables
        self.points = {}  # tables with the same axis points share one lookup per step
        for name in {name for name, _ in free}:  # only these are copied per candidate
            self.v[name] = np.repeat(np.asarray(tables[name]["values"], float)[None], rows, 0)
        for k, (name, index) in enumerate(free):
            self.v[name][(slice(None), *index)] = matrix[:, k]
        for v in self.v.values():
            v.flags.writeable = False
        self.recent = []
        self.measured = None  # without memory, a sample counts only where an output was measured
        self.columns = 1  # how many recordings or samples the current call covers
        self.count, self.owner = count, owner

    def _table(self, name, dimensions):
        if name in self.axes:
            v = self.v[name]
            if v.ndim - 1 != dimensions:
                raise JobError(f"{name} has {v.ndim - 1} axes, the model reads it with {dimensions}")
            return v
        table = self.tables.get(name)
        if table is None:
            raise JobError(f"the model reads {name}, which has no numbers in the start DCM or the job; if the DCM gives it as text, write its number into the model")
        if "broken" in table:
            raise JobError(f"the model reads {name}, but {table['broken']}")
        if name not in self.v:
            v = np.asarray(table["values"], float)
            self.v[name] = np.broadcast_to(v, (len(self.rows), *v.shape))
        self.axes[name] = tuple(self.points.setdefault(tuple(table[a]), np.asarray(table[a], float)) for a in ("x", "y"))
        return self._table(name, dimensions)

    def __getitem__(self, name):
        v = self._table(name, 1)
        if v.shape[1] != 1:
            raise JobError(f"{name} has {v.shape[1]} values; read one with cal.block(name, index) or cal.curve(name, x)")
        return v

    def block(self, name, index):
        return self._table(name, 1)[:, index:index + 1]

    def _find(self, axis, x):
        x = np.atleast_2d(x)
        for a, b, found in self.recent:
            if a is axis and np.array_equal(b, x):
                return found
        found = self._search(axis, x)
        self.recent = [(axis, x.copy(), found), *self.recent[:3]]  # a copy: the model may change x afterwards
        return found

    @staticmethod
    def _search(axis, x):
        if len(axis) == 1:
            return np.zeros(x.shape, int), np.zeros(x.shape)
        i = np.clip(np.searchsorted(axis, x, "right") - 1, 0, len(axis) - 2)
        return i, np.clip((x - axis[i]) / (axis[i + 1] - axis[i]), 0.0, 1.0)

    def _saw(self, name, cells, weight):
        """Adds the interpolation weights to the count of samples per recording and cell."""
        flat = self.count.setdefault(name, np.zeros((self.owner[1], self.v[name][0].size)))
        cells, weight = np.broadcast_to(cells[0], self.columns), np.broadcast_to(np.nan_to_num(weight[0]), self.columns)
        np.add.at(flat, (self.owner[0][:self.columns], cells), weight if self.measured is None else weight * self.measured)

    def curve(self, name, x):
        """Linear interpolation, held at the ends."""
        v = self._table(name, 1)
        i, w = self._find(self.axes[name][0], x)
        j = np.minimum(i + 1, v.shape[1] - 1)
        if self.count is not None:
            self._saw(name, i, 1 - w)
            self._saw(name, j, w)
        if len(i) == 1:  # the same for every candidate
            low = v.take(i[0], 1)
            return low + (v.take(j[0], 1) - low) * w
        return v[self.rows, i] * (1 - w) + v[self.rows, j] * w

    def map(self, name, x, y):
        """Bilinear interpolation, held at the edges."""
        v = self._table(name, 2)
        (i, w), (j, z) = self._find(self.axes[name][0], x), self._find(self.axes[name][1], y)
        i1, j1 = np.minimum(i + 1, v.shape[1] - 1), np.minimum(j + 1, v.shape[2] - 1)
        if self.count is not None:
            for a, b, weight in ((i, j, (1 - w) * (1 - z)), (i1, j, w * (1 - z)), (i, j1, (1 - w) * z), (i1, j1, w * z)):
                self._saw(name, a * v.shape[2] + b, weight)
        r = self.rows
        return (v[r, i, j] * (1 - w) + v[r, i1, j] * w) * (1 - z) + (v[r, i, j1] * (1 - w) + v[r, i1, j1] * w) * z


def load_model(path):
    spec = importlib.util.spec_from_file_location("calfit_model", path)
    module = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    sys.path.append(str(Path(path).resolve().parent))  # for helper files beside the model
    spec.loader.exec_module(module)
    if not hasattr(module, "predict") and not (hasattr(module, "start") and hasattr(module, "step")):
        raise JobError(f"{path}: needs predict(u, cal), or start(u, measured, cal) and step(u, state, cal, dt)")
    return module


def helper_files(path):
    """The model file and the files beside it that it imports, also through each other."""
    folder, found, todo = Path(path).resolve().parent, set(), [Path(path).resolve()]
    while todo:
        f = todo.pop()
        if f in found:
            continue
        found.add(f)
        try:
            tree = ast.parse(f.read_bytes())
        except (SyntaxError, ValueError):  # loading the model says more
            continue
        for node in ast.walk(tree):
            names = [a.name for a in node.names] if isinstance(node, (ast.Import, ast.ImportFrom)) else []
            for name in [getattr(node, "module", None) or "", *names]:
                top = folder / (name.split(".")[0] or "-")
                todo += [p for p in (top.with_name(top.name + ".py"), *(sorted(top.rglob("*.py")) if top.is_dir() else [])) if p.is_file()]
    return sorted(found)


class Batch:
    """Recording parts side by side, longest first, so a model with a state runs over all of them at once."""

    def __init__(self, parts, model, job):
        self.dynamic = not hasattr(model, "predict")
        self.model, self.dt = model, job["step_s"]
        self.outputs = list(job["compare"])
        self.tolerance = np.array([job["compare"][o]["tolerance"] for o in self.outputs])
        self.parts = sorted(parts, key=lambda p: -len(p["t"])) if self.dynamic else list(parts)
        self.lengths = np.array([len(p["t"]) for p in self.parts])
        files = sorted({p["file"] for p in self.parts})
        part_owner = np.array([files.index(p["file"]) for p in self.parts])
        if self.dynamic:
            # One step after the other, each with the parts that are still running: many short parts beside a long one take no room.
            running = len(parts) - np.searchsorted(self.lengths[::-1], np.arange(self.lengths[0]), "right")
            self.at = np.append(0, np.cumsum(running))

            def woven(key, k):
                out = np.empty(self.at[-1])
                for j, part in enumerate(self.parts):
                    out[self.at[:len(part["t"])] + j] = part[key][k]
                return out

            self.u = {k: woven("u", k) for k in job["signals"]}
            self.m = np.stack([woven("m", o) for o in self.outputs])
            self.owner = (part_owner, len(files))
        else:
            self.u = {k: np.concatenate([p["u"][k] for p in self.parts]) for k in job["signals"]}
            self.m = np.stack([np.concatenate([p["m"][o] for p in self.parts]) for o in self.outputs])
            self.owner = (np.repeat(part_owner, self.lengths), len(files))
        self.samples = int(self.lengths.sum())
        # Every output counts the same, however often it was logged: the errors of a slow one weigh more.
        counts = np.array([max(sum(int(np.isfinite(p["m"][o]).sum()) for p in self.parts), 1) for o in self.outputs])
        self.tolerance = self.tolerance * np.sqrt(counts / counts.max())
        self.compared, self.counts = int(counts.max()) * len(self.outputs), counts
        for v in [*self.u.values(), self.m]:
            v.flags.writeable = False  # a model that changes its inputs in place gets an error, not changed recordings

    def _call(self, function, *args):
        try:
            return function(*args)
        except JobError:
            raise
        except Exception as exc:
            raise JobError(f"the model failed in {function.__name__}: {type(exc).__name__}: {exc}") from exc

    def _checked(self, y, rows, columns):
        try:
            return np.stack([np.broadcast_to(np.asarray(y[o], float), (rows, columns)) for o in self.outputs])
        except KeyError as exc:
            raise JobError(f"the model does not return {exc}") from exc
        except ValueError as exc:
            raise JobError(f"the model returns a wrong shape ({exc}); use only elementwise numpy operations") from exc

    def _begin(self, cal):
        """The state of every recording part before its first step. A lookup here counts for the whole part."""
        first = {o: np.array([p["start"][o] for p in self.parts])[None] for o in self.outputs}
        cal.columns, cal.measured = len(self.parts), self.lengths
        state = self._call(self.model.start, {k: v[None, :self.at[1]] for k, v in self.u.items()}, first, cal)
        cal.measured = None
        return {k: np.broadcast_to(v, (len(cal.rows), len(self.parts))) for k, v in state.items() for v in [np.asarray(v)]}

    def run(self, cal, pin=None, state=None):
        """Yields (outputs[output, candidate, column], measured[output, column], where).

        `pin` is called with every new state; then all candidates go on with the state of the first. `state`: begin with this one."""
        rows = len(cal.rows)
        with np.errstate(all="ignore"):
            if not self.dynamic:
                size = max(1000, 2_000_000 // rows)
                owner = cal.owner
                for a in range(0, self.samples, size):
                    u = {k: v[None, a:a + size] for k, v in self.u.items()}
                    if owner:
                        cal.owner = (owner[0][a:a + size], owner[1])
                    m = self.m[:, a:a + size]
                    cal.columns, cal.measured = m.shape[1], np.isfinite(m).any(0)
                    yield self._checked(self._call(self.model.predict, u, cal), rows, m.shape[1]), m, a
                return
            state = state or self._begin(cal)
            alive = len(self.parts)
            for t in range(self.lengths[0]):
                while self.lengths[alive - 1] <= t:
                    alive -= 1
                    state = {k: v[:, :alive] for k, v in state.items()}
                now = slice(self.at[t], self.at[t + 1])
                u = {k: v[None, now] for k, v in self.u.items()}
                cal.columns = alive
                state, y = self._call(self.model.step, u, state, cal, self.dt)
                try:  # a state may be the same for all of them, or a plain number
                    state = {k: v if np.shape(v) == (rows, alive) else np.broadcast_to(v, (rows, alive)) for k, v in state.items()}
                except ValueError as exc:
                    raise JobError(f"the model returns a state of a wrong shape ({exc}); use only elementwise numpy operations") from exc
                if pin:
                    pin(state)
                    state = {k: np.broadcast_to(np.asarray(v)[:1], (rows, alive)) for k, v in state.items()}
                yield self._checked(y, rows, alive), self.m[:, now], t

    def clearly_better(self, cal, idle):
        """The best candidate, or None if it is not clearly better than the first, which is the present one.

        A limit that was never reached can always be lowered onto the noise of a few samples. So a value without effect
        has to make the error of one output fall by more than that."""
        each = self.errors(cal, True)
        total = each.sum(0)
        if idle:
            share = np.clip(50 / self.counts, 1e-3, 0.2)[:, None]
            good = (total < total[0]) & (each < each[:, :1] * (1 - share)).any(0)
        else:
            good = total < total[0] * (1 - 1e-3)
        return int(np.argmin(np.where(good, total, np.inf))) if good.any() else None

    jumpy = frozenset()  # the values that `search` found to jump: they get wide steps

    def errors(self, cal, each=False):
        """Sum of squared errors in tolerances, per candidate, or `each` output and candidate; a run that blows up counts as infinite."""
        total = 0.0
        for y, m, _ in self.run(cal):
            r = (y - m[:, None]) / self.tolerance[:, None, None]
            total = total + np.where(np.isnan(m)[:, None], 0.0, r * r).sum(2)
        total = np.where(np.isfinite(total), total, np.inf)
        return total if each else total.sum(0)

    def lasting(self, cal):
        """Per output, how many samples in a row say the same about its error: 1 for noise that is new in every sample."""
        sums, squares = np.zeros((len(self.outputs), 4 * self.owner[1])), 0.0
        for y, m, at in self.run(cal):
            r = np.nan_to_num((y[:, 0] - m) / self.tolerance[:, None])
            squares = squares + (r * r).sum(1)
            for total, one in zip(sums, r):
                np.add.at(total, self.block(at, m.shape[1]), one)
        return np.maximum(1.0, (sums ** 2).sum(1) / np.maximum(squares, 1e-300))

    def influence(self, tables, cells, step):
        """[cell, recording]: in how many samples a cell changes a measured output or, with a memory, the next state.

        A lookup alone does not tell: `np.where` throws half of them away."""
        cal = Cal(tables, cells, np.vstack([(p := np.array([tables[n]["values"][i] for n, i in cells], float)), p + np.diag(step)]))
        count, changed = np.zeros((len(cells), self.owner[1])), []
        differs = lambda v: ~((v[..., 1:, :] == v[..., :1, :]) | (np.isnan(v[..., 1:, :]) & np.isnan(v[..., :1, :])))
        for y, m, at in self.run(cal, lambda state: changed.extend(differs(np.asarray(v, float)) for v in state.values())):
            changed.append((differs(y) & np.isfinite(m)[:, None]).any(0))
            owner = self.owner[0][:m.shape[1]] if self.dynamic else self.owner[0][at:at + m.shape[1]]
            count += np.logical_or.reduce(changed).astype(float) @ np.eye(self.owner[1])[owner]
            changed.clear()
        if not self.dynamic:
            return count
        with np.errstate(all="ignore"):
            begun = self._begin(cal)
            if not any(differs(np.asarray(v, float)).any() for v in begun.values()):
                return count
            # A table read in `start` changes everything after it, for as long as at least 1% of its effect is left.
            most, later, base = 0.0, np.zeros_like(count), Cal(tables, cells, np.repeat(p[None], len(cells) + 1, 0))
            for y, m, _ in self.run(base, state=begun):
                effect = np.where(np.isfinite(m)[:, None], np.nan_to_num(np.abs(y[:, 1:] - y[:, :1])), 0.0)
                most = np.maximum(effect, most[..., :m.shape[1]] if np.ndim(most) else 0.0)
                later += ((effect > 0.01 * most) & (effect > 1e-12 * np.abs(y[:, :1]))).any(0) @ np.eye(self.owner[1])[self.owner[0][:m.shape[1]]]
        return np.maximum(count, later)

    def block(self, at, columns):
        """Which quarter of which recording the given samples are in."""
        if self.dynamic:
            return 4 * self.owner[0][:columns] + 4 * at // self.lengths[:columns]
        within = np.concatenate([4 * np.arange(n) // n for n in self.lengths])
        return (4 * self.owner[0] + within)[at:at + columns]

    def normal(self, tables, free, p, lower, upper, blocks=None):
        """Gauss-Newton matrix and gradient from finite differences, all parameters in one run, and [output, parameter]: how
        much of the matrix's diagonal comes from each output.

        `blocks`, an array of (4 * recordings, parameters), collects the gradient of each quarter recording. Then the third
        result is the matrix with every output weighted by the size of its own errors."""
        h = self._steps(tables, free, p, lower, upper)
        n = len(free)
        if blocks is not None:
            h = self._finer(tables, free, p, h)
            weight = np.sqrt(self.errors(Cal(tables, free, p[None]), True) / self.counts[:, None])[:, :, None]
        cal = Cal(tables, free, np.vstack([p, p + np.diag(h)]))
        H, g, total, held = np.zeros((n, n)), np.zeros(n), 0.0, []

        def flush():
            nonlocal H, g
            if held:
                J, r = np.concatenate([a for a, _ in held], 1), np.concatenate([b for _, b in held])
                H += J @ J.T
                g += J @ r
                held.clear()

        for y, m, at in self.run(cal):
            ok = ~np.isnan(m)
            r = np.where(ok, (y[:, 0] - m) / self.tolerance[:, None], 0.0)
            J = np.where(ok[:, None], (y[:, 1:] - y[:, :1]) / self.tolerance[:, None, None], 0.0) / h[None, :, None]
            if blocks is None:
                total = total + (J * J).sum(2)
            else:
                noisy = (J * weight).transpose(1, 0, 2).reshape(n, -1)
                total = total + noisy @ noisy.T
                np.add.at(blocks, self.block(at, m.shape[1]), np.einsum("onk,ok->kn", J, r))
            held.append((J.transpose(1, 0, 2).reshape(n, -1), r.ravel()))
            if len(held) >= 64 or sum(a.size for a, _ in held) > 2e6:
                flush()
        flush()
        return H, g, total

    def jumps(self, tables, free, p, lower, upper):
        """Two masks: values without any effect where they stand, and values where the model switches or rounds.

        Ten times the step changes the most affected sample ten times as much, unless samples jump."""
        size = np.minimum(0.01 * np.maximum(np.abs(p), 1e-3 * np.minimum(upper - lower, 1.0)), 0.1 * (upper - lower))
        size = np.where(p + size > upper, -size, size)
        other = np.where((p - size < lower) | (p - size > upper), 0, -size)  # what it would do outside its limits does not matter
        every = np.arange(len(p))
        with np.errstate(divide="ignore", invalid="ignore"):
            back, *effect = self._effect(tables, free, p, np.tile(every, 4), np.concatenate([other, size, size / 10, size / 100])).reshape(4, -1)
            ratios = np.array([effect[0] / effect[1], effect[1] / effect[2]])
            jumpy = (effect[0] > 1e-9) & ((ratios < 3) | (ratios > 30)).any(0)
        return (back == 0) & (effect[0] == 0), jumpy

    def _effect(self, tables, free, p, k, h):
        """The largest change of any output, as a share of its size, when value k[i] moves by h[i]."""
        shifted = np.repeat(p[None], len(k) + 1, 0)
        shifted[np.arange(len(k)) + 1, k] += h
        change, scale = np.zeros((len(self.outputs), len(k))), np.zeros(len(self.outputs))
        for y, m, _ in self.run(Cal(tables, free, shifted)):
            y = np.where(np.isnan(m)[:, None], 0.0, y)  # what was not measured does not count
            change = np.maximum(change, np.abs(y[:, 1:] - y[:, :1]).max(2))
            scale = np.maximum(scale, np.abs(y[:, 0]).max(1))
        return (change / np.maximum(scale, 1e-300)[:, None]).max(0)

    def _finer(self, tables, free, p, h):
        """Steps up to 1000 times smaller, where the effect stays in proportion. A sample so near a limit that a step
        crosses it would tell two values apart that the data cannot."""
        fixed = np.array([cell in self.jumpy for cell in free], bool)
        k, parts = np.arange(len(p)), np.array([1, 0.1, 0.01, 0.001])
        effect = self._effect(tables, free, p, np.tile(k, 4), (h * parts[:, None]).ravel()).reshape(4, -1)
        with np.errstate(all="ignore"):
            fine = (effect >= 1e-9) & (np.abs(effect / (effect[0] * parts[:, None]) - 1) < 0.01) & ~fixed
        fine[0] = True
        return h * np.where(fine, parts[:, None], 1).min(0)

    def _steps(self, tables, free, p, lower, upper):
        """The finite-difference steps. One that changes no output visibly is widened for this one point: beside a pressure
        of 1e5 Pa the effect of a tiny step is lost in rounding, and the value would look as if it did nothing."""
        h = 1e-5 * np.maximum(np.abs(p), 1e-3 * np.minimum(upper - lower, 1.0))  # not from the limits: they can be absurdly wide
        usual = h.copy()
        down = p + h > upper
        signed = lambda h, k: np.where(down[k], -h, h)
        every = np.arange(len(p))
        first = self._effect(tables, free, p, every, signed(h, every))
        unseen, lost = every[first < 1e-9], every[~np.isfinite(first)]
        other = unseen[~down[unseen] & (p - h >= lower)[unseen]]
        if len(other):  # of two equal values in a minimum neither does anything upwards, both do downwards
            other = other[self._effect(tables, free, p, other, -h[other]) >= 1e-9]
            down[other], unseen = True, np.setdiff1d(unseen, other)
        if len(unseen):
            wider = np.minimum(h[unseen] * 100.0 ** np.arange(1, 11)[:, None], np.maximum(h[unseen], 0.01 * (upper - lower)[unseen]))
            effect = self._effect(tables, free, p, np.tile(unseen, 10), signed(wider, unseen).ravel()).reshape(10, -1)
            seen = np.isfinite(effect) & (effect >= 1e-9)
            h[unseen] = np.where(seen.any(0), wider[seen.argmax(0), np.arange(len(unseen))], h[unseen])
        coarse = np.array([cell in self.jumpy for cell in free], bool)
        h = np.where(coarse, np.maximum(h, np.minimum(1000 * usual, 0.1 * (upper - lower))), h)
        h = signed(h, every)
        if len(lost):  # just beside this value the model gives no number, as in sqrt(p - p0): step to the other side
            back = lost[(p - h >= lower)[lost] & (p - h <= upper)[lost] & np.isfinite(self._effect(tables, free, p, lost, -h[lost]))]
            h[back] *= -1
        return h

    def predict(self, cal):
        """{part name: {output: values}} for the first candidate."""
        out = np.full(self.m.shape, np.nan)
        for y, m, at in self.run(cal):
            at = self.at[at] if self.dynamic else at
            out[:, at:at + m.shape[1]] = y[:, 0]
        result, begin = {}, 0
        for k, part in enumerate(self.parts):
            n = self.lengths[k]
            block = out[:, self.at[:n] + k] if self.dynamic else out[:, begin:begin + n]
            begin += n
            result[part["name"]] = dict(zip(self.outputs, block))
        return result


# ───────────── the fit ─────────────

def bounded_step(H, g, damping, moves, low, high, again):
    """The damped Gauss-Newton step inside the limits. `again`: when a value stops at its limit, solve the others anew."""
    step, moves = np.zeros(len(g)), moves.copy()
    scale = np.sqrt(np.maximum(np.diag(H), 1e-300))
    A, b = H / np.outer(scale, scale) + damping * np.eye(len(g)), -g / scale
    while moves.any():
        rest = b[moves] - A[np.ix_(moves, ~moves)] @ (step * scale)[~moves]
        step[moves] = np.linalg.lstsq(A[np.ix_(moves, moves)], rest, rcond=None)[0] / scale[moves]
        crossed = moves & ((step < low) | (step > high))
        if not again or not crossed.any():
            break
        step[crossed] = np.clip(step, low, high)[crossed]
        moves &= ~crossed
    return np.clip(step, low, high)


def fit(batch, tables, free, start, lower, upper, log=None, most=MAX_ITERATIONS):
    """Levenberg-Marquardt inside the limits. Returns the values, and whether the search came to an end."""
    p, damping, small = start.copy(), 1e-2, 0
    earlier = last = p  # the values two steps ago, and one
    low, high, backs = lower, upper, 0
    best = float(batch.errors(Cal(tables, free, p[None]))[0])
    if not np.isfinite(best):
        for name, predicted in batch.predict(Cal(tables, free, p[None])).items():
            part = next(q for q in batch.parts if q["name"] == name)
            for o, y in predicted.items():
                lost = np.flatnonzero(~np.isfinite(y) & np.isfinite(part["m"][o]))
                if len(lost):
                    raise JobError(f"the model gives no finite result with the start values: no {o} in {part['file']} at {part['t'][lost[0]]:.10g} s")
        raise JobError("the model gives no finite result with the start values")
    named = lambda mask: ", ".join(f"{n}{list(i) if tables[n]['kind'] != 'VALUE' else ''} = {v:.6g}" for (n, i), v, yes in zip(free, p, mask) if yes)
    for iteration in range(most):
        H, g, _ = batch.normal(tables, free, p, lower, upper)
        if not np.isfinite(H).all():  # beside this point the model gives no number: back, and only half as far this time
            moved, backs = p != last, backs + 1
            if not moved.any() or backs > 10:
                raise JobError(f"the model gives no finite result right beside {named(~np.isfinite(np.diag(H)))}; tighten min and max")
            near = moved & ~np.isfinite(np.diag(H)) if (moved & ~np.isfinite(np.diag(H))).any() else moved
            low, high = np.where(near & (p < last), (p + last) / 2, lower), np.where(near & (p > last), (p + last) / 2, upper)
            p, best = last, before
            continue
        # Judged by itself, over its whole range: a value that starts at 0 next to a much stronger one still has to move.
        moves = (np.diag(H) * (upper - lower) ** 2 > 1e-12 * batch.compared / len(batch.outputs)) & ~((p <= lower) & (g > 0)) & ~((p >= upper) & (g < 0))
        if not moves.any():
            return p, True
        improved, before, last = False, best, p
        for _ in range(3):
            tries = damping * np.array([0.03, 1.0, 30.0, 1000.0])
            tries = np.concatenate([tries, tries])  # neither way of meeting a limit is always the better one
            candidates = np.stack([p + bounded_step(H, g, d, moves, low - p, high - p, k >= len(tries) // 2)
                                   for k, d in enumerate(tries)])
            errors = batch.errors(Cal(tables, free, candidates))
            k = int(np.argmin(errors))
            if errors[k] < best:
                p, best, damping, improved = candidates[k], float(errors[k]), max(tries[k], 1e-9), True
                break
            damping *= 1000
        if improved:  # where the model is far from linear in its values the step is too short: try going further
            # In a narrow valley the steps go from side to side, and two of them together point along it.
            further = np.clip(np.concatenate([p + np.outer([0.5, 1, 2, 4, 8, 16, 32], p - last), p + np.outer([1, 3, 10, 30, 100], p - earlier)]), low, high)
            errors = batch.errors(Cal(tables, free, further))
            k = int(np.argmin(errors))
            if errors[k] < best:
                p, best = further[k], float(errors[k])
            earlier = last
            # Small steps are the end, or the way along a narrow valley: then the slope still promises more than noise.
            step = bounded_step(H, g, 1e-9, moves, lower - last, upper - last, True)
            promised = -(2 * g @ step + step @ H @ step) / before
            done = best > before * (1 - 1e-5) or best > before * (1 - 1e-3) and promised < max(0.1 / batch.compared, 1e-5)
            small = small + 1 if done else 0
        low, high = lower, upper
        if log:
            log(f"  step {iteration + 1}: error {np.sqrt(best / batch.compared):.4f} tolerances (rms)")
        if not improved or small >= 2:
            return p, True
    return p, False


def search(batch, tables, free, start, lower, upper, log=None):
    """`fit`, and then every single value tried over its whole range: the slope says nothing about a limit that is not
    reached yet, or a threshold that lies elsewhere. Values that make the model jump get wider steps.
    Returns the values, whether the search came to an end, and the masks of `Batch.jumps`."""
    error = lambda p: float(batch.errors(Cal(tables, free, p[None]))[0])
    batch.jumpy = frozenset()
    p, ended = fit(batch, tables, free, start, lower, upper, log)
    tried = set()
    for _ in range(5):
        idle, jump = batch.jumps(tables, free, p, lower, upper)
        jumpy = batch.jumpy | {cell for cell, j in zip(free, jump) if j}
        best = error(p)
        if jumpy != batch.jumpy:
            batch.jumpy = frozenset(jumpy)
            q, ended = fit(batch, tables, free, p, lower, upper, log)
            if error(q) < best:
                p, best = q, error(q)
        found = False  # and `tried`: these moved by trying, not along a slope
        for k, (name, _) in enumerate(free):
            if tables[name]["kind"] not in ("VALUE", "VAL_BLK"):
                continue
            reach = 20 * max(abs(p[k]), 1e-3)
            low, high = max(lower[k], p[k] - reach), min(upper[k], p[k] + reach)
            near = (high - low) * 0.5 ** np.arange(4, 10)
            tries = np.clip(np.concatenate([p[k:k + 1], np.linspace(low, high, 17), p[k] - near, p[k] + near]), low, high)
            candidates = np.repeat(p[None], len(tries), 0)
            candidates[:, k] = tries
            better = batch.clearly_better(Cal(tables, free, candidates), idle[k])
            if better is not None:
                p, found = candidates[better], True
                tried.add(k)
        if not found:
            break
        if log:
            log("  another value of a single parameter fits better, going on from there")
        p, ended = fit(batch, tables, free, p, lower, upper, log)
    idle = batch.jumps(tables, free, p, lower, upper)[0]
    moved = np.array([k in tried for k in range(len(free))], bool)
    jumpy = np.array([cell in batch.jumpy for cell in free], bool)
    return p, ended, idle & ~moved, jumpy | idle & moved  # without a slope, but not without effect: a time that is counted in steps


# ───────────── the job ─────────────

class Job:
    def __init__(self, path):
        self.path = Path(path).resolve()
        self.dir = self.path.parent
        try:
            j = json.loads(read_text(self.path))
        except (OSError, ValueError) as exc:
            raise JobError(f"{path}: cannot read ({exc})") from exc
        known = {"a2l", "start", "model", "recordings", "check", "step_s", "time", "max_gap_s", "signals", "compare", "fit", "out"}
        if set(j) - known:
            raise JobError(f"{path}: unknown keys {', '.join(sorted(set(j) - known))}")
        for key in ("a2l", "model", "recordings", "step_s", "signals", "compare", "fit"):
            if not j.get(key):
                raise JobError(f"{path}: {key} is missing")
        number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
        wrong = [f"{k} has to be a number above 0" for k in ("step_s", "max_gap_s") if k in j and not (number(j[k]) and j[k] > 0)]
        for what in ("signals", "compare"):
            if not isinstance(j[what], dict):
                wrong.append(f"{what} has to be an object")
                continue
            for k, s in j[what].items():
                if not (isinstance(s, str) and what == "signals" or isinstance(s, dict) and isinstance(s.get("channel"), str)):
                    wrong.append(f"{what}.{k} needs an object with a channel")
                elif isinstance(s, dict):
                    wrong += [f"{what}.{k}: {n} has to be a number" for n in ("tolerance", "max_error") if n in s and not number(s[n])]
        wrong += [f"{what}.{k}: hold has to be true or false" for what in ("signals", "compare") if isinstance(j[what], dict)
                  for k, s in j[what].items() if isinstance(s, dict) and not isinstance(s.get("hold", False), bool)]
        wrong += [f"{k} has to be a text" for k in ("a2l", "model", "start", "out", "time") if j.get(k) is not None and not isinstance(j[k], str)]
        wrong += [f"{k} has to be a pattern or a list of patterns" for k in ("recordings", "check")
                  if j.get(k) and not (isinstance(j[k], str) or isinstance(j[k], list) and all(isinstance(v, str) for v in j[k]))]
        names = []
        for f in j["fit"] if isinstance(j["fit"], list) else [None]:
            if not (isinstance(f, str) or isinstance(f, dict) and isinstance(f.get("name"), str)):
                wrong.append("fit has to be a list of names, or objects with a name")
                continue
            names.append(f if isinstance(f, str) else f["name"])
            wrong += [f"{names[-1]}: {n} has to be a number" for n in ("min", "max") if isinstance(f, dict) and n in f and not number(f[n])]
            wrong += [f"{names[-1]}: {n} has to be a list of numbers" for n in ("x", "y")
                      if isinstance(f, dict) and n in f and not (isinstance(f[n], list) and all(number(v) for v in f[n]))]
        wrong += [f"{n} is in fit twice" for n in sorted({n for n in names if names.count(n) > 1})]
        if wrong:
            raise JobError(f"{path}: " + "; ".join(wrong))
        for what, entries, allowed in (("signals", j["signals"].values(), {"channel", "hold"}),
                                       ("compare", j["compare"].values(), {"channel", "hold", "unit", "tolerance", "max_error"}),
                                       ("fit", j["fit"], {"name", "min", "max", "start", "x", "y"})):
            for entry in entries:
                if isinstance(entry, dict) and set(entry) - allowed:
                    raise JobError(f"{path}: unknown keys in {what}: {', '.join(sorted(set(entry) - allowed))}")
        j["signals"] = {k: {"channel": s} if isinstance(s, str) else s for k, s in j["signals"].items()}
        j["compare"] = {k: dict(s) for k, s in j["compare"].items()}
        for name, s in j["compare"].items():
            if not s.get("channel") or not s.get("tolerance", 0) > 0:
                raise JobError(f"{path}: compare.{name} needs a channel and a tolerance above 0")
            s.setdefault("unit", "")
        self.j = j
        self.out = (self.dir / (j.get("out") or "calibration")).resolve()
        try:
            self.name = Path(os.path.relpath(self.path, self.out)).as_posix()
        except ValueError:  # another drive on Windows
            self.name = str(self.path)
        self.model_path = self.dir / j["model"]
        self.a2l, self.epk = read_a2l(self.dir / j["a2l"])
        self.tables = read_dcm(self.dir / j["start"]) if j.get("start") else {}
        self.items = [{"name": f} if isinstance(f, str) else f for f in j["fit"]]
        self.limits, self.notes = {}, []
        self.old_values = False  # whether any start value comes from the ECU's DCM file
        for item in self.items:
            self._item(item)
        for table in self.tables.values():
            for axis in {"CURVE": "x", "MAP": "xy"}.get(table["kind"], ""):
                if not len(table[axis]) or np.any(np.diff(table[axis]) <= 0):
                    table["broken"] = f"its {axis} axis points in the start DCM are missing or not rising"
        self._recordings()

    def _item(self, item):
        name = item["name"]
        c = self.a2l.get(name)
        if c is None:
            raise JobError(f"{name}: not in the A2L")
        if c.conversion.c is not None and not c.lower < c.upper and "min" in item and "max" in item:
            self.notes.append(f"{name}: its limits in the A2L are {c.lower:g} to {c.upper:g}, so the Calibration panel refuses the fitted value until the A2L has real ones")
            c.lower, c.upper = c.widest = item["min"], item["max"]  # the job's are the only ones
        why = c.why_not()
        if why:
            raise JobError(f"{name}: {why}")
        _, _, e, f = c.conversion.c
        if e and -f / e in (c.lower, c.upper):  # a limit of 0 for a value that is stored as 1/x
            least = 1e-12 * (c.upper - c.lower)
            c.lower, c.upper = (c.lower + least, c.upper) if -f / e == c.lower else (c.lower, c.upper - least)
        if c.data_type in FLOATS:  # 3.4028235E+38 in an A2L is more than a float can hold
            with np.errstate(over="ignore"):
                ends = np.sort(c.conversion.phys(np.array([-1.0, 1.0]) * float(np.finfo(FLOATS[c.data_type]).max))) if not c.conversion.c[2] else (-np.inf, np.inf)
            c.lower, c.upper = max(c.lower, float(ends[0])), min(c.upper, float(ends[1]))
        if "start" in item:
            x, y = (item.get(axis, self.tables.get(name, {}).get(axis, [])) for axis in ("x", "y"))
            try:
                values = np.asarray(item["start"], float)
            except (TypeError, ValueError) as exc:
                raise JobError(f"{name}: start is not a number or a full table ({exc})") from exc
            shape = {"VALUE": (1,), "VAL_BLK": (c.count if c.count and values.size == 1 else values.size,), "CURVE": (len(x),), "MAP": (len(x), len(y))}[c.kind]
            if (values.size != 1 and values.shape != shape) or 0 in shape:
                raise JobError(f"{name}: start is {' x '.join(map(str, values.shape)) or 'one value'}, but it needs {' x '.join(map(str, shape))}"
                               + (", a list per x point" if c.kind == "MAP" else ""))
            values = np.full(shape, values.item()) if values.size == 1 else values
            fits = (values >= c.lower) & (values <= c.upper)
            values = np.where(fits, c.stored(values, c.lower, c.upper), values)  # what the ECU would hold
            self.tables[name] = {"kind": c.kind, "values": values, "x": x, "y": y}
        else:
            self.old_values = True
        table = self.tables.get(name)
        for axis in ("x", "y"):
            if table and "start" not in item and axis in item:
                given = np.asarray(item[axis], float)
                if not len(table[axis]) and c.kind in ("CURVE", "MAP"):
                    table[axis] = given
                elif given.shape != np.shape(table[axis]) or not np.allclose(given, table[axis], rtol=1e-6, atol=1e-9 * np.max(np.abs(given), initial=0)):
                    raise JobError(f"{name}: {axis} in the job differs from the start DCM; leave it out, or give start too")
        if table is None:
            raise JobError(f"{name}: not in the start DCM; export it from the Calibration panel, or give start (and x, y) in the job")
        if not np.isfinite(table["values"]).all():
            raise JobError(f"{name}: a start value is not a number, in cell {np.argwhere(~np.isfinite(table['values']))[0].tolist()}")
        if table.get("matrix"):
            raise JobError(f"{name}: a block of rows and columns cannot be fitted")
        if table["kind"] != c.kind:
            raise JobError(f"{name}: {c.kind} in the A2L, {table['kind']} in the start DCM")
        for axis, need in (("x", c.kind in ("CURVE", "MAP")), ("y", c.kind == "MAP")):
            if need and (not len(table[axis]) or np.any(np.diff(table[axis]) <= 0)):
                raise JobError(f"{name}: its {axis} axis points are missing or not rising")
        for axis, most in zip(("x", "y"), c.axis_points):
            if len(table[axis]) > most:
                raise JobError(f"{name}: {len(table[axis])} {axis} axis points, the A2L allows {most}; are x and y swapped?")
            if len(table[axis]) < most:
                self.notes.append(f"{name}: {len(table[axis])} {axis} axis points, the A2L has room for {most}; the panel refuses the table if the ECU uses more")
        if c.kind == "VAL_BLK" and c.count and table["values"].size != c.count:
            raise JobError(f"{name}: {table['values'].size} values, the A2L says {c.count}")
        # An ECU stores a limit of 0.3 as 0.30000001, and the panel exports it like that and then refuses it.
        close = 2 * float(np.finfo(FLOATS[c.data_type]).eps) if c.data_type in FLOATS else 0.0
        offset = 0.0 if c.conversion.c is None or c.conversion.c[2] else abs(float(c.conversion.phys(0.0)))  # 0 degC is stored as 273.15
        for limit in (c.lower, c.upper):
            table["values"] = np.where(np.abs(table["values"] - limit) <= close * (abs(limit) + offset), limit, table["values"])
            if c.data_type in INT_RANGE:  # 99.6 in the A2L for 99.609375, the highest raw value
                raw = c.conversion.raw(limit)
                past = table["values"] - limit if limit == c.upper else limit - table["values"]
                table["values"] = np.where((past > 0) & (np.abs(c.conversion.raw(table["values"]) - raw) < 0.5), limit, table["values"])
        lower, upper = max(c.lower, item.get("min", -np.inf)), min(c.upper, item.get("max", np.inf))
        if not lower < upper:
            raise JobError(f"{name}: min and max leave no room inside the A2L limits {c.lower:g} to {c.upper:g}")
        if np.any(table["values"] < lower) or np.any(table["values"] > upper):
            self.notes.append(f"{name}: the start value is outside {lower:g} to {upper:g}; where it is fitted, the fit starts at the limit")
        self.limits[name] = (lower, upper)
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", name):
            self.notes.append(f"{name}: the Calibration panel cannot read a DCM file with this name in it")

    def _files(self, patterns):
        patterns = [patterns] if isinstance(patterns, str) else patterns
        out = []
        for pattern in patterns:
            exact = self.dir / pattern  # a name may contain [ ]
            hits = [str(exact)] if exact.is_file() else sorted(glob.glob(os.path.join(glob.escape(str(self.dir)), pattern), recursive=True))
            if not hits:
                raise JobError(f"no recording matches {pattern}")
            own = self.out / "check"  # curves of an earlier check, found by a pattern such as **/*.csv
            hits = [h for h in hits if own not in Path(os.path.abspath(h)).parents or not (self.out / "fit.json").is_file()]
            out += [os.path.normpath(hit) for hit in hits]  # one spelling per file
        return sorted(set(out))

    def _recordings(self):
        files = self._files(self.j["recordings"])
        if not self.j.get("check"):
            count = max(1, round(0.2 * len(files)))
            pick = [Path(f).relative_to(self.dir).as_posix() if Path(f).is_relative_to(self.dir) else f
                    for f in sorted(random.sample(files, count))]
            raise JobError(f"check is missing. Pick the recordings to hold out and write them in the job; a random pick: {json.dumps(pick)}")
        self.check_files = self._files(self.j["check"])
        self.fit_files = [f for f in files if f not in self.check_files]
        if len(self.fit_files) < 2:
            raise JobError("needs at least two recordings to fit and one to check; a recording is never split between them")
        names = [Path(f).name for f in self.fit_files + self.check_files]
        if len(set(names)) != len(names):
            twice = next(n for n in names if names.count(n) > 1)
            raise JobError("two recordings have the same file name, rename one: " + ", ".join(f for f in self.fit_files + self.check_files if Path(f).name == twice))
        inputs = [self.path, self.model_path, self.dir / self.j["a2l"], *([self.dir / self.j["start"]] if self.j.get("start") else []),
                  *self.fit_files, *self.check_files]
        for f in inputs:
            if self.out in Path(f).resolve().parents or self.out in Path(os.path.abspath(f)).parents:
                raise JobError(f"out needs a folder of its own; {Path(f).name} lies in it")
        if self.out.exists() and any(self.out.iterdir()):
            try:
                owner = json.loads((self.out / "fit.json").read_text(encoding="utf-8")).get("job")
            except (OSError, ValueError, AttributeError):
                raise JobError(f"{self.out} has files of something else in it; give another out folder") from None
            if owner != self.name:
                raise JobError(f"{self.out} has the results of {owner}; give this job another out folder")
        self.hash, owner = {}, {}
        for f in self.fit_files + self.check_files:
            self.hash[f] = hashlib.sha256(Path(f).read_bytes()).hexdigest()
            if self.hash[f] in owner:
                raise JobError(f"{Path(f).name} and {Path(owner[self.hash[f]]).name} are the same recording")
            owner[self.hash[f]] = f

    def digest(self):
        """Changes when one of these changes: job, model and its helper files, A2L, start DCM, recordings."""
        h = hashlib.sha256()
        for f in [self.path, *helper_files(self.model_path), self.dir / self.j["a2l"],
                  *([self.dir / self.j["start"]] if self.j.get("start") else [])]:
            h.update(hashlib.sha256(Path(f).read_bytes()).digest())
        for files in (self.fit_files, self.check_files):
            h.update("".join(sorted(self.hash[f] for f in files)).encode() + b"|")
        return h.hexdigest()

    def load(self, files):
        """The parts of these recordings, notes about lost time, and the share of the time that could be used."""
        parts, notes, shares = [], [], []
        for f in files:
            more, share, note = load_recording(f, self.j)
            parts += more
            shares.append(share)
            notes += [note] if note else []
        return parts, notes, min(shares)

    def looks(self):
        """{hash of a held-out recording: the versions that were scored on it}"""
        path = self.out / "looks.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def with_values(self, values):
        """The start tables with the fitted ones replaced."""
        return {**self.tables, **{n: {**self.tables[n], "values": np.asarray(v, float)} for n, v in values.items()}}

    def start_vector(self, free):
        limits = [self.limits[n] for n, _ in free]
        lower, upper = np.array([a for a, _ in limits], float), np.array([b for _, b in limits], float)
        start = np.array([self.tables[n]["values"][i] for n, i in free], float)
        return np.clip(start, lower, upper), lower, upper

    def clear(self):
        """Removes the results of an earlier check, so that they are never taken for the current ones."""
        try:
            curves = json.loads((self.out / "result.json").read_text(encoding="utf-8"))["curves"]
        except (OSError, ValueError, KeyError, TypeError):
            curves = []
        for old in ("calibration.dcm", "calibration-rejected.dcm", "report.md", *(f"check/{Path(c).name}" for c in curves), "result.json"):
            (self.out / old).unlink(missing_ok=True)


def settle(batch, tables, free, p, lower, upper, helpers):
    """Moves the helper cells back towards their start values as far as the data does not care, and gives the weight of
    that pull. A cell and its neighbour that are only ever seen together would otherwise share the value arbitrarily."""
    old = np.array([tables[n]["values"][i] for n, i in free], float)
    size = np.maximum(np.maximum(np.abs(old), [0.1 * np.abs(tables[n]["values"]).mean() for n, _ in free]), 1e-3 * np.minimum(upper - lower, 1.0))
    pull = np.where([cell in helpers for cell in free], 1e-6 * batch.compared / size ** 2, 0.0)
    if pull.any():
        H, _, _ = batch.normal(tables, free, p, lower, upper)
        scale = np.sqrt(np.maximum(np.diag(H) + pull, 1e-300))
        change = np.linalg.lstsq((H + np.diag(pull)) / np.outer(scale, scale), pull * (np.clip(old, lower, upper) - p) / scale, rcond=1e-14)[0] / scale
        tries = np.clip(p + np.array([1, 0.5, 0.1])[:, None] * change, lower, upper)
        good = batch.errors(Cal(tables, free, tries)) <= batch.errors(Cal(tables, free, p[None])) * (1 + 1e-3)
        p = tries[good.argmax()] if good.any() else p
    return p, pull


def standard_errors(batch, tables, free, p, lower, upper, pull=0.0):
    """How well the data pins each value. Samples a second apart say almost the same thing, so counting samples would
    make every value look certain. The larger of two estimates: every recording, or every quarter of one, as one observation."""
    recordings = batch.owner[1]
    quarters = np.zeros((4 * recordings, len(free)))
    H, _, noise = batch.normal(tables, free, p, lower, upper, quarters)
    no_slope = np.diag(H) == 0
    # The pull only settles how a helper cell and the cells beside it share what they are seen together with: one up, the
    # others down. The start value of one such cell must not seem to pin a whole table, or a table and an offset.
    pull = np.broadcast_to(pull, len(free))
    for h in np.flatnonzero((pull > 0) & ~no_slope):
        near = [k for k, (name, index) in enumerate(free) if k != h and name == free[h][0] and not no_slope[k] and np.abs(np.subtract(index, free[h][1])).max(initial=0) <= 1]
        if near:
            root = np.sqrt(np.diag(H)[near])
            follow = -np.linalg.lstsq(H[np.ix_(near, near)] / np.outer(root, root), H[near, h] / root, rcond=1e-9)[0] / root  # when the helper cell goes up by 1
            if follow.sum() < 0 and H[h, h] + H[h, near] @ follow < 1e-4 * H[h, h]:
                H = H + np.diag(np.where(np.arange(len(free)) == h, pull, 0))
    scale = np.sqrt(np.maximum(np.diag(H), 1e-300))
    size, direction = np.linalg.eigh(H / np.outer(scale, scale))
    sure = size > 1e-9 * size.max()
    inverse = direction[:, sure] / size[sure] @ direction[:, sure].T
    spread = lambda blocks: np.sqrt((((blocks / scale) @ inverse) ** 2).sum(0) * len(blocks) / max(len(blocks) - 1, 1)) / scale
    sigma = np.maximum(spread(quarters), spread(quarters.reshape(recordings, 4, -1).sum(1)))
    # Where a single stretch pins a value there is nothing to compare it with: then at least the noise of its samples.
    sigma = np.maximum(sigma, np.sqrt(np.maximum(np.diag(inverse @ (noise / np.outer(scale, scale)) @ inverse), 0)) / scale)
    # A direction the data does not see at all, such as two values that only act as a sum, leaves its values free.
    # Judged in the values themselves too: a cell with little data moves with the rest, but is small in the scaled direction.
    free_to_move = (direction[:, ~sure] ** 2).sum(1) > 1e-3
    seen = ~no_slope & (np.abs(p) > 1e-6 * np.minimum(upper - lower, 1.0))
    if seen.any() and not sure.all():
        moves = np.where(np.abs(direction) > 1e-8, np.abs(direction), 0)[seen][:, ~sure] / (scale * np.abs(p))[seen, None]
        free_to_move[seen] |= (moves > 0.05 * np.maximum(moves.max(0), 1e-300)).any(1)
        # Beside a correction near 0, which moves by many times itself, that is little: how far until the first one is at a limit?
        way = np.where((np.abs(direction[:, ~sure]) > 1e-3) & ~no_slope[:, None], np.abs(direction[:, ~sure]), 0) / scale[:, None]
        with np.errstate(divide="ignore", over="ignore", invalid="ignore"):
            far = way * ((upper - lower)[:, None] / way).min(0)
        free_to_move[seen] |= (far > 0.05 * np.abs(p)[:, None])[seen].any(1)
    room = upper - lower
    if (~sure).sum() == 1:  # along the only such direction, one tight limit holds all the values that move with it
        way = np.where(free_to_move, direction[:, ~sure][:, 0] / scale, 0)
        with np.errstate(divide="ignore", invalid="ignore"):
            ends = np.sort(np.stack([(lower - p) / way, (upper - p) / way])[:, way != 0], 0)
        if ends.size:
            room = np.minimum(room, np.abs(way) * (ends[1].min() - ends[0].max()) + sigma)
    return np.where(free_to_move, room, sigma), no_slope


def coverage(batch, tables):
    """{table: (samples per cell, recordings per cell)} seen by the table lookups."""
    count = {}
    batch.errors(Cal(tables, count=count, owner=batch.owner))
    return {n: (c.sum(0), (c >= 1).sum(0)) for n, c in count.items()}


def free_cells(job, batch, tables, fitted=()):
    """The parameters to fit; the table cells left at their start value for want of data; and the ones of those that some
    samples depend on. They move during the fit, or their old value would bend the cells next to them.

    A cell that was `fitted` may have ended where the model limits its result. It has data all the same."""
    seen = coverage(batch, tables)
    recordings = min(MIN_CELL_RECORDINGS, batch.owner[1])
    cells = [(i["name"], c) for i in job.items if job.a2l[i["name"]].kind in ("CURVE", "MAP") for c in np.ndindex(job.tables[i["name"]]["values"].shape)]
    used = {}
    if cells:
        # Any change will do, so a large one: it cannot drown in rounding. Both ways, because the model may limit one.
        step = [0.01 * (b - a) * (1 if tables[n]["values"][i] < (a + b) / 2 else -1) for n, i in cells for a, b in [job.limits[n]]]
        count = np.maximum(batch.influence(tables, cells, step), batch.influence(tables, cells, [-h for h in step]))
        used = {cell: (np.inf, np.inf) if cell in fitted else (c.sum(), (c >= 1).sum()) for cell, c in zip(cells, count)}
    free, kept, helpers = [], {}, []
    for item in job.items:
        name = item["name"]
        shape = job.tables[name]["values"].shape
        for k, index in enumerate(np.ndindex(shape)):
            samples, files = (seen[name][0][k], seen[name][1][k]) if name in seen else (np.inf, np.inf)
            tabled = job.a2l[name].kind in ("CURVE", "MAP")
            if tabled:
                samples, files = min(samples, used[name, index][0]), min(files, used[name, index][1])
            if tabled and (samples < MIN_CELL_SAMPLES or files < recordings):
                kept.setdefault(name, []).append(list(index))
                if samples > 0:
                    helpers.append((name, index))
            else:
                free.append((name, index))
    return free, kept, helpers


_worker = {}


def _load_worker(job):
    _worker.update(job=job, model=load_model(job.model_path))
    _worker["parts"], _worker["notes"], _ = job.load(job.fit_files)


def reach(job, batch, values, kept):
    """The values with kept cells of a table moved, where that makes the error clearly smaller: a limit curve that starts
    too high has no effect in any cell, although the recordings reach the real limit. All of them together, or one end or
    a single cell, because the limit may be reached only there."""
    out = {n: v.copy() for n, v in values.items()}
    seen = coverage(batch, job.with_values(out))
    for name, cells in kept.items():
        cells = [tuple(c) for c in cells]
        if not cells or name not in seen:
            continue
        now, (lower, upper) = np.array([out[name][c] for c in cells]), job.limits[name]
        looked_up = np.array([seen[name][0][np.ravel_multi_index(c, out[name].shape)] >= MIN_CELL_SAMPLES for c in cells])
        if not looked_up.any():
            continue
        far = 20 * max(np.abs(now).max(), 1e-3)
        shifts = np.linspace(max(lower - now.max(), -far), min(upper - now.min(), far), 17)
        tries = np.concatenate([now[None], np.clip(np.concatenate([now * 2.0 ** (np.arange(-12, 13)[:, None] / 4), now + shifts[:, None]]), lower, upper)])
        single = out[name].ndim == 1  # of a map only whole ends: each cell would take minutes
        groups = {}
        for at in np.array(cells).T:
            for k in np.unique(at[looked_up]):
                for group in (at >= k, at <= k, *([at == k] if single else [])):
                    if not group[looked_up].all():
                        groups[group.tobytes()] = group
        wide = tries[1:][[*range(4, 25, 2), *range(25, 42, 2)] if single else [6, 8, 9, 10, 11, 13, 15, 17]]
        for group in groups.values():
            tries = np.concatenate([tries, np.where(group, wide, now)])
        k = batch.clearly_better(Cal(job.with_values(out), [(name, c) for c in cells], tries), True)
        if k is not None:
            for c, v in zip(cells, tries[k]):
                out[name][c] = v
    return out


def solve(job, batch, begin, log):
    """The fit from the start values `begin`, repeated while the values change which table cells have data."""
    old = lambda cells: np.array([job.tables[n]["values"][i] for n, i in cells], float)
    free, kept, helpers = free_cells(job, batch, job.with_values(begin))
    if not free:  # a limit curve alone, above everything recorded
        begin = reach(job, batch, begin, kept)
        free, kept, helpers = free_cells(job, batch, job.with_values(begin))
    if not free:
        return None
    last = 8  # limits can come into effect one after the other
    for attempt in range(last + 1):
        moving = free + helpers
        _, lower, upper = job.start_vector(moving)
        start = np.clip([begin[n][i] for n, i in moving], lower, upper)
        p, ended, idle, jumpy = search(batch, job.tables, moving, start, lower, upper, log)
        p, pull = settle(batch, job.tables, moving, p, lower, upper, set(helpers))
        values = {i["name"]: job.tables[i["name"]]["values"].copy() for i in job.items}
        for (name, index), v in zip(moving, p):
            values[name][index] = v
        # A table over something the model computes may now be reached at other places than with the start values.
        begin = reach(job, batch, values, {n: [c for c in cells if (n, tuple(c)) not in moving] for n, cells in kept.items()})
        now, kept, more = free_cells(job, batch, job.with_values(begin), free)
        # The kept cells get their start values back in the end. Where one has an effect then, it cannot be kept.
        back = {n: v.copy() for n, v in values.items()}
        for name, cells in kept.items():
            for index in map(tuple, cells):
                back[name][index] = job.tables[name]["values"][index]
        now += [cell for cell in free_cells(job, batch, job.with_values(back), free)[0] if cell not in now]
        gained = [cell for cell in now if cell not in free]
        lost = [cell for cell in free if cell not in now]
        free = [cell for cell in free if cell in now]
        if attempt == last or not (gained or lost or set(more) - set(moving)) or not (free or gained):
            free += [cell for cell in gained if cell in moving]  # fitted along with the others
            break
        free = free + gained
        helpers = [cell for cell in more if cell not in free]
    p, flat, beside = bounds(batch, job.tables, moving, p, lower, upper, np.clip(old(moving), lower, upper))
    for (name, index), v in zip(moving, p):
        values[name][index] = v
    mark = lambda mask: {cell for cell, yes in zip(moving, mask) if yes}
    return {"free": free, "moving": moving, "p": p, "pull": pull, "lower": lower, "upper": upper, "values": values, "flat": flat, "beside": beside, "no_effect": mark(idle),
            "jumps": mark(jumpy & ~flat), "ended": ended, "unstable": bool(gained or lost), "errors": batch.errors(Cal(job.with_values(values)), True)}


def bounds(batch, tables, free, p, lower, upper, old):
    """The values that the data only bounds, such as a table cell behind a limit: a quarter more or less changes nothing.
    One of those goes back to its start value where the data allows that. Also returns the masks of them, and how uncertain a
    value next to a limit is at least: the data may allow everything up to there."""
    size = quarter = 0.25 * np.maximum(np.abs(p), [0.1 * np.abs(tables[n]["values"]).mean() for n, _ in free])
    # Every output by itself: the errors of a poor one must not hide what a good one says.
    noise = batch.errors(Cal(tables, free, p[None]), True) / batch.counts[:, None]
    _, _, seen = batch.normal(tables, free, p, lower, upper)
    # A quarter of a value near 0 is nothing: at least what the slope says must show.
    shows = (9 * np.sqrt(np.divide(noise, seen, out=np.full(seen.shape, np.inf), where=seen > 0))).min(0)
    size = np.where(np.isfinite(shows), np.maximum(size, shows), size)
    tries = np.clip(np.concatenate([p[None], p + np.diag(size), p - np.diag(size)]), lower, upper)
    errors = batch.errors(Cal(tables, free, tries), True)
    slack = 9 * noise + 1e-9 * batch.compared
    moved = np.abs(tries[1:] - p).max(1).reshape(2, -1)
    room, whole, same = moved > 0.5 * quarter, moved > 0.999 * size, (errors[:, 1:] <= errors[:, :1] + slack).all(0).reshape(2, -1)
    flat = (room & whole & same).any(0) | (room.any(0) & same.all(0))  # a step cut short by a limit says nothing about the other side
    # Behind a limit the error hardly rises all the way to the end of the range. Errors that last for seconds say less than as
    # many separate ones, so there a larger rise can be chance.
    side, k = np.nonzero(whole & ~flat)
    if len(k):
        ends = np.repeat(p[None], len(k), 0)
        ends[np.arange(len(k)), k] = np.where(side == 0, upper[k], lower[k])
        rise = batch.errors(Cal(tables, free, ends), True) - errors[:, :1]
        flat[k[(rise <= slack * batch.lasting(Cal(tables, free, p[None]))[:, None]).all(0)]] = True
    beside = np.where(same & ~whole, moved / 2, 0).max(0)
    p, now = p.copy(), errors[:, :1]
    for k in np.flatnonzero(flat & (p != old)):
        q = p.copy()
        q[k] = old[k]
        error = batch.errors(Cal(tables, free, q[None]), True)
        if (error <= np.minimum(now, errors[:, :1] * (1 + 1e-3)) + slack).all():
            p, now = q, error
    return p, flat, beside


def other_starts(job, batch, best, begin, log):
    """The better of `best` and fits from other start values of what has no effect. A limit that starts too high is
    absorbed by the values under it: once they have taken its shape, no slope leads back."""
    clear = lambda new, now: new.sum() < 0.99 * now.sum() and (new < now * (1 - np.clip(50 / batch.counts[:, None], 1e-3, 0.2))).any()
    groups = {}
    for name, index in sorted(best["no_effect"]):
        if job.a2l[name].kind in ("VALUE", "VAL_BLK"):
            groups.setdefault(name, []).append(index)
    seen = coverage(batch, job.with_values(best["values"]))
    for item in job.items:  # a table that is looked up, but changes nothing
        name = item["name"]
        if job.a2l[name].kind in ("CURVE", "MAP") and name in seen:
            for k, index in enumerate(np.ndindex(begin[name].shape)):
                driven = seen[name][0][k] >= MIN_CELL_SAMPLES and ((name, index) not in best["moving"] or seen[name][1][k] >= MIN_CELL_RECORDINGS)
                if ((name, index) not in best["free"] or (name, index) in best["no_effect"]) and driven:
                    groups.setdefault(name, []).append(index)
    if groups and log:
        log(f"  trying other start values for {', '.join(groups)}, which {'have' if len(groups) > 1 else 'has'} no effect in some places; this can take most of the time")
    first, waiting, failed = begin, list(groups), []
    while waiting:
        name = waiting.pop(0)
        cells = groups[name]
        least, most = job.limits[name]
        whole = list(np.ndindex(first[name].shape))
        since = found_since(job, batch, first, best, {(name, index) for index in cells})
        ways = []
        # What has been found since can be wrong as well, such as a lower limit that took over the part of the upper one.
        for begin in [since] if since is first else [since, first]:
            others = other_values(batch, begin[name], cells, least, most)
            if job.a2l[name].kind in ("CURVE", "MAP") and len(cells) < len(whole):  # with the rest where it was, a single cell may lead nowhere
                others += other_values(batch, begin[name], whole, least, most)
            ways += [(words, begin, values) for words, values in others]
        for words, begin, values in ways:
            trial = {**{n: v.copy() for n, v in begin.items()}, name: values}
            if np.array_equal(trial[name], begin[name]):
                continue
            batch.jumpy = frozenset()
            try:
                short = trial
                for _ in range(3):  # a few steps, then whether another limit curve is in the way
                    free, kept, helpers = free_cells(job, batch, job.with_values(short))
                    moving = free + helpers
                    if moving:
                        _, lower, upper = job.start_vector(moving)
                        p, _ = fit(batch, job.with_values(short), moving, np.clip([short[n][i] for n, i in moving], lower, upper), lower, upper, most=6)
                        short = {n: v.copy() for n, v in short.items()}
                        for (n, i), v in zip(moving, p):
                            short[n][i] = v
                    moved = reach(job, batch, short, {n: [c for c in cells if (n, tuple(c)) not in moving] for n, cells in kept.items()})
                    if all(np.array_equal(moved[n], short[n]) for n in moved):
                        break
                    short = moved
                if not clear(batch.errors(Cal(job.with_values(short)), True), best["errors"]):
                    continue
                if log:
                    log(f"  {name} starts at {words}: that fits better")
                found = max((f for f in (solve(job, batch, trial, log), solve(job, batch, short, log)) if f), key=lambda f: -f["errors"].sum(), default=None)
            except JobError:  # no number with these start values
                continue
            if found and clear(found["errors"], best["errors"]):
                best = found
                waiting, failed = waiting + failed, []  # one limit may be the reason why another was not found
                if all((name, index) in best["free"] and (name, index) not in best["no_effect"] for index in cells):
                    break  # or else the others only settled better, or a part of it was found
        else:
            failed.append(name)
    return best


def other_values(batch, table, cells, least, most):
    """What to try for the `cells` of a table: [(words, the table with it)]."""
    now = np.array([table[index] for index in cells])
    ways = [(f"{factor:g} of its value", factor * now) for factor in (0.8, 0.6, 0.4, 0.25, 1.25, 1.6, 2.5)]
    far = max(abs(least), abs(most))
    near = min(far, 2 * float(np.nanmax(np.abs(batch.m))))  # the limits can be absurdly wide
    if np.abs(now).max() < 0.01 * far or np.abs(now).min() > 2 * near:  # switched off with 0 or a very high value: no share of it leads anywhere
        ways += [(f"{v:g}", np.full(len(cells), v)) for v in sorted({sign * share * scale for scale in {far, near} for share in (0.01, 0.03, 0.1, 0.2, 0.4, 0.7) for sign in (1, -1)}, key=abs)
                 if least <= v <= most]
    else:  # a limit in Nm says nothing about how high it is beside an output in W
        ways += [(f"{factor:g} of its value", factor * now) for factor in (0.15, 0.08, 0.04, 0.02)]
        if least < 0 < most:  # perhaps its sign is wrong
            ways += [(f"{v:g}", np.full(len(cells), v)) for v in -np.sign(now.sum()) * near * np.array([0.01, 0.03, 0.1, 0.2, 0.4, 0.7]) if least <= v <= most]
    out = []
    for words, values in ways:
        new = table.copy()
        for index, v in zip(cells, np.clip(values, least, most)):
            new[index] = v
        out.append((words, new))
    return out


def found_since(job, batch, begin, best, trying):
    """The start values, but what did nothing there and has been found since, such as the lower of two limits, stays found."""
    single = [(n, i) for n, i in best["free"] if (n, i) not in trying and job.a2l[n].kind in ("VALUE", "VAL_BLK") and (n, i) not in best["no_effect"]]
    if not single:
        return begin
    _, lower, upper = job.start_vector(single)
    off, _ = batch.jumps(job.with_values(begin), single, np.clip([begin[n][i] for n, i in single], lower, upper), lower, upper)
    if not off.any():
        return begin
    begin = {n: v.copy() for n, v in begin.items()}
    for (n, i), yes in zip(single, off):
        if yes:
            begin[n][i] = best["values"][n][i]
    return begin


def rounded_together(job, batch, values, free, integers, helpers):
    """Values stored as integers rounded one after the other, the one where it matters most first, while the others make up
    for it: a gain that ends at 1.22 instead of 1.229 needs another offset."""
    old = job.with_values(values)
    p, (_, lower, upper) = np.array([values[n][i] for n, i in free]), job.start_vector(free)
    whole = np.array([cell in integers for cell in free])
    store = lambda k, v: float(job.a2l[free[k][0]].stored(v, lower[k], upper[k]))
    H, _, _ = batch.normal(old, free, p, lower, upper)
    H = H + np.diag(1e-9 * np.diag(H) + 1e-300)
    step = np.zeros(len(p))
    for k in np.flatnonzero(whole):
        c = job.a2l[free[k][0]].conversion
        step[k] = abs(c.phys(c.raw(p[k]) + 1) - p[k])
    rest = np.ones(len(p), bool)
    for k in sorted(np.flatnonzero(whole), key=lambda k: -step[k] ** 2 * H[k, k]):
        rest[k] = False
        change = store(k, p[k]) - p[k]
        p[k] += change
        if rest.any():
            p[rest] = np.clip(p[rest] - np.linalg.lstsq(H[np.ix_(rest, rest)], H[rest, k] * change, rcond=1e-12)[0], lower[rest], upper[rest])
    now = {n: v.copy() for n, v in values.items()}
    for k, (n, i) in enumerate(free):
        now[n][i] = p[k] if (n, i) in helpers else store(k, p[k])
    return now


def nearby(job, batch, values, whole, beside):
    """The values with the integers moved by a raw step where the error is smaller."""
    for _ in range(5):
        now = np.array([values[n][i] for n, i in whole])
        other = np.array([[beside(values, n, i, by) for n, i in whole] for by in (-1, 1)])
        tries = np.concatenate([now[None], now + np.diag(other[0] - now), now + np.diag(other[1] - now)])
        errors = batch.errors(Cal(job.with_values(values), whole, tries))
        each = errors[1:].reshape(2, -1)
        best = np.where(each.min(0) < errors[0] * (1 - 1e-3), other[each.argmin(0), np.arange(len(whole))], now)
        both = np.stack([best, tries[errors.argmin()]])  # all of them, or only the one that helps most
        after = batch.errors(Cal(job.with_values(values), whole, both))
        if not after.min() < errors[0] * (1 - 1e-3):
            break
        for (n, i), v in zip(whole, both[after.argmin()]):
            values[n][i] = v
    return values


def rounded(job, batch, exact, free, helpers):
    """Values stored as integers: the raw value beside the nearest one, where the error is smaller. A counter that has to
    reach 15 is found anywhere above 14, and 14.3 would become 14. The `helpers`, table cells with too little data, move along
    as in the fit: at their old value they would bend the others. Also returns {cell: its raw step} and the cells that the
    model counts in whole steps."""
    whole = [(n, i) for n, i in free if job.a2l[n].data_type in INT_RANGE]
    values = {n: v.copy() for n, v in exact.items()}
    for n, i in free:
        values[n][i] = float(job.a2l[n].stored(values[n][i], *job.limits[n]))
    if not whole:
        return values, {}, set()
    moving, others = free + helpers, [cell for cell in free if cell not in whole] + helpers
    error = lambda v: float(batch.errors(Cal(job.with_values(v)))[0])

    def beside(values, n, i, by):
        c = job.a2l[n]
        return float(c.stored(c.conversion.phys(np.rint(c.conversion.raw(values[n][i])) + by), *job.limits[n]))

    def refitted(values):
        """The values that are not integers, fitted again beside the rounded ones."""
        if not others:
            return values
        p, lower, upper = np.array([values[n][i] for n, i in others]), *job.start_vector(others)[1:]
        try:
            p, _ = fit(batch, job.with_values(values), others, p, lower, upper, most=20)
        except JobError:
            return values
        new = {n: v.copy() for n, v in values.items()}
        for (n, i), v, low, high in zip(others, p, lower, upper):
            new[n][i] = v if (n, i) in helpers else float(job.a2l[n].stored(v, low, high))
        return new if error(new) < error(values) else values

    found = []
    for begin in (lambda: values, lambda: rounded_together(job, batch, exact, moving, set(whole), helpers)):
        try:
            values = {n: v.copy() for n, v in begin().items()}
        except (JobError, np.linalg.LinAlgError):
            continue
        for _ in range(3):
            before = [values[n][i] for n, i in whole]
            values = refitted(nearby(job, batch, values, whole, beside))
            if before == [values[n][i] for n, i in whole]:
                break
        found.append((error(values), values))
    values = min(found, key=lambda f: f[0])[1]
    now = np.array([values[n][i] for n, i in whole])
    step = np.array([max(abs(beside(values, n, i, by) - v) for by in (-1, 1)) for (n, i), v in zip(whole, now)])
    k, parts = np.arange(len(whole)), np.array([0.25, 0.5, 0.75, 1])
    effect = batch._effect(job.with_values(values), whole, now, np.tile(k, 8), np.outer(np.concatenate([parts, -parts]), step).ravel()).reshape(2, 4, -1)
    counted = ((effect.min(1) > 1e-9) & (effect.max(1) < 1.01 * effect.min(1))).any(0)
    return values, dict(zip(whole, step)), {cell for cell, yes in zip(whole, counted) if yes}


def _fit_part(args):
    """Fits on the fit recordings, less the ones of `leave_out`, and predicts those."""
    leave_out, talk = args
    job, model = _worker["job"], _worker["model"]
    use = [p for p in _worker["parts"] if p["file"] not in leave_out]
    batch = Batch(use, model, job.j)
    log = (lambda s: print(s, flush=True)) if talk else None
    begin = {i["name"]: job.tables[i["name"]]["values"] for i in job.items}
    best = solve(job, batch, begin, log)
    if best:
        best = other_starts(job, batch, best, begin, log)
    free = best["free"] if best else []
    values = best["values"] if best else begin
    if not free and not leave_out:
        raise JobError(f"no cell of the tables to fit changes an output in {MIN_CELL_SAMPLES} samples or more, from at least {MIN_CELL_RECORDINGS} recordings; a cell that only one recording reaches is not fitted")
    kept = {n: [list(i) for i in np.ndindex(v.shape) if (n, i) not in set(free)] for n, v in values.items()}
    exact, helpers = values, [cell for cell in best["moving"] if cell not in set(free)] if best else []
    values, raw_steps, counted = rounded(job, batch, exact, free, helpers)
    before, after = (float(np.sqrt(batch.errors(Cal(job.with_values(v)))[0] / batch.compared)) for v in (exact, values))
    for name, cells in kept.items():  # a kept cell stays exactly as it was
        for index in map(tuple, cells):
            values[name][index] = v = job.tables[name]["values"][index]
            if not leave_out and not job.a2l[name].widest[0] <= v <= job.a2l[name].widest[1]:
                raise JobError(f"{name}, cell {list(index)}: too little data to fit it, and its start value {v:g} is outside the A2L limits")
    if best:
        best["no_effect"] -= counted
        best["jumps"] |= counted
    tables = job.with_values(values)
    if leave_out:
        rest = Batch([q for q in _worker["parts"] if q["file"] in leave_out], model, job.j)
        return {"values": values, "predicted": rest.predict(Cal(tables)), "free": [cell for cell in free if cell not in best["no_effect"]]}
    predicted = batch.predict(Cal(tables))
    moving, lower, upper = best["moving"], best["lower"], best["upper"]
    batch.jumpy = frozenset(best["jumps"])
    sigma, idle = standard_errors(batch, job.tables, moving, best["p"], lower, upper, best["pull"])
    sigma = np.where(best["flat"], upper - lower, np.maximum(sigma, best["beside"]))
    twice = dict(zip(moving, 2 * sigma))
    return {"values": values, "exact": exact, "unstable": best["unstable"], "kept": kept, "sigma": dict(zip(moving, sigma)), "jumps": best["jumps"], "no_effect": best["no_effect"],
            "idle": {cell for cell, i in zip(moving, idle) if i}, "ended": best["ended"], "predicted": predicted, "coarse": (before, after) if raw_steps and after > 1.1 * before else None,
            "shift": {(n, i): abs(values[n][i] - exact[n][i]) if (n, i) not in raw_steps or abs(values[n][i] - exact[n][i]) > raw_steps[n, i] else 0 for n, i in free},
            "rounding": {(n, i): step if (n, i) in counted else max(0.5 * step, abs(values[n][i] - exact[n][i]) + twice.get((n, i), 0)) for (n, i), step in raw_steps.items()}}


# ───────────── scores ─────────────

def score(parts, predicted, compare, one_part=False):
    """Per output: mse, bias, worst error with its place in the recording's own time, share inside the tolerance.

    "no_number" counts the measured samples for which the model gave none; they are in no other figure."""
    out = {}
    for o, s in compare.items():
        measured = np.concatenate([p["m"][o] for p in parts])
        e = np.concatenate([predicted[p["name"]][o] for p in parts]) - measured
        where = np.concatenate([np.full(len(p["t"]), k) for k, p in enumerate(parts)])
        t = np.concatenate([p["t"] for p in parts])
        if not np.isfinite(measured).any():
            if one_part:
                out[o] = None
                continue
            raise JobError(f"no measured {o} in {', '.join(p['name'] for p in parts)}")
        ok, lost = np.isfinite(e), np.isfinite(measured) & ~np.isfinite(e)
        k = int(np.argmax(lost)) if lost.any() else int(np.argmax(np.where(ok, np.abs(e), -1)))
        good = e[ok] if ok.any() else np.array([np.inf])
        out[o] = {"mse": float(np.mean(good ** 2)), "bias": float(good.mean()), "worst": float(np.abs(good).max()),
                  "worst_in": parts[where[k]]["file"], "worst_at_s": float(t[k]), "samples": int(ok.sum()), "no_number": int(lost.sum()),
                  "inside": float((np.abs(good) <= s["tolerance"]).sum() / (ok | lost).sum())}
    return out


def overall(scores, compare):
    """One number: mean squared error in tolerances, every output counting the same."""
    return float(np.mean([scores[o]["mse"] / compare[o]["tolerance"] ** 2 for o in compare]))


def covered(parts, signal):
    """The values of an input while an output was measured."""
    return np.concatenate([p["u"][signal][p["covered"]] for p in parts])


def weak_ranges(parts, predicted, job):
    """Input ranges where the cross-validated error is above the tolerance, or where there is little data."""
    out = []
    for signal in job["signals"]:
        u = covered(parts, signal)
        low, high = u.min(), u.max()
        if not low < high:
            continue
        states = np.unique(u)
        if len(states) <= 20:  # a gear or a switch has nothing between its states
            low = high = states
        else:
            edges = np.linspace(low, high, 6)
            low, high = edges[:-1], edges[1:]
        k = np.searchsorted(low, u, "right") - 1
        for b in range(len(low)):
            share = float(np.mean(k == b))
            row = {"signal": signal, "from": float(low[b]), "to": float(high[b]), "share": share, "rmse": {}}
            if share > 0:
                for o, s in job["compare"].items():
                    e = np.concatenate([(predicted[p["name"]][o] - p["m"][o])[p["covered"]] for p in parts])[k == b]
                    e = e[np.isfinite(e)]
                    rmse = float(np.sqrt(np.mean(e ** 2))) if len(e) else 0.0
                    if rmse > s["tolerance"]:
                        row["rmse"][o] = rmse
            if row["rmse"] or share < 0.01:
                out.append(row)
    return out


# ───────────── the two commands ─────────────

def command_fit(args):
    job = Job(args.job)
    folds = min(FOLDS, len(job.fit_files))
    order = [Path(f).name for f in job.fit_files]
    random.Random(len(order)).shuffle(order)
    groups = [] if args.quick else [set(order[k::folds]) for k in range(folds)]
    print(f"{len(job.fit_files)} recordings to fit, {len(job.check_files)} held out (not used now): "
          + ", ".join(Path(f).name for f in job.check_files), flush=True)
    looks = job.looks()
    job.notes += [f"{Path(f).name} was held out and scored before, and is now used for the fit" for f in job.fit_files if job.hash[f] in looks]
    job.clear()
    digest = job.digest()
    tasks = [(set(), True)] + [(g, False) for g in groups]
    with ProcessPoolExecutor(min(len(tasks), os.cpu_count() or 1), initializer=_load_worker, initargs=(job,)) as pool:
        _load_worker(job)
        for note in _worker["notes"]:
            print(f"note: {note}", flush=True)
        whole, *parts = list(pool.map(_fit_part, tasks))
    if not whole["ended"]:
        job.notes.append(f"The search stopped after {MAX_ITERATIONS} steps while the error was still falling. "
                         "Start closer, or fix values that trade off against each other.")
    if whole["coarse"]:
        job.notes.append("Rounding to the integer steps of the ECU raises the error from {:.3g} to {:.3g} tolerances (rms). A finer conversion would help, not another model.".format(*whole["coarse"]))
    if whole["unstable"]:
        job.notes.append("Which table cells have enough data kept changing with the fitted values. Better start values help.")
    job.notes += _worker["notes"]
    for note in job.notes:
        if note not in _worker["notes"]:
            print(f"note: {note}")
    compare, all_parts = job.j["compare"], _worker["parts"]
    today = Batch(all_parts, _worker["model"], job.j).predict(Cal(job.tables))
    job._recordings()  # reads them again
    if job.digest() != digest:
        raise JobError("the job, the model, the A2L, the start DCM or a recording changed during the fit; run fit again")
    result = {"job": job.name, "digest": digest, "old_values": job.old_values, "fit_recordings": order, "quick": args.quick, "notes": job.notes,
              "check_recordings": [Path(f).name for f in job.check_files],
              "seconds": float(sum(len(p["t"]) for p in all_parts) * job.j["step_s"]),
              "today": score(all_parts, today, compare), "fit": score(all_parts, whole["predicted"], compare),
              "states": {s: seen.tolist() for s, how in job.j["signals"].items() if how.get("hold")
                         for seen in [np.unique(covered(all_parts, s))] if len(seen) <= 20 and np.all(seen == np.rint(seen))},
              "range": {s: [float(covered(all_parts, s).min()), float(covered(all_parts, s).max())]
                        for s in job.j["signals"]}, "values": {}}
    if parts:
        crossed = {k: v for part in parts for k, v in part["predicted"].items()}
        result["cross"] = score(all_parts, crossed, compare)
        result["weak_ranges"] = weak_ranges(all_parts, crossed, job.j)
    sigma = whole["sigma"]
    for item in job.items:
        name = item["name"]
        v, before = whole["values"][name], job.tables[name]["values"]
        lower, upper = job.limits[name]
        kept = {tuple(c) for c in whole["kept"].get(name, [])}
        moves = np.zeros(v.shape)
        flags = np.full(v.shape, "", dtype=object)
        # Beside its neighbours a cell of a curve near 0 is nothing special; the values of a block are independent.
        size = max(float(np.mean(np.abs(v))) if job.a2l[name].kind in ("CURVE", "MAP") else 0.0, 1e-300)
        ends = job.a2l[name].stored([lower, upper], lower, upper)
        for index in np.ndindex(v.shape):
            if index in kept:
                flags[index] = "kept"
                continue
            crossed_in = [p for p in parts if (name, index) in p["free"]]
            spread = [abs(p["values"][name][index] - v[index]) for p in crossed_in]
            moves[index] = min(max([2 * sigma[(name, index)] + whole["shift"][name, index], *spread]), upper - lower)
            if len(crossed_in) < len(parts):
                flags[index] = "not cross-checked"
            if moves[index] > min(UNSETTLED * max(abs(v[index]), 0.1 * size), 0.5 * (upper - lower)):
                flags[index] = "unsettled"
            moves[index] = min(max(moves[index], whole["rounding"].get((name, index), 0)), upper - lower)
            if (name, index) in whole["no_effect"]:
                flags[index] = "no effect"
            if (name, index) in whole["jumps"]:
                flags[index] = "not smooth"
            # An integer may only have been rounded there.
            reached = whole["exact"][name][index] if (name, index) in whole["rounding"] else v[index]
            if (name, index) not in whole["idle"] and any(abs(reached - end) <= 1e-9 * abs(end) for end in ([lower, upper] if (name, index) in whole["rounding"] else ends)):
                flags[index] = "at limit"
        result["values"][name] = {"start": before.tolist(), "value": v.tolist(), "plus_minus": moves.tolist(), "flag": flags.tolist()}
    job.out.mkdir(parents=True, exist_ok=True)
    (job.out / "fit.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    print_scores("today's values, fit recordings", result["today"], compare)
    print_scores("fitted, the same recordings", result["fit"], compare)
    if parts:
        print_scores("fitted, cross-validated (each recording predicted without it)", result["cross"], compare)
    for name, flags in flag_counts(result).items():
        print(f"{name}: " + ", ".join(f"{n} {flag}" for flag, n in flags.items()) + f" of {np.size(result['values'][name]['value'])}")
    print(f"wrote {job.out / 'fit.json'}")
    return 0


def flag_counts(result):
    """{characteristic: {flag: number of values}}, only the ones with flags."""
    out = {}
    for name, v in result["values"].items():
        for flag in np.asarray(v["flag"], object).ravel():
            if flag:
                counts = out.setdefault(name, {})
                counts[flag] = counts.get(flag, 0) + 1
    return out


def share_inside(share):
    """Never 100% while a sample is outside."""
    return "100%" if share == 1 else f"{min(100 * share, 99.9):.1f}%"


def print_scores(title, scores, compare):
    print(title)
    for o, s in scores.items():
        unit = compare[o]["unit"]
        if s["no_number"]:
            print(f"  {o:<20} NO RESULT for {s['no_number']} samples, first in {s['worst_in']} at {s['worst_at_s']:.10g} s")
            continue
        print(f"  {o:<20} mse {s['mse']:<10.4g} rmse {np.sqrt(s['mse']):<8.4g} worst {s['worst']:.4g} {unit} ({s['worst_in']} at {s['worst_at_s']:.10g} s)"
              f"  inside {compare[o]['tolerance']:g} {unit}: {share_inside(s['inside'])}")


def command_check(args):
    job = Job(args.job)
    try:
        result = json.loads((job.out / "fit.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise JobError(f"no fit in {job.out}; run fit first") from exc
    if result["digest"] != job.digest():
        raise JobError("the job, the model, the A2L, the start DCM or the recordings changed since the fit; run fit again")
    if result["quick"]:
        raise JobError("the last fit was --quick, without cross-validation; run fit without it first")
    parts, notes, share = job.load(job.check_files)
    if share < 0.5:
        raise JobError("too little of a held-out recording can be used for a fair score. " + "; ".join(notes))
    result["notes"] += notes
    compare = job.j["compare"]
    batch = Batch(parts, load_model(job.model_path), job.j)
    fitted = {n: v["value"] for n, v in result["values"].items()}
    before, now = batch.predict(Cal(job.tables)), batch.predict(Cal(job.with_values(fitted)))
    result["check_today"], result["check"] = score(parts, before, compare), score(parts, now, compare)
    job.clear()
    looks = job.looks()
    for f in job.check_files:
        seen = looks.setdefault(job.hash[f], [])
        if result["digest"] not in seen:
            seen.append(result["digest"])
    (job.out / "looks.json").write_text(json.dumps(looks, indent=1), encoding="utf-8")
    result["looks"] = max(len(looks[job.hash[f]]) for f in job.check_files)
    result["recordings"] = []
    for p in parts:
        outside = {s: float(np.mean((u < lo - 1e-6 * abs(lo)) | (u > hi + 1e-6 * abs(hi)))) for s, (lo, hi) in result["range"].items() for u in [covered([p], s)]}
        result["recordings"].append({"name": p["name"], "seconds": float(len(p["t"]) * job.j["step_s"]), "scores": score([p], now, compare, True),
                                     "outside": {s: v for s, v in outside.items() if v > 0}})
    result["new_states"] = {s: new.tolist() for s, seen in result["states"].items()
                            for new in [np.setdiff1d(covered(parts, s), seen)] if len(new)}
    failed = []
    if overall(result["check"], compare) >= overall(result["check_today"], compare):
        failed.append("the fitted values are not better than the start values on the held-out recordings")
    for o, s in compare.items():
        now_o = result["check"][o]
        if now_o["no_number"]:
            failed.append(f"the model gives no number for {o} in {now_o['no_number']} samples, first in {now_o['worst_in']} at {now_o['worst_at_s']:.10g} s")
        elif now_o["inside"] < 0.5:
            failed.append(f"{o} is inside its tolerance of {s['tolerance']:g} {s['unit']} only {100 * now_o['inside']:.1f}% of the time")
        if "max_error" in s and result["check"][o]["worst"] > s["max_error"]:
            failed.append(f"{o} is off by {result['check'][o]['worst']:.3g} {s['unit']} at worst, the limit is {s['max_error']:g}")
    result["failed"] = failed
    result["worse"] = [o for o in compare if result["check"][o]["mse"] > result["check_today"][o]["mse"]]
    name = "calibration-rejected.dcm" if failed else "calibration.dcm"
    comments = [f"Fitted to {len(result['fit_recordings'])} bench recordings with Plotune bench-calibration; see report.md"]
    comments += [f"REJECTED: {f}" for f in failed]
    items = [(job.a2l[n], {**job.tables[n], "values": v}) for n, v in fitted.items()]
    folder = job.out / "check"
    folder.mkdir(exist_ok=True)
    result["curves"] = []
    for p in parts:
        columns = {"time": p["t"], **{f"{k}.input" if k == "time" else k: v for k, v in p["u"].items()}}
        for o in compare:
            columns.update({f"{o}.measured": p["m"][o], f"{o}.fitted": now[p["name"]][o], f"{o}.start_values": before[p["name"]][o]})
        part = p["name"][len(p["file"]):].replace("#", "-part")
        curve = (p["file"][:-4] if p["file"].lower().endswith(".csv") else p["file"]) + part + ".csv"
        while (folder / curve).exists():
            curve = curve[:-4] + "_.csv"
        result["curves"].append(curve)
        np.savetxt(folder / curve, np.stack(list(columns.values()), 1), delimiter=",",
                   header=",".join('"' + c.replace('"', '""') + '"' if set(c) & set(',"') else c for c in columns), comments="", encoding="utf-8", fmt=["%.16g"] + ["%.7g"] * (len(columns) - 1))
    (job.out / "result.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    (job.out / "report.md").write_text(report(job, result, name), encoding="utf-8")
    write_dcm(job.out / name, items, job.epk, comments)
    print_scores("start values, held-out recordings", result["check_today"], compare)
    print_scores("fitted, held-out recordings", result["check"], compare)
    print(verdict(job, result))
    print(f"wrote {job.out / name} and {job.out / 'report.md'}")
    return 1 if failed else 0


# ───────────── the report ─────────────

def percent(share):
    return "<0.1%" if 0 < share < 0.001 else f"{100 * share:.1f}%"


def duration(seconds):
    return f"{seconds:.0f} s" if seconds < 600 else f"{seconds / 60:.0f} min" if seconds < 7200 else f"{seconds / 3600:.1f} h"


def verdict(job, r):
    compare = job.j["compare"]
    if r["failed"]:
        return "REJECTED: " + "; ".join(r["failed"]) + "."
    text = ["ACCEPTED: better than the start values on recordings the fit never used.",
            "Inside the tolerance: " + ", ".join(f"{o} {share_inside(r['check'][o]['inside'])}" for o in compare) + "."]
    if r["worse"]:
        text.append(f"WORSE than the start values: {', '.join(r['worse'])}.")
    if not r["old_values"]:
        text.append("The start values were given in the job, not read from the ECU's DCM file, so beating them proves little.")
    if not all("max_error" in s for s in compare.values()):
        text.append("Without a max_error for every output, the worst errors below were not judged.")
    return " ".join(text)


def report(job, r, dcm):
    compare = job.j["compare"]
    row = lambda *cells: "| " + " | ".join(str(c) for c in cells) + " |"
    lines = ["# Calibration report", "",
             "**{}**:{}".format(*verdict(job, r).split(":", 1)), "",
             f"Fitted to {len(r['fit_recordings'])} recordings ({duration(r['seconds'])}). Checked on {len(r['check_recordings'])} others. Values: `{dcm}`.", "",
             "## Errors", "", row("Output", "Values", "Recordings", "Mean squared error", "RMSE", "Mean error", "Worst", "Inside tolerance"), row(*["---"] * 8)]
    for o, s in compare.items():
        for values, which, key in (("start", "held out", "check_today"), ("**fitted**", "**held out**", "check"), ("fitted", "cross-validated", "cross"), ("fitted", "used in the fit", "fit")):
            e = r[key][o]
            if e["no_number"]:
                lines.append(row(o, values, which, f"no number for {e['no_number']} samples", *[""] * 4))
                continue
            lines.append(row(o, values, which, f"{e['mse']:.4g}", f"{np.sqrt(e['mse']):.4g} {s['unit']}", f"{e['bias']:+.3g}", f"{e['worst']:.4g}", f"{share_inside(e['inside'])} in ±{s['tolerance']:g}"))
    lines += ["", f"The held-out recordings have been scored for {r['looks']} version(s) of this work." + (" Each further look makes this number more optimistic; only new recordings bring back a fresh one." if r["looks"] > 1 else ""),
              "", "## Held-out recordings", "", row("Recording", "Length", *[f"{o} RMSE / worst (at)" for o in compare], "Outside the fitted range"), row(*["---"] * (len(compare) + 3))]
    for p in r["recordings"]:
        cells = ["not measured" if p["scores"][o] is None else "no number" if p["scores"][o]["no_number"] else f"{np.sqrt(p['scores'][o]['mse']):.3g} / {p['scores'][o]['worst']:.3g} ({p['scores'][o]['worst_at_s']:.10g} s)" for o in compare]
        lines.append(row(p["name"], duration(p['seconds']), *cells, ", ".join(f"{s} {percent(v)}" for s, v in p["outside"].items()) or "no"))
    lines += ["", "## Where not to rely on it", ""]
    weak = []
    words = {"kept": "less data than 20 samples right at this point, or only one recording, depends on it; start value kept. If it is a limit, other values may have taken over its part", "unsettled": "not settled: ± is more than a quarter of the value (for a cell of a curve or map near 0, of a tenth of the table's mean) or half of its limits, because recordings disagree, values trade off, the data only says at least or at most this, or the value is about 0", "at limit": "at its limit: the model may be missing something",
             "no effect": "no effect: no output reacts to this value where it stands, such as a limit that is never reached; other values may have taken over its part",
             "not smooth": "not smooth: the model switches or rounds with this value, here or somewhere on the way of the search, so it may have stopped at a wrong value and ± may be too small",
             "not cross-checked": "too little data once some recordings are left out, so it was not checked against other recordings, and the cross-validated error may come from its start value"}
    for name, c in flag_counts(r).items():
        size = np.asarray(r["values"][name]["flag"], object).size
        weak += [f"- `{name}`: {f'{n} of {size} cells ' if size > 1 else ''}{words[flag]}" for flag, n in c.items()]
    for w in r["weak_ranges"]:
        span = f"{w['signal']} {w['from']:.6g}" + (f" to {w['to']:.6g}" if w["to"] > w["from"] else "")
        if w["share"] < 0.01:
            weak.append(f"- {span}: " + (f"only {percent(w['share'])} of the data" if w["share"] else "no data"))
        weak += [f"- {span}: {o} cross-validated RMSE {e:.3g} {compare[o]['unit']}, above the tolerance of {compare[o]['tolerance']:g}" for o, e in w["rmse"].items()]
    weak += [f"- {s}: the held-out recordings have {', '.join(f'{v:.10g}' for v in new[:5])}{', …' if len(new) > 5 else ''}, which no recording of the fit has" for s, new in r["new_states"].items()]
    lines += weak or ["No weak spot found in the ranges the recordings cover."]
    lines += ["", "Outside the ranges below there is no data, and the values say nothing about it: "
              + ", ".join(f"{s} {a:.6g} to {b:.6g}" for s, (a, b) in r["range"].items()) + "."
              + "".join(f" Of {s} only {', '.join(f'{v:.10g}' for v in seen)} were recorded." for s, seen in r["states"].items() if 1 < len(seen) <= seen[-1] - seen[0]), ""]
    lines += [f"- {n}" for n in r["notes"]]
    lines += ["", "## Values", "", "± is how far the value moves when a part of the recordings is left out, or twice its standard error, whichever is larger. For a value stored as an integer it is at least half a raw step, and for one that makes up for the rounding of another at least that shift; rounding alone does not mark it as not settled.", ""]
    singles = [n for n, v in r["values"].items() if np.asarray(v["value"]).size == 1]
    if singles:
        lines += [row("Characteristic", "Start", "Fitted", "±", "Unit", ""), row(*["---"] * 6)]
        for n in singles:
            v = r["values"][n]
            lines.append(row(f"`{n}`", *(f"{np.ravel(v[key])[0]:{form}}" for key, form in (("start", ".6g"), ("value", ".6g"), ("plus_minus", ".2g"))), job.a2l[n].unit, np.ravel(v["flag"])[0]))
    mark = {"": "", "kept": " k", "unsettled": " ?", "at limit": " !", "not smooth": " ~", "no effect": " 0", "not cross-checked": " *"}
    for n, v in r["values"].items():
        value, flag, table = np.asarray(v["value"]), np.asarray(v["flag"], object), job.tables[n]
        if value.size == 1:
            continue
        lines += ["", f"### `{n}` {job.a2l[n].unit}", "", "k = kept, ? = not settled, ! = at its limit, ~ = not smooth, 0 = no effect, * = not cross-checked", ""]
        x = [f"{a:g}" for a in table["x"]] or list(range(value.shape[0]))
        if value.ndim == 1:
            lines += [row("", *x), row(*["---"] * (len(x) + 1)), row("start", *[f"{a:.5g}" for a in v["start"]]),
                      row("fitted", *[f"{a:.5g}{mark[f]}" for a, f in zip(value, flag)]), row("±", *["" if f == "kept" else f"{a:.2g}" for a, f in zip(v["plus_minus"], flag)])]
        else:
            lines += [row("y \\ x", *x), row(*["---"] * (len(x) + 1))]
            pm = np.asarray(v["plus_minus"])
            lines += [row(f"{y:g}", *[f"{value[i, j]:.5g}{mark[flag[i, j]]}" + (f" ±{pm[i, j]:.2g}" if flag[i, j] != "kept" else "") for i in range(value.shape[0])]) for j, y in enumerate(table["y"])]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    f = commands.add_parser("fit", help="fit and cross-validate; does not read the held-out recordings")
    f.add_argument("job")
    f.add_argument("--quick", action="store_true", help="skip cross-validation while you work on the model")
    c = commands.add_parser("check", help="score the held-out recordings, write the report and the DCM file")
    c.add_argument("job")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")  # a unit or a file name may not exist in the console's code page
    try:
        return command_fit(args) if args.command == "fit" else command_check(args)
    except (JobError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
    except Exception:  # exit code 1 means "rejected", so a crash must not end with it
        traceback.print_exc()
    return 2


if __name__ == "__main__":
    sys.exit(main())
