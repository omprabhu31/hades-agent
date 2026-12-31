"""A drawn gift prompt, followed by the ordinary room interaction."""
from __future__ import annotations

import math
import time

from agent.input.controller import InputStopped

from . import characters, styx, walkgraph
from .house_company import NECTAR_RESERVE
from .rules import ware_room

STORY_GIFT_ROOMS = frozenset({"A_Story01", "B_Story01", "C_Story01"})
_ANSWER_S = 4.0
_BANNER_START_S = 2.5  # after the answer, before the first keepsake title
_SCENE_LIMIT_S = 30.0
_CLICK_INTERVAL_S = 0.65
_FRESH_S = 0.15


def _unsafe(obs):
    room, hero = obs.get("room") or {}, obs.get("hero") or {}
    return (room.get("combat") or obs.get("enemies") or obs.get("spawns")
            or any(hero.get(key) for key in ("dead", "lava", "poisoned", "petrified", "targeted")))


def _world(obs):
    return (obs.get("screen") == "InGameUI" and not obs.get("house")
            and not obs.get("screens") and not obs.get("boonMenu"))


def _taken_over(obs):
    """A menu, a dialogue or the pause screen is up, or he is in the House."""
    return bool(obs.get("screens") or obs.get("boonMenu") or obs.get("house") or obs.get("screen") == "PauseScreen")


def _dialog(obs):
    return tuple(obs.get("screens") or ()) == ("Dialog",) and obs.get("screen") != "PauseScreen"


def _row(obs, kind, target):
    rows = characters.policy_rows(obs) if kind == "character" else obs.get("pickups") or ()
    return next((row for row in rows if row.get("id") == target), {})


class RunGifts:
    def __init__(self, log):
        self.log = log
        self.enabled = True
        self.seen = set()
        self.row = None
        self.active = False
        self.spearpoint_attempted = False
        self.hp = None
        self.hit_at = -math.inf

    def new_visit(self):
        if self.active:
            self._finish("room_changed", time.monotonic())
        self.close()
        self.seen.clear()
        self.hp, self.hit_at = None, -math.inf

    def close(self):
        if self.active:
            self._finish("stopped", time.monotonic())
        if self.row is not None:
            self.log(**self.row)
            self.row = None

    def observe_health(self, obs, now=None):
        hp = (obs.get("hero") or {}).get("hp")
        if (obs.get("room") or {}).get("combat"):
            self.hp = None  # what a fight took is no danger at the orb after it
        elif hp is not None:
            if self.hp is not None and hp < self.hp:
                self.hit_at = time.monotonic() if now is None else now
            self.hp = hp

    def at_prompt(self, macro, obs, kind, target):
        """True: a gift scene takes over. False: go on with the ordinary press.

        None: the scene is no longer the caller's, so nothing at all is pressed."""
        if self.active:
            return True
        key = kind, target
        if not self.enabled or key in self.seen or target is None:
            return False
        visit = macro._geometry_visit(obs)
        name = visit[0]
        if (not name or styx.on_route(name) or ware_room(name)
                or kind == "character" and name not in STORY_GIFT_ROOMS):
            return False
        macro._ensure_safe()
        current, frame, speed, received = macro._snapshot()
        if time.monotonic() - received > _FRESH_S:
            # After his talk Patroclus cannot be used again: wait for a new frame.
            macro._frame_after(frame)
            current, _, speed, received = macro._snapshot()
        now = time.monotonic()
        if (visit != macro._geometry_visit(current) or _taken_over(current)
                or (current.get("room") or {}).get("combat")):
            return None
        # An odd screen name or a banner that stays must not hold up the ordinary press.
        if not _world(current) or current.get("runGiftBanner") or now - received > _FRESH_S:
            return False
        row = _row(current, kind, target)
        if kind == "boon":
            if not row.get("giftTarget") or row.get("ware") or "cost" in row:
                return False
        elif not row.get("usePrompt"):
            return False
        offer = row.get("giftPrompt")
        self.close()
        self.seen.add(key)
        self.ordinary_pressed = False
        self.row = dict(room=name, depth=visit[1], target=row.get("name") if kind == "boon" else None,
                        target_id=target, kind=kind, offer_seen=bool(offer), offer=offer,
                        pressed=False, answer_opened=False, seconds=0.0, after=None)
        if not offer or offer.get("resource") != "GiftPoints" or type(offer.get("amount")) is not int or offer["amount"] != 1:
            self.row["status"] = "no_one_nectar_offer"
            return False
        nectar = current.get("runNectar")
        if nectar is not None and nectar <= NECTAR_RESERVE:
            self.row["status"] = "nectar_reserve"
            return False
        self.observe_health(current, now)
        here = macro._obs_xy(current)
        if (_unsafe(current) or now - self.hit_at < 1.0 or None in here
                or any(math.dist(here, (x, y)) <= radius for x, y, radius in walkgraph.trap_zones(current))):
            self.row["status"] = "unsafe"
            return False
        self.visit = visit
        self.started = self.last_poll = now
        self.speed = max(0.1, speed or 1.0)
        self.after_answer = None
        self.banner_seen = False
        self.next_click = now
        # Latch before sending the tap. An override can arrive after key-down,
        # before Controller.tap returns, so the prompt is already spent.
        self.active = True
        if kind == "character" and name == "C_Story01":
            self.spearpoint_attempted = True
        try:
            macro.c.tap("gift")
        except InputStopped:
            self.row["press_uncertain"] = True
            raise
        self.row["pressed"] = True
        return True

    def pause(self, seconds):
        if self.active:
            self.row["interrupted"] = True
            self.started += seconds
            self.last_poll += seconds
            self.next_click += seconds
            if self.after_answer is not None:
                self.after_answer += seconds

    def _finish(self, status, now):
        self.active = False
        self.row.update(status=status, seconds=max(0.0, now - self.started))

    def poll(self, macro, obs, *, exclude_time):
        """Wait only while the gift owns the scene. Return control on danger or a timeout."""
        if not self.active:
            self.observe_health(obs)
            if (self.row is not None and self.row["kind"] == "character" and self.ordinary_pressed
                    and _dialog(obs)):
                self.followed("character", self.row["target_id"])
            return False
        now = time.monotonic()
        self.observe_health(obs, now)
        exclude_time(max(0.0, now - self.last_poll))
        self.last_poll = now
        macro._ensure_safe()
        if (macro._geometry_visit(obs) != self.visit or _unsafe(obs) or now - self.hit_at < 1.0):
            self._finish("unsafe_or_left", now)
        elif now >= self.started + _SCENE_LIMIT_S:
            self._finish("scene_timeout", now)
        elif _dialog(obs) and not obs.get("runGiftBanner") and not obs.get("boonMenu"):
            self.row["answer_opened"] = True
            self.row["pressed"] = True
            self.after_answer = None
            if now >= self.next_click:
                self.next_click = now + _CLICK_INTERVAL_S
                with macro._input_stop(self.started + _SCENE_LIMIT_S):
                    macro.click_ui(1150, 850, ready=lambda seen: _dialog(seen)
                                   and not seen.get("runGiftBanner") and not seen.get("boonMenu")
                                   and macro._geometry_visit(seen) == self.visit and not _unsafe(seen))
        elif obs.get("runGiftBanner"):
            self.banner_seen = True
            self.row["pressed"] = True
        elif _taken_over(obs):
            self._finish("other_screen", now)
        elif self.banner_seen:
            self._finish("settled", now)
        elif self.row["answer_opened"]:
            if self.after_answer is None:
                self.after_answer = now
            elif now - self.after_answer >= _BANNER_START_S / self.speed:
                self._finish("settled", now)
        elif now - self.started >= _ANSWER_S / self.speed:
            self._finish("no_answer", now)
        return self.active

    def ordinary_press(self, kind, target):
        if self._waiting_for(kind, target):
            self.ordinary_pressed = True

    def _waiting_for(self, kind, target):
        return self.row is not None and (kind, target) == (self.row["kind"], self.row["target_id"])

    def followed(self, kind, target):
        if self._waiting_for(kind, target) and self.ordinary_pressed:
            self.row["after"] = "pickup_started" if kind == "boon" else "talk_opened"
            if kind == "character":
                self.close()

    def picked_boon(self, subject):
        if (self.row is not None and self.row["kind"] == "boon" and self.row["target"] == subject
                and self.ordinary_pressed):
            self.row["after"] = "boon_taken"
            self.close()
