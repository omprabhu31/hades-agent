"""Tests for Asphodel Grenadier and Pitcher bomb/shot avoidance (task 117)."""

from dataclasses import replace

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

    # Window must hold across subsequent ticks (~0.25 s), not expire immediately.
    obs["elapsed_frames"] = 5
    before = blast.clearance((obs["hero"]["x"], obs["hero"]["y"]), (obs["hero"]["x"], obs["hero"]["y"]))
    move2, button2, _ = policy.act(obs)
    assert policy._asphodel_blasts
    assert move2 and button2 != ATTACK
    dx, dy = combat_direction(move2 - 1)
    after = (obs["hero"]["x"] + dx * 54.0, obs["hero"]["y"] + dy * 54.0)
    assert blast.clearance(after, after) > before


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


def test_death_bomb_skips_view_boundary_and_cancels_when_unit_reappears():
    # A disappearing unit near/leaving the padded camera edge must not queue a death bomb.
    edge_foe = {"id": 10, "name": "BloodlessPitcher", "x": 1150.0, "y": 0.0, "hpFrac": 0.3}
    obs = _asphodel_scene(edge_foe, room_name="B_Combat05", hero_pos=(0.0, 0.0))
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)

    edge_foe["x"] = 1280.0  # within 65 units of B_Combat05 padded view edge (1340.9)
    obs["elapsed_frames"] = 2
    policy.act(obs)

    obs["enemies"] = []
    obs["elapsed_frames"] = 4
    policy.act(obs)
    assert not policy._asphodel_blasts

    # A mid-room disappearance whose id reappears on the next tick cancels its death blast.
    mid_foe = {"id": 11, "name": "BloodlessGrenadierElite", "x": 50.0, "y": 0.0, "hpFrac": 0.3}
    obs2 = _asphodel_scene(mid_foe, room_name="B_Combat05", hero_pos=(0.0, 0.0))
    policy2 = HeuristicPolicy(infer_stalls=False)
    policy2.act(obs2)

    obs2["enemies"] = []
    obs2["elapsed_frames"] = 2
    policy2.act(obs2)
    assert len(policy2._asphodel_blasts) == 1

    mid_foe["x"] = 500.0
    obs2["enemies"] = [mid_foe]
    obs2["elapsed_frames"] = 2
    policy2.act(obs2)
    assert not policy2._asphodel_blasts


def test_asphodel_cluster_keeps_hero_clear_of_outer_blast_ring():
    bomber = {"id": 1, "name": "BloodlessGrenadierElite", "x": 200.0, "y": 0.0,
              "angle": 180.0, "firedAgo": 1.0}
    obs = _asphodel_scene(bomber, hero_pos=(0.0, 0.0))
    policy = HeuristicPolicy(infer_stalls=False)
    for age in (1.0, 1.1, 1.2):
        bomber["firedAgo"] = age
        obs["elapsed_frames"] = 2
        policy.act(obs)

    # Cluster fires at close range; even at 350 units (> 320), the hero stays
    # inside the 465 cluster envelope and must continue escaping left.
    bomber["firedAgo"] = 0.04
    obs["elapsed_frames"] = 2
    action = policy.act(obs)
    assert action[1] == DASH
    obs["hero"]["x"] = -150.0  # 350 units from bomber at x=200

    bomber["firedAgo"] = 0.50
    obs["elapsed_frames"] = 9
    move, button, _ = policy.act(obs)
    assert move and button != ATTACK
    dx, _ = combat_direction(move - 1)
    assert dx < 0


def test_asphodel_cluster_covers_recorded_max_ellipse_offset():
    # live078b frame 52136 hit at offset (-254, 224) -> ell_0.58 = 462.2 (> 425).
    bomber = {"id": 1, "name": "BloodlessGrenadierElite", "x": 254.0, "y": -224.0,
              "angle": 225.9, "firedAgo": 1.0}
    obs = _asphodel_scene(bomber, hero_pos=(160.0, -160.0), facing=0.0)
    policy = HeuristicPolicy(infer_stalls=False)
    for age in (1.0, 1.1, 1.2, 1.3):
        bomber["firedAgo"] = age
        obs["elapsed_frames"] = 2
        policy.act(obs)

    bomber["firedAgo"] = 0.04
    obs["elapsed_frames"] = 2
    policy.act(obs)
    assert policy._cluster_launches

    # Move hero to the live078b f=52136 hit offset (-254, +224 from shooter):
    # ell_0.58 = 462.2 is outside 425, inside 465, so policy must escape away.
    obs["hero"]["x"] = 0.0
    obs["hero"]["y"] = 0.0
    bomber["firedAgo"] = 0.50
    obs["elapsed_frames"] = 9
    move, button, _ = policy.act(obs)
    assert move and button != ATTACK
    dx, dy = combat_direction(move - 1)
    assert dx <= 1e-9 or dy >= -1e-9


def test_cluster_keeps_stationary_attack_in_dry_lava_pocket(monkeypatch):
    # Tiny dry pocket in lava with target 300 units away: no walk or dash improves
    # clearance over lava, so a stationary attack in range must be preserved.
    grid = _lava_grid(
        (-1200, -1200, -12, 1200),
        (12, -1200, 1200, 1200),
        (-12, -1200, 12, -12),
        (-12, 12, 12, 1200),
    )
    monkeypatch.setattr(planner, "load", lambda room: grid)
    bomber = {"id": 1, "name": "BloodlessGrenadierElite", "x": 300.0, "y": 0.0,
              "angle": 180.0, "firedAgo": 1.0}
    obs = _asphodel_scene(bomber, hero_pos=(0.0, 0.0), facing=180.0)
    obs["doors"] = [{"id": 1, "x": 0.0, "y": 0.0}]
    base_cfg = HeuristicPolicy(infer_stalls=False).config
    policy = HeuristicPolicy(config=replace(base_cfg, attack_range=320.0), infer_stalls=False)
    for age in (1.0, 1.1, 1.2, 1.3):
        bomber["firedAgo"] = age
        obs["elapsed_frames"] = 2
        policy.act(obs)

    bomber["firedAgo"] = 0.04
    obs["elapsed_frames"] = 2
    obs["hero"]["angle"] = 0.0
    policy._attack_cooldown = 0
    move, button, _ = policy.act(obs)
    assert policy._cluster_launches
    assert (move, button) == (0, ATTACK)


def test_dash_rejects_worsening_another_occupied_blast_over_landing_span():
    # Two occupied blasts: A (gap about 0.07) and B (gap about 0.83). A dash
    # east raises the worst clearance to about 0.36, which the old gate took,
    # by going from B's edge to deep inside it.
    bomber_a = {"id": 1, "name": "BloodlessGrenadierElite", "x": -33.0, "y": 0.0,
                "angle": 0.0, "firedAgo": 1.0}
    bomber_b = {"id": 2, "name": "BloodlessGrenadierElite", "x": 350.0, "y": 96.0,
                "angle": 180.0, "firedAgo": 1.0}
    obs = _asphodel_scene(bomber_a, bomber_b, hero_pos=(200.0, 0.0))
    policy = HeuristicPolicy(infer_stalls=False)
    for age in (1.0, 1.1, 1.2, 1.3):
        bomber_a["firedAgo"] = age
        bomber_b["firedAgo"] = age
        obs["elapsed_frames"] = 2
        policy.act(obs)

    bomber_a["firedAgo"] = 0.04
    bomber_b["firedAgo"] = 0.04
    obs["elapsed_frames"] = 2
    policy.act(obs)
    assert len(policy._cluster_launches) == 2

    obs["hero"]["x"] = 0.0
    obs["hero"]["y"] = 0.0
    bomber_a["firedAgo"] = 0.25
    bomber_b["firedAgo"] = 0.25
    obs["elapsed_frames"] = 4
    policy._previous_button = IDLE
    policy._dash_wait = 0
    policy._failed_moves = set(range(2, 9))  # leave east as the only heading
    obs["hero"]["hp"] -= 10  # a hit asks for an escape dash
    move, button, _ = policy.act(obs)
    assert (move, button) != (1, DASH)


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


def test_landing_clear_blocks_dash_grazing_lava_edge(monkeypatch):
    # Lava blocks west, north (y <= -100) and south dashes, and grazes 5 units south
    # of y=0 from x >= 150 (5 < HERO_RADIUS 20): intervals((0, 0), far) along y=0 is
    # empty, so only landing_clear vetoes the eastern dash (without it, hero dashes east).
    grid = _lava_grid(
        (-1200, -1200, -100, 1200),
        (-100, -1200, 1200, -100),
        (-100, 100, 150, 1200),
        (150, 5, 1200, 1200),
    )
    monkeypatch.setattr(planner, "load", lambda room: grid)
    foe = {"id": 1, "name": "BloodlessGrenadierElite", "x": -80.0, "y": 0.0, "hpFrac": 0.10}
    obs = _asphodel_scene(foe, hero_pos=(0.0, 0.0))
    obs["doors"] = [{"id": 1, "x": 0.0, "y": 0.0}]
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)

    obs["enemies"] = []
    obs["elapsed_frames"] = 2
    move, button, _ = policy.act(obs)
    assert button != DASH
    assert move in (1, 2, 3)


def test_walk_clear_blocks_step_grazing_lava_edge(monkeypatch):
    # Every dash hits lava; escaping east (1) stays 5 units north of lava at y=5
    # (< LAVA_WALK_CLEARANCE 10), so only walk_clear forces the north-east walk.
    grid = _lava_grid(
        (-1200, -1200, -120, 1200),
        (150, -1200, 1200, 1200),
        (-1200, -1200, 1200, -120),
        (-120, 5, 150, 1200),
    )
    monkeypatch.setattr(planner, "load", lambda room: grid)
    foe = {"id": 1, "name": "BloodlessGrenadierElite", "x": -80.0, "y": 0.0, "hpFrac": 0.10}
    obs = _asphodel_scene(foe, hero_pos=(0.0, 0.0))
    obs["doors"] = [{"id": 1, "x": 0.0, "y": 0.0}]
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(obs)

    obs["enemies"] = []
    obs["elapsed_frames"] = 2
    move, button, _ = policy.act(obs)
    assert move and button == IDLE
    _, dy = combat_direction(move - 1)
    assert dy < 0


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

    # After 0.30 s of flight (past 0.04 s, well within 0.90 s), hero near the
    # corridor still sidesteps instead of treating the lane as expired.
    obs["hero"]["y"] = 20.0
    pitcher["firedAgo"] = 0.33
    obs["elapsed_frames"] = 6
    move2, _, _ = policy.act(obs)
    assert policy._pitcher_shots
    _, dy2 = combat_direction(move2 - 1)
    assert abs(dy2) > 0.4


def test_pitcher_first_sighting_requires_release_age():
    stale_pitcher = {"id": 1, "name": "BloodlessPitcher", "x": 450.0, "y": 0.0,
                     "angle": 180.0, "firedAgo": 0.30}
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(_asphodel_scene(stale_pitcher, hero_pos=(0.0, 0.0)))
    assert not policy._pitcher_shots

    fresh_pitcher = {"id": 2, "name": "BloodlessPitcher", "x": 450.0, "y": 0.0,
                     "angle": 180.0, "firedAgo": 0.03}
    policy2 = HeuristicPolicy(infer_stalls=False)
    policy2.act(_asphodel_scene(fresh_pitcher, hero_pos=(0.0, 0.0)))
    assert len(policy2._pitcher_shots) == 1


@pytest.mark.parametrize("fired", [0.04, 0.13, 0.20, 0.38])
def test_pitcher_release_in_a_decision_gap_is_seen(fired):
    """It was charging in the last sample, so any shot since then is new."""
    pitcher = {"id": 1, "name": "BloodlessPitcher", "x": 450.0, "y": 0.0, "angle": 180.0,
               "windup": {"name": "Enemy_BloodlessPitcherAttack_Charge", "ago": 0.05}}
    obs = _asphodel_scene(pitcher)
    policy = HeuristicPolicy(infer_stalls=False)
    for _ in range(4):
        obs["elapsed_frames"] = 2
        policy.act(obs)
    pitcher.pop("windup")
    pitcher["firedAgo"] = fired
    obs["elapsed_frames"] = 8  # 0.4 s
    policy.act(obs)
    assert len(policy._pitcher_shots) == 1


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


def test_death_bomb_edge_is_the_edge_of_the_picture_not_of_the_hero():
    """Handoff 166: near a room edge the camera is not centred on the hero."""
    def blasts(centre):
        foe = {"id": 10, "name": "BloodlessPitcher", "x": 50.0, "y": 0.0, "hpFrac": 0.3}
        obs = _asphodel_scene(foe, room_name="B_Combat05", hero_pos=(0.0, 0.0))
        obs["view"] = {"x": centre, "y": 0.0, "halfWidth": 1090.5, "halfHeight": 613.5}
        policy = HeuristicPolicy(infer_stalls=False)
        policy.act(obs)
        obs["enemies"] = []
        policy.act(obs)
        return len(policy._asphodel_blasts)

    assert blasts(0.0) == 1
    assert blasts(1500.0) == 0
