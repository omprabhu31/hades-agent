"""Alecto's thrown saws with a room map (handoff 154), through policy.act.

The arena is synthetic: four walls round an open floor, so no local room
export is needed."""

import math

import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.alecto_saws import SawCloud

BOSS = 5000.0, 4500.0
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

    def __init__(self, hero, facing=180.0, boss=BOSS):
        self.policy = HeuristicPolicy(infer_stalls=False)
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
                      {**boss, "firedAgo": now}, grid, True, None)
    return now


def launched(grid, hero, angle=180.0):
    cloud = SawCloud()
    boss = {"x": BOSS[0], "y": BOSS[1], "angle": angle}
    obs = {"hero": {"x": hero[0], "y": hero[1], "hp": 200}}
    for ago in (0.8, 0.9, 1.0):
        pose = {"windup": {"name": "AlectoWhipShotCharge", "ago": ago}}
        cloud.observe(("A_Boss02", 14), ago - 1.05, obs, {**boss, **pose}, grid, True, None)
    cloud.observe(("A_Boss02", 14), 0.05, obs, {**boss, "firedAgo": 0.05}, grid, True, None)
    return cloud, boss


def test_cloud_follows_the_launch_then_turns_back_at_a_wall_and_expires(arena):
    hero = 3600.0, 4500.0
    cloud, boss = launched(arena, hero)
    assert cloud.alive
    observed(cloud, arena, 2.0, hero, boss, 0.05)
    assert cloud._rows[:, 0].mean() == pytest.approx(BOSS[0] - 820, abs=120)
    now = observed(cloud, arena, 2.5, hero, boss, 2.05)
    assert (cloud._rows[:, 0] > 3400).all()
    observed(cloud, arena, 8.0, hero, boss, now)
    assert not cloud.alive


def test_cloud_forgets_when_the_visit_changes(arena):
    cloud, boss = launched(arena, (4600.0, 4500.0))
    cloud.observe(("A_Boss02", 15), 0.1, {"hero": {"x": 4600.0, "y": 4500.0, "hp": 200}}, boss, arena, True, None)
    assert not cloud.alive


def test_unseen_guesses_spread_faster(arena):
    spreads = []
    for hero in ((4500.0, 4500.0), (6300.0, 4500.0)):  # near its path, or the whole view away
        cloud, boss = launched(arena, hero)
        observed(cloud, arena, 1.0, hero, boss, 0.05)
        spreads.append(cloud._rows[:, 1].std())
    assert spreads[1] > spreads[0]


def test_decisions_repeat():
    runs = []
    for _ in range(2):
        fight = Fight((4600.0, 4500.0))
        fight.throw()
        runs.append([fight.act() for _ in range(20)])
    assert runs[0] == runs[1]
