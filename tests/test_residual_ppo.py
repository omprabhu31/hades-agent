import json
import random
from types import SimpleNamespace

import numpy as np
import pytest
import torch

from agent.policy import HeuristicConfig, HeuristicPolicy
from agent.env.actions import ATTACK, CALL, CAST, DASH, IDLE, SPECIAL
from agent.learn.live import run_agent as runner
from agent.learn.residual import FEATURE_SIZE, OPTIONS, Features, ResidualPolicy, State, prior_logits
from agent.learn.residual_live import DAMAGE_BUDGET, REWARD, ResidualRun, RoomReward
from agent.learn.residual_ppo import (
    ResidualConfig, ResidualTrainer, Transition, advantages, fit_critic, load_checkpoint, load_critic,
    save_checkpoint,
)
from agent.macro.planner import RoomGrid


CAMERA = {"x": 0, "y": 0, "halfWidth": 960, "halfHeight": 540}


def raw(**kwargs):
    return {"hero": {"x": 0, "y": 0, "hp": 100, "maxHp": 100}, "view": CAMERA,
            "room": {"name": "A_Test", "combat": True}, **kwargs}


def danger(x=100, **kwargs):
    return raw(enemies=[{"id": 1, "x": x, "y": 0, "windup": {"name": "attack"}}], **kwargs)


def flat_grid(**kwargs):
    return RoomGrid({"blocking_polygons": [], "gap_polygons": [], **kwargs})


def mapped_teacher(grid, *, dash_ready=True):
    approach = SimpleNamespace(terrain_view=lambda _: (None, grid, (True, None)))
    return SimpleNamespace(_combat_approach=approach, _protective_dash_ready=dash_ready,
                           config=HeuristicConfig())


def sample_state(*options, threat=True):
    mask = np.zeros(len(OPTIONS), dtype=bool)
    mask[[0, *options]] = True
    return State(np.zeros(FEATURE_SIZE, dtype=np.float32), mask, threat)


def test_masks_protect_teacher_and_unavailable_inputs():
    teacher = mapped_teacher(flat_grid())
    proposed = np.array([1, IDLE, 0])
    features = Features(teacher._combat_approach)
    assert features.encode(raw(), teacher, proposed).mask.sum() == 1
    state = features.encode(danger(), teacher, proposed)
    assert state.mask.tolist() == [True, True, True, True, True, False]
    assert state.headings == (5, 7, 3, 5)
    assert features.encode(danger(), teacher, [1, ATTACK, 0]).mask.all()
    teacher._protective_dash_ready = False
    assert not features.encode(danger(), teacher, proposed).mask[1:4].any()
    for flag in ("reflex_movement", "stuck_recovery", "wading", "approach_pulse",
                 "short_bank_pulse", "guarded_spawn_wait"):
        protected = SimpleNamespace(**teacher.__dict__, **{flag: True})
        assert features.encode(danger(), protected, [0, ATTACK, 0]).mask.sum() == 1
    for button in (CALL, DASH, CAST, SPECIAL):
        assert features.encode(danger(), teacher, [0, button, 0]).mask.sum() == 1
    assert Features().encode(danger(), SimpleNamespace(), [1, ATTACK, 0]).mask.tolist() == [
        True, False, False, False, False, True]


@pytest.mark.parametrize("kind,key", [("wall", "blocking_polygons"), ("gap", "gap_polygons"),
                                      ("lava", "lava_polygons")])
def test_mask_checks_mapped_wall_pit_and_lava(kind, key):
    hazard = {"kind": kind, "vertices": [(85, -150), (500, -150), (500, 150), (85, 150)]}
    teacher = mapped_teacher(flat_grid(**{key: [hazard]}))
    state = Features(teacher._combat_approach).encode(danger(-100), teacher, [0, IDLE, 0])
    assert not state.mask[1] and not state.mask[4]
    assert state.mask[2] and state.mask[3]


def test_initial_prior_with_changing_masks():
    policy = ResidualPolicy()
    for state, keep in ((sample_state(2, 4), .95), (sample_state(5), .95), (sample_state(threat=False), 1)):
        mask = torch.as_tensor(state.mask)
        logits = prior_logits(mask, torch.tensor(state.threat))
        logp, _ = policy(torch.as_tensor(state.features), logits)
        probs = logp.exp().detach().numpy()
        assert probs[0] == pytest.approx(keep, abs=1e-7)
        assert not probs[~state.mask].any()
        if keep != 1:
            assert probs[state.mask][1:] == pytest.approx((1 - keep) / (state.mask.sum() - 1), abs=1e-7)


def test_features_use_drawn_threats_and_not_ledger_or_offscreen_rows():
    camera = {"x": -500, "y": 0, "halfWidth": 600, "halfHeight": 400}
    hidden = {"id": 1, "x": 600, "y": 0, "windup": {"name": "attack"}, "angle": 90, "hpFrac": 0.5}
    teacher = SimpleNamespace()
    kwargs = {"view": camera}
    empty = Features().encode(raw(**kwargs), teacher, [0, IDLE, 0])
    noise = Features().encode(raw(**kwargs, enemies=[hidden], info={"heroDamageTotal": 1000}),
                              teacher, [0, IDLE, 0])
    assert np.array_equal(noise.features, empty.features)
    assert not noise.threat
    assert Features().encode(raw(**kwargs, enemies=[{**hidden, "x": -100}]),
                             teacher, [0, IDLE, 0]).threat
    shot = {"kind": "dart", "x": 40, "y": 0, "direction": 90, "age": .2}
    assert Features().encode(raw(shots=[shot]), teacher, [0, IDLE, 0]).threat
    history = Features()
    history.encode(raw(), teacher, [0, IDLE, 0])
    lower = {"x": 0, "y": 0, "hp": 90, "maxHp": 100}
    hit_only = history.encode(raw(hero=lower), teacher, [0, ATTACK, 0])
    assert hit_only.threat and hit_only.mask.sum() == 1
    assert not history.encode(raw(hero=lower, elapsed_frames=21), teacher, [0, IDLE, 0]).threat


class FakeEnv:
    bank_pulse_guard = None
    metrics_message = None

    def __init__(self, inputs, better_button=None):
        self.inputs = iter(inputs)
        self.sent = []
        self.better_button = better_button

    def reset(self):
        self.obs = next(self.inputs)
        return None, {"raw_obs": self.obs}

    def step(self, action):
        self.sent.append((tuple(action), self.approach_pulse, self.navigation_paused,
                          self.short_bank_pulse, self.cast_aim, self.guarded_spawn_wait,
                          self.wading, self.known_enemies, self.spawn_wait_ranged_clear, self.escape_reason))
        following = next(self.inputs, None)
        terminal = following is None
        self.obs = following or self.obs
        if self.better_button is not None:
            # A supplied ATTACK clears and IDLE dies in this one-decision task.
            terminal = True
            outcome = "cleared" if action[1] == self.better_button else "dead"
        else:
            outcome = "cleared" if terminal else None
        return None, 0, terminal, False, {"raw_obs": self.obs, "outcome": outcome,
                                         "applied_action": action.tolist()}


class FakeTeacher:
    def __init__(self, grid=None):
        self.base = mapped_teacher(grid) if grid else SimpleNamespace()
        self.applied = []

    def reset(self):
        self.applied.clear()

    def act(self, frame):
        self.reflex_movement = frame.get("reflex", False)
        self.approach_pulse = frame.get("approach", False)
        self.short_bank_pulse = frame.get("bank", False)
        self.guarded_spawn_wait = frame.get("spawn", False)
        self.wading = frame.get("wading", 0)
        self.known_enemies = frame.get("known")
        self.spawn_wait_ranged_clear = frame.get("spawn_check")
        self.escape_reason = frame.get("escape")
        self.base.cast_aim = frame.get("cast_aim")
        return np.array([0, frame.get("button", IDLE), 1])

    def note_applied_button(self, button, *, learner_override=False):
        self.applied.append(int(button))


def play(teacher, game, correction=None, arm="learner"):
    obs, info = game.reset()
    if correction is not None:
        info["arm"] = arm
    return runner.policy_episode(teacher, correction=correction)(game, obs, info, lambda _: None)


def test_forced_teacher_path_preserves_actions_interface_and_flags(monkeypatch):
    session = ResidualRun(ResidualTrainer(ResidualPolicy()))
    session.arm(1)
    monkeypatch.setattr(session.trainer.policy, "decide", lambda *_, **_kw: (0, 0.0, 0.0))
    inputs = [raw(button=ATTACK, cast_aim=(1, 1.0), known=[1]), raw(approach=True, bank=True),
              raw(button=CALL, reflex=True, spawn=True, wading=2, escape="wet")]
    expected, actual = FakeEnv(inputs), FakeEnv(inputs)
    play(FakeTeacher(), expected)
    play(FakeTeacher(), actual, session)
    assert actual.sent == expected.sent


def test_arms_alternate_across_visits_and_survive_retry():
    session = ResidualRun(ResidualTrainer(ResidualPolicy()))
    assert session.arm(1) == session.arm(1)
    assert [session.arm(v) for v in range(1, 5)].count("learner") == 3
    evaluation = ResidualRun(ResidualTrainer(ResidualPolicy()), evaluate=True, seed=19)
    rng = random.Random(19)
    for visit in range(10, 24):
        expected = "learner" if rng.random() < .5 else "teacher"
        assert evaluation.arm(visit, "A_Boss01") == evaluation.arm(visit, "A_Boss01") == expected


@pytest.mark.parametrize("reflex_at, expected", [(None, [3, 1]), (1, [1, 1, 1, 1])])
def test_walk_hold_ends_on_reflex_and_delivers_teacher_feedback(monkeypatch, reflex_at, expected):
    session = ResidualRun(ResidualTrainer(ResidualPolicy()))
    session.arm(1)
    choices = iter((4, 0, 0, 0))
    def decide(*_, **_kw):
        option = next(choices)
        return option, 0., 0., np.eye(6)[option]

    monkeypatch.setattr(session.trainer.policy, "decide", decide)
    teacher = FakeTeacher(flat_grid())
    monkeypatch.setattr("agent.learn.residual_live.Features", lambda: Features(teacher.base._combat_approach))
    game = FakeEnv([danger(-100, reflex=i == reflex_at, button=ATTACK) for i in range(4)])
    play(teacher, game, session)
    assert [row.steps for row in session.rows] == expected
    assert game.sent[0][0] == (1, IDLE, 1)
    assert teacher.applied == [IDLE] * expected[0]
    assert session.rows[0].reward == pytest.approx(sum(-REWARD.time_penalty * .995 ** i
                                                       for i in range(expected[0])))


def test_semi_markov_rewards_and_trace_boundaries():
    config = ResidualConfig(gamma=.5, gae_lambda=.5)
    hold = Transition(sample_state(4), 4, 0, .5)
    for reward in (1, 2, 4):
        hold.add_reward(reward, config.gamma)
    assert hold.reward == 3
    final = Transition(sample_state(), 0, 0, 1, 4, 1)
    later = Transition(sample_state(), 0, 0, 0, 9, 1)
    estimated, returns = advantages([[hold, final], [later]], config)
    assert estimated == pytest.approx([3 + .5 ** 3 - .5 + .25 ** 3 * 3, 3, 9])
    assert returns == pytest.approx(estimated + [.5, 1, 0])


def test_hades_two_17000_hp_bars_pay_four_and_room_damage_has_a_cap():
    reward = RoomReward()

    def boss(phase, hp):
        return (raw(enemies=[{"id": 1, "boss": True, "hpFrac": hp / 17000}]),
                {"enemyHealth": [{"id": 1, "hp": hp, "phase": phase}], "heroMaxHealth": 100})

    reward.start(*boss(1, 17000))
    assert reward.step(*boss(1, 8500), None) == pytest.approx(1 - .002)
    assert reward.step(*boss(2, 17000), None) == pytest.approx(1 - .002)
    assert reward.step(*boss(2, 3400), None) == pytest.approx(1.6 - .002)
    assert reward.step(raw(), {"enemyDeaths": [{"id": 1}]}, "cleared") == pytest.approx(.4 + 2 - .002)
    assert reward.damage_paid == pytest.approx(4)
    summons = [{"id": i, "hpFrac": 1} for i in range(2, 102)]
    reward.step(raw(enemies=summons), {"heroDamageTotal": 0, "neutralDamageTotal": 0}, None)
    loss = reward.step(raw(), {"enemyDeaths": summons, "heroDamageTotal": 100, "neutralDamageTotal": 0,
                               "heroMaxHealth": 100, "reviveTotal": 1}, "dead")
    assert loss == pytest.approx(DAMAGE_BUDGET - 4 - 10 - 10 - 3 - .002)
    assert reward.damage_paid < REWARD.death_penalty


def test_resume_reproduces_sampling_and_next_update(tmp_path):
    config = ResidualConfig(rollout_choices=3, batch_size=2, epochs=2)
    original = ResidualTrainer(ResidualPolicy(), config, seed=12)
    state = sample_state(5)

    def collect(trainer, count):
        for _ in range(count):
            option, log_prob, value = trainer.policy.decide(state, trainer.sampling)
            trainer.add_room([Transition(state, option, log_prob, value, float(option == 5), 1)])

    collect(original, 3)
    assert original.update_ready()["update"] == 1
    collect(original, 2)
    checkpoint = tmp_path / "trainer.pt"
    save_checkpoint(checkpoint, original)
    restored = load_checkpoint(checkpoint)
    collect(original, 1)
    collect(restored, 1)
    assert original.update_ready() == restored.update_ready()
    for a, b in zip(original.policy.parameters(), restored.policy.parameters(), strict=True):
        assert torch.equal(a, b)


def test_offline_critic_checkpoint_leaves_actor_initialised(tmp_path):
    trainer = ResidualTrainer(ResidualPolicy())
    actor = [p.detach().clone() for p in trainer.policy.actor.parameters()]
    before = trainer.policy.critic(torch.zeros(FEATURE_SIZE)).item()
    fit_critic(trainer, np.zeros((8, FEATURE_SIZE)), np.full(8, before + 2), epochs=2)
    checkpoint = tmp_path / "critic.pt"
    save_checkpoint(checkpoint, trainer)
    new = ResidualPolicy()
    load_critic(checkpoint, new)
    assert new.critic(torch.zeros(FEATURE_SIZE)).item() > before
    assert all(torch.equal(a, b) for a, b in zip(actor, trainer.policy.actor.parameters(), strict=True))


def test_critic_of_other_features_is_refused(tmp_path):
    path = tmp_path / "critic.pt"
    save_checkpoint(path, ResidualTrainer(ResidualPolicy()))
    payload = torch.load(path, weights_only=True)
    torch.save({**payload, "feature_version": 4}, path)
    load_critic(path, ResidualPolicy())
    with pytest.raises(ValueError, match="Incompatible"):
        load_checkpoint(path)
    torch.save({**payload, "feature_version": 3}, path)
    with pytest.raises(ValueError, match="Incompatible"):
        load_critic(path, ResidualPolicy())


def test_ppo_learns_a_better_option_in_fake_combat():
    config = ResidualConfig(rollout_choices=96, batch_size=48, epochs=4)
    torch.manual_seed(120)
    trainer = ResidualTrainer(ResidualPolicy(), config, seed=19)
    session = ResidualRun(trainer)
    session.arm(1)
    teacher = FakeTeacher()
    threatened = danger(button=ATTACK)
    state = Features().encode(threatened, teacher, np.array([0, ATTACK, 1]))
    features = torch.as_tensor(state.features)
    prior = prior_logits(torch.as_tensor(state.mask), torch.tensor(state.threat))
    initial = trainer.policy(features, prior)[0].exp()[5].item()
    for _ in range(12):
        for _ in range(config.rollout_choices):
            play(teacher, FakeEnv([threatened], better_button=IDLE), session)
            trainer.add_room(session.rows)
        trainer.update_ready()
    assert trainer.policy(features, prior)[0].exp()[5].item() >= initial * 1.4


def test_update_failure_rolls_back_and_leaves_teacher_playing(monkeypatch, tmp_path):
    trainer = ResidualTrainer(ResidualPolicy(), ResidualConfig(rollout_choices=1))
    session = ResidualRun(trainer)
    session.arm(1)
    teacher = FakeTeacher()
    game = FakeEnv([danger(button=ATTACK)])
    play(teacher, game, session)
    weights = [p.detach().clone() for p in trainer.policy.parameters()]

    def broken_update():
        with torch.no_grad():
            next(trainer.policy.parameters()).add_(10)
        raise FloatingPointError("invalid loss")

    monkeypatch.setattr(trainer, "_update", broken_update)
    session.episode_end({"outcome": "cleared", "episode": 1}, SimpleNamespace(dir=tmp_path))
    assert session.failed and "invalid loss" in (tmp_path / "train.jsonl").read_text()
    assert all(torch.equal(a, b) for a, b in zip(weights, trainer.policy.parameters(), strict=True))
    fallback = FakeEnv([raw()])
    play(teacher, fallback, session)
    assert fallback.sent[0][0] == (0, IDLE, 1)


def test_active_fight_defers_an_update_until_combat_ends(tmp_path):
    trainer = ResidualTrainer(ResidualPolicy(), ResidualConfig(rollout_choices=1))
    session = ResidualRun(trainer, evaluate=True, seed=1)
    recorder = SimpleNamespace(dir=tmp_path)
    teacher = FakeTeacher()
    session.arm(1)
    play(teacher, FakeEnv([danger(button=ATTACK)]), session)
    session.evaluate = False
    session.episode_end({"outcome": "step_limit", "episode": 1}, recorder)
    session.evaluate = True
    assert trainer.steps == 1 and trainer.updates == 0

    arm = session.arm(2)
    generator_state = trainer.sampling.get_state()
    play(teacher, FakeEnv([raw()]), session, arm=arm)
    assert session.visit_data[-1].option == 0 and np.isfinite(session.visit_data[-1].value)
    assert torch.equal(generator_state, trainer.sampling.get_state())
    session.evaluate = False
    session.episode_end({"outcome": "cleared", "episode": 2}, recorder)
    assert trainer.steps == 0 and trainer.updates == 1


def test_visible_beam_segment_and_anchor_memory():
    teacher = mapped_teacher(flat_grid())
    checks = []

    def terrain(obs):
        checks.append(obs["doors"])
        return None, flat_grid(), (bool(obs["doors"]), None)

    history = Features(SimpleNamespace(terrain_view=terrain))
    view = {"x": 0, "y": 0, "halfWidth": 600, "halfHeight": 700}
    beam = {"x": -900, "y": 50, "length": 1800, "angle": 0, "age": .1, "phase": "active"}
    state = history.encode(raw(view=view, beams=[beam], doors=[{"x": -700, "y": 50, "id": 2}]),
                           teacher, [0, IDLE, 0])
    assert state.threat and state.mask.sum() == 1
    assert not checks[-1]
    door = {"x": 450, "y": 30, "id": 1}
    history.encode(raw(view=view, doors=[door]), teacher, [0, IDLE, 0])
    state = history.encode(raw(view=view, beams=[beam]), teacher, [0, IDLE, 0])
    assert state.headings[0] == 3  # north, away from the line immediately below the hero
    assert checks[-1] == [door]


def test_bounded_corrections_leave_an_exploration_floor():
    policy = ResidualPolicy()
    with torch.no_grad():
        policy.actor[-1].bias.copy_(torch.tensor([200., 200., -200., -200., -200., -200.]))
    state = sample_state(1, 2, 3, 4, 5)
    prior = prior_logits(torch.from_numpy(state.mask), torch.tensor(state.threat))
    logp, _ = policy(torch.from_numpy(state.features), prior)
    implied = (logp - prior - logp[0] + prior[0]).detach().numpy()
    assert implied == pytest.approx([0, 6, -1.5, -1.5, -1.5, -1.5], abs=1e-6)


def test_cancelled_dash_keeps_its_charge_and_injected_dash_spends_it_on_the_next_decision():
    from test_protective_dash import whirl
    obs = whirl()
    teacher = HeuristicPolicy()
    assert teacher.act(obs)[1] == DASH
    teacher.note_applied_button(IDLE, learner_override=True)
    assert teacher._dash_wait == 0 and teacher._dash_at is None
    next_obs = {**obs, "elapsed_frames": 2}
    teacher.act(next_obs)
    assert teacher._protective_dash_ready and teacher._dash_at is None

    teacher.reset()
    teacher.act(raw())
    teacher.note_applied_button(DASH)
    assert teacher._dash_at is not None
    assert teacher.act(next_obs)[1] != DASH


def test_cancelled_real_swing_is_available_next_decision():
    from test_policy_heuristic import scene
    teacher = HeuristicPolicy(HeuristicConfig(sword_combo=True))
    obs = scene((200, 0))
    assert teacher.act(obs)[1] == ATTACK
    teacher.note_applied_button(IDLE, learner_override=True)
    assert teacher._sword_chain is None
    assert teacher.act({**obs, "elapsed_frames": 2})[1] == ATTACK


def test_sent_history_and_step_limit_bootstrap(monkeypatch, tmp_path):
    session = ResidualRun(ResidualTrainer(ResidualPolicy()))
    session.arm(1)
    session.begin(FakeEnv([]), danger(), "learner")
    teacher = FakeTeacher()
    monkeypatch.setattr(session.trainer.policy, "decide", lambda *_, **_kw: (5, 0., 0., np.eye(6)[5]))
    monkeypatch.setattr(session.trainer.policy, "value", lambda _: 7.0)
    session.choose(danger(), teacher, np.array([1, ATTACK, 0]))
    session.observe(FakeEnv([]), {"raw_obs": danger(), "outcome": "step_limit",
                                  "applied_action": [1, DASH, 0]}, 0)
    row, = session.rows
    assert not row.delivered and session.features.last_button == DASH
    session.episode_end({"outcome": "step_limit", "episode": 1}, SimpleNamespace(dir=tmp_path))
    assert row.bootstrap == 4
    estimated, _ = advantages([session.rows], session.trainer.config)
    assert estimated[0] == pytest.approx(row.reward + .995 * 4)


def test_feature_error_falls_back_for_this_and_later_visits(monkeypatch):
    session = ResidualRun(ResidualTrainer(ResidualPolicy()))
    session.arm(1)
    session.begin(FakeEnv([]), raw(), "learner")

    def broken(*_):
        raise ValueError("bad feature")

    monkeypatch.setattr(session.features, "encode", broken)
    proposal = np.array([1, ATTACK, 0])
    action, _ = session.choose(raw(), FakeTeacher(), proposal)
    assert action is proposal
    assert session.arm(1) == session.arm(2) == "fallback"


def test_broken_clip_is_reported_without_losing_data_or_checkpoint(tmp_path):
    trainer = ResidualTrainer(ResidualPolicy(), ResidualConfig(rollout_choices=1))
    session = ResidualRun(trainer)
    recorder = SimpleNamespace(dir=tmp_path, broken_episode_clips=lambda: ["bad"])
    for number, clip in enumerate(("good", "bad"), 1):
        session.arm(number)
        play(FakeTeacher(), FakeEnv([raw()]), session)
        session.episode_end({"outcome": "cleared", "episode": number, "clip": clip}, recorder)
    session.finish()
    assert sorted(p.name for p in (tmp_path / "checkpoints").iterdir()) == ["final.pt"]
    assert "clip_unavailable" in (tmp_path / "train.jsonl").read_text()
    with np.load(tmp_path / "rollouts" / "room_0002.npz") as data:
        assert data["features"].shape == (1, FEATURE_SIZE)
        assert data["mask"][0].sum() == 1
        assert data["sent"].tolist() == [True]


def test_excess_kl_undoes_adam_step():
    config = ResidualConfig(rollout_choices=4, batch_size=4, learning_rate=.1, target_kl=1e-8)
    trainer = ResidualTrainer(ResidualPolicy(), config)
    weights = [p.detach().clone() for p in trainer.policy.parameters()]
    state = sample_state(5)
    for option in (0, 0, 5, 5):
        trainer.add_room([Transition(state, option, np.log(.05 if option else .95), 0, option, 1)])
    result = trainer.update_ready()
    assert result["early_stop"] and result["batches"] == 0 and result["kl"] == 0
    assert not trainer.optimizer.state
    assert all(torch.equal(a, b) for a, b in zip(weights, trainer.policy.parameters(), strict=True))


def test_reward_exception_uses_fallback_and_is_logged_once(monkeypatch, tmp_path):
    session = ResidualRun(ResidualTrainer(ResidualPolicy()))
    session.recorder = SimpleNamespace(dir=tmp_path)
    session.arm(1)
    env = FakeEnv([])
    session.begin(env, raw(), "learner")

    def broken(*_):
        raise ArithmeticError("bad reward")

    monkeypatch.setattr(session.reward, "step", broken)
    session.choose(raw(), FakeTeacher(), np.array([1, ATTACK, 0]))
    assert session.observe(env, {"raw_obs": raw()}, -2.0) == -2.0
    assert session.observe(env, {"raw_obs": raw()}, -2.0) == -2.0
    assert session.arm(2) == "fallback"
    assert len((tmp_path / "train.jsonl").read_text().splitlines()) == 1


def test_archives_interrupted_segments_without_training_on_them(tmp_path):
    trainer = ResidualTrainer(ResidualPolicy(), ResidualConfig(rollout_choices=1))
    session = ResidualRun(trainer)
    session.arm(1)
    env = FakeEnv([])
    for _ in range(2):
        session.begin(env, raw(), "learner", episode=1)
        session.choose(raw(), FakeTeacher(), np.array([1, IDLE, 0]))
        session.observe(env, {"raw_obs": raw(), "applied_action": [1, IDLE, 0]}, 0)
    session.episode_end({"outcome": "cleared", "episode": 1, "interrupted": True}, SimpleNamespace(dir=tmp_path))
    assert trainer.steps == trainer.updates == 0
    with np.load(tmp_path / "rollouts" / "room_0001.npz") as data:
        assert data["segment"].tolist() == [1, 2]
        assert not data["usable"]


def test_cancelled_rail_press_releases_its_reload_clock():
    from test_rail import enemy, obs, settled
    target = enemy(1, 500, 0)
    policy = settled(target)
    assert policy.act(obs(target))[1] == ATTACK
    assert policy._rail._firing_from is not None
    policy.note_applied_button(IDLE, learner_override=True)
    assert policy._rail._firing_from is None
    assert policy.act(obs(target))[1] == ATTACK


def test_equal_reward_samples_do_not_increase_overrides():
    config = ResidualConfig(rollout_choices=16, batch_size=16)
    trainer = ResidualTrainer(ResidualPolicy(), config)
    state = sample_state(5)
    for option in [0] * 14 + [5] * 2:
        trainer.add_room([Transition(state, option, np.log(.05 if option else .95), 0, 0, 1)])
    trainer.update_ready()
    features = torch.from_numpy(state.features)
    prior = prior_logits(torch.from_numpy(state.mask), torch.tensor(True))
    assert trainer.policy(features, prior)[0].exp()[5].item() < .05


def test_rerouted_residual_walk_retains_reward_without_policy_credit(monkeypatch):
    session = ResidualRun(ResidualTrainer(ResidualPolicy()))
    teacher = FakeTeacher(flat_grid())
    monkeypatch.setattr("agent.learn.residual_live.Features", lambda: Features(teacher.base._combat_approach))
    monkeypatch.setattr(session.trainer.policy, "decide", lambda *_, **_kw: (4, 0., 0., np.eye(6)[4]))
    session.arm(1)
    env = FakeEnv([])
    session.begin(env, danger(), "learner")
    action, walk = session.choose(danger(), teacher, np.array([0, IDLE, 1]))
    assert walk and action.tolist() == [5, IDLE, 1]
    session.observe(env, {"raw_obs": danger(), "outcome": "cleared",
                          "applied_action": [6, IDLE, 1]}, 0)
    row, = session.rows
    assert not row.delivered and row.reward == pytest.approx(2 - .002)


def test_root_and_last_unstick_pulse_protect_movement():
    from agent.policy import UnstickPolicy

    teacher = mapped_teacher(flat_grid())
    frame = danger()
    features = Features(teacher._combat_approach)
    teacher.rooted_by_cast = True
    assert features.encode(frame, teacher, [1, ATTACK, 0]).mask.tolist() == [True, False, False, False, False, True]
    teacher.rooted_by_cast = False
    teacher.reset = lambda: None
    teacher.act = lambda _: np.array([1, ATTACK, 0])
    wrapper = UnstickPolicy(teacher)
    wrapper._escape, wrapper._escape_move = 1, 3
    proposal = wrapper.act(frame)
    assert wrapper._escape == 0 and wrapper.escape_applied
    assert features.encode(frame, wrapper, proposal).mask.sum() == 1


def test_offscreen_lava_does_not_enter_geometry_until_seen():
    teacher = mapped_teacher(flat_grid())
    features = Features(teacher._combat_approach)
    view = {"x": -200, "y": 0, "halfWidth": 400, "halfHeight": 300}
    tile = {"id": 50, "name": "LavaTile", "x": 240, "y": 0}
    baseline = features.encode(danger(-100, view=view), teacher, [0, IDLE, 0])
    unseen = features.encode(danger(-100, view=view, traps=[tile]), teacher, [0, IDLE, 0])
    assert np.array_equal(baseline.mask, unseen.mask)
    assert baseline.features[-11] == unseen.features[-11]
    shown = features.encode(danger(-100, view={**view, "x": 0}, traps=[tile]), teacher, [0, IDLE, 0])
    remembered = features.encode(danger(-100, view=view), teacher, [0, IDLE, 0])
    assert shown.features[-11] < baseline.features[-11]
    assert remembered.features[-11] == shown.features[-11]


def test_collection_ignores_actor_and_evaluation_does_not_sample():
    model = ResidualPolicy()
    with torch.no_grad():
        model.actor[-1].bias[5] = 20
    state = sample_state(5)
    generator = torch.Generator().manual_seed(8)
    option, log_prob, _, probabilities = model.decide(state, generator, keep=.6, collect=True, distribution=True)
    np.testing.assert_allclose(probabilities, [.6, 0., 0., 0., 0., .4], rtol=1e-6)
    assert probabilities.sum() == pytest.approx(1.)
    assert np.exp(log_prob) == pytest.approx(.6 if option == 0 else .4)
    generator_state = generator.get_state()
    assert model.decide(state, generator, greedy=True)[0] == 5
    assert torch.equal(generator_state, generator.get_state())


def test_threshold_counts_delivered_choices_not_steps():
    trainer = ResidualTrainer(ResidualPolicy(), ResidualConfig(rollout_choices=2))
    forced = Transition(sample_state(), 0, 0, 0, steps=3000)
    failed = Transition(sample_state(5), 5, np.log(.05), 0, steps=1, delivered=False)
    eligible = Transition(sample_state(5), 5, np.log(.05), 0, steps=3)
    trainer.add_room([forced, failed, eligible])
    assert trainer.update_ready() is None
    trainer.add_room([eligible])
    assert trainer.update_ready()["choices"] == 2


def test_fallback_archives_prior_decisions(monkeypatch, tmp_path):
    from agent.learn.residual_data import load_rollouts

    session = ResidualRun(ResidualTrainer(ResidualPolicy()))
    session.arm(1, "B_Wrapping01")
    assert "B" in session.blocks
    env = FakeEnv([])
    session.begin(env, raw(), "learner", 1)
    proposal = np.array([0, IDLE, 0])
    session.choose(raw(), FakeTeacher(), proposal)
    session.observe(env, {"raw_obs": raw(), "applied_action": [0, IDLE, 0]}, 0)

    def broken(*_):
        raise ValueError("test fault")

    monkeypatch.setattr(session.features, "encode", broken)
    session.choose(raw(), FakeTeacher(), proposal)
    session.episode_end({"outcome": "stopped", "episode": 1, "room": "B_Wrapping01"}, SimpleNamespace(dir=tmp_path))
    path = tmp_path / "rollouts" / "room_0001.npz"
    with np.load(path) as data:
        assert data["arm"].item() == "fallback" and not data["usable"].item()
        assert data["outcome"].item() == "stopped"
        assert data["schema_version"].item() == 3
        assert data["probabilities"][0, 0] == 1.
    assert len(load_rollouts([path], usable_only=False)) == 1
    assert load_rollouts([path]) == []


def test_cue_view_tracks_unseen_pose_before_filtering_rows():
    from agent.env.observations import CUE_START, HistoryEncoder

    feature = Features()
    plain = HistoryEncoder()
    camera = {"x": 0, "y": 0, "halfWidth": 960, "halfHeight": 540}
    for index, (x, age) in enumerate(((1500, .4), (1500, .5), (600, .6)), start=1):
        obs = raw(view=camera, elapsed_frames=2, enemies=[
            {"x": x, "y": 0, "id": 7, "windup": {"name": "test", "ago": age}}])
        masked = feature.encode(obs, SimpleNamespace(), [0, IDLE, 0])
        expected = plain.encode(obs, index * 2)
    assert masked.threat
    assert masked.features[CUE_START:len(expected)] == pytest.approx(expected[CUE_START:])


def test_nothing_counts_as_a_threat_before_the_first_picture():
    from agent.env.observations import CUE_START

    shot = {"kind": "dart", "x": 40, "y": 0, "direction": 90, "age": .2}
    row = {"id": 7, "x": 300, "y": 0, "windup": {"name": "attack", "ago": .5}}
    feature = Features()
    blind = feature.encode(raw(view=None, enemies=[row], shots=[shot]), SimpleNamespace(), [0, ATTACK, 0])
    empty = Features().encode(raw(view=None), SimpleNamespace(), [0, ATTACK, 0])
    assert not blind.threat and blind.mask.sum() == 1
    assert np.array_equal(blind.features, empty.features)
    # The pose is first seen now, so its age is counted from here.
    row = {**row, "windup": {"name": "attack", "ago": .6}}
    first = feature.encode(raw(enemies=[row], elapsed_frames=6), SimpleNamespace(), [0, ATTACK, 0])
    assert first.threat and first.mask[5]
    history = Features()
    history.encode(raw(view=None), SimpleNamespace(), [0, ATTACK, 0])
    fresh = {**row, "windup": {"name": "attack", "ago": 0}}
    seen = history.encode(raw(enemies=[fresh], elapsed_frames=6), SimpleNamespace(), [0, ATTACK, 0])
    assert first.features[CUE_START:] == pytest.approx(seen.features[CUE_START:])
    # A later camera move keeps the stricter box round the last picture.
    moving = feature.encode(raw(view=None, enemies=[row], elapsed_frames=6), SimpleNamespace(), [0, ATTACK, 0])
    assert moving.threat


def test_unseen_landing_does_not_give_away_when_its_pool_ends():
    from agent.env.observations import FRAME_SECONDS

    feature = Features()
    feature.encode(raw(view={**CAMERA, "x": 3000}), SimpleNamespace(), [0, IDLE, 0])
    pool = {"x": 100, "y": 0, "age": 3}
    feature.encode(raw(elapsed_frames=6, magmaLandings=[pool]), SimpleNamespace(), [0, IDLE, 0])
    expires = feature.magma[100, 0]
    assert expires == pytest.approx(feature.frame * FRAME_SECONDS + 8)
    feature.encode(raw(elapsed_frames=6, magmaLandings=[{**pool, "age": 3.1}]), SimpleNamespace(), [0, IDLE, 0])
    assert feature.magma[100, 0] == expires
    feature.encode(raw(elapsed_frames=6, magmaLandings=[{"x": 50, "y": 0, "age": .05}]),
                   SimpleNamespace(), [0, IDLE, 0])
    assert feature.magma[50, 0] == pytest.approx(feature.frame * FRAME_SECONDS + 7.95)


@pytest.mark.parametrize("arm", ["teacher", "learner"])
def test_step_limit_is_archived_before_and_after_the_rescue(monkeypatch, tmp_path, arm):
    from agent.learn.residual_data import load_rollouts

    session = ResidualRun(ResidualTrainer(ResidualPolicy()), collect=True)
    monkeypatch.setattr(session.trainer.policy, "value", lambda _: 7.0)
    session.arm(1)
    env, recorder = FakeEnv([]), SimpleNamespace(dir=tmp_path)
    session.begin(env, raw(), arm, 1)
    session.choose(raw(), FakeTeacher(), np.array([0, IDLE, 0]))
    session.observe(env, {"raw_obs": raw(), "outcome": "step_limit", "applied_action": [0, IDLE, 0]}, 0)
    record = {"outcome": "step_limit", "episode": 1, "rescued": False, "rescue_finished": False}
    session.episode_end(record, recorder)
    path = tmp_path / "rollouts" / "room_0001.npz"
    with np.load(path) as data:
        before = {key: data[key] for key in data.files}
    assert before["rescue_outcome"] == "" and not before["rescued"] and np.isnan(before["rescue_hp_end"])
    session.rescue_end({**record, "rescued": True, "rescue_outcome": "dead", "room_hp_end": 0,
                        "room_max_hp_end": 100}, recorder)
    with np.load(path) as data:
        assert data["outcome"] == "step_limit" and data["rescue_outcome"] == "dead"
        assert data["rescued"] and not data["rescue_finished"] and data["rescue_hp_end"] == 0
        assert data["hp_end"] == before["hp_end"] == 100
        assert np.array_equal(data["reward"], before["reward"])
    room, = load_rollouts([path], usable_only=True)
    assert room[-1].bootstrap == 4 and room.arm == arm and room.mode == "collect"
    journal = (tmp_path / "decisions.jsonl").read_text().splitlines()
    assert len(journal) == 1


def test_online_update_waits_for_the_rescue(monkeypatch, tmp_path):
    session = ResidualRun(ResidualTrainer(ResidualPolicy()))
    calls = []
    monkeypatch.setattr(session.trainer, "update_ready", lambda: calls.append(1))
    session.arm(1)
    env, recorder = FakeEnv([]), SimpleNamespace(dir=tmp_path)
    session.begin(env, raw(), "learner", 1)
    session.choose(raw(), FakeTeacher(), np.array([0, IDLE, 0]))
    session.observe(env, {"raw_obs": raw(), "outcome": "step_limit", "applied_action": [0, IDLE, 0]}, 0)
    record = {"outcome": "step_limit", "episode": 1}
    session.episode_end(record, recorder)
    assert not calls and len(session.trainer.rooms) == 1
    session.rescue_end({**record, "rescued": True, "rescue_outcome": "cleared", "rescue_finished": True}, recorder)
    assert len(calls) == 1 and len(session.trainer.rooms) == 1


def test_greedy_choice_is_logged_as_certain():
    option, log_prob, _ = ResidualPolicy().decide(sample_state(5), torch.Generator(), greedy=True)
    assert option == 0 and log_prob == 0


def test_watchdog_keeps_triggering_choice_and_recovery_rewards(tmp_path):
    from agent.learn.pooled import load_pool

    session = ResidualRun(ResidualTrainer(ResidualPolicy()), collect=True)
    session.arm(1)
    env = FakeEnv([])
    session.begin(env, raw(), "learner", 1)
    teacher = FakeTeacher()
    proposal = np.array([0, IDLE, 0])
    for recovery in (False, True, False):
        session.choose(raw(), teacher, proposal)
        session.observe(env, {"raw_obs": raw(), "applied_action": proposal,
                              "watchdog_recovery": recovery}, 0.)
    session.episode_end({"outcome": "cleared", "episode": 1, "room": "A_Combat01", "depth": 1},
                        SimpleNamespace(dir=tmp_path))
    path = tmp_path / "rollouts" / "room_0001.npz"
    with np.load(path) as data:
        assert data["terminal_index"].tolist() == []
        assert data["environment"].tolist() == [False, False, True]
    rows = load_pool([path])
    assert rows.steps.tolist() == [1, 1, 1]
    assert rows.end.tolist() == [False, False, True]


@pytest.mark.parametrize("outcome", ["dead", "step_limit"])
def test_midvisit_pause_tail_kept_before_terminal_outcome(tmp_path, outcome):
    session = ResidualRun(ResidualTrainer(ResidualPolicy()), collect=True)
    session.arm(1)
    env = FakeEnv([])
    teacher = FakeTeacher()
    proposal = np.array([0, IDLE, 0])
    for episode in (1, 2):
        session.begin(env, raw(), "learner", episode)
        session.choose(raw(), teacher, proposal)
        session.observe(env, {"raw_obs": raw(), "applied_action": proposal}, 0.)
    session.episode_end({"outcome": outcome, "episode": 2, "interrupted": True, "depth": 1},
                        SimpleNamespace(dir=tmp_path))
    with np.load(tmp_path / "rollouts" / "room_0001.npz") as data:
        assert data["cut_draws"].tolist() == []
        assert data["terminal_reason"].tolist() == (["pause", "step_limit"] if outcome == "step_limit" else ["pause"])
        assert data["segment"].tolist() == [1, 2]


def play_visit(tmp_path, decide, *, steps=3, outcome="dead", record=None, infos=()):
    """One learner visit in which `decide(step, policy)` may break the learner."""
    policy = ResidualPolicy()
    with torch.no_grad():
        for parameter in policy.critic.parameters():
            parameter.zero_()
        policy.critic[-1].bias.fill_(2.)
    session = ResidualRun(ResidualTrainer(policy), collect=True, keep=.6, seed=3)
    visit = 1
    while session.arm(visit) != "learner":
        visit += 1
    teacher, proposal, env = mapped_teacher(flat_grid()), np.array([1, ATTACK, 0]), FakeEnv([])
    session.begin(env, danger(), "learner", 1)
    for step in range(steps):
        decide(step, session)
        chosen, _ = session.choose(danger(), teacher, proposal)
        session.observe(env, {"raw_obs": danger(), "applied_action": chosen,
                              "outcome": outcome if step == steps - 1 else None,
                              **(infos[step] if infos else {})}, 0.)
    session.episode_end({"outcome": outcome, "episode": 1, "depth": 1, **(record or {})}, SimpleNamespace(dir=tmp_path))
    return next((tmp_path / "rollouts").glob("*.npz"))


def test_learner_fault_keeps_the_draws_and_the_rest_of_the_visit(tmp_path):
    from agent.learn.pooled import load_pool, trace_reward

    def decide(step, session):
        if step == 1:  # the critic fails after an option has been drawn
            session.trainer.policy.critic[-1].bias.data.fill_(float("nan"))

    path = play_visit(tmp_path, decide)
    with np.load(path) as data:
        assert data["arm"].item() == "fallback" and data["assigned_arm"].item() == "learner"
        assert data["environment"].tolist() == [False, False, True]
        assert data["fault_reason"].item() == "FloatingPointError"
        assert data["first_value"].item() == 2.
    rows = load_pool([path])
    assert rows.choice.tolist() == [True, True, False]
    assert rows.unseen.tolist() == [False, False, True]
    assert not rows.bounded and rows.excluded["learner"] == (0, 1)
    # The death after the fault reaches the draw before it in full, whatever the critic says and lambda is.
    traced = trace_reward(rows, np.array([0., 0., 50.]), .5)
    assert traced[1] == pytest.approx(rows.reward[1] + rows.discount[1] * rows.reward[2])
    assert rows.reward[2] < -9 and traced[2] == 0


def test_lost_input_is_charged_like_a_step_limit(tmp_path):
    from agent.learn.pooled import load_pool

    path = play_visit(tmp_path, lambda *_: None, outcome="input_lost",
                      infos=({}, {"watchdog_recovery": True}, {"watchdog_recovery": True}))
    with np.load(path) as data:
        assert data["terminal_reason"].tolist() == ["fault"]
        assert data["bootstrap"][-1] == pytest.approx(-1.)
        assert data["fault_reason"].item() == "watchdog"
        assert data["mask"].sum(axis=1).tolist()[2] == 1 and data["features"][2].any()
    rows = load_pool([path])
    assert rows.choice.tolist() == [True, True, False] and not rows.unseen.any()
    assert rows.archived_tail[-1] == pytest.approx(2.)


def test_a_choice_whose_input_was_lost_keeps_its_row_and_the_fault(tmp_path):
    from agent.learn.pooled import load_pool

    session = ResidualRun(ResidualTrainer(ResidualPolicy()), collect=True, keep=.6, seed=3)
    visit = 1
    while session.arm(visit) != "learner":
        visit += 1
    teacher, proposal, env = mapped_teacher(flat_grid()), np.array([1, ATTACK, 0]), FakeEnv([])
    session.begin(env, danger(), "learner", 1)
    chosen, _ = session.choose(danger(), teacher, proposal)
    session.observe(env, {"raw_obs": danger(), "applied_action": chosen}, 0.)
    session.choose(danger(), teacher, proposal)
    option = session.pending.option
    session.episode_end({"outcome": "input_lost", "episode": 1, "depth": 1}, SimpleNamespace(dir=tmp_path))
    session.finish()
    path, = (tmp_path / "rollouts").glob("*.npz")
    with np.load(path) as data:
        assert data["option"].tolist()[-1] == option and data["sent"].tolist()[-1] is False
        assert data["terminal_index"].tolist() == [1] and data["terminal_reason"].tolist() == ["fault"]
        assert not len(data["cut_draws"])
    rows = load_pool([path])
    assert rows.choice.tolist()[-1] and not rows.sent[-1] and not rows.missing_visits
    assert json.loads((tmp_path / "residual_end.json").read_text()) == {"visits": visit}


def test_an_override_that_did_not_go_out_is_not_sent(monkeypatch):
    even = np.full(len(OPTIONS), 1 / len(OPTIONS))
    for value, outcome, sent in ((0., None, True), (np.nan, None, False), (0., "input_lost", False)):
        session = ResidualRun(ResidualTrainer(ResidualPolicy()), collect=True, keep=.6, seed=3)
        visit = 1
        while session.arm(visit) != "learner":
            visit += 1
        teacher, proposal, env = mapped_teacher(flat_grid()), np.array([1, ATTACK, 0]), FakeEnv([])
        session.begin(env, danger(), "learner", 1)
        monkeypatch.setattr(session.trainer.policy, "decide", lambda *_, **__: (5, float(np.log(even[5])), value, even))
        chosen, _ = session.choose(danger(), teacher, proposal)
        session.observe(env, {"raw_obs": danger(), "applied_action": chosen, "outcome": outcome}, 0.)
        row, = session.visit_data
        assert row.option == 5 and row.sent is sent


def test_draw_cut_off_by_a_pause_and_rescue_loss_are_archived(tmp_path):
    session = ResidualRun(ResidualTrainer(ResidualPolicy()), collect=True, keep=.6, seed=3)
    visit = 1
    while session.arm(visit) != "learner":
        visit += 1
    teacher, proposal, env = mapped_teacher(flat_grid()), np.array([1, ATTACK, 0]), FakeEnv([])
    session.begin(env, danger(), "learner", 1)
    session.choose(danger(), teacher, proposal)
    option = session.pending.option
    session.begin(env, danger(), "learner", 1)  # the pause came before the step was seen
    chosen, _ = session.choose(danger(), teacher, proposal)
    session.observe(env, {"raw_obs": danger(), "applied_action": chosen, "outcome": "step_limit"}, 0.)
    record = {"outcome": "step_limit", "episode": 1, "depth": 1, "interrupted": True}
    recorder = SimpleNamespace(dir=tmp_path)
    session.episode_end(record, recorder)
    session.rescue_end({**record, "rescued": True, "rescue_outcome": "cleared", "room_hp_end": 70,
                        "room_max_hp_end": 100}, recorder)
    path, = (tmp_path / "rollouts").glob("*.npz")
    with np.load(path) as data:
        assert data["cut_draws"].tolist() == [option] and data["cut_reasons"].tolist() == ["pause"]
        assert data["rescue_loss"].item() == pytest.approx(.3)
        assert data["last_episode"].item() == 1


def test_evaluation_archives_every_assigned_visit_with_its_seed(tmp_path):
    session = ResidualRun(ResidualTrainer(ResidualPolicy()), evaluate=True, seed=7)
    arm = session.arm(1)
    session.begin(FakeEnv([]), raw(), arm, 1)
    session.episode_end({"outcome": "interrupted", "episode": 1, "interrupted": True}, SimpleNamespace(dir=tmp_path))
    with np.load(tmp_path / "rollouts" / "room_0001.npz") as data:
        assert data["assigned_arm"].item() == arm
        assert data["assignment_seed"].item() == 7 and data["arm_probability"].item() == .5
        assert not len(data["reward"]) and data["hp_start"].item() == 100


def test_evaluation_cli_requires_seed():
    from scripts.train_residual import main

    with pytest.raises(SystemExit):
        main(["--evaluate", "--resume", "candidate.pt"])


def test_terrain_clearance_probes_do_not_leave_picture():
    teacher = mapped_teacher(flat_grid())
    history = Features(teacher._combat_approach)
    close = {"x": 0, "y": 0, "halfWidth": 40, "halfHeight": 40}
    state = history.encode(danger(-30, view=close), teacher, [0, IDLE, 0])
    assert not state.features[-11:-3].any()
    assert not state.mask[1:5].any()
    # To the right the same picture reaches far enough for every option.
    wide = {"x": 300, "y": 0, "halfWidth": 440, "halfHeight": 440}
    state = Features(teacher._combat_approach).encode(danger(-30, view=wide), teacher, [0, IDLE, 0])
    assert state.features[-11:-3].max() == 1 and state.mask[1] and state.mask[4]
    unseen = Features(teacher._combat_approach).encode(danger(-30, view=None), teacher, [0, IDLE, 0])
    assert not unseen.features[-11:-3].any() and not unseen.mask[1:5].any()
