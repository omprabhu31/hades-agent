"""Wave-Maker escape from visible release cues and certified terrain."""

import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.macro import planner
from agent.policy.heuristic import HeuristicPolicy

WAVE = "Enemy_BloodlessWaveAttacks_Start"


def enemy(name="BloodlessWaveFist", *, ident=1, age=0.7, x=-140, y=0, angle=0):
    return {"name": name, "id": ident, "x": x, "y": y, "angle": angle,
            "windup": {"name": WAVE, "ago": age}}


def scene(*enemies, room="B_Combat06", y=0, **fields):
    return {"room": {"name": room, "combat": True}, "hero": {"x": 0, "y": y, "angle": 180},
            "enemies": list(enemies), "doors": [{"id": 10, "x": 0, "y": 0}], **fields}


def release(unit, *, age=0.02):
    unit.pop("windup", None)
    unit["firedAgo"] = age


def grid(lava=(), pits=()):
    wall = {"id": 30, "vertices": [(1900, 1900), (2000, 1900), (2000, 2000), (1900, 2000)]}
    return planner.RoomGrid({"blocking_polygons": [wall], "gap_polygons": list(pits),
                             "lava_polygons": list(lava), "anchors": {10: (0, 0)}})


@pytest.fixture(autouse=True)
def dry_room(monkeypatch):
    floor = grid()
    monkeypatch.setattr(planner, "load", lambda _: floor)


def test_wave_orders_a_sidestep_only_once_released():
    unit = enemy(x=-900)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(scene(unit))
    assert not policy._wave_lanes
    release(unit)
    unit["x"] = -950
    move, button, _ = policy.act(scene(unit))
    assert (move, button) in ((3, IDLE), (7, IDLE))
    assert policy._wave_shots[0][0] == (-900, 0)
    unit["firedAgo"] = 0.12
    policy.act(scene(unit))
    assert len(policy._wave_shots) == 1
    policy.act(scene())
    assert policy._wave_shots  # a wave already in flight survives its source


@pytest.mark.parametrize("x,age", [(-1700, 0.02), (-100, 0.9)])
def test_waves_beyond_range_or_past_the_hero_do_not_interrupt(x, age):
    unit = enemy(x=x)
    release(unit, age=age)
    ordinary = HeuristicPolicy(infer_stalls=False)
    control = dict(unit)
    control.pop("firedAgo")
    policy = HeuristicPolicy(infer_stalls=False)
    if age > 0.4:
        unit["firedAgo"] = 0.02
        policy.act(scene(unit))
        unit["firedAgo"] = age
    obs = scene(unit, elapsed_frames=17 if age > 0.4 else 2)
    policy.act(obs)
    assert policy._wave_commitment is None
    assert not any(lane.clearance((0, 0), (0, 0)) < 1 for lane in policy._wave_lanes)
    assert ordinary.act(scene(control))[1] != DASH


def test_wave_does_not_lose_a_release_after_a_blank_pose_sample():
    policy = HeuristicPolicy(infer_stalls=False)
    unit = enemy(x=-700)
    policy.act(scene(unit))
    unit.pop("windup")
    policy.act(scene(unit, elapsed_frames=1))
    assert not policy._wave_shots
    release(unit, age=0.05)
    unit["x"] = -760
    policy.act(scene(unit, elapsed_frames=2))
    assert policy._wave_shots[0][0] == (-700, 0)


def test_wave_can_start_from_recent_fire_when_no_charge_was_sampled():
    unit = enemy(x=-700)
    release(unit)
    policy = HeuristicPolicy(infer_stalls=False)
    assert policy.act(scene(unit))[0] in (3, 7)
    assert len(policy._wave_shots) == 1


def test_two_wave_makers_and_elite_followup_keep_separate_launches():
    policy = HeuristicPolicy(infer_stalls=False)
    elite = enemy("BloodlessWaveFistElite", x=-900)
    other = enemy(ident=2, x=0, y=-900, angle=270)
    release(elite)
    release(other)
    policy.act(scene(elite, other))
    assert [shot[3] for shot in policy._wave_shots] == [1, 2]
    elite["firedAgo"] = 0.8
    policy.act(scene(elite, elapsed_frames=15))
    elite["firedAgo"] = 0.02
    policy.act(scene(elite, elapsed_frames=2))
    assert [shot[3] for shot in policy._wave_shots] == [1, 2, 1]
    policy.act(scene(elite, room="B_Combat07", elapsed_frames=2))
    assert all(shot[3] == 1 for shot in policy._wave_shots)


def band(y1, y2, ident):
    return {"id": ident, "vertices": [(-1500, y1), (1500, y1), (1500, y2), (-1500, y2)]}


@pytest.mark.parametrize("hazard", ["lava", "pit"])
@pytest.mark.parametrize("both", [False, True])
def test_the_full_sidestepping_path_must_be_clear(hazard, both, monkeypatch):
    obstacles = [band(-1000, -100, 20)]
    if both:
        obstacles.append(band(100, 1000, 21))
    floor = grid(lava=obstacles) if hazard == "lava" else grid(pits=obstacles)
    monkeypatch.setattr(planner, "load", lambda _: floor)
    unit = enemy(x=-900)
    release(unit)
    policy = HeuristicPolicy(infer_stalls=False)
    action = policy.act(scene(unit))
    if both:
        ordinary = HeuristicPolicy(infer_stalls=False)
        control = dict(unit)
        control.pop("firedAgo")
        assert tuple(action) == tuple(ordinary.act(scene(control)))
        assert policy._wave_commitment is None
    else:
        assert tuple(action[:2]) == (7, IDLE)


def test_wave_keeps_its_side_then_allows_attacking_from_clear_ground():
    unit = enemy(x=-900)
    release(unit)
    policy = HeuristicPolicy(infer_stalls=False)
    move, _, _ = policy.act(scene(unit))
    side = -1 if move == 3 else 1
    unit["firedAgo"] = 0.12
    assert policy.act(scene(unit, y=40 * side))[0] == move
    unit["firedAgo"] = 0.22
    other = enemy("BloodlessGrenadier", ident=2, x=-180, y=135 * side)
    other.pop("windup")
    action = policy.act(scene(unit, other, y=135 * side))
    assert action[1] == ATTACK


@pytest.mark.parametrize("room,name", [("A_Combat06", "BloodlessWaveFist"), ("B_Combat06", "BloodlessGrenadier")])
def test_telegraph_is_scoped_to_asphodel_wave_makers(room, name):
    unit = enemy(name)
    release(unit)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(scene(unit, room=room))
    assert not policy._wave_lanes and not policy._wave_samples


def test_a_lane_that_appears_after_the_commitment_gets_a_new_heading():
    policy = HeuristicPolicy(infer_stalls=False)
    first, second = enemy(x=-900), enemy(ident=2, x=0, y=-900, angle=270)
    release(first)
    assert policy.act(scene(first))[0] == 3
    release(second)
    first["firedAgo"] = 0.12
    move, _, _ = policy.act(scene(first, second, elapsed_frames=2))
    assert move in (2, 4, 6, 8)  # only a diagonal leaves both lanes
    assert policy._wave_commitment[2] == move


def test_a_committed_heading_closed_by_lava_is_replaced(monkeypatch):
    policy = HeuristicPolicy(infer_stalls=False)
    unit = enemy(x=-900)
    release(unit)
    move = policy.act(scene(unit))[0]
    side = -1 if move == 3 else 1
    # 15 units short of the edge, with lava straight ahead but not diagonally.
    near, far = sorted((190 * side, 400 * side))
    pool = {"id": 20, "vertices": [(-20, near), (20, near), (20, far), (-20, far)]}
    floor = grid(lava=[pool])
    monkeypatch.setattr(planner, "load", lambda _: floor)
    unit["firedAgo"] = 0.12
    chosen = policy.act(scene(unit, y=105 * side, elapsed_frames=2))[0]
    assert chosen in {3: (2, 4), 7: (6, 8)}[move]


def test_a_release_during_a_bank_pulse_rest_is_still_seen():
    policy = HeuristicPolicy(infer_stalls=False)
    unit = enemy(x=-900)
    policy.act(scene(unit))
    release(unit, age=0.42)
    policy.act(scene(unit, elapsed_frames=9))
    assert len(policy._wave_shots) == 1
    # Without an earlier sample an old shot's launch pose is unknown.
    late = HeuristicPolicy(infer_stalls=False)
    late.act(scene(unit))
    assert not late._wave_shots


def test_a_previous_bank_pulse_does_not_stop_a_walk_clear_of_the_lane():
    policy = HeuristicPolicy(infer_stalls=False)
    policy.configure_bank_pulses(40.0)
    unit = enemy(x=-900)
    release(unit)
    policy.act(scene(unit))
    policy._previous_approach_pulse = True
    policy._observe_waves(scene(unit), [(0, 0, 0, unit)])
    lane = policy._wave_lanes[0]
    policy._wave_commitment = lane.owner, lane.launch, 3
    assert policy._wave_sidestep(scene(unit), (0, -200), (6, IDLE, 0), [], []) is None
    assert policy._wave_sidestep(scene(unit), (0, -135), (7, IDLE, 0), [], [])[0] == 0


def test_substituted_walks_do_not_reenter_a_lane():
    policy = HeuristicPolicy(infer_stalls=False)
    unit = enemy(x=-900)
    release(unit)
    policy.act(scene(unit))
    assert not policy._wave_walk_clear((0, -135), 7)
    assert policy._wave_walk_clear((0, -135), 3)
    assert not policy._wave_walk_clear((0, -60), 7)
    assert policy._wave_walk_clear((0, -60), 3)
    assert not policy._wave_walk_clear((0, -60), 1)  # along the wave
    unit["firedAgo"] = 0.12
    policy.act(scene(unit, y=-60, elapsed_frames=2))
    assert policy.movement_allowed(3)


def test_a_sidestep_matching_a_planned_bank_pulse_is_held(monkeypatch):
    policy = HeuristicPolicy(infer_stalls=False)
    unit = enemy(x=-900)
    release(unit)

    def matching(obs, position, preferred, ranged, fuses):
        # The approach planned a short pulse along the heading the dodge picks.
        policy._following_approach = policy.approach_pulse = True
        policy._combat_approach.short_bank_pulse = True
        assert policy.short_bank_pulse
        return preferred

    monkeypatch.setattr(policy, "_wave_sidestep", matching)
    original, seen = policy._choose, []

    def choose(*args):
        result = original(*args)
        seen.append(policy.short_bank_pulse)
        return result

    monkeypatch.setattr(policy, "_choose", choose)
    policy.act(scene(unit))
    assert seen == [False]


def test_a_walk_into_a_later_lane_is_held_after_both_are_dodged():
    policy = HeuristicPolicy(infer_stalls=False)
    first, second = enemy(x=-900), enemy(ident=2, x=0, y=-900, angle=270)
    release(first)
    policy.act(scene(first))
    release(second)
    first["firedAgo"] = 0.12
    policy.act(scene(first, second, elapsed_frames=2))
    assert policy._wave_commitment[0] == 1
    for lane in policy._wave_lanes:
        assert lane.clearance((200, -200), (200, -200)) >= 1
    held = policy._wave_sidestep(scene(first, second), (200, -200), (5, IDLE, 4), [], [])
    assert held == (0, IDLE, 4)
    assert policy._wave_sidestep(scene(first, second), (200, -200), (1, IDLE, 0), [], []) is None


def test_pulse_rests_do_not_count_as_held_steps(monkeypatch):
    policy = HeuristicPolicy(infer_stalls=False)
    unit = enemy(x=-900)
    policy.act(scene(unit, elapsed_frames=2))
    for _ in range(6):
        policy.approach_pulse = policy._following_approach = True
        policy._combat_approach.short_bank_pulse = True
        policy.act(scene(unit, elapsed_frames=7))
    assert policy._decision_seconds > 0.3
    assert policy._held_decision_seconds < 0.15


def test_substitutes_beside_a_lane_are_checked_without_a_dodge():
    policy = HeuristicPolicy(infer_stalls=False)
    unit = enemy(x=-900)
    release(unit)
    policy.act(scene(unit))
    unit["firedAgo"] = 0.12
    seen = []
    original = policy._choose

    def choose(*args):
        result = original(*args)
        seen.append(policy._ranged_walk_check)
        return result

    policy._choose = choose
    policy._wave_sidestep = lambda *args: None
    policy.act(scene(unit, y=-135, elapsed_frames=2))
    assert seen[0] is not None and not seen[0](7) and seen[0](3)


def test_a_missing_hero_position_during_a_wave_is_tolerated():
    policy = HeuristicPolicy(infer_stalls=False)
    unit = enemy(x=-900)
    release(unit)
    policy.act(scene(unit))
    obs = scene(unit, elapsed_frames=2)
    obs["hero"] = {"angle": 180}
    policy.act(obs)
    assert policy._wave_lanes


def test_a_dash_substituted_by_the_lava_guard_does_not_land_in_a_lane(monkeypatch):
    pool = {"id": 20, "vertices": [(60, -1000), (1000, -1000), (1000, -100), (60, -100)]}
    floor = grid(lava=[pool])
    monkeypatch.setattr(planner, "load", lambda _: floor)
    policy = HeuristicPolicy(infer_stalls=False)
    unit = enemy(x=-900)
    release(unit)
    policy.act(scene(unit))
    unit["firedAgo"] = 0.12
    original = policy._choose

    def choose(*args):
        original(*args)
        assert policy._wave_lanes
        return 1, DASH, 0

    policy._choose = choose
    move, button, _ = policy.act(scene(unit, y=-135, elapsed_frames=2))
    assert button != DASH or move not in (6, 7, 8)
