"""Snakestones out over a pit, beyond the sword's reach (handoff 380)."""
import math

import pytest

from agent.env.actions import ATTACK, CAST, DASH, IDLE
from agent.env.navigation import CombatApproach, combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy import far_crystals
from agent.policy.far_crystals import FarCrystals
from agent.policy.fetch_stones import PICKUP_REACH, StoneFetch
from agent.policy.snakestones import HALF, REACH

WIDTH, DEEP = 3400.0, 800.0
MIRRORS = pytest.mark.parametrize("mirror", [None, 3000.0])


def box(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def room_of(*pillars):
    """A floor of 3,400 by 800 with a pit along its upper edge, 600 deep."""
    walls = (box(-300, DEEP, WIDTH + 300, DEEP + 300), box(-300, -900, WIDTH + 300, -600),
             box(-300, -900, 0, DEEP + 300), box(WIDTH, -900, WIDTH + 300, DEEP + 300), *pillars)
    return planner.RoomGrid({
        "room": "D_Combat02", "exits": {}, "anchors": {}, "landmarks": {},
        "blocking_polygons": [{"id": k, "kind": "wall", "vertices": wall} for k, wall in enumerate(walls)],
        "gap_polygons": [{"id": 99, "kind": "pit", "vertices": box(0, -600, WIDTH, 0)}]})


ROOM = room_of()
PILLAR = room_of(box(1450, 80, 1650, 180))
FAR = 1550.0, -260.0  # 298 from the nearest cell he can stand on
NEAR = 1550.0, -120.0


class Game:
    """The real policy on that floor, walking and dashing as it says."""

    def __init__(self, at, crystals, *, grid=ROOM, mirror=None, ammo=0, stones=(), rule=True):
        self.policy = HeuristicPolicy(infer_stalls=False)
        if not rule:
            self.policy._to_far_crystals = lambda *args: None
            self.policy._crystal_in_reach = lambda obs, position, targets, enemies, target: target
        self.at, self.crystals, self.grid, self.mirror, self.ammo = at, list(crystals), grid, mirror, ammo
        self.stones, self.names, self.more = dict(enumerate(stones, 100)), {}, {}

    def obs(self):
        def seen(place):
            return dict(zip("xy", planner.transform(place, self.mirror)))
        view = seen(self.at)
        return {"room": {"name": "D_Combat02", "depth": 44, "combat": True, "map": (self.grid, self.mirror)}, "hud": {}, "elapsed_frames": 2,
                "hero": {**view, "angle": 0, "hp": 200, "castAmmo": self.ammo, "traits": []},
                "enemies": [{"id": k, "name": self.names.get(k, "HeavyRangedForked"), "angle": 180, "hpFrac": 0.6,
                             "los": True, **seen(place), **self.more.get(k, {})}
                            for k, place in enumerate(self.crystals, 1)],
                "pickups": [{"id": k, "name": "AmmoPack", **seen(place)} for k, place in self.stones.items()],
                "view": {**view, "halfWidth": 960, "halfHeight": 540}}

    def act(self, obs=None):
        return tuple(map(int, self.policy.act(obs or self.obs())))[:2]

    def play(self, decisions, until=lambda game, move, button: False):
        for tick in range(decisions):
            move, button = self.act()
            if until(self, move, button):
                return tick
            if move:
                dx, dy = combat_direction(move - 1)
                dx = -dx if self.mirror is not None else dx
                reach = 300 if button == DASH else 54
                end = self.at[0] + dx * reach, self.at[1] + dy * reach
                if self.grid.terrain_step_clear(self.at, end):
                    self.at = end
        return None


@pytest.fixture(autouse=True)
def the_games_map(monkeypatch):
    """On the class: after a while without a hit the policy makes a new `CombatApproach`."""
    def view(self, obs):
        grid, mirror = obs["room"]["map"]
        return ("room", 1), grid, (True, mirror)
    monkeypatch.setattr(CombatApproach, "terrain_view", view)


@pytest.fixture(autouse=True)
def kept_stones(monkeypatch):
    """He owns three stones. `StoneFetch.observe` counts them anew on every visit, from those he
    holds and those on the floor; most of these games start after he has thrown them."""
    observe = StoneFetch.observe

    def known(self, *args):
        observe(self, *args)
        self.most_held = 3
    monkeypatch.setattr(StoneFetch, "observe", known)


@MIRRORS
def test_he_fetches_a_stone_from_the_other_end_of_the_floor(mirror):
    """950 units away: the ordinary fetch (285) goes no farther than 735."""
    game = Game((1550, 60), [FAR], mirror=mirror, stones=[(650, 350)])
    assert game.play(60, lambda game, *_: math.dist(game.at, (650, 350)) <= PICKUP_REACH) is not None


@MIRRORS
def test_not_for_a_stone_in_the_pit(mirror):
    game = Game((1550, 60), [FAR], mirror=mirror, stones=[(1500, -240)])
    game.act()
    assert game.policy._far_crystals._goal[0] == "hide"


@MIRRORS
def test_no_throw_into_a_pillar_but_from_beside_it(mirror):
    behind = 1550, 215
    assert not PILLAR.attack_clear(behind, FAR) and 280 < math.dist(behind, FAR) < 550
    old = Game(behind, [FAR], grid=PILLAR, mirror=mirror, ammo=2, rule=False)
    assert old.act()[1] == CAST  # as in live139
    game = Game(behind, [FAR], grid=PILLAR, mirror=mirror, ammo=2)
    assert game.act()[1] != CAST
    assert game.play(40, lambda game, move, button: button == CAST) is not None
    assert PILLAR.attack_clear(game.at, FAR)


@MIRRORS
def test_a_clear_line_is_used_at_once(mirror):
    assert Game((1550, 150), [FAR], mirror=mirror, ammo=1).act() == (0, CAST)


@MIRRORS
def test_out_of_range_he_walks_to_where_a_throw_gets_there(mirror):
    old, game = (Game((2900, 100), [FAR], mirror=mirror, ammo=2, rule=rule) for rule in (False, True))
    assert old.play(100, lambda game, move, button: button == CAST) is None
    assert game.play(100, lambda game, move, button: button == CAST) is not None
    assert math.dist(game.at, FAR) <= 550


@MIRRORS
def test_with_no_stone_he_leaves_the_beams_reach_and_stays(mirror):
    game = Game((1550, 60), [FAR], mirror=mirror)
    game.play(60)
    assert math.dist(game.at, FAR) > REACH + HALF
    here = game.at
    game.play(5)
    assert game.at == here and game.act() == (0, IDLE)


def test_or_he_goes_behind_a_wall_that_stops_them():
    # Tall and near: the shadow is wider than he is, and much nearer than the ends of the floor.
    grid = room_of(box(1100, 200, 1300, 600))
    game = Game((1550, 60), [FAR], grid=grid)
    game.play(60)
    assert math.dist(game.at, FAR) < REACH
    assert all(grid.beam_stopped(FAR, (game.at[0], game.at[1] + side)) for side in (-20, 0, 20))


def same(at, crystals, change=lambda game: None, decisions=15, **more):
    games = [Game(at, crystals, rule=rule, **more) for rule in (True, False)]
    for game in games:
        change(game)
    for _ in range(decisions):
        acts = []
        for game in games:
            game.play(1, lambda game, *act: acts.append(act))
        assert acts[0] == acts[1] and games[0].at == games[1].at


@pytest.mark.parametrize("ammo", [0, 2])
def test_nothing_changes_where_the_sword_reaches_every_crystal(ammo):
    more = dict(ammo=ammo, stones=[(1000, 300)])
    same((1900, 300), [NEAR], **more)
    same((1900, 300), [NEAR, (2500, 300)], **more)
    same((1900, 300), [(2500, 300), (2450, 600), NEAR], **more)


def test_nothing_changes_with_anything_else_in_the_fight():
    same((1900, 300), [FAR, (2400, 300)], lambda game: game.names.update({2: "SwarmerElite"}), ammo=2)


def target(game):
    return game.policy._far_crystals.chosen


@MIRRORS
def test_past_a_near_crystal_out_of_reach_to_a_farther_one_he_can_swing_at(mirror):
    floor = 2500, 400
    old = Game((1550, 100), [FAR, floor], mirror=mirror, rule=False)
    assert old.play(60, lambda game, *_: math.dist(game.at, floor) <= 240) is None
    game = Game((1550, 100), [FAR, floor], mirror=mirror)
    assert game.play(60, lambda game, *_: math.dist(game.at, floor) <= 240) is not None
    assert target(game) == 2


@MIRRORS
def test_he_finds_the_place_to_swing_from_that_the_approach_does_not_look_for(mirror):
    """212 units from the nearest cell: the approach asks for 190."""
    edge = 2500.0, -150.0
    game = Game((1550, 100), [FAR, edge], mirror=mirror)
    assert game.play(60, lambda game, *_: math.dist(game.at, edge) <= 240) is not None
    assert target(game) == 2


def test_he_does_not_waver_between_two_he_can_reach():
    game = Game((1900, 100), [FAR, (1100, 400), (2700, 420)])
    game.act()
    first = target(game)
    for step in range(12):  # pushed to and fro across the middle
        game.at = 1900 + 40 * (-1) ** step, 100
        game.act()
        assert target(game) == first in (2, 3)
    game.at = game.crystals[4 - first][0], 150  # beside the other one he turns to it
    game.act()
    assert target(game) == 5 - first


def test_the_one_he_can_reach_stays_his_goal_out_of_the_picture():
    games = [Game((1700, 300), [FAR, (2500, 300)]) for _ in range(2)]
    for game in games:
        game.act()
        game.at = 1300.0, 300.0  # 1,200 away: the picture ends at 960
    games[1].crystals[1] = 2900.0, 700.0
    for _ in range(4):
        acts = [game.act() for game in games]
        assert acts[0] == acts[1] and target(games[0]) == target(games[1]) == 2


def test_he_stays_under_cover_while_the_crystal_is_out_of_the_picture():
    """And whether it still lives he learns only by going back."""
    games = [Game((1550, 60), [FAR]) for _ in range(2)]
    covered = []
    for k in range(480):
        if k == 40:  # 4 s: he is there, and one of the two dies unseen
            assert all(math.dist(game.at, FAR) > REACH + HALF for game in games)
            assert all(row["lastSeen"] for row in games[0].policy.known_enemies)
            games[1].crystals.clear()
        for game in games:
            game.play(1)
        if k < 440:
            assert games[0].at == games[1].at
            covered.append(math.dist(games[0].at, FAR) > REACH + HALF)
    assert all(covered[40:])
    assert all(math.dist(game.at, FAR) < REACH for game in games)  # after `WAIT` he goes to look


@MIRRORS
def test_the_way_to_a_stone_leads_round_the_poison_he_knows_of(mirror):
    (x, y), size, scale, stone = (1050, 400), 330, 0.65, (650, 400)
    game = Game((1550, 60), [FAR], mirror=mirror, stones=[stone])
    game.policy._puddles.zones = lambda *args: [(planner.transform((x, y), mirror), size, scale)]
    for _ in range(80):
        game.play(1)
        assert math.hypot(game.at[0] - x, (game.at[1] - y) / scale) >= size
        if math.dist(game.at, stone) <= PICKUP_REACH:
            return
    assert False, game.at


def test_he_does_not_hide_in_poison():
    pool = 60.0, 700.0, 300.0, 0.65
    what, places = way(known((60, 700)), 0.0, (60, 700), zones=[pool])
    assert what == "hide" and places and planner.zone_gap(pool, places[-1], places[-1]) > pool[2]


def test_a_beam_on_him_comes_before_the_throw():
    game = Game((1550, 150), [FAR], ammo=1)
    game.more[1] = {"firedAgo": 0.7}
    fired = game.act()
    assert game.policy._fans.fans and fired != (0, CAST)


def test_his_walk_there_is_no_dodge():
    policy = HeuristicPolicy()
    policy.reflex_movement, policy._far_move = True, 4
    assert policy._plain_approach(4) and not policy._plain_approach(5)


@pytest.mark.parametrize("ammo", [0, 1])
def test_a_crystal_out_of_the_picture_is_where_he_last_saw_it(ammo):
    """Where it really is by now makes no difference, and nothing outside `obs` is read."""
    games = [Game((1550, 60), [FAR], ammo=ammo) for _ in range(2)]
    for game in games:
        game.act()
        game.at = 150.0, 700.0
    games[1].crystals[0] = 1900.0, -260.0
    for _ in range(12):
        acts = []
        for game in games:
            obs = game.obs()
            obs["info"] = {"crystal": game.crystals[0]}
            acts.append(game.act(obs))
        assert acts[0] == acts[1]
        assert games[0].policy._far_crystals._goal == games[1].policy._far_crystals._goal is not None


def way(crystals, now, start, ammo=0, stones=(), cast=(280, 550), zones=()):
    return crystals.way(now, start, [FAR], ammo, list(stones), cast, zones)


def known(at=(1550, 60)):
    crystals = FarCrystals()
    assert crystals.out_of_reach(1, ROOM, at, [({"name": "HeavyRangedForkedElite"}, FAR)])
    return crystals


def test_no_way_for_a_stone_that_is_gone_before_he_is_there():
    assert way(known(), 0.0, (1550, 60), stones=[((650, 350), 20.0)])[0] == "fetch"
    assert way(known(), 0.0, (1550, 60), stones=[((650, 350), 2.0)])[0] == "hide"


def test_the_way_keeps_out_of_a_trap():
    trap = 1100.0, 100.0, 110.0
    what, places = way(known(), 0.0, (1550, 60), stones=[((650, 60), 20.0)], zones=[trap])
    assert what == "fetch" and all(math.dist(place, trap[:2]) > trap[2] for place in places)


def test_no_nearer_to_a_stone_for_too_long_he_goes_under_cover_and_then_leaves_it_to_the_ordinary_approach():
    crystals = known()
    found = [way(crystals, k / 10, (1550, 60), stones=[((650, 350), 20.0)]) for k in range(40)]
    assert [found[k] and found[k][0] for k in (0, 10, 20, 30, 39)] == ["fetch", "fetch", "hide", "hide", None]
    assert way(crystals, 3.9 + far_crystals.REST, (1550, 60), stones=[((650, 350), 20.0)])[0] == "fetch"


def test_under_cover_he_tries_again_for_a_stone_he_got_no_nearer_to():
    crystals = known()
    for k in range(20):
        way(crystals, k / 10, (1550, 60), stones=[((650, 350), 20.0)])
    assert way(crystals, 5.0, (60, 700), stones=[((650, 350), 20.0)]) == ("hide", [])
    assert way(crystals, 1.9 + far_crystals.REST, (60, 700), stones=[((650, 350), 20.0)])[0] == "fetch"


def test_a_dodge_costs_no_patience():
    crystals = known()
    for now in (0.0, 0.1, 2.5, 2.6, 5.0, 5.1):
        assert way(crystals, now, (1550, 60), stones=[((650, 350), 20.0)])


def test_he_does_not_hide_for_ever():
    crystals = known((60, 700))
    waits = [bool(way(crystals, now / 2, (60, 700))) for now in range(110)]
    assert waits[0] and waits[85] and not waits[95]


def test_leaning_on_an_edge_beside_a_scrap_of_floor_he_is_still_on_the_floor():
    grid = room_of(box(1000, 600, 1040, 800), box(1160, 600, 1200, 800), box(1000, 590, 1200, 610))
    crystals = FarCrystals()
    assert crystals.out_of_reach(1, grid, (1100, 580), [({"name": "HeavyRangedForked"}, FAR)])
    assert len(crystals._floor) > far_crystals.SCRAP


def test_he_does_not_hide_in_the_middle_of_poison():
    crystals = known((250.0, 620.0))
    cell = crystals._cell((250.0, 620.0))
    centre = planner.centre(cell)
    assert crystals._shelter(cell, [(1550.0, -260.0)])
    what, steps = way(crystals, 0.0, centre, zones=[(*centre, 250.0, 0.65)])
    assert what == "hide" and steps
    assert crystals._cell(steps[-1]) not in crystals._inside((*centre, 250.0, 0.65))


def test_a_stone_gone_before_he_gets_there_is_given_up():
    start, stone = (1550, 60), (650, 350)
    crystals = known(start)
    assert way(crystals, 0.0, start, stones=[(stone, 20.0)])[0] == "fetch"
    assert way(crystals, 18.0, start, stones=[(stone, 2.0)])[0] == "hide"


def brimstone(at, crystals, *, others=(), rule=True, **more):
    game = Game(at, [*crystals, *others], **more)
    game.names = {k: "HeavyRanged" if k <= len(crystals) else "LightRanged" for k in range(1, len(game.crystals) + 1)}
    if not rule:
        game.policy._past_the_floor = lambda obs, hud, position, targets, enemies, target, *_: (target, None)
    see = game.obs
    game.obs = lambda: {**see(), "room": {**see()["room"], "name": "A_Combat03", "depth": 2}}
    return game


@MIRRORS
@pytest.mark.parametrize("others", [(), [(3000, 700)]])
def test_he_walks_to_where_a_throw_gets_to_a_brimstone_off_his_floor(mirror, others):
    """As in live148, where it hung over the river behind a rail and he had three stones (handoff 404)."""
    behind = 1550, 215
    game = brimstone(behind, [FAR], grid=PILLAR, mirror=mirror, ammo=3, others=others)
    assert game.play(40, lambda game, move, button: button == CAST) is not None
    assert PILLAR.attack_clear(game.at, FAR)


@MIRRORS
def test_without_a_stone_he_goes_for_another_enemy_instead(mirror):
    old, game = (brimstone((1550, 60), [FAR], others=[(2350, 400)], mirror=mirror, rule=rule) for rule in (False, True))
    near = lambda game, *_: math.dist(game.at, (2350, 400)) < 300
    assert old.play(40, near) is None and game.play(40, near) is not None


def test_nor_for_one_he_does_not_see():
    """The Witch is out of the picture: he does not know of her, and gets out of the beam."""
    game = brimstone((1550, 60), [FAR], others=[(2900, 400)])
    game.play(40)
    assert math.dist(game.at, FAR) > 950


def test_the_last_brimstone_off_his_floor_and_no_stone_he_fetches_one():
    game = brimstone((1550, 60), [FAR], stones=[(650, 350)])
    assert game.play(60, lambda game, *_: math.dist(game.at, (650, 350)) <= PICKUP_REACH) is not None


@pytest.mark.parametrize("ammo", [0, 2])
@pytest.mark.parametrize("place", [(1550, 400), (1550, -60)])
def test_nothing_changes_for_a_brimstone_he_can_swing_at(ammo, place):
    old, game = (brimstone((2300, 400), [place], others=[(3000, 700)], ammo=ammo, rule=rule) for rule in (False, True))
    for _ in range(15):
        acts = []
        for one in (old, game):
            one.play(1, lambda game, *act: acts.append(act))
        assert acts[0] == acts[1]


def test_nothing_changes_without_a_map_that_fits(monkeypatch):
    monkeypatch.setattr(CombatApproach, "terrain_view", lambda self, obs: (("room", 1), ROOM, (False, None)))
    game = brimstone((1550, 60), [FAR], ammo=2)
    target = (326, 0, -320, {"name": "HeavyRanged", "id": 1, "x": FAR[0], "y": FAR[1]})
    assert game.policy._past_the_floor(game.obs(), {"castAmmo": 2}, (1550, 60), [target], [target], target, 0, []) == (target, None)


def test_a_map_with_a_hole_is_flooded_once_a_visit(monkeypatch):
    """That of RoomOpening has one: 0.1 s at every look."""
    floods = []
    monkeypatch.setattr(far_crystals.styx, "reachable_cells",
                        lambda *_: floods.append(1) or range(far_crystals.styx.MAX_FLOOD_CELLS))
    rule = FarCrystals()
    assert not any(rule.off_floor("visit", ROOM, (1550, 60), 1, FAR) for _ in range(5))
    assert len(floods) == 1
    rule.off_floor("another", ROOM, (1550, 60), 1, FAR)
    assert len(floods) == 2


@pytest.mark.parametrize("ammo", [0, 2])
@pytest.mark.parametrize("deep", [-150, -190])
def test_he_goes_on_swinging_at_a_brimstone_his_sword_still_reaches_from_the_edge(ammo, deep):
    """Its place is 190 to 240 from his floor, beyond what the ordinary approach asks for (review)."""
    def swings(rule):
        game, count = brimstone((1550, 30), [(1550, deep)], ammo=ammo, rule=rule), []
        game.play(40, lambda game, move, button: button == ATTACK and count.append(1))
        return len(count)
    assert swings(True) >= swings(False) > 0


def test_from_afar_he_walks_to_where_he_can_just_swing_at_it():
    game = brimstone((2300, 400), [(1550, -170)])
    assert game.play(60, lambda game, move, button: button == ATTACK) is not None


def test_one_that_drifts_to_and_fro_does_not_turn_him_round():
    game, swings = brimstone((1550, 40), [(1550, -140)], others=[(2350, 400)]), []
    for tick in range(200):
        game.crystals[0] = 1550, -140 + 40 * math.sin(tick / 8)
        game.play(1, lambda game, move, button: button == ATTACK and swings.append(game.at))
    assert len(swings) > 25 and all(math.dist(at, (1550, -140)) < 300 for at in swings)


def test_an_enemy_beside_him_costs_the_walk_no_patience():
    """While he fights it no way is asked for: one not taken would pass for being stuck (review)."""
    game = brimstone((2400, 400), [FAR], others=[(2450, 480)], ammo=3)
    game.more[2] = {"firedAgo": 0.1}
    game.play(30)
    assert game.policy._far_crystals._rest == -math.inf
    game.crystals.pop()
    assert game.play(25, lambda game, move, button: button == CAST) is not None
