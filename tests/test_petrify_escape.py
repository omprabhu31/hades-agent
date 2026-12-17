"""Break out of petrification with presses the game counts (handoff 111)."""

import pytest

from agent.env.actions import ATTACK, IDLE, SPECIAL, decode_action
from agent.input.controller import Bounds, Controller
from agent.macro import planner
from agent.policy import HeuristicPolicy, UnstickPolicy


@pytest.fixture(autouse=True)
def floor(monkeypatch):
    # Solid lava under the hero, as in live077 (B_Combat01).
    wall = {"id": 30, "vertices": [(1900, 1900), (2000, 1900), (2000, 2000), (1900, 2000)]}
    lava = {"id": 31, "vertices": [(-300, -300), (300, -300), (300, 300), (-300, 300)]}
    grid = planner.RoomGrid({"blocking_polygons": [wall], "gap_polygons": [], "lava_polygons": [lava],
                             "anchors": {10: (0, 0)}})
    monkeypatch.setattr(planner, "load", lambda _: grid)


def scene(petrified, *, hp=60, lava=True, x=0):
    return {"room": {"name": "B_Combat01", "combat": True}, "doors": [{"id": 10, "x": 0, "y": 0}],
            "hero": {"x": x, "y": 0, "angle": 180, "hp": hp, "maxHp": 175, "lava": lava, "petrified": petrified},
            "enemies": [{"name": "FreezeShotUnit", "id": 1, "x": -600, "y": 0, "angle": 0}]}


class Keys:
    """Count key-down events the way the game's NotifyOnControlPressed does."""

    def __init__(self):
        self.downs = []

    def window_bounds(self):
        return Bounds(0, 0, 1000, 600)

    def cursor_position(self):
        return self.cursor if hasattr(self, "cursor") else (500, 300)

    def move_cursor(self, point, dragging):
        self.cursor = point

    def key(self, code, pressed):
        if pressed:
            self.downs.append(code)

    def mouse_button(self, button, pressed, point):
        if pressed:
            self.downs.append(button)


def test_every_decision_while_petrified_is_a_fresh_counted_press(tmp_path):
    policy = UnstickPolicy(HeuristicPolicy())
    policy.act(scene(False, lava=False))
    keys = Keys()
    actions = []
    with Controller(keys, stop_file=tmp_path / "STOP") as controller:
        for step in range(10):
            action = policy.act(scene(True, hp=60 - step))
            assert policy.reflex_movement and not policy.short_bank_pulse
            controller.apply(decode_action(action, (1000, 600)))
            actions.append(tuple(map(int, action[:2])))
    assert all(move == 0 for move, _ in actions)
    assert {button for _, button in actions} == {ATTACK, SPECIAL}
    assert len(keys.downs) == 10  # 5 are enough for the nominal 6 s


@pytest.mark.parametrize("presses", [1, 2, 3, 4])
def test_decisions_resume_when_the_stone_breaks(presses):
    policy = HeuristicPolicy()
    policy.act(scene(False, lava=False))
    for _ in range(presses):
        last = policy.act(scene(True))
    move, button, _ = policy.act(scene(False))
    assert move  # off the lava at once
    assert button == IDLE or button != last[1]  # never a held escape press


def test_standing_petrified_teaches_no_wall():
    policy = HeuristicPolicy()
    policy.act(scene(False))
    for _ in range(30):
        policy.act(scene(True))
    assert policy._stall_origin is None and not policy._stall_headings
    assert policy._sidestep is None


def test_free_hero_is_unaffected():
    plain, flagged = HeuristicPolicy(), HeuristicPolicy()
    for x in range(0, 200, 20):
        without = scene(False, x=x)
        del without["hero"]["petrified"]
        assert list(plain.act(without)) == list(flagged.act(scene(False, x=x)))
