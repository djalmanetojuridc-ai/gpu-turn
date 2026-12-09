import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import gpu_turn

JOB = ("import sys,time,pathlib;p=pathlib.Path(sys.argv[1]);"
       "f=p.open('x');time.sleep(0.15);f.close();p.unlink()")


class QueueTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        src = str(Path(gpu_turn.__file__).parents[1])
        patch = mock.patch.dict(os.environ, {"GPU_TURN_DIR": self.tmp.name, "PYTHONPATH": src})
        patch.start()
        self.addCleanup(patch.stop)

    def start(self, *args):
        return subprocess.Popen([sys.executable, "-m", "gpu_turn", *args], stderr=subprocess.DEVNULL)

    def test_jobs_never_overlap(self):
        # Each job creates the same file exclusively, so any overlap makes one fail.
        marker = str(Path(self.tmp.name) / "busy")
        jobs = [self.start("run", "--", sys.executable, "-c", JOB, marker) for _ in range(6)]
        self.assertEqual([j.wait(60) for j in jobs], [0] * 6)
        self.assertEqual(gpu_turn.queue(), [])

    def test_killed_holder_does_not_block_the_queue(self):
        dead = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        gpu_turn.acquire("crashes", pid=dead.pid)
        dead.kill()
        dead.wait()
        start = time.monotonic()
        with gpu_turn.hold("next"):
            self.assertLess(time.monotonic() - start, 5)

    def test_order_of_arrival(self):
        with gpu_turn.hold("first"):
            waiting = []
            for n in range(2):
                waiting.append(self.start("run", "--name", f"job{n}", "--", sys.executable, "-c", ""))
                deadline = time.monotonic() + 20
                while len(gpu_turn.queue()) < n + 2 and time.monotonic() < deadline:
                    time.sleep(0.05)
            self.assertEqual([t["name"] for t in gpu_turn.queue()], ["first", "job0", "job1"])
        self.assertEqual([w.wait(30) for w in waiting], [0, 0])

    def test_exit_code_is_passed_through(self):
        self.assertEqual(self.start("run", "--", sys.executable, "-c", "raise SystemExit(7)").wait(30), 7)

    def test_missing_command_releases(self):
        self.assertEqual(self.start("run", "--", "no-such-command-xyz").wait(30), 127)
        self.assertEqual(gpu_turn.queue(), [])

    def test_error_inside_hold_releases(self):
        with self.assertRaises(ValueError):
            with gpu_turn.hold("x"):
                raise ValueError
        self.assertEqual(gpu_turn.queue(), [])

    def test_waits_for_vram(self):
        with mock.patch.object(gpu_turn, "free_vram", side_effect=[100, 100, 2000]) as vram, \
                mock.patch.object(gpu_turn, "POLL", 0.01):
            with gpu_turn.hold("x", vram=1500):
                self.assertEqual(vram.call_count, 3)

    def test_gpus_have_separate_queues(self):
        with gpu_turn.hold("a", gpu=0), gpu_turn.hold("b", gpu=1):
            self.assertEqual([t["name"] for t in gpu_turn.queue(1)], ["b"])


if __name__ == "__main__":
    unittest.main()
