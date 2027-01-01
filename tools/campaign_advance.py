"""Bounded waypoint execution for an existing playtest session."""
from __future__ import annotations

import argparse
import json
import math
from collections.abc import Callable
from pathlib import Path


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("plan", type=Path, help="JSON waypoint plan")
    parser.add_argument("--execute", action="store_true",
                        help="send bounded movement commands (default is dry run)")
    parser.add_argument("--combat", action="store_true",
                        help="call campaign_combat.engage between movement batches")
    parser.add_argument("--max-batches", type=int, default=12,
                        help="movement batches per waypoint, between 1 and 60")
    parser.add_argument("--cycles-per-batch", type=int, default=4,
                        help="go_to cycles per movement batch, between 1 and 12")
    parser.add_argument("--max-polls", type=int, default=12,
                        help="polls per controller burst, between 1 and 20")
    parser.add_argument("--tolerance", type=float, default=120,
                        help="waypoint arrival radius in world units")


def _points(points) -> list[tuple[float, float]]:
    if not isinstance(points, (list, tuple)) or not 1 <= len(points) <= 100:
        raise ValueError("plan needs 1 to 100 waypoints")
    clean = []
    for index, point in enumerate(points, 1):
        if (not isinstance(point, (list, tuple)) or len(point) != 2
                or any(type(value) not in (int, float) or not math.isfinite(value)
                       for value in point)):
            raise ValueError(f"waypoint {index} must contain two finite coordinates")
        clean.append((float(point[0]), float(point[1])))
    return clean


def load_plan(path: str | Path) -> dict:
    try:
        plan = json.loads(Path(path).read_text())
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"cannot read waypoint plan {path}: {error}") from error
    if not isinstance(plan, dict) or not plan:
        raise ValueError("plan must be a JSON object")
    if "version" in plan and plan["version"] != 1:
        raise ValueError("plan version must be 1")
    clean = _points(plan.get("waypoints"))
    checkpoint_map = plan.get("checkpoint_map")
    if checkpoint_map is not None and (not isinstance(checkpoint_map, str) or not checkpoint_map):
        raise ValueError("checkpoint_map must be a nonempty string")
    flag = plan.get("flag")
    if flag is not None and (not isinstance(flag, str) or
                             not flag.startswith(("GAME_F_", "CHK_"))):
        raise ValueError("flag must start with GAME_F_ or CHK_")
    result = {"waypoints": clean, "checkpoint_map": checkpoint_map, "flag": flag}
    source = plan.get("source", {})
    if not isinstance(source, dict) or any(k in source for k in ("start_xyz", "end_xyz")):
        for field, point in (("start_xyz", clean[0]), ("end_xyz", clean[-1])):
            xyz = source.get(field) if isinstance(source, dict) else None
            if (not isinstance(xyz, list) or len(xyz) != 3
                    or any(type(v) not in (int, float) or not math.isfinite(v) for v in xyz)
                    or tuple(xyz[:2]) != point):
                raise ValueError(f"source.{field} must match the corresponding route endpoint")
            result[field] = xyz
    return result


def _fresh_state(session) -> dict:
    state = session.player()
    if (state.get("status") != "playing" or not state.get("position")
            or state.get("sample_age_seconds", math.inf) >= 1
            or not isinstance(state.get("sequence"), int)):
        raise RuntimeError("advance requires fresh playing telemetry")
    pos = state["position"]
    if len(pos) != 3 or not all(math.isfinite(value) for value in pos):
        raise RuntimeError("advance requires a finite player position")
    return state


def _flag_active(state: dict, flag: str | None) -> bool:
    if not flag:
        return False
    field = "checkpoint_flags" if flag.startswith("CHK_") else "game_flags"
    return flag in (state.get(field) or ())


def _guard_change(state: dict, initial_map: str | None, initial_pawn: int,
                  initial_flags: set[str], target_flag: str | None) -> dict | None:
    if state.get("pawn") != initial_pawn:
        return {"outcome": "player_changed", "pawn": state.get("pawn")}
    current_map = state.get("checkpoint_map")
    if current_map != initial_map:
        return {"outcome": "map_changed", "checkpoint_map": current_map}
    if _flag_active(state, target_flag):
        return {"outcome": "target_flag", "flag": target_flag}
    flags = set(state.get("game_flags") or ()) | set(state.get("checkpoint_flags") or ())
    changed = sorted(flags ^ initial_flags)
    if changed:
        return {"outcome": "flag_changed", "flags": changed}
    return None


Combat = Callable[..., dict]


def advance(session, waypoints, *, checkpoint_map=None, flag=None, execute=False,
            max_batches=12, cycles_per_batch=4, max_polls=12, tolerance=120.0,
            combat: Combat | None = None, start_xyz=None, end_xyz=None) -> dict:
    """Advance through waypoints in small verified batches."""
    if not 1 <= max_batches <= 60:
        raise ValueError("max_batches must be between 1 and 60")
    if not 1 <= cycles_per_batch <= 12:
        raise ValueError("cycles_per_batch must be between 1 and 12")
    if not 1 <= max_polls <= 20:
        raise ValueError("max_polls must be between 1 and 20")
    if not math.isfinite(tolerance) or tolerance <= 0:
        raise ValueError("tolerance must be finite and positive")
    points = _points(waypoints)

    if not execute:
        return {"ok": True, "outcome": "dry_run", "waypoints": [list(p) for p in points],
                "checkpoint_map": checkpoint_map, "flag": flag,
                "max_batches": max_batches, "cycles_per_batch": cycles_per_batch,
                "max_polls": max_polls, "tolerance": tolerance,
                "start_xyz": start_xyz, "end_xyz": end_xyz, "combat": combat is not None}

    initial = _fresh_state(session)
    initial_pawn = initial.get("pawn")
    if initial_pawn is None:
        raise RuntimeError("advance requires telemetry for the current player")
    initial_map = initial.get("checkpoint_map")
    if checkpoint_map and initial_map != checkpoint_map:
        return {"ok": False, "outcome": "checkpoint_mismatch",
                "expected": checkpoint_map, "actual": initial_map}
    if start_xyz and (math.dist(start_xyz[:2], initial["position"][:2]) > 600
                      or abs(initial["position"][2] - start_xyz[2]) > 300):
        return {"ok": False, "outcome": "start_mismatch", "expected": start_xyz,
                "position": initial["position"]}
    initial_flags = set(initial.get("game_flags") or ()) | set(initial.get("checkpoint_flags") or ())
    results = []
    for index, (x, y) in enumerate(points, 1):
        previous_distance = math.inf
        reached = False
        for batch in range(1, max_batches + 1):
            state = _fresh_state(session)
            guard = _guard_change(state, initial_map, initial_pawn, initial_flags, flag)
            if guard:
                return {"ok": guard["outcome"] == "target_flag", **guard,
                        "completed_waypoints": index - 1, "batches": results}
            position = state["position"]
            distance = math.hypot(x - position[0], y - position[1])
            moved = distance > tolerance
            after_state = state
            before = distance
            after = distance
            crossing = None
            if moved:
                intermediate = index < len(points)
                arrived = session.go_to(x, y, tol=tolerance, max_cycles=cycles_per_batch,
                                        max_polls=max_polls, verbose=False,
                                        allow_crossing=intermediate)
                if arrived and intermediate:
                    crossing = getattr(session, "last_crossing", None)
                after_state = _fresh_state(session)
                guard = _guard_change(after_state, initial_map, initial_pawn, initial_flags, flag)
                if guard:
                    return {"ok": guard["outcome"] == "target_flag", **guard,
                            "completed_waypoints": index - 1, "batches": results}
                after = math.dist((x, y), after_state["position"][:2])
            if combat is not None:
                report = combat(session)
                if not isinstance(report, dict) or "ok" not in report:
                    raise RuntimeError("combat callback must return a dict containing ok")
                if not report["ok"]:
                    return {"ok": False, "outcome": "combat_unconfirmed", "waypoint": index,
                            "combat": report, "batches": results}
                after_state = _fresh_state(session)
                guard = _guard_change(after_state, initial_map, initial_pawn, initial_flags, flag)
                if guard:
                    return {"ok": guard["outcome"] == "target_flag", **guard,
                            "completed_waypoints": index - 1, "batches": results}
                after_pos = after_state["position"]
                after = math.hypot(x - after_pos[0], y - after_pos[1])
            # Only the actual drive segment can establish a crossing. Discard
            # it if combat or a moving platform has since carried us away.
            crossed = (crossing is not None and after > tolerance
                       and math.dist(crossing, after_state["position"]) <= tolerance)
            if after <= tolerance or crossed:
                reached = True
                results.append({"waypoint": index, "outcome": "crossed" if crossed else "reached",
                                "batches": batch if moved else batch - 1, "distance": round(after, 1)})
                break
            if not moved:
                # Combat can move the pawn away from an already reached point.
                continue
            threshold = max(1.0, tolerance * 0.02)
            if after >= before - threshold:
                return {"ok": False, "outcome": "stalled", "waypoint": index,
                        "batch": batch, "distance_before": round(before, 1),
                        "distance_after": round(after, 1), "batches": results}
            if after >= previous_distance - threshold:
                return {"ok": False, "outcome": "oscillating", "waypoint": index,
                        "batch": batch, "distance": round(after, 1), "batches": results}
            previous_distance = after
        if not reached:
            return {"ok": False, "outcome": "batch_limit", "waypoint": index,
                    "max_batches": max_batches, "batches": results}
    final = _fresh_state(session)
    guard = _guard_change(final, initial_map, initial_pawn, initial_flags, flag)
    if guard:
        return {"ok": guard["outcome"] == "target_flag", **guard,
                "completed_waypoints": len(results), "batches": results}
    if end_xyz and abs(final["position"][2] - end_xyz[2]) > 300:
        return {"ok": False, "outcome": "floor_mismatch", "expected": end_xyz,
                "position": final["position"], "batches": results}
    if flag:
        return {"ok": False, "outcome": "target_flag_unreached", "flag": flag,
                "completed_waypoints": len(results), "batches": results,
                "position": final["position"]}
    return {"ok": True, "outcome": "waypoints_reached", "completed_waypoints": len(results),
            "batches": results, "position": final["position"]}


def run(args) -> dict:
    """Parent campaign CLI entry point."""
    plan = load_plan(args.plan)
    combat = None
    if args.combat:
        try:
            from campaign_combat import engage
        except ImportError as error:
            raise RuntimeError("--combat needs tools/campaign_combat.py") from error
        combat = engage
    from playtest_autopilot import Session
    session = Session(args.base / "run", args.base / "stdin", args.base / "out.log")
    return advance(session, **plan, execute=args.execute, max_batches=args.max_batches,
                   cycles_per_batch=args.cycles_per_batch, max_polls=args.max_polls,
                   tolerance=args.tolerance, combat=combat)
