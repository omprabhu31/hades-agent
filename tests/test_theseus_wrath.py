"""Theseus' Wrath: out from under his god's strikes (handoff 274)."""
import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy
from agent.policy.wrath import EVERY, FUSE, POSE, SPELL, Wrath

VISIT = ("C_Boss01", 36)
CASTING = {"windup": {"name": POSE, "ago": 0.1}}


def begun(place=(0.0, 0.0), stand=1.0):
    """A spell seen to start at 0 s, with the hero standing for `stand` seconds after the pose."""
    wrath = Wrath()
    wrath.observe(VISIT, 0.0, place, 100, CASTING)
    for k in range(1, round(stand / 0.1) + 1):
        wrath.observe(VISIT, 0.1 * k, place, 100, {})
    return wrath


def run(move, start=(0.0, 0.0), speed=540.0):
    dx, dy = combat_direction(move - 1)
    return lambda at: (start[0] + dx * speed * at, start[1] + dy * speed * at)


def test_the_pose_starts_it_and_it_ends():
    wrath = begun()
    assert wrath.live(1.0) and wrath.live(SPELL + FUSE - 0.01) and not wrath.live(SPELL + FUSE + 0.01)
    assert not Wrath().live(0.0)


def test_one_who_stands_is_struck_and_one_who_runs_on_is_not():
    standing = begun(stand=0.5)
    assert standing.strikes(0.5, lambda at: (0.0, 0.0), 1.3) >= 6
    wrath = Wrath()
    way = run(1)
    wrath.observe(VISIT, 0.0, way(0.0), 100, CASTING)
    for k in range(1, 11):
        wrath.observe(VISIT, 0.1 * k, way(0.1 * k), 100, {})
    assert wrath.strikes(1.0, run(1, way(1.0)), 1.3) == 0
    assert wrath.strikes(1.0, run(5, way(1.0)), 1.3) > 0  # back over his own marks


def test_a_dash_covers_the_bursts_within_it():
    wrath = begun(stand=1.0)
    still = wrath.strikes(1.0, lambda at: (0.0, 0.0), 0.3)
    assert wrath.strikes(1.0, lambda at: (0.0, 0.0), 0.3, (0.0, 0.3)) == 0 < still


def ticks(*losses, every=0.15, bar=0.5):
    wrath, hp = Wrath(), 100
    wrath.observe(VISIT, -0.1, (0, 0), hp, {"id": 1, "hpFrac": bar})
    wrath.observe(VISIT, 0.0, (0, 0), hp, None)
    for k, loss in enumerate(losses, 1):
        hp -= loss
        wrath.observe(VISIT, k * every, (0, 0), hp, None)
    return wrath.live(len(losses) * every)


def test_in_view_only_the_pose_counts():
    """Two hits of his spin take the same as well (live117)."""
    wrath = Wrath()
    for k, hp in enumerate((100, 83, 66)):
        wrath.observe(VISIT, 0.2 * k, (0, 0), hp, {"id": 1})
    assert not wrath.live(0.4)


@pytest.mark.parametrize("between", (50, None))
def test_a_loss_before_a_death_defiance_or_a_hidden_bar_is_forgotten(between):
    wrath = Wrath()
    for k, hp in enumerate((30, 20, between, 40 if between else 20, 30 if between is None else 40)):
        wrath.observe(VISIT, 0.05 * k, (0, 0), hp, None)
    assert not wrath.live(0.2)


def test_the_last_marks_of_a_spell_start_no_other():
    wrath = begun(stand=0.1)
    for t, hp in ((SPELL + 0.1, 90), (SPELL + 0.3, 80), (SPELL + FUSE + 0.2, 70), (SPELL + FUSE + 0.4, 60)):
        wrath.observe(VISIT, t, (0, 0), hp, None)
    assert not wrath.live(SPELL + FUSE + 0.4)


def test_begun_out_of_sight_two_equal_ticks_tell():
    assert ticks(10, 10) and ticks(10, 0, 10)
    assert not ticks(10) and not ticks(10, 20) and not ticks(10, 10, every=0.5)
    assert not ticks(-10, -10)  # healing


def test_before_his_bar_is_half_empty_two_equal_losses_tell_nothing():
    """Two of Asterius' blows with Theseus out of the picture (live131, handoff 338)."""
    assert not ticks(10, 10, bar=0.94) and not ticks(10, 10, bar=None)
    assert ticks(10, 10, bar=0.52)  # he may have lost the rest out of view


def test_another_fight_starts_anew():
    wrath = begun()
    wrath.observe(("C_Boss01", 35), 1.1, (0, 0), 100, {})
    assert not wrath.live(1.1)


def stadium(t, x=0.0, y=0.0, hp=100, **theseus):
    return {"room": {"name": "C_Boss01", "depth": 36, "combat": True, "biome": "Elysium"}, "screen": "InGameUI",
            "hud": True, "hero": {"x": x, "y": y, "angle": 0, "hp": hp, "maxHp": 100, "castAmmo": 0, "traits": []},
            "enemies": [{"id": 1, "name": "Theseus", "x": 500.0, "y": 0.0, "los": True, "hpFrac": 0.45, "angle": 180,
                         **theseus},
                        {"id": 2, "name": "Minotaur", "x": 150.0, "y": 0.0, "los": True, "hpFrac": 0.45, "angle": 180}],
            "doors": [], "traps": [], "breakables": [], "elapsed_frames": 2,
            "view": {"x": x, "y": y, "halfWidth": 1199, "halfHeight": 674}, "camera": {"time": t}}


def fight(cast, steps=14):
    policy, x, y, out = HeuristicPolicy(), 0.0, 0.0, []
    for k in range(steps):
        pose = {"windup": {"kind": "pose", "name": POSE, "ago": 0.1 * k}} if cast and k < 4 else {}
        move, button, _ = map(int, policy.act(stadium(0.1 * k, x, y, **pose)))
        policy.note_applied_movement(move)
        policy.note_applied_button(button)
        if move and button in (IDLE, DASH):
            dx, dy = combat_direction(move - 1)
            x, y = x + 54 * dx, y + 54 * dy
        out.append((move, button))
    return out, (x, y)


def test_he_leaves_the_marks_instead_of_swinging_on():
    still, _ = fight(False)
    away, _ = fight(True)
    assert any(button == ATTACK for _, button in still)
    assert sum(move > 0 for move, _ in away[6:]) > sum(move > 0 for move, _ in still[6:])


@pytest.mark.parametrize("hud", (True, False))
def test_a_hidden_bar_tells_nothing(hud):
    policy = HeuristicPolicy()
    for k, hp in enumerate((100, 90, 80)):
        obs = {**stadium(0.1 * k, hp=hp), "hud": hud}
        if k:  # seen at first, with his bar half empty, then out of the picture
            obs["enemies"][0].update(x=3000.0)
        policy.act(obs)
    assert policy._wrath.live(policy._game_now) is hud


def test_a_way_into_another_attack_weighs_as_much_as_the_strikes():
    class Marks:
        def strikes(self, now, way, until, shielded=None):
            return 2 if abs(way(0.4)[0]) < 60 else 0  # he has to go east or west

    for closed, ways in (({1, 2, 8}, {4, 5, 6}), ({4, 5, 6}, {1, 2, 8})):
        policy = HeuristicPolicy()
        policy.act(stadium(0.0))
        move, button = policy._out_of_marks(stadium(0.0), (0.0, 0.0), 0, IDLE, Marks(), 9, 3,
                                            lambda move: move not in closed)
        assert move in ways and button == IDLE


def test_the_walk_out_of_another_attack_goes_on_unless_it_costs_more():
    class Marks:
        def __init__(self, cost):
            self.cost = cost

        def strikes(self, now, way, until, shielded=None):
            return self.cost if way(0.4)[0] > 0 else 0  # all of them east of him

    for cost, kept in ((2, True), (3, False)):
        policy = HeuristicPolicy()
        policy.act(stadium(0.0))
        policy.reflex_movement, policy._following_approach = True, False
        result = policy._out_of_marks(stadium(0.0), (0.0, 0.0), 1, IDLE, Marks(cost), 9, 3)
        assert (result == (1, IDLE)) is kept


@pytest.mark.parametrize("move", range(1, 9))
def test_a_way_that_costs_nothing_is_kept(move):
    policy = HeuristicPolicy()
    policy.act(stadium(0.0))
    assert policy._out_of_marks(stadium(0.0), (0.0, 0.0), move, IDLE, policy._wrath, 2, 3) == (move, IDLE)
    assert policy._out_of_marks(stadium(0.0), (0.0, 0.0), move, DASH, policy._wrath, 2, 3) == (move, DASH)
    assert EVERY < FUSE
