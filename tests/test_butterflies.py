"""A Soul Catcher's butterflies, reckoned from the cast he saw (handoff 307)."""
import math

import numpy as np
import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy
from agent.policy import butterflies as module
from agent.policy.butterflies import Butterflies

WAYS = {choice: combat_direction(choice - 1) for choice in range(1, 9)}
KEY = (7, "FlurrySpawner")


def cast(place=(600.0, 0.0), him=(0.0, 0.0), after=2.0, elite=False, step=0.1):
    """The swarm `after` seconds from a cast at `place` that faces him, who stands at `him`."""
    swarm = Butterflies()
    swarm.advance(10.0, him)
    swarm.observe(KEY, 10.0, place, math.atan2(place[1] - him[1], him[0] - place[0]), 0.0, elite)
    for index in range(round(after / step) + 1):
        swarm.advance(10.0 + index * step, him)
    return swarm


def open_way(choice, far, dash):
    return True


def test_a_cast_lets_eighteen_go_one_after_another():
    def gone(after, elite=False):
        return len(cast(place=(3000.0, 0.0), after=after, elite=elite)._at) / module._PARTS

    assert gone(0.0) == 1
    assert gone(1.0) == 5
    assert gone(1.0, elite=True) == 11
    assert gone(6.0) == 18


def test_they_leave_to_both_sides_of_its_facing(monkeypatch):
    monkeypatch.setattr(module, "TURN", 0.0)
    way = cast(place=(3000.0, 0.0), after=5.0)._way
    degrees = np.degrees(np.arctan2(way[:, 1], -way[:, 0]))
    assert degrees.min() < -70 and degrees.max() > 70 and np.abs(degrees).max() <= 85.001


def test_they_come_round_to_him_by_fifty_degrees_a_second():
    first = cast(place=(3000.0, 0.0), after=0.0)
    second = cast(place=(3000.0, 0.0), after=0.2)
    turned = np.degrees(np.arccos(np.clip((first._way * second._way[:len(first._way)]).sum(axis=1), -1, 1)))
    assert turned.max() == pytest.approx(10.0, abs=0.1)
    late = cast(place=(3000.0, 0.0), after=6.0)
    old = late._dies < late._dies.min() + 1
    assert np.degrees(np.abs(np.arctan2(late._way[old, 1], -late._way[old, 0]))).max() < 5


def test_a_second_look_at_one_cast_is_no_second_cast():
    swarm = cast(place=(3000.0, 0.0), after=1.0)
    swarm.observe(KEY, 11.0, (3000.0, 0.0), 0.0, 1.0, False)
    swarm.advance(11.0, (0.0, 0.0))
    assert len(swarm._at) == 5 * module._PARTS
    swarm.observe(KEY, 17.0, (3000.0, 0.0), math.pi, 0.02, False)
    swarm.advance(17.0, (0.0, 0.0))
    assert len(swarm._at) == 6 * module._PARTS  # the last cast had stopped at the fifth


def test_they_die_with_their_catcher_and_of_age():
    swarm = cast()
    assert swarm.near((0.0, 0.0))
    swarm.dead(KEY)
    assert not swarm.near((0.0, 0.0)) and not swarm.keys()
    swarm = cast(place=(9000.0, 0.0), after=5.0)
    swarm.advance(15.9, (0.0, 0.0))
    assert len(swarm._at) == 18 * module._PARTS
    swarm.advance(26.0, (0.0, 0.0))
    assert len(swarm._at) < 18 * module._PARTS


def test_one_that_touched_him_is_spent_unless_he_dashed():
    def left(seconds):
        swarm = cast(place=(3000.0, 0.0), after=0.0)
        swarm._casts.clear()  # only the first one, about 60 units from him
        swarm._at = np.full_like(swarm._at, 60.0) * (1.0, 0.0)
        swarm.advance(10.0 + seconds, (120.0, 0.0))
        return len(swarm._at)

    assert left(0.25) == 0                # he walked 120 units right through it
    assert left(0.1) == module._PARTS     # he dashed


def test_a_cast_upwards_flies_upwards(monkeypatch):
    monkeypatch.setattr(module, "TURN", 0.0)
    swarm = cast(place=(0.0, 3000.0), him=(0.0, 0.0), after=5.0)  # it stands below him; y grows downwards
    assert (swarm._way[:, 1] < 0.1).all() and swarm._at[:, 1].max() <= 3000.0


def test_he_leaves_a_swarm_that_comes_at_him():
    swarm = cast(place=(500.0, 0.0), after=2.2)
    stands, runs = swarm.expected([np.zeros((9, 2)), np.c_[-module._TIMES * 540, np.zeros(9)]])
    assert stands > 0.5 > runs
    found = swarm.step((0.0, 0.0), WAYS, 0, False, (0.0, 0.0), open_way, None)
    assert found is not None and WAYS[found[0]][0] < 0.5 and found[1] is False


def test_no_step_without_a_swarm_near_or_for_little():
    assert cast(place=(2500.0, 0.0), after=1.0).step((0.0, 0.0), WAYS, 0, False, (0.0, 0.0), open_way, None) is None
    swarm = cast(place=(500.0, 0.0), after=2.2)
    away = min(WAYS, key=lambda choice: WAYS[choice][0])
    assert swarm.step((0.0, 0.0), WAYS, away, False, WAYS[away], open_way, None) is None


def test_his_goal_alone_is_no_reason_for_another_step():
    swarm = cast(place=(900.0, 0.0), after=2.2)
    assert 0.0 < float(swarm.expected([np.zeros((9, 2)) + (-150.0, 0.0)])[0]) + 0.01 < module.GAIN
    assert swarm.step((-150.0, 0.0), WAYS, 0, False, (0.0, -1.0), open_way, None) is None


def test_a_closed_way_is_not_taken():
    swarm = cast(place=(500.0, 0.0), after=2.2)
    first = swarm.step((0.0, 0.0), WAYS, 0, False, (0.0, 0.0), open_way, None)[0]
    second = swarm.step((0.0, 0.0), WAYS, 0, False, (0.0, 0.0), lambda choice, far, dash: choice != first, None)
    assert second is None or second[0] != first
    assert swarm.step((0.0, 0.0), WAYS, 0, False, (0.0, 0.0), lambda choice, far, dash: False, None) is None


def test_a_swing_is_kept_for_a_few_and_given_up_for_many(monkeypatch):
    swarm = cast(place=(500.0, 0.0), after=2.2)
    alone = float(swarm.expected([np.zeros((9, 2))])[0])
    monkeypatch.setattr(module, "SWING_GAIN", alone + 0.01)
    assert swarm.step((0.0, 0.0), WAYS, 0, True, (0.0, 0.0), open_way, None) is None
    monkeypatch.setattr(module, "SWING_GAIN", alone / 2)
    assert swarm.step((0.0, 0.0), WAYS, 0, True, (0.0, 0.0), open_way, None) is not None


def test_a_dash_through_when_no_walk_helps(monkeypatch):
    swarm = cast(place=(500.0, 0.0), after=2.2)
    monkeypatch.setattr(module, "DASH_FROM", 0.3)
    monkeypatch.setattr(module, "DASH_GAIN", 0.2)
    only_dash = swarm.step((0.0, 0.0), WAYS, 0, False, (0.0, 0.0), lambda choice, far, dash: dash, 300.0)
    assert only_dash is not None and only_dash[1] is True


def policy_after(rows, him=(0.0, 0.0), room="C_Combat06", button=None, looks=24):
    policy = HeuristicPolicy()
    policy._choose_combat = lambda *args, **kwargs: (0, IDLE if button is None else button, 1)
    for index in range(looks):
        obs = {"room": {"name": room, "depth": 30, "combat": True}, "enemies": [row(index * 0.1) for row in rows if row(index * 0.1)],
               "hero": {"x": him[0], "y": him[1], "angle": 0, "hp": 200, "maxHp": 200, "castAmmo": 0, "traits": [],
                        "weapon": "SwordWeapon"},
               "view": {"x": him[0], "y": him[1], "halfWidth": 1199, "halfHeight": 674}, "elapsed_frames": 6, "pickups": []}
        action = tuple(map(int, policy.act(obs)))
    return policy, action


def catcher(until=99.0, **more):
    def row(when):
        if when >= until:
            return None
        return {"id": 7, "name": "FlurrySpawner", "x": 500.0, "y": 0.0, "angle": 180.0, "los": True, "hpFrac": 1.0,
                **({"firedAgo": round(when, 2)} if when < 2 else {}), **more}
    return row


def test_the_policy_walks_out_of_the_swarm():
    policy, action = policy_after([catcher()])
    assert policy._butterflies.near((0.0, 0.0))
    assert action[0] != 0 and action[1] in (IDLE, DASH)
    assert combat_direction(action[0] - 1)[0] < 0.8


def test_the_policy_forgets_them_when_the_catcher_falls():
    shade = lambda when: {"id": 1, "name": "ShadeSwordUnit", "x": -900.0, "y": 0.0, "angle": 0.0, "los": True, "hpFrac": 1.0}
    assert policy_after([catcher(), shade])[0]._butterflies.near((0.0, 0.0))
    assert not policy_after([catcher(until=2.0), shade])[0]._butterflies.near((0.0, 0.0))


def test_the_mini_boss_casts_faster():
    ordinary, elite = catcher(), catcher(name="FlurrySpawnerElite")
    # Far off, so that none has touched him yet.
    far = lambda row: lambda when: {**row(when), "x": 1000.0}
    assert len(policy_after([far(elite)], looks=9)[0]._butterflies._at) > len(policy_after([far(ordinary)], looks=9)[0]._butterflies._at)


def test_a_cast_he_did_not_see_brings_no_swarm():
    policy, _ = policy_after([catcher(lastSeen=0.5)])
    assert not policy._butterflies.near((0.0, 0.0))


def test_a_cast_of_his_own_is_kept():
    policy, _ = policy_after([catcher()])
    assert policy._butterfly_step((3, CAST, 1), {"hero": {}}, (0.0, 0.0), [], []) == (3, CAST, 1)


def test_the_swarm_is_gone_in_the_next_room():
    policy, _ = policy_after([catcher()])
    row = catcher()(5.0)
    policy.act({"room": {"name": "C_Combat05", "depth": 31, "combat": True}, "enemies": [row],
                "hero": {"x": 0.0, "y": 0.0, "angle": 0, "hp": 200, "maxHp": 200, "traits": [], "weapon": "SwordWeapon"},
                "elapsed_frames": 6})
    assert not policy._butterflies.near((0.0, 0.0))
