"""Compile an acknowledged playtest trace into a bounded, faster replay route."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import playtest


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--source", type=Path,
                        help="session directory (default: BASE/run)")
    parser.add_argument("--start-step", type=int, default=1,
                        help="first recorded action to include, one-based")
    parser.add_argument("--end-step", type=int,
                        help="last recorded action to include, one-based (inclusive)")
    parser.add_argument("--output", type=Path,
                        help="new replay JSON path (default: SOURCE/route.replay.json)")
    parser.add_argument("--legacy-delay-cap", type=float,
                        help="cap each old unclassified delay to this many seconds")


def _read_events(path: Path) -> dict[int, dict]:
    events: dict[int, dict] = {}
    if not path.is_file():
        return events
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            try:
                event = json.loads(line)
            except json.JSONDecodeError as error:
                if line.endswith("\n"):
                    raise ValueError(f"invalid JSON in {path.name}:{line_number}: {error}") from error
                break
            if isinstance(event, dict) and event.get("status") == "step":
                index = event.get("step")
                if isinstance(index, int) and not isinstance(index, bool) and index > 0:
                    events[index] = event
    return events


def _state(event: dict | None) -> dict | None:
    if not event:
        return None
    state = event.get("player_state")
    return state if isinstance(state, dict) and state.get("status") == "playing" else None


def _compile_delay(step: dict, event: dict | None, legacy_cap: float | None) -> tuple[dict, float]:
    compiled = dict(step)
    delay = compiled.get("delay_before")
    if delay is None:
        return compiled, 0.0
    if event and event.get("action") == step and "idle_seconds" in event:
        idle = event["idle_seconds"]
        if (isinstance(idle, bool) or not isinstance(idle, (int, float))
                or not math.isfinite(idle) or idle < 0):
            raise ValueError(f"step {event.get('step')} has invalid idle_seconds")
        remaining = max(0.0, float(delay) - float(idle))
        if remaining <= 0:
            compiled.pop("delay_before", None)
        else:
            compiled["delay_before"] = remaining
        return compiled, max(0.0, float(delay) - remaining)
    if legacy_cap is not None and delay > legacy_cap:
        compiled["delay_before"] = legacy_cap
        return compiled, float(delay) - legacy_cap
    return compiled, 0.0


def _transition_guards(previous: dict | None, current: dict | None) -> list[dict]:
    if not current:
        return []
    guards = []
    before_map = previous.get("checkpoint_map") if previous else None
    after_map = current.get("checkpoint_map")
    if after_map and after_map != before_map:
        guards.append({"expect_checkpoint_map": after_map, "timeout": 30})
    if previous is None:
        return guards
    for field in ("game_flags", "checkpoint_flags"):
        if previous.get(field) is None or current.get(field) is None:
            continue
        before = set(previous[field])
        after = set(current[field])
        for flag in sorted(after - before):
            guards.append({"expect_flag": flag, "timeout": 30})
    return guards


def _position(state: dict | None):
    value = state.get("position") if state else None
    if (isinstance(value, list) and len(value) == 3
            and all(isinstance(v, (int, float)) and math.isfinite(v) for v in value)):
        return value
    return None


def compile_route(source: Path, *, start_step: int = 1, end_step: int | None = None,
                  output: Path | None = None, legacy_delay_cap: float | None = None) -> dict:
    source = source.resolve()
    route_path = source / "route.json"
    if start_step < 1:
        raise ValueError("start-step must be at least 1")
    if (legacy_delay_cap is not None and
            (not math.isfinite(legacy_delay_cap) or legacy_delay_cap <= 0)):
        raise ValueError("legacy-delay-cap must be finite and greater than zero")
    try:
        route = json.loads(route_path.read_text(encoding="utf-8"))
    except OSError as error:
        raise ValueError(f"cannot read {route_path}: {error}") from error
    except json.JSONDecodeError as error:
        raise ValueError(f"invalid {route_path}: {error}") from error
    if not isinstance(route, dict) or route.get("version") != 1 or not isinstance(route.get("steps"), list):
        raise ValueError("source route must have version 1 and a steps array")
    if not isinstance(route.get("checkpoint"), str) or not route["checkpoint"]:
        raise ValueError("source route needs a checkpoint")
    steps = route["steps"]
    end_step = len(steps) if end_step is None else end_step
    if end_step < start_step or end_step > len(steps):
        raise ValueError(f"step range {start_step}..{end_step} is outside 1..{len(steps)}")
    events = _read_events(source / "steps.jsonl")
    selected = range(start_step, end_step + 1)
    compiled_steps = []
    removed_idle = 0.0
    dropped_by_policy = 0.0
    omitted_event_steps = []
    mismatched_event_steps = []
    discontinuities = []
    previous_state = _state(events.get(start_step - 1))
    previous_position = _position(previous_state)
    previous_map = previous_state.get("checkpoint_map") if previous_state else None

    for index in selected:
        original = steps[index - 1]
        try:
            playtest.step_kind(original)
        except (ValueError, TypeError) as error:
            raise ValueError(f"source step {index} is invalid: {error}") from error
        event = events.get(index)
        if event is None:
            omitted_event_steps.append(index)
        elif event.get("action") is not None and event.get("action") != original:
            mismatched_event_steps.append(index)
            event = None
        current_state = _state(event)
        position = _position(current_state)
        current_map = current_state.get("checkpoint_map") if current_state else None
        if (previous_position and position and current_map == previous_map
                and math.dist(previous_position, position) > 2500):
            discontinuities.append({"step": index,
                                    "distance": round(math.dist(previous_position, position), 1)})

        # Menu and loading delays can be required for the next input to register.
        # Include the action which first reaches a playable state in that window.
        previous_event = events.get(index - 1)
        loading = any(row and row.get("player_state") and _state(row) is None
                      for row in (previous_event, event))
        if event is None or loading:
            compiled, saved_idle = dict(original), 0.0
        else:
            compiled, saved_idle = _compile_delay(original, event, legacy_delay_cap)
        if event and "idle_seconds" in event:
            removed_idle += saved_idle
        elif legacy_delay_cap is not None:
            dropped_by_policy += saved_idle
        compiled_steps.append(compiled)
        compiled_steps.extend(_transition_guards(previous_state, current_state))
        previous_state = current_state or previous_state
        if position:
            previous_position = position
        if current_map:
            previous_map = current_map

    poses_path = source / "poses.jsonl"
    pose_count = 0
    if poses_path.is_file():
        with poses_path.open(encoding="utf-8") as stream:
            pose_count = sum(bool(line.strip()) for line in stream)

    output = (output or source / "route.replay.json").resolve()
    if output == route_path.resolve():
        raise ValueError("output must be separate from route.json")
    if output.exists():
        raise ValueError(f"refusing to overwrite existing replay {output}")
    result = {key: value for key, value in route.items()
              if key in ("version", "checkpoint", "goal")}
    result.update({
        "steps": compiled_steps,
        "source_route": str(route_path),
        "source_range": {"start": start_step, "end": end_step},
    })
    if isinstance(result.get("goal"), str):
        goal_path = Path(result["goal"])
        if not goal_path.is_absolute():
            result["goal"] = str((route_path.parent / goal_path).resolve())
    for index, step in enumerate(compiled_steps, 1):
        try:
            playtest.step_kind(step)
        except (ValueError, TypeError) as error:
            raise ValueError(f"compiled step {index} is invalid: {error}") from error
    output.parent.mkdir(parents=True, exist_ok=True)
    pending = output.with_suffix(output.suffix + ".next")
    created = False
    try:
        with pending.open("x", encoding="utf-8") as stream:
            created = True
            stream.write(json.dumps(result, indent=2) + "\n")
        output.hardlink_to(pending)
        pending.unlink()
    except FileExistsError as error:
        if created:
            pending.unlink(missing_ok=True)
        raise ValueError(f"refusing to overwrite existing replay or staging file {error.filename}") from error
    except OSError:
        if created:
            pending.unlink(missing_ok=True)
        raise

    warnings = []
    if omitted_event_steps:
        warnings.append(f"{len(omitted_event_steps)} selected actions lack telemetry events")
    if mismatched_event_steps:
        warnings.append(f"{len(mismatched_event_steps)} telemetry events do not match route actions; idle time preserved")
    if discontinuities:
        warnings.append(f"{len(discontinuities)} same-map position jumps exceed 2,500 units")
    if pose_count:
        warnings.append(f"{pose_count} development pose commands are outside route.json")
    elif (source / "teleport").exists():
        warnings.append("legacy pose file present, development turns or teleports may be missing")
    if legacy_delay_cap is not None:
        warnings.append("legacy delay cap can shorten intentional waits in old recordings")
    if start_step > 1:
        warnings.append("slice starts mid-route; it still uses the original checkpoint and is not a mid-run resume")
    old_delay = sum(float(step.get("delay_before", 0)) for step in steps[start_step - 1:end_step])
    report = {
        "ok": True,
        "output": str(output),
        "source_range": {"start": start_step, "end": end_step},
        "actions": end_step - start_step + 1,
        "compiled_steps": len(compiled_steps),
        "guards": len(compiled_steps) - (end_step - start_step + 1),
        "recorded_delay_seconds": round(old_delay, 3),
        "removed_idle_seconds": round(removed_idle, 3),
        "removed_legacy_seconds": round(dropped_by_policy, 3),
        "preserved_delay_seconds": round(old_delay - removed_idle - dropped_by_policy, 3),
        "discontinuities": discontinuities,
        "pose_commands": pose_count,
        "mismatched_event_steps": mismatched_event_steps,
        "warnings": warnings,
    }
    return report


def run(args) -> dict:
    source = args.source or args.base / "run"
    return compile_route(source, start_step=args.start_step, end_step=args.end_step,
                         output=args.output, legacy_delay_cap=args.legacy_delay_cap)
