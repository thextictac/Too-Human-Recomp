import json
import os
import tempfile
import unittest
from pathlib import Path

from campaign_watch import _tail_events, inspect


def event(step, action, recorded_at=1000, **extra):
    return {"status": "step", "step": step, "action": action,
            "recorded_at": recorded_at, **extra}


class CampaignWatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.run = self.base / "run"
        self.run.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def write_events(self, events):
        (self.run / "steps.jsonl").write_text("".join(json.dumps(row) + "\n" for row in events))

    def fresh_state(self, now=1000):
        state = self.run / "player-state.json"
        state.write_text('{"position":[1,2,3]}')
        os.utime(state, (now, now))

    def test_summary_distinguishes_exited_session(self):
        (self.run / "summary.json").write_text(json.dumps({"status": "failed", "steps_completed": 8}))
        self.write_events([event(8, {"wait": 1}, recorded_at=1000)])
        os.utime(self.run / "summary.json", (1500, 1500))
        result = inspect(self.base, now=10_000)
        self.assertEqual(result["diagnostics"][0]["age_seconds"], 500)
        self.assertEqual(result["outcome"], "exited")
        self.assertEqual(result["summary_status"], "failed")

    def test_stale_telemetry_and_legacy_idle_tail(self):
        self.write_events([{k: v for k, v in event(4, {"wait": 1}).items()
                            if k != "recorded_at"}])
        steps = self.run / "steps.jsonl"
        os.utime(steps, (900, 900))
        (self.run / "player-state.json").write_text('{}')
        os.utime(self.run / "player-state.json", (800, 800))
        result = inspect(self.base, now=1000, stale_after=30, idle_after=50)
        codes = {diagnostic["code"] for diagnostic in result["diagnostics"]}
        self.assertIn("telemetry_stale", codes)
        self.assertIn("idle_tail", codes)
        idle = next(d for d in result["diagnostics"] if d["code"] == "idle_tail")
        self.assertEqual(idle["time_source"], "steps.jsonl mtime")

    def test_repeated_inputs_are_reported_with_fresh_telemetry(self):
        self.fresh_state()
        self.write_events([event(i, {"polls": 3, "rt": 120, "buttons": ["a"]})
                           for i in range(1, 8)])
        result = inspect(self.base, now=1000, stale_after=30)
        repeated = next(d for d in result["diagnostics"] if d["code"] == "repeated_commands")
        self.assertTrue(repeated["telemetry_fresh"])
        self.assertEqual(repeated["count"], 7)

    def test_combat_no_progress_requires_repeated_target_health(self):
        self.fresh_state()
        rows = [event(i, {"polls": 1, "rt": 200}, target={"ptr": "0x1", "hp": 42})
                for i in range(1, 7)]
        self.write_events(rows)
        result = inspect(self.base, now=1000)
        self.assertIn("combat_no_progress", {d["code"] for d in result["diagnostics"]})

    def test_large_trace_tail_read_is_bounded(self):
        trace = self.run / "steps.jsonl"
        with trace.open("wb") as stream:
            stream.write(b'{"status":"step","step":1}\n')
            stream.write(b" " * (2 * 1024 * 1024 + 128) + b"\n")
            stream.write((json.dumps(event(99, {"wait": 2})) + "\n").encode())
        rows = _tail_events(trace, limit=2048)
        self.assertEqual([row["step"] for row in rows], [99])


if __name__ == "__main__":
    unittest.main()
