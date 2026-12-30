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


def test_a_safe_hold_does_not_spend_athenas_call_while_dash_recharges():
    from test_call import policy as call_policy, scene

    policy = call_policy()
    obs = scene("Athena", 1, SUMMONER, room="B_Boss01", hp=20, y=293)
    policy.act(obs)
    policy._call = None
    policy._call_danger = False
    policy._dash_at = policy._game_now
    policy._dash_wait = 8
    assert not policy._protective_dash_ready
    policy._hydra_boulder = (0, 0), policy._game_now
    policy._lava_view = LavaView(obs)
    move, _ = policy._guard_hydra_boulder(obs, (0, 293), 3, IDLE, None)
    assert move == 0
    blow = policy._call_escape((0, 293), move)
    assert policy._call_press(obs, obs["hero"], (0, 293), move, False, blow) is None


def test_chooses_the_direction_that_stays_dry_for_a_long_hold(monkeypatch):
    policy = HeuristicPolicy()
    obs = fight()
    policy.act(obs)
    policy._hydra_boulder = (0, 0), policy._game_now
    policy._lava_view = LavaView(obs)
    monkeypatch.setattr(policy._lava_view, "intervals",
                        lambda start, end, **_: [(0.8, 1.0)] if end[1] > 320 else [])
    move, button = policy._guard_hydra_boulder(obs, (0, 180), 7, IDLE, None)
    assert (move, button) != (7, IDLE)
    assert move and LavaView.end((0, 180), move, 0.49 * 540)[1] <= 320


@pytest.mark.parametrize("age", [0.24, 0.28])
def test_a_long_decision_can_deliver_a_fresh_seen_release(age):
    policy = HeuristicPolicy()
    step(policy, (0, 0), SUMMONER | WINDUP)
    step(policy, (0, 0), SUMMONER | {"firedAgo": age}, frames=6)
    assert policy._hydra_boulder is not None
    assert policy._hydra_heads[1].slam < 0


@pytest.mark.parametrize("remembered", [False, True])
def test_unseen_release_does_not_start_a_boulder(monkeypatch, remembered):
    policy = HeuristicPolicy()
    step(policy, (0, 0), SUMMONER | WINDUP)
    if not remembered:
        monkeypatch.setattr(policy._cue_view, "lost_sight", lambda ident: ident == SUMMONER["id"])
    enemy = SUMMONER | {"firedAgo": 0.03, "lastSeen": remembered}
    policy._note_hydra_boulder((0, 0), enemy)
    assert policy._hydra_boulder is None


def test_a_cadence_match_keeps_the_slam_defence():
    policy = HeuristicPolicy()
    step(policy, (0, 0), SUMMONER | WINDUP)
    step(policy, (0, 0), SUMMONER | {"firedAgo": 0.01})
    first = policy._hydra_boulder
    for index in range(1, 15):
        step(policy, (0, 250), SUMMONER | {"firedAgo": 0.01 + 0.1 * index})
    step(policy, (0, 250), SUMMONER | {"firedAgo": 0.01})
    assert policy._hydra_boulder[1] > first[1] + 1.49
    assert policy._hydra_heads[1].slam > 0


def test_walks_at_once_from_idle_and_turns_back_an_inward_reflex():
    policy = HeuristicPolicy()
    obs = fight()
    policy.act(obs)
    policy._hydra_boulder = (0, 0), policy._game_now
    policy._lava_view = LavaView(obs)
    assert policy._guard_hydra_boulder(obs, (0, 0), 0, IDLE, None)[0] in (3, 7)
    policy.reflex_movement = True
    assert policy._guard_hydra_boulder(obs, (0, 120), 3, IDLE, None) == (7, IDLE)


def test_boulder_observation_precedes_combat_selection(monkeypatch):
    policy = HeuristicPolicy()
    monkeypatch.setattr(policy, "_choose", lambda *args: (0, IDLE, 0))
    step(policy, (0, 0), SUMMONER | WINDUP)
    step(policy, (0, 0), SUMMONER | {"firedAgo": 0.01})
    assert policy._hydra_boulder is not None


def test_a_short_dry_exit_requests_the_timed_island_walk(monkeypatch):
    policy = HeuristicPolicy()
    obs = fight()
    policy.act(obs)
    policy._hydra_boulder = (0, 0), policy._game_now - 0.3
    policy._lava_view = LavaView(obs)
    monkeypatch.setattr(policy._lava_view, "intervals",
                        lambda start, end, **_: [(0.8, 1.0)] if end[1] > 310 else [])
    assert policy._guard_hydra_boulder(obs, (0, 180), 7, IDLE, lambda move: move == 7) == (7, IDLE)
    assert policy.approach_pulse and policy.reflex_movement
    assert not policy.short_bank_pulse


def test_a_dart_dodge_keeps_its_dash_over_the_footprint():
    from test_dart_rows import act, row

    policy = HeuristicPolicy()
    head = SUMMONER | {"y": -440}
    step(policy, (0, -260), head | WINDUP)
    step(policy, (0, -260), head | {"firedAgo": 0.01})
    assert policy._hydra_boulder[0] == (0, -260)
    action = act(policy, row(-150, 0, 0), head=head | {"firedAgo": 0.52}, frames=10)
    assert action[:2] == (3, DASH)
    # The mark lasts one decision only.
    step(policy, (0, 0), head | {"firedAgo": 0.62})
    assert not policy._hydra_dart_dodge


def test_a_short_exit_in_time_beats_a_long_one_too_late(monkeypatch):
    policy = HeuristicPolicy()
    obs = fight()
    policy.act(obs)
    policy._hydra_boulder = (0, 0), policy._game_now - 0.3
    policy._lava_view = LavaView(obs)
    # Down, straight or slanting, leads out soon; sideways only in 264 units: too far for 0.34 s.
    monkeypatch.setattr(policy._lava_view, "intervals",
                        lambda start, end, **_: [(0.8, 1.0)] if end[1] > 290 else [])
    move, button = policy._guard_hydra_boulder(obs, (0, 180), 0, IDLE, None)
    assert move in (6, 7, 8) and button == IDLE and policy.approach_pulse


def test_outside_the_footprint_a_short_step_nearer_is_allowed():
    policy = HeuristicPolicy()
    obs = fight()
    policy.act(obs)
    policy._hydra_boulder = (0, 0), policy._game_now - 0.1
    policy._lava_view = LavaView(obs)
    # 270 units would end inside, 105 do not.
    assert policy._guard_hydra_boulder(obs, (0, 400), 3, IDLE, None) == (3, IDLE)
    assert policy.approach_pulse
    policy.approach_pulse = policy.reflex_movement = False
    assert policy._guard_hydra_boulder(obs, (0, 300), 3, IDLE, None) == (0, IDLE)
