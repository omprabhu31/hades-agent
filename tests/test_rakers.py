"""Keeping out of a Bone-Raker's chain of strikes (handoff 224)."""
import math

import pytest

from agent.env.actions import ATTACK, DASH
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _RAKER_CLEAR, _RAKER_HITS, _RakerZone

START = "Enemy_BloodlessNakedBerserkAttacks_Start"
AGAIN = "Enemy_BloodlessNakedBerserkAttacks_PreFire2"
STRIKES = (0.50, 0.90, 1.25, 1.65, 2.00, 2.40)


def raker(clock=None, x=150.0, y=0.0, name="BloodlessNakedBerserker", ident=1):
    """The unit `clock` seconds into its chain, as the bridge reports it."""
    row = {"id": ident, "name": name, "x": x, "y": y, "angle": 180.0, "hpFrac": 1.0, "los": True}
    if clock is None:
        return row
    if clock < 0.48:
        row["windup"] = {"name": START, "ago": clock}
    for began in (0.80, 1.55, 2.29):
        if began <= clock < began + 0.08:
            row["windup"] = {"name": AGAIN, "ago": clock - began}
    fired = [clock - strike for strike in STRIKES if strike <= clock]
    return row | ({"firedAgo": fired[-1]} if fired else {})


def act(policy, *enemies, at=(0.0, 0.0)):
    return tuple(map(int, policy.act({
        "room": {"name": "B_Combat99", "depth": 20, "combat": True}, "hud": {}, "enemies": list(enemies),
        "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 100}, "elapsed_frames": 2})))


def gap(action, enemy, stride=54.0):
    move = combat_direction(action[0] - 1) if action[0] else (0, 0)
    return math.hypot(move[0] * stride - enemy["x"], move[1] * stride - enemy["y"])


@pytest.mark.parametrize("name", ["BloodlessNakedBerserker", "BloodlessNakedBerserkerElite"])
def test_the_chain_lasts_from_the_first_pose_to_the_last_strike(name):
    policy, seen = HeuristicPolicy(), []
    for tick in range(29):
        act(policy, raker(tick / 10, x=300, name=name))
        seen.append(bool(policy._raker_chains))
    assert seen == [True] * 25 + [False] * 4


@pytest.mark.parametrize("clock", [0.0, 0.3, 0.7, 1.0, 1.4, 2.1])
def test_he_walks_out_of_its_reach_and_does_not_swing(clock):
    # It keeps up with him: 150 to his right in every decision.
    policy, x, y = HeuristicPolicy(), 0.0, 0.0
    for tick in range(round(clock * 10) + 1):
        action = act(policy, raker(tick / 10, x=x + 150, y=y), at=(x, y))
        dx, dy = combat_direction(action[0] - 1) if action[0] else (0, 0)
        stride = 303 if action[1] == DASH else 54
        x, y = x + dx * stride, y + dy * stride
    assert action[1] != ATTACK and math.hypot(150 - dx * stride, dy * stride) > 150 + 25


def test_he_does_not_walk_into_it():
    policy = HeuristicPolicy()
    for tick in range(24):
        enemy = raker(tick / 10, x=_RAKER_CLEAR + 40)
        action = act(policy, enemy)
        assert gap(action, enemy, 227 if action[1] == DASH else 54) >= _RAKER_CLEAR - 1


def test_he_fights_it_before_and_after_the_chain():
    policy = HeuristicPolicy()
    assert ATTACK in {act(policy, raker())[1] for _ in range(6)}
    for tick in range(28):
        act(policy, raker(tick / 10, x=400))
    assert ATTACK in {act(policy, raker())[1] for _ in range(8)}


def test_a_dash_waits_for_the_strike():
    # 0.24 s of protection is spent on nothing if he dashes at the first pose.
    policy = HeuristicPolicy()
    buttons = [act(policy, raker(tick / 10))[1] for tick in range(5)]
    assert DASH not in buttons[:2] and DASH in buttons[2:]


def test_a_chain_broken_off_is_over():
    policy = HeuristicPolicy()
    for tick in range(10):
        act(policy, raker(tick / 10, x=300))
    for _ in range(7):  # stunned in the third strike: no pose, and the last strike gets older
        act(policy, raker(x=300))
    assert not policy._raker_chains


def test_a_chain_first_seen_half_way():
    policy = HeuristicPolicy()
    act(policy, raker(0.82))
    (chain,), = [list(policy._raker_chains.values())]
    assert policy._game_now - chain.began == pytest.approx(0.82)


def test_a_dead_one_has_no_reach():
    policy = HeuristicPolicy()
    act(policy, raker(0.3), raker(x=900, ident=2))
    act(policy, raker(x=900, ident=2))
    assert not policy._raker_chains


def scene(*enemies, at=(0.0, 0.0), view=None, frames=2, **extra):
    return {"room": {"name": "B_Combat99", "depth": 20, "combat": True}, "hud": {}, "enemies": list(enemies),
            "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 100}, "elapsed_frames": frames,
            **({} if view is None else {"view": {"x": view, "y": 0, "halfWidth": 1066, "halfHeight": 600}}), **extra}


def run(policy, *enemies, **options):
    return tuple(map(int, policy.act(scene(*enemies, **options))))


@pytest.mark.parametrize("gone_at", [4, 9, 16])
def test_out_of_the_picture_it_stays_where_he_last_saw_it(gone_at):
    def chains(gone):
        policy, out = HeuristicPolicy(), []
        for tick in range(28):
            there = [raker(tick / 10, x=500 if tick < 3 else 900)] if tick < gone else []
            run(policy, *there, view=0 if tick < 3 else -1000)
            out.append([(chain.origin, chain.began) for chain in policy._raker_chains.values()])
        return out
    kept = chains(99)
    assert chains(gone_at) == kept  # whether it still has a row changes nothing (hard rule 5)
    assert {origin for row in kept for origin, _ in row} == {(500, 0)} and kept[23] and not kept[-1]


def test_back_in_the_picture_its_chain_still_runs():
    policy, kept = HeuristicPolicy(), []
    for tick in range(29):
        run(policy, raker(tick / 10, x=500), at=(0, 0), view=-1000 if 3 <= tick < 10 else 0)
        kept.append(bool(policy._raker_chains))
    assert kept[:25] == [True] * 25 and not kept[-1]
    policy = HeuristicPolicy()
    for tick in range(13):
        run(policy, raker(tick / 10, x=500), view=-1000 if 3 <= tick < 10 else 0)
    (chain,) = policy._raker_chains.values()
    assert policy._game_now - chain.began == pytest.approx(1.2)


def test_a_chain_that_began_out_of_view_is_timed_from_its_first_strike():
    policy = HeuristicPolicy()
    for tick in range(5):
        run(policy, raker(tick / 10, x=500), view=-1000 if tick < 4 else 0)
    (chain,) = policy._raker_chains.values()
    assert chain.late and policy._raker_zones([(150, 150, 0, raker(0.4) | {"windup": {
        "name": START, "ago": 0.0, "late": True}})], (0.0, 0.0))[1]  # it may strike at any moment
    run(policy, raker(0.52, x=500), view=0)
    (chain,) = policy._raker_chains.values()
    assert not chain.late and policy._game_now - chain.began == pytest.approx(0.52)


def test_one_whose_first_strike_he_missed_is_timed_from_its_next_pose():
    policy = HeuristicPolicy()
    for tick in range(9):
        run(policy, raker(tick / 10, x=500), view=-1000 if tick < 4 or tick in (5, 6) else 0)
    (chain,) = policy._raker_chains.values()
    assert not chain.late and policy._game_now - chain.began == pytest.approx(0.8)


def test_the_burning_that_lingers_on_dry_ground_does_not_hide_it():
    policy = HeuristicPolicy()
    policy._lava_bank_exit = True
    obs = scene(raker(0.2))
    obs["hero"]["lava"] = True
    policy.act(obs)
    assert any(isinstance(zone, _RakerZone) for zone in policy._lava_ranged)


def test_a_chain_started_again_is_timed_anew():
    policy = HeuristicPolicy()
    act(policy, raker(0.3))
    act(policy, raker(0.0))
    (chain,) = policy._raker_chains.values()
    assert chain.began == pytest.approx(policy._game_now)


def test_with_slow_decisions_each_strike_is_announced_in_one_of_them():
    for start in (0.0, 0.05, 0.1, 0.15, 0.2, 0.25):
        policy, clock, met = HeuristicPolicy(), start, False
        while clock < 0.45:
            run(policy, frames=6)
            urgent = policy._raker_zones([(60, 60, 0, raker(clock, x=60))], (0.0, 0.0))[1]
            met |= urgent
            clock += 0.3
        assert met, start


@pytest.fixture
def unmapped(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda room: None)


def beside(tick, x):
    return [raker(tick / 10, x=x), raker(tick / 10, x=-x, ident=2)]


def test_he_does_not_step_into_magma_for_it(unmapped):
    policy = HeuristicPolicy(infer_stalls=False)
    pools = [{"x": 0, "y": y, "age": 0} for y in (-140, 140)]
    for tick in range(5):
        move, button, _ = run(policy, *beside(tick, 320), **({"magmaLandings": pools} if not tick else {}))
        assert not policy._ranged_magma_check
        end = policy._lava_view.end((0, 0), move, 54) if move else (0, 0)
        assert button == DASH or not policy._lava_view.intervals((0, 0), end)


def test_he_leaves_a_pool_toward_it(unmapped):
    policy = HeuristicPolicy(infer_stalls=False)
    pool = {"magmaLandings": [{"x": 0, "y": 60, "age": 0}]}
    run(policy, *beside(0, 250), **pool)
    policy._magma_crossing = 7
    move, _, _ = run(policy, *beside(1, 250), **pool)
    assert move and policy._leaving_lava


def test_a_shot_comes_first(unmapped):
    policy = HeuristicPolicy(infer_stalls=False)
    run(policy, *beside(0, 355))
    action = run(policy, *beside(1, 355), shots=[{"kind": "bolt", "x": 0, "y": -230, "direction": 270, "age": 0.0}])
    assert policy._in_shot_lane and policy._raker_chains
    assert action[0] and abs(combat_direction(action[0] - 1)[0]) > 0.7
    # A strike that comes at once still counts, as far as it reaches.
    policy = HeuristicPolicy()
    run(policy, raker(0.35))
    (zone,), _ = policy._raker_zones([(150, 150, 0, raker(0.35))], (0.0, 0.0), pressed=True)
    assert zone.margin == _RAKER_HITS


def test_far_from_it_nothing_changes():
    policy, plain = HeuristicPolicy(), HeuristicPolicy()
    other = {"id": 9, "name": "BloodlessNaked", "x": 120.0, "y": 0.0, "angle": 180.0, "hpFrac": 1.0, "los": True}
    for tick in range(24):
        assert act(policy, raker(tick / 10, x=0, y=900), other) == act(plain, raker(x=0, y=900), other)
