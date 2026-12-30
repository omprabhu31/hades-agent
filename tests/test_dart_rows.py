"""The Hydra's darts drawn on screen: their rows and his dodge (handoff 196)."""
import math

import pytest

from agent.env import shot_view
from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import LavaView
from agent.env.shot_view import DARTS, WEAPONS
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _HYDRA_AIMED
from scripts import shot_probe_report as report
from tests.test_hydra import fight
from tests.test_shot_view import Game, Grid, death, launch

DART = "HydraDart"
FAR_HEAD = {"id": 1, "name": "HydraHeadImmortal", "boss": True, "x": 0, "y": -900, "angle": 270, "hpFrac": 0.9,
            "los": True}


@pytest.fixture
def grid(monkeypatch):
    grid = Grid()
    monkeypatch.setattr(planner, "load", lambda _: grid)
    return grid


def dart(**fields):
    return launch(**{"x": -700.0, "weapon": DART, **fields})


def test_the_model_is_the_one_the_probe_report_scored():
    spec, weapon = report.WEAPONS[DART], DARTS[DART]
    assert WEAPONS[DART] is weapon
    assert (weapon.barrel, weapon.speed, weapon.range, weapon.fuse, weapon.turn) == (
        spec["barrel"], spec["speed"], spec["range"], spec["fuse"], spec["adjust"])


@pytest.mark.parametrize("angle", [0.0, 40.0, -75.0])
def test_the_path_follows_the_hero_as_the_report_flies_it(grid, angle):
    game, fired, path = Game(dart(angle=angle)), dart(angle=angle), []
    game.snapshot()
    while game.t < 11.2:
        path.append((game.t, game.hero["x"], game.hero["y"]))
        game.hero["y"] = 400 * (game.t + 0.05 - 10)
        game.step()
    path.append((game.t, game.hero["x"], game.hero["y"]))
    shot, = game.view.shots
    x, y, alive, heading = report.fly(report.WEAPONS[DART], fired, 0, game.t, path)
    assert alive and math.dist(shot.at(game.t), (x, y)) < 6
    assert (shot.angle - heading + 180) % 360 - 180 == pytest.approx(0, abs=2)


def test_a_row_tells_only_what_is_drawn(grid):
    rows = Game(dart()).until(10.6)
    shown = [seen[0] for seen in rows.values() if seen]
    assert shown and all(set(row) == {"kind", "x", "y", "direction", "age"} and row["kind"] == "dart" for row in shown)
    assert all(row["x"] % 25 == 0 and row["y"] % 25 == 0 and row["direction"] % 10 == 0 for row in shown)
    assert not rows[10.0] and not rows[10.05]  # gate 2


def test_no_row_for_a_dart_out_of_the_picture(grid):
    rows = Game(dart(x=-1500)).until(12)
    assert not any(seen for t, seen in rows.items() if -1500 + 150 + 550 * (t - 10) < -815)
    assert any(rows.values())


def test_it_goes_at_a_wall_on_its_bent_path(grid):
    # Straight on it would miss the wall, which is only at y above 0.
    game = Game(dart(angle=20.0))
    game.hero.update(x=300, y=300)
    walls = []

    def meets(a, b, *, kind=None):
        walls.append((a, b))
        return [{"kind": "_Impassable_Tile64Iso"}] if min(a[0], b[0]) <= -100 <= max(a[0], b[0]) else []
    grid._intersecting_polygons = meets
    rows = game.until(12)
    assert any(rows.values()) and not any(seen and seen[0]["x"] > -75 for seen in rows.values())
    pieces = [math.dist(a, b) for a, b in walls]
    assert max(pieces) < 60  # each piece flown, never the chord from the muzzle


def test_it_goes_with_its_death_a_gap_and_an_unmapped_room(grid):
    game = Game(dart())
    game.deaths = [death(10.4, weapon=DART)]
    rows = game.until(11)
    assert rows[10.35] and not any(seen for t, seen in rows.items() if t >= 10.4)
    game = Game(dart())
    assert game.until(10.3)[10.3]
    game.hero = {"traits": []}  # nobody knows where it turned to
    assert game.step(2) == [] and not game.view.shots
    game = Game(dart())
    assert game.until(10.3)[10.3]
    grid.aligned = False, None
    assert game.step() == []
    grid.aligned = True, None
    assert not any(game.until(11).values())


def test_a_fast_time_line_and_a_slowing_boon_still_hide_it(grid):
    assert not any(Game(dart(frenzy=True)).until(11).values())
    assert not any(Game(dart(), traits=[{"name": "SlowProjectileTrait"}]).until(11).values())


def row(x, y, direction):
    return {"kind": "dart", "x": x, "y": y, "direction": direction, "age": 0.2}


def act(policy, *shots, frames=2, head=FAR_HEAD):
    obs = fight() | {"hero": {"x": 0, "y": 0, "angle": 90, "hp": 100}, "elapsed_frames": frames, "shots": list(shots)}
    obs["enemies"] = [head]
    return tuple(map(int, policy.act(obs)))


def warm(frames=2):
    policy = HeuristicPolicy()
    for _ in range(2):  # many more on the spot and he takes himself for stuck
        act(policy, frames=frames)
    return policy


def test_he_dashes_across_a_drawn_dart_whose_head_he_never_saw():
    move, button, _ = act(warm(), row(-150, 0, 0))
    assert button == DASH and move in (2, 3, 4, 6, 7, 8)


def test_a_dart_that_flies_away_or_is_far_changes_nothing():
    base = act(warm())
    assert act(warm(), row(-150, 0, 180)) == base
    assert act(warm(), row(-600, 0, 0)) == base


def test_with_the_dash_spent_he_steps_aside():
    policy = warm()
    assert act(policy, row(-150, 0, 0))[1] == DASH
    assert act(policy)[:2] == (3, IDLE)  # north, to the head, and this dart comes from there
    move, button, _ = act(policy, row(0, -175, 270))
    assert button == IDLE and move in (1, 2, 4, 5, 6, 8)
    # Along that way none of the darts touches him, and standing it does.
    dart, = policy._hydra_drawn
    assert policy._hydra_dart_arrives(dart, (0, 0)) < 0.3
    assert policy._hydra_dart_arrives(dart, (0, 0), move) == math.inf


def test_on_slow_decisions_he_goes_before_the_next_would_be_late():
    # 225 units: with a decision each 0.1 s it can wait, with one each 0.25 s not.
    assert act(warm(5), row(-225, 0, 0), frames=5)[1] == DASH
    assert act(warm(2), row(-225, 0, 0))[1] != DASH


def test_a_row_replaces_the_dart_he_followed_from_its_cue():
    from agent.policy.heuristic import _HYDRA_AIMED, _HYDRA_FAN, _HydraDart
    policy = warm()
    def dart(x, y, heading=0.0, kind=_HYDRA_AIMED):
        return _HydraDart(x, y, heading, policy._game_now, kind)
    same, others = dart(-310, 0), [
        dart(-250, 60),  # further from the row than the first
        dart(-300, 0, math.pi / 2), dart(-300, 0, kind=_HYDRA_FAN), dart(400, 500)]
    policy._hydra_darts[:] = [others[0], same, *others[1:]]
    policy._see_hydra_darts({"shots": [row(-300, 0, 0)]})
    assert policy._hydra_darts == others and len(policy._hydra_drawn) == 1
    act(policy)
    assert not policy._hydra_drawn


@pytest.mark.parametrize("shots", [None, {}, [None], [{"kind": "dart"}], [row(math.nan, 0, 0)], [row(True, 0, 0)], [row(0, 0, 10 ** 400)], [row(math.inf, 0, 0)],
                                   [{"kind": "bolt", "x": -150, "y": 0, "direction": 0, "age": 0.2}]])
def test_other_rows_are_no_darts(shots):
    policy = warm()
    policy._see_hydra_darts({"shots": shots})
    assert policy._hydra_drawn == []


def test_a_dart_next_to_a_wall_or_pool_is_left_to_the_shared_guards(monkeypatch):
    policy = warm()
    assert act(policy, row(-150, 0, 0))[1] == DASH
    act(policy)
    monkeypatch.setattr(policy, "_walk_clears_walls", lambda *_: False)
    move, button, _ = act(policy, row(-175, 0, 0))
    assert policy._hydra_drawn and (button == ATTACK or move in (0, 3))


def test_every_step_of_a_late_launch_is_checked_for_walls(grid):
    game = Game()
    for _ in range(4):
        game.step()  # his path is known before the launch arrives
    fired = dart(t=round(game.t + 0.05 - 0.133, 3), angle=60.0)
    game.launches.append(fired)
    seen = []
    grid._intersecting_polygons = lambda a, b, *, kind=None: seen.append((a, b)) or []
    game.step()
    steps = [math.dist(a, b) for a, b in seen]
    assert len(seen) >= 8 and max(steps) < 10  # not one chord
    assert all(end == start for (_, end), (start, _) in zip(seen, seen[1:]))
    x = -700 + 150 * (1 - 0.35 * math.sin(math.radians(60))) * math.cos(math.radians(60))
    assert seen[0][0][0] == pytest.approx(x)  # from the muzzle on
    count = len(seen)
    game.step()
    assert seen[count][0] == seen[count - 1][1]  # and on from there


def test_a_wall_across_one_step_only_is_enough(grid):
    game = Game()
    for _ in range(4):
        game.step()
    game.launches.append(dart(t=round(game.t - 0.1, 3)))
    calls = []
    grid._intersecting_polygons = lambda a, b, *, kind=None: calls.append(1) or ([1] if len(calls) == 3 else [])
    assert game.step() == [] and not game.view.shots
    assert not any(game.until(12).values())


def test_a_deflection_is_matched_by_where_the_dart_was_then(grid):
    # The hero's own deflection names no shot: it takes those within 400 units.
    game = Game(dart())
    game.until(10.25)
    shot, = game.view.shots
    at, reach = 10.28, shot_view.DEFLECT_REACH
    before = math.dist(shot.at(game.t), (0, 0))
    assert before - 550 * (at - game.t) <= reach < before
    game.reflects = [{"seq": 5, "t": at, "name": shot_view.HERO_NAME, "attackerId": 999,
                      "triggeredById": shot_view.HERO_ID}]
    assert game.step() == [] and not game.view.shots


def test_a_named_deflection_and_the_end_of_its_time_take_it(grid):
    game = Game(dart())
    assert game.until(10.3)[10.3]
    game.reflects = [{"seq": 5, "t": 10.34, "name": DART, "volley": 7}]
    assert game.step() == [] and not game.view.shots
    game = Game(dart())
    game.until(10.3)
    game.hero.update(x=0, y=5000)
    game.until(12.95)
    assert not game.view.shots and DARTS[DART].lifetime == 2.9


def test_a_dart_that_has_passed_is_no_reason_to_walk():
    policy = warm()
    assert act(policy, row(-150, 0, 0))[1] == DASH
    act(policy)
    policy._see_hydra_darts({"shots": [row(50, 0, 0)]})
    assert policy._hydra_dart_arrives(policy._hydra_drawn[0], (0, 0)) == math.inf
    assert policy._hydra_dart_sidestep({}, (0, 0), 0.0, [], lambda _: None) is None
    policy._see_hydra_darts({"shots": [row(-50, 0, 0)]})  # on him already: no way is better
    assert policy._hydra_dart_sidestep({}, (0, 0), 0.0, [], lambda _: None) is None


def test_he_reckons_with_the_diagonals_he_really_walks():
    # Two keys take him two units along for one up. As a 45 degree walk
    # north-east would clear both; as he moves, only north-west does.
    policy = warm()
    policy._see_hydra_darts({"shots": [row(175, 50, 140), row(-275, -150, 40)]})
    cleared = [move for move in range(1, 9)
               if all(policy._hydra_dart_arrives(dart, (0, 0), move) == math.inf for dart in policy._hydra_drawn)]
    assert 2 not in cleared
    move, _, _ = policy._hydra_dart_sidestep({}, (0, 0), 0.0, [], lambda _: None)
    assert move in cleared


def spent(frames=2):
    policy = warm(frames)
    assert act(policy, row(-150, 0, 0), frames=frames)[1] == DASH
    act(policy, frames=frames)
    return policy


@pytest.mark.parametrize("guard", ["_walk_clears_walls", "_dash_clears_pits", "lava", "reflex"])
def test_the_whole_held_walk_must_be_clear(monkeypatch, guard):
    """A decision each 0.25 s holds the key for 135 units."""
    policy, asked = spent(5), []
    policy._see_hydra_darts({"shots": [row(-200, 0, 0)]})
    policy._decision_seconds = policy._held_decision_seconds = 0.25
    first = policy._hydra_dart_sidestep({}, (0, 0), 0.0, [], lambda _: None)[0]

    def refuse(move, reach):
        asked.append(reach)
        return move != first
    if guard == "lava":
        class View:
            @staticmethod
            def walk_clear(start, pulse, end):
                move = min(range(1, 9), key=lambda m: math.dist(LavaView.end(start, m, math.dist(start, end)), end))
                return refuse(move, math.dist(start, end))
        policy._lava_view = View()
    elif guard == "reflex":
        monkeypatch.setattr(policy, "_hydra_step_clear", lambda action, _: refuse(action[0], 186))
    elif guard == "_walk_clears_walls":
        monkeypatch.setattr(policy, guard, lambda obs, position, move, reach: refuse(move, reach))
    else:
        monkeypatch.setattr(policy, guard, lambda obs, position, move, *, reach: refuse(move, reach))
    found = policy._hydra_dart_sidestep({}, (0, 0), 0.0, [], lambda _: None)
    assert asked and min(asked) >= 135 + 50 and (found is None or found[0] != first)


def test_a_drawn_dart_counts_before_any_head_was_seen():
    policy = HeuristicPolicy()
    for shots in ((), (), (row(-150, 0, 0),)):
        obs = fight() | {"hero": {"x": 0, "y": 0, "angle": 90, "hp": 100}, "elapsed_frames": 2, "enemies": [],
                         "shots": list(shots)}
        button = int(policy.act(obs)[1])
    assert not policy._hydra_heads and button == DASH


def test_a_drawn_dart_ends_the_stand_behind_a_pool():
    # Short of the head with a pool ahead he swings from where he is, unless a
    # dart can still reach him there.
    policy = warm()
    policy.act(fight() | {"elapsed_frames": 2, "hero": {"x": 0, "y": 0, "angle": 90, "hp": 100}})
    head = next(iter(policy._hydra_heads.values()))
    head.kind, head.release, head.posed = _HYDRA_AIMED, policy._game_now, policy._game_now

    class Pool:
        magma = True
        end = staticmethod(LavaView.end)
        intervals = staticmethod(lambda *_, **__: [(0, 1)])
    policy._lava_view = Pool()
    main = fight()["enemies"][0]
    goals = [(policy.config.attack_range - 1, 0, 0, main)]
    policy._hydra_darts, policy._hydra_drawn = [], []
    asked = policy, (0, 0), math.pi / 2, [main], goals, [], lambda _: None
    assert HeuristicPolicy._hydra_hug(*asked) is not None
    policy._see_hydra_darts({"shots": [row(-300, 0, 0)]})
    assert policy._hydra_drawn and HeuristicPolicy._hydra_hug(*asked) is None


@pytest.mark.parametrize("refused", [False, True])
def test_a_refused_step_leaves_no_trace_of_its_check(refused):
    policy = warm()
    found = ("_walk_cue", "_ranged_walk_check", "_ranged_magma_check", "_ranged_terrain_unknown", "_gap_veto",
             "spawn_wait_ranged_clear", "reflex_movement", "_ranged_walk")
    before = {name: getattr(policy, name) for name in found}

    def check(_):
        for name in found:
            setattr(policy, name, "changed")
        return (0, IDLE, 0) if refused else None
    assert policy._hydra_step_clear((1, IDLE, 0), check) is not refused
    after = {name: getattr(policy, name) for name in found}
    kept = {"reflex_movement", "_ranged_walk"}
    assert all(after[name] == (before[name] if refused or name in kept else "changed") for name in found)


def test_one_drawn_dart_replaces_one_followed_dart_in_all_its_flight():
    # Codex's review of 92dbeb5: the next row took the other one as well.
    from agent.policy.heuristic import _HydraDart
    policy = warm()
    now = policy._game_now
    other = _HydraDart(-250, 60, 0.0, now, _HYDRA_AIMED)
    policy._hydra_darts[:] = [_HydraDart(-300, 0, 0.0, now, _HYDRA_AIMED), other]
    for index in range(4):
        policy._game_now = now + 0.1 * index
        other.x = -250 + 55 * index
        policy._see_hydra_darts({"shots": [row(-300 + 25 * round(55 * index / 25), 0, 0)]})
        assert policy._hydra_darts == [other]
    # Its own row then replaces it.
    policy._see_hydra_darts({"shots": [row(-125, 0, 0), row(-75, 50, 0)]})
    assert policy._hydra_darts == []


def test_no_row_after_two_seconds_of_flight(grid):
    # Those that flew longer were up to 1,355 units off in the logs (handoff 305).
    game = Game(dart())  # he runs ahead of it, so it stays in the picture
    rows = {game.t: game.snapshot()}
    while game.t < 13:
        game.hero["x"] = 540 * (game.t + 0.05 - 10)
        seen = game.step()
        rows[game.t] = seen
    assert rows[11.95] and not any(seen for t, seen in rows.items() if t >= 12)
