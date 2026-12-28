"""Focused offline tests for campaign checkpoint build and checker selection."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import campaign_checkpoint
from campaign_checkpoint import (
    _infer_session_build,
    _paths,
    run,
    snapshot,
    validate_profile,
)


class CheckerSelectionTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.base = self.root / "session"
        self.profile = self.base / "run" / "profile"
        self.save = self.profile / "ABCD/4D5307DE/00000001/TH1_SaveGame0/savegame.txt"
        self.save.parent.mkdir(parents=True)
        self.save.write_bytes(b"valid campaign")
        self.store = self.root / "snapshots"
        self.data = self.root / "extracted"
        self.data.mkdir()
        self.default_build = self.root / "configured-build"
        self.default_build.mkdir()
        self.trusted = self.root / "repo" / "port" / "out"
        self.trusted.mkdir(parents=True)
        self.launcher_log = self.base / "run" / "launcher.log"

    def make_build(self, path, *, runnable=True):
        path.mkdir(parents=True, exist_ok=True)
        checker = path / "check_save"
        checker.write_text("#!/bin/sh\nexit 0\n" if runnable else "not executable\n")
        checker.chmod(0o755 if runnable else 0o644)
        return path

    def write_launcher(self, *libraries):
        self.launcher_log.write_text("".join(
            f"[launcher] Loaded {library} (build ID abc123)\n" for library in libraries))

    def valid_check(self, calls):
        def check(args, **kwargs):
            calls.append(args)
            return type("Result", (), {
                "returncode": 0,
                "stdout": f"{args[-1]} - OK (campaign, 52 used bytes)\n",
                "stderr": "",
            })()
        return check

    def context(self):
        return patch.multiple(
            campaign_checkpoint,
            TRUSTED_BUILD_ROOT=self.trusted,
        )

    def test_explicit_build_is_honored_over_trusted_session_build(self):
        explicit = self.make_build(self.root / "explicit-build")
        staged = self.make_build(self.trusted / "staged")
        self.write_launcher(staged / "librexruntime.so")
        calls = []
        with self.context(), patch("launch.runtime_paths",
                                   return_value=(self.default_build, self.data, self.root)), \
                patch("campaign_checkpoint.subprocess.run", side_effect=self.valid_check(calls)):
            self.assertEqual(_paths(explicit, session=self.base),
                             (explicit.resolve(), self.data))
            result = snapshot(self.profile, self.store, build=explicit, session=self.base)
        self.assertEqual(result["outcome"], "snapshot_created")
        self.assertEqual(len(calls), 2)
        self.assertEqual([call[0] for call in calls],
                         [str(explicit.resolve() / "check_save")] * 2)

    def test_session_build_is_inferred_only_inside_trusted_port_out(self):
        staged = self.make_build(self.trusted / "iceforest-20261227")
        self.write_launcher(staged / "librexgpu-xenos.so", staged / "librexruntime.so")
        calls = []
        with self.context(), patch("launch.runtime_paths",
                                   return_value=(self.default_build, self.data, self.root)), \
                patch("campaign_checkpoint.subprocess.run", side_effect=self.valid_check(calls)):
            self.assertEqual(_paths(None, session=self.base), (staged.resolve(), self.data))
            result = snapshot(self.profile, self.store, session=self.base)
        self.assertEqual(result["outcome"], "snapshot_created")
        self.assertEqual(calls[0][0], str(staged.resolve() / "check_save"))

    def test_snapshot_infers_session_from_profile_layout(self):
        staged = self.make_build(self.trusted / "staged")
        self.write_launcher(staged / "librexruntime.so")
        calls = []
        with self.context(), patch("launch.runtime_paths",
                                   return_value=(self.default_build, self.data, self.root)), \
                patch("campaign_checkpoint.subprocess.run", side_effect=self.valid_check(calls)):
            snapshot(self.profile, self.store)
        self.assertEqual(calls[0][0], str(staged.resolve() / "check_save"))

    def test_untrusted_session_build_is_never_executed(self):
        outside = self.make_build(self.root / "untrusted-build")
        self.write_launcher(outside / "librexruntime.so")
        with self.context(), patch("launch.runtime_paths",
                                   return_value=(self.default_build, self.data, self.root)), \
                patch("campaign_checkpoint.subprocess.run") as check:
            self.assertIsNone(_infer_session_build(self.base))
            self.assertEqual(_paths(None, session=self.base), (self.default_build, self.data))
            with self.assertRaisesRegex(ValueError, "missing or not executable") as caught:
                snapshot(self.profile, self.store, session=self.base)
            check.assert_not_called()
        message = str(caught.exception)
        self.assertIn("--build", message)
        self.assertIn("check_save", message)
        self.assertNotIn(str(outside), message)

    def test_trusted_symlinks_and_launcher_symlink_are_rejected(self):
        outside = self.make_build(self.root / "outside")
        traversed = self.make_build(self.trusted / ".." / "outside-copy")
        self.write_launcher(traversed / "librexruntime.so")
        with self.context():
            self.assertIsNone(_infer_session_build(self.base))

        escaped = self.trusted / "escaped"
        escaped.symlink_to(outside, target_is_directory=True)
        self.write_launcher(escaped / "librexruntime.so")
        with self.context():
            self.assertIsNone(_infer_session_build(self.base))

        linked = self.make_build(self.trusted / "linked-checker")
        checker = linked / "check_save"
        checker.unlink()
        checker.symlink_to(outside / "check_save")
        self.write_launcher(linked / "librexruntime.so")
        with self.context():
            self.assertIsNone(_infer_session_build(self.base))

        self.launcher_log.unlink()
        real_log = self.root / "launcher-copy.log"
        real_log.write_text(f"[launcher] Loaded {linked / 'librexruntime.so'}\n")
        self.launcher_log.symlink_to(real_log)
        with self.context():
            self.assertIsNone(_infer_session_build(self.base))

    def test_missing_checker_error_is_actionable_and_lists_staged_builds(self):
        staged = self.make_build(self.trusted / "staged-ready")
        nested = self.make_build(self.trusted / "build" / "linux-amd64-release")
        missing = self.root / "missing-build"
        missing.mkdir()
        with self.context():
            with self.assertRaises(ValueError) as caught:
                validate_profile(self.profile, missing, self.data)
            message = str(caught.exception)
            self.assertIn(str(missing / "check_save"), message)
            self.assertIn("--build", message)
            self.assertIn(str(staged.resolve()), message)
            self.assertIn(str(nested.resolve()), message)

            args = type("Args", (), {"base": self.base, "store": self.store,
                                     "build": missing, "watch": 0.01, "interval": 0.005})()
            with self.assertRaisesRegex(ValueError, "--build"):
                run(args)
            args.watch = 0
            with self.assertRaisesRegex(ValueError, "--build"):
                run(args)

    def test_unrunnable_checker_reports_hint(self):
        broken = self.make_build(self.root / "broken-build", runnable=False)
        with self.context(), self.assertRaisesRegex(ValueError, "--build"):
            validate_profile(self.profile, broken, self.data)


if __name__ == "__main__":
    unittest.main()
