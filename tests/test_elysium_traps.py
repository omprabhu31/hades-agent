"""Elysium trap and flame-wheel avoidance from live086 poses."""

import math

import pytest

from agent.env.actions import DASH, IDLE
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy.heuristic import HeuristicPolicy


def _scene(hero, **parts):
    x, y, angle = hero
    obs = {"room": {"name": "C_Combat14", "depth": 33, "combat": True},
           "hero": {"x": x, "y": y, "angle": angle},
           "enemies": [], "traps": [], "breakables": [],
           "elapsed_frames": 2}
    obs.update(parts)
    return obs


def _away(move, hero, centre):
    """How far the move points from the hazard towards the hero's side of it."""
    dx, dy = hero[0] - centre[0], hero[1] - centre[1]
    mx, my = combat_direction(move - 1)
    return (dx * mx + dy * my) / math.hypot(dx, dy)


@pytest.fixture
def policy(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _name: None)
    return HeuristicPolicy(infer_stalls=False)


def test_flame_wheel_death_blast_walks_out_instead_of_sidestepping(policy):
    # live086 C_Combat13 frame 34315: charge still drawn, 54.2 away, blast one frame later.
    hero = (11915.3, 18858.6, 270)
    wheel = {"id": 1000013, "name": "ChariotSuicide", "x": 11928.8, "y": 18806.1,
             "angle": 256.4, "hpFrac": 1,
             "windup": {"kind": "pose", "name": "SuicideChariotAttackCharge", "ago": 4.06}}
    move, button, _aim = policy.act(_scene(hero, enemies=[wheel]))
    assert button in (DASH, IDLE)
    assert _away(move, hero, (wheel["x"], wheel["y"])) > 0.7


def test_flame_wheel_outside_the_blast_is_not_this_escape(policy):
    hero = (1000, 1000, 0)
    wheel = {"id": 1, "name": "ChariotSuicide", "x": 1400, "y": 1000, "angle": 180, "hpFrac": 1,
             "windup": {"kind": "pose", "name": "SuicideChariotAttackCharge", "ago": 0.4}}
    held = policy._elysium_hazard_escape
    policy._elysium_hazard_escape = lambda *args, **kwargs: None
    without = tuple(int(v) for v in policy.act(_scene(hero, enemies=[wheel])))
    policy._elysium_hazard_escape = held
    policy2 = HeuristicPolicy(infer_stalls=False)
    with_escape = tuple(int(v) for v in policy2.act(_scene(hero, enemies=[wheel])))
    # 400 away is outside the 220 death ellipse, so this reflex adds nothing.
    # The charge pose still belongs to the existing lunge sidestep.
    assert with_escape == without


def test_recorded_phalanx_fire_steps_off_the_statue(policy):
    # live086 C_Combat02 frame 28958: stood 76.6 from the statue as the spear fired.
    hero = (6693.8, 8655.7, 180)
    trap = {"id": 521128, "name": "PhalanxTrap", "x": 6664.2, "y": 8585,
            "disabled": False, "firedAgo": 0.06}
    before = math.dist(hero[:2], (trap["x"], trap["y"]))
    move, button, _aim = policy.act(_scene(hero, traps=[trap], room={"name": "C_Combat02", "depth": 30, "combat": True}))
    assert button in (DASH, IDLE)
    assert move
    mx, my = combat_direction(move - 1)
    after = math.dist((hero[0] + mx, hero[1] + my), (trap["x"], trap["y"]))
    assert after > before


def test_phalanx_pre_attack_steps_off_before_the_spear(policy):
    # Same standing pose as frame 28958, during the 0.5 s tell the log did not carry.
    hero = (6693.8, 8655.7, 180)
    trap = {"id": 521128, "name": "PhalanxTrap", "x": 6664.2, "y": 8585, "angle": 90,
            "disabled": False,
            "windup": {"kind": "pose", "name": "PhalanxTrapPreAttack", "ago": 0.2}}
    move, _button, _aim = policy.act(_scene(hero, traps=[trap]))
    assert _away(move, hero, (trap["x"], trap["y"])) > 0.5


def test_archer_windup_leaves_the_bolt_line(policy):
    hero = (400, 10, 0)
    trap = {"id": 7, "name": "ArcherTrap", "x": 0, "y": 0, "angle": 0, "disabled": False,
            "windup": {"kind": "pose", "name": "ArcherTrapPreAttack", "ago": 0.3}}
    move, button, _aim = policy.act(_scene(hero, traps=[trap]))
    assert button == IDLE  # the 2 s tell is long enough to walk off
    mx, my = combat_direction(move - 1)
    assert abs(10 + my) > abs(10)


def test_archer_bolt_already_past_is_not_a_line(policy):
    hero = (200, 0)
    trap = {"id": 7, "name": "ArcherTrap", "x": 0, "y": 0, "angle": 0, "disabled": False,
            "firedAgo": 3.2}
    policy._game_now = 10
    policy._remember_archers([trap])
    record = policy._archer_flights[7]
    # The bolt is 1600 ahead; the hero is behind its tail.
    assert policy._archer_side(record, hero) is None
    # A hero still on the line in front of that bolt is not clear.
    assert policy._archer_side(record, (1500, 20)) is not None


def test_tartarus_plate_is_outside_this_escape(policy):
    hero = (0, 0, 0)
    obs = _scene(hero, room={"name": "A_Combat01", "depth": 2, "combat": True},
                 traps=[{"id": 1, "name": "SpikeTrap", "x": 40, "y": 0, "disabled": False, "firedAgo": 0.1}],
                 enemies=[{"id": 2, "name": "HeavyMelee", "x": 200, "y": 0, "hpFrac": 1}])
    other = HeuristicPolicy(infer_stalls=False)
    other._elysium_hazard_escape = lambda *args, **kwargs: None
    assert tuple(int(v) for v in policy.act(obs)) == tuple(int(v) for v in other.act(obs))
