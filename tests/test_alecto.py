"""Offline decisions from trimmed, visible Alecto bridge frames."""

from copy import deepcopy
import math

import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE, MOVEMENTS, SPECIAL
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy
from agent.macro import planner


def frame(hero, boss, cue=None):
    x, y, angle = hero
    bx, by, facing = boss
    enemy = {"id": 510595, "name": "Harpy2", "x": bx, "y": by,
             "angle": facing, "boss": True, "los": True, "hpFrac": 0.7}
    if cue:
        enemy["windup"] = {"kind": "pose", "name": cue[0], "ago": cue[1]}
    return {
        "hero": {"x": x, "y": y, "angle": angle, "weapon": "SwordWeapon"},
        "room": {"name": "A_Boss02", "depth": 14, "combat": True},
        "enemies": [enemy],
    }


def offset(action):
    assert action[0]
    return combat_direction(action[0] - 1)


@pytest.fixture(autouse=True)
def fixed_geometry(monkeypatch):
    # Evaluate the reaction itself independently of optional local room maps.
    monkeypatch.setattr(planner, "load", lambda *args, **kwargs: None)


def test_rage_spacing_and_short_pose_handoff():
    # live052c 128010, then the same positions after the pose disappears.
    obs = frame((5256, 4579.2, 0.1), (5307.2, 4575.7, 184), ("AlectoRageBuild_Start", 0.01))
    quiet = deepcopy(obs)
    del quiet["enemies"][0]["windup"]
    spacing = HeuristicPolicy(infer_stalls=False)
    assert offset(spacing.act(quiet))[0] < 0

    policy = HeuristicPolicy(infer_stalls=False)
    action = policy.act(obs)
    assert action[1] == DASH
    assert offset(action)[0] < 0

    # Reposition outside the close-range spacing, inside the wider rage reflex.
    quiet["hero"]["x"] -= 100
    assert offset(policy.act(quiet))[0] < 0


@pytest.mark.parametrize("hero,boss,cue", [
    # live052c 128205, 128645 and session055 2467, immediately before release.
    ((5258.9, 4464.7, 315), (5287.4, 4516.2, 166.3), ("Fury2BeamCharge", 0.48)),
    ((5362.4, 4645.1, 24.7), (5551, 4558.4, 204.8), ("AlectoWhipShotCharge", 1.0)),
    ((6053.5, 4847.6, 173.8), (5875.5, 4849.2, 359.6), ("Fury2LungeCharge", 0.69)),
])
def test_whips_and_lunge_guard_release(hero, boss, cue):
    obs = frame(hero, boss, cue)
    policy = HeuristicPolicy(infer_stalls=False)
    first = policy.act(obs)
    dx, dy = offset(first)
    zone, _, _ = policy._alecto_release
    point = hero[:2]
    end = point[0] + dx * 300, point[1] + dy * 300
    assert first[1] == DASH
    assert zone.clearance(end, end) > zone.clearance(point, point)

    del obs["enemies"][0]["windup"]
    second = policy.act(obs)
    assert policy.reflex_movement
    assert second[1] != DASH


def test_alecto_lightning_warning_moves_hero_and_leaves_on_expiry():
    # live052c 128568 and 128577, the circle is under stationary Zagreus.
    obs = frame((5362.4, 4645.1, 24.8), (5555.1, 4556.3, 219.7))
    warning = {"kind": "HarpyLightningAlecto", "x": 5362.4, "y": 4645.1, "age": 0.21}
    obs["groundWarnings"] = [warning]
    policy = HeuristicPolicy(infer_stalls=False)
    walking = policy.act(obs)
    dx, dy = offset(walking)
    assert abs(dy) > abs(dx)  # short axis of the floor ellipse
    assert walking[1] != ATTACK
    warning["age"] = 0.70
    assert policy.act(obs)[1] == DASH
    del obs["groundWarnings"]
    assert HeuristicPolicy().act(obs)[1] == ATTACK


@pytest.mark.parametrize("name,room", [("Harpy", "A_Boss01"), ("HeavyMelee", "A_Combat01")])
def test_alecto_state_does_not_change_other_rooms(name, room):
    # Drawn lightning circles count in every room since handoff 091
    # (tests/test_fury_lightning.py); only Alecto's pose state is room-bound.
    policy = HeuristicPolicy(infer_stalls=False)
    obs = frame((5362.4, 4645.1, 24.8), (5555.1, 4556.3, 219.7),
                ("AlectoWhipShotCharge", 1.0))
    policy.act(obs)
    obs["room"]["name"] = room
    obs["enemies"][0]["name"] = name
    del obs["enemies"][0]["windup"]
    assert tuple(policy.act(deepcopy(obs))) == tuple(HeuristicPolicy().act(obs))
    assert policy._alecto_release is None


@pytest.mark.parametrize("hero,boss,turn", [
    # live052c 128013, 128067 and 128133, with no active rage hold.
    ((5168.3, 4579.2, 180), (5307.2, 4575.7, 184), 1),
    ((5169.2, 4545.7, 180), (5302.7, 4573.4, 155.3), 1),
    ((4691.5, 4143.5, 333.4), (4570.2, 4082.9, 330), -1),
])
def test_alecto_spacing_allows_a_swing_from_any_facing(hero, boss, turn):
    policy = HeuristicPolicy(infer_stalls=False)
    obs = frame(hero, boss)
    # The press itself turns the hero to the cursor (handoff 119), so facing
    # away no longer costs a walk first.
    move, button, aim = policy.act(obs)
    assert (move, button) == (0, ATTACK)
    assert combat_direction(aim)[0] * turn > 0  # the swing goes her way
    assert not policy.reflex_movement


def test_alecto_spacing_allows_skirt_around_spike_trap():
    # live052c 128175, with the spike plate that blocks the eastward approach.
    obs = frame((4695.1, 4392.3, 0), (5333.5, 4523.9, 330))
    obs["traps"] = [{"id": 510490, "name": "SpikeTrap", "x": 4848.9, "y": 4299.3}]
    policy = HeuristicPolicy(infer_stalls=False)
    dx, dy = offset(policy.act(obs))
    assert dx == pytest.approx(0)
    assert dy > 0
    assert not policy.reflex_movement


def test_alecto_lunge_dash_before_short_release():
    # session056b 35223, one bridge sample before the lunge and rage beam hit.
    obs = frame((6040.9, 5060.2, 0), (5974.6, 5023.6, 340.2), ("Fury2LungeCharge", 0.43))
    obs["enemies"].append({"id": 1000001, "name": "PunchingBagUnit", "x": 5925.5,
                           "y": 5060.5, "angle": 357.8, "los": True, "hpFrac": 0.36})
    policy = HeuristicPolicy(infer_stalls=False)
    assert policy.act(obs)[1] == DASH


@pytest.mark.parametrize("age,replacement", [
    (0.05, None),
    (0.05, "AlectoRageBuild_Start"),
    (0.43, "AlectoRageBuild_Start"),
])
def test_alecto_clears_lane_when_charge_is_interrupted(age, replacement):
    # Model an interruption of the charge seen in session056b 35223.
    obs = frame((6040.9, 5060.2, 0), (5974.6, 5023.6, 340.2), ("Fury2LungeCharge", age))
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)
    assert policy._alecto_release is not None
    if replacement is None:
        del obs["enemies"][0]["windup"]
    else:
        obs["enemies"][0]["windup"] = {"kind": "pose", "name": replacement, "ago": 0.01}
    policy.act(obs)
    assert policy._alecto_release is None


def test_rage_spacing_covers_later_volleys_and_expires():
    # session058 109299 and 109327, with two rage hits at 109329.
    policy = HeuristicPolicy(infer_stalls=False)
    start = frame((5050.8, 5002.6, 206.6), (5211.9, 4604.9, 255.1),
                  ("AlectoRageBuild_Start", 0.01))
    policy.act(start)
    later = frame((5094.1, 4664.4, 153.4), (5211.9, 4604.9, 255.1))
    later["elapsed_frames"] = 28
    escape = policy.act(later)
    assert policy.reflex_movement
    assert escape[1] == DASH
    dx, dy = offset(escape)
    assert dx < 0 or dy > 0

    # Once the last volley has left the boss, ordinary 058 spacing resumes.
    later["elapsed_frames"] = 45
    later["hero"]["angle"] = 27
    assert policy.act(later)[1] == ATTACK


def test_point_blank_escape_releases_sword_without_a_sampled_rage_pose():
    # session059 80308, two frames before seven overlapping rage bolts hit.
    obs = frame((5710, 4554.7, 0), (5799.8, 4537.5, 177.6))
    policy = HeuristicPolicy(infer_stalls=False)
    action = policy.act(obs)
    assert offset(action)[0] < 0
    assert action[1] != ATTACK
    assert policy.reflex_movement


def spoke_clearance(hero, boss, action):
    move, button, _ = action
    x, y = hero[:2]
    if move:
        dx, dy = combat_direction(move - 1)
        stride = 300 if button == DASH else 54
        x += dx * stride
        y += dy * stride
    x, y = x - boss[0], y - boss[1]
    off = (math.degrees(math.atan2(-y, x)) - boss[2] + 18) % 36 - 18
    return math.hypot(x, y) * abs(math.sin(math.radians(off)))


def test_rage_spoke_walks_to_a_gap_after_the_pose_is_gone():
    # live074 fight 0, frames 10735 and 10738. The spacing guard would idle.
    boss = (5457.6, 3623.3, 317.8)
    start = frame((5693.4, 3863.8, 153.4), boss, ("AlectoRageBuild_Start", 0.55))
    hero = (5657, 3845.6, 153.4)
    later = frame(hero, boss)
    later["elapsed_frames"] = 3
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(start)
    assert spoke_clearance(hero, boss, (0, IDLE, 0)) < 45
    action = policy.act(later)
    assert action[0] and action[1] == IDLE
    assert spoke_clearance(hero, boss, action) >= 45


def test_rage_gap_refuses_an_approach_into_a_spoke():
    # live074 fight 0, frame 11144. The leftward approach enters a spoke.
    hero = (5467.1, 4393, 180)
    boss = (5020.6, 4324.5, 19.8)
    obs = frame(hero, boss, ("AlectoRageBuild_Start", 0.23))
    assert spoke_clearance(hero, boss, (0, IDLE, 0)) >= 45
    action = HeuristicPolicy(infer_stalls=False).act(obs)
    assert spoke_clearance(hero, boss, action) >= 45


def test_missing_rage_facing_keeps_the_spacing_guard():
    obs = frame((5622.8, 3828.5, 333.4), (5457.6, 3623.3, 317.8),
                ("AlectoRageBuild_Start", 0.18))
    del obs["enemies"][0]["angle"]
    action = HeuristicPolicy(infer_stalls=False).act(obs)
    assert tuple(action[:2]) == (0, IDLE)


def test_rage_spokes_follow_a_turn_after_the_build_pose():
    hero = (5300, 4000, 180)
    old_boss = (5000, 4000, 18)
    new_boss = (5000, 4000, 0)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(frame(hero, old_boss, ("AlectoRageBuild_Start", 0.1)))
    assert spoke_clearance(hero, old_boss, (0, IDLE, 0)) >= 45
    assert spoke_clearance(hero, new_boss, (0, IDLE, 0)) < 45
    action = policy.act(frame(hero, new_boss))
    assert action[0] and action[1] == IDLE
    assert spoke_clearance(hero, new_boss, action) >= 45


def test_rage_spokes_keep_facing_when_missing_then_clear_on_expiry():
    hero = (5300, 4000, 180)
    boss = (5000, 4000, 0)
    obs = frame(hero, boss, ("AlectoRageBuild_Start", 0.1))
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)
    del obs["enemies"][0]["angle"]
    action = policy.act(obs)
    assert action[0] and spoke_clearance(hero, boss, action) >= 45
    del obs["enemies"][0]["windup"]
    obs["elapsed_frames"] = 80
    policy.act(obs)
    assert policy._alecto_rage_spokes is None


def test_gap_walk_stall_does_not_carry_over_into_lunge():
    hero = (5300, 4000, 180)
    policy = HeuristicPolicy()
    move, _, _ = policy.act(frame(hero, (5000, 4000, 0), ("AlectoRageBuild_Start", 0.1)))
    assert move
    # The hero has not moved. Alecto begins charging away from the hero,
    # so the new ranged cue needs both the reflex and preferred-action passes.
    policy.act(frame(hero, (5000, 4000, 180), ("Fury2LungeCharge", 0.1)))
    assert policy._walk_cue == ("ranged", "A_Boss02", 14)
    assert move not in policy._failed_moves


def test_rage_gap_keeps_the_attack_when_the_walk_would_enter_a_spoke(monkeypatch):
    hero = (5467.1, 4393, 180)
    boss = (5020.6, 4324.5, 19.8)
    policy = HeuristicPolicy(infer_stalls=False)
    left = (MOVEMENTS.index("left"), ATTACK, 4)
    assert spoke_clearance(hero, boss, left) < 45
    monkeypatch.setattr(policy, "_choose_combat", lambda *args, **kwargs: left)
    action = policy.act(frame(hero, boss, ("AlectoRageBuild_Start", 0.23)))
    assert tuple(action) == (0, ATTACK, 4)


def test_rage_spoke_retries_failed_headings_when_terrain_is_unknown(monkeypatch):
    hero = (5300, 4000, 180)
    boss = (5000, 4000, 0)
    obs = frame(hero, boss, ("AlectoRageBuild_Start", 0.1))
    door = {"id": 10, "x": 6200, "y": 4000}
    obs["doors"] = [door]
    wall = {"id": 2, "vertices": [(5210, 3910), (5390, 3910), (5390, 4090), (5210, 4090)]}
    grid = planner.RoomGrid({"room": "A_Boss02", "blocking_polygons": [wall], "gap_polygons": [],
                             "anchors": {door["id"]: (door["x"], door["y"])}})
    monkeypatch.setattr(planner, "load", lambda *args, **kwargs: grid)
    policy = HeuristicPolicy()
    policy._walk_cue = ("ranged", "A_Boss02", 14, "rage spokes")
    # The sole untried walk approaches the core along the spoke.
    policy._failed_moves = set(range(1, len(MOVEMENTS))) - {MOVEMENTS.index("left")}
    action = policy.act(obs)
    assert policy._ranged_terrain_unknown
    assert action[0] in policy._failed_moves and action[1] == IDLE
    assert spoke_clearance(hero, boss, action) >= 45


def saw_sequence(pose_hero, pose_boss, age, hero, boss, frames):
    """The first decision that drew AlectoWhipShotCharge, then a later one."""
    return frame(pose_hero, pose_boss, ("AlectoWhipShotCharge", age)), {
        **frame(hero, boss), "elapsed_frames": frames}


def radial_step(hero, boss, action):
    dx, dy = combat_direction(action[0] - 1)
    return dx * (hero[0] - boss[0]) + dy * (hero[1] - boss[1])


@pytest.mark.parametrize("pose_hero,pose_boss,age,hero,boss,frames", [
    # live071 fight 1, frames 22035 and 22043: main held still 246 units
    # from her inside the departure guard; a saw hit followed.
    ((6353.6, 4121.5, 153.4), (6599.8, 4130.1, 116.8), 0.61,
     (6353.6, 4121.5, 153.4), (6599.8, 4130.1, 116.8), 8),
    # live074 fight 1, frames 104888 and 104932: main swung 215 units from
    # her 2.6 s after the pose; a saw hit followed.
    ((4719.5, 4686.5, 270), (5349.4, 4358.8, 203.9), 0.58,
     (4632.9, 4954.9, 174.2), (4419, 4933.1, 212.9), 44),
])
def test_saw_window_walks_instead_of_holding_or_swinging(pose_hero, pose_boss, age, hero, boss, frames):
    first, later = saw_sequence(pose_hero, pose_boss, age, hero, boss, frames)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(first)
    move, button, _ = policy.act(later)
    assert move
    assert button not in (ATTACK, SPECIAL, DASH)
    # Both start inside the 320-unit orbit radius, so the walk steps outwards.
    assert radial_step(hero, boss, (move,)) > 0


def test_saw_window_keeps_one_orbit_direction():
    first, later = saw_sequence((4719.5, 4686.5, 270), (5349.4, 4358.8, 203.9), 0.58,
                                (4632.9, 4954.9, 174.2), (4419, 4933.1, 212.9), 44)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(first)
    side = None
    for _ in range(5):
        policy.act(later)
        later["elapsed_frames"] = 2
        assert side in (None, policy._alecto_saw_side)
        side = policy._alecto_saw_side
    assert side


def test_saw_window_expires_and_the_swing_returns():
    # The same live074 positions after the pose's six-second window.
    first, later = saw_sequence((4719.5, 4686.5, 270), (5349.4, 4358.8, 203.9), 0.58,
                                (4632.9, 4954.9, 174.2), (4419, 4933.1, 212.9), 122)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(first)
    assert policy.act(later)[1] == ATTACK
    assert not policy._alecto_saw_side


def test_rage_hold_keeps_priority_over_the_saw_walk():
    # A rage build inside the saw window keeps 097's gap logic unchanged.
    hero, boss = (5300, 4000, 180), (5000, 4000, 18)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(frame(hero, boss, ("AlectoWhipShotCharge", 0.3)))
    rage = frame(hero, boss, ("AlectoRageBuild_Start", 0.1))
    rage["elapsed_frames"] = 10
    action = policy.act(rage)
    reference = HeuristicPolicy(infer_stalls=False)
    reference.act(frame(hero, boss))
    assert tuple(action) == tuple(reference.act(rage))


def saw_policy(hero, boss, *, age=0.5, infer_stalls=False):
    """A policy inside the saw window at the given positions, and its targets."""
    policy = HeuristicPolicy(infer_stalls=infer_stalls)
    policy.act(frame(hero, boss, ("AlectoWhipShotCharge", age)))
    obs = frame(hero, boss)
    enemy = obs["enemies"][0]
    targets = [(math.dist(hero[:2], boss[:2]), 0.0, 0.0, enemy)]
    return policy, obs, targets


def end_distance(hero, boss, move, stride=54.0):
    dx, dy = combat_direction(move - 1)
    return math.dist((hero[0] + dx * stride, hero[1] + dy * stride), boss[:2])


def test_saw_walk_never_closes_in_inside_the_orbit():
    # Codex, 100 round 1: at 215 units, with only an inward heading inside
    # the orbit cone passing the ranged guard, round 1 walked towards her.
    # At 10 degrees, heading 7 lies inside round 1's cone yet closes in.
    bearing = math.radians(10)
    hero, boss = (5000 + 215 * math.cos(bearing), 4000 - 215 * math.sin(bearing), 0), (5000, 4000, 0)
    policy, obs, targets = saw_policy(hero, boss)
    inward = [move for move in range(1, len(MOVEMENTS)) if end_distance(hero, boss, move) < 215]
    assert inward
    policy._ranged_walk_check = lambda move: move in inward
    move, button, _ = policy._alecto_saw_walk((0, IDLE, 0), obs, hero[:2], targets, [])
    assert not move or end_distance(hero, boss, move) > 215


def test_saw_walk_records_only_a_side_it_moves_along():
    hero, boss = (5215, 4000, 0), (5000, 4000, 0)
    policy, obs, targets = saw_policy(hero, boss)
    move, _, _ = policy._alecto_saw_walk((0, IDLE, 0), obs, hero[:2], targets, [])
    dx, dy = combat_direction(move - 1)
    rx, ry = 1.0, 0.0
    assert (-ry * dx + rx * dy) * policy._alecto_saw_side > 0
    assert end_distance(hero, boss, move) > 215


def test_saw_walk_guards_the_whole_decision_stride():
    # Codex, 100 round 1: a 0.3 s decision carries the hero 162 units, so
    # the walls are checked past that, not over the 105-unit guard step.
    hero, boss = (5215, 4000, 0), (5000, 4000, 0)
    policy, obs, targets = saw_policy(hero, boss)
    policy._decision_seconds = 0.3
    reaches = []
    policy._walk_clears_walls = lambda obs, position, move, reach: reaches.append(reach) or True
    move, _, _ = policy._alecto_saw_walk((0, IDLE, 0), obs, hero[:2], targets, [])
    assert move and reaches
    assert min(reaches) >= 540 * 0.3


def test_saw_walk_ignores_stale_failures_from_another_walk():
    # Antigravity, 100 round 1: failures left by an earlier lunge or rage
    # walk, whose cue was cleared, must not veto the saw walk.
    hero, boss = (5215, 4000, 0), (5000, 4000, 0)
    policy, obs, targets = saw_policy(hero, boss)
    policy._walk_cue = None
    policy._failed_moves = set(range(1, len(MOVEMENTS)))
    move, _, _ = policy._alecto_saw_walk((0, IDLE, 0), obs, hero[:2], targets, [])
    assert move
    assert policy._ranged_walk and policy.reflex_movement


def test_saw_walk_notes_its_own_stalls():
    # Antigravity, 100 round 1: a saw walk blocked by an unmapped pillar or
    # her body must not repeat the same heading. live074 frames as above.
    first, later = saw_sequence((4719.5, 4686.5, 270), (5349.4, 4358.8, 203.9), 0.58,
                                (4632.9, 4954.9, 174.2), (4419, 4933.1, 212.9), 44)
    policy = HeuristicPolicy(infer_stalls=True)
    policy.act(first)
    blocked = policy.act(later)[0]
    later["elapsed_frames"] = 6
    retry = policy.act(later)[0]  # the hero did not move
    assert blocked and retry and retry != blocked
    assert blocked in policy._failed_moves


def test_saw_window_takes_over_an_approach_inside_the_orbit():
    # Antigravity, 100 round 1: between 240 and 320 the combat chooser
    # walked in, then the saw walk stepped out, every other decision.
    hero, boss = (5280, 4000, 180), (5000, 4000, 0)
    reference = HeuristicPolicy(infer_stalls=False)
    approach = reference.act(frame(hero, boss))
    assert approach[0] and end_distance(hero, boss, approach[0]) < 280
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(frame(hero, boss, ("AlectoWhipShotCharge", 0.3)))
    later = frame(hero, boss)
    later["elapsed_frames"] = 2
    for _ in range(15):  # 1.5 s of 0.1 s decisions, past the departure guard
        move, button, _ = policy.act(later)
    assert policy._game_now - policy._alecto_saw_start < 4.0
    assert move and button == IDLE
    assert end_distance(hero, boss, move) >= 280


@pytest.mark.parametrize("offset", [(911, 0), (0, 451)])
def test_off_view_saw_pose_neither_starts_nor_arms_a_departure_lane(offset):
    hero = (5000, 4000, 0)
    boss = (hero[0] + offset[0], hero[1] + offset[1], 0)
    policy = HeuristicPolicy(infer_stalls=False)
    pose = frame(hero, boss, ("AlectoWhipShotCharge", 0.7))
    assert tuple(policy.act(pose)) == tuple(HeuristicPolicy(infer_stalls=False).act(frame(hero, boss)))
    assert policy._alecto_saw_start is None
    assert policy._alecto_release is None
    assert "windup" in pose["enemies"][0]


def test_saw_window_starts_when_the_pose_enters_view():
    hero, boss = (5000, 4000, 0), (5910, 4450, 0)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(frame(hero, (5911, 4450, 0), ("AlectoWhipShotCharge", 0.2)))
    policy.act(frame(hero, boss, ("AlectoWhipShotCharge", 0.7)))
    start = policy._game_now
    assert policy._alecto_saw_start == start
    policy.act(frame(hero, boss, ("AlectoWhipShotCharge", 0.8)))
    assert policy._alecto_saw_start == start


def test_leaving_view_preserves_the_saw_window_without_refreshing_it():
    hero, boss = (5000, 4000, 0), (5215, 4000, 0)
    policy, _, _ = saw_policy(hero, boss)
    start = policy._alecto_saw_start
    off_view = frame(hero, (5000, 4451, 0), ("AlectoWhipShotCharge", 0.01))
    off_view["elapsed_frames"] = 45
    policy.act(off_view)
    assert policy._alecto_saw_start == start
    move, button, _ = policy.act(frame(hero, boss))
    assert move and button == IDLE
    policy.act({**off_view, "elapsed_frames": 120})
    assert not policy._pattern_active()
    assert policy.act(frame(hero, boss))[1] == ATTACK


def test_saw_side_resets_with_a_fresh_throw_after_expiry():
    hero, boss = (5215, 4000, 0), (5000, 4000, 0)
    policy, obs, targets = saw_policy(hero, boss)
    policy._alecto_saw_side = -1
    policy._alecto_threats(obs, targets, hero[:2])  # the previous pose ended
    policy._game_now = policy._alecto_saw_start + 7.0
    pose = frame(hero, boss, ("AlectoWhipShotCharge", 0.1))
    policy._alecto_threats(pose, [(215.0, 0.0, 0.0, pose["enemies"][0])], hero[:2])
    assert policy._alecto_saw_side == 0
    assert policy._alecto_saw_start == policy._game_now


def test_saw_side_resets_with_the_boss():
    hero, boss = (5215, 4000, 0), (5000, 4000, 0)
    policy, obs, targets = saw_policy(hero, boss)
    policy._alecto_saw_side = 1
    other = frame(hero, boss)
    other["enemies"][0]["id"] = 1
    policy._alecto_threats(other, [(215.0, 0.0, 0.0, other["enemies"][0])], hero[:2])
    assert policy._alecto_saw_start is None and policy._alecto_saw_side == 0


# Round 3: smooth movement. Each test fails on round 2 (70080a2).

def reverse(move):
    return (move - 1 + 4) % 8 + 1


def bearing_point(boss, distance, degrees=0.0):
    angle = math.radians(degrees)
    return (boss[0] + distance * math.cos(angle), boss[1] + distance * math.sin(angle), 0)


def radial_unit(hero, boss, move):
    return radial_step(hero, boss, (move,)) / math.dist(hero[:2], boss[:2])


def test_saw_takeover_holds_inward_walks_until_release():
    # Codex and Antigravity, 100 round 2 (a): once the walk has taken over,
    # an approach between 380 and 430 is still replaced (Schmitt trigger).
    boss = (5000, 4000, 0)
    hero = bearing_point(boss, 405)
    policy, obs, targets = saw_policy(hero, boss)
    inward = min(range(1, len(MOVEMENTS)), key=lambda move: radial_step(hero, boss, (move,)))
    policy.reflex_movement = False  # reset at the start of every decision
    policy._alecto_saw_engaged = True
    move, button, _ = policy._alecto_saw_walk((inward, IDLE, 0), obs, hero[:2], targets, [], takeover=True)
    assert move != inward and button == IDLE
    # Beyond the release distance the approach is the chooser's again.
    far = bearing_point(boss, 450)
    policy._alecto_saw_engaged = True
    assert policy._alecto_saw_walk((inward, IDLE, 0), obs, far[:2], targets, [], takeover=True)[0] == inward
    assert not policy._alecto_saw_engaged


def test_saw_walk_avoids_a_180_degree_turn_against_the_last_move():
    # 100 round 2 (b): the walk turned straight back against the previous
    # move. With the best heading the reverse of it, another clear heading
    # on the same side is taken.
    boss = (5000, 4000, 0)
    hero = bearing_point(boss, 215)
    policy, obs, targets = saw_policy(hero, boss)
    probe = deepcopy(policy)
    probe._previous_move = 0
    best = probe._alecto_saw_walk((0, IDLE, 0), obs, hero[:2], targets, [])[0]
    policy._alecto_saw_side = probe._alecto_saw_side
    policy._previous_move = reverse(best)
    move = policy._alecto_saw_walk((0, IDLE, 0), obs, hero[:2], targets, [])[0]
    assert move and move not in (best, reverse(best))


def test_saw_walk_seeds_an_unset_side_but_keeps_an_established_side():
    # The previous heading seeds the orbit on entry. Once recorded, the
    # side is kept even if a reflex has moved against it outside the ring.
    boss = (5000, 4000, 0)
    hero = bearing_point(boss, 450)
    policy, obs, targets = saw_policy(hero, boss)
    policy._alecto_saw_side = 0
    policy._previous_move = min(range(1, len(MOVEMENTS)), key=lambda move: combat_direction(move - 1)[1])
    action = (0, IDLE, 0)
    move, _, _ = policy._alecto_saw_walk(action, obs, hero[:2], targets, [])
    assert move and combat_direction(move - 1)[1] < 0 and policy._alecto_saw_side == -1

    policy._previous_move = reverse(policy._previous_move)
    move, _, _ = policy._alecto_saw_walk(action, obs, hero[:2], targets, [])
    assert move and policy._alecto_saw_side == -1


def test_saw_walk_has_no_inward_cliff_just_outside_the_orbit():
    # 100 round 2 (c): at 330 units round 2 allowed headings up to about
    # 67 degrees inward, at 310 none. Offered only steep inward headings
    # at 330, the walk now refuses them.
    boss = (5000, 4000, 0)
    hero = bearing_point(boss, 330, 10)
    policy, obs, targets = saw_policy(hero, boss)
    steep = [move for move in range(1, len(MOVEMENTS)) if radial_unit(hero, boss, move) < -0.5]
    assert steep
    policy._ranged_walk_check = lambda move: move in steep
    move = policy._alecto_saw_walk((0, IDLE, 0), obs, hero[:2], targets, [])[0]
    assert not move or radial_unit(hero, boss, move) >= -0.25


def test_saw_walk_keeps_a_clear_heading_near_the_best():
    # 100 round 2 (d): the walk switched to the best heading at every
    # decision. A clear previous heading 45 degrees from it is kept.
    boss = (5000, 4000, 0)
    hero = bearing_point(boss, 215)
    policy, obs, targets = saw_policy(hero, boss)
    probe = deepcopy(policy)
    probe._previous_move = 0
    best = probe._alecto_saw_walk((0, IDLE, 0), obs, hero[:2], targets, [])[0]
    policy._alecto_saw_side = probe._alecto_saw_side
    neighbours = [best % 8 + 1, (best - 2) % 8 + 1]
    kept = []
    for previous in neighbours:
        trial = deepcopy(policy)
        trial._previous_move = previous
        kept.append(trial._alecto_saw_walk((0, IDLE, 0), obs, hero[:2], targets, [])[0] == previous)
    assert any(kept)


def test_saw_side_flips_only_after_two_blocked_decisions():
    # 100 round 2 (e): one blocked decision flipped the side at once.
    boss = (5000, 4000, 0)
    hero = bearing_point(boss, 300)
    policy, obs, targets = saw_policy(hero, boss)
    policy._alecto_saw_side = 1
    rx, ry = 1.0, 0.0
    other = [move for move in range(1, len(MOVEMENTS))
             if (-ry * combat_direction(move - 1)[0] + rx * combat_direction(move - 1)[1]) < 0]
    policy._walk_clears_walls = lambda obs, position, move, reach: move in other
    assert policy._alecto_saw_walk((0, IDLE, 0), obs, hero[:2], targets, []) == (0, IDLE, 0)
    assert policy._alecto_saw_side == 1
    policy._observe_frame(obs)
    move = policy._alecto_saw_walk((0, IDLE, 0), obs, hero[:2], targets, [])[0]
    assert move in other and policy._alecto_saw_side == -1


def test_saw_walk_keeps_the_unknown_terrain_marker_of_a_ranged_walk():
    # Codex, 100 round 2: a ranged walk on unknown terrain stalls, its
    # threat expires, and the saw walk took the stall as a wall.
    boss = (5000, 4000, 0)
    hero = bearing_point(boss, 300)
    policy, obs, targets = saw_policy(hero, boss, infer_stalls=True)
    probe = deepcopy(policy)
    best = probe._alecto_saw_walk((0, IDLE, 0), obs, hero[:2], targets, [])[0]
    policy._alecto_saw_side = probe._alecto_saw_side
    policy._walk_cue = None  # the expired ranged threat cleared its cue
    policy._previous_move = best
    policy._previous_position = hero[:2]
    policy._previous_terrain_unknown = True
    policy._dash_wait, policy._dash_at = 0, None
    move = policy._alecto_saw_walk((0, IDLE, 0), obs, hero[:2], targets, [])[0]
    assert best in policy._unknown_terrain_failures
    assert move == best


@pytest.mark.parametrize("planted", [False, True])
def test_saw_walk_drops_a_cast_so_the_hero_keeps_moving(planted):
    # Antigravity, 100 round 3: a cast roots the hero (RangedWeapon
    # RootOwnerWhileFiring), so the walk replaces it while a saw may be alive.
    boss = (5000, 4000, 0)
    hero = bearing_point(boss, 300)
    policy, obs, targets = saw_policy(hero, boss)
    inward = min(range(1, len(MOVEMENTS)), key=lambda move: radial_step(hero, boss, (move,)))
    action = (0 if planted else inward, CAST, 4)
    policy.reflex_movement = False
    move, button, aim = policy._alecto_saw_walk(action, obs, hero[:2], targets, [], takeover=True)
    assert move and move != inward and button == IDLE and aim == 4


@pytest.mark.parametrize("planned", [False, True])
def test_engaged_saw_orbit_ranks_combat_walks(planned):
    boss = (5000, 4000, 0)
    hero = bearing_point(boss, 300)
    policy, obs, targets = saw_policy(hero, boss)
    policy._alecto_saw_side = 1
    policy._alecto_saw_engaged = True
    previous = max(range(1, len(MOVEMENTS)), key=lambda move: combat_direction(move - 1)[1])
    outward = max(range(1, len(MOVEMENTS)), key=lambda move: radial_unit(hero, boss, move))
    policy._previous_move = previous
    policy.reflex_movement = policy._following_approach = policy.approach_pulse = planned
    policy._ranged_walk_check = lambda move: move in (outward, previous)

    action = (outward, IDLE, 0)
    assert policy._alecto_saw_walk(action, obs, hero[:2], targets, [], takeover=True) == (previous, IDLE, 0)

    policy.reflex_movement = policy._following_approach = policy.approach_pulse = planned
    policy._ranged_walk_check = lambda move: False
    assert policy._alecto_saw_walk(action, obs, hero[:2], targets, [], takeover=True) == action


def test_saw_side_does_not_flip_over_an_intervening_reflex(monkeypatch):
    boss = (5000, 4000, 0)
    hero = bearing_point(boss, 300)
    policy, obs, targets = saw_policy(hero, boss)
    policy._alecto_saw_side = 1
    policy._walk_clears_walls = lambda obs, position, move, reach: combat_direction(move - 1)[1] < -0.1
    action = (0, IDLE, 0)
    assert policy._alecto_saw_walk(action, obs, hero[:2], targets, []) == action

    # An early reflex bypasses the orbit, even when no game frames elapse.
    obs["elapsed_frames"] = 0
    policy._previous_button = IDLE
    with monkeypatch.context() as reflex:
        reflex.setattr(policy, "_choose", lambda *args: (1, DASH, 0))
        assert tuple(policy.act(obs)) == (1, DASH, 0)

    obs["elapsed_frames"] = 1
    policy._observe_frame(obs)
    assert policy._alecto_saw_walk(action, obs, hero[:2], targets, []) == action
    assert policy._alecto_saw_side == 1


def test_saw_side_walks_through_a_temporary_ranged_block(monkeypatch):
    boss = (5000, 4000, 0)
    hero = bearing_point(boss, 300)
    policy, obs, _ = saw_policy(hero, boss)
    policy._alecto_saw_side = 1
    policy._alecto_saw_engaged = True
    opposite = {move for move in range(1, len(MOVEMENTS)) if combat_direction(move - 1)[1] < -0.1}

    def combat(*args, **kwargs):
        policy._ranged_walk_check = opposite.__contains__
        return 1, IDLE, 0

    with monkeypatch.context() as mock:
        mock.setattr(policy, "_choose_combat", combat)
        for _ in range(3):
            move, button, _ = policy.act(obs)
            assert move in opposite and button == IDLE
            assert policy._alecto_saw_side == 1

    with monkeypatch.context() as mock:
        mock.setattr(policy, "_choose_combat", lambda *args, **kwargs: (1, IDLE, 0))
        move, _, _ = policy.act(obs)
        assert combat_direction(move - 1)[1] > 0
        assert policy._alecto_saw_side == 1


@pytest.mark.parametrize("move,button,expected_move,expected_button", [
    (0, CAST, 0, IDLE),
    (1, CAST, 1, CAST),
    (1, ATTACK, 1, IDLE),
    (0, SPECIAL, 0, IDLE),
])
def test_saw_orbit_act_falls_back_without_planting_buttons(
        monkeypatch, move, button, expected_move, expected_button):
    boss = (5000, 4000, 0)
    hero = bearing_point(boss, 215)
    policy, obs, _ = saw_policy(hero, boss)
    policy._alecto_saw_side = 1
    policy._alecto_saw_engaged = True
    monkeypatch.setattr(policy, "_choose_combat", lambda *args, **kwargs: (move, button, 0))
    monkeypatch.setattr(policy, "_walk_clears_walls", lambda *args: False)

    assert tuple(policy.act(obs)) == (expected_move, expected_button, 0)
    assert policy._ranged_walk_check is None
    assert policy.movement_allowed(1)
    assert not policy.reflex_movement


def test_saw_orbit_act_leaves_a_non_planner_reflex_walk_alone(monkeypatch):
    boss = (5000, 4000, 0)
    hero = bearing_point(boss, 300)
    policy, obs, _ = saw_policy(hero, boss)
    policy._alecto_saw_side = 1
    policy._alecto_saw_engaged = True

    def adjacent_reflex(*args, **kwargs):
        # The route planner had no step, so combat diverted around a fuse.
        policy._following_approach = policy.reflex_movement = True
        return 1, IDLE, 0

    monkeypatch.setattr(policy, "_choose_combat", adjacent_reflex)
    assert tuple(policy.act(obs)) == (1, IDLE, 0)
    assert not policy._ranged_walk


def test_saw_orbit_act_drops_a_fallback_cast_when_the_trap_filter_stops_the_walk(monkeypatch):
    boss = (5000, 4000, 0)
    hero = bearing_point(boss, 300)
    policy, obs, _ = saw_policy(hero, boss)
    policy._alecto_saw_side = 1
    policy._alecto_saw_engaged = True
    monkeypatch.setattr(policy, "_choose_combat", lambda *args, **kwargs: (1, CAST, 0))
    monkeypatch.setattr(policy, "_walk_clears_walls", lambda *args: False)
    monkeypatch.setattr(policy, "_keep_off_traps", lambda *args: 0)

    assert tuple(policy.act(obs)) == (0, IDLE, 0)
    assert policy._ranged_walk_check is None


def test_saw_orbit_act_takes_a_clear_radial_step_before_reversing(monkeypatch):
    boss = (5000, 4000, 0)
    hero = bearing_point(boss, 300)
    policy, obs, _ = saw_policy(hero, boss)
    policy._alecto_saw_side = 1
    policy._alecto_saw_engaged = True
    policy._previous_move = min(range(1, len(MOVEMENTS)), key=lambda move: combat_direction(move - 1)[1])
    backwards = reverse(policy._previous_move)

    def combat(*args, **kwargs):
        policy._ranged_walk_check = {1, backwards}.__contains__
        return 0, IDLE, 0

    monkeypatch.setattr(policy, "_choose_combat", combat)
    assert tuple(policy.act(obs)) == (1, IDLE, 0)
    assert policy._alecto_saw_side == 1


def test_saw_orbit_detour_leaves_the_departure_lane_before_avoiding_a_turn(monkeypatch):
    boss = (5000, 4000, 0)
    hero = bearing_point(boss, 300)
    policy, obs, targets = saw_policy(hero, boss)
    pose = frame(hero, boss, ("AlectoWhipShotCharge", 0.5))
    targets = [(distance, dx, dy, pose["enemies"][0]) for distance, dx, dy, _ in targets]
    position = hero[:2]
    threats, _ = policy._alecto_threats(pose, targets, position)
    lane, _, _ = policy._alecto_release
    policy._lava_ranged = threats
    policy._alecto_saw_engaged = True
    policy._alecto_saw_side = 1
    policy._previous_move = 3  # north
    south = reverse(policy._previous_move)
    monkeypatch.setattr(policy, "_walk_clears_walls", lambda obs, position, move, reach: move in (1, south))

    # Build the actual ranged guard. It allows both the eastward tie and
    # the improving southward step. Give the orbit a held action to rank.
    policy._evade_ranged(threats, obs, position, 0, targets, [], [], False)
    assert lane.clearance(position, position) == 0
    assert policy._ranged_walk_check(1) and policy._ranged_walk_check(south)
    move, button, _ = policy._alecto_saw_walk((0, IDLE, 0), obs, position, targets, [])
    assert (move, button) == (south, IDLE)


def test_saw_walk_still_moves_after_four_seconds_from_the_drawn_pose():
    boss = (5000, 4000, 0)
    hero = bearing_point(boss, 300)
    policy, obs, targets = saw_policy(hero, boss)
    start = policy._alecto_saw_start
    policy._game_now = start + 5.0
    assert policy._alecto_saw_walk((0, IDLE, 0), obs, hero[:2], targets, [])[0]

    policy._game_now = start + 6.1
    assert policy._alecto_saw_walk((0, IDLE, 0), obs, hero[:2], targets, []) == (0, IDLE, 0)


def test_saw_walk_takes_clear_outward_step_when_both_orbit_sides_are_blocked(monkeypatch):
    boss = (5000, 4000, 0)
    hero = bearing_point(boss, 215)
    policy, obs, targets = saw_policy(hero, boss)
    policy._alecto_saw_side = 1
    monkeypatch.setattr(policy, "_walk_clears_walls", lambda obs, position, move, reach: move == 1)

    assert policy._alecto_saw_walk((0, ATTACK, 0), obs, hero[:2], targets, []) == (1, IDLE, 0)
    assert policy._alecto_saw_side == 1
    assert policy._alecto_saw_blocked_at == policy._decision_index

    policy._ranged_walk_check = lambda move: False
    assert policy._alecto_saw_walk((0, ATTACK, 0), obs, hero[:2], targets, []) == (0, IDLE, 0)


# Handoff 147: the enraged lunge's beam fans. The expected bolts come from the
# recorded volley points in the live089 shot ledger (not the policy's step)
# and the game data: HarpyWhipRageBeam fires five HarpyBeamAlecto bolts with
# ProjectileAngleOffset 30 and BarrelLength 150 (EnemyWeapons.sjson), and the
# engine centres such a fan on the aim, as fitted for Meg's HarpyBeam in
# live032. Margin 45: the bolt plus the hero, as the rage spokes use.
FAN_TURNS = tuple(30 * (k - (5 - 1) / 2) for k in range(5))
FAN_BARREL = 125  # as fitted to the recorded hits, handoff 350


def fan_clearance(start, end, volleys, facing):
    best = math.inf
    # One muzzle for all five, ahead of her along her facing (handoff 350).
    ahead = FAN_BARREL * math.cos(math.radians(facing)), -FAN_BARREL * math.sin(math.radians(facing))
    for ox, oy in volleys:
        for turn in FAN_TURNS:
            heading = math.radians(facing + turn)
            ux, uy = math.cos(heading), -math.sin(heading)
            for t in (0.0, 0.25, 0.5, 0.75, 1.0):
                px = start[0] + (end[0] - start[0]) * t - ox - ahead[0]
                py = start[1] + (end[1] - start[1]) * t - oy - ahead[1]
                if px * ux + py * uy >= -45:
                    best = min(best, abs(px * uy - py * ux))
    return best


def step_end(position, action):
    if not action[0]:
        return position
    dx, dy = combat_direction(action[0] - 1)
    stride = 300 if action[1] == DASH else 54
    return position[0] + dx * stride, position[1] + dy * stride


@pytest.mark.parametrize("hero,boss,age,fraction,volleys", [
    # live089 frames 12147, 29361 and 29096. With the one muzzle he starts on a bolt's line in each.
    ((5702.7, 5048.2, 26.6), (6220.1, 4976.6, 193.6), 0.07, 0.19,
     ((6220.1, 4976.6), (5925.6, 5047.6), (5631.1, 5118.5))),
    ((5791.5, 4897.3, 90), (5228.1, 4794.4, 343.2), 0.08, 0.07,
     ((5228.1, 4794.4), (5518.1, 4881.9), (5810.1, 4969.9))),
    ((5727.5, 4490.9, 26.6), (5773.4, 4256.7, 242.8), 0.12, 0.22,
     ((5773.4, 4256.7), (5634.8, 4526.1), (5493.7, 4800.3))),
])
def test_before_the_enraged_lunge_he_leaves_the_lines_of_its_fan(hero, boss, age, fraction, volleys):
    obs = frame(hero, boss, ("Fury2LungeCharge", age))
    obs["enemies"][0]["hpFrac"] = fraction
    policy = HeuristicPolicy(infer_stalls=False)
    here = hero[:2]
    assert fan_clearance(here, here, volleys, boss[2]) < 20
    release = 0.7 * 0.65
    while obs["enemies"][0]["windup"]["ago"] < release:
        here = step_end(here, policy.act(obs))
        obs["hero"].update(x=here[0], y=here[1])
        obs["enemies"][0]["windup"]["ago"] += 0.1
    assert fan_clearance(here, here, volleys, boss[2]) > 45


@pytest.mark.parametrize("hero, boss, age, fraction, hit", [
    # Handoff 350: where a bolt of the fan really hit him, in seven sessions.
    ((5212.2, 3888.9), (5595.5, 3565.7, 218.7), 0.15, 0.06, (5528.1, 3973.6)),  # live121
    ((4770.3, 4017.5), (4452.1, 4119.9, 15.8), 0.15, 0.15, (4729.0, 3965.4)),  # live123
    ((6463.8, 4107.3), (5953.2, 4062.8, 0.1), 0.17, 0.22, (6430.4, 4615.8)),
    ((6666.7, 4395.5), (6243.4, 4166.6, 331.5), 0.15, 0.13, (6366.9, 4648.2)),
    ((4465.5, 4580.0), (4195.2, 4413.2, 321.0), 0.14, 0.08, (4478.6, 4510.8)),  # live126
    ((6493.8, 4521.2), (6315.2, 4290.1, 304.5), 0.13, 0.16, (6567.7, 4484.2)),  # live127
    ((5506.9, 4263.8), (5241.5, 4422.9, 16.9), 0.17, 0.14, (5506.9, 4263.8)),  # live128
    ((5679.3, 5062.3), (5383.0, 5340.0, 66.5), 0.13, 0.24, (5855.9, 4925.0)),  # live130
    ((5851.6, 4075.9), (5422.9, 4480.6, 35.2), 0.13, 0.17, (5851.6, 4075.9)),  # live131
    ((4860.5, 4996.2), (5274.2, 5078.3, 168.8), 0.12, 0.21, (5053.2, 4782.7)),  # live132
])
def test_the_lanes_of_the_fan_cover_the_places_where_it_hit(hero, boss, age, fraction, hit):
    obs = frame((*hero, 0), boss, ("Fury2LungeCharge", age))
    obs["enemies"][0]["hpFrac"] = fraction
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)
    [(_, lanes, _, _)] = policy._alecto_fans
    assert min(lane.clearance(hit, hit) for lane in lanes) < 1


def lunge_obs(age, fraction=0.19, hero=(5702.7, 5048.2, 26.6), boss=(6220.1, 4976.6, 193.6)):
    obs = frame(hero, boss, ("Fury2LungeCharge", age))
    obs["enemies"][0]["hpFrac"] = fraction
    return obs


def test_lunge_fan_only_while_permanently_enraged():
    for fraction, expected in ((0.26, 0), (0.25, 1)):
        policy = HeuristicPolicy(infer_stalls=False)
        policy.act(lunge_obs(0.07, fraction))
        assert len(policy._alecto_fans) == expected


def test_lunge_fan_outlasts_the_pose_then_expires():
    obs = lunge_obs(0.07)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)
    [(_, _, release, end)] = policy._alecto_fans
    # 0.7 s charge at the enraged 0.65, three volleys, then the flight to the hero.
    assert release == pytest.approx(policy._game_now + 0.7 * 0.65 - 0.07)
    assert 0.3 < end - release <= 0.3 + 2000 / 800
    while policy._game_now < release:  # the same charge, sampled until it fires
        obs["enemies"][0]["windup"]["ago"] += policy._decision_seconds
        policy.act(obs)
    [(_, _, _, end)] = policy._alecto_fans
    del obs["enemies"][0]["windup"]
    obs["enemies"][0]["x"] -= 600  # she has lunged on; the fired bolts stay
    policy.act(obs)
    assert [fan[3] for fan in policy._alecto_fans] == [end]
    for _ in range(100):
        if policy._game_now >= end:
            break
        policy.act(obs)
    policy.act(obs)
    assert policy._alecto_fans == []


def test_cancelled_lunge_drops_its_pending_fan():
    # Review 147 (Codex): the pose ends before the earliest release.
    obs = lunge_obs(0.07)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)
    _, _, release, _ = policy._alecto_fans[0]
    assert policy._game_now < release
    del obs["enemies"][0]["windup"]
    policy.act(obs)
    assert policy._game_now < release
    assert policy._alecto_fans == []
    assert policy._alecto_release is None


def test_second_lunge_keeps_the_first_fan_in_flight():
    # Review 147 (Grok): MaxConsecutiveUses 2, so a second charge can start
    # while the first fan is still flying. Each fan keeps its own end.
    policy = HeuristicPolicy(infer_stalls=False)
    obs = lunge_obs(0.07)
    policy.act(obs)
    _, _, release, first_end = policy._alecto_fans[0]
    while policy._game_now < release + 0.1:
        obs["enemies"][0]["windup"]["ago"] += policy._decision_seconds
        policy.act(obs)
    del obs["enemies"][0]["windup"]
    policy.act(obs)
    assert len(policy._alecto_fans) == 1
    second = lunge_obs(0.05, boss=(5631.1, 5118.5, 13.6))
    policy.act(second)
    assert policy._game_now < first_end
    assert len(policy._alecto_fans) == 2
    assert policy._alecto_fans[0][3] == first_end
