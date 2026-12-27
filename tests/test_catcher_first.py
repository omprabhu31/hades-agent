"""Handoff 288: an ordinary Soul Catcher before the other enemies of Elysium."""
import pytest

from agent.env.actions import ATTACK
from agent.policy.heuristic import HeuristicPolicy, _target_priority


def enemy(ident, name, x, y=0, **more):
    return {"id": ident, "name": name, "x": x, "y": y, "hpFrac": 1, "los": True, "angle": 0, **more}


def decide(*enemies, policy=None):
    return tuple((policy or HeuristicPolicy()).act({
        "hero": {"x": 0, "y": 0, "angle": 0, "hp": 100, "castAmmo": 0, "traits": []},
        "room": {"name": "C_Test", "depth": 30, "combat": True}, "enemies": list(enemies),
        "view": {"x": 0, "y": 0, "halfWidth": 1199, "halfHeight": 674}, "elapsed_frames": 2}))


@pytest.mark.parametrize("other", ["ShadeSwordUnit", "ShadeBowUnitElite", "ShadeShieldUnit", "SplitShotUnit"])
def test_he_passes_a_nearer_enemy_for_the_catcher(other):
    assert decide(enemy(1, other, -500))[0] == 5
    assert decide(enemy(1, other, -500), enemy(2, "FlurrySpawner", 900))[0] == 1


def test_an_enemy_in_reach_is_still_hit_first():
    shade, catcher = enemy(1, "ShadeSwordUnit", 130), enemy(2, "FlurrySpawner", -900)
    policy = HeuristicPolicy()
    swings = [act for _ in range(4) if (act := decide(shade, catcher, policy=policy))[1] == ATTACK]
    assert swings and all(aim == 0 for _, _, aim in swings)


def test_a_flame_wheel_and_an_unarmed_shade_beside_him_come_first():
    rank = lambda name, distance=600: _target_priority((distance, distance, 0, {"name": name}))
    assert rank("ChariotSuicide") < rank("FlurrySpawner") < rank("ShadeSpearUnit")
    assert rank("ShadeNaked", 200) < rank("FlurrySpawner") < rank("ShadeNaked", 600)
