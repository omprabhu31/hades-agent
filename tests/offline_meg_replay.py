"""Project Meg exposure offline. Run with PYTHONPATH=. and a parent policy source.

Named shots label scoring windows and reconstruct approximate geometry.
Only recorded visible observations with projected hero motion reach the policies.
"""
import argparse
from collections import Counter
from dataclasses import dataclass
import json
import math
from pathlib import Path

from agent.env.actions import ATTACK, DASH
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy.heuristic import HeuristicPolicy
from offline_ranged_replay import load_policy, point


BEAM = "HarpyBeam"
LUNGE = "HarpyLunge"
LEAD = {BEAM: 0.55, LUNGE: 0.87}
TAIL = {BEAM: 2000 / 800, LUNGE: 0.3}
DECISION = 0.1


@dataclass(frozen=True)
class Shot:
    time: float
    origin: tuple[float, float]
    axis: float

    def exposed(self, now, pos, weapon):
        age = now - self.time
        if not 0 <= age <= TAIL[weapon]:
            return False
        x, y = pos[0] - self.origin[0], pos[1] - self.origin[1]
        if weapon == LUNGE:
            along = x * math.cos(self.axis) - y * math.sin(self.axis)
            across = x * math.sin(self.axis) + y * math.cos(self.axis)
            return -55 <= along <= 755 and abs(across) <= 55
        # Project each shot's travel for one decision, padding its nominal
        # ray for spread and the hero's footprint. No cover or i-frames.
        for spoke in range(-2, 3):
            theta = self.axis + math.radians(35 * spoke)
            along = x * math.cos(theta) - y * math.sin(theta)
            across = x * math.sin(theta) + y * math.cos(theta)
            if 90 + max(0, age - DECISION) * 800 - 45 <= along <= 90 + age * 800 + 45:
                if abs(across) <= 45:
                    return True
        return False


def fights(path):
    frames, shots = [], {weapon: [] for weapon in LEAD}
    with path.open("rb") as log:
        for line in log:
            if b'"A_Boss01"' not in line or b'"obs"' not in line:
                continue
            row = json.loads(line)
            if row["k"] != "obs":
                continue
            obs = row["d"]["obs"]
            hero = obs.get("hero") or {}
            if obs.get("room", {}).get("name") != "A_Boss01" or "x" not in hero or "y" not in hero:
                continue
            now = row["t"]
            if frames and (now < frames[-1][0] or now - frames[-1][0] > 10):
                yield frames, shots
                frames, shots = [], {weapon: [] for weapon in LEAD}
            frames.append((now, obs))
            info = row["d"]["info"]
            for shot in sorted(info.get("shots", []), key=lambda shot: -shot["age"]):
                weapon = shot["name"]
                if weapon not in shots or shot["age"] > 0.15 or shot.get("angle") is None:
                    continue
                time = now - shot["age"]
                entries = shots[weapon]
                if not entries or time - entries[-1].time > 0.08:
                    entries.append(Shot(time, point(shot), math.radians(shot["angle"])))
    if frames:
        yield frames, shots


def volleys(weapon, shots):
    group = []
    for shot in shots:
        if group and (weapon == LUNGE or shot.time - group[-1].time > 0.65):
            yield group
            group = []
        group.append(shot)
    if group:
        yield group


def simulate(frames, shots, weapon, policy_type, grid):
    policy = policy_type()
    start, finish = shots[0].time - LEAD[weapon], shots[-1].time + TAIL[weapon]
    next_decision = start
    hero = None
    counts = Counter()
    for now, obs in frames:
        if now < next_decision or now > finish:
            continue
        next_decision = now + DECISION - 0.001
        if hero is None:
            hero = obs["hero"].copy()
        visible = {**obs["hero"], **{key: hero[key] for key in ("x", "y", "angle") if key in hero}}
        move, button, _ = policy.act({**obs, "hero": visible})
        if move:
            dx, dy = combat_direction(int(move) - 1)
            stride = 300 if button == DASH else 54
            dest = hero["x"] + dx * stride, hero["y"] + dy * stride
            aligned, mirror = grid.alignment(obs.get("doors", []))
            if not aligned or grid.terrain_step_clear(
                planner.transform(point(hero), mirror), planner.transform(dest, mirror)
            ):
                hero["x"], hero["y"] = dest
            hero["angle"] = math.degrees(math.atan2(-dy, dx)) % 360
        counts["decisions"] += 1
        counts["exposed"] += any(shot.exposed(now, point(hero), weapon) for shot in shots)
        counts["attack_presses"] += button == ATTACK
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("log", type=Path)
    args = parser.parse_args()
    parent = load_policy(args.parent, "parent_meg_heuristic")
    grid = planner.load("A_Boss01")
    if grid is None:
        parser.error("prepare runtime/geometry/A_Boss01.json before replay")
    totals = {weapon: [Counter(), Counter()] for weapon in LEAD}
    metrics = ("decisions", "exposed", "attack_presses")
    for index, (frames, by_weapon) in enumerate(fights(args.log), start=1):
        print(f"Fight {index}, {len(frames)} observations")
        for weapon, shots in by_weapon.items():
            groups = list(volleys(weapon, shots))
            print(f"  {weapon}: {len(groups)} attack windows, {len(shots)} shot events")
            for label, count, policy in zip(("parent", "updated"), totals[weapon], (parent, HeuristicPolicy)):
                projected = Counter()
                for group in groups:
                    projected.update(simulate(frames, group, weapon, policy, grid))
                count.update(projected)
                print(f"    {label}", *(f"{metric}={projected[metric]}" for metric in metrics))
    for weapon, (before, after) in totals.items():
        print(f"{weapon} projection")
        for metric in metrics:
            print(f"  {metric}: {before[metric]} -> {after[metric]}")


if __name__ == "__main__":
    main()
