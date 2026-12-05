"""Audit the five post-058 Alecto fights and replay their recorded decisions.

Pass the pre-change heuristic source and the main checkout directory. Only
bridge obs and elapsed frame differences reach the policies. The hit and
warning ledgers annotate recorded damage downstream of the policy.
"""
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import datetime
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.env.actions import ATTACK, DASH, SPECIAL
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy, UnstickPolicy
from offline_ranged_replay import load_policy


RUNS = (
    ("058", "20261205T065224Z-heuristic-live058b", (35, 58, 82)),
    ("059", "20261205T095423Z-heuristic-live059", (75, 87)),
)
POSES = {
    "HarpyBuildRageBlast": "AlectoRageBuild_Start",
    "HarpyLungeAlecto": "Fury2LungeCharge",
    "HarpyLungeRageBeamAlecto": "Fury2LungeCharge",
    "HarpyWhipArc": "Fury2BeamCharge",
    "HarpyWhipRageBeam": "Fury2BeamCharge",
    "HarpyWhipShot": "AlectoWhipShotCharge",
    "HarpyWhipShotRage": "AlectoWhipShotCharge",
}


def boss(row):
    return next((enemy for enemy in row["d"]["obs"].get("enemies", ())
                 if enemy["name"] == "Harpy2"), {})


def info(row):
    ledger = row["d"]["info"]
    return ledger if isinstance(ledger, dict) else {}


def point(unit):
    return unit["x"], unit["y"]


def fights(path):
    frames = []
    with path.open("rb") as log:
        for line in log:
            if b'"A_Boss02"' not in line:
                continue
            row = json.loads(line)
            if row["k"] != "obs" or row["d"]["obs"].get("room", {}).get("name") != "A_Boss02":
                continue
            if frames and row["t"] - frames[-1]["t"] > 10:
                yield frames
                frames = []
            frames.append(row)
    if frames:
        yield frames


def live_actions(path, frames):
    indexed = {row["f"]: row for row in frames}
    with path.open() as log:
        for line in log:
            action = json.loads(line)
            row = indexed.get(action.get("frame"))
            if row and action["event"] == "action":
                if abs(datetime.fromisoformat(action["time"]).timestamp() - row["t"]) < 1:
                    yield row, action


def recent_cue(frames, index, weapon):
    # Use up to 12 game seconds for a possible saw launch, 3.5 s
    # for rage follow-ups, and a short window for the other attacks.
    pose = POSES.get(weapon)
    window = 240 if "WhipShot" in weapon else 70 if weapon == "HarpyBuildRageBlast" else 20
    for row in reversed(frames[max(0, index - window):index]):
        obs = row["d"]["obs"]
        if pose and (boss(row).get("windup") or {}).get("name") == pose:
            return f"{pose}@{row['f']}"
        if "LightningChase" in weapon:
            x, y = point(obs["hero"])
            if any(w["kind"] == "HarpyLightningAlecto"
                   and math.hypot(w["x"] - x, 2 * (w["y"] - y)) < 330
                   for w in info(row).get("groundWarnings", ())):
                return f"decal-ledger@{row['f']}"
        if weapon in {"SpikeTrapWeapon", "PunchingBagUnitWeapon"}:
            x, y = point(obs["hero"])
            units = obs.get("traps", ()) if weapon == "SpikeTrapWeapon" else obs.get("enemies", ())
            names = {"SpikeTrap", "SpikeTrapWeapon"} if weapon == "SpikeTrapWeapon" else {"PunchingBagUnit"}
            for unit in units:
                if unit["name"] in names and math.dist((x, y), point(unit)) < 265:
                    windup = (unit.get("windup") or {}).get("name")
                    return f"{windup or unit['name']}@{row['f']}"
    return "-"


def audit(frames, actions):
    """Print each hit with its source, prior input and nearest relevant cue."""
    seen = Counter()
    causes = Counter()
    decision_frames = [row["f"] for row, _ in actions]
    hits = defaultdict(list)
    for index, row in enumerate(frames):
        occurrence = Counter()
        for hit in info(row).get("heroDamage", ()):
            key = tuple(sorted(hit.items()))
            occurrence[key] += 1
            if occurrence[key] <= seen[key]:
                continue
            seen[key] = occurrence[key]
            decision = bisect_left(decision_frames, row["f"]) - 1
            if decision < 0:
                continue
            prior, action = actions[decision]
            weapon = hit["weapon"]
            cue = recent_cue(frames, index, weapon)
            displacement = math.dist(point(prior["d"]["obs"]["hero"]), point(row["d"]["obs"]["hero"]))
            print(row["f"], weapon, hit["amount"], hit["hpAfter"], prior["f"],
                  action["movement"], ",".join(action["buttons"]) or "-", round(displacement, 1), cue)
            hits[prior["f"]].append(weapon)
            causes[weapon] += hit["amount"]
    return hits, causes


def replay(policy_class, actions, hits):
    policy = UnstickPolicy(policy_class())
    counts = Counter()
    previous = None
    for row, _ in actions:
        obs = dict(row["d"]["obs"])
        if previous is not None:
            obs["elapsed_frames"] = row["f"] - previous
        previous = row["f"]
        move, button, _ = map(int, policy.act(obs))
        counts["attack"] += button == ATTACK
        counts["dash"] += button == DASH
        counts["reflex"] += policy.reflex_movement
        wounds = hits.get(row["f"], ())
        counts["hit_stationary_or_swing"] += bool(wounds) and (not move or button in (ATTACK, SPECIAL))
        if "HarpyBuildRageBlast" in wounds and boss(row):
            x, y = point(obs["hero"])
            centre = point(boss(row))
            distance = math.dist((x, y), centre)
            dx, dy = combat_direction(move - 1) if move else (0, 0)
            # Common comparison stride for both policies. Score progress
            # away from Alecto, not hitbox clearance or invulnerability.
            stride = 245 if button == DASH else 54
            no_escape = (button in (ATTACK, SPECIAL)
                         or math.dist((x + dx * stride, y + dy * stride), centre) <= distance)
            counts["rage_close_without_escape"] += distance < 235 and no_escape
    return dict(counts)


def main(baseline, checkout):
    old_policy = load_policy(baseline, "agent.policy.before_alecto_round2")
    runtime = checkout / "runtime"
    load = planner.load
    planner.load = lambda room: load(room, runtime / "geometry")
    for session, run, episodes in RUNS:
        for episode, frames in zip(episodes, fights(runtime / "logs" / f"session{session}.jsonl"), strict=True):
            death = next(i for i, row in enumerate(frames) if row["d"]["obs"]["hero"].get("dead"))
            frames = frames[:death + 1]
            actions = list(live_actions(checkout / "runs" / run / "inputs.jsonl", frames))
            print(f"session{session} episode {episode}, death {frames[-1]['f']}, "
                  f"boss HP fraction {(boss(frames[-1]) or boss(frames[-2])).get('hpFrac')}")
            print("hit_frame weapon raw hp_after decision_frame move buttons displacement preceding_cue")
            hits, causes = audit(frames, actions)
            print("raw damage", dict(causes))
            print("live", len(actions), dict(Counter(b for _, a in actions for b in a["buttons"])))
            print("before", replay(old_policy, actions, hits))
            print("after ", replay(HeuristicPolicy, actions, hits))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(f"Usage: {sys.argv[0]} BASELINE_HEURISTIC.py MAIN_CHECKOUT")
    main(Path(sys.argv[1]), Path(sys.argv[2]))
