from pathlib import Path

import numpy as np
import pytest
import torch

from agent.learn.pooled import dr_gain, fit_pool, folds, ipw, load_pool, trace_reward
from agent.learn.residual import FEATURE_SIZE, OPTIONS, ResidualPolicy, State
from agent.learn.residual_data import Decision, save_rollout
from agent.learn.residual_ppo import ResidualTrainer, load_checkpoint, save_checkpoint
from agent.learn.residual_score import PooledScorer, compact_features


def decision(option, probability, reward, *, continued=False, sent=True, segment=0):
    mask = np.ones(len(OPTIONS), dtype=bool)
    state = State(np.zeros(FEATURE_SIZE, dtype=np.float32), mask, True)
    action = (0, 0, 0)
    return Decision(state, option, continued, np.log(probability), 0., action, action,
                    0, segment, reward=reward, sent=sent, bootstrap=99.)


def visit(folder, number, depth, rows, **metadata):
    path = folder / f"room_{number:04}.npz"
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
    assert fit_pool(pool, seed=1, draws=100)["scorer"] is None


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
    assert probabilities == pytest.approx([.5, .42, .02, .02, .02, .02])
    option, log_probability, _ = reloaded.decide(state, torch.Generator().manual_seed(3), collect=True)
    assert np.exp(log_probability) == pytest.approx(probabilities[option])
    mask[1] = False
    assert reloaded.pooled.probabilities(features, mask, collect=True) == pytest.approx(
        [.9, 0., .025, .025, .025, .025],
    )
    assert reloaded.decide(state, torch.Generator(), greedy=True)[0] == 0


def test_release_gate_recovers_planted_effect_on_held_attempts(tmp_path):
    paths = []
    for group in range(6):
        rows = []
        for segment in range(80):
            option = segment % 2
            row = decision(option, .5, .3 * option, segment=segment)
            row.state.mask[2:] = False
            rows.append(row)
        paths.append(visit(tmp_path / f"attempt_{group}", 1, 1, rows))
    result = fit_pool(load_pool(paths), seed=2, draws=100)
    assert result["choice_value"]["low"] > 0
    assert result["choice_value"]["estimate"] == pytest.approx(.3)
    assert result["room_value"]["estimate"] == pytest.approx(24.)
    assert result["chosen"].tolist() == [1] * 480
    assert result["scorer"] is not None


def test_rejects_obsolete_features_even_at_the_same_width(tmp_path):
    path = visit(tmp_path, 1, 1, [decision(0, .6, 0.)])
    with np.load(path, allow_pickle=False) as archive:
        data = dict(archive)
    data["feature_version"] = 3
    np.savez(path, **data)
    with pytest.raises(ValueError, match="Incompatible residual rollout"):
        load_pool([path])
