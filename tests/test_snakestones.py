"""Snakestones: the closing fan of beams, and the way out of it (handoff 267)."""
import math

import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy
from agent.policy.snakestones import FUSE, SLOWED, TURN, WARM, Fans


def crystal(x=0, y=0, ident=1, name="HeavyRangedForked", **more):
    return {"id": ident, "name": name, "x": x, "y": y, "los": True, **more}


def watch(fans, now, hero, *enemies, lost=(), fell=False, visit=1):
    fans.observe(visit, now, hero, enemies, lambda ident: ident in lost, lambda place: fell)


def clear(place, bearing, reach):
    return reach


def still(at):
    return 600, 0


def fired(now=10.0, hero=(600, 0), **more):
    fans = Fans()
    watch(fans, now, hero, crystal(firedAgo=0.0, **more))
    return fans


def test_the_side_beams_start_360_units_apart_at_his_distance():
    side = math.degrees(math.atan2(360, 600))
    assert fired().fans[1].beams == pytest.approx([-side, 0, side])
    assert fired(name="HeavyRangedForkedElite").fans[1].beams == pytest.approx([-2 * side, -side, 0, side, 2 * side])


def test_the_fan_closes_on_him_and_ends_with_its_fuse():
    fans = fired()
    side = math.degrees(math.atan2(360, 600))
    for step in range(1, 11):
        watch(fans, 10 + step / 10, (600, 0), crystal(firedAgo=step / 10))
    assert fans.fans[1].beams == pytest.approx([TURN - side, 0, side - TURN])
    watch(fans, 10 + FUSE + 0.1, (600, 0), crystal())
    assert not fans.fans


def test_a_launch_read_late_starts_where_he_stood_then():
    fans = Fans()
    watch(fans, 10.0, (600, 0), crystal())
    watch(fans, 10.2, (600, -100), crystal(firedAgo=0.1))
    fan = fans.fans[1]
    assert fan.launch == pytest.approx(10.1)
    # aimed at (600, -50), then 0.1 s of turning after him
    assert fan.beams[1] == pytest.approx(math.degrees(math.atan2(50, 600)) + 0.1 * TURN, abs=0.3)


def test_only_a_launch_he_saw_counts_and_a_lost_crystal_keeps_its_fan():
    fans = Fans()
    watch(fans, 10.0, (600, 0), crystal(firedAgo=0.0), lost={1})
    assert not fans.fans
    fans = fired()
    watch(fans, 10.5, (600, 0), crystal(x=900, firedAgo=0.5), lost={1})
    assert fans.fans[1].place == (0, 0)
    watch(fans, 10.6, (600, 0), fell=True)
    assert not fans.fans


def test_a_new_room_and_a_clock_set_back_forget_the_fans():
    fans = fired()
    watch(fans, 10.1, (600, 0), visit=2)
    assert not fans.fans
    fans = fired()
    watch(fans, 3.0, (600, 0))
    assert not fans.fans


def test_burns_wait_for_the_warm_beam_and_stop_with_a_wall():
    fans = fired()
    assert fans.burns(10.0, still, WARM - 0.1, clear) == 0
    assert fans.burns(10.0, still, WARM + 0.4, clear) == pytest.approx(5, abs=1)
    assert fans.burns(10.0, still, WARM + 0.4, lambda place, bearing, reach: 300) == 0
    assert fans.burns(10.0, still, WARM + 0.4, clear, shielded=(0.0, 9.0)) == 0
    assert fans.burns(10.0, lambda at: (1500, 0), FUSE, clear) == 0


def test_no_place_between_two_beams_stays_free():
    """At 600 units the gap of 31 degrees closes before the beams go out."""
    fans = fired()
    for aside in range(-330, 331, 30):
        assert fans.burns(10.0, lambda at: (600, aside), FUSE, clear) > 0
    assert fans.burns(10.0, lambda at: (600, -200 - 540 * at), FUSE, clear) == 0  # out of the whole fan


def scene(age, hero=(600, 0), room="D_Mini01", **more):
    return {"room": {"name": room, "depth": 43, "combat": True}, "screen": "InGameUI", "camera": {"time": 10.0 + age},
            "view": {"x": hero[0], "y": hero[1], "halfWidth": 960, "halfHeight": 540},
            "hero": {"x": hero[0], "y": hero[1], "angle": 180, "hp": 200, "maxHp": 200},
            "enemies": [crystal(hpFrac=1.0, angle=0, firedAgo=age, **more)], "traps": [], "breakables": []}


def policy_with_intent(monkeypatch, move=0, button=IDLE, **options):
    policy = HeuristicPolicy(**options)
    monkeypatch.setattr(policy, "_choose", lambda *_: (move, button, 5))
    return policy


def test_he_leaves_the_aimed_beam_on_foot_before_it_burns(monkeypatch):
    policy, hero, burnt = policy_with_intent(monkeypatch), (600.0, 0.0), 0
    fans, moved = Fans(), False
    for step in range(25):
        now = 10 + step / 10
        watch(fans, now, hero, crystal(firedAgo=step / 10))
        move, button = map(int, policy.act(scene(step / 10, hero=hero))[:2])
        assert button != DASH
        moved |= bool(move)
        dx, dy = combat_direction(move - 1) if move else (0, 0)
        burnt += fans.burns(now, lambda at: hero, 0.1, clear)
        hero = hero[0] + 54 * dx, hero[1] + 54 * dy
    assert moved and burnt <= 1  # the first who stood would have burnt 17 times


def test_a_swing_gives_way_when_it_costs_burns_and_only_then(monkeypatch):
    policy = policy_with_intent(monkeypatch, button=ATTACK)
    assert int(policy.act(scene(0.0, hero=(200, 0)))[1]) == ATTACK
    buttons = [int(policy.act(scene(step / 10, hero=(200, 0)))[1]) for step in range(1, 11)]
    assert IDLE in buttons


def test_held_on_the_beam_he_dashes_out_of_the_fan(monkeypatch):
    policy = policy_with_intent(monkeypatch)
    actions = [tuple(map(int, policy.act(scene(step / 10, hero=(700, 0)))[:2])) for step in range(12)]
    assert any(move and button == DASH for move, button in actions)


def test_other_biomes_and_other_crystals_are_left_alone(monkeypatch):
    policy = policy_with_intent(monkeypatch)
    policy.act(scene(0.5, room="A_Combat11"))
    assert not policy._fans.fans
    policy = policy_with_intent(monkeypatch)
    policy.act(scene(0.5, name="HeavyRangedForkedMiniboss"))
    assert not policy._fans.fans


def costs(policy, monkeypatch, stands, walks=0):
    """Every way that still stands after 0.15 s costs `stands`, any other `walks`."""
    def burns(now, way, until, wall, shielded=None):
        return stands if math.dist(way(0.15), way(0.0)) < 1 else walks
    monkeypatch.setattr(policy._fans, "burns", burns)


@pytest.mark.parametrize("burnt,button", [(1, ATTACK), (2, IDLE)])
def test_a_swing_may_cost_one_burn(monkeypatch, burnt, button):
    policy = policy_with_intent(monkeypatch, button=ATTACK)
    costs(policy, monkeypatch, burnt)
    move, pressed = map(int, policy.act(scene(0.5))[:2])
    assert pressed == button and bool(move) == (button == IDLE)


@pytest.mark.parametrize("flag", ["_emergency_move", "_leaving_lava"])
def test_a_worse_danger_has_the_last_word(monkeypatch, flag):
    policy = policy_with_intent(monkeypatch)

    def choose(*_):
        setattr(policy, flag, True)
        return 0, IDLE, 5
    monkeypatch.setattr(policy, "_choose", choose)
    costs(policy, monkeypatch, 9)
    assert tuple(map(int, policy.act(scene(0.5))[:2])) == (0, IDLE)


def test_the_way_out_keeps_off_shots_and_blasts(monkeypatch):
    policy = policy_with_intent(monkeypatch)
    costs(policy, monkeypatch, 1)
    free = int(policy.act(scene(0.5))[0])
    policy = policy_with_intent(monkeypatch)
    costs(policy, monkeypatch, 1)
    monkeypatch.setattr(policy, "_enters_shot", lambda position, move, button=IDLE: move == free)
    second = int(policy.act(scene(0.5))[0])
    policy = policy_with_intent(monkeypatch)
    costs(policy, monkeypatch, 1)
    monkeypatch.setattr(policy, "_touchdown_step_safe", lambda position, move, button: move not in (free, second))
    third = int(policy.act(scene(0.5))[0])
    assert free and second and third and len({free, second, third}) == 3


@pytest.mark.parametrize("burnt,turned", [(3, False), (4, True)])
def test_another_dodge_is_turned_only_when_much_is_at_stake(monkeypatch, burnt, turned):
    policy = policy_with_intent(monkeypatch)

    def choose(*_):
        policy.reflex_movement = True
        return 3, IDLE, 5
    monkeypatch.setattr(policy, "_choose", choose)
    monkeypatch.setattr(policy, "_safe_dash", lambda *_: 0)

    def burns(now, way, until, wall, shielded=None):
        there, start = way(0.15), way(0.0)
        dx, dy = combat_direction(2)
        along = (there[0] - start[0]) * dx + (there[1] - start[1]) * dy
        return burnt if along > 0.99 * math.dist(there, start) > 0 else 0
    monkeypatch.setattr(policy._fans, "burns", burns)
    move, button = map(int, policy.act(scene(0.5))[:2])
    assert move and button == IDLE and (move != 3) == turned


@pytest.mark.parametrize("change", [{"screen": "Dialog"}, {"combat": False}])
def test_nothing_is_dodged_outside_a_fight(monkeypatch, change):
    policy = policy_with_intent(monkeypatch)
    costs(policy, monkeypatch, 9)
    obs = scene(0.5)
    if "combat" in change:
        obs["room"].update(change)
    else:
        obs.update(change)
    assert policy._out_of_fans(obs, (600.0, 0.0), 0, IDLE) == (0, IDLE)


def test_walls_are_kept_for_one_visit_and_only_when_known(monkeypatch):
    policy, asked = policy_with_intent(monkeypatch), []
    known = [False]
    view = policy._combat_approach.terrain_view
    monkeypatch.setattr(policy._combat_approach, "terrain_view",
                        lambda obs: (*view(obs)[:2], (known[0], view(obs)[2][1])))
    monkeypatch.setattr(policy, "_projectile_wall_stop", lambda obs, place, bearing, reach, beam: asked.append(place) or 0.0)
    monkeypatch.setattr(policy, "_walk_clears_walls", lambda *_: True)
    monkeypatch.setattr(policy, "_dash_clears_pits", lambda *_, **__: True)
    policy.act(scene(0.9))
    assert not asked and not policy._fan_walls
    known[0] = True
    policy._out_of_fans(scene(0.9), (600.0, 0.0), 0, IDLE)
    first = len(asked)
    assert first and len(policy._fan_walls) == first
    policy._out_of_fans(scene(0.9), (600.0, 0.0), 0, IDLE)
    assert len(asked) == first
    other = scene(0.9)
    other["room"]["depth"] = 44
    policy._out_of_fans(other, (600.0, 0.0), 0, IDLE)
    assert len(asked) > first


def test_behind_a_wall_he_does_not_wait_for_good(monkeypatch):
    """Every way to the crystals costs two burns, and standing costs none (stand-off of 30 s in the model)."""
    policy = policy_with_intent(monkeypatch, move=5, infer_stalls=False)

    def burns(now, way, until, wall, shielded=None):
        return 2 if math.dist(way(0.3), way(0.0)) > 1 else 0
    seen = []
    for step in range(60):
        obs = scene(0.5)
        obs["camera"]["time"] = 10.5 + step / 10
        obs["enemies"][0]["firedAgo"] = 0.5
        monkeypatch.setattr(policy._fans, "burns", burns)
        seen.append(int(policy.act(obs)[0]))
    assert not any(seen[:30]) and 5 in seen[40:], str(seen)


def test_a_burn_without_a_fan_is_laid_to_the_nearest_crystal_that_can_reach_him():
    near, far, seen = crystal(ident=1), crystal(x=1500, ident=2), crystal(x=500, ident=3)

    def burnt(wall):
        fans = Fans()
        watch(fans, 7.0, (600, 0), near, far, seen)
        watch(fans, 10.0, (600, 0), seen)  # the two others are out of view
        fans.burnt(10.0, (600, 0), wall)
        return fans
    fans = burnt(clear)
    closed = math.degrees(math.atan2(360, 600)) - 0.9 * TURN
    assert list(fans.fans) == [1] and fans.fans[1].beams == pytest.approx([-closed, 0, closed])
    assert fans.on_him(10.0, (600, 0), clear)
    assert fans.burns(10.0, still, 1.0, clear) >= 8  # it goes on burning
    assert list(burnt(lambda place, *_: 300 if place == (0, 0) else 1300).fans) == [2]  # behind a wall
    fans = Fans()
    watch(fans, 10.0, (600, 0), crystal(x=600 + 1400))
    watch(fans, 10.1, (600, 0))
    fans.burnt(10.1, (600, 0), clear)
    assert not fans.fans  # out of its reach


@pytest.mark.parametrize("since,known", [(FUSE - 0.1, True), (FUSE + 0.1, False)])
def test_a_crystal_back_in_view_can_still_have_fired_unseen(since, known):
    fans, unit = Fans(), crystal()
    watch(fans, 9.0, (600, 0), unit)
    watch(fans, 10.0, (600, 0))
    watch(fans, 10.0 + since, (600, 0), unit)
    fans.burnt(10.0 + since, (600, 0), clear)
    assert bool(fans.fans) == known


@pytest.mark.parametrize("row", [True, False])
def test_whether_an_unseen_crystal_still_has_a_row_does_not_matter(row):
    fans, unit = Fans(), crystal()
    watch(fans, 10.0, (600, 0), unit)
    watch(fans, 10.1, (600, 0), *[unit] * row, lost={1})
    fans.burnt(10.1, (600, 0), clear)
    assert list(fans.fans) == [1]
    fans = Fans()
    watch(fans, 10.1, (600, 0), *[unit] * row, lost={1})  # one he has never seen
    fans.burnt(10.1, (600, 0), clear)
    assert not fans.fans


def test_a_crystal_gone_from_the_picture_or_the_room_is_forgotten():
    for change in ({"fell": True}, {"visit": 2}):
        fans = Fans()
        watch(fans, 10.0, (600, 0), crystal())
        watch(fans, 10.1, (600, 0), **change)
        fans.burnt(10.1, (600, 0), clear)
        assert not fans.fans


def test_on_him_asks_for_a_burning_beam_that_reaches_him():
    fans = fired()
    assert not fans.on_him(10.1, (600, 0), clear)
    assert fans.on_him(10.0 + WARM, (600, 0), clear)
    assert not fans.on_him(10.0 + WARM, (600, 150), clear)
    assert not fans.on_him(10.0 + WARM, (600, 0), lambda *_: 300)
    assert not fans.on_him(10.0 + WARM, (1500, 0), clear)


def test_a_launch_he_sees_takes_the_place_of_a_guess():
    fans = Fans()
    watch(fans, 10.0, (600, 0), crystal())
    watch(fans, 10.1, (600, 0))
    fans.burnt(10.1, (600, 0), clear)
    guess = fans.fans[1]
    watch(fans, 10.2, (600, 0), crystal(firedAgo=10.2 - guess.launch - 0.2))
    assert not fans.fans[1].felt and len(fans.fans[1].beams) == 3


def burning(policy, losses, sick=(), gap=0.1):
    """He has gone from (800, 0) to (1200, 0): the crystal is off the picture."""
    hp, now, actions = 200, 0.0, []
    for step, loss in enumerate(losses):
        obs = scene(now, hero=(1200 if step else 800, 0))
        del obs["enemies"][0]["firedAgo"]
        hp -= loss
        obs["hero"].update(hp=hp, poisoned=step in sick)
        obs["elapsed_frames"] = round(gap / 0.05)
        actions.append(tuple(map(int, policy.act(obs)[:2])))
        now += gap
    return bool(policy._fans.fans), actions


@pytest.mark.parametrize("losses,felt", [
    ((0, 0, 9, 9), True),
    ((0, 0, 9, 0), False),  # a blow
    ((0, 0, 9, 0, 9), False),
    ((0, 0, 20, 20), False),  # saws
    ((0, 0, 191, 9), False),  # his death
])
def test_two_small_losses_running_are_a_beam_he_did_not_see(monkeypatch, losses, felt):
    assert burning(policy_with_intent(monkeypatch), losses)[0] == felt


def test_he_leaves_the_beam_he_feels(monkeypatch):
    """Standing is what he meant: only the felt beam makes him go."""
    assert not any(move for move, _ in burning(policy_with_intent(monkeypatch), (0, 0, 0, 0, 0))[1])
    assert any(move for move, _ in burning(policy_with_intent(monkeypatch), (0, 0, 9, 9, 9))[1][3:])


@pytest.mark.parametrize("sick", [{2}, {3}, {1}])
def test_a_loss_with_poison_before_or_after_it_says_nothing(monkeypatch, sick):
    assert not burning(policy_with_intent(monkeypatch), (0, 0, 9, 9), sick)[0]


def test_lying_poison_and_a_long_decision_say_nothing(monkeypatch):
    assert not burning(policy_with_intent(monkeypatch), (0, 0, 9, 9), gap=0.5)[0]
    policy = policy_with_intent(monkeypatch)
    monkeypatch.setattr(policy, "_lying_poison", lambda *_: [((1200.0, 0.0), 100.0, 1.0)])
    assert not burning(policy, (0, 0, 9, 9))[0]


def walled(place, bearing, reach):
    return 300


def test_a_loss_behind_a_wall_of_the_map_opens_it_for_that_fan():
    fans, now = fired(), 10.0 + WARM
    assert not fans.pierced(10.1, (600, 0), walled)  # the beams do not burn yet
    assert not fans.pierced(now, (600, 150), walled)  # none lies there
    assert not fans.on_him(now, (600, 0), walled)
    assert not fans.burns(now, still, 0.5, walled)
    assert fans.pierced(now, (600, 0), walled)
    assert fans.on_him(now, (600, 0), walled)
    assert fans.burns(now, still, 0.5, walled)
    assert not fans.pierced(now, (600, 0), walled)  # explained now
    watch(fans, 14.0, (600, 0), crystal(firedAgo=0.0))
    assert not fans.on_him(14.0 + WARM, (600, 0), walled)  # mostly the walls are right


def test_only_the_fan_that_lay_on_him_is_opened():
    fans = Fans()
    watch(fans, 10.0, (600, 0), crystal(firedAgo=0.0), crystal(ident=2, x=600, y=1300, firedAgo=0.0))
    assert fans.pierced(10.0 + WARM, (700, 5), walled)
    assert [ident for ident, fan in fans.fans.items() if fan.pierces] == [1]


def test_a_beam_on_him_with_no_wall_and_a_guessed_fan_open_nothing():
    fans, now = fired(), 10.0 + WARM
    assert not fans.pierced(now, (600, 0), clear) and not fans.fans[1].pierces
    fans.fans[1].felt = True
    assert not fans.pierced(now, (600, 0), walled) and not fans.fans[1].pierces


def test_of_two_fans_behind_walls_the_nearer_is_opened():
    fans = Fans()
    watch(fans, 10.0, (600, 0), crystal(firedAgo=0.0), crystal(ident=2, x=1000, firedAgo=0.0))
    assert fans.pierced(10.0 + WARM, (600, 0), walled) and [fans.fans[ident].pierces for ident in (1, 2)] == [False, True]


def behind_a_wall(monkeypatch, losses, poison=False, lying=False):
    """His moves while he loses health in a beam that by the map a wall keeps off him."""
    policy, moves, hp = policy_with_intent(monkeypatch), [], 200
    monkeypatch.setattr(policy, "_projectile_wall_stop", lambda *_, **__: 300.0)
    view = policy._combat_approach.terrain_view
    monkeypatch.setattr(policy._combat_approach, "terrain_view",
                        lambda obs: (*view(obs)[:2], (True, view(obs)[2][1])))
    monkeypatch.setattr(policy, "_walk_clears_walls", lambda *_: True)
    monkeypatch.setattr(policy, "_dash_clears_pits", lambda *_, **__: True)
    if lying:
        monkeypatch.setattr(policy, "_lying_poison", lambda *_: [((600.0, 0.0), 100.0, 1.0)])
    for step, loss in enumerate(losses):
        obs = scene(0.9 + step / 10)
        hp -= loss
        obs["hero"].update(hp=hp, poisoned=poison)
        obs["elapsed_frames"] = 2
        moves.append(int(policy.act(obs)[0]))
    return moves, policy


def test_he_does_not_stand_in_a_beam_because_the_map_has_a_wall_there(monkeypatch):
    """live125, D_Combat02: 64 HP in 1.6 s on one spot (handoff 320)."""
    assert not any(behind_a_wall(monkeypatch, (0,) * 6)[0])  # behind a real wall he stays
    moves = behind_a_wall(monkeypatch, (0, 4, 4, 4))[0]
    assert not any(moves[:2]) and all(moves[2:]), moves  # the first loss may be another's, see below


def test_poison_alone_opens_no_wall_and_does_not_hide_a_beam(monkeypatch):
    """The second stand of live125 went unnoticed: he was poisoned as well."""
    def pierces(*args, **kwargs):
        return behind_a_wall(monkeypatch, *args, **kwargs)[1]._fans.fans[1].pierces
    assert not pierces((0, 1, 1, 2), poison=True) and pierces((0, 1, 3), poison=True)
    assert not pierces((0, 1, 1, 2), lying=True) and pierces((0, 4, 4), lying=True)
    assert not pierces((0, 13, 20)) and pierces((0, 2, 2))


def test_a_beam_that_did_nothing_a_moment_ago_is_not_blamed():
    """live121, D_Mini03: behind two real pillars, and burnt by another crystal."""
    fans, now = fired(), 10.0 + WARM
    fans.spare(now, (600, 0), clear)
    assert not fans.pierced(now + 0.1, (600, 0), walled) and not fans.fans[1].pierces
    fans.spare(now + 0.2, (600, 150), clear)  # not on him then
    assert fans.pierced(now + 0.2, (600, 0), walled)


def test_a_loss_that_is_explained_does_not_count_towards_an_unseen_fan(monkeypatch):
    policy, asked = behind_a_wall(monkeypatch, (0, 4, 4))[1], []
    monkeypatch.setattr(policy._fans, "burnt", lambda *_: asked.append(1))
    for step, hp in enumerate((188, 184)):  # out of that beam, and burnt again
        obs = scene(1.2 + step / 10, hero=(600, 200))
        obs["hero"]["hp"], obs["elapsed_frames"] = hp, 2
        monkeypatch.setattr(policy._fans, "on_him", lambda *_: False)
        monkeypatch.setattr(policy._fans, "pierced", lambda *_: False)
        policy.act(obs)
        assert len(asked) == step


def watch_edge(fans, now, hero, *enemies, lost=(), gone=(), fell=False):
    """`gone`: heights at which nothing shows for certain."""
    fans.observe(1, now, hero, enemies, lambda ident: ident in lost, lambda place: fell, lambda place: place[1] not in gone)


def test_a_crystal_at_the_pictures_edge_is_blamed_where_it_stands():
    """live131, D_Combat06: his cast threw it to the edge, and it fired from there."""
    fans = Fans()
    watch_edge(fans, 10.0, (600, 0), crystal())
    watch_edge(fans, 10.1, (600, 0), crystal(x=600, y=-450), lost={1}, fell=True)  # its old place is empty
    fans.burnt(10.2, (600, 0), clear)
    assert fans.fans[1].place == (600, -450) and fans.fans[1].felt


def test_a_crystal_out_of_the_picture_stays_where_he_last_saw_it():
    fans = Fans()
    watch_edge(fans, 10.0, (600, 0), crystal())
    watch_edge(fans, 10.1, (600, 0), crystal(x=600, y=-450), lost={1}, gone={-450})
    fans.burnt(10.2, (600, 0), clear)
    assert fans.fans[1].place == (0, 0)


def test_its_launch_at_the_edge_stays_unknown():
    fans = Fans()
    watch_edge(fans, 10.0, (600, 0), crystal(y=-450, firedAgo=None), lost={1})
    assert not fans.fans
    watch_edge(fans, 10.1, (600, 0), crystal(y=-450, firedAgo=0.0), lost={1})
    assert not fans.fans


def test_the_policy_blames_a_crystal_above_the_cue_box(monkeypatch):
    """The whole way through `act`: 480 above him, a picture 2,258 by 1,270."""
    policy, hp, now, moves = policy_with_intent(monkeypatch), 200, 0.0, []
    for loss in (0, 0, 6, 6, 6, 6):
        obs = scene(now, hero=(600, 0))
        enemy = obs["enemies"][0]
        enemy.pop("firedAgo", None)
        enemy.update(x=600, y=-480)
        obs["view"] = {"x": 600, "y": 0, "halfWidth": 1129, "halfHeight": 635}
        hp -= loss
        obs["hero"].update(hp=hp)
        obs["elapsed_frames"] = 2
        moves.append(tuple(map(int, policy.act(obs)[:2])))
        now += 0.1
    assert policy._fans.fans and any(move for move, _ in moves[3:])


def test_a_known_fan_goes_with_its_crystal_to_the_edge():
    """A throw moves the crystal, not the bearings of its beams; its empty old place ends nothing."""
    fans = fired()
    beams = list(fans.fans[1].beams)
    watch_edge(fans, 10.0, (600, 0), crystal(x=0, y=-450), lost={1}, fell=True)
    assert fans.fans[1].place == (0, -450) and fans.fans[1].beams == pytest.approx(beams)


def test_a_remembered_row_is_no_body_at_the_edge():
    fans = Fans()
    watch_edge(fans, 10.0, (600, 0), crystal())
    watch_edge(fans, 10.1, (600, 0), crystal(x=600, y=-450, lastSeen=True), lost={1})
    fans.burnt(10.2, (600, 0), clear)
    assert fans.fans[1].place == (0, 0)


def test_one_that_is_gone_from_the_edge_is_not_blamed_later():
    fans = Fans()
    watch_edge(fans, 10.0, (600, 0), crystal(x=600, y=-450), lost={1})
    watch_edge(fans, 10.1, (600, 0))  # he sees its place empty
    fans.burnt(10.2, (600, 0), clear)
    assert not fans.fans


@pytest.mark.parametrize("y, blamed", [(-480, True), (-600, False), (-750, False)])
def test_only_a_crystal_that_shows_for_certain_is_blamed(monkeypatch, y, blamed):
    policy, hp = policy_with_intent(monkeypatch), 200
    for step, loss in enumerate((0, 0, 6, 6, 6)):
        obs = scene(step / 10, hero=(600, 0))
        obs["enemies"][0].pop("firedAgo", None)
        obs["enemies"][0].update(x=600, y=y)
        obs["view"] = {"x": 600, "y": 0, "halfWidth": 1129, "halfHeight": 635}
        hp -= loss
        obs["hero"].update(hp=hp)
        obs["elapsed_frames"] = 2
        policy.act(obs)
    assert bool(policy._fans.fans) is blamed


def over(now=13.0, hero=(600, 0), **more):
    """A fan he saw fired at 10.0 whose usual time is over at `now`."""
    fans = fired(**more)
    for step in range(1, round((now - 10.0) * 10) + 1):
        watch(fans, 10.0 + step / 10, hero, crystal(**more))
    assert not fans.fans
    return fans


def test_a_burn_after_its_time_shows_that_a_fan_is_slowed():
    fans = over()
    assert not fans.lingers(13.0, (600, 250), clear)  # no beam lay there
    assert not fans.lingers(13.0, (600, 0), walled)
    assert not fans.burns(13.0, still, 1.0, clear)
    assert fans.lingers(13.0, (600, 0), clear)
    assert fans.on_him(13.0, (600, 0), clear) and fans.burns(13.0, still, 1.0, clear) == 10
    assert not fans.lingers(13.0, (600, 0), clear)  # explained now
    watch(fans, 13.5, (600, 0), crystal())
    assert fans.fans
    watch(fans, 10.0 + SLOWED + 0.1, (600, 0), crystal())
    assert not fans.fans and not fans.lingers(10.0 + SLOWED + 0.1, (600, 0), clear)


def test_what_ends_a_fan_ends_a_slowed_one_too():
    fans = over()
    watch(fans, 13.1, (600, 0), fell=True)  # the crystal is gone
    assert not fans.lingers(13.1, (600, 0), clear)
    fans = over()
    watch(fans, 13.1, (600, 0), crystal(), visit=2)
    assert not fans.lingers(13.1, (600, 0), clear)
    fans = over()
    watch(fans, 13.1, (600, 0), crystal(firedAgo=0.0))  # the next one, not warm yet
    assert not fans.lingers(13.1, (600, 0), clear) and fans.fans[1].fuse == FUSE


def test_a_guessed_fan_is_not_taken_up_again():
    fans = Fans()
    watch(fans, 9.9, (600, 0), crystal())
    watch(fans, 10.0, (600, 0), crystal(), lost={1})
    fans.burnt(10.0, (600, 0), clear)
    assert fans.fans[1].felt
    for step in range(1, 25):
        watch(fans, 10.0 + step / 10, (600, 0), crystal(), lost={1})
    assert not fans.fans and not fans.lingers(12.4, (600, 0), clear)


@pytest.mark.parametrize("traits,goes", [([{"name": "DemeterWeaponTrait", "god": "Demeter"}], True), ([], False)])
def test_he_leaves_a_slowed_beam_at_the_first_burn(monkeypatch, traits, goes):
    policy, hp, moves = policy_with_intent(monkeypatch), 200, []
    for step in range(33):
        obs = scene(step / 10, hero=(800, 0))
        obs["enemies"][0].pop("firedAgo", None)
        if step <= 25:
            obs["enemies"][0]["firedAgo"] = step / 10
        hp -= 2 if step >= 28 else 0
        obs["hero"].update(hp=hp, traits=traits)
        obs["elapsed_frames"] = 2
        moves.append(int(policy.act(obs)[0]))
    assert bool(policy._fans.fans) is goes and any(moves[28:]) is goes


def test_a_fan_past_its_time_that_does_no_harm_is_over():
    """live130, D_Mini06: it had lain on him for a second when another crystal burnt him."""
    fans = over()
    for _ in range(3):
        fans.spare(13.0, (600, 0), clear, 0.1)
    fans.spare(13.0, (600, 0), clear)  # he could not have been hurt
    fans.spare(13.0, (600, 0), walled, 0.1)  # nor behind a wall
    fans.spare(13.0, (600, 250), clear, 0.1)  # nor beside it
    assert fans.lingers(13.0, (600, 0), clear)
    for _ in range(3):
        fans.spare(13.0, (600, 0), clear, 0.1)
    fans.hurt((600, 0), clear)  # it does burn: count anew
    for _ in range(3):
        fans.spare(13.0, (600, 0), clear, 0.1)
    assert fans.fans
    fans.spare(13.0, (600, 0), clear, 0.1)
    assert not fans.fans
    fans = over()
    for _ in range(3):
        fans.spare(13.0, (600, 0), clear, 0.1)
    fans.hurt((600, 0), clear)  # by whatever it was
    fans.spare(13.0, (600, 0), clear, 0.1)
    assert fans._ended
    for _ in range(3):
        fans.spare(13.0, (600, 0), clear, 0.1)
    assert not fans.lingers(13.0, (600, 0), clear)


def test_a_fan_in_its_usual_time_is_not_over_because_it_does_no_harm():
    fans = fired()
    for _ in range(9):
        fans.spare(10.0 + WARM, (600, 0), clear, 0.1)
    assert fans.fans


def test_a_fan_past_its_time_goes_on_turning_and_with_its_crystal():
    fans = over()
    for step in range(1, 9):
        watch(fans, 13.0 + step / 10, (600, 150), crystal())
    assert fans.lingers(13.8, (600, 150), clear)
    fans = over()
    watch(fans, 13.1, (600, 0), crystal(y=300))  # thrown there by his cast
    assert not fans.lingers(13.1, (600, 0), clear) and fans.lingers(13.1, (600, 300), clear)


def test_of_two_slowed_fans_the_nearer_is_blamed():
    fans, pair = Fans(), lambda **more: (crystal(ident=1, **more), crystal(x=300, ident=2, **more))
    watch(fans, 10.0, (600, 0), *pair(firedAgo=0.0))
    for step in range(1, 28):
        watch(fans, 10.0 + step / 10, (600, 0), *pair())
    assert not fans.fans and fans.lingers(12.7, (600, 0), clear) and set(fans.fans) == {2}


def test_a_guess_replaces_the_fan_that_is_over():
    fans = over()
    watch(fans, 13.1, (600, 0), crystal(), lost={1})
    fans.burnt(13.1, (600, 0), clear)
    assert fans.fans[1].felt and not fans.lingers(13.1, (600, 0), clear)


@pytest.mark.parametrize("change, frames, dash, call, quiet", [
    (0, 2, None, False, 0.1),
    (-2, 2, None, False, 0.0),  # a burn: from the start
    (30, 2, None, False, 0.05),  # healed: a burn may be hidden in it
    (None, 2, None, False, 0.05),  # his health was not to be read
    (0, 20, None, False, 0.05),  # too long since the last decision
    (0, 2, 0.1, False, 0.05), (0, 2, 0.4, False, 0.1),  # dashed so long ago: safe, over
    (0, 2, 0.0, True, 0.05)])
def test_only_time_in_which_it_could_have_burnt_him_counts_against_a_fan(monkeypatch, change, frames, dash, call, quiet):
    policy = policy_with_intent(monkeypatch)
    for step in range(28):
        obs = scene(step / 10)
        if step > 25:
            obs["enemies"][0].pop("firedAgo")
        obs["elapsed_frames"] = 2
        policy.act(obs)
    fan, = (*policy._fans._ended.values(), *policy._fans.fans.values())
    fan.quiet, at = 0.05, policy._game_now
    monkeypatch.setattr(policy, "_game_now", at + frames * 0.025)
    if dash:
        policy._dash_at, policy._dash_from = at - dash, (0, 0)
    monkeypatch.setattr(policy, "_call_protected", call)
    obs["hero"]["hp"] = None if change is None else 200 + change
    policy._feel_fan(obs, obs["hero"], (600, 0))
    assert fan.quiet == pytest.approx(quiet)
