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


def test_observed_lip_dash_rejects_a_blocked_takeoff():
    grid = room(gaps=[rectangle(0, -2000, 200, 2000)])
    start, landing = (25, 0), (300, 0)
    grid.dashes = [(start, landing)]
    legs = grid.plan(start, (450, 0), 35)
    assert legs is None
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


def test_rejects_a_door_position_inside_solid_and_ignores_elevation():
    grid = room(rectangle(390, -100, 430, 100), elevated=[rectangle(80, -200, 250, 200)])
    assert grid.plan((0, 0), (410, 0), 120, approach=True) is None
    assert grid.plan((0, 0), (300, 0), 35, approach=True) == [planner.Leg((300, 0))]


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
           "hero": {"x": 25, "y": 0}, "doors": [{"id": 9, "x": 100, "y": 200}]}
    macro.obs = lambda: obs
    grid = room(gaps=[rectangle(100, -100, 200, 100)])
    monkeypatch.setattr(planner, "load", lambda _: grid)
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


def test_arrival_radius_cannot_stop_on_the_far_side_of_a_wall():
    grid = room(rectangle(20, -100, 70, 100))
    door = 0, 0
    for start in ((400, 0), (200, 0)):
        legs = grid.plan(start, door, 240, approach=True)
        assert legs
        end = legs[-1].point
        assert math.dist(end, door) <= 240
        assert grid.has_sight(end, door)


def test_door_falls_back_until_it_has_sight(monkeypatch):
    from agent.macro import driver

    grid = room(rectangle(20, -100, 70, 100))
    macro = Macro(None, None, None)
    door = {"x": 0, "y": 0, "lit": True}
    position = [(400, 0)]
    macro.obs = lambda: {"room": {"name": "TestRoom"}, "hero": dict(zip(("x", "y"), position[-1])),
                         "doors": [{"id": 9, "x": 100, "y": 200}, door]}
    monkeypatch.setattr(driver, "choose_door", lambda _: door)
    monkeypatch.setattr(planner, "load", lambda _: grid)

    def failed_walk(*_args, **_kwargs):
        position.append((253, 0))
        return False

    def fallback(*_args, **_kwargs):
        events.append("trail")
        position.append((-70, 0))
        return True

    events = []
    macro.walk_to = failed_walk
    macro.walk_planned = fallback
    macro.interact = lambda: events.append("press")
    assert macro.take_door() == door
    assert events == ["trail", "press"]


def test_final_leg_uses_interaction_range_and_sight(monkeypatch):
    grid = room(rectangle(20, -100, 70, 100))
    macro = Macro(None, None, None)
    position = [(-400, 0)]
    monkeypatch.setattr(planner, "load", lambda _: grid)
    macro.obs = lambda: {"room": {"name": "TestRoom"}, "hero": dict(zip(("x", "y"), position[-1])),
                         "doors": [{"id": 9, "x": 100, "y": 200}]}

    def walk(x, y, *, radius, timeout, until):
        assert x < 0 and radius <= 240
        position.append((-200, 0))
        assert until(macro.obs())
        return True

    macro.walk_to = walk
    assert macro.walk_with_detours(0, 0, radius=240)


def test_lava_and_active_blasts_get_graph_clearance():
    zones = planner.live_zones({
        "traps": [{"name": "LavaTile", "x": 250, "y": 0}],
        "breakables": [{"name": "BlastCubeFused", "x": 550, "y": 0},
                       {"name": "BlastCube", "x": 800, "y": 100}],
        "enemies": [{"name": "BloodMine", "x": 650, "y": 0},
                    {"name": "ImpulseMine", "x": 750, "y": 0},
                    {"name": "ImpulseMine", "x": 850, "y": 0, "disabled": True}],
    })
    assert set(zones) == {(250, 0, 150), (550, 0, 450), (650, 0, 450), (750, 0, 450)}
    grid = room(rectangle(-1000, -1000, -900, -900))
    start = (-300, 0)
    legs = grid.plan(start, (1350, 0), 35, zones, approach=True)
    assert legs and len(legs) > 1
    for leg in legs:
        assert grid.walk_clear(start, leg.point, zones)
        start = leg.point


def test_visible_lane_rows_are_planner_obstacles_only():
    names = ("SawTrap", "SpearTrap", "ArcherTrap", "SpikeCube", "DartTrapEmitter")
    for name in names:
        obs = {"traps": [{"name": name, "x": 0, "y": 0, "angle": 0}]}
        grid = room(rectangle(-1000, -1000, -900, -900))
        x = 120 if name == "SpikeCube" else 400
        start, target = (x, -400), (x, 400)
        zones = planner.live_zones(obs)
        legs = grid.plan(start, target, 35, zones)
        assert legs and len(legs) > 1
        assert planner.walkgraph.trap_zones(obs) == []
        assert planner.walkgraph.hazard_cells(obs) == set()
        obs["traps"][0].pop("angle")
        assert planner.live_zones(obs)[0][:2] == (0, 0)
        obs["traps"][0]["disabled"] = True
        assert planner.live_zones(obs) == []


def test_dash_observations_require_a_gap_and_runtime_rejects_the_wall(monkeypatch):
    from agent.macro import driver
    from scripts.validate_walk_planner import observed_dashes

    wall = rectangle(100, -2000, 200, 2000)
    a, b = (0, 0), (300, 0)
    grid = room(wall, gaps=[rectangle(220, -2000, 255, 2000)])
    grid.dashes = [(a, b)]
    # Single combat dash that crosses an occupied cell and lands free.
    rows = [dict(xy=(x, 0), frame=f, time=f * 0.05, fire=None if not f else 1,
                 hp=100, combat=True) for f, x in enumerate((0, 100, 200, 300, 300))]
    assert not list(observed_dashes(grid, rows, None))
    assert grid.plan(a, (450, 0), 35) is None

    obs = {"room": {"name": "TestRoom", "biome": "Tartarus"},
           "hero": {"x": 0, "y": 0}, "doors": [{"id": 9, "x": 100, "y": 200}]}
    macro = Macro(None, None, None)
    macro.obs = lambda: obs
    monkeypatch.setattr(planner, "load", lambda _: grid)
    monkeypatch.setattr(driver, "_wait", lambda _: None)
    macro.dash_towards(*b, takeoff=a)  # the controller must never be used


def test_failed_geometry_target_is_remembered_until_new_visit(monkeypatch):
    import time

    grid = room(rectangle(20, -100, 70, 100))
    macro = Macro(None, None, None)
    macro.obs = lambda: {"room": {"name": "TestRoom"}, "hero": {"x": 400, "y": 0},
                         "doors": [{"id": 9, "x": 100, "y": 200}]}
    attempts = []
    monkeypatch.setattr(planner, "load", lambda _: grid)
    monkeypatch.setattr(grid, "plan", lambda *a, **k: attempts.append(a))
    for radius in (240, 120):
        macro._walk_geometry(0, 0, radius, time.monotonic() + 5)
    assert len(attempts) == 1
    macro.new_visit()
    macro._walk_geometry(0, 0, 240, time.monotonic() + 5)
    assert len(attempts) == 2


def test_corner_overshoot_replans_from_the_actual_stop(monkeypatch):
    import time

    grid = room(rectangle(25, 25, 90, 90))
    macro = Macro(None, None, None)
    position = [(-65, 140)]
    corner, target = (-12.5, -12.5), (140, -12.5)
    # Pass within 15 of the corner but stop in the blocked cell below it.
    overshoot = (-12.5, 1)
    macro.obs = lambda: {"room": {"name": "TestRoom"}, "hero": dict(zip(("x", "y"), position[-1])),
                         "doors": [{"id": 9, "x": 100, "y": 200}]}
    searches = []
    monkeypatch.setattr(planner, "load", lambda _: grid)

    def plan(start, *_args, **_kwargs):
        searches.append(start)
        return [planner.Leg(corner), planner.Leg(target)] if len(searches) == 1 else None

    def walk(x, y, **_kwargs):
        assert (x, y) == corner
        position.append(overshoot)
        return True

    monkeypatch.setattr(grid, "plan", plan)
    macro.walk_to = walk
    assert not macro._walk_geometry(*target, 20, time.monotonic() + 5)
    assert searches == [position[0], overshoot]


def test_replay_rejects_door_plan_end_without_sight(tmp_path):
    from scripts.validate_walk_planner import Replay

    grid = room(rectangle(20, -100, 70, 100))
    rows = [dict(xy=(400, 0), time=0, hud=True, screen=False, combat=False, zones=(), picks=[],
                 interactables=[], house_exits=[], doors=[{"id": 9, "x": 100, "y": 200},
                 {"id": 10, "x": 0, "y": 0, "lit": True}], poisoned=False)]
    replay = Replay.__new__(Replay)
    from collections import Counter, defaultdict
    replay.stats = defaultdict(Counter)
    replay.times = defaultdict(list)
    replay.door_misses = set()
    replay.grid = lambda *_args: grid
    grid.plan = lambda *_args, **_kwargs: [planner.Leg((237.5, 12.5))]
    replay.replay("TestRoom", rows)
    assert replay.stats["TestRoom"]["routed"] == 0


def test_preview_colours_dash_separately(tmp_path):
    import struct
    import zlib
    from scripts.validate_walk_planner import write_plot

    png = tmp_path / "route.png"
    grid = room(gaps=[rectangle(100, -50, 200, 50)])
    write_plot(png, grid, [(-100, 0)], (400, 0), [planner.Leg((300, 0), (0, 0)), planner.Leg((400, 0))])
    data = png.read_bytes()
    offset = 8
    while data[offset + 4:offset + 8] != b"IDAT":
        offset += 12 + struct.unpack_from(">I", data, offset)[0]
    size = struct.unpack_from(">I", data, offset)[0]
    rgb = zlib.decompress(data[offset + 8:offset + 8 + size])
    assert bytes((205, 144, 255)) in rgb
    assert bytes((244, 98, 94)) in rgb


def test_dash_export_needs_an_out_of_combat_crossing_or_repeat_visit(monkeypatch):
    from collections import defaultdict
    from scripts import validate_walk_planner as validation

    a, b = (0, 0), (300, 0)
    grid = room(gaps=[rectangle(100, -100, 200, 100)])
    replay = validation.Replay.__new__(validation.Replay)
    replay.grid = lambda *args: grid
    replay.dash_evidence = defaultdict(list)
    replay.lip_dashes = defaultdict(list)  # db0ce28's preparation path
    replay.dashes = defaultdict(dict)
    monkeypatch.setattr(validation, "observed_dashes", lambda *args: [(a, b, False)])
    rows = [{"doors": [{"id": 9, "x": 100, "y": 200}]}]
    replay.prepare("TestRoom", rows)
    assert not replay.dashes["TestRoom"]
    replay.prepare("TestRoom", rows)
    assert list(replay.dashes["TestRoom"].values()) == [(a, b)]

    monkeypatch.setattr(validation, "observed_dashes", lambda *args: [(a, b, True)])
    replay.prepare("OtherRoom", rows)
    assert list(replay.dashes["OtherRoom"].values()) == [(a, b)]


def test_dash_gap_boundary_graze_is_not_a_crossing():
    from scripts.validate_walk_planner import observed_dashes

    grid = room(gaps=[rectangle(100, 0, 200, 100)])
    rows = [dict(xy=(x, 0), frame=f, time=f * 0.05, fire=None if not f else 1,
                 hp=100, combat=False) for f, x in enumerate((0, 100, 200, 300, 300))]
    assert not list(observed_dashes(grid, rows, None))


def test_embedded_door_can_use_a_confirmed_approach_without_accepting_the_far_side(monkeypatch):
    from collections import defaultdict
    from agent.macro import driver
    from scripts.validate_walk_planner import Replay

    grid = room(rectangle(0, -100, 90, 100))
    door = {"id": 10, "x": 20, "y": 0, "lit": True}
    anchor = {"id": 9, "x": 100, "y": 200}
    approach = (-75, 0)
    rows = [dict(xy=approach, exit=True, combat=False, hud=True, screen=False, fire=None,
                 doors=[door, anchor])]
    replay = Replay.__new__(Replay)
    replay.grid = lambda *_args: grid
    replay.dash_evidence = defaultdict(list)
    replay.lip_dashes = defaultdict(list)
    replay.prepare("TestRoom", rows)

    macro = Macro(None, None, None)
    position = [(175, 0)]
    events = []
    macro.obs = lambda: {"room": {"name": "TestRoom"}, "hero": dict(zip(("x", "y"), position[-1])),
                         "doors": [door, anchor]}
    monkeypatch.setattr(driver, "choose_door", lambda _: door)
    monkeypatch.setattr(planner, "load", lambda _: grid)

    def route(x, y, radius, deadline):
        assert (x, y) == approach
        assert radius == 25
        events.append("approach")
        position.append(approach)
        return True

    macro._walk_geometry = route
    macro.interact = lambda: events.append("press")
    assert macro.take_door() == door
    assert events == ["approach", "press"]
