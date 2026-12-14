"""Compare main's and the current Alecto policy around her homing saw.

Usage: offline_alecto_saw_replay.py MAIN_HEURISTIC MAIN_CHECKOUT EXTRACT_DIR

Open loop over the recorded A_Boss02 fights of live071 to live074: both
policies see the same recorded obs at every matched decision (bridge obs
and elapsed frames only, as in offline_alecto_rage_replay.py), and their
actions are compared. The hero never moves by the replayed actions, so
later decisions are not affected by earlier changes. Each comparison runs
twice: with stall inference on, as live, and off. With it on, a replayed
walk that the recorded (live, often idle) hero did not make reads as a
stall and blacklists that heading, so the "off" run is the fairer measure
of the policy's own choices.

A saw "may be alive" for WINDOW s after the AlectoWhipShotCharge pose was
first drawn (frame time minus the pose's age). The info ledger is used only
to score: a saw is "alive by ledger" for its 12 s fuse after each launch in
info.shots, and the saw hits are info.heroDamage rows from HarpyWhipShot or
HarpyWhipShotRage. For each hit the decisions of the previous second are
checked for a change, and the last changed pair is labelled by state
(attack, dash, walk or idle).
"""
from collections import Counter
import json
import math
from pathlib import Path
import sys

from offline_alecto_rage_replay import RUNS, observations
from offline_tisiphone_replay import fury, info, live_actions, load_policy, point

from agent.env.actions import ATTACK, DASH, SPECIAL
from agent.macro import planner
from agent.policy import HeuristicPolicy, UnstickPolicy

SAW_POSE = "AlectoWhipShotCharge"
WINDOW = 4.0
FUSE = 12.0
REACH = 240.0  # the sword's attack range in HeuristicConfig
HIT_LOOKBACK = 1.0


def state(action):
    move, button, _ = action
    if button in (ATTACK, SPECIAL):
        return "attack"
    if button == DASH:
        return "dash"
    return "walk" if move else "idle"


def saw_events(frames):
    poses, launches, hits, seen = [], [], [], set()
    previous = None
    for row in frames:
        windup = ((fury(row, "Harpy2") or {}).get("windup") or {})
        pose = windup.get("name")
        if pose == SAW_POSE and previous != SAW_POSE:
            poses.append(row["t"] - (windup.get("ago") or 0))
        previous = pose
        ledger = info(row)
        for shot in ledger.get("shots", ()):
            if "WhipShot" in (shot.get("name") or ""):
                key = shot.get("name"), shot.get("x"), shot.get("y"), shot.get("angle")
                if key not in seen:
                    seen.add(key)
                    launches.append(row["t"] - (shot.get("age") or 0))
        for hit in ledger.get("heroDamage", ()):
            key = hit.get("t"), hit.get("weapon"), hit.get("amount"), hit.get("hpAfter")
            if key in seen:
                continue
            seen.add(key)
            if "WhipShot" in (hit.get("weapon") or ""):
                hits.append((row["t"], hit.get("amount") or 0))
    return poses, launches, hits


def replay(policy_class, samples, infer_stalls):
    policy = UnstickPolicy(policy_class(infer_stalls=infer_stalls))
    return [tuple(map(int, policy.act(obs))) for obs in samples]


def main(baseline, checkout, extracts):
    main_policy = load_policy(baseline, "agent.policy.before_saw_walk")
    load = planner.load
    planner.load = lambda room: load(room, checkout / "runtime" / "geometry")
    overall = Counter()
    transitions = Counter()
    for path in sorted(extracts.glob("b02_*.jsonl")):
        run = RUNS.get(path.stem.split("_")[1])
        if run is None:
            continue
        with path.open() as stream:
            frames = [json.loads(line) for line in stream]
        actions = live_actions([checkout / "runs" / run / "inputs.jsonl"], frames)
        if not actions:
            raise ValueError(f"No matched actions for {path.name}")
        samples = list(observations(actions))
        poses, launches, hits = saw_events(frames)
        for infer_stalls in (True, False):
            mode = "stalls on" if infer_stalls else "stalls off"
            results = {"main": replay(main_policy, samples, infer_stalls),
                       "fix": replay(HeuristicPolicy, samples, infer_stalls)}
            score(path.stem, mode, actions, samples, results, poses, launches, hits, overall, transitions)
    for key, value in sorted(overall.items()):
        print(f"{key}: {value}")
    for key, value in sorted(transitions.items()):
        print(f"hit transition (main -> fix, last changed decision), {key}: {value}")


def score(label, mode, actions, samples, results, poses, launches, hits, overall, transitions):
    times = [row["t"] for row, _ in actions]
    totals = Counter(decisions=len(actions), poses=len(poses), launches=len(launches), hits=len(hits),
                     **{"hit raw": sum(amount for _, amount in hits)})
    for index, (row, _) in enumerate(actions):
        t = times[index]
        window = any(0 <= t - start <= WINDOW for start in poses)
        alive = any(0 <= t - launch <= FUSE for launch in launches)
        boss = fury(row, "Harpy2")
        near = boss is not None and math.dist(point(boss), point(samples[index]["hero"])) < REACH
        totals["window decisions"] += window
        totals["ledger alive decisions"] += alive
        pair = results["main"][index], results["fix"][index]
        changed = pair[0] != pair[1]
        totals["changed"] += changed
        totals["changed in window"] += changed and window
        for name, action in zip(("main", "fix"), pair):
            kind = state(action)
            totals[f"{name} attack presses"] += kind == "attack"
            totals[f"{name} attack presses in window"] += kind == "attack" and window
            totals[f"{name} idle in window"] += kind == "idle" and window
            totals[f"{name} idle within {REACH:.0f} in window"] += kind == "idle" and window and near
            totals[f"{name} swing within {REACH:.0f} in window"] += kind == "attack" and window and near
            totals[f"{name} idle or swing within {REACH:.0f}, ledger alive"] += (
                kind in ("idle", "attack") and alive and near)
            totals[f"{name} idle, ledger alive"] += kind == "idle" and alive
    for t, amount in hits:
        last = [j for j, when in enumerate(times) if t - HIT_LOOKBACK <= when <= t]
        in_window = any(0 <= t - start <= WINDOW for start in poses)
        totals["hits in window"] += in_window
        changed = [j for j in last if results["main"][j] != results["fix"][j]]
        if changed:
            totals["hits with a changed decision in the last 1 s"] += 1
            totals["raw of those hits"] += amount
            j = changed[-1]
            transitions[f"{mode}: {state(results['main'][j])} -> {state(results['fix'][j])}"] += 1
    overall.update({f"{mode} {key}": value for key, value in totals.items()})
    print(label, mode, dict(sorted(totals.items())), flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*map(Path, sys.argv[1:]))
