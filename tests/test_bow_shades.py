"""Walking across a bow Shade's line while it shoots (handoff 220), through policy.act."""
import math

import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy

BESIDE = {"id": 9, "name": "ShadeShieldUnit", "x": 120, "y": 0, "los": True, "angle": 180}


@pytest.fixture(autouse=True)
def no_map(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)


def shade(x=500, y=0, *, pose=None, fired=None, elite=True, ident=1):
    row = {"id": ident, "name": "ShadeBowUnitElite" if elite else "ShadeBowUnit", "x": x, "y": y, "los": True,
           "angle": math.degrees(math.atan2(y, -x)) % 360}
    if pose is not None:
        row["windup"] = {"kind": "pose", "name": "ShadeBowStart", "ago": pose}
    if fired is not None:
        row["firedAgo"] = fired
    return row


def scene(hero, *enemies, targeted=False, room="C_Combat05"):
    return {"hero": {"x": hero[0], "y": hero[1], "angle": 0, "hp": 60, "weapon": "SwordWeapon", "castAmmo": 0,
                     "traits": [], "targeted": targeted},
            "enemies": [*enemies, BESIDE], "room": {"name": room, "depth": 30, "combat": True}, "elapsed_frames": 2}


def play(policy, frames):
    """(movement, button) of each frame; he walks as told, from the origin."""
    hero, actions = (0.0, 0.0), []
    for enemies, targeted in frames:
        move, button, _ = policy.act(scene(hero, *enemies, targeted=targeted))
        actions.append((int(move), int(button)))
        if move and button == IDLE:
            ux, uy = combat_direction(move - 1)
            hero = hero[0] + 54 * ux, hero[1] + 54 * uy
    return actions, hero


def volley(elite, **at):
    """0.5 s of the bow drawn, then its arrows 0.1 s a frame."""
    first, count = (0.4, 3) if elite else (0.5, 1)
    frames = [([shade(pose=0.8 + 0.1 * i, elite=elite, **at)], True) for i in range(5)]
    for i in range(20 if elite else 18):
        since = 0.1 * i - first
        fired = None if since < 0 else since - 0.5 * min(count - 1, int(since / 0.5 + 1e-6))
        frames.append(([shade(fired=fired if fired is not None and fired < 1 else None, elite=elite, **at)], False))
    return frames


def test_he_crosses_the_line_one_way_until_the_arrow_is_past():
    actions, _ = play(HeuristicPolicy(infer_stalls=False), volley(False))
    # The bow is let down after frame 4; the arrow flies from 0.5 to about 0.75 s later.
    flight = actions[9:12]
    assert {move for move, _ in flight} in ({3}, {7}) and {button for _, button in flight} == {IDLE}
    assert ATTACK in [button for _, button in actions[:7]]  # he fights on until then
    assert ATTACK in [button for _, button in actions[12:]]


def test_all_three_arrows_of_the_elite():
    actions, hero = play(HeuristicPolicy(infer_stalls=False), volley(True))
    assert ATTACK not in [button for _, button in actions[8:20]]
    assert abs(hero[1]) > 0
    # One way during each arrow. He may turn between two: each is aimed anew.
    for shot in (9, 14, 19):
        flight = actions[shot:shot + 3]
        assert all(move and button == IDLE for move, button in flight)
        assert len({math.copysign(1, combat_direction(move - 1)[1]) for move, _ in flight}) == 1


def test_a_wall_the_map_does_not_have_turns_him_round():
    policy, moves = HeuristicPolicy(infer_stalls=False), []
    for enemies, targeted in volley(True):
        moves.append(int(policy.act(scene((0, 0), *enemies, targeted=targeted))[0]))  # he never moves
    ways = [combat_direction(move - 1)[1] for move in moves[8:20] if move]
    assert min(ways) < -0.4 and max(ways) > 0.4


def test_the_marker_tells_of_a_shade_he_cannot_see():
    """It ends when an unseen Shade lets go: he keeps moving one way."""
    policy = HeuristicPolicy(infer_stalls=False)
    actions, _ = play(policy, [([], True)] * 5 + [([], False)] * 9)
    assert policy._bows["unseen"].origin is None
    walked = [move for move, _ in actions[8:14]]
    assert walked[0] and len(set(walked)) == 1 and ATTACK not in [button for _, button in actions[8:14]]


def test_theseus_marker_is_not_a_bow():
    policy = HeuristicPolicy(infer_stalls=False)
    for targeted in (True, True, False, False):
        policy.act(scene((0, 0), targeted=targeted, room="C_Boss01"))
    assert not policy._bows


def test_an_unseen_shade_is_taken_to_be_where_he_last_saw_it():
    """Its true place is in the data, but out of view (hard rule 5)."""
    seen = []
    for hidden in ((1500, 0), (0, 1500), (-1500, -900)):
        policy = HeuristicPolicy(infer_stalls=False)
        actions, _ = play(policy, [([shade(800, 0)], False)] * 2 + [([shade(*hidden)], True)] * 4
                          + [([shade(*hidden)], False)] * 8)
        assert policy._cue_view.lost_sight(1)
        assert policy._bows["unseen"].origin == (800, 0)
        seen.append(actions)
    assert seen[0] == seen[1] == seen[2]
    assert seen[0][9][0] in (3, 7)


def test_dashes_and_other_dodges_stay(monkeypatch):
    policy = HeuristicPolicy(infer_stalls=False)
    frames = volley(False)
    play(policy, frames[:9])
    obs = scene((0, 0), *frames[9][0])
    lines = [(1.0, 0.0)]
    monkeypatch.setattr(policy, "_bow_lines", lambda *args: lines)
    policy.reflex_movement = False
    assert policy._cross_bow_lines(obs, (0, 0), 1, DASH, None) == (1, DASH)
    assert policy._cross_bow_lines(obs, (0, 0), 1, IDLE, None)[0] in (3, 7)
    policy.reflex_movement = True
    assert policy._cross_bow_lines(obs, (0, 0), 1, IDLE, None) == (1, IDLE)


def test_no_step_that_a_check_refuses(monkeypatch):
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(scene((0, 0)))
    policy.reflex_movement = False
    monkeypatch.setattr(policy, "_bow_lines", lambda *args: [(1.0, 0.0)])
    obs = scene((0, 0))
    assert policy._cross_bow_lines(obs, (0, 0), 0, ATTACK, lambda move: move != 3)[0] == 7
    policy._bow_move = 0
    monkeypatch.setattr(policy, "_dash_clears_pits", lambda *args, **kwargs: False)
    assert policy._cross_bow_lines(obs, (0, 0), 0, ATTACK, None) == (0, ATTACK)


def test_a_shade_in_sword_range_is_hit_instead():
    policy = HeuristicPolicy(infer_stalls=False)
    actions, _ = play(policy, volley(False, x=150))
    assert ATTACK in [button for _, button in actions[8:12]]


def test_without_shades_nothing_is_tracked():
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(scene((0, 0)))
    assert not policy._bows and not policy._bow_move


def test_whether_an_unseen_shade_still_exists_changes_nothing():
    """Its row in the data ends when it dies out of view, which he can't know."""
    seen = []
    for rows in ([shade(1500, 0)], []):
        policy = HeuristicPolicy(infer_stalls=False)
        actions, _ = play(policy, [([shade(800, 0)], False)] * 2 + [([shade(1500, 0)], True)] * 4 + [(rows, False)] * 14)
        seen.append(actions)
    assert seen[0] == seen[1] and seen[0][9][0] in (3, 7)


def test_a_shade_that_leaves_the_view_while_it_aims_shoots_once():
    policy = HeuristicPolicy(infer_stalls=False)
    away = [shade(1500, 0, pose=1.0)]
    play(policy, [([shade(800, 0, pose=0.5 + 0.1 * i)], True) for i in range(3)] + [(away, True)] * 4)
    assert not policy._bows  # it still aims: the marker says so
    policy.act(scene((0, 0), shade(1500, 0), targeted=False))
    assert list(policy._bows) == ["unseen"] and policy._bows["unseen"].origin == (800, 0)
    policy.act(scene((0, 0), shade(800, 0), targeted=False))  # back in view, its bow down
    assert list(policy._bows) == ["unseen"]


def test_a_shade_that_falls_while_it_aims_does_not_shoot():
    policy = HeuristicPolicy(infer_stalls=False)
    play(policy, [([shade(pose=0.5 + 0.1 * i)], True) for i in range(3)] + [([], False)] * 2)
    assert not policy._bows


def test_a_volley_that_does_not_come_is_over_at_once():
    policy = HeuristicPolicy(infer_stalls=False)
    actions, _ = play(policy, [([shade(pose=0.5 + 0.1 * i)], True) for i in range(5)] + [([shade()], False)] * 12)
    assert not policy._bows and ATTACK in [button for _, button in actions[12:]]


def test_arrows_of_a_shade_that_drew_out_of_view():
    """The first arrow leaves in view: two may follow."""
    policy = HeuristicPolicy(infer_stalls=False)
    play(policy, [([shade()], False)] * 2 + [([shade(fired=0.05)], False)])
    assert policy._bows[1].left == 3
    play(policy, [([shade(fired=0.15 + 0.1 * i)], False) for i in range(9)])
    assert not policy._bows


def test_only_a_heading_that_was_sent_can_be_a_wall():
    policy = HeuristicPolicy(infer_stalls=False)
    for enemies, targeted in volley(True)[:14]:
        policy.act(scene((0, 0), *enemies, targeted=targeted))
        policy.note_applied_movement(0)  # a later guard holds him
    assert policy._bow_move and not policy._bow_blocked


WIDE = {"view": {"x": 600, "y": 0, "halfWidth": 1100, "halfHeight": 700}}


def test_the_edge_of_the_range_does_not_end_a_crossing():
    policy, moves = HeuristicPolicy(infer_stalls=False), []
    for index, (enemies, targeted) in enumerate(volley(True, x=1240)[:18]):
        x = 0 if index < 10 else -40  # 1,280 away from the first arrow on
        moves.append(int(policy.act({**scene((x, 0), *enemies, targeted=targeted), **WIDE})[0]))
        assert not policy._cue_view.lost_sight(1)
    assert all(moves[10:17])


def test_unstick_leaves_a_crossing_alone():
    policy = HeuristicPolicy(infer_stalls=False)
    for enemies, targeted in volley(False)[:11]:
        policy.act(scene((0, 0), *enemies, targeted=targeted))
    assert policy._bow_move and policy.reflex_movement and not policy.approach_pulse


def test_a_shot_without_the_hold():
    """A third of the shots come as the drawn pose ends (live100 to live110)."""
    policy = HeuristicPolicy(infer_stalls=False)
    actions, _ = play(policy, [([shade(pose=0.4 + 0.1 * i, elite=False)], True) for i in range(5)]
                      + [([shade(fired=0.05 + 0.1 * i, elite=False)], False) for i in range(8)])
    assert actions[5][0] in (3, 7) and actions[5][1] == IDLE
    assert not policy._bows and ATTACK in [button for _, button in actions[8:]]  # no second arrow is awaited


def test_a_shade_he_walks_away_from_is_not_known_to_have_fallen():
    """It is lost because he moved: with or without its row he does the same."""
    seen = []
    for row in ([shade(880, 0)], []):
        policy = HeuristicPolicy(infer_stalls=False)
        for enemies, targeted, x in [([shade(880, 0)], True, 0)] * 3 + [(row, False, -300)] * 8:
            seen.append((row == [], tuple(policy.act(scene((x, 0), *enemies, targeted=targeted)))))
        assert policy._cue_view.lost_sight(1) or not row
        assert policy._bow_seen[1][1] == (880, 0)
    assert [a for gone, a in seen if gone] == [a for gone, a in seen if not gone]


def test_the_second_arrow_flies_on_when_its_shade_falls():
    """From far away the second leaves while the first still flies."""
    policy = HeuristicPolicy(infer_stalls=False)

    def look(*enemies, targeted=False):
        return policy.act({**scene((0, 0), *enemies, targeted=targeted), **WIDE})

    for index in range(4):
        look(shade(1240, pose=1.0 + 0.1 * index), targeted=True)
    for fired in (None, None, None, None, 0.05, 0.15, 0.25, 0.35, 0.45, 0.07):
        look(shade(1240, fired=fired))
    assert policy._bows[1].left == 2 and policy._bows[1].shot is not None
    move, button, _ = look()
    assert int(move) and int(button) == IDLE and policy._bows[1].left == 1


def test_no_wait_beyond_the_moment_a_shot_must_have_shown():
    policy = HeuristicPolicy(infer_stalls=False)
    at = {"x": 850, "y": 0, "elite": False}
    for index in range(4):
        policy.act(scene((0, 0), shade(pose=1.0 + 0.1 * index, **at), targeted=True))
    for _ in range(8):  # at most 0.5 s of hold, 0.1 s between two looks and 0.2 s of grace
        policy.act(scene((0, 0), shade(**at)))
    assert not policy._bows


def test_a_plain_shade_first_seen_as_it_shoots():
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(scene((0, 0), shade(elite=False)))
    move, button, _ = policy.act(scene((0, 0), shade(fired=0.03, elite=False)))
    assert int(move) and int(button) == IDLE and policy._bows[1].left == 1


@pytest.mark.parametrize("fired, flying", [(0.5, False), (0.1, True)])
def test_after_a_long_step_a_shot_belongs_to_the_arrow_it_fits(fired, flying):
    policy = HeuristicPolicy(infer_stalls=False)

    def look(row, frames=2):
        policy.act({**scene((0, 0), row), **WIDE, "elapsed_frames": frames})

    for index in range(4):
        look(shade(1200, pose=1.0 + 0.1 * index))
    for shot in (None, None, None, None, 0.05):
        look(shade(1200, fired=shot))
    # The second arrow 0.46 s and the third 0.92 s after the first, seen again after 0.95 s.
    look(shade(1200, fired=fired), frames=19)
    # The second is past him by now: the third is awaited, or in flight.
    assert policy._bows[1].left == 1 and (policy._bows[1].shot is not None) == flying


def test_from_close_by_he_fights_on_between_two_arrows():
    policy = HeuristicPolicy(infer_stalls=False)
    for enemies, targeted in volley(True, x=500)[:12]:
        policy.act(scene((0, 0), *enemies, targeted=targeted))
    assert policy._bows[1].live
    buttons = [int(policy.act(scene((350, 0), *enemies, targeted=targeted))[1])
               for enemies, targeted in volley(True, x=500)[12:20]]
    assert ATTACK in buttons


def test_the_splitter_guard_still_looks_at_a_crossing(monkeypatch):
    policy, asked = HeuristicPolicy(infer_stalls=False), []
    monkeypatch.setattr(policy, "_splitshot_step",
                        lambda obs, position, move, button, check: (asked.append(policy.reflex_movement), (move, button))[1])
    for enemies, targeted in volley(False)[:11]:
        policy.act(scene((0, 0), *enemies, targeted=targeted))
    assert policy._bow_move and asked and not asked[-1] and policy.reflex_movement


def test_a_shade_crossing_the_edge_by_itself_and_one_gone_are_the_same_to_him():
    """He stands still: it is last seen near the edge of the picture, then not at all (hard rule 5)."""
    for place, outside, forgotten in (((880, 0), (940, 0), False), ((600, 0), (2500, 0), True)):
        seen = []
        for rows in ([shade(*outside)], []):
            policy = HeuristicPolicy(infer_stalls=False)
            frames = [([shade(*place, pose=0.5 + 0.1 * i)], True) for i in range(3)] + [(rows, True)] * 2 + [(rows, False)] * 12
            seen.append(play(policy, frames)[0])
            assert (1 not in policy._bow_seen) == forgotten
        assert seen[0] == seen[1]


def walking(monkeypatch, *, planned):
    """A policy whose choice is a step to the right: the planner's walk to an enemy, or a dodge."""
    policy = HeuristicPolicy(infer_stalls=False)

    def choose(*_):
        policy.reflex_movement = True  # the planner sets it too, so that no wrapper turns its route
        policy._following_approach = policy.approach_pulse = planned
        return 1, IDLE, 0

    monkeypatch.setattr(policy, "_choose", choose)
    return policy


@pytest.mark.parametrize("planned", [True, False])
def test_the_walk_to_an_enemy_is_no_dodge_and_gives_way_to_an_arrow(monkeypatch, planned):
    """235: he used to cross for a step and then walk back into the line."""
    actions, _ = play(walking(monkeypatch, planned=planned), volley(False, x=1100))
    flight = actions[9:12]
    assert {move for move, _ in flight} == {1} if not planned else {move for move, _ in flight} in ({3}, {7})
    assert {move for move, _ in actions[:6]} == {1}  # nothing flies yet
    assert {move for move, _ in actions[14:]} == {1}  # and on to the enemy


def test_a_walk_that_already_crosses_is_taken_out_of_the_route(monkeypatch):
    """A step the route planned but no longer follows must not count as its stall."""
    policy, told = walking(monkeypatch, planned=True), []
    monkeypatch.setattr(policy._combat_approach, "interrupt", lambda: told.append(True))
    crossing = [([shade(0, 1100, **row)], aimed) for row, aimed in (
        *(({"pose": 0.8 + 0.1 * i, "elite": False}, True) for i in range(5)), *(({"elite": False}, False),) * 4)]
    actions, _ = play(policy, crossing)
    assert {move for move, _ in actions} == {1} and policy._bow_move == 1  # his way already crosses the line
    assert told and policy.reflex_movement and not policy._following_approach and not policy.approach_pulse


def test_no_opening_cast_on_a_line_he_crosses(monkeypatch):
    policy = walking(monkeypatch, planned=True)
    asked = []
    monkeypatch.setattr(policy, "_cast_on_approach", lambda *plan: (asked.append(policy._bow_move), plan)[1])
    play(policy, volley(False, x=1100)[:12])
    assert asked and not any(asked) and policy._bow_move


@pytest.mark.parametrize("flag", ["_ranged_walk", "_hold_spawn_position", "_island_repositioning"])
def test_what_is_no_plain_walk(flag):
    policy = HeuristicPolicy(infer_stalls=False)
    policy._following_approach = policy.approach_pulse = True
    assert policy._plain_approach(1) and not policy._plain_approach(0)
    setattr(policy, flag, True)
    assert not policy._plain_approach(1)


@pytest.mark.parametrize("planned", [True, False])
def test_an_orb_on_the_heading_of_a_crossing_turns_him(monkeypatch, planned):
    """The Splitter guard has the last word, also when the crossing took the place of the planner's walk."""
    policy = HeuristicPolicy(infer_stalls=False)

    def choose(*_):
        policy.reflex_movement = policy._following_approach = policy.approach_pulse = planned
        return 1, IDLE, 0

    monkeypatch.setattr(policy, "_choose", choose)
    frames = volley(False, x=1100)
    play(policy, frames[:9])
    crossing = policy._bow_move
    assert crossing in (3, 7)
    ux, uy = combat_direction(crossing - 1)
    obs = scene((0, 0), *frames[9][0])
    obs["splitShotEvents"] = [dict(kind="launch", x=210 * ux, y=210 * uy, age=0.05,
                                   bearing=math.degrees(math.atan2(uy, -ux)) % 360)]
    assert policy.act(obs)[0] not in (0, crossing)


def test_armoured_elite_in_sword_range_is_still_dodged(monkeypatch):
    policy = HeuristicPolicy(infer_stalls=False)
    monkeypatch.setattr(policy, "_choose", lambda *_: (0, ATTACK, 0))
    enemy = {**shade(x=150, fired=0.06), "armorFrac": 0.5}
    move, button, _ = policy.act(scene((0, 0), enemy))
    assert int(move) in (3, 7) and int(button) == IDLE


@pytest.mark.parametrize("clear", [True, False])
def test_crossing_keeps_the_soul_catcher_guards_clearance(monkeypatch, clear):
    policy = HeuristicPolicy(infer_stalls=False)

    def choose(*_):
        policy.reflex_movement = policy._ranged_walk = True
        policy._ranged_walk_check = lambda _: True
        policy._bow_walk_score = lambda move: (1.0,) if move == 1 or clear and move == 7 else (0.5,)
        policy._bow_dash_score = lambda _: None
        return 1, IDLE, 0

    monkeypatch.setattr(policy, "_choose", choose)
    move, button, _ = policy.act(scene((0, 0), shade(x=700, fired=0.06), room="C_MiniBoss02"))
    assert (int(move), int(button)) == (7 if clear else 1, IDLE)
    assert policy.reflex_movement


@pytest.mark.parametrize(("elite", "blocked", "expected"), [(True, False, DASH), (True, True, IDLE), (False, False, IDLE)])
def test_first_step_for_a_seen_elite_arrow_uses_a_dash_if_needed(monkeypatch, elite, blocked, expected):
    policy = HeuristicPolicy(infer_stalls=False)

    def choose(*_):
        return 0, IDLE, 0

    monkeypatch.setattr(policy, "_choose", choose)
    if blocked:
        monkeypatch.setattr(policy, "_dash_clear", lambda *_: False)
    move, button, _ = policy.act(scene((0, 0), shade(x=500, fired=0.04, elite=elite), room="C_MiniBoss02"))
    assert int(move) in (3, 7)
    assert int(button) == expected


def test_marker_from_outside_the_picture_cannot_trigger_an_elite_arrow_dash():
    policy = HeuristicPolicy(infer_stalls=False)
    obs = scene((0, 0), shade(x=-400, fired=0.04), room="C_MiniBoss02")
    # The hero is on the left of the picture. The Shade is beyond its edge.
    obs["view"] = {"x": 600, "y": 0, "halfWidth": 900, "halfHeight": 500}
    obs["hero"]["targeted"] = True
    policy.act(obs)
    obs["hero"]["targeted"] = False
    for _ in range(12):
        assert int(policy.act(obs)[1]) != DASH
    assert policy._cue_view.lost_sight(1)


def test_keeps_a_walk_that_will_clear_the_seen_arrow(monkeypatch):
    policy = HeuristicPolicy(infer_stalls=False)
    monkeypatch.setattr(policy, "_choose", lambda *_: (7, IDLE, 0))
    move, button, _ = policy.act(scene((0, 55), shade(x=500, fired=0.04), room="C_MiniBoss02"))
    assert (int(move), int(button)) == (7, IDLE)


def test_bow_dash_does_not_mark_an_ordinary_dash_in_the_next_room(monkeypatch):
    policy = HeuristicPolicy(infer_stalls=False)
    monkeypatch.setattr(policy, "_choose", lambda *_: (0, IDLE, 0))
    move, button, _ = policy.act(scene((0, 0), shade(x=500, fired=0.04), room="C_MiniBoss02"))
    assert int(button) == DASH and policy._dash_through
    for _ in range(12):
        policy.act(scene((0, 0), room="C_Combat05"))

    monkeypatch.setattr(policy, "_choose", lambda *_: (int(move), DASH, 0))
    _, button, _ = policy.act(scene((0, 0), room="C_Combat05"))
    assert int(button) == DASH and not policy._dash_through


@pytest.mark.parametrize("room", ["C_MiniBoss02", "C_Combat05"])
def test_ordinary_walk_cannot_bypass_a_ranged_dash_veto(monkeypatch, room):
    policy = HeuristicPolicy(infer_stalls=False)

    def choose(*_):
        assert not policy.reflex_movement
        policy._bow_walk_score = lambda _: (1.0,)
        policy._bow_dash_score = lambda _: None
        return 0, IDLE, 0

    monkeypatch.setattr(policy, "_choose", choose)
    _, button, _ = policy.act(scene((0, 0), shade(x=500, fired=0.04), room=room))
    assert int(button) == IDLE


def test_dash_landing_cannot_enter_the_second_arrows_line(monkeypatch):
    policy = HeuristicPolicy(infer_stalls=False)
    monkeypatch.setattr(policy, "_choose", lambda *_: (0, IDLE, 0))
    monkeypatch.setattr(policy, "_dash_clear", lambda sector, _: sector == 6)  # down only
    first = shade(x=500, fired=0.04)
    second = {**shade(x=1000, y=225, fired=0.04, ident=2), "angle": 180}
    _, button, _ = policy.act({**scene((0, 0), first, second, room="C_MiniBoss02"), **WIDE})
    assert int(button) == IDLE


@pytest.mark.parametrize("guard", ["_dash_through_spears", "_dash_out_of_burst"])
def test_spear_and_shard_dashes_have_priority_over_bow_dash(monkeypatch, guard):
    policy = HeuristicPolicy(infer_stalls=False)
    monkeypatch.setattr(policy, "_choose", lambda *_: (0, IDLE, 0))
    monkeypatch.setattr(policy, guard, lambda obs, pos, move, button: (1, DASH) if button != DASH else (move, button))
    move, button, _ = policy.act(scene((0, 0), shade(x=500, fired=0.04), room="C_MiniBoss02"))
    assert (int(move), int(button)) == (1, DASH)
    assert policy._launch_dash is None


def test_kept_crossing_has_time_to_walk_more_than_one_decision(monkeypatch):
    policy = HeuristicPolicy(infer_stalls=False)
    monkeypatch.setattr(policy, "_choose", lambda *_: (7, IDLE, 0))
    policy.act(scene((0, -25), room="C_MiniBoss02"))
    policy._bow_move, policy._bow_steps = 7, (0, (0, -25))
    move, button, _ = policy.act(scene((0, 0), shade(x=640, fired=0.04), room="C_MiniBoss02"))
    assert (int(move), int(button)) == (7, IDLE)


def test_dash_checks_splitter_orbs_at_the_short_landing(monkeypatch):
    policy = HeuristicPolicy(infer_stalls=False)

    def choose(*_):
        monkeypatch.setattr(policy._elysium_splitter, "step_cost",
                            lambda start, end, *_: 1 if start == end and math.isclose(end[1], 225) else 0)
        return 0, IDLE, 0

    monkeypatch.setattr(policy, "_choose", choose)
    monkeypatch.setattr(policy, "_dash_clear", lambda sector, _: sector == 6)
    _, button, _ = policy.act(scene((0, 0), shade(x=500, fired=0.04), room="C_MiniBoss02"))
    assert int(button) == IDLE
