"""Offline tests for replay compilation and progress guards."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from campaign_replay import compile_route


def event(step, *, map_name="w02_00", flags=(), position=(0, 0, 0), idle=None):
    row = {"status": "step", "step": step, "player_state": {
        "status": "playing", "checkpoint_map": map_name, "game_flags": list(flags),
        "checkpoint_flags": [], "position": list(position)}}
    if idle is not None:
        row["idle_seconds"] = idle
    return row


class CampaignReplay(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source = Path(self.tmp.name) / "run"
        self.source.mkdir()
        self.steps = [
            {"polls": 7, "buttons": ["a"], "delay_before": 8},
            {"wait": 1, "delay_before": 2},
            {"polls": 12, "ly": 24000},
            {"action": "save"},
        ]
        (self.source / "route.json").write_text(json.dumps({
            "version": 1, "checkpoint": "snapshot", "steps": self.steps, "goal": "goal.json"}))
        rows = [event(1, flags=["GAME_F_A"], idle=6),
                event(2, flags=["GAME_F_A"], idle=0),
                event(3, map_name="w02_01", flags=["GAME_F_A", "GAME_F_B"], idle=0),
                event(4, map_name="w02_01", flags=["GAME_F_A", "GAME_F_B"])]
        for row, action in zip(rows, self.steps):
            row["action"] = action
        (self.source / "steps.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))

    def test_subtracts_recorded_idle_and_preserves_wait_and_intentional_delay(self):
        result = compile_route(self.source, output=Path(self.tmp.name) / "fast.json")
        data = json.loads(Path(result["output"]).read_text())
        self.assertEqual(data["steps"][0]["delay_before"], 2)
        self.assertEqual(data["steps"][2], {"wait": 1, "delay_before": 2})
        self.assertEqual(result["removed_idle_seconds"], 6)
        self.assertEqual(result["preserved_delay_seconds"], 4)

    def test_inserts_map_and_flag_guards_after_transition_action(self):
        result = compile_route(self.source, output=Path(self.tmp.name) / "guarded.json")
        steps = json.loads(Path(result["output"]).read_text())["steps"]
        self.assertEqual(steps[0], {"polls": 7, "buttons": ["a"], "delay_before": 2})
        self.assertEqual(steps[1]["expect_checkpoint_map"], "w02_00")
        self.assertEqual(steps[2], self.steps[1])
        self.assertEqual(steps[3], self.steps[2])
        self.assertEqual(steps[4]["expect_checkpoint_map"], "w02_01")
        self.assertEqual(steps[5]["expect_flag"], "GAME_F_B")
        self.assertEqual(steps[6], self.steps[3])
        self.assertEqual(result["guards"], 3)

    def test_loading_and_first_playable_input_keep_delays(self):
        rows = [event(i) for i in range(1, 5)]
        rows[0]["player_state"] = {"status": "no_player"}
        (self.source / "steps.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
        result = compile_route(self.source, legacy_delay_cap=1)
        self.assertEqual(result["preserved_delay_seconds"], 10)
        self.assertEqual(result["removed_legacy_seconds"], 0)

    def test_range_is_one_based_inclusive_and_keeps_checkpoint_and_goal(self):
        target = Path(self.tmp.name) / "slice.json"
        result = compile_route(self.source, start_step=2, end_step=3, output=target)
        data = json.loads(target.read_text())
        self.assertEqual(result["actions"], 2)
        self.assertEqual(data["checkpoint"], "snapshot")
        self.assertEqual(data["goal"], str((self.source / "goal.json").resolve()))
        self.assertEqual(data["steps"][0], self.steps[1])
        self.assertEqual(data["steps"][1], self.steps[2])

    def test_legacy_delay_is_preserved_without_explicit_cap(self):
        rows = [event(i) for i in range(1, 5)]
        (self.source / "steps.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
        target = Path(self.tmp.name) / "legacy.json"
        result = compile_route(self.source, output=target)
        self.assertEqual(json.loads(target.read_text())["steps"][0]["delay_before"], 8)
        self.assertEqual(result["removed_idle_seconds"], 0)

    def test_legacy_delay_cap_is_opt_in_and_reported(self):
        rows = [event(i) for i in range(1, 5)]
        (self.source / "steps.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
        target = Path(self.tmp.name) / "capped.json"
        result = compile_route(self.source, output=target, legacy_delay_cap=1)
        self.assertEqual(json.loads(target.read_text())["steps"][0]["delay_before"], 1)
        self.assertIn("legacy delay cap can shorten intentional waits in old recordings", result["warnings"])

    def test_discontinuity_and_unrecorded_pose_are_reported(self):
        rows = [event(1), event(2, position=(5000, 0, 0)), event(3), event(4)]
        (self.source / "steps.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
        (self.source / "poses.jsonl").write_text('{"command":"face 90"}\n')
        result = compile_route(self.source, output=Path(self.tmp.name) / "diagnostic.json")
        self.assertEqual(result["discontinuities"], [
            {"step": 2, "distance": 5000.0}, {"step": 3, "distance": 5000.0}])
        self.assertEqual(result["pose_commands"], 1)
        self.assertEqual(len(result["warnings"]), 2)

    def test_missing_events_warn_but_actions_remain(self):
        (self.source / "steps.jsonl").write_text(json.dumps(event(1)) + "\n")
        result = compile_route(self.source, start_step=1, end_step=3,
                               output=Path(self.tmp.name) / "missing.json")
        self.assertTrue(result["ok"])
        self.assertEqual(result["actions"], 3)
        self.assertEqual(len(result["warnings"]), 1)

    def test_never_overwrites_existing_or_source_route(self):
        output = self.source / "route.replay.json"
        output.write_text("keep me")
        with self.assertRaisesRegex(ValueError, "refusing to overwrite"):
            compile_route(self.source)
        self.assertEqual(output.read_text(), "keep me")
        staging = self.source / "staged.json.next"
        staging.write_text("keep staging")
        with self.assertRaisesRegex(ValueError, "staging file"):
            compile_route(self.source, output=self.source / "staged.json")
        self.assertEqual(staging.read_text(), "keep staging")
        with self.assertRaisesRegex(ValueError, "separate"):
            compile_route(self.source, output=self.source / "route.json")

    def test_mismatched_event_cannot_reduce_delay(self):
        rows = [event(i, idle=7) for i in range(1, 5)]
        for row, action in zip(rows, self.steps):
            row["action"] = dict(action)
        rows[0]["action"]["buttons"] = ["b"]
        (self.source / "steps.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
        target = Path(self.tmp.name) / "mismatch.json"
        result = compile_route(self.source, output=target, legacy_delay_cap=1)
        self.assertEqual(json.loads(target.read_text())["steps"][0]["delay_before"], 8)
        self.assertEqual(result["mismatched_event_steps"], [1])

    def test_relative_goal_is_resolved_from_source_when_output_moves(self):
        output = Path(self.tmp.name) / "elsewhere" / "slice.json"
        compile_route(self.source, output=output)
        data = json.loads(output.read_text())
        self.assertEqual(data["goal"], str((self.source / "goal.json").resolve()))
        self.assertTrue(any("original checkpoint" in warning for warning in
                            compile_route(self.source, start_step=2, output=Path(self.tmp.name) / "mid.json")["warnings"]))

    def test_invalid_ranges_and_routes_fail_before_write(self):
        target = Path(self.tmp.name) / "invalid.json"
        for start, end in ((0, 1), (3, 2), (1, 5)):
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                compile_route(self.source, start_step=start, end_step=end, output=target)
            self.assertFalse(target.exists())
        route = json.loads((self.source / "route.json").read_text())
        route["steps"][0] = {"action": "not-real"}
        (self.source / "route.json").write_text(json.dumps(route))
        with self.assertRaisesRegex(ValueError, "source step 1"):
            compile_route(self.source, output=target)
        self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
