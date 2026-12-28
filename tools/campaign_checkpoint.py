"""Verify and preserve stable campaign saves from a copied playtest profile."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path

SAVE_GLOB = "*/4D5307DE/00000001/TH1_SaveGame*/savegame.txt"
EXCLUDED_DIRS = {"logs", ".git", "__pycache__"}
EXCLUDED_NAMES = {"out.log", "launcher.log"}
EXCLUDED_PREFIXES = ("player-state-at-",)
REPO_ROOT = Path(__file__).resolve().parents[1]
TRUSTED_BUILD_ROOT = REPO_ROOT / "port" / "out"
LOADED_LIBRARIES = {"librexruntime.so", "librexgpu-xenos.so"}
LAUNCHER_LOADED = re.compile(r"\[launcher\] Loaded (.+?)(?: \((?:build ID|SHA256) [^()]*\))?$")
MAX_LAUNCHER_LOG_BYTES = 1024 * 1024


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--store", type=Path, required=True,
                        help="directory for unique verified snapshots")
    parser.add_argument("--build", type=Path,
                        help="directory containing check_save "
                             "(default: session build under port/out, then configured build)")
    parser.add_argument("--watch", type=float, default=0,
                        help="watch for changed stable saves for this many seconds")
    parser.add_argument("--interval", type=float, default=1,
                        help="seconds between watch samples")


def _trusted_build(candidate: Path) -> bool:
    """A recorded session must never select a checker outside local staged builds."""
    checker = candidate / "check_save"
    try:
        return (candidate.is_relative_to(TRUSTED_BUILD_ROOT)
                and candidate != TRUSTED_BUILD_ROOT and candidate.resolve() == candidate
                and not checker.is_symlink() and checker.is_file() and os.access(checker, os.X_OK))
    except (OSError, RuntimeError, ValueError):
        return False


def _infer_session_build(session: Path | None) -> Path | None:
    if session is None:
        return None
    launcher = session / "run" / "launcher.log"
    if launcher.parent.is_symlink() or launcher.is_symlink() or not launcher.is_file():
        return None
    try:
        with launcher.open("rb") as stream:
            text = stream.read(MAX_LAUNCHER_LOG_BYTES).decode("utf-8", errors="replace")
    except OSError:
        return None
    # The last successful boot may follow several failed attempts.
    for line in reversed(text.splitlines()):
        match = LAUNCHER_LOADED.fullmatch(line.strip())
        if match:
            library = Path(match[1])
            if library.name in LOADED_LIBRARIES and _trusted_build(library.parent):
                return library.parent
    return None


def _paths(build: Path | None, session: Path | None = None):
    from launch import runtime_paths
    default_build, game_data, _ = runtime_paths()
    if build:
        return build.expanduser().resolve(), game_data
    inferred = _infer_session_build(session)
    return (inferred if inferred is not None else default_build), game_data


def _checker(build: Path) -> Path:
    checker = build / "check_save"
    if checker.is_file() and os.access(checker, os.X_OK):
        return checker
    stages = [str(path.parent) for pattern in ("*/check_save", "*/*/check_save")
              for path in sorted(TRUSTED_BUILD_ROOT.glob(pattern)) if _trusted_build(path.parent)]
    hint = "Pass --build DIR pointing to a build containing an executable check_save."
    if stages:
        hint += " Available builds include " + ", ".join(stages[:3])
    raise ValueError(f"check_save is missing or not executable: {checker}. {hint}")


def _save_files(profile: Path) -> list[Path]:
    if not profile.is_dir() or profile.is_symlink():
        raise ValueError(f"invalid profile directory: {profile}")
    saves = sorted(profile.glob(SAVE_GLOB))
    if not saves:
        raise ValueError(f"no campaign save found under {profile}")
    for path in saves:
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"campaign save is not a regular file: {path}")
        if path.stat().st_size == 0:
            raise ValueError(f"campaign save is empty: {path}")
    return saves


def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _signature(profile: Path) -> dict[str, dict]:
    for root, dirs, files in os.walk(profile, followlinks=False):
        root_path = Path(root)
        for name in dirs + files:
            entry = root_path / name
            if entry.is_symlink():
                raise ValueError(f"refusing symlink in profile: {entry}")
    return {path.relative_to(profile).as_posix(): {
        "sha256": _digest(path), "size": path.stat().st_size,
    } for path in _save_files(profile)}


def validate_profile(profile: Path, build: Path, game_data: Path) -> str:
    checker = _checker(build)
    saves = _save_files(profile)
    result = subprocess.run([str(checker), str(game_data), *(str(p) for p in saves)],
                            check=False, capture_output=True, text=True, timeout=30)
    successes = result.stdout.count(" - OK (campaign,")
    if result.returncode or successes != len(saves):
        detail = (result.stderr or result.stdout).strip()
        raise ValueError(f"campaign validation failed for {profile}: {detail[-800:]}")
    return result.stdout.strip()


def copy_profile(source: Path, destination: Path, *, pending=False) -> None:
    """Keep save, profile and shader data. Drop inherited playtest output."""
    def ignored(directory, names):
        skip = []
        for name in names:
            entry = Path(directory) / name
            if entry.is_symlink():
                raise ValueError(f"refusing symlink in profile: {entry}")
            if (name in EXCLUDED_DIRS or name in EXCLUDED_NAMES or name.endswith(".log")
                    or name.startswith(EXCLUDED_PREFIXES)
                    or (name == "checkpoint.json" and Path(directory) == source)):
                skip.append(name)
        return skip

    shutil.copytree(source, destination, ignore=ignored, dirs_exist_ok=pending)
    destination.chmod(0o700)


def snapshot(profile: Path, store: Path, *, build: Path | None = None,
             session: Path | None = None) -> dict:
    """Copy, validate and atomically publish one new snapshot."""
    profile = profile.expanduser().resolve()
    store = store.expanduser().resolve()
    if session is None and profile.parent.name == "run":
        session = profile.parent.parent
    build_path, game_data = _paths(build, session)
    if profile == store or store.is_relative_to(profile):
        raise ValueError("snapshot store must be outside the source profile")
    before = _signature(profile)
    checked = validate_profile(profile, build_path, game_data)
    after = _signature(profile)
    if before != after:
        raise RuntimeError("campaign save changed during validation; retry after it settles")
    store.mkdir(parents=True, exist_ok=True)
    if store.is_symlink():
        raise ValueError(f"snapshot store is a symlink: {store}")
    name = time.strftime("campaign-%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
    pending = store / ("." + name + ".pending")
    target = store / name
    pending.mkdir(mode=0o700)
    try:
        copy_profile(profile, pending, pending=True)
        copied = _signature(pending)
        if copied != before:
            raise RuntimeError("save bytes changed while snapshot was copied")
        validate_profile(pending, build_path, game_data)
        manifest = {
            "version": 1, "created_at": time.time(),
            "source": str(profile), "campaign_saves": copied,
            "validation": checked,
        }
        (pending / "checkpoint.json").write_text(json.dumps(manifest, indent=2) + "\n")
        if target.exists():
            raise FileExistsError(target)
        os.rename(pending, target)
    finally:
        if pending.exists():
            shutil.rmtree(pending)
    return {"ok": True, "outcome": "snapshot_created", "profile": str(target),
            "build": str(build_path), "campaign_saves": copied}


def latest_profile(store: Path, *, build: Path | None = None) -> Path:
    """Return the newest still-valid published snapshot, never a live telemetry path."""
    store = store.expanduser().resolve()
    build_path, game_data = _paths(build)
    candidates = []
    if not store.is_dir() or store.is_symlink():
        raise ValueError(f"snapshot store is not a directory: {store}")
    for path in store.iterdir():
        if not path.is_dir() or path.is_symlink() or path.name.startswith("."):
            continue
        manifest_path = path / "checkpoint.json"
        try:
            manifest = json.loads(manifest_path.read_text())
            created = manifest.get("created_at")
            if (manifest.get("version") == 1 and isinstance(created, (int, float))
                    and math.isfinite(created)):
                candidates.append((created, path, manifest))
        except (OSError, ValueError, AttributeError):
            continue
    for _, path, manifest in sorted(candidates, key=lambda item: item[0], reverse=True):
        try:
            if manifest.get("campaign_saves") != _signature(path):
                continue
            validate_profile(path, build_path, game_data)
            return path
        except (OSError, ValueError, subprocess.SubprocessError):
            continue
    raise ValueError(f"no verified campaign snapshots in {store}")


def _profile_from_base(base: Path) -> Path:
    profile = base / "run" / "profile"
    if profile.is_dir():
        return profile
    if (base / "profile").is_dir():
        return base / "profile"
    raise ValueError(f"no run/profile or profile directory under {base}")


def run(args) -> dict:
    profile = _profile_from_base(args.base)
    if (not math.isfinite(args.watch) or not math.isfinite(args.interval)
            or args.watch < 0 or args.interval <= 0):
        raise ValueError("--watch must be nonnegative and --interval positive")
    if args.watch == 0:
        return snapshot(profile, args.store, build=args.build, session=args.base)

    build_path, game_data = _paths(args.build, session=args.base)
    _checker(build_path)
    initial = _signature(profile)
    deadline = time.monotonic() + args.watch
    last = initial
    candidate = None
    made = []
    while time.monotonic() < deadline:
        time.sleep(min(args.interval, max(0, deadline - time.monotonic())))
        try:
            current = _signature(profile)
        except ValueError as error:
            # Save files can disappear or be truncated while the game writes.
            if "no campaign save found" in str(error) or "campaign save is empty" in str(error):
                candidate = None
                continue
            raise
        if current == last:
            candidate = None
            continue
        # A changed state must appear in two consecutive polls. Keep it pending
        # if writes continue, so a newer state is checked on the next poll.
        if candidate != current:
            candidate = current
            continue
        stable = current
        try:
            validate_profile(profile, build_path, game_data)
        except ValueError:
            candidate = None
            continue
        if stable != initial:
            try:
                created = snapshot(profile, args.store, build=build_path)
            except RuntimeError:
                candidate = None
                continue
            made.append(created)
            initial = _signature(profile)
        last = stable
        candidate = None
    return {"ok": True, "outcome": "watch_finished", "snapshots": made,
            "build": str(build_path), "last_campaign_saves": last}
