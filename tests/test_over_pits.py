"""Over a pit by dash to the mini-boss Soul Catcher, where the way round is long (handoff 322)."""
import math

import pytest

from agent.env.actions import DASH
from agent.env.navigation import combat_direction
from agent.macro import planner
from agent.policy import HeuristicPolicy

WIDE, HIGH = 3000.0, 1200.0


def box(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def room_of(pit=100.0, wall=False, hole=None):
    """One floor with a pit from the left wall nearly to the right one: round it at x = 2,700 to 3,000."""
    walls = [box(-300, -300, WIDE + 300, 0), box(-300, HIGH, WIDE + 300, HIGH + 300),
             box(-300, -300, 0, HIGH + 300), box(WIDE, -300, WIDE + 300, HIGH + 300)]
    if wall:  # something stands in the pit
        walls.append(box(0, 550, 2700, 570))
    return planner.RoomGrid({
        "room": "C_MiniBoss02", "exits": {}, "anchors": {}, "landmarks": {},
        "blocking_polygons": [{"id": k, "kind": "wall", "vertices": wall} for k, wall in enumerate(walls)],
        "gap_polygons": [{"id": 9 + k, "kind": "pit", "vertices": pit} for k, pit in enumerate(
            [box(0, 500, 2700, 500 + pit)] + ([hole] if hole else []))]})


ROOM = room_of()
HERE, THERE = (600.0, 900.0), (700.0, 250.0)
EDGE = (700.0, 680.0)  # one dash up from here and he is over


def ready_ways(grid, start=HERE):
    ways = planner.PitWays(grid)
    assert ways.build(start, 100_000)
    return ways


class Room:
    """The policy in the room with the mini-boss beyond the pit; `look` gives one decision and moves him."""

    def __init__(self, grid=ROOM, *, name="FlurrySpawnerElite", mirror=None, here=HERE, there=THERE):
        self.policy = HeuristicPolicy(infer_stalls=False)
        self.policy._combat_approach.terrain_view = lambda obs: (("C_MiniBoss02", 30), grid, (True, mirror))
        self.grid, self.name, self.mirror, self.here, self.there = grid, name, mirror, here, there
        self.others, self.traits, self.view, self.frames = [], [], True, 2

    def built(self):
        """As when the Catcher appears: the ways have been reckoned meanwhile."""
        planner.pit_ways(self.grid).build(self.here, 100_000)
        return self

    def decide(self, enemies=True):
        view, there = (planner.transform(place, self.mirror) for place in (self.here, self.there))
        rows = [{"id": 1, "name": self.name, "x": there[0], "y": there[1], "angle": 0, "hpFrac": 1, "los": True}]
        obs = {"room": {"name": "C_MiniBoss02", "depth": 30, "combat": True}, "hud": {}, "elapsed_frames": self.frames,
               "hero": {"x": view[0], "y": view[1], "angle": 0, "hp": 200, "castAmmo": 0},
               "enemies": (rows + self.others) if enemies else []}
        if self.traits is not None:
            obs["hero"]["traits"] = [{"name": name} for name in self.traits]
        if self.view is True:
            obs["view"] = {"x": view[0], "y": view[1], "halfWidth": 1246, "halfHeight": 701}
        elif self.view:
            obs["view"] = self.view
        return tuple(map(int, self.policy.act(obs)))[:2]

    def look(self, lands=True):
        move, button = self.decide()
        dx, dy = combat_direction(move - 1) if move else (0.0, 0.0)
        far = 268 if button == DASH else 27 * self.frames
        end = (self.here[0] + (-dx if self.mirror is not None else dx) * far, self.here[1] + dy * far)
        if (button == DASH and lands and planner.cell_at(*end) not in self.grid.cells
                or self.grid.terrain_step_clear(self.here, end)):
            self.here = end
        return move, button


def play(name, grid=ROOM, *, mirror=None, lands=True, decisions=40):
    """His places, and the decisions at which he dashed."""
    room, places, dashes = Room(grid, name=name, mirror=mirror).built(), [HERE], []
    for tick in range(decisions):
        if room.look(lands)[1] == DASH:
            dashes.append(tick)
        places.append(room.here)
    return places, dashes


@pytest.mark.parametrize("mirror", [None, 3400.0])
def test_he_dashes_over_the_pit_to_the_mini_boss(mirror):
    places, dashes = play("FlurrySpawnerElite", mirror=mirror)
    assert len(dashes) == 1
    assert next(tick for tick, place in enumerate(places) if math.dist(place, THERE) <= 240) <= 12


def test_an_ordinary_catcher_is_approached_as_before():
    assert not play("FlurrySpawner")[1]


def test_a_dash_that_comes_to_nothing_is_not_repeated_at_once():
    _, dashes = play("FlurrySpawnerElite", lands=False, decisions=60)
    assert len(dashes) == 2  # once more, as the game sometimes takes no dash; then he goes round


def test_the_way_over_is_taken_only_where_it_saves_enough():
    ways = ready_ways(ROOM)
    foot, over = (ways.seconds(ways.field(THERE, 220.0, hops), HERE) for hops in (False, True))
    assert foot > 6 and over < 1.5
    assert ways.step(HERE, THERE, 220.0, least=0.8) is not None
    assert ways.step(HERE, THERE, 220.0, least=foot) is None
    assert ways.step((600.0, 300.0), THERE, 220.0, least=0.8) is None  # on its side already
    assert ways.step((2800.0, 700.0), (2800.0, 200.0), 220.0, least=0.8) is None  # the way round is short


@pytest.mark.parametrize("grid", [room_of(pit=300.0), room_of(wall=True)])
def test_no_dash_into_a_wide_pit_or_a_wall(grid):
    ways = ready_ways(grid)
    assert all(ways.landing((x, y), sector) is None
               for x in (400.0, 650.0) for y in (850.0, 900.0) for sector in range(8))
    assert ways.step(HERE, THERE, 220.0, least=0.8) is None


def test_he_waits_for_the_dash_and_keeps_off_hazards():
    ways, edge = ready_ways(ROOM), EDGE
    sector, dash, _ = ways.step(edge, THERE, 220.0, least=0.8)
    assert dash
    assert ways.step(edge, THERE, 220.0, wait=0.1, least=0.8)[:2] == (None, False)
    for place in ways.landing(edge, sector):  # wherever it may end
        assert ways.step(edge, THERE, 220.0, [(*place, 30.0)], least=0.8)[:2] != (sector, True)


def test_a_goal_off_the_floor_does_not_spoil_the_later_ones():
    ways = ready_ways(ROOM)
    assert ways.step(HERE, (-900.0, -900.0), 220.0, least=0.8) is None
    assert ways.step(HERE, THERE, 220.0, least=0.8) is not None


def test_floor_all_along_where_a_dash_may_end():
    """Point 1 of the review: a hole anywhere from 250 to 365 units off, not only at a few samples."""
    assert ready_ways(ROOM).landing(EDGE, 2)
    for y in (430, 380, 320):
        assert planner.PitWays(room_of(hole=box(650, y - 3, 750, y + 3))).landing(EDGE, 2) is None


def test_the_edge_of_the_blocked_cells_is_no_pit():
    beside = (2720.0, 680.0)  # past the pit's end, within his width of it
    assert ROOM.cells.intersection(planner.crossed_cells(beside, (2720.0, 430.0)))
    assert planner.PitWays(ROOM).landing(beside, 2) is None


@pytest.mark.parametrize("traits", [["ChaosCurseDashRangeTrait"], ["HermesPlannedRushTrait"], None])
def test_no_dash_over_a_pit_where_its_length_is_not_known(traits):
    room = Room(here=EDGE).built()
    room.traits = traits
    assert all(room.look()[1] != DASH for _ in range(10))


def test_only_towards_a_catcher_he_sees_or_has_seen():
    """Point 2: hard rule 5."""
    unseen = Room(here=EDGE, there=(700.0, 200.0)).built()
    unseen.view = None
    assert unseen.decide()[1] != DASH
    beside = Room(here=EDGE, there=(700.0, 200.0)).built()
    beside.view = {"x": 700.0, "y": 1000.0, "halfWidth": 1246, "halfHeight": 400}  # it ends at 600
    assert beside.decide()[1] != DASH
    assert Room(here=EDGE, there=(700.0, 200.0)).built().decide()[1] == DASH


def shade(pose=None, name="ShadeShieldUnitElite", place=(700.0, 270.0)):
    row = {"id": 7, "name": name, "x": place[0], "y": place[1], "angle": 270, "hpFrac": 1, "los": True}
    return {**row, "windup": {"kind": "pose", "name": pose, "ago": 0.1}} if pose else row


def test_no_dash_into_a_blow_that_is_being_drawn(monkeypatch):
    """Point 3: he lands without a dash."""
    # Without the reflexes, so that it is this rule that is asked.
    def asked(row):
        room, seen = Room(here=EDGE).built(), []
        room.others = [row]
        over = HeuristicPolicy._over_pits
        monkeypatch.setattr(HeuristicPolicy, "_over_pits", lambda self, *a: seen.append(over(self, *a)) or seen[-1])
        room.decide()
        if not seen:  # a reflex came first: ask it as the approach would
            policy = room.policy
            rows = [(math.dist(EDGE, (enemy["x"], enemy["y"])), 0, 0, enemy) for enemy in (
                {"id": 1, "name": "FlurrySpawnerElite", "x": THERE[0], "y": THERE[1]}, row)]
            seen.append(over(policy, {"room": {"name": "C_MiniBoss02", "depth": 30}, "hero": {"traits": []}},
                             EDGE, rows[0], rows))
        monkeypatch.undo()
        return seen[-1]

    assert asked(shade())[1] == DASH
    for pose in ("ShadeShield_AttackCharge", "ShadeShield_PreSlam", "ShadeBowStart"):
        assert (asked(shade(pose)) or (0, 0))[1] != DASH


def test_no_dash_into_butterflies():
    room = Room(here=EDGE).built()
    room.policy._over_swarm = lambda position, move: True
    assert room.decide()[1] != DASH
    policy = Room(here=EDGE).policy
    assert not policy._over_swarm(EDGE, 3)
    policy._butterflies.near = lambda position: 3
    policy._butterflies.expected = lambda paths, since: [1.0 if abs(paths[0][-1][1] - 410) < 1 else 0.0]
    assert policy._over_swarm(EDGE, 3) and not policy._over_swarm(EDGE, 1)


def test_the_step_that_is_really_sent_must_be_clear():
    """Point 4: at 0.15 s a decision he walks 81 units, not 54."""
    ways, start = ready_ways(ROOM), (600.0, 695.0)
    for stride in (54.0, 81.0):
        for x in (500.0, 600.0, 650.0):
            for y in (695.0, 738.0, 800.0, 900.0):
                step = ways.step((x, y), THERE, 220.0, wait=0.8, least=0.8, stride=stride)
                if step and step[0] is not None and not step[1]:
                    dx, dy = combat_direction(step[0])
                    assert ROOM.terrain_step_clear((x, y), (x + dx * stride, y + dy * stride))
    assert ROOM.terrain_step_clear(start, (600.0, 641.0)) and not ROOM.terrain_step_clear(start, (600.0, 614.0))
    room = Room(here=start).built()
    room.frames, strides = 3, []
    step = planner.PitWays.step
    ways = planner.pit_ways(ROOM)
    ways.step = lambda *a, **k: strides.append(k["stride"]) or step(ways, *a, **k)
    try:
        for _ in range(12):
            room.here = start
            room.decide()
    finally:
        del ways.step
    assert strides[-1] == pytest.approx(81.0)


def test_the_wait_for_the_dash_counts_against_the_saving():
    ways = ready_ways(ROOM)
    saved = ways.seconds(ways.field(THERE, 220.0, False), EDGE) - ways.step(EDGE, THERE, 220.0, least=0.0)[2]
    assert ways.step(EDGE, THERE, 220.0, least=saved - 0.1) is not None
    assert ways.step(EDGE, THERE, 220.0, wait=0.5, least=saved - 0.1) is None


def after_a_dash(room, *, button=DASH, move=None, place=None, looks=5):
    sent = room.decide()
    assert sent[1] == DASH
    if button != DASH:
        room.policy.note_applied_button(button)
    if move is not None:
        room.policy.note_applied_movement(move)
    room.here = place or room.here
    for _ in range(looks):
        room.decide(enemies=False)  # nothing to dash at meanwhile
    return room.policy._over_pause > room.policy._game_now


def test_he_goes_round_only_after_a_dash_that_was_sent_and_failed():
    again = Room(here=EDGE).built()
    assert not after_a_dash(again, looks=10)  # not moved at all: the game took no dash
    assert after_a_dash(again)  # but only once
    assert after_a_dash(Room(here=EDGE).built(), place=(900.0, 680.0))  # moved, but on the same side
    assert not after_a_dash(Room(here=EDGE).built(), button=0)  # the navigator took it back
    assert not after_a_dash(Room(here=EDGE).built(), move=1)  # or sent it another way
    assert not after_a_dash(Room(here=EDGE).built(), place=(700.0, 412.0))  # across


def test_a_return_after_a_crossing_that_worked_is_free():
    room = Room(here=EDGE).built()
    assert not after_a_dash(room, place=(700.0, 412.0), looks=12)
    room.here = EDGE  # thrown back
    assert any(room.decide()[1] == DASH for _ in range(10))


def test_steps_that_get_him_nowhere_are_given_up():
    room = Room(here=(600.0, 800.0)).built()
    asked = []
    step = room.policy._over_stuck
    room.policy._over_stuck = lambda *a: asked.append(step(*a)) or asked[-1]
    for _ in range(20):  # he does not move
        room.decide()
    assert True in asked and room.policy._over_pause > room.policy._game_now


def test_the_ways_are_reckoned_a_few_places_at_a_time_before_the_fight():
    """Point 5."""
    planner.pit_ways.cache_clear()
    room, landed = Room(here=EDGE), []
    ways = planner.pit_ways(ROOM)
    landing = ways.landing
    ways.landing = lambda *a: landed.append(1) or landing(*a)
    counts = []
    while not ways.ready:
        before = len(landed)
        room.decide(enemies=False)
        counts.append(len(landed) - before)
        assert len(counts) < 60
    assert len(counts) > 3 and max(counts) <= 8 * 90
    del ways.landing
    assert room.decide()[1] == DASH
    planner.pit_ways.cache_clear()
    assert Room(here=EDGE).decide()[1] != DASH  # not ready: the ordinary approach
    planner.pit_ways.cache_clear()


def asked_as(monkeypatch, room, row):
    """What the way over says with `row` about, the reflexes aside."""
    room.others, seen = [row] if row else [], []
    over = HeuristicPolicy._over_pits
    monkeypatch.setattr(HeuristicPolicy, "_over_pits", lambda self, *a: seen.append(over(self, *a)) or seen[-1])
    room.decide()
    monkeypatch.undo()
    return (seen[-1] or (0, 0))[1] if seen else None


@pytest.mark.parametrize("mirror", [None, 3400.0])
def test_an_enemy_whose_pose_cannot_be_read_counts_as_posing(monkeypatch, mirror):
    """Its place is in the picture, 480 units up; the box for poses ends at 450."""
    def at(*place):
        x, y = planner.transform(place, mirror)
        return shade(place=(x, y))

    assert asked_as(monkeypatch, Room(here=EDGE, mirror=mirror).built(), at(700.0, 200.0)) != DASH
    assert asked_as(monkeypatch, Room(here=EDGE, mirror=mirror).built(), at(1300.0, 200.0)) == DASH  # far to the side
    assert asked_as(monkeypatch, Room(here=EDGE, mirror=mirror).built(), at(700.0, 260.0)) == DASH  # read: no pose


@pytest.mark.parametrize("mirror", [None, 3400.0])
def test_no_dash_between_a_swords_two_swings(monkeypatch, mirror):
    x, y = planner.transform((760.0, 300.0), mirror)
    row = shade(name="ShadeSwordUnit", place=(x, y))
    room = Room(here=EDGE, mirror=mirror).built()
    room.decide(enemies=False)
    assert asked_as(monkeypatch, room, row) == DASH
    room = Room(here=EDGE, mirror=mirror).built()
    room.decide(enemies=False)
    room.policy._blades = {7: object()}
    assert over_with(room, row) != DASH


def over_with(room, *rows):
    """The rule itself, for what a whole decision would take away again."""
    here, there = (planner.transform(place, room.mirror) for place in (room.here, room.there))
    room.policy._cue_view.lost_sight = lambda ident: False
    room.policy._cue_view.drawn = lambda place: place != (0.0, 0.0)
    rows = [(math.dist(here, (enemy["x"], enemy["y"])), 0, 0, enemy) for enemy in (
        {"id": 1, "name": "FlurrySpawnerElite", "x": there[0], "y": there[1]}, *rows)]
    room.policy._previous_button = 0
    step = room.policy._over_pits({"room": {"name": "C_MiniBoss02", "depth": 30}, "hero": {"traits": []}}, here, rows[0], rows)
    return (step or (0, 0))[1]


def ready_room(**options):
    room = Room(here=EDGE, **options).built()
    room.decide(enemies=False)
    assert over_with(room) == DASH
    return room


def test_no_dash_into_a_drawn_shot():
    room = ready_room()
    room.policy._enters_shot = lambda position, move, button=0: button == DASH
    assert over_with(room) != DASH


def test_a_remembered_catcher_will_do():
    room = ready_room()
    room.policy._cue_view.drawn = lambda place: False
    here, there = room.here, room.there
    for row, goes in (({}, False), ({"lastSeen": True}, True)):
        enemy = {"id": 1, "name": "FlurrySpawnerElite", "x": there[0], "y": there[1], **row}
        rows = [(math.dist(here, there), 0, 0, enemy)]
        step = room.policy._over_pits({"room": {"name": "C_MiniBoss02", "depth": 30}, "hero": {"traits": []}}, here, rows[0], rows)
        assert ((step or (0, 0))[1] == DASH) is goes


def test_no_dash_in_ares_surge():
    room = ready_room()
    room.policy._call = type("Call", (), {"trait": "AresShoutTrait"})()
    assert over_with(room) != DASH


def test_only_in_the_one_room():
    policy = Room(here=EDGE).built().policy
    for name, there in (("C_MiniBoss02", True), ("C_Combat05", False)):
        policy._watch_over_pits({"room": {"name": name, "depth": 30}}, EDGE)
        assert (policy._over_ways is not None) is there


def test_no_dash_past_a_wall_within_his_width():
    beside = room_of()
    ways = planner.PitWays(planner.RoomGrid({
        **beside.geometry, "blocking_polygons": [*beside.geometry["blocking_polygons"],
                                                 {"id": 50, "kind": "wall", "vertices": box(705, 520, 760, 560)}]}))
    assert planner.PitWays(beside).landing(EDGE, 2) and ways.landing(EDGE, 2) is None
