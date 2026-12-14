"""Spawn circles (handoff 071): hold fire and wait in position until the enemy appears."""

import math

import numpy as np
import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE
from agent.env.navigation import COMBAT_GUARD_STEP, LavaView, Navigator, combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy, UnstickConfig, UnstickPolicy


def scene(enemies=(), circles=(), *, facing=0, ammo=3):
    """Hero at (100, 200). Offsets are (dx, dy) with world Y downwards."""
    return {
        "hero": {"x": 100, "y": 200, "angle": facing, "hp": 40, "castAmmo": ammo},
        "room": {"name": "A_Combat01", "depth": 2, "combat": True},
        "enemies": [{"id": i + 1, "name": "HeavyMelee", "x": 100 + dx, "y": 200 + dy}
                    for i, (dx, dy) in enumerate(enemies)],
        "spawns": [{"id": 100 + i, "x": 100 + dx, "y": 200 + dy, "age": 0.4}
                   for i, (dx, dy) in enumerate(circles)],
    }


@pytest.mark.parametrize(("offset", "aim"), [((400, 0), 0), ((0, -450), 2), ((-500, 0), 4)])
def test_far_circle_in_cast_band_is_approached_without_casting(offset, aim):
    # Live069: casts at circles hit 18-33% of the time before the unit appeared.
    policy = HeuristicPolicy(infer_stalls=False)
    actions = [policy.act(scene(circles=[offset])) for _ in range(4)]
    for action in actions:
        np.testing.assert_array_equal(action, [aim + 1, IDLE, aim])


def test_circle_inside_attack_range_gets_no_swing_and_he_holds_in_the_band_aimed_at_it():
    # Facing away: he stands still with the cursor on the circle, so the
    # first press after the enemy appears turns him to it.
    policy = HeuristicPolicy(infer_stalls=False)
    actions = [policy.act(scene(circles=[(230, 0)], facing=180)) for _ in range(6)]
    for action in actions:
        np.testing.assert_array_equal(action, [0, IDLE, 0])


def test_steps_off_a_circle_he_stands_on_and_away_from_two_close_ones():
    policy = HeuristicPolicy(infer_stalls=False)
    np.testing.assert_array_equal(policy.act(scene(circles=[(80, 0)])), [5, IDLE, 0])
    # One circle east and one north: step south-west, not onto either.
    action = policy.act(scene(circles=[(100, 0), (0, -100)]))
    assert action[1] == IDLE and action[0] == 6


def test_retreat_does_not_enter_a_second_circles_activation_radius():
    policy = HeuristicPolicy(infer_stalls=False)
    move, button, _ = policy.act(scene(circles=[(100, 0), (-230, 0)]))
    assert button == IDLE and move
    dx, dy = combat_direction(move - 1)
    # Check the whole pulse: both endpoints alone could miss a crossing.
    for step in range(1, int(COMBAT_GUARD_STEP) + 1):
        assert math.hypot(-230 - step * dx, step * dy) >= 200
    assert math.hypot(100 - COMBAT_GUARD_STEP * dx, COMBAT_GUARD_STEP * dy) > 100


def test_equal_opposing_circles_get_a_step_that_clears_both():
    policy = HeuristicPolicy(infer_stalls=False)
    move, button, _ = policy.act(scene(circles=[(100, 0), (-100, 0)]))
    assert button == IDLE
    assert move in (3, 7)  # north or south, perpendicular to the two centres


@pytest.mark.parametrize("offsets", [
    [(96.6, 25.9), (-192.6, -70.1)],
    [(80, 0), (-190, 0), (0, 190), (0, -190)],
], ids=["endpoint-improves-both", "best-minimum-clearance"])
def test_overlapping_circles_can_retreat_without_a_monotone_chord(offsets):
    move, button, _ = HeuristicPolicy(infer_stalls=False).act(scene(circles=offsets))
    assert button == IDLE and move
    dx, dy = combat_direction(move - 1)
    distances = [math.hypot(x - dx * COMBAT_GUARD_STEP, y - dy * COMBAT_GUARD_STEP) for x, y in offsets]
    assert min(distances) > min(math.hypot(x, y) for x, y in offsets)
    if len(offsets) == 2:
        assert all(end > math.hypot(*start) for end, start in zip(distances, offsets))
    else:
        best = max(min(math.hypot(x - dx * COMBAT_GUARD_STEP, y - dy * COMBAT_GUARD_STEP) for x, y in offsets)
                   for dx, dy in map(combat_direction, range(8)))
        assert min(distances) == pytest.approx(best)


@pytest.mark.parametrize("circle_x", [80, 230], ids=["retreat", "standoff-hold"])
def test_spawn_wait_steps_off_plate_without_entering_circle(circle_x):
    obs = scene(circles=[(circle_x, 0)])
    obs["traps"] = [{"name": "SpikeTrap", "x": 60, "y": 200}]
    policy = HeuristicPolicy(infer_stalls=False)
    action = policy.act(obs)
    applied = Navigator(graphs={}).adjust(action, obs, paused=policy.reflex_movement)
    move, button, _ = applied
    assert button == IDLE and move and not policy.reflex_movement
    end = LavaView.end((100, 200), move, COMBAT_GUARD_STEP)
    assert math.dist(end, (60, 200)) > 100
    assert math.dist(end, (100 + circle_x, 200)) > (circle_x if circle_x < 200 else 200)


def test_spawn_wait_checks_pit_and_new_plate_at_input_time(monkeypatch):
    grid = planner.RoomGrid({"anchors": {"1": (100, 200)}, "blocking_polygons": [],
                             "gap_polygons": [{"vertices": [(10, 160), (40, 160), (40, 240), (10, 240)]}]})
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs = scene(circles=[(80, 0)])
    obs["doors"] = [{"id": 1, "x": 100, "y": 200}]
    policy = HeuristicPolicy(infer_stalls=False)
    action = policy.act(obs)
    nav = Navigator(graphs={})
    move, button, _ = nav.adjust(action, obs, paused=policy.reflex_movement)
    assert button == IDLE and move
    assert grid.terrain_step_clear((100, 200), LavaView.end((100, 200), move, COMBAT_GUARD_STEP))
    obs["traps"] = [{"name": "SpikeTrap", "x": 60, "y": 200}]
    move, button, _ = nav.adjust(action, obs, paused=policy.reflex_movement)
    assert button == IDLE and move
    end = LavaView.end((100, 200), move, COMBAT_GUARD_STEP)
    assert grid.terrain_step_clear((100, 200), end)
    assert math.dist(end, (60, 200)) > 100 and math.dist(end, (180, 200)) > 80


def test_spawn_wait_moves_off_lava_edge_at_standoff():
    obs = scene(circles=[(230, 0)])
    obs["traps"] = [{"name": "LavaTile", "x": 100, "y": 200 + 5 + planner.walkgraph._LAVA_CLEARANCE}]
    policy = HeuristicPolicy(infer_stalls=False)
    action = policy.act(obs)
    move, button, _ = Navigator(graphs={}).adjust(action, obs, paused=policy.reflex_movement)
    assert button == IDLE and move and not policy.reflex_movement
    end = LavaView.end((100, 200), move, COMBAT_GUARD_STEP)
    assert end[1] < 200 and planner.RoomGrid.zones_clear((100, 200), end, [(330, 200, 200)], tight=True)


def test_asphodel_spawn_wait_holds_a_quick_reversal_but_allows_a_trap_exit():
    policy = UnstickPolicy(HeuristicPolicy(infer_stalls=False))
    nav = Navigator(graphs={})
    obs = scene(circles=[(-450, 0)])
    obs["room"]["name"] = "B_Combat01"

    def decide():
        action = policy.act(obs)
        sent = nav.adjust(action, obs, paused=policy.reflex_movement,
                          guarded_spawn_wait=policy.guarded_spawn_wait)
        policy.note_applied_movement(int(sent[0]))
        return tuple(sent)

    assert decide() == (5, IDLE, 4)
    obs["spawns"][0]["x"] = 550
    assert decide() == (0, IDLE, 0)
    assert decide() == (0, IDLE, 0)
    assert [decide()[0] for _ in range(5)][-1] == 1

    obs["traps"] = [{"name": "SpikeTrap", "x": 150, "y": 200}]
    assert decide()[0] == 5


def test_asphodel_spawn_wait_reverses_to_leave_a_spawn_circle():
    policy = HeuristicPolicy(infer_stalls=False)
    obs = scene(circles=[(-450, 0)])
    obs["room"]["name"] = "B_Combat01"
    np.testing.assert_array_equal(policy.act(obs), [5, IDLE, 4])
    policy.note_applied_movement(5)

    obs["spawns"][0]["x"] = 20
    np.testing.assert_array_equal(policy.act(obs), [1, IDLE, 4])


def test_death_lob_vetoes_advance_towards_next_wave():
    def after_death(circles):
        obs = scene(enemies=[(250, 0)], circles=circles)
        obs["room"]["name"] = "B_Combat01"
        obs["enemies"][0].update(name="BloodlessSelfDestruct", hpFrac=0.06)
        policy = HeuristicPolicy(infer_stalls=False)
        policy.act(obs)
        obs["enemies"] = []
        action = policy.act(obs)
        applied = Navigator(graphs={}).adjust(action, obs, paused=policy.reflex_movement)
        return tuple(action.tolist()), tuple(applied.tolist())

    assert after_death([]) == ((0, IDLE, 0), (0, IDLE, 0))
    assert after_death([(400, 0)]) == ((0, IDLE, 0), (0, IDLE, 0))


@pytest.mark.parametrize(("new_circle", "shifted_pose", "expected_move"), [
    (True, False, 8), (False, False, 1), (True, True, 6),
], ids=["new-circle-veto", "no-circle-left", "ranged-veto-at-input-pose"])
def test_live_lob_keeps_spawn_circle_recheck_on_plate_exit(new_circle, shifted_pose, expected_move):
    policy = HeuristicPolicy(infer_stalls=False)
    obs = scene(enemies=[(530, 0)])
    obs["room"]["name"] = "B_Combat01"
    obs["hero"].update(x=0, y=0)
    bomber = obs["enemies"][0]
    bomber.update(name="BloodlessGrenadier", windup={"name": "Enemy_BloodlessGrenadierAttack_Charge"})
    policy.act(obs)
    del bomber["windup"]
    bomber["firedAgo"] = 0
    policy.act(obs)

    obs["hero"]["x"] = 400
    obs["enemies"] = []
    obs["spawns"] = [{"id": 100, "x": 480, "y": 0, "age": 0.4}]
    obs["traps"] = [{"name": "SpikeTrap", "x": 360, "y": 0}]
    action = policy.act(obs)
    assert policy.guarded_spawn_wait
    guard = {"guarded_spawn_wait": True}
    if hasattr(policy, "spawn_wait_ranged_clear"):
        guard["spawn_wait_ranged_clear"] = policy.spawn_wait_ranged_clear
    nav = Navigator(graphs={})
    move, button, _ = nav.adjust(action, obs, paused=policy.reflex_movement, **guard)
    assert move and button == IDLE
    end = LavaView.end((400, 0), move, COMBAT_GUARD_STEP)
    assert math.dist(end, (480, 0)) > 80, (tuple(action), move, end, policy.ranged_guard_only)
    assert math.dist(end, (360, 0)) > 100
    assert move == action[0] == 7
    # The enemy activates between decision and input. A new circle may also
    # appear on the original exit. At the shifted pose the lob is to the east,
    # so only the westward diagonal of the two closest turns clears it.
    position = (-310, 0) if shifted_pose else (400, 0)
    plate = (-310, -40) if shifted_pose else (360, 0)
    obs["hero"].update(x=position[0], y=position[1])
    obs["traps"][0].update(x=plate[0], y=plate[1])
    circle = LavaView.end(position, move, COMBAT_GUARD_STEP)
    obs["spawns"] = [{"id": 101, "x": circle[0], "y": circle[1], "age": 0}] if new_circle else []
    obs["enemies"].append({"id": 100, "name": "HeavyMelee", "x": 480, "y": 0})
    move, button, _ = nav.adjust(action, obs, paused=policy.reflex_movement, **guard)
    assert (move, button) == (expected_move, IDLE)
    exit_point = LavaView.end(position, move, COMBAT_GUARD_STEP)
    assert math.dist(exit_point, plate) > 100
    if new_circle:
        assert math.dist(exit_point, circle) > math.dist(position, circle)


# The next three guard behaviour that must not change; they also pass on
# the old policy, which never read obs.spawns.
def test_real_enemy_is_attacked_at_once_even_with_a_nearer_circle():
    policy = HeuristicPolicy(infer_stalls=False)
    np.testing.assert_array_equal(policy.act(scene(enemies=[(200, 0)], circles=[(-60, 0)])), [0, ATTACK, 0])
    policy = HeuristicPolicy(infer_stalls=False)
    np.testing.assert_array_equal(
        policy.act(scene(enemies=[(-400, 0)], circles=[(300, 0)], facing=180)), [5, CAST, 4])


def test_appearing_enemy_is_attacked_on_the_next_decision():
    policy = HeuristicPolicy(infer_stalls=False)
    obs = scene(circles=[(230, 0)])
    np.testing.assert_array_equal(policy.act(obs), [0, IDLE, 0])
    # The circle resolves into the enemy at the same spot.
    obs["spawns"] = []
    obs["enemies"] = [{"id": 100, "name": "HeavyMelee", "x": 330, "y": 200}]
    np.testing.assert_array_equal(policy.act(obs), [0, ATTACK, 0])


def test_windup_dodge_is_unchanged_by_circles():
    def thug_scene(circles):
        obs = scene(enemies=[(150, 0), (0, -600)], circles=circles)
        obs["enemies"][0]["windup"] = {"name": "EnemyWretchThugAttackCharge", "ago": 0.1}
        return obs

    plain = HeuristicPolicy(infer_stalls=False).act(thug_scene([]))
    assert plain[1] == DASH
    np.testing.assert_array_equal(
        HeuristicPolicy(infer_stalls=False).act(thug_scene([(-250, 0), (0, 300)])), plain)


def test_live_wrapper_walks_to_a_far_circle_without_casting():
    policy = UnstickPolicy(HeuristicPolicy(), UnstickConfig())
    obs = scene(circles=[(450, 0), (-500, -30)])
    for _ in range(6):
        action = policy.act(obs)
        np.testing.assert_array_equal(action, [1, IDLE, 0])
        obs["hero"]["x"] += 20  # the walk makes progress, so no unstick escape
        for circle in obs["spawns"]:
            circle["age"] += 0.1
