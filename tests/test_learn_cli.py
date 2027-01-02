import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from agent import runs
from agent.env.observations import OBSERVATION_SIZE
from agent.learn import live
from agent.learn.network import ActorCritic, load_checkpoint, save_checkpoint
from scripts import eval_policy, run_agent, train_ppo


class FakeClip:
    """Stands in for the run's SegmentCapture."""
    joins = True  # whether joining a clip from its segments works

    def __init__(self, folder):
        self.folder, self.running = folder, False

    def start(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        self.running = True

    def alive(self):
        return self.running  # still recording

    def stop(self):
        self.running = False

    def segments(self):
        return [(0.0, self.folder / "seg.mp4")]


def fake_join(segments, out):
    if not FakeClip.joins:
        return False
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(b"fake recording")
    return True


@pytest.fixture
def macro_fakes(monkeypatch, tmp_path):
    events = []
    raw_obs = {"hero": {"hp": 40, "maxHp": 50}, "room": {"name": "RoomFake", "depth": 2, "combat": True}}

    class Bridge:
        path = tmp_path / "bridge.jsonl"

        def wake(self):
            pass

        def __init__(self):
            self.latest_obs = SimpleNamespace(frame=0, data={"info": {"heroHealth": 40}}, t=run_agent.time.time())

        def policy_obs(self):
            return raw_obs

        def command(self, command, **fields):
            events.append((command, fields["value"]))

    class Controller:
        def __init__(self, _backend):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            pass

        def apply(self, action):
            assert action.movement is None and not action.buttons

        def ensure_safe(self):
            pass

        check_stop = ensure_safe

        def release_all(self):
            pass

    class Env:
        def __init__(self, bridge, _controller, *, window_size, config, input_watchdog, check_observations, advance_boss_dialogue=None):
            self.bridge = bridge
            self.obs = np.zeros(OBSERVATION_SIZE, dtype=np.float32)

        @property
        def metrics_message(self):
            return self.bridge.latest_obs

        def metrics_enemy_progress(self):
            return None

        def reset(self, *, seed):
            self.steps = 0
            self.closed = False
            return self.obs, {"raw_obs": raw_obs}

        def step(self, action):
            assert not self.closed
            assert action.shape == (3,)
            self.steps += 1
            self.bridge.latest_obs.frame += 2
            done = self.steps == 3
            return self.obs, 1.0, done, False, {"raw_obs": raw_obs, "outcome": "cleared" if done else None}

        def close(self):
            self.closed = True

    monkeypatch.setattr(runs, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(runs, "GAME_RES", tmp_path / "game")
    FakeClip.joins = True
    monkeypatch.setattr(runs, "SegmentCapture", FakeClip)
    monkeypatch.setattr(runs, "join_segments", fake_join)
    monkeypatch.setattr(runs, "probe_video", lambda path, strict=False, min_seconds=0.0: path.is_file())
    monkeypatch.setattr(live, "running_game_pids", lambda: [42])
    monkeypatch.setattr(live, "require_training_slot", lambda slot: events.append(("slot", slot)))
    monkeypatch.setattr(live, "shutil", SimpleNamespace(copytree=lambda _src, dst: events.append(("backup", dst))))
    monkeypatch.setattr(run_agent, "LogTailBridge", Bridge)
    monkeypatch.setattr(run_agent, "running_game_pids", lambda: [42])
    monkeypatch.setattr(run_agent, "focus_game", lambda: (42, SimpleNamespace(width=1920, height=1080)))
    monkeypatch.setattr(run_agent, "QuartzBackend", lambda _wid: None)
    monkeypatch.setattr(run_agent, "Controller", Controller)
    monkeypatch.setattr(run_agent, "HadesCombatEnv", Env)
    # Only the per-visit reset is used on this path; anything else would fail.
    monkeypatch.setattr(run_agent, "Macro", lambda *_args: SimpleNamespace(new_visit=lambda: None))
    monkeypatch.setattr(run_agent, "subprocess", SimpleNamespace(run=lambda *_args, **_kwargs: None))
    checkpoint = tmp_path / "bc.pt"
    save_checkpoint(checkpoint, ActorCritic(), {"kind": "bc"})
    return checkpoint, events


def read_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_eval_runs_and_records_exact_episode_budget_with_fake_macro(tmp_path, macro_fakes):
    checkpoint, events = macro_fakes
    assert eval_policy.main([str(checkpoint), "--episodes", "2", "--device", "cpu"]) == 0
    run, = (tmp_path / "runs").iterdir()
    meta = json.loads((run / "meta.json").read_text())
    assert meta["args"]["checkpoint"] == str(checkpoint)
    assert meta["args"]["speed"] == 1.0
    assert meta["args"]["slot"] == 2
    assert events[0] == events[2] == ("slot", 2)
    assert events[1][0] == "backup"
    records = read_rows(run / "episodes.jsonl")
    assert [record["episode"] for record in records] == [1, 2]
    assert all(record["return"] == 3 and record["game_seconds"] == 0.3 for record in records)
    assert all((run / record["clip"]).is_file() for record in records)  # written once the visit's clip stops


def test_ppo_cli_updates_records_and_checkpoints_through_fake_macro(tmp_path, macro_fakes):
    checkpoint, events = macro_fakes
    assert train_ppo.main([str(checkpoint), "--episodes", "2", "--device", "cpu", "--speed", "3",
                           "--checkpoint-every", "2", "--epochs", "1",
                           "--revive-penalty", "0.75", "--last-revive-penalty", "0.25"]) == 0
    run, = (tmp_path / "runs").iterdir()
    meta = json.loads((run / "meta.json").read_text())
    assert meta["args"]["checkpoint"] == str(checkpoint)
    assert meta["configs"]["combat"]["game_speed"] == 3.0
    assert meta["configs"]["combat"]["reward"]["revive_penalty"] == 0.75
    assert meta["configs"]["combat"]["reward"]["last_revive_penalty"] == 0.25
    assert meta["configs"]["ppo"]["epochs"] == 1
    assert events[-1] == ("speed", 1.0)
    records = read_rows(run / "episodes.jsonl")
    training = read_rows(run / "train.jsonl")
    assert [row["update"] for row in training] == [1, 2]
    assert [row["episode"] for row in training] == [row["episode"] for row in records]
    assert all((run / row["clip"]).is_file() for row in records)
    saved = run / "checkpoints"
    assert {path.name for path in saved.iterdir()} == {"update_000002.pt", "final.pt"}
    _, metadata = load_checkpoint(saved / "final.pt")
    assert metadata["update"] == 2
    assert metadata["warm_start"]["checkpoint"] == str(checkpoint)


def test_live_ppo_writes_no_final_checkpoint_if_the_last_clip_breaks_while_finishing(tmp_path, macro_fakes,
                                                                                     monkeypatch):
    # Review (Codex): ffmpeg alive at the episode check, then failing when the
    # last room clip was finished, still published final.pt.
    checkpoint, events = macro_fakes
    monkeypatch.setattr(FakeClip, "joins", False)  # alive until stopped, then the clip cannot be made
    status = train_ppo.main([str(checkpoint), "--episodes", "1", "--device", "cpu", "--speed", "3", "--epochs", "1"])
    assert status == run_agent.CLIP_FAILED
    run, = (tmp_path / "runs").iterdir()
    assert not (run / "checkpoints" / "final.pt").exists()
    assert events[-1] == ("speed", 1.0)


def test_live_ppo_stops_if_the_episode_clip_is_missing(tmp_path, macro_fakes, monkeypatch):
    checkpoint, events = macro_fakes
    monkeypatch.setattr(FakeClip, "alive", lambda _self: False)  # ffmpeg died
    # Review (Codex): the missing clip ends the run with CLIP_FAILED, not an
    # exception, so the cleanup and checkpoint withdrawal run.
    assert train_ppo.main([str(checkpoint), "--episodes", "1", "--device", "cpu", "--speed", "3"]) == run_agent.CLIP_FAILED
    run, = (tmp_path / "runs").iterdir()
    assert (run / "episodes.jsonl").is_file()
    assert not (run / "train.jsonl").exists()
    assert events[-1] == ("speed", 1.0)


@pytest.mark.parametrize("speed,qualifies", [(1.0, True), (3.0, False)])
def test_entering_styx_hub_is_logged_before_the_room_budget_stops(tmp_path, macro_fakes, monkeypatch,
                                                             speed, qualifies):
    scene = {"room": {"name": "C_PostBoss01", "depth": 36}, "doors": [{"lit": True}]}
    monkeypatch.setattr(run_agent.LogTailBridge, "policy_obs", lambda _self: scene)
    # The bridge's speed counts, whatever the command line asked for.
    init = run_agent.LogTailBridge.__init__

    def with_speed(self):
        init(self)
        self.latest_obs.data["speed"] = speed

    monkeypatch.setattr(run_agent.LogTailBridge, "__init__", with_speed)
    macro = Mock()
    macro.use_interactable.return_value = False

    def enter_styx(budget=None, before_press=None):
        if before_press is not None:
            before_press()
        scene.update(room={"name": "D_Hub", "depth": 37}, doors=[{"lit": True}])
        return {"reward": "BiomeExit"}

    macro.take_door.side_effect = enter_styx
    monkeypatch.setattr(run_agent, "Macro", lambda *_args: macro)
    monkeypatch.setattr(run_agent, "time", SimpleNamespace(monotonic=lambda: 0, time=lambda: 0,
                                                         sleep=lambda _seconds: None))
    assert run_agent.main(["--rooms", "1", "--speed", str(4.0 - speed), "--no-clips"]) == 0
    run, = (tmp_path / "runs").iterdir()
    milestone, = read_rows(run / "milestones.jsonl")
    assert milestone["event"] == "styx_hub_reached" and milestone["room"] == "D_Hub"
    assert milestone["depth"] == 37 and milestone["speed"] == speed
    assert milestone["counts_as_milestone"] is qualifies
    macro.take_door.assert_called_once()
    assert not (run / "episodes.jsonl").exists()


def test_live_ppo_withdraws_periodic_checkpoints_from_an_episode_on_a_broken_clip(tmp_path, macro_fakes,
                                                                                 monkeypatch):
    # Review (Grok): update_N.pt was saved before the episode's room clip was
    # checked, and stayed when the clip turned out broken.
    checkpoint, events = macro_fakes
    monkeypatch.setattr(FakeClip, "joins", False)
    status = train_ppo.main([str(checkpoint), "--episodes", "2", "--device", "cpu", "--speed", "3",
                             "--checkpoint-every", "1", "--epochs", "1"])
    assert status == run_agent.CLIP_FAILED
    run, = (tmp_path / "runs").iterdir()
    assert not list((run / "checkpoints").glob("*.pt"))


def test_live_ppo_returns_clip_failed_and_withdraws_checkpoints_when_a_clip_breaks_mid_run(tmp_path, macro_fakes,
                                                                                         monkeypatch):
    # Review (Grok): a room clip found broken on a later poll raised out of
    # main, so the CLIP_FAILED status, and with it the checkpoint withdrawal,
    # never happened.
    checkpoint, events = macro_fakes
    real_poll = runs.RunRecorder.poll

    def poll(self):
        if self.episodes and not self.clip_failures:
            clip = self.episodes[0]["clip"]
            self.verified[clip] = False
            self.clip_failures.append(clip)
            raise runs.ClipError(f"Room clip {clip} is broken")
        return real_poll(self)

    monkeypatch.setattr(runs.RunRecorder, "poll", poll)
    status = train_ppo.main([str(checkpoint), "--episodes", "3", "--device", "cpu", "--speed", "3",
                             "--checkpoint-every", "1", "--epochs", "1"])
    assert status == run_agent.CLIP_FAILED
    run, = (tmp_path / "runs").iterdir()
    assert not list((run / "checkpoints").glob("*.pt"))
    assert events[-1] == ("speed", 1.0)


def test_refocus_retargets_the_backend_and_updates_aim_sizes(monkeypatch):
    from agent.input import Bounds

    calls = []

    class Backend:
        def retarget(self, wid):
            calls.append(("retarget", wid))

    class Env:
        window_size = (1920, 1080)

    class Macro:
        bounds = Bounds(0, 0, 1920, 1080)

    def focus(force=False):
        calls.append(("focus", force))
        return 77, Bounds(10, 20, 1280, 720)

    monkeypatch.setattr(run_agent, "focus_game", focus)
    env, macro = Env(), Macro()
    target = run_agent._refocus(Backend(), env, macro)
    assert calls == [("focus", True), ("retarget", 77)]
    assert env.window_size == (1280, 720) and macro.bounds == Bounds(10, 20, 1280, 720)
    assert target == {"window": 77, "bounds": [10, 20, 1280, 720]}


def test_residual_cli_records_arm_and_resumes_frozen_evaluation(tmp_path, macro_fakes):
    from agent.learn.residual_ppo import load_checkpoint as load_residual
    from scripts import train_residual

    _, events = macro_fakes
    args = ["--max-episodes", "2", "--seed", "1", "--save-slot", "3"]
    assert train_residual.main(args) == 0
    run, = (tmp_path / "runs").iterdir()
    records = read_rows(run / "episodes.jsonl")
    assert [row["arm"] for row in records] == ["learner", "learner"]
    assert not any(row["rescue_finished"] for row in records)
    assert [row["return"] for row in records] == [1.994, 1.994]
    assert all((run / row["clip"]).is_file() for row in records)
    decisions = read_rows(run / "decisions.jsonl")
    assert len(decisions) == 6
    assert all(row["arm"] == "learner" and row["mask_size"] == 1 for row in decisions)
    checkpoint = run / "checkpoints" / "final.pt"
    assert load_residual(checkpoint).updates == 0
    assert events[:3:2] == [("slot", 3), ("slot", 3)]
    assert train_residual.main(["--resume", str(checkpoint), "--evaluate", *args]) == 0
    evaluation, = set((tmp_path / "runs").iterdir()) - {run}
    # Both fights are one visit, and seed 1 draws the learner for it.
    assert all(row["arm"] == "learner" for row in read_rows(evaluation / "episodes.jsonl"))
    assert not (evaluation / "checkpoints").exists()


def test_collect_writes_one_room_for_retries_and_loads_its_decisions(tmp_path, macro_fakes):
    from agent.learn.residual_data import load_rollouts
    from scripts import train_residual

    with pytest.raises(SystemExit):
        train_residual.main(["--collect"])
    assert train_residual.main(["--collect", "--max-episodes", "2", "--seed", "1"]) == 0
    run, = (tmp_path / "runs").iterdir()
    meta = json.loads((run / "meta.json").read_text())
    assert meta["configs"]["residual_collection"]["mode"] == "collect"
    archive, = (run / "rollouts").glob("*.npz")
    with np.load(archive) as data:
        assert data["features"].dtype == np.float16 and len(data["features"]) == 6
        assert data["proposed"].shape == data["applied"].shape == (6, 3)
        assert data["headings"].shape == (6, 6)
        assert data["keep"].item() == .6
        assert data["retry"].item() == 1
    rooms = load_rollouts([archive])
    assert [len(room) for room in rooms] == [3, 3]
    assert not (run / "checkpoints").exists()


def test_collection_journal_failure_keeps_archive_and_uses_teacher(tmp_path, macro_fakes, monkeypatch):
    from agent.learn.residual_live import ResidualRun
    from scripts import train_residual

    def broken(*_):
        raise OSError("test journal failure")

    monkeypatch.setattr(ResidualRun, "_write_decisions", broken)
    assert train_residual.main(["--collect", "--max-episodes", "2", "--seed", "1"]) == 0
    run, = (tmp_path / "runs").iterdir()
    records = read_rows(run / "episodes.jsonl")
    assert [row["arm"] for row in records] == ["learner", "fallback"]
    archive, = (run / "rollouts").glob("*.npz")
    with np.load(archive) as data:
        # The teacher's fight after the fault belongs to the same visit.
        assert data["environment"].tolist() == [False] * 3 + [True] * 3 and not data["usable"].item()
        assert data["arm"].item() == "fallback" and data["assigned_arm"].item() == "learner"
    assert [row["kind"] for row in read_rows(run / "train.jsonl")] == ["residual_failed"]


def test_collection_stop_mid_room_saves_sent_decision(tmp_path, macro_fakes, monkeypatch):
    from agent.input.controller import InputStopped
    from scripts import train_residual

    original = train_residual.runner.HadesCombatEnv.step

    def step(env, action):
        result = original(env, action)

        def stop(*_):
            raise InputStopped("test STOP")

        monkeypatch.setattr(train_residual.runner.Controller, "ensure_safe", stop)
        return result

    monkeypatch.setattr(train_residual.runner.HadesCombatEnv, "step", step)
    train_residual.main(["--collect", "--max-episodes", "2", "--seed", "1"])
    run, = (tmp_path / "runs").iterdir()
    archive, = (run / "rollouts").glob("*.npz")
    with np.load(archive) as data:
        assert len(data["features"]) == 1 and not data["usable"].item()
        assert data["outcome"].item() == "stopped"


def test_collection_retains_data_when_clip_join_fails(tmp_path, macro_fakes, monkeypatch):
    from scripts import train_residual

    monkeypatch.setattr(FakeClip, "joins", False)
    assert train_residual.main(["--collect", "--max-episodes", "2", "--seed", "1"]) == 0
    run, = (tmp_path / "runs").iterdir()
    assert len(read_rows(run / "episodes.jsonl")) == 2
    archive, = (run / "rollouts").glob("*.npz")
    with np.load(archive) as data:
        assert len(data["features"]) == 6 and data["usable"].item()
    assert "clip_unavailable" in (run / "train.jsonl").read_text()
