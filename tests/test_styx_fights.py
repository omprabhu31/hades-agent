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


# The policy before these rules took 720, 1140, 1950, 1400, 1400, 6000 and 6000 in the same fights,
# this one 280, 0, 0, 540, 120, 0 and 840.
@pytest.mark.parametrize("kind, second, share, most", [
    ("spin", False, 1.0, 360), ("thrust", False, 1.0, 100), ("cast", False, 1.0, 100), ("arc", True, 1.0, 700),
    ("combo", False, 0.3, 250), ("beam", True, 1.0, 300), ("beam", True, 0.5, 1200)])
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
    assert any(button == DASH and 0.55 < clock < 0.85 for clock, _, _, button in rows)


def test_he_keeps_moving_while_hades_is_unseen():
    policy, at = HeuristicPolicy(infer_stalls=False), (0.0, 0.0)
    act(policy, unit(at=(400.0, 0.0)))
    moves = []
    for _ in range(10):
        move, _, _ = act(policy, at=at)
        moves.append(move)
        ux, uy = combat_direction(max(move, 1) - 1)
        at = at[0] + 54 * ux, at[1] + 54 * uy
    # With 234 its search leads him instead, which may turn once.
    assert all(moves) and sum(a != b for a, b in zip(moves, moves[1:])) <= 1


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
    row = unit(pose="HadesSpinPreview", ago=0.62)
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


# Points of the reviews of 8ce76812 -----------------------------------------

BOX = (-900.0, 900.0, -500.0, 500.0)


class Watch:
    """`StyxFights` alone, asked every step, with what is in view given by hand."""

    def __init__(self):
        self.fights, self.now = StyxFights(_RangedZone), 0.0

    def __call__(self, *rows, at=(0.0, 0.0), hidden=(), box=BOX, dash=True):
        self.now += STEP
        return self.fights.look(self.now, STEP, at, list(rows), lambda ident: ident in hidden, lambda seconds: dash, box)

    def hide(self, at=(300.0, 0.0), decisions=12):
        for _ in range(3):
            self(unit(at=at))
        for _ in range(decisions):
            self()


@pytest.mark.parametrize("pose, launch", [("HadesSpinPreview", 0.8), ("HadesBattleAttackRange_StartHold", 0.8),
                                          ("HadesBattleBidentFlurry_Start", 0.65)])
def test_out_of_hiding_the_fade_and_the_last_wait_come_before_the_launch(pose, launch):
    watch = Watch()
    watch.hide()
    watch(unit(pose=pose, ago=0.2))
    assert watch.fights.attacks[1].launch == pytest.approx(watch.now - 0.2 + launch)


def test_out_of_hiding_without_a_pose_the_latest_launch_is_taken():
    watch = Watch()
    watch.hide()
    watch(unit())
    attack = watch.fights.attacks[1]
    assert attack.kind == "spin" and attack.launch == pytest.approx(watch.now - 0.15 + 0.8)


def test_a_stay_out_of_the_picture_is_no_hiding_whether_he_is_listed_or_not():
    def pressed(listed):
        policy, far = HeuristicPolicy(infer_stalls=False), (1500.0, 0.0)
        for x in (600.0, 750.0, 900.0, 1050.0):
            act(policy, unit(at=(x, 0.0)))
        for _ in range(12):
            act(policy, *([unit(at=far)] if listed else []))
        assert not policy._styx.unseen
        back = [act(policy, unit(at=(300.0, 0.0))) for _ in range(10)]
        return back, dict(policy._styx.attacks)
    listed, dropped = pressed(True), pressed(False)
    assert listed == dropped and not listed[1]


def test_he_hides_where_he_would_still_be_in_the_picture_or_after_his_cue():
    for row, expected in ((unit(at=(300.0, 0.0)), True), (unit(at=(850.0, 0.0)), False),
                          (unit(at=(850.0, 0.0), pose="HadesBattleInvisibility"), True)):
        for left in ((), (unit(at=(2000.0, 0.0)),)):  # listed far away, or not at all
            watch = Watch()
            watch(row)
            watch(*left, hidden=(1,))
            assert watch.fights.unseen == expected


def test_a_place_only_remembered_is_not_a_sight_of_him():
    watch = Watch()
    watch.hide()
    watch(unit(lastSeen=True))
    assert watch.fights.unseen and not watch.fights.attacks


def test_a_pose_first_seen_halfway_counts_from_then():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, unit(at=(1500.0, 0.0), pose="HadesSpinPreview", ago=0.2))
    act(policy, unit(at=(400.0, 0.0), pose="HadesSpinPreview", ago=0.3))
    assert policy._styx.attacks[1].launch == pytest.approx(policy._game_now + 0.6, abs=0.02)


def refill(watch, fired):
    """His first bar empties, the second fills, and he launches `fired` steps later without a pose."""
    watch(unit(hpFrac=0.02))
    for tick in range(fired):
        watch(unit(hpFrac=1.0))
    watch(unit(hpFrac=1.0, firedAgo=0.05))


def test_the_ring_of_the_second_bar_has_no_wind_up_and_reaches_through_the_room():
    watch = Watch()
    refill(watch, 12)
    (place, began, reach), = watch.fights._rings
    assert place == (200.0, 0.0) and reach == 3000 and began == pytest.approx(watch.now + 0.05)
    watch(unit(hpFrac=1.0, firedAgo=0.01))
    assert len(watch.fights._rings) == 1  # only the first launch
    late = Watch()
    refill(late, 40)
    assert not late.fights._rings


def test_each_ring_is_dodged_as_far_as_it_grows():
    for reach, far, wanted in ((1600.0, 1500.0, True), (1600.0, 1800.0, False), (3000.0, 1800.0, True)):
        watch = Watch()
        watch.fights._rings = [((0.0, 0.0), 0.0, reach)]
        assert any(watch(at=(far, 0.0))[1] for _ in range(40)) == wanted


def test_a_ring_still_hits_while_its_band_passes():
    watch = Watch()
    watch.fights._rings = [((0.0, 0.0), 0.0, 1600.0)]
    watch.now = (875.0 - 40.0) / 875.0 + 0.1 - STEP  # 0.1 s after its front reached him
    assert watch(at=(875.0, 0.0))[1]


def test_unseen_he_dashes_through_a_ring():
    policy = HeuristicPolicy(infer_stalls=False)
    for _ in range(3):
        act(policy, unit(at=(400.0, 0.0)))
    for _ in range(3):
        act(policy)
    assert policy._styx.unseen
    policy._styx._rings = [((0.0, 700.0), policy._game_now - 1.3, 1600.0)]
    assert DASH in [act(policy)[1] for _ in range(4)]


def test_the_spins_blast_is_expected_where_his_lunge_takes_it():
    watch = Watch()
    zones, _ = watch(unit(at=(1050.0, 0.0), pose="HadesSpinPreview", ago=0.55))
    assert any(zone.clearance((0.0, 0.0), (0.0, 0.0)) < 1 for zone in zones)
    zones, _ = watch(unit(at=(1040.0, 0.0), firedAgo=0.05))
    for x, y, hit in ((60.0, 0.0, True), (60.0, 500.0, False), (1580.0, 0.0, True), (1750.0, 0.0, False)):
        assert any(zone.clearance((x, y), (x, y)) < 1 for zone in zones) == hit


def test_near_him_the_eighteen_beams_leave_no_gap():
    watch = Watch()
    row = unit(at=(0.0, 0.0), angle=0.0, hpFrac=0.4)
    watch(row | {"windup": {"kind": "pose", "name": "HadesBattleCastBeam_Start", "ago": 1.45}}, at=(500.0, 0.0))
    watch(row, at=(500.0, 0.0))
    zones, _ = watch(row, at=(500.0, 0.0))

    def free(distance, degrees):
        at = distance * math.cos(math.radians(degrees)), distance * math.sin(math.radians(degrees))
        return all(zone.clearance(at, at) >= 1 for zone in zones)
    assert not any(free(300.0, degrees) for degrees in range(0, 360, 5))
    assert free(600.0, 10) and not free(600.0, 3)
    beams, middle = watch(row, at=(200.0, 0.0))[0]
    assert beams.margin >= 24 + 35  # never thinner than a beam and the hero
    assert not middle.normals and middle.margin == 340  # and the way out leads away from him


def test_the_two_skulls_thrown_aside_are_dodged_only_where_they_can_turn_to():
    def due(at):
        watch = Watch()
        for ago in (0.3, 0.4):
            watch(unit(at=(0.0, 0.0), angle=90.0, pose="HadesBattleAttackRange_StartHold", ago=ago), at=at)
        watch(unit(at=(0.0, 0.0), angle=90.0), at=at)
        watch(unit(at=(0.0, 0.0), angle=270.0, pose="HadesBattleAttackRange_Start", ago=0.0), at=at)
        assert len(watch.fights._skulls) == 2
        return [bool(watch.fights._blows(skull, at, watch.now)) for skull in watch.fights._skulls]
    assert due((0.0, -600.0)) == [True, False]
    assert due((0.0, 600.0)) == [False, True]
    assert due((600.0, 0.0)) == [False, False]


def test_the_dash_is_there_for_the_thrust_that_ends_the_combo():
    rows = []

    def hades(clock):
        if clock < 0.5:
            return unit(at=(250.0, 0.0), angle=90.0, pose="HadesBattleAttackRange_StartHold", ago=clock)
        if clock < 0.7:
            return unit(at=(250.0, 0.0), angle=90.0, firedAgo=round(clock - 0.5, 2))
        if clock < 0.85:
            return unit(at=(250.0, 0.0), angle=270.0, firedAgo=round(clock - 0.7, 2))
        return unit(at=(250.0, 0.0), angle=180.0, pose="HadesBattleBidentFlurry_Start", ago=clock - 0.85)
    rows = walk(HeuristicPolicy(infer_stalls=False), hades, seconds=1.1)
    assert [round(clock, 1) for clock, _, _, button in rows if button == DASH][:1] in ([0.8], [0.9])


def test_the_thrust_of_the_combo_waits_for_his_turn():
    for angle, launch in ((180.0, 0.2), (270.0, 0.26), (0.0, 0.32)):
        watch = Watch()
        watch(unit(at=(250.0, 0.0), angle=angle, pose="HadesBattleAttackRange_Start", ago=0.0))
        assert watch.fights.attacks[1].launch - watch.now == pytest.approx(launch)


def test_the_second_swing_keeps_the_line_of_the_first():
    watch = Watch()
    watch(unit(at=(0.0, 0.0), angle=0.0, pose="HadesBattleAttackArcOne_Start", ago=0.6), at=(200.0, 0.0))
    watch(unit(at=(0.0, 0.0), angle=0.0, firedAgo=0.05), at=(200.0, 0.0))
    behind = -350.0, 0.0
    first, second = watch.fights._blows(watch.fights.attacks[1], behind, watch.now)
    assert second.left - first.left == pytest.approx(0.35)
    assert second.zone.clearance(behind, behind) >= 1


def test_a_burst_of_darts_is_kept_clear_of_after_the_first():
    def lane(name):
        watch = Watch()
        watch(unit(name, (0.0, 0.0), angle=0.0, pose="SatyrMinibossRangedAttack_Start", ago=0.3), at=(600.0, 0.0))
        for _ in range(4):
            zones, _ = watch(unit(name, (0.0, 0.0), angle=0.0), at=(600.0, 200.0))
        return [zone for zone in zones if zone.clearance((600.0, 0.0), (600.0, 0.0)) < 1]
    assert lane("SatyrRangedMiniboss") and not lane("SatyrRanged")


def test_the_great_rat_leaps_along_with_its_bite():
    for name, hit in (("RatThugMiniboss", True), ("RatThug", False)):
        watch = Watch()
        zones, due = watch(unit(name, (600.0, 0.0), pose="EnemyRatThugAttackBite_Start", ago=0.45))
        assert due == hit


def test_a_number_used_again_by_another_enemy_carries_no_attack_over():
    watch = Watch()
    watch(unit("RatThug", pose="EnemyRatThugAttackBite_Start", ago=0.4))
    assert watch.fights.attacks
    watch(unit("SatyrRanged"))
    assert not watch.fights.attacks


def test_with_slow_decisions_the_dash_still_covers_the_blow():
    for step in (0.05, 0.1, 0.15, 0.2):
        latest = StyxFights._latest(0.0, step)
        assert latest <= 0.29 and latest - step >= 0.05 - 1e-9  # its first and its last moment


def pools(policy, *places, at=(0.0, 0.0), enemies=(), **more):
    rows = [{"id": 5 + index, "kind": "curePool", "ready": True, "x": x, "y": y, **more}
            for index, (x, y) in enumerate(places)]
    return act(policy, *(enemies or [unit("RatThug", (0.0, 2000.0))]), at=at, room="D_Combat01", interactables=rows,
               hero={"poisoned": True})


def test_a_pool_he_gets_no_nearer_to_gives_way_to_the_next():
    policy = HeuristicPolicy(infer_stalls=False)
    moves = [pools(policy, (300.0, 0.0), (-600.0, 0.0))[0] for _ in range(30)]
    assert moves[0] == 1 and 5 in moves


def test_a_pool_without_a_way_gives_way_to_the_next(monkeypatch):
    way = HeuristicPolicy._way_to_pool
    monkeypatch.setattr(HeuristicPolicy, "_way_to_pool",
                        lambda self, obs, at, pool: None if pool["id"] == 5 else way(self, obs, at, pool))
    assert pools(HeuristicPolicy(infer_stalls=False), (300.0, 0.0), (-600.0, 0.0))[:2] == (5, IDLE)


def test_he_does_not_wait_at_a_prompt_for_ever():
    policy = HeuristicPolicy(infer_stalls=False)
    waited = 0
    while pools(policy, (100.0, 0.0), usePrompt=True)[:2] == (0, IDLE) and policy._pool_try and waited < 60:
        waited += 1
    assert 12 <= waited <= 20


def test_the_way_to_a_pool_leads_round_an_enemy():
    policy = HeuristicPolicy(infer_stalls=False)
    rat = unit("RatThug", (130.0, 0.0))
    assert policy._step_to_pool(obs(rat, room="D_Combat01"), (0.0, 0.0), (600.0, 0.0)) not in (0, 1)
    assert policy._step_to_pool(obs(room="D_Combat01"), (0.0, 0.0), (600.0, 0.0)) == 1


# Points of the review of 9b39bf0c -----------------------------------------

def darts_that_hit(distance, order, phase, launch=0.6):
    """An elite satyr's three darts against the policy, in steps of 0.01 s."""
    policy, (x, y) = HeuristicPolicy(infer_stalls=False), (0.0, 0.0)
    hits, darts, move, dash, way = 0, [], 0, -9.0, 0
    aim = math.pi
    for tick in range(round(launch * 100) + 80):
        now = tick / 100
        if tick % 10 == phase:
            row = (unit("SatyrRangedElite", (distance, 0.0), pose="SatyrRangedAttack_Start", ago=now) if now < launch
                   else unit("SatyrRangedElite", (distance, 0.0), firedAgo=round(now - launch, 2)))
            move, button, _ = act(policy, row, at=(x, y), room="D_Combat01")
            if button == DASH and now - dash >= 0.8:
                dash, way = now + 0.05, move or 1
        if now < launch:
            aim = math.atan2(-y, x - distance)
        for index, side in enumerate(order):
            if tick == round((launch + 0.1 * index) * 100):
                darts.append([distance, 0.0, aim + math.radians(30 * side)])
        flying = 0 <= now - dash < 0.2
        if heading := way if flying else move:
            ux, uy = combat_direction(heading - 1)
            step = (15.0 if flying else 5.4) / math.hypot(ux, uy)
            x, y = x + ux * step, y + uy * step
        for dart in list(darts):
            dart[0], dart[1] = dart[0] + 20 * math.cos(dart[2]), dart[1] - 20 * math.sin(dart[2])
            if math.dist(dart[:2], (x, y)) < 24 + 30 and not 0 <= now - dash < 0.24:
                darts.remove(dart)
                hits += 1
    return hits


def test_the_elite_satyrs_three_darts_leave_one_after_the_other():
    orders = (0, 1, -1), (0, -1, 1), (-1, 0, 1), (1, 0, -1)
    hits = [darts_that_hit(distance, order, phase) for distance in (300.0, 450.0, 700.0) for order in orders
            for phase in range(10)]
    assert sum(hits) <= 8  # of 120 volleys; 23 before, when they were taken for one dart


@pytest.mark.parametrize("launch", [1.5, 2.3, 3.3])
def test_a_satyr_that_holds_its_pose_is_dodged_from_its_launch(launch):
    hits = [darts_that_hit(distance, order, phase, launch) for distance in (300.0, 450.0, 700.0)
            for order in ((0, 1, -1), (-1, 0, 1)) for phase in range(10)]
    assert sum(hits) <= 18  # of 60 volleys, seen late from 200 units away; 60 before


@pytest.mark.parametrize("name", ["SatyrRanged", "SatyrRangedElite", "SatyrRangedMiniboss"])
@pytest.mark.parametrize("step", [0.1, 0.5, 0.7])
@pytest.mark.parametrize("stays", [True, False])
def test_a_held_pose_that_ends_without_a_launch_is_forgotten(name, step, stays):
    """Also after a slow decision, and where he goes out of sight near the edge (Antigravity, review of 253)."""
    watch, box = StyxFights(_RangedZone), (-900.0, 900.0, -500.0, 500.0)
    for tick in range(21):
        watch.look(tick / 10, 0.1, (0.0, 0.0), [unit(name, (800.0, 0.0), pose="SatyrRangedAttack_Start", ago=tick / 10)],
                   lambda _: False, lambda _: True, box)
    assert watch.attacks
    after = [watch.look(2.0 + step * k, step, (0.0, 0.0), [unit(name, (800.0, 0.0))] if stays else [],
                        lambda _: False, lambda _: True, box) for k in range(1, 20)]
    assert not watch.attacks and not any(zones or due for zones, due in after)


def test_a_frame_between_the_held_pose_and_the_launch_loses_nothing():
    """As in live114, 1996.47 (Grok, review of 253)."""
    watch = StyxFights(_RangedZone)
    rows = [{"pose": "SatyrRangedAttack_Start", "ago": tick / 10} for tick in range(21)] + [{}, {"firedAgo": 0.05}]
    for tick, row in enumerate(rows):
        zones, due = watch.look(tick / 10, 0.1, (0.0, 0.0), [unit("SatyrRangedElite", (400.0, 0.0), **row)],
                                lambda _: False, lambda _: True)
    assert due and zones


def test_a_stone_whose_number_another_unit_has_is_gone():
    watch = Watch()
    for _ in range(51):
        watch(unit("HadesAmmo"))
    watch(unit("RatThug"))
    assert not watch.fights._ammo and len(watch.fights._rings) == 1


def test_his_stone_goes_off_after_five_seconds_and_a_tenth():
    watch = Watch()
    watch(unit("HadesAmmo"))
    began = watch.now
    for _ in range(53):
        watch(box=(5000.0, 6000.0, 0.0, 1000.0))  # its place is out of the picture: by the clock alone
    (_, at, _), = watch.fights._rings
    assert at - began == pytest.approx(5.1)


def test_the_refill_is_seen_after_a_great_blow_too():
    watch = Watch()
    watch(unit(hpFrac=0.4))
    watch(unit(hpFrac=1.0))
    for _ in range(8):
        watch(unit(hpFrac=1.0))
    watch(unit(hpFrac=1.0, firedAgo=0.05))
    assert len(watch.fights._rings) == 1


@pytest.mark.parametrize("late", [0.0, 0.05, 0.09])
def test_the_combos_thrust_is_known_from_its_second_launch(late):
    """The second throw has no wind-up at all, so no decision sees a pose of it."""
    watch, thrown = Watch(), None
    for ago in (0.3, 0.4, 0.5):
        watch(unit(at=(0.0, 0.0), angle=90.0, pose="HadesBattleAttackRange_StartHold", ago=ago), at=(250.0, 0.0))
    watch(unit(at=(0.0, 0.0), angle=90.0, firedAgo=0.05), at=(250.0, 0.0))
    watch(unit(at=(0.0, 0.0), angle=90.0, firedAgo=0.15), at=(250.0, 0.0))
    watch(unit(at=(0.0, 0.0), angle=270.0, firedAgo=late), at=(250.0, 0.0))
    thrown = watch.now - late
    for _ in range(2):
        attack = watch.fights.attacks[1]
        assert attack.kind == "combo" and attack.launch == pytest.approx(thrown + 0.26, abs=0.01)
        assert len(watch.fights._skulls) == 2
        watch(unit(at=(0.0, 0.0), angle=270.0, firedAgo=late + STEP), at=(250.0, 0.0))
    # The thrust's own pose, once drawn, lasts 0.1 s here and not 0.35.
    watch(unit(at=(0.0, 0.0), angle=0.0, pose="HadesBattleBidentFlurry_Start", ago=0.02), at=(250.0, 0.0))
    assert watch.fights.attacks[1].launch == pytest.approx(watch.now + 0.08)


def test_the_spins_lunge_is_taken_at_its_most():
    watch = Watch()
    zones, _ = watch(unit(at=(1095.0, 0.0), pose="HadesSpinPreview", ago=0.55))
    assert any(zone.clearance((0.0, 0.0), (0.0, 0.0)) < 1 for zone in zones)
