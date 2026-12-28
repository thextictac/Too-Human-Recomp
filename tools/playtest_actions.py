"""Named controller actions for the playtest runner."""

from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory


ACTIONS = ("save", "recenter_camera")

# Luminance signatures for the English UI at the runner's 1280x720 capture
# size. Only the static text is sampled. Compare the two Save Game labels
# separately so the similarly laid-out Save & Quit dialog cannot confirm a save.
PAUSE_TITLE = (
    (108, 68, 218, 94),
    0x0000000000000000000024c14a1200244142110039c11a110021210a1100202e7bde0000000000000000000000,
    14,
)
SAVE_SELECTION = 0xf325c79137f325c7993f9324049938c3290429bcf129c5abdf778905aadc979804bad8f599c7aedff491c7468f
SAVE_CONFIRMATION = (
    # Tight title crop. Recorded SAVE GAME dialogs differ by 0–1 bits,
    # SAVE & QUIT by at least 59. The body text is too similar to use.
    (354, 109, 488, 131),
    0x30430c49704b4c1a4940230410a9401b1716e2700cb410a6407cb70e167000000000000000000000,
    12,
)
SAVE_WRITE_POLLS = 60
SAVE_POLL_INTERVAL = 0.25


class ActionUnavailable(RuntimeError):
    pass


def matches(frame, pattern):
    from PIL import Image

    if frame.size != (1280, 720):
        return False
    if pattern == SAVE_SELECTION:
        gray = frame.convert("L")
        # Track the highlighted plaque as the ring animates. Normalize its
        # text bounds so the selection can be read at different pulse sizes.
        runs = [list(group) for white, group in groupby(
            range(750, 1160), lambda x: gray.getpixel((x, 345)) > 200) if white]
        plaque = max(runs, key=len, default=[])
        if len(plaque) < 260:
            return False
        crop = gray.crop((plaque[0] + 5, 346, plaque[-1] - 8, 374))
        crop = crop.point(lambda pixel: 255 if pixel < 130 else 0)
        bounds = crop.getbbox()
        if bounds is None:
            return False
        crop = crop.crop(bounds)
        signature, tolerance = SAVE_SELECTION, 70
    else:
        box, signature, tolerance = pattern
        crop = frame.crop(box).convert("L")
    crop = crop.resize((40, 9), Image.Resampling.BOX)
    bits = int("".join("1" if value > 130 else "0" for value in crop.tobytes()), 2)
    return (bits ^ signature).bit_count() <= tolerance


def save_files(profile):
    files = {}
    for path in profile.glob("*/4D5307DE/00000001/TH1_SaveGame*/savegame.txt"):
        try:
            stat = path.stat()
        except FileNotFoundError:
            continue
        if stat.st_size:
            files[path] = (stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
    return files


def save(session):
    try:
        from PIL import Image
    except ImportError as error:
        raise ActionUnavailable("the save action requires Pillow") from error

    def tap(button, settle):
        session.input({"polls": 10, "buttons": [button]})
        session.wait(settle)

    with TemporaryDirectory(dir=session.output) as directory:
        screenshot = Path(directory) / "save.png"

        def visible(pattern):
            session.capture(screenshot)
            with Image.open(screenshot) as frame:
                return matches(frame, pattern)

        def wait_for(pattern, error):
            for _ in range(12):
                if visible(pattern):
                    return
                session.wait(0.25)
            raise ActionUnavailable(error)

        if not visible(PAUSE_TITLE):
            tap("start", 0.25)
        wait_for(PAUSE_TITLE, "save requires active gameplay or the pause ring")

        # Eight spokes. Give a tilted plaque another sample before skipping it.
        for index in range(8):
            if index:
                tap("down", 0.65)
            if visible(SAVE_SELECTION):
                break
            session.wait(0.25)
            if visible(SAVE_SELECTION):
                break
        else:
            raise ActionUnavailable("could not find Save Game on the pause ring")
        tap("a", 0.25)
        wait_for(SAVE_CONFIRMATION, "could not verify the Save Game confirmation")

        profile = session.output / "profile"
        before = save_files(profile)
        tap("a", 0.65)
        # The post-save screen can be the confirmation dialog, a black
        # transition, or gameplay. Check for a stable campaign file write.
        previous = before
        seen = {}
        for _ in range(SAVE_WRITE_POLLS):
            current = save_files(profile)
            changed = {path: entry for path, entry in current.items()
                       if entry != before.get(path)}
            if changed:
                seen.update(changed)
                verified = sorted(str(path) for path, entry in changed.items()
                                  if previous.get(path) == entry)
                if verified:
                    return {"saved_files": verified}
            previous = current
            session.wait(SAVE_POLL_INTERVAL)

        waited = SAVE_WRITE_POLLS * SAVE_POLL_INTERVAL
        if seen:
            final = previous
            details = []
            for path in sorted(seen):
                entry = final.get(path)
                if entry is None:
                    state = "missing"
                elif entry == before.get(path):
                    state = "reverted"
                else:
                    state = f"changed to {entry}"
                details.append(f"{path}: {state}")
            reason = "changed save file did not stabilize (" + "; ".join(details) + ")"
        else:
            reason = f"no campaign save changed under {profile}"
        raise ActionUnavailable(
            f"Save Game did not produce a verified campaign save write: "
            f"{reason} (waited {waited:.1f}s)"
        )
