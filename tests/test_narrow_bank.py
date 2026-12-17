"""Leave a dry strip narrower than the usual pulse check (handoff 112)."""

import math
import os
from pathlib import Path

import pytest

from agent.env import navigation
from agent.env.actions import ATTACK, CAST, DASH
from agent.env.combat import bank_pulse_reach
from agent.macro import planner
from agent.policy import HeuristicPolicy, UnstickPolicy

DOORS = [{"id": 543985, "x": 2080.9, "y": 6600.2},
         {"id": 543989, "x": 2377.8, "y": 7174.7}]


@pytest.fixture
def strip(monkeypatch):
    """The live078 B_Combat02 stall: frame 50701."""
    runtime = Path(os.environ.get("HADES_TEST_RUNTIME", planner.GEOMETRY_DIR.parent))
    grid = planner.load("B_Combat02", runtime / "geometry")
    if grid is None:
        pytest.skip("requires B_Combat02 geometry")
    monkeypatch.setattr(planner, "load", lambda room: grid)
    obs = {
        "room": {"name": "B_Combat02", "depth": 17, "combat": True},
        "hero": {"x": 4995.3, "y": 7269.3, "angle": 270, "castAmmo": 3}, "hud": True,
        "doors": DOORS, "breakables": [],
        "enemies": [{"id": 5, "name": "BloodlessNaked", "x": 3755, "y": 8002, "hpFrac": 1.0},
                    {"id": 4, "name": "BloodlessNaked", "x": 3790, "y": 7743, "hpFrac": 1.0}],
        "elapsed_frames": 7,
    }
    aligned, mirror = grid.alignment(obs["doors"], breakables=())
    assert aligned and mirror is not None
    return obs, grid, navigation.LavaView(obs, grid, mirror)


def play(strip, stride, decisions):
    """Walk the policy through env and navigator checks; enemies stand still."""
    obs, grid, view = strip
    full = bank_pulse_reach(1.0)
    policy, navigator = UnstickPolicy(HeuristicPolicy()), navigation.Navigator({}, {})
    policy.configure_bank_pulses(full)
    hero, narrow, wet = obs["hero"], 0, 0
    for step in range(1, decisions + 1):
        start = hero["x"], hero["y"]
        action = policy.act(obs)
        guard = min(full, policy.bank_pulse_guard) if policy.short_bank_pulse else None
        move, button, _ = map(int, navigator.adjust(
            action, obs, frame=7 * step, paused=policy.reflex_movement,
            approach_pulse=policy.approach_pulse, bank_guard=guard))
        policy.note_applied_movement(move)
        if int(action[1]) != button:
            policy.note_applied_button(button)
        narrow += guard == navigation.NARROW_BANK_GUARD
        if button == CAST:
            hero["castAmmo"] -= 1
        if button == DASH and move:
            end = view.end(start, move, planner.LAVA_DASH_DISTANCE)
        elif move:
            end = view.end(start, move, min(stride, guard) if guard else 50)
        else:
            end = start
        if move:
            hero.update(x=end[0], y=end[1], angle=(move - 1) * 45)
        wet += bool(view.intervals(end, end))
        if button == ATTACK and min(math.dist(end, (e["x"], e["y"])) for e in obs["enemies"]) <= policy.base.config.attack_range:
            return step, narrow, wet
    return None, narrow, wet


def test_every_heading_is_refused_under_the_full_check(strip):
    obs, _, view = strip
    here = obs["hero"]["x"], obs["hero"]["y"]

    def open_headings(guard):
        ends = {move: view.end(here, move, guard) for move in range(1, 9)}
        return [move for move, end in ends.items()
                if view.terrain_clear(here, end) and view.walk_clear(here, end, end)]

    assert not open_headings(bank_pulse_reach(1.0))
    assert 7 in open_headings(navigation.NARROW_BANK_GUARD)


@pytest.mark.parametrize("stride", [18, 23])
def test_hero_leaves_the_strip_and_reaches_the_enemies(strip, stride):
    reached, narrow, wet = play(strip, stride, 700)
    assert reached and narrow and not wet


def test_wide_check_returns_once_an_enemy_is_hurt(strip):
    obs, _, _ = strip
    policy = HeuristicPolicy(infer_stalls=False)
    policy.configure_bank_pulses(bank_pulse_reach(1.0))
    for _ in range(navigation.NARROW_BANK_IDLE_DECISIONS):
        assert policy.bank_pulse_guard == bank_pulse_reach(1.0)
        policy.act(obs)
    policy.act(obs)
    policy.act(obs)
    assert policy.bank_pulse_guard == navigation.NARROW_BANK_GUARD
    obs["enemies"][0]["hpFrac"] = 0.8
    policy.act(obs)
    assert policy.bank_pulse_guard == bank_pulse_reach(1.0)
