"""Offline regressions for short waypoint legs and intermediate crossings."""

import math
import unittest
from contextlib import redirect_stdout
from io import StringIO

from campaign_advance import advance
from playtest_autopilot import Session
from test_autopilot_movement import FakeSession


class QuantizedSession(FakeSession):
    """World model with a minimum movement step regardless of small stick input."""

    def __init__(self, *args, step=48.0, **kwargs):
        super().__init__(*args, **kwargs)
        self.step = step

    def player(self):
        return {"status": "playing", "sequence": len(self.commands), "pawn": 1,
                "position": list(self.xyz), "sample_age_seconds": 0.1}

    def _apply(self, lx=0.0, ly=0.0, polls=1, buttons=None, **kw):
        self.commands.append({"lx": int(lx), "ly": int(ly),
                              "polls": int(polls), "buttons": buttons})
        probe = abs(lx) == 24000 or abs(ly) == 24000
        norm = math.hypot(lx, ly) or 1.0
        if probe:
            distance = self.step * polls
        else:
            distance = max(self.step, self.speed * polls / 32000.0 * math.hypot(lx, ly))
        self.xyz[0] += distance * lx / norm
        self.xyz[1] += distance * ly / norm
        return tuple(self.xyz)


class ShortLegs(unittest.TestCase):
    def test_advance_accepts_only_intermediate_crossings(self):
        fake = QuantizedSession(speed=48, step=48)
        result = advance(fake, [(35, 0), (95, 0)], tolerance=10, execute=True,
                         max_batches=1, cycles_per_batch=1)
        self.assertTrue(result["ok"], result)
        self.assertEqual([r["outcome"] for r in result["batches"]], ["crossed", "reached"])
        self.assertLessEqual(abs(fake.xyz[0] - 95), 10)
        result = advance(QuantizedSession(speed=48), [(35, 0)], tolerance=10,
                         execute=True, max_batches=1, cycles_per_batch=1)
        self.assertFalse(result["ok"])

    def test_knockback_invalidates_crossing(self):
        def knockback(session):
            session.xyz[0] = 0
            return {"ok": True}

        result = advance(QuantizedSession(speed=48), [(35, 0), (95, 0)], tolerance=10,
                         execute=True, combat=knockback, max_batches=1, cycles_per_batch=1)
        self.assertEqual(result["waypoint"], 1)
        self.assertEqual(result["outcome"], "stalled")

    def test_short_go_to_stops_inside_tolerance_without_jumping(self):
        fake = FakeSession(speed=48)
        with redirect_stdout(StringIO()):
            ok = fake.go_to(35, 0, tol=10, verbose=False)
        self.assertTrue(ok)
        self.assertLessEqual(math.hypot(fake.xyz[0] - 35, fake.xyz[1]), 10)
        self.assertLessEqual(len(fake.commands), 8)
        self.assertTrue(all(c["buttons"] is None for c in fake.commands))

    def test_follow_short_waypoints_uses_strict_final_tolerance(self):
        fake = FakeSession(speed=48)
        points = [(35, 0), (70, 0), (105, 0)]
        with redirect_stdout(StringIO()):
            ok = fake.follow(points, tol=10, via_tol=15, verbose=False)
        self.assertTrue(ok)
        self.assertLessEqual(math.hypot(fake.xyz[0] - 105, fake.xyz[1]), 10)
        self.assertLessEqual(len(fake.commands), 12)
        self.assertTrue(all(c["buttons"] is None for c in fake.commands))

    def test_intermediate_waypoint_allows_bounded_segment_crossing(self):
        fake = QuantizedSession(speed=48, step=48)
        with redirect_stdout(StringIO()):
            ok = fake.follow([(35, 0), (95, 0)], tol=10, via_tol=10,
                             max_cycles=12, verbose=False)
        self.assertTrue(ok)
        # The first leg ends at x=48 (13 units past 35) because the minimum
        # step crosses it safely; the final point is still reached strictly.
        self.assertLessEqual(math.hypot(fake.xyz[0] - 95, fake.xyz[1]), 10)
        self.assertTrue(all(c["buttons"] is None for c in fake.commands))

    def test_unbounded_crossing_and_final_strict_tolerance(self):
        fake = QuantizedSession(speed=48, step=200)
        with redirect_stdout(StringIO()):
            ok = fake.follow([(35, 0)], tol=10, via_tol=10,
                             max_cycles=6, allow_crossing=True, verbose=False)
        self.assertFalse(ok)
        self.assertGreater(math.hypot(fake.xyz[0] - 35, fake.xyz[1]), 10)
        self.assertLessEqual(len(fake.commands), 30)
        self.assertTrue(all(c["buttons"] is None for c in fake.commands))

    def test_recovery_does_not_jump(self):
        fake = FakeSession(wall_x=300)
        with redirect_stdout(StringIO()):
            ok = fake.go_to(3000, 0, tol=50, max_cycles=30, verbose=False)
        self.assertFalse(ok)
        self.assertTrue(fake.commands)
        self.assertTrue(all("a" not in (c["buttons"] or [])
                            for c in fake.commands))

    def test_invalid_via_tolerance_is_rejected(self):
        fake = FakeSession()
        for value in (0, -1, math.nan, math.inf):
            with self.assertRaises(ValueError):
                fake.follow([(10, 0)], via_tol=value, verbose=False)
        self.assertEqual(fake.commands, [])

    def test_direct_crossing_helper_bounds_overshoot(self):
        start, end = (0, 0, 0), (48, 0, 0)
        self.assertTrue(Session._bounded_crossing(start, end, 35, 0, 10, 35))
        self.assertFalse(Session._bounded_crossing(start, end, 35, 20, 10, 35))
        far = (200, 0, 0)
        self.assertFalse(Session._bounded_crossing(start, far, 35, 0, 10, 35))


if __name__ == "__main__":
    unittest.main()
