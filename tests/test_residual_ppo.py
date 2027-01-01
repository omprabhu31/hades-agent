from types import SimpleNamespace

import numpy as np
import pytest
import torch

from agent.policy import HeuristicConfig
from agent.env.actions import ATTACK, CALL, IDLE
from agent.learn.live import run_agent as runner
from agent.learn.residual import FEATURE_SIZE, OPTIONS, Features, ResidualPolicy, State, prior_logits
from agent.learn.residual_live import DAMAGE_BUDGET, REWARD, ResidualRun, RoomReward
from agent.learn.residual_ppo import (
    ResidualConfig, ResidualTrainer, Transition, advantages, fit_critic, load_checkpoint, load_critic,
    save_checkpoint,
)
from agent.macro.planner import RoomGrid


def raw(**kwargs):
    return {"hero": {"x": 0, "y": 0, "hp": 100, "maxHp": 100},
            "room": {"name": "A_Test", "combat": True}, **kwargs}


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
    state = Features(teacher._combat_approach).encode(raw(), teacher, proposed)
    assert state.mask[:-1].all()
    assert not state.mask[19]
    ammo = raw(hero={"x": 0, "y": 0, "castAmmo": 1})
    assert Features().encode(ammo, teacher, proposed).mask[19]
    assert not Features().encode({**ammo, "hud": False}, teacher, proposed).mask[19]
    teacher._protective_dash_ready = False
    assert not Features(teacher._combat_approach).encode(raw(), teacher, proposed).mask[1:9].any()
    for flag in ("stuck_recovery", "wading", "approach_pulse", "short_bank_pulse", "guarded_spawn_wait"):
        protected = SimpleNamespace(**teacher.__dict__, **{flag: True})
        assert Features().encode(raw(), protected, proposed).mask.sum() == 1
    assert Features().encode(raw(), teacher, np.array([0, CALL, 0])).mask.sum() == 1
    assert not Features().encode(raw(), SimpleNamespace(), proposed).mask[1:17].any()


@pytest.mark.parametrize("kind,key", [("wall", "blocking_polygons"), ("gap", "gap_polygons"),
                                      ("lava", "lava_polygons")])
def test_mask_checks_mapped_wall_pit_and_lava(kind, key):
    hazard = {"kind": kind, "vertices": [(85, -150), (500, -150), (500, 150), (85, 150)]}
    teacher = mapped_teacher(flat_grid(**{key: [hazard]}))
    state = Features(teacher._combat_approach).encode(raw(), teacher, [0, IDLE, 0])
    assert not state.mask[1] and not state.mask[9]
    assert state.mask[5] and state.mask[13]


def test_initial_prior_with_changing_masks():
    policy = ResidualPolicy()
    for state, keep in ((sample_state(2, 8), .95), (sample_state(18, threat=False), .995), (sample_state(), 1)):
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
    assert history.encode(raw(hero=lower), teacher, [0, IDLE, 0]).threat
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

    def note_applied_button(self, button):
        self.applied.append(int(button))


def play(teacher, game, correction=None, arm="learner"):
    obs, info = game.reset()
    if correction is not None:
        info["arm"] = arm
    return runner.policy_episode(teacher, correction=correction)(game, obs, info, lambda _: None)


def test_forced_teacher_path_preserves_actions_interface_and_flags(monkeypatch):
    session = ResidualRun(ResidualTrainer(ResidualPolicy()))
    session.arm(1)
    monkeypatch.setattr(session.trainer.policy, "decide", lambda *_: (0, 0.0, 0.0))
    inputs = [raw(button=ATTACK, cast_aim=(1, 1.0), known=[1]), raw(approach=True, bank=True),
              raw(button=CALL, reflex=True, spawn=True, wading=2, escape="wet")]
    expected, actual = FakeEnv(inputs), FakeEnv(inputs)
    play(FakeTeacher(), expected)
    play(FakeTeacher(), actual, session)
    assert actual.sent == expected.sent


def test_arms_alternate_across_visits_and_survive_retry():
    session = ResidualRun(ResidualTrainer(ResidualPolicy()))
    assert [session.arm(v) for v in (1, 1, 2, 2, 3)] == ["teacher", "teacher", "learner", "learner", "teacher"]


@pytest.mark.parametrize("reflex_at, expected", [(None, [3, 1]), (1, [1, 1, 1, 1])])
def test_walk_hold_ends_on_reflex_and_delivers_teacher_feedback(monkeypatch, reflex_at, expected):
    session = ResidualRun(ResidualTrainer(ResidualPolicy()))
    session.arm(1)
    choices = iter((9, 0, 0, 0))
    monkeypatch.setattr(session.trainer.policy, "decide", lambda *_: (next(choices), 0.0, 0.0))
    teacher = FakeTeacher(flat_grid())
    monkeypatch.setattr("agent.learn.residual_live.Features", lambda: Features(teacher.base._combat_approach))
    game = FakeEnv([raw(reflex=i == reflex_at, button=ATTACK) for i in range(4)])
    play(teacher, game, session)
    assert [row.steps for row in session.rows] == expected
    assert game.sent[0][0] == (1, IDLE, 1)
    assert teacher.applied == [IDLE] * expected[0]
    assert session.rows[0].reward == pytest.approx(sum(-REWARD.time_penalty * .995 ** i
                                                       for i in range(expected[0])))


def test_semi_markov_rewards_and_trace_boundaries():
    config = ResidualConfig(gamma=.5, gae_lambda=.5)
    hold = Transition(sample_state(9), 9, 0, .5)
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
    config = ResidualConfig(rollout_steps=3, batch_size=2, epochs=2)
    original = ResidualTrainer(ResidualPolicy(), config, seed=12)
    state = sample_state(17)

    def collect(trainer, count):
        for _ in range(count):
            option, log_prob, value = trainer.policy.decide(state, trainer.sampling)
            trainer.add_room([Transition(state, option, log_prob, value, float(option == 17), 1)])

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


def test_ppo_learns_a_better_option_in_fake_combat():
    config = ResidualConfig(rollout_steps=96, batch_size=48, epochs=4)
    torch.manual_seed(120)
    trainer = ResidualTrainer(ResidualPolicy(), config, seed=19)
    session = ResidualRun(trainer)
    session.arm(1)
    teacher = FakeTeacher()
    threatened = raw(enemies=[{"id": 1, "x": 50, "y": 0, "windup": {"name": "attack"}}])
    state = Features().encode(threatened, teacher, np.array([0, IDLE, 1]))
    features = torch.as_tensor(state.features)
    prior = prior_logits(torch.as_tensor(state.mask), torch.tensor(state.threat))
    initial = trainer.policy(features, prior)[0].exp()[17].item()
    for _ in range(12):
        for _ in range(config.rollout_steps):
            play(teacher, FakeEnv([threatened], better_button=ATTACK), session)
            trainer.add_room(session.rows)
        trainer.update_ready()
    assert trainer.policy(features, prior)[0].exp()[17].item() >= initial * 1.4


def test_update_failure_rolls_back_and_leaves_teacher_playing(monkeypatch, tmp_path):
    trainer = ResidualTrainer(ResidualPolicy(), ResidualConfig(rollout_steps=1))
    session = ResidualRun(trainer)
    session.arm(1)
    teacher = FakeTeacher()
    game = FakeEnv([raw()])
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
    result, _, _ = play(teacher, FakeEnv([raw()]), session)
    assert result["decision"]["option"] == 0


def test_active_fight_defers_an_update_until_combat_ends(tmp_path):
    trainer = ResidualTrainer(ResidualPolicy(), ResidualConfig(rollout_steps=1))
    session = ResidualRun(trainer, first_arm=1)
    recorder = SimpleNamespace(dir=tmp_path)
    teacher = FakeTeacher()
    session.arm(1)
    play(teacher, FakeEnv([raw()]), session)
    session.episode_end({"outcome": "step_limit", "episode": 1}, recorder)
    assert trainer.steps == 1 and trainer.updates == 0

    arm = session.arm(2)
    generator_state = trainer.sampling.get_state()
    result, _, _ = play(teacher, FakeEnv([raw()]), session, arm=arm)
    assert result["decision"]["option"] == 0 and result["decision"]["value"] is not None
    assert torch.equal(generator_state, trainer.sampling.get_state())
    session.episode_end({"outcome": "cleared", "episode": 2}, recorder)
    assert trainer.steps == 0 and trainer.updates == 1
