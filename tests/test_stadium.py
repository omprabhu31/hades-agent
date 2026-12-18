"""Stadium decisions around visible poses recorded in live086."""

from agent.env.actions import ATTACK, DASH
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
    theseus = THESEUS | {"x": 90, "y": 0}
    bull = ASTERIUS | {"x": 0, "y": -180}
    policy = HeuristicPolicy()
    move, button, aim = step(policy, hero, theseus, bull)
    assert (move, aim) == (3, 2) and button != ATTACK
    _, button, aim = step(policy, hero, theseus)
    assert (button, aim) == (ATTACK, 0)
    _, button, aim = step(HeuristicPolicy(), hero, theseus, bull, room="C_MiniBoss01")
    assert (button, aim) == (ATTACK, 0)
