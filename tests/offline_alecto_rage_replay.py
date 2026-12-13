"""Compare three Alecto policies on recorded fights.

Usage: offline_alecto_rage_replay.py MAIN ROUND1 MAIN_CHECKOUT EXTRACT_DIR TRACE
Open loop records each policy's action at the observed hero position, then
projects the actions during each volley flight. Closed loop starts each
volley from the same recorded position, then feeds projected hero positions
back to the policy over the flight. Both use the recorded boss and hazards,
fire-time spokes, and nominal strides, without modelling collisions, attack
locks or invulnerability. Closed-loop decision counts are per volley window,
so overlapping windows can repeat decisions.
"""
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
import json
import math
from pathlib import Path
import sys

from offline_tisiphone_replay import live_actions, load_policy, point, fury, info

from agent.env.actions import ATTACK, BUTTONS, DASH, MOVEMENTS
from agent.env.lightning import visible_lightning
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy, UnstickPolicy


RUNS = {
    "live071b": "20261207T041858Z-heuristic-live071",
    "live072": "20261212T035134Z-heuristic-live072",
    "live073": "20261212T110828Z-heuristic-live073",
    "074": "20261213T085731Z-heuristic-live074",
}
BUILD = "AlectoRageBuild_Start"
RELEASES = {
    "AlectoWhipShotCharge": "saw",
    "Fury2LungeCharge": "lunge",
    "Fury2BeamCharge": "whip",
}
MARGIN = 45


def project(position, action):
    move, button, _ = action
    if not move:
        return position
    dx, dy = combat_direction(move - 1)
    stride = 300 if button == DASH else 54
    return position[0] + dx * stride, position[1] + dy * stride


def lateral(position, origin, angle):
    dx, dy = position[0] - origin[0], position[1] - origin[1]
    bearing = math.degrees(math.atan2(-dy, dx))
    off = (bearing - angle + 18) % 36 - 18
    return math.hypot(dx, dy) * abs(math.sin(math.radians(off)))


@dataclass
class Volley:
    first: int
    stop: int
    origin: tuple
    angle: float
    recorded_arrival: tuple


def volleys(frames, actions):
    starts = []
    previous_pose = None
    for row in frames:
        boss = fury(row, "Harpy2")
        windup = (boss or {}).get("windup") or {}
        pose = windup.get("name")
        if pose == BUILD and previous_pose != BUILD:
            starts.append(row["t"] - (windup.get("ago") or 0))
        previous_pose = pose
    times = [row["t"] for row, _ in actions]
    for start in starts:
        for index in range(5):
            fire = start + 0.75 * index
            fire_row = min(frames, key=lambda row: abs(row["t"] - fire))
            boss = fury(fire_row, "Harpy2")
            if not boss or boss.get("angle") is None:
                continue
            origin = point(boss)
            hero = point(fire_row["d"]["obs"]["hero"])
            arrival = fire + max(0, math.dist(hero, origin) - 20) / 800
            nearest = min(frames, key=lambda row: abs(row["t"] - arrival))
            first = min(range(len(times)), key=lambda j: abs(times[j] - fire))
            stop = first
            while stop < len(times) and times[stop] <= arrival:
                stop += 1
            yield Volley(first, stop, origin, boss["angle"], point(nearest["d"]["obs"]["hero"]))


def observations(actions):
    previous_frame = None
    for row, _ in actions:
        obs = dict(row["d"]["obs"])
        obs.pop("groundWarnings", None)
        lightning = visible_lightning(info(row).get("groundWarnings"), obs["hero"])
        if lightning:
            obs["groundWarnings"] = lightning
        if previous_frame is not None:
            obs["elapsed_frames"] = row["f"] - previous_frame
        previous_frame = row["f"]
        yield obs


def score(base, action, obs, release, totals):
    held = base._game_now < base._alecto_rage_until
    totals["decisions"] += 1
    totals["hold decisions"] += held
    move, button, _ = action
    totals[f"attack {'hold' if held else 'outside'}"] += button == ATTACK
    if not held:
        return
    totals["stand still"] += not move
    pos = point(obs["hero"])
    end = project(pos, action)
    zones = [("lightning", zone) for zone in base._lightning_zones]
    if release and base._alecto_release:
        zones.append((release, base._alecto_release[0]))
    for kind, zone in zones:
        totals[f"{kind} hold step exposure"] += zone.clearance(pos, end) < 1
        totals[f"{kind} hold endpoint exposure"] += zone.clearance(end, end) < 1


def trace_step(trace, label, frame, name, base, action, obs, boss):
    if base._game_now >= base._alecto_rage_until:
        return
    # Main has no spoke guard. Its gap column is a reference against the
    # current observed pose. The other two use their actual stored zones.
    zone = getattr(base, "_alecto_rage_spokes", None)
    pos = point(obs["hero"])
    end = project(pos, action)
    origin = angle = gap = end_gap = None
    if zone is not None:
        nx, ny = zone.normals[0]
        origin, angle = zone.origin, math.degrees(math.atan2(nx, ny)) % 360
        gap = zone.clearance(pos, pos) * zone.margin
        end_gap = zone.clearance(end, end) * zone.margin
    elif name == "main" and boss and boss.get("angle") is not None:
        origin, angle = point(boss), boss["angle"]
        gap, end_gap = lateral(pos, origin, angle), lateral(end, origin, angle)
    move, button, aim = action
    ends_in_gap = None if end_gap is None else end_gap >= MARGIN
    if gap is not None and not math.isfinite(gap):
        gap = None
    if end_gap is not None and not math.isfinite(end_gap):
        end_gap = None
    trace.write(json.dumps({
        "fight": label, "frame": frame, "policy": name, "heading": MOVEMENTS[move],
        "button": BUTTONS[button], "aim_sector": aim, "endpoint": end, "start_gap": gap,
        "end_gap": end_gap, "ends_in_gap": ends_in_gap,
        "spoke_origin": origin, "spoke_angle": angle,
    }) + "\n")


def run_policy(policy_class, samples, releases, windows, *, closed, trace, label, name):
    policy = UnstickPolicy(policy_class(infer_stalls=not closed))
    totals = Counter()
    actions = []
    holds = []
    checkpoints = {}
    first_indices = {volley.first for volley in windows}
    # Keep the room grid shared, as it is between live decisions. Cloning it
    # duplicates the terrain raster and loses the remembered map alignment.
    grid = planner.load("A_Boss02") if closed else None
    for index, (frame, obs, boss) in enumerate(samples):
        if closed and index in first_indices:
            checkpoints[index] = deepcopy(policy, {id(grid): grid})
        action = tuple(map(int, policy.act(obs)))
        actions.append(action)
        if not closed:
            holds.append(policy.base._game_now < policy.base._alecto_rage_until)
            score(policy.base, action, obs, releases[index], totals)
            trace_step(trace, label, frame, name, policy.base, action, obs, boss)

    rollouts = []
    for volley in windows:
        pos = point(samples[volley.first][1]["hero"])
        window_actions = []
        if closed:
            rolling = deepcopy(checkpoints[volley.first], {id(grid): grid})
        for index in range(volley.first, volley.stop):
            if closed:
                _, obs, _ = samples[index]
                obs = {**obs, "hero": {**obs["hero"], "x": pos[0], "y": pos[1]}}
                action = tuple(map(int, rolling.act(obs)))
                score(rolling.base, action, obs, releases[index], totals)
                holds.append(rolling.base._game_now < rolling.base._alecto_rage_until)
                window_actions.append(action)
            else:
                action = actions[index]
            pos = project(pos, action)
        rollouts.extend(window_actions)
        totals["projected arrival within 45"] += lateral(pos, volley.origin, volley.angle) < MARGIN
    return totals, rollouts if closed else actions, holds


def main(baseline, round1, checkout, extracts, trace_path):
    policies = {
        "main": load_policy(baseline, "agent.policy.before_rage_spokes"),
        "round1": load_policy(round1, "agent.policy.round1_rage_spokes"),
        "round2": HeuristicPolicy,
    }
    load = planner.load
    planner.load = lambda room: load(room, checkout / "runtime" / "geometry")
    overall = Counter()
    with trace_path.open("w") as trace:
        for path in sorted(extracts.glob("b02_*.jsonl")):
            run = RUNS.get(path.stem.split("_")[1])
            if run is None:
                continue
            with path.open() as stream:
                frames = [json.loads(line) for line in stream]
            actions = live_actions([checkout / "runs" / run / "inputs.jsonl"], frames)
            if not actions:
                raise ValueError(f"No matched actions for {path.name}")
            windows = list(volleys(frames, actions))
            totals = Counter(volleys=len(windows))
            totals["recorded arrival within 45"] = sum(
                lateral(volley.recorded_arrival, volley.origin, volley.angle) < MARGIN for volley in windows
            )
            samples = [(row["f"], obs, fury(row, "Harpy2"))
                       for (row, _), obs in zip(actions, observations(actions))]
            releases = []
            release = None
            for _, _, boss in samples:
                pose = ((boss or {}).get("windup") or {}).get("name")
                release = RELEASES.get(pose, release)
                releases.append(release)
            for mode in ("open", "closed"):
                results = {}
                holds = {}
                for name, policy_class in policies.items():
                    metrics, results[name], holds[name] = run_policy(
                        policy_class, samples, releases, windows, closed=mode == "closed",
                        trace=trace, label=path.stem, name=name,
                    )
                    totals.update({f"{mode} {name} {key}": value for key, value in metrics.items()})
                for a, b in (("main", "round1"), ("main", "round2"), ("round1", "round2")):
                    comparisons = list(zip(results[a], results[b], holds[a], strict=True))
                    totals[f"{mode} {a} vs {b} changed"] = sum(left != right for left, right, _ in comparisons)
                    totals[f"{mode} {a} vs {b} changed in hold"] = sum(
                        left != right and held for left, right, held in comparisons
                    )
            overall.update(totals)
            print(path.stem, dict(sorted(totals.items())), flush=True)
    for key, value in sorted(overall.items()):
        print(f"{key}: {value}")


if __name__ == "__main__":
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    main(*map(Path, sys.argv[1:]))
