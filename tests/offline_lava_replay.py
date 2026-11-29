"""Project single decisions from recorded Asphodel poses. Run with PYTHONPATH=.

Export the parent source with git archive and pass its directory as --parent.
Each version chooses combat actions with its own modules and maps.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import subprocess
import sys

from agent.env.actions import DASH, aim_sector
from agent.macro.driver import guard_step
from agent.policy.heuristic import HeuristicPolicy


ROOMS = {"B_Intro", "B_Combat01", "B_Combat05"}
STEP = 0.099  # sample period in recorded wall seconds
ROOM_MARKERS = tuple(f'"{room}"'.encode() for room in ROOMS)


def samples(path):
    with path.open("rb") as stream:
        for line in stream:
            if not any(marker in line for marker in ROOM_MARKERS):
                continue
            row = json.loads(line)
            if row["k"] != "obs":
                continue
            obs = row["d"]["obs"]
            hero = obs.get("hero") or {}
            if (obs.get("room", {}).get("name") in ROOMS and not hero.get("dead")
                    and not obs.get("screens") and "x" in hero and "y" in hero):
                yield row["t"], row["f"], obs


def combat_actions(path):
    policy = None
    previous = None
    next_time = 0.0
    for now, frame, obs in samples(path):
        room = obs["room"]
        if not room.get("combat"):
            policy = None
            continue
        visit = room["name"], room.get("depth")
        if policy is None or visit != previous:
            policy = HeuristicPolicy(infer_stalls=False)
            next_time = now
        previous = visit
        if now >= next_time:
            yield (now, frame), list(map(int, policy.act(obs)[:2]))
            next_time = now + STEP


def exposed(view, start, move, dash):
    wet = bool(view.intervals(start, start))
    reach = 300 if dash else (27 if wet else 54)
    end = view.end(start, move, reach) if move else start
    # For a dry start, score even crossing a narrow tile and landing dry.
    # For a wet start, score remaining on lava or entering a second patch.
    intervals = view.intervals(start, end)
    return (bool(intervals) if not wet else
            bool(view.intervals(end, end)) or len(intervals) > 1)


def project(path, parent):
    from agent.env.navigation import CombatApproach, LavaView
    # Run the parent from its own checkout so planner and navigation changes
    # cannot leak into the baseline. Import this script via its absolute path.
    result = subprocess.run([sys.executable, str(Path(__file__).resolve()), str(path), "--actions"],
                            cwd=parent, env={"PYTHONPATH": str(parent)}, check=True, capture_output=True, text=True)
    baseline = {tuple(key): action for key, action in json.loads(result.stdout)}
    candidate = dict(combat_actions(path))
    terrain = CombatApproach()
    counts = Counter()
    previous = None
    next_time = 0.0
    for now, frame, obs in samples(path):
        room = obs["room"]["name"]
        _, grid, (aligned, mirror) = terrain.terrain_view(obs)
        if not aligned:
            counts[room, "unaligned frames"] += 1
            continue
        view = LavaView(obs, grid, mirror)
        hero = obs["hero"]
        here = hero["x"], hero["y"]
        key = now, frame
        if key in candidate:
            counts[room, "combat decisions"] += 1
            for name, (move, button) in (("parent", baseline[key]), ("patched", candidate[key])):
                counts[room, f"combat {name} exposed"] += exposed(view, here, move, button == DASH)
        if not obs["room"].get("combat"):
            if previous and previous[0] == room and now >= next_time and now - previous[1] <= 0.25:
                _, _, start, previous_view = previous
                dx, dy = here[0] - start[0], here[1] - start[1]
                if math.hypot(dx, dy) >= 3:
                    move = aim_sector(math.atan2(-dy, dx)) + 1
                    guarded = previous_view.walk_move(start, move, guard_step(1))
                    counts[room, "macro heading proxies"] += 1
                    counts[room, "macro parent exposed"] += exposed(previous_view, start, move, False)
                    counts[room, "macro patched exposed"] += exposed(previous_view, start, guarded, False)
                next_time = now + STEP
            previous = room, now, here, view
        else:
            previous = None
    for room in sorted(ROOMS):
        print(room, {metric: value for (name, metric), value in counts.items() if name == room})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--parent", type=Path)
    parser.add_argument("--actions", action="store_true")
    args = parser.parse_args()
    if args.actions:
        print(json.dumps(list(combat_actions(args.log))))
    elif args.parent:
        project(args.log.resolve(), args.parent.resolve())
    else:
        parser.error("--parent is required")
