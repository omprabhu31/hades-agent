"""The Dracons' darts drawn on screen: their rows and his dodge (handoff 200)."""
import math

import pytest

from agent.env.actions import DASH, IDLE
from agent.env.shot_view import BURROWERS, DARTS, WEAPONS
from agent.macro import planner
from agent.policy import HeuristicPolicy
from scripts import shot_probe_report as report
from tests.test_shot_view import Game, Grid, death, launch

PLAIN, ELITE = "RangedBurrowerWeapon", "RangedBurrowerWeaponElite"
WEAPON = pytest.mark.parametrize("weapon", [PLAIN, ELITE])


@pytest.fixture
def grid(monkeypatch):
    grid = Grid()
    monkeypatch.setattr(planner, "load", lambda _: grid)
    return grid


def dart(weapon=PLAIN, **fields):
    return launch(**{"x": -700.0, "weapon": weapon, "projectile": PLAIN, **fields})


@WEAPON
def test_the_model_is_the_one_the_probe_report_scored(weapon):
    spec, model = report.WEAPONS[weapon], BURROWERS[weapon]
    assert WEAPONS[weapon] is model
    assert (model.barrel, model.speed, model.range, model.fuse, model.turn) == (
        spec["barrel"], spec["speed"], spec["range"], spec["fuse"], spec["adjust"])


@WEAPON
def test_the_path_follows_the_hero_as_the_report_flies_it(grid, weapon):
    fired, path = dart(weapon, angle=40.0), []
    game = Game(fired)
    game.snapshot()
    while game.t < 11.2:
        path.append((game.t, game.hero["x"], game.hero["y"]))
        game.hero["y"] = 400 * (game.t + 0.05 - 10)
        game.step()
    path.append((game.t, game.hero["x"], game.hero["y"]))
    shot, = game.view.shots
    x, y, alive, _ = report.fly(report.WEAPONS[weapon], fired, 0, game.t, path)
    assert alive and math.dist(shot.at(game.t), (x, y)) < 6


@WEAPON
def test_a_row_tells_only_what_is_drawn(grid, weapon):
    game = Game(dart(weapon))
    game.deaths = [death(10.8, weapon=weapon, name=PLAIN)]
    rows = game.until(11.5)
    shown = {t: seen for t, seen in rows.items() if seen}
    assert shown and not rows[10.0] and not rows[10.05]  # gate 2
    assert max(shown) < 10.8  # gate 4
    for row, in shown.values():  # nothing tells an elite's from a plain one's
        assert set(row) == {"kind", "x", "y", "direction", "age"} and row["kind"] == "bone_dart"


def test_an_elites_three_darts_are_three_shots(grid):
    game = Game(*(dart(ELITE, t=10.0 + 0.3 * index, seq=index + 1, volley=index + 1) for index in range(3)))
    rows = game.until(10.9)
    assert len(rows[10.9]) == 3


def row(x, y, direction, kind="bone_dart"):
    return {"kind": kind, "x": x, "y": y, "direction": direction, "age": 0.2}


def act(policy, *shots, frames=2):
    enemy = {"id": 1, "name": "RangedBurrower", "x": 0, "y": -900, "angle": 270, "hpFrac": 0.9, "los": True}
    return tuple(map(int, policy.act({
        "room": {"name": "B_Combat10", "depth": 20, "combat": True}, "hud": {}, "enemies": [enemy],
        "hero": {"x": 0, "y": 0, "angle": 90, "hp": 100}, "elapsed_frames": frames, "shots": list(shots)})))


def warm():
    policy = HeuristicPolicy()
    for _ in range(2):
        act(policy)
    return policy


def test_he_dashes_across_a_drawn_dart_and_steps_aside_from_the_next():
    policy = warm()
    move, button, _ = act(policy, row(-150, 0, 0))
    assert button == DASH and move in (2, 3, 4, 6, 7, 8)
    act(policy)
    move, button, _ = act(policy, row(-175, 0, 0))
    after, = policy._hydra_drawn
    assert button == IDLE and policy._hydra_dart_arrives(after, (0, 0), move) == math.inf


def test_one_that_flies_away_or_is_far_changes_nothing():
    base = act(warm())
    assert act(warm(), row(-150, 0, 180)) == act(warm(), row(-600, 0, 0)) == base


def test_it_flies_like_the_hydras():
    assert all((weapon.speed, weapon.turn, weapon.fuse) == (hydra.speed, hydra.turn, hydra.fuse)
               for weapon in BURROWERS.values() for hydra in DARTS.values())
