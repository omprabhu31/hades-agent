"""Portable per-decision residual traces and their semi-Markov reconstruction."""

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from .residual import FEATURE_SIZE, FEATURE_VERSION, OFFLINE_FEATURE_VERSIONS, OPTIONS, State
from .residual_ppo import Transition

SCHEMA_VERSION = 3
READABLE_SCHEMAS = (2, SCHEMA_VERSION)
UNSENT_ACTION = (-1, -1, -1)


@contextmanager
def atomic_file(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}-", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            yield stream
            stream.flush()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


@dataclass
class Decision:
    state: State
    option: int
    continued: bool
    log_prob: float
    value: float
    proposed: tuple
    selected: tuple
    episode: int
    segment: int
    applied: tuple = UNSENT_ACTION
    reward: float = 0.0
    sent: bool = False
    bootstrap: float = 0.0
    probabilities: np.ndarray | None = None
    cutoff: str = ""
    final_features: np.ndarray | None = None
    environment: bool = False  # the teacher after a fault: reward, but no draw
    replaced: bool = False  # the learner failed after the draw, and the teacher's action went out


def save_rollout(path, decisions, metadata, final_features):
    """Write a complete visit atomically, with no pickled objects."""
    terminal = [(i, row.final_features, row.cutoff) for i, row in enumerate(decisions) if row.cutoff]
    has_distribution = all(row.probabilities is not None for row in decisions)
    distributions = ({"probabilities": np.asarray([row.probabilities for row in decisions]).reshape(-1, len(OPTIONS))}
                     if has_distribution else {})
    with atomic_file(path) as stream:
        np.savez_compressed(
            stream, schema_version=SCHEMA_VERSION if has_distribution else 2, feature_version=FEATURE_VERSION,
            features=np.asarray([row.state.features for row in decisions], dtype=np.float16).reshape(-1, FEATURE_SIZE),
            mask=np.asarray([row.state.mask for row in decisions], dtype=bool).reshape(-1, len(OPTIONS)),
            threat=[row.state.threat for row in decisions],
            headings=[(row.proposed[0], *(row.state.headings or (0, 0, 0, 0)), row.proposed[0])
                      for row in decisions],
            option=np.asarray([row.option for row in decisions], dtype=int), continued=[row.continued for row in decisions],
            environment=[row.environment for row in decisions],
            log_prob=[row.log_prob for row in decisions], value=[row.value for row in decisions],
            proposed=[row.proposed for row in decisions], applied=[row.applied for row in decisions],
            selected=[row.selected for row in decisions], reward=[row.reward for row in decisions],
            sent=[row.sent for row in decisions], bootstrap=[row.bootstrap for row in decisions],
            episode=[row.episode for row in decisions], segment=[row.segment for row in decisions],
            terminal_index=np.array([i for i, _, _ in terminal], dtype=int),
            terminal_reason=np.array([reason for _, _, reason in terminal], dtype=str),
            terminal_features=np.asarray([x for _, x, _ in terminal], dtype=np.float16).reshape(-1, FEATURE_SIZE),
            final_features=np.asarray(final_features, dtype=np.float16), **distributions, **metadata,
        )


class Sequence(list):
    """Transitions of one uninterrupted stretch, with who played it and how."""

    def __init__(self, arm, mode):
        super().__init__()
        self.arm = arm
        self.mode = mode


def load_rollouts(paths, *, usable_only=True):
    """Return a list of transition sequences, split at each retry or pause.

    These are behaviour-policy records. The returned probabilities belong to
    the archived policy, including the pure prior in collection mode. Rooms
    marked unusable (a pause, a stop, a fault) break off without a bootstrap.
    """
    rooms = []
    for path in paths:
        with np.load(path, allow_pickle=False) as data:
            if (data["schema_version"].item() not in READABLE_SCHEMAS or data["feature_version"].item() not in OFFLINE_FEATURE_VERSIONS
                    or data["features"].shape[1:] != (FEATURE_SIZE,) or data["mask"].shape[1:] != (len(OPTIONS),)):
                raise ValueError(f"Incompatible residual rollout {path}")
            if usable_only and not data["usable"].item():
                continue
            gamma = data["gamma"].item()
            columns = [data[key] for key in ("segment", "features", "mask", "threat", "headings", "option",
                                             "continued", "log_prob", "value", "reward", "sent", "bootstrap")]
            previous_segment = None
            for (segment, features, mask, threat, headings, option, continued,
                 log_prob, value, reward, sent, bootstrap) in zip(*columns, strict=True):
                if segment != previous_segment:
                    rooms.append(Sequence(data["arm"].item(), data["mode"].item()))
                    previous_segment = segment
                room = rooms[-1]
                if continued:
                    if not room or room[-1].option != option:
                        raise ValueError(f"Orphaned residual continuation in {path}")
                    row = room[-1]
                else:
                    state = State(features.astype(np.float32), mask, bool(threat), tuple(map(int, headings[1:5])))
                    row = Transition(state, int(option), float(log_prob), float(value), delivered=bool(sent))
                    room.append(row)
                row.add_reward(float(reward), gamma)
                row.delivered &= bool(sent)
                row.bootstrap = float(bootstrap)
    return rooms
