"""Replay the session 070 Tisiphone fights and the Fury rooms around them.

Pass the pre-change heuristic source and the main checkout directory. Only
bridge obs and elapsed frame differences reach the policies. The hit ledger
(info.heroDamage) only labels the 1 s windows downstream of the policy.

For each recorded hit in A_Boss03 it counts the decisions in the previous
second where the new policy moves away from Tisiphone or holds fire while
the old one attacked or did not move away. For A_Boss01 and A_Boss02 it
counts decisions where the two policies differ at all (expected: none).
For the lunge side beams it also reports whether each step in the 1 s before
a hit ends shallower in the strip the beam walls sweep, rebuilt from her
visible lunge pose, than the old policy's step.
"""
from collections import Counter, defaultdict
from datetime import datetime
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.env.actions import ATTACK, DASH, SPECIAL
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy, UnstickPolicy
from offline_ranged_replay import load_policy


# (log, runs that wrote to it, Tisiphone episodes to keep)
LOGS = (
    ("live070b", ("20261206T140111Z-heuristic-live070b",)),
    ("live070c", ("20261206T154054Z-heuristic-live070c", "20261206T154755Z-heuristic-live070d")),
)
FURIES = {"A_Boss01": "Harpy", "A_Boss02": "Harpy2", "A_Boss03": "Harpy3"}
WINDOW_FRAMES = 20  # 1 s at the 0.050 s per bridge frame measured in handoff 084
STRIDES = {"walk": 54, "dash": 300}
SIDE_BEAM_SPAN, SIDE_BEAM_MARGIN = 707.0, 55.0  # as in agent/policy/heuristic.py


def point(unit):
    return unit["x"], unit["y"]


def fury(row, name):
    return next((enemy for enemy in row["d"]["obs"].get("enemies", ()) if enemy.get("name") == name), None)


def info(row):
    ledger = row["d"].get("info")
    return ledger if isinstance(ledger, dict) else {}


def fights(path, room):
    frames = []
    needle = f'"{room}"'.encode()
    with path.open("rb") as log:
        for line in log:
            if needle not in line:
                continue
            row = json.loads(line)
            if row["k"] != "obs" or row["d"]["obs"].get("room", {}).get("name") != room:
                continue
            if frames and (row["t"] - frames[-1]["t"] > 10 or row["f"] < frames[-1]["f"]):
                yield frames
                frames = []
            frames.append(row)
    if frames:
        yield frames


def trim(frames):
    death = next((i for i, row in enumerate(frames) if row["d"]["obs"]["hero"].get("dead")), None)
    return frames if death is None else frames[:death + 1]


def live_actions(paths, frames):
    indexed = {row["f"]: row for row in frames}
    pairs = []
    for path in paths:
        with path.open() as log:
            for line in log:
                if '"action"' not in line:
                    continue
                action = json.loads(line)
                row = indexed.get(action.get("frame"))
                if row and action.get("event") == "action":
                    if abs(datetime.fromisoformat(action["time"]).timestamp() - row["t"]) < 1:
                        pairs.append((row, action))
    pairs.sort(key=lambda pair: pair[0]["f"])
    return pairs


def hit_frames(frames):
    seen = Counter()
    hits = []
    for row in frames:
        occurrence = Counter()
        for hit in info(row).get("heroDamage", ()):
            key = tuple(sorted(hit.items()))
            occurrence[key] += 1
            if occurrence[key] <= seen[key]:
                continue
            seen[key] = occurrence[key]
            hits.append((row["f"], hit["weapon"]))
    return hits


def replay(policy_class, actions):
    policy = UnstickPolicy(policy_class())
    decisions = {}
    previous = None
    for row, _ in actions:
        obs = dict(row["d"]["obs"])
        if previous is not None:
            obs["elapsed_frames"] = row["f"] - previous
        previous = row["f"]
        decisions[row["f"]] = tuple(map(int, policy.act(obs)))
    return decisions


def moves_away(row, decision, name):
    boss = fury(row, name)
    move, button, _ = decision
    if boss is None or not move:
        return False
    hero = point(row["d"]["obs"]["hero"])
    dx, dy = combat_direction(move - 1)
    stride = STRIDES["dash" if button == DASH else "walk"]
    return math.dist((hero[0] + dx * stride, hero[1] + dy * stride), point(boss)) > math.dist(hero, point(boss))


def attacks(decision):
    return decision[1] in (ATTACK, SPECIAL)


def strip_depth(lunge, row, decision):
    """How far the step's end lies inside the strip the side-beam walls sweep
    (handoff 086), from her visible lunge pose: positive inside, in units."""
    (x, y), axis = lunge
    hero = point(row["d"]["obs"]["hero"])
    move, button, _ = decision
    if move:
        dx, dy = combat_direction(move - 1)
        stride = STRIDES["dash" if button == DASH else "walk"]
        hero = hero[0] + dx * stride, hero[1] + dy * stride
    along = (hero[0] - x) * math.cos(axis) - (hero[1] - y) * math.sin(axis)
    return min(along + SIDE_BEAM_MARGIN, SIDE_BEAM_SPAN + SIDE_BEAM_MARGIN - along)


def side_beams(rows, hits, old, new):
    """Side-beam windows: decisions whose step ends shallower in the strip
    (nearer an exit, or out of it) than the old policy's."""
    lunges, lunge = {}, None
    for f in sorted(rows):
        boss = fury(rows[f], "Harpy3")
        if boss and (boss.get("windup") or {}).get("name") == "Fury3LungeCharge":
            lunge = point(boss), math.radians(boss["angle"])
        lunges[f] = lunge
    total = shallower = deeper = outside_old = outside_new = 0
    for hit, weapon in hits:
        if weapon != "HarpyLungeSurgeBeam":
            continue
        for f in (f for f in rows if hit - WINDOW_FRAMES <= f < hit and lunges[f]):
            before = strip_depth(lunges[f], rows[f], old[f])
            after = strip_depth(lunges[f], rows[f], new[f])
            total += 1
            shallower += after < before - 1e-6
            deeper += after > before + 1e-6
            outside_old += before <= 0
            outside_new += after <= 0
    print(f"  side-beam windows: {total} decisions; step ends shallower in the strip {shallower}, "
          f"deeper {deeper}; ends outside it: old {outside_old}, new {outside_new}")


def tisiphone(label, frames, actions, old, new):
    rows = {row["f"]: row for row, _ in actions}
    hits = hit_frames(frames)
    window = set()
    per_weapon = defaultdict(lambda: Counter())
    for hit, weapon in hits:
        decided = [f for f in rows if hit - WINDOW_FRAMES <= f < hit]
        for f in decided:
            before, after = old[f], new[f]
            better = (attacks(before) and not attacks(after)) or (
                moves_away(rows[f], after, "Harpy3") and not moves_away(rows[f], before, "Harpy3"))
            per_weapon[weapon]["decisions"] += 1
            per_weapon[weapon]["differ"] += better
            if f not in window:
                window.add(f)
        per_weapon[weapon]["hits"] += 1
    unique = sorted(window)
    differ = sum(1 for f in unique if (attacks(old[f]) and not attacks(new[f])) or (
        moves_away(rows[f], new[f], "Harpy3") and not moves_away(rows[f], old[f], "Harpy3")))
    print(f"{label} A_Boss03: {len(frames)} frames, {len(actions)} decisions, {len(hits)} hits")
    print(f"  decisions in the 1 s before a hit: {len(unique)}; move away or hold fire instead: {differ}")
    print(f"  old attacks there: {sum(attacks(old[f]) for f in unique)}, new: {sum(attacks(new[f]) for f in unique)}")
    for weapon, counts in sorted(per_weapon.items()):
        print(f"    {weapon}: hits {counts['hits']}, window decisions {counts['decisions']}, "
              f"changed {counts['differ']}")
    side_beams(rows, hits, old, new)
    print(f"  whole fight: old attacks {sum(map(attacks, old.values()))}, new {sum(map(attacks, new.values()))}, "
          f"decisions that differ {sum(old[f] != new[f] for f in old)}")


def main(baseline, checkout):
    old_policy = load_policy(baseline, "agent.policy.before_tisiphone")
    runtime = checkout / "runtime"
    load = planner.load
    planner.load = lambda room: load(room, runtime / "geometry")
    for log, runs in LOGS:
        path = runtime / "logs" / f"{log}.jsonl"
        inputs = [checkout / "runs" / run / "inputs.jsonl" for run in runs]
        for room, name in FURIES.items():
            for index, frames in enumerate(fights(path, room)):
                frames = trim(frames)
                actions = live_actions(inputs, frames)
                if not actions:
                    print(f"{log} {room} fight {index}: no matched decisions")
                    continue
                old = replay(old_policy, actions)
                new = replay(HeuristicPolicy, actions)
                if room == "A_Boss03":
                    tisiphone(f"{log} fight {index}", frames, actions, old, new)
                else:
                    differ = sum(old[f] != new[f] for f in old)
                    print(f"{log} {room} fight {index}: {len(actions)} decisions, differ {differ}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(f"Usage: {sys.argv[0]} BASELINE_HEURISTIC.py MAIN_CHECKOUT")
    main(Path(sys.argv[1]), Path(sys.argv[2]))
