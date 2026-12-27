"""Hades' helpers are gone for before Hades himself (handoff 301)."""
import pytest

from agent.macro import planner
from agent.policy import HeuristicPolicy, heuristic


@pytest.fixture(autouse=True)
def no_map(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)


def unit(name, x, ident, armor=1.0, **more):
    return {"id": ident, "name": name, "x": x, "y": 0.0, "angle": 0, "hpFrac": 1.0, "armorFrac": armor, "los": True, **more}


HADES = unit("Hades", -500.0, 1, boss=True)


def goal(policy, *enemies, room="D_Boss01"):
    """The id of the enemy he goes for, by the target of the attack rules."""
    policy.act({"room": {"name": room, "depth": 45, "combat": True}, "hud": {}, "enemies": [HADES, *enemies],
                "hero": {"x": 0.0, "y": 0.0, "angle": 0, "hp": 100, "maxHp": 100}, "elapsed_frames": 2,
                "view": {"x": 0.0, "y": 0.0, "halfWidth": 1200, "halfHeight": 680}})
    return policy._stone_target[3]["id"]


@pytest.mark.parametrize("name", sorted(heuristic._HADES_HELPERS))
def test_a_helper_comes_before_hades(name):
    assert goal(HeuristicPolicy(), unit(name, 900.0, 2)) == 2


@pytest.mark.parametrize("name,room", [
    ("ShieldRangedSuperElite", "D_Boss01"), ("RangedBurrowerSuperElite", "D_Boss01"),
    ("DisembodiedHandSuperElite", "D_Boss01"), ("ShadeBowUnitSuperElite", "C_Boss01")])
def test_others_and_other_rooms_keep_the_boss_first(name, room):
    assert goal(HeuristicPolicy(), unit(name, 900.0, 2), room=room) == 1


def test_he_stays_with_one_helper_until_it_falls():
    policy, near, far = HeuristicPolicy(), "ShadeBowUnitSuperElite", "ShadeSwordUnitSuperElite"
    assert goal(policy, unit(near, 600.0, 2), unit(far, 900.0, 3)) == 2
    assert goal(policy, unit(near, 900.0, 2, 0.8), unit(far, 600.0, 3)) == 2
    assert goal(policy, unit(far, 600.0, 3)) == 3
    assert goal(policy) == 1


def test_a_helper_he_gets_nowhere_with_is_left_for_a_while():
    policy, bow = HeuristicPolicy(), "ShadeBowUnitSuperElite"
    goals = [goal(policy, unit(bow, 900.0, 2)) for _ in range(250)]  # 25 s
    first = goals.index(1)
    assert 78 <= first <= 84
    again = goals.index(2, first)
    assert 96 <= again - first <= 104


def test_a_helper_that_loses_health_is_not_left():
    policy, bow = HeuristicPolicy(), "ShadeBowUnitSuperElite"
    assert all(goal(policy, unit(bow, 900.0, 2, 1 - (step // 50) / 10)) == 2 for step in range(250))
