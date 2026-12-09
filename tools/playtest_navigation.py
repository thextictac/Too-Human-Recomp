"""Bounded, camera-relative movement using fresh player telemetry."""

from math import dist, isfinite
from time import monotonic

from playtest_actions import ActionUnavailable


DIRECTIONS = {"forward": ("ly", 24576), "back": ("ly", -24576),
              "left": ("lx", -24576), "right": ("lx", 24576)}
OPPOSITE = {"forward": "back", "back": "forward", "left": "right", "right": "left"}
NAVIGATION_ACTIONS = ("move", "mark", "return_to", "advance_until")
WAYPOINT_RADIUS = 90


def validate_navigation(action, step, fields):
    if action in ("mark", "return_to"):
        name = step.get("name")
        if fields != {"action", "name"} or not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
            raise ValueError(f"{action} requires a landmark name of 1 to 80 characters")
        return
    allowed = {"action", "direction", "distance", "timeout"}
    if action == "advance_until":
        allowed.add("flag")
        flag = step.get("flag")
        if not isinstance(flag, str) or not flag.startswith(("GAME_F_", "CHK_")):
            raise ValueError("advance_until requires a GAME_F_ or CHK_ flag")
    direction = step.get("direction", "forward")
    if fields - allowed or not isinstance(direction, str) or direction not in DIRECTIONS:
        raise ValueError("movement direction must be forward, back, left, or right")
    distance = step.get("distance", 500 if action == "move" else 2000)
    if type(distance) not in (int, float) or not 50 <= distance <= 4000:
        raise ValueError("movement distance must be between 50 and 4000 world units")
    timeout = step.get("timeout", 12)
    if type(timeout) not in (int, float) or not 1 <= timeout <= 30:
        raise ValueError("movement timeout must be between 1 and 30 seconds")


class Navigation:
    def __init__(self, session):
        self.session = session
        self.path = []
        self.marks = {}
        self.area = None

    def sample(self):
        if not self.session.state_path:
            raise ActionUnavailable("navigation requires --telemetry")
        state = self.session.read_player_state()
        position = state.get("position")
        if (state["sample_age_seconds"] >= 1 or state["status"] != "playing"
                or not position or not all(isfinite(value) for value in position)):
            raise ActionUnavailable("navigation requires a fresh position during active gameplay")
        return state

    @staticmethod
    def location(state):
        return state["pawn"], state["checkpoint_map"]

    def burst(self, direction, polls, prior, deadline):
        axis, value = DIRECTIONS[direction]
        self.session.input({"polls": polls, axis: value})
        self.session.wait(0.22)
        while True:
            state = self.sample()
            if state["sequence"] != prior["sequence"]:
                return state
            if monotonic() >= deadline:
                return None
            self.session.wait(0.05)

    def start_path(self, state):
        self.path = [{"position": state["position"]}]
        self.marks.clear()
        self.area = self.location(state)

    def run(self, step):
        action = step["action"]
        state = self.sample()
        position = state["position"]
        attached = (self.path and self.area == self.location(state)
                    and dist(position, self.path[-1]["position"]) <= WAYPOINT_RADIUS)
        if action == "return_to":
            if step["name"] not in self.marks:
                raise ActionUnavailable(f"unknown landmark {step['name']!r}")
            if not attached:
                raise ActionUnavailable("player is off the recorded breadcrumb path")
            return self.return_to(step["name"], state)
        if not attached:
            self.start_path(state)
        if action == "mark":
            if position != self.path[-1]["position"]:
                self.path.append({"position": position})
            self.marks[step["name"]] = len(self.path) - 1
            return {"outcome": "marked", "position": position}
        return self.move(step, state)

    def move(self, step, state):
        origin = state["position"]
        flag = step.get("flag")
        flag_field = "checkpoint_flags" if flag and flag.startswith("CHK_") else "game_flags"
        limit = step.get("distance", 2000 if flag else 500)
        deadline = monotonic() + step.get("timeout", 12)
        direction = step.get("direction", "forward")
        stalled = 0
        outcome = "timed_out"
        while monotonic() < deadline:
            if flag and flag in (state.get(flag_field) or ()):
                outcome = "reached"
                break
            remaining = limit - dist(origin, state["position"])
            if remaining <= 25:
                outcome = "distance_limit" if flag else "reached"
                break
            next_state = self.burst(direction, max(12, min(55, round(remaining / 5))), state, deadline)
            if next_state is None:
                break
            if self.location(next_state) != self.area:
                self.start_path(next_state)
                if flag and flag in (next_state.get(flag_field) or ()):
                    return {"outcome": "reached", "flag": flag, "area_changed": True}
                return {"outcome": "area_changed", "flag": flag} if flag else {"outcome": "area_changed"}
            displacement = dist(state["position"], next_state["position"])
            stalled = stalled + 1 if displacement < 12 else 0
            state = next_state
            if displacement >= 12:
                self.path.append({"position": state["position"], "direction": direction})
            if flag and flag in (state.get(flag_field) or ()):
                outcome = "reached"
                break
            if stalled >= 2:
                outcome = "blocked"
                break
        result = {"outcome": outcome, "distance": round(dist(origin, state["position"]), 2)}
        if flag:
            result["flag"] = flag
        return result

    def return_to(self, name, state):
        target_index = self.marks[name]
        deadline = monotonic() + 25
        while len(self.path) - 1 > target_index:
            tip = self.path[-1]
            target = self.path[-2]["position"]
            preferred = OPPOSITE.get(tip.get("direction"), "back")
            candidates = (preferred, *(direction for direction in DIRECTIONS if direction != preferred))
            distance = dist(target, state["position"])
            misses = 0
            heading = 0
            while distance > WAYPOINT_RADIUS:
                if monotonic() >= deadline:
                    return {"outcome": "timed_out", "name": name}
                direction = candidates[heading]
                next_state = self.burst(direction, max(12, min(40, round(distance / 5))), state, deadline)
                if next_state is None:
                    return {"outcome": "timed_out", "name": name}
                if self.location(next_state) != self.area:
                    self.start_path(next_state)
                    return {"outcome": "area_changed", "name": name}
                remaining = dist(target, next_state["position"])
                if remaining < distance - 8:
                    misses = 0
                else:
                    misses += 1
                    heading = (heading + 1) % len(candidates)
                state, distance = next_state, remaining
                if misses == len(candidates):
                    return {"outcome": "blocked", "name": name}
            self.path.pop()
            self.marks = {key: index for key, index in self.marks.items() if index < len(self.path)}
        return {"outcome": "reached", "name": name, "distance_remaining":
                round(dist(self.path[target_index]["position"], state["position"]), 2)}
