"""Synthetic fixtures for the offline room geometry reader."""

import json
import struct

import pytest

from scripts import room_geometry as geometry


def _string(value):
    if value is None:
        return b"\0"
    raw = value.encode()
    return struct.pack("<BI", 1, len(raw)) + raw


def _placement_bytes(object_id, name, *, angle=0, scale=1, points=(), collision=True):
    # Include a linked ID, two groups and a post-group string to exercise
    # variable-length fields before XY. These values are invented.
    prefix = struct.pack("<B11xfII6xB4x", 1, angle, 1, 999, collision)
    groups = (
        struct.pack("<14xII", 2, 17) + _string("Dummy group")
        + struct.pack("<I", 19) + _string(None)
    )
    position = struct.pack("<IHff", object_id, 0, 40, 96)
    vertices = b"".join(struct.pack("<ff", *vertex) for vertex in points)
    # Draw angle is intentionally different from the collision body angle.
    transform = struct.pack("<ffI", 0, 1, len(points)) + vertices + struct.pack("<ff20x", scale, 180)
    return (
        prefix + _string("Label") + groups + _string("Post-group tag") + bytes(12)
        + position + _string(name) + transform
    )


def _room_bytes(*records):
    return struct.pack("<4sII", b"SGB1", 12, len(records)) + b"".join(records)


def test_placements_read_coordinates_angle_scale_and_overrides():
    points = ((0, 0), (2, 0), (0, 1))
    data = _room_bytes(
        _placement_bytes(123, "DummyWall", angle=90, scale=2, points=points),
        b"\0",
        _placement_bytes(124, "DummyDecal", collision=False),
    )
    wall, decal = geometry.parse_placements(data)

    assert wall == geometry.Placement(123, "DummyWall", 40, 96, points, 2, 90, True)
    assert decal == geometry.Placement(124, "DummyDecal", 40, 96, (), 1, 0, False)
    vertices = geometry.world_polygon(wall, {"RotateGeometry": True, "Scale": 0.5})
    for actual, expected in zip(vertices, ((40, 96), (40, 98), (39, 96)), strict=True):
        assert actual == pytest.approx(expected)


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
          Thing = { Tallness = 100.0 }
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
    ))

    assert definitions["DummyChild"]["Graphic"] == r"Tilesets\Dummy\Wall"
    assert definitions["DummyChild"]["Tallness"] == 100
    result = geometry.build_geometry("DummyRoom", placements, definitions)
    assert result["blocking_polygons"] == [
        {"id": 1, "kind": "DummyChild", "vertices": [(40, 96), (50, 96), (40, 106)]}
    ]
    assert [item["id"] for item in result["gap_polygons"]] == [6]
    room = geometry._AuditRoom(result, placements)
    assert room.blockers(42, 98) == {"DummyChild"}
    assert room.blockers(48, 104) == set()


def test_visible_door_alignment_requires_same_y_and_consistent_x():
    placements = geometry.parse_placements(_room_bytes(_placement_bytes(42, "DummyDoor")))
    empty_map = {"blocking_polygons": []}
    room = geometry._AuditRoom(empty_map, placements)

    assert room.door_alignment([{"id": 42, "x": 40.04, "y": 95.96}]) == ("canonical", None)
    assert room.door_alignment([{"id": 42, "x": 120, "y": 96}]) == ("mirror_inferred", 160)
    assert room.door_alignment([{"id": 42, "x": 120, "y": 110}]) is None
    assert room.door_alignment([{"id": 51, "x": 120, "y": 96}]) is None


def test_cli_writes_geometry_and_png_from_synthetic_files(tmp_path, monkeypatch):
    content = tmp_path / "content"
    maps = content / "macOS/Maps"
    obstacles = content / "Game/Obstacles"
    maps.mkdir(parents=True)
    obstacles.mkdir(parents=True)
    (maps / "DummyRoom.thing_bin").write_bytes(
        _room_bytes(_placement_bytes(6, "DummyWall", points=((0, 0), (4, 0), (0, 4))))
    )
    (obstacles / "dummy.sjson").write_text('{ Obstacles = [{ Name = "DummyWall" Thing = {} }] }')
    log = tmp_path / "sample.jsonl"
    log.write_text(json.dumps({
        "k": "obs", "d": {"obs": {"room": {"name": "DummyRoom"}, "hero": {"x": 44, "y": 98}}},
    }) + "\n")
    output = tmp_path / "geometry"
    monkeypatch.setattr(geometry, "GEOMETRY_DIR", output)

    geometry.main(["DummyRoom", "--content", str(content), "--log", str(log)])

    result = json.loads((output / "DummyRoom.json").read_text())
    assert result["coordinates"] == "bridge_world_xy"
    assert result["blocking_polygons"][0]["vertices"] == [[40, 96], [44, 96], [40, 100]]
    assert (output / "DummyRoom.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
