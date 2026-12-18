"""Ram avoidance using visible poses from live085b C_Combat08."""

import math
import os
from pathlib import Path

import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import COMBAT_GUARD_STEP, combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy


def chariot(x, y, angle, age=None, ident=2):
    enemy = {"name": "Chariot", "id": ident, "x": x, "y": y, "angle": angle, "los": True}
    if age is not None:
        enemy["windup"] = {"name": "ChariotAttackCharge", "kind": "pose", "ago": age}
    return enemy


def scene(hero, *enemies, room="C_Combat08"):
    x, y, angle = hero
    return {"room": {"name": room, "depth": 28, "combat": True},
            "hero": {"x": x, "y": y, "angle": angle}, "enemies": list(enemies),
            "doors": [{"id": 535475, "x": 10925.8, "y": 14381.6},
                      {"id": 521262, "x": 10363.3, "y": 14096.6}],
            "elapsed_frames": 2}


def assert_crossing(move, hero, enemy):
    assert move
    dx, dy = hero[0] - enemy["x"], hero[1] - enemy["y"]
    mx, my = combat_direction(move - 1)
    assert abs(dx * my - dy * mx) >= 0.45 * math.hypot(dx, dy)
    assert dx * mx + dy * my >= -0.25 * math.hypot(dx, dy)


@pytest.mark.parametrize("hero,enemy", [
    ((9700.4, 16652.6, 179.9), chariot(9317.2, 16545.4, 323.9, 0.01)),  # frame 37829
    ((9617.6, 16528.1, 206.6), chariot(9362, 16662.4, 211.7, 0.01)),    # frame 37914
    ((9927.8, 16841.4, 247.7), chariot(9931.9, 16783.4, 301.8, 0.03, 1)),  # frame 37976
])
def test_windup_crosses_current_line_even_if_chariot_faces_away(monkeypatch, hero, enemy):
    monkeypatch.setattr(planner, "load", lambda _: None)
    move, button, _ = HeuristicPolicy(infer_stalls=False).act(scene(hero, enemy))
    assert button in (DASH, IDLE)
    assert_crossing(move, hero, enemy)


def test_recorded_windup_next_to_south_wall(monkeypatch):
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    grid = planner.load("C_Combat08", runtime / "geometry")
    if grid is None:
        pytest.skip("requires C_Combat08 geometry")
    monkeypatch.setattr(planner, "load", lambda _: grid)
    hero = (9250.9, 16960.8, 103.4)  # frame 38028, followed by the blocked down-dash
    enemy = chariot(9631.2, 16851.1, 199.8, 0.02)
    obs = scene(hero, enemy, chariot(9201.5, 16927.8, 264.2, ident=1))
    policy = HeuristicPolicy(infer_stalls=False)
    move, button, _ = policy.act(obs)
    _, _, (aligned, mirror) = policy._combat_approach.terrain_view(obs)
    assert aligned
    start = planner.transform(hero[:2], mirror)
    down_dash = planner.transform((hero[0], hero[1] + policy.config.dash_distance), mirror)
    assert not grid.terrain_step_clear(start, down_dash)
    assert button == IDLE
    assert_crossing(move, hero, enemy)
    dx, dy = combat_direction(move - 1)
    end = hero[0] + dx * COMBAT_GUARD_STEP, hero[1] + dy * COMBAT_GUARD_STEP
    assert grid.terrain_step_clear(start, planner.transform(end, mirror))


def test_keeps_moving_after_pose_loss_then_swings_when_chariot_stops(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)
    policy = HeuristicPolicy(infer_stalls=False)
    # The old policy requested an attack at 38040. The ram hit at 38041.
    windup = scene((9376.5, 17015.9, 90), chariot(9484.2, 16906.9, 207.4, 0.55))
    release = scene((9340.5, 16984.5, 153.4), chariot(9408.1, 16946.7, 214.5))
    assert policy.act(windup)[0]
    move, button, _ = policy.act(release)
    assert move and button in (DASH, IDLE)
    assert policy.reflex_movement

    # A stationary enemy in sword reach gives an opening again.
    stopped = scene((9224.1, 16946.7, 0), chariot(9408.1, 16946.7, 214.5))
    policy.act(stopped)
    _, button, _ = policy.act(stopped)
    assert button == ATTACK
    assert not policy.reflex_movement


def test_old_pose_cannot_extend_chase_into_a_new_room(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(scene((9376.5, 17015.9, 90), chariot(9484.2, 16906.9, 207.4, 0.55)))
    policy.act(scene((9340.5, 16984.5, 153.4), chariot(9408.1, 16946.7, 214.5), room="C_Combat06"))
    assert not policy._chariot_samples


def test_continued_motion_cannot_extend_the_chase_past_its_limit(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(scene((9376.5, 17015.9, 90), chariot(9484.2, 16906.9, 207.4, 0.55)))
    # The same visible Chariot is now close after the maximum 2.5 s from
    # first wind-up. Normal combat can resume even if it moved in between.
    after = scene((9224.1, 16946.7, 0), chariot(9408.1, 16946.7, 214.5))
    after["elapsed_frames"] = 44
    assert policy.act(after)[1] == ATTACK
    assert not policy.reflex_movement
