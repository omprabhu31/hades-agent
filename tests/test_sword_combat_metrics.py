import pytest

from scripts.sword_combat_metrics import visits


def test_rolling_hits_and_cumulative_loss_across_room_visits():
    hit = {"weapon": "SwordWeapon2", "t": 1, "amount": 25}

    def row(wall, clock, room, depth, combat, hits, loss):
        return {"t": wall, "d": {"obs": {"room": {"name": room, "depth": depth, "combat": combat}},
                                 "info": {"camera": {"time": clock}, "heroHits": hits, "heroDamageTotal": loss}}}

    first, second = list(visits([
        row(1, 0, "A", 1, True, [], 4),
        row(2, 0.2, "A", 1, True, [hit, hit], 7),
        row(3, 0.5, "A", 1, False, [hit, hit], 9),
        row(4, 0.6, "A", 2, True, [hit, hit], 9),
        row(5, 1.1, "A", 2, False, [hit, hit, {**hit, "t": 2}], 15),
    ]))
    assert first.seconds == pytest.approx(0.5)
    assert second.seconds == pytest.approx(0.5)
    assert first.hits == {"SwordWeapon2": 2}
    assert second.hits == {"SwordWeapon2": 1}
    assert (first.damage, second.damage) == (50, 25)
    assert (first.hp_lost, second.hp_lost) == (5, 6)
