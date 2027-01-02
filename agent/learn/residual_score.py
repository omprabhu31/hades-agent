"""Compact visible-state scorer shared between the offline fit and live decisions."""

import numpy as np
import torch

from agent.env.actions import CALL, MOVEMENTS, AIM_SECTORS
from agent.env.observations import (
    BEAM_FIELDS, CUE_START, ENEMY_CUE_FIELDS, ENEMY_FIELDS, HERO_CUE_FIELDS, HERO_FIELDS,
    MAX_BEAMS, MAX_ENEMIES, OBSERVATION_SIZE,
)

# Import this module after residual has initialised agent.policy.
from .residual import FLAGS, OPTIONS, SHOT_FIELDS, SHOT_KINDS

THREATS = ("windup-or-other", "shot", "beam")
_DISTANCE_SPLIT = .5  # 350 world units, half the residual encoder's threat radius


def compact_features(features):
    """Summarise saved inputs. Cue flags can overlap, so the kind is a proxy."""
    x = np.atleast_2d(features)
    enemies = x[:, len(HERO_FIELDS):len(HERO_FIELDS) + MAX_ENEMIES * len(ENEMY_FIELDS)]
    enemies = enemies.reshape(-1, MAX_ENEMIES, len(ENEMY_FIELDS))
    cues = x[:, CUE_START + len(HERO_CUE_FIELDS):][:, :MAX_ENEMIES * len(ENEMY_CUE_FIELDS)]
    cues = cues.reshape(-1, MAX_ENEMIES, len(ENEMY_CUE_FIELDS))
    windup = cues[:, :, 0].astype(bool)
    windup_slot = windup.argmax(axis=1)
    windup_age = cues[np.arange(len(x)), windup_slot, 1] * windup.any(axis=1)
    beams = x[:, OBSERVATION_SIZE - MAX_BEAMS * len(BEAM_FIELDS):OBSERVATION_SIZE]
    beams = beams.reshape(-1, MAX_BEAMS, len(BEAM_FIELDS))
    active = beams[:, :, 6] > 0
    beam_age = np.where(active, beams[:, :, 5], 1).min(axis=1)
    button = OBSERVATION_SIZE + len(MOVEMENTS)
    shot_start = button + CALL + 1 + AIM_SECTORS + len(FLAGS)
    shot = x[:, shot_start:shot_start + SHOT_FIELDS]
    kind = np.where(shot[:, 5] > 0, 1, np.where(active.any(axis=1), 2, 0))
    age = np.choose(kind, (windup_age, shot[:, 4], beam_age))
    distance = x[:, -1]
    nearest = np.where(enemies[:, 0, -1] > 0, enemies[:, 0, 2], 1)
    compact = np.column_stack((
        np.ones(len(x)), distance, distance < _DISTANCE_SPLIT, x[:, -3:-1],
        age, kind == 1, kind == 2, shot[:, -len(SHOT_KINDS):],
        x[:, button + 1], x[:, -11:-3], x[:, 0],
        enemies[:, :, -1].sum(axis=1) / MAX_ENEMIES, nearest,
    ))
    return compact, kind


class PooledScorer:
    def __init__(self, coefficients, covariance, supported):
        self.coefficients = np.asarray(coefficients, dtype=np.float64)
        self.covariance = np.asarray(covariance, dtype=np.float64)
        self.supported = np.asarray(supported, dtype=bool)

    def payload(self):
        return {key: torch.from_numpy(value) for key, value in vars(self).items()}

    def bounds(self, compact):
        effect = compact @ self.coefficients.T
        variance = np.einsum("ni,aij,nj->na", compact, self.covariance, compact, optimize=len(compact) > 1)
        error = np.sqrt(np.maximum(variance, 0))
        return effect - error, effect + error

    def choose(self, compact, mask):
        lower, upper = self.bounds(compact)
        available = mask[:, 1:] & self.supported
        # Teacher's effect relative to itself is zero. Ties stay with it.
        lower = np.where(available, lower, -np.inf)
        best = lower.argmax(axis=1)
        option = np.where(lower[np.arange(len(best)), best] > 0, best + 1, 0)
        return option, upper

    def probabilities(self, features, mask, *, collect):
        compact, _ = compact_features(features)
        chosen, upper = self.choose(compact, mask[None, :])
        option = int(chosen[0])
        probabilities = np.zeros(len(OPTIONS))
        if collect and mask[1:].any():
            # Every available override gets support. Explore more when any
            # available effect could still be positive or is unmeasured.
            uncertain = (mask[1:] & ((upper[0] >= 0) | ~self.supported)).any()
            explore = .5 if uncertain or option else .1
            probabilities[1:] = (.1 if option else explore) * mask[1:] / mask[1:].sum()
            if option:
                probabilities[option] += explore - .1
            probabilities[0] = 1 - explore
        else:
            probabilities[option] = 1
        return probabilities
