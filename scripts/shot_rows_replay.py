#!/usr/bin/env python3
"""Run the shot filter (agent/env/shot_view.py) over recorded logs.

    python -m scripts.shot_rows_replay [--geometry DIR] [--waves] [--circle] [--darts] [--traps]
        [--burrowers] [--roars] LOG [LOG...]

Prints the rows it would have given the policy, why shots were dropped, and
how many recorded hits by those weapons had a row at least 0.3 s before.
That is how much warning there was, not how many hits would be dodged: only a
live session can show that.

--waves adds the Wave-Makers' waves (handoff 174), --circle the Cone and Radial
of the Witches' Circle (handoff 191), --darts the Hydra's aimed dart (handoff
196), --traps Elysium's ballista bolts and the Temple's saw blades (handoffs 199
and 290), --burrowers the Dracons' darts (handoff 200), --roars
the waves of the Hydra's side heads (handoff 327). All are for logs with `info.probe163`.

Logs with `info.probe163` (live096 on) are replayed as they are. Older logs
have no volleys, deaths or Frenzy flags, so launches are rebuilt from
`info.shots`, a shot ends at walls, its range or the hit it best explains, and
their numbers are estimates, printed apart.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.env.shot_view import BOLTS, BURROWERS, CIRCLE, DARTS, ROAR, ROARS, TRAPS, WAVE, WAVES, Shot, ShotView
from agent.macro import planner

WARNING = 0.3
HIT_SLACK = 0.12     # a hit and the shot's death, or two bridge snapshots
HIT_DISTANCE = 80.0  # handoff 163's limit for a predicted shot explaining a hit
WAVE_DISTANCE = 160.0  # the furthest contact in handoff 173 was 146 from the centre


def _old_probe(info: dict, room: str | None, known: dict) -> dict | None:
    """What probe 163 would have logged, as far as an older log can tell."""
    now = (info.get("camera") or {}).get("time")
    if now is None:
        return None
    launches = []
    for shot in info.get("shots") or ():
        if shot.get("name") not in BOLTS:
            continue
        t, key = now - shot["age"], (shot["owner"], shot["name"], shot["x"], shot["y"], shot["angle"])
        # Ages are rounded, so the same launch has slightly different times.
        old = next((row for row in known.get(key, ()) if abs(row["t"] - t) < 0.05), None)
        if old is None:
            number = sum(map(len, known.values())) + 1
            old = {"seq": number, "volley": number, "t": t, "weapon": shot["name"], "projectile": shot["name"],
                   "owner": shot["owner"], "x": shot["x"], "y": shot["y"], "angle": shot["angle"],
                   "frenzy": False, "room": room}
            known.setdefault(key, []).append(old)
        launches.append(old)
    return {"worldT": now, "launches": launches}


class Replay:
    def __init__(self, path: str, waves: bool = False, circle: bool = False, darts: bool = False,
                 traps: bool = False, burrowers: bool = False, roars: bool = False) -> None:
        self.path = path
        self.weapons = {**BOLTS, **(WAVES if waves else {}), **(CIRCLE if circle else {}),
                        **(DARTS if darts else {}), **(TRAPS if traps else {}),
                        **(BURROWERS if burrowers else {}), **(ROARS if roars else {})}
        self.count = Counter()
        self.drops = Counter()
        self.shots: list[Shot] = []  # every pellet seen lately, live or ended
        self.ended: dict[Shot, tuple[str, float | None]] = {}
        self.view = ShotView(self._end, self.weapons)
        self.pending: list[dict] = []
        self.seen_hits: set = set()
        self.deaths: dict = {}
        self.known: dict = {}
        self.launches: set = set()
        self.recent: list[tuple[float, set]] = []  # which pellets had a row, by snapshot
        self.ghosted: set = set()
        self.probed = False

    def _end(self, shot: Shot, reason: str) -> None:
        self.ended[shot] = reason, self.view._now
        self.drops[reason] += 1
        self.drops[f"{reason}, after a row"] += shot.shown is not None

    def run(self) -> "Replay":
        with open(self.path, encoding="utf-8") as lines:
            for line in lines:
                if '"probe163"' not in line and '"camera"' not in line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if row.get("k") == "obs" and isinstance(row.get("f"), int):
                    self._frame(row["f"], row["d"].get("obs") or {}, row["d"].get("info") or {})
        self._judge(math.inf)
        self.count["still flying at the end"] = len(self.view.shots)
        return self

    def _frame(self, frame: int, obs: dict, info: dict) -> None:
        probe = info.get("probe163")
        if isinstance(probe, dict):
            self.probed = True
        else:
            probe = _old_probe(info, (obs.get("room") or {}).get("name"), self.known)
        before = set(self.view.shots)
        self.view.observe(frame, obs, {"probe163": probe})
        now = self.view._now
        if probe is None or now is None:
            return
        # A pellet that ended in the snapshot that brought it was never listed.
        fresh = (set(self.view.shots) | {shot for shot in self.ended if shot not in self.shots}) - before
        self.shots.extend(shot for shot in fresh if shot not in self.shots)
        self.count["pellets"] += len(fresh)
        rows = self.view.rows()
        self.count["rows"] += len(rows)
        self.count["snapshots with a row"] += bool(rows)
        for shot in self.view.shots:  # gates 1 and 2, per pellet and snapshot
            if shot.entered is None:
                mapped = self.view._alignment is not None and self.view._alignment[0]
                self.count["withheld: outside the box" if mapped else "withheld: room not mapped"] += 1
            elif not shot.visible:
                self.count["withheld: under 0.1 s in the box"] += 1
        self._count_ghosts(probe, now)
        for launch in probe.get("launches") or ():  # gate 5
            if launch["seq"] not in self.launches:
                self.launches.add(launch["seq"])
                self.count["launches: " + ("allowed weapon" if launch.get("weapon") in self.weapons else "refused, other weapon")
                           + (", refused for Frenzy" if launch.get("weapon") in self.weapons and launch.get("frenzy") else "")
                           ] += 1
        for death in probe.get("deaths") or ():
            if death.get("onHero") and death.get("name") in self.weapons:
                self.deaths[death["seq"], death["t"]] = death
        for hit in info.get("heroDamage") or ():
            key = hit.get("id"), hit.get("t"), hit.get("weapon")
            if hit.get("weapon") not in self.weapons or key in self.seen_hits:
                continue
            self.seen_hits.add(key)
            hero = obs.get("hero") or {}
            self.pending.append({**hit, "x": hero.get("x"), "y": hero.get("y")})
        self._judge(now)
        self.shots = [shot for shot in self.shots if now - shot.launched < 10 and shot.launched <= now + 1]
        self.ended = {shot: end for shot, end in self.ended.items() if shot in self.shots}

    def _count_ghosts(self, probe: dict, now: float) -> None:
        """Rows given for a shot after its recorded death: the bridge's delay."""
        self.recent = [(t, shots) for t, shots in self.recent if now - t < 2]
        self.recent.append((now, {(shot.weapon, shot.owner, shot.volley, shot.index)
                                  for shot in self.view.shots if shot.visible}))
        for death in probe.get("deaths") or ():
            if death.get("weapon") in self.weapons and death["seq"] not in self.ghosted:
                self.ghosted.add(death["seq"])
                key = death["weapon"], death.get("owner"), death.get("volley"), death.get("fireIndex")
                self.count["rows after the shot's death"] += sum(
                    key in shots for t, shots in self.recent if t > death["t"] + 1e-3)

    def _judge(self, now: float) -> None:
        """Score each hit once its shot's death must have arrived."""
        waiting = []
        for hit in self.pending:
            if now - hit["t"] < 0.6 and now >= hit["t"]:
                waiting.append(hit)
                continue
            shot = self._by_death(hit) if self.probed else self._by_distance(hit)
            self.count["hits"] += 1
            self.count[f"hits: {hit['weapon']}"] += 1
            if shot is None:
                self.count["hits with no shot found"] += 1
            elif shot.shown is None:
                self.count["hits whose shot had no row"] += 1
            elif hit["t"] - shot.shown >= WARNING:
                self.count["hits with a row 0.3 s before"] += 1
                self.count[f"warned: {hit['weapon']}"] += 1
            else:
                self.count["hits with a later row only"] += 1
        self.pending = waiting

    def _by_death(self, hit: dict) -> Shot | None:
        if self.weapons[hit["weapon"]].kind in (WAVE, ROAR):  # it goes through him and flies on
            near = [(math.dist(shot.at(hit["t"]), (hit["x"], hit["y"])), -shot.launched, shot) for shot in self.shots
                    if shot.weapon == hit["weapon"] and 0 < hit["t"] - shot.launched < shot.model.flight(shot.start)
                    and hit["x"] is not None]
            distance, _, shot = min(near, key=lambda row: row[:2], default=(math.inf, 0, None))
            return shot if distance <= WAVE_DISTANCE else None
        for key, death in self.deaths.items():
            if (death.get("weapon") or death["name"]) == hit["weapon"] and abs(death["t"] - hit["t"]) <= HIT_SLACK:
                match = next((shot for shot in self.shots
                              if (shot.weapon, shot.volley, shot.index)
                              == (death.get("weapon"), death.get("volley"), death.get("fireIndex"))
                              and death.get("owner") in (shot.owner, None) and shot.launched <= death["t"]), None)
                if match is not None:
                    del self.deaths[key]
                    return match
        return None

    def _by_distance(self, hit: dict) -> Shot | None:
        if hit["x"] is None:
            return None
        flying = [shot for shot in self.shots if shot.weapon == hit["weapon"] and shot.launched < hit["t"]
                  and hit["t"] - shot.launched < shot.model.lifetime
                  and self.ended.get(shot, ("", None))[0] != "death"]
        gaps = [(math.dist(shot.at(hit["t"]), (hit["x"], hit["y"])), index) for index, shot in enumerate(flying)]
        if not gaps or min(gaps)[0] > HIT_DISTANCE:
            return None
        shot = flying[min(gaps)[1]]
        if shot in self.view.shots:
            self.view._drop([shot], "death")
        return shot


def _replay(job: tuple[str, str | None, bool, bool, bool, bool, bool, bool]):
    path, geometry, *kinds = job
    if geometry:
        planner.load.__defaults__ = (Path(geometry),)
    replay = Replay(path, *kinds).run()
    return Path(path).name, replay.probed, replay.count, replay.drops


def _print(title: str, results: list) -> None:
    if not results:
        return
    count, drops = sum((row[2] for row in results), Counter()), sum((row[3] for row in results), Counter())
    print(f"{title}: {', '.join(row[0] for row in results)}")
    if results[0][1]:  # the sum of counters leaves out a zero, and this one matters
        count["rows after the shot's death"] += 0
    for name, value in sorted(count.items()):
        print(f"  {name}: {value}")
    print("  shots ended by:", ", ".join(f"{name} {value}" for name, value in sorted(drops.items())))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("logs", nargs="+")
    parser.add_argument("--geometry", help="room maps, if not in runtime/geometry")
    parser.add_argument("--waves", action="store_true", help="add the Wave-Makers' waves")
    parser.add_argument("--circle", action="store_true", help="add the Witches' Circle's Cone and Radial")
    parser.add_argument("--darts", action="store_true", help="add the Hydra's aimed dart")
    parser.add_argument("--traps", action="store_true", help="add Elysium's ballista bolts and the Temple's saw blades")
    parser.add_argument("--burrowers", action="store_true", help="add the Dracons' darts")
    parser.add_argument("--roars", action="store_true", help="add the waves of the Hydra's side heads")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    with ProcessPoolExecutor(args.jobs) as pool:
        results = list(pool.map(_replay, [(path, args.geometry, args.waves, args.circle, args.darts, args.traps,
                                          args.burrowers, args.roars)
                                       for path in args.logs]))
    _print("Probe logs, measured", [row for row in results if row[1]])
    _print("Older logs, estimated", [row for row in results if not row[1]])


if __name__ == "__main__":
    main()
