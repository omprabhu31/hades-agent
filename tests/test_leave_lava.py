"""Out of the lava a walk ended in (handoff 300: live122, B_Combat06)."""
import math

import pytest

from agent.macro import planner
from test_macro_walk_detours import FAKE_WALL, _plate_world, _run_loop_on, _talk_fixture


def _in_river(monkeypatch, polygon, *, wet, walls=()):
    macro, state = _plate_world(monkeypatch, speed=1, rate=540, captures_every=1 / 60, transport=0.034,
                                plate=(0, 0), traps=False)
    monkeypatch.setattr("agent.macro.driver.time.time", lambda: FAKE_WALL)
    grid = planner.RoomGrid({"room": "B_Test", "gap_polygons": [],
                             "blocking_polygons": [{"id": k, "vertices": wall} for k, wall in enumerate(walls)],
                             "lava_polygons": [{"id": 1, "vertices": polygon}]})
    snapshot = macro._snapshot

    def dressed(obs):
        hero = obs["hero"]
        return {**obs, "room": {"name": "B_Test"}, "hero": {**hero, "lava": wet(hero["x"], hero["y"])}}

    def in_asphodel():
        obs, *rest = snapshot()
        return dressed(obs), *rest

    macro._snapshot = in_asphodel
    macro.obs = lambda: in_asphodel()[0]
    macro._geometry_view = lambda obs: (grid, None)
    return macro, state


RIVER = [(-400, -900), (100, -900), (100, 900), (-400, 900)]


def test_he_walks_to_the_nearer_bank(monkeypatch):
    macro, state = _in_river(monkeypatch, RIVER, wet=lambda x, y: -400 < x < 100)
    assert macro.leave_lava()
    assert state["pos"][0] > 100 and abs(state["pos"][1]) < 60


def test_a_wall_on_the_nearer_bank_sends_him_elsewhere(monkeypatch):
    wall = [(110, -700), (140, -700), (140, 700), (110, 700)]
    macro, state = _in_river(monkeypatch, RIVER, wet=lambda x, y: -400 < x < 100, walls=[wall])
    assert macro.leave_lava(timeout=5)
    assert state["pos"][0] < -400


def test_he_leaves_ground_the_map_calls_dry_when_it_burns(monkeypatch):
    # The bank's edge on the map is a little off the game's.
    macro, state = _in_river(monkeypatch, [(-400, -900), (-5, -900), (-5, 900), (-400, 900)], wet=lambda x, y: x < 20)
    assert macro.leave_lava()
    assert state["pos"][0] >= 20


@pytest.mark.parametrize("change, dry", [({"hero": {"x": 0, "y": 0}}, True), ({"room": {"name": "B_Test", "combat": True}}, False),
                                         ({"screens": ["Dialog"]}, False), ({"hero": {"lava": True}}, False)])
def test_he_stays_where_he_is_when_dry_fighting_or_busy(monkeypatch, change, dry):
    macro, _ = _in_river(monkeypatch, RIVER, wet=lambda x, y: True)
    seen = {"room": {"name": "B_Test"}, "hero": {"x": 0, "y": 0, "lava": True}} | change
    macro.obs = lambda: seen
    monkeypatch.setattr(macro, "walk_to", lambda *a, **k: pytest.fail("walked"))
    assert macro.leave_lava() is dry


def test_he_waits_for_the_red_edge_to_fade_before_he_walks_on(monkeypatch):
    macro, state = _in_river(monkeypatch, RIVER, wet=lambda x, y: True)
    out = {}

    def fading(obs):
        if obs["hero"]["x"] > 100:
            out.setdefault("at", state["clock"])
        return {**obs, "hero": {**obs["hero"], "lava": "at" not in out or state["clock"] < out["at"] + 0.8}}

    dressed = macro._snapshot
    macro._snapshot = lambda: (lambda obs, *rest: (fading(obs), *rest))(*dressed())
    macro.obs = lambda: macro._snapshot()[0]
    assert macro.leave_lava()
    assert 100 < state["pos"][0] < 170 and abs(state["pos"][1]) < 5


def test_he_walks_on_where_the_map_is_far_off(monkeypatch):
    macro, state = _in_river(monkeypatch, [(-400, -900), (-5, -900), (-5, 900), (-400, 900)], wet=lambda x, y: x < 55)
    assert macro.leave_lava()
    assert state["pos"][0] >= 55


def test_a_strip_too_narrow_to_stand_on_is_not_the_way(monkeypatch):
    macro, state = _in_river(monkeypatch, RIVER, wet=lambda x, y: -400 < x < 100 or 125 < x < 700)
    grid = planner.RoomGrid({"room": "B_Test", "gap_polygons": [], "blocking_polygons": [], "lava_polygons": [
        {"id": 1, "vertices": RIVER}, {"id": 2, "vertices": [(125, -900), (700, -900), (700, 900), (125, 900)]}]})
    macro._geometry_view = lambda obs: (grid, None)
    assert macro.leave_lava(timeout=8)
    assert state["pos"][0] < -400


def test_an_armed_plate_on_the_nearer_bank_sends_him_elsewhere(monkeypatch):
    macro, state = _in_river(monkeypatch, RIVER, wet=lambda x, y: -400 < x < 100)
    dressed = macro._snapshot

    def with_plates():
        obs, *rest = dressed()
        return {**obs, "traps": [{"id": k, "name": "SpikeTrap", "x": 130.0, "y": 100.0 * k, "disabled": False}
                                 for k in range(-9, 10)]}, *rest

    macro._snapshot = with_plates
    macro.obs = lambda: with_plates()[0]
    macro.leave_lava(timeout=8)
    assert max(x for _, x, _ in state["trail"]) < 30 and state["pos"][0] < -400


def test_he_stops_when_a_screen_opens_on_the_way(monkeypatch):
    macro, state = _in_river(monkeypatch, RIVER, wet=lambda x, y: -400 < x < 100)
    dressed = macro._snapshot

    def with_screen():
        obs, *rest = dressed()
        return {**obs, "screens": ["Dialog"] if obs["hero"]["x"] > 40 else []}, *rest

    macro._snapshot = with_screen
    macro.obs = lambda: with_screen()[0]
    assert not macro.leave_lava()
    assert state["pos"][0] < 100


def test_without_a_map_or_a_visible_tile_he_does_not_guess(monkeypatch):
    macro, state = _in_river(monkeypatch, RIVER, wet=lambda x, y: True)
    macro._geometry_view = lambda obs: (None, None)
    assert not macro.leave_lava()
    assert state["pos"] == [0.0, 0.0]


@pytest.mark.parametrize("reached, lava, called", [(False, True, 1), (False, False, 0), (None, True, 0), (True, True, 0)])
def test_a_planned_walk_that_fails_in_lava_leaves_it(monkeypatch, reached, lava, called):
    macro, _ = _in_river(monkeypatch, RIVER, wet=lambda x, y: lava)
    left = []
    macro._planned_walk = lambda *a, **k: reached
    macro.leave_lava = lambda *a, **k: left.append(1)
    assert macro._walk_geometry(1, 2, 3, 4) is reached
    assert len(left) == called


def test_a_talk_that_ends_in_lava_does_not_leave_him_there(monkeypatch):
    macro, *_ = _talk_fixture(monkeypatch, lambda p: False)
    macro.walk_to = lambda *a, **k: False
    left = []
    macro.leave_lava = lambda *a, **k: left.append(1)
    assert not macro.talk_to(370001, 0.0, 0.0, timeout=12)
    assert left


def test_a_far_character_gets_the_time_the_way_takes(monkeypatch):
    macro, pos, _, _ = _talk_fixture(monkeypatch, lambda p: False)
    pos.append((900.0, 0.0))
    caps = []
    macro.walk_to = lambda x, y, radius=None, timeout=None, until=None: caps.append(timeout) or False
    macro.leave_lava = lambda *a, **k: True
    macro.talk_to(370001, 0.0, 0.0, timeout=12)
    assert caps[0] == pytest.approx(6.0, abs=0.1)


def _left_in_lava():
    return {"room": {"name": "B_Test", "depth": 19, "combat": False, "exitsUnlocked": False}, "screens": [],
            "hero": {"x": 0.0, "y": 0.0, "hp": 50, "maxHp": 100, "lava": True}, "enemies": [],
            "doors": [{"lit": False, "x": 900.0, "y": 0.0}]}


def test_the_run_loop_does_not_wait_in_lava(monkeypatch, tmp_path):
    left = []
    _run_loop_on(monkeypatch, tmp_path, [(k, _left_in_lava()) for k in range(5)],
                 macro={"leave_lava": lambda *a, **k: left.append(1) or True})
    assert left


def test_the_run_loop_goes_on_if_he_cannot_get_out(monkeypatch, tmp_path):
    scene = _left_in_lava()
    scene["room"]["exitsUnlocked"], scene["doors"][0]["lit"] = True, True
    doors = []
    _run_loop_on(monkeypatch, tmp_path, [(k, scene) for k in range(5)],
                 macro={"leave_lava": lambda *a, **k: False, "take_door": lambda *a, **k: doors.append(1)})
    assert doors
