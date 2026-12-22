#!/usr/bin/env python3
"""Score probe 163 logs: dead-reckoned shots against recorded deaths.

Reads live jsonl rows {t, k, f, d} and uses d.info.probe163 plus the hero
path and camera fields needed to place a predicted point. Sessions split on
each file and each hello row, because seq and world time restart. Existing
session logs have no probe163 rows.

    python scripts/shot_probe_report.py LOG [LOG...]
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import statistics
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.env.lightning import CAMERA_HALF_HEIGHT, CAMERA_HALF_WIDTH

# Constants from the installed Game/Weapons/EnemyWeapons.sjson and
# Game/Projectiles/EnemyProjectiles.sjson. Citations are in the 164 handoff.
# Angles: 0 = +X, counter-clockwise, world Y grows downwards.
WEAPONS = {
    "LightRangedWeapon": {
        "kind": "straight", "barrel": 55, "pellets": 1, "fan": 0.0,
        "speed": 570.0, "accel": 0.0, "max_speed": 570.0,
        "range": 1200.0, "fuse": 5.0, "homing": False, "spread": 0.0,
    },
    "LightRangedWeaponElite": {
        "kind": "straight", "barrel": 55, "pellets": 1, "fan": 0.0,
        "speed": 570.0, "accel": 0.0, "max_speed": 570.0,
        "range": 1200.0, "fuse": 5.0, "homing": False, "spread": 20.0,
        "auto_fail": True,
    },
    "SpreadShotWeapon": {
        "kind": "straight", "barrel": 70, "pellets": 5, "fan": 25.0,
        "speed": 450.0, "accel": 0.0, "max_speed": 450.0,
        "range": 1600.0, "fuse": 5.0, "homing": False, "spread": 0.0,
    },
    "SpreadShotMinibossCross": {
        "kind": "straight", "barrel": 0, "pellets": 4, "fan": 90.0,
        "speed": 450.0, "accel": 0.0, "max_speed": 450.0,
        "range": 1600.0, "fuse": 5.0, "homing": False, "spread": 40.0,
        "auto_fail": True,
    },
    "RangedBurrowerWeapon": {
        "kind": "homing", "barrel": 85, "pellets": 1, "fan": 0.0,
        "speed": 550.0, "accel": 1000.0, "max_speed": 550.0,
        "range": 1600.0, "fuse": 2.9, "homing": True, "spread": 0.0,
        "adjust": 90.0,
    },
    "RangedBurrowerWeaponElite": {
        "kind": "homing", "barrel": 85, "pellets": 1, "fan": 0.0,
        "speed": 550.0, "accel": 1000.0, "max_speed": 550.0,
        "range": 1600.0, "fuse": 2.9, "homing": True, "spread": 0.0,
        "adjust": 90.0,
    },
    "FreezeShotWeapon": {
        "kind": "homing", "barrel": 70, "pellets": 1, "fan": 0.0,
        "speed": 410.0, "accel": 0.0, "max_speed": 410.0,
        "range": 3000.0, "fuse": 2.2, "homing": True, "spread": 0.0,
        "adjust": 130.0,
    },
    "FreezeShotSpread": {
        "kind": "homing", "barrel": 70, "pellets": 6, "fan": 20.0,
        "speed": 450.0, "accel": 0.0, "max_speed": 450.0,
        "range": 3000.0, "fuse": 2.0, "homing": True, "spread": 0.0,
        "adjust": 75.0,
    },
    "HydraDart": {
        "kind": "homing", "barrel": 150, "pellets": 1, "fan": 0.0,
        "speed": 550.0, "accel": 1000.0, "max_speed": 550.0,
        "range": 1600.0, "fuse": 2.9, "homing": True, "spread": 45.0,
        "adjust": 90.0,
    },
}

PART_C = (
    ("Witch", "LightRangedWeapon"),
    ("Spreader", "SpreadShotWeapon"),
    ("Dracon", "RangedBurrowerWeapon"),
)
MIN_DEATHS = 50
MIN_NOT_ON_HERO = 20
MAX_MEDIAN = 40.0
MAX_P90 = 80.0
MAX_GHOST = 0.05
DT = 1.0 / 60.0
KEEP_S = 6.0
ID_GROUPS = ("byType", "Standing", "FX_Standing_Add", "FX_Standing_Top", "FX_Add_Top")
COUNTERS = (
    "overflowLaunch", "overflowDeath", "lostLaunch", "lostDeath",
    "skipLaunchNoOwner", "skipLaunchNoProjectile", "skipDeathHero",
    "skipDeathNoLocation", "missingAttacker",
)


def _num(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value):
        return None
    return float(value)


def _rows(value):
    if isinstance(value, list):
        return [row for row in value if isinstance(row, dict)]
    if isinstance(value, dict):
        out = []
        for key in sorted(value, key=lambda item: int(item) if str(item).isdigit() else str(item)):
            row = value[key]
            if isinstance(row, dict):
                out.append(row)
        return out
    return []


def _new_session(path, index):
    return {
        "path": str(path),
        "index": index,
        "snapshots": [],
        "obs_rows": 0,
        "missing_probe": 0,
    }


def iter_sessions(paths):
    """Yield one session per file and per hello row. Streams each log."""
    for path in paths:
        session = _new_session(path, 1)
        hello_seen = False
        with Path(path).open(encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                kind = row.get("k")
                if kind == "hello":
                    # A restart writes a second hello before any new obs.
                    if hello_seen:
                        yield session
                        session = _new_session(path, session["index"] + 1)
                    hello_seen = True
                    continue
                if kind != "obs":
                    continue
                session["obs_rows"] += 1
                data = row.get("d") if isinstance(row.get("d"), dict) else {}
                info = data.get("info") if isinstance(data.get("info"), dict) else {}
                probe = info.get("probe163")
                obs = data.get("obs") if isinstance(data.get("obs"), dict) else {}
                if not isinstance(probe, dict):
                    session["missing_probe"] += 1
                    continue
                hero = obs.get("hero") if isinstance(obs.get("hero"), dict) else {}
                camera = info.get("camera") if isinstance(info.get("camera"), dict) else {}
                room = None
                if isinstance(obs.get("room"), dict):
                    room = obs["room"].get("name")
                session["snapshots"].append({
                    "log_t": _num(row.get("t")),
                    "frame": row.get("f"),
                    "hero": hero,
                    "camera": camera,
                    "room": room or probe.get("room"),
                    "probe": probe,
                })
        if session["obs_rows"] or session["snapshots"]:
            yield session


def dedupe(snapshots):
    launches, deaths = {}, {}
    ids, follows, keys, dashes = [], [], {}, []
    counters = {name: 0 for name in COUNTERS}
    missing_by_name = defaultdict(int)
    duplicate_launch = duplicate_death = 0
    probe_errors = 0
    for snap in snapshots:
        probe = snap["probe"]
        if probe.get("error"):
            probe_errors += 1
        for name in COUNTERS:
            counters[name] = max(counters[name], int(probe.get(name) or 0))
        raw_missing = probe.get("missingAttackerByName")
        if isinstance(raw_missing, dict):
            for key, value in raw_missing.items():
                missing_by_name[str(key)] = max(missing_by_name[str(key)], int(value or 0))
        world_t = _num(probe.get("worldT"))
        for row in _rows(probe.get("launches")):
            seq = row.get("seq")
            if seq in launches:
                duplicate_launch += 1
                continue
            item = dict(row)
            item["worldT"] = _num(row.get("t"))
            item["log_t"] = snap["log_t"]
            item["snap_worldT"] = world_t
            if item.get("room") is None:
                item["room"] = snap["room"]
            launches[seq] = item
        for row in _rows(probe.get("deaths")):
            seq = row.get("seq")
            if seq in deaths:
                duplicate_death += 1
                continue
            item = dict(row)
            item["worldT"] = _num(row.get("t"))
            item["log_t"] = snap["log_t"]
            if item.get("room") is None:
                item["room"] = snap["room"]
            deaths[seq] = item
        raw_ids = probe.get("ids")
        if isinstance(raw_ids, dict) and "t" in raw_ids:
            ids.append(raw_ids)
        else:
            ids.extend(_rows(raw_ids))
        raw_follow = probe.get("follow")
        if isinstance(raw_follow, dict) and "locs" in raw_follow:
            follows.append(raw_follow)
        else:
            follows.extend(_rows(raw_follow))
        if isinstance(probe.get("keys"), dict) and not keys:
            keys = probe["keys"]
        for dash in _rows(probe.get("dashes")):
            dashes.append(dash)
    unique_dashes, seen = [], set()
    for dash in dashes:
        key = (dash.get("t"), dash.get("weapon"), dash.get("nearbyDangerId"))
        if key in seen:
            continue
        seen.add(key)
        unique_dashes.append(dash)
    unique_ids, seen_ids = [], set()
    for row in ids:
        key = (row.get("t"), row.get("weapon"), row.get("volley"))
        if key in seen_ids:
            continue
        seen_ids.add(key)
        unique_ids.append(row)
    unique_follows, seen_follows = [], set()
    for row in follows:
        key = row.get("t")
        if key in seen_follows:
            continue
        seen_follows.add(key)
        unique_follows.append(row)
    data = {
        "launches": list(launches.values()),
        "deaths": list(deaths.values()),
        "ids": unique_ids,
        "follows": unique_follows,
        "keys": keys,
        "dashes": unique_dashes,
        "duplicateLaunch": duplicate_launch,
        "duplicateDeath": duplicate_death,
        "probeErrors": probe_errors,
        "missingAttackerByName": dict(missing_by_name),
    }
    data.update(counters)
    return data


def hero_path(snapshots):
    path = []
    for snap in snapshots:
        probe = snap["probe"] or {}
        world_t = _num(probe.get("worldT"))
        hero = snap["hero"]
        x, y = _num(hero.get("x")), _num(hero.get("y"))
        if world_t is None or x is None or y is None:
            continue
        path.append((world_t, x, y, snap["log_t"], snap["camera"], snap["room"]))
    path.sort(key=lambda item: item[0])
    return path


def hero_at(path, t):
    if not path or t is None:
        return None
    if t <= path[0][0]:
        return path[0][1], path[0][2]
    if t >= path[-1][0]:
        return path[-1][1], path[-1][2]
    lo, hi = 0, len(path) - 1
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if path[mid][0] <= t:
            lo = mid
        else:
            hi = mid
    t0, x0, y0 = path[lo][0], path[lo][1], path[lo][2]
    t1, x1, y1 = path[hi][0], path[hi][1], path[hi][2]
    if t1 <= t0:
        return x0, y0
    u = (t - t0) / (t1 - t0)
    return x0 + u * (x1 - x0), y0 + u * (y1 - y0)


def snap_at(path, t):
    if not path or t is None:
        return None
    return min(path, key=lambda item: abs(item[0] - t))


def heading(angle_deg):
    rad = math.radians(angle_deg)
    return math.cos(rad), -math.sin(rad)


def wrap_delta(target, current):
    return (target - current + 180.0) % 360.0 - 180.0


def angle_of(dx, dy):
    return math.degrees(math.atan2(-dy, dx))


def pellet_angles(spec, facing, fire_index):
    pellets = spec["pellets"]
    fan = spec["fan"]
    if pellets <= 1:
        angles = [facing]
    else:
        mid = (pellets - 1) / 2.0
        angles = [facing + (i - mid) * fan for i in range(pellets)]
    if fire_index is None:
        return list(enumerate(angles))
    index = int(fire_index)
    if 0 <= index < len(angles):
        return [(index, angles[index])]
    return list(enumerate(angles))


def fly(spec, launch, fire_index, until_t, path):
    """Dead-reckon one pellet from launch to until_t. Returns (x, y, alive, angle)."""
    t0 = _num(launch.get("t"))
    x = _num(launch.get("x"))
    y = _num(launch.get("y"))
    facing = _num(launch.get("angle"))
    if None in (t0, x, y, facing, until_t):
        return None
    dx, dy = heading(facing)
    x += spec["barrel"] * dx
    y += spec["barrel"] * dy
    chosen = pellet_angles(spec, facing, fire_index)
    angle = chosen[0][1]
    speed = spec["speed"]
    travelled = 0.0
    t = t0
    alive = True
    while t < until_t - 1e-9:
        step = min(DT, until_t - t)
        age = t + step - t0
        if age > spec["fuse"] or travelled >= spec["range"]:
            alive = False
            break
        if spec["homing"]:
            hero = hero_at(path, t)
            if hero is not None:
                want = angle_of(hero[0] - x, hero[1] - y)
                limit = spec.get("adjust", 0.0) * step
                delta = wrap_delta(want, angle)
                if delta > limit:
                    delta = limit
                elif delta < -limit:
                    delta = -limit
                angle += delta
        if spec["accel"]:
            speed = min(spec["max_speed"], speed + spec["accel"] * step)
        hx, hy = heading(angle)
        dist = speed * step
        remain = spec["range"] - travelled
        if dist > remain:
            dist = remain
            alive = False
        x += hx * dist
        y += hy * dist
        travelled += dist
        t += step
        if not alive:
            break
    if until_t - t0 > spec["fuse"] or travelled >= spec["range"] - 1e-6:
        alive = False
    return x, y, alive, angle


def fly_all_pellets(spec, launch, until_t, path):
    facing = _num(launch.get("angle"))
    if facing is None:
        return []
    out = []
    for index, _angle in pellet_angles(spec, facing, None):
        flown = fly(spec, launch, index, until_t, path)
        if flown is not None:
            out.append((index, flown))
    return out


def weapon_of_death(death):
    return death.get("weapon") or death.get("name")


def weapon_of(launch, death):
    return (death.get("weapon") if death else None) or (launch.get("weapon") if launch else None) \
        or (death.get("name") if death else None) or (launch.get("projectile") if launch else None)


def launch_matches_death(launch, death):
    death_t = _num(death.get("t"))
    launch_t = _num(launch.get("t"))
    if death_t is None or launch_t is None or not (0 <= death_t - launch_t <= KEEP_S):
        return False
    death_owner, launch_owner = death.get("owner"), launch.get("owner")
    if death_owner is not None and launch_owner is not None and death_owner != launch_owner:
        return False
    if death.get("volley") != launch.get("volley"):
        return False
    death_weapon = weapon_of_death(death)
    if death_weapon and launch.get("weapon") and death_weapon != launch.get("weapon"):
        if death.get("name") != launch.get("projectile"):
            return False
    return True


def match_pairs(launches, deaths):
    """Join on owner and volley. Owner may be nil when the shooter is gone.

    One launch may own several deaths (pellets). Unmatched pellets are counted
    per launch, not only launches with no death at all.
    """
    pairs = []
    unmatched_deaths = []
    joined = defaultdict(list)
    launches_by_volley = defaultdict(list)
    for row in launches:
        launches_by_volley[row.get("volley")].append(row)
    for death in sorted(deaths, key=lambda row: _num(row.get("t")) or 0.0):
        candidates = [launch for launch in launches_by_volley.get(death.get("volley"), [])
                      if launch_matches_death(launch, death)]
        if not candidates:
            unmatched_deaths.append(death)
            continue
        launch = max(candidates, key=lambda row: _num(row.get("t")) or 0.0)
        joined[id(launch)].append(death)
        pairs.append((launch, death))
    unmatched_pellets = []
    for launch in launches:
        spec = WEAPONS.get(launch.get("weapon"))
        expected = spec["pellets"] if spec else 1
        got = joined.get(id(launch), [])
        indexes = {death.get("fireIndex") for death in got if death.get("fireIndex") is not None}
        have = len(indexes) if indexes else len(got)
        missing = max(0, expected - have)
        for _ in range(missing):
            unmatched_pellets.append(launch)
    unmatched_launches = [row for row in launches if not joined.get(id(row))]
    return pairs, unmatched_launches, unmatched_deaths, unmatched_pellets, joined


def percentile(values, p):
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * p
    lo = math.floor(rank)
    hi = math.ceil(rank)
    if lo == hi:
        return ordered[lo]
    return ordered[lo] * (hi - rank) + ordered[hi] * (rank - lo)


def room_timeline(path):
    events = []
    last = None
    for item in path:
        room = item[5]
        if room != last:
            events.append((item[0], room))
            last = room
    return events


def room_end(path, launch_t, launch_room):
    """World time when the launch room ends, or None if it stays loaded."""
    if not path:
        return None
    seen = False
    for t, _x, _y, _log, _cam, room in path:
        if t + 1e-9 < launch_t:
            continue
        if launch_room is None or room == launch_room:
            seen = True
            continue
        if seen or t >= launch_t:
            return t
    return None


def shot_should_have_ended(spec, launch, path, session_end):
    t0 = _num(launch.get("t"))
    if t0 is None:
        return False, "no launch time"
    fuse = spec["fuse"] if spec else KEEP_S
    speed = spec["speed"] if spec else None
    range_t = (spec["range"] / speed) if spec and speed else fuse
    end_t = t0 + max(fuse, range_t)
    loaded_until = room_end(path, t0, launch.get("room"))
    horizon = session_end if loaded_until is None else min(session_end, loaded_until)
    if horizon is None:
        return False, "no session clock"
    if horizon + 1e-9 >= t0 + KEEP_S or horizon + 1e-9 >= end_t:
        return True, None
    if loaded_until is not None and loaded_until < end_t and loaded_until < t0 + KEEP_S:
        return False, "room load"
    return False, "session end"


def in_inset(hero, point):
    if hero is None or point is None:
        return False
    return (abs(point[0] - hero[0]) <= CAMERA_HALF_WIDTH
            and abs(point[1] - hero[1]) <= CAMERA_HALF_HEIGHT)


def screen_point(world, camera, hero, room):
    zoom = _num((camera or {}).get("zoom"))
    width = _num((camera or {}).get("width")) or 1920.0
    height = _num((camera or {}).get("height")) or 1080.0
    centre = None
    if camera:
        position = camera.get("position")
        request = camera.get(position) if position in ("lock", "pan") else None
        if camera.get("trackingPlayer") is True and hero is not None:
            centre = hero
        elif isinstance(request, dict):
            targets = camera.get("targets") or []
            if len(targets) == 1:
                centre = (_num(targets[0].get("x")), _num(targets[0].get("y")))
        if centre is not None and isinstance(request, dict):
            ox = _num(request.get("OffsetX")) or 0.0
            oy = _num(request.get("OffsetY")) or 0.0
            centre = (centre[0] + ox, centre[1] + oy)
    if centre is None or centre[0] is None or zoom is None or zoom <= 0:
        if hero is None:
            return None
        centre = hero
        zoom = zoom if zoom and zoom > 0 else 1.0
    sx = width / 2.0 + (world[0] - centre[0]) * zoom
    sy = height / 2.0 + (world[1] - centre[1]) * zoom
    return sx, sy


def predicted_entry(spec, launch, path):
    t0 = _num(launch.get("t"))
    if t0 is None or spec is None:
        return None
    t = t0
    end = t0 + spec["fuse"]
    while t <= end:
        hero = hero_at(path, t)
        pellets = fly_all_pellets(spec, launch, t, path)
        if not pellets or hero is None:
            return None
        if any(in_inset(hero, (item[1][0], item[1][1])) for item in pellets):
            return t
        if all(not item[1][2] for item in pellets) and t > t0:
            return None
        t += 0.05
    return None


def part_c(launches, path, joined):
    chosen = {label: [] for label, _weapon in PART_C}
    weapons = {weapon: label for label, weapon in PART_C}
    preferred, fallback = [], []
    for launch in launches:
        label = weapons.get(launch.get("weapon"))
        if label is None:
            continue
        spec = WEAPONS.get(launch.get("weapon"))
        hero = (_num(launch.get("heroX")), _num(launch.get("heroY")))
        origin = (_num(launch.get("x")), _num(launch.get("y")))
        if None in hero or None in origin or spec is None:
            continue
        if in_inset(hero, origin):
            continue
        entry = predicted_entry(spec, launch, path)
        if entry is None:
            continue
        deaths = joined.get(id(launch), [])
        late = [death for death in deaths
                if (_num(death.get("t")) or 0) > entry + 0.3]
        row = (label, launch, spec, entry, bool(late))
        (preferred if late else fallback).append(row)
    for label, launch, spec, entry, late in preferred + fallback:
        if len(chosen[label]) >= 10:
            continue
        frames = []
        for delay in (0.1, 0.3):
            centre = 0 if spec["pellets"] == 1 else spec["pellets"] // 2
            flown = fly(spec, launch, centre, entry + delay, path)
            snap = snap_at(path, entry + delay)
            if flown is None or snap is None:
                frames.append(None)
                continue
            hero_xy = (snap[1], snap[2])
            screen = screen_point((flown[0], flown[1]), snap[4], hero_xy, snap[5])
            frames.append({
                "delay": delay,
                "worldT": entry + delay,
                "log_t": snap[3],
                "world": (round(flown[0], 1), round(flown[1], 1)),
                "screen": None if screen is None else (round(screen[0], 1), round(screen[1], 1)),
            })
        chosen[label].append({
            "weapon": launch.get("weapon"),
            "launch_t": launch.get("t"),
            "log_t": launch.get("log_t"),
            "owner": launch.get("owner"),
            "volley": launch.get("volley"),
            "entry_t": entry,
            "late_death": late,
            "frames": frames,
        })
    return chosen


def part_a_summary(data):
    ids = data["ids"]
    exists_true = sum(1 for row in ids if row.get("exists") is True)
    nonempty = []
    incomplete = []
    failed = []
    for row in ids:
        for key in ID_GROUPS:
            values = row.get(key) or []
            if values:
                nonempty.append((row.get("t"), key, values))
            if row.get(key + "Incomplete"):
                incomplete.append((row.get("t"), key, row.get(key + "Held"), row.get(key + "Examined")))
            if row.get(key + "Ok") is False:
                failed.append((row.get("t"), key, "GetIds"))
            if row.get(key + "NameFail"):
                failed.append((row.get("t"), key, f"GetName {row.get(key + 'NameFail')}"))
        if row.get("byTypeOk") is False:
            failed.append((row.get("t"), "byType", "GetIdsByType"))
        if row.get("existsOk") is False:
            failed.append((row.get("t"), "exists", "ProjectileExists"))
    volley_ids = sum(1 for row in ids if row.get("volleyIsId") is True)
    dash_ids = sum(1 for row in data["dashes"] if row.get("idExists") is True)
    return {
        "samples": len(ids),
        "existsTrue": exists_true,
        "nonemptyLists": nonempty,
        "incomplete": incomplete,
        "failed": failed,
        "volleyIsId": volley_ids,
        "follows": data["follows"],
        "keys": data["keys"],
        "dashes": len(data["dashes"]),
        "dashIdExists": dash_ids,
    }


def empty_pool():
    pool = {
        "launches": [],
        "deaths": [],
        "ids": [],
        "follows": [],
        "keys": {},
        "dashes": [],
        "duplicateLaunch": 0,
        "duplicateDeath": 0,
        "probeErrors": 0,
        "unmatchedLaunches": [],
        "unmatchedDeaths": [],
        "unmatchedPellets": [],
        "pairs": [],
        "sessions": 0,
        "cutoffLaunches": 0,
        "cutoffDeaths": 0,
        "missingAttackerByName": defaultdict(int),
        "by_weapon_pairs": defaultdict(list),
        "by_weapon_deaths": defaultdict(list),
        "by_weapon_launches": defaultdict(list),
        "by_weapon_unmatched_deaths": defaultdict(list),
        "by_weapon_unmatched_pellets": defaultdict(list),
        "paths": [],
        "session_ends": [],
        "joined": {},
    }
    for name in COUNTERS:
        pool[name] = 0
    return pool


def analyse_session(session, pool):
    snapshots = session["snapshots"]
    data = dedupe(snapshots)
    path = hero_path(snapshots)
    session_end = path[-1][0] if path else None
    session_start = path[0][0] if path else None
    pairs, unmatched_launches, unmatched_deaths, unmatched_pellets, joined = match_pairs(
        data["launches"], data["deaths"])
    cutoff = {"launches": set(), "deaths": set()}
    rooms = room_timeline(path)
    for launch in data["launches"]:
        spec = WEAPONS.get(launch.get("weapon"))
        should, why = shot_should_have_ended(spec, launch, path, session_end)
        if not should and why in ("room load", "session end"):
            cutoff["launches"].add(id(launch))
    for death in unmatched_deaths:
        death_t = _num(death.get("t"))
        if session_start is not None and death_t is not None and death_t - session_start < KEEP_S:
            cutoff["deaths"].add(id(death))
            continue
        room = death.get("room")
        for t, name in rooms:
            if name == room and death_t is not None and 0 <= death_t - t < 0.2:
                cutoff["deaths"].add(id(death))
                break
    pool["sessions"] += 1
    pool["launches"].extend(data["launches"])
    pool["deaths"].extend(data["deaths"])
    pool["ids"].extend(data["ids"])
    pool["follows"].extend(data["follows"])
    if data["keys"] and not pool["keys"]:
        pool["keys"] = data["keys"]
    pool["dashes"].extend(data["dashes"])
    pool["duplicateLaunch"] += data["duplicateLaunch"]
    pool["duplicateDeath"] += data["duplicateDeath"]
    pool["probeErrors"] += data["probeErrors"]
    pool["unmatchedLaunches"].extend(unmatched_launches)
    pool["unmatchedDeaths"].extend(unmatched_deaths)
    pool["unmatchedPellets"].extend(unmatched_pellets)
    pool["pairs"].extend(pairs)
    pool["cutoffLaunches"] += len(cutoff["launches"])
    pool["cutoffDeaths"] += len(cutoff["deaths"])
    pool["paths"].append(path)
    pool["session_ends"].append(session_end)
    for name in COUNTERS:
        pool[name] += data[name]
    for key, value in data["missingAttackerByName"].items():
        pool["missingAttackerByName"][key] += value
    for launch, death in pairs:
        pool["by_weapon_pairs"][weapon_of(launch, death)].append((launch, death, path, session_end))
    for death in data["deaths"]:
        pool["by_weapon_deaths"][weapon_of_death(death) or "?"].append(death)
    for launch in data["launches"]:
        pool["by_weapon_launches"][launch.get("weapon") or launch.get("projectile") or "?"].append(
            (launch, path, session_end, cutoff))
    for death in unmatched_deaths:
        pool["by_weapon_unmatched_deaths"][weapon_of_death(death) or "?"].append(death)
    for launch in unmatched_pellets:
        pool["by_weapon_unmatched_pellets"][launch.get("weapon") or "?"].append(launch)
    pool.setdefault("cutoffs", []).append(cutoff)
    pool["joined"].update(joined)
    return data, path, joined


def score_pooled(pool):
    scores = []
    names = sorted(set(pool["by_weapon_deaths"]) | set(pool["by_weapon_launches"]))
    # Pair rows already carry the session path.
    pairs_by = defaultdict(list)
    path_for_launch = {}
    end_for_launch = {}
    cutoff = {"launches": set(), "deaths": set()}
    for cutoff_row in pool.get("cutoffs", []):
        cutoff["launches"].update(cutoff_row["launches"])
        cutoff["deaths"].update(cutoff_row["deaths"])
    for name, rows in pool["by_weapon_pairs"].items():
        for launch, death, path, session_end in rows:
            pairs_by[name].append((launch, death))
            path_for_launch[id(launch)] = path
            end_for_launch[id(launch)] = session_end
    for name in names:
        pairs = pairs_by.get(name, [])
        deaths = pool["by_weapon_deaths"].get(name, [])
        launch_rows = pool["by_weapon_launches"].get(name, [])
        launches = [item[0] for item in launch_rows]
        # Use each launch's own session path when flying.
        path = launch_rows[0][1] if launch_rows else (pool["paths"][0] if pool["paths"] else [])
        session_end = launch_rows[0][2] if launch_rows else None
        # score_weapon flies with one path; for pooled sessions fly per pair.
        score = score_weapon_sessions(
            name, pairs, deaths, launches, pool["by_weapon_unmatched_deaths"].get(name, []),
            pool["by_weapon_unmatched_pellets"].get(name, []),
            path_for_launch, end_for_launch, launch_rows, cutoff)
        scores.append(score)
    return scores


def score_weapon_sessions(name, pairs, deaths, launches, unmatched_deaths, unmatched_pellets,
                          path_for_launch, end_for_launch, launch_rows, cutoff):
    spec = WEAPONS.get(name)
    errors = []
    not_on_hero = sum(1 for death in deaths if death.get("onHero") is not True)
    alive_after = 0
    scored = 0
    for launch, death in pairs:
        path = path_for_launch.get(id(launch), [])
        death_t = _num(death.get("t"))
        dx, dy = _num(death.get("x")), _num(death.get("y"))
        if spec is None or death_t is None or dx is None or dy is None:
            continue
        fire_index = death.get("fireIndex")
        if fire_index is None:
            fire_index = launch.get("fireIndex")
        if spec["pellets"] > 1 and fire_index is None:
            best = None
            for _index, pellet in fly_all_pellets(spec, launch, death_t, path):
                err = math.hypot(pellet[0] - dx, pellet[1] - dy)
                if best is None or err < best[0]:
                    best = (err, pellet)
            if best is not None:
                errors.append(best[0])
        else:
            flown = fly(spec, launch, fire_index if spec["pellets"] > 1 else 0, death_t, path)
            if flown is not None:
                errors.append(math.hypot(flown[0] - dx, flown[1] - dy))
        later = fly(spec, launch, fire_index if spec["pellets"] > 1 else 0, death_t + 0.1, path)
        if later is not None and later[2]:
            alive_after += 1
        scored += 1
    deaths_n = len(deaths)
    median = statistics.median(errors) if errors else None
    p90 = percentile(errors, 0.9) if errors else None
    alive_share = (alive_after / scored) if scored else None
    judged_deaths = [death for death in deaths if id(death) not in cutoff["deaths"]]
    unmatched_judged = [death for death in unmatched_deaths if id(death) not in cutoff["deaths"]]
    death_ghost = (len(unmatched_judged) / len(judged_deaths)) if judged_deaths else None
    expected_ended = 0
    missing_ended = 0
    path_by_launch = {id(item[0]): (item[1], item[2]) for item in launch_rows}
    for launch in launches:
        path, session_end = path_by_launch.get(id(launch), ([], None))
        should, _why = shot_should_have_ended(spec, launch, path, session_end)
        if not should:
            continue
        pellets = spec["pellets"] if spec else 1
        expected_ended += pellets
        missing_ended += sum(1 for item in unmatched_pellets if item is launch)
    launch_ghost = (missing_ended / expected_ended) if expected_ended else None
    reasons = []
    if spec is None:
        verdict = "no model"
        reasons.append("no dead-reckoning model for this weapon")
    elif deaths_n < MIN_DEATHS or not_on_hero < MIN_NOT_ON_HERO:
        verdict = "not enough evidence"
        reasons.append(f"need {MIN_DEATHS} deaths and {MIN_NOT_ON_HERO} not on the hero")
    elif median is None or p90 is None:
        verdict = "not enough evidence"
        reasons.append("could not score matched deaths")
    else:
        fail = False
        if spec.get("auto_fail"):
            fail = True
            reasons.append("163 rules this weapon out (unmodelled spread)")
        if median > MAX_MEDIAN:
            fail = True
            reasons.append(f"median {median:.1f} > {MAX_MEDIAN:.0f}")
        if p90 > MAX_P90:
            fail = True
            reasons.append(f"p90 {p90:.1f} > {MAX_P90:.0f}")
        if death_ghost is not None and death_ghost > MAX_GHOST:
            fail = True
            reasons.append(f"unjoined deaths {death_ghost:.1%} > {MAX_GHOST:.0%}")
        if launch_ghost is not None and launch_ghost > MAX_GHOST:
            fail = True
            reasons.append(f"ended pellets with no death {launch_ghost:.1%} > {MAX_GHOST:.0%}")
        if fail:
            verdict = "fail"
        else:
            verdict = "log limits met, part C unchecked"
            reasons.append("part C is a clip check by eye")
        if spec.get("spread") and not spec.get("auto_fail"):
            reasons.append(f"authored Spread {spec['spread']:g}; measured errors decide")
    return {
        "weapon": name,
        "deaths": deaths_n,
        "notOnHero": not_on_hero,
        "median": median,
        "p90": p90,
        "aliveShare": alive_share,
        "deathGhost": death_ghost,
        "launchGhost": launch_ghost,
        "unmatchedDeaths": len(unmatched_deaths),
        "unmatchedPellets": len(unmatched_pellets),
        "cutoffDeaths": sum(1 for death in deaths if id(death) in cutoff["deaths"]),
        "cutoffLaunches": sum(1 for launch in launches if id(launch) in cutoff["launches"]),
        "verdict": verdict,
        "reasons": reasons,
        "scored": scored,
        "launches": len(launches),
    }


def format_report(paths, obs_rows, missing_probe, pool, scores, candidates, part_a):
    lines = []
    lines.append("shot probe 163 report")
    lines.append("logs: " + ", ".join(Path(path).name for path in paths))
    lines.append(f"sessions: {pool['sessions']}; obs rows: {obs_rows}; "
                 f"obs rows without probe163: {missing_probe}")
    if pool["launches"] or pool["deaths"] or pool["ids"]:
        lines.append("probe163 rows were present.")
    else:
        lines.append("no probe163 rows: existing session logs cannot score this probe. "
                     "The script is tested on synthetic data only until the live session.")
    lines.append(
        "buffer: overflow launches {overflowLaunch}, overflow deaths {overflowDeath}, "
        "lost unsent launches {lostLaunch}, lost unsent deaths {lostDeath}".format(**pool)
    )
    lines.append(
        "skipped: launches missing owner {skipLaunchNoOwner}, missing projectile "
        "{skipLaunchNoProjectile}; deaths hero {skipDeathHero}, no location "
        "{skipDeathNoLocation}; missing attacker {missingAttacker}".format(**pool)
    )
    if pool["missingAttackerByName"]:
        bits = ", ".join(f"{name} {count}" for name, count in sorted(pool["missingAttackerByName"].items()))
        lines.append("  missing attacker by name: " + bits)
    lines.append(
        f"deduped repeats: launches {pool['duplicateLaunch']}, deaths {pool['duplicateDeath']}; "
        f"probe errors {pool['probeErrors']}"
    )
    lines.append(
        f"unmatched launches: {len(pool['unmatchedLaunches'])}; "
        f"unmatched deaths: {len(pool['unmatchedDeaths'])}; "
        f"unmatched pellets: {len(pool['unmatchedPellets'])}"
    )
    lines.append(
        f"cut off by session end or room load: launches {pool['cutoffLaunches']}, "
        f"deaths {pool['cutoffDeaths']}"
    )
    lines.append("")
    lines.append("part A: ids")
    lines.append(
        f"  samples {part_a['samples']}; ProjectileExists true {part_a['existsTrue']}; "
        f"volley IdExists {part_a['volleyIsId']}; dash samples {part_a['dashes']}; "
        f"NearbyDangerId IdExists {part_a['dashIdExists']}"
    )
    if part_a["incomplete"]:
        lines.append("  incomplete group scans:")
        for item in part_a["incomplete"]:
            lines.append(f"    t={item[0]} {item[1]} held={item[2]} examined={item[3]}")
    if part_a["failed"]:
        lines.append("  failed lookups:")
        for item in part_a["failed"]:
            lines.append(f"    t={item[0]} {item[1]} {item[2]}")
    if part_a["nonemptyLists"]:
        lines.append("  a lookup returned ids; follow locations:")
        for item in part_a["nonemptyLists"]:
            lines.append(f"    t={item[0]} {item[1]} {item[2]}")
        for follow in part_a["follows"]:
            lines.append(f"    follow t={follow.get('t')} {follow.get('locs')}")
    elif part_a["samples"]:
        lines.append("  every id list was empty, as 163 expected.")
    else:
        lines.append("  no part A samples.")
    if part_a["keys"]:
        for event, keys in sorted(part_a["keys"].items()):
            names = ", ".join(f"{item.get('k')}:{item.get('t')}" for item in _rows(keys))
            lines.append(f"  {event} keys: {names}")
    else:
        lines.append("  no triggerArgs key sketches.")
    lines.append("")
    lines.append("part B: dead reckoning at death")
    if not scores:
        lines.append("  no weapon rows.")
    for score in scores:
        median = "n/a" if score["median"] is None else f"{score['median']:.1f}"
        p90 = "n/a" if score["p90"] is None else f"{score['p90']:.1f}"
        alive = "n/a" if score["aliveShare"] is None else f"{score['aliveShare']:.1%}"
        death_ghost = "n/a" if score["deathGhost"] is None else f"{score['deathGhost']:.1%}"
        launch_ghost = "n/a" if score["launchGhost"] is None else f"{score['launchGhost']:.1%}"
        lines.append(
            f"  {score['weapon']}: launches {score['launches']}, deaths {score['deaths']}, "
            f"not on hero {score['notOnHero']}, median {median}, p90 {p90}, "
            f"unjoined deaths {death_ghost}, ended pellets with no death {launch_ghost}, "
            f"{score['verdict']}"
        )
        lines.append(
            f"    kinematic still alive 0.1 s after death {alive} "
            "(information only; gate 4 drops a shot on its death event)"
        )
        lines.append(
            f"    unmatched deaths {score['unmatchedDeaths']}, unmatched pellets "
            f"{score['unmatchedPellets']}, cutoff launches {score['cutoffLaunches']}, "
            f"cutoff deaths {score['cutoffDeaths']}"
        )
        for reason in score["reasons"]:
            lines.append(f"    {reason}")
    lines.append("")
    lines.append("part C: candidate launches from outside the inset "
                 "(a person checks the clips; this script does not score the drawing)")
    lines.append("  geometry is not modelled: a wall may have stopped the shot. "
                 "Candidates whose joined death is later than entry + 0.3 s are listed first.")
    for label, _weapon in PART_C:
        rows = candidates[label]
        lines.append(f"  {label}: {len(rows)} candidate(s)")
        for row in rows:
            lines.append(
                f"    launch worldT={row['launch_t']} log_t={row['log_t']} "
                f"owner={row['owner']} volley={row['volley']} entry worldT={row['entry_t']:.3f} "
                f"late death={row['late_death']}"
            )
            for frame in row["frames"]:
                if frame is None:
                    lines.append("      frame unavailable")
                    continue
                lines.append(
                    f"      +{frame['delay']:.1f}s log_t={frame['log_t']} "
                    f"world={frame['world']} screen={frame['screen']}"
                )
    return "\n".join(lines) + "\n"


def analyse(paths):
    pool = empty_pool()
    obs_rows = missing_probe = 0
    candidates = {label: [] for label, _weapon in PART_C}
    for session in iter_sessions(paths):
        obs_rows += session["obs_rows"]
        missing_probe += session["missing_probe"]
        if not session["snapshots"]:
            pool["sessions"] += 1
            continue
        _data, path, joined = analyse_session(session, pool)
        session_c = part_c(_data["launches"], path, joined)
        for label, _weapon in PART_C:
            for row in session_c[label]:
                if len(candidates[label]) < 10:
                    candidates[label].append(row)
    scores = score_pooled(pool)
    part_a = part_a_summary(pool)
    pool["missingAttackerByName"] = dict(pool["missingAttackerByName"])
    text = format_report(paths, obs_rows, missing_probe, pool, scores, candidates, part_a)
    data = {
        "launches": pool["launches"],
        "deaths": pool["deaths"],
        "duplicateLaunch": pool["duplicateLaunch"],
        "duplicateDeath": pool["duplicateDeath"],
        "overflowLaunch": pool["overflowLaunch"],
        "lostLaunch": pool["lostLaunch"],
        "unmatchedLaunches": pool["unmatchedLaunches"],
        "unmatchedDeaths": pool["unmatchedDeaths"],
        "unmatchedPellets": pool["unmatchedPellets"],
        "sessions": pool["sessions"],
    }
    return {
        "text": text,
        "data": data,
        "scores": scores,
        "candidates": candidates,
        "partA": part_a,
        "obsRows": obs_rows,
        "missingProbe": missing_probe,
        "pool": pool,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path)
    args = parser.parse_args(argv)
    result = analyse(args.logs)
    sys.stdout.write(result["text"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
