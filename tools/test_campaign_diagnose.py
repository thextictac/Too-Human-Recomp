"""Focused offline checks for campaign_diagnose."""

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import campaign_diagnose


class CampaignDiagnoseTests(unittest.TestCase):
    def test_groups_and_correlates_runtime_call(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            run = base / "run"
            log = run / "logs/launch-test/toohuman.log"
            log.parent.mkdir(parents=True)
            stamp = datetime.fromisoformat("2026-12-26 17:20:28.796").timestamp()
            (run / "steps.jsonl").write_text("\n".join(json.dumps({
                "status": "step", "step": number, "recorded_at": stamp + (number - 9069) * 0.5,
                "action": {"buttons": ["a"]}, "player_state": {
                    "status": "playing", "checkpoint_map": "w01_ice_forest",
                    "position": [1, 2, 3], "health": 120,
                },
            }) for number in (9069, 9070)) + "\n")
            log.write_bytes(
                b"[2026-12-26 17:20:28.796] [error] [port-discovery] unregistered function call: "
                b"0x824D6DD0 guest_lr=0x824E91D4 guest_sp=0x7036F120\n"
                b"[2026-12-26 17:20:29.000] Unhandled guest access violation\n"
            )
            report = campaign_diagnose.diagnose(base)
            call = next(item for item in report["errors"] if item["category"] == "unregistered_call")
            self.assertEqual(call["count"], 1)
            self.assertEqual(call["address"], "0X824D6DD0")
            self.assertEqual(call["lr"], "0X824E91D4")
            self.assertEqual(call["examples"][0]["context"]["event"]["step"], 9069)
            generated = Path(campaign_diagnose.__file__).resolve().parents[1] / "port/generated/default/toohuman_init.cpp"
            if generated.is_file():
                self.assertTrue(call["symbol_status"]["generated_symbol"])
            else:
                self.assertFalse(call["symbol_status"]["generated_symbol"])
            self.assertTrue(call["symbol_status"]["manifest_entry"])
            self.assertFalse(call["symbol_status"]["runtime_verified"])
            self.assertEqual(report["errors"][0]["category"], "guest_fault")

    def test_legacy_screenshot_mtime_must_stay_inside_run(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            run = base / "run"
            run.mkdir()
            shot = run / "frame.png"
            shot.write_bytes(b"x")
            (run / "steps.jsonl").write_text(json.dumps({"status": "step", "step": 7,
                "screenshot": str(shot), "player_state": {"status": "playing"}}) + "\n")
            points, source, truncated = campaign_diagnose._timeline(run, 10)
            self.assertEqual(source, "screenshot_mtime")
            self.assertEqual(points[0][1]["step"], 7)
            self.assertFalse(truncated)
            (run / "steps.jsonl").write_text(json.dumps({"status": "step", "step": 8,
                "screenshot": "/tmp/outside.png"}) + "\n")
            self.assertEqual(campaign_diagnose._timeline(run, 10)[0], [])

    def test_timeline_retention_is_bounded(self):
        with tempfile.TemporaryDirectory() as temporary:
            run = Path(temporary) / "run"
            run.mkdir()
            (run / "steps.jsonl").write_text("\n".join(json.dumps({"status": "step",
                "step": i, "recorded_at": float(i)}) for i in range(12)))
            points, _, truncated = campaign_diagnose._timeline(run, 4)
            self.assertEqual(len(points), 4)
            self.assertTrue(truncated)


if __name__ == "__main__":
    unittest.main()
