"""Room-visit clips: one per visit, and each episode names the clip it is on."""
import agent.runs as runs


class FakeClip:
    started: list = []

    def __init__(self, path):
        self.path, self.running = path, False

    def start(self):
        self.running = True
        FakeClip.started.append(self)

    def stop(self):
        self.running = False


def _recorder(tmp_path, monkeypatch, clips=True):
    FakeClip.started = []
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
    assert record["clip"] == "clips/room_0001_A_Combat03.mp4"
    rec.start_visit("A_Combat05")  # the next room ends the last visit's clip
    assert not visit.running and FakeClip.started[1].running
    assert FakeClip.started[1].path.name == "room_0002_A_Combat05.mp4"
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
