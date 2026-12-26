"""Elysium trap and flame-wheel avoidance from live086 poses."""

import math
import os
from pathlib import Path

import pytest

from agent.env.actions import DASH, IDLE
from agent.env.navigation import COMBAT_GUARD_STEP, combat_direction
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
    policy._elysium_close_escape = lambda *args, **kwargs: None
    policy._elysium_ballista = lambda *args, **kwargs: None
    without = tuple(int(v) for v in policy.act(_scene(hero, enemies=[wheel])))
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
    assert button == IDLE  # the tell is long enough to walk off
    mx, my = combat_direction(move - 1)
    assert abs(10 + my) > abs(10)
    assert policy.escape_reason[0] == "ballista"
    assert policy.escape_reason[1] == 7
    assert policy.escape_reason[2] == 0.3


def test_stale_ballista_fire_is_not_a_seen_launch(policy):
    # firedAgo without a wind-up on the previous decision is not a launch we watched.
    hero = (400, 10, 0)
    trap = {"id": 7, "name": "ArcherTrap", "x": 0, "y": 0, "angle": 0.2, "disabled": False,
            "firedAgo": 0.1}
    other = HeuristicPolicy(infer_stalls=False)
    other._elysium_close_escape = lambda *args, **kwargs: None
    other._elysium_ballista = lambda *args, **kwargs: None
    assert tuple(int(v) for v in policy.act(_scene(hero, traps=[trap]))) == tuple(
        int(v) for v in other.act(_scene(hero, traps=[trap])))
    assert 7 not in policy._archer_flights


def test_cancelled_windup_does_not_hold_the_line(policy):
    hero = (0, 200, 0)
    armed = {"id": 7, "name": "ArcherTrap", "x": 0, "y": 0, "angle": 0, "disabled": False,
             "windup": {"kind": "pose", "name": "ArcherTrapPreAttack", "ago": 0.4}}
    policy.act(_scene(hero, traps=[armed]))
    assert 7 in policy._archer_armed
    idle = {"id": 7, "name": "ArcherTrap", "x": 0, "y": 0, "angle": 0, "disabled": False}
    policy.act(_scene(hero, traps=[idle]))
    assert 7 not in policy._archer_armed
    assert 7 not in policy._archer_flights


def test_seen_launch_stays_live_between_two_and_four_seconds(policy):
    hero = (0, 200, 0)
    armed = {"id": 7, "name": "ArcherTrap", "x": 0, "y": 0, "angle": 0, "disabled": False,
             "windup": {"kind": "pose", "name": "ArcherTrapPreAttack", "ago": 1.5}}
    policy.act(_scene(hero, traps=[armed]))
    fired = {"id": 7, "name": "ArcherTrap", "x": 0, "y": 0, "angle": 0.4, "disabled": False,
             "firedAgo": 0.05}
    policy.act(_scene(hero, traps=[fired], elapsed_frames=2))
    assert 7 in policy._archer_flights
    later = {"id": 7, "name": "ArcherTrap", "x": 0, "y": 0, "angle": 0.2, "disabled": False}
    policy.act(_scene(hero, traps=[later], elapsed_frames=60))
    record = policy._archer_flights[7]
    age = policy._game_now - record[3]
    assert 2.0 <= age <= 4.5
    bolt = 180 + 500 * age
    assert policy._archer_side(record, (bolt + 40, 10), flight=True) is not None
    assert policy._archer_side(record, (bolt - 30, 0), flight=True) is None


def test_ballista_line_stops_at_the_first_wall(monkeypatch):
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    grid = planner.load("C_Combat08", runtime / "geometry")
    if grid is None:
        pytest.skip("requires C_Combat08 geometry")
    monkeypatch.setattr(planner, "load", lambda _name: grid)
    policy = HeuristicPolicy(infer_stalls=False)
    inside = (9250.9, 16960.8)
    # North of that spot, firing south. The south wall stops the bolt.
    trap_y = inside[1] - 400
    trap = {"id": 7, "name": "ArcherTrap", "x": inside[0], "y": trap_y, "angle": 270,
            "disabled": False,
            "windup": {"kind": "pose", "name": "ArcherTrapPreAttack", "ago": 0.2}}
    doors = [{"id": 535475, "x": 10925.8, "y": 14381.6}, {"id": 521262, "x": 10363.3, "y": 14096.6}]
    hero = (inside[0], trap_y + 600, 270)
    obs = _scene(hero, traps=[trap], doors=doors, room={"name": "C_Combat08", "depth": 28, "combat": True})
    policy.act(obs)
    record = policy._archer_armed[7]
    assert record[3] < 600
    assert policy._archer_side(record, hero[:2], flight=False) is None
    assert policy._archer_side(record, (inside[0], trap_y + 300), flight=False) is not None
    assert policy.escape_reason is None


def test_spear_covers_the_band_past_150(policy):
    trap = {"id": 1, "name": "PhalanxTrap", "x": 0, "y": 0, "angle": 0, "disabled": False,
            "windup": {"kind": "pose", "name": "PhalanxTrapPreAttack", "ago": 0.2}}
    assert policy._phalanx_contains(trap, (180, 0))
    assert policy._phalanx_contains(trap, (254, 27))  # the farthest of 26 recorded hits (handoff 217)
    assert not policy._phalanx_contains(trap, (267, 0))  # recorded strikes from here on missed
    hero = (180, 0, 0)
    move, _button, _aim = policy.act(_scene(hero, traps=[trap]))
    assert _away(move, hero, (0, 0)) > 0.5
    assert policy.escape_reason == ("spear", 1, 0.2)


def test_ram_dodge_keeps_the_clear_heading_when_a_ballista_is_armed(monkeypatch):
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    grid = planner.load("C_Combat08", runtime / "geometry")
    if grid is None:
        pytest.skip("requires C_Combat08 geometry")
    monkeypatch.setattr(planner, "load", lambda _name: grid)
    # The south-wall ram from live085b. A horizontal bolt just south of the
    # hero would rather step down, into the wall.
    hero = (9250.9, 16960.8, 103.4)
    enemy = {"name": "Chariot", "id": 2, "x": 9631.2, "y": 16851.1, "angle": 199.8, "los": True,
             "windup": {"name": "ChariotAttackCharge", "kind": "pose", "ago": 0.02}}
    other = {"name": "Chariot", "id": 1, "x": 9201.5, "y": 16927.8, "angle": 264.2, "los": True}
    trap = {"id": 9, "name": "ArcherTrap", "x": 8000, "y": 16950.8, "angle": 0, "disabled": False,
            "windup": {"kind": "pose", "name": "ArcherTrapPreAttack", "ago": 0.4}}
    doors = [{"id": 535475, "x": 10925.8, "y": 14381.6}, {"id": 521262, "x": 10363.3, "y": 14096.6}]
    obs = _scene(hero, enemies=[enemy, other], traps=[trap], doors=doors,
                 room={"name": "C_Combat08", "depth": 28, "combat": True})
    policy = HeuristicPolicy(infer_stalls=False)
    move, button, _aim = policy.act(obs)
    assert button == IDLE
    assert policy.escape_reason is None
    dx, dy = hero[0] - enemy["x"], hero[1] - enemy["y"]
    mx, my = combat_direction(move - 1)
    assert abs(dx * my - dy * mx) >= 0.45 * math.hypot(dx, dy)
    assert dx * mx + dy * my >= -0.25 * math.hypot(dx, dy)
    _, _, (aligned, mirror) = policy._combat_approach.terrain_view(obs)
    assert aligned
    end = hero[0] + mx * COMBAT_GUARD_STEP, hero[1] + my * COMBAT_GUARD_STEP
    start = planner.transform(hero[:2], mirror)
    assert grid.terrain_step_clear(start, planner.transform(end, mirror))


def test_ballista_keeps_one_side_of_the_line(policy):
    trap = {"id": 7, "name": "ArcherTrap", "x": 0, "y": 0, "angle": 0, "disabled": False,
            "windup": {"kind": "pose", "name": "ArcherTrapPreAttack", "ago": 0.4}}
    signs = []
    for y in (25, -25, 25, -25, 25, -25):
        move, _button, _aim = policy.act(_scene((400, y, 0), traps=[trap]))
        _mx, my = combat_direction(move - 1)
        signs.append(my)
    assert all(sign > 0 for sign in signs)


def test_ballista_crosses_to_the_open_side_when_its_own_side_is_walled(policy):
    # A wall at y=+50 blocks every step further south. North to y=-80 is clear.
    trap = {"id": 7, "name": "ArcherTrap", "x": 0, "y": 0, "angle": 0, "disabled": False,
            "windup": {"kind": "pose", "name": "ArcherTrapPreAttack", "ago": 0.2}}

    def heading(_obs, position, move, reach, *_rest):
        _mx, my = combat_direction(move - 1)
        return position[1] + my * reach < 50

    policy._heading_clear = heading
    move, button, _aim = policy.act(_scene((400, 25, 0), traps=[trap]))
    _mx, my = combat_direction(move - 1)
    assert button == IDLE
    assert my < 0
    assert 25 + my * COMBAT_GUARD_STEP == pytest.approx(-80)
    assert policy._archer_commit[7] == -1


def test_blocked_dash_still_walks_off_the_bolt(policy):
    trap = {"id": 7, "name": "ArcherTrap", "x": 0, "y": 0, "angle": 0, "disabled": False}
    policy.act(_scene((0, 200, 0), traps=[trap]))  # open the room before the flight is seeded
    policy._heading_clear = lambda *args, **kwargs: args[3] <= 200
    policy._archer_flights[7] = (0.0, 0.0, 0.0, policy._game_now + 0.1, 4000.0)
    move, button, _aim = policy.act(_scene((200, 10, 0), traps=[trap]))
    assert move
    assert button == IDLE
    assert policy.escape_reason[0] == "ballista"


def test_flame_wheel_does_not_walk_south_into_the_wall(monkeypatch):
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    grid = planner.load("C_Combat14", runtime / "geometry")
    if grid is None:
        pytest.skip("requires C_Combat14 geometry")
    monkeypatch.setattr(planner, "load", lambda _name: grid)
    # live086 frame 34312. South exits the ellipse and meets the wall.
    hero = (11928.4, 18786.1, 270)
    wheel = {"id": 1000013, "name": "ChariotSuicide", "x": 11931.6, "y": 18715.2,
             "angle": 267.5, "hpFrac": 1,
             "windup": {"kind": "pose", "name": "SuicideChariotAttackCharge", "ago": 3.91}}
    doors = [{"id": 532624, "x": 12553.1, "y": 17380.7, "lit": False},
             {"id": 535930, "x": 12018.8, "y": 17112, "lit": False}]
    obs = _scene(hero, enemies=[wheel], doors=doors,
                 room={"name": "C_Combat14", "depth": 33, "combat": True})
    policy = HeuristicPolicy(infer_stalls=False)
    move, button, _aim = policy.act(obs)
    assert move != 7  # south meets the wall
    reach = (policy.config.dash_distance * 1.3 if button == DASH else COMBAT_GUARD_STEP)
    mx, my = combat_direction(move - 1)
    end = (hero[0] + mx * reach, hero[1] + my * reach)
    _, _, (aligned, mirror) = policy._combat_approach.terrain_view(obs)
    assert aligned
    assert grid.terrain_step_clear(planner.transform(hero[:2], mirror), planner.transform(end, mirror))
    start = math.hypot(wheel["x"] - hero[0], wheel["y"] - hero[1])
    assert math.hypot(wheel["x"] - end[0], wheel["y"] - end[1]) > start + COMBAT_GUARD_STEP - 1


def _spear(ago=None, fired=None, angle=0):
    trap = {"id": 1, "name": "PhalanxTrap", "x": 6000.0, "y": 8000.0, "angle": angle, "disabled": False}
    if ago is not None:
        trap["windup"] = {"kind": "pose", "name": "PhalanxTrapPreAttack", "ago": ago}
    if fired is not None:
        trap["firedAgo"] = fired
    return trap


def test_spear_reach_is_wide_only_while_the_strike_is_due(policy):
    ahead, beside = (6240.0, 8000.0), (6150.0, 8070.0)
    for point in (ahead, beside):
        assert policy._phalanx_contains(_spear(ago=0.1), point)
        assert policy._phalanx_contains(_spear(fired=0.05), point)
        assert not policy._phalanx_contains(_spear(fired=0.5), point)  # spent: the fight may go on
    assert not policy._phalanx_contains(_spear(ago=0.1), (5950.0, 8000.0))  # behind the statue
    assert not policy._phalanx_contains(_spear(ago=0.1), (6200.0, 8090.0))  # hits lie within 72
    assert policy._phalanx_contains(_spear(ago=0.1, angle=None), (6000.0, 8240.0))  # no facing: any side


@pytest.mark.parametrize("start", [(6120.0, 8000.0), (6180.0, 8020.0), (6230.0, 7990.0)])
def test_he_stays_out_until_the_spear_has_struck(policy, start):
    """An enemy behind the statue draws him back; he used to turn round at 200 (live100 to live110)."""
    hero = start
    for tick in range(6):
        obs = {"room": {"name": "C_Combat05", "depth": 28, "combat": True}, "traps": [_spear(ago=0.05 + 0.1 * tick)
               if tick < 5 else _spear(fired=0.03)], "elapsed_frames": 2,
               "hero": {"x": hero[0], "y": hero[1], "angle": 180, "weapon": "SwordWeapon"},
               "enemies": [{"id": 2, "name": "ShadeSwordUnit", "x": 5700.0, "y": 8000.0, "hpFrac": 1.0, "los": True}]}
        if tick == 5:
            break
        move, button, _ = map(int, policy.act(obs))
        if move:
            dx, dy = combat_direction(move - 1)
            stride = 300 if button == DASH else 54
            hero = hero[0] + dx * stride, hero[1] + dy * stride
    assert not policy._phalanx_contains(obs["traps"][0], hero), hero


def _end(hero, move, button=IDLE, distance=None):
    dx, dy = combat_direction(move - 1) if move else (0.0, 0.0)
    distance = distance or (300 if button == DASH else 54)
    return hero[0] + dx * distance, hero[1] + dy * distance


def _spear_at(ident, x, y, angle, ago):
    return {**_spear(ago=ago, angle=angle), "id": ident, "x": x, "y": y}


def test_two_opposing_spears_do_not_trade_him(policy):
    """He used to weigh the nearest one only and step to and fro between them (Codex's review)."""
    hero = (6245.0, 8000.0)
    enemy = {"id": 3, "name": "ShadeSwordUnit", "x": 6245, "y": 7900, "hpFrac": 1.0, "los": True}
    for tick in range(5):
        traps = [_spear_at(1, 6000, 8000, 0, .01 + tick * .1), _spear_at(2, 6530, 8000, 180, .01 + tick * .1)]
        move, button, _ = map(int, policy.act(_scene((*hero, 180), traps=traps, enemies=[enemy])))
        hero = _end(hero, move, button)
    assert not any(policy._phalanx_contains(trap, hero) for trap in traps), hero


@pytest.mark.parametrize("angle", [0, 45, 90, 150, 210, 345.2])
def test_a_late_tell_is_dashed_and_an_early_one_walked(policy, angle):
    along = combat_along(angle)
    hero = 6000 + 120 * along[0], 8000 + 120 * along[1]
    for ago, wanted in ((0.05, IDLE), (0.47, DASH)):
        one = HeuristicPolicy(infer_stalls=False)
        trap = _spear_at(1, 6000, 8000, angle, ago)
        move, button, _ = map(int, one.act(_scene((*hero, 180), traps=[trap])))
        assert button == wanted
        # Clear of the strike by the time it is due, or where the dash lands.
        reach = 300 if button == DASH else 540 * (0.5 - ago)
        assert not one._phalanx_contains(trap, _end(hero, move, distance=reach))


def combat_along(angle):
    return math.cos(math.radians(angle)), -math.sin(math.radians(angle))


def test_spear_exit_takes_another_way_past_a_pit(monkeypatch):
    pit = planner.RoomGrid({"anchors": {"21": (6000, 7500)}, "blocking_polygons": [], "gap_polygons": [
        {"vertices": [(6250, 7800), (6440, 7800), (6440, 8200), (6250, 8200)]}]})
    monkeypatch.setattr(planner, "load", lambda _name: pit)
    doors = [{"id": 21, "x": 6000, "y": 7500}]
    for ago in (0.1, 0.48):
        policy = HeuristicPolicy(infer_stalls=False)
        hero = (6225.0, 8000.0)
        move, button, _ = map(int, policy.act(_scene((*hero, 180), traps=[_spear(ago=ago)], doors=doors)))
        assert policy.escape_reason[0] == "spear" and move
        assert policy._dash_clears_pits(_scene((*hero, 180), doors=doors), hero, move,
                                        reach=300 if button == DASH else 54)


def test_outside_the_reach_other_dodges_go_first(policy):
    # 280 along: past the spear, on an armed ballista's line.
    hero = (6280.0, 8000.0, 180)
    archer = {"id": 9, "name": "ArcherTrap", "x": 6340, "y": 7600, "angle": 270,
              "windup": {"kind": "pose", "name": "ArcherTrapPreAttack", "ago": 1.9}}
    policy.act(_scene(hero, traps=[_spear(ago=0.2), archer]))
    assert policy.escape_reason[0] == "ballista"


def test_ordinary_step_does_not_reenter_the_reach(policy):
    hero = (6290.0, 8000.0)
    policy._decision_seconds = 0.1
    obs = _scene((*hero, 180), traps=[_spear(ago=0.2)])
    west = next(m for m in range(1, 9) if combat_direction(m - 1)[0] < -.99)

    def step(button=IDLE, **flags):
        policy.reflex_movement = policy._emergency_move = False
        for name, value in flags.items():
            setattr(policy, name, value)
        return policy._keep_off_spears(flags_obs, hero, west, button, None)

    flags_obs = obs
    for button in (IDLE, DASH):
        move, _ = step(button)
        assert move != west
        assert not move or not policy._phalanx_contains(_spear(ago=0.2), _end(hero, move, button))
    assert step(reflex_movement=True)[0] != west  # a route step carries this flag too
    assert step(_emergency_move=True) == (west, IDLE)
    flags_obs = _scene((*hero, 180), traps=[_spear(fired=0.5)])
    assert step() == (west, IDLE)  # spent


def test_the_strike_still_counts_between_the_pose_and_the_spear(policy):
    """One decision often shows neither (live101, C_Combat06)."""
    hero = (6240.0, 8000.0, 180)
    bare = {key: value for key, value in _spear(ago=0.5).items() if key != "windup"}
    policy.act(_scene(hero, traps=[bare]))
    assert policy.escape_reason is None  # never seen posed
    policy.act(_scene(hero, traps=[_spear(ago=0.45)]))
    policy._game_now += 0.03
    assert policy._phalanx_strikes(bare)
    policy.act(_scene(hero, traps=[bare]))
    assert policy.escape_reason[0] == "spear"
    policy._game_now += 0.2
    assert not policy._phalanx_strikes(bare)


class _Beyond:
    """Another attack on everything 150 or more from where he stands."""
    def __init__(self, hero):
        self.hero = hero

    def clearance(self, start, end):
        return 0.0 if math.dist(end, self.hero) >= 150 else 1.0


def _exit(policy, hero, traps, ranged=()):
    offset = 6000.0 - hero[0], 8000.0 - hero[1]
    inside = [trap for trap in traps if policy._phalanx_contains(trap, hero)]
    return policy._spear_exit(_scene((*hero, 180), traps=traps), hero, 0.0, [], [], [], list(ranged),
                              traps, inside, offset)


def test_dashes_through_another_attack_when_the_walk_is_too_slow(policy):
    hero = (6200.0, 8000.0)  # 60 to walk
    for ago, wanted in ((0.1, IDLE), (0.42, DASH)):
        assert _exit(policy, hero, [_spear(ago=ago)], [_Beyond(hero)])[1] == wanted


def test_the_lock_after_the_special_counts_against_the_walk_out(policy):
    # 0.25 s until the strike and 60 to walk, but he is rooted for 0.2 s of it (handoff 218).
    hero, clear = (6200.0, 8000.0), []
    original = policy._heading_clear
    policy._heading_clear = lambda *args: clear.append(args[5]) or original(*args)
    policy.nova_weave = True
    for since, loose in ((0.1, False), (0.35, True)):
        clear.clear()
        policy._weave_at = policy._game_now - since
        assert _exit(policy, hero, [_spear(ago=0.25)], [_Beyond(hero)])[1] == IDLE
        # In the lock no dash helps, so he takes the walk that is left.
        assert (() in clear) is loose


def test_spear_just_fired_is_still_dashed(policy):
    hero = (6180.0, 8000.0)
    assert _exit(policy, hero, [_spear(fired=0.02)])[1] == DASH
    assert _exit(policy, hero, [_spear(fired=0.1)])[1] == IDLE


def test_exit_does_not_run_on_into_the_next_spear(policy):
    hero = (6245.0, 8000.0)
    traps = [_spear_at(1, 6000, 8000, 0, 0.1), _spear_at(2, 6550, 8000, 180, 0.1)]
    move, button, _ = _exit(policy, hero, traps)
    assert not policy._phalanx_contains(traps[1], _end(hero, move, button))


@pytest.mark.parametrize("button", [IDLE, DASH])
def test_turn_off_the_spears_minds_bombs_and_blasts(policy, button):
    hero = (6290.0, 8000.0)
    trap = _spear(ago=0.2)
    policy.act(_scene((*hero, 180)))
    west = next(m for m in range(1, 9) if combat_direction(m - 1)[0] < -.99)
    policy.reflex_movement = policy._emergency_move = False
    bare = policy._keep_off_spears(_scene((*hero, 180), traps=[trap]), hero, west, button, None)[0]
    assert bare not in (0, west)
    spot = _end(hero, bare, button, 300 if button == DASH else 79)
    policy._touchdowns = {1: (spot, 60.0, 10.0, 10.0)}
    move, held = policy._keep_off_spears(_scene((*hero, 180), traps=[trap]), hero, west, button, None)
    assert move != bare and policy._touchdown_step_safe(hero, move, held)
    policy._touchdowns = {}
    policy._dash_clear = lambda sector, landing: sector + 1 != bare
    if button == DASH:
        assert policy._keep_off_spears(_scene((*hero, 180), traps=[trap]), hero, west, button, None)[0] != bare


def test_only_a_shot_or_melee_dodge_may_go_back_in(policy):
    hero = (6290.0, 8000.0)
    policy.act(_scene((*hero, 180)))
    west = next(m for m in range(1, 9) if combat_direction(m - 1)[0] < -.99)

    def step(cue, ranged=False):
        policy.reflex_movement, policy._emergency_move, policy._ranged_walk = True, False, ranged
        enemy = {"id": 9, "name": "Shade", "x": 6300, "y": 8150, "windup": {"kind": "pose", "name": cue, "ago": .2}}
        return policy._keep_off_spears(_scene((*hero, 180), traps=[_spear(ago=0.2)], enemies=[enemy]),
                                       hero, west, IDLE, lambda move: False)[0]

    assert step("EnemyBowAttackCharge") == 0
    assert step("ShadeSword_PreAttack") == west
    assert step("EnemyBowAttackCharge", ranged=True) == west


def test_spears_without_an_id_do_not_share_a_tell(policy):
    first, second = _spear(ago=0.45), _spear(ago=0.45)
    for trap in (first, second):
        trap.pop("id", None)
    second.pop("windup")
    policy.act(_scene((6500.0, 8000.0, 180), traps=[first, second]))
    assert not policy._phalanx_due(second)


def test_act_keeps_him_off_the_spear(policy):
    """Through the whole decision, with the enemy on the far side of the statue."""
    hero = (6300.0, 8000.0, 180)
    enemy = {"id": 2, "name": "ShadeSwordUnit", "x": 5700.0, "y": 8000.0, "hpFrac": 1.0, "los": True}
    free = policy.act(_scene(hero, enemies=[enemy]))
    assert policy._phalanx_contains(_spear(ago=0.2), _end(hero[:2], int(free[0])))
    other = HeuristicPolicy(infer_stalls=False)
    move, button, _ = map(int, other.act(_scene(hero, traps=[_spear(ago=0.2)], enemies=[enemy])))
    assert not other._phalanx_contains(_spear(ago=0.2), _end(hero[:2], move, button))
    assert other.reflex_movement


def _west():
    return next(m for m in range(1, 9) if combat_direction(m - 1)[0] < -.99)


def _room(monkeypatch, *walls, gaps=()):
    def boxes(items):
        return [{"vertices": [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]} for x0, y0, x1, y1 in items]
    grid = planner.RoomGrid({"anchors": {"21": (6000, 7500)}, "blocking_polygons": boxes(walls),
                             "gap_polygons": boxes(gaps)})
    monkeypatch.setattr(planner, "load", lambda _name: grid)
    return grid, [{"id": 21, "x": 6000, "y": 7500}]


def test_turn_off_the_spears_keeps_off_an_armed_ballista_line(policy):
    hero = (6280.0, 8000.0)
    policy.act(_scene((*hero, 180)))
    policy._decision_seconds = 0.1
    policy.reflex_movement = policy._emergency_move = False
    obs = _scene((*hero, 180), traps=[_spear(ago=0.2)])
    bare = policy._keep_off_spears(obs, hero, _west(), IDLE, None)[0]
    end = _end(hero, bare, distance=79)
    policy._archer_armed = {9: (0.0, 5000.0, end[1] + 40, 3000.0)}  # a level line just past that step
    assert policy._on_bolt_line(end) and not policy._on_bolt_line(hero)
    move = policy._keep_off_spears(obs, hero, _west(), IDLE, None)[0]
    assert move != bare and not policy._on_bolt_line(_end(hero, move, distance=79))


@pytest.mark.parametrize("distance, wanted", [(400, True), (440, False)])
def test_a_melee_dodge_is_kept_as_far_as_it_is_made(policy, distance, wanted):
    hero = (6290.0, 8000.0)
    policy.act(_scene((*hero, 180)))
    policy.reflex_movement, policy._emergency_move, policy._ranged_walk = True, False, False
    enemy = {"id": 9, "name": "ShadeSwordUnit", "x": 6290, "y": 8000 + distance,
             "windup": {"kind": "pose", "name": "ShadeSword_PreAttack", "ago": .2}}
    obs = _scene((*hero, 180), traps=[_spear(ago=0.2)], enemies=[enemy])
    move = policy._keep_off_spears(obs, hero, _west(), IDLE, lambda _move: False)[0]
    assert (move == _west()) == wanted


def test_a_step_across_the_corner_counts(policy):
    hero = (6265.0, 8066.0)  # south-west passes under the corner at (6260, 8080)
    policy.act(_scene((*hero, 180)))
    policy._decision_seconds = 0.1
    policy.reflex_movement = policy._emergency_move = False
    southwest = max(range(1, 9), key=lambda m: combat_direction(m - 1)[1] - combat_direction(m - 1)[0])
    trap = _spear(ago=0.48)
    assert not policy._phalanx_contains(trap, _end(hero, southwest, distance=79))
    assert policy._keep_off_spears(_scene((*hero, 180), traps=[trap]), hero, southwest, IDLE, None)[0] != southwest


@pytest.mark.parametrize("kind", ["wall", "pit"])
def test_no_way_out_never_ends_in_a_wall_or_pit(monkeypatch, kind):
    hero = (6200.0, 8000.0)
    # Closed on every side; only the way back towards the statue has room for a step.
    boxes = [(5900, 7700, 6080, 8300), (6235, 7700, 6300, 8300), (5800, 7700, 6235, 7960), (5800, 8040, 6235, 8300)]
    _, doors = _room(monkeypatch, *(boxes if kind == "wall" else ()), gaps=boxes if kind == "pit" else ())
    policy = HeuristicPolicy(infer_stalls=False)
    trap = _spear(ago=0.1)
    obs = _scene((*hero, 180), traps=[trap], doors=doors)
    policy.act(obs)
    policy._previous_button = DASH  # no second dash at once
    action = policy._spear_exit(obs, hero, 0.0, [], [], [], [], [trap], [trap], (-200.0, 0.0))
    assert action is None  # another dodge may still have a way


@pytest.mark.parametrize("kind", ["wall", "pit"])
def test_the_exit_goes_round_a_wall_or_pit(monkeypatch, kind):
    hero = (6200.0, 8000.0)
    box = [(6240, 7900, 6300, 8100)]  # across the nearest way out
    _, doors = _room(monkeypatch, *(box if kind == "wall" else ()), gaps=box if kind == "pit" else ())
    policy = HeuristicPolicy(infer_stalls=False)
    trap = _spear(ago=0.05)
    obs = _scene((*hero, 180), traps=[trap], doors=doors)
    policy.act(obs)
    move, button, _ = policy._spear_exit(obs, hero, 0.0, [], [], [], [], [trap], [trap], (-200.0, 0.0))
    assert button == IDLE and combat_direction(move - 1)[0] < .99


def test_the_exit_goes_round_a_ram_and_a_bolt_line(policy):
    hero = (6200.0, 8000.0)
    trap = _spear(ago=0.05)
    policy.act(_scene((*hero, 180)))
    east = _exit(policy, hero, [trap])[0]
    assert combat_direction(east - 1)[0] > .99
    ram = (100.0, 100.0, 0.0, {"id": 4, "name": "Chariot", "x": 6290.0, "y": 8000.0})
    offset = (-200.0, 0.0)
    obs = _scene((*hero, 180), traps=[trap])
    assert policy._spear_exit(obs, hero, 0.0, [], [], [ram], [], [trap], [trap], offset)[0] != east
    policy._archer_armed = {9: (270.0, 6310.0, 7000.0, 3000.0)}  # a line across the way out
    assert policy._on_bolt_line((6260.0, 8000.0))
    assert _exit(policy, hero, [trap])[0] != east


def test_a_statue_gone_off_screen_is_no_strike(policy):
    policy.act(_scene((6500.0, 8000.0, 180), traps=[_spear(ago=0.45)]))
    policy._game_now += 0.03
    gone = {key: value for key, value in _spear(ago=0.45).items() if key not in ("windup", "angle")}
    assert not policy._phalanx_due(gone)
