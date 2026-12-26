"""The spin that follows an elite shield Shade's punch (handoff 258)."""
import math

import pytest

from agent.env.actions import DASH, IDLE
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _RangedZone


@pytest.fixture(autouse=True)
def open_floor(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _name: None)


def shade(clock, *, ident=1, x=500, y=0, angle=180, name="ShadeShieldUnitElite", stop=270):
    moved = min(stop, max(0, clock - 0.55) * 1080)
    row = {"id": ident, "name": name, "x": x + moved * math.cos(math.radians(angle)),
           "y": y - moved * math.sin(math.radians(angle)), "angle": angle, "hpFrac": 1.0, "los": True}
    if 0 <= clock < 0.55 or 0.76 <= clock < 0.81:
        row["windup"] = {"name": "ShadeShield_AttackCharge",
                         "ago": round(clock if clock < 0.55 else clock - 0.76, 2)}
    if clock >= 0.55:
        row["firedAgo"] = round(clock - (0.81 if clock >= 0.81 else 0.55), 2)
    return row


def act(policy, *enemies, at=(0, 0), view=0, frames=2, traps=()):
    return tuple(map(int, policy.act({
        "room": {"name": "C_Combat08", "depth": 28, "combat": True}, "hud": {}, "enemies": list(enemies), "traps": list(traps),
        "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 100}, "elapsed_frames": frames,
        "view": {"x": view, "y": 0, "halfWidth": 1000, "halfHeight": 600}})))


def test_waits_at_the_edge_and_goes_back_after_the_second_blow():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(6):
        act(policy, shade(tick / 10))
    for clock in (0.6, 0.7, 0.8, 0.9, 1.0):
        move, button, _ = act(policy, shade(clock), at=(-195, 0))
        assert button != DASH
        assert not move or combat_direction(move - 1)[0] <= 0
    move, _, _ = act(policy, shade(1.1), at=(-195, 0))
    assert move and combat_direction(move - 1)[0] > 0


def test_two_chains_keep_their_own_centres_and_clocks():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(10):
        clock = tick / 10
        act(policy, shade(clock), shade(clock - 0.2, ident=2, x=-500, angle=0))
    first, second = (policy._shield_spins[i] for i in (1, 2))
    assert first.spin is not None and second.spin is None
    assert second.punch - first.punch == pytest.approx(0.2)
    assert first.place[0] > 0 > second.place[0]


def test_only_the_punch_he_saw_is_used_when_the_shade_leaves_the_picture():
    def run(off_screen):
        policy = HeuristicPolicy(infer_stalls=False)
        for tick in range(7):
            act(policy, shade(tick / 10))
        rows = [shade(0.7, x=1850, angle=45)] if off_screen else []
        action = act(policy, *rows, view=-800)
        chain = policy._shield_spins[1]
        return action, chain.place, chain.axis, chain.spin
    assert run(True) == run(False)


def test_a_drawn_windup_broken_off_has_no_spin():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, shade(0.35))
    row = shade(0.45)
    del row["windup"]
    act(policy, row)
    assert not policy._shield_spins


def test_a_plain_shield_shade_has_no_spin():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(11):
        act(policy, shade(tick / 10, name="ShadeShieldUnit"))
        assert not policy._shield_spins


def test_a_wall_that_stops_the_lunge_moves_the_predicted_spin_back():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(8):
        act(policy, shade(tick / 10, stop=42))
    chain = policy._shield_spins[1]
    assert chain.stopped
    assert chain.place == pytest.approx((458, 0))
    for clock in (0.8, 0.9):
        move, _, _ = act(policy, shade(clock, stop=42), at=(0, 0))
        assert policy._shield_spins[1].stopped
        assert not move or combat_direction(move - 1)[0] <= 0


def test_slow_decisions_keep_the_dash_for_the_blows():
    policy = HeuristicPolicy(infer_stalls=False)
    buttons = []
    for clock in (0.01, 0.16, 0.31, 0.46, 0.61, 0.76, 0.91):
        _, button, _ = act(policy, shade(clock), at=(70, 0), frames=3)
        buttons.append(button)
    assert buttons[4] == IDLE and buttons[5] == DASH


def test_a_short_pose_first_seen_late_does_not_start_a_second_chain():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, shade(0.76, x=800), view=-1500)
    act(policy, shade(0.79, x=800))
    assert policy._shield_spins[1].late
    act(policy, shade(0.89, x=800))
    assert not policy._shield_spins


def test_an_earlier_ballista_bolt_keeps_its_escape():
    policy = HeuristicPolicy(infer_stalls=False)
    for clock in (0.01, 0.16, 0.31, 0.46, 0.61):
        act(policy, shade(clock, x=900), at=(400, 10), frames=3)
    trap = {"id": 7, "name": "ArcherTrap", "x": 400.0, "y": 410.0, "angle": 90.0,
            "windup": {"kind": "pose", "name": "ArcherTrapPreAttack", "ago": 0.3}}
    move, _, _ = act(policy, shade(0.76, x=900), at=(400, 10), frames=3, traps=(trap,))
    assert policy.escape_reason and policy.escape_reason[0] == "ballista"
    assert abs(combat_direction(move - 1)[0]) > 0.5


def bare(clock, **fields):
    """The one observation between the end of the pose and the first sight of the launch."""
    row = shade(clock, **fields)
    row.pop("windup", None)
    row.pop("firedAgo", None)
    return row


def test_one_observation_without_pose_or_launch_does_not_end_the_chain():
    policy = HeuristicPolicy(infer_stalls=False)  # live114 5836.20, two blows
    for tick in range(5):
        act(policy, shade(tick / 10))
    act(policy, bare(0.54))
    act(policy, shade(0.6))
    assert policy._game_now - policy._shield_spins[1].punch == pytest.approx(0.05)


def test_a_pose_that_only_ends_is_forgotten():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(6):
        act(policy, shade(tick / 10))
    for _ in range(4):
        act(policy, bare(0.5))
    assert not policy._shield_spins


def test_the_punch_of_a_pose_held_longer_is_not_taken_for_the_spin():
    policy = HeuristicPolicy(infer_stalls=False)  # live115 5452.95
    for tick in range(10):
        row = shade(0)
        row["windup"]["ago"] = tick / 10
        act(policy, row)
    act(policy, shade(0.58))
    chain = policy._shield_spins[1]
    assert chain.spin is None
    assert policy._game_now - chain.punch == pytest.approx(0.03)


def test_another_attack_after_a_broken_off_punch_is_not_the_punch():
    policy = HeuristicPolicy(infer_stalls=False)
    for clock in (0.1, 0.25, 0.4):
        act(policy, shade(clock), frames=3)
    row = bare(0.45)
    row["firedAgo"] = 0.1  # 0.45 s after the wind-up began: a slam whose pose he missed
    act(policy, row, frames=3)
    assert not policy._shield_spins


def test_a_drawn_shot_during_a_spin_is_dodged_too(monkeypatch):
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(6):
        act(policy, shade(tick / 10), at=(-60, 0))
    lane = _RangedZone((-60, 500), 20)  # beside him: the spin comes first
    monkeypatch.setattr(policy, "_shot_threats", lambda obs, position: ([lane], True, False))
    for clock in (0.6, 0.7, 0.8):  # raised TypeError before
        act(policy, shade(clock), at=(-60, 0))
    assert policy._shield_spins


def test_he_walks_out_of_the_punch_and_keeps_the_dash_for_the_spin():
    policy = HeuristicPolicy(infer_stalls=False)
    x, dashes = 0.0, []
    for tick in range(10):
        clock = tick / 10
        move, button, _ = act(policy, shade(clock, x=140), at=(x, 0))
        if button == DASH:
            dashes.append(clock)
        elif move and button == IDLE:
            x += 54 * combat_direction(move - 1)[0]
    assert not any(clock < 0.7 for clock in dashes)
    assert x < -200
