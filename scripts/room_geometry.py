"""Read the macOS SGB1 room format for offline geometry research.

The export is a static collision hypothesis. See docs/knowledge/room_geometry.md
for its validation and limits before using it in a planner.
"""

import argparse
from collections import Counter
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
import struct
import zlib

import numpy as np


GAME_CONTENT = (
    Path.home() / "Library/Application Support/Steam/steamapps/common/Hades"
    / "Game.macOS.app/Contents/Resources/Content"
)
GEOMETRY_DIR = Path("runtime/geometry")
DEFAULT_LOGS = [Path(f"runtime/logs/live{run}.jsonl") for run in ("029", "030")]
BRIDGE_TOLERANCE = 0.06  # The bridge rounds each coordinate to a tenth.
DEFAULT_MAX_COLLISION_Z = 150.0  # ObstacleData constructor in the installed build.
LAVA_TYPES = {"LavaTile", "LavaTileTriangle01", "LavaTileTriangle02"}
# Units that never move and that nobody walks through: Elysium's spear statues
# (handoff 272). Whether they stop shots is not known, so here they do not.
SOLID_UNITS = {"PhalanxTrap"}
GAP_TYPES = {
    "_Impassable_Tile64IsoUnitsOnly_Short",
    "_Impassable_Triangle01_UnitsOnly_Short",
    "_Impassable_Triangle02_UnitsOnly_Short",
}


class GeometryFormatError(ValueError):
    """The input does not match the supported room or definition format."""


class _BinaryReader:
    def __init__(self, data):
        self.data = data
        self.offset = 0

    def unpack(self, layout):
        values = struct.unpack_from("<" + layout, self.data, self.offset)
        self.skip(struct.calcsize("<" + layout))
        return values

    def skip(self, count):
        self.offset += count
        if self.offset > len(self.data):
            raise GeometryFormatError("field ends beyond the file")

    def string(self):
        present, = self.unpack("B")
        if present == 0:
            return ""
        if present != 1:
            raise GeometryFormatError(f"unexpected string marker {present}")
        length, = self.unpack("I")
        start = self.offset
        self.skip(length)
        value = self.data[start:self.offset].decode("utf-8")
        if value and not value.isprintable():
            raise GeometryFormatError("invalid placement string")
        return value


@dataclass(frozen=True)
class Placement:
    object_id: int
    name: str
    x: float
    y: float
    points: tuple
    scale: float
    angle: float
    collision: bool
    flip_horizontal: bool = False
    flip_vertical: bool = False
    offset_z: float = 0.0
    attach_to_id: int = 0
    groups: tuple[str, ...] = ()


def parse_placements(data):
    """Read complete placements or fail with the record and byte offset."""
    if not data.startswith(b"SGB1"):
        raise GeometryFormatError("expected SGB1 magic at byte 0")
    reader = _BinaryReader(data)
    try:
        reader.skip(4)
        start, count = reader.unpack("II")
        if start != 12:
            raise GeometryFormatError(f"unexpected placement offset {start}")
    except struct.error as exc:
        raise GeometryFormatError("truncated SGB1 header") from exc

    placements = []
    for index in range(count):
        start = reader.offset
        try:
            present, = reader.unpack("B")
            if present == 0:
                continue
            if present != 1:
                raise GeometryFormatError(f"unexpected placement marker {present}")
            reader.skip(11)
            angle, = reader.unpack("f")
            linked_count, = reader.unpack("I")
            reader.skip(4 * linked_count)
            attach_to_id, = reader.unpack("i")
            reader.skip(2)
            collision, = reader.unpack("B")
            if collision not in (0, 1):
                raise GeometryFormatError(f"unexpected collision flag {collision}")
            reader.skip(4)
            reader.string()  # Optional editor label.
            reader.skip(12)
            flip_horizontal, flip_vertical = reader.unpack("BB")
            if flip_horizontal not in (0, 1) or flip_vertical not in (0, 1):
                raise GeometryFormatError(f"unexpected flip flags {flip_horizontal}, {flip_vertical}")
            group_count, = reader.unpack("I")
            groups = []
            for _ in range(group_count):
                reader.skip(4)
                groups.append(reader.string())

            reader.string()
            reader.skip(12)
            object_id, _, x, y = reader.unpack("IHff")
            name = reader.string()

            offset_z, = reader.unpack("f")
            reader.skip(4)
            point_count, = reader.unpack("I")
            if point_count > (len(data) - reader.offset - 28) // 8:
                raise GeometryFormatError("point array ends beyond the file")
            points = tuple(reader.unpack("ff") for _ in range(point_count))
            scale, = reader.unpack("f")
            reader.skip(24)  # SkewAngle and other draw/light properties.
            if not all(map(math.isfinite, (x, y, scale, angle, offset_z))):
                raise GeometryFormatError("non-finite placement transform")
            placements.append(Placement(
                object_id, name, x, y, points, scale, angle, bool(collision),
                flip_horizontal=bool(flip_horizontal), flip_vertical=bool(flip_vertical),
                offset_z=offset_z, attach_to_id=attach_to_id, groups=tuple(groups),
            ))
        except (GeometryFormatError, struct.error, UnicodeError) as exc:
            raise GeometryFormatError(f"record {index} at 0x{start:x}: {exc}") from exc

    if reader.offset != len(data):
        raise GeometryFormatError(f"trailing data at 0x{reader.offset:x}")
    return placements


# SJSON uses unquoted keys, '=' and optional commas. Backslashes in asset
# identifiers are literal. Only keys read by the geometry extractor are used.
_SJSON_TOKEN = re.compile(
    r'\s+|//[^\n]*|/\*.*?\*/|[{}\[\]=,]|"(?:\\["\\]|[^"\n])*"|[^\s{}\[\]=,"]+',
    re.DOTALL,
)


def parse_sjson(source):
    """Read the SJSON subset used by the installed obstacle definitions."""
    offset = 0
    tokens = []
    while offset < len(source):
        match = _SJSON_TOKEN.match(source, offset)
        if not match:
            raise GeometryFormatError(f"invalid SJSON token at character {offset}")
        token = match.group()
        if not token.isspace() and not token.startswith(("//", "/*")) and token != ",":
            tokens.append(token)
        offset = match.end()

    def read_value():
        nonlocal index
        token = tokens[index]
        index += 1
        if token == "{":
            result = {}
            while tokens[index] != "}":
                key = tokens[index].strip('"')
                if tokens[index + 1] != "=":
                    raise GeometryFormatError(f"missing '=' after SJSON key {key}")
                index += 2
                result[key] = read_value()
            index += 1
            return result
        if token == "[":
            items = []
            while tokens[index] != "]":
                items.append(read_value())
            index += 1
            return items
        if token.startswith('"'):
            return token[1:-1]
        if token in ("true", "false"):
            return token == "true"
        if token in ("}", "]", "="):
            raise GeometryFormatError(f"unexpected SJSON token {token}")
        try:
            return float(token)
        except ValueError:
            return token

    index = 0
    try:
        result = read_value()
    except IndexError as exc:
        raise GeometryFormatError("truncated SJSON") from exc
    if index != len(tokens):
        raise GeometryFormatError("trailing SJSON tokens")
    return result


def resolve_definitions(definitions):
    """Resolve the inherited Thing fields that describe each obstacle."""
    resolved = {}

    def resolve(name, ancestors):
        if name in ancestors:
            raise GeometryFormatError(f"inheritance cycle at {name}")
        if name not in resolved:
            definition = definitions[name]
            parent = definition.get("InheritFrom")
            fields = resolve(parent, (*ancestors, name)).copy() if parent in definitions else {}
            own = definition.get("Thing", {})
            if own.get("ClearPoints"):
                fields.pop("Points", None)
            fields.update(own)
            if "MaxCollisionZ" in definition:
                fields["MaxCollisionZ"] = definition["MaxCollisionZ"]
            life = definition.get("Life", {})
            for key in ("DieOnCollision", "ProjectilesAlwaysPenetrate"):
                if key in life:
                    fields[key] = life[key]
            resolved[name] = fields
        return resolved[name]

    for name in definitions:
        resolve(name, ())
    return resolved


def load_definitions(directory):
    definitions = {}
    for path in sorted(directory.glob("*.sjson")):
        try:
            root = parse_sjson(path.read_text(encoding="utf-8-sig"))
        except GeometryFormatError as exc:
            raise GeometryFormatError(f"{path.name}: {exc}") from exc
        definitions.update((item["Name"], item) for item in root.get("Obstacles", []))
    if not definitions:
        raise GeometryFormatError(f"no obstacle definitions in {directory}")
    units = directory.parent / "Units/Enemies.sjson"
    if units.is_file():
        root = parse_sjson(units.read_text(encoding="utf-8-sig"))
        definitions.update((item["Name"], item) for item in root.get("Units", [])
                           if item["Name"] in LAVA_TYPES | SOLID_UNITS | {"Trap"})
    return resolve_definitions(definitions)


def world_polygon(placement, definition):
    """Project collision vertices into the placement's world XY plane."""
    points = placement.points or tuple((p["X"], p["Y"]) for p in definition.get("Points", ()))
    angle = math.radians(-placement.angle) if definition.get("RotateGeometry") else 0.0
    cosine, sine = math.cos(angle), math.sin(angle)
    scale = placement.scale * definition.get("Scale", 1.0)
    polygon = []
    for x, y in points:
        if placement.flip_horizontal:
            x = -x
        if placement.flip_vertical:
            y = -y
        polygon.append((
            placement.x + scale * (x * cosine - y * sine),
            placement.y + scale * (x * sine + y * cosine),
        ))
    return polygon


# Scripts/ObstacleData.lua defines these as ExitDoor and its authored
# descendants. Some placements join ExitDoors only at runtime.
EXIT_TYPES = {
    "ExitDoor", "TartarusDoor03b", "AsphodelBoat01b", "ElysiumExitDoor",
    "StyxDoor01", "TravelDoor03", "StyxWarpDoor", "TravelDoor01",
    "FinalBossExitDoor", "StyxWingDoor",
}


def add_navigation_landmarks(geometry, placements):
    geometry["starts"] = [(p.x, p.y) for p in placements if p.name == "HeroStart"]
    # RoomPresentation.lua, GatherRoomPresentationObjects selects the
    # HeroEnd closest to each HeroStart for the collision-disabled intro.
    ends = [(p.x, p.y) for p in sorted(placements, key=lambda p: p.object_id)
            if p.name == "HeroEnd"]
    geometry["entrances"] = [min(ends, key=lambda end: math.dist(start, end)) if ends else start
                             for start in geometry["starts"]]
    geometry["exits"] = {p.object_id: (p.x, p.y) for p in placements
                         if p.name in EXIT_TYPES or "ExitDoors" in p.groups}
    geometry.setdefault("anchors", {}).update(geometry["exits"])
    geometry["landmarks"] = {p.object_id: (p.name, p.x, p.y) for p in placements
                             if p.name.startswith("Breakable")}
    positions = {p.object_id: (p.x, p.y) for p in placements}
    for item in geometry["blocking_polygons"]:
        if "door" in item["kind"].lower():
            item["position"] = positions[item["id"]]


def build_geometry(room, placements, definitions):
    """Export candidate static footprints, with conservative gap labels."""
    geometry = {
        "room": room, "coordinates": "bridge_world_xy", "orientation": "unflipped",
        "status": "offline_candidates",
        "blocking_polygons": [], "gap_polygons": [], "elevated_polygons": [],
    }
    if room.startswith("B_"):
        geometry["lava_polygons"] = []
        geometry["anchors"] = {p.object_id: (p.x, p.y) for p in placements
                               if p.name.startswith("AsphodelBoat")}
        geometry["boat_interactions"] = {
            p.object_id: (p.x + (-1 if p.flip_horizontal else 1) * interact.get("OffsetX", 0),
                          p.y + (-1 if p.flip_vertical else 1) * interact.get("OffsetY", 0),
                          interact["Distance"])
            for p in placements if p.name == "AsphodelBoat01b"
            and "Distance" in (interact := definitions.get(p.name, {}).get("Interact", {}))
        }
        geometry["starts"] = [(p.x, p.y) for p in placements if p.name == "HeroStart"]
        geometry["landmarks"] = {p.object_id: (p.name, p.x, p.y) for p in placements
                                 if p.name.startswith("BreakableAsphodel")}
    for placement in placements:
        fields = definitions.get(placement.name)
        if room.startswith("B_") and placement.name in LAVA_TYPES and fields:
            vertices = world_polygon(placement, fields)
            if placement.scale > 0 and len(vertices) >= 3:
                geometry["lava_polygons"].append(
                    {"id": placement.object_id, "kind": placement.name, "vertices": vertices})
            continue
        if not placement.collision or fields is None or fields.get("StopsUnits") is False:
            continue
        if fields.get("DieOnCollision"):
            continue  # A break-on-contact obstacle is not a permanent barrier.
        # Invisible logical objects lack an observable counterpart. Graybox
        # impassables represent visible boundaries, but require review on screen.
        if fields.get("Invisible") and not placement.name.startswith("_Impassable"):
            continue
        polygon = world_polygon(placement, fields)
        if placement.scale <= 0 or len(polygon) < 3:
            continue
        if not all(math.isfinite(v) for point in polygon for v in point):
            continue
        bucket = "gap_polygons" if placement.name in GAP_TYPES else "blocking_polygons"
        item = {"id": placement.object_id, "kind": placement.name, "vertices": polygon}
        # Grid registration gates StopsUnits on the obstacle's Z versus MaxCollisionZ.
        # This estimate uses authored offsets. Runtime elevation and parent motion may differ.
        initial_z = placement.offset_z + fields.get("OffsetZ", 0.0)
        max_collision_z = fields.get("MaxCollisionZ", DEFAULT_MAX_COLLISION_Z)
        if initial_z > 0:
            item["initial_z"] = initial_z
        if placement.attach_to_id > 0:
            item["attach_to_id"] = placement.attach_to_id
        if initial_z > max_collision_z:
            bucket = "elevated_polygons"
            item["max_collision_z"] = max_collision_z
        if bucket == "blocking_polygons":
            item["stops_projectiles"] = (placement.name not in SOLID_UNITS
                                         and fields.get("StopsProjectiles") is not False
                                         and fields.get("ProjectilesAlwaysPenetrate") is not True)
        geometry[bucket].append(item)
    return geometry


def iter_observations(paths):
    """Stream only observations with a room and hero XY from JSONL logs."""
    for path in paths:
        with path.open("rb") as stream:
            for line in stream:
                # Skip large, unrelated log records before decoding JSON.
                if b'"obs"' not in line:
                    continue
                try:
                    message = json.loads(line)
                except json.JSONDecodeError:
                    # A log may end part-way through a write.
                    if not line.endswith(b"\n"):
                        continue
                    raise
                if message.get("k") != "obs":
                    continue
                observation = message["d"]["obs"]
                room = (observation.get("room") or {}).get("name")
                hero = observation.get("hero") or {}
                x, y = hero.get("x"), hero.get("y")
                if room and x is not None and y is not None and math.isfinite(x) and math.isfinite(y):
                    yield path.stem, room, (x, y), observation.get("doors") or ()


def _inside_polygon(x, y, polygon):
    inside = False
    ax, ay = polygon[-1]
    for bx, by in polygon:
        if (ay > y) != (by > y) and x < ax + (bx - ax) * (y - ay) / (by - ay):
            inside = not inside
        ax, ay = bx, by
    return inside


class _AuditRoom:
    def __init__(self, geometry, placements):
        self.by_id = {p.object_id: p for p in placements}
        self.polygons = {}
        for item in geometry["blocking_polygons"]:
            vertices = item["vertices"]
            xs, ys = zip(*vertices)
            bounds = min(xs), min(ys), max(xs), max(ys)
            for gx in range(self.cell(bounds[0]), self.cell(bounds[2]) + 1):
                for gy in range(self.cell(bounds[1]), self.cell(bounds[3]) + 1):
                    self.polygons.setdefault((gx, gy), []).append((item["kind"], vertices))

    @staticmethod
    def cell(value):
        return int(value // 256)

    def blockers(self, x, y):
        return {
            kind for kind, vertices in self.polygons.get((self.cell(x), self.cell(y)), ())
            if _inside_polygon(x, y, vertices)
        }

    def door_alignment(self, doors):
        """Infer orientation from visible doors with known IDs and matching Y."""
        anchors = []
        for door in doors:
            placement = self.by_id.get(door["id"])
            if placement and abs(door["y"] - placement.y) <= BRIDGE_TOLERANCE:
                anchors.append((door["x"], placement.x))
        if not anchors:
            return None
        if all(abs(seen - stored) <= BRIDGE_TOLERANCE for seen, stored in anchors):
            return "canonical", None
        sums = [seen + stored for seen, stored in anchors]
        if max(sums) - min(sums) <= 2 * BRIDGE_TOLERANCE:
            # Reflected x = 2 * pivot - canonical x. A single door proposes a
            # pivot; independent anchors are needed to corroborate it.
            return "mirror_inferred", sum(sums) / len(sums)
        return "unaligned", None


def _load_room(content, room, definitions):
    if not re.fullmatch(r"[A-Za-z0-9_]+", room):
        raise GeometryFormatError(f"invalid room basename {room!r}")
    path = content / "macOS/Maps" / f"{room}.thing_bin"
    placements = parse_placements(path.read_bytes())
    return build_geometry(room, placements, definitions), placements


def _room_group(room):
    if room.startswith("DeathArea") or room == "RoomPreRun":
        return "House rooms"
    if re.match(r"[A-D]_(?:Combat|MiniBoss|Boss)\d", room) or room in {"RoomOpening", "RoomSimple01"}:
        return "Combat rooms"
    return "Other rooms"


def audit_logs(observations, load_room, preview_room, audit_all):
    """Collect a bounded preview and count intersections and distinct doors."""
    loaded, unavailable = {}, {}
    sampled, raw_inside, aligned_inside = Counter(), Counter(), Counter()
    kinds, alignment_counts = Counter(), Counter()
    doors, preview_doors = {}, set()
    preview_hits = set()
    last_room = None
    alignment = ("unaligned", None)
    for log, room, point, seen_doors in observations:
        key = log, room
        if key != last_room:
            alignment = ("unaligned", None)
            last_room = key
        if not audit_all and room != preview_room:
            continue
        sampled[key] += 1
        if room not in loaded and room not in unavailable:
            try:
                loaded[room] = _AuditRoom(*load_room(room))
            except (FileNotFoundError, GeometryFormatError) as exc:
                unavailable[room] = str(exc)
        state = loaded.get(room)
        if state is None:
            continue
        candidate = state.door_alignment(seen_doors)
        if candidate and candidate[0] != "unaligned":
            alignment = candidate
        orientation, mirror_sum = alignment
        alignment_counts[log, orientation] += 1
        x, y = point
        canonical_x = mirror_sum - x if mirror_sum is not None else x
        hits = state.blockers(canonical_x, y)
        if audit_all:
            raw_inside[key] += bool(state.blockers(x, y) if mirror_sum is not None else hits)
            aligned_inside[key] += bool(hits)
            if _room_group(room) == "Combat rooms":
                kinds.update(hits)
        if room == preview_room:
            # Keep one mark per small world bin. Long logs have many duplicates.
            preview_hits.add((round(canonical_x / 4) * 4, round(y / 4) * 4, bool(hits)))
            preview_doors.update(
                (mirror_sum - door["x"] if mirror_sum is not None else door["x"], door["y"])
                for door in seen_doors
            )
        if audit_all:
            for door in seen_doors:
                door_key = log, room, door["id"], door["x"], door["y"]
                placement = state.by_id.get(door["id"])
                consistent = (
                    mirror_sum is not None and placement is not None
                    and abs(door["x"] + placement.x - mirror_sum) <= 2 * BRIDGE_TOLERANCE
                )
                doors[door_key] = doors.get(door_key, False) or consistent

    if audit_all:
        print("Hero intersections per room (raw / door-aligned / total):")
        for group in ("Combat rooms", "House rooms", "Other rooms"):
            keys = sorted(key for key in sampled if _room_group(key[1]) == group)
            if not keys:
                continue
            print(f"{group}:")
            for key in keys:
                log, room = key
                if room in loaded:
                    count = sampled[key]
                    print(log, room, f"{raw_inside[key]} / {aligned_inside[key]} / {count}",
                          f"({aligned_inside[key] / count:.2%} aligned)")
                else:
                    print(log, room, "unavailable /", sampled[key])
            matching = [key for key in keys if key[1] in loaded]
            total = sum(sampled[key] for key in matching)
            if total:
                raw = sum(raw_inside[key] for key in matching)
                aligned = sum(aligned_inside[key] for key in matching)
                print(f"Supported total: {raw} / {aligned} / {total} ({aligned / total:.2%} aligned)")
        for log in sorted({log for log, _ in sampled}):
            print(log, "orientations:", {key[1]: n for key, n in alignment_counts.items() if key[0] == log})
        door_outcomes = Counter()
        for (log, room, object_id, x, y), mirror_inferred in sorted(doors.items()):
            placement = loaded[room].by_id.get(object_id)
            error = math.hypot(placement.x - x, placement.y - y) if placement else None
            outcome = "missing"
            if placement:
                if abs(placement.x - x) <= BRIDGE_TOLERANCE and abs(placement.y - y) <= BRIDGE_TOLERANCE:
                    outcome = "match"
                elif mirror_inferred and abs(placement.y - y) <= BRIDGE_TOLERANCE:
                    outcome = "mirror_inferred"
                else:
                    outcome = "moved"
            door_outcomes[outcome] += 1
            if room == preview_room:
                print(log, room, "door", object_id, (x, y), outcome, error)
        print("Distinct log/room/door/position outcomes:", dict(door_outcomes))
        print("Most frequent combat-room polygon intersections:", kinds.most_common(12))
        if unavailable:
            print("Unavailable rooms:", unavailable)
    return preview_hits, preview_doors


def write_preview(path, geometry, hero_points, doors):
    """Draw a local PNG with world Y down, keeping the world aspect ratio."""
    polygons = [
        (item["vertices"], colour)
        for key, colour in (("blocking_polygons", (88, 103, 120)), ("gap_polygons", (74, 93, 167)))
        for item in geometry[key]
    ]
    points = [(x, y) for x, y, _ in hero_points] + list(doors)
    margin = 300 if points else 0
    if not points:
        points = [point for vertices, _ in polygons for point in vertices]
    xs, ys = zip(*points) if points else ((0, 1), (0, 1))
    x0, y0 = min(xs) - margin, min(ys) - margin
    span_x, span_y = max(xs) + margin - x0, max(ys) + margin - y0
    scale = 960 / max(span_x, span_y, 1)
    width, height = round(span_x * scale) + 32, round(span_y * scale) + 32
    pixels = np.full((height, width, 3), (21, 26, 33), dtype=np.uint8)

    def project(x, y):
        return (x - x0) * scale + 16, (y - y0) * scale + 16

    for vertices, colour in polygons:
        screen = [project(x, y) for x, y in vertices]
        first = max(0, math.ceil(min(y for _, y in screen)))
        end = min(height, math.ceil(max(y for _, y in screen)))
        for row in range(first, end):
            crossings = sorted(
                ax + (bx - ax) * (row - ay) / (by - ay)
                for (ax, ay), (bx, by) in zip(screen, screen[1:] + screen[:1])
                if (ay > row) != (by > row)
            )
            for left, right in zip(crossings[::2], crossings[1::2]):
                first_col = max(0, math.ceil(left))
                end_col = min(width, math.ceil(right))
                if first_col < end_col:
                    pixels[row, first_col:end_col] = colour

    for x, y, blocked in sorted(hero_points, key=lambda point: point[2]):
        col, row = map(round, project(x, y))
        colour = (205, 144, 255) if blocked == 2 else (244, 98, 94) if blocked else (103, 240, 191)
        pixels[row - 1:row + 2, col - 1:col + 2] = colour
    for x, y in doors:
        col, row = map(round, project(x, y))
        pixels[row - 3:row + 4, col - 3:col + 4] = (255, 214, 79)

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    scanlines = b"".join(b"\0" + row.tobytes() for row in pixels)
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(scanlines)) + chunk(b"IEND", b"")
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("room", help="room basename such as A_Combat08A")
    parser.add_argument("--content", type=Path, default=GAME_CONTENT)
    parser.add_argument("--log", action="append", type=Path, help="JSONL log to overlay, repeatable")
    parser.add_argument("--audit", action="store_true", help="audit all observed rooms")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[A-Za-z0-9_]+", args.room):
        parser.error("room must be a basename made of letters, digits and underscores")

    try:
        definitions = load_definitions(args.content / "Game/Obstacles")

        def load_room(room):
            return _load_room(args.content, room, definitions)

        geometry, _ = load_room(args.room)
        logs = args.log if args.log is not None else [path for path in DEFAULT_LOGS if path.is_file()]
        hero_points, doors = audit_logs(iter_observations(logs), load_room, args.room, args.audit)
        GEOMETRY_DIR.mkdir(parents=True, exist_ok=True)
        output = GEOMETRY_DIR / args.room
        output.with_suffix(".json").write_text(json.dumps(geometry, indent=2, allow_nan=False) + "\n")
        write_preview(output.with_suffix(".png"), geometry, hero_points, doors)
    except (OSError, GeometryFormatError) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"Wrote {output}.json and {output}.png")


if __name__ == "__main__":
    main()
