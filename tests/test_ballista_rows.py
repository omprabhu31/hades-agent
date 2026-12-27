"""Elysium's ballista bolts drawn on screen: their rows and his lane (handoff 199)."""
import math

import pytest

from agent.env.actions import DASH, IDLE
from agent.env.navigation import LavaView
from agent.env.shot_view import TRAPS, WEAPONS
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _BALLISTA_SPEED, _SHOT_LOOKAHEAD, _shot_zone
from scripts import shot_probe_report as report
from tests.test_shot_view import Game, Grid, death, launch

BOLT = "ArcherTrapWeapon"


@pytest.fixture
def grid(monkeypatch):
    grid = Grid()
    monkeypatch.setattr(planner, "load", lambda _: grid)
    return grid


def bolt(**fields):
    return launch(**{"x": -900.0, "weapon": BOLT, "owner": 523544, **fields})


def row(x, y, direction):
    return {"kind": "ballista", "x": x, "y": y, "direction": direction, "age": 0.2}


def test_the_model_is_the_one_the_probe_report_scored():
    spec, weapon = report.WEAPONS[BOLT], TRAPS[BOLT]
    assert WEAPONS[BOLT] is weapon
    assert (weapon.barrel, weapon.speed, weapon.range, weapon.fuse) == (
        spec["barrel"], spec["speed"], spec["range"], spec["fuse"])
    assert weapon.lifetime == 8 and _BALLISTA_SPEED == weapon.speed


def test_a_row_tells_only_what_is_drawn(grid):
    rows = Game(bolt()).until(12)
    shown = [seen[0] for seen in rows.values() if seen]
    assert shown and all(set(row) == {"kind", "x", "y", "direction", "age"} and row["kind"] == "ballista"
                         for row in shown)
    assert all(row["x"] % 25 == 0 and row["direction"] % 10 == 0 for row in shown)
    for t, seen in rows.items():
        if seen:
            tip = -900 + 180 + 500 * (t - 10)
            assert abs(seen[0]["x"] - tip) <= 13 and -811 <= tip <= 811


def test_it_goes_with_its_death(grid):
    game = Game(bolt())
    game.deaths = [death(10.8, weapon=BOLT, owner=523544)]
    rows = game.until(12)
    assert rows[10.7] and not any(seen for t, seen in rows.items() if t >= 10.8)


def test_a_log_that_ends_during_a_long_flight_misses_no_death():
    fired, visits = {"t": 10.0}, []
    spec = report.WEAPONS[BOLT]
    assert not report.shot_should_have_ended(spec, {**fired, "weapon": BOLT}, visits, 17.0)[0]
    assert report.shot_should_have_ended(spec, {**fired, "weapon": BOLT}, visits, 18.5)[0]


def test_the_report_joins_a_flight_of_more_than_six_seconds():
    fired = {"t": 10.0, "volley": 3, "owner": 5, "weapon": BOLT, "projectile": BOLT}
    ended = {"t": 17.7, "volley": 3, "owner": 5, "weapon": BOLT, "name": BOLT}
    assert report.launch_matches_death(fired, ended)
    assert not report.launch_matches_death(fired, {**ended, "t": 18.2})
    witch = "LightRangedWeapon"
    assert not report.launch_matches_death({**fired, "weapon": witch, "projectile": witch},
                                           {**ended, "weapon": witch, "name": witch})


@pytest.mark.parametrize(("along", "side", "hit"), [
    # Logged hits, from the tip of the bolt, and the nearest passes that missed.
    (-216, -55, True), (-105, -58, True), (-12, 62, True), (49, 46, True), (18, 3, True),
    (0, 110, False), (0, -110, False), (-300, 0, False),
    (300, 0, True), (350, 0, False),  # half a second ahead
])
@pytest.mark.parametrize("direction", [0, 30, 210, 330])
def test_the_lane_covers_the_logged_hits(along, side, hit, direction):
    angle = math.radians(direction)
    point = (along * math.cos(angle) + side * math.sin(angle), -along * math.sin(angle) + side * math.cos(angle))
    zone = _shot_zone(row(0, 0, direction), _SHOT_LOOKAHEAD)
    assert (zone.clearance(point, point) < 1) is hit


def act(policy, *shots, enemy=(0, -160)):
    obs = {"room": {"name": "C_Combat13", "depth": 29, "combat": True},
           "hero": {"x": 0, "y": 0, "angle": 90, "hp": 100}, "hud": {}, "traps": [], "breakables": [], "doors": [],
           "enemies": [{"id": 7, "name": "ShadeSwordUnit", "x": enemy[0], "y": enemy[1], "angle": 270, "hpFrac": 1.0,
                        "los": True}],
           "elapsed_frames": 2, "shots": list(shots)}
    return tuple(map(int, policy.act(obs)))


def warm(**fields):
    policy = HeuristicPolicy()
    for _ in range(2):
        act(policy, **fields)
    return policy


@pytest.mark.parametrize("direction", [0, 30, 150, 330])
def test_he_steps_out_of_its_way(direction):
    angle = math.radians(direction)
    shot = row(round(-250 * math.cos(angle) / 25) * 25, round(250 * math.sin(angle) / 25) * 25, direction)
    move, button, _ = act(warm(), shot)
    assert move
    end = LavaView.end((0, 0), move, 300 if button == DASH else 105)
    zone = _shot_zone(shot, _SHOT_LOOKAHEAD)
    assert zone.clearance(end, end) > zone.clearance((0, 0), (0, 0))


def test_he_does_not_walk_into_its_way():
    # The enemy is beyond the lane; without the bolt he walks at it.
    base = act(warm(enemy=(0, -700)), enemy=(0, -700))
    assert base[:2] == (3, IDLE)
    shot = row(-100, -150, 0)
    assert act(warm(enemy=(0, -700)), shot, enemy=(0, -700))[0] not in (2, 3, 4)


def test_a_bolt_gone_by_or_far_changes_nothing():
    base = act(warm())
    assert act(warm(), row(500, 0, 0)) == base
    assert act(warm(), row(-700, 0, 0)) == base
    assert act(warm(), row(-150, 300, 0)) == base


def test_the_rounded_direction_counts_behind_the_tip_too():
    # Codex's review of 2780292: 190 behind the true tip and 59 beside the line.
    for true, rounded in ((333.5, 330), (206.5, 210)):
        angle = math.radians(true)
        for side in (-59, 59):
            point = (-190 * math.cos(angle) + side * math.sin(angle), 190 * math.sin(angle) + side * math.cos(angle))
            zone = _shot_zone(row(0, 0, rounded), _SHOT_LOOKAHEAD)
            assert zone.clearance(point, point) < 1


def test_the_arrival_uses_the_speed_of_the_bolt():
    policy, position = warm(), (141, -65)
    late = policy._shot_threats({"shots": [row(0, 0, 0)]}, position)[2]
    faster = policy._shot_threats({"shots": [{**row(0, 0, 0), "kind": "bolt"}]}, (141, -45))[2]
    assert not late and faster


def test_he_does_not_walk_back_through_a_bolt():
    policy = warm()
    policy._decision_seconds = 0.6
    policy._shot_zones = [_shot_zone(row(0, 0, 0), _SHOT_LOOKAHEAD)]
    assert policy._enters_shot((25, 0), 5)
    assert not policy._enters_shot((25, 60), 7)  # out to the side


def test_a_row_takes_the_place_of_the_bolt_followed_from_its_statue():
    policy = warm()
    trap = {"id": 100, "name": "ArcherTrap", "x": -400, "y": 0, "angle": 0}
    policy._archer_flights = {}
    policy._remember_archers({}, [trap | {"windup": {"name": "ArcherTrapPreAttack", "ago": 1.9}}])
    policy._game_now += 0.1
    fired = [trap | {"firedAgo": 0.0}]
    policy._remember_archers({}, fired)
    assert policy._archer_flights
    policy._remember_archers({"shots": [row(-225, 200, 0), row(-225, 0, 180)]}, fired)  # other bolts
    assert policy._archer_flights
    policy._remember_archers({"shots": [row(-225, 0, 0)]}, fired)
    assert not policy._archer_flights
    policy._remember_archers({}, fired)
    assert not policy._archer_flights


def test_a_spawn_walk_keeps_the_guard_while_a_bolt_is_near():
    # From here the walk is clear of the lane; 25 units on it is not.
    policy = HeuristicPolicy()
    obs = {"room": {"name": "C_Combat13", "depth": 29, "combat": True}, "hud": {}, "enemies": [], "traps": [],
           "hero": {"x": 0, "y": 0, "angle": 90, "hp": 100}, "breakables": [], "doors": [], "elapsed_frames": 2,
           "spawns": [{"id": 1, "x": 0, "y": -700}], "shots": [row(-125, -200, 0)]}
    policy.act(obs)
    assert policy.act(obs)[0] == 3
    assert policy.guarded_spawn_wait and policy.spawn_wait_ranged_clear((0, 0), 3)
    assert not policy.spawn_wait_ranged_clear((0, -25), 3)


def test_only_long_flights_get_a_longer_join_window():
    long = [name for name in report.WEAPONS if report.join_window({"weapon": name}) > report.KEEP_S]
    assert long == [BOLT, "SawTrapWeapon"]
