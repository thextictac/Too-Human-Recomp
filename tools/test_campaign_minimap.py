"""Offline regression tests for the campaign minimap."""

import argparse
import builtins
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from campaign_minimap import _atlas_trail, _recent_trail, add_arguments, render, run


def state(step=1, *, x=0, y=0, z=10, pawn=7, map_name="ice"):
    return {
        "status": "playing", "sequence": step, "pawn": pawn,
        "position": [x, y, z], "yaw_deg": 90, "health": 80, "max_health": 100,
        "checkpoint_map": map_name, "sample_age_seconds": .2,
        "actors": [
            {"player": True, "ptr": pawn, "x": x, "y": y, "z": z, "hp": 80},
            {"player": False, "ptr": 8, "vt": 100, "x": 300, "y": 0,
             "z": 35, "hp": 12, "max": 100},
        ],
        "cells": [{"ptr": 9, "vt": 200, "x": -400, "y": 0, "z": 0, "hp": 42}],
    }


def event(step, sample, *, action=None):
    return {"status": "step", "step": step, "action": action or {"polls": 5},
            "player_state": sample}


class Minimap(unittest.TestCase):
    def test_renders_player_facing_trail_hostile_cell_and_objective(self):
        current = state(3, x=200, y=100)
        events = [event(1, state(1)), event(2, state(2, x=100, y=40)),
                  event(3, current)]
        image = render(current, events, radius=1000, objective=(700, 200),
                       objective_label="Lift")
        self.assertEqual(image.size, (1050, 760))
        self.assertEqual(image.mode, "RGB")
        colors = {color for count, color in image.getcolors(maxcolors=1_000_000)}
        for color in ("#23313d", "#49c4ff", "#ff6675", "#ffd166", "#5bb98b", "#c998ff"):
            rgb = tuple(int(color[i:i+2], 16) for i in (1, 3, 5))
            self.assertIn(rgb, colors)

    def test_rejects_invalid_player_telemetry_and_radius(self):
        with self.assertRaisesRegex(ValueError, "no usable"):
            render({"status": "no_player", "position": None}, [])
        with self.assertRaisesRegex(ValueError, "positive"):
            render(state(), [], radius=0)

    def test_trail_does_not_join_teleports_or_map_changes(self):
        samples = [event(1, state(1, x=0)), event(2, state(2, x=100)),
                   event(3, state(3, x=9000)),
                   event(4, state(4, x=9100, map_name="other")),
                   event(5, state(5, x=200))]
        trail = _recent_trail(samples, state(5, x=200), None, 20)
        self.assertEqual(trail, [(0, 0, 10), (100, 0, 10), None, (9000, 0, 10),
                                 None, (200, 0, 10)])

    def test_atlas_matches_by_map_height_and_proximity_across_runs(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "atlas.json"
            path.write_text(json.dumps({"version": 1, "maps": {"ice": {"runs": [
                {"segments": [
                    {"checkpoint_map": "other", "points": [{"xyz": [0, 0, 0]}]},
                    {"checkpoint_map": "ice", "points": [
                        {"xyz": [-100, 0, 0], "pawn": 999}, {"xyz": [0, 0, 0], "pawn": 999}]},
                    {"checkpoint_map": "ice", "points": [{"xyz": [1, 1, 4000], "pawn": 7}]},
                ]}]}}}))
            points, note = _atlas_trail(path, "ice", 7, [0, 0, 0], 1000)
            self.assertEqual(points, [[-100, 0, 0], [0, 0, 0]])
            self.assertIsNone(note)

    def test_atlas_and_recent_path_are_clipped_to_map_panel(self):
        with TemporaryDirectory() as tmp:
            atlas = Path(tmp) / "atlas.json"
            atlas.write_text(json.dumps({"version": 1, "maps": {"ice": {"runs": [
                {"segments": [{"checkpoint_map": "ice", "points": [
                    {"xyz": [-5000, 0, 0], "pawn": 99}, {"xyz": [5000, 0, 0], "pawn": 99}]}]}]}}}))
            image = render(state(), [], radius=1000, atlas=atlas)
            self.assertNotEqual(image.getpixel((750, 380)), (76, 114, 144))

    def test_pillow_is_optional_until_render(self):
        real_import = builtins.__import__

        def without_pillow(name, *args, **kwargs):
            if name.startswith("PIL"):
                raise ImportError("synthetic no Pillow")
            return real_import(name, *args, **kwargs)

        with mock.patch("builtins.__import__", side_effect=without_pillow):
            parser = argparse.ArgumentParser()
            add_arguments(parser)
            with self.assertRaisesRegex(RuntimeError, "requires Pillow"):
                render(state(), [])

    def test_live_and_recorded_render_and_refuses_overwrite(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "run").mkdir()
            state_path = base / "run/player-state.json"
            state_path.write_text(json.dumps(state()))
            steps_path = base / "run/steps.jsonl"
            steps_path.write_text(json.dumps(event(1, state())) + "\n")
            parser = argparse.ArgumentParser()
            add_arguments(parser)
            out = base / "map.png"
            args = parser.parse_args(["--output", str(out)])
            result = run(argparse.Namespace(**vars(args), base=base))
            self.assertTrue(result["ok"])
            self.assertTrue(out.is_file())
            from PIL import Image
            with Image.open(out) as image:
                self.assertEqual(image.size, (1050, 760))
            with self.assertRaisesRegex(FileExistsError, "refusing to overwrite"):
                run(argparse.Namespace(**vars(args), base=base))
            recorded = argparse.Namespace(**(vars(args) | {"base": base, "step": 1}))
            out2 = base / "recorded.png"
            recorded.output = out2
            self.assertEqual(run(recorded)["source"], "recorded step 1")

    def test_recorded_history_limit_is_honored(self):
        from campaign_minimap import _load_sample
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "run").mkdir()
            (base / "run/steps.jsonl").write_text("".join(
                json.dumps(event(i, state(i, x=i * 10))) + "\n" for i in range(1, 8)))
            _, events, source = _load_sample(base, 7, history=3)
            self.assertEqual([item["step"] for item in events], [5, 6, 7])
            self.assertEqual(source, "recorded step 7")

    def test_unknown_step_is_reported(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "run").mkdir()
            (base / "run/steps.jsonl").write_text(json.dumps(event(1, state())) + "\n")
            with self.assertRaisesRegex(ValueError, "recorded step 2"):
                from campaign_minimap import _load_sample
                _load_sample(base, 2)

    def test_large_live_log_reads_only_latest_steps(self):
        from campaign_minimap import _read_steps
        records = []
        for step in range(1, 1200):
            records.append(json.dumps(event(step, state(step, x=step))) + "\n")
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "steps.jsonl"
            path.write_text("".join(records))
            tail = _read_steps(path, limit=25)
            self.assertEqual(len(tail), 25)
            self.assertEqual(tail[0]["step"], 1175)
            self.assertEqual(tail[-1]["step"], 1199)
            historical = _read_steps(path, step=17, limit=5)
            self.assertEqual([e["step"] for e in historical], [13, 14, 15, 16, 17])


if __name__ == "__main__":
    unittest.main()
