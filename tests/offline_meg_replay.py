"""Project Meg exposure offline, given a parent policy source.

Run from the repository root: `python tests/offline_meg_replay.py ...` (the
script puts the repository root on the import path itself).

Named shots in the log only label the attack windows and their geometry.
The policies see recorded visible observations with the projected hero
position. Both scorers are projections, not live damage:

- HarpyBeam is closed loop. Meg re-aims at the simulated hero on every one
  of the 15 ticks (AIAngleTowardsPlayerWhileFiring, EnemyAI.lua:2380), so
  replaying the recorded shots would reward any change of path. Meg stays
  where the pose started (RootOwnerWhileFiring) and keeps turning to face
  the hero at every decision; each tick aims where the hero was --lag
  seconds earlier (0.1 s matches live032: her facing after a launch is off
  the shot by a median of 5 degrees, p90 14, modulo the spokes). Each tick
  fires five spokes 35 degrees apart from 90 units out at 800 units/s, each
  at both edges of the +---spread degree spread. A tick hits when one of
  its projectiles passes within 45 units of the hero's swept path; each
  tick counts at most once in the volley. No cover, i-frames or hit stun.
- Every decision after the first carries `elapsed_frames` as the env adds
  it: 2 frames in the closed-loop beam, the logged frames for the lunge.
- HarpyLunge keeps the recorded lanes: the aim is locked when the charge
  starts. The offset box (EnemyProjectiles.sjson:6327) plus the hero's
  footprint spans -78 to 875 along her facing and -75 to 200 across it,
  for 0.3 s after launch. The box is the heuristic's own constant, so this
  scorer checks the policy against its model, not independently; live032
  lunge hits do fall inside the box and window.

Some beam groups have no recorded FuryBeamCharge pose before the first shot
(the pose was missed between log rows). By default the replay supplies the
full charge pose for them; --recorded-cues keeps them without a pose, as
recorded. Either way they are reported separately.
"""
import argparse
from collections import Counter
from dataclasses import dataclass
import json
import math
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy.heuristic import HeuristicPolicy
from offline_ranged_replay import load_policy, point


BEAM = "HarpyBeam"
LUNGE = "HarpyLunge"
LEAD = {BEAM: 0.55, LUNGE: 0.87}
TAIL = {BEAM: 2000 / 800, LUNGE: 0.3}
DECISION = 0.1
LUNGE_ALONG = (-78.0, 875.0)
LUNGE_ACROSS = (-75.0, 200.0)
BEAM_CHARGE, BEAM_TICKS, BEAM_INTERVAL = 0.5, 15, 0.25
BEAM_BARREL, BEAM_SPEED, BEAM_RANGE, BEAM_HIT = 90.0, 800.0, 2000.0, 45.0


@dataclass(frozen=True)
class Shot:
    time: float
    origin: tuple[float, float]
    axis: float

    def exposed(self, now, pos):
        """The hero overlaps the locked lunge box during its release."""
        if not 0 <= now - self.time <= TAIL[LUNGE]:
            return False
        x, y = pos[0] - self.origin[0], pos[1] - self.origin[1]
        along = x * math.cos(self.axis) - y * math.sin(self.axis)
        across = x * math.sin(self.axis) + y * math.cos(self.axis)
        return LUNGE_ALONG[0] <= along <= LUNGE_ALONG[1] and LUNGE_ACROSS[0] <= across <= LUNGE_ACROSS[1]


class Still:
    def act(self, obs):
        return np.array([0, IDLE, 0])


class Walk:
    """Ignores every cue: walks one heading and never attacks."""

    def __init__(self, move):
        self.move = move

    def act(self, obs):
        return np.array([self.move, IDLE, 0])


class RandomWalk:
    def __init__(self):
        import random
        self.rng = random.Random(1)

    def act(self, obs):
        return np.array([self.rng.randint(1, 8), IDLE, 0])


CONTROLS = {"still": Still, "walk_E": lambda: Walk(1), "walk_N": lambda: Walk(3), "random": RandomWalk}


def fights(path):
    frames, shots = [], {weapon: [] for weapon in LEAD}
    with path.open("rb") as log:
        for line in log:
            if b'"A_Boss01"' not in line or b'"obs"' not in line:
                continue
            row = json.loads(line)
            if row["k"] != "obs":
                continue
            obs = row["d"]["obs"]
            hero = obs.get("hero") or {}
            if obs.get("room", {}).get("name") != "A_Boss01" or "x" not in hero or "y" not in hero:
                continue
            now = row["t"]
            if frames and (now < frames[-1][0] or now - frames[-1][0] > 10):
                yield frames, shots
                frames, shots = [], {weapon: [] for weapon in LEAD}
            frames.append((now, {**obs, "_frame": row.get("f")}))
            info = row["d"]["info"]
            for shot in sorted(info.get("shots", []), key=lambda shot: -shot["age"]):
                weapon = shot["name"]
                if weapon not in shots or shot["age"] > 0.15 or shot.get("angle") is None:
                    continue
                time = now - shot["age"]
                entries = shots[weapon]
                if not entries or time - entries[-1].time > 0.08:
                    entries.append(Shot(time, point(shot), math.radians(shot["angle"])))
    if frames:
        yield frames, shots


def volleys(weapon, shots):
    group = []
    for shot in shots:
        if group and (weapon == LUNGE or shot.time - group[-1].time > 0.65):
            yield group
            group = []
        group.append(shot)
    if group:
        yield group


def measured_frame_seconds(frames):
    """Game seconds per bridge frame in one fight: Meg's visible pose age
    advance over the logged frames, pooled over every run of one pose."""
    ages = frame_count = 0
    run = None
    for _, obs in frames:
        windup = (_meg(obs) or {}).get("windup") or {}
        frame, name, age = obs.get("_frame"), windup.get("name"), windup.get("ago")
        if run and name == run[0] and age is not None and age > run[3] and type(frame) is int:
            run = (run[0], run[1], run[2], age, frame)
            continue
        if run and run[4] - run[2] >= 2:
            ages += run[3] - run[1]
            frame_count += run[4] - run[2]
        run = (name, age, frame, age, frame) if name and age is not None and type(frame) is int else None
    return ages / frame_count if frame_count else 0.05


def _meg(obs):
    return next((enemy for enemy in obs.get("enemies", []) if enemy.get("name") == "Harpy"), None)


def _move(hero, obs, move, button, grid):
    if not move:
        return
    dx, dy = combat_direction(int(move) - 1)
    stride = 300 if button == DASH else 54
    dest = hero["x"] + dx * stride, hero["y"] + dy * stride
    aligned, mirror = grid.alignment(obs.get("doors", []))
    if not aligned or grid.terrain_step_clear(
        planner.transform(point(hero), mirror), planner.transform(dest, mirror)
    ):
        hero["x"], hero["y"] = dest
    hero["angle"] = math.degrees(math.atan2(-dy, dx)) % 360


def simulate(frames, shots, weapon, policy_type, grid):
    """Lunge: score exposure against the recorded, locked lanes."""
    policy = policy_type()
    start, finish = shots[0].time - LEAD[weapon], shots[-1].time + TAIL[weapon]
    next_decision = start
    hero = None
    last_frame = None
    counts = Counter()
    for now, obs in frames:
        if now < next_decision or now > finish:
            continue
        next_decision = now + DECISION - 0.001
        if hero is None:
            hero = obs["hero"].copy()
        visible = {**obs["hero"], **{key: hero[key] for key in ("x", "y", "angle") if key in hero}}
        frame = obs.get("_frame")
        view = {key: value for key, value in obs.items() if key != "_frame"}
        if type(frame) is int and type(last_frame) is int:
            view["elapsed_frames"] = max(0, frame - last_frame)  # as the env adds it
        last_frame = frame
        move, button, _ = policy.act({**view, "hero": visible})
        _move(hero, obs, move, button, grid)
        counts["decisions"] += 1
        counts["exposed"] += any(shot.exposed(now, point(hero)) for shot in shots)
        counts["attack_presses"] += button == ATTACK
        counts["dashes"] += button == DASH
    return counts


def _bearing(origin, target):
    return math.degrees(math.atan2(-(target[1] - origin[1]), target[0] - origin[0])) % 360


def simulate_beam(frames, shots, policy_type, grid, *, spread=2.5, lag=0.1, recorded_cues=False,
                  frame_seconds=0.05):
    """Beam: closed loop from the pose start, Meg re-aiming at the simulated
    hero. Counts carry `cue` = 1 when the log shows the charge pose; without
    it, `recorded_cues` hides the pose instead of supplying it. Each
    decision is two bridge frames of `frame_seconds` of game time."""
    decision = 2 * frame_seconds
    first_shot = shots[0].time
    pose = None
    for now, obs in frames:
        if now > first_shot:
            break
        meg = _meg(obs)
        windup = (meg or {}).get("windup") or {}
        if windup.get("name") == "FuryBeamCharge" and first_shot - now < 1.0:
            pose = now - (windup.get("ago") or 0.0), obs
            break
    cue = pose is not None
    if pose is None:
        start = first_shot - BEAM_CHARGE
        pose = start, min(frames, key=lambda frame: abs(frame[0] - start))[1]
    start, pose_obs = pose
    meg_start = _meg(pose_obs)
    if meg_start is None:
        return Counter(cue=int(cue))
    origin = point(meg_start)
    hero = pose_obs["hero"].copy()
    aim = meg_start.get("angle") if meg_start.get("angle") is not None else _bearing(origin, point(hero))
    policy = policy_type()
    counts = Counter()
    projectiles = []
    fired = 0
    times = [frame[0] for frame in frames]
    index = 0
    elapsed = 0.0
    end = BEAM_CHARGE + BEAM_TICKS * BEAM_INTERVAL + TAIL[BEAM]
    history = []
    ticks = set()
    while elapsed < end:
        history.append((elapsed, point(hero)))
        if elapsed >= BEAM_CHARGE:
            aim = _bearing(origin, point(hero))  # she keeps turning to face him
        while fired < BEAM_TICKS and BEAM_CHARGE + BEAM_INTERVAL * fired <= elapsed + 1e-9:
            seen = next((at for when, at in reversed(history) if when <= elapsed - lag + 1e-9), history[0][1])
            target = _bearing(origin, seen)
            age = elapsed - BEAM_CHARGE - BEAM_INTERVAL * fired
            for spoke in range(-2, 3):
                for edge in ((-spread, spread) if spread else (0.0,)):
                    ray = math.radians(target + 35 * spoke + edge)
                    ux, uy = math.cos(ray), -math.sin(ray)
                    reach = BEAM_BARREL + BEAM_SPEED * age
                    projectiles.append([origin[0] + reach * ux, origin[1] + reach * uy, ux, uy, reach, fired])
            fired += 1
        # Recorded context (other enemies, HUD, doors) at the same moment.
        while index + 1 < len(times) and times[index + 1] <= start + elapsed:
            index += 1
        obs = frames[index][1]
        # Meg is rooted: keep her in view even where the recorded fight
        # ended inside the window (the recorded hero died).
        windup = ({"name": "FuryBeamCharge", "ago": round(elapsed, 3), "kind": "pose"}
                  if elapsed < BEAM_CHARGE and (cue or not recorded_cues) else None)
        meg = {**(_meg(obs) or meg_start), "x": origin[0], "y": origin[1], "angle": aim, "windup": windup}
        enemies = [meg, *(enemy for enemy in obs.get("enemies", []) if enemy.get("name") != "Harpy")]
        visible = {**obs["hero"], "x": hero["x"], "y": hero["y"], "angle": hero.get("angle", 0)}
        view = {key: value for key, value in obs.items() if key != "_frame"}
        if counts["decisions"]:
            view["elapsed_frames"] = 2  # as the env adds it
        move, button, _ = policy.act({**view, "hero": visible, "enemies": enemies})
        before = point(hero)
        _move(hero, obs, move, button, grid)
        after = point(hero)
        counts["decisions"] += 1
        counts["attack_presses"] += button == ATTACK
        counts["dashes"] += button == DASH
        for shot in list(projectiles):
            x0, y0 = shot[0], shot[1]
            shot[0] += BEAM_SPEED * decision * shot[2]
            shot[1] += BEAM_SPEED * decision * shot[3]
            shot[4] += BEAM_SPEED * decision
            for f in (0.0, 0.25, 0.5, 0.75, 1.0):
                at = before[0] + f * (after[0] - before[0]), before[1] + f * (after[1] - before[1])
                if math.dist(at, (x0 + f * (shot[0] - x0), y0 + f * (shot[1] - y0))) <= BEAM_HIT:
                    ticks.add(shot[5])
                    projectiles.remove(shot)
                    break
            else:
                if shot[4] > BEAM_RANGE:
                    projectiles.remove(shot)
        elapsed += decision
    counts["hits"] = len(ticks)  # each tick at most once in the volley
    counts["cue"] = int(cue)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("parent", type=Path)
    parser.add_argument("log", type=Path)
    parser.add_argument("--previous", type=Path, nargs="*", default=[],
                        help="other policy sources to compare, e.g. earlier rounds")
    parser.add_argument("--spread", type=float, default=2.5, help="beam spread half-angle, degrees")
    parser.add_argument("--lag", type=float, default=0.1, help="seconds between the hero's position and her aim")
    parser.add_argument("--frame-seconds", default="0.05",
                        help="game seconds per bridge frame in the closed-loop beam, or 'auto' to "
                             "measure each fight's from Meg's pose ages against the logged frames")
    parser.add_argument("--recorded-cues", action="store_true",
                        help="beam groups without a recorded charge pose get no pose")
    args = parser.parse_args()
    policies = {"parent": load_policy(args.parent, "parent_meg_heuristic")}
    for number, path in enumerate(args.previous, start=1):
        policies[f"prev{number}"] = load_policy(path, f"previous_meg_heuristic_{number}")
    policies["updated"] = HeuristicPolicy
    policies.update(CONTROLS)
    grid = planner.load("A_Boss01")
    if grid is None:
        parser.error("prepare runtime/geometry/A_Boss01.json before replay")
    totals = {weapon: {label: Counter() for label in policies} for weapon in LEAD}
    split = {cue: {label: Counter() for label in policies} for cue in (1, 0)}
    windows, cue_groups = Counter(), Counter()
    seconds_per_frame = []
    for frames, by_weapon in fights(args.log):
        frame_seconds = (measured_frame_seconds(frames) if args.frame_seconds == "auto"
                         else float(args.frame_seconds))
        seconds_per_frame.append(frame_seconds)
        for weapon, shots in by_weapon.items():
            for group in volleys(weapon, shots):
                windows[weapon] += 1
                for label, policy in policies.items():
                    if weapon == BEAM:
                        counts = simulate_beam(frames, group, policy, grid, spread=args.spread, lag=args.lag,
                                               recorded_cues=args.recorded_cues, frame_seconds=frame_seconds)
                        split[counts["cue"]][label].update(counts)
                        if label == "parent":
                            cue_groups[counts["cue"]] += 1
                    else:
                        counts = simulate(frames, group, weapon, policy, grid)
                    totals[weapon][label].update(counts)
    print("seconds per frame by fight: " + ", ".join(f"{value:.4f}" for value in seconds_per_frame))
    for weapon, rows in totals.items():
        damage = "hits" if weapon == BEAM else "exposed"
        model = f"closed loop, spread {args.spread}, lag {args.lag}" if weapon == BEAM else "recorded lanes"
        print(f"{weapon}: {windows[weapon]} windows ({model})")
        for label, counts in rows.items():
            print(f"  {label:8s} decisions={counts['decisions']:5d} {damage}={counts[damage]:4d} "
                  f"attack_presses={counts['attack_presses']:4d} dashes={counts['dashes']:4d}")
        if weapon == BEAM:
            for cue, title in ((1, "with a recorded charge pose"),
                               (0, "without one (" + ("no pose" if args.recorded_cues else "pose supplied") + ")")):
                print(f"  {cue_groups[cue]} {BEAM} groups {title}:")
                for label, counts in split[cue].items():
                    print(f"    {label:8s} decisions={counts['decisions']:5d} hits={counts['hits']:4d} "
                          f"attack_presses={counts['attack_presses']:4d}")


if __name__ == "__main__":
    main()
