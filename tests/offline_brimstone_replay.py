"""Open-loop replay of the Brimstone beam on live084-088.

The recorded observations have no drawn-beam rows. This rebuilds the row the
bridge now exports (origin on the crystal, direction turned toward the hero
at 16 degrees per second, active for TotalFuse 2.5 s) and runs the same
policy twice: once on the recorded obs, once with those rows added. With no
row the decisions are the previous cue. Rooms are restarted so a beam room
cannot change a later one.

    python tests/offline_brimstone_replay.py LOG.jsonl ...
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.env.actions import ATTACK
from agent.policy import HeuristicPolicy, UnstickPolicy
from agent.policy.heuristic import _BRIMSTONE_FUSE, _BRIMSTONE_HALF, _BRIMSTONE_TURN

_NAMES = {"HeavyRanged", "HeavyRangedElite"}
_FRAME_DT = 0.05


def _turn(angle: float, origin: dict, hero: dict, seconds: float) -> float:
    if seconds <= 0:
        return angle % 360
    dx, dy = hero["x"] - origin["x"], hero["y"] - origin["y"]
    if dx == 0 and dy == 0:
        return angle % 360
    want = math.degrees(math.atan2(-dy, dx))
    delta = (want - angle + 180) % 360 - 180
    cap = math.degrees(_BRIMSTONE_TURN) * seconds
    if delta > cap:
        delta = cap
    elif delta < -cap:
        delta = -cap
    return (angle + delta) % 360


def _fresh():
    return UnstickPolicy(HeuristicPolicy())


class _Visit:
    def close_one(self, index: int) -> None:
        if self.noswing[index] >= 40:
            self.noswing_long[index] += 1
        self.noswing[index] = 0

    def close_noswing(self) -> None:
        for index in (0, 1):
            self.close_one(index)

    def __init__(self):
        self.brimstone = False
        self.decisions = 0
        self.changed = 0
        self.swings = [0, 0]
        self.hold = [0, 0]
        self.longest = [0, 0]
        self.beam_frames = 0
        self.beam_holds = [0, 0]
        self.beam_hold = [0, 0]
        self.beam_longest = [0, 0]
        self.noswing = [0, 0]
        self.noswing_longest = [0, 0]
        self.noswing_long = [0, 0]  # runs of 40 or more decisions with enemies and no swing


def _add(total: _Visit, part: _Visit) -> None:
    total.brimstone = total.brimstone or part.brimstone
    total.decisions += part.decisions
    total.changed += part.changed
    for index in (0, 1):
        total.swings[index] += part.swings[index]
        total.beam_holds[index] += part.beam_holds[index]
        total.longest[index] = max(total.longest[index], part.longest[index])
        total.beam_longest[index] = max(total.beam_longest[index], part.beam_longest[index])
        total.noswing_longest[index] = max(total.noswing_longest[index], part.noswing_longest[index])
        total.noswing_long[index] += part.noswing_long[index]
    total.beam_frames += part.beam_frames


def replay(path: Path) -> tuple[_Visit, _Visit]:
    """Return (rooms with a Brimstone, rooms without one)."""
    brimstone, other = _Visit(), _Visit()
    policies = [_fresh(), _fresh()]
    active: dict = {}
    visit_key = None
    visit = _Visit()
    previous_frame = None

    def flush() -> None:
        nonlocal visit
        if visit.decisions:
            visit.close_noswing()
            _add(brimstone if visit.brimstone else other, visit)
        visit = _Visit()

    with path.open() as handle:
        for line in handle:
            if '"k":"obs"' not in line and '"k": "obs"' not in line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if record.get("k") != "obs":
                continue
            data = record.get("d") or {}
            obs = data.get("obs")
            if not isinstance(obs, dict):
                continue
            info = data.get("info") or {}
            room = obs.get("room") or {}
            key = (room.get("name"), room.get("depth"))
            frame = record.get("f")
            if key != visit_key:
                flush()
                visit_key = key
                policies = [_fresh(), _fresh()]
                active = {}
                previous_frame = None
            frame_dt = _FRAME_DT
            if isinstance(frame, int) and isinstance(previous_frame, int) and frame > previous_frame:
                frame_dt = min(0.25, _FRAME_DT * (frame - previous_frame))
            previous_frame = frame if isinstance(frame, int) else previous_frame
            enemies = {enemy.get("id"): enemy for enemy in obs.get("enemies") or []
                       if isinstance(enemy, dict)}
            if any(enemy.get("name") in _NAMES for enemy in enemies.values()):
                visit.brimstone = True
            hero = obs.get("hero") or {}
            shots = {}
            for shot in info.get("shots") or []:
                if not isinstance(shot, dict) or shot.get("name") != "HeavyRangedWeapon":
                    continue
                owner = shot.get("owner")
                age = shot.get("age")
                if owner is None or not isinstance(age, (int, float)):
                    continue
                kept = shots.get(owner)
                if kept is None or age < kept["age"]:
                    shots[owner] = shot
            rows = []
            drop = []
            for owner, beam in active.items():
                enemy = enemies.get(owner)
                if enemy is None or enemy.get("name") not in _NAMES:
                    drop.append(owner)
                    continue
                shot = shots.pop(owner, None)
                if shot is not None and shot["age"] + 0.02 < beam["age"]:
                    shot_angle = shot.get("angle")
                    if not isinstance(shot_angle, (int, float)):
                        shot_angle = enemy.get("angle") or 0.0
                    beam["angle"] = float(shot_angle)
                    beam["age"] = -1.0
                    shot = shot
                if shot is not None and beam["age"] < 0:
                    step = float(shot["age"])
                    beam["age"] = step
                elif shot is not None:
                    step = max(0.0, float(shot["age"]) - beam["age"])
                    beam["age"] = float(shot["age"])
                else:
                    step = frame_dt
                    beam["age"] += step
                if beam["age"] > _BRIMSTONE_FUSE:
                    drop.append(owner)
                    continue
                if _point(hero) and _point(enemy):
                    beam["angle"] = _turn(beam["angle"], enemy, hero, step)
                if _point(enemy):
                    rows.append({
                        "id": owner, "x": enemy["x"], "y": enemy["y"],
                        "angle": round(beam["angle"], 1), "length": 840,
                        "age": round(beam["age"], 2), "phase": "active",
                        "source": "HeavyRangedWeapon",
                    })
            for owner in drop:
                active.pop(owner, None)
            for owner, shot in shots.items():
                enemy = enemies.get(owner)
                if enemy is None or enemy.get("name") not in _NAMES:
                    continue
                angle = shot.get("angle")
                if not isinstance(angle, (int, float)):
                    angle = enemy.get("angle") or 0.0
                age = float(shot["age"])
                if age > _BRIMSTONE_FUSE:
                    continue
                if _point(hero) and _point(enemy):
                    angle = _turn(float(angle), enemy, hero, age)
                active[owner] = {"angle": float(angle) % 360, "age": age}
                if _point(enemy):
                    rows.append({
                        "id": owner, "x": enemy["x"], "y": enemy["y"],
                        "angle": round(active[owner]["angle"], 1), "length": 840,
                        "age": round(age, 2), "phase": "active",
                        "source": "HeavyRangedWeapon",
                    })
            supplied = obs
            if rows:
                supplied = dict(obs)
                supplied["beams"] = rows
            actions = [policies[0].act(obs), policies[1].act(supplied)]
            visit.decisions += 1
            if tuple(int(value) for value in actions[0]) != tuple(int(value) for value in actions[1]):
                visit.changed += 1
            exposed = bool(rows) and _point(hero) and any(
                _on_beam(row, hero) for row in rows)
            for index, action in enumerate(actions):
                if int(action[1]) == ATTACK:
                    visit.swings[index] += 1
                if int(action[0]) == 0:
                    visit.hold[index] += 1
                    visit.longest[index] = max(visit.longest[index], visit.hold[index])
                else:
                    visit.hold[index] = 0
                if not exposed or int(action[0]) != 0:
                    visit.beam_hold[index] = 0
                else:
                    visit.beam_hold[index] += 1
                    visit.beam_holds[index] += 1
                    visit.beam_longest[index] = max(
                        visit.beam_longest[index], visit.beam_hold[index])
            if exposed:
                visit.beam_frames += 1
            if visit.brimstone and enemies:
                for index, action in enumerate(actions):
                    if int(action[1]) == ATTACK:
                        visit.close_one(index)
                    else:
                        visit.noswing[index] += 1
                        visit.noswing_longest[index] = max(
                            visit.noswing_longest[index], visit.noswing[index])
            elif visit.brimstone:
                visit.close_noswing()
    flush()
    return brimstone, other


def _point(unit: dict) -> bool:
    return all(isinstance(unit.get(key), (int, float)) and math.isfinite(unit[key]) for key in ("x", "y"))


def _on_beam(row: dict, hero: dict) -> bool:
    theta = math.radians(row["angle"])
    along = (math.cos(theta), -math.sin(theta))
    dx, dy = hero["x"] - row["x"], hero["y"] - row["y"]
    forward = dx * along[0] + dy * along[1]
    clamped = min(max(forward, 0.0), row["length"])
    nearest = (row["x"] + along[0] * clamped, row["y"] + along[1] * clamped)
    return math.hypot(hero["x"] - nearest[0], hero["y"] - nearest[1]) <= _BRIMSTONE_HALF


def _report(label: str, visit: _Visit) -> None:
    print(f"{label}: decisions {visit.decisions}, changed {visit.changed}, "
          f"swings {visit.swings[0]} -> {visit.swings[1]}, "
          f"longest hold {visit.longest[0]} -> {visit.longest[1]}, "
          f"no-swing {visit.noswing_longest[0]} -> {visit.noswing_longest[1]} "
          f"(runs >=40 {visit.noswing_long[0]} -> {visit.noswing_long[1]}), "
          f"on the beam {visit.beam_frames} "
          f"(holds {visit.beam_holds[0]} -> {visit.beam_holds[1]}, "
          f"longest {visit.beam_longest[0]} -> {visit.beam_longest[1]})")


def main(argv: list[str]) -> None:
    brimstone, other = _Visit(), _Visit()
    for raw in argv:
        path = Path(raw)
        part_brim, part_other = replay(path)
        print(path.name)
        _report("  brimstone rooms", part_brim)
        _report("  other rooms", part_other)
        _add(brimstone, part_brim)
        _add(other, part_other)
    print("total")
    _report("  brimstone rooms", brimstone)
    _report("  other rooms", other)


if __name__ == "__main__":
    main(sys.argv[1:])
