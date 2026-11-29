"""Project hit-window movement from bridge JSONL, without starting the game.

Run with PYTHONPATH=. and pass the parent heuristic source and bridge log paths.
The counterfactual uses sampled enemies, a fixed walk stride and an instantaneous
dash. It measures clearance from geometric proxies, not engine collisions.
"""

import argparse
from collections import Counter, deque
from datetime import datetime
import json
import math
from pathlib import Path
import types
import sys

from agent.env.actions import DASH
from agent.policy.heuristic import HeuristicPolicy


WITCH = "LightRangedWeaponElite"
STONE = "HeavyRangedWeaponSplitter"
CLUSTER = "BloodlessGrenadierCluster"
SOURCES = {
    WITCH: "LightRangedElite",
    STONE: "HeavyRangedSplitterMiniboss",
    CLUSTER: "BloodlessGrenadierElite",
}
LOB = "BloodlessGrenadierRangedElite"
OTHER = {"HeavyRangedSplitterFragment", LOB, "BloodlessGrenadierDeathDrop"}
PROJECTILES = {STONE, CLUSTER, "BloodlessGrenadierRanged"}
FILTER = tuple(s.encode() for s in SOURCES.keys() | SOURCES.values() | OTHER)


def point(unit):
    return unit["x"], unit["y"]


def bearing(origin, dest):
    return math.atan2(origin[1] - dest[1], dest[0] - origin[0])


def events(path):
    """Yield the first copy of each relevant damage event and its lead-in."""
    seen, frames, recent = set(), deque(), {}
    room, last = None, -1
    with path.open("rb") as stream:
        for line in stream:
            if b'"obs"' not in line or not any(tag in line for tag in FILTER):
                continue
            row = json.loads(line)
            if row["k"] != "obs":
                continue
            obs = row["d"]["obs"]
            hero = obs.get("hero") or {}
            if "x" not in hero:
                continue
            key = (obs.get("room", {}).get("name"), obs.get("room", {}).get("depth"))
            now = row["t"]
            if key != room or row["f"] <= last or (frames and now - frames[-1][0] > 0.4):
                frames.clear()
                recent.clear()
            if row["f"] <= last:
                seen.clear()
            room, last = key, row["f"]
            while frames and frames[0][0] < now - 5.0:
                frames.popleft()
            info = row["d"].get("info") or {}
            for shot in info.get("shots", []):
                if shot["name"] in PROJECTILES:
                    recent[shot["name"]] = now - shot["age"], shot
            for hit in info.get("heroDamage", []):
                identity = tuple(sorted(hit.items()))
                weapon = hit.get("weapon")
                if identity not in seen and (weapon in SOURCES or weapon in OTHER):
                    seen.add(identity)
                    yield weapon, now, obs, recent, frames
            frames.append((now, obs))


def projection(weapon, now, obs, shots, frames):
    if weapon == LOB and "BloodlessGrenadierRanged" in shots:
        launched, _ = shots["BloodlessGrenadierRanged"]
        if not frames or not 0.35 <= now - launched <= 1.6:
            return None
        _, launch_obs = min(frames, key=lambda frame: abs(frame[0] - launched))
        x, y = point(launch_obs["hero"])
        return launched - 0.08, lambda p: math.hypot(p[0] - x, (p[1] - y) / 0.58) <= 280
    if weapon not in SOURCES:
        return None
    hit = point(obs["hero"])
    enemies = [e for e in obs.get("enemies", []) if e["name"] == SOURCES[weapon]]
    launched, shot = shots.get(weapon, (-math.inf, None))
    if weapon == CLUSTER and 0 < now - launched <= 1.3:
        centre = point(shot)
        return launched - 0.08, lambda p: math.dist(centre, p) <= 430
    if weapon == STONE and 0 < now - launched <= 4.25 and shot.get("angle") is not None and enemies:
        stone = next((e for e in enemies if e["id"] == shot["owner"]), None)
        if stone is None:
            return None
        origin = point(stone)
        axis = math.radians(shot["angle"])

        def inside(p):
            offset = math.remainder(bearing(origin, p) - axis, math.pi / 4)
            return math.dist(origin, p) * abs(math.sin(offset)) <= 55

        return now - 0.45, inside
    if weapon == WITCH and enemies:
        source = min(enemies, key=lambda enemy: math.dist(hit, point(enemy)))
        origin = point(source)
        axis = bearing(origin, hit)

        def inside(p):
            # The ledger identifies the weapon but has no bolt path. Fit a
            # contact line through the logged hit and the nearest visible witch.
            return math.dist(origin, p) * abs(math.sin(bearing(origin, p) - axis)) <= 55

        return now - 0.45, inside
    return None


def simulate(frames, start, policy_class):
    policy = policy_class(infer_stalls=False)
    x = y = angle = None
    next_decision = 0.0
    for now, obs in frames:
        if now < next_decision:
            continue
        next_decision = now + 0.099
        if now < start:
            policy.act(obs)
            continue
        if x is None:
            x, y = point(obs["hero"])
            angle = obs["hero"].get("angle") or 0
        move, button, _ = policy.act({**obs, "hero": {**obs["hero"], "x": x, "y": y, "angle": angle}})
        if move:
            angle = (int(move) - 1) * 45
            stride = 300 if button == DASH else 54
            x += stride * math.cos(math.radians(angle))
            y -= stride * math.sin(math.radians(angle))
    return None if x is None else (x, y)


def replay(path, baseline, since, until):
    counts = Counter()
    for weapon, now, obs, shots, frames in events(path):
        if not since <= now < until:
            continue
        counts[weapon, "hits"] += 1
        case = projection(weapon, now, obs, shots, frames)
        if case is None:
            continue
        start, inside = case
        if not frames or frames[0][0] > start or frames[-1][0] - start < 0.2:
            continue
        if not inside(point(obs["hero"])):
            continue
        old, new = (simulate(frames, start, cls) for cls in (baseline, HeuristicPolicy))
        if old is None or new is None:
            continue
        counts[weapon, "scored"] += 1
        counts[weapon, "baseline"] += inside(old)
        counts[weapon, "new"] += inside(new)
        counts[weapon, "avoided"] += inside(old) and not inside(new)
        counts[weapon, "added"] += inside(new) and not inside(old)
    print(path.name)
    for weapon in sorted(SOURCES.keys() | OTHER):
        names = ("hits", "scored", "baseline", "new", "avoided", "added")
        print(weapon, *(f"{name}={counts[weapon, name]}" for name in names))


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("baseline", type=Path)
    args.add_argument("logs", nargs="+", type=Path)
    args.add_argument("--since", type=lambda value: datetime.fromisoformat(value).timestamp(), default=-math.inf)
    args.add_argument("--until", type=lambda value: datetime.fromisoformat(value).timestamp(), default=math.inf)
    paths = args.parse_args()
    parent = types.ModuleType("parent_heuristic")
    sys.modules[parent.__name__] = parent
    exec(compile(paths.baseline.read_text(), str(paths.baseline), "exec"), parent.__dict__)
    for path in paths.logs:
        replay(path, parent.HeuristicPolicy, paths.since, paths.until)


if __name__ == "__main__":
    main()
