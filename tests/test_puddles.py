"""The poison puddles of the Styx's rat brutes (handoff 279)."""
import math

import pytest

from agent.env.actions import ATTACK, DASH
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy
from agent.policy.puddles import _LASTS, _SHAKEN, LARGE_CLEAR, SMALL_CLEAR, Y_SCALE, Puddles

VISIT = ("D_Nowhere", 46)
BOX = (-800.0, 800.0, -400.0, 400.0)


def brute(x=150.0, y=0.0, pose=None, ident=5, **kwargs):
    return {"id": ident, "name": "RatThug", "x": x, "y": y, **({"windup": {"name": pose}} if pose else {}), **kwargs}


SHAKES = brute(pose="EnemyRatThugShake_Start")


def look(puddles, now, units=(), *, at=(0.0, 0.0), poisoned=False, hp=100, visit=VISIT, lost=(), box=BOX):
    puddles.observe(visit, now, at, poisoned, hp, units, lambda ident: ident in lost, box)
    return puddles.zones()


def test_a_large_puddle_lies_where_a_brute_died_before_his_eyes():
    puddles = Puddles()
    assert look(puddles, 1.0, [brute()]) == []
    assert look(puddles, 1.1) == [((150.0, 0.0), LARGE_CLEAR, Y_SCALE)]
    assert look(puddles, 1.1 + _LASTS - 0.01) and not look(puddles, 1.1 + _LASTS + 0.01)


@pytest.mark.parametrize("unit, box", [(brute(x=700.0), BOX), (brute(), None),
                                       (brute(name="Crawler"), BOX), (brute(lastSeen=True), BOX)])
def test_one_that_may_only_have_left_the_picture_leaves_none(unit, box):
    puddles = Puddles()
    look(puddles, 1.0, [unit], box=box)
    assert look(puddles, 1.1, box=box) == []


def test_whether_an_unseen_brute_still_has_a_row_makes_no_difference():
    told = []
    for rows in ([], [brute()]):
        puddles = Puddles()
        look(puddles, 1.0, [brute()])
        told.append(look(puddles, 1.1, rows, lost=(5,)))
    assert told[0] == told[1]


def test_the_poison_tells_of_a_small_one_under_him_only_if_a_brute_has_shaken_near():
    puddles = Puddles()
    look(puddles, 1.0, [SHAKES])
    assert look(puddles, 2.0, [brute()], poisoned=True) == [((0.0, 0.0), SMALL_CLEAR, Y_SCALE)]
    puddles = Puddles()
    look(puddles, 1.0, [brute()])  # no shake: a Satyr's dart
    assert look(puddles, 2.0, [brute()], poisoned=True) == []
    puddles = Puddles()
    look(puddles, 1.0, [brute(x=600.0, pose="EnemyRatThugShake_Loop")])
    assert look(puddles, 2.0, [brute()], poisoned=True) == []


def test_a_stronger_tick_tells_where_he_stood_when_the_dose_was_taken():
    puddles, now, hp = Puddles(), 2.0, 100
    look(puddles, 1.0, [SHAKES])
    look(puddles, now, [brute()], poisoned=True, hp=hp)
    for step in range(1, 25):
        # He walks 50 units a step for 4 steps, then stands in a second puddle for a while.
        now, x = 2.0 + 0.1 * step, min(step, 8) * 50.0
        hp -= 0 if step < 9 else 1 if step < 18 else 2
        zones = look(puddles, now, [brute()], at=(x, 0.0), poisoned=True, hp=hp)
        assert len(zones) == (1 if step < 18 else 2)
    assert zones[1][0] == (400.0, 0.0)


@pytest.mark.parametrize("loss, marks", [(1, 1), (7, 2), (25, 1)])
def test_many_doses_at_once_count_and_a_blow_does_not(loss, marks):
    puddles = Puddles()
    look(puddles, 1.0, [SHAKES])
    look(puddles, 2.0, [brute()], poisoned=True)
    look(puddles, 2.1, [brute()], at=(400.0, 0.0), poisoned=True)
    look(puddles, 2.9, [brute()], at=(400.0, 0.0), poisoned=True, hp=99)
    look(puddles, 3.0, [brute()], at=(400.0, 0.0), poisoned=True, hp=98)
    assert len(look(puddles, 3.1, [brute()], at=(400.0, 0.0), poisoned=True, hp=98 - loss)) == marks


def test_while_poisoned_the_shaken_ground_counts_too():
    puddles = Puddles()
    look(puddles, 1.0, [SHAKES])
    assert puddles.zones(shaken=True) == []
    look(puddles, 2.0, [brute()], poisoned=True)
    assert ((150.0, 0.0), _SHAKEN, Y_SCALE) in puddles.zones(shaken=True)
    look(puddles, 3.0, [brute()])  # cured
    assert len(puddles.zones(shaken=True)) == 1


def test_the_poison_left_and_another_room():
    puddles = Puddles()
    look(puddles, 1.0, [SHAKES])
    look(puddles, 2.0, [SHAKES], poisoned=True)
    assert puddles.poison_left(3.0) == pytest.approx(7.85)
    assert look(puddles, 3.1, visit=("D_Elsewhere", 47)) == [] and puddles.poison_left(3.1) == 0


def fight(units, *, shake_until=0.3, poisoned_at=1.0, seconds=2.0, pool=None, start=(0.0, 0.0)):
    """His way from `start`; the brutes keep their place, he is poisoned from `poisoned_at` on."""
    policy, (x, y), acts = HeuristicPolicy(), start, []
    for step in range(round(seconds / 0.1)):
        t = 0.1 * step
        enemies = [{**unit, "los": True, "hpFrac": 1.0, "angle": 180,
                    **({"windup": {"name": "EnemyRatThugShake_Start", "age": round(t, 2)}} if t < shake_until else {})}
                   for unit in units(t)]
        move, button, _ = map(int, policy.act({
            "room": {"name": "D_Nowhere", "depth": 46, "combat": True, "biome": "Styx"}, "screen": "InGameUI",
            "hud": True, "hero": {"x": x, "y": y, "angle": 0, "hp": 100, "maxHp": 100, "castAmmo": 0, "traits": [],
                                  "poisoned": t >= poisoned_at},
            "enemies": enemies, "doors": [], "traps": [], "breakables": [], "elapsed_frames": 2,
            "interactables": [{"id": 9, "kind": "curePool", "ready": True, "x": pool[0], "y": pool[1],
                               "usePrompt": math.dist(pool, (x, y)) < 170}] if pool else [],
            "view": {"x": x, "y": y, "halfWidth": 1066, "halfHeight": 600}, "camera": {"time": t}}))
        policy.note_applied_movement(move)
        policy.note_applied_button(button)
        acts.append((t, (x, y), move, button))
        if move:
            dx, dy = combat_direction(move - 1)
            reach = 300 if button == DASH else 0 if button == ATTACK else 54
            x, y = x + dx * reach, y + dy * reach
    return acts


def test_he_leaves_the_puddle_he_stands_in_and_does_not_come_back():
    acts = fight(lambda t: [brute()])
    spot = next(place for t, place, *_ in acts if t >= 1.0)
    for t, (x, y), *_ in acts:
        if t >= 1.6:
            assert math.hypot(x - spot[0], (y - spot[1]) / Y_SCALE) >= SMALL_CLEAR - 1


def test_from_the_edge_he_swings_at_whom_he_reaches():
    # A second brute died between them; the first stands behind its puddle, in reach.
    acts = fight(lambda t: [brute(x=230.0)] + ([brute(x=190.0, ident=6)] if t < 0.35 else []),
                 shake_until=0, poisoned_at=9, seconds=3.0)
    late = [(place, button) for t, place, _, button in acts if t > 1.0]
    assert any(button == ATTACK for _, button in late)
    assert all(math.hypot(x - 190, y / Y_SCALE) >= LARGE_CLEAR - 1 for (x, y), _ in late)


def test_with_the_poison_fresh_he_walks_to_a_pool_farther_off():
    pool = (-780.0, 0.0)
    acts = fight(lambda t: [], seconds=4.0, pool=pool)  # seen at the start, 780 units off
    assert math.dist(acts[-1][1], pool) < 200
    policy = HeuristicPolicy()
    policy._pools_seen = {9}
    row = {"id": 9, "kind": "curePool", "ready": True, "x": 1200.0, "y": 0.0}
    hero = {"poisoned": True}
    policy._game_now = 10.0
    for dosed, near in ((9.5, 1), (4.0, 0)):
        policy._puddles._dosed = dosed
        assert len(policy._pools_near({"interactables": [row]}, hero, (0.0, 0.0))) == near
