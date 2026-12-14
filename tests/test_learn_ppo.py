import numpy as np
import pytest
import torch

from agent.env.observations import OBSERVATION_SIZE
from agent.learn.network import ActorCritic, seed_training
from agent.learn.ppo import PPOConfig, PPOTrainer, Rollout, generalised_advantages


class FakeCombat:
    def __init__(self, *, steps=32, outcome="cleared", hidden=0, move_observation=False):
        self.limit = steps
        self.outcome = outcome
        self.hidden = hidden
        self.move_observation = move_observation
        self.actions = []
        self.closed = True

    def reset(self):
        self.actions.clear()
        self.closed = False
        self.observation = np.zeros(OBSERVATION_SIZE, dtype=np.float32)
        return self.observation, {"info": {"hidden": self.hidden}}

    def step(self, action):
        assert not self.closed
        self.actions.append(action.copy())
        if self.move_observation:
            self.observation[0] += 0.1
        finished = len(self.actions) == self.limit
        terminated = finished and self.outcome in ("cleared", "dead")
        truncated = finished and not terminated
        return self.observation, float(action[0] == 2), terminated, truncated, {
            "outcome": self.outcome if finished else None,
            "info": {"hidden": self.hidden, "observation": np.full_like(self.observation, self.hidden)},
        }

    def close(self):
        self.closed = True


def test_ppo_improves_toy_objective():
    seed_training(31)
    policy = ActorCritic()
    trainer = PPOTrainer(policy, PPOConfig(learning_rate=0.012, gamma=0, rollout_steps=8, batch_size=16), seed=31)
    env = FakeCombat()

    @torch.no_grad()
    def success_probability():
        heads, _ = policy(torch.zeros(OBSERVATION_SIZE))
        return float(heads[0].softmax(-1)[2])

    before = success_probability()
    for update in range(1, 5):
        observation, _ = env.reset()
        info, _, steps, metrics = trainer.train_step(env, observation)
        assert info["outcome"] == "cleared"
        assert env.closed
        assert steps == metrics["steps"] == 32
        assert metrics["update"] == update
        assert np.isfinite(metrics["loss"])
    assert success_probability() > before + 0.35


def test_gae_bootstraps_short_rollout_cuts():
    rollout = Rollout(rewards=[1, 2, 3], values=[0.5, 0.25, 0.75], bootstrap_value=1)
    advantages, returns = generalised_advantages(rollout, PPOConfig(gamma=0.5, gae_lambda=1, rollout_steps=2))
    np.testing.assert_allclose(advantages, [1.6875, 2.125, 2.75])
    np.testing.assert_allclose(returns, [2.1875, 2.375, 3.5])


@pytest.mark.parametrize("outcome, expected", [("step_limit", 0.8), ("timeout", 0), ("room_changed", 0), ("dead", 0)])
def test_ppo_bootstrapping_and_input_release(outcome, expected):
    policy = ActorCritic()
    with torch.no_grad():
        policy.critic.weight.zero_()
        policy.critic.bias.fill_(0.8)
    trainer = PPOTrainer(policy, PPOConfig(), seed=0)
    env = FakeCombat(steps=2, outcome=outcome)
    observation, _ = env.reset()
    rollout, info = trainer.collect_episode(env, observation)
    assert rollout.bootstrap_value == pytest.approx(expected)
    assert info["outcome"] == outcome
    assert env.closed


def test_ppo_info_isolation_and_observation_copy():
    policy = ActorCritic()
    config = PPOConfig()
    clean, polluted = FakeCombat(steps=3, move_observation=True), FakeCombat(steps=3, hidden=99, move_observation=True)
    clean_obs, _ = clean.reset()
    polluted_obs, _ = polluted.reset()
    one, _ = PPOTrainer(policy, config, seed=2).collect_episode(clean, clean_obs)
    callbacks = []
    two, _ = PPOTrainer(policy, config, seed=2).collect_episode(polluted, polluted_obs, callbacks.append)
    np.testing.assert_array_equal(one.observations, two.observations)
    np.testing.assert_array_equal(one.actions, two.actions)
    np.testing.assert_allclose(np.stack(two.observations)[:, 0], [0, 0.1, 0.2])
    assert [info["info"]["hidden"] for info in callbacks] == [99, 99, 99]


def test_ppo_releases_input_when_a_step_callback_fails():
    trainer = PPOTrainer(ActorCritic(), PPOConfig(), seed=0)
    env = FakeCombat()
    observation, _ = env.reset()

    def fail(_info):
        raise RuntimeError("logging failed")

    with pytest.raises(RuntimeError, match="logging failed"):
        trainer.collect_episode(env, observation, fail)
    assert env.closed


def test_rollout_keeps_the_sampled_action_and_its_own_probability_after_rerouting():
    class Rerouting(FakeCombat):
        def step(self, action):
            # Reuses and changes its observation array in place, as a real
            # env may: the probability must come from the pre-step copy
            # (review 028).
            self.observation[0] += 2.0
            observation, reward, terminated, truncated, info = super().step(action)
            sent = [3, int(action[1]), int(action[2])]  # the navigator re-routed the movement
            info["applied_action"] = sent
            return observation, reward, terminated, truncated, info

    seed_training(5)
    policy = ActorCritic()
    trainer = PPOTrainer(policy, PPOConfig(rollout_steps=8, batch_size=8), seed=5)
    env = Rerouting(steps=4)
    observation, _ = env.reset()
    applied = []
    rollout, _ = trainer.collect_episode(env, observation, lambda info: applied.append(info["applied_action"]))
    np.testing.assert_array_equal(rollout.actions, env.actions)
    assert any(int(action[0]) != sent[0] for action, sent in zip(rollout.actions, applied))
    for stored, action, log_prob in zip(rollout.observations, rollout.actions, rollout.log_probs):
        act = torch.as_tensor(action).unsqueeze(0)
        before = torch.as_tensor(np.asarray(stored), dtype=torch.float32).unsqueeze(0)
        after = before.clone()
        after[0, 0] += 2.0
        expected, _, _ = policy.evaluate_actions(before, act)
        post, _, _ = policy.evaluate_actions(after, act)
        assert log_prob == pytest.approx(float(expected.item()), abs=1e-5)
        assert abs(float(post.item()) - float(expected.item())) > 1e-4  # the test can tell the two apart


def test_ppo_masks_unsent_and_watchdog_recovery_steps_without_changing_episode_score():
    class Recovery(FakeCombat):
        def step(self, action):
            obs, reward, terminated, truncated, info = super().step(action)
            index = len(self.actions)
            info["applied_action"] = None if terminated else action.tolist()
            if index == 2:
                info["watchdog_recovery"] = True
            return obs, index, terminated, truncated, info

    trainer = PPOTrainer(ActorCritic(), PPOConfig(), seed=0)
    env = Recovery(steps=4)
    observation, _ = env.reset()
    rollout, _ = trainer.collect_episode(env, observation)
    # The unsent terminal step's reward (4) is the known outcome of the gap
    # after the last stored action, so the clear or death enters the update
    # (reviews 098 r2): the cut there holds 4 + gamma * 0, not a critic guess.
    assert rollout.rewards == [1, 3]
    assert set(rollout.trace_cuts) == {1, 2}
    assert rollout.trace_cuts[2] == pytest.approx(4.0)
    assert (rollout.episode_return, rollout.episode_steps) == (10, 4)

    env = Recovery(steps=1)
    observation, _ = env.reset()
    _, total, steps, update = trainer.train_step(env, observation)
    assert (total, steps, update) == (1, 1, {})


def test_ppo_keeps_the_step_limit_bootstrap_when_the_limit_step_is_masked():
    class LimitRecovery(FakeCombat):
        def step(self, action):
            obs, reward, terminated, truncated, info = super().step(action)
            if len(self.actions) == 2:
                terminated, truncated = False, True
                info["outcome"] = "step_limit"
                info["watchdog_recovery"] = True
            return obs, 1.0, terminated, truncated, info

    trainer = PPOTrainer(ActorCritic(), PPOConfig(), seed=0)
    env = LimitRecovery(steps=5)
    observation, _ = env.reset()
    rollout, _ = trainer.collect_episode(env, observation)
    bootstrap = trainer.policy.value(env.observation)
    assert rollout.rewards == [1.0]
    assert rollout.bootstrap_value == pytest.approx(bootstrap)
    assert rollout.trace_cuts == {1: pytest.approx(1.0 + trainer.config.gamma * bootstrap)}


def test_ppo_ending_inside_an_open_recovery_gap_uses_the_gap_return():
    class LateEnding(FakeCombat):
        def step(self, action):
            obs, _, terminated, truncated, info = super().step(action)
            index = len(self.actions)
            info["applied_action"] = action.tolist()
            if index >= 2:
                info["watchdog_recovery"] = True
            return obs, float(index), terminated, truncated, info

    trainer = PPOTrainer(ActorCritic(), PPOConfig(), seed=0)
    env = LateEnding(steps=3)
    observation, _ = env.reset()
    rollout, _ = trainer.collect_episode(env, observation)
    gamma = trainer.config.gamma
    # Not added to the stored reward (no double count with the cut value), and
    # not lost: the cut is the gap's realised return, 2 + gamma * 3 (+ 0).
    assert rollout.rewards == [1.0]
    assert rollout.trace_cuts == {1: pytest.approx(2.0 + gamma * 3.0)}
    assert (rollout.episode_return, rollout.episode_steps) == (6.0, 3)
    _, returns = generalised_advantages(rollout, trainer.config)
    assert returns[0] == pytest.approx(1.0 + gamma * (2.0 + gamma * 3.0))


def test_gae_cuts_the_trace_at_a_watchdog_intervention():
    rollout = Rollout(rewards=[1, 10], values=[0, 0], trace_cuts={1: 2})
    advantages, _ = generalised_advantages(rollout, PPOConfig(gamma=0.5, gae_lambda=1))
    np.testing.assert_allclose(advantages, [2, 10])
