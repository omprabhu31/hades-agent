"""Handoff 205: he steps out of the drawn rings of the Hydra's falling rocks."""
import math

import pytest

from agent.env.actions import DASH
from agent.env.lightning import visible_lightning
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import heuristic
from agent.policy.heuristic import HeuristicPolicy
from test_sword_combo import combo, opening

HERO = {"x": 0.0, "y": 0.0}
ROCK = "HydraSlamRockFall"


def ring(x, y, age=0.35, kind=ROCK):
    return {"kind": kind, "x": x, "y": y, "age": age}


def act(rings, *, head=(0.0, -200.0), decisions=1):
    policy = HeuristicPolicy()
    for _ in range(decisions):
        obs = {"room": {"name": "B_Boss01", "depth": 24, "combat": True}, "hud": {}, "traps": [], "breakables": [],
               "doors": [], "hero": {**HERO, "angle": 90, "hp": 100, "traits": []}, "elapsed_frames": 3,
               "enemies": [{"id": 9, "name": "HydraHeadImmortalSlammer", "x": head[0], "y": head[1], "angle": 270,
                            "boss": True, "los": True, "hpFrac": 0.9}]}
        if rings:
            obs["groundWarnings"] = rings
        action = tuple(map(int, policy.act(obs)))
    return policy, action


@pytest.mark.parametrize("age, shown", [(0.0, False), (0.34, False), (0.35, True), (0.74, True), (0.75, False)])
def test_a_ring_is_shown_only_while_it_is_surely_drawn(age, shown):
    assert bool(visible_lightning([ring(50, 0, age)], HERO)) == shown


def test_a_ring_off_the_screen_is_not_shown():
    assert not visible_lightning([ring(1200, 0)], HERO)


@pytest.mark.parametrize("x, y", [(0, 30), (0, -30), (60, 20), (-100, 10), (150, 0)])
def test_he_walks_out_of_a_ring(x, y):
    _, (move, button, _) = act([ring(x, y)])
    assert move and button in (0, DASH)
    dx, dy = combat_direction(move - 1)
    reach = 300 if button == DASH else 150  # 0.4 s left
    assert math.hypot(dx * reach - x, (dy * reach - y) * 2) > 180


def test_he_does_not_step_from_one_ring_into_the_next():
    rings = [ring(0, 40), ring(0, -170, 0.31)]  # out of the first upwards is the second
    _, (move, _, _) = act(rings)
    dx, dy = combat_direction(move - 1)
    assert move and all(math.hypot(dx * 150 - r["x"], (dy * 150 - r["y"]) * 2) > 180 for r in rings)


def test_he_fights_on_beside_a_ring():
    assert act([ring(0, 130)], decisions=3)[1] == act([], decisions=3)[1]


def test_rocks_do_not_use_the_furies_landing_inset():
    policy, _ = act([ring(0, 30)])
    assert policy._lightning_zones and not policy._lightning_drawn
    policy, _ = act([ring(0, 30, kind="HarpyLightning")])
    assert policy._lightning_drawn


def rect(x1, y1, x2, y2, number):
    return {"id": number, "vertices": [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]}


@pytest.fixture
def corridor(monkeypatch):
    """A strip of 150 units between walls."""
    grid = planner.RoomGrid({
        "room": "B_Boss01", "anchors": {}, "gap_polygons": [], "lava_polygons": [],
        "blocking_polygons": [rect(-1000, -1000, 1000, -79, 1), rect(-1000, 79, 1000, 1000, 2)]})
    monkeypatch.setattr(planner, "load", lambda room: grid)
    monkeypatch.setattr(planner.RoomGrid, "alignment", lambda *args, **options: (True, False))


def boss(hero, head, **fields):
    return {"room": {"name": "B_Boss01", "depth": 24, "combat": True}, "hud": {}, "traps": [], "breakables": [],
            "doors": [], "hero": {"x": hero[0], "y": hero[1], "angle": 90, "hp": 100, "traits": []},
            "elapsed_frames": 3, "enemies": [{"id": 9, "name": "HydraHeadImmortalSlammer", "x": head[0], "y": head[1],
                                              "angle": 270, "boss": True, "los": True, "hpFrac": 0.3}], **fields}


@pytest.mark.parametrize("side", [-1, 1])
@pytest.mark.parametrize("beside, dashes", [(-100, True), (0, False)])
def test_a_ring_beside_the_way_leaves_him_the_dash_from_a_slam(corridor, side, beside, dashes):
    policy = HeuristicPolicy(infer_stalls=False)
    for _ in range(3):
        policy.act(boss((side * 300, 0), (0, 0)))
    obs = boss((side * 300, 0), (0, 0), groundWarnings=[ring(side * 570, beside, 0.65)])
    obs["enemies"][0]["firedAgo"] = 0.02
    move, button, _ = map(int, policy.act(obs))
    assert (button == DASH) == dashes
    if dashes:
        assert combat_direction(move - 1)[0] * side > 0.9


@pytest.mark.parametrize("age, waits", [(0.74, False), (0.4, True)])
def test_a_ring_over_before_he_is_there_does_not_hold_him_in_lava(corridor, age, waits):
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(boss((0, 0), (600, 0)))
    policy._magma_crossing = 1
    move, _, _ = policy.act(boss((0, 0), (600, 0), magmaLandings=[{"x": 0, "y": 0, "age": 0.1}],
                                 groundWarnings=[ring(-230, 0, age), ring(230, 0, age)]))
    assert (move == 0) == waits


@pytest.mark.parametrize("x, y, opens", [(700, 200, True), (180, 200, False)])
def test_only_a_ring_on_his_way_stops_the_combo(monkeypatch, x, y, opens):
    monkeypatch.setattr(planner, "load", lambda room: None)
    policy, obs = combo(), opening()
    obs["room"].update(name="B_Boss01", depth=24)
    obs["enemies"][0].update(name="HydraHeadImmortalSlammer", boss=True, hpFrac=0.9)
    obs["groundWarnings"] = [ring(x, y)]
    policy.act(obs)
    assert bool(policy._sword_opening) == opens


@pytest.mark.parametrize("y, near", [(100, True), (107, False)])
def test_a_ring_counts_with_some_room_to_spare(y, near):
    """The ellipse ends 90 away; he keeps 15 more (30 along the wide axis)."""
    assert act([ring(0, y)])[0]._under_lightning == near


@pytest.mark.parametrize("second, taken", [(350, False), (700, True)])
def test_a_reflex_dash_does_not_land_in_another_ring(second, taken):
    policy, _ = act([])
    zones = [heuristic._RockZone((x, 0.0), heuristic._ROCK_RADIUS, y_scale=0.5, left=0.4) for x in (0.0, second)]
    obs = {"room": {"name": "B_Boss01", "depth": 24, "combat": True}, "hero": {**HERO, "angle": 0}}
    dash = 1, DASH, 0
    found = policy._evade_ranged(zones, obs, (0.0, 0.0), 0.0, [], [], [], False, dash, reflex=True, source=(-120.0, 0.0))
    # None accepts the dash as it is.
    assert (found is None or found[:2] == dash[:2]) == taken
