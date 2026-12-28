"""Read-only health checks for an interactive playtest session."""

from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

from playtest_autopilot import Session

MAX_TAIL_BYTES = 2 * 1024 * 1024
MAX_WATCH_SECONDS = 300


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--watch", type=float, default=0,
                        help="poll read-only session files for this many seconds (max 300)")
    parser.add_argument("--interval", type=float, default=2,
                        help="seconds between samples while watching (0.25 to 30)")
    parser.add_argument("--stale-after", type=float, default=30,
                        help="seconds without player telemetry before reporting it stale")
    parser.add_argument("--idle-after", type=float, default=300,
                        help="seconds since the last recorded step before reporting an idle tail")


def _json(path: Path):
    try:
        with path.open("r", encoding="utf-8") as stream:
            value = json.load(stream)
        return value if isinstance(value, dict) else None
    except (OSError, ValueError, UnicodeError):
        return None


def _tail_events(path: Path, limit: int = MAX_TAIL_BYTES) -> list[dict]:
    """Read only a bounded suffix and ignore a partially written final line."""
    try:
        with path.open("rb") as stream:
            stream.seek(0, 2)
            size = stream.tell()
            stream.seek(max(0, size - limit))
            data = stream.read(limit)
        if size > limit:
            data = data.split(b"\n", 1)[-1]
        rows = []
        for line in data.splitlines()[-2000:]:
            try:
                item = json.loads(line)
            except (ValueError, UnicodeError):
                continue
            if isinstance(item, dict) and item.get("status") == "step":
                rows.append(item)
        return rows
    except OSError:
        return []


def _step_signature(event: dict):
    action = event.get("action")
    if not isinstance(action, dict):
        return None
    if "polls" in action:
        buttons = tuple(sorted(str(button).lower() for button in action.get("buttons", [])))
        axes = tuple(action.get(name, 0) for name in ("lx", "ly", "rx", "ry", "lt", "rt"))
        return ("input", buttons, *axes)
    if isinstance(action.get("action"), str):
        return ("action", action["action"])
    return None


def _repeat_run(events: list[dict]) -> tuple[int, tuple | None]:
    best_count, best_sig, current, count = 0, None, None, 0
    for event in events[-40:]:
        sig = _step_signature(event)
        if sig is not None and sig == current:
            count += 1
        else:
            current, count = sig, (1 if sig is not None else 0)
        if count > best_count:
            best_count, best_sig = count, sig
    return best_count, best_sig


def inspect(base: Path, *, now: float | None = None, stale_after: float = 30,
            idle_after: float = 300) -> dict:
    now = time.time() if now is None else now
    run = base / "run"
    summary = _json(run / "summary.json")
    if summary is not None:
        now = (run / "summary.json").stat().st_mtime

    events_path = run / "steps.jsonl"
    state_path = run / "player-state.json"
    events = _tail_events(events_path)
    state_mtime = state_path.stat().st_mtime if state_path.is_file() else None
    steps_mtime = events_path.stat().st_mtime if events_path.is_file() else None
    latest = events[-1] if events else None
    recorded_at = latest.get("recorded_at") if latest else None
    timestamp_valid = isinstance(recorded_at, (int, float)) and not isinstance(recorded_at, bool)
    telemetry_age = max(0.0, now - state_mtime) if state_mtime is not None else None
    step_age = max(0.0, now - (float(recorded_at) if timestamp_valid else steps_mtime)) \
        if timestamp_valid or steps_mtime is not None else None
    diagnostics = []
    recommendations = []

    if summary is not None:
        if step_age is not None and step_age > idle_after:
            diagnostics.append({"code": "idle_tail", "age_seconds": round(step_age),
                                "detail": "Estimated time between the last recorded input and exit."})
        return {"ok": True, "outcome": "exited", "summary_status": summary.get("status"),
                "steps_completed": summary.get("steps_completed"), "diagnostics": diagnostics,
                "recommendations": ["Review the session summary and last saved checkpoint before resuming."]}

    if telemetry_age is None:
        diagnostics.append({"code": "telemetry_missing", "detail": "No player-state.json is present."})
        recommendations.append("Check whether telemetry was enabled for this session.")
    elif telemetry_age > stale_after:
        diagnostics.append({"code": "telemetry_stale", "age_seconds": round(telemetry_age),
                            "detail": "player-state.json has not changed recently."})

    if step_age is not None and step_age > idle_after:
        diagnostics.append({"code": "idle_tail", "age_seconds": round(step_age),
                            "time_source": "recorded_at" if timestamp_valid else "steps.jsonl mtime",
                            "detail": "No step has been recorded for a while; this can be an abandoned session or an intentional pause."})
        recommendations.append("Inspect the live output and session owner before deciding whether to resume.")

    count, signature = _repeat_run(events)
    if count >= 6:
        regular_telemetry = telemetry_age is not None and telemetry_age <= stale_after
        diagnostics.append({"code": "repeated_commands", "count": count,
                            "command": list(signature) if signature else None,
                            "telemetry_fresh": regular_telemetry,
                            "detail": "The same command repeats; fresh telemetry suggests the runner is active but may be making no progress."})
        recommendations.append("Compare the latest position and objective flags, then change the route or action if they remain unchanged.")

    # When telemetry carries actors, compare hostile health snapshots across attacks.
    combat_events = [event for event in events[-40:]
                     if isinstance(event.get("action"), dict)
                     and (event["action"].get("rt", 0) > 0
                          or event["action"].get("action") in {"combat", "attack"})]
    if len(combat_events) >= 5:
        health_values = []
        for event in combat_events[-8:]:
            target = event.get("target") or event.get("combat_target")
            if isinstance(target, dict) and isinstance(target.get("hp"), (int, float)):
                health_values.append((target.get("ptr"), target["hp"]))
                continue
            player_state = event.get("player_state")
            actors = player_state.get("actors", []) if isinstance(player_state, dict) else []
            if isinstance(actors, list):
                hostile = sorted((str(actor.get("ptr")), actor.get("hp"))
                                 for actor in actors if isinstance(actor, dict)
                                 and not actor.get("player")
                                 and actor.get("vt") not in Session.FRIENDLY_VTS | Session.IGNORE_VTS
                                 and isinstance(actor.get("hp"), (int, float))
                                 and actor.get("hp", 0) > 0)
                if hostile:
                    health_values.append(tuple(hostile))
        if len(health_values) >= 5 and len(set(health_values)) == 1:
            diagnostics.append({"code": "combat_no_progress", "attacks": len(health_values),
                                "detail": "Repeated attacks left the reported target or hostile health unchanged."})
            recommendations.append("Recheck target height, range, and encounter phase before continuing the attack loop.")

    if not diagnostics:
        diagnostics.append({"code": "healthy", "detail": "No stale telemetry or repeated-command stall was detected."})
    return {"ok": True, "outcome": "watching", "telemetry_age_seconds": round(telemetry_age)
            if telemetry_age is not None else None,
            "step_age_seconds": round(step_age) if step_age is not None else None,
            "latest_step": latest.get("step") if latest else None,
            "diagnostics": diagnostics, "recommendations": recommendations}


def run(args) -> dict:
    watch = float(getattr(args, "watch", 0))
    interval = float(getattr(args, "interval", 2))
    stale_after = float(getattr(args, "stale_after", 30))
    idle_after = float(getattr(args, "idle_after", 300))
    if not 0 <= watch <= MAX_WATCH_SECONDS:
        raise ValueError(f"--watch must be between 0 and {MAX_WATCH_SECONDS} seconds")
    if not 0.25 <= interval <= 30:
        raise ValueError("--interval must be between 0.25 and 30 seconds")
    if not (0 < stale_after < math.inf and 0 < idle_after < math.inf):
        raise ValueError("stale and idle thresholds must be positive")
    base = Path(args.base)
    result = inspect(base, stale_after=stale_after, idle_after=idle_after)
    if watch:
        deadline = time.monotonic() + watch
        while (result["outcome"] != "exited" and time.monotonic() < deadline
               and all(d["code"] == "healthy" for d in result["diagnostics"])):
            time.sleep(min(interval, max(0, deadline - time.monotonic())))
            result = inspect(base, stale_after=stale_after, idle_after=idle_after)
    return result
