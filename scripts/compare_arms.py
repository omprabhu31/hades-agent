"""Compare the learner with the teacher over `--evaluate` sessions, by rules fixed before the first one.

Every visit counts for the arm it was assigned to, also after a fault, a fallback or a rescue. The endpoint is the
visit's discounted return with a rescue's death charged, adjusted for what was known before the visit: the critic's
value of the first state, the hero's share of HP and the region. Errors are clustered by escape attempt. The first
call writes the number of sessions beside the run folders, and there is no verdict before that number is reached.
"""

import argparse
import json
from pathlib import Path
import random

import numpy as np

from agent.learn.pooled import _episode_deaths, _t95, rollout_run
from agent.learn.residual_live import REWARD

ENDPOINT = "discounted visit return, rescue death charged, v1"
MIN_ATTEMPTS = 8


def visits(paths):
    records = []
    sessions, seeds, checkpoints = {}, {}, set()
    for path in paths:
        run = rollout_run(path)
        with np.load(path, allow_pickle=False) as data:
            def get(key):
                return data[key].item()

            if get("mode") != "evaluate" or "arm_probability" not in data or get("arm_probability") != .5:
                raise ValueError(f"Visit lacks independent evaluation assignment: {path}")
            seed = int(get("assignment_seed"))
            if seeds.setdefault(seed, run) != run:
                raise ValueError("Evaluation sessions share an assignment seed")
            if sessions.setdefault(run, seed) != seed:
                raise ValueError("Evaluation session changed assignment seed")
            checkpoints.add(get("checkpoint"))
            hp, maximum = get("hp_start"), get("max_hp_start")
            rescue_death = get("outcome") == "step_limit" and get("rescue_outcome") == "dead"
            gamma, rewards = get("gamma"), data["reward"]
            value = float(rewards @ gamma ** np.arange(len(rewards)))
            if rescue_death:
                value -= gamma ** len(rewards) * REWARD.death_penalty
            final_hp = get("rescue_hp_end")
            if not np.isfinite(final_hp):
                final_hp = get("hp_end")
            episode = data["episode"]
            records.append({
                "run": run, "visit": int(get("visit")), "depth": get("depth"), "region": get("region"),
                "first": int(episode[0]) if len(episode) else 0, "last": int(episode[-1]) if len(episode) else 0,
                "arm": get("assigned_arm"), "dead": get("outcome") == "dead" or rescue_death,
                "return": value, "critic": get("first_value"),
                "hp": hp / maximum if maximum > 0 else np.nan, "hp_lost": hp - final_hp,
            })
    if len(checkpoints) != 1 or not next(iter(checkpoints)):
        raise ValueError("Supply visits evaluating one frozen checkpoint")
    records.sort(key=lambda row: (row["run"], row["visit"]))
    if len({(row["run"], row["visit"]) for row in records}) != len(records):
        raise ValueError("Duplicate evaluation visit")
    return records, sessions, next(iter(checkpoints))


def unrecorded(records, sessions):
    """Count by arm the visits without an archive. The seed tells which arm each had drawn."""
    lost = dict.fromkeys(("teacher", "learner"), 0)
    for run, seed in sessions.items():
        found = {row["visit"]: row["arm"] for row in records if row["run"] == run}
        draw = random.Random(seed)
        for visit in range(1, max(found) + 1):
            arm = "learner" if draw.random() < .5 else "teacher"  # as ResidualRun.arm draws it
            if found.get(visit, arm) != arm:
                raise ValueError(f"Visit {visit} of {run} was not assigned by its seed")
            lost[arm] += visit not in found
    return lost


def attempts(records):
    """Number the escape attempts. One ends at a death, a fall in depth or with its session."""
    groups, group, old = [], -1, None
    for row in records:
        if old is None or row["run"] != old["run"]:
            new, deaths = True, _episode_deaths(row["run"])
        else:
            new = (old["dead"] or 0 <= row["depth"] < old["depth"]
                   or bool(old["last"] and row["first"] and any(old["last"] <= i < row["first"] for i in deaths)))
        group += new
        groups.append(group)
        old = row
    return np.array(groups)


def adjusted(records):
    """(learner minus teacher, low, high, attempts), or None if the data can't support an interval."""
    group = attempts(records)
    count = group[-1] + 1
    learner = np.array([row["arm"] == "learner" for row in records], dtype=float)
    outcome = np.array([row["return"] for row in records])
    known = np.array([(row["critic"], row["hp"]) for row in records], dtype=float)
    region = np.array([row["region"] for row in records])
    missing = ~np.isfinite(known)
    nuisance = np.column_stack((np.ones(len(records)), np.where(missing, 0., known), missing,
                                *[region == name for name in np.unique(region)[1:]]))
    # Take the covariates out of the assignment, then sum its score by attempt.
    treatment = learner - nuisance @ np.linalg.lstsq(nuisance, learner, rcond=None)[0]
    information = treatment @ treatment
    x = np.column_stack((learner, nuisance))
    beta, _, rank, _ = np.linalg.lstsq(x, outcome, rcond=None)
    if information < 1e-10 or count < MIN_ATTEMPTS or len(x) <= rank:
        return None
    score = np.bincount(group, weights=treatment * (outcome - x @ beta))
    correction = count / (count - 1) * (len(x) - 1) / (len(x) - rank)
    margin = _t95(int(count) - 1) * np.sqrt(correction * (score @ score)) / information
    return beta[0], beta[0] - margin, beta[0] + margin, int(count)


def fixed_plan(sessions, checkpoint, number):
    """Write or check the plan. A session once shown can't be left out later."""
    path = min(run.parent for run in sessions) / f"comparison_{checkpoint[:12]}.json"
    names = sorted(run.name for run in sessions)
    plan = {"sessions": number, "checkpoint": checkpoint, "endpoint": ENDPOINT}
    shown = []
    if path.exists():
        old = json.loads(path.read_text())
        shown = old.pop("shown")
        if old != plan:
            raise ValueError(f"The comparison was fixed with other settings in {path}")
    if left_out := sorted(set(shown) - set(names)):
        raise ValueError(f"Sessions of this comparison are left out: {', '.join(left_out)}")
    if len(names) > number:
        raise ValueError(f"The comparison is fixed at {number} sessions; {len(names)} supplied")
    path.write_text(json.dumps({**plan, "shown": names}, indent=1) + "\n")
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("rollouts", metavar="ROLLOUTS", nargs="+", type=Path,
                        help="run folders, or visit .npz files")
    parser.add_argument("--sessions", type=int, required=True, help="number of sessions, fixed by the first call")
    args = parser.parse_args(argv)
    if args.sessions < 1:
        parser.error("--sessions must be positive")
    paths = set()
    for path in args.rollouts:
        if path.is_dir():
            folder = path / "rollouts" if (path / "rollouts").is_dir() else path
            found = [item.resolve() for item in folder.glob("room_*.npz")]
            if not found:
                parser.error(f"No room archives in {folder}")
            paths.update(found)
        else:
            paths.add(path.resolve())
    try:
        records, sessions, checkpoint = visits(paths)
        lost = unrecorded(records, sessions)
        plan = fixed_plan(sessions, checkpoint, args.sessions)
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))
    print(f"Plan: {plan}")
    print("The claim is per room visit only. Whole runs would need an assignment by escape attempt.")
    for arm in ("teacher", "learner"):
        subset = [row for row in records if row["arm"] == arm]
        hp = [row["hp_lost"] for row in subset if np.isfinite(row["hp_lost"])]
        print(f"{arm}: {len(subset)} visits ({lost[arm]} more without an archive), "
              f"{sum(row['dead'] for row in subset)} deaths, net HP lost a visit "
              f"{np.mean(hp) if hp else np.nan:.2f} ({len(hp)} known). Secondary, no verdict.")
    if len(sessions) < args.sessions:
        print(f"No verdict before {args.sessions} sessions ({len(sessions)} supplied).")
        return 0
    result = adjusted(records)
    if result is None:
        print("No verdict: too few attempts, or an arm is missing.")
        return 0
    estimate, low, high, count = result
    print(f"Learner minus teacher, adjusted return a visit: {estimate:+.4f}, 95% CI [{low:+.4f}, {high:+.4f}], "
          f"{count} attempts")
    print("The learner is better per room." if low > 0 else
          "The learner is worse per room." if high < 0 else "No difference per room is shown.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
