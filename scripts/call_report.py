#!/usr/bin/env python3
"""Report Calls from run directories, inputs.jsonl files or bridge JSONL logs.

A run's meta.json identifies its companion bridge log. Each Call is one JSON
row. Boss bar changes include all damage during the observed window.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.env.lightning import cue_box, in_box
from agent.env.observations import nearest_units, unit_position, visible_hud
from scripts.live_scorecard import runs_for
from scripts.sword_combat_metrics import observations

# Bound a Greater Call, including the presentation and time for its gauge to settle.
MAX_WINDOW_S = 20
NEAR_RANGE = 600


def presses(path):
    previous = False
    with path.open() as stream:
        for line in stream:
            if not line.endswith("\n"):
                break
            row = json.loads(line)
            if row.get("event") not in ("action", "resync_action", "pulse_release", "resync", "refocus"):
                continue
            held = "call" in row.get("buttons", ())
            if held and not previous:
                yield row["frame"], datetime.fromisoformat(row["time"]).timestamp()
            previous = held


def gauge(obs):
    hud = visible_hud(obs)
    pips = hud.get("callPips")
    return None if pips is None else pips + (hud.get("callPipPartial") or 0)


def room_key(obs):
    room = obs.get("room") or {}
    return room.get("name"), room.get("depth")


def start_call(row):
    obs = row["d"]["obs"]
    hero = obs.get("hero") or {}
    hud = visible_hud(obs)
    box = cue_box(hero, obs.get("view"))
    near = [{"id": foe.get("id"), "name": foe.get("name"), "distance": round(distance), "elite": bool(foe.get("elite"))}
            for distance, _, _, foe in nearest_units(hero, obs.get("enemies") or ())
            if distance <= NEAR_RANGE and in_box(box, unit_position(foe))]
    return {"frame": row["f"], "room": room_key(obs), "foes_within_600": near,
            "boon": next((trait.get("name") for trait in hud.get("traits") or ()
                          if trait.get("slot") == "Shout"), None),
            "gauge": [[row["f"], gauge(obs)]], "boss_bars": {}}


def record_bars(report, row, *, start=False):
    for enemy in row["d"]["obs"].get("enemies") or ():
        hp = enemy.get("hpFrac")
        if not enemy.get("boss") or hp is None or enemy.get("id") is None:
            continue
        bars = report["boss_bars"]
        if start:
            bars[enemy["id"]] = {"name": enemy.get("name"), "before": hp}
        if enemy["id"] in bars:
            bar = bars[enemy["id"]]
            bar.update(last=hp, last_frame=row["f"], fraction_lost=round(bar["before"] - hp, 2))


def call_windows(path, requested):
    """Join each actual key-down to the bridge snapshot used to send it."""
    upcoming = next(requested, None)
    report, lowest, deadline = None, float("inf"), 0.0
    for row in observations(path):
        if row is None:
            if report is not None:
                yield report
                report = None
            continue
        obs = row["d"]["obs"]
        # The input logger timestamps a press just after the bridge snapshot.
        # Wall time disambiguates frame numbering across bridge restarts.
        while upcoming is not None and row["t"] > upcoming[1] + 1:
            if report is None or report["frame"] != upcoming[0]:
                yield {"frame": upcoming[0], "status": "missing press observation"}
            upcoming = next(requested, None)
        if report is not None:
            value = gauge(obs)
            samples = report["gauge"]
            before = samples[0][1]
            if (room_key(obs) != report["room"] or not (obs.get("room") or {}).get("combat")
                    or row["t"] >= deadline or (value is not None and before is not None
                    and lowest < before and value > lowest + 0.01)):
                yield report
                report = None
            else:
                if value != samples[-1][1]:
                    samples.append([row["f"], value])
                if value is not None and before is not None and value < lowest:
                    lowest = value
                    report["pips_spent"] = round(before - lowest, 2)
                record_bars(report, row)
        if upcoming is not None and row["f"] == upcoming[0] and abs(row["t"] - upcoming[1]) <= 1:
            if report is not None:
                yield report
            report = start_call(row)
            record_bars(report, row, start=True)
            lowest = float("inf") if gauge(obs) is None else gauge(obs)
            deadline = row["t"] + MAX_WINDOW_S
            report.update(pips_spent=None)
            upcoming = next(requested, None)
        if report is None and upcoming is None:
            return
    if report is not None:
        yield report
    while upcoming is not None:
        yield {"frame": upcoming[0], "status": "missing press observation"}
        upcoming = next(requested, None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path, nargs="+")
    args = parser.parse_args()
    for path in args.log:
        try:
            if path.is_dir() or path.name == "inputs.jsonl":
                run = path if path.is_dir() else path.parent
                meta = json.loads((run / "meta.json").read_text())
                pairs = [(run, Path(meta["bridge_log"]))]
            else:
                pairs = [(run, path) for run in runs_for(path)]
                if not pairs:
                    raise ValueError("no matching run with input logs; pass its run directory")
            for run, bridge in pairs:
                count = 0
                for report in call_windows(bridge, iter(presses(run / "inputs.jsonl"))):
                    print(json.dumps({"run": str(run), **report}))
                    count += 1
                if not count:
                    print(json.dumps({"run": str(run), "presses": 0}))
        except (OSError, ValueError, KeyError, TypeError) as error:
            parser.exit(1, f"{path}: {error}\n")


if __name__ == "__main__":
    main()
