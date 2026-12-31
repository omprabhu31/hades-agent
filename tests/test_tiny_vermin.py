"""Visible ram and burrow decisions from Styx (handoff 410)."""

import math

import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE, SPECIAL
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.tiny_vermin import ENEMY, RAM_CUE, ROOM, TinyVermin


def scene(hero, rat, *, age=None, name=ENEMY, depth=60, view=None):
    enemy = {"name": name, "id": 2, "x": rat[0], "y": rat[1], "angle": 282,
             "boss": True, "los": True}
    if age is not None:
        enemy["windup"] = {"name": RAM_CUE, "kind": "effect", "ago": age}
    x, y = hero
    vx, vy = hero if view is None else view
    return {"room": {"name": ROOM, "depth": depth, "combat": True}, "elapsed_frames": 2,
            "hero": {"x": x, "y": y, "angle": 102, "weapon": "SwordWeapon"},
            "view": {"x": vx, "y": vy, "halfWidth": 1129, "halfHeight": 635},
            "enemies": [enemy]}


@pytest.fixture
def policy(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)
    return HeuristicPolicy(infer_stalls=False)


def test_reserves_dash_past_disappearance_of_ram_cue(policy):
    # live151's first completed ram. The hit was at 1.717 s.
    hero = (7291.3, 9076.8)
    rat = (7217.6, 8779.7)
    for frame in range(18):
        age = frame * policy.frame_seconds * 2
        move, button, _ = policy.act(scene(hero, rat, age=age if frame < 12 else None))
        if button == DASH:
            break
    assert frame >= 14
    assert button == DASH and move
    assert policy._vermin_dash == "ram"
    assert policy._dash_through
    assert not policy._vermin.reserve_dash
    assert 0.05 <= 1.717 - age <= 0.29


@pytest.mark.parametrize("button", (ATTACK, SPECIAL, CAST))
def test_allows_early_weapon_but_releases_it_before_the_dash(policy, monkeypatch, button):
    monkeypatch.setattr(policy, "_choose_combat", lambda *args, **kwargs: (0, button, 0))
    hero, rat = (0, 0), (300, 0)
    assert policy.act(scene(hero, rat, age=0))[1] == button
    for frame in range(1, 13):
        action = policy.act(scene(hero, rat, age=frame * 0.1))
    assert action[1] == IDLE


def test_other_enemy_with_same_cue_still_dodges_immediately(policy):
    action = policy.act(scene((0, 0), (290, 0), age=0, name="Crawler"))
    assert action[1] == DASH
    assert not policy._vermin.reserve_dash


def test_walks_out_at_recorded_burrow_jump_and_holds_outside(policy):
    # live151 at 23.20 and 23.25 s, rounded to the bridge's precision.
    hero, old, emerged = (7370, 9082), (7014, 8910), (7598, 8969)
    policy.act(scene(hero, old))
    move, button, _ = policy.act(scene(hero, emerged))
    assert move and button == IDLE
    dx, dy = combat_direction(move - 1)
    assert math.dist((hero[0] + dx * 55, hero[1] + dy * 55), emerged) > math.dist(hero, emerged)
    outside = (7150, 9082)
    assert tuple(policy.act(scene(outside, emerged))[:2]) == (0, IDLE)


def test_out_of_view_coordinates_cannot_start_a_wave(policy):
    hero = (0, 0)
    policy.act(scene(hero, (-1500, 0)))
    policy.act(scene(hero, (200, 0)))
    assert policy._vermin.wave is None


def test_room_visit_change_clears_the_ram_and_jump_history(policy):
    hero = (0, 0)
    policy.act(scene(hero, (300, 0), age=0))
    assert policy._vermin.reserve_dash
    policy.act(scene(hero, (-200, 0), depth=61))
    assert not policy._vermin.reserve_dash
    assert policy._vermin.wave is None


BURROW = (7370, 9082), (7014, 8910), (7598, 8969)  # live151 at 23.20 and 23.25 s


def test_a_short_jump_on_a_slow_decision_is_seen_after_a_stand():
    # live151 at 43.77 and 46.84 s: 229 units, both hit him.
    for gap in (0.1, 0.115, 0.15, 0.17):
        tracker = TinyVermin()
        rat = {"id": 2, "x": 0, "y": 0}
        for step in range(5):
            tracker.observe(step * 0.1, (300, 0), rat)
        tracker.observe(0.4 + gap, (300, 0), {**rat, "x": 229})
        assert tracker.wave is not None, gap


def test_a_run_is_no_jump():
    tracker = TinyVermin()
    for step in range(8):  # as fast as a ram, its cue unseen
        tracker.observe(step * 0.12, (300, 0), {"id": 2, "x": step * 220, "y": 0})
        assert tracker.wave is None


def test_poisoned_he_still_dashes_through_the_ram(policy):
    hero, rat = (7291.3, 9076.8), (7217.6, 8779.7)
    for frame in range(18):
        age = frame * policy.frame_seconds * 2
        row = scene(hero, rat, age=age if frame < 12 else None)
        row["hero"]["poisoned"] = True
        if policy.act(row)[1] == DASH:
            break
    assert 0.05 <= 1.717 - age <= 0.29


def test_outside_the_circle_he_fights_on_but_does_not_go_back_in(policy, monkeypatch):
    hero, old, emerged = BURROW
    policy.act(scene(hero, old))
    policy.act(scene(hero, emerged))
    outside, wanted = (7150, 9082), []
    monkeypatch.setattr(policy, "_choose_combat", lambda *args, **kwargs: wanted[-1])
    for action, sent in (((5, IDLE, 4), (5, IDLE)),  # away from it
                         ((1, IDLE, 0), (0, IDLE)),  # back in
                         ((0, ATTACK, 4), (0, ATTACK)),  # a swing the other way
                         ((0, ATTACK, 0), (0, IDLE)),
                         ((1, DASH, 0), (0, IDLE))):
        wanted.append(action)
        assert tuple(policy.act(scene(outside, emerged))[:2]) == sent, action


def test_the_circle_ends_soon_after_the_burst():
    tracker = TinyVermin()
    tracker.observe(0.0, (300, 0), {"id": 2, "x": 0, "y": 0})
    tracker.observe(0.1, (300, 0), {"id": 2, "x": 500, "y": 0})
    assert tracker.wave
    tracker.observe(0.2, (300, 0), {"id": 2, "x": 500, "y": 0, "firedAgo": 0.4})
    assert tracker.wave  # an older shot
    # live151 at 12.85 s: first shot 1.10 s after the jump, the hit at 1.37 s.
    tracker.observe(1.25, (300, 0), {"id": 2, "x": 500, "y": 0, "firedAgo": 0.05})
    tracker.observe(1.47, (300, 0), {"id": 2, "x": 500, "y": 0, "firedAgo": 0.0})
    assert tracker.wave
    tracker.observe(1.0 + 0.56, (300, 0), {"id": 2, "x": 500, "y": 0})
    assert tracker.wave is None


def test_a_short_walk_does_not_stand_in_for_the_dash_through_the_wave(policy):
    hero, old, emerged = BURROW
    policy.act(scene(hero, old))
    policy.act(scene(hero, emerged))
    policy._game_now = policy._vermin.wave[0] + 0.70
    short = 5, IDLE, 4

    def escape():
        return policy._vermin_escape(scene(hero, emerged), hero, 0, [], [], False,
                                     lambda *args, **kwargs: short, lambda *args, **kwargs: None)

    policy._previous_button = IDLE
    assert escape()[1] == DASH and policy._vermin_dash == "wave"
    policy._safe_dash = lambda *args, **kwargs: 0
    assert escape() == short  # no safe dash: rather the walk than nothing


def test_a_dash_that_was_never_sent_is_ordered_again(policy):
    hero, rat = (7291.3, 9076.8), (7217.6, 8779.7)
    for frame in range(18):
        age = frame * policy.frame_seconds * 2
        if policy.act(scene(hero, rat, age=age if frame < 12 else None))[1] == DASH:
            break
    assert policy._vermin.ram.spent
    policy.note_applied_button(IDLE)
    assert policy._vermin.reserve_dash and not policy._dash_wait
    assert policy.act(scene(hero, (7252, 8955)))[1] == DASH  # he comes on


def test_without_a_camera_picture_the_common_dodge_stays(policy):
    row = scene((0, 0), (290, 0), age=0)
    del row["view"]
    assert policy.act(row)[1] == DASH


def test_no_dash_after_the_last_blow():
    tracker = TinyVermin()
    tracker.observe(0.0, (300, 0), {"id": 2, "x": 0, "y": 0})
    tracker.observe(0.1, (300, 0), {"id": 2, "x": 500, "y": 0})
    tracker.observe(1.0, (300, 0), {"id": 2, "x": 500, "y": 0, "firedAgo": 0.0})
    assert tracker.wave_due(1.1, (300, 0), 0.106)
    assert not tracker.wave_due(1.3, (300, 0), 0.106)
