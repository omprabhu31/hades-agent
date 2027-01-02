import json
import random
from pathlib import Path

import numpy as np
import pytest
import torch

from agent.learn.pooled import (
    UNSEEN_BEST, UNSEEN_WORST, _passes_screen, _t95, dr_gain, fit_pool, folds, ipw, load_pool, overlap, trace_reward,
)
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
    assert result["held_disagreement"] == 0
    critic_path, output = tmp_path / "critic.pt", tmp_path / "candidate.pt"
    critic = ResidualPolicy()
    with torch.no_grad():
        for parameter in critic.critic.parameters():
            parameter.zero_()
    save_checkpoint(critic_path, ResidualTrainer(critic))
    assert main([*(str(path) for path in paths), "--critic", str(critic_path),
                 "--out", str(output), "--seed", "9"]) == 0
    provenance = load_checkpoint(output).policy.pooled.provenance
    args = [*(str(path) for path in paths), "--critic", str(critic_path), "--out", str(output)]
    with pytest.raises(SystemExit):
        main([*args, "--seed", "10"])
    saved = output.read_bytes()
    assert main([*args, "--seed", "10", "--exploratory"]) == 0
    assert output.read_bytes() == saved
    log = [json.loads(line) for line in (tmp_path / "pooled_fits.jsonl").read_text().splitlines()]
    assert [(row["settings"]["seed"], row["result"], row["exploratory"]) for row in log] == [
        (9, "passed", False), (10, "refused", False), (10, "passed", True)]
    assert log[0]["look"] == 4 and len(log[0]["settings"]["sessions"]) == 4
    assert provenance["source_features"] == [5]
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


def test_retry_segments_keep_separate_tails(tmp_path):
    prior_limit = decision(0, .6, 2., segment=1)
    prior_limit.bootstrap = 4.
    path = visit(tmp_path, 1, 1, [decision(1, .2, 1.), decision(0, .6, 99.), prior_limit,
                                  decision(0, .6, 3., segment=2)], usable=False)
    rows = load_pool([path])
    assert rows.end.tolist() == [False, True, True, True]
    assert rows.diagnostics["learner", None] == (1, 1)
    assert trace_reward(rows, np.zeros(4), 1., rows.archived_tail) == pytest.approx([90.1, 99., 5.6, 3.])


def old_archive(path, **changes):
    """Turn a saved visit into what the schema 2 collector wrote."""
    with np.load(path, allow_pickle=False) as archive:
        data = {key: value for key, value in archive.items() if not key.startswith("terminal_")}
    for key in ("probabilities", "environment"):
        data.pop(key)
    np.savez(path, **{**data, "schema_version": 2, "feature_version": 4, **changes})
    return path


def test_schema_two_keeps_watchdog_visits_and_bridges_a_pause(tmp_path):
    critic = ResidualPolicy().critic
    with torch.no_grad():
        for parameter in critic.parameters():
            parameter.zero_()
        critic[-1].bias.fill_(2.)
    rows = [decision(1, .08, 1.), decision(0, .6, -1., segment=1)]
    path = old_archive(visit(tmp_path, 1, 1, rows, usable=False, keep=.6, outcome="dead"))
    pool = load_pool([path], critic)
    assert pool.choice.all() and pool.excluded["learner"] == (0, 1) and not pool.bounded
    # The pause after the first row is worth the next state's value, the death nothing.
    assert trace_reward(pool, np.zeros(2), 1., pool.archived_tail) == pytest.approx([1. + .9 * 2., -1.])


@pytest.mark.parametrize("option, bound", [(1, UNSEEN_WORST), (0, UNSEEN_BEST)])
def test_schema_two_fault_is_bounded_against_the_override(tmp_path, option, bound):
    row = decision(option, .08 if option else .6, 0.)
    learner = old_archive(visit(tmp_path, 1, 1, [row], usable=False, keep=.6, arm="fallback",
                                assigned_arm="learner"))
    teacher = old_archive(visit(tmp_path, 2, 2, [decision(0, .6, 0.)], usable=False, keep=.6, arm="fallback",
                                assigned_arm="teacher"))
    pool = load_pool([learner, teacher])
    assert pool.reward == pytest.approx([.9 * bound])
    assert pool.bounded == {"learner": 1}
    assert pool.excluded == {"learner": (0, 1), "teacher": (1, 1)}


def test_draw_without_a_row_is_reported(tmp_path):
    empty = visit(tmp_path, 1, 1, [], outcome="stopped", usable=False, last_draw=3, fault_reason="")
    pool = load_pool([empty, visit(tmp_path, 2, 2, [decision(0, .6, 0.)])])
    assert pool.missing_visits == (("learner", str(empty), 3, "stopped"),)
    assert pool.excluded["learner"] == (1, 2)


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
    assert _passes_screen(room, {"estimate": .2}, 4, 8)
    assert not _passes_screen(room, {"estimate": -.2}, 4, 8)
    assert not _passes_screen(room, {"estimate": .2}, 5, 8)
    assert not _passes_screen({"low": None}, {"estimate": .2}, 4, 8)
    assert not _passes_screen(room, {"estimate": .2}, 4, 7)
    assert _t95(7, .98) == pytest.approx(2.998, abs=.001)


def test_pause_bootstrap_without_step_limit_penalty(tmp_path):
    row = decision(0, .6, .25)
    row.cutoff = "pause"
    row.bootstrap = 2.
    row.final_features = np.zeros(FEATURE_SIZE)
    rows = load_pool([visit(tmp_path, 1, 1, [row], outcome="interrupted", usable=False)])
    assert rows.reward == pytest.approx([.25])
    assert trace_reward(rows, np.zeros(1), 1., rows.archived_tail) == pytest.approx([2.05])


def test_fault_rewards_stay_with_original_draw(tmp_path):
    paths = []
    for group in range(8):
        trace = []
        for segment in range(20):
            option = segment % 2
            row = decision(option, .5, 0., segment=segment)
            row.state.mask[2:] = False
            aftermath = decision(0, 1., -.35 * option, segment=segment)
            aftermath.state.mask[1:] = False
            aftermath.probabilities = aftermath.state.mask.astype(float)
            aftermath.environment = True
            trace.extend((row, aftermath))
        paths.append(visit(tmp_path / f"session_{group // 2}", 1 + group % 2, 1, trace,
                           outcome="dead", arm="fallback", assigned_arm="learner",
                           complete_capture=True, usable=False))
    pool = load_pool(paths)
    assert pool.choice.sum() == 160
    assert np.count_nonzero(pool.reward) == 80
    result = fit_pool(pool, seed=9, look=4)
    assert result["effects"]["dash_away", "overall"]["estimate"] < -.25
    assert result["scorer"] is None


def test_sessions_count_only_with_randomised_learner_rows(tmp_path):
    paths = [visit(tmp_path / name, 1, 1, [decision(0, .6, 0.)], **metadata) for name, metadata in (
        ("learner", {}), ("teacher", {"arm": "teacher"}), ("evaluation", {"mode": "evaluate"}))]
    assert load_pool(paths).sessions == (tmp_path / "learner",)


def evaluation(folder, seed, outcomes, **metadata):
    """Visits with the arms that `seed` draws; `outcomes(visit, learner)` gives the reward."""
    draw, paths = random.Random(seed), []
    for number in range(1, 41):
        learner = draw.random() < .5
        paths.append(visit(folder, number, number % 5, [decision(0, 1., outcomes(number, learner), segment=1)], **{
            "mode": "evaluate", "assigned_arm": "learner" if learner else "teacher", "arm_probability": .5,
            "assignment_seed": seed, "checkpoint": "abc", "first_value": number % 3, "rescue_hp_end": np.nan,
            "hp_start": 45., "max_hp_start": 50., "hp_end": 12., **metadata}))
    return paths


def test_comparison_fixes_its_sessions_and_reads_by_assigned_arm(tmp_path, capsys):
    from scripts.compare_arms import main

    def better(number, learner):
        return number % 3 + .5 * learner + .1 * (number % 2)

    # Faults don't take a visit out of its arm.
    evaluation(tmp_path / "one", 40, better, arm="fallback", usable=False)
    evaluation(tmp_path / "two", 41, better)
    evaluation(tmp_path / "three", 42, better)
    one, two, three = (str(tmp_path / name) for name in ("one", "two", "three"))
    assert main([one, "--sessions", "2"]) == 0
    assert "No verdict before 2 sessions" in capsys.readouterr().out
    for wrong in ([one, "--sessions", "1"], [two, three, "--sessions", "2"], [one, two, three, "--sessions", "2"]):
        with pytest.raises(SystemExit):
            main(wrong)
    assert main([two, one, "--sessions", "2"]) == 0
    output = capsys.readouterr().out
    assert "better per room" in output and "per room visit only" in output and "18 attempts" in output


def test_comparison_refuses_shared_seeds_and_foreign_assignments(tmp_path):
    from scripts.compare_arms import unrecorded, visits

    first = evaluation(tmp_path / "one", 40, lambda *_: 0.)
    second = evaluation(tmp_path / "two", 40, lambda *_: 0.)
    with pytest.raises(ValueError, match="share"):
        visits([*first, *second])
    with pytest.raises(ValueError, match="shared"):
        load_pool([first[0], second[0]])
    records, sessions, _ = visits(first[1:])
    assert sum(unrecorded(records, sessions).values()) == 1
    records[0]["arm"] = "teacher" if records[0]["arm"] == "learner" else "learner"
    with pytest.raises(ValueError, match="not assigned"):
        unrecorded(records, sessions)


def test_comparison_charges_a_rescue_death(tmp_path):
    from scripts.compare_arms import visits

    paths = evaluation(tmp_path / "one", 40, lambda *_: 1., outcome="step_limit", rescue_outcome="dead")
    records, _, _ = visits(paths)
    assert records[0]["dead"] and records[0]["return"] == pytest.approx(1. - .9 * 10.)


def test_nonfinite_pooled_parameters_refused():
    from agent.learn.residual_score import COMPACT_VERSION
    with pytest.raises(ValueError, match="Non-finite"):
        PooledScorer.from_payload({"coefficients": [[float("nan")]], "covariance": [[[0.]]],
                                   "supported": [True], "members": [], "version": COMPACT_VERSION})
