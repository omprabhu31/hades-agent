"""Held between vases in a fight (handoff 432; live164, A_Combat15: 62 s in the crystals' beams)."""

import math

import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE, SPECIAL
from agent.env.navigation import LavaView
from agent.policy import HeuristicPolicy, UnstickPolicy
from agent.policy.heuristic import _WEDGE_TRIES
from agent.policy import heuristic

HERE = (5371.2, 6694.7)
VASES = [(29, 23), (-25, 34), (55, -10), (8, 63), (-81, 48)]  # as the log has them, from him


def scene(position=HERE, vases=VASES, **changes):
    return {"room": {"name": "TestRoom", "depth": 5, "combat": True}, "hud": True, "doors": [], "screen": "InGameUI",
            "hero": {"x": position[0], "y": position[1], "angle": 0, "castAmmo": 0, "hp": 125, "maxHp": 125},
            "breakables": [{"id": n, "name": "Breakable", "x": HERE[0] + dx, "y": HERE[1] + dy}
                           for n, (dx, dy) in enumerate(vases)],
            "enemies": [{"id": 99, "name": "HeavyRangedElite", "x": HERE[0] - 900, "y": HERE[1] + 96, "hpFrac": 1.0}],
            "traps": [], "view": {"x": position[0], "y": position[1], "halfWidth": 960, "halfHeight": 550}, **changes}


def play(policy, looks, **changes):
    """He never moves. What he pressed at each look."""
    pressed = []
    for _ in range(looks):
        pressed.append(tuple(map(int, policy.act(scene(**changes)))))
    return pressed


def swings(pressed):
    return [aim for _, button, aim in pressed if button == ATTACK]


@pytest.mark.parametrize("wrap", [False, True])
def test_he_swings_at_the_vases_that_hold_him(wrap):
    policy = UnstickPolicy(HeuristicPolicy()) if wrap else HeuristicPolicy()
    pressed = play(policy, 20)
    assert swings(pressed)
    first = next(n for n, row in enumerate(pressed) if row[1] == ATTACK)
    assert 9 <= first <= 13  # about a second of walking, not less
    assert pressed[first][0] == 0 and pressed[first][2] in (6, 7)  # down, where they are


def test_he_swings_in_a_beam_too():
    policy = HeuristicPolicy()
    pressed = []
    for look in range(20):
        obs = scene()
        # Turned onto him by now: 16 degrees a second.
        obs["beams"] = [{"id": 99, "x": HERE[0] - 900, "y": HERE[1] + 96, "angle": 6.1, "age": 1.0, "length": 1300}]
        policy.estimate_brimstone = lambda obs, at: [heuristic._brimstone_frame(obs["beams"][0])]
        pressed.append(tuple(map(int, policy.act(obs))))
    assert swings(pressed)
    assert any(move and button == IDLE for move, button, _ in pressed)


@pytest.mark.parametrize("changes", [
    {"vases": []},
    {"vases": [(70, 0), (0, 90)]},  # near, but he does not lean on them
    {"screens": ["Dialogue"]},
    {"room": {"name": "TestRoom", "depth": 5, "combat": False}},
])
def test_no_swing_without_a_vase_or_out_of_a_fight(changes):
    assert not swings(play(HeuristicPolicy(), 30, **changes))


def test_no_swing_while_he_gets_anywhere():
    policy, x = HeuristicPolicy(), HERE[0]
    for _ in range(30):
        move, button, _ = policy.act(scene((x, HERE[1])))
        assert button != ATTACK
        x += 20 * ((move > 0) - 2 * (move in (4, 5, 6)))


def wedged(policy, obs):
    policy.act(obs)
    policy._wedge_steps.extend([(0.1, 2.0, HERE)] * 10)
    return policy._break_pots(obs, HERE)


def test_what_else_holds_him_empties_the_memory():
    for held in ("button", "cast", "hp"):
        policy, obs = HeuristicPolicy(), scene()
        assert wedged(policy, obs) is not None
        policy._previous_position, policy._previous_move, policy._previous_button = HERE, 5, IDLE
        if held == "button":
            policy._previous_button = DASH
        elif held == "cast":
            policy._cast_holds = lambda: True
        else:
            obs["hero"]["hp"] = None  # the pause before an extra life
        policy._observe_wedge(obs, HERE)
        assert not policy._wedge_steps, held


def test_only_so_many_swings_in_one_place_and_only_pressed_ones_count():
    policy, obs = HeuristicPolicy(), scene()
    assert wedged(policy, obs)[:2] == (0, ATTACK)

    def look(button):
        policy._previous_button = button
        policy._observe_wedge(obs, HERE)
        policy._wedge_steps.extend([(0.1, 2.0, HERE)] * 10)
        return policy._break_pots(obs, HERE)

    for _ in range(6):
        assert look(IDLE) is not None  # a guard took the swing back each time
    assert policy._wedge_tries[1] == 0
    for _ in range(_WEDGE_TRIES - 1):
        assert look(ATTACK) is not None
    assert look(ATTACK) is None
    away = HERE[0] + 200, HERE[1]
    there = scene(away, [(dx + 200, dy) for dx, dy in VASES])
    policy._wedge_steps.clear()
    policy._wedge_steps.extend([(0.1, 2.0, away)] * 10)
    assert policy._break_pots(there, away) is not None


def in_a_beam(policy):
    """One beam along x that lies on him at every look."""
    policy.estimate_brimstone = lambda obs, at=None: [((HERE[0] - 900, HERE[1]), (1, 0), (0, 1), 1300.0, 1.0, 99)]
    policy._brimstones.beams = {99: None}
    policy._brimstones.burnt = lambda *_: None


def test_holds_in_a_beam_bring_the_next_swing_and_at_last_a_dash():
    policy, pressed = HeuristicPolicy(), []
    in_a_beam(policy)
    step_clear = policy._brimstone_step_clear
    # No walk is left to the dodge, so it holds; only the longer dash south has room.
    policy._brimstone_step_clear = lambda obs, at, move, stride, fuses, **k: (
        move == 7 and stride > 150 or not move and step_clear(obs, at, move, stride, fuses, **k))
    for _ in range(110):
        policy._stall_origin = HERE
        pressed.append(tuple(map(int, policy.act(scene()))))
    at = [n for n, row in enumerate(pressed) if row[1] == ATTACK]
    assert len(at) == _WEDGE_TRIES
    assert all(later - first <= 16 for first, later in zip(at, at[1:])), at  # looks of 0.1 s
    dashes = [(n, move) for n, (move, button, _) in enumerate(pressed) if button == DASH]
    assert [move for _, move in dashes] == [7] and dashes[0][0] > at[-1]  # once: it did not help either


def test_holds_out_of_a_beam_say_nothing():
    policy, obs = HeuristicPolicy(), scene()
    policy.act(obs)
    policy._stall_origin, policy._previous_move = HERE, 0
    policy._observe_wedge(obs, HERE)
    assert not policy._wedge_steps
    policy._in_beam = True
    policy._observe_wedge(obs, HERE)
    assert len(policy._wedge_steps) == 1


@pytest.mark.parametrize("button", [CAST, SPECIAL])
def test_no_cast_on_a_beam_where_walks_have_failed(button):
    policy, obs = HeuristicPolicy(), scene(vases=[])
    policy.act(obs)
    in_a_beam(policy)
    policy._brimstone_step_clear = lambda obs, at, move, *_, **__: not move
    assert policy._off_brimstone(obs, HERE, (0, button, 2), []) == (0, button, 2)
    policy._stall_origin = HERE
    assert policy._off_brimstone(obs, HERE, (0, button, 2), []) == (0, IDLE, 2)


def test_no_swing_into_lava_a_trap_or_a_fuse():
    def aims(**changes):
        policy, obs = HeuristicPolicy(), scene(vases=[(0, 40)], **changes)
        policy.act(obs)
        policy._wedge_steps.extend([(0.1, 2.0, HERE)] * 10)
        policy._lava_view = LavaView(obs) if changes else None
        return policy._break_pots(obs, HERE)

    assert aims() == (0, ATTACK, 6)
    assert aims(traps=[{"id": 1, "name": "LavaTile", "x": HERE[0], "y": HERE[1] + 220}]) is None
    assert aims(traps=[{"id": 1, "name": "SpikeTrap", "x": HERE[0], "y": HERE[1] + 180}]) is None
    policy, obs = HeuristicPolicy(), scene(vases=[(0, 40)])
    obs["breakables"].append({"id": 9, "name": "BlastCubeFusedRegenerating", "x": HERE[0], "y": HERE[1] + 120})
    assert wedged(policy, obs) is None


def test_the_beam_dodge_leaves_out_walks_that_failed_here():
    policy, obs = HeuristicPolicy(), scene(vases=[])
    policy.act(obs)
    policy.estimate_brimstone = lambda obs, at: [((HERE[0] - 900, HERE[1]), (1, 0), (0, 1), 1300.0, 1.0, 99)]
    first = policy._off_brimstone(obs, HERE, (0, IDLE, 0), [])[0]
    assert first in (3, 7)
    policy._stall_origin, policy._stall_headings = HERE, {first: 99}
    second = policy._off_brimstone(obs, HERE, (0, IDLE, 0), [])[0]
    assert second not in (0, first)

    class Wall:
        def terrain_step_clear(self, start, end, **_):
            return end[1] > start[1] + 1  # only south has room for his width

        def _intersecting_polygons(self, *_, **__):
            return ()

    policy._stall_headings = {}
    policy._combat_approach.terrain_view = lambda obs: (None, Wall(), (True, None))
    assert math.sin((policy._off_brimstone(obs, HERE, (0, IDLE, 0), [])[0] - 1) * math.pi / 4) < 0


def test_only_vases_in_the_picture():
    view = {"x": HERE[0] - 930, "y": HERE[1], "halfWidth": 960, "halfHeight": 550}
    assert not swings(play(HeuristicPolicy(), 30, vases=[(49, 0)], view=view))
    assert swings(play(HeuristicPolicy(), 30, vases=[(-20, 0)], view={**view, "x": HERE[0] - 800}))


def test_blows_and_slow_walking_are_no_wedge():
    policy = HeuristicPolicy()
    for look in range(30):
        obs = scene()
        obs["hero"]["hp"] -= 2 * look  # no beam: something strikes him
        assert policy.act(obs)[1] != ATTACK
    policy = HeuristicPolicy()
    for look in range(30):  # 100 units a second, a vase always at his side
        place = HERE[0] - 10 * look, HERE[1]
        assert policy.act(scene(place, [(29 - 10 * look, 23)]))[1] != ATTACK


def test_the_dash_stays_open_when_the_vases_are_gone_and_lands_off_every_beam():
    policy, obs = HeuristicPolicy(), scene(vases=[])
    policy.act(obs)
    in_a_beam(policy)
    policy._stall_origin, policy._in_beam = HERE, True
    policy._wedge_steps.clear()
    policy._wedge_steps.extend([(0.1, 0.0, HERE)] * 10)
    policy._wedge_tries = (heuristic._room_visit(obs), HERE), _WEDGE_TRIES, frozenset()
    dash = policy._break_pots(obs, HERE)
    assert dash is not None and dash[1] == DASH
    across = policy.estimate_brimstone(obs)[0]
    short = LavaView.end(HERE, 7, policy.config.dash_distance * heuristic._LANDING_FRACTIONS[0])
    policy.estimate_brimstone = lambda *_: [across, ((HERE[0] - 900, short[1]), (1, 0), (0, 1), 1800.0, 1.0, 98)]
    assert policy._dash_off_beam(obs, HERE, set(range(1, 9)) - {7}) == 0
