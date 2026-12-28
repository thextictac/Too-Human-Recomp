"""Offline regression tests for the runner Save Game action."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

try:
    from PIL import Image
except ImportError:
    raise unittest.SkipTest("save action tests require Pillow")

import playtest_actions as actions


SAVE_RELATIVE = Path(
    "B13EBABEBABEBABE/4D5307DE/00000001/TH1_SaveGame0/savegame.txt"
)


def signature_bits(signature):
    return [(signature >> (359 - index)) & 1 for index in range(360)]


def pattern_frame(pattern):
    box, signature, _ = pattern
    frame = Image.new("L", (1280, 720), 0)
    source = Image.new("L", (40, 9), 0)
    pixels = source.load()
    for index, bit in enumerate(signature_bits(signature)):
        if bit:
            pixels[index % 40, index // 40] = 255
    width, height = box[2] - box[0], box[3] - box[1]
    frame.paste(source.resize((width, height), Image.Resampling.NEAREST), box[:2])
    return frame


def selection_frame():
    frame = Image.new("L", (1280, 720), 0)
    pixels = frame.load()
    for y in range(330, 390):
        for x in range(700, 1160):
            pixels[x, y] = 255
    source = Image.new("L", (40, 9), 255)
    pixels = source.load()
    for index, bit in enumerate(signature_bits(actions.SAVE_SELECTION)):
        if bit:
            pixels[index % 40, index // 40] = 0
    frame.paste(source.resize((396, 28), Image.Resampling.NEAREST), (755, 346))
    return frame


def black_frame():
    return Image.new("L", (1280, 720), 0)


class FakeSession:
    def __init__(self, root, *, post="black", confirmation=None,
                 selection_visible=True, writes=(), rewrite=False, initial=True):
        self.output = Path(root)
        self.profile = self.output / "profile"
        self.save_path = self.profile / SAVE_RELATIVE
        self.save_path.parent.mkdir(parents=True)
        if initial:
            self.save_path.write_bytes(b"old save")
        self.selection_visible = selection_visible
        self.writes = list(writes)
        self.schedule = []
        self.rewrite = rewrite
        self.revision = 0
        self.confirmed = False
        self.clock = 0.0
        self.state = "gameplay"
        self.buttons = []
        self.frames = {
            "gameplay": black_frame(),
            "pause": pattern_frame(actions.PAUSE_TITLE),
            "selection": selection_frame(),
            "confirmation": (black_frame() if confirmation == "black" else
                             confirmation or pattern_frame(actions.SAVE_CONFIRMATION)),
            "post": (black_frame() if post == "black" else
                     pattern_frame(actions.SAVE_CONFIRMATION)),
        }

    def capture(self, path):
        self.frames[self.state].save(path)

    def input(self, step):
        button = step["buttons"][0]
        self.buttons.append(button)
        if button == "start" and self.state == "gameplay":
            self.state = "pause"
        elif button == "down" and self.state == "pause" and self.selection_visible:
            self.state = "selection"
        elif button == "a" and self.state == "selection":
            self.state = "confirmation"
        elif button == "a" and self.state == "confirmation":
            self.state = "post"
            self.confirmed = True
            for delay, content in self.writes:
                self.schedule.append((self.clock + delay, content))

    def wait(self, seconds):
        self.clock += seconds
        if not self.confirmed:
            return
        if self.rewrite:
            self.revision += 1
            self.save_path.write_bytes(b"partial" * self.revision)
        due = [item for item in self.schedule if item[0] <= self.clock]
        for item in sorted(due):
            self.schedule.remove(item)
            self.save_path.write_bytes(item[1])


class Matchers(unittest.TestCase):
    def test_black_frames_never_match_ui(self):
        frame = black_frame()
        for pattern in (actions.PAUSE_TITLE, actions.SAVE_SELECTION,
                        actions.SAVE_CONFIRMATION):
            with self.subTest(pattern=pattern):
                self.assertFalse(actions.matches(frame, pattern))

    def test_rendered_ui_patterns_match(self):
        for pattern in (actions.PAUSE_TITLE, actions.SAVE_CONFIRMATION,
                        actions.SAVE_SELECTION):
            with self.subTest(pattern=pattern):
                frame = (selection_frame() if pattern == actions.SAVE_SELECTION
                         else pattern_frame(pattern))
                self.assertTrue(actions.matches(frame, pattern))

    def test_wrong_capture_size_is_rejected(self):
        frame = black_frame().resize((640, 360))
        self.assertFalse(actions.matches(frame, actions.SAVE_CONFIRMATION))


class SaveAction(unittest.TestCase):
    def test_save_and_quit_is_never_confirmed(self):
        # Title signature from run 16, frame 10251.
        signature = 0x30430c300e4b4c04482423040c4c241b171844240cb41448247cb71e3ba400000000000000000000
        title = pattern_frame((actions.SAVE_CONFIRMATION[0], signature, 0))
        with TemporaryDirectory() as directory:
            session = FakeSession(directory, confirmation=title)
            with self.assertRaisesRegex(actions.ActionUnavailable, "confirmation"):
                actions.save(session)
            self.assertEqual(session.buttons, ["start", "down", "a"])
            self.assertFalse(session.confirmed)

    def test_black_post_screen_still_verifies_written_save(self):
        with TemporaryDirectory() as directory:
            session = FakeSession(directory, post="black", writes=[(0, b"new save")])
            result = actions.save(session)
            self.assertEqual(result, {"saved_files": [str(session.save_path)]})
            self.assertEqual(session.buttons, ["start", "down", "a", "a"])
            self.assertEqual(session.save_path.read_bytes(), b"new save")

    def test_confirmation_post_screen_still_verifies_written_save(self):
        with TemporaryDirectory() as directory:
            session = FakeSession(directory, post="confirmation",
                                  writes=[(0, b"new save")])
            result = actions.save(session)
            self.assertEqual(result, {"saved_files": [str(session.save_path)]})
            self.assertEqual(session.buttons, ["start", "down", "a", "a"])

    def test_black_confirmation_frame_does_not_press_confirm(self):
        with TemporaryDirectory() as directory:
            session = FakeSession(directory, confirmation="black", post="black")
            with self.assertRaisesRegex(
                    actions.ActionUnavailable,
                    "could not verify the Save Game confirmation"):
                actions.save(session)
            self.assertEqual(session.buttons, ["start", "down", "a"])

    def test_missing_save_selection_does_not_press_a(self):
        with TemporaryDirectory() as directory:
            session = FakeSession(directory, selection_visible=False)
            with self.assertRaisesRegex(
                    actions.ActionUnavailable,
                    "could not find Save Game on the pause ring"):
                actions.save(session)
            self.assertNotIn("a", session.buttons)

    def test_delayed_write_is_verified(self):
        for initial in (True, False):
            with self.subTest(initial=initial), TemporaryDirectory() as directory:
                session = FakeSession(directory, writes=[(5.0, b"new save")],
                                      initial=initial)
                result = actions.save(session)
                self.assertEqual(result, {"saved_files": [str(session.save_path)]})
                self.assertEqual(session.save_path.read_bytes(), b"new save")

    def test_partial_writes_must_stabilize(self):
        with TemporaryDirectory() as directory:
            session = FakeSession(directory, writes=[
                (0.8, b"part 1"),
                (1.1, b"part 2"),
                (1.4, b"final save"),
            ])
            result = actions.save(session)
            self.assertEqual(result, {"saved_files": [str(session.save_path)]})
            self.assertEqual(session.save_path.read_bytes(), b"final save")

    def test_unstable_write_failure_diagnoses_file(self):
        with TemporaryDirectory() as directory:
            session = FakeSession(directory, rewrite=True)
            with self.assertRaises(actions.ActionUnavailable) as caught:
                actions.save(session)
            message = str(caught.exception)
            self.assertIn("Save Game did not produce a verified campaign save write", message)
            self.assertIn("did not stabilize", message)
            self.assertIn("savegame.txt", message)
            self.assertIn("waited 15.0s", message)

    def test_missing_write_failure_diagnoses_timeout(self):
        with TemporaryDirectory() as directory:
            session = FakeSession(directory)
            with self.assertRaises(actions.ActionUnavailable) as caught:
                actions.save(session)
            message = str(caught.exception)
            self.assertIn("Save Game did not produce a verified campaign save write", message)
            self.assertIn("no campaign save changed", message)
            self.assertIn("waited 15.0s", message)


if __name__ == "__main__":
    unittest.main()
