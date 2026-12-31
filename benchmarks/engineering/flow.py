"""Steady, fully developed laminar water flow in a straight rectangular duct."""
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from math import isfinite
from time import perf_counter
from pathlib import Path

import cadquery as cq
import numpy as np

MU = 0.001  # Pa s
TOL = 1e-8  # maximum discrete residual relative to forcing
LIMIT = 20000
LENGTH = 80.0  # mm


def check(condition, message):
    if not condition:
        raise ValueError(message)


@dataclass(frozen=True)
class Duct:
    width: float  # mm
    height: float  # mm
    gradient: float  # positive pressure drop per metre in Pa/m
    n: int = 32  # grid intervals per side

    def __post_init__(self):
        check(all(isfinite(x) and x > 0 for x in
                  (self.width, self.height, self.gradient)), "invalid input")
        check(type(self.n) is int and self.n >= 4, "invalid grid")

    @property
    def geometry(self):
        return self.width, self.height, LENGTH

    @property
    def grid(self):
        return self.geometry, self.n


def digest(data):
    return sha256(data).hexdigest()


def field_bytes(u):
    stream = BytesIO()
    np.save(stream, u, allow_pickle=False)
    return stream.getvalue()


def geometry(spec, path):
    # 2 mm wall on every side. The subtractive tool clears both ends.
    w, h, length = spec.geometry
    block = cq.Workplane("XY").box(w+4, h+4, length)
    duct = block.cut(cq.Workplane("XY").box(w, h, length+2))
    cq.exporters.export(duct, str(path))


def solve(spec, initial=None):
    # -Laplacian(u) = gradient / viscosity, no slip on the perimeter.
    n = spec.n
    a, b = (1000*n/spec.width)**2, (1000*n/spec.height)**2
    force = spec.gradient / MU
    u = np.zeros((n+1, n+1))
    if initial is not None:
        check(initial.shape == u.shape and np.isfinite(initial).all(), "bad seed")
        u[1:-1, 1:-1] = initial[1:-1, 1:-1]
    center = u[1:-1, 1:-1]
    for iteration in range(LIMIT+1):
        residual = (force + a*(u[2:, 1:-1]+u[:-2, 1:-1])
                    + b*(u[1:-1, 2:]+u[1:-1, :-2]) - 2*(a+b)*center)
        error = float(np.abs(residual).max()/force)
        if error <= TOL:
            return u, iteration, error
        center += residual/(2*(a+b))
    raise ValueError("no convergence")


@dataclass(frozen=True)
class Artifact:
    spec: Duct
    step: Path
    field: Path
    step_hash: str
    field_hash: str


def build(spec, folder, previous=None, mode="full"):
    """One process, one fixed code/tool/configuration lifetime, verified prior only."""
    folder.mkdir(parents=True)
    step, field = folder/"duct.step", folder/"velocity.npy"
    same = previous and previous.spec.geometry == spec.geometry
    reuse = bool(mode == "incremental" and same and
                 previous.step.is_file() and digest(previous.step.read_bytes()) == previous.step_hash)
    if reuse:
        step.write_bytes(previous.step.read_bytes())
    else:
        geometry(spec, step)
    field_start = perf_counter()
    seed = None
    used = "cold"
    if previous and spec.grid == previous.spec.grid and (reuse or mode == "warm"):
        data = previous.field.read_bytes() if previous.field.is_file() else b""
        if data and digest(data) == previous.field_hash:
            if reuse and spec == previous.spec:
                used = "reuse"
                field.write_bytes(data)
            elif mode == "warm":
                seed = np.load(BytesIO(data), allow_pickle=False)
                used = "seed"
    iterations = residual = None
    if used != "reuse":
        u, iterations, residual = solve(spec, seed)
        field.write_bytes(field_bytes(u))
    item = Artifact(spec, step, field, digest(step.read_bytes()), digest(field.read_bytes()))
    return item, dict(reused_step=reuse, field=used, iterations=iterations,
                      residual=residual, field_s=perf_counter()-field_start, ready=perf_counter())
