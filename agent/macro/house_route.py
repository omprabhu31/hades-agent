"""Once-per-visit bookkeeping for House actions (gift, Mirror, keepsake rack).

Review 016: keying actions on the run count skipped re-entered rooms, and a
failed walk used up the whole visit. A visit starts whenever a different
House map loads (the House has return doors, so the bedroom can be entered
twice before a run). Outcomes that prove nothing happened may be retried
once; anything that may have spent Nectar or Darkness latches the visit.
"""
from __future__ import annotations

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
