from pathlib import Path

import numpy as np
import pytest
import torch

from agent.learn.pooled import _passes_screen, _t95, dr_gain, fit_pool, folds, ipw, load_pool, overlap, trace_reward
from agent.learn.residual import FEATURE_SIZE, OPTIONS, ResidualPolicy, State
from agent.learn.residual_data import Decision, save_rollout
from agent.learn.residual_ppo import ResidualTrainer, load_checkpoint, save_checkpoint
from agent.learn.residual_score import PooledScorer, compact_features


def decision(option, probability, reward, *, continued=False, sent=True, segment=0):
    mask = np.ones(len(OPTIONS), dtype=bool)
    state = State(np.zeros(FEATURE_SIZE, dtype=np.float32), mask, True)
    action = (0, 0, 0)
    return Decision(state, option, continued, np.log(probability), 0., action, action,
                    0, segment, reward=reward, sent=sent)


def visit(folder, number, depth, rows, **metadata):
    path = folder / f"room_{number:04}.npz"
    for row in rows:
        if row.probabilities is None:
            other = row.state.mask.copy()
            other[row.option] = False
            p = np.exp(row.log_prob)
            row.probabilities = other.astype(float) * ((1 - p) / other.sum())
            row.probabilities[row.option] = p
    save_rollout(path, rows, {"visit": number, "depth": depth, "region": "A", "gamma": .9,
                              "arm": "learner", "outcome": "cleared", "usable": True,
                              "mode": "collect", "rescue_outcome": "", **metadata}, np.zeros(FEATURE_SIZE))
    return path


def test_held_walk_keeps_original_propensity_and_unsent_assignment(tmp_path):
    path = visit(tmp_path, 1, 1, [decision(4, .2, 1., sent=False),
                                  decision(4, .2, 2., continued=True),
                                  decision(0, .6, 3.), decision(0, .6, 9., segment=1)])
    rows = load_pool([path])
    assert rows.action.tolist() == [4, 0, 0]
    assert rows.steps.tolist() == [2, 1, 1]
    assert rows.choice.tolist() == [True, True, True]
    assert rows.end.tolist() == [False, True, True]
    assert rows.probability == pytest.approx([.2, .6, .6])
    assert rows.reward == pytest.approx([2.8, 3., 9.])
    assert trace_reward(rows, np.array([.5, 1., 2.]), .95) == pytest.approx([
        2.8 + .9**2 - .5 + (.9 * .95)**2 * 2, 2, 7,
    ])
    assert ipw(rows, np.array([2., 3., 9.]), 4) == pytest.approx([10., -5., -15.])


def test_groups_use_deaths_and_depth_resets_and_omit_fallbacks(tmp_path):
    row = [decision(0, .6, 0.)]
    run = tmp_path / "first" / "rollouts"
    paths = [visit(run, 2, 5, row), visit(run, 1, 5, row),
             visit(run, 3, 6, row, arm="fallback", outcome="dead"),
             visit(run, 4, 7, row), visit(run, 5, 2, row),
             visit(tmp_path / "second" / "rollouts", 1, 2, row, mode="evaluate")]
    pool = load_pool(reversed(paths))
    assert pool.group.tolist() == [0, 0, 1, 2, 3]
    assert pool.choice.tolist() == [True, True, True, True, False]
    for held in folds(pool.group, 1):
        assert set(pool.group[held]).isdisjoint(pool.group[~held])
    assert fit_pool(pool, seed=1, look=4)["scorer"] is None


def test_dr_matches_counterfactual_under_mixed_assignment():
    # Expected gain is .3 even with wrong outcome predictions and different
    # behaviour policies. Decisions proposing the teacher cancel identically.
    actions = np.array([0, 1, 2, 0, 1, 2])
    probabilities = np.array([.6, .3, .1, .3, .2, .5])
    outcome = np.array([.1, .4, -3.] * 2)
    gain = dr_gain(actions, probabilities, outcome, np.array([1, 1, 1, 0, 0, 0]), .5, -.1)
    assert probabilities[:3] @ gain[:3] == pytest.approx(.3)
    np.testing.assert_array_equal(gain[3:], 0.)


def test_rescue_death_ends_attempt_and_charges_terminal_death(tmp_path):
    row = [decision(0, .6, -1.)]
    paths = [visit(tmp_path, 1, 2, row, outcome="step_limit", rescue_outcome="dead"),
             visit(tmp_path, 2, 2, row, outcome="step_limit", rescue_outcome="cleared"),
             visit(tmp_path, 3, 3, row)]
    pool = load_pool(paths)
    assert pool.group.tolist() == [0, 1, 1]
    assert pool.rescue_death.tolist() == [True, False, False]
    assert pool.reward == pytest.approx([-10., -3.7, -1.])
    assert np.isfinite(pool.tail).all(axis=1).tolist() == [False, True, False]


def test_exact_checkpoint_decision_and_sampling(tmp_path):
    features = np.zeros(FEATURE_SIZE, dtype=np.float32)
    width = compact_features(features)[0].shape[1]
    coefficients = np.zeros((len(OPTIONS) - 1, width))
    coefficients[:, 0] = [1., -1., -1., -1., -1.]
    policy = ResidualPolicy()
    policy.pooled = PooledScorer(coefficients, np.zeros((5, width, width)), np.ones(5, dtype=bool))
    path = tmp_path / "pooled.pt"
    save_checkpoint(path, ResidualTrainer(policy))
    reloaded = load_checkpoint(Path(path)).policy
    mask = np.ones(len(OPTIONS), dtype=bool)
    state = State(features, mask, True)
    option, log_probability, _ = reloaded.decide(state, torch.Generator(), greedy=True)
    assert (option, log_probability) == (1, 0.)
    probabilities = reloaded.pooled.probabilities(features, mask, collect=True)
    assert probabilities == pytest.approx([.5, .30, .05, .05, .05, .05])
    option, log_probability, _ = reloaded.decide(state, torch.Generator().manual_seed(3), collect=True)
    assert np.exp(log_probability) == pytest.approx(probabilities[option])
    mask[1] = False
    assert reloaded.pooled.probabilities(features, mask, collect=True) == pytest.approx(
        [.8, 0., .05, .05, .05, .05],
    )
    assert reloaded.decide(state, torch.Generator(), greedy=True)[0] == 0


def test_release_gate_recovers_planted_effect_on_held_attempts(tmp_path):
    from scripts.fit_residual import main

    paths = []
    for group in range(8):
        rows = []
        for segment in range(80):
            option = segment % 2
            row = decision(option, .5, .3 * option, segment=segment)
            row.state.mask[2:] = False
            rows.append(row)
        paths.append(visit(tmp_path / f"session_{group // 2}", 1 + group % 2, 1, rows, outcome="dead"))
    pool = load_pool(paths)
    result = fit_pool(pool, seed=2, look=4)
    assert result["choice_value"]["low"] > 0
    assert result["choice_value"]["estimate"] == pytest.approx(.3)
    assert result["room_value"]["estimate"] == pytest.approx(24.)
    assert result["chosen"].tolist() == [1] * 640
    assert result["scorer"] is not None
    assert fit_pool(pool, seed=9, look=3)["scorer"] is None
    assert fit_pool(pool, seed=9, look=4)["room_value"] == result["room_value"]
    assert result["observed_value"]["estimate"] > 0
    critic_path, output = tmp_path / "critic.pt", tmp_path / "candidate.pt"
    critic = ResidualPolicy()
    with torch.no_grad():
        for parameter in critic.critic.parameters():
            parameter.zero_()
    save_checkpoint(critic_path, ResidualTrainer(critic))
    assert main([*(str(path) for path in paths), "--critic", str(critic_path),
                 "--out", str(output), "--seed", "9"]) == 0
    provenance = load_checkpoint(output).policy.pooled.provenance
    assert provenance["attempts"] == 8 and provenance["look"] == 4 and provenance["seed"] == 9
    assert len(provenance["inputs"]) == len(paths)


def test_rejects_obsolete_features_even_at_the_same_width(tmp_path):
    path = visit(tmp_path, 1, 1, [decision(0, .6, 0.)])
    with np.load(path, allow_pickle=False) as archive:
        data = dict(archive)
    data["feature_version"] = 3
    np.savez(path, **data)
    with pytest.raises(ValueError, match="Incompatible residual rollout"):
        load_pool([path])


def test_schema_two_prior_reconstruction_and_overlap(tmp_path):
    path = visit(tmp_path, 1, 1, [decision(1, .08, 1.), decision(0, .6, 2.)], keep=.6)
    with np.load(path, allow_pickle=False) as archive:
        data = dict(archive)
    data.pop("probabilities")
    data["schema_version"] = 2
    np.savez(path, **data)
    rows = load_pool([path])
    np.testing.assert_allclose(rows.distribution, [[.6, .08, .08, .08, .08, .08]] * 2)
    assert overlap(rows, 1) == pytest.approx([.6 * .08 / .68] * 2)
    assert _t95(7) == pytest.approx(2.3646, abs=.0001)


def test_watchdog_prefix_and_retry_keep_separate_tails(tmp_path):
    cutoff = decision(1, .2, 1.)
    cutoff.cutoff = "watchdog"
    cutoff.bootstrap = 2.
    cutoff.final_features = np.zeros(FEATURE_SIZE)
    prior_limit = decision(0, .6, 2., segment=1)
    prior_limit.bootstrap = 4.
    path = visit(tmp_path, 1, 1, [cutoff, decision(0, .6, 99.), prior_limit,
                                  decision(0, .6, 3., segment=2)], usable=False)
    rows = load_pool([path])
    assert rows.end.tolist() == [True, True, True]
    assert rows.diagnostics["learner", 1] == (1, 1)
    assert trace_reward(rows, np.zeros(3), 1., rows.archived_tail) == pytest.approx([2.8, 5.6, 3.])


def test_checkpoint_majority_and_float16_parity(tmp_path):
    features = np.zeros(FEATURE_SIZE, dtype=np.float32)
    features[-1] = .49999
    compact, _ = compact_features(features)
    assert compact[0, 2] == 0
    width = compact.shape[1]
    coefficient = np.zeros((5, width))
    coefficient[0, 0] = 1
    covariance = np.zeros((5, width, width))
    supported = np.ones(5, dtype=bool)
    agree = PooledScorer(coefficient, covariance, supported)
    abstain = PooledScorer(-coefficient, covariance, supported)
    candidate = PooledScorer(coefficient, covariance, supported, members=(agree, abstain, abstain),
                             provenance={"look": 4})
    policy = ResidualPolicy()
    policy.pooled = candidate
    path = tmp_path / "pool.pt"
    save_checkpoint(path, ResidualTrainer(policy))
    loaded = load_checkpoint(path).policy.pooled
    assert loaded.provenance == {"look": 4}
    choice, refit, _ = loaded.consensus(compact, np.ones((1, 6), dtype=bool))
    assert choice.tolist() == [0]
    assert refit.tolist() == [1]


def test_episode_log_death_in_gap_splits_attempt(tmp_path):
    first = decision(0, .6, 0.)
    second = decision(0, .6, 0.)
    first.episode, second.episode = 3, 6
    paths = [visit(tmp_path / "rollouts", 1, 1, [first]), visit(tmp_path / "rollouts", 2, 2, [second])]
    (tmp_path / "episodes.jsonl").write_text('{"episode": 5, "outcome": "dead"}\n')
    assert load_pool(paths).group.tolist() == [0, 1]


def test_room_screen_checks_observed_return_direction_and_look():
    room = {"low": .1}
    assert _passes_screen(room, {"estimate": .2}, 4)
    assert not _passes_screen(room, {"estimate": -.2}, 4)
    assert not _passes_screen(room, {"estimate": .2}, 5)
    assert not _passes_screen({"low": None}, {"estimate": .2}, 4)


def test_pause_bootstrap_without_step_limit_penalty(tmp_path):
    row = decision(0, .6, .25)
    row.cutoff = "pause"
    row.bootstrap = 2.
    row.final_features = np.zeros(FEATURE_SIZE)
    rows = load_pool([visit(tmp_path, 1, 1, [row], outcome="interrupted", usable=False)])
    assert rows.reward == pytest.approx([.25])
    assert trace_reward(rows, np.zeros(1), 1., rows.archived_tail) == pytest.approx([2.05])
