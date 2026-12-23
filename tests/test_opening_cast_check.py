"""The live check for the opening casts (handoff 178), on small logs."""
import json
from collections import Counter
from math import comb

import pytest

from scripts.opening_cast_check import BASE_RATE, CHARGE, report, revert_limit, scan


def write(path, *, name="HeavyRanged", distance=400, damage_after=None, room="A_MiniBoss04", kind="obs"):
    """One cast pressed at 10.0 s, and HP lost `damage_after` seconds later."""
    fired, lines = 10.0 + CHARGE, []
    for tick in range(60):
        now = 9.0 + tick * 0.05
        info = {"camera": {"time": now}}
        if fired <= now < fired + 0.5:  # the bridge lists it in many snapshots
            info["heroFires"] = [{"id": 7, "t": fired, "weapon": "RangedWeapon"}]
        if damage_after is not None and now >= 10.0 + damage_after:
            info["heroDamage"] = [{"t": 10.0 + damage_after, "weapon": "x", "hpLost": 8, "hpAfter": 30}]
        obs = {"hero": {"x": 0, "y": 0}, "room": {"name": room, "depth": 4, "combat": True},
               "enemies": [{"id": 1, "name": name, "x": distance, "y": 0}]}
        lines.append(json.dumps({"t": now, "k": kind, "f": tick, "d": {"obs": obs, "info": info}}))
    path.write_text("\n".join(lines) + "\nnot json \"obs\"\n")
    return scan(path)


@pytest.mark.parametrize("after, hit", [(None, 0), (0.0, 1), (0.95, 1), (1.05, 0), (-0.05, 0)])
def test_a_hit_counts_within_a_second_of_the_press(tmp_path, after, hit):
    count = write(tmp_path / "log", damage_after=after)
    assert (count["casts"], count["hit"], count["room casts"], count["visits"]) == (1, hit, 1, 1)
    assert count["seconds"] == pytest.approx(59 * 0.05)
    assert count["room HP"] == (0 if after is None else 8)


@pytest.mark.parametrize("change", [{"name": "LightRanged"}, {"distance": 200}, {"kind": "event"}])
def test_other_casts_are_left_out(tmp_path, change):
    assert write(tmp_path / "log", **change)["casts"] == 0


@pytest.mark.parametrize("casts, limit", [(40, 9), (80, 14)])
def test_the_limit_gives_few_false_alarms(casts, limit):
    def tail(hits):
        return sum(comb(casts, k) * BASE_RATE ** k * (1 - BASE_RATE) ** (casts - k) for k in range(hits, casts + 1))

    assert revert_limit(casts) == limit
    assert tail(limit) <= 0.025 < tail(limit - 1)


def test_the_report_gives_a_verdict_only_with_enough_data():
    few = {"casts": 39, "hit": 39, "seconds": 100, "room casts": 1}
    assert not any(word in line for line in report(Counter(few)) for word in ("REVERT", "keep", "firing"))
    enough = {"casts": 80, "hit": 14, "seconds": 600, "room casts": 25, "visits": 5, "room HP": 300}
    text = "\n".join(report(Counter(enough)))
    assert "REVERT (limit 14 in 80)" in text and "2.5 a minute" in text and "firing" in text and "60 HP" in text
    assert "hits: keep" in "\n".join(report(Counter({**enough, "hit": 13})))
    assert "find out why" in "\n".join(report(Counter({**enough, "room casts": 24})))

