"""Room-batched semi-Markov PPO and portable residual checkpoints."""

from copy import deepcopy
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import torch
from torch.nn import functional as F

from .residual import FEATURE_SIZE, FEATURE_VERSION, OFFLINE_FEATURE_VERSIONS, OPTIONS, ResidualPolicy, State, prior_logits

_VERSION = 2


@dataclass(frozen=True)
class ResidualConfig:
    gamma: float = 0.995
    gae_lambda: float = 0.95
    learning_rate: float = 5e-4
    prior_coefficient: float = 0.01
    uncertainty_coefficient: float = 1.28
    target_kl: float = 0.01
    rollout_choices: int = 1500
    keep: float = .95
    batch_size: int = 256
    epochs: int = 4
    clip_ratio: float = 0.2
    value_coefficient: float = 0.5

    def __post_init__(self):
        if not 0 < self.keep < 1 or self.rollout_choices < 1:
            raise ValueError("Expected a prior strictly between zero and one and a positive choice threshold")


@dataclass
class Transition:
    state: State
    option: int
    log_prob: float
    value: float
    reward: float = 0.0
    steps: int = 0
    delivered: bool = True
    bootstrap: float = 0.0

    def add_reward(self, reward, gamma):
        self.reward += gamma ** self.steps * reward
        self.steps += 1


def advantages(rooms, config):
    """End each trace where the learner hands the room back to the macro."""
    estimated, returns = [], []
    for room in rooms:
        trace, next_value = 0.0, room[-1].bootstrap
        room_advantages = []
        for row in reversed(room):
            discount = config.gamma ** row.steps
            delta = row.reward + discount * next_value - row.value
            # Lambda is per decision, including the decisions inside a hold.
            trace = delta + discount * config.gae_lambda ** row.steps * trace
            room_advantages.append(trace)
            next_value = row.value
        estimated.extend(reversed(room_advantages))
        returns.extend(a + row.value for a, row in zip(reversed(room_advantages), room, strict=True))
    return np.asarray(estimated, dtype=np.float32), np.asarray(returns, dtype=np.float32)


def _kl(log_prob, reference, mask):
    """KL over available actions only, avoiding undefined -inf - -inf."""
    log_prob = log_prob.masked_fill(~mask, 0)
    reference = reference.masked_fill(~mask, 0)
    return (log_prob.exp() * (log_prob - reference)).sum(dim=-1)


class ResidualTrainer:
    def __init__(self, policy, config=ResidualConfig(), *, seed=0):
        self.policy = policy.eval()
        self.config = config
        self.optimizer = torch.optim.Adam(policy.parameters(), lr=config.learning_rate)
        self.sampling = torch.Generator().manual_seed(seed)
        self.shuffle = torch.Generator().manual_seed(seed + 1)
        self.updates = 0
        self.rooms = []
        self.steps = 0
        self.choices = 0

    def add_room(self, room):
        if room:
            self.rooms.append(room)
            self.steps += sum(row.steps for row in room)
            self.choices += sum(row.delivered and int(row.state.mask.sum()) > 1 for row in room)

    def update_ready(self):
        if self.choices < self.config.rollout_choices:
            return None
        # Optimisation can fail after some minibatches have already stepped.
        # Restore both model and optimiser so the last good checkpoint remains usable.
        model = deepcopy(self.policy.state_dict())
        optimizer = deepcopy(self.optimizer.state_dict())
        shuffle = self.shuffle.get_state()
        try:
            metrics = self._update()
            if not all(bool(torch.isfinite(p).all()) for p in self.policy.parameters()):
                raise FloatingPointError("Non-finite residual parameters after PPO")
        except Exception:
            self.policy.load_state_dict(model)
            self.optimizer.load_state_dict(optimizer)
            self.shuffle.set_state(shuffle)
            self.optimizer.zero_grad(set_to_none=True)
            raise
        finally:
            self.policy.eval()
        self.updates += 1
        self.rooms.clear()
        self.steps = 0
        self.choices = 0
        return {"update": self.updates, **metrics}

    def _update(self):
        cfg = self.config
        device = self.policy.device
        rows = [row for room in self.rooms for row in room]
        features = torch.as_tensor(np.stack([row.state.features for row in rows]), device=device)
        mask = torch.as_tensor(np.stack([row.state.mask for row in rows]), device=device)
        threat = torch.tensor([row.state.threat for row in rows], device=device)
        action = torch.tensor([row.option for row in rows], device=device)
        old_log_prob = torch.tensor([row.log_prob for row in rows], device=device)
        choice_states = mask.sum(dim=-1) > 1
        eligible = choice_states & torch.tensor([row.delivered for row in rows], device=device)
        estimated, returns = (torch.as_tensor(values, device=device) for values in advantages(self.rooms, cfg))
        # The forced states still train the critic and carry their reward back
        # to previous choices. There is no actor gradient at those states.
        actor_advantages = estimated[eligible]
        if actor_advantages.numel() > 1:
            estimated[eligible] = ((actor_advantages - actor_advantages.mean())
                                   / (actor_advantages.std(unbiased=False) + 1e-8))
            # Rare overrides otherwise get promoted by noise in a handful of
            # samples. Compare their normalised advantages conservatively
            # against the teacher using the pooled standard error.
            counts = F.one_hot(action[eligible], len(OPTIONS)).sum(dim=0).clamp_min(1)
            by_option = action[eligible]
            uncertainty = (counts[0].reciprocal() + counts[by_option].reciprocal()).sqrt()
            estimated[eligible] -= cfg.uncertainty_coefficient * uncertainty * (by_option != 0)
        prior = prior_logits(mask, threat, cfg.keep)
        choice_features, choice_prior, choice_mask = features[choice_states], prior[choice_states], mask[choice_states]
        with torch.no_grad():
            old_dist = self.policy(choice_features, choice_prior)[0]
        if not bool(torch.isfinite(returns).all() and torch.isfinite(old_log_prob).all()):
            raise FloatingPointError("Non-finite residual rollout")

        totals = dict.fromkeys(("loss", "policy_loss", "value_loss", "prior_kl", "entropy", "clip_fraction"), 0.0)
        count = batches = 0
        kl = 0.0
        early_stop = False
        self.policy.train()
        for _ in range(cfg.epochs):
            order = torch.randperm(len(rows), generator=self.shuffle).to(device)
            for batch in order.split(cfg.batch_size):
                log_dist, values = self.policy(features[batch], prior[batch])
                chosen = eligible[batch]
                dist = log_dist[chosen]
                batch_mask = mask[batch][chosen]
                selected = log_dist.gather(1, action[batch, None]).squeeze(-1)[chosen]
                log_ratio = selected - old_log_prob[batch][chosen]
                ratio = log_ratio.exp()
                n = max(1, int(chosen.sum()))
                adv = estimated[batch][chosen]
                clipped = ratio.clamp(1 - cfg.clip_ratio, 1 + cfg.clip_ratio)
                actor_loss = -torch.minimum(ratio * adv, clipped * adv).sum() / n
                prior_kl = _kl(dist, prior[batch][chosen], batch_mask).sum() / n
                value_loss = F.mse_loss(values, returns[batch])
                loss = actor_loss + cfg.value_coefficient * value_loss + cfg.prior_coefficient * prior_kl
                if not bool(torch.isfinite(loss)):
                    raise FloatingPointError("Non-finite residual PPO loss")
                self.optimizer.zero_grad(set_to_none=True)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.policy.parameters(), 0.5, error_if_nonfinite=True)
                # Adam changes its moments as well as the weights. Revert both
                # if this minibatch would move the whole rollout too far.
                before = deepcopy(self.policy.state_dict())
                optimizer_before = deepcopy(self.optimizer.state_dict())
                self.optimizer.step()
                with torch.no_grad():
                    new_dist = self.policy(choice_features, choice_prior)[0]
                    next_kl = float(_kl(old_dist, new_dist, choice_mask).sum() / max(1, len(old_dist)))
                    if not np.isfinite(next_kl):
                        raise FloatingPointError("Non-finite residual KL")
                    if next_kl > 1.5 * cfg.target_kl:
                        self.policy.load_state_dict(before)
                        self.optimizer.load_state_dict(optimizer_before)
                        early_stop = True
                        break
                    kl = next_kl
                    entropy = -(dist.exp() * dist.masked_fill(~batch_mask, 0)).sum() / n
                    clip_fraction = ((ratio - 1).abs() > cfg.clip_ratio).float().sum() / n
                    for key, metric in zip(totals, (loss, actor_loss, value_loss, prior_kl, entropy, clip_fraction),
                                           strict=True):
                        totals[key] += float(metric) * len(batch)
                count += len(batch)
                batches += 1
            if early_stop:
                break

        overrides = np.bincount([row.option for row in rows], minlength=len(OPTIONS)) / len(rows)
        return {**{key: value / max(1, count) for key, value in totals.items()},
                "steps": self.steps, "choices": self.choices, "transitions": len(rows), "rooms": len(self.rooms), "batches": batches,
                "kl": kl, "early_stop": early_stop,
                "option_shares": dict(zip(OPTIONS, overrides.tolist(), strict=True))}


def _pack(row):
    return (torch.from_numpy(row.state.features), torch.from_numpy(row.state.mask), row.state.threat,
            row.option, row.log_prob, row.value, row.reward, row.steps, row.delivered, row.bootstrap)


def _unpack(row):
    features, mask, threat, *transition = row
    return Transition(State(features.numpy(), mask.numpy(), threat), *transition)


def save_checkpoint(path: Path, trainer: ResidualTrainer):
    """A full checkpoint also exposes the critic weights to the offline trainer."""
    payload = {"version": _VERSION, "feature_size": FEATURE_SIZE,
               "feature_version": FEATURE_VERSION, "config": asdict(trainer.config),
               "policy": trainer.policy.state_dict(), "critic": trainer.policy.critic.state_dict(),
               "optimizer": trainer.optimizer.state_dict(), "updates": trainer.updates,
               "sampling": trainer.sampling.get_state(), "shuffle": trainer.shuffle.get_state(),
               "rooms": [[_pack(row) for row in room] for room in trainer.rooms]}
    if trainer.policy.pooled is not None:
        payload["pooled"] = trainer.policy.pooled.payload()
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}-", delete=False) as handle:
        temporary = Path(handle.name)
        try:
            torch.save(payload, handle)
            handle.flush()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def _load(path, *, critic_only=False):
    payload = torch.load(path, map_location="cpu", weights_only=True)
    compatible = OFFLINE_FEATURE_VERSIONS if critic_only else (FEATURE_VERSION,)
    if (payload.get("version") != _VERSION or payload.get("feature_size") != FEATURE_SIZE
            or payload.get("feature_version") not in compatible):
        raise ValueError(f"Incompatible residual checkpoint {path}")
    return payload


def load_checkpoint(path: Path, device="cpu"):
    payload = _load(path)
    config = payload["config"].copy()
    config.pop("rollout_steps", None)  # format 2 checkpoints from the earlier step threshold
    trainer = ResidualTrainer(ResidualPolicy().to(device), ResidualConfig(**config))
    trainer.policy.load_state_dict(payload["policy"])
    if "pooled" in payload:
        from .residual_score import PooledScorer

        trainer.policy.pooled = PooledScorer.from_payload(payload["pooled"])
    trainer.optimizer.load_state_dict(payload["optimizer"])
    trainer.updates = payload["updates"]
    trainer.sampling.set_state(payload["sampling"])
    trainer.shuffle.set_state(payload["shuffle"])
    for room in payload["rooms"]:
        trainer.add_room([_unpack(row) for row in room])
    return trainer


def load_critic(path: Path, policy: ResidualPolicy):
    """Load the critic alone and return the version of the features it was fitted on."""
    payload = _load(path, critic_only=True)
    policy.critic.load_state_dict(payload["critic"])
    return payload["feature_version"]


def fit_critic(trainer: ResidualTrainer, features, returns, *, epochs: int = 4):
    """Fit the critic on offline (FEATURE_SIZE vector, return) pairs before live PPO."""
    policy, cfg = trainer.policy, trainer.config
    x = torch.as_tensor(features, dtype=torch.float32, device=policy.device)
    y = torch.as_tensor(returns, dtype=torch.float32, device=policy.device)
    if x.ndim != 2 or x.shape[1] != FEATURE_SIZE or y.shape != (len(x),) or not len(x) or epochs < 1:
        raise ValueError("Expected a non-empty batch of residual features and matching scalar returns")
    for _ in range(epochs):
        order = torch.randperm(len(x), generator=trainer.shuffle).to(policy.device)
        for batch in order.split(cfg.batch_size):
            loss = F.mse_loss(policy.critic(x[batch]).squeeze(-1), y[batch])
            if not bool(torch.isfinite(loss)):
                raise FloatingPointError("Non-finite offline critic loss")
            trainer.optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(policy.critic.parameters(), 0.5, error_if_nonfinite=True)
            trainer.optimizer.step()
