"""Boss and mini-boss rooms get a longer step limit (live 2026-12-04)."""
import pytest

from agent.env.combat import CombatConfig, step_limit


@pytest.mark.parametrize("name, expected", [
    ("A_MiniBoss04", 6000), ("A_MiniBoss01", 6000), ("A_Boss01", 6000),
    ("B_Boss01", 6000), ("C_MiniBoss01", 6000), ("C_MiniBoss02", 6000),
    ("C_MiniBoss03", 6000), ("C_Boss01", 6000), ("D_Boss01", 6000), ("A_Combat12", 1800), ("B_Combat02", 1800),
    ("A_PreBoss01", 1800), ("A_PostBoss01", 1800), ("BaseStyxMiniBoss", 1800), (None, 1800),
])
def test_boss_rooms_get_the_longer_limit(name, expected):
    assert step_limit(CombatConfig(), {"name": name}) == expected


def test_missing_room_uses_the_normal_limit():
    assert step_limit(CombatConfig(), None) == 1800


def test_boss_limit_is_validated():
    with pytest.raises(ValueError):
        CombatConfig(boss_max_steps=0)


def test_explicit_cap_applies_to_boss_rooms_too():
    assert step_limit(CombatConfig(max_steps=5, boss_max_steps=None), {"name": "A_MiniBoss04"}) == 5
