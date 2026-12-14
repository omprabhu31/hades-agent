import json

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
    assert (view.x, view.y) == (150, 250)
    camera["pan"]["Ids"].append(1)
    assert estimate_view(obs, camera) == (None, "camera target unresolved or multiple targets")
