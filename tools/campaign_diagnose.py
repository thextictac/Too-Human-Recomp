"""Correlate guest runtime diagnostics with a recorded campaign session."""

from __future__ import annotations

import argparse
import json
import re
from bisect import bisect_left
from collections import deque
from datetime import datetime
from pathlib import Path

import tomllib

LOG_TIME = re.compile(rb"^\[([^]]+)\]")
ADDRESS = re.compile(rb"\b(?:guest_lr|lr)=((?:0x)?[\da-fA-F]{8,16})")
CALL = re.compile(rb"unregistered function call:\s*(0x[\da-fA-F]{8})")
FAULT = b"Unhandled guest access violation"
DIAGNOSTIC = re.compile(rb"\[port-(script|exit|equip|discovery)\]|BaseHeap::Alloc page count too big")
MAX_EVENTS = 100_000
MAX_EXAMPLES = 4


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--max-events", type=int, default=MAX_EVENTS,
                        help="maximum trace events retained for correlation")


def _timestamp(raw: bytes) -> float | None:
    match = LOG_TIME.match(raw)
    if not match:
        return None
    try:
        return datetime.fromisoformat(match.group(1).decode("ascii")).timestamp()
    except (ValueError, OverflowError):
        return None


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except (OSError, ValueError):
        return False


def _context(event: dict) -> dict:
    state = event.get("player_state") or {}
    result = {"step": event.get("step"), "action": event.get("action")}
    for key in ("status", "checkpoint_map", "position", "health", "max_health"):
        value = state.get(key)
        if value is not None:
            result[key] = value
    return result


def _timeline(run: Path, limit: int) -> tuple[list[tuple[float, dict, str]], str | None, bool]:
    path = run / "steps.jsonl"
    points = deque(maxlen=limit)
    if not path.is_file():
        return [], None, False
    source = None
    truncated = False
    with path.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(event, dict) or event.get("status") != "step":
                continue
            stamp = event.get("recorded_at")
            if isinstance(stamp, (int, float)) and not isinstance(stamp, bool):
                when = float(stamp)
                point_source = "recorded_at"
            else:
                shot = event.get("screenshot")
                if not isinstance(shot, str):
                    continue
                shot_path = Path(shot)
                if not shot_path.is_absolute():
                    shot_path = run / shot_path
                if not _inside(shot_path, run) or not shot_path.is_file():
                    continue
                try:
                    when = shot_path.stat().st_mtime
                except OSError:
                    continue
                point_source = "screenshot_mtime"
            source = source or point_source
            truncated |= len(points) == limit
            points.append((when, _context(event), point_source))
    return sorted(points, key=lambda item: item[0]), source if points else None, truncated


def _nearest(points: list[tuple[float, dict, str]], stamp: float | None) -> dict | None:
    if stamp is None or not points:
        return None
    i = bisect_left(points, stamp, key=lambda point: point[0])
    candidates = points[max(0, i - 1):min(len(points), i + 1)]
    when, context, point_source = min(candidates, key=lambda item: abs(item[0] - stamp))
    delta = abs(when - stamp)
    # Screenshot timestamps describe frame capture rather than action boundaries.
    uncertainty = max(1.0, delta) if point_source == "screenshot_mtime" else max(0.25, delta)
    return {"event": context, "correlation": point_source, "delta_seconds": round(delta, 3),
            "uncertainty_seconds": round(uncertainty, 3)}


def _symbols(repo: Path, address: str | None) -> dict:
    if not address:
        return {"address": None, "generated_symbol": False, "manifest_entry": False,
                "runtime_verified": False}
    addr = address.upper()
    generated = (repo / "port/generated/default/toohuman_init.cpp").read_text(
        encoding="utf-8", errors="replace") if (repo / "port/generated/default/toohuman_init.cpp").is_file() else ""
    manifest_path = repo / "port/toohuman_manifest.toml"
    manifest = tomllib.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    entries = manifest.get("entrypoint", {}).get("functions", {})
    return {"address": address,
            "generated_symbol": bool(re.search(r"\{\s*" + re.escape(address) + r"\s*,\s*sub_", generated, re.IGNORECASE)),
            "manifest_entry": any(str(key).upper() == addr for key in entries),
            "runtime_verified": False}


def diagnose(base: Path, max_events: int = MAX_EVENTS) -> dict:
    base = base.expanduser().resolve()
    run = base / "run"
    if max_events < 1:
        raise ValueError("--max-events must be positive")
    points, timeline_source, truncated = _timeline(run, max_events)
    groups: dict[tuple[str, str, str], dict] = {}
    logs = sorted((run / "logs").glob("launch-*/toohuman.log"))
    if not logs:
        raise ValueError(f"no launch logs found under {run / 'logs'}")
    for log in logs:
        with log.open("rb") as stream:
            for line_number, line in enumerate(stream, 1):
                if (b"[port-" not in line and FAULT not in line
                        and b"unregistered function call" not in line and b"BaseHeap::Alloc" not in line):
                    continue
                call = CALL.search(line)
                diagnostic = DIAGNOSTIC.search(line)
                fault_count = line.count(FAULT)
                if not call and not diagnostic and not fault_count:
                    continue
                address = call.group(1).decode().upper() if call else ""
                if call:
                    category, signature = "unregistered_call", address
                elif fault_count:
                    category, signature = "guest_fault", "guest access violation"
                else:
                    category = diagnostic.group(1).decode() if diagnostic.group(1) else "allocator"
                    signature = line[diagnostic.start():][:180].decode(errors="replace").strip()
                lr_match = ADDRESS.search(line)
                lr = lr_match.group(1).decode().upper() if lr_match else None
                key = (category, signature, lr or "")
                group = groups.setdefault(key, {"category": category, "signature": signature,
                    "count": 0, "address": address or None, "lr": lr, "examples": []})
                group["count"] += max(1, fault_count)
                if len(group["examples"]) < MAX_EXAMPLES:
                    stamp = _timestamp(line)
                    group["examples"].append({"log": str(log), "line": line_number,
                        "timestamp": round(stamp, 3) if stamp is not None else None,
                        "text": line[:600].decode(errors="replace").strip(),
                        "context": _nearest(points, stamp)})
    priority = {"guest_fault": 0, "unregistered_call": 1, "script": 2, "exit": 3,
                "equip": 4, "allocator": 5, "discovery": 6}
    errors = sorted(groups.values(), key=lambda item: (priority.get(item["category"], 7), -item["count"]))
    repo = Path(__file__).resolve().parents[1]
    for group in errors:
        if group["category"] == "unregistered_call":
            group["symbol_status"] = _symbols(repo, group["address"])
    return {"ok": True, "base": str(base), "logs_scanned": len(logs),
            "timeline_events": len(points), "timeline_source": timeline_source,
            "timeline_truncated": truncated, "errors": errors}


def run(args) -> dict:
    return diagnose(args.base, getattr(args, "max_events", MAX_EVENTS))
