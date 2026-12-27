"""Alecto's thrown saws with a room map (handoff 154), through policy.act.

The arena is synthetic: four walls round an open floor, so no local room
export is needed."""

import math

import numpy as np
import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy, alecto_saws
from agent.policy.alecto_saws import SawCloud

BOSS = 5000.0, 4500.0
VISIT = "A_Boss02", 14
DOOR = {"id": 1, "x": 5000.0, "y": 3400.0, "lit": False}


def wall(item, left, top, right, bottom):
    return {"id": item, "kind": "Tile64Iso", "vertices": [[left, top], [right, top], [right, bottom], [left, bottom]]}


@pytest.fixture(scope="module")
def arena():
    return planner.RoomGrid({
        "room": "A_Boss02", "gap_polygons": [], "anchors": {"1": [DOOR["x"], DOOR["y"]]},
        "blocking_polygons": [wall(11, 3300, 3300, 6700, 3500), wall(12, 3300, 5500, 6700, 5700),
                              wall(13, 3300, 3500, 3500, 5500), wall(14, 6500, 3500, 6700, 5500)]})


@pytest.fixture(autouse=True)
def mapped(monkeypatch, arena):
    monkeypatch.setattr(planner, "load", lambda *args, **kwargs: arena)


class Fight:
    """Feeds policy.act a fight at 0.1 s a decision (two frames of 0.05 s)."""

    def __init__(self, hero, facing=180.0, boss=BOSS, stalls=False):
        self.policy = HeuristicPolicy(infer_stalls=stalls)
        self.hero, self.facing, self.boss = hero, facing, boss
        self.hp, self.fired, self.frames = 200, None, 0

    def obs(self, pose=None):
        enemy = {"id": 510595, "name": "Harpy2", "x": self.boss[0], "y": self.boss[1], "angle": self.facing,
                 "boss": True, "los": True, "hpFrac": 0.7}
        if pose is not None:
            enemy["windup"] = {"kind": "pose", "name": "AlectoWhipShotCharge", "ago": pose}
        if self.fired is not None:
            enemy["firedAgo"] = self.fired
        obs = {"hero": {"x": self.hero[0], "y": self.hero[1], "angle": 0.0, "weapon": "SwordWeapon",
                        "hp": self.hp, "maxHp": 200},
               "room": {"name": "A_Boss02", "depth": 14, "combat": True}, "doors": [DOOR],
               "enemies": [enemy], "elapsed_frames": self.frames}
        self.frames = 2
        return obs

    def act(self, pose=None):
        action = tuple(map(int, self.policy.act(self.obs(pose))))
        if self.fired is not None:
            self.fired += 0.1
        return action

    def throw(self):
        for tick in range(10):
            self.act(tick / 10)
        self.fired = 0.05
        return self.act()


def place(fight, x, y, heading):
    """Put every guess at one spot. Policies without a cloud ignore it."""
    cloud = getattr(fight.policy, "_alecto_saws", None)
    if cloud is not None:
        cloud._rows[:, 0], cloud._rows[:, 1], cloud._rows[:, 2] = x, y, heading


def test_swings_while_the_saw_flies_away():
    # Main orbits for 6 s after the pose. Thrown away from him, the saw
    # needs about 5 s to turn round at 35 degrees a second.
    fight = Fight((5150.0, 4500.0), facing=180.0)
    fight.throw()
    buttons = [fight.act()[1] for _ in range(12)]
    assert ATTACK in buttons


def test_leaves_a_swing_when_the_saw_is_on_him():
    # Main's window has run out, so it swings into the returning saw.
    fight = Fight((5150.0, 4500.0))
    fight.throw()
    for _ in range(65):
        fight.act()
    place(fight, 5300.0, 4500.0, math.pi)
    move, button, _ = fight.act()
    assert move and button == IDLE


def test_walks_out_of_the_saws_path():
    fight = Fight((4600.0, 4500.0), facing=180.0)
    fight.throw()
    cloud = fight.policy._alecto_saws
    assert cloud.alive
    place(fight, 4800.0, 4500.0, math.pi)
    move, button, _ = fight.act()
    assert move and button != ATTACK
    dx, dy = combat_direction(move - 1)
    reach = 540 * 0.6
    walk = (((0.6, (4600 + dx * reach, 4500 + dy * reach)),), 0.0)
    walked, stood = cloud.landing([walk, ((), 0.0)], 0.6)
    assert walked < stood - 0.15


def test_unmapped_room_keeps_the_fixed_orbit(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda *args, **kwargs: None)
    fight = Fight((5150.0, 4500.0))
    fight.throw()
    actions = [fight.act() for _ in range(8)]
    assert all(move and button != ATTACK for move, button, _ in actions)
    assert not fight.policy._alecto_saws.ready


def test_rage_hold_keeps_priority():
    fight = Fight((4600.0, 4500.0))
    fight.throw()
    policy = fight.policy
    place(fight, 4600.0, 4500.0, math.pi)
    obs = fight.obs()
    targets = [(400.0, 400.0, 0.0, obs["enemies"][0])]
    hold = 0, IDLE, 0
    steered = policy._alecto_saw_walk(hold, obs, (4600.0, 4500.0), targets, [], takeover=True)
    assert steered != hold  # without the hold he would leave
    policy._alecto_rage_until = policy._game_now + 2
    assert policy._alecto_saw_walk(hold, obs, (4600.0, 4500.0), targets, [], takeover=True) == hold


def test_moving_dodge_is_left_alone():
    fight = Fight((4600.0, 4500.0))
    fight.throw()
    policy = fight.policy
    place(fight, 4600.0, 4500.0, math.pi)
    obs = fight.obs()
    targets = [(400.0, 400.0, 0.0, obs["enemies"][0])]
    for action in ((3, IDLE, 0), (3, DASH, 0)):
        assert policy._alecto_saw_walk(action, obs, (4600.0, 4500.0), targets, []) == action


def test_a_moving_cast_counts_as_standing():
    fight = Fight((4600.0, 4500.0))
    fight.throw()
    policy = fight.policy
    place(fight, 4800.0, 4500.0, math.pi)
    obs = fight.obs()
    targets = [(400.0, 400.0, 0.0, obs["enemies"][0])]
    best, _, _ = policy._alecto_saw_walk((0, IDLE, 0), obs, (4600.0, 4500.0), targets, [], takeover=True)
    assert best
    # A cast roots him, so even the best heading has to drop it.
    assert policy._alecto_saw_walk((best, CAST, 0), obs, (4600.0, 4500.0), targets, [],
                                   takeover=True) == (best, IDLE, 0)


def observed(cloud, grid, seconds, hero, boss, start=0.0, hp=200):
    for tick in range(1, round(seconds / 0.1) + 1):
        now = start + tick * 0.1
        cloud.observe(("A_Boss02", 14), now, {"hero": {"x": hero[0], "y": hero[1], "hp": hp}},
                      {**boss, "firedAgo": now}, grid, True, None, True)
    return now


def launched(grid, hero=(4300.0, 4500.0), angle=180.0, mirror=None, release=True, shown=(True, True), **late):
    """A throw seen from `hero`; `late` changes her row at the release.
    `shown`: whether she is on screen during the pose and at the release."""
    cloud = SawCloud()
    boss = {"x": BOSS[0], "y": BOSS[1], "angle": angle}
    obs = {"hero": {"x": hero[0], "y": hero[1], "hp": 200}}
    for ago in (0.8, 0.9, 1.0):
        pose = {"windup": {"name": "AlectoWhipShotCharge", "ago": ago}}
        cloud.observe(VISIT, ago - 1.05, obs, {**boss, **pose}, grid, True, mirror, shown[0])
    if release:
        cloud.observe(VISIT, 0.05, obs, {**boss, "firedAgo": 0.05, **late}, grid, True, mirror, shown[1])
    return cloud, boss


def test_cloud_follows_the_launch_then_turns_back_at_a_wall_and_expires(arena):
    cloud, boss = launched(arena)
    hero = 3600.0, 4500.0
    assert cloud.alive
    observed(cloud, arena, 2.0, hero, boss, 0.05)
    assert cloud._rows[:, 0].mean() == pytest.approx(BOSS[0] - 820, abs=120)
    now = observed(cloud, arena, 2.5, hero, boss, 2.05)
    assert (cloud._rows[:, 0] > 3400).all()
    observed(cloud, arena, 8.0, hero, boss, now)
    assert not cloud.alive


def test_cloud_forgets_when_the_visit_changes(arena):
    cloud, boss = launched(arena)
    cloud.observe(("A_Boss02", 15), 0.1, {"hero": {"x": 4600.0, "y": 4500.0, "hp": 200}}, boss, arena, True, None, True)
    assert not cloud.alive


def test_unseen_guesses_spread_faster(monkeypatch, arena):
    spreads = []
    for factor in (alecto_saws._UNSEEN, 1.0):
        monkeypatch.setattr(alecto_saws, "_UNSEEN", factor)
        cloud, boss = launched(arena)
        observed(cloud, arena, 1.0, (6300.0, 4500.0), boss, 0.05)  # more than the view away
        assert cloud.alive  # following a throw out of view is fine
        spreads.append(cloud._rows[:, 1].std())
    assert spreads[0] > 1.15 * spreads[1]


def test_decisions_repeat():
    runs = []
    for _ in range(2):
        fight = Fight((4600.0, 4500.0))
        fight.throw()
        runs.append([fight.act() for _ in range(20)])
    assert runs[0] == runs[1]


# Visible information: pose, release and facing must all be on screen.

def test_a_throw_off_screen_starts_no_cloud():
    fight = Fight((3700.0, 4500.0), boss=(4900.0, 4500.0))
    fight.throw()
    assert not fight.policy._alecto_saws.alive
    fight = Fight((4600.0, 4500.0))
    fight.throw()
    assert fight.policy._alecto_saws.alive


@pytest.mark.parametrize("camera, seen", [
    ((4600.0, 4300.0), True),    # held 200 above the hero: she is 600 above him and still drawn
    ((4600.0, 4700.0), False),   # held 200 below him: at 600 she is cut off
])
def test_the_camera_decides_whether_a_throw_was_seen(camera, seen):
    """At an arena edge the camera stops and the hero leaves its centre."""
    fight = Fight((4600.0, 4500.0), boss=(4600.0, 3900.0), facing=270.0)
    plain = fight.obs
    fight.obs = lambda pose=None: {**plain(pose), "view": {
        "x": camera[0], "y": camera[1], "halfWidth": 1067.0, "halfHeight": 600.0}}
    fight.throw()
    assert fight.policy._alecto_saws.alive == seen


def test_a_throw_partly_off_screen_starts_no_cloud(arena):
    cloud, _ = launched(arena, shown=(True, False))
    assert not cloud.alive
    assert cloud.uncovered(0.1, 6.0)
    assert not launched(arena, shown=(False, True))[0].alive


def test_a_pose_that_ended_without_a_release_is_covered_at_once(arena):
    """The orbit must not wait for the release to be given up (154's gap)."""
    cloud, boss = launched(arena, release=False)
    assert not cloud.uncovered(-0.05, 6.0)  # still drawn: nothing thrown yet
    cloud.observe(VISIT, 0.05, {"hero": {"x": 4300.0, "y": 4500.0, "hp": 200}}, boss, arena, True, None, True)
    assert cloud.uncovered(0.05, 6.0)
    assert not cloud.uncovered(6.5, 6.0)


def test_a_saw_leaves_a_wall_near_its_normal_and_waits_before_homing(arena):
    cloud, _ = launched(arena)
    face = 3500.0 + 1.25 * 90  # its body, not its centre, meets the left wall
    heading = math.radians(150)  # up and to the left, 30 degrees off the normal
    rows = np.array([[face + 5, 4500.0, heading, math.radians(35), 0.0, 1.0, 0.0]])
    cloud._step(rows, 3600.0, 5400.0, 1 / 30)
    assert rows[0, 0] == face + 5  # turned at the wall, not in it
    # Straight back is -30 degrees, the normal 0: 85% of the way.
    assert math.remainder(rows[0, 2] - math.radians(-30 * 0.15), math.tau) == pytest.approx(0, abs=0.03)
    before = rows[0, 2]
    for _ in range(7):
        cloud._step(rows, 3600.0, 5400.0, 1 / 30)
    assert rows[0, 2] == before
    for _ in range(3):
        cloud._step(rows, 3600.0, 5400.0, 1 / 30)
    assert rows[0, 2] != before


def test_a_saw_leaves_a_sloping_wall_on_the_right_side():
    """The real arena's walls slope: normal (0.447, 0.894), body pad 50.3."""
    tile = {"id": 1, "kind": "Tile64Iso", "vertices": [[4000, 4000], [6000, 3000], [6000, 2800], [4000, 3800]]}
    grid = planner.RoomGrid({"room": "A_Boss02", "gap_polygons": [], "anchors": {}, "blocking_polygons": [tile]})
    cloud = SawCloud()
    cloud._walls = alecto_saws.arena(grid)
    nx, ny = 1 / math.sqrt(5), 2 / math.sqrt(5)
    pad = 1.25 * 90 * nx  # the 90 by 45 body: both corners reach equally far here
    for gap, turned in ((pad + 20, False), (pad + 5, True)):
        rows = np.array([[5000 + gap * nx, 3500 + gap * ny, math.radians(90), 0.0, 0.0, 1.0, 0.0]])
        cloud._step(rows, 5000.0, 5000.0, 1 / 30)  # flying up into it
        assert (rows[0, 6] > 0) == turned
    away = math.cos(rows[0, 2]) * nx - math.sin(rows[0, 2]) * ny
    assert away > 0.95  # leaves close to the normal, down and to the right


def test_saws_fly_over_the_pillars():
    pillar = {"id": 5, "kind": "TartarusPillarBase04", "vertices": [[4400, 4400], [4600, 4400], [4600, 4600], [4400, 4600]]}
    tile = wall(11, 3300, 3300, 6700, 3500)
    grid = planner.RoomGrid({"room": "A_Boss02", "gap_polygons": [], "anchors": {}, "blocking_polygons": [tile, pillar]})
    assert len(alecto_saws.arena(grid)) == 1


def test_a_release_without_a_facing_starts_no_cloud(arena):
    assert not launched(arena, angle=None)[0].alive


# Walks are scored only as far as the terrain allows.

def test_scored_walks_stay_out_of_walls(monkeypatch, arena):
    fight = Fight((6350.0, 4500.0), boss=(6000.0, 4500.0))  # 150 units from the right wall
    fight.throw()
    place(fight, 6150.0, 4500.0, 0.0)
    plans, landing = [], SawCloud.landing
    monkeypatch.setattr(SawCloud, "landing", lambda self, rows, horizon: (
        plans.extend(rows), landing(self, rows, horizon))[1])
    fight.act()
    ends = [leg for legs, _ in plans for leg in legs]
    assert len(ends) > 3
    for _, (x, y) in ends:
        assert not any(arena._intersecting_polygons(fight.hero, (x, y), kind="wall"))
    lengths = [math.dist(fight.hero, point) for _, point in ends]
    assert min(lengths) < 250 < max(lengths)  # short beside the wall, whole elsewhere


def test_his_own_walk_is_scored_like_the_others(monkeypatch):
    fight = Fight((6350.0, 4500.0), boss=(6000.0, 4500.0))
    fight.throw()
    place(fight, 6150.0, 4500.0, 0.0)
    policy, obs = fight.policy, fight.obs()
    plans, landing = [], SawCloud.landing
    monkeypatch.setattr(SawCloud, "landing", lambda self, rows, horizon: (
        plans.append(rows), landing(self, rows, horizon))[1])
    right = next(move for move in range(1, 9) if combat_direction(move - 1)[0] > 0.999)
    policy._alecto_saw_steer((right, IDLE, 0), obs, fight.hero, fight.boss, False, [])
    (legs, _), = plans[0]
    assert legs[0][1][0] <= 6500


# A saw past its life cannot hit.

def test_an_expiring_saw_lands_nothing():
    fight = Fight((4600.0, 4500.0))
    fight.throw()
    place(fight, 4600.0, 4500.0, 0.0)
    cloud = fight.policy._alecto_saws
    stand = [((), 0.0)]
    assert cloud.landing(stand, 0.6)[0] > 1
    cloud._born[:] = cloud._seen - 11.999
    assert cloud.landing(stand, 0.6)[0] == 0
    cloud._born[:] = cloud._seen - 11.8
    assert 0 < cloud.landing(stand, 0.6)[0] <= 1


# A drawn throw without a cloud keeps the old orbit.

def orbits(fight, decisions=8):
    actions = [fight.act() for _ in range(decisions)]
    return all(move and button != ATTACK for move, button, _ in actions)


def test_a_missed_launch_keeps_the_orbit():
    fight = Fight((5150.0, 4500.0))
    for tick in range(10):
        fight.act(tick / 10)
    for _ in range(4):
        fight.act()  # the pose ends; firedAgo never restarts
    assert not fight.policy._alecto_saws.alive
    assert orbits(fight)


def test_a_map_lapse_keeps_the_orbit(monkeypatch, arena):
    fight = Fight((5150.0, 4500.0))
    fight.throw()
    assert fight.policy._alecto_saws.alive
    monkeypatch.setattr(planner, "load", lambda *args, **kwargs: None)
    fight.act()
    monkeypatch.setattr(planner, "load", lambda *args, **kwargs: arena)
    fight.act()
    assert fight.policy._alecto_saws.ready and not fight.policy._alecto_saws.alive
    assert orbits(fight)


def test_a_lapse_during_the_charge_keeps_the_orbit(monkeypatch, arena):
    fight = Fight((5150.0, 4500.0))
    for tick in range(10):
        monkeypatch.setattr(planner, "load", lambda *args, tick=tick, **kwargs: None if tick == 9 else arena)
        fight.act(tick / 10)
    monkeypatch.setattr(planner, "load", lambda *args, **kwargs: arena)
    fight.fired = 0.05
    assert orbits(fight)


def test_a_covered_throw_does_not_hide_an_earlier_missed_one(arena):
    cloud, boss = launched(arena, release=False)
    obs = {"hero": {"x": 4300.0, "y": 4500.0, "hp": 200}}
    for tick in range(5, 15):  # the first release never shows, then a second throw
        pose = {"windup": {"name": "AlectoWhipShotCharge", "ago": (tick - 5) / 10}}
        cloud.observe(VISIT, tick / 10, obs, {**boss, **pose}, arena, True, None, True)
    cloud.observe(VISIT, 1.55, obs, {**boss, "firedAgo": 0.05}, arena, True, None, True)
    assert cloud.alive
    assert cloud.uncovered(1.6, 6.0)
    assert not cloud.uncovered(6.5, 6.0)


# Failed headings close, and open again as for the ranged walks (handoff 186).

def test_blocked_headings_are_remembered_after_the_orbit_window():
    fight = Fight((4600.0, 4500.0), stalls=True)
    fight.throw()
    for tick in range(65):
        fight.hero = 4600.0, 4500.0 + 30 * (tick % 2)  # no stall on the way
        fight.act()
    policy = fight.policy
    assert policy._game_now - policy._alecto_saws._starts[policy._alecto_saws._fired] > 6
    fight.hero, moves = (4600.0, 4500.0), []
    for _ in range(4):
        place(fight, 4750.0, 4500.0, math.pi)
        moves.append(fight.act()[0])  # he never moves
    assert policy._walk_cue[0] == "alecto cloud"
    assert len(set(moves)) == 4
    policy._alecto_saws.reset()
    fight.act()
    assert policy._walk_cue is None


def test_a_blocked_heading_returns_once_he_has_moved_on():
    fight = Fight((4600.0, 4500.0), stalls=True)
    fight.throw()
    for tick in range(65):
        fight.hero = 4600.0, 4500.0 + 30 * (tick % 2)  # no stall on the way
        fight.act()
    fight.hero = 4600.0, 4500.0
    place(fight, 4750.0, 4500.0, math.pi)
    first = fight.act()[0]
    place(fight, 4750.0, 4500.0, math.pi)
    fight.act()
    assert first in fight.policy._failed_moves
    fight.hero = 4600.0, 4700.0
    place(fight, 4750.0, 4700.0, math.pi)
    fight.act()
    assert first not in fight.policy._failed_moves


# Edges of a visit.

def test_leaving_the_room_forgets_the_cloud():
    fight = Fight((4600.0, 4500.0))
    fight.throw()
    obs = fight.obs()
    obs["room"] = {"name": "A_PostBoss01", "depth": 15, "combat": False}
    obs["enemies"] = []
    fight.policy.act(obs)
    cloud = fight.policy._alecto_saws
    assert not cloud.alive and not cloud.uncovered(fight.policy._game_now, 6.0)
    fight.act()  # the same depth again, as in the next escape attempt
    assert not cloud.alive


@pytest.mark.parametrize("change", ["dead", "silence"])
def test_death_and_a_long_silence_hand_over_to_the_orbit(arena, change):
    cloud, boss = launched(arena)
    hero = {"x": 4300.0, "y": 4500.0, "hp": 200, "dead": change == "dead"}
    now = 0.1 if change == "dead" else 3.0
    cloud.observe(VISIT, now, {"hero": hero}, boss, arena, True, None, True)
    assert not cloud.alive
    assert cloud.uncovered(now, 6.0)


def test_a_pause_leaves_the_cloud_where_it_was(arena):
    cloud, boss = launched(arena)
    before = cloud._rows.copy()
    for _ in range(50):
        cloud.observe(VISIT, 0.05, {"hero": {"x": 4300.0, "y": 4500.0, "hp": 200}},
                      {**boss, "firedAgo": 0.05}, arena, True, None, True)
    assert (cloud._rows == before).all()


def test_a_hit_read_while_time_stands_still_still_counts(arena):
    cloud, boss = launched(arena)
    hero, half = (4300.0, 4500.0), len(cloud._rows) // 2
    cloud._rows[:half, :2], cloud._rows[half:, :2] = hero, (5600.0, 5200.0)
    cloud._rows[:, 2] = 0.0
    cloud.observe(VISIT, 0.05, {"hero": {"x": hero[0], "y": hero[1], "hp": 193}}, boss, arena, True, None, True)
    observed(cloud, arena, 0.1, hero, boss, 0.05, hp=193)
    assert cloud._rows[:half, 5].sum() > 0.7


@pytest.mark.parametrize("bad", [0.0, math.nan, math.inf, -1.0])
def test_useless_weights_start_even(arena, bad):
    cloud, boss = launched(arena)
    cloud._rows[:, 5] = bad
    observed(cloud, arena, 0.1, (4300.0, 4500.0), boss, 0.05)
    assert cloud._rows[:, 5] == pytest.approx(1 / len(cloud._rows))


# What the cloud learns.

def halves(grid, hp):
    """Half the guesses on the hero, half far off, then one step at `hp`."""
    cloud, boss = launched(grid)
    hero, half = (4300.0, 4500.0), len(cloud._rows) // 2
    cloud._rows[:half, :2] = hero
    cloud._rows[half:, :2] = 5600.0, 5200.0
    cloud._rows[:, 2] = 0.0
    observed(cloud, grid, 0.1, hero, boss, 0.05, hp=hp)
    near = np.hypot(cloud._rows[:, 0] - hero[0], cloud._rows[:, 1] - hero[1]) < 400
    return cloud._rows[near, 5].sum(), near.sum()


def test_a_hit_favours_the_guesses_near_him(arena):
    assert halves(arena, hp=193)[0] > 0.7
    assert halves(arena, hp=200)[0] < 0.5
    assert halves(arena, hp=170)[0] < 0.5  # too large for a saw


def test_repeated_hits_resample_onto_him(arena):
    cloud, boss = launched(arena)
    hero, half = (4300.0, 4500.0), 6
    cloud._rows[:, 2] = 0.0
    cloud._rows[:, :2] = 5600.0, 5200.0
    cloud._rows[:half, :2] = hero
    observed(cloud, arena, 0.1, hero, boss, 0.05, hp=193)
    observed(cloud, arena, 0.1, hero, boss, 0.15, hp=186)
    near = np.hypot(cloud._rows[:, 0] - hero[0], cloud._rows[:, 1] - hero[1]) < 400
    assert near.sum() > 2 * half
    assert len(cloud._rows) == 48


def test_a_mirrored_room_mirrors_the_launch(arena):
    # World x 4300 is map x 5700; she stands at 5000 either way.
    cloud, _ = launched(arena, mirror=10000.0)
    assert cloud.alive
    assert (np.cos(cloud._rows[:, 2]) > 0.9).all()  # drawn facing left, mapped right
    plain, _ = launched(arena)
    assert (np.cos(plain._rows[:, 2]) < -0.9).all()
    up, _ = launched(arena, angle=90.0, mirror=10000.0)
    assert (np.sin(up._rows[:, 2]) > 0.9).all()


@pytest.mark.parametrize("entered", [6, 9])
def test_a_throw_whose_charge_began_off_screen_keeps_the_orbit(entered):
    """Its length is unknown, so a normal saw must not pass for an enraged one."""
    fight = Fight((4600.0, 4500.0), boss=(4600.0, 3900.0), facing=270.0)
    plain = fight.obs
    fight.obs = lambda pose=None: {**plain(pose), "view": {
        "x": 4600.0, "y": 4500.0, "halfWidth": 1067.0, "halfHeight": 600.0}}
    for tick in range(10):
        if tick == entered:
            fight.boss = 4600.0, 4100.0
        fight.act(tick / 10)
    fight.fired = 0.05
    fight.act()
    cloud = fight.policy._alecto_saws
    assert not cloud.alive
    assert cloud.uncovered(fight.policy._game_now, 6.0)


def test_a_new_boss_starts_without_saws():
    fight = Fight((4600.0, 4500.0))
    fight.throw()
    assert fight.policy._alecto_saws.alive
    fight.fired = None
    plain = fight.obs
    def other(pose=None):
        obs = plain(pose)
        obs["enemies"][0]["id"] = 7
        return obs
    fight.obs = other
    fight.act()
    assert not fight.policy._alecto_saws.alive


def test_a_long_silence_loses_the_saws_but_keeps_him_guarded(arena):
    cloud, boss = launched(arena)
    cloud.observe(VISIT, 1.5, {"hero": {"x": 4300.0, "y": 4500.0, "hp": 200}}, boss, arena, True, None, True)
    assert not cloud.alive
    assert cloud.uncovered(1.5, 6.0)


@pytest.mark.parametrize("charge, enraged", [(0.95, 0.0), (0.62, 1.0)])
def test_the_length_of_the_charge_tells_the_saws_apart(arena, charge, enraged):
    cloud, boss = SawCloud(), {"x": BOSS[0], "y": BOSS[1], "angle": 180.0}
    obs = {"hero": {"x": 4300.0, "y": 4500.0, "hp": 200}}
    for now in np.arange(0.0, charge, 0.1):
        pose = {"windup": {"name": "AlectoWhipShotCharge", "ago": now}}
        cloud.observe(VISIT, now, obs, {**boss, **pose}, arena, True, None, True)
    cloud.observe(VISIT, charge + 0.05, obs, {**boss, "firedAgo": 0.05}, arena, True, None, True)
    assert set(cloud._rows[:, 4]) == {enraged}


def test_a_dash_chosen_by_a_reflex_is_kept(monkeypatch):
    monkeypatch.setattr(HeuristicPolicy, "_alecto_saw_steer", lambda *args: pytest.fail("the dash was weighed"))
    fight = Fight((4600.0, 4500.0))
    fight.policy._alecto_saws = launched(planner.load("A_Boss02"))[0]
    fight.policy._alecto_saw_start = 0.0
    obs, policy = fight.obs(), fight.policy
    targets = [(400.0, 0, None, obs["enemies"][0])]
    action = 3, DASH, 0
    assert policy._alecto_saw_walk(action, obs, fight.hero, targets, [], takeover=True) == action


def ridden(losses, hero=(4500.0, 4500.0), boss=BOSS):
    """Well after the throw, the saw sits on him; `losses` is the HP he loses before each decision."""
    fight = Fight(hero, facing=180.0, boss=boss)
    fight.throw()
    for _ in range(65):
        fight.act()
    actions = []
    for lost in losses:
        place(fight, fight.hero[0] + 60, fight.hero[1], math.pi)
        fight.hp -= lost
        actions.append(fight.act())
    return fight, actions


def test_he_dashes_off_a_saw_that_hits_twice_running():
    _, actions = ridden([7, 0, 7])
    assert [button == DASH for _, button, _ in actions] == [False, False, True]


@pytest.mark.parametrize("losses", [
    [7, 0, 0, 0, 0, 7],  # two saws, or one that came back: 0.5 s apart
    [4, 0, 4],           # the size of a bolt or beam
    [7, 0, 0, 0],
])
def test_other_losses_spend_no_dash(losses):
    _, actions = ridden(losses)
    assert all(button != DASH for _, button, _ in actions)


def test_the_dash_waits_for_its_recharge():
    fight, actions = ridden([7, 0, 7])
    assert actions[-1][1] == DASH
    for _ in range(3):  # 0.3 s after it, the saw still on him
        place(fight, fight.hero[0] + 60, fight.hero[1], math.pi)
        fight.hp -= 7
        assert fight.act()[1] != DASH


class Disc:
    """A drawn danger: clearance 1 at its edge, as the policy's own zones."""

    def __init__(self, x, y, radius):
        self.at, self.radius = (x, y), radius

    def clearance(self, start, end):
        return min(math.dist(self.at, start), math.dist(self.at, end)) / self.radius


def dashes(threats=(), hero=(4500.0, 4500.0), boss=BOSS, saw=(60.0, 0.0), heading=math.pi, action=(0, IDLE, 0)):
    """What the saw walk makes of `action` once a saw at `saw` from him has hit twice."""
    fight, _ = ridden([7, 0], hero, boss)
    policy, obs = fight.policy, fight.obs()
    place(fight, hero[0] + saw[0], hero[1] + saw[1], heading)
    policy._alecto_saws._struck = policy._game_now - 0.2, policy._game_now
    policy._previous_button = IDLE
    return policy, policy._alecto_saw_walk(action, obs, hero, [(500.0, 0, None, obs["enemies"][0])], [], threats=threats)


def landing(hero, move, far=300.0):
    dx, dy = combat_direction(move - 1)
    return hero[0] + dx * far, hero[1] + dy * far


def test_the_dash_does_not_go_the_saws_way():
    policy, (move, button, _) = dashes()
    assert button == DASH
    saws = policy._alecto_saws
    chosen = saws.landing([([(0.2, landing((4500.0, 4500.0), move))], 0.24)], 0.6)[0]
    along = saws.landing([([(0.2, (4200.0, 4500.0))], 0.24)], 0.6)[0]
    assert chosen < along - 0.3


def test_a_landing_in_something_drawn_has_a_price():
    hero = 4500.0, 4500.0
    _, (move, button, _) = dashes()
    assert button == DASH
    drawn = Disc(*landing(hero, move), 150.0)
    _, (other, button, _) = dashes([drawn])
    assert button != DASH or all(drawn.clearance(end, end) >= 1 for end in (
        landing(hero, other, 300 * part) for part in (0.75, 1.0, 1.3)))


def test_a_way_out_into_something_drawn_must_be_worth_it(monkeypatch):
    drawn = [Disc(4500.0, 4500.0, 1000.0)]  # every way out ends in it
    monkeypatch.setattr(SawCloud, "landing", lambda self, plans, look: [1.6, *[0.0] * (len(plans) - 1)])
    assert dashes()[1][1] == DASH and dashes(drawn)[1][1] != DASH
    monkeypatch.setattr(SawCloud, "landing", lambda self, plans, look: [1.7, *[0.0] * (len(plans) - 1)])
    assert dashes(drawn)[1][1] == DASH


def test_a_saw_far_away_spends_no_dash():
    assert dashes(saw=(1500.0, 0.0), heading=0.0)[1][1] != DASH


class Right:
    """Everything to the right of a line is dangerous."""

    def __init__(self, x):
        self.x = x

    def clearance(self, start, end):
        return 0.0 if end[0] > self.x else 2.0


def test_no_dash_into_a_wall():
    # Only the way left is free of what is drawn; beside the left wall he does not take it.
    _, (move, button, _) = dashes([Right(4350.0)])
    assert button == DASH and combat_direction(move - 1)[0] < -0.4
    _, (move, button, _) = dashes([Right(3470.0)], hero=(3620.0, 4500.0), boss=(4100.0, 4500.0))
    assert button != DASH or combat_direction(move - 1)[0] > -0.4


def test_one_loss_counts_once_while_time_stands_still(arena):
    cloud, _ = launched(arena)
    obs = {"hero": {"x": 4300.0, "y": 4500.0, "hp": 200, "maxHp": 200}}
    start = cloud._seen + 0.1
    for at, hp in ((start, 200), (start + 0.1, 193), (start + 0.1, 193), (start + 0.1, 193)):
        obs["hero"]["hp"] = hp
        cloud.observe(cloud._visit, at, obs, None, arena, True, cloud._mirror, True)
    assert not cloud.riding(start + 0.1)
    obs["hero"]["hp"] = 186
    cloud.observe(cloud._visit, start + 0.3, obs, None, arena, True, cloud._mirror, True)
    assert cloud.riding(start + 0.3)
    obs["hud"] = False  # the bar is gone: he cannot tell any more
    cloud.observe(cloud._visit, start + 0.35, obs, None, arena, True, cloud._mirror, True)
    assert not cloud.riding(start + 0.35)


def test_a_new_visit_forgets_the_hits():
    cloud = SawCloud()
    cloud._struck = 1.0, 1.2
    assert cloud.riding(1.25) and not cloud.riding(1.5)
    cloud.reset()
    assert not cloud.riding(1.25)


def test_he_dashes_also_instead_of_a_walk_out_of_something_else(monkeypatch):
    fight, _ = ridden([7, 0])
    policy, obs = fight.policy, fight.obs()
    policy._alecto_saws._struck = policy._game_now - 0.2, policy._game_now
    targets = [(500.0, 0, None, obs["enemies"][0])]
    assert policy._alecto_saw_walk((7, IDLE, 0), obs, fight.hero, targets, [])[1] == DASH
    # The hold in her rage keeps priority.
    policy._alecto_rage_until = policy._game_now + 1
    assert policy._alecto_saw_walk((7, IDLE, 0), obs, fight.hero, targets, []) == (7, IDLE, 0)


@pytest.mark.parametrize("circle", [(4500.0, 4500.0), (4800.0, 4650.0)])
def test_the_dash_is_told_what_is_drawn(monkeypatch, circle):
    # A circle on him makes the reflex walk, one beside him leaves the choice to the combat chooser.
    told = []
    monkeypatch.setattr(HeuristicPolicy, "_alecto_saw_dash", lambda self, *args: told.append(args[-1]))
    fight, _ = ridden([0])
    told.clear()
    obs = fight.obs()
    obs["groundWarnings"] = [{"kind": "HarpyLightningAlecto", "x": circle[0], "y": circle[1], "age": 0.1}]
    fight.policy.act(obs)
    assert told and all(any(zone.clearance(circle, circle) < 1 for zone in threats) for threats in told)


@pytest.mark.parametrize("part", [0.75, 1.0, 1.3])
def test_every_landing_counts(monkeypatch, part):
    monkeypatch.setattr(SawCloud, "landing", lambda self, plans, look: [1.6, *[0.0] * (len(plans) - 1)])
    hero = 4500.0, 4500.0

    class Spot:
        def clearance(self, start, end):
            return 0.0 if abs(math.dist(hero, end) - 300 * part) < 5 else 2.0

    assert dashes([Spot()])[1][1] != DASH


def test_no_landing_where_an_unseen_circle_could_strike(monkeypatch):
    monkeypatch.setattr(HeuristicPolicy, "_lightning_landing_clear",
                        lambda self, end: abs(math.dist((4500.0, 4500.0), end) - 300) > 5)
    assert dashes()[1][1] != DASH


def test_both_walks_are_scored_as_far_as_the_floor_goes(monkeypatch):
    scored = []
    landing_of = SawCloud.landing
    monkeypatch.setattr(SawCloud, "landing", lambda self, plans, look: scored.append(plans) or landing_of(self, plans, look))
    left = next(move for move in range(1, 9) if combat_direction(move - 1)[0] < -0.99)
    hero = 3960.0, 4500.0  # the wall's edge is 460 units to the left
    dashes(hero=hero, boss=(4300.0, 4500.0), action=(left, IDLE, 0))
    (own, _), *plans = scored[-1]
    assert own and own[-1][1][0] < hero[0] - 100 and own[-1][1][0] > 3500
    assert all(3500 < x < 6500 and 3500 < y < 5500 for legs, _ in plans for _, (x, y) in legs)
    assert {immune for _, immune in plans} == {0.24}
    dashes(hero=hero, boss=(4300.0, 4500.0), action=(left, ATTACK, 0))
    assert not scored[-1][0][0]  # a swing keeps him where he is


def test_a_second_reading_of_a_moment_is_no_second_hit(arena):
    cloud, _ = launched(arena)
    at = cloud._seen + 0.1
    for hp in (193, 186, 179):
        cloud.observe(cloud._visit, at, {"hero": {"x": 4300.0, "y": 4500.0, "hp": hp, "maxHp": 200}}, None, arena, True,
                      cloud._mirror, True)
    assert not cloud.riding(at)


def test_losing_the_saws_forgets_the_hits(arena):
    cloud, _ = launched(arena)
    cloud._struck = 1.0, 1.2
    cloud._lose()
    assert not cloud.riding(1.25)
