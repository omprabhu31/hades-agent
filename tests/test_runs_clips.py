"""Room-visit clips: one capture for the run, cut at confirmed room boundaries."""
import json
import subprocess

import pytest

import agent.runs as runs
from agent.learn.records import require_episode_clip


class FakeCapture:
    """Segments every SEGMENT_S of the fake clock from the start; the newest
    one is still being written."""
    made: list = []

    def __init__(self, folder):
        self.folder, self.running, self.t0 = folder, False, None
        FakeCapture.made.append(self)

    def start(self):
        self.running, self.t0 = True, CLOCK[0]

    def alive(self):
        return self.running

    def stop(self):
        self.running = False

    def segments(self):
        if self.t0 is None:
            return []
        n = int((CLOCK[0] - self.t0) // runs.SEGMENT_S) + 1
        return [(self.t0 + i * runs.SEGMENT_S, self.folder / f"seg{i:03d}.mp4") for i in range(n)]


CLOCK = [1000.0]
JOINED: list = []


def _recorder(tmp_path, monkeypatch, clips=True, good=True):
    FakeCapture.made, JOINED[:] = [], []
    CLOCK[0] = 1000.0
    monkeypatch.setattr(runs, "RUNS", tmp_path)
    monkeypatch.setattr(runs, "SegmentCapture", FakeCapture)
    monkeypatch.setattr(runs.time, "time", lambda: CLOCK[0])

    def join(segments, out):
        JOINED.append((out.name, [p.name for p in segments]))
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"video")
        return True

    monkeypatch.setattr(runs, "join_segments", join)
    monkeypatch.setattr(runs, "probe_video", lambda path, strict=False, min_seconds=0.0: good)
    return runs.RunRecorder("t", args={}, configs={}, seed=0, bridge_log=None, clips=clips)


def _rows(rec):
    return [json.loads(line) for line in (rec.dir / "clips.jsonl").read_text().splitlines()]


def test_one_capture_runs_across_visits_and_doors(tmp_path, monkeypatch):
    rec = _recorder(tmp_path, monkeypatch)
    rec.start_capture()
    rec.start_visit("A_Combat03")
    CLOCK[0] += 30
    rec.cut_clip()
    CLOCK[0] += 3  # the transition
    rec.start_visit("A_Combat05")
    CLOCK[0] += 30
    rec.close()
    assert len(FakeCapture.made) == 1, "never a second capture"
    rows = _rows(rec)
    assert [(r["clip"], r["room"], r["start"], r["end"]) for r in rows] == [
        ("clips/room_0001.mp4", "A_Combat03", 1000.0, 1030.0),
        ("clips/room_0002.mp4", "A_Combat05", 1030.0, 1063.0)]  # the transition belongs to the room entered
    assert rows[1]["partial"] and not rows[0]["partial"]


def test_a_missed_door_press_does_not_split_the_visit(tmp_path, monkeypatch):
    # Review (Codex): take_door returned a door though the press did not take;
    # the split came at that press and the real exit went to an unnamed clip.
    rec = _recorder(tmp_path, monkeypatch)
    rec.start_capture()
    rec.start_visit("A_Combat03")
    CLOCK[0] += 20
    rec.cut_clip()  # missed
    CLOCK[0] += 10
    rec.cut_clip()  # taken
    CLOCK[0] += 2
    rec.start_visit("A_Combat05")
    CLOCK[0] += 10
    rec.close()
    assert [(r["room"], r["start"], r["end"]) for r in _rows(rec)][0] == ("A_Combat03", 1000.0, 1030.0)


def test_a_clip_is_joined_only_once_its_last_segment_has_closed(tmp_path, monkeypatch):
    rec = _recorder(tmp_path, monkeypatch)
    rec.start_capture()
    rec.start_visit("A_Combat03")
    CLOCK[0] += 10
    rec.start_visit("A_Combat05")  # visit 1 ends at 1010, inside the segment being written
    assert JOINED == []
    CLOCK[0] += 2 * runs.SEGMENT_S + 0.5
    rec.poll()
    rec.wait_joins()
    name, segments = JOINED[0]
    assert name == "room_0001.mp4"
    # Segments overlapping [start - SEGMENT_S, end + SEGMENT_S]: 998..1012.
    assert segments == [f"seg{i:03d}.mp4" for i in range(0, 7)]


def test_an_episode_names_its_visit_clip_and_is_accepted_while_recording(tmp_path, monkeypatch):
    rec = _recorder(tmp_path, monkeypatch)
    rec.start_capture()
    rec.start_visit("A_Combat03")
    rec.start_episode(1)
    record = {"episode": 1}
    rec.end_episode(record)
    assert record["clip"] == "clips/room_0001.mp4"
    require_episode_clip(record, rec)
    FakeCapture.made[0].running = False  # ffmpeg died
    with pytest.raises(RuntimeError, match="no recorded clip"):
        require_episode_clip(record, rec)


def test_a_dead_capture_is_restarted_and_its_visits_marked_broken(tmp_path, monkeypatch):
    rec = _recorder(tmp_path, monkeypatch)
    rec.start_capture()
    rec.start_visit("A_Combat03")
    FakeCapture.made[0].running = False
    CLOCK[0] += 5
    rec.poll()
    assert len(FakeCapture.made) == 2 and FakeCapture.made[1].running
    rec.start_visit("A_Combat05")
    CLOCK[0] += 10
    rec.close()
    rows = _rows(rec)
    assert rows[0]["gap"] and not rows[0]["ok"] and rows[1]["ok"]


def test_a_broken_clip_stops_a_clip_requiring_run_at_the_next_poll(tmp_path, monkeypatch):
    rec = _recorder(tmp_path, monkeypatch, good=False)
    rec.require_clips = True
    rec.start_capture()
    rec.start_visit("A_Combat03")
    CLOCK[0] += 10
    rec.start_visit("A_Combat05")
    CLOCK[0] += 3 * runs.SEGMENT_S
    # The worker may finish before the first poll returns: either poll may
    # report it (review: the assertion was racy).
    with pytest.raises(runs.ClipError, match="is broken"):
        rec.poll()  # hands the clip to the join worker
        rec.wait_joins()
        rec.poll()


def test_a_last_clip_broken_while_finishing_is_reported_not_raised(tmp_path, monkeypatch):
    # Review (Codex): with --episodes 1 ffmpeg was alive at the episode check
    # and the clip failed when finished; the run still succeeded.
    rec = _recorder(tmp_path, monkeypatch, good=False)
    rec.require_clips = True
    rec.start_capture()
    rec.start_visit("A_Combat03")
    rec.start_episode(1)
    rec.end_episode({"episode": 1})
    rec.close()  # never raises
    assert rec.broken_episode_clips() == ["clips/room_0001.mp4"]


def test_a_broken_room_clip_without_an_episode_still_counts_when_clips_are_required(tmp_path, monkeypatch):
    # Review (Codex): a broken final clip of the Styx hub (no combat episode)
    # escaped the check.
    rec = _recorder(tmp_path, monkeypatch, good=False)
    rec.require_clips = True
    rec.start_capture()
    rec.start_visit("D_Hub")
    rec.close()
    assert rec.broken_episode_clips() == ["clips/room_0001.mp4"]


def test_a_broken_room_clip_does_not_stop_a_run_that_does_not_require_clips(tmp_path, monkeypatch):
    rec = _recorder(tmp_path, monkeypatch, good=False)
    rec.start_capture()
    rec.start_visit("A_Combat03")
    CLOCK[0] += 10
    rec.start_visit("A_Combat05")
    CLOCK[0] += 3 * runs.SEGMENT_S
    rec.poll()
    rec.close()
    assert rec.broken_episode_clips() == [] and len(rec.clip_failures) == 2


def test_the_house_ends_the_visit_and_old_segments_are_deleted(tmp_path, monkeypatch):
    rec = _recorder(tmp_path, monkeypatch)
    deleted = []
    monkeypatch.setattr(runs.Path, "unlink", lambda self, missing_ok=False: deleted.append(self.name))
    rec.start_capture()
    rec.start_visit("A_Combat03")
    CLOCK[0] += 10
    rec.end_visit()  # died: the House
    CLOCK[0] += 60
    rec.poll()
    rec.wait_joins()
    rec.poll()  # prunes once the join is done
    assert _rows(rec)[0]["end"] == 1010.0
    newest = FakeCapture.made[0].segments()[-1][1].name
    assert "seg000.mp4" in deleted and newest not in deleted  # never the one being written


def test_a_ctrl_c_during_the_final_stop_still_stops_the_capture(tmp_path, monkeypatch):
    # Review (Codex): an interrupt on the first stop attempt left the capture.
    rec = _recorder(tmp_path, monkeypatch)
    rec.start_capture()
    rec.start_visit("A_Combat03")
    capture = FakeCapture.made[0]
    calls = []

    def stop():
        calls.append(1)
        if len(calls) == 1:
            raise KeyboardInterrupt
        capture.running = False

    capture.stop = stop
    with pytest.raises(KeyboardInterrupt):
        rec.close()
    assert not capture.running and len(calls) == 2


def test_no_clips_means_no_recording(tmp_path, monkeypatch):
    rec = _recorder(tmp_path, monkeypatch, clips=False)
    rec.start_capture()
    rec.start_visit("A_Combat03")
    rec.start_episode(1)
    record = {}
    rec.end_episode(record)
    rec.close()
    assert FakeCapture.made == [] and "clip" not in record


def test_probe_video_fails_on_a_probe_error_or_timeout(tmp_path, monkeypatch):
    path = tmp_path / "c.mp4"
    path.write_bytes(b"x")
    monkeypatch.setattr(runs.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "bad"))
    assert not runs.probe_video(path)

    def timeout(*a, **k):
        raise subprocess.TimeoutExpired("ffprobe", 20)

    monkeypatch.setattr(runs.subprocess, "run", timeout)
    assert not runs.probe_video(path)

    def missing(*a, **k):
        raise FileNotFoundError("ffprobe")

    monkeypatch.setattr(runs.subprocess, "run", missing)
    assert runs.probe_video(path) and not runs.probe_video(path, strict=True)
    good = "codec_type=video\nduration=6.000000\n"
    monkeypatch.setattr(runs.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, good, ""))
    assert runs.probe_video(path, strict=True)
    assert runs.probe_video(path, min_seconds=5.5) and not runs.probe_video(path, min_seconds=6.5)  # too short
    monkeypatch.setattr(runs.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, good, "warn"))
    assert not runs.probe_video(path)  # error output fails
    assert not runs.probe_video(tmp_path / "missing.mp4")


def test_stop_kills_ffmpeg_whatever_interrupts_the_wait(tmp_path):
    # Review (Grok): a Ctrl-C during the finalising wait left ffmpeg running.
    class Proc:
        def __init__(self):
            self.alive, self.returncode = True, None

        def communicate(self, data, timeout):
            raise KeyboardInterrupt

        def poll(self):
            return None if self.alive else self.returncode

        def kill(self):
            self.alive, self.returncode = False, -9

        def wait(self, timeout):
            return self.returncode

    capture = runs.SegmentCapture(tmp_path)
    capture.proc = proc = Proc()
    with pytest.raises(KeyboardInterrupt):
        capture.stop()
    assert not proc.alive and capture.proc is None and capture.returncode == -9


def test_a_join_with_error_output_fails_even_with_exit_status_zero(tmp_path, monkeypatch):
    # Review (Codex): concat skipped a truncated segment with a 0 exit.
    monkeypatch.setattr(runs.subprocess, "run",
                        lambda *a, **k: subprocess.CompletedProcess(a, 0, b"", b"Invalid data found"))
    assert not runs.join_segments([tmp_path / "a.mp4"], tmp_path / "out.mp4")


def test_the_clip_must_cover_the_visit(tmp_path, monkeypatch):
    rec = _recorder(tmp_path, monkeypatch)
    seen = []
    monkeypatch.setattr(runs, "probe_video", lambda path, strict=False, min_seconds=0.0: seen.append(min_seconds) or True)
    rec.start_capture()
    rec.start_visit("A_Combat03")
    CLOCK[0] += 30
    rec.start_visit("A_Combat05")
    CLOCK[0] += 10
    rec.close()
    assert seen[0] == pytest.approx(30 - 2 * runs.SEGMENT_S)


def test_a_ctrl_c_during_the_final_stop_still_finishes_the_clips(tmp_path, monkeypatch):
    # Review (Codex): the interrupt was re-raised before the last join.
    rec = _recorder(tmp_path, monkeypatch)
    rec.start_capture()
    rec.start_visit("A_Combat03")
    capture = FakeCapture.made[0]
    real_stop = capture.stop
    calls = []

    def stop():
        calls.append(1)
        if len(calls) == 1:
            raise KeyboardInterrupt
        real_stop()

    capture.stop = stop
    with pytest.raises(KeyboardInterrupt):
        rec.close()
    assert _rows(rec)[0]["clip"] == "clips/room_0001.mp4" and not capture.running


def test_the_house_exit_press_keeps_its_segments_until_the_first_room(tmp_path, monkeypatch):
    rec = _recorder(tmp_path, monkeypatch)
    deleted = []
    monkeypatch.setattr(runs.Path, "unlink", lambda self, missing_ok=False: deleted.append(self.name))
    rec.start_capture()
    CLOCK[0] += 60  # in the House
    rec.cut_clip()  # the House exit
    CLOCK[0] += 7   # a long transition
    rec.poll()
    rec.start_visit("RoomOpening")
    assert "seg029.mp4" not in deleted  # covers the press at 1060
    rec.close()
    assert _rows(rec)[0]["start"] == 1060.0


def test_a_capture_restart_after_a_door_press_marks_the_next_visit_as_broken(tmp_path, monkeypatch):
    # Review (Codex): a capture that restarted between the House exit press
    # and the first room left that visit marked whole.
    rec = _recorder(tmp_path, monkeypatch)
    rec.start_capture()
    rec.cut_clip()  # the House exit
    FakeCapture.made[0].running = False  # ffmpeg dies during the transition
    CLOCK[0] += 3
    rec.poll()  # restarts the capture
    rec.start_visit("RoomOpening")
    CLOCK[0] += 10
    rec.close()
    assert _rows(rec)[0]["gap"] and not _rows(rec)[0]["ok"]


def test_no_footage_before_the_first_input_stops_a_clip_requiring_run(tmp_path, monkeypatch):
    rec = _recorder(tmp_path, monkeypatch)
    rec.require_clips = True
    monkeypatch.setattr(FakeCapture, "wait_footage", lambda self, timeout=3.0: False, raising=False)
    with pytest.raises(runs.ClipError, match="recorded nothing"):
        rec.start_capture()


def test_a_ctrl_c_during_the_stop_lets_ffmpeg_finish_before_any_kill(tmp_path):
    # Review (Codex): the first Ctrl-C killed ffmpeg mid-segment; it already
    # has the 'q' and now gets the rest of its grace period.
    class Proc:
        def __init__(self):
            self.alive, self.returncode, self.killed = True, None, False

        def communicate(self, data, timeout):
            raise KeyboardInterrupt

        def wait(self, timeout):
            self.alive, self.returncode = False, 0  # finishes the segment
            return 0

        def poll(self):
            return None if self.alive else self.returncode

        def kill(self):
            self.killed = True
            self.alive, self.returncode = False, -9

    capture = runs.SegmentCapture(tmp_path)
    capture.proc = proc = Proc()
    with pytest.raises(KeyboardInterrupt):
        capture.stop()
    assert not proc.killed and capture.returncode == 0


def test_a_new_door_press_on_the_new_capture_clears_the_gap(tmp_path, monkeypatch):
    # Review (Codex): a capture restart after a missed House exit press
    # marked the later, fully recorded entry broken.
    rec = _recorder(tmp_path, monkeypatch)
    rec.start_capture()
    rec.cut_clip()  # a press that misses
    FakeCapture.made[0].running = False
    CLOCK[0] += 3
    rec.poll()  # restarts the capture
    CLOCK[0] += 5
    rec.cut_clip()  # the press that takes, on the new capture
    CLOCK[0] += 3
    rec.start_visit("RoomOpening")
    CLOCK[0] += 10
    rec.close()
    assert not _rows(rec)[0]["gap"] and _rows(rec)[0]["ok"]


def test_a_door_press_waits_for_footage_from_a_restarted_capture(tmp_path, monkeypatch):
    # Review (Codex): a retried House exit cleared the gap before the new
    # capture had recorded anything, so the clip missed the press.
    rec = _recorder(tmp_path, monkeypatch)
    rec.start_capture()
    rec.cut_clip()
    FakeCapture.made[0].running = False
    rec.poll()  # restarts the capture
    monkeypatch.setattr(FakeCapture, "wait_footage", lambda self, timeout=3.0: False, raising=False)
    rec.cut_clip()  # the new capture has no footage yet
    rec.start_visit("RoomOpening")
    CLOCK[0] += 10
    rec.close()
    assert _rows(rec)[0]["gap"]


@pytest.mark.parametrize("q_sent", [False, True])
def test_a_ctrl_c_during_the_stop_still_delivers_q_and_never_kills_a_finishing_ffmpeg(tmp_path, q_sent):
    # Review (Codex): an interrupt before the 'q' reached ffmpeg left it
    # running out the grace period and then killed.
    class Stdin:
        def __init__(self):
            self.data, self.closed = b"q" if q_sent else b"", q_sent

        def write(self, b):
            self.data += b

        def close(self):
            self.closed = True

    class Proc:
        def __init__(self):
            self.stdin, self.alive, self.returncode, self.killed = Stdin(), True, None, False

        def communicate(self, data, timeout):
            raise KeyboardInterrupt

        def wait(self, timeout):
            if b"q" in self.stdin.data:
                self.alive, self.returncode = False, 0
                return 0
            raise subprocess.TimeoutExpired("ffmpeg", timeout)

        def poll(self):
            return None if self.alive else self.returncode

        def kill(self):
            self.killed, self.alive, self.returncode = True, False, -9

    capture = runs.SegmentCapture(tmp_path)
    capture.proc = proc = Proc()
    with pytest.raises(KeyboardInterrupt):
        capture.stop()
    assert b"q" in proc.stdin.data and not proc.killed and capture.returncode == 0


def test_the_door_press_is_timed_after_the_wait_for_footage(tmp_path, monkeypatch):
    # Review (Codex): a timestamp taken before the wait would pass the gap
    # test too; with footage arriving during the wait, the press time (and
    # so the next visit's start) must follow it.
    rec = _recorder(tmp_path, monkeypatch)
    rec.start_capture()

    def wait_footage(self, timeout=3.0):
        CLOCK[0] += 1.0  # footage arrives a second later
        return True

    monkeypatch.setattr(FakeCapture, "wait_footage", wait_footage, raising=False)
    before = CLOCK[0]
    rec.cut_clip()
    rec.start_visit("RoomOpening")
    CLOCK[0] += 10
    rec.close()
    row = _rows(rec)[0]
    assert row["start"] == before + 1.0 and not row["gap"]


def test_take_door_presses_only_after_the_clip_boundary_waited_for_footage(tmp_path, monkeypatch):
    # Review (Codex): drive the real Macro.take_door with rec.cut_clip and
    # check the order of events: footage wait, boundary, then the press.
    import agent.macro.driver as driver
    from agent.macro.driver import Macro
    rec = _recorder(tmp_path, monkeypatch)
    rec.start_capture()
    events = []

    def wait_footage(self, timeout=3.0):
        events.append("footage")
        return True

    monkeypatch.setattr(FakeCapture, "wait_footage", wait_footage, raising=False)
    door = {"x": 100.0, "y": 0.0, "lit": True, "reward": "Boon"}
    monkeypatch.setattr(driver, "choose_door", lambda obs: door)
    macro = Macro.__new__(Macro)
    macro.hero_xy = lambda: (0.0, 0.0)  # within reach of the door
    macro.obs = lambda: {"room": {"name": "Room", "biome": "Tartarus"}}
    macro.walk_to = lambda *a, **k: True
    macro.interact = lambda: events.append("press")
    events.clear()

    def boundary():
        rec.cut_clip()
        events.append("boundary")

    assert macro.take_door(before_press=boundary) is door
    assert events == ["footage", "boundary", "press"]


def test_an_input_lost_episode_is_counted_but_left_out_of_the_scores(tmp_path, monkeypatch):
    rec = _recorder(tmp_path, monkeypatch, clips=False)
    rec.end_episode({"episode": 1, "outcome": "cleared", "return": 2.0})
    rec.end_episode({"episode": 2, "outcome": "dead", "return": -1.0})
    rec.end_episode({"episode": 3, "outcome": "input_lost", "input_lost": True, "return": -9.0,
                     "input_error": "Combat input lost in RoomA at frame 131: no response"})
    summary = json.loads((rec.dir / "summary.json").read_text())
    assert summary["episodes"] == 3 and summary["input_lost"] == 1
    assert summary["clear_rate"] == 0.5 and summary["deaths"] == 1
    assert summary["mean_return"] == 0.5
