"""Recognize reference views and bound a playtest by its next landmark."""

import json
from statistics import correlation


SCENE_REGION = (4, 2, 60, 22)


class GoalDeadline(RuntimeError):
    pass


class SceneGoal:
    def __init__(self, path):
        from PIL import Image, ImageChops, ImageStat

        self.image = Image
        self.difference = ImageChops.difference
        self.stats = ImageStat.Stat
        self.path = path
        config = json.loads(path.read_text())
        if not isinstance(config, dict):
            raise ValueError("goal file must be a JSON object")
        if "target" not in config:
            raise ValueError("goal file needs a target or an explicit null target for exploration")
        self.target = config["target"]
        landmarks = config.get("landmarks")
        if not isinstance(landmarks, dict) or not landmarks:
            raise ValueError("goal file needs at least one landmark")
        if self.target is not None and (not isinstance(self.target, str) or self.target not in landmarks):
            raise ValueError("goal target must be null or name a landmark in the goal file")
        self.max_steps = self.limit(config, "max_steps", 40, 1, 1000)
        self.timeout = self.limit(config, "timeout", 300, 1, 3600)
        self.max_visits = self.limit(config, "max_visits", 3, 2, 100)
        self.threshold = config.get("threshold", 0.08)
        if type(self.threshold) not in (float, int) or not 0 < self.threshold <= 0.25:
            raise ValueError("threshold must be greater than zero and at most 0.25")
        self.references = {}
        for name, paths in landmarks.items():
            if not isinstance(paths, list) or not paths or any(not isinstance(p, str) or not p for p in paths):
                raise ValueError(f"landmark {name!r} needs a nonempty list of screenshot paths")
            references = []
            for screenshot in paths:
                views = list(self.reference_views(self.thumbnail(path.parent / screenshot)))
                if not views:
                    raise ValueError(f"reference has too little detail: {screenshot}")
                references.extend(views)
            self.references[name] = references
        self.visits = dict.fromkeys(self.references, 0)
        self.last_scene = None
        self.last_screenshot = None
        self.outcome = None

    @staticmethod
    def limit(config, name, default, low, high):
        value = config.get(name, default)
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f"{name} must be an integer between {low} and {high}")
        return value

    def thumbnail(self, path):
        with self.image.open(path) as frame:
            # Compare the scenery above the HUD and nearest part of the player model.
            return frame.crop((0, 0, frame.width, round(frame.height * 0.65))).convert("RGB").resize(
                (64, 24), self.image.Resampling.BILINEAR
            )

    def distance(self, first, second):
        return sum(self.stats(self.difference(first, second)).mean) / (255 * 3)

    def reference_views(self, frame):
        # Allow small camera shifts between runs while comparing equally sized areas.
        left, top, right, bottom = SCENE_REGION
        for x in (0, -2, 2, -4, 4):
            for y in (0, -2, 2):
                view = frame.crop((left + x, top + y, right + x, bottom + y))
                luminance = view.convert("L")
                if self.stats(luminance).stddev[0] >= 8:
                    yield view, luminance.tobytes()

    def match(self, frame):
        frame = frame.crop(SCENE_REGION)
        luminance = frame.convert("L")
        if self.stats(luminance).stddev[0] < 8:
            return None, None
        pixels = luminance.tobytes()
        matches = []
        for name, refs in self.references.items():
            best = None
            for reference, ref_pixels in refs:
                distance = self.distance(frame, reference)
                if (distance <= self.threshold and (best is None or distance < best)
                        and correlation(pixels, ref_pixels) >= 0.55):
                    best = distance
            if best is not None:
                matches.append((best, name))
        if not matches:
            return None, None
        matches.sort()
        distance, scene = matches[0]
        if len(matches) > 1 and matches[1][0] - distance < 0.015:
            scene = None
        return scene, round(distance, 4)

    def observe(self, screenshot, steps_completed):
        self.last_screenshot = screenshot
        previous = self.last_scene
        scene, distance = self.match(self.thumbnail(screenshot))
        if scene is not None and scene != previous:
            self.visits[scene] += 1
            self.last_scene = scene
        if scene is not None and scene == self.target:
            self.outcome = "goal_reached"
        elif scene is not None and self.visits[scene] >= self.max_visits:
            self.outcome = "repeated_landmark"
        elif steps_completed >= self.max_steps:
            self.outcome = "step_limit"
        return {"scene": scene, "last_known_scene": self.last_scene, "previous_scene": previous,
                "scene_distance": distance,
                "scene_visits": self.visits[scene] if scene is not None else None}

    def summary(self):
        return {"target": self.target, "outcome": self.outcome, "visits": self.visits,
                "last_scene": self.last_scene, "last_screenshot": self.last_screenshot}
