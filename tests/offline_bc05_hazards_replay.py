"""Compare live059 BC05 decisions on fixed visible observations.

Run from the repo root with PYTHONPATH=. and HADES_TEST_RUNTIME set. Both
policies receive the same recorded positions. The exposure score projects
candidate inputs through the current visible-cue model; it does not score hits.
"""
import argparse
import bisect
from collections import Counter
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
from types import ModuleType

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.combat import bank_pulse_reach
from agent.env.navigation import LavaView, Navigator
from agent.env.observations import nearest_units, unit_position
from agent.macro import planner
from agent.policy.heuristic import HeuristicPolicy, _HERO_SPEED, _RANGED_WALK_STRIDE
from agent.policy.unstick import UnstickPolicy

VISITS = {1: (2, 2023), 39: (42406, 45578)}


def observations(log):
    visits = {episode: {} for episode in VISITS}
    with log.open() as stream:
        for line in stream:
            row = json.loads(line[line.index("{"):])
            frame = row.get("f", 0)
            if frame > VISITS[39][1]:
                break
            if row["k"] != "obs":
                continue
            obs = row["d"]["obs"]
            if (obs.get("room") or {}).get("name") == "B_Combat05":
                for episode, (start, end) in VISITS.items():
                    if start <= frame <= end:
                        visits[episode][frame] = row["t"], obs
    return visits


def replay(rows, inputs, baseline, *, infer_stalls):
    frames = sorted(rows)
    actions = [row for row in inputs if rows[frames[0]][0] <= row[0] <= rows[frames[-1]][0]]
    counters = [Counter(), Counter()]
    scorer = HeuristicPolicy()
    policies = [UnstickPolicy(cls(infer_stalls=infer_stalls)) for cls in (baseline, HeuristicPolicy)]
    navigators = [Navigator({}, {}), Navigator({}, {})]
    guard = bank_pulse_reach(1.0)
    for policy in policies:
        policy.configure_bank_pulses(guard)

    previous = None
    for index, (_, frame) in enumerate(actions):
        # The policy observes after the previous input, before this input
        # goes out. The same reconstruction reproduced live059 in task 065.
        decision = min(frame, actions[index - 1][1] + 2) if index else frame
        decision = frames[bisect.bisect_right(frames, decision) - 1]
        obs = dict(rows[decision][1])
        if previous is not None:
            obs["elapsed_frames"] = decision - previous
        previous = decision
        position = unit_position(obs["hero"])
        scorer._observe_frame(obs)
        zones, _ = scorer._asphodel_threats(position, obs, nearest_units(obs["hero"], obs["enemies"]))
        initial = [zone.clearance(position, position) for zone in zones]

        for count, policy, navigator in zip(counters, policies, navigators):
            selected = policy.act(obs)
            bank_guard = guard if policy.short_bank_pulse else None
            sent = navigator.adjust(selected, obs, frame=frame, paused=policy.reflex_movement,
                                    approach_pulse=policy.approach_pulse, bank_guard=bank_guard)
            move, button, _ = map(int, sent)
            policy.note_applied_movement(move)
            if button != selected[1]:
                policy.note_applied_button(button)
            count["holds"] += not move
            count["idle"] += not move and button == IDLE
            count["attacks"] += button == ATTACK
            count["dashes"] += button == DASH
            stride = max(_RANGED_WALK_STRIDE, _HERO_SPEED * scorer._decision_seconds)
            if button == DASH:
                stride = scorer.config.dash_distance
            elif bank_guard:
                stride = min(stride, bank_guard)
            end = LavaView.end(position, move, stride) if move else position
            count["exposed_end"] += any(zone.clearance(end, end) < 1 for zone in zones)
            count["exposed_without_progress"] += any(
                (zone.clearance(position, end) if gap >= 1 and button != DASH else zone.clearance(end, end))
                < (1 if gap >= 1 else gap + 1e-6)
                for zone, gap in zip(zones, initial)
            )
    return len(actions), *(dict(count) for count in counters)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--infer-stalls", action="store_true",
                        help="also infer blocked moves from the fixed recorded positions")
    parser.add_argument("--baseline-ref", default="b51a2dd",
                        help="local git revision providing the comparison policy")
    args = parser.parse_args()
    runtime = Path(os.environ["HADES_TEST_RUNTIME"])
    grid = planner.load("B_Combat05", runtime / "geometry")
    if grid is None:
        raise SystemExit("B_Combat05 geometry is required")

    def load_grid(room):
        return grid if room == "B_Combat05" else None

    planner.load = load_grid
    baseline = ModuleType("agent.policy.heuristic_baseline")
    sys.modules[baseline.__name__] = baseline
    source = subprocess.check_output(["git", "show", f"{args.baseline_ref}:agent/policy/heuristic.py"])
    exec(source, baseline.__dict__)
    inputs_path = runtime.parent / "runs" / "20261205T095423Z-heuristic-live059" / "inputs.jsonl"
    with inputs_path.open() as stream:
        inputs = [(datetime.fromisoformat(row["time"]).timestamp(), row["frame"])
                  for line in stream if (row := json.loads(line))["event"] == "action"]
    for episode, rows in observations(runtime / "logs" / "session059.jsonl").items():
        decisions, before, after = replay(rows, inputs, baseline.HeuristicPolicy, infer_stalls=args.infer_stalls)
        assert decisions == {1: 730, 39: 1468}[episode]
        print(f"Episode {episode}, {decisions} decisions\n  Before: {before}\n  After:  {after}")


if __name__ == "__main__":
    main()
