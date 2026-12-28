"""Regression tests for offline campaign route mapping."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from campaign_atlas import ingest_run, run


def event(step, xyz, *, map_name="map-a", pawn=7, status="playing", flags=(), actors=()):
    return {"status": "step", "step": step, "recorded_at": 1000 + step,
            "player_state": {"status": status, "checkpoint_map": map_name,
                             "pawn": pawn, "sequence": step,
                             "position": xyz, "yaw_deg": 90,
                             "game_flags": list(flags), "checkpoint_flags": [],
                             "actors": list(actors)}}


def write_run(root, rows):
    root.mkdir(parents=True, exist_ok=True)
    with (root / "steps.jsonl").open("w") as output:
        for row in rows:
            output.write(json.dumps(row) + "\n")


class Atlas(unittest.TestCase):
    def test_ingest_keeps_maps_separate_and_marks_breaks(self):
        rows = [
            event(1, [0, 0, 0], flags=("GAME_F_START",)),
            event(2, [10, 0, 0], flags=("GAME_F_START",)),
            event(3, [12, 0, 0], flags=("GAME_F_START",)),
            event(4, [13, 0, 0], flags=("GAME_F_START",)),
            event(5, [3000, 0, 0]),  # discontinuity
            event(6, [3010, 0, 0], map_name="map-b"),
            event(7, [3020, 0, 0], map_name="map-b", pawn=8),
            event(9, [3030, 0, 0], map_name="map-b", pawn=8),  # step gap
        ]
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "run-a"
            write_run(path, rows)
            result, summary = ingest_run(path, spacing=100)
        self.assertEqual(summary["samples"], 8)
        self.assertEqual(summary["breaks"], 4)
        self.assertEqual(summary["stalls"], 1)
        self.assertEqual([seg["checkpoint_map"] for seg in result["segments"]],
                         ["map-a", "map-a", "map-b", "map-b", "map-b"])
        self.assertEqual(result["segments"][0]["points"][0].get("flags_set"), None)
        reasons = [seg["breaks"][0]["reason"] for seg in result["segments"][1:]]
        self.assertEqual(reasons, ["large_position_discontinuity", "map_transition",
                                   "pawn_transition", "step_gap"])
        self.assertGreaterEqual(result["segments"][0]["stalls"][0]["last_step"], 4)

    def test_flag_and_encounter_evidence_kept_without_every_sample(self):
        target = {"ptr": 99, "vt": 123, "hp": 100, "max": 200, "player": False}
        hurt = {**target, "hp": 80}
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "run"
            write_run(path, [event(1, [0, 0, 0], flags=("A",), actors=(target,)),
                             event(2, [10, 0, 0], flags=("A",), actors=(target,)),
                             event(3, [20, 0, 0], flags=("A", "B"), actors=(hurt,)),
                             event(4, [30, 0, 0], flags=("A", "B"), actors=(hurt,))])
            result, _ = ingest_run(path, spacing=100)
        points = result["segments"][0]["points"]
        self.assertEqual([p["step"] for p in points], [1, 3, 4])
        self.assertEqual(points[0].get("flags_set"), None)
        self.assertEqual(points[1]["flags_set"], ["B"])
        self.assertEqual(points[1]["events"][0]["type"], "actors")
        self.assertEqual(points[1]["events"][0]["changed"][0]["hp"], 80)

    def test_plan_refuses_discontinuity_and_emits_bounded_waypoints(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            run_dir = base / "run"
            rows = [event(i, [i * 50, 0, 0]) for i in range(1, 22)]
            rows += [event(22, [5000, 0, 0]), event(23, [5050, 0, 0])]
            write_run(run_dir, rows)
            output = base / "atlas.json"
            args = SimpleNamespace(base=base, output=output, merge=[], spacing=100,
                                   plan=base / "route.json", run_id=None, start=1, end=21)
            result = run(args)
            plan = json.loads(args.plan.read_text())
            self.assertTrue(result["ok"])
            self.assertEqual(plan["checkpoint_map"], "map-a")
            self.assertEqual(plan["waypoints"][0], [50, 0])
            self.assertEqual(plan["waypoints"][-1], [1050, 0])
            self.assertLessEqual(len(plan["waypoints"]), 100)
            self.assertEqual(plan["source"]["start_xyz"], [50, 0, 0])
            args.plan = base / "single.json"
            args.start = args.end = 2
            run(args)
            single = json.loads(args.plan.read_text())
            self.assertEqual(single["waypoints"], [[100, 0]])
            self.assertEqual(single["source"]["start_xyz"], [100, 0, 0])
            args.plan = base / "bad.json"
            args.start, args.end = 18, 23
            with self.assertRaisesRegex(ValueError, "continuous map segment"):
                run(args)
            self.assertFalse(args.plan.exists())

    def test_export_caps_a_long_winding_route_and_keeps_exact_ends(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            rows = [event(i, [i * 120, (i % 2) * 40, 0]) for i in range(1, 401)]
            write_run(base / "run", rows)
            args = SimpleNamespace(base=base, output=base / "atlas.json", merge=[], spacing=100,
                                   plan=base / "plan.json", run_id=None, start=2, end=399)
            run(args)
            plan = json.loads(args.plan.read_text())
        self.assertLessEqual(len(plan["waypoints"]), 100)
        self.assertEqual(plan["waypoints"][0], [240, 0])
        self.assertEqual(plan["waypoints"][-1], [47880, 40])

    def test_merge_preserves_existing_map_runs_and_refuses_duplicate(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            write_run(base / "run", [event(1, [0, 0, 0])])
            other = base / "other"
            write_run(other, [event(1, [0, 0, 0], map_name="map-b")])
            args = SimpleNamespace(base=base, output=None, merge=[other], spacing=100,
                                   plan=None, run_id=None, start=None, end=None)
            run(args)
            atlas = json.loads((base / "atlas.json").read_text())
            self.assertEqual(set(atlas["maps"]), {"map-a", "map-b"})
            with self.assertRaisesRegex(ValueError, "already in atlas"):
                run(args)

    def test_missing_primary_and_existing_plan_are_rejected_without_overwrite(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            args = SimpleNamespace(base=base, output=None, merge=[], spacing=100,
                                   plan=None, run_id=None, start=None, end=None)
            with self.assertRaisesRegex(ValueError, "missing primary run"):
                run(args)
            write_run(base / "run", [event(1, [0, 0, 0])])
            args.plan = base / "route.json"
            args.start = args.end = 1
            args.plan.write_text("keep me")
            with self.assertRaises(FileExistsError):
                run(args)
            self.assertEqual(args.plan.read_text(), "keep me")


if __name__ == "__main__":
    unittest.main()
