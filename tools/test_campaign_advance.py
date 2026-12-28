"""Offline tests for bounded autonomous waypoint execution."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from campaign_advance import advance, load_plan


class FakeSession:
    def __init__(self, *, position=(0, 0, 0), map_name="tree", flags=()):
        self.state = {"status": "playing", "position": list(position), "sequence": 1,
                      "pawn": 1,
                      "sample_age_seconds": .1, "checkpoint_map": map_name,
                      "game_flags": list(flags), "checkpoint_flags": []}
        self.calls = []
        self.behavior = "move"
        self.combat_count = 0

    def player(self):
        return dict(self.state)

    def go_to(self, x, y, **kw):
        self.calls.append((x, y, kw))
        if self.behavior == "move":
            dx, dy = x - self.state["position"][0], y - self.state["position"][1]
            self.state["position"][0] += dx * .6
            self.state["position"][1] += dy * .6
        elif self.behavior == "flag":
            self.state["game_flags"].append("GAME_F_DONE")
        elif self.behavior == "map":
            self.state["checkpoint_map"] = "new_map"
        elif self.behavior == "stale":
            self.state["sample_age_seconds"] = 5
        elif self.behavior == "oscillate":
            self.state["position"][0] = 50 if len(self.calls) % 2 else 0
        elif self.behavior == "pawn":
            self.state["pawn"] = 2
        return True


class PlanTests(unittest.TestCase):
    def test_valid_plan_normalizes_coordinates(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "plan.json"
            path.write_text(json.dumps({"version": 1, "checkpoint_map": "tree",
                                        "flag": "CHK_ICE_FOREST_3",
                                        "waypoints": [[1, 2], [3.5, -4]]}))
            self.assertEqual(load_plan(path), {"waypoints": [(1., 2.), (3.5, -4.)],
                                               "checkpoint_map": "tree",
                                               "flag": "CHK_ICE_FOREST_3"})

    def test_invalid_or_oversized_plan_rejected(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "plan.json"
            for data in ([], {"waypoints": []}, {"waypoints": [[1]]},
                         {"waypoints": [[float("nan"), 1]]},
                         {"waypoints": [[1, 2]] * 101},
                         {"waypoints": [[1, 2]], "flag": "not-a-flag"}):
                with self.subTest(data=str(data)[:30]):
                    path.write_text(json.dumps(data))
                    with self.assertRaises(ValueError):
                        load_plan(path)


class AdvanceTests(unittest.TestCase):
    def test_atlas_endpoint_guards_reject_wrong_floor_and_distant_start(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "route.json"
            path.write_text(json.dumps({"waypoints": [[0, 0], [100, 0]],
                                        "source": {"start_xyz": [0, 0, 0], "end_xyz": [100, 0, 500]}}))
            plan = load_plan(path)
        for pos in [(0, 0, 400), (700, 0, 0)]:
            session = FakeSession(position=pos)
            self.assertEqual(advance(session, **plan, execute=True)["outcome"], "start_mismatch")
            self.assertEqual(session.calls, [])
        self.assertEqual(advance(FakeSession(), **plan, execute=True)["outcome"], "floor_mismatch")

    def test_dry_run_never_reads_or_moves_session(self):
        session = FakeSession()
        result = advance(session, [(100, 0)], execute=False)
        self.assertEqual(result["outcome"], "dry_run")
        self.assertEqual(session.calls, [])

    def test_reaches_waypoint_in_bounded_batches(self):
        session = FakeSession()
        result = advance(session, [(500, 0)], execute=True, max_batches=8,
                         cycles_per_batch=2, max_polls=8)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["outcome"], "waypoints_reached")
        self.assertLessEqual(len(session.calls), 8)
        self.assertTrue(all(c[2]["max_cycles"] == 2 and c[2]["max_polls"] == 8
                            for c in session.calls))

    def test_checkpoint_mismatch_stops_before_input(self):
        session = FakeSession(map_name="other")
        result = advance(session, [(100, 0)], checkpoint_map="tree", execute=True)
        self.assertEqual(result["outcome"], "checkpoint_mismatch")
        self.assertEqual(session.calls, [])

    def test_flag_and_map_changes_stop_after_batch(self):
        for behavior, outcome in (("flag", "target_flag"), ("map", "map_changed")):
            session = FakeSession()
            session.behavior = behavior
            result = advance(session, [(500, 0)], flag="GAME_F_DONE", execute=True)
            self.assertEqual(result["outcome"], outcome)
            self.assertEqual(len(session.calls), 1)

    def test_target_flag_unreached_is_failure(self):
        session = FakeSession()
        result = advance(session, [(120, 0)], flag="GAME_F_DONE", execute=True)
        self.assertEqual(result["outcome"], "target_flag_unreached")
        self.assertFalse(result["ok"])

    def test_player_replacement_stops_batch(self):
        session = FakeSession()
        session.behavior = "pawn"
        result = advance(session, [(500, 0)], execute=True)
        self.assertEqual(result["outcome"], "player_changed")

    def test_stale_telemetry_stops_and_reports(self):
        session = FakeSession()
        session.behavior = "stale"
        with self.assertRaisesRegex(RuntimeError, "fresh"):
            advance(session, [(500, 0)], execute=True)
        self.assertEqual(len(session.calls), 1)

    def test_stall_stops_without_retries(self):
        session = FakeSession()
        session.behavior = "fixed"
        result = advance(session, [(500, 0)], execute=True)
        self.assertEqual(result["outcome"], "stalled")
        self.assertEqual(len(session.calls), 1)

    def test_combat_callback_is_verified_and_bounded(self):
        session = FakeSession()
        reports = []
        def combat(s):
            reports.append(s)
            return {"ok": False, "outcome": "no_damage"}
        result = advance(session, [(500, 0)], execute=True, combat=combat)
        self.assertEqual(result["outcome"], "combat_unconfirmed")
        self.assertEqual(len(reports), 1)

    def test_combat_runs_when_already_at_waypoint(self):
        session = FakeSession(position=(100, 0, 0))
        reports = []
        def combat(s):
            reports.append(s)
            return {"ok": True, "outcome": "clear"}
        result = advance(session, [(100, 0)], execute=True, combat=combat)
        self.assertTrue(result["ok"])
        self.assertEqual(len(reports), 1)

    def test_invalid_bounds_rejected_before_input(self):
        session = FakeSession()
        with self.assertRaises(ValueError):
            advance(session, [(500, 0)], execute=True, max_batches=1000)
        self.assertEqual(session.calls, [])


if __name__ == "__main__":
    unittest.main()
