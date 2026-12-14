"""Compare camera filter actions on streamed live075 observations.

Usage: python tests/offline_camera_replay.py CHECKOUT EXTRACT [--extract]
Use the main checkout for the logs and room geometry. The extract is local
analysis data. As in the Fury replays, action timestamps identify decision
samples. Replay is open loop and does not simulate applied actions.
"""

import argparse
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import datetime
import json
from pathlib import Path
import re

from agent.bridge.game import BridgeMessage
from agent.env.combat import CombatConfig, _Snapshot, _policy_view
from agent.env.lightning import visible_lightning
from agent.macro import planner
from agent.policy import HeuristicPolicy, UnstickPolicy

OBS_PREFIX = re.compile(rb'^\{"t": ([\d.]+), "k": "obs", "f": (\d+),')
BOSS = re.compile(r"[A-Z]_(?:MiniBoss|Boss)\d+")


def extract(checkout, destination):
    """Match the bridge frame and wall time, including after frame resets."""
    actions = defaultdict(list)
    logs = set()
    for run in sorted(checkout.glob("runs/*-heuristic-live075*")):
        logs.add(Path(json.loads((run / "meta.json").read_text())["bridge_log"]))
        with (run / "inputs.jsonl").open() as source:
            for line in source:
                action = json.loads(line)
                if action["event"] == "action" and action.get("frame") is not None:
                    when = datetime.fromisoformat(action["time"]).timestamp()
                    actions[action["frame"]].append((when, run.name))
    for times in actions.values():
        times.sort()
    if len(logs) != 1:
        raise ValueError("Expected live075's shared bridge log")
    count = 0
    with logs.pop().open("rb") as source, destination.open("w") as output:
        for line in source:
            match = OBS_PREFIX.match(line)
            if not match:
                continue
            timestamp, frame = float(match[1]), int(match[2])
            if frame not in actions:
                continue
            times = actions[frame]
            index = bisect_left(times, (timestamp - 1, ""))
            if index == len(times) or times[index][0] >= timestamp + 1:
                continue
            row = json.loads(line)
            obs = row["d"]["obs"]
            if not obs.get("hero") or not obs.get("room", {}).get("name"):
                continue
            warnings = (row["d"].get("info") or {}).get("groundWarnings")
            output.write(json.dumps([times[index][1], timestamp, frame, obs, warnings]) + "\n")
            count += 1
    print(f"Extracted {count} samples from {sum(map(len, actions.values()))} recorded action rows")


def legacy_view(obs, warnings, previous, frame):
    """The pre-filter policy view, as in offline_alecto_rage_replay."""
    view = dict(obs)
    view.pop("groundWarnings", None)
    lightning = visible_lightning(warnings, obs["hero"])
    if lightning:
        view["groundWarnings"] = lightning
    if previous is not None:
        view["elapsed_frames"] = max(0, frame - previous.frame)
    return view


def replay(checkout, source):
    load = planner.load
    planner.load = lambda room: load(room, checkout / "runtime" / "geometry")
    flag_off = CombatConfig().filter_offscreen_enemies
    flag_on = CombatConfig(filter_offscreen_enemies=True).filter_offscreen_enemies
    totals = defaultdict(Counter)
    previous = key = None
    with source.open() as stream:
        for line in stream:
            run, when, frame, obs, warnings = json.loads(line)
            room = obs["room"]
            name = room["name"]
            visit = run, name, room.get("depth")
            if visit != key or (previous and frame <= previous.frame):
                policies = [UnstickPolicy(HeuristicPolicy(infer_stalls=False)) for _ in range(3)]
                previous, key = None, visit
            message = BridgeMessage("obs", frame, {"obs": obs, "info": {"groundWarnings": warnings}}, when)
            snapshot = _Snapshot(frame, obs, message)
            views = (legacy_view(obs, warnings, previous, frame),
                     _policy_view(snapshot, previous, filter_offscreen_enemies=flag_off),
                     _policy_view(snapshot, previous, filter_offscreen_enemies=flag_on))
            if views[0] != views[1]:
                raise ValueError(f"Flag off altered the observation at {run} frame {frame}")
            baseline, off, on = [tuple(policy.act(view)) for policy, view in zip(policies, views)]
            kind = "boss/Fury" if BOSS.fullmatch(name) else "combat" if "_Combat" in name else "other"
            counts = totals[kind]
            dropped = len(views[0].get("enemies", ())) - len(views[2].get("enemies", ()))
            counts.update(decisions=1, enemy_rows=len(views[0].get("enemies", ())),
                          dropped=dropped, decisions_with_drops=int(dropped > 0),
                          off_changed=int(off != baseline), on_changed=int(on != baseline))
            previous = snapshot
    for kind, counts in sorted(totals.items()):
        print(kind, dict(counts), "rows dropped/decision", counts["dropped"] / counts["decisions"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--extract", action="store_true")
    args = parser.parse_args()
    (extract if args.extract else replay)(args.checkout, args.destination)


if __name__ == "__main__":
    main()
