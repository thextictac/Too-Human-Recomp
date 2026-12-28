"""Render a compact top-down view from a playtest telemetry sample."""

from __future__ import annotations

import argparse
import json
import math
import os
import tempfile
import time
from collections import deque
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PIL import Image

WIDTH, HEIGHT = 1050, 760
PANEL = 285
MAP_BOX = (28, 74, WIDTH - PANEL - 20, HEIGHT - 35)
BACKGROUND = "#0c1118"
MAP_BG = "#101923"
GRID = "#23313d"
TEXT = "#dce6ed"
MUTED = "#94a5b2"
PLAYER = "#49c4ff"
HOSTILE = "#ff6675"
CELL = "#ffd166"
TRAIL = "#5bb98b"


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--output", type=Path, required=True,
                        help="new PNG path for the minimap")
    parser.add_argument("--step", type=int,
                        help="render this recorded step instead of current telemetry")
    parser.add_argument("--radius", type=float, default=5000,
                        help="horizontal world radius around player (default 5000)")
    parser.add_argument("--history", type=int, default=350,
                        help="maximum recent recorded steps to show")
    parser.add_argument("--atlas", type=Path,
                        help="optional persistent atlas JSON")
    parser.add_argument("--objective", nargs=2, type=float, metavar=("X", "Y"),
                        help="world XY objective coordinate")
    parser.add_argument("--objective-label", default="Objective")


def _valid_position(value) -> bool:
    return (isinstance(value, list | tuple) and len(value) == 3
            and all(isinstance(v, (int, float)) and math.isfinite(v) for v in value))


def _read_steps(path: Path, step: int | None = None, limit: int = 350) -> list[dict]:
    if not path.is_file():
        return []
    if step is None:
        # A live refresh only needs a short trail, even when the log has tens
        # of thousands of records. Read backwards from EOF and stop promptly.
        result = []
        with path.open("rb") as stream:
            end = stream.seek(0, os.SEEK_END)
            tail = b""
            while end and len(result) < limit:
                start = max(0, end - 128 * 1024)
                stream.seek(start)
                lines = (stream.read(end - start) + tail).split(b"\n")
                tail = lines.pop(0) if start else b""
                if lines and not lines[-1]:
                    lines.pop()  # trailing newline at EOF
                for line in reversed(lines):
                    if not line:
                        continue
                    try:
                        event = json.loads(line)
                    except (ValueError, UnicodeDecodeError):
                        continue
                    if isinstance(event, dict) and event.get("status") == "step":
                        result.append(event)
                        if len(result) >= limit:
                            break
                end = start
        return list(reversed(result))

    result = deque(maxlen=limit)
    with path.open("r", encoding="utf-8") as stream:
        for line in stream:
            try:
                event = json.loads(line)
            except (ValueError, UnicodeDecodeError):
                continue
            if isinstance(event, dict) and event.get("status") == "step":
                result.append(event)
                if event.get("step") == step:
                    break
    return list(result)


def _load_sample(base: Path, step: int | None,
                 history: int = 350) -> tuple[dict, list[dict], str]:
    run = base / "run"
    events = _read_steps(run / "steps.jsonl", step=step, limit=history)
    if step is not None:
        event = next((e for e in reversed(events) if e.get("step") == step), None)
        if event is None:
            raise ValueError(f"recorded step {step} is not in {run / 'steps.jsonl'}")
        state = event.get("player_state") or {}
        return state, events, f"recorded step {step}"
    state_path = run / "player-state.json"
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
        age = max(0, time.time() - state_path.stat().st_mtime)
    except (OSError, ValueError) as exc:
        raise ValueError(f"cannot read current telemetry from {state_path}: {exc}") from exc
    state = dict(state)
    state["sample_age_seconds"] = round(age, 2)
    return state, events, f"live sample · {age:.1f}s old"


def _atlas_trail(path: Path | None, map_name: str, pawn: int | None,
                 current: list[float], radius: float) -> tuple[list[list[float]], str | None]:
    if path is None or not path.is_file():
        return [], None
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [], "atlas unreadable"
    if not isinstance(doc, dict) or doc.get("version") != 1 or not isinstance(doc.get("maps"), dict):
        return [], "atlas schema unsupported"
    map_data = doc["maps"].get(map_name)
    if not isinstance(map_data, dict):
        return [], "no atlas for this map"
    choices = []
    for run in map_data.get("runs", []):
        if not isinstance(run, dict):
            continue
        for segment in run.get("segments", []):
            if not isinstance(segment, dict):
                continue
            points = segment.get("points", [])
            if not isinstance(points, list) or not points or segment.get("checkpoint_map") != map_name:
                continue
            coords = [p.get("xyz") for p in points
                      if isinstance(p, dict) and _valid_position(p.get("xyz"))]
            if not coords:
                continue
            # Guest actor addresses change on reload. Match by map plus spatial
            # proximity and height instead of carrying a stale pawn pointer
            # across runs.
            near = min(math.sqrt((p[0] - current[0]) ** 2 + (p[1] - current[1]) ** 2
                                 + (1.5 * (p[2] - current[2])) ** 2) for p in coords)
            if near <= radius:
                choices.append((near, coords))
    if not choices:
        return [], "no nearby continuous atlas path"
    return min(choices, key=lambda item: item[0])[1], None


def _recent_trail(events: list[dict], current: dict, step: int | None,
                  history: int) -> list[tuple[float, float, float]]:
    eligible = [e for e in events
                if (step is None or e.get("step", 0) <= step)
                and _valid_position((e.get("player_state") or {}).get("position"))]
    eligible = eligible[-max(1, history):]
    points = []
    previous = None
    current_pawn = current.get("pawn")
    for event in eligible:
        state = event["player_state"]
        if (state.get("checkpoint_map") != current.get("checkpoint_map")
                or current_pawn is not None and state.get("pawn") != current_pawn):
            previous = None
            continue
        pos = state["position"]
        if previous is not None and (math.dist(previous, pos) > 1200
                                     or abs(previous[2] - pos[2]) > 800):
            previous = None  # omit teleports, level changes, and broken intervals
        if points and previous is None:
            points.append(None)
        points.append(tuple(pos))
        previous = tuple(pos)
    return points


def _font(size: int, bold: bool = False):
    from PIL import ImageFont
    candidates = (["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                   "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"]
                  if bold else
                  ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                   "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"])
    for path in candidates:
        if Path(path).is_file():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def render(state: dict, events: list[dict], *, radius: float = 5000,
           history: int = 350, step: int | None = None,
           atlas: Path | None = None, objective: tuple[float, float] | None = None,
           objective_label: str = "Objective") -> Image.Image:
    try:
        from PIL import Image, ImageDraw
    except ImportError as exc:
        raise RuntimeError("minimap rendering requires Pillow") from exc
    position = state.get("position")
    if state.get("status") not in ("playing", "dead") or not _valid_position(position):
        raise ValueError(f"no usable player position (status={state.get('status')!r})")
    if (not math.isfinite(radius) or not 1 <= radius <= 1_000_000
            or type(history) is not int or not 1 <= history <= 10000):
        raise ValueError("use a positive radius of 1..1000000 and history of 1..10000")
    if objective and not all(math.isfinite(value) for value in objective):
        raise ValueError("objective coordinates must be finite")
    x, y, z = position
    img = Image.new("RGB", (WIDTH, HEIGHT), BACKGROUND)
    draw = ImageDraw.Draw(img)
    f_title, f_body, f_small = _font(23, True), _font(14), _font(12)
    x0, y0, x1, y1 = MAP_BOX
    draw.rounded_rectangle((x0, y0, x1, y1), radius=12, fill=MAP_BG, outline="#324350", width=2)
    side = min(x1 - x0, y1 - y0)
    scale = side / (2 * radius)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2

    def project(wx, wy):
        return cx + (wx - x) * scale, cy - (wy - y) * scale

    grid_step = 500 if radius <= 3000 else 1000 * math.ceil(radius / 6000)
    first_x = math.ceil((x - radius) / grid_step) * grid_step
    first_y = math.ceil((y - radius) / grid_step) * grid_step
    gx = first_x
    while gx <= x + radius:
        px, _ = project(gx, y)
        draw.line((px, y0, px, y1), fill=GRID, width=1)
        draw.text((px + 3, y0 + 4), f"{gx:.0f}", font=f_small, fill="#71818d")
        gx += grid_step
    gy = first_y
    while gy <= y + radius:
        _, py = project(x, gy)
        draw.line((x0, py, x1, py), fill=GRID, width=1)
        gy += grid_step
    trail = _recent_trail(events, state, step, history)
    if atlas is not None:
        atlas_points, _ = _atlas_trail(atlas, state.get("checkpoint_map") or "unknown",
                                       state.get("pawn"), position, radius)
    else:
        atlas_points = []
    # Clip route strokes to the map rectangle. Pillow otherwise lets a segment
    # between offscreen points paint across the information panel.
    paths = img.copy()
    path_draw = ImageDraw.Draw(paths)
    if atlas_points:
        coords = [project(p[0], p[1]) for p in atlas_points]
        if len(coords) > 1:
            path_draw.line(coords, fill="#4c7290", width=2)
    trail_segment = []
    for point in trail + [None]:
        if point is None:
            if len(trail_segment) > 1:
                path_draw.line([project(p[0], p[1]) for p in trail_segment],
                               fill=TRAIL, width=3)
            trail_segment = []
        else:
            trail_segment.append(point)
    img.paste(paths.crop((x0, y0, x1 + 1, y1 + 1)), (x0, y0))
    def label_at(px, py, text, color):
        width = draw.textlength(text, font=f_small)
        left = px + 12 if px + width + 12 < x1 else px - width - 12
        draw.text((max(x0, left), py - 8), text, font=f_small, fill=color,
                  stroke_width=1, stroke_fill=MAP_BG)

    if objective:
        ox, oy = project(*objective)
        if x0 <= ox <= x1 and y0 <= oy <= y1:
            draw.ellipse((ox - 10, oy - 10, ox + 10, oy + 10), outline="#c998ff", width=3)
            draw.line((ox - 7, oy, ox + 7, oy), fill="#c998ff", width=2)
            draw.line((ox, oy - 7, ox, oy + 7), fill="#c998ff", width=2)
            label_at(ox, oy, objective_label[:28], "#d9b8ff")

    hostiles = [a for a in state.get("actors", [])
                if isinstance(a, dict) and not a.get("player") and a.get("hp", 0) > 0
                and a.get("vt") not in (0x821C6358, 0x821D1588)
                and all(isinstance(a.get(k), (int, float)) and math.isfinite(a[k])
                        for k in ("x", "y", "z"))]
    cells = [a for a in state.get("cells", []) if isinstance(a, dict)
             and all(isinstance(a.get(k), (int, float)) and math.isfinite(a[k])
                     for k in ("x", "y", "z"))]
    hostiles_in_view = [actor for actor in hostiles
                        if x0 <= project(actor["x"], actor["y"])[0] <= x1
                        and y0 <= project(actor["x"], actor["y"])[1] <= y1]
    cells_in_view = [cell for cell in cells
                     if x0 <= project(cell["x"], cell["y"])[0] <= x1
                     and y0 <= project(cell["x"], cell["y"])[1] <= y1]
    for actor in hostiles_in_view:
        px, py = project(actor["x"], actor["y"])
        if not (x0 <= px <= x1 and y0 <= py <= y1):
            continue
        draw.ellipse((px - 6, py - 6, px + 6, py + 6), fill=HOSTILE, outline="#ffdce0")
        dxy = math.hypot(actor["x"] - x, actor["y"] - y)
        label = f"{dxy:.0f} · Δz {actor['z'] - z:+.0f} · HP {actor['hp']}"
        label_at(px, py, label, "#ffc3ca")
    for cell in cells_in_view:
        px, py = project(cell["x"], cell["y"])
        if not (x0 <= px <= x1 and y0 <= py <= y1):
            continue
        draw.polygon([(px, py - 7), (px + 7, py), (px, py + 7), (px - 7, py)],
                     fill=CELL, outline="#fff1bb")
        label_at(px, py, f"cell HP {cell.get('hp', '?')} · Δz {cell['z'] - z:+.0f}",
                  "#ffe4a1")
    # Player triangle follows telemetry yaw. World +Y appears at screen top.
    yaw_value = state.get("yaw_deg", 0)
    yaw = math.radians(yaw_value if isinstance(yaw_value, (int, float))
                       and math.isfinite(yaw_value) else 0)
    front = (cx + math.cos(yaw) * 15, cy - math.sin(yaw) * 15)
    left = (cx + math.cos(yaw + 2.45) * 12, cy - math.sin(yaw + 2.45) * 12)
    right = (cx + math.cos(yaw - 2.45) * 12, cy - math.sin(yaw - 2.45) * 12)
    draw.polygon((front, left, right), fill=PLAYER, outline="#e3f8ff")
    draw.ellipse((cx - 4, cy - 4, cx + 4, cy + 4), fill="#08131c")

    draw.text((28, 20), "CAMPAIGN MAP", font=f_title, fill=TEXT)
    mapname = state.get("checkpoint_map") or "unknown map"
    title_x, title_right = 255, WIDTH - 24
    while mapname and draw.textbbox((title_x, 28), mapname, font=f_body)[2] > title_right:
        mapname = mapname[:-2] + "…" if len(mapname) > 2 else ""
    draw.text((title_x, 28), mapname, font=f_body, fill=MUTED)
    draw.line((28, 57, WIDTH - 24, 57), fill="#2c3a46", width=1)
    right_x = WIDTH - PANEL + 2
    draw.text((right_x, 84), "SESSION", font=_font(13, True), fill=PLAYER)
    sample_age = state.get("sample_age_seconds")
    age_text = ("recorded" if step is not None else
                f"{sample_age:.1f}s old" if isinstance(sample_age, (int, float)) else "unknown age")
    freshness_color = (TEXT if step is not None or not isinstance(sample_age, (int, float))
                       or sample_age < 2 else "#ffb86b")
    draw.text((right_x, 108), f"{state.get('status', 'unknown')} · {age_text}",
              font=f_body, fill=freshness_color)
    draw.text((right_x, 138), f"XYZ  {x:.0f}, {y:.0f}, {z:.0f}", font=f_body, fill=TEXT)
    draw.text((right_x, 162), f"Yaw  {state.get('yaw_deg', 0):.1f}°", font=f_body, fill=TEXT)
    hp, hpmax = state.get("health"), state.get("max_health")
    if isinstance(hp, (int, float)) and isinstance(hpmax, (int, float)):
        draw.text((right_x, 186), f"HP   {hp} / {hpmax}", font=f_body, fill=TEXT)
    draw.text((right_x, 228), f"View ±{radius:.0f} world units", font=f_body, fill=MUTED)
    draw.text((right_x, 254), f"Grid {grid_step} units", font=f_body, fill=MUTED)
    draw.text((right_x, 294), "SYMBOLS", font=_font(13, True), fill=PLAYER)
    draw.polygon(((right_x + 10, 322), (right_x + 2, 338), (right_x + 18, 338)),
                 fill=PLAYER)
    draw.text((right_x + 27, 320), "Player · facing", font=f_body, fill=TEXT)
    draw.ellipse((right_x + 4, 354, right_x + 16, 366), fill=HOSTILE)
    draw.text((right_x + 27, 350), "Hostile · HP · Δz", font=f_body, fill=TEXT)
    draw.polygon(((right_x + 10, 378), (right_x + 18, 386), (right_x + 10, 394),
                  (right_x + 2, 386)), fill=CELL)
    draw.text((right_x + 27, 380), "Destructible cell", font=f_body, fill=TEXT)
    draw.line((right_x + 2, 414, right_x + 20, 414), fill=TRAIL, width=3)
    draw.text((right_x + 27, 406), "Recent path", font=f_body, fill=TEXT)
    draw.line((right_x + 2, 438, right_x + 20, 438), fill="#4c7290", width=2)
    draw.text((right_x + 27, 430), "Atlas path", font=f_body, fill=TEXT)
    if objective:
        draw.ellipse((right_x + 3, 458, right_x + 18, 473), outline="#c998ff", width=2)
        draw.text((right_x + 27, 454), objective_label[:26], font=f_body, fill="#d9b8ff")
        draw.text((right_x, 480), f"Target XY  {objective[0]:.0f}, {objective[1]:.0f}",
                  font=f_small, fill="#d9b8ff")
    ntrail = sum(point is not None for point in trail)
    draw.text((right_x, 505), f"Trail points  {ntrail}", font=f_small, fill=MUTED)
    draw.text((right_x, 525), f"Hostiles      {len(hostiles_in_view)} in view / {len(hostiles)} total",
              font=f_small, fill=MUTED)
    draw.text((right_x, 545), f"Cells         {len(cells_in_view)} in view / {len(cells)} total",
              font=f_small, fill=MUTED)
    if atlas is not None and not atlas_points:
        _, note = _atlas_trail(atlas, mapname, state.get("pawn"), position, radius)
        draw.text((right_x, 582), note or "Atlas unavailable", font=f_small, fill="#ffca7a")
    if step is not None:
        draw.text((right_x, HEIGHT - 62), f"Historical step {step}", font=f_small, fill=MUTED)
    draw.text((right_x, HEIGHT - 38), "North ↑  ·  XY world coordinates", font=f_small, fill=MUTED)
    return img


def run(args) -> dict:
    state, events, source = _load_sample(Path(args.base), args.step, args.history)
    if not _valid_position(state.get("position")):
        raise ValueError("selected telemetry has no valid player position")
    target = tuple(args.objective) if args.objective else None
    image = render(state, events, radius=args.radius, history=args.history, step=args.step,
                   atlas=args.atlas, objective=target, objective_label=args.objective_label)
    output = args.output.expanduser().resolve()
    if output.exists():
        raise FileExistsError(f"refusing to overwrite existing map: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{output.name}.", suffix=".tmp",
                                     dir=output.parent)
    os.close(fd)
    try:
        image.save(temporary, format="PNG", optimize=False)
        os.link(temporary, output)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return {"ok": True, "output": str(output), "source": source,
            "checkpoint_map": state.get("checkpoint_map"), "trail_points": sum(
                point is not None for point in _recent_trail(events, state, args.step, args.history)),
            "hostiles": sum(1 for a in state.get("actors", []) if isinstance(a, dict)
                            and not a.get("player") and a.get("hp", 0) > 0
                            and a.get("vt") not in (0x821C6358, 0x821D1588)),
            "cells": len(state.get("cells", []))}
