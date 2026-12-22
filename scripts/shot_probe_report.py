#!/usr/bin/env python3
"""Score probe 163 logs: dead-reckoned shots against recorded deaths.

Reads live jsonl rows {t, k, f, d} and uses only d.info.probe163 plus the
hero path and camera fields needed to place a predicted point. Existing
session logs have no probe163 rows; until the next live session this script
can be checked only on synthetic data.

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

# Weapon and projectile constants from the installed Game/ files. Spread
# that is random per shot is marked; those weapons cannot pass.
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
    },
    "SpreadShotWeapon": {
        "kind": "straight", "barrel": 70, "pellets": 5, "fan": 25.0,
        "speed": 450.0, "accel": 0.0, "max_speed": 450.0,
        "range": 1600.0, "fuse": 5.0, "homing": False, "spread": 0.0,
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
MAX_ALIVE = 0.05
DT = 1.0 / 60.0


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


def load_logs(paths):
    """Stream jsonl logs. Later files continue the same session only if named."""
    snapshots = []
    missing_probe = 0
    obs_rows = 0
    for path in paths:
        with Path(path).open(encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if row.get("k") != "obs":
                    continue
                obs_rows += 1
                data = row.get("d") if isinstance(row.get("d"), dict) else {}
                info = data.get("info") if isinstance(data.get("info"), dict) else {}
                probe = info.get("probe163")
                obs = data.get("obs") if isinstance(data.get("obs"), dict) else {}
                hero = obs.get("hero") if isinstance(obs.get("hero"), dict) else {}
                camera = info.get("camera") if isinstance(info.get("camera"), dict) else {}
                snapshots.append({
                    "log_t": _num(row.get("t")),
                    "frame": row.get("f"),
                    "hero": hero,
                    "camera": camera,
                    "room": (obs.get("room") or {}).get("name") if isinstance(obs.get("room"), dict) else None,
                    "probe": probe if isinstance(probe, dict) else None,
                })
                if not isinstance(probe, dict):
                    missing_probe += 1
    return snapshots, obs_rows, missing_probe


def dedupe(snapshots):
    launches, deaths = {}, {}
    ids, follows, keys, dashes = [], [], {}, []
    overflow_launch = overflow_death = lost_launch = lost_death = 0
    duplicate_launch = duplicate_death = 0
    probe_errors = 0
    for snap in snapshots:
        probe = snap["probe"]
        if probe is None:
            continue
        if probe.get("error"):
            probe_errors += 1
        overflow_launch = max(overflow_launch, int(probe.get("overflowLaunch") or 0))
        overflow_death = max(overflow_death, int(probe.get("overflowDeath") or 0))
        lost_launch = max(lost_launch, int(probe.get("lostLaunch") or 0))
        lost_death = max(lost_death, int(probe.get("lostDeath") or 0))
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
            launches[seq] = item
        for row in _rows(probe.get("deaths")):
            seq = row.get("seq")
            if seq in deaths:
                duplicate_death += 1
                continue
            item = dict(row)
            item["worldT"] = _num(row.get("t"))
            item["log_t"] = snap["log_t"]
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
    # Dashes are resent; keep the longest prefix of unique times.
    unique_dashes = []
    seen = set()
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
    ids = unique_ids
    unique_follows, seen_follows = [], set()
    for row in follows:
        key = row.get("t")
        if key in seen_follows:
            continue
        seen_follows.add(key)
        unique_follows.append(row)
    follows = unique_follows
    return {
        "launches": list(launches.values()),
        "deaths": list(deaths.values()),
        "ids": ids,
        "follows": follows,
        "keys": keys,
        "dashes": unique_dashes,
        "overflowLaunch": overflow_launch,
        "overflowDeath": overflow_death,
        "lostLaunch": lost_launch,
        "lostDeath": lost_death,
        "duplicateLaunch": duplicate_launch,
        "duplicateDeath": duplicate_death,
        "probeErrors": probe_errors,
    }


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
    return best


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
    # One pellet: fly that heading. Several without FireIndex: fly the first
    # and let the caller pick the closest later if needed.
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


def match_pairs(launches, deaths):
    """Join on owner and volley. One launch may own several deaths (pellets).

    OnWeaponFired carries Volley but not FireIndex; FireIndex arrives on death
    and selects the pellet. A launch is unmatched only when no death joins it.
    """
    pairs = []
    unmatched_deaths = []
    matched_launch_ids = set()
    launches_by_key = defaultdict(list)
    for row in launches:
        launches_by_key[(row.get("owner"), row.get("volley"))].append(row)
    for death in sorted(deaths, key=lambda row: _num(row.get("t")) or 0.0):
        key = (death.get("owner"), death.get("volley"))
        candidates = []
        death_t = _num(death.get("t"))
        for launch in launches_by_key.get(key, []):
            launch_t = _num(launch.get("t"))
            if launch_t is None or death_t is None:
                continue
            if 0 <= death_t - launch_t <= 6.0:
                candidates.append(launch)
        if not candidates:
            unmatched_deaths.append(death)
            continue
        weapon = death.get("weapon")
        named = [row for row in candidates if weapon and row.get("weapon") == weapon]
        pool = named or candidates
        launch = max(pool, key=lambda row: _num(row.get("t")) or 0.0)
        matched_launch_ids.add(id(launch))
        pairs.append((launch, death))
    unmatched_launches = [row for row in launches if id(row) not in matched_launch_ids]
    return pairs, unmatched_launches, unmatched_deaths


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


def weapon_of(launch, death):
    return death.get("weapon") or launch.get("weapon") or death.get("name") or launch.get("projectile")


def score_weapon(name, pairs, path):
    spec = WEAPONS.get(name)
    errors = []
    not_on_hero = 0
    alive_after = 0
    scored = 0
    for launch, death in pairs:
        if death.get("onHero") is not True:
            not_on_hero += 1
        death_t = _num(death.get("t"))
        dx, dy = _num(death.get("x")), _num(death.get("y"))
        if spec is None or death_t is None or dx is None or dy is None:
            continue
        fire_index = death.get("fireIndex")
        if fire_index is None:
            fire_index = launch.get("fireIndex")
        flown = None
        if spec["pellets"] > 1 and fire_index is None:
            best = None
            for _index, pellet in fly_all_pellets(spec, launch, death_t, path):
                err = math.hypot(pellet[0] - dx, pellet[1] - dy)
                if best is None or err < best[0]:
                    best = (err, pellet)
            if best is not None:
                flown = best[1]
                errors.append(best[0])
        else:
            flown = fly(spec, launch, fire_index if spec["pellets"] > 1 else 0, death_t, path)
            if flown is not None:
                errors.append(math.hypot(flown[0] - dx, flown[1] - dy))
        later = fly(spec, launch, fire_index if spec["pellets"] > 1 else 0, death_t + 0.1, path)
        if later is not None and later[2]:
            alive_after += 1
        scored += 1
    deaths_n = len(pairs)
    median = statistics.median(errors) if errors else None
    p90 = percentile(errors, 0.9) if errors else None
    alive_share = (alive_after / scored) if scored else None
    reasons = []
    if deaths_n < MIN_DEATHS or not_on_hero < MIN_NOT_ON_HERO:
        verdict = "not enough evidence"
        reasons.append(f"need {MIN_DEATHS} deaths and {MIN_NOT_ON_HERO} not on the hero")
    elif spec is None:
        verdict = "not enough evidence"
        reasons.append("no dead-reckoning model for this weapon")
    elif spec.get("spread"):
        verdict = "fail"
        reasons.append("random spread is not modelled")
    elif median is None or p90 is None or alive_share is None:
        verdict = "not enough evidence"
        reasons.append("could not score matched deaths")
    else:
        fail = False
        if median > MAX_MEDIAN:
            fail = True
            reasons.append(f"median {median:.1f} > {MAX_MEDIAN:.0f}")
        if p90 > MAX_P90:
            fail = True
            reasons.append(f"p90 {p90:.1f} > {MAX_P90:.0f}")
        if alive_share > MAX_ALIVE:
            fail = True
            reasons.append(f"still alive {alive_share:.1%} > {MAX_ALIVE:.0%}")
        # Part C is checked by eye, so the script never prints a bare pass.
        if fail:
            verdict = "fail"
        else:
            verdict = "log limits met, part C unchecked"
            reasons.append("part C is a clip check by eye")
    return {
        "weapon": name,
        "deaths": deaths_n,
        "notOnHero": not_on_hero,
        "median": median,
        "p90": p90,
        "aliveShare": alive_share,
        "verdict": verdict,
        "reasons": reasons,
        "scored": scored,
    }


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


def part_c(launches, path):
    chosen = {label: [] for label, _weapon in PART_C}
    weapons = {weapon: label for label, weapon in PART_C}
    for launch in sorted(launches, key=lambda row: _num(row.get("t")) or 0.0):
        label = weapons.get(launch.get("weapon"))
        if label is None or len(chosen[label]) >= 10:
            continue
        spec = WEAPONS.get(launch.get("weapon"))
        hero = (_num(launch.get("heroX")), _num(launch.get("heroY")))
        origin = (_num(launch.get("x")), _num(launch.get("y")))
        if None in hero or None in origin:
            continue
        if in_inset(hero, origin):
            continue
        entry = predicted_entry(spec, launch, path)
        if entry is None:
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
            "frames": frames,
        })
    return chosen


def part_a_summary(data):
    ids = data["ids"]
    exists_true = sum(1 for row in ids if row.get("exists") is True)
    nonempty = []
    for row in ids:
        for key in ("byType", "Standing", "FX_Standing_Add", "FX_Standing_Top", "FX_Add_Top"):
            values = row.get(key) or []
            if values:
                nonempty.append((row.get("t"), key, values))
    volley_ids = sum(1 for row in ids if row.get("volleyIsId") is True)
    dash_ids = sum(1 for row in data["dashes"] if row.get("idExists") is True)
    return {
        "samples": len(ids),
        "existsTrue": exists_true,
        "nonemptyLists": nonempty,
        "volleyIsId": volley_ids,
        "follows": data["follows"],
        "keys": data["keys"],
        "dashes": len(data["dashes"]),
        "dashIdExists": dash_ids,
    }


def format_report(paths, obs_rows, missing_probe, data, scores, candidates, part_a):
    lines = []
    lines.append("shot probe 163 report")
    lines.append("logs: " + ", ".join(str(path) for path in paths))
    lines.append(f"obs rows: {obs_rows}; obs rows without probe163: {missing_probe}")
    if data["launches"] or data["deaths"] or data["ids"]:
        lines.append("probe163 rows were present.")
    else:
        lines.append("no probe163 rows: existing session logs cannot score this probe. "
                     "The script is tested on synthetic data only until the live session.")
    lines.append(
        "buffer: overflow launches {overflowLaunch}, overflow deaths {overflowDeath}, "
        "lost unsent launches {lostLaunch}, lost unsent deaths {lostDeath}".format(**data)
    )
    lines.append(
        f"deduped repeats: launches {data['duplicateLaunch']}, deaths {data['duplicateDeath']}; "
        f"probe errors {data['probeErrors']}"
    )
    unmatched_l = data["unmatchedLaunches"]
    unmatched_d = data["unmatchedDeaths"]
    lines.append(f"unmatched launches: {len(unmatched_l)}; unmatched deaths: {len(unmatched_d)}")
    lines.append("")
    lines.append("part A: ids")
    lines.append(
        f"  samples {part_a['samples']}; ProjectileExists true {part_a['existsTrue']}; "
        f"volley IdExists {part_a['volleyIsId']}; dash samples {part_a['dashes']}; "
        f"NearbyDangerId IdExists {part_a['dashIdExists']}"
    )
    if part_a["nonemptyLists"]:
        lines.append("  a lookup returned ids; follow locations:")
        for item in part_a["nonemptyLists"]:
            lines.append(f"    t={item[0]} {item[1]} {item[2]}")
        for follow in part_a["follows"]:
            lines.append(f"    follow t={follow.get('t')} {follow.get('locs')}")
    else:
        lines.append("  every id list was empty, as 163 expected.")
    if part_a["keys"]:
        for event, keys in sorted(part_a["keys"].items()):
            names = ", ".join(f"{item.get('k')}:{item.get('t')}" for item in _rows(keys))
            lines.append(f"  {event} keys: {names}")
    else:
        lines.append("  no triggerArgs key sketches.")
    lines.append("")
    lines.append("part B: dead reckoning at death")
    if not scores:
        lines.append("  no matched deaths.")
    for score in scores:
        median = "n/a" if score["median"] is None else f"{score['median']:.1f}"
        p90 = "n/a" if score["p90"] is None else f"{score['p90']:.1f}"
        alive = "n/a" if score["aliveShare"] is None else f"{score['aliveShare']:.1%}"
        lines.append(
            f"  {score['weapon']}: deaths {score['deaths']}, not on hero {score['notOnHero']}, "
            f"median {median}, p90 {p90}, still alive 0.1 s after death {alive}, "
            f"{score['verdict']}"
        )
        for reason in score["reasons"]:
            lines.append(f"    {reason}")
    lines.append("")
    lines.append("part C: candidate launches from outside the inset "
                 "(a person checks the clips; this script does not score the drawing)")
    for label, _weapon in PART_C:
        rows = candidates[label]
        lines.append(f"  {label}: {len(rows)} candidate(s)")
        for row in rows:
            lines.append(
                f"    launch worldT={row['launch_t']} log_t={row['log_t']} "
                f"owner={row['owner']} volley={row['volley']} entry worldT={row['entry_t']:.3f}"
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
    snapshots, obs_rows, missing_probe = load_logs(paths)
    data = dedupe(snapshots)
    path = hero_path(snapshots)
    pairs, unmatched_launches, unmatched_deaths = match_pairs(data["launches"], data["deaths"])
    data["unmatchedLaunches"] = unmatched_launches
    data["unmatchedDeaths"] = unmatched_deaths
    by_weapon = defaultdict(list)
    for launch, death in pairs:
        by_weapon[weapon_of(launch, death)].append((launch, death))
    scores = [score_weapon(name, by_weapon[name], path) for name in sorted(by_weapon)]
    candidates = part_c(data["launches"], path)
    part_a = part_a_summary(data)
    text = format_report(paths, obs_rows, missing_probe, data, scores, candidates, part_a)
    return {
        "text": text,
        "data": data,
        "scores": scores,
        "candidates": candidates,
        "partA": part_a,
        "obsRows": obs_rows,
        "missingProbe": missing_probe,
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
