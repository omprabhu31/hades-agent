"""Open-loop replay of logged decisions with and without the elite Witch volley step (handoff 145).

Usage, from the repo root with PYTHONPATH=.:

    python tests/offline_witch_volley_replay.py RUNTIME RUN_DIR:LOG [RUN_DIR:LOG ...]

Each LOG is a bridge log (runtime/logs/liveNNN.jsonl) and RUN_DIR the run
folder with its inputs.jsonl. At every logged action frame the bridge
observation of that frame goes to two fresh-per-visit policies (stall
inference off): the baseline with `witch_volley_steps` off and the new one.
Both are told the recorded action, so they see the same history. Only the
policy view (obs, plus drawn lightning) reaches either policy; `info.heroDamage`
is read only to count elite Witch hits that had a changed decision in the
1.2 s before them (labels, never policy input).
"""

import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import re

from agent.env.actions import ATTACK, BUTTONS, MOVEMENTS, SPECIAL
from agent.env.navigation import combat_direction
from agent.env.lightning import visible_lightning
from agent.policy.heuristic import HeuristicPolicy

FRAME = re.compile(rb'"f": (\d+)')
CASTERS = {"LightRanged", "LightRangedElite"}


def inputs(run_dir):
    actions = {}
    with (run_dir / "inputs.jsonl").open() as stream:
        for line in stream:
            row = json.loads(line)
            if row.get("event") == "action" and row.get("frame") is not None:
                actions[row["frame"]] = row
    return actions


def view_of(data, previous_frame, frame):
    obs = dict(data.get("obs") or {})
    obs.pop("groundWarnings", None)
    lightning = visible_lightning((data.get("info") or {}).get("groundWarnings"), obs.get("hero"))
    if lightning:
        obs["groundWarnings"] = lightning
    if previous_frame is not None:
        obs["elapsed_frames"] = max(0, frame - previous_frame)
    return obs


class Visit:
    def __init__(self, run, room, depth):
        self.run, self.room, self.depth = run, room, depth
        self.casters = set()
        self.decisions = self.changed = 0
        self.swings = {"old": 0, "new": 0}
        self.quiet = {"old": 0.0, "new": 0.0}
        self.since = {"old": None, "new": None}
        self.kinds = Counter()
        self.changes = []  # wall times of changed decisions
        self.hits = {}  # elite Witch hit key -> wall time first seen (label only)
        self.hits_in_lane = 0  # hero inside a predicted lane on the last decision before the hit
        self.in_lane = 0  # decisions with the hero inside a predicted lane
        self.step_in_lane = {"old": 0, "new": 0}  # chosen step enters or stays in a predicted lane
        self.last_in_lane = False
        self.volley_decisions = {"old": 0, "new": 0}
        self.not_across = {"old": 0, "new": 0}  # idle-button decisions in a volley not straight across every line

    def hits_after_change(self, window):
        return sum(any(seen - window <= when <= seen for when in self.changes) for seen in self.hits.values())


def replay(run, run_dir, log):
    actions = inputs(run_dir)
    visits, visit = [], None
    old = new = None
    previous_frame = None
    with log.open("rb") as stream:
        for line in stream:
            if b'"k": "obs"' not in line:
                continue
            match = FRAME.search(line)
            if match is None or int(match.group(1)) not in actions:
                continue
            row = json.loads(line)
            frame = row["f"]
            action = actions.pop(frame)
            data = row.get("d") or {}
            obs = data.get("obs") or {}
            room = obs.get("room") or {}
            key = (room.get("name"), room.get("depth"))
            if not key[0]:
                continue
            if visit is None or (visit.room, visit.depth) != key:
                visit = Visit(run, *key)
                visits.append(visit)
                old, new = HeuristicPolicy(infer_stalls=False), HeuristicPolicy(infer_stalls=False)
                old.witch_volley_steps = False
                previous_frame = None
            visit.casters |= {enemy.get("name") for enemy in obs.get("enemies") or []} & CASTERS
            for hit in (data.get("info") or {}).get("heroDamage") or []:
                key = (hit.get("t"), hit.get("amount"), hit.get("hpAfter"))
                if (hit.get("attacker") == "LightRangedElite" and (hit.get("hpLost") or 0) > 0
                        and key not in visit.hits):
                    visit.hits[key] = row["t"]
                    visit.hits_in_lane += visit.last_in_lane
            view = view_of(data, previous_frame, frame)
            chosen = {}
            for label, policy in (("old", old), ("new", new)):
                chosen[label] = tuple(int(value) for value in policy.act(json.loads(json.dumps(view))))
            previous_frame = frame
            hero = obs.get("hero") or {}
            visit.last_in_lane = False
            if "x" in hero and "y" in hero:
                position = (hero["x"], hero["y"])
                volleys = new._volley_lanes(position)
                lanes = [(origin, lane) for origin, lane in volleys if lane is not None]
                lines = [((ox - position[0]) / d, (oy - position[1]) / d)
                         for (ox, oy), _ in volleys if (d := math.dist(position, (ox, oy))) >= 1]

                def inside(point):
                    return any(new._lane_offset(lane, point)[1] < 0 for lane in lanes)

                def exposed(end):
                    """The step enters a lane, or stays in one without getting 16 units
                    (0.3 of a 54-unit walk) further out of it."""
                    for lane in lanes:
                        before = new._lane_offset(lane, position)[1]
                        after = new._lane_offset(lane, end)[1]
                        if after < 0 and (before >= 0 or after < before + 16):
                            return True
                    return False

                visit.last_in_lane = inside(position)
                visit.in_lane += visit.last_in_lane
                for label in ("old", "new"):
                    move = chosen[label][0]
                    if move and chosen[label][1] == 0:
                        dx, dy = combat_direction(move - 1)
                        end = position[0] + 54 * dx, position[1] + 54 * dy
                    else:
                        end = position
                    visit.step_in_lane[label] += exposed(end)
                    if lines:
                        visit.volley_decisions[label] += 1
                        sideways = 0.0
                        if move and chosen[label][1] == 0:
                            norm = math.hypot(dx, dy)
                            sideways = min(abs(dx * ly - dy * lx) / norm for lx, ly in lines)
                        visit.not_across[label] += sideways < 0.85 and chosen[label][1] == 0
            recorded_move = MOVEMENTS.index(action["movement"])
            recorded_button = BUTTONS.index(action["buttons"][0]) if action.get("buttons") else 0
            for label, policy in (("old", old), ("new", new)):
                policy.note_applied_movement(recorded_move)
                if recorded_button != chosen[label][1]:
                    policy.note_applied_button(recorded_button)
            visit.decisions += 1
            now = row["t"]
            for label in ("old", "new"):
                if chosen[label][1] in (ATTACK, SPECIAL):
                    visit.swings[label] += 1
                    visit.since[label] = now
                elif visit.since[label] is None:
                    visit.since[label] = now
                visit.quiet[label] = max(visit.quiet[label], now - visit.since[label])
            a, b = chosen["old"], chosen["new"]
            if a != b:
                visit.changed += 1
                visit.changes.append(now)
                visit.kinds["hold->step" if not a[0] else "turn" if b[0] else "other"] += 1
    return visits


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("runtime", type=Path)
    parser.add_argument("pairs", nargs="+", help="RUN_DIR:LOG, relative to the runtime's parent")
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    root = args.runtime.parent
    totals = defaultdict(Counter)
    rows = []
    for pair in args.pairs:
        run_dir, log = pair.split(":")
        run = Path(log).stem
        for visit in replay(run, root / run_dir, root / log):
            group = "elite" if "LightRangedElite" in visit.casters else "regular" if visit.casters else "none"
            totals[(run, group)].update(decisions=visit.decisions, changed=visit.changed,
                                        swings_old=visit.swings["old"], swings_new=visit.swings["new"],
                                        elite_hits=len(visit.hits), hits_after_change=visit.hits_after_change(1.2),
                                        hits_in_lane=visit.hits_in_lane, in_lane=visit.in_lane,
                                        step_in_lane_old=visit.step_in_lane["old"],
                                        step_in_lane_new=visit.step_in_lane["new"],
                                        volley_decisions=visit.volley_decisions["new"],
                                        not_across_old=visit.not_across["old"],
                                        not_across_new=visit.not_across["new"])
            if visit.changed or group != "none":
                rows.append({"run": run, "room": visit.room, "depth": visit.depth, "casters": sorted(visit.casters),
                             "decisions": visit.decisions, "changed": visit.changed, "kinds": dict(visit.kinds),
                             "elite_hits": len(visit.hits), "hits_after_change": visit.hits_after_change(1.2),
                             "hits_in_lane": visit.hits_in_lane, "in_lane": visit.in_lane,
                             "step_in_lane": visit.step_in_lane, "not_across": visit.not_across,
                             "volley_decisions": visit.volley_decisions["new"],
                             "swings": visit.swings, "longest_no_swing_s": {k: round(v, 2) for k, v in visit.quiet.items()}})
        print(run, "done", flush=True)
    print("run,group,decisions,changed,swings_old,swings_new,elite_hits,hits_after_change,hits_in_lane,"
          "in_lane,step_in_lane_old,step_in_lane_new,volley_decisions,not_across_old,not_across_new")
    for (run, group), total in sorted(totals.items()):
        print(run, group, total["decisions"], total["changed"], total["swings_old"], total["swings_new"],
              total["elite_hits"], total["hits_after_change"], total["hits_in_lane"], total["in_lane"],
              total["step_in_lane_old"], total["step_in_lane_new"], total["volley_decisions"],
              total["not_across_old"], total["not_across_new"], sep=",")
    print("run,room,depth,casters,decisions,changed,kinds,swings_old,swings_new,quiet_old_s,quiet_new_s,"
          "elite_hits,hits_after_change,hits_in_lane,in_lane,step_in_lane_old,step_in_lane_new,"
          "volley_decisions,not_across_old,not_across_new")
    for row in rows:
        print(row["run"], row["room"], row["depth"], "+".join(row["casters"]) or "-", row["decisions"], row["changed"],
              json.dumps(row["kinds"]).replace(",", ";"), row["swings"]["old"], row["swings"]["new"],
              row["longest_no_swing_s"]["old"], row["longest_no_swing_s"]["new"],
              row["elite_hits"], row["hits_after_change"], row["hits_in_lane"], row["in_lane"],
              row["step_in_lane"]["old"], row["step_in_lane"]["new"], row["volley_decisions"],
              row["not_across"]["old"], row["not_across"]["new"], sep=",")
    if args.json:
        args.json.write_text(json.dumps({"totals": {f"{r}/{g}": dict(t) for (r, g), t in totals.items()},
                                         "visits": rows}, indent=1))


if __name__ == "__main__":
    main()
