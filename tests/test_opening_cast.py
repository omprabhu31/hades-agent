"""One stone on the way in to Bombers and Brimstones (handoff 178)."""
import math
from types import SimpleNamespace

import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE
from agent.env.camera_view import on_screen as _in_view
from agent.env.observations import nearest_units
from agent.policy import HeuristicPolicy, UnstickPolicy
from agent.policy.heuristic import _CAST_ROOT_SECONDS, _SHOT_LOOKAHEAD, _fuse_rows, _shot_zone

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


def test_a_beam_another_brimstone_just_fired_holds_it_back():
    obs = scene(300)
    obs["enemies"].append({"id": 2, "name": BRIMSTONE, "x": 100, "y": 530, "los": True})
    assert cast_aim(obs) == 0
    obs["enemies"][1]["beamFiredAgo"] = 0.05
    assert cast_aim(obs) is None


def test_the_nearest_enemy_on_screen_decides():
    obs = scene()
    obs["enemies"].append({"id": 2, "name": WITCH, "x": 100, "y": 200 - 350, "los": True})
    assert act(obs)[1] == IDLE
    obs["enemies"][1]["y"] = 200 - 450
    assert act(obs)[1] == CAST


def ready(**state):
    """A policy in the fight, with parts of its state set by hand."""
    policy = HeuristicPolicy()
    act(scene(900), policy)
    for name, value in state.items():
        setattr(policy, name, value)
    return policy


def cast_aim(obs, policy=None, move=1):
    """The aim `_choose` would get, or None if anything holds the cast back."""
    policy = policy or ready()
    hero, position = obs["hero"], (100, 200)
    targets = nearest_units(hero, obs["enemies"])
    shown = [row for row in targets if _in_view(hero, obs["room"]["name"], row[3], margin=0, view=obs.get("view"))]
    fuses = _fuse_rows(nearest_units(hero, obs.get("breakables", [])))
    if policy._rooting_exposed(obs, hero, position, shown, fuses):
        return None
    return policy._opening_cast_aim(obs, hero, position, 0.0, shown, targets, fuses, move)


def test_an_enemy_outside_the_picture_does_not_decide():
    obs = scene()
    obs["enemies"].append({"id": 2, "name": WITCH, "x": 100, "y": 200 - 350, "los": True})
    assert act(obs)[1] == IDLE
    obs["view"] = {"x": 100, "y": 650, "halfWidth": 1000, "halfHeight": 600}
    assert act(obs)[1] == CAST


def test_an_ordinary_cast_keeps_its_own_target():
    obs = scene(300, name=BOMBER)
    obs["enemies"].append({"id": 2, "name": "FreezeShotUnit", "x": 100 + 250, "y": 200 - 250, "los": True})
    assert act(obs) == (2, CAST, 1)


def bolt(x, y, direction):
    return {"kind": "bolt", "x": x, "y": y, "direction": direction, "age": 0.3}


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
    # The next decision comes a step later, so that step counts as well.
    shot = bolt(100 + 440, 200, 180)
    assert _shot_zone(shot, _CAST_ROOT_SECONDS).clearance((100, 200), (100, 200)) >= 1
    obs["shots"] = [shot]
    assert cast_aim(obs) is None


def test_a_shot_already_on_him_is_dodged_not_answered():
    obs = scene()
    obs["shots"] = [bolt(100 + 200, 200, 180)]
    assert act(obs)[1] != CAST


def test_the_state_of_the_fight_can_hold_it_back():
    assert cast_aim(scene()) == 0
    assert cast_aim(scene(), ready(_under_lightning=True)) is None
    bomb = SimpleNamespace(margin=1.0, clearance=lambda *_: 0.0)
    assert cast_aim(scene(), ready(_lob_zones=[("mortar", bomb, 99.0)])) is None
    assert cast_aim(scene(), ready(_stall_origin=(100, 200))) is None  # the stall search has its own cast
    assert cast_aim(scene(), ready(_spawner_pursuit=("room", 1, "x"))) is None
    assert cast_aim(scene(), ready(_island_repositioning=True)) is None
    pulse = ready(approach_pulse=True, _following_approach=True)
    assert cast_aim(scene(), pulse) == 0
    pulse._combat_approach.short_bank_pulse = True  # a short tap beside a lava bank
    assert pulse.short_bank_pulse and cast_aim(scene(), pulse) is None
    beamed = ready()
    beamed._brimstones.beams[7] = "a beam somewhere"
    assert cast_aim(scene(), beamed) is None


@pytest.mark.parametrize("name, x, y, cast", [
    ("SpikeTrap", 100, 200, False), ("SpikeTrap", 80, 200, False),  # on it, and the walk leaves it
    ("SpikeTrap", 100, 200 + 139, False), ("SpikeTrap", 100, 200 + 141, True),
    ("AxeTrap", 100, 200 + 180, False), ("AxeTrap", 100, 200 + 200, True),
    ("SawTrap", 100, 900, False),  # its lane runs past him
])
def test_he_does_not_root_on_a_trap(name, x, y, cast):
    obs = scene()
    obs["traps"] = [{"name": name, "x": x, "y": y, "angle": 90}]
    assert (cast_aim(obs) == 0) is cast
    if name == "SpikeTrap":
        assert (act(obs)[1] == CAST) is cast
        obs["traps"][0]["disabled"] = True
        assert act(obs)[1] == CAST


@pytest.mark.parametrize("fusing", [False, True])
@pytest.mark.parametrize("x, y, cast", [(40, 200, False), (100, 320, False), (100, 405, True), (-310, 200, True)])
def test_he_does_not_root_in_a_bombs_blast(x, y, cast, fusing):
    # Beside or behind him, so off the line of fire. The blast is 400 wide and half as high.
    obs = scene()
    obs["breakables"] = [{"name": "BlastCubeFused", "x": x, "y": y, "fusing": fusing}]
    assert (act(obs)[1] == CAST) is cast


@pytest.mark.parametrize("contact, seconds, cast", [
    ((100, 200), 0.5, False), ((300, 230), 0.5, False), ((300, 600), 0.5, True), ((100, 200), -0.1, True),
])
def test_a_recent_lava_contact_under_him_or_on_the_line_holds_it_back(contact, seconds, cast):
    policy = ready()
    policy._recent_lava_contact = contact, policy._game_now + seconds, False
    assert (cast_aim(scene(), policy) == 0) is cast


def test_a_fuse_on_the_line_holds_it_back():
    obs = scene()
    obs["breakables"] = [{"name": "BlastCubeFusedRegenerating", "x": 100 + 200, "y": 200}]
    assert act(obs)[1] != CAST
    # Out of reach of him and of the enemy, but a stone that flies on would light it.
    obs = scene(281)
    obs["breakables"] = [{"name": "ImpulseMine", "x": 100 + 200, "y": 200 + 5000}]
    assert cast_aim(obs) == 0
    obs["breakables"][0]["y"] = 200
    assert cast_aim(obs) is None


def test_a_small_mine_on_the_line_does_not():
    """It goes off where it lies, for 5 HP at most (handoff 273)."""
    obs = scene()
    obs["breakables"] = [{"name": "BloodMine", "x": 100 + 200, "y": 200}]
    assert act(obs)[1] == CAST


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
    ("A_Combat03", Lava(None, True), False, False),       # temporary lava in any room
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
    policy._opening_cast, policy._game_now = ((1, IDLE, 0), 3, False, None), 5.0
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


@pytest.mark.parametrize("ammo_after", [2, 3])  # 3: the stone was never thrown
def test_he_stands_through_the_root_and_walks_on(ammo_after):
    # Walking keys during the root would look like a stall and turn him aside.
    policy = UnstickPolicy(HeuristicPolicy())
    actions = run(policy, range(1))
    assert policy.reflex_movement  # Unstick must not turn him aside
    actions += run(policy, range(1, 9), ammo=ammo_after)
    assert actions == [(0, CAST, 0)] + [(0, IDLE, 0)] * 6 + [(1, IDLE, 0)] * 2


def test_one_stone_per_enemy_until_it_has_fallen_out():
    policy = HeuristicPolicy(infer_stalls=False)
    assert run(policy, range(1))[0][1] == CAST
    stayed = [button for _, button, _ in run(policy, range(1, 170))]
    assert stayed.index(CAST) in (159, 160)  # 16 s after the first
    other = scene()
    other["enemies"][0]["id"], other["elapsed_frames"] = 2, 20
    assert act(other, policy)[1] == CAST


def test_the_same_id_in_another_room_visit_is_another_enemy():
    policy = HeuristicPolicy(infer_stalls=False)
    run(policy, range(9))
    obs = scene()
    obs["room"]["depth"], obs["elapsed_frames"] = 4, 2
    assert act(obs, policy)[1] == CAST


@pytest.mark.parametrize("move, cast", [(1, True), (2, True), (8, True), (3, False), (5, False), (7, False)])
def test_the_walk_it_replaces_leads_to_the_enemy(move, cast):
    assert (cast_aim(scene(), move=move) == 0) is cast


def test_a_plan_does_not_outlive_its_decision(monkeypatch):
    policy = ready()
    policy._opening_cast = (1, IDLE, 0), 0, False, ("room", 1)
    monkeypatch.setattr(policy, "_choose", lambda *_: (1, IDLE, 0))  # an earlier branch, e.g. a dodge
    assert act(scene(), policy) == (1, IDLE, 0)


def test_the_cast_is_not_sent_as_a_timed_pulse(monkeypatch):
    policy = ready()
    choose = policy._choose

    def pulse(*args):
        action = choose(*args)
        policy.approach_pulse = True
        return action

    monkeypatch.setattr(policy, "_choose", pulse)
    assert act(scene(), policy)[1] == CAST and policy.approach_pulse is False


def test_circling_a_bomber_goes_on_during_the_root():
    policy = HeuristicPolicy()
    run(policy, range(1), name=BOMBER)
    actions = run(policy, range(1, 4), name=BOMBER, distance=200)
    assert actions[0][1] == ATTACK and all(move for move, _, _ in actions[1:])


def test_a_swing_is_not_held_back_by_the_root():
    policy = HeuristicPolicy()
    run(policy, range(1))
    assert run(policy, range(1, 2), distance=200)[0][1] == ATTACK


def later(policy, **change):
    return run(policy, range(1, 2), **change)[0]


def test_no_hold_without_a_cast_that_was_sent(monkeypatch):
    policy = ready(_previous_button=CAST)
    assert act(scene(), policy) == (1, IDLE, 0)
    assert later(policy) == (0, CAST, 0)  # the key is up again
    # A later step that takes the cast's place must not leave a hold behind.
    policy = ready()
    policy._brimstones.beams = {1: None}
    monkeypatch.setattr(policy, "estimate_brimstone", lambda *_: [])
    monkeypatch.setattr(HeuristicPolicy, "_rooting_exposed", lambda *_: False)
    monkeypatch.setattr(policy, "_off_brimstone",
                        lambda obs, position, action, fuses: (3, IDLE, 0) if action[1] == CAST else action)
    assert act(scene(), policy) == (3, IDLE, 0)
    assert policy._opening_cast_until < 0 and policy._cast_at < 0


@pytest.mark.parametrize("threat", [
    {"windup": {"name": "HeavyRangedCharge", "ago": 0.1}}, {"plate": True}, {"bomb": True}, {"shot": True},
])
def test_a_new_threat_ends_the_hold(threat):
    policy = HeuristicPolicy()
    act(scene(), policy)
    assert later(policy) == (0, IDLE, 0)
    obs = scene(**({"windup": threat["windup"]} if "windup" in threat else {}))
    obs["elapsed_frames"] = 2
    if "plate" in threat:
        obs["traps"] = [{"name": "SpikeTrap", "x": 80, "y": 200}]
    if "bomb" in threat:
        obs["breakables"] = [{"name": "BlastCubeFused", "x": 40, "y": 200}]
    if "shot" in threat:
        obs["shots"] = [bolt(100, 200 + 440, 90)]
    assert act(obs, policy) == (1, IDLE, 0)


def test_the_hold_goes_on_when_only_the_next_cast_is_refused():
    policy = HeuristicPolicy()
    act(scene(), policy)
    assert later(policy, distance=270, ammo=0) == (0, IDLE, 0)


def test_a_dash_ends_the_hold():
    policy = HeuristicPolicy()
    act(scene(), policy)
    policy.note_applied_button(CAST)
    assert later(policy) == (0, IDLE, 0)
    policy.note_applied_button(DASH)  # the navigator's
    assert later(policy) == (1, IDLE, 0)
    policy = HeuristicPolicy()
    act(scene(), policy)
    assert later(policy, windup={"name": "EnemyWretchThugAttackCharge", "ago": 0.1}, distance=150)[1] == DASH
    assert policy._opening_cast_until < 0


def test_a_cast_the_env_did_not_send_leaves_no_hold():
    policy = HeuristicPolicy()
    act(scene(), policy)
    policy.note_applied_button(IDLE)
    assert later(policy) == (1, IDLE, 0)


def test_no_second_press_while_an_ordinary_cast_roots_him():
    policy = HeuristicPolicy()
    assert run(policy, range(1), name="HeavyMelee")[0] == (1, CAST, 0)
    actions = run(policy, range(1, 8))
    assert [button for _, button, _ in actions].index(CAST) == 6
    assert actions[0] == (1, IDLE, 0)  # and no hold: ordinary casts behave as before


class Fight:
    """A closed loop: he walks 540 units a second, and a cast roots him for 0.62 s."""

    def __init__(self, distance, name=BRIMSTONE, drift=0.0, fires=True):
        self.policy = UnstickPolicy(HeuristicPolicy())
        self.policy.reset()
        self.x, self.y, self.angle, self.ammo = 100.0, 200.0, 0.0, 3
        self.foe, self.name, self.drift, self.fires = [100.0 + distance, 200.0], name, drift, fires
        self.now, self.rooted, self.extra, self.log = 0.0, 0.0, {}, []

    def step(self):
        obs = scene(name=self.name, ammo=self.ammo, **self.extra.get("enemy", {}))
        obs["hero"].update(x=self.x, y=self.y, angle=self.angle)
        obs["enemies"][0].update(x=self.foe[0], y=self.foe[1])
        obs["elapsed_frames"] = 2 if self.log else 0
        obs.update({key: value for key, value in self.extra.items() if key != "enemy"})
        move, button, aim = act(obs, self.policy)
        self.log.append((move, button, aim))
        if button == CAST and self.fires:
            self.ammo, self.rooted = self.ammo - 1, self.now + _CAST_ROOT_SECONDS
        if self.now >= self.rooted and (move or button == DASH):
            angle, reach = (move - 1) * math.pi / 4, 300 if button == DASH else 54
            self.x, self.y = self.x + reach * math.cos(angle), self.y - reach * math.sin(angle)
            self.angle = math.degrees(angle)
        self.foe[1] += self.drift * 0.1
        self.now += 0.1
        return move, button, aim


@pytest.mark.parametrize("fires", [True, False])
@pytest.mark.parametrize("drift", [0.0, 150.0])
@pytest.mark.parametrize("distance", range(300, 701, 50))
@pytest.mark.parametrize("name", [BRIMSTONE, BOMBER])
def test_closed_loop_one_cast_then_the_walk_then_a_swing(name, distance, drift, fires):
    fight = Fight(distance, name, drift, fires)
    while ATTACK not in [button for _, button, _ in fight.log] and fight.now < 4:
        fight.step()
    buttons = [button for _, button, _ in fight.log]
    assert buttons.count(CAST) == 1 and buttons[-1] == ATTACK
    assert sum(not move and button == IDLE for move, button, _ in fight.log) <= 6
    assert not any(move and abs(math.remainder((move - 1) * 45, 360)) > 90 for move, _, _ in fight.log)  # no sidestep


@pytest.mark.parametrize("threat", ["plate", "bomb", "lit bomb", "mortar", "pose"])
@pytest.mark.parametrize("at", [1, 3, 5])
def test_closed_loop_a_threat_during_the_root_gets_him_moving(threat, at):
    fight = Fight(500, BOMBER)
    fight.step()
    for _ in range(at):
        assert fight.step() == (0, IDLE, 0)
    fight.extra = {
        "plate": {"traps": [{"name": "SpikeTrap", "x": 80, "y": 200}]},
        "bomb": {"breakables": [{"name": "BlastCubeFused", "x": 40, "y": 200}]},
        "lit bomb": {"breakables": [{"name": "BlastCubeFused", "x": 40, "y": 200, "fusing": True}]},
        "mortar": {"enemy": {"windup": {"name": "Enemy_BloodlessGrenadierAttack_Charge", "ago": 0.3}}},
        "pose": {"enemy": {"windup": {"name": "SomeCharge", "ago": 0.1}}},
    }[threat]
    first = fight.step()
    assert first[0]
    if threat == "lit bomb":
        assert first[1] == DASH
    if threat == "mortar":  # released at him while he is still rooted
        fight.extra = {"enemy": {"firedAgo": 0.05}}
        assert fight.step()[0] and fight.policy.base._lob_zones
        fight.extra = {}
    start = fight.x, fight.y
    while fight.now < fight.rooted + 0.45:
        fight.step()
    assert math.dist(start, (fight.x, fight.y)) >= 50
