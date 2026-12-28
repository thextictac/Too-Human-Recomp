#!/usr/bin/env python3
"""Supervise the local Too Human Linux build."""

import argparse
import fcntl
import hashlib
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tempfile
import time
import tomllib


SWAP_REPORT = re.compile(rb"VdSwap rate: (\d+) swaps")
FAULT = b"Unhandled guest access violation"
PM4_INDIRECT_FAIL = b"INDIRECT RINGBUFFER: Failed to execute packet"
PM4_TYPE0_OVERFLOW = b"ExecutePacketType0 overflow"
BOOT_REPORTS = 5
# Swaps per 2 s report needed to count as a healthy boot report. Lowerable via
# TOOHUMAN_MIN_SWAPS on a heavily loaded host (the defaults are unchanged).
MIN_SWAPS = int(os.environ.get("TOOHUMAN_MIN_SWAPS", "10") or 0)
# A stalled boot decodes garbage PM4 packets in a tight loop. Healthy boots emit
# at most one benign indirect-packet failure and no type-0 overflows. Catching
# the signature lets the retry launcher restart in seconds instead of waiting
# out the full boot timeout.
BOOT_PM4_FAIL_LIMIT = 3
BOOT_TYPE0_LIMIT = 2
# Long story cinematics and zone loads can leave a black frame up for longer
# than a minute without a guest swap. The watchdog exists to catch a wedged
# render thread (guest traffic continues, presentation never resumes), so it
# is tunable: TOOHUMAN_PRESENTATION_TIMEOUT=0 disables it for observation runs.
PRESENTATION_TIMEOUT = int(os.environ.get("TOOHUMAN_PRESENTATION_TIMEOUT", "60") or 0)
# The patched SDK emits most [port-diag] tracing at INFO, including several
# lines per millisecond during gameplay. TOOHUMAN_LOG_LEVEL raises the runtime
# log level without rebuilding it (the launcher forwards it as REX_LOG_LEVEL);
# leaving it unset keeps the previous behavior. Values match rex::ParseLogLevel.
LOG_LEVELS = {"trace", "debug", "info", "warn", "warning", "error", "err", "critical", "off"}
SUPPRESSED_LOG_LEVELS = {"warn", "warning", "error", "err", "critical", "off"}
LOGO_VIDEO = Path("Video/MSGS_Logo_whtFadeOut_720p30_5.1AUD.wmv")
# Interleaved float32 in the standard 5.1 order at 48 kHz.
LOGO_FRAME_BYTES = 6 * 4
LOGO_MAX_BYTES = 30 * 48_000 * LOGO_FRAME_BYTES
# Keep combat keys around WASD and both fire modes on the mouse.
KEYBINDS = {
    "a": "Space",
    "b": "Shift,C,Backspace",
    "x": "Q",
    "y": "E",
    "left_shoulder": "MMB,V",
    "right_shoulder": "Z",
    "left_trigger": "RMB",
    "right_trigger": "LMB",
    "lstick_up": "W",
    "lstick_left": "A",
    "lstick_down": "S",
    "lstick_right": "D",
    "lstick_press": "T",
    "rstick_press": "R",
    "rstick_up": "I",
    "rstick_left": "J",
    "rstick_down": "K",
    "rstick_right": "L",
    "dpad_up": "Up",
    "dpad_down": "Down",
    "dpad_left": "Left",
    "dpad_right": "Right",
    "back": "Tab",
    "start": "Escape,Return",
}

HOLD_LOOK_KEYBINDS = KEYBINDS | {
    "left_shoulder": "V",
    "left_trigger": "MMB,G",
}

LEGACY_KEYBINDS = HOLD_LOOK_KEYBINDS | {
    "b": "C",
    "x": "X",
    "y": "Y",
    "left_shoulder": "Q",
    "right_shoulder": "E",
    "left_trigger": "U",
    "right_trigger": "LMB,O",
    "lstick_press": "V",
    "rstick_press": "R,MMB",
    "start": "Return",
}

PC_INPUT_FLAGS = {
    "mnk_melee_key": "F",
    "mnk_shift_as_action": "true",
}

# Flags that describe the region's recommended setup and are safe to seed into
# the user config on first run. They are deliberately NOT passed on the command
# line: command-line values outrank the config file, so passing them would
# silently discard anything the user changes in the F4 settings overlay. Only
# values the game needs to boot correctly stay on the command line above.
SEEDED_FLAGS = {
    "clear_memory_page_state": "false",
    "gpu_allow_invalid_fetch_constants": "true",
    "mnk_mode": "true",
    "mnk_mouse": "true",
    "mnk_sensitivity": "3",
    "resolution_scale": "2",
    "present_fps_limit": "0",
}


def say(message):
    print(f"[launcher] {message}", flush=True)


def info_logs_enabled(environment):
    """Whether INFO lines (including the VdSwap heartbeat) reach the log."""
    level = environment.get("REX_LOG_LEVEL") or environment.get("SPDLOG_LEVEL") or "info"
    return level.strip().lower() not in SUPPRESSED_LOG_LEVELS


def toml_value(raw):
    # Booleans and numbers stay unquoted so the runtime parses them with their
    # real TOML type - a quoted "3" fails the int setter and the setting is
    # silently dropped. Everything else is a string; keybind values are strings
    # even when they look numeric.
    if raw in ("true", "false"):
        return raw
    try:
        int(raw, 10)
    except ValueError:
        try:
            float(raw)
        except ValueError:
            pass
        else:
            return raw
    else:
        return raw
    escaped = raw.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def seed_user_config(path):
    """Seed new profiles and upgrade the old stock layout as a group."""
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    original = path.read_text() if path.is_file() else ""
    try:
        existing = tomllib.loads(original)
    except tomllib.TOMLDecodeError as error:
        say(f"Ignoring unreadable {path.name}: {error}")
        return

    config = original
    saved_binds = {name: existing[f"keybind_{name}"] for name in KEYBINDS
                   if f"keybind_{name}" in existing}
    custom_extra = (
        bool(existing.get("keybind_guide"))
        or existing.get("mnk_look_key", "RMB") != "RMB"
        or existing.get("mnk_melee_key", "F") != "F"
        or existing.get("mnk_look_on_left_trigger", True) is not True
    )
    has_pc_flags = any(name in existing for name in PC_INPUT_FLAGS)
    stock_binds = HOLD_LOOK_KEYBINDS if has_pc_flags else LEGACY_KEYBINDS
    has_camera_flag = "mnk_always_look" in existing
    if saved_binds and not custom_extra and not has_camera_flag and all(
        keys == stock_binds[name] for name, keys in saved_binds.items()
    ):
        updated = dict(existing)
        for name, keys in saved_binds.items():
            if keys == KEYBINDS[name]:
                continue
            key = f"keybind_{name}"
            config = re.sub(
                rf"(?m)^([ \t]*{key}[ \t]*=[ \t]*)[\"']{re.escape(keys)}[\"'](?=[ \t]*(?:#|$))",
                lambda match: match[1] + toml_value(KEYBINDS[name]),
                config,
            )
            updated[key] = KEYBINDS[name]
        # Only migrate when every old assignment could be updated in place.
        if tomllib.loads(config) == updated:
            has_camera_flag = True
            existing = updated
        else:
            config = original

    direct_look = has_camera_flag or (not saved_binds and not custom_extra)
    keybinds = KEYBINDS if direct_look else stock_binds
    defaults = SEEDED_FLAGS | {f"keybind_{name}": keys for name, keys in keybinds.items()}
    if direct_look or has_pc_flags:
        defaults |= PC_INPUT_FLAGS
    if direct_look:
        defaults["mnk_always_look"] = "true"
    missing = {key: value for key, value in defaults.items() if key not in existing}
    if not missing and config == original:
        return
    lines = [] if original else [
        "# Too Human settings. Edited live via the F4 settings overlay.\n",
    ]
    lines.extend(f"{key} = {toml_value(value)}\n" for key, value in missing.items())
    new_settings = "".join(lines)
    if any(isinstance(value, dict) for value in existing.values()):
        # Missing defaults belong at the root, before any custom TOML tables.
        if new_settings:
            config = new_settings + "\n" + config
    elif new_settings:
        config = config.rstrip("\n") + "\n\n" + new_settings if config else new_settings

    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=f".{path.name}.", delete=False) as temp:
        pending = Path(temp.name)
        try:
            if path.is_file():
                pending.chmod(path.stat().st_mode & 0o777)
            temp.write(config)
            temp.close()
            pending.replace(path)
        finally:
            pending.unlink(missing_ok=True)
    say(f"Updated settings in {path}")


def path_setting(name, default):
    return Path(os.environ.get(name, default)).expanduser().resolve()


def runtime_paths():
    repo = Path(__file__).resolve().parents[1]
    rom_checkout = Path.home() / "Desktop/Coding/Roms/Too Human"
    release = Path("port/out/build/linux-amd64-release")
    checkout = repo if (repo / release / "toohuman").is_file() else rom_checkout
    return (path_setting("TOOHUMAN_BUILD_DIR", checkout / release),
            path_setting("TOOHUMAN_GAME_DATA_ROOT", checkout / "extracted"),
            path_setting("TOOHUMAN_USER_DATA_ROOT", checkout / "port/userdata"))


def file_digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def valid_logo_pcm(path):
    try:
        size = path.stat().st_size
    except FileNotFoundError:
        return False
    return path.is_file() and 0 < size <= LOGO_MAX_BYTES and size % LOGO_FRAME_BYTES == 0


def prepare_logo_pcm(game_data, user_data):
    source = game_data / LOGO_VIDEO
    if not source.is_file():
        return None

    cache = user_data / "cache" / "logo-audio"
    output = cache / f"{file_digest(source)}-48k-5.1-f32le.pcm"
    if valid_logo_pcm(output):
        return output

    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as temporary:
        pending = Path(temporary) / output.name
        ffmpeg = shutil.which("ffmpeg")
        gstreamer = shutil.which("gst-launch-1.0")
        decoders = []
        if ffmpeg:
            decoders.append([
                ffmpeg, "-nostdin", "-v", "error", "-y", "-i", str(source),
                "-map", "0:a:0", "-af", "aresample=48000:first_pts=0,aformat=channel_layouts=5.1",
                "-c:a", "pcm_f32le", "-f", "f32le", str(pending),
            ])
        if gstreamer:
            decoders.append([
                gstreamer, "-q", "filesrc", f"location={source}", "!", "asfdemux",
                "name=media", "media.audio_0", "!", "avdec_wmapro", "!", "audioconvert",
                "!", "audioresample", "!", "audiorate", "!",
                "audio/x-raw,format=F32LE,layout=interleaved,rate=48000,channels=6,"
                "channel-mask=(bitmask)0x3f",
                "!", "filesink", f"location={pending}",
            ])
        for command in decoders:
            try:
                subprocess.run(command, check=True, timeout=20)
            except (OSError, subprocess.SubprocessError):
                continue
            if valid_logo_pcm(pending):
                pending.replace(output)
                say("Decoded the original Microsoft logo soundtrack")
                return output
    raise RuntimeError(
        "Could not decode the Microsoft logo soundtrack. Install FFmpeg or "
        "GStreamer with the ASF and libav plugins."
    )


class BootLog:
    def __init__(self, path):
        self.path = path
        self.stream = None
        self.partial_line = b""
        self.inode = None
        self.reports = 0
        self.last_swap = None
        self.faults = 0
        self.pm4_failures = 0
        self.type0_overflows = 0

    def read(self, now):
        try:
            inode = self.path.stat().st_ino
        except FileNotFoundError:
            return
        if self.inode != inode:
            if self.stream is not None:
                self.consume(self.stream.read(), now)
                self.close()
                self.partial_line = b""
            try:
                self.stream = self.path.open("rb")
            except FileNotFoundError:
                return  # Rotation between stat and open.
            self.inode = os.fstat(self.stream.fileno()).st_ino
        self.consume(self.stream.read(), now)

    def consume(self, data, now):
        if not data:
            return
        lines, _, self.partial_line = (self.partial_line + data).rpartition(b"\n")
        self.faults += lines.count(FAULT)
        self.pm4_failures += lines.count(PM4_INDIRECT_FAIL)
        self.type0_overflows += lines.count(PM4_TYPE0_OVERFLOW)
        for report in SWAP_REPORT.finditer(lines):
            if self.last_swap is None or now - self.last_swap > 5:
                self.reports = 0
            self.last_swap = now
            self.reports = self.reports + 1 if int(report[1]) >= MIN_SWAPS else 0

    def close(self):
        if self.stream is not None:
            self.stream.close()
            self.stream = None


def report_libraries(pid):
    try:
        mappings = Path(f"/proc/{pid}/maps").read_text().splitlines()
    except OSError:
        return
    readelf = shutil.which("readelf")
    for library in ("librexruntime.so", "librexgpu-xenos.so"):
        for mapping in mappings:
            fields = mapping.split(maxsplit=5)
            if len(fields) != 6 or Path(fields[5]).name != library:
                continue
            path = Path(fields[5])
            identity = ""
            if readelf:
                try:
                    notes = subprocess.run(
                        [readelf, "-n", path], capture_output=True, text=True, check=False,
                        timeout=3
                    )
                    match = re.search(r"Build ID:\s*(\S+)", notes.stdout)
                    if match:
                        identity = f"build ID {match[1]}"
                except (OSError, subprocess.SubprocessError):
                    pass
            if not identity:
                try:
                    identity = f"SHA256 {file_digest(path)[:12]}"
                except OSError:
                    pass
            say(f"Loaded {path}" + (f" ({identity})" if identity else ""))
            break


def stop(process):
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def pulse_a(path, elapsed):
    # Send up to three held A presses for scripted runs.
    state = "1000 0 0 0 0\n" if elapsed < 9 and elapsed % 3 < 1 else "0 0 0 0 0\n"
    if path.read_text() != state:
        pending = path.with_suffix(".next")
        pending.write_text(state)
        pending.replace(path)


def run_attempt(args, command, environment, build, log_root, boot_timeout, expect_swaps):
    launch_dir = Path(tempfile.mkdtemp(prefix="launch-", dir=log_root))
    ready = launch_dir / "input.ready"
    log = BootLog(launch_dir / "toohuman.log")
    environment = dict(environment, TOOHUMAN_READY_FILE=str(ready))
    auto_input = None
    if environment.get("TOOHUMAN_AUTO_ADVANCE") and not environment.get("TOOHUMAN_INPUT_FILE"):
        auto_input = launch_dir / "controller"
        auto_input.write_text("0 0 0 0 0\n")
        environment["TOOHUMAN_INPUT_FILE"] = str(auto_input)
    elif environment.get("TOOHUMAN_INPUT_FILE"):
        environment["TOOHUMAN_INPUT_FILE"] = str(Path(environment["TOOHUMAN_INPUT_FILE"]).resolve())
    # File-driven input normally disables the mnk driver so its keyboard/mouse
    # state cannot race the injected pad. Keep it enabled only when a test also
    # needs host keyboard/mouse events (for example xdotool-driven name entry).
    if environment.get("TOOHUMAN_INPUT_FILE") and not environment.get("TOOHUMAN_KEEP_MNK"):
        command = [*command, "--mnk_mode=false", "--mnk_mouse=false"]

    process = subprocess.Popen([*command, f"--log_file={log.path}"], cwd=build, env=environment)
    try:
        started = time.monotonic()
        verified = None
        say(f"Started PID {process.pid}. Log {log.path}")
        while process.poll() is None:
            now = time.monotonic()
            log.read(now)
            if log.faults >= 20:
                say(f"Guest fault loop detected ({log.faults} faults)")
                return False, verified is not None
            if verified is None:
                if (log.pm4_failures >= BOOT_PM4_FAIL_LIMIT or
                        log.type0_overflows >= BOOT_TYPE0_LIMIT):
                    say("PM4 ring decode failure — restarting boot attempt")
                    return False, False
                # The VdSwap heartbeat is an INFO line. When TOOHUMAN_LOG_LEVEL
                # filters INFO, the guest's ready file is the only boot signal.
                booted = log.reports >= BOOT_REPORTS if expect_swaps else True
                if booted and ready.exists() and log.faults == 0:
                    verified = now
                    say(f"Boot verified. Keeping PID {process.pid} running.")
                    report_libraries(process.pid)
                elif now - started >= boot_timeout:
                    say(f"Boot timed out after {boot_timeout:g}s")
                    return False, False
            else:
                if args.duration and now - verified >= args.duration:
                    say(f"Session reached {args.duration}s")
                    return True, True
                if expect_swaps and PRESENTATION_TIMEOUT and log.last_swap is not None and \
                        now - log.last_swap >= PRESENTATION_TIMEOUT:
                    say("Guest has stopped presenting frames")
                    return False, True
                if auto_input is not None:
                    pulse_a(auto_input, now - verified)
            time.sleep(0.25)

        say(f"PID {process.pid} exited with code {process.returncode}")
        return process.returncode == 0, verified is not None
    finally:
        stop(process)
        log.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempts", type=int, default=1)
    parser.add_argument("--log-root", type=Path, help="directory for per-attempt logs")
    logo_audio = parser.add_mutually_exclusive_group()
    logo_audio.add_argument("--host-logo-audio", action="store_true",
                            help="substitute the host-decoded Microsoft logo soundtrack")
    logo_audio.add_argument("--original-logo-audio", dest="host_logo_audio", action="store_false",
                            help="use the guest's Microsoft logo audio (default)")
    parser.set_defaults(host_logo_audio=False)
    # Automation usually runs on a virtual display, where the audio still goes
    # to the host's real output device. Muting is opt-in so normal play keeps
    # sound; passing --mute forces audio_mute for scripted runs.
    parser.add_argument("--mute", action=argparse.BooleanOptionalAction, default=None,
                        help="force audio muting on or off regardless of the config")
    parser.add_argument("duration", nargs="?", type=int, default=0,
                        help="seconds to play after boot, or 0 to run until closed")
    parser.add_argument("game_args", nargs=argparse.REMAINDER,
                        help="extra game flags after the duration")
    args = parser.parse_args()
    if args.attempts < 1 or args.duration < 0:
        parser.error("attempts must be positive and duration must be nonnegative")
    try:
        boot_timeout = int(os.environ.get("TOOHUMAN_BOOT_TIMEOUT", "30"))
    except ValueError:
        parser.error("TOOHUMAN_BOOT_TIMEOUT must be a positive integer")
    if boot_timeout <= 0:
        parser.error("TOOHUMAN_BOOT_TIMEOUT must be a positive integer")

    build, game_data, user_data = runtime_paths()
    if not (game_data / "default.xex").is_file():
        parser.error(f"default.xex missing in {game_data}")
    if not os.access(build / "toohuman", os.X_OK):
        parser.error(f"toohuman executable missing in {build}")

    environment = dict(os.environ)
    environment.pop("TOOHUMAN_LOGO_PCM", None)
    requested_level = environment.pop("TOOHUMAN_LOG_LEVEL", "").strip()
    if requested_level:
        if requested_level.lower() not in LOG_LEVELS:
            parser.error("TOOHUMAN_LOG_LEVEL must be one of: " +
                         ", ".join(sorted(LOG_LEVELS)))
        environment["REX_LOG_LEVEL"] = requested_level
    # PORT.md tells users to pass extra game flags after the duration; honor a
    # --log_level there for the boot/presentation checks below.
    for arg in args.game_args:
        if arg.startswith(("--log_level=", "--log-level=")):
            environment["REX_LOG_LEVEL"] = arg.split("=", 1)[1]
            break
    expect_swaps = info_logs_enabled(environment)
    if not expect_swaps:
        say("Log level filters INFO; VdSwap boot/presentation checks are disabled")
    environment.setdefault("SDL_VIDEO_DRIVER", "x11")
    toolchains = Path.home() / "toolchains"
    schemas = toolchains / "glib-schemas"
    if schemas.is_dir():
        environment.setdefault("GSETTINGS_SCHEMA_DIR", str(schemas))
    default_sdk_lib = build if (build / "librexruntime.so").is_file() else (
        toolchains / "rexglue-sdk/out/install/linux-amd64/lib"
    )
    sdk_lib = path_setting("SDK_LIB", default_sdk_lib)
    if sdk_lib.is_dir():
        environment["LD_LIBRARY_PATH"] = os.pathsep.join(
            filter(None, [str(sdk_lib), environment.get("LD_LIBRARY_PATH")])
        )

    command = [
        str(build / "toohuman"),
        f"--game_data_root={game_data}",
        f"--user_data_root={user_data}",
        "--gpu_plugin=xenos",
        "--protect_zero=false",
        # Async pipeline creation keeps the guest presenting through the
        # ambush shader set, but frames that touched a placeholder pipeline
        # must be skipped rather than presented: presenting them risks a
        # driver-side stall (observed as the guest stopping VdSwap while GPU
        # interrupts keep ticking).
        "--vulkan_async_skip_incomplete_frames=true",
        # Boot-critical workaround for the first-ambush pipeline stall. Kept on
        # the command line (not the config) so an older config that predates
        # the fix, or one the user edited, cannot reintroduce the freeze.
        "--async_shader_compilation=true",
        # Everything else - keybinds, sensitivity, look key, resolution scale,
        # the frame rate cap, and the guest-side workarounds - comes from the
        # user config seeded below, not the command line. Command-line values
        # outrank the config file, so passing them here would silently discard
        # every change made in the F4 settings overlay and at the next launch.
        "--log_flush_interval=1",
        *(arg for arg in args.game_args if arg != "--"),
    ]
    build_logs = build / "logs"
    build_logs.mkdir(exist_ok=True)
    log_root = args.log_root.resolve() if args.log_root else build_logs
    log_root.mkdir(parents=True, exist_ok=True)
    if args.mute is not None:
        # A forced value is still a command-line override; it is meant for
        # test and automation runs, where muting must not depend on a config
        # the user may have edited.
        command.append(f"--audio_mute={'true' if args.mute else 'false'}")
    with (build_logs / ".launch.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            say(f"A launcher is already running the build in {build}")
            return 1
        seed_user_config(user_data / "toohuman.toml")
        if args.host_logo_audio:
            try:
                logo_pcm = prepare_logo_pcm(game_data, user_data)
            except (OSError, RuntimeError) as error:
                say(error)
                return 1
            if logo_pcm is not None:
                environment["TOOHUMAN_LOGO_PCM"] = str(logo_pcm)
        for attempt in range(1, args.attempts + 1):
            say(f"Boot attempt {attempt}/{args.attempts}")
            success, booted = run_attempt(args, command, environment, build, log_root,
                                          boot_timeout, expect_swaps)
            if success or booted:
                return 0 if success else 1
    return 1


def interrupted(signum, _frame):
    raise SystemExit(128 + signum)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    raise SystemExit(main())
