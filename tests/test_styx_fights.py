"""Fights in the Temple of Styx: attacks timed from their drawn wind-up (handoff 237)."""
import math

import pytest

import agent.policy.heuristic as heuristic
from agent.env.actions import ATTACK, CAST, DASH, IDLE, SPECIAL
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import HeuristicConfig, _RangedZone, _StoneRing
from agent.policy.styx import _BEAM_TURN, _BEAM_TURN_ALL, StyxFights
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


# The policy before the rules of 281 took 320, 0, 940, 820, 2210, 1380 and 2120 in the same fights, this
# one 320, 0, 955, 670, 685, 40 and 640. Of the casts most is the rings of the stones they leave: over
# twelve fights 5010 now against 5760.
@pytest.mark.parametrize("kind, second, share, most", [
    ("spin", False, 1.0, 360), ("thrust", False, 1.0, 100), ("cast", False, 1.0, 1200), ("arc", True, 1.0, 700),
    ("combo", False, 0.3, 1200), ("beam", True, 1.0, 300), ("beam", True, 0.5, 1200)])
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
    fights = StyxFights(_RangedZone, _StoneRing)
    row = unit(pose="HadesSpinPreview", ago=0.62)
    assert fights.look(1.0, STEP, (0.0, 0.0), [row], lambda ident: False, lambda seconds: True)[1]
    fights.reset()
    assert fights.look(1.0, STEP, (0.0, 0.0), [row], lambda ident: True, lambda seconds: True) == ([], False)


def test_a_wind_up_broken_off_is_forgotten():
    fights = StyxFights(_RangedZone, _StoneRing)
    ask = lambda now, row: fights.look(now, STEP, (0.0, 0.0), [row], lambda ident: False, lambda seconds: True)  # noqa: E731
    ask(1.0, unit("RatThug", pose="EnemyRatThugAttackBite_Start", ago=0.0))
    assert fights.attacks
    ask(1.1, unit("RatThug"))
    assert not fights.attacks


def test_his_stone_blows_only_if_it_was_left_alone():
    def rings(until):
        fights = StyxFights(_RangedZone, _StoneRing)
        fights.look(-STEP, STEP, (900.0, 0.0), [], lambda ident: False, lambda seconds: True)
        for tick in range(until):
            fights.look(tick * STEP, STEP, (900.0, 0.0), [unit("HadesAmmo", (0.0, 0.0), hpFrac=0.3)], lambda ident: False,
                        lambda seconds: True)
        due = [fights.look((until + tick) * STEP, STEP, (900.0, 0.0), [], lambda ident: False, lambda seconds: True)[1]
               for tick in range(15)]
        return due.index(True) * STEP if True in due else None
    assert rings(20) is None
    # Its ring grows by 875 a second and hits 120 ahead of its front: 0.9 s for 900 units. A dash
    # to meet it starts up to half a second sooner, and 0.3 s before that he holds himself ready.
    assert 0.2 <= rings(50) <= 0.9


def test_outside_the_styx_its_rules_are_never_asked(monkeypatch):
    def never(*_args):
        raise AssertionError("asked")
    monkeypatch.setattr(StyxFights, "look", never)
    for room in ("A_Combat05", "B_Combat03", "C_Boss01"):
        act(HeuristicPolicy(infer_stalls=False), unit(pose="HadesSpinPreview", ago=0.5), room=room)


def test_a_wind_up_keeps_its_length_when_his_health_passes_half():
    fights = StyxFights(_RangedZone, _StoneRing)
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
        self.fights, self.now = StyxFights(_RangedZone, _StoneRing), 0.0
        self.drawn = False

    def __call__(self, *rows, at=(0.0, 0.0), hidden=(), box=BOX, dash=True, drawn=True, **more):
        self.now += STEP
        shown, self.drawn = self.drawn, drawn
        return self.fights.look(self.now, STEP, at, list(rows), lambda ident: ident in hidden, lambda seconds: dash, box,
                                lambda place, before=False: shown if before else drawn, **more)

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


def through(place, wait, hero=(0.0, 0.0), left=1.0):
    """He alone with the ring of a stone at `place` that burns out `wait` seconds from now: whether it hits him.

    The stone lies there from the start and is seen to appear, unless `wait` is negative: then it has burnt out."""
    policy, clock, dash, hit, after = HeuristicPolicy(infer_stalls=False), 0.0, None, False, 0.01
    (x, y), move, frame = hero, 0, 0
    act(policy, at=hero)
    act(policy, at=hero)
    began = wait if wait < 0 else 5.1
    if wait < 0:
        policy._styx._rings = [(place, policy._game_now + 0.1 + began, 1600.0)]
    while clock < max(0.0, began) + 1.2:
        if frame % 10 == 0:
            rows = [unit("HadesAmmo", place, hpFrac=left)] if 0 <= clock < began else []
            move, button, _ = act(policy, *rows, at=(x, y))
            if clock < began - 0.9:
                x, y, move, button = *hero, 0, IDLE  # he stays until it is nearly due
            if button == DASH and (dash is None or clock - dash > 0.8):
                dash, way = clock, combat_direction(move - 1)
        since = clock - dash if dash is not None else 9.0
        ux, uy = way if 0.05 <= since < 0.25 else combat_direction(move - 1) if move else (0.0, 0.0)
        speed = 1500.0 if 0.05 <= since < 0.25 else 540.0
        x, y = x + ux * speed * after, y + uy * speed * after
        flat = math.hypot(x - place[0], (y - place[1]) / 0.5) - 875.0 * (clock - began)
        hit |= clock >= began and -10 < flat < 120 and not 0.05 <= since < 0.29
        clock, frame = clock + after, frame + 1
    return dash is not None, hit


@pytest.mark.parametrize("place", [(700.0, 0.0), (0.0, 500.0), (-450.0, 300.0), (300.0, -450.0)])
@pytest.mark.parametrize("wait", [-0.1, -0.13, -0.17])
def test_he_dashes_through_the_ring_of_a_stone(place, wait):
    assert through(place, wait) == (True, False)


def test_he_leaves_a_stone_before_it_burns_out():
    # Beside it the ring hits at once. Only the time since it appeared tells when.
    hits = [through((r * math.cos(turn), r * math.sin(turn)), 1.0)[1]
            for turn in (k * math.tau / 12 for k in range(12)) for r in (40.0, 140.0)]
    assert sum(hits) <= 5  # 1 of 24, and 22 without this rule


def test_a_dash_ahead_of_a_ring_is_no_way_out():
    ring = _StoneRing((0.0, 0.0), 125.0, y_scale=0.5, start=(700.0, 0.0), front=300.0)
    dash = ring.after_dash()
    assert dash.clearance(None, (400.0, 0.0)) >= 1  # to meet it
    assert dash.clearance(None, (1000.0, 0.0)) == 0  # away from it: caught at the end
    assert ring.clearance((700.0, 0.0), (400.0, 0.0)) == 0  # and no walk gets through


def test_the_dash_waits_for_a_heading_with_open_floor():
    def when(headings):
        watch = Watch()
        watch.fights._rings = [((0.0, 0.0), 0.0, 1600.0)]
        for _ in range(20):
            watch.now += STEP
            if watch.fights.look(watch.now, STEP, (900.0, 0.0), [], lambda ident: False, lambda seconds: True,
                                 open_ways=lambda: headings)[1]:
                return watch.now
        return None
    # To meet it is the way through; with a wall there, no dash is wasted on the others.
    assert when([4]) and when(range(8)) and when([]) is None and when([0]) is None


def test_a_stone_first_seen_later_has_no_date():
    watch = Watch()
    watch(drawn=False)
    watch(unit("HadesAmmo", (100.0, 0.0)))  # it came into the picture
    assert not any(any(watch(unit("HadesAmmo", (100.0, 0.0)))) for _ in range(60))
    watch(at=(700.0, 0.0))
    assert len(watch.fights._rings) == 1  # burnt out, unworn: now its ring is on the way


def test_a_stone_beaten_down_leaves_no_ring_and_a_whole_one_does():
    for health, rings in ((0.3, 0), (0.9, 1)):
        watch = Watch()
        watch(drawn=False)
        for _ in range(10):
            watch(unit("HadesAmmo", (400.0, 0.0), hpFrac=health))
        watch()
        assert len(watch.fights._rings) == rings


def test_a_stone_he_saw_appear_and_vanish_early_was_destroyed():
    watch = Watch()
    watch()
    for _ in range(10):
        watch(unit("HadesAmmo", (400.0, 0.0), hpFrac=0.84))  # as one of live119's, by a heavy blow
    watch()
    assert not watch.fights._rings and not watch.fights._ammo


def test_without_a_dash_a_ring_does_not_freeze_him():
    watch = Watch()
    watch.fights._rings = [((0.0, 0.0), 0.0, 1600.0)]
    assert not any(any(watch(at=(700.0, 0.0), dash=False)) for _ in range(20))


def test_hades_strikes_on_time_though_his_pose_ends_early():
    watch = Watch()
    for ago in (0.0, 0.1, 0.2):
        watch(unit(pose="HadesSpinPreview", ago=ago))
    launch = watch.now + 0.4
    watch(unit())
    assert watch.fights.attacks[1].launch == pytest.approx(launch)


@pytest.mark.parametrize("early", [0.17, 0.3, 0.42])
def test_a_stone_hades_drops_is_not_the_launch_of_his_spin(early):
    # live130, twice: the dash went on the stone and the spin struck 0.43 and 0.51 s later, 50 HP.
    watch = Watch()
    watch(unit(pose="HadesSpinPreview", ago=0.0))
    due = watch.now + 0.6
    while watch.now < due - early - STEP / 2:
        watch(unit(pose="HadesSpinPreview", ago=0.6 - (due - watch.now) + STEP))
    fell = due - early
    while watch.now < due - STEP - 0.03:
        watch(unit(firedAgo=round(max(0.0, watch.now + STEP - fell), 2)))
        assert not watch.fights.attacks[1].fired and watch.fights.attacks[1].launch == pytest.approx(due)
    # The spin itself seen, or only the stone's old launch: he strikes when due.
    watch(unit(firedAgo=round(watch.now + STEP - fell, 2)))
    watch(unit(firedAgo=round(watch.now + STEP - fell, 2)))
    assert watch.fights.attacks[1].fired and watch.fights.attacks[1].launch == pytest.approx(due)


def test_of_his_cast_an_early_launch_is_still_taken():
    # Some of his casts and thrusts do leave 0.2 to 0.4 s early.
    watch = Watch()
    watch(unit(pose="HadesBattleAttackRange_StartHold", ago=0.0))
    watch(unit(pose="HadesBattleAttackRange_StartHold", ago=0.1))
    watch(unit(firedAgo=0.0))
    assert watch.fights.attacks[1].fired and watch.fights.attacks[1].launch == pytest.approx(watch.now)


def test_a_spin_a_little_before_it_was_due_is_the_spin():
    watch = Watch()
    for tick in range(5):
        watch(unit(pose="HadesSpinPreview", ago=tick * STEP))
    watch(unit(firedAgo=0.0))
    assert watch.fights.attacks[1].fired and watch.fights.attacks[1].launch == pytest.approx(watch.now)


def test_out_of_hiding_an_early_launch_still_tells_when_he_struck():
    watch = Watch()
    watch(unit())
    fights = watch.fights
    fights._back = watch.now
    watch(unit())
    guess = fights.attacks[1]
    assert guess.kind == "spin" and guess.guess and not guess.fired
    watch(unit(firedAgo=0.02))
    assert guess.fired and guess.launch == pytest.approx(watch.now - 0.02)


def test_a_wind_up_seen_as_he_comes_back_is_no_guess():
    watch = Watch()
    watch(unit())
    watch.fights._back = watch.now + STEP - 0.15
    watch(unit(pose="HadesSpinPreview", ago=0.15))
    spin = watch.fights.attacks[1]
    due = spin.launch
    assert spin.began == pytest.approx(watch.fights._back) and not spin.guess
    watch(unit(firedAgo=0.02))
    assert not spin.fired and spin.launch == due


def test_a_skull_he_walks_to_meet_comes_sooner():
    def left(pace):
        watch, due = Watch(), None
        for tick in range(12):
            row = (unit(at=(900.0, 0.0), pose="HadesBattleAttackRange_StartHold", ago=tick * STEP) if tick < 5
                   else unit(at=(900.0, 0.0), firedAgo=round((tick - 5) * STEP, 2)))
            if watch(row, at=(200.0 + (tick - 11) * pace * STEP, 0.0))[1]:
                due = watch.now if due is None else due
        return due
    assert left(540.0) is not None and left(540.0) <= left(0.0)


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
    beams, _, middle = watch(row, at=(200.0, 0.0))[0]
    assert beams.margin >= 24 + 35  # never thinner than a beam and the hero
    assert not middle.normals and middle.margin == 340  # and the way out leads away from him


@pytest.mark.parametrize("room", ["D_Boss01", "D_Combat01", "C_Boss01"])
def test_he_walks_away_from_a_green_urn_he_saw_break(room):
    policy = HeuristicPolicy(infer_stalls=False)
    urn = {"id": 2, "name": "HadesTombstone", "x": 250.0, "y": 0.0}
    boss = unit(at=(190.0, 0.0))
    for _ in range(5):
        act(policy, boss, room=room, breakables=[urn])
    move, button, _ = act(policy, boss, room=room, breakables=[])
    if room == "D_Boss01":
        assert (move, button) == (5, IDLE)
        assert policy._styx.urn_escape
    else:
        assert not policy._styx._hands


@pytest.mark.parametrize("breakables", [[], None])
def test_an_urn_leaving_the_picture_or_list_does_not_send_hands(breakables):
    watch = Watch()
    urn = {"id": 2, "name": "HadesTombstone", "x": 250.0, "y": 0.0}
    watch.fights.look(0.1, STEP, (0.0, 0.0), [], lambda ident: False, lambda seconds: True,
                      breakables=[urn])
    watch.fights.look(0.2, STEP, (0.0, 0.0), [], lambda ident: False, lambda seconds: True,
                      drawn=lambda place: breakables is None, breakables=breakables)
    zones, due = watch.fights.look(0.3, STEP, (0.0, 0.0), [], lambda ident: False, lambda seconds: True,
                                   breakables=[])
    assert not zones and not due
    assert not watch.fights.urn_escape


def test_a_due_spin_keeps_its_escape_when_an_urn_breaks():
    watch = Watch()
    urn = {"id": 2, "name": "HadesTombstone", "x": 250.0, "y": 0.0}
    spin = unit(pose="HadesSpinPreview", ago=0.7)
    watch.fights.look(0.7, STEP, (0.0, 0.0), [], lambda ident: False, lambda seconds: True,
                      breakables=[urn])
    zones, due = watch.fights.look(0.8, STEP, (0.0, 0.0), [spin], lambda ident: False, lambda seconds: True,
                                   breakables=[])
    assert watch.fights._hands
    assert due
    assert len(zones) == 1 and zones[0].origin != (250.0, 0.0)
    assert not watch.fights.urn_escape


def test_hands_stay_live_behind_the_front_until_the_blast_ends():
    watch = Watch()
    urn = {"id": 2, "name": "HadesTombstone", "x": 100.0, "y": 0.0}
    watch.fights.look(0.1, STEP, (0.0, 0.0), [], lambda ident: False, lambda seconds: True,
                      breakables=[urn])
    watch.fights.look(0.2, STEP, (0.0, 0.0), [], lambda ident: False, lambda seconds: True,
                      breakables=[])
    assert watch.fights.urn_escape
    watch.fights.look(1.49, STEP, (0.0, 0.0), [], lambda ident: False, lambda seconds: True,
                      breakables=[])
    assert watch.fights.urn_escape
    watch.fights.look(1.51, STEP, (0.0, 0.0), [], lambda ident: False, lambda seconds: True,
                      breakables=[])
    assert not watch.fights.urn_escape


@pytest.mark.parametrize("gap, expected", [(0.24, True), (0.26, False)])
def test_an_urn_break_needs_two_recent_views(gap, expected):
    fights = StyxFights(_RangedZone, _StoneRing)
    urn = {"id": 2, "name": "HadesTombstone", "x": 100.0, "y": 0.0}
    fights.look(0.0, STEP, (0.0, 0.0), [], lambda ident: False, lambda seconds: True, breakables=[urn])
    fights.look(gap, STEP, (0.0, 0.0), [], lambda ident: False, lambda seconds: True, breakables=[])
    assert bool(fights.urn_escape) == expected


def test_hands_use_the_urn_ellipse_and_can_overlap_a_safe_styx_zone():
    fights = StyxFights(_RangedZone, _StoneRing)
    urn = {"id": 2, "name": "HadesTombstone", "x": 0.0, "y": 0.0}
    spin = unit(at=(1200.0, 0.0), pose="HadesSpinPreview", ago=0.1)
    fights.look(0.1, STEP, (0.0, 0.0), [spin], lambda ident: False, lambda seconds: True, breakables=[urn])
    zones, due = fights.look(0.2, STEP, (0.0, 0.0), [spin], lambda ident: False, lambda seconds: True, breakables=[])
    assert zones and not due
    zone, = fights.urn_escape
    assert zone.clearance((0.0, 224.0), (0.0, 224.0)) < 1
    assert zone.clearance((0.0, 232.0), (0.0, 232.0)) > 1
    assert zone.clearance((410.0, 0.0), (410.0, 0.0)) < 1


def test_approach_cannot_walk_into_an_urn_burst_from_outside():
    urn = {"id": 2, "name": "HadesTombstone", "x": 430.0, "y": 0.0}
    boss = unit(at=(690.0, 0.0))
    with_urn = HeuristicPolicy(infer_stalls=False)
    without_urn = HeuristicPolicy(infer_stalls=False)
    for _ in range(5):
        act(with_urn, boss, breakables=[urn])
        act(without_urn, boss, breakables=[])
    assert act(without_urn, boss, breakables=[])[0] == 1
    move, button, _ = act(with_urn, boss, breakables=[])
    assert move != 1 and button != DASH


def test_one_broken_urn_does_not_set_off_the_other():
    fights = StyxFights(_RangedZone, _StoneRing)
    left = {"id": 2, "name": "HadesTombstone", "x": -250.0, "y": 0.0}
    right = left | {"id": 3, "x": 250.0}
    fights.look(0.1, STEP, (0.0, 0.0), [], lambda ident: False, lambda seconds: True, breakables=[left, right])
    fights.look(0.2, STEP, (0.0, 0.0), [], lambda ident: False, lambda seconds: True, breakables=[right])
    assert [zone.origin for zone in fights.urn_escape] == [(-250.0, 0.0)]


def test_urn_retreat_yields_inside_a_spin_that_is_still_winding_up():
    fights = StyxFights(_RangedZone, _StoneRing)
    urn = {"id": 2, "name": "HadesTombstone", "x": 250.0, "y": 0.0}
    spin = unit(at=(200.0, 0.0), pose="HadesSpinPreview", ago=0.0)
    fights.look(0.1, STEP, (0.0, 0.0), [spin], lambda ident: False, lambda seconds: True, breakables=[urn])
    zones, due = fights.look(0.2, STEP, (0.0, 0.0), [spin], lambda ident: False, lambda seconds: True, breakables=[])
    assert not zones and not due
    assert fights._hands and not fights.urn_escape


def test_a_blocked_urn_retreat_yields_to_a_swing(monkeypatch):
    policy = HeuristicPolicy(infer_stalls=False)
    urn = {"id": 2, "name": "HadesTombstone", "x": 250.0, "y": 0.0}
    boss = unit(at=(190.0, 0.0))
    evade = policy._evade_ranged

    def blocked(threats, *args, **kwargs):
        if threats and kwargs.get("reserve_dash"):
            return 0, IDLE, 0
        return evade(threats, *args, **kwargs)

    monkeypatch.setattr(policy, "_evade_ranged", blocked)
    for _ in range(5):
        act(policy, boss, breakables=[urn])
    assert act(policy, boss, breakables=[])[1] == ATTACK


@pytest.mark.parametrize("scene, expected", [
    ("spin due", True), ("thrust due", True), ("arc due", True),
    ("early", False), ("begun", False), ("skull", False), ("rat", False),
    ("hands", False), ("ring", False), ("beam", False), ("stone soon", False), ("stone later", True),
])
def test_wall_dash_offer_requires_imminent_melee_and_no_persistent_hazard(scene, expected):
    fights = StyxFights(_RangedZone, _StoneRing)
    pose, age = {
        "thrust due": ("HadesBattleBidentFlurry_Start", 0.3),
        "arc due": ("HadesBattleAttackArcOne_Start", 0.6),
        "early": ("HadesSpinPreview", 0.24),
        "begun": ("HadesSpinPreview", 0.8),
        "skull": ("HadesBattleAttackRange_StartHold", 0.5),
        "rat": ("EnemyRatThugAttackBite_Start", 0.45),
    }.get(scene, ("HadesSpinPreview", 0.65))
    units = [unit(name="RatThug" if scene == "rat" else "Hades", pose=pose, ago=age)]
    if scene == "hands":
        fights._hands.append(((300.0, 0.0), 0.8))
    if scene == "ring":
        fights._rings.append(((900.0, 0.0), 0.8, 1600.0))
    if scene == "beam":
        units.append(unit(pose="HadesBattleCastBeam_Start") | {"id": 9})
    if scene.startswith("stone"):
        age = 4.9 if scene == "stone soon" else 4.0
        fights._ammo[9] = 1.0 - age, (1250.0, 0.0), 1.0, True
        units.append(unit(name="HadesAmmo", at=(1250.0, 0.0)) | {"id": 9})
    zones, due = fights.look(1.0, STEP, (0.0, 0.0), units, lambda _: False, lambda _: True, breakables=[])
    assert bool(fights.wall_dash_offer) == expected
    if expected:
        zone, left = fights.wall_dash_offer
        assert due and zone in zones and 0 <= left <= 0.15


@pytest.mark.parametrize("obstacle, button", [
    ("wall", DASH), ("pit", IDLE), ("other attack", IDLE), ("not ready", IDLE), ("other room", IDLE),
    ("trap", IDLE), ("shot", IDLE), ("fuse", IDLE), ("worse heading", IDLE), ("no wall", IDLE),
    ("20 to walk", IDLE), ("50 to walk", IDLE), ("late walk", DASH),
])
def test_wall_stopped_hades_dash_requires_a_safe_exit_and_time_to_use_it(monkeypatch, obstacle, button):
    class Arena:
        geometry = {"gap_polygons": []}

        def terrain_step_clear(self, start, end, **options):
            length = math.dist(start, end)
            return length < 130.0 and (obstacle != "worse heading" or end[0] < -0.5 * length)

        def _intersecting_polygons(self, start, end, *, kind):
            return [object()] if obstacle != "no wall" and math.dist(start, end) >= 130.0 else []

    policy = HeuristicPolicy(infer_stalls=False)
    frame = obs(room="D_Combat01" if obstacle == "other room" else "D_Boss01")
    policy.act(frame)
    assert policy._protective_dash_ready
    wall = Arena()
    monkeypatch.setattr(policy._combat_approach, "terrain_view", lambda _: (None, wall, (True, None)))
    if obstacle == "pit":
        monkeypatch.setattr(heuristic, "gap_step_clear", lambda *args: False)
    if obstacle == "trap":
        monkeypatch.setattr(heuristic, "_beam_step_clear", lambda start, end, *_: math.dist(start, end) < 200)
    if obstacle == "not ready":
        policy._dash_wait = 2
    if obstacle == "shot":
        policy._shot_zones = [_RangedZone((500.0, 0.0), 100.0)]
    hazards = [(100.0, 100.0, 0.0, {"name": "BlastCubeFused", "fusing": True})] if obstacle == "fuse" else []
    margin = {"20 to walk": 170.0, "50 to walk": 200.0, "late walk": 170.0}.get(obstacle, 500.0)
    threat = _RangedZone((-150.0, 0.0), margin)
    threats = [threat]
    if obstacle == "other attack":
        threats.append(_StoneRing((150.0, 0.0), 125.0, start=(0.0, 0.0), front=50.0))
    policy._styx.wall_dash_offer = threat, 0.04 if obstacle == "late walk" else 0.14
    action = policy._evade_ranged(threats, frame, (0.0, 0.0), 0.0, [], hazards, [], True)
    assert action[1] == button
    if obstacle.endswith("to walk"):
        assert action[0] == 1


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
        if clock < 1.1:
            return unit(at=(250.0, 0.0), angle=90.0, firedAgo=round(clock - 0.5, 2))
        if clock < 1.25:
            return unit(at=(250.0, 0.0), angle=270.0, firedAgo=round(clock - 1.1, 2))
        return unit(at=(250.0, 0.0), angle=180.0, pose="HadesBattleBidentFlurry_Start", ago=clock - 1.25)
    rows = walk(HeuristicPolicy(infer_stalls=False), hades, seconds=1.5)
    assert [round(clock, 1) for clock, _, _, button in rows if button == DASH][-1:] in ([1.2], [1.3])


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
    watch, box = StyxFights(_RangedZone, _StoneRing), (-900.0, 900.0, -500.0, 500.0)
    for tick in range(21):
        watch.look(tick / 10, 0.1, (0.0, 0.0), [unit(name, (800.0, 0.0), pose="SatyrRangedAttack_Start", ago=tick / 10)],
                   lambda _: False, lambda _: True, box)
    assert watch.attacks
    after = [watch.look(2.0 + step * k, step, (0.0, 0.0), [unit(name, (800.0, 0.0))] if stays else [],
                        lambda _: False, lambda _: True, box) for k in range(1, 20)]
    assert not watch.attacks and not any(zones or due for zones, due in after)


def test_a_frame_between_the_held_pose_and_the_launch_loses_nothing():
    """As in live114, 1996.47 (Grok, review of 253)."""
    watch = StyxFights(_RangedZone, _StoneRing)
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
    watch()
    watch(unit("HadesAmmo"))
    began = watch.now
    for _ in range(53):
        watch(drawn=False)  # its place is out of the picture: by the clock alone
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
    for k in range(1, 6):
        watch(unit(at=(0.0, 0.0), angle=90.0, firedAgo=0.05 + k * STEP), at=(250.0, 0.0))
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


# Points of the reviews of 281 ------------------------------------------------

def test_two_rings_at_once_are_both_got_past():
    ring = {"y_scale": 0.5, "start": (0.0, 0.0)}
    # The one is met by the dash to the left, the other bursts there while it lands.
    first = _StoneRing((-700.0, 0.0), 125.0, front=350.0, **ring).after_dash()
    second = _StoneRing((-350.0, 0.0), 125.0, front=-260.0, passing=False, **ring).after_dash()
    assert first.clearance(None, (-300.0, 0.0)) >= 1 and second.clearance(None, (-300.0, 0.0)) == 0

    watch = Watch()
    watch.fights._rings = [((-700.0, 0.0), 0.0, 1600.0), ((-350.0, 0.0), 0.65, 1600.0)]
    looks = [watch() for _ in range(12)]
    assert any(due and sum(isinstance(zone, _StoneRing) for zone in zones) == 2 for zones, due in looks)


def test_he_dashes_where_the_ring_lets_him_through_and_not_just_anywhere():
    ways = set()
    for place in ((700.0, 0.0), (-700.0, 0.0), (0.0, 350.0), (0.0, -350.0)):
        policy = HeuristicPolicy(infer_stalls=False)
        act(policy)
        policy._styx._rings = [(place, policy._game_now, 1600.0)]
        move = next(move for move, button, _ in (act(policy) for _ in range(12)) if button == DASH)
        way = combat_direction(move - 1)
        assert way[0] * place[0] + way[1] * place[1] > 0, (place, move)  # to meet it
        ways.add(move)
    assert len(ways) == 4


def test_a_stones_number_used_again_out_of_the_picture_is_not_known():
    watch = Watch()
    watch()
    for _ in range(3):
        watch(unit("HadesAmmo", (400.0, 0.0)))
    place = next(iter(watch.fights._ammo.values()))[1]
    for _ in range(3):
        watch(unit("HadesAmmo", (3000.0, 0.0)), drawn=False)
    assert [stone[1] for stone in watch.fights._ammo.values()] == [place]


def test_a_stone_first_seen_later_that_goes_out_of_the_picture_leaves_no_ring():
    watch = Watch()
    watch(drawn=False)
    for _ in range(10):
        watch(unit("HadesAmmo", (400.0, 0.0)))
    for _ in range(10):
        watch(drawn=False)
    watch()
    assert not watch.fights._rings


def test_a_stone_that_does_not_burn_out_on_time_loses_its_date():
    watch = Watch()
    watch()
    for _ in range(54):
        watch(unit("HadesAmmo", (400.0, 0.0)))
    assert [stone[3] for stone in watch.fights._ammo.values()] == [False]


def test_with_slow_decisions_he_still_leaves_the_stone_and_meets_its_ring():
    fights, now, due = StyxFights(_RangedZone, _StoneRing), 0.0, []
    for step in range(30):
        now += 0.3
        rows = [unit("HadesAmmo", (0.0, 0.0))] if 0.5 < now < 5.7 else []
        due.append((now, fights.look(now, 0.3, (700.0, 0.0), rows, lambda ident: False, lambda seconds: True)[1]))
    times = [at for at, wanted in due if wanted]
    # It appears at 0.6 and burns out at 5.7; its ring is at him 0.66 s later.
    assert times and 5.5 < times[0] < 6.3 and times[-1] < 6.5


def test_both_skulls_of_the_combo_keep_their_own_launch():
    watch = Watch()
    for ago in (0.3, 0.4, 0.5):
        watch(unit(at=(0.0, 0.0), angle=90.0, pose="HadesBattleAttackRange_StartHold", ago=ago), at=(0.0, 600.0))
    for k in range(6):
        watch(unit(at=(0.0, 0.0), angle=90.0, firedAgo=0.05 + k * STEP), at=(0.0, 600.0))
    first = watch.now - 0.55
    watch(unit(at=(0.0, 0.0), angle=270.0, firedAgo=0.0), at=(0.0, 600.0))
    assert [skull.launch for skull in watch.fights._skulls] == [pytest.approx(first), pytest.approx(watch.now)]


def test_he_begins_no_swing_when_his_dash_is_all_but_back_as_a_ring_arrives():
    def due(back):
        watch = Watch()
        watch.fights._rings = [((0.0, 0.0), 0.0, 1600.0)]
        return [round(700.0 - 875.0 * watch.now) for _ in range(12)
                if watch.fights.look(tick(watch), STEP, (700.0, 0.0), [], lambda ident: False,
                                     lambda seconds: watch.now + seconds >= back)[1]]

    def tick(watch):
        watch.now += STEP
        return watch.now
    assert due(0.85) and all(left < 260 for left in due(0.85))
    assert not due(3.0)


# A weapon pressed during a dash ends its protection (handoff 311) -------------

def pressed_after(monkeypatch, wants, seconds, flag="_styx_due"):
    """What he presses so long after a dash, when he would like to press `wants`."""
    policy = HeuristicPolicy()

    def dash(*args):
        if flag:
            setattr(policy, flag, True)  # as `_choose` finds it out
        return 3, DASH, 1

    monkeypatch.setattr(policy, "_choose", dash)
    act(policy, unit(at=(900.0, 0.0)))
    assert policy._previous_button == DASH
    monkeypatch.setattr(policy, "_choose", lambda *args: (0, wants, 1))
    policy._dash_at -= seconds - 2 * policy.frame_seconds  # finer than whole frames
    act(policy, unit(at=(900.0, 0.0)), frames=2)
    return policy._previous_button


@pytest.mark.parametrize("flag", ["_styx_due", "_spin_due", "_bull_due", "_rush_due"])
def test_no_weapon_until_a_dash_through_a_blow_has_done_its_work(monkeypatch, flag):
    for wants in (ATTACK, SPECIAL, CAST):
        assert pressed_after(monkeypatch, wants, 0.1, flag) == IDLE
        assert pressed_after(monkeypatch, wants, 0.24, flag) == IDLE
        assert pressed_after(monkeypatch, wants, 0.3, flag) == wants


def test_after_any_other_dash_he_strikes_at_once(monkeypatch):
    assert pressed_after(monkeypatch, ATTACK, 0.1, None) == ATTACK


@pytest.mark.parametrize("seconds, pressed", [(0.22, False), (0.3, True)])
def test_an_ordinary_call_waits_as_well(monkeypatch, seconds, pressed):
    policy, free = HeuristicPolicy(HeuristicConfig(use_call=True)), []

    def dash(*args):
        policy._styx_due = True
        return 3, DASH, 1

    monkeypatch.setattr(policy, "_choose", dash)
    monkeypatch.setattr(policy, "_call_press", lambda *args: free.append(args[4]))
    act(policy, unit(at=(900.0, 0.0)))
    monkeypatch.setattr(policy, "_choose", lambda *args: (0, IDLE, 1))
    obs_ = obs(unit(at=(900.0, 0.0)), frames=2)
    policy._dash_at -= seconds - 2 * policy.frame_seconds
    policy.act(obs_)
    assert free == [pressed]


def test_a_dash_that_was_never_sent_holds_nothing_back(monkeypatch):
    policy = HeuristicPolicy()
    policy._previous_button, policy._dash_through = DASH, True
    policy.note_applied_button(IDLE)
    assert not policy._dash_through


def test_his_cast_arms_the_swing_hold_before_its_dash():
    watch = Watch()
    # No blow to come: free to swing. (His cast is due 0.6 s after its first picture.)
    watch(unit(at=(100.0, 0.0)))
    assert not watch.fights.hold_weapon
    # Nearer, and before the dash window: hold weapons so a swing cannot block the dash.
    watch(unit(at=(100.0, 0.0), pose="HadesBattleAttackRange_StartHold", ago=0.12))
    watch(unit(at=(100.0, 0.0), pose="HadesBattleAttackRange_StartHold", ago=0.22))
    assert watch.fights.hold_weapon
    # Without a dash ready in time, do not hold weapons.
    watch_no_dash = Watch()
    watch_no_dash(unit(at=(100.0, 0.0), pose="HadesBattleAttackRange_StartHold", ago=0.22), dash=False)
    assert not watch_no_dash.fights.hold_weapon
    # Once urgent, the dash takes over so hold_weapon clears.
    watch(unit(at=(100.0, 0.0), pose="HadesBattleAttackRange_StartHold", ago=0.32))
    _, due = watch(unit(at=(100.0, 0.0), pose="HadesBattleAttackRange_StartHold", ago=0.42))
    assert due and not watch.fights.hold_weapon


FLURRY = [{"name": "SwordTwoComboTrait"}]


def with_traits(frame, traits=FLURRY):
    """As the bridge sends them: `hud` says whether it shows, the tray is the hero's."""
    return frame | {"hud": True, "hero": frame["hero"] | {"traits": traits}}


def test_satyr_dart_does_not_hold_weapons():
    watch = Watch()
    satyr = {"id": 2, "name": "SatyrRangedElite", "x": 400.0, "y": 0.0, "los": True,
             "angle": 180.0, "windup": {"kind": "pose", "name": "SatyrRangedAttack_Start", "ago": 0.3}}
    watch(satyr)
    assert not watch.fights.hold_weapon


@pytest.mark.parametrize("room, wants, expected", [
    ("D_Boss01", ATTACK, IDLE),
    ("D_Boss01", SPECIAL, IDLE),
    ("D_Boss01", CAST, IDLE),
    ("D_Boss01", DASH, DASH),
    ("D_Combat01", ATTACK, ATTACK),
])
def test_the_swing_hold_stops_weapons_only_in_his_room(monkeypatch, room, wants, expected):
    policy = HeuristicPolicy(infer_stalls=False)

    def fake_choose(*args):
        policy._styx.hold_weapon = True
        return 0, wants, 1

    monkeypatch.setattr(policy, "_choose", fake_choose)
    policy._sword_chain = ((0, 0, 0, True), 1, 0.0)
    frame = obs(unit(at=(100.0, 0.0)), room=room)
    action = policy.act(with_traits(frame))
    assert action[1] == expected
    if room == "D_Boss01" and wants in (ATTACK, SPECIAL, CAST):
        assert policy._sword_chain is None


def test_the_swing_hold_needs_flurry_slash_on_a_tray_that_shows():
    row = unit(at=(100.0, 0.0), pose="HadesBattleAttackRange_StartHold", ago=0.22)
    pressed = []
    # Only Flurry Slash's swings keep a dash back: without it he swings on.
    for traits in (FLURRY, [], [{"name": "SwordCriticalTrait"}]):
        policy = HeuristicPolicy(infer_stalls=False)
        pressed.append(policy.act(with_traits(obs(row), traits))[1])
        assert policy._styx.hold_weapon
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(with_traits(obs(row)) | {"hud": False})  # hidden: no tray to read, and no error
    assert pressed == [IDLE, ATTACK, ATTACK]


def test_his_spin_holds_flurry_swings_from_the_step_that_blocks_the_dash():
    # live126, 5962.74: the swing 0.53 s before the spin's blow ate the dash 0.11 s before it.
    held = []
    for ago in (0.02, 0.12, 0.22, 0.32):
        watch = Watch()
        watch(unit(at=(150.0, 0.0), pose="HadesSpinPreview", ago=ago))
        held.append(watch.fights.hold_weapon)
    assert held == [False, False, True, True], held


def test_the_swing_hold_keeps_the_call(monkeypatch):
    policy, free = HeuristicPolicy(HeuristicConfig(use_call=True), infer_stalls=False), []

    def fake_choose(*args):
        policy._styx.hold_weapon = True
        return 0, ATTACK, 1

    monkeypatch.setattr(policy, "_choose", fake_choose)
    monkeypatch.setattr(policy, "_call_press", lambda *args: free.append(args[4]))
    action = policy.act(with_traits(obs(unit(at=(100.0, 0.0)))))
    assert action[1] == IDLE
    assert free == [True]


def arc_combo(gone=False):
    """Hades' first two arc swings as recorded: he at (0, 0) looks right, each swing carries
    him on by 200. Returns, for each step after the first launch, the seconds since and the
    zones; `gone`: he is out of the picture from the wind-up's end on."""
    watch, steps = Watch(), []
    for tick in range(1, 7):
        watch(unit(at=(0.0, 0.0), pose="HadesBattleAttackArcOne_Start", ago=round(tick * STEP, 2), angle=0.0),
              at=(560.0, 0.0))
    launch = watch.fights.attacks[1].launch
    while (since := watch.now + STEP - launch) < 0.5:
        swings = [max(0.0, since), max(0.0, since - 0.35)]
        x = sum(200 * min(1.0, 1 - math.exp(-7.5 * swing)) for swing in swings)
        fired = swings[1] or swings[0]
        row = unit(at=(x, 0.0), angle=0.0, **({"firedAgo": round(fired, 2)} if since > 0 else
                                             {"windup": {"kind": "pose", "name": "HadesBattleAttackArcOne_Start",
                                                         "ago": round(0.65 + since, 2)}}))
        # He was near the picture's edge, else his absence would show that he is not there.
        zones, _ = watch(row, at=(560.0, 0.0), **(dict(hidden=(1,), box=(-100.0, *BOX[1:])) if gone else {}))
        if since > 0:
            steps.append((since, zones))
    return steps


@pytest.mark.parametrize("gone", [False, True])
def test_the_second_arc_swing_is_expected_where_its_lunge_ends(gone):
    # live128, 2341.72, 2346.13 and 2363.65: from 0.05 s before the second swing on its lunge
    # was left out, he walked back in and was hit. In the first of them Hades was out of view.
    steps = arc_combo(gone)
    assert len(steps) >= 4
    for since, zones in steps:
        if 0.06 < since < 0.4:  # up to 0.05 the unseen first swing may still be to come
            # His second swing ends about 400 from where he began, and reaches 400 from there.
            assert any(zone.clearance((790.0, 0.0), (790.0, 0.0)) < 1 for zone in zones), since
            assert all(zone.clearance((900.0, 0.0), (900.0, 0.0)) >= 1 for zone in zones), since


def test_back_in_view_with_the_second_swing_there_is_no_third():
    watch, edge = Watch(), (-100.0, *BOX[1:])
    for tick in range(1, 7):
        watch(unit(at=(0.0, 0.0), pose="HadesBattleAttackArcOne_Start", ago=round(tick * STEP, 2), angle=0.0),
              at=(700.0, 0.0))
    launch = watch.fights.attacks[1].launch
    while watch.now < launch + 0.3:
        watch(unit(at=(0.0, 0.0)), at=(700.0, 0.0), hidden=(1,), box=edge)
    watch(unit(at=(210.0, 0.0), firedAgo=0.02, angle=0.0), at=(700.0, 0.0), box=edge)
    assert watch.fights.attacks[1].launch == launch and watch.fights.attacks[1].fired


def beams_from_out_of_sight(hp, stay, seconds=2.9, launch=1.2):
    """Hades fires his beams in view, 600 units off, and is then outside the picture. For each look from then on: seconds since
    the launch, whether he is out of sight, the policy's axis, the true one, and the units to the nearest true beam.
    `stay`: the hero does not move."""
    policy, turn = HeuristicPolicy(infer_stalls=False), 22.5 if hp <= 0.5 else 30.0
    apart, wait = (20.0, launch) if hp <= 0.5 else (30.0, 2.0)
    place, (x, y), facing, dash, rows = (0.0, -600.0), (0.0, 0.0), 246.0, 0, []
    for tick in range(round((wait + seconds) / STEP)):
        clock = tick * STEP
        fired = clock - wait
        if fired < 0:
            hades = unit(at=place, angle=facing, pose="HadesBattleCastBeam_Start", ago=clock, hpFrac=hp)
        else:
            off = math.remainder(math.degrees(math.atan2(place[1] - y, x - place[0])) - facing, 360)
            facing += math.copysign(min(abs(off), turn * STEP), off)
            hades = unit(at=place, angle=facing, firedAgo=round(fired, 2), hpFrac=hp)
        if fired > 0.35:  # what an unseen row says must not matter
            hades = unit(at=(300.0, -1000.0), angle=facing + 77, firedAgo=round(fired, 2), hpFrac=hp)
        # From 0.3 s after the launch on the picture lies lower, and Hades is above it.
        middle = y if fired > 0.25 else y - 300
        move, button, _ = act(policy, hades, at=(x, y), view={"x": x, "y": middle, "halfWidth": 1200, "halfHeight": 680})
        attack = next((a for a in policy._styx.attacks.values() if a.kind == "beam"), None)
        if fired > 0.35:
            off = math.remainder(math.degrees(math.atan2(place[1] - y, x - place[0])) - facing, apart)
            rows.append((fired, policy._cue_view.lost_sight(1), math.degrees(attack.axis), facing,
                         math.dist(place, (x, y)) * abs(math.sin(math.radians(off)))))
        if move and not stay:
            ux, uy = combat_direction(move - 1)
            reach = 150.0 if button == DASH or dash else 54.0
            dash = button == DASH
            x, y = x + ux * reach, y + uy * reach
    return rows


@pytest.mark.parametrize("hp", [0.2, 0.9])
def test_beams_turn_on_while_hades_is_out_of_the_picture(hp):
    """live136: they swept 24 degrees on to him while the policy kept them where it had last seen Hades (handoff 375)."""
    rows = beams_from_out_of_sight(hp, stay=True)
    assert all(lost for _, lost, *_ in rows)
    assert max(abs(math.remainder(axis - true, 360)) for _, _, axis, true, _ in rows) < 3


def test_he_does_not_stand_in_beams_whose_caster_is_out_of_the_picture():
    rows = beams_from_out_of_sight(0.2, stay=False)
    assert sum(gap < 24 for fired, *_, gap in rows if fired > 0.8) <= 2


@pytest.mark.parametrize("all_round, off, gap, left", [
    (True, 40, 1.0, 17.5), (False, 40, 1.0, 10), (True, -40, 1.0, -17.5), (True, 5, 1.0, 0), (True, 40, 0.2, 35.5)])
def test_unseen_beams_turn_for_as_long_as_it_was_and_no_farther_than_on_to_him(all_round, off, gap, left):
    from agent.policy.styx import StyxFights, _Attack, _bearing
    place, hero = (0.0, 0.0), (500.0, 100.0)
    beams = _Attack("beam", "Hades", 0.0, 1.0, place, _bearing(place, hero) - math.radians(off),
                    fired=True, all_round=all_round, turned=2.0)
    StyxFights._turn_beams(beams, 2.0 + gap, hero)
    assert math.degrees(math.remainder(_bearing(place, hero) - beams.axis, math.tau)) == pytest.approx(left)


def test_beams_seen_without_a_drawn_facing_turn_on_too():
    # Codex' review: such a look must not lose the time before it.
    watch, row = Watch(), unit(at=(0.0, 0.0), angle=0.0, hpFrac=0.4)
    watch(row | {"windup": {"kind": "pose", "name": "HadesBattleCastBeam_Start", "ago": 1.45}}, at=(500.0, 0.0))
    for _ in range(3):
        watch(row, at=(500.0, 0.0))
    beams, since = watch.fights.attacks[1], watch.now
    assert beams.fired and beams.axis == 0
    for _ in range(5):
        watch(row | {"angle": None}, at=(0.0, -500.0))
    assert math.degrees(abs(beams.axis)) == pytest.approx(22.5 * (watch.now - since))
    watch(row | {"angle": 60.0}, at=(0.0, -500.0))
    assert beams.axis == math.radians(60)  # drawn again: that counts


def beams_out(at, turned, hp=0.3, place=(0.0, 0.0), since=0.5):
    """Hades' beams, out for that long; the nearest is `turned` degrees behind the hero, going round to him."""
    watch = Watch()
    towards = math.degrees(math.atan2(place[1] - at[1], at[0] - place[0]))
    row = unit(at=place, angle=towards - turned, hpFrac=hp)
    launch = 1.2 if hp <= 0.5 else 2.0
    watch(row | {"windup": {"kind": "pose", "name": "HadesBattleCastBeam_Start", "ago": launch - 0.05}}, at=at)
    for tick in range(round(since / STEP) + 1):
        found = watch(row | {"firedAgo": round(tick * STEP + 0.05, 2)}, at=at)
    return watch, found


@pytest.mark.parametrize("hp, ways", [(0.3, 18), (0.0, 18), (0.51, 3)])
def test_his_bar_at_nothing_still_means_eighteen_beams(hp, ways):
    # live138: his bar read 0, the policy took the beams for three and walked through them.
    watch, (zones, _) = beams_out((600.0, 0.0), 8.0, hp=hp)
    assert watch.fights.attacks[1].all_round == (ways == 18)
    assert len(zones[0].normals) == ways


def test_the_room_beside_a_beam_is_on_the_side_it_turns_to():
    _, (zones, _) = beams_out((600.0, 0.0), 10.0)

    def free(degrees):  # from the beam behind him, the way they turn
        on = math.radians(-10.0 + degrees)
        at = 600.0 * math.cos(on), -600.0 * math.sin(on)
        return zones[0].clearance(at, at) >= 1
    assert not free(8.0) and free(20.0 - 7.0)


@pytest.mark.parametrize("side", [1, -1])
@pytest.mark.parametrize("behind", [101.0, 8.0])
def test_he_walks_round_with_the_beams_and_not_straight_outwards(side, behind):
    # live139 (5731.0 and 5739.5): in the gap with a beam close behind, he walked and dashed outwards until it was on him.
    policy, (x, y) = HeuristicPolicy(infer_stalls=False), (430.0, 0.0)
    angle, near = -side * behind, []
    for tick in range(38):
        clock = tick * STEP
        since = clock - 1.2
        row = unit(at=(0.0, 0.0), angle=angle % 360, hpFrac=0.3, **(
            {"pose": "HadesBattleCastBeam_Start", "ago": clock} if since < 0 else {"firedAgo": round(since, 2)}))
        move, button, _ = act(policy, row, at=(x, y))
        if since < 0.3:
            continue  # he starts from there
        if move:
            ux, uy = combat_direction(move - 1)
            reach = 150.0 if button == DASH else 54.0
            x, y = x + ux * reach, y + uy * reach
        off = math.remainder(math.degrees(math.atan2(-y, x)) - angle, 360)
        angle += math.copysign(min(abs(off), 2.25), off)
        spoke = math.remainder(math.degrees(math.atan2(-y, x)) - angle, 20)
        if since < 3.0:
            near.append(math.hypot(x, y) * math.sin(math.radians(abs(spoke))))
    assert min(near) > 31


def test_the_longer_look_ahead_steers_his_walk_and_does_not_spend_the_dash():
    # 800 units off, a beam 7 degrees behind him is there in 0.3 s, not before his next step.
    _, (zones, urgent) = beams_out((800.0, 0.0), 7.0)
    assert zones[0].clearance((800.0, 0.0), (800.0, 0.0)) < 1 and not urgent
    _, (zones, urgent) = beams_out((800.0, 0.0), 4.0)
    assert urgent


@pytest.mark.parametrize("hp", [0.3, 0.7])
@pytest.mark.parametrize("side", [1, -1])
def test_a_dash_does_not_land_just_behind_the_beam_he_faces_along(hp, side):
    # live125 (2795.1): he dashed through that beam and landed close behind it, and it turned back on to him.
    distance = 800.0
    _, (zones, urgent) = beams_out((distance, 0.0), side * 8.0, hp=hp)
    turn = math.degrees(_BEAM_TURN_ALL if hp <= 0.5 else _BEAM_TURN) * STEP

    def free(units):  # beyond that beam, seen from the hero
        on = math.radians(-side * 8.0) - side * math.asin(units / distance)
        at = distance * math.cos(on), -distance * math.sin(on)
        return all(zone.clearance(at, at) >= 1 for zone in zones)
    back = distance * math.radians(turn)  # so far it comes back in one decision
    assert not free(59 + 0.9 * back) and free(59 + 1.2 * back)
    assert not urgent  # the room behind it is no reason to dash


@pytest.mark.parametrize("hp, launch", [(0.0, 1.2), (0.3, 1.2), (0.7, 2.0)])
def test_the_beams_of_his_second_bar_leave_sooner_also_with_his_bar_at_nothing(hp, launch):
    watch = Watch()
    row = unit(at=(600.0, 0.0), hpFrac=hp)
    watch(row | {"windup": {"kind": "pose", "name": "HadesBattleCastBeam_Start", "ago": 0.5}})
    beams = watch.fights.attacks[1]
    assert beams.launch - beams.began == pytest.approx(launch)


@pytest.mark.parametrize("hp, rate", [(0.3, 22.5), (0.7, 30.0)])
def test_the_room_for_the_turning_follows_the_beams_own_rate(hp, rate):
    # The zone's far edge on the side they turn to: a beam, the hero, and 0.3 s of turning.
    _, (zones, _) = beams_out((500.0, 0.0), 14.0, hp=hp)

    def free(units):
        on = math.radians(-14.0 + rate * 0.15) + math.asin(units / 500.0)  # from the middle of what they sweep
        at = 500.0 * math.cos(on), -500.0 * math.sin(on)
        return zones[0].clearance(at, at) >= 1
    edge = min(59 + 500 * math.radians(rate * 0.15), 0.95 * 500 * math.sin(math.radians(10 if hp <= 0.5 else 15)))
    assert not free(edge - 2) and free(edge + 2)


@pytest.mark.parametrize("side", [1, -1])
def test_a_beam_just_behind_him_where_the_gaps_are_narrow_still_calls_for_the_dash(side):
    # 9.3 degrees ahead of a beam's line, 360 units out: nearer to it than its width.
    _, (_, urgent) = beams_out((360.0, 0.0), side * 30.7)
    assert urgent


@pytest.mark.parametrize("pose, wait", [("HadesBattleAttackRange_StartHold", 0.5), ("HadesBattleAttackArcOne_Start", 0.65)])
def test_his_other_blows_come_faster_too_with_his_bar_at_nothing(pose, wait):
    for hp in (0.3, 0.0):
        watch = Watch()
        watch(unit(hpFrac=0.02))
        watch(unit(hpFrac=1.0))  # his second bar
        watch(unit(hpFrac=hp, windup={"kind": "pose", "name": pose, "ago": 0.0}))
        attack = watch.fights.attacks[1]
        assert attack.launch - attack.began == pytest.approx(0.8 * wait)


@pytest.mark.parametrize("hp, wait, rate", [(0.4, 1.2, 22.5), (0.9, 2.0, 30.0)])
def test_hades_beams_launch_on_schedule_after_he_leaves_the_picture(hp, wait, rate):
    watch = Watch()
    hero = (700.0, 0.0)
    row = unit(at=(0.0, 0.0), angle=-45.0, hpFrac=hp)
    watch(row | {"windup": {"name": "HadesBattleCastBeam_Start", "ago": wait - 0.2}}, at=hero)
    launch = watch.fights.attacks[1].launch
    box = (500.0, -500.0, 1500.0, 500.0)
    while watch.now + STEP < launch - 1e-6:
        watch(row, at=hero, hidden=(1,), box=box)
        assert not watch.fights.attacks[1].fired

    # Neither a newer fire timestamp nor the facing or position of a hidden row counts.
    hidden = row | {"x": 999.0, "angle": 90.0, "firedAgo": 0.01}
    # He turned with the hero until the launch, whichever way he faced when last drawn.
    attack = watch.fights.attacks[1]
    while not attack.fired:
        watch(hidden, at=(700.0, -700.0), hidden=(1,), box=box)
        assert watch.now < launch + 1.1 * STEP
    started = watch.now
    assert attack.fired and math.degrees(attack.axis) == pytest.approx(45.0, abs=0.1 + rate * STEP)
    before = math.degrees(attack.axis)
    while watch.now < launch + 0.3:
        watch(hidden, at=(700.0, 700.0), hidden=(1,), box=box)
    assert attack.launch == launch
    assert attack.fired
    assert attack.place == (0.0, 0.0)
    assert math.degrees(attack.axis) == pytest.approx(before - rate * (watch.now - started))


def beams_wound_up(watch, hp=0.4, wait=1.2):
    row = unit(at=(0.0, 0.0), angle=-45.0, hpFrac=hp)
    watch(row | {"windup": {"name": "HadesBattleCastBeam_Start", "ago": wait - 0.2}}, at=(700.0, 0.0))
    return row, watch.fights.attacks[1].launch


@pytest.mark.parametrize("hides", [True, False])
@pytest.mark.parametrize("late, corrected", [(0.15, True), (0.26, True), (0.45, False)])
def test_the_beams_launch_seen_later_corrects_the_reckoned_one(hides, late, corrected):
    watch = Watch()
    row, launch = beams_wound_up(watch)
    away = {"hidden": (1,), "box": (500.0, -500.0, 1500.0, 500.0)} if hides else {}
    while watch.now < launch + 0.6:
        watch(row, at=(700.0, 0.0), **away)
    assert watch.fights.attacks[1].reckoned and watch.fights.attacks[1].launch == launch

    watch(row | {"firedAgo": watch.now + STEP - launch - late}, at=(700.0, 0.0))
    attack = watch.fights.attacks[1]
    assert attack.launch == pytest.approx(launch + late if corrected else launch)
    assert attack.reckoned is not corrected
    seen = attack.launch
    watch(row | {"firedAgo": 0.0}, at=(700.0, 0.0))  # something else of his, later
    assert attack.launch == seen


def test_puddles_before_his_beams_are_not_their_launch():
    watch = Watch()  # live141: Dionysus' puddles 0.39 to 0.48 s sooner; the beams were forgotten as they still burnt
    row, launch = beams_wound_up(watch, hp=0.9, wait=2.0)
    # The pose is gone with the puddles, some looks before the time.
    began = watch.fights.attacks[1].began
    watch.fights.attacks[1].launch = launch = watch.now + 0.45
    watch(row | {"firedAgo": 0.01}, at=(700.0, 0.0))
    attack = watch.fights.attacks[1]
    assert attack.began == began and not attack.fired and attack.launch == launch
    while watch.now < launch + 0.1:
        watch(row | {"firedAgo": 1.0}, at=(700.0, 0.0))
    watch(row | {"firedAgo": 0.05}, at=(700.0, 0.0))
    assert attack.fired and attack.launch == pytest.approx(watch.now - 0.05)


def test_beams_with_no_launch_seen_are_remembered_a_little_longer():
    watch = Watch()
    row, launch = beams_wound_up(watch)
    away = {"hidden": (1,), "box": (500.0, -500.0, 1500.0, 500.0)}
    while watch.now + STEP < launch + 3.1 + 0.3 - 1e-6:
        watch(row, at=(700.0, 0.0), **away)
        assert 1 in watch.fights.attacks
    watch(row, at=(700.0, 0.0), **away)
    watch(row, at=(700.0, 0.0), **away)
    assert 1 not in watch.fights.attacks


def test_a_beam_windup_entering_the_picture_keeps_its_own_clock():
    watch = Watch()
    watch.hide()
    watch(unit(at=(450.0, 0.0), pose="HadesBattleCastBeam_Start", ago=0.78, hpFrac=0.4))

    # live142: reacquiring Hades in mid-charge did not give the beam the short
    # wind-up of his strike out of hiding.
    attack = watch.fights.attacks[1]
    assert watch.now - watch.fights._back < STEP * 2
    assert attack.launch - watch.now == pytest.approx(1.2 - 0.78)


# Demeter's Chill (handoff 396): he takes up to 1.2 times as long for everything.
SPIN, CAST_POSE, ARC_POSE = "HadesSpinPreview", "HadesBattleAttackRange_StartHold", "HadesBattleAttackArcOne_Start"
SWORD = True, True, True  # a boon of hers, on the sword, and he has just swung


def blow(watch, pose, wait, chill, **more):
    """One wind-up of that length from its first look to the launch; the launch as reckoned at that first look."""
    began, first = watch.now + 0.05, None
    while watch.now + STEP < began + wait:
        watch(unit(pose=pose, ago=watch.now + STEP - began, **more), chill=chill)
        first = first or watch.fights.attacks[1].launch - began
    watch(unit(firedAgo=watch.now + STEP - began - wait, **more), chill=chill)
    return first


@pytest.mark.parametrize("pose, usual", [(SPIN, 0.6), (CAST_POSE, 0.5), (ARC_POSE, 0.65),
                                         ("HadesBattleBidentFlurry_Start", 0.35)])
@pytest.mark.parametrize("pace, taken", [(1.13, 1.13), (1.19, 1.19), (1.22, 1.2), (1.02, 1.0)])
def test_the_next_wind_up_is_timed_like_the_last_one(pose, usual, pace, taken):
    watch = Watch()
    assert blow(watch, CAST_POSE, 0.5 * pace, SWORD) == pytest.approx(0.5)
    for _ in range(20):
        watch(unit(), chill=SWORD)
    assert blow(watch, pose, usual * pace, SWORD) == pytest.approx(usual * taken)


def test_below_half_of_the_second_bar_both_paces_count():
    watch = Watch()
    blow(watch, ARC_POSE, 0.52 * 1.13, SWORD, hpFrac=0.4)
    for _ in range(20):
        watch(unit(hpFrac=0.4), chill=SWORD)
    assert blow(watch, SPIN, 0.48 * 1.13, SWORD, hpFrac=0.4) == pytest.approx(0.6 * 0.8 * 1.13)


@pytest.mark.parametrize("chill", [(False, False, True), (True, False, True)])
def test_without_her_boon_on_the_sword_the_next_wind_up_takes_the_usual_time(chill):
    watch = Watch()
    blow(watch, CAST_POSE, 0.57, chill)
    for _ in range(20):
        watch(unit(), chill=chill)
    assert blow(watch, SPIN, 0.68, chill) == pytest.approx(0.6)


@pytest.mark.parametrize("again", [False, True])
def test_the_cold_wears_off_without_blows(again):
    watch = Watch()
    blow(watch, CAST_POSE, 0.57, SWORD)
    for _ in range(85):
        watch(unit(), chill=(True, True, False))
    if again:  # the first blow after that builds it up anew
        watch(unit(), chill=SWORD)
    assert blow(watch, SPIN, 0.68, (True, True, False)) == pytest.approx(0.6)


def test_an_old_reading_is_none_however_often_he_swings():
    watch = Watch()
    blow(watch, CAST_POSE, 0.57, SWORD)
    for _ in range(85):
        watch(unit(), chill=SWORD)  # they may miss, or fall while nothing can hurt him
    assert blow(watch, SPIN, 0.68, SWORD) == pytest.approx(0.6)


def test_the_first_swing_after_a_pause_keeps_a_fresh_reading():
    watch = Watch()
    blow(watch, CAST_POSE, 0.57, (True, True, False))
    watch(unit(), chill=SWORD)
    for _ in range(20):
        watch(unit(), chill=(True, True, False))
    assert blow(watch, SPIN, 0.68, SWORD) == pytest.approx(0.6 * 1.14)


@pytest.mark.parametrize("boon", [True, False])
def test_a_look_between_pose_and_launch_loses_neither(boon):
    watch, chill = Watch(), (boon, boon, boon)
    watch.now, began = 1.0, 1.05
    for t in (1.1, 1.2, 1.3, 1.4, 1.5):
        watch(unit(pose=CAST_POSE, ago=t - began), chill=chill)
    watch.now = 1.62 - STEP
    watch(unit(), chill=chill)  # live144, 4995.37: the pose is over, no launch listed yet
    watch(unit(firedAgo=watch.now + STEP - 1.62), chill=chill)
    attack = watch.fights.attacks[1]
    assert attack.launch == pytest.approx(1.62 if boon else began + 0.5)
    assert watch.fights._slow == pytest.approx(1.14 if boon else 1.0)


def test_beams_whose_launch_is_seen_later_give_his_pace_too():
    watch = Watch()
    watch.now, began = 1.0, 1.05
    for _ in range(19):
        watch(unit(pose="HadesBattleCastBeam_Start", ago=watch.now + STEP - began), chill=SWORD)
    while watch.now < began + 2.1:
        watch(unit(), chill=SWORD)
    watch(unit(firedAgo=watch.now + STEP - began - 2.25), chill=SWORD)
    attack = watch.fights.attacks[1]
    assert not attack.reckoned and attack.slow == pytest.approx(1.125)


@pytest.mark.parametrize("wait, launched", [(1.21, True), (1.02, False)])
def test_beams_taken_for_slowed_that_left_sooner_are_corrected_and_puddles_are_not(wait, launched):
    """The Chill wore off, and the launch is listed only after the reckoned one (second review of 396)."""
    watch, hurt = Watch(), {"hpFrac": 0.4}
    watch.fights._second = True
    blow(watch, CAST_POSE, 0.4 * 1.13, SWORD, **hurt)
    for _ in range(20):
        watch(unit(**hurt), chill=SWORD)
    began = watch.now + 0.05
    while watch.now + STEP < began + 1.0:
        watch(unit(pose="HadesBattleCastBeam_Start", ago=watch.now + STEP - began, **hurt), chill=SWORD)
    reckoned = watch.fights.attacks[1].launch
    assert reckoned - began == pytest.approx(1.2 * 1.13)
    while watch.now < reckoned:
        watch(unit(**hurt), chill=SWORD)
    watch(unit(firedAgo=watch.now + STEP - began - wait, **hurt), chill=SWORD)
    attack = watch.fights.attacks[1]
    assert attack.launch == pytest.approx(began + wait if launched else reckoned)
    assert attack.reckoned is not launched and (attack.slow == 1.0) is launched


def test_a_launch_seen_a_look_late_shows_where_he_struck():
    """He turned between the last look at his pose and the launch."""
    watch = Watch()
    watch.now, began = 1.0, 1.05
    for t in (1.1, 1.2, 1.3, 1.4, 1.5):
        watch(unit(pose=CAST_POSE, ago=t - began, angle=90.0), chill=SWORD)
    watch.now = 1.62 - STEP
    watch(unit(angle=90.0), chill=SWORD)
    watch(unit(firedAgo=watch.now + STEP - 1.62, angle=0.0), chill=SWORD)
    attack = watch.fights.attacks[1]
    assert attack.launch == pytest.approx(1.62) and attack.axis == pytest.approx(0.0)


def test_a_blow_begun_with_his_bar_at_half_gives_no_pace():
    watch = Watch()
    watch.fights._second = True
    blow(watch, CAST_POSE, 0.489, SWORD, hpFrac=0.5)
    assert watch.fights._slow == 1.0


def test_a_blow_begun_just_above_half_of_his_bar_is_not_read_as_slowed():
    watch = Watch()
    watch(unit(hpFrac=0.02), chill=SWORD)
    for _ in range(5):
        watch(unit(hpFrac=1.0), chill=SWORD)  # his second bar
    blow(watch, CAST_POSE, 0.5, SWORD, hpFrac=0.49)
    assert watch.fights._slow == 1.0


def test_the_short_wait_of_a_chained_thrust_gives_no_pace():
    watch = Watch()
    watch(unit(), chill=SWORD)
    watch.fights._combo_at = watch.now
    blow(watch, "HadesBattleBidentFlurry_Start", 0.12, SWORD)
    assert watch.fights._slow == 1.0


def test_a_swing_far_from_him_keeps_no_cold_up():
    watch = Watch()
    blow(watch, CAST_POSE, 0.57, SWORD)
    for _ in range(85):
        watch(unit(at=(600.0, 0.0)), chill=SWORD)
    assert blow(watch, SPIN, 0.68, SWORD, at=(600.0, 0.0)) == pytest.approx(0.6)


@pytest.mark.parametrize("boon", [True, False])
def test_a_wind_up_still_drawn_when_the_blow_was_due_is_a_slowed_one(boon):
    watch, chill = Watch(), (boon, False, False)
    for ago in (0.45, 0.54):
        watch(unit(pose=CAST_POSE, ago=ago), chill=chill)
        watch.now += 0.09 - STEP
    began = watch.now + STEP - 0.09 - 0.54
    assert watch.fights.attacks[1].launch - began == pytest.approx(0.5 * 1.13 if boon else 0.5, abs=0.02)


def test_taken_for_slowed_a_launch_at_the_usual_time_is_still_seen():
    watch = Watch()
    blow(watch, CAST_POSE, 0.6, SWORD)
    for _ in range(20):
        watch(unit(), chill=SWORD)
    assert blow(watch, SPIN, 0.6, SWORD) == pytest.approx(0.72)
    attack = watch.fights.attacks[1]
    assert attack.fired and attack.launch == pytest.approx(watch.now - 0.05, abs=0.051) and attack.slow == 1


def test_slowed_beams_burn_longer():
    watch = Watch()
    blow(watch, "HadesBattleCastBeam_Start", 1.36, SWORD, hpFrac=0.4)
    launch = watch.fights.attacks[1].launch
    while watch.now + STEP < launch + 3.4:  # live144: a hit 3.38 s after it, with a wind-up of 1.36 s
        watch(unit(hpFrac=0.4, firedAgo=watch.now + STEP - launch), chill=SWORD)
        assert 1 in watch.fights.attacks


@pytest.mark.parametrize("boon, chilling", [("DemeterWeaponTrait", True), ("DemeterShoutTrait", False),
                                             ("ZeusWeaponTrait", None)])
def test_the_policy_reads_her_boons_from_the_tray(boon, chilling):
    policy = HeuristicPolicy()
    act(policy, unit(), hero={"traits": [{"name": boon}]})
    assert (policy._styx._chills, policy._styx._chilling_blows) == (chilling is not None, bool(chilling))
