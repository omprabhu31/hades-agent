import time
from types import SimpleNamespace

import pytest

from agent.macro import driver, planner
from scripts import room_geometry, validate_walk_planner


def rectangle(x0, y0, x1, y1):
    return {"vertices": [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]}


def test_authored_exit_and_pot_align_without_a_log():
    def placement(identifier, name, x, y):
        return room_geometry.Placement(identifier, name, x, y, (), 1, 0, False)

    placements = [
        placement(1, "TartarusDoor03", 100, 0),
        placement(2, "TartarusDoor03b", 125, 0),
        placement(3, "BreakableElysium", 150, 20),
        placement(4, "HeroStart", 20, 10),
        placement(5, "HeroEnd", 75, 20),
    ]
    geometry = room_geometry.build_geometry("A_Test", placements, {})
    room_geometry.add_navigation_landmarks(geometry, placements)
    grid = planner.RoomGrid(geometry)
    assert grid.anchors == {2: (125, 0)}
    assert geometry["entrances"] == [(75, 20)]
    assert grid.alignment([{"id": 2, "x": 125, "y": 0}]) == (True, None)
    assert grid.alignment([], breakables=[
        {"id": 3, "name": "BreakableElysium", "x": 50, "y": 20}
    ]) == (True, 200)


@pytest.mark.parametrize(("far_wall", "closed", "expected"), [
    (900, True, True), (740, True, False), (900, False, False),
])
def test_static_gap_requires_enclosed_floor_throughout_landing_span(far_wall, closed, expected):
    walls = [
        rectangle(0, 0, far_wall, 40), rectangle(0, 260, far_wall, 300),
        rectangle(far_wall - 40, 0, far_wall, 300),
    ]
    if closed:
        walls.append(rectangle(0, 0, 40, 300))
    geometry = dict(blocking_polygons=walls, gap_polygons=[rectangle(400, 30, 525, 270)])
    geometry["gap_floor"] = validate_walk_planner.enclosed_floor(planner.RoomGrid(geometry))
    grid = planner.RoomGrid(geometry)
    # Eastward takeoff has a nominal landing on the far bank in all cases.
    # The smaller room runs out of hero clearance before the longest landing.
    start = (337.5, 137.5)
    links = grid._static_gap_links(planner.cell_at(*start))
    assert any(leg.point[1] == pytest.approx(start[1]) and leg.point[0] > start[0]
               for _, leg, _ in links) is expected
    if expected:
        route = grid.plan(start, (700, 137.5), 35, approach=True)
        assert sum(leg.takeoff is not None for leg in route) == 1


@pytest.mark.parametrize("offset", [-12, 0], ids=["offset-takeoff", "off-nominal-landing"])
def test_static_gap_dispatch_and_route_following(monkeypatch, offset):
    launch = (337.5, 137.5)
    target = (750, launch[1])
    walls = [rectangle(0, 0, 900, 40), rectangle(0, 260, 900, 300),
             rectangle(860, 0, 900, 300), rectangle(0, 0, 40, 300)]
    geometry = dict(room="A_Test", blocking_polygons=walls, gap_polygons=[rectangle(400, 30, 540, 270)])
    geometry["gap_floor"] = validate_walk_planner.enclosed_floor(planner.RoomGrid(geometry))
    grid = planner.RoomGrid(geometry)
    dash = next(leg for _, leg, _ in grid._static_gap_links(planner.cell_at(*launch))
                if leg.point[1] == launch[1] and leg.point[0] > launch[0])
    hero = (launch[0] + offset, launch[1])
    landing = dash.point if offset else (launch[0] + 245, launch[1])
    events, planned_from = [], []
    real_plan = grid.plan

    def plan(start, target, radius, zones, **options):
        planned_from.append(start)
        if len(planned_from) == 1:
            return [planner.Leg(launch), dash, planner.Leg(target)]
        return real_plan(start, target, radius, zones, **options)

    def walk(x, y, *, radius, **kwargs):
        nonlocal hero
        if (x, y) == launch and radius >= abs(offset):
            return True  # ordinary waypoint tolerance stops short
        events.append(("walk", (x, y)))
        hero = x, y
        return True

    def tap(key, **kwargs):
        nonlocal hero
        events.append((key, hero))
        hero = landing

    macro = driver.Macro(None, None, None)
    macro.c = SimpleNamespace(apply=lambda action: None, tap=tap)
    macro.obs = lambda: {"room": {"name": "A_Test", "biome": "Tartarus"},
                         "hero": dict(zip(("x", "y"), hero))}
    monkeypatch.setattr(macro, "_ensure_safe", lambda: None)
    monkeypatch.setattr(macro, "_geometry_view", lambda obs: (grid, None))
    monkeypatch.setattr(macro, "walk_to", walk)
    monkeypatch.setattr(grid, "plan", plan)
    monkeypatch.setattr(driver, "_wait", lambda _: None)

    reached = macro._walk_geometry(*target, 30, time.monotonic() + 5)
    expected = [("walk", launch)] if offset else []
    assert events == [*expected, ("dash", launch), ("walk", target)]
    assert reached
    assert planned_from == [(launch[0] + offset, launch[1]), landing]


def test_a_combat08b_prefers_the_walk_from_stall(tmp_path, monkeypatch):
    content = room_geometry.GAME_CONTENT
    if not (content / "macOS/Maps/A_Combat08B.thing_bin").is_file():
        pytest.skip("requires the installed macOS A_Combat08B map")

    report = validate_walk_planner.build_static(content, tmp_path, ["A_Combat08B.thing_bin"])
    assert report["counts"] == {"A": 1}
    grid = planner.load("A_Combat08B", tmp_path)
    assert grid.alignment([{"id": 430009, "x": 4186.1, "y": 7617.4}]) == (True, None)
    start, target = (4806, 8017), (4186, 7617)
    radius = validate_walk_planner.DOOR_WALK_RADIUS
    route = grid.plan(start, target, radius, approach=True, door=True)
    assert validate_walk_planner.reached_by_plan(grid, start, target, radius, route, door=True)
    assert all(leg.takeoff is None for leg in route)
    here = start
    for index, leg in enumerate(route):
        assert grid.walk_clear(here, leg.point, escape=index == 0)
        here = leg.point

    # If a walk is unavailable, the static candidate is still usable.
    fallback = next(grid._plan(start, target, radius, (), allow_dash=True, approach=True,
                               door=True, tight=False, static_gaps=True))
    assert validate_walk_planner.reached_by_plan(grid, start, target, radius, fallback, door=True)
    dash, = [leg for leg in fallback if leg.takeoff is not None]
    sent = []
    macro = driver.Macro(None, None, None)
    macro.c = SimpleNamespace(apply=lambda action: sent.append(action.movement),
                              tap=lambda key, **kwargs: sent.append(key))
    macro.obs = lambda: {"room": {"name": "A_Combat08B", "biome": "Tartarus"},
                         "hero": dict(zip(("x", "y"), dash.takeoff)),
                         "doors": [{"id": 430009, "x": 4186.1, "y": 7617.4}]}
    monkeypatch.setattr(macro, "_ensure_safe", lambda: None)
    monkeypatch.setattr(macro, "_geometry_view", lambda obs: (grid, None))
    monkeypatch.setattr(driver, "_wait", lambda _: None)
    assert macro.dash_towards(*dash.point, takeoff=dash.takeoff, door_target=target,
                             static_view=(("A_Combat08B", None), None))
    assert sent == ["up_left", "dash", None]


def test_log_merge_keeps_static_anchors_and_adds_observed_links(tmp_path, monkeypatch):
    room = "A_Test"
    geometry = room_geometry.build_geometry(room, [], {})
    geometry["anchors"] = {1: (100, 100)}
    geometry["gap_floor"] = [[2, 3, 3]]
    validate_walk_planner.write_map(tmp_path, room, geometry)
    door = room_geometry.Placement(2, "ObservedDoor", 110, 100, (), 1, 0, False)
    monkeypatch.setattr(room_geometry, "load_definitions", lambda _: {})
    monkeypatch.setattr(room_geometry, "_load_room", lambda *_: (geometry, [door]))
    crossing = ((100, 200), (400, 200))
    monkeypatch.setattr(validate_walk_planner, "observed_dashes",
                        lambda *args: [(*crossing, True)])

    replay = validate_walk_planner.Replay(tmp_path, tmp_path, static_rooms={room})
    replay.prepare(room, [{"doors": [{"id": 2, "x": 110, "y": 100}]}])
    replay.save()

    grid = planner.load(room, tmp_path)
    assert grid.anchors == {1: [100, 100], 2: [110, 100]}
    assert grid.geometry["gap_floor"] == [[2, 3, 3]]
    assert grid.dashes == [crossing]
