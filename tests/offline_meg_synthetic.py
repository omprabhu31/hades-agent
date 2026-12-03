"""Synthetic open-room projection of Meg's beam and lunge (handoff 041).

Run from the repository root:

    python tests/offline_meg_synthetic.py runtime/meg-parent.py \
        --previous runtime/meg-041r3.py runtime/meg-041r5.py [--scenes test]

Every beam row is a named case from MEG_CASES in
tests/test_policy_heuristic.py, run in closed loop by `_run_meg_volley`:
Meg re-aims each of her 15 ticks at the hero, lag 0.1, spread +-2.5 degrees
at both edges, and each tick counts at most once in a volley. Decisions
carry `elapsed_frames` as the env adds them; policies before round 6 ignore
it. `--scenes full` (the default) puts Meg at 150, 250, 400, 600 and 900
units and 12 bearings (60 scenes); `--scenes test` uses the 24 scenes the
tests use (250, 600 and 900 units, 8 bearings). Random phases come from
random.Random(41) in scene order, the same for every policy. The extra rows
change the spread or lag at an even 0.1 s, and the lunge rows count scenes
(150-600 units, 12 bearings) whose swept walk enters the box during the
release. These are projections, not live damage.
"""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from agent.policy.heuristic import HeuristicPolicy  # noqa: E402
from offline_meg_replay import Still, Walk  # noqa: E402
from offline_ranged_replay import load_policy  # noqa: E402
import test_policy_heuristic as scenes  # noqa: E402

SCENES = {
    "full": ((150, 250, 400, 600, 900), range(0, 360, 30)),
    "test": ((250, 600, 900), range(0, 360, 45)),
}
EXTRA = {
    "0.1 s, phase 0, spread +-5": {"spread": 5},
    "0.1 s, phase 0, lag 0": {"lag": 0},
}


def extra_row(policy_type, kwargs, distances, headings):
    return sum(scenes._run_meg_volley(policy_type(), scenes._meg_ring(distance, heading),
                                      times=scenes._even(0.0, idle=False), **kwargs)[0]
               for distance in distances for heading in headings)


def lunge_row(policy_type, dt):
    return sum(scenes._run_meg_lunge(policy_type(), scenes._meg_ring(distance, heading), dt)
               for distance in (150, 250, 400, 600) for heading in range(0, 360, 30))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("parent", type=Path)
    parser.add_argument("--previous", type=Path, nargs="*", default=[],
                        help="other policy sources to compare, e.g. earlier rounds")
    parser.add_argument("--scenes", choices=SCENES, default="full")
    parser.add_argument("--only", help="run only rows whose label contains this text")
    parser.add_argument("--frame-seconds", type=float, default=None,
                        help="game seconds per bridge frame where a case does not set it (default 0.05)")
    args = parser.parse_args()
    policies = {"parent": load_policy(args.parent, "synthetic_parent")}
    for number, path in enumerate(args.previous, start=1):
        policies[path.stem] = load_policy(path, f"synthetic_previous_{number}")
    policies["branch"] = HeuristicPolicy
    policies["walk_E"] = lambda: Walk(1)
    policies["still"] = Still
    distances, headings = SCENES[args.scenes]
    print(f"{args.scenes} scenes, frames {args.frame_seconds or 0.05} s unless the case says | " + " | ".join(policies) + "   (beam hits; lunge scenes in the box)")
    for name in [*scenes.MEG_CASES, *EXTRA]:
        if args.only and args.only not in name:
            continue
        if name in EXTRA:
            cells = [extra_row(policy, EXTRA[name], distances, headings) for policy in policies.values()]
        else:
            cells = [scenes.meg_case_hits(policy, name, distances, headings, frame_seconds=args.frame_seconds)
                     for policy in policies.values()]
        print(f"{name} | " + " | ".join(map(str, cells)), flush=True)
    for dt in (0.1, 0.2, 0.3):
        label = f"lunge box entries, {dt} s"
        if args.only and args.only not in label:
            continue
        print(f"{label} | " + " | ".join(str(lunge_row(policy, dt)) for policy in policies.values()), flush=True)


if __name__ == "__main__":
    main()
