import math

import numpy as np

from agent.env.observations import (
    ACTION_SIZES, ATTACK_SIZE, BASE_SIZE, BEAM_FIELDS, BREAKABLE_CUE_FIELDS, CUE_SIZE, CUE_START, ENEMY_CUE_FIELDS,
    HAZARD_CLASSES, HERO_CUE_FIELDS, HISTORY_SIZE, HISTORY_START, INTERACTABLE_FIELDS, MAX_BEAMS,
    MAX_BREAKABLES, MAX_ENEMIES, MAX_TRAPS, OBSERVATION_SIZE, PREVIOUS_ACTIONS, HistoryEncoder, beam_hazards, encode_attacks,
)

HIST = HISTORY_START  # first history column
ACTIONS_AT = HIST + 6
ENEMY_VEL_AT = HIST + 6 + PREVIOUS_ACTIONS * sum(ACTION_SIZES)


def frame(x, y, hp=50, angle=90.0, enemies=()):
    return {"hero": {"x": x, "y": y, "hp": hp, "maxHp": 50, "angle": angle}, "hud": True,
            "room": {"combat": True}, "enemies": list(enemies)}


def test_sizes():
    assert OBSERVATION_SIZE == BASE_SIZE + ATTACK_SIZE + HISTORY_SIZE + CUE_SIZE == 489
    assert ENEMY_VEL_AT + 2 * MAX_ENEMIES + 3 == CUE_START  # dash, special and attack recency


def test_visible_cues_share_the_base_slots_and_select_the_nearest_ready_interactable():
    obs = frame(0, 0, enemies=[
        {"id": 2, "x": 90, "y": 0, "name": "HeavyRangedForkedElite"},
        {"id": 1, "x": 40, "y": 0, "angle": 180, "name": "HeavyRanged", "storedAmmo": 2,
         "windup": {"name": "charge", "kind": "pose", "ago": 0.5}},
    ])
    obs["hero"].update(lava=True, poisoned=True, petrified=True, targeted=True, weapon="SwordWeapon")
    obs["traps"] = [{"x": 0, "y": 30, "name": "DartTrapEmitter"}, {"x": 20, "y": 0, "name": "SpikeTrap"}]
    obs["breakables"] = [
        {"x": 40, "y": 0, "name": "LavaPuddleLarge"},
        {"x": 20, "y": 0, "name": "BreakablePot"},
        {"x": 30, "y": 0, "name": "BlastCubeFused", "fusing": True},
    ]
    obs["interactables"] = [
        {"x": 1, "y": 0, "kind": "fountain", "ready": False, "usePrompt": True},
        {"x": 200, "y": 0, "kind": "fountain", "ready": True},
        {"x": 40, "y": -25, "kind": "curePool", "ready": True, "usePrompt": True},
    ]
    cues = HistoryEncoder().encode(obs)[CUE_START:]
    np.testing.assert_array_equal(cues[:len(HERO_CUE_FIELDS)], [1] * 5 + [0] * 5)
    enemies_at = len(HERO_CUE_FIELDS)
    first = cues[enemies_at:enemies_at + len(ENEMY_CUE_FIELDS)]
    np.testing.assert_allclose(first[:5], [1, 0.25, 0, 1, 2 / 3], atol=1e-7)
    assert first[ENEMY_CUE_FIELDS.index("brimstone")] == 1
    second = enemies_at + len(ENEMY_CUE_FIELDS)
    assert cues[second + ENEMY_CUE_FIELDS.index("snakestone")] == 1
    assert not cues[second:second + 5].any()
    traps_at = enemies_at + MAX_ENEMIES * len(ENEMY_CUE_FIELDS)
    breakables_at = traps_at + MAX_TRAPS * len(HAZARD_CLASSES)
    np.testing.assert_array_equal(cues[traps_at:traps_at + 10], [0, 0, 1, 0, 0, 0, 0, 0, 1, 0])
    np.testing.assert_array_equal(cues[breakables_at:breakables_at + 3 * len(BREAKABLE_CUE_FIELDS)],
                                  [1, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0])
    interactables_at = breakables_at + MAX_BREAKABLES * len(BREAKABLE_CUE_FIELDS)
    np.testing.assert_allclose(cues[interactables_at:interactables_at + len(INTERACTABLE_FIELDS)], [0.04, -0.025, 0, 1, 1])


def test_beam_fire_bit_only_encodes_single_beam_brimstones():
    obs = frame(0, 0, enemies=[
        {"x": 50, "y": 0, "name": "HeavyRangedSplitterMiniboss", "beamFiredAgo": 0.05},
        {"x": 60, "y": 0, "name": "HeavyRanged", "beamFiredAgo": 0.05},
        {"x": 70, "y": 0, "name": "HeavyRangedElite", "beamFiredAgo": 0.05},
    ])
    start = CUE_START + len(HERO_CUE_FIELDS) + ENEMY_CUE_FIELDS.index("beam_fire")
    encoded = HistoryEncoder().encode(obs)
    slots = encoded[start:start + 3 * len(ENEMY_CUE_FIELDS):len(ENEMY_CUE_FIELDS)]
    np.testing.assert_array_equal(slots, [0, 1, 1])


def test_old_raw_lava_bit_is_ignored_and_missing_cues_are_zero():
    obs = frame(0, 0, enemies=[{"x": 50, "y": 0}])
    obs["hero"]["onLava"] = True
    assert not HistoryEncoder().encode(obs)[CUE_START:].any()


def test_facing_velocity_and_travel():
    enc = HistoryEncoder()
    v0 = enc.encode(frame(0, 0))
    assert v0[HIST] == np.float32(math.sin(math.radians(90))) and abs(v0[HIST + 1]) < 1e-6
    assert not v0[HIST + 2:HIST + 5].any()  # no motion on the first frame
    v1 = enc.encode(frame(50, -20))
    assert v1[HIST + 2] == np.float32(0.5) and v1[HIST + 3] == np.float32(-0.2)
    assert v1[HIST + 4] > 0


def test_hit_recency_decays():
    enc = HistoryEncoder()
    enc.encode(frame(0, 0, hp=50))
    assert enc.encode(frame(0, 0, hp=40))[HIST + 5] == 1.0
    assert enc.encode(frame(0, 0, hp=40))[HIST + 5] == 0.5


def test_previous_actions_one_hot_most_recent_first():
    enc = HistoryEncoder()
    enc.record_action([3, 1, 7])
    enc.record_action([0, 4, 2])
    v = enc.encode(frame(0, 0))
    first = v[ACTIONS_AT:ACTIONS_AT + sum(ACTION_SIZES)]
    assert first[0] == 1 and first[9 + 4] == 1 and first[14 + 2] == 1 and first.sum() == 3
    second = v[ACTIONS_AT + sum(ACTION_SIZES):ENEMY_VEL_AT]
    assert second[3] == 1 and second[9 + 1] == 1 and second[14 + 7] == 1


def test_attack_press_recency_spans_the_teacher_cooldown_and_ignores_a_hold():
    enc = HistoryEncoder()
    obs = frame(0, 0)
    assert enc.encode(obs)[CUE_START - 1] == 0
    buttons = [1, 1, 0, 0, 0, 1]
    history = []
    for button in buttons:
        enc.record_action([0, button, 0])
        history.append(enc.encode(obs)[CUE_START - 1])
    assert history == [1, 0.75, 0.5, 0.25, 0, 1]


def test_dash_press_recency_spans_the_teacher_cooldown_and_ignores_a_hold():
    enc = HistoryEncoder()
    obs = frame(0, 0)
    assert enc.encode(obs)[CUE_START - 3] == 0
    history = []
    for button in [4, 4, 0, 0, 0, 0, 0, 0, 0, 4]:
        enc.record_action([0, button, 0])
        history.append(float(enc.encode(obs)[CUE_START - 3]))
    assert history == [1, 0.875, 0.75, 0.625, 0.5, 0.375, 0.25, 0.125, 0, 1]
    assert enc.encode(obs)[CUE_START - 1] == 0  # the attack recency slot is untouched


def test_enemy_velocity_tracked_by_id():
    enc = HistoryEncoder()
    enc.encode(frame(0, 0, enemies=[{"id": 7, "x": 100, "y": 0}]))
    v = enc.encode(frame(0, 0, enemies=[{"id": 7, "x": 80, "y": 10}]))
    assert v[ENEMY_VEL_AT] == np.float32(-0.2) and v[ENEMY_VEL_AT + 1] == np.float32(0.1)


def test_reset_clears_history():
    enc = HistoryEncoder()
    enc.encode(frame(0, 0, hp=50))
    enc.record_action([1, 1, 1])
    enc.reset()
    assert not enc.encode(frame(100, 100, hp=10))[HIST + 2:].any()


def test_hud_hidden_hp_not_used():
    enc = HistoryEncoder()
    enc.encode(frame(0, 0, hp=50))
    hidden = frame(0, 0, hp=10)
    hidden["hud"] = False
    assert enc.encode(hidden)[HIST + 5] == 0  # a hidden HUD cannot reveal a hit


def test_attack_block_recency():
    obs = frame(0, 0, enemies=[{"id": 1, "x": 50, "y": 0, "firedAgo": 0.5}, {"id": 2, "x": 900, "y": 0}])
    obs["traps"] = [{"x": 10, "y": 0, "firedAgo": 0.0}]
    obs["shots"] = [{"owner": 1, "x": 50, "y": 0, "angle": 180.0, "age": 1.0}]  # ignored: logging only
    v = encode_attacks(obs)
    assert v.shape == (MAX_ENEMIES + MAX_TRAPS,)
    assert v[0] == np.float32(0.75) and v[1] == 0           # nearest enemy attacked 0.5 s ago
    assert v[MAX_ENEMIES] == 1.0                              # trap fired just now
    full = HistoryEncoder().encode(obs)
    np.testing.assert_array_equal(full[BASE_SIZE:HISTORY_START], v)


def test_velocity_is_per_frame_so_decision_rate_does_not_matter():
    # Same hero speed (25 units/frame), decided every 2 frames vs every 6 frames.
    slow, fast = HistoryEncoder(), HistoryEncoder()
    slow.encode(frame(0, 0), frame=10)
    a = slow.encode(frame(50, 0), frame=12)
    fast.encode(frame(0, 0), frame=10)
    b = fast.encode(frame(150, 0), frame=16)
    assert a[HIST + 2] == b[HIST + 2] == np.float32(0.5)


def test_same_frame_is_not_counted_twice():
    enc = HistoryEncoder()
    enc.encode(frame(0, 0), frame=4)
    first = enc.encode(frame(50, 0), frame=6)
    again = enc.encode(frame(50, 0), frame=6)   # a step timeout re-reads the frame
    np.testing.assert_array_equal(first, again)
    assert enc.encode(frame(50, 0), frame=8)[HIST + 2] == 0   # standing still now


def test_stuck_travel_uses_a_game_time_window():
    enc = HistoryEncoder()
    enc.encode(frame(0, 0), frame=0)
    enc.encode(frame(500, 0), frame=2)
    for f in range(4, 30, 2):
        v = enc.encode(frame(500, 0), frame=f)   # pinned against a wall
    assert v[HIST + 4] == 0                      # nothing moved in the last 12 frames


def test_unclassed_breakables_do_not_take_hazard_slots():
    from agent.env.observations import encode_observation
    hero = {"x": 0, "y": 0}
    ghost = {"id": 1, "x": 10, "y": 0, "name": "TartarusGhost01"}
    barrel = {"id": 2, "x": 500, "y": 0, "name": "BlastCubeFused", "fusing": True}
    with_ghosts = encode_observation({"hero": hero, "breakables": [ghost] * 6 + [barrel]})
    alone = encode_observation({"hero": hero, "breakables": [barrel]})
    assert (with_ghosts == alone).all()


def test_drawn_beam_rows_parse_and_fill_the_hazard_block():
    obs = frame(300, 20)
    obs["beams"] = [
        {"x": 100, "y": 0, "angle": 0, "length": 840, "age": 0.5, "phase": "active"},
        {"x": 100, "y": 0, "angle": 90, "length": 840, "age": 0.1, "phase": "preview"},
        {"x": 100, "y": 0, "angle": 0, "length": 840, "age": 0.1},  # missing phase
    ]
    active, preview = beam_hazards(obs)
    assert active.end == (940, 0) and active.distance((300, 20)) == 20
    assert not preview.active and preview.end[1] == -840
    beam_start = OBSERVATION_SIZE - MAX_BEAMS * len(BEAM_FIELDS)
    encoded = HistoryEncoder().encode(obs)
    np.testing.assert_allclose(encoded[beam_start:beam_start + len(BEAM_FIELDS)],
                               [-0.2, -0.02, 0, 1, 0.28, 0.2, 1, 1])
    assert not encoded[beam_start + 2 * len(BEAM_FIELDS):].any()


def test_special_press_recency_counts_the_start_of_a_hold_once():
    from agent.env.actions import SPECIAL

    enc = HistoryEncoder()
    obs = frame(0, 0)
    history = []
    for _ in range(4):
        enc.record_action([0, SPECIAL, 0])
        history.append(enc.encode(obs)[CUE_START - 2])
    np.testing.assert_allclose(history, [1, 8 / 9, 7 / 9, 6 / 9])


def test_explicitly_absent_beams_decode_as_empty():
    assert beam_hazards({"hero": {"x": 100, "y": 200}, "beams": None}) == []
