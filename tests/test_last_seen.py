"""Handoff 234: enemies out of the picture are where the hero last saw them."""
import copy
import math
import random
from types import SimpleNamespace

import pytest

from agent.env.actions import CAST, IDLE
from agent.env.camera_view import CueView, out_of_picture
from agent.env.last_seen import LastSeen, SEARCH_NAME
from agent.env.navigation import CombatApproach, Navigator
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _RangedZone
from last_seen_world import HALF, World, enemy, room_grid

CHANNEL = [(1500, 0, 1650, 2000)]
TOO_WIDE = [(1200, 0, 2200, 2000)]


def seen(view, enemies, hero=(0, 0), *, elapsed=0.1, camera=True, depth=1, combat=True, spawns=()):
    obs = {"room": {"name": "A_Test", "depth": depth, "combat": combat}, "hero": {"x": hero[0], "y": hero[1]},
           "enemies": enemies, "spawns": list(spawns)}
    if camera:
        obs["view"] = {"x": hero[0], "y": hero[1], "halfWidth": HALF[0], "halfHeight": HALF[1]}
    return view.apply(obs, elapsed)["enemies"]


def names(rows):
    return [row["name"] for row in rows]


def world(monkeypatch, room, wide, high, hero, enemies, *, lava=(), walls=(), mapped=True):
    grid = room_grid(room, wide, high, lava=lava, walls=walls)
    monkeypatch.setattr(planner, "load", lambda name: grid if mapped else None)
    return World(room, hero, enemies, grid)


def walk(place, until, limit):
    for _ in range(limit):
        place.step()
        if until(place):
            return True
    return False


def in_picture(place):
    return any(place.shown(row) for row in place.enemies)


# The rows


def test_an_enemy_that_leaves_the_picture_keeps_its_last_place_and_health():
    view = LastSeen()
    row = enemy(1, 1200, 0, hpFrac=0.6, windup={"name": "X", "ago": 0.1}, firedAgo=0.2)
    assert seen(view, [row])[0] is row
    gone = enemy(1, 1900, 700, hpFrac=0.2, armorFrac=0.5, windup={"name": "Y", "ago": 0.0})
    (kept,) = seen(view, [gone])
    assert (kept["x"], kept["y"], kept["hpFrac"], kept["lastSeen"], kept["los"]) == (1200, 0, 0.6, True, False)
    assert not {"angle", "windup", "firedAgo", "armorFrac"} & set(kept)
    assert view.lost == {1}
    assert seen(view, [enemy(1, 1000, 0)]) == [enemy(1, 1000, 0)] and not view.lost


def test_nothing_changes_while_all_are_in_the_picture_or_the_bridge_has_sent_none():
    view, obs = LastSeen(), {"room": {"name": "A_Test", "depth": 1, "combat": True}, "hero": {"x": 0, "y": 0},
                             "enemies": [enemy(1, 5000, 0)]}
    for _ in range(100):
        assert view.apply(obs, 0.1) is obs
    near = {**obs, "enemies": [enemy(1, 1200, 0)], "view": {"x": 0, "y": 0, "halfWidth": 1066, "halfHeight": 600}}
    assert view.apply(near, 0.1) is near


def test_an_enemy_never_seen_has_no_row_beside_one_in_the_picture():
    view = LastSeen()
    assert [row["id"] for row in seen(view, [enemy(1, 300, 0), enemy(2, 3000, 0)])] == [1]


def test_a_place_in_the_picture_with_nobody_there_is_forgotten():
    view = LastSeen()
    seen(view, [enemy(1, 1200, 0), enemy(2, 0, 100)])
    away = [enemy(1, 2500, 0), enemy(2, 0, 100)]
    assert [row["id"] for row in seen(view, away)] == [2, 1]
    assert [row["id"] for row in seen(view, away, hero=(200, 0))] == [2]
    assert view.lost == {1}  # not dead as far as he can tell


def test_the_edge_of_the_picture_does_not_make_a_target_flicker():
    view, ids = LastSeen(), set()
    for step in range(60):
        rows = seen(view, [enemy(1, 1231 + 25 * math.sin(step), 0)])
        ids.add(tuple(row["id"] for row in rows))
        assert abs(rows[0]["x"] - 1231) <= 26
    assert ids == {(1,)}


def test_only_a_death_in_the_picture_is_known():
    view = LastSeen()
    seen(view, [enemy(1, 1200, 0), enemy(2, 300, 0)])
    assert [row["id"] for row in seen(view, [enemy(1, 1200, 0)])] == [1]  # 2 fell before his eyes
    seen(view, [enemy(1, 2000, 0)])
    assert [row["id"] for row in seen(view, [])] == [1]  # 1 may still be there


def test_a_boss_keeps_its_bar_and_dies_with_it_beside_another():
    view = LastSeen()
    seen(view, [enemy(1, 1200, 0, "Harpy", boss=True)])
    (row,) = seen(view, [enemy(1, 2000, 0, "Harpy", boss=True, hpFrac=0.4)])
    assert (row["x"], row["hpFrac"]) == (1200, 0.4)
    (row,) = seen(view, [])  # the fight goes on, so a lone one has only turned unseen
    assert (row["x"], row["hpFrac"]) == (1200, 0.4) and view.lost == {1}
    seen(view, [], hero=(400, 0))  # his place is empty
    assert view.lost == {1}
    other = enemy(2, 500, 0, "Theseus", boss=True)
    assert names(seen(view, [other])) == ["Theseus"] and not view.lost


@pytest.mark.parametrize("boss, spawns", [(True, ()), (True, [{"x": 0, "y": 0}]), (False, ())])
def test_a_boss_who_turns_unseen_is_looked_for_at_once(boss, spawns):
    view = LastSeen()
    seen(view, [enemy(1, 300, 0, "Hades", boss=boss)])
    rows = seen(view, [], spawns=spawns)
    assert names(rows) == ([SEARCH_NAME] if boss else []) and view.lost == ({1} if boss else set())


def test_he_does_not_stand_when_the_boss_is_unseen_in_a_room_he_sees_all_of(monkeypatch):
    place = world(monkeypatch, "D_Boss01", 1800, 1000, (900, 500), [enemy(1, 1200, 500, "Hades", boss=True)])
    monkeypatch.setattr(place, "shown", lambda row: True)
    observe = place.observation
    monkeypatch.setattr(place, "observation", lambda: {
        **observe(), "view": {"x": 900, "y": 500, "halfWidth": HALF[0], "halfHeight": HALF[1]}})
    place.step()
    place.enemies.clear()
    place.trail.clear()
    place.trail.append(place.hero)
    for _ in range(300):
        place.step()
    assert place.longest_stand() <= 10


def test_an_enemy_drawn_while_the_camera_moves_counts_as_seen():
    """The camera is held at the room's edge: the last picture still shows her."""
    row = enemy(1, -700, 0)
    obs = {"room": {"name": "A_Test", "depth": 1, "combat": True}, "hero": {"x": 200, "y": 0}, "enemies": [row]}
    view, cues = LastSeen(), CueView()
    for reader in (view, cues):
        reader.apply({**obs, "view": {"x": 0, "y": 0, "halfWidth": HALF[0], "halfHeight": HALF[1]}}, 0.1)
    for hero, x, drawn in ((900, -700, True), (900, 2000, True), (900, 2500, False), (900, -1500, False)):
        moved = {**obs, "hero": {"x": hero, "y": 0}, "enemies": [enemy(1, x, 0)]}
        assert (view.apply(moved, 0.1) is moved) == drawn, x
        cues.apply(moved, 0.1)
        assert cues.off_screen(1) != drawn, x


def test_an_id_used_again_out_of_the_picture_says_nothing_until_it_is_seen():
    view = LastSeen()
    seen(view, [enemy(1, 1200, 0, "LightRanged")])
    (row,) = seen(view, [enemy(1, -3000, 0, "HeavyMelee")])
    assert (row["name"], row["x"]) == ("LightRanged", 1200)
    (row,) = seen(view, [enemy(1, -900, 0, "HeavyMelee")])
    assert (row["name"], row["x"]) == ("HeavyMelee", -900)
    assert not view.lost


def test_a_fall_and_a_step_out_at_the_very_edge_look_the_same():
    one, two = LastSeen(), LastSeen()
    for view, then in ((one, []), (two, [enemy(1, 1300, 0)])):
        seen(view, [enemy(1, 1200, 0)])
        assert seen(view, then)[0]["x"] == 1200 and view.lost == {1}


@pytest.mark.parametrize("change", [{"depth": 2}, {"combat": False}])
def test_a_new_room_or_the_end_of_the_fight_forgets_them(change):
    view = LastSeen()
    seen(view, [enemy(1, 1200, 0)])
    assert names(seen(view, [enemy(1, 2000, 0)])) == ["PunchingBagUnit"]
    seen(view, [], **change)
    assert not view.lost and not view._known


def test_while_the_camera_moves_a_lost_enemy_does_not_show_its_place():
    view = LastSeen()
    seen(view, [enemy(1, 1200, 0)])
    assert seen(view, [enemy(1, 2500, 0)], camera=False)[0]["x"] == 1200
    assert seen(view, [enemy(1, 700, 0)], camera=False)[0]["x"] == 700


# The search


def test_he_waits_for_the_next_wave_but_not_for_one_who_got_away():
    view = LastSeen()
    seen(view, [enemy(1, 300, 0)])
    waits = [names(seen(view, [])) for _ in range(17)]
    assert waits[0] == waits[13] == [] and waits[-1] == [SEARCH_NAME]
    view = LastSeen()
    seen(view, [enemy(1, 1200, 0)])
    seen(view, [enemy(1, 2500, 0)])
    assert names(seen(view, [enemy(1, 2500, 0)], hero=(300, 0))) == [SEARCH_NAME]
    assert not seen(view, [enemy(1, 2500, 0)], hero=(300, 0), spawns=[{"id": 5, "x": 0, "y": 0}])


def test_a_part_he_does_not_get_to_is_left_for_others():
    view, places, now = LastSeen(), [], 0.0
    while now < 120:
        rows = seen(view, [])
        now += 0.1
        if rows and (not places or places[-1][1:] != (rows[0]["x"], rows[0]["y"])):
            places.append((now, rows[0]["x"], rows[0]["y"]))
    # He never moves here: no part may hold him for good, nor the next be the same.
    assert len({place[1:] for place in places}) >= 6
    assert max(b[0] - a[0] for a, b in zip(places, places[1:])) <= 20


@pytest.mark.parametrize("room,wide,high,hero,target,lava,walls", [
    ("A_Test", 5000, 2000, (300, 1000), (4700, 1000), (), ()),
    ("A_Test", 2000, 5000, (1000, 300), (1000, 4700), (), ()),
    ("A_Test", 5000, 2400, (300, 2000), (4700, 2000), (), [(2000, 700, 2100, 2400)]),
    ("B_Test", 5000, 2000, (300, 1000), (4700, 1000), CHANNEL, ()),
    ("B_Test", 6000, 2000, (300, 1000), (5700, 1000), [*CHANNEL, (3300, 0, 3450, 2000)], ()),
], ids=["wide", "tall", "round a wall", "over lava", "over two channels"])
def test_he_finds_an_enemy_he_has_never_seen(monkeypatch, room, wide, high, hero, target, lava, walls):
    place = world(monkeypatch, room, wide, high, hero, [enemy(1, *target)], lava=lava, walls=walls)
    assert walk(place, in_picture, 300)
    assert place.in_lava == 0 and place.longest_stand() <= 20


def test_he_finds_one_without_a_map(monkeypatch):
    place = world(monkeypatch, "A_Test", 3500, 1600, (300, 800), [enemy(1, 3300, 800)], mapped=False)
    assert walk(place, in_picture, 900)


def test_with_nobody_to_find_he_keeps_moving_on(monkeypatch):
    place = world(monkeypatch, "B_Test", 6000, 2000, (300, 1000), [], lava=TOO_WIDE)
    walk(place, lambda _: False, 500)
    assert place.longest_stand() <= 20 and place.in_lava == 0


def test_he_walks_to_the_last_place_and_then_searches_from_there(monkeypatch):
    place = world(monkeypatch, "A_Test", 5000, 2000, (2400, 1000), [enemy(1, 3400, 1000)])
    place.step()
    place.enemies[0].update(x=4800)
    place.step()
    assert place.actions[-1][0] == 1  # east, where it went
    assert walk(place, in_picture, 60)


def test_a_spawner_over_the_lava_is_still_gone_for(monkeypatch):
    place = world(monkeypatch, "B_Test", 6000, 2000, (2600, 1000), [enemy(7, 3400, 1000, "LightSpawner")],
                  lava=CHANNEL)
    place.step()
    place.hero = 300, 1000  # a wave throws him back
    place.step()
    assert place.policy.base._spawner_pursuit[1:] == (7, "LightSpawner")
    assert walk(place, in_picture, 120) and place.in_lava == 0


def test_a_known_place_out_of_reach_does_not_hold_him_for_good(monkeypatch):
    place = world(monkeypatch, "B_Test", 6000, 2000, (2600, 1000), [enemy(7, 3400, 1000, "LightSpawner")],
                  lava=TOO_WIDE)
    place.step()
    place.hero = 300, 1000
    known = []
    walk(place, lambda at: known.extend(names(at.policy.base.known_enemies)), 700)
    assert SEARCH_NAME in known
    assert "LightSpawner" in known[known.index(SEARCH_NAME):]  # it does not move: he tries it again


def test_keeping_away_on_purpose_is_no_failure_to_get_there_but_not_for_ever():
    def given_up(limit):
        view = LastSeen()
        seen(view, [enemy(7, 500, 0)])
        for tenth in range(1, 1000):
            if names(seen(view, [enemy(7, 500, 0)], (-2000, 0))) == [SEARCH_NAME]:
                return tenth / 10
            view.wait(limit)
    assert given_up(0) == pytest.approx(18, abs=0.5)
    assert given_up(45) == pytest.approx(45 + 18, abs=0.5)


def test_a_search_spends_none_of_the_enemies_route_searches(monkeypatch):
    place = world(monkeypatch, "B_Test", 5000, 2000, (300, 1000), [enemy(1, 4700, 1000)], lava=CHANNEL)
    place.step()
    own = place.policy.base._combat_approach
    own._island_search_slices = 7
    assert walk(place, lambda at: at.policy.base._search_goal is not None, 40)
    assert place.policy.base._combat_approach is not own
    assert walk(place, in_picture, 300)
    place.step()
    assert place.policy.base._combat_approach is own and own._island_search_slices == 7


# What he can not see changes nothing


def scramble(rnd, place, rows):
    """The same picture with other enemies out of it."""
    around = (*place.hero, *HALF)
    kept = [row for row in rows if not out_of_picture(around, row)]
    for row in rows:
        if out_of_picture(around, row) and rnd.random() < 0.7:
            while True:
                other = {**row, "x": rnd.uniform(0, 6000), "y": rnd.uniform(0, 3000), "hpFrac": 0.1, "angle": 200.0,
                         "los": rnd.random() < 0.5}
                if out_of_picture(around, other):
                    break
            if rnd.random() < 0.5:
                other["windup"] = {"name": "EnemyAttackCharge", "ago": 0.1}
            kept.append(other)
    if rnd.random() < 0.5:
        kept.append(enemy(500, place.hero[0] + 2500, 100, "HeavyRanged"))
    return kept


@pytest.mark.parametrize("seed", range(10))
def test_the_truth_out_of_the_picture_changes_no_decision(monkeypatch, seed):
    rnd = random.Random(seed)
    room, lava = (("A_Test", ()), ("B_Test", CHANNEL))[seed % 2]
    kinds = ["PunchingBagUnit", "LightRanged", "LightSpawner", "HeavyRanged", "BloodlessGrenadier", "CrusherUnit"]
    place = world(monkeypatch, room, 6000, 3000, (1000, 1500), [
        enemy(i, rnd.uniform(100, 3500), rnd.uniform(100, 2900), rnd.choice(kinds)) for i in range(1, 6)], lava=lava)
    twin, hidden = HeuristicPolicy(), 0
    twin.reset()
    twin.configure_bank_pulses(place.policy.base._full_bank_guard)
    first = place.policy.base
    act = first.act

    def both(obs):
        nonlocal hidden
        other = copy.deepcopy(obs)
        other["enemies"] = scramble(rnd, place, other["enemies"])
        hidden += other["enemies"] != obs["enemies"]
        one, two = act(obs), twin.act(other)
        assert list(one) == list(two)
        assert first.known_enemies == twin.known_enemies
        return one

    first.act = both
    note, note_button = first.note_applied_movement, first.note_applied_button
    first.note_applied_movement = lambda move: (note(move), twin.note_applied_movement(move))
    first.note_applied_button = lambda button: (note_button(button), twin.note_applied_button(button))
    for _ in range(150):
        for row in place.enemies:
            row["x"] += rnd.uniform(-60, 60)
            row["y"] += rnd.uniform(-60, 60)
        place.step()
    assert hidden > 50


# Those who read the rows


def test_nothing_is_thrown_at_a_place_he_only_remembers(monkeypatch):
    """The camera stands off to one side, so the place is in range of a cast but not in the picture."""
    monkeypatch.setattr(planner, "load", lambda name: None)
    policy = HeuristicPolicy()
    policy.reset()

    def act(camera, x):
        return policy.act({
            "room": {"name": "A_Test", "depth": 1, "combat": True}, "elapsed_frames": 2, "traps": [], "breakables": [],
            "hero": {"x": 0, "y": 0, "angle": 0.0, "hp": 50, "maxHp": 50, "castAmmo": 1, "weapon": "SwordWeapon"},
            "enemies": [enemy(1, x, 0, "HeavyRanged")],
            "view": {"x": camera, "y": 0, "halfWidth": 1066, "halfHeight": 600}})

    assert act(0, 500)[1] == CAST
    for _ in range(12):
        assert act(-900, 900)[1] == IDLE
        assert policy.known_enemies[0]["x"] == 500


def test_a_bomber_that_is_not_where_he_last_saw_it_has_not_died():
    policy = HeuristicPolicy()
    policy.reset()
    policy._observe_frame({"room": {"name": "B_Combat01", "depth": 1}, "elapsed_frames": 2})
    policy._cue_view.lost = {3}
    assert policy._cue_view.lost_sight(3) and policy._cue_view.off_screen(3)
    policy._death_lob_sources = {3: ((100, 0), 200, 1.0, False), 4: ((100, 0), 200, 1.0, False)}
    policy._asphodel_threats((0, 0), {"room": {"name": "B_Combat01"}, "hero": {"x": 0, "y": 0}, "enemies": [],
                                      "view": {"x": 0, "y": 0, "halfWidth": 1066, "halfHeight": 600}}, [])
    assert len(policy._asphodel_blasts) == 1  # only 4 fell


def test_the_navigator_takes_an_enemy_he_has_not_seen_for_none(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda name: None)
    obs = {"room": {"name": "A_Test", "depth": 1, "combat": True}, "hero": {"x": 0, "y": 0, "hp": 50},
           "enemies": [enemy(1, 4000, 0)], "spawns": [{"id": 9, "x": 60, "y": 0}], "traps": [], "breakables": []}
    unseen = Navigator(graphs={}).adjust([1, IDLE, 0], obs, frame=1, known_enemies=[])
    none = Navigator(graphs={}).adjust([1, IDLE, 0], {**obs, "enemies": []}, frame=1)
    before = Navigator(graphs={}).adjust([1, IDLE, 0], obs, frame=1)
    assert list(unseen) == list(none) != list(before)


def test_a_retry_in_the_same_room_keeps_what_he_knows_and_a_new_run_does_not():
    policy = HeuristicPolicy()
    policy.reset()
    view = policy._last_seen
    policy.retry_room()
    assert policy._last_seen is view
    policy.reset()
    assert policy._last_seen is not view


# The second review


@pytest.mark.parametrize("pause", [{"screens": ["BoonMenu"]}, {"loading": True}, {"screen": "PauseScreen"}])
def test_the_clocks_stand_under_a_screen_and_a_missing_row_says_nothing_there(pause):
    view = LastSeen()
    obs = {"room": {"name": "A_Test", "depth": 1, "combat": True}, "hero": {"x": 0, "y": 0},
           "enemies": [enemy(1, 1200, 0), enemy(2, 300, 0)],
           "view": {"x": 0, "y": 0, "halfWidth": HALF[0], "halfHeight": HALF[1]}}
    view.apply(obs, 0.1)
    away = {**obs, "enemies": [enemy(1, 2500, 0), enemy(2, 300, 0)]}
    view.apply(away, 0.1)
    now = view._now
    for _ in range(100):
        rows = view.apply({**away, **pause}, 1.0)["enemies"]
        assert [(row["id"], row["x"]) for row in rows] == [(2, 300), (1, 1200)]  # nor does it show the true place
        view.apply({**away, "enemies": [], **pause}, 1.0)
    assert view._now == now and set(view._known) == {1, 2} and view.lost == {1}


@pytest.mark.parametrize("room", [{"combat": False}, {"combat": None}, {}])
def test_without_a_fight_nothing_is_remembered_and_nobody_looked_for(room):
    view = LastSeen()
    seen(view, [enemy(1, 1200, 0)])
    seen(view, [enemy(1, 2500, 0)])
    obs = {"room": {"name": "A_Test", "depth": 1, **room}, "hero": {"x": 0, "y": 0}, "enemies": [],
           "view": {"x": 0, "y": 0, "halfWidth": HALF[0], "halfHeight": HALF[1]}}
    for _ in range(50):
        assert view.apply(obs, 0.1) is obs
    assert not view.lost and not view._known and view.goal is None


@pytest.mark.parametrize("target", [(4700, 1000), (300, 1000)])
def test_he_finds_one_without_a_map_when_the_camera_stops_at_the_rooms_edge(monkeypatch, target):
    """He stands off the picture's middle: there is no room beyond that side."""
    hero = (5000 - target[0], 1000)
    place = world(monkeypatch, "A_Test", 5000, 2000, hero, [enemy(1, *target)], mapped=False)
    observe = place.observation

    def camera():
        return min(max(place.hero[0], HALF[0] - 100), 5100 - HALF[0]), min(max(place.hero[1], 500), 1500)

    def observation():
        x, y = camera()
        return {**observe(), "view": {"x": x, "y": y, "halfWidth": HALF[0], "halfHeight": HALF[1]}}

    monkeypatch.setattr(place, "observation", observation)
    assert walk(place, lambda _: abs(camera()[0] - target[0]) <= HALF[0], 600)


SEARCH = {"id": -234, "name": SEARCH_NAME, "x": 700, "y": 0, "hpFrac": 1.0, "los": False, "lastSeen": True}


def searching(player, row=SEARCH):
    """The policy decides on that one row, whatever the bridge sends."""
    player._last_seen.apply = lambda obs, *_: {**obs, "enemies": [dict(row)]}
    return player


def fight(room="A_Test", **hero):
    return {"room": {"name": room, "depth": 5, "combat": True}, "elapsed_frames": 2, "enemies": [],
            "hero": {"x": 0, "y": 0, "angle": 180.0, "hp": 50, "maxHp": 50, "castAmmo": 1, "weapon": "SwordWeapon",
                     **hero}}


def test_a_search_place_is_no_enemy_to_a_dodge_or_the_way_out_of_lava(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda room: None)
    player, sources, shot_at = searching(HeuristicPolicy()), [], []
    evade, attack = player._evade_ranged, player._ranged_attack

    def spy(*args, **more):
        sources.append(more.get("source"))
        return evade(*args, **more)

    monkeypatch.setattr(player, "_evade_ranged", spy)
    monkeypatch.setattr(player, "_ranged_attack", lambda targets, *rest: (shot_at.append(targets), attack(targets, *rest))[1])
    zone = _RangedZone((0.0, 0.0), 200.0)
    monkeypatch.setattr(player, "_ranged_threats", lambda *_: ([zone], False))
    player.act(fight())
    assert shot_at and not any(shot_at)
    sources.clear()
    player.act(fight("B_Test", lava=True))
    assert sources and not any(sources)


@pytest.mark.parametrize("remembered", [False, True])
def test_the_bank_for_a_remembered_place_is_one_to_swing_from(monkeypatch, remembered):
    grid = room_grid("B_Test", 5000, 2000, lava=[(1500, 0, 1650, 2000)])
    monkeypatch.setattr(planner, "load", lambda room: grid)
    row = enemy(1, 2100, 1000, "LightSpawner", **({"lastSeen": True, "los": False} if remembered else {}))
    player, ranges, reaches = searching(HeuristicPolicy(), row), [], []
    move, failed = CombatApproach.move, CombatApproach.island_failed_at
    monkeypatch.setattr(CombatApproach, "move", lambda self, *args, **more: (
        ranges.append(more["cast_range"]), move(self, *args, **more))[1])
    monkeypatch.setattr(CombatApproach, "island_failed_at", lambda self, start, goal, key, reach, zones: (
        reaches.append(reach), failed(self, start, goal, key, reach, zones))[1])
    obs = {**fight("B_Test", x=1100, y=1000), "doors": [{"id": 10, "x": 5, "y": 5}]}
    player.act(obs)
    assert ranges and all(bool(value) != remembered for value in ranges)
    reaches.clear()
    player._island_reposition(obs, (1100, 1000), [(1000.0, 1000.0, 0.0, row)], cast_ammo=True)
    assert reaches and all((value == player.config.attack_range) == remembered for value in reaches)


def test_a_crusher_he_only_remembers_is_not_taken_for_one_to_cast_at():
    player = HeuristicPolicy()
    player._adjacent_attack_clear = lambda *_: True
    for remembered in (False, True):
        near = enemy(1, 400, 0, "CrusherUnit", lastSeen=remembered)
        rows = [(400.0, 400.0, 0.0, near), (900.0, 900.0, 0.0, enemy(2, 900, 0, "CrusherUnit"))]
        player._approach_progress = "kept"
        player._crusher_retry_visit = "A_Test", 5
        player._crusher_retry_after = {1: 1e9}
        player._retry_lava_approach(fight(), (0, 0), rows, rows[1], {"castAmmo": 1}, 0.0, [])
        assert (1 in player._crusher_retry_after) == remembered


def test_he_still_gets_free_when_he_is_stuck_on_a_search(monkeypatch):
    """The real enemy's row did it before; the search row takes its place."""
    monkeypatch.setattr(planner, "load", lambda room: None)
    player = searching(HeuristicPolicy())
    player.act(fight())
    player._failed_moves.add(4)
    for frames in (20, 260):
        player.act({**fight(), "elapsed_frames": frames})
    assert player.stuck_recovery and not player._failed_moves


def test_a_search_place_also_gets_him_off_a_ledge():
    """A search for a way off is made only while there is somebody to go to."""
    for rows, expected in (([SEARCH], True), ([], False)):
        player, asked = HeuristicPolicy(), []
        player._frame_room = "B_Test", 5
        player._full_bank_guard = player.bank_pulse_guard = 60.0
        player._lava_view = SimpleNamespace(
            grid=SimpleNamespace(lava_ids={1}), mirror=None, end=lambda place, move, reach: place,
            intervals=lambda *_, **more: (), ledge_exit=lambda *args, **more: asked.append(1))
        for now in range(0, 60, 2):
            player._game_now = float(now)
            player._leave_ledge({**fight("B_Test"), "enemies": rows}, (0, 0), 0, IDLE)
        assert bool(asked) == expected


@pytest.mark.parametrize("pause", [{"screens": ["BoonMenu"]}, {"loading": True}])
def test_the_time_under_a_screen_does_not_count_afterwards(pause):
    # The bridge counts its frames under a screen too, and the first decision after it brings them all.
    view = LastSeen()
    seen(view, [enemy(1, 1200, 0)])
    assert names(seen(view, [], hero=(-1500, 0))) != [SEARCH_NAME]
    obs = {"room": {"name": "A_Test", "depth": 1, "combat": True}, "hero": {"x": -1500, "y": 0}, "enemies": []}
    view.apply({**obs, **pause}, 0.1)
    assert SEARCH_NAME not in names(seen(view, [], hero=(-1500, 0), elapsed=60.0))
    assert view._now < 1.0


def test_a_death_out_of_the_picture_does_not_show_while_the_camera_moves():
    view = LastSeen()
    seen(view, [enemy(1, 900, 0)])
    (kept,) = seen(view, [], hero=(2500, 0), camera=False)
    assert kept["lastSeen"] and view.lost == {1}


def test_only_the_bar_of_a_boss_out_of_the_picture_is_current():
    view = LastSeen()
    seen(view, [enemy(1, 1200, 0, boss=True, hpFrac=0.9, armorFrac=0.9, shields=5)])
    (kept,) = seen(view, [enemy(1, 3000, 0, boss=True, hpFrac=0.6, armorFrac=0.1, shields=0)], hero=(-100, 0))
    assert (kept["hpFrac"], kept["armorFrac"], kept["shields"], kept["x"]) == (0.6, 0.9, 5, 1200)


def test_a_side_where_the_camera_was_held_is_not_left_out_for_good(monkeypatch):
    monkeypatch.setattr("agent.env.last_seen._NO_MAP", -300.0)  # no unseen rim, which would come before all
    view = LastSeen()
    view._now = 100.0
    for x in (-2000, 0, 2000):  # all but the middle of the right side was in the picture 15 s ago
        for y in (-1200, 0, 1200):
            if (x, y) != (2000, 0):
                view._note_picture((x, y, *HALF), None)
                view._pictures[-1][1] = 85.0
    view._note_picture((0, 0, *HALF), (300, 0))  # the room ends to the right, by all he can tell
    assert view._next_part({}, (0, 0), None)[0] > HALF[0]
    view._pictures[0][1] = view._pictures[1][1] = 40.0  # a part long out of the picture still comes first
    assert view._next_part({}, (0, 0), None)[0] < -HALF[0]
