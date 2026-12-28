"""Offline synthetic tests for bounded combat decisions."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import campaign_combat

VT = 0x821AB850


def state(seq=1, *, hp=100, z=200, x=800, enemies=True, yaw=0):
    actors = [{"ptr": 1, "player": True}]
    if enemies:
        actors.append({"ptr": 2, "vt": VT, "player": False, "hp": hp,
                       "x": x, "y": 0, "z": z, "max": 100,
                       "damage_884": 0, "damage_c64": 0})
    return {"status": "playing", "sequence": seq, "sample_age_seconds": .1,
            "pawn": 1, "checkpoint_map": "test", "position": [0, 0, 0],
            "yaw_deg": yaw, "actors": actors}


class FakeSession:
    def __init__(self, states):
        self.states = iter(states)
        self.current = next(self.states)
        self.first = True
        self.actions = []

    def _combat_state(self, after=None):
        if self.first and after is None:
            self.first = False
            return self.current
        self.first = False
        self.current = next(self.states)
        return self.current

    def _after_input(self, event):
        self.actions.append(event["kind"])
        return self._combat_state()

    def _turn(self, current, yaw):
        return dict(current, yaw_deg=yaw)

    def recenter(self):
        return {"kind": "recenter", "status": "step"}

    def fire(self, polls):
        return {"kind": "fire", "status": "step", "polls": polls}

    def move(self, **kw):
        return {"kind": "melee", "status": "step", **kw}

    def go_to(self, *args, **kw):
        self.actions.append("approach")
        return True


class Combat(unittest.TestCase):
    def test_clear_is_invalid_across_maps(self):
        fake = FakeSession([state(enemies=False), dict(state(seq=2, enemies=False), checkpoint_map="other")])
        with self.assertRaisesRegex(RuntimeError, "map changed"):
            campaign_combat.engage(fake)

    def test_clear_needs_two_new_empty_samples(self):
        fake = FakeSession([state(enemies=False), state(seq=2, enemies=False)])
        result = campaign_combat.engage(fake)
        self.assertTrue(result["ok"])
        self.assertEqual(result["outcome"], "clear")

    def test_vertical_target_is_not_shot_or_called_clear(self):
        fake = FakeSession([state(z=1000)])
        result = campaign_combat.engage(fake)
        self.assertFalse(result["ok"])
        self.assertEqual(result["outcome"], "vertical_separation")
        self.assertEqual(fake.actions, [])

    def test_confirmed_damage_is_progress_not_clear(self):
        fake = FakeSession([state(), state(seq=2), state(seq=3, hp=80), state(seq=4, hp=80)])
        result = campaign_combat.engage(fake, rounds=1)
        self.assertFalse(result["ok"])
        self.assertEqual(result["outcome"], "round_limit")
        self.assertIn({"kind": "damage", "ptr": hex(2), "hp": [100, 80]},
                      result["actions"])

    def test_noop_approach_stops_with_evidence_without_filtering_damage_switches(self):
        fake = FakeSession([state(), state(seq=2), state(seq=3), state(seq=4),
                            state(seq=5), state(seq=6), state(seq=7), state(seq=8)])
        result = campaign_combat.engage(fake, rounds=3)
        self.assertFalse(result["ok"])
        self.assertEqual(result["outcome"], "approach_stalled")
        self.assertEqual(result["ptr"], hex(2))
        self.assertIn("obstacle", result["next"])
        self.assertEqual(fake.actions.count("fire"), 2)

    def test_weak_melee_switches_to_aimed_fire_on_same_actor(self):
        for drop in (0, 1, 2):
            samples = [state(seq=i+1, x=120, hp=hp) for i, hp in enumerate(
                (100, 100-drop, 100-2*drop, 100-2*drop, 50, 50))]
            for sample in samples[1:]:
                sample["actors"].append(dict(sample["actors"][1], ptr=3, x=80))
            fake = FakeSession(samples)
            result = campaign_combat.engage(fake, rounds=3)
            self.assertEqual(fake.actions, ["melee", "melee", "recenter", "fire"])
            self.assertEqual(result["actions"][-1]["ptr"], "0x2")
            self.assertEqual(result["actions"][-1]["kind"], "damage")
            self.assertFalse(result["ok"])

    def test_ruiner_is_once_and_costs_a_round(self):
        fake = FakeSession([state(seq=i, x=100) for i in range(1, 5)])
        fake.tap = lambda button: {"kind": button}
        campaign_combat.engage(fake, rounds=2, ruiner=True)
        self.assertEqual(fake.actions, ["rb", "melee"])

    def test_invalid_round_limit_is_rejected(self):
        with self.assertRaises(ValueError):
            campaign_combat.engage(None, rounds=0)

    def test_stale_state_is_not_treated_as_empty(self):
        fake = FakeSession([dict(state(enemies=False), sample_age_seconds=2)])
        with self.assertRaisesRegex(RuntimeError, "fresh playing telemetry"):
            campaign_combat.engage(fake)

    def test_map_change_during_action_is_reported(self):
        fake = FakeSession([state(), dict(state(seq=2), checkpoint_map="other")])
        with self.assertRaisesRegex(RuntimeError, "map changed"):
            campaign_combat.engage(fake)


if __name__ == "__main__":
    unittest.main()
