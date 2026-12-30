"""The Gorgons' petrifying shots drawn on screen: their rows and his dodge (handoff 373)."""
import math

import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE
from agent.env.shot_view import GORGONS, WEAPONS
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _GORGON_SHOT, _HYDRA_AIMED, _HydraDart
from scripts import shot_probe_report as report
from tests.test_shot_view import Game, Grid, death, launch

SHOT = "FreezeShotWeapon"


@pytest.fixture
def grid(monkeypatch):
    grid = Grid()
    monkeypatch.setattr(planner, "load", lambda _: grid)
    return grid


def shot(**fields):
    return launch(**{"x": -700.0, "weapon": SHOT, "projectile": SHOT, **fields})


def test_the_model_is_the_one_the_probe_report_scored():
    spec, model = report.WEAPONS[SHOT], GORGONS[SHOT]
    assert WEAPONS[SHOT] is model
    assert (model.barrel, model.speed, model.range, model.fuse, model.turn) == (
        spec["barrel"], spec["speed"], spec["range"], spec["fuse"], spec["adjust"])
    assert (_GORGON_SHOT.speed, _GORGON_SHOT.life) == (model.speed, model.fuse)
    assert _GORGON_SHOT.turn == pytest.approx(math.radians(model.turn))


def test_a_row_tells_only_what_is_drawn(grid):
    game = Game(shot())
    game.deaths = [death(11.0, weapon=SHOT, name=SHOT)]
    rows = game.until(11.5)
    shown = {t: seen for t, seen in rows.items() if seen}
    assert shown and not rows[10.0] and not rows[10.05]  # gate 2
    assert max(shown) < 11.0  # gate 4
    for row, in shown.values():
        assert set(row) == {"kind", "x", "y", "direction", "age"} and row["kind"] == "petrify"


def test_no_row_after_two_seconds_of_flight(grid):
    game = Game(shot())
    rows = {game.t: game.snapshot()}
    while game.t < 12.5:
        game.hero["x"] = 300 * (game.t + 0.05 - 10)
        seen = game.step()
        rows[game.t] = seen
    assert rows[11.95] and not any(seen for t, seen in rows.items() if t >= 12)


def test_one_that_reached_him_and_did_not_end_is_not_followed_on(grid):
    # While he dashes or is immune it flies through him, and then up to 1,041 units from the estimate.
    rows = Game(shot()).until(11.9)
    last = max(t for t, seen in rows.items() if seen)
    assert 11.4 <= last <= 11.6  # (700 - 70 - 45) / 410 s after the launch


def row(x, y, direction):
    return {"kind": "petrify", "x": x, "y": y, "direction": direction, "age": 0.2}


def act(policy, *shots, enemy=(0, -900), **extra):
    enemy = {"id": 1, "name": "FreezeShotUnit", "x": enemy[0], "y": enemy[1], "angle": 270, "hpFrac": 0.9, "los": True}
    return tuple(map(int, policy.act({
        "room": {"name": "B_Combat10", "depth": 20, "combat": True}, "hud": {}, "enemies": [enemy],
        "hero": {"x": 0, "y": 0, "angle": 90, "hp": 100}, "elapsed_frames": 2, "shots": list(shots), **extra})))


def warm(**fields):
    policy = HeuristicPolicy()
    for _ in range(2):
        act(policy, **fields)
    return policy


def test_he_dashes_across_a_drawn_shot_and_steps_aside_from_the_next():
    policy = warm()
    move, button, _ = act(policy, row(-125, 0, 0))
    assert button == DASH and move in (2, 3, 4, 6, 7, 8)
    act(policy)
    move, button, _ = act(policy, row(-150, 0, 0))
    after, = policy._hydra_drawn
    assert after.kind is _GORGON_SHOT
    assert button == IDLE and move and policy._hydra_dart_arrives(after, (0, 0), move) == math.inf


def test_one_that_flies_away_or_is_far_changes_nothing():
    base = act(warm())
    assert act(warm(), row(-125, 0, 180)) == act(warm(), row(-600, 0, 0)) == base


@pytest.mark.parametrize("button", [ATTACK, CAST])
def test_a_swing_or_cast_goes_first(monkeypatch, button):
    policy, other = warm(), warm()
    monkeypatch.setattr(HeuristicPolicy, "_choose_combat", lambda *_, **__: (0, button, 2))
    assert act(policy, row(-125, 0, 0))[1] == button
    # Also with a Dracon's dart in the picture, which is dodged before a swing.
    assert act(other, row(-125, 0, 0), {**row(300, 150, 0), "kind": "bone_dart"})[1] == button
    monkeypatch.setattr(HeuristicPolicy, "_choose_combat", lambda *_, **__: (0, IDLE, 2))
    assert act(policy, row(-125, 0, 0))[1] == DASH


def test_the_shot_is_dodged_beside_a_dart_that_flies_away():
    assert act(warm(), row(-125, 0, 0), {**row(300, 150, 0), "kind": "bone_dart"})[1] == DASH


@pytest.mark.parametrize("name", ["_touchdowns", "_wave_lanes"])
def test_the_dash_is_kept_for_a_touchdown_or_a_wave(monkeypatch, name):
    """He may still step aside."""
    policy, dodge = warm(), HeuristicPolicy._hydra_dart_sidestep
    asked = []
    monkeypatch.setattr(HeuristicPolicy, "_hydra_dart_dash", lambda *_: pytest.fail("no dash now"))
    monkeypatch.setattr(HeuristicPolicy, "_hydra_dart_sidestep", lambda *a: asked.append(1) or dodge(*a))
    choose = HeuristicPolicy._choose_combat

    def with_threat(self, *args, **kwargs):
        monkeypatch.setattr(self, name, _Far(), raising=False)
        return choose(self, *args, **kwargs)
    monkeypatch.setattr(HeuristicPolicy, "_choose_combat", with_threat)
    act(policy, row(-125, 0, 0))
    assert asked


class _Far(dict):
    """Something is there, but nothing of it is near him."""
    def __bool__(self):
        return True


def test_nothing_while_he_goes_to_a_cure_pool(monkeypatch):
    policy = warm()

    def pool(self, *_):
        self._pool_step = 3
        return 3, IDLE, 2
    monkeypatch.setattr(HeuristicPolicy, "_to_cure_pool", pool)
    monkeypatch.setattr(HeuristicPolicy, "_hydra_dart_dash", lambda *_: pytest.fail("no dash now"))
    assert act(policy, row(-125, 0, 0))[:2] == (3, IDLE)


def test_both_ways_out_are_checked_against_the_other_dangers(monkeypatch):
    """`check_dodge` itself is tested with the Dracons' darts."""
    checks = []
    for name in ("_hydra_dart_dash", "_hydra_dart_sidestep"):
        monkeypatch.setattr(HeuristicPolicy, name, lambda self, *args: checks.append(args[-1].__name__))
    act(warm(), row(-125, 0, 0))
    assert checks == ["check_dodge"] * 2


def test_the_step_aside_heeds_a_lava_contact():
    policy = warm()
    act(policy, row(-125, 0, 0))
    assert policy._guard_lava_reentry


def test_a_gorgons_shot_never_replaces_a_dart_of_the_hydra():
    policy = warm()
    followed = _HydraDart(-100, 0, 0, policy._game_now, _HYDRA_AIMED)
    policy._hydra_darts = [followed]
    policy._see_hydra_darts({"shots": [row(-125, 0, 0)]})
    assert policy._hydra_darts == [followed]
