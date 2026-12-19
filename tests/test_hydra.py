"""Target choice against the Bone Hydra (first fight: live082, B_Boss01)."""

import math

from agent.env.actions import ATTACK, DASH
from agent.env.navigation import LavaView, combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _HYDRA_AIMED, _HydraDart


def fight(*side_heads):
    main = {"id": 1, "name": "HydraHeadImmortal", "boss": True, "x": 0, "y": -180, "angle": 270, "hpFrac": 0.66,
            "los": True}
    heads = [{"id": 10 + i, "name": name, "boss": False, "x": x, "y": y, "angle": 180, "armorFrac": 1, "los": True}
             for i, (name, x, y) in enumerate(side_heads)]
    return {"room": {"name": "B_Boss01", "depth": 24, "combat": True}, "hero": {"x": 0, "y": 0, "angle": 90},
            "hud": {}, "enemies": [main, *heads], "traps": [], "breakables": [], "doors": []}


def test_hits_the_main_head_while_it_is_alone():
    assert HeuristicPolicy().act(fight())[1] == ATTACK


def test_goes_for_a_side_head_and_not_the_shielded_main_head():
    policy = HeuristicPolicy()
    actions = [tuple(map(int, policy.act(fight(("HydraHeadSlammer", 900, 0))))) for _ in range(3)]
    assert actions[0][:2] == (1, 0)
    assert all(button != ATTACK for _, button, _ in actions)


def test_side_heads_in_reach_are_hit():
    move, button, aim = map(int, HeuristicPolicy().act(fight(("HydraHeadLavamaker", 200, 0)) | {
        "hero": {"x": 0, "y": 0, "angle": 0}}))
    assert button == ATTACK and aim == 0


def test_the_main_head_is_the_goal_again_once_they_are_dead():
    policy = HeuristicPolicy()
    for _ in range(3):
        policy.act(fight(("HydraHeadSlammer", 900, 0)))
    assert any(policy.act(fight())[1] == ATTACK for _ in range(8))


def test_a_hit_beside_the_shielded_main_head_still_dashes_away():
    policy = HeuristicPolicy()
    obs = fight(("HydraHeadSlammer", 900, 0))
    obs["enemies"][0]["y"] = -80
    obs["hero"]["hp"], obs["hud"] = 100, True
    policy.act(obs)
    obs["hero"]["hp"] = 80
    move, button, _ = map(int, policy.act(obs))
    assert button == DASH and move in (6, 7, 8)  # away from the head to the north


def step(policy, hero, head, *others, hp=100):
    """One decision two frames after the last; `head` and `others` are enemy rows."""
    obs = fight() | {"hero": {"x": hero[0], "y": hero[1], "angle": 90, "hp": hp}, "elapsed_frames": 2}
    obs["enemies"] = [{"los": True, "boss": True, "hpFrac": 0.9, "angle": 270} | head, *others]
    return tuple(map(int, policy.act(obs)))


MAIN = {"id": 1, "name": "HydraHeadImmortal", "x": 0, "y": -140}
POSE = "EnemyHydraRangedPreAttack"


def test_leaves_the_slam_blast_on_its_fire_cue():
    policy = HeuristicPolicy()
    step(policy, (0, 0), MAIN)
    move, button, _ = step(policy, (0, 0), MAIN | {"firedAgo": 0.05})
    assert (move, button) == (7, DASH)  # south, the short way out of a flat ellipse
    # It does not walk back in before the blast.
    for age in (0.15, 0.26, 0.37, 0.48):
        move, button, _ = step(policy, (0, 180), MAIN | {"firedAgo": age})
        assert move not in (2, 3, 4) and button != DASH


def test_the_touchdown_is_not_taken_for_another_slam():
    policy = HeuristicPolicy()
    step(policy, (0, 0), MAIN)
    step(policy, (0, 0), MAIN | {"firedAgo": 0.05})
    slam = policy._hydra_heads[1].slam
    for age in (0.2, 0.4, 0.55, 0.05, 0.2):
        step(policy, (0, 180), MAIN | {"firedAgo": age})
    assert policy._hydra_heads[1].slam == slam
    assert policy._hydra_heads[1].landed == (0, -140)
    # The head pulls back, the blast stays where it landed.
    threats, _ = policy._hydra_threats((0, 310), [(600, 0, -600, MAIN | {"y": -300, "firedAgo": 0.3})])
    assert threats[0].origin == (0, -140)


def charge(policy, hero, head):
    for age in (1.2, 1.31, 1.42, 1.53):
        action = step(policy, hero, head | {"windup": {"name": POSE, "ago": age}})
    return action


def test_stands_against_the_head_while_it_fires_darts_and_keeps_swinging():
    policy = HeuristicPolicy()
    walks = []
    for age, y in ((1.2, 0), (1.31, -45), (1.42, -90), (1.53, -90)):
        walks.append(step(policy, (0, y), MAIN | {"windup": {"name": POSE, "ago": age}}))
    assert [action[:2] for action in walks[:2]] == [(3, 0), (3, 0)]
    actions = []
    for volley in range(5):
        for age in (0.05, 0.16, 0.27, 0.38, 0.49, 0.59):
            actions.append(step(policy, (0, -90), MAIN | {"firedAgo": age}))
    assert all(move == 0 for move, _, _ in actions[:25])
    assert sum(button == ATTACK for _, button, _ in actions) >= 4
    assert not policy._hydra_darts


def dart_attack(policy, hero, head, *others, charge=1.6, gap=0.6, shots=5):
    """A whole dart attack with the hero held in place: his actions after the pose."""
    age, actions = 0.5, []
    while age < charge:
        actions.append(step(policy, hero, head | {"windup": {"name": POSE, "ago": age}}, *others))
        age += 0.1
    time = age - charge
    while time < gap * shots:
        actions.append(step(policy, hero, head | {"firedAgo": time % gap}, *others))
        time += 0.1
    return actions


def slammer(x, y):
    return {"id": 9, "name": "HydraHeadSlammer", "x": x, "y": y, "angle": 180, "armorFrac": 1, "los": True}


def test_stays_on_a_side_head_while_the_shielded_head_fires_darts():
    actions = dart_attack(HeuristicPolicy(), (0, 0), MAIN | {"x": -300, "y": 0, "hpFrac": 0.66}, slammer(0, -100))
    assert sum(button == ATTACK for _, button, _ in actions) >= 6
    assert not any(move == 5 and button != DASH for move, button, _ in actions)  # never walks off to it


def test_a_hero_held_off_the_head_still_swings():
    actions = dart_attack(HeuristicPolicy(), (0, 0), MAIN | {"y": -110})
    assert sum(button == ATTACK for _, button, _ in actions) >= 5


def test_hydra_hugs_only_as_far_as_the_dry_sword_range(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda room: None)
    policy = HeuristicPolicy(infer_stalls=False)
    obs = fight()
    obs["hero"]["y"] = 192
    obs["enemies"][0].update(MAIN, hpFrac=0.9)
    obs["elapsed_frames"] = 2
    obs["magmaLandings"] = [{"x": 0, "y": -108, "age": 0}]
    pool = LavaView(obs, magma=[(0, -108)])
    swings = 0
    for index in range(18):
        head = obs["enemies"][0]
        if index < 5:
            head["windup"] = {"name": POSE, "ago": 1.2 + 0.1 * index}
        else:
            head.pop("windup", None)
            head["firedAgo"] = 0.05 + 0.1 * ((index - 5) % 6)
        start = obs["hero"]["x"], obs["hero"]["y"]
        move, button, _ = map(int, policy.act(obs))
        obs.pop("magmaLandings", None)
        if button == ATTACK:
            assert math.dist(start, (0, -140)) <= policy.config.attack_range
            swings += 1
        if move:
            dx, dy = combat_direction(move - 1)
            stride = 300 if button == DASH else 54
            end = start[0] + stride * dx, start[1] + stride * dy
            assert not pool.intervals(start, end)
            obs["hero"].update(x=end[0], y=end[1], angle=math.degrees(math.atan2(-dy, dx)))
    assert swings >= 2


def test_every_slam_of_the_last_stage_makes_a_blast():
    # Fires at 0, 0.65 and 1.3 s, each with its landing 0.58 s later. Sampling
    # every 0.1 s misses some landings.
    for offset in (0.02, 0.05, 0.08):
        policy = HeuristicPolicy()
        low = MAIN | {"hpFrac": 0.2}
        step(policy, (0, 0), low)
        fires = [0, 0.58, 0.65, 1.23, 1.3, 1.88]
        for index in range(22):
            now = offset + 0.1 * index
            step(policy, (0, 170), low | {"firedAgo": round(now - max(t for t in fires if t <= now), 2)})
            threats, _ = policy._hydra_threats((0, 170), [])
            head = policy._hydra_heads[1]
            assert policy._game_now - head.slam <= 0.95, (offset, now)


def test_the_fan_of_the_later_stages_is_told_from_the_five_aimed_darts():
    policy = HeuristicPolicy()
    low = MAIN | {"hpFrac": 0.5, "y": -900}
    for age in (1.0, 1.1, 1.2):
        step(policy, (0, 0), low | {"windup": {"name": POSE, "ago": age}})
    for index in range(12):
        step(policy, (0, 0), low | {"firedAgo": 0.02 + 0.003 * index})
    head = policy._hydra_heads[1]
    assert head.slam < 0  # none of the thirteen is a slam
    assert len(policy._hydra_darts) >= 4
    assert head.kind.speed > 1000
    # A slam after the fan is a slam.
    for _ in range(18):
        step(policy, (0, 0), low)
    step(policy, (0, 0), low | {"firedAgo": 0.05})
    assert head.slam > 0


def test_a_slam_right_after_the_fifth_dart_is_a_slam():
    policy = HeuristicPolicy()
    dart_attack(policy, (0, -90), MAIN)
    for age in (0.65, 0.75, 0.85):
        step(policy, (0, -90), MAIN | {"firedAgo": age})
    step(policy, (0, -90), MAIN | {"firedAgo": 0.05})
    assert policy._hydra_heads[1].slam > 0


def test_the_lunge_is_not_a_slam():
    policy = HeuristicPolicy()
    for age in (1.3, 1.4, 1.5):
        step(policy, (0, 300), MAIN | {"windup": {"name": "EnemyHydraLungePreAttack", "ago": age}})
    step(policy, (0, 300), MAIN | {"firedAgo": 0.05})
    assert policy._hydra_heads[1].slam < 0


def test_the_walk_to_the_head_does_not_enter_a_roar():
    policy = HeuristicPolicy()
    head = MAIN | {"y": -330}
    caster = wave(None) | {"x": 500, "y": -200}
    posed = [head | {"windup": {"name": POSE, "ago": 1.0 + 0.1 * index}} for index in range(4)]
    step(policy, (0, 0), posed[0], caster)
    step(policy, (0, 0), posed[1], caster | {"firedAgo": 0.05})
    # The caster dies, its Roar flies on, and the main head is the goal again.
    for row in posed[2:]:
        move, _, _ = step(policy, (0, 0), row)
        assert policy._hydra_roars and move not in (2, 3, 4)


def test_a_snap_only_ends_its_own_roar():
    policy = HeuristicPolicy()
    far, quiet = MAIN | {"y": -2000}, wave(None)
    other = quiet | {"id": 6, "x": -700, "angle": 0}
    step(policy, (0, 0), far, quiet, other)
    step(policy, (0, 0), far, quiet, other | {"firedAgo": 0.05})
    for _ in range(3):
        step(policy, (0, 0), far, quiet, other)
    step(policy, (0, 0), far, wave(0.05), other)
    for _ in range(6):
        step(policy, (0, 0), far, quiet, other)
    step(policy, (0, 0), far, wave(0.05), other)  # a snap: only head 5's lane goes
    assert [lane[3] for lane in policy._hydra_roars] == [6]


def test_the_dart_dash_does_not_land_on_an_armed_plate():
    for plate in (False, True):
        policy = HeuristicPolicy()
        policy._hydra_darts = []
        head, dashes = MAIN | {"y": -700}, []
        traps = [{"id": 70 + x, "name": "SpikeTrap", "x": x * 300, "y": 0, "disabled": False} for x in (1, -1)]
        for index in range(22):
            cue = ({"windup": {"name": POSE, "ago": 1.2 + 0.1 * index}} if index < 4
                   else {"firedAgo": 0.05 + 0.1 * ((index - 4) % 6)})
            obs = fight() | {"hero": {"x": 0, "y": 0, "angle": 90, "hp": 100}, "elapsed_frames": 2}
            obs["enemies"] = [{"los": True, "boss": True, "hpFrac": 0.9, "angle": 270} | head | cue, slammer(0, -150)]
            obs["traps"] = traps if plate else []
            move, button, _ = map(int, policy.act(obs))
            dashes += [move] if button == DASH else []
        assert dashes
        assert (dashes[0] in (1, 5)) != plate


def test_dashes_across_a_dart_from_afar_just_before_it_arrives():
    policy = HeuristicPolicy()
    far = MAIN | {"y": -700}
    side = {"id": 9, "name": "HydraHeadSlammer", "x": 0, "y": -150, "angle": 270, "armorFrac": 1, "los": True}
    for age in (1.4, 1.5, 1.6):
        step(policy, (0, 0), far | {"windup": {"name": POSE, "ago": age}}, side)
    dashes = []
    for index in range(10):
        move, button, _ = step(policy, (0, 0), far | {"firedAgo": 0.05 + 0.107 * (index % 5)}, side)
        if button == DASH:
            dashes.append((index, move))
    assert dashes and dashes[0][0] >= 6 and dashes[0][1] in (1, 5)  # across, not early


def wave(age):
    return {"id": 5, "name": "HydraHeadWavemaker", "x": 700, "y": 0, "angle": 180, "armorFrac": 1, "los": True,
            "firedAgo": age}


def test_steps_out_of_the_roar_but_not_for_the_bite_that_follows():
    policy = HeuristicPolicy()
    quiet = wave(None)
    far = MAIN | {"y": -2000}
    step(policy, (0, 0), far, quiet)
    move, _, _ = step(policy, (0, 0), far, wave(0.05))
    assert move in (3, 7) and len(policy._hydra_roars) == 1
    for _ in range(60):
        step(policy, (0, 400), far, quiet)
    assert not policy._hydra_roars
    step(policy, (0, 400), far, wave(0.05))  # the bite
    assert not policy._hydra_roars


def test_other_rooms_keep_no_hydra_state():
    policy = HeuristicPolicy()
    obs = fight() | {"room": {"name": "A_Boss01", "depth": 14, "combat": True}}
    obs["enemies"][0]["firedAgo"] = 0.05
    policy.act(obs)
    assert not policy._hydra_heads


def test_a_missed_bite_does_not_turn_the_next_roar_into_a_bite():
    policy = HeuristicPolicy()
    far = MAIN | {"y": -2000}
    step(policy, (0, 0), far, wave(None))
    step(policy, (0, 0), far, wave(0.05))  # a Roar
    for _ in range(40):
        step(policy, (0, 400), far, wave(None))
    step(policy, (0, 400), far, wave(0.6))  # the bite's cue came during a gap
    for _ in range(40):
        step(policy, (0, 400), far, wave(None))
    assert not policy._hydra_roars
    step(policy, (0, 0), far, wave(0.05))
    assert len(policy._hydra_roars) == 1


def test_leaves_a_magma_puddle_instead_of_standing_against_the_head(monkeypatch):
    grid = planner.RoomGrid({"anchors": {"1": (0, 0)}, "blocking_polygons": [], "gap_polygons": [],
                             "lava_polygons": [{"id": 1, "kind": "LavaTile", "vertices": [
                                 (2000, 2000), (2300, 2000), (2300, 2300), (2000, 2300)]}]})
    monkeypatch.setattr(planner, "load", lambda room: grid)
    monkeypatch.setattr(planner.RoomGrid, "alignment", lambda *args, **kwargs: (True, None))

    def stand(burning):
        policy = HeuristicPolicy()
        charge(policy, (0, -90), MAIN)
        obs = fight() | {"hero": {"x": 0, "y": -90, "angle": 90, "hp": 100, "lava": burning}, "elapsed_frames": 2}
        obs["enemies"] = [{"los": True, "boss": True, "hpFrac": 0.9, "angle": 270, "firedAgo": 0.05} | MAIN]
        return policy.act(obs)[0]

    assert stand(False) == 0
    assert stand(True) != 0


def test_does_not_walk_back_into_the_puddle_to_stand_against_the_head(monkeypatch):
    grid = planner.RoomGrid({"anchors": {"1": (0, 0)}, "blocking_polygons": [], "gap_polygons": [],
                             "lava_polygons": [{"id": 1, "kind": "LavaTile", "vertices": [
                                 (2000, 2000), (2300, 2000), (2300, 2300), (2000, 2300)]}]})
    monkeypatch.setattr(planner, "load", lambda room: grid)
    monkeypatch.setattr(planner.RoomGrid, "alignment", lambda *args, **kwargs: (True, None))

    def closest(burning):
        """Nearest he comes to the puddle at his starting point, after the dash out of it."""
        policy = HeuristicPolicy()
        start = (0, -108)
        charge(policy, start, MAIN)
        x, y = start
        gaps = []
        for i in range(12):
            obs = fight() | {"hero": {"x": x, "y": y, "angle": 90, "hp": 100, "lava": burning}, "elapsed_frames": 2}
            obs["enemies"] = [{"los": True, "boss": True, "hpFrac": 0.9, "angle": 270,
                               "firedAgo": 0.05 + 0.1 * (i % 3)} | MAIN]
            move, button, _ = map(int, policy.act(obs))
            if move:
                angle = (move - 1) * math.pi / 4
                reach = 300 if button == DASH else 50
                x, y = x + reach * math.cos(angle), y - reach * math.sin(angle)
            gaps.append(math.dist((x, y), start))
        assert not burning or gaps[0] > 150
        return min(gaps[1:])

    assert closest(False) < 50
    assert closest(True) > 100


def test_dashes_darts_when_a_puddle_keeps_him_off_the_head(monkeypatch):
    # Grok review of e841081: he stood 210 units out and swung through the volley.
    monkeypatch.setattr(planner, "load", lambda room: None)
    policy = HeuristicPolicy(infer_stalls=False)
    pool = {"magmaLandings": [{"x": 0, "y": -108, "age": 0}]}
    buttons = []
    for index in range(25):
        head = {"los": True, "boss": True, "hpFrac": 0.9, "angle": 270} | MAIN
        if index < 5:
            head["windup"] = {"name": POSE, "ago": 1.2 + 0.1 * index}
        else:
            head["firedAgo"] = 0.05 + 0.1 * ((index - 5) % 6)
        obs = fight() | {"hero": {"x": 0, "y": 70, "angle": 90, "hp": 100}, "elapsed_frames": 2, "enemies": [head]}
        buttons.append(int(policy.act(obs | (pool if index == 0 else {}))[1]))
    assert DASH in buttons and buttons.count(ATTACK) >= 2


def slow_walk_darts(policy, seconds, *, room="B_Boss01", button=None):
    """A dash for one dart, then another dart due `seconds` later, with the
    0.25 s decisions of a routed walk between them. Returns the last action."""
    far = MAIN | {"y": -900}

    def decide(frames):
        obs = fight() | {"hero": {"x": 0, "y": 0, "angle": 90, "hp": 100}, "elapsed_frames": frames}
        obs["room"]["name"] = room
        obs["enemies"] = [{"los": True, "boss": True, "hpFrac": 0.9, "angle": 270} | far]
        return tuple(map(int, policy.act(obs)))

    def incoming():
        policy._hydra_darts[:] = [_HydraDart(0, -120, -math.pi / 2, policy._game_now, _HYDRA_AIMED)]

    decide(2)
    if button is None:
        incoming()
        assert decide(0)[1] == DASH
    else:
        policy.note_applied_button(button)
    for _ in range(round(seconds / 0.25) - 1):
        policy._hydra_darts.clear()
        assert decide(5)[1] != DASH
    policy._hydra_darts.clear()
    incoming()
    policy._hydra_darts[0].y -= 137.5  # flown during the next decision
    return decide(5)


def test_the_dash_recharges_by_the_clock_and_not_by_slow_decisions():
    assert slow_walk_darts(HeuristicPolicy(), 1.0)[1] == DASH  # four decisions after the last


def test_the_dash_is_not_pressed_before_it_has_recharged():
    assert slow_walk_darts(HeuristicPolicy(), 0.75)[1] != DASH


def test_a_dash_of_the_navigator_recharges_by_the_clock_too():
    assert slow_walk_darts(HeuristicPolicy(), 1.0, button=DASH)[1] == DASH
    assert slow_walk_darts(HeuristicPolicy(), 0.75, button=DASH)[1] != DASH


def test_the_slam_dash_is_ready_again_after_slow_decisions():
    for frames, ready in ((5, True), (3, False)):  # 1.0 s and 0.6 s after the dash
        policy = HeuristicPolicy()
        step(policy, (0, 0), MAIN)
        policy.note_applied_button(DASH)
        for decision in range(4):
            obs = fight() | {"hero": {"x": 0, "y": 0, "angle": 90, "hp": 100}, "elapsed_frames": frames}
            fired = {"firedAgo": 0.05} if decision == 3 else {}
            obs["enemies"] = [{"los": True, "boss": True, "hpFrac": 0.9, "angle": 270} | MAIN | fired]
            button = int(policy.act(obs)[1])
        assert (button == DASH) is ready


def test_the_recharge_takes_085_s_of_game_time():
    for last, ready in ((1, False), (2, True)):  # 0.80 s and 0.85 s after the dash
        policy = HeuristicPolicy()
        policy.act(fight())
        policy.note_applied_button(DASH)
        for frames in (5, 5, 5, last):
            policy.act(fight() | {"elapsed_frames": frames})
        assert (policy._dash_wait == 0) is ready


def test_a_reset_forgets_when_he_dashed():
    policy = HeuristicPolicy()
    policy.act(fight())
    policy.note_applied_button(DASH)
    policy.reset()
    assert policy._dash_at is None and not policy._dash_wait


def test_other_rooms_still_count_the_dash_recharge_in_decisions():
    for room, wait in (("B_Boss01", 0), ("B_Combat01", 3), ("A_Boss01", 3)):
        policy = HeuristicPolicy()
        obs = fight() | {"elapsed_frames": 5}
        obs["room"]["name"] = room
        policy.act(obs)
        policy.note_applied_button(DASH)
        for _ in range(4):
            policy.act(obs)
        assert policy._dash_wait == wait
