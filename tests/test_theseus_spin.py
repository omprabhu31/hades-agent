"""Theseus' spin: a wind-up, a lunge at the hero and two blows (handoff 229)."""
import math

import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy, heuristic, theseus_spin
from agent.policy.god_marks import GodMarks

# As measured in live086 and live101, apart from the policy's own numbers.
LAUNCH, BLOWS, LUNGE, SPEED = 0.6, (0.2, 0.4), 390.0, 1350.0


def act(policy, *enemies, at=(0.0, 0.0), room="C_Boss01", view=0, frames=2):
    return tuple(map(int, policy.act({
        "room": {"name": room, "depth": 36, "combat": True}, "hud": {}, "enemies": list(enemies),
        "hero": {"x": at[0], "y": at[1], "angle": 0, "hp": 100}, "elapsed_frames": frames,
        "view": {"x": view, "y": 0, "halfWidth": 1066, "halfHeight": 600}})))


def lunged(clock, lunge=LUNGE):
    return min(lunge, SPEED * max(0.0, clock - LAUNCH - 0.01))


def theseus(clock, start, axis, lunge=LUNGE):
    """Theseus `clock` seconds after the wind-up began, on his way along `axis`."""
    went = lunged(clock, lunge)
    row = {"id": 6, "name": "Theseus", "boss": True, "hpFrac": 1.0, "los": True, "angle": math.degrees(axis) % 360,
           "x": start[0] + went * math.cos(axis), "y": start[1] - went * math.sin(axis)}
    if clock < LAUNCH:
        return row | {"windup": {"name": "TheseusSpinPreview", "ago": clock}}
    return row | {"firedAgo": round(clock - LAUNCH, 2)}


def spun(start, step=0.05, lunge=LUNGE, unseen=0.0, away=(9.0, 9.0), every=10, phase=0):
    """A whole spin against the policy: the blows that hit, and when he dashed."""
    policy, (x, y), axis, clock = HeuristicPolicy(infer_stalls=False), (0.0, 0.0), 0.0, 0.0
    hits, dashes, dash, action = [], [], None, (0, IDLE, 0)
    for tick in range(round(1.3 / 0.01)):
        clock = tick / 100
        if clock <= LAUNCH:
            axis = math.atan2(start[1] - y, x - start[0])
        if tick % every == phase:
            hidden = clock < unseen or away[0] <= clock < away[1]  # he stands beyond the edge of the picture
            action = act(policy, theseus(clock, start, axis, lunge), at=(x, y),
                         view=start[0] - 1300 if hidden else 0, frames=every // 5)
            if action[1] == DASH and dash is None:
                dash = clock + step, action[0]
                dashes.append(clock)
        for at in BLOWS:
            if abs(clock - LAUNCH - at) < 1e-6:
                went = lunged(clock, lunge)
                dx = x - start[0] - went * math.cos(axis)
                dy = y - start[1] + went * math.sin(axis)
                safe = dash is not None and 0 <= clock - dash[0] < 0.24
                if math.hypot(dx / 460, dy / 300) < 1 and not safe:
                    hits.append(at)
        dashing = dash is not None and 0 <= clock - dash[0] < 0.21
        move = dash[1] if dashing else action[0]
        if move:
            ux, uy = combat_direction(move - 1)
            speed = 14.0 if dashing else 5.4
            x, y = x + speed * ux, y + speed * uy
    return hits, dashes


@pytest.mark.parametrize("start", [(250.0, 0.0), (0.0, 200.0), (-180.0, -120.0), (80.0, 0.0), (0.0, -270.0)])
def test_neither_blow_hits(start):
    hits, dashes = spun(start)
    assert hits == [] and all(at > 0.5 for at in dashes)  # the dash is for the blows, not for the wind-up


@pytest.mark.parametrize("start", [(250.0, 0.0), (0.0, 200.0), (300.0, 100.0)])
def test_a_lunge_cut_short_is_followed(start):
    assert spun(start, lunge=170.0)[0] == []


def test_he_stops_on_his_way():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(6):
        act(policy, theseus(tick * 0.11, (0.0, 0.0), 0.0), at=(700.0, 0.0))
    for clock in (0.66, 0.77, 0.88):
        act(policy, theseus(clock, (0.0, 0.0), 0.0, lunge=90.0), at=(700.0, 0.0))
    zones, _ = policy._spin_zones((700.0, 0.0), [(610.0, 0, 0, theseus(0.88, (0.0, 0.0), 0.0, lunge=90.0))])
    assert policy._spin.stopped and zones[-1].origin == pytest.approx((90.0, 0.0))


def test_a_wind_up_first_seen_half_way_is_timed_by_its_launch():
    assert spun((300.0, 0.0), unseen=0.35)[0] == []
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, theseus(0.3, (300.0, 0.0), math.pi), view=-1000)
    for clock in (0.41, 0.52):
        act(policy, theseus(clock, (300.0, 0.0), math.pi))
    assert policy._spin.late
    act(policy, theseus(0.63, (300.0, 0.0), math.pi))
    assert policy._game_now - policy._spin.began == pytest.approx(0.63, abs=0.02)


@pytest.mark.parametrize("start", [(300.0, 0.0), (250.0, 100.0), (330.0, -60.0)])
def test_a_launch_out_of_the_picture_is_not_a_wind_up_broken_off(start):
    assert spun(start, unseen=0.25, away=(0.45, 0.65))[0] == []


def test_a_launch_in_the_tick_he_comes_into_view_counts():
    for clock in (0.6, 0.61):
        policy = HeuristicPolicy(infer_stalls=False)
        act(policy, theseus(0.45, (300.0, 0.0), math.pi), view=-1000)
        act(policy, theseus(0.5, (300.0, 0.0), math.pi))
        act(policy, theseus(clock, (300.0, 0.0), math.pi))
        assert policy._spin is not None and policy._spin.axis is not None


def test_his_drawn_facing_corrects_a_guessed_lunge():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(6):
        act(policy, theseus(tick * 0.11, (0.0, 0.0), 0.0), at=(500.0, 0.0))
    act(policy, theseus(0.66, (0.0, 0.0), math.pi / 2), at=(500.0, 0.0), view=2000)
    assert policy._spin.axis == pytest.approx(0.0)
    act(policy, theseus(0.77, (0.0, 0.0), math.pi / 2), at=(500.0, 0.0))
    assert policy._spin.axis == pytest.approx(math.pi / 2)


def test_a_lunge_held_up_goes_on():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(6):
        act(policy, theseus(tick * 0.11, (0.0, 0.0), 0.0), at=(700.0, 0.0))
    stopped = []
    for clock, x in ((0.66, 40.0), (0.77, 40.0), (0.88, 200.0)):
        act(policy, theseus(clock, (0.0, 0.0), 0.0) | {"x": x}, at=(700.0, 0.0))
        stopped.append(policy._spin.stopped)
    assert stopped == [False, True, False]


@pytest.mark.parametrize("phase", range(0, 20, 2))
def test_with_slow_decisions_the_first_blow_misses(phase):
    assert BLOWS[0] not in spun((250.0, 0.0), every=20, phase=phase)[0]


def test_with_slow_decisions_the_dash_comes_early_enough():
    policy, buttons = HeuristicPolicy(infer_stalls=False), []
    for clock in (0.0, 0.2, 0.4, 0.61):
        boss = theseus(clock, (300.0, 0.0), math.pi)
        obs = {"room": {"name": "C_Boss01", "depth": 36, "combat": True}, "hud": {}, "enemies": [boss],
               "hero": {"x": 0.0, "y": 0.0, "angle": 0, "hp": 100}, "elapsed_frames": 4}
        buttons.append(int(policy.act(obs)[1]))
    assert buttons[-1] == DASH and DASH not in buttons[:-1]


def test_a_picture_that_ends_a_frame_before_the_launch_is_not_a_wind_up_broken_off():
    """live117: drawn until 0.47 s, launched at 0.50 s, a decision at 0.49 s (handoff 269)."""
    policy = HeuristicPolicy(infer_stalls=False)
    here, start = (0.0, 0.0), (250.0, 0.0)
    for clock in (0.09, 0.19, 0.29, 0.39):
        act(policy, theseus(clock, start, math.pi), at=here)
    row = theseus(0.49, start, math.pi)
    del row["windup"]
    act(policy, row, at=here)
    launched = theseus(LAUNCH + 0.09, start, math.pi)  # at 0.59 s, so 0.09 s after his launch
    assert act(policy, launched, at=here)[1] == DASH


@pytest.mark.parametrize("times", [(0.1, 0.2, 0.3, 0.4, 0.49, 0.59, 0.69, 0.79), (0.14, 0.34, 0.49, 0.54, 0.6, 0.7)])
def test_a_wind_up_that_ran_its_time_without_a_launch_costs_no_dash(times):
    policy, start = HeuristicPolicy(infer_stalls=False), (250.0, 0.0)
    for clock in times:
        row = theseus(min(clock, 0.5), start, math.pi)
        if clock > 0.45:
            del row["windup"]
        assert act(policy, row)[1] != DASH
    assert policy._spin is None


def test_a_launch_two_looks_after_the_picture_ended_counts():
    policy, start = HeuristicPolicy(infer_stalls=False), (250.0, 0.0)
    for clock in (0.29, 0.34, 0.39, 0.44, 0.49, 0.54):
        row = theseus(clock, start, math.pi)
        if clock > 0.45:
            del row["windup"]
        act(policy, row, frames=1)
    actions = [act(policy, theseus(LAUNCH + since, start, math.pi), frames=1)[1] for since in (0.04, 0.09, 0.14)]
    assert DASH in actions


def test_a_wind_up_broken_off_is_forgotten():
    policy = HeuristicPolicy(infer_stalls=False)
    for clock in (0.0, 0.1, 0.2):
        act(policy, theseus(clock, (300.0, 0.0), math.pi))
    assert policy._spin is not None
    idle = theseus(0.2, (300.0, 0.0), math.pi)
    del idle["windup"]
    act(policy, idle)
    assert policy._spin is None


def test_a_hit_during_the_wind_up_does_not_spend_the_dash():
    policy = HeuristicPolicy(infer_stalls=False)
    buttons = []
    for tick, hp in enumerate((100, 80, 80, 60)):
        boss = theseus(tick / 10, (300.0, 0.0), math.pi)
        obs = {"room": {"name": "C_Boss01", "depth": 36, "combat": True}, "hud": {}, "enemies": [boss],
               "hero": {"x": 0.0, "y": 0.0, "angle": 0, "hp": hp}, "elapsed_frames": 2}
        buttons.append(int(policy.act(obs)[1]))
    assert DASH not in buttons


def test_his_row_does_not_turn_a_dash_when_he_is_out_of_the_picture():
    def run(there):
        policy, out = HeuristicPolicy(infer_stalls=False), []
        bull = {"id": 7, "name": "Minotaur", "boss": True, "x": -300.0, "y": 100.0, "angle": 0.0, "hpFrac": 0.8, "los": True}
        for tick in range(6):
            act(policy, theseus(tick * 0.11, (700.0, 0.0), math.pi), bull, at=(250.0, 0.0))
        for clock in (0.66, 0.77, 0.88):
            # Nearer than Asterius, but beyond the edge of the picture.
            rows = [theseus(clock, (700.0, 0.0), 1.0) | {"x": 450.0, "y": -100.0}] if there else []
            out.append(act(policy, *rows, bull, at=(250.0, 0.0), view=-700))
        assert DASH in [button for _, button, _ in out]
        return out
    assert run(True) == run(False)


def test_he_does_not_walk_back_before_the_second_blow():
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(6):
        act(policy, theseus(tick * 0.11, (0.0, 0.0), 0.0), at=(700.0, 0.0))
    # Out of the first blow's reach, and the wind-up is no longer drawn.
    for clock in (0.66, 0.77, 0.88):
        move, _, _ = act(policy, theseus(clock, (0.0, 0.0), 0.0), at=(900.0, 0.0))
        assert not move or combat_direction(move - 1)[0] >= 0


def test_it_is_over_after_the_second_blow():
    policy = HeuristicPolicy(infer_stalls=False)
    seen = []
    for tick in range(13):
        act(policy, theseus(tick / 10, (600.0, 0.0), math.pi), at=(0.0, 0.0))
        seen.append(policy._spin is not None)
    assert seen[9] and not seen[-1]


def test_out_of_the_picture_his_row_and_place_change_nothing():
    def run(there):
        policy, out = HeuristicPolicy(infer_stalls=False), []
        for tick in range(5):
            out.append(act(policy, theseus(tick / 10, (900.0, 0.0), math.pi), at=(500.0, 0.0)))
        for tick in range(6):
            rows = [theseus(0.6 + tick / 10, (900.0, 0.0), 1.0) | {"x": 1700.0}] if there else []
            out.append(act(policy, *rows, at=(500.0, 0.0), view=-400))
        return out
    assert run(True) == run(False)


class Floor:
    """An open floor, known, between a north and a south wall."""
    geometry = {"gap_polygons": []}

    def __init__(self, north=-9000.0, south=9000.0):
        self.north, self.south = north, south

    def terrain_step_clear(self, start, end, **options):
        return self.north < end[1] < self.south

    def _intersecting_polygons(self, start, end, *, kind=None):
        return [] if kind == "gap" or self.terrain_step_clear(start, end) else [object()]


def looking():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy)  # one ordinary decision, for all that it sets up
    return policy


def on_floor(monkeypatch, *walls):
    policy = looking()
    monkeypatch.setattr(policy._combat_approach, "terrain_view", lambda _: (None, Floor(*walls), (True, None)))
    return policy


def evaded(policy, clock, start, axis):
    """The policy's own answer to the spin at `clock`, the hero at (0, 0)."""
    him, here = theseus(clock, start, axis), (0.0, 0.0)
    policy._frame_room, policy._game_now = ("C_Boss01", 36), clock
    row = [(math.dist(start, here), him["x"], him["y"], him)]
    zones, due, _ = policy._stadium_threats({}, here, row)
    return policy._evade_ranged(zones, {"room": {"name": "C_Boss01", "depth": 36}}, here, 0.0, row, [], [], due,
                                reserve_dash=not due)


def launched(policy, start, axis, clock=0.70):
    for tick in range(6):
        evaded(policy, tick / 10, start, axis)
    return evaded(policy, clock, start, axis)[:2]


def test_of_two_ways_out_of_the_spin_the_dash_takes_the_one_without_a_mark(monkeypatch):
    start, axis = (0.0, 200.0), math.pi / 2

    def dash(*marks):
        policy, seen = on_floor(monkeypatch), GodMarks()
        seen.observe(0, 0.0, [{"kind": "TheseusPoseidonUpgradePassive", "x": x, "y": y, "age": 0.4} for x, y in marks])
        policy._marks = seen.around(0.0, (0.0, 0.0), 540.0, 300.0) if marks else None
        return launched(policy, start, axis)
    plain, button = dash()
    dx, dy = combat_direction(plain - 1)
    other = dash((350 * dx, 350 * dy))
    assert button == other[1] == DASH and other[0] not in (0, plain)


def test_the_dash_ends_outside_the_second_strike(monkeypatch):
    """To the south-east he would still be in reach of it."""
    him, side = (300.0, 60.0), math.atan2(60.0, -300.0)
    policy = on_floor(monkeypatch, -60.0, 9000.0)
    move, button = launched(policy, him, side)
    second = policy._stadium_threats({}, (0.0, 0.0), [(300.0, *him, theseus(0.70, him, side))])[0][-1]
    dx, dy = combat_direction(move - 1)
    way = theseus_spin.carried(second.left)
    assert button == DASH and theseus_spin.room((dx * way, dy * way), second.origin) >= 1


def test_a_wall_may_cut_the_dash_short_if_it_still_gets_out(monkeypatch):
    # To the south there is room for a dash, but not for the longest one. The north is shut.
    assert launched(on_floor(monkeypatch, -60.0, 360.0), (300.0, 0.0), math.pi) == (7, DASH)


@pytest.mark.parametrize("busy", ["_bull_due", "_rush_due"])
def test_another_attack_on_him_keeps_its_own_dash(monkeypatch, busy):
    policy = on_floor(monkeypatch, -60.0, 360.0)
    threats = policy._stadium_threats

    def with_another(*args):
        found = threats(*args)
        setattr(policy, busy, True)
        return found

    monkeypatch.setattr(policy, "_stadium_threats", with_another)
    assert launched(policy, (300.0, 0.0), math.pi) != (7, DASH)


def test_the_walk_in_the_wind_up_leaves_room_for_the_dash(monkeypatch):
    """Theseus stands north of him, the south wall is near: on to the wall there would be no way out."""
    policy = on_floor(monkeypatch, -9000.0, 150.0)
    clear = policy._combat_approach.terrain_view(None)[1].terrain_step_clear
    start = (0.0, -200.0)
    move, button, _ = evaded(policy, 0.1, start, -math.pi / 2)
    ways = {way: theseus_spin.after_walk((0.0, 0.0), start, way, 0.5, clear) for way in range(1, 9)}
    assert button == IDLE and ways[move] > ways[7] + 0.05 and ways[move] >= 1


def test_an_ordinary_walk_that_leaves_room_is_kept(monkeypatch):
    start = (300.0, 0.0)
    assert evaded(on_floor(monkeypatch), 0.1, start, math.pi)[0] == evaded(looking(), 0.1, start, math.pi)[0]


def test_a_wrath_goes_first(monkeypatch):
    policy = on_floor(monkeypatch, -60.0, 360.0)
    policy._wrath.until = 99.0
    monkeypatch.setattr(policy._wrath, "live", lambda now: True)
    assert launched(policy, (300.0, 0.0), math.pi) != (7, DASH)


def ready(monkeypatch, *walls):
    """At the launch, his dash due, with the north shut: the plain answer is a dash south."""
    policy = on_floor(monkeypatch, *walls or (-60.0, 360.0))
    for tick in range(6):
        evaded(policy, tick / 10, (300.0, 0.0), math.pi)
    return policy


def test_lightning_keeps_the_ordinary_dash(monkeypatch):
    policy = ready(monkeypatch)
    policy._lightning_drawn = True
    assert evaded(policy, 0.70, (300.0, 0.0), math.pi)[:2] != (7, DASH)


def test_no_dash_into_another_attack(monkeypatch):
    policy = ready(monkeypatch)
    threats = policy._stadium_threats

    def with_another(*args):
        zones, due, extra = threats(*args)
        return [*zones, heuristic._RangedZone((0.0, 270.0), 90.0)], due, extra

    monkeypatch.setattr(policy, "_stadium_threats", with_another)
    assert evaded(policy, 0.70, (300.0, 0.0), math.pi)[:2] != (7, DASH)


@pytest.mark.parametrize("bull", [None, (0.0, 0.0)])
def test_another_attack_on_him_keeps_its_own_walk(monkeypatch, bull):
    """As in the test of the wind-up's walk, but he stands in another attack too."""
    policy, start = on_floor(monkeypatch, -9000.0, 150.0), (0.0, -200.0)
    threats = policy._stadium_threats

    def with_another(*args):
        zones, due, extra = threats(*args)
        return [*zones, *([heuristic._RangedZone(bull, 60.0)] if bull else [])], due, extra

    monkeypatch.setattr(policy, "_stadium_threats", with_another)
    asked = []
    monkeypatch.setattr(theseus_spin, "after_walk", lambda *args, **options: asked.append(args) or 0.0)
    evaded(policy, 0.1, start, -math.pi / 2)
    assert (len(asked) > 1) == (bull is None)  # other walks than the ordinary one are looked at only without it


def test_where_the_lunge_would_stop_at_the_hero_counts_too():
    """Theseus comes from the north. If he flies past, the way back north is far
    from him; if he stops before the hero, it is not."""
    clear, start = Floor(south=60.0).terrain_step_clear, (0.0, -300.0)
    both = theseus_spin.after_walk((0.0, 0.0), start, 1, 0.1, clear)
    past = theseus_spin.BODY
    theseus_spin.BODY = -999.0  # he never stops at the hero
    try:
        assert theseus_spin.after_walk((0.0, 0.0), start, 1, 0.1, clear) > both
    finally:
        theseus_spin.BODY = past


def test_a_wall_ends_the_planned_lunge():
    ahead = 0.0, -1.0
    assert theseus_spin.lunge((0.0, 0.0), ahead, Floor().terrain_step_clear) == theseus_spin.LUNGE
    assert theseus_spin.lunge((0.0, 0.0), ahead, Floor(north=-200.0).terrain_step_clear) == pytest.approx(195.0)
    assert theseus_spin.lunge((0.0, 0.0), ahead, Floor(north=-10.0).terrain_step_clear) == 0.0


@pytest.mark.parametrize("bull, move, refused", [
    ((300.0, 0.0), 1, True),  # straight at him
    ((300.0, 0.0), 5, False),  # away
    ((100.0, 0.0), 5, False),  # already near him, and away
    ((100.0, 0.0), 1, True),
    ((250.0, 150.0), 1, True),  # past him, too near
    ((900.0, 0.0), 1, False),  # not as far as that before the launch
])
def test_a_walk_past_asterius(bull, move, refused):
    assert theseus_spin.past((0.0, 0.0), move, 0.5, bull) == refused


def test_the_walk_in_the_wind_up_does_not_lead_into_asterius(monkeypatch):
    start = (0.0, -200.0)

    def walk(*bulls):
        policy, him = on_floor(monkeypatch, -9000.0, 150.0), theseus(0.1, start, -math.pi / 2)
        policy._frame_room, policy._game_now = ("C_Boss01", 36), 0.1
        rows = [(math.hypot(row["x"], row["y"]), row["x"], row["y"], row) for row in (him, *bulls)]
        zones, due, _ = policy._stadium_threats({}, (0.0, 0.0), rows)
        return policy._evade_ranged(zones, {"room": {"name": "C_Boss01", "depth": 36}}, (0.0, 0.0), 0.0, rows, [], [],
                                    due, reserve_dash=not due)[0]

    free = walk()
    dx, dy = combat_direction(free - 1)
    bull = {"id": 7, "name": "Minotaur", "boss": True, "x": 250 * dx, "y": 250 * dy, "angle": 0.0, "hpFrac": 0.8, "los": True}
    held = walk(bull)
    assert held != free and not theseus_spin.past((0.0, 0.0), held, 0.5, (bull["x"], bull["y"]))


def test_the_walk_reckons_with_the_wall_behind_him():
    """Theseus lunges north and the wall there stops him: the way out is south, not past him."""
    start = (0.0, 200.0)
    shut = Floor(north=-30.0)
    cut = theseus_spin.after_walk((0.0, 0.0), start, 1, 0.1, shut.terrain_step_clear)
    monkey = theseus_spin.lunge
    theseus_spin.lunge = lambda *args: theseus_spin.LUNGE
    try:
        assert theseus_spin.after_walk((0.0, 0.0), start, 1, 0.1, shut.terrain_step_clear) != cut
    finally:
        theseus_spin.lunge = monkey


def dash_from(monkeypatch, walls, *others):
    """The dash with Theseus north of him, his second strike farther off, and `others` about."""
    policy = on_floor(monkeypatch, *walls)
    policy._frame_room, policy._game_now = ("C_Boss01", 36), 0.7
    policy._spin = heuristic._Spin(0.0, (0.0, -350.0), axis=0.0)
    strikes = [heuristic._SpinStrike(place, heuristic._SPIN_REACH, y_scale=heuristic._SPIN_FLAT, left=left)
               for place, left in (((0.0, -240.0), 0.1), ((0.0, -350.0), 0.3))]
    him = theseus(0.7, (0.0, -350.0), -math.pi / 2)
    row = [(math.hypot(him["x"], him["y"]), him["x"], him["y"], him)]
    return policy._evade_ranged([*strikes, *others], {"room": {"name": "C_Boss01", "depth": 36}}, (0.0, 0.0), 0.0, row,
                                [], [], True, reserve_dash=False)


def test_an_open_dash_goes_before_one_into_a_wall_that_gets_as_far(monkeypatch):
    move, button, _ = dash_from(monkeypatch, (-9000.0, 20.0))
    assert button == DASH and move in (1, 5)


def test_a_dash_does_not_stay_in_another_attack(monkeypatch):
    other = heuristic._RangedZone((0.0, -150.0), 250.0)
    move, button, _ = dash_from(monkeypatch, (-9000.0, 20.0), other)
    dx, dy = combat_direction(move - 1)
    end = 265 * dx, 265 * dy
    assert button == DASH and dy <= 0.01 and other.clearance(end, end) >= 1


def test_the_walk_past_asterius_counts_on_until_the_dash(monkeypatch):
    asked = []
    past = theseus_spin.past
    monkeypatch.setattr(theseus_spin, "past", lambda *args: asked.append(args[2]) or past(*args))
    test_the_walk_in_the_wind_up_does_not_lead_into_asterius(monkeypatch)
    assert asked and asked[0] > 0.6  # 0.5 s to the launch, and the time to the dash after it


# Demeter as his god (handoff 347): the launch chills the hero, unless a dash protects him from it.

def chilled(*losses, launches=(1.0,), dashed=-math.inf, hidden=(9.0, 9.0), until=3.0):
    """The chill after `losses`: (time, health lost), looked at every 0.1 s."""
    chill, hp = theseus_spin.Chill(), 100
    for tick in range(round(until * 10)):
        now = tick / 10
        hp -= sum(lost for at, lost in losses if abs(at - now) < 0.01)
        launch = next((at for at in launches if at <= now < at + 0.45), None)
        chill.observe("here", now, None if hidden[0] <= now <= hidden[1] else hp, launch, dashed)
    return chill


def test_a_small_loss_at_the_launch_tells_demeter():
    assert chilled((1.1, 2)).known
    assert not chilled().known  # any other god: the launch costs nothing
    assert not chilled((1.1, 17)).known  # a blow
    assert not chilled((0.8, 2)).known  # before the launch
    assert not chilled((0.1, 3), (1.1, 3)).known  # poison, once a second


@pytest.mark.parametrize("losses, launch", [
    ([(1.0, 1)], 0.95),  # the first tick, just after a launch
    ([(1.0, 1), (2.0, 18), (3.0, 1)], 2.95),  # the tick before was hidden in a blow
    ([(1.0, 1), (2.0, -2), (3.0, 1)], 2.95),  # or by a heal
])
def test_poison_taken_for_demeter_is_taken_back(losses, launch):
    assert chilled(*losses, launches=(launch,), until=launch + 0.5).known
    assert not chilled(*losses, launches=(launch, launch + 2.5), until=launch + 3.5).known


def test_a_launch_that_tells_nothing_takes_nothing_back():
    def still(**options):
        return chilled((1.1, 2), launches=(1.0, 4.0), until=5.0, **options).known

    assert not still()
    assert still(dashed=3.9)  # a dash kept the cold off
    assert still(hidden=(4.0, 4.1))  # the health bar was not drawn
    assert chilled((1.1, 2), (4.1, 17), launches=(1.0, 4.0), until=5.0).known  # it can hide in a blow
    assert chilled((1.1, 2), (4.1, -5), launches=(1.0, 4.0), until=5.0).known  # or in a heal
    assert chilled((1.1, 2), (4.1, 1), launches=(1.0, 4.0), until=5.0).known


@pytest.mark.parametrize("visit, now", [("elsewhere", 3.0), ("here", 0.5), ("here", 60.0)])
def test_she_is_forgotten_with_the_fight(visit, now):
    chill = chilled((1.1, 2))
    chill.observe("here", 2.95, 98, None, -math.inf)
    assert chill.known
    chill.observe(visit, now, 98, None, -math.inf)  # another room, or the clock says another fight
    assert not chill.known


def test_the_cold_lasts_a_second_and_a_dash_ends_it():
    chill = theseus_spin.Chill()
    chill.observe("here", 0.0, 100, None, -math.inf)
    chill.observe("here", 0.1, 98, 0.05, -math.inf)
    assert chill.length(0.5) == pytest.approx(90.0) and chill.left(0.5) == pytest.approx(0.6)
    assert chill.length(1.2) == theseus_spin.DASH and chill.left(1.2) == 0
    chill.observe("here", 0.6, 98, 0.05, 0.5)
    assert chill.length(0.6) == theseus_spin.DASH
    chill.observe("here", 1.6, 93, None, 0.5)  # a mark of his passive
    assert chill.length(3.7) == pytest.approx(45.0) and chill.length(3.9) == theseus_spin.DASH


EAST = (400.0, 0.0)


def of_demeter(monkeypatch, start, clocks, *walls, known=True, prepare=None, busy=(), late=False, floor=None):
    """His answers during a wind-up that launches 0.49 s after it began, the hero at (0, 0)."""
    policy = on_floor(monkeypatch, *walls)
    if floor is not None:
        monkeypatch.setattr(policy._combat_approach, "terrain_view", lambda _: (None, floor, (True, None)))
    threats = policy._stadium_threats

    def with_others(*args):
        zones, due, extra = threats(*args)
        return [*zones, *busy], due, extra

    monkeypatch.setattr(policy, "_stadium_threats", with_others)
    if late:
        drawn = theseus
        monkeypatch.setitem(globals(), "theseus", lambda *args: (row := drawn(*args)) | (
            {"windup": row["windup"] | {"late": True}} if "windup" in row else {}))
    evaded(policy, 0.0, start, math.pi)
    policy._spin_chill.known = known
    if prepare:
        prepare(policy)
    return [evaded(policy, clock, start, math.pi)[:2] for clock in clocks]


def test_with_demeter_he_dashes_through_the_launch(monkeypatch):
    (_, before), (move, button) = of_demeter(monkeypatch, EAST, (0.3, 0.4))
    assert before == IDLE and button == DASH
    # The whole way of the dash and the walk on: out of both strikes, also if he stops at the hero.
    free, heading = theseus_spin.through((0.0, 0.0), EAST, 0.09, Floor().terrain_step_clear, theseus_spin.DASH)
    assert move == heading and free >= theseus_spin.OUT


def test_only_shortly_before_the_launch(monkeypatch):
    assert [button for _, button in of_demeter(monkeypatch, EAST, (0.1, 0.2, 0.3))] == [IDLE] * 3
    assert of_demeter(monkeypatch, EAST, (0.47,))[0][1] == IDLE  # its protection would come too late


def test_with_another_god_he_keeps_the_dash_for_the_blow(monkeypatch):
    assert [button for _, button in of_demeter(monkeypatch, EAST, (0.3, 0.4), known=False)] == [IDLE, IDLE]


def test_no_dash_through_the_launch_that_ends_in_a_strike(monkeypatch):
    assert of_demeter(monkeypatch, (60.0, 0.0), (0.4,), -60.0, 60.0)[0][1] == IDLE


def spent(policy):
    policy._dash_wait, policy._dash_at = 9, 0.0


def lightning(policy):
    policy._lightning_drawn = True


def just_dashed(policy):
    policy._previous_button = DASH


@pytest.mark.parametrize("options", [
    {"prepare": lightning}, {"prepare": spent}, {"prepare": just_dashed}, {"late": True},
    {"busy": (heuristic._RangedZone((0.0, 0.0), 60.0),)},  # he stands in another attack
], ids=["lightning", "dash spent", "dash just pressed", "wind-up seen late", "another attack"])
def test_what_holds_back_the_dash_through_the_launch(monkeypatch, options):
    assert of_demeter(monkeypatch, EAST, (0.4,), **options)[0][1] == IDLE
    # Nor does he walk towards a dash that he can not have.
    asked = []
    monkeypatch.setattr(theseus_spin, "through_walk", lambda *args, **known: asked.append(args) or 0.0)
    of_demeter(monkeypatch, EAST, (0.2,), **options)
    assert not asked


def test_it_does_not_land_in_another_attack_or_beside_asterius(monkeypatch):
    plain = of_demeter(monkeypatch, EAST, (0.4,))[0]
    dx, dy = combat_direction(plain[0] - 1)
    end = 300 * dx, 300 * dy
    other = heuristic._RangedZone(end, 90.0)
    assert of_demeter(monkeypatch, EAST, (0.4,), busy=(other,))[0] != plain

    def bull_there(policy):
        judge = policy._dash_off_the_pair
        bull = {"id": 7, "name": "Minotaur", "x": end[0], "y": end[1], "hpFrac": 0.8}
        monkeypatch.setattr(policy, "_dash_off_the_pair",
                            lambda obs, position, **options: judge(obs | {"enemies": [bull]}, position, **options))
    assert of_demeter(monkeypatch, EAST, (0.4,), prepare=bull_there)[0] != plain


def test_it_does_not_lead_into_a_mark_of_his_god(monkeypatch):
    plain = of_demeter(monkeypatch, EAST, (0.4,))[0]

    def mark_there(policy):
        monkeypatch.setattr(policy, "_marks_after_dash", lambda position, move: move == plain[0])
        monkeypatch.setattr(policy, "_see_god_marks", lambda *args: None)
    assert of_demeter(monkeypatch, EAST, (0.4,), prepare=mark_there)[0] != plain


def test_he_walks_to_where_a_dash_through_the_launch_gets_out(monkeypatch):
    """Without the walk's plan he would go the ordinary way, and the plan's way is another one."""
    clear = Floor(-200.0, 200.0).terrain_step_clear

    def walk(known):
        return of_demeter(monkeypatch, (200.0, -150.0), (0.1,), -200.0, 200.0, known=known)[0][0]

    planned = {move: theseus_spin.through_walk((0.0, 0.0), (200.0, -150.0), move, 0.39, clear) for move in range(1, 9)}
    assert walk(True) != walk(False) and planned[walk(True)] > planned[walk(False)]


OPEN = Floor().terrain_step_clear


def through_at(start, left=0.09, length=300.0):
    return theseus_spin.through((0.0, 0.0), start, left, OPEN, length)[0]


def test_both_strikes_and_both_ends_of_the_lunge_count(monkeypatch):
    starts = (380.0, 0.0), (120.0, 0.0), (200.0, 150.0)

    def free(name=None, value=None):
        with monkeypatch.context() as patch:
            if name:
                patch.setattr(theseus_spin, name, value)
            return [through_at(start) for start in starts]

    both, first, second = free(), free("STRIKES", (0.2,)), free("STRIKES", (0.4,))
    assert all(whole <= min(ones) + 1e-9 for whole, *ones in zip(both, first, second))
    assert any(a < b - 0.01 for a, b in zip(both, first)) and any(a < b - 0.01 for a, b in zip(both, second))
    assert min(first) < theseus_spin.ENOUGH and min(second) < theseus_spin.ENOUGH
    assert any(a < b - 0.01 for a, b in zip(both, free("BODY", -999.0)))


def test_the_cold_that_strikes_again_shortens_the_walk_after_the_dash(monkeypatch):
    planned = through_at((250.0, 100.0))
    monkeypatch.setattr(theseus_spin, "TICK", 9.0)
    assert through_at((250.0, 100.0)) > planned + 0.05


def test_a_chilled_hero_reckons_with_the_short_dash_and_walk():
    assert through_at(EAST) >= theseus_spin.OUT > through_at(EAST, length=90.0)
    args = (0.0, 0.0), (300.0, 0.0), 5, 0.39, OPEN
    warm, cold = theseus_spin.through_walk(*args), theseus_spin.through_walk(*args, cold=0.25)
    assert warm > cold + 0.05  # warm again before the dash, but he has come less far


@pytest.mark.parametrize("known", [True, False])
def test_no_weapon_ends_the_protection_of_that_dash(monkeypatch, known):
    """He would swing at Asterius beside him in the decision after the dash."""
    policy = on_floor(monkeypatch)
    for clock in (0.0, 0.1, 0.2, 0.3):
        act(policy, theseus(clock, EAST, math.pi))
    policy._spin_chill.known = known
    choose = policy._choose

    def chosen(*args):
        found = choose(*args)
        return found if policy._launch_dash or not dashes else (0, ATTACK, 0)

    dashes = []
    monkeypatch.setattr(policy, "_choose", chosen)
    buttons = []
    for clock in (0.4, 0.5, 0.6, 0.7):
        buttons.append(act(policy, theseus(clock, EAST, math.pi))[1])
        policy.note_applied_button(buttons[-1])
        if buttons[-1] == DASH or not known:
            dashes.append(clock)
    if known:
        assert buttons[0] == DASH and ATTACK not in buttons[:3]
    else:
        assert ATTACK in buttons[:3]


def test_only_a_drawn_health_bar_tells_demeter(monkeypatch):
    def tells(hud):
        policy = on_floor(monkeypatch)
        seen = []
        observe = policy._spin_chill.observe
        monkeypatch.setattr(policy._spin_chill, "observe", lambda *args: seen.append(args[2]) or observe(*args))
        policy.act({"room": {"name": "C_Boss01", "depth": 36, "combat": True}, "hud": hud, "elapsed_frames": 2,
                    "enemies": [theseus(0.1, EAST, math.pi)], "hero": {"x": 0.0, "y": 0.0, "angle": 0, "hp": 77},
                    "view": {"x": 0, "y": 0, "halfWidth": 1066, "halfHeight": 600}})
        return seen[-1]
    assert tells(True) == 77 and tells(False) is None


def test_a_dash_of_his_own_is_told_to_the_chill(monkeypatch):
    policy, seen = on_floor(monkeypatch), []
    evaded(policy, 0.0, EAST, math.pi)
    policy._dash_at = 0.05
    monkeypatch.setattr(policy._spin_chill, "observe", lambda *args: seen.append(args[4]))
    evaded(policy, 0.1, EAST, math.pi)
    assert seen == [0.05]


@pytest.mark.parametrize("free, button", [(0.91, DASH), (0.89, IDLE)])
def test_how_clear_of_the_strikes_that_dash_must_get(monkeypatch, free, button):
    monkeypatch.setattr(theseus_spin, "through", lambda *args, **known: (free, 3))
    assert of_demeter(monkeypatch, EAST, (0.4,))[0][1] == button


def test_how_long_a_dash_covers_a_launch():
    def still(dashed):
        return chilled((1.1, 2), launches=(1.0, 4.0), until=5.0, dashed=dashed).known
    assert still(3.75) and not still(3.7)


def test_a_launch_before_the_first_look_takes_nothing_back():
    chill = chilled((1.1, 2))
    for now in (4.0, 4.1, 4.2, 4.3):
        chill.observe("here", now, 98, 3.95, -math.inf)  # the look before was at 2.9
    assert not chill.known
    chill = chilled((1.1, 2))
    for now in (4.1, 4.2, 4.3):  # the cold may have come between the launch and this look
        chill.observe("here", now, 98, 3.95 if now > 4.15 else None, -math.inf)
    assert chill.known


def known_after(hidden=(9.0, 9.0), shield=None, phase=0.0):
    """Whether Demeter is still known after a spin that launches 0.49 s after its wind-up began.
    The cold costs 2 health, unless a Call shields him until `shield`."""
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(10):
        clock = phase + tick / 10
        went = min(LUNGE, SPEED * max(0.0, clock - 0.5))
        row = {"id": 6, "name": "Theseus", "boss": True, "hpFrac": 1.0, "los": True, "angle": 180.0, "x": 400.0 - went, "y": 0.0}
        row |= {"windup": {"name": "TheseusSpinPreview", "ago": clock}} if clock < 0.49 else {"firedAgo": round(clock - 0.49, 2)}
        policy.act({"room": {"name": "C_Boss01", "depth": 36, "combat": True}, "hud": {}, "enemies": [row],
                    "hero": {"x": 0.0, "y": 0.0, "angle": 0, "hp": 98 if clock >= 0.495 and shield is None else 100},
                    "elapsed_frames": 2,
                    "view": {"x": -900 - went if hidden[0] <= clock < hidden[1] else 0, "y": 0, "halfWidth": 1066, "halfHeight": 600}})
        if tick == 0:
            policy._spin_chill.known = True
            policy._shielded_until = -math.inf if shield is None else policy._game_now - clock + shield
    return policy._spin_chill.known


@pytest.mark.parametrize("phase", [0.0, 0.03, 0.06])
def test_only_a_launch_he_saw_unshielded_takes_demeter_back(phase):
    assert known_after(phase=phase)
    for hidden in ((0.5, 0.6), (0.5, 0.65), (0.45, 0.62), (0.45, 0.7)):
        assert known_after(hidden=hidden, phase=phase)
    assert known_after(shield=0.6, phase=phase)
    assert not known_after(shield=0.3, phase=phase)  # it had ended before the launch
