#!/usr/bin/env python3
"""Score probe 163 logs: dead-reckoned shots against recorded deaths.

Reads live jsonl rows {t, k, f, d} and uses d.info.probe163 plus the hero
path and camera fields needed to place a predicted point. Sessions split on
each file and each hello row, because seq and world time restart.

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

# Game-file constants. Citations are in the 164 and 165 handoffs.
# Angles: 0 = +X, counter-clockwise, world Y grows downwards.
# OffsetZ is the drawn height in EnemyProjectiles.sjson Thing.OffsetZ.
WEAPONS = {
    "LightRangedWeapon": {
        "kind": "straight", "barrel": 55, "pellets": 1, "fan": 0.0,
        "speed": 570.0, "accel": 0.0, "max_speed": 570.0,
        "range": 1200.0, "fuse": 5.0, "homing": False, "spread": 0.0,
        "offset_z": 50.0,
    },
    "LightRangedWeaponElite": {
        "kind": "straight", "barrel": 55, "pellets": 1, "fan": 0.0,
        "speed": 570.0, "accel": 0.0, "max_speed": 570.0,
        "range": 1200.0, "fuse": 5.0, "homing": False, "spread": 20.0,
        "auto_fail": True, "offset_z": 50.0,
    },
    "SpreadShotWeapon": {
        "kind": "straight", "barrel": 70, "pellets": 5, "fan": 25.0,
        "speed": 450.0, "accel": 0.0, "max_speed": 450.0,
        "range": 1600.0, "fuse": 5.0, "homing": False, "spread": 0.0,
        "offset_z": 50.0,
    },
    "SpreadShotMinibossCross": {
        "kind": "straight", "barrel": 0, "pellets": 4, "fan": 90.0,
        "speed": 450.0, "accel": 0.0, "max_speed": 450.0,
        "range": 1600.0, "fuse": 5.0, "homing": False, "spread": 40.0,
        "auto_fail": True, "offset_z": 50.0,
    },
    "RangedBurrowerWeapon": {
        "kind": "homing", "barrel": 85, "pellets": 1, "fan": 0.0,
        "speed": 550.0, "accel": 1000.0, "max_speed": 550.0,
        "range": 1600.0, "fuse": 2.9, "homing": True, "spread": 0.0,
        "adjust": 90.0, "offset_z": 70.0,
    },
    "RangedBurrowerWeaponElite": {
        "kind": "homing", "barrel": 85, "pellets": 1, "fan": 0.0,
        "speed": 550.0, "accel": 1000.0, "max_speed": 550.0,
        "range": 1600.0, "fuse": 2.9, "homing": True, "spread": 0.0,
        "adjust": 90.0, "offset_z": 70.0,
    },
    "FreezeShotWeapon": {
        "kind": "homing", "barrel": 70, "pellets": 1, "fan": 0.0,
        "speed": 410.0, "accel": 0.0, "max_speed": 410.0,
        "range": 3000.0, "fuse": 2.2, "homing": True, "spread": 0.0,
        "adjust": 130.0, "offset_z": 70.0,
    },
    "FreezeShotSpread": {
        "kind": "homing", "barrel": 70, "pellets": 6, "fan": 20.0,
        "speed": 450.0, "accel": 0.0, "max_speed": 450.0,
        "range": 3000.0, "fuse": 2.0, "homing": True, "spread": 0.0,
        "adjust": 75.0, "offset_z": 70.0,
    },
    "HydraDart": {
        "kind": "homing", "barrel": 150, "pellets": 1, "fan": 0.0,
        "speed": 550.0, "accel": 1000.0, "max_speed": 550.0,
        "range": 1600.0, "fuse": 2.9, "homing": True, "spread": 45.0,
        "adjust": 90.0, "offset_z": 80.0,
    },
}

PART_C = (
    ("Witch", "LightRangedWeapon"),
    ("Spreader", "SpreadShotWeapon"),
    ("Dracon", "RangedBurrowerWeapon"),
    ("HydraDart", "HydraDart"),
    ("Gorgon", "FreezeShotWeapon"),
    ("Megagorgon", "FreezeShotSpread"),
)
MIN_DEATHS = 50
MIN_NOT_ON_HERO = 20
MIN_LONG = 20
LONG_FLIGHT = 0.6
MAX_MEDIAN = 40.0
MAX_P90 = 80.0
MAX_GHOST = 0.05
MAX_AMBIGUOUS = 0.05
DT = 1.0 / 60.0
KEEP_S = 6.0
SNAP_SLACK = 0.1
SNAP_GAP = 0.15
SNAP_GAP_SHARE = 0.05
FAN_ORDERS = ("symmetric", "engine")
TURN_SCALES = (0.5, 1.5)
ALTERED_MIN = 20
ID_GROUPS = ("byType", "Standing", "FX_Standing_Add", "FX_Standing_Top", "FX_Add_Top")
COUNTERS = (
    "overflowLaunch", "overflowDeath", "overflowReflect",
    "lostLaunch", "lostDeath", "lostReflect", "lostFollow",
    "skipLaunchNoOwner", "skipLaunchNoProjectile", "skipDeathHero",
    "skipDeathNoLocation", "missingAttacker", "missingAttackerOther",
)
FLIGHT_BINS = (
    ("under 0.3", 0.0, 0.3),
    ("0.3 to 0.6", 0.3, 0.6),
    ("0.6 to 1.0", 0.6, 1.0),
    ("over 1.0", 1.0, 1e9),
)
LIMITS_MET = "log limits met, part C unchecked"
TURN_UNKNOWN = "limits met, but the data can't tell the turn rate"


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
    return {"path": str(path), "index": index, "snapshots": [], "obs_rows": 0, "missing_probe": 0}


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
                    # Split even when obs rows arrived before the first hello.
                    if hello_seen or session["obs_rows"] or session["snapshots"]:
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
                room = obs["room"].get("name") if isinstance(obs.get("room"), dict) else None
                session["snapshots"].append({
                    "log_t": _num(row.get("t")),
                    "frame": row.get("f"),
                    "hero": hero,
                    "camera": camera,
                    "room": room,
                    "probe": probe,
                })
        if session["obs_rows"] or session["snapshots"] or hello_seen:
            yield session


def _row_key(row, fallback):
    seq = row.get("seq")
    if seq is None:
        return ("none", fallback)
    return seq


def dedupe(snapshots):
    launches, deaths, reflects = {}, {}, {}
    ids, follows, dashes = [], [], []
    keys = {}
    counters = {name: 0 for name in COUNTERS}
    missing_by_name = defaultdict(int)
    duplicate_launch = duplicate_death = 0
    probe_errors = 0
    none_seq = 0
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
            none_seq += 1
            key = _row_key(row, none_seq)
            if key in launches:
                duplicate_launch += 1
                continue
            item = dict(row)
            item["worldT"] = _num(row.get("t"))
            item["log_t"] = snap["log_t"]
            item["snap_worldT"] = world_t
            # Prefer the observation room; a probe room can be stale at launch.
            if snap.get("room"):
                item["room"] = snap["room"]
            elif item.get("room") is None:
                item["room"] = probe.get("room")
            launches[key] = item
        for row in _rows(probe.get("deaths")):
            none_seq += 1
            key = _row_key(row, none_seq)
            if key in deaths:
                duplicate_death += 1
                continue
            item = dict(row)
            item["worldT"] = _num(row.get("t"))
            item["log_t"] = snap["log_t"]
            if snap.get("room"):
                item["room"] = snap["room"]
            deaths[key] = item
        for row in _rows(probe.get("reflects")):
            none_seq += 1
            key = _row_key(row, none_seq)
            reflects.setdefault(key, dict(row))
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
        if isinstance(probe.get("keys"), dict):
            for event, sketch in probe["keys"].items():
                keys.setdefault(event, sketch)
        dashes.extend(_rows(probe.get("dashes")))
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
        "reflects": list(reflects.values()),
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
    best = min(path, key=lambda item: abs(item[0] - t))
    if abs(best[0] - t) > SNAP_SLACK:
        return None
    return best


def heading(angle_deg):
    rad = math.radians(angle_deg)
    return math.cos(rad), -math.sin(rad)


def wrap_delta(target, current):
    return (target - current + 180.0) % 360.0 - 180.0


def angle_of(dx, dy):
    return math.degrees(math.atan2(-dy, dx))


def fan_offsets(pellets, fan, order):
    if pellets <= 1:
        return [0.0]
    if order == "engine":
        offsets = [0.0]
        step = 1
        while len(offsets) < pellets:
            offsets.append(-step * fan)
            if len(offsets) < pellets:
                offsets.append(step * fan)
            step += 1
        return offsets
    mid = (pellets - 1) / 2.0
    return [(i - mid) * fan for i in range(pellets)]


def pellet_angles(spec, facing, fire_index, order="symmetric"):
    offsets = fan_offsets(spec["pellets"], spec["fan"], order)
    angles = [facing + offset for offset in offsets]
    if fire_index is None:
        return list(enumerate(angles))
    index = int(fire_index)
    if 0 <= index < len(angles):
        return [(index, angles[index])]
    return list(enumerate(angles))


def barrel_length(spec, angle, full=False):
    if full:
        return spec["barrel"]
    return spec["barrel"] * (1.0 - 0.35 * abs(math.sin(math.radians(angle))))


def fly(spec, launch, fire_index, until_t, path, order="symmetric", full_barrel=False,
        adjust_scale=1.0):
    """Dead-reckon one pellet. Returns (x, y, alive, angle)."""
    t0 = _num(launch.get("t"))
    x = _num(launch.get("x"))
    y = _num(launch.get("y"))
    facing = _num(launch.get("angle"))
    if None in (t0, x, y, facing, until_t):
        return None
    dx, dy = heading(facing)
    barrel = barrel_length(spec, facing, full=full_barrel)
    x += barrel * dx
    y += barrel * dy
    chosen = pellet_angles(spec, facing, fire_index, order)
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
                limit = spec.get("adjust", 0.0) * adjust_scale * step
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


def fly_all_pellets(spec, launch, until_t, path, order="symmetric"):
    facing = _num(launch.get("angle"))
    if facing is None:
        return []
    out = []
    for index, _angle in pellet_angles(spec, facing, None, order):
        flown = fly(spec, launch, index, until_t, path, order=order)
        if flown is not None:
            out.append((index, flown))
    return out


def weapon_of_death(death):
    return death.get("weapon") or death.get("name")


def weapon_of(launch, death):
    return (death.get("weapon") if death else None) or (launch.get("weapon") if launch else None) \
        or (death.get("name") if death else None) or (launch.get("projectile") if launch else None)


def launch_matches_death(launch, death):
    if launch.get("volley") is None or death.get("volley") is None:
        return False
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
    """Join on owner and volley. Volley None never matches.

    One death per launch and FireIndex. An ownerless death that fits more
    than one launch is ambiguous and is not scored. The launches it could
    belong to are held out of the ended-pellet count.
    """
    pairs = []
    unmatched_deaths = []
    ambiguous = []
    ambiguous_launches = set()
    joined = defaultdict(list)
    used_slots = set()
    for death in sorted(deaths, key=lambda row: _num(row.get("t")) or 0.0):
        if death.get("volley") is None:
            unmatched_deaths.append(death)
            continue
        candidates = [launch for launch in launches if launch_matches_death(launch, death)]
        if not candidates:
            unmatched_deaths.append(death)
            continue
        if death.get("owner") is None and len(candidates) > 1:
            ambiguous.append(death)
            for launch in candidates:
                ambiguous_launches.add(id(launch))
            continue
        launch = candidates[0] if len(candidates) == 1 else max(
            candidates, key=lambda row: _num(row.get("t")) or 0.0)
        slot = (id(launch), death.get("fireIndex"))
        if death.get("fireIndex") is not None and slot in used_slots:
            unmatched_deaths.append(death)
            continue
        if death.get("fireIndex") is not None:
            used_slots.add(slot)
        joined[id(launch)].append(death)
        pairs.append((launch, death))
    unmatched_pellets = []
    for launch in launches:
        spec = WEAPONS.get(launch.get("weapon"))
        expected = spec["pellets"] if spec else 1
        got = joined.get(id(launch), [])
        indexes = {death.get("fireIndex") for death in got if death.get("fireIndex") is not None}
        none_index = sum(1 for death in got if death.get("fireIndex") is None)
        have = len(indexes) + none_index
        for _ in range(max(0, expected - have)):
            unmatched_pellets.append(launch)
    unmatched_launches = [row for row in launches if not joined.get(id(row))]
    return (pairs, unmatched_launches, unmatched_deaths, unmatched_pellets, joined,
            ambiguous, ambiguous_launches)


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


def choose_fan(spec, pairs):
    """Pick a fan hypothesis from death Angle, never from position error.

    Homing fans are not chosen here: death Angle is after the turn, so both
    orders are scored and printed.
    """
    if spec is None or spec["pellets"] <= 1 or spec.get("homing"):
        return "symmetric", {order: None for order in FAN_ORDERS}
    scores, means = {}, {}
    for order in FAN_ORDERS:
        errors = []
        for launch, death in pairs:
            if death.get("deflected") is True:
                continue
            angle = _num(death.get("angle"))
            facing = _num(launch.get("angle"))
            index = death.get("fireIndex")
            if angle is None or facing is None or index is None:
                continue
            predicted = pellet_angles(spec, facing, index, order)[0][1]
            errors.append(abs(wrap_delta(angle, predicted)))
        # Median, so one odd shot can't decide; the mean only breaks a tie.
        scores[order] = statistics.median(errors) if errors else None
        means[order] = statistics.fmean(errors) if errors else None
    usable = {order: value for order, value in scores.items() if value is not None}
    if not usable:
        return "symmetric", scores
    chosen = min(usable, key=lambda order: (usable[order], means[order]))
    return chosen, scores


def along_cross(pred, death, angle):
    hx, hy = heading(angle)
    dx = death[0] - pred[0]
    dy = death[1] - pred[1]
    along = dx * hx + dy * hy
    cross = dx * (-hy) + dy * hx
    return along, cross


def flight_bin(flight):
    for name, lo, hi in FLIGHT_BINS:
        if lo <= flight < hi or (name == "over 1.0" and flight >= 1.0):
            return name
    return "over 1.0"


def expected_end_kind(spec, launch, death_t):
    t0 = _num(launch.get("t"))
    if spec is None or t0 is None or death_t is None:
        return "unknown"
    range_t = spec["range"] / spec["speed"] if spec["speed"] else spec["fuse"]
    end_t = min(spec["fuse"], range_t)
    flight = death_t - t0
    if flight + 0.05 >= spec["fuse"] and spec["fuse"] <= range_t:
        return "fuse"
    if flight + 0.05 >= range_t and range_t <= spec["fuse"]:
        return "range"
    if flight + 1e-9 < end_t:
        return "earlier"
    return "fuse" if spec["fuse"] <= range_t else "range"


def room_end(path, launch_t, launch_room):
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
    end_t = min(fuse, range_t)
    loaded_until = room_end(path, t0, launch.get("room"))
    horizon = session_end if loaded_until is None else min(session_end, loaded_until)
    if horizon is None:
        return False, "no session clock"
    if horizon + 1e-9 >= t0 + end_t or horizon + 1e-9 >= t0 + KEEP_S:
        return True, None
    if loaded_until is not None and loaded_until < t0 + end_t:
        return False, "room load"
    return False, "session end"


def in_inset(hero, point):
    if hero is None or point is None:
        return False
    return (abs(point[0] - hero[0]) <= CAMERA_HALF_WIDTH
            and abs(point[1] - hero[1]) <= CAMERA_HALF_HEIGHT)


def camera_centre(camera, hero):
    if not camera:
        return hero, "hero"
    if camera.get("clamp") or (camera.get("room") or {}).get("clampIds"):
        return None, "clamp"
    position = camera.get("position")
    request = camera.get(position) if position in ("lock", "pan") else None
    targets = camera.get("targets") or []
    if camera.get("trackingPlayer") is True:
        return hero, "hero"
    if len(targets) != 1:
        return None, "targets"
    centre = (_num(targets[0].get("x")), _num(targets[0].get("y")))
    if centre[0] is None:
        return None, "targets"
    hero_id = camera.get("heroId")
    if request and targets[0].get("id") != hero_id:
        return centre, "other"
    if isinstance(request, dict) and targets[0].get("id") == hero_id:
        ox = _num(request.get("OffsetX")) or 0.0
        oy = _num(request.get("OffsetY")) or 0.0
        centre = (centre[0] + ox, centre[1] + oy)
    return centre, "target"


def screen_point(world, camera, hero, offset_z=0.0):
    zoom = _num((camera or {}).get("zoom")) or 1.0
    width = _num((camera or {}).get("width")) or 1920.0
    height = _num((camera or {}).get("height")) or 1080.0
    centre, why = camera_centre(camera, hero)
    if centre is None:
        return None, why
    # Inferred: world Y grows downwards, so drawn height OffsetZ lifts the
    # sprite by subtracting OffsetZ from world Y. Not a live measurement.
    drawn_y = world[1] - (offset_z or 0.0)
    sx = width / 2.0 + (world[0] - centre[0]) * zoom
    sy = height / 2.0 + (drawn_y - centre[1]) * zoom
    # Recorder: crop 66 px menu bar, scale to 960. Measured 960x602 clips
    # place the 960x540 picture at y+42. See agent/runs.py and camera_view.md.
    clip = (0.5 * sx, 0.5 * sy + 42.0)
    return (sx, sy, clip), why


def predicted_entry(spec, launch, path, order):
    t0 = _num(launch.get("t"))
    if t0 is None or spec is None:
        return None, None
    t = t0
    end = t0 + spec["fuse"]
    while t <= end:
        hero = hero_at(path, t)
        pellets = fly_all_pellets(spec, launch, t, path, order)
        if not pellets or hero is None:
            return None, None
        for index, flown in pellets:
            if in_inset(hero, (flown[0], flown[1])):
                return t, index
        if all(not item[1][2] for item in pellets) and t > t0:
            return None, None
        t += 0.05
    return None, None


def launch_altered(launch):
    speed = _num(launch.get("speed"))
    changed = speed is not None and abs(speed - 1.0) > 1e-9
    return bool(launch.get("slow") or launch.get("frenzy") or changed)


def snapshot_gaps(snapshots):
    """Share of consecutive probe snapshots more than 0.15 s apart, outside loads."""
    pairs = 0
    wide = 0
    prev_t = None
    prev_room = None
    for snap in snapshots:
        world = _num((snap.get("probe") or {}).get("worldT"))
        room = snap.get("room")
        if world is None:
            continue
        if prev_t is not None and (prev_room is None or room is None or room == prev_room):
            pairs += 1
            if world - prev_t > SNAP_GAP:
                wide += 1
        prev_t, prev_room = world, room
    share = (wide / pairs) if pairs else 0.0
    return {"pairs": pairs, "wide": wide, "share": share, "sparse": share > SNAP_GAP_SHARE}


def part_c_session(launches, path, joined, order_by_weapon):
    rows = []
    weapons = {weapon: label for label, weapon in PART_C}
    for launch in launches:
        label = weapons.get(launch.get("weapon"))
        spec = WEAPONS.get(launch.get("weapon"))
        if label is None or spec is None:
            continue
        hero = (_num(launch.get("heroX")), _num(launch.get("heroY")))
        origin = (_num(launch.get("x")), _num(launch.get("y")))
        if None in hero or None in origin or in_inset(hero, origin):
            continue
        order = order_by_weapon.get(launch.get("weapon"), "symmetric")
        entry, pellet = predicted_entry(spec, launch, path, order)
        if entry is None:
            continue
        deaths = joined.get(id(launch), [])
        late = any((_num(death.get("t")) or 0) > entry + 0.3 for death in deaths)
        frames = []
        skip = None
        offset_z = spec.get("offset_z") or 0.0
        for delay in (0.1, 0.3):
            flown = fly(spec, launch, pellet, entry + delay, path, order=order)
            snap = snap_at(path, entry + delay)
            if flown is None or snap is None:
                frames.append(None)
                skip = "snapshot more than 0.1 s away"
                continue
            screen, why = screen_point((flown[0], flown[1]), snap[4], (snap[1], snap[2]))
            lifted, _why2 = screen_point(
                (flown[0], flown[1]), snap[4], (snap[1], snap[2]), offset_z=offset_z)
            if screen is None:
                skip = why
                frames.append(None)
                continue
            frames.append({
                "delay": delay, "worldT": entry + delay, "log_t": snap[3],
                "world": (round(flown[0], 1), round(flown[1], 1)),
                "screen": (round(screen[0], 1), round(screen[1], 1)),
                "clip": (round(screen[2][0], 1), round(screen[2][1], 1)),
                "clipOffsetZ": None if lifted is None else (
                    round(lifted[2][0], 1), round(lifted[2][1], 1)),
                "offsetZ": offset_z,
            })
        if skip and all(frame is None for frame in frames):
            continue
        rows.append({
            "label": label, "weapon": launch.get("weapon"),
            "launch_t": launch.get("t"), "log_t": launch.get("log_t"),
            "owner": launch.get("owner"), "ownerName": launch.get("ownerName"),
            "volley": launch.get("volley"), "entry_t": entry, "pellet": pellet,
            "late_death": late, "room": launch.get("room"),
            "x": launch.get("x"), "y": launch.get("y"), "angle": launch.get("angle"),
            "heroX": launch.get("heroX"), "heroY": launch.get("heroY"),
            "offsetZ": offset_z, "frames": frames,
        })
    return rows


def rank_part_c(rows):
    chosen = {label: [] for label, _weapon in PART_C}
    per_room = defaultdict(int)
    ordered = sorted(rows, key=lambda row: (not row["late_death"], row["launch_t"] or 0))
    for row in ordered:
        label = row["label"]
        room = row.get("room") or "?"
        if len(chosen[label]) >= 10 or per_room[(label, room)] >= 3:
            continue
        chosen[label].append(row)
        per_room[(label, room)] += 1
    return chosen


def part_a_summary(data):
    ids = data["ids"]
    nonempty, incomplete, failed = [], [], []
    for row in ids:
        for key in ID_GROUPS:
            values = row.get(key) or []
            if values:
                nonempty.append((row.get("t"), key, values))
            if row.get(key + "Incomplete"):
                incomplete.append((row.get("t"), key, row.get(key + "Held"), row.get(key + "Examined")))
            if row.get(key + "Ok") is False:
                failed.append((row.get("t"), key, "lookup"))
            if row.get(key + "NameFail"):
                failed.append((row.get("t"), key, f"GetName {row.get(key + 'NameFail')}"))
            if row.get(key + "EmptyValid") is False and not values:
                failed.append((row.get("t"), key, "empty after shot ended"))
    return {
        "samples": len(ids),
        "existsTrue": sum(1 for row in ids if row.get("exists") is True),
        "nonemptyLists": nonempty,
        "incomplete": incomplete,
        "failed": failed,
        "volleyIsId": sum(1 for row in ids if row.get("volleyIsId") is True),
        "follows": data["follows"],
        "keys": data["keys"],
        "dashes": len(data["dashes"]),
        "dashIdExists": sum(1 for row in data["dashes"] if row.get("idExists") is True),
        "reflects": len(data.get("reflects") or []),
    }


def empty_pool():
    pool = {
        "launches": [], "deaths": [], "reflects": [], "ids": [], "follows": [],
        "keys": {}, "dashes": [], "duplicateLaunch": 0, "duplicateDeath": 0,
        "probeErrors": 0, "unmatchedLaunches": [], "unmatchedDeaths": [],
        "unmatchedPellets": [], "ambiguous": [], "pairs": [], "sessions": 0,
        "cutoffLaunches": 0, "cutoffDeaths": 0,
        "missingAttackerByName": defaultdict(int),
        "by_weapon_pairs": defaultdict(list),
        "by_weapon_deaths": defaultdict(list),
        "by_weapon_launches": defaultdict(list),
        "by_weapon_unmatched_deaths": defaultdict(list),
        "by_weapon_unmatched_pellets": defaultdict(list),
        "by_weapon_ambiguous_launches": defaultdict(set),
        "paths": [], "cutoffs": [], "joined": {}, "part_c_rows": [],
        "session_lossy": [], "session_sparse": [],
        "heroOwned": 0, "slowLaunches": 0, "speedLaunches": 0, "frenzyLaunches": 0,
        "gapPairs": 0, "gapWide": 0,
    }
    for name in COUNTERS:
        pool[name] = 0
    return pool


def cutoff_death(death, session_start, session_end, path):
    death_t = _num(death.get("t"))
    if death_t is None:
        return True
    if session_start is not None and death_t - session_start < KEEP_S:
        return True
    if session_end is not None and session_end - death_t < 0.0:
        return True
    room = death.get("room")
    last_room_t = None
    for t, _x, _y, _log, _cam, name in path:
        if name == room:
            last_room_t = t
        elif last_room_t is not None and name != room and death_t >= t:
            return True
    return False


def analyse_session(session, pool):
    snapshots = session["snapshots"]
    data = dedupe(snapshots)
    path = hero_path(snapshots)
    session_end = path[-1][0] if path else None
    session_start = path[0][0] if path else None
    (pairs, unmatched_launches, unmatched_deaths, unmatched_pellets, joined,
     ambiguous, ambiguous_launches) = match_pairs(data["launches"], data["deaths"])
    cutoff = {"launches": set(), "deaths": set()}
    for launch in data["launches"]:
        spec = WEAPONS.get(launch.get("weapon"))
        should, why = shot_should_have_ended(spec, launch, path, session_end)
        if not should and why in ("room load", "session end"):
            cutoff["launches"].add(id(launch))
    for death in data["deaths"]:
        if cutoff_death(death, session_start, session_end, path):
            cutoff["deaths"].add(id(death))
    lossy = any(data[name] for name in (
        "overflowLaunch", "overflowDeath", "lostLaunch", "lostDeath"))
    gaps = snapshot_gaps(snapshots)
    pool["sessions"] += 1
    pool["session_lossy"].append(lossy)
    pool["session_sparse"].append(gaps["sparse"])
    pool["gapPairs"] += gaps["pairs"]
    pool["gapWide"] += gaps["wide"]
    for key in ("launches", "deaths", "reflects", "ids", "follows", "dashes"):
        pool[key].extend(data[key])
    for event, sketch in data["keys"].items():
        pool["keys"].setdefault(event, sketch)
    pool["duplicateLaunch"] += data["duplicateLaunch"]
    pool["duplicateDeath"] += data["duplicateDeath"]
    pool["probeErrors"] += data["probeErrors"]
    pool["unmatchedLaunches"].extend(unmatched_launches)
    pool["unmatchedDeaths"].extend(unmatched_deaths)
    pool["unmatchedPellets"].extend(unmatched_pellets)
    pool["ambiguous"].extend(ambiguous)
    pool["pairs"].extend(pairs)
    pool["cutoffLaunches"] += len(cutoff["launches"])
    pool["cutoffDeaths"] += len(cutoff["deaths"])
    pool["paths"].append(path)
    pool["cutoffs"].append(cutoff)
    pool["joined"].update(joined)
    pool["heroOwned"] += sum(1 for death in data["deaths"] if death.get("heroOwned") is True)
    for launch in data["launches"]:
        if launch.get("slow") is True:
            pool["slowLaunches"] += 1
        speed = _num(launch.get("speed"))
        if speed is not None and abs(speed - 1.0) > 1e-9:
            pool["speedLaunches"] += 1
        if launch.get("frenzy") is True:
            pool["frenzyLaunches"] += 1
    for name in COUNTERS:
        pool[name] += data[name]
    for key, value in data["missingAttackerByName"].items():
        pool["missingAttackerByName"][key] += value
    order_by_weapon = {}
    by_weapon_pairs = defaultdict(list)
    for launch, death in pairs:
        by_weapon_pairs[weapon_of(launch, death)].append((launch, death))
    sparse = gaps["sparse"]
    for name, weapon_pairs in by_weapon_pairs.items():
        spec = WEAPONS.get(name)
        order, _scores = choose_fan(spec, weapon_pairs)
        order_by_weapon[name] = order
        for launch, death in weapon_pairs:
            pool["by_weapon_pairs"][name].append(
                (launch, death, path, session_end, order, lossy, sparse))
    for death in data["deaths"]:
        pool["by_weapon_deaths"][weapon_of_death(death) or "?"].append(death)
    for launch in data["launches"]:
        name = launch.get("weapon") or launch.get("projectile") or "?"
        pool["by_weapon_launches"][name].append(
            (launch, path, session_end, cutoff, lossy, sparse))
        if id(launch) in ambiguous_launches:
            pool["by_weapon_ambiguous_launches"][name].add(id(launch))
    for death in unmatched_deaths:
        pool["by_weapon_unmatched_deaths"][weapon_of_death(death) or "?"].append(death)
    for launch in unmatched_pellets:
        pool["by_weapon_unmatched_pellets"][launch.get("weapon") or "?"].append(launch)
    pool["part_c_rows"].extend(part_c_session(data["launches"], path, joined, order_by_weapon))
    return data, path, joined


def _limits_fail(spec, median, p90, long_median, long_p90, death_ghost, launch_ghost):
    fail = False
    reasons = []
    if spec.get("auto_fail"):
        fail = True
        reasons.append("163 rules this weapon out (unmodelled spread)")
    if median > MAX_MEDIAN or long_median > MAX_MEDIAN:
        fail = True
        reasons.append(f"median {median:.1f} / long {long_median:.1f} > {MAX_MEDIAN:.0f}")
    if p90 > MAX_P90 or long_p90 > MAX_P90:
        fail = True
        reasons.append(f"p90 {p90:.1f} / long {long_p90:.1f} > {MAX_P90:.0f}")
    if death_ghost is not None and death_ghost > MAX_GHOST:
        fail = True
        reasons.append(f"unjoined deaths {death_ghost:.1%} > {MAX_GHOST:.0%}")
    if launch_ghost is not None and launch_ghost > MAX_GHOST:
        fail = True
        reasons.append(f"ended pellets with no death {launch_ghost:.1%} > {MAX_GHOST:.0%}")
    return fail, reasons


def _score_errors(spec, pair_rows, order, adjust_scale=1.0):
    errors, full_errors = [], []
    alongs, crosses = [], []
    bins = {label: [] for label, _lo, _hi in FLIGHT_BINS}
    long_errors = []
    angle_errors = []
    skipped_endings = 0
    no_index = 0
    scored_deaths = []
    mid_paths = []
    for launch, death, path, _end, _order, _lossy, _sparse in pair_rows:
        if death.get("heroOwned") is True:
            skipped_endings += 1
            continue
        if death.get("deflected") or death.get("killedVictim"):
            skipped_endings += 1
            continue
        if spec and spec["pellets"] > 1 and death.get("fireIndex") is None:
            no_index += 1
            continue
        death_t = _num(death.get("t"))
        dx, dy = _num(death.get("x")), _num(death.get("y"))
        launch_t = _num(launch.get("t"))
        if spec is None or None in (death_t, dx, dy, launch_t):
            continue
        fire_index = death.get("fireIndex")
        index = fire_index if spec["pellets"] > 1 else 0
        flown = fly(spec, launch, index, death_t, path, order=order, adjust_scale=adjust_scale)
        full = fly(spec, launch, index, death_t, path, order=order, full_barrel=True,
                   adjust_scale=adjust_scale)
        if flown is None:
            continue
        err = math.hypot(flown[0] - dx, flown[1] - dy)
        errors.append(err)
        if full is not None:
            full_errors.append(math.hypot(full[0] - dx, full[1] - dy))
        along, cross = along_cross((flown[0], flown[1]), (dx, dy), flown[3])
        alongs.append(along)
        crosses.append(cross)
        flight = death_t - launch_t
        bins[flight_bin(flight)].append(err)
        if flight >= LONG_FLIGHT:
            long_errors.append(err)
        logged_angle = _num(death.get("angle"))
        if logged_angle is not None:
            angle_errors.append(abs(wrap_delta(logged_angle, flown[3])))
        scored_deaths.append(death)
        if spec.get("homing") and flight > 0:
            mid_t = launch_t + 0.5 * flight
            mid = fly(spec, launch, index, mid_t, path, order=order, adjust_scale=adjust_scale)
            if mid is not None:
                mid_paths.append((mid[0], mid[1]))
            else:
                mid_paths.append(None)
        else:
            mid_paths.append(None)
    return {
        "errors": errors, "full_errors": full_errors, "alongs": alongs, "crosses": crosses,
        "bins": bins, "long_errors": long_errors, "angle_errors": angle_errors,
        "skipped_endings": skipped_endings, "no_index": no_index,
        "scored_deaths": scored_deaths, "mid_paths": mid_paths,
    }


def _ghost_counts(spec, launch_rows, unmatched_pellets, pair_rows, cutoff, held_launches,
                  treat_held_as_ghosts=False):
    expected_ended = 0
    missing_ended = 0
    ghost_kinds = defaultdict(int)
    joined_deaths = {id(launch): death for launch, death, *_rest in pair_rows}
    held_n = 0
    for launch, path, session_end, _cutoff, _lossy, _sparse in launch_rows:
        should, _why = shot_should_have_ended(spec, launch, path, session_end)
        if not should:
            continue
        held = id(launch) in held_launches
        if held:
            held_n += 1
            if not treat_held_as_ghosts:
                continue
        pellets = spec["pellets"] if spec else 1
        expected_ended += pellets
        missing = sum(1 for item in unmatched_pellets if item is launch)
        missing_ended += missing
        if missing:
            death = joined_deaths.get(id(launch))
            kind = expected_end_kind(spec, launch, _num(death.get("t")) if death else None)
            ghost_kinds[kind] += missing
    launch_ghost = (missing_ended / expected_ended) if expected_ended else None
    return launch_ghost, ghost_kinds, expected_ended, missing_ended, held_n


def _verdict_from_stats(spec, scored, not_on_hero, long_n, median, p90, long_median, long_p90,
                        death_ghost, launch_ghost, lossy, sparse, no_index, ambiguous_share,
                        ghost_if_held):
    reasons = []
    if spec is None:
        return "no model", ["no dead-reckoning model for this weapon"]
    if scored < MIN_DEATHS or not_on_hero < MIN_NOT_ON_HERO or long_n < MIN_LONG:
        return "not enough evidence", [
            f"need {MIN_DEATHS} scored deaths, {MIN_NOT_ON_HERO} scored not on the hero, "
            f"and {MIN_LONG} flights of at least {LONG_FLIGHT} s"]
    if median is None or p90 is None or long_median is None or long_p90 is None:
        return "not enough evidence", ["could not score matched deaths"]
    fail, reasons = _limits_fail(
        spec, median, p90, long_median, long_p90, death_ghost, launch_ghost)
    if fail and lossy and (death_ghost or 0) <= MAX_GHOST and (launch_ghost or 0) <= MAX_GHOST:
        verdict = "fail"
    elif fail and lossy:
        verdict = "inconclusive"
        reasons.append("rows were lost or overflowed in a session")
    elif fail:
        verdict = "fail"
    else:
        verdict = LIMITS_MET
        reasons.append("part C is a clip check by eye")
    if spec.get("spread") and not spec.get("auto_fail"):
        reasons.append(f"authored Spread {spec['spread']:g}; measured errors decide")
    if no_index:
        reasons.append(f"{no_index} multi-pellet deaths without FireIndex were not scored")
        if verdict == LIMITS_MET:
            verdict = "not enough evidence"
    if sparse:
        reasons.append(
            "consecutive snapshots more than 0.15 s apart in more than 5% of cases; "
            "the session may have run without --obs-every 1")
        verdict = "inconclusive"
    if ambiguous_share is not None and ambiguous_share > MAX_AMBIGUOUS:
        held_fail, _held_reasons = _limits_fail(
            spec, median, p90, long_median, long_p90, death_ghost, ghost_if_held)
        held_verdict = "fail" if held_fail else LIMITS_MET
        current_core = "fail" if fail else LIMITS_MET
        if held_verdict != current_core:
            reasons.append(
                f"ambiguous ownerless launches {ambiguous_share:.1%} > {MAX_AMBIGUOUS:.0%} "
                "and would change the verdict")
            verdict = "inconclusive"
    return verdict, reasons


def score_weapon_sessions(name, pair_rows, deaths, launch_rows, unmatched_deaths,
                          unmatched_pellets, cutoff, held_launches, order=None):
    spec = WEAPONS.get(name)
    if order is None:
        order = pair_rows[0][4] if pair_rows else "symmetric"
    fan_scores = None
    fan_verdicts = None
    if spec and spec["pellets"] > 1 and not spec.get("homing"):
        _chosen, fan_scores = choose_fan(spec, [(row[0], row[1]) for row in pair_rows])
        order = _chosen
    scored_pack = _score_errors(spec, pair_rows, order) if spec else {
        "errors": [], "full_errors": [], "alongs": [], "crosses": [],
        "bins": {label: [] for label, _lo, _hi in FLIGHT_BINS},
        "long_errors": [], "angle_errors": [], "skipped_endings": 0, "no_index": 0,
        "scored_deaths": [], "mid_paths": [],
    }
    errors = scored_pack["errors"]
    long_errors = scored_pack["long_errors"]
    scored_deaths = scored_pack["scored_deaths"]
    not_on_hero = sum(1 for death in scored_deaths if death.get("onHero") is not True)
    deaths_n = len(deaths)
    median = statistics.median(errors) if errors else None
    p90 = percentile(errors, 0.9) if errors else None
    long_median = statistics.median(long_errors) if long_errors else None
    long_p90 = percentile(long_errors, 0.9) if long_errors else None
    judged_deaths = [death for death in deaths if id(death) not in cutoff["deaths"]]
    unmatched_judged = [death for death in unmatched_deaths if id(death) not in cutoff["deaths"]]
    death_ghost = (len(unmatched_judged) / len(judged_deaths)) if judged_deaths else None
    launch_ghost, ghost_kinds, _exp, _miss, held_n = _ghost_counts(
        spec, launch_rows, unmatched_pellets, pair_rows, cutoff, held_launches)
    ghost_if_held, _k, _e, _m, _h = _ghost_counts(
        spec, launch_rows, unmatched_pellets, pair_rows, cutoff, held_launches,
        treat_held_as_ghosts=True)
    lossy = any(item[4] for item in launch_rows)
    sparse = any(item[5] for item in launch_rows) if launch_rows else False
    launches_n = len(launch_rows)
    ambiguous_share = (held_n / launches_n) if launches_n else None
    hero_owned = sum(1 for death in deaths if death.get("heroOwned") is True)
    angle_median = statistics.median(scored_pack["angle_errors"]) if scored_pack["angle_errors"] else None
    angle_p90 = percentile(scored_pack["angle_errors"], 0.9) if scored_pack["angle_errors"] else None

    verdict, reasons = _verdict_from_stats(
        spec, len(errors), not_on_hero, len(long_errors), median, p90, long_median, long_p90,
        death_ghost, launch_ghost, lossy, sparse, scored_pack["no_index"],
        ambiguous_share, ghost_if_held)

    turn_check = None
    if spec and spec.get("homing") and verdict in (LIMITS_MET, TURN_UNKNOWN):
        wrong_meet = []
        max_mid = 0.0
        true_mids = scored_pack["mid_paths"]
        for scale in TURN_SCALES:
            other = _score_errors(spec, pair_rows, order, adjust_scale=scale)
            other_median = statistics.median(other["errors"]) if other["errors"] else None
            other_p90 = percentile(other["errors"], 0.9) if other["errors"] else None
            other_long_m = statistics.median(other["long_errors"]) if other["long_errors"] else None
            other_long_p = percentile(other["long_errors"], 0.9) if other["long_errors"] else None
            other_fail, _r = _limits_fail(
                spec, other_median or 1e9, other_p90 or 1e9, other_long_m or 1e9,
                other_long_p or 1e9, death_ghost, launch_ghost)
            if (other_median is not None and other_p90 is not None
                    and other_long_m is not None and other_long_p is not None
                    and not other_fail):
                wrong_meet.append(scale)
            for left, right in zip(true_mids, other["mid_paths"]):
                if left is None or right is None:
                    continue
                max_mid = max(max_mid, math.hypot(left[0] - right[0], left[1] - right[1]))
        turn_check = {
            "wrongMeet": wrong_meet, "maxMid": max_mid,
            "angleMedian": angle_median, "angleP90": angle_p90,
        }
        if wrong_meet:
            verdict = TURN_UNKNOWN
            reasons.append(
                f"{TURN_UNKNOWN}; largest mid-flight distance {max_mid:.1f}; "
                f"death Angle median {angle_median if angle_median is not None else 'n/a'}")

    if spec and spec.get("homing") and spec["pellets"] > 1:
        fan_verdicts = {}
        fan_scores = {}
        for fan_order in FAN_ORDERS:
            pack = _score_errors(spec, pair_rows, fan_order)
            fan_errors = pack["errors"]
            fan_long = pack["long_errors"]
            fan_median = statistics.median(fan_errors) if fan_errors else None
            fan_p90 = percentile(fan_errors, 0.9) if fan_errors else None
            fan_long_m = statistics.median(fan_long) if fan_long else None
            fan_long_p = percentile(fan_long, 0.9) if fan_long else None
            fan_not = sum(1 for death in pack["scored_deaths"] if death.get("onHero") is not True)
            fan_verdict, _fr = _verdict_from_stats(
                spec, len(fan_errors), fan_not, len(fan_long), fan_median, fan_p90,
                fan_long_m, fan_long_p, death_ghost, launch_ghost, lossy, sparse,
                pack["no_index"], ambiguous_share, ghost_if_held)
            fan_verdicts[fan_order] = fan_verdict
            fan_scores[fan_order] = fan_median
        if fan_verdicts["symmetric"] != fan_verdicts["engine"]:
            verdict = "undecided fan"
            reasons.append(
                f"symmetric fan {fan_verdicts['symmetric']}; "
                f"engine fan {fan_verdicts['engine']}")
        else:
            order = "both"
            reasons.append(
                f"both fan orders scored; symmetric median {fan_scores['symmetric']}, "
                f"engine median {fan_scores['engine']}")

    return {
        "weapon": name, "deaths": deaths_n, "scored": len(errors),
        "notOnHero": not_on_hero,
        "median": median, "p90": p90, "longMedian": long_median, "longP90": long_p90,
        "longN": len(long_errors),
        "fullMedian": statistics.median(scored_pack["full_errors"]) if scored_pack["full_errors"] else None,
        "along": statistics.median(scored_pack["alongs"]) if scored_pack["alongs"] else None,
        "cross": statistics.median(scored_pack["crosses"]) if scored_pack["crosses"] else None,
        "bins": {label: (statistics.median(vals) if vals else None, len(vals))
                 for label, vals in scored_pack["bins"].items()},
        "deathGhost": death_ghost, "launchGhost": launch_ghost,
        "ghostKinds": dict(ghost_kinds),
        "unmatchedDeaths": len(unmatched_deaths),
        "unmatchedPellets": len(unmatched_pellets),
        "skippedEndings": scored_pack["skipped_endings"], "noIndex": scored_pack["no_index"],
        "fanOrder": order, "fanScores": fan_scores, "fanVerdicts": fan_verdicts,
        "cutoffDeaths": sum(1 for death in deaths if id(death) in cutoff["deaths"]),
        "cutoffLaunches": sum(1 for item in launch_rows if id(item[0]) in cutoff["launches"]),
        "verdict": verdict, "reasons": reasons,
        "launches": launches_n, "heldLaunches": held_n,
        "heroOwned": hero_owned, "angleMedian": angle_median, "angleP90": angle_p90,
        "turnCheck": turn_check,
        "alteredLaunches": sum(1 for item in launch_rows if launch_altered(item[0])),
    }


def score_pooled(pool):
    cutoff = {"launches": set(), "deaths": set()}
    for row in pool["cutoffs"]:
        cutoff["launches"].update(row["launches"])
        cutoff["deaths"].update(row["deaths"])
    scores = []
    names = sorted(set(pool["by_weapon_deaths"]) | set(pool["by_weapon_launches"]))
    for name in names:
        held = pool["by_weapon_ambiguous_launches"].get(name, set())
        pair_rows = pool["by_weapon_pairs"].get(name, [])
        launch_rows = pool["by_weapon_launches"].get(name, [])
        deaths = pool["by_weapon_deaths"].get(name, [])
        unmatched_deaths = pool["by_weapon_unmatched_deaths"].get(name, [])
        unmatched_pellets = pool["by_weapon_unmatched_pellets"].get(name, [])
        altered_pairs = [row for row in pair_rows if launch_altered(row[0])]
        altered_launches = [row for row in launch_rows if launch_altered(row[0])]
        normal_pairs = [row for row in pair_rows if not launch_altered(row[0])]
        normal_launches = [row for row in launch_rows if not launch_altered(row[0])]
        altered_ids = {id(row[0]) for row in altered_launches}
        normal_deaths = [death for launch, death, *_rest in pair_rows
                         if id(launch) not in altered_ids]
        # Unmatched deaths stay with the main score; they have no launch flags.
        unmatched_ids = {id(death) for death in unmatched_deaths}
        normal_deaths.extend(death for death in deaths if id(death) in unmatched_ids)
        score = score_weapon_sessions(
            name, normal_pairs, normal_deaths or deaths, normal_launches or launch_rows,
            unmatched_deaths, unmatched_pellets, cutoff, held)
        score["alteredLaunches"] = len(altered_launches)
        if len(altered_launches) >= ALTERED_MIN:
            altered_deaths = [death for launch, death, *_rest in pair_rows
                              if id(launch) in altered_ids]
            score["alteredScore"] = score_weapon_sessions(
                name, altered_pairs, altered_deaths, altered_launches, [], [], cutoff, held)
        scores.append(score)
    return scores


def format_report(paths, obs_rows, missing_probe, pool, scores, candidates, part_a):
    lines = ["shot probe 163 report",
             "logs: " + ", ".join(Path(path).name for path in paths),
             f"sessions: {pool['sessions']}; obs rows: {obs_rows}; "
             f"obs rows without probe163: {missing_probe}"]
    if pool["launches"] or pool["deaths"] or pool["ids"]:
        lines.append("probe163 rows were present.")
    else:
        lines.append("no probe163 rows: existing session logs cannot score this probe. "
                     "The script is tested on synthetic data only until the live session.")
    lines.append(
        "buffer: overflow launches {overflowLaunch}, overflow deaths {overflowDeath}, "
        "lost unsent launches {lostLaunch}, lost unsent deaths {lostDeath}, "
        "lost follow {lostFollow}".format(**pool))
    lines.append(
        "skipped: launches missing owner {skipLaunchNoOwner}, missing projectile "
        "{skipLaunchNoProjectile}; deaths hero {skipDeathHero}, no location "
        "{skipDeathNoLocation}; missing attacker {missingAttacker}".format(**pool))
    lines.append(
        f"unmatched launches: {len(pool['unmatchedLaunches'])}; "
        f"unmatched deaths: {len(pool['unmatchedDeaths'])}; "
        f"unmatched pellets: {len(pool['unmatchedPellets'])}; "
        f"ambiguous deaths: {len(pool['ambiguous'])}")
    held_n = sum(len(ids) for ids in pool["by_weapon_ambiguous_launches"].values())
    lines.append(f"launches held out of the ended-pellet count (ambiguous ownerless): {held_n}")
    lines.append(f"heroOwned deaths: {pool['heroOwned']}")
    lines.append(
        f"launches under slow motion {pool['slowLaunches']}, changed game speed "
        f"{pool['speedLaunches']}, Frenzy {pool['frenzyLaunches']}")
    gap_share = (pool["gapWide"] / pool["gapPairs"]) if pool["gapPairs"] else 0.0
    lines.append(
        f"snapshot gaps over {SNAP_GAP:.2f} s: {pool['gapWide']} of {pool['gapPairs']} "
        f"({gap_share:.1%})")
    if any(pool["session_sparse"]):
        lines.append(
            "warning: consecutive logged snapshots are more than 0.15 s apart in game "
            "time in more than 5% of cases outside loads. The session then ran without "
            "--obs-every 1 and rows may be missing uncounted; the verdict is inconclusive.")
    lines.append(
        f"cut off by session end or room load: launches {pool['cutoffLaunches']}, "
        f"deaths {pool['cutoffDeaths']}")
    lines.append("")
    lines.append("part A: ids")
    lines.append(
        f"  samples {part_a['samples']}; ProjectileExists true {part_a['existsTrue']}; "
        f"volley IdExists {part_a['volleyIsId']}; dash samples {part_a['dashes']}; "
        f"reflects {part_a['reflects']}")
    if part_a["incomplete"]:
        lines.append("  incomplete group scans:")
        for item in part_a["incomplete"]:
            lines.append(f"    t={item[0]} {item[1]} held={item[2]} examined={item[3]}")
    if part_a["failed"]:
        lines.append("  failed or invalid lookups:")
        for item in part_a["failed"]:
            lines.append(f"    t={item[0]} {item[1]} {item[2]}")
    if part_a["nonemptyLists"]:
        lines.append("  a lookup returned ids")
    elif part_a["samples"]:
        lines.append("  every id list was empty, as 163 expected.")
    else:
        lines.append("  no part A samples.")
    if part_a["keys"]:
        for event, sketch in sorted(part_a["keys"].items()):
            names = ", ".join(f"{item.get('k')}:{item.get('t')}" for item in _rows(sketch))
            lines.append(f"  {event} keys: {names}")
    lines.append("")
    lines.append("part B: dead reckoning at death")
    if not scores:
        lines.append("  no weapon rows.")
    for score in scores:
        def fmt(value, digits=1):
            return "n/a" if value is None else f"{value:.{digits}f}"
        death_ghost = "n/a" if score["deathGhost"] is None else f"{score['deathGhost']:.1%}"
        launch_ghost = "n/a" if score["launchGhost"] is None else f"{score['launchGhost']:.1%}"
        lines.append(
            f"  {score['weapon']}: launches {score['launches']}, deaths {score['deaths']}, "
            f"scored {score['scored']}, not on hero {score['notOnHero']}, "
            f"median {fmt(score['median'])}, "
            f"p90 {fmt(score['p90'])}, long median {fmt(score['longMedian'])}, "
            f"long p90 {fmt(score['longP90'])} (n={score['longN']}), "
            f"unjoined deaths {death_ghost}, ended pellets with no death {launch_ghost}, "
            f"{score['verdict']}")
        lines.append(
            f"    full-barrel median {fmt(score['fullMedian'])} (information); "
            f"along-track {fmt(score['along'])}, cross-track {fmt(score['cross'])}")
        bin_bits = ", ".join(
            f"{label} {fmt(score['bins'][label][0])} n={score['bins'][label][1]}"
            for label, _lo, _hi in FLIGHT_BINS)
        lines.append(f"    flight bins: {bin_bits}")
        if score.get("angleMedian") is not None:
            lines.append(
                f"    death Angle vs predicted heading: median {fmt(score['angleMedian'])}, "
                f"p90 {fmt(score['angleP90'])}")
        if score.get("turnCheck"):
            check = score["turnCheck"]
            lines.append(
                f"    turn-rate check: wrong models meeting limits {check['wrongMeet']}; "
                f"largest mid-flight distance {fmt(check['maxMid'])}")
        if score["fanVerdicts"]:
            lines.append(
                f"    homing fan orders: symmetric {score['fanVerdicts']['symmetric']} "
                f"(median {fmt(score['fanScores']['symmetric'])}), "
                f"engine {score['fanVerdicts']['engine']} "
                f"(median {fmt(score['fanScores']['engine'])})")
        elif score["fanScores"]:
            lines.append(
                f"    fan order chosen {score['fanOrder']} from death Angle; "
                f"symmetric {fmt(score['fanScores'].get('symmetric'))}, "
                f"engine {fmt(score['fanScores'].get('engine'))}")
        if score["ghostKinds"]:
            bits = ", ".join(f"{kind} {count}" for kind, count in sorted(score["ghostKinds"].items()))
            lines.append(f"    missing pellets by expected end: {bits}")
        lines.append(
            f"    skipped endings {score['skippedEndings']}, no FireIndex {score['noIndex']}, "
            f"cutoff launches {score['cutoffLaunches']}, cutoff deaths {score['cutoffDeaths']}, "
            f"held launches {score['heldLaunches']}, heroOwned {score['heroOwned']}, "
            f"altered launches {score['alteredLaunches']}")
        if score.get("alteredScore"):
            alt = score["alteredScore"]
            lines.append(
                f"    altered-condition score: scored {alt['scored']}, "
                f"median {fmt(alt['median'])}, p90 {fmt(alt['p90'])}, {alt['verdict']}")
        for reason in score["reasons"]:
            lines.append(f"    {reason}")
    lines.append("")
    lines.append("part C: candidate launches from outside the inset")
    lines.append("  geometry is not modelled: a wall may have stopped the shot.")
    lines.append("  clip pixel = (0.5*sx, 0.5*sy + 42) for a 960x602 clip.")
    lines.append(
        "  OffsetZ clip points are inferred: world Y grows downwards, so drawn height "
        "subtracts OffsetZ from world Y. Not a live measurement.")
    for label, _weapon in PART_C:
        rows = candidates[label]
        lines.append(f"  {label}: {len(rows)} candidate(s)")
        for row in rows:
            lines.append(
                f"    room={row['room']} owner={row['owner']} name={row['ownerName']} "
                f"launch=({row['x']},{row['y']}) angle={row['angle']} "
                f"hero=({row['heroX']},{row['heroY']}) worldT={row['launch_t']} "
                f"log_t={row['log_t']} entry={row['entry_t']:.3f} pellet={row['pellet']} "
                f"late death={row['late_death']} OffsetZ={row['offsetZ']} (inferred)")
            for frame in row["frames"]:
                if frame is None:
                    lines.append("      frame unavailable")
                    continue
                lines.append(
                    f"      +{frame['delay']:.1f}s log_t={frame['log_t']} "
                    f"world={frame['world']} screen={frame['screen']} clip={frame['clip']} "
                    f"clip with OffsetZ={frame['clipOffsetZ']}")
    return "\n".join(lines) + "\n"


def analyse(paths):
    pool = empty_pool()
    obs_rows = missing_probe = 0
    for session in iter_sessions(paths):
        obs_rows += session["obs_rows"]
        missing_probe += session["missing_probe"]
        if not session["snapshots"]:
            pool["sessions"] += 1
            continue
        analyse_session(session, pool)
    scores = score_pooled(pool)
    candidates = rank_part_c(pool["part_c_rows"])
    part_a = part_a_summary(pool)
    pool["missingAttackerByName"] = dict(pool["missingAttackerByName"])
    text = format_report(paths, obs_rows, missing_probe, pool, scores, candidates, part_a)
    data = {
        "launches": pool["launches"], "deaths": pool["deaths"],
        "duplicateLaunch": pool["duplicateLaunch"], "duplicateDeath": pool["duplicateDeath"],
        "overflowLaunch": pool["overflowLaunch"], "lostLaunch": pool["lostLaunch"],
        "unmatchedLaunches": pool["unmatchedLaunches"],
        "unmatchedDeaths": pool["unmatchedDeaths"],
        "unmatchedPellets": pool["unmatchedPellets"],
        "ambiguous": pool["ambiguous"],
        "sessions": pool["sessions"],
        "heroOwned": pool["heroOwned"],
    }
    return {
        "text": text, "data": data, "scores": scores, "candidates": candidates,
        "partA": part_a, "obsRows": obs_rows, "missingProbe": missing_probe, "pool": pool,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path)
    args = parser.parse_args(argv)
    sys.stdout.write(analyse(args.logs)["text"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
