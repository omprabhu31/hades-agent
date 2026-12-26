"""Ram avoidance using visible poses from live085b C_Combat08."""

import math
import os
from pathlib import Path

import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import COMBAT_GUARD_STEP, combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy


def chariot(x, y, angle, age=None, ident=2):
    enemy = {"name": "Chariot", "id": ident, "x": x, "y": y, "angle": angle, "los": True}
    if age is not None:
        enemy["windup"] = {"name": "ChariotAttackCharge", "kind": "pose", "ago": age}
    return enemy


def scene(hero, *enemies, room="C_Combat08"):
    x, y, angle = hero
    return {"room": {"name": room, "depth": 28, "combat": True},
            "hero": {"x": x, "y": y, "angle": angle}, "enemies": list(enemies),
            "doors": [{"id": 535475, "x": 10925.8, "y": 14381.6},
                      {"id": 521262, "x": 10363.3, "y": 14096.6}],
            "elapsed_frames": 2}


def assert_crossing(move, hero, enemy):
    assert move
    dx, dy = hero[0] - enemy["x"], hero[1] - enemy["y"]
    mx, my = combat_direction(move - 1)
    assert abs(dx * my - dy * mx) >= 0.45 * math.hypot(dx, dy)
    assert dx * mx + dy * my >= -0.25 * math.hypot(dx, dy)


@pytest.mark.parametrize("hero,enemy", [
    ((9700.4, 16652.6, 179.9), chariot(9317.2, 16545.4, 323.9, 0.01)),  # frame 37829
    ((9617.6, 16528.1, 206.6), chariot(9362, 16662.4, 211.7, 0.01)),    # frame 37914
    ((9927.8, 16841.4, 247.7), chariot(9931.9, 16783.4, 301.8, 0.03, 1)),  # frame 37976
])
def test_windup_crosses_current_line_even_if_chariot_faces_away(monkeypatch, hero, enemy):
    monkeypatch.setattr(planner, "load", lambda _: None)
    move, button, _ = HeuristicPolicy(infer_stalls=False).act(scene(hero, enemy))
    assert button in (DASH, IDLE)
    assert_crossing(move, hero, enemy)


def test_recorded_windup_next_to_south_wall(monkeypatch):
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    grid = planner.load("C_Combat08", runtime / "geometry")
    if grid is None:
        pytest.skip("requires C_Combat08 geometry")
    monkeypatch.setattr(planner, "load", lambda _: grid)
    hero = (9250.9, 16960.8, 103.4)  # frame 38028, followed by the blocked down-dash
    enemy = chariot(9631.2, 16851.1, 199.8, 0.02)
    obs = scene(hero, enemy, chariot(9201.5, 16927.8, 264.2, ident=1))
    policy = HeuristicPolicy(infer_stalls=False)
    move, button, _ = policy.act(obs)
    _, _, (aligned, mirror) = policy._combat_approach.terrain_view(obs)
    assert aligned
    start = planner.transform(hero[:2], mirror)
    down_dash = planner.transform((hero[0], hero[1] + policy.config.dash_distance), mirror)
    assert not grid.terrain_step_clear(start, down_dash)
    assert button == IDLE
    assert_crossing(move, hero, enemy)
    dx, dy = combat_direction(move - 1)
    end = hero[0] + dx * COMBAT_GUARD_STEP, hero[1] + dy * COMBAT_GUARD_STEP
    assert grid.terrain_step_clear(start, planner.transform(end, mirror))


def test_keeps_moving_after_pose_loss_then_swings_when_chariot_stops(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)
    policy = HeuristicPolicy(infer_stalls=False)
    # The old policy requested an attack at 38040. The ram hit at 38041.
    windup = scene((9376.5, 17015.9, 90), chariot(9484.2, 16906.9, 207.4, 0.55))
    release = scene((9340.5, 16984.5, 153.4), chariot(9408.1, 16946.7, 214.5))
    assert policy.act(windup)[0]
    move, button, _ = policy.act(release)
    assert move and button in (DASH, IDLE)
    assert policy.reflex_movement

    # A stationary enemy in sword reach gives an opening again.
    stopped = scene((9224.1, 16946.7, 0), chariot(9408.1, 16946.7, 214.5))
    policy.act(stopped)
    _, button, _ = policy.act(stopped)
    assert button == ATTACK
    assert not policy.reflex_movement


def test_old_pose_cannot_extend_chase_into_a_new_room(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(scene((9376.5, 17015.9, 90), chariot(9484.2, 16906.9, 207.4, 0.55)))
    policy.act(scene((9340.5, 16984.5, 153.4), chariot(9408.1, 16946.7, 214.5), room="C_Combat06"))
    assert not policy._chariot_samples


def test_continued_motion_cannot_extend_the_chase_past_its_limit(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(scene((9376.5, 17015.9, 90), chariot(9484.2, 16906.9, 207.4, 0.55)))
    # The same visible Chariot is now close after the maximum 2.5 s from
    # first wind-up. Normal combat can resume even if it moved in between.
    after = scene((9224.1, 16946.7, 0), chariot(9408.1, 16946.7, 214.5))
    after["elapsed_frames"] = 44
    assert policy.act(after)[1] == ATTACK
    assert not policy.reflex_movement


@pytest.mark.usefixtures("open_view")
def test_recorded_chariot_keeps_pursuit_when_turning_away(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)
    policy = HeuristicPolicy(infer_stalls=False)
    # Chariot 2 loses its pose after 38094, turns off the hero's line, and
    # briefly slows at the wall between 38106 and 38108.
    poses = [
        ((9076.3, 16515.1, 153.4), chariot(9345.2, 16988.9, 214.7, 0.54), 2),
        ((8916.1, 16586.4, 180), chariot(9206.7, 16735.7, 58.9), 11),
        ((8835.6, 16586.4, 180), chariot(9231.3, 16721.1, 58.9), 1),
        ((8808.6, 16586.4, 180), chariot(9242.8, 16714.2, 58.9), 1),
        ((8785.0, 16586.4, 180), chariot(9243.7, 16713.7, 58.9), 1),
        ((8792.5, 16586.4, 0), chariot(9251.0, 16701.0, 66.3), 1),
        ((8819.3, 16586.4, 0), chariot(9265.7, 16660.9, 80.4), 1),
        ((8832.2, 16600.3, 270), chariot(9270.2, 16618.3, 94.6), 1),
        ((8832.2, 16627.2, 270), chariot(9264.2, 16575.9, 108.7), 1),
    ]
    for hero, enemy, frames in poses:
        obs = scene(hero, enemy)
        obs["elapsed_frames"] = frames
        move, button, _ = policy.act(obs)
        assert policy.reflex_movement and move and button == IDLE


@pytest.mark.parametrize("name,cue", [
    ("ShadeSpearUnit", "ShadeSpear_PreAttack"),
    ("ShadeSwordUnit", "ShadeSword_AttackSwordOverHeadPreAttack"),
])
def test_ram_escape_respects_another_drawn_attack(monkeypatch, name, cue):
    monkeypatch.setattr(planner, "load", lambda _: None)
    hero = (0, 0, 0)
    ram = chariot(-400, 0, 0, 0.1)
    other = {"name": name, "id": 3, "x": -210, "y": -70, "angle": 0,
             "windup": {"name": cue, "ago": 0.4}}
    assert HeuristicPolicy(infer_stalls=False).act(scene(hero, ram))[0] == 3
    move, button, _ = HeuristicPolicy(infer_stalls=False).act(scene(hero, ram, other))
    assert (move, button) == (7, IDLE)


def test_ram_escape_retains_ranged_fallback_when_no_candidate_passes(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)
    policy = HeuristicPolicy(infer_stalls=False)
    def hold_for_ranged(threats, obs, position, facing, targets, hazards, fuses, release_dash,
                        preferred=None, **kwargs):
        return 0, IDLE, preferred[2]

    monkeypatch.setattr(policy, "_evade_ranged", hold_for_ranged)
    assert policy.act(scene((0, 0, 0), chariot(-400, 0, 0, 0.1)))[0] == 0


def test_zero_frame_delta_cannot_renew_ram_motion(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)
    policy = HeuristicPolicy(infer_stalls=False)
    hero = (0, 0, 0)
    policy.act(scene(hero, chariot(-400, 0, 0, 0.55)))
    policy.act(scene(hero, chariot(-400, 0, 0)))
    duplicate = scene(hero, chariot(-350, 0, 0))
    duplicate["elapsed_frames"] = 0
    policy.act(duplicate)
    policy.act(scene(hero, chariot(-350, 0, 0)))
    assert not policy.reflex_movement


def ram(hero, distance, age, angle=0.0, policy=None, **options):
    """He at `hero`, a Chariot `distance` to the west facing east, `age` into its pose."""
    enemy = chariot(hero[0] - distance, hero[1], angle, age)
    return (policy or HeuristicPolicy(infer_stalls=False)).act(scene((*hero, 180), enemy, **options))


@pytest.mark.parametrize("distance, age, dashes", [
    (200, 0.1, False),  # not running yet: the dash would be spent before the ram starts
    (400, 0.7, False),  # still 0.34 s away: it would turn after him
    (300, 0.7, True),
    (120, 0.32, False),  # next to him: he would be past it before it starts, and not protected any more
    (120, 0.42, True),
])
def test_the_dash_waits_for_the_ram_and_goes_through_it(monkeypatch, distance, age, dashes):
    monkeypatch.setattr(planner, "load", lambda _: None)
    move, button, _ = ram((9500, 16700), distance, age)
    assert button == (DASH if dashes else IDLE)
    if dashes:
        assert move == 5  # west, straight at it


def test_no_dash_at_a_chariot_that_faces_away(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)
    assert ram((9500, 16700), 200, 0.7, angle=180.0)[1] == IDLE


def test_round_the_ram_when_the_way_through_is_blocked(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)
    policy = HeuristicPolicy(infer_stalls=False)
    monkeypatch.setattr(policy, "_dash_clear", lambda sector, rows: sector not in (3, 4, 5))
    move, button, _ = ram((9500, 16700), 200, 0.7, policy=policy)
    assert button == DASH and move in (3, 7)


def act_at(monkeypatch, *enemies, traps=(), hero=(9500, 16700)):
    monkeypatch.setattr(planner, "load", lambda _: None)
    policy = HeuristicPolicy(infer_stalls=False)
    return policy, policy.act({**scene((*hero, 180), *enemies), "traps": list(traps)})


def test_not_through_one_ram_into_another(monkeypatch):
    first, second = chariot(9300, 16700, 0.0, 0.7), chariot(9180, 16700, 0.0, 0.7, ident=3)
    _, (move, button, _) = act_at(monkeypatch, first, second)
    assert button == DASH and move in (3, 7)  # across both


def test_the_ram_that_hits_first_leads(monkeypatch):
    """The nearer one is still winding up; the dash goes at the one that runs."""
    winding, running = chariot(9350, 16700, 0.0, 0.1), chariot(9500, 16950, 90.0, 0.7, ident=3)
    _, (move, button, _) = act_at(monkeypatch, winding, running)
    assert (move, button) == (7, DASH)  # south


def test_no_landing_under_a_spear_or_in_a_flame_wheels_blast(monkeypatch):
    ram_ = chariot(9280, 16700, 0.0, 0.7)
    assert act_at(monkeypatch, ram_)[1][:2].tolist() == [5, DASH]
    spear = {"id": 8, "name": "PhalanxTrap", "x": 9000, "y": 16700, "angle": 0.0, "disabled": False,
             "windup": {"kind": "pose", "name": "PhalanxTrapPreAttack", "ago": 0.3}}
    policy, (move, button, _) = act_at(monkeypatch, ram_, traps=[spear])
    assert button == DASH and move != 5
    wheel = {"id": 9, "name": "ChariotSuicide", "x": 9030, "y": 16700, "angle": 0.0, "los": True,
             "windup": {"kind": "pose", "name": "SuicideChariotAttackCharge", "ago": 0.3}}
    _, (move, button, _) = act_at(monkeypatch, ram_, wheel)
    assert button == DASH and move != 5


def test_a_chariot_out_of_view_is_not_read(monkeypatch):
    """Its place and facing are in the data, but he cannot see them (hard rule 5)."""
    monkeypatch.setattr(planner, "load", lambda _: None)
    actions = []
    for angle, x in ((0.0, 7900), (180.0, 7900), (0.0, 7700)):
        policy = HeuristicPolicy(infer_stalls=False)
        policy.act(scene((9500, 16700, 180), chariot(9100, 16700, 0.0, 0.7)))
        assert policy._chariot_samples
        unseen = chariot(x, 16700, angle)
        actions.append(policy.act(scene((9500, 16700, 180), unseen)).tolist())
        assert policy._cue_view.lost_sight(2)
        assert policy._chariot_samples[2][0] == (9100, 16700)  # the last sight of it
        assert not policy._emergency_move
    assert actions[0] == actions[1]


def test_rams_in_the_open_miss_him(monkeypatch):
    """A Chariot with the game's numbers against the policy: 900 a second,
    280 degrees a second, a box 160 ahead, over within 80. The dash away lost
    nearly every one of these."""
    monkeypatch.setattr(planner, "load", lambda _: None)
    hits = 0
    for start in range(24):
        policy = HeuristicPolicy(infer_stalls=False)
        bearing, distance = math.tau * start / 24, 100 + 13 * start
        hx, hy = 0.0, 0.0
        cx, cy = distance * math.cos(bearing), distance * math.sin(bearing)
        angle, dash, step = math.atan2(cy, -cx) + 0.5, None, 1 / 60
        for tick in range(150):
            now = tick * step
            if tick % 6 == 0:
                enemy = chariot(cx, cy, math.degrees(angle) % 360, now)
                move, button, _ = policy.act(scene((hx, hy, 0), enemy))
                heading = combat_direction(move - 1) if move else (0.0, 0.0)
                if button == DASH:
                    dash = now + 0.05, heading
            if dash and dash[0] <= now < dash[0] + 0.21:
                (ux, uy), speed = dash[1], 300 / 0.21 / math.hypot(*dash[1])
            else:
                (ux, uy), speed = heading, 540
            hx, hy = hx + ux * speed * step, hy + uy * speed * step
            turn = math.remainder(math.atan2(cy - hy, hx - cx) - angle, math.tau)
            angle += max(-math.radians(280) * step, min(math.radians(280) * step, turn))
            if now < 0.5:
                continue
            cx, cy = cx + 900 * step * math.cos(angle), cy - 900 * step * math.sin(angle)
            ahead = (hx - cx) * math.cos(angle) - (hy - cy) * math.sin(angle)
            beside = abs((hx - cx) * math.sin(angle) + (hy - cy) * math.cos(angle))
            if 20 <= ahead <= 160 and beside <= 90 and not (dash and dash[0] <= now <= dash[0] + 0.24):
                hits += 1
                break
            if math.dist((hx, hy), (cx, cy)) <= 80:
                break
    assert hits <= 1
