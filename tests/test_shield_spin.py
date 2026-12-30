"""The spin that follows an elite shield Shade's punch (handoff 258)."""
import math

import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _RangedZone, _ShieldSpinZone


@pytest.fixture(autouse=True)
def open_floor(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _name: None)


def shade(clock, *, ident=1, x=500, y=0, angle=180, name="ShadeShieldUnitElite", stop=270):
    moved = min(stop, max(0, clock - 0.55) * 1080)
    row = {"id": ident, "name": name, "x": x + moved * math.cos(math.radians(angle)),
           "y": y - moved * math.sin(math.radians(angle)), "angle": angle, "hpFrac": 1.0, "los": True}
    if 0 <= clock < 0.55 or 0.76 <= clock < 0.81:
        row["windup"] = {"name": "ShadeShield_AttackCharge",
                         "ago": round(clock if clock < 0.55 else clock - 0.76, 2)}
    if clock >= 0.55:
        row["firedAgo"] = round(clock - (0.81 if clock >= 0.81 else 0.55), 2)
    return row


def act(policy, *enemies, at=(0, 0), view=0, frames=2, traps=(), ammo=None):
    return tuple(map(int, policy.act({
        "room": {"name": "C_Combat08", "depth": 28, "combat": True},
        "hud": {} if ammo is None else {"castAmmo": ammo}, "enemies": list(enemies), "traps": list(traps),
        "doors": [{"id": 1, "x": 0, "y": 0}],
        "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 100}, "elapsed_frames": frames,
        "view": {"x": view, "y": 0, "halfWidth": 1000, "halfHeight": 600}})))


def test_waits_at_the_edge_and_goes_back_after_the_second_blow():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(6):
        act(policy, shade(tick / 10))
    for clock in (0.6, 0.7, 0.8, 0.9, 1.0):
        move, button, _ = act(policy, shade(clock), at=(-195, 0))
        assert button != DASH
        assert not move or combat_direction(move - 1)[0] <= 0
    move, _, _ = act(policy, shade(1.1), at=(-195, 0))
    assert move and combat_direction(move - 1)[0] > 0


def test_two_chains_keep_their_own_centres_and_clocks():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(10):
        clock = tick / 10
        act(policy, shade(clock), shade(clock - 0.2, ident=2, x=-500, angle=0))
    first, second = (policy._shield_spins[i] for i in (1, 2))
    assert first.spin is not None and second.spin is None
    assert second.punch - first.punch == pytest.approx(0.2)
    assert first.place[0] > 0 > second.place[0]


def test_only_the_punch_he_saw_is_used_when_the_shade_leaves_the_picture():
    def run(off_screen):
        policy = HeuristicPolicy(infer_stalls=False)
        for tick in range(7):
            act(policy, shade(tick / 10))
        rows = [shade(0.7, x=1850, angle=45)] if off_screen else []
        action = act(policy, *rows, view=-800)
        chain = policy._shield_spins[1]
        return action, chain.place, chain.axis, chain.spin
    assert run(True) == run(False)


def test_a_drawn_windup_broken_off_has_no_spin():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, shade(0.35))
    row = shade(0.45)
    del row["windup"]
    act(policy, row)
    assert not policy._shield_spins


def test_a_plain_shield_shade_has_no_spin():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(11):
        act(policy, shade(tick / 10, name="ShadeShieldUnit"))
        assert not policy._shield_spins


def test_a_wall_that_stops_the_lunge_moves_the_predicted_spin_back():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(8):
        act(policy, shade(tick / 10, stop=42))
    chain = policy._shield_spins[1]
    assert chain.stopped
    assert chain.place == pytest.approx((458, 0))
    for clock in (0.8, 0.9):
        move, _, _ = act(policy, shade(clock, stop=42), at=(0, 0))
        assert policy._shield_spins[1].stopped
        assert not move or combat_direction(move - 1)[0] <= 0


def test_slow_decisions_keep_the_dash_for_the_blows():
    policy = HeuristicPolicy(infer_stalls=False)
    buttons = []
    for clock in (0.01, 0.16, 0.31, 0.46, 0.61, 0.76, 0.91):
        _, button, _ = act(policy, shade(clock), at=(70, 0), frames=3)
        buttons.append(button)
    assert buttons[4] == IDLE and buttons[5] == DASH


def test_a_short_pose_first_seen_late_does_not_start_a_second_chain():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, shade(0.76, x=800), view=-1500)
    act(policy, shade(0.79, x=800))
    assert policy._shield_spins[1].late
    act(policy, shade(0.89, x=800))
    assert not policy._shield_spins


def test_the_spin_pose_uses_a_recent_visible_punch_when_its_windup_was_missed():
    # There was no decision during the punch pose (live140, C_MiniBoss02).
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, shade(0.69), at=(200, 0))
    _, button, _ = act(policy, shade(0.79), at=(200, 0))
    chain = policy._shield_spins[1]
    assert chain.punch == pytest.approx(policy._game_now - 0.24)
    assert button == DASH
    act(policy, shade(0.89), at=(200, 0))
    assert policy._shield_spins[1].spin is not None


def test_a_pose_that_lasts_was_a_punch_after_another_attack():
    """Reviews: a wrong guess must not hide the real punch and its spin."""
    policy = HeuristicPolicy(infer_stalls=False)

    def look(clock):
        # An unrelated launch at 0, a punch wound up from 0.21, launched at 0.76.
        row = dict(shade(0.0))
        launched = clock >= 0.76
        row["firedAgo"] = clock - 0.76 if launched else clock
        if clock >= 0.21 and not launched:
            row["windup"] = {"name": "ShadeShield_AttackCharge", "ago": clock - 0.21}
        else:
            row.pop("windup", None)
        return row

    for clock in (0.05, 0.15, 0.25):
        act(policy, look(clock), at=(200, 0))
    assert policy._shield_spins[1].guessed
    for clock in (0.35, 0.45, 0.55, 0.65, 0.75):
        act(policy, look(clock), at=(200, 0))
        assert policy._shield_spins[1].punch is None and 1 not in policy._shield_rests
    act(policy, look(0.85), at=(200, 0))
    chain = policy._shield_spins[1]
    assert not chain.guessed and chain.punch == pytest.approx(policy._game_now - 0.09)


def test_the_short_pose_without_a_visible_launch_remains_tentative():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, shade(0.69), at=(200, 0), view=-1500)
    _, button, _ = act(policy, shade(0.79), at=(200, 0))
    assert policy._shield_spins[1].punch is None
    assert button != DASH


def test_an_earlier_ballista_bolt_keeps_its_escape():
    policy = HeuristicPolicy(infer_stalls=False)
    for clock in (0.01, 0.16, 0.31, 0.46, 0.61):
        act(policy, shade(clock, x=900), at=(400, 10), frames=3)
    trap = {"id": 7, "name": "ArcherTrap", "x": 400.0, "y": 410.0, "angle": 90.0,
            "windup": {"kind": "pose", "name": "ArcherTrapPreAttack", "ago": 0.3}}
    move, _, _ = act(policy, shade(0.76, x=900), at=(400, 10), frames=3, traps=(trap,))
    assert policy.escape_reason and policy.escape_reason[0] == "ballista"
    assert abs(combat_direction(move - 1)[0]) > 0.5


def bare(clock, **fields):
    """The one observation between the end of the pose and the first sight of the launch."""
    row = shade(clock, **fields)
    row.pop("windup", None)
    row.pop("firedAgo", None)
    return row


def test_one_observation_without_pose_or_launch_does_not_end_the_chain():
    policy = HeuristicPolicy(infer_stalls=False)  # live114 5836.20, two blows
    for tick in range(5):
        act(policy, shade(tick / 10))
    act(policy, bare(0.54))
    act(policy, shade(0.6))
    assert policy._game_now - policy._shield_spins[1].punch == pytest.approx(0.05)


def test_a_pose_that_only_ends_is_forgotten():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(6):
        act(policy, shade(tick / 10))
    for _ in range(4):
        act(policy, bare(0.5))
    assert not policy._shield_spins


def test_the_punch_of_a_pose_held_longer_is_not_taken_for_the_spin():
    policy = HeuristicPolicy(infer_stalls=False)  # live115 5452.95
    for tick in range(10):
        row = shade(0)
        row["windup"]["ago"] = tick / 10
        act(policy, row)
    act(policy, shade(0.58))
    chain = policy._shield_spins[1]
    assert chain.spin is None
    assert policy._game_now - chain.punch == pytest.approx(0.03)


def test_another_attack_after_a_broken_off_punch_is_not_the_punch():
    policy = HeuristicPolicy(infer_stalls=False)
    for clock in (0.1, 0.25, 0.4):
        act(policy, shade(clock), frames=3)
    row = bare(0.45)
    row["firedAgo"] = 0.1  # 0.45 s after the wind-up began: a slam whose pose he missed
    act(policy, row, frames=3)
    assert not policy._shield_spins


def test_a_drawn_shot_during_a_spin_is_dodged_too(monkeypatch):
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(6):
        act(policy, shade(tick / 10), at=(-60, 0))
    lane = _RangedZone((-60, 500), 20)  # beside him: the spin comes first
    monkeypatch.setattr(policy, "_shot_threats", lambda obs, position: ([lane], True, False))
    for clock in (0.6, 0.7, 0.8):  # raised TypeError before
        act(policy, shade(clock), at=(-60, 0))
    assert policy._shield_spins


def test_he_walks_out_of_the_punch_and_keeps_the_dash_for_the_spin():
    policy = HeuristicPolicy(infer_stalls=False)
    x, dashes = 0.0, []
    for tick in range(10):
        clock = tick / 10
        move, button, _ = act(policy, shade(clock, x=140), at=(x, 0))
        if button == DASH:
            dashes.append(clock)
        elif move and button == IDLE:
            x += 54 * combat_direction(move - 1)[0]
    assert not any(clock < 0.7 for clock in dashes)
    assert x < -200


@pytest.mark.parametrize("offset", range(10))
def test_with_a_wall_in_the_way_out_he_dashes_through_the_blow(monkeypatch, offset):
    # live114 26691: near the edge, so that he counts on a walk the wall stops. Whenever his
    # decisions fall, one dash covers a blow: both of them if it can, else the first.
    grid = planner.RoomGrid({"anchors": {"1": (0, 0)}, "gap_polygons": [], "blocking_polygons": [
        {"vertices": [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]}  # a pocket open towards the Shade
        for x, y, w, h in ((-460, -400, 160, 800), (-300, -400, 220, 310), (-300, 90, 220, 310))]})
    monkeypatch.setattr(planner, "load", lambda _name: grid)
    policy, dash = HeuristicPolicy(infer_stalls=False), None
    for tick in range(9):
        clock = tick / 10 + offset / 100
        _, button, _ = act(policy, shade(clock, x=400), at=(-240, 0) if clock > 0.55 else (0, 0))
        if button == DASH and dash is None:
            dash = clock
    covered = [0.055 <= blow - dash <= 0.235 for blow in (0.91, 1.01)]
    assert covered[0] and (covered[1] or offset not in (0, 1, 2, 3, 9))


@pytest.mark.parametrize("left, covered", [(0.05, False), (0.07, True), (0.22, True), (0.25, False)])
def test_a_dash_covers_only_the_blows_that_fall_in_it(left, covered):
    # Of 19 blows 0.24 to 0.28 s after a dash was ordered 12 hit (handoff 361).
    zone = _ShieldSpinZone((0, 0), 410, left=left)
    assert zone.protected is covered
    assert (zone.landing_clearance((10, 0), (20, 0)) >= 1) is covered


@pytest.mark.parametrize("x, name, away", [
    (460, "ShadeShieldUnitElite", True), (540, "ShadeShieldUnitElite", True), (600, "ShadeShieldUnitElite", False),
    (460, "ShadeShieldUnit", False)])
def test_he_does_not_turn_back_into_an_elite_punch_that_still_reaches_him(x, name, away):
    # Elites hit him with 18 of 40 punches from 420 to 500 away, ordinary ones with 0 of 11 (handoff 361).
    policy = HeuristicPolicy(infer_stalls=False)
    for clock in (0.0, 0.1, 0.2):
        move, button, _ = act(policy, shade(clock, x=x, name=name))
        assert button == IDLE and move and (combat_direction(move - 1)[0] < 0) is away


def test_a_punch_drawn_far_off_does_not_drive_him_into_a_spin_close_by():
    def run(*other):
        policy = HeuristicPolicy(infer_stalls=False)
        return [act(policy, shade(tick / 10 + 0.04, x=300), *(row(tick / 10 + 0.04) for row in other))[:2]
                for tick in range(5, 9)]

    def far(clock):
        return shade(max(0.0, clock - 0.45), ident=2, x=-480, angle=0)
    assert DASH in [button for _, button in run(far)]


def test_a_punch_drawn_far_off_does_not_take_the_dash_from_a_swing_close_by():
    def dashes(*far):
        policy, sent = HeuristicPolicy(infer_stalls=False), []
        for tick in range(9):
            clock = tick / 10
            sword = {"id": 5, "name": "ShadeSwordUnit", "x": 200.0, "y": 0.0, "angle": 180.0, "hpFrac": 0.9, "los": True}
            sword |= ({"windup": {"name": "ShadeSword_PreAttack", "ago": clock}} if clock < 0.52
                      else {"firedAgo": round(clock - (0.87 if clock >= 0.87 else 0.52), 2)})
            sent.append(act(policy, sword, *(shade(max(0.0, clock - 0.05), ident=9, x=x, angle=0) for x in far))[1])
        return sent.index(DASH) if DASH in sent else None
    assert dashes() is not None and dashes(-480) == dashes()


def test_a_spin_far_off_does_not_turn_him_back_into_a_punch():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(4, 10):
        clock = tick / 10
        move, *_ = act(policy, shade(clock, x=1000, angle=0), shade(max(0.0, clock - 0.5), ident=2, x=450))
    assert move and combat_direction(move - 1)[0] < 0


def test_a_step_that_takes_him_out_in_time_is_not_replaced_by_the_dash():
    policy = HeuristicPolicy(infer_stalls=False)
    for clock in (0.0, 0.1, 0.2, 0.3, 0.4, 0.5):
        act(policy, shade(clock))
    for clock in (0.6, 0.7):
        act(policy, shade(clock), at=(-195, 0))
    move, button, _ = act(policy, shade(0.8), at=(-165, 0))  # 15 units inside, 0.11 s before the blow
    assert button == IDLE and combat_direction(move - 1)[0] < 0


def test_he_backs_off_from_a_shade_that_winds_up_out_of_reach():
    policy = HeuristicPolicy(infer_stalls=False)  # live114 26675
    for clock in (0.0, 0.1):
        move, button, _ = act(policy, shade(clock, x=300), ammo=3)
        assert button == IDLE and combat_direction(move - 1)[0] < 0


def test_a_swing_that_is_ready_still_lands_early_in_the_pose():
    policy = HeuristicPolicy(infer_stalls=False)
    assert act(policy, shade(0.05, x=150))[1] == ATTACK
    late = HeuristicPolicy(infer_stalls=False)
    act(late, shade(0.1, x=150))
    late._attack_cooldown = 0
    assert act(late, shade(0.3, x=150))[1] != ATTACK


def test_a_punch_he_cannot_walk_out_of_gets_the_dash():
    policy = HeuristicPolicy(infer_stalls=False)
    for clock in (0.2, 0.3, 0.4):
        act(policy, shade(clock, x=120))
    assert act(policy, shade(0.5, x=120))[1] == DASH
    far = HeuristicPolicy(infer_stalls=False)
    for clock in (0.2, 0.3, 0.4):
        act(far, shade(clock, x=350))
    assert act(far, shade(0.5, x=350))[1] != DASH


def test_a_pose_left_over_from_the_attack_starts_no_new_chain():
    policy = HeuristicPolicy(infer_stalls=False)  # live115 5452.35
    for tick in range(11):
        act(policy, shade(tick / 10))
    row = bare(1.2)
    row["windup"] = {"name": "ShadeShield_AttackCharge", "ago": 0.5}
    act(policy, row)
    act(policy, row)
    assert not policy._shield_spins
    for _ in range(20):
        act(policy, bare(1.2))
    act(policy, shade(0.0))
    assert policy._shield_spins


def slowed(clock, slow, **kwargs):
    """The same Shade under Chill: all of it takes `slow` times as long."""
    row = shade(clock / slow, **kwargs)
    if "windup" in row:
        row["windup"]["ago"] = round(row["windup"]["ago"] * slow, 2)
    if "firedAgo" in row:
        row["firedAgo"] = round(row["firedAgo"] * slow, 2)
    return row


@pytest.mark.parametrize("step", [0.1, 0.15])
@pytest.mark.parametrize("slow", [1.0, 1.25, 1.45])
@pytest.mark.parametrize("start", [(-20.0, 0.0), (100.0, 90.0), (0.0, -150.0)])
def test_a_slowed_shades_spin_is_dodged_when_it_comes(slow, step, start):
    """Live120: the wind-up took 0.81 s and the blows came 0.53 and 0.68 s after the punch."""
    policy, (x, y), dashed, dash, move, hits, tick = HeuristicPolicy(infer_stalls=False), start, -9.0, 0, 0, 0, 0.01
    blows = [(0.81 + strike) * slow for strike in (0.10, 0.20)]
    for k in range(round((1.1 * slow + 0.1) / tick)):
        clock = k * tick
        if k % round(step / tick) == 0:
            move, button, _ = act(policy, slowed(clock, slow, x=300), at=(x, y), frames=round(step / 0.05))
            if button == DASH and clock - dashed > 0.8:
                dashed, dash = clock, move
        since = clock - dashed
        way, speed = (dash, 1450.0) if 0.05 <= since < 0.25 else (move, 540.0)
        if way:
            dx, dy = combat_direction(way - 1)
            x, y = x + dx * speed * tick, y + dy * speed * tick
        for blow in blows:
            if abs(clock - blow) < tick / 2 and not 0.05 <= since <= 0.29:
                centre = slowed(blow, slow, x=300)
                hits += math.hypot((x - centre["x"]) / 385, (y - centre["y"]) / 245) < 1
    assert not hits


def test_a_long_pose_without_a_slow_spin_keeps_the_usual_blows():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(8):
        act(policy, slowed(tick / 10, 1.45))
    act(policy, slowed(0.8, 1.45) | {"firedAgo": 0.0})
    assert policy._shield_spins[1].slow > 1.3
    row = shade(0.9)
    act(policy, row | {"firedAgo": 0.04}, frames=5)
    assert policy._shield_spins[1].slow == 1.0


def chain_after(decisions, traits=()):
    """The policy after decisions at (clock, row) of one Shade, the clocks at the bridge's 0.05 s frames."""
    policy, before = HeuristicPolicy(infer_stalls=False), None
    for clock, row in decisions:
        policy.act({
            "room": {"name": "C_Combat08", "depth": 28, "combat": True}, "hud": {},
            "enemies": [row], "traps": [], "doors": [{"id": 1, "x": 0, "y": 0}],
            "hero": {"x": 0, "y": 0, "angle": 0, "hp": 100, "traits": [{"name": name} for name in traits]},
            "elapsed_frames": 2 if before is None else round((clock - before) / 0.05),
            "view": {"x": 0, "y": 0, "halfWidth": 1000, "halfHeight": 600}})
        before = clock
    return policy


def chilled_after_the_punch(clock, launch=0.95):
    """An ordinary wind-up, but the spin is launched `launch` after the wind-up began, not 0.81."""
    row = shade(min(clock, 0.75))
    if clock >= 0.55:
        row["firedAgo"] = round(clock - (launch if clock >= launch else 0.55), 2)
    return row


def test_a_spin_slowed_since_the_punch_is_still_seen():
    clocks = [0.0, 0.15, 0.3, 0.45, 0.6, 0.75, 0.9, 1.05]  # seen when both blows of an ordinary one would be over
    policy = chain_after([(c, chilled_after_the_punch(c)) for c in clocks])
    chain = policy._shield_spins[1]
    assert chain.spin - chain.punch == pytest.approx(0.40, abs=0.02)
    assert chain.slow == pytest.approx(0.40 / 0.26, abs=0.08)
    policy = chain_after([(c, chilled_after_the_punch(c)) for c in [*clocks, 1.2, 1.35]])
    assert not policy._shield_spins  # over after its second blow


def test_a_launch_too_late_for_the_spin_is_another_lunge():
    clocks = [k / 10 for k in range(11)]
    policy = chain_after([(c, chilled_after_the_punch(c, launch=0.99)) for c in clocks])  # live116 3646.27
    assert not policy._shield_spins or policy._shield_spins[1].spin is None


def test_with_chill_a_late_launch_after_a_gap_is_the_punch():
    decisions = [(c, slowed(c, 1.5)) for c in (0.0, 0.25, 0.55, 0.85)]
    chain = chain_after(decisions, ["DemeterWeaponTrait"])._shield_spins[1]
    assert chain.spin is None and chain.slow == pytest.approx(1.5, abs=0.05)
    chain = chain_after(decisions)._shield_spins[1]
    assert chain.spin is not None and chain.slow == 1.0  # nothing of his slows it: the punch was missed


def test_a_slowed_lunge_and_both_blows_are_expected_later():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(10):  # the punch at 0.825, 0.075 s ago
        act(policy, slowed(tick / 10, 1.5))
    chain, now = policy._shield_spins[1], policy._game_now
    targets = [(500, 0, 0, slowed(0.9, 1.5))]
    zones = policy._shield_spin_zones(targets, (0, 0))[0]
    assert [zone.left + now - chain.punch for zone in zones] == pytest.approx([0.39 + 0.15, 0.39 + 0.30], abs=0.02)
    assert zones[0].origin[0] == pytest.approx(500 - 270, abs=8)
