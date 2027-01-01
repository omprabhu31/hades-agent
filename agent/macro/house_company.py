"""One bounded social stop on an ordinary visit to the Great Hall."""
from __future__ import annotations

import math
import time

from .characters import picture_box

from .driver import MacroError
from .fishing import LOUNGE, lounge_leg, lounge_way
from .house import _GIFT_SETTLE, _MENU_TIMEOUT, _POLL, _PROMPT_TIMEOUT, _only_screen, _safety, _wait
from .house_route import HALL, walk_hall

COMPANY_SECONDS = 75.0
# After the first gift and the first talk he goes round to the others (handoff 427).
MORE_COMPANY = 6  # characters he gets to, whatever they have for him
MORE_SECONDS = 90.0
_MORE_LEAST_S = 35.0  # a walk, a gift and a talk fit in this: 23 to 26 s for Nyx nearby (review)
_MORE_BEFORE_END_S = 30.0  # of the session: to close a scene and leave the lounge (review)
NECTAR_RESERVE = 20
# GiftData.lua. Hades gives his keepsake on the second Nectar; the others
# listed here give one on the first. The drawn prompt decides what can be given.
_KEEPSAKES = {
    "NPC_Achilles_01": "DirectionalArmorTrait",
    "NPC_Orpheus_01": "DistanceDamageTrait",
    "NPC_Hades_01": "HadesShoutKeepsake",
    "NPC_Persephone_Home_01": "ChamberStackTrait",
    "NPC_Nyx_01": "BackstabAlphaStrikeTrait",
    "NPC_Hypnos_01": "BonusMoneyTrait",
    "NPC_FurySister_01": "LowHealthDamageTrait",
    "NPC_Thanatos_01": "PerfectClearDamageBonusTrait",
    "NPC_Dusa_01": "LifeOnUrnTrait",
    "NPC_Cerberus_01": "MaxHealthKeepsakeTrait",
}
# Nobody has walked to where he stands (review): not before that is tried.
_UNPROVEN = {"NPC_Thanatos_01"}
# Open floor on the way to the bedroom, in the lounge, at the Pool side, at the
# landing in the north-west (Achilles) and west of the desk, from where Hades and
# Cerberus were in the picture (live141 to live143).
# Walk these to see who is around, including when the camera centre is unknown.
_NYX_SIDE, _LOUNGE, _WEST, _LANDING, _DESK = (5550, 4700), (4740, 5390), (3241, 4262), (2970, 3380), (3750, 3500)
_TABLES = LOUNGE[1]  # Dusa, behind the lounge's tables (live158)
_LOOKOUTS = (_NYX_SIDE, _LOUNGE, _WEST, _LANDING, _DESK)
# From where those are seen whose talk opens something.
_SEEN_FROM = {"NPC_Nyx_01": _NYX_SIDE, "NPC_Achilles_01": _LANDING}
# Where to look for Dusa: until they have met behind the tables, later about the Hall.
_HAUNTS = (_TABLES, _NYX_SIDE, _WEST, _LANDING)
_SEEK_S = 30.0
_DUSA_FIRST = 2  # visits of a session on which he looks for her first
_MISSING_LINES = 3  # visits in a row without a gift line, then he is left alone
_APPROACH_S = 9.0
_LOUNGE_APPROACH_S = 14.0  # the lounge's own points come on top
_GIFT_CONFIRM_S = 6.0
_GIFT_SCENE_S = 25.0


def company_due(obs, visits, *, errand: bool, ending: bool) -> bool:
    return _world(obs) and visits.pending("company") and not (errand or ending)


def _in_hall(obs):
    return (obs.get("house") or {}).get("map") == HALL


def _world(obs):
    return _in_hall(obs) and obs.get("screen") in (None, "InGameUI") and not obs.get("screens")


def _talking(obs):
    return _in_hall(obs) and _only_screen(obs, "Dialog")


def _nectar_amount(row):
    prompt = row.get("giftPrompt") or {}
    if prompt.get("resource") == "GiftPoints" and type(prompt.get("amount")) is int:
        return max(0, prompt["amount"])
    return 0


def _choice(obs):
    choices = obs.get("houseDialogueChoices") or ()
    # In the Hall, decline the invitation or refund when given the choice
    # (DeathLoopData.lua, NPCData.lua). Orpheus offers three song requests.
    return max(choices, key=lambda row: row["y"], default=None)


def advance_hall_dialogue(macro, obs):
    """Advance a Hall dialogue using a freshly drawn control."""
    row = _choice(obs)
    if row is not None:
        def same_choice(seen):
            return _talking(seen) and _choice(seen) == row

        return macro.click_ui(row["x"], row["y"], ready=same_choice)
    if obs.get("houseDialogueChoosing"):
        return False
    return macro.click_ui(1150, 850, ready=lambda seen: _talking(seen)
                          and not seen.get("houseDialogueChoosing") and _choice(seen) is None)


class HallCompany:
    def __init__(self):
        self.refused = {}
        self.missing = {}  # visits in a row on which the gift line was not drawn
        self.dusa_first = 0

    def visit(self, macro, bridge, visits, *, known_keepsakes, talk_first, record, deadline):
        """Reserve the visit before input, and report both outcomes even on interruption."""
        visits.record("company", True)
        if talk_first == "NPC_Dusa_01":
            # Not every talk with her leads to a gift line: others get theirs too.
            self.dusa_first += 1
            if self.dusa_first > _DUSA_FIRST:
                talk_first = None
        gift = {"status": "interrupted"}
        talk = {"status": "interrupted"}
        stop_at = min(deadline, time.monotonic() + COMPANY_SECONDS)
        try:
            with macro._input_stop(stop_at) as stop:
                company = _Visit(self.refused, self.missing, macro, bridge, stop)
                met = company.meet(talk_first) if talk_first == "NPC_Dusa_01" else (None, None)
                open_scene = any(not (result or {}).get("settled", True) for result in met)
                gift = met[0] or ({"status": "scene_open"} if open_scene else company.gift(known_keepsakes))
                if met[1]:
                    talk = met[1]
                elif not gift.get("settled", True):
                    talk = {"status": "gift_scene_open"}
                else:
                    talk = company.talk(talk_first)
        finally:
            record(gift=gift)
            record(talk=talk)
        if not (gift.get("settled", True) and talk.get("settled", True)):
            return
        with macro._input_stop(min(deadline - _MORE_BEFORE_END_S, time.monotonic() + MORE_SECONDS)) as stop:
            company.stop = stop
            if talk_first != "NPC_Dusa_01":
                company.lookouts.append(_TABLES)  # Dusa's place, out of the picture from the others (review)
            for _ in range(MORE_COMPANY):
                if stop - time.monotonic() < _MORE_LEAST_S:
                    break
                met = {"status": "interrupted"}
                try:
                    met = company.another(gifts=known_keepsakes is not None)
                finally:
                    record(also=met)
                if not met.get("target") or not met.get("settled", True):
                    break


class _Visit:
    def __init__(self, refused, missing, macro, bridge, stop):
        self.refused = refused
        self.missing = missing
        self.macro = macro
        self.bridge = bridge
        self.stop = stop
        self.safe = _safety(macro)
        self.places = {}
        self.given, self.talked = set(), set()  # names this was tried with on this visit
        self.gone = set()  # no prompt at their place: they may have left without the row going
        self.lookouts = list(_LOOKOUTS)

    def _rows(self, obs):
        if not _world(obs):
            return {}
        from agent.env.lightning import in_box

        box = picture_box(obs)
        drawn = {}
        for row in obs["house"].get("characters") or ():
            place = row.get("x"), row.get("y")
            if None not in place and row["id"] not in self.gone and in_box(box, place):
                drawn[row["id"]] = row
        # Forget somebody who is missing from a place we can see. Never use
        # an off-screen row to update their place or eligibility.
        for npc_id, row in list(self.places.items()):
            if npc_id not in drawn and in_box(box, (row["x"], row["y"])):
                del self.places[npc_id]
        self.places.update({npc_id: {key: row[key] for key in ("id", "name", "x", "y")}
                            for npc_id, row in drawn.items()})
        return drawn

    def _active(self, obs, npc_id):
        row = self._rows(obs).get(npc_id) or {}
        return row if row.get("usePrompt") and row.get("promptTarget") else {}

    def _walk(self, place, until, *, abort=None):
        def away(obs):
            self._rows(obs)
            return not _world(obs) or (abort is not None and abort(obs))

        obs = self.bridge.policy_obs() or {}
        if not _world(obs):
            return  # a dialogue opened on the last walk
        out, into, lounge = lounge_way(obs, place)
        end = min(self.stop, time.monotonic() + (_LOUNGE_APPROACH_S if out or lounge else _APPROACH_S))

        def over(obs):
            return away(obs) or until(obs)

        def legs(points, *, inward):
            return all(lounge_leg(self.macro, self.bridge, point, end, inward=inward, until=over)
                       and not over(self.bridge.policy_obs() or {}) for point in points)

        try:
            with self.macro._input_stop(end):
                if not legs(out, inward=False):
                    return
                if into and into[0] == LOUNGE[0]:
                    if not walk_hall(self.macro, self.bridge, LOUNGE[0], until=until, deadline=end, abort=away):
                        return
                if not legs(into, inward=True):
                    return
                # The Hall's net ends at the lounge's door.
                if not lounge and not walk_hall(self.macro, self.bridge, place, until=until, deadline=end, abort=away):
                    return
                obs = self.bridge.policy_obs() or {}
                left = end - time.monotonic()
                if left > 0 and not away(obs) and not until(obs):
                    self.macro.walk_to(*place, radius=90, timeout=left, until=over, abort=away)
        except MacroError:
            return

    def _approach(self, npc):
        npc_id = npc["id"]
        self._walk((npc["x"], npc["y"]), lambda obs: self._active(obs, npc_id),
                   abort=lambda obs: npc_id not in self.places)
        self._wait(lambda obs: self._active(obs, npc_id) or npc_id not in self.places, _PROMPT_TIMEOUT)

    def _wait(self, condition, seconds):
        left = min(seconds, self.stop - time.monotonic())
        if left <= 0:
            return None
        return _wait(self.bridge, HALL, condition, left, safe=self.safe)

    def _settle(self, deadline, observe=None):
        quiet = None
        next_click = 0.0
        while time.monotonic() < deadline:
            self.safe()
            obs = self.bridge.policy_obs() or {}
            now = time.monotonic()
            if now >= deadline or (obs and (not _in_hall(obs) or obs.get("screen") == "PauseScreen")):
                break
            if observe is not None:
                observe(obs)
            if _world(obs):
                if quiet is None:
                    quiet = now
                if now - quiet >= _GIFT_SETTLE:
                    return True
            else:
                quiet = None
            if _talking(obs) and now >= next_click:
                advance_hall_dialogue(self.macro, obs)
                next_click = now + 0.6
            time.sleep(min(_POLL, max(0, deadline - time.monotonic())))
        return False

    def _candidate(self, obs, tried, key):
        drawn = self._rows(obs)
        hero = obs.get("hero") or {}
        here = hero.get("x"), hero.get("y")
        ranked = []
        for npc_id, npc in self.places.items():
            if npc_id in tried:
                continue
            rank = key(npc, drawn.get(npc_id) or {})
            if rank is not None:
                distance = math.dist(here, (npc["x"], npc["y"])) if None not in here else 0
                ranked.append((rank, distance, npc_id))
        return self.places[min(ranked)[2]] if ranked else None

    def _try(self, key, act, fallback):
        tried = set()
        result = {"status": fallback}
        while time.monotonic() < self.stop:
            obs = self.bridge.policy_obs() or {}
            if not _world(obs):
                return {"status": "house_unavailable"}
            npc = self._candidate(obs, tried, key)
            if npc is None:
                if not self.lookouts:
                    return result
                lookout = self.lookouts.pop(0)
                self._walk(lookout, lambda seen: self._candidate(seen, tried, key) is not None)
                continue
            tried.add(npc["id"])
            self._approach(npc)
            self.safe()
            at = self.bridge.policy_obs() or {}
            if time.monotonic() >= self.stop:
                break
            if not (active := self._active(at, npc["id"])):
                result = {"target": npc["name"],
                          "status": "character_gone" if npc["id"] not in self.places else "prompt_unavailable"}
                self.gone.add(npc["id"])
                self.places.pop(npc["id"], None)
                continue
            result, pressed = act(at, active)
            if pressed:
                return result
        return dict(result, status="time_limit")

    def _give(self, obs, row):
        name = row["name"]
        self.given.add(name)
        result = {"target": name}
        amount = _nectar_amount(row)
        before = obs["house"].get("nectar")
        if not amount:
            self.missing[name] = self.missing.get(name, 0) + 1
            return dict(result, status="nectar_prompt_unavailable"), False
        self.missing.pop(name, None)
        if before is None:
            return dict(result, status="nectar_count_unavailable"), False
        if before - amount < NECTAR_RESERVE:
            return dict(result, status="nectar_reserved", nectar_before=before), False
        self.safe()
        # The game takes whatever is offered at the press: Ambrosia too.
        fresh = self.bridge.policy_obs() or {}
        if (_nectar_amount(self._active(fresh, row["id"])) != amount
                or fresh["house"].get("nectar") != before):
            return dict(result, status="offer_changed", nectar_before=before), False
        if self.macro.c.tap("gift") is False:
            return dict(result, status="input_unavailable"), True

        def changed_or_talking(seen):
            return (_talking(seen)
                    or (seen.get("house") or {}).get("nectar") == before - amount)

        seen = self._wait(changed_or_talking, _GIFT_CONFIRM_S)
        if seen is None:
            current = self.bridge.policy_obs() or {}
            same_count = (current.get("house") or {}).get("nectar") == before
            active = self._active(current, row["id"])
            refused = same_count and bool(active) and not _nectar_amount(active)
            if refused:
                self.refused[name] = "refused"
            return dict(result, status="refused" if refused else "unconfirmed",
                        nectar_before=before, settled=_world(current)), True
        after = None

        def spent(frame):
            nonlocal after
            if (frame.get("house") or {}).get("nectar") == before - amount:
                after = before - amount

        # Finish the dialogue even if the HUD never confirms the spend.
        spent(seen)
        settled = self._settle(min(self.stop, time.monotonic() + _GIFT_SCENE_S), spent)
        if after is not None:
            self.refused.pop(name, None)
        return dict(result, status="gifted" if after is not None else "unconfirmed",
                    nectar_before=before, nectar_after=after, settled=settled), True

    def _converse(self, obs, row):
        name = row["name"]
        self.talked.add(name)
        result = {"target": name}
        if not row.get("talkPrompt"):
            return dict(result, status="nothing_to_say"), False
        self.safe()
        if not self._active(self.bridge.policy_obs() or {}, row["id"]).get("talkPrompt"):
            return dict(result, status="prompt_changed"), False
        if self.macro.interact() is False:
            return dict(result, status="input_unavailable"), True
        if self._wait(_talking, _MENU_TIMEOUT) is None:
            return dict(result, status="no_dialogue"), True
        done = self._settle(self.stop)
        if done:
            self.missing.pop(name, None)  # a talk may have been what the gift waited for
        return dict(result, status="talked" if done else "dialogue_open", settled=done), True

    def meet(self, name):
        """Look for `name`, then give and talk in one go: (gift, talk), each None if it is still to be had.

        The game moves Dusa about the Hall once they have met (NPCData.lua, from 24681)."""
        gift = talk = None
        end = min(self.stop, time.monotonic() + _SEEK_S)

        def seen(obs=None):
            return next((npc for npc in self.places.values() if npc["name"] == name), None)

        self._rows(self.bridge.policy_obs() or {})
        for lookout in _HAUNTS:
            if seen() or time.monotonic() >= end:
                break
            self._walk(lookout, lambda obs: self._rows(obs) and seen())
        npc = seen()
        if npc is None:
            return gift, talk
        self._approach(npc)
        for act in (self._give, self._converse):
            self.safe()
            obs = self.bridge.policy_obs() or {}
            row = self._active(obs, npc["id"])  # none while a scene is open
            if not row or time.monotonic() >= self.stop:
                break
            result, pressed = act(obs, row)
            if pressed and act == self._give:
                gift = result
            elif pressed:
                talk = result
        self.gone.add(npc["id"])  # enough of her for this visit
        self.places.pop(npc["id"], None)
        return gift, talk

    def another(self, gifts=True):
        """Somebody he has not been to with both, for a gift and a talk in one go.

        No gifts before the keepsake rack has been read, as for the first one."""
        def rank(npc, drawn):
            name = npc["name"]
            done = name in self.talked and (name in self.given or not gifts)
            return None if name not in _KEEPSAKES or name in _UNPROVEN or done else 0

        def both(obs, row):
            name, met = row["name"], {"target": row["name"]}
            left_alone = name in self.refused or self.missing.get(name, 0) >= _MISSING_LINES
            if gifts and name not in self.given and (_nectar_amount(row) or not left_alone):
                given, pressed = self._give(obs, row)
                met["gift"] = given["status"]
                if pressed and not given.get("settled", True):
                    return dict(met, status="gift_scene_open", settled=False), True
            self.given.add(name)
            obs = self.bridge.policy_obs() or {}
            row = self._active(obs, row["id"])
            if name not in self.talked and row:
                talk, _ = self._converse(obs, row)
                met.update(talk=talk["status"], settled=talk.get("settled", True))
                # Some gift lines wait for a talk (GiftScripts.lua, CanReceiveGift; review).
                row = self._active(self.bridge.policy_obs() or {}, row["id"])
                if met.get("gift") == "nectar_prompt_unavailable" and met["settled"] and _nectar_amount(row):
                    given, _ = self._give(self.bridge.policy_obs() or {}, row)
                    met.update(gift=given["status"], settled=given.get("settled", True))
            self.talked.add(name)
            new = met.get("gift") == "gifted" or met.get("talk") == "talked"
            return dict(met, status="met" if new else "nothing_new"), True

        return self._try(rank, both, "nobody_else")

    def gift(self, owned):
        obs = self.bridge.policy_obs() or {}
        if not _world(obs):
            return {"status": "house_unavailable"}  # a loading frame has no House
        count = obs["house"].get("nectar")
        if count is not None and count <= NECTAR_RESERVE:
            return {"status": "nectar_reserved", "nectar_before": count}
        if owned is None:
            return {"status": "ownership_unknown", "nectar_before": count}  # the rack has not been read yet
        owned = set(owned) | {obs["house"].get("equippedKeepsake")}

        def rank(npc, drawn):
            name = npc["name"]
            shown = bool(_nectar_amount(drawn))
            if name not in _KEEPSAKES or name in _UNPROVEN:
                return None
            if not shown and (name in self.refused or self.missing.get(name, 0) >= _MISSING_LINES):
                return None
            return _KEEPSAKES[name] in owned, not shown

        return self._try(rank, self._give, "no_eligible_target")

    def talk(self, first):
        def rank(npc, drawn):
            name = npc["name"]
            if name not in _KEEPSAKES or name in _UNPROVEN:
                return None
            return name != first, not bool(drawn.get("talkPrompt"))

        # Look where the one stands whose talk matters, before somebody else gets it.
        lookout = _SEEN_FROM.get(first)
        if lookout in self.lookouts and all(npc["name"] != first for npc in self.places.values()):
            self.lookouts.remove(lookout)
            self._walk(lookout, lambda seen: self._rows(seen) and any(
                npc["name"] == first for npc in self.places.values()))
        return self._try(rank, self._converse, "nothing_to_say")
