import pytest

from agent.macro import planner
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


def test_a_combat08b_routes_from_stall_with_static_map(tmp_path):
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
    assert sum(leg.takeoff is not None for leg in route) == 1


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
