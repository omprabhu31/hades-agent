"""Closed-loop tests of what the macro buys from Charon's wares in the
pre-boss room (handoff 045 round 2).

The fake room keeps each ware's price and contents to itself, as the bridge
does: the macro sees only kind, name, position, HP and Obols. The positions
and ids are the A_PreBoss01 pedestals from runtime/logs/live032.jsonl.
"""
import math

import pytest

import agent.macro.driver as driver
from agent.macro.driver import Macro, collectable_pickups
from agent.macro.rules import SHOP_HOLD_HP, ware_order, ware_room, ware_wanted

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

    def obs(self):
        pickups = []
        for ware_id, (x, y, kind, name, _price, _effect) in self.wares.items():
            row = {"id": ware_id, "x": x, "y": y, "kind": kind, "blocking": False}
            if name:
                row["name"] = name
            pickups.append(row)
        return {"room": {"name": self.room, "depth": 13, "biome": "Tartarus", "combat": False},
                "hero": dict(self.hero), "pickups": pickups, "screens": list(self.screens)}

    def walk(self, x, y, **kwargs):
        self.hero.update(x=x, y=y)
        return True

    def interact(self):
        here = (self.hero["x"], self.hero["y"])
        ware_id = next(i for i, w in self.wares.items() if math.dist(here, w[:2]) < 1)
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
    macro.walk_with_detours = room.walk
    macro.interact = room.interact
    monkeypatch.setattr(driver, "_wait", lambda s: None)
    macro.new_visit()
    return macro


def run_room(room, macro, steps=12):
    """The run loop's part: a boon menu is picked and closed, then pickups
    are tried again on a fresh frame until nothing more is attempted."""
    for _ in range(steps):
        room.screens = []
        if not collectable_pickups(room.obs()) or macro.collect_pickups() == 0:
            return
    raise AssertionError("the macro kept pressing wares")


def boon_ware(price=150):
    return (*BAG, "loot", "DionysusUpgrade", price, "boon")


def test_low_hp_keeps_obols_from_a_boon_when_the_consumable_is_not_food(monkeypatch):
    # live032 frame 533941: 16/150 HP and 220 Obols. The macro bought the
    # 150-Obol boon and a 25-Obol consumable that did not heal, and entered
    # Meg at 19/150 with 45 Obols. The parent buys the boon here.
    room = FakePreBoss(16, 150, 220, {
        2000086: boon_ware(),
        2000088: (*KIT_SLOT, "loot", "StackUpgrade", 100, "boon"),
        2000087: (*FOOD_SLOT, "consumable", None, 25, None),
    })
    run_room(room, macro_for(room, monkeypatch))
    assert room.bought == [2000087]
    assert room.hero["money"] == 195 and room.hero["hp"] == 16


def test_low_hp_buys_the_possible_food_before_any_boon(monkeypatch):
    # live032 frame 797977: 31/150 HP and 261 Obols. The macro bought the
    # boon (150) first, then food (50, HP 31 -> 91). Here food comes first,
    # its heal lifts HP over the hold line, and only then is a boon bought.
    room = FakePreBoss(31, 150, 261, {
        2000086: boon_ware(),
        2000087: (*FOOD_SLOT, "consumable", None, 50, "heal"),
        2000088: (*KIT_SLOT, "consumable", None, 125, "heart"),
    })
    macro = macro_for(room, monkeypatch)
    order = []
    original = room.interact

    def interact():
        order.append(round(room.hero["hp"] / room.hero["maxHp"], 3))
        original()
    room.interact = macro.interact = interact
    run_room(room, macro)
    assert room.bought[0] == 2000087  # food first, at 31/150
    assert order[0] <= SHOP_HOLD_HP
    assert room.bought == [2000087, 2000088]  # then the other consumable (a Heart)
    assert 2000086 not in room.bought  # 86 Obols left: the boon is refused by price, not pressed twice
    assert room.hero["hp"] == 116 and room.hero["maxHp"] == 175 and room.hero["money"] == 86
    assert room.presses.count((2000086, False)) <= 1


def test_low_hp_never_walks_to_a_boon_or_hammer(monkeypatch):
    room = FakePreBoss(38, 150, 244, {
        2000086: (*BAG, "loot", "AphroditeUpgrade", 150, "boon"),
        2000088: (*KIT_SLOT, "loot", "WeaponUpgrade", 200, "boon"),
    })
    run_room(room, macro_for(room, monkeypatch))
    assert room.presses == [] and room.hero["money"] == 244


def test_healthy_hero_still_buys_boons_after_the_consumables(monkeypatch):
    # live032 frame 60578: 141/150 HP and 225 Obols; the macro bought a Pom
    # (100) and food (50).
    room = FakePreBoss(141, 150, 225, {
        2000088: (*KIT_SLOT, "loot", "StackUpgrade", 100, "boon"),
        2000087: (*FOOD_SLOT, "consumable", None, 50, "heal"),
    })
    run_room(room, macro_for(room, monkeypatch))
    assert room.bought == [2000087, 2000088]
    assert room.hero["money"] == 75 and room.hero["hp"] == 150


def test_an_unaffordable_ware_is_pressed_once_per_visit(monkeypatch):
    # The parent walks and presses the same refused ware three times.
    room = FakePreBoss(140, 150, 40, {2000086: (*BAG, "consumable", None, 125, "boon")})
    macro = macro_for(room, monkeypatch)
    run_room(room, macro)
    run_room(room, macro)
    assert room.presses == [(2000086, False)]
    macro.new_visit()  # the next escape's pre-boss room: the same ids, tried again
    run_room(room, macro)
    assert room.presses == [(2000086, False)] * 2


def test_food_at_full_hp_is_refused_once_and_left(monkeypatch):
    room = FakePreBoss(150, 150, 300, {2000087: (*FOOD_SLOT, "consumable", None, 50, "heal")})
    run_room(room, macro_for(room, monkeypatch))
    assert room.presses == [(2000087, False)] and room.hero["money"] == 300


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


def test_ware_rule_uses_only_drawn_kind_name_hp_and_obols():
    hero = {"hp": 60, "maxHp": 150, "money": 200}  # 40%
    unknown = {"kind": "consumable"}
    boon = {"kind": "loot", "name": "ZeusUpgrade"}
    assert ware_wanted(unknown, hero) and not ware_wanted(boon, hero)
    assert ware_wanted(boon, {**hero, "hp": 70})  # 46.7%
    assert not ware_wanted(boon, {"money": 200})  # HP not shown: hold
    # A named food or Heart (a future export, handoff 051) is wanted at any HP.
    assert ware_wanted({"kind": "consumable", "name": "RoomRewardHealDrop"}, hero)
    assert ware_order(unknown) < ware_order(boon)
