"""Test tracking and runner controls without a game, display or input FIFO."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from playtest import Playtest
from playtest_autopilot import Session, YawTimeout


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
        with patch.object(self.s, "player", side_effect=[sample(), sample(3, ptr=4, hp=10),
                                                         sample(4, ptr=4, hp=10)]), \
                patch.object(self.s, "_turn", return_value=sample()), \
                patch.object(self.s, "send", return_value=ack(2)), \
                patch.object(self.s, "fire") as fire:
            self.assertEqual(self.s.track(VT)["outcome"], "target_lost")
        fire.assert_not_called()

    def test_pointer_lock_and_rechecked_disappearance(self):
        initial = sample()
        initial["actors"].append(dict(initial["actors"][1], ptr=9, x=150))
        with patch.object(self.s, "player", side_effect=[initial, dict(initial, sequence=3),
                                                        sample(5), sample(6)]), \
                patch.object(self.s, "_turn", return_value=initial), \
                patch.object(self.s, "send", side_effect=[ack(2), ack(4)]):
            result = self.s.track(VT, ptr=9)
        self.assertEqual(result["outcome"], "probable_kill")
        self.assertEqual(result["ptr"], "0x9")
        self.assertIsNone(result["hp"])

    def test_one_missing_frame_is_not_a_kill(self):
        with patch.object(self.s, "player", side_effect=[sample(), sample(3), sample(5, ptr=4),
                                                        sample(6, hp=80)]), \
                patch.object(self.s, "_turn", return_value=sample()), \
                patch.object(self.s, "send", side_effect=[ack(2), ack(4)]):
            self.assertEqual(self.s.track(VT)["outcome"], "hp_dropped")

    def test_missing_pointer_never_retargets(self):
        with patch.object(self.s, "player", return_value=sample()), patch.object(self.s, "_turn") as turn:
            self.assertEqual(self.s.track(VT, ptr=9)["outcome"], "target_unavailable")
            turn.assert_not_called()

    def test_yaw_retries_once_then_returns_transient(self):
        with patch.object(self.s, "player", side_effect=[sample(), sample(2), sample(4), sample(5)]), \
                patch.object(self.s, "_turn", side_effect=YawTimeout()) as turn, \
                patch.object(self.s, "send", return_value=ack(3)) as send:
            result = self.s.track(VT)
        self.assertEqual(result["outcome"], "yaw_unsettled")
        self.assertEqual(turn.call_count, 2)
        self.assertEqual(send.call_count, 1)
        self.assertEqual(send.call_args.args[0]["buttons"], ["lb"])

    def test_missing_or_stale_state_cannot_clear_or_fire(self):
        for state in ({}, dict(sample(), status="dead"), dict(sample(), actors=[]),
                      dict(sample(), sample_age_seconds=2)):
            with patch.object(self.s, "player", return_value=state), patch.object(self.s, "send") as send:
                for method in (self.s.clear_hostiles, self.s.fight_nearby, lambda: self.s.track(VT)):
                    with self.assertRaisesRegex(RuntimeError, "fresh"):
                        method()
                send.assert_not_called()

    def test_nearby_includes_player_vitals_from_same_sample(self):
        state = dict(sample(), health=0, max_health=1340, damage_events=1985)
        with patch.object(self.s, "player", return_value=state) as player:
            report = self.s.nearby()
        player.assert_called_once_with()
        for key in ("health", "max_health", "damage_events"):
            self.assertEqual(report[key], state[key])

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
