"""Handoff 205: he steps out of the drawn rings of the Hydra's falling rocks."""
import math

import pytest

from agent.env.actions import DASH
from agent.env.lightning import visible_lightning
from agent.env.navigation import combat_direction
from agent.policy.heuristic import HeuristicPolicy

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
