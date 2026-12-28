#!/usr/bin/env python3
"""Drive a copied Too Human save interactively or replay a route on Xvfb."""

import argparse
from collections import Counter
import json
import math
import os
from pathlib import Path
import re
import select
import signal
import statistics
import subprocess
import sys
import tempfile
import time

from campaign_checkpoint import copy_profile
from launch import FAULT, SWAP_REPORT, runtime_paths, stop
from playtest_actions import ACTIONS as CONTROLLER_ACTIONS, ActionUnavailable, save
from playtest_goal import GoalDeadline, SceneGoal
from playtest_navigation import NAVIGATION_ACTIONS, Navigation, validate_navigation


ACTIONS = CONTROLLER_ACTIONS + NAVIGATION_ACTIONS
REPO = Path(__file__).resolve().parents[1]
CHECKPOINTS = REPO / "checkpoints"
BUTTONS = {
    "up": 0x0001, "down": 0x0002, "left": 0x0004, "right": 0x0008,
    "start": 0x0010, "back": 0x0020, "ls": 0x0040, "rs": 0x0080,
    "lb": 0x0100, "rb": 0x0200, "a": 0x1000, "b": 0x2000, "x": 0x4000, "y": 0x8000,
}
AXES = ("lx", "ly", "rx", "ry", "lt", "rt")
CHECKS = ("expect_log", "expect_flag", "expect_checkpoint_map")
DISCOVERY_REPORT = re.compile(rb"\[port-discovery\] unregistered function call: (0x[\da-fA-F]{8})")
DIAGNOSTIC_REPORT = re.compile(
    rb"\[port-(?:script|exit|equip|discovery)\]|BaseHeap::Alloc page count too big"
)


def log_summary(log):
    """Summarize one attempt, including messages preceding cleanup failures."""
    samples = []
    discoveries = Counter()
    faults = 0
    diagnostics = []
    if log:
        with log.open("rb") as stream:
            for number, line in enumerate(stream, 1):
                faults += line.count(FAULT)
                samples.extend(int(match[1]) for match in SWAP_REPORT.finditer(line))
                discoveries.update(address.decode() for address in DISCOVERY_REPORT.findall(line))
                if DIAGNOSTIC_REPORT.search(line):
                    diagnostics.append({"line": number, "text": line[:640].decode(errors="replace").strip()})
                    # Preserve the earliest clue and the lead-up to a late failure.
                    if len(diagnostics) > 12:
                        del diagnostics[1]
    return {"log": str(log) if log else None, "guest_faults": faults,
            "unregistered_calls": dict(sorted(discoveries.items())),
            "diagnostics": diagnostics,
            "swaps_per_2s": {"samples": len(samples), "min": min(samples),
                             "median": statistics.median(samples), "max": max(samples)}
            if samples else None}


def publish(path, payload):
    pending = path.with_suffix(".next")
    pending.write_text(payload)
    pending.replace(path)


def write_json(path, data):
    publish(path, json.dumps(data, indent=2) + "\n")


class RouteWriter:
    """Encode each step once and keep the on-disk replay atomic after every ack."""

    def __init__(self, path, route):
        self.path = path
        self.steps = route["steps"]
        fields = [json.dumps(key) + ": " + json.dumps(value)
                  for key, value in route.items() if key != "steps"]
        self.prefix = "{" + ", ".join([*fields, '"steps": [\n'])
        self.encoded = [json.dumps(step) for step in self.steps]

    def append(self, step):
        self.steps.append(step)
        self.encoded.append(json.dumps(step))
        publish(self.path, self.prefix + ",\n".join(self.encoded) + "\n]}\n")


def emit(data):
    print(json.dumps(data), flush=True)


def step_kind(step):
    if not isinstance(step, dict):
        raise ValueError("a step must be a JSON object")
    if "label" in step and (not isinstance(step["label"], str) or not step["label"].strip()):
        raise ValueError("label must be a nonempty string")
    fields = step.keys() - {"delay_before", "label"}
    if "polls" in fields and fields <= {"polls", "buttons", "timeout", *AXES}:
        polls = step["polls"]
        if type(polls) is not int or not 1 <= polls <= 6000:
            raise ValueError("polls must be an integer between 1 and 6000")
        buttons = step.get("buttons", [])
        if not isinstance(buttons, list) or any(
            not isinstance(button, str) or button.lower() not in BUTTONS for button in buttons
        ):
            raise ValueError(f"buttons must be a list drawn from {', '.join(BUTTONS)}")
        for axis in AXES:
            value = step.get(axis, 0)
            low, high = (-32768, 32767) if axis in AXES[:4] else (0, 255)
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"{axis} must be an integer between {low} and {high}")
        kind = "input"
    elif fields == {"wait"}:
        check_seconds(step["wait"], "wait")
        kind = "wait"
    elif fields == {"observe"} and step["observe"] is True:
        kind = "observe"
    elif "action" in fields:
        action = step["action"]
        if action in NAVIGATION_ACTIONS:
            validate_navigation(action, step, fields)
        elif fields != {"action"} or action not in CONTROLLER_ACTIONS:
            raise ValueError(f"invalid action step. Available actions are {', '.join(ACTIONS)}")
        kind = "action"
    elif "expect_log" in fields and fields <= {"expect_log", "timeout"}:
        if not isinstance(step["expect_log"], str) or not step["expect_log"]:
            raise ValueError("expect_log must be a nonempty string")
        kind = "check"
    elif "expect_flag" in fields and fields <= {"expect_flag", "timeout"}:
        name = step["expect_flag"]
        if not isinstance(name, str) or not name.startswith(("GAME_F_", "CHK_")):
            raise ValueError("expect_flag must name a GAME_F_ or CHK_ flag")
        kind = "flag"
    elif "expect_checkpoint_map" in fields and fields <= {"expect_checkpoint_map", "timeout"}:
        name = step["expect_checkpoint_map"]
        if not isinstance(name, str) or not name.strip():
            raise ValueError("expect_checkpoint_map must name a checkpoint map")
        kind = "checkpoint_map"
    else:
        raise ValueError("expected polls, wait, observe, action, " + ", ".join(CHECKS))
    if "timeout" in step:
        check_seconds(step["timeout"], "timeout")
    if "delay_before" in step:
        check_seconds(step["delay_before"], "delay_before")
    return kind


def check_seconds(value, name):
    if type(value) not in (int, float) or not 0 < value <= 3600 or not math.isfinite(value):
        raise ValueError(f"{name} must be greater than zero and at most 3600 seconds")


def find_checkpoint(name):
    if not isinstance(name, str) or not name:
        raise ValueError("checkpoint must be a fixture name or a saved profile directory")
    fixture = CHECKPOINTS / name
    source = fixture if fixture.parent == CHECKPOINTS and fixture.is_dir() else Path(name)
    source = source.resolve()
    if not any(source.glob("*/4D5307DE/00000001/TH1_SaveGame*/savegame.txt")):
        raise ValueError(f"Too Human campaign save missing in {source}")
    if any(file.is_symlink() for file in source.rglob("*")):
        raise ValueError(f"checkpoint contains a symbolic link: {source}")
    return source


class Playtest:
    def __init__(self, output, checkpoint, attempts, *, telemetry=False, lock_health=False,
                 screenshots="all"):
        self.output = output
        self.checkpoint = checkpoint
        self.attempts = attempts
        self.controller = output / "controller"
        self.ack_path = output / "controller.ack"
        self.launcher_log = output / "launcher.log"
        self.display = None
        self.process = None
        self.sequence = 0
        self.capture_count = 0
        self.state_path = output / "player-state.json" if telemetry or lock_health else None
        self.lock_health = lock_health
        self.screenshots = screenshots
        self.last_player_state = None
        self.pending_step = None
        self.navigation = Navigation(self)

    def start(self):
        self.controller.touch()
        self.env = dict(os.environ)
        self.env.pop("WAYLAND_DISPLAY", None)
        self.env.pop("WAYLAND_SOCKET", None)
        for name in ("AUTO_ADVANCE", "INPUT_RECORD", "INPUT_REPLAY",
                     "KEEP_MNK", "KEYSTROKE", "PRESS_A", "PLAYTEST_STATE_FILE", "PLAYTEST_LOCK_HEALTH"):
            self.env.pop(f"TOOHUMAN_{name}", None)
        self.env.update(
            TOOHUMAN_USER_DATA_ROOT=str(self.output / "profile"),
            TOOHUMAN_INPUT_FILE=str(self.controller),
            TOOHUMAN_INPUT_ACK=str(self.ack_path),
            # Block the per-frame [port-diag] tracing so long campaign runs keep
            # a small log; the 2 s VdSwap heartbeat and errors still land.
            TOOHUMAN_NO_PORT_DIAG="1",
            SDL_VIDEO_DRIVER="x11",
            SDL_AUDIODRIVER="alsa",
            SDL_AUDIO_ALSA_DEFAULT_PLAYBACK_DEVICE="null",
        )
        if self.state_path:
            self.env["TOOHUMAN_PLAYTEST_STATE_FILE"] = str(self.state_path)
        if self.lock_health:
            self.env["TOOHUMAN_PLAYTEST_LOCK_HEALTH"] = "1"
        read_fd, write_fd = os.pipe()
        try:
            try:
                with (self.output / "xvfb.log").open("wb") as log:
                    # Allow a unique Xvfb binary name on shared desktops where
                    # other processes clean up Xvfb by name. Default unchanged.
                    xvfb = os.environ.get("TOOHUMAN_XVFB", "Xvfb")
                    self.display = subprocess.Popen(
                        [xvfb, "-displayfd", str(write_fd), "-screen", "0", "1280x720x24",
                         "-nolisten", "tcp", "-noreset"],
                        stdout=log, stderr=subprocess.STDOUT, pass_fds=(write_fd,),
                    )
            finally:
                os.close(write_fd)
            ready, _, _ = select.select([read_fd], [], [], 10)
            number = os.read(read_fd, 32).strip().decode() if ready else ""
            if not number.isdigit():
                raise RuntimeError(f"Xvfb did not start. See {self.output / 'xvfb.log'}")
            self.env["DISPLAY"] = f":{number}"
        finally:
            os.close(read_fd)
        copy_profile(self.checkpoint, self.output / "profile")
        boot_timeout = int(self.env.get("TOOHUMAN_BOOT_TIMEOUT", "30"))
        with self.launcher_log.open("wb") as log:
            self.process = subprocess.Popen(
                [sys.executable, str(REPO / "tools/launch.py"), "--attempts", str(self.attempts),
                 "--log-root", str(self.output / "logs"), "--mute", "0"],
                env=self.env, stdout=log, stderr=subprocess.STDOUT,
            )
        self.until(
            lambda: b"Boot verified" in self.launcher_log.read_bytes(),
            self.attempts * boot_timeout + 10, f"boot verification. See {self.launcher_log}",
        )
        self.until(lambda: self.ack() == (0, 0, 0), 5,
                   "controller handshake. Rebuild the patched ReXGlue runtime")
        if self.state_path:
            self.until(self.state_path.is_file, 5, "player telemetry. Rebuild the Too Human executable")
            self.player_state()

    def close(self):
        if self.process is not None:
            stop(self.process)
        if self.display is not None:
            stop(self.display)

    def runtime_log(self):
        logs = (self.output / "logs").glob("launch-*/toohuman.log")
        return max(logs, key=lambda path: path.parent.stat().st_mtime_ns, default=None)

    def until(self, condition, seconds, description):
        deadline = time.monotonic() + seconds
        while self.process.poll() is None:
            if result := condition():
                return result
            if time.monotonic() >= deadline:
                raise RuntimeError(f"timed out waiting for {description}")
            time.sleep(0.05)
        self.check_running()

    def check_running(self):
        if self.process.poll() is not None:
            raise RuntimeError(f"launcher exited with code {self.process.returncode}. "
                               f"See {self.launcher_log}")

    def live_commands(self):
        fd = sys.stdin.fileno()
        pending = b""
        while True:
            self.check_running()
            ready, _, _ = select.select([fd], [], [], 0.25)
            if not ready:
                continue
            chunk = os.read(fd, 65536)
            if not chunk:
                if pending:
                    yield pending
                return
            *lines, pending = (pending + chunk).split(b"\n")
            yield from lines

    def ack(self):
        try:
            line = self.ack_path.read_text()
            if line.endswith("\n") and len(line.split()) == 3:
                return tuple(map(int, line.split()))
        except (FileNotFoundError, ValueError):
            pass
        return None

    def input(self, step):
        self.sequence += 1
        buttons = 0
        for button in step.get("buttons", []):
            buttons |= BUTTONS[button.lower()]
        state = [buttons, *(step.get(axis, 0) & 0xffff for axis in AXES)]
        fields = " ".join(f"{value:x}" for value in state)
        polls = step["polls"]
        publish(self.controller, f"{self.sequence} {polls} {fields}\n")
        def matching_ack():
            ack = self.ack()
            return ack if ack and ack[0] == self.sequence else None

        _, first_poll, release_poll = self.until(
            matching_ack, step.get("timeout", max(20, polls / 15)),
            f"controller command {self.sequence}")
        if ((release_poll - first_poll) & 0xffffffff) != polls:
            raise RuntimeError(f"controller command {self.sequence} acknowledged the wrong length")
        return {"first_poll": first_poll, "release_poll": release_poll}

    def wait(self, seconds):
        deadline = time.monotonic() + seconds
        self.until(lambda: time.monotonic() >= deadline, seconds + 1, "wait")

    def save_campaign(self):
        result = save(self)
        build, game_data, _ = runtime_paths()
        checker = build / "check_save"
        if not checker.is_file():
            return {**result, "save_verification": "stable_write_only"}
        files = result["saved_files"]
        try:
            check = subprocess.run([checker, game_data, *files], capture_output=True,
                                   text=True, timeout=15, cwd=self.output)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise ActionUnavailable(f"campaign write observed, check_save failed: {error}") from error
        if check.returncode or check.stdout.count(" - OK (campaign,") != len(files):
            reason = check.stderr.strip() or check.stdout.strip()
            raise ActionUnavailable(f"campaign write failed validation: {reason[-400:]}")
        return {**result, "save_verification": "check_save"}

    def step(self, kind, step):
        if "delay_before" in step:
            self.wait(step["delay_before"])
        if kind == "input":
            return self.input(step)
        if kind == "action":
            if step["action"] in NAVIGATION_ACTIONS:
                try:
                    detail = self.navigation.run(step)
                    return {**detail, "landmarks": list(self.navigation.marks)}
                finally:
                    write_json(self.output / "breadcrumbs.json", {
                        "path": self.navigation.path, "marks": self.navigation.marks,
                    })
            if step["action"] == "save":
                return self.save_campaign()
            return self.input({"polls": 6, "buttons": ["lb"]})
        if kind == "wait":
            self.wait(step["wait"])
        if kind == "check":
            needle = step["expect_log"].encode()
            with self.runtime_log().open("rb") as log:
                overlap = b""

                def found():
                    nonlocal overlap
                    while chunk := log.read(65536):
                        data = overlap + chunk
                        if needle in data:
                            return True
                        overlap = data[1-len(needle):] if len(needle) > 1 else b""
                    return False

                self.until(found, step.get("timeout", 20), f"log line {step['expect_log']!r}")
        if kind == "flag":
            if not self.state_path:
                raise ValueError("expect_flag requires --telemetry")
            name = step["expect_flag"]
            self.until(lambda: self.flag_active(name), step.get("timeout", 20), f"game flag {name}")
        if kind == "checkpoint_map":
            if not self.state_path:
                raise ValueError("expect_checkpoint_map requires --telemetry")
            name = step["expect_checkpoint_map"]
            self.until(lambda: self.checkpoint_map_matches(name),
                       step.get("timeout", 20), f"checkpoint map {name}")
        return {}

    def capture(self, path):
        self.check_running()
        subprocess.run(["scrot", "-z", "-o", str(path)], env=self.env, check=True, timeout=8)

    def observe(self, *, milestone=True):
        observation = {"log": str(self.runtime_log())}
        capture = milestone or self.screenshots == "all"
        if capture:
            observation["screenshot"] = self.capture_frame()
        if self.state_path:
            previous = self.last_player_state or {}
            state = self.player_state()
            observation["player_state"] = state
            fields = ("status", "checkpoint_map", "game_flags", "checkpoint_flags")
            if (not capture and state["sample_age_seconds"] < 1
                    and any(state.get(field) != previous.get(field) for field in fields)):
                observation["screenshot"] = self.capture_frame()
        return observation

    def capture_frame(self):
        self.capture_count += 1
        screenshot = self.output / f"frame-{self.capture_count:04}.png"
        self.capture(screenshot)
        return str(screenshot)

    def read_player_state(self):
        with self.state_path.open() as file:
            state = json.load(file)
            age = time.time() - os.fstat(file.fileno()).st_mtime
        if state.get("status") == "unsupported_image":
            raise RuntimeError("player telemetry does not support the loaded Xbox executable")
        if state.get("version") != 1:
            raise RuntimeError("unsupported player telemetry version")
        state["sample_age_seconds"] = round(max(age, 0), 3)
        return state

    def flag_active(self, name):
        state = self.read_player_state()
        field = "checkpoint_flags" if name.startswith("CHK_") else "game_flags"
        return state["sample_age_seconds"] < 1 and name in (state.get(field) or ())

    def checkpoint_map_matches(self, name):
        state = self.read_player_state()
        return (state["sample_age_seconds"] < 1 and state["status"] == "playing"
                and state.get("checkpoint_map") == name)

    def player_state(self):
        state = self.read_player_state()
        previous = self.last_player_state
        self.last_player_state = state
        if not previous or max(state["sample_age_seconds"], previous["sample_age_seconds"]) >= 1:
            return state
        if (state.get("pawn") == previous.get("pawn")
                and state.get("position") and previous.get("position")):
            state["distance_since_observation"] = round(math.dist(previous["position"], state["position"]), 2)
        for field in ("game_flags", "checkpoint_flags"):
            if state.get(field) is None or previous.get(field) is None:
                continue
            active = set(state[field])
            prior = set(previous[field])
            if active != prior:
                state[f"{field}_set"] = sorted(active - prior)
                state[f"{field}_cleared"] = sorted(prior - active)
        return state

    def summary(self, status, completed, passed_checks):
        return {"status": status, "steps_completed": completed, "checks_passed": passed_checks,
                "launcher_log": str(self.launcher_log), "pending_step": self.pending_step,
                **log_summary(self.runtime_log())}


def run_phase(session, route, recipe_path, steps, goal, status="ready"):
    interactive = steps is None
    initial_count = len(route["steps"])
    writer = RouteWriter(recipe_path, route)
    try:
        if goal:
            signal.signal(signal.SIGALRM, goal_deadline)
            signal.setitimer(signal.ITIMER_REAL, goal.timeout)
        observation = session.observe()
        if goal:
            observation.update(goal.observe(observation["screenshot"], 0))
        actions = ACTIONS if session.state_path else CONTROLLER_ACTIONS
        emit({"status": status, "recipe": str(recipe_path), "available_actions": actions, **observation})
        last_step_end = time.monotonic()
        commands = () if goal and goal.outcome else (session.live_commands() if interactive else steps)
        for item in commands:
            started = time.monotonic()
            try:
                step = json.loads(item) if interactive else item
                if interactive and isinstance(step, dict) and set(step) == {"end_session"} and step["end_session"] is True:
                    break
                kind = step_kind(step)
            except ValueError as error:
                emit({"status": "invalid", "error": str(error)})
                continue
            session.pending_step = {"step": len(route["steps"]) + 1, "action": step}
            try:
                detail = session.step(kind, step)
            except ActionUnavailable as error:
                emit({"status": "action_failed", "action": step, "error": str(error), **session.observe()})
                if not interactive:
                    raise
                session.pending_step = None
                last_step_end = time.monotonic()
                continue
            session.pending_step = None
            recorded_idle = 0.0
            if interactive:
                idle = round(started - last_step_end, 3)
                delay = idle + step.get("delay_before", 0)
                if 0.2 < delay <= 3600:
                    step["delay_before"] = delay
                    recorded_idle = idle
            writer.append(step)
            completed = len(route["steps"])
            milestone = (goal is not None or kind in ("observe", "check", "flag", "checkpoint_map")
                         or "label" in step or step.get("action") in CONTROLLER_ACTIONS
                         or (detail.get("outcome") not in (None, "marked", "reached")))
            event = {"status": "step", "step": completed, "action": step, **detail,
                     **session.observe(milestone=milestone),
                     "recorded_at": time.time(), "idle_seconds": recorded_idle}
            if goal:
                event.update(goal.observe(event["screenshot"], completed - initial_count))
            with (session.output / "steps.jsonl").open("a") as log:
                log.write(json.dumps(event) + "\n")
            emit(event)
            last_step_end = time.monotonic()
            if (not interactive and step.get("action") in ("advance_until", "return_to")
                    and detail.get("outcome") != "reached"):
                return False
            if goal and goal.outcome:
                break
        if goal and goal.outcome is None:
            goal.outcome = "exploration_ended" if goal.target is None else "goal_unmet"
    except GoalDeadline:
        goal.outcome = "timeout"
    finally:
        if goal:
            signal.setitimer(signal.ITIMER_REAL, 0)
    return goal is None or goal.outcome in {"goal_reached", "exploration_ended"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    report = modes.add_parser("report", help="summarize an existing toohuman.log offline")
    report.add_argument("log", type=Path)
    session = modes.add_parser("session", help="read JSON steps from stdin")
    session.add_argument("checkpoint")
    run = modes.add_parser("run", help="run a saved route from a fresh profile")
    run.add_argument("recipe", type=Path)
    run.add_argument("--continue-with", type=Path,
                     help="after the replay reaches its goal, accept live steps with this goal file")
    for mode in (session, run):
        mode.add_argument("--output", type=Path, help="new directory for the profile and artifacts")
        mode.add_argument("--attempts", type=int, default=3, help="launcher boot attempts")
        mode.add_argument("--goal", type=Path, help="landmark references and limits for the run")
        mode.add_argument("--screenshots", choices=("all", "milestones"), default="all",
                          help="capture every step or only milestones (default: all)")
        mode.add_argument("--telemetry", action="store_true", help="report native player state for each step")
        mode.add_argument("--lock-health", action="store_true", help="protect the local player and report telemetry")
    args = parser.parse_args()
    if args.mode == "report":
        try:
            emit(log_summary(args.log))
        except OSError as error:
            parser.error(str(error))
        return 0
    interactive = args.mode == "session"
    try:
        goal_path = args.goal
        if args.attempts < 1:
            raise ValueError("attempts must be positive")
        if interactive:
            checkpoint = args.checkpoint
            steps = None
        else:
            recipe = json.loads(args.recipe.read_text())
            if not isinstance(recipe, dict) or recipe.get("version") != 1:
                raise ValueError("recipe must have version 1")
            checkpoint = recipe.get("checkpoint")
            steps = recipe.get("steps")
            if not isinstance(steps, list) or not steps:
                raise ValueError("recipe needs a nonempty list of steps")
            for step in steps:
                step_kind(step)
            if goal_path is None and "goal" in recipe:
                if not isinstance(recipe["goal"], str) or not recipe["goal"]:
                    raise ValueError("recipe goal must be a path to a goal file")
                goal_path = args.recipe.parent / recipe["goal"]
        goal = SceneGoal(goal_path.resolve()) if goal_path else None
        follow_path = getattr(args, "continue_with", None)
        if follow_path and (goal is None or goal.target is None):
            raise ValueError("--continue-with requires the replay to have a visual target")
        follow = SceneGoal(follow_path.resolve()) if follow_path else None
        source = find_checkpoint(checkpoint)
        if args.output:
            output = args.output.resolve()
            if output.is_relative_to(source):
                raise ValueError("output must be outside the checkpoint")
            output.mkdir(parents=True, mode=0o700)
        else:
            output = Path(tempfile.mkdtemp(prefix="toohuman-playtest-"))
    except (ImportError, OSError, ValueError) as error:
        parser.error(str(error))

    telemetry = args.telemetry or any(
        "expect_flag" in step or "expect_checkpoint_map" in step
        or step.get("action") in NAVIGATION_ACTIONS for step in (steps or ())
    )
    session = Playtest(output, source, args.attempts, telemetry=telemetry,
                       lock_health=args.lock_health, screenshots=args.screenshots)
    recipe_path = output / "route.json"
    route = {"version": 1, "checkpoint": source.name if source.parent == CHECKPOINTS else str(source),
             "steps": []}
    if goal:
        route["goal"] = str(goal.path)
    recorded = route
    active_goal = goal
    continuation_started = False
    status = "complete"
    result = 0
    try:
        emit({"status": "starting", "output": str(output)})
        write_json(recipe_path, route)
        session.start()
        passed = run_phase(session, route, recipe_path, steps, goal)
        if passed and follow:
            active_goal = follow
            continuation_started = True
            recipe_path = output / "continuation.json"
            recorded = {"version": 1, "checkpoint": route["checkpoint"], "steps": route["steps"].copy()}
            write_json(recipe_path, recorded)
            passed = run_phase(session, recorded, recipe_path, None, follow, status="handoff")
        if not passed:
            status, result = "failed", 1
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, KeyboardInterrupt) as error:
        status, result = "failed", 1
        if active_goal:
            active_goal.outcome = "run_error"
        emit({"status": status, "error": str(error) or "interrupted"})
    finally:
        session.close()
        completed = len(recorded["steps"])
        passed_checks = sum(any(check in step for check in CHECKS) for step in recorded["steps"])
        summary = session.summary(status, completed, passed_checks)
        if goal:
            summary["goal"] = goal.summary()
        if follow:
            summary["continuation"] = follow.summary() if continuation_started else {"outcome": "not_started"}
        write_json(output / "summary.json", summary)
        emit(summary)
    return result


def interrupt(_signal, _frame):
    raise KeyboardInterrupt


def goal_deadline(_signal, _frame):
    raise GoalDeadline


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupt)
    raise SystemExit(main())
