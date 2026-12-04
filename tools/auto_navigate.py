#!/usr/bin/env python3
"""Closed-loop doorway seeker for scripted Too Human campaign runs.

Steers the file-driven virtual pad toward the brightest distant region in the
frame (Too Human's zone exits are brightly lit doorways) and backs out when the
character stops making progress. Diagnostic only; it never changes the game.

Usage:
  auto_navigate.py [seconds] [--input-file PATH] [--display :99]

The game must already be running with TOOHUMAN_INPUT_FILE pointing at PATH.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

try:  # Pillow 10+
    BILINEAR = Image.Resampling.BILINEAR
except AttributeError:  # pragma: no cover - older Pillow
    BILINEAR = Image.BILINEAR

SCREEN_W = 1280
SCREEN_H = 720
FORWARD = 0x6000          # +0x6000 is forward for Too Human's left stick Y
STRAFE = 0xA000           # -0x6000, screen-left
DEADBAND = 0.10
STUCK_PIXEL_DIFF = 1.6


def write_state(path: Path, buttons: int, lx: int, ly: int, rx: int = 0, ry: int = 0,
                lt: int = 0, rt: int = 0) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(f"{buttons:04x} {lx & 0xFFFF:04x} {ly & 0xFFFF:04x} "
                   f"{rx & 0xFFFF:04x} {ry & 0xFFFF:04x} {lt:02x} {rt:02x}\n")
    tmp.replace(path)


def capture(display: str, out: Path) -> Image.Image | None:
    env = dict(os.environ, DISPLAY=display)
    subprocess.run(["scrot", "-o", "-z", str(out)], env=env,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
    try:
        return Image.open(out).convert("L")
    except Exception:
        return None


def bright_target(img: Image.Image) -> tuple[float, float, int] | None:
    """Return (normalized_x, width_fraction, area) of the widest bright opening.

    Doorways are broad and near-white while sconces and portholes are small, so
    the detector groups bright pixels into blobs and prefers the widest one
    near the horizon rather than the single brightest pixel.
    """
    small = img.convert("RGB").resize((160, 90), BILINEAR)
    rgb = np.asarray(small, dtype=np.float32)
    a = rgb.max(axis=2)
    # Reject saturated color (red tendrils, lava, UI); keep white/blue light.
    sat = (rgb.max(axis=2) - rgb.min(axis=2)) / np.maximum(rgb.max(axis=2), 1.0)
    white = sat < 0.30
    # Distant scene only: skip the sky strip and the HUD-heavy bottom third.
    roi = a[8:56, :]
    white_roi = white[8:56, :]
    mask = np.ones_like(roi)
    mask[:, :36] = 0.0          # HUD disc
    mask[46:, 55:125] = 0.0     # character and near-camera floor
    mask = mask.astype(bool) & white_roi
    vals = roi[mask > 0]
    if vals.size == 0:
        return None
    threshold = max(120.0, float(np.percentile(vals, 96.0)))
    bright = (roi >= threshold) & (mask > 0)
    if int(bright.sum()) < 10:
        return None

    visited = np.zeros_like(bright, dtype=bool)
    best: tuple[float, float, int, int] | None = None
    height, width = bright.shape
    for sy in range(height):
        for sx in range(width):
            if not bright[sy, sx] or visited[sy, sx]:
                continue
            stack = [(sy, sx)]
            visited[sy, sx] = True
            xs: list[int] = []
            ys: list[int] = []
            while stack:
                y, x = stack.pop()
                xs.append(x)
                ys.append(y)
                for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    ny, nx = y + dy, x + dx
                    if (0 <= ny < height and 0 <= nx < width and bright[ny, nx]
                            and not visited[ny, nx]):
                        visited[ny, nx] = True
                        stack.append((ny, nx))
            if len(xs) < 12:
                continue
            span = max(xs) - min(xs) + 1
            mean_y = sum(ys) / len(ys)
            # Prefer wide blobs, mildly prefer ones around the horizon.
            score = span * (1.0 + 0.5 * max(0.0, 1.0 - abs(mean_y - height * 0.5) / height))
            if best is None or score > best[0]:
                best = (score, sum(xs) / len(xs), span, len(xs))
    if best is None:
        return None
    _, cx, span, area = best
    return cx / width - 0.5, span / width, int(area)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("seconds", type=float, nargs="?", default=300.0)
    ap.add_argument("--input-file", default="/tmp/kilo/th_input2")
    ap.add_argument("--display", default=":99")
    ap.add_argument("--screenshot", default="/tmp/kilo/nav_frame.png")
    ap.add_argument("--period", type=float, default=0.35)
    args = ap.parse_args()

    input_path = Path(args.input_file)
    shot = Path(args.screenshot)
    deadline = time.time() + args.seconds
    last_gray: np.ndarray | None = None
    stuck_ticks = 0
    mode = "forward"
    mode_until = 0.0
    last_report = 0.0

    print(f"auto-navigate for {args.seconds:.0f}s writing {input_path}", flush=True)
    while time.time() < deadline:
        img = capture(args.display, shot)
        if img is None:
            time.sleep(0.2)
            continue
        gray = np.asarray(img.resize((160, 90), BILINEAR), dtype=np.float32)
        target = bright_target(img)

        if last_gray is not None:
            diff = float(np.mean(np.abs(gray - last_gray)))
        else:
            diff = 10.0
        last_gray = gray

        now = time.time()
        if mode == "forward":
            if diff < STUCK_PIXEL_DIFF:
                stuck_ticks += 1
            else:
                stuck_ticks = 0
            if stuck_ticks >= 5:
                mode, mode_until, stuck_ticks = "back", now + 1.1, 0
            elif target is not None and abs(target[0]) > 0.42 and target[1] < 0.30:
                # Target is far off-axis; rotate in place toward it.
                mode, mode_until = "turn", now + 0.6
            else:
                lx = 0
                if target is not None and abs(target[0]) > DEADBAND:
                    lx = int(max(-1.0, min(1.0, target[0] / 0.6)) * 0x6000)
                write_state(input_path, 0, lx, FORWARD)
        elif mode == "turn":
            lx = -STRAFE if (target is not None and target[0] > 0) else STRAFE
            write_state(input_path, 0, lx, 0)
            if now >= mode_until:
                mode = "forward"
        elif mode == "back":
            write_state(input_path, 0, 0, -FORWARD)
            if now >= mode_until:
                mode, mode_until = "strafe", now + 0.8
        elif mode == "strafe":
            write_state(input_path, 0, STRAFE, 0)
            if now >= mode_until:
                mode = "forward"

        if now - last_report > 5.0:
            tx = f"{target[0]:+.2f}/{target[1]:.2f}/{target[2]}" if target else "none"
            print(f"t={args.seconds - (deadline - now):5.0f}s mode={mode:6s} "
                  f"target={tx} diff={diff:4.1f} stuck={stuck_ticks}", flush=True)
            last_report = now
        time.sleep(args.period)

    write_state(input_path, 0, 0, 0)
    print("auto-navigate finished", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
