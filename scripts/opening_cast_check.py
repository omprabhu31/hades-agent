#!/usr/bin/env python3
"""Live check for the casts on the way in to Bombers and Brimstones (handoff 178).

    python -m scripts.opening_cast_check LOG [LOG...]

Counts casts fired while the nearest drawn enemy was a Bomber or a Brimstone
more than 240 units away, how many were followed by HP lost within a second of
the press, and how often they came in the two mini-boss rooms. A log carries no
mark of which rule sent a cast, so an ordinary cast can be among them: live096
to live098, from before the change, show how many.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.env.observations import enemy_threat_class, hazard_class, nearest_units

THREATS = {"bomber", "brimstone"}
MIN_DISTANCE = 240.0
CHARGE = 13 / 60      # the shot leaves this long after the press
WINDOW = 1.0          # after the press
BASE_RATE = 24 / 259  # replay of live096 to live098 at the moments the gate would cast
FALSE_ALARM = 0.025
MIN_CASTS = 40
ROOMS = ("A_MiniBoss01", "A_MiniBoss04")
MIN_RATE = 2.5        # casts a minute in ROOMS; the replay gives about 4
MIN_MINUTES = 3.0
HP_BEFORE = 56        # HP lost a visit in ROOMS, 15 visits, standard deviation 36


def revert_limit(casts: int) -> int:
    """The fewest hits that chance alone reaches in at most FALSE_ALARM of samples."""
    tail, hits = 1.0, 0
    while tail > FALSE_ALARM:
        tail -= math.comb(casts, hits) * BASE_RATE ** hits * (1 - BASE_RATE) ** (casts - hits)
        hits += 1
    return hits


def scan(path) -> Counter:
    """Figures of one log. Fires and damage stay listed for a while, so each is counted once."""
    count, casts, damage, seen = Counter(), [], [], set()
    row = visit = last = None
    with open(path, encoding="utf-8") as lines:
        for line in lines:
            if '"obs"' not in line[:80]:  # cheap, before parsing
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                continue
            if message.get("k") != "obs":
                continue
            data = message["d"]
            obs, info = data.get("obs") or {}, data.get("info") or {}
            room, now = obs.get("room") or {}, (info.get("camera") or {}).get("time")
            for fire in info.get("heroFires") or ():
                key = "fire", fire.get("id"), fire.get("t")
                if fire.get("weapon") != "RangedWeapon" or key in seen:
                    continue
                seen.add(key)
                # `row` is still the snapshot before the shot was listed.
                if row and row[0] > MIN_DISTANCE and enemy_threat_class(row[3]) in THREATS and visit:
                    casts.append((fire["t"] - CHARGE, visit[0]))
            for hit in info.get("heroDamage") or ():
                key = "hit", hit.get("t"), hit.get("weapon"), hit.get("hpAfter")
                if key not in seen and (hit.get("hpLost") or 0) > 0:
                    seen.add(key)
                    damage.append((hit["t"], room.get("name"), hit["hpLost"]))
            here = room.get("name"), room.get("depth")
            if here[0] in ROOMS:
                count["visits"] += here != visit
                if room.get("combat") and here == visit and None not in (now, last) and 0 < now - last < 1:
                    count["seconds"] += now - last
            visit, last = here, now
            row = next(iter(nearest_units(obs.get("hero") or {}, [
                enemy for enemy in obs.get("enemies") or () if hazard_class(enemy) is None])), None)
    count["casts"] = len(casts)
    count["hit"] = sum(any(name == room and pressed <= t <= pressed + WINDOW for t, room, _ in damage)
                       for pressed, name in casts)
    count["room casts"] = sum(name in ROOMS for _, name in casts)
    count["room HP"] = sum(lost for _, room, lost in damage if room in ROOMS)
    return count


def report(count: Counter) -> list[str]:
    casts, hits, minutes = count["casts"], count["hit"], count["seconds"] / 60
    lines = [f"casts at Bombers and Brimstones: {casts}, HP lost within {WINDOW:g} s of the press: {hits}"
             + (f" ({hits / casts:.1%}, before: {BASE_RATE:.1%})" if casts else "")]
    if casts < MIN_CASTS:
        lines.append(f"hits: not enough data ({casts} of {MIN_CASTS} casts)")
    else:
        limit = revert_limit(casts)
        lines.append(f"hits: {'REVERT' if hits >= limit else 'keep'} (limit {limit} in {casts})")
    if minutes < MIN_MINUTES:
        lines.append(f"rate: not enough data ({minutes:.1f} of {MIN_MINUTES:g} minutes in {' and '.join(ROOMS)})")
    else:
        rate = count["room casts"] / minutes
        lines.append(f"rate: {rate:.1f} a minute in {' and '.join(ROOMS)}, "
                     + ("firing" if rate >= MIN_RATE else f"below {MIN_RATE}: find out why it does not fire"))
    if count["visits"]:
        lines.append(f"second check, over sessions: {count['room HP'] / count['visits']:.0f} HP a visit there "
                     f"({count['visits']} visits, before: {HP_BEFORE})")
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("logs", nargs="+", type=Path)
    total = Counter()
    for path in parser.parse_args().logs:
        count = scan(path)
        print(path.name, dict(count))
        total.update(count)
    print("\n".join(report(total)))


if __name__ == "__main__":
    main()
