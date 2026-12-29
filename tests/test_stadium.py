"""Stadium decisions around visible poses recorded in live086."""

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy


THESEUS = {"id": 481705, "name": "Theseus", "boss": True}
ASTERIUS = {"id": 481706, "name": "Minotaur", "boss": True}


def step(policy, hero, *enemies, spear=None, room="C_Boss01", hp=52, frames=2):
    obs = {"room": {"name": room, "depth": 36, "combat": True},
           "hero": {"x": hero[0], "y": hero[1], "angle": 0, "hp": hp}, "hud": {},
           "enemies": list(enemies), "elapsed_frames": frames}
    if spear is not None:
        obs["theseusSpear"] = {"x": spear[0], "y": spear[1]}
    return tuple(map(int, policy.act(obs)))


def test_walks_through_tracking_charge_then_dashes_at_release():
    policy = HeuristicPolicy(infer_stalls=False)
    # 35720: the policy stood and attacked while the charge was tracking.
    hero = 6580, 8679
    boss = THESEUS | {"x": 6775.6, "y": 8654, "angle": 187.3}
    for age in (1.06, 1.25, 1.45):
        move, button, _ = step(policy, hero, boss | {
            "windup": {"name": "TheseusSpearThrow_Charge", "ago": age}})
        assert move and button == IDLE
        dx, dy = combat_direction(move - 1)
        if age < 1.2:  # room first (337): so near no walk clears the spear, and he turns with the hero
            assert dx < -0.5
        else:  # it can come any moment: across the nearly horizontal lane
            assert abs(dy) > 0.9
    assert policy._dash_wait == 0
    move, button, _ = step(policy, hero, boss | {"firedAgo": 0.02})
    assert move and button == DASH


def test_tracks_spear_release_while_earlier_dash_recovers():
    policy = HeuristicPolicy(infer_stalls=False)
    hero = 0, 0
    boss = THESEUS | {"x": 900, "y": 0, "angle": 180}
    policy._dash_wait = 2  # a dash spent on another threat before the charge
    charge = boss | {"windup": {"name": "TheseusSpearThrow_Charge", "ago": 1.37}}
    move, button, _ = step(policy, hero, charge)
    assert move and button == IDLE and policy._dash_wait == 1
    move, button, _ = step(policy, hero, boss | {"firedAgo": 0.02})
    assert move and button == IDLE and policy._dash_wait == 0
    move, button, _ = step(policy, hero, boss | {"firedAgo": 0.12})
    assert move and button == DASH


def test_a_slow_walk_does_not_delay_the_dash_for_the_spear():
    hero = 0, 0
    boss = THESEUS | {"x": 900, "y": 0, "angle": 180}
    for last_frames, expected in ((1, IDLE), (2, DASH)):
        policy = HeuristicPolicy(infer_stalls=False)
        step(policy, hero)
        policy.note_applied_button(DASH)
        for age in (1.10, 1.35):
            _, button, _ = step(policy, hero, boss | {
                "windup": {"name": "TheseusSpearThrow_Charge", "ago": age}}, frames=5)
            assert button == IDLE
        _, button, _ = step(policy, hero, boss | {"firedAgo": 0.02}, frames=5)
        assert button == IDLE
        fired_ago = 0.02 + last_frames * 0.05
        _, button, _ = step(policy, hero, boss | {"firedAgo": fired_ago}, frames=last_frames)
        assert button == expected


def test_spares_the_dash_if_outbound_spear_has_already_passed():
    policy = HeuristicPolicy(infer_stalls=False)
    hero = 0, 0
    boss = THESEUS | {"x": 160, "y": 0, "angle": 180}
    step(policy, hero, boss | {"windup": {"name": "TheseusSpearThrow_Charge", "ago": 1.67}})
    move, button, _ = step(policy, hero, boss | {"firedAgo": 0.09}, hp=42)
    assert move and button == IDLE and policy._dash_wait == 0
    catch = boss | {"windup": {"name": "TheseusSpearThrow_CatchLoop", "ago": 0.15}}
    move, button, _ = step(policy, hero, catch, hp=42)
    assert move and button == DASH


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
    release = boss | {"firedAgo": 0.02}
    assert step(policy, hero, release)[1] == DASH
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
    zones, urgent, _ = policy._stadium_threats({}, hero, [(212, 0, 0, airborne)])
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
    theseus = THESEUS | {"x": 0, "y": 180, "angle": 270}  # his back to the hero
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
