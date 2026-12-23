"""The timed dodge of a Spreader's pellets (handoff 188)."""
import math

import numpy as np
import pytest

from agent.env.actions import DASH
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _RangedZone
from agent.policy.pellet_timing import SPEED, TIMES, expected_hits, walk_path

STILL = walk_path((0, 0), (0.0, 0.0), 0.0)


def hits(*pellets, path=STILL):
    return float(expected_hits([path], pellets)[0])


def test_a_pellet_on_its_way_hits_a_stop_and_one_that_passes_does_not():
    assert hits((-150, 0, 0.0, 0.0)) == pytest.approx(1.0)
    assert hits((-150, 130, 0.0, 0.0)) == 0
    assert hits((150, 0, 0.0, 0.0)) == 0  # flying away
    assert hits() == 0


def test_direction_counts_upwards_as_in_the_game():
    assert hits((0, 150, math.pi / 2, 0.0)) == pytest.approx(1.0)
    assert hits((0, -150, math.pi / 2, 0.0)) == 0


def test_a_later_pellet_counts_less_and_one_beyond_the_horizon_not_at_all():
    near, far = hits((-150, 0, 0.0, 0.0)), hits((-330, 0, 0.0, 0.0))
    assert 0 < far < near
    assert hits((-SPEED * TIMES[-1] - 120, 0, 0.0, 0.0)) == 0


def test_a_fan_still_to_come_waits_at_the_muzzle():
    assert hits((-150, 0, 0.0, 0.0)) > hits((-150, 0, 0.0, 0.4)) > 0
    assert hits((-20, 0, 0.0, 2.0)) == 0  # the muzzle itself hurts nobody


def test_a_walk_behind_a_pellet_is_free_and_one_with_it_is_not():
    across = (0, 170, 0.0, 0.0)  # passes 170 below him, left to right
    down = walk_path((0, 0), (0.0, 1.0), 0.35)
    assert hits((300, *across[1:]), path=down) == 0      # already gone by
    assert hits((-100, *across[1:]), path=down) > 0.5    # arrives with him


# The policy

@pytest.fixture
def unmapped(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)


def scene(shots=(), room="B_Combat07", **fields):
    return {"room": {"name": room, "depth": 16, "combat": True}, "hero": {"x": 0, "y": 0, "angle": 0, "hp": 50},
            "enemies": [{"id": 1, "name": "SpreadShotUnit", "x": 1500, "y": 0, "angle": 180, "hpFrac": 1, "los": True}],
            "elapsed_frames": 2, "shots": [dict(kind="bolt", x=x, y=y, direction=d, age=0.0) for x, y, d in shots],
            **fields}


def act(*scenes, prepare=None):
    policy = HeuristicPolicy(infer_stalls=False)
    if prepare:
        prepare(policy)
    for obs in scenes:
        action = [int(value) for value in policy.act(obs)]
    return action, policy


# Two pellets about to hit him; lanes on every side that are late or gone by.
CROSSFIRE = [(-225, 0, 0), (0, -250, 270), (-275, 125, 0), (-275, -125, 0), (125, -275, 270), (-125, -275, 270)]


def test_he_does_not_stand_still_between_lanes(unmapped):
    (move, button, _), policy = act(scene(), scene(CROSSFIRE))
    assert move or button == DASH
    if button != DASH:
        angle = (move - 1) * math.pi / 4
        heading = math.cos(angle), -math.sin(angle)
        walks = [walk_path((0, 0), heading, seconds) for seconds in (0.1, 0.2, 0.35, 0.55, 0.8)]
        assert expected_hits(walks, policy._pellets).min() < expected_hits([STILL], policy._pellets)[0] - 0.1


def test_he_is_hit_less_over_a_whole_volley(unmapped):
    """Closed loop: two fans 25 degrees apart a pellet, from two sides."""
    def run(policy):
        x = y = 0.0
        met = set()
        pellets = [(ox + 70 * math.cos(math.radians(d)), oy - 70 * math.sin(math.radians(d)), d)
                   for ox, oy, axis in ((-450, 0, 0), (0, -450, 270)) for d in range(axis - 50, axis + 51, 25)]
        policy.act(scene())
        for step in range(14):
            t = step * 0.1
            rows = []
            for px, py, d in pellets:
                a = math.radians(d)
                rows.append((25 * round((px + SPEED * t * math.cos(a)) / 25),
                             25 * round((py - SPEED * t * math.sin(a)) / 25), 10 * round(d / 10) % 360))
            move, _, _ = (int(v) for v in policy.act(scene(rows, hero={"x": x, "y": y, "angle": 0, "hp": 50})))
            for tick in range(6):
                if move:
                    x += 9 * math.cos((move - 1) * math.pi / 4)
                    y -= 9 * math.sin((move - 1) * math.pi / 4)
                now = t + (tick + 1) / 60
                for i, (px, py, d) in enumerate(pellets):
                    a = math.radians(d)
                    dx, dy = x - px - SPEED * now * math.cos(a), y - py + SPEED * now * math.sin(a)
                    if abs(dx) < 60 and abs(dy) < 45:
                        met.add(i)
        return len(met)

    assert run(HeuristicPolicy(infer_stalls=False)) == 0


def test_a_lane_whose_pellet_is_far_does_not_move_him(unmapped):
    # In reach of the lane, but its pellet passes 90 beside him.
    (_, _, _), policy = act(scene(), scene([(-250, 75, 0)]))
    assert policy._pellets
    timed = float(expected_hits([STILL], policy._pellets)[0])
    assert timed < 0.5


def test_when_no_walk_helps_he_still_steps_out(unmapped):
    (move, button, _), _ = act(scene(), scene([(-25, 0, 0)]))
    assert move


def test_another_hazard_keeps_the_lanes_rule(unmapped, monkeypatch):
    """He must not wait in a blast because a stop meets no pellet."""
    called = []
    monkeypatch.setattr("agent.policy.heuristic.expected_hits",
                        lambda paths, pellets: called.append(1) or expected_hits(paths, pellets))
    blast = _RangedZone((0, 10), 150.0)
    real = HeuristicPolicy._asphodel_threats

    def with_blast(self, *args):
        zones, late = real(self, *args)
        return [*zones, blast], late

    act(scene(), scene([(-250, 0, 0)]))
    assert called
    called.clear()
    monkeypatch.setattr(HeuristicPolicy, "_asphodel_threats", with_blast)
    (move, _, _), _ = act(scene(), scene([(-250, 0, 0)]))
    assert not called and move


def test_the_timed_walk_does_not_enter_another_hazard(unmapped, monkeypatch):
    real = HeuristicPolicy._asphodel_threats
    zones = [_RangedZone((x, y), 80.0) for x, y in ((0, 150), (110, 110), (-110, 110))]
    monkeypatch.setattr(HeuristicPolicy, "_asphodel_threats",
                        lambda self, *args: ([*real(self, *args)[0], *zones], False))
    (move, button, _), _ = act(scene(), scene([(-250, -25, 0)]))
    assert move not in (6, 7, 8)


def test_only_asphodel_uses_it(unmapped):
    """Elsewhere the same sprite can be a Witch's bolt at another speed."""
    _, policy = act(scene(room="A_Combat05"), scene([(-200, 0, 0)], room="A_Combat05"))
    assert policy._shot_zones and not policy._pellets


def test_a_drawn_pellet_and_its_fan_count_once(unmapped):
    def prepare(policy):
        policy._spread_shots = [((-300.0, 0.0), 0.0, 0.0)]
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(scene())
    now = policy._game_now
    policy._spread_shots = [((-400.0, 0.0), 0.0, now)]
    out = 70 + SPEED * 0.1
    rows = [(25 * round((-400 + out * math.cos(math.radians(d))) / 25), 25 * round(-out * math.sin(math.radians(d)) / 25),
             10 * round(d / 10) % 360) for d in (-50, 0, 50)]
    policy.act(scene(rows))
    assert len(policy._pellets) == 5  # three rows, and the two pellets without one


def test_an_old_fan_without_rows_is_gone_only_if_others_are_drawn(unmapped):
    for shots, left in (([(900, 900, 0)], 1), ([], 5)):
        policy = HeuristicPolicy(infer_stalls=False)
        policy.act(scene())
        policy._spread_shots = [((-400.0, 0.0), 0.0, policy._game_now - 0.5)]
        policy.act(scene(shots))
        assert len(policy._pellets) == left


def test_malformed_rows_are_ignored(unmapped):
    for shots in (None, "x", [None, {}, {"kind": "bolt", "x": None, "y": 0, "direction": 0}]):
        _, policy = act(scene(), scene(shots=()) | {"shots": shots})
        assert policy._pellets == []
    assert np.isfinite(expected_hits([STILL], [(0, 0, 0.0, 0.0)])).all()
