"""Project decision-by-decision exposure from recorded volleys without running the game.

Pass a parent heuristic source and bridge JSONL paths with PYTHONPATH=. The debug
shot ledger labels evaluation windows and geometry. Only obs reaches either policy.
On aligned maps, a projected movement pulse that fails the wall and gap check
holds its position. This does not model sliding or partial movement.
"""

import argparse
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
import json
import math
from pathlib import Path
import sys
import types

from agent.env.actions import ATTACK, DASH, aim_sector
from agent.env.navigation import CombatApproach, combat_direction
from agent.macro.planner import GEOMETRY_DIR, transform
from agent.policy.heuristic import HeuristicPolicy


LABELS = ("main", "a82b44c", "new")
WITCH_LANE_HALF_WIDTH = 27.5
WITCH = "LightRangedWeaponElite"
STONE = "HeavyRangedWeaponSplitter"
CLUSTER = "BloodlessGrenadierCluster"
LOB = "BloodlessGrenadierRangedElite"
ORDINARY_LOB = "BloodlessGrenadierRanged"
LOBS = (LOB, ORDINARY_LOB)
DURATIONS = {WITCH: 0.7, STONE: 4.25, CLUSTER: 1.3, LOB: 1.6, ORDINARY_LOB: 1.6}
SOURCES = {"LightRangedElite", "HeavyRangedSplitterMiniboss", "BloodlessGrenadierElite", "BloodlessGrenadier"}
UNSCORED = {"HeavyRangedSplitterFragment", "BloodlessGrenadierDeathDrop"}
FILTER = tuple(name.encode() for name in SOURCES | set(DURATIONS) | UNSCORED)
STRIDES = {"walk": 54, "dash": 300}


def point(unit):
    return unit["x"], unit["y"]


def bearing(origin, dest):
    return math.atan2(origin[1] - dest[1], dest[0] - origin[0])


@dataclass
class Volley:
    weapon: str
    owner: int
    launched: float
    origin: tuple
    axis: float
    bolts: list[tuple[float, tuple[float, float], float]] = field(default_factory=list)

    def lane_exposed(self, now, pos):
        for launched, (x, y), axis in self.bolts:
            if not 0 <= now - launched <= DURATIONS[WITCH]:
                continue
            dx, dy = pos[0] - x, pos[1] - y
            along = dx * math.cos(axis) - dy * math.sin(axis)
            cross = dx * math.sin(axis) + dy * math.cos(axis)
            if -WITCH_LANE_HALF_WIDTH <= along <= 1200 + WITCH_LANE_HALF_WIDTH:
                if abs(cross) <= WITCH_LANE_HALF_WIDTH:
                    return True
        return False

    def exposed(self, now, pos):
        dx, dy = pos[0] - self.origin[0], pos[1] - self.origin[1]
        if self.weapon in (CLUSTER, *LOBS):
            return math.hypot(dx, dy / 0.58) <= 280
        if self.weapon == WITCH:
            along = dx * math.cos(self.axis) - dy * math.sin(self.axis)
            cross = dx * math.sin(self.axis) + dy * math.cos(self.axis)
            return -55 <= along <= 1255 and abs(cross) <= 55 + max(0, along) * math.tan(math.radians(20))
        distance = math.hypot(dx, dy)
        if distance > 3000:
            return False
        theta = bearing(self.origin, pos)
        for index in range(8):
            age = now - self.launched - 0.25 * index
            offset = theta - self.axis - index * math.pi / 4
            if 0 <= age <= 2.5 and distance * math.cos(offset) >= 0:
                if distance * abs(math.sin(offset)) <= 55:
                    return True
        return False


def encounters(path):
    """Read successive stretches of relevant samples without crossing rooms."""
    frames, volleys, latest, seen, hits = [], [], {}, set(), []
    room, last = None, -1
    witch_volleys = {}
    with path.open("rb") as stream:
        for line in stream:
            if b'"obs"' not in line or not any(tag in line for tag in FILTER):
                continue
            row = json.loads(line)
            if row["k"] != "obs":
                continue
            obs = row["d"]["obs"]
            if "x" not in obs.get("hero", {}) or "y" not in obs["hero"]:
                continue
            key = (obs.get("room", {}).get("name"), obs.get("room", {}).get("depth"))
            now = row["t"]
            if key != room or row["f"] <= last or (frames and now - frames[-1][0] > 0.4):
                if frames:
                    yield frames, volleys, hits
                frames, volleys, latest, hits = [], [], {}, []
                witch_volleys = {}
            if row["f"] <= last:
                seen.clear()
            room, last = key, row["f"]
            frames.append((now, obs))
            info = row["d"].get("info") or {}
            for hit in info.get("heroDamage", []):
                identity = tuple(sorted(hit.items()))
                weapon = hit.get("weapon")
                if identity not in seen and (weapon in DURATIONS or weapon in UNSCORED):
                    seen.add(identity)
                    hits.append((now, weapon, point(obs["hero"]), identity))
            names = {enemy.get("id"): enemy.get("name") for enemy in obs.get("enemies", [])}
            shots = sorted(info.get("shots", []), key=lambda shot: shot["age"], reverse=True)
            for shot in shots:
                age, owner, name = shot["age"], shot["owner"], shot["name"]
                if age > 0.15:
                    continue
                if name == "LightRangedWeapon" and names.get(owner) == "LightRangedElite":
                    weapon = WITCH
                elif name == "BloodlessGrenadierRanged" and names.get(owner) == "BloodlessGrenadierElite":
                    weapon = LOB
                elif name == ORDINARY_LOB and names.get(owner) == "BloodlessGrenadier":
                    weapon = ORDINARY_LOB
                elif name in (STONE, CLUSTER):
                    weapon = name
                else:
                    continue
                launched = now - age
                key = (weapon, owner)
                previous = latest.get(key, -math.inf)
                separation = 0.06 if weapon == WITCH else 0.14
                if launched - previous <= separation:
                    continue
                if weapon == STONE and launched - previous <= 2.05:
                    continue
                latest[key] = launched
                hero = min(frames[-8:], key=lambda frame: abs(frame[0] - launched))[1]["hero"]
                origin = point(shot)
                if weapon in LOBS:
                    origin = point(hero)
                axis = math.radians(shot["angle"]) if shot.get("angle") is not None else bearing(origin, point(hero))
                if weapon == WITCH:
                    active = witch_volleys.get(owner)
                    if active is None or launched - active.launched > 0.38:
                        active = Volley(weapon, owner, launched, origin, axis)
                        witch_volleys[owner] = active
                        volleys.append(active)
                    active.bolts.append((launched, origin, axis))
                else:
                    volleys.append(Volley(weapon, owner, launched, origin, axis))
    if frames:
        yield frames, volleys, hits


def simulate(frames, volley, policy_class):
    policy = policy_class(infer_stalls=False)
    terrain = CombatApproach()
    hero = None
    next_decision = 0.0
    exposure = lane_exposure = attacks = evasions = decisions = 0
    positions = {}
    in_range = contact_presses = 0
    first_contact = None
    start = volley.launched - (0.25 if volley.weapon == WITCH else 0.08)
    finish = volley.launched + DURATIONS[volley.weapon]
    for now, obs in frames:
        if now < next_decision or now < start - 1 or now > finish:
            continue
        next_decision = now + 0.099
        _, grid, (aligned, mirror) = terrain.terrain_view(obs)
        if now < start:
            policy.act(obs)
            continue
        if hero is None:
            hero = obs["hero"].copy()
        visible_hero = {**obs["hero"], **{key: hero[key] for key in ("x", "y", "angle") if key in hero}}
        projected_obs = {**obs, "hero": visible_hero}
        move, button, aim = policy.act(projected_obs)
        if volley.weapon in LOBS and now >= volley.launched:
            owner = next((enemy for enemy in obs.get("enemies", [])
                          if enemy.get("id") == volley.owner), None)
            origin = point(hero)
            if owner and math.dist(origin, point(owner)) <= policy.config.attack_range:
                in_range += 1
                if button == ATTACK and int(aim) == aim_sector(bearing(origin, point(owner))):
                    contact_presses += 1
                    if first_contact is None:
                        first_contact = now - volley.launched
        if move:
            dx, dy = combat_direction(int(move) - 1)
            stride = STRIDES["dash" if button == DASH else "walk"]
            origin = point(hero)
            end = origin[0] + dx * stride, origin[1] + dy * stride
            if not aligned or grid.terrain_step_clear(transform(origin, mirror), transform(end, mirror),
                                                      include_lava=False):
                hero["x"], hero["y"] = end
            hero["angle"] = math.degrees(math.atan2(-dy, dx)) % 360
        if now >= volley.launched:
            positions[now] = point(hero)
            decisions += 1
            exposure += volley.exposed(now, point(hero))
            if volley.weapon == WITCH:
                lane_exposure += volley.lane_exposed(now, point(hero))
            attacks += int(button == ATTACK)
            evasions += bool(move and policy.reflex_movement and not policy.approach_pulse
                             and not getattr(policy, "ranged_guard_only", False))
    return (decisions, exposure, lane_exposure, attacks, evasions), positions, in_range, contact_presses, first_contact


def replay(path, baseline, previous, since, until, geometry):
    counts = Counter()
    names = ("decisions", "exposed", "lane_exposed", "attacks", "evading")
    for frames, volleys, hits in encounters(path):
        scored = {}
        for now, weapon, _, _ in hits:
            if since <= now < until:
                counts[weapon, "hits"] += 1
        for volley in volleys:
            start = volley.launched
            if not since <= start < until or frames[0][0] > start - 0.08:
                continue
            if frames[-1][0] < start + DURATIONS[volley.weapon] - 0.1:
                continue
            counts[volley.weapon, "volleys"] += 1
            result, traces = {}, {}
            for label, cls in zip(LABELS, (baseline, previous, HeuristicPolicy)):
                measures, traces[label], in_range, contacts, first_contact = simulate(frames, volley, cls)
                if volley.weapon in LOBS:
                    counts[volley.weapon, label, "in_range"] += in_range
                    counts[volley.weapon, label, "contacts"] += contacts
                    counts[volley.weapon, label, "contact_windows"] += first_contact is not None
                    # Charge a no-contact window the full horizon so missed
                    # opportunities cannot improve the mean.
                    counts[volley.weapon, label, "first_contact_s"] += (
                        first_contact if first_contact is not None else DURATIONS[volley.weapon]
                    )
                result[label] = dict(zip(names, measures))
                for metric, value in result[label].items():
                    counts[volley.weapon, label, metric] += value
            times = list(traces[LABELS[0]])
            for hit_time, weapon, observed, identity in hits:
                if weapon != volley.weapon or not start <= hit_time <= start + DURATIONS[weapon]:
                    continue
                exposed_at_hit = volley.lane_exposed if weapon == WITCH else volley.exposed
                if not exposed_at_hit(hit_time, observed):
                    continue
                index = bisect_right(times, hit_time) - 1
                if index < 0 or hit_time - times[index] > 0.2:
                    continue
                key = (hit_time, weapon, identity)
                if key not in scored or start > scored[key][0]:
                    scored[key] = start, {label: exposed_at_hit(hit_time, trace[times[index]])
                                          for label, trace in traces.items()}
            if geometry:
                geometry.write(json.dumps({"log": path.name, **vars(volley), "metrics": result}) + "\n")
        for (_, weapon, _), (_, exposed) in scored.items():
            counts[weapon, "scored_hits"] += 1
            for label in LABELS:
                counts[weapon, label, "hit_exposure"] += exposed[label]
    print(path.name)
    for weapon in sorted(DURATIONS.keys() | UNSCORED):
        print(weapon, f"hits={counts[weapon, 'hits']} scored_hits={counts[weapon, 'scored_hits']}"
              f" volleys={counts[weapon, 'volleys']}")
        if counts[weapon, "volleys"]:
            for label in LABELS:
                print(" ", label, *(f"{key}={counts[weapon, label, key]}" for key in (*names, "hit_exposure")))
    return counts


def load_policy(path, name):
    module = types.ModuleType(name)
    sys.modules[name] = module
    exec(compile(path.read_text(), str(path), "exec"), module.__dict__)
    return module.HeuristicPolicy


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("previous", type=Path)
    parser.add_argument("logs", nargs="+", type=Path)
    parser.add_argument("--geometry", type=argparse.FileType("w"))
    parser.add_argument("--since", type=lambda value: datetime.fromisoformat(value).timestamp(), default=-math.inf)
    parser.add_argument("--until", type=lambda value: datetime.fromisoformat(value).timestamp(), default=math.inf)
    args = parser.parse_args()
    baseline = load_policy(args.baseline, "parent_heuristic")
    previous = load_policy(args.previous, "previous_heuristic")
    if args.geometry:
        args.geometry.write(json.dumps({
            "decision_interval_s": 0.099, "strides": STRIDES, "durations_s": DURATIONS,
            "witch_spread_degrees": 20, "witch_range": 1200, "ray_margin": 55,
            "witch_lane_width": 2 * WITCH_LANE_HALF_WIDTH,
            "room_geometry_files": sorted(path.name for path in GEOMETRY_DIR.glob("*.json")),
            "stone_ray_interval_s": 0.25, "stone_ray_lifetime_s": 2.5, "stone_ray_range": 3000,
            "blast_radius": 280, "blast_y_scale": 0.58,
        }) + "\n")
    total = Counter()
    for path in args.logs:
        total.update(replay(path, baseline, previous, args.since, args.until, args.geometry))
    print("Total")
    for weapon in DURATIONS:
        print(weapon, f"scored_hits={total[weapon, 'scored_hits']}")
        for label in LABELS:
            n, exposure, lane, attack, evade = (total[weapon, label, key]
                                               for key in ("decisions", "exposed", "lane_exposed", "attacks", "evading"))
            print(label, n, exposure, attack, f"{evade / n:.1%}" if n else "n/a",
                  f"lane_exposure={lane}" if weapon == WITCH else "",
                  f"hit_exposure={total[weapon, label, 'hit_exposure']}")
            if weapon in LOBS and total[weapon, "volleys"]:
                windows = total[weapon, "volleys"]
                delay = total[weapon, label, "first_contact_s"] / windows
                print(f"  bomber_in_range_decisions={total[weapon, label, 'in_range']}"
                      f" bomber_aimed_in_range_presses={total[weapon, label, 'contacts']}"
                      f" windows_with_press={total[weapon, label, 'contact_windows']}/{windows}"
                      f" mean_first_press_or_window_end_s={delay:.3f}")


if __name__ == "__main__":
    main()
