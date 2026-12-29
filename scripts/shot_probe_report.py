#!/usr/bin/env python3
"""Score probe 163 logs: dead-reckoned shots against recorded deaths.

Reads live jsonl rows {t, k, f, d} and uses d.info.probe163 plus the hero
path and camera fields needed to place a predicted point. Sessions split on
each file and each hello row, because seq and world time restart.

    python scripts/shot_probe_report.py LOG [LOG...]
"""
from __future__ import annotations

import argparse
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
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
        # Spread 20 is a random angle of up to 10 degrees either way (handoff 173).
        "range": 1200.0, "fuse": 5.0, "homing": False, "spread": 20.0,
        "auto_fail": True, "offset_z": 50.0, "base": "LightRangedWeapon",
    },
    "SpreadShotWeapon": {
        "kind": "straight", "barrel": 70, "pellets": 5, "fan": 25.0,
        "speed": 450.0, "accel": 0.0, "max_speed": 450.0,
        "range": 1600.0, "fuse": 5.0, "homing": False, "spread": 0.0,
        "offset_z": 50.0,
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
        "adjust": 90.0, "offset_z": 70.0, "base": "RangedBurrowerWeapon",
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
# The Wave-Makers' waves (EnemyWeapons.sjson:2011, EnemyProjectiles.sjson:3848),
# handoff 173. They pass through units, so nearly all die at the end of their
# range. "aim": how long before the launch the direction was set, see aim_angle.
_WAVE = {
    "kind": "wave", "barrel": 85, "pellets": 1, "fan": 0.0,
    "speed": 150.0, "accel": 1050.0, "max_speed": math.inf, "delay": 0.08,
    "range": 1300.0, "fuse": 8.0, "homing": False, "spread": 0.0,
    "offset_z": 60.0, "aim": 0.5,
}
WEAPONS["BloodlessWaveFistWeapon"] = _WAVE
WEAPONS["BloodlessWaveFistWeaponElite"] = _WAVE
WEAPONS["BloodlessWaveFistWeaponElite2"] = {**_WAVE, "aim": 0.4, "chained": "BloodlessWaveFistWeaponElite"}
CHAIN_AIM = 0.3      # DisableOwnerForDuration of the first wave: he aims again when it ends
CHAIN_GAP = 1.5      # WaveFistRotateLock 1.0 s + PreAttackDuration 0.4 s, and slack
NOT_FIRED_REACH = 5.0  # a pellet that never left its caster dies this near the launch
TURN_RATE = 400.0    # CosmeticRotationSpeed of BaseSkeleton, Enemies.sjson:83
WAVE_HALF_LENGTH, WAVE_HALF_WIDTH = 60.0, 80.0  # Thing.Points, turned with the wave
HERO_POINTS = ((16.0, 24.0), (48.0, 8.0))       # _PlayerUnit, mirrored, as in handoff 168

# The Witches' Circle (EnemyWeapons.sjson:1430-1467), handoff 175. The pellets of
# a volley leave one at a time, "interval" apart, from where the caster stands.
_CIRCLE = {
    "kind": "straight", "barrel": 0, "speed": 450.0, "accel": 0.0, "max_speed": 450.0,
    "range": 1600.0, "fuse": 5.0, "homing": False, "spread": 0.0, "offset_z": 50.0,
    "interval": 0.075,
}
WEAPONS["SpreadShotMinibossCone"] = {**_CIRCLE, "pellets": 5, "fan": 20.0, "order": "left"}
WEAPONS["SpreadShotMinibossRadial"] = {**_CIRCLE, "pellets": 18, "fan": 20.0, "order": "left"}
WEAPONS["SpreadShotMinibossCross"] = {
    **_CIRCLE, "pellets": 4, "fan": 90.0, "order": "engine",
    # Spread 40 turns the whole cross by one random angle of up to 20 degrees either way.
    "spread": 40.0, "auto_fail": True,
}

# Elysium's ballista (EnemyWeapons.sjson:4158, EnemyProjectiles.sjson:7962), handoff 199.
# Its range is 9999 and it has no fuse; it flies until it meets something.
WEAPONS["ArcherTrapWeapon"] = {
    "kind": "straight", "barrel": 180, "pellets": 1, "fan": 0.0,
    "speed": 500.0, "accel": 0.0, "max_speed": 500.0,
    "range": 9999.0, "fuse": 8.0, "homing": False, "spread": 0.0, "offset_z": 70.0,
}
# The Temple's saw blade (EnemyWeapons.sjson, EnemyProjectiles.sjson, SawTrapWeapon), handoff 290.
WEAPONS["SawTrapWeapon"] = {
    "kind": "straight", "barrel": 180, "pellets": 1, "fan": 0.0,
    "speed": 700.0, "accel": 0.0, "max_speed": 700.0,
    "range": 9999.0, "fuse": 8.0, "homing": False, "spread": 0.0, "offset_z": 40.0,
}
# The three waves of a side head of the Hydra (EnemyWeapons.sjson:918,
# EnemyProjectiles.sjson:1730), handoff 327. "aim" as for the Wave-Makers' waves:
# PreAttackEndDuration. "floor": see pellet_angles and start_share.
# The drawing's OffsetZ is WaveFistFx's.
WEAPONS["HydraRoar"] = {
    "kind": "wave", "barrel": 0, "pellets": 3, "fan": 10.0, "order": "engine",
    "speed": 300.0, "accel": 450.0, "max_speed": math.inf, "delay": 0.08,
    "range": 1600.0, "fuse": 8.5, "homing": False, "spread": 0.0,
    "offset_z": 60.0, "aim": 0.5, "floor": True,
}
FLOOR_Y = 0.65  # ProjectileAngleOffsetScaleY of HydraRoar: how flat the tilted floor is drawn
SLANT = 0.35    # and how much a length straight up or down it loses

PART_C = (
    ("Witch", "LightRangedWeapon"),
    ("Spreader", "SpreadShotWeapon"),
    ("Dracon", "RangedBurrowerWeapon"),
    ("HydraDart", "HydraDart"),
    ("Gorgon", "FreezeShotWeapon"),
    ("Megagorgon", "FreezeShotSpread"),
    ("Wave", "BloodlessWaveFistWeapon"),
    ("Elite wave 1", "BloodlessWaveFistWeaponElite"),
    ("Elite wave 2", "BloodlessWaveFistWeaponElite2"),
    ("Circle cone", "SpreadShotMinibossCone"),
    ("Circle radial", "SpreadShotMinibossRadial"),
    ("Ballista", "ArcherTrapWeapon"),
    ("Saw blade", "SawTrapWeapon"),
    ("Side Roar", "HydraRoar"),
)
MIN_DEATHS = 50
MIN_NOT_ON_HERO = 20
MIN_LONG = 20
LONG_FLIGHT = 0.6
MAX_MEDIAN = 40.0
MAX_P90 = 80.0
MAX_GHOST = 0.05
WILSON_Z = 1.645
DT = 1.0 / 60.0
KEEP_S = 6.0
SNAP_SLACK = 0.1
FAN_ORDERS = ("symmetric", "engine")
FAN_SEP_DEG = 2.0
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
GHOST_UNDECIDED = "positions fit, ghost rate undecided"
PLACEHOLDER_PREFIX = "<"


def _num(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value):
        return None
    return float(value)


def _counter(value):
    number = _num(value)
    if number is None:
        return None
    return int(number)


def _is_placeholder(value):
    return isinstance(value, str) and value.startswith(PLACEHOLDER_PREFIX) and value.endswith(">")


def join_key(value):
    """A join key. Placeholders such as '<table>' never match, even each other."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        if not math.isfinite(value):
            return None
        return value
    if isinstance(value, str):
        if value.startswith(PLACEHOLDER_PREFIX) and value.endswith(">"):
            return None
        return value
    return None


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
        "path": str(path), "index": index, "obs_rows": 0, "missing_probe": 0,
        "bad_lines": 0, "bad_rows": 0, "path_rows": [], "launches": [], "deaths": [],
        "reflects": [], "ids": [], "follows": [], "dashes": [], "keys": {},
        "counters": {name: 0 for name in COUNTERS}, "bad_counters": 0,
        "missing_by_name": {}, "duplicate_launch": 0, "duplicate_death": 0,
        "probe_errors": 0, "frames": [], "traits": set(), "hello": False,
        "hits": {},
    }


_CAMERA_INTERN = {}


def _intern(value):
    if value is None or isinstance(value, (int, float, str, bool)):
        return value
    try:
        key = json.dumps(value, sort_keys=True, default=str)
    except TypeError:
        return value
    cached = _CAMERA_INTERN.get(key)
    if cached is None:
        _CAMERA_INTERN[key] = value
        return value
    return cached


def _slim_camera(camera):
    if not isinstance(camera, dict):
        return {}
    keep = ("zoom", "width", "height", "trackingPlayer", "heroId", "clamp",
            "softClamp", "position", "lock", "pan", "targets", "room")
    slim = {key: camera[key] for key in keep if key in camera}
    if "clamp" in slim:
        slim["clamp"] = _intern(slim["clamp"])
    if "softClamp" in slim:
        slim["softClamp"] = _intern(slim["softClamp"])
    return slim


def iter_sessions(paths):
    """Yield one session per file and per hello row. Streams each log."""
    for path in paths:
        session = _new_session(path, 1)
        hello_seen = False
        launch_map, death_map, reflect_map = {}, {}, {}
        none_seq = 0
        with Path(path).open(encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    session["bad_lines"] += 1
                    continue
                if not isinstance(row, dict):
                    session["bad_rows"] += 1
                    continue
                kind = row.get("k")
                if kind == "hello":
                    if hello_seen or session["obs_rows"] or session["path_rows"]:
                        session["launches"] = list(launch_map.values())
                        session["deaths"] = list(death_map.values())
                        session["reflects"] = list(reflect_map.values())
                        yield session
                        session = _new_session(path, session["index"] + 1)
                        launch_map, death_map, reflect_map = {}, {}, {}
                        none_seq = 0
                    hello_seen = True
                    session["hello"] = True
                    continue
                if kind != "obs":
                    continue
                session["obs_rows"] += 1
                data = row.get("d") if isinstance(row.get("d"), dict) else {}
                info = data.get("info") if isinstance(data.get("info"), dict) else {}
                probe = info.get("probe163")
                obs = data.get("obs") if isinstance(data.get("obs"), dict) else {}
                room = obs["room"].get("name") if isinstance(obs.get("room"), dict) else None
                frame = row.get("f")
                # Frame steps use every obs row, including those without probe163.
                session["frames"].append((frame, room, None))
                if not isinstance(probe, dict):
                    session["missing_probe"] += 1
                    continue
                hero = obs.get("hero") if isinstance(obs.get("hero"), dict) else {}
                camera = _slim_camera(info.get("camera") if isinstance(info.get("camera"), dict) else {})
                world_t = _num(probe.get("worldT"))
                hx, hy = _num(hero.get("x")), _num(hero.get("y"))
                log_t = _num(row.get("t"))
                session["frames"][-1] = (frame, room, world_t)
                for hit in _rows(info.get("heroDamage")):
                    session["hits"].setdefault((str(hit.get("t")), str(hit.get("weapon"))), hit)
                traits = hero.get("traits")
                if isinstance(traits, list):
                    for trait in traits:
                        if isinstance(trait, dict) and trait.get("name"):
                            session["traits"].add(trait.get("name"))
                if world_t is not None and hx is not None and hy is not None:
                    session["path_rows"].append(
                        (world_t, hx, hy, log_t, camera, room, frame))
                if probe.get("error"):
                    session["probe_errors"] += 1
                for name in COUNTERS:
                    raw = probe.get(name)
                    if raw is None:
                        continue
                    counted = _counter(raw)
                    if counted is None:
                        session["bad_counters"] += 1
                        continue
                    session["counters"][name] = max(session["counters"][name], counted)
                raw_missing = probe.get("missingAttackerByName")
                if isinstance(raw_missing, dict):
                    for key, value in raw_missing.items():
                        counted = _counter(value)
                        if counted is None:
                            session["bad_counters"] += 1
                            continue
                        session["missing_by_name"][str(key)] = max(
                            session["missing_by_name"].get(str(key), 0), counted)
                for item in _rows(probe.get("launches")):
                    none_seq += 1
                    key = item.get("seq")
                    if key is None or _is_placeholder(key):
                        key = ("none", none_seq)
                    if key in launch_map:
                        session["duplicate_launch"] += 1
                        continue
                    stored = dict(item)
                    stored["worldT"] = _num(item.get("t"))
                    stored["log_t"] = log_t
                    stored["snap_worldT"] = world_t
                    if room:
                        stored["room"] = room
                    elif stored.get("room") is None:
                        stored["room"] = probe.get("room")
                    launch_map[key] = stored
                for item in _rows(probe.get("deaths")):
                    none_seq += 1
                    key = item.get("seq")
                    if key is None or _is_placeholder(key):
                        key = ("none", none_seq)
                    if key in death_map:
                        session["duplicate_death"] += 1
                        continue
                    stored = dict(item)
                    stored["worldT"] = _num(item.get("t"))
                    stored["log_t"] = log_t
                    if room:
                        stored["room"] = room
                    death_map[key] = stored
                for item in _rows(probe.get("reflects")):
                    none_seq += 1
                    key = item.get("seq")
                    if key is None or _is_placeholder(key):
                        key = ("none", none_seq)
                    reflect_map.setdefault(key, dict(item))
                raw_ids = probe.get("ids")
                if isinstance(raw_ids, dict) and "t" in raw_ids:
                    session["ids"].append(raw_ids)
                else:
                    session["ids"].extend(_rows(raw_ids))
                raw_follow = probe.get("follow")
                if isinstance(raw_follow, dict) and "locs" in raw_follow:
                    session["follows"].append(raw_follow)
                else:
                    session["follows"].extend(_rows(raw_follow))
                if isinstance(probe.get("keys"), dict):
                    for event, sketch in probe["keys"].items():
                        session["keys"].setdefault(event, sketch)
                session["dashes"].extend(_rows(probe.get("dashes")))
        session["launches"] = list(launch_map.values())
        session["deaths"] = list(death_map.values())
        session["reflects"] = list(reflect_map.values())
        if session["obs_rows"] or session["path_rows"] or hello_seen:
            yield session


def dedupe_ids(rows):
    unique, seen = [], set()
    for row in rows:
        key = (row.get("t"), row.get("weapon"), row.get("volley"))
        if key in seen:
            continue
        seen.add(key)
        unique.append(row)
    return unique


def hero_path(path_rows):
    path = list(path_rows)
    path.sort(key=lambda item: item[0])
    return path


def path_times(path):
    return [item[0] for item in path]


def hero_at(path, t, times=None):
    if not path or t is None:
        return None
    times = times if times is not None else path_times(path)
    if t <= times[0]:
        return path[0][1], path[0][2]
    if t >= times[-1]:
        return path[-1][1], path[-1][2]
    hi = bisect_left(times, t)
    lo = hi - 1
    t0, x0, y0 = path[lo][0], path[lo][1], path[lo][2]
    t1, x1, y1 = path[hi][0], path[hi][1], path[hi][2]
    if t1 <= t0:
        return x0, y0
    u = (t - t0) / (t1 - t0)
    return x0 + u * (x1 - x0), y0 + u * (y1 - y0)


def snap_at(path, t, times=None):
    if not path or t is None:
        return None
    times = times if times is not None else path_times(path)
    i = bisect_left(times, t)
    candidates = []
    if i < len(path):
        candidates.append(i)
    if i > 0:
        candidates.append(i - 1)
    best = min(candidates, key=lambda idx: abs(times[idx] - t))
    if abs(times[best] - t) > SNAP_SLACK:
        return None
    return path[best]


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
    if order == "left":  # ProjectileOffsetStart = "LEFT"
        return [(pellets // 2 - i) * fan for i in range(pellets)]
    mid = (pellets - 1) / 2.0
    return [(i - mid) * fan for i in range(pellets)]


def pellet_angles(spec, facing, fire_index, order="symmetric"):
    """`order` is for weapons whose own order is not known from the game files.

    A "floor" weapon's fan lies on the tilted floor, so its angles are drawn flatter."""
    offsets = fan_offsets(spec["pellets"], spec["fan"], spec.get("order", order))
    angles = [facing + offset for offset in offsets]
    if spec.get("floor"):
        angles = [math.degrees(math.atan2(FLOOR_Y * math.sin(math.radians(angle)), math.cos(math.radians(angle))))
                  for angle in angles]
    index = _num(fire_index)
    if index is None:
        return list(enumerate(angles))
    index = int(index)
    if 0 <= index < len(angles):
        return [(index, angles[index])]
    return list(enumerate(angles))


def barrel_length(spec, angle, full=False):
    if full:
        return spec["barrel"]
    return spec["barrel"] * (1.0 - SLANT * abs(math.sin(math.radians(angle))))


def start_share(spec, angle):
    """The share of its speed a shot drawn along `angle` starts with. Only a
    "floor" weapon starts slower up and down the picture; its acceleration is
    the same every way (handoff 327)."""
    return 1.0 - SLANT * abs(math.sin(math.radians(angle))) if spec.get("floor") else 1.0


def aim_angle(spec, launch, path, times=None):
    """The direction a Wave-Maker's wave leaves in. The facing in the launch row
    is no use: he starts to turn to the hero again just before he fires.

    He stops tracking the hero PreAttackEndDuration before the launch
    (EnemyAI.lua:1457, :1469, :1517), so the wave goes to where the hero was
    then. The second wave of an elite does not track. It goes to where the hero
    was when he began his turn: 0.3 s after the first wave or, after a leap,
    the time of the turn earlier. None if that cannot be told."""
    t0, x, y = (_num(launch.get(key)) for key in ("t", "x", "y"))
    if None in (t0, x, y) or not path:
        return None
    times = times if times is not None else path_times(path)

    def towards(t):
        if t < times[0]:
            return None
        hero = hero_at(path, t, times)
        return angle_of(hero[0] - x, hero[1] - y)

    if not spec.get("chained"):
        return towards(t0 - spec["aim"])
    first = launch.get("_first")
    if first is None:
        return None
    if t0 - first["t"] <= CHAIN_GAP:
        return towards(first["t"] + CHAIN_AIM)
    leap = angle_of(x - first["x"], y - first["y"])
    angle = towards(t0 - spec["aim"])
    for _ in range(4):  # the turn's length depends on where it ends
        if angle is not None:
            angle = towards(t0 - spec["aim"] - abs(wrap_delta(angle, leap)) / TURN_RATE)
    return angle


def link_chained(launches, visits=()):
    """Give each second wave the first wave of its owner in the same room visit.
    The game uses the ids of the owners again in later rooms."""
    firsts = {spec["chained"]: name for name, spec in WEAPONS.items() if spec.get("chained")}
    room, last = None, {}
    for launch in sorted(launches, key=lambda row: _num(row.get("t")) or 0.0):
        visit = visit_at(visits, _num(launch.get("t")))
        here = launch.get("room"), visit["index"] if visit else None
        if here != room:
            room, last = here, {}
        owner = join_key(launch.get("owner"))
        if launch.get("weapon") in firsts and None not in (
                _num(launch.get("t")), _num(launch.get("x")), _num(launch.get("y"))):
            last[owner, firsts[launch["weapon"]]] = launch
        elif owner is not None and (owner, launch.get("weapon")) in last:
            launch["_first"] = last.pop((owner, launch["weapon"]))


def wave_contact(spec, launch, t, path, times=None, index=0):
    """At a hit: (gap between the wave's front edge and the hero's body, how far
    he is to its side), or None. The gap is 0 when the front has just met him."""
    flown = fly(spec, launch, index, t, path, times=times, cap=False)
    hero = hero_at(path, t, times)
    if flown is None or hero is None:
        return None
    along, cross = along_cross(flown, hero, flown[3])
    hx, hy = heading(flown[3])
    body = max(abs(x * hx) + abs(y * hy) for x, y in HERO_POINTS)
    return along - WAVE_HALF_LENGTH - body, abs(cross)


def score_wave_hits(hits, launches, path, times):
    """Score each recorded wave hit on the nearest wave of that weapon in flight.
    A wave goes through him, so its death says nothing about these moments."""
    rows = []
    for hit in hits:
        spec, t = WEAPONS.get(hit.get("weapon")), _num(hit.get("t"))
        if spec is None or spec["kind"] != "wave" or t is None:
            continue
        near = []
        for launch, index in ((launch, index) for launch in launches for index in range(spec["pellets"])):
            t0 = _num(launch.get("t"))
            if (launch.get("weapon") != hit["weapon"] or t0 is None
                    or not 0 < t - t0 < range_time(spec) + SNAP_SLACK):
                continue
            contact = wave_contact(spec, launch, t, path, times, index)
            if contact is not None:
                near.append((abs(contact[0]) + contact[1], t - t0, contact))
        rows.append((hit["weapon"], *min(near)[1:]) if near else (hit["weapon"], None, None))
    return rows


def range_time(spec):
    """Seconds from the launch to the end of the range, the slowest way for a "floor" weapon."""
    if not spec["speed"]:
        return spec["fuse"]
    if spec["max_speed"] <= spec["speed"]:
        return spec["range"] / spec["speed"]
    v, a, reach = spec["speed"] * start_share(spec, 90.0), spec["accel"], spec["range"]
    return spec.get("delay", 0.0) + (math.sqrt(v * v + 2 * a * reach) - v) / a


def pellet_delay(spec, fire_index):
    """Seconds from the launch until this pellet leaves."""
    return spec.get("interval", 0.0) * (_num(fire_index) or 0.0)


def last_end(spec):
    """Seconds from the launch to the natural end of its last pellet."""
    return min(spec["fuse"], range_time(spec)) + pellet_delay(spec, spec["pellets"] - 1)


def fly(spec, launch, fire_index, until_t, path, order="symmetric", full_barrel=False,
        adjust_scale=1.0, times=None, cap=True):
    """Dead-reckon one pellet. Returns (x, y, alive, angle).

    Scoring deaths uses cap=False so a slow shot that dies at its range end
    is not given the capped position. Part C and expected ends keep the caps.
    """
    t0 = _num(launch.get("t"))
    x = _num(launch.get("x"))
    y = _num(launch.get("y"))
    facing = _num(launch.get("angle"))
    if None in (t0, x, y, facing, until_t):
        return None
    times = times if times is not None else path_times(path)
    if "aim" in spec:
        facing = aim_angle(spec, launch, path, times)
        if facing is None:
            return None
    dx, dy = heading(facing)
    barrel = barrel_length(spec, facing, full=full_barrel)
    x += barrel * dx
    y += barrel * dy
    chosen = pellet_angles(spec, facing, fire_index, order)
    angle = chosen[0][1]
    speed = spec["speed"] * start_share(spec, angle)
    travelled = 0.0
    t0 += pellet_delay(spec, chosen[0][0])
    t = t0 + spec.get("delay", 0.0)
    alive = True
    while t < until_t - 1e-9:
        step = min(DT, until_t - t)
        age = t + step - t0
        if cap and (age > spec["fuse"] or travelled >= spec["range"]):
            alive = False
            break
        if spec["homing"]:
            hero = hero_at(path, t, times)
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
        if cap and dist > remain:
            dist = remain
            alive = False
        x += hx * dist
        y += hy * dist
        travelled += dist
        t += step
        if not alive:
            break
    if cap and (until_t - t0 > spec["fuse"] or travelled >= spec["range"] - 1e-6):
        alive = False
    return x, y, alive, angle


def fly_all_pellets(spec, launch, until_t, path, order="symmetric", times=None):
    facing = _num(launch.get("angle"))
    if facing is None:
        return []
    out = []
    launch_t = _num(launch.get("t"))
    for index, _angle in pellet_angles(spec, facing, None, order):
        if launch_t is not None and until_t < launch_t + pellet_delay(spec, index):
            continue  # not fired yet
        flown = fly(spec, launch, index, until_t, path, order=order, times=times)
        if flown is not None:
            out.append((index, flown))
    return out


def weapons_compatible(launch_weapon, death_weapon, death_name, launch_projectile):
    if not death_weapon or not launch_weapon:
        return True
    if death_weapon == launch_weapon:
        return True
    launch_spec = WEAPONS.get(launch_weapon) or {}
    death_spec = WEAPONS.get(death_weapon) or {}
    if launch_spec.get("base") == death_weapon or death_spec.get("base") == launch_weapon:
        return True
    if death_name and launch_projectile and death_name == launch_projectile:
        return True
    return False


def join_window(launch):
    """How long after a launch its death can come: some shots fly for longer than 6 s."""
    spec = WEAPONS.get(launch.get("weapon"))
    return max(KEEP_S, last_end(spec) if spec else 0.0)


def launch_matches_death(launch, death):
    launch_volley = join_key(launch.get("volley"))
    death_volley = join_key(death.get("volley"))
    if launch_volley is None or death_volley is None:
        return False
    death_t = _num(death.get("t"))
    launch_t = _num(launch.get("t"))
    if death_t is None or launch_t is None or not (0 <= death_t - launch_t <= join_window(launch)):
        return False
    death_owner, launch_owner = join_key(death.get("owner")), join_key(launch.get("owner"))
    if _is_placeholder(death.get("owner")) or _is_placeholder(launch.get("owner")):
        return False
    if death.get("owner") is not None and launch.get("owner") is not None:
        if death_owner is None or launch_owner is None or death_owner != launch_owner:
            return False
    if death_volley != launch_volley:
        return False
    if not weapons_compatible(launch.get("weapon"), death.get("weapon"),
                              death.get("name"), launch.get("projectile")):
        return False
    return True


def match_pairs(launches, deaths):
    """Join on owner and volley. Volley None never matches.

    One death per launch and FireIndex. An ownerless death that fits more
    than one launch is ambiguous and is not scored.
    """
    by_volley = defaultdict(list)
    for launch in launches:
        key = join_key(launch.get("volley"))
        if key is not None:
            by_volley[key].append(launch)
    pairs = []
    unmatched_deaths = []
    ambiguous = []
    ambiguous_launches = set()
    joined = defaultdict(list)
    used_slots = set()
    for death in sorted(deaths, key=lambda row: _num(row.get("t")) or 0.0):
        death_volley = join_key(death.get("volley"))
        if death_volley is None:
            unmatched_deaths.append(death)
            continue
        candidates = [launch for launch in by_volley.get(death_volley, ())
                      if launch_matches_death(launch, death)]
        if not candidates:
            unmatched_deaths.append(death)
            continue
        ownerless = death.get("owner") is None
        if ownerless and len(candidates) > 1:
            death = dict(death)
            death["_candidates"] = [id(launch) for launch in candidates]
            death["_candidateWeapons"] = [launch.get("weapon") for launch in candidates]
            ambiguous.append(death)
            for launch in candidates:
                ambiguous_launches.add(id(launch))
            continue
        launch = candidates[0] if len(candidates) == 1 else max(
            candidates, key=lambda row: _num(row.get("t")) or 0.0)
        fire_index = join_key(death.get("fireIndex"))
        slot = (id(launch), fire_index)
        if fire_index is not None and slot in used_slots:
            unmatched_deaths.append(death)
            continue
        if fire_index is not None:
            used_slots.add(slot)
        joined[id(launch)].append(death)
        pairs.append((launch, death))
    unmatched_pellets = []
    missing_by_launch = Counter()
    for launch in launches:
        spec = WEAPONS.get(launch.get("weapon"))
        expected = spec["pellets"] if spec else 1
        got = joined.get(id(launch), [])
        indexes = {join_key(death.get("fireIndex")) for death in got
                   if join_key(death.get("fireIndex")) is not None}
        # A missing FireIndex still counts as a received pellet. A placeholder does not.
        none_index = sum(1 for death in got
                         if death.get("fireIndex") is None)
        have = len(indexes) + none_index
        missing = max(0, expected - have)
        missing_by_launch[id(launch)] = missing
        for _ in range(missing):
            unmatched_pellets.append(launch)
    unmatched_launches = [row for row in launches if not joined.get(id(row))]
    return (pairs, unmatched_launches, unmatched_deaths, unmatched_pellets, joined,
            ambiguous, ambiguous_launches, missing_by_launch)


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


def wilson_lower(k, n, z=WILSON_Z):
    if n is None or n <= 0:
        return None
    k = max(0.0, min(float(k), float(n)))
    phat = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    centre = phat + z2 / (2.0 * n)
    margin = z * math.sqrt(phat * (1.0 - phat) / n + z2 / (4.0 * n * n))
    return (centre - margin) / denom


def choose_fan(spec, pairs):
    """Pick a straight fan from death Angle, never from position error."""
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
            if angle is None or facing is None or join_key(index) is None:
                continue
            predicted = pellet_angles(spec, facing, index, order)[0][1]
            errors.append(abs(wrap_delta(angle, predicted)))
        scores[order] = statistics.median(errors) if errors else None
        means[order] = statistics.fmean(errors) if errors else None
    usable = {order: value for order, value in scores.items() if value is not None}
    if not usable:
        return "symmetric", scores
    chosen = min(usable, key=lambda order: (usable[order], means[order]))
    return chosen, scores


def choose_homing_fan(spec, pair_rows):
    """Pick a homing fan by death Angle against the heading after homing."""
    scores = {order: None for order in FAN_ORDERS}
    if spec is None or spec["pellets"] <= 1:
        return "symmetric", scores, False
    for order in FAN_ORDERS:
        errors = []
        for launch, death, path, _end, _order, _lossy, _sparse in pair_rows:
            if death.get("deflected") is True or death.get("heroOwned") is True:
                continue
            logged = _num(death.get("angle"))
            death_t = _num(death.get("t"))
            index = death.get("fireIndex")
            if logged is None or death_t is None or join_key(index) is None:
                continue
            flown = fly(spec, launch, index, death_t, path, order=order, cap=False)
            if flown is None:
                continue
            errors.append(abs(wrap_delta(logged, flown[3])))
        scores[order] = statistics.median(errors) if errors else None
    usable = {order: value for order, value in scores.items() if value is not None}
    if len(usable) < 2:
        return "symmetric", scores, True
    ordered = sorted(usable, key=lambda order: usable[order])
    if abs(usable[ordered[0]] - usable[ordered[1]]) < FAN_SEP_DEG:
        return ordered[0], scores, True
    return ordered[0], scores, False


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
    range_t = range_time(spec)
    end_t = min(spec["fuse"], range_t)
    flight = death_t - t0
    if flight + 0.05 >= spec["fuse"] and spec["fuse"] <= range_t:
        return "fuse"
    if flight + 0.05 >= range_t and range_t <= spec["fuse"]:
        return "range"
    if flight + 1e-9 < end_t:
        return "earlier"
    return "fuse" if spec["fuse"] <= range_t else "range"


def build_visits(path):
    visits = []
    if not path:
        return visits
    start = 0
    for i in range(1, len(path)):
        if path[i][5] != path[i - 1][5]:
            visits.append({
                "room": path[start][5], "start": path[start][0], "end": path[i][0],
                "index": len(visits) + 1, "load": True,
            })
            start = i
    visits.append({
        "room": path[start][5], "start": path[start][0], "end": path[-1][0],
        "index": len(visits) + 1, "load": False,
    })
    return visits


def visit_at(visits, t):
    if not visits or t is None:
        return None
    starts = [visit["start"] for visit in visits]
    i = bisect_right(starts, t) - 1
    if i < 0:
        return visits[0]
    visit = visits[i]
    if t > visit["end"] + 1e-9 and i + 1 < len(visits):
        return visits[i + 1]
    return visit


def room_end(visits, launch_t):
    visit = visit_at(visits, launch_t)
    if visit is None or not visit["load"]:
        return None
    return visit["end"]


def shot_should_have_ended(spec, launch, visits, session_end):
    t0 = _num(launch.get("t"))
    if t0 is None:
        return False, "no launch time"
    fuse = spec["fuse"] if spec else KEEP_S
    end_t = last_end(spec) if spec else fuse
    loaded_until = room_end(visits, t0)
    horizon = session_end if loaded_until is None else min(session_end, loaded_until)
    if horizon is None:
        return False, "no session clock"
    if horizon + 1e-9 >= t0 + end_t or horizon + 1e-9 >= t0 + join_window(launch):
        return True, None
    if loaded_until is not None and loaded_until < t0 + end_t:
        return False, "room load"
    return False, "session end"


def cutoff_death(death, session_start, session_end, visits):
    death_t = _num(death.get("t"))
    if death_t is None:
        return True
    if session_start is not None and death_t - session_start < KEEP_S:
        return True
    if session_end is not None and session_end - death_t < 0.0:
        return True
    visit = visit_at(visits, death_t)
    if visit is None:
        return True
    if visit["load"] and death_t + 1e-9 >= visit["end"]:
        return True
    return False


def in_inset(hero, point):
    if hero is None or point is None:
        return False
    return (abs(point[0] - hero[0]) <= CAMERA_HALF_WIDTH
            and abs(point[1] - hero[1]) <= CAMERA_HALF_HEIGHT)


def _soft_clamp(camera):
    raw = camera.get("softClamp")
    if isinstance(raw, dict):
        value = _num(raw.get("SoftClamp"))
        if value is not None:
            return value
    value = _num(raw)
    if value is not None:
        return value
    clamp = camera.get("clamp")
    if isinstance(clamp, dict):
        value = _num(clamp.get("SoftClamp"))
        if value is not None:
            return value
    room = camera.get("room") if isinstance(camera.get("room"), dict) else {}
    return _num(room.get("softClamp"))


def _clamp_points(camera):
    clamp = camera.get("clamp")
    if not isinstance(clamp, dict):
        return None
    if clamp.get("command") == "ClearCameraClamp":
        return None
    points = []
    for item in clamp.get("points") or []:
        if not isinstance(item, dict):
            continue
        x, y = _num(item.get("x")), _num(item.get("y"))
        if x is None or y is None:
            continue
        points.append((x, y))
    return points


def _inside_polygon(point, poly):
    """Even-odd test, matching the engine's listed-order polygon."""
    if len(poly) < 3:
        return False
    x, y = point
    inside = False
    j = len(poly) - 1
    for i, (xi, yi) in enumerate(poly):
        xj, yj = poly[j]
        if (yi > y) != (yj > y):
            denom = (yj - yi) if (yj - yi) != 0 else 1e-18
            if x < (xj - xi) * (y - yi) / denom + xi:
                inside = not inside
        j = i
    return inside


def _closest_on_segment(point, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = dx * dx + dy * dy
    if length <= 1e-12:
        return a
    u = ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / length
    u = max(0.0, min(1.0, u))
    return a[0] + u * dx, a[1] + u * dy


def _project_polygon(point, poly):
    if _inside_polygon(point, poly):
        return point
    best = None
    best_d = None
    for i, a in enumerate(poly):
        b = poly[(i + 1) % len(poly)]
        cand = _closest_on_segment(point, a, b)
        dist = (cand[0] - point[0]) ** 2 + (cand[1] - point[1]) ** 2
        if best_d is None or dist < best_d:
            best, best_d = cand, dist
    return best


def clamp_centre(camera, hero):
    """Clamp centre from a static reading of Camera::ApplyClamp.

    If the hero is outside the region and SoftClamp > 0,
    centre = hero + SoftClamp * (P - hero). If SoftClamp <= 0, centre = P.
    Two or fewer points give the rectangle; three or more use the points
    in the order given, with an even-odd test and the nearest edge point.
    """
    clamp = camera.get("clamp") if camera else None
    if not isinstance(clamp, dict) or clamp.get("command") == "ClearCameraClamp":
        return None, None
    points = _clamp_points(camera)
    soft = _soft_clamp(camera)
    if not points or soft is None:
        return None, "clamp points or SoftClamp missing"
    zoom = _num(camera.get("zoom")) or 1.0
    width = _num(camera.get("width")) or 1920.0
    height = _num(camera.get("height")) or 1080.0
    half_w = math.floor(width / zoom) * 0.5
    half_h = math.floor(height / zoom) * 0.5
    if len(points) >= 3:
        projected = _project_polygon(hero, points)
        inside = _inside_polygon(hero, points)
    elif len(points) == 2:
        xs = [points[0][0], points[1][0]]
        ys = [points[0][1], points[1][1]]
        left, right = min(xs) + half_w, max(xs) - half_w
        bottom, top = min(ys) + half_h, max(ys) - half_h
        if left > right:
            left = right = 0.5 * (min(xs) + max(xs))
        if bottom > top:
            bottom = top = 0.5 * (min(ys) + max(ys))
        projected = (min(max(hero[0], left), right), min(max(hero[1], bottom), top))
        inside = left <= hero[0] <= right and bottom <= hero[1] <= top
    else:
        return None, "clamp points or SoftClamp missing"
    if inside:
        return hero, "clamp"
    if soft <= 0:
        return projected, "clamp"
    centre = (
        hero[0] + soft * (projected[0] - hero[0]),
        hero[1] + soft * (projected[1] - hero[1]),
    )
    return centre, "clamp"


def camera_centre(camera, hero):
    if not camera:
        return hero, "hero"
    clamped, why = clamp_centre(camera, hero)
    if why == "clamp points or SoftClamp missing":
        return None, why
    if clamped is not None:
        return clamped, "clamp"
    position = camera.get("position")
    request = camera.get(position) if position in ("lock", "pan") else None
    targets = camera.get("targets") or []
    if camera.get("trackingPlayer") is True:
        return hero, "hero"
    if len(targets) != 1:
        return None, "targets"
    centre = (_num(targets[0].get("x")), _num(targets[0].get("y")))
    if centre[0] is None or centre[1] is None:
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
    drawn_y = world[1] - (offset_z or 0.0)
    sx = width / 2.0 + (world[0] - centre[0]) * zoom
    sy = height / 2.0 + (drawn_y - centre[1]) * zoom
    clip = (0.5 * sx, 0.5 * sy + 42.0)
    return (sx, sy, clip, centre, zoom), why


def predicted_entry(spec, launch, path, order, times=None):
    t0 = _num(launch.get("t"))
    if t0 is None or spec is None:
        return None, None
    times = times if times is not None else path_times(path)
    t = t0
    end = t0 + spec["fuse"] + pellet_delay(spec, spec["pellets"] - 1)
    all_fired = t0 + pellet_delay(spec, spec["pellets"] - 1)
    while t <= end:
        hero = hero_at(path, t, times)
        pellets = fly_all_pellets(spec, launch, t, path, order, times=times)
        if not pellets or hero is None:
            return None, None
        for index, flown in pellets:
            if in_inset(hero, (flown[0], flown[1])):
                return t, index
        if all(not item[1][2] for item in pellets) and t > all_fired:
            return None, None
        t += 0.05
    return None, None


def launch_frenzy(launch):
    return launch.get("frenzy") is True


def frame_gaps(frames):
    """Sparse if consecutive frames in the same named room step by other than 1."""
    pairs = 0
    wide = 0
    steps = Counter()
    prev_f = None
    prev_room = None
    for frame, room, _world in frames:
        if room is None or frame is None:
            prev_f, prev_room = frame, room
            continue
        if prev_f is not None and prev_room == room:
            try:
                step = int(frame) - int(prev_f)
            except (TypeError, ValueError):
                prev_f, prev_room = frame, room
                continue
            pairs += 1
            steps[step] += 1
            if step != 1 and step != 0:
                wide += 1
        prev_f, prev_room = frame, room
    share = (wide / pairs) if pairs else 0.0
    usable = Counter({step: count for step, count in steps.items() if step != 0})
    modal = usable.most_common(1)[0][0] if usable else 1
    return {
        "pairs": pairs, "wide": wide, "share": share,
        "sparse": share > 0.05, "obsEvery": modal,
    }


def part_c_session(launches, path, joined, order_by_weapon, visits, times, skips):
    rows = []
    weapons = {weapon: label for label, weapon in PART_C}
    for launch in launches:
        label = weapons.get(launch.get("weapon"))
        spec = WEAPONS.get(launch.get("weapon"))
        if label is None or spec is None:
            continue
        hero = (_num(launch.get("heroX")), _num(launch.get("heroY")))
        origin = (_num(launch.get("x")), _num(launch.get("y")))
        if None in hero or None in origin:
            skips["launch missing position"] += 1
            continue
        if in_inset(hero, origin):
            skips["launch inside the inset"] += 1
            continue
        order = order_by_weapon.get(launch.get("weapon"), "symmetric")
        entry, pellet = predicted_entry(spec, launch, path, order, times=times)
        if entry is None:
            skips["no predicted inset entry"] += 1
            continue
        deaths = joined.get(id(launch), [])
        late = any((_num(death.get("t")) or 0) > entry + 0.3 for death in deaths)
        frames = []
        skip = None
        offset_z = spec.get("offset_z") or 0.0
        visit = visit_at(visits, entry)
        for delay in (0.1, 0.3):
            flown = fly(spec, launch, pellet, entry + delay, path, order=order, times=times)
            snap = snap_at(path, entry + delay, times)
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
                "frame": snap[6], "matchedWorldT": snap[0],
                "dt": abs(snap[0] - (entry + delay)),
                "zoom": screen[4], "centre": (round(screen[3][0], 1), round(screen[3][1], 1)),
                "room": snap[5], "visit": visit["index"] if visit else None,
                "world": (round(flown[0], 1), round(flown[1], 1)),
                "screen": (round(screen[0], 1), round(screen[1], 1)),
                "clip": (round(screen[2][0], 1), round(screen[2][1], 1)),
                "clipOffsetZ": None if lifted is None else (
                    round(lifted[2][0], 1), round(lifted[2][1], 1)),
                "offsetZ": offset_z,
            })
        if skip and all(frame is None for frame in frames):
            skips[skip] += 1
            continue
        rows.append({
            "label": label, "weapon": launch.get("weapon"),
            "launch_t": launch.get("t"), "log_t": launch.get("log_t"),
            "owner": launch.get("owner"), "ownerName": launch.get("ownerName"),
            "volley": launch.get("volley"), "entry_t": entry, "pellet": pellet,
            "late_death": late, "room": launch.get("room"),
            "visit": visit["index"] if visit else None,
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
        visit = row.get("visit") or 0
        if len(chosen[label]) >= 10 or per_room[(label, room, visit)] >= 3:
            continue
        chosen[label].append(row)
        per_room[(label, room, visit)] += 1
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
        "by_weapon_ambiguous": defaultdict(list),
        "by_weapon_ambiguous_launches": defaultdict(set),
        "paths": [], "cutoffs": [], "joined": {}, "part_c_rows": [],
        "session_lossy": [], "session_sparse": [],
        "heroOwned": 0, "slowLaunches": 0, "speedLaunches": 0, "frenzyLaunches": 0,
        "gapPairs": 0, "gapWide": 0, "obsEvery": [],
        "badLines": 0, "badRows": 0, "badCounters": 0,
        "partCSkips": Counter(), "traits": set(), "freezeDash": False,
        "accountWarnings": [], "wave_hits": [],
    }
    for name in COUNTERS:
        pool[name] = 0
    return pool


def analyse_session(session, pool):
    path = hero_path(session["path_rows"])
    times = path_times(path)
    visits = build_visits(path)
    data = {
        "launches": session["launches"],
        "deaths": session["deaths"],
        "reflects": session["reflects"],
        "ids": dedupe_ids(session["ids"]),
        "follows": session["follows"],
        "keys": session["keys"],
        "dashes": session["dashes"],
        "duplicateLaunch": session["duplicate_launch"],
        "duplicateDeath": session["duplicate_death"],
        "probeErrors": session["probe_errors"],
        "missingAttackerByName": session["missing_by_name"],
    }
    data.update(session["counters"])
    session_end = path[-1][0] if path else None
    session_start = path[0][0] if path else None
    (pairs, unmatched_launches, unmatched_deaths, unmatched_pellets, joined,
     ambiguous, ambiguous_launches, missing_by_launch) = match_pairs(
        data["launches"], data["deaths"])
    link_chained(data["launches"], visits)
    pool["wave_hits"].extend(score_wave_hits(
        session["hits"].values(), data["launches"], path, times))
    cutoff = {"launches": set(), "deaths": set()}
    for launch in data["launches"]:
        spec = WEAPONS.get(launch.get("weapon"))
        should, why = shot_should_have_ended(spec, launch, visits, session_end)
        if not should and why in ("room load", "session end"):
            cutoff["launches"].add(id(launch))
    for death in data["deaths"]:
        if cutoff_death(death, session_start, session_end, visits):
            cutoff["deaths"].add(id(death))
    lost = any(data[name] for name in ("lostLaunch", "lostDeath"))
    gaps = frame_gaps(session["frames"])
    pool["sessions"] += 1
    pool["session_lossy"].append(lost)
    pool["session_sparse"].append(gaps["sparse"])
    pool["gapPairs"] += gaps["pairs"]
    pool["gapWide"] += gaps["wide"]
    pool["obsEvery"].append(gaps["obsEvery"])
    pool["badLines"] += session["bad_lines"]
    pool["badRows"] += session["bad_rows"]
    pool["badCounters"] += session["bad_counters"]
    pool["traits"].update(session["traits"])
    if "FreezeTimeDashTrait" in session["traits"]:
        pool["freezeDash"] = True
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
        name = launch.get("weapon") or death.get("weapon") or death.get("name") or "?"
        by_weapon_pairs[name].append((launch, death))
    sparse = gaps["sparse"]
    for name, weapon_pairs in by_weapon_pairs.items():
        spec = WEAPONS.get(name)
        packed = [(launch, death, path, session_end, "symmetric", lost, sparse)
                  for launch, death in weapon_pairs]
        if spec and spec.get("homing") and spec["pellets"] > 1:
            order, _scores, _undecided = choose_homing_fan(spec, packed)
        else:
            order, _scores = choose_fan(spec, weapon_pairs)
        order_by_weapon[name] = order
        for launch, death in weapon_pairs:
            pool["by_weapon_pairs"][name].append(
                (launch, death, path, session_end, order, lost, sparse))
    for death in data["deaths"]:
        pool["by_weapon_deaths"][weapon_of_death_bucket(death, pairs, ambiguous)].append(death)
    for launch in data["launches"]:
        name = launch.get("weapon") or launch.get("projectile") or "?"
        pool["by_weapon_launches"][name].append(
            (launch, path, session_end, cutoff, lost, sparse, visits, missing_by_launch))
        if id(launch) in ambiguous_launches:
            pool["by_weapon_ambiguous_launches"][name].add(id(launch))
    for death in unmatched_deaths:
        pool["by_weapon_unmatched_deaths"][death.get("weapon") or death.get("name") or "?"].append(death)
    for death in ambiguous:
        pool["by_weapon_ambiguous"][death.get("weapon") or death.get("name") or "?"].append(death)
    for launch in unmatched_pellets:
        pool["by_weapon_unmatched_pellets"][launch.get("weapon") or "?"].append(launch)
    pool["part_c_rows"].extend(
        part_c_session(data["launches"], path, joined, order_by_weapon, visits, times,
                       pool["partCSkips"]))
    return data, path, joined


def weapon_of_death_bucket(death, pairs, ambiguous=None):
    for launch, joined_death in pairs:
        if joined_death is death:
            return launch.get("weapon") or death.get("weapon") or death.get("name") or "?"
    if ambiguous:
        for item in ambiguous:
            if item is death or (
                    item.get("seq") == death.get("seq") and item.get("t") == death.get("t")):
                weapons = [w for w in (item.get("_candidateWeapons") or []) if w]
                if weapons and len(set(weapons)) == 1:
                    return weapons[0]
                return death.get("weapon") or death.get("name") or "?"
    return death.get("weapon") or death.get("name") or "?"


def _position_fail(spec, median, p90, long_median, long_p90):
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
    return fail, reasons


def _score_errors(spec, pair_rows, order, adjust_scale=1.0):
    errors, full_errors = [], []
    alongs, crosses = [], []
    bins = {label: [] for label, _lo, _hi in FLIGHT_BINS}
    long_errors = []
    angle_errors = []
    skipped_endings = 0
    not_fired = 0
    no_index = 0
    scored_deaths = []
    mid_paths = []
    along_rates, cross_rates = [], []
    path_times_cache = {}
    for launch, death, path, _end, _order, _lossy, _sparse in pair_rows:
        if death.get("heroOwned") is True:
            skipped_endings += 1
            continue
        if death.get("deflected") or death.get("killedVictim"):
            skipped_endings += 1
            continue
        if spec and spec["pellets"] > 1 and join_key(death.get("fireIndex")) is None:
            no_index += 1
            continue
        death_t = _num(death.get("t"))
        dx, dy = _num(death.get("x")), _num(death.get("y"))
        launch_t = _num(launch.get("t"))
        if spec is None or None in (death_t, dx, dy, launch_t):
            continue
        times = path_times_cache.get(id(path))
        if times is None:
            times = path_times(path)
            path_times_cache[id(path)] = times
        fire_index = death.get("fireIndex")
        index = fire_index if spec["pellets"] > 1 else 0
        flight = death_t - launch_t - pellet_delay(spec, index)
        if flight < 0 and spec.get("interval"):
            # The caster was stopped first (handoff 175). It dies where it
            # waited, so it says nothing about the model. One that died
            # elsewhere had left, so the model is wrong and it is scored.
            home = math.hypot(dx - (_num(launch.get("x")) or 0.0), dy - (_num(launch.get("y")) or 0.0))
            if home <= NOT_FIRED_REACH:
                not_fired += 1
                continue
        flown = fly(spec, launch, index, death_t, path, order=order,
                    adjust_scale=adjust_scale, times=times, cap=False)
        full = fly(spec, launch, index, death_t, path, order=order, full_barrel=True,
                   adjust_scale=adjust_scale, times=times, cap=False)
        if flown is None:
            continue
        err = math.hypot(flown[0] - dx, flown[1] - dy)
        errors.append(err)
        if full is not None:
            full_errors.append(math.hypot(full[0] - dx, full[1] - dy))
        along, cross = along_cross((flown[0], flown[1]), (dx, dy), flown[3])
        alongs.append(along)
        crosses.append(cross)
        if flight > 1e-9:
            along_rates.append(along / flight)
            cross_rates.append(cross / flight)
        bins[flight_bin(flight)].append(err)
        if flight >= LONG_FLIGHT:
            long_errors.append(err)
        logged_angle = _num(death.get("angle"))
        if logged_angle is not None:
            angle_errors.append(abs(wrap_delta(logged_angle, flown[3])))
        scored_deaths.append(death)
        if spec.get("homing") and flight > 0:
            mid_t = launch_t + 0.5 * flight
            mid = fly(spec, launch, index, mid_t, path, order=order,
                      adjust_scale=adjust_scale, times=times, cap=False)
            mid_paths.append(None if mid is None else (mid[0], mid[1]))
        else:
            mid_paths.append(None)
    return {
        "errors": errors, "full_errors": full_errors, "alongs": alongs, "crosses": crosses,
        "bins": bins, "long_errors": long_errors, "angle_errors": angle_errors,
        "skipped_endings": skipped_endings, "not_fired": not_fired, "no_index": no_index,
        "scored_deaths": scored_deaths, "mid_paths": mid_paths,
        "along_rates": along_rates, "cross_rates": cross_rates,
    }


def _ghost_launch_counts(spec, launch_rows, unmatched_deaths, ambiguous, cutoff,
                         group_ids=None):
    pellets = spec["pellets"] if spec else 1
    ended = 0
    missing_pellets = 0
    ghost_kinds = defaultdict(int)
    group_ids = group_ids if group_ids is not None else {id(item[0]) for item in launch_rows}
    sessions = defaultdict(lambda: {
        "ended": 0, "missing": 0, "lost": False, "sparse": False, "unjoined": 0,
    })
    launch_session = {}
    for item in launch_rows:
        launch, path, session_end, _cutoff, item_lost, item_sparse, visits, missing_by_launch = item
        key = id(path)
        launch_session[id(launch)] = key
        sessions[key]["lost"] = sessions[key]["lost"] or item_lost
        sessions[key]["sparse"] = sessions[key]["sparse"] or item_sparse
        should, _why = shot_should_have_ended(spec, launch, visits, session_end)
        if not should:
            continue
        ended += 1
        sessions[key]["ended"] += 1
        missing = missing_by_launch.get(id(launch), 0)
        missing_pellets += missing
        sessions[key]["missing"] += missing
        if missing:
            death_t = None
            kind = expected_end_kind(spec, launch, death_t)
            ghost_kinds[kind] += missing
    span_groups = False
    subtract = 0
    session_subtract = defaultdict(int)
    for death in ambiguous:
        candidates = death.get("_candidates") or []
        in_group = [cid for cid in candidates if cid in group_ids]
        if candidates and len(in_group) == len(candidates):
            subtract += 1
            session_subtract[launch_session.get(in_group[0])] += 1
        elif in_group:
            span_groups = True
    missing_pellets = max(0, missing_pellets - subtract)
    for key, row in sessions.items():
        row["missing"] = max(0, row["missing"] - session_subtract.get(key, 0))
    n_launch = float(ended)
    k_launch = missing_pellets / pellets if pellets else float(missing_pellets)
    judged = [death for death in unmatched_deaths if id(death) not in cutoff["deaths"]]
    k_death = len(judged) / pellets if pellets else float(len(judged))
    n_death = float(ended) if ended else float(len(judged))
    # Soften only sessions whose own ghosts could be explained by loss or sparsity.
    explainable = False
    hard_fail = False
    for key, row in sessions.items():
        n = float(row["ended"])
        k = max(0.0, row["missing"] / pellets) if pellets else float(row["missing"])
        lower = wilson_lower(k, n)
        if lower is not None and lower > MAX_GHOST:
            if row["lost"] or row["sparse"]:
                explainable = True
            else:
                hard_fail = True
    return {
        "nLaunch": n_launch, "kLaunch": k_launch,
        "nDeath": n_death, "kDeath": k_death,
        "launchGhost": (k_launch / n_launch) if n_launch else None,
        "deathGhost": (k_death / n_death) if n_death else None,
        "ghostKinds": dict(ghost_kinds),
        "lost": explainable and not hard_fail, "sparse": False,
        "ended": ended, "missingPellets": missing_pellets,
        "spanGroups": span_groups, "hardFail": hard_fail, "explainable": explainable,
    }


def _verdict_from_stats(spec, scored, not_on_hero, long_n, median, p90, long_median, long_p90,
                        ghosts, no_index):
    reasons = []
    if spec is None:
        return "no model", ["no dead-reckoning model for this weapon"]
    if scored < MIN_DEATHS or not_on_hero < MIN_NOT_ON_HERO or long_n < MIN_LONG:
        return "not enough evidence", [
            f"need {MIN_DEATHS} scored deaths, {MIN_NOT_ON_HERO} scored not on the hero, "
            f"and {MIN_LONG} flights of at least {LONG_FLIGHT} s"]
    if median is None or p90 is None or long_median is None or long_p90 is None:
        return "not enough evidence", ["could not score matched deaths"]
    fail, reasons = _position_fail(spec, median, p90, long_median, long_p90)
    if fail:
        return "fail", reasons
    if ghosts.get("alongGrow") is not None and (
            abs(ghosts["alongGrow"]) >= 100.0 or abs(ghosts["crossGrow"]) >= 100.0):
        reasons.append(
            f"along/cross growth to longest flight {ghosts['alongGrow']:.1f} / "
            f"{ghosts['crossGrow']:.1f} >= 100")
        return "fail", reasons
    ghost_fail = False
    ghost_undecided = False
    explainable = ghosts.get("explainable") and not ghosts.get("hardFail")
    for label, k, n, rate in (
        ("ended pellets with no death", ghosts["kLaunch"], ghosts["nLaunch"], ghosts["launchGhost"]),
        ("unjoined deaths", ghosts["kDeath"], ghosts["nDeath"], ghosts["deathGhost"]),
    ):
        lower = wilson_lower(k, n)
        if ghosts.get("hardFail") or (lower is not None and lower > MAX_GHOST):
            ghost_fail = True
            reasons.append(
                f"{label} Wilson lower bound {0.0 if lower is None else lower:.1%} > {MAX_GHOST:.0%} "
                f"(k={k:.2f}, n={n:.0f})")
        elif rate is not None and rate > MAX_GHOST:
            ghost_undecided = True
            reasons.append(
                f"{label} observed {rate:.1%} > {MAX_GHOST:.0%} but Wilson lower bound "
                f"{0.0 if lower is None else lower:.1%} is not")
    if ghost_fail and explainable:
        reasons.append("lost rows or a sparse log could explain the excess")
        verdict = "inconclusive"
    elif ghost_fail:
        verdict = "fail"
    elif ghost_undecided or ghosts.get("spanGroups"):
        verdict = GHOST_UNDECIDED
        reasons.append("pool more sessions")
        if ghosts.get("spanGroups"):
            reasons.append("an ambiguous death spans the groups being scored")
    else:
        verdict = LIMITS_MET
        reasons.append("part C is a clip check by eye")
    if spec.get("spread") and not spec.get("auto_fail"):
        reasons.append(f"authored Spread {spec['spread']:g}; measured errors decide")
    if no_index:
        reasons.append(f"{no_index} multi-pellet deaths without FireIndex were not scored")
        if verdict == LIMITS_MET:
            verdict = "not enough evidence"
    return verdict, reasons


def score_weapon_sessions(name, pair_rows, deaths, launch_rows, unmatched_deaths,
                          unmatched_pellets, cutoff, held_launches, ambiguous, order=None):
    spec = WEAPONS.get(name)
    if order is None:
        order = pair_rows[0][4] if pair_rows else "symmetric"
    fan_scores = None
    fan_verdicts = None
    fan_positions = None
    undecided_fan = False
    if spec and spec["pellets"] > 1 and not spec.get("homing"):
        _chosen, fan_scores = choose_fan(spec, [(row[0], row[1]) for row in pair_rows])
        order = _chosen
    if spec and spec.get("homing") and spec["pellets"] > 1:
        order, fan_scores, undecided_fan = choose_homing_fan(spec, pair_rows)
        fan_positions = {}
        for fan_order in FAN_ORDERS:
            pack = _score_errors(spec, pair_rows, fan_order)
            fan_positions[fan_order] = (
                statistics.median(pack["errors"]) if pack["errors"] else None)
    scored_pack = _score_errors(spec, pair_rows, order) if spec else {
        "errors": [], "full_errors": [], "alongs": [], "crosses": [],
        "bins": {label: [] for label, _lo, _hi in FLIGHT_BINS},
        "long_errors": [], "angle_errors": [], "skipped_endings": 0, "not_fired": 0, "no_index": 0,
        "scored_deaths": [], "mid_paths": [], "along_rates": [], "cross_rates": [],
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
    ghosts = _ghost_launch_counts(
        spec, launch_rows, unmatched_deaths, ambiguous, cutoff,
        group_ids={id(item[0]) for item in launch_rows})
    longest = None
    if spec:
        range_t = range_time(spec)
        longest = min(spec["fuse"], range_t)
    along_rate = statistics.median(scored_pack["along_rates"]) if scored_pack.get("along_rates") else None
    cross_rate = statistics.median(scored_pack["cross_rates"]) if scored_pack.get("cross_rates") else None
    ghosts["alongGrow"] = None if along_rate is None or longest is None else along_rate * longest
    ghosts["crossGrow"] = None if cross_rate is None or longest is None else cross_rate * longest
    ghosts["longP90"] = long_p90
    launches_n = len(launch_rows)
    hero_owned = sum(1 for death in deaths if death.get("heroOwned") is True)
    angle_median = statistics.median(scored_pack["angle_errors"]) if scored_pack["angle_errors"] else None
    angle_p90 = percentile(scored_pack["angle_errors"], 0.9) if scored_pack["angle_errors"] else None

    verdict, reasons = _verdict_from_stats(
        spec, len(errors), not_on_hero, len(long_errors), median, p90, long_median, long_p90,
        ghosts, scored_pack["no_index"])

    if undecided_fan and verdict not in ("no model", "not enough evidence", "fail"):
        verdict = "undecided fan"
        reasons.append(
            f"fan Angles do not separate the orders by {FAN_SEP_DEG:g} deg; "
            f"symmetric {fan_scores.get('symmetric')}, engine {fan_scores.get('engine')}")

    turn_check = None
    if spec and spec.get("homing") and verdict in (LIMITS_MET, TURN_UNKNOWN, GHOST_UNDECIDED):
        wrong_meet = []
        max_mid = 0.0
        true_mids = scored_pack["mid_paths"]
        for scale in TURN_SCALES:
            other = _score_errors(spec, pair_rows, order, adjust_scale=scale)
            other_median = statistics.median(other["errors"]) if other["errors"] else None
            other_p90 = percentile(other["errors"], 0.9) if other["errors"] else None
            other_long_m = statistics.median(other["long_errors"]) if other["long_errors"] else None
            other_long_p = percentile(other["long_errors"], 0.9) if other["long_errors"] else None
            other_fail, _r = _position_fail(
                spec, other_median or 1e9, other_p90 or 1e9, other_long_m or 1e9,
                other_long_p or 1e9)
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
        if wrong_meet and verdict == LIMITS_MET:
            verdict = TURN_UNKNOWN
            reasons.append(
                f"{TURN_UNKNOWN}; largest mid-flight distance {max_mid:.1f}; "
                f"death Angle median {angle_median if angle_median is not None else 'n/a'}")

    joined_n = len(pair_rows)
    deflected_n = sum(1 for death in deaths if death.get("deflected") is True)
    killed_n = sum(1 for death in deaths if death.get("killedVictim") is True)
    return {
        "weapon": name, "deaths": deaths_n, "scored": len(errors),
        "notOnHero": not_on_hero, "joined": joined_n,
        "median": median, "p90": p90, "longMedian": long_median, "longP90": long_p90,
        "longN": len(long_errors),
        "fullMedian": statistics.median(scored_pack["full_errors"]) if scored_pack["full_errors"] else None,
        "along": statistics.median(scored_pack["alongs"]) if scored_pack["alongs"] else None,
        "cross": statistics.median(scored_pack["crosses"]) if scored_pack["crosses"] else None,
        "alongGrow": ghosts.get("alongGrow"), "crossGrow": ghosts.get("crossGrow"),
        "bins": {label: (statistics.median(vals) if vals else None, len(vals))
                 for label, vals in scored_pack["bins"].items()},
        "deathGhost": ghosts["deathGhost"], "launchGhost": ghosts["launchGhost"],
        "ghostKinds": ghosts["ghostKinds"],
        "wilsonLaunch": wilson_lower(ghosts["kLaunch"], ghosts["nLaunch"]),
        "wilsonDeath": wilson_lower(ghosts["kDeath"], ghosts["nDeath"]),
        "unmatchedDeaths": len(unmatched_deaths),
        "unmatchedPellets": len(unmatched_pellets),
        "skippedEndings": scored_pack["skipped_endings"], "noIndex": scored_pack["no_index"],
        "notFired": scored_pack["not_fired"],
        "fanOrder": order, "fanScores": fan_scores, "fanVerdicts": fan_verdicts,
        "fanPositions": fan_positions,
        "cutoffDeaths": sum(1 for death in deaths if id(death) in cutoff["deaths"]),
        "cutoffLaunches": sum(1 for item in launch_rows if id(item[0]) in cutoff["launches"]),
        "verdict": verdict, "reasons": reasons,
        "launches": launches_n, "heldLaunches": len(held_launches),
        "ambiguous": len(ambiguous),
        "heroOwned": hero_owned, "deflected": deflected_n, "killedVictim": killed_n,
        "angleMedian": angle_median, "angleP90": angle_p90,
        "turnCheck": turn_check,
        "alteredLaunches": sum(1 for item in launch_rows if launch_frenzy(item[0])),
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
        ambiguous = pool["by_weapon_ambiguous"].get(name, [])
        frenzy_pairs = [row for row in pair_rows if launch_frenzy(row[0])]
        frenzy_launches = [row for row in launch_rows if launch_frenzy(row[0])]
        main_pairs = [row for row in pair_rows if not launch_frenzy(row[0])]
        main_launches = [row for row in launch_rows if not launch_frenzy(row[0])]
        frenzy_ids = {id(row[0]) for row in frenzy_launches}
        main_deaths = [death for launch, death, *_rest in pair_rows
                       if id(launch) not in frenzy_ids]
        unmatched_ids = {id(death) for death in unmatched_deaths}
        # Unmatched deaths cannot be assigned to the Frenzy set or the main set.
        main_deaths.extend(death for death in deaths if id(death) in unmatched_ids)
        frenzy_missing = [launch for launch in unmatched_pellets if launch_frenzy(launch)]
        main_missing = [launch for launch in unmatched_pellets if not launch_frenzy(launch)]
        score = score_weapon_sessions(
            name, main_pairs, main_deaths, main_launches,
            unmatched_deaths, main_missing, cutoff, held, ambiguous)
        score["alteredLaunches"] = len(frenzy_launches)
        if len(frenzy_launches) >= ALTERED_MIN:
            frenzy_deaths = [death for launch, death, *_rest in pair_rows
                             if id(launch) in frenzy_ids]
            score["alteredScore"] = score_weapon_sessions(
                name, frenzy_pairs, frenzy_deaths, frenzy_launches, [], frenzy_missing,
                cutoff, set(), [])
        frenzy_passed = (
            score.get("alteredScore")
            and score["alteredScore"]["verdict"] == LIMITS_MET)
        if (score["verdict"] == LIMITS_MET and frenzy_launches and not frenzy_passed):
            score["verdict"] = "log limits met for non-Frenzy launches only, part C unchecked"
            score["reasons"].append(
                "Frenzy launches of this weapon must not reach the policy")
        scores.append(score)
        _account_weapon(pool, score, name, deaths, launch_rows, pair_rows,
                        unmatched_deaths, ambiguous)
    return scores


def _account_weapon(pool, score, name, deaths, launch_rows, pair_rows,
                    unmatched_deaths, ambiguous):
    printed = score["joined"] + score["ambiguous"] + score["unmatchedDeaths"]
    frenzy_joined = 0
    if score.get("alteredScore"):
        frenzy_joined = score["alteredScore"]["joined"]
        printed += frenzy_joined
    if printed != len(deaths):
        pool["accountWarnings"].append(
            f"{name}: deaths {len(deaths)} != joined {score['joined']}+{frenzy_joined} + "
            f"ambiguous {score['ambiguous']} + unmatched {score['unmatchedDeaths']}")
    if score["launches"] + score["alteredLaunches"] != len(launch_rows):
        pool["accountWarnings"].append(
            f"{name}: launches {len(launch_rows)} != main {score['launches']} + "
            f"Frenzy {score['alteredLaunches']}")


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
        "overflow reflects {overflowReflect}, lost unsent launches {lostLaunch}, "
        "lost unsent deaths {lostDeath}, lost unsent reflects {lostReflect}, "
        "lost follow {lostFollow}".format(**pool))
    lines.append(
        "skipped: launches missing owner {skipLaunchNoOwner}, missing projectile "
        "{skipLaunchNoProjectile}; deaths hero {skipDeathHero}, no location "
        "{skipDeathNoLocation}; missing attacker {missingAttacker}, "
        "missing attacker other {missingAttackerOther}".format(**pool))
    if pool["missingAttackerByName"]:
        bits = ", ".join(f"{name} {count}" for name, count in
                         sorted(pool["missingAttackerByName"].items()))
        lines.append(f"missing attacker by name: {bits}")
    lines.append(
        f"duplicates: launches {pool['duplicateLaunch']}, deaths {pool['duplicateDeath']} "
        f"(about two repeats per row are expected: each row is sent three times); "
        f"probe errors {pool['probeErrors']}; bad lines {pool['badLines']}; "
        f"non-dict rows {pool['badRows']}; non-numeric counters {pool['badCounters']}")
    lines.append(
        f"unmatched launches: {len(pool['unmatchedLaunches'])}; "
        f"unmatched deaths: {len(pool['unmatchedDeaths'])}; "
        f"unmatched pellets: {len(pool['unmatchedPellets'])}; "
        f"ambiguous deaths: {len(pool['ambiguous'])}")
    lines.append(f"heroOwned deaths: {pool['heroOwned']}")
    lines.append(
        f"launches under slow motion {pool['slowLaunches']}, changed game speed "
        f"{pool['speedLaunches']} (counted; scored in the main set, because t is game "
        f"time), Frenzy {pool['frenzyLaunches']}")
    lines.append(
        "unmatched deaths cannot be assigned to the Frenzy set or the main set.")
    if pool["obsEvery"]:
        lines.append(
            "obs-every from frame steps: " + ", ".join(str(item) for item in pool["obsEvery"]))
    if any(pool["session_sparse"]):
        lines.append(
            "warning: a session has consecutive frames that do not step by 1 in more "
            "than 5% of cases outside loads. That session may have run without "
            "--obs-every 1; only its own rows' ghost counts are treated as possibly "
            "incomplete.")
    if pool["freezeDash"]:
        lines.append(
            "note: FreezeTimeDashTrait was present in the logged hero traits. "
            "Straight shots may look wrong while that dash slow is active "
            "(Powers.lua:753).")
    elif pool["launches"]:
        lines.append(
            "FreezeTimeDashTrait was not seen in logged hero.traits. If the tray was "
            "hidden, the trait may still have been held.")
    lines.append(
        f"cut off by session end or room load: launches {pool['cutoffLaunches']}, "
        f"deaths {pool['cutoffDeaths']}")
    if pool["accountWarnings"]:
        lines.append("accounting warning:")
        for item in pool["accountWarnings"]:
            lines.append(f"  {item}")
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
            f"joined {score['joined']}, scored {score['scored']}, "
            f"ambiguous {score['ambiguous']}, deflected {score['deflected']}, "
            f"heroOwned {score['heroOwned']}, killed victim {score['killedVictim']}, "
            f"cut off launches {score['cutoffLaunches']}, cut off deaths {score['cutoffDeaths']}, "
            f"unmatched deaths {score['unmatchedDeaths']}, "
            f"not on hero {score['notOnHero']}, median {fmt(score['median'])}, "
            f"p90 {fmt(score['p90'])}, long median {fmt(score['longMedian'])}, "
            f"long p90 {fmt(score['longP90'])} (n={score['longN']}), "
            f"unjoined deaths {death_ghost}, ended pellets with no death {launch_ghost}, "
            f"{score['verdict']}")
        lines.append(
            f"    full-barrel median {fmt(score['fullMedian'])} (information); "
            f"along-track {fmt(score['along'])}, cross-track {fmt(score['cross'])}")
        lines.append(
            f"    growth to longest flight: along {fmt(score.get('alongGrow'))}, "
            f"cross {fmt(score.get('crossGrow'))}; long-flight p90 {fmt(score['longP90'])}. "
            f"This does not catch random spread.")
        bin_bits = ", ".join(
            f"{label} {fmt(score['bins'][label][0])} n={score['bins'][label][1]}"
            for label, _lo, _hi in FLIGHT_BINS)
        lines.append(f"    flight bins: {bin_bits}")
        if score.get("wilsonLaunch") is not None or score.get("wilsonDeath") is not None:
            lines.append(
                f"    Wilson lower bound: launch ghost {fmt(score['wilsonLaunch'], 3)}, "
                f"death ghost {fmt(score['wilsonDeath'], 3)}")
        if score.get("angleMedian") is not None:
            lines.append(
                f"    death Angle vs predicted heading: median {fmt(score['angleMedian'])}, "
                f"p90 {fmt(score['angleP90'])}")
        if score.get("turnCheck"):
            check = score["turnCheck"]
            lines.append(
                f"    turn-rate check: wrong models meeting limits {check['wrongMeet']}; "
                f"largest mid-flight distance {fmt(check['maxMid'])}")
        if score.get("fanPositions"):
            lines.append(
                f"    homing fan position medians: symmetric {fmt(score['fanPositions']['symmetric'])}, "
                f"engine {fmt(score['fanPositions']['engine'])}; "
                f"Angle medians symmetric {fmt((score['fanScores'] or {}).get('symmetric'))}, "
                f"engine {fmt((score['fanScores'] or {}).get('engine'))}; "
                f"chosen {score['fanOrder']} (undecided if Angle medians differ by less "
                f"than {FAN_SEP_DEG:g} deg)")
        elif score["fanScores"]:
            lines.append(
                f"    fan order chosen {score['fanOrder']} from death Angle; "
                f"symmetric {fmt(score['fanScores'].get('symmetric'))}, "
                f"engine {fmt(score['fanScores'].get('engine'))}")
        if score["ghostKinds"]:
            bits = ", ".join(f"{kind} {count}" for kind, count in sorted(score["ghostKinds"].items()))
            lines.append(f"    missing pellets by expected end: {bits}")
        lines.append(
            f"    skipped endings {score['skippedEndings']}, no FireIndex {score['noIndex']}, never fired {score['notFired']}, "
            f"held launches {score['heldLaunches']}, Frenzy launches {score['alteredLaunches']}")
        if score.get("alteredScore"):
            alt = score["alteredScore"]
            lines.append(
                f"    Frenzy score: scored {alt['scored']}, "
                f"median {fmt(alt['median'])}, p90 {fmt(alt['p90'])}, "
                f"launch ghost {('n/a' if alt['launchGhost'] is None else format(alt['launchGhost'], '.1%'))}, "
                f"{alt['verdict']}")
        for reason in score["reasons"]:
            lines.append(f"    {reason}")
    if pool["wave_hits"]:
        lines.append("  waves at recorded hits (their deaths only test the end of the range):")
    for name in sorted({row[0] for row in pool["wave_hits"]}):
        rows = [row for row in pool["wave_hits"] if row[0] == name]
        found = [row for row in rows if row[2] is not None]
        lines.append(f"    {name}: hits {len(rows)}, with a wave in flight {len(found)}")
        for label, lo, hi in (("all", 0.0, 1e9),) + FLIGHT_BINS:
            gaps = [abs(row[2][0]) for row in found if lo <= row[1] < hi]
            if gaps:
                side = max(row[2][1] for row in found if lo <= row[1] < hi)
                lines.append(
                    f"      flight {label}: n={len(gaps)}, front edge to his body median "
                    f"{statistics.median(gaps):.1f}, p90 {percentile(gaps, 0.9):.1f}, "
                    f"furthest to the side {side:.1f}")
    lines.append("")
    lines.append("part C: candidate launches from outside the inset")
    lines.append("  geometry is not modelled: a wall may have stopped the shot.")
    lines.append("  clip pixel = (0.5*sx, 0.5*sy + 42) for a 960x602 clip.")
    lines.append(
        "  OffsetZ clip points are inferred: world Y grows downwards, so drawn height "
        "subtracts OffsetZ from world Y. Not a live measurement.")
    lines.append(
        "  clamp centre: if the hero is outside and SoftClamp > 0, "
        "centre = hero + SoftClamp * (P - hero); if SoftClamp <= 0, centre = P. "
        "Static reading of Camera::ApplyClamp. ClearCameraClamp is not a clamp.")
    lines.append(
        "  clip time = log_t - clip start + HUD offset. Clip start is in clips.jsonl. "
        "See camera_view.md for the HUD offset procedure.")
    if pool["partCSkips"]:
        bits = ", ".join(f"{reason} {count}" for reason, count in sorted(pool["partCSkips"].items()))
        lines.append(f"  skipped launches: {bits}")
    for label, _weapon in PART_C:
        rows = candidates[label]
        lines.append(f"  {label}: {len(rows)} candidate(s)")
        for row in rows:
            lines.append(
                f"    room={row['room']} visit={row['visit']} owner={row['owner']} "
                f"name={row['ownerName']} launch=({row['x']},{row['y']}) angle={row['angle']} "
                f"hero=({row['heroX']},{row['heroY']}) worldT={row['launch_t']} "
                f"log_t={row['log_t']} entry={row['entry_t']:.3f} pellet={row['pellet']} "
                f"late death={row['late_death']} OffsetZ={row['offsetZ']} (inferred)")
            for frame in row["frames"]:
                if frame is None:
                    lines.append("      frame unavailable: snapshot more than 0.1 s away, "
                                 "or the camera centre could not be placed")
                    continue
                lines.append(
                    f"      +{frame['delay']:.1f}s f={frame['frame']} "
                    f"matched worldT={frame['matchedWorldT']} dt={frame['dt']:.3f} "
                    f"zoom={frame['zoom']} centre={frame['centre']} "
                    f"room={frame['room']} visit={frame['visit']} "
                    f"log_t={frame['log_t']} world={frame['world']} "
                    f"screen={frame['screen']} clip={frame['clip']} "
                    f"clip with OffsetZ={frame['clipOffsetZ']}")
    return "\n".join(lines) + "\n"


def analyse(paths):
    pool = empty_pool()
    obs_rows = missing_probe = 0
    for session in iter_sessions(paths):
        obs_rows += session["obs_rows"]
        missing_probe += session["missing_probe"]
        if not session["path_rows"] and not session["launches"] and not session["deaths"] and not session["ids"]:
            pool["sessions"] += 1
            pool["badLines"] += session["bad_lines"]
            pool["badRows"] += session["bad_rows"]
            pool["badCounters"] += session["bad_counters"]
            continue
        analyse_session(session, pool)
    scores = score_pooled(pool)
    candidates = rank_part_c(pool["part_c_rows"])
    part_a = part_a_summary(pool)
    pool["missingAttackerByName"] = dict(pool["missingAttackerByName"])
    pool["traits"] = sorted(pool["traits"])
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
        "badLines": pool["badLines"],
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
