"""Regression tests using only logs, synthetic inputs and read-only save checks."""

from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import playtest


class Reports(unittest.TestCase):
    def test_log_summary(self):
        with TemporaryDirectory() as directory:
            log = Path(directory) / "toohuman.log"
            log.write_bytes(b"VdSwap rate: 32 swaps\n[port-script] error\n" +
                            b"[port-discovery] unregistered function call: 0x00000000\n" * 20 +
                            b"VdSwap rate: 66 swaps\nUnhandled guest access violation\n" +
                            b"[port-exit] code=1\nBaseHeap::Alloc page count too big\n")
            report = playtest.log_summary(log)
        self.assertEqual(report["unregistered_calls"], {"0x00000000": 20})
        self.assertEqual(report["guest_faults"], 1)
        self.assertEqual(report["swaps_per_2s"]["median"], 49)
        self.assertEqual(len(report["diagnostics"]), 12)
        self.assertEqual(report["diagnostics"][0]["line"], 2)
        self.assertEqual(report["diagnostics"][-1]["line"], 26)

    def test_interrupted_step(self):
        with TemporaryDirectory() as directory, redirect_stdout(StringIO()):
            output = Path(directory)
            session = playtest.Playtest(output, None, 1)
            route = {"steps": []}
            step = {"polls": 5, "buttons": ["a"]}
            with patch.object(session, "observe", return_value={}), \
                    patch.object(session, "step", side_effect=RuntimeError("stopped")), \
                    self.assertRaisesRegex(RuntimeError, "stopped"):
                playtest.run_phase(session, route, output / "route.json", [step], None)
            self.assertEqual(route["steps"], [])
            self.assertEqual(session.summary("failed", 0, 0)["pending_step"],
                             {"step": 1, "action": step})


@unittest.skipUnless(os.getenv("TOOHUMAN_BUILD_DIR"), "set TOOHUMAN_BUILD_DIR for native tools")
class NativeTools(unittest.TestCase):
    def setUp(self):
        self.build = Path(os.environ["TOOHUMAN_BUILD_DIR"]).resolve()
        self.root = Path(os.getenv("TOOHUMAN_GAME_DATA_ROOT", playtest.REPO / "extracted"))

    def check_saves(self, *paths):
        return subprocess.run([self.build / "check_save", self.root, *paths],
                              capture_output=True, text=True, timeout=30)

    def test_checkpoints(self):
        files = sorted(playtest.CHECKPOINTS.rglob("savegame.txt"))
        self.assertTrue(files)
        result = self.check_saves(*files)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.count(" - OK ("), len(files))

    def test_save_damage(self):
        data = next(playtest.CHECKPOINTS.rglob("TH1_SaveGame0/savegame.txt")).read_bytes()
        with TemporaryDirectory() as directory:
            path = Path(directory) / "copy"
            for offset in (0x10, 0x24, 0x100, -1):
                with self.subTest(offset=offset):
                    copy = bytearray(data)
                    copy[offset] ^= 1
                    path.write_bytes(copy)
                    result = self.check_saves(path)
                    self.assertEqual(result.returncode, 0 if offset == -1 else 1, result.stderr)
                    self.assertEqual(path.read_bytes(), copy)
            path.write_bytes(data[:24])
            self.assertEqual(self.check_saves(path).returncode, 1)

    def test_guest(self):
        with TemporaryDirectory() as directory:
            result = subprocess.run([self.build / "check_guest"], cwd=directory,
                                    env=dict(os.environ, TOOHUMAN_TRACE_SCRIPT_ERRORS="1"),
                                    capture_output=True, text=True, timeout=30)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn("message=synthetic error", output)
        self.assertIn("action=dispatch", output)
        self.assertIn("action=rejected", output)


if __name__ == "__main__":
    unittest.main()
