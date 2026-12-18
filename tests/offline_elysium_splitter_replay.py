"""Compare Task 149 against the same baseline on recorded action frames.

Usage: PYTHONPATH=. python tests/offline_elysium_splitter_replay.py PROJECT_ROOT live085b ...
Old logs have no drawn pop events. Rebuild only nearby launches from
the visible firedAgo cue and caster facing. Damage rows are labels.
"""
from collections import Counter
from pathlib import Path
import json
import sys

from agent.env.actions import ATTACK, BUTTONS, MOVEMENTS
from agent.env.observations import unit_position
from agent.policy.elysium_splitter import UNITS
from agent.policy.heuristic import HeuristicPolicy
from offline_witch_volley_replay import FRAME, inputs, view_of


def replay(root, run):
    run_dir, = (root / "runs").glob(f"*-heuristic-{run}")
    actions = inputs(run_dir)
    visits = []
    visit_key = None
    with (root / "runtime" / "logs" / f"{run}.jsonl").open("rb") as stream:
        for line in stream:
            if b'"k": "obs"' not in line:
                continue
            decision = FRAME.search(line)
            if decision is None:
                continue
            frame = int(decision[1])
            label = actions.get(frame)
            # Continue streaming damage labels between action frames.
            if label is None and b'SplitShotWeapon' not in line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue  # an appended live log can end in a partial line
            data = record["d"]
            obs = data["obs"]
            room = obs.get("room") or {}
            key = (room.get("name"), room.get("depth"))
            if not key[0]:
                continue
            if key != visit_key:
                visit_key = key
                visit = dict(room=key, decisions=0, changed=0, split=False, swings=[0, 0],
                             quiet=[0.0, 0.0], hits=Counter(), hp=Counter(), launches=0)
                visits.append(visit)
                policies = [HeuristicPolicy(infer_stalls=False), HeuristicPolicy(infer_stalls=False)]
                policies[0].elysium_splitter_steps = False
                previous_frame, ages = None, {}
                since = [None, None]
            hits = Counter(tuple(hit.get(field) for field in (
                "attacker", "weapon", "t", "amount", "hpLost", "hpAfter", "effect"))
                for hit in data["info"].get("heroDamage") or [] if hit.get("attacker") in UNITS)
            for hit, copies in (hits - visit["hits"]).items():
                visit["hits"][hit] += copies
                visit["hp"][hit[1]] += (hit[4] or 0) * copies
            if label is None:
                continue
            view = view_of(data, previous_frame, frame)
            previous_frame = frame
            hero = unit_position(obs.get("hero") or {})
            enemies = obs.get("enemies") or []
            launch_rows = []
            for enemy in enemies:
                if enemy.get("name") not in UNITS:
                    continue
                visit["split"] = True
                owner = enemy["id"]
                age, bearing = enemy.get("firedAgo"), enemy.get("angle")
                old_age = ages.get(owner)
                ages[owner] = age
                if age is None or age > 0.25 or (old_age is not None and age >= old_age):
                    continue
                x, y = enemy["x"], enemy["y"]
                if hero is None or abs(x - hero[0]) > 800 or abs(y - hero[1]) > 400 or bearing is None:
                    continue
                launch_rows.append(dict(kind="launch", owner=owner, x=x, y=y, bearing=bearing,
                                        elite=enemy["name"] == "SplitShotUnitElite", age=age))
            visit["launches"] += len(launch_rows)
            supplied = dict(view, splitShotEvents=launch_rows)
            results = [tuple(policy.act(sample)) for policy, sample in zip(policies, (view, supplied))]
            visit["decisions"] += 1
            visit["changed"] += results[0] != results[1]
            recorded_move = MOVEMENTS.index(label["movement"])
            recorded_button = BUTTONS.index(label["buttons"][0]) if label.get("buttons") else 0
            for index, (policy, action) in enumerate(zip(policies, results)):
                policy.note_applied_movement(recorded_move)
                if recorded_button != action[1]:
                    policy.note_applied_button(recorded_button)
                if enemies:
                    if since[index] is None:
                        since[index] = record["t"]
                    visit["quiet"][index] = max(visit["quiet"][index], record["t"] - since[index])
                    if action[1] == ATTACK:
                        since[index] = record["t"]
                        visit["swings"][index] += 1
                else:
                    since[index] = None
    return visits


def report(label, visits):
    hp = sum((row["hp"] for row in visits), Counter())
    print(label, "visits", len(visits), "decisions", sum(row["decisions"] for row in visits),
          "changed", sum(row["changed"] for row in visits),
          "swings", [sum(row["swings"][i] for row in visits) for i in (0, 1)],
          "longest without swing", [round(max((row["quiet"][i] for row in visits), default=0), 2) for i in (0, 1)],
          "launches", sum(row["launches"] for row in visits), "labelled HP", dict(hp),
          "labelled hits", sum(sum(row["hits"].values()) for row in visits), flush=True)


if __name__ == "__main__":
    all_visits = []
    for run in sys.argv[2:]:
        visits = replay(Path(sys.argv[1]), run)
        all_visits.extend(visits)
        report(run + " Splitters", [row for row in visits if row["split"]])
        report(run + " other", [row for row in visits if not row["split"]])
        print("Elysium rooms", sorted({row["room"][0] for row in visits if row["room"][0].startswith("C_")}), flush=True)
    report("Total Splitters", [row for row in all_visits if row["split"]])
    report("Total other", [row for row in all_visits if not row["split"]])
    assert not any(row["changed"] for row in all_visits if not row["split"])
