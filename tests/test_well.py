"""Visible Well investment and the real runner's return to its door."""

import math
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from agent.macro import driver, planner, well
from test_styx_route import HOUSE, World, batch, play, rig, scene, wing  # noqa: F401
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
    ([ATTACK, HEAL, REFILL], 199, 60, 1, True, False, HEAL),
    # Handoff 333: live121 (2 pips, 397 Obols), live123 (2, 309) and live121 (none left, 215).
    ([ATTACK, HEAL, REFILL], 397, 71, 2, True, False, REFILL),
    ([ATTACK, HEAL, REFILL], 309, 100, 2, True, False, REFILL),
    ([ATTACK, HEAL, REFILL], 199, 62, 0, True, False, HEAL),
    ([ATTACK, HEAL], 215, 61, 2, True, False, None),  # not hurt: the reserve holds
    ([ATTACK, HEAL], 40, 60, 3, False, False, HEAL),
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


@pytest.mark.parametrize("room, hero, at, exit_point, goes", [
    # live127, depth 52, and live128, depth 43: passed by for the length of the detour alone
    ("D_Mini04", {"x": 7800.5, "y": 8640, "hp": 14, "maxHp": 350, "lastStands": 1, "money": 176},
     (8225.3, 8309.1), (6840, 8215), True),
    ("D_Mini02", {"x": 7062, "y": 8476.3, "hp": 130, "maxHp": 225, "lastStands": 3, "money": 120},
     (7733, 8284.4), (6959, 8256.4), True),
    ("B_Combat01", {"x": 7062, "y": 8476.3, "hp": 130, "maxHp": 225, "lastStands": 3, "money": 120},
     (7733, 8284.4), (6959, 8256.4), False),
    ("D_Combat02", {"x": 6743, "y": 8284.4, "hp": 130, "maxHp": 225, "lastStands": 3, "money": 120},
     (7733, 8284.4), (6959, 8256.4), True),  # 990 units
    ("D_Mini02", {"x": 6723, "y": 8284.4, "hp": 130, "maxHp": 225, "lastStands": 3, "money": 120},
     (7733, 8284.4), (6959, 8256.4), False),  # 1,010
])
def test_in_a_cleared_styx_room_the_detour_does_not_count(room, hero, at, exit_point, goes):
    world = {**scene(room, 50, [wing(1, x=exit_point[0], y=exit_point[1])]), "hero": hero,
             "well": {"id": 70, "x": at[0], "y": at[1], "ready": True, "usePrompt": False, "promptTarget": False}}
    assert well.well_target(world, world["doors"][0]) == (world["well"] if goes else None)
    world["room"]["combat"] = True
    assert well.well_target(world, world["doors"][0]) is None


@pytest.mark.parametrize("room, hp, money, bought", [
    ("C_PostBoss01", 193, 200, True),  # live132, depth 37: refused for the reserve
    ("D_Mini04", 193, 45, True), ("D_Mini04", 193, 44, False),
    ("C_PostBoss01", 200, 200, True), ("C_PostBoss01", 201, 200, False), ("B_Combat01", 100, 200, False)])
def test_health_by_the_room_comes_before_the_styx_shop(room, hp, money, bought):
    obs = {"room": {"name": room}, "hero": {"hp": hp, "maxHp": 250, "money": money, "lastStands": 1},
           "wellShop": {"rows": [DOOR_HEAL]}}
    assert well.choose_offer(obs) == (DOOR_HEAL if bought else None)
    assert well.choose_offer(obs, fights_ahead=False) is None


@pytest.mark.parametrize("room, hp, buys", [
    ("C_PostBoss01", 175, True), ("D_Mini04", 175, True), ("D_Mini04", 176, False), ("B_Combat01", 175, False)])
def test_food_he_can_use_whole_comes_before_the_styx_shop(room, hp, buys):
    food = offer("HealDropRange", 30, 2, healAmount=75)
    obs = {"room": {"name": room}, "hero": {"hp": hp, "maxHp": 250, "money": 200, "lastStands": 1},
           "wellShop": {"rows": [food]}}
    assert well.choose_offer(obs) == (food if buys else None)


def test_a_refill_comes_before_health_by_the_room():
    obs = {"room": {"name": "C_PostBoss01"}, "hero": {"hp": 100, "maxHp": 250, "money": 200, "lastStands": 1},
           "wellShop": {"rows": [DOOR_HEAL, REFILL], "spentDefiance": True}}
    assert well.choose_offer(obs) == REFILL


@pytest.mark.parametrize("pips, money, visits", [
    (0, 200, True), (1, 204, True), (2, 200, True), (2, 199, False), (3, 219, False), (3, 220, True), (None, 204, False)])
def test_a_spent_defiance_is_worth_the_walk(pips, money, visits):
    world = room_at_well()  # live126, depth 25: 1 pip, 204 Obols, passed by
    world["hero"].update(lastStands=pips, money=money)
    assert bool(well.may_visit(world, world["doors"][0])) is visits


@pytest.mark.parametrize("hp, pips, money, visits", [
    (46, 1, 120, True),   # live128, depth 25: 114 of 250 health, 120 Obols
    (60, 3, 36, True), (60, 3, 35, False), (61, 3, 100, False),
    (75, 0, 36, True), (76, 0, 100, False)])  # with no pip left, if food can heal him
def test_the_hurt_go_to_the_well_for_food(hp, pips, money, visits):
    world = room_at_well()
    world["hero"].update(hp=hp, lastStands=pips, money=money)
    assert bool(well.may_visit(world, world["doors"][0])) is visits


@pytest.mark.parametrize("reaches_prompt", [True, False])
@pytest.mark.parametrize("room, away", [("B_PostBoss01", 200), ("D_Mini11", -900)])
def test_well_walk_is_bounded_and_needs_its_own_prompt(play, batch, monkeypatch, reaches_prompt, room, away):
    monkeypatch.setattr(well, "time", batch.clock)
    world = room_at_well()
    world["room"]["name"] = room
    world["well"].update(x=away, usePrompt=False, promptTarget=False)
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
    assert walks == [(away, 0)]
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


POST_BOSS = {  # where he stood after the fountain, and the stairs, in live118 (B was mirrored)
    "A_PostBoss01": ((5079, 4450), (430000, 7156.0, 3376.3)),
    "B_PostBoss01": ((6878, 4453), (534128, 4787.0, 3366.3)),
    "C_PostBoss01": ((5152, 4334), (430000, 7255.8, 3223.7)),
}


@pytest.mark.parametrize("stand", [0, 1])
@pytest.mark.parametrize("room", POST_BOSS)
def test_after_a_boss_he_finds_the_well_on_the_way_to_the_stairs(monkeypatch, room, stand):
    """On the real maps, with the Well in the observation only once it is in the picture (handoff 278)."""
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    grid = planner.load(room, runtime / "geometry")
    if grid is None:
        pytest.skip("requires the room's geometry")
    start, (ident, *exit_point) = POST_BOSS[room]
    door = wing(1, id=ident, x=exit_point[0], y=exit_point[1])
    aligned, mirror = grid.alignment([door])
    assert aligned
    bases = [planner.transform(tuple(sum(axis) / len(axis) for axis in zip(*row["vertices"])), mirror)
             for row in grid.geometry["blocking_polygons"] if row["kind"] == "ChallengeSwitchBase"]
    assert len(bases) == 2
    place, pool = bases[stand], bases[1 - stand]
    world = World({"name": room, "depth": 25, "combat": False, "exitsUnlocked": True}, grid, start, doors=[door])
    # Only the bodies themselves stop him; the planner's cells keep a margin from them.
    world.grid = SimpleNamespace(cells={planner.cell_at(*planner.transform(planner.centre(cell), mirror))
                                        for cell in grid.solid})
    plain = world.policy_obs

    def policy_obs():
        obs = plain()
        obs["hero"].update(hp=100, maxHp=100, money=400, lastStands=3)
        away = math.dist(world.hero, place)
        if abs(world.hero[0] - place[0]) <= 800 and abs(world.hero[1] - place[1]) <= 400:
            prompt = away <= 250 and away < math.dist(world.hero, pool)
            obs["well"] = {"id": 70, "x": place[0], "y": place[1], "ready": True,
                           "usePrompt": prompt, "promptTarget": prompt}
        return obs

    world.policy_obs = policy_obs
    macro = world.macro(monkeypatch)
    monkeypatch.setattr(driver.planner, "load", lambda _: grid)
    monkeypatch.setattr(well, "time", world)
    assert well.well_target(macro.obs(), door) is None  # not at the fountain
    target = well.seek_well(macro, door)
    assert target is not None and world.now < well.SEEK_SECONDS
    assert math.dist(world.hero, place) <= well.MAX_APPROACH
    began = world.now
    result = well.buy_at_well(macro, target)
    assert world.presses and result == {"opened": False, "bought": [], "store_remaining": False}
    assert math.dist(world.presses[0], place) < math.dist(world.presses[0], pool)
    assert world.now - began < well.VISIT_SECONDS


def test_after_a_boss_without_money_he_does_not_look_for_the_well():
    world = room_at_well()
    door = world["doors"][0]
    del world["well"]
    assert well.may_visit(world, door)
    world["hero"]["money"] = 219
    assert not well.may_visit(world, door)


def test_a_well_out_of_the_picture_for_a_moment_does_not_end_the_walk(play, batch, monkeypatch):
    monkeypatch.setattr(well, "time", batch.clock)
    world = room_at_well()
    row = world["well"]
    row.update(usePrompt=False, promptTarget=False)

    def walk(_macro, x, y, radius, deadline, *, until):
        assert not until({key: value for key, value in world.items() if key != "well"})
        assert until({**world, "screens": ["Dialog"]}) and until({**world, "well": {**row, "ready": False}})
        row.update(usePrompt=True, promptTarget=True)
        return until(world)

    def leave():
        play.scene = HOUSE
        return world["doors"][0]

    monkeypatch.setattr(driver.Macro, "_walk_geometry", walk)
    play.run(world, take_door=leave)
    assert play.names().count("interact") == 2


@pytest.mark.parametrize("money, sought", [(400, 1), (100, 0)])
def test_the_runner_looks_for_a_well_after_a_boss_once(play, batch, monkeypatch, money, sought):
    monkeypatch.setattr(well, "time", batch.clock)
    world = room_at_well()
    del world["well"]
    world["hero"]["money"] = money
    seeks, tries = [], []

    def walk(_macro, x, y, radius, deadline, *, until, door, retry):
        seeks.append((x, y))
        return True

    def leave():
        tries.append(1)
        if len(tries) == 1:
            return None  # the first way to the stairs fails: no second search
        play.scene = HOUSE
        return world["doors"][0]

    monkeypatch.setattr(driver.Macro, "_walk_geometry", walk)
    play.run(world, take_door=leave)
    assert len(tries) == 2 and seeks == [(400, 0)] * sought and play.names().count("interact") == 0
