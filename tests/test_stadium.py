"""Stadium decisions around visible poses recorded in live086."""

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy


THESEUS = {"id": 481705, "name": "Theseus", "boss": True}
ASTERIUS = {"id": 481706, "name": "Minotaur", "boss": True}


def step(policy, hero, *enemies, spear=None, room="C_Boss01"):
    obs = {"room": {"name": room, "depth": 36, "combat": True},
           "hero": {"x": hero[0], "y": hero[1], "angle": 0, "hp": 52}, "hud": {},
           "enemies": list(enemies), "elapsed_frames": 2}
    if spear is not None:
        obs["theseusSpear"] = {"x": spear[0], "y": spear[1]}
    return tuple(map(int, policy.act(obs)))


def test_walks_off_spear_line_and_dashes_late():
    policy = HeuristicPolicy(infer_stalls=False)
    # 35720: the policy stood and attacked while the charge was tracking.
    hero = 6580, 8679
    boss = THESEUS | {"x": 6775.6, "y": 8654, "angle": 187.3}
    for age in (1.06, 1.45):
        move, button, _ = step(policy, hero, boss | {
            "windup": {"name": "TheseusSpearThrow_Charge", "ago": age}})
        assert move and button != ATTACK
        # Left/right would move largely along this nearly horizontal lane.
        assert abs(combat_direction(move - 1)[1]) >= 0.4
    assert button == DASH


def test_recall_uses_drawn_spear_even_without_charge_history():
    policy = HeuristicPolicy(infer_stalls=False)
    # 35820: the catch pose and positions are recorded. The lodged point is
    # synthetic, placed on the visible ray because live086 lacked this field.
    hero = 6740.7, 8568.2
    boss = THESEUS | {"x": 7156.4, "y": 8844.3, "angle": 146.4,
                      "windup": {"name": "TheseusSpearThrow_CatchLoop", "ago": 0.14}}
    move, button, _ = step(policy, hero, boss, spear=(6550, 8440))
    assert move and button == DASH
    assert policy._stadium_spear.flight.clearance(hero, hero) < 1


def test_outbound_spear_flight_lane_expires():
    policy = HeuristicPolicy(infer_stalls=False)
    hero = 6580, 8679
    boss = THESEUS | {"x": 6775.6, "y": 8654, "angle": 187.3}
    step(policy, hero, boss | {"windup": {"name": "TheseusSpearThrow_Charge", "ago": 1.1}})
    release = boss | {"firedAgo": 0.05}
    step(policy, hero, release)
    assert policy._stadium_spear_lane({}, hero, release)[0] is not None
    for age in (0.15, 0.25, 0.35, 0.45):
        step(policy, hero, boss | {"firedAgo": age})
    assert policy._stadium_spear_lane({}, hero, boss | {"firedAgo": 0.45}) == (None, False)


def test_overhead_dodge_carries_through_takeoff():
    policy = HeuristicPolicy(infer_stalls=False)
    boss = ASTERIUS | {"x": 6722.1, "y": 8573.3, "angle": 166}
    move, button, _ = step(policy, (6379.8, 8472.2), boss | {
        "windup": {"name": "MinotaurAttackSwings_PreAttackLeap", "ago": 0.38}})
    assert move and button == DASH
    # 35942: the charge pose has dropped but Asterius is moving along the
    # same heading and the touchdown is still ahead.
    hero = 6357.2, 8463.2
    airborne = boss | {"x": 6557.6, "y": 8532.2, "firedAgo": 0.08}
    move, button, _ = step(policy, hero, airborne)
    assert move and button != ATTACK
    zones, urgent = policy._stadium_threats({}, hero, [(212, 0, 0, airborne)])
    assert urgent and zones[0].clearance(hero, hero) < 1
    for _ in range(8):
        step(policy, hero, airborne | {"firedAgo": 0.8})
    assert policy._stadium_threats({}, hero, [(212, 0, 0, airborne)])[0] == []


def test_stadium_focus_switches_after_asterius_dies():
    hero = 0, 0
    theseus = THESEUS | {"x": 280, "y": 0}
    bull = ASTERIUS | {"x": 0, "y": -360}
    policy = HeuristicPolicy()
    assert step(policy, hero, theseus, bull) == (3, IDLE, 2)
    assert step(policy, hero, theseus) == (1, IDLE, 0)
    assert step(HeuristicPolicy(), hero, theseus, bull, room="C_MiniBoss01") == (1, IDLE, 0)


def test_stadium_takes_safe_adjacent_swing_then_resumes_asterius_approach():
    hero = 0, 0
    theseus = THESEUS | {"x": 0, "y": 180}
    bull = ASTERIUS | {"x": 0, "y": -360}
    policy = HeuristicPolicy()
    assert step(policy, hero, theseus, bull) == (0, ATTACK, 6)
    assert step(policy, hero, theseus, bull) == (3, IDLE, 2)


def test_stadium_does_not_take_free_swing_in_spear_lane():
    hero = 0, 0
    theseus = THESEUS | {"x": 180, "y": 0, "angle": 180,
                         "windup": {"name": "TheseusSpearThrow_Charge", "ago": 1.45}}
    bull = ASTERIUS | {"x": 0, "y": -360}
    move, button, _ = step(HeuristicPolicy(), hero, theseus, bull)
    assert move and button != ATTACK
