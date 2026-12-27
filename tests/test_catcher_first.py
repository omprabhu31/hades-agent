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


def test_a_neighbour_that_winds_up_is_struck_first():
    pose = {"kind": "pose", "name": "ShadeSword_AttackSwordComboPreAttack", "ago": 0.1}
    policy, catcher = HeuristicPolicy(), enemy(2, "FlurrySpawner", -900)
    decide(enemy(1, "ShadeSwordUnit", 130), catcher, policy=policy)
    decide(enemy(1, "ShadeSwordUnit", 130, windup=pose), catcher, policy=policy)
    assert policy._adjacent_focus == (1, "ShadeSwordUnit")


def test_a_remembered_catcher_is_no_better_than_another_enemy():
    seen = decide(enemy(1, "ShadeSwordUnit", -500), enemy(2, "FlurrySpawner", 900))
    remembered = decide(enemy(1, "ShadeSwordUnit", -500), enemy(2, "FlurrySpawner", 900, lastSeen=0.5))
    assert (seen[0], remembered[0]) == (1, 5)


def test_he_does_not_waver_between_two_catchers():
    policy, moves = HeuristicPolicy(), []
    for far in (0, 40, 0, 40, 0, 40):
        moves.append(decide(enemy(1, "FlurrySpawner", -600 - far), enemy(2, "FlurrySpawner", 620), policy=policy)[0])
    assert set(moves) == {5}
    assert decide(enemy(1, "FlurrySpawner", -900), enemy(2, "FlurrySpawner", 620), policy=policy)[0] == 1


def test_he_leaves_one_alone_that_no_way_leads_to(monkeypatch):
    policy = HeuristicPolicy()
    approach, goals = policy._combat_approach, []

    def move(obs, position, target, *args, **kwargs):
        goals.append(target["id"])
        approach.no_route = target["id"] == 2
        return 0 if approach.no_route else 5

    monkeypatch.setattr(approach, "move", move)
    for _ in range(4):
        decide(enemy(1, "ShadeSwordUnit", -500), enemy(2, "FlurrySpawner", 900), policy=policy)
    assert goals == [2, 1, 1, 1]


def test_he_comes_back_to_it_after_a_pause():
    policy = HeuristicPolicy()
    shade, catcher = enemy(1, "ShadeSwordUnit", -500), enemy(2, "FlurrySpawner", 900)
    assert decide(shade, catcher, policy=policy)[0] == 1
    visit = "C_Test", 30
    policy._spawner_deferred[visit, 2, "FlurrySpawner"] = policy._decision_index + 5
    moves = [decide(shade, catcher, policy=policy)[0] for _ in range(6)]
    assert moves[0] == 5 and moves[-1] == 1


def test_a_flame_wheel_and_an_unarmed_shade_beside_him_come_first():
    rank = lambda name, distance=600: _target_priority((distance, distance, 0, {"name": name}))
    assert rank("ChariotSuicide") < rank("FlurrySpawner") < rank("ShadeSpearUnit")
    assert rank("ShadeNaked", 200) < rank("FlurrySpawner") < rank("ShadeNaked", 600)
