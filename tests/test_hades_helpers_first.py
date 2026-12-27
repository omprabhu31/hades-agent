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


def goal(policy, *enemies, room="D_Boss01", hades=HADES, depth=45, view=True, **hero):
    """The id of the enemy he goes for, by the target of the attack rules."""
    policy.act({"room": {"name": room, "depth": depth, "combat": True}, "hud": {},
                "enemies": [*[hades] * bool(hades), *enemies], "elapsed_frames": 2,
                "hero": {"x": 0.0, "y": 0.0, "angle": 0, "hp": 100, "maxHp": 100, **hero},
                **({"view": {"x": 0.0, "y": 0.0, "halfWidth": 1200, "halfHeight": 680}} if view else {})})
    return policy._stone_target[3]["id"]


@pytest.mark.parametrize("name", sorted(heuristic._HADES_HELPERS))
def test_a_helper_comes_before_hades(name):
    assert goal(HeuristicPolicy(), unit(name, 900.0, 2)) == 2


@pytest.mark.parametrize("name,room", [
    ("RangedBurrowerSuperElite", "D_Boss01"),
    ("DisembodiedHandSuperElite", "D_Boss01"), ("ShadeBowUnitSuperElite", "C_Boss01")])
def test_others_and_other_rooms_keep_the_boss_first(name, room):
    assert goal(HeuristicPolicy(), unit(name, 900.0, 2), room=room) == 1


@pytest.mark.parametrize("name", ["ShadeNakedSuperElite", "ShieldRangedSuperElite"])
def test_a_soul_and_a_shield_crystal_go_before_the_others(name):
    policy, bow = HeuristicPolicy(), unit("ShadeBowUnitSuperElite", 600.0, 2)
    assert goal(policy, bow) == 2
    assert goal(policy, bow, unit(name, 900.0, 3)) == 3
    assert goal(policy, bow) == 2


def test_he_stays_with_one_helper_until_it_falls():
    policy, near, far = HeuristicPolicy(), "ShadeBowUnitSuperElite", "ShadeSwordUnitSuperElite"
    assert goal(policy, unit(near, 600.0, 2), unit(far, 900.0, 3)) == 2
    assert goal(policy, unit(near, 900.0, 2, 0.8), unit(far, 600.0, 3)) == 2
    assert goal(policy, unit(far, 600.0, 3)) == 3
    assert goal(policy) == 1


BOW = "ShadeBowUnitSuperElite"


def test_after_a_helper_he_gets_nowhere_with_hades_has_his_turn():
    policy = HeuristicPolicy()
    goals = [goal(policy, unit(BOW, 900.0, 2)) for _ in range(250)]  # 25 s
    first = goals.index(1)
    assert 78 <= first <= 84
    assert 96 <= goals.index(2, first) - first <= 104


def test_several_helpers_out_of_reach_do_not_keep_him_from_hades():
    policy = HeuristicPolicy()
    goals = [goal(policy, *(unit(BOW, 700.0 + 100 * ident, ident) for ident in (2, 3, 4))) for _ in range(400)]
    assert goals.count(1) > 190
    assert set(goals) == {1, 2, 3} or set(goals) == {1, 2, 3, 4}  # and not the same one again


def test_one_close_by_that_he_cannot_hurt_does_not_either():
    policy = HeuristicPolicy()
    goals = [goal(policy, unit(BOW, 245.0, 2)) for _ in range(200)]
    assert goals.count(1) > 90


@pytest.mark.parametrize("change,kept", [(-0.1, True), (0.1, False)])
def test_only_a_loss_of_health_counts_as_getting_somewhere(change, kept):
    policy = HeuristicPolicy()
    goals = [goal(policy, unit(BOW, 900.0, 2, 0.5 + change * (step // 50))) for step in range(200)]
    assert all(ident == 2 for ident in goals) == kept


def test_nothing_is_carried_into_another_visit():
    policy = HeuristicPolicy()
    while goal(policy, unit(BOW, 900.0, 2)) == 2:
        pass
    assert goal(policy, unit(BOW, 900.0, 2), depth=46) == 2


def test_without_hades_to_be_seen_he_goes_for_whom_there_is():
    policy = HeuristicPolicy()
    while goal(policy, unit(BOW, 900.0, 2)) == 2:
        pass
    assert goal(policy, unit(BOW, 900.0, 2), hades=None) == 2


def test_before_the_first_picture_and_with_the_rail_hades_stays_first():
    assert goal(HeuristicPolicy(), unit(BOW, 900.0, 2), view=False) == 1
    policy = HeuristicPolicy()
    with pytest.raises(TypeError):  # the Rail shoots and picks no target here
        goal(policy, unit(BOW, 900.0, 2), weapon="GunWeapon")
    assert policy._helper is None
