"""Build ignored planner maps and replay visible walk opportunities from bridge logs."""
from __future__ import annotations

import argparse
from collections import defaultdict, Counter
import json
import math
from pathlib import Path
from time import perf_counter

import numpy as np

from agent.env.observations import visible_hud
from agent.macro import planner
from agent.macro.driver import DOOR_WALK_RADIUS, collectable_pickups, door_in_range
from scripts import room_geometry


STUCK = ("A_Combat08A", "A_Combat07", "A_Combat24")


def visits(path):
    """Buffer one room visit, retaining only fields needed for the replay."""
    rows = []
    room = None
    with path.open("rb") as stream:
        for line in stream:
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                if not line.endswith(b"\n"):
                    continue
                raise
            kind, data = message["k"], message["d"]
            if kind == "event" and rows:
                if data["type"] == "room_start" and data.get("detail", {}).get("room") != room:
                    yield room, rows
                    rows, room = [], None
                elif data["type"] == "leave_room":
                    rows[-1]["exit"] = True
                continue
            if kind != "obs":
                continue
            obs = data["obs"]
            name = (obs.get("room") or {}).get("name")
            hero = obs.get("hero") or {}
            if not name or hero.get("x") is None or hero.get("y") is None or hero.get("dead"):
                continue
            if rows and (name != room or message["f"] <= rows[-1]["frame"]):
                yield room, rows
                rows = []
            room = name
            info = data.get("info") or {}
            rows.append(dict(xy=(hero["x"], hero["y"]), frame=message["f"], time=message["t"],
                             combat=obs["room"].get("combat"), hud=obs.get("hud"),
                             screen=bool(obs.get("screens")) or obs.get("screen") != "InGameUI",
                             zones=tuple(planner.live_zones(obs)), doors=obs.get("doors") or (),
                             house_exits=(obs.get("house") or {}).get("exits") or (),
                             picks=collectable_pickups(obs), interactables=obs.get("interactables") or (),
                             poisoned=hero.get("poisoned"), hp=visible_hud(obs).get("hp"),
                             fire=next((f["id"] for f in reversed(info.get("heroFires") or ())
                                        if f.get("weapon") == "RushWeapon"), None)))
        if rows:
            yield room, rows


def alignment(grid, rows):
    for row in rows:
        aligned, mirror = grid.alignment(row["doors"])
        if aligned:
            return aligned, mirror
    return False, None


def arrivals(rows):
    """One request per target appearance, including lit door attempts.

    A chosen door is identifiable on a successful departure. Otherwise lit
    doors are candidates, since historical macro calls were not logged.
    """
    active = {}
    for i, row in enumerate(rows):
        if row.get("exit"):
            break
        if row["combat"] or not row["hud"] or row["screen"]:
            continue
        targets = [("pickup", item, 60) for item in row["picks"] if not item.get("usePrompt")]
        targets += [(item["kind"], item, 45) for item in row["interactables"]
                    if item.get("ready") and not item.get("usePrompt")
                    and (item.get("kind") == "fountain" or
                         (item.get("kind") == "curePool" and row["poisoned"]))]
        targets += [("door", item, DOOR_WALK_RADIUS) for item in row["doors"] if item.get("lit")]
        targets += [("house_exit", item, 110) for item in row["house_exits"]]
        current = {(kind, item.get("id")): (item, radius) for kind, item, radius in targets
                   if item.get("x") is not None and item.get("y") is not None}
        for key in active.keys() - current.keys():
            start, item, radius = active.pop(key)
            yield key[0], start, i, item, radius
        for key, (item, radius) in current.items():
            active.setdefault(key, (i, item, radius))
    for key, (start, item, radius) in active.items():
        yield key[0], start, i, item, radius


def observed_dashes(grid, rows, mirror):
    """Pair a new dash-fire marker with a continuous, fast observed landing."""
    old = rows[0]["fire"]
    for i, row in enumerate(rows[1:], 1):
        fire = row["fire"]
        before = rows[i - 1]
        if fire is not None and fire != old and before["combat"] == row["combat"]:
            a = planner.transform(before["xy"], mirror)
            last = before
            for end in rows[i:i + 8]:
                if (end["time"] - before["time"] > 0.33 or end["hp"] != before["hp"]
                        or end["frame"] != last["frame"] + 1):
                    break
                b = planner.transform(end["xy"], mirror)
                distance = math.dist(a, b)
                if math.dist(end["xy"], last["xy"]) < 45 and distance >= 230:
                    # Speed fell back to walking after the burst. Use the
                    # preceding observation as the first stable landing.
                    b = planner.transform(last["xy"], mirror)
                    distance = math.dist(a, b)
                    angle = math.atan2(b[1] - a[1], b[0] - a[0])
                    sector = round(angle / (math.pi / 4))
                    if (215 <= distance <= 375 and abs(angle - sector * math.pi / 4) <= 0.12
                            and grid.gap_crossing(a, b)):
                        yield a, b, not before["combat"]
                    break
                last = end
        old = fire


def confirmed_door(rows):
    """Identify a lit door at the last visible position before LeaveRoom."""
    index = next((i for i, row in enumerate(rows) if row.get("exit")), None)
    if index is None:
        return None, None
    row = rows[index]
    if row["combat"] or not row["hud"] or row["screen"]:
        return index, None
    near = [d for d in row["doors"] if d.get("lit") and math.dist(row["xy"], (d["x"], d["y"])) <= 260]
    return index, near[0] if len(near) == 1 else None


def write_plot(path, grid, points, target, legs):
    track = [(x, y, False) for x, y in points]
    last = points[0]
    for leg in legs or ():
        if leg.takeoff is not None:
            count = max(1, math.ceil(math.dist(last, leg.takeoff) / 5))
            track.extend((last[0] + (leg.takeoff[0] - last[0]) * i / count,
                          last[1] + (leg.takeoff[1] - last[1]) * i / count, True)
                         for i in range(count + 1))
            last = leg.takeoff
        count = max(1, math.ceil(math.dist(last, leg.point) / 5))
        style = 2 if leg.takeoff is not None else True
        track.extend((last[0] + (leg.point[0] - last[0]) * i / count,
                      last[1] + (leg.point[1] - last[1]) * i / count, style)
                     for i in range(count + 1))
        last = leg.point
    room_geometry.write_preview(path, grid.geometry, track, [target])


def reached_by_plan(grid, start, target, radius, legs, *, door=False):
    return legs is not None and grid.arrived(legs[-1].point if legs else start, target, radius, door=door)


class Replay:
    def __init__(self, content, output):
        self.content, self.output = content, output
        self.definitions = room_geometry.load_definitions(content / "Game/Obstacles")
        self.grids = {}
        self.placements = {}
        self.dashes = defaultdict(dict)
        self.dash_evidence = defaultdict(list)
        self.stats = defaultdict(Counter)
        self.times = defaultdict(list)
        self.plots = {}
        self.door_misses = set()

    def grid(self, room, rows, prepare):
        if room not in self.grids:
            try:
                geometry, placements = room_geometry._load_room(self.content, room, self.definitions)
            except (OSError, room_geometry.GeometryFormatError):
                self.grids[room] = None
            else:
                positions = {p.object_id: (p.x, p.y) for p in placements}
                for item in geometry["blocking_polygons"]:
                    if "door" in item["kind"].lower():
                        item["position"] = positions[item["id"]]
                self.grids[room] = planner.RoomGrid(geometry)
                self.placements[room] = positions
        grid = self.grids[room]
        if grid is not None and prepare:
            for row in rows:
                for door in row["doors"]:
                    if door["id"] in self.placements[room]:
                        grid.anchors[door["id"]] = self.placements[room][door["id"]]
        return grid

    def prepare(self, room, rows):
        grid = self.grid(room, rows, True)
        if grid is None:
            return
        aligned, mirror = alignment(grid, rows)
        if aligned:
            candidates = list(observed_dashes(grid, rows, mirror))
            previous = self.dash_evidence[room]
            for a, b, outside_combat in candidates:
                repeated = any(math.dist(a, old_a) <= 20 and math.dist(b, old_b) <= 35
                               for old_a, old_b in previous)
                if outside_combat or repeated:
                    key = planner.cell_at(*a), planner.cell_at(*b)
                    self.dashes[room].setdefault(key, (a, b))
            previous.extend((a, b) for a, b, _ in candidates)

    def save(self):
        for room, grid in self.grids.items():
            if grid is None:
                continue
            grid.dashes = tuple(self.dashes[room].values())
            grid.geometry.update(anchors=grid.anchors, dash_edges=grid.dashes,
                                 planner_raster=grid.export_raster())
            final = self.output / f"{room}.json"
            temp = final.with_suffix(".tmp")
            temp.write_text(json.dumps(grid.geometry, allow_nan=False) + "\n")
            temp.replace(final)

    def replay(self, room, rows):
        grid = self.grid(room, rows, False)
        aligned, mirror = alignment(grid, rows) if grid is not None else (False, None)
        counts = self.stats[room]
        confirmed_index, confirmed = confirmed_door(rows)
        if confirmed is not None:
            counts["confirmed_exits"] += 1
            counts["confirmed_exits_in_range"] += door_in_range(rows[confirmed_index]["xy"],
                                                               (confirmed["x"], confirmed["y"]))
        spawn = planner.transform(rows[0]["xy"], mirror)
        # The first observation frequently belongs to the scripted entrance,
        # with collision disabled. Also report the first grounded HUD frame
        # within the entrance window as a separate, conditional measurement.
        grounded = None
        if aligned:
            for row in rows:
                if row["time"] - rows[0]["time"] > 2.0:
                    break
                point = planner.transform(row["xy"], mirror)
                if row["hud"] and not row["screen"] and planner.cell_at(*point) not in grid.cells:
                    grounded = point
                    break
        seen = {}
        for row in rows:
            for door in row["doors"]:
                seen.setdefault((door["id"], door["x"], door["y"]), row["zones"])
        for (_, x, y), zones in seen.items():
            counts["spawn_doors"] += 1
            target = planner.transform((x, y), mirror)
            # Spawn targets include unlit doors. Verify the approach up to the
            # distance the existing door interaction uses, before scripted exit.
            if grounded is not None:
                counts["grounded_spawn_doors"] += 1
                route = grid.plan(grounded, target, DOOR_WALK_RADIUS, planner.transform_zones(zones, mirror),
                                  approach=True, door=True)
                if reached_by_plan(grid, grounded, target, DOOR_WALK_RADIUS, route, door=True):
                    counts["grounded_spawn_reachable"] += 1
            route = (grid.plan(spawn, target, DOOR_WALK_RADIUS, planner.transform_zones(zones, mirror),
                               approach=True, door=True) if aligned else None)
            if aligned and reached_by_plan(grid, spawn, target, DOOR_WALK_RADIUS, route, door=True):
                counts["spawn_reachable"] += 1
            else:
                self.door_misses.add((room, x, y, aligned))

        exit_index = next((i for i, row in enumerate(rows) if row.get("exit")), None)
        chosen = None
        if exit_index is not None and rows[exit_index]["doors"]:
            pos = rows[exit_index]["xy"]
            door = min(rows[exit_index]["doors"], key=lambda d: math.dist(pos, (d["x"], d["y"])))
            if math.dist(pos, (door["x"], door["y"])) <= 260:
                chosen = door["id"]
        for kind, i, j, item, radius in arrivals(rows):
            start = planner.transform(rows[i]["xy"], mirror)
            target = planner.transform((item["x"], item["y"]), mirror)
            if math.dist(start, target) <= radius:
                continue
            counts["opportunities"] += 1
            if not aligned:
                continue
            counts["aligned"] += 1
            zones = planner.transform_zones(rows[i]["zones"], mirror)
            before = perf_counter()
            legs = grid.plan(start, target, radius, zones, approach=True, door=kind == "door")
            self.times[room].append(1000 * (perf_counter() - before))
            straight_blocked = any(c in grid.cells for c in planner.crossed_cells(start, target))
            counts["straight_blocked"] += straight_blocked
            track = [planner.transform(row["xy"], mirror) for row in rows[i:j + 1]]
            routed = reached_by_plan(grid, start, target, radius, legs, door=kind == "door")
            if routed:
                counts["routed"] += 1
                first = start
                clear = True
                for leg in legs:
                    clear &= not any(c in grid.cells for c in planner.crossed_cells(first, leg.point))
                    first = leg.point
                counts["straight_blocked_plan_clear"] += straight_blocked and clear
                counts["plans_with_dash"] += any(leg.takeoff is not None for leg in legs)
            # Archived success uses the db0ce28 definition: observed range and,
            # for doors, a matching exit. Sight qualifies synthetic routes only.
            reached = next((k for k, p in enumerate(track) if math.dist(p, target) <= radius), None)
            if reached is not None and (kind != "door" or chosen == item["id"]):
                counts["successful_trails"] += 1
                trail = track[:reached + 1]
                free = [planner.cell_at(*p) not in grid.cells for p in trail]
                counts["free_trails"] += all(free)
                counts["trail_samples"] += len(free)
                counts["free_trail_samples"] += sum(free)
            if room in STUCK and kind == "door":
                # Prefer a comparison with a planned walk and a logged track
                # from the same opportunity.
                priority = (bool(legs) and routed, straight_blocked, len(track))
                if room not in self.plots or priority > self.plots[room][0]:
                    self.plots[room] = priority, grid, track if reached is None else track[:reached + 1], target, legs

    def report(self):
        combat, rest = Counter(), Counter()
        for room, stats in self.stats.items():
            (combat if room_geometry._room_group(room) == "Combat rooms" else rest).update(stats)
        largest = max((room for room in self.times if room.startswith("A_Combat")),
                      key=lambda room: len(self.grids[room].cells), default=None)
        cold_load_ms = None
        if largest:
            before = perf_counter()
            planner.load(largest, self.output)
            cold_load_ms = 1000 * (perf_counter() - before)
        timings = {}
        for room in (*STUCK, largest):
            samples = self.times.get(room)
            if samples:
                timings[room] = dict(zip(("median", "p95", "max"), np.percentile(samples, [50, 95, 100]).tolist()))
        for room, (_, grid, track, target, legs) in self.plots.items():
            write_plot(self.output / f"{room}-walk.png", grid, track, target, legs)
        return dict(combat=combat, other=rest, stuck={room: self.stats[room] for room in STUCK},
                    dash_edges={room: len(edges) for room, edges in self.dashes.items()},
                    gap_crossing_observations={room: len(edges) for room, edges in self.dash_evidence.items() if edges},
                    largest=largest, largest_cold_load_ms=cold_load_ms, milliseconds=timings, door_misses=sorted(self.door_misses),
                    rooms=self.stats)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="*", type=Path)
    parser.add_argument("--content", type=Path, default=room_geometry.GAME_CONTENT)
    parser.add_argument("--output", type=Path, default=planner.GEOMETRY_DIR)
    parser.add_argument("--asphodel", action="store_true", help="build Asphodel maps from static geometry")
    args = parser.parse_args()
    if args.asphodel:
        definitions = room_geometry.load_definitions(args.content / "Game/Obstacles")
        args.output.mkdir(parents=True, exist_ok=True)
        maps = sorted((args.content / "macOS/Maps").glob("B_*.thing_bin"))
        if not maps or not room_geometry.LAVA_TYPES <= definitions.keys():
            parser.error("Asphodel maps and lava unit definitions are required")
        for path in maps:
            room = path.stem
            geometry, placements = room_geometry._load_room(args.content, room, definitions)
            if room == "B_Wrapping01":
                # RoomPresentation.lua, EndWrapping: the scripted terrain
                # change is visible by the time the departing boat is lit.
                removed = {"WaterStartingObjects", "WaterEndingObjectsDestroy"}
                after = room_geometry.build_geometry(
                    room, [p for p in placements if removed.isdisjoint(p.groups)], definitions)
                after["planner_raster"] = planner.RoomGrid(after).export_raster()
                geometry["after_wrapping"] = after
            geometry["planner_raster"] = planner.RoomGrid(geometry).export_raster()
            final = args.output / f"{room}.json"
            temp = final.with_suffix(".tmp")
            temp.write_text(json.dumps(geometry, allow_nan=False) + "\n")
            temp.replace(final)
        print(f"Built {len(maps)} Asphodel maps in {args.output}")
        return
    if not args.logs:
        parser.error("provide log paths or --asphodel")
    args.output.mkdir(parents=True, exist_ok=True)
    replay = Replay(args.content, args.output)
    for path in args.logs:
        for room, rows in visits(path):
            replay.prepare(room, rows)
    replay.save()
    for path in args.logs:
        for room, rows in visits(path):
            replay.replay(room, rows)
    report = replay.report()
    (args.output / "walk-validation.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({key: value for key, value in report.items() if key not in ("rooms", "door_misses")}, indent=2))


if __name__ == "__main__":
    main()
