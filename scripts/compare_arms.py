"""Compare the learner with the teacher over `--evaluate` sessions, by rules fixed before the first one.

Every visit counts for the arm it was assigned to, also after a fault, a fallback or a rescue. The endpoint is the
visit's undiscounted return, with the rescue's HP loss and death and the step limit's penalty charged. It is adjusted
for what was known before the visit: the critic's value of the first state, the hero's share of HP and the region.
Errors are clustered by escape attempt. The first call writes the number of sessions beside the run folders. There is
no verdict before that number is reached, and none that visits without an archive could overturn. The learner is not
called better while it dies in a larger share of its visits than the teacher.
"""

import argparse
from collections import Counter
import json
from pathlib import Path
import random

import numpy as np

from agent.learn.pooled import UNSEEN_BEST, UNSEEN_WORST, _episode_deaths, _t95
from agent.learn.residual_live import REWARD, cut_penalty

ENDPOINT = "undiscounted visit return, rescue loss and death and step limit charged, v2"
MIN_ATTEMPTS = 8
ENDED_WELL = ("cleared", "room_changed", "stopped", "interrupted", "")  # a rescue with another end failed


def archives(run):
    return sorted((run / "rollouts").glob("room_*.npz"))


def _episodes(run):
    path = run / "episodes.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.is_file() else []


def evaluation_of(run):
    """(checkpoint, seed) of an evaluation session, or None for any other folder."""
    if (run / "meta.json").is_file():
        meta = json.loads((run / "meta.json").read_text())
        residual = (meta.get("configs") or {}).get("residual_collection") or {}
        return (residual.get("checkpoint"), meta.get("seed")) if residual.get("mode") == "evaluate" else None
    for path in archives(run)[:1]:
        with np.load(path, allow_pickle=False) as data:
            if "mode" in data and data["mode"].item() == "evaluate" and "assignment_seed" in data:
                return data["checkpoint"].item(), int(data["assignment_seed"].item())
    return None


def gather(runs):
    """Every visit of these sessions: (records, {run: seed}, checkpoint)."""
    sessions, checkpoints = {}, set()
    for run in runs:
        found = evaluation_of(run)
        if found is None:
            raise ValueError(f"Not an evaluation session: {run}")
        checkpoint, seed = found
        if seed in sessions.values():
            raise ValueError("Evaluation sessions share an assignment seed")
        sessions[run] = seed
        checkpoints.add(checkpoint)
    if len(checkpoints) != 1 or not next(iter(checkpoints)):
        raise ValueError("Supply sessions evaluating one frozen checkpoint")
    checkpoint = checkpoints.pop()
    records = [_visit(path, run, seed, checkpoint) for run, seed in sessions.items() for path in archives(run)]
    records.sort(key=lambda row: (row["run"], row["visit"]))
    if len({(row["run"], row["visit"]) for row in records}) != len(records):
        raise ValueError("Duplicate evaluation visit")
    return records, sessions, checkpoint


def _visit(path, run, seed, checkpoint):
    with np.load(path, allow_pickle=False) as data:
        def get(key):
            return data[key].item()

        if get("mode") != "evaluate" or "arm_probability" not in data or get("arm_probability") != .5:
            raise ValueError(f"Visit lacks independent evaluation assignment: {path}")
        if int(get("assignment_seed")) != seed or get("checkpoint") != checkpoint:
            raise ValueError(f"Visit of another seed or checkpoint: {path}")
        hp, maximum = get("hp_start"), get("max_hp_start")
        limited = get("outcome") == "step_limit"
        dead = get("outcome") == "dead" or limited and get("rescue_outcome") == "dead"
        value = float(data["reward"].sum()) - sum(cut_penalty(str(reason)) for reason in data["terminal_reason"])
        value -= REWARD.hero_damage_weight * get("rescue_loss")
        if dead and limited:
            value -= REWARD.death_penalty
        final_hp = get("rescue_hp_end") if limited and np.isfinite(get("rescue_hp_end")) else get("hp_end")
        # An archive without a step still names its episode.
        last = int(get("last_episode")) if "last_episode" in data else 0
        episode = data["episode"] if len(data["episode"]) else [last]
        return {
            "run": run, "visit": int(get("visit")), "depth": get("depth"), "region": get("region"),
            "room": get("room") if "room" in data else None, "first": int(episode[0]), "last": max(last, int(episode[-1])),
            "arm": get("assigned_arm"), "dead": dead,
            "failed": dead or limited and get("rescue_outcome") not in ENDED_WELL,
            "return": value, "critic": get("first_value"),
            "hp": hp / maximum if maximum > 0 else np.nan, "hp_lost": hp - final_hp,
        }


def check_complete(sessions, checkpoint):
    """Refuse a call that leaves out an evaluation of this checkpoint lying beside the others."""
    parents = {run.parent for run in sessions}
    if len(parents) != 1:
        raise ValueError("The run folders must lie side by side")
    parent = parents.pop()
    left_out = [run.name for run in sorted(parent.iterdir()) if run.is_dir() and run not in sessions
                and (found := evaluation_of(run)) is not None and found[0] == checkpoint
                and (archives(run) or _episodes(run))]  # a session without a fight has nothing to tell
    if left_out:
        raise ValueError(f"Sessions of this checkpoint are left out: {', '.join(left_out)}")


def unrecorded(records, sessions):
    """The visits without an archive, as (run, visit, arm). The seed tells which arm each had drawn."""
    lost = []
    for run, seed in sessions.items():
        own = [row for row in records if row["run"] == run]
        found = {row["visit"]: row["arm"] for row in own}
        last = max((row["last"] for row in own), default=0)
        place = (own[-1]["room"], own[-1]["depth"]) if own else None
        end = max(found, default=0)
        for row in _episodes(run):  # fights after the last archive
            here = row.get("room"), row.get("depth")
            if row["episode"] > last and here != place:
                place = here
                end += 1
        draw = random.Random(seed)
        for visit in range(1, end + 1):
            arm = "learner" if draw.random() < .5 else "teacher"  # as ResidualRun.arm draws it
            if found.get(visit, arm) != arm:
                raise ValueError(f"Visit {visit} of {run} was not assigned by its seed")
            if visit not in found:
                lost.append((run, visit, arm))
    return lost


def bounded(records, lost, favoured):
    """Add the lost visits at their best for the `favoured` arm and at their worst for the other."""
    if not lost:
        return records
    worst = min(UNSEEN_WORST, *(row["return"] for row in records))
    best = max(UNSEEN_BEST, *(row["return"] for row in records))
    # Typical covariates: marked as missing, one visit alone would be explained away.
    typical = {key: float(np.mean([row[key] for row in records if np.isfinite(row[key])] or [0.]))
               for key in ("critic", "hp")}
    filled = list(records)
    for run, visit, arm in lost:
        near = min(records, key=lambda row: (row["run"] != run, abs(row["visit"] - visit)))
        good = arm == favoured
        filled.append({**near, **typical, "run": run, "visit": visit, "arm": arm, "dead": False,
                       "first": near["last"], "failed": not good, "return": best if good else worst})
    return sorted(filled, key=lambda row: (row["run"], row["visit"]))


def death_share(records, arm):
    return float(np.mean([row["failed"] for row in records if row["arm"] == arm] or [0.]))


def verdict(records, lost):
    """(text, interval of the archived visits). None for the interval if the data can't support one."""
    result = adjusted(records) if records else None
    if result is None:
        return "No verdict: too few attempts, or an arm is missing.", None
    better, worse = result[1] > 0, result[2] < 0
    if not better and not worse:
        return "No difference per room is shown.", result
    cautious = bounded(records, lost, "teacher" if better else "learner")
    if lost:
        bound = adjusted(cautious)
        if bound is None or not (bound[1] > 0 if better else bound[2] < 0):
            return (f"No verdict: {len(lost)} visits have no archive, and set against the result they could "
                    "overturn it."), result
    if worse:
        return "The learner is worse per room.", result
    learner, teacher = (death_share(cautious, arm) for arm in ("learner", "teacher"))
    if learner > teacher:
        return (f"No verdict: the return is higher, but the learner died in {learner:.1%} of its visits and the "
                f"teacher in {teacher:.1%}{' (lost visits set against the learner)' if lost else ''}."), result
    return "The learner is better per room.", result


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
    path = next(iter(sessions)).parent / f"comparison_{checkpoint[:12]}.json"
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
    parser.add_argument("runs", metavar="RUN", nargs="+", type=Path, help="run folders of --evaluate sessions")
    parser.add_argument("--sessions", type=int, required=True, help="number of sessions, fixed by the first call")
    args = parser.parse_args(argv)
    if args.sessions < 1:
        parser.error("--sessions must be positive")
    runs = {path.resolve() for path in args.runs}
    if wrong := [str(run) for run in runs if not run.is_dir()]:
        parser.error(f"Supply whole run folders, not {', '.join(wrong)}")
    try:
        records, sessions, checkpoint = gather(sorted(runs))
        check_complete(sessions, checkpoint)
        lost = unrecorded(records, sessions)
        plan = fixed_plan(sessions, checkpoint, args.sessions)
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))
    print(f"Plan: {plan}")
    print("The claim is per room visit only. Whole runs would need an assignment by escape attempt.")
    lost_arms = Counter(arm for _, _, arm in lost)
    for arm in ("teacher", "learner"):
        subset = [row for row in records if row["arm"] == arm]
        hp = [row["hp_lost"] for row in subset if np.isfinite(row["hp_lost"])]
        print(f"{arm}: {len(subset)} visits ({lost_arms[arm]} more without an archive), deaths and failed rescues "
              f"{sum(row['failed'] for row in subset)} ({death_share(subset, arm):.1%}), net HP lost a visit "
              f"{np.mean(hp) if hp else np.nan:.2f} ({len(hp)} known)")
    if len(sessions) < args.sessions:
        print(f"No verdict before {args.sessions} sessions ({len(sessions)} supplied).")
        return 0
    text, result = verdict(records, lost)
    if result is not None:
        print("Learner minus teacher, adjusted return a visit: {:+.4f}, 95% CI [{:+.4f}, {:+.4f}], {} attempts"
              .format(*result))
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
