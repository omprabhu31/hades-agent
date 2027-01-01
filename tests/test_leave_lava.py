"""Out of the lava a walk ended in (handoff 300: live122, B_Combat06)."""
import math

import pytest

from agent.macro import planner
from test_macro_walk_detours import FAKE_WALL, _plate_world, _run_loop_on, _talk_fixture


def _in_river(monkeypatch, polygon, *, wet, walls=(), speed=1, pace=(305.0, 540.0)):
    macro, state = _plate_world(monkeypatch, speed=speed, rate=540, captures_every=1 / 60, transport=0.034,
                                plate=(0, 0), traps=False)
    monkeypatch.setattr("agent.macro.driver.time.time", lambda: FAKE_WALL)

    class Pace:
        """Lava slows him, as measured live (handoff 424)."""
        def __rmul__(self, direction):
            return direction * speed * pace[not wet(*state["pos"])]

    state["rate"] = Pace()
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


def _time_in_lava(monkeypatch, **options):
    macro, state = _in_river(monkeypatch, RIVER, wet=lambda x, y: -400 < x < 100, **options)
    assert macro.leave_lava()
    return next(t for t, x, _ in state["trail"] if not -400 < x < 100), state


def test_he_holds_the_key_out_of_the_lava(monkeypatch):
    """In live159 a pulse and a settle at a time took 4.3 s and 80 HP for some 70 units."""
    taken, state = _time_in_lava(monkeypatch)
    assert taken < 100 / 305 + 0.15  # one press, and the look before it
    assert state["pos"][0] < 200
    monkeypatch.setattr("agent.macro.driver.LAVA_HOLD_LEAST", math.inf)
    pulsed, _ = _time_in_lava(monkeypatch)
    assert pulsed > 2 * taken


@pytest.mark.parametrize("walk", [{}, {"lava_walk": ((-300.0, 300.0), 1)}])  # plain, or off its crossing's corridor
def test_any_walk_that_finds_him_in_lava_holds_the_key_out_of_it(monkeypatch, walk):
    macro, state = _in_river(monkeypatch, RIVER, wet=lambda x, y: -400 < x < 100)
    macro.walk_to(300.0, 0.0, radius=20, timeout=3, **walk)
    assert next(t for t, x, _ in state["trail"] if x >= 100) < 100 / 305 + 0.15


def _presses(macro, state):
    """[from, to, where the key went up] of every press."""
    presses, apply = [], macro.c.apply

    def logged(action):
        if action.movement is not None and (not presses or presses[-1][1] is not None):
            presses.append([state["clock"], None, None])
        elif action.movement is None and presses and presses[-1][1] is None:
            presses[-1][1:] = state["clock"], state["pos"][0]
        apply(action)

    macro.c.apply = logged
    return presses


def _dressed(macro, change):
    shown = macro._snapshot
    macro._snapshot = lambda: (lambda obs, *rest: ({**obs, **change(obs)}, *rest))(*shown())
    macro.obs = lambda: macro._snapshot()[0]


@pytest.mark.parametrize("speed, pace", [(1, (305.0, 540.0)), (1, (430.0, 756.0)), (3, (305.0, 540.0))])
@pytest.mark.parametrize("danger", ["pool", "plate", "wall"])
def test_before_a_second_pool_a_plate_or_a_wall_he_stops_in_time(monkeypatch, danger, speed, pace):
    """Also with the fastest boons, and at the speed of training."""
    at = 170 if speed == 1 else 320

    def wet(x, y):
        return -400 < x < 100 or danger == "pool" and at < x < 900

    wall = [(at, -700), (at + 30, -700), (at + 30, 700), (at, 700)]
    macro, state = _in_river(monkeypatch, RIVER, wet=wet, pace=pace, speed=speed, walls=[wall] if danger == "wall" else [])
    if danger == "pool":
        grid = planner.RoomGrid({"room": "B_Test", "gap_polygons": [], "blocking_polygons": [], "lava_polygons": [
            {"id": 1, "vertices": RIVER}, {"id": 2, "vertices": [(at, -900), (900, -900), (900, 900), (at, 900)]}]})
        macro._geometry_view = lambda obs: (grid, None)
    if danger == "plate":
        _dressed(macro, lambda obs: {"traps": [{"id": 1, "name": "SpikeTrap", "x": at + 110.0, "y": 0.0, "disabled": False}]})
    presses = _presses(macro, state)
    macro.leave_lava(timeout=6)
    assert 100 < state["pos"][0] and max(x for _, x, _ in state["trail"]) < at
    assert presses[0][2] < 100  # he lets go in the lava, and comes out in shorter steps


def test_a_plate_that_shows_up_on_the_way_ends_the_hold(monkeypatch):
    macro, state = _in_river(monkeypatch, [(-900, -900), (400, -900), (400, 900), (-900, 900)],
                             wet=lambda x, y: -900 < x < 400)
    presses = _presses(macro, state)
    _dressed(macro, lambda obs: {"traps": [{"id": k, "name": "SpikeTrap", "x": 330.0, "y": 100.0 * k, "disabled": False}
                                           for k in range(-9, 10)] if obs["hero"]["x"] > 30 else []})
    macro.leave_lava(timeout=2)
    assert presses[0][2] < 30 + 305 * 0.1


@pytest.mark.parametrize("change", [{"screens": ["Dialog"]}, {"room": {"name": "B_Test", "combat": True}}])
def test_a_screen_or_a_fight_ends_the_hold_of_any_walk(monkeypatch, change):
    macro, state = _in_river(monkeypatch, [(-900, -900), (400, -900), (400, 900), (-900, 900)],
                             wet=lambda x, y: -900 < x < 400)
    presses = _presses(macro, state)
    _dressed(macro, lambda obs: change if obs["hero"]["x"] > 40 else {})
    macro.walk_to(600.0, 0.0, timeout=1)
    assert presses[0][2] < 40 + 305 * 0.1


def test_a_crossing_ends_on_its_landing_not_behind_it(monkeypatch):
    macro, state = _in_river(monkeypatch, [(-400, -900), (100, -900), (100, 900), (-400, 900)],
                             wet=lambda x, y: -400 < x < 100, pace=(430.0, 430.0))  # the slow lasts a little longer
    assert macro.walk_to(103.0, 0.0, radius=15, timeout=3, lava_walk=((0.0, 0.0), 1))
    assert abs(state["pos"][0] - 103) <= 16


def test_the_hold_ends_when_no_new_frame_comes(monkeypatch):
    macro, state = _in_river(monkeypatch, RIVER, wet=lambda x, y: -400 < x < 100)
    shown, kept = macro._snapshot, []

    def stuck():
        if state["clock"] < 0.25 or not kept:
            kept[:] = [shown()]
        return kept[0] if state["clock"] < 1.0 else shown()

    macro._snapshot = stuck
    macro.obs = lambda: stuck()[0]
    presses = _presses(macro, state)
    macro.leave_lava(timeout=2)
    assert presses[0][1] < 0.25 + 0.12


@pytest.mark.parametrize("speed", [1, 3])
def test_at_any_game_speed_he_lets_go_just_after_the_edge(monkeypatch, speed):
    macro, state = _in_river(monkeypatch, RIVER, wet=lambda x, y: -400 < x < 100, speed=speed)
    presses = _presses(macro, state)
    assert macro.leave_lava()
    assert 100 < presses[0][2] < 100 + 540 * speed * 0.1 and len(presses) <= 2  # a pulse for the last bit


def test_tiles_without_a_map_say_nothing_about_walls(monkeypatch):
    macro, state = _in_river(monkeypatch, RIVER, wet=lambda x, y: x < 140)
    macro._geometry_view = lambda obs: (None, None)
    _dressed(macro, lambda obs: {"traps": [{"id": 1, "name": "LavaTile", "x": 0.0, "y": 0.0}]})
    presses = _presses(macro, state)
    macro.leave_lava(timeout=2)
    assert presses and max(b - a for a, b, _ in presses if b) < 0.06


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
    macro, state = _in_river(monkeypatch, [(-600, -900), (400, -900), (400, 900), (-600, 900)],
                             wet=lambda x, y: -600 < x < 400)
    dressed = macro._snapshot

    def with_screen():
        obs, *rest = dressed()
        return {**obs, "screens": ["Dialog"] if obs["hero"]["x"] > 40 else []}, *rest

    macro._snapshot = with_screen
    macro.obs = lambda: with_screen()[0]
    assert not macro.leave_lava()
    assert state["pos"][0] < 40 + 305 * 0.1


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
