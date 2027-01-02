import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN/"scripts"))
import lab
import lab_demo
import lab_records as logs


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/"lab"
        self.db = logs.connect(self.root, True)
        self.addCleanup(self.db.close)
        self.policy = lab_demo.demo()
        self.plan = json.loads((PLUGIN/"examples/lab-job.json").read_text())
        self.path = self.root/"policy.json"
        self.pin()

    def pin(self):
        self.path.write_text(logs.encoded(self.policy))
        self.approval = lab.file_hash(self.path)
        self.policy = lab.load_policy(self.path, self.approval)

    def submit(self):
        run = lab.submit(self.db, self.plan, self.policy, self.approval)
        self.plan.update(previous=run, revision="r"+str(int(self.plan["revision"][1:])+1))
        return run

    def tool(self, code):
        f = self.root/"custom.py"
        f.write_text(code)
        self.policy["templates"]["sum"].update(script=str(f), script_sha256=lab.file_hash(f))
        self.pin()
        return f

    def run_jobs(self, **kwargs):
        lab.supervise(self.root, self.db, self.policy, self.approval, 20, poll=.005, **kwargs)

    def counts(self):
        return logs.report(self.db, "all")[0]


class Lab(Fixture):
    def test_policy_pins_and_graph(self):
        with self.assertRaises(ValueError):
            lab.load_policy(self.path, '0'*64)
        for key, value in [("value", -1), ("value", True), ("deps", ["review"]),
                           ("template", "../test"), ("inputs", ["../a"])]:
            with self.subTest(key=key), self.assertRaises((KeyError, ValueError)):
                lab.graph(dict(self.plan, jobs=[dict(self.plan["jobs"][0], **{key:value}),
                                               self.plan["jobs"][1]]), self.policy)
        with self.assertRaises(ValueError):
            lab.graph(dict(self.plan, jobs=self.plan["jobs"][:1]), self.policy)
        self.policy["templates"]["formula"]["reuse"] = True
        with self.assertRaises(ValueError):
            self.pin()

    def test_concurrent_submit(self):
        def try_submit(_):
            db = logs.connect(self.root)
            try:
                return bool(lab.submit(db, self.plan, self.policy, self.approval))
            except ValueError:
                return False
            finally:
                db.close()
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(try_submit, range(8))), 1)

    def test_limits_and_advice(self):
        self.submit()
        t = self.policy["templates"]["sum"]
        for available in ((0, 256), (2, 100)):
            self.assertFalse(lab.fits(self.policy, [], t, available))
        x = dict(t, exclusive="slot")
        self.assertFalse(lab.fits(self.policy, [x], x, (2, 256)))
        self.assertFalse(lab.fits(self.policy, [t, t], t, (8, 2048)))
        self.assertEqual(lab.advise(self.db, self.policy, self.approval)[0]["task"], "table")
        self.assertEqual(lab.status(self.db)[0]["attempt"], 0)

    def test_private_observation(self):
        e = dict(run_id="r", task_id="t", operation="compute", outcome="completed",
                 elapsed_ns=10, clock_domain="a", start_offset_ns=5, prompt="DO-NOT-LOG",
                 args=["DO-NOT-LOG"], utc_ns=logs.DAY*2)
        lines = [json.dumps(x) for x in (e, e, dict(e, start_offset_ns=8),
                 dict(e, clock_domain="b"), dict(e, outcome="accepted"),
                 dict(e, worker_id="/private/path"), dict(e, operation="n", elapsed_ns=None))]
        counts = logs.observe(self.db, lines+['{"unfinished"'], "baseline")
        self.assertEqual(counts, dict(added=4, duplicate=1, invalid=3))
        row = logs.publish(self.db, self.root, end=logs.DAY*2+20)[0]
        self.assertEqual(row["observed_union_ns"], {"a":13, "b":10})
        self.assertEqual(row["missing_elapsed"], 1)
        self.assertEqual(logs.report(self.db, "daily", logs.DAY*3), [])
        self.assertEqual(len(logs.report(self.db, "weekly", logs.DAY*3)), 1)
        self.assertNotIn("DO-NOT-LOG", "".join(self.db.iterdump()))
        self.assertEqual(len(list((self.root/"reports").glob("*"))), 3)

    def test_documented_records_are_accepted(self):
        text = (PLUGIN/"skills/workflow-observability/references/record-format.md").read_text(encoding="utf-8")
        examples = [x for x in text.splitlines() if x.startswith('{"schema"')]
        self.assertEqual(logs.observe(self.db, examples, "baseline"), dict(added=2))

    def test_distinguish_acceptance(self):
        e = dict(run_id="r", family="scope", task_id="a", operation="review",
                 revision_ref="v1", evidence_ref="e1", outcome="accepted")
        with self.db:
            for ref in ("e1", "e2"):
                logs.record(self.db, "baseline", dict(e, evidence_ref=ref))
            logs.record(self.db, "pilot", dict(e, outcome="checked"))
        self.assertEqual(lab.compare(self.db, "baseline")[0]["accepted"], [1, 0])


@unittest.skipUnless(sys.platform == "linux", "Linux execution")
class Execution(Fixture):
    def test_reuse_and_corruption(self):
        run = self.submit()
        self.run_jobs(reuse=True)
        self.assertEqual(self.counts()["accepted"], 0)
        self.submit()
        self.run_jobs(reuse=True)
        self.assertEqual(self.counts()["cache"]["hit"], 1)
        self.assertEqual(self.counts()["outcomes"]["checked"], 2)
        latest = lab.status(self.db)[0]["artifact_id"]
        (self.root/"artifacts"/latest/"result").write_text("bad")
        self.submit()
        self.run_jobs(reuse=True)
        self.assertEqual(self.counts()["cache"]["hit"], 1)
        for j in self.plan["jobs"]:
            j["value"] += 1
        self.submit()
        self.run_jobs(reuse=True)
        self.assertEqual(self.counts()["cache"]["miss"], 3)
        self.assertEqual(lab.status(self.db)[0]["state"], "checked")
        self.assertEqual(lab.jobs(self.db, run)["review"]["attempt"], 1)

    def test_supersession(self):
        old = self.submit()
        self.submit()
        self.run_jobs()
        self.assertEqual(lab.jobs(self.db, old)["review"]["state"], "stale")
        self.assertEqual(lab.status(self.db)[0]["state"], "checked")

    def test_failed_check(self):
        self.plan["jobs"][1]["value"] += 1
        self.submit()
        self.run_jobs()
        self.assertEqual(lab.status(self.db)[1]["job_state"], "rejected")
        self.assertEqual(lab.status(self.db)[0]["state"], "failed")

    def test_deadline_and_stop(self):
        self.submit()
        lab.supervise(self.root, self.db, self.policy, self.approval, 1)
        self.assertEqual(lab.status(self.db)[0]["attempt"], 0)
        with self.db:
            self.db.execute("UPDATE settings SET value='1' WHERE name='stop'")
        self.run_jobs()
        self.assertEqual(lab.status(self.db)[0]["attempt"], 0)
        self.run_jobs(resume=True)
        self.assertEqual(lab.status(self.db)[0]["state"], "checked")

    def test_stop_while_a_job_starts_is_resumable(self):
        self.submit()
        original = lab.identity
        def stop(*args):
            with self.db:
                self.db.execute("UPDATE settings SET value='1' WHERE name='stop'")
            return original(*args)
        with patch.object(lab, "identity", stop):
            self.run_jobs()
        self.assertEqual(lab.status(self.db)[0]["job_state"], "queued")
        self.assertEqual(list((self.root/"artifacts").iterdir()), [])
        self.run_jobs(resume=True)
        self.assertEqual(lab.status(self.db)[0]["state"], "checked")

    def test_slow_input_copy_is_not_the_tools_time(self):
        self.policy["templates"]["sum"]["timeout_s"] = 1
        self.pin()
        self.submit()
        original = lab.shutil.copyfile
        def slow(*args):
            time.sleep(1.1)
            return original(*args)
        with patch.object(lab.shutil, "copyfile", slow):
            self.run_jobs()
        self.assertEqual(lab.status(self.db)[0]["state"], "checked")

    def test_finished_tool_is_not_late_and_leaves_no_children(self):
        self.tool("import subprocess, sys\nfrom pathlib import Path\n"
                  "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
                  "Path('child').write_text(str(p.pid))\nPath('result').write_text('5050')")
        self.policy["templates"]["sum"]["timeout_s"] = 1
        self.pin()
        self.submit()
        original = lab.launch
        def busy(*args):
            entry = original(*args)
            time.sleep(1.5)
            return entry
        with patch.object(lab, "launch", busy):
            self.run_jobs()
        row = lab.status(self.db)[0]
        self.assertEqual(row["state"], "checked")
        pid = (self.root/"artifacts"/row["artifact_id"]/"child").read_text()
        for _ in range(100):
            stat = Path("/proc")/pid/"stat"
            if not stat.exists() or stat.read_text().rsplit(")", 1)[1].split()[0] == "Z":
                break
            time.sleep(.02)
        else:
            self.fail("child still runs")

    def test_bad_script_and_timeout(self):
        f = self.tool("import time\ntime.sleep(3)")
        self.policy["templates"]["sum"]["timeout_s"] = 1
        self.pin()
        self.submit()
        self.run_jobs()
        self.assertEqual(lab.status(self.db)[0]["job_state"], "timeout")
        f.write_text("raise SystemExit(0)")
        self.submit()
        self.run_jobs()
        self.assertEqual(lab.status(self.db)[0]["job_state"], "failed")

    def test_supervisor_loss(self):
        self.policy["templates"]["sum"]["timeout_s"] = 2
        self.pin()
        run = self.submit()
        # Inject loss after a committed build and before its checker starts.
        original = lab.launch
        def crash(*args):
            if args[3]["name"] == "review":
                raise RuntimeError("interrupted")
            return original(*args)
        with patch.object(lab, "launch", crash), self.assertRaises(RuntimeError):
            self.run_jobs()
        self.assertEqual(lab.jobs(self.db, run)["review"]["state"], "running")
        with self.assertRaises(ValueError):
            self.run_jobs()
        self.run_jobs(resume=True)
        self.assertEqual([r["attempt"] for r in lab.status(self.db)], [1, 2])
        self.assertEqual(self.counts()["outcomes"]["checked"], 1)

    def test_single_supervisor(self):
        import fcntl
        with (self.root/"supervisor.lock").open("a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            with self.assertRaises(BlockingIOError):
                self.run_jobs()

    def test_materialized_input_and_transitive_invalidation(self):
        self.tool("from pathlib import Path\nPath('result').write_bytes(Path('input0').read_bytes())")
        folder = self.root/"inputs"
        folder.mkdir()
        self.plan["jobs"].insert(1, dict(id="copy", template="sum", value=100,
                                         inputs=[], deps=["table"]))
        self.plan["jobs"][-1]["deps"] = ["copy"]
        for value in (b"5050", b"5050", b"5049"):
            key = logs.sha(value)
            (folder/key).write_bytes(value)
            self.plan["jobs"][0]["inputs"] = [key]
            self.submit()
            self.run_jobs(reuse=True)
        self.assertEqual(self.counts()["cache"]["hit"], 2)
        self.assertEqual(self.counts()["cache"]["miss"], 4)
        self.assertEqual(lab.status(self.db)[-1]["job_state"], "rejected")

    def test_cli_watch_stop_resume(self):
        cli = [sys.executable, str(PLUGIN/"scripts/lab.py"), "--root", str(self.root)]
        flags = ["--policy", str(self.path), "--approve-sha256", self.approval]
        job = self.root/"job.json"
        job.write_text(json.dumps(self.plan))
        def call(*cmd):
            return json.loads(subprocess.check_output(cli+list(cmd), text=True))
        instance = subprocess.Popen(cli+["run", *flags, "--duration", "60", "--watch"],
                                    stdout=subprocess.DEVNULL)
        try:
            call("submit", *flags, "--job", str(job))
            deadline = time.monotonic()+15
            while time.monotonic() < deadline and lab.status(self.db)[0]["state"] == "active":
                time.sleep(.05)
            self.assertEqual(call("status")[0]["state"], "checked")
            self.assertTrue(call("stop")["stop_requested"])
            self.assertEqual(instance.wait(timeout=5), 0)
            self.assertEqual(call("resume", *flags, "--duration", "20")[0]["attempt"], 1)
            self.assertEqual(call("report", "--period", "all")[0]["accepted"], 0)
        finally:
            if instance.poll() is None:
                instance.terminate()
                instance.wait(timeout=5)

    def test_late_damage(self):
        self.submit()
        self.run_jobs()
        artifact = self.root/"artifacts"/lab.status(self.db)[0]["artifact_id"]/"result"
        artifact.write_bytes(b"altered")
        self.assertEqual(lab.checkpoint(self.db, self.root)[0]["state"], "stale")

    def test_aged_build_promoted(self):
        self.submit()
        self.plan.update(family="second", previous=None)
        run = self.submit()
        with self.db:
            self.db.execute("UPDATE jobs SET state='completed' WHERE run=? AND name='table'", (run,))
            self.assertEqual(lab.candidates(self.db, self.policy, self.approval)[0][1]["name"], "review")
            self.db.execute("UPDATE jobs SET ready=1 WHERE state='queued' AND name='table'")
            self.assertEqual(lab.candidates(self.db, self.policy, self.approval)[0][1]["name"], "table")

    def test_check_superseded_during_review(self):
        old = self.submit()
        original = lab.finish
        def supersede(root, db, entry, *args):
            if entry["run"]["id"] == old and entry["job"]["name"] == "review":
                self.submit()
            return original(root, db, entry, *args)
        with patch.object(lab, "finish", supersede):
            self.run_jobs()
        self.assertEqual(lab.jobs(self.db, old)["review"]["state"], "stale")
        self.assertEqual(lab.status(self.db)[0]["state"], "checked")
