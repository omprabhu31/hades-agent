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

FURY_KINDS = sorted(kind for kind in VISIBLE_AGE if kind.startswith("HarpyLightning"))  # rocks: test_rockfall_dodge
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

@pytest.mark.parametrize("kind", FURY_KINDS)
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
        warning("GrenadierWeaponMiniboss", x, y, 0.4),
        warning("GrenadierWeapon", x, y, 0.19),  # before its marker is drawn (handoff 306)
        warning("GrenadierWeapon", x, y, 2.6),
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

@pytest.mark.parametrize("kind", FURY_KINDS)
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


@pytest.mark.parametrize("kind", FURY_KINDS)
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


@pytest.mark.parametrize("kind", FURY_KINDS)
def test_hero_still_attacks_when_no_circle_threatens(kind):
    obs = frame(kind, boss=(HERO[0] + 120, HERO[1]))
    baseline = HeuristicPolicy(infer_stalls=False).act(deepcopy(obs))
    assert baseline[1] == ATTACK
    # A drawn circle well away from the hero and his swing.
    obs["groundWarnings"] = [warning(kind, HERO[0] - 700, HERO[1] + 300, 0.5)]
    assert tuple(HeuristicPolicy(infer_stalls=False).act(obs)) == tuple(baseline)


# -- round 2 (reviews of 375cfac) ---------------------------------------------

def test_gate_ages_follow_the_clip_measurements():
    # Strict method throughout (lead decision): the latest age the clear ring
    # could have, given the alignment uncertainty, rounded up to 0.05 s.
    # Megaera: first clear ring 0.22 s at offset 3.58 s, up to about 0.29 s at
    # the lowest offset that reading allows. Alecto: 0.20 s plus 0.07 s.
    # Tisiphone: 0.23 s plus 0.08 s.
    assert {kind: VISIBLE_AGE[kind] for kind in FURY_KINDS} == {
        "HarpyLightning": 0.30, "HarpyLightningAlecto": 0.30,
        "HarpyLightningTisiphone": 0.35}


def cross_volley(age=0.65):
    """Codex's repro: centres at (0, 0), (0, 408) and (425, 204) from the
    hero; the volley's anchor 204 units south, Megaera to the north."""
    kind = "HarpyLightning"
    x, y = HERO
    obs = frame(kind, boss=(x, y - 700))
    centres = ((x, y), (x, y + 408), (x + 425, y + 204))
    rows = [warning(kind, cx, cy, age) for cx, cy in centres]
    return obs, rows, centres


def test_cross_volley_south_circle_is_in_the_camera_gate():
    obs, rows, _ = cross_volley()
    view = combat._policy_view(snapshot(obs, rows))
    assert len(view["groundWarnings"]) == 3  # 408 south is now inside the gate


def test_cross_volley_dash_never_lands_in_a_circle():
    obs, rows, centres = cross_volley()
    obs = combat._policy_view(snapshot(obs, rows))
    action = HeuristicPolicy(infer_stalls=False).act(obs)
    assert action[1] == DASH
    for fraction in (0.75, 1.0):
        end = end_of(action, HERO, 300 * fraction)
        assert all(strike(*c).clearance(end, end) >= 1 for c in centres)


def test_dash_never_lands_in_reach_of_a_circle_beyond_the_gate():
    # As the cross volley, with the southern circle just beyond the camera
    # gate: the env withholds it, and the landing inset keeps the dash out of
    # its strike ellipse all the same.
    kind = "HarpyLightning"
    x, y = HERO
    obs = frame(kind, boss=(x, y - 700))
    south = (x, y + CAMERA_HALF_HEIGHT + 1)
    centres = ((x, y), south, (x + 425, y + 225))
    obs = combat._policy_view(snapshot(obs, [warning(kind, cx, cy, 0.65) for cx, cy in centres]))
    assert [(row["x"], row["y"]) for row in obs["groundWarnings"]] == [centres[0], centres[2]]
    action = HeuristicPolicy(infer_stalls=False).act(obs)
    assert action[1] == DASH
    # The 1.3 overshoot too (review of fc52acb): north and south both clear
    # the drawn circles, and north's overshoot lands farther from them.
    for fraction in (0.75, 1.0, 1.3):
        end = end_of(action, HERO, 300 * fraction)
        assert all(strike(*c).clearance(end, end) >= 1 for c in centres)


def test_dash_landing_respects_the_off_screen_inset():
    from agent.env.lightning import LANDING_HALF_HEIGHT
    kind = "HarpyLightning"
    x, y = HERO
    # Circles left and right of the hero: up or down are the only ways out.
    obs = frame(kind, boss=(x - 900, y))
    obs["groundWarnings"] = [warning(kind, x, y, 0.65)]
    action = HeuristicPolicy(infer_stalls=False).act(obs)
    assert action[1] == DASH
    for fraction in (0.75, 1.0):
        end = end_of(action, HERO, 300 * fraction)
        assert abs(end[1] - y) <= LANDING_HALF_HEIGHT + 1e-6


def witch_frame(with_witch):
    kind = "HarpyLightning"
    x, y = HERO
    obs = frame(kind, boss=(x - 900, y - 300))
    obs["groundWarnings"] = [warning(kind, x, y, 0.70)]
    if with_witch:
        obs["enemies"].append({"id": 2, "name": "LightRanged", "x": x + 500, "y": y, "angle": 180.0,
                               "los": True, "hpFrac": 1.0,
                               "windup": {"name": "EnemyWretchCasterAttackCharge", "ago": 0.1}})
    return obs


def test_witch_windup_does_not_keep_a_walk_the_strike_will_catch():
    alone = HeuristicPolicy(infer_stalls=False).act(witch_frame(False))
    assert alone[1] == DASH
    action = HeuristicPolicy(infer_stalls=False).act(witch_frame(True))
    assert action[1] == DASH
    for fraction in (0.75, 1.0, 1.3):
        end = end_of(action, HERO, 300 * fraction)
        assert strike(*HERO).clearance(end, end) >= 1
    # Not towards the charging Witch to the east.
    dx, _ = combat_direction(action[0] - 1)
    assert dx < math.sqrt(0.5)


def test_lightning_dash_never_turns_towards_the_witch():
    # The reflex heading (south) is blocked by a spike plate. The dash may
    # turn 45 degrees, but never to within 45 degrees of the charging Witch
    # (north-east here), as the reflex check requires of its own choices.
    x, y = HERO
    obs = witch_frame(True)
    obs["groundWarnings"][0].update(y=y - 100, age=0.65)
    obs["enemies"][1].update(x=x + 900, y=y - 300)
    obs["traps"] = [{"id": 1, "name": "SpikeTrap", "x": x, "y": y + 300, "disabled": False}]
    action = HeuristicPolicy(infer_stalls=False).act(obs)
    if action[1] == DASH:
        dx, dy = combat_direction(action[0] - 1)
        assert (900 * dx - 300 * dy) < math.hypot(900, 300) * math.sqrt(0.5) - 1e-6


def test_longer_dash_keeps_out_of_reach_of_a_circle_beyond_the_gate():
    # With a longer dash (a boon) a straight 400-unit dash south would land in
    # the strike ellipse of a circle centred just beyond the camera gate.
    from agent.policy.heuristic import HeuristicConfig
    kind = "HarpyLightning"
    x, y = HERO
    obs = frame(kind, boss=(x, y - 700))
    centres = ((x, y), (x, y + CAMERA_HALF_HEIGHT + 1))
    obs = combat._policy_view(snapshot(obs, [warning(kind, cx, cy, 0.65) for cx, cy in centres]))
    assert len(obs["groundWarnings"]) == 1
    action = HeuristicPolicy(HeuristicConfig(dash_distance=400.0), infer_stalls=False).act(obs)
    assert action[1] == DASH
    for fraction in (0.75, 1.0):
        end = end_of(action, HERO, 400 * fraction)
        assert all(strike(*c).clearance(end, end) >= 1 for c in centres)


def test_lightning_dash_is_taken_only_when_it_clears_the_circle():
    # The Witch's reflex walks across her line (west here). A dash that way
    # still lands inside the circle centred on the hero, and so do the
    # diagonals beside it, so the reflex walk stands rather than spending the
    # dash on a landing the strike still reaches.
    x, y = HERO
    obs = witch_frame(True)
    obs["groundWarnings"][0]["age"] = 0.65
    obs["enemies"][1].update(x=x, y=y + 500, angle=90.0)
    action = HeuristicPolicy(infer_stalls=False).act(obs)
    assert action[0]
    if action[1] == DASH:
        for fraction in (0.75, 1.0, 1.3):
            end = end_of(action, HERO, 300 * fraction)
            assert _RangedZone(HERO, _LIGHTNING_RADIUS, y_scale=0.5).clearance(end, end) >= 1


# -- round 3 (reviews of fc52acb) ---------------------------------------------

def add_witch(obs, dx, dy, angle):
    x, y = HERO
    obs["enemies"].append({"id": 2, "name": "LightRanged", "x": x + dx, "y": y + dy, "angle": angle,
                           "los": True, "hpFrac": 1.0,
                           "windup": {"name": "EnemyWretchCasterAttackCharge", "ago": 0.1}})
    return obs


def lands(action, centres, fractions=(0.75, 1.0, 1.3)):
    return [min(strike(*c).clearance(end, end) for c in centres)
            for end in (end_of(action, HERO, 300 * f) for f in fractions)]


def test_witch_reflex_dash_holds_its_own_heading_to_the_bolt_lane():
    # Codex P2-1: a late circle centred on the hero and a charging Witch 440
    # south whose bolt lane runs through him. The reflex walks south; a dash
    # that way would land in the lane at every fraction. No heading clears
    # both the lane and the circle, so the reflex stands.
    obs = add_witch(witch_frame(False), 0, 440, 180.0)
    policy = HeuristicPolicy(infer_stalls=False)
    action = policy.act(obs)
    assert policy._stall_windup is not None
    if action[1] == DASH:
        for fraction in (0.75, 1.0, 1.3):
            end = end_of(action, HERO, 300 * fraction)
            assert policy._stall_windup.clearance(end, end) >= 1
        dx, dy = combat_direction(action[0] - 1)
        assert dy < math.sqrt(0.5)  # not towards the Witch


def test_witch_reflex_dash_never_lands_in_a_second_circle():
    # Codex P2-2: circles aged 0.70 s on the hero and 400 south, Witch 500
    # east. South leaves the first circle for the second; north clears both.
    x, y = HERO
    obs = add_witch(witch_frame(False), 500, 0, 180.0)
    centres = ((x, y), (x, y + 400))
    obs["groundWarnings"] = [warning("HarpyLightning", cx, cy, 0.70) for cx, cy in centres]
    action = HeuristicPolicy(infer_stalls=False).act(obs)
    assert action[1] == DASH
    assert min(lands(action, centres)) >= 1


def test_dash_prefers_a_landing_range_inside_the_inset():
    # Codex P2-3, with a heading that keeps the whole landing range inside
    # the inset: a drawn circle 200 east of the hero, Megaera north, and a
    # circle 451 south the gate withholds. South clears the drawn circle, but
    # its 1.3 overshoot lands 61 from the withheld centre. A dash west or
    # south-west clears everything and keeps the overshoot inside the inset.
    from agent.env.lightning import LANDING_HALF_HEIGHT, LANDING_HALF_WIDTH
    kind = "HarpyLightning"
    x, y = HERO
    obs = frame(kind, boss=(x, y - 700))
    centres = ((x + 200, y), (x, y + CAMERA_HALF_HEIGHT + 1))
    obs = combat._policy_view(snapshot(obs, [warning(kind, cx, cy, 0.65) for cx, cy in centres]))
    assert len(obs["groundWarnings"]) == 1
    action = HeuristicPolicy(infer_stalls=False).act(obs)
    assert action[1] == DASH
    assert min(lands(action, centres)) >= 1
    end = end_of(action, HERO, 300 * 1.3)
    assert abs(end[0] - x) <= LANDING_HALF_WIDTH and abs(end[1] - y) <= LANDING_HALF_HEIGHT


def test_witch_reflex_searches_every_heading_before_walking():
    # Codex P2-4: Witch north-west facing 45 degrees, a hero-centred circle
    # aged 0.70 s. The reflex walk (north-west) needs about 0.44 s to leave
    # with 0.05 s left; the dashes beside it point at the Witch, but a dash
    # south clears the circle and the bolt lane at every fraction.
    x, y = HERO
    obs = add_witch(witch_frame(False), -500, -500, 45.0)
    policy = HeuristicPolicy(infer_stalls=False)
    action = policy.act(obs)
    assert action[1] == DASH
    assert min(lands(action, [HERO])) >= 1
    dx, dy = combat_direction(action[0] - 1)
    assert (-500 * dx - 500 * dy) < math.hypot(500, 500) * math.sqrt(0.5) - 1e-6
    if policy._stall_windup is not None:
        for fraction in (0.75, 1.0, 1.3):
            end = end_of(action, HERO, 300 * fraction)
            assert policy._stall_windup.clearance(end, end) >= 1


def test_witch_reflex_dash_needs_every_circle_clear_not_just_a_better_worst():
    # Codex P2-2 with the north escape blocked by a spike plate: the hero is
    # 10 south of one circle's centre and a second circle is centred 470
    # south. A dash south improves the worst clearance but its overshoot
    # lands 80 from the second centre; nothing else clears both circles, so
    # the reflex walk stands rather than dashing into the second circle.
    x, y = HERO
    obs = add_witch(witch_frame(False), 500, 0, 180.0)
    centres = ((x, y - 10), (x, y + 470))
    obs["groundWarnings"] = [warning("HarpyLightning", cx, cy, 0.70) for cx, cy in centres]
    obs["traps"] = [{"id": 1, "name": "SpikeTrap", "x": x, "y": y - 300, "disabled": False}]
    action = HeuristicPolicy(infer_stalls=False).act(obs)
    if action[1] == DASH:
        assert min(lands(action, centres)) >= 1


def test_reflex_dash_keeps_its_overshoot_inside_the_inset_when_it_can():
    # A Numbskull lunge 170 east draws a dash dodge south. With a circle drawn
    # elsewhere, a vertical overshoot could reach an unseen circle, so the
    # dodge turns to a heading whose whole landing range stays in the inset.
    from agent.env.lightning import LANDING_HALF_HEIGHT, LANDING_HALF_WIDTH
    x, y = HERO
    obs = frame("HarpyLightning", boss=(x - 900, y - 300))
    obs["enemies"].append({"id": 2, "x": x + 170, "y": y, "angle": 180.0, "los": True, "hpFrac": 1.0,
                           "windup": {"name": "EnemyWretchSwarmerAttackCharge", "ago": 0.0}})
    assert HeuristicPolicy(infer_stalls=False).act(deepcopy(obs))[1] == DASH
    obs["groundWarnings"] = [warning("HarpyLightning", x - 700, y + 300, 0.4)]
    action = HeuristicPolicy(infer_stalls=False).act(obs)
    assert action[1] == DASH
    dx, _ = combat_direction(action[0] - 1)
    assert dx < math.sqrt(0.5)  # still away from the lunge
    for fraction in (0.75, 1.0, 1.3):
        end = end_of(action, HERO, 300 * fraction)
        assert abs(end[0] - x) <= LANDING_HALF_WIDTH and abs(end[1] - y) <= LANDING_HALF_HEIGHT


@pytest.mark.parametrize("side", (1, -1))
def test_windup_reflex_dash_gives_way_when_it_lands_in_the_circle(side):
    # Antigravity review of 5d4ab22: a charging Thug 180 south (or north) of
    # a hero standing at the centre of a drawn circle draws a sideways dash
    # whose 0.75 landing is still in the strike ellipse. A dash directly away
    # from the Thug clears both the circle and the wind-up.
    x, y = HERO
    obs = frame("HarpyLightning", boss=(x - 900, y))
    obs["enemies"].append({"id": 2, "name": "HeavyMelee", "x": x, "y": y + 180 * side,
                           "angle": 90.0 if side > 0 else 270.0, "los": True, "hpFrac": 1.0,
                           "windup": {"name": "EnemyWretchThugAttackCharge", "ago": 0.35}})
    obs["groundWarnings"] = [warning("HarpyLightning", x, y, 0.70)]
    action = HeuristicPolicy(infer_stalls=False).act(obs)
    assert action[1] == DASH
    assert min(lands(action, [HERO])) >= 1


def test_in_inset_reflex_dash_still_gives_way_when_it_lands_in_the_circle():
    # Codex review of 5d4ab22: a Numbskull lunge 170 east draws a north-west
    # dash that stays inside the inset and improves clearance, but its 0.75
    # landing is still in the drawn circle (0.814). North clears it.
    x, y = HERO
    obs = frame("HarpyLightning", boss=(x - 900, y - 300))
    obs["enemies"].append({"id": 2, "x": x + 170, "y": y, "angle": 30.0, "los": True, "hpFrac": 1.0,
                           "windup": {"name": "EnemyWretchSwarmerAttackCharge", "ago": 0.0}})
    centre = (x - 240, y + 20)
    obs["groundWarnings"] = [warning("HarpyLightning", *centre, 0.70)]
    action = HeuristicPolicy(infer_stalls=False).act(obs)
    assert action[1] == DASH
    assert min(lands(action, [centre])) >= 1


def test_plate_blocked_reflex_through_the_camera_gate():
    # Codex P3 on 5d4ab22: the plate-blocked case with its second circle at
    # the edge of the camera gate, so both rows reach the policy through
    # _policy_view rather than being written into obs.
    x, y = HERO
    obs = add_witch(witch_frame(False), 500, 0, 180.0)
    obs["traps"] = [{"id": 1, "name": "SpikeTrap", "x": x, "y": y - 300, "disabled": False}]
    centres = ((x, y - 10), (x, y + CAMERA_HALF_HEIGHT))
    obs = combat._policy_view(snapshot(obs, [warning("HarpyLightning", cx, cy, 0.70) for cx, cy in centres]))
    assert len(obs["groundWarnings"]) == 2
    action = HeuristicPolicy(infer_stalls=False).act(obs)
    if action[1] == DASH:
        assert min(lands(action, centres)) >= 1
