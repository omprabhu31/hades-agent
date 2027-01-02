import json
from types import SimpleNamespace

import pytest

from agent import runs
from agent.env import CombatConfig
from agent.input import Action, InputStopped
from scripts import compare_cycles, run_agent
from test_interruption_pause import SpeedBridge, rig  # noqa: F401


@pytest.mark.parametrize("arm", [None, "teacher", "learner"])
@pytest.mark.parametrize(
    "case, expected_outcome, expected_steps",
    [
        ("clear", "cleared", 1),
        ("cap", "step_limit", 2),
        ("input_lost", "input_lost", 1),
        ("death", "dead", 1),
        ("pause", "cleared", 2),
        ("pause_cap", "step_limit", 2),
        ("heuristic", None, 0),
        ("heuristic_retry_clear", None, 0),
        ("heuristic_retry_stop", None, 0),
        ("heuristic_retry_timeout", None, 0),
        ("heuristic_two_rooms", None, 0),
    ],
)
def test_step_limit_rescue(rig, monkeypatch, tmp_path, case, expected_outcome, expected_steps, arm):
    class Bridge(SpeedBridge):
        latest_obs = SimpleNamespace(frame=1, data={}, t=0.0)
        depth = 1
        combat = True
        dead = False

        def policy_obs(self):
            return {"room": {"name": f"A_Combat{self.depth:02}", "depth": self.depth, "combat": self.combat},
                    "hero": {"dead": self.dead},
                    "doors": [] if self.combat or self.dead else [{"lit": True}]}

    class Env:
        @property
        def metrics_message(self):
            return bridge.latest_obs

        def metrics_enemy_progress(self):
            return None

        def close(self):
            rig.controller.release_all()

        def reset(self, *, seed):
            seeds.append(seed)
            if case == "heuristic_retry_timeout" and seed == 2:
                assert seeds == [1, 2], "the reset timeout should exhaust this visit's retry"
                raise TimeoutError
            return None, {"raw_obs": bridge.policy_obs()}

        def step(self, action):
            assert callbacks[-1][1:] == ("step_limit", 4.0)
            assert bridge.depth == 1
            assert action == (0, 0, 0)
            rescue_steps.append(action)
            outcome = None
            if case in ("pause", "pause_cap") and len(rescue_steps) == 1:
                rig.controller.apply(Action("up"))
                rig.backend.cursor = (10, 10)
            elif case in ("clear", "pause"):
                outcome = "cleared"
                bridge.combat = False
            elif case == "input_lost":
                outcome = "input_lost"
            elif case == "death":
                outcome = "dead"
                bridge.dead = True
            return None, 100, outcome in ("cleared", "dead"), outcome == "input_lost", {
                "raw_obs": bridge.policy_obs(), "outcome": outcome, "input_error": "fake failure",
            }

    def take_door(**kwargs):
        bridge.depth += 1
        bridge.combat = True
        return {"reward": "Health"}

    def learned_episode(env, obs, info, after_step):
        if case == "heuristic_two_rooms":
            outcomes = ["step_limit", "cleared", "step_limit", "cleared"]
            assert bridge.depth == len(callbacks) // 2 + 1
            assert info["retry_room"] == bool(len(callbacks) % 2)
            outcome = outcomes[len(callbacks)]
        else:
            assert info["retry_room"] == bool(callbacks and bridge.depth == 1)
            outcome = "step_limit" if bridge.depth == 1 and not (
                case == "heuristic_retry_clear" and callbacks) else "cleared"
        if outcome == "cleared":
            bridge.combat = False
        return {"raw_obs": bridge.policy_obs(), "outcome": outcome}, 4.0, 2

    def on_end(record, recorder):
        # The callback can read the scored row before any rescue input.
        saved = json.loads((recorder.dir / "episodes.jsonl").read_text().splitlines()[-1])
        assert saved == record
        assert "rescue_outcome" not in record
        callbacks.append((record["episode"], record["outcome"], record["return"]))
        if case == "heuristic_retry_stop":
            rig.stop.touch()

    def on_rescue(record, _):
        assert callbacks[-1][0] == record["episode"]  # its scored part is in the archive already
        after_rescue.append((record["rescued"], record["rescue_outcome"]))

    seeds, callbacks, rescue_steps, after_rescue = [], [], [], []
    arms = {"arm_for_visit": lambda *_: arm, "on_rescue_end": on_rescue} if arm else {}
    bridge = Bridge()
    backend = rig.backend
    backend.retarget = lambda wid: None
    monkeypatch.setattr(run_agent, "Controller", lambda backend: rig.controller)
    monkeypatch.setattr(run_agent, "QuartzBackend", lambda wid: backend)
    monkeypatch.setattr(run_agent, "focus_game", lambda **kwargs: (1, backend.bounds))
    monkeypatch.setattr(run_agent, "HadesCombatEnv", lambda *args, **kwargs: Env())
    macros = []
    monkeypatch.setattr(run_agent, "Macro", lambda *args: macros.append(SimpleNamespace(
        new_visit=lambda: None, fishing_until=0.0, pause_shop_budget=lambda _: None, use_interactable=lambda *a, **kw: False, take_door=take_door)) or macros[-1])
    monkeypatch.setattr(run_agent.subprocess, "run", lambda *args, **kwargs: None)
    monkeypatch.setattr(runs, "RUNS", tmp_path)
    monkeypatch.setattr(runs, "GAME_RES", tmp_path / "game")
    monkeypatch.setattr(runs, "_git", lambda: {})
    monkeypatch.setattr(runs, "_hardware", lambda: {})
    recorder = runs.RunRecorder("rescue-test", {"speed": 1.0}, {}, 0, None, clips=False)
    continues = expected_outcome == "cleared"
    retries = case in ("cap", "pause_cap", "heuristic", "heuristic_retry_clear")
    rescued = expected_outcome is not None
    vars(rig.args).update(use_special=True, max_minutes=1, max_episodes=1 if case == "death" else 3 if retries else 2,
                          rooms=1 if case == "heuristic_retry_clear" else 10, seed=0)
    if case == "heuristic_two_rooms":
        vars(rig.args).update(rooms=2, max_episodes=4)
    policy = SimpleNamespace(reset=lambda: None, act=lambda obs: (0, 0, 0))
    rescue_fn = run_agent.policy_episode(policy) if rescued else None
    if case == "heuristic_retry_stop":
        with pytest.raises(InputStopped, match="Stop file"):
            run_agent._loop(rig.args, bridge, recorder, CombatConfig(max_steps=2), learned_episode, on_end, **arms)
        assert seeds == [1] and len(callbacks) == 1
        return
    status = run_agent._loop(rig.args, bridge, recorder, CombatConfig(max_steps=2),
                              learned_episode, on_end, rescue_fn=rescue_fn, **arms)
    rescues = (2 if retries else 1) if rescued else 0
    assert after_rescue == ([(True, expected_outcome)] * rescues if arm else [])
    assert status == (run_agent.INPUT_LOST if case == "input_lost" else 0)
    assert macros[-1].use_special is True  # boons are ranked for the run's own setting
    if case == "heuristic_retry_timeout":
        assert seeds == [1, 2] and callbacks == [(1, "step_limit", 4.0)]
        assert bridge.depth == 1 and bridge.combat
        return
    if case == "heuristic_two_rooms":
        assert seeds == [1, 2, 3, 4]
        assert callbacks == [(1, "step_limit", 4.0), (2, "cleared", 4.0),
                             (3, "step_limit", 4.0), (4, "cleared", 4.0)]
        return
    assert len(rescue_steps) == expected_steps * (2 if retries else 1)
    paused = case in ("pause", "pause_cap")
    assert seeds == ([1] + [1] * rescued + [1] * paused + [2] * (continues or retries)
                     + [2] * (retries and rescued))
    assert bridge.speeds == ([run_agent.PAUSE_SPEED, 1.0] if paused else [])
    expected_callbacks = [(1, "step_limit", 4.0)]
    if continues or retries:
        expected_callbacks.append((2, "cleared" if continues or case == "heuristic_retry_clear" else "step_limit", 4.0))
    assert callbacks == expected_callbacks

    episodes = [json.loads(line) for line in (recorder.dir / "episodes.jsonl").read_text().splitlines()]
    assert episodes == recorder.episodes
    first = episodes[0]
    assert first["outcome"] == "step_limit"
    assert first["return"] == 4.0
    assert first["steps"] == 2
    assert not first.get("interrupted")
    assert first.get("rescued", False) == rescued
    assert first.get("rescue_outcome") == expected_outcome
    summary = json.loads((recorder.dir / "summary.json").read_text())
    first_cycle = compare_cycles.summarise([{**first, "_speed": 1.0}])
    assert first_cycle["rescued"] == int(rescued)
    assert summary["rescued"] == int(rescued) * (2 if retries else 1)
    assert first_cycle["clear_rate"] == 0
    assert summary["clear_rate"] == (0.5 if continues or case == "heuristic_retry_clear" else 0)
    rescue_log = recorder.dir / "rescues.jsonl"
    if not rescued:
        assert not rescue_log.exists()
    else:
        event = json.loads(rescue_log.read_text().splitlines()[0])
        assert (event["event"], event["episode"], event["outcome"], event["steps"]) == (
            "rescue", 1, expected_outcome, expected_steps,
        )


class _FlagPolicy:
    """Leaves navigation flags raised on its last step."""
    approach_pulse = True
    reflex_movement = True
    guarded_spawn_wait = True
    wading = 3

    @staticmethod
    def spawn_wait_ranged_clear(position, move):
        return move == 1

    def reset(self):
        pass

    def act(self, obs):
        return [0, 0]


class _FlagEnv:
    def __init__(self, end_after):
        self.approach_pulse = False
        self.navigation_paused = False
        self.closed = 0
        self.steps = 0
        self.end_after = end_after
        self.seen = []

    def step(self, action):
        self.steps += 1
        self.seen.append((self.approach_pulse, self.navigation_paused, self.guarded_spawn_wait,
                          self.spawn_wait_ranged_clear, self.wading))
        done = self.end_after is not None and self.steps >= self.end_after
        return None, 0.0, done, False, {"raw_obs": {}, "outcome": "cleared" if done else None}

    def close(self):
        self.closed += 1


def test_policy_episode_clears_navigation_flags_after_the_episode():
    from scripts.run_agent import policy_episode

    env = _FlagEnv(end_after=2)
    policy_episode(_FlagPolicy())(env, None, {"raw_obs": {}}, lambda info: None)
    assert env.seen == [(True, True, True, _FlagPolicy.spawn_wait_ranged_clear, 3)] * 2
    assert (env.approach_pulse, env.navigation_paused, env.guarded_spawn_wait) == (False, False, False)
    assert env.spawn_wait_ranged_clear is None and env.wading == 0


def test_capped_policy_episode_releases_inputs_and_clears_flags():
    from scripts.run_agent import policy_episode

    env = _FlagEnv(end_after=None)
    info, _, steps = policy_episode(_FlagPolicy())(env, None, {"raw_obs": {}}, lambda info: None, max_steps=3)
    assert steps == 3 and info["outcome"] == "step_limit"
    assert env.closed == 1
    assert (env.approach_pulse, env.navigation_paused, env.guarded_spawn_wait) == (False, False, False)
    assert env.spawn_wait_ranged_clear is None and env.wading == 0
