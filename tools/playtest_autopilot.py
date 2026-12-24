#!/usr/bin/env python3
"""Autopilot client for an interactive Too Human playtest session.

Talks to a live `tools/playtest.py session` through its FIFO/state files, the
same way drive.py does, but adds robust closed-loop movement and combat so a
route can be played by world coordinates instead of blind stick guesses.

Movement model
--------------
Input is camera-relative, and the follow camera drifts. Each navigation cycle
we re-measure the world-space response of the two stick axes (+lx and +ly) by
differential probing, build the 2x2 basis that maps stick->world, invert it to
aim a stick vector at the target, and commit a burst. Progress is checked every
cycle; a stall triggers recovery (strafe, then a jump-forward, then backpedal).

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


class Session:
    def __init__(self, run: str | os.PathLike, fifo: str | os.PathLike,
                 out: str | os.PathLike):
        self.run = Path(run)
        self.fifo = Path(fifo)
        self.out = Path(out)
        self._fh = None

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
            "yaw_deg": ps.get("yaw_deg"),
            "position": [round(v, 1) for v in pos] if pos else None,
            "health": ps.get("health"), "map": ps.get("checkpoint_map"),
            "flags": ps.get("game_flags"), "screenshot": ev.get("screenshot"),
            **{k: ev[k] for k in ("outcome", "error", "saved_files", "flag")
               if k in ev},
        }

    # ---- state -----------------------------------------------------------
    def player(self):
        try:
            return json.loads((self.run / "player-state.json").read_text())
        except Exception:
            return {}

    def pos(self):
        p = self.player().get("position")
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
        screenshot = None
        try:
            with self.out.open("rb") as log:
                for event in self._events(log):
                    if event.get("screenshot"):
                        screenshot = event["screenshot"]
        except FileNotFoundError:
            pass
        return screenshot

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
        if sequence is None:
            return None
        # A controller ack can arrive before the next native position sample.
        deadline = time.monotonic() + 1
        while time.monotonic() < deadline:
            state = self.player()
            if state.get("sequence", -1) > sequence:
                position = state.get("position")
                return tuple(position) if state.get("status") == "playing" and position else None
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
        return self.send({"action": "save"}, timeout_extra=10)

    def _pose_command(self, command):
        path = self.run / "teleport"
        tmp = path.with_suffix(".next")
        tmp.write_text(command + "\n")
        tmp.replace(path)

    def _pose(self):
        state = self.player()
        if (state.get("status") != "playing" or not state.get("position")
                or state.get("yaw_deg") is None or "sequence" not in state
                or time.time() - (self.run / "player-state.json").stat().st_mtime > 2):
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
        raise RuntimeError(f"yaw did not settle at {degrees % 360:.1f} degrees")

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
        p0 = self.pos()
        pxp = self._move_position(lx=S, polls=probe)
        pxn = self._move_position(lx=-S, polls=probe)
        pyp = self._move_position(ly=S, polls=probe)
        pyn = self._move_position(ly=-S, polls=probe)
        if not all((p0, pxp, pxn, pyp, pyn)):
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

    def go_to(self, tx, ty, tol=90.0, max_cycles=40, buzz=None, verbose=True,
              jump=False, max_polls=16):
        """Walk (camera-relative, closed loop) to world (tx,ty). Returns True on arrival.

        jump=True adds a jump to each drive burst so the pawn can clear
        lip/step drops (e.g. descending a staircase into a pit)."""
        failures = 0
        for cycle in range(max_cycles):
            p = self.pos()
            if p is None:
                time.sleep(0.2)
                continue
            dx, dy = tx - p[0], ty - p[1]
            dist = math.hypot(dx, dy)
            if verbose:
                print(f"go_to c{cycle} pos=({p[0]:.0f},{p[1]:.0f},{p[2]:.0f}) "
                      f"dist={dist:.0f}", flush=True)
            if dist <= tol:
                return True
            basis = self._axis_basis()
            p = self.pos()
            if not p:
                return False
            dx, dy = tx - p[0], ty - p[1]
            dist = math.hypot(dx, dy)
            if dist <= tol:
                return True
            if basis is None:
                failures += 1
                if failures >= 3:
                    return False
                self.recenter()
                continue
            failures = 0
            aim = self._solve(basis[0], basis[1], dx / dist, dy / dist)
            if aim is None:
                self.recenter()
                continue
            a, b = aim
            # Keep bursts short so the runner ack timeout and ramp overshoot stay bounded.
            burst = max(8, min(int(max_polls), 20))
            polls = max(10, min(burst, int(dist / 15.0) + 10))
            btn = ["a"] if (jump and cycle % 2 == 0) else None
            moved = self._move_position(lx=int(a * 32000), ly=int(b * 32000), polls=polls,
                                        buttons=btn)
            if moved and math.hypot(moved[0] - p[0], moved[1] - p[1]) < 3.0:
                # stalled against geometry: strafe, then jump-forward, then back off
                self.move(lx=int(-b * 26000), ly=int(a * 26000), polls=12)
                self.move(buttons=["a"], polls=10)
                self.move(lx=int(a * 32000), ly=int(b * 32000), buttons=["a"], polls=burst)
        return (self.pos() is not None
                and math.hypot(tx - self.pos()[0], ty - self.pos()[1]) <= tol)

    def follow(self, points, tol=110.0, via_tol=None, **kw):
        """Walk through a list of (x,y) waypoints. via_tol relaxes intermediate legs."""
        n = len(points)
        for i, (x, y) in enumerate(points):
            leg_tol = tol if i == n - 1 else (via_tol if via_tol is not None else max(tol, 160))
            print(f"follow leg {i + 1}/{n} -> ({x},{y}) tol={leg_tol}", flush=True)
            ok = self.go_to(x, y, tol=leg_tol, **kw)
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

    def hostiles(self, radius=4000.0):
        p = self.pos()
        if not p:
            return []
        out = []
        for a in self.actors():
            if a.get("player") or a.get("hp", 0) <= 0:
                continue
            if a.get("vt") in self.FRIENDLY_VTS or a.get("vt") in self.IGNORE_VTS:
                continue
            if abs(a["x"] - p[0]) <= radius and abs(a["y"] - p[1]) <= radius:
                out.append(a)
        return out

    def fight_nearby(self, radius=2000.0, max_rounds=40, verbose=True):
        """Kill live hostiles within radius with the auto-target gun (rt), which
        reliably damages; add a right-stick melee flick when point-blank."""
        for r in range(max_rounds):
            hs = self.hostiles(radius)
            if not hs:
                if verbose:
                    print(f"fight: clear (r{r})", flush=True)
                return True
            p = self.pos()
            nearest = min(hs, key=lambda a: (a["x"] - p[0]) ** 2 + (a["y"] - p[1]) ** 2)
            d = math.hypot(nearest["x"] - p[0], nearest["y"] - p[1])
            if verbose and r % 4 == 0:
                print(f"fight r{r} n={len(hs)} near hp={nearest['hp']} d={d:.0f}", flush=True)
            if d < 200:
                self.move(rt=255, ry=26000, polls=14)      # point-blank flick + gun
            else:
                self.fire(polls=16)
        return not self.hostiles(radius)

    def clear_hostiles(self, radius=3500.0, max_rounds=30, verbose=True):
        """Engage nearby enemies with the auto-target gun, melee when close."""
        for r in range(max_rounds):
            hs = self.hostiles(radius)
            if not hs:
                if verbose:
                    print("clear_hostiles: none left", flush=True)
                return True
            p = self.pos()
            nearest = min(hs, key=lambda a: (a["x"] - p[0]) ** 2 + (a["y"] - p[1]) ** 2)
            d = math.hypot(nearest["x"] - p[0], nearest["y"] - p[1])
            if verbose:
                print(f"clear_hostiles r{r} n={len(hs)} nearest hp={nearest['hp']} d={d:.0f}",
                      flush=True)
            if d < 260:
                self.move(rt=255, ry=26000 if r % 2 == 0 else -26000, polls=14)
            else:
                self.fire(polls=18)
        return not self.hostiles(radius)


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
    elif args.cmd == "follow":
        coords = args.coords
        pts = list(zip(coords[0::2], coords[1::2]))
        ok = s.follow(pts, tol=args.tol, via_tol=args.via_tol,
                      max_polls=args.max_polls)
        print("reached" if ok else "not reached")
    elif args.cmd == "state":
        print(json.dumps(Session.summary({"player_state": s.player()}), indent=1))
    elif args.cmd == "shot":
        print(s.send({"observe": True}).get("screenshot") if args.fresh else s.shot())
    elif args.cmd == "save":
        print(json.dumps(Session.summary(s.save())))
    elif args.cmd == "recenter":
        print(json.dumps(Session.summary(s.recenter())))
    elif args.cmd == "fire":
        print(json.dumps(Session.summary(s.fire(polls=args.polls))))
    elif args.cmd == "melee":
        print(json.dumps(Session.summary(s.melee(n=args.n))))
    elif args.cmd == "clear":
        print("cleared" if s.clear_hostiles(radius=args.radius, max_rounds=args.rounds)
              else "hostiles remain")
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
    main()
