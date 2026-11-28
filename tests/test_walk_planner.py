import math

from agent.macro import planner
from agent.macro.driver import Macro


def rectangle(left, top, right, bottom):
    return {"vertices": [(left, top), (right, top), (right, bottom), (left, bottom)]}


def room(*walls, gaps=(), elevated=()):
    return planner.RoomGrid({"blocking_polygons": walls, "gap_polygons": gaps,
                             "elevated_polygons": elevated, "anchors": {"9": [100, 200]}})


def assert_clear(grid, start, legs):
    assert legs
    for leg in legs:
        assert not grid.cells.intersection(planner.crossed_cells(start, leg.point))
        start = leg.point


def test_walks_around_an_l_and_a_table():
    start, door = (0, 0), (400, 0)
    for grid in (room(rectangle(120, -80, 160, 50), rectangle(160, 20, 275, 50)),
                 room(rectangle(150, -35, 250, 35))):
        assert grid.cells.intersection(planner.crossed_cells(start, door))
        legs = grid.plan(start, door, 35)
        assert_clear(grid, start, legs)
        assert math.dist(legs[-1].point, door) <= 35
        assert len(legs) > 1


def test_narrow_corridor_requests_fallback():
    grid = room(rectangle(-1000, -400, 1500, -12), rectangle(-1000, 12, 1500, 400))
    assert grid.plan((0, 0), (400, 0), 30) is None


def test_uses_directed_dash_only_when_it_beats_the_walk():
    grid = room(gaps=[rectangle(100, -2000, 200, 2000)])
    start, landing, target = (0, 0), (300, 0), (425, 0)
    grid.dashes = [(start, landing)]
    assert grid.plan(start, target, 35, allow_dash=False) is None
    assert grid.plan(target, start, 35) is None
    legs = grid.plan(start, target, 35)
    assert planner.Leg(landing, start) in legs
    assert grid.plan(start, target, 35, [(300, 0, 50)]) is None


def test_observed_lip_dash_can_start_inside_bad_static_geometry():
    grid = room(gaps=[rectangle(0, -2000, 200, 2000)])
    start, landing = (25, 0), (300, 0)
    grid.dashes = [(start, landing)]
    legs = grid.plan(start, (450, 0), 35)
    assert legs[0] == planner.Leg(landing, start)
    assert grid.plan((55, 0), (450, 0), 35) is None


def test_live_pot_and_trap_change_the_route():
    grid = room(rectangle(-1000, -1000, -900, -900))
    start, target = (0, 0), (800, 0)
    obs = {"traps": [{"name": "SpikeTrap", "x": 300, "y": 0},
                     {"name": "SpikeTrap", "x": 600, "y": 0, "disabled": True}],
           "breakables": [{"name": "BreakablePot", "x": 600, "y": 0},
                          {"name": "TartarusGhost01", "x": 700, "y": 0}]}
    zones = planner.live_zones(obs)
    assert len(zones) == 2
    assert grid.plan(start, target, 35) == [planner.Leg(target)]
    legs = grid.plan(start, target, 35, zones)
    assert len(legs) > 1
    for leg in legs:
        for x, y, radius in zones:
            assert planner.walkgraph._segment_gap((x, y), start, leg.point) > radius
        start = leg.point


def test_approaches_a_door_with_a_blocked_centre_and_ignores_elevation():
    grid = room(rectangle(390, -100, 430, 100), elevated=[rectangle(80, -200, 250, 200)])
    legs = grid.plan((0, 0), (410, 0), 120, approach=True)
    assert_clear(grid, (0, 0), legs)
    assert math.dist(legs[-1].point, (410, 0)) <= 120


def test_reflects_on_visible_door_and_remembers_alignment():
    grid = room(rectangle(120, -80, 160, 50))
    assert grid.alignment([]) == (False, None)
    aligned = grid.alignment([{"id": 9, "x": 400, "y": 200}])
    assert aligned == (True, 500)
    assert grid.alignment([], aligned) == aligned
    assert planner.transform((420, 0), aligned[1]) == (80, 0)


def test_macro_uses_geometry_only_when_it_is_available(monkeypatch):
    grid = room(rectangle(150, -35, 250, 35))
    macro = Macro(None, None, None)
    position = [(0, 0)]
    macro.obs = lambda: {"room": {"name": "TestRoom"},
                         "doors": [{"id": 9, "x": 100, "y": 200}],
                         "hero": dict(zip(("x", "y"), position[-1]))}
    calls = []

    def walk(x, y, **kwargs):
        calls.append((x, y, kwargs))
        position.append((x, y))
        return True

    macro.walk_to = walk
    monkeypatch.setattr(planner, "load", lambda _: grid)
    assert macro.walk_with_detours(400, 0, radius=35, timeout=10)
    assert len(calls) >= 2
    assert_clear(grid, position[0], [planner.Leg(point) for point in position[1:]])

    position[:] = [(0, 0)]
    calls.clear()
    monkeypatch.setattr(planner, "load", lambda _: None)
    assert macro.walk_with_detours(400, 0, radius=35, timeout=10)
    assert calls == [(400, 0, {"radius": 35, "timeout": 10})]


def test_macro_replays_lip_dash_only_with_clear_live_landing(monkeypatch):
    from agent.macro import driver

    applied = []
    taps = []

    class Controller:
        apply = staticmethod(applied.append)

        def tap(self, key, hold_s):
            taps.append((key, hold_s))

    macro = Macro(None, Controller(), None)
    obs = {"room": {"name": "TestRoom", "biome": "Tartarus"},
           "hero": {"x": 25, "y": 0}}
    macro.obs = lambda: obs
    monkeypatch.setattr(driver, "_wait", lambda _: None)

    # The live hazard lies past the recorded landing, within base dash reach.
    obs["traps"] = [{"name": "SpikeTrap", "x": 410, "y": 0}]
    macro.dash_towards(310, 0, takeoff=(25, 0))
    assert taps == applied == []
    obs["traps"].clear()
    macro.dash_towards(310, 0, takeoff=(25, 0))
    assert taps == [("dash", 0.06)]
    assert applied[0].movement == "right"
    assert applied[-1].movement is None


def test_prepared_raster_round_trips(tmp_path):
    import json

    grid = room(rectangle(-100, -190, -65, -160), rectangle(40, 55, 80, 110))
    data = dict(grid.geometry, room="TestRoom", planner_raster=grid.export_raster())
    (tmp_path / "TestRoom.json").write_text(json.dumps(data))
    loaded = planner.load("TestRoom", tmp_path)
    assert loaded.cells == grid.cells
    assert loaded.solid == grid.solid
