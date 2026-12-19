"""Live check of the Megagorgon dodge (handoff 152) on a synthetic log."""
import json

from scripts.megagorgon_metrics import Fight, fights, verdict


def log(tmp_path, *, swing=False, hit=True):
    """One spread fired at a standing hero, who dashes just before contact."""
    path, rows = tmp_path / "live.jsonl", []
    for step in range(41):
        now = step * 0.05
        obs = {"hero": {"x": 0, "y": 0, "lava": 10 <= step < 12}, "room": {"name": "B_MiniBoss01", "depth": 20, "combat": True},
               "enemies": [{"id": 1, "name": "HitAndRunUnitElite", "x": 370, "y": 0, "angle": 190}]}
        if step >= 2:
            obs["enemies"][0]["firedAgo"] = now - 0.1
        info = {"heroFires": [], "heroDamage": [], "shots": []}
        if step == 2:
            info["shots"] = [{"name": "FreezeShotNonHoming", "owner": 1, "x": 370, "y": 0, "angle": 190, "age": 0.0}]
        if step >= 14:
            info["heroFires"].append({"t": 0.70, "weapon": "RushWeapon"})
        if swing and step >= 15:
            info["heroFires"].append({"t": 0.71, "weapon": "SwordWeaponDash"})
        if hit and step >= 15:
            info["heroDamage"].append({"t": 0.75, "weapon": "FreezeShotSpread", "hpAfter": 50})
        rows.append({"t": 100 + now, "f": step, "k": "obs", "d": {"obs": obs, "info": info}})
    rows.append({"t": 103, "f": 60, "k": "obs", "d": {"obs": {"room": {"name": "B_Shop01", "depth": 21}}, "info": {}}})
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    return path


def test_one_visit_is_summarised(tmp_path):
    (fight,) = fights(log(tmp_path, swing=True))
    assert (fight.shots, len(fight.hits), len(fight.dashes), fight.lava_entries) == (6, 1, 1, 1)
    (contact,) = fight.dash_contacts()
    assert contact["hit"] and contact["swung"] and contact["swung_first"]


def test_a_dash_without_a_swing_or_hit(tmp_path):
    (fight,) = fights(log(tmp_path, hit=False))
    (contact,) = fight.dash_contacts()
    assert not contact["hit"] and not contact["swung"]


def test_thresholds():
    def visits(count, hits, **extra):
        return [Fight("live", 20, 0, launches={i: 2.0 * i for i in range(10)},
                      hits={(i, 0): {} for i in range(hits)}, **extra) for _ in range(count)]

    assert verdict(visits(2, 0)).startswith("too early")
    assert verdict(visits(3, 24)).startswith("keep")
    assert verdict(visits(3, 27)).startswith("undecided")
    assert verdict(visits(3, 30)).startswith("revert")
    assert verdict(visits(1, 0, gap=15.1)).startswith("revert")
    assert verdict(visits(1, 0, touchdowns={(i, 0): {} for i in range(5)})).startswith("revert")


def test_time_without_attacks_counts_out_of_reach_too(tmp_path):
    (fight,) = fights(log(tmp_path))  # the Megagorgon is 370 units away
    assert fight.gap == 0 and fight.idle >= 1.9
    (fight,) = fights(log(tmp_path, swing=True))  # one swing, read at 0.75 s
    assert 1.2 <= fight.idle <= 1.3


def test_long_spells_without_attacks_revert():
    def visits(*idle):
        return [Fight("live", 20, 0, launches={i: 2.0 * i for i in range(10)}, idle=seconds) for seconds in idle]

    assert verdict(visits(31.4, 7.4, 3.1)).startswith("keep")  # as in the old recordings
    assert verdict(visits(35.1)).startswith("revert")
    assert verdict(visits(15.1, 15.1)).startswith("revert")


def test_touchdowns_soon_after_a_dash_are_counted():
    fight = Fight("live", 20, 0, fires={(10.0, "RushWeapon"): 0}, touchdowns={(10.5, 1): {}, (11.0, 2): {}, (9.9, 3): {}})
    assert fight.touchdowns_after_dash == 1
