"""Grouped off-policy estimation for a single residual decision at a time."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch

from .residual import FEATURE_SIZE, OPTIONS
from .residual_data import FEATURE_VERSION, SCHEMA_VERSION
from .residual_live import REWARD, STEP_LIMIT_PENALTY
from .residual_score import PooledScorer, THREATS, compact_features

PENALTIES = (24., 96., 384.)
MIN_GROUPS = 5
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

    @property
    def choice(self):
        return self.randomised & (self.mask.sum(axis=1) > 1)


def _room(data, path, critic, rescue_death):
    features, mask = data["features"], data["mask"]
    if (data["schema_version"].item() != SCHEMA_VERSION or data["feature_version"].item() != FEATURE_VERSION
            or features.shape[1:] != (FEATURE_SIZE,) or mask.shape != (len(features), len(OPTIONS))):
        raise ValueError(f"Incompatible residual rollout {path}")
    if not len(features):
        raise ValueError(f"Empty residual rollout {path}")
    continued, segment, action = data["continued"], data["segment"], data["option"]
    boundary = np.r_[True, segment[1:] != segment[:-1]]
    if np.any(continued & (boundary | (action != np.roll(action, 1)) | (action != OPTIONS.index("walk_away")))):
        raise ValueError(f"Orphaned walk continuation in {path}")
    starts = np.flatnonzero(~continued)
    steps = np.diff(np.r_[starts, len(features)])
    offset = np.arange(len(features)) - np.repeat(starts, steps)
    gamma = float(data["gamma"].item())
    if not 0 < gamma <= 1:
        raise ValueError(f"Invalid gamma in {path}")
    reward = np.add.reduceat(data["reward"] * gamma ** offset, starts)
    probability = np.exp(data["log_prob"][starts])
    mask, action = mask[starts], action[starts]
    if (not mask[:, 0].all() or np.any((action < 0) | (action >= len(OPTIONS)))
            or not mask[np.arange(len(action)), action].all()
            or not np.all((probability > 0) & (probability <= 1)) or not np.isfinite(reward).all()):
        raise ValueError(f"Invalid behaviour or rewards in {path}")
    features = features[starts].astype(np.float32)
    if not np.isfinite(features).all():
        raise ValueError(f"Invalid features in {path}")
    compact, kind = compact_features(features)
    if critic is None:
        prior_value = np.zeros(len(starts))
    else:
        with torch.no_grad():
            prior_value = critic(torch.from_numpy(features)).squeeze(-1).numpy().astype(float)
        if not np.isfinite(prior_value).all():
            raise ValueError("Non-finite prior critic predictions")
    discount = gamma ** steps
    deaths = np.zeros(len(starts), dtype=bool)
    deaths[-1] = rescue_death
    tail = np.full((len(starts), compact.shape[1] + 1), np.nan)
    if data["outcome"].item() == "step_limit":
        if rescue_death:
            # The room was lost. Charge the usual terminal death cost at
            # handoff, without treating rescue actions as randomised choices.
            reward[-1] -= discount[-1] * REWARD.death_penalty
        else:
            reward[-1] -= discount[-1] * STEP_LIMIT_PENALTY
            final = data["final_features"].astype(np.float32)
            if final.shape == (FEATURE_SIZE,) and np.isfinite(final).all():
                tail[-1, :-1] = compact_features(final)[0][0]
                with torch.no_grad():
                    tail[-1, -1] = 0. if critic is None else float(critic(torch.from_numpy(final)).item())
    # Greedy play can inform the critic. Effects require randomised choices.
    randomised = data["arm"].item() == "learner" and data["mode"].item() in ("train", "collect")
    return (compact, kind, mask, action, probability, reward, steps, discount,
            boundary[np.r_[starts[1:], 0]], prior_value, randomised, tail, deaths)


def load_pool(paths, critic=None):
    """Read complete visits; keep missed inputs in their assigned treatment arm."""
    visits = {}
    for path in {Path(path).resolve() for path in paths}:
        # Files normally live in RUN/rollouts. A flat folder is a single run.
        run = path.parent.parent if path.parent.name == "rollouts" else path.parent
        with np.load(path, allow_pickle=False) as data:
            if data["schema_version"].item() != SCHEMA_VERSION or data["feature_version"].item() != FEATURE_VERSION:
                raise ValueError(f"Incompatible residual rollout {path}")
            visit = int(data["visit"].item())
        if (run, visit) in visits:
            raise ValueError(f"Duplicate rollout visit {visit} in {run}")
        visits[run, visit] = path

    previous_run, previous_depth, dead = None, -1, False
    group = -1
    rooms = []
    for (run, _), path in sorted(visits.items()):
        with np.load(path, allow_pickle=False) as data:
            depth = int(data["depth"].item())
            # A won or abandoned attempt also returns to the beginning. Missing
            # depths do not justify splitting a potentially shared build.
            if run != previous_run or dead or (0 <= depth < previous_depth):
                group += 1
                previous_depth = -1
            previous_run = run
            if depth >= 0:
                previous_depth = depth
            outcome = data["outcome"].item()
            rescue_death = outcome == "step_limit" and data["rescue_outcome"].item() == "dead"
            dead = outcome == "dead" or rescue_death
            if not data["usable"].item() or data["arm"].item() == "fallback":
                continue
            *columns, prior, randomised, tail, deaths = _room(data, path, critic, rescue_death)
            count = len(prior)
            rooms.append((*columns, np.full(count, len(rooms)), np.full(count, group),
                          np.full(count, data["region"].item()), prior, np.full(count, randomised), tail, deaths))
    if not rooms:
        raise ValueError("No usable residual visits")
    return Rows(*(np.concatenate(column) for column in zip(*rooms, strict=True)))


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
    bootstrap = np.zeros(len(rows.x))
    bootstrap[limit] = rows.tail[limit, -1] + rows.tail[limit] @ beta
    return rows.prior_value + x @ beta, bootstrap


def fitted_trace(rows, returns, train, lam):
    values, bootstrap = _critic(rows, returns, train)
    return trace_reward(rows, values, lam, bootstrap)


def ipw(rows, outcome, option):
    """Horvitz-Thompson contrast on rows where both actions are available."""
    return outcome * ((rows.action == option).astype(float) - (rows.action == 0)) / rows.probability


def _fit(rows, outcome, train, penalty):
    train = train & rows.choice
    x = rows.x
    width = x.shape[1]
    coefficients = np.zeros((len(OPTIONS) - 1, width))
    covariance = np.zeros((len(OPTIONS) - 1, width, width))
    supported = np.zeros(len(OPTIONS) - 1, dtype=bool)
    for option in range(1, len(OPTIONS)):
        subset = train & rows.mask[:, option]
        group = rows.group[subset]
        action = rows.action[subset]
        if min(len(np.unique(group[action == arm])) for arm in (0, option)) < 2:
            continue
        y = ipw(rows, outcome, option)[subset]
        raw = x[subset]
        centre = raw.mean(axis=0)
        centre[0] = 0.
        design = raw - centre
        shrinkage = np.full(width, penalty)
        shrinkage[0] = 16.
        inverse = np.linalg.inv(design.T @ design + np.diag(shrinkage))
        beta = inverse @ (design.T @ y)
        residual = y - design @ beta
        scores = design * residual[:, None]
        groups, index = np.unique(group, return_inverse=True)
        cluster = np.zeros((len(groups), width))
        np.add.at(cluster, index, scores)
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


def _choose_penalty(rows, returns, train, seed, lam):
    splits = folds(rows.group[train], seed, count=3)
    if len(splits) < 3:
        return PENALTIES[-1]
    errors = np.zeros(len(PENALTIES))
    for split in splits:
        held = np.zeros(len(train), dtype=bool)
        held[train] = split
        inner_train = train & ~held
        outcome = fitted_trace(rows, returns, inner_train, lam)
        for index, penalty in enumerate(PENALTIES):
            scorer = _fit(rows, outcome, inner_train, penalty)
            prediction = rows.x @ scorer.coefficients.T
            for option in range(1, len(OPTIONS)):
                subset = held & rows.choice & rows.mask[:, option]
                error = ipw(rows, outcome, option)[subset] - prediction[subset, option - 1]
                errors[index] += error @ error
    return PENALTIES[::-1][np.argmin(errors[::-1])]


def dr_gain(action, probability, outcome, chosen, teacher_value, chosen_value):
    """Value of a single policy choice relative to assigning the teacher."""
    gain = (chosen_value - teacher_value
            + (action == chosen) * (outcome - chosen_value) / probability
            - (action == 0) * (outcome - teacher_value) / probability)
    return np.where(chosen != 0, gain, 0.)


def _interval(numerator, denominator, group, rng, draws):
    _, index = np.unique(group, return_inverse=True)
    total = np.bincount(index, weights=numerator)
    count = np.bincount(index, weights=denominator)
    estimate = float(total.sum() / count.sum()) if count.sum() else None
    groups = int((count > 0).sum())
    result = {"estimate": estimate, "low": None, "high": None, "groups": groups}
    if groups >= MIN_GROUPS:
        sample = rng.integers(0, len(count), size=(draws, len(count)))
        boot_count = count[sample].sum(axis=1)
        valid = boot_count > 0
        limits = np.quantile(total[sample[valid]].sum(axis=1) / boot_count[valid], (.025, .975))
        result.update(low=float(limits[0]), high=float(limits[1]))
    return result


def fit_pool(rows, *, seed, lam=DEFAULT_LAMBDA, draws=999):
    """Fit outside each held attempt. Release an all-data fit after the value gate."""
    if not .9 <= lam <= .98 or draws < 100:
        raise ValueError("Expected lambda in [.9, .98] and at least 100 bootstrap draws")
    n = len(rows.x)
    groups = np.unique(rows.group)
    rng = np.random.default_rng(seed)
    possible = rows.choice
    outcome = np.zeros(n)
    chosen = np.zeros(n, dtype=int)
    gain = np.zeros(n)
    returns = trace_reward(rows, np.zeros(n), 1.)
    penalties = []
    for index, held in enumerate(folds(rows.group, seed)):
        train = ~held
        # A single attempt can still give descriptive randomisation contrasts,
        # with raw returns and no learned nuisance or candidate policy.
        estimate = fitted_trace(rows, returns, train, lam) if train.any() else returns
        outcome[held] = estimate[held]
        if len(groups) < 3:
            continue
        penalty = _choose_penalty(rows, returns, train, seed + index + 1, lam)
        penalties.append(penalty)
        scorer = _fit(rows, estimate, train, penalty)
        selected = held & possible
        chosen[selected], _ = scorer.choose(rows.x[selected], rows.mask[selected])
        teacher = train & possible & (rows.action == 0)
        baseline = np.zeros(n)
        # A regularised outcome baseline is optional for identification. Fit
        # it with assignment weights on both sides of the normal equations.
        if teacher.any():
            weights = rows.probability[teacher] ** -.5
            baseline = rows.x @ _ridge(rows.x[teacher] * weights[:, None], estimate[teacher] * weights,
                                       np.full(rows.x.shape[1], 96.))
        adjustment = np.column_stack((np.zeros(n), rows.x @ scorer.coefficients.T))
        gain[selected] = dr_gain(rows.action[selected], rows.probability[selected], estimate[selected],
                                 chosen[selected], baseline[selected],
                                 baseline[selected] + adjustment[selected, chosen[selected]])

    effects = {}
    strata = [("overall", np.ones(n, dtype=bool))]
    strata += [(f"region:{region}", rows.region == region) for region in np.unique(rows.region)]
    strata += [(f"cue:{kind}", rows.kind == index) for index, kind in enumerate(THREATS)]
    for option, name in enumerate(OPTIONS[1:], 1):
        eligible = possible & rows.mask[:, option]
        effect = ipw(rows, outcome, option)
        for label, member in strata:
            subset = member & eligible
            if subset.any():
                effects[name, label] = _interval(effect[subset], np.ones(subset.sum()), rows.group[subset], rng, draws)
                effects[name, label]["choices"] = int(subset.sum())
                effects[name, label]["trials"] = int(np.sum(rows.action[subset] == option))
                effects[name, label]["teacher_trials"] = int(np.sum(rows.action[subset] == 0))
                if not effects[name, label]["trials"] or not effects[name, label]["teacher_trials"]:
                    effects[name, label].update(low=None, high=None)

    # Room value sums local gains over choice states and divides by all
    # stochastic learner rooms, including rooms with zero decisions to override.
    _, first = np.unique(rows.room[rows.randomised], return_index=True)
    room = np.zeros(n)
    room[np.flatnonzero(rows.randomised)[first]] = 1.
    choice_value = _interval(gain, possible, rows.group, rng, draws)
    room_value = _interval(gain, room, rows.group, rng, draws)
    accepted = (choice_value["low"] is not None and room_value["low"] is not None
                and min(choice_value["low"], room_value["low"]) > 0)
    scorer = None
    if accepted:
        train = np.ones(n, dtype=bool)
        estimate = fitted_trace(rows, returns, train, lam)
        scorer = _fit(rows, estimate, train, _choose_penalty(rows, returns, train, seed, lam))
    return {"effects": effects, "choice_value": choice_value, "room_value": room_value,
            "chosen": chosen, "scorer": scorer, "penalties": penalties}
