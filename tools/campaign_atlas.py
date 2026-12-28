"""Build a persistent, evidence-based world atlas from playtest telemetry."""

from __future__ import annotations

import argparse
import json
import math
import os
import tempfile
from itertools import pairwise
from pathlib import Path

ATLAS_VERSION = 1
DEFAULT_SPACING = 100.0
MAX_CONTIGUOUS_XY = 1800.0
MAX_CONTIGUOUS_Z = 900.0


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--output", type=Path, help="atlas JSON path (default: BASE/atlas.json)")
    parser.add_argument("--merge", type=Path, action="append", default=[], metavar="RUN",
                        help="also ingest RUN (directory containing steps.jsonl)")
    parser.add_argument("--spacing", type=float, default=DEFAULT_SPACING,
                        help="minimum XY distance between saved route points")
    parser.add_argument("--plan", type=Path, help="write a contiguous route plan JSON")
    parser.add_argument("--run-id", help="source run ID for --plan")
    parser.add_argument("--start", type=int, help="first telemetry step for --plan")
    parser.add_argument("--end", type=int, help="last telemetry step for --plan")


def _read_step_lines(path: Path):
    """Yield complete JSON lines, ignoring a partial line left by an active run."""
    with path.open("rb") as source:
        for raw in source:
            if not raw.endswith(b"\n"):
                break
            try:
                value = json.loads(raw)
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            if isinstance(value, dict):
                yield value


def _key(value):
    return str(value) if value is not None and str(value) else "unknown"


def _actors(state):
    result = []
    for actor in state.get("actors") or []:
        if actor.get("player"):
            continue
        vt, ptr = actor.get("vt"), actor.get("ptr")
        hp = actor.get("hp")
        if not all(isinstance(v, (int, float)) and math.isfinite(v)
                   for v in (vt, ptr, hp)):
            continue
        entry = {"vt": int(vt), "ptr": int(ptr), "hp": int(hp)}
        if isinstance(actor.get("max"), (int, float)):
            entry["max"] = int(actor["max"])
        result.append(entry)
    return sorted(result, key=lambda actor: (actor["vt"], actor["ptr"]))


def _recorded_point(event, previous_flags, previous_actors):
    state = event.get("player_state") or {}
    pos = state.get("position")
    if (state.get("status") != "playing" or not isinstance(pos, list) or len(pos) != 3
            or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in pos)):
        return None, previous_flags, previous_actors

    flags = set(state.get("game_flags") or ()) | set(state.get("checkpoint_flags") or ())
    flags_set = sorted(flags - previous_flags)
    flags_cleared = sorted(previous_flags - flags)
    current_actors = _actors(state)
    prior_actor_map = {(actor["vt"], actor["ptr"]): actor for actor in previous_actors}
    actor_changes = [actor for actor in current_actors
                     if prior_actor_map.get((actor["vt"], actor["ptr"])) != actor]
    events = []
    if flags_set or flags_cleared:
        events.append({"type": "flags", "set": flags_set, "cleared": flags_cleared})
    if actor_changes:
        events.append({"type": "actors", "changed": actor_changes[:16],
                       "additional": max(0, len(actor_changes) - 16)})

    point = {"step": event.get("step"), "xyz": [round(float(v), 2) for v in pos],
             "pawn": state.get("pawn")}
    if isinstance(state.get("yaw_deg"), (int, float)) and math.isfinite(state["yaw_deg"]):
        point["yaw"] = round(float(state["yaw_deg"]), 1)
    if isinstance(event.get("recorded_at"), (int, float)):
        point["time"] = round(float(event["recorded_at"]), 3)
    if flags_set:
        point["flags_set"] = flags_set
    if flags_cleared:
        point["flags_cleared"] = flags_cleared
    if events and not any(item["type"] == "flags" for item in events):
        point["events"] = events
    elif len(events) > 1:
        point["events"] = [item for item in events if item["type"] == "actors"]

    return point, flags, current_actors


def ingest_run(run_path: Path, spacing: float) -> tuple[dict, dict]:
    steps_path = run_path / "steps.jsonl"
    if not steps_path.is_file():
        raise ValueError(f"missing run telemetry: {steps_path}")
    segments: list[dict] = []
    active: dict | None = None
    previous_event = None
    previous_flags: set[str] = set()
    previous_actors: list[dict] = []
    last_kept = None
    last_raw_point = None
    stall_start = None
    stall_last = None
    stall_position = None
    stalls = 0
    breaks = 0
    samples = 0

    def finish_stall():
        nonlocal stall_start, stall_last, stall_position, stalls
        if active is not None and stall_start is not None and stall_last - stall_start >= 2:
            active["stalls"].append({"first_step": stall_start, "last_step": stall_last,
                                     "xyz": stall_position})
            stalls += 1
        stall_start = stall_last = stall_position = None

    def finish_segment():
        nonlocal last_raw_point
        if active is None:
            return
        finish_stall()
        if (last_raw_point is not None and
                (not active["points"] or active["points"][-1]["step"] != last_raw_point["step"])):
            active["points"].append(last_raw_point)
        last_raw_point = None

    def new_segment(step, map_name, pawn, reason=None):
        nonlocal active, last_kept, last_raw_point, previous_flags, previous_actors
        if active is not None:
            finish_segment()
        active = {"checkpoint_map": map_name, "pawn": pawn,
                  "first_step": step, "last_step": step, "points": [],
                  "samples": [], "breaks": [], "stalls": []}
        if reason:
            active["breaks"].append({"step": step, "reason": reason})
        segments.append(active)
        last_kept = None
        last_raw_point = None
        previous_flags = set()
        previous_actors = []

    for event in _read_step_lines(steps_path):
        step = event.get("step")
        if not isinstance(step, int):
            continue
        state = event.get("player_state") or {}
        map_name, pawn = _key(state.get("checkpoint_map")), state.get("pawn")
        pos = state.get("position")
        valid = (event.get("status") == "step" and state.get("status") == "playing"
                 and isinstance(pos, list) and len(pos) == 3
                 and all(isinstance(v, (int, float)) and math.isfinite(v) for v in pos))
        if not valid:
            if active is not None:
                finish_segment()
                active["breaks"].append({"step": step, "reason": "missing_or_nonplaying_telemetry"})
                breaks += 1
            active = None
            previous_event = None
            last_kept = None
            previous_flags = set()
            previous_actors = []
            continue

        reason = None
        if active is not None and previous_event is not None:
            prev_state = previous_event.get("player_state") or {}
            prev_pos = prev_state["position"]
            if step != previous_event["step"] + 1:
                reason = "step_gap"
            elif state.get("checkpoint_map") != prev_state.get("checkpoint_map"):
                reason = "map_transition"
            elif pawn != prev_state.get("pawn"):
                reason = "pawn_transition"
            elif (math.hypot(pos[0] - prev_pos[0], pos[1] - prev_pos[1]) > MAX_CONTIGUOUS_XY
                  or abs(pos[2] - prev_pos[2]) > MAX_CONTIGUOUS_Z):
                reason = "large_position_discontinuity"
            if reason:
                active["breaks"].append({"step": step, "reason": reason})
                breaks += 1
                new_segment(step, map_name, pawn, reason)
        if active is None:
            new_segment(step, map_name, pawn)

        if not active["samples"]:
            previous_flags = set(state.get("game_flags") or ()) | set(state.get("checkpoint_flags") or ())

        samples += 1
        active["last_step"] = step
        # Numeric arrays preserve exact step endpoints for replay plans while
        # keeping the richer route points spatially decimated.
        active["samples"].append([step, round(float(pos[0]), 2), round(float(pos[1]), 2),
                                  round(float(pos[2]), 2)])
        point, previous_flags, previous_actors = _recorded_point(event, previous_flags, previous_actors)
        keep = (not active["points"] or point.get("flags_set") or point.get("flags_cleared")
                or point.get("events") or last_kept is None
                or math.dist(pos[:2], last_kept[:2]) >= spacing)
        if keep:
            active["points"].append(point)
            last_kept = pos
        last_raw_point = point
        if previous_event is not None and active is not None:
            old = previous_event["player_state"].get("position")
            if old and math.dist(old, pos) < 3:
                if stall_start is None:
                    stall_start, stall_position = previous_event["step"], [round(v, 2) for v in old]
                stall_last = step
            else:
                finish_stall()
        previous_event = event

    if active is not None:
        finish_segment()
    resolved_run_path = run_path.resolve()
    run_id = resolved_run_path.parent.name if resolved_run_path.name == "run" else resolved_run_path.name
    result = {"run_id": run_id, "source": str(resolved_run_path), "samples": samples,
              "segments": segments}
    return result, {"run_id": run_id, "samples": samples, "segments": len(segments),
                    "breaks": breaks, "stalls": stalls}


def _load_atlas(path: Path) -> dict:
    if not path.exists():
        return {"version": ATLAS_VERSION, "maps": {}}
    value = json.loads(path.read_text())
    if not isinstance(value, dict) or value.get("version") != ATLAS_VERSION or not isinstance(value.get("maps"), dict):
        raise ValueError(f"unsupported atlas file: {path}")
    return value


def _atomic_json(path: Path, value: dict, *, overwrite: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as output:
            json.dump(value, output, separators=(",", ":"), ensure_ascii=False)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        if overwrite:
            os.replace(name, path)
        else:
            # Link is atomic and fails if a plan with this name already exists.
            os.link(name, path)
            os.unlink(name)
    finally:
        try:
            os.unlink(name)
        except FileNotFoundError:
            pass


def _export_plan(atlas: dict, run_id: str, start: int, end: int, spacing: float) -> dict:
    if start > end:
        raise ValueError("--start must be <= --end")
    matches = []
    for key, map_data in atlas["maps"].items():
        for run in map_data["runs"]:
            if run["run_id"] == run_id:
                matches.extend((key, segment) for segment in run["segments"]
                               if segment["first_step"] <= start <= end <= segment["last_step"])
    if len(matches) != 1:
        raise ValueError("requested range is not wholly inside one continuous map segment")
    map_key, segment = matches[0]
    chosen_samples = [sample for sample in segment.get("samples", [])
                      if start <= sample[0] <= end]
    if not chosen_samples:
        raise ValueError("requested range contains no recorded route points")
    path_length = sum(math.dist(left[1:3], right[1:3])
                      for left, right in pairwise(chosen_samples))
    actual_spacing = max(spacing, path_length / 98)
    waypoints = []
    walked = 0.0
    last_added_at = 0.0
    previous_xy = None
    for sample in chosen_samples:
        xy = sample[1:3]
        if previous_xy is not None:
            walked += math.dist(xy, previous_xy)
        if not waypoints or walked - last_added_at >= actual_spacing:
            waypoints.append(xy)
            last_added_at = walked
        previous_xy = xy
    end_xyz = chosen_samples[-1][1:4]
    if waypoints[-1] != end_xyz[:2]:
        waypoints.append(end_xyz[:2])
    return {"version": 1, "checkpoint_map": map_key, "waypoints": waypoints,
            "source": {"run_id": run_id, "start": start, "end": end,
                       "pawn": segment.get("pawn"), "spacing": round(actual_spacing, 2),
                       "start_xyz": chosen_samples[0][1:4], "end_xyz": end_xyz}}


def run(args) -> dict:
    """Ingest explicitly selected runs, then optionally export one safe segment."""
    if not math.isfinite(args.spacing) or args.spacing <= 0:
        raise ValueError("--spacing must be positive and finite")
    output = args.output or (args.base / "atlas.json")
    atlas = _load_atlas(output)
    sources = [(args.base / "run", True), *((source, False) for source in args.merge)]
    ingested = []
    primary_id = None
    for source, primary in sources:
        if not (source / "steps.jsonl").is_file():
            if primary:
                raise ValueError(f"missing primary run telemetry: {source / 'steps.jsonl'}")
            raise ValueError(f"missing merge run telemetry: {source / 'steps.jsonl'}")
        result, summary = ingest_run(source, args.spacing)
        if primary:
            primary_id = result["run_id"]
        existing = [run for map_data in atlas["maps"].values() for run in map_data["runs"]
                    if run["run_id"] == result["run_id"]]
        if existing:
            if primary and existing[0]["source"] == result["source"]:
                # Re-reading the primary run is idempotent and refreshes its evidence.
                for map_data in atlas["maps"].values():
                    map_data["runs"] = [r for r in map_data["runs"] if r["run_id"] != result["run_id"]]
            else:
                raise ValueError(f"run already in atlas: {result['run_id']}")
        added = {}
        for segment in result["segments"]:
            added.setdefault(segment["checkpoint_map"], []).append(segment)
        for key, segments in added.items():
            atlas["maps"].setdefault(key, {"runs": []})["runs"].append(
                {**{k: v for k, v in result.items() if k != "segments"}, "segments": segments})
        ingested.append(summary)
    plan = None
    if args.plan:
        if args.start is None or args.end is None:
            raise ValueError("--plan requires --start and --end")
        if output.resolve() == args.plan.resolve():
            raise ValueError("atlas output and route plan must be different files")
        if args.plan.exists():
            raise FileExistsError(f"route plan already exists: {args.plan}")
        run_id = args.run_id or primary_id
        if run_id is None:
            raise ValueError("--plan needs a primary run or --run-id")
        plan = _export_plan(atlas, run_id, args.start, args.end, args.spacing)
    _atomic_json(output, atlas, overwrite=True)
    if args.plan:
        plan_path = args.plan
        _atomic_json(plan_path, plan, overwrite=False)
    return {"ok": True, "output": str(output), "ingested": ingested,
            "map_count": len(atlas["maps"]), "plan": plan}
