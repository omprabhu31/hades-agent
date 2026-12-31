"""Round Theseus' shield to his back (handoff 231)."""
import math

import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE, SPECIAL
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import HeuristicConfig

SHIELD = 70.0  # degrees to each side of his facing, as in the game's data


def theseus(x=150.0, y=0.0, angle=180.0, **more):
    return {"id": 6, "name": "Theseus", "boss": True, "x": x, "y": y, "angle": angle, "hpFrac": 0.9, "los": True} | more


def bull(x, y):
    return {"id": 7, "name": "Minotaur", "boss": True, "x": x, "y": y, "angle": 0.0, "hpFrac": 0.9, "los": True}


def act(policy, *enemies, at=(0.0, 0.0), room="C_Boss01", view=0.0):
    return tuple(map(int, policy.act({
        "room": {"name": room, "depth": 36, "combat": True}, "hud": {}, "enemies": list(enemies),
        "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 100}, "elapsed_frames": 2,
        "view": {"x": view, "y": 0, "halfWidth": 1066, "halfHeight": 600}})))


def off(at, enemy):
    bearing = math.degrees(math.atan2(enemy["y"] - at[1], at[0] - enemy["x"]))
    return abs(math.remainder(bearing - enemy["angle"], 360))


def fight(ticks, *enemies, at=(0.0, 0.0), **where):
    """Walk as told; the buttons with how far off the middle of the shield he stood."""
    policy, (x, y), out = HeuristicPolicy(infer_stalls=False), at, []
    for _ in range(ticks):
        move, button, _ = act(policy, *enemies, at=(x, y), **where)
        out.append((button, off((x, y), enemies[0])))
        if move and button == IDLE:
            ux, uy = combat_direction(move - 1)
            x, y = x + 55 * ux, y + 55 * uy
    return out, (x, y)


@pytest.mark.parametrize("angle", [180.0, 150.0, 210.0, 120.0])
def test_he_goes_round_and_swings_only_past_the_shield(angle):
    out, end = fight(14, theseus(angle=angle))
    swings = [at for button, at in out if button in (ATTACK, SPECIAL, CAST)]
    assert swings and min(swings) > SHIELD
    assert math.dist(end, (150.0, 0.0)) < 260


def test_he_takes_the_nearer_side():
    for angle, down in ((140.0, True), (220.0, False)):  # facing up and to the left, then down
        _, end = fight(4, theseus(angle=angle))
        assert (end[1] > 0) == down


def test_beside_asterius_he_does_not_swing_at_the_shield():
    out, _ = fight(6, theseus(), bull(900.0, 0.0))
    assert all(at > SHIELD for button, at in out if button in (ATTACK, SPECIAL))
    out, _ = fight(6, theseus(angle=0.0), bull(900.0, 0.0))
    assert any(button in (ATTACK, SPECIAL) for button, _ in out)


def aimed(start, until=1.3):
    """Theseus aims and turns with the hero: the hero's distances and places."""
    policy, (x, y), out = HeuristicPolicy(infer_stalls=False), start, []
    for tick in range(int(until / 0.11) + 1):
        facing = math.degrees(math.atan2(-y, x)) % 360
        boss = theseus(0.0, angle=facing, windup={"name": "TheseusSpearThrow_Charge", "ago": round(tick * 0.11, 2)})
        move, button, _ = act(policy, boss, at=(x, y))
        assert button == IDLE
        if move:
            ux, uy = combat_direction(move - 1)
            x, y = x + 59 * ux, y + 59 * uy
        out.append((math.hypot(x, y), (x, y)))
    return out


@pytest.mark.parametrize("start", [(150.0, 0.0), (0.0, 300.0), (-440.0, 0.0), (300.0, -300.0), (470.0, 0.0)])
def test_he_makes_room_for_an_aimed_spear_and_keeps_it(start):
    path = [math.hypot(*start)] + [far for far, _ in aimed(start)]
    assert path[-1] > 380
    assert all(b > min(a, 440) - 45 for a, b in zip(path, path[1:]))  # never back in, not in the last moments either
    places = [start] + [at for _, at in aimed(start)]
    assert all(math.dist(a, b) > 50 for a, b in zip(places, places[1:]))
    assert all(math.dist(a, c) > 60 for a, c in zip(places, places[2:]))  # no pacing


@pytest.mark.parametrize("start", [(180.0, 0.0), (0.0, 170.0), (-250.0, 0.0), (120.0, -120.0)])
def test_a_short_aim_leaves_him_room_to_walk_clear(start):
    """Alone, Theseus lets go after about 1.17 s (handoff 337): 480 units off by then, or no walk clears the spear."""
    assert aimed(start, until=1.0)[-1][0] >= 480


@pytest.mark.parametrize("ago", [0.2, 1.1])
def test_he_backs_straight_away_until_a_walk_would_do(ago):
    policy, windup = HeuristicPolicy(infer_stalls=False), {"name": "TheseusSpearThrow_Charge", "ago": ago}
    act(policy, theseus())
    row = [(300.0, 1, 0, theseus(300.0, windup=windup))]
    away = policy._round_the_shield({}, (0.0, 0.0), 0, row, [])[0]
    assert combat_direction(away - 1) == pytest.approx((-1.0, 0.0), abs=1e-6)
    # Something in the way behind him: another way out, not back in and not standing still.
    policy._failed_moves = {away}
    ux, uy = combat_direction(policy._round_the_shield({}, (0.0, 0.0), 0, row, [])[0] - 1)
    assert ux < 0 and abs(uy) > 0.4


@pytest.mark.parametrize("up", [1, -1])
def test_he_goes_on_making_room_with_theseus_out_of_the_picture(up):
    """Up or down it holds 450 to 600 units; the marker on the hero says that he still aims."""
    policy, (x, y), far = HeuristicPolicy(infer_stalls=False), (0.0, 200.0 * up), []
    for tick in range(11):
        boss = theseus(0.0, angle=math.degrees(math.atan2(-y, x)) % 360,
                       windup={"name": "TheseusSpearThrow_Charge", "ago": round(tick * 0.11, 2)})
        seen = abs(y) < 440
        move, button, _ = map(int, policy.act({
            "room": {"name": "C_Boss01", "depth": 36, "combat": True}, "hud": {}, "elapsed_frames": 2,
            "enemies": [boss], "hero": {"x": x, "y": y, "angle": 0, "hp": 100, "targeted": True},
            "view": {"x": x, "y": y, "halfWidth": 1066, "halfHeight": 600 if seen else 300}}))
        assert button == IDLE and move
        ux, uy = combat_direction(move - 1)
        x, y = x + 59 * ux, y + 59 * uy
        far.append(math.hypot(x, y))
    assert far[-1] > 550 and all(b > a - 1 for a, b in zip(far, far[1:]))


def test_the_walk_is_over_when_asterius_is_the_target_again():
    """Else a later aim takes it up again from a place Theseus has long left (second review of 337)."""
    policy, windup = HeuristicPolicy(infer_stalls=False), {"name": "TheseusSpearThrow_Charge", "ago": 0.3}
    act(policy, theseus())
    assert policy._round_the_shield({}, (0.0, 0.0), 0, [(300.0, 1, 0, theseus(300.0, windup=windup))], [])
    assert policy._shield_side
    assert policy._round_the_shield({}, (0.0, 0.0), 0, [(150.0, 1, 0, bull(150.0, 0.0))], []) is None
    assert not policy._shield_side


@pytest.mark.parametrize("protected", [False, True])
def test_out_of_the_picture_no_room_is_needed_behind_a_call(protected):
    policy, windup = HeuristicPolicy(infer_stalls=False), {"name": "TheseusSpearThrow_Charge", "ago": 0.3}
    act(policy, theseus())
    row, aimed_at = [(300.0, 1, 0, theseus(300.0, windup=windup))], {"hero": {"targeted": True}}
    policy._round_the_shield(aimed_at, (0.0, 0.0), 0, row, [])
    policy._theseus_place, policy._call_protected = (300.0, 0.0), protected
    policy._shield_off = lambda *_: None
    assert (policy._round_the_shield(aimed_at, (0.0, 0.0), 0, row, []) is None) == protected


def test_beside_a_wall_he_does_not_come_nearer():
    """live126: along a curved wall the third choice led back to Theseus (second review of 337)."""
    policy, windup = HeuristicPolicy(infer_stalls=False), {"name": "TheseusSpearThrow_Charge", "ago": 0.5}
    act(policy, theseus())
    row = [(400.0, 1, 0, theseus(400.0, windup=windup))]
    policy._failed_moves = {move for move in range(1, 9) if combat_direction(move - 1)[0] < -0.1}
    move, button, _ = policy._round_the_shield({}, (0.0, 0.0), 0, row, [])
    assert button == IDLE and combat_direction(move - 1)[0] < 0.1


def test_in_a_pocket_he_goes_square_across_the_line():
    policy, windup = HeuristicPolicy(infer_stalls=False), {"name": "TheseusSpearThrow_Charge", "ago": 0.8}
    act(policy, theseus())
    row = [(390.0, 1, 0, theseus(390.0, windup=windup))]
    policy._failed_moves = {move for move in range(1, 9) if abs(combat_direction(move - 1)[0]) > 0.1}
    move, button, _ = policy._round_the_shield({}, (0.0, 0.0), 0, row, [])
    assert button == IDLE and abs(combat_direction(move - 1)[1]) > 0.9


def test_late_in_the_aim_he_still_makes_room():
    policy, windup = HeuristicPolicy(infer_stalls=False), {"name": "TheseusSpearThrow_Charge", "ago": 1.1}
    act(policy, theseus())
    row = [(520.0, 1, 0, theseus(520.0, windup=windup))]
    assert combat_direction(policy._round_the_shield({}, (0.0, 0.0), 0, row, [])[0] - 1)[0] < -0.5


def test_with_the_nearer_side_blocked_he_goes_round_the_other_way():
    policy, (x, y), offs = HeuristicPolicy(infer_stalls=False), (0.0, 0.0), []
    boss = theseus(angle=150.0)
    for _ in range(14):
        policy._failed_moves = {6, 7, 8} if y < 60 else set()  # a wall the hero keeps bumping into
        nearer = act(policy, boss, at=(x, y))
        if nearer[1] == IDLE and nearer[0]:
            ux, uy = combat_direction(nearer[0] - 1)
            x, y = x + 55 * ux, y + 55 * uy
        offs.append(off((x, y), boss))
    assert max(offs) > 90


def test_he_does_not_try_a_failed_heading_again_and_ends_up_in_reach():
    policy, row = HeuristicPolicy(infer_stalls=False), [(150.0, 1, 0, theseus())]
    act(policy, theseus())
    first = policy._round_the_shield({}, (0.0, 0.0), 0, row, [])[0]
    policy._failed_moves = {first}
    assert policy._round_the_shield({}, (0.0, 0.0), 0, row, [])[0] != first
    _, end = fight(8, theseus(300.0))
    assert math.dist(end, (300.0, 0.0)) < 200


def test_the_vertical_side_counts():
    # Theseus faces left; the hero stands left of him and above: over the top is nearer.
    _, end = fight(3, theseus(), at=(40.0, -80.0))
    assert end[1] < -80 or end[0] > 100


def test_he_gives_up_going_round_one_who_keeps_turning():
    policy, (x, y), swings = HeuristicPolicy(infer_stalls=False), (0.0, 0.0), 0
    for _ in range(45):
        facing = math.degrees(math.atan2(-y, x - 150.0)) % 360
        move, button, _ = act(policy, theseus(angle=facing), at=(x, y))
        swings += button != IDLE
        if move and button == IDLE:
            ux, uy = combat_direction(move - 1)
            x, y = x + 55 * ux, y + 55 * uy
    assert swings


def test_after_a_hit_from_close_by_he_still_dashes():
    policy, buttons = HeuristicPolicy(infer_stalls=False), []
    for hp in (100, 100, 80, 80):
        buttons.append(int(policy.act({
            "room": {"name": "C_Boss01", "depth": 36, "combat": True}, "hud": {}, "enemies": [theseus(80.0)],
            "hero": {"x": 0.0, "y": 0.0, "angle": 0, "hp": hp}, "elapsed_frames": 2,
            "view": {"x": 0, "y": 0, "halfWidth": 1066, "halfHeight": 600}})[1]))
    assert DASH in buttons[2:]


def test_a_special_on_its_way_and_a_far_theseus_are_left_alone():
    policy, row = HeuristicPolicy(infer_stalls=False), [(150.0, 1, 0, theseus())]
    act(policy, theseus())
    assert policy._round_the_shield({}, (0.0, 0.0), 0, row, []) is not None
    policy._weaving = True
    assert policy._round_the_shield({}, (0.0, 0.0), 0, row, []) is None
    aims = [(150.0, 1, 0, theseus(windup={"name": "TheseusSpearThrow_Charge", "ago": 0.2}))]
    assert policy._round_the_shield({}, (0.0, 0.0), 0, aims, []) is None
    policy._weaving = False
    assert policy._round_the_shield({}, (0.0, 0.0), 0, [(500.0, 1, 0, theseus(500.0))], []) is None


def test_only_in_his_room_and_only_in_view():
    policy = HeuristicPolicy(infer_stalls=False)
    row = [(150.0, 1, 0, theseus())]
    act(policy, theseus())
    assert policy._round_the_shield({}, (0.0, 0.0), 0, row, []) is not None
    act(policy, theseus(), view=-2000.0)
    assert policy._round_the_shield({}, (0.0, 0.0), 0, row, []) is None
    act(policy, theseus(), room="C_Combat01")
    assert policy._round_the_shield({}, (0.0, 0.0), 0, row, []) is None


def test_a_pillar_that_is_not_on_the_map_does_not_hold_him():
    # Theseus faces right; the hero stands before him, a little above the middle, a pillar on that side.
    policy, (x, y), swing = HeuristicPolicy(infer_stalls=False), (150.0, -20.0), None
    boss, pillar, stood = theseus(0.0, angle=0.0), (100.0, -120.0), 0
    for tick in range(30):
        move, button, _ = act(policy, boss, at=(x, y))
        if button != IDLE and off((x, y), boss) > SHIELD:
            swing = tick
            break
        if move and button == IDLE:
            ux, uy = combat_direction(move - 1)
            if math.dist((x + 55 * ux, y + 55 * uy), pillar) > 70:
                x, y = x + 55 * ux, y + 55 * uy
            else:
                stood += 1
    assert swing is not None and swing < 20 and stood < 6


def test_he_tries_again_after_giving_up():
    policy, (x, y), good = HeuristicPolicy(infer_stalls=False), (0.0, 0.0), 0
    facing = 180.0
    for tick in range(110):
        if tick < 40:  # he turns with the hero for over four seconds, then stands
            facing = math.degrees(math.atan2(-y, x - 150.0)) % 360
        boss = theseus(angle=facing)
        move, button, _ = act(policy, boss, at=(x, y))
        good += button in (ATTACK, SPECIAL) and off((x, y), boss) > SHIELD
        if move and button == IDLE:
            ux, uy = combat_direction(move - 1)
            x, y = x + 55 * ux, y + 55 * uy
    assert good


def test_with_his_facing_unknown_or_in_a_new_room():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, theseus())
    assert policy._shield_side
    act(policy, room="C_Combat01")
    assert not policy._shield_side
    blind = theseus()
    del blind["angle"]
    out, _ = fight_blind(blind)
    assert not any(button in (ATTACK, SPECIAL) for button in out)


def fight_blind(boss):
    policy = HeuristicPolicy(infer_stalls=False)
    return [act(policy, boss, bull(900.0, 0.0))[1] for _ in range(2)], policy


def cast_at(distance, angle, trait="AphroditeRangedTrait", name="Theseus"):
    policy = HeuristicPolicy(infer_stalls=False)
    obs = {"room": {"name": "C_Boss01", "depth": 36, "combat": True}, "hud": {},
           "enemies": [theseus(distance, angle=angle) | {"name": name}], "elapsed_frames": 2,
           "hero": {"x": 0.0, "y": 0.0, "angle": 0, "hp": 100, "castAmmo": 1,
                    "traits": [{"name": trait}] if trait else []},
           "view": {"x": 0, "y": 0, "halfWidth": 1066, "halfHeight": 600}}
    return tuple(map(int, policy.act(obs)))


@pytest.mark.parametrize("distance, angle, casts", [
    (380.0, 0.0, True), (380.0, 90.0, True), (420.0, 0.0, False),  # his back, his side, too far
    (380.0, 180.0, False), (420.0, 180.0, False), (380.0, 110.0, False),  # the shield
    (400.0, 0.0, True), (401.0, 0.0, False), (380.0, 104.0, True), (380.0, 106.0, False),  # the edges
    (380.0, None, True), (420.0, None, False)])  # his facing not known
def test_crush_shot_waits_for_an_open_side_in_reach(distance, angle, casts):
    """It bursts on the shield or short of him, and its recoil costs the way in (handoff 399)."""
    move, button, _ = cast_at(distance, angle)
    assert (button == CAST) == casts
    if not casts:
        assert button == IDLE and combat_direction(move - 1)[0] > 0.5  # he closes in meanwhile


@pytest.mark.parametrize("angle", [0.0, 180.0])
@pytest.mark.parametrize("other", [
    {"trait": None}, {"trait": "ZeusRangedTrait"}, {"trait": "PoseidonRangedTrait"}, {"name": "Minotaur"}])
def test_other_casts_and_targets_are_as_before(other, angle):
    assert cast_at(420.0, angle, **other)[1] == CAST


def test_a_hero_who_cannot_move_does_not_cast_at_the_shield_either():
    """The stall's own cast at whoever is in line keeps to the same rule."""
    for angle, casts in ((180.0, False), (0.0, True)):
        policy, pressed = HeuristicPolicy(), []
        for _ in range(40):
            pressed.append(int(policy.act({
                "room": {"name": "C_Boss01", "depth": 36, "combat": True}, "hud": {}, "elapsed_frames": 2,
                "enemies": [theseus(380.0, angle=angle)],
                "hero": {"x": 0.0, "y": 0.0, "angle": 0, "hp": 100, "castAmmo": 1,
                         "traits": [{"name": "AphroditeRangedTrait"}]},
                "view": {"x": 0, "y": 0, "halfWidth": 1066, "halfHeight": 600}})[1]))
        assert (CAST in pressed) == casts


@pytest.mark.parametrize("distance, casts", [(380.0, True), (420.0, False)])
def test_the_empty_rail_keeps_to_the_same_reach(distance, casts):
    policy = HeuristicPolicy(infer_stalls=False)
    policy._rail.bomb_ready = lambda now: False
    button = int(policy.act({
        "room": {"name": "C_Boss01", "depth": 36, "combat": True}, "hud": {}, "elapsed_frames": 2,
        "enemies": [theseus(distance, angle=0.0)],
        "hero": {"x": 0.0, "y": 0.0, "angle": 0, "hp": 100, "castAmmo": 1, "weapon": "GunWeapon", "gunAmmo": 0,
                 "traits": [{"name": "AphroditeRangedTrait"}]},
        "view": {"x": 0, "y": 0, "halfWidth": 1066, "halfHeight": 600}})[1])
    assert (button == CAST) is casts


def test_the_boon_decides_not_the_reach_it_sets():
    policy = HeuristicPolicy(HeuristicConfig(cast_max=440.0), infer_stalls=False)
    assert int(policy.act({
        "room": {"name": "C_Boss01", "depth": 36, "combat": True}, "hud": {}, "elapsed_frames": 2,
        "enemies": [theseus(420.0, angle=0.0)],
        "hero": {"x": 0.0, "y": 0.0, "angle": 0, "hp": 100, "castAmmo": 1, "traits": [{"name": "AphroditeRangedTrait"}]},
        "view": {"x": 0, "y": 0, "halfWidth": 1066, "halfHeight": 600}})[1]) != CAST
