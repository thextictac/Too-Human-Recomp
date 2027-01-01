#!/usr/bin/env python3
"""Autopilot client for an interactive Too Human playtest session.

Talks to a live `tools/playtest.py session` through its FIFO/state files, the
same way drive.py does, but adds robust closed-loop movement and combat so a
route can be played by world coordinates instead of blind stick guesses.

Movement model
--------------
Input is camera-relative. Probe both axes, reuse the measured response while
the pawn makes progress, and recalibrate after camera drift or a speed change.
A stalled leg has two recovery attempts before returning control to the caller.

The autopilot only *walks* the level. Teleport is provided for emergency
un-sticking, not for skipping content, so encounters/cutscenes/transitions
still fire the way they would in normal play.

Usage examples
--------------
  # one-shot goto (walks, does not teleport)
  python3 tools/playtest_autopilot.py --base /tmp/kilo/p20 goto -15800 -58000

  # stitch waypoints, tolerating intermediate points
  python3 tools/playtest_autopilot.py --base /tmp/kilo/p20 follow -17000 -61000 -15800 -56000

  # utilities
  python3 tools/playtest_autopilot.py --base /tmp/kilo/p20 shot
  python3 tools/playtest_autopilot.py --base /tmp/kilo/p20 fire --polls 120
  python3 tools/playtest_autopilot.py --base /tmp/kilo/p20 state

Library:
  from playtest_autopilot import Session
  s = Session("/tmp/kilo/p20/run", "/tmp/kilo/p20/stdin", "/tmp/kilo/p20/out.log")
  s.go_to(-15800, -58000, tol=100)
  s.fire(polls=90)
  s.interact()
  s.save()
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

STEP_STATUSES = ("step", "action_failed", "invalid")


class YawTimeout(RuntimeError):
    """The pawn kept turning despite a valid pose request."""


class Session:
    def __init__(self, run: str | os.PathLike, fifo: str | os.PathLike,
                 out: str | os.PathLike):
        self.run = Path(run)
        self.fifo = Path(fifo)
        self.out = Path(out)
        self._fh = None
        self._last_drive = None
        self.last_crossing = None

    # ---- IO plumbing -----------------------------------------------------
    @staticmethod
    def _events(log):
        while True:
            offset = log.tell()
            line = log.readline()
            if not line.endswith(b"\n"):
                # A writer may still be finishing this line. Retry it on the next poll.
                log.seek(offset)
                return
            try:
                event = json.loads(line)
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if isinstance(event, dict):
                yield event

    def _write(self, step):
        line = json.dumps(step) + "\n"
        for attempt in range(3):
            try:
                if self._fh is None:
                    self._fh = os.fdopen(os.open(self.fifo, os.O_WRONLY | os.O_NONBLOCK), "w")
                self._fh.write(line)
                self._fh.flush()
                return
            except (BrokenPipeError, OSError):
                try:
                    self._fh.close()
                except Exception:
                    pass
                self._fh = None
                time.sleep(0.05)
        raise SystemExit("could not write to playtest FIFO")

    def send(self, step, timeout_extra=0.0, verbose=False):
        self._last_drive = None
        try:
            offset = self.out.stat().st_size
        except FileNotFoundError:
            offset = 0
        self._write(step)
        polls = int(step.get("polls") or 0)
        timeout = (45 + polls / 8.0 + float(step.get("delay_before") or 0)
                   + float(step.get("wait") or 0) + float(step.get("timeout") or 0)
                   + timeout_extra)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                with self.out.open("rb") as log:
                    log.seek(offset)
                    for event in self._events(log):
                        if event.get("status") in ("failed", "complete"):
                            raise RuntimeError(event.get("error", "playtest session ended"))
                        if event.get("status") in STEP_STATUSES:
                            if verbose:
                                print(json.dumps(self.summary(event)), flush=True)
                            return event
                    offset = log.tell()
            except FileNotFoundError:
                pass
            time.sleep(0.08)
        raise SystemExit("timed out waiting for playtest step ack")

    @staticmethod
    def summary(ev):
        ps = ev.get("player_state") or {}
        pos = ps.get("position")
        return {
            "status": ev.get("status", ps.get("status")),
            "sample_age_seconds": ps.get("sample_age_seconds"),
            "yaw_deg": ps.get("yaw_deg"),
            "position": [round(v, 1) for v in pos] if pos else None,
            "health": ps.get("health"), "map": ps.get("checkpoint_map"),
            "flags": ps.get("game_flags"), "screenshot": ev.get("screenshot"),
            **{k: ev[k] for k in ("outcome", "error", "saved_files", "save_verification", "flag")
               if k in ev},
        }

    # ---- state -----------------------------------------------------------
    def player(self):
        try:
            with (self.run / "player-state.json").open() as file:
                state = json.load(file)
                state["sample_age_seconds"] = round(max(0, time.time() - os.fstat(file.fileno()).st_mtime), 3)
                return state
        except (OSError, ValueError, TypeError):
            return {}

    def pos(self):
        state = self.player()
        if state.get("status") != "playing" or state.get("sample_age_seconds", math.inf) > 1:
            return None
        p = state.get("position")
        return tuple(p) if p else None

    def st(self):
        return self.player().get("status")

    def map(self):
        return self.player().get("checkpoint_map")

    def flags(self):
        return self.player().get("game_flags") or []

    def actors(self):
        return self.player().get("actors") or []

    def shot(self):
        # Work back from EOF. Long runs can have tens of thousands of steps,
        # and milestone mode may leave many steps between captures.
        try:
            with self.out.open("rb") as log:
                end = log.seek(0, os.SEEK_END)
                tail = b""
                at_eof = True
                while end:
                    start = max(0, end - 65536)
                    log.seek(start)
                    lines = (log.read(end - start) + tail).split(b"\n")
                    tail = lines.pop(0) if start else b""
                    if at_eof and lines:
                        lines.pop()  # empty or an uncommitted final line
                        at_eof = False
                    for line in reversed(lines):
                        if b'"screenshot"' not in line:
                            continue
                        try:
                            event = json.loads(line)
                        except (ValueError, UnicodeDecodeError):
                            continue
                        if isinstance(event, dict) and event.get("screenshot"):
                            return event["screenshot"]
                    end = start
        except FileNotFoundError:
            pass
        return None

    def cells(self):
        """Destructible actors (energy cells) reported by the telemetry build."""
        return self.player().get("cells") or []

    def flag_count(self):
        try:
            return int(self.player().get("flag_count"))
        except Exception:
            return len(self.flags())

    # ---- low-level input -------------------------------------------------
    def move(self, lx=0, ly=0, rx=0, ry=0, lt=0, rt=0, buttons=None, polls=20,
             timeout=None):
        polls = int(polls)
        step = {"polls": polls}
        for k, v in (("lx", lx), ("ly", ly), ("rx", rx), ("ry", ry),
                     ("lt", lt), ("rt", rt)):
            if v:
                step[k] = int(v)
        if buttons:
            step["buttons"] = buttons
        # Always send an explicit timeout: the runner default (max(20, polls/15))
        # closes the game when guest fps drops below ~1 poll per second. Allow
        # room for slow hosts while still bounding a wedged controller.
        step["timeout"] = int(timeout) if timeout is not None else int(max(25, polls / 1.5))
        return self.send(step)

    def _move_position(self, **input_fields):
        event = self.move(**input_fields)
        observed = event.get("player_state") or {}
        sequence = observed.get("sequence")
        if sequence is None or observed.get("status") != "playing":
            return None
        # A controller ack can arrive before the next native position sample.
        deadline = time.monotonic() + 1
        while time.monotonic() < deadline:
            state = self.player()
            if state.get("sequence", -1) > sequence:
                position = state.get("position")
                if (state.get("status") != "playing" or not position
                        or state.get("pawn") != observed.get("pawn")
                        or state.get("checkpoint_map") != observed.get("checkpoint_map")
                        or state.get("sample_age_seconds", math.inf) > 1):
                    return None
                return tuple(position)
            time.sleep(0.05)
        return None

    def tap(self, button, polls=5):
        return self.move(buttons=[button], polls=polls)

    def interact(self):
        return self.tap("a")

    def recenter(self):
        """Tap LB to snap the follow camera behind the pawn (controls: LB tap)."""
        return self.move(buttons=["lb"], polls=6)

    def free_look(self, rx=0, ry=0, polls=10):
        """Hold LB + right stick to free-look the camera (pitch/yaw).

        The on-screen control scheme binds LB-hold + Right Stick to free look;
        use a positive ry to pitch the camera upward (e.g. toward elevated
        destructible energy cells). Release LB to return to the follow camera.
        """
        return self.move(rx=rx, ry=ry, buttons=["lb"], polls=polls)

    def fire(self, polls=90, face_lx=0):
        return self.move(rt=255, lx=face_lx, polls=polls)

    def melee(self, n=4, light=True):
        """Melee = right-stick flicks (ry/rx), not the face buttons."""
        ev = None
        for i in range(n):
            ry = 26000 if i % 2 == 0 else -26000
            ev = self.move(ry=ry, polls=14)
        return ev

    def save(self):
        return self.send({"action": "save"}, timeout_extra=30)

    def _pose_command(self, command):
        self._last_drive = None
        path = self.run / "teleport"
        tmp = path.with_suffix(".next")
        tmp.write_text(command + "\n")
        tmp.replace(path)
        # Pose requests bypass the controller stream. Preserve their timing
        # so a replay compiler can identify gaps in a controller-only route.
        with (self.run / "poses.jsonl").open("a") as log:
            log.write(json.dumps({"recorded_at": time.time(), "command": command}) + "\n")

    def _pose(self):
        state = self.player()
        if (state.get("status") != "playing" or not state.get("position")
                or state.get("yaw_deg") is None or "sequence" not in state
                or state.get("sample_age_seconds", math.inf) > 2):
            raise RuntimeError("need a live player and a build with yaw_deg telemetry")
        return state

    def _turn(self, state, degrees, prefix="face", settle=0):
        if not math.isfinite(degrees):
            raise ValueError("expected finite yaw")
        self._pose_command(f"{prefix} {degrees % 360}")
        sequence = state["sequence"]
        time.sleep(settle)
        deadline = time.monotonic() + 4
        matches = 0
        while time.monotonic() < deadline:
            current = self._pose()
            if current.get("pawn") != state.get("pawn"):
                raise RuntimeError("player changed while turning")
            if current["sequence"] > sequence:
                sequence = current["sequence"]
                error = math.remainder(current["yaw_deg"] - degrees, 360)
                matches = matches + 1 if abs(error) <= 1 else 0
                if matches >= 2:
                    return current
            time.sleep(.05)
        raise YawTimeout(f"yaw did not settle at {degrees % 360:.1f} degrees")

    def face_toward(self, x, y):
        state = self._pose()
        px, py, _ = state["position"]
        if (x, y) == (px, py) or not all(map(math.isfinite, (x, y))):
            raise ValueError("expected a distinct finite target")
        return self._turn(state, math.degrees(math.atan2(y - py, x - px)))

    def teleport(self, x, y, z, settle=1.3, *, yaw_deg=None):
        if not all(map(math.isfinite, (x, y, z))):
            raise ValueError("expected finite coordinates")
        command = f"{x} {y} {z}"
        if yaw_deg is not None:
            return self._turn(self._pose(), yaw_deg, command, settle)
        self._pose_command(command)
        time.sleep(settle)

    # ---- movement --------------------------------------------------------
    @staticmethod
    def _solve(vr, vf, tx, ty):
        det = vr[0] * vf[1] - vf[0] * vr[1]
        if abs(det) < 1e-9:
            return None
        a = (tx * vf[1] - ty * vf[0]) / det
        b = (-tx * vr[1] + ty * vr[0]) / det
        n = math.hypot(a, b)
        if n < 1e-9:
            return None
        return a / n, b / n

    def _axis_basis(self, probe=7, S=24000):
        """World delta per +S stick for lx and ly (differential), robust to drift."""
        probe = max(1, int(probe))
        p0 = self.pos()
        # Never drive probes blind: a missing position makes the basis
        # unusable (and moving without telemetry can run the pawn off course).
        if not p0:
            return None
        pxp = self._move_position(lx=S, polls=probe)
        if not pxp:
            return None
        pxn = self._move_position(lx=-S, polls=probe)
        if not pxn:
            return None
        pyp = self._move_position(ly=S, polls=probe)
        if not pyp:
            return None
        pyn = self._move_position(ly=-S, polls=probe)
        if not pyn:
            return None
        # Probes are consecutive. Subtract the two displacements, not
        # their endpoints (which measures only the return leg).
        def axis(start, peak, end):
            return tuple(((peak[i] - start[i]) - (end[i] - peak[i])) / (2 * S)
                         for i in (0, 1))

        vr, vf = axis(p0, pxp, pxn), axis(pxn, pyp, pyn)
        right, forward = math.hypot(*vr), math.hypot(*vf)
        # Reject sub-unit jitter and probes sliding along the same wall.
        if min(right, forward) * S < 1 or abs(vr[0]*vf[1] - vr[1]*vf[0]) < .25*right*forward:
            return None
        return vr, vf

    @staticmethod
    def _bounded_crossing(start, end, tx, ty, radius, start_distance):
        """Whether a drive segment crossed a waypoint with bounded overshoot."""
        sx, sy = start[0], start[1]
        ex, ey = end[0], end[1]
        vx, vy = ex - sx, ey - sy
        length = math.hypot(vx, vy)
        if length < 1e-9:
            return False
        ux, uy = tx - sx, ty - sy
        along = (ux * vx + uy * vy) / length
        if along <= 0:
            return False
        on_segment = min(length, along)
        closest = math.hypot(ux - vx / length * on_segment,
                             uy - vy / length * on_segment)
        if closest > radius:
            return False
        overshoot = max(0.0, length - along)
        end_distance = math.hypot(ex - tx, ey - ty)
        return (end_distance < start_distance
                and overshoot <= max(2.0 * radius, 0.5 * start_distance))

    def go_to(self, tx, ty, tol=90.0, max_cycles=40, buzz=None, verbose=True,
              jump=False, max_polls=16, allow_crossing=False):
        """Walk to world XY. Recalibrate on drift and bound wall/oscillation recovery."""
        self.last_crossing = None
        if not all(map(math.isfinite, (tx, ty, tol))) or tol <= 0 or max_polls < 1:
            raise ValueError("expected finite coordinates, positive tolerance and poll limit")
        burst = min(20, int(max_polls))
        probe = min(7, burst)
        basis = None
        previous, self._last_drive = self._last_drive, None
        if previous:
            # A waypoint plan issues consecutive short go_to calls. Reuse a
            # measured basis only for adjacent calls with no intervening inputs.
            stamp, last_pos, last_probe, last_basis = previous
            here = self.pos()
            if (probe == last_probe and time.monotonic() - stamp < 1
                    and here and math.dist(here, last_pos) < 80):
                basis = last_basis
        peak_speed = 0
        best = math.inf
        failed_probes = stale_cycles = recoveries = 0
        progress_eps = max(.5, min(2., tol * .05))

        def stop(reason):
            if verbose:
                print(f"go_to: giving up: {reason}", flush=True)
            return False

        for cycle in range(max_cycles):
            p = self.pos()
            if not p:
                return stop("no fresh player position")
            dist = math.hypot(tx - p[0], ty - p[1])
            if verbose:
                print(f"go_to c{cycle} pos=({p[0]:.0f},{p[1]:.0f},{p[2]:.0f}) "
                      f"dist={dist:.0f}", flush=True)
            if dist <= tol:
                if basis is not None:
                    self._last_drive = previous
                return True
            if basis is None:
                basis = self._axis_basis(probe=probe)
                p = self.pos()
                if not p:
                    return stop("lost player during calibration")
                dist = math.hypot(tx - p[0], ty - p[1])
                if dist <= tol:
                    return True
                if basis is None:
                    failed_probes += 1
                    if failed_probes >= 3:
                        return stop("no progress after three calibration attempts")
                    self.move(buttons=["lb"], polls=min(burst, 6))
                    continue
                failed_probes = 0
                peak_speed = 0
            best = min(best, dist)
            dx, dy = tx - p[0], ty - p[1]
            aim = self._solve(*basis, dx / dist, dy / dist)
            if not aim:
                return stop("degenerate movement basis")
            a, b = aim
            # A fast ramp can carry the pawn 700+ units in 16 polls. Bound
            # the burst to the measured speed and scale the final poll so a
            # short leg lands inside tolerance instead of overshooting.
            vr, vf = basis
            speed = math.hypot(a*vr[0] + b*vf[0], a*vr[1] + b*vf[1]) * 32000 / probe
            estimate = max(speed, peak_speed, 1.0)
            goal = dist - tol * 0.25
            polls = min(burst, max(1, math.ceil(goal / estimate)))
            scale = min(1.0, goal / (polls * estimate))
            scale = max(scale, 1.0 / 32000)
            btn = ["a"] if jump and cycle % 2 == 0 else None
            moved = self._move_position(lx=int(round(a * 32000 * scale)),
                                        ly=int(round(b * 32000 * scale)),
                                        polls=polls, buttons=btn)
            if not moved:
                return stop("lost telemetry during drive")
            remaining = math.hypot(tx - moved[0], ty - moved[1])
            mx, my = moved[0] - p[0], moved[1] - p[1]
            displacement = math.hypot(mx, my)
            along = (mx * dx + my * dy) / dist
            stalled = displacement < min(3.0, max(0.5, goal * 0.25))
            rate = along / (polls * max(scale, 0.05))
            if stalled or along < .6 * displacement or rate < .35 * peak_speed:
                basis = None
            self._last_drive = (time.monotonic(), moved, probe, basis) if basis else None
            if remaining <= tol:
                return True
            if allow_crossing and self._bounded_crossing(p, moved, tx, ty, tol, dist):
                self.last_crossing = tuple(moved)
                return True
            peak_speed = max(peak_speed, rate)
            if remaining <= best - progress_eps:
                best = remaining
                stale_cycles = recoveries = 0
                continue
            stale_cycles += 1
            if not stalled and stale_cycles < 2:
                continue
            if recoveries >= 2:
                return stop(f"no net progress/oscillation after two recoveries, dist={remaining:.0f}")
            # Try opposite sides on consecutive failures. Re-check after
            # each input so a transition or successful strafe stops recovery.
            side = 1 if recoveries == 0 else -1
            recoveries += 1
            if verbose:
                print(f"go_to: recovery {recoveries}/2, dist={remaining:.0f}", flush=True)
            for command in (dict(lx=int(-b * 26000 * side), ly=int(a * 26000 * side),
                                 polls=min(burst, 12)),
                            dict(lx=int(a * 32000), ly=int(b * 32000), polls=burst)):
                moved = self._move_position(**command)
                if not moved:
                    return stop("lost telemetry during recovery")
                if math.hypot(tx - moved[0], ty - moved[1]) <= tol:
                    return True
            stale_cycles = 0
            basis = None
            self._last_drive = None
        return stop(f"cycle limit ({max_cycles}) reached")

    def follow(self, points, tol=110.0, via_tol=None, **kw):
        """Walk through a list of (x,y) waypoints. via_tol relaxes intermediate legs."""
        if via_tol is not None and (not math.isfinite(via_tol) or via_tol <= 0):
            raise ValueError("via_tol must be finite and positive")
        points = list(points)
        n = len(points)
        allow_crossing = kw.pop("allow_crossing", True)
        for i, (x, y) in enumerate(points):
            final = i == n - 1
            leg_tol = tol if final else (via_tol if via_tol is not None else max(tol, 160))
            print(f"follow leg {i + 1}/{n} -> ({x},{y}) tol={leg_tol}", flush=True)
            # Intermediate waypoints may be crossed within the relaxed radius;
            # the final waypoint always requires strict endpoint tolerance.
            ok = self.go_to(x, y, tol=leg_tol,
                            allow_crossing=allow_crossing and not final, **kw)
            if not ok:
                print(f"  leg {i + 1} not reached", flush=True)
                return False
        return True

    # ---- combat ----------------------------------------------------------
    # Friendly/companion vts that must never be treated as targets.
    FRIENDLY_VTS = {0x821c6358, 0x821d1588}
    # 0x82196c70 is ATH1GoblinMeleePawn__Exploding (an active, damageable Ice
    # Forest arena enemy), not an inert finisher prop; keep it targetable so
    # gate waves that include it can actually be cleared.
    IGNORE_VTS = set()

    @classmethod
    def _targets(cls, state, radius):
        p = state.get("position")
        if not p or not math.isfinite(radius) or radius <= 0:
            return []
        return sorted(
            (a for a in state.get("actors", []) if not a.get("player")
             and a.get("hp", 0) > 0 and a.get("vt") not in cls.FRIENDLY_VTS | cls.IGNORE_VTS
             and math.hypot(a["x"] - p[0], a["y"] - p[1]) <= radius),
            key=lambda a: math.hypot(a["x"] - p[0], a["y"] - p[1]))

    def hostiles(self, radius=4000.0):
        return self._targets(self.player(), radius)

    def nearby(self, radius=4000.0):
        """Compact bearings for one sample, including its age for offline inspection."""
        state = self.player()
        report = {k: state.get(k) for k in ("status", "sample_age_seconds", "sequence",
                                            "checkpoint_map", "position", "yaw_deg",
                                            "health", "max_health", "damage_events")}
        if not state.get("position"):
            return report
        x, y, z = state["position"]

        def describe(a):
            dx, dy = a["x"] - x, a["y"] - y
            return {"vt": hex(a["vt"]), "ptr": hex(a["ptr"]), "hp": a["hp"],
                    "xy": [round(a["x"]), round(a["y"])], "range_xy": round(math.hypot(dx, dy)),
                    "dz": round(a["z"] - z), "yaw": round(math.degrees(math.atan2(dy, dx)) % 360, 1),
                    **{k: a[k] for k in ("max", "damage_884", "damage_c64", "mask") if k in a}}

        report["hostiles"] = [describe(a) for a in self._targets(state, radius)]
        report["cells"] = [describe(a) for a in state.get("cells", [])
                           if math.hypot(a["x"] - x, a["y"] - y) <= radius]
        return report

    def _combat_state(self, after=None):
        deadline = time.monotonic() + 1
        while True:
            state = self.player()
            if (state.get("status") != "playing" or not state.get("position")
                    or state.get("sample_age_seconds", math.inf) > 1
                    or not state.get("pawn") or "sequence" not in state
                    or not any(a.get("player") and a.get("ptr") == state["pawn"]
                               for a in state.get("actors", []))):
                raise RuntimeError("need fresh playing telemetry with a local actor")
            if after is None or state["sequence"] > after:
                return state
            if time.monotonic() >= deadline:
                raise RuntimeError("combat telemetry stopped advancing")
            time.sleep(.05)

    def _after_input(self, event):
        observed = event.get("player_state") or {}
        if event.get("status") != "step" or "sequence" not in observed:
            raise RuntimeError(event.get("error", "missing combat input acknowledgement"))
        return self._combat_state(observed["sequence"])

    def track(self, vt, *, ptr=None, rounds=20, polls=30, radius=3500.0):
        """Track one identity. Only hp_dropped confirms observed damage."""
        if not (1 <= rounds <= 120 and 1 <= polls <= 60 and 0 < radius < math.inf):
            raise ValueError("use 1..120 rounds, 1..60 polls and a positive finite radius")
        state = self._combat_state()
        actor = next((a for a in self._targets(state, radius)
                      if a["vt"] == vt and (ptr is None or a["ptr"] == ptr)), None)
        if not actor:
            if ptr is not None:
                return {"outcome": "target_unavailable", "vt": hex(vt), "ptr": hex(ptr),
                        "shots": 0, "position": state["position"]}
            raise RuntimeError(f"no live hostile {vt:#x} in range")
        ptr, hp = actor["ptr"], actor["hp"]
        pawn, checkpoint = state["pawn"], state.get("checkpoint_map")
        shots = retries = 0

        def report(outcome):
            return {"outcome": outcome, "vt": hex(vt), "ptr": hex(ptr), "shots": shots,
                    "initial_hp": hp, "hp": actor["hp"] if actor else None,
                    "position": state["position"], "yaw_retries": retries}

        def current(sample):
            if sample.get("pawn") != pawn or sample.get("checkpoint_map") != checkpoint:
                raise RuntimeError("player or map changed while tracking")
            return next((a for a in sample["actors"] if a.get("ptr") == ptr
                         and a.get("vt") == vt and not a.get("player")), None)

        def observe(sample, *, fired=False):
            nonlocal actor, state
            state = sample
            actor = current(state)
            if actor is None:
                state = self._combat_state(state["sequence"])
                actor = current(state)
                if actor is None:
                    return report("probable_kill" if fired else "target_lost")
            if actor["hp"] < hp:
                return report("hp_dropped")
            return None

        def aim():
            x, y, _ = state["position"]
            dx, dy = actor["x"] - x, actor["y"] - y
            if 0 < math.hypot(dx, dy) <= radius:
                return math.degrees(math.atan2(dy, dx))
            return None

        for _ in range(rounds):
            while True:
                yaw = aim()
                if yaw is None:
                    return report("out_of_range")
                try:
                    turned = self._turn(state, yaw)
                except YawTimeout:
                    if result := observe(self._combat_state(state["sequence"])):
                        return result
                    if retries:
                        return report("yaw_unsettled")
                    retries += 1
                    if result := observe(self._after_input(self.recenter())):
                        return result
                    continue
                break
            if result := observe(turned):
                return result
            if result := observe(self._after_input(self.recenter())):
                return result
            yaw = aim()
            if yaw is None or abs(math.remainder(yaw - state["yaw_deg"], 360)) > 15:
                continue
            event = self.fire(polls=polls)
            shots += 1
            if result := observe(self._after_input(event), fired=True):
                return result
        return report("no_damage")

    def _fight(self, radius, max_rounds, verbose, melee_range, polls):
        if not 0 < radius < math.inf or max_rounds < 1:
            raise ValueError("expected positive radius and rounds")
        state = self._combat_state()
        pawn = state["pawn"]
        for r in range(max_rounds + 1):
            if state["pawn"] != pawn:
                raise RuntimeError("player changed during combat")
            hs = self._targets(state, radius)
            if not hs:
                return True
            if r == max_rounds:
                return False
            p, nearest = state["position"], hs[0]
            d = math.hypot(nearest["x"] - p[0], nearest["y"] - p[1])
            if verbose and r % 4 == 0:
                print(f"fight r{r} n={len(hs)} near hp={nearest['hp']} d={d:.0f}", flush=True)
            if d < melee_range:
                event = self.move(rt=255, ry=26000 if r % 2 == 0 else -26000, polls=14)
            else:
                event = self.fire(polls=polls)
            state = self._after_input(event)

    def fight_nearby(self, radius=2000.0, max_rounds=40, verbose=True):
        return self._fight(radius, max_rounds, verbose, 200, 16)

    def clear_hostiles(self, radius=3500.0, max_rounds=30, verbose=True):
        return self._fight(radius, max_rounds, verbose, 260, 18)


def build_session_from_args(args):
    base = Path(args.base)
    return Session(base / "run", base / "stdin", base / "out.log")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default=os.environ.get("BASE", "/tmp/kilo/p1"),
                    help="playtest session directory (contains run/, stdin, out.log)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("goto")
    g.add_argument("x", type=float); g.add_argument("y", type=float)
    g.add_argument("--tol", type=float, default=90.0)
    g.add_argument("--cycles", type=int, default=40)
    g.add_argument("--max-polls", type=int, default=16)

    f = sub.add_parser("follow")
    f.add_argument("coords", type=float, nargs="+", help="x y x y ...")
    f.add_argument("--tol", type=float, default=110.0)
    f.add_argument("--via-tol", type=float, default=None)
    f.add_argument("--max-polls", type=int, default=16)

    sub.add_parser("state")
    tap = sub.add_parser("tap", help="press one controller button, e.g. start or a")
    tap.add_argument("button")
    tap.add_argument("--polls", type=int, default=7)
    nearby = sub.add_parser("nearby", help="show nearby actors and cells with range and bearing")
    nearby.add_argument("--radius", type=float, default=4000)
    track = sub.add_parser("track", help="face a moving hostile, recenter and fire until HP drops")
    track.add_argument("vt", type=lambda value: int(value, 0), help="actor vtable, e.g. 0x821ab850")
    track.add_argument("--ptr", type=lambda value: int(value, 0), help="exact actor pointer from nearby")
    track.add_argument("--rounds", type=int, default=20)
    track.add_argument("--polls", type=int, default=30)
    track.add_argument("--radius", type=float, default=3500)
    shot = sub.add_parser("shot")
    shot.add_argument("--fresh", action="store_true", help="capture a fresh frame in the live session")
    sub.add_parser("save")
    sub.add_parser("recenter")

    fh = sub.add_parser("fire"); fh.add_argument("--polls", type=int, default=90)
    mh = sub.add_parser("melee"); mh.add_argument("-n", type=int, default=4)
    ch = sub.add_parser("clear"); ch.add_argument("--radius", type=float, default=3500)
    ch.add_argument("--rounds", type=int, default=30)
    it = sub.add_parser("interact")

    t = sub.add_parser("tp")
    t.add_argument("x", type=float); t.add_argument("y", type=float); t.add_argument("z", type=float)

    t.add_argument("--yaw", type=float, help="world degrees from +X toward +Y")
    face = sub.add_parser("face", help="turn in place toward world X Y")
    face.add_argument("x", type=float)
    face.add_argument("y", type=float)

    args = ap.parse_args()
    s = build_session_from_args(args)

    if args.cmd == "goto":
        ok = s.go_to(args.x, args.y, tol=args.tol, max_cycles=args.cycles,
                     max_polls=args.max_polls)
        print("reached" if ok else "not reached")
        return int(not ok)
    elif args.cmd == "follow":
        coords = args.coords
        if len(coords) % 2:
            ap.error("follow requires complete X Y pairs")
        pts = list(zip(coords[0::2], coords[1::2]))
        ok = s.follow(pts, tol=args.tol, via_tol=args.via_tol,
                      max_polls=args.max_polls)
        print("reached" if ok else "not reached")
        return int(not ok)
    elif args.cmd == "nearby":
        print(json.dumps(s.nearby(args.radius)))
    elif args.cmd == "tap":
        event = s.tap(args.button, polls=args.polls)
        print(json.dumps(Session.summary(event)))
        return int(event.get("status") != "step")
    elif args.cmd == "track":
        report = s.track(args.vt, ptr=args.ptr, rounds=args.rounds, polls=args.polls, radius=args.radius)
        print(json.dumps(report))
        return int(report["outcome"] not in ("hp_dropped", "probable_kill", "yaw_unsettled"))
    elif args.cmd == "state":
        print(json.dumps(Session.summary({"player_state": s.player()}), indent=1))
    elif args.cmd == "shot":
        print(s.send({"observe": True}).get("screenshot") if args.fresh else s.shot())
    elif args.cmd == "save":
        event = s.save()
        print(json.dumps(Session.summary(event)))
        return int(event.get("status") != "step")
    elif args.cmd == "recenter":
        print(json.dumps(Session.summary(s.recenter())))
    elif args.cmd == "fire":
        print(json.dumps(Session.summary(s.fire(polls=args.polls))))
    elif args.cmd == "melee":
        print(json.dumps(Session.summary(s.melee(n=args.n))))
    elif args.cmd == "clear":
        ok = s.clear_hostiles(radius=args.radius, max_rounds=args.rounds)
        print("cleared" if ok else "hostiles remain")
        return int(not ok)
    elif args.cmd == "interact":
        print(json.dumps(Session.summary(s.interact())))
    elif args.cmd in ("tp", "face"):
        try:
            if args.cmd == "face":
                s.face_toward(args.x, args.y)
            else:
                s.teleport(args.x, args.y, args.z, yaw_deg=args.yaw)
        except (ValueError, RuntimeError) as exc:
            ap.error(str(exc))
        print(json.dumps(Session.summary({"player_state": s.player()})))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, ValueError) as exc:
        sys.exit(str(exc))
