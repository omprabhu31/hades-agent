"""Replay the recorded Tisiphone fights from live070b to live073.

Pass the pre-change heuristic source and the main checkout directory. Only
bridge obs and elapsed frame differences reach the policies. The hit ledger
(info.heroDamage) only labels the 1 s windows downstream of the policy.

For each recorded hit in A_Boss03 it counts the decisions in the previous
second where the new policy moves away from Tisiphone or holds fire while
the old one attacked or did not move away. For A_Boss01 and A_Boss02 it
counts decisions where the two policies differ at all (expected: none).
For the lunge side beams it also reports whether each step in the 1 s before
a hit ends shallower in the strip the beam walls sweep, rebuilt from her
visible lunge pose, than the old policy's step, and whether either step
meets a beam rebuilt at its unblocked origin or at its recorded origin in the
shot ledger (offline only). Each hit is paired with its own charge (the
latest drawn before it), counted once per frame.

For the ring fit it scores the recorded hero position against each policy's
orb centres, allowing for the policy's late arrival window if any, and
prints distances at every ledger hit. For the action comparison
it projects each policy's step against the same hazards rebuilt from recorded
launches. The shot ledger has launch poses, so ring paths are inferred.
Both comparisons are open loop: the hero and boss start at their recorded
positions on every decision, with no wall collision or dash invulnerability.
"""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from datetime import datetime
from itertools import groupby
import json
import math
from pathlib import Path
import sys
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.env.actions import ATTACK, DASH, IDLE, SPECIAL
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy, UnstickPolicy
from offline_ranged_replay import load_policy


# (bridge log, runs with recorded inputs in it)
LOGS = (
    ("live070b", ("20261206T140111Z-heuristic-live070b",)),
    ("live070c", ("20261206T154054Z-heuristic-live070c", "20261206T154755Z-heuristic-live070d")),
    ("live071b", ("20261207T041858Z-heuristic-live071",)),
    ("live072", ("20261212T035134Z-heuristic-live072",)),
    ("live073", ("20261212T110828Z-heuristic-live073",)),
)
FURIES = {"A_Boss01": "Harpy", "A_Boss02": "Harpy2", "A_Boss03": "Harpy3"}
WINDOW_FRAMES = 20  # 1 s at the 0.050 s per bridge frame measured in handoff 084
FRAME_SECONDS = 0.05
STRIDES = {"walk": 54, "dash": 300}
SIDE_BEAM_SPAN, SIDE_BEAM_MARGIN = 707.0, 55.0  # as in agent/policy/heuristic.py
# Frames a shot may go unseen and still be the same run (one lunge's beams
# fly 2.5 s, 50 frames; the next lunge from the same spot comes far later).
RECORDED_GAP = 10
# Contact distance against the recorded shot origins: the policy's margin.
# At 34 (beam plus hero) the recorded 40392 hit is missed: the hero stood 41
# units along from the nearest recorded origin, and the ledger lags a frame.
LEDGER_CONTACT = SIDE_BEAM_MARGIN
RING_WEAPON = "HarpySlowBeam360"
RING_PROJECTILE = "HarpySlowBeam"
WHIP_PROJECTILES = {"HarpyWhipCombo1", "HarpyWhipCombo3"}  # combo2 fires combo1's projectile
RING_MARGIN = 40
RING_RANGE = 2000
RING_SPEED = 475
# Keep the evaluation geometry fixed for both policies. The ledger records
# a shooter pose per tick, so cover both timings near her facing.
RECORDED_RING_RAYS = tuple((spoke, math.radians(turn * 10 * spoke))
                           for spoke in range(36)
                           for turn in ((1, -1) if 0 < min(spoke, 36 - spoke) <= 6 else (1,)))


def point(unit):
    return unit["x"], unit["y"]


def fury(row, name):
    return next((enemy for enemy in row["d"]["obs"].get("enemies", ()) if enemy.get("name") == name), None)


def info(row):
    ledger = row["d"].get("info")
    return ledger if isinstance(ledger, dict) else {}


def fights(path, room):
    frames = []
    needle = f'"{room}"'.encode()
    with path.open("rb") as log:
        for line in log:
            if needle not in line:
                continue
            row = json.loads(line)
            if row["k"] != "obs" or row["d"]["obs"].get("room", {}).get("name") != room:
                continue
            if frames and (row["t"] - frames[-1]["t"] > 10 or row["f"] < frames[-1]["f"]):
                yield frames
                frames = []
            frames.append(row)
    if frames:
        yield frames


def trim(frames):
    death = next((i for i, row in enumerate(frames) if row["d"]["obs"]["hero"].get("dead")), None)
    return frames if death is None else frames[:death + 1]


def live_actions(paths, frames):
    indexed = {row["f"]: row for row in frames}
    pairs = []
    for path in paths:
        with path.open() as log:
            for line in log:
                if '"action"' not in line:
                    continue
                action = json.loads(line)
                row = indexed.get(action.get("frame"))
                if row and action.get("event") == "action":
                    if abs(datetime.fromisoformat(action["time"]).timestamp() - row["t"]) < 1:
                        pairs.append((row, action))
    pairs.sort(key=lambda pair: pair[0]["f"])
    return pairs


def hit_frames(frames):
    seen = Counter()
    hits = []
    for row in frames:
        occurrence = Counter()
        for hit in info(row).get("heroDamage", ()):
            key = tuple(sorted(hit.items()))
            occurrence[key] += 1
            if occurrence[key] <= seen[key]:
                continue
            seen[key] = occurrence[key]
            hits.append((row["f"], hit["weapon"]))
    return hits


def replay(policy_class, actions, ring_samples=None):
    policy = UnstickPolicy(policy_class())
    decisions = {}
    previous = None
    for row, _ in actions:
        obs = dict(row["d"]["obs"])
        if previous is not None:
            obs["elapsed_frames"] = row["f"] - previous
        previous = row["f"]
        decisions[row["f"]] = tuple(map(int, policy.act(obs)))
        if ring_samples is not None:
            base = policy.base
            ring_samples[row["f"]] = (base._tisiphone_ring, base._game_now, base.frame_seconds)
    return decisions


def moves_away(row, decision, name):
    boss = fury(row, name)
    move, button, _ = decision
    if boss is None or not move:
        return False
    hero = point(row["d"]["obs"]["hero"])
    dx, dy = combat_direction(move - 1)
    stride = STRIDES["dash" if button == DASH else "walk"]
    return math.dist((hero[0] + dx * stride, hero[1] + dy * stride), point(boss)) > math.dist(hero, point(boss))


def attacks(decision):
    return decision[1] in (ATTACK, SPECIAL)


def step_end(row, decision):
    hero = point(row["d"]["obs"]["hero"])
    move, button, _ = decision
    if not move:
        return hero, hero
    dx, dy = combat_direction(move - 1)
    stride = STRIDES["dash" if button == DASH else "walk"]
    return hero, (hero[0] + dx * stride, hero[1] + dy * stride)


def strip_depth(charge, row, decision):
    """How far the step's end lies inside the strip the side-beam walls sweep
    (handoff 086), from her visible lunge pose: positive inside, in units."""
    (x, y), axis, _ = charge
    hero = step_end(row, decision)[1]
    along = (hero[0] - x) * math.cos(axis) - (hero[1] - y) * math.sin(axis)
    return min(along + SIDE_BEAM_MARGIN, SIDE_BEAM_SPAN + SIDE_BEAM_MARGIN - along)


def meets_beams(ticks, f, row, decision, contact=34):
    """Whether the step meets a side beam in the 0.1 s after frame f, with
    ticks as (origin, facing in radians, fire time), each two beams at right
    angles to the facing (speed 800, range 2000; contact 34 as in
    tests/test_tisiphone_side_beams.py by default): a walk moves evenly, a
    dash lands at once, dash invulnerability ignored."""
    start, end = step_end(row, decision)
    dashed = decision[1] == DASH
    for k in range(11):
        t = f * FRAME_SECONDS + 0.1 * k / 10
        hero = end if dashed else (start[0] + (end[0] - start[0]) * k / 10, start[1] + (end[1] - start[1]) * k / 10)
        for (ox, oy), axis, fired in ticks:
            age = t - fired
            if age < 0 or 800 * age > 2000:
                continue
            side = math.sin(axis), math.cos(axis)
            for sign in (1, -1):
                if math.dist(hero, (ox + sign * side[0] * 800 * age, oy + sign * side[1] * 800 * age)) < contact:
                    return True
    return False


def unblocked_ticks(charge):
    """The 8 ticks rebuilt from the charge pose at their unblocked origins,
    101 units and 0.025 s apart along her facing."""
    (x, y), axis, release = charge
    forward = math.cos(axis), -math.sin(axis)
    return [((x + forward[0] * 101 * tick, y + forward[1] * 101 * tick), axis, release + 0.025 * tick)
            for tick in range(8)]


def recorded_ticks(frames):
    """Every HarpyBeamTisiphone tick in the logging-only shot ledger (offline
    only): its recorded origin and her facing, with a fire time. A lunge
    stopped short shows here with several ticks at one origin.

    The ledger has no shot id, and its ages run on the game clock while frame
    times are estimated at 0.05 s, so an inferred launch time wobbles by about
    0.02 s, close to the 0.025 s between ticks: matching sightings on time
    splits or swaps shots. Count instead: the ticks one lunge fires from one
    origin and facing all leave within 0.175 s and fly for 2.5 s, so they are
    seen together. Each run of sightings of an origin and facing (gaps of up
    to RECORDED_GAP frames) holds as many launches as the most sightings in
    any one of its frames, timed from the first such frame."""
    seen = defaultdict(dict)
    for row in frames:
        for shot in info(row).get("shots", ()):
            if shot.get("name") != "HarpyBeamTisiphone" or shot.get("angle") is None:
                continue
            key = shot.get("owner"), round(shot["x"]), round(shot["y"]), shot["angle"]
            fired = row["f"] * FRAME_SECONDS - (shot.get("age") or 0.0)
            seen[key].setdefault(row["f"], []).append(fired)
    ticks = []
    for key, by_frame in seen.items():
        _, x, y, angle = key
        runs, last = [], None
        for f in sorted(by_frame):
            if last is None or f - last > RECORDED_GAP:
                runs.append([])
            runs[-1].append(sorted(by_frame[f]))
            last = f
        for run in runs:
            most = max(run, key=len)  # max() keeps the first frame with the most
            ticks.extend(((float(x), float(y)), math.radians(angle), fired) for fired in most)
    return ticks


def lunge_charges(rows):
    """Each drawn Fury3LungeCharge as (first frame, last frame, (origin, facing
    in radians, release time)), from its last sample."""
    charges, current = [], None
    for f in sorted(rows):
        boss = fury(rows[f], "Harpy3")
        windup = (boss or {}).get("windup") or {}
        if windup.get("name") == "Fury3LungeCharge" and boss.get("angle") is not None:
            release = f * FRAME_SECONDS + 0.7 - (windup.get("ago") or 0.0)
            pose = point(boss), math.radians(boss["angle"]), release
            current = [current[0] if current else f, f, pose]
        elif current:
            charges.append(tuple(current))
            current = None
    if current:
        charges.append(tuple(current))
    return charges


def side_beams(frames, rows, hits, old, new):
    """Side-beam windows: each hit (one per frame) against its own charge,
    the latest drawn before it, over the decisions in the 1 s before it
    from that charge's first sample on. Steps meeting a beam are counted
    against beams rebuilt at unblocked origins and against the recorded
    origins in the shot ledger (offline only), in the windows and over the
    whole fight."""
    charges = lunge_charges(rows)
    recorded = recorded_ticks(frames)
    total = shallower = deeper = outside_old = outside_new = 0
    rebuilt, ledger = Counter(), Counter()
    for hit in sorted({f for f, weapon in hits if weapon == "HarpyLungeSurgeBeam"}):
        own = [charge for charge in charges if charge[1] < hit]
        if not own:
            continue
        first, _, charge = own[-1]
        ticks = unblocked_ticks(charge)
        for f in sorted(f for f in rows if max(hit - WINDOW_FRAMES, first) <= f < hit):
            before = strip_depth(charge, rows[f], old[f])
            after = strip_depth(charge, rows[f], new[f])
            total += 1
            shallower += after < before - 1e-6
            deeper += after > before + 1e-6
            outside_old += before <= 0
            outside_new += after <= 0
            for name, decisions in (("old", old), ("new", new)):
                rebuilt[name] += meets_beams(ticks, f, rows[f], decisions[f])
                ledger[name] += meets_beams(recorded, f, rows[f], decisions[f], LEDGER_CONTACT)
    fight = {name: sum(meets_beams(recorded, f, rows[f], decisions[f], LEDGER_CONTACT) for f in rows)
             for name, decisions in (("old", old), ("new", new))}
    print(f"  side-beam windows: {total} decisions; step ends shallower in the strip {shallower}, "
          f"deeper {deeper}; ends outside it: old {outside_old}, new {outside_new}")
    print(f"  steps meeting a side beam: unblocked origins old {rebuilt['old']}, new {rebuilt['new']}; "
          f"recorded origins (contact {LEDGER_CONTACT:g}) old {ledger['old']}, new {ledger['new']}; "
          f"recorded, whole fight: old {fight['old']}, new {fight['new']}")
    return fight


def beam_windows(rows):
    """Frames from each drawn Fury3BeamCharge to the end of the hold after
    it (1.6 s, the longest, handoff 085), where handoff 093 may differ."""
    covered, until = set(), -math.inf
    for f in sorted(rows):
        boss = fury(rows[f], "Harpy3")
        if ((boss or {}).get("windup") or {}).get("name") == "Fury3BeamCharge":
            until = f + 1.6 / FRAME_SECONDS
        if f <= until:
            covered.add(f)
    return covered


def point_orb_gap(position, now, orbs):
    return min((math.dist(position, (x + ux * RING_SPEED * (now - launch),
                                     y + uy * RING_SPEED * (now - launch)))
                for launch, x, y, ux, uy in orbs if 0 <= now - launch <= RING_RANGE / RING_SPEED),
               default=math.inf)


def point_orbs(origin, face, start, rays, interval):
    x, y = origin
    return [(start + spoke * interval, x, y, math.cos(face + offset), -math.sin(face + offset))
            for spoke, offset in rays]


def late_orb_gap(position, now, orbs, late_pad):
    """Distance to the closest possible orb centre at this instant."""
    best = math.inf
    for launch, x, y, ux, uy in orbs:
        near = max(0.0, RING_SPEED * (now - launch - late_pad))
        far = min(RING_RANGE, RING_SPEED * (now - launch))
        if near <= far:
            dx, dy = position[0] - x, position[1] - y
            along = min(far, max(near, dx * ux + dy * uy))
            best = min(best, math.hypot(dx - ux * along, dy - uy * along))
    return best


def ring_fit(frames, hits, samples, model, distances):
    rays = getattr(model, "_TISIPHONE_RING_RAYS", None)
    if rays is None:
        rays = tuple((spoke, spoke * model._TISIPHONE_RING_SPOKE_TURN)
                     for spoke in range(model._TISIPHONE_RING_SPOKES))
    late_pad = getattr(model, "_TISIPHONE_RING_LATE_PAD", 0.0)
    margin_at = getattr(model.HeuristicPolicy, "_tisiphone_ring_margin", None)
    active, orbs = None, []
    now = 0.0
    gaps, safe, stationary, contact_events, by_frame = {}, set(), set(), [], {}
    prev = None
    for index, row in enumerate(frames):
        f = row["f"]
        by_frame[f] = index
        hero = point(row["d"]["obs"]["hero"])
        if prev is not None and math.dist(prev, hero) <= 3:
            stationary.add(f)
        prev = hero
        if f in samples:
            ring, now, seconds = samples[f]
            sampled = f
            if ring != active:
                active = ring
                orbs = []
                if ring is not None:
                    origin, face, start = ring
                    for tick in range(model._TISIPHONE_RING_TICKS):
                        orbs.extend(point_orbs(origin, face, start + tick * model._TISIPHONE_RING_TICK,
                                               rays, model._TISIPHONE_RING_SPOKE_TIME))
        gap, margin = math.inf, RING_MARGIN
        if orbs:
            time = now + (f - sampled) * seconds
            gap = late_orb_gap(hero, time, orbs, late_pad) if late_pad else point_orb_gap(hero, time, orbs)
            if margin_at:
                margin = margin_at(math.dist(hero, active[0]))
        gaps[f] = gap
        if gap > margin:
            safe.add(f)
        else:
            if contact_events and index - contact_events[-1][1] <= 3:
                contact_events[-1][1] = index
            else:
                contact_events.append([index, index])
    misses = sum(f in safe for f in hits)
    stationary_hits = [f for f in hits if f in stationary]
    still_misses = sum(f in safe for f in stationary_hits)
    hit_indices = [by_frame[f] for f in hits]
    unpaired = sum(not any(first - 2 <= hit <= last + 2 for hit in hit_indices)
                   for first, last in contact_events)
    distances.extend(gaps[f] for f in hits)
    stats = Counter(hits=len(hits), safe=misses, stationary=len(stationary_hits), stationary_safe=still_misses,
                    events=len(contact_events), events_without_hit=unpaired)
    return stats, gaps


def launches(frames, names):
    """First sighting with a fresh shot age. The newest shot of each type
    appears in consecutive frames; group its sightings by inferred time."""
    last = {}
    for row in frames:
        now = row["f"] * FRAME_SECONDS
        for shot in info(row).get("shots", ()):
            name = shot["name"]
            if name not in names or shot.get("angle") is None or shot["age"] > 0.1:
                continue
            fired = now - shot["age"]
            key = shot["owner"], name
            if fired - last.get(key, -math.inf) > 0.15:
                last[key] = fired
                yield name, fired, point(shot), math.radians(shot["angle"])


def recorded_ring_orbs(frames):
    return sorted(orb for _, launch, origin, face in launches(frames, {RING_PROJECTILE})
                  for orb in point_orbs(origin, face, launch, RECORDED_RING_RAYS, 0.025))


def projected_whip(frames):
    """Sample the recorded boss pose through the 0.1 s slash or at the burst."""
    poses = {row["f"]: fury(row, "Harpy3") for row in frames}
    active = defaultdict(list)
    for name, when, origin, angle in launches(frames, WHIP_PROJECTILES):
        frame = round(when / FRAME_SECONDS)
        if name == "HarpyWhipCombo3":
            active[frame].append((name, origin, angle))
        else:
            for f in range(frame, frame + 3):
                pose = poses.get(f)
                if pose is not None:
                    active[f].append((name, point(pose), angle))
    return active


def projected_contacts(rows, frames, old, new):
    orbs = recorded_ring_orbs(frames)
    launch_times = [orb[0] for orb in orbs]
    whip = projected_whip(frames)
    counts = {name: Counter() for name in ("old", "new")}
    for f, row in rows.items():
        now = f * FRAME_SECONDS
        first = bisect_left(launch_times, now - RING_RANGE / RING_SPEED)
        last = bisect_right(launch_times, now + 0.1)
        nearby = orbs[first:last]
        for name, decisions in (("old", old), ("new", new)):
            start, end = step_end(row, decisions[f])
            dash = decisions[f][1] == DASH
            ring_contact = whip_contact = False
            for k in range(11):
                progress = 1.0 if dash else k / 10
                hero = (start[0] + (end[0] - start[0]) * progress, start[1] + (end[1] - start[1]) * progress)
                ring_contact |= point_orb_gap(hero, now + k * 0.01, nearby) <= RING_MARGIN
                if k % 5 == 0:
                    for weapon, origin, axis in whip[f + k // 5]:
                        dx, dy = hero[0] - origin[0], hero[1] - origin[1]
                        if weapon == "HarpyWhipCombo3":
                            whip_contact |= math.hypot(dx / 470, dy / (450 * 0.58 + 20)) <= 1
                        else:
                            along = dx * math.cos(axis) - dy * math.sin(axis)
                            side = abs(dx * math.sin(axis) + dy * math.cos(axis))
                            half_width = 60 + 150 * max(0.0, min(1.0, (along + 10) / 470))
                            whip_contact |= -30 <= along <= 480 and side <= half_width + 20
            counts[name]["ring"] += ring_contact
            counts[name]["whip"] += whip_contact
    return counts


def idle(decision):
    return decision[:2] == (0, IDLE)


def long_idle_runs(idle_states):
    lengths = (sum(1 for _ in run) for is_idle, run in groupby(idle_states) if is_idle)
    return sum(length >= 10 for length in lengths)


def ring_report(label, frames, actions, old, new, old_samples, new_samples, old_model, side,
                totals, distances):
    hits = [f for f, weapon in hit_frames(frames) if weapon == RING_WEAPON]
    rows = {row["f"]: row for row, _ in actions}
    models = {"old": (old_samples, old_model), "new": (new_samples, sys.modules[HeuristicPolicy.__module__])}
    gaps = {}
    projected = projected_contacts(rows, frames, old, new)
    ring_frames = {f for f in rows if old_samples[f][0] is not None or new_samples[f][0] is not None}
    for name, decisions in (("old", old), ("new", new)):
        samples, model = models[name]
        fight_distances = []
        counts, gaps[name] = ring_fit(frames, hits, samples, model, fight_distances)
        distances[name].extend(fight_distances)
        counts.update(projected[name])
        counts["tracked"] = sum(sample[0] is not None for sample in samples.values())
        counts["ring_window"] = len(ring_frames)
        counts["side_beam"] = side[name]
        counts["idle"] = sum(map(idle, decisions.values()))
        counts["ring_idle"] = sum(idle(decisions[f]) for f in ring_frames)
        counts["ring_attack"] = sum(attacks(decisions[f]) for f in ring_frames)
        counts["idle_runs_10"] = long_idle_runs(idle(decisions[f]) for f in rows)
        counts["ring_idle_runs_10"] = long_idle_runs(f in ring_frames and idle(decisions[f]) for f in rows)
        totals[name].update(counts)
        print(f"  {name} fit and replay {dict(counts)}, median gap "
              f"{median(fight_distances) if fight_distances else math.nan:.1f}")
    became_idle = sum(not idle(old[f]) and idle(new[f]) for f in rows)
    became_active = sum(idle(old[f]) and not idle(new[f]) for f in rows)
    print(f"  idle transitions: became idle {became_idle}, became active {became_active}")
    for f in hits:
        print(f"  {label} ring hit frame {f}: old {gaps['old'][f]:.1f}, new {gaps['new'][f]:.1f}")


def tisiphone(label, frames, actions, old, new):
    rows = {row["f"]: row for row, _ in actions}
    hits = hit_frames(frames)
    window = set()
    per_weapon = defaultdict(lambda: Counter())
    for hit, weapon in hits:
        decided = [f for f in rows if hit - WINDOW_FRAMES <= f < hit]
        for f in decided:
            before, after = old[f], new[f]
            better = (attacks(before) and not attacks(after)) or (
                moves_away(rows[f], after, "Harpy3") and not moves_away(rows[f], before, "Harpy3"))
            per_weapon[weapon]["decisions"] += 1
            per_weapon[weapon]["differ"] += better
            if f not in window:
                window.add(f)
        per_weapon[weapon]["hits"] += 1
    unique = sorted(window)
    differ = sum(1 for f in unique if (attacks(old[f]) and not attacks(new[f])) or (
        moves_away(rows[f], new[f], "Harpy3") and not moves_away(rows[f], old[f], "Harpy3")))
    print(f"{label} A_Boss03: {len(frames)} frames, {len(actions)} decisions, {len(hits)} hits")
    print(f"  decisions in the 1 s before a hit: {len(unique)}; move away or hold fire instead: {differ}")
    print(f"  old attacks there: {sum(attacks(old[f]) for f in unique)}, new: {sum(attacks(new[f]) for f in unique)}")
    for weapon, counts in sorted(per_weapon.items()):
        print(f"    {weapon}: hits {counts['hits']}, window decisions {counts['decisions']}, "
              f"changed {counts['differ']}")
    side = side_beams(frames, rows, hits, old, new)
    covered = beam_windows(rows)
    differ = [f for f in old if old[f] != new[f]]
    print(f"  whole fight: old attacks {sum(map(attacks, old.values()))}, new {sum(map(attacks, new.values()))}, "
          f"decisions that differ {len(differ)} ({sum(f in covered for f in differ)} in a Fury3BeamCharge "
          f"window or its hold, {len(covered)} decisions in those)")
    return side


def main(baseline, checkout):
    old_policy = load_policy(baseline, "agent.policy.before_tisiphone")
    runtime = checkout / "runtime"
    load = planner.load
    planner.load = lambda room: load(room, runtime / "geometry")
    totals = defaultdict(Counter)
    distances = defaultdict(list)
    decisions, changed = Counter(), Counter()
    for log, runs in LOGS:
        path = runtime / "logs" / f"{log}.jsonl"
        inputs = [checkout / "runs" / run / "inputs.jsonl" for run in runs]
        for room, name in FURIES.items():
            for index, frames in enumerate(fights(path, room)):
                frames = trim(frames)
                actions = live_actions(inputs, frames)
                if not actions:
                    print(f"{log} {room} fight {index}: no matched decisions")
                    continue
                old_samples, new_samples = {}, {}
                old = replay(old_policy, actions, old_samples if room == "A_Boss03" else None)
                new = replay(HeuristicPolicy, actions, new_samples if room == "A_Boss03" else None)
                differ = sum(old[f] != new[f] for f in old)
                decisions[room] += len(actions)
                changed[room] += differ
                if room == "A_Boss03":
                    label = f"{log} fight {index}"
                    side = tisiphone(label, frames, actions, old, new)
                    ring_report(label, frames, actions, old, new, old_samples, new_samples,
                                sys.modules[old_policy.__module__], side, totals, distances)
                else:
                    print(f"{log} {room} fight {index}: {len(actions)} decisions, differ {differ}")
    for room in FURIES:
        print(f"TOTAL {room}: {decisions[room]} decisions, {changed[room]} changed")
    for name, values in totals.items():
        print(f"TOTAL {name}: {dict(values)}, median ring hit gap {median(distances[name]):.1f}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(f"Usage: {sys.argv[0]} BASELINE_HEURISTIC.py MAIN_CHECKOUT")
    main(Path(sys.argv[1]), Path(sys.argv[2]))
