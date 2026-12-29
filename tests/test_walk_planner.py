import math
import time

import pytest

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


def test_polygon_intersection_skips_disjoint_edges_but_keeps_inside_and_touch(monkeypatch):
    wall = rectangle(0, 0, 100, 100)
    grid = room(wall)
    intersect = planner.segments_intersect
    checked = []

    def count(a, b, c, d):
        checked.append((c, d))
        return intersect(a, b, c, d)

    monkeypatch.setattr(planner, "segments_intersect", count)
    assert list(grid._intersecting_polygons((50, 50), (60, 50))) == [wall]
    assert checked == []
    assert list(grid._intersecting_polygons((80, 50), (100, 50))) == [wall]
    assert checked == [((100, 0), (100, 100))]


def test_lava_clearance_measures_only_edges_within_the_limit(monkeypatch):
    lava = rectangle(0, 0, 100, 100)
    grid = planner.RoomGrid({"blocking_polygons": [], "gap_polygons": [], "lava_polygons": [lava]})
    gap = planner.segment_gap
    checked = []

    def count(a, b, c, d):
        checked.append((c, d))
        return gap(a, b, c, d)

    monkeypatch.setattr(planner, "segment_gap", count)
    assert grid.lava_clearance((110, 30), (110, 60), 20) == 10
    assert checked == [((100, 0), (100, 100))]
    assert grid.lava_clearance((50, 30), (50, 60), 20) == 0
    assert grid.lava_clearance((110, 30), (110, 60), 5) == 5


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


def test_approaches_embedded_pickup_and_ignores_elevation():
    grid = room(rectangle(390, -100, 430, 100), elevated=[rectangle(80, -200, 250, 200)])
    route = grid.plan((0, 0), (410, 0), 120, approach=True)
    assert_clear(grid, (0, 0), route)
    assert grid.arrived(route[-1].point, (410, 0), 120)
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

    obs["traps"] = [{"name": "SpikeTrap", "x": 295, "y": 0}]
    macro.dash_towards(310, 0, takeoff=(25, 0))
    assert taps == applied == []
    obs["traps"].clear()
    grid = room(rectangle(380, -100, 405, 100), gaps=[rectangle(100, -100, 200, 100)])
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
    door = 0, 0
    mesh = dict(rectangle(-40, -40, 10, 40), kind="TartarusDoor03b", position=door)
    grid = room(mesh, rectangle(20, -300, 70, 300))
    for start in ((400, 0), (200, 0)):
        legs = grid.plan(start, door, 240, approach=True, door=True)
        assert legs
        end = legs[-1].point
        assert math.dist(end, door) <= 240
        assert grid.has_sight(end, door, door=True)
        assert end[0] < 20


def test_door_fallback_presses_at_legacy_distance_without_sight(monkeypatch):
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

    events = []
    macro.walk_to = failed_walk
    macro.walk_planned = lambda *_a, **_k: events.append("trail")
    macro.interact = lambda: events.append("press")
    assert macro.take_door() == door
    assert events == ["press"]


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
                       {"name": "BlastCubeFused", "x": 800, "y": 100, "fusing": True}],
        "enemies": [{"name": "BloodMine", "x": 650, "y": 0},
                    {"name": "ImpulseMine", "x": 750, "y": 0},
                    {"name": "ImpulseMine", "x": 850, "y": 0, "disabled": True}],
    })
    assert set(zones) == {(250, 0, 150), (800, 100, 450), (750, 0, 450)}  # the small mine is none (273)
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


def test_replay_rejects_door_plan_end_without_sight():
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


def test_embedded_door_ignores_its_two_meshes_but_keeps_other_walls():
    target = (20, 0)
    rear = dict(rectangle(0, -100, 90, 100), kind="TartarusDoor03b", position=target)
    front = dict(rectangle(-25, -100, -10, 100), kind="TartarusDoor03", position=(-15, 0))
    other = dict(rectangle(100, -100, 125, 100), kind="TartarusDoor03", position=(110, 0))
    grid = room(rear, front, other)
    assert grid.has_sight((-100, 0), target, door=True)
    assert not grid.has_sight((-100, 0), target)
    assert not grid.has_sight((200, 0), target, door=True)
    legs = grid.plan((-400, 0), target, 240, approach=True, door=True)
    assert_clear(grid, (-400, 0), legs)
    assert grid.arrived(legs[-1].point, target, 240, door=True)

    gap = rectangle(-50, -100, -30, 100)
    assert not room(rear, front, gaps=(gap,)).has_sight((-100, 0), target, door=True)


def test_stale_recorded_door_approach_does_not_shrink_arrival(monkeypatch):
    from agent.macro import driver

    door = {"id": 9, "x": 100, "y": 200, "lit": True}
    base = room(rectangle(90, 190, 110, 210))
    grid = planner.RoomGrid(dict(base.geometry, door_approaches={"9": [(100, 200), (100, 100)]}))
    macro = Macro(None, None, None)
    macro.obs = lambda: {"room": {"name": "TestRoom"}, "doors": [door], "hero": {"x": 100, "y": 300}}
    monkeypatch.setattr(driver, "choose_door", lambda _: door)
    monkeypatch.setattr(planner, "load", lambda _: grid)
    events = []
    macro.walk_to = lambda *a, **k: events.append("walk")
    macro.interact = lambda: events.append("press")
    assert macro.take_door() == door
    assert events == ["press"]


@pytest.mark.parametrize("operation", ["door", "pickup"])
def test_failed_geometry_keeps_legacy_sequence_and_budgets(monkeypatch, operation):
    from agent.macro import driver

    door = {"id": 9, "x": 100, "y": 200, "lit": True}
    grid = room(rectangle(90, 190, 110, 210))
    monkeypatch.setattr(grid, "plan", lambda *a, **k: None)
    monkeypatch.setattr(driver, "choose_door", lambda _: door)

    def run(geometry):
        monkeypatch.setattr(planner, "load", lambda _: geometry)
        macro = Macro(None, None, None)
        position = [(500, 200)]
        macro.obs = lambda: {"room": {"name": "TestRoom", "biome": "Tartarus"}, "doors": [door],
                             "hero": dict(zip(("x", "y"), position[-1]))}
        calls = []

        def record(kind, *args, **kwargs):
            calls.append((kind, args, kwargs))
            if (kind == "walk" and kwargs["timeout"] == 3) or kind == "trail":
                position.append((200, 200))
                return True
            return False

        macro.walk_to = lambda *a, **k: record("walk", *a, **k)
        macro.walk_planned = lambda *a, **k: record("trail", *a, **k)
        macro.dash_towards = lambda *a: record("dash", *a)
        macro.interact = lambda: record("press")
        assert macro.take_door() == door if operation == "door" else macro.walk_with_detours(100, 200, 110)
        return calls

    expected = run(None)
    assert [call[0] for call in expected] == (["walk", "dash", "walk", "press"]
                                               if operation == "door" else ["walk", "trail"])
    assert run(grid) == expected


def test_legacy_dash_uses_known_landing_even_with_polygon_on_ray(monkeypatch):
    from agent.macro import driver
    from types import SimpleNamespace

    events = []
    macro = Macro(None, SimpleNamespace(apply=lambda _: None, tap=lambda *a, **k: events.append(a)), None)
    macro.obs = lambda: {"room": {"name": "TestRoom"}, "hero": {"x": 0, "y": 0},
                         "doors": [{"id": 9, "x": 100, "y": 200}]}
    grid = room(rectangle(100, -100, 200, 100))
    monkeypatch.setattr(planner, "load", lambda _: grid)
    monkeypatch.setattr(driver, "_wait", lambda _: None)
    macro._known_landing = lambda *_: True
    macro.dash_towards(300, 0)
    assert events == [("dash",)]


def test_planned_dash_ignores_only_target_door_meshes(monkeypatch):
    from agent.macro import driver
    from types import SimpleNamespace

    events = []
    door = (280, 0)
    mesh = dict(rectangle(240, -40, 250, 40), kind="TartarusDoor03", position=(245, 0))
    grid = room(mesh, gaps=[rectangle(100, -100, 200, 100)])
    macro = Macro(None, SimpleNamespace(apply=lambda _: None, tap=lambda *a, **k: events.append(a)), None)
    macro.obs = lambda: {"room": {"name": "TestRoom", "biome": "Tartarus"}, "hero": {"x": 0, "y": 0},
                         "doors": [{"id": 9, "x": 100, "y": 200}]}
    monkeypatch.setattr(planner, "load", lambda _: grid)
    monkeypatch.setattr(driver, "_wait", lambda _: None)
    macro.dash_towards(325, 0, takeoff=(0, 0))
    assert not events
    macro.dash_towards(325, 0, takeoff=(0, 0), door_target=door)
    assert events == [("dash",)]


def _stalling_leg(monkeypatch, start_clock):
    """A route of two legs; the first walks 50 units, the second makes no progress."""
    from agent.macro import driver

    grid = room(rectangle(-100, -100, -50, -50))
    macro = Macro(None, None, None)
    position = [(0, 0)]
    clock = [start_clock]
    macro.obs = lambda: {"room": {"name": "TestRoom"}, "hero": dict(zip(("x", "y"), position[-1])),
                         "doors": [{"id": 9, "x": 100, "y": 200}]}
    monkeypatch.setattr(planner, "load", lambda _: grid)
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])
    searches = []

    def plan(start, *_args, **_kwargs):
        searches.append(start)
        return [planner.Leg((50, 0)), planner.Leg((400, 0))]

    def walk(x, y, *, timeout, **_kwargs):
        if (x, y) == (50, 0):
            position.append((50, 0))
            clock[0] += 1.0
            return True
        clock[0] += timeout  # the second leg uses its whole budget and does not move
        return False

    monkeypatch.setattr(grid, "plan", plan)
    macro.walk_to = walk
    return macro, clock, searches


def test_final_leg_cut_short_by_the_deadline_does_not_blacklist(monkeypatch):
    # Antigravity, review of 72c4b89: the first leg uses the budget, the last
    # leg starts with 0.5 s left and cannot move; the target must stay plannable.
    macro, clock, searches = _stalling_leg(monkeypatch, 0.0)
    assert not macro._walk_geometry(400, 0, 35, 1.5)
    assert len(searches) == 1
    assert not macro._walk_geometry(400, 0, 35, clock[0] + 10)
    assert len(searches) == 2


def test_stalled_leg_with_budget_still_blacklists(monkeypatch):
    # The same stall with a leg budget of at least 2 s is a real failure: the
    # next call in the visit goes straight to the fallbacks.
    # deadline 30: a full 6 s leg; deadline 6 (use_interactable's budget): the
    # 5 s leg runs to the deadline, which is still a stall (review of 1d17368).
    for deadline in (30, 6):
        macro, clock, searches = _stalling_leg(monkeypatch, 0.0)
        assert not macro._walk_geometry(400, 0, 35, deadline)
        assert macro._walk_geometry(400, 0, 35, clock[0] + 30) is False
        assert len(searches) == 1


def test_geometry_timeout_with_progress_can_retry_in_same_visit(monkeypatch):
    from agent.macro import driver

    grid = room(rectangle(-100, -100, -50, -50))
    macro = Macro(None, None, None)
    position = [(0, 0)]
    clock = [0.0]
    macro.obs = lambda: {"room": {"name": "TestRoom"}, "hero": dict(zip(("x", "y"), position[-1])),
                         "doors": [{"id": 9, "x": 100, "y": 200}]}
    monkeypatch.setattr(planner, "load", lambda _: grid)
    monkeypatch.setattr(driver.time, "monotonic", lambda: clock[0])

    def walk(*_args, timeout, **_kwargs):
        x, y = position[-1]
        position.append((x + 50, y))
        clock[0] += timeout
        return False

    macro.walk_to = walk
    assert not macro._walk_geometry(400, 0, 35, 1)
    assert not macro._walk_geometry(400, 0, 35, 2)
    assert position[-1] == (100, 0)


def test_replay_counts_archived_exit_and_trail_through_door_occlusion():
    from collections import Counter, defaultdict
    from scripts.validate_walk_planner import Replay

    grid = room(rectangle(20, -100, 70, 100))
    doors = [{"id": 9, "x": 100, "y": 200}, {"id": 10, "x": 0, "y": 0, "lit": True}]
    rows = [dict(xy=(x, 0), time=i, hud=True, screen=False, combat=False, zones=(), picks=[],
                 interactables=[], house_exits=[], doors=doors, poisoned=False, exit=i == 2)
            for i, x in enumerate((400, 115, 110))]
    replay = Replay.__new__(Replay)
    replay.stats = defaultdict(Counter)
    replay.times = defaultdict(list)
    replay.plots = {}
    replay.door_misses = set()
    replay.grid = lambda *_args: grid
    replay.replay("TestRoom", rows)
    counts = replay.stats["TestRoom"]
    assert counts["successful_trails"] == 1
    assert counts["confirmed_exits_in_range"] == counts["confirmed_exits"] == 1


@pytest.mark.parametrize("room_name,reward", [("TestRoom", "Boon"), ("A_Boss01", "BiomeExit")])
def test_door_walk_closes_in_before_pressing_from_outside_the_use_range(monkeypatch, room_name, reward):
    # Live032 (A_Combat09): the planner stopped 213 units from a lit door
    # because a 240 arrival radius was met with clear sight, and the game
    # refused every press there (also at 182; accepted at 129).
    from agent.macro import driver

    door = {"id": 9, "x": 100, "y": 200, "lit": True, "reward": reward}
    grid = room(rectangle(900, 900, 950, 950))
    macro = Macro(None, None, None)
    position = [(100, 413)]
    macro.obs = lambda: {"room": {"name": room_name}, "doors": [door],
                         "hero": dict(zip(("x", "y"), position[-1]))}
    monkeypatch.setattr(driver, "choose_door", lambda _: door)
    monkeypatch.setattr(planner, "load", lambda _: grid)
    events = []

    def walk(x, y, radius=None, **_k):
        assert radius == driver.DOOR_WALK_RADIUS
        events.append("walk")
        position.append((100, 300))
        return True

    macro.walk_to = walk
    macro.interact = lambda: events.append(("press", math.dist(position[-1], (100, 200))))
    assert macro.take_door() == door
    assert events[0] == "walk" and events[-1] == ("press", 100)


@pytest.mark.parametrize("room_name, reward, pressed", [
    ("A_PostBoss01", "Story", False),      # no map to rule out the Well and Pool
    ("A_Boss01", "BiomeExit", True),
    ("A_Combat05", "Boon", False),         # an ordinary door: no far press (review of 0d99100)
])
def test_door_last_resort_press_when_every_approach_ends_short(monkeypatch, room_name, reward, pressed):
    # Live032 observed the stairs accept a press at 394. In a post-boss room
    # the aligned map is needed to rule out use targets missing from the bridge.
    from agent.macro import driver
    door = {"id": 430000, "x": 0.0, "y": 0.0, "lit": True, "reward": reward}
    macro = Macro(None, None, None)
    macro.obs = lambda: {"room": {"name": room_name, "depth": 15, "biome": "Tartarus"},
                         "doors": [door], "hero": {"x": 394.0, "y": 0.0}}
    monkeypatch.setattr(driver, "choose_door", lambda _: door)
    monkeypatch.setattr(planner, "load", lambda _: None)
    monkeypatch.setattr(driver, "DOOR_DASHES", 0)
    macro.walk_to = lambda *a, **k: False
    macro.walk_planned = lambda *a, **k: False
    presses = []
    macro.interact = lambda: presses.append(True)
    assert (macro.take_door(budget=60) == door) is pressed
    assert presses == ([True] if pressed else [])


def test_far_door_press_is_capped_per_visit(monkeypatch):
    # The cap applies to any region exit, including outside post-boss rooms.
    from agent.macro import driver
    door = {"id": 430000, "x": 0.0, "y": 0.0, "lit": True, "reward": "BiomeExit"}
    macro = Macro(None, None, None)
    macro.obs = lambda: {"room": {"name": "A_Boss01", "depth": 15, "biome": "Tartarus"},
                         "doors": [door], "hero": {"x": 394.0, "y": 0.0}}
    monkeypatch.setattr(driver, "choose_door", lambda _: door)
    monkeypatch.setattr(planner, "load", lambda _: None)
    monkeypatch.setattr(driver, "DOOR_DASHES", 0)
    macro.walk_to = lambda *a, **k: False
    macro.walk_planned = lambda *a, **k: False
    presses = []
    macro.interact = lambda: presses.append(True)
    results = [macro.take_door(budget=60) for _ in range(4)]
    assert presses == [True] * driver.MAX_FAR_PRESSES
    assert results[driver.MAX_FAR_PRESSES:] == [None] * (4 - driver.MAX_FAR_PRESSES)
    macro.new_visit()
    assert macro.take_door(budget=60) == door


def test_shop_route_through_front_passage_keeps_shade_clearance():
    # The narrow passage has hero-width clearance, but no full raster cell
    # clearance. The unconstrained route can reach the back of the ware.
    grid = room(rectangle(40, 35, 215, 90), rectangle(40, 150, 215, 230),
                rectangle(240, 75, 275, 120))
    start, ware = (-12.5, 112.5), (275, 25)

    def front(p):
        return p[1] >= 100

    def goal(p):
        return math.dist(p, ware) >= 51

    # Keep the goal in the prompt band and every leg on the customer side.
    legs = grid.plan(start, ware, 97, allow_dash=False, approach=True,
                     narrow=True, walk_ok=front, goal_ok=goal)
    assert legs and all(front(leg.point) for leg in legs)
    assert 51 <= math.dist(legs[-1].point, ware) <= 97
    for leg in legs:
        assert grid.terrain_step_clear(start, leg.point)
        start = leg.point


def test_shop_entrance_miss_does_not_blacklist_geometry():
    grid = room(rectangle(-50, -50, 50, 50))
    macro = Macro.__new__(Macro)
    hero = {"x": 0, "y": 0}
    macro.obs = lambda: {"room": {"name": "A_PreBoss01"}, "hero": hero}
    macro._geometry_view = lambda obs: (grid, None)

    def walk(x, y, **kwargs):
        hero.update(x=x, y=y)
        return True

    macro.walk_to = walk
    deadline = time.monotonic() + 2
    assert not macro._walk_geometry(400, 0, 100, deadline, retry=True)
    assert not macro._geometry_failures
    hero.update(x=100)
    assert macro._walk_geometry(400, 0, 100, deadline, retry=True)
