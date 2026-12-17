"""Tests for Asphodel Grenadier and Pitcher bomb/shot avoidance (task 117)."""

import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy.heuristic import HeuristicPolicy


def _lava_grid(*lava_boxes):
    def rect(x0, y0, x1, y1, oid):
        return {"id": oid, "vertices": [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]}

    return planner.RoomGrid({
        "room": "B_Combat05",
        "blocking_polygons": [],
        "gap_polygons": [],
        "lava_polygons": [rect(*box, i + 1) for i, box in enumerate(lava_boxes)],
        "anchors": {1: (0.0, 0.0)},
    })


def _asphodel_scene(*enemies, room_name="B_Combat05", hero_pos=(0.0, 0.0), facing=0.0):
    return {
        "room": {"name": room_name, "depth": 18, "combat": True},
        "hero": {"x": hero_pos[0], "y": hero_pos[1], "angle": facing, "hp": 80, "maxHp": 150},
        "enemies": list(enemies),
    }


def _apply_step(obs, action, distance=54.0, dash_distance=300.0):
    move, button, _ = action
    if not move:
        return
    dx, dy = combat_direction(move - 1)
    step = dash_distance if button == DASH else distance
    obs["hero"]["x"] += dx * step
    obs["hero"]["y"] += dy * step


@pytest.mark.parametrize(("name", "hp_frac", "expected_radius"), [
    ("BloodlessGrenadier", 0.05, 310.0),
    ("BloodlessGrenadierElite", 0.26, 310.0),
    ("BloodlessPitcher", 0.10, 240.0),
    ("BloodlessPitcherElite", 0.40, 240.0),
])
def test_grenadier_and_pitcher_death_bombs_trigger_escape_even_on_last_enemy(name, hp_frac, expected_radius):
    foe = {"id": 1, "name": name, "x": 50.0, "y": 0.0, "angle": 180.0, "hpFrac": hp_frac}
    obs = _asphodel_scene(foe)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)

    # Enemy dies (last unit in room -> enemies list is now empty while combat=True).
    obs["enemies"] = []
    move, button, _ = policy.act(obs)
    assert move and button != ATTACK
    (blast, _), = policy._asphodel_blasts
    assert blast.origin == (50.0, 0.0)
    assert blast.margin == expected_radius


def test_death_bomb_does_not_trigger_with_armor_or_in_tartarus():
    for room_name, enemy in (
        ("B_Combat05", {"id": 1, "name": "BloodlessGrenadierElite", "x": 50.0, "y": 0.0,
                        "hpFrac": 1.0, "armorFrac": 0.3}),
        ("A_MiniBoss01", {"id": 2, "name": "BloodlessGrenadierElite", "x": 50.0, "y": 0.0,
                          "hpFrac": 0.10}),
    ):
        obs = _asphodel_scene(enemy, room_name=room_name)
        policy = HeuristicPolicy(infer_stalls=False)
        policy.act(obs)
        obs["enemies"] = []
        move, button, _ = policy.act(obs)
        assert (move, button) == (0, IDLE)
        assert not policy._asphodel_blasts


def test_asphodel_cluster_keeps_hero_clear_of_outer_blast_ring():
    bomber = {"id": 1, "name": "BloodlessGrenadierElite", "x": 200.0, "y": 0.0,
              "angle": 180.0, "firedAgo": 1.0}
    obs = _asphodel_scene(bomber, hero_pos=(0.0, 0.0))
    policy = HeuristicPolicy(infer_stalls=False)
    for age in (1.0, 1.1, 1.2):
        bomber["firedAgo"] = age
        obs["elapsed_frames"] = 2
        policy.act(obs)

    # Cluster fires at close range; after dashing 310 units left (outside 280, inside 425),
    # the hero must move further away (left), not walk right back into the 300-400 ring.
    bomber["firedAgo"] = 0.04
    obs["elapsed_frames"] = 2
    action = policy.act(obs)
    assert action[1] == DASH
    obs["hero"]["x"] = -110.0  # 310 units from bomber at x=200

    bomber["firedAgo"] = 0.50
    obs["elapsed_frames"] = 9
    move, button, _ = policy.act(obs)
    assert move and button != ATTACK
    dx, _ = combat_direction(move - 1)
    assert dx < 0


def test_asphodel_lob_survives_decision_gap_and_dashes_when_cadence_is_slow():
    bomber = {"id": 1, "name": "BloodlessGrenadierElite", "x": 500.0, "y": 0.0,
              "angle": 180.0, "windup": {"name": "Enemy_BloodlessGrenadierAttack_Charge", "ago": 0.10}}
    obs = _asphodel_scene(bomber, hero_pos=(0.0, 0.0))
    policy = HeuristicPolicy(infer_stalls=False)
    for _ in range(3):
        obs["elapsed_frames"] = 6
        policy.act(obs)

    # Decision gap causes firedAgo to jump straight to 0.28 (> 0.15) while hero walked slightly right.
    bomber.pop("windup")
    bomber["firedAgo"] = 0.28
    obs["hero"]["x"] = 60.0
    obs["elapsed_frames"] = 8
    action = policy.act(obs)
    assert len(policy._lob_zones) == 1
    assert action[1] == DASH
    _, zone, _ = policy._lob_zones[0]
    assert zone.origin[0] < 60.0


def test_asphodel_lob_and_death_drop_never_dash_into_lava(monkeypatch):
    # Lava covers left (x <= -120) and right (x >= 120), leaving a north-south dry strip.
    grid = _lava_grid((-1200, -1200, -120, 1200), (120, -1200, 1200, 1200))
    monkeypatch.setattr(planner, "load", lambda room: grid)
    foe = {"id": 1, "name": "BloodlessGrenadierElite", "x": 40.0, "y": 0.0, "hpFrac": 0.10}
    obs = _asphodel_scene(foe, hero_pos=(0.0, 0.0))
    obs["doors"] = [{"id": 1, "x": 0.0, "y": 0.0}]
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)

    obs["enemies"] = []
    obs["elapsed_frames"] = 2
    move, button, _ = policy.act(obs)
    assert move in (3, 7)
    view = policy._lava_view
    assert view is not None and view.grid is grid
    if button == DASH:
        near, far = view.landing_span((0.0, 0.0), move, policy.config.dash_distance)
        assert view.dash_clear((0.0, 0.0), move, policy.config.dash_distance)
        assert view.landing_clear(near, far)
    else:
        end = view.end((0.0, 0.0), move, 65.0)
        assert not view.intervals((0.0, 0.0), end)


def test_pitcher_late_charge_and_release_corridor_sidestep():
    pitcher = {"id": 1, "name": "BloodlessPitcher", "x": 500.0, "y": 0.0,
               "angle": 180.0, "windup": {"name": "Enemy_BloodlessPitcherAttack_Charge", "ago": 0.25}}
    obs = _asphodel_scene(pitcher, hero_pos=(0.0, 0.0))
    policy = HeuristicPolicy(infer_stalls=False)
    move, button, _ = policy.act(obs)
    assert move
    _, dy = combat_direction(move - 1)
    assert abs(dy) > 0.5

    pitcher.pop("windup")
    pitcher["firedAgo"] = 0.03
    obs["elapsed_frames"] = 4
    action = policy.act(obs)
    assert policy._pitcher_shots
    assert action[1] == DASH
    _apply_step(obs, action)
    assert abs(obs["hero"]["y"]) >= 65.0


def test_pitcher_dodge_respects_lava_and_is_scoped_to_asphodel(monkeypatch):
    # Lava covers north (y <= -60); hero at (0, 0) must escape south, never north.
    grid = _lava_grid((-1200, -1200, 1200, -60))
    monkeypatch.setattr(planner, "load", lambda room: grid)
    pitcher = {"id": 1, "name": "BloodlessPitcherElite", "x": 450.0, "y": 0.0,
               "angle": 180.0, "firedAgo": 0.03}
    obs = _asphodel_scene(pitcher, hero_pos=(0.0, 0.0))
    obs["doors"] = [{"id": 1, "x": 0.0, "y": 0.0}]
    policy = HeuristicPolicy(infer_stalls=False)
    move, button, _ = policy.act(obs)
    assert move in (6, 7, 8)
    _, dy = combat_direction(move - 1)
    assert dy > 0

    tartarus_obs = _asphodel_scene(pitcher, room_name="A_Combat01", hero_pos=(0.0, 0.0))
    t_policy = HeuristicPolicy(infer_stalls=False)
    t_move, _, _ = t_policy.act(tartarus_obs)
    assert t_move == 1
    assert not t_policy._pitcher_shots
