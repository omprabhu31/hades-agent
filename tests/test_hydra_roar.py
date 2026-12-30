"""Handoff 184C: the Wavemakers' Roars."""

import math

import pytest

from agent.env.actions import DASH
from agent.env.navigation import LavaView
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _RoarZone
from test_hydra import FAR, MAIN, ROAR, step, wave


def side_wave(policy, pulls, *, hero=(0, 0), pose=False, x=700, first=0.03):
    """A side Wavemaker east of the hero fires and pulls back by `pulls` units at each decision."""
    cue = {"windup": {"name": ROAR, "ago": 1.05}} if pose else {}
    step(policy, hero, FAR, wave(None) | {"x": x} | cue)
    return [step(policy, hero, FAR, wave(first + 0.1 * index) | {"x": x + pull})
            for index, pull in enumerate(pulls)]


def test_a_side_roar_is_known_at_once_by_its_pose():
    policy = HeuristicPolicy()
    move = side_wave(policy, (-0.0,), pose=True)[0][0]
    assert len(policy._hydra_roars) == 1 and move in (3, 7)  # out of the lane, across it


@pytest.mark.parametrize("pulls, roars", [
    ((20, 60, 60), 1), ((25, 78, 78), 1), ((60, 130, 150), 0), ((40, 110, 140), 0)])
def test_without_the_pose_the_pull_back_tells_a_roar_from_a_bite(pulls, roars):
    policy = HeuristicPolicy()
    side_wave(policy, pulls)
    assert len(policy._hydra_roars) == roars


def test_two_roars_or_two_bites_in_a_row_are_read_as_they_come():
    policy = HeuristicPolicy()
    for pulls, roars in (((20, 60, 60), 1), ((20, 60, 60), 1), ((60, 130, 150), 0), ((60, 130, 150), 0)):
        side_wave(policy, pulls)
        assert len(policy._hydra_roars) == roars
        for _ in range(40):
            step(policy, (0, 400), FAR, wave(None))


def test_the_snap_after_a_bite_seen_late_is_no_roar():
    policy = HeuristicPolicy()
    side_wave(policy, (130, 130, 130, 130), first=0.45)
    step(policy, (0, 0), FAR, wave(0.03) | {"x": 700})
    step(policy, (0, 0), FAR, wave(0.14) | {"x": 700})
    assert not policy._hydra_roars


def first_dash(policy, hero, rows, *others):
    """The heading of the first dash, for a hero who walks as he is told."""
    for row in rows:
        move, button, _ = step(policy, hero, row, *others)
        if button == DASH:
            return move
        if move:
            hero = LavaView.end(hero, move, 54)
    return None


@pytest.mark.parametrize("x, headings", [(150, (3, 7)), (180, (2, 3, 4, 6, 7, 8)), (320, (None,))])
def test_a_close_roar_is_dashed_across_and_a_far_one_walked_out_of(x, headings):
    policy, head = HeuristicPolicy(), wave(None) | {"x": x, "boss": False}
    step(policy, (0, 0), FAR, head | {"windup": {"name": ROAR, "ago": 1.05}})
    rows = [head | {"firedAgo": age} for age in (0.03, 0.13, 0.23, 0.33, 0.43)]
    assert first_dash(policy, (0, 0), rows, FAR) in headings


def test_a_roar_that_has_passed_is_no_danger():
    policy, head = HeuristicPolicy(), wave(None) | {"x": 180, "boss": False}
    step(policy, (0, 0), FAR, head | {"windup": {"name": ROAR, "ago": 1.05}})
    zones = []
    for index in range(10):
        step(policy, (0, 0), FAR, head | {"firedAgo": 0.03 + 0.1 * index})
        zones.append(any(zone.clearance((0, 0), (0, 0)) < 1 for zone in policy._lava_ranged))
    assert zones[1] and not zones[-1] and policy._hydra_roars  # still on its way, but beyond him


WAVES = MAIN | {"name": "HydraHeadImmortalWavemaker"}


def main_roar(policy, hero, ages, *, y=-200, health=0.6, others=(), angles=(270,) * 9):
    head = WAVES | {"y": y, "hpFrac": health}
    for age in (0.8, 0.9, 1.0, 1.05):
        step(policy, hero, head | {"angle": angles[0], "windup": {"name": ROAR, "ago": age}}, *others)
    return [step(policy, hero, head | {"firedAgo": age, "angle": angle}, *others) for age, angle in zip(ages, angles)]


@pytest.mark.parametrize("health, others, half", [
    (0.9, (), 20), (0.6, (), 55), (0.2, (), 55),
    (0.6, ({"id": 9, "name": "HydraHeadSummoner", "x": 1500, "y": 0, "boss": False},), 20)])
def test_the_main_roars_fan_follows_the_stage(health, others, half):
    policy = HeuristicPolicy()
    main_roar(policy, (0, 0), (0.05,), health=health, others=others)
    assert [round(math.degrees(roar.half)) for roar in policy._hydra_roars] == [half]
    assert policy._hydra_heads[1].slam == -math.inf and not policy._hydra_darts


def test_a_wide_roar_is_dashed_through_or_past_the_head_and_never_away():
    policy, head = HeuristicPolicy(), WAVES | {"y": -200, "hpFrac": 0.6}
    main_roar(policy, (0, 0), ())
    dash = first_dash(policy, (0, 0), [head | {"firedAgo": age} for age in (0.05, 0.16, 0.27, 0.38, 0.49)])
    assert dash in (2, 3, 4)  # the head is north


def test_a_far_wide_roar_does_not_spend_the_dash_early():
    actions = main_roar(HeuristicPolicy(), (0, 500), (0.05, 0.16, 0.27, 0.38, 0.49))
    assert not any(button == DASH for _, button, _ in actions)


def test_quick_shots_are_a_volley_of_single_waves():
    policy = HeuristicPolicy()
    main_roar(policy, (0, 200), (0.02, 0.13, 0.09, 0.05, 0.02), angles=(200, 200, 215, 230, 245))
    assert len(policy._hydra_roars) >= 3 and all(roar.half == 0 for roar in policy._hydra_roars)


def test_the_summoners_crusher_is_no_roar():
    """The shared pose identifies the Summoner's boulder, never a wave."""
    actions = []
    for posed in (True, False):
        policy, head = HeuristicPolicy(), WAVES | {"name": "HydraHeadImmortalSummoner", "y": -200, "hpFrac": 0.6}
        for age in (0.7, 0.8, 0.9, 1.0):
            step(policy, (0, 0), head | ({"windup": {"name": ROAR, "ago": age}} if posed else {}))
        actions.append([step(policy, (0, 0), head | {"firedAgo": age}) for age in (0.05, 0.16, 0.27)])
        assert not policy._hydra_roars
    assert actions[0][0][1] != DASH  # a boulder has time to fall
    assert actions[1][0][1] == DASH  # an unrecognised fire cue keeps the Slam response


@pytest.mark.parametrize("axis, half", [(0, 42.9), (90, 65.5), (180, 42.9), (270, 65.5)])
def test_the_fan_is_drawn_wider_up_and_down_than_sideways(axis, half):
    zone = _RoarZone((0, 0), 110.0, (), forward_reach=1600.0, axis=math.radians(axis), half=math.radians(55))
    for side in (-1, 1):
        inside, outside = (math.radians(axis + side * (half + turn)) for turn in (-1, 25))
        assert zone.clearance(*[(500 * math.cos(inside), -500 * math.sin(inside))] * 2) == 0  # clamped: no slope
        assert zone.clearance(*[(500 * math.cos(outside), -500 * math.sin(outside))] * 2) > 1


def test_beside_the_outer_wave_is_not_clear_though_it_is_behind_the_head():
    zone = _RoarZone((0, 0), 110.0, (), forward_reach=1600.0, axis=math.pi / 2, half=math.radians(55), behind=20.0)
    assert zone.clearance((-90, 15), (-90, 15)) < 1 <= zone.clearance((0, 90), (0, 90))


def test_inside_the_wide_fan_no_side_is_better_than_another():
    """Walking to an edge 500 units off is hopeless, so the zone gives no slope to follow."""
    zone = _RoarZone((0, 0), 110.0, (), forward_reach=1600.0, axis=0.0, half=math.radians(55))
    assert zone.clearance((500, 0), (500, 0)) == zone.clearance((450, 200), (450, 200)) == 0


@pytest.mark.parametrize("x", [60, -60])
def test_the_wide_fan_is_left_by_the_best_landing_even_if_it_is_a_tight_one(x):
    """Past the head he lands about half clear at worst: a wait for 1 would last until the front is on him."""
    policy, head = HeuristicPolicy(), WAVES | {"y": -200, "hpFrac": 0.6}
    step(policy, (x, 14), head | {"windup": {"name": ROAR, "ago": 1.05}})
    rows = [head | {"firedAgo": age} for age in (0.05, 0.16, 0.27)]
    assert first_dash(policy, (x, -40), rows) in (2, 3, 4)


def test_a_first_wave_timed_just_before_the_last_pose_row_is_still_a_roar():
    policy = HeuristicPolicy()
    main_roar(policy, (0, 0), (0.11,))  # the rows are 0.1 s apart
    assert len(policy._hydra_roars) == 1 and policy._hydra_heads[1].slam == -math.inf


def test_a_first_wave_before_the_release_is_no_volley_even_soon_after_another_cue():
    policy = HeuristicPolicy()
    main_roar(policy, (0, 0), ())
    head = policy._hydra_heads[1]
    head.release, head.onset = 10.0, 9.9
    policy._hydra_main_roar(head, WAVES | {"y": -200, "hpFrac": 0.6}, 0.0, 9.95)
    policy._hydra_main_roar(head, WAVES | {"y": -200, "hpFrac": 0.6}, 0.0, 10.05)
    first, second = policy._hydra_roars
    assert second.half == 0 and first.launch == 9.95
    policy._hydra_roars.clear()
    policy._hydra_main_roar(head, WAVES | {"y": -200, "hpFrac": 0.6}, 0.0, 9.95)
    assert round(math.degrees(policy._hydra_roars[0].half)) == 55


def test_a_slam_after_a_roar_is_still_a_slam():
    policy = HeuristicPolicy()
    main_roar(policy, (0, 0), (0.05, 0.16))
    for index in range(10):
        step(policy, (0, 0), WAVES | {"y": -200, "hpFrac": 0.6, "firedAgo": 0.27 + 0.1 * index})
    step(policy, (0, 0), WAVES | {"y": -200, "hpFrac": 0.6, "firedAgo": 0.05})
    assert policy._hydra_heads[1].slam > 0


def test_a_roar_zone_is_clear_beside_and_behind_the_waves_only():
    zone = _RoarZone((0, 0), 110.0, ((0.0, 1.0),), forward_reach=1600.0, near=200.0, axis=0.0, half=math.radians(10))
    clear = lambda x, y: zone.clearance((x, y), (x, y)) >= 1
    assert not clear(500, 0) and not clear(1200, 200) and not clear(1500, -200)
    assert clear(150, 0) and clear(-120, 0) and clear(500, 250) and clear(1800, 0)
    assert zone.clearance((500, 250), (500, -250)) < 1  # a step across it


@pytest.mark.parametrize("facing, drawn", [(0, 0), (90, 90), (45, 33.0), (135, 147.0), (300, 311.6), (229.8, 217.5)])
def test_a_wave_flies_along_the_flattened_facing(facing, drawn):
    # As the 176 volley shots of live101 and live105 died (handoff 197).
    policy = HeuristicPolicy()
    main_roar(policy, (0, 150), (0.05, 0.1), angles=(facing,) * 2)
    roar = policy._hydra_roars[-1]
    assert math.degrees(roar.drawn) % 360 == pytest.approx(drawn, abs=0.2)
    zone, = [zone for zone in policy._hydra_threats((0, 150), [])[0] if zone.axis == roar.drawn][:1]
    x, y = zone.origin
    along = lambda angle: (x + 700 * math.cos(angle), y - 700 * math.sin(angle))
    assert zone.clearance(along(math.radians(drawn)), along(math.radians(drawn))) < 0.05


def late_volley(ages, name=WAVES["name"], health=0.9, y=-350):
    """The head comes into view between two cues, and no pose was seen."""
    policy, head = HeuristicPolicy(), WAVES | {"name": name, "y": y, "hpFrac": health}
    step(policy, (0, 0), head)
    for age, frames in ages:
        step(policy, (0, 0), head | {"firedAgo": age}, frames=frames)
    return policy


@pytest.mark.parametrize("ages", [((0.05, 2), (0.0, 2), (0.09, 2)), ((0.1, 5), (0.03, 5), (0.12, 5))])
def test_a_volley_already_under_way_is_known_by_its_rhythm(ages):
    policy = late_volley(ages)
    assert policy._hydra_roars and all(roar.half == 0 for roar in policy._hydra_roars)
    assert policy._hydra_heads[1].slam == -math.inf


@pytest.mark.parametrize("ages, name, health", [
    (((0.05, 2), (0.0, 2), (0.09, 2)), "HydraHeadImmortal", 0.9),  # another head
    (((0.05, 2), (0.15, 2), (0.25, 2)), WAVES["name"], 0.9),  # one cue
    (((0.05, 2), (0.45, 8), (0.05, 2)), WAVES["name"], 0.9),  # 0.5 s apart
    (((0.05, 2), (0.38, 7), (0.05, 2)), WAVES["name"], 0.5),  # 0.45 s: past the longest gap of a volley
    # The last stage's slams: 0, 0.58, 0.65, 1.23, 1.30 s.
    (((0.02, 2), (0.42, 8), (0.52, 2), (0.04, 2), (0.07, 2), (0.47, 8), (0.57, 2), (0.09, 2), (0.12, 2)),
     WAVES["name"], 0.2)])
def test_other_cues_are_no_volley(ages, name, health):
    assert not late_volley(ages, name, health)._hydra_roars


def poses(policy, hero, ages, *, y=-104, **pose):
    head = WAVES | {"y": y, "hpFrac": 0.9}
    return [step(policy, hero, head | {"windup": {"name": ROAR, "ago": age, **pose}}) for age in ages]


CHARGE = (0.65, 0.75, 0.85, 0.95, 1.05)


def test_beside_the_head_he_leaves_as_the_pose_ends_and_not_before():
    actions = poses(HeuristicPolicy(), (0, 0), CHARGE)
    assert not any(button == DASH for _, button, _ in actions[:3])
    dashes = [move for move, button, _ in actions if button == DASH]
    assert dashes and dashes[0] != 7  # not straight on in front of the waves


def test_far_from_the_head_or_for_another_head_he_waits_for_the_launch():
    assert not any(button == DASH for _, button, _ in poses(HeuristicPolicy(), (0, 0), CHARGE, y=-400))
    policy, head = HeuristicPolicy(), WAVES | {"name": "HydraHeadImmortalSummoner", "y": -104, "hpFrac": 0.9}
    for age in CHARGE:
        assert step(policy, (0, 0), head | {"windup": {"name": ROAR, "ago": age}})[1] != DASH


def test_a_pose_seen_late_has_no_known_end():
    policy = HeuristicPolicy()
    poses(policy, (0, 0), CHARGE, late=True)
    assert policy._hydra_heads[1].pose_late
    assert not policy._hydra_due_roars([(104, 0, -104, WAVES | {"y": -104, "angle": 270})])


def test_the_roar_is_due_only_once_a_dash_would_meet_its_waves():
    policy, due = HeuristicPolicy(), {}
    for age in CHARGE:
        poses(policy, (0, 0), (age,))
        due[age] = len(policy._hydra_due_roars([(104, 0, -104, WAVES | {"y": -104, "angle": 270})]))
    assert due == {0.65: 0, 0.75: 0, 0.85: 0, 0.95: 1, 1.05: 1}


@pytest.mark.parametrize("change", ["none", "released", "no pose now", "other side head", "far"])
def test_a_due_roar_ends_with_its_pose_and_only_counts_near_a_wavemaker(change):
    policy = HeuristicPolicy()
    poses(policy, (0, 0), CHARGE)
    head, row = policy._hydra_heads[1], WAVES | {"y": -104, "angle": 270}
    if change == "released":
        head.release = head.posed
    elif change == "no pose now":
        head.posed -= 0.1
    elif change == "other side head":
        row["name"] = "HydraHeadDartmaker"
    distance = 400 if change == "far" else 104
    assert len(policy._hydra_due_roars([(distance, 0, -distance, row)])) == (change == "none")


def test_a_pose_held_past_its_end_is_no_longer_due():
    policy = HeuristicPolicy()
    row = (104, 0, -104, WAVES | {"y": -104, "angle": 270})
    due = {}
    for age in (*CHARGE, 1.15, 1.25, 1.35, 1.75):
        poses(policy, (0, 0), (age,))
        due[age] = bool(policy._hydra_due_roars([row]))
    assert due[1.15] and due[1.25] and not due[1.35] and not due[1.75]


def side_poses(policy, ages, *, x=90, name="HydraHeadWavemaker", **pose):
    """A side head east of the hero, turned to him, winds up (handoff 363)."""
    head = wave(None) | {"x": x, "name": name, "boss": False, "angle": 180}
    actions = [step(policy, (0, 0), FAR, head | {"windup": {"name": ROAR, "ago": age, **pose}}) for age in ages]
    return actions, policy._hydra_due_roars([(x, x, 0, head)])


def test_beside_a_side_head_he_dashes_before_its_waves_leave():
    actions, due = side_poses(HeuristicPolicy(), CHARGE)
    assert not any(button == DASH for _, button, _ in actions[:3])
    assert any(button == DASH for _, button, _ in actions[3:])
    roar, = due
    assert roar.side and math.degrees(roar.half) == pytest.approx(10) and math.degrees(roar.axis) == pytest.approx(180)


@pytest.mark.parametrize("ages, change", [
    (CHARGE, {"late": True}), ((*CHARGE, 1.15, 1.3), {}), (CHARGE, {"x": 400}),
    (CHARGE, {"name": "HydraHeadSlammer"}), (CHARGE, {"name": "HydraHeadDartmaker"})])
def test_no_side_roar_is_due_without_a_known_end_near_him(ages, change):
    assert not side_poses(HeuristicPolicy(), ages, **change)[1]


@pytest.mark.parametrize("ages, axis", [((0.05, 0.09), 200), ((0.05, 0.02), 230)])
def test_a_volleys_wave_flies_along_the_facing_seen_closest_to_its_launch(ages, axis):
    """The head turns on once a shot has left. The second shot left just before the
    decision before, or 0.02 s before this one."""
    policy = HeuristicPolicy()
    main_roar(policy, (0, 200), ages, angles=(200, 230))
    assert math.degrees(policy._hydra_roars[-1].axis) == pytest.approx(axis)


def test_a_facing_seen_long_before_the_launch_is_not_used():
    policy = HeuristicPolicy()
    main_roar(policy, (0, 200), (0.05,), angles=(200,))
    head = policy._hydra_heads[1]
    head.facing = head.facing[0] - 0.2, head.facing[1]  # it was out of view since
    step(policy, (0, 200), WAVES | {"y": -200, "hpFrac": 0.6, "firedAgo": 0.09, "angle": 230})
    assert math.degrees(policy._hydra_roars[-1].axis) == pytest.approx(230)
