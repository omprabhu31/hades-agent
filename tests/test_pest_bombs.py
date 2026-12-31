"""The armoured Pest's thrown bombs (handoff 275)."""
import math

import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE, SPECIAL
from agent.env.lightning import visible_lightning
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _BOMB_POISON, _BOMB_POISONED, _PuddleZone
from agent.policy.pest_bombs import AIMED, BARREL, HALF_X, HALF_Y, LATEST, SOONEST, Bomb, PestBombs, flight

VISIT = ("D_Nowhere", 46)


def still(at):
    return 0.0, 0.0


def everywhere(place):
    return True


def thrown(ago=0.1, distance=625.0):
    """A bomb thrown from the right at 0.9 s, seen at 1.0; it comes down at (-55, 0)."""
    bombs = PestBombs()
    bombs.observe(VISIT, 1.0, still, [(5, (distance, 0.0), ago)], (), everywhere)
    return bombs


def test_it_comes_down_the_barrel_beyond_where_he_stood():
    bombs = thrown()
    lands = -0.1 + flight(625)  # 1.4 s from now
    assert bombs.strikes(1.0, still, lands + 0.01) == 1
    assert bombs.strikes(1.0, still, lands - 0.01) == 0
    for x, y, hit in ((-BARREL - HALF_X + 1, 0, 1), (-BARREL - HALF_X - 1, 0, 0), (-BARREL + HALF_X - 1, 0, 1),
                      (-BARREL + HALF_X + 1, 0, 0), (-BARREL, HALF_Y - 1, 1), (-BARREL, HALF_Y + 1, 0)):
        assert bombs.strikes(1.0, lambda at: (x, y), 2) == hit
    assert bombs.strikes(1.0, still, 2, (lands - 0.1, lands + 0.1)) == 0
    assert bombs.live(1.0 + lands - 0.01) and not bombs.live(1.0 + lands + 0.01)


def test_the_flight_of_the_recorded_hits():
    """Live117 to live119: distance, and seconds from the throw to the hit."""
    for distance, seconds in ((1066, 1.95), (493, 1.358), (679, 1.573), (333, 1.162), (428, 1.31), (390, 1.259),
                              (785, 1.689), (501, 1.376)):
        assert flight(distance) == pytest.approx(seconds, abs=0.031)


def test_the_places_where_recorded_bombs_came_down():
    """Live123: the Pest, the hero at the throw and 0.2 s before, and the end of the bomb, seen from the hero."""
    for origin, before, end in (((456.0, -724.0), (0.0, 0.0), (-30.0, 48.5)), ((-1126.0, 377.0), (-65.0, -20.0), (55.0, -18.0))):
        bombs = PestBombs()
        bombs.observe(VISIT, 1.0, lambda at: before if at < 0.8 else (0.0, 0.0), [(5, origin, 0.1)])
        if before == (0.0, 0.0):
            assert math.dist(bombs._bombs[0].place, end) < 5
        # Aimed at where he was, as far as he is.
        away = math.dist(origin, bombs._bombs[0].place)
        assert away == pytest.approx(math.dist(origin, (0.0, 0.0)) + BARREL)


def test_it_is_aimed_at_where_he_was_a_little_before_the_throw():
    bombs = PestBombs()
    bombs.observe(VISIT, 1.0, lambda at: (540.0 * at, 0.0), [(5, (0.0, 9000.0), 0.1)])
    there = 540.0 * (0.9 - AIMED)  # from so far away the line of the throw is nearly upright
    x, y = bombs._bombs[0].place
    assert x == pytest.approx(there, abs=5) and y == pytest.approx(-BARREL, abs=25)


def test_one_throw_is_one_bomb_and_a_pair_is_two():
    bombs = thrown()
    bombs.observe(VISIT, 1.1, still, [(5, (600.0, 0.0), 0.2)])
    assert bombs.strikes(1.1, still, 2) == 1
    bombs.observe(VISIT, 1.2, still, [(5, (600.0, 0.0), 0.05)])
    assert bombs.strikes(1.2, still, 2) == 2


def test_an_old_shot_a_missing_one_and_another_room_give_none():
    assert not thrown(ago=0.6).live(1.0) and not thrown(ago=None).live(1.0)
    bombs = thrown()
    bombs.observe(("D_Elsewhere", 47), 1.1, still, [])
    assert not bombs.live(1.1)


def ring(place, thrown_at, now):
    return place, round(now - thrown_at, 2)


def seen(bombs, now, *rings, shows=everywhere, throwers=()):
    """A look at `now` at rings (place, when thrown)."""
    bombs.observe(VISIT, now, still, throwers, [ring(place, at, now) for place, at in rings if round(now - at, 2) >= 0.2], shows)


def test_a_ring_without_a_throw_may_come_down_at_any_time_of_the_window():
    bombs = PestBombs()
    seen(bombs, 0.9)
    seen(bombs, 1.0, ((50.0, 0.0), 0.8))
    assert bombs.strikes(1.0, still, SOONEST - 0.21) == 0 and bombs.strikes(1.0, still, SOONEST - 0.19) == 1

    def leaves(when):
        return lambda at: (0.0, 0.0) if at < when else (0.0, HALF_Y + 1)

    assert bombs.strikes(1.0, leaves(SOONEST - 0.21), 3) == 0 and 0 < bombs.strikes(1.0, leaves(SOONEST - 0.19), 3) < 0.1
    assert bombs.strikes(1.0, lambda at: (0.0, HALF_Y + 1) if at < LATEST - 0.21 else (0.0, 0.0), 3) > 0
    # He does not know when: it counts by the share of the time in which it would hit him (handoff 402).
    shares = [bombs.strikes(1.0, leaves(when), 3) for when in (1.2, 1.6, 2.0, 3.0)]
    assert shares == sorted(shares) and shares[-1] == 1 and 0.3 < shares[1] < 0.4
    # A dash's immunity covers a part of the window only.
    assert 0.8 < bombs.strikes(1.0, still, 3, (SOONEST - 0.2, SOONEST + 0.04)) < 1
    assert bombs.strikes(1.0, still, 3, (0.0, 3.0)) == 0
    assert bombs.live(1.0 + LATEST - 0.21) and not bombs.live(1.0 + LATEST - 0.19)


def test_the_window_holds_every_recorded_bomb_of_a_throw_he_did_not_see():
    """36 recorded ones came down 1.52 to 2.86 s after the throw; the nearest edge of the picture gives 1.2."""
    assert (SOONEST, LATEST) == (1.2, 2.9)


def test_a_bomb_whose_ring_he_can_no_longer_see_stays_until_its_latest_time():
    bombs = PestBombs()
    seen(bombs, 0.9)
    seen(bombs, 1.0, ((0.0, 0.0), 0.8))
    for k in range(1, 27):
        seen(bombs, 1.0 + 0.1 * k, shows=lambda place: False)
        assert bombs.live(1.0 + 0.1 * k)
    assert bombs.strikes(3.6, still, 1) == 1 and not bombs.live(3.71)


def test_a_ring_of_another_throw_is_another_bomb():
    """The ring came 0.15 s before that of the throw he saw could: another Pest's, near the same place."""
    bombs = PestBombs()
    seen(bombs, 0.9)
    seen(bombs, 1.0, ((-55.0, 0.0), 0.75), throwers=[(5, (625.0, 0.0), 0.1)])
    assert bombs.strikes(1.0, still, 3) == 2


def test_a_ring_that_came_into_view_before_its_thrower_is_one_bomb():
    bombs, there = PestBombs(), ((-55.0, 0.0), 0.7)
    seen(bombs, 0.9)
    seen(bombs, 1.0)
    seen(bombs, 1.05, there)
    seen(bombs, 1.1, there, throwers=[(5, (625.0, 0.0), 0.4)])
    bomb, = bombs._bombs
    assert bomb.thrown is None and bomb.latest > 0.7 + flight(625)  # its time stays open
    # A throw after that ring was drawn is another bomb, and so is one at another place.
    for place, ago in (((625.0, 0.0), 0.1), ((625.0, 900.0), 0.4)):
        bombs = PestBombs()
        seen(bombs, 1.0)
        seen(bombs, 1.05, there if ago == 0.1 else ((400.0, 0.0), 0.7))
        seen(bombs, 1.1, there if ago == 0.1 else ((400.0, 0.0), 0.7), throwers=[(5, place, ago)])
        assert len(bombs._bombs) == 2


def test_a_ring_at_a_place_he_could_not_see_before_has_no_known_time():
    """At the same two looks its age, 0.2 or 0.31 s, makes no difference."""
    def after(age, shows):
        bombs = PestBombs()
        seen(bombs, 0.6, shows=shows)
        seen(bombs, 1.0, ((0.0, 0.0), 1.0 - age))
        return [(bomb.soonest, bomb.latest, bomb.thrown) for bomb in bombs._bombs]

    hidden = after(0.2, lambda place: False)
    assert hidden == after(0.31, lambda place: False) and hidden[0][2] is None
    assert after(0.2, everywhere) != after(0.31, everywhere)


def test_an_older_ring_is_not_taken_for_a_throw_whose_own_is_not_drawn_yet():
    bombs, there = PestBombs(), ((-55.0, 0.0), 0.3)
    seen(bombs, 0.9, shows=lambda place: False)
    seen(bombs, 1.0, there, throwers=[(5, (625.0, 0.0), 0.05)])
    seen(bombs, 1.2, there, ((-50.0, 0.0), 0.95), throwers=[(5, (625.0, 0.0), 0.25)])
    old, new = sorted(bombs._bombs, key=lambda bomb: bomb.place)
    assert old.origin is None and old.soonest == 1.0
    assert new.origin is not None and new.latest == pytest.approx(0.95 + flight(620))


@pytest.mark.parametrize("rings", [1, 2])
def test_older_rings_near_a_throw_he_saw_keep_an_open_time(rings):
    """He cannot say whether one of them is that throw's, and it may come down at once."""
    bombs = thrown(ago=0.3)  # at 0.7 s, its ring not in the picture
    seen(bombs, 1.05, shows=lambda place: False)
    seen(bombs, 1.1, *[((-55.0, 0.0), 0.5), ((-20.0, 0.0), 0.7)][:rings])
    assert len(bombs._bombs) == rings and all(bomb.soonest == 1.1 for bomb in bombs._bombs)
    seen(bombs, 1.14, *[((-55.0, 0.0), 0.5), ((-20.0, 0.0), 0.7)][:rings], throwers=[(5, (625.0, 0.0), 0.44)])
    assert len(bombs._bombs) == rings and bombs.strikes(1.14, still, 0.1) == rings


def test_an_older_ring_that_stands_for_a_throw_does_not_hide_the_next_one():
    bombs, there = thrown(ago=0.3), ((-55.0, 0.0), 0.5)
    seen(bombs, 1.05, shows=lambda place: False)
    seen(bombs, 1.1, there)
    seen(bombs, 1.12, there, throwers=[(6, (640.0, 0.0), 0.42)])
    assert len(bombs._bombs) == 2


def test_an_older_ring_does_not_take_the_place_of_one_whose_time_fits():
    bombs = PestBombs()
    seen(bombs, 1.0, shows=lambda place: place[0] < 0)  # the floor at the right is not in the picture yet
    throw = [(5, (625.0, 0.0), 0.25)]  # should come down at (-55, 0)
    seen(bombs, 1.1, ((-80.0, 0.0), 0.85), ((-55.0 + 60.0, 0.0), -0.4), throwers=throw)
    own, = [bomb for bomb in bombs._bombs if bomb.origin is not None]
    assert own.place == (-80.0, 0.0) and len(bombs._bombs) == 2
    # Nearer to the expected place than its own ring, and about to land.
    bombs = PestBombs()
    seen(bombs, 1.0, shows=lambda place: place[0] < -60)
    seen(bombs, 1.1, ((-80.0, 0.0), 0.85), ((-50.0, 0.0), -0.4), throwers=throw)
    assert len(bombs._bombs) == 2 and bombs.strikes(1.1, still, 0.2) == 1
    # One of another time drawn just now is another bomb.
    bombs = PestBombs()
    seen(bombs, 0.9)
    seen(bombs, 1.1, ((-55.0, 0.0), 0.8), throwers=[(5, (625.0, 0.0), 0.4)])
    assert len(bombs._bombs) == 2


def test_an_older_ring_stands_for_one_throw_only():
    bombs, there = PestBombs(), ((-55.0, 0.0), 0.7)
    seen(bombs, 1.0)
    seen(bombs, 1.05, there)
    throwers = [(5, (625.0, 0.0), 0.4), (6, (640.0, 0.0), 0.38)]
    seen(bombs, 1.1, there, throwers=throwers)
    assert len(bombs._bombs) == 2
    seen(bombs, 1.14, there, throwers=[(ident, at, ago + 0.04) for ident, at, ago in throwers])
    assert len(bombs._bombs) == 2


def test_one_ring_belongs_to_one_throw():
    bombs = PestBombs()
    seen(bombs, 0.85)
    seen(bombs, 1.0, ((-55.0, 0.0), 0.7), throwers=[(5, (600.0, 0.0), 0.3), (6, (610.0, 0.0), 0.29)])
    assert len(bombs._bombs) == 2 and sum(bomb.ring is not None for bomb in bombs._bombs) == 1


def test_a_bomb_whose_ring_is_still_drawn_has_not_come_down():
    lands = 0.9 + flight(625)
    bombs = thrown()
    for now in (1.1, lands - 0.05, lands + 0.02):
        seen(bombs, now, ((-55.0, 0.0), 0.9))
    assert bombs.live(lands + 0.02) and bombs.strikes(lands + 0.02, still, 1) == 1
    seen(bombs, lands + 0.1)
    assert not bombs._bombs
    bombs = PestBombs()  # first seen after the longest time expected, at a slow look
    seen(bombs, 0.0)
    seen(bombs, 2.13, ((0.0, 0.0), 0.0))
    assert bombs.live(2.13) and bombs.strikes(2.13, still, 1) == 1


def test_at_its_last_moment_it_is_over_for_both_questions():
    bombs = thrown()
    at = bombs._bombs[0].latest
    assert not bombs.live(at) and bombs.strikes(at, still, 1) == 0


def test_a_ring_at_the_first_look_has_no_known_time():
    bombs = PestBombs()
    seen(bombs, 1.0, ((0.0, 0.0), -0.5))
    bomb, = bombs._bombs
    assert bomb.thrown is None and (bomb.soonest, bomb.latest) == (1.0, pytest.approx(1.0 - 0.2 + LATEST))


def test_the_bomb_has_come_down_when_its_ring_is_gone_and_not_before():
    there = (0.0, 0.0), 0.8
    for shows, over in ((everywhere, True), (lambda place: False, False)):
        bombs = PestBombs()
        seen(bombs, 0.9)
        for k in range(24):
            seen(bombs, 1.0 + 0.1 * k, there)
            assert bombs.live(1.0 + 0.1 * k)  # also after the longest time expected
        bombs = PestBombs()
        seen(bombs, 0.9)
        seen(bombs, 1.0, there)
        seen(bombs, 1.1, shows=shows)
        assert bombs.live(1.1) is not over


def test_a_ring_that_was_there_before_it_came_into_view_has_no_known_time():
    """Its age is no use to him: at the same looks a younger and an older one are the same."""
    def after(at):
        bombs = PestBombs()
        for now in (1.0, 1.1, 1.2):
            seen(bombs, now)
        seen(bombs, 1.3, ((0.0, 0.0), at))
        return [(bomb.place, bomb.soonest, bomb.latest, bomb.thrown) for bomb in bombs._bombs]

    assert after(0.2) == after(0.8) == [((0.0, 0.0), 1.3, pytest.approx(1.3 - 0.2 + LATEST), None)]
    assert after(1.09) == [((0.0, 0.0), pytest.approx(1.09 + SOONEST), pytest.approx(1.09 + LATEST), pytest.approx(1.09))]


def test_a_ring_puts_the_throw_he_saw_in_its_place_and_time():
    bombs = thrown()
    for now in (1.1, 1.2):
        seen(bombs, now, ((-155.0, 20.0), 0.9), throwers=[(5, (625.0, 0.0), now - 0.9)])
    lands = 0.9 + flight(math.dist((625.0, 0.0), (-155.0, 20.0)) - BARREL)
    assert len(bombs._bombs) == 1
    assert bombs.strikes(1.2, still, lands - 1.2 - 0.01) == 0 and bombs.strikes(1.2, still, lands - 1.2 + 0.01) == 1
    assert bombs.strikes(1.2, lambda at: (-155.0 + HALF_X - 1, 20.0), 2) == 1
    assert bombs.strikes(1.2, lambda at: (-155.0 + HALF_X + 1, 20.0), 2) == 0


def test_a_ring_seen_before_its_throw_is_one_bomb():
    bombs = PestBombs()
    seen(bombs, 0.95)
    seen(bombs, 1.1, ((-55.0, 0.0), 0.9))
    seen(bombs, 1.2, ((-55.0, 0.0), 0.9), throwers=[(5, (625.0, 0.0), 0.3)])
    bomb, = bombs._bombs
    assert bomb.soonest == bomb.latest == pytest.approx(0.9 + flight(625))


@pytest.mark.parametrize("every", [0.05, 0.1, 0.2, 0.3])
def test_every_ring_is_one_bomb_at_any_pace(every):
    """Live123 at 3737 s: two Pests out of sight throw a pair each, two of the four 0.04 s apart."""
    rings = [((20.0, 50.0), 0.61), ((-10.0, 55.0), 0.77), ((20.0, 50.0), 0.81), ((-10.0, 55.0), 0.97)]
    bombs, now = PestBombs(), 0.6
    while now < 1.8:
        seen(bombs, now, *rings)
        assert len(bombs._bombs) == sum(round(now - at, 2) >= 0.2 for _, at in rings)
        now += every
    assert bombs.strikes(now, still, 3) == 4


def test_two_throws_at_once_and_their_rings_stay_two_bombs():
    bombs, throws = PestBombs(), [(5, (600.0, 0.0), 0.3), (6, (-900.0, 0.0), 0.27)]
    seen(bombs, 0.85)
    rings = [((-55.0, 0.0), 0.7), ((55.0, 0.0), 0.73)]
    seen(bombs, 1.0, *rings, throwers=throws)
    assert sorted((bomb.thrower, bomb.place) for bomb in bombs._bombs) == [(5, (-55.0, 0.0)), (6, (55.0, 0.0))]
    seen(bombs, 1.1, *rings, ((9.0, 0.0), 0.9))
    assert bombs.strikes(1.1, still, 3) == 3


def test_the_marker_reaches_the_policy_once_drawn_and_on_the_screen():
    hero, view = {"x": 0.0, "y": 0.0}, {"x": 0.0, "y": 0.0, "halfWidth": 1129.0, "halfHeight": 635.0}

    def passed(age, x=0.0):
        rows = [{"kind": "GrenadierWeapon", "x": x, "y": 0.0, "age": age, "thrower": 5}]
        return visible_lightning(rows, hero, view)

    assert passed(0.21) == [{"kind": "GrenadierWeapon", "x": 0.0, "y": 0.0, "age": 0.21}]
    assert passed(2.45) and not passed(0.19) and passed(2.85) and not passed(3.2)
    assert passed(0.5, 1020.0) and not passed(0.5, 1040.0)
    assert not visible_lightning([{"kind": "HarpyLightning", "x": 0.0, "y": 0.0, "age": 0.8}], hero, view)


def frame(t, x, y, name, **pest):
    return {"room": {"name": "D_Nowhere", "depth": 46, "combat": True, "biome": "Styx"}, "screen": "InGameUI",
            "hud": True, "hero": {"x": x, "y": y, "angle": 0, "hp": 100, "maxHp": 100, "castAmmo": 0, "traits": []},
            "enemies": [{"id": 5, "name": name, "x": 500.0, "y": 0.0, "los": True, "hpFrac": 1.0, "angle": 180, **pest},
                        {"id": 6, "name": "Crawler", "x": 150.0, "y": 0.0, "los": True, "hpFrac": 1.0, "angle": 180}],
            "doors": [], "traps": [], "breakables": [], "elapsed_frames": 2,
            "view": {"x": x, "y": y, "halfWidth": 1066, "halfHeight": 600}, "camera": {"time": t}}


def fight(name, marker=False):
    """Whether the bomb thrown at 0.2 s finds him, and what he did."""
    policy, x, y, buttons, place = HeuristicPolicy(), 0.0, 0.0, [], None
    for k in range(18):
        t = 0.1 * k
        if k == 0:
            place = x - BARREL, y  # thrown from the right
        shot = {"firedAgo": round(t - 0.2, 2)} if k >= 2 else {}
        if t >= 0.2 + flight(500):
            break
        obs = frame(t, x, y, name, **shot)
        if marker and k >= 4:
            obs["groundWarnings"] = [{"kind": "GrenadierWeapon", "x": place[0], "y": place[1], "age": round(t - 0.2, 2)}]
        move, button, _ = map(int, policy.act(obs))
        policy.note_applied_movement(move)
        policy.note_applied_button(button)
        buttons.append(button)
        if move and button in (IDLE, DASH):
            dx, dy = combat_direction(move - 1)
            step = 300 if button == DASH else 54
            x, y = x + step * dx, y + step * dy
    return ((x - place[0]) / 349) ** 2 + ((y - place[1]) / 164) ** 2 <= 1, buttons


def test_he_is_gone_when_it_comes_down_and_swings_until_then():
    hit, buttons = fight("ThiefImpulseMineLayer")
    assert not hit and ATTACK in buttons
    assert fight("SomeoneElse")[0]


def test_the_marker_alone_moves_him_out():
    hit, buttons = fight("SomeoneElse", marker=True)
    assert not hit and ATTACK in buttons


def test_without_the_picture_a_ring_that_is_not_sent_is_not_gone():
    for pictured in (True, False):
        policy, ring = HeuristicPolicy(), {"kind": "GrenadierWeapon", "x": 0.0, "y": 0.0}
        for k in range(1, 5):
            obs = frame(0.1 * k, 0.0, 0.0, "SomeoneElse")
            if k == 3:
                obs["groundWarnings"] = [{**ring, "age": 0.21}]
            if k == 4 and not pictured:
                del obs["view"]
            policy.act(obs)
        assert policy._pest_bombs.live(0.4) is not pictured


@pytest.mark.parametrize("pace", [1.0, 0.92, 1.08])
def test_a_known_time_outlasts_a_clock_that_drifts(pace):
    """Live127, D_Combat02 at 2370.6 s: his clock counts whole frames, 0.10 s for 0.11 s of the game, and after
    half a second a bomb of a throw he saw was one of unknown time (handoff 325)."""
    bombs, lands = PestBombs(), flight(1000)
    for look in range(1, 19):
        game = 0.1 * look
        now = game * pace
        throw = [(5, (1000.0, 0.0), game)] if game < 0.45 else []
        rings = [((-BARREL, 0.0), now - game)] if game >= 0.2 else []
        seen(bombs, now, *rings, throwers=throw)
        bomb, = bombs._bombs
        assert bomb.soonest == bomb.latest
        if game > 0.5:
            assert bomb.soonest - now == pytest.approx(lands - game, abs=0.02)


def test_a_pair_on_one_spot_stays_two_when_the_first_comes_down():
    bombs, place = PestBombs(), (0.0, 0.0)
    for look in range(1, 8):
        now = 0.1 * look
        seen(bombs, now, *[(place, at) for at in (0.0, 0.2) if now - at >= 0.2])
    assert len(bombs._bombs) == 2
    seen(bombs, 0.8, (place, 0.2))
    bomb, = bombs._bombs
    assert bomb.thrown == pytest.approx(0.2)


def test_a_long_throw_is_still_awaited_after_the_usual_time():
    """Live127: the bombs of a Pest 2,000 units off flew for 2.72 to 2.86 s."""
    bombs = PestBombs()
    for look in range(1, 26):
        seen(bombs, 0.1 * look, *([((0.0, 0.0), 0.0)] if look >= 2 else []))
    assert bombs.strikes(2.5, lambda at: (400.0, 0.0) if at < 0.3 else (0.0, 0.0), 1.0) > 0


def test_he_does_not_dash_out_of_a_beam_under_a_bomb(monkeypatch):
    from agent.policy.snakestones import Fan

    def step(bomb):
        policy = HeuristicPolicy()
        for k in range(3):
            obs = frame(0.1 * k, 0.0, 0.0, "SomeoneElse")
            if k == 2:
                policy._fans.fans = {9: Fan(-0.8, 0.2, (0.0, 500.0), [90.0])}
                monkeypatch.setattr(policy._fans, "observe", lambda *a, **k: None)
                if bomb is not None:
                    policy._pest_bombs._bombs = [Bomb(bomb, 0.7, 0.7)]
                    monkeypatch.setattr(policy._pest_bombs, "observe", lambda *a, **k: None)
            before = policy._out_of_fans
            chosen = []
            monkeypatch.setattr(policy, "_out_of_fans", lambda *a: chosen.append(before(*a)) or chosen[-1])
            policy.act(obs)
            monkeypatch.setattr(policy, "_out_of_fans", before)
        return chosen[-1]
    move, button = step(None)
    dx, dy = combat_direction(move - 1)
    place = 300 * dx, 300 * dy
    after, button = step(place)
    dx, dy = combat_direction(after - 1)
    assert after and after != move
    assert ((300 * dx - place[0]) / HALF_X) ** 2 + ((300 * dy - place[1]) / HALF_Y) ** 2 > 1


def under(policy, place, lands):
    """`policy` two looks into a fight in the Temple, with one bomb coming down there in `lands` seconds."""
    for k in range(2):
        policy.act(frame(0.1 * k, 0.0, 0.0, "SomeoneElse"))
    policy._pest_bombs._bombs = [Bomb(place, policy._game_now + lands, policy._game_now + lands)]
    return frame(0.2, 0.0, 0.0, "SomeoneElse"), (0.0, 0.0)


def marks(policy, obs, position, move, button, early=0.2):
    return policy._out_of_marks(obs, position, move, button, policy._pest_bombs, 1, 1, None, early)


def test_he_leaves_a_ring_with_time_to_spare():
    """Live127, D_Combat03 at 2769 s: he left when it was just enough by the reckoning, and his way bent."""
    policy = HeuristicPolicy()
    obs, position = under(policy, (0.0, 0.0), 0.85)
    assert marks(policy, obs, position, 0, IDLE, early=0.0) == (0, IDLE)
    move, button = marks(policy, obs, position, 0, IDLE)
    assert move and button == IDLE
    policy._pest_bombs._bombs[0].soonest = policy._pest_bombs._bombs[0].latest = policy._game_now + 1.2
    assert marks(policy, obs, position, 0, ATTACK) == (0, ATTACK)


def test_a_walk_out_of_another_attack_does_not_go_under_a_bomb():
    """Live127, D_Combat03 at 2771.7 s: six units outside the ring he turned back 0.16 s before it came down."""
    policy = HeuristicPolicy()
    obs, position = under(policy, (-371.0, 24.0), 0.16)
    policy.reflex_movement = True
    move, button = marks(policy, obs, position, 5, IDLE)
    assert button == IDLE and combat_direction(move - 1)[0] > -0.1


def test_no_weapon_while_a_dash_carries_him_through_a_bomb():
    policy = HeuristicPolicy()
    obs, position = under(policy, (0.0, 0.0), 0.2)
    move, button = marks(policy, obs, position, 0, IDLE)
    assert button == DASH and policy._mark_due
    policy = HeuristicPolicy()
    obs, _ = under(policy, (0.0, 0.0), 0.2)
    policy._pest_bombs.observe = lambda *a, **k: None
    assert int(policy.act(obs)[1]) == DASH and policy._dash_through
    policy.note_applied_button(DASH)
    assert int(policy.act(frame(0.3, 200.0, 0.0, "SomeoneElse"))[1]) not in (ATTACK, SPECIAL, CAST)


def test_a_dash_out_of_another_blow_rather_lands_clear_of_a_bomb():
    policy = HeuristicPolicy()
    obs, position = under(policy, (300.0, 0.0), 0.6)

    def rank(move):
        return -combat_direction(move - 1)[0]  # to the right if it can

    assert combat_direction(policy._safe_dash(obs, position, rank) - 1)[0] < 0.9
    policy._pest_bombs._bombs = []
    assert combat_direction(policy._safe_dash(obs, position, rank) - 1)[0] > 0.9


def test_a_bomb_of_the_last_room_turns_no_dash():
    policy = HeuristicPolicy()
    obs, position = under(policy, (300.0, 0.0), 0.6)
    obs["room"]["depth"] = 47

    def rank(move):
        return -combat_direction(move - 1)[0]

    assert combat_direction(policy._safe_dash(obs, position, rank) - 1)[0] > 0.9


def test_any_dash_that_a_bomb_meets_on_its_way_holds_the_weapons_back():
    policy = HeuristicPolicy()
    obs, position = under(policy, (300.0, 0.0), 0.2)
    assert policy._dash_meets_bomb(obs, position, 1)
    policy._pest_bombs._bombs[0].soonest = policy._pest_bombs._bombs[0].latest = policy._game_now + 0.6
    assert not policy._dash_meets_bomb(obs, position, 1)


def test_a_row_missing_for_one_look_does_not_end_a_bomb_he_knows():
    bombs = PestBombs()
    for look in range(1, 12):
        now = 0.1 * look
        rings = [((-BARREL, 0.0), now - 0.1 * look)] if look >= 2 and look != 5 else []
        seen(bombs, now, *rings, throwers=[(5, (1000.0, 0.0), now)] if look < 5 else [])
        bomb, = bombs._bombs
        assert bomb.origin is not None and bomb.latest == pytest.approx(flight(1000))
    seen(bombs, flight(1000) - 0.2)
    assert not bombs._bombs


def through_act(place, lands, monkeypatch=None, meant=None):
    """What a whole decision makes of one bomb; `meant` stands for the action the rules before it chose."""
    policy = HeuristicPolicy()
    obs, position = under(policy, place, lands)
    monkeypatch.setattr(policy._pest_bombs, "observe", lambda *a, **k: None)
    seen, real = [], policy._out_of_marks

    def marked(obs, at, move, button, *rest, **more):
        if meant is not None:
            move, button = meant
            policy.reflex_movement = True
        seen.append(real(obs, at, move, button, *rest, **more))
        return seen[-1]
    monkeypatch.setattr(policy, "_out_of_marks", marked)
    policy.act(obs)
    return seen[-1], policy, position


def test_the_real_call_leaves_early_and_turns_a_walk_under_a_bomb(monkeypatch):
    (move, button), policy, _ = through_act((0.0, 0.0), 0.85, monkeypatch)
    assert move and button == IDLE
    (move, button), policy, _ = through_act((-371.0, 24.0), 0.26, monkeypatch, meant=(5, IDLE))
    assert button == IDLE and combat_direction(move - 1)[0] > -0.1


def test_one_bomb_does_not_drive_him_into_another_attack():
    """A heading that `check_walk` refuses weighs two bombs, as in 306, though one turns a walk (review of 325)."""
    policy = HeuristicPolicy()
    obs, position = under(policy, (0.0, 0.0), 0.6)
    refuse = policy._out_of_marks(obs, position, 0, IDLE, policy._pest_bombs, 1, 1, lambda move: False, 0.2, refused=2)
    assert refuse == (0, IDLE)
    policy = HeuristicPolicy()
    obs, position = under(policy, (0.0, 0.0), 0.6)
    assert policy._out_of_marks(obs, position, 0, IDLE, policy._pest_bombs, 1, 1, lambda move: True, 0.2, refused=2)[0]


def in_poison(soonest, latest, puddle, *, poisoned, dash=True, passes=True):
    """What he makes of a bomb on him, beside a puddle that `check_walk` lets no heading pass."""
    policy = HeuristicPolicy()
    obs, position = under(policy, (0.0, 0.0), 1.0)
    now, bomb = policy._game_now, policy._pest_bombs._bombs[0]
    bomb.soonest, bomb.latest = now + soonest, now + latest
    if not dash:
        policy._dash_at, policy._dash_wait = now, 9
    return policy._out_of_marks(
        obs, position, 0, IDLE, policy._pest_bombs, 0.5, 1, lambda move: False, 0.2, refused=2,
        spills=(lambda move: passes, [_PuddleZone(puddle, 185.0, y_scale=0.5)]), spilt=_BOMB_POISONED if poisoned else _BOMB_POISON)


def test_beside_a_puddle_he_does_not_wait_for_the_bomb():
    # live146, D_Combat06: six bombs, 150 HP. A puddle beside him barred every heading and weighed two bombs, and
    # once the bomb could come at any moment all ways seemed the same: he stood in the ring until it came down.
    assert in_poison(0.9, 2.6, (-190.0, 0.0), poisoned=False)[1] == DASH  # over it
    for soonest, latest in ((0.0, 1.7), (-0.5, 1.2), (-0.9, 0.8)):
        assert in_poison(soonest, latest, (0.0, 0.0), poisoned=False)[1] == DASH
        assert in_poison(soonest, latest, (0.0, 0.0), poisoned=True, dash=False)[0]  # one more dose costs little
    # Any other attack still weighs two bombs, and so does what is on the ground beside the puddle's way.
    assert in_poison(0.9, 2.6, (0.0, 0.0), poisoned=True, dash=False, passes=False) == (0, IDLE)


def evading(puddles, lands, *, plate=False, dash=True):
    """What he makes of a bomb with only the way east open, by the real check of the evasion."""
    from agent.macro import walkgraph
    policy, position = HeuristicPolicy(), (0.0, 0.0)
    obs, _ = under(policy, (150.0, 0.0), lands)
    obs["hero"], obs["room"]["name"] = {"x": 0.0, "y": 0.0}, "D_Nowhere"
    policy._pest_bombs._bombs[0].place = (-150.0, 0.0)
    obs["traps"] = [{"name": "AxeTrapTrigger", "x": 145 + walkgraph.PLATE_TRIGGER, "y": 0.0}] if plate else []
    policy._decision_seconds, policy._failed_moves = 0.2, set(range(2, 9))
    if not dash:
        policy._dash_at, policy._dash_wait = policy._game_now, 9
    policy._evade_ranged([_PuddleZone(at, wide, y_scale=0.5) for at, wide in puddles],
                         obs, position, 0, [], [], [], False, replan=True)
    check = policy._ranged_walk_check
    assert policy._spilt_walk[0] is check
    return check(1), policy._spilt_walk[1](1), policy._out_of_marks(
        obs, position, 0, IDLE, policy._pest_bombs, 0.51, 0.51, check, 0.2, refused=2,
        spills=policy._spilt_walk[1:], spilt=0.2)


def test_a_puddle_hides_no_trap_beyond_it():
    # Reviews of 402: the walk's guard is longer than one step, and the trap at its end is no poison.
    here = [((0.0, 0.0), 185.0)]
    assert evading(here, 0.65, plate=True, dash=False)[1:] == (False, (0, IDLE))
    assert evading(here, 0.65, dash=False)[1:] == (True, (1, IDLE))


def test_a_dash_that_may_overshoot_into_poison_pays_for_it():
    between, beyond = ((100.0, 0.0), 70.0), ((390.0, 0.0), 50.0)
    policy = HeuristicPolicy()
    obs, position = under(policy, (0.0, 0.0), 0.2)
    policy._failed_moves = set(range(2, 9))

    def dashes(puddles, spilt):
        zones = [_PuddleZone(at, wide, y_scale=0.5) for at, wide in puddles]
        return policy._out_of_marks(obs, position, 0, IDLE, policy._pest_bombs, 0.51, 0.51, lambda move: True, 0.2,
                                    refused=2, spills=(lambda move: True, zones), spilt=spilt)[1] == DASH
    assert dashes([between], 0.8)
    assert not dashes([between, beyond], 0.8)
    assert dashes([between, beyond], 0.2)  # poisoned already: the bomb is worse


def test_the_poison_goes_with_its_own_check_alone(monkeypatch):
    for own in (True, False):
        policy, seen = HeuristicPolicy(), []
        obs, _ = under(policy, (0.0, 0.0), 0.85)
        monkeypatch.setattr(policy._pest_bombs, "observe", lambda *a, **k: None)
        monkeypatch.setattr(policy._puddles, "zones", lambda *a, **k: [((0.0, 0.0), 185.0, 0.5)])
        real, marked = policy._evade_ranged, policy._out_of_marks

        def evade(*rest, **more):
            action = real(*rest, **more)
            if not own and policy._ranged_walk_check:
                check = policy._ranged_walk_check
                policy._ranged_walk_check = lambda move: check(move)  # wrapped, as for a stone he fetches
            return action
        monkeypatch.setattr(policy, "_evade_ranged", evade)
        monkeypatch.setattr(policy, "_out_of_marks", lambda *a, **k: seen.append(k.get("spills")) or marked(*a, **k))
        policy.act(obs)
        assert bool(seen[-1]) is own


def test_a_walk_out_of_something_else_does_not_go_on_under_a_likely_bomb():
    policy = HeuristicPolicy()
    obs, position = under(policy, (-160.0, 0.0), 0.0)
    bomb, = policy._pest_bombs._bombs
    policy._dash_at, policy._dash_wait = policy._game_now, 9
    bomb.soonest, bomb.latest = policy._game_now + 0.1, policy._game_now + 1.1
    bomb.place = (position[0] + 160.0, position[1])
    policy.reflex_movement = True
    move, _ = policy._out_of_marks(obs, position, 1, IDLE, policy._pest_bombs, 0.51, 0.51, None, 0.2, refused=2)
    assert move != 1


def test_a_bomb_whose_time_he_knows_counts_whole_and_an_open_one_by_its_share():
    bombs, here = PestBombs(), (0.0, 0.0)
    bombs._bombs = [Bomb(here, 0.7, 0.7)]

    def leaves(at):
        return here if at < 0.6 else (400.0, 0.0)
    assert bombs.strikes(0.0, leaves, 1.3) == 0 and bombs.strikes(0.0, leaves, 1.3, early=0.2) == 1
    bombs._bombs = [Bomb(here, 0.2, 2.2)]
    assert 0 < bombs.strikes(0.0, leaves, 1.3) < 0.6 and bombs.strikes(0.0, lambda at: here, 1.3) == 1


def test_the_hold_after_a_dash_through_a_bomb_ends_with_the_decision():
    policy = HeuristicPolicy()
    obs, position = under(policy, (0.0, 0.0), 0.2)
    assert marks(policy, obs, position, 0, IDLE)[1] == DASH and policy._mark_due
    policy._stadium_threats(obs, position, [])
    assert not policy._mark_due


def test_out_of_a_beam_he_does_not_walk_under_a_bomb(monkeypatch):
    from agent.policy import heuristic
    from agent.policy.snakestones import Fan

    def walk(weight):
        monkeypatch.setattr(heuristic, "_FAN_BOMB", weight)
        policy = HeuristicPolicy()
        obs, position = under(policy, (0.0, -200.0), 0.2)
        monkeypatch.setattr(HeuristicPolicy, "_protective_dash_ready", False)
        policy._fans.fans = {9: Fan(policy._game_now - 0.8, policy._game_now, (-500.0, 60.0), [0.0])}
        return policy._out_of_fans(obs, position, 3, IDLE)[0]
    assert combat_direction(walk(12.0) - 1)[1] >= -0.1
    assert walk(0.0) == 3


def test_the_fans_know_of_a_ring_from_this_very_look(monkeypatch):
    from agent.policy.pest_bombs import MARKER
    from agent.policy.snakestones import Fan

    policy, known = HeuristicPolicy(), []
    for k in range(3):
        obs = frame(0.1 * k, 0.0, 0.0, "SomeoneElse")
        if k == 2:
            obs["groundWarnings"] = [{"kind": MARKER, "id": 3, "x": 100.0, "y": 0.0, "age": 0.3}]
            policy._fans.fans = {9: Fan(-0.8, 0.2, (0.0, 500.0), [90.0])}
            monkeypatch.setattr(policy._fans, "observe", lambda *a, **k: None)
            asked = policy._out_of_fans
            monkeypatch.setattr(policy, "_out_of_fans",
                                lambda *a: known.append(len(policy._pest_bombs._bombs)) or asked(*a))
        policy.act(obs)
    assert known == [1]
