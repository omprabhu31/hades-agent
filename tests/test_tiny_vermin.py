"""Visible ram and burrow decisions from Styx (handoff 410)."""

import math

import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE, SPECIAL
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.tiny_vermin import ENEMY, RAM_CUE, ROOM


def scene(hero, rat, *, age=None, name=ENEMY, depth=60, view=None):
    enemy = {"name": name, "id": 2, "x": rat[0], "y": rat[1], "angle": 282,
             "boss": True, "los": True}
    if age is not None:
        enemy["windup"] = {"name": RAM_CUE, "kind": "effect", "ago": age}
    x, y = hero
    vx, vy = hero if view is None else view
    return {"room": {"name": ROOM, "depth": depth, "combat": True}, "elapsed_frames": 2,
            "hero": {"x": x, "y": y, "angle": 102, "weapon": "SwordWeapon"},
            "view": {"x": vx, "y": vy, "halfWidth": 1129, "halfHeight": 635},
            "enemies": [enemy]}


@pytest.fixture
def policy(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)
    return HeuristicPolicy(infer_stalls=False)


def test_reserves_dash_past_disappearance_of_ram_cue(policy):
    # live151's first completed ram. The hit was at 1.717 s.
    hero = (7291.3, 9076.8)
    rat = (7217.6, 8779.7)
    for frame in range(18):
        age = frame * policy.frame_seconds * 2
        move, button, _ = policy.act(scene(hero, rat, age=age if frame < 12 else None))
        if button == DASH:
            break
    assert frame >= 14
    assert button == DASH and move
    assert policy._vermin_dash == "ram"
    assert policy._dash_through
    assert not policy._vermin.reserve_dash
    assert 0.05 <= 1.717 - age <= 0.29


@pytest.mark.parametrize("button", (ATTACK, SPECIAL, CAST))
def test_allows_early_weapon_but_releases_it_before_the_dash(policy, monkeypatch, button):
    monkeypatch.setattr(policy, "_choose_combat", lambda *args, **kwargs: (0, button, 0))
    hero, rat = (0, 0), (300, 0)
    assert policy.act(scene(hero, rat, age=0))[1] == button
    for frame in range(1, 13):
        action = policy.act(scene(hero, rat, age=frame * 0.1))
    assert action[1] == IDLE


def test_other_enemy_with_same_cue_still_dodges_immediately(policy):
    action = policy.act(scene((0, 0), (290, 0), age=0, name="Crawler"))
    assert action[1] == DASH
    assert not policy._vermin.reserve_dash


def test_walks_out_at_recorded_burrow_jump_and_holds_outside(policy):
    # live151 at 23.20 and 23.25 s, rounded to the bridge's precision.
    hero, old, emerged = (7370, 9082), (7014, 8910), (7598, 8969)
    policy.act(scene(hero, old))
    move, button, _ = policy.act(scene(hero, emerged))
    assert move and button == IDLE
    dx, dy = combat_direction(move - 1)
    assert math.dist((hero[0] + dx * 55, hero[1] + dy * 55), emerged) > math.dist(hero, emerged)
    outside = (7150, 9082)
    assert tuple(policy.act(scene(outside, emerged))[:2]) == (0, IDLE)


def test_out_of_view_coordinates_cannot_start_a_wave(policy):
    hero = (0, 0)
    policy.act(scene(hero, (-1500, 0)))
    policy.act(scene(hero, (200, 0)))
    assert policy._vermin.wave is None


def test_room_visit_change_clears_the_ram_and_jump_history(policy):
    hero = (0, 0)
    policy.act(scene(hero, (300, 0), age=0))
    assert policy._vermin.reserve_dash
    policy.act(scene(hero, (-200, 0), depth=61))
    assert not policy._vermin.reserve_dash
    assert policy._vermin.wave is None
