"""The Hydra's darts drawn on screen: their rows and his dodge (handoff 196)."""
import math

import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.shot_view import DARTS, WEAPONS
from agent.macro import planner
from agent.policy import HeuristicPolicy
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
        return [1] if min(a[0], b[0]) <= -100 <= max(a[0], b[0]) else []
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
    act(policy)
    move, button, _ = act(policy, row(-175, 0, 0))
    assert button == IDLE and move in (2, 3, 4, 6, 7, 8)
    # Along that way none of the darts touches him, and standing it does.
    dart, = policy._hydra_drawn
    assert policy._hydra_dart_arrives(dart, (0, 0)) < 0.3
    assert policy._hydra_dart_arrives(dart, (0, 0), (move - 1) * math.tau / 8) == math.inf


def test_on_slow_decisions_he_goes_before_the_next_would_be_late():
    # 225 units: with a decision each 0.1 s it can wait, with one each 0.25 s not.
    assert act(warm(5), row(-225, 0, 0), frames=5)[1] == DASH
    assert act(warm(2), row(-225, 0, 0))[1] != DASH


def test_a_row_replaces_the_dart_he_followed_from_its_cue():
    from agent.policy.heuristic import _HYDRA_AIMED, _HydraDart
    policy = warm()
    policy._hydra_darts[:] = [_HydraDart(-400, 0, 0.0, policy._game_now, _HYDRA_AIMED),
                              _HydraDart(400, 500, 0.0, policy._game_now, _HYDRA_AIMED)]
    act(policy, row(-300, 0, 0))
    assert len(policy._hydra_darts) == 1 and len(policy._hydra_drawn) == 1
    act(policy)
    assert not policy._hydra_drawn


@pytest.mark.parametrize("shots", [None, {}, [None], [{"kind": "dart"}], [row(math.nan, 0, 0)], [row(True, 0, 0)],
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
