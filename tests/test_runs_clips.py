"""Room-visit clips: one per visit, and each episode names the clip it is on."""
import agent.runs as runs


import json

import pytest

from agent.learn.records import require_episode_clip


class FakeClip:
    started: list = []
    events: list = []
    good = True  # what verify() reports once stopped

    def __init__(self, path):
        self.path, self.running = path, False

    def start(self):
        self.running = True
        FakeClip.started.append(self)
        FakeClip.events.append(("start", self.path.name))

    def alive(self):
        return self.running

    def stop(self):
        self.running = False
        FakeClip.events.append(("stop", self.path.name))

    def verify(self, strict=False):
        return FakeClip.good


def _recorder(tmp_path, monkeypatch, clips=True):
    FakeClip.started, FakeClip.events, FakeClip.good = [], [], True
    monkeypatch.setattr(runs, "RUNS", tmp_path)
    monkeypatch.setattr(runs, "ClipRecorder", FakeClip)
    return runs.RunRecorder("t", args={}, configs={}, seed=0, bridge_log=None, clips=clips)


def test_a_visit_clip_covers_the_episode_and_runs_on_after_combat(tmp_path, monkeypatch):
    rec = _recorder(tmp_path, monkeypatch)
    rec.start_visit("A_Combat03")
    rec.start_episode(1)
    record = {"episode": 1}
    rec.end_episode(record)
    visit = FakeClip.started[0]
    assert len(FakeClip.started) == 1, "no separate combat clip"
    assert visit.running, "the clip goes on through the reward and the door"
    assert record["clip"] == "clips/room_0001.mp4"
    rec.start_visit("A_Combat05")  # a room not reached by a door the runner took: a new clip
    assert not visit.running and FakeClip.started[1].running
    assert FakeClip.started[1].path.name == "room_0002.mp4"
    rec.close()
    assert not FakeClip.started[1].running


def test_without_a_visit_clip_an_episode_records_its_own(tmp_path, monkeypatch):
    rec = _recorder(tmp_path, monkeypatch)
    rec.start_episode(3)
    record = {}
    rec.end_episode(record)
    assert record["clip"] == "clips/ep_0003.mp4" and not FakeClip.started[0].running


def test_no_clips_means_no_recording(tmp_path, monkeypatch):
    rec = _recorder(tmp_path, monkeypatch, clips=False)
    rec.start_visit("A_Combat03")
    rec.start_episode(1)
    record = {}
    rec.end_episode(record)
    assert FakeClip.started == [] and "clip" not in record


def test_a_combat_reset_timeout_stops_only_the_episode_clip(tmp_path, monkeypatch):
    # Review (Codex): the timeout called close(), which ended the room's clip,
    # and the same visit never started another.
    rec = _recorder(tmp_path, monkeypatch)
    rec.start_visit("A_Combat03")
    rec.start_episode(1)
    rec.abort_episode()
    assert FakeClip.started[0].running


def test_the_last_room_clip_is_finished_and_checked_before_the_next_starts(tmp_path, monkeypatch):
    # Two screen captures cannot overlap on this Mac (measured 2026-11-28).
    rec = _recorder(tmp_path, monkeypatch)
    rec.start_visit("A_Combat03")
    rec.start_visit("A_Combat05")
    assert FakeClip.events == [("start", "room_0001.mp4"), ("stop", "room_0001.mp4"),
                               ("start", "room_0002.mp4")]
    rows = [json.loads(line) for line in (rec.dir / "clips.jsonl").read_text().splitlines()]
    assert rows[0]["clip"] == "clips/room_0001.mp4" and rows[0]["ok"] and not rows[0]["partial"]


def test_a_run_that_stops_mid_visit_marks_the_last_clip_partial(tmp_path, monkeypatch):
    rec = _recorder(tmp_path, monkeypatch)
    rec.start_visit("A_Combat03")
    rec.close()
    row = json.loads((rec.dir / "clips.jsonl").read_text())
    assert row["partial"] and not FakeClip.started[0].running


def test_an_episode_on_a_room_clip_whose_ffmpeg_died_is_refused(tmp_path, monkeypatch):
    # Review (Codex): a partial mp4 left by a dead ffmpeg was accepted.
    rec = _recorder(tmp_path, monkeypatch)
    rec.start_visit("A_Combat03")
    rec.start_episode(1)
    record = {"episode": 1}
    rec.end_episode(record)
    FakeClip.started[0].running = False  # ffmpeg died
    (rec.dir / record["clip"]).parent.mkdir(parents=True, exist_ok=True)
    (rec.dir / record["clip"]).write_bytes(b"partial")
    with pytest.raises(RuntimeError, match="no recorded clip"):
        require_episode_clip(record, rec)


def test_a_room_clip_found_broken_at_the_end_of_the_visit_stops_a_clip_requiring_run(tmp_path, monkeypatch):
    # Review (Codex): a clip that failed after the episode check still let
    # evaluation succeed.
    rec = _recorder(tmp_path, monkeypatch)
    rec.start_visit("A_Combat03")
    rec.start_episode(1)
    record = {"episode": 1}
    rec.end_episode(record)
    require_episode_clip(record, rec)  # still recording: accepted for now
    FakeClip.good = False
    with pytest.raises(RuntimeError, match="is broken"):
        rec.start_visit("A_Combat05")
    assert rec.clip_failures == ["clips/room_0001.mp4"]
    assert FakeClip.started[-1].running, "the next room is still recorded, so the stop is clean"


def test_a_broken_room_clip_does_not_stop_a_run_that_does_not_require_clips(tmp_path, monkeypatch):
    rec = _recorder(tmp_path, monkeypatch)
    rec.start_visit("A_Combat03")
    FakeClip.good = False
    rec.start_visit("A_Combat05")
    rec.end_visit()
    rec.close()
    assert rec.clip_failures == ["clips/room_0001.mp4", "clips/room_0002.mp4"]


def test_a_combat_only_clip_counts_only_once_it_checks_out(tmp_path, monkeypatch):
    rec = _recorder(tmp_path, monkeypatch)
    rec.start_episode(2)
    FakeClip.good = False
    record = {"episode": 2}
    rec.end_episode(record)
    with pytest.raises(RuntimeError, match="no recorded clip"):
        require_episode_clip(record, rec)


def test_a_door_cuts_the_clip_so_the_next_room_entry_is_on_its_own_clip(tmp_path, monkeypatch):
    # Review (Codex): started on the first frame of the next room, its entry
    # fell between two clips. The cut comes when the door is used.
    rec = _recorder(tmp_path, monkeypatch)
    rec.start_visit("A_Combat03")
    rec.cut_clip()  # door used: the transition is on the next clip
    assert FakeClip.events == [("start", "room_0001.mp4"), ("stop", "room_0001.mp4"), ("start", "room_0002.mp4")]
    rec.start_visit("A_Combat05")  # arrival: the running clip is named, not restarted
    assert len(FakeClip.started) == 2 and FakeClip.started[1].running
    rec.start_visit("A_Combat07")
    rows = [json.loads(line) for line in (rec.dir / "clips.jsonl").read_text().splitlines()]
    assert [(r["clip"], r["room"]) for r in rows] == [("clips/room_0001.mp4", "A_Combat03"),
                                                      ("clips/room_0002.mp4", "A_Combat05")]


def test_an_interrupted_stop_leaves_the_clip_to_close(tmp_path, monkeypatch):
    # Review (Codex): the handover dropped the running capture before it was
    # stopped, so an interrupt there left ffmpeg running.
    rec = _recorder(tmp_path, monkeypatch)
    rec.start_visit("A_Combat03")
    clip = FakeClip.started[0]
    calls = []

    def stop_once():
        calls.append(1)
        if len(calls) == 1:
            raise KeyboardInterrupt
        clip.running = False

    clip.stop = stop_once
    with pytest.raises(KeyboardInterrupt):
        rec.cut_clip()
    rec.close()
    assert not clip.running and len(calls) == 2


def test_broken_episode_clips_lists_the_clips_episodes_name(tmp_path, monkeypatch):
    rec = _recorder(tmp_path, monkeypatch)
    rec.start_visit("A_Combat03")
    rec.start_episode(1)
    rec.end_episode({"episode": 1})
    FakeClip.good = False
    rec.close()  # the last clip breaks while finishing
    assert rec.broken_episode_clips() == ["clips/room_0001.mp4"]


def test_verify_fails_on_a_probe_error_or_timeout(tmp_path, monkeypatch):
    import subprocess
    clip = runs.ClipRecorder(tmp_path / "c.mp4")
    clip.path.write_bytes(b"x")
    clip.returncode = 0
    monkeypatch.setattr(runs.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "bad"))
    assert not clip.verify()

    def timeout(*a, **k):
        raise subprocess.TimeoutExpired("ffprobe", 20)

    monkeypatch.setattr(runs.subprocess, "run", timeout)
    assert not clip.verify()

    def missing(*a, **k):
        raise FileNotFoundError("ffprobe")

    monkeypatch.setattr(runs.subprocess, "run", missing)
    assert clip.verify() and not clip.verify(strict=True)
    monkeypatch.setattr(runs.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, "video\n", ""))
    assert clip.verify(strict=True)
    clip.returncode = 255
    assert not clip.verify()
