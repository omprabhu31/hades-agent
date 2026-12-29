"""The poison puddles of the Styx's rat brutes (handoff 279)."""
import math
from pathlib import Path

import pytest

from agent.env.actions import ATTACK, DASH
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy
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
    assert math.dist(acts[-1][1], pool) < 200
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


def test_a_stale_emptied_pool_route_replans_when_he_steps_away(geometry, monkeypatch):
    # live126 D_Mini07:52 (5764.40): after walking near pool 545469 (emptying the cached waypoints)
    # and dodging back to 351 units, the cached route returned None and rested the pool for 1 s.
    from agent.env.navigation import planner

    pool = (7067.8, 8496.6)
    grid = planner.load("D_Mini07")
    policy = HeuristicPolicy(infer_stalls=False)
    monkeypatch.setattr(Puddles, "observe", lambda self, *args: None)
    monkeypatch.setattr(policy._combat_approach, "terrain_view", lambda obs: (("D_Mini07", 52), grid, (True, None)))

    def view_at(at, now):
        return {"room": {"name": "D_Mini07", "depth": 52, "combat": True}, "hud": {}, "enemies": [], "traps": [],
                "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 200, "maxHp": 200, "poisoned": True},
                "interactables": [{"id": 99, "kind": "curePool", "ready": True, "x": pool[0], "y": pool[1]}],
                "doors": [], "elapsed_frames": 2,
                "view": {"x": at[0], "y": at[1], "halfWidth": 1366, "halfHeight": 900}, "camera": {"time": now}}

    near_obs = view_at((7034.0, 8643.0), 1.0)
    policy.act(near_obs)
    policy._pool_route = (99, [], policy._game_now, ([], []), True)
    far_obs = view_at((7294.0, 8765.0), 1.2)
    policy._pools_left = {}
    policy.act(far_obs)
    assert not policy._pools_left
    assert policy._way_to_pool(far_obs, (7294.0, 8765.0), far_obs["interactables"][0]) is not None


def test_a_failed_pool_plan_is_not_replanned_before_its_cooldown(geometry, monkeypatch):
    from agent.env.navigation import planner

    pool = (7067.8, 8496.6)
    grid = planner.load("D_Mini07")
    policy = HeuristicPolicy(infer_stalls=False)
    monkeypatch.setattr(Puddles, "observe", lambda self, *args: None)
    monkeypatch.setattr(policy._combat_approach, "terrain_view", lambda obs: (("D_Mini07", 52), grid, (True, None)))
    obs = {"room": {"name": "D_Mini07", "depth": 52, "combat": True}, "hud": {}, "enemies": [], "traps": [],
           "hero": {"x": 7734.6, "y": 8643.8, "angle": 0, "hp": 200, "maxHp": 200, "poisoned": True},
           "interactables": [{"id": 99, "kind": "curePool", "ready": True, "x": pool[0], "y": pool[1]}],
           "doors": [], "elapsed_frames": 2,
           "view": {"x": 7734.6, "y": 8643.8, "halfWidth": 1366, "halfHeight": 900}, "camera": {"time": 1.0}}
    policy.act(obs)
    calls = 0
    orig_plan = grid.plan

    def counted_plan(*args, **kwargs):
        nonlocal calls
        calls += 1
        return orig_plan(*args, **kwargs)

    monkeypatch.setattr(grid, "plan", counted_plan)
    policy._pool_route = (99, [], 1.0, ([], []), False)
    policy._game_now = 1.2
    assert policy._way_to_pool(obs, (7734.6, 8643.8), obs["interactables"][0]) is None
    assert calls == 0


def _dmini08_obs(at, enemies=(), *, now=0.2, pool=(6975.3, 8523.9), poisoned=True, use_prompt=False):
    return {
        "room": {"name": "D_Mini08", "depth": 54, "combat": True, "biome": "Styx"},
        "screen": "InGameUI", "hud": True,
        "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 200, "maxHp": 200,
                 "castAmmo": 0, "traits": [], "poisoned": poisoned},
        "enemies": list(enemies),
        "interactables": [{"id": 99, "kind": "curePool", "ready": True,
                           "x": pool[0], "y": pool[1], "usePrompt": use_prompt}],
        "doors": [], "traps": [], "breakables": [], "elapsed_frames": 2,
        "view": {"x": at[0], "y": at[1], "halfWidth": 1066, "halfHeight": 600},
        "camera": {"time": now},
    }


def test_a_cure_pool_across_a_pit_walks_without_calling_grid_plan_and_caches(geometry, monkeypatch):
    from agent.macro import planner

    grid = planner.load("D_Mini08")
    policy = HeuristicPolicy(infer_stalls=False)
    monkeypatch.setattr(Puddles, "observe", lambda self, *args: None)
    monkeypatch.setattr(policy._combat_approach, "terrain_view", lambda obs: (("D_Mini08", 54), grid, (True, None)))
    monkeypatch.setattr(grid, "plan", lambda *a, **kw: pytest.fail("grid.plan must not run for cross-bank pool"))
    policy._frame_room = ("D_Mini08", 54)
    policy._puddles._visit = ("D_Mini08", 54)
    policy._puddles._dosed = 0.0
    policy._pools_seen = {99}
    obs = _dmini08_obs((7633.0, 8232.0), now=0.2)
    move, button, _ = map(int, policy.act(obs))
    assert move > 0 and button == 0
    assert not policy._pools_left
    assert policy._pool_pit_route is not None and policy._pool_pit_route[4] is True
    assert policy._crossing is True
    # Subsequent call reuses cached waypoints without calling PitCrossing.route again.
    monkeypatch.setattr(policy._pit, "route", lambda *a, **kw: pytest.fail("PitCrossing.route must be cached"))
    move2, button2, _ = map(int, policy.act(_dmini08_obs((7600.0, 8250.0), now=0.3)))
    assert move2 > 0 and button2 == 0


def test_a_pit_crossing_dash_fires_when_safe_and_waits_on_windup(geometry, monkeypatch):
    from agent.macro import planner

    grid = planner.load("D_Mini08")
    policy = HeuristicPolicy(infer_stalls=False)
    monkeypatch.setattr(Puddles, "observe", lambda self, *args: None)
    monkeypatch.setattr(policy._combat_approach, "terrain_view", lambda obs: (("D_Mini08", 54), grid, (True, None)))
    policy._frame_room = ("D_Mini08", 54)
    policy._puddles._visit = ("D_Mini08", 54)
    policy._puddles._dosed = 0.0
    policy._pools_seen = {99}
    # No windup: dashes straight down across the pit.
    act_clear = tuple(map(int, policy.act(_dmini08_obs((7337.5, 8337.5), now=0.2))[:2]))
    assert act_clear == (7, DASH) and policy._crossing is True
    # Visible bite windup 200 units away: does not spend dash and does not rest the pool.
    rat = {"id": 1, "name": "RatThug", "x": 7537.5, "y": 8337.5, "los": True, "hpFrac": 1.0,
           "angle": 180, "windup": {"name": "EnemyRatThugAttackBite_Start", "age": 0.1}}
    policy._pool_pit_route = None
    act_busy = tuple(map(int, policy.act(_dmini08_obs((7337.5, 8337.5), [rat], now=0.3))[:2]))
    assert act_busy[1] != DASH
    assert not policy._pools_left


def test_a_cure_pool_not_worth_the_walk_is_skipped_unless_at_prompt():
    policy = HeuristicPolicy(infer_stalls=False)
    policy._pools_seen = {99}
    policy._game_now = 10.0
    policy._puddles._dosed = 2.6  # 0.6 s of poison left (ends at 10.6 s)
    far = {"id": 99, "kind": "curePool", "ready": True, "x": 600.0, "y": 0.0, "usePrompt": False}
    near_prompt = {"id": 99, "kind": "curePool", "ready": True, "x": 150.0, "y": 0.0, "usePrompt": True}
    assert policy._pools_near({"interactables": [far]}, {"poisoned": True}, (0.0, 0.0)) == []
    assert len(policy._pools_near({"interactables": [near_prompt]}, {"poisoned": True}, (0.0, 0.0))) == 1


def test_pit_crossing_caches_unbanked_cells(geometry, monkeypatch):
    from agent.macro import planner, styx
    from agent.policy import pits

    grid = planner.load("D_Mini08")
    crossing = pits.PitCrossing()
    calls = 0
    orig = styx.reachable_cells

    def counted(*args, **kwargs):
        nonlocal calls
        calls += 1
        return orig(*args, **kwargs)

    monkeypatch.setattr(styx, "reachable_cells", counted)
    assert crossing.banks(grid, (1000.0, 1000.0)) == [None]
    first = calls
    assert crossing.banks(grid, (1000.0, 1000.0)) == [None]
    assert calls == first
