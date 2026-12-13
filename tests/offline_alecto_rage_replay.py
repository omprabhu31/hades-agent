"""Compare Alecto's rage holds on recorded decisions.

Usage: offline_alecto_rage_replay.py BASELINE MAIN_CHECKOUT EXTRACT_DIR TRACE
The trace contains per-hold headings and projected endpoints. Volley scoring
uses the recorded fire position and facing, and projects from the decision
nearest fire time over the estimated flight. One-step and volley projections
use nominal movement without collisions, attack locks or invulnerability.
"""
from collections import Counter
import json
import math
from pathlib import Path
import sys

from offline_tisiphone_replay import live_actions, load_policy, point, fury, info

from agent.env.actions import ATTACK, BUTTONS, DASH, IDLE, MOVEMENTS
from agent.env.lightning import visible_lightning
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy, UnstickPolicy


RUNS = {
    "live071b": "20261207T041858Z-heuristic-live071",
    "live072": "20261212T035134Z-heuristic-live072",
    "live073": "20261212T110828Z-heuristic-live073",
    "074": "20261213T085731Z-heuristic-live074",
}
BUILD = "AlectoRageBuild_Start"
SAW = "AlectoWhipShotCharge"
LUNGE = "Fury2LungeCharge"
WHIP = "Fury2BeamCharge"
MARGIN = 45


def project(point, action):
    move, button, _ = action
    if not move:
        return point
    dx, dy = combat_direction(move - 1)
    stride = 300 if button == DASH else 54
    return point[0] + dx * stride, point[1] + dy * stride


def lateral(position, boss):
    dx, dy = position[0] - boss["x"], position[1] - boss["y"]
    bearing = math.degrees(math.atan2(-dy, dx))
    off = (bearing - boss["angle"] + 18) % 36 - 18
    return math.hypot(dx, dy) * abs(math.sin(math.radians(off)))


def wrapped(policy):
    """Record the baseline's preferred-action veto for the hold audit."""
    evade = policy._evade_ranged
    veto = []

    def record(*args, **kwargs):
        result = evade(*args, **kwargs)
        if len(args) == 9 and not kwargs.get("reflex") and not kwargs.get("retry_failed"):
            preferred = args[-1]
            if result and result[:2] == (0, IDLE):
                veto.append(preferred)
        return result

    policy._evade_ranged = record
    return veto


def replay(actions, old_class, trace, label):
    old = UnstickPolicy(old_class())
    new = UnstickPolicy(HeuristicPolicy())
    veto = wrapped(old.base)
    totals = Counter()
    decisions = {"main": [], "fix": []}
    previous = None
    release_pose = None
    anchor = None
    for row, _ in actions:
        obs = dict(row["d"]["obs"])
        obs.pop("groundWarnings", None)
        lightning = visible_lightning(info(row).get("groundWarnings"), obs["hero"])
        if lightning:
            obs["groundWarnings"] = lightning
        if previous is not None:
            obs["elapsed_frames"] = row["f"] - previous
        previous = row["f"]
        boss = fury(row, "Harpy2")
        pose = ((boss or {}).get("windup") or {}).get("name")
        if pose == BUILD:
            anchor = boss
        if pose in (SAW, LUNGE, WHIP):
            release_pose = pose
        veto.clear()
        before, after = (tuple(map(int, policy.act(obs))) for policy in (old, new))
        base = old.base
        held = base._game_now < base._alecto_rage_until
        if not held:
            anchor = None
        totals["decisions"] += 1
        totals["changed"] += before != after
        totals["hold decisions"] += held
        totals["changed during hold"] += held and before != after
        pos = point(obs["hero"])
        zones = list(("lightning", zone) for zone in base._lightning_zones)
        if release_pose and base._alecto_release:
            zones.append((release_pose, base._alecto_release[0]))
        if held and boss and math.dist(pos, point(boss)) >= 235 and before[:2] == (0, IDLE):
            for move, button, _ in veto:
                if move or button:
                    totals[f"main outside 235: preferred {BUTTONS[button] or MOVEMENTS[move]} vetoed to idle"] += 1
        for name, action in zip(decisions, (before, after)):
            decisions[name].append(action)
            move, button, aim = action
            end = project(pos, action)
            totals[f"{name} attack {'hold' if held else 'outside'}"] += button == ATTACK
            if not held:
                continue
            totals[f"{name} stand still"] += not move
            totals[f"{name} idle"] += not move and button == IDLE
            gap = lateral(pos, anchor) if anchor and anchor.get("angle") is not None else None
            end_gap = None if gap is None else lateral(end, anchor)
            if gap is not None and boss and math.dist(pos, point(boss)) >= 235:
                totals[f"{name} outside 235 standing on spoke"] += not move and gap < MARGIN
                totals[f"{name} outside 235 reaching gap"] += gap < MARGIN <= end_gap
                totals[f"{name} outside 235 leaving gap"] += end_gap < MARGIN <= gap
                totals[f"{name} outside 235 approaching gap"] += gap < MARGIN and end_gap > gap + 1e-9
            for kind, zone in zones:
                totals[f"{name} {kind} hold opportunities"] += 1
                totals[f"{name} {kind} hold endpoint exposure"] += zone.clearance(end, end) < 1
                totals[f"{name} {kind} hold step exposure"] += zone.clearance(pos, end) < 1
            trace.write(json.dumps({
                "fight": label, "frame": row["f"], "policy": name, "heading": MOVEMENTS[move],
                "button": BUTTONS[button], "aim_sector": aim, "endpoint": end, "start_gap": gap,
                "end_gap": end_gap, "ends_in_gap": None if gap is None else end_gap >= MARGIN,
            }) + "\n")
    return totals, decisions


def volleys(frames, actions, decisions):
    totals = Counter()
    starts = []
    previous_pose = None
    for row in frames:
        boss = fury(row, "Harpy2")
        windup = (boss or {}).get("windup") or {}
        pose = windup.get("name")
        if pose == BUILD and previous_pose != BUILD:
            starts.append(row["t"] - (windup.get("ago") or 0))
        previous_pose = pose
    for start in starts:
        for index in range(5):
            fire = start + 0.75 * index
            fire_row = min(frames, key=lambda row: abs(row["t"] - fire))
            boss = fury(fire_row, "Harpy2")
            if not boss or boss.get("angle") is None:
                continue
            hero_pos = point(fire_row["d"]["obs"]["hero"])
            flight = max(0, math.dist(hero_pos, point(boss)) - 20) / 800
            arrival = fire + flight
            nearest = min(frames, key=lambda row: abs(row["t"] - arrival))
            recorded = point(nearest["d"]["obs"]["hero"])
            totals["volleys"] += 1
            totals["recorded arrival within 45"] += lateral(recorded, boss) < MARGIN
            first = min(range(len(actions)), key=lambda j: abs(actions[j][0]["t"] - fire))
            for name, policy_actions in decisions.items():
                pos = point(actions[first][0]["d"]["obs"]["hero"])
                for offset in range(first, len(actions)):
                    if actions[offset][0]["t"] > arrival:
                        break
                    pos = project(pos, policy_actions[offset])
                totals[f"{name} projected arrival within 45"] += lateral(pos, boss) < MARGIN
    return totals


def main(baseline, checkout, extracts, trace_path):
    old_class = load_policy(baseline, "agent.policy.before_rage_spokes")
    load = planner.load
    planner.load = lambda room: load(room, checkout / "runtime" / "geometry")
    overall = Counter()
    with trace_path.open("w") as trace:
        for path in sorted(extracts.glob("b02_*.jsonl")):
            run = RUNS.get(path.stem.split("_")[1])
            if run is None:
                continue
            with path.open() as stream:
                frames = [json.loads(line) for line in stream]
            actions = live_actions([checkout / "runs" / run / "inputs.jsonl"], frames)
            if not actions:
                raise ValueError(f"No matched actions for {path.name}")
            totals, decisions = replay(actions, old_class, trace, path.stem)
            totals.update(volleys(frames, actions, decisions))
            overall.update(totals)
            print(path.stem, dict(sorted(totals.items())), flush=True)
    for key, value in sorted(overall.items()):
        print(f"{key}: {value}")


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    main(*map(Path, sys.argv[1:]))
