"""Dashing through a Longspear Shade's leap and thrust, crossing its follow-ups (handoff 221), through policy.act."""
import math

import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _Spear

LEAP, THRUST = "ShadeSpear_LeapPreAttack", "ShadeSpear_PreAttack"
BESIDE = {"id": 9, "name": "ShadeShieldUnit", "x": 120, "y": 0, "los": True, "angle": 180}


@pytest.fixture(autouse=True)
def no_map(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)


def spear_in(policy, *enemies, **more):
    """One decision; what he now remembers of Shade 1."""
    act(policy, *enemies, **more)
    return policy._spears.get(1)


def shade(x=350, y=0, pose=None, ago=0.0, *, elite=False, angle=None):
    row = {"id": 1, "name": "ShadeSpearUnitElite" if elite else "ShadeSpearUnit", "x": x, "y": y, "los": True,
           "angle": math.degrees(math.atan2(y, -x)) % 360 if angle is None else angle}
    if pose:
        row["windup"] = {"kind": "pose", "name": pose, "ago": ago}
    return row


def act(policy, *enemies, hero=(0.0, 0.0), frames=2):
    move, button, _ = policy.act({
        "hero": {"x": hero[0], "y": hero[1], "angle": 0, "hp": 60, "weapon": "SwordWeapon", "castAmmo": 0, "traits": []},
        "enemies": [*enemies, BESIDE], "room": {"name": "C_Combat05", "depth": 30, "combat": True}, "elapsed_frames": frames})
    return int(move), int(button)


def drawn(policy, pose, seconds, **at):
    """The pose from its first frame on, a decision every 0.1 s, then nothing drawn: his actions."""
    frames = [shade(pose=pose, ago=0.1 * i, **at) for i in range(round(seconds * 10))]
    return [act(policy, row) for row in [*frames, *[shade(**at)] * 4]]


def dashes(actions):
    return [index for index, (_, button) in enumerate(actions) if button == DASH]


def test_he_dashes_through_a_thrust_as_it_hits():
    # It hits 0.55 s after the first frame; a dash protects from 0.05 to 0.29 s after its decision.
    actions = drawn(HeuristicPolicy(infer_stalls=False), THRUST, 0.5)
    first = dashes(actions)[0]
    assert 0.05 <= 0.55 - 0.1 * first <= 0.29
    assert actions[first][0] in (3, 7)  # across its line


def test_he_dashes_through_the_blast_of_a_leap():
    actions = drawn(HeuristicPolicy(infer_stalls=False), LEAP, 0.55)
    first = dashes(actions)[0]
    assert 0.05 <= 0.855 - 0.1 * first <= 0.29


def test_he_fights_on_until_shortly_before_the_hit():
    actions = drawn(HeuristicPolicy(infer_stalls=False), LEAP, 0.55)
    assert ATTACK in [button for _, button in actions[:4]]
    assert ATTACK not in [button for _, button in actions[5:dashes(actions)[0]]]


def test_a_leap_elsewhere_is_left_alone():
    """It flies along the facing it is drawn with, past him."""
    actions = drawn(HeuristicPolicy(infer_stalls=False), LEAP, 0.55, x=350, y=-300, angle=90)
    assert not dashes(actions)


def test_a_held_thrust_comes_at_its_second_moment():
    policy = HeuristicPolicy(infer_stalls=False)
    for index in range(7):
        act(policy, shade(pose=THRUST, ago=0.1 * index))
    spear = policy._spears[1]
    assert spear.hits - spear.start == pytest.approx(1.13, abs=1e-6)


def test_a_held_leap_hits_after_its_pose_ends():
    """While the pose is drawn the whole flight is still to come (handoff 379)."""
    policy = HeuristicPolicy(infer_stalls=False)
    for index in range(10):
        act(policy, shade(pose=LEAP, ago=0.1 * index))
    assert policy._spears[1].hits - policy._game_now == pytest.approx(0.855, abs=1e-6)
    for left in (0.255, 0.155, 0.055):  # its pose ended half-way between two looks, for all he knows
        act(policy, shade())
        assert policy._spears[1].hits - policy._game_now == pytest.approx(left, abs=1e-6)


def test_the_elites_follow_ups_are_walked_across_one_way():
    policy, hero, actions = HeuristicPolicy(infer_stalls=False), (0.0, 0.0), []
    policy._dash_wait, policy._dash_at = 99, math.inf  # no dash left
    for step in range(22):
        t = 0.1 * step
        # Poses from 0, 0.95 and 1.8 s, drawn 0.5, 0.3 and 0.15 s long, each aimed at where he is then.
        start = next((s for s, length in ((0.0, 0.5), (0.95, 0.3), (1.8, 0.15)) if s <= t < s + length), None)
        if start is None or t - start < 0.1:
            angle = math.degrees(math.atan2(-(hero[1] - 0), hero[0] - 350)) % 360
        row = shade(pose=None if start is None else THRUST, ago=0 if start is None else t - start, elite=True, angle=angle)
        move, button = act(policy, row, hero=hero)
        actions.append((move, button))
        policy._dash_at = math.inf
        if move and button == IDLE:
            ux, uy = combat_direction(move - 1)
            hero = hero[0] + 54 * ux, hero[1] + 54 * uy
    follow_ups = actions[10:20]
    assert all(move and button == IDLE for move, button in follow_ups)
    assert len({math.copysign(1, combat_direction(move - 1)[1]) for move, _ in follow_ups}) == 1


def test_a_broken_off_attack_and_a_felled_shade_are_forgotten():
    for after in ([shade()], []):
        policy = HeuristicPolicy(infer_stalls=False)
        for index in range(3):
            act(policy, shade(pose=THRUST, ago=0.1 * index))
        assert policy._spears
        act(policy, *after)
        assert not policy._spears


def test_out_of_view_only_what_he_saw_counts():
    """Neither its place, its pose nor whether it still has a row (hard rule 5)."""
    seen = []
    for hidden in ([shade(1500, 0, LEAP, 0.4, angle=90)], [shade(0, 1600)], []):
        policy = HeuristicPolicy(infer_stalls=False)
        actions = [act(policy, shade(800, 0, LEAP, 0.1 * index)) for index in range(3)]
        actions.append(act(policy, shade(1500, 0)))
        actions += [act(policy, *hidden) for _ in range(8)]
        seen.append(actions)
    assert seen[0] == seen[1] == seen[2]


def test_the_rule_is_for_elysium():
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act({"hero": {"x": 0, "y": 0, "angle": 0, "hp": 60, "weapon": "SwordWeapon", "castAmmo": 0, "traits": []},
                "enemies": [shade(pose=THRUST)], "room": {"name": "A_Combat05", "depth": 3, "combat": True},
                "elapsed_frames": 2})
    assert not policy._spears


def test_a_shade_he_walks_away_from_is_not_known_to_have_fallen():
    seen = []
    for row in ([shade(880, 0)], []):
        policy = HeuristicPolicy(infer_stalls=False)
        for index in range(4):
            act(policy, shade(880, pose=LEAP, ago=0.1 * index))
        seen.append([act(policy, *row, hero=(-300.0, 0.0)) for _ in range(4)])
        assert 1 in policy._spears and 1 not in policy._spear_view
    assert seen[0] == seen[1]


def test_a_shade_crossing_the_edge_by_itself_and_one_gone_are_the_same_to_him():
    """He stands still while it leaps up across the edge of the picture (hard rule 5)."""
    for place, kept in ((-430, True), (-250, False)):
        seen = []
        for row in ([shade(0, place - 300, THRUST, 0.1, angle=0)], [shade(0, place - 300)], []):
            policy = HeuristicPolicy(infer_stalls=False)
            for index in range(5):
                act(policy, shade(0, place, LEAP, 0.1 * index))
            seen.append([act(policy, *row)])
            assert (1 in policy._spears) == kept
            seen[-1] += [act(policy, *row) for _ in range(6)]
        assert seen[0] == seen[1] == seen[2] and bool(dashes(seen[0])) == kept


def test_a_thrust_he_cannot_time_is_left_to_the_general_reflex(monkeypatch):
    calls = []
    timed = HeuristicPolicy._spear_timed
    monkeypatch.setattr(HeuristicPolicy, "_spear_timed", lambda self, enemy: calls.append(timed(self, enemy)) or calls[-1])
    faceless = shade(250, pose=THRUST, ago=0.1)
    faceless["angle"] = None
    policy = HeuristicPolicy(infer_stalls=False)
    assert act(policy, faceless)[1] == DASH and calls and not any(calls)
    calls.clear()  # it walks into view half-way through
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, shade(0, -470, THRUST, 0.3))
    act(policy, shade(0, -440, THRUST, 0.4))
    assert calls and not any(calls) and not policy._spears


def test_with_no_safe_dash_he_walks_across(monkeypatch):
    monkeypatch.setattr(HeuristicPolicy, "_dash_clear", lambda *_: False)
    actions = drawn(HeuristicPolicy(infer_stalls=False), THRUST, 0.5)
    assert not dashes(actions) and {move for move, _ in actions[2:5]} <= {2, 3, 4, 6, 7, 8}


def test_a_hit_too_near_for_the_dash_does_not_hide_the_next():
    policy = HeuristicPolicy(infer_stalls=False)
    other = {**shade(-300, 100, THRUST, 0.5), "id": 2}
    assert act(policy, shade(pose=THRUST, ago=0.4), other)[1] == DASH


def test_an_elite_thrust_broken_off_is_not_its_first():
    policy = HeuristicPolicy(infer_stalls=False)
    for _ in range(13):
        act(policy, shade(elite=True))  # long in view
    for ago in (0.0, 0.1, 0.2, 0.3):
        act(policy, shade(pose=THRUST, ago=ago, elite=True))
    assert spear_in(policy, shade(elite=True)) is None
    for _ in range(4):
        act(policy, shade(elite=True))
    assert spear_in(policy, shade(pose=THRUST, ago=0.0, elite=True)).nth == 1


def test_an_elite_first_seen_at_its_second_thrust():
    policy = HeuristicPolicy(infer_stalls=False)
    for ago in (0.0, 0.1, 0.2):
        act(policy, shade(pose=THRUST, ago=ago, elite=True))
    spear = spear_in(policy, shade(elite=True))
    assert spear.nth == 2 and spear.hits - spear.start == pytest.approx(0.40, abs=1e-6)


def test_the_whole_ellipse_of_a_leap():
    """Measured half axes 350 and 210 with his body added, at every place it may blast."""
    policy = HeuristicPolicy(infer_stalls=False)
    for angle in range(0, 360, 15):
        act(policy, shade(0, 0, LEAP, 0.0, angle=angle), hero=(600.0, 0.0))
        spear, turn = policy._spears.pop(1), math.radians(angle)
        for flown in (300, 340, 380, 415):
            centre = flown * math.cos(turn), -flown * math.sin(turn)
            for side in range(0, 360, 20):
                rim = centre[0] + 360 * math.cos(math.radians(side)), centre[1] + 215 * math.sin(math.radians(side))
                assert policy._under_spear(spear, rim)


@pytest.mark.parametrize("before", [3, 7])
def test_the_dash_leaves_the_leap_by_the_nearer_side(before):
    policy = HeuristicPolicy(infer_stalls=False)
    for index in range(8):
        policy._previous_move = before
        move, button = act(policy, shade(0, 0, LEAP if index < 6 else None, 0.1 * index, angle=0), hero=(440.0, 150.0))
        if button == DASH:
            break
    assert button == DASH and combat_direction(move - 1)[1] > 0


def test_a_far_leap_is_walked_out_of_without_a_dash():
    policy, moves = HeuristicPolicy(infer_stalls=False), []
    policy._dash_wait, policy._dash_at = 99, math.inf
    for index in range(7):
        moves.append(act(policy, shade(650, 0, LEAP if index < 6 else None, 0.1 * index, angle=180))[0])
        policy._dash_at = math.inf
    assert moves[1] in (3, 7)  # later ones count as blocked: he stands still here


def test_a_room_without_a_name():
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act({"hero": {"x": 0, "y": 0, "angle": 0, "hp": 60, "weapon": "SwordWeapon", "castAmmo": 0, "traits": []},
                "enemies": [shade(pose=THRUST)], "room": {"depth": 30, "combat": True}, "elapsed_frames": 2})


def test_the_dash_keeps_across_an_arrow_and_out_of_a_burst():
    policy = HeuristicPolicy(infer_stalls=False)
    for index in range(4):
        spear = spear_in(policy, shade(pose=THRUST, ago=0.1 * index))
    scene = {"hero": {"x": 0, "y": 0}, "traps": [], "breakables": [], "room": {"name": "C_Combat05", "depth": 30}}
    assert policy._spear_dash(scene, (0.0, 0.0), 0, spear) in (3, 7)
    policy._bow_move, policy._bow_steps = 1, (0, (0.0, 0.0))  # crossing an arrow from the south, eastwards
    assert policy._spear_dash(scene, (0.0, 0.0), 0, spear) in (1, 2, 8)
    policy._bow_move, policy._bow_steps = 0, (0, None)
    for burst, away in (((0, -300), 7), ((0, 300), 3)):
        policy._elysium_splitter.bursts = [(burst, policy._game_now + 0.2)]
        assert policy._spear_dash(scene, (0.0, 0.0), 0, spear) == away


def test_a_long_step_over_the_end_of_a_second_thrust():
    policy = HeuristicPolicy(infer_stalls=False)
    for ago in (0.0, 0.1, 0.2):
        act(policy, shade(pose=THRUST, ago=ago, elite=True))
    policy.act({"hero": {"x": 0, "y": 0, "angle": 0, "hp": 60, "weapon": "SwordWeapon", "castAmmo": 0, "traits": []},
                "enemies": [shade(elite=True), BESIDE], "room": {"name": "C_Combat05", "depth": 30, "combat": True},
                "elapsed_frames": 5})
    assert policy._spears[1].nth == 2


def test_a_first_thrust_drawn_longer_than_a_second_and_broken_off():
    policy = HeuristicPolicy(infer_stalls=False)
    for ago in (0.05, 0.15, 0.25, 0.35):
        act(policy, shade(pose=THRUST, ago=ago, elite=True))
    assert spear_in(policy, shade(elite=True)) is None


@pytest.mark.parametrize("y", [-150, 150])
def test_he_walks_out_of_a_leap_by_the_near_side(y):
    policy = HeuristicPolicy(infer_stalls=False)
    policy._dash_wait, policy._dash_at = 99, math.inf
    for index in range(7):
        policy._previous_move = 3 if y < 0 else 7  # the long way
        move, _ = act(policy, shade(650, y, LEAP if index < 6 else None, 0.1 * index, angle=180))
        policy._dash_at = math.inf
    assert move and combat_direction(move - 1)[1] * y < 0


def test_the_dash_is_never_along_an_arrow_nor_into_a_burst_of_this_decision(monkeypatch):
    policy = HeuristicPolicy(infer_stalls=False)
    for index in range(4):
        spear = spear_in(policy, shade(pose=THRUST, ago=0.1 * index))
    scene = {"hero": {"x": 0, "y": 0}, "traps": [], "breakables": [],
             "room": {"name": "C_Combat05", "depth": 30, "combat": True}}
    policy._arrow_lines = [(0.0, -1.0)]
    assert policy._spear_dash(scene, (0.0, 0.0), 0, spear) in (1, 5, 2, 4, 6, 8)
    policy._arrow_lines = []
    splitter = policy._elysium_splitter
    for burst, away in (((0, -300), 7), ((0, 300), 3)):
        policy._splitter_orbs = None, []
        monkeypatch.setattr(splitter, "observe", lambda *_, burst=burst: setattr(
            splitter, "bursts", [(burst, policy._game_now + 0.2)]) or [])
        assert policy._spear_dash(scene, (0.0, 0.0), 0, spear) == away


# Handoff 378: the chain of a struck elite, the turn of a held pose, the first thrust's lane.

def thrust(policy, seconds, **at):
    """A thrust's pose drawn for so long, then its end."""
    for index in range(round(seconds * 10)):
        act(policy, shade(pose=THRUST, ago=0.1 * index, elite=True, **at))


def rest(policy, seconds, **at):
    for _ in range(round(seconds * 10)):
        act(policy, shade(elite=True, **at))


def first_of_three(policy):
    rest(policy, 1.3)  # long enough in view
    thrust(policy, 0.5)


def test_a_struck_elite_goes_on_with_its_chain():
    policy = HeuristicPolicy(infer_stalls=False)
    first_of_three(policy)
    rest(policy, 1.5)
    assert 1 not in policy._spears
    spear = spear_in(policy, shade(pose=THRUST, elite=True))
    assert spear.nth == 2 and spear.hits - spear.start == pytest.approx(0.40, abs=1e-6)
    thrust(policy, 0.3)
    rest(policy, 1.5)
    spear = spear_in(policy, shade(pose=THRUST, elite=True))
    assert spear.nth == 3 and spear.last and spear.hits - spear.start == pytest.approx(0.24, abs=1e-6)
    act(policy, shade(pose=THRUST, ago=0.1, elite=True))
    rest(policy, 1.2)
    assert spear_in(policy, shade(pose=THRUST, elite=True)).nth == 1


@pytest.mark.parametrize("between", [
    lambda policy: rest(policy, 4.5),
    lambda policy: (rest(policy, 1.0), act(policy, shade(pose=LEAP, elite=True)), rest(policy, 1.0)),
    lambda policy: (rest(policy, 1.0), act(policy, shade(1500, 0, elite=True)), rest(policy, 0.2)),
    lambda policy: (rest(policy, 1.0), act(policy), rest(policy, 0.2)),
], ids=["too long ago", "a leap", "out of view", "no row"])
def test_a_chain_he_did_not_follow_is_not_awaited(between):
    policy = HeuristicPolicy(infer_stalls=False)
    first_of_three(policy)
    between(policy)
    assert spear_in(policy, shade(pose=THRUST, elite=True)).nth == 1


def test_an_ordinary_shade_has_no_chain():
    policy = HeuristicPolicy(infer_stalls=False)
    drawn(policy, THRUST, 0.5)
    for _ in range(10):
        act(policy, shade())
    assert not policy._spear_next and spear_in(policy, shade(pose=THRUST)).nth == 1


def test_a_held_thrust_counts_from_its_turn():
    policy = HeuristicPolicy(infer_stalls=False)
    for index in range(7):
        act(policy, shade(pose=THRUST, ago=0.1 * index, angle=100))
    for index in range(7, 12):
        spear = spear_in(policy, shade(pose=THRUST, ago=0.1 * index, angle=180))
        # It turned between the looks at 0.6 and 0.7 s.
        assert spear.nth == 1 and spear.hits - policy._game_now == pytest.approx(0.65 + 0.55 - 0.1 * index, abs=1e-6)
    act(policy, shade(angle=180))
    assert policy._spears[1].hits - policy._game_now == pytest.approx(0.0, abs=0.051)


def test_a_thrust_held_for_long_is_not_always_about_to_come():
    policy = HeuristicPolicy(infer_stalls=False)
    actions = [act(policy, shade(pose=THRUST, ago=0.1 * index)) for index in range(40)]
    assert policy._spears[1].hits - policy._game_now > 0.45
    assert len([index for index in dashes(actions) if index > 13]) == 0


def test_a_first_thrust_past_him_is_left_alone():
    """It keeps the facing it is drawn with, also when he has left its lane."""
    assert not dashes(drawn(HeuristicPolicy(infer_stalls=False), THRUST, 0.5, angle=210))
    assert dashes(drawn(HeuristicPolicy(infer_stalls=False), THRUST, 0.5, angle=185))


@pytest.mark.parametrize("y", [-60, 60])
def test_without_a_dash_he_walks_out_by_the_near_side_and_stays_out(y):
    policy, hero = HeuristicPolicy(infer_stalls=False), (0.0, float(y))
    for index in range(6):
        policy._dash_wait, policy._dash_at = 99, math.inf
        move, button = act(policy, shade(pose=THRUST if index < 5 else None, ago=0.1 * index, angle=180), hero=hero)
        assert button != DASH
        if move and button == IDLE:
            ux, uy = combat_direction(move - 1)
            hero = hero[0] + 54 * ux, hero[1] + 54 * uy
        if index:
            assert hero[1] * y > 0 and abs(hero[1]) > 60
    assert abs(hero[1]) > 95


@pytest.mark.parametrize("left, held", [(0.4, False), (0.2, True)])
def test_he_does_not_step_back_into_a_thrust_about_to_go(left, held):
    policy = HeuristicPolicy(infer_stalls=False)
    for index in range(5):
        spear = spear_in(policy, shade(pose=THRUST, ago=0.1 * index, angle=180))
    policy._dash_wait, policy._dash_at = 99, math.inf
    policy.reflex_movement, spear.hits = False, policy._game_now + left
    scene = {"hero": {"x": 0, "y": 120}, "traps": [], "breakables": [], "room": {"name": "C_Combat05", "depth": 30}}
    towards = next(move for move in range(1, 33) if combat_direction(move - 1)[1] < -0.99)
    assert policy._dash_through_spears(scene, (0.0, 120.0), towards, IDLE)[0] == (0 if held else towards)
    policy.reflex_movement = True  # a dodge of something else
    assert policy._dash_through_spears(scene, (0.0, 120.0), towards, IDLE)[0] == towards
    policy.reflex_movement = False  # nor on the way across an arrow's line
    policy._arrow_lines, policy._bow_steps = [(1.0, 0.0)], (0, (0.0, 120.0))
    assert policy._dash_through_spears(scene, (0.0, 120.0), towards, IDLE)[0] == towards


def test_a_thrust_that_has_turned_does_not_turn_again():
    """Held beyond a whole pose after its turn it is due at any moment (review of 378)."""
    policy = HeuristicPolicy(infer_stalls=False)
    for index in range(7):
        act(policy, shade(pose=THRUST, ago=0.1 * index, angle=100))
    for index in range(7, 15):
        spear = spear_in(policy, shade(pose=THRUST, ago=0.1 * index, angle=180))
    assert spear.hits - policy._game_now == pytest.approx(0.1, abs=1e-6)


def test_a_turn_out_of_his_sight_may_be_as_old_as_his_last_look():
    policy = HeuristicPolicy(infer_stalls=False)
    for index in range(7):
        act(policy, shade(880, pose=THRUST, ago=0.1 * index, angle=100))
    for index in (7, 8):
        act(policy, shade(1500, 0, THRUST, 0.1 * index, angle=180))
    spear = spear_in(policy, shade(880, pose=THRUST, ago=0.9, angle=180))
    assert spear.nth == 1 and spear.hits - policy._game_now == pytest.approx(0.55 - 0.15, abs=1e-6)
    assert policy._game_now - spear.start == pytest.approx(0.3, abs=1e-6)


def test_without_a_dash_a_step_beside_the_lane_does_not_lead_back():
    """From the pose's start on, not only just before the hit."""
    policy, turned = HeuristicPolicy(infer_stalls=False), []
    for index in range(3):
        policy._dash_wait, policy._dash_at = 99, math.inf
        move, button = act(policy, shade(pose=THRUST, ago=0.1 * index, angle=180), hero=(0.0, 110.0))
        turned.append(move and combat_direction(move - 1)[1] > 0 and button == IDLE)
    assert all(turned)


# Handoff 379: the leap.

def test_he_fights_on_while_a_leap_is_held():
    policy = HeuristicPolicy(infer_stalls=False)
    actions = [act(policy, shade(pose=LEAP, ago=0.1 * index)) for index in range(20)]
    assert ATTACK in [button for _, button in actions[7:]] and not dashes(actions)
    after = [act(policy, shade()) for _ in range(4)]
    assert dashes(after) and 0.05 <= 0.255 - 0.1 * dashes(after)[0] <= 0.29


def test_a_held_leap_goes_where_it_has_turned_to():
    policy = HeuristicPolicy(infer_stalls=False)
    for index in range(7):
        act(policy, shade(pose=LEAP, ago=0.1 * index, angle=0))
    assert not policy._under_spear(policy._spears[1], (0.0, 0.0))
    act(policy, shade(pose=LEAP, ago=0.7, angle=180))
    assert policy._under_spear(policy._spears[1], (0.0, 0.0))


def test_a_blast_ends_where_it_was_measured():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, shade(0, 0, LEAP, 0.0, angle=0), hero=(600.0, 0.0))
    spear = policy._spears[1]
    assert policy._under_spear(spear, (780.0, 0.0)) and not policy._under_spear(spear, (800.0, 0.0))
    assert policy._under_spear(spear, (390.0, 220.0)) and not policy._under_spear(spear, (390.0, 235.0))


def test_without_a_dash_he_walks_out_of_a_leap_from_its_pose_on():
    policy, hero = HeuristicPolicy(infer_stalls=False), (0.0, 40.0)
    for index in range(8):
        policy._dash_wait, policy._dash_at = 99, math.inf
        move, button = act(policy, shade(390, 0, LEAP if index < 6 else None, 0.1 * index, angle=180), hero=hero)
        assert button == IDLE
        if index < 3:
            assert move and combat_direction(move - 1)[1] > 0.7
        if move:
            ux, uy = combat_direction(move - 1)
            hero = hero[0] + 54 * ux, hero[1] + 54 * uy
    assert hero[1] > 225


def test_he_does_not_step_back_into_a_blast_about_to_come():
    policy = HeuristicPolicy(infer_stalls=False)
    for index in range(6):
        act(policy, shade(390, 0, LEAP, 0.1 * index, angle=180))
    policy._dash_wait, policy._dash_at, policy.reflex_movement = 99, math.inf, False
    scene = {"hero": {"x": 0, "y": 240}, "traps": [], "breakables": [], "room": {"name": "C_Combat05", "depth": 30}}
    towards = next(move for move in range(1, 33) if combat_direction(move - 1)[1] < -0.99)
    for left, move in ((0.4, towards), (0.2, 0)):
        policy._spears[1].hits = policy._game_now + left
        assert policy._dash_through_spears(scene, (0.0, 240.0), towards, IDLE)[0] == move


def test_a_leap_that_took_off_in_a_long_gap_between_looks():
    """Anywhere in the gap, so its middle is taken: the first dash after it must protect (review of 379)."""
    policy = HeuristicPolicy(infer_stalls=False)
    for index in range(10):
        act(policy, shade(pose=LEAP, ago=0.1 * index))
    before = policy._game_now
    button = act(policy, shade(), frames=6)[1]
    gap = policy._game_now - before
    assert gap == pytest.approx(0.3, abs=1e-6)
    assert policy._spears[1].hits - policy._game_now == pytest.approx(0.305 - gap / 2, abs=1e-6) and button == DASH


@pytest.mark.parametrize("looks, left", [(9, 0.255), (4, 0.455), (1, 0.755)])
def test_a_shade_that_leaves_the_picture_in_its_pose(looks, left):
    """Held, it may have leapt as he lost sight of it; before that, its pose runs its usual length."""
    policy = HeuristicPolicy(infer_stalls=False)
    for index in range(looks):
        act(policy, shade(880, 0, LEAP, 0.1 * index))
    act(policy, shade(1500, 0, LEAP, 0.1 * looks))
    assert policy._spears[1].hits - policy._game_now == pytest.approx(left, abs=1e-6)
    act(policy, shade(1500, 0, LEAP, 0.1 * looks + 0.1))
    assert policy._spears[1].hits - policy._game_now == pytest.approx(left - 0.1, abs=1e-6)


def test_a_leap_that_leaves_the_picture_in_its_flight_keeps_its_time():
    policy = HeuristicPolicy(infer_stalls=False)
    for index in range(9):
        act(policy, shade(880, 0, LEAP, 0.1 * index))
    act(policy, shade(880, 0), frames=4)
    hits = policy._spears[1].hits
    act(policy, shade(1500, 0))
    assert policy._spears[1].hits == hits


def test_without_a_dash_a_leap_past_him_is_left_alone():
    for angle, crossed in ((180, True), (90, False)):
        policy = HeuristicPolicy(infer_stalls=False)
        for index in range(3):
            act(policy, shade(390, 0, LEAP, 0.1 * index, angle=angle))
        policy._dash_wait, policy._dash_at = 99, math.inf
        assert not policy._protective_dash_ready
        scene = {"hero": {"x": 0, "y": 0}, "traps": [], "breakables": [], "room": {"name": "C_Combat05", "depth": 30}}
        assert bool(policy._spear_lines(scene, (0.0, 0.0), 0.0)) == crossed


def test_he_dashes_from_a_first_thrust_though_his_walk_would_clear_it():
    """The later ones he walks out of, as the dash is not back in time for all three (221)."""
    scene = {"hero": {"x": 0, "y": 70}, "traps": [], "breakables": [], "room": {"name": "C_Combat05", "depth": 30}}
    out = next(move for move in range(1, 33) if combat_direction(move - 1)[1] > 0.99)
    for nth, button in ((1, DASH), (2, IDLE)):
        policy = HeuristicPolicy(infer_stalls=False)
        for index in range(3):
            spear = spear_in(policy, shade(pose=THRUST, ago=0.1 * index, angle=180), hero=(0.0, 70.0))
        spear.nth, spear.hits, policy._previous_button = nth, policy._game_now + 0.2, IDLE
        assert policy._protective_dash_ready
        assert policy._dash_through_spears(scene, (0.0, 70.0), out, IDLE)[1] == button


@pytest.mark.parametrize("order", [(1,), (1, 2), (2, 1)])
def test_of_two_leaps_he_leaves_the_one_that_hits_first(order):
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy)
    policy._game_now, policy._dash_wait, policy._dash_at = 1.0, 99, math.inf
    leaps = {1: _Spear(0, 0.4, 1.2, 0.95, (390, -180), 180, True, (390, -180)),
             2: _Spear(0, 0.95, 1.805, 1.0, (390, 180), 180, True, (390, 180))}
    policy._spears = {ident: leaps[ident] for ident in order}
    obs = {"hero": {"x": 0, "y": 0}, "room": {"name": "C_Combat05", "depth": 30}}
    move, _ = policy._cross_bow_lines(obs, (0, 0), 0, IDLE, None)
    assert move and not policy._under_spear(leaps[1], [540 * 0.15 * part for part in combat_direction(move - 1)])


@pytest.mark.parametrize("away, nth", [(False, 2), (True, 1)])
def test_a_first_thrust_whose_end_he_did_not_see_starts_no_chain(away, nth):
    policy = HeuristicPolicy(infer_stalls=False)
    rest(policy, 1.3, x=880)
    thrust(policy, 0.6, x=880)
    act(policy, shade(1500 if away else 880, elite=True))
    act(policy, shade(880, elite=True))
    act(policy, shade(880, pose=THRUST, elite=True, angle=180))
    assert policy._spears[1].nth == nth
