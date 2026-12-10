"""Replay the session 071 Fury fights with and without drawn lightning circles.

Usage, from the repo root:

    python tests/offline_lightning_replay.py BASELINE_HEURISTIC.py MAIN_CHECKOUT [LOG RUN]...

BASELINE_HEURISTIC.py is the pre-091 heuristic source. The old policy sees the
recorded bridge obs, as it did live (no lightning rows). The new policy sees
the env's policy view: the same obs plus only the info.groundWarnings rows
that pass the visibility-age and camera gates (agent/env/lightning.py). The
hit ledger (info.heroDamage) is read only to label the windows here, offline.

For each recorded lightning hit, the striking row is the Fury lightning track
whose last sample is 0 to 3 observations before the hit and whose 300 by 150
ellipse held the hero (handoff 090). Over the decisions in the 0.75 s before
the hit it reports:

- open loop: whether any decision's step (a 54-unit walk pulse or a 300-unit
  dash, from the recorded position) starts inside the striking ellipse and
  ends outside it, and
  how many steps end further out than they start;
- projected: both policies are copied at the window's first decision and
  rerun on the recorded frames with the hero moved by their own decisions
  (walk at 540 units a second over the game time to the next decision, a
  dash as an instant 300-unit move; walls, sliding and dash invulnerability
  are not modelled), and the projected hero is tested against the striking
  ellipse at the hit.

Over every decision in the Fury fights it also counts decisions that differ,
and how many of those come with no gated row in the new view in the previous
0.75 s (changes away from lightning).
"""
from collections import Counter, defaultdict
from copy import deepcopy
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.env.actions import DASH
from agent.env.lightning import visible_lightning
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy, UnstickPolicy
from offline_ranged_replay import load_policy
from offline_tisiphone_replay import fights, hit_frames, info, live_actions, trim

DEFAULT_LOGS = (("live071b", ("20261207T041858Z-heuristic-live071",)),)
FURIES = {
    "A_Boss01": ("Megaera", "HarpyLightning", {"HarpyLightning"}),
    "A_Boss02": ("Alecto", "HarpyLightningAlecto", {"HarpyLightningChase", "HarpyLightningChaseRage"}),
    "A_Boss03": ("Tisiphone", "HarpyLightningTisiphone", {"HarpyLightningLine", "HarpyLightningCardinal"}),
}
FRAME_SECONDS = 0.05
WINDOW = 15  # 0.75 s, the fuse
HERO_SPEED = 540.0
STRIDES = {"walk": 54.0, "dash": 300.0}


def ellipse(centre, point):
    return math.hypot((point[0] - centre[0]) / 300.0, (point[1] - centre[1]) / 150.0)


def hero_of(row):
    hero = row["d"]["obs"]["hero"]
    return hero["x"], hero["y"]


def tracks(frames, kind):
    """Lightning tracks keyed by (x, y): list of (frame, age) samples."""
    found = defaultdict(list)
    for row in frames:
        for warning in info(row).get("groundWarnings", ()):
            if warning.get("kind") == kind:
                found[(warning["x"], warning["y"])].append((row["f"], warning["age"]))
    return found


def striking(hit, kind, frames, by_frame, rows_by_track):
    """The centre of the row that struck at frame `hit`, or None."""
    best = None
    for centre, samples in rows_by_track.items():
        last = [f for f, age in samples if hit - 3 <= f <= hit and age >= 0.6]
        if not last:
            continue
        f = max(last)
        row = by_frame.get(f)
        if row is None:
            continue
        distance = ellipse(centre, hero_of(row))
        if distance <= 1 and (best is None or distance < best[0]):
            best = distance, centre
    return None if best is None else best[1]


def view_of(row, previous, gated):
    obs = dict(row["d"]["obs"])
    obs.pop("groundWarnings", None)
    if previous is not None:
        obs["elapsed_frames"] = row["f"] - previous
    if gated:
        rows = visible_lightning(info(row).get("groundWarnings"), obs.get("hero"))
        if rows:
            obs["groundWarnings"] = rows
    return obs


def step_end(start, decision):
    move, button, _ = decision
    if not move:
        return start
    dx, dy = combat_direction(move - 1)
    stride = STRIDES["dash" if button == DASH else "walk"]
    return start[0] + dx * stride, start[1] + dy * stride


def replay(policy_class, actions, gated, starts):
    """Decisions on every matched frame, and copies of the policy just before
    each frame in `starts`."""
    policy = UnstickPolicy(policy_class())
    decisions, copies, previous = {}, {}, None
    for row, _ in actions:
        if row["f"] in starts:
            copies[row["f"]] = (deepcopy(policy), previous)
        decisions[row["f"]] = tuple(map(int, policy.act(view_of(row, previous, gated))))
        previous = row["f"]
    return decisions, copies


def project(copy, window_rows, hit_row, gated):
    """Rerun a policy copy on the window's frames with the hero moved by its
    own decisions; the projected hero position at the hit."""
    policy, previous = deepcopy(copy[0]), copy[1]
    position = hero_of(window_rows[0])
    for index, row in enumerate(window_rows):
        moved = deepcopy(row)
        moved["d"]["obs"]["hero"]["x"], moved["d"]["obs"]["hero"]["y"] = position
        move, button, _ = map(int, policy.act(view_of(moved, previous, gated)))
        previous = row["f"]
        following = window_rows[index + 1]["f"] if index + 1 < len(window_rows) else hit_row["f"]
        if move:
            dx, dy = combat_direction(move - 1)
            stride = STRIDES["dash"] if button == DASH else HERO_SPEED * (following - row["f"]) * FRAME_SECONDS
            position = position[0] + dx * stride, position[1] + dy * stride
    return position


def fight(label, room, frames, actions, old_class):
    name, kind, weapons = FURIES[room]
    by_frame = {row["f"]: row for row in frames}
    decided = {row["f"]: row for row, _ in actions}
    rows_by_track = tracks(frames, kind)
    hits = []
    for hit, weapon in hit_frames(frames):
        if weapon not in weapons:
            continue
        centre = striking(hit, kind, frames, by_frame, rows_by_track)
        window = sorted(f for f in decided if hit - WINDOW <= f < hit)
        hits.append((hit, weapon, centre, window))
    starts = {window[0] for _, _, centre, window in hits if centre is not None and window}
    old, old_copies = replay(old_class, actions, False, starts)
    new, new_copies = replay(HeuristicPolicy, actions, True, starts)

    counts = Counter()
    for hit, weapon, centre, window in hits:
        counts["hits"] += 1
        if centre is None:
            counts["unmatched"] += 1
            continue
        if not window:
            counts["no decisions"] += 1
            continue
        counts["matched"] += 1
        for label_, decisions in (("old", old), ("new", new)):
            ends = [(hero_of(decided[f]), step_end(hero_of(decided[f]), decisions[f])) for f in window]
            # An exit is a step from inside the ellipse to outside it, not
            # a step that was already outside (Codex review of 375cfac).
            counts[f"{label_} step leaves"] += any(ellipse(centre, start) <= 1 < ellipse(centre, end)
                                                   for start, end in ends)
            counts[f"{label_} outward steps"] += sum(ellipse(centre, end) > ellipse(centre, start) + 1e-9
                                                     for start, end in ends)
        counts["window decisions"] += len(window)
        counts["window differ"] += sum(old[f] != new[f] for f in window)
        rows = [decided[f] for f in window]
        hit_row = by_frame.get(hit, rows[-1])
        for label_, copies, gated, policy_class in (("old", old_copies, False, old_class),
                                                    ("new", new_copies, True, HeuristicPolicy)):
            end = project(copies[window[0]], rows, hit_row, gated)
            counts[f"{label_} projected out"] += ellipse(centre, end) > 1
    seen = set()
    near = set()
    for f in sorted(decided):
        if visible_lightning(info(decided[f]).get("groundWarnings"), decided[f]["d"]["obs"].get("hero")):
            seen.add(f)
    for f in decided:
        if any(f - WINDOW <= g <= f for g in seen):
            near.add(f)
    differ = [f for f in old if old[f] != new[f]]
    counts["decisions"] = len(old)
    counts["differ"] = len(differ)
    counts["differ away from lightning"] = sum(f not in near for f in differ)
    print(f"{label} {name}: " + ", ".join(f"{key} {value}" for key, value in counts.items()))
    return name, counts


def main(baseline, checkout, logs):
    old_class = load_policy(baseline, "agent.policy.before_091")
    runtime = checkout / "runtime"
    load = planner.load
    planner.load = lambda room: load(room, runtime / "geometry")
    totals = defaultdict(Counter)
    for log, runs in logs:
        path = runtime / "logs" / f"{log}.jsonl"
        inputs = [checkout / "runs" / run / "inputs.jsonl" for run in runs]
        for room in FURIES:
            for index, frames in enumerate(fights(path, room)):
                frames = trim(frames)
                actions = live_actions(inputs, frames)
                if not actions:
                    print(f"{log} {room} fight {index}: no matched decisions")
                    continue
                name, counts = fight(f"{log} fight {index}", room, frames, actions, old_class)
                totals[name].update(counts)
    print("totals")
    for name, counts in totals.items():
        print(f"  {name}: " + ", ".join(f"{key} {value}" for key, value in counts.items()))
    overall = sum(totals.values(), Counter())
    print(f"  all: decisions {overall['decisions']}, differ {overall['differ']}, "
          f"differ away from lightning {overall['differ away from lightning']}")


if __name__ == "__main__":
    if len(sys.argv) < 3 or len(sys.argv) % 2 == 0:
        sys.exit(f"Usage: {sys.argv[0]} BASELINE_HEURISTIC.py MAIN_CHECKOUT [LOG RUN]...")
    pairs = sys.argv[3:]
    logs = tuple((pairs[i], (pairs[i + 1],)) for i in range(0, len(pairs), 2)) or DEFAULT_LOGS
    main(Path(sys.argv[1]), Path(sys.argv[2]), logs)
