"""Screen candidates for live randomised evaluation using held-attempt room gains."""

from collections import Counter
import math
import json
import warnings
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import torch

from .residual import FEATURE_SIZE, OPTIONS
from .residual_data import FEATURE_VERSION, READABLE_SCHEMAS
from .residual_live import REWARD, STEP_LIMIT_PENALTY
from .residual_score import PooledScorer, THREATS, compact_features

RIDGE = 96.
FIXED_SPLITS = (430, 431, 432, 433, 434)
MIN_GROUPS = 8
DEFAULT_LAMBDA = .95  # candidate pending the simulation sweep


@dataclass
class Rows:
    x: np.ndarray
    kind: np.ndarray
    mask: np.ndarray
    action: np.ndarray
    probability: np.ndarray
    reward: np.ndarray
    steps: np.ndarray
    discount: np.ndarray
    end: np.ndarray
    room: np.ndarray
    group: np.ndarray
    region: np.ndarray
    prior_value: np.ndarray
    randomised: np.ndarray
    tail: np.ndarray
    rescue_death: np.ndarray
    distribution: np.ndarray
    archived_tail: np.ndarray
    diagnostics: dict | None = None

    @property
    def choice(self):
        return self.randomised & (self.mask.sum(axis=1) > 1)


def _distribution(data, indices, mask, action, probability, randomised, path):
    if "probabilities" in data:
        distribution = data["probabilities"][indices]
    elif randomised:
        if data["mode"].item() != "collect" or ("pooled" in data and data["pooled"].item()):
            raise ValueError(f"Schema 2 can reconstruct only prior collection probabilities: {path}")
        keep = float(data["keep"].item())
        count = mask[:, 1:].sum(axis=1)
        other = mask[:, 1:] * ((1 - keep) / count.clip(1))[:, None]
        distribution = np.column_stack((np.where(count > 0, keep, 1.), other))
    else:
        distribution = np.eye(len(OPTIONS))[action]
    if (distribution.shape != mask.shape or not np.isfinite(distribution).all()
            or np.any(distribution < 0) or np.any(distribution[~mask] != 0)
            or not np.allclose(distribution.sum(axis=1), 1.)
            or (randomised and (np.any(distribution[mask] <= 0)
                                or not np.allclose(distribution[np.arange(len(action)), action], probability)))):
        raise ValueError(f"Invalid assignment distribution in {path}")
    return distribution


def _room(data, path, critic, rescue_death):
    full_features, full_mask = data["features"], data["mask"]
    if full_features.shape != (len(full_mask), FEATURE_SIZE) or full_mask.shape[1:] != (len(OPTIONS),):
        raise ValueError(f"Incompatible residual rollout {path}")
    segments = data["segment"]
    terminal = {}
    if "terminal_index" in data:
        terminal = dict(zip(data["terminal_index"], zip(data["terminal_reason"], data["terminal_features"]), strict=True))
    retain = np.ones(len(segments), dtype=bool)
    for row, (reason, _) in terminal.items():
        if reason == "watchdog":
            retain[row + 1:] &= segments[row + 1:] != segments[row]
        elif reason == "watchdog_empty":
            retain[row:] &= segments[row:] != segments[row]
    original = np.flatnonzero(retain)
    if not len(original):
        return None
    continued, segment, action = data["continued"][retain], segments[retain], data["option"][retain]
    boundary = np.r_[True, segment[1:] != segment[:-1]]
    if np.any(continued & (boundary | (action != np.roll(action, 1)) | (action != OPTIONS.index("walk_away")))):
        raise ValueError(f"Orphaned walk continuation in {path}")
    starts = np.flatnonzero(~continued)
    indices = original[starts]
    steps = np.diff(np.r_[starts, len(original)])
    offset = np.arange(len(original)) - np.repeat(starts, steps)
    gamma = float(data["gamma"].item())
    if not 0 < gamma <= 1:
        raise ValueError(f"Invalid gamma in {path}")
    reward = np.add.reduceat(data["reward"][retain] * gamma ** offset, starts)
    probability = np.exp(data["log_prob"][indices])
    mask, action = full_mask[indices], action[starts]
    features = full_features[indices].astype(np.float32)
    if (not mask[:, 0].all() or np.any((action < 0) | (action >= len(OPTIONS)))
            or not mask[np.arange(len(action)), action].all()
            or not np.all((probability > 0) & (probability <= 1))
            or not np.isfinite(reward).all() or not np.isfinite(features).all()):
        raise ValueError(f"Invalid behaviour, features or rewards in {path}")
    randomised = data["arm"].item() == "learner" and data["mode"].item() in ("train", "collect")
    distribution = _distribution(data, indices, mask, action, probability, randomised, path)
    compact, kind = compact_features(features)
    prior = np.zeros(len(indices))
    if critic is not None:
        with torch.no_grad():
            prior = critic(torch.from_numpy(features)).squeeze(-1).numpy().astype(float)
        if not np.isfinite(prior).all():
            raise ValueError("Non-finite prior critic predictions")
    discount = gamma ** steps
    end = boundary[np.r_[starts[1:], 0]]
    deaths = np.zeros(len(starts), dtype=bool)
    deaths[-1] = rescue_death
    tail = np.full((len(starts), compact.shape[1] + 1), np.nan)
    archived = np.zeros(len(starts))
    stored = data["bootstrap"]
    last_inputs = original[np.cumsum(steps) - 1]
    for index in np.flatnonzero(end):
        row = last_inputs[index]
        if rescue_death and index == len(end) - 1:
            reward[index] -= discount[index] * REWARD.death_penalty
            continue
        reason, final = terminal.get(row, ("", None))
        if not reason and row == len(segments) - 1:
            reason = data["outcome"].item()
            if reason in ("step_limit", "stopped", "paused", "interrupted"):
                final = data["final_features"]
        archived[index] = stored[row]
        if final is not None and np.isfinite(final).all():
            penalty = STEP_LIMIT_PENALTY if reason in ("step_limit", "watchdog") else 0.
            reward[index] -= discount[index] * penalty
            archived[index] += penalty
            tail[index, :-1] = compact_features(final)[0][0]
            with torch.no_grad():
                tail[index, -1] = 0. if critic is None else float(critic(torch.from_numpy(final.astype(np.float32))).item())
            # Old interrupted archives stored no continuation value.
            if (data["schema_version"].item() == 2 and reason in ("stopped", "paused", "interrupted")
                    and not stored[row]):
                archived[index] = tail[index, -1]
    return (compact, kind, mask, action, probability, reward, steps, discount,
            end, prior, randomised, tail, deaths, distribution, archived)


def rollout_run(path):
    folder = Path(path).resolve().parent
    return folder.parent if folder.name == "rollouts" else folder


def _episode_deaths(run):
    path = run / "episodes.jsonl"
    if not path.is_file():
        return set()
    with path.open() as stream:
        records = (json.loads(line) for line in stream if line.strip())
        return {row["episode"] for row in records if isinstance(row.get("episode"), int)
                and (row.get("outcome") == "dead" or row.get("rescue_outcome") == "dead")}


def load_pool(paths, critic=None):
    """Load usable decisions and explicitly censored prefixes of incomplete visits."""
    visits = {}
    for path in {Path(path).resolve() for path in paths}:
        run = rollout_run(path)
        with np.load(path, allow_pickle=False) as data:
            if data["schema_version"].item() not in READABLE_SCHEMAS or data["feature_version"].item() != FEATURE_VERSION:
                raise ValueError(f"Incompatible residual rollout {path}")
            visit = int(data["visit"].item())
        if (run, visit) in visits:
            raise ValueError(f"Duplicate rollout visit {visit} in {run}")
        visits[run, visit] = path
    previous_run, previous_depth, previous_episode, dead = None, -1, None, False
    episode_deaths = set()
    group = -1
    rooms = []
    totals, unusable = Counter(), Counter()
    for (run, _), path in sorted(visits.items()):
        with np.load(path, allow_pickle=False) as data:
            depth = int(data["depth"].item())
            episode = data["episode"]
            first_episode = int(episode[0]) if len(episode) and episode[0] > 0 else None
            if run != previous_run:
                episode_deaths = _episode_deaths(run)
                previous_episode = None
                if depth > 1:
                    warnings.warn(f"First archived depth is {depth} in {run}; attempt may be partial", stacklevel=2)
            if previous_episode is not None and first_episode is not None:
                dead |= any(previous_episode <= item < first_episode for item in episode_deaths)
            if run != previous_run or dead or (0 <= depth < previous_depth):
                group += 1
                previous_depth = -1
            previous_run = run
            previous_episode = int(episode[-1]) if first_episode is not None else previous_episode
            if depth >= 0:
                previous_depth = depth
            outcome = data["outcome"].item()
            rescue_death = outcome == "step_limit" and data["rescue_outcome"].item() == "dead"
            dead = outcome == "dead" or rescue_death
            arm = data["arm"].item()
            assigned = data["assigned_arm"].item() if "assigned_arm" in data else arm
            markers = dict(zip(data["terminal_index"], data["terminal_reason"])) if "terminal_index" in data else {}
            cutoff = next((i for i, reason in markers.items() if reason != "step_limit"), -1)
            last_option = int(data["option"][cutoff]) if markers.get(cutoff) != "watchdog_empty" else None
            categories = ((assigned, None), (assigned, last_option))
            totals.update(set(categories))
            if not data["usable"].item() or arm == "fallback":
                unusable.update(set(categories))
                if arm == "fallback" or (cutoff == -1 and outcome not in ("stopped", "paused", "interrupted")):
                    continue
            decoded = _room(data, path, critic, rescue_death)
            if decoded is None:
                continue
            *columns, prior, randomised, tail, deaths, distribution, archived = decoded
            count = len(prior)
            rooms.append((*columns, np.full(count, len(rooms)), np.full(count, group),
                          np.full(count, data["region"].item()), prior, np.full(count, randomised),
                          tail, deaths, distribution, archived))
    if not rooms:
        raise ValueError("No usable residual visits")
    diagnostics = {key: (unusable[key], count) for key, count in totals.items()}
    return Rows(*(np.concatenate(column) for column in zip(*rooms, strict=True)), diagnostics=diagnostics)


def trace_reward(rows, value, lam, bootstrap=None):
    """GAE up to the segment handoff, with lambda applied per underlying input."""
    carry = rows.discount * ~rows.end
    next_value = np.r_[value[1:], 0.]
    delta = rows.reward + carry * next_value - value
    if bootstrap is not None:
        delta += rows.discount * bootstrap
    decay = carry * lam ** rows.steps
    output = np.empty(len(delta))
    trace = 0.
    for index in range(len(delta) - 1, -1, -1):
        trace = delta[index] + decay[index] * trace
        output[index] = trace
    return output


def folds(group, seed, count=5):
    groups = np.unique(group)
    np.random.default_rng(seed).shuffle(groups)
    return [np.isin(group, held) for held in np.array_split(groups, min(count, len(groups)))]


def _ridge(x, y, penalty):
    return np.linalg.solve(x.T @ x + np.diag(penalty), x.T @ y)


def _critic(rows, returns, train):
    # Refit a small correction to the frozen critic on both room arms. The
    # scale of the pretrained prediction can also adapt to the pooled returns.
    x = np.column_stack((rows.x, rows.prior_value))
    penalty = np.full(x.shape[1], 96.)
    penalty[0] = 8.
    beta = _ridge(x[train], (returns - rows.prior_value)[train], penalty)
    limit = np.isfinite(rows.tail).all(axis=1)
    bootstrap = rows.archived_tail.copy()
    bootstrap[limit] = rows.tail[limit, -1] + rows.tail[limit] @ beta
    return rows.prior_value + x @ beta, bootstrap


def fitted_trace(rows, returns, train, lam):
    values, bootstrap = _critic(rows, returns, train)
    return trace_reward(rows, values, lam, bootstrap)


def ipw(rows, outcome, option):
    """Horvitz-Thompson contrast on rows where both actions are available."""
    return outcome * ((rows.action == option).astype(float) - (rows.action == 0)) / rows.probability


def overlap(rows, option):
    teacher, other = rows.distribution[:, 0], rows.distribution[:, option]
    return np.divide(teacher * other, teacher + other, out=np.zeros_like(teacher), where=teacher + other > 0)


def _fit(rows, contrasts, overlaps, train, penalty):
    train = train & rows.choice
    x = rows.x
    width = x.shape[1]
    coefficients = np.zeros((len(OPTIONS) - 1, width))
    covariance = np.zeros((len(OPTIONS) - 1, width, width))
    supported = np.zeros(len(OPTIONS) - 1, dtype=bool)
    dash_weight = sum(weight[train].sum() for weight in overlaps[:3])
    dash_prior = (sum(weight[train] @ effect[train] for weight, effect in
                      zip(overlaps[:3], contrasts[:3], strict=True)) / dash_weight if dash_weight else 0.)
    for option in range(1, len(OPTIONS)):
        subset = train & rows.mask[:, option]
        group = rows.group[subset]
        action = rows.action[subset]
        if min(len(np.unique(group[action == arm])) for arm in (0, option)) < 2:
            continue
        y = contrasts[option - 1][subset]
        raw = x[subset]
        weights = overlaps[option - 1][subset]
        weights /= weights.mean()
        centre = np.average(raw, axis=0, weights=weights)
        centre[0] = 0.
        design = raw - centre
        shrinkage = np.full(width, penalty)
        shrinkage[0] = 24. + .2 * len(y)
        inverse = np.linalg.inv(design.T @ (design * weights[:, None]) + np.diag(shrinkage))
        target = design.T @ (weights * y)
        if option <= 3:
            target[0] += .5 * shrinkage[0] * dash_prior
        beta = inverse @ target
        residual = y - design @ beta
        scores = design * (weights * residual)[:, None]
        groups, index = np.unique(group, return_inverse=True)
        cluster = np.column_stack([np.bincount(index, weights=column, minlength=len(groups))
                                   for column in scores.T])
        # Use the clustered sandwich with a row-level floor, conservative when
        # a few groups cancel. Transform back to the uncentred live features.
        meat = cluster.T @ cluster * len(groups) / (len(groups) - 1) + scores.T @ scores
        transform = np.eye(width)
        transform[0] -= centre
        mapping = transform @ inverse
        covariance[option - 1] = mapping @ meat @ mapping.T
        coefficients[option - 1] = transform @ beta
        supported[option - 1] = True
    return PooledScorer(coefficients, covariance, supported)


def _candidate(rows, outcome, train):
    """Fit a refit-and-majority scorer entirely on the caller's training attempts."""
    contrasts = [ipw(rows, outcome, option) for option in range(1, len(OPTIONS))]
    overlaps = [overlap(rows, option) for option in range(1, len(OPTIONS))]
    scorer = _fit(rows, contrasts, overlaps, train, RIDGE)
    for held in folds(rows.group[train], FIXED_SPLITS[0]):
        subset = train.copy()
        subset[train] = ~held
        if subset.any():
            scorer.members += (_fit(rows, contrasts, overlaps, subset, RIDGE),)
    return scorer


def dr_gain(action, probability, outcome, chosen, teacher_value, chosen_value):
    """Value of a single policy choice relative to assigning the teacher."""
    gain = (chosen_value - teacher_value
            + (action == chosen) * (outcome - chosen_value) / probability
            - (action == 0) * (outcome - teacher_value) / probability)
    return np.where(chosen != 0, gain, 0.)


def _baseline(rows, outcome, train, selected):
    teacher = train & rows.choice & (rows.action == 0)
    weights = rows.probability[teacher] ** -.5
    beta = _ridge(rows.x[teacher] * weights[:, None], outcome[teacher] * weights,
                  np.full(rows.x.shape[1], RIDGE))
    return rows.x[selected] @ beta


_NODES, _WEIGHTS = np.polynomial.legendre.leggauss(24)


@lru_cache(maxsize=128)
def _t95(df):
    """Find the .975 Student quantile by integrating its density."""
    constant = math.exp(math.lgamma((df + 1) / 2) - math.lgamma(df / 2)) / math.sqrt(df * math.pi)
    left, right = 0., 4.
    for _ in range(24):
        middle = (left + right) / 2
        x = middle * (_NODES + 1) / 2
        area = constant * middle / 2 * (_WEIGHTS @ (1 + x * x / df) ** (-(df + 1) / 2))
        if area < .475:
            left = middle
        else:
            right = middle
    return (left + right) / 2


def _interval(numerator, denominator, group):
    _, index = np.unique(group, return_inverse=True)
    total = np.bincount(index, weights=numerator)
    count = np.bincount(index, weights=denominator)
    nonzero = count > 0
    groups = int(nonzero.sum())
    estimate = float(total.sum() / count.sum()) if groups else None
    result = {"estimate": estimate, "low": None, "high": None, "groups": groups}
    if groups >= MIN_GROUPS:
        residual = total[nonzero] - estimate * count[nonzero]
        error = residual.std(ddof=1) / np.sqrt(groups) / count[nonzero].mean()
        margin = _t95(groups - 1) * error
        result.update(low=float(estimate - margin), high=float(estimate + margin))
    return result


def _effects(rows, outcome):
    effects = {}
    strata = [("overall", np.ones(len(outcome), dtype=bool))]
    strata += [(f"region:{region}", rows.region == region) for region in np.unique(rows.region)]
    strata += [(f"cue:{kind}", rows.kind == index) for index, kind in enumerate(THREATS)]
    for option, name in enumerate(OPTIONS[1:], 1):
        eligible = rows.choice & rows.mask[:, option]
        weight = overlap(rows, option)
        effect = weight * ipw(rows, outcome, option)
        for label, member in strata:
            subset = member & eligible
            if subset.any():
                item = _interval(effect[subset], weight[subset], rows.group[subset])
                item.update(choices=int(subset.sum()), trials=int(np.sum(rows.action[subset] == option)),
                            teacher_trials=int(np.sum(rows.action[subset] == 0)))
                if not item["trials"] or not item["teacher_trials"]:
                    item.update(low=None, high=None)
                effects[name, label] = item
    return effects


def _passes_screen(room, observed, look):
    return (room["low"] is not None and room["low"] > 0
            and observed["estimate"] > 0 and look in (4, 8, 12))


def fit_pool(rows, *, seed, lam=DEFAULT_LAMBDA, look=None):
    """Screen a candidate for live evaluation. Improvement requires the live teacher comparison."""
    if not .9 <= lam <= .98:
        raise ValueError("Expected lambda in [.9, .98]")
    n = len(rows.x)
    possible = rows.choice
    returns = trace_reward(rows, np.zeros(n), 1., rows.archived_tail)
    # The same frozen, pre-action baseline is used for the observed-return
    # sensitivity check. Neither its value nor the logged action ends the trace.
    observed = returns - rows.prior_value
    outcome = np.zeros(n)
    votes = np.zeros((n, len(OPTIONS)), dtype=int)
    gain = np.zeros(n)
    gain_observed = np.zeros(n)
    groups = np.unique(rows.group)
    for split_seed in FIXED_SPLITS:
        for held in folds(rows.group, split_seed):
            train = ~held
            estimate = fitted_trace(rows, returns, train, lam) if train.any() else observed
            outcome[held] += estimate[held] / len(FIXED_SPLITS)
            selected = held & possible
            if len(groups) < 3 or not selected.any():
                continue
            scorer = _candidate(rows, estimate, train)
            options, _, _ = scorer.consensus(rows.x[selected], rows.mask[selected])
            votes[np.flatnonzero(selected), options] += 1
            action, probability = rows.action[selected], rows.probability[selected]
            baseline = _baseline(rows, estimate, train, selected)
            adjustment = np.column_stack((np.zeros(selected.sum()), rows.x[selected] @ scorer.coefficients.T))
            gain[selected] += dr_gain(action, probability, estimate[selected], options, baseline,
                                      baseline + adjustment[np.arange(len(options)), options]) / len(FIXED_SPLITS)
            baseline = _baseline(rows, observed, train, selected)
            gain_observed[selected] += dr_gain(action, probability, observed[selected], options,
                                               baseline, baseline) / len(FIXED_SPLITS)

    _, first = np.unique(rows.room[rows.randomised], return_index=True)
    room = np.zeros(n)
    room[np.flatnonzero(rows.randomised)[first]] = 1.
    room_value = _interval(gain, room, rows.group)
    observed_value = _interval(gain_observed, room, rows.group)
    accepted = _passes_screen(room_value, observed_value, look)
    scorer = None
    refit_counts = majority_counts = consensus_counts = None
    agreement = None
    if accepted:
        train = np.ones(n, dtype=bool)
        scorer = _candidate(rows, fitted_trace(rows, returns, train, lam), train)
        actual, refit, _ = scorer.consensus(rows.x[possible], rows.mask[possible])
        majority = scorer.majority(rows.x[possible], rows.mask[possible])
        refit_counts = np.bincount(refit, minlength=len(OPTIONS)) / len(refit)
        majority_counts = np.bincount(majority, minlength=len(OPTIONS)) / len(majority)
        consensus_counts = np.bincount(actual, minlength=len(OPTIONS)) / len(actual)
        agreement = float(np.mean(majority == refit))
        if not actual.any():
            scorer = None
        else:
            scorer.provenance = {"seed": seed, "lambda": lam, "attempts": room_value["groups"], "look": look}
    return {"effects": _effects(rows, outcome), "room_value": room_value, "observed_value": observed_value,
            "choice_value": _interval(gain, possible, rows.group), "votes": votes,
            "chosen": votes.argmax(axis=1), "scorer": scorer, "refit_shares": refit_counts,
            "majority_shares": majority_counts, "consensus_shares": consensus_counts, "agreement": agreement}
