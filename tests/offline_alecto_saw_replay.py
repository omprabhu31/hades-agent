"""Compare main's and the current Alecto policy around her homing saw.

Usage: offline_alecto_saw_replay.py MAIN_HEURISTIC MAIN_CHECKOUT EXTRACT_DIR [EARLIER_HEURISTIC]

EARLIER_HEURISTIC, if given, is replayed as a third policy ("earlier",
e.g. an earlier round of the fix) beside main and the current tree ("fix").

Replays the recorded A_Boss02 fights of live071 to live074 with bridge obs
and elapsed frames only, as in offline_alecto_rage_replay.py.

Time. The policy's saw window runs on game time: its own clock, summed from
elapsed frames at the calibrated seconds per frame. The replay uses the
same clock (read from each replayed policy after every decision; main and
the fix share the code that advances it), so a decision is "in the window"
when its game time is within WINDOW s after a pose start, the game time of
the first decision that drew AlectoWhipShotCharge minus the pose's age.
Ledger hits and launches carry bridge wall time; each is mapped to game
time from the last decision before it, assuming game and wall time run at
the same rate between two decisions. The wall-time window of round 1 is
reported alongside for reference ("wall window").

Open loop: both policies see the same recorded obs at every matched
decision, and the hero never moves by the replayed actions. Each comparison
runs with stall inference on, as live, and off. With it on, a replayed walk
that the recorded hero did not make reads as a stall and blacklists that
heading, so the "off" run is the fairer measure of the policy's own choices.

Closed loop: from the policy's state at each pose start (stall inference
off), the decisions up to WINDOW s of game time later are replayed with the
hero moved by the policy's own actions: a walk carries it 540 units/s for
the game time to the next decision, a dash 300 units, and an attack or
special roots it. Alecto and every hazard stay as recorded. No collisions,
attack locks or invulnerability are modelled, and a route search pending
at the checkpoint restarts in the copy. Per window it counts radial
reversals (the distance to her changing sense by at least REVERSAL units
between two decisions), entries into reach (from at least 240 to under
240), idle and swing decisions within 240, and attack and cast presses.
Still decisions send no movement. Report both the number of windows with
a run of at least three consecutive non-rage still decisions and the number
of those runs. A decision inside the policy's rage hold breaks the run.

Dithering (100 round 3), per window over the closed-loop actions. A step
is moving when it sends a heading without a rooting attack or special.
"heading changes": consecutive moving steps with different headings.
"flips": A->B->A, three consecutive moving steps where the third repeats
the first and the second differs, by the angle between A and B (45 to 180
degrees). "saw/passthrough 180 flips": 180-degree flips in which the
middle step came from the saw walk and an end step did not, or the other
way round (the decision is tagged by whether `_alecto_saw_walk` changed
the action; a baseline without a saw walk tags every step as passthrough).
"orbit-side flips": the recorded orbit side changing to the other side.

Scoring only: the info ledger. A saw is "alive by ledger" for its 12 s
fuse after each launch in info.shots, and the saw hits are info.heroDamage
rows from HarpyWhipShot or HarpyWhipShotRage. For each hit the decisions of
the previous second (game time) are checked for a change, and the last
changed pair is labelled by state (attack, dash, walk or idle).
"""
from bisect import bisect_right
from collections import Counter
from copy import deepcopy
import json
import math
from pathlib import Path
import sys

from offline_alecto_rage_replay import RUNS, observations
from offline_tisiphone_replay import fury, info, live_actions, load_policy, point

from agent.env.actions import AIM_SECTORS, ATTACK, CAST, DASH, SPECIAL
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy, UnstickPolicy

SAW_POSE = "AlectoWhipShotCharge"
WINDOW = 4.0
FUSE = 12.0
REACH = 240.0  # the sword's attack range in HeuristicConfig
HIT_LOOKBACK = 1.0
HERO_SPEED = 540.0
DASH_DISTANCE = 300.0
REVERSAL = 10.0


def state(action):
    move, button, _ = action
    if button in (ATTACK, SPECIAL):
        return "attack"
    if button == DASH:
        return "dash"
    return "walk" if move else "idle"


def ledger_events(frames):
    """Wall times of saw launches and saw hits, and the wall-time poses."""
    launches, hits, wall_poses, seen = [], [], [], set()
    previous = None
    for row in frames:
        windup = ((fury(row, "Harpy2") or {}).get("windup") or {})
        pose = windup.get("name")
        if pose == SAW_POSE and previous != SAW_POSE:
            wall_poses.append(row["t"] - (windup.get("ago") or 0))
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
    return wall_poses, launches, hits


def game_poses(samples, clock):
    """Game-time pose starts and the decision index that first drew each."""
    starts, previous = [], None
    for index, obs in enumerate(samples):
        enemy = next((unit for unit in obs.get("enemies") or () if unit.get("name") == "Harpy2"), None)
        windup = (enemy or {}).get("windup") or {}
        pose = windup.get("name")
        if pose == SAW_POSE and previous != SAW_POSE:
            starts.append((clock[index] - (windup.get("ago") or 0.0), index))
        previous = pose
    return starts


def to_game(wall, times, clock):
    j = max(0, bisect_right(times, wall) - 1)
    return clock[j] + (wall - times[j])


def tag_saw_walk(policy_class):
    """Mark each decision by whether the saw walk changed its action."""
    original = getattr(policy_class, "_alecto_saw_walk", None)
    if original is None or getattr(original, "tagged", False):
        return

    def wrapped(self, action, *args, **kwargs):
        result = original(self, action, *args, **kwargs)
        self._replay_saw_took = tuple(result) != tuple(action)
        return result

    wrapped.tagged = True
    policy_class._alecto_saw_walk = wrapped


def dithering(steps, totals):
    """Heading changes, A->B->A flips by angle and saw/passthrough flips.

    `steps` holds (move or 0 when not moving, saw tag, orbit side)."""
    for (a, _, _), (b, _, _) in zip(steps, steps[1:]):
        totals["heading changes"] += bool(a and b and a != b)
    for (a, ta, _), (b, tb, _), (c, tc, _) in zip(steps, steps[1:], steps[2:]):
        if not (a and b and c) or a != c or a == b:
            continue
        sectors = (b - a) % AIM_SECTORS
        angle = round(min(sectors, AIM_SECTORS - sectors) * 360 / AIM_SECTORS)
        totals["flips"] += 1
        totals[f"flips {angle:03d} deg"] += 1
        if angle == 180 and (tb != ta or tb != tc):
            totals["saw/passthrough 180 flips"] += 1
    last = 0
    for _, _, side in steps:
        if side:
            totals["orbit-side flips"] += bool(last) and side != last
            last = side


def clone(policy, grid):
    """Copy a policy, sharing the room grid. A route search still pending
    in the combat approach is a generator, which cannot be copied; the copy
    starts with none pending and plans afresh."""
    return deepcopy(policy, {id(grid): grid, id(policy.base._combat_approach._pending_plans): {}})


def replay(policy_class, samples, infer_stalls, checkpoint_at=(), grid=None):
    policy = UnstickPolicy(policy_class(infer_stalls=infer_stalls))
    actions, clock, checkpoints = [], [], {}
    for index, obs in enumerate(samples):
        if index in checkpoint_at:
            checkpoints[index] = clone(policy, grid)
        actions.append(tuple(map(int, policy.act(obs))))
        clock.append(policy.base._game_now)
    return actions, clock, checkpoints


def step(position, action, seconds):
    move, button, _ = action
    if not move or button in (ATTACK, SPECIAL):
        return position
    dx, dy = combat_direction(move - 1)
    stride = DASH_DISTANCE if button == DASH else HERO_SPEED * seconds
    return position[0] + dx * stride, position[1] + dy * stride


def closed_loop(checkpoint, samples, clock, first, start, grid, totals):
    policy = clone(checkpoint, grid)
    position = point(samples[first]["hero"])
    distances, steps = [], []
    non_rage_streak = 0
    window_has_streak = False
    for index in range(first, len(samples)):
        if clock[index] - start > WINDOW:
            break
        obs = samples[index]
        obs = {**obs, "hero": {**obs["hero"], "x": position[0], "y": position[1]}}
        policy.base._replay_saw_took = False
        action = tuple(map(int, policy.act(obs)))
        boss = next((unit for unit in obs.get("enemies") or () if unit.get("name") == "Harpy2"), None)
        distance = math.dist(position, point(boss)) if boss is not None else None
        kind = state(action)
        moving = action[0] if action[0] and action[1] not in (ATTACK, SPECIAL) else 0
        steps.append((moving, policy.base._replay_saw_took, getattr(policy.base, "_alecto_saw_side", 0)))
        totals["decisions"] += 1
        still = action[0] == 0
        totals["still decisions"] += still
        raging = policy.base._game_now < policy.base._alecto_rage_until
        non_rage_streak = non_rage_streak + 1 if still and not raging else 0
        if non_rage_streak == 3:
            totals["non-rage still streaks of 3+"] += 1
            window_has_streak = True
        totals["attack presses"] += kind == "attack"
        totals["cast presses"] += action[1] == CAST
        if distance is not None:
            distances.append(distance)
            totals[f"idle within {REACH:.0f}"] += kind == "idle" and distance < REACH
            totals[f"swing within {REACH:.0f}"] += kind == "attack" and distance < REACH
        seconds = clock[index + 1] - clock[index] if index + 1 < len(clock) else 0.1
        position = step(position, action, seconds)
    totals["windows with non-rage still streaks of 3+"] += window_has_streak
    dithering(steps, totals)
    sense = 0
    for before, after in zip(distances, distances[1:]):
        totals[f"entries into {REACH:.0f}"] += before >= REACH > after
        change = after - before
        if abs(change) >= REVERSAL:
            new = 1 if change > 0 else -1
            totals["radial reversals"] += bool(sense) and new != sense
            sense = new
    if distances:
        totals["windows"] += 1
        totals["distance sum"] += round(sum(distances))
        totals["distance samples"] += len(distances)


def main(baseline, checkout, extracts, earlier=None):
    main_policy = load_policy(baseline, "agent.policy.before_saw_walk")
    load = planner.load
    planner.load = lambda room: load(room, checkout / "runtime" / "geometry")
    policies = {"main": main_policy}
    if earlier is not None:
        policies["earlier"] = load_policy(earlier, "agent.policy.earlier_saw_walk")
    policies["fix"] = HeuristicPolicy
    for policy_class in policies.values():
        tag_saw_walk(policy_class)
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
        wall_poses, launches, hits = ledger_events(frames)
        # Keep the room grid shared, as between live decisions (as in the
        # rage replay: a cloned grid loses the remembered map alignment).
        grid = planner.load("A_Boss02")
        for infer_stalls in (True, False):
            mode = "stalls on" if infer_stalls else "stalls off"
            results, clocks, checkpoints = {}, {}, {}
            for name, policy_class in policies.items():
                if infer_stalls:
                    results[name], clocks[name], _ = replay(policy_class, samples, True)
                    continue
                # The pose indices come from the policy's own clock, which
                # does not depend on its actions; a first pass finds them.
                _, clock, _ = replay(policy_class, samples, False)
                indices = {index for _, index in game_poses(samples, clock)}
                results[name], clocks[name], checkpoints[name] = replay(
                    policy_class, samples, False, indices, grid)
            if any(clocks[name] != clocks["fix"] for name in policies):
                raise ValueError(f"Game clocks differ in {path.name}")
            clock = clocks["fix"]
            starts = game_poses(samples, clock)
            score(path.stem, mode, actions, samples, results, clock, starts, wall_poses, launches, hits,
                  overall, transitions)
            if not infer_stalls:
                for name in policies:
                    totals = Counter()
                    for start, first in starts:
                        closed_loop(checkpoints[name][first], samples, clock, first, start, grid, totals)
                    overall.update({f"closed {name} {key}": value for key, value in totals.items()})
                    print(path.stem, "closed", name, dict(sorted(totals.items())), flush=True)
    for key, value in sorted(overall.items()):
        print(f"{key}: {value}")
    for name in policies:
        samples = overall[f"closed {name} distance samples"]
        if samples:
            print(f"closed {name} mean distance: {overall[f'closed {name} distance sum'] / samples:.0f}")
    for key, value in sorted(transitions.items()):
        print(f"hit transition (main -> policy, last changed decision), {key}: {value}")


def score(label, mode, actions, samples, results, clock, starts, wall_poses, launches, hits, overall,
          transitions):
    times = [row["t"] for row, _ in actions]
    launch_game = [to_game(t, times, clock) for t in launches]
    totals = Counter(decisions=len(actions), poses=len(starts), launches=len(launches), hits=len(hits),
                     **{"hit raw": sum(amount for _, amount in hits)})
    for index, (row, _) in enumerate(actions):
        g = clock[index]
        window = any(0 <= g - start <= WINDOW for start, _ in starts)
        wall_window = any(0 <= times[index] - start <= WINDOW for start in wall_poses)
        alive = any(0 <= g - launch <= FUSE for launch in launch_game)
        boss = fury(row, "Harpy2")
        near = boss is not None and math.dist(point(boss), point(samples[index]["hero"])) < REACH
        totals["window decisions"] += window
        totals["wall window decisions"] += wall_window
        totals["ledger alive decisions"] += alive
        for name in results:
            if name == "main":
                continue
            changed = results[name][index] != results["main"][index]
            prefix = "" if name == "fix" else f"{name} "
            totals[f"{prefix}changed"] += changed
            totals[f"{prefix}changed in window"] += changed and window
            totals[f"{prefix}changed in wall window"] += changed and wall_window
        for name in results:
            action = results[name][index]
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
        g = to_game(t, times, clock)
        last = [j for j, when in enumerate(clock) if g - HIT_LOOKBACK <= when <= g]
        totals["hits in window"] += any(0 <= g - start <= WINDOW for start, _ in starts)
        for name in results:
            if name == "main":
                continue
            prefix = "" if name == "fix" else f"{name} "
            changed = [j for j in last if results["main"][j] != results[name][j]]
            if changed:
                totals[f"{prefix}hits with a changed decision in the last 1 s"] += 1
                totals[f"{prefix}raw of those hits"] += amount
                j = changed[-1]
                transitions[f"{mode}: {prefix}{state(results['main'][j])} -> {state(results[name][j])}"] += 1
    overall.update({f"{mode} {key}": value for key, value in totals.items()})
    print(label, mode, dict(sorted(totals.items())), flush=True)


if __name__ == "__main__":
    if len(sys.argv) not in (4, 5):
        sys.exit(__doc__)
    main(*map(Path, sys.argv[1:]))
