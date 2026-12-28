"""Offline checkpoint manager tests using temporary profiles."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from campaign_checkpoint import latest_profile, run, snapshot


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.profile = self.root / "base" / "run" / "profile"
        self.save = (self.profile / "ABCD/4D5307DE/00000001/TH1_SaveGame0/savegame.txt")
        self.save.parent.mkdir(parents=True)
        self.save.write_bytes(b"valid campaign")
        (self.profile / "logs").mkdir()
        (self.profile / "logs" / "large.log").write_bytes(b"x" * 10000)
        (self.profile / "out.log").write_text("old log")
        (self.profile / "player-state-at-close.json").write_text('{"position":[1,2,3]}')
        (self.profile / "cache").mkdir()
        (self.profile / "cache" / "keep.dat").write_bytes(b"cache")
        self.store = self.root / "snapshots"
        self.build = self.root / "build"
        self.build.mkdir()
        checker = self.build / "check_save"
        checker.write_text("#!/bin/sh\nexit 0\n")
        checker.chmod(0o755)

    def valid_check(self, *args, **kwargs):
        return type("Result", (), {
            "returncode": 0, "stdout": f"{args[0][-1]} - OK (campaign, 52 used bytes)\n",
            "stderr": "",
        })()

    def test_snapshot_is_unique_verified_and_prunes_stale_runtime_files(self):
        with patch("campaign_checkpoint._paths", return_value=(self.build, self.root)), \
                patch("campaign_checkpoint.subprocess.run", side_effect=self.valid_check):
            first = snapshot(self.profile, self.store)
            second = snapshot(self.profile, self.store)
        self.assertNotEqual(first["profile"], second["profile"])
        for item in (first, second):
            profile = Path(item["profile"])
            self.assertEqual((profile / "ABCD/4D5307DE/00000001/TH1_SaveGame0/savegame.txt").read_bytes(),
                             b"valid campaign")
            self.assertEqual((profile / "cache/keep.dat").read_bytes(), b"cache")
            self.assertFalse((profile / "logs").exists())
            self.assertFalse((profile / "out.log").exists())
            self.assertFalse((profile / "player-state-at-close.json").exists())
            self.assertTrue((profile / "checkpoint.json").is_file())

    def test_latest_returns_newest_valid_snapshot(self):
        with patch("campaign_checkpoint._paths", return_value=(self.build, self.root)), \
                patch("campaign_checkpoint.subprocess.run", side_effect=self.valid_check) as checker:
            first = snapshot(self.profile, self.store)
            self.save.write_bytes(b"new valid campaign")
            second = snapshot(self.profile, self.store)
            checker.reset_mock()
            self.assertEqual(latest_profile(self.store), Path(second["profile"]))
            self.assertEqual(checker.call_count, 1)
            saved = Path(first["profile"]) / "ABCD/4D5307DE/00000001/TH1_SaveGame0/savegame.txt"
            saved.write_bytes(b"tampered")
            self.assertEqual(latest_profile(self.store), Path(second["profile"]))

    def test_bad_checker_output_blocks_publication(self):
        invalid = type("Result", (), {"returncode": 0, "stdout": "profile - OK (profile)", "stderr": ""})()
        with patch("campaign_checkpoint._paths", return_value=(self.build, self.root)), \
                patch("campaign_checkpoint.subprocess.run", return_value=invalid), \
                self.assertRaisesRegex(ValueError, "validation failed"):
            snapshot(self.profile, self.store)
        self.assertFalse(self.store.exists())

    def test_save_changing_during_check_is_rejected(self):
        calls = 0

        def change_on_check(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 1:
                self.save.write_bytes(b"changed during check")
            return self.valid_check(*args, **kwargs)

        with patch("campaign_checkpoint._paths", return_value=(self.build, self.root)), \
                patch("campaign_checkpoint.subprocess.run", side_effect=change_on_check), \
                self.assertRaisesRegex(RuntimeError, "changed during validation"):
            snapshot(self.profile, self.store)
        self.assertFalse(self.store.exists())

    def test_symlinks_are_rejected(self):
        link = self.profile / "linked"
        link.symlink_to(self.root, target_is_directory=True)
        with patch("campaign_checkpoint._paths", return_value=(self.build, self.root)), \
                self.assertRaisesRegex(ValueError, "symlink"):
            snapshot(self.profile, self.store)

    def test_cli_watch_is_bounded_and_dry_without_change(self):
        args = type("Args", (), {"base": self.profile.parents[1], "store": self.store,
                                  "build": self.build, "watch": 0.01, "interval": 0.005})()
        with patch("campaign_checkpoint._paths", return_value=(self.build, self.root)), \
                patch("campaign_checkpoint.subprocess.run", side_effect=self.valid_check):
            result = run(args)
        self.assertEqual(result["outcome"], "watch_finished")
        self.assertEqual(result["snapshots"], [])
        self.assertFalse(self.store.exists())

    def test_watch_snapshots_only_a_changed_stable_valid_save(self):
        clock = [0.0]
        wrote = [False]

        def tick(_seconds):
            clock[0] += 1.0
            if not wrote[0]:
                self.save.write_bytes(b"new valid campaign")
                wrote[0] = True

        args = type("Args", (), {"base": self.root / "base", "store": self.store,
                                  "build": self.build, "watch": 3, "interval": 1})()
        with patch("campaign_checkpoint._paths", return_value=(self.build, self.root)), \
                patch("campaign_checkpoint.subprocess.run", side_effect=self.valid_check), \
                patch("campaign_checkpoint.time.monotonic", side_effect=lambda: clock[0]), \
                patch("campaign_checkpoint.time.sleep", side_effect=tick):
            result = run(args)
        self.assertEqual(len(result["snapshots"]), 1)
        self.assertEqual(Path(result["snapshots"][0]["profile"]).parent, self.store)
        with patch("campaign_checkpoint._paths", return_value=(self.build, self.root)), \
                patch("campaign_checkpoint.subprocess.run", side_effect=self.valid_check):
            self.assertEqual(latest_profile(self.store, build=self.build),
                             Path(result["snapshots"][0]["profile"]))

    def test_watch_rechecks_latest_write_and_tolerates_empty_mid_write(self):
        clock = [0.0]
        sleeps = [0]

        def tick(_seconds):
            clock[0] += 1.0
            sleeps[0] += 1
            if sleeps[0] == 1:
                self.save.write_bytes(b"partial")
            elif sleeps[0] == 2:
                self.save.write_bytes(b"")
            elif sleeps[0] == 3:
                self.save.write_bytes(b"first completed write")
            elif sleeps[0] == 4:
                self.save.write_bytes(b"latest completed write")

        args = type("Args", (), {"base": self.root / "base", "store": self.store,
                                  "build": self.build, "watch": 7, "interval": 1})()
        with patch("campaign_checkpoint._paths", return_value=(self.build, self.root)), \
                patch("campaign_checkpoint.subprocess.run", side_effect=self.valid_check), \
                patch("campaign_checkpoint.time.monotonic", side_effect=lambda: clock[0]), \
                patch("campaign_checkpoint.time.sleep", side_effect=tick):
            result = run(args)
        self.assertEqual(len(result["snapshots"]), 1)
        saved = (Path(result["snapshots"][0]["profile"])
                 / "ABCD/4D5307DE/00000001/TH1_SaveGame0/savegame.txt")
        self.assertEqual(saved.read_bytes(), b"latest completed write")

    def test_nonfinite_watch_options_are_rejected(self):
        for watch, interval in ((float("inf"), 1), (float("nan"), 1),
                                (1, float("inf")), (1, float("nan"))):
            args = type("Args", (), {"base": self.root / "base", "store": self.store,
                                      "build": self.build, "watch": watch,
                                      "interval": interval})()
            with self.subTest(watch=watch, interval=interval), self.assertRaisesRegex(ValueError, "nonnegative"):
                run(args)


if __name__ == "__main__":
    unittest.main()
