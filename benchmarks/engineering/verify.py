"""Independent STEP inspection and sparse direct solution on the requested grid."""
from io import BytesIO
from time import perf_counter

import cadquery as cq
import numpy as np
from scipy.sparse import diags, kronsum
from scipy.sparse.linalg import spsolve

from flow import MU, TOL, check, digest


def verify(expected, item):
    start = perf_counter()
    check(item.spec == expected, "stale revision")
    data = item.field.read_bytes()
    check(digest(data) == item.field_hash and
          digest(item.step.read_bytes()) == item.step_hash, "damaged input")
    solids = cq.importers.importStep(str(item.step)).solids().vals()
    check(len(solids) == 1 and solids[0].isValid(), "invalid STEP")
    s = solids[0]
    w, h, length = expected.geometry
    box = s.BoundingBox()
    check(np.allclose([box.xlen, box.ylen, box.zlen], [w+4, h+4, length],
                      atol=1e-6, rtol=0), "wrong envelope")
    # Compare material in both directions with an independently built solid.
    outer = cq.Solid.makeBox(w+4, h+4, length, (-w/2-2, -h/2-2, -length/2))
    inner = cq.Solid.makeBox(w, h, length, (-w/2, -h/2, -length/2))
    ref = outer.cut(inner)
    check(abs(s.Volume()-((w+4)*(h+4)-w*h)*length) < 1e-6 and
          abs(s.cut(ref).Volume()) < 1e-6 and abs(ref.cut(s).Volume()) < 1e-6,
          "wrong duct geometry")
    u = np.load(BytesIO(data), allow_pickle=False)
    n = expected.n
    check(u.shape == (n+1, n+1) and np.isfinite(u).all() and
          not u[[0, -1], :].any() and not u[:, [0, -1]].any(), "invalid boundary")
    lap = diags([-1., 2., -1.], [-1, 0, 1], shape=(n-1, n-1))
    matrix = kronsum(lap*(1000*n/h)**2, lap*(1000*n/w)**2, format="csr")
    rhs = np.full((n-1)**2, expected.gradient/MU)
    exact = spsolve(matrix, rhs)
    actual = u[1:-1, 1:-1].ravel()
    residual = float(np.max(abs(matrix@actual-rhs))/rhs[0])
    error = float(np.max(abs(actual-exact))/np.max(exact))
    check(residual <= TOL+1e-12 and error <= 2*TOL, "wrong solution")
    check(digest(item.step.read_bytes()) == item.step_hash and
          digest(item.field.read_bytes()) == item.field_hash, "changed during check")
    return dict(start=start, finish=perf_counter(), error=error, residual=residual,
                flow_m3_s=float(actual.sum()*w*h*1e-6/n**2),
                identity=(expected, item.step_hash, item.field_hash))
