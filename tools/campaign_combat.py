"""Bounded local combat loop using playtest_autopilot.Session telemetry."""

from __future__ import annotations

import argparse
import math
from pathlib import Path

from playtest_autopilot import Session


def _valid_state(state):
    if (state.get("status") != "playing" or not state.get("position")
            or state.get("sample_age_seconds", math.inf) > 1
            or not state.get("pawn") or "sequence" not in state
            or not any(a.get("player") and a.get("ptr") == state["pawn"]
                       for a in state.get("actors", []))):
        raise RuntimeError("combat requires fresh playing telemetry with a local actor")
    return state


def _actor(state, ptr, vt):
    return next((a for a in state["actors"] if a.get("ptr") == ptr
                 and a.get("vt") == vt and not a.get("player")
                 and a.get("hp", 0) > 0), None)


def _bearing(state, actor):
    x, y, z = state["position"]
    dx, dy, dz = actor["x"] - x, actor["y"] - y, actor["z"] - z
    return math.hypot(dx, dy), dz, math.degrees(math.atan2(dy, dx))


def _step_state(session, event):
    return _valid_state(session._after_input(event))


def _stable_empty(session, state, radius):
    """Call a wave clear only after a second advancing sample agrees."""
    state = _valid_state(state)
    if Session._targets(state, radius):
        return False, state
    state = _valid_state(session._combat_state(state["sequence"]))
    return not Session._targets(state, radius), state


def engage(session: Session, *, rounds: int = 12, radius: float = 3500,
           vertical_limit: float = 450, fire_polls: int = 30,
           melee_range: float = 260) -> dict:
    """Engage nearby actors with fresh, pointer-stable telemetry and a hard action cap.

    ``ok`` is true only when two advancing telemetry samples both contain no
    living hostile in radius. Damage is useful progress but is not a clear.
    """
    if not 1 <= rounds <= 40:
        raise ValueError("rounds must be from 1 through 40")
    if not all(math.isfinite(v) and v > 0 for v in (radius, vertical_limit, fire_polls)):
        raise ValueError("radius, vertical limit, and fire polls must be positive and finite")
    if fire_polls > 60:
        raise ValueError("fire_polls must not exceed 60")
    if not 1 <= melee_range <= radius:
        raise ValueError("melee_range must be between 1 and radius")

    state = _valid_state(session._combat_state())
    pawn, checkpoint = state["pawn"], state.get("checkpoint_map")

    def same_session(sample):
        sample = _valid_state(sample)
        if sample["pawn"] != pawn or sample.get("checkpoint_map") != checkpoint:
            raise RuntimeError("player or map changed during combat")
        return sample

    actions = []
    misses = {}
    for index in range(rounds):
        hostiles = Session._targets(state, radius)
        if not hostiles:
            clear, state = _stable_empty(session, state, radius)
            state = same_session(state)
            if clear:
                return {"ok": True, "outcome": "clear", "actions": actions,
                        "position": state["position"]}
            continue

        viable = []
        for candidate in hostiles:
            distance, dz, yaw = _bearing(state, candidate)
            if abs(dz) <= vertical_limit:
                viable.append((distance, candidate, dz, yaw))
        if not viable:
            return {"ok": False, "outcome": "vertical_separation", "actions": actions,
                    "targets": [{"ptr": hex(a["ptr"]), "vt": hex(a["vt"]),
                                 "hp": a["hp"], "dz": round(_bearing(state, a)[1])}
                                for a in hostiles[:8]],
                    "position": state["position"],
                    "next": "inspect nearby cells and a fresh screenshot"}

        distance, target, dz, yaw = min(viable, key=lambda row: row[0])
        ptr, vt, hp_before = target["ptr"], target["vt"], target["hp"]
        if distance < melee_range:
            event = session.move(rt=255, ry=26000 if index % 2 == 0 else -26000,
                                 polls=14)
            state = same_session(_step_state(session, event))
            actions.append({"kind": "melee", "ptr": hex(ptr), "distance": round(distance),
                            "dz": round(dz), "polls": 14})
        else:
            state = same_session(session._turn(state, yaw))
            target = _actor(state, ptr, vt)
            if target is None:
                actions.append({"kind": "target_lost", "ptr": hex(ptr)})
                continue
            state = same_session(_step_state(session, session.recenter()))
            target = _actor(state, ptr, vt)
            if target is None:
                actions.append({"kind": "target_lost", "ptr": hex(ptr)})
                continue
            distance, dz, yaw = _bearing(state, target)
            if abs(dz) > vertical_limit or distance > radius:
                kind = "vertical_separation" if abs(dz) > vertical_limit else "out_of_range"
                actions.append({"kind": kind, "ptr": hex(ptr), "dz": round(dz),
                                "distance": round(distance)})
                continue
            if abs(math.remainder(yaw - state["yaw_deg"], 360)) > 18:
                actions.append({"kind": "reaim", "ptr": hex(ptr)})
                continue
            state = same_session(_step_state(session, session.fire(polls=int(fire_polls))))
            actions.append({"kind": "fire", "ptr": hex(ptr), "distance": round(distance),
                            "dz": round(dz), "polls": int(fire_polls)})

        state = same_session(state)
        current = _actor(state, ptr, vt)
        if current is None:
            misses.pop(ptr, None)
            actions.append({"kind": "target_gone", "ptr": hex(ptr),
                            "note": "verify with next fresh actor sample"})
            continue
        if current["hp"] < hp_before:
            misses.pop(ptr, None)
            actions.append({"kind": "damage", "ptr": hex(ptr),
                            "hp": [hp_before, current["hp"]]})
            continue

        misses[ptr] = misses.get(ptr, 0) + 1
        if misses[ptr] < 2:
            continue
        distance, dz, _ = _bearing(state, current)
        if distance <= melee_range or abs(dz) > vertical_limit:
            return {"ok": False, "outcome": "no_damage", "actions": actions,
                    "ptr": hex(ptr), "vt": hex(vt), "hp": current["hp"],
                    "distance": round(distance), "dz": round(dz),
                    "position": state["position"],
                    "next": "inspect a fresh frame, target height and encounter objective"}

        px, py, _ = state["position"]
        dx, dy = current["x"] - px, current["y"] - py
        length = max(math.hypot(dx, dy), 1.0)
        stop_dist = min(900.0, max(melee_range * 2, 500.0))
        tx, ty = current["x"] - dx / length * stop_dist, current["y"] - dy / length * stop_dist
        moved = session.go_to(tx, ty, tol=min(90.0, stop_dist / 4), max_cycles=3,
                              max_polls=10, verbose=False)
        state = same_session(session._combat_state())
        displacement = math.hypot(state["position"][0] - px,
                                  state["position"][1] - py)
        if displacement < max(30.0, stop_dist * .25):
            return {"ok": False, "outcome": "approach_stalled", "actions": actions,
                    "ptr": hex(ptr), "vt": hex(vt), "hp": current["hp"],
                    "distance": round(distance), "dz": round(dz),
                    "position": state["position"],
                    "next": "inspect the obstacle and choose a nearby waypoint"}
        actions.append({"kind": "approach" if moved else "approach_blocked",
                        "ptr": hex(ptr), "distance_before": round(distance),
                        "position": state["position"]})
        misses[ptr] = 0

    state = same_session(session._combat_state())
    hostiles = Session._targets(state, radius)
    clear, state = _stable_empty(session, state, radius) if not hostiles else (False, state)
    state = same_session(state)
    return {"ok": clear, "outcome": "clear" if clear else "round_limit",
            "actions": actions, "remaining": len(Session._targets(state, radius)),
            "position": state["position"],
            "next": None if clear else "inspect nearby telemetry and a fresh screenshot"}


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--execute", action="store_true",
                        help="send bounded combat inputs. Default only inspects nearby targets")
    parser.add_argument("--rounds", type=int, default=12)
    parser.add_argument("--radius", type=float, default=3500)


def run(args) -> dict:
    """Campaign CLI adapter. Inspection is the default; --execute sends inputs."""
    base = Path(args.base)
    session = Session(base / "run", base / "stdin", base / "out.log")
    if not args.execute:
        if not 0 < args.radius < math.inf:
            raise ValueError("radius must be positive and finite")
        state = session.player()
        if state.get("status") != "playing" or not state.get("position"):
            raise ValueError("no playing sample to inspect")
        targets = Session._targets(state, args.radius)
        return {"ok": True, "outcome": "dry_run",
                "sample_age_seconds": state.get("sample_age_seconds"), "targets": [
            {"ptr": hex(a["ptr"]), "vt": hex(a["vt"]), "hp": a["hp"],
             "distance": round(_bearing(state, a)[0]), "dz": round(_bearing(state, a)[1])}
            for a in targets], "position": state["position"]}
    return engage(session, rounds=args.rounds, radius=args.radius)
