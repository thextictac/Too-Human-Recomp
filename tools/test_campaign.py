"""Offline integration tests for the campaign CLI and runner event protocol."""

import fcntl
import json
import os
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import campaign
import playtest
from playtest_autopilot import Session


class Integration(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "check_save").touch(mode=0o700)
        self.base = self.root / "session"
        self.run = self.base / "run"
        self.run.mkdir(parents=True)

    def test_shared_options_and_help(self):
        parser = campaign.parser()
        for name in campaign.TOOLS:
            with self.subTest(name=name), redirect_stdout(StringIO()), self.assertRaises(SystemExit) as exit:
                parser.parse_args([name, "--help"])
            self.assertEqual(exit.exception.code, 0)
        for tokens in (["--base", "path", "close"], ["close", "--base", "path"]):
            args = parser.parse_args(tokens)
            self.assertEqual(args.base, Path("path"))
            self.assertEqual(args.handler(args)["outcome"], "preview")

    def test_timing_round_trip_and_end(self):
        from campaign_replay import compile_route
        runner = playtest.Playtest(self.run, None, 1)
        route = {"version": 1, "checkpoint": "fixture", "steps": []}
        commands = ['{"wait":1,"delay_before":2}', '{"polls":6}', '{"end_session":true}', '{"wait":33}']
        with patch.object(runner, "live_commands", return_value=commands), \
                patch.object(runner, "observe", return_value={}), \
                patch.object(runner, "step", return_value={}) as action, \
                patch("playtest.time.monotonic", side_effect=[1, 20, 23, 37, 38, 40]), \
                redirect_stdout(StringIO()):
            self.assertTrue(playtest.run_phase(runner, route, self.run / "route.json", None, None))
        self.assertEqual(action.call_count, 2)
        records = [json.loads(line) for line in (self.run / "steps.jsonl").read_text().splitlines()]
        self.assertEqual([e["idle_seconds"] for e in records], [19, 14])
        self.assertGreater(records[0]["recorded_at"], 0)
        report = compile_route(self.run, output=self.root / "fast.json")
        fast = json.loads(Path(report["output"]).read_text())
        self.assertEqual(fast["steps"], [{"wait": 1, "delay_before": 2}, {"polls": 6}])
        self.assertEqual(report["removed_idle_seconds"], 33)
        self.assertEqual(route["steps"][0]["delay_before"], 21)

    def test_pose_evidence(self):
        session = Session(self.run, self.base / "stdin", self.base / "out.log")
        session._pose_command("face 180")
        session._pose_command("1 2 3")
        entries = [json.loads(line) for line in (self.run / "poses.jsonl").read_text().splitlines()]
        self.assertEqual([e["command"] for e in entries], ["face 180", "1 2 3"])
        self.assertLessEqual(entries[0]["recorded_at"], entries[1]["recorded_at"])

    def test_cannot_drive_a_finished_or_busy_session(self):
        os.mkfifo(self.base / "stdin")
        (self.base / "out.log").touch()
        args = campaign.parser().parse_args(["combat", "--execute", "--base", str(self.base)])
        fd = os.open(self.run, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            with self.assertRaisesRegex(RuntimeError, "already controls"):
                campaign.dispatch(args)
        finally:
            os.close(fd)
        (self.run / "summary.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "live FIFO"):
            campaign.dispatch(args)

    def test_resume_validates_before_start_and_keeps_original(self):
        profile = self.root / "snapshot"
        slot = profile / "user/4D5307DE/00000001/TH1_SaveGame0/savegame.txt"
        slot.parent.mkdir(parents=True)
        slot.write_bytes(b"fixture")
        base = self.root / "new"
        args = campaign.parser().parse_args(["resume", "--profile", str(profile),
                                            "--base", str(base), "--build", str(self.root)])
        with patch("campaign.subprocess.run") as check, patch("campaign.subprocess.Popen") as launch:
            check.return_value.returncode = 0
            check.return_value.stdout = "savegame.txt - OK (campaign, 99 used bytes)"
            self.assertEqual(args.handler(args)["outcome"], "validated")
            launch.assert_not_called()
            self.assertFalse(base.exists())
            args.execute = True
            check.return_value.returncode = 1
            check.return_value.stderr = "bad save"
            with self.assertRaisesRegex(ValueError, "validation failed"):
                args.handler(args)
            launch.assert_not_called()
            args.base = profile / "child"
            with self.assertRaisesRegex(ValueError, "outside"):
                args.handler(args)
            self.assertEqual(slot.read_bytes(), b"fixture")

    def test_isolated_session_start_and_close_protocol(self):
        profile = self.root / "snapshot"
        slot = profile / "user/4D5307DE/00000001/TH1_SaveGame0/savegame.txt"
        slot.parent.mkdir(parents=True)
        slot.write_bytes(b"fixture")
        executable = self.root / "toohuman"
        executable.touch(mode=0o700)
        base = self.root / "new"
        parser = campaign.parser()
        args = parser.parse_args(["resume", "--profile", str(profile), "--execute", "--wait-ready",
                                  "--base", str(base), "--build", str(self.root)])
        with patch("campaign.subprocess.run") as check, patch("campaign.subprocess.Popen") as launch:
            check.return_value.returncode = 0
            check.return_value.stdout = "savegame.txt - OK (campaign, 99 used bytes)"
            def started(*args, **kwargs):
                kwargs["stdout"].write(b'{"status":"starting"}\n{"status":"ready","screenshot":"frame.png"}\n')
                kwargs["stdout"].flush()
                return launch.return_value

            launch.side_effect = started
            result = args.handler(args)
            self.assertEqual(result["outcome"], "ready")
            self.assertEqual(result["screenshot"], "frame.png")
            command = launch.call_args.args[0]
            self.assertIn("--telemetry", command)
            self.assertIn("milestones", command)
            self.assertNotIn("--lock-health", command)
            self.assertEqual(command[command.index("--output")+1], str(base / "run"))
        self.assertTrue((base / "stdin").is_fifo())
        fd = os.open(base / "stdin", os.O_RDONLY | os.O_NONBLOCK)
        try:
            stop = parser.parse_args(["close", "--base", str(base), "--execute"])
            self.assertEqual(stop.handler(stop)["outcome"], "close_requested")
            self.assertEqual(json.loads(os.read(fd, 256)), {"end_session": True})
        finally:
            os.close(fd)
