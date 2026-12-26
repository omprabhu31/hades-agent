"""Visible Well investment and the real runner's return to its door."""

import pytest

from agent.macro import driver, well
from test_styx_route import HOUSE, batch, play, rig, scene, wing  # noqa: F401
from test_macro_stall_guards import ScriptedBridge


def offer(name, cost, index=1, **changes):
    return {"name": name, "cost": cost, "currency": "obols", "index": index,
            "id": index + 10, "x": 900, "y": index * 200, **changes}


REFILL = offer("LastStandDrop", 200)
HEAL = offer("HealDropRange", 30, 2, healAmount=30)
DOOR_HEAL = offer("TemporaryDoorHealTrait", 45)
ATTACK = offer("TemporaryImprovedWeaponTrait", 40, 3)
DAMAGE = offer("TemporaryBonusDamageTrait", 40, 3)
CAST = offer("TemporaryImprovedRangedTrait", 20)
SPECIAL = offer("TemporaryImprovedSecondaryTrait", 35)


@pytest.mark.parametrize("rows,money,hp,pips,spent,special,expected", [
    ([ATTACK, HEAL, REFILL], 400, 60, 1, True, False, REFILL),
    ([ATTACK, HEAL, REFILL], 399, 60, 1, True, False, HEAL),
    ([ATTACK, HEAL, REFILL], 230, 60, 0, True, False, REFILL),
    ([REFILL], 199, 60, 0, True, False, None),
    ([REFILL], 700, 60, 3, False, False, None),
    ([HEAL, ATTACK], 300, 70, 3, False, False, HEAL),
    ([HEAL, ATTACK], 300, 71, 3, False, False, ATTACK),
    ([HEAL, DOOR_HEAL, ATTACK], 300, 80, 3, False, False, DOOR_HEAL),
    ([DOOR_HEAL, DAMAGE], 300, 100, 3, False, False, DAMAGE),
    ([SPECIAL, CAST], 300, 80, 3, False, False, CAST),
    ([SPECIAL], 300, 80, 3, False, True, SPECIAL),
    ([ATTACK], None, 70, 3, False, False, None),
    ([{**ATTACK, "greyed": True}, {**CAST, "soldOut": True}], 500, 10, 3, False, False, None),
    ([offer("DamageSelfDrop", 30), offer("TemporaryPreloadSuperGenerationTrait", 15),
      offer("EmptyMaxHealthDrop", 45), {**HEAL, "currency": "health"}], 500, 20, 3, False, False, None),
])
def test_offer_priority_and_limits(rows, money, hp, pips, spent, special, expected):
    obs = {"room": {"name": "B_Combat01"}, "hero": {"hp": hp, "maxHp": 100, "money": money,
                                                    "lastStands": pips},
           "wellShop": {"rows": rows, "spentDefiance": spent}}
    assert well.choose_offer(obs, special=special) == expected


def room_at_well():
    return {**scene("B_PostBoss01", 25, [wing(1, x=400, y=0)]),
            "hero": {"x": 0, "y": 0, "hp": 100, "maxHp": 100, "money": 270, "lastStands": 3},
            "well": {"id": 70, "x": 200, "y": 0, "ready": True,
                     "usePrompt": True, "promptTarget": True}}


def test_detour_fountain_rewards_and_styx_reserve():
    world = room_at_well()
    door = world["doors"][0]
    assert well.well_target(world, door) == world["well"]
    world["pickups"] = [{"blocking": True, "name": "RoomRewardMaxHealthDrop"}]
    assert well.well_target(world, door) is None
    world["pickups"].clear()
    world["well"].update(x=-300, usePrompt=False, promptTarget=False)
    assert well.well_target(world, door) is None
    world["well"].update(x=200)
    assert well.well_target(world, door) == world["well"]
    world["room"]["name"] = "C_PostBoss01"
    world["wellShop"] = {"rows": [ATTACK, CAST]}
    assert well.choose_offer(world) == CAST  # 270 - 20 leaves the Styx reserve
    assert well.choose_offer(world, fights_ahead=False) is None


@pytest.mark.parametrize("reaches_prompt", [True, False])
def test_well_walk_is_bounded_and_needs_its_own_prompt(play, batch, monkeypatch, reaches_prompt):
    monkeypatch.setattr(well, "time", batch.clock)
    world = room_at_well()
    world["well"].update(usePrompt=False, promptTarget=False)
    walks = []

    def walk(_macro, x, y, radius, deadline, *, until):
        walks.append((x, y))
        assert 0 < deadline - batch.clock.now <= well.WALK_SECONDS
        assert not until(world)
        world["well"].update(usePrompt=True, promptTarget=reaches_prompt)
        return until(world)

    def leave():
        play.scene = HOUSE
        return world["doors"][0]

    monkeypatch.setattr(driver.Macro, "_walk_geometry", walk)
    play.run(world, take_door=leave)
    assert walks == [(200, 0)]
    assert play.names().count("interact") == (2 if reaches_prompt else 0)
    assert play.names().count("take_door") == 1


@pytest.mark.parametrize("case", ["buy", "missed_press", "no_open", "close_refused", "no_button",
                                 "buy_refused", "freeze", "other_screen"])
def test_well_hands_back_to_the_runner_for_its_door(play, batch, monkeypatch, case):
    monkeypatch.setattr(well, "time", batch.clock)
    world = room_at_well()
    shop = {**world, "screens": ["Store"],
            "wellShop": {"id": 90, "x": 960, "y": 980, "rows": [ATTACK]}}
    del shop["well"]
    if case == "no_button":
        shop["wellShop"].update(x=None, y=None)
    presses, clicks, escapes = [], [], []
    frozen_until = 0.0
    latest = ScriptedBridge.latest_obs

    def observation(bridge):
        if batch.clock.now < frozen_until:
            return bridge.message
        return latest.fget(bridge)

    monkeypatch.setattr(ScriptedBridge, "latest_obs", property(observation))

    def interact():
        presses.append(batch.clock.now)
        if case == "no_open" or (case == "missed_press" and len(presses) == 1):
            return True
        play.scene = {**world, "screens": ["Dialog"]} if case == "other_screen" else shop
        return True

    def click(x, y):
        nonlocal frozen_until
        clicks.append((x, y))
        if play.scene.get("screens") == ["Dialog"]:
            play.scene = world
        elif y == 980 and case != "close_refused":
            play.scene = world
        elif y == 600 and case == "freeze":
            frozen_until = batch.clock.now + 4.0
        elif y == 600 and case != "buy_refused":
            play.scene = {**shop, "hero": {**shop["hero"], "money": 230},
                          "wellShop": {**shop["wellShop"], "rows": [{"index": 3, "soldOut": True}]}}
        return True

    def close():
        assert batch.clock.now >= frozen_until
        escapes.append(batch.clock.now)
        if case not in {"close_refused", "no_button"} or len(escapes) == 2:
            play.scene = world

    def leave():
        assert not play.scene.get("screens")
        assert batch.clock.now >= frozen_until
        play.scene = HOUSE
        return world["doors"][0]

    play.run(world, interact=interact, click_ui=click, close_screen=close, take_door=leave)
    assert len(presses) == (2 if case in {"missed_press", "no_open"} else 1)
    assert play.names().count("take_door") == 1
    assert not play.recovered
    assert clicks.count((900, 600)) == int(case not in {"no_open", "other_screen"})
    if case == "freeze":
        assert [event["event"] for event in play.events("inputs")].count("interrupted") == 1
        assert len(escapes) == 1
        return
    record, = play.events("wells")
    assert record["seconds"] <= well.VISIT_SECONDS + 0.05
    expected = [] if case in {"no_open", "buy_refused", "other_screen"} else [ATTACK["name"]]
    assert record["bought"] == expected
    assert record["store_remaining"] is (case in {"close_refused", "no_button"})
    if record["store_remaining"]:
        # The second is the runner's, once the first has had time to work.
        assert ((960, 980) in clicks) == (case == "close_refused")
        assert len(escapes) == 2 and escapes[1] - escapes[0] >= 0.65 + 0.5
    else:
        assert len(escapes) <= 1


@pytest.mark.parametrize("drift,slot_read,bought", [
    (0.1, True, ["TemporaryImprovedWeaponTrait"]), (0.1, False, ["TemporaryImprovedWeaponTrait"]), (60, True, [])])
def test_the_click_goes_to_a_button_that_has_settled(play, batch, monkeypatch, drift, slot_read, bought):
    """The real `ready` check of a click: a rounded coordinate may still change."""
    monkeypatch.setattr(well, "time", batch.clock)
    world = room_at_well()
    shop = {**world, "screens": ["Store"], "wellShop": {"id": 90, "x": 960, "y": 980, "rows": [ATTACK]}}
    del shop["well"]

    def interact():
        play.scene = shop
        return True

    def click(x, y, *, ready=None):
        if y == 980:
            play.scene = world
            return True
        rows = [{**ATTACK, "y": y + drift}]
        if ready is not None and not ready({**shop, "wellShop": {**shop["wellShop"], "rows": rows}}):
            return False
        play.scene = {**shop, "hero": {**shop["hero"], "money": 230}, "wellShop": {
            **shop["wellShop"], "rows": [{"index": 3, "soldOut": True}] if slot_read else []}}
        return True

    def close():
        play.scene = world

    def leave():
        play.scene = HOUSE
        return world["doors"][0]

    monkeypatch.setattr(driver.Macro, "click_ui", lambda _self, x, y, ready=None: click(x, y, ready=ready))
    play.run(world, interact=interact, close_screen=close, take_door=leave)
    record, = play.events("wells")
    assert record["opened"] and record["bought"] == bought and not record["store_remaining"]
