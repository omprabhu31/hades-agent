"""Once-per-visit bookkeeping for House actions (gift, Mirror, keepsake rack).

Review 016: keying actions on the run count skipped re-entered rooms, and a
failed walk used up the whole visit. A visit starts whenever a different
House map loads (the House has return doors, so the bedroom can be entered
twice before a run). Outcomes that prove nothing happened may be retried
once; anything that may have spent Nectar or Darkness latches the visit.
"""
from __future__ import annotations

import math
import time

MAX_ATTEMPTS = 2

# gift_nectar statuses after which no Gift press can have happened, and that
# might succeed on a second try (agent/macro/house.py).
GIFT_RETRYABLE = {"house_unavailable", "target_unreachable", "prompt_unavailable",
                  "nectar_prompt_unavailable", "nectar_count_unavailable"}
# talk_to statuses after which no conversation can have begun.
TALK_RETRYABLE = {"house_unavailable", "target_unreachable", "prompt_unavailable", "no_dialogue"}
# equip_keepsake statuses where the menu was never opened.
RACK_RETRYABLE = {"rack_unavailable", "rack_unreachable", "rack_prompt_unavailable", "menu_unavailable"}


HUD_HIDDEN_S = 1.0  # a hidden HUD gets a step to bring it back after this long
# Steps that may fail before the agent goes on without the HUD. Together they
# take over 8 s, longer than the presentations that hide it with input blocked
# (KeyAchievementPresentation, about 7.5 s, is the longest found).
MAX_HUD_WAKES = 7


class HudWait:
    """Counts the steps taken to bring a hidden House HUD back.

    The House hides the HUD while the hero stands still. A dialogue can also
    leave it hidden for good (live096: 240 s in the bedroom, which ended the
    batch), so after `MAX_HUD_WAKES` steps it no longer holds the agent. A drawn
    HUD, an open screen or another House map starts the count again."""

    def __init__(self) -> None:
        self.wakes = 0
        self._since: float | None = None
        self._map: str | None = None

    def observe(self, obs: dict, house_map: str | None) -> None:
        """Call on every observation; None means not in the House."""
        if (house_map is None or house_map != self._map or obs.get("hud") or obs.get("screens")
                or obs.get("screen") not in (None, "InGameUI")):
            self.wakes, self._since = 0, None
        self._map = house_map

    @property
    def given_up(self) -> bool:
        return self.wakes >= MAX_HUD_WAKES

    def step(self, now: float) -> str | None:
        """The direction of a step that is due now, or None."""
        if self._since is None:
            self._since = now
        if now - self._since <= HUD_HIDDEN_S:
            return None
        # Down and up in turn, so the steps do not carry the hero into a wall.
        movement = "up" if self.wakes % 2 else "down"
        self.wakes, self._since = self.wakes + 1, None
        return movement


def ready_for_action(obs: dict, without_hud: bool = False) -> bool:
    """A stable, playable House frame: HUD drawn (or given up on), no overlay, no engine menu."""
    hud = bool(obs.get("hud")) or without_hud
    return hud and not obs.get("screens") and obs.get("screen") in (None, "InGameUI")


class HouseVisits:
    def __init__(self) -> None:
        self.visit = 0
        self._map: str | None = None
        self._done: set = set()
        self._attempts: dict = {}

    def observe(self, house_map: str | None) -> None:
        """Call on every observation; None means not in the House."""
        if house_map != self._map:
            self._map = house_map
            if house_map is not None:
                self.visit += 1

    def pending(self, action: str) -> bool:
        key = (action, self.visit)
        return key not in self._done and self._attempts.get(key, 0) < MAX_ATTEMPTS

    def record(self, action: str, done: bool) -> None:
        key = (action, self.visit)
        self._attempts[key] = self._attempts.get(key, 0) + 1
        if done:
            self._done.add(key)


def gift_done(result: dict) -> bool:
    return result.get("status") not in GIFT_RETRYABLE


def talk_done(result: dict) -> bool:
    return result.get("status") not in TALK_RETRYABLE


def rack_done(result: dict) -> bool:
    return result.get("status") not in RACK_RETRYABLE


def mirror_done(purchases: list) -> bool:
    # spend_darkness returns [] both when nothing was affordable and when the
    # mirror was not reached; a second attempt only buys what is affordable
    # and verifies each rank, so retrying an empty result is safe.
    return bool(purchases)


# Open floor of the Great Hall between its furniture, each stretch below walked
# in the game (live025; handoff 388 on 31 December 2026).
HALL = "DeathArea"
_HALL_POINTS = {
    "entry": (2830.0, 5040.0), "achilles": (2970.0, 3380.0), "west": (3241.0, 4262.0),
    "middle": (3670.0, 4720.0), "centre": (4570.0, 4540.0), "arch": (4830.0, 5100.0),
    "lounge": (4740.0, 5390.0), "stall": (4960.0, 5530.0), "bedroom": (5400.0, 4720.0),
}
_HALL_WAYS = (("achilles", "west"), ("west", "middle"), ("entry", "middle"), ("middle", "centre"), ("centre", "arch"),
              ("arch", "lounge"), ("lounge", "stall"), ("arch", "bedroom"), ("centre", "bedroom"))


_HALL_THERE = 200.0  # as good as at the point


def hall_way(start, goal) -> list[tuple[float, float]]:
    """The points to walk through in the Great Hall between two places, or none for a short way."""
    if None in start or None in goal:
        return []

    def nearest(place):
        return min(_HALL_POINTS, key=lambda name: math.dist(_HALL_POINTS[name], place))

    first, last = nearest(start), nearest(goal)
    routes = {first: (0.0, [first])}
    open_names = [first]
    while open_names:
        name = min(open_names, key=lambda n: routes[n][0])
        open_names.remove(name)
        for a, b in _HALL_WAYS:
            if name not in (a, b):
                continue
            other = b if name == a else a
            length = routes[name][0] + math.dist(_HALL_POINTS[a], _HALL_POINTS[b])
            if other not in routes or length < routes[other][0]:
                routes[other] = (length, routes[name][1] + [other])
                open_names.append(other)
    points = [_HALL_POINTS[name] for name in routes[last][1]]
    if len(points) == 1:
        return []
    # A point behind him, or beyond the goal, would only send him back.
    if (math.dist(start, points[0]) < _HALL_THERE
            or math.dist(start, points[1]) <= math.dist(points[0], points[1])):
        points = points[1:]
    if len(points) > 1 and (math.dist(goal, points[-1]) < _HALL_THERE
                            or math.dist(goal, points[-2]) <= math.dist(points[-1], points[-2])):
        points = points[:-1]
    return points


def walk_hall(macro, bridge, goal, *, until=None, deadline: float | None = None) -> bool:
    """Walk the points before `goal`; the last stretch is the caller's.

    False when the way broke off: out of time, a point not reached, an open
    screen or another map. `until(obs)` ends it early, as arrived."""
    def away(obs) -> bool:
        return ((obs.get("house") or {}).get("map") != HALL or bool(obs.get("screens"))
                or obs.get("screen") == "PauseScreen")

    obs = bridge.policy_obs() or {}
    hero = obs.get("hero") or {}
    if away(obs):
        return False
    for x, y in hall_way((hero.get("x"), hero.get("y")), goal):
        obs = bridge.policy_obs() or {}
        if away(obs):
            return False
        if until is not None and until(obs):
            return True
        left = 8.0 if deadline is None else min(8.0, deadline - time.monotonic())
        if left <= 0 or not macro.walk_to(x, y, radius=150, timeout=left, until=until, abort=away):
            return False
    return not away(bridge.policy_obs() or {})
