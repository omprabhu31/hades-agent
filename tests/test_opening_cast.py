"""One stone on the way in to Bombers and Brimstones (handoff 178)."""
import math

import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE
from agent.env.observations import nearest_units
from agent.policy import HeuristicPolicy, UnstickPolicy
from agent.policy.heuristic import _CAST_ROOT_SECONDS, _SHOT_LOOKAHEAD, _shot_zone

BOMBER, BRIMSTONE, WITCH = "BloodlessGrenadierElite", "HeavyRanged", "LightRanged"
MINIBOSS = "HeavyRangedSplitterMiniboss"


def scene(distance=400, name=BRIMSTONE, ammo=3, room="A_Combat03", **enemy):
    return {
        "room": {"name": room, "depth": 3, "combat": True},
        "hero": {"x": 100, "y": 200, "angle": 0, "hp": 40, "castAmmo": ammo},
        "enemies": [{"id": 1, "name": name, "x": 100 + distance, "y": 200, "los": True, **enemy}],
    }


def act(obs, policy=None):
    return tuple(int(value) for value in (policy or HeuristicPolicy()).act(obs))


@pytest.mark.parametrize("name", [BOMBER, "BloodlessGrenadier", BRIMSTONE, "HeavyRangedElite", MINIBOSS])
def test_casts_at_a_bomber_or_a_brimstone_on_the_way_in(name):
    assert act(scene(name=name)) == (0, CAST, 0)


@pytest.mark.parametrize("name", [WITCH, "LightRangedElite", "Swarmer"])
def test_witches_and_numbskulls_are_still_closed_on(name):
    assert act(scene(name=name)) == (1, IDLE, 0)


@pytest.mark.parametrize("distance, button", [(280, IDLE), (281, CAST), (550, CAST), (551, IDLE)])
def test_range(distance, button):
    assert act(scene(distance)) == ((0, CAST, 0) if button == CAST else (1, IDLE, 0))


def test_crush_shot_keeps_its_shorter_range():
    for distance, button in ((440, CAST), (441, IDLE)):
        obs = scene(distance)
        obs["hero"]["traits"] = [{"name": "AphroditeRangedTrait", "slot": "Ranged"}]
        assert act(obs)[1] == button


@pytest.mark.parametrize("change", [
    {"ammo": 0}, {"los": False}, {"invulnerable": True}, {"beamFiredAgo": 0.05},
    {"windup": {"name": "HeavyRangedCharge", "ago": 0.1}},
])
def test_no_cast_without_a_stone_a_clear_line_and_a_quiet_enemy(change):
    assert act(scene(**change))[1] != CAST


def test_any_wind_up_on_screen_holds_it_back_and_one_off_screen_does_not():
    obs = scene(300)
    obs["enemies"].append({"id": 2, "name": "HeavyMelee", "x": 100, "y": 530, "los": True})
    assert act(obs)[1] == CAST
    obs["enemies"][1]["windup"] = {"name": "SomeCharge", "ago": 0.1}
    assert act(obs)[1] == IDLE
    obs["enemies"][1]["y"] = 9000
    assert act(obs)[1] == CAST


def test_the_nearest_enemy_on_screen_decides():
    obs = scene()
    obs["enemies"].append({"id": 2, "name": WITCH, "x": 100, "y": 200 - 350, "los": True})
    assert act(obs)[1] == IDLE
    obs["enemies"][1]["y"] = 200 - 450
    assert act(obs)[1] == CAST


def test_an_enemy_outside_the_picture_does_not_decide():
    obs = scene()
    obs["enemies"].append({"id": 2, "name": WITCH, "x": 100, "y": 200 - 350, "los": True})
    policy = HeuristicPolicy()
    act(scene(900), policy)
    hero, targets = obs["hero"], nearest_units(obs["hero"], obs["enemies"])
    assert policy._opening_cast_aim(obs, hero, hero, (100, 200), 0.0, targets, []) is None
    obs["view"] = {"x": 100, "y": 650, "halfWidth": 1000, "halfHeight": 600}
    assert policy._opening_cast_aim(obs, hero, hero, (100, 200), 0.0, targets, []) == 0


def test_an_ordinary_cast_keeps_its_own_target():
    obs = scene(300, name=BOMBER)
    obs["enemies"].append({"id": 2, "name": "FreezeShotUnit", "x": 100, "y": 200 - 350, "los": True})
    assert act(obs) == (3, CAST, 2)


def bolt(x, y, direction):
    return {"kind": "bolt", "x": x, "y": y, "direction": direction, "age": 0.3}


def cast_aim(obs, policy=None):
    if policy is None:
        policy = HeuristicPolicy()
        act(scene(900), policy)
    enemy = obs["enemies"][0]
    targets = [(400.0, 400.0, 0.0, enemy)]
    return policy._opening_cast_aim(obs, obs["hero"], obs["hero"], (100, 200), 0.0, targets, [])


def test_a_drawn_shot_that_arrives_before_the_root_ends_holds_it_back():
    obs = scene()
    shot = bolt(100 + 400, 200, 180)
    assert _shot_zone(shot, _SHOT_LOOKAHEAD).clearance((100, 200), (100, 200)) >= 1  # no dodge yet
    obs["shots"] = [shot]
    assert cast_aim(obs) is None
    obs["shots"] = [bolt(100 + 400, 200, 0)]  # flying away
    assert cast_aim(obs) == 0
    obs["shots"] = [bolt(100 + 400, 500, 180)]  # passes beside him
    assert cast_aim(obs) == 0


def test_a_shot_already_on_him_is_dodged_not_answered():
    obs = scene()
    obs["shots"] = [bolt(100 + 200, 200, 180)]
    assert act(obs)[1] != CAST


def test_the_state_of_the_fight_can_hold_it_back():
    def policy(**state):
        made = HeuristicPolicy()
        act(scene(900), made)
        for name, value in state.items():
            setattr(made, name, value)
        return made

    assert cast_aim(scene(), policy()) == 0
    assert cast_aim(scene(), policy(_under_lightning=True)) is None
    assert cast_aim(scene(), policy(_stall_origin=(100, 200))) is None  # the stall search has its own cast
    assert cast_aim(scene(), policy(_spawner_pursuit=("room", 1, "x"))) is None
    beam = {"est": True, "x": 900, "y": 900, "estBearing": 0.0, "firedAt": 0.1}
    assert cast_aim({**scene(), "beams": [beam]}) is None


def test_a_fuse_on_the_line_holds_it_back():
    obs = scene()
    obs["breakables"] = [{"name": "BlastCubeFusedRegenerating", "x": 100 + 200, "y": 200}]
    assert act(obs)[1] != CAST


def test_a_threat_zone_anywhere_near_holds_it_back(monkeypatch):
    monkeypatch.setattr(HeuristicPolicy, "_evade_ranged", lambda *_, **__: None)
    assert act(scene())[1] == CAST
    monkeypatch.setattr(HeuristicPolicy, "_ranged_threats", lambda *_: ([Lane(5)], False))
    assert act(scene())[1] == IDLE


class Lane:
    def __init__(self, clearance):
        self.value = clearance

    def clearance(self, start, end):
        return self.value


@pytest.mark.parametrize("clearance, cast", [(0.5, False), (1.5, True)])
def test_a_wave_lane_over_him_holds_it_back(clearance, cast):
    policy = HeuristicPolicy()
    act(scene(900), policy)
    policy._wave_lanes = [Lane(clearance)]
    assert (cast_aim(scene(), policy) == 0) is cast


class Lava:
    magma = ()

    def __init__(self, grid, crossed):
        self.grid, self.crossed = grid, crossed

    def intervals(self, start, end, **_):
        return [(0, 1)] if self.crossed else []


@pytest.mark.parametrize("room, lava, vignette, cast", [
    ("B_Combat04", Lava(object(), False), False, True),
    ("B_Combat04", Lava(object(), True), False, False),   # lava under him or on the line
    ("B_Combat04", Lava(None, False), False, False),      # the room is not mapped
    ("B_Combat04", None, False, False),
    ("B_Combat04", Lava(object(), False), True, False),   # the burning vignette is drawn
    ("A_Combat03", None, False, True),
])
def test_no_cast_in_or_across_lava(room, lava, vignette, cast):
    policy = HeuristicPolicy()
    act(scene(900), policy)
    policy._lava_view = lava
    obs = scene(name=BOMBER, room=room)
    obs["hero"]["lava"] = vignette
    assert (cast_aim(obs, policy) == 0) is cast


def test_a_wall_on_the_line_holds_it_back(monkeypatch):
    monkeypatch.setattr(HeuristicPolicy, "_adjacent_attack_clear", lambda *_: False)
    assert act(scene())[1] != CAST


def test_it_only_replaces_the_walk_that_was_planned():
    policy = HeuristicPolicy()
    policy._opening_cast, policy._game_now = ((1, IDLE, 0), 3), 5.0
    for action in ((2, IDLE, 0), (1, DASH, 0), (1, ATTACK, 0), (0, IDLE, 0)):
        assert policy._cast_on_approach(*action) == action
    assert policy._cast_on_approach(1, IDLE, 0) == (0, CAST, 3)


def run(policy, frames, **change):
    actions = []
    for frame in frames:
        obs = scene(**change)
        obs["elapsed_frames"] = 2 if frame else 0
        actions.append(act(obs, policy))
    return actions


def test_he_stands_through_the_root_then_casts_again():
    # Walking keys during the root would look like a stall and turn him aside.
    policy = UnstickPolicy(HeuristicPolicy())
    actions = run(policy, range(1))
    assert policy.reflex_movement  # Unstick must not turn him aside
    actions += run(policy, range(1, 9))
    held = math.ceil(_CAST_ROOT_SECONDS / 0.1 - 1e-6) - 1
    assert actions[0] == (0, CAST, 0)
    assert actions[1:1 + held] == [(0, IDLE, 0)] * held
    assert actions[1 + held] == (0, CAST, 0)


def test_with_the_last_stone_gone_he_walks_on_after_the_root():
    policy = UnstickPolicy(HeuristicPolicy())
    run(policy, range(1), ammo=1)
    actions = run(policy, range(1, 9), ammo=0)
    assert actions[:6] == [(0, IDLE, 0)] * 6 and actions[6:] == [(1, IDLE, 0)] * 2


def test_circling_a_bomber_goes_on_during_the_root():
    policy = HeuristicPolicy()
    run(policy, range(1), name=BOMBER)
    actions = run(policy, range(1, 4), name=BOMBER, distance=200)
    assert actions[0][1] == ATTACK and all(move for move, _, _ in actions[1:])


def test_a_swing_is_not_held_back_by_the_root():
    policy = HeuristicPolicy()
    run(policy, range(1))
    assert run(policy, range(1, 2), distance=200)[0][1] == ATTACK


def test_no_second_press_while_an_ordinary_cast_roots_him():
    policy = HeuristicPolicy()
    assert run(policy, range(1), name="HeavyMelee")[0] == (1, CAST, 0)
    actions = run(policy, range(1, 8))
    assert [button for _, button, _ in actions].index(CAST) == 6
    assert actions[0] == (1, IDLE, 0)  # and no hold: ordinary casts behave as before
