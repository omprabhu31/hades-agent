"""Synthetic fixtures for the offline room geometry reader."""

import json
import struct
import zlib

import pytest

from scripts import room_geometry as geometry


def _string(value):
    if value is None:
        return b"\0"
    raw = value.encode()
    return struct.pack("<BI", 1, len(raw)) + raw


def _placement_bytes(
    object_id, name, *, x=40, y=96, angle=0, scale=1, points=(), collision=True,
    flip_horizontal=False, flip_vertical=False, offset_z=0, attach_to_id=0,
):
    # Include a linked ID, two groups and a post-group string to exercise
    # variable-length fields before XY. These values are invented.
    prefix = struct.pack("<B11xfIIi2xB4x", 1, angle, 1, 999, attach_to_id, collision)
    groups = (
        struct.pack("<12xBBII", flip_horizontal, flip_vertical, 2, 17) + _string("Dummy group")
        + struct.pack("<I", 19) + _string(None)
    )
    position = struct.pack("<IHff", object_id, 0, x, y)
    vertices = b"".join(struct.pack("<ff", *vertex) for vertex in points)
    # SkewAngle is deliberately different from the collision body Angle.
    transform = (
        struct.pack("<ffI", offset_z, 1, len(points)) + vertices + struct.pack("<ff20x", scale, 180)
    )
    return (
        prefix + _string("Label") + groups + _string("Post-group tag") + bytes(12)
        + position + _string(name) + transform
    )


def _room_bytes(*records):
    return struct.pack("<4sII", b"SGB1", 12, len(records)) + b"".join(records)


@pytest.mark.parametrize(("horizontal", "vertical", "expected"), [
    (False, False, ((40, 96), (40, 94), (41, 96))),
    (True, False, ((40, 96), (40, 98), (41, 96))),
    (False, True, ((40, 96), (40, 94), (39, 96))),
    (True, True, ((40, 96), (40, 98), (39, 96))),
])
def test_placements_read_coordinates_angle_scale_and_overrides(horizontal, vertical, expected):
    points = ((0, 0), (2, 0), (0, 1))
    data = _room_bytes(
        _placement_bytes(
            123, "DummyWall", angle=90, scale=2, points=points,
            flip_horizontal=horizontal, flip_vertical=vertical, offset_z=25.5, attach_to_id=124,
        ),
        b"\0",
        _placement_bytes(124, "DummyDecal", collision=False),
    )
    wall, decal = geometry.parse_placements(data)

    assert wall == geometry.Placement(
        123, "DummyWall", 40, 96, points, 2, 90, True,
        flip_horizontal=horizontal, flip_vertical=vertical, offset_z=25.5, attach_to_id=124,
        groups=("Dummy group", ""),
    )
    assert decal == geometry.Placement(124, "DummyDecal", 40, 96, (), 1, 0, False, groups=("Dummy group", ""))
    vertices = geometry.world_polygon(wall, {"RotateGeometry": True, "Scale": 0.5})
    for actual, target in zip(vertices, expected, strict=True):
        assert actual == pytest.approx(target)


@pytest.mark.parametrize("damage", ["magic", "truncation", "trailing data"])
def test_format_errors_do_not_return_a_partial_map(damage):
    data = _room_bytes(_placement_bytes(123, "DummyWall"))
    if damage == "magic":
        data = b"????" + data[4:]
    elif damage == "truncation":
        data = data[:-6]
    else:
        data += b"\0"
    with pytest.raises(geometry.GeometryFormatError):
        geometry.parse_placements(data)


def test_sjson_inheritance_and_export_filtering():
    source = r'''
    {
      Obstacles = [
        {
          Name = "DummyWall"
          Thing = {
            Graphic = "Tilesets\Dummy\Wall"
            StopsUnits = true
            Points = [{ X = 0 Y = 0 }, { X = 10 Y = 0 }, { X = 0 Y = 10 }]
          }
        }
        // The child retains the footprint and gets its own property.
        {
          Name = "DummyChild"
          InheritFrom = "DummyWall"
          Thing = { Tallness = 100.0 StopsProjectiles = false }
        }
        {
          Name = "DummyRaised"
          InheritFrom = "DummyWall"
          MaxCollisionZ = 200
          Thing = { OffsetZ = 25 }
          Life = { ProjectilesAlwaysPenetrate = true }
        }
        {
          Name = "DummyInheritedRaised"
          InheritFrom = "DummyRaised"
        }
        {
          Name = "DummyFloor"
          InheritFrom = "DummyWall"
          Thing = { StopsUnits = false }
        }
        {
          Name = "DummyNoPoints"
          InheritFrom = "DummyWall"
          Thing = { ClearPoints = true }
        }
        {
          Name = "DummyWeb"
          InheritFrom = "DummyWall"
          Life = { DieOnCollision = true }
        }
        {
          Name = "_Impassable_Tile64IsoUnitsOnly_Short"
          InheritFrom = "DummyWall"
          Thing = { Tallness = 1, Invisible = true }
        }
      ]
    }
    '''
    parsed = geometry.parse_sjson(source)
    definitions = geometry.resolve_definitions({item["Name"]: item for item in parsed["Obstacles"]})
    placements = geometry.parse_placements(_room_bytes(
        _placement_bytes(1, "DummyChild"),
        _placement_bytes(2, "DummyFloor"),
        _placement_bytes(3, "DummyNoPoints"),
        _placement_bytes(4, "DummyWall", collision=False),
        _placement_bytes(5, "DummyWeb"),
        _placement_bytes(6, "_Impassable_Tile64IsoUnitsOnly_Short"),
        _placement_bytes(7, "DummySpawn"),
        _placement_bytes(8, "DummyWall", offset_z=150),
        _placement_bytes(9, "DummyWall", offset_z=150.5, attach_to_id=1),
        _placement_bytes(10, "DummyInheritedRaised", offset_z=175),
        _placement_bytes(11, "DummyInheritedRaised", offset_z=176),
    ))

    assert definitions["DummyChild"]["Graphic"] == r"Tilesets\Dummy\Wall"
    assert definitions["DummyChild"]["Tallness"] == 100
    result = geometry.build_geometry("DummyRoom", placements, definitions)
    blockers = result["blocking_polygons"]
    assert [item["id"] for item in blockers] == [1, 8, 10]
    assert blockers[0] == {"id": 1, "kind": "DummyChild",
                           "vertices": [(40, 96), (50, 96), (40, 106)], "stops_projectiles": False}
    assert blockers[1]["stops_projectiles"] is True
    assert blockers[2]["stops_projectiles"] is False
    assert blockers[1]["initial_z"] == 150
    assert blockers[2]["initial_z"] == 200
    elevated = result["elevated_polygons"]
    assert [item["id"] for item in elevated] == [9, 11]
    assert elevated[0]["initial_z"] == 150.5
    assert elevated[0]["max_collision_z"] == 150
    assert elevated[0]["attach_to_id"] == 1
    assert elevated[1]["max_collision_z"] == 200
    assert [item["id"] for item in result["gap_polygons"]] == [6]
    room = geometry._AuditRoom(result, placements)
    assert room.blockers(42, 98) == {"DummyChild", "DummyWall", "DummyInheritedRaised"}
    assert room.blockers(48, 104) == set()


def test_a_statue_stands_in_the_way_but_not_in_the_way_of_shots(tmp_path):
    """Elysium's spear statues are units, and other units leave no mark on the map (handoff 272)."""
    (tmp_path / "Units").mkdir()
    (tmp_path / "Obstacles").mkdir()
    (tmp_path / "Obstacles/dummy.sjson").write_text('{ Obstacles = [{ Name = "DummyWall" Thing = {} }] }')
    outline = "Points = [{ X = 100 Y = 0 }, { X = 0 Y = 50 }, { X = -100 Y = 0 }]"
    (tmp_path / "Units/Enemies.sjson").write_text(
        '{ Units = [{ Name = "Trap" Thing = { Tallness = 1 } }'
        ' { Name = "PhalanxTrap" InheritFrom = "Trap" Thing = { RotateGeometry = true ' + outline + ' } }'
        ' { Name = "DummyUnit" Thing = { ' + outline + ' } }] }')
    placements = geometry.parse_placements(_room_bytes(
        _placement_bytes(1, "PhalanxTrap", angle=90), _placement_bytes(2, "DummyUnit"),
        _placement_bytes(3, "PhalanxTrap", scale=2, flip_horizontal=True)))
    result = geometry.build_geometry("C_Dummy", placements, geometry.load_definitions(tmp_path / "Obstacles"))
    statue, mirrored = result["blocking_polygons"]
    assert statue["id"] == 1 and statue["stops_projectiles"] is False
    assert statue["vertices"] == [pytest.approx(point) for point in ((40, -4), (90, 96), (40, 196))]  # turned
    assert mirrored["vertices"] == [pytest.approx(point) for point in ((-160, 96), (40, 196), (240, 96))]


def test_visible_door_alignment_requires_same_y_and_consistent_x():
    placements = geometry.parse_placements(_room_bytes(
        _placement_bytes(42, "DummyDoor"), _placement_bytes(43, "DummyDoor", x=82, y=105),
    ))
    empty_map = {"blocking_polygons": []}
    room = geometry._AuditRoom(empty_map, placements)

    assert room.door_alignment([{"id": 42, "x": 40.04, "y": 95.96}]) == ("canonical", None)
    assert room.door_alignment([{"id": 42, "x": 120, "y": 96}]) == ("mirror_inferred", 160)
    assert room.door_alignment([{"id": 42, "x": 120, "y": 110}]) is None
    assert room.door_alignment([{"id": 51, "x": 120, "y": 96}]) is None
    assert room.door_alignment([
        {"id": 42, "x": 120.04, "y": 96}, {"id": 43, "x": 77.96, "y": 105},
    ]) == ("mirror_inferred", 160)
    assert room.door_alignment([
        {"id": 42, "x": 120, "y": 96}, {"id": 43, "x": 82, "y": 105},
    ]) == ("unaligned", None)


def test_audit_keeps_alignment_during_conflicting_door_frame(capsys):
    placements = geometry.parse_placements(_room_bytes(
        _placement_bytes(42, "DummyDoor"), _placement_bytes(43, "DummyDoor", x=82, y=105),
    ))
    room = "A_Combat01"
    data = {"blocking_polygons": [{"kind": "DummyWall", "vertices": [(45, 95), (53, 95), (45, 113)]}]}
    mirror_door = {"id": 42, "x": 120, "y": 96}
    observations = iter([
        ("test", room, (112, 100), [mirror_door, {"id": 43, "x": 78, "y": 105}]),
        ("test", room, (112, 104), [mirror_door, {"id": 43, "x": 75, "y": 105}]),
        ("test", "DeathArea", (200, 200), []),
    ])

    points, _ = geometry.audit_logs(observations, lambda _: (data, placements), room, audit_all=True)

    assert points == {(48, 100, True), (48, 104, True)}
    output = capsys.readouterr().out
    assert "Combat rooms:\ntest A_Combat01 0 / 2 / 2 (100.00% aligned)" in output
    assert "House rooms:\ntest DeathArea 0 / 0 / 1 (0.00% aligned)" in output
    assert "door 43 (75, 105) moved" in output


def test_cli_writes_geometry_and_png_from_synthetic_files(tmp_path, monkeypatch):
    content = tmp_path / "content"
    maps = content / "macOS/Maps"
    obstacles = content / "Game/Obstacles"
    maps.mkdir(parents=True)
    obstacles.mkdir(parents=True)
    (maps / "DummyRoom.thing_bin").write_bytes(
        _room_bytes(
            _placement_bytes(6, "DummyWall", points=((0, 0), (40, 0), (0, 40))),
            _placement_bytes(42, "DummyDoor", x=111, y=130),
        )
    )
    (obstacles / "dummy.sjson").write_text('{ Obstacles = [{ Name = "DummyWall" Thing = {} }] }')
    log = tmp_path / "sample.jsonl"
    log.write_text("".join(json.dumps({
        "padding": "x" * 150,
        "d": {"obs": {
            "room": {"name": "DummyRoom"}, "hero": {"x": x, "y": y},
            "doors": [{"id": 42, "x": 111, "y": 130}],
        }},
        "k": "obs",
    }) + "\n" for x, y in [(48, 104), (80, 120)]))
    output = tmp_path / "geometry"
    monkeypatch.setattr(geometry, "GEOMETRY_DIR", output)

    geometry.main(["DummyRoom", "--content", str(content), "--log", str(log)])

    result = json.loads((output / "DummyRoom.json").read_text())
    assert result["coordinates"] == "bridge_world_xy"
    assert result["blocking_polygons"][0]["vertices"] == [[40, 96], [80, 96], [40, 136]]
    png = (output / "DummyRoom.png").read_bytes()
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    width, height = struct.unpack_from(">II", png, 16)
    size, tag = struct.unpack_from(">I4s", png, 33)
    assert tag == b"IDAT"
    scanlines = zlib.decompress(png[41:41 + size])
    stride = width * 3 + 1
    assert len(scanlines) == height * stride
    colours = {
        scanlines[i:i + 3]
        for row in range(0, len(scanlines), stride)
        for i in range(row + 1, row + stride, 3)
    }
    assert {bytes(rgb) for rgb in [(103, 240, 191), (244, 98, 94), (255, 214, 79)]} <= colours


def test_a_statue_ends_no_shot_estimate_but_a_wall_does():
    """The Splitters' and ballistas' estimates run past a statue as they did before it was mapped."""
    from agent.macro import planner

    def grid(kind, stops):
        square = [[40, -20], [60, -20], [60, 20], [40, 20]]
        return planner.RoomGrid({"room": "C_Dummy", "gap_polygons": [], "blocking_polygons": [
            {"id": 1, "kind": kind, "vertices": square, "stops_projectiles": stops}]})

    assert not grid("PhalanxTrap", False).shot_stopped((0, 0), (100, 0))
    assert grid("ElysiumPillar", True).shot_stopped((0, 0), (100, 0))
    assert grid("TartarusPillarBase07", False).shot_stopped((0, 0), (100, 0))  # as before


def test_what_stops_a_snakestones_beam():
    """Worn pillars and what hangs on another object do not (handoff 320)."""
    from agent.macro import planner

    def stopped(kind, **more):
        square = [[40, -20], [60, -20], [60, 20], [40, 20]]
        return planner.RoomGrid({"room": "D_Dummy", "gap_polygons": [], "blocking_polygons": [
            {"id": 1, "kind": kind, "vertices": square, **more}]}).beam_stopped((0, 0), (100, 0))

    assert stopped("StyxPillar01") and stopped("StyxPillar01", stops_projectiles=True)
    assert not stopped("StyxPillar01", stops_projectiles=False)
    assert not stopped("StyxArch01", attach_to_id=7)
    assert not stopped("StyxDestructiblePillar") and not stopped("PhalanxTrap")


def test_he_does_not_walk_through_a_statue(monkeypatch):
    """What lets a shot by (above) still stops a walk."""
    from agent.macro import planner
    from agent.policy import HeuristicPolicy

    square = [[40, -20], [60, -20], [60, 20], [40, 20]]
    grid = planner.RoomGrid({"room": "C_Dummy", "gap_polygons": [], "blocking_polygons": [
        {"id": 1, "kind": "PhalanxTrap", "vertices": square, "stops_projectiles": False}]})
    policy = HeuristicPolicy()
    monkeypatch.setattr(policy._combat_approach, "terrain_view", lambda obs: (("x", 1), grid, (True, None)))
    assert not policy._walk_clears_walls({}, (0, 0), 1, 100)  # east, into it
    assert policy._walk_clears_walls({}, (0, 0), 5, 100)
    assert policy._projectile_wall_stop({}, (0, 0), 0.0, 100.0) == 100.0
