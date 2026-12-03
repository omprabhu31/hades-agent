"""Stream bridge logs and compare independent door decisions. See the shop note."""

import argparse
from collections import Counter
from datetime import datetime
import json
import math
from pathlib import Path
import runpy

from agent.macro.rules import choose_door


HEALTH_EXITS = {"RoomRewardHealDrop", "RoomRewardMaxHealthDrop", "Shop"}


def extract(path):
    visits, visit, shops = [], None, {}
    with path.open("rb") as stream:
        for line in stream:
            try:
                row = json.loads(line)
            except ValueError:
                continue  # A recording can end in a partial line.
            kind, frame, timestamp = row["k"], row["f"], row["t"]
            if kind == "hello":
                visit = None
            if kind == "event" and visit is not None:
                event = row["d"]["type"]
                if event in ("leave_room", "hero_died"):
                    visit[event] = timestamp
            if kind != "obs":
                continue
            obs = row["d"]["obs"]
            room, hero = obs.get("room") or {}, obs.get("hero") or {}
            name, depth = room.get("name"), room.get("depth")
            if room.get("house"):
                visit = None
                continue
            if not name or depth is None or hero.get("hp") is None:
                continue
            key = (name, depth)
            if visit is None or visit["key"] != key:
                visit = {"key": key, "frame": frame, "start": timestamp, "entry": hero,
                         "previous": visits[-1] if visit and depth > visit["key"][1] else None}
                visits.append(visit)
            visit["end"] = timestamp
            pickups = obs.get("pickups") or []
            screens = obs.get("screens") or []
            if any(door.get("lit") for door in obs.get("doors") or []):
                snapshot = {field: obs[field] for field in ("hero", "room", "doors")}
                visit["last_lit"] = snapshot
                if not screens and not obs.get("boonMenu") and not any(p.get("blocking") for p in pickups):
                    visit.setdefault("choice", snapshot)
            if "_Shop" in name:
                shapes = sorted({(p["kind"], p.get("name") or "", tuple(sorted(p))) for p in pickups})
                shops.setdefault(repr((name, screens, shapes)), frame)
    return visits, shops


def departure(visit):
    obs = visit.get("last_lit")
    if not obs or "leave_room" not in visit:
        return [], None
    lit = [d for d in obs["doors"] if d.get("lit")]
    here = obs["hero"]["x"], obs["hero"]["y"]
    ordered = sorted((math.dist(here, (d["x"], d["y"])), i) for i, d in enumerate(lit))
    distance, nearest = ordered[0]
    if len(lit) > 1 and (distance > 260 or distance == ordered[1][0]):
        return lit, None
    return lit, lit[nearest]


def label(door):
    return (door or {}).get("reward") or "?"


def exit_history(visit):
    history, skipped = [], []
    previous = visit["previous"]
    while previous is not None:
        offered, taken = departure(previous)
        depth = previous["key"][1]
        if offered:
            money = previous["last_lit"]["hero"].get("money", "?")
            rewards = [label(door) for door in offered]
            history.append(f"{depth} ({money} Obols) {'/'.join(rewards)} → {label(taken)}")
            if taken:
                skipped.extend((depth, label(door)) for door in offered
                               if door != taken and label(door) in HEALTH_EXITS)
        else:
            history.append(f"{depth} ?")
        previous = previous["previous"]
    return "; ".join(reversed(history)), ", ".join(
        f"{depth} {reward}" for depth, reward in sorted(skipped))


def episodes_by_visit(root, log_name, visits):
    matched, missed = {}, []
    for path in sorted(root.glob("runs/*/episodes.jsonl")):
        meta = json.loads(path.with_name("meta.json").read_text())
        if Path(meta.get("bridge_log") or "").name != log_name:
            continue
        with path.open() as stream:
            for line in stream:
                episode = json.loads(line)
                key = episode["room"], episode["depth"]
                if key[0] != "A_Boss01" and not (key[1] >= 8 and episode["outcome"] == "dead"):
                    continue
                end = datetime.fromisoformat(episode["time"]).timestamp()
                candidates = [v for v in visits if v["key"] == key and v["start"] <= end <= v["end"] + 10]
                if candidates:
                    visit = min(candidates, key=lambda v: abs(end - v.get("hero_died", v["end"])))
                    matched[visit["start"]] = (meta["name"], episode["episode"], episode["outcome"])
                else:
                    missed.append((meta["name"], episode["episode"], key, episode["outcome"]))
    return matched, missed


def report(root, path, baseline):
    visits, shops = extract(path)
    matched, missed = episodes_by_visit(root, path.name, visits)
    print(path.stem, "visits:", len(visits), "shop signatures:", shops, "unmatched episodes:", missed)
    totals = Counter()
    for visit in visits:
        name, depth = visit["key"]
        episode = matched.get(visit["start"])
        if name == "A_Boss01" or (depth >= 8 and ("hero_died" in visit or episode)):
            hero = visit["entry"]
            history, skipped = exit_history(visit)
            outcome = "death" if "hero_died" in visit or (episode and episode[2] == "dead") else "Meg entry"
            if name == "A_Boss01" and outcome == "death":
                outcome = "Meg entry + death"
            print(f"| {visit['frame']} | {depth} {name} | {outcome} | {hero['hp']}/{hero['maxHp']} "
                  f"| {hero['money']} | {episode[0] + ' #' + str(episode[1]) if episode else 'bridge'} "
                  f"| {history or '—'} | {skipped or '—'} |")
        obs = visit.get("choice")
        offered, taken = departure(visit)
        if not (obs and offered):
            continue
        before, after = baseline(obs), choose_door(obs)
        totals["choices"] += 1
        if taken and before and taken["id"] == before["id"]:
            totals["baseline matched departure"] += 1
        if before != after:
            totals["changed"] += 1
            hero = obs["hero"]
            print(f"Projection: {visit['frame']} {name} depth {depth} at {hero['hp']}/{hero['maxHp']} HP,"
                  f" {hero['money']} Obols: {label(before)} → {label(after)} (took {label(taken)})")
    print("Replay", dict(totals))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("baseline_rules", type=Path)
    parser.add_argument("logs", nargs="+")
    args = parser.parse_args()
    baseline = runpy.run_path(str(args.baseline_rules))["choose_door"]
    for name in args.logs:
        report(args.checkout, args.checkout / "runtime/logs" / name, baseline)


if __name__ == "__main__":
    main()
