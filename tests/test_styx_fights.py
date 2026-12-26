"""Fights in the Temple of Styx: attacks timed from their drawn wind-up (handoff 237)."""
import math

import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _RangedZone
from agent.policy.styx import StyxFights
from offline_hades_fight import Fight

STEP = 0.1


def obs(*enemies, at=(0.0, 0.0), room="D_Boss01", frames=2, hp=100, **more):
    hero = {"x": at[0], "y": at[1], "angle": 0, "hp": hp, "maxHp": 100, **more.pop("hero", {})}
    return {"room": {"name": room, "depth": 45, "combat": True}, "hud": {}, "enemies": list(enemies), "hero": hero,
            "elapsed_frames": frames, "view": {"x": at[0], "y": at[1], "halfWidth": 1200, "halfHeight": 680}, **more}


def act(policy, *enemies, **more):
    return tuple(map(int, policy.act(obs(*enemies, **more))))


def unit(name="Hades", at=(200.0, 0.0), angle=180.0, pose=None, ago=0.0, **more):
    row = {"id": 1, "name": name, "x": at[0], "y": at[1], "angle": angle, "hpFrac": 1.0, "los": True,
           "boss": name == "Hades", **more}
    return row | {"windup": {"kind": "pose", "name": pose, "ago": round(ago, 2)}} if pose else row


def damage(kind, *, second=False, share=1.0, seconds=30.0):
    """Of one attack, over and over, in an open room without a map: two fights of 30 s together."""
    return sum(sum(Fight(HeuristicPolicy(), seed, STEP, second=second, share=share, seconds=seconds,
                         only=[kind]).run().damage.values()) for seed in (1, 2))


# The policy before these rules took 720, 1140, 1950, 1400, 790, 6000 and 6000 in the same fights,
# this one 240, 240, 0, 640, 185, 0 and 840.
@pytest.mark.parametrize("kind, second, share, most", [
    ("spin", False, 1.0, 320), ("thrust", False, 1.0, 250), ("cast", False, 1.0, 200), ("arc", True, 1.0, 750),
    ("combo", False, 0.3, 250), ("beam", True, 1.0, 700), ("beam", True, 0.5, 1200)])
def test_each_attack_of_hades_is_mostly_dodged(kind, second, share, most):
    assert damage(kind, second=second, share=share) <= most


def walk(policy, enemy, at=(0.0, 0.0), seconds=0.8, **more):
    """The hero against one enemy whose row is `enemy(clock)`: his places and what he pressed."""
    rows, (x, y), dash = [], at, 0
    for tick in range(round(seconds / STEP)):
        clock = tick * STEP
        move, button, _ = act(policy, enemy(clock), at=(x, y), **more)
        rows.append((clock, (x, y), move, button))
        if move:
            ux, uy = combat_direction(move - 1)
            reach = 200.0 if button == DASH or dash else 54.0
            dash = button == DASH
            x, y = x + ux * reach, y + uy * reach
    return rows


def test_a_rats_bite_is_left_in_time():
    rows = walk(HeuristicPolicy(infer_stalls=False), lambda clock: unit(
        "RatThug", (200.0, 0.0), pose="EnemyRatThugAttackBite_Start", ago=clock), room="D_Combat01", seconds=0.6)
    _, (x, y), _, _ = rows[-1]
    # Its reach: 210 round a point 120 ahead of it, about half as far up and down.
    assert math.hypot(x - 80, y / 0.55) > 210


def test_a_satyrs_dart_is_dashed_as_it_arrives():
    def satyr(clock):
        if clock < 0.8:
            return unit("SatyrRanged", (700.0, 0.0), pose="SatyrRangedAttack_Start", ago=clock)
        return unit("SatyrRanged", (700.0, 0.0), firedAgo=round(clock - 0.8, 2))

    rows = walk(HeuristicPolicy(infer_stalls=False), satyr, room="D_Combat01", seconds=1.3)
    clock, (x, y), _, _ = next(row for row in rows if row[3] == DASH)
    assert 0.0 < 0.8 + math.hypot(x - 700, y) / 2000 - clock < 0.25


def test_hades_beam_is_left_to_the_side_and_he_is_hit_from_there():
    policy = HeuristicPolicy(infer_stalls=False)
    axis = math.pi

    def hades(clock):
        if clock < 2.0:
            return unit(pose="HadesBattleCastBeam_Start", ago=clock, hpFrac=0.9)
        return unit(firedAgo=round(clock - 2.0, 2), hpFrac=0.9)

    rows = walk(policy, hades, at=(60.0, 0.0), seconds=3.2)
    after = [(place, button) for clock, place, _, button in rows if clock > 2.35]
    for (x, y), _ in after:
        off = abs(math.remainder(math.atan2(-y, x - 200) - axis, math.tau))
        assert off > math.radians(30)
    assert ATTACK in [button for _, button in after]


def test_out_of_hiding_he_is_dodged_even_without_a_pose():
    policy = HeuristicPolicy(infer_stalls=False)
    for _ in range(3):
        act(policy, unit(at=(400.0, 0.0)))
    for _ in range(12):
        act(policy)
    rows = walk(policy, lambda clock: unit(at=(150.0, 0.0)), seconds=0.8)
    assert any(button == DASH and 0.3 < clock < 0.7 for clock, _, _, button in rows)


def test_he_keeps_moving_while_hades_is_unseen():
    policy, at = HeuristicPolicy(infer_stalls=False), (0.0, 0.0)
    act(policy, unit(at=(400.0, 0.0)))
    moves = []
    for _ in range(10):
        move, _, _ = act(policy, at=at)
        moves.append(move)
        ux, uy = combat_direction(max(move, 1) - 1)
        at = at[0] + 54 * ux, at[1] + 54 * uy
    assert all(moves) and len(set(moves)) == 1


def test_no_walk_without_hades_having_been_there():
    assert act(HeuristicPolicy(infer_stalls=False), room="D_Combat01")[:2] == (0, IDLE)


@pytest.mark.parametrize("room, poisoned, ready, far, goes", [
    ("D_Combat01", True, True, 500, True), ("D_Combat01", False, True, 500, False),
    ("D_Combat01", True, False, 500, False), ("D_Combat01", True, True, 1500, False),
    ("A_Combat05", True, True, 500, False)])
def test_poisoned_he_walks_to_a_near_cure_pool(room, poisoned, ready, far, goes):
    pool = {"id": 5, "kind": "curePool", "ready": ready, "x": -float(far), "y": 0.0}
    rat = unit("RatThug", (600.0, 0.0))
    move, button, _ = act(HeuristicPolicy(infer_stalls=False), rat, room=room, interactables=[pool],
                          hero={"poisoned": poisoned})
    assert (move == 5 and button == IDLE) == goes


def test_at_the_pool_he_waits_for_the_press():
    pool = {"id": 5, "kind": "curePool", "ready": True, "usePrompt": True, "x": -100.0, "y": 0.0}
    assert act(HeuristicPolicy(infer_stalls=False), unit("RatThug", (600.0, 0.0)), room="D_Combat01",
               interactables=[pool], hero={"poisoned": True})[:2] == (0, IDLE)


def test_a_bite_comes_before_the_pool():
    pool = {"id": 5, "kind": "curePool", "ready": True, "x": 500.0, "y": 0.0}
    policy = HeuristicPolicy(infer_stalls=False)
    for ago in (0.2, 0.3, 0.4):
        move, button, _ = act(policy, unit("RatThug", (150.0, 0.0), pose="EnemyRatThugAttackBite_Start", ago=ago),
                              room="D_Combat01", interactables=[pool], hero={"poisoned": True})
        assert (move, button) != (1, IDLE)


def test_a_wind_up_out_of_view_is_not_known():
    fights = StyxFights(_RangedZone)
    row = unit(pose="HadesSpinPreview", ago=0.6)
    assert fights.look(1.0, STEP, (0.0, 0.0), [row], lambda ident: False, lambda seconds: True)[1]
    fights.reset()
    assert fights.look(1.0, STEP, (0.0, 0.0), [row], lambda ident: True, lambda seconds: True) == ([], False)


def test_a_wind_up_broken_off_is_forgotten():
    fights = StyxFights(_RangedZone)
    ask = lambda now, row: fights.look(now, STEP, (0.0, 0.0), [row], lambda ident: False, lambda seconds: True)  # noqa: E731
    ask(1.0, unit("RatThug", pose="EnemyRatThugAttackBite_Start", ago=0.0))
    assert fights.attacks
    ask(1.1, unit("RatThug"))
    assert not fights.attacks


def test_his_stone_blows_only_if_it_was_left_alone():
    def rings(until):
        fights = StyxFights(_RangedZone)
        for tick in range(until):
            fights.look(tick * STEP, STEP, (900.0, 0.0), [unit("HadesAmmo", (0.0, 0.0))], lambda ident: False,
                        lambda seconds: True)
        due = [fights.look((until + tick) * STEP, STEP, (900.0, 0.0), [], lambda ident: False, lambda seconds: True)[1]
               for tick in range(15)]
        return due.index(True) * STEP if True in due else None
    assert rings(20) is None
    # Its ring grows by 875 a second: about a second for 900 units.
    assert rings(50) == pytest.approx(0.9, abs=0.15)


def test_outside_the_styx_its_rules_are_never_asked(monkeypatch):
    def never(*_args):
        raise AssertionError("asked")
    monkeypatch.setattr(StyxFights, "look", never)
    for room in ("A_Combat05", "B_Combat03", "C_Boss01"):
        act(HeuristicPolicy(infer_stalls=False), unit(pose="HadesSpinPreview", ago=0.5), room=room)


def test_a_wind_up_keeps_its_length_when_his_health_passes_half():
    fights = StyxFights(_RangedZone)
    for ago, share in ((0.0, 0.52), (1.2, 0.52), (1.3, 0.49)):
        fights.look(1.0 + ago, STEP, (0.0, 0.0), [unit(pose="HadesBattleCastBeam_Start", ago=ago, hpFrac=share)],
                    lambda ident: False, lambda seconds: True)
    attack = fights.attacks[1]
    assert attack.launch == pytest.approx(3.0) and not attack.all_round
