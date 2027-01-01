"""The poison puddles of the Styx's rat brutes (handoff 279)."""
import math
from pathlib import Path
from types import SimpleNamespace

import pytest

from agent.env.actions import ATTACK, CAST, DASH
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _RangedZone
from agent.policy.puddles import _LASTS, _SHAKEN, CLEAR, Y_SCALE, Puddles

VISIT = ("D_Nowhere", 46)


def brute(x=150.0, y=0.0, pose=None, ident=5, **kwargs):
    return {"id": ident, "name": "RatThug", "x": x, "y": y, **({"windup": {"name": pose}} if pose else {}), **kwargs}


SHAKES = brute(pose="EnemyRatThugShake_Start")


def look(puddles, now, units=(), *, at=(0.0, 0.0), poisoned=False, hp=100, visit=VISIT, lost=()):
    puddles.observe(visit, now, at, poisoned, hp, units, lambda ident: ident in lost)
    return puddles.zones()


def test_a_brute_that_dies_leaves_nothing_to_keep_off():
    # The large puddle has no StyxPoison: he stood in two for 1.5 s without a dose (live118, live119).
    puddles = Puddles()
    look(puddles, 1.0, [SHAKES])
    assert look(puddles, 1.1) == []


def test_a_known_puddle_lies_until_it_has_dried():
    puddles = Puddles()
    look(puddles, 1.0, [SHAKES])
    assert look(puddles, 2.0, poisoned=True)
    assert look(puddles, 2.0 + _LASTS - 0.01) and not look(puddles, 2.0 + _LASTS + 0.01)


def test_an_unseen_brute_shakes_nothing_he_knows_of():
    puddles = Puddles()
    look(puddles, 1.0, [SHAKES], lost=(5,))
    look(puddles, 1.1, [{**SHAKES, "lastSeen": True}])
    assert look(puddles, 2.0, poisoned=True) == []


def test_the_poison_tells_of_a_small_one_under_him_only_if_a_brute_has_shaken_near():
    puddles = Puddles()
    look(puddles, 1.0, [SHAKES])
    assert look(puddles, 2.0, [brute()], poisoned=True) == [((0.0, 0.0), CLEAR, Y_SCALE)]
    puddles = Puddles()
    look(puddles, 1.0, [brute()])  # no shake: a Satyr's dart
    assert look(puddles, 2.0, [brute()], poisoned=True) == []
    puddles = Puddles()
    look(puddles, 1.0, [brute(x=600.0, pose="EnemyRatThugShake_Loop")])
    assert look(puddles, 2.0, [brute()], poisoned=True) == []


def test_a_launch_without_a_pose_is_a_shake():
    # A stunned brute throws its puddles without the pose (live130, D_Combat02: 91 HP).
    puddles = Puddles()
    look(puddles, 1.0, [brute(firedAgo=0.05)])
    assert look(puddles, 2.0, [brute(firedAgo=1.05)], poisoned=True) == [((0.0, 0.0), CLEAR, Y_SCALE)]


@pytest.mark.parametrize("unit, lost", [({"firedAgo": 0.6}, ()), ({"firedAgo": None}, ()), ({"firedAgo": 0.05}, (5,)),
                                        ({"firedAgo": 0.05, "lastSeen": True}, ()),
                                        ({"firedAgo": 0.05, "name": "SatyrRanged"}, ())])
def test_but_not_an_old_one_nor_an_unseen_one_nor_anothers(unit, lost):
    puddles = Puddles()
    look(puddles, 1.0, [{**brute(), **unit}], lost=lost)
    assert look(puddles, 2.0, poisoned=True) == []


@pytest.mark.parametrize("fires, shake", [(0.52, False), (0.2, True)])  # after the start of the bite's pose
def test_a_bite_throws_no_puddles_but_one_broken_off_may_end_in_a_shake(fires, shake):
    puddles, now = Puddles(), 1.0
    while now < 1.0 + fires:
        look(puddles, now, [brute(windup={"name": "EnemyRatThugAttackBite_Start", "ago": now - 1.0, "kind": "pose"})])
        now += 0.1
    for later in (0.0, 0.1, 0.2):  # one launch, listed on
        look(puddles, now + later, [brute(firedAgo=now + later - 1.0 - fires)])
    assert len(puddles._shaken) == shake
    assert bool(look(puddles, 2.5, poisoned=True)) is shake


def test_a_bite_begun_out_of_the_picture_is_still_a_bite():
    puddles = Puddles()
    look(puddles, 1.0, [brute(windup={"name": "EnemyRatThugAttackBite_Start", "ago": 0.0, "kind": "pose", "late": True})])
    look(puddles, 1.2, [brute(firedAgo=0.02)])
    assert look(puddles, 2.0, poisoned=True) == []


def test_a_bite_that_comes_into_view_does_not_explain_an_earlier_launch():
    puddles = Puddles()
    late = {"name": "EnemyRatThugAttackBite_Start", "ago": 0.02, "kind": "pose", "late": True}
    look(puddles, 1.0, [brute(windup=late, firedAgo=0.25)])
    assert len(puddles._shaken) == 1


def test_a_row_without_a_place_does_not_use_up_the_launch():
    puddles = Puddles()
    look(puddles, 1.0, [brute(x=None, firedAgo=0.05)])
    look(puddles, 1.1, [brute(firedAgo=0.15)])
    assert len(puddles._shaken) == 1


def test_where_a_brute_walks_after_its_launch_no_puddles_lie():
    puddles = Puddles()
    look(puddles, 1.0, [brute(x=600.0, firedAgo=0.05)])
    look(puddles, 1.3, [brute(x=440.0, firedAgo=0.35)])
    assert look(puddles, 2.0, poisoned=True) == []


def test_a_stronger_tick_tells_where_he_stood_when_the_dose_was_taken():
    puddles, now, hp = Puddles(), 2.0, 100
    look(puddles, 1.0, [SHAKES])
    look(puddles, now, [brute()], poisoned=True, hp=hp)
    for step in range(1, 25):
        # He walks 50 units a step, and at 400 through a second puddle.
        now, x = 2.0 + 0.1 * step, step * 50.0
        hp -= 0 if step < 9 else 1 if step < 18 else 2 if step < 24 else 3
        zones = look(puddles, now, [brute()], at=(x, 0.0), poisoned=True, hp=hp)
        assert len(zones) == (1 if step < 19 else 2)  # the second strong tick tells
    assert zones[1][0][0] == pytest.approx(400.0, abs=60)


@pytest.mark.parametrize("losses, marks", [((1, 1), 1), ((7, 7), 2), ((7, 8), 2), ((25, 1), 1), ((25, 25), 1), ((3, 1), 1), ((10, 0, 1), 1)])
def test_many_doses_at_once_count_and_a_blow_does_not(losses, marks):
    puddles = Puddles()
    look(puddles, 1.0, [SHAKES])
    look(puddles, 2.0, [brute()], poisoned=True)
    look(puddles, 2.1, [brute()], at=(400.0, 0.0), poisoned=True)
    look(puddles, 2.9, [brute()], at=(400.0, 0.0), poisoned=True, hp=99)
    look(puddles, 3.0, [brute()], at=(400.0, 0.0), poisoned=True, hp=98)
    hp = 98
    for step, loss in enumerate(losses):
        hp -= loss
        zones = look(puddles, 3.1 + 0.1 * step, [brute()], at=(400.0, 0.0), poisoned=True, hp=hp)
    assert len(zones) == marks
    assert puddles._level == (1 if marks == 1 else 7)


def test_poison_that_grows_with_every_tick_is_followed():
    puddles, hp = Puddles(), 100
    look(puddles, 1.0, [SHAKES])
    look(puddles, 2.0, [brute()], poisoned=True)
    for step, loss in enumerate((1, 1, 2, 3, 4)):
        hp -= loss
        look(puddles, 2.9 + 0.1 * step, [brute()], poisoned=True, hp=hp)
    assert puddles._level == 3  # the last of them waits for the next tick


def test_while_poisoned_the_shaken_ground_counts_too():
    puddles = Puddles()
    look(puddles, 1.0, [SHAKES])
    assert puddles.zones(shaken=True) == []
    look(puddles, 2.0, [brute()], poisoned=True)
    assert len(puddles.zones(shaken=True)) == 1  # first out of the one he stands in
    look(puddles, 2.3, [brute()], at=(-170.0, 0.0), poisoned=True)
    assert ((150.0, 0.0), _SHAKEN, Y_SCALE) in puddles.zones(shaken=True)
    look(puddles, 3.0, [brute()], at=(-170.0, 0.0))  # cured
    assert len(puddles.zones(shaken=True)) == 1


def test_the_poison_left_and_another_room():
    puddles = Puddles()
    look(puddles, 1.0, [SHAKES])
    look(puddles, 2.0, [SHAKES], poisoned=True)
    assert puddles.poison_left(3.0) == pytest.approx(7.0)
    look(puddles, 6.0, [SHAKES], poisoned=True, hp=90)  # further doses do not prolong it
    look(puddles, 6.1, [SHAKES], poisoned=True, hp=80)
    assert puddles.poison_left(7.0) == pytest.approx(3.0)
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
            assert math.hypot(x - spot[0], (y - spot[1]) / Y_SCALE) >= CLEAR - 1


def test_from_the_edge_he_swings_at_whom_he_reaches():
    acts = fight(lambda t: [brute(x=230.0)], seconds=4.0)
    spot = next(place for t, place, *_ in acts if t >= 1.0)
    late = [(place, button) for t, place, _, button in acts if t > 1.8]
    assert any(button == ATTACK for _, button in late)
    assert all(math.hypot(x - spot[0], (y - spot[1]) / Y_SCALE) >= CLEAR - 1 for (x, y), _ in late)


def test_with_the_poison_fresh_he_walks_to_a_pool_farther_off():
    pool = (-780.0, 0.0)
    acts = fight(lambda t: [], seconds=4.0, pool=pool)  # seen at the start, 780 units off
    assert min(math.dist(place, pool) for _, place, *_ in acts) < 200
    policy = HeuristicPolicy()
    policy._pools_seen = {9}
    row = {"id": 9, "kind": "curePool", "ready": True, "x": 1200.0, "y": 0.0}
    hero = {"poisoned": True}
    policy._game_now = 10.0
    for dosed, near in ((9.5, 1), (4.0, 0)):
        policy._puddles._dosed = dosed
        assert len(policy._pools_near({"interactables": [row]}, hero, (0.0, 0.0))) == near


def known(monkeypatch, marks, shaken=()):
    """He knows of puddles at these places from the start, and learns of no others."""
    monkeypatch.setattr(Puddles, "observe", lambda self, *args: None)
    monkeypatch.setattr(Puddles, "zones", lambda self, near=False: [
        *((place, CLEAR, Y_SCALE) for place in marks), *((place, _SHAKEN, Y_SCALE) for place in shaken if near)])


def depth(place, mark, clear=CLEAR):
    return clear - math.hypot(place[0] - mark[0], (place[1] - mark[1]) / Y_SCALE)


def test_from_the_middle_of_a_puddle_he_dashes(monkeypatch):
    known(monkeypatch, [(0.0, 0.0)])
    acts = fight(lambda t: [brute(x=600.0)], shake_until=0, poisoned_at=0, seconds=0.5)
    assert DASH in [button for *_, button in acts[:2]]


def test_across_a_puddle_he_swings_at_whom_he_reaches(monkeypatch):
    known(monkeypatch, [(250.0, 0.0)])
    acts = fight(lambda t: [brute(x=290.0)], shake_until=0, poisoned_at=9, start=(80.0, 0.0))
    assert ATTACK in [button for *_, button in acts]
    assert all(depth(place, (250.0, 0.0)) <= 1 for _, place, *_ in acts)


@pytest.mark.parametrize("dash", [True, False])
def test_he_gets_past_a_puddle_with_and_without_a_dash(monkeypatch, dash):
    known(monkeypatch, [(250.0, 0.0)])
    if not dash:
        monkeypatch.setattr(HeuristicPolicy, "_safe_dash", lambda *args, **kwargs: 0)
    acts = fight(lambda t: [brute(x=800.0)], shake_until=0, poisoned_at=9, seconds=2.0, start=(85.0, 0.0))
    assert any(place[0] > 450 for t, place, *_ in acts if t < (0.6 if dash else 1.6))
    assert all(depth(place, (250.0, 0.0)) <= 1 for _, place, *_ in acts)


def test_the_shaken_ground_counts_only_without_a_pool_to_go_to(monkeypatch):
    shake = (80.0, 0.0)
    known(monkeypatch, [], [shake])
    last = [fight(lambda t: [], poisoned_at=0, seconds=1.0, pool=pool)[-1][1] for pool in (None, (790.0, 0.0))]
    assert depth(last[0], shake, _SHAKEN) <= 1
    assert last[1][0] > 250  # through it, to the pool


class Floor:
    """An open floor without a wall."""
    lava_ids = ()

    def terrain_step_clear(self, *args, **kwargs):
        return True

    attack_clear = walk_clear = zones_clear = terrain_step_clear

    def plan(self, start, goal, *args, **kwargs):
        return [SimpleNamespace(point=goal)]


def to_the_pool(far, ready=True, enemies=(), threats=(), floor=True, monkeypatch=None):
    policy = HeuristicPolicy()
    if floor:
        policy._combat_approach.terrain_view = lambda obs: (("x", 1), Floor(), (True, None))
    monkeypatch.setattr(HeuristicPolicy, "_protective_dash_ready", ready)
    obs = {"room": {"name": "D_Nowhere", "depth": 46, "combat": True}, "enemies": list(enemies), "traps": [],
           "hero": {"x": 0.0, "y": 0.0, "angle": 0, "hp": 100, "maxHp": 100, "poisoned": True},
           "interactables": [{"id": 9, "kind": "curePool", "ready": True, "x": far, "y": 0.0}],
           "view": {"x": 0.0, "y": 0.0, "halfWidth": 1066, "halfHeight": 600}}
    policy._pools_seen, policy._frame_room = {9}, ("D_Nowhere", 46)
    return policy, policy._to_cure_pool(obs, obs["hero"], (0.0, 0.0), 0.0, threats)


def test_past_brutes_that_bar_the_way_to_the_pool_he_dashes(monkeypatch):
    """Two of them side by side on the way, as in the fatal visit of live145."""
    pair = [brute(x=100.0, y=-45.0), brute(x=100.0, y=45.0, ident=6), brute(x=20.0, y=-80.0, ident=7),
            brute(x=20.0, y=80.0, ident=8)]
    policy, step = to_the_pool(380.0, enemies=pair, monkeypatch=monkeypatch)
    assert step[:2] == (1, DASH) and policy._pool_step == (1, DASH) and policy._pool_walk == 0
    assert to_the_pool(380.0, ready=False, enemies=pair, monkeypatch=monkeypatch)[1] is None


def test_on_a_free_way_he_dashes_only_while_it_is_long_and_only_straight_on(monkeypatch):
    assert to_the_pool(700.0, monkeypatch=monkeypatch)[1][:2] == (1, DASH)
    assert to_the_pool(380.0, monkeypatch=monkeypatch)[1][:2] == (1, 0)
    assert to_the_pool(700.0, ready=False, monkeypatch=monkeypatch)[1][:2] == (1, 0)
    assert to_the_pool(700.0, floor=False, monkeypatch=monkeypatch)[1][:2] == (1, 0)  # walls unknown
    landing = _RangedZone((300.0, 0.0), 100.0)
    assert to_the_pool(700.0, threats=[landing], monkeypatch=monkeypatch)[1][:2] == (1, 0)


@pytest.mark.parametrize("fire", [False, True])
def test_no_dash_on_the_way_lands_under_a_bomb_or_in_a_beam(monkeypatch, fire):
    """They are observed only after the way was chosen (first review of 397): then he walks it."""
    policy = HeuristicPolicy()
    policy._combat_approach.terrain_view = lambda obs: (("x", 1), Floor(), (True, None))
    monkeypatch.setattr(HeuristicPolicy, "_fire_beyond_pit", lambda self, obs, position, move: fire)
    for tick in range(3):
        move, button, _ = map(int, policy.act({
            "room": {"name": "D_Nowhere", "depth": 46, "combat": True, "biome": "Styx"}, "screen": "InGameUI",
            "hud": True, "hero": {"x": 0.0, "y": 0.0, "angle": 0, "hp": 100, "maxHp": 100, "castAmmo": 0, "traits": [],
                                  "poisoned": tick == 2},
            "enemies": [{**brute(x=-600.0, y=300.0), "los": True, "hpFrac": 1.0, "angle": 180}], "doors": [],
            "traps": [], "breakables": [], "elapsed_frames": 6, "camera": {"time": tick / 10},
            "interactables": [{"id": 9, "kind": "curePool", "ready": True, "x": 700.0, "y": 0.0}],
            "view": {"x": 0.0, "y": 0.0, "halfWidth": 1066, "halfHeight": 600}}))
        policy.note_applied_movement(move)
        policy.note_applied_button(button)
    assert (move, button) == (1, 0 if fire else DASH)
    assert (policy._pool_dash_rest > policy._game_now) is fire


def test_the_walk_kept_for_a_refused_dash_leads_into_nothing_drawn(monkeypatch):
    """A dash passes over a small zone just ahead; the walk in its place would not (second review of 397)."""
    policy, step = to_the_pool(700.0, threats=[_RangedZone((75.0, 0.0), 30.0)], monkeypatch=monkeypatch)
    assert step[:2] == (1, DASH) and policy._pool_walk == 0
    assert to_the_pool(700.0, monkeypatch=monkeypatch)[0]._pool_walk == 1


def test_after_a_refused_dash_he_fights_the_brutes_in_his_way(monkeypatch):
    pair = [brute(x=100.0, y=-45.0), brute(x=100.0, y=45.0, ident=6), brute(x=20.0, y=-80.0, ident=7),
            brute(x=20.0, y=80.0, ident=8)]
    policy, step = to_the_pool(380.0, enemies=pair, monkeypatch=monkeypatch)
    assert step[1] == DASH
    policy._pool_dash_rest = policy._game_now + 0.1
    obs = {"room": {"name": "D_Nowhere", "depth": 46, "combat": True}, "enemies": pair, "traps": [],
           "hero": {"poisoned": True}, "interactables": [{"id": 9, "kind": "curePool", "ready": True, "x": 380.0, "y": 0.0}]}
    assert policy._to_cure_pool(obs, obs["hero"], (0.0, 0.0), 0.0) is None


def test_a_spent_pool_ends_the_count_of_the_way_to_it():
    policy = HeuristicPolicy()
    policy._pool_try = 99, 300.0, 1.0, 300.0, 3.0
    obs = scene((7600.0, 8250.0), pools=((7700.0, 8250.0),), ready=False)  # poisoned anew before a clean look
    policy._frame_room = "D_Mini08", 54
    policy._cue_view.apply(obs, 0.1)
    policy._note_pools(obs)
    assert policy._pools_spent and policy._pool_try is None


def tries(monkeypatch, places):
    policy = HeuristicPolicy()
    policy._pools_seen, policy._decision_seconds = {9}, 0.1
    policy._frame_room = "D_Nowhere", 46
    policy._puddles._dosed = 0.0
    monkeypatch.setattr(HeuristicPolicy, "_protective_dash_ready", False)
    obs = {"room": {"name": "D_Nowhere", "depth": 46, "combat": True}, "enemies": [], "hero": {"poisoned": True},
           "traps": [], "interactables": [{"id": 9, "kind": "curePool", "ready": True, "x": 0.0, "y": 0.0}]}
    for tick, far in enumerate(places):
        if policy._to_cure_pool(obs, obs["hero"], (far, 0.0), 0.0) is None:
            return tick
    return None


def test_ground_lost_to_a_dodge_does_not_use_up_his_patience_with_the_pool(monkeypatch):
    """Thrown back from 500 units to 700, he makes the way good again: that is progress."""
    assert tries(monkeypatch, (500.0, *[700.0] * 11, 650.0, 600.0, 550.0, 500.0, 450.0)) is None


def test_to_and_fro_before_a_pool_he_does_not_go_on_for_ever(monkeypatch):
    assert 35 <= tries(monkeypatch, [500.0, 600.0] * 100) <= 45


@pytest.mark.parametrize("far, puddle", [(600.0, 450.0), (900.0, 600.0)])
def test_a_puddle_beside_the_pool_does_not_keep_him_from_the_cure(monkeypatch, far, puddle):
    pool = (far, 0.0)
    known(monkeypatch, [(puddle, 0.0)])
    acts = fight(lambda t: [], poisoned_at=0, seconds=2.0, pool=pool)
    assert any(math.dist(place, pool) < 170 for t, place, *_ in acts if t < 1.8)


@pytest.fixture
def geometry():
    folder = Path(__file__).parents[1] / "runtime" / "geometry"
    if not (folder / "D_Mini03.json").exists():
        pytest.skip("the room maps are not in the repository")


def test_the_way_to_a_pool_leads_round_a_puddle_but_not_round_one_beside_the_pool(geometry, monkeypatch):
    at, place = (7500.0, 8700.0), (6602.0, 8496.0)
    ways = []
    for marks in ([], [(7432.0, 8711.0)], [(6950.0, 8620.0)]):
        known(monkeypatch, marks)
        policy = HeuristicPolicy()
        obs = {"room": {"name": "D_Mini03", "depth": 40, "combat": True}, "hud": {}, "enemies": [], "traps": [],
               "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 100, "maxHp": 200, "poisoned": True},
               "interactables": [{"id": 9, "kind": "curePool", "ready": True, "x": place[0], "y": place[1]}],
               "doors": [{"id": 549023, "x": 6857.4, "y": 8275.9}], "elapsed_frames": 2,
               "view": {"x": at[0], "y": at[1], "halfWidth": 1366, "halfHeight": 900}}
        policy.act(obs)
        assert policy._combat_approach.terrain_view(obs)[2][0]
        ways.append(policy._way_to_pool(obs, at, obs["interactables"][0]))
    assert ways[0] and ways[1] != ways[0] and ways[2] == ways[0]


def test_he_knows_a_pool_only_as_he_last_saw_it():
    policy = HeuristicPolicy(infer_stalls=False)

    def look(at, ready, poisoned=True):
        row = {"id": 9, "kind": "curePool", "ready": ready, "x": 0.0, "y": 0.0}
        view = {"room": {"name": "D_Combat02", "depth": 44, "combat": True}, "hud": {}, "enemies": [], "traps": [],
                "hero": {"x": at, "y": 0.0, "angle": 0, "hp": 100, "maxHp": 100, "poisoned": poisoned},
                "view": {"x": at, "y": 0.0, "halfWidth": 1200, "halfHeight": 680}, "interactables": [row],
                "elapsed_frames": 2}
        policy.act(view)
        policy._puddles._dosed = policy._game_now  # the poison is fresh, so far pools are worth a walk
        return len(policy._pools_near(view, view["hero"], (0.0, 100.0)))

    assert look(300.0, True) == 1
    assert look(3000.0, False) == 1  # used up out of his sight: he can't know
    assert look(300.0, False) == 0
    assert look(3000.0, True) == 0   # and not that it is back either
    assert look(300.0, True) == 1


def on_map(room):
    """A policy that knows where he is on that room's real map."""
    from agent.env.navigation import planner

    grid, policy = planner.load(room), HeuristicPolicy(infer_stalls=False)
    policy._combat_approach.terrain_view = lambda obs: ((room, 54), grid, (True, None))
    return grid, policy


CURE, TAKEOFF, LANDING = (6975.3, 8523.9), (7337.5, 8337.5), (7337.5, 8650.0)  # in D_Mini08, a pit between


def test_he_sees_the_glow_of_a_pool_near_the_top_of_the_picture():
    at = (10400.0, 11732.0)
    pool = (10433.0, 11198.0)
    edge = (10433.0, 11145.0)
    policy = HeuristicPolicy(infer_stalls=False)
    obs = scene(at, room="D_Combat02", pools=(pool, edge))
    obs["view"] = {"x": at[0], "y": at[1], "halfWidth": 1000.0, "halfHeight": 660.0}
    assert tuple(policy.act(obs)[:2]) in ((3, 0), (3, DASH))
    assert policy._pools_seen == {99}


@pytest.mark.parametrize("dx, dy, seen", [(-940, 0, False), (940, 0, False), (0, 620, False), (0, 300, True)])
def test_to_the_sides_and_below_a_pool_counts_as_seen_only_as_before(dx, dy, seen):
    policy = HeuristicPolicy(infer_stalls=False)
    obs = scene((10400.0, 11732.0), room="D_Combat02", pools=((10400.0 + dx, 11732.0 + dy),))
    obs["view"] = {"x": 10400.0, "y": 11732.0, "halfWidth": 1000.0, "halfHeight": 640.0}
    policy.act(obs)
    assert bool(policy._pools_seen) is seen


@pytest.mark.parametrize("margin, seen", [(114.0, False), (116.0, True)])
def test_a_spent_pool_near_the_upper_edge_is_known_as_spent_from_the_same_height_on(margin, seen):
    policy = HeuristicPolicy(infer_stalls=False)
    obs = scene((10400.0, 11732.0), room="D_Combat02", pools=((10400.0, 11732.0 - 640.0 + margin),), ready=False)
    obs["view"] = {"x": 10400.0, "y": 11732.0, "halfWidth": 1000.0, "halfHeight": 640.0}
    policy.act(obs)
    assert bool(policy._pools_seen) is bool(policy._pools_spent) is seen


def test_a_pool_left_behind_used_up_is_full_again_after_three_seconds():
    """live133, D_Combat02: he stood poisoned for a second, as the pool out of view was taken for used up."""
    policy, at, off = HeuristicPolicy(infer_stalls=False), (10400.0, 11732.0), (10400.0, 12700.0)
    pool = (10433.0, 11500.0)

    def near(place, seconds, **more):
        obs = scene(place, room="D_Combat02", pools=(pool,), **more)
        policy.act(obs)
        policy._game_now += seconds
        policy._puddles._dosed = policy._game_now
        return bool(policy._pools_near(obs, obs["hero"], place))
    assert not near(at, 1.0, ready=False)
    assert not near(at, 1.0, ready=False)
    assert not near(off, 0.7)  # full or not: he does not see it
    assert near(off, 0.1, ready=False)
    assert not near(at, 0.1, ready=False)  # he sees that it is not
    assert not near(off, 2.0)


def scene(at, *, frames=2, room="D_Mini08", pools=(CURE,), enemies=(), poisoned=True, view=True, ready=True):
    return {"room": {"name": room, "depth": 54, "combat": True}, "hud": {}, "doors": [], "traps": [], "breakables": [],
            "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 200, "maxHp": 200, "castAmmo": 0, "poisoned": poisoned},
            "enemies": list(enemies), "elapsed_frames": frames,
            "interactables": [{"id": 99 + k, "kind": "curePool", "ready": ready, "x": x, "y": y}
                              for k, (x, y) in enumerate(pools)],
            **({"view": {"x": at[0], "y": at[1], "halfWidth": 1066, "halfHeight": 600}} if view else {})}


def sent(policy, *args, **kwargs):
    return tuple(int(part) for part in policy.act(scene(*args, **kwargs))[:2])


def dosed(policy, at):
    """A brute shakes beside him, and the poison starts: he knows of a puddle at `at`."""
    sent(policy, at, enemies=[brute(at[0] + 100, at[1], "EnemyRatThugShake_Loop")], poisoned=False)
    sent(policy, at)
    sent(policy, at)  # whatever he pressed is let go
    assert [zone[0] for zone in policy._puddles.zones()] == [at]


def test_a_stale_emptied_pool_route_replans_when_he_steps_away(geometry):
    # live126 D_Mini07:52 (5764.40): he had walked all of the way and dodged back to 351 units.
    pool, far = (7067.8, 8496.6), (7294.0, 8765.0)
    _, policy = on_map("D_Mini07")
    sent(policy, (7034.0, 8643.0), room="D_Mini07", pools=[pool])
    policy._pool_route = (99, False), [], 1.0, ([], []), True
    sent(policy, far, room="D_Mini07", pools=[pool])
    assert not policy._pools_left and policy._pool_route[1]


def test_a_failed_pool_plan_is_not_replanned_before_its_cooldown(geometry, monkeypatch):
    pool, at = (7067.8, 8496.6), (7734.6, 8643.8)
    grid, policy = on_map("D_Mini07")
    obs = scene(at, room="D_Mini07", pools=[pool])
    policy.act(obs)
    monkeypatch.setattr(grid, "plan", lambda *args, **kwargs: pytest.fail("planned again"))
    policy._pool_route = (99, False), [], policy._game_now, ([], []), False
    assert policy._way_to_pool(obs, at, obs["interactables"][0]) is None


def test_to_a_pool_across_a_pit_he_walks_to_a_takeoff_and_dashes(geometry, monkeypatch):
    grid, policy = on_map("D_Mini08")
    monkeypatch.setattr(grid, "plan", lambda *args, **kwargs: pytest.fail("no walk leads there, and to look takes long"))
    planned, route = [], policy._pit.route
    monkeypatch.setattr(policy._pit, "route", lambda *args: planned.append(1) or route(*args))
    x, y = 7633.0, 8232.0
    for tick in range(15):
        move, button = sent(policy, (x, y))
        assert policy._crossing and policy.reflex_movement
        if button == DASH:
            break
        dx, dy = combat_direction(move - 1)
        x, y = x + 54 * dx, y + 54 * dy
        assert grid.terrain_step_clear((x, y), (x, y + 1))
    assert (move, button) == (7, DASH) and len(planned) <= 2


def test_a_puddle_he_knows_of_elsewhere_does_not_keep_him_from_the_dash(geometry):
    """live126 D_Mini08 (5816.20): with the dash ready he turned back at the edge, for puddles 300 and 500 units off."""
    _, policy = on_map("D_Mini08")
    dosed(policy, (7633.0, 8232.0))
    assert sent(policy, TAKEOFF, frames=40) == (7, DASH)


def test_he_does_not_land_in_a_puddle_he_knows_of(geometry):
    _, policy = on_map("D_Mini08")
    dosed(policy, LANDING)
    assert sent(policy, TAKEOFF, frames=40)[1] != DASH and policy._protective_dash_ready


def test_nor_where_a_blow_strikes_or_a_plate_or_a_lit_pot_waits(geometry):
    _, policy = on_map("D_Mini08")
    rat = 7150.0, 8750.0  # over 450 units from where he takes off
    assert math.dist(rat, TAKEOFF) > 450
    assert sent(policy, TAKEOFF, enemies=[brute(*rat, "EnemyRatThugAttackBite_Start")])[1] != DASH
    assert not policy._pools_left
    assert sent(policy, TAKEOFF, enemies=[brute(*rat)]) == (7, DASH)
    for key, row in (("traps", {"name": "AxeTrapTrigger"}), ("breakables", {"name": "BlastCubeFused", "fusing": True})):
        for ident, at in enumerate((LANDING, (7900.0, 8250.0))):
            policy, obs = on_map("D_Mini08")[1], scene(TAKEOFF)
            obs[key] = [{"id": 7, "x": at[0], "y": at[1], **row}]
            assert (int(policy.act(obs)[1]) == DASH) is bool(ident)


def test_on_the_way_to_the_takeoff_he_steps_into_nothing_drawn(geometry):
    from agent.policy.heuristic import _RangedZone

    _, policy = on_map("D_Mini08")
    at, obs = (7633.0, 8232.0), scene((7633.0, 8232.0))
    ahead, behind = (_RangedZone((at[0] + off, at[1]), 100.0) for off in (-140.0, 140.0))
    assert policy._pit_step_clear(obs, at, (5, 0), [behind]) and not policy._pit_step_clear(obs, at, (5, 0), [ahead])


def test_he_waits_at_the_edge_for_the_dash(geometry):
    _, policy = on_map("D_Mini08")
    sent(policy, TAKEOFF, poisoned=False)
    policy._dash_wait, policy._dash_at = 5, policy._game_now
    assert sent(policy, TAKEOFF)[1] != DASH and policy._pool_step is None and not policy._crossing


def test_without_the_picture_he_learns_of_no_pool_and_does_not_dash(geometry):
    _, policy = on_map("D_Mini08")
    assert sent(policy, TAKEOFF, view=False)[1] != DASH and not policy._pools_seen
    assert sent(policy, (7600.0, 8250.0))[1] != DASH and policy._pools_seen
    sent(policy, TAKEOFF, view=False, ready=False)
    assert not policy._pools_spent and policy._pool_step is None  # as he last saw it, and no dash blind
    assert sent(policy, TAKEOFF) == (7, DASH)


def test_a_dash_over_the_pit_that_a_later_guard_takes_back_is_no_walk_into_it(geometry, monkeypatch):
    _, policy = on_map("D_Mini08")
    monkeypatch.setattr(policy, "_cast_on_approach", lambda move, button, aim: (move, 0, aim))
    assert sent(policy, TAKEOFF) == (0, 0)


def test_no_sidestep_turns_the_dash_over_the_pit(geometry):
    from agent.policy.unstick import UnstickPolicy

    _, policy = on_map("D_Mini08")
    terrain_view = policy._combat_approach.terrain_view
    wrapped = UnstickPolicy(policy)
    policy._combat_approach.terrain_view = terrain_view
    wrapped._escape, wrapped._escape_move = 3, 1
    assert sent(wrapped, TAKEOFF) == (7, DASH)


def test_a_takeoff_he_cannot_get_to_gives_way_to_another_pool(geometry, monkeypatch):
    _, policy = on_map("D_Mini08")
    own = 7950.0, 8250.0  # farther off, on his own bank
    at = 7437.5, 8362.5
    monkeypatch.setattr(policy, "_step_to_pool", lambda *args: 0)
    for tick in range(20):
        sent(policy, at, pools=[CURE, own])
    assert 99 in policy._pools_left and policy._pool_try[0] == 100


@pytest.mark.parametrize("puddle", [None, (7900.0, 8300.0), (7600.0, 8330.0)])
def test_from_the_pools_bank_he_casts_over_the_pit_with_a_puddle_about(geometry, puddle):
    """The step of the cast leads into the pit; refused, it took the cast with it (second review of 324)."""
    _, policy = on_map("D_Mini08")
    casts = 0
    for tick in range(12):
        obs = scene((7243.0, 8536.0), pools=(), poisoned=False, enemies=[brute(7500.0, 8290.0, los=True, hpFrac=0.5, angle=180)])
        obs["hud"], obs["hero"]["castAmmo"] = {"hp": 200, "maxHp": 300, "castAmmo": 1}, 1
        if tick:
            policy._puddles._marks = [(puddle, 99.0)] if puddle else []
        move, button = (int(part) for part in policy.act(obs)[:2])
        casts += button == CAST
        assert not (puddle and tick) or move == 0
    assert casts >= 4


@pytest.mark.parametrize("age, at, goes", [
    (0.9, LANDING, False),  # it comes down before he can walk on
    (0.9, (7900.0, 8250.0), True),
    (0.9, TAKEOFF, True),  # where he stands: away with him
])
def test_he_does_not_dash_over_the_pit_under_a_pests_bomb(geometry, age, at, goes):
    from agent.policy.pest_bombs import MARKER

    _, policy = on_map("D_Mini08")
    pest = {"id": 5, "name": "ThiefImpulseMineLayer", "x": 7000.0, "y": 8700.0, "los": True, "hpFrac": 1.0, "angle": 0}
    obs = scene(TAKEOFF, enemies=[pest])
    obs["groundWarnings"] = [{"kind": MARKER, "id": 8, "x": at[0], "y": at[1], "age": age}]
    assert (tuple(int(part) for part in policy.act(obs)[:2]) == (7, DASH)) is goes


def test_nor_into_a_snakestones_beams(geometry, monkeypatch):
    _, policy = on_map("D_Mini08")
    monkeypatch.setattr(policy._fans, "burns", lambda now, way, *_: int(way(0.5)[1] > TAKEOFF[1] + 200))
    assert sent(policy, TAKEOFF)[1] != DASH and not policy._crossing


def test_a_dash_over_the_pit_held_back_is_not_counted(geometry, monkeypatch):
    _, policy = on_map("D_Mini08")
    foe = brute(7150.0, 8750.0)
    sent(policy, TAKEOFF, pools=(), poisoned=False, enemies=[foe])
    monkeypatch.setattr(policy, "_fire_beyond_pit", lambda *args: True)
    for _ in range(12):
        assert sent(policy, TAKEOFF, pools=(), poisoned=False, enemies=[foe], frames=40)[1] != DASH
    assert policy._pit_steps <= 2  # the one made and the one just meant


@pytest.mark.parametrize("pictured", [True, False])
def test_before_the_first_picture_no_launch_counts(pictured):
    policy = HeuristicPolicy()
    obs = {"room": {"name": "D_Combat02", "depth": 50, "combat": True}, "hud": True, "elapsed_frames": 2,
           "hero": {"x": 0.0, "y": 0.0, "angle": 0, "hp": 100, "maxHp": 100}, "enemies": [brute(firedAgo=0.05)],
           "doors": [], "traps": [], "breakables": []}
    if pictured:
        obs["view"] = {"x": 0, "y": 0, "halfWidth": 1066, "halfHeight": 600}
    policy.act(obs)
    assert bool(policy._puddles._shaken) is pictured
