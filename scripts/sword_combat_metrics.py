#!/usr/bin/env python3
"""Summarise per-visit combat metrics from a bridge JSONL log."""

import argparse
from collections import Counter
from dataclasses import dataclass, field
import json
from pathlib import Path


@dataclass
class Visit:
    room: str
    depth: int | None
    seconds: float = 0.0
    damage: float = 0.0
    hp_lost: float = 0.0
    hits: Counter = field(default_factory=Counter)


def observations(path):
    # Bound a live log to the data present when the scan starts.
    remaining = path.stat().st_size
    with path.open("rb") as stream:
        for line in stream:
            remaining -= len(line)
            if remaining < 0 or not line.endswith(b"\n"):
                break
            row = json.loads(line)
            if row["k"] == "hello":
                yield None
            elif row["k"] == "obs":
                yield row


def visits(rows):
    visit = previous = None
    seen = {}
    last_loss = None
    for row in rows:
        if row is None:
            if visit is not None:
                yield visit
            visit = previous = None
            seen.clear()
            last_loss = None
            continue

        data = row["d"]
        room = data.get("obs", {}).get("room") or {}
        info = data.get("info", {})
        key = (room.get("name"), room.get("depth", info.get("depth")))
        if visit is not None and key != (visit.room, visit.depth):
            yield visit
            visit = previous = None
        if key[0] and visit is None:
            visit = Visit(*key)

        if visit is not None and previous is not None:
            prev_wall, prev_world, prev_combat, speed = previous
            if prev_combat:
                world = info.get("camera", {}).get("time")
                if world is not None and prev_world is not None and world >= prev_world:
                    visit.seconds += world - prev_world
                else:
                    visit.seconds += max(0, row["t"] - prev_wall) * speed

        # Rows persist in a rolling ledger. Count new copies, including
        # identical simultaneous hits, once. Keep the window across rooms.
        hits = Counter()
        for event in info.get("heroHits", []):
            signature = tuple(sorted(event.items()))
            hits[signature] += 1
            if visit is not None and hits[signature] > seen.get(signature, 0):
                visit.hits[event.get("weapon") or "(unknown)"] += 1
                visit.damage += event["amount"]
        if "heroHits" in info:
            seen = hits

        lost = info.get("heroDamageTotal")
        if lost is not None:
            if visit is not None and last_loss is not None:
                visit.hp_lost += max(0, lost - last_loss)
            last_loss = lost
        previous = (row["t"], info.get("camera", {}).get("time"), room.get("combat"), data.get("speed", 1))
    if visit is not None:
        yield visit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    args = parser.parse_args()
    hits = Counter()
    damage = seconds = hp_lost = 0.0
    print("visit\tdepth\troom\tcombat_s\tdamage\tdamage/combat_s\thp_lost\thits_by_weapon")
    for index, visit in enumerate(visits(observations(args.log)), 1):
        hits.update(visit.hits)
        damage += visit.damage
        seconds += visit.seconds
        hp_lost += visit.hp_lost
        print_row(index, visit.depth, visit.room, visit.seconds, visit.damage, visit.hp_lost, visit.hits)
    print_row("total", "-", "-", seconds, damage, hp_lost, hits)


def print_row(index, depth, room, seconds, damage, hp_lost, hits):
    rate = f"{damage / seconds:.2f}" if seconds else "-"
    weapons = ", ".join(f"{name}={count}" for name, count in sorted(hits.items()))
    print(f"{index}\t{depth if depth is not None else '-'}\t{room}\t{seconds:.2f}\t{damage:.2f}\t"
          f"{rate}\t{hp_lost:.2f}\t{weapons}")


if __name__ == "__main__":
    main()
