"""Synthetic open-room projection of Meg's beam and lunge (handoff 041).

Run from the repository root:

    python tests/offline_meg_synthetic.py runtime/meg-parent.py \
        --previous runtime/meg-041r3.py runtime/meg-041r4.py

Each row runs the closed-loop beam volley (`_run_meg_volley`) or the
lunge (`_run_meg_lunge`) from tests/test_policy_heuristic.py over Meg at
150, 250, 400, 600 and 900 units and 12 bearings (60 scenes; the lunge uses
150-600 units, 48 scenes). Unless the row says otherwise: lag 0.1, spread
+-2.5 degrees at both edges, and the hero walks 540 units/s. Cells are beam
hits (each tick counts at most once) or lunge scenes whose swept walk enters
the box during the release. "Idle first" means one decision sees her
without a pose before the first charge sample, as in a live fight. Phases
are drawn from random.Random(7) in scene order, the same for every policy.
These are projections, not live damage.
"""
import argparse
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from agent.policy.heuristic import HeuristicPolicy  # noqa: E402
from offline_meg_replay import Still, Walk  # noqa: E402
from offline_ranged_replay import load_policy  # noqa: E402
import test_policy_heuristic as scenes  # noqa: E402

DISTANCES = (150, 250, 400, 600, 900)
HEADINGS = range(0, 360, 30)
END = 0.5 + 15 * 0.25 + 2.6


def even(first, dt, *, idle=True, hitch_after=None, hitch=0.0):
    """Decision times from the pose onset: an even cadence starting at the
    first charge sample, optionally one idle decision before it, and
    optionally one decision lengthened by `hitch` after the sample at
    index `hitch_after`."""
    times = [first - dt] if idle else []
    t, index = first, 0
    while t < END:
        times.append(round(t, 6))
        t += dt + (hitch if index == hitch_after else 0.0)
        index += 1
    return times


def _phase(low, high):
    return lambda rng, dt: rng.uniform(low(dt), high(dt))


# (label, dt, schedule(rng) -> (times, missing), extra keyword arguments)
BEAM_ROWS = []
for _dt in (0.1, 0.2, 0.3):
    BEAM_ROWS.append((f"{_dt} s, random phase, idle first", _dt,
                      lambda rng, dt=_dt: (even(rng.uniform(0, dt), dt), ()), {}))
BEAM_ROWS += [
    ("0.3 s, single sample (age 0.2-0.3), idle first", 0.3,
     lambda rng: (even(rng.uniform(0.2, 0.3), 0.3), ()), {}),
    ("0.2 s, late first sight (no idle)", 0.2,
     lambda rng: (even(rng.uniform(0.3, 0.5), 0.2, idle=False), ()), {}),
    ("0.3 s, late first sight (no idle)", 0.3,
     lambda rng: (even(rng.uniform(0.2, 0.5), 0.3, idle=False), ()), {}),
    # Uneven 0.1 s cadence (review of c8116bc): one long decision in the charge.
    ("0.1 s, 0.35 s gap before the first sample", 0.1,
     lambda rng: ([-0.3, 0.4] + even(0.5, 0.1, idle=False), ()), {}),
    ("0.1 s, only sample at 0.45 after a 0.5 s gap", 0.1,
     lambda rng: ([-0.05, 0.45] + even(0.55, 0.1, idle=False), ()), {}),
    ("0.1 s, sample at 0.1 then a 0.4 s gap", 0.1,
     lambda rng: ([-0.05, 0.1] + even(0.5, 0.1, idle=False), ()), {}),
    ("0.1 s, random phase, one 0.3 s hitch in the charge", 0.1,
     lambda rng: (even(rng.uniform(0, 0.1), 0.1, hitch_after=rng.randrange(0, 3), hitch=0.3), ()), {}),
    ("0.1 s, phase 0, one 0.2 s hitch after two samples", 0.1,
     lambda rng: (even(0.0, 0.1, hitch_after=1, hitch=0.2), ()), {}),
    # Missed observation (review of c8116bc): Meg absent from one decision.
    ("0.1 s, Meg missing at 0.15 (samples 0.05, 0.25)", 0.1,
     lambda rng: (even(0.05, 0.1), {2}), {}),
    ("0.1 s, random phase, Meg missing mid-charge", 0.1,
     lambda rng: (even(rng.uniform(0, 0.1), 0.1), {rng.randrange(2, 5)}), {}),
    ("0.1 s, phase 0, spread +-5", 0.1, lambda rng: (even(0.0, 0.1, idle=False), ()), {"spread": 5}),
    ("0.1 s, phase 0, lag 0", 0.1, lambda rng: (even(0.0, 0.1, idle=False), ()), {"lag": 0}),
]


def beam_row(policy_type, schedule, dt, extra):
    rng = random.Random(7)
    hits = presses = 0
    for distance in DISTANCES:
        for heading in HEADINGS:
            times, missing = schedule(rng)
            h, p = scenes._run_meg_volley(policy_type(), scenes._meg_ring(distance, heading), dt=dt,
                                          times=times, missing=missing, **extra)
            hits += h
            presses += p
    return hits, presses


def lunge_row(policy_type, dt):
    return sum(scenes._run_meg_lunge(policy_type(), scenes._meg_ring(distance, heading), dt)
               for distance in (150, 250, 400, 600) for heading in HEADINGS)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("parent", type=Path)
    parser.add_argument("--previous", type=Path, nargs="*", default=[],
                        help="other policy sources to compare, e.g. earlier rounds")
    parser.add_argument("--only", help="run only rows whose label contains this text")
    args = parser.parse_args()
    policies = {"parent": load_policy(args.parent, "synthetic_parent")}
    for number, path in enumerate(args.previous, start=1):
        policies[path.stem] = load_policy(path, f"synthetic_previous_{number}")
    policies["branch"] = HeuristicPolicy
    policies["walk_E"] = lambda: Walk(1)
    policies["still"] = Still
    print("row | " + " | ".join(policies) + "   (beam: hits/attack presses)")
    for label, dt, schedule, extra in BEAM_ROWS:
        if args.only and args.only not in label:
            continue
        cells = [beam_row(policy, schedule, dt, extra) for policy in policies.values()]
        print(f"{label} | " + " | ".join(f"{h}/{p}" for h, p in cells), flush=True)
    for dt in (0.1, 0.2, 0.3):
        label = f"lunge box entries, {dt} s"
        if args.only and args.only not in label:
            continue
        print(f"{label} | " + " | ".join(str(lunge_row(policy, dt)) for policy in policies.values()), flush=True)


if __name__ == "__main__":
    main()
