"""Combat environment tests with a fake bridge, controller and clock."""

from copy import deepcopy

import gymnasium as gym
import numpy as np
import pytest
from gymnasium.utils.env_checker import check_env

from agent.bridge import BridgeMessage
from agent.env import CombatConfig, HadesCombatEnv, RewardConfig, combat
from agent.env.actions import decode_action
from agent.env.observations import BASE_SIZE, HistoryEncoder, encode_observation
from agent.input import Action, Bounds, FakeBackend, InputStopped
from agent.policy import HeuristicPolicy
from scripts import run_baseline


def scene(*, hp=40, active=True, dead=False, enemies=(), name="RoomA", depth=2):
    return {
        "hero": {"x": 100, "y": 200, "hp": hp, "maxHp": 50, "angle": 0, "dead": dead},
        "room": {"name": name, "depth": depth, "combat": active},
        "enemies": list(enemies),
    }


class FakeBridge:
    latest_obs = None

    def __init__(self):
        self.commands = []

    def publish(self, frame, obs, hidden=None):
        self.latest_obs = BridgeMessage("obs", frame, {"obs": obs, "info": hidden or {}}, 0.0)

    def policy_obs(self):
        return self.latest_obs.data["obs"] if self.latest_obs else None

    def command(self, cmd, **kwargs):
        self.commands.append((cmd, kwargs))
        return {"value": kwargs["value"]}


class FakeController:
    def __init__(self):
        self.actions = []
        self.releases = 0
        self.on_apply = None
        self.override = None  # a human override reason, raised by ensure_safe

    def apply(self, action):
        self.actions.append(action)
        if self.on_apply is not None:
            self.on_apply()

    def release_all(self):
        self.releases += 1

    def ensure_safe(self):
        if self.override is not None:
            raise InputStopped(self.override)


class FakeClock:
    def __init__(self):
        self.now = 0.0
        self.callbacks = []

    def monotonic(self):
        return self.now

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds
        while self.callbacks and self.callbacks[0][0] <= self.now:
            _, callback = self.callbacks.pop(0)
            callback()

    def after(self, seconds, callback):
        self.callbacks.append((self.now + seconds, callback))
        self.callbacks.sort(key=lambda scheduled: scheduled[0])


@pytest.fixture
def harness(monkeypatch):
    clock, bridge, controller = FakeClock(), FakeBridge(), FakeController()
    monkeypatch.setattr(combat, "time", clock)
    return bridge, controller, clock


def test_observation_layout_encodes_nearest_units_and_padding():
    obs = scene(enemies=[
        {"id": 2, "x": 800, "y": 200, "hpFrac": 0.2},
        {"id": 1, "x": 70, "y": 240, "armorFrac": 0.75, "shields": 3, "boss": True, "elite": True},
    ])
    obs["hero"].update(castAmmo=2, lastStands=1, callPips=1, callPipPartial=0.5)
    obs["traps"] = [{"x": 100, "y": 200, "disabled": True}]
    obs["breakables"] = [{"x": 400, "y": -1400}]

    vector = encode_observation(obs)
    assert vector.shape == (117,)
    assert vector.dtype == np.float32
    np.testing.assert_allclose(vector[:4], [0.8, 2 / 3, 0.5, 0.6])
    np.testing.assert_allclose(vector[4:13], [-0.03, 0.04, 0.05, 0, 0.75, 0.75, 1, 1, 1])
    np.testing.assert_allclose(vector[13:22], [0.7, 0, 0.7, 0.2, 0, 0, 0, 0, 1])
    np.testing.assert_array_equal(vector[22:76], np.zeros(54))
    np.testing.assert_array_equal(vector[76:92], [0, 0, 1, 1] + [0] * 12)
    np.testing.assert_allclose(vector[92:], [0.3, -1, 1] + [0] * 21 + [1])


def test_units_are_capped_and_world_coordinates_are_not_assumed(harness):
    bridge, controller, _ = harness
    # Farthest units come first in the source arrays.
    units = [{"id": i, "x": 100 + i, "y": 200} for i in range(10, 0, -1)]
    obs = scene(enemies=units)
    obs.update(traps=units, breakables=units)
    bridge.publish(1, obs)
    env = HadesCombatEnv(bridge, controller)
    vector, _ = env.reset()
    assert env.observation_space.contains(vector)
    np.testing.assert_allclose(vector[4:76:9], np.arange(1, 9) / 1000)
    np.testing.assert_allclose(vector[76:92:4], np.arange(1, 5) / 1000)
    np.testing.assert_allclose(vector[92:116:3], np.arange(1, 9) / 1000)
    del obs["hero"]["x"]
    assert not encode_observation(obs)[4:-1].any()


def test_hidden_bridge_data_never_reaches_observation_or_info(harness):
    bridge, controller, _ = harness
    obs = scene(enemies=[{"id": 1, "x": 110, "y": 200, "hpFrac": 0.5}])
    bridge.publish(1, obs, {"heroHealth": 39.9, "enemyHealth": [{"id": 1, "hp": 15}]})
    env = HadesCombatEnv(bridge, controller)
    first, first_info = env.reset()
    bridge.publish(2, deepcopy(obs), {
        "heroHealth": -9, "enemyHealth": [{"id": 1, "hp": 5000}],
        "hero": {"dead": True, "hp": 0}, "room": {"combat": False}, "remainingSpawns": 17,
    })
    second, second_info = env.reset()
    np.testing.assert_array_equal(first, second)
    assert first_info == second_info == {"raw_obs": obs}
    second_info["raw_obs"]["hero"]["hp"] = 5
    assert bridge.policy_obs()["hero"]["hp"] == 40


def test_hidden_hud_values_are_blank_in_vector():
    obs = scene(hp=47)
    obs["hero"].update(castAmmo=3, lastStands=1, callPips=4)
    obs["hud"] = False
    np.testing.assert_array_equal(encode_observation(obs)[:4], [0, 0, 0, 0])


def test_action_decoding_uses_all_aim_sectors_and_window_aspect():
    env = HadesCombatEnv(FakeBridge(), FakeController())
    np.testing.assert_array_equal(env.action_space.nvec, [9, 5, 8])
    dx = 0.25 * 600 / 1200
    assert decode_action([1, 1, 0], (1200, 600)) == Action("right", (0.5 + dx, 0.5), frozenset({"attack"}))
    directions = ["right", "up_right", "up", "up_left", "left", "down_left", "down", "down_right"]
    for sector, direction in enumerate(directions):
        action = decode_action([sector + 1, 4, sector], (1200, 600))
        assert action.movement == direction
        assert action.buttons == {"dash"}
        x, y = (action.aim[0] - 0.5) * 1200, (action.aim[1] - 0.5) * 600
        angle = np.deg2rad(sector * 45)
        np.testing.assert_allclose([x, y], [150 * np.cos(angle), -150 * np.sin(angle)], atol=1e-12)
    assert decode_action([0, 0, 0], (1200, 600)).buttons == set()
    assert decode_action([0, 2, 0], (1200, 600)).buttons == {"special"}
    assert decode_action([0, 3, 0], (1200, 600)).buttons == {"cast"}


def test_step_waits_for_two_frames_after_apply(harness):
    bridge, controller, clock = harness
    bridge.publish(40, scene())
    env = HadesCombatEnv(bridge, controller)
    env.reset()
    bridge.publish(44, scene())

    def apply():
        bridge.publish(45, scene())
        clock.after(0.01, lambda: bridge.publish(46, scene(hp=39)))
        clock.after(0.02, lambda: bridge.publish(47, scene(hp=38)))
        clock.after(0.03, lambda: bridge.publish(48, scene(hp=37)))

    controller.on_apply = apply
    vector, _, terminated, truncated, info = env.step(np.array([3, 1, 2]))
    assert clock.now == pytest.approx(0.02)
    assert bridge.latest_obs.frame == 47
    assert info["raw_obs"]["hero"]["hp"] == 38
    assert vector[0] == pytest.approx(0.76)
    assert not (terminated or truncated)
    assert controller.actions == [Action("up", (0.5, 0.25), frozenset({"attack"}))]


def test_reset_waits_for_active_room_and_sets_requested_speed_once(harness):
    bridge, controller, clock = harness
    bridge.publish(1, {"screen": "LoadScreen", "loading": True})
    clock.after(0.01, lambda: bridge.publish(2, scene(active=False)))
    clock.after(0.02, lambda: bridge.publish(3, scene()))
    env = HadesCombatEnv(bridge, controller, config=CombatConfig(game_speed=3.0))
    vector, _ = env.reset(seed=3)
    assert vector[BASE_SIZE - 1] == 1  # combat flag ends the base frame
    assert clock.now == pytest.approx(0.02)
    assert bridge.commands[0][0] == "speed"
    assert bridge.commands[0][1]["value"] == 3.0
    env.reset(seed=3)
    assert len(bridge.commands) == 1
    assert controller.actions == []


def test_reset_timeout_leaves_no_episode(harness):
    bridge, controller, clock = harness
    env = HadesCombatEnv(bridge, controller, config=CombatConfig(reset_timeout=0.03))
    with pytest.raises(TimeoutError, match="No active combat"):
        env.reset()
    assert clock.now == pytest.approx(0.03)
    with pytest.raises(gym.error.ResetNeeded):
        env.step(np.array([0, 0, 0]))
    assert not controller.actions


def test_publication_race_retries_until_frame_and_policy_view_match(harness, monkeypatch):
    bridge, controller, _ = harness
    bridge.publish(10, scene(hp=48))
    read = bridge.policy_obs

    def advance_once():
        bridge.publish(11, scene(hp=47))
        monkeypatch.setattr(bridge, "policy_obs", read)
        return read()

    monkeypatch.setattr(bridge, "policy_obs", advance_once)
    env = HadesCombatEnv(bridge, controller)
    _, info = env.reset()
    assert info["raw_obs"]["hero"]["hp"] == 47


def test_stalled_step_truncates_and_releases_input(harness):
    bridge, controller, clock = harness
    bridge.publish(1, scene())
    env = HadesCombatEnv(bridge, controller, config=CombatConfig(step_timeout=0.03))
    env.reset()
    _, reward, terminated, truncated, info = env.step(np.array([1, 1, 0]))
    assert clock.now == pytest.approx(0.03)
    assert reward == -RewardConfig().time_penalty
    assert not terminated and truncated
    assert info["outcome"] == "timeout"
    assert controller.releases == 2  # reset and truncation
    env.close()
    assert controller.releases == 3


def test_pause_and_loading_frames_do_not_fake_a_clear(harness):
    bridge, controller, clock = harness
    bridge.publish(1, scene())
    env = HadesCombatEnv(bridge, controller)
    env.reset()

    def apply():
        clock.after(0.01, lambda: bridge.publish(3, {**scene(active=False), "screen": "PauseScreen"}))
        clock.after(0.02, lambda: bridge.publish(4, {"loading": True}))
        clock.after(0.03, lambda: bridge.publish(5, scene()))

    controller.on_apply = apply
    _, _, terminated, truncated, info = env.step(np.array([1, 0, 0]))
    assert not (terminated or truncated)
    assert info["outcome"] is None
    assert bridge.latest_obs.frame == 5


def test_room_change_before_apply_truncates_without_input(harness):
    bridge, controller, _ = harness
    bridge.publish(1, scene())
    env = HadesCombatEnv(bridge, controller)
    env.reset()
    bridge.publish(2, scene(name="RoomB", depth=3))
    _, _, terminated, truncated, info = env.step(np.array([0, 1, 0]))
    assert not terminated and truncated and info["outcome"] == "room_changed"
    assert controller.actions == []


@pytest.mark.parametrize(
    ("after", "hidden", "outcome", "expected_reward"),
    [
        (scene(), {"enemyHealth": [{"id": 1, "hp": 17, "armor": 4}, {"id": 99, "hp": 500}]}, None, 0.08),
        (scene(), {"heroHealth": 38.5}, None, -0.05),
        (scene(), {"heroHealth": 45}, None, -0.01),
        (scene(), {"enemyHealth": []}, None, -0.01),
        (scene(active=False), {"enemyHealth": [], "enemyDeaths": [{"id": 1}]}, "cleared", 2.54),
        (scene(hp=0, active=False, dead=True), {"heroHealth": 0, "enemyHealth": []}, "dead", -3.59),
        (scene(hp=0), {"heroHealth": 0}, None, -1.59),
    ],
)
def test_reward_and_episode_outcome(harness, after, hidden, outcome, expected_reward):
    bridge, controller, clock = harness
    bridge.publish(1, scene(), {"heroHealth": 39.5, "enemyHealth": [{"id": 1, "hp": 20, "armor": 10}]})
    controller.on_apply = lambda: clock.after(0.01, lambda: bridge.publish(3, after, hidden))
    env = HadesCombatEnv(bridge, controller)
    env.reset()
    _, reward, terminated, truncated, info = env.step(np.array([1, 1, 0]))
    assert reward == pytest.approx(expected_reward)
    assert info == {"raw_obs": {**after, "elapsed_frames": 2}, "outcome": outcome,
                    "applied_action": [1, 1, 0], "rerouted": False}
    assert terminated == (outcome is not None)
    assert not truncated


def test_step_limit_and_gymnasium_check_env(harness):
    bridge, controller, clock = harness
    bridge.publish(1, scene())

    def apply():
        frame = bridge.latest_obs.frame + 2
        clock.after(0.01, lambda: bridge.publish(frame, scene()))

    controller.on_apply = apply
    env = HadesCombatEnv(bridge, controller)
    check_env(env, skip_render_check=True)

    env = HadesCombatEnv(bridge, controller, config=CombatConfig(max_steps=1))
    env.reset()
    _, _, terminated, truncated, info = env.step(np.array([0, 0, 0]))
    assert not terminated and truncated and info["outcome"] == "step_limit"


def test_runner_executes_heuristic_with_only_fake_events(harness, monkeypatch, tmp_path):
    bridge, _, clock = harness
    enemy = {"id": 1, "x": 300, "y": 200, "hpFrac": 1}
    bridge.publish(1, scene(enemies=[enemy]), {"enemyHealth": [{"id": 1, "hp": 30}]})
    bounds = Bounds(0, 0, 1200, 600)

    class EpisodeBackend(FakeBackend):
        def mouse_button(self, button, pressed, point):
            super().mouse_button(button, pressed, point)
            if pressed:
                clock.after(0.01, lambda: bridge.publish(3, scene(active=False), {"enemyHealth": [], "enemyDeaths": [{"id": 1}]}))

    backend = EpisodeBackend(bounds)
    slots = []
    monkeypatch.setattr(run_baseline, "wait_for_window", lambda _: (99, bounds))
    monkeypatch.setattr(run_baseline, "QuartzBackend", lambda _: backend)
    monkeypatch.setattr(run_baseline, "require_training_slot", slots.append)
    controller_class = run_baseline.Controller
    monkeypatch.setattr(run_baseline, "Controller", lambda fake: controller_class(fake, stop_file=tmp_path / "STOP"))

    result = run_baseline.run_episode(bridge, CombatConfig(), HeuristicPolicy(), slot=2, seed=5)

    assert slots == [2]
    assert result == {"room": "RoomA", "depth": 2, "steps": 1, "return": 2.54, "outcome": "cleared"}
    assert [event[0] for event in backend.events] == ["move", "mouse_down", "mouse_up"]


def reward_stepper(harness, reward, *, obs=None, info=None):
    bridge, controller, clock = harness
    current = [obs or scene(), info or {}]
    bridge.publish(0, *current)
    env = HadesCombatEnv(bridge, controller, config=CombatConfig(reward=reward))
    env.reset()

    def apply():
        frame = bridge.latest_obs.frame + 2
        clock.after(0.01, lambda: bridge.publish(frame, *current))

    controller.on_apply = apply

    def step(hidden, visible=None, *, button=0):
        current[:] = [visible or scene(), hidden]
        return env.step(np.array([0, button, 0]))[1]

    return step


def test_whiffs_charge_mature_fired_swings_once_and_ignore_button_presses(harness):
    step = reward_stepper(harness, RewardConfig(time_penalty=0, whiff_penalty=0.1, whiff_window_steps=2))
    assert step({}, button=1) == 0  # a cancelled tap produces no fire record
    assert step({}) == 0
    assert step({}) == 0

    fire = {"t": 0.35, "weapon": "SwordWeapon", "id": 1}
    root = {"heroFires": [fire]}
    assert step(root, button=1) == 0
    assert step(root, button=1) == 0
    assert step(root) == pytest.approx(-0.1)
    assert step(root) == 0  # the rolling record cannot restart the same swing

    other = {"t": 0.75, "weapon": "SwordWeapon2", "id": 2}
    landed = {"t": 0.77, "weapon": "SwordWeapon2", "victim": 11, "amount": 25, "fire": 2}
    ledger = {"heroFires": [fire, other], "heroHits": [landed]}
    assert [step(ledger, button=1), step(ledger), step(ledger)] == [0, 0, 0]


@pytest.mark.parametrize(("link", "expected"), [(2, -0.1), (None, 0)])
def test_whiff_attribution_with_overlapping_waves_and_a_late_hit(harness, link, expected):
    step = reward_stepper(harness, RewardConfig(time_penalty=0, whiff_penalty=0.1))
    first = [{"t": 0.05, "weapon": "SwordWeapon", "id": 1},
             {"t": 0.05, "weapon": "SwordThrustWave", "id": 2, "parent": 1}]
    second = [{"t": 0.55, "weapon": "SwordWeapon", "id": 3},
              {"t": 0.55, "weapon": "SwordThrustWave", "id": 4, "parent": 3}]
    hit = {"t": 0.77, "weapon": "SwordThrustWave", "projectile": "SwordThrustWave",
           "victim": 13, "amount": 30}
    if link is not None:
        hit["fire"] = link
    for decision in range(1, 18):
        fires = first if decision < 6 else first + second
        data = {"heroFires": fires, "heroHits": [hit] if decision >= 8 else []}
        assert step(data, button=1 if decision in (1, 6) else 0) == 0
    # The hit landed 0.72 s after the first swing. With a link, the other
    # swing alone missed. Without a link both swings are ambiguous.
    assert step({"heroFires": first + second, "heroHits": [hit]}) == pytest.approx(expected)


def test_unparented_wave_on_the_swing_tick_answers_that_swing(harness):
    # A wave fire without a parent link (the mod could not tie it to a swing)
    # leaves the attribution ambiguous, so the swing is not charged (review 026).
    step = reward_stepper(harness, RewardConfig(time_penalty=0, whiff_penalty=0.1, whiff_window_steps=2))
    fires = [{"t": 0.35, "weapon": "SwordWeapon", "id": 1},
             {"t": 0.35, "weapon": "SwordThrustWave", "id": 2}]
    ledger = {"heroFires": fires}
    assert [step(ledger, button=1), step(ledger), step(ledger), step(ledger)] == [0, 0, 0, 0]


def test_unrelated_hit_cannot_clear_a_pending_whiff(harness):
    step = reward_stepper(harness, RewardConfig(time_penalty=0, whiff_penalty=0.1, whiff_window_steps=1))
    fires = [{"t": 0.05, "weapon": "SwordWeapon", "id": 1},
             {"t": 0.05, "weapon": "RangedWeapon", "id": 2}]
    hit = {"t": 0.06, "weapon": "RangedWeapon", "amount": 30, "fire": 2}
    ledger = {"heroFires": fires, "heroHits": [hit]}
    assert step(ledger) == 0
    assert step(ledger) == pytest.approx(-0.1)


def test_neutral_loss_and_revives_charge_ledger_events_once_through_heals(harness):
    damage = {"t": 0.05, "neutral": True, "amount": 3, "hpAfter": 37, "pipsAfter": 2}
    first = {"t": 0.05, "pipsAfter": 1}
    last = {"t": 0.06, "pipsAfter": 0}
    step = reward_stepper(harness, RewardConfig(time_penalty=0, neutral_hp_penalty=0.2,
                                               revive_penalty=0.4, last_revive_penalty=1.2),
                          info={"heroHealth": 40})
    # Two coincident damage rows both count, even with a heal masking the HP drop.
    ledger = {"heroHealth": 40, "heroDamage": [damage, damage], "revives": [first, last],
              "heroHeals": [{"t": 0.06, "amount": 6}]}
    assert step(ledger) == pytest.approx(-3.44)
    assert step(ledger) == 0


def test_exposure_charges_game_time_even_in_intervals_with_damage(harness):
    step = reward_stepper(harness, RewardConfig(time_penalty=0, lava_exposure_penalty=0.5,
                                               poison_exposure_penalty=1.0), info={"heroHealth": 40})
    poisoned = scene()
    poisoned["hero"]["poisoned"] = True
    ledger = {"heroHealth": 40, "hero": {"onLava": True}}
    assert step(ledger, poisoned) == pytest.approx(-0.15)

    lava_tick = {"t": 0.15, "weapon": "LavaTileWeapon", "neutral": True, "amount": 2}
    ledger = {**ledger, "heroHealth": 38, "heroDamage": [lava_tick]}
    assert step(ledger, poisoned) == pytest.approx(-0.23)  # HP and both exposures
    poison_tick = {"t": 0.25, "effect": "StyxPoison", "amount": 1}
    ledger = {**ledger, "heroHealth": 37, "heroDamage": [lava_tick, poison_tick]}
    assert step(ledger, poisoned) == pytest.approx(-0.19)  # HP and both exposures

    dry = scene()
    dry["hero"]["lava"] = True
    assert step({**ledger, "hero": {"onLava": False}}, dry) == 0  # no cure bonus or vignette cost


def test_dash_penalty_charges_each_fired_dash_once(harness):
    step = reward_stepper(harness, RewardConfig(time_penalty=0, dash_penalty=0.03))
    dash = {"t": 0.05, "weapon": "RushWeapon", "id": 1}
    strike = {"t": 0.1, "weapon": "SwordWeaponDash", "id": 2}  # a dash-strike is an attack, not a dash
    assert step({"heroFires": [dash]}) == pytest.approx(-0.03)
    assert step({"heroFires": [dash, strike]}) == 0  # the same fire is not charged twice
    second = {"t": 0.5, "weapon": "RushWeapon", "id": 3}
    assert step({"heroFires": [dash, strike, second]}) == pytest.approx(-0.03)
    assert step({}, button=4) == 0  # a dash press without a fire record costs nothing
    pair = [{"t": 0.9, "weapon": "RushWeapon", "id": 4}, {"t": 0.95, "weapon": "RushWeapon", "id": 5}]
    assert step({"heroFires": pair}) == pytest.approx(-0.06)  # two dashes in one interval cost twice


def test_default_revive_cost_and_penalty_validation(harness):
    step = reward_stepper(harness, RewardConfig())
    obs = scene()
    obs["hero"]["poisoned"] = True
    assert step({"hero": {"onLava": True}, "heroDamage": [{"neutral": True, "amount": 5}],
                 "revives": [{"pipsAfter": 0}]}, obs) == pytest.approx(-0.71)
    for name in ("whiff_penalty", "neutral_hp_penalty", "revive_penalty", "last_revive_penalty",
                 "lava_exposure_penalty", "poison_exposure_penalty", "dash_penalty"):
        assert getattr(RewardConfig(), name) == (0.5 if name == "revive_penalty" else 0.0)
        with pytest.raises(ValueError, match=name):
            RewardConfig(**{name: -1})


@pytest.mark.parametrize("recovers", [True, False])
def test_combat_input_watchdog_replays_held_action_then_stops_if_needed(harness, recovers):
    from agent.input.watchdog import CombatInputWatchdog

    bridge, controller, clock = harness
    events = []
    focus_calls = []

    def refocus():
        focus_calls.append((bridge.latest_obs.frame, controller.releases))

    watchdog = CombatInputWatchdog(controller, refocus, lambda event, **fields: events.append((event, fields)))
    env = HadesCombatEnv(bridge, controller, config=CombatConfig(navigate=False), input_watchdog=watchdog)
    bridge.publish(1, scene(enemies=[{"id": 1, "x": 202, "y": 200}]))
    env.reset()

    masked = []
    for frame in range(3, 141, 2):
        enemy_x = 202 + frame if recovers else 202
        hp = 40 if recovers else 40 - frame // 10
        sample = scene(hp=hp, enemies=[{"id": 1, "x": enemy_x, "y": 200}])
        if recovers and frame > 51:
            sample["hero"]["x"] += 30 * (frame - 51)  # walking pace, ~30 units per frame
        ledger = {"heroFires": [{"id": 1, "weapon": "LastStandMetaUpgradeShield"}]} if frame == 39 else {}
        clock.after(0.005, lambda: bridge.publish(frame, sample, ledger))
        _, _, terminated, truncated, info = env.step(np.array([1, 1, 0]))

        assert not terminated
        if info.get("watchdog_recovery"):
            masked.append(frame)
        if truncated:
            break

    recovery = [(event, row["frame"]) for event, row in events if event != "action"]
    action = {"frame": 1, "movement": "right", "buttons": ["attack"], "aim": (0.640625, 0.5)}
    # Seconds since the last step, waiting for a frame, until the keys, and the last step's wait (handoff 238).
    assert events[0] == ("action", {**action, "spent": [None, 0.0, 0.0, None]})
    thought, settling, preparing, waited = events[1][1]["spent"]
    assert (thought, settling, preparing) == (0.0, 0.0, 0.0) and 0.005 <= waited < 0.05
    assert "thought_cpu" not in events[0][1] and 0 <= events[1][1]["thought_cpu"] < 1
    assert events[26] == ("resync_action", {**action, "frame": 51})
    assert controller.actions[24] == controller.actions[25]  # replay the held action
    if recovers:
        assert not truncated
        assert masked == [51, 53]
        assert recovery == [("resync", 51), ("resync_action", 51), ("recovered", 53)]
        assert focus_calls == []
        assert controller.releases == 2  # initial reset and re-sync
    else:
        assert truncated and info["outcome"] == "input_lost"
        assert masked == list(range(51, 132, 2))
        assert "RoomA at frame 131" in info["input_error"]
        assert recovery == [("resync", 51), ("resync_action", 51), ("refocus", 91), ("input_lost", 131)]
        assert focus_calls == [(91, 3)]
        assert controller.releases == 5  # reset, three recovery releases, env cleanup
        with pytest.raises(gym.error.ResetNeeded):
            env.step(np.array([1, 1, 0]))


@pytest.mark.parametrize("evidence", ["wall", "turn", "fire", "enemies_stationary", "petrified", "overlay"])
def test_combat_input_watchdog_ignores_legitimate_inactivity(harness, evidence):
    from agent.input.watchdog import CombatInputWatchdog

    bridge, controller, _ = harness
    events = []
    watchdog = CombatInputWatchdog(controller, lambda: pytest.fail("Unexpected refocus"),
                                    lambda event, **fields: events.append(event))
    for frame in range(1, 141):
        obs = scene(enemies=[{"id": 1, "x": 202 if evidence == "enemies_stationary" else 202 + frame, "y": 200}])
        obs["hero"]["angle"] = frame % 10 if evidence == "turn" else 0
        obs["hero"]["petrified"] = evidence == "petrified"
        if evidence == "overlay":
            obs["screens"] = ["Dialog"]
        ledger = {"heroFires": [{"id": frame // 11, "weapon": "SwordWeapon"}]} if evidence == "fire" else {}
        bridge.publish(frame, obs, ledger)
        if frame > 1:
            assert watchdog.check(bridge.latest_obs) is None
        buttons = frozenset({"attack"}) if evidence != "wall" else frozenset()
        watchdog.send(Action("right", buttons=buttons), bridge.latest_obs)
    assert set(events) == {"action"}


def _frozen_hero_run(bridge, watchdog, decide, *, frames=240, nudge=False, hero=None,
                     ledger=None, skip=(), hp=None, enemy_x=None):
    """Publish a frozen hero under attack and send `decide(frame)` every
    other frame, like the default decision cadence. `ledger(frame)` gives the
    hidden fire ledger, frames in `skip` are never published, and `hp` and
    `enemy_x` override the hero's HP and the enemy's position. Return the
    frames at which the watchdog stopped the run."""
    stops = []
    for frame in range(1, frames + 1):
        if frame in skip:
            continue
        x = enemy_x(frame) if enemy_x else 202 + frame
        obs = scene(hp=hp(frame) if hp else 40 - frame // 20, enemies=[{"id": 1, "x": x, "y": 200}])
        obs["hero"].update(hero or {})
        if nudge:
            # Knockback from each hit: about a unit, as in live032n A_Combat02.
            obs["hero"]["x"] += 0.6 * ((frame // 15) % 3)
        bridge.publish(frame, obs, ledger(frame) if ledger else None)
        if frame % 2 == 0:
            continue
        if frame > 1 and (stop := watchdog.check(bridge.latest_obs)) is not None:
            stops.append(frame)
            watchdog.reset()
        watchdog.send(decide(frame), bridge.latest_obs)
    return stops


@pytest.mark.parametrize("pattern", ["idle_between", "knockback"])
def test_combat_input_watchdog_stops_a_freeze_with_idle_decisions_and_knockback(harness, pattern):
    # live032n A_Combat02 depth 3 (frames 829721-830263): the policy mixed
    # neutral decisions with moves and attacks, and hits nudged the frozen
    # hero by under two units. Neither may hide the freeze (review round 2).
    from agent.input.watchdog import CombatInputWatchdog

    bridge, controller, _ = harness
    events = []
    watchdog = CombatInputWatchdog(controller, lambda: {"window": 1},
                                   lambda event, **fields: events.append((event, fields.get("frame"))))

    def decide(frame):
        if pattern == "idle_between" and frame % 6 == 5:
            return Action()  # a neutral decision between requests
        return Action("right" if frame % 12 < 6 else "left", buttons=frozenset({"attack"}) if frame % 8 == 1 else frozenset())

    stops = _frozen_hero_run(bridge, watchdog, decide, nudge=pattern == "knockback")
    recovery = [(event, frame) for event, frame in events if event not in ("action", "resync_action")]
    assert [event for event, _ in recovery[:3]] == ["resync", "refocus", "input_lost"]
    assert stops and stops[0] <= 51 + 40 + 40 + 2


@pytest.mark.parametrize(("button", "hud", "stops"), [
    ("cast", {"castAmmo": 0}, False), ("cast", {"castAmmo": 1}, True),
    ("call", {"callPips": 0}, False), ("call", {"callPips": 1}, True),
    ("call", {}, False),  # no Call boon: the bridge sends no callPips (review round 4)
])
def test_combat_input_watchdog_ignores_presses_the_hud_shows_cannot_fire(harness, button, hud, stops):
    # A cast with no ammo (or a call with no pip) never fires, so a learned
    # policy that spams it against a wall must not look like lost input.
    from agent.input.watchdog import CombatInputWatchdog

    bridge, controller, _ = harness
    watchdog = CombatInputWatchdog(controller, lambda: None, lambda event, **fields: None)

    def decide(frame):
        # One heading only (blocked by a wall); the press toggles on and off.
        return Action("right", buttons=frozenset({button}) if frame % 4 == 1 else frozenset())

    assert bool(_frozen_hero_run(bridge, watchdog, decide, hero=hud)) is stops


def _recovery_watchdog(controller, events):
    from agent.input.watchdog import CombatInputWatchdog

    return CombatInputWatchdog(controller, lambda: {"window": 1},
                               lambda event, **fields: events.append((event, fields.get("frame"))))


def _recovery(events):
    return [(event, frame) for event, frame in events if event not in ("action", "resync_action")]


@pytest.mark.parametrize(("weapon", "traits"), [
    ("FistWeapon", None), ("GunWeapon", None),
    ("SwordWeapon", [{"name": "SwordTwoComboTrait"}]),  # Flurry Slash on the tray
])
def test_combat_input_watchdog_stops_a_held_attack_after_a_first_swing(harness, weapon, traits):
    # Codex review round 3: the policy holds one heading and the attack. The
    # first swing answers, then the hero freezes. With no new press and one
    # heading the freeze went unchallenged indefinitely; an attack held on an
    # arm that repeats while held asks for another swing, so it must count as
    # a challenge again. Review round 4: only arms that do repeat.
    bridge, controller, _ = harness
    events = []
    swing = [{"id": 7, "weapon": weapon}]
    stops = _frozen_hero_run(bridge, _recovery_watchdog(controller, events),
                             lambda frame: Action("right", buttons=frozenset({"attack"})),
                             frames=500, hero={"weapon": weapon, "traits": traits},
                             ledger=lambda frame: {"heroFires": swing} if frame >= 11 else {})
    recovery = _recovery(events)
    assert [event for event, _ in recovery[:3]] == ["resync", "refocus", "input_lost"]
    # The swing at frame 11 answers, and the attack still held then challenges.
    assert recovery[0] == ("resync", 61) and stops[0] == 141


@pytest.mark.parametrize(("weapon", "hero"), [
    ("SwordWeapon", {}),
    ("SwordWeapon", {"traits": [{"name": "SwordConsecrationTrait"}]}),  # Arthur keeps ForceReleaseOnSwap
    ("ShieldWeapon", {}),
])
def test_combat_input_watchdog_does_not_count_a_held_single_swing(harness, weapon, hero):
    # Review round 4: PlayerWeapons.sjson gives the base sword FullyAutomatic
    # = false and ForceReleaseOnSwap = true, so a held attack swings once;
    # the shield's held attack charges a Bull Rush that fires on release.
    # Counting either as a repeated request caused false re-syncs, and the
    # re-sync's release fired an unrequested Bull Rush.
    bridge, controller, _ = harness
    events = []
    swing = [{"id": 7, "weapon": weapon}]
    stops = _frozen_hero_run(bridge, _recovery_watchdog(controller, events),
                             lambda frame: Action("right", buttons=frozenset({"attack"})),
                             frames=500, hero={"weapon": weapon, **hero},
                             ledger=lambda frame: {"heroFires": swing} if frame >= 11 else {})
    assert stops == [] and _recovery(events) == [] and controller.releases == 0


def test_combat_input_watchdog_does_not_count_a_held_charge_attack(harness):
    # A bow (or spear) attack held down charges and fires only on release, so
    # holding it with one heading against a wall is not a request for a fire.
    bridge, controller, _ = harness
    events = []
    swing = [{"id": 7, "weapon": "BowWeapon"}]
    stops = _frozen_hero_run(bridge, _recovery_watchdog(controller, events),
                             lambda frame: Action("right", buttons=frozenset({"attack"})),
                             frames=500, hero={"weapon": "BowWeapon"},
                             ledger=lambda frame: {"heroFires": swing} if frame >= 11 else {})
    assert stops == [] and _recovery(events) == []


@pytest.mark.parametrize(("weapon", "equipped"), [
    ("RubbleFall", "SwordWeapon"), ("AresKillBuff", "SwordWeapon"), ("DeathAreaWeakenAphrodite", "SwordWeapon"),
    ("HeroTouchdown", "SwordWeapon"), ("ChainLightning", "SwordWeapon"),
    # Review round 4: automatic fires that share the arm's name prefix.
    ("FistDetonationWeapon", "FistWeapon"), ("FistKillNova", "FistWeapon"), ("FistKillBuff", "FistWeapon"),
    ("GunReloadSelf", "GunWeapon"), ("GunBombImmolation", "GunWeapon"), ("SpearThrowImmolation", "SpearWeapon"),
    ("SpearWeaponThrowInvisibleReturn", "SpearWeapon"), ("ShieldRevengeEmpower", "ShieldWeapon"),
    ("ShieldBarrier", "ShieldWeapon"),
    # A Beowulf unload fires the cast from the hero with no cast press.
    ("RangedWeapon", "ShieldWeapon"),
    # Review round 5: GunBombDetonate fires it from the hero when a bomb dies.
    ("GunBombWeapon", "GunWeapon"),
])
def test_combat_input_watchdog_ignores_automatic_fires(harness, weapon, equipped):
    # Codex review round 3: fires the hero makes with no input (falling
    # rubble in live032 alert windows near frames 544589 and 803108) are not
    # a response to the attack the policy pressed.
    bridge, controller, _ = harness
    events = []

    def decide(frame):
        return Action("right" if frame % 12 < 6 else "left",
                      buttons=frozenset({"attack"}) if frame % 8 == 1 else frozenset())

    stops = _frozen_hero_run(bridge, _recovery_watchdog(controller, events), decide,
                             hero={"weapon": equipped},
                             ledger=lambda frame: {"heroFires": [{"id": frame // 10, "weapon": weapon}]})
    assert [event for event, _ in _recovery(events)[:3]] == ["resync", "refocus", "input_lost"]
    assert stops and stops[0] <= 51 + 40 + 40 + 2


@pytest.mark.parametrize(("weapon", "equipped", "button"), [
    ("SwordWeapon", "SwordWeapon", "attack"), ("SwordWeaponDash", "SwordWeapon", "attack"),
    ("SwordThrustWave", "SwordWeapon", "attack"), ("RushWeapon", "SwordWeapon", "attack"),
    ("RangedWeapon", "SwordWeapon", "cast"), ("AthenaShoutWeapon", "SwordWeapon", "attack"),
    # Review round 4: input fires missing from round 3.
    ("RushWeaponGilgamesh", "FistWeapon", "attack"), ("NPC_Thanatos_01_Assist", "SwordWeapon", "attack"),
    ("SpearRushWeapon", "SpearWeapon", "special"), ("FistNovaWave", "FistWeapon", "special"),
    # Review round 5: the Hera and Beowulf aspects' cast press loads ammo.
    ("LoadAmmoApplicator", "BowWeapon", "cast"), ("SelfLoadAmmoApplicator", "ShieldWeapon", "cast"),
])
def test_combat_input_watchdog_counts_input_driven_fires(harness, weapon, equipped, button):
    bridge, controller, _ = harness
    events = []

    def decide(frame):
        return Action("right" if frame % 12 < 6 else "left",
                      buttons=frozenset({button}) if frame % 8 == 1 else frozenset())

    stops = _frozen_hero_run(bridge, _recovery_watchdog(controller, events), decide,
                             hero={"weapon": equipped},
                             ledger=lambda frame: {"heroFires": [{"id": frame // 10, "weapon": weapon}]})
    assert stops == [] and _recovery(events) == []


def test_combat_input_watchdog_held_cast_does_not_let_a_delayed_unload_answer():
    # Codex review round 5: a cast held from the start kept asking for a cast
    # fire after a shield throw had answered the window, so a later Beowulf
    # unload (RangedWeapon, no cast press) erased the stall evidence and put
    # the re-sync back from 53 to 91.
    def run(unload):
        bridge, controller = FakeBridge(), FakeController()
        events = []

        def ledger(frame):
            rows = [{"id": 1, "weapon": "ShieldThrow"}] if frame >= 3 else []
            if unload and frame >= 41:
                rows.append({"id": 2, "weapon": "RangedWeapon"})
            return {"heroFires": rows}

        def decide(frame):
            return Action("right" if frame % 12 < 6 else "left", buttons=frozenset({"cast"}))

        _frozen_hero_run(bridge, _recovery_watchdog(controller, events), decide,
                         hero={"weapon": "ShieldWeapon", "castAmmo": 1}, ledger=ledger)
        return _recovery(events)[0]

    assert run(unload=True) == run(unload=False)


def test_combat_input_watchdog_resync_replays_only_the_current_request(harness):
    # Codex review round 4: after one attack request and then neutral
    # decisions, the re-sync replayed the old attack, pressing a button the
    # policy had already released. It now waits for a current request and
    # replays only that.
    bridge, controller, _ = harness
    events = []
    watchdog = _logging_watchdog(controller, events)

    def decide(frame):
        if frame == 1:
            return Action("right", buttons=frozenset({"attack"}))
        return Action("left") if frame >= 151 else Action()

    _frozen_hero_run(bridge, watchdog, decide, frames=160)
    resyncs = [(fields["frame"], fields["movement"], fields["buttons"])
               for event, fields in events if event == "resync_action"]
    assert [fields["frame"] for event, fields in events if event == "resync"] == [153]
    assert resyncs == [(153, "left", [])]


def _logging_watchdog(controller, events):
    from agent.input.watchdog import CombatInputWatchdog

    return CombatInputWatchdog(controller, lambda: {"window": 1},
                               lambda event, **fields: events.append((event, fields)))


def test_combat_input_watchdog_keeps_the_stage_across_a_gap(harness):
    # Claude review round 3: one long gap in the same fight cleared the whole
    # state, so a stall that had reached re-sync started over from detection.
    bridge, controller, _ = harness
    events = []

    def decide(frame):
        return Action("right" if frame % 12 < 6 else "left", buttons=frozenset({"attack"}) if frame % 8 == 1 else frozenset())

    stops = _frozen_hero_run(bridge, _recovery_watchdog(controller, events), decide,
                             skip=range(61, 81))  # 20 frames, ten after the re-sync at 51
    recovery = _recovery(events)
    assert [event for event, _ in recovery[:3]] == ["resync", "refocus", "input_lost"]
    assert recovery[0] == ("resync", 51) and recovery[1][1] < 51 + 30 + 40 + 20 + 2
    assert stops


def test_combat_input_watchdog_escalates_after_one_hit_from_stationary_enemies(harness):
    # Codex review round 3: one hit against enemies that never move starts a
    # re-sync; the later stages must not wait for fresh evidence forever.
    bridge, controller, _ = harness
    events = []

    def decide(frame):
        return Action("right" if frame % 12 < 6 else "left", buttons=frozenset({"attack"}) if frame % 8 == 1 else frozenset())

    stops = _frozen_hero_run(bridge, _recovery_watchdog(controller, events), decide,
                             hp=lambda frame: 40 if frame < 30 else 39, enemy_x=lambda frame: 202)
    assert [event for event, _ in _recovery(events)[:3]] == ["resync", "refocus", "input_lost"]
    assert stops


def test_combat_input_watchdog_honours_a_human_override_before_refocus(harness):
    # Forced activation must not pull Hades back in front of a human who
    # switched away during the last decision interval.
    bridge, controller, _ = harness
    events = []
    focus_calls = []
    from agent.input.watchdog import CombatInputWatchdog

    watchdog = CombatInputWatchdog(controller, lambda: focus_calls.append(1),
                                   lambda event, **fields: events.append((event, fields.get("frame"))))

    def decide(frame):
        if frame == 89:
            controller.override = "Hades is no longer the foreground application."
        return Action("right" if frame % 12 < 6 else "left", buttons=frozenset({"attack"}) if frame % 8 == 1 else frozenset())

    with pytest.raises(InputStopped, match="foreground"):
        _frozen_hero_run(bridge, watchdog, decide)
    assert [event for event, _ in _recovery(events)] == ["resync"] and focus_calls == []


def test_combat_input_watchdog_propagates_window_loss_during_refocus(harness):
    from agent.input.quartz import GameWindowNotFound
    from agent.input.watchdog import CombatInputWatchdog

    bridge, controller, _ = harness
    events = []

    def refocus():
        raise GameWindowNotFound("window disappeared during refocus")

    watchdog = CombatInputWatchdog(controller, refocus,
                                   lambda event, **fields: events.append((event, fields.get("frame"))))

    def decide(frame):
        return Action("right" if frame % 12 < 6 else "left")

    with pytest.raises(GameWindowNotFound, match="window disappeared"):
        _frozen_hero_run(bridge, watchdog, decide)
    assert [event for event, _ in _recovery(events)] == ["resync"]


def test_boss_room_runs_past_the_normal_limit(harness):
    # live052b/052d: A_MiniBoss04 was truncated at 1,800 steps while being won.
    bridge, controller, clock = harness
    for name, limit in (("A_Combat12", 3), ("A_MiniBoss04", 5)):
        bridge.publish(bridge.latest_obs.frame + 1 if bridge.latest_obs else 1, scene(name=name))

        def apply(name=name):
            frame = bridge.latest_obs.frame + 2
            clock.after(0.01, lambda: bridge.publish(frame, scene(name=name)))

        controller.on_apply = apply
        env = HadesCombatEnv(bridge, controller, config=CombatConfig(max_steps=3, boss_max_steps=5))
        env.reset()
        outcomes = [env.step(np.array([0, 0, 0]))[4]["outcome"] for _ in range(limit)]
        assert outcomes[:-1] == [None] * (limit - 1) and outcomes[-1] == "step_limit", (name, outcomes)


@pytest.mark.parametrize("speed, enabled", [(None, False), (0.5, True), (1.0, True),
                                             (1.001, False), (3.0, False)])
def test_bank_pulse_speed_boundary(harness, speed, enabled):
    bridge, controller, _ = harness
    env = HadesCombatEnv(bridge, controller, config=CombatConfig(game_speed=speed))
    assert (env.bank_pulse_guard is not None) == enabled


@pytest.mark.parametrize("with_watchdog", [False, True])
@pytest.mark.parametrize("previous", ["held_walk", "bank_pulse"])
@pytest.mark.parametrize("blocked", [False, True])
def test_bank_pulse_certifies_from_settled_pose(harness, monkeypatch, with_watchdog, previous, blocked):
    from agent.input.watchdog import CombatInputWatchdog
    from agent.macro import planner
    from test_asphodel_crossings import island_grid

    bridge, controller, clock = harness
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)
    observations = scene(name="B_Test", enemies=[{"id": 1, "x": 425, "y": 12.5}])
    observations["doors"] = [{"id": 10, "x": 425, "y": 12.5}]

    def publish(x):
        obs = deepcopy(observations)
        obs["hero"].update(x=x, y=12.5)
        frame = bridge.latest_obs.frame + 1 if bridge.latest_obs is not None else 1
        bridge.publish(frame, obs)
        bridge.latest_obs.t = clock.time()

    publish(-100)
    watchdog = (CombatInputWatchdog(controller, lambda: None, lambda *args, **kwargs: None)
                if with_watchdog else None)
    env = HadesCombatEnv(bridge, controller, config=CombatConfig(game_speed=1.0), input_watchdog=watchdog)
    env.reset()

    certifications = []
    adjust = env._navigator.adjust

    def record(action, obs, **kwargs):
        if kwargs.get("bank_guard") is not None:
            certifications.append((clock.now, obs["hero"]["x"]))
        return adjust(action, obs, **kwargs)

    monkeypatch.setattr(env._navigator, "adjust", record)
    releases = []
    presses = []
    final_x = 0 if blocked else -22

    def settle(x, *, residual=False):
        # The first two observations look stationary but arrive too early.
        # The first two late observations disagree if there is residual travel.
        samples = [(0.03, -100), (0.08, -100), (0.15, -45 if residual else x),
                   (0.20, x), (0.25, x)]
        for delay, position in samples:
            clock.after(delay, lambda position=position: publish(position))

    def release():
        releases.append(clock.now)
        if previous == "held_walk" and len(releases) == 1:
            settle(final_x, residual=True)
        elif previous == "bank_pulse" and len(releases) == 1:
            settle(-100)
        elif previous == "bank_pulse" and len(releases) == 2:
            settle(final_x, residual=True)
        else:
            settle(final_x)

    def apply():
        action = controller.actions[-1]
        if action.movement is not None and action.aim is None:
            # Model dispatch overhead before key-down. It must not reduce the hold.
            clock.sleep(0.06)
            presses.append(clock.now)
        else:
            clock.after(0.01, lambda: publish(-95))
            clock.after(0.02, lambda: publish(-90))

    monkeypatch.setattr(controller, "release_all", release)
    controller.on_apply = apply
    action = np.array([1, 0, 0])
    if previous == "held_walk":
        env.step(action)
    else:
        env.short_bank_pulse = True
        _, _, _, _, info = env.step(action)
        assert info["raw_obs"]["hero"]["x"] == final_x
        assert certifications == [(pytest.approx(releases[0] + 0.20, abs=0.0051), -100)]
        assert releases[1] - presses[0] == pytest.approx(0.035)
        assert clock.now >= releases[1] + 0.25 - 1e-6
    env.short_bank_pulse = True
    _, _, terminated, truncated, info = env.step(action)
    assert not (terminated or truncated)
    cert_time, cert_x = certifications[-1]
    transition_release = releases[0 if previous == "held_walk" else 1]
    assert cert_time >= transition_release + 0.25 - 1e-6
    assert cert_x == final_x
    assert info["applied_action"] == ([0, 0, 0] if blocked else [1, 0, 0])
    assert controller.actions[-1].aim is None
    if not blocked:
        assert releases[-1] - presses[-1] == pytest.approx(0.035)
        assert clock.now >= releases[-1] + 0.20 - 1e-6
    if watchdog is not None:
        assert watchdog._applied.movement is None


def test_unconfirmed_removals_and_confirmed_death_pay_only_once(harness):
    enemy = {"id": 1, "hp": 100, "armor": 20}
    step = reward_stepper(harness, RewardConfig(time_penalty=0), info={"enemyHealth": [enemy]})
    assert step({"enemyHealth": []}) == 0
    assert step({"enemyHealth": [{**enemy, "charmed": True}]}) == 0
    assert step({"enemyHealth": []}) == 0
    death = {"enemyHealth": [], "enemyDeaths": [{"id": 1}]}
    assert step(death) == pytest.approx(1.45)
    assert step({"enemyHealth": [enemy]}) == 0
    assert step(death) == 0


def test_enemy_damage_does_not_refarm_heals_but_new_boss_phases_pay(harness):
    def ledger(hp, armour, phase):
        return {"enemyHealth": [{"id": 1, "hp": hp, "armor": armour, "phase": phase}], "enemyDeaths": []}

    step = reward_stepper(harness, RewardConfig(time_penalty=0), info=ledger(100, 20, 1))
    assert step(ledger(20, 0, 1)) == 1
    assert step(ledger(100, 20, 1)) == 0
    assert step(ledger(20, 0, 1)) == 0
    assert step(ledger(0, 0, 1)) == pytest.approx(0.2)  # phase depletion is not a kill
    assert step(ledger(100, 20, 2)) == 0
    assert step(ledger(20, 0, 2)) == 1


def test_lethal_hit_cost_is_clamped_even_with_revive_and_hidden_hud(harness):
    obs = scene()
    obs["hero"].pop("maxHp")
    step = reward_stepper(harness, RewardConfig(time_penalty=0), obs=obs,
                          info={"heroHealth": 40, "heroMaxHealth": 50, "heroDamage": []})
    hidden = {"heroHealth": 50, "heroMaxHealth": 50,
              "heroDamage": [{"id": 1, "t": 0.02, "amount": 100, "hpAfter": 0}],
              "heroHeals": [{"t": 0.03, "amount": 50}], "revives": [{"pipsAfter": 0}]}
    assert step(hidden, obs) == pytest.approx(-2.1)
    assert step(hidden, obs) == 0


def test_fire_attribution_update_is_not_a_second_event():
    old = {"heroFires": [{"id": 2, "weapon": "SwordThrustWave"}]}
    new = {"heroFires": [{**old["heroFires"][0], "parent": 1}, {"id": 3, "weapon": "SwordWeapon"}]}
    assert list(combat._new_events(old, new, "heroFires")) == new["heroFires"][1:]


def test_optional_dash_cost_covers_rush_variants(harness):
    step = reward_stepper(harness, RewardConfig(time_penalty=0, dash_penalty=0.1))
    rows = [{"id": 1, "weapon": "RamWeapon"}, {"id": 2, "weapon": "RushWeaponGilgamesh"}]
    assert step({"heroFires": rows}) == pytest.approx(-0.2)
    assert step({"heroFires": [{**rows[0], "parent": 5}, rows[1]]}) == 0


@pytest.mark.parametrize("outcome", ["timeout", "room_changed"])
def test_hero_damage_is_charged_on_truncation(harness, outcome):
    bridge, controller, clock = harness
    totals = {"heroDamageTotal": 10, "neutralDamageTotal": 0, "heroMaxHealth": 50}
    bridge.publish(1, scene(), totals)
    env = HadesCombatEnv(bridge, controller, config=CombatConfig(step_timeout=0.03))
    env.reset()
    after = scene(name="RoomB", depth=3) if outcome == "room_changed" else scene()
    controller.on_apply = lambda: clock.after(
        0.01, lambda: bridge.publish(2, after, {**totals, "heroDamageTotal": 20}))
    _, reward, terminated, truncated, info = env.step(np.array([0, 0, 0]))
    assert not terminated and truncated and info["outcome"] == outcome
    assert reward == pytest.approx(-0.41)


def test_false_combat_flag_waits_for_real_clear(harness):
    bridge, controller, clock = harness
    ledger = {"encounterId": 1, "enemyHealth": [{"id": 1, "hp": 50}]}
    bridge.publish(1, scene(), ledger)
    env = HadesCombatEnv(bridge, controller)
    env.reset()

    def apply():
        clock.after(0.01, lambda: bridge.publish(3, scene(active=False), ledger))
        clock.after(0.02, lambda: bridge.publish(4, scene(), ledger))

    controller.on_apply = apply
    _, reward, terminated, truncated, info = env.step(np.array([0, 0, 0]))
    assert not terminated and not truncated and info["outcome"] is None
    assert reward == -RewardConfig().time_penalty

    # The decision reader can miss the scene that contained the ending.
    bridge.publish(5, scene(name="RoomB", depth=3), {
        "encounterId": 2, "encounterEnding": {"id": 1, "outcome": "cleared"},
    })
    _, reward, terminated, truncated, info = env.step(np.array([0, 0, 0]))
    assert terminated and not truncated and info["outcome"] == "cleared"
    assert reward == pytest.approx(1.99)
    assert len(controller.actions) == 1
    assert info["applied_action"] is None


def test_boss_death_presentation_waits_for_the_latched_clear(harness):
    # live075 A_Boss01: combat turned false 158 frames (about 8 s) before the
    # encounter completed, with no required enemy left; a 3 s step timeout
    # logged every won Fury fight as a timeout (handoff 101).
    bridge, controller, clock = harness
    ledger = {"encounterId": 4, "requiredEnemies": True}
    bridge.publish(1, scene(), ledger)
    env = HadesCombatEnv(bridge, controller, config=CombatConfig(step_timeout=0.05))
    env.reset()
    done = {"encounterId": 4, "requiredEnemies": False}

    def apply():
        for index in range(30):  # 0.3 s of presentation, six step timeouts
            clock.after(0.01 * (index + 1), lambda f=3 + index: bridge.publish(f, scene(active=False), done))
        clock.after(0.31, lambda: bridge.publish(
            40, scene(active=False), {**done, "encounterEnding": {"id": 4, "outcome": "cleared"}}))

    controller.on_apply = apply
    _, _, terminated, truncated, info = env.step(np.array([0, 0, 0]))
    assert terminated and not truncated and info["outcome"] == "cleared"


def test_encounter_end_grace_is_one_budget_per_wait(harness, monkeypatch):
    # Antigravity, 101: flipping out of the pending state and back must not
    # restart the grace, so a latch that never comes still times out.
    import agent.env.combat as combat
    monkeypatch.setattr(combat, "ENCOUNTER_END_GRACE_S", 0.1)
    bridge, controller, clock = harness
    ledger = {"encounterId": 4, "requiredEnemies": True}
    bridge.publish(1, scene(), ledger)
    env = HadesCombatEnv(bridge, controller, config=CombatConfig(step_timeout=0.05))
    env.reset()
    done = {"encounterId": 4, "requiredEnemies": False}

    def apply():
        # Pending, then a one-frame flicker of required enemies, repeatedly.
        for index in range(100):
            frame = 3 + index
            flicker = index % 11 == 10  # 0.1 s pending (one budget), then one frame out
            clock.after(0.01 * (index + 1), lambda f=frame, x=flicker: bridge.publish(
                f, scene(active=False), ledger if x else done))

    controller.on_apply = apply
    _, _, terminated, truncated, info = env.step(np.array([0, 0, 0]))
    # The wait ends after one budget; the outcome depends on the last frame
    # (cleared if it shows no required enemy, else timeout).
    assert info["outcome"] in ("cleared", "timeout")
    # About step_timeout + one grace budget (0.15 s, frame ~18), not the whole
    # 1 s stream that per-streak budgets would wait through.
    assert bridge.latest_obs.frame < 40


def test_hades_dialogue_after_the_kill_still_scores_a_clear(harness, monkeypatch):
    # Grok, 101: after Hades dies his dialogue and the run-clear screen wait
    # for input, so the latch cannot arrive inside the step.
    import agent.env.combat as combat
    monkeypatch.setattr(combat, "ENCOUNTER_END_GRACE_S", 0.1)
    bridge, controller, clock = harness
    ledger = {"encounterId": 9, "requiredEnemies": True}
    bridge.publish(1, scene(), ledger)
    env = HadesCombatEnv(bridge, controller, config=CombatConfig(step_timeout=0.05))
    env.reset()
    done = {"encounterId": 9, "requiredEnemies": False}

    def apply():
        clock.after(0.01, lambda: bridge.publish(3, scene(active=False), done))
        for index in range(40):
            clock.after(0.02 + 0.01 * index, lambda f=4 + index: bridge.publish(
                f, {**scene(active=False), "screen": "Dialog"}, done))

    controller.on_apply = apply
    _, reward, terminated, truncated, info = env.step(np.array([0, 0, 0]))
    assert terminated and not truncated and info["outcome"] == "cleared"
    assert reward > 1.5  # the clear bonus is paid


def test_combat_off_with_required_enemies_still_times_out(harness):
    bridge, controller, clock = harness
    ledger = {"encounterId": 4, "requiredEnemies": True}
    bridge.publish(1, scene(), ledger)
    env = HadesCombatEnv(bridge, controller, config=CombatConfig(step_timeout=0.05))
    env.reset()
    controller.on_apply = lambda: clock.after(0.01, lambda: bridge.publish(3, scene(active=False), ledger))
    _, _, terminated, truncated, info = env.step(np.array([0, 0, 0]))
    assert not terminated and truncated and info["outcome"] == "timeout"


def test_episode_metrics_reject_unconfirmed_kills_and_count_gross_loss():
    from scripts.run_agent import EpisodeMetrics

    ledger = {"enemyHealth": [{"id": 1, "hp": 100}], "heroHealth": 40, "heroDamage": []}
    metrics = EpisodeMetrics(BridgeMessage("obs", 0, {"info": ledger}, 0))
    metrics.update(BridgeMessage("obs", 2, {"info": {
        "enemyHealth": [], "heroHealth": 50, "heroDamage": [{"amount": 100, "hpAfter": 0}],
    }}, 0))
    assert metrics.as_dict() == {"damage_dealt": 0, "damage_taken": 40, "kills": 0, "game_seconds": 0.1}


def test_report_labels_excluded_episodes_and_rescued_progress(monkeypatch, tmp_path):
    import json
    from scripts import make_report

    monkeypatch.setattr(make_report, "RUNS", tmp_path)
    run = tmp_path / "example"
    run.mkdir()
    (run / "meta.json").write_text("{}")
    (run / "episodes.jsonl").write_text("\n".join(map(json.dumps, [
        {"outcome": "input_lost"},
        {"outcome": "cleared", "interrupted": True},
        {"outcome": "step_limit", "rescued": True, "rescue_outcome": "cleared"},
    ])))
    make_report.main()
    report = (tmp_path / "report.html").read_text()
    assert "<th>Excluded</th>" in report and "<td>input lost</td>" in report
    assert "<td>interrupted</td>" in report
    assert ">step_limit</td>" in report and "<td>Heuristic rescue: cleared</td>" in report


def test_retry_cannot_refarm_damage_in_same_encounter(harness):
    bridge, controller, clock = harness
    enemy = {"id": 1, "hp": 100}
    ledger = {"encounterId": 1, "enemyHealth": [enemy]}
    bridge.publish(1, scene(), ledger)
    env = HadesCombatEnv(bridge, controller, config=CombatConfig(max_steps=1))
    action = np.array([0, 0, 0])
    hurt = {**ledger, "enemyHealth": [{**enemy, "hp": 20}]}

    env.reset()
    controller.on_apply = lambda: clock.after(0.01, lambda: bridge.publish(3, scene(), hurt))
    assert env.step(action)[1] == pytest.approx(0.79)
    bridge.publish(4, scene(), ledger)
    env.reset()
    controller.on_apply = lambda: clock.after(0.01, lambda: bridge.publish(6, scene(), hurt))
    assert env.step(action)[1] == pytest.approx(-0.01)


@pytest.mark.parametrize("enabled", [False, True])
def test_camera_filter_only_changes_policy_enemies(harness, enabled):
    bridge, controller, clock = harness
    obs = scene(name="A_Combat17", enemies=[
        {"id": 1, "x": 200, "y": 300},
        {"id": 2, "x": 100, "y": 850},  # outside the nominal box, inside the margin
        {"id": 3, "x": 1500, "y": 200},
    ])
    ledger = {"enemyHealth": [{"id": 3, "hp": 60}], "camera": {"zoom": 0.1}}
    expected = deepcopy(obs)
    if enabled:
        expected["enemies"].pop()
    env = HadesCombatEnv(bridge, controller, config=CombatConfig(filter_offscreen_enemies=enabled))
    bridge.publish(10, obs, ledger)

    # The full vector, history tail included, comes from the filtered bridge
    # obs alone, as if the hidden rows had never been sent.
    reference = HistoryEncoder()
    seen = []
    navigator = env._navigator
    adjust = navigator.adjust
    navigator.adjust = lambda action, visible, **kw: (
        seen.append(deepcopy(visible)), wading.append(kw["wading"]), adjust(action, visible, **kw))[2]
    env.wading, wading = 3, []

    vector, info = env.reset()
    assert info["raw_obs"] == expected
    np.testing.assert_array_equal(vector[:BASE_SIZE], encode_observation(expected))
    np.testing.assert_array_equal(vector, reference.encode(expected, 10))

    controller.on_apply = lambda: clock.after(0.01, lambda: bridge.publish(12, obs, ledger))
    vector, _, _, _, info = env.step(np.array([0, 0, 0]))
    assert info["raw_obs"] == {**expected, "elapsed_frames": 2}
    np.testing.assert_array_equal(vector[:BASE_SIZE], encode_observation(expected))
    reference.record_action(np.array([0, 0, 0]))
    np.testing.assert_array_equal(vector, reference.encode(expected, 12))
    assert seen == [expected] and wading == [3]  # the heading of a meant wet dash comes along (handoff 277)
    assert env.metrics_message.data["info"] == ledger
    assert [unit["id"] for unit in bridge.policy_obs()["enemies"]] == [1, 2, 3]


@pytest.mark.parametrize("room,screen,combat_active", [
    ("A_Boss01", "InGameUI", True),
    ("C_Combat01", "InGameUI", True),
    ("A_Combat17", "PauseMenu", True),
    ("A_Combat17", "InGameUI", False),
])
def test_camera_filter_skips_unsupported_views(room, screen, combat_active):
    obs = scene(name=room, active=combat_active, enemies=[{"id": 1, "x": 3000, "y": 200}])
    obs["screen"] = screen
    assert combat.enemy_view(obs) is obs


def test_bank_pulse_releases_before_a_late_observation(harness, monkeypatch):
    from agent.macro import planner
    from test_asphodel_crossings import island_grid

    bridge, controller, clock = harness
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)

    def publish(x):
        frame = bridge.latest_obs.frame + 1 if bridge.latest_obs else 1
        obs = scene(name="B_Test", enemies=[{"id": 1, "x": 425, "y": 12.5}])
        obs["hero"].update(x=x, y=12.5)
        obs["doors"] = [{"id": 10, "x": 425, "y": 12.5}]
        bridge.publish(frame, obs)
        bridge.latest_obs.t = clock.time()

    publish(-100)
    env = HadesCombatEnv(bridge, controller, config=CombatConfig(game_speed=1.0))
    env.reset()
    env.short_bank_pulse = True
    pressed = []
    released = []
    controller.on_apply = lambda: pressed.append(clock.now)

    def release():
        released.append(clock.now)
        if len(released) == 1:
            for delay in (0.05, 0.10, 0.15, 0.20):
                clock.after(delay, lambda: publish(-100))
        elif len(released) == 2:
            for delay in (0.65, 0.70, 0.75, 0.80, 0.85):
                clock.after(delay, lambda: publish(-82))

    monkeypatch.setattr(controller, "release_all", release)
    _, _, terminated, truncated, info = env.step(np.array([1, 0, 0]))

    assert not (terminated or truncated)
    assert info["applied_action"] == [1, 0, 0]
    assert len(pressed) == 1 and len(released) == 2
    assert released[-1] - pressed[0] == pytest.approx(0.035)
    assert clock.now - released[-1] >= 0.80
    assert info["raw_obs"]["hero"]["x"] == -82


@pytest.mark.parametrize("room,timed", [("B_Combat02", True), ("A_Combat02", False)])
def test_island_walk_releases_before_a_late_observation(harness, monkeypatch, room, timed):
    """The guard segment covers a 0.1 s hold, not a slow decision after it."""
    bridge, controller, clock = harness
    obs = scene()
    obs["room"]["name"] = room
    bridge.publish(0, obs)
    env = HadesCombatEnv(bridge, controller)
    env.reset()
    env.approach_pulse = env.navigation_paused = True
    pressed, released = [], []

    def apply():
        pressed.append(clock.now)
        clock.after(0.65, lambda: bridge.publish(2, obs))

    release_all = controller.release_all

    def release():
        released.append(clock.now)
        release_all()

    controller.on_apply = apply
    monkeypatch.setattr(controller, "release_all", release)
    env.step(np.array([1, 0, 0]))
    assert len(pressed) == 1
    if timed:
        assert released[-1] - pressed[0] == pytest.approx(combat.island_walk_seconds(1.0))
    else:
        assert not released
    assert combat.timed_pulse_reach(combat.island_walk_seconds(1.0), 1.0) <= combat.COMBAT_GUARD_STEP


def test_policy_view_delivers_visible_magma_from_skipped_bridge_frames(tmp_path):
    import json

    from agent.bridge import LogTailBridge

    def observation(frame, depth=17, landing=None):
        obs = scene(name="B_Combat09", depth=depth)
        if landing is not None:
            obs["magmaLandings"] = [landing]
        return {"k": "obs", "f": frame, "t": frame * 0.05, "d": {"obs": obs, "info": {
            "magmaLandings": [{"x": -666, "y": -666}],
        }}}

    first = {"x": 220, "y": 300}
    latest = {"x": 240, "y": 300}
    path = tmp_path / "observations.jsonl"
    rows = [observation(1), observation(2), observation(3, landing=first),
            observation(4, depth=16, landing={"x": 0, "y": 0}),
            observation(5, landing=latest), observation(6)]
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    bridge = LogTailBridge(path)

    def snapshot(row):
        msg = BridgeMessage("obs", row["f"], row["d"], row["t"])
        return combat._Snapshot(msg.frame, msg.data["obs"], msg)

    view = combat._policy_view(snapshot(rows[4]), snapshot(rows[1]),
                               magma_observations=bridge.magma_observations)
    assert view["magmaLandings"] == [{**first, "age": 0.1}, latest]
    next_view = combat._policy_view(snapshot(rows[5]), snapshot(rows[4]),
                                    magma_observations=bridge.magma_observations)
    assert "magmaLandings" not in next_view

    reused = combat._policy_view(snapshot(rows[4]), snapshot(rows[4]))
    assert "magmaLandings" not in reused

    old_run = BridgeMessage("obs", 3, {"obs": rows[2]["d"]["obs"]}, -1)
    view = combat._policy_view(snapshot(rows[4]), snapshot(rows[1]), magma_observations=[old_run])
    assert view["magmaLandings"] == [latest]


@pytest.mark.parametrize("room, screens, expected", [
    ("B_Boss01", ["Dialog"], 0), ("C_MiniBoss01", ["Dialog"], 1),
    ("C_MiniBoss01", ["Dialog", "PauseScreen"], 0)])
def test_boss_presentation_with_a_required_unit_waits_for_confirmed_end(harness, room, screens, expected):
    bridge, controller, clock = harness
    waiting = {"encounterId": 4, "requiredEnemies": True}
    side = {"id": 2, "name": "HydraHeadSlammer" if room == "B_Boss01" else "Minotaur",
            "x": 200, "y": 200, "hpFrac": 0.2}
    bridge.publish(1, scene(name=room, enemies=[side]), waiting)
    clicks = []
    env = HadesCombatEnv(bridge, controller, config=CombatConfig(step_timeout=0.05),
                         advance_boss_dialogue=lambda: clicks.append(clock.now))
    env.reset()

    def apply():
        outro = scene(name=room, active=False, enemies=[side]) | {"hud": False}
        outro["screens"] = screens
        clock.after(0.01, lambda: bridge.publish(3, outro, waiting))
        clock.after(0.3, lambda: bridge.publish(4, scene(name=room, active=False), {
            "encounterId": 4, "requiredEnemies": False, "encounterEnding": {"id": 4, "outcome": "cleared"},
        }))

    controller.on_apply = apply
    _, _, terminated, truncated, info = env.step(np.array([1, 0, 0]))
    assert terminated and not truncated and info["outcome"] == "cleared"
    assert len(clicks) == expected


def test_hydra_presentation_cannot_clear_with_a_required_unit(harness, monkeypatch):
    monkeypatch.setattr(combat, "ENCOUNTER_END_GRACE_S", 0.1)
    bridge, controller, clock = harness
    waiting = {"encounterId": 4, "requiredEnemies": True}
    bridge.publish(1, scene(name="B_Boss01"), waiting)
    env = HadesCombatEnv(bridge, controller, config=CombatConfig(step_timeout=0.05))
    env.reset()
    controller.on_apply = lambda: clock.after(0.01, lambda: bridge.publish(
        3, scene(name="B_Boss01", active=False) | {"hud": False}, waiting))
    _, _, terminated, truncated, info = env.step(np.array([0, 0, 0]))
    assert not terminated and truncated and info["outcome"] == "timeout"
    assert 0.15 <= clock.now < 0.2


@pytest.mark.parametrize("same_pose", [True, False])
def test_bank_precheck_reuses_rest_only_at_an_unchanged_live_pose(harness, same_pose):
    bridge, controller, clock = harness

    def publish(frame, x):
        obs = scene(name="B_Combat07", enemies=[{"id": 1, "x": 425, "y": 50}])
        obs["hero"].update(x=x, y=12.5)
        bridge.publish(frame, obs)
        bridge.latest_obs.t = clock.time()

    publish(1, 10)
    env = HadesCombatEnv(bridge, controller, config=CombatConfig(game_speed=1.0))
    env.reset()
    rest = env._latest_snapshot()
    env._bank_release = (clock.now - 0.15, rest.message)
    env._bank_rest = rest
    x = 10 if same_pose else 35
    publish(5, x)
    clock.after(0.05, lambda: publish(6, x))
    result = env._await_bank_pose(rest)
    assert result.frame == (5 if same_pose else 6)


def bank_rest(harness, monkeypatch, frames, looks, *, first=100, rested=False):
    """The frame `_await_bank_pose` ends with. `frames` are (frame, seconds of receipt, x[, changes to obs]);
    the loop looks every 5 ms, or only at the times in `looks`. `rested`: he was at rest in the first frame."""
    bridge, controller, clock = harness
    kept = []
    monkeypatch.setattr(bridge, "recent_observations", lambda: tuple(kept[-64:]), raising=False)

    def publish(frame, received, x, changes=None):
        obs = scene(name="B_Combat07", enemies=[{"id": 1, "x": 425, "y": 50}])
        obs["hero"].update(x=x, y=12.5)
        bridge.publish(frame, {**obs, **(changes or {})})
        bridge.latest_obs.t = received
        kept.append(bridge.latest_obs)

    start = clock.time()
    publish(first, start - 0.02, 0)
    env = HadesCombatEnv(bridge, controller, config=CombatConfig(game_speed=1.0))
    env.reset()
    before = env._latest_snapshot()
    start = clock.time()
    env._bank_release = start, before.message
    env._bank_rest = before if rested else None
    due = list(frames)

    def look(predicate, deadline, **kwargs):
        times = looks or [k * 0.005 for k in range(1, 200)]
        for now in times:
            while due and due[0][1] <= now:
                frame, after, *rest = due.pop(0)
                publish(frame, start + after, *rest)
            clock.now = start + now
            snapshot = env._latest_snapshot()
            if predicate(snapshot):
                return snapshot
        return None

    monkeypatch.setattr(env, "_await_snapshot", look)
    result = env._await_bank_pose(before)
    return None if result is None else result.frame


STEADY = [(100 + k, 0.05 * k - 0.02, 0 if k < 2 else 10 if k < 3 else 20) for k in range(1, 16)]
BURST = [(100 + k, 0.14 + 0.001 * k, 0) for k in range(1, 6)]  # captured before the press took effect


@pytest.mark.parametrize("frames, looks, ends", [
    (STEADY, None, 104),  # 0.12 s after the key-up is 103; 104 has the same pose
    (STEADY, [0.05 + 0.11 * k for k in range(12)], 105),  # every second frame
    (STEADY, [0.05 + 0.16 * k for k in range(9)], 104),  # every third
    # A pause of the reader ends in a burst of old frames, which look like rest: wait anew.
    (BURST + [(106 + k, 0.19 + 0.05 * k, min(20, 10 * k + 10)) for k in range(12)], None, 109),
    (BURST + [(106 + k, 0.19 + 0.05 * k, min(20, 10 * k + 10)) for k in range(12)],
     [0.15 + 0.11 * k for k in range(12)], 109),
    # Out and back between two looks is no rest.
    ([(101, 0.03, 0), (102, 0.08, 0), (103, 0.13, 10), (104, 0.18, 30), (105, 0.23, 10), (106, 0.28, 10)],
     [0.14, 0.24, 0.29], 106),
])
def test_rest_is_judged_on_every_frame_also_those_the_loop_missed(harness, monkeypatch, frames, looks, ends):
    assert bank_rest(harness, monkeypatch, frames, looks) == ends


def test_a_certificate_of_rest_holds_only_if_he_stood_there_all_the_while(harness, monkeypatch):
    moved = [(101, 0.03, 30), (102, 0.08, 0), (103, 0.13, 0), (104, 0.18, 0)]
    assert bank_rest(harness, monkeypatch, moved, [0.09, 0.14, 0.19], rested=True) == 104


def test_a_certificate_of_rest_is_used_again_over_missed_frames(harness, monkeypatch):
    stood = [(101, 0.03, 0), (102, 0.08, 0), (103, 0.13, 0)]
    assert bank_rest(harness, monkeypatch, stood, [0.09, 0.14], rested=True) == 102


@pytest.mark.parametrize("looks", [None, [0.21, 0.26]])
def test_frame_numbers_that_start_again_among_the_missed_start_the_wait_again(harness, monkeypatch, looks):
    again = [(1, 0.05, 0), (2, 0.10, 0), (3, 0.15, 0), (4, 0.20, 0), (5, 0.25, 0)]
    assert bank_rest(harness, monkeypatch, again, looks, first=2) == 5


def test_another_room_among_the_missed_frames_is_no_rest(harness, monkeypatch):
    other = {"room": {"name": "B_Combat01", "depth": 99, "combat": True}}
    frames = [(101, 0.05, 0), (102, 0.10, 0), (103, 0.15, 0, other), (104, 0.20, 0), (105, 0.25, 0), (106, 0.30, 0),
              (107, 0.35, 0)]
    assert bank_rest(harness, monkeypatch, frames, [0.21, 0.26, 0.31, 0.36]) == 107


def test_a_bank_pulse_after_a_timed_walk_counts_the_settling_from_the_walk(harness, monkeypatch):
    from agent.macro import planner
    from test_asphodel_crossings import island_grid

    bridge, controller, clock = harness
    grid = island_grid()
    monkeypatch.setattr(planner, "load", lambda room: grid)

    def publish():
        frame = bridge.latest_obs.frame + 1 if bridge.latest_obs else 1
        obs = scene(name="B_Test", enemies=[{"id": 1, "x": 425, "y": 12.5}])
        obs["hero"].update(x=-150, y=12.5)
        obs["doors"] = [{"id": 10, "x": 425, "y": 12.5}]
        bridge.publish(frame, obs)
        bridge.latest_obs.t = clock.time()

    publish()
    env = HadesCombatEnv(bridge, controller, config=CombatConfig(game_speed=1.0))
    env.reset()
    pressed, released = [], []
    controller.on_apply = lambda: pressed.append(clock.now)

    def release():
        released.append(clock.now)
        for delay in (0.05, 0.10, 0.15, 0.20, 0.25, 0.30):
            clock.after(delay, publish)

    monkeypatch.setattr(controller, "release_all", release)
    env.approach_pulse = env.navigation_paused = True
    env.step(np.array([1, 0, 0]))
    assert len(pressed) == len(released) == 1
    env.short_bank_pulse = True
    env.step(np.array([1, 0, 0]))
    # No second release before the tap: the hero has been stopping since the first.
    assert len(pressed) == 2 and released[1] > pressed[1]
    assert combat.SETTLE_LATENCY <= pressed[1] - released[0] <= 0.25


def test_the_time_to_the_keys_is_read_before_a_pulse_holds_them():
    # Handoff 238: the watchdog asks for it after its own check and before the keys go down.
    from agent.input.watchdog import CombatInputWatchdog

    clock, order, events = [0.0], [], []

    class Keys:
        def apply(self, action):
            pass

    def pulse(action):
        order.append("keys")
        clock[0] += 0.05

    watchdog = CombatInputWatchdog(Keys(), lambda: None, lambda event, **fields: events.append(fields))
    message = BridgeMessage("obs", 1, {"obs": {}}, 0.0)
    watchdog.send(Action(movement="right"), message, pulse=pulse,
                  spent=lambda: (order.append("read"), (None, 0.12, clock[0], 0.1))[1])
    assert order == ["read", "keys"] and events[0]["spent"] == [None, 0.12, 0.0, 0.1]
