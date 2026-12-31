"""Axes that hang still until somebody steps on their plate are no walls (handoff 250)."""
import math
import os
from pathlib import Path

import pytest

from agent.env.actions import DASH, IDLE
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.macro.walkgraph import AXE_SWEEP, PLATE_TRIGGER, trap_zones
from agent.policy import HeuristicPolicy, heuristic

PLATE = {"id": 1, "name": "AxeTrapTrigger", "x": 0.0, "y": 0.0, "disabled": False}
AXE = {"id": 2, "name": "AxeTrap", "x": 500.0, "y": 0.0, "disabled": False}
PLATE_ZONE, AXE_ZONE = (0.0, 0.0, PLATE_TRIGGER), (500.0, 0.0, AXE_SWEEP)


@pytest.mark.parametrize("traps, zones", [
    ([PLATE, AXE], [PLATE_ZONE]),
    ([AXE], [AXE_ZONE]),  # without a plate it swings by itself (D_Mini03)
    ([{**PLATE, "disabled": True}, AXE], [AXE_ZONE]),
    ([{**PLATE, "firedAgo": 0.0}, AXE], [PLATE_ZONE, AXE_ZONE]),
    ([PLATE, {**AXE, "firedAgo": 0.4}], [PLATE_ZONE, AXE_ZONE]),
    ([PLATE, AXE, {**AXE, "id": 3, "x": 900.0, "firedAgo": 0.4}], [PLATE_ZONE, AXE_ZONE, (900.0, 0.0, AXE_SWEEP)]),
])
def test_an_axe_counts_unless_it_waits_for_its_plate(traps, zones):
    assert trap_zones({"traps": traps}) == zones


@pytest.mark.parametrize("who, swings", [
    ({"enemies": [{"id": 7, "x": 60.0, "y": 60.0}]}, True),  # the plate goes off 0.5 s before the axe
    ({"enemies": [{"id": 7, "x": 200.0, "y": 0.0}]}, False),
    ({"enemies": [{"id": 7, "x": 0.0, "y": 0.0, "lastSeen": 0.5}]}, False),  # out of the picture
    ({"hero": {"x": 0.0, "y": -100.0}}, True), ({"hero": {"x": 0.0, "y": -150.0}}, False),
])
def test_somebody_at_the_plate_sets_the_axes_off(who, swings):
    assert (AXE_ZONE in trap_zones({"traps": [PLATE, AXE], **who})) == swings


@pytest.mark.parametrize("poisoned", [False, True])
def test_poisoned_he_takes_his_chance_with_axes_on_a_plate(poisoned):
    """Not with those that swing by themselves, nor with the plate (handoff 408)."""
    hero, brute = {"x": 300.0, "y": 0.0, "poisoned": poisoned}, {"id": 7, "x": 60.0, "y": 60.0}
    for traps, enemies in (([PLATE, AXE], [brute]), ([PLATE, {**AXE, "firedAgo": 0.4}], [])):
        zones = trap_zones({"hero": hero, "enemies": enemies, "traps": traps})
        assert PLATE_ZONE in zones and (AXE_ZONE in zones) is not poisoned
    assert trap_zones({"hero": hero, "traps": [AXE]}) == [AXE_ZONE]


def test_a_swing_at_the_edge_of_the_picture_keeps_its_sweep():
    """Its cue cannot be read there, but a walk can end beside it (Codex, review of 250)."""
    obs = {"hero": {"x": 0.0, "y": 0.0}, "view": {"x": 0.0, "y": 0.0, "halfWidth": 960, "halfHeight": 540}}
    axe = {**AXE, "x": 0.0, "y": -440.0, "firedAgo": 0.2}
    assert (0.0, -440.0, AXE_SWEEP) in trap_zones({**obs, "traps": [{**PLATE, "x": 600.0}, axe]})


def test_a_plate_out_of_the_picture_is_not_known_to_be_pressed():
    obs = {"hero": {"x": 0.0, "y": 0.0}, "view": {"x": 0.0, "y": 0.0, "halfWidth": 960, "halfHeight": 540}}
    zones = [trap_zones({**obs, "traps": [{**PLATE, "x": 3000.0, "disabled": pressed}, AXE]}) for pressed in (False, True)]
    assert AXE_ZONE not in zones[0] and AXE_ZONE not in zones[1]


def test_a_plate_without_a_place_is_no_plate():
    assert AXE_ZONE in trap_zones({"traps": [{**PLATE, "x": None}, AXE]})


@pytest.mark.parametrize("x, swings", [(700.0, True), (1600.0, False)])
def test_only_what_is_in_the_picture_says_that_the_axes_swing(x, swings):
    obs = {"hero": {"x": 400.0, "y": 0.0}, "view": {"x": 400.0, "y": 0.0, "halfWidth": 960, "halfHeight": 540}}
    far = {**AXE, "id": 3, "x": x, "firedAgo": 0.4}
    assert (AXE_ZONE in trap_zones({**obs, "traps": [PLATE, AXE, far]})) == swings
    there = {**PLATE, "id": 4, "x": x}
    assert (AXE_ZONE in trap_zones({**obs, "traps": [PLATE, AXE, there], "enemies": [{"id": 7, "x": x, "y": 0.0}]})) == swings


def test_another_plate_says_nothing_about_an_axe():
    spikes = {"id": 9, "name": "SpikeTrap", "x": 0.0, "y": 0.0}
    assert AXE_ZONE in trap_zones({"traps": [spikes, AXE]})


@pytest.fixture
def geometry(monkeypatch):
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    folder = runtime / planner.GEOMETRY_DIR.name
    if not all((folder / f"{room}.json").exists() for room in ("D_Combat02", "D_Mini03")):
        pytest.skip("requires the Styx's geometry")
    load = planner.load
    monkeypatch.setattr(planner, "load", lambda room: load(room, folder))


# D_Combat02 of live114: his place when the poison began, the traps and both pools as the bridge gave them.
AXES = [(9857, 11892), (10681, 11763), (9502, 11754), (8640, 12341), (8940, 12497), (9737, 12382), (9235, 12647),
        (9444, 12240), (10378, 11496), (9964, 11508), (10325, 11942), (9148, 12082)]
PLATES = [(10164, 11411), (9199, 12353)]
POOLS = {546043: (10433, 11198), 546044: (9193, 12844)}


def styx(at, fired=None):
    traps = [{"id": 100 + index, "name": name, "x": float(x), "y": float(y), "disabled": False,
              **({} if fired is None else {"firedAgo": fired})}
             for index, (name, (x, y)) in enumerate([*(("AxeTrap", spot) for spot in AXES),
                                                     *(("AxeTrapTrigger", spot) for spot in PLATES)])]
    pools = [{"id": key, "kind": "curePool", "ready": True, "x": float(x), "y": float(y),
              "usePrompt": math.dist(at, (x, y)) <= 170} for key, (x, y) in POOLS.items()]
    return {"room": {"name": "D_Combat02", "depth": 44, "combat": True}, "hud": {}, "enemies": [], "traps": traps,
            "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 100, "maxHp": 200, "poisoned": True},
            "interactables": pools, "elapsed_frames": 2,
            "doors": [{"id": 546151, "x": 8933.8, "y": 11769.3}], "breakables": [],
            "view": {"x": at[0], "y": at[1], "halfWidth": 1200, "halfHeight": 680}}


def having_seen_the_pools():
    """A policy that stood near each pool before the poison."""
    policy = HeuristicPolicy(infer_stalls=False)
    for x, y in POOLS.values():
        seen = styx((x, y + 300.0))
        policy.act({**seen, "hero": {**seen["hero"], "poisoned": False}})
    assert policy._pools_seen == set(POOLS)
    return policy


def seconds_to_a_pool(at, limit=5.0, fired=None):
    policy, (x, y), clock = having_seen_the_pools(), at, 0.0
    while clock < limit:
        seen = styx((x, y), fired)
        if any(pool["usePrompt"] for pool in seen["interactables"]):
            return clock
        move, button, _ = map(int, policy.act(seen))
        assert button in (IDLE, DASH)
        _, grid, (aligned, mirror) = policy._combat_approach.terrain_view(seen)
        assert aligned
        if move:
            ux, uy = combat_direction(move - 1)
            end = x + ux * 54.0, y + uy * 54.0
            if grid.terrain_step_clear(planner.transform((x, y), mirror), planner.transform(end, mirror)):
                x, y = end
        clock += 0.1
    return None


@pytest.mark.parametrize("at", [(10512.4, 11851.9), (10434.4, 11744.6)])
def test_poisoned_among_resting_axes_he_reaches_a_pool(geometry, at):
    taken = seconds_to_a_pool(at)
    assert taken is not None and taken <= 3.5


def test_a_pool_the_map_lets_him_reach_only_to_147_units_has_a_way(geometry):
    at, pool = (7200.0, 8800.0), {"id": 543191, "kind": "curePool", "ready": True, "x": 6602.0, "y": 8496.0}
    obs = {**styx(at), "traps": [], "interactables": [pool], "doors": [{"id": 549023, "x": 6857.4, "y": 8275.9}],
           "room": {"name": "D_Mini03", "depth": 40, "combat": True}}
    policy = HeuristicPolicy()
    policy.act(obs)
    assert policy._combat_approach.terrain_view(obs)[2][0]
    way = policy._way_to_pool(obs, at, pool)
    assert way is not None and way[-1] == (6602.0, 8496.0) and len(way) > 2


def order(policy, seen):
    return tuple(map(int, policy.act(seen)))[:2]


def open_room(pool_x, *, view=800, traps=()):
    pool = {"id": 5, "kind": "curePool", "ready": True, "x": float(pool_x), "y": 0.0}
    return {"room": {"name": "D_Combat01", "depth": 41, "combat": True}, "hud": {}, "enemies": [], "traps": list(traps),
            "hero": {"x": 0.0, "y": 0.0, "angle": 0, "hp": 100, "maxHp": 200, "poisoned": True},
            "interactables": [pool], "elapsed_frames": 2,
            "view": {"x": 0.0, "y": 0.0, "halfWidth": view, "halfHeight": 600}}


def test_he_goes_only_to_a_pool_he_has_seen():
    policy = HeuristicPolicy(infer_stalls=False)
    assert order(policy, open_room(850)) != (1, IDLE)  # the picture ends at 800
    assert order(policy, open_room(850, view=1200)) == (1, IDLE)
    assert order(policy, open_room(850)) == (1, IDLE)  # he remembers it


def test_the_way_is_planned_anew_when_the_axes_start_or_stop(geometry, monkeypatch):
    policy, at, shut = having_seen_the_pools(), (10434.4, 11744.6), []
    plain = heuristic.walkgraph.trap_zones
    monkeypatch.setattr(heuristic.walkgraph, "trap_zones", lambda obs: [*plain(obs), *shut])
    policy.act(styx(at))
    assert policy._pool_route[1]
    shut += [(axe["x"], axe["y"], AXE_SWEEP) for axe in styx(at)["traps"] if axe["name"] == "AxeTrap"]
    policy.act(styx(at))
    assert policy._pools_left and not policy._pool_route[1]  # no way through their circles
    shut.clear()
    policy.act(styx(at))
    assert policy._pool_route[1] and not policy._pools_left


def test_poisoned_he_has_a_way_to_a_pool_while_they_swing(geometry):
    policy, at = having_seen_the_pools(), (10434.4, 11744.6)
    policy.act(styx(at))  # a swing counts only once its axe has been seen at rest
    policy._pool_route = None
    policy.act(styx(at, fired=0.1))
    assert policy._pool_route[1] and not policy._pools_left


def test_poisoned_he_has_a_way_to_a_pool_with_a_brute_on_the_plate(geometry):
    policy, at = having_seen_the_pools(), (10434.4, 11744.6)
    obs = styx(at)
    plate = min((trap for trap in obs["traps"] if trap["name"] == "AxeTrapTrigger"),
                key=lambda trap: math.dist(at, (trap["x"], trap["y"])))
    obs["enemies"] = [*(obs.get("enemies") or ()), {"id": 77, "name": "RatThugElite", "x": plate["x"], "y": plate["y"],
                                                    "hpFrac": 1.0, "angle": 0.0}]
    policy.act(obs)
    assert policy._pool_route[1] and not policy._pools_left
