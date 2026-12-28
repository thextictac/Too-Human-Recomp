"""Test tracking and runner controls without a game, display or input FIFO."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from playtest import Playtest
from playtest_autopilot import Session


VT = 0x821ab850


def sample(seq=1, *, x=100, y=0, hp=100, ptr=2, yaw=0):
    return dict(status="playing", sequence=seq, sample_age_seconds=.05, pawn=1,
                yaw_deg=yaw, position=[0, 0, 0], actors=[
                    dict(ptr=1, player=True),
                    dict(ptr=ptr, vt=VT, hp=hp, x=x, y=y, z=293, damage_884=0, damage_c64=0),
                    dict(ptr=3, vt=0x821c6358, hp=100, x=1, y=0, z=0),
                ])


def ack(seq):
    return dict(status="step", player_state=dict(sequence=seq))


class Combat(unittest.TestCase):
    def setUp(self):
        self.s = Session(".", "", "")

    def test_track_reaims_after_target_crosses_camera_then_stops_on_damage(self):
        east = sample()
        north = sample(3, x=0, y=100)
        facing = dict(north, sequence=4, yaw_deg=90)
        hit = sample(6, hp=95)
        with patch.object(self.s, "player", side_effect=[east, north, facing, hit]), \
                patch.object(self.s, "_turn", side_effect=[east, facing]) as turns, \
                patch.object(self.s, "send", side_effect=[ack(2), ack(3), ack(5)]) as send:
            result = self.s.track(VT)
        self.assertEqual([c.args[1] for c in turns.call_args_list], [0, 90])
        self.assertEqual([c.args[0].get("buttons") for c in send.call_args_list], [["lb"], ["lb"], None])
        self.assertEqual(send.call_args.args[0]["rt"], 255)
        self.assertEqual(send.call_args.args[0]["polls"], 30)
        self.assertEqual(result["outcome"], "hp_dropped")
        self.assertEqual(result["shots"], 1)
        self.assertEqual(result["hp"], 95)

    def test_no_damage_is_bounded(self):
        with patch.object(self.s, "player", side_effect=[sample(), sample(3), sample(5)]), \
                patch.object(self.s, "_turn", return_value=sample()), \
                patch.object(self.s, "send", side_effect=[ack(2), ack(4)]):
            result = self.s.track(VT, rounds=1)
        self.assertEqual(result["outcome"], "no_damage")

    def test_replacement_actor_does_not_count_as_damage(self):
        with patch.object(self.s, "player", side_effect=[sample(), sample(3, ptr=4, hp=10)]), \
                patch.object(self.s, "_turn", return_value=sample()), \
                patch.object(self.s, "send", return_value=ack(2)), \
                patch.object(self.s, "fire") as fire, self.assertRaisesRegex(RuntimeError, "disappeared"):
            self.s.track(VT)
        fire.assert_not_called()

    def test_missing_or_stale_state_cannot_clear_or_fire(self):
        for state in ({}, dict(sample(), status="dead"), dict(sample(), actors=[]),
                      dict(sample(), sample_age_seconds=2)):
            with patch.object(self.s, "player", return_value=state), patch.object(self.s, "send") as send:
                for method in (self.s.clear_hostiles, self.s.fight_nearby, lambda: self.s.track(VT)):
                    with self.assertRaisesRegex(RuntimeError, "fresh"):
                        method()
                send.assert_not_called()

    def test_range_is_radial_and_friends_excluded(self):
        with patch.object(self.s, "player", return_value=sample(x=3, y=4)):
            self.assertEqual(self.s.hostiles(radius=4), [])
            report = self.s.nearby(radius=5)
        self.assertEqual(len(report["hostiles"]), 1)
        self.assertEqual(report["hostiles"][0]["dz"], 293)
        self.assertEqual(report["hostiles"][0]["yaw"], 53.1)

    def test_runner_recenter_uses_lb(self):
        with TemporaryDirectory() as out:
            session = Playtest(Path(out), None, 1)
            with patch.object(session, "input") as send:
                session.step("action", {"action": "recenter_camera"})
            send.assert_called_once_with({"polls": 6, "buttons": ["lb"]})

    def test_runner_failure_ends_ack_wait(self):
        with TemporaryDirectory() as out:
            path = Path(out) / "out.log"
            s = Session(out, "", path)
            with patch.object(s, "_write", side_effect=lambda step: path.write_text(
                    '{"status":"failed","error":"launcher exited"}\n')), \
                    self.assertRaisesRegex(RuntimeError, "launcher exited"):
                s.recenter()
