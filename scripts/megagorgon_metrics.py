#!/usr/bin/env python3
"""Check the Megagorgon dodge (handoff 152) on the bridge logs of live runs.

For every B_MiniBoss01 visit: what the petrifying shots cost, and whether the
dodge made something else worse. For every dash the estimate says a shot
reached: whether it hit, and whether he had already swung or cast.
"""
import argparse
from collections import Counter
from dataclasses import dataclass, field
import math
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.env.observations import unit_position
from agent.policy import HeuristicConfig
from agent.policy.petrify_shots import HEAD, ROOM, PetrifyShots
from scripts.sword_combat_metrics import observations

FRAME_SECONDS = 0.05
DASH_WINDOW = 0.24  # RushWeaponInvulnerable, PlayerWeapons.sjson
MATCH = 0.25  # a recorded hit this close to a predicted contact is that contact
MIN_WEIGHT = 0.3  # ignore lanes the estimate thought unlikely
KEEP, REVERT = 0.40, 0.50  # hits per shot
MIN_VISITS, MIN_SHOTS = 3, 150
MAX_TOUCHDOWNS, MAX_GAP = 4, 15.0
# Time without any attack: the old recordings give 2.2 to 7.4 s, and 31.4 s once.
LONG_IDLE, MAX_IDLE = 15.0, 35.0
DASH_SPENT = 0.9  # a touchdown this soon after a dash may have lacked one


@dataclass
class Fight:
    log: str
    depth: int | None
    frame: int
    seconds: float = 0.0
    stone: float = 0.0
    lava_entries: int = 0
    gap: float = 0.0
    idle: float = 0.0
    launches: dict = field(default_factory=dict)
    hits: dict = field(default_factory=dict)
    touchdowns: dict = field(default_factory=dict)
    fires: dict = field(default_factory=dict)
    predicted: list = field(default_factory=list)

    @property
    def shots(self) -> int:
        """Six for a lone launch (the spread), one for each tick of a spray."""
        volleys = []
        for start in sorted(self.launches.values()):
            if volleys and start - volleys[-1][-1] < 0.45:
                volleys[-1].append(start)
            else:
                volleys.append([start])
        return sum(len(volley) if len(volley) > 1 else 6 for volley in volleys)

    def times(self, *prefixes) -> list[float]:
        return sorted(t for t, weapon in self.fires if weapon.startswith(prefixes))

    @property
    def dashes(self) -> list[float]:
        return self.times("RushWeapon")

    @property
    def touchdowns_after_dash(self) -> int:
        return sum(any(0 <= when - dash <= DASH_SPENT for dash in self.dashes) for when, _ in self.touchdowns)

    def dash_contacts(self) -> list[dict]:
        acts, contacts = self.times("SwordWeapon", "RangedWeapon"), []
        for dash in self.dashes:
            group = [when for when in self.predicted if 0 <= when - dash <= DASH_WINDOW]
            if not group:
                continue
            swung = [when for when in acts if 0 < when - dash <= DASH_WINDOW]
            hits = [when for when, _ in self.hits if 0 <= when - dash <= DASH_WINDOW
                    and min(abs(when - contact) for contact in group) <= MATCH]
            contacts.append({"dash": dash, "contact": group[0], "hit": bool(hits), "swung": bool(swung),
                             "swung_first": bool(hits and swung and swung[0] < hits[0])})
        return contacts


def fights(path):
    """Yield one Fight per visit, streaming the log."""
    fight, reach = None, HeuristicConfig().attack_range
    for row in observations(path):
        obs = row["d"].get("obs") or {} if row else {}
        room = obs.get("room") or {}
        if fight and (room.get("name") != ROOM or room.get("depth") != fight.depth):
            yield fight
            fight = None
        if room.get("name") != ROOM or not room.get("combat") or obs.get("screens"):
            continue
        hero, info, wall = obs.get("hero") or {}, row["d"].get("info") or {}, row["t"]
        position = unit_position(hero)
        if fight is None:
            fight = Fight(Path(path).stem, room.get("depth"), row["f"])
            shots, waiting, idle, wet, last_wall, offsets = PetrifyShots(), 0.0, 0.0, False, wall, []
        # A pause stops the frames, not the wall clock.
        step = min(wall - last_wall, 0.2)
        fight.seconds += step
        fight.stone += step * bool(hero.get("petrified"))
        fight.lava_entries += bool(hero.get("lava")) and not wet
        wet, last_wall = bool(hero.get("lava")), wall

        events = [*info.get("heroDamage", []), *info.get("heroFires", [])]
        for event in events:
            # Wall time minus game time: the newest event is read within a row.
            offsets.append((wall - event["t"], wall))
        offsets = [pair for pair in offsets if wall - pair[1] < 3.0]
        swings, attacks = len(fight.times("SwordWeapon")), len(fight.times("SwordWeapon", "RangedWeapon"))
        for event in info.get("heroFires", []):
            fight.fires.setdefault((event["t"], event["weapon"]), wall)
        for event in info.get("heroDamage", []):
            weapon = event.get("weapon") or ""
            if weapon.startswith("FreezeShot"):
                fight.hits.setdefault((event["t"], event.get("hpAfter")), event)
            elif "Touchdown" in weapon:
                fight.touchdowns.setdefault((event["t"], event.get("hpAfter")), event)
        for shot in info.get("shots", []):
            if shot["name"].startswith("FreezeShot"):
                key = shot.get("owner"), shot["x"], shot["y"], shot["angle"]
                start = wall - shot["age"]
                if key not in fight.launches or start - fight.launches[key] > 3:
                    fight.launches[key] = start

        # Time with something in sword reach since the last swing. A Crusher
        # in the air is above him but cannot be hit.
        if len(fight.times("SwordWeapon")) > swings:
            waiting = 0.0
        elif position is not None and any(
                (point := unit_position(enemy)) is not None and math.dist(point, position) <= reach
                and enemy.get("los", True)
                and (enemy["name"].startswith(HEAD) or enemy.get("firedAgo") is not None)
                for enemy in obs.get("enemies") or ()):
            waiting += step
        fight.gap = max(fight.gap, waiting)

        # And time without any swing or cast, whatever the distance: dodging
        # may keep him out of reach, which the gap above cannot see.
        idle = 0.0 if len(fight.times("SwordWeapon", "RangedWeapon")) > attacks else idle + step
        fight.idle = max(fight.idle, idle)

        before = list(shots.shots)
        shots.observe((ROOM, fight.depth), row["f"] * FRAME_SECONDS, position, obs.get("enemies"))
        if offsets and any(shot.spent and shot.weight >= MIN_WEIGHT for shot in before):
            fight.predicted.append(wall - min(offsets)[0])
    if fight:
        yield fight


def verdict(all_fights) -> str:
    shots = sum(fight.shots for fight in all_fights)
    rate = sum(len(fight.hits) for fight in all_fights) / max(1, shots)
    bad = [f"{fight.log} depth {fight.depth}" for fight in all_fights
           if len(fight.touchdowns) > MAX_TOUCHDOWNS or fight.gap > MAX_GAP]
    if bad:
        return f"revert: touchdown hits or swing gap over the limit in {', '.join(bad)}"
    idle = sorted((fight.idle for fight in all_fights), reverse=True)
    if idle and (idle[0] > MAX_IDLE or len(idle) > 1 and idle[1] > LONG_IDLE):
        return f"revert: no attack for {', '.join(f'{seconds:.1f} s' for seconds in idle if seconds > LONG_IDLE)}"
    if len(all_fights) < MIN_VISITS or shots < MIN_SHOTS:
        return f"too early: {len(all_fights)} visits and {shots} shots, need {MIN_VISITS} and {MIN_SHOTS}"
    if rate <= KEEP:
        return f"keep: {rate:.2f} hits per shot"
    return f"{'revert' if rate >= REVERT else 'undecided'}: {rate:.2f} hits per shot"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", type=Path, nargs="+", help="bridge JSONL logs")
    args = parser.parse_args()
    found = [fight for path in args.logs for fight in fights(path)]
    print("log depth frame seconds shots hits hits/shot dashes stone_s touchdown_hits after_dash lava_entries gap_s idle_s")
    for fight in found:
        print(fight.log, fight.depth, fight.frame, f"{fight.seconds:.1f}", fight.shots, len(fight.hits),
              f"{len(fight.hits) / max(1, fight.shots):.2f}", len(fight.dashes), f"{fight.stone:.1f}",
              len(fight.touchdowns), fight.touchdowns_after_dash, fight.lava_entries, f"{fight.gap:.1f}", f"{fight.idle:.1f}")
    print("\ndashes through a predicted shot")
    tally = Counter()
    for fight in found:
        for contact in fight.dash_contacts():
            tally[contact["swung"], contact["hit"]] += 1
            print(f"{fight.log} t={contact['dash']:.2f} contact +{contact['contact'] - contact['dash']:.2f} s "
                  f"hit={contact['hit']} swung={contact['swung']} swung_before_hit={contact['swung_first']}")
    for swung in (False, True):
        print(f"{'after a swing or cast' if swung else 'no swing or cast'}: "
              f"{tally[swung, True]} hit of {tally[swung, True] + tally[swung, False]}")
    print("\n" + verdict(found))


if __name__ == "__main__":
    main()
