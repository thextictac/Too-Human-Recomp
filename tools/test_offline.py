"""Regression tests using only logs, synthetic inputs and read-only save checks."""

from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import playtest
from playtest_autopilot import Session


class Autopilot(unittest.TestCase):
    def test_turn_waits_for_two_fresh_samples(self):
        with TemporaryDirectory() as directory:
            session = Session(directory, "", "")
            def sample(seq, angle):
                return dict(sequence=seq, position=[10, 5, 0], yaw_deg=angle)

            readings = [sample(1, 90), sample(2, 0), sample(2, 0),
                        sample(3, 60), sample(4, 359.9), sample(5, 0)]
            with patch.object(session, "_pose", side_effect=readings), patch("time.sleep"):
                self.assertEqual(session.face_toward(20, 5)["sequence"], 5)
            self.assertEqual((Path(directory) / "teleport").read_text(), "face 0.0\n")

    def test_missing_telemetry(self):
        with TemporaryDirectory() as directory:
            session = Session(directory, "", "")
            with self.assertRaises(RuntimeError):
                session.face_toward(1, 1)
            self.assertFalse((Path(directory) / "teleport").exists())

    def test_move_sends_explicit_timeout(self):
        session = Session(".", "", "")
        with patch.object(session, "send", return_value={}) as send:
            session.move(ly=32000, polls=16)
            session.move(ly=32000, polls=16, timeout=45)
        self.assertEqual(send.call_args_list[0].args[0]["timeout"], 25)
        self.assertEqual(send.call_args_list[1].args[0]["timeout"], 45)

    def test_go_to_caps_burst_polls(self):
        session = Session(".", "", "")
        polls = []
        toggles = iter([(0, 0, 0), (0, 0, 0), (1000, 0, 0), (1000, 0, 0),
                        (1000, 1000, 0), (1000, 1000, 0), (1, 1, 0)])
        with patch.object(session, "pos", side_effect=lambda: next(toggles)), \
                patch.object(session, "_axis_basis", return_value=((1, 0), (0, 1))), \
                patch.object(session, "_move_position",
                             side_effect=lambda **kw: (polls.append(kw["polls"]), None)[1]):
            session.go_to(5000, 0, tol=10, max_cycles=1)
        self.assertTrue(polls and all(p <= 16 for p in polls), polls)

    def test_probe_drift_and_wall(self):
        session = Session(".", "", "")
        with patch.object(session, "pos", return_value=(0, 0)), patch.object(
                session, "_move_position", side_effect=[
                    (11, 1), (2, 2), (3, 13), (4, 4),
                    (10, 0), (0, 0), (10, 0), (0, 0)]):
            self.assertEqual(session._axis_basis(S=10), ((1, 0), (0, 1)))
            self.assertIsNone(session._axis_basis(S=10))


class Reports(unittest.TestCase):
    def test_controller_consumes_matching_ack_once_across_poll_wrap(self):
        with TemporaryDirectory() as directory:
            session = playtest.Playtest(Path(directory), None, 1)
            with patch.object(session, "process") as process, \
                    patch.object(session, "ack", side_effect=[(0, 0, 0), (1, 0xfffffffe, 4)]):
                process.poll.return_value = None
                result = session.input({"polls": 6, "buttons": ["lb"]})
            self.assertEqual(result, {"first_poll": 0xfffffffe, "release_poll": 4})

    def test_log_match_spans_chunk_and_append_boundaries(self):
        with TemporaryDirectory() as directory:
            output = Path(directory)
            log = output / "toohuman.log"
            log.write_bytes(b"x" * 65534 + b"leading")
            session = playtest.Playtest(output, None, 1)

            def wait(condition, *_):
                self.assertFalse(condition())
                with log.open("ab") as stream:
                    stream.write(b" edge")
                self.assertTrue(condition())

            with patch.object(session, "runtime_log", return_value=log), \
                    patch.object(session, "until", side_effect=wait):
                session.step("check", {"expect_log": "leading edge"})

    def test_save_without_checker_reports_limited_verification(self):
        with TemporaryDirectory() as directory:
            output = Path(directory)
            session = playtest.Playtest(output, None, 1)
            with patch("playtest.runtime_paths", return_value=(output, output, output)), \
                    patch("playtest.save", return_value={"saved_files": ["campaign"]}):
                result = session.step("action", {"action": "save"})
            self.assertEqual(result["save_verification"], "stable_write_only")

    def test_atomic_route_preserves_continuation_and_metadata(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "route.json"
            route = {"version": 1, "checkpoint": "old", "steps": [{"wait": 1}], "goal": "a.json"}
            writer = playtest.RouteWriter(path, route)
            for step in ({"polls": 6, "buttons": ["lb"]}, {"observe": True, "label": "a\"b"}):
                writer.append(step)
                self.assertEqual(json.loads(path.read_text()), route)
            self.assertEqual(len(route["steps"]), 3)

    def test_shot_skips_partial_final_line_and_scans_across_blocks(self):
        with TemporaryDirectory() as directory:
            log = Path(directory) / "out.log"
            session = Session(directory, "", log)
            log.write_text('{"screenshot":"old"}\n' +
                           json.dumps({"label": "x" * 70000, "screenshot": "new"}) +
                           '\n' + '{}\n' * 24000 + '{"screenshot":"incomplete"}')
            self.assertEqual(session.shot(), "new")
            with log.open("a") as stream:
                stream.write("\n")
            self.assertEqual(session.shot(), "incomplete")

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

    def test_runner_verifies_only_valid_campaign_files(self):
        with TemporaryDirectory() as directory:
            output = Path(directory)
            session = playtest.Playtest(output, None, 1)
            path = output / "test-save"
            campaign = next(playtest.CHECKPOINTS.rglob("TH1_SaveGame0/savegame.txt"))
            path.write_bytes(campaign.read_bytes())
            with patch("playtest.save", return_value={"saved_files": [str(path)]}):
                self.assertEqual(session.save_campaign()["save_verification"], "check_save")
                path.write_bytes(b"incomplete")
                with self.assertRaisesRegex(playtest.ActionUnavailable, "failed validation"):
                    session.save_campaign()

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
