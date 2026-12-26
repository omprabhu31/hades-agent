"""A small room to walk about in, for the tests of handoff 234: the policy's
own movement against a made-up map, a camera and enemies that stand or walk."""
import math

from agent.env.actions import DASH
from agent.env.combat import bank_pulse_reach
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy, UnstickPolicy

HALF = 1066.0, 600.0


def rect(x0, y0, x1, y1, ident):
    return {"id": ident, "vertices": [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]}


def room_grid(room, wide, high, *, lava=(), walls=()):
    """A walled room from (0, 0) to (wide, high)."""
    return planner.RoomGrid({
        "room": room, "gap_polygons": [], "anchors": {10: (5, 5)},
        "blocking_polygons": [rect(-200, -200, wide + 200, 0, 1), rect(-200, high, wide + 200, high + 200, 2),
                              rect(-200, -200, 0, high + 200, 3), rect(wide, -200, wide + 200, high + 200, 4),
                              *(rect(*box, 50 + i) for i, box in enumerate(walls))],
        "lava_polygons": [rect(*box, 20 + i) for i, box in enumerate(lava)]})


def enemy(ident, x, y, name="PunchingBagUnit", **more):
    return {"id": ident, "name": name, "x": x, "y": y, "angle": 0.0, "hpFrac": 1.0, "boss": False, "los": True, **more}


class World:
    def __init__(self, room, hero, enemies, grid=None, *, view=True, depth=5):
        self.room, self.hero, self.enemies, self.grid = room, hero, list(enemies), grid
        self.view, self.depth, self.now = view, depth, 0.0
        self.policy = UnstickPolicy(HeuristicPolicy())
        self.policy.reset()
        self.policy.configure_bank_pulses(bank_pulse_reach(1.0))
        self.frames, self.trail, self.actions, self.in_lava = 0, [hero], [], 0

    def observation(self):
        obs = {"room": {"name": self.room, "depth": self.depth, "combat": True}, "screen": "InGameUI",
               "hero": {"x": self.hero[0], "y": self.hero[1], "angle": 0.0, "hp": 50, "maxHp": 50, "castAmmo": 0,
                        "weapon": "SwordWeapon"},
               "doors": [{"id": 10, "x": 5, "y": 5}], "enemies": [dict(row) for row in self.enemies],
               "traps": [], "breakables": [], "spawns": [], "elapsed_frames": self.frames}
        if self.view:
            obs["view"] = {"x": self.hero[0], "y": self.hero[1], "halfWidth": HALF[0], "halfHeight": HALF[1]}
        return obs

    def shown(self, row):
        return all(abs(row[axis] - at) <= half for axis, at, half in zip("xy", self.hero, HALF))

    def step(self):
        action = self.policy.act(self.observation())
        move, button = int(action[0]), int(action[1])
        self.actions.append(tuple(int(value) for value in action))
        short = self.policy.short_bank_pulse
        self.frames = 7 if short else 2
        if move:
            reach = 300.0 if button == DASH else 18.0 if short else 54.0
            dx, dy = combat_direction(move - 1)
            end = self.hero[0] + dx * reach, self.hero[1] + dy * reach
            if self.grid is None or self.grid.terrain_step_clear(self.hero, end, include_lava=False):
                self.hero = end
            if self.grid is not None and any(self.grid.lava_intervals(self.hero, self.hero)):
                self.in_lava += 1
        self.now += self.frames * 0.05
        self.trail.append(self.hero)
        return action

    def longest_stand(self, near=60.0):
        """Decisions in the longest stretch within `near` of where it began."""
        longest = start = 0
        for index, place in enumerate(self.trail):
            if math.dist(place, self.trail[start]) > near:
                start = index
            longest = max(longest, index - start)
        return longest
