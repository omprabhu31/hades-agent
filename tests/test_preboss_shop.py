"""Closed-loop Charon purchases with drawn ware labels and a visible HUD."""
import math
import os
from pathlib import Path

import pytest

import agent.macro.driver as driver
from agent.macro.driver import Macro, collectable_pickups
from agent.macro.rules import ware_order, ware_room, ware_wanted

BAG, FOOD_SLOT, KIT_SLOT = (10182.4, 6287.9), (10336.2, 6217.5), (10019.8, 6362.2)


class FakePreBoss:
    """A_PreBoss01 with priced wares. `wares` maps id to (x, y, kind, name,
    price, effect); effect is 'heal', 'heart', 'boon' or None."""

    def __init__(self, hp, max_hp, money, wares, room="A_PreBoss01"):
        self.hero = {"x": 10180.0, "y": 6700.0, "hp": hp, "maxHp": max_hp, "money": money}
        self.wares = dict(wares)
        self.room = room
        self.screens = []
        self.presses = []  # (id, bought)
        self.bought = []
        self.hide_hud = None  # n: every n-th frame from the first has HP and Obols blanked
        self.frames = 0
        self.hide_balance = False
        self.hud_until_move = False
        self.stop_short = False
        self.legacy = False
        self.walks = []
        # Live 2026-12-04 (live052c): the ware pedestal stops the hero 51+
        # units from the ware centre, and the prompt is drawn at 51-99 units.
        self.pedestal = None  # standoff distance the hero cannot get inside

    def obs(self):
        pickups = []
        here = (self.hero["x"], self.hero["y"])
        # The game draws one use prompt at a time (UIScripts.lua ActiveUseTarget):
        # with a pedestal, the nearest ware within 51-99 units holds it.
        in_band = sorted((math.dist(here, w[:2]), i) for i, w in self.wares.items()
                         if 51 <= math.dist(here, w[:2]) <= 99)
        prompt_id = in_band[0][1] if in_band else None
        for ware_id, (x, y, kind, name, price, effect) in self.wares.items():
            distance = math.dist((self.hero["x"], self.hero["y"]), (x, y))
            row = {"id": ware_id, "x": x, "y": y, "kind": kind, "blocking": False}
            if not self.legacy:
                row["ware"] = True
                if distance <= 100:
                    drawn_kind = {"heal": "RoomRewardHealDrop", "heart": "RoomRewardMaxHealthDrop"}.get(effect)
                    prompt = (ware_id == prompt_id) if self.pedestal else distance < 1
                    row.update(kind=drawn_kind or name or kind, cost=price, usePrompt=prompt)
            if name:
                row["name"] = name
            pickups.append(row)
        hero = dict(self.hero)
        self.frames += 1
        if self.hide_hud and self.frames % self.hide_hud == 1:
            # The HUD auto-hides and the bridge blanks what it no longer shows.
            hero.update(hp=None, maxHp=None, money=None)
        if self.hud_until_move:
            hero.update(hp=None, maxHp=None, money=None)
        if self.hide_balance:
            hero["money"] = None
        return {"room": {"name": self.room, "depth": 13, "biome": "Tartarus", "combat": False},
                "hero": hero, "pickups": pickups, "screens": list(self.screens), "wareLabels": not self.legacy}

    def walk(self, x, y, **kwargs):
        self.walks.append((x, y))
        if (x, y) != (self.hero["x"], self.hero["y"]):
            self.hud_until_move = False
        if self.pedestal:
            # The hero ends on the approach side at the pedestal standoff
            # whatever the walk returns; it arrives only if that is within the
            # requested radius or the walk's stop condition holds there.
            self.hero.update(x=x, y=y + self.pedestal)
            until = kwargs.get("until")
            return self.pedestal <= kwargs.get("radius", 0) or bool(until and until(self.obs()))
        self.hero.update(x=x + (20 if self.stop_short else 0), y=y)
        return True

    def interact(self):
        here = (self.hero["x"], self.hero["y"])
        if self.pedestal:
            # Interact acts on the ware holding the drawn prompt, if any.
            ware_id = next((r["id"] for r in self.obs()["pickups"] if r.get("usePrompt")), None)
        else:
            ware_id = next((i for i, w in self.wares.items() if math.dist(here, w[:2]) < 1), None)
        if ware_id is None:
            self.presses.append((None, False))
            return
        _x, _y, _kind, _name, price, effect = self.wares[ware_id]
        hp, max_hp = self.hero["hp"], self.hero["maxHp"]
        # The game refuses a ware it cannot afford, and food at full HP
        # (ConsumableData.lua RoomRewardHealDrop PurchaseRequirements).
        if price > self.hero["money"] or effect == "heal" and hp >= max_hp:
            self.presses.append((ware_id, False))
            return
        self.presses.append((ware_id, True))
        self.hero["money"] -= price
        if effect == "heal":
            self.hero["hp"] = min(max_hp, hp + round(0.4 * max_hp))
        elif effect == "heart":
            self.hero.update(hp=hp + 25, maxHp=max_hp + 25)
        elif effect == "boon":
            self.screens = ["BoonMenu"]
        del self.wares[ware_id]
        self.bought.append(ware_id)


def macro_for(room, monkeypatch):
    macro = Macro.__new__(Macro)
    macro.obs = room.obs

    def snapshot():
        obs = macro.obs()
        return obs, room.frames, 1, driver.time.monotonic()

    macro._snapshot = snapshot
    macro.walk_with_detours = room.walk
    macro._walk_geometry = lambda *args, **kwargs: False
    macro.walk_to = room.walk
    macro.interact = room.interact
    macro.wake_hud = lambda movement="down": None
    monkeypatch.setattr(driver, "_wait", lambda s: None)
    macro.new_visit()
    return macro


def run_room(room, macro, steps=12):
    """The run loop's part: a boon menu is picked and closed, then pickups
    are tried again on a fresh frame until nothing more is attempted."""
    for _ in range(steps):
        room.screens = []
        if not collectable_pickups(room.obs()):
            return
        if macro.collect_pickups() == 0 and not macro.last_pass_pressed_ware():
            return
    raise AssertionError("the macro kept pressing wares")


def boon_ware(price=150):
    return (*BAG, "loot", "DionysusUpgrade", price, "boon")


def test_dear_pom_is_never_pressed_after_buying_a_boon(monkeypatch):
    room = FakePreBoss(16, 150, 220, {
        2000086: boon_ware(),
        2000088: (*KIT_SLOT, "loot", "StackUpgrade", 100, "boon"),
        2000087: (*FOOD_SLOT, "consumable", "RoomRewardMetaPointDrop", 25, None),
    })
    run_room(room, macro_for(room, monkeypatch))
    assert room.presses == [(2000086, True)]
    assert room.hero["money"] == 70 and room.hero["hp"] == 16


@pytest.mark.parametrize("name", ["A_PreBoss01", "A_Shop01", "C_Shop01"])
def test_shop_inspects_nearer_consumables_before_boon(monkeypatch, name):
    room = FakePreBoss(31, 150, 261, {
        2000086: boon_ware(),
        2000088: (*KIT_SLOT, "consumable", None, 125, "heart"),
        2000087: (*FOOD_SLOT, "consumable", None, 50, "heal"),
    }, room=name)
    run_room(room, macro_for(room, monkeypatch))
    assert room.presses == [(2000088, True), (2000087, True)]
    assert room.hero["hp"] == 126 and room.hero["maxHp"] == 175 and room.hero["money"] == 86


@pytest.mark.parametrize("name", ["A_PreBoss01", "A_Shop01"])
def test_hurt_hero_checks_unread_food_before_spending_the_meal_money(monkeypatch, name):
    room = FakePreBoss(20, 200, 125, {
        1: (10180, 6326, "consumable", None, 125, "heart"),
        2: (10313, 6211, "consumable", None, 50, "heal"),
    }, room=name)
    room.pedestal = 70
    run_room(room, macro_for(room, monkeypatch))
    assert room.bought == [2]
    assert room.hero["hp"] == 100 and room.hero["money"] == 75


@pytest.mark.parametrize(("hp", "money", "meal_price", "first"), [
    (20, 150, 73, 2),
    (20, 125, 135, 1),
    (20, 175, 50, 1),
    (190, 125, 50, 1),
])
def test_meal_check_respects_drawn_price_and_health(monkeypatch, hp, money, meal_price, first):
    room = FakePreBoss(hp, 200, money, {
        1: (10180, 6326, "consumable", None, 125, "heart"),
        2: (10180, 6193, "consumable", None, meal_price, "heal"),
    })
    run_room(room, macro_for(room, monkeypatch))
    assert room.bought[0] == first
    if money == 175:
        assert room.bought == [1, 2]


@pytest.mark.parametrize("case", ["no meal", "unreachable", "short budget", "hidden HP"])
def test_meal_check_keeps_the_heart_available(monkeypatch, case):
    heart = (10180, 6326, "consumable", None, 125, "heart")
    other = (10180, 6193, "consumable", None, 50, "heal")
    if case == "no meal":
        other = (*other[:3], "RoomRewardMetaPointDrop", 25, None)
    room = FakePreBoss(20, 200, 125, {1: heart, 2: other})
    macro = macro_for(room, monkeypatch)
    clock = [10.0]
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])

    def walk(x, y, **kwargs):
        if (x, y) == other[:2] and case == "unreachable":
            room.walks.append((x, y))
            clock[0] += kwargs["timeout"]
            # The blocked walk made partial progress before timing out.
            room.hero.update(x=x, y=y + 120)
            return False
        clock[0] += 0.1
        return room.walk(x, y, **kwargs)

    macro.walk_to = walk
    if case == "short budget":
        macro._shop_deadline = 11.5
    if case == "hidden HP":
        def obs_without_hp():
            obs = room.obs()
            obs["hero"].update(hp=None, maxHp=None)
            return obs
        macro.obs = obs_without_hp

    assert macro.collect_pickups() == 1
    assert room.bought == [1]
    if case in {"no meal", "unreachable"}:
        assert room.walks == [heart[:2], other[:2], heart[:2]]
    else:
        assert room.walks == [heart[:2]]


@pytest.mark.parametrize("remaining", [0.5, 0])
def test_food_prompt_can_be_pressed_before_the_deadline(monkeypatch, remaining):
    meal = (10180, 6700, "consumable", None, 50, "heal")
    room = FakePreBoss(20, 200, 50, {1: meal})
    macro = macro_for(room, monkeypatch)
    monkeypatch.setattr(driver.time, "monotonic", lambda: 10.0)
    macro._shop_deadline = 10 + remaining
    assert macro.collect_pickups() == int(remaining > 0)
    assert room.presses == ([(1, True)] if remaining else [])


def test_deadline_at_the_controller_suppresses_a_late_food_press(monkeypatch):
    room = FakePreBoss(20, 200, 50, {1: (10180, 6700, "consumable", None, 50, "heal")})
    macro = macro_for(room, monkeypatch)
    clock = [10.0]
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(driver, "_wait", lambda s: clock.__setitem__(0, clock[0] + s))
    macro._shop_deadline = 10.5

    class Controller:
        def tap(self, button, hold_s):
            room.interact()

    def slow_guard():
        clock[0] += 0.5

    macro.c = Controller()
    macro._guard_observations = slow_guard
    macro.interact = lambda: Macro.interact(macro)
    assert macro.collect_pickups() == 0
    assert room.presses == [] and not macro._ware_presses
    assert not macro.last_pass_pressed_ware() and not macro.last_pass_pressed()


@pytest.mark.parametrize("failed_return", ["short of prompt", "blocked"])
def test_failed_return_retries_the_heart_before_other_wares(monkeypatch, failed_return):
    room = FakePreBoss(20, 200, 125, {
        1: (10180, 6700, "consumable", None, 125, "heart"),
        2: (10180, 6525, "consumable", "RoomRewardMetaPointDrop", 25, None),
    })
    macro = macro_for(room, monkeypatch)
    monkeypatch.setattr(driver.time, "monotonic", lambda: 10.0)
    macro._shop_deadline = 15.8

    heart_pose = (10180, 6700)

    def walk(x, y, **kwargs):
        if (x, y) == heart_pose and len(room.walks) == 1:
            room.walks.append((x, y))
            room.hero.update(x=x + 20, y=y)
            return failed_return == "short of prompt"
        return room.walk(x, y, **kwargs)

    macro.walk_to = walk
    assert macro.collect_pickups() == 1
    assert room.bought == [1]
    assert room.walks == [(10180, 6525), heart_pose, heart_pose]


@pytest.mark.parametrize("kind", ["heal", None])
@pytest.mark.parametrize("distance", [175, 400, 600])
@pytest.mark.parametrize("left", [4.64, 6.2, 8.0])
def test_a_slow_walk_never_loses_both_purchases(monkeypatch, left, distance, kind):
    # 160 final review (Grok): at 250 units/s with 4.64 s left the check of a
    # ware 400 or 600 units away left no time to come back for the Heart.
    room = FakePreBoss(20, 200, 125, {
        1: (10180, 6700, "consumable", None, 125, "heart"),
        2: (10180, 6700 - distance, "consumable", None, 50, kind),
    })
    macro = macro_for(room, monkeypatch)
    clock = [10.0]
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    macro._shop_deadline = 10.0 + left
    macro._shop_refund = 0.0

    def walk(x, y, **kwargs):
        gap = math.dist((room.hero["x"], room.hero["y"]), (x, y))
        until = min(clock[0] + kwargs["timeout"], macro._walk_stop_at)
        if clock[0] + gap / 250 > until:
            part = (until - clock[0]) * 250 / gap
            room.hero.update(x=room.hero["x"] + part * (x - room.hero["x"]),
                             y=room.hero["y"] + part * (y - room.hero["y"]))
            clock[0] = until
            return False
        clock[0] += gap / 250
        return room.walk(x, y, **kwargs)

    macro.walk_to = walk
    assert macro.collect_pickups() == 1
    if left > 6 and distance <= 400:
        assert room.bought == [2 if kind else 1]


def test_an_incomplete_scan_after_the_meal_check_keeps_the_heart(monkeypatch):
    # 160 final review (Claude): one failed scan dropped the deferred Heart.
    room = FakePreBoss(20, 200, 125, {
        1: (10180, 6700, "consumable", None, 125, "heart"),
        2: (10180, 6525, "consumable", "RoomRewardMetaPointDrop", 25, None),
    })
    macro = macro_for(room, monkeypatch)
    monkeypatch.setattr(driver.time, "monotonic", lambda: 10.0)

    def obs():
        frame = room.obs()
        if room.hero["y"] == 6525:
            frame["pickupsComplete"] = False
            frame["pickups"] = [w for w in frame["pickups"] if w["id"] != 1]
        return frame

    macro.obs = obs
    assert macro.collect_pickups() == 1
    assert room.bought == [1]


def test_a_cheap_meal_is_bought_at_its_prompt_when_the_purse_covers_both(monkeypatch):
    # 160 final review (Claude): 173 Obols cover the Heart and a 40-Obol meal,
    # but he walked back to the Heart first and could run out of time.
    room = FakePreBoss(20, 200, 173, {
        1: (10180, 6700, "consumable", None, 125, "heart"),
        2: (10180, 6525, "consumable", None, 40, "heal"),
    })
    run_room(room, macro_for(room, monkeypatch))
    assert room.bought == [2, 1]


@pytest.mark.parametrize("stage", ["meal check", "purchase"])
def test_interrupted_shop_actions_preserve_purchase_attempts(monkeypatch, stage):
    room = FakePreBoss(20, 200, 125, {
        1: (10180, 6700, "consumable", None, 125, "heart"),
        2: (10180, 6525, "consumable", "RoomRewardMetaPointDrop", 25, None),
    })
    macro = macro_for(room, monkeypatch)
    monkeypatch.setattr(driver.time, "monotonic", lambda: 10.0)

    def interrupted(*args, **kwargs):
        raise driver.InputOverride("fake interruption")

    if stage == "meal check":
        macro.walk_to = interrupted
    else:
        macro.interact = interrupted
    for _ in range(3):
        room.hero.update(x=10180, y=6700)
        with pytest.raises(driver.InputOverride):
            macro.collect_pickups()
        assert macro._pickup_tries[(room.room, 1)] == 0
        assert not macro._ware_presses
        assert not macro.last_pass_pressed_ware() and not macro.last_pass_pressed()
    macro.walk_to = room.walk
    macro.interact = room.interact
    assert macro.collect_pickups() == 1
    assert room.bought == [1]


@pytest.mark.parametrize("purchase", ["heart", "bag"])
def test_nearby_meal_is_checked_with_less_than_a_full_return_allowance(monkeypatch, purchase):
    room = FakePreBoss(4, 175, 164, {
        1: (10180, 6700, "loot", "ware", 125, "boon") if purchase == "bag"
        else (10180, 6700, "consumable", None, 125, "heart"),
        2: (10180, 6525, "consumable", None, 50, "heal"),
    })
    macro = macro_for(room, monkeypatch)
    monkeypatch.setattr(driver.time, "monotonic", lambda: 10.0)
    macro._shop_deadline = 18.0 if purchase == "bag" else 14.64
    assert macro.collect_pickups() == 1
    assert room.bought == [2]


@pytest.mark.parametrize("interrupt", ["room change", "screen", "death", "probe deadline", "press reserve"])
def test_meal_check_stops_on_interruption_or_expiry(monkeypatch, interrupt):
    room = FakePreBoss(20, 200, 125, {
        1: (10180, 6700, "consumable", None, 125, "heart"),
        2: (10180, 6525, "consumable", "RoomRewardMetaPointDrop", 25, None),
        3: (10180, 6450, "consumable", None, 50, "heal"),
    })
    macro = macro_for(room, monkeypatch)
    clock = [10.0]
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    macro._shop_deadline = 15.0
    macro._shop_refund = 0.0
    if interrupt == "press reserve":
        del room.wares[3]

    def walk(x, y, **kwargs):
        arrived = room.walk(x, y, **kwargs)
        if (x, y) == (10180, 6525):
            if interrupt == "room change":
                room.room = "A_Combat01"
            elif interrupt == "screen":
                room.screens = ["PauseScreen"]
            elif interrupt == "death":
                room.hero["dead"] = True
            else:
                clock[0] = macro._walk_stop_at
        elif (x, y) == (10180, 6700) and interrupt == "press reserve":
            clock[0] = 14.2
        return arrived

    macro.walk_to = walk
    expected = int(interrupt == "probe deadline")
    assert macro.collect_pickups() == expected
    assert room.presses == ([(1, True)] if expected else [])
    assert (10180, 6450) not in room.walks
    if interrupt == "press reserve":
        assert (10180, 6700) in room.walks


def test_readable_nonfood_does_not_wait_for_its_prompt(monkeypatch):
    room = FakePreBoss(20, 200, 125, {
        1: (10180, 6700, "consumable", None, 125, "heart"),
        2: (10180, 6525, "consumable", None, 125, "heart"),
    })
    macro = macro_for(room, monkeypatch)
    waits = []
    monkeypatch.setattr(driver, "_wait", waits.append)

    def walk(x, y, **kwargs):
        room.stop_short = y == 6525
        return room.walk(x, y, **kwargs)

    macro.walk_to = walk
    assert macro.collect_pickups() == 1
    assert room.bought == [1]
    assert waits == [0.8]


def test_rejected_pickup_snapshot_does_not_count_a_ware_press(monkeypatch):
    room = FakePreBoss(20, 200, 50, {1: (10180, 6700, "consumable", None, 50, "heal")})
    macro = macro_for(room, monkeypatch)
    snap = macro._snapshot

    def snapshot_on_pause():
        obs, frame, speed, timestamp = snap()
        obs["screens"] = ["PauseScreen"]
        return obs, frame, speed, timestamp

    macro._snapshot = snapshot_on_pause
    assert macro.collect_pickups() == 0
    assert room.presses == [] and not macro._ware_presses
    assert not macro.last_pass_pressed_ware() and not macro.last_pass_pressed()


def test_the_styx_shop_buys_the_heart_then_a_boon_at_low_hp(monkeypatch):
    # D_Hub sells no food (StoreData.D_WorldShop); kept Obols are lost after
    # it, so a low hero buys there too (review of f20e406).
    room = FakePreBoss(30, 150, 300, {
        2000086: boon_ware(),
        2000087: (*FOOD_SLOT, "consumable", None, 125, "heart"),
    }, room="D_Hub")
    run_room(room, macro_for(room, monkeypatch))
    assert room.bought == [2000087, 2000086] and room.hero["money"] == 25


def test_a_hud_that_hides_every_other_frame_does_not_end_the_shopping(monkeypatch):
    # The HUD auto-hides and the bridge blanks HP and Obols (review of
    # f20e406: on such a frame the round-2 rule dropped the boon and the run
    # loop went on to the doors).
    room = FakePreBoss(120, 150, 300, {
        2000086: boon_ware(),
        2000087: (*FOOD_SLOT, "consumable", None, 50, "heal"),
    })
    room.hide_hud = 2
    run_room(room, macro_for(room, monkeypatch))
    assert room.bought == [2000087, 2000086]
    assert room.hero["money"] == 100 and room.hero["hp"] == 150


def test_small_hp_deficit_preserves_obols_for_a_boon(monkeypatch):
    room = FakePreBoss(148, 150, 190, {
        2000086: boon_ware(),
        2000087: (*FOOD_SLOT, "consumable", None, 50, "heal"),
    })
    run_room(room, macro_for(room, monkeypatch))
    assert room.bought == [2000086]
    assert room.hero["money"] == 40 and room.hero["hp"] == 148


def test_identified_meal_beats_closer_heart_with_only_one_purchase_in_budget(monkeypatch):
    room = FakePreBoss(47, 150, 153, {
        1: (10180, 6650, "consumable", None, 125, "heart"),
        2: (10255, 6700, "consumable", None, 50, "heal"),
    })
    run_room(room, macro_for(room, monkeypatch))
    assert room.bought == [2]
    assert room.hero["hp"] == 107 and room.hero["money"] == 103


def test_movement_reveals_balance_for_an_affordable_meal(monkeypatch):
    room = FakePreBoss(20, 150, 50, {2000087: (*FOOD_SLOT, "consumable", None, 50, "heal")})
    room.hud_until_move = True
    run_room(room, macro_for(room, monkeypatch))
    assert room.presses == [(2000087, True)]
    assert room.hero["hp"] == 80 and room.hero["money"] == 0


@pytest.mark.parametrize("name", ["A_Shop01", "A_PreBoss01", "D_Hub"])
def test_meta_currency_and_gifts_are_never_bought(monkeypatch, name):
    room = FakePreBoss(60, 150, 140, {
        2000086: (*BAG, "consumable", "RoomRewardMetaPointDrop", 25, None),
        2000087: (*FOOD_SLOT, "consumable", "GiftDrop", 100, None),
        2000088: (*KIT_SLOT, "loot", "ZeusUpgrade", 150, "boon"),
    }, room=name)
    run_room(room, macro_for(room, monkeypatch))
    assert room.presses == [] and room.hero["money"] == 140


def test_mystery_bag_is_only_bought_in_preboss_and_styx_shops(monkeypatch):
    stock = {
        2000087: (*FOOD_SLOT, "ware", None, 125, "boon"),
        2000086: boon_ware(),
    }
    for name in ("A_PreBoss01", "D_Hub", "A_Shop01"):
        room = FakePreBoss(60, 150, 275, stock, room=name)
        run_room(room, macro_for(room, monkeypatch))
        expected = [(2000086, True)]
        if name != "A_Shop01":
            expected.insert(0, (2000087, True))
        assert room.presses == expected


def test_unreachable_meal_leaves_time_to_buy_a_reachable_boon(monkeypatch):
    room = FakePreBoss(20, 150, 300, {
        2000087: (*FOOD_SLOT, "consumable", None, 50, "heal"),
        2000086: boon_ware(),
    })
    macro = macro_for(room, monkeypatch)
    clock = [0.0]

    def walk(x, y, *, timeout, **kwargs):
        if (x, y) == FOOD_SLOT:
            clock[0] += timeout
            return False
        return room.walk(x, y)

    macro.walk_to = walk
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    assert macro.collect_pickups() == 1
    assert clock[0] == driver.WARE_WALK_S
    assert room.presses == [(2000086, True)] and room.hero["money"] == 150


@pytest.mark.parametrize("room_name, start, money", [
    ("B_PreBoss01", (9308.5, 7696.4), 321),  # live083, left without a purchase at 21 of 225 HP
    ("B_Shop01", (4456.4, 5588.9), 270),  # live083, ran out of time beside a 150 Obol boon
])
def test_the_walk_from_the_entrance_leaves_time_to_buy(monkeypatch, room_name, start, money):
    wares = {
        "B_PreBoss01": {2000090: (10418.5, 6352.3, "loot", "ArtemisUpgrade", 150, "boon"),
                        2000091: (10211.5, 6457.6, "consumable", None, 50, "heal")},
        "B_Shop01": {2000090: (5316.5, 4256.7, "loot", "AthenaUpgrade", 150, "boon"),
                     2000091: (5491.9, 4337.7, "consumable", None, 50, "heal")},
    }[room_name]
    room = FakePreBoss(21, 225, money, wares, room=room_name)
    room.hero.update(x=start[0], y=start[1])
    macro = macro_for(room, monkeypatch)
    clock = [0.0]

    def walk(x, y, *, timeout, **kwargs):
        """330 units a second in a straight line: the recorded visits' pace, detours included."""
        x0, y0 = room.hero["x"], room.hero["y"]
        distance = math.dist((x0, y0), (x, y))
        share = min(1.0, timeout * 330 / distance) if distance else 1.0
        clock[0] += share * distance / 330
        room.hero.update(x=x0 + share * (x - x0), y=y0 + share * (y - y0))
        if share < 1:
            return False
        return room.walk(x, y)

    macro.walk_to = walk
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    run_room(room, macro)
    assert room.bought == [2000091, 2000090]


def test_live083_shop_defers_until_the_entrance_walk_lands(monkeypatch):
    # live083 frames 66841 and 66889. The consumable never showed a price
    # or icon in this visit. Model it with the drawn food label from live084
    # frame 25308 so the simulated approach can end in a purchase.
    room = FakePreBoss(None, None, None, {
        2000090: (10418.5, 6352.3, "loot", "ArtemisUpgrade", 150, "boon"),
        2000091: (10211.5, 6457.6, "consumable", None, 50, "heal"),
        2000092: (10589.3, 6265.0, "loot", "StackUpgrade", 100, "boon"),
    }, room="B_PreBoss01")
    room.hero.update(x=9009.3, y=7965.7)
    macro = macro_for(room, monkeypatch)
    clock = [0.0]
    unlocked = False
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])

    def obs():
        frame = room.obs()
        frame["room"].update(depth=23, biome="Asphodel", exitsUnlocked=unlocked)
        frame["doors"] = [{"x": 11937.4, "y": 6134.2, "id": 543343, "lit": unlocked}]
        if not unlocked:
            for ware in frame["pickups"]:
                ware.pop("cost", None)
                ware.pop("usePrompt", None)
        return frame

    macro.obs = obs
    assert macro.collect_pickups() == 0
    entry_walks = list(room.walks)
    entry_deadline = macro.__dict__.get("_shop_deadline")

    clock[0] = 2.482
    unlocked = True
    room.hero.update(x=9280.8, y=7694, hp=21, maxHp=225, money=321)
    assert macro.collect_pickups() == 1
    assert room.presses == [(2000091, True)]
    assert room.hero["money"] == 271 and room.hero["hp"] > 21
    assert not entry_walks and entry_deadline is None


def test_live083_geometry_can_route_to_the_consumable_after_entry():
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", driver.planner.GEOMETRY_DIR.parent))
    grid = driver.planner.load("B_PreBoss01", runtime / "geometry")
    if grid is None:
        pytest.skip("requires B_PreBoss01 geometry")
    target = (10211.5, 6457.6)
    options = dict(allow_dash=False, approach=True, report_unsnapped=True)
    assert grid.plan((9009.3, 7965.7), target, 100, **options) is driver.planner.UNSNAPPED_START
    legs = grid.plan((9280.8, 7694), target, 100, **options)
    assert legs and legs is not driver.planner.UNSNAPPED_START
    assert grid.arrived(legs[-1].point, target, 100)


def test_live085b_preboss_hermes_is_an_ordinary_pickup_during_entry(monkeypatch):
    # Frames 30577 and 30892 contain a free blocking Hermes reward and its
    # boon menu. The locked exit must never defer a free reward.
    room = FakePreBoss(71, 225, 644, {}, room="B_PreBoss01")
    macro = macro_for(room, monkeypatch)
    hermes = {"id": 2000090, "kind": "loot", "name": "HermesUpgrade",
              "x": 10878.1, "y": 6545.7, "blocking": True}
    opened = []

    def obs():
        frame = room.obs()
        frame["room"].update(depth=23, biome="Asphodel", exitsUnlocked=False)
        frame.update(pickups=[] if opened else [hermes], screens=["BoonMenu"] if opened else [])
        return frame

    macro.obs = obs
    macro.interact = lambda: opened.append(True)
    assert macro.collect_pickups() == 1
    assert opened == [True]
    assert "_shop_deadline" not in macro.__dict__
    assert room.hero["money"] == 644


def test_an_unreachable_meal_at_the_far_end_leaves_time_for_the_boon(monkeypatch):
    # Codex review of 6328eca: the meal's walk used 6.7 s of an 11.7 s visit.
    meal, boon = (10211.5, 6457.6), (10418.5, 6352.3)
    room = FakePreBoss(21, 225, 321, {2000091: (*meal, "consumable", None, 50, "heal"),
                                      2000090: (*boon, "loot", "ArtemisUpgrade", 150, "boon")}, room="B_PreBoss01")
    room.hero.update(x=9308.5, y=7696.4)
    macro = macro_for(room, monkeypatch)
    clock = [0.0]

    def walk(x, y, *, timeout, **kwargs):
        spent = timeout if (x, y) == meal else min(timeout, 4.5)
        clock[0] += spent
        return (x, y) == boon and spent == 4.5 and room.walk(x, y)

    macro.walk_to = walk
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    assert macro.collect_pickups() == 1
    assert room.bought == [2000090]


def test_an_unreachable_ware_ends_the_visit(monkeypatch):
    room = FakePreBoss(21, 225, 321, {2000091: (30000.0, 6457.6, "consumable", None, 50, "heal")},
                       room="B_PreBoss01")
    macro = macro_for(room, monkeypatch)
    clock = [0.0]

    def walk(x, y, *, timeout, **kwargs):
        clock[0] += timeout
        return False

    macro.walk_to = walk
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    for _ in range(5):
        assert macro.collect_pickups() == 0
    assert clock[0] <= driver.SHOP_VISIT_S + 2 * driver.WARE_TRAVEL_MAX_S


def test_incomplete_scan_does_not_end_the_ware_approach(monkeypatch):
    room = FakePreBoss(20, 150, 50, {2000087: (*FOOD_SLOT, "consumable", None, 50, "heal")},
                       room="B_Shop01")
    macro = macro_for(room, monkeypatch)

    def obs():
        frame = room.obs()
        if not room.walks and room.frames > 1:
            frame.update(pickups=[], pickupsComplete=False)
        return frame

    macro.obs = obs
    assert macro.collect_pickups() == 1
    assert room.presses == [(2000087, True)]


@pytest.mark.parametrize("complete", [False, True])
def test_ware_arrival_waits_for_a_missing_consumable_only_if_scan_failed(monkeypatch, complete):
    room = FakePreBoss(20, 150, 50, {2000087: (*FOOD_SLOT, "consumable", None, 50, "heal")})
    room.walk(*FOOD_SLOT)
    macro = macro_for(room, monkeypatch)
    arrived = room.obs()
    missing = dict(arrived, pickups=[], pickupsComplete=complete)
    observations = iter((missing, arrived))
    macro.obs = lambda: next(observations)
    result = macro._ware_at_arrival(2000087, macro._geometry_visit(arrived), driver.time.monotonic() + 1)
    assert result == (missing if complete else arrived)


def test_unresolved_incomplete_scan_does_not_spend_a_ware_try(monkeypatch):
    room = FakePreBoss(20, 150, 50, {2000087: (*FOOD_SLOT, "consumable", None, 50, "heal")},
                       room="B_Shop01")
    macro = macro_for(room, monkeypatch)

    def obs():
        frame = room.obs()
        if room.frames > 1:
            frame.update(pickups=[], pickupsComplete=False)
        return frame

    macro.obs = obs
    assert macro.collect_pickups() == 0
    assert macro._pickup_tries.get((room.room, 2000087), 0) == 0
    assert not room.presses


def test_unreadable_meal_is_revisited_when_the_camera_settles(monkeypatch):
    room = FakePreBoss(20, 150, 50, {2000087: (*FOOD_SLOT, "consumable", None, 50, "heal")})
    macro = macro_for(room, monkeypatch)
    clock = [0.0]

    def obs():
        snapshot = room.obs()
        if clock[0] < 2:
            for row in snapshot["pickups"]:
                row.pop("cost", None)
                row.pop("usePrompt", None)
                row["kind"] = "consumable"
        return snapshot

    def wait(seconds):
        clock[0] = round(clock[0] + seconds, 6)

    macro.obs = obs
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(driver, "_wait", wait)
    assert macro.collect_pickups() == 1
    assert room.walks == [FOOD_SLOT, FOOD_SLOT] and room.presses == [(2000087, True)]


def test_random_pom_is_bought_as_a_run_ware(monkeypatch):
    room = FakePreBoss(150, 150, 50, {
        2000087: (*FOOD_SLOT, "consumable", "StoreRewardRandomStack", 50, None),
    }, room="B_Shop01")
    run_room(room, macro_for(room, monkeypatch))
    assert room.presses == [(2000087, True)] and room.hero["money"] == 0


def test_boon_menu_time_does_not_take_the_remaining_shop_budget(monkeypatch):
    room = FakePreBoss(150, 150, 300, {
        2000086: boon_ware(),
        2000088: (*KIT_SLOT, "loot", "StackUpgrade", 100, "boon"),
    })
    macro = macro_for(room, monkeypatch)
    clock = [0.0]
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    assert macro.collect_pickups() == 1 and room.screens == ["BoonMenu"]
    clock[0] += 10
    room.screens = []
    macro.pause_shop_budget(10)
    assert macro.collect_pickups() == 1
    assert room.presses == [(2000088, True), (2000086, True)]


def test_coarse_candidates_are_inspected_once_and_decided_on_arrival(monkeypatch):
    room = FakePreBoss(20, 150, 50, {
        2000086: (*BAG, "consumable", "GiftDrop", 25, None),
        2000087: (*FOOD_SLOT, "consumable", None, 50, "heal"),
        2000088: (*KIT_SLOT, "consumable", "RoomRewardMetaPointDrop", 25, None),
    })
    assert all("cost" not in p for p in room.obs()["pickups"])
    run_room(room, macro_for(room, monkeypatch))
    assert room.walks == [KIT_SLOT, BAG, FOOD_SLOT]
    assert room.presses == [(2000087, True)]


def test_legacy_preboss_retries_with_unknown_prices(monkeypatch):
    room = FakePreBoss(20, 150, 100, {
        2000086: boon_ware(),
        2000087: (*FOOD_SLOT, "consumable", None, 50, "heal"),
    })
    room.legacy = True
    run_room(room, macro_for(room, monkeypatch))
    assert room.presses == [(2000087, True), (2000086, False), (2000086, False)]


def test_legacy_preboss_keeps_the_detour_walk(monkeypatch):
    # Codex review of 57d93a0: with an old bridge, a blocked direct approach
    # must still go round as 045's walk_with_detours did.
    room = FakePreBoss(20, 150, 100, {2000087: (*FOOD_SLOT, "consumable", None, 50, "heal")})
    room.legacy = True
    macro = macro_for(room, monkeypatch)
    macro.walk_to = lambda *a, **k: False  # the direct approach is blocked
    run_room(room, macro)
    assert room.presses == [(2000087, True)] and room.hero["hp"] == 80


def test_legacy_detour_walk_stays_inside_the_shop_budget(monkeypatch):
    # Codex review of 5affe9f: the detour stages ran past the 8 s shop
    # deadline through the real walk_with_detours.
    room = FakePreBoss(20, 150, 100, {2000087: (*FOOD_SLOT, "consumable", None, 50, "heal")})
    room.legacy = True
    macro = macro_for(room, monkeypatch)
    del macro.walk_with_detours  # the real method
    clock, limits = [0.0], []
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])

    def blocked(*a, timeout=10, **k):
        limits.append(timeout)
        clock[0] += timeout
        return False
    macro.walk_to = blocked
    macro.walk_planned = lambda *a, total_timeout=25, **k: blocked(timeout=total_timeout)
    macro.hero_xy = lambda: (room.hero["x"], room.hero["y"])
    macro.collect_pickups()
    assert clock[0] <= driver.SHOP_VISIT_S + 1e-9 and room.presses == []


def test_ordinary_pickup_walk_does_not_use_the_shop_budget(monkeypatch):
    # Claude review of 5affe9f: after a purchase, a long walk to an ordinary
    # drop used up the running shop budget and the next ware was skipped.
    room = FakePreBoss(150, 150, 300, {
        2000086: boon_ware(),
        2000088: (*KIT_SLOT, "loot", "StackUpgrade", 100, "boon"),
    })
    macro = macro_for(room, monkeypatch)
    clock = [0.0]
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    assert macro.collect_pickups() == 1
    room.screens = []
    real_obs = room.obs

    def with_drop():
        obs = real_obs()
        obs["pickups"].append({"id": 7, "x": 0.0, "y": 0.0, "kind": "consumable", "blocking": False})
        return obs
    macro.obs = with_drop

    def slow_walk(x, y, **kwargs):
        if (x, y) == (0.0, 0.0):
            clock[0] += 9  # a long walk to the ordinary drop
            return False
        return room.walk(x, y, **kwargs)
    macro.walk_with_detours = slow_walk
    macro.collect_pickups()
    assert room.presses == [(2000088, True), (2000086, True)]


def test_stop_short_without_target_prompt_does_not_spend_a_press(monkeypatch):
    room = FakePreBoss(60, 150, 150, {2000086: boon_ware()})
    room.stop_short = True
    macro = macro_for(room, monkeypatch)
    assert macro.collect_pickups() == 0
    assert room.presses == [] and not macro._ware_presses


def test_a_price_change_during_the_walk_prevents_the_press(monkeypatch):
    room = FakePreBoss(140, 150, 150, {2000086: boon_ware(125)})
    macro = macro_for(room, monkeypatch)

    def walk(x, y, **kwargs):
        room.wares[2000086] = boon_ware(151)
        return room.walk(x, y, **kwargs)

    macro.walk_to = walk
    assert macro.collect_pickups() == 0
    assert room.presses == [] and not macro._ware_presses


def test_hidden_balance_during_the_walk_prevents_the_press(monkeypatch):
    room = FakePreBoss(140, 150, 150, {2000086: boon_ware(125)})
    macro = macro_for(room, monkeypatch)

    def walk(x, y, **kwargs):
        room.hide_balance = True
        return room.walk(x, y, **kwargs)

    macro.walk_to = walk
    assert macro.collect_pickups() == 0
    assert room.presses == [] and not macro._ware_presses


def test_a_missed_press_on_food_is_retried(monkeypatch):
    # Codex review 045 (P2): the game never received the first press (out of
    # range, or the input dropped); the second press buys the meal.
    room = FakePreBoss(20, 150, 50, {2000087: (*FOOD_SLOT, "consumable", None, 50, "heal")})
    real, dropped = room.interact, []

    def interact():
        if not dropped:
            dropped.append(True)
            return
        real()
    macro = macro_for(room, monkeypatch)
    macro.interact = interact
    assert macro.collect_pickups() == 0 and macro.last_pass_pressed_ware()
    run_room(room, macro)
    assert room.bought == [2000087] and room.hero["hp"] == 80 and room.hero["money"] == 0


def test_food_at_full_hp_is_skipped(monkeypatch):
    room = FakePreBoss(150, 150, 300, {2000087: (*FOOD_SLOT, "consumable", None, 50, "heal")})
    run_room(room, macro_for(room, monkeypatch))
    assert room.presses == [] and room.hero["money"] == 300


def test_no_ware_is_walked_to_without_obols(monkeypatch):
    room = FakePreBoss(20, 150, 0, {2000087: (*FOOD_SLOT, "consumable", None, 50, "heal")})
    run_room(room, macro_for(room, monkeypatch))
    assert room.presses == []


def test_blocking_room_reward_in_the_preboss_room_is_always_collected():
    # live032 frame 602370: without a shop the pre-boss room holds the door's
    # reward, which blocks the exit (a Heart at 30/150 HP).
    reward = {"id": 2000086, "x": 10477.4, "y": 6491.9, "kind": "loot", "name": "StackUpgrade", "blocking": True}
    obs = {"room": {"name": "A_PreBoss01"}, "hero": {"hp": 10, "maxHp": 150, "money": 0}, "pickups": [reward]}
    assert collectable_pickups(obs) == [reward]


@pytest.mark.parametrize("name, expected", [
    ("A_PreBoss01", True), ("B_PreBoss01", True), ("C_PreBoss01", True), ("D_Hub", True),
    ("A_Shop01", True), ("A_Combat03", False), ("A_Boss01", False), (None, False),
])
def test_ware_rooms(name, expected):
    assert ware_room(name) is expected


def test_ware_rule_uses_only_drawn_kind_name_and_obols():
    low = {"hp": 20, "maxHp": 150, "money": 200}
    unknown = {"kind": "ware"}
    boon = {"kind": "ZeusUpgrade", "cost": 200}
    food = {"kind": "RoomRewardHealDrop", "cost": 50}
    assert not ware_wanted(unknown, low)
    assert ware_wanted(boon, low) and ware_wanted(food, low)
    assert not ware_wanted(boon, {"money": None})
    assert not ware_wanted(boon, {**low, "money": 199})
    assert ware_order(food) < ware_order(boon) < ware_order({**unknown, "cost": 125})


def test_modern_ware_approach_runs_under_the_input_gate(monkeypatch):
    # Grok review of 607977f: the modern approach called _walk_geometry and
    # walk_to directly, outside the deadline gate, so a geometry dash could
    # come after the ware walk's deadline.
    room = FakePreBoss(150, 150, 300, {2000086: boon_ware()})
    macro = macro_for(room, monkeypatch)
    original = object()
    macro.c = original
    seen = []

    def geometry(x, y, radius, deadline, **k):
        seen.append((macro.c, macro._walk_stop_at, deadline))
        return False
    macro._walk_geometry = geometry

    def walk(*a, **k):
        seen.append((macro.c, macro._walk_stop_at, None))
        return room.walk(*a, **k)
    macro.walk_to = walk
    macro.collect_pickups()
    assert seen
    for controller, stop, deadline in seen:
        assert isinstance(controller, driver._StopGate) and stop is not None
        assert deadline is None or deadline == stop
    assert macro.c is original and macro.__dict__.get("_walk_stop_at") is None


def test_nested_input_stop_keeps_the_earlier_deadline(monkeypatch):
    # Antigravity review of 607977f: a nested walk used its own looser
    # deadline for its stage budgets.
    macro = Macro.__new__(Macro)
    macro.c = object()
    with macro._input_stop(5.0) as outer:
        with macro._input_stop(9.0) as inner:
            assert inner == 5.0 and macro._walk_stop_at == 5.0
        assert outer == 5.0 and macro._walk_stop_at == 5.0
    assert macro.__dict__.get("_walk_stop_at") is None


def test_input_stop_restores_after_an_error():
    macro = Macro.__new__(Macro)
    original = object()
    macro.c = original
    with pytest.raises(RuntimeError):
        with macro._input_stop(1.0):
            raise RuntimeError("boom")
    assert macro.c is original and macro.__dict__.get("_walk_stop_at") is None


def test_pedestal_standoff_still_buys_the_meal_and_boon(monkeypatch):
    # live052c: the hero never got inside 51 units of a ware and the prompt
    # was drawn at 51-99 units, so a 35-unit approach bought nothing.
    room = FakePreBoss(38, 150, 244, {
        2000086: boon_ware(),
        2000087: (*FOOD_SLOT, "consumable", None, 50, "heal"),
    })
    room.pedestal = 55
    run_room(room, macro_for(room, monkeypatch))
    assert room.bought == [2000087, 2000086]
    assert room.hero["money"] == 44


# A_Shop01 slots are about 130 units apart and its pedestals keep the hero
# 76-82 units from the middle ware (live052, live052c).
SHOP_LEFT, SHOP_MID, SHOP_RIGHT = (4900.0, 3950.0), (5030.0, 3950.0), (5160.0, 3950.0)


def test_shop_front_standoff_beyond_75_still_buys_the_pom(monkeypatch):
    room = FakePreBoss(140, 150, 182, {
        2000086: (*SHOP_MID, "loot", "StackUpgrade", 100, "boon"),
    }, room="A_Shop01")
    room.pedestal = 80
    macro = macro_for(room, monkeypatch)

    def no_counter_route(*args, **kwargs):
        pytest.fail("a lone ware gives no counter line for a constrained route")

    macro._walk_geometry = no_counter_route
    run_room(room, macro)
    assert room.bought == [2000086] and room.hero["money"] == 82


def test_neighbours_prompt_is_never_pressed(monkeypatch):
    # At the intermediate pose both wares are within the detail radius, but
    # only the nearer neighbour holds the drawn prompt.
    room = FakePreBoss(140, 150, 300, {
        2000087: (*SHOP_LEFT, "loot", "ZeusUpgrade", 400, "boon"),
        2000086: (*SHOP_MID, "loot", "StackUpgrade", 100, "boon"),
    }, room="A_Shop01")
    room.pedestal = 60
    room.hero.update(x=SHOP_MID[0], y=SHOP_MID[1] + 300)
    macro = macro_for(room, monkeypatch)
    stops = []

    def geometry(x, y, radius, deadline, *, until, **kwargs):
        room.hero.update(x=SHOP_LEFT[0] + 60, y=SHOP_LEFT[1] + 60)
        frame = room.obs()
        assert {p["id"]: p.get("usePrompt") for p in frame["pickups"]} == {
            2000087: True, 2000086: False,
        }
        assert not until(frame)
        stops.append("neighbour")
        return True

    macro._walk_geometry = geometry
    assert macro.collect_pickups() == 1
    assert stops == ["neighbour"]
    assert room.presses == [(2000086, True)]


def test_target_prompt_wakes_hidden_balance_at_pedestal(monkeypatch):
    room = FakePreBoss(38, 150, 244, {
        2000087: (*FOOD_SLOT, "consumable", None, 50, "heal"),
    })
    room.pedestal = 82
    room.hero.update(x=FOOD_SLOT[0], y=FOOD_SLOT[1] + room.pedestal)
    room.hud_until_move = True
    macro = macro_for(room, monkeypatch)
    wakes = []

    def wake(movement):
        wakes.append(movement)
        room.hud_until_move = False

    macro.wake_hud = wake
    assert macro.collect_pickups() == 1
    assert len(wakes) == 1 and not room.walks
    assert room.presses == [(2000087, True)]


def test_readable_unaffordable_ware_does_not_wait_for_prompt(monkeypatch):
    room = FakePreBoss(38, 150, 49, {
        2000087: (*FOOD_SLOT, "consumable", None, 50, "heal"),
    })
    room.pedestal = 82
    room.hero.update(x=FOOD_SLOT[0], y=FOOD_SLOT[1] + 99.5)
    macro = macro_for(room, monkeypatch)
    waits = []
    monkeypatch.setattr(driver, "_wait", waits.append)
    assert macro.collect_pickups() == 0
    assert not waits and not room.walks and not room.presses


def test_preboss_replans_after_direct_entrance_step(monkeypatch):
    room = FakePreBoss(38, 150, 244, {
        2000087: (*FOOD_SLOT, "consumable", None, 50, "heal"),
    })
    room.pedestal = 60
    x, y = FOOD_SLOT
    entrance = (x, y + 650)
    room.hero.update(x=entrance[0], y=entrance[1])
    macro = macro_for(room, monkeypatch)
    grid = driver.planner.RoomGrid({
        "blocking_polygons": [{"vertices": [(x - 50, y + 600), (x + 50, y + 600),
                                            (x + 50, y + 700), (x - 50, y + 700)]}],
        "gap_polygons": [],
    })
    macro._geometry_view = lambda obs: (grid, None)
    macro._walk_geometry = Macro._walk_geometry.__get__(macro)
    walks = []

    def walk(wx, wy, *, until, **kwargs):
        walks.append((wx, wy))
        if len(walks) == 1:
            room.hero.update(x=x, y=y + 500)
            assert until(room.obs())
        else:
            room.hero.update(x=wx, y=wy)
            assert until(room.obs())
        return True

    macro.walk_to = walk
    assert macro.collect_pickups() == 1
    assert len(walks) == 2 and walks[0] == FOOD_SLOT
    assert 51 <= math.dist(walks[1], FOOD_SLOT) <= 97
    assert room.presses == [(2000087, True)]
    assert not macro._geometry_failures


def test_mirrored_preboss_plans_to_the_target_ware(monkeypatch):
    # Grok review of 79e3151: the prompt goal is in world coordinates, so a
    # mirrored A_PreBoss01 must convert map points before testing it.
    room = FakePreBoss(38, 150, 244, {
        2000087: (*FOOD_SLOT, "consumable", None, 50, "heal"),
        2000088: (*KIT_SLOT, "consumable", None, 999, "heal"),
        2000089: (*BAG, "consumable", None, 999, "heal"),
    })
    room.pedestal = 60
    x, y = FOOD_SLOT
    room.hero.update(x=x, y=y + 650)
    macro = macro_for(room, monkeypatch)
    mirror = 2 * BAG[0] + 37.0
    mx = mirror - x
    grid = driver.planner.RoomGrid({
        "blocking_polygons": [{"vertices": [(mx - 50, y + 600), (mx + 50, y + 600),
                                            (mx + 50, y + 700), (mx - 50, y + 700)]}],
        "gap_polygons": [],
    })
    macro._geometry_view = lambda obs: (grid, mirror)
    macro._walk_geometry = Macro._walk_geometry.__get__(macro)
    walks = []

    def walk(wx, wy, *, until, **kwargs):
        walks.append((wx, wy))
        room.hero.update(x=x, y=y + 500) if len(walks) == 1 else room.hero.update(x=wx, y=wy)
        assert until(room.obs())
        return True

    macro.walk_to = walk
    assert macro.collect_pickups() == 1
    # The geometry route (more than one leg) ends at a pose that draws the
    # food's own prompt, not a neighbour's.
    assert len(walks) >= 3
    end = walks[-1]
    assert 51 <= math.dist(end, FOOD_SLOT) <= 97
    assert math.dist(end, FOOD_SLOT) < min(math.dist(end, KIT_SLOT), math.dist(end, BAG))
    assert room.presses == [(2000087, True)]
