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
        actions, _ = play(policy, [([shade(600, 0)], False)] * 2 + [([shade(*hidden)], True)] * 4
                          + [([shade(*hidden)], False)] * 8)
        assert policy._cue_view.lost_sight(1)
        assert policy._bows["unseen"].origin == (600, 0)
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
        actions, _ = play(policy, [([shade(600, 0)], False)] * 2 + [([shade(1500, 0)], True)] * 4 + [(rows, False)] * 14)
        seen.append(actions)
    assert seen[0] == seen[1] and seen[0][9][0] in (3, 7)


def test_a_shade_that_leaves_the_view_while_it_aims_shoots_once():
    policy = HeuristicPolicy(infer_stalls=False)
    away = [shade(1500, 0, pose=1.0)]
    play(policy, [([shade(600, 0, pose=0.5 + 0.1 * i)], True) for i in range(3)] + [(away, True)] * 4)
    assert not policy._bows  # it still aims: the marker says so
    policy.act(scene((0, 0), shade(1500, 0), targeted=False))
    assert list(policy._bows) == ["unseen"] and policy._bows["unseen"].origin == (600, 0)
    policy.act(scene((0, 0), shade(600, 0), targeted=False))  # back in view, its bow down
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


def test_the_edge_of_the_range_does_not_end_a_crossing():
    policy = HeuristicPolicy(infer_stalls=False)
    frames = volley(True, x=0, y=-1240)
    start, moves = (0.0, 0.0), []
    for index, (enemies, targeted) in enumerate(frames[:18]):
        hero = (start[0], start[1] + (0 if index < 10 else 40))  # 1,280 away from the first arrow on
        view = {"zoom": 0.4}
        moves.append(int(policy.act({**scene(hero, *enemies, targeted=targeted), "view": view})[0]))
    assert policy._cue_view.lost_sight(1) or all(moves[10:17])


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
