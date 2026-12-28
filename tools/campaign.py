#!/usr/bin/env python3
"""Run one campaign tool against a playtest directory. All commands report JSON."""

import argparse
import fcntl
import json
import os
import subprocess
import sys
import time
from importlib import import_module
from pathlib import Path

TOOLS = {
    "advance": "follow a waypoint plan with bounded recovery",
    "combat": "assess or engage nearby enemies",
    "replay": "compile a faster controller recipe from a recorded session",
    "atlas": "map recorded routes and extract a waypoint plan",
    "minimap": "render the player's surroundings and trail",
    "checkpoint": "verify and preserve campaign progress",
    "diagnose": "correlate guest errors with playtest events",
    "watch": "detect idle sessions and repeated failures",
}


def parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--base", type=Path, default=argparse.SUPPRESS,
                        help="session directory containing run/, stdin and out.log (default $BASE)")
    cli = argparse.ArgumentParser(description=__doc__, parents=[common])
    commands = cli.add_subparsers(dest="tool", required=True)
    for name, description in TOOLS.items():
        module = import_module(f"campaign_{name}")
        sub = commands.add_parser(name, parents=[common], help=description, description=description)
        module.add_arguments(sub)
        sub.set_defaults(handler=module.run)
    resume = commands.add_parser("resume", parents=[common], help="start an isolated copied session")
    source = resume.add_mutually_exclusive_group(required=True)
    source.add_argument("--profile", help="profile path or checkpoint fixture name")
    source.add_argument("--latest", type=Path, help="directory of verified campaign snapshots")
    resume.add_argument("--build", type=Path, help="directory containing toohuman and check_save")
    resume.add_argument("--lock-health", action="store_true", help="enable assisted play")
    resume.add_argument("--execute", action="store_true", help="launch on Xvfb after validation")
    resume.add_argument("--wait-ready", action="store_true",
                        help="wait up to 120 seconds for the initial observation")
    resume.set_defaults(handler=start_session)
    close = commands.add_parser("close", parents=[common], help="request runner cleanup after saving")
    close.add_argument("--execute", action="store_true", help="end the session without saving")
    close.set_defaults(handler=close_session)
    return cli


def start_session(args):
    from campaign_checkpoint import latest_profile, validate_profile
    from launch import runtime_paths
    from playtest import find_checkpoint
    build, data, _ = runtime_paths()
    if args.build:
        build = args.build.expanduser().resolve()
    profile = find_checkpoint(args.profile) if args.profile else latest_profile(args.latest, build=build)
    base = args.base
    if base.is_relative_to(profile) or base.exists() and any(base.iterdir()):
        raise ValueError("choose a new or empty --base outside the source profile")
    if args.profile:
        validate_profile(profile, build, data)
    command = [sys.executable, str(Path(__file__).resolve().with_name("playtest.py")),
               "session", str(profile), "--output", str(base / "run"),
               "--telemetry", "--screenshots", "milestones"]
    if args.lock_health:
        command.append("--lock-health")
    result = {"ok": True, "base": str(base), "profile": str(profile), "build": str(build),
              "lock_health": args.lock_health, "outcome": "validated"}
    if not args.execute:
        return result
    if not os.access(build / "toohuman", os.X_OK):
        raise ValueError(f"missing executable in {build}")
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    fifo = base / "stdin"
    os.mkfifo(fifo, 0o600)
    # The Linux runner holds both ends. One-shot clients can disconnect
    # between decisions without sending EOF. An explicit close ends the loop.
    with (base / "out.log").open("xb") as log:
        fd = os.open(fifo, os.O_RDWR)
        try:
            child = subprocess.Popen(command, stdin=fd, stdout=log, stderr=subprocess.STDOUT,
                                     start_new_session=True,
                                     env=dict(os.environ, TOOHUMAN_BUILD_DIR=str(build)))
        finally:
            os.close(fd)
    result.update(outcome="starting", pid=child.pid, log=str(base / "out.log"))
    if args.wait_ready:
        from playtest_autopilot import Session
        deadline = time.monotonic() + 120
        with (base / "out.log").open("rb") as log:
            while time.monotonic() < deadline:
                for event in Session._events(log):
                    if event.get("status") == "ready":
                        return {**result, "outcome": "ready", "screenshot": event.get("screenshot")}
                    if event.get("status") == "failed":
                        return {**result, "ok": False, "outcome": "failed", "error": event.get("error")}
                if child.poll() is not None:
                    return {**result, "ok": False, "outcome": "exited", "exit_code": child.returncode}
                time.sleep(.2)
        return {**result, "ok": False, "outcome": "still_starting",
                "error": "Timed out waiting for startup. Check the existing session before retrying."}
    return result


def close_session(args):
    base = args.base
    if not args.execute:
        return {"ok": True, "outcome": "preview", "warning": "Closing does not save. Verify your save first."}
    if not (base / "stdin").is_fifo() or (base / "run" / "summary.json").exists():
        raise ValueError("expected a running interactive session")
    fd = os.open(base / "stdin", os.O_WRONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        os.write(fd, b'{"end_session":true}\n')
    finally:
        os.close(fd)
    return {"ok": True, "outcome": "close_requested", "summary": str(base / "run" / "summary.json")}


def dispatch(args):
    if args.tool not in ("advance", "combat") or not args.execute:
        return args.handler(args)
    run = args.base / "run"
    if ((run / "summary.json").exists() or not (args.base / "stdin").is_fifo()
            or not (args.base / "out.log").is_file()):
        raise ValueError("expected a live FIFO session")
    # Two autonomous clients could otherwise consume each other's acknowledgements.
    fd = os.open(run, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("a campaign command already controls this run") from None
        return args.handler(args)
    finally:
        os.close(fd)


def main(argv=None):
    cli = parser()
    args = cli.parse_args(argv)
    base = getattr(args, "base", None) or os.environ.get("BASE")
    if not base:
        cli.error("specify --base or set BASE to the session directory")
    args.base = Path(base).expanduser().resolve()
    try:
        result = dispatch(args)
    except SystemExit as exc:
        # The interactive Session client reports broken pipes as SystemExit.
        if not isinstance(exc.code, str):
            raise
        result = {"ok": False, "error": exc.code}
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        result = {"ok": False, "error": str(exc)}
    print(json.dumps(result, default=str, allow_nan=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
