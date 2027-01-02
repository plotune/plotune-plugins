import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import numpy as np

from bench import gate
from flow import Duct, build, digest, field_bytes, solve
from verify import verify


class RevisionTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.spec = Duct(6, 4, 8, 12)
        self.item, _ = build(self.spec, self.root/"origin")
        self.report = verify(self.spec, self.item)

    def test_selective_invalidation(self):
        for i, (spec, step, field) in enumerate([
                (self.spec, True, "reuse"),
                (replace(self.spec, width=7), False, "cold"),
                (replace(self.spec, gradient=9), True, "cold"),
                (replace(self.spec, n=16), True, "cold")]):
            item, info = build(spec, self.root/str(i), self.item, "incremental")
            self.assertEqual((info["reused_step"], info["field"]), (step, field))
            verify(spec, item)

    def test_warm_and_incompatible(self):
        for i, (spec, used) in enumerate([
                (replace(self.spec, gradient=8.1), "seed"),
                (replace(self.spec, height=5), "cold"),
                (replace(self.spec, n=14), "cold")]):
            item, info = build(spec, self.root/str(i), self.item, "warm")
            self.assertEqual(info["field"], used)
            verify(spec, item)

    def test_damage_and_restart(self):
        self.item.field.write_bytes(b'x'*self.item.field.stat().st_size)
        self.item.step.unlink()
        for mode in ("warm", "incremental"):
            item, info = build(self.spec, self.root/mode, self.item, mode)
            self.assertFalse(info["reused_step"])
            self.assertEqual(info["field"], "cold")
            verify(self.spec, item)
        _, info = build(self.spec, self.root/"restart", None, "incremental")
        self.assertEqual(info["field"], "cold")

    def test_reject_stale_incomplete_and_late_edit(self):
        with self.assertRaises(ValueError):
            verify(replace(self.spec, width=5), self.item)
        with self.assertRaises(ValueError):
            gate([self.spec]*2, [self.item]*2, [self.report])
        self.item.field.write_bytes(b'changed')
        with self.assertRaises(ValueError):
            gate([self.spec]*2, [self.item]*2, [self.report]*2)

    def test_wrong_field_with_valid_hash(self):
        u = np.load(self.item.field)
        u[2, 2] *= 1.001
        data = field_bytes(u)
        self.item.field.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "wrong solution"):
            verify(self.spec, replace(self.item, field_hash=digest(data)))

    def test_wrong_step_with_valid_hash(self):
        item, _ = build(replace(self.spec, height=4.5), self.root/"other")
        with self.assertRaisesRegex(ValueError, "wrong envelope"):
            verify(self.spec, replace(self.item, step=item.step, step_hash=item.step_hash))

    def test_bad_seed_and_unconverged(self):
        with self.assertRaises(ValueError):
            solve(self.spec, np.full((13, 13), np.nan))
        with patch("flow.LIMIT", 1), self.assertRaisesRegex(ValueError, "no convergence"):
            solve(self.spec)

    def test_area_integrated_flow(self):
        # Fully developed rectangular duct series for width >= height.
        w, h = self.spec.width/1000, self.spec.height/1000
        odd = np.arange(1, 202, 2, dtype=float)
        correction = 1 - 192*h/(np.pi**5*w)*np.sum(
            np.tanh(odd*np.pi*w/(2*h))/odd**5)
        exact = self.spec.gradient*w*h**3/(12*0.001)*correction
        for i, n in enumerate((16, 32, 64)):
            u, _, _ = solve(replace(self.spec, n=n))
            error = abs(u.sum()*w*h/n**2/exact-1)
            if i:
                self.assertLess(error, 0.3*prior_error)
            if n == 32:
                self.assertLess(error, 0.005)
            prior_error = error

    def test_reject_superseded_review(self):
        changed = replace(self.spec, gradient=9)
        item, _ = build(changed, self.root/"new")
        with self.assertRaisesRegex(ValueError, "stale verification"):
            gate([changed, self.spec], [item, self.item], [self.report]*2)

    def test_pressure_change_sensitivity(self):
        original = Duct(6, 4, 8)
        item, _ = build(original, self.root/"base")
        verify(original, item)
        for i, gradient in enumerate((8.08, 9.6, 4, 0.8)):
            target = replace(original, gradient=gradient)
            warm, info = build(target, self.root/f"seed{i}", item, "warm")
            cold, _ = build(target, self.root/f"cold{i}", item, "full")
            self.assertEqual(info["field"], "seed")
            for artifact in (warm, cold):
                verify(target, artifact)
            u, v = np.load(warm.field), np.load(cold.field)
            self.assertLessEqual(np.max(abs(u-v))/np.max(v), 2e-8)
