import json
import sys

import pytest

from scripts import camera_view_check
from scripts.camera_view_check import check_samples, estimate_view


def test_legacy_fury_fixture_scores_labels_and_matches_by_wall_time(tmp_path):
    obs = {"room": {"name": "A_Boss02"}, "hero": {"x": 100, "y": 100}, "enemies": [
        {"id": 7, "name": "Harpy2", "x": 100, "y": 100},
        {"id": 8, "name": "Harpy2", "x": 1220, "y": 100},
    ]}
    info = {"groundWarnings": [{"kind": "HarpyLightningAlecto", "x": 100, "y": 550}]}
    log = tmp_path / "bridge.jsonl"
    log.write_text(json.dumps({"t": 15.02, "k": "obs", "f": 9, "d": {"obs": obs, "info": info}}) + "\n")
    clip = {"start": 10, "room": "A_Boss02"}
    result, missed = check_samples(clip, log, [8, 10], 3, 0.1, (0, 0),
                                   {8: {"7": True, "8": True, "999": False}}, None)
    assert result["frame"] == 9 and result["alignment_delta_s"] == 0.02
    assert result["view"]["half_width"] == 1920 / (2 * 0.9)
    assert result["view"]["half_height"] == 600
    assert result["lightning_fixture"][0]["in_legacy_inset"]
    assert [row["agrees"] for row in result["enemies"]] == [True, False]
    assert result["unmatched_label_ids"] == ["999"]
    assert missed["unavailable"] == "no in-room observation within alignment tolerance"


def test_camera_estimate_uses_boss_lock_and_settled_non_retargeting_pan():
    obs = {"hero": {"x": 10, "y": 20}}
    camera = {"position": "lock", "heroId": 1, "trackingPlayer": False, "zoom": 0.8,
              "lock": {"Id": 7, "OffsetX": -20, "time": 10, "Duration": 2},
              "targets": [{"id": 7, "x": 100, "y": 200}], "time": 11}
    assert estimate_view(obs, camera) == (None, "camera transition in progress")
    camera["time"] = 12
    view, reason = estimate_view(obs, camera, (2, -2))
    assert reason is None and (view.x, view.y) == (82, 198)
    assert view.source == "lock on object 7" and view.half_width == 1200
    camera["position"] = "pan"
    camera["pan"] = {"Ids": [7], "time": 12, "Duration": 0, "Retarget": False,
                     "points": [{"id": 7, "x": 150, "y": 250}]}
    view, _ = estimate_view(obs, camera)
    assert (view.x, view.y) == (100, 200)
    camera["targets"] = []
    assert estimate_view(obs, camera) == (None, "camera target unresolved or multiple targets")
    camera["targets"] = [{"id": 7, "x": 100, "y": 200}]
    camera["pan"]["Ids"].append(1)
    assert estimate_view(obs, camera) == (None, "camera target unresolved or multiple targets")


def test_camera_estimate_honours_hero_tracking_after_pan_settles():
    obs = {"hero": {"x": 500, "y": 600}}
    camera = {"position": "pan", "heroId": 1, "trackingPlayer": True, "zoom": 1,
              "pan": {"Id": 1, "time": 10, "Duration": 2, "OffsetY": -20,
                      "points": [{"id": 1, "x": 100, "y": 200}]},
              "targets": [{"id": 1, "x": 500, "y": 600}], "time": 11}
    assert estimate_view(obs, camera) == (None, "camera transition in progress")
    camera["time"] = 12
    view, reason = estimate_view(obs, camera)
    assert reason is None and (view.x, view.y) == (500, 580)
    assert view.source == "engine hero tracking"
    camera["pan"]["Id"] = 7
    camera["targets"] = [{"id": 7, "x": 300, "y": 400}]
    view, reason = estimate_view(obs, camera)
    assert reason is None and (view.x, view.y) == (500, 600)


def test_frame_extraction_rejects_an_old_sample_when_ffmpeg_produces_nothing(tmp_path, monkeypatch):
    log = tmp_path / "bridge.jsonl"
    log.touch()
    frame = tmp_path / "sample_001.png"
    frame.write_bytes(b"stale")

    def no_frame(command, *, check):
        assert "-y" in command and check
        assert command[-1] == str(frame) and not frame.exists()

    monkeypatch.setattr(camera_view_check.subprocess, "run", no_frame)
    clip = {"start": 0, "room": "A_Boss02", "path": tmp_path / "clip.mp4"}
    with pytest.raises(ValueError, match="no video frame at 8 s"):
        list(check_samples(clip, log, [8], 0, 0.1, (0, 0), {}, tmp_path))


def test_null_bridge_log_gives_an_argument_error(tmp_path, monkeypatch, capsys):
    (tmp_path / "room_0024.mp4").touch()
    (tmp_path / "clips.jsonl").write_text('{"clip": "room_0024.mp4", "ok": true}\n')
    (tmp_path / "meta.json").write_text('{"bridge_log": null}')
    monkeypatch.setattr(sys, "argv", ["camera_view_check.py", str(tmp_path), "--clip", "room_0024",
                                      "--sample", "1", "--offset", "0"])
    with pytest.raises(SystemExit) as error:
        camera_view_check.main()
    assert error.value.code == 2
    assert "meta.json has no bridge_log path; pass --log" in capsys.readouterr().err


def test_legacy_ordinary_combat_uses_its_calibrated_zoom():
    obs = {"room": {"name": "B_Combat05"}, "hero": {"x": 50, "y": 100}}
    view, reason = estimate_view(obs, {}, (10, -5))
    assert reason is None and (view.x, view.y) == (60, 95)
    assert view.half_width == pytest.approx(960 / 0.88)
    assert view.half_height == pytest.approx(550 / 0.88)
