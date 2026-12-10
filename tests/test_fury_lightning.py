"""Drawn Fury lightning circles (handoff 091): the env gates and the step-off.

Rows come from the logging-only info.groundWarnings. Only rows whose ring the
session 071 clips show drawn by their age, centred in the camera view, reach
the policy view; the heuristic then walks out of the 300 x 150 strike ellipse
or, when late, dashes out with the shared landing guards.
"""

from copy import deepcopy
import math

import numpy as np
import pytest

from agent.bridge import BridgeMessage
from agent.env import combat
from agent.env.actions import ATTACK, DASH
from agent.env.lightning import CAMERA_HALF_HEIGHT, CAMERA_HALF_WIDTH, FUSE, VISIBLE_AGE, visible_lightning
from agent.env.navigation import combat_direction
from agent.env.observations import encode_observation
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _LIGHTNING_RADIUS, _RangedZone

FURIES = {
    "HarpyLightning": ("A_Boss01", "Harpy"),
    "HarpyLightningAlecto": ("A_Boss02", "Harpy2"),
    "HarpyLightningTisiphone": ("A_Boss03", "Harpy3"),
}
HERO = (6000.0, 4500.0)


@pytest.fixture(autouse=True)
def fixed_geometry(monkeypatch):
    # The reaction itself, independent of optional local room maps.
    monkeypatch.setattr(planner, "load", lambda *args, **kwargs: None)


def frame(kind, boss=(6400.0, 4500.0), hero=HERO, angle=0.0):
    room, name = FURIES[kind]
    return {
        "hero": {"x": hero[0], "y": hero[1], "angle": angle, "weapon": "SwordWeapon"},
        "room": {"name": room, "depth": 14, "combat": True},
        "enemies": [{"id": 7, "name": name, "x": boss[0], "y": boss[1], "angle": 180.0,
                     "boss": True, "los": True, "hpFrac": 0.7}],
    }


def warning(kind, x, y, age):
    return {"kind": kind, "x": x, "y": y, "age": age}


def snapshot(obs, rows):
    return combat._Snapshot(10, obs, BridgeMessage("obs", 10, {"obs": obs, "info": {"groundWarnings": rows}}, 0.0))


def end_of(action, start, stride):
    dx, dy = combat_direction(action[0] - 1)
    return start[0] + dx * stride, start[1] + dy * stride


def strike(x, y):
    """The 300 x 150 damage ellipse, without the policy's clearance."""
    return _RangedZone((x, y), 300.0, y_scale=0.5)


# -- env gates ---------------------------------------------------------------

@pytest.mark.parametrize("kind", sorted(VISIBLE_AGE))
def test_young_rows_never_reach_the_policy_view(kind):
    obs = frame(kind)
    gate = VISIBLE_AGE[kind]
    young = warning(kind, *HERO, round(gate - 0.01, 2))
    view = combat._policy_view(snapshot(obs, [young]))
    assert "groundWarnings" not in view

    drawn = dict(warning(kind, *HERO, gate), owner=12, volley=3)
    view = combat._policy_view(snapshot(obs, [young, drawn]))
    # Only kind, centre and age pass, never the bridge's bookkeeping.
    assert view["groundWarnings"] == [warning(kind, *HERO, gate)]


def test_off_camera_spent_and_other_rows_never_reach_the_policy_view():
    kind = "HarpyLightning"
    obs = frame(kind)
    x, y = HERO
    rows = [
        warning(kind, x + CAMERA_HALF_WIDTH + 1, y, 0.4),
        warning(kind, x - CAMERA_HALF_WIDTH - 1, y, 0.4),
        warning(kind, x, y + CAMERA_HALF_HEIGHT + 1, 0.4),
        warning(kind, x, y - CAMERA_HALF_HEIGHT - 1, 0.4),
        warning(kind, x, y, FUSE),
        warning("GrenadierWeapon", x, y, 0.4),
        {"kind": kind, "x": x, "y": y},
        warning(kind, x, y, True),
    ]
    assert "groundWarnings" not in combat._policy_view(snapshot(obs, rows))
    edge = warning(kind, x + CAMERA_HALF_WIDTH, y - CAMERA_HALF_HEIGHT, 0.4)
    assert combat._policy_view(snapshot(obs, rows + [edge]))["groundWarnings"] == [edge]
    # Without a visible hero position there is no camera to test against.
    assert visible_lightning([edge], {}) == []
    assert visible_lightning(None, obs["hero"]) == []


def test_obs_cannot_smuggle_rows_and_the_vector_ignores_them():
    obs = frame("HarpyLightningAlecto")
    obs["groundWarnings"] = [warning("HarpyLightningAlecto", *HERO, 0.01)]
    view = combat._policy_view(snapshot(obs, []))
    assert "groundWarnings" not in view
    drawn = warning("HarpyLightningAlecto", *HERO, 0.5)
    plain = frame("HarpyLightningAlecto")
    assert combat._policy_view(snapshot(plain, [drawn]))["groundWarnings"] == [drawn]
    assert "groundWarnings" not in plain  # the visible obs itself is untouched
    np.testing.assert_array_equal(encode_observation(plain), encode_observation(frame("HarpyLightningAlecto")))


# -- heuristic -----------------------------------------------------------------

@pytest.mark.parametrize("kind", sorted(VISIBLE_AGE))
def test_drawn_circle_is_walked_out_of_along_the_short_axis(kind):
    obs = frame(kind)
    # Inside, off centre along the short axis, so the walk fits the fuse.
    obs["groundWarnings"] = [warning(kind, HERO[0], HERO[1] + 60, VISIBLE_AGE[kind])]
    policy = HeuristicPolicy(infer_stalls=False)
    action = policy.act(obs)
    dx, dy = combat_direction(action[0] - 1)
    assert action[0] and action[1] not in (DASH, ATTACK)
    assert abs(dy) > abs(dx) and dy < 0  # straight out through the near edge
    zone = _RangedZone((HERO[0], HERO[1] + 60), _LIGHTNING_RADIUS, y_scale=0.5)
    end = end_of(action, HERO, 54)
    assert zone.clearance(end, end) > zone.clearance(HERO, HERO)


@pytest.mark.parametrize("kind", sorted(VISIBLE_AGE))
def test_late_circle_is_dashed_out_of(kind):
    obs = frame(kind)
    obs["groundWarnings"] = [warning(kind, *HERO, 0.6)]
    action = HeuristicPolicy(infer_stalls=False).act(obs)
    assert action[1] == DASH
    for fraction in (0.75, 1.0):
        end = end_of(action, HERO, 300 * fraction)
        assert strike(*HERO).clearance(end, end) >= 1


def test_dash_landing_avoids_other_circles_and_traps():
    kind = "HarpyLightning"
    obs = frame(kind)
    # The struck circle under the hero, with circles above and below it as in
    # Megaera's cross and a spike plate to the west: the only clean landings
    # are east, away from the plate.
    x, y = HERO
    obs["groundWarnings"] = [warning(kind, x, y, 0.6), warning(kind, x, y - 204, 0.6),
                             warning(kind, x, y + 204, 0.6)]
    obs["traps"] = [{"id": 1, "name": "SpikeTrap", "x": x - 300, "y": y, "disabled": False}]
    obs["enemies"][0].update(x=x - 900, y=y)  # Meg out of sword range to the west
    action = HeuristicPolicy(infer_stalls=False).act(obs)
    assert action[1] == DASH
    end = end_of(action, HERO, 300)
    assert math.dist(end, (x - 300, y)) > 120
    assert all(strike(cx, cy).clearance(end, end) >= 1 for cx, cy in ((x, y), (x, y - 204), (x, y + 204)))


def test_mapped_wall_blocks_the_short_way_out(monkeypatch):
    kind = "HarpyLightningAlecto"
    obs = frame(kind)
    x, y = HERO
    grid = planner.RoomGrid({"anchors": {"1": (0, 0)}, "gap_polygons": [], "blocking_polygons": [
        {"vertices": [(x - 2000, y - 400), (x + 2000, y - 400), (x + 2000, y - 70), (x - 2000, y - 70)]}]})
    obs["groundWarnings"] = [warning(kind, x, y + 60, 0.3)]
    policy = HeuristicPolicy(infer_stalls=False)
    room = obs["room"]["name"], obs["room"]["depth"]
    monkeypatch.setattr(policy._combat_approach, "terrain_view", lambda _obs: (room, grid, (True, None)))
    assert grid.terrain_step_clear(HERO, (x, y + 100), include_lava=False)
    assert not grid.terrain_step_clear(HERO, (x, y - 100), include_lava=False)
    action = policy.act(obs)
    assert action[0]
    end = end_of(action, HERO, 300 if action[1] == DASH else 54)
    assert grid.terrain_step_clear(HERO, end, include_lava=False)


def test_overlapping_circles_are_both_left():
    kind = "HarpyLightningTisiphone"
    obs = frame(kind)
    x, y = HERO
    # Two circles of Tisiphone's line, 270 apart, the hero in their overlap.
    centres = ((x - 135, y), (x + 135, y))
    obs["groundWarnings"] = [warning(kind, cx, cy, 0.3) for cx, cy in centres]
    policy = HeuristicPolicy(infer_stalls=False)
    action = policy.act(obs)
    assert action[0] and action[1] != ATTACK
    dx, dy = combat_direction(action[0] - 1)
    assert abs(dy) > abs(dx)  # across the line, not along it into the other circle
    zones = [_RangedZone(c, _LIGHTNING_RADIUS, y_scale=0.5) for c in centres]
    end = end_of(action, HERO, 300 if action[1] == DASH else 54)
    assert min(z.clearance(end, end) for z in zones) > min(z.clearance(HERO, HERO) for z in zones)

    late = deepcopy(obs)
    for row in late["groundWarnings"]:
        row["age"] = 0.6
    action = HeuristicPolicy(infer_stalls=False).act(late)
    assert action[1] == DASH
    end = end_of(action, HERO, 300)
    assert all(strike(*c).clearance(end, end) >= 1 for c in centres)


@pytest.mark.parametrize("kind", sorted(VISIBLE_AGE))
def test_hero_still_attacks_when_no_circle_threatens(kind):
    obs = frame(kind, boss=(HERO[0] + 120, HERO[1]))
    baseline = HeuristicPolicy(infer_stalls=False).act(deepcopy(obs))
    assert baseline[1] == ATTACK
    # A drawn circle well away from the hero and his swing.
    obs["groundWarnings"] = [warning(kind, HERO[0] - 700, HERO[1] + 300, 0.5)]
    assert tuple(HeuristicPolicy(infer_stalls=False).act(obs)) == tuple(baseline)
