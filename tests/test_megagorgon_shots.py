"""Megagorgon petrifying shots in B_MiniBoss01 (handoff 152), through policy.act."""
import math

import numpy as np
import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE
from agent.env.navigation import COMBAT_GUARD_STEP, combat_direction
from agent.policy import HeuristicPolicy
from agent.policy.petrify_shots import PetrifyShots

ROOM = "B_MiniBoss01"
GORGON = (400, 0)


def scene(hero, *, gorgon=GORGON, angle=180, pose=None, fired=None, room=ROOM, crusher=None, frames=None,
          petrified=False):
    enemy = {"x": gorgon[0], "y": gorgon[1], "id": 1, "name": "HitAndRunUnitElite", "angle": angle, "los": True}
    if pose is not None:
        enemy["windup"] = {"kind": "pose", "name": "EnemyMedusaHeadFireHitAndRun", "ago": pose}
    if fired is not None:
        enemy["firedAgo"] = fired
    obs = {"hero": {"x": hero[0], "y": hero[1], "angle": 0, "hp": 100, "castAmmo": 0, "petrified": petrified},
           "enemies": [enemy], "room": {"name": room, "depth": 20, "combat": True}}
    if crusher is not None:
        obs["enemies"].append({"x": crusher[0], "y": crusher[1], "id": 2, "name": "CrusherUnitElite",
                               "windup": {"kind": "fx", "name": "FallingCrusherShadow", "ago": crusher[2]}})
    if frames is not None:
        obs["elapsed_frames"] = frames
    return obs


def fight(lanes, ticks=1, room=ROOM, seconds=2.2):
    """Fire one volley at a moving hero. The shots here fly by the game's
    numbers, separately from the policy's own estimate."""
    policy = HeuristicPolicy(infer_stalls=False)
    hero, shots, hits, buttons = (0.0, 0.0), [], 0, []
    policy.act(scene(hero, pose=0.45, room=room))
    launches = [0.05 + 0.3 * tick for tick in range(ticks)]
    immune = dash = None
    for step in range(round(seconds / 0.1)):
        now = 0.1 * (step + 1)
        bearing = math.atan2(GORGON[1] - hero[1], hero[0] - GORGON[0])
        while launches and launches[0] <= now:
            launched = launches.pop(0)
            for lane in lanes:
                heading = bearing + math.radians(lane)
                shots.append([GORGON[0] + 70 * math.cos(heading), GORGON[1] - 70 * math.sin(heading), heading])
        ago = round(now - launched, 2)
        move, button, _ = policy.act(scene(hero, angle=math.degrees(bearing) % 360, fired=ago, room=room, frames=2))
        buttons.append(int(button))
        ux, uy = combat_direction(move - 1) if move else (0, 0)
        if button == DASH:
            immune, dash = now + 0.24, (now + 0.21, ux, uy)
        for tick in range(4):
            at = now + 0.025 * (tick + 1)
            if dash and at <= dash[0] + 1e-9:
                hero = hero[0] + dash[1] * 300 / 8.4, hero[1] + dash[2] * 300 / 8.4
            elif button != DASH:
                hero = hero[0] + ux * 13.5, hero[1] + uy * 13.5
            for shot in list(shots):
                turn = math.remainder(math.atan2(shot[1] - hero[1], hero[0] - shot[0]) - shot[2], math.tau)
                limit = math.radians(75) * 0.025
                shot[2] += max(-limit, min(limit, turn))
                shot[0] += 450 * 0.025 * math.cos(shot[2])
                shot[1] -= 450 * 0.025 * math.sin(shot[2])
                if math.dist(shot[:2], hero) <= 30 and (immune is None or at > immune):
                    hits += 1
                    shots.remove(shot)
    return hits, buttons


def test_spread_is_dodged():
    hits, _ = fight((-50, -30, -10, 10, 30, 50))
    assert hits == 0


def test_spray_costs_at_most_one_of_five():
    hits, _ = fight((0,), ticks=5, seconds=3.2)
    assert hits <= 1


def test_shots_in_other_rooms_are_left_to_the_ordinary_policy():
    # The evidence covers only this room, so he walks on into the spread.
    _, buttons = fight((-50, -30, -10, 10, 30, 50), room="B_Combat05")
    assert DASH not in buttons


def test_swings_continue_while_shots_are_in_the_air():
    policy = HeuristicPolicy(infer_stalls=False)
    near = (200, 0)
    policy.act(scene((0, 0), gorgon=near, pose=0.45))
    swings = 0
    for step in range(16):
        ago = round(0.05 + 0.1 * (step % 3), 2)
        _, button, _ = policy.act(scene((0, 0), gorgon=near, fired=ago, frames=2))
        swings += button == ATTACK
    assert swings >= 2


def test_launch_seen_while_petrified_is_dodged_once_free():
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(scene((0, 0), pose=0.45))
    for step in range(5):
        policy.act(scene((0, 0), fired=round(0.05 + 0.1 * step, 2), frames=2, petrified=True))
    move, button, _ = policy.act(scene((0, 0), fired=0.55, frames=2))
    assert move and button == DASH


@pytest.mark.parametrize("offset", [(40, 0), (-40, 30), (200, 0)])
def test_dodge_never_enters_a_crusher_blast(offset):
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(scene((0, 0), pose=0.45))

    def gap(point):
        return math.hypot(point[0] - offset[0], (point[1] - offset[1]) / 0.6)

    for step in range(6):
        ago = round(0.05 + 0.1 * step, 2)
        move, button, _ = policy.act(scene((0, 0), fired=ago, frames=2, crusher=(*offset, ago)))
        assert move  # he never stands in the blast to wait for a shot
        ux, uy = combat_direction(move - 1)
        reach = 300 if button == DASH else COMBAT_GUARD_STEP
        assert gap((ux * reach, uy * reach)) > gap((0, 0))


def test_crusher_escape_is_unchanged_by_a_megagorgon_without_shots():
    obs = scene((100, 200), gorgon=(900, 200), crusher=(140, 200, 0.03))
    np.testing.assert_array_equal(HeuristicPolicy(infer_stalls=False).act(obs)[:2], [3, DASH])


def test_without_shots_he_keeps_approaching():
    move, button, _ = HeuristicPolicy(infer_stalls=False).act(scene((0, 0)))
    assert move == 1 and button == IDLE


def volley(gorgon, *, shoots=True, steps=6, before=0, ammo=None, infer_stalls=False, **extra):
    """(move, button) of each decision in front of one volley, hero at the origin.

    `before` decisions pass first. Casts are ready from step `ammo` on."""
    policy = HeuristicPolicy(infer_stalls=infer_stalls)
    angle = math.degrees(math.atan2(gorgon[1], -gorgon[0]))

    def act(step=-1, **cue):
        obs = scene((0, 0), gorgon=gorgon, angle=angle, frames=2, **cue)
        obs["hero"]["castAmmo"] = 2 if ammo is not None and step >= ammo else 0
        return tuple(int(value) for value in policy.act(obs)[:2])

    for _ in range(before):
        act()
    act(pose=0.45)
    actions = []
    for step in range(steps):
        ago = round(0.05 + 0.1 * step, 2)
        cues = {key: value(ago) for key, value in extra.items()}
        actions.append(act(step, fired=ago if shoots else None, **cues))
    return actions


# 1. Touchdown escape

@pytest.mark.parametrize("offset", [(40, 0), (-40, 30), (200, 0)])
@pytest.mark.parametrize("gorgon", [(400, 0), (0, -350), (-300, 200), (250, 250)])
def test_shots_never_change_the_way_out_of_a_touchdown(offset, gorgon):
    crusher = {"crusher": lambda ago: (*offset, ago)}
    assert volley(gorgon, **crusher) == volley(gorgon, shoots=False, **crusher)


# 2. Invulnerability

@pytest.mark.parametrize("before", [2, 3])
@pytest.mark.parametrize("ammo", [None, 0])
def test_no_swing_or_cast_before_the_dash_protection_ends(before, ammo):
    # In sword reach of the Megagorgon, with the next swing nearly due.
    buttons = [button for _, button in volley((200, 0), before=before, ammo=ammo, steps=12)]
    dash = buttons.index(DASH)
    assert buttons[dash + 1:dash + 3] == [IDLE, IDLE]
    assert ATTACK in buttons[dash + 3:dash + 6]  # and the hold is short


def test_the_hold_ends_even_if_the_frame_clock_stalls():
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(scene((0, 0), gorgon=(200, 0), pose=0.45))
    buttons = []
    for step in range(16):
        stalled = DASH in buttons
        obs = scene((0, 0), gorgon=(200, 0), fired=round(0.05 + 0.1 * step, 2), frames=0 if stalled else 2)
        buttons.append(int(policy.act(obs)[1]))
    assert ATTACK in buttons[buttons.index(DASH) + 1:]


# 3. Other passes

def test_a_cast_is_not_dropped_for_a_dodge():
    # The third decision casts. The shots are then close enough for a dash.
    quiet = volley((350, 0), shoots=False, ammo=0, steps=3)
    assert quiet[2][1] == CAST
    assert volley((350, 0), ammo=0, steps=3) == quiet


def test_stall_recovery_is_left_alone():
    # He has been pushing against something for a while when the shots come.
    quiet = volley((400, 0), shoots=False, before=14, infer_stalls=True, steps=4)
    assert volley((400, 0), before=14, infer_stalls=True, steps=4) == quiet


def test_walks_and_dashes_stay_out_of_mapped_pits(monkeypatch):
    checked = []

    def pits(self, obs, position, move, *, reach=None):
        checked.append((move, reach))
        return False

    free = volley((400, 0))
    assert any(action != (1, IDLE) for action in free)
    monkeypatch.setattr(HeuristicPolicy, "_dash_clears_pits", pits)
    assert volley((400, 0)) == volley((400, 0), shoots=False)
    assert {reach for _, reach in checked} >= {None, COMBAT_GUARD_STEP}


# 4. Volleys

def head(ident, position, *, fired=None, angle=180):
    unit = {"id": ident, "name": "HitAndRunUnitElite", "x": position[0], "y": position[1], "angle": angle}
    return unit if fired is None else {**unit, "firedAgo": fired}


def track(*frames):
    """Feed (time, heads) pairs with the hero far enough not to be hit."""
    shots = PetrifyShots()
    for now, heads in frames:
        shots.observe((ROOM, 20), now, (0, 0), heads)
    return shots


def weights(shots):
    return sorted(round(shot.weight, 3) for shot in shots.shots)


UNKNOWN = sorted([0.5] * 6 + [0.167] * 3)


def test_an_idle_head_does_not_settle_another_heads_volley():
    near, far = (700, 0), (-700, 0)
    shots = track((0.0, [head(1, near), head(2, far)]), (0.1, [head(1, near, fired=0.05), head(2, far)]),
                  (0.2, [head(1, near, fired=0.15), head(2, far)]))
    assert weights(shots) == UNKNOWN


def test_an_idle_second_head_does_not_change_the_dodge():
    def actions(*others):
        policy = HeuristicPolicy(infer_stalls=False)
        taken = []
        for step in range(8):
            obs = scene((0, 0), gorgon=(300, 0), fired=round(0.05 + 0.1 * step, 2), frames=2)
            obs["enemies"] += [{**head(9, where), "los": False} for where in others]
            taken.append(tuple(int(value) for value in policy.act(obs)[:2]))
        return taken

    assert DASH in [button for _, button in actions()]
    assert actions((-1000, 0)) == actions()


def test_a_second_tick_settles_only_its_own_volley():
    near, far = (700, 0), (-700, 0)
    shots = track((0.0, [head(1, near), head(2, far)]),
                  (0.1, [head(1, near, fired=0.05), head(2, far, fired=0.05, angle=0)]),
                  (0.4, [head(1, near, fired=0.05), head(2, far, fired=0.35, angle=0)]))
    # Head 1 sprays: two pellets, each certain, in one of three lanes.
    assert weights(shots) == sorted([0.333] * 6 + UNKNOWN)


def test_no_second_tick_means_a_spread():
    shots = track((0.0, [head(1, (700, 0))]), *(
        (0.1 * step, [head(1, (700, 0), fired=0.1 * step - 0.05)]) for step in range(1, 7)))
    assert weights(shots) == [1.0] * 6


@pytest.mark.parametrize("rate", [0.3, 1.4])
def test_clock_drift_does_not_invent_a_launch(rate):
    # firedAgo runs on the game's clock, the policy on bridge frames.
    shots = track((0.0, [head(1, (700, 0))]), *(
        (0.1 * step, [head(1, (700, 0), fired=0.05 + rate * 0.1 * (step - 1))]) for step in range(1, 4)))
    assert weights(shots) == UNKNOWN


def test_later_ticks_stay_with_their_own_head():
    # Head 1 sprays; head 2 fires a spread in between, which settles later.
    near, far = (700, 0), (-700, 0)
    frames = [(0.0, [head(1, near), head(2, far, angle=0)])]
    for step in range(1, 8):
        now = 0.1 * step
        one = (now - 0.05) % 0.3
        two = now - 0.15
        frames.append((now, [head(1, near, fired=one), head(2, far, angle=0, **({"fired": two} if two > 0 else {}))]))
    shots = track(*frames)
    assert weights(shots) == sorted([1.0] * 6 + [0.333] * 9)


def test_a_new_visit_forgets_the_shots():
    shots = track((0.0, [head(1, (700, 0))]), (0.1, [head(1, (700, 0), fired=0.05)]))
    assert shots.shots
    shots.observe((ROOM, 21), 0.2, (0, 0), [])
    assert not shots.shots


# 5. Only what he can see

def test_a_launch_off_camera_starts_no_estimate():
    for where in ((1100, 0), (0, -600)):
        assert not track((0.0, [head(1, where)]), (0.1, [head(1, where, fired=0.05)])).shots
    # Nor when that head comes into view just afterwards.
    late = track((0.0, [head(1, (1100, 0))]), (0.1, [head(1, (1100, 0), fired=0.05)]),
                 (0.2, [head(1, (900, 0), fired=0.15)]))
    assert not late.shots
    assert volley((0, -600)) == volley((0, -600), shoots=False)


# 6. Every yield and veto, set just before the dodge decides

def dodges(monkeypatch, prepare=None, **patched):
    """The replacement actions the dodge makes for one standing hero."""
    original, made = HeuristicPolicy._dodge_petrify, []

    def wrapped(self, obs, position, movement, button, check_walk):
        with monkeypatch.context() as patch:
            for name, value in patched.items():
                patch.setattr(self, name, value, raising=True)
            if prepare:
                obs, check_walk = prepare(obs, check_walk)
            action = original(self, obs, position, 0, IDLE, check_walk)
        if action != (0, IDLE):
            made.append(action[1])
        return 0, IDLE

    with monkeypatch.context() as patch:
        patch.setattr(HeuristicPolicy, "_dodge_petrify", wrapped)
        volley((400, 0), steps=8)
    return made


def refuse(*args, **kwargs):
    return False


def test_the_free_hero_walks_and_dashes_here(monkeypatch):
    made = dodges(monkeypatch)
    assert DASH in made and IDLE in made


@pytest.mark.parametrize("state", [
    {"_leaving_lava": True}, {"_emergency_move": True}, {"_brimstone_escape": True}, {"_spawn_walks": []},
    {"_hold_spawn_position": True}, {"_stall_origin": (0, 0)}, {"_sword_chain": ()}], ids=lambda state: next(iter(state)))
def test_the_dodge_yields_to_other_passes(monkeypatch, state):
    assert not dodges(monkeypatch, **state)


def test_the_dodge_yields_in_lava(monkeypatch):
    assert not dodges(monkeypatch, lambda obs, check: ({**obs, "hero": {**obs["hero"], "lava": True}}, check))


@pytest.mark.parametrize("name", ["_walk_clears_walls", "_lava_dash_ok", "_touchdown_step_safe"])
def test_no_dash_that_a_check_refuses(monkeypatch, name):
    assert DASH not in dodges(monkeypatch, **{name: refuse})


def test_no_walk_that_a_check_refuses(monkeypatch):
    assert IDLE not in dodges(monkeypatch, _gap_veto=refuse)
    assert IDLE not in dodges(monkeypatch, lambda obs, check: (obs, refuse))
    assert IDLE not in dodges(monkeypatch, _touchdown_step_safe=refuse)
