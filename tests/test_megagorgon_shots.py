"""Megagorgon petrifying shots in B_MiniBoss01 (handoff 152), through policy.act."""
import math

import numpy as np
import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import COMBAT_GUARD_STEP, combat_direction
from agent.policy import HeuristicPolicy

ROOM = "B_MiniBoss01"
GORGON = (400, 0)


def scene(hero, *, gorgon=GORGON, angle=180, pose=None, fired=None, room=ROOM, crusher=None, frames=None,
          petrified=False):
    enemy = {"x": gorgon[0], "y": gorgon[1], "id": 1, "name": "HitAndRunUnitElite", "angle": angle, "los": True}
    if pose is not None:
        enemy["windup"] = {"kind": "pose", "name": "EnemyMedusaHeadFireHitAndRun", "ago": pose}
    if fired is not None:
        enemy["firedAgo"] = fired
    obs = {"hero": {"x": hero[0], "y": hero[1], "angle": 0, "hp": 100, "castAmmo": 0, "petrified": petrified},
           "enemies": [enemy], "room": {"name": room, "depth": 20, "combat": True}}
    if crusher is not None:
        obs["enemies"].append({"x": crusher[0], "y": crusher[1], "id": 2, "name": "CrusherUnitElite",
                               "windup": {"kind": "fx", "name": "FallingCrusherShadow", "ago": crusher[2]}})
    if frames is not None:
        obs["elapsed_frames"] = frames
    return obs


def fight(lanes, ticks=1, room=ROOM, seconds=2.2):
    """Fire one volley at a moving hero. The shots here fly by the game's
    numbers, separately from the policy's own estimate."""
    policy = HeuristicPolicy(infer_stalls=False)
    hero, shots, hits, buttons = (0.0, 0.0), [], 0, []
    policy.act(scene(hero, pose=0.45, room=room))
    launches = [0.05 + 0.3 * tick for tick in range(ticks)]
    immune = dash = None
    for step in range(round(seconds / 0.1)):
        now = 0.1 * (step + 1)
        bearing = math.atan2(GORGON[1] - hero[1], hero[0] - GORGON[0])
        while launches and launches[0] <= now:
            launched = launches.pop(0)
            for lane in lanes:
                heading = bearing + math.radians(lane)
                shots.append([GORGON[0] + 70 * math.cos(heading), GORGON[1] - 70 * math.sin(heading), heading])
        ago = round(now - launched, 2)
        move, button, _ = policy.act(scene(hero, angle=math.degrees(bearing) % 360, fired=ago, room=room, frames=2))
        buttons.append(int(button))
        ux, uy = combat_direction(move - 1) if move else (0, 0)
        if button == DASH:
            immune, dash = now + 0.24, (now + 0.21, ux, uy)
        for tick in range(4):
            at = now + 0.025 * (tick + 1)
            if dash and at <= dash[0] + 1e-9:
                hero = hero[0] + dash[1] * 300 / 8.4, hero[1] + dash[2] * 300 / 8.4
            elif button != DASH:
                hero = hero[0] + ux * 13.5, hero[1] + uy * 13.5
            for shot in list(shots):
                turn = math.remainder(math.atan2(shot[1] - hero[1], hero[0] - shot[0]) - shot[2], math.tau)
                limit = math.radians(75) * 0.025
                shot[2] += max(-limit, min(limit, turn))
                shot[0] += 450 * 0.025 * math.cos(shot[2])
                shot[1] -= 450 * 0.025 * math.sin(shot[2])
                if math.dist(shot[:2], hero) <= 30 and (immune is None or at > immune):
                    hits += 1
                    shots.remove(shot)
    return hits, buttons


def test_spread_is_dodged():
    hits, _ = fight((-50, -30, -10, 10, 30, 50))
    assert hits == 0


def test_spray_costs_at_most_one_of_five():
    hits, _ = fight((0,), ticks=5, seconds=3.2)
    assert hits <= 1


def test_shots_in_other_rooms_are_left_to_the_ordinary_policy():
    # The evidence covers only this room, so he walks on into the spread.
    _, buttons = fight((-50, -30, -10, 10, 30, 50), room="B_Combat05")
    assert DASH not in buttons


def test_swings_continue_while_shots_are_in_the_air():
    policy = HeuristicPolicy(infer_stalls=False)
    near = (200, 0)
    policy.act(scene((0, 0), gorgon=near, pose=0.45))
    swings = 0
    for step in range(16):
        ago = round(0.05 + 0.1 * (step % 3), 2)
        _, button, _ = policy.act(scene((0, 0), gorgon=near, fired=ago, frames=2))
        swings += button == ATTACK
    assert swings >= 2


def test_launch_seen_while_petrified_is_dodged_once_free():
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(scene((0, 0), pose=0.45))
    for step in range(5):
        policy.act(scene((0, 0), fired=round(0.05 + 0.1 * step, 2), frames=2, petrified=True))
    move, button, _ = policy.act(scene((0, 0), fired=0.55, frames=2))
    assert move and button == DASH


@pytest.mark.parametrize("offset", [(40, 0), (-40, 30), (200, 0)])
def test_dodge_never_enters_a_crusher_blast(offset):
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(scene((0, 0), pose=0.45))

    def gap(point):
        return math.hypot(point[0] - offset[0], (point[1] - offset[1]) / 0.6)

    for step in range(6):
        ago = round(0.05 + 0.1 * step, 2)
        move, button, _ = policy.act(scene((0, 0), fired=ago, frames=2, crusher=(*offset, ago)))
        assert move  # he never stands in the blast to wait for a shot
        ux, uy = combat_direction(move - 1)
        reach = 300 if button == DASH else COMBAT_GUARD_STEP
        assert gap((ux * reach, uy * reach)) > gap((0, 0))


def test_crusher_escape_is_unchanged_by_a_megagorgon_without_shots():
    obs = scene((100, 200), gorgon=(900, 200), crusher=(140, 200, 0.03))
    np.testing.assert_array_equal(HeuristicPolicy(infer_stalls=False).act(obs)[:2], [3, DASH])


def test_without_shots_he_keeps_approaching():
    move, button, _ = HeuristicPolicy(infer_stalls=False).act(scene((0, 0)))
    assert move == 1 and button == IDLE
