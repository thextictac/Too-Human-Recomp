"""Deterministic offline movement regressions for Session.go_to."""

from contextlib import redirect_stdout
from io import StringIO
import math
import unittest
from unittest.mock import patch

from playtest_autopilot import Session


class FakeSession(Session):
    """Small deterministic world model: stick commands move on a rotated plane."""

    def __init__(self, start=(0.0, 0.0, 0.0), *, speed=6.0, angle=0.0,
                 wall_x=None, rotate_after_x=None, slow_after_x=None,
                 slow_speed=1.5, oscillate=False):
        super().__init__(".", "", "")
        self.xyz = [float(start[0]), float(start[1]), float(start[2])]
        self.speed = speed
        self.angle = angle
        self.wall_x = wall_x
        self.rotate_after_x = rotate_after_x
        self.rotated = False
        self.slow_after_x = slow_after_x
        self.slow_speed = slow_speed
        self.oscillate = oscillate
        self.osc_toggle = False
        self.commands = []
        self.probe_calls = 0

    def pos(self):
        return tuple(self.xyz)

    def _axis_basis(self, *args, **kwargs):
        self.probe_calls += 1
        return super()._axis_basis(*args, **kwargs)

    def _apply(self, lx=0.0, ly=0.0, polls=1, buttons=None, **kw):
        self.commands.append({"lx": int(lx), "ly": int(ly),
                              "polls": int(polls), "buttons": buttons})
        is_probe = abs(lx) == 24000 or abs(ly) == 24000
        if self.oscillate and not is_probe:
            self.osc_toggle = not self.osc_toggle
            self.xyz[0] = 60.0 if self.osc_toggle else 0.0
            return tuple(self.xyz)
        speed = self.speed
        if self.slow_after_x is not None and self.xyz[0] >= self.slow_after_x:
            speed = self.slow_speed
        c, s = math.cos(self.angle), math.sin(self.angle)
        scale = speed * polls / 32000.0
        nx = self.xyz[0] + scale * (c * lx - s * ly)
        ny = self.xyz[1] + scale * (s * lx + c * ly)
        if self.wall_x is not None:
            nx = min(nx, self.wall_x)
        self.xyz[0], self.xyz[1] = nx, ny
        if (self.rotate_after_x is not None and not self.rotated
                and self.xyz[0] >= self.rotate_after_x):
            self.angle += math.pi / 2
            self.rotated = True
        return tuple(self.xyz)

    def _move_position(self, **kw):
        return self._apply(**kw)

    def move(self, **kw):
        self._apply(**kw)
        return {"status": "step"}


class AutopilotMovement(unittest.TestCase):
    def test_adjacent_legs_share_calibration_only_while_nearby(self):
        fake = FakeSession(angle=.4, speed=20)
        for x in (180, 360, 540):
            self.assertTrue(fake.go_to(x, 0, tol=30, verbose=False))
        self.assertEqual(fake.probe_calls, 1)
        self.assertEqual(len(fake.commands), 7)
        fake.xyz[1] += 500
        self.assertTrue(fake.go_to(720, 500, tol=30, verbose=False))
        self.assertEqual(fake.probe_calls, 2)

    def test_open_terrain_reuses_validated_basis(self):
        fake = FakeSession((0, 0, 0), angle=0.4)
        with redirect_stdout(StringIO()):
            ok = fake.go_to(1500, 0, tol=100, max_cycles=30, max_polls=16)
        self.assertTrue(ok)
        self.assertEqual(fake.probe_calls, 1)
        self.assertLessEqual(len(fake.commands), 20)
        self.assertTrue(all(c["polls"] <= 16 for c in fake.commands))

    def test_fast_approach_does_not_overshoot_back_and_forth(self):
        fake = FakeSession(angle=.4, speed=48)
        self.assertTrue(fake.go_to(310, 0, tol=30, verbose=False))
        self.assertEqual(len(fake.commands), 5)
        self.assertLess(fake.commands[-1]["polls"], 10)

    def test_heading_drift_triggers_reprobe(self):
        fake = FakeSession((0, 0, 0), rotate_after_x=300)
        with redirect_stdout(StringIO()):
            ok = fake.go_to(1500, 0, tol=100, max_cycles=40, max_polls=16)
        self.assertTrue(ok)
        self.assertEqual(fake.probe_calls, 2)
        self.assertLess(fake.probe_calls, len(fake.commands) - 4)

    def test_progress_degradation_triggers_reprobe(self):
        fake = FakeSession((0, 0, 0), slow_after_x=380, slow_speed=1.5)
        with redirect_stdout(StringIO()):
            ok = fake.go_to(900, 0, tol=80, max_cycles=40, max_polls=16)
        self.assertTrue(ok)
        self.assertEqual(fake.probe_calls, 2)

    def test_wall_obstacle_bounded_recovery_reports_reason(self):
        fake = FakeSession((0, 0, 0), wall_x=300)
        out = StringIO()
        with redirect_stdout(out):
            ok = fake.go_to(3000, 0, tol=50, max_cycles=30, max_polls=16)
        text = out.getvalue()
        self.assertFalse(ok)
        self.assertIn("giving up", text)
        self.assertIn("progress", text)
        self.assertLessEqual(len(fake.commands), 40)

    def test_oscillation_detected_and_bounded(self):
        fake = FakeSession((0, 0, 0), oscillate=True)
        out = StringIO()
        with redirect_stdout(out):
            ok = fake.go_to(1500, 0, tol=90, max_cycles=30, max_polls=16)
        text = out.getvalue()
        self.assertFalse(ok)
        self.assertIn("progress", text)
        self.assertIn("oscillation", text)
        self.assertLessEqual(len(fake.commands), 50)

    def test_recovery_never_presses_a(self):
        fake = FakeSession((0, 0, 0), wall_x=300)
        with redirect_stdout(StringIO()):
            ok = fake.go_to(3000, 0, tol=50, max_cycles=30, max_polls=16)
        self.assertFalse(ok)
        self.assertTrue(fake.commands)
        self.assertTrue(all("a" not in (c["buttons"] or []) for c in fake.commands))

    def test_explicit_jump_and_interact_still_press_a(self):
        jump = FakeSession((0, 0, 0))
        self.assertTrue(jump.go_to(300, 0, tol=30, jump=True, verbose=False))
        self.assertTrue(any("a" in (c["buttons"] or []) for c in jump.commands))
        interact = FakeSession((0, 0, 0))
        interact.interact()
        self.assertEqual(interact.commands[-1]["buttons"], ["a"])

    def test_short_max_polls_caps_probes_drives_and_recovery(self):
        fake = FakeSession((0, 0, 0), wall_x=60)
        with redirect_stdout(StringIO()):
            ok = fake.go_to(500, 0, tol=20, max_cycles=12, max_polls=3)
        self.assertFalse(ok)
        self.assertTrue(fake.commands)
        self.assertTrue(all(1 <= c["polls"] <= 3 for c in fake.commands))

    def test_missing_position_never_drives(self):
        fake = FakeSession((0, 0, 0))
        with patch.object(fake, "pos", return_value=None), \
                patch("time.sleep"), redirect_stdout(StringIO()):
            ok = fake.go_to(1000, 0, max_cycles=3)
            basis = fake._axis_basis()
        self.assertFalse(ok)
        self.assertIsNone(basis)
        self.assertEqual(fake.commands, [])


if __name__ == "__main__":
    unittest.main()
