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


def volley():
    return Game(*(dart(ELITE, t=round(10.0 + 0.3 * index, 1), seq=index + 1, volley=index + 1) for index in range(3)))


def test_an_elites_three_darts_are_three_shots(grid):
    assert len(volley().until(10.9)[10.9]) == 3


def test_a_death_and_a_deflection_take_only_their_own_dart(grid):
    game = volley()
    game.until(10.9)
    game.deaths = [death(10.94, weapon=ELITE, name=PLAIN, volley=1)]
    assert len(game.step()) == 2 and {shot.volley for shot in game.view.shots} == {2, 3}
    game.reflects = [{"seq": 5, "t": 10.99, "name": PLAIN, "volley": 2}]
    assert len(game.step()) == 1 and {shot.volley for shot in game.view.shots} == {3}


@WEAPON
def test_no_row_after_two_seconds_of_flight(grid, weapon):
    # Those that flew longer were up to 537 units off in the logs.
    game = Game(dart(weapon))  # he runs ahead of it, so it stays in the picture
    rows = {game.t: game.snapshot()}
    while game.t < 13:
        game.hero["x"] = 540 * (game.t + 0.05 - 10)
        seen = game.step()
        rows[game.t] = seen
    assert rows[11.95] and not any(seen for t, seen in rows.items() if t >= 12)
    assert not game.view.shots and BURROWERS[weapon].trusted == 2.0


@WEAPON
def test_the_shared_gates_hold_for_it(grid, weapon):
    rows = Game(dart(weapon, x=-1300)).until(12)
    first = [row for seen in rows.values() for row in seen]
    assert first and min(row["x"] for row in first) >= -825  # gate 1: the inset box
    rows = Game(dart(weapon, x=-707.0, y=33.0, angle=17.0)).until(11)
    assert all(row["x"] % 25 == 0 and row["y"] % 25 == 0 and row["direction"] % 10 == 0
               for seen in rows.values() for row in seen)  # gate 3
    grid.wall = -200
    rows = Game(dart(weapon)).until(12)
    assert any(rows.values()) and max(row["x"] for seen in rows.values() for row in seen) <= -200  # gate 4


def row(x, y, direction, kind="bone_dart"):
    return {"kind": kind, "x": x, "y": y, "direction": direction, "age": 0.2}


def act(policy, *shots, frames=2, **extra):
    enemy = {"id": 1, "name": "RangedBurrower", "x": 0, "y": -900, "angle": 270, "hpFrac": 0.9, "los": True}
    return tuple(map(int, policy.act({
        "room": {"name": "B_Combat10", "depth": 20, "combat": True}, "hud": {}, "enemies": [enemy],
        "hero": {"x": 0, "y": 0, "angle": 90, "hp": 100}, "elapsed_frames": frames, "shots": list(shots), **extra})))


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


@pytest.mark.parametrize("x,turned", [(-250, 30), (-325, 30), (-250, 330), (-325, 60)])
def test_a_wave_about_to_arrive_comes_before_a_dart(monkeypatch, x, turned):
    from tests import test_wave_rows as waves
    monkeypatch.setattr(planner, "load", lambda _, room=waves.room_grid(): room)
    start, wave, angle = waves.scene(), waves.row(x, 0, 0), math.radians(turned)
    bone = row(round(-6 * math.cos(angle)) * 25, round(6 * math.sin(angle)) * 25, turned)
    alone, _ = waves.play(start, waves.scene(wave))
    both, policy = waves.play(start, waves.scene(wave, bone))
    assert policy._wave_lanes and policy._hydra_drawn and both == alone


def test_a_dart_dodge_does_not_enter_a_waves_lane(monkeypatch):
    class Lane:  # everything north of him
        margin = 100.0

        @staticmethod
        def clearance(start, end):
            return 0.5 if min(start[1], end[1]) < -20 else 2.0
    policy = warm()
    monkeypatch.setattr(HeuristicPolicy, "_observe_drawn_waves", lambda self, *_: self._wave_lanes.append(Lane))
    monkeypatch.setattr(HeuristicPolicy, "_wave_sidestep", lambda *_: None)
    move, button, _ = act(policy, row(-150, 0, 0))
    assert button == DASH and move in (6, 7, 8)


def spent():
    policy = warm()
    assert act(policy, row(-150, 0, 0))[1] == DASH
    act(policy)
    return policy


@pytest.mark.parametrize("hazard", ["beam", "bomb"])
def test_a_dodge_goes_into_no_beam_or_bomb(monkeypatch, hazard):
    """The ways he would take in the open are shut one after the other."""
    from agent.policy import heuristic
    for start, button in ((warm, DASH), (spent, IDLE)):
        shut, found = [], []
        beam = lambda _, end: any(_way_of(end) == move for move in shut)  # noqa: E731
        with monkeypatch.context() as patch:
            if hazard == "beam":
                patch.setattr(HeuristicPolicy, "estimate_brimstone", lambda *_: [None])
                patch.setattr(heuristic, "_brimstone_hits", beam)
                patch.setattr(HeuristicPolicy, "_off_brimstone", lambda self, obs, at, action, fuses: action)
            else:
                patch.setattr(heuristic, "_lands_clear", lambda at, end, rows: _way_of(end) not in shut)
                if button == DASH:
                    continue  # `_dash_clear` has that, as before
            for _ in range(2):
                move, pressed, _ = act(start(), row(-175 if button == IDLE else -150, 0, 0))
                assert pressed == button and move and move not in shut
                found.append(move)
                shut.append(move)
        assert len(set(found)) == 2


def _way_of(end):
    from agent.env.navigation import LavaView
    return min(range(1, 9), key=lambda move: math.dist(LavaView.end((0, 0), move, math.hypot(*end)), end))


def test_a_step_that_ends_on_a_plate_or_mine_is_not_clear():
    from agent.policy.heuristic import _lands_clear
    plate = (100.0, 100.0, 0.0, {"name": "SpikeTrap"})
    assert not _lands_clear((50.0, 0.0), (150.0, 0.0), [plate])
    assert _lands_clear((50.0, 0.0), (-150.0, 0.0), [plate])
