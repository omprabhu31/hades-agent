"""Compare policies across runs at the room level (the evidence of improvement).

Groups runs by name suffix (after the timestamp), applies each run's
notes.json (invalid runs dropped, exclude_episodes removed), and reports per
group: combat rooms (opening room excluded: it has 1-3 weak enemies), clear
rate, damage taken/dealt and kills per room, and the depth of each death.
Writes runs/cycles.json for the report. Small samples: treat differences of a
few rooms as noise until there are dozens of rooms per group.
Usage: python -m scripts.compare_cycles [GROUP ...]
"""
import json
import sys
from collections import defaultdict

from agent.runs import RUNS, episode_input_lost, episode_interrupted


def load_groups():
    groups = defaultdict(list)
    for d in sorted(RUNS.glob("*-*")):
        if not (d / "episodes.jsonl").exists():
            continue
        notes = json.loads((d / "notes.json").read_text()) if (d / "notes.json").exists() else {}
        if notes.get("valid") is False:
            continue
        excluded = set(notes.get("exclude_episodes", []))
        name = d.name.split("-", 1)[1]
        group = name.rstrip("0123456789").rstrip("-") if name.startswith("baseline-heuristic-eval") else name
        meta = json.loads((d / "meta.json").read_text())
        for line in (d / "episodes.jsonl").read_text().splitlines():
            e = json.loads(line)
            if e["episode"] not in excluded:
                groups[group].append({**e, "_speed": meta.get("args", {}).get("speed")})
    return groups


def summarise(eps):
    scored = [e for e in eps if not (episode_input_lost(e) or episode_interrupted(e))]
    interrupted = sum(episode_interrupted(e) for e in eps)
    core = [e for e in scored if e["room"] != "RoomOpening"]
    rescued = sum(e.get("rescued", False) for e in eps)
    if not core and not interrupted and not rescued:
        return None

    def mean(key):
        return round(sum(e[key] or 0 for e in core) / len(core), 2) if core else None

    return {"episodes": len(eps), "interrupted": interrupted, "rescued": rescued, "combat_rooms": len(core),
            "clear_rate": round(sum(e["outcome"] == "cleared" for e in core) / len(core), 3) if core else None,
            "damage_taken_per_room": mean("damage_taken"), "damage_dealt_per_room": mean("damage_dealt"),
            "kills_per_room": mean("kills"), "death_depths": [e["depth"] for e in scored if e["outcome"] == "dead"],
            "speeds": sorted({e["_speed"] for e in eps if e["_speed"] is not None})}


def main():
    groups = load_groups()
    wanted = sys.argv[1:] or sorted(groups)
    out = {g: summarise(groups[g]) for g in wanted if g in groups}
    out = {g: s for g, s in out.items() if s}
    (RUNS / "cycles.json").write_text(json.dumps(out, indent=1))
    head = (f"{'group':30s} {'speed':6s} {'rooms':>5s} {'interrupts':>10s} {'rescued':>7s} "
            f"{'clear':>6s} {'taken':>6s} {'dealt':>6s} {'kills':>6s}  deaths at depth")
    print(head)
    for g, s in out.items():
        stats = (f"{s['clear_rate']:6.2f} {s['damage_taken_per_room']:6.1f} "
                 f"{s['damage_dealt_per_room']:6.0f} {s['kills_per_room']:6.1f}"
                 if s["combat_rooms"] else "      -      -      -      -")
        print(f"{g:30s} {','.join(map(str, s['speeds'])):6s} {s['combat_rooms']:5d} "
              f"{s['interrupted']:10d} {s['rescued']:7d} {stats}  {s['death_depths']}")


if __name__ == "__main__":
    main()
