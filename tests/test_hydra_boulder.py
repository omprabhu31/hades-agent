"""Aimed boulders in the Summoner variant of the Bone Hydra fight."""
import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import LavaView
from agent.policy import HeuristicPolicy
from test_hydra import MAIN, ROAR, fight, step


SUMMONER = MAIN | {"name": "HydraHeadImmortalSummoner", "hpFrac": 0.26}
WINDUP = {"windup": {"name": ROAR, "ago": 0.90}}


def test_a_boulder_uses_the_hero_at_release_and_does_not_trigger_a_slam():
    policy = HeuristicPolicy()
    step(policy, (0, 0), SUMMONER | WINDUP)
    assert step(policy, (0, 60), SUMMONER | {"firedAgo": 0.05})[1] != DASH
    origin, _ = policy._hydra_boulder
    assert origin[0] == 0 and 20 < origin[1] < 40
    assert policy._hydra_heads[1].slam < 0


def test_walks_clear_then_keeps_the_footprint_closed_until_impact():
    policy = HeuristicPolicy()
    step(policy, (0, 0), SUMMONER | WINDUP)
    step(policy, (0, 0), SUMMONER | {"firedAgo": 0.01})
    # The first walk is already due if he has stood for half a second.
    for age in (0.11, 0.21, 0.31, 0.41):
        move, button, _ = step(policy, (0, 0), SUMMONER | {"firedAgo": age})
    assert move in (3, 7) and button in (IDLE, DASH)
    obs = fight()
    policy._lava_view = LavaView(obs)
    policy.reflex_movement = False
    assert policy._guard_hydra_boulder(obs, (0, 250), 3, ATTACK, None) == (0, ATTACK)
    policy._game_now += 1.03
    assert policy._guard_hydra_boulder(obs, (0, 250), 3, ATTACK, None) == (3, ATTACK)


@pytest.mark.parametrize("name", ["HydraHeadImmortalWavemaker", "HydraHeadImmortal", "HydraHeadWavemaker"])
def test_the_shared_pose_does_not_start_a_boulder_for_other_heads(name):
    policy = HeuristicPolicy()
    head = SUMMONER | {"name": name}
    step(policy, (0, 0), head | WINDUP)
    step(policy, (0, 0), head | {"firedAgo": 0.01})
    assert policy._hydra_boulder is None


def test_opening_phase_slam_at_repeat_cadence_still_gets_its_slam_model():
    policy = HeuristicPolicy()
    head = SUMMONER | {"hpFrac": 0.9}
    step(policy, (0, 0), head | WINDUP)
    step(policy, (0, 0), head | {"firedAgo": 0.01})
    rock = policy._hydra_boulder
    for index in range(1, 12):
        step(policy, (0, 0), head | {"firedAgo": 0.01 + 0.1 * index})
    step(policy, (0, 0), head | {"firedAgo": 0.01})
    assert policy._hydra_boulder is rock
    assert policy._hydra_heads[1].slam > 0


def test_late_volley_uses_a_new_centre_for_each_visible_release():
    policy = HeuristicPolicy()
    step(policy, (0, 0), SUMMONER | WINDUP)
    step(policy, (0, 0), SUMMONER | {"firedAgo": 0.01})
    first = policy._hydra_boulder
    for index in range(1, 12):
        step(policy, (0, 250), SUMMONER | {"firedAgo": 0.01 + 0.1 * index})
    step(policy, (0, 250), SUMMONER | {"firedAgo": 0.01})
    assert policy._hydra_boulder[0] == (0, 250)
    assert policy._hydra_boulder[1] > first[1] + 1.18
    policy.act(fight() | {"room": {"name": "B_PostBoss01", "depth": 25}})
    assert policy._hydra_boulder is None


def test_dry_guard_respects_other_escapes_and_does_not_walk_into_lava(monkeypatch):
    policy = HeuristicPolicy()
    obs = fight()
    policy.act(obs)
    policy._hydra_boulder = (0, 0), 0
    policy._game_now = 0.4
    policy._lava_view = LavaView(obs)
    monkeypatch.setattr(policy._lava_view, "intervals",
                        lambda start, end, **_: [(0.5, 1.0)] if end != start else [])
    assert policy._guard_hydra_boulder(obs, (0, 0), 0, ATTACK, None) == (0, ATTACK)
    policy._leaving_lava = True
    assert policy._guard_hydra_boulder(obs, (0, 250), 3, IDLE, None) == (3, IDLE)
