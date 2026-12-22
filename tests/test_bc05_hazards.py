"""Visible Asphodel attacks, on synthetic scenes and local live059 frames."""
import json
import math
import os
from pathlib import Path

import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import COMBAT_GUARD_STEP, LavaView, lava_escape_zones
from agent.env.observations import nearest_units, unit_position
from agent.macro import planner
from agent.policy.heuristic import HeuristicPolicy
from test_asphodel_crossings import island_grid

DIVE_POSE = "Enemy_BloodlessGrenadierSelfDestruct_Charge"
SPREAD_POSE = "EnemyWretchCasterAttackCharge_SpreadShot"


def scene(*enemies):
    return {"room": {"name": "B_Test", "combat": True},
            "hero": {"x": 0, "y": 0, "hp": 40}, "enemies": list(enemies)}


def dive(**fields):
    return dict({"id": 1, "name": "BloodlessSelfDestruct", "x": -425, "y": 0, "angle": 0,
                 "windup": {"name": DIVE_POSE, "ago": 0.0}}, **fields)


def spread(**fields):
    return dict({"id": 2, "name": "SpreadShotUnit", "x": -250, "y": 0, "angle": 0,
                 "windup": {"name": SPREAD_POSE, "ago": 0.24}}, **fields)


def test_dive_walks_before_release_and_retains_offset_blast():
    enemy = dive()
    obs = scene(enemy)
    policy = HeuristicPolicy(infer_stalls=False)
    move, button, _ = policy.act(obs)
    assert move and button == IDLE
    blast, = policy._asphodel_zones
    assert blast.origin == pytest.approx((-275, 0))
    assert math.dist((0, 0), unit_position(enemy)) > 340
    end = LavaView.end((0, 0), move, 54)
    assert blast.clearance(end, end) > blast.clearance((0, 0), (0, 0))
    enemy.pop("windup")
    enemy["firedAgo"] = 0.01
    policy.act(obs)
    assert len(policy._asphodel_blasts) == 1
    enemy["firedAgo"] = 0.5
    obs["elapsed_frames"] = 10
    policy.act(obs)
    assert not policy._asphodel_zones


@pytest.mark.parametrize("release", [False, True])
def test_dive_guard_bridges_one_missing_sample_and_then_releases_or_expires(release):
    enemy = dive(windup={"name": DIVE_POSE, "ago": 0.77})
    obs = dict(scene(enemy), elapsed_frames=1)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)
    enemy.pop("windup")
    policy.act(obs)
    assert policy._dive_charges and policy._asphodel_zones
    assert not policy._asphodel_blasts

    if release:
        enemy["firedAgo"] = 0.05
        policy.act(obs)
        assert not policy._dive_charges
        assert len(policy._asphodel_blasts) == 1
        enemy["firedAgo"] = 0.10
        policy.act(obs)
        assert len(policy._asphodel_blasts) == 1
    else:
        obs["elapsed_frames"] = 2
        policy.act(obs)
        assert not policy._dive_charges and not policy._asphodel_zones
        enemy["firedAgo"] = 0.05
        policy.act(obs)
        assert not policy._asphodel_blasts


def test_dive_preserves_immediate_fuse_escape():
    enemy = dive(x=-250)
    obs = scene(enemy)
    obs["breakables"] = [{"name": "BlastCubeFused", "id": 3, "x": -120, "y": 0,
                          "fusing": True}]
    policy = HeuristicPolicy(infer_stalls=False)
    move, button, _ = policy.act(obs)
    assert button == DASH
    near, far = policy._lava_view.landing_span((0, 0), move, policy.config.dash_distance)
    assert near[0] > 0 and far[0] > near[0]


def test_dive_holds_when_walls_block_every_exit(monkeypatch):
    enemy = dive(x=-210)
    obs = scene(enemy)
    policy = HeuristicPolicy(infer_stalls=False)
    # Synthetic known wall map leaving only a tiny dry, walkable pocket.
    def rectangle(x1, y1, x2, y2, ident):
        return {"id": ident, "vertices": [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]}

    grid = planner.RoomGrid({
        "blocking_polygons": [rectangle(-1000, -1000, 1000, -25, 1),
                              rectangle(-1000, 25, 1000, 1000, 2),
                              rectangle(-1000, -25, -25, 25, 3),
                              rectangle(25, -25, 1000, 25, 4)],
        "gap_polygons": [], "lava_polygons": [],
        "anchors": {10: (0, 0)},
    })
    obs["doors"] = [{"id": 10, "x": 0, "y": 0}]
    monkeypatch.setattr(planner, "load", lambda room: grid)
    assert tuple(policy.act(obs)[:2]) == (0, IDLE)


def test_fans_keep_separate_release_bearings_and_expire():
    first = spread()
    second = spread(id=3, x=0, y=-250, angle=-90)
    obs = scene(first, second)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)
    assert any(zone.clearance((0, 0), (0, 0)) < 1 for zone in policy._asphodel_zones)
    for enemy in (first, second):
        enemy.pop("windup")
        enemy["firedAgo"] = 0.02
    policy.act(obs)
    assert len(policy._spread_shots) == 2
    first.update(angle=180, firedAgo=0.12)
    obs["enemies"] = [first]
    policy.act(obs)
    assert [axis for _, axis, _ in policy._spread_shots] == [0, -math.pi / 2]
    old_lanes = policy._asphodel_zones[:]
    obs["elapsed_frames"] = 40
    policy.act(obs)
    assert policy._asphodel_zones != old_lanes  # the shots have moved away from the muzzle
    obs["enemies"] = []
    obs["elapsed_frames"] = 80
    policy.act(obs)
    assert not policy._spread_shots


def test_fan_retains_last_drawn_bearing_only_for_bounded_gap():
    enemy = spread()
    obs = dict(scene(enemy), elapsed_frames=1)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)
    lanes = policy._asphodel_zones
    enemy.update(windup=None, angle=180)
    policy.act(obs)
    gap_lanes = policy._asphodel_zones
    assert len(gap_lanes) == 5
    assert [zone.normals for zone in gap_lanes] == [zone.normals for zone in lanes]
    assert gap_lanes[0].forward_reach > lanes[0].forward_reach
    obs["elapsed_frames"] = 2
    policy.act(obs)
    assert not policy._asphodel_zones


def test_elite_spreader_charges_for_half_a_second_and_tracks_three_five_pellet_releases():
    enemy = spread(name="SpreadShotUnitElite", x=-160, windup={"name": SPREAD_POSE, "ago": 0.25})
    obs = dict(scene(enemy), elapsed_frames=1)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)
    lanes = policy._asphodel_zones
    assert len(lanes) == 5
    assert all(zone.forward_reach == pytest.approx(70 + 450 * 0.25) for zone in lanes)
    enemy["windup"]["ago"] = 0.49
    obs["elapsed_frames"] = 5
    policy.act(obs)
    assert len(policy._asphodel_zones) == 5
    enemy.pop("windup")
    for release in range(3):
        enemy["firedAgo"] = 0.02
        obs["elapsed_frames"] = 1
        policy.act(obs)
        assert len(policy._spread_shots) == release + 1
        assert sum(zone.clearance((0, 0), (0, 0)) < 1 for zone in policy._asphodel_zones) >= 1
        if release < 2:
            enemy["firedAgo"] = 0.27
            obs["elapsed_frames"] = 5
            policy.act(obs)
            assert len(policy._spread_shots) == release + 1
    launches = [launch for _, _, launch in policy._spread_shots]
    assert [b - a for a, b in zip(launches, launches[1:])] == pytest.approx([0.3, 0.3], abs=0.02)


def test_safe_island_crossing_can_proceed_while_volley_moves_away(monkeypatch):
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)
    enemy = spread(x=425, y=12.5, angle=0, windup=None, firedAgo=0.02)
    obs = scene(enemy)
    obs["hero"].update(x=-18, y=12.5, castAmmo=0)
    obs["doors"] = [{"id": 10, "x": 425, "y": 12.5}]
    policy = HeuristicPolicy(infer_stalls=False)
    for step in range(30):
        enemy["firedAgo"] = 0.02 + step * 0.05
        obs["elapsed_frames"] = 1
        move, button, _ = policy.act(obs)
        if button == DASH:
            assert move == 1 and policy._spread_shots
            assert policy._lava_view.dash_clear((-18, 12.5), move, policy.config.dash_distance)
            break
    else:
        pytest.fail("the outbound volley blocked a certified crossing")


def test_death_lob_survives_source_loss_and_is_cleared_on_room_change():
    dying = dive(x=-60, hpFrac=0.06, windup=None)
    shooter = spread(x=-310)
    obs = scene(dying, shooter)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)
    obs["enemies"] = [shooter]
    move, button, _ = policy.act(obs)
    assert move and button != ATTACK
    (blast, expires), = policy._asphodel_blasts
    assert blast.origin == unit_position(dying)
    policy.act(obs)
    assert policy._asphodel_blasts == [(blast, expires)]
    obs["room"]["depth"] = 1
    policy.act(obs)
    assert not policy._asphodel_blasts


@pytest.fixture(scope="module")
def frames():
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    log = runtime / "logs" / "session059.jsonl"
    grid = planner.load("B_Combat05", runtime / "geometry")
    if not log.is_file() or grid is None:
        pytest.skip("requires live059 observations and B_Combat05 geometry")
    spans = [(731, 756), (1288, 1313), (1341, 1345), (1660, 1665), (1686, 1690),
             (1775, 1779), (1790, 1794), (42792, 42837), (43340, 43356),
             (43712, 43729), (45284, 45289), (45415, 45419)]
    observations = {}
    with log.open() as stream:
        for line in stream:
            row = json.loads(line[line.index("{"):])
            frame = row.get("f", 0)
            if frame > spans[-1][1]:
                break
            if row["k"] == "obs" and any(start <= frame <= end for start, end in spans):
                observations[frame] = row["d"]["obs"]
    return grid, observations


@pytest.mark.parametrize(("start", "check", "kind"),
                         [(731, 754, "fan"), (1288, 1311, "fan"),
                          (42792, 42794, "lob"), (42818, 42820, "lob"),
                          (43340, 43340, "dive"), (43340, 43356, "release"),
                          (43712, 43712, "dive"), (1660, 1663, "dive"),
                          (45284, 45287, "dive"), (45415, 45418, "dive")])
@pytest.mark.usefixtures("open_view")
def test_recorded_dry_escape(frames, monkeypatch, start, check, kind):
    grid, observations = frames
    monkeypatch.setattr(planner, "load", lambda room: grid)
    policy = HeuristicPolicy(infer_stalls=False)
    previous = None
    for frame in range(start, check + 1):
        if frame in observations:
            obs = dict(observations[frame], elapsed_frames=frame - previous if previous else 0)
            move, button, _ = policy.act(obs)
            previous = frame
    assert previous == check and move and policy.reflex_movement
    if kind == "fan":
        assert policy._spread_shots
    elif kind == "release":
        assert policy._asphodel_blasts and not policy._dive_charges
    elif kind == "lob":
        assert policy._asphodel_blasts
        assert all(unit_position(enemy) != policy._asphodel_blasts[0][0].origin
                   for enemy in obs["enemies"])
    else:
        assert policy._dive_charges
    view = policy._lava_view
    assert view.grid is grid
    start = unit_position(obs["hero"])
    zones = policy._asphodel_zones
    assert any(zone.clearance(start, start) < 1 for zone in zones)
    if button == DASH:
        near, end = view.landing_span(start, move, policy.config.dash_distance)
        assert view.dash_clear(start, move, policy.config.dash_distance)
        assert view.landing_clear(near, end)
    else:
        end = view.end(start, move, COMBAT_GUARD_STEP)
        assert view.walk_clear(start, view.end(start, move, 54), end)
    assert view.terrain_clear(start, end)
    assert grid.zones_clear(start, end, lava_escape_zones(obs), escape=True, tight=True)


@pytest.mark.parametrize(("gap", "ident", "kind", "release"),
                         [(1663, 1000010, "dive", True), (45287, 1000003, "dive", True),
                          (45418, 1000003, "dive", False), (1344, 1000004, "fan", True),
                          (1689, 1000009, "fan", True), (1778, 1000009, "fan", True),
                          (1793, 1000006, "fan", True)])
def test_real_cue_gap_is_guarded(frames, gap, ident, kind, release):
    _, observations = frames
    policy = HeuristicPolicy(infer_stalls=False)
    for frame in range(gap - 3, gap + 2):
        obs = dict(observations[frame], elapsed_frames=1)
        hero = obs["hero"]
        targets = nearest_units(hero, obs["enemies"])
        # Isolate the source so another volley cannot mask missing coverage.
        targets = [row for row in targets if row[3]["id"] == ident]
        policy._observe_frame(obs)
        zones, _ = policy._asphodel_threats(unit_position(hero), obs, targets)
        if frame == gap:
            _, _, _, source = targets[0]
            assert not source.get("windup") and source.get("firedAgo") is None
            if kind == "dive":
                assert len(zones) == 1 and zones[0].y_scale == 0.8
                assert zones[0].clearance(unit_position(hero), unit_position(hero)) < 1
            else:
                assert policy._spread_charges
                assert zones and all(zone.normals for zone in zones)
        elif frame == gap + 1 and release:
            assert targets[0][3]["firedAgo"] <= 0.06
            if kind == "dive":
                assert len(policy._asphodel_blasts) == 1 and not policy._dive_charges
            else:
                assert len(policy._spread_shots) == 1 and not policy._spread_charges
        elif frame == gap + 1:
            assert hero["dead"] and not targets and not policy._asphodel_blasts


def test_dire_spreader_steps_across_a_cone_and_gets_back_to_swings():
    enemy = spread(name="SpreadShotUnitMiniboss", x=-400, windup=None, firedAgo=0.12, los=True)
    obs = dict(scene(enemy), elapsed_frames=2)
    obs["room"]["name"] = "B_MiniBoss02"
    obs["hero"]["angle"] = 180
    policy = HeuristicPolicy(infer_stalls=False)
    swings = []
    sidesteps = []

    # Apply walking decisions on dry ground and feed back the resulting pose
    # while the visible firing cue ages. Attacks are planted for this fixture.
    for decision in range(9):
        move, button, _ = policy.act(obs)
        hero = obs["hero"]
        position = hero["x"], hero["y"]
        if button == ATTACK:
            swings.append(decision)
        if move and button == IDLE:
            end = LavaView.end(position, move, 54)
            if move in (4, 6) and math.dist(end, (-400, 0)) < math.dist(position, (-400, 0)):
                sidesteps.append(decision)
            hero["x"], hero["y"] = end
            hero["angle"] = (move - 1) * 45
        enemy["firedAgo"] += 0.1

    assert swings and swings[0] <= 4
    assert len(swings) >= 2 and swings[1] - swings[0] <= 5
    assert any(swings[0] < step < swings[1] for step in sidesteps)
    assert policy._circle_volleys
    assert not policy._asphodel_zones  # the estimate never joins the hard ranged veto


def test_dire_spreader_can_swing_during_a_late_drawn_charge():
    enemy = spread(name="SpreadShotUnitMiniboss", x=-80, los=True,
                   windup={"name": SPREAD_POSE, "ago": 0.48})
    obs = scene(enemy)
    obs["room"]["name"] = "B_MiniBoss02"
    policy = HeuristicPolicy(infer_stalls=False)
    assert policy.act(obs)[1] == ATTACK


def _circle_policy_at(enemy):
    obs = dict(scene(enemy), elapsed_frames=2)
    obs["room"]["name"] = "B_MiniBoss02"
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)  # builds the per-decision lava view and cone estimates
    policy.reflex_movement = policy._hold_spawn_position = False
    policy._sword_chain = None
    return policy, obs


def test_circle_step_keeps_a_safe_hold():
    # No drawn cue: a hold out of reach is not turned into an approach (148c review).
    enemy = spread(name="SpreadShotUnitMiniboss", x=-600, windup=None, los=True)
    policy, obs = _circle_policy_at(enemy)
    hero = obs["hero"]
    assert policy._circle_step(obs, (hero["x"], hero["y"]), 0, IDLE, None) == 0
    assert not policy.reflex_movement


def test_circle_step_leaves_vetted_reflex_holds_alone():
    enemy = spread(name="SpreadShotUnitMiniboss", x=-400, windup=None, firedAgo=0.12, los=True)
    policy, obs = _circle_policy_at(enemy)
    hero = obs["hero"]
    for flag in ("reflex_movement", "_hold_spawn_position"):
        policy.reflex_movement = policy._hold_spawn_position = False
        setattr(policy, flag, True)
        assert policy._circle_step(obs, (hero["x"], hero["y"]), 0, IDLE, None) == 0
