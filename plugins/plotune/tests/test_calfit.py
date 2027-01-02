"""Tests of skills/bench-calibration/scripts/calfit.py on made-up data. Needs numpy.

Run: python -m unittest discover -s plugins/plotune/tests
"""
import contextlib
import io
import json
import re
import sys
import tempfile
import time
import types
import unittest
import unittest.mock
from pathlib import Path

try:
    import numpy as np
except ImportError as exc:
    raise unittest.SkipTest("numpy is not installed") from exc

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/bench-calibration/scripts"))
import calfit  # noqa: E402


A2L = '''ASAP2_VERSION 1 71
/begin PROJECT P "a // not a comment, READ_ONLY"
/begin MODULE M ""
  /begin MOD_PAR "" EPK "SW_1" /end MOD_PAR
  /* /begin CHARACTERISTIC Hidden "" VALUE 0 RL_F 0 CM_ID 0 1 /end CHARACTERISTIC */
  /begin COMPU_METHOD CM_ID "" IDENTICAL "%6.2" "K" /end COMPU_METHOD
  /begin COMPU_METHOD CM_LIN "" LINEAR "%6.2" "Nm" COEFFS_LINEAR 0.5 -40 /end COMPU_METHOD
  /begin COMPU_METHOD CM_RAT "" RAT_FUNC "%6.2" "Ohm" COEFFS 0 1000 0 0 0 1 /end COMPU_METHOD
  /begin COMPU_METHOD CM_TAB "" TAB_VERB "%6.2" "" COMPU_TAB_REF T /end COMPU_METHOD
  /begin RECORD_LAYOUT RL_F FNC_VALUES 1 FLOAT32_IEEE COLUMN_DIR DIRECT /end RECORD_LAYOUT
  /begin RECORD_LAYOUT RL_B FNC_VALUES 1 UBYTE COLUMN_DIR DIRECT /end RECORD_LAYOUT
  /begin RECORD_LAYOUT RL_W FNC_VALUES 1 UWORD COLUMN_DIR DIRECT /end RECORD_LAYOUT
  /begin CHARACTERISTIC C_MAP "the READ_ONLY word in a text" MAP 0x10 RL_F 0 CM_ID -100 400 /end CHARACTERISTIC
  /begin CHARACTERISTIC C_CURVE "" CURVE 0x10 RL_F 0 CM_ID -100 400 /end CHARACTERISTIC
  /begin CHARACTERISTIC C_BYTE "" VALUE 0x10 RL_B 0 CM_LIN 0.2 60.3 /end CHARACTERISTIC
  /begin CHARACTERISTIC C_R "" VALUE 0x10 RL_W 0 CM_RAT 0 1 /end CHARACTERISTIC
  /begin CHARACTERISTIC C_C "" VALUE 0x10 RL_F 0 CM_ID 1 1000000 /end CHARACTERISTIC
  /begin CHARACTERISTIC C_TAB "" VALUE 0x10 RL_B 0 CM_TAB 0 3 /end CHARACTERISTIC
  /begin CHARACTERISTIC C_LOCKED "" VALUE 0x10 RL_F 0 CM_ID 0 3 READ_ONLY /end CHARACTERISTIC
/end MODULE
/end PROJECT
'''
X, Y = [0.0, 10.0, 20.0, 30.0], [0.0, 1.0, 2.0]
MAP_MODEL = 'def predict(u, cal):\n    return {"z": cal.map("C_MAP", u["x"], u["y"])}\n'
HEAT_MODEL = '''def start(u, measured, cal):
    return {"t": measured["t"]}
def step(u, x, cal, dt):
    return {"t": x["t"] + dt * (cal["C_R"] * u["i"] ** 2 - 5 * (x["t"] - 20)) / cal["C_C"]}, x
'''


def truth(x, y):
    return 3 * x + 20 * y - 5


class CalfitTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / "ecu.a2l").write_text(A2L, encoding="utf-8")
        self.random = np.random.default_rng(1)

    def csv(self, name, **columns):
        np.savetxt(self.dir / name, np.stack(list(columns.values()), 1), delimiter=",", header=",".join(columns), comments="", fmt="%.9g")

    def job(self, model, **extra):
        (self.dir / "model.py").write_text(model, encoding="utf-8")
        job = {"a2l": "ecu.a2l", "model": "model.py", "recordings": "r*.csv", **extra}
        (self.dir / "job.json").write_text(json.dumps(job), encoding="utf-8")
        return self.dir / "job.json"

    def run_tool(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = calfit.main([str(a) for a in args])
        return code, out.getvalue() + err.getvalue()

    def map_job(self, start=0, noise=0.1, high=20, **extra):
        for k in range(5):
            x, y = self.random.uniform(0, high, 400), self.random.uniform(0, 2, 400)
            self.csv(f"r{k}.csv", time=np.arange(400.0), x=x, y=y, z=truth(x, y) + self.random.normal(0, noise, 400))
        return self.job(MAP_MODEL, step_s=1.0, signals={"x": "x", "y": "y"}, check="r4.csv",
                        compare={"z": {"channel": "z", "tolerance": 1, "unit": "K"}},
                        fit=[{"name": "C_MAP", "x": X, "y": Y, "start": start}], **extra)

    # A2L and DCM

    def test_a2l_reads_what_a_fit_needs(self):
        found, epk = calfit.read_a2l(self.dir / "ecu.a2l")
        self.assertEqual(epk, "SW_1")
        self.assertNotIn("Hidden", found)
        self.assertIsNone(found["C_MAP"].why_not())
        self.assertIn("TAB_VERB", found["C_TAB"].why_not())
        self.assertIn("READ_ONLY", found["C_LOCKED"].why_not())
        self.assertEqual((found["C_BYTE"].unit, found["C_BYTE"].data_type), ("Nm", "UBYTE"))

    def test_values_are_rounded_to_what_the_ecu_stores_inside_the_limits(self):
        found, _ = calfit.read_a2l(self.dir / "ecu.a2l")
        byte = found["C_BYTE"]  # 0.5 Nm steps from -40
        self.assertEqual(byte.stored([10.3, 0.0, 99.0], byte.lower, byte.upper).tolist(), [10.5, 0.5, 60.0])
        self.assertEqual(found["C_R"].stored([0.0123456], 0, 1).tolist(), [0.012])
        self.assertEqual(found["C_C"].stored([1.1], 1, 2).tolist(), [1.1])

    def test_dcm_round_trip_keeps_the_orientation_of_a_map(self):
        found, epk = calfit.read_a2l(self.dir / "ecu.a2l")
        z = np.array([[truth(x, y) for y in Y] for x in X])
        calfit.write_dcm(self.dir / "a.dcm", [(found["C_MAP"], {"values": z, "x": X, "y": Y}),
                                              (found["C_R"], {"values": np.array([0.5]), "x": [], "y": []})], epk, ["note"])
        back = calfit.read_dcm(self.dir / "a.dcm")
        np.testing.assert_allclose(back["C_MAP"]["values"], z)
        self.assertEqual((back["C_MAP"]["x"], back["C_MAP"]["y"]), (X, Y))
        text = (self.dir / "a.dcm").read_text(encoding="utf-8")
        self.assertIn('KENNFELD C_MAP 4 3', text)
        self.assertIn("ST/Y 1\n  WERT 15 45 75 105\n", text)  # along x for one y
        self.assertIn('EPK "SW_1"', text)

    def test_a_broken_dcm_is_refused(self):
        (self.dir / "a.dcm").write_text("KONSERVIERUNG_FORMAT 2.0\nKENNLINIE A 3\nST/X 1 2 3\nWERT 1 2\nEND\n", encoding="utf-8")
        with self.assertRaisesRegex(calfit.JobError, "2 values"):
            calfit.read_dcm(self.dir / "a.dcm")

    def test_a_dcm_with_a_missing_end_or_shifted_rows_is_refused(self):
        for body, message in (("FESTWERT A\nWERT 1\nFESTWERT B\nWERT 2\nEND", "no END"), ("FESTWERT A\nWERT 1", "no END"),
                              ("KENNFELD A 2 2\nST/X 1 2\nST/Y 1\nWERT 1 2 3\nST/Y 2\nWERT 4\nEND", "the row before"),
                              ("FESTWERT A\nWERT 1,5\nEND", "1,5"), ("KENNLINIE A\nST/X 1 2\nWERT 1 2\nEND", "size")):
            with self.subTest(message=message):
                (self.dir / "a.dcm").write_text("KONSERVIERUNG_FORMAT 2.0\n" + body + "\n", encoding="utf-8")
                with self.assertRaisesRegex(calfit.JobError, message):
                    calfit.read_dcm(self.dir / "a.dcm")

    def test_a_matrix_block_can_be_read(self):
        (self.dir / "a.dcm").write_text("KONSERVIERUNG_FORMAT 2.0\nFESTWERTEBLOCK B 3 @2\nWERT 1 2 3\nWERT 4 5 6\nEND\n", encoding="utf-8")
        self.assertEqual(calfit.read_dcm(self.dir / "a.dcm")["B"]["values"].size, 6)

    def test_a2l_oddities_that_do_not_matter_are_passed_over(self):
        text = A2L.replace('"Ohm" COEFFS 0 1000 0 0 0 1', '"Ohm"').replace("CM_LIN 0.2 60.3", "CM_LIN 0x0 0x3C/* max */").replace("RL_F 0 CM_ID 1 1000000", "RL_F 0 CM_GONE 1 1000000")
        second = text[text.index("/begin MODULE"):text.index("/end PROJECT")].replace("0x3C", "7")
        (self.dir / "ecu.a2l").write_text(text.replace("/end PROJECT", second + "/end PROJECT"), encoding="utf-8")
        found, _ = calfit.read_a2l(self.dir / "ecu.a2l")
        self.assertEqual((found["C_BYTE"].lower, found["C_BYTE"].upper), (0, 60))
        self.assertIn("coefficients", found["C_R"].why_not())
        self.assertIn("not in the A2L", found["C_C"].why_not())

    # Fitting

    def test_a_map_is_fitted_and_cells_without_data_are_kept(self):
        job = self.map_job(start=7)
        self.assertEqual(self.run_tool("fit", job), (0, unittest.mock.ANY))
        code, text = self.run_tool("check", job)
        self.assertEqual(code, 0, text)
        out = self.dir / "calibration"
        fitted = calfit.read_dcm(out / "calibration.dcm")["C_MAP"]["values"]
        want = np.array([[truth(x, y) for y in Y] for x in X])
        np.testing.assert_allclose(fitted[:3], want[:3], atol=0.2)
        self.assertEqual(fitted[3].tolist(), [7, 7, 7])  # no recording went above x = 20
        report = (out / "report.md").read_text(encoding="utf-8")
        self.assertIn("`C_MAP`: the engineer must check 3 of 12 values, 3 of them kept their start value", report)
        self.assertIn("**ACCEPTED**", report)
        self.assertIn("proves little", report)  # the start values are made up in the job
        self.assertTrue((out / "check/r4.csv").exists())

    def heat_job(self, signal="i", hole=False, capacity=20000):
        for k in range(4):
            current = np.repeat(self.random.uniform(0, 100, 12), 100)
            t = [30.0]
            for i in current[:-1]:
                t.append(t[-1] + (0.05 * i ** 2 - 5 * (t[-1] - 20)) / 3000)
            keep = np.ones(1200, bool)
            keep[500:900] = not hole
            self.csv(f"r{k}.csv", time=np.arange(1200.0)[keep], i=current[keep], t=(np.array(t) + self.random.normal(0, 0.05, 1200))[keep])
        return self.job(HEAT_MODEL, step_s=1.0, signals={"i": signal}, check="r3.csv", compare={"t": {"channel": "t", "tolerance": 1}},
                        fit=[{"name": "C_R", "start": 0.2}, {"name": "C_C", "start": capacity}])

    def assert_heat_values(self):
        values = self.result()["values"]
        self.assertAlmostEqual(values["C_R"]["value"][0], 0.05, delta=0.001)
        self.assertAlmostEqual(values["C_C"]["value"][0], 3000, delta=60)
        self.assertEqual(values["C_C"]["flag"], [""])

    def test_a_model_without_its_functions_is_refused(self):
        job = self.map_job()
        (self.dir / "model.py").write_text("def start(u, measured, cal):\n    return {}\n", encoding="utf-8")
        code, out = self.run_tool("fit", job)
        self.assertEqual(code, 2, out)
        self.assertIn("needs predict(u, cal), or start", out)

    def test_every_sample_counts_without_a_memory(self):
        """Also the first one, and the ones before another output was measured."""
        for k in range(5):
            x, t = self.random.uniform(0, 30, 400), np.arange(400.0)
            z = 3 * x + self.random.normal(0, 0.1, 400)
            z[[0, 50]] += 500 * (k == 4)
            self.csv(f"r{k}.csv", time=t, x=x, z=z, w=np.where(t < 200, np.nan, 2 * x))
        job = self.job('def predict(u, cal):\n    return {"z": cal["C_C"] * u["x"], "w": 2 * u["x"]}\n', step_s=1.0, signals={"x": "x"}, check="r4.csv",
                       compare={"z": {"channel": "z", "tolerance": 1, "max_error": 10}, "w": {"channel": "w", "tolerance": 1}}, fit=[{"name": "C_C", "start": 2}])
        self.assertEqual(self.run_tool("fit", job)[0], 0)
        code, out = self.run_tool("check", job)
        self.assertEqual(code, 1, out)
        measured = calfit.load_recording(self.dir / "r4.csv", json.loads(job.read_text()) | {"signals": {"x": {"channel": "x"}}}, False)[0][0]["m"]
        self.assertEqual([int(np.isfinite(measured[o]).sum()) for o in ("z", "w")], [400, 200])

    def test_a_short_stretch_counts_without_a_memory(self):
        for k in range(5):
            t = np.concatenate([np.arange(300.0), np.arange(310.0, 319.0), np.arange(329.0, 700.0)])
            x = self.random.uniform(0, 30, len(t))
            self.csv(f"r{k}.csv", time=t, x=x, z=3 * x + 500 * ((k == 4) & (t > 305) & (t < 325)))
        job = self.job('def predict(u, cal):\n    return {"z": cal["C_C"] * u["x"]}\n', step_s=1.0, signals={"x": "x"}, check="r4.csv",
                       compare={"z": {"channel": "z", "tolerance": 1, "max_error": 10}}, fit=[{"name": "C_C", "start": 2}])
        self.assertEqual(self.run_tool("fit", job)[0], 0)
        self.assertEqual(self.run_tool("check", job)[0], 1)

    def test_a_slow_drift_does_not_hide_in_the_pauses(self):
        for pause in (0, 20):
            for k in range(5):
                n = np.arange(800)
                x = self.random.uniform(10, 30, 800)
                drift = np.repeat([80, 80, -80, -80], 200)
                self.csv(f"r{k}.csv", time=n + (n // 20 * 10.0 if pause else 0), x=x, z=3 * x + drift + self.random.normal(0, 0.1, 800))
            job = self.job('def predict(u, cal):\n    return {"z": cal["C_C"] * u["x"]}\n', step_s=1.0, signals={"x": "x"}, check="r4.csv",
                           compare={"z": {"channel": "z", "tolerance": 100}}, fit=[{"name": "C_C", "start": 2}])
            self.assertEqual(self.run_tool("fit", job)[0], 0)
            self.assertEqual(self.result()["values"]["C_C"]["flag"], ["check"], pause)

    def test_a_model_with_and_without_a_memory_is_refused(self):
        job = self.map_job()
        with (self.dir / "model.py").open("a", encoding="utf-8") as f:
            f.write("\ndef start(u, measured, cal):\n    return {}\n")
        code, out = self.run_tool("fit", job)
        self.assertEqual(code, 2, out)
        self.assertIn("has predict and also start or step", out)

    def test_cells_that_kept_a_high_start_value_do_not_hide_an_unsure_small_one(self):
        for k in range(5):
            x = self.random.uniform(0, 13, 60)
            self.csv(f"r{k}.csv", time=np.arange(60.0), x=x, z=np.interp(x, X, [2, 2, 2, 2]) + self.random.normal(0, 8, 60))
        job = self.job('def predict(u, cal):\n    return {"z": cal.curve("C_CURVE", u["x"])}\n', step_s=1.0, signals={"x": "x"}, check="r4.csv",
                       compare={"z": {"channel": "z", "tolerance": 20}}, fit=[{"name": "C_CURVE", "x": X, "start": [5, 5, 190, 190]}])
        code, out = self.run_tool("fit", job)
        self.assertEqual(code, 0, out)
        v = self.result()["values"]["C_CURVE"]
        self.assertEqual(v["flag"], ["check", "check", "start value", "start value"])

    def test_one_averaged_row_per_operating_point_is_too_little(self):
        x, y = (a.ravel() for a in np.meshgrid(X, Y))
        for k in range(5):
            self.csv(f"r{k}.csv", time=np.arange(12.0), x=x, y=y, z=truth(x, y) + k)
        code, out = self.run_tool("fit", self.job(MAP_MODEL, step_s=1.0, signals={"x": "x", "y": "y"}, check="r4.csv", compare={"z": {"channel": "z", "tolerance": 1}},
                                                  fit=[{"name": "C_MAP", "x": X, "y": Y, "start": 0}]))
        self.assertEqual(code, 2)
        self.assertIn("20 samples or more", out)

    def charge_job(self, last_input=601):
        """A state of charge that is measured only before and after a run; the real one has a load that the model lacks."""
        for k in range(6):
            t, i = np.arange(601.0), np.repeat(self.random.uniform(10, 50, 61), 10)[:601]
            s = 90 - np.cumsum(np.append(0, 0.002 * i[:-1] + 0.025))
            self.csv(f"r{k}.csv", time=t, i=np.where(t <= last_input, i, np.nan), v=3 + 0.01 * i + self.random.normal(0, 0.001, 601), s=np.where(t % 600 == 0, s, np.nan))
        return self.job('def start(u, measured, cal):\n    return {"s": measured["s"]}\ndef step(u, x, cal, dt):\n'
                        '    return {"s": x["s"] - 0.002 * u["i"] * dt}, {"s": x["s"], "v": 3 + cal["C_R"] * u["i"]}\n', step_s=1.0, signals={"i": "i"}, check="r5.csv",
                        compare={"s": {"channel": "s", "tolerance": 1}, "v": {"channel": "v", "tolerance": 0.1}}, fit=[{"name": "C_R", "start": 0.02}])

    def test_the_sample_the_model_starts_from_is_not_scored(self):
        job = self.charge_job()
        self.assertEqual(self.run_tool("fit", job)[0], 0)
        code, out = self.run_tool("check", job)
        self.assertEqual(code, 1, out)
        self.assertIn("s is inside its tolerance of 1  only 0.0% of the time", out)

    def test_an_output_measured_only_at_the_start_is_not_called_right(self):
        code, out = self.run_tool("fit", self.charge_job(last_input=580))
        self.assertEqual(code, 2, out)
        self.assertIn("no measured s after the first sample", out)

    def test_a_value_that_depends_on_where_the_search_starts_is_marked(self):
        def make(k):
            x = self.random.uniform(0, 30, 400)
            return dict(time=np.arange(400.0), x=x, n=x, z=6 * x + self.random.normal(0, 0.1, 400))
        v = self.limit_job('{"z": cal["C_C"] * cal["C_LIMIT"] * u["x"]}', make, [{"name": "C_C", "start": 2}, {"name": "C_LIMIT", "start": 2}], {"z": {"channel": "z", "tolerance": 1}})
        self.assertEqual((v["C_C"]["flag"], v["C_LIMIT"]["flag"]), (["check"], ["check"]))

    def test_values_of_very_different_size_are_fitted_together(self):
        """A resistance of 0.05 and a heat capacity of 3000: the capacity did not move before the matrix was scaled."""
        code, text = self.run_tool("fit", self.heat_job())
        self.assertEqual(code, 0, text)
        self.assert_heat_values()

    def test_absurdly_wide_limits_do_not_matter(self):
        text = (self.dir / "ecu.a2l").read_text(encoding="utf-8")
        for limits in ("0 1e12", "0 3.4e38"):
            with self.subTest(limits=limits):
                (self.dir / "ecu.a2l").write_text(text.replace("CM_ID 1 1000000", f"CM_ID {limits}"), encoding="utf-8")
                self.run_tool("fit", self.heat_job())
                self.assert_heat_values()

    def test_a_hole_splits_the_recording_also_when_the_input_is_held(self):
        self.run_tool("fit", self.heat_job(signal={"channel": "i", "hold": True}, hole=True))
        self.assert_heat_values()

    def test_two_values_that_only_act_as_a_sum_are_not_settled(self):
        self.map_job()
        job = self.job('def predict(u, cal):\n    return {"z": cal["C_C"] * u["x"] + cal["C_R"] * u["x"] * (1 + 1e-6 * u["y"])}\n',
                       step_s=1.0, signals={"x": "x", "y": "y"}, check="r4.csv", compare={"z": {"channel": "z", "tolerance": 10}},
                       fit=[{"name": "C_C", "start": 3.65}, {"name": "C_R", "start": 0.5}])
        self.assertEqual(self.run_tool("fit", job), (0, unittest.mock.ANY))
        values = json.loads((self.dir / "calibration/fit.json").read_text(encoding="utf-8"))["values"]
        self.assertEqual(values["C_R"]["flag"], ["check"])

    def test_worse_values_are_rejected(self):
        job = self.map_job(start=[[truth(x, y) for y in Y] for x in X], noise=0)
        x = np.linspace(0, 20, 400)
        for k in range(4):  # the fit recordings have a sensor fault, the held-out one has not
            self.csv(f"r{k}.csv", time=np.arange(400.0), x=x, y=(x * 7 + k / 3) % 2, z=truth(x, (x * 7 + k / 3) % 2) + 30)
        self.assertEqual(self.run_tool("fit", job), (0, unittest.mock.ANY))
        code, text = self.run_tool("check", job)
        self.assertEqual(code, 1)
        self.assertIn("REJECTED", text)
        self.assertTrue((self.dir / "calibration/calibration-rejected.dcm").exists())
        self.assertFalse((self.dir / "calibration/calibration.dcm").exists())

    def result(self, name="fit.json"):
        return json.loads((self.dir / "calibration" / name).read_text(encoding="utf-8"))

    def line_job(self, item, slope=1.0, offset=0.0, model='def predict(u, cal):\n    return {"z": cal["C_C"] * u["x"]}\n', check_low=0.0, **extra):
        for k in range(5):
            x = self.random.uniform(check_low if k == 4 else 1, 20, 200)
            self.csv(f"r{k}.csv", time=np.arange(200.0), x=x, z=slope * x + offset + self.random.normal(0, 0.01, 200))
        return self.job(model, step_s=1.0, signals={"x": "x"}, check="r4.csv", compare={"z": {"channel": "z", "tolerance": 1}}, fit=[item], **extra)

    def test_no_number_on_a_held_out_recording_rejects(self):
        job = self.line_job({"name": "C_C", "start": 5}, slope=2, check_low=-20,
                            model='import numpy as np\ndef predict(u, cal):\n    return {"z": cal["C_C"] * np.sqrt(u["x"]) ** 2}\n')
        self.assertEqual(self.run_tool("fit", job)[0], 0)
        code, text = self.run_tool("check", job)
        self.assertEqual(code, 1)
        self.assertIn("gives no number for z", text)

    def test_a_model_that_changes_its_inputs_is_stopped(self):
        job = self.line_job({"name": "C_C", "start": 5}, model='def predict(u, cal):\n    x = u["x"]\n    x /= 2\n    return {"z": cal["C_C"] * x}\n')
        code, text = self.run_tool("fit", job)
        self.assertEqual(code, 2)
        self.assertIn("read-only", text)

    def test_a_lookup_follows_an_argument_changed_in_place(self):
        cal = calfit.Cal({"A": {"values": [0.0, 10.0, 20.0], "x": [0.0, 1.0, 2.0], "y": []}})
        x = np.array([[0.5]])
        self.assertEqual(cal.curve("A", x).item(), 5)
        x += 1
        self.assertEqual(cal.curve("A", x).item(), 15)

    def test_an_integer_value_at_its_last_step_is_at_its_limit(self):
        self.run_tool("fit", self.line_job({"name": "C_BYTE", "start": 5}, slope=62, model='def predict(u, cal):\n    return {"z": cal["C_BYTE"] * u["x"]}\n'))
        self.assertEqual(self.result()["values"]["C_BYTE"], {**self.result()["values"]["C_BYTE"], "value": [60.0], "flag": ["check"]})

    def test_a_value_without_influence_is_marked(self):
        self.run_tool("fit", self.line_job({"name": "C_C", "start": 390, "min": 380, "max": 420}, model='def predict(u, cal):\n    return {"z": u["x"] + 0 * cal["C_C"]}\n'))
        self.assertEqual(self.result()["values"]["C_C"]["flag"], ["check"])

    def test_a_cell_only_two_recordings_reach_is_marked(self):
        job = self.map_job()
        for k in range(2):
            x, y = self.random.uniform(0, 30, 400), self.random.uniform(0, 2, 400)
            self.csv(f"r{k}.csv", time=np.arange(400.0), x=x, y=y, z=truth(x, y))
        self.run_tool("fit", job)
        self.assertEqual(set(self.result()["values"]["C_MAP"]["flag"][3]), {"check"})

    def test_a_cell_that_only_the_fitted_model_reaches_is_fitted(self):
        """The curve is read at a computed temperature, which the start values keep far too low."""
        model = 'def predict(u, cal):\n    return {"t": 5 * cal["C_C"] * u["x"], "z": cal.curve("C_CURVE", 5 * cal["C_C"] * u["x"])}\n'
        for k in range(5):
            x = self.random.uniform(0, 2, 400)
            self.csv(f"r{k}.csv", time=np.arange(400.0), x=x, t=15 * x, z=2 * 15 * x)
        job = self.job(model, step_s=1.0, signals={"x": "x"}, check="r4.csv",
                       compare={"t": {"channel": "t", "tolerance": 0.01}, "z": {"channel": "z", "tolerance": 1}},
                       fit=[{"name": "C_C", "start": 1}, {"name": "C_CURVE", "x": X, "start": 0}])
        code, text = self.run_tool("fit", job)
        self.assertEqual(code, 0, text)
        np.testing.assert_allclose(self.result()["values"]["C_CURVE"]["value"], [0, 20, 40, 60], atol=0.1)

    def test_a_cell_the_fitted_model_leaves_is_kept(self):
        """The start values make the computed temperature reach cells that it does not reach in truth."""
        model = 'def predict(u, cal):\n    return {"t": 5 * cal["C_C"] * u["x"], "z": cal.curve("C_CURVE", 5 * cal["C_C"] * u["x"])}\n'
        for k in range(5):
            x = self.random.uniform(0, 2, 400)
            self.csv(f"r{k}.csv", time=np.arange(400.0), x=x, t=9 * x, z=2 * 9 * x)
        self.run_tool("fit", self.job(model, step_s=1.0, signals={"x": "x"}, check="r4.csv",
                      compare={"t": {"channel": "t", "tolerance": 0.01}, "z": {"channel": "z", "tolerance": 1}},
                      fit=[{"name": "C_C", "start": 3}, {"name": "C_CURVE", "x": X, "start": 3}]))
        curve = self.result()["values"]["C_CURVE"]
        np.testing.assert_allclose(curve["value"], [0, 20, 40, 3], atol=0.1)
        self.assertEqual(curve["flag"][3], "start value")

    def test_values_mostly_outside_the_tolerance_are_rejected(self):
        job = self.line_job({"name": "C_C", "start": 50}, offset=30)
        self.run_tool("fit", job)
        code, text = self.run_tool("check", job)
        self.assertEqual(code, 1)
        self.assertIn("inside its tolerance of 1", text)

    def test_results_never_touch_other_files(self):
        self.assertIn("folder of its own", self.run_tool("fit", self.map_job(out="."))[1])
        job = self.map_job()
        other = self.dir / "calibration/check/r4.csv"
        other.parent.mkdir(parents=True)
        other.write_text("mine", encoding="utf-8")
        self.assertIn("something else", self.run_tool("fit", job)[1])
        other.rename(self.dir / "mine.csv")
        other.parent.rmdir()
        self.run_tool("fit", job)
        other.parent.mkdir()
        (self.dir / "mine.csv").rename(other)
        for command in ("check", "fit"):
            self.run_tool(command, job)
        self.assertEqual([(p.name, p.read_text(encoding="utf-8")) for p in other.parent.iterdir()], [("r4.csv", "mine")])

    def test_the_last_result_cannot_be_the_start_file_in_the_same_folder(self):
        job = self.map_job()
        self.run_tool("fit", job)
        self.run_tool("check", job)
        dcm = self.dir / "calibration/calibration.dcm"
        job.write_text(job.read_text(encoding="utf-8").replace('"a2l"', '"start": "calibration/calibration.dcm", "a2l"'), encoding="utf-8")
        self.assertIn("calibration.dcm lies in it", self.run_tool("fit", job)[1])
        self.assertTrue(dcm.exists())

    def test_a_small_effect_on_a_large_output_is_not_lost_in_rounding(self):
        text = (self.dir / "ecu.a2l").read_text(encoding="utf-8")
        (self.dir / "ecu.a2l").write_text(text.replace("CM_ID 1 1000000", "CM_ID 0 1e8"), encoding="utf-8")
        for k in range(5):
            q, w = self.random.uniform(0, 2e-4, 400), self.random.uniform(0, 1, 400)
            self.csv(f"r{k}.csv", time=np.arange(400.0), q=q, w=w, z=101325 + 1e6 * q + 300 * w)
        self.run_tool("fit", self.job('def predict(u, cal):\n    return {"z": 101325 + cal["C_C"] * u["q"] + 1000 * cal["C_R"] * u["w"]}\n',
                      step_s=1.0, signals={"q": "q", "w": "w"}, check="r4.csv", compare={"z": {"channel": "z", "tolerance": 150}},
                      fit=[{"name": "C_C", "start": 0}, {"name": "C_R", "start": 0.1}]))
        values = self.result()["values"]
        self.assertAlmostEqual(values["C_C"]["value"][0], 1e6, delta=2e4)
        self.assertAlmostEqual(values["C_R"]["value"][0], 0.3, delta=0.002)

    def test_a_value_without_effect_only_at_the_start_is_fitted(self):
        """The gain starts at 0, so at first nothing depends on the other value."""
        text = (self.dir / "ecu.a2l").read_text(encoding="utf-8").replace("CM_RAT 0 1", "CM_ID 0 100").replace("VALUE 0x10 RL_W", "VALUE 0x10 RL_F")
        x = np.linspace(0, 30, 300)
        for formula, z in (("cal['C_R'] * np.exp(-u['x'] / cal['C_C'])", 40 * np.exp(-x / 8)), ("cal['C_R'] * u['x'] / (cal['C_C'] + u['x'])", 40 * x / (8 + x))):
            for limits in ("1 1e6", "1 1e12"):
                with self.subTest(formula=formula, limits=limits):
                    (self.dir / "ecu.a2l").write_text(text.replace("CM_ID 1 1000000", f"CM_ID {limits}"), encoding="utf-8")
                    for k in range(4):
                        self.csv(f"r{k}.csv", time=np.arange(300.0), x=x, z=100 + z + self.random.normal(0, 0.01, 300))
                    self.run_tool("fit", self.job(f'import numpy as np\ndef predict(u, cal):\n    return {{"z": 100 + {formula}}}\n', step_s=1.0,
                                  signals={"x": "x"}, check="r3.csv", compare={"z": {"channel": "z", "tolerance": 1}},
                                  fit=[{"name": "C_R", "start": 0}, {"name": "C_C", "start": 5}]))
                    values = self.result()["values"]
                    self.assertAlmostEqual(values["C_R"]["value"][0], 40, delta=0.1)
                    self.assertAlmostEqual(values["C_C"]["value"][0], 8, delta=0.1)

    def test_a_value_far_beyond_its_limit_is_marked(self):
        self.run_tool("fit", self.line_job({"name": "C_C", "start": 5, "max": 10}, slope=50))
        self.assertEqual(self.result()["values"]["C_C"]["flag"], ["check"])

    def test_a_heater_that_starts_at_zero_in_equilibrium_is_fitted(self):
        for k in range(4):
            t = [293.0]
            for i in range(1199):
                t.append(t[-1] + (4000 * (i % 400 < 200) - 50 * (t[-1] - 293)) / 5e5)
            self.csv(f"r{k}.csv", time=np.arange(1200.0), on=(np.arange(1200) % 400 < 200).astype(float), t=np.array(t) + self.random.normal(0, 0.001, 1200) * (np.arange(1200) > 0))
        self.run_tool("fit", self.job('def start(u, measured, cal):\n    return {"t": measured["t"]}\ndef step(u, x, cal, dt):\n'
                      '    return {"t": x["t"] + dt * (cal["C_C"] * u["on"] - 50 * (x["t"] - 293)) / 5e5}, x\n',
                      step_s=1.0, signals={"on": "on"}, check="r3.csv", compare={"t": {"channel": "t", "tolerance": 1}},
                      fit=[{"name": "C_C", "start": 1, "min": 1, "max": 100000}]))
        self.assertAlmostEqual(self.result()["values"]["C_C"]["value"][0], 4000, delta=20)

    def test_an_integer_never_leaves_its_limit_through_rounding(self):
        text = (self.dir / "ecu.a2l").read_text(encoding="utf-8")
        (self.dir / "ecu.a2l").write_text(text.replace("COEFFS 0 1000 0 0 0 1", "COEFFS 0 8192 0 0 0 1").replace("CM_RAT 0 1", "CM_RAT 0 7.9998779296875"), encoding="utf-8")
        gain = calfit.read_a2l(self.dir / "ecu.a2l")[0]["C_R"]
        self.assertEqual(gain.stored([8.5], gain.lower, gain.upper).tolist(), [7.9998779296875])

    def test_a_start_value_from_the_job_is_one_the_ecu_can_hold(self):
        self.run_tool("fit", self.line_job({"name": "C_BYTE", "start": 7.3}, model='def predict(u, cal):\n    return {"z": cal["C_BYTE"] * u["x"]}\n'), "--quick")
        self.assertEqual(self.result()["values"]["C_BYTE"]["start"], [7.5])

    def test_the_length_of_a_value_block_is_checked(self):
        text = (self.dir / "ecu.a2l").read_text(encoding="utf-8")
        block = '/begin CHARACTERISTIC C_BLK "" VAL_BLK 0x10 RL_F 0 CM_ID 0 9 NUMBER 5 /end CHARACTERISTIC\n/end MODULE'
        (self.dir / "ecu.a2l").write_text(text.replace("/end MODULE", block), encoding="utf-8")
        job = self.line_job({"name": "C_BLK", "start": [1, 1]}, model='def predict(u, cal):\n    return {"z": cal.block("C_BLK", 0) * u["x"]}\n')
        self.assertIn("2 values, the A2L says 5", self.run_tool("fit", job)[1])

    def test_matrix_dim_stops_at_the_next_keyword(self):
        for tail in ("MATRIX_DIM 2 EXTENDED_LIMITS 5 90", "MATRIX_DIM 2 1 1 NUMBER 2", "NUMBER 2"):
            block = f'/begin CHARACTERISTIC C_BLK "" VAL_BLK 0x10 RL_F 0 CM_ID 0 9 {tail} /end CHARACTERISTIC\n/end MODULE'
            (self.dir / "ecu.a2l").write_text(A2L.replace("/end MODULE", block), encoding="utf-8")
            self.assertEqual(calfit.read_a2l(self.dir / "ecu.a2l")[0]["C_BLK"].count, 2)

    def test_a_kept_value_stored_at_the_limit_is_the_limit(self):
        (self.dir / "ecu.a2l").write_text(A2L.replace("CURVE 0x10 RL_F 0 CM_ID -100 400", "CURVE 0x10 RL_F 0 CM_ID -100 0.3"), encoding="utf-8")
        (self.dir / "a.dcm").write_text("KONSERVIERUNG_FORMAT 2.0\nKENNLINIE C_CURVE 3\nST/X 0 20 40\nWERT 0.1 0.1 0.30000001192092896\nEND\n", encoding="utf-8")
        job = self.line_job("C_CURVE", slope=0.01, start="a.dcm", model='def predict(u, cal):\n    return {"z": cal.curve("C_CURVE", u["x"])}\n')
        code, text = self.run_tool("fit", job)
        self.assertEqual(code, 0, text)
        self.assertEqual(self.result()["values"]["C_CURVE"]["value"][2], 0.3)

    def test_only_lookups_that_reach_the_output_count_as_data(self):
        """Half of the lookups in a np.where are thrown away, and 0/0 at standstill gives a lookup at NaN."""
        for k in range(5):
            x, g = self.random.uniform(0, 30, 400), self.random.integers(0, 2, 400)
            g[x > 18] = 1
            g[5], x[5] = 0, 29.0
            w = np.where(np.arange(400) < 3, 0, 2.0)
            self.csv(f"r{k}.csv", time=np.arange(400.0), g=g, p=x * w, w=w, z=np.where(w > 1, np.where(g < 1, 2 * x, 3 * x), 0))
        text = 'cal.curve("C_CURVE", u["p"] / u["w"])'
        static = f'import numpy as np\ndef predict(u, cal):\n    return {{"z": np.where(u["w"] > 1, np.where(u["g"] < 1, {text}, 3 * u["p"] / u["w"]), 0.0)}}\n'
        dynamic = static.replace("predict(u, cal):\n    return", "step(u, x, cal, dt):\n    out =") + '    return {"z": out["z"]}, out\ndef start(u, measured, cal):\n    return {"z": 0.0}\n'
        for model in (static, dynamic):
            code, out = self.run_tool("fit", self.job(model, step_s=1.0, signals={k: k for k in "gpw"}, check="r4.csv",
                                      compare={"z": {"channel": "z", "tolerance": 1}}, fit=[{"name": "C_CURVE", "x": X, "start": 7}]))
            self.assertEqual(code, 0, out)
            curve = self.result()["values"]["C_CURVE"]
            self.assertEqual((curve["value"][3], curve["flag"]), (7, ["", "", curve["flag"][2], "start value"]))
            np.testing.assert_allclose(curve["value"][:2], [0, 20], atol=0.5)

    def test_a_model_that_limits_a_table_does_not_hide_its_data(self):
        cases = (("np.clip(C, 0, 100)", [0, 200], 50, [20, 60, 130, 150], lambda z, x: np.clip(z, 0, 100)),
                 ("np.minimum(120, C)", [0, 400], 100, [300, 280, 250, 200], lambda z, x: np.minimum(120, z)),
                 ("np.maximum(C, 0)", [-100, 100], 0, [5, 10, 30, 60], lambda z, x: np.maximum(z, 0)))
        for text, (low, high), start, true, limit in cases:
            for k in range(5):
                x = self.random.uniform(0, 30, 400)
                z = limit(np.interp(x, [0, 10, 20, 30], true), x)
                self.csv(f"r{k}.csv", time=np.arange(400.0), x=x, z=z + self.random.normal(0, 0.1, 400))
            text = text.replace("C", 'cal.curve("C_CURVE", u["x"])')
            code, out = self.run_tool("fit", self.job(f'import numpy as np\ndef predict(u, cal):\n    return {{"z": {text}}}\n', step_s=1.0,
                                      signals={"x": "x"}, check="r4.csv", compare={"z": {"channel": "z", "tolerance": 1}},
                                      fit=[{"name": "C_CURVE", "x": X, "start": start, "min": low, "max": high}]))
            self.assertEqual(code, 0, out)
            curve = self.result()["values"]["C_CURVE"]
            self.assertNotIn("start value", curve["flag"])
            code, out = self.run_tool("check", self.dir / "job.json")
            self.assertEqual(code, 0, out)
            self.assertIn("100%", out)

    def test_axis_points_in_the_job_and_the_dcm(self):
        dcm = "KONSERVIERUNG_FORMAT 2.0\nFESTKENNLINIE C_CURVE 4\n{}WERT 1 2 3 4\nEND\n"
        for axis, item, wanted in (("", {"x": X}, 0), ("ST/X 0 10 20 30\n", {"x": X}, 0), ("ST/X 0 10 20 30\n", {"x": [0, 5, 20, 30]}, 2)):
            (self.dir / "old.dcm").write_text(dcm.format(axis), encoding="utf-8")
            for k in range(5):
                x = self.random.uniform(0, 30, 200)
                self.csv(f"r{k}.csv", time=np.arange(200.0), x=x, z=x)
            code, out = self.run_tool("fit", self.job('def predict(u, cal):\n    return {"z": cal.curve("C_CURVE", u["x"])}\n', start="old.dcm", step_s=1.0,
                                      signals={"x": "x"}, check="r4.csv", compare={"z": {"channel": "z", "tolerance": 1}}, fit=[{"name": "C_CURVE", **item}]))
            self.assertEqual(code, wanted, out)
        self.assertIn("differs from the start DCM", out)
        self.dir.joinpath("job.json").write_text(self.dir.joinpath("job.json").read_text(encoding="utf-8").replace('"x": [0, 5, 20, 30]', '"start": 5'), encoding="utf-8")
        self.assertEqual(self.run_tool("fit", self.dir / "job.json")[0], 0)

    def test_the_epk_is_written_unchanged(self):
        path = self.dir / "epk.a2l"
        path.write_text(A2L.replace('EPK "SW_1"', r'EPK "SW  1.2 \"a\" \\ ""b"" "'), encoding="utf-8")
        epk = calfit.read_a2l(path)[1]
        self.assertEqual(epk, 'SW  1.2 "a" \\ "b" ')
        calfit.write_dcm(self.dir / "o.dcm", [], epk, [])
        self.assertIn(r'EPK "SW  1.2 \"a\" \\ \"b\" "', (self.dir / "o.dcm").read_text(encoding="utf-8"))

    def test_switch_points_and_rounding(self):
        def go(model, true, fit, **limits):
            for k in range(7):
                x = self.random.uniform(0, 100, 300)
                self.csv(f"r{k}.csv", time=np.arange(300.0), x=x, z=true(x) + self.random.normal(0, 0.1, 300))
            code, out = self.run_tool("fit", self.job("import numpy as np\ndef predict(u, cal):\n    return {\"z\": " + model + "}\n", step_s=1.0, signals={"x": "x"},
                                                      check="r6.csv", compare={"z": {"channel": "z", "tolerance": 1}}, fit=fit))
            self.assertEqual(code, 0, out)
            return self.result()["values"]
        v = go('np.where(u["x"] > cal["C_C"], cal["C_BYTE"], 2.0)', lambda x: np.where(x > 50, 5.0, 2.0),
               [{"name": "C_C", "start": 65, "max": 100}, {"name": "C_BYTE", "start": 5.5}])
        self.assertAlmostEqual(v["C_C"]["value"][0], 50, delta=1)
        self.assertEqual((v["C_C"]["flag"], v["C_BYTE"]["flag"], v["C_BYTE"]["value"]), (["check"], [""], [5]))
        v = go('np.floor((cal["C_C"] * u["x"] + cal["C_CURVE_"]) / 0.05) * 0.05'.replace('cal["C_CURVE_"]', 'cal.curve("C_CURVE", 0 * u["x"])'),
               lambda x: 2.5 * x + 30 - 0.025, [{"name": "C_C", "start": 2.2}, {"name": "C_CURVE", "x": [0], "start": 35}])
        self.assertAlmostEqual(v["C_CURVE"]["value"][0], 30, delta=0.05)
        self.assertEqual(v["C_CURVE"]["flag"], ["check"])

    def test_limits_and_thresholds_far_from_the_start_are_found(self):
        for model, true, start, goal in (
                ('np.minimum(cal["C_C"] * u["x"], cal["C_LIMIT"])', lambda x: np.minimum(3 * x, 240), (2, 390), (3, 240)),
                ('np.where(u["x"] > cal["C_LIMIT"], cal["C_C"] * u["x"] - 0.2 * cal["C_LIMIT"], 0.5 * u["x"])',
                 lambda x: np.where(x > 50, 2 * x - 10, 0.5 * x), (1, 95), (2, 50))):
            for k in range(7):
                x = self.random.uniform(0, 100, 300)
                self.csv(f"r{k}.csv", time=np.arange(300.0), x=x, z=true(x) + self.random.normal(0, 0.5, 300))
            (self.dir / "ecu.a2l").write_text(A2L.replace("C_LOCKED", "C_LIMIT").replace("0 3 READ_ONLY", "0 400"), encoding="utf-8")
            code, out = self.run_tool("fit", self.job("import numpy as np\ndef predict(u, cal):\n    return {\"z\": " + model + "}\n", step_s=1.0, signals={"x": "x"}, check="r6.csv",
                                                      compare={"z": {"channel": "z", "tolerance": 5}}, fit=[{"name": n, "start": v} for n, v in zip(("C_C", "C_LIMIT"), start)]))
            self.assertEqual(code, 0, out)
            v = self.result()["values"]
            np.testing.assert_allclose([v["C_C"]["value"][0], v["C_LIMIT"]["value"][0]], goal, rtol=0.01)
            self.assertEqual(v["C_LIMIT"]["flag"], ["" if start[1] == 390 else "check"])

    def test_a_slow_output_counts_only_where_it_was_measured(self):
        model = 'def start(u, measured, cal):\n    return {"z": measured["z"]}\ndef step(u, x, cal, dt):\n    return {"z": x["z"] + dt * (u["x"] - x["z"]) / cal["C_C"]}, x\n'
        for k in range(6):
            x = np.repeat(self.random.uniform(0, 100, 20), 40)
            z = np.zeros(800)
            for n in range(799):
                z[n + 1] = z[n] + (x[n] - z[n]) / 8
            rows = [f"{n},{x[n]:.9g},{z[n]:.9g}" if n % 10 == 0 else f"{n},{x[n]:.9g}," for n in range(800)]
            (self.dir / f"r{k}.csv").write_text("time,x,z\n" + "\n".join(rows) + "\n", encoding="utf-8")
        code, out = self.run_tool("fit", self.job(model, step_s=1.0, signals={"x": "x"}, check="r5.csv", compare={"z": {"channel": "z", "tolerance": 1}}, fit=[{"name": "C_C", "start": 3}]))
        self.assertEqual(code, 0, out)
        self.assertNotIn("could be used", out)
        self.assertAlmostEqual(self.result()["values"]["C_C"]["value"][0], 8, delta=0.01)

    def test_the_mean_does_not_reach_into_a_hole(self):
        t = np.array([*np.arange(0, 10, 0.1), *np.arange(18, 30, 0.1)])
        out = calfit.on_grid(t, np.where(t < 14, 0.0, 100.0), np.arange(0.0, 30), 1.0, False, None)
        self.assertEqual(set(out[np.isfinite(out)].round(9)), {0, 100})
        self.assertEqual(np.isnan(out).sum(), 7)

    def limit_job(self, model, make, fit, compare, a2l=("0 3 READ_ONLY", "0 500"), curve="-100 400", block=0):
        (self.dir / "ecu.a2l").write_text(A2L.replace("C_LOCKED", "C_LIMIT").replace(*a2l).replace("CM_ID -100 400", f"CM_ID {curve}"), encoding="utf-8")
        if block:
            text = (self.dir / "ecu.a2l").read_text(encoding="utf-8")
            (self.dir / "ecu.a2l").write_text(text.replace(f"MAP 0x10 RL_F 0 CM_ID {curve}", f"VAL_BLK 0x10 RL_F 0 CM_ID 0 500 NUMBER {block}"), encoding="utf-8")
        for k in range(7):
            self.csv(f"r{k}.csv", **make(k))
        job = self.job("import numpy as np\ndef predict(u, cal):\n    return " + model + "\n", step_s=1.0, signals={"x": "x", "n": "n"}, check="r6.csv", compare=compare, fit=fit)
        code, out = self.run_tool("fit", job, "--quick")
        self.assertEqual(code, 0, out)
        return self.result()["values"]

    def test_a_limit_that_is_never_reached_does_not_move_onto_the_noise(self):
        def make(k):
            x = self.random.uniform(0, 60, 400)
            return dict(time=np.arange(400.0), x=x, n=x, z=3 * x + self.random.normal(0, 2, 400))
        for _ in range(8):
            v = self.limit_job('{"z": np.minimum(cal["C_C"] * u["x"], cal["C_LIMIT"])}', make, [{"name": "C_C", "start": 3}, {"name": "C_LIMIT", "start": 195}],
                               {"z": {"channel": "z", "tolerance": 5}})
            self.assertEqual((v["C_LIMIT"]["value"], v["C_LIMIT"]["flag"]), ([195], ["check"]))

    def test_a_search_over_many_start_values_says_how_long_it_takes(self):
        def make(k):
            x = self.random.uniform(0, 60, 400)
            return dict(time=np.arange(400.0), x=x, n=x, z=3 * x + self.random.normal(0, 2, 400))
        with unittest.mock.patch.object(calfit, "print", create=True) as said:  # the fit itself runs in another process
            self.limit_job('{"z": np.minimum(cal["C_C"] * u["x"], cal["C_LIMIT"])}', make, [{"name": "C_C", "start": 3}, {"name": "C_LIMIT", "start": 195}],
                           {"z": {"channel": "z", "tolerance": 5}})
            job = calfit.Job(self.dir / "job.json")
            calfit._load_worker(job)
            calfit._fit_part((set(), 0))
        lines = [str(c.args[0]) for c in said.call_args_list]
        told = [m for m in (re.fullmatch(r"  C_LIMIT: (\d+) of (\d+) start values tried, about \d+ s left, longer if one fits better", s) for s in lines) if m]
        self.assertEqual([int(m[1]) for m in told], [n for n in (1, 2, 4, 8, 16, 32) if n < int(told[0][2])], lines)

    def test_a_limit_curve_that_starts_too_high_is_found(self):
        def make(k):
            x, n = self.random.uniform(0, 130, 600), self.random.uniform(0, 30, 600)
            return dict(time=np.arange(600.0), x=x, n=n, z=np.minimum(2 * x, np.interp(n, X, [220, 220, 200, 180])) + self.random.normal(0, 1, 600))
        v = self.limit_job('{"z": np.minimum(cal["C_C"] * u["x"], cal.curve("C_CURVE", u["n"]))}', make,
                           [{"name": "C_C", "start": 1.8}, {"name": "C_CURVE", "x": X, "start": [330, 330, 300, 270]}], {"z": {"channel": "z", "tolerance": 15}})
        np.testing.assert_allclose(v["C_CURVE"]["value"], [220, 220, 200, 180], rtol=0.01)
        self.assertAlmostEqual(v["C_C"]["value"][0], 2, delta=0.01)

    def test_a_slow_output_weighs_as_much_as_a_fast_one(self):
        def make(k):
            x = self.random.uniform(0, 100, 600)
            return dict(time=np.arange(600.0), x=x, n=x, z=2 * x + self.random.normal(0, 0.1, 600) + 3, p=np.where(np.arange(600) % 20 == 0, 2 * x, np.nan))
        v = self.limit_job('{"z": cal["C_C"] * u["x"], "p": cal["C_C"] * u["x"]}', make, [{"name": "C_C", "start": 3}],
                           {"z": {"channel": "z", "tolerance": 1}, "p": {"channel": "p", "tolerance": 1}})
        self.assertAlmostEqual(v["C_C"]["value"][0], 2 + 3 * 50 / (2 * 3333), delta=0.003)

    def test_a_rarely_seen_cell_that_trades_off_is_marked(self):
        def make(k):
            x, n = self.random.uniform(0, 100, 2000), self.random.uniform(0, 25, 2000)
            return dict(time=np.arange(2000.0), x=x, n=n, z=3 * np.interp(n, X, [1, 1.1, 1.2, 0.7]) * x + self.random.normal(0, 3, 2000))
        v = self.limit_job('{"z": cal["C_LIMIT"] * cal.curve("C_CURVE", u["n"]) * u["x"]}', make,
                           [{"name": "C_LIMIT", "start": 5}, {"name": "C_CURVE", "x": X, "start": 1}], {"z": {"channel": "z", "tolerance": 10}})
        self.assertEqual((v["C_LIMIT"]["flag"], v["C_CURVE"]["flag"]), (["check"], ["check"] * 4))

    def test_a_limit_is_found_beside_a_slow_output(self):
        def make(k):
            x = self.random.uniform(0, 450, 3000)
            return dict(time=np.arange(3000.0), x=x, n=x, z=np.minimum(0.8 * x, 220) + self.random.normal(0, 2, 3000),
                        p=np.where(np.arange(3000) % 300 == 0, 5 * x + self.random.normal(0, 2, 3000), np.nan))
        (self.dir / "ecu.a2l").write_text(A2L, encoding="utf-8")
        for _ in range(3):
            v = self.limit_job('{"z": np.minimum(cal.curve("C_CURVE", 0 * u["x"]) * u["x"], cal["C_LIMIT"]), "p": cal["C_C"] * u["x"]}', make,
                               [{"name": "C_CURVE", "x": [0], "start": 0.7}, {"name": "C_LIMIT", "start": 300}, {"name": "C_C", "start": 6}],
                               {"z": {"channel": "z", "tolerance": 5}, "p": {"channel": "p", "tolerance": 2}})
            self.assertAlmostEqual(v["C_LIMIT"]["value"][0], 220, delta=1)

    def test_a_model_may_return_true_and_false(self):
        def make(k):
            x = self.random.uniform(0, 100, 300)
            return dict(time=np.arange(300.0), x=x, n=x, z=x > 70)
        v = self.limit_job('{"z": u["x"] > cal["C_LIMIT"]}', make, [{"name": "C_LIMIT", "start": 80}], {"z": {"channel": "z", "tolerance": 0.5}})
        self.assertAlmostEqual(v["C_LIMIT"]["value"][0], 70, delta=0.5)

    def test_a_kept_cell_does_not_bend_its_neighbour(self):
        def make(k):
            x = self.random.uniform(0, 30 if k == 0 else 20, 1000)
            return dict(time=np.arange(1000.0), x=x, n=x, z=20 + 4 * x + self.random.normal(0, 0.5, 1000))
        v = self.limit_job('{"z": cal.curve("C_CURVE", u["x"])}', make, [{"name": "C_CURVE", "x": X, "start": [40, 120, 200, 280]}], {"z": {"channel": "z", "tolerance": 5}})
        np.testing.assert_allclose(v["C_CURVE"]["value"][:3], [20, 60, 100], atol=0.3)
        self.assertEqual((v["C_CURVE"]["value"][3], v["C_CURVE"]["flag"][3]), (280, "start value"))

    def test_a_state_may_be_true_or_false_and_a_time_counted_in_steps(self):
        for k in range(6):
            x = np.repeat(self.random.uniform(0, 100, 100), self.random.integers(1, 12, 100))
            n, z = 0, []
            for a in x:
                n = n + 1 if a > 50 else 0
                z.append(20.0 if n > 5 else 0)
            self.csv(f"r{k}.csv", time=np.arange(float(len(x))), x=x, z=np.array(z) + self.random.normal(0, 0.5, len(x)))
        model = 'import numpy as np\ndef start(u, measured, cal):\n    return {"on": u["x"] > 50, "n": 0 * u["x"]}\ndef step(u, x, cal, dt):\n    on = (u["x"] > 50) | (x["on"] & False)\n    n = np.where(on, x["n"] + dt, 0)\n    return {"on": on, "n": n}, {"z": np.where(n > cal["C_C"], 20.0, 0)}\n'
        code, out = self.run_tool("fit", self.job(model, step_s=1.0, signals={"x": "x"}, check="r5.csv", compare={"z": {"channel": "z", "tolerance": 2}}, fit=[{"name": "C_C", "start": 2.5}]))
        self.assertEqual(code, 0, out)
        v = self.result()["values"]["C_C"]
        self.assertTrue(5 <= v["value"][0] < 6)
        self.assertEqual(v["flag"], ["check"])

    def test_a_part_without_a_sample_of_a_slow_output(self):
        for k in range(5):
            rows = [f"{n / 10},{n % 7},{2 * (n % 7) if n % 50 == 0 else ''},{3 * (n % 7) if n % 50 == 20 else ''}" for n in range(1000 + k) if not (k == 4 and 19 < n < 140)]
            (self.dir / f"r{k}.csv").write_text("time,x,a,b\n" + "\n".join(rows) + "\n", encoding="utf-8")
        job = self.job('def predict(u, cal):\n    return {"a": cal["C_C"] * u["x"], "b": 1.5 * cal["C_C"] * u["x"]}\n', step_s=0.1, signals={"x": "x"}, check="r4.csv",
                       compare={o: {"channel": o, "tolerance": 1} for o in "ab"}, fit=[{"name": "C_C", "start": 3}])
        self.assertEqual(self.run_tool("fit", job)[0], 0)
        code, out = self.run_tool("check", job)
        self.assertEqual(code, 0, out)
        self.assertIn("not measured", (self.dir / "calibration/report.md").read_text(encoding="utf-8"))

    def test_a_helper_cell_that_is_only_seen_with_its_neighbour(self):
        def make(k):
            x = self.random.permutation(np.repeat([10.05, 20.05], 300))
            return dict(time=np.arange(600.0), x=x, n=x, z=0.2 * x + self.random.normal(0, 0.05, 600))
        v = self.limit_job('{"z": cal.curve("C_CURVE", u["x"])}', make, [{"name": "C_CURVE", "x": X, "start": [0, 1.6, 3.2, 4.8]}], {"z": {"channel": "z", "tolerance": 1}})["C_CURVE"]
        self.assertAlmostEqual(v["value"][2], 4, delta=0.03)
        self.assertEqual(v["flag"][2:], ["check", "start value"])  # only the two together are known

    def test_a_kept_cell_does_not_pin_values_that_trade_off(self):
        def make(k):
            x = np.interp(np.arange(600), np.arange(0, 640, 20), self.random.uniform(0, 19, 32))
            if k < 2:
                x[100:104] = [20, 22, 24, 26]
            return dict(time=np.arange(600.0), x=x, n=x, z=np.interp(x, X, [3, 8, 17, 23]) + 10 + self.random.normal(0, 0.3, 600))
        values = self.limit_job('{"z": cal.curve("C_CURVE", u["x"]) + cal["C_LIMIT"]}', make, [{"name": "C_CURVE", "x": X, "start": 1}, {"name": "C_LIMIT", "start": 0}],
                                {"z": {"channel": "z", "tolerance": 1}}, a2l=("0 3 READ_ONLY", "-100 100"))
        self.assertEqual((values["C_CURVE"]["flag"], values["C_LIMIT"]["flag"]), (["check"] * 3 + ["start value"], ["check"]), values)

    def test_a_kept_cell_does_not_pin_the_level_of_a_table_read_twice(self):
        def make(k):
            x = np.interp(np.arange(600), np.arange(0, 640, 20), self.random.uniform(0, 19, 32))
            if k < 2:
                x[100:104] = [20, 22, 24, 26]
            n = np.roll(x, 37)
            return dict(time=np.arange(600.0), x=x, n=n, z=np.interp(x, X, [13, 18, 27, 33]) - np.interp(n, X, [13, 18, 27, 33]) + self.random.normal(0, 0.3, 600))
        for start in (0, 1, 5):
            v = self.limit_job('{"z": cal.curve("C_CURVE", u["x"]) - cal.curve("C_CURVE", u["n"])}', make, [{"name": "C_CURVE", "x": X, "start": start}], {"z": {"channel": "z", "tolerance": 1}})["C_CURVE"]
            self.assertEqual(v["flag"], ["check"] * 3 + ["start value"], v)

    def test_a_trade_off_marks_only_the_values_in_it(self):
        def make(k):
            x = self.random.permutation(np.repeat([0.0, 10.0, 20.05], 200))
            n = self.random.uniform(1, 5, 600)
            return dict(time=np.arange(600.0), x=x, n=n, z=np.interp(x, X, [1, 2, 4, 7]) * n + 5 + self.random.normal(0, 0.05, 600))
        values = self.limit_job('{"z": cal.curve("C_CURVE", u["x"]) * u["n"] + cal["C_C"] + cal["C_LIMIT"]}', make,
                                [{"name": "C_CURVE", "x": X, "start": 3}, {"name": "C_C", "start": 2}, {"name": "C_LIMIT", "start": 2}], {"z": {"channel": "z", "tolerance": 1}})
        self.assertEqual((values["C_CURVE"]["flag"], values["C_C"]["flag"], values["C_LIMIT"]["flag"]), (["", "", "check", "start value"], ["check"], ["check"]), values)

    def test_a_reciprocal_integer_with_a_limit_of_zero(self):
        def make(k):
            x = self.random.uniform(0, 30, 400)
            return dict(time=np.arange(400.0), x=x, n=x, z=7.7 * x + self.random.normal(0, 0.1, 400))
        v = self.limit_job('{"z": 10 * cal["C_R"] * u["x"]}', make, [{"name": "C_R", "start": 0.2}], {"z": {"channel": "z", "tolerance": 5}},
                           a2l=("COEFFS 0 1000 0 0 0 1", "COEFFS 0 0 100 0 1 0"))["C_R"]
        self.assertAlmostEqual(v["value"][0], 100 / 130, places=4)

    def test_a_map_under_a_limit_curve(self):
        x_axis, y_axis = [0, 10, 20, 30], [0, 50, 100]
        true = np.array([[20 * i + 0.9 * y for y in y_axis] for i in range(1, 5)])
        for scale, limit in ((0.7, 0.5), (0.5, 0.5)):
            def make(k):
                x, n = self.random.uniform(0, 30, 1500), self.random.uniform(0, 100, 1500)
                (table,) = [calfit.Cal({"M": {"kind": "MAP", "values": true, "x": x_axis, "y": y_axis}})]
                table.columns = 1500
                z = np.minimum(table.map("M", x[None], n[None])[0], np.interp(x, x_axis, [90, 110, 120, 105]))
                return dict(time=np.arange(1500.0), x=x, n=n, z=z + self.random.normal(0, 1, 1500))
            v = self.limit_job('{"z": np.minimum(cal.map("C_MAP", u["x"], u["n"]), cal.curve("C_CURVE", u["x"]))}', make,
                               [{"name": "C_MAP", "x": x_axis, "y": y_axis, "start": (scale * true).tolist()}, {"name": "C_CURVE", "x": x_axis, "start": [limit * v for v in (90, 110, 120, 105)]}],
                               {"z": {"channel": "z", "tolerance": 3}})
            self.assertLess(self.result()["fit"]["z"]["mse"], 1.1)

    def test_an_idle_value_does_not_unsettle_the_others(self):
        def make(k):
            x, n = self.random.uniform(0, 100, 500), self.random.uniform(0, 80, 500)
            return dict(time=np.arange(500.0), x=x, n=n, z=3 * x + self.random.normal(0, 1, 500))
        v = self.limit_job('{"z": cal["C_C"] * u["x"] + np.where(u["n"] > 90, cal["C_LIMIT"], 0)}', make, [{"name": "C_C", "start": 2}, {"name": "C_LIMIT", "start": 5}], {"z": {"channel": "z", "tolerance": 3}})
        self.assertEqual((v["C_C"]["flag"], v["C_LIMIT"]["flag"]), ([""], ["check"]))

    def test_no_number_where_nothing_was_measured_changes_no_mark(self):
        def make(k):
            x = np.where(np.arange(500) < 10, 0, self.random.uniform(1, 100, 500))
            return dict(time=np.arange(500.0), x=x, n=x, z=np.where(x > 0, 100 * x / np.maximum(x + np.where(x > 70, 9, 4), 1), np.nan))
        v = self.limit_job('{"z": 100 * u["x"] / np.where(u["x"] > 0, u["x"] + np.where(u["x"] > cal["C_LIMIT"], 9, 4), 0)}', make, [{"name": "C_LIMIT", "start": 60}], {"z": {"channel": "z", "tolerance": 1}})
        self.assertEqual(v["C_LIMIT"]["flag"], ["check"])

    def test_a_limit_curve_alone_that_starts_too_high(self):
        def make(k):
            x, n = self.random.uniform(0, 130, 600), self.random.uniform(0, 30, 600)
            return dict(time=np.arange(600.0), x=x, n=n, z=np.minimum(2 * x, np.interp(n, X, [220, 220, 200, 180])) + self.random.normal(0, 1, 600))
        v = self.limit_job('{"z": np.minimum(2 * u["x"], cal.curve("C_CURVE", u["n"]))}', make, [{"name": "C_CURVE", "x": X, "start": [330, 330, 300, 270]}], {"z": {"channel": "z", "tolerance": 15}})
        np.testing.assert_allclose(v["C_CURVE"]["value"], [220, 220, 200, 180], rtol=0.01)

    def test_a_limit_does_not_disappear_in_the_curve_under_it(self):
        true = [5, 60, 95, 90]
        for scale, high in ((1, 100), (0.7, 140)):
            def make(k):
                x = self.random.uniform(0, 30, 1000)
                return dict(time=np.arange(1000.0), x=x, n=x, z=np.minimum(np.interp(x, X, true), 70) + self.random.normal(0, 1, 1000))
            v = self.limit_job('{"z": np.minimum(cal.curve("C_CURVE", u["x"]), cal["C_LIMIT"])}', make,
                               [{"name": "C_CURVE", "x": X, "start": [scale * a for a in true]}, {"name": "C_LIMIT", "start": high}], {"z": {"channel": "z", "tolerance": 3}})
            self.assertAlmostEqual(v["C_LIMIT"]["value"][0], 70, delta=0.3)
            self.assertLess(self.result()["fit"]["z"]["mse"], 1.1)

    def test_a_limit_curve_that_acts_only_at_one_end(self):
        def make(k):
            x = self.random.uniform(0, 30, 2000)
            n = self.random.uniform(0, 250, 2000)
            return dict(time=np.arange(2000.0), x=x, n=n, z=np.minimum(np.minimum(n, 140), np.interp(x, X, [300, 280, 220, 60])) + self.random.normal(0, 1, 2000))
        v = self.limit_job('{"z": np.minimum(np.minimum(u["n"], 140), cal.curve("C_CURVE", u["x"]))}', make,
                           [{"name": "C_CURVE", "x": X, "start": [300] * 4}], {"z": {"channel": "z", "tolerance": 5}})["C_CURVE"]
        self.assertAlmostEqual(v["value"][3], 60, delta=2)
        self.assertAlmostEqual(v["value"][2], 220, delta=6)
        self.assertNotIn("check", v["flag"])

    def test_values_that_trade_off_under_a_limit_are_not_settled(self):
        def make(k):
            x, n = self.random.uniform(0, 30, 15000), self.random.uniform(0, 100, 15000)
            return dict(time=np.arange(15000.0), x=x, n=n, z=np.clip(np.interp(x, X, [0, 10, 25, 40]) + 0.5 * n - 10, 0, 60) + self.random.normal(0, 1, 15000))
        v = self.limit_job('{"z": np.clip(cal.curve("C_CURVE", u["x"]) + 0.5 * u["n"] - cal["C_LIMIT"], 0, 60)}', make,
                           [{"name": "C_CURVE", "x": X, "start": [5] * 4}, {"name": "C_LIMIT", "start": 30}], {"z": {"channel": "z", "tolerance": 5}}, ("0 3 READ_ONLY", "-500 500"))
        self.assertEqual(v["C_LIMIT"]["flag"] + v["C_CURVE"]["flag"], ["check"] * 5)

    def test_a_counter_is_not_rounded_to_the_step_before(self):
        text = A2L.replace("C_LOCKED", "C_LIMIT").replace("0 3 READ_ONLY", "0 200").replace("RL_F 0 CM_ID 0 200", "RL_B 0 CM_ID 0 200")
        for truth, start in ((15, 10), (20, 12), (15, 8)):
            (self.dir / "ecu.a2l").write_text(text, encoding="utf-8")
            for k in range(7):
                x = np.where(np.repeat(self.random.uniform(0, 1, 100), self.random.integers(3, 40, 100)) > 0.4, 100.0, 0.0)[:1000]
                count = np.zeros(len(x))
                for i in range(1, len(x)):
                    count[i] = count[i - 1] + 1 if x[i] > 50 else 0
                self.csv(f"r{k}.csv", time=np.arange(float(len(x))), x=x, z=30.0 * (count >= truth) + self.random.normal(0, 0.5, len(x)))
            job = self.job("import numpy as np\ndef start(u, m, cal):\n    return {'c': 0 * u['x']}\n"
                           "def step(u, x, cal, dt):\n    return {'c': np.where(u['x'] > 50, x['c'] + 1, 0)}, {'z': 30.0 * (np.where(u['x'] > 50, x['c'], 0) >= cal['C_LIMIT'] - 1)}\n",
                           step_s=1.0, signals={"x": "x"}, check="r6.csv", compare={"z": {"channel": "z", "tolerance": 3}}, fit=[{"name": "C_LIMIT", "start": start}])
            self.assertEqual(self.run_tool("fit", job)[0], 0)
            v = self.result()["values"]["C_LIMIT"]
            self.assertLess(self.result()["fit"]["z"]["mse"], 1)
            self.assertEqual(v["flag"], ["check"])

    def test_the_others_make_up_for_a_coarse_integer(self):
        for layout, unit in (("RL_F", "CM_ID"), ("RL_W", "CM_FINE")):
            text = A2L.replace("C_LOCKED", "C_LIMIT").replace("RL_F 0 CM_ID 0 3 READ_ONLY", "RL_B 0 CM_COARSE 0 5").replace('C_C "" VALUE 0x10 RL_F 0 CM_ID', f'C_C "" VALUE 0x10 {layout} 0 {unit}')
            text = text.replace("  /begin RECORD_LAYOUT", '  /begin COMPU_METHOD CM_COARSE "" LINEAR "%6.2" "" COEFFS_LINEAR 0.02 0 /end COMPU_METHOD\n'
                                '  /begin COMPU_METHOD CM_FINE "" LINEAR "%6.2" "" COEFFS_LINEAR 0.01 0 /end COMPU_METHOD\n  /begin RECORD_LAYOUT', 1)
            (self.dir / "ecu.a2l").write_text(text, encoding="utf-8")
            for k in range(7):
                x = self.random.uniform(60, 100, 1000)
                self.csv(f"r{k}.csv", time=np.arange(1000.0), x=x, z=1.229 * x + 10 + self.random.normal(0, 0.1, 1000))
            job = self.job("def predict(u, cal):\n    return {'z': cal['C_LIMIT'] * u['x'] + cal['C_C']}\n", step_s=1.0, signals={"x": "x"}, check="r6.csv",
                           compare={"z": {"channel": "z", "tolerance": 0.5}}, fit=[{"name": "C_LIMIT", "start": 1}, {"name": "C_C", "start": 5}])
            self.assertEqual(self.run_tool("fit", job)[0], 0)
            self.assertLess(self.result()["fit"]["z"]["mse"], 0.03)
            self.assertIn("Rounding to the integer steps", " ".join(self.result()["notes"]))

    def test_a_value_that_makes_up_for_rounding_says_so(self):
        text = A2L.replace("C_LOCKED", "C_LIMIT").replace("RL_F 0 CM_ID 0 3 READ_ONLY", "RL_B 0 CM_COARSE 0 5")
        (self.dir / "ecu.a2l").write_text(text.replace("  /begin RECORD_LAYOUT", '  /begin COMPU_METHOD CM_COARSE "" LINEAR "%6.2" "" COEFFS_LINEAR 0.05 0 /end COMPU_METHOD\n  /begin RECORD_LAYOUT', 1), encoding="utf-8")
        for k in range(7):
            x = self.random.uniform(60, 100, 1000)
            self.csv(f"r{k}.csv", time=np.arange(1000.0), x=x, z=1.222 * x + 3 + self.random.normal(0, 0.1, 1000))
        job = self.job("def predict(u, cal):\n    return {'z': cal['C_LIMIT'] * u['x'] + cal['C_C']}\n", step_s=1.0, signals={"x": "x"}, check="r6.csv",
                       compare={"z": {"channel": "z", "tolerance": 2}}, fit=[{"name": "C_LIMIT", "start": 1}, {"name": "C_C", "start": 5}])
        self.assertEqual(self.run_tool("fit", job)[0], 0)
        v = self.result()["values"]["C_C"]
        self.assertGreater(v["plus_minus"][0], 1.5)
        self.assertEqual(v["flag"], ["check"])

    def test_a_tight_limit_holds_what_trades_off_with_it(self):
        def make(k):
            x = self.random.uniform(0, 30, 1000)
            return dict(time=np.arange(1000.0), x=x, n=x, z=6 * x + self.random.normal(0, 0.2, 1000))
        v = self.limit_job('{"z": cal["C_LIMIT"] * cal["C_C"] * u["x"]}', make, [{"name": "C_LIMIT", "start": 1}, {"name": "C_C", "start": 2, "min": 1.999, "max": 2.001}],
                           {"z": {"channel": "z", "tolerance": 1}})
        self.assertEqual(v["C_LIMIT"]["flag"], [""])
        self.assertLess(v["C_LIMIT"]["plus_minus"][0], 0.05)

    def test_a_floor_that_is_switched_off_is_found(self):
        for start in (0, 0.5):
            def make(k):
                x = self.random.uniform(0, 30, 1000)
                return dict(time=np.arange(1000.0), x=x, n=x, z=np.maximum(12 * x + 5, 35) + self.random.normal(0, 0.5, 1000))
            v = self.limit_job('{"z": np.maximum(12 * cal["C_C"] * u["x"] + 5, cal["C_LIMIT"])}', make, [{"name": "C_C", "start": 1.2}, {"name": "C_LIMIT", "start": start}],
                               {"z": {"channel": "z", "tolerance": 2}}, ("0 3 READ_ONLY", "0 5000"))
            self.assertAlmostEqual(v["C_LIMIT"]["value"][0], 35, delta=0.5)
            self.assertAlmostEqual(v["C_C"]["value"][0], 1, delta=0.01)
        def make(k):
            x, n = self.random.uniform(0, 30, 2000), self.random.uniform(0, 10, 2000)
            return dict(time=np.arange(2000.0), x=x, n=n, z=np.maximum(12 * n + 5, np.interp(x, X, [30, 35, 45, 40])) + self.random.normal(0, 0.5, 2000))
        v = self.limit_job('{"z": np.maximum(12 * cal["C_C"] * u["n"] + 5, cal.curve("C_CURVE", u["x"]))}', make, [{"name": "C_C", "start": 1.2}, {"name": "C_CURVE", "x": X, "start": [0] * 4}],
                           {"z": {"channel": "z", "tolerance": 2}})
        np.testing.assert_allclose(v["C_CURVE"]["value"], [30, 35, 45, 40], atol=0.6)

    def test_a_limit_that_is_switched_off_with_a_high_value_is_found(self):
        def make(k):
            x, n = self.random.uniform(0, 30, 1000), self.random.uniform(0, 30, 1000)
            return dict(time=np.arange(1000.0), x=x, n=n, z=np.minimum(12 * n + 5, np.interp(x, X, [90, 80, 70, 60])) + self.random.normal(0, 0.5, 1000))
        for fitted, model in (({"name": "C_LIMIT", "start": 65535}, 'np.interp(u["x"], [0, 10, 20, 30], [90, 80, 70, 60]) * cal["C_LIMIT"] / 100'), ({"name": "C_CURVE", "x": X, "start": [65535] * 4}, 'cal.curve("C_CURVE", u["x"])')):
            v = self.limit_job('{"z": np.minimum(12 * cal["C_C"] * u["n"] + 5, ' + model + ')}', make, [{"name": "C_C", "start": 1.2}, fitted],
                               {"z": {"channel": "z", "tolerance": 2}}, ("0 3 READ_ONLY", "0 65535"), curve="-100 65535")
            self.assertAlmostEqual(v["C_C"]["value"][0], 1, delta=0.01)
        np.testing.assert_allclose(v["C_CURVE"]["value"], [90, 80, 70, 60], atol=0.6)

    def test_what_one_stretch_pins_has_a_real_uncertainty(self):
        def make(k):
            n = self.random.uniform(0, 50, 1000)
            n[100:115] += 40 * (k == 2)
            return dict(time=np.arange(1000.0), x=n, n=n, z=np.minimum(n, 60) + self.random.normal(0, 0.1, 1000))
        v = self.limit_job('{"z": np.minimum(cal["C_C"] * u["n"], cal["C_LIMIT"])}', make, [{"name": "C_C", "start": 1.2}, {"name": "C_LIMIT", "start": 80}], {"z": {"channel": "z", "tolerance": 2}})
        self.assertGreater(v["C_LIMIT"]["plus_minus"][0], 0.02)

    def test_the_others_are_fitted_again_after_a_counter_moved(self):
        for truth in (3, 6):
            (self.dir / "ecu.a2l").write_text(A2L.replace("C_LOCKED", "C_LIMIT").replace("RL_F 0 CM_ID 0 3 READ_ONLY", "RL_B 0 CM_ID 0 200"), encoding="utf-8")
            for k in range(7):
                x = np.where(np.repeat(self.random.uniform(0, 1, 400), self.random.integers(3, 30, 400)) > 0.4, 100.0, 0.0)[:2000]
                count = np.zeros(len(x))
                for i in range(1, len(x)):
                    count[i] = count[i - 1] + 1 if x[i] > 50 else 0
                self.csv(f"r{k}.csv", time=np.arange(float(len(x))), x=x, z=np.where(count >= truth, 9, 2) + self.random.normal(0, 0.1, len(x)))
            job = self.job("import numpy as np\ndef start(u, m, cal):\n    return {'c': 0 * u['x']}\n"
                           "def step(u, x, cal, dt):\n    return {'c': np.where(u['x'] > 50, x['c'] + 1, 0)}, {'z': np.where(np.where(u['x'] > 50, x['c'], 0) >= cal['C_LIMIT'], cal['C_C'], 2)}\n",
                           step_s=1.0, signals={"x": "x"}, check="r6.csv", compare={"z": {"channel": "z", "tolerance": 1}}, fit=[{"name": "C_LIMIT", "start": 10}, {"name": "C_C", "start": 5}])
            self.assertEqual(self.run_tool("fit", job)[0], 0)
            self.assertAlmostEqual(self.result()["values"]["C_C"]["value"][0], 9, delta=0.03)
            self.assertNotIn("Rounding", " ".join(self.result()["notes"]))

    def test_a_map_of_one_point_can_be_checked(self):
        make = lambda k: dict(time=np.arange(500.0), x=np.arange(500.0), n=np.arange(500.0), z=7 + self.random.normal(0, 0.1, 500))
        self.limit_job('{"z": cal.map("C_MAP", u["x"], u["n"])}', make, [{"name": "C_MAP", "x": [0], "y": [0], "start": [[5]]}], {"z": {"channel": "z", "tolerance": 1}})
        self.run_tool("fit", self.dir / "job.json")
        code, out = self.run_tool("check", self.dir / "job.json")
        self.assertEqual(code, 0, out)

    def test_a_narrow_valley_is_followed_to_its_end(self):
        def make(k):
            x, n = self.random.uniform(1, 30, 3000), self.random.uniform(0, 1, 3000)
            return dict(time=np.arange(3000.0), x=x, n=n, z=30 + 0.5 * x + 0.02 * x ** 2.2 + self.random.normal(0, 0.2, 3000))
        v = self.limit_job('{"z": cal["C_LIMIT"] + cal["C_C"] * u["x"] / 10 + 0.02 * u["x"] ** (4 * cal["C_R"])}', make,
                           [{"name": "C_LIMIT", "start": 10}, {"name": "C_C", "start": 1}, {"name": "C_R", "start": 0.2}], {"z": {"channel": "z", "tolerance": 1}},
                           ("0 3 READ_ONLY", "0 500"))
        self.assertAlmostEqual(v["C_R"]["value"][0], 0.55, delta=0.005)

    def test_a_value_of_zero_is_settled(self):
        def make(k):
            x, n = self.random.uniform(0, 30, 1200), self.random.uniform(0, 10, 1200)
            return dict(time=np.arange(1200.0), x=x, n=n, z=2 * n + np.interp(x, X, [3, 0, -1.5, -4]) + self.random.normal(0, 0.2, 1200))
        v = self.limit_job('{"z": 2 * u["n"] + cal.curve("C_CURVE", u["x"])}', make, [{"name": "C_CURVE", "x": X, "start": [0] * 4}],
                           {"z": {"channel": "z", "tolerance": 1}}, ("0 500", "-100 100"))["C_CURVE"]
        self.assertLess(max(v["plus_minus"]), 0.1)

    def test_two_limits_do_not_take_over_from_each_other(self):
        for high in (150, 300):
            def make(k):
                x, n = self.random.uniform(0, 30, 2000), self.random.uniform(0, 100, 2000)
                y = np.minimum(np.minimum(np.interp(n, [0, 50, 100], [0, 100, 250]), 140), np.interp(x, X, [276, 252, 186, 108]))
                return dict(time=np.arange(2000.0), x=x, n=n, z=y + self.random.normal(0, 1, 2000))
            v = self.limit_job('{"z": np.minimum(np.minimum(np.interp(u["n"], [0, 50, 100], [0, 100, 250]), cal["C_LIMIT"]), cal.curve("C_CURVE", u["x"]))}', make,
                               [{"name": "C_CURVE", "x": X, "start": [240] * 4}, {"name": "C_LIMIT", "start": high}], {"z": {"channel": "z", "tolerance": 6}})
            self.assertAlmostEqual(v["C_LIMIT"]["value"][0], 140, delta=1)
            self.assertAlmostEqual(v["C_CURVE"]["value"][3], 108, delta=2)

    def test_the_share_inside_is_100_only_when_all_are(self):
        self.assertEqual([calfit.share_inside(a) for a in (1, 0.99999, 0.5)], ["100%", "99.9%", "50.0%"])

    def test_a_cell_behind_a_limit_is_only_bounded(self):
        def make(k):
            x = self.random.uniform(0, 30, 2000)
            return dict(time=np.arange(2000.0), x=x, n=x, z=np.minimum(np.interp(x, X, [0, 40, 90, 180]), 100) + self.random.normal(0, 1, 2000))
        v = self.limit_job('{"z": np.minimum(cal.curve("C_CURVE", u["x"]), 100 + 0 * cal["C_C"])}'.replace(" + 0 * cal[\"C_C\"]", ""), make,
                           [{"name": "C_CURVE", "x": X, "start": [0, 40, 90, 400]}], {"z": {"channel": "z", "tolerance": 3}})["C_CURVE"]
        self.assertTrue(v["value"][3] > 150)
        np.testing.assert_allclose(v["value"][:3], [0, 40, 90], atol=2)

    def test_data_that_only_some_recordings_have(self):
        for k in range(5):
            x = self.random.uniform(0, 10, 200) + (20 if k % 2 else 0)
            self.csv(f"r{k}.csv", time=np.arange(200.0), x=x, z=2 * x)
        model = 'def predict(u, cal):\n    return {"z": cal.curve("C_CURVE", u["x"])}\n'
        job = self.job(model, step_s=1.0, signals={"x": "x"}, check="r4.csv", compare={"z": {"channel": "z", "tolerance": 1}},
                       fit=[{"name": "C_CURVE", "x": X, "start": 5}])
        with unittest.mock.patch.object(calfit, "MIN_CELL_RECORDINGS", 2):
            code, out = self.run_tool("fit", job)
        self.assertEqual(code, 0, out)
        for k in range(7):
            g = np.repeat([0, 1 if k != 2 else 2], 100)
            self.csv(f"r{k}.csv", time=np.arange(200.0), g=g, z=np.where(g == 2, 10.0, 5.0) + self.random.normal(0, 0.1, 200))
        model = 'import numpy as np\ndef predict(u, cal):\n    return {"z": np.where(u["g"] == 2, cal["C_C"], cal["C_BYTE"])}\n'
        code, out = self.run_tool("fit", self.job(model, step_s=1.0, signals={"g": {"channel": "g", "hold": True}}, check="r6.csv",
                                                  compare={"z": {"channel": "z", "tolerance": 1}}, fit=[{"name": "C_C", "start": 9.9}, {"name": "C_BYTE", "start": 4}]))
        self.assertEqual(code, 0, out)
        v = self.result()["values"]
        self.assertEqual((v["C_C"]["flag"], v["C_BYTE"]["flag"]), (["check"], [""]))

    def test_mistakes_in_the_job_are_refused(self):
        rows = [[truth(x, y) for x in X] for y in Y]
        self.assertIn("a list per x point", self.run_tool("fit", self.map_job(start=rows))[1])
        for change, words in (({"step_s": "1"}, "step_s has to be"), ({"compare": {"z": "z"}}, "compare.z needs an object"), ({"signals": {"x": {"hold": True}}}, "signals.x needs"),
                              ({"fit": ["C_MAP", {"name": "C_MAP", "max": 2}]}, "C_MAP is in fit twice"), ({"fit": [{"name": "C_MAP", "min": "1"}]}, "min has to be"), ({"a2l": "no.a2l"}, "no.a2l"),
                              ({"out": 5}, "out has to be"), ({"recordings": 5}, "recordings has to be"), ({"fit": [{"name": "C_MAP", "x": 5}]}, "x has to be a list"),
                              ({"fit": [{"name": "C_C", "start": None}]}, "not a number"),
                              ({"fit": [{"name": "C_MAP", "x": X, "y": Y, "start": [[1, 2, 3], [1, 2]]}]}, "C_MAP: start is not")):
            job = self.map_job()
            job.write_text(json.dumps({**json.loads(job.read_text(encoding="utf-8")), **change}), encoding="utf-8")
            code, out = self.run_tool("fit", job)
            self.assertEqual(code, 2)
            self.assertIn(words, out)
            self.assertNotIn("Traceback", out)
        self.assertIn("unknown keys in fit: maximum", self.run_tool("fit", self.line_job({"name": "C_C", "start": 5, "maximum": 5}))[1])

    def test_a_falling_axis_of_a_table_that_is_only_read_is_refused(self):
        (self.dir / "a.dcm").write_text("KONSERVIERUNG_FORMAT 2.0\nKENNLINIE C_CURVE 3\nST/X 20 10 0\nWERT 1 2 3\nEND\n", encoding="utf-8")
        model = 'def predict(u, cal):\n    return {"z": cal["C_C"] * u["x"]' + "%s}\n"
        self.assertEqual(self.run_tool("fit", self.line_job({"name": "C_C", "start": 5}, start="a.dcm", model=model % ""))[0], 0)
        self.assertIn("C_CURVE", self.run_tool("fit", self.line_job({"name": "C_C", "start": 5}, start="a.dcm", model=model % ' + cal.curve("C_CURVE", u["x"])'))[1])

    def test_a_plain_number_as_state_works_with_recordings_of_different_length(self):
        job = self.line_job({"name": "C_C", "start": 5}, model='def start(u, measured, cal):\n    return {"n": 0.0}\n'
                            'def step(u, x, cal, dt):\n    return {"n": 0.0}, {"z": cal["C_C"] * u["x"] + x["n"]}\n')
        self.csv("r0.csv", time=np.arange(50.0), x=np.arange(50.0), z=np.arange(50.0))
        self.assertEqual(self.run_tool("fit", job)[0], 0)

    def test_a_kept_start_value_outside_the_a2l_limits_stops_the_fit(self):
        code, text = self.run_tool("fit", self.map_job(start=900))
        self.assertEqual(code, 2)
        self.assertIn("outside the A2L limits", text)

    def test_swapped_axes_are_refused(self):
        text = (self.dir / "ecu.a2l").read_text(encoding="utf-8")
        axis = " /begin AXIS_DESCR STD_AXIS I CM_ID {} 0 0xFF /end AXIS_DESCR"
        (self.dir / "ecu.a2l").write_text(text.replace("CM_ID -100 400 /end", "CM_ID -100 400" + axis.format(3) + axis.format(4) + " /end", 1), encoding="utf-8")
        self.assertIn("swapped", self.run_tool("fit", self.map_job())[1])

    # Keeping the held-out recordings honest

    def test_fit_does_not_use_the_held_out_recording(self):
        job = self.map_job()
        self.run_tool("fit", job, "--quick")
        first = json.loads((self.dir / "calibration/fit.json").read_text(encoding="utf-8"))
        self.csv("r4.csv", time=np.arange(400.0), x=np.full(400, 5.0), y=np.full(400, 1.0), z=np.full(400, 1e6))
        self.run_tool("fit", job, "--quick")
        second = json.loads((self.dir / "calibration/fit.json").read_text(encoding="utf-8"))
        self.assertEqual(first["values"], second["values"])

    def test_check_refuses_a_quick_or_outdated_fit_and_counts_the_looks(self):
        job = self.map_job()
        self.run_tool("fit", job, "--quick")
        self.assertIn("--quick", self.run_tool("check", job)[1])
        self.run_tool("fit", job)
        self.run_tool("check", job)
        self.run_tool("check", job)
        report = self.dir / "calibration/report.md"
        self.assertIn("scored for 1 version(s)", report.read_text(encoding="utf-8"))
        (self.dir / "model.py").write_text(MAP_MODEL + "# changed\n", encoding="utf-8")
        code, text = self.run_tool("check", job)
        self.assertEqual(code, 2)
        self.assertIn("run fit again", text)
        self.run_tool("fit", job)
        self.run_tool("check", job)
        self.assertIn("scored for 2 version(s)", report.read_text(encoding="utf-8"))

    def test_a_gap_and_a_unix_clock_survive_in_the_curves(self):
        job = self.map_job()
        x, y = self.random.uniform(0, 20, 400), self.random.uniform(0, 2, 400)
        t = 1.7e9 + np.arange(400.0) + np.where(np.arange(400) < 200, 0, 50)
        np.savetxt(self.dir / "r4.csv", np.stack([t, x, y, truth(x, y)], 1), delimiter=",", header="time,x,y,z", comments="", fmt="%.12g")
        self.run_tool("fit", job)
        self.run_tool("check", job)
        self.assertEqual(sorted(p.name for p in (self.dir / "calibration/check").iterdir()), ["r4-part2.csv", "r4.csv"])
        self.assertEqual(np.loadtxt(self.dir / "calibration/check/r4-part2.csv", delimiter=",", skiprows=1)[0, 0], 1.7e9 + 250)

    def test_the_same_recording_under_two_names_is_refused(self):
        job = self.map_job()
        (self.dir / "r9.csv").write_bytes((self.dir / "r4.csv").read_bytes())
        code, text = self.run_tool("fit", job)
        self.assertEqual(code, 2)
        self.assertIn("the same recording", text)

    def test_without_check_the_job_stops_and_proposes_one(self):
        job = self.map_job()
        job.write_text(job.read_text(encoding="utf-8").replace('"check": "r4.csv", ', ""), encoding="utf-8")
        code, text = self.run_tool("fit", job)
        self.assertEqual(code, 2)
        self.assertRegex(text, r'random pick: \["r\d.csv"\]')

    def test_looks_are_counted_per_recording(self):
        job = self.map_job()
        self.run_tool("fit", job)
        self.run_tool("check", job)
        job.write_text(job.read_text(encoding="utf-8").replace('"check": "r4.csv"', '"check": ["r3.csv", "r4.csv"]'), encoding="utf-8")
        self.run_tool("fit", job)
        self.run_tool("check", job)
        self.assertEqual(self.result("result.json")["looks"], 2)
        job.write_text(job.read_text(encoding="utf-8").replace('["r3.csv", "r4.csv"]', '"r3.csv"'), encoding="utf-8")
        self.assertIn("r4.csv was held out and scored before", self.run_tool("fit", job)[1])

    def test_a_model_changed_during_the_fit_is_noticed(self):
        job = self.map_job()
        with unittest.mock.patch.object(calfit, "ProcessPoolExecutor", side_effect=self.pool_that_edits(self.dir / "model.py")):
            self.assertIn("changed during the fit", self.run_tool("fit", job, "--quick")[1])

    @staticmethod
    def pool_that_edits(model):
        real = calfit.ProcessPoolExecutor

        def make(*args, **kwargs):
            model.write_text(MAP_MODEL + "# edited\n", encoding="utf-8")
            return real(*args, **kwargs)
        return make

    def test_another_job_does_not_replace_the_results(self):
        job = self.map_job()
        self.run_tool("fit", job, "--quick")
        other = self.dir / "other.json"
        other.write_text(job.read_text(encoding="utf-8"), encoding="utf-8")
        self.assertIn("results of ../job.json", self.run_tool("fit", other, "--quick")[1])

    def test_check_notices_a_changed_fit_recording_and_a_new_fit_clears_old_results(self):
        job = self.map_job()
        self.run_tool("fit", job)
        self.assertEqual(self.run_tool("check", job)[0], 0)
        self.csv("r0.csv", time=np.arange(400.0), x=np.full(400, 5.0), y=np.full(400, 1.0), z=np.full(400, 50.0))
        self.assertIn("run fit again", self.run_tool("check", job)[1])
        self.run_tool("fit", job)
        self.assertFalse((self.dir / "calibration/calibration.dcm").exists())

    def test_a_mostly_empty_held_out_recording_is_not_scored(self):
        job = self.map_job()
        self.run_tool("fit", job)
        rows = [f"{t},{5 if t < 50 else ''},1,30" for t in range(400)]
        (self.dir / "r4.csv").write_text("time,x,y,z\n" + "\n".join(rows), encoding="utf-8")
        self.run_tool("fit", job)
        code, text = self.run_tool("check", job)
        self.assertEqual(code, 2)
        self.assertIn("no value of x for 88%", text)

    # Recordings

    def recording(self, text, signals, step=1.0):
        path = self.dir / "one.csv"
        path.write_text(text, encoding="utf-8")
        return calfit.load_recording(path, {"step_s": step, "signals": signals, "compare": {"m": {"channel": "m"}}})[0]

    def test_a_gap_splits_the_recording(self):
        rows = [f"{t},{t},1" for t in [*range(20), *range(100, 130)]]
        parts = self.recording("time,a,m\n" + "\n".join(rows), {"a": {"channel": "a"}})
        self.assertEqual([(p["t"][0], p["t"][-1]) for p in parts], [(0, 19), (100, 129)])

    def test_units_row_semicolons_and_decimal_commas(self):
        rows = [f"{t},0;{t},5;1,0" for t in range(20)]
        parts = self.recording('"time";"a";"m"\ns;V;K\n' + "\n".join(rows), {"a": {"channel": "a"}})
        self.assertEqual(parts[0]["u"]["a"][:3].tolist(), [0.5, 1.5, 2.5])

    def test_a_late_decimal_comma_and_quoted_numbers_are_read_and_text_is_refused(self):
        rows = [f"{t};{t}" + (",5" if t > 500 else "") + ";\"1\"" for t in range(600)]
        part = self.recording("time;a;m\n" + "\n".join(rows), {"a": {"channel": "a"}})[0]
        self.assertEqual((len(part["t"]), part["u"]["a"][-1]), (600, 599.5))
        with self.assertRaisesRegex(calfit.JobError, "row 21"):
            self.recording("time,a,m\n" + "\n".join(f"{t},{t if t != 19 else 'bad'},1" for t in range(40)), {"a": {"channel": "a"}})

    def test_a_signal_logged_only_on_change_is_held_to_the_end(self):
        rows = [f"{t},{ {0: 1, 10: 2, 150: 3}.get(t, '')},1" for t in range(200)]
        part = self.recording("time,gear,m\n" + "\n".join(rows), {"gear": {"channel": "gear", "hold": True}})[0]
        self.assertEqual((len(part["t"]), part["u"]["gear"][149], part["u"]["gear"][199]), (200, 2, 3))

    def test_holes_of_a_held_signal_are_mentioned_and_split_when_nothing_else_is_logged(self):
        path = self.dir / "one.csv"
        rows = [f"{t},{'' if 200 <= t < 400 else 1},{t}" for t in range(600)]
        path.write_text("time,i,m\n" + "\n".join(rows), encoding="utf-8")
        job = {"step_s": 1.0, "signals": {"i": {"channel": "i", "hold": True}}, "compare": {"m": {"channel": "m"}}}
        self.assertIn("i has no value for 201 s after 199 s", calfit.load_recording(path, job)[2])
        path.write_text("time,i,m\n" + "\n".join(row for k, row in enumerate(rows) if not 200 <= k < 400), encoding="utf-8")
        job["compare"]["m"]["hold"] = True
        self.assertEqual(len(calfit.load_recording(path, job)[0]), 2)

    def test_a_stray_time_stamp_is_refused_and_a_fine_step_is_not(self):
        rows = "\n".join(f"{t},1,1" for t in range(1800))
        self.assertGreater(len(self.recording("time,a,m\n" + rows, {"a": {"channel": "a"}}, step=0.001)[0]["t"]), 1.7e6)
        with self.assertRaisesRegex(calfit.JobError, "stray"):
            self.recording("time,a,m\n" + rows + "\n3000000,1,1", {"a": {"channel": "a"}})

    def test_a_fast_input_stays_in_step_with_a_slow_output(self):
        for rate in (2, 3, 10):
            fast = np.arange(0, 400 + 1e-9, 1 / rate)
            value = np.sin(fast / 7) + fast / 100
            rows = [f"{t:.9g},{v:.12g},{v if i % rate == 0 else '-'}" for i, (t, v) in enumerate(zip(fast, value))]
            part = self.recording("time,a,m\n" + "\n".join(rows), {"a": {"channel": "a"}})[0]
            np.testing.assert_allclose(part["u"]["a"], np.append(0, part["m"]["m"][1:]), atol=4e-3)  # half a fast sample of shift gives 0.03

    def test_a_held_signal_is_not_late_with_unix_time(self):
        for start in (0, 1700000000.1, 1700000000.123):
            for step in (0.1, 0.01):
                gear = np.arange(700) // 7 % 5
                rows = [f"{start + k * step:.6f},{g},1" for k, g in enumerate(gear)]
                part = self.recording("time,gear,m\n" + "\n".join(rows), {"gear": {"channel": "gear", "hold": True}}, step=step)[0]
                self.assertEqual(part["u"]["gear"].tolist(), gear.tolist())

    def test_a_state_is_unknown_after_a_hole_until_its_next_sample(self):
        rows = [f"{t},{t},{ {0: 1, 200: 5}.get(t, '')},1" for t in range(300) if not 100 <= t < 150]
        parts = self.recording("time,a,gear,m\n" + "\n".join(rows), {"a": {"channel": "a"}, "gear": {"channel": "gear", "hold": True}})
        self.assertEqual([(p["t"][0], p["t"][-1], set(p["u"]["gear"])) for p in parts], [(0, 99, {1}), (200, 299, {5})])

    def test_a_slow_channel_does_not_hide_a_hole(self):
        rows = []
        for k in range(2000):
            if not 1000 <= k < 1030:
                rows.append(f"{k / 10},{k},{ {0: 1, 1500: 2}.get(k, '')},{k if k % 10 == 0 else ''}")
        parts = self.recording("time,a,gear,m\n" + "\n".join(rows), {"a": {"channel": "a"}, "gear": {"channel": "gear", "hold": True}}, step=0.1)
        self.assertEqual([round(p["t"][0], 1) for p in parts], [0, 150])
        # Two slow channels that are logged a little apart have no holes.
        rows = [f"{k // 2 + (k % 2) * 0.001},{k if k % 2 else ''},{'' if k % 2 else k}" for k in range(400)]
        self.assertEqual(len(self.recording("time,a,m\n" + "\n".join(rows), {"a": {"channel": "a"}}, step=0.01)), 1)

    def test_a_short_dropout_of_the_fastest_channel_is_no_hole(self):
        rows = [f"{k / 10},{k if k % 10 == 0 else ''},{ {0: 1, 1000: 2, 3500: 3}.get(k, '')},{'' if 2001 <= k < 2006 else k}" for k in range(5000)]
        parts = self.recording("time,a,gear,m\n" + "\n".join(rows), {"a": {"channel": "a"}, "gear": {"channel": "gear", "hold": True}}, step=0.1)
        self.assertEqual(len(parts), 1)
        self.assertEqual(sorted(set(parts[0]["u"]["gear"])), [1, 2, 3])

    def test_a_lost_sample_is_no_hole(self):
        gear = {0: 1, 500: 2, 9000: 3}
        rows = [f"{k / 10},{k if k % 10 == 0 and k not in (1000, 4000) else ''},{gear.get(k, '')},{k if k % 10 == 0 and k not in (1000, 4000) else ''}" for k in range(10000)]
        parts = self.recording("time,a,gear,m\n" + "\n".join(rows), {"a": {"channel": "a"}, "gear": {"channel": "gear", "hold": True}}, step=0.1)
        self.assertEqual((len(parts), sorted(set(parts[0]["u"]["gear"]))), (1, [1, 2, 3]))

    def test_csv_time_column_and_width(self):
        path = self.dir / "one.csv"
        for text, words in ((",time,q\n0,0.00,1\n1,0.01,1\n", "may be a row number"), ("time,q\nms,A\n0,1\n", "in seconds"), ("time,q\n0,1,1,6\n", "more cells")):
            path.write_text(text, encoding="utf-8")
            with self.assertRaisesRegex(calfit.JobError, words):
                calfit.read_csv(path, ["q"], {})
        path.write_text(",time,q\n0,0.00,1\n1,0.01,1\n", encoding="utf-8")
        self.assertEqual(calfit.read_csv(path, ["q"], {"time": "time"})["q"][0].tolist(), [0, 0.01])
        path.write_text("time;q;e\n0;1.200;1,5\n", encoding="utf-8")
        self.assertIn("1.200", calfit.read_csv(path, ["q"], {})[None])

    def test_csv_that_cannot_be_right(self):
        path = self.dir / "one.csv"
        for text, words in (("time,q\n0,0\n1,0,75\n", "row 3: more cells"), ("time [ms],q\n0,1\n", "is in ms"), ("time_ms,q\n0,1\n", "is in ms"), ("", "no column names")):
            path.write_text(text, encoding="utf-8")
            with self.assertRaisesRegex(calfit.JobError, words):
                calfit.read_csv(path, ["q"], {})
        path.write_text("time\tq\n0\t1,5\n", encoding="utf-16")
        self.assertEqual(calfit.read_csv(path, ["q"], {})["q"][1].tolist(), [1.5])

    def test_nothing_is_made_up_for_a_slow_output_after_a_pause(self):
        rows = [f"{k},{k},{k * k if k % 60 == 0 else ''}" for k in range(1000) if not 305 <= k < 410]
        parts = self.recording("time,a,m\n" + "\n".join(rows), {"a": {"channel": "a"}})
        self.assertEqual([p["t"][0] for p in parts], [0, 420])
        self.assertEqual([p["start"]["m"] for p in parts], [0, 420 ** 2])
        for p in parts:
            np.testing.assert_array_equal(p["t"][np.isfinite(p["m"]["m"])] % 60, 0)

    def test_csv_with_an_open_quote(self):
        path = self.dir / "one.csv"
        path.write_text('time;note;q\n0;"ok";1\n1;"abort;1\n2;;1\n3;;1\n', encoding="utf-8")
        with self.assertRaisesRegex(calfit.JobError, "row 3: a quote is not closed"):
            calfit.read_csv(path, ["q"], {})

    def test_two_missing_samples_are_a_hole_everywhere(self):
        for step, every, gone in ((0.1, 0.1, 2), (0.5, 0.5, 2), (1.0, 0.1, 29), (0.2, 0.1, 3)):
            for at in range(300, 340):
                rows = [f"{k * every:.10g},{k},{ {0: 1, 800: 2}.get(k, '')},{k}" for k in range(1000) if not at <= k < at + gone]
                parts = self.recording("time,a,gear,m\n" + "\n".join(rows), {"a": {"channel": "a"}, "gear": {"channel": "gear", "hold": True}}, step=step)
                held = parts[0]["t"][-1]
                self.assertLess(held, (at + 1) * every + step)

    def test_csv_text_columns_do_no_harm(self):
        path = self.dir / "one.csv"
        path.write_bytes("time;note;q\n0;warm\u2026up;1\n1;;2\n".encode("cp1252"))
        self.assertEqual(calfit.read_csv(path, ["q"], {})["q"][1].tolist(), [1, 2])
        path.write_text("time\tnote\tq\n0\trows 3,4\t1,200\n", encoding="utf-8")
        self.assertIn("decimal comma", calfit.read_csv(path, ["q"], {})[None])

    def test_time_units_and_thousands_points(self):
        path = self.dir / "one.csv"
        for head, units in (("Time (milliseconds)", ""), ("time_msecs", ""), ("Zeit [Minuten]", ""), ("time", "Milliseconds;-\n"), ("time", "ms;-\n"), ("time_ms", "x;-\n")):
            path.write_text(f"{head};q\n{units}0;1\n", encoding="utf-8")
            with self.assertRaisesRegex(calfit.JobError, "has to be in seconds"):
                calfit.read_csv(path, ["q"], {})
        for head in ("time", "t_s", "Time (seconds)", "times", "Zeit in s"):
            path.write_text(f"{head};q\ns;-\n0;950\n1;1.600\n", encoding="utf-8")
            self.assertIn("1.600", calfit.read_csv(path, ["q"], {})[None])
        path.write_text("time;q\n0;950\n1;1.600\n2;0.5\n", encoding="utf-8")
        self.assertNotIn(None, calfit.read_csv(path, ["q"], {}))
        path.write_text("time,a,m\n" + "\n".join(f"{500 * k},1,1" for k in range(20)), encoding="utf-8")
        self.assertIn("is the time in seconds", calfit.load_recording(path, {"step_s": 0.5, "signals": {"a": {"channel": "a"}}, "compare": {"m": {"channel": "m"}}})[2])

    def test_an_a2l_that_does_not_end_is_refused_quickly(self):
        for text in ('"a\\' * 20000, "/* " * 20000):
            with self.assertRaisesRegex(calfit.JobError, "does not end"):
                calfit.a2l_blocks(text)

    def test_bursts_and_many_dropouts(self):
        signals = {"a": {"channel": "a"}, "gear": {"channel": "gear", "hold": True}}
        rows = [f"{k // 10 / 10 + (k % 10) * 1e-4:.4f},{k},{1 if k == 0 else ''},1" for k in range(3000)]
        self.assertEqual(len(self.recording("time,a,gear,m\n" + "\n".join(rows), signals, step=0.25)), 1)
        rows = [f"{k / 100:.2f},{k},{1 if k % 3000 == 10 else ''},1" for k in range(200000) if k % 50 > 5]
        begun = time.monotonic()
        self.recording("time,a,gear,m\n" + "\n".join(rows), signals, step=0.01)
        self.assertLess(time.monotonic() - begun, 5)

    def test_csv_values_of_old_windows_tools(self):
        path = self.dir / "one.csv"
        path.write_text("time,x,y\n0,1,2\n1,2,-1.#IND\n2,3,1.#QNAN\n3,#N/A,4\n", encoding="utf-8")
        v = calfit.read_csv(path, ["x", "y"], {})
        np.testing.assert_array_equal(v["y"][1], [2, np.nan, np.nan, 4])

    def test_the_mean_with_unix_time(self):
        t = 1.8e9 + np.arange(5000) / 1000
        self.assertLess(np.abs(calfit.on_grid(t, np.full(5000, 1000.0), 1.8e9 + np.arange(400) / 100, 0.01, False, None) - 1000).max(), 1e-6)

    def test_a_state_logged_just_before_a_pause_does_not_cross_it(self):
        rows = [(k, k, "", 1) for k in range(60)] + [(59.5, "", 3, "")] + [(k, k, "", 1) for k in range(120, 200)] + [(160, "", 4, "")]
        rows = sorted(rows + [(0, "", 1, "")], key=lambda a: a[0])
        parts = self.recording("time,a,gear,m\n" + "\n".join(",".join(map(str, a)) for a in rows), {"a": {"channel": "a"}, "gear": {"channel": "gear", "hold": True}})
        self.assertEqual([p["t"][0] for p in parts], [0, 160])

    def test_a_state_logged_just_before_the_first_sample_counts(self):
        rows = [(0, "", 3, "")] + [(k + 0.005, k, "", 1) for k in range(60)] + [(119.99, "", 4, "")] + [(k + 0.005, k, "", 1) for k in range(120, 200)]
        parts = self.recording("time,a,gear,m\n" + "\n".join(",".join(map(str, a)) for a in rows), {"a": {"channel": "a"}, "gear": {"channel": "gear", "hold": True}})
        self.assertEqual([(round(p["t"][0]), p["u"]["gear"][0]) for p in parts], [(0, 3), (120, 4)])

    def test_only_the_imported_helper_files_count(self):
        for name, text in {"model": "import numpy as np\nfrom maths import f\n", "maths": "import deep.er\n", "plot": "1", "er": "1"}.items():
            (self.dir / f"{name}.py").write_text(text)
        (self.dir / "deep").mkdir()
        (self.dir / "deep" / "er.py").write_text("1")
        self.assertEqual([f.relative_to(self.dir.resolve()).as_posix() for f in calfit.helper_files(self.dir / "model.py")], ["deep/er.py", "maths.py", "model.py"])

    def test_a_state_has_no_weak_range_between_its_values(self):
        part = {"name": "a", "u": {"gear": np.repeat([1.0, 3.0], [500, 4]), "x": np.append(np.linspace(0, 1, 503), 9)}, "m": {"z": np.zeros(504)}}
        rows =calfit.weak_ranges([{**part, "covered": np.isfinite(part["m"]["z"])}], {"a": {"z": np.append(np.zeros(503), 90.0)}}, {"signals": {"gear": 0, "x": 0}, "compare": {"z": {"tolerance": 1}}})
        self.assertEqual([(r["signal"], r["from"], r["to"], bool(r["rmse"])) for r in rows][:1], [("gear", 3, 3, True)])
        self.assertEqual(sum(r["signal"] == "x" for r in rows), 4)

    def test_extended_limits_hold_for_a_kept_value(self):
        path = self.dir / "e.a2l"
        path.write_text(A2L.replace("0 3 READ_ONLY", "0 3 EXTENDED_LIMITS -5 30"), encoding="utf-8")
        self.assertIn((-5, 30), [c.widest for c in calfit.read_a2l(path)[0].values()])

    def test_the_row_in_a_message_is_the_line_of_the_file(self):
        with self.assertRaisesRegex(calfit.JobError, "row 6: .*ERR"):
            self.recording("time,a,m\n# one\n\n0,1,1\n1,1,1\n2,ERR,1\n", {"a": {"channel": "a"}})

    def test_a_state_is_not_held_across_a_pause_of_everything(self):
        path = self.dir / "one.csv"
        path.write_text("time,gear,a,m\n" + "\n".join(f"{k / 10},1,1,1" for k in range(6000) if not 3000 < k < 3600), encoding="utf-8")
        note = calfit.load_recording(path, {"step_s": 0.1, "signals": {"a": {"channel": "a"}, "gear": {"channel": "gear", "hold": True}}, "compare": {"m": {"channel": "m"}}})[2]
        self.assertNotIn("was held", note)

    def test_a_data_type_in_place_of_the_layout(self):
        path = self.dir / "e.a2l"
        path.write_text(A2L.replace("RL_B 0 CM_LIN", "UBYTE 0 CM_LIN"), encoding="utf-8")
        self.assertIsNone(calfit.read_a2l(path)[0]["C_BYTE"].why_not())

    def test_a_constant_stretch_keeps_its_exact_value(self):
        for every in (0.1, 0.01):
            time = np.round(np.arange(0, 600, every), 2) + 0.3
            value = np.where(time % 60 < 30, 90.0, 20.0)
            grid = time[0] + 0.1 * np.arange(5999)
            out = calfit.on_grid(time, value, grid, 0.1, False, None)
            self.assertLess(np.mean(~np.isin(out, [90, 20])), 0.01)
            self.assertFalse(np.any(out > 90))

    def test_one_huge_sample_does_not_touch_the_others(self):
        for every, step in ((0.1, 0.1), (0.01, 0.1)):
            time = np.arange(0, 20, every)
            value = np.round(np.sin(time), 3)
            broken = value.copy()
            broken[len(time) // 2] = 3.4028235e38
            grid = np.arange(0, 20, step)
            right, out = (calfit.on_grid(time, v, grid, step, False, None) for v in (value, broken))
            away = np.abs(grid - 10) > 0.15
            np.testing.assert_allclose(out[away], right[away], atol=1e-12)
            np.testing.assert_allclose(right[away], np.sin(grid[away]), atol=0.002)

    def test_a_shift_below_one_integer_step_is_in_the_plus_minus(self):
        def make(k):
            x = self.random.uniform(5, 15, 400)
            return dict(time=np.arange(400.0), x=x, n=x, z=6.2 * 0.3 * x + 5.2 + self.random.normal(0, 0.05, 400))
        v = self.limit_job('{"z": cal["C_BYTE"] * 0.3 * u["x"] + cal["C_LIMIT"]}', make, [{"name": "C_BYTE", "start": 10}, {"name": "C_LIMIT", "start": 20}],
                           {"z": {"channel": "z", "tolerance": 1}}, ("RL_F 0 CM_ID 0 3 READ_ONLY", "RL_B 0 CM_ID 0 200"))
        self.assertEqual(v["C_LIMIT"]["value"], [6])
        self.assertGreaterEqual(v["C_LIMIT"]["plus_minus"][0], 0.8)

    def test_a_gear_the_fit_never_saw_is_named(self):
        gears = lambda k: self.random.choice([1, 2, 3, 4, 5] if k == 6 else [1, 2, 4, 5], 400).astype(float)
        for k in range(7):
            n = gears(k)
            self.csv(f"r{k}.csv", time=np.arange(400.0), x=np.ones(400), n=n, z=3 + n + self.random.normal(0, 0.1, 400))
        (self.dir / "ecu.a2l").write_text(A2L, encoding="utf-8")
        job = self.job('def predict(u, cal):\n    return {"z": cal["C_C"] * u["x"] + u["n"]}\n', step_s=1.0, signals={"x": "x", "n": {"channel": "n", "hold": True}}, check="r6.csv",
                       compare={"z": {"channel": "z", "tolerance": 1}}, fit=[{"name": "C_C", "start": 5}])
        self.assertEqual(self.run_tool("fit", job)[0], 0)
        code, out = self.run_tool("check", job)
        self.assertEqual(code, 0, out)
        report = (self.dir / "calibration" / "report.md").read_text(encoding="utf-8")
        self.assertIn("n: the held-out recordings have 3, which no recording of the fit has", report)
        self.assertIn("Of n only 1, 2, 4, 5 were recorded.", report)

    def test_a_table_read_only_in_start_is_fitted(self):
        for k in range(9):
            n = np.full(300, self.random.uniform(0, 100))
            x = self.random.normal(0, 1, 300)
            z = np.interp(n, [0, 50, 100], [10, 40, 50]) + np.append(0, np.cumsum(x)[:-1]) / 20 + self.random.normal(0, 0.1, 300)
            self.csv(f"r{k}.csv", time=np.arange(300.0), x=x, n=n, z=z)
        (self.dir / "ecu.a2l").write_text(A2L, encoding="utf-8")
        job = self.job("def start(u, m, cal):\n    return {'s': cal.curve('C_CURVE', u['n'])}\ndef step(u, x, cal, dt):\n    return {'s': x['s'] + u['x'] / cal['C_C']}, {'z': x['s']}\n",
                       step_s=1.0, signals={"x": "x", "n": "n"}, check="r8.csv", compare={"z": {"channel": "z", "tolerance": 1}},
                       fit=[{"name": "C_CURVE", "x": [0, 50, 100], "start": 20}, {"name": "C_C", "start": 10}])
        code, out = self.run_tool("fit", job, "--quick")
        self.assertEqual(code, 0, out)
        v = self.result()["values"]
        np.testing.assert_allclose(v["C_CURVE"]["value"], [10, 40, 50], atol=0.3)
        self.assertNotIn("start value", v["C_CURVE"]["flag"])

    def test_the_edge_of_where_the_model_has_a_number(self):
        def make(k):
            x = np.maximum(self.random.uniform(1, 12, 400), 2)
            return dict(time=np.arange(400.0), x=x, n=x, z=5 * np.sqrt(x - 2) + self.random.normal(0, 0.2, 400))
        v = self.limit_job('{"z": cal["C_C"] * np.sqrt(u["x"] - cal["C_LIMIT"])}', make, [{"name": "C_C", "start": 2}, {"name": "C_LIMIT", "start": 0}], {"z": {"channel": "z", "tolerance": 1}})
        self.assertAlmostEqual(v["C_C"]["value"][0], 5, delta=0.05)
        self.assertAlmostEqual(v["C_LIMIT"]["value"][0], 2, delta=0.05)

    def test_a_recording_shorter_than_ten_steps_is_named(self):
        self.csv("s.csv", time=np.arange(8.0), a=np.arange(8.0), m=np.arange(8.0))
        job = {"step_s": 1.0, "signals": {"a": {"channel": "a"}}, "compare": {"m": {"channel": "m", "tolerance": 1}}}
        with self.assertRaisesRegex(calfit.JobError, "only 8 steps of 1 s long"):
            calfit.load_recording(self.dir / "s.csv", job)

    def test_a_value_beside_its_limit_has_its_own_plus_minus(self):
        def make(k):
            x = self.random.uniform(5, 15, 400)
            return dict(time=np.arange(400.0), x=x, n=x, z=3 * x + 0.04 + self.random.normal(0, 1, 400))
        for start in (0, 2):
            v = self.limit_job('{"z": cal["C_C"] * u["x"] + cal["C_LIMIT"]}', make, [{"name": "C_C", "start": 2, "max": 3, "min": 2.999}, {"name": "C_LIMIT", "start": start}],
                               {"z": {"channel": "z", "tolerance": 3}})
            self.assertLess(v["C_LIMIT"]["value"][0], 0.3)
            self.assertLess(v["C_LIMIT"]["plus_minus"][0], 0.5)

    def test_the_second_of_two_limits_far_away_is_found(self):
        def make(k):
            x = np.clip(np.cumsum(self.random.normal(0, 6, 700)) % 160, 0, 80)
            return dict(time=np.arange(700.0), x=x, n=x, z=np.clip(150 - 2.66 * x, 40, 137) + self.random.normal(0, 0.2, 700))
        v = self.limit_job('{"z": np.clip(cal["C_BYTE"] * -0.1 * u["x"] + cal["C_C"], cal["C_LIMIT"], 1000 * cal["C_R"])}', make,
                           [{"name": "C_BYTE", "start": 10}, {"name": "C_C", "start": 100}, {"name": "C_LIMIT", "start": 0}, {"name": "C_R", "start": 0.4}], {"z": {"channel": "z", "tolerance": 1}})
        self.assertAlmostEqual(v["C_BYTE"]["value"][0], 26.5, delta=0.6)
        self.assertAlmostEqual(v["C_LIMIT"]["value"][0], 40, delta=0.2)
        self.assertAlmostEqual(v["C_R"]["value"][0], 0.137, delta=0.0011)

    def test_a_limit_is_found_whatever_the_unit_of_the_output(self):
        for scale in (0.001, 1):
            def make(k):
                x, n = (np.interp(np.arange(1500), np.arange(0, 1540, 30), self.random.uniform(low, high, 52)) for low, high in ((0, 30), (300, 420)))
                return dict(time=np.arange(1500.0), x=x, n=n, z=scale * n * (np.minimum(np.interp(x, X, [0, 50, 100, 140]), 110) + self.random.normal(0, 1, 1500)))
            v = self.limit_job('{"z": %g * u["n"] * np.minimum(cal.curve("C_CURVE", u["x"]), cal["C_LIMIT"])}' % scale, make,
                               [{"name": "C_CURVE", "x": X, "start": [3, 38, 73, 101]}, {"name": "C_LIMIT", "start": 1000}], {"z": {"channel": "z", "tolerance": 1500 * scale}}, a2l=("0 3 READ_ONLY", "0 1000"))
            self.assertAlmostEqual(v["C_LIMIT"]["value"][0], 110, delta=1, msg=v)

    def test_a_lower_limit_that_took_over_from_the_upper_one_is_let_go(self):
        for seed in range(3):
            self.random = np.random.default_rng(seed)
            def make(k):
                x = np.interp(np.arange(1500), np.arange(0, 1540, 30), self.random.uniform(0, 50, 52))
                return dict(time=np.arange(1500.0), x=x, n=x, z=np.clip(4.37 * x, 12, 73) + self.random.normal(0, 1, 1500))
            v = self.limit_job('{"z": np.clip(cal["C_C"] * u["x"], cal["C_LIMIT"], cal.block("C_MAP", 0))}', make,
                               [{"name": "C_C", "start": 1, "max": 20}, {"name": "C_MAP", "start": [500]}, {"name": "C_LIMIT", "start": 0}], {"z": {"channel": "z", "tolerance": 10}},
                               a2l=("0 3 READ_ONLY", "-100 100"), block=1)
            self.assertAlmostEqual(v["C_C"]["value"][0], 4.37, delta=0.1, msg=v)
            self.assertAlmostEqual(v["C_MAP"]["value"][0], 73, delta=1)

    def test_two_far_limits_in_one_block_are_found(self):
        for seed in range(4):
            self.random = np.random.default_rng(seed)
            def make(k):
                x = np.interp(np.arange(800), np.arange(0, 840, 40), self.random.uniform(-100, 100, 21))
                return dict(time=np.arange(800.0), x=x, n=x, z=np.clip(0.8 * x + 3, -35, 50) + self.random.normal(0, 0.5, 800))
            v = self.limit_job('{"z": np.clip(0.1 * cal["C_C"] * u["x"] + cal["C_BYTE"], cal.block("C_LIMIT", 0), cal.block("C_LIMIT", 1))}', make,
                               [{"name": "C_LIMIT", "start": [-300, 300]}, {"name": "C_C", "start": 4}, {"name": "C_BYTE", "start": 0.5}], {"z": {"channel": "z", "tolerance": 2}},
                               a2l=("VALUE 0x10 RL_F 0 CM_ID 0 3 READ_ONLY", "VAL_BLK 0x10 RL_F 0 CM_ID -300 300 NUMBER 2"))
            np.testing.assert_allclose(v["C_LIMIT"]["value"], [-35, 50], atol=0.5)
            self.assertAlmostEqual(v["C_C"]["value"][0], 8, delta=0.05)

    def test_an_output_that_ends_early_does_not_spoil_the_recording(self):
        t = np.arange(600.0)
        self.csv("e.csv", time=t, a=np.sin(t), m=np.cos(t), k=np.where(t < 250, t, np.nan))
        job = {"step_s": 1.0, "signals": {"a": {"channel": "a"}}, "compare": {n: {"channel": n, "tolerance": 1} for n in ("m", "k")}}
        parts, kept, note = calfit.load_recording(self.dir / "e.csv", job)
        self.assertEqual((len(parts), kept), (1, 1))
        self.assertIn("k was measured for only 42% of 600 s", note)
        self.assertNotIn("could be used", note)
        self.assertEqual(int(np.isfinite(parts[0]["m"]["k"]).sum()), 249)  # the first one is where the model starts

    def test_a_full_scale_integer_above_a_rounded_limit(self):
        text = A2L.replace("COEFFS_LINEAR 0.5 -40", "COEFFS_LINEAR 0.390625 0").replace("CM_LIN 0.2 60.3", "CM_LIN 0 99.6")
        self.map_job()
        (self.dir / "ecu.a2l").write_text(text, encoding="utf-8")
        job = json.loads((self.dir / "job.json").read_text())
        job["fit"] = [{"name": "C_BYTE", "start": 99.609375}]
        (self.dir / "job.json").write_text(json.dumps(job))
        self.assertEqual(calfit.Job(str(self.dir / "job.json")).tables["C_BYTE"]["values"].tolist(), [99.6])

    def test_a_kept_integer_beside_its_limit_stays_as_it_was(self):
        for limit, start in ((2147483648, 2147483647), (2147483647, 2147483646)):
            text = A2L.replace("RL_B FNC_VALUES 1 UBYTE", "RL_B FNC_VALUES 1 SLONG").replace("C_BYTE \"\" VALUE 0x10 RL_B 0 CM_LIN 0.2 60.3", f"C_BYTE \"\" VALUE 0x10 RL_B 0 CM_ID -2147483648 {limit}")
            self.map_job()
            (self.dir / "ecu.a2l").write_text(text, encoding="utf-8")
            job = json.loads((self.dir / "job.json").read_text())
            job["fit"] = [{"name": "C_BYTE", "start": start}]
            (self.dir / "job.json").write_text(json.dumps(job))
            self.assertEqual(calfit.Job(str(self.dir / "job.json")).tables["C_BYTE"]["values"].tolist(), [start])

    def test_tables_the_model_does_not_read_cost_nothing(self):
        tables = {f"T{k}": {"x": [], "y": [], "values": np.array([1.0])} for k in range(100000)}
        cal = calfit.Cal(tables, [("T3", (0,))], np.array([[1.0], [2.0]]))
        self.assertEqual(cal["T3"].tolist(), [[1], [2]])
        self.assertEqual((cal["T4"].tolist(), len(cal.v)), ([[1], [1]], 2))

    def test_a_kept_cell_does_not_bend_its_neighbour_through_an_integer(self):
        axis, truth = [0, 10, 20, 30, 40], [100, 110, 120, 130, 140]

        def make(k):
            x = self.random.uniform(0, 40 if k == 0 else 20, 400)
            n = self.random.uniform(-10, 10, 400)
            return dict(time=np.arange(400.0), x=x, n=n, z=np.interp(x, axis, truth) + 15 * n + self.random.normal(0, 0.2, 400))
        v = self.limit_job('{"z": cal.curve("C_CURVE", u["x"]) + cal["C_LIMIT"] * u["n"]}', make, [{"name": "C_CURVE", "x": axis, "start": [100, 110, 120, 180, 200]}, {"name": "C_LIMIT", "start": 5}],
                           {"z": {"channel": "z", "tolerance": 5}}, ("RL_F 0 CM_ID 0 3 READ_ONLY", "RL_B 0 CM_ID 0 200"))
        self.assertEqual(v["C_CURVE"]["flag"][3:], ["start value", "start value"])
        self.assertEqual(v["C_CURVE"]["value"][3:], [180, 200])
        np.testing.assert_allclose(v["C_CURVE"]["value"][:3], truth[:3], atol=0.2)
        self.assertEqual(v["C_LIMIT"]["value"], [15])

    def test_a_csv_without_samples_is_named(self):
        for text in ("time;a\n", "time;a\ns;K\n"):
            (self.dir / "d.csv").write_text(text)
            with self.assertRaisesRegex(calfit.JobError, "a header but no samples"):
                calfit.read_csv(self.dir / "d.csv", ["a"], {})

    def test_floats_beside_an_integer_are_stored_as_the_ecu_holds_them(self):
        def make(k):
            x = self.random.uniform(0, 10, 400)
            return dict(time=np.arange(400.0), x=x, n=x, z=12.345678 * x + 20 + self.random.normal(0, 0.1, 400))
        v = self.limit_job('{"z": cal["C_C"] * u["x"] + cal["C_LIMIT"]}', make, [{"name": "C_C", "start": 5}, {"name": "C_LIMIT", "start": 5}], {"z": {"channel": "z", "tolerance": 1}},
                           ("RL_F 0 CM_ID 0 3 READ_ONLY", "RL_B 0 CM_ID 0 200"))
        gain = v["C_C"]["value"][0]
        self.assertEqual(gain, float(str(np.float32(gain))))

    def test_a_floor_that_starts_below_zero_is_found(self):
        def make(k):
            x = self.random.uniform(0, 60, 400)
            return dict(time=np.arange(400.0), x=x, n=x, z=np.maximum(np.interp(x, [0, 20, 40, 60], [-5, 15, 45, 80]), 25) + self.random.normal(0, 0.5, 400))
        v = self.limit_job('{"z": np.maximum(cal.curve("C_CURVE", u["x"]), cal["C_LIMIT"])}', make, [{"name": "C_CURVE", "x": [0, 20, 40, 60], "start": 50}, {"name": "C_LIMIT", "start": -20}],
                           {"z": {"channel": "z", "tolerance": 4}}, ("0 3 READ_ONLY", "-200 400"))
        self.assertAlmostEqual(v["C_LIMIT"]["value"][0], 25, delta=0.2)

    def test_a_limit_curve_that_starts_level_with_another_limit(self):
        def make(k):
            x, n = self.random.uniform(0, 300, 500), self.random.uniform(0, 100, 500)
            z = np.minimum(np.minimum(0.95 * x, np.interp(n, [0, 50, 100], [280, 230, 150])), 300)
            return dict(time=np.arange(500.0), x=x, n=n, z=z + self.random.normal(0, 1.5, 500))
        v = self.limit_job('{"z": np.minimum(np.minimum(cal["C_LIMIT"] * u["x"], cal.curve("C_CURVE", u["n"])), 300)}', make,
                           [{"name": "C_LIMIT", "start": 1}, {"name": "C_CURVE", "x": [0, 50, 100], "start": 300}], {"z": {"channel": "z", "tolerance": 15}})
        self.assertAlmostEqual(v["C_LIMIT"]["value"][0], 0.95, delta=0.01)
        np.testing.assert_allclose(v["C_CURVE"]["value"], [280, 230, 150], atol=3)

    def test_a_range_without_a_measured_output_is_not_covered(self):
        for k in range(6):
            x = np.linspace(0, 300, 600)
            self.csv(f"r{k}.csv", time=np.arange(600.0), x=x, z=np.where((x > 150) & (k < 5), np.nan, 2 * x + self.random.normal(0, 1, 600)))
        (self.dir / "ecu.a2l").write_text(A2L, encoding="utf-8")
        job = self.job('def predict(u, cal):\n    return {"z": cal["C_C"] * u["x"]}\n', step_s=1.0, signals={"x": "x"}, check="r5.csv", compare={"z": {"channel": "z", "tolerance": 5}}, fit=[{"name": "C_C", "start": 5}])
        self.assertEqual(self.run_tool("fit", job)[0], 0)
        self.assertEqual(self.run_tool("check", job)[0], 0)
        self.assertLess(self.result()["range"]["x"][1], 152)
        self.assertRegex((self.dir / "calibration" / "report.md").read_text(encoding="utf-8"), r"\| x (49|50)(\.\d+)?%")

    def test_an_integer_rounded_onto_its_limit_keeps_its_own_plus_minus(self):
        def make(k):
            x = self.random.uniform(0, 10, 400)
            return dict(time=np.arange(400.0), x=x, n=x, z=3 * x + 0.2 + self.random.normal(0, 0.1, 400))
        v = self.limit_job('{"z": cal["C_C"] * u["x"] + cal["C_LIMIT"]}', make, [{"name": "C_C", "start": 5}, {"name": "C_LIMIT", "start": 5}], {"z": {"channel": "z", "tolerance": 1}},
                           ("RL_F 0 CM_ID 0 3 READ_ONLY", "RL_B 0 CM_ID 0 200"))
        self.assertEqual(v["C_LIMIT"]["value"], [0])
        self.assertLess(v["C_LIMIT"]["plus_minus"][0], 1)

    def test_two_equal_start_values_in_a_minimum(self):
        def make(k):
            x, n = self.random.uniform(0, 100, 600), self.random.uniform(0, 100, 600)
            return dict(time=np.arange(600.0), x=x, n=n, z=np.minimum(np.interp(x, [0, 50, 100], [50, 200, 260]), 220) + n + self.random.normal(0, 1, 600))
        for start in (150, 0):
            v = self.limit_job('{"z": np.minimum(cal.curve("C_CURVE", u["x"]), cal["C_LIMIT"]) + cal["C_C"] * u["n"]}', make,
                               [{"name": "C_CURVE", "x": [0, 50, 100], "start": start}, {"name": "C_LIMIT", "start": start}, {"name": "C_C", "start": 2}], {"z": {"channel": "z", "tolerance": 60}}, curve="0 400")
            np.testing.assert_allclose([*v["C_CURVE"]["value"][:2], v["C_LIMIT"]["value"][0]], [50, 200, 220], atol=1)
            self.assertAlmostEqual(v["C_C"]["value"][0], 1, delta=0.01)

    def test_a_cell_that_does_the_work_of_the_limit_is_marked(self):
        """It stands just below the limit: lower costs a lot, higher little, but more than the noise. It may belong far above."""
        def make(k):
            x = self.random.uniform(0, 30, 400)
            return dict(time=np.arange(400.0), x=x, n=x, z=np.minimum(np.interp(x, X, [20, 60, 101, 99]), 100) + self.random.normal(0, 0.1, 400))
        v = self.limit_job('{"z": np.minimum(cal.curve("C_CURVE", u["x"]), 100)}', make, [{"name": "C_CURVE", "x": X, "start": [22, 55, 98, 97]}], {"z": {"channel": "z", "tolerance": 1}})
        self.assertEqual(v["C_CURVE"]["flag"][3], "check")

    def test_a_map_cell_behind_a_clamp_is_marked_although_the_error_lasts(self):
        def make(k):
            x, n = (np.interp(np.arange(1000), np.arange(0, 1100, 40), self.random.uniform(0, 30, 28)) for _ in range(2))
            error = np.zeros(1000)
            for i in range(1, 1000):
                error[i] = 0.97 * error[i - 1] + self.random.normal(0, 0.25)
            return dict(time=np.arange(1000.0), x=x, n=n, z=np.maximum(60 - 6 * np.maximum(n, x), 0) + error)
        for _ in range(8):
            v = self.limit_job('{"z": np.maximum(cal.curve("C_CURVE", np.maximum(u["n"], u["x"])), 0)}', make,
                               [{"name": "C_CURVE", "x": X, "start": 20}], {"z": {"channel": "z", "tolerance": 1}}, curve="-300 300")["C_CURVE"]
            for value, flag, x in zip(v["value"], v["flag"], X):
                self.assertTrue(flag or abs(value - (60 - 6 * x)) < 5, v)

    def test_a_poor_output_does_not_hide_what_a_good_one_says(self):
        def make(k):
            x, n = (np.interp(np.arange(600), np.arange(0, 700, 30), self.random.uniform(0, 30, 24)) for _ in range(2))
            slow = np.interp(np.arange(600), np.arange(0, 700, 60), self.random.normal(0, 4, 12))
            return dict(time=np.arange(600.0), x=x, n=n, z=5 * n + slow, p=np.interp(x, X, [-0.2, 0.1, 0.2, 0.3]) + self.random.normal(0, 0.02, 600))
        v = self.limit_job('{"z": cal["C_C"] * u["n"], "p": cal.curve("C_CURVE", u["x"])}', make,
                           [{"name": "C_C", "start": 4}, {"name": "C_CURVE", "x": X, "start": [-0.15, 0.07, 0.14, 0.22]}],
                           {"z": {"channel": "z", "tolerance": 3}, "p": {"channel": "p", "tolerance": 0.5}}, curve="-0.5 0.5")["C_CURVE"]
        np.testing.assert_allclose(v["value"], [-0.2, 0.1, 0.2, 0.3], atol=0.01)
        self.assertEqual(v["flag"], [""] * 4)
        self.assertLess(max(v["plus_minus"]), 0.02)

    def test_a_cell_with_little_data_is_marked_beside_a_correction_near_zero(self):
        def make(k):
            x = np.repeat(self.random.uniform(0, 20, 60), 50)
            x[1500:1505] = 30
            return dict(time=np.arange(3000.0), x=x, n=x, z=np.interp(x, X, [300, 400, 500, 760]) + 30 + self.random.normal(0, 1, 3000))
        v = self.limit_job('{"z": cal.curve("C_CURVE", u["x"]) + cal["C_C"]}', make,
                           [{"name": "C_CURVE", "x": X, "start": [326, 426, 526, 786]}, {"name": "C_C", "start": 4, "min": -300, "max": 300}],
                           {"z": {"channel": "z", "tolerance": 5}}, curve="0 1200")
        self.assertEqual(v["C_CURVE"]["flag"], ["check"] * 4, v)

    def test_every_cell_of_a_limit_curve_is_found(self):
        def steps(low, high, hold):  # a new set point every `hold` seconds, reached within 20
            y = np.repeat(self.random.uniform(low, high, 1000 // hold + 1), hold)[:1000]
            return np.convolve(np.r_[np.full(19, y[0]), y], np.ones(20) / 20, "valid")
        for seed in (10, 38, 168):  # the last limit cell was found late, or not at all
            self.random = np.random.default_rng(seed)
            for k in range(5):
                x, n = steps(0, 30, 150), steps(0, 30, 80)
                z = np.minimum(np.interp(n, X, [10, 70, 130, 160]), np.interp(x, X, [110, 110, 77, 33]))
                self.csv(f"r{k}.csv", time=np.arange(1000.0), x=x, n=n, z=z + self.random.normal(0, 1, 1000))
            job = self.job('import numpy as np\ndef predict(u, cal):\n    return {"z": np.minimum(cal.map("C_MAP", u["n"], u["x"] * 0), cal.curve("C_CURVE", u["x"]))}\n',
                           step_s=1.0, signals={"x": "x", "n": "n"}, check="r4.csv", compare={"z": {"channel": "z", "tolerance": 4}},
                           fit=[{"name": "C_CURVE", "x": X, "start": 400}, {"name": "C_MAP", "x": X, "y": [0, 1], "start": [[8, 8], [56, 56], [104, 104], [128, 128]]}])
            code, out = self.run_tool("fit", job, "--quick")
            self.assertEqual(code, 0, out)
            np.testing.assert_allclose(self.result()["values"]["C_CURVE"]["value"], [110, 110, 77, 33], atol=2)

    def test_a_value_seen_only_by_a_slow_output_keeps_its_own_uncertainty(self):
        def make(k):
            x = np.repeat(self.random.uniform(0, 30, 60), 50)
            return dict(time=np.arange(3000.0), x=x, n=x, z=2 * x + self.random.normal(0, 0.05, 3000),
                        p=np.where(np.arange(3000) % 10 == 0, 0.5 * x + 0.25 + self.random.normal(0, 1, 3000), np.nan))
        for _ in range(4):
            v = self.limit_job('{"z": cal["C_C"] * u["x"], "p": cal["C_LIMIT"] + 0.5 * u["x"]}', make,
                               [{"name": "C_C", "start": 1.8}, {"name": "C_LIMIT", "start": 0.1}],
                               {"z": {"channel": "z", "tolerance": 0.5}, "p": {"channel": "p", "tolerance": 5}}, a2l=("0 3 READ_ONLY", "-50 50"))["C_LIMIT"]
            self.assertLess(v["plus_minus"][0], 0.15)

    def test_a_step_to_the_edge_of_instability_is_taken_back(self):
        class Edge:  # beside the lower limit the error is a number, but not one step further
            outputs, compared = ["y"], 100
            def errors(self, cal, by_output=False):
                v = cal.p[:, 0]
                return np.where(v <= 0.1, 500, (v - 0.5) ** 2 * 100 + 1)
            def normal(self, tables, free, p, lower, upper):
                if p[0] <= 0.1:
                    return np.full((1, 1), np.inf), np.zeros(1), 0.0
                return np.array([[100.0]]), np.array([100 * (p[0] - 0.5)]), 0.0
        old, calfit.Cal = calfit.Cal, lambda tables, free, p: types.SimpleNamespace(p=p)
        try:
            p, ended = calfit.fit(Edge(), {"A": {"kind": "VALUE"}}, [("A", ())], np.array([4.0]), np.array([0.1]), np.array([9.0]))
        finally:
            calfit.Cal = old
        self.assertAlmostEqual(p[0], 0.5, places=3)
        self.assertTrue(ended)

    def test_a_cell_above_a_limit_is_marked_although_the_error_lasts(self):
        def make(k):
            x, n = (np.interp(np.arange(1500), np.arange(0, 1600, 40), self.random.uniform(low, high, 40)) for low, high in ((0, 130), (80, 140)))
            error = np.zeros(1500)
            for i in range(1, 1500):
                error[i] = 0.98 * error[i - 1] + self.random.normal(0, 0.2)
            return dict(time=np.arange(1500.0), x=x, n=n, z=np.minimum(np.minimum(x, 85), np.interp(n, [80, 100, 120, 140], [120, 90, 40, 10])) + error)
        for _ in range(12):
            v = self.limit_job('{"z": np.minimum(np.minimum(u["x"], cal["C_LIMIT"]), cal.curve("C_CURVE", u["n"]))}', make,
                               [{"name": "C_LIMIT", "start": 70}, {"name": "C_CURVE", "x": [80, 100, 120, 140], "start": 60}], {"z": {"channel": "z", "tolerance": 3}}, curve="0 400")["C_CURVE"]
            self.assertTrue(v["flag"][0] or abs(v["value"][0] - 120) < 10, v)

    def test_a_date_in_the_time_column_is_named(self):
        (self.dir / "d.csv").write_text("time;a\n01.02.2024 12:00:00;0,5\n01.02.2024 12:00:01;0,6\n")
        with self.assertRaisesRegex(calfit.JobError, "clock time or a date"):
            calfit.read_csv(self.dir / "d.csv", ["a"], {})

    def test_a_state_is_not_called_held_through_a_pause(self):
        t = np.delete(np.arange(1000.0), slice(101, 130))
        self.csv("p.csv", time=t, a=np.sin(t), m=np.cos(t), g=np.where(t == 0, 3, np.nan))
        job = {"step_s": 1.0, "signals": {"a": {"channel": "a"}, "g": {"channel": "g", "hold": True}}, "compare": {"m": {"channel": "m", "tolerance": 1}}}
        self.assertIn("was held up to the pause at 100 s", calfit.load_recording(self.dir / "p.csv", job)[2])

    def test_hold_is_true_or_false(self):
        self.map_job()
        job = self.job("", step_s=1.0, signals={"x": {"channel": "x", "hold": "false"}}, check="r4.csv", compare={"z": {"channel": "z", "tolerance": 10}}, fit=["C_C"])
        self.assertIn("hold has to be true or false", self.run_tool("fit", job)[1])

    def test_the_largest_float_stays_a_float(self):
        biggest = float(np.finfo(np.float32).max)
        make = lambda k: dict(time=np.arange(500.0), x=np.arange(500.0) + k, n=np.arange(500.0), z=7 + self.random.normal(0, 0.1, 500))
        v = self.limit_job('{"z": np.minimum(cal["C_C"], cal["C_LIMIT"])}', make, [{"name": "C_C", "start": 5}, {"name": "C_LIMIT", "start": biggest}], {"z": {"channel": "z", "tolerance": 1}},
                           ("0 3 READ_ONLY", "-3.4028235E+38 3.4028235E+38"))
        self.assertLessEqual(v["C_LIMIT"]["value"][0], biggest)

    def test_many_short_holes_are_still_holes(self):
        rows = [f"{k},{k},{1 if k == 0 else 2 if k == 5 else ''},1" for k in range(600) if k % 17 < 13]
        parts = self.recording("time,a,gear,m\n" + "\n".join(rows), {"a": {"channel": "a"}, "gear": {"channel": "gear", "hold": True}})
        self.assertEqual([p["t"][-1] for p in parts], [12])

    def test_a_row_without_a_time_does_not_hide_the_wrong_unit(self):
        path = self.dir / "one.csv"
        path.write_text("time,a,m\n" + "\n".join(f"{500 * k},1,1" for k in range(20)) + "\n,,\n", encoding="utf-8")
        self.assertIn("is the time in seconds", calfit.load_recording(path, {"step_s": 0.5, "signals": {"a": {"channel": "a"}}, "compare": {"m": {"channel": "m"}}})[2])

    def test_many_parts_beside_a_long_one_take_little_memory(self):
        model = type("M", (), {"start": None, "step": None})
        part = lambda n, k: {"name": str(k), "file": str(k), "t": np.arange(n), "u": {"a": np.full(n, k)}, "m": {"z": np.arange(n) + 1000.0 * k}, "start": {"z": 0}}
        parts = [part(n, k) for k, n in enumerate([12, 100000, *[30] * 2000])]
        batch = calfit.Batch(parts, model, {"step_s": 1, "signals": {"a": 0}, "compare": {"z": {"tolerance": 1}}})
        self.assertEqual(batch.m.size, sum(len(p["t"]) for p in parts))
        batch.model = type("M", (), {"start": staticmethod(lambda u, m, cal: {"n": 0 * u["a"]}), "step": staticmethod(lambda u, x, cal, dt: ({"n": x["n"] + 1}, {"z": x["n"] + 1000.0 * u["a"]}))})
        out = batch.predict(calfit.Cal({}))
        for p in (parts[0], parts[-1]):
            np.testing.assert_array_equal(out[p["name"]]["z"], p["m"]["z"])

    def test_csv_commas(self):
        path = self.dir / "one.csv"
        def read(text):
            path.write_text(text, encoding="utf-8")
            return calfit.read_csv(path, ["q", "z"], {})
        for text in ('time,cells,q,z\n0,"3.1,3.2,3.3",1000,500\n', 'time;cells;q;z\n0;"3.1,3.2,3.3";1000;500\n', 'time;cells;q;z\n0;01.02.2024;1000,0;500\n'):
            self.assertEqual([read(text)[c][1][0] for c in "qz"], [1000, 500])
        for text in ("time\tq\tz\n0.5\t1,200\t20.5\n", 'time;q;z\n0.5;"1,200";20\n'):
            with self.assertRaisesRegex(calfit.JobError, "has a comma and"):
                read(text)
        self.assertIn("decimal comma", read("time;q;z\n0;1,200;20\n")[None])
        for text in ("time;q;z\n0,1;1,200;20\n", 'time;q;z\n"0,1";"1,200";"20"\n'):
            self.assertEqual({k: v[1][0] for k, v in read(text).items()}, {"q": 1.2, "z": 20})

    def test_mf4_states_and_channels_in_two_groups(self):
        try:
            from asammdf import MDF, Signal
        except ImportError:
            self.skipTest("asammdf is not installed")
        t = np.arange(20.0)
        with MDF() as f:
            f.append([Signal((t > 9).astype("u1"), t, name="gear", conversion={"val_0": 0, "text_0": b"P", "val_1": 1, "text_1": b"D"}), Signal(t, t, name="m")])
            f.append([Signal(2 * t, t, name="m")])
            f.save(self.dir / "a.mf4")
        self.assertEqual(calfit.read_mf4(self.dir / "a.mf4", ["gear"], {"signals": {}, "compare": {}})["gear"][1].tolist(), (t > 9).tolist())
        with self.assertRaisesRegex(calfit.JobError, 'write the one you want as "0:m"'):
            calfit.read_mf4(self.dir / "a.mf4", ["m"], {"signals": {}, "compare": {}})
        self.assertEqual(calfit.read_mf4(self.dir / "a.mf4", ["1:m"], {"signals": {}, "compare": {}})["1:m"][1][3], 6)

    def test_mf4_text_for_some_numbers(self):
        try:
            from asammdf import MDF, Signal
            from asammdf.blocks.conversion_utils import from_dict
        except ImportError:
            self.skipTest("asammdf is not installed")
        t = np.arange(20.0)
        with MDF() as f:
            make = lambda name, raw, **conversion: Signal(np.asarray(raw, "u1"), t, name=name, conversion=from_dict(conversion))
            f.append([make("gear", [0] * 10 + [3] * 10, val_0=0, text_0="Neutral", default_addr=from_dict({"a": 1.0, "b": 0.0})),
                      make("temp", [60] * 19 + [255], val_0=255, text_0="SNA", default_addr=from_dict({"a": 1.0, "b": -40.0})),
                      Signal(np.array([60] * 19 + [255], "u1"), t, name="bare", conversion={"val_0": 255, "text_0": b"SNA"}),
                      make("lost", [255] * 20, val_0=255, text_0="SNA", default_addr=from_dict({"a": 1.0, "b": -40.0}))])
            f.save(self.dir / "a.mf4")
        v = calfit.read_mf4(self.dir / "a.mf4", ["gear", "temp", "lost", "bare"], {"signals": {"g": {"channel": "gear", "hold": True}}, "compare": {}})
        self.assertEqual(v["gear"][1].tolist(), [0] * 10 + [3] * 10)
        self.assertEqual(v["temp"][1][:19].tolist(), [20] * 19)
        self.assertEqual((v["bare"][1][:19].tolist(), bool(np.isnan(v["bare"][1][19]))), ([60] * 19, True))
        self.assertTrue(np.isnan(v["temp"][1][19]) and np.isnan(v["lost"][1]).all())

    def test_two_spellings_of_one_path_are_one_recording(self):
        job = self.map_job()
        job.write_text(job.read_text(encoding="utf-8").replace('"r*.csv"', '"./r*.csv"').replace('"r4.csv"', '"././r4.csv"'), encoding="utf-8")
        self.assertEqual(self.run_tool("fit", job, "--quick")[0], 0)

    def test_names_with_brackets_are_found(self):
        folder = self.dir / "bench [2024]"
        folder.mkdir()
        job = self.map_job()
        for k in range(5):
            (self.dir / f"r{k}.csv").rename(folder / f"r[{k}].csv")
        for name in ("ecu.a2l", "model.py", "job.json"):
            (self.dir / name).rename(folder / name)
        moved = folder / job.name
        moved.write_text(moved.read_text(encoding="utf-8").replace('"r4.csv"', '"r[4].csv"'), encoding="utf-8")
        self.assertEqual(self.run_tool("fit", moved, "--quick")[0], 0)

    def test_a_state_signal_is_held_and_a_fast_signal_is_averaged(self):
        rows = [f"{t / 4},{4 if t > 41 else 3},{(-1) ** t}" for t in range(120)]
        part = self.recording("time,gear,m\n" + "\n".join(rows), {"gear": {"channel": "gear", "hold": True}})[0]
        self.assertEqual(set(part["u"]["gear"]), {3.0, 4.0})
        self.assertLess(np.abs(part["m"]["m"][1:-1]).max(), 0.5)


if __name__ == "__main__":
    unittest.main()
