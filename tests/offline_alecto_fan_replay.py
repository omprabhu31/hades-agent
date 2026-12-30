"""Replay live084-089 with main's heuristic and the current one (handoff 147).

Usage: offline_alecto_fan_replay.py MAIN_HEURISTIC MAIN_CHECKOUT [LOG_DIR] [--control]

LOG_DIR holds the bridge logs (default MAIN_CHECKOUT/runtime/logs). A
directory of pre-filtered extracts with the same file names works for the
Fury rooms, which is much faster. --control also replays up to CONTROL
decisions of every other room visit in the full logs, each visit from a
fresh policy pair, to show that nothing outside A_Boss02 changes.

Open loop, as in offline_alecto_rage_replay.py: both policies see the
recorded obs (bridge obs and elapsed frames only) at every decision matched
to a recorded input, and the hero never moves by the replayed actions. Runs
with stall inference off (the fairer measure, see handoff 100) and on.

Per Fury room: decisions changed, attack presses, and the longest stretch
of consecutive decisions without an attack press (also in seconds of bridge
time), per policy.

Scoring only, from the info ledger: Alecto's enraged lunge fans. Each
recorded HarpyLungeAlecto launch followed by HarpyBeamAlecto launches along
its line within 0.4 s is an enraged lunge. Its bolts are rebuilt from the
ledger's volley points and times (five headings 30 degrees apart about her
facing, all from one point BARREL units ahead of her, 800 units/s). A decision is exposed when the hero's projected step
(54 units walking, 300 dashing, none otherwise; one 0.1 s decision) ends
within MARGIN of a bolt's path over that decision. Also counted: ledger
HarpyLungeRageBeamAlecto hits with a changed decision in the second before.
"""
from collections import Counter
import json
import math
from pathlib import Path
import re
import sys

from offline_tisiphone_replay import fury, info, load_policy

from agent.env.actions import ATTACK, DASH
from agent.env.lightning import visible_lightning
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy, UnstickPolicy

RUNS = ("live084", "live085b", "live086", "live087", "live088", "live089")
FURY_ROOMS = {"A_Boss01": "Harpy", "A_Boss02": "Harpy2", "A_Boss03": "Harpy3"}
CONTROL = 150
MARGIN = 45.0
BOLT_SPEED = 800.0
BOLT_RANGE = 2000.0
BARREL = 125.0  # ahead of her along her facing, one point for all five, as fitted (handoff 350)
FAN = tuple(math.radians(30 * spoke) for spoke in (-2, -1, 0, 1, 2))
DECISION = 0.1
ROOM = re.compile(rb'"room": \{[^{}]*"name": "([^"]+)"')  # not the camera's nameless room


def inputs(checkout, run):
    folder = next((checkout / "runs").glob(f"*-heuristic-{run}"))
    actions = {}
    with (folder / "inputs.jsonl").open() as log:
        for line in log:
            if '"action"' in line:
                row = json.loads(line)
                if row.get("event") == "action":
                    actions.setdefault(row["frame"], row)
    return actions


def visits(path, rooms=None, limit=None):
    """Yield (room, frames) per room visit. With rooms, only those rooms."""
    frames, room = [], None
    with path.open("rb") as log:
        for line in log:
            match = ROOM.search(line)
            if match is None:
                continue
            name = match.group(1).decode()
            if rooms is not None and name not in rooms:
                continue
            if limit is not None and name == room and len(frames) >= limit:
                continue
            row = json.loads(line)
            if row["k"] != "obs":
                continue
            if frames and (name != room or row["t"] - frames[-1]["t"] > 10 or row["f"] < frames[-1]["f"]):
                yield room, frames
                frames = []
            room = name
            frames.append(row)
    if frames:
        yield room, frames


def matched(frames, actions):
    from datetime import datetime
    pairs = []
    for row in frames:
        action = actions.get(row["f"])
        if action and abs(datetime.fromisoformat(action["time"]).timestamp() - row["t"]) < 1:
            pairs.append(row)
    return pairs


def observations(rows):
    previous = None
    for row in rows:
        obs = dict(row["d"]["obs"])
        obs.pop("groundWarnings", None)
        lightning = visible_lightning(info(row).get("groundWarnings"), obs["hero"])
        if lightning:
            obs["groundWarnings"] = lightning
        if previous is not None:
            obs["elapsed_frames"] = row["f"] - previous
        previous = row["f"]
        yield obs


def replay(policy_class, observed, stalls):
    policy = UnstickPolicy(policy_class(infer_stalls=stalls))
    return [tuple(map(int, policy.act(obs))) for obs in observed]


def project(position, action):
    move, button, _ = action
    if not move:
        return position
    dx, dy = combat_direction(move - 1)
    stride = 300 if button == DASH else 54
    return position[0] + dx * stride, position[1] + dy * stride


def fans(frames):
    """Enraged lunge bolts from the ledger: (fired, x, y, ux, uy)."""
    launches, beams = {}, {}
    for row in frames:
        for shot in info(row).get("shots") or ():
            key = (shot["name"], shot["x"], shot["y"], shot["angle"])
            fired = row["t"] - (shot.get("age") or 0.0)
            store = launches if shot["name"] == "HarpyLungeAlecto" else beams if shot["name"] == "HarpyBeamAlecto" else None
            if store is not None and key not in store:
                store[key] = fired
    bolts = []
    starts = sorted((fired, key) for key, fired in launches.items())
    kept = []
    for fired, key in starts:
        if not kept or fired - kept[-1][0] > 0.5:  # repeated ledger rows of one lunge
            kept.append((fired, key))
    for fired, (_, x, y, angle) in kept:
        axis = math.radians(angle)
        ux, uy = math.cos(axis), -math.sin(axis)
        volleys = {}
        for (_, bx, by, bangle), bfired in beams.items():
            along = (bx - x) * ux + (by - y) * uy
            across = abs((bx - x) * uy - (by - y) * ux)
            if bangle == angle and -1 <= bfired - fired <= 0.4 and across < 20:
                volleys.setdefault(round(along / 100), (bfired, bx, by))
        for bfired, bx, by in volleys.values():
            for turn in FAN:
                ux_, uy_ = math.cos(axis + turn), -math.sin(axis + turn)
                bolts.append((bfired, bx + ux * BARREL, by + uy * BARREL, ux_, uy_))
    return bolts


def exposed(position, now, bolts):
    for fired, x, y, ux, uy in bolts:
        lo, hi = BOLT_SPEED * (now - fired), BOLT_SPEED * (now + DECISION - fired)
        if hi < 0 or lo > BOLT_RANGE:
            continue
        hi = min(hi, BOLT_RANGE)  # the bolt ends at its range
        dx, dy = position[0] - x, position[1] - y
        along = dx * ux + dy * uy
        if lo - MARGIN <= along <= hi + MARGIN and abs(dx * uy - dy * ux) < MARGIN:
            return True
    return False


def longest_gap(rows, actions):
    best = run = 0
    best_seconds = 0.0
    start = None
    for row, action in zip(rows, actions):
        if action[1] == ATTACK:
            run, start = 0, None
            continue
        run += 1
        start = row["t"] if start is None else start
        best = max(best, run)
        best_seconds = max(best_seconds, row["t"] - start)
    return best, best_seconds


def fury_room(totals, label, room, rows, results):
    main, fix = results["main"], results["fix"]
    changed = [a != b for a, b in zip(main, fix, strict=True)]
    totals[f"{room} decisions"] += len(rows)
    totals[f"{room} changed"] += sum(changed)
    for name, actions in results.items():
        totals[f"{room} {name} attacks"] += sum(action[1] == ATTACK for action in actions)
        gap, seconds = longest_gap(rows, actions)
        totals[f"{room} {name} longest no-attack decisions"] = max(totals[f"{room} {name} longest no-attack decisions"], gap)
        print(f"  {label} {room} {name}: attacks {sum(a[1] == ATTACK for a in actions)}, "
              f"longest no-attack {gap} decisions / {seconds:.1f} s")
    if room != "A_Boss02":
        return
    bolts = fans(rows)
    low = [((fury(row, "Harpy2") or {}).get("hpFrac") or 1.0) <= 0.25 for row in rows]
    totals["A_Boss02 changed at hpFrac <= 0.25"] += sum(c and lo for c, lo in zip(changed, low))
    totals["A_Boss02 changed above 0.25"] += sum(c and not lo for c, lo in zip(changed, low))
    totals["A_Boss02 rebuilt fan bolts"] += len(bolts)
    for name, actions in (("recorded", None), *results.items()):
        count = 0
        for index, row in enumerate(rows):
            position = row["d"]["obs"]["hero"]["x"], row["d"]["obs"]["hero"]["y"]
            if actions is not None:
                position = project(position, actions[index])
            count += exposed(position, row["t"], bolts)
        totals[f"A_Boss02 {name} fan-exposed decisions"] += count
    seen = set()
    for row in rows:
        for hit in info(row).get("heroDamage") or ():
            key = (hit.get("t"), hit.get("weapon"), hit.get("hpAfter"))
            if hit.get("weapon") != "HarpyLungeRageBeamAlecto" or key in seen:
                continue
            seen.add(key)
            totals["A_Boss02 rage lunge beam hits"] += 1
            before = [i for i, r in enumerate(rows) if 0 <= row["t"] - r["t"] <= 1.0]
            if any(changed[i] for i in before):
                totals["A_Boss02 rage lunge beam hits with a changed decision in the second before"] += 1


def main(argv):
    control = "--control" in argv
    args = [Path(arg) for arg in argv if arg != "--control"]
    main_path, checkout = args[0], args[1]
    logs = args[2] if len(args) > 2 else checkout / "runtime" / "logs"
    policies = {"main": load_policy(main_path, "agent.policy.before_147"), "fix": HeuristicPolicy}
    load = planner.load
    planner.load = lambda room: load(room, checkout / "runtime" / "geometry")
    for stalls in (False, True):
        totals = Counter()
        print(f"stall inference {'on' if stalls else 'off'}")
        for run in RUNS:
            path = logs / f"{run}.jsonl"
            if not path.exists():
                print("skipped, no such log (packed as .zst?):", path.name)
                continue
            actions = inputs(checkout, run)
            rooms = None if control else set(FURY_ROOMS)
            for room, frames in visits(path, rooms, CONTROL * 3 if control else None):
                fury_visit = room in FURY_ROOMS
                if control and fury_visit:
                    continue
                rows = matched(frames, actions)
                if not rows:
                    continue
                if not fury_visit:
                    rows = rows[:CONTROL]
                observed = list(observations(rows))
                results = {name: replay(policy, observed, stalls) for name, policy in policies.items()}
                if fury_visit:
                    fury_room(totals, run, room, rows, results)
                else:
                    totals["control decisions"] += len(rows)
                    totals["control changed"] += sum(a != b for a, b in zip(results["main"], results["fix"]))
                    totals["control visits"] += 1
        for key, value in sorted(totals.items()):
            print(f"{key}: {value}")
        if control:
            break  # the control is identical code outside A_Boss02; one pass is enough


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1:])
