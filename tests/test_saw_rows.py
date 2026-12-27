"""The Temple's saw blades drawn on screen: their rows and the lane he keeps out of (handoff 290)."""
import math

import pytest

from agent.env.actions import DASH, IDLE
from agent.env.navigation import LavaView
from agent.env.shot_view import TRAPS, WEAPONS
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _SAW_SPEED, _SHOT_LOOKAHEAD, _shot_zone
from scripts import shot_probe_report as report
from tests.test_shot_view import Game, Grid, death, launch

SAW = "SawTrapWeapon"


@pytest.fixture
def grid(monkeypatch):
    grid = Grid()
    monkeypatch.setattr(planner, "load", lambda _: grid)
    return grid


def blade(**fields):
    return launch(**{"x": -1200.0, "weapon": SAW, "owner": 511057, **fields})


def row(x, y, direction):
    return {"kind": "saw", "x": x, "y": y, "direction": direction, "age": 0.2}


def test_the_model_is_the_one_the_probe_report_scored():
    spec, weapon = report.WEAPONS[SAW], TRAPS[SAW]
    assert WEAPONS[SAW] is weapon
    assert (weapon.barrel, weapon.speed, weapon.range, weapon.fuse) == (
        spec["barrel"], spec["speed"], spec["range"], spec["fuse"])
    assert _SAW_SPEED == weapon.speed


def test_a_row_tells_only_what_is_drawn(grid):
    rows = Game(blade()).until(13)
    shown = [seen[0] for seen in rows.values() if seen]
    assert shown and all(set(row) == {"kind", "x", "y", "direction", "age"} and row["kind"] == "saw" for row in shown)
    for t, seen in rows.items():
        middle = -1200 + 180 + 700 * (t - 10)
        if seen:
            assert abs(seen[0]["x"] - middle) <= 13 and -811 <= middle <= 811
        elif t >= 10:
            assert middle < -810 + 700 * 0.1 + 36 or middle > 809  # none from beyond the box, nor in its first 0.1 s


def test_it_goes_with_its_death(grid):
    game = Game(blade())
    game.deaths = [death(11.0, weapon=SAW, owner=511057)]
    rows = game.until(12)
    assert rows[10.9] and not any(seen for t, seen in rows.items() if t >= 11.0)


@pytest.mark.parametrize(("direction", "along", "side", "hit"), [
    # Ahead of the blade's middle and beside it. Logged hits: -79 to 135 and up to 87.
    (335, -79, 0, True), (335, 135, 0, True), (335, 0, 87, True), (335, 0, -87, True),
    (335, 0, 125, False), (335, -190, 0, False), (335, 400, 0, True), (335, 540, 0, False),
    # The outline does not turn: 96 to each side for a blade that flies up, 48 for one that flies across.
    (90, 0, 135, True), (90, 0, 180, False), (0, 0, 70, True), (0, 0, 95, False),
    (90, -110, 0, False), (0, -140, 0, True), (0, -170, 0, False),
])
def test_the_lane_is_as_wide_and_long_as_the_blade(direction, along, side, hit):
    angle = math.radians(direction)
    point = (along * math.cos(angle) + side * math.sin(angle), -along * math.sin(angle) + side * math.cos(angle))
    zone = _shot_zone(row(0, 0, direction), _SHOT_LOOKAHEAD)
    assert (zone.clearance(point, point) < 1) is hit


def act(policy, *shots, enemy=(0, -160)):
    obs = {"room": {"name": "D_Combat03", "depth": 43, "combat": True},
           "hero": {"x": 0, "y": 0, "angle": 90, "hp": 100}, "hud": {}, "traps": [], "breakables": [], "doors": [],
           "enemies": [{"id": 7, "name": "SatyrRanged", "x": enemy[0], "y": enemy[1], "angle": 270, "hpFrac": 1.0,
                        "los": True}],
           "elapsed_frames": 2, "shots": list(shots)}
    return tuple(map(int, policy.act(obs)))


def warm(**fields):
    policy = HeuristicPolicy()
    for _ in range(2):
        act(policy, **fields)
    return policy


@pytest.mark.parametrize("direction", [30, 150, 210, 330])
def test_he_steps_out_of_its_way(direction):
    angle = math.radians(direction)
    shot = row(round(-350 * math.cos(angle) / 25) * 25, round(350 * math.sin(angle) / 25) * 25, direction)
    move, button, _ = act(warm(), shot)
    assert move
    end = LavaView.end((0, 0), move, 300 if button == DASH else 105)
    zone = _shot_zone(shot, _SHOT_LOOKAHEAD)
    assert zone.clearance(end, end) > zone.clearance((0, 0), (0, 0))


def test_he_dashes_when_a_walk_is_too_late():
    policy = warm()
    assert policy._shot_threats({"shots": [row(-175, 0, 0)]}, (0, 0))[1:] == (True, True)
    assert policy._shot_threats({"shots": [row(-450, 0, 0)]}, (0, 0))[1:] == (True, False)


@pytest.mark.parametrize("shot", [(-375, 0, 0), (-350, -150, 335), (-300, -75, 335), (350, -150, 205)])
def test_a_blade_that_beats_the_walk_calls_for_the_dash(shot):
    # At 0.1 s a decision. With the speed of the shorter lane these four seemed to leave time to walk.
    policy = warm()
    policy._decision_seconds = 0.1
    assert policy._shot_threats({"shots": [row(*shot)]}, (0, 0))[1:] == (True, True)


@pytest.mark.parametrize("direction, length", [(0, 160.5), (90, 88.5)])
def test_its_arrival_is_that_of_its_front_at_its_own_speed(direction, length):
    # The middle to the front, 4 units and the rounding, and his own half length on that axis.
    assert _shot_zone(row(0, 0, direction), _SHOT_LOOKAHEAD).arrives(length + 350) == pytest.approx(0.5, abs=0.001)


def test_he_does_not_walk_into_its_way():
    base = act(warm(enemy=(0, -700)), enemy=(0, -700))
    assert base[:2] == (3, IDLE)
    assert act(warm(enemy=(0, -700)), row(-200, -175, 0), enemy=(0, -700))[0] not in (2, 3, 4)


def test_a_blade_gone_by_or_far_changes_nothing():
    base = act(warm())
    for shot in (row(500, 0, 0), row(-900, 0, 0), row(-150, 350, 0)):
        assert act(warm(), shot) == base


def test_a_dash_may_land_where_the_blade_will_have_gone_by():
    """It flies on 140 units before he lands; a walk goes by where it is now (Codex, late review of 290)."""
    policy = HeuristicPolicy()
    policy._shot_zones = [_shot_zone(row(0, 0, 0), _SHOT_LOOKAHEAD)]
    here = (-80.0, 260.0)  # beside its tail; the dash up lands in its lane, behind it
    assert LavaView.end(here, 3, policy.config.dash_distance)[1] == pytest.approx(-40)
    assert _shot_zone(row(0, 0, 0), _SHOT_LOOKAHEAD).clearance((-80, -40), (-80, -40)) < 1
    assert not policy._enters_shot(here, 3, DASH)
    assert policy._enters_shot((200.0, 260.0), 3, DASH)  # it arrives there with him
