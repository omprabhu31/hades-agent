"""Tisiphone's rings whose charge was read in part or not at all (handoff 185).

The hero's own dodge often carries her out of the picture during the charge.
Synthetic frames, 0.1 s a decision, through the whole policy."""
import math

import pytest

from agent.env.actions import ATTACK, DASH, SPECIAL
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _TISIPHONE_RING_DENSE, _TISIPHONE_WHIP_HOLD

BOSS = (6000.0, 4000.0, 90.0)
NEAR, FAR = 300.0, 700.0  # below her: in view, and with her above the picture
CHARGE = "Fury3BeamCharge"


@pytest.fixture(autouse=True)
def fixed_geometry(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda *args, **kwargs: None)


class Fight:
    def __init__(self):
        self.policy = HeuristicPolicy(infer_stalls=False)

    def step(self, below, charge=None, fired=None, boss=BOSS, pose=CHARGE, frames=2):
        enemy = {"id": 7, "name": "Harpy3", "x": boss[0], "y": boss[1], "angle": boss[2],
                 "boss": True, "los": True, "hpFrac": 0.7}
        if charge is not None:
            enemy["windup"] = {"kind": "pose", "name": pose, "ago": charge}
        if fired is not None:
            enemy["firedAgo"] = fired
        action = self.policy.act({
            "hero": {"x": BOSS[0], "y": BOSS[1] + below, "angle": 90, "weapon": "SwordWeapon"},
            "room": {"name": "A_Boss03", "depth": 21, "combat": True},
            "enemies": [enemy], "elapsed_frames": frames})
        self.now = self.policy._game_now
        return action

    @property
    def ring(self):
        return self.policy._tisiphone_ring


def _lost_in_the_charge():
    fight = Fight()
    fight.step(NEAR, 0.05)
    fight.step(NEAR, 0.15)
    began = fight.now - 0.15
    for age in (0.25, 0.35, 0.45, 0.55):  # drawn, but not where a player can see it
        fight.step(FAR, age)
    return fight, began


def test_a_charge_that_left_the_view_is_timed_from_when_it_was_seen():
    fight, began = _lost_in_the_charge()
    assert fight.ring is not None
    assert fight.ring[2] == pytest.approx(began + 0.5, abs=0.03)
    # The whip is not ruled out yet, and it would come 0.15 s later.
    assert fight.policy._tisiphone_whip_until == pytest.approx(began + 0.65 + _TISIPHONE_WHIP_HOLD, abs=0.03)


def test_the_hero_does_not_walk_into_the_core_of_that_ring():
    fight, _ = _lost_in_the_charge()
    for _ in range(12):
        below = _TISIPHONE_RING_DENSE + 10
        action = fight.step(below)
        assert action[1] not in (ATTACK, SPECIAL)
        if action[0]:
            dx, dy = combat_direction(action[0] - 1)
            for reach in (225, 300, 420) if action[1] == DASH else (54,):
                assert math.hypot(dx * reach, below + dy * reach) >= _TISIPHONE_RING_DENSE


def test_a_charge_that_ends_in_view_before_the_ring_length_is_no_ring():
    fight = Fight()
    fight.step(NEAR, 0.05)
    fight.step(NEAR, 0.1)
    fight.step(NEAR)
    assert fight.ring is None


def test_standing_still_rules_the_whip_out():
    fight, _ = _lost_in_the_charge()
    for _ in range(5):
        fight.step(NEAR)
    assert fight.ring is not None
    assert fight.policy._tisiphone_whip_until == 0.0


def test_a_lunge_rules_the_ring_out():
    fight, _ = _lost_in_the_charge()
    for _ in range(2):
        fight.step(NEAR, boss=(BOSS[0] + 300, BOSS[1], 0.0))
    assert fight.ring is None
    assert fight.policy._tisiphone_whip_until > fight.now


def test_where_she_goes_out_of_view_is_not_used():
    fight, _ = _lost_in_the_charge()
    for _ in range(4):
        fight.step(FAR, boss=(BOSS[0] + 300, BOSS[1], 0.0))
    assert fight.ring is not None


def test_a_charge_already_running_when_she_came_into_view_may_be_the_ring():
    fight = Fight()
    fight.step(FAR)
    fight.step(FAR, 0.2)
    fight.step(FAR, 0.3)
    fight.step(NEAR, 0.4)  # seen from age 0 here
    fight.step(NEAR, 0.5)
    fight.step(NEAR)
    assert fight.ring is not None
    assert abs(fight.ring[2] - fight.now) <= 0.1


def test_a_charge_last_read_at_055_keeps_both_open():
    fight = Fight()
    for age in (0.15, 0.25, 0.35, 0.45, 0.55):
        fight.step(NEAR, age)
    fight.step(NEAR)
    assert fight.ring is not None and fight.policy._tisiphone_whip_until > fight.now


def _ticks(fight, since, count):
    """Decisions of 0.1 s after a launch seen `since` ago, in view, no pose."""
    for index in range(count):
        fight.step(NEAR, fired=round(since + 0.1 * index, 2))


def test_a_ring_is_known_from_a_tick_seen_fired():
    fight = Fight()
    fight.step(NEAR)
    _ticks(fight, 0.03, 2)
    fired = fight.now - 0.13
    assert fight.ring is not None
    assert fight.ring[2] == pytest.approx(fired - 0.9, abs=0.01)  # taken for the second tick
    _ticks(fight, 0.23, 7)
    _ticks(fight, 0.03, 2)  # it was the first: 0.9 s later comes the second
    _ticks(fight, 0.23, 7)
    _ticks(fight, 0.03, 2)  # and the third
    assert fight.ring[2] == pytest.approx(fired, abs=0.05)


def test_no_further_tick_means_it_was_the_last():
    fight = Fight()
    fight.step(NEAR)
    _ticks(fight, 0.03, 13)
    fired = fight.now - 1.23
    assert fight.ring[2] == pytest.approx(fired - 1.8, abs=0.01)


def test_lightning_launched_in_quick_succession_is_no_ring():
    fight = Fight()
    fight.step(NEAR)
    for _ in range(4):
        fight.step(NEAR, fired=0.02)
    _ticks(fight, 0.05, 8)
    assert fight.ring is None


def test_combo3_after_a_whip_is_no_ring():
    fight = Fight()
    for age in (0.15, 0.25, 0.35, 0.45, 0.55, 0.63):
        fight.step(NEAR, age)
    moved = (BOSS[0] + 300, BOSS[1], 0.0)
    for _ in range(13):
        fight.step(NEAR, boss=moved)
    for index in range(8):
        fight.step(NEAR, boss=moved, fired=round(0.03 + 0.1 * index, 2))
    assert fight.ring is None


def test_a_launch_out_of_view_is_not_used():
    fight = Fight()
    fight.step(FAR)
    fight.step(FAR, fired=0.03)
    for index in range(6):
        fight.step(NEAR, fired=round(0.13 + 0.1 * index, 2))
    assert fight.ring is None


def test_a_launch_just_after_she_moved_or_turned_is_no_ring():
    """Contact with her body counts as a launch (live097)."""
    for earlier in ((BOSS[0] + 50, BOSS[1], 90.0), (BOSS[0], BOSS[1], 120.0)):
        fight = Fight()
        fight.step(NEAR, boss=earlier)
        for _ in range(3):
            fight.step(NEAR)
        _ticks(fight, 0.03, 5)
        assert fight.ring is None


def test_a_guessed_ring_is_dropped_when_she_turns():
    fight = Fight()
    fight.step(NEAR)
    _ticks(fight, 0.03, 3)
    assert fight.ring is not None
    fight.step(NEAR, fired=0.33, boss=(BOSS[0], BOSS[1], 110.0))
    assert fight.ring is None


@pytest.mark.parametrize("pose", [CHARGE, "TisiphoneWhipLassoCharge"])
def test_the_next_pose_drops_the_ring_even_after_a_blocked_lunge(pose):
    fight, _ = _lost_in_the_charge()
    assert fight.ring is not None
    blocked = (BOSS[0] + 90, BOSS[1], 90.0)
    fight.step(NEAR, 0.05, boss=blocked, pose=pose)
    assert fight.ring is None


def test_a_charge_only_the_whip_has_opens_no_ring_when_she_leaves_the_view():
    fight = Fight()
    for age in (0.15, 0.25, 0.35, 0.45, 0.55, 0.63):
        fight.step(NEAR, age)
    fight.step(FAR)
    assert fight.ring is None
    assert fight.policy._tisiphone_whip_until > fight.now


def test_a_clock_that_runs_fast_does_not_make_new_launches():
    """The hero's clock gains up to a tenth on the pose ages (live096 to 102)."""
    fight = Fight()
    fight.step(NEAR)
    for index in range(8):
        fight.step(NEAR, fired=round(0.01 + 0.092 * index, 3))
    assert fight.policy._tisiphone_launch_gap is None
    assert fight.ring is not None


def test_a_tick_due_out_of_view_is_not_taken_for_missing():
    fight = Fight()
    fight.step(NEAR)
    _ticks(fight, 0.03, 5)
    start = fight.ring[2]
    for _ in range(7):
        fight.step(FAR)
    fight.step(NEAR, fired=0.3)  # hidden: it was launched out of view
    assert fight.ring[2] == start


def test_the_guard_stays_where_she_charged_while_she_is_out_of_view():
    fight, _ = _lost_in_the_charge()
    seen = []
    zone = fight.policy._tisiphone_whip_zone
    fight.policy._tisiphone_whip_zone = lambda origin, *rest: seen.append(origin) or zone(origin, *rest)
    fight.step(FAR, boss=(BOSS[0] + 300, BOSS[1], 0.0))
    assert seen == [BOSS[:2]]


@pytest.mark.parametrize("moved, ring, whip", [(30, True, False), (80, True, True), (200, False, True)])
def test_how_far_she_moved_decides_between_ring_and_whip(moved, ring, whip):
    fight, _ = _lost_in_the_charge()
    for _ in range(4):
        fight.step(NEAR, boss=(BOSS[0] + moved, BOSS[1], 90.0))
    assert (fight.ring is not None, fight.policy._tisiphone_whip_until > fight.now) == (ring, whip)


def test_a_launch_soon_after_another_attack_is_no_ring():
    fight = Fight()
    fight.step(NEAR, 0.3, pose="Fury3LungeCharge")
    for _ in range(9):
        fight.step(NEAR)
    _ticks(fight, 0.03, 5)
    assert fight.ring is None
