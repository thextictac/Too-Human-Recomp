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
    (354, 109, 493, 131),
    0x000000000032070c92e00a50149200215420528013542dc6800d00014c0074a41d2c8000000000000000000000,
    16,
)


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
        signature, tolerance = SAVE_SELECTION, 50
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

        for _ in range(7):
            if visible(SAVE_SELECTION):
                break
            tap("down", 0.65)
        else:
            raise ActionUnavailable("could not find Save Game on the pause ring")
        tap("a", 0.25)
        wait_for(SAVE_CONFIRMATION, "could not verify the Save Game confirmation")

        profile = session.output / "profile"
        before = save_files(profile)
        tap("a", 0.65)
        for _ in range(12):
            changed = {path: entry for path, entry in save_files(profile).items()
                       if entry != before.get(path)}
            if changed:
                session.wait(0.25)
                stable = save_files(profile)
                verified = sorted(str(path) for path, entry in changed.items()
                                  if entry == stable.get(path))
                if verified and not visible(SAVE_CONFIRMATION):
                    return {"saved_files": verified}
            session.wait(0.25)
        raise ActionUnavailable("Save Game did not produce a verified campaign save write")
