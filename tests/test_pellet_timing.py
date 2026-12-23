"""The timed dodge of a Spreader's pellets (handoff 188)."""
import math

import numpy as np
import pytest

from agent.env.actions import DASH, IDLE
from agent.env.shot_view import WEAPONS
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _RangedZone
from agent.policy.pellet_timing import SPEED, TIMES, expected_hits, walk_path

STILL = walk_path((0, 0), (0.0, 0.0), 0.0)


def hits(*pellets, path=STILL):
    return float(expected_hits([path], pellets)[0])


def test_a_pellet_on_its_way_hits_a_stop_and_one_that_passes_does_not():
    assert hits((-150, 0, 0.0, 0.0)) == pytest.approx(1.0)
    assert hits((-150, 130, 0.0, 0.0)) == 0
    assert hits((150, 0, 0.0, 0.0)) == 0  # flying away
    assert hits() == 0


def test_direction_counts_upwards_as_in_the_game():
    assert hits((0, 150, math.pi / 2, 0.0)) == pytest.approx(1.0)
    assert hits((0, -150, math.pi / 2, 0.0)) == 0


def test_a_later_pellet_counts_less_and_one_beyond_the_horizon_not_at_all():
    near, far = hits((-150, 0, 0.0, 0.0)), hits((-330, 0, 0.0, 0.0))
    assert 0 < far < near
    assert hits((-SPEED * TIMES[-1] - 120, 0, 0.0, 0.0)) == 0


def test_a_fan_still_to_come_waits_at_the_muzzle():
    assert hits((-150, 0, 0.0, 0.0)) > hits((-150, 0, 0.0, 0.4)) > 0
    assert hits((-20, 0, 0.0, 2.0)) == 0  # the muzzle itself hurts nobody


def test_a_walk_behind_a_pellet_is_free_and_one_with_it_is_not():
    across = (0, 170, 0.0, 0.0)  # passes 170 below him, left to right
    down = walk_path((0, 0), (0.0, 1.0), 0.35)
    assert hits((300, *across[1:]), path=down) == 0      # already gone by
    assert hits((-100, *across[1:]), path=down) > 0.5    # arrives with him


@pytest.mark.parametrize("degrees", range(0, 360, 45))
def test_every_direction_hits_what_is_ahead_and_misses_what_is_beside(degrees):
    a = math.radians(degrees)
    ahead, beside = (-150 * math.cos(a), 150 * math.sin(a)), (-130 * math.sin(a), -130 * math.cos(a))
    assert hits((*ahead, a, 0.0)) == pytest.approx(1.0)
    assert hits((ahead[0] + beside[0], ahead[1] + beside[1], a, 0.0)) < 0.05


def test_he_is_wider_than_he_is_deep():
    # 55 beside the middle of him: outside for a shot along x (24 + 24), inside for one along y (24 + 48).
    assert hits((-60, 75, 0.0, 0.0)) < 0.1 < 0.4 < hits((75, -60, -math.pi / 2, 0.0))


# The policy

@pytest.fixture
def unmapped(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)


def scene(shots=(), room="B_Combat07", **fields):
    return {"room": {"name": room, "depth": 16, "combat": True}, "hero": {"x": 0, "y": 0, "angle": 0, "hp": 50},
            "enemies": [{"id": 1, "name": "SpreadShotUnit", "x": 1500, "y": 0, "angle": 180, "hpFrac": 1, "los": True}],
            "elapsed_frames": 2, "shots": [dict(kind="bolt", x=x, y=y, direction=d, age=0.0) for x, y, d in shots],
            **fields}


def act(*scenes, prepare=None):
    policy = HeuristicPolicy(infer_stalls=False)
    if prepare:
        prepare(policy)
    for obs in scenes:
        action = [int(value) for value in policy.act(obs)]
    return action, policy


# Two pellets about to hit him; lanes on every side that are late or gone by.
CROSSFIRE = [(-225, 0, 0), (0, -250, 270), (-275, 125, 0), (-275, -125, 0), (125, -275, 270), (-125, -275, 270)]


def test_he_does_not_stand_still_between_lanes(unmapped):
    (move, button, _), policy = act(scene(), scene(CROSSFIRE))
    assert move or button == DASH
    if button != DASH:
        angle = (move - 1) * math.pi / 4
        heading = math.cos(angle), -math.sin(angle)
        walks = [walk_path((0, 0), heading, seconds) for seconds in (0.1, 0.2, 0.35, 0.55, 0.8)]
        assert expected_hits(walks, policy._pellets).min() < expected_hits([STILL], policy._pellets)[0] - 0.1


def test_he_is_hit_less_over_a_whole_volley(unmapped):
    """Closed loop: two fans 25 degrees apart a pellet, from two sides."""
    def run(policy):
        x = y = 0.0
        met = set()
        pellets = [(ox + 70 * math.cos(math.radians(d)), oy - 70 * math.sin(math.radians(d)), d)
                   for ox, oy, axis in ((-450, 0, 0), (0, -450, 270)) for d in range(axis - 50, axis + 51, 25)]
        policy.act(scene())
        for step in range(14):
            t = step * 0.1
            rows = []
            for px, py, d in pellets:
                a = math.radians(d)
                rows.append((25 * round((px + SPEED * t * math.cos(a)) / 25),
                             25 * round((py - SPEED * t * math.sin(a)) / 25), 10 * round(d / 10) % 360))
            move, _, _ = (int(v) for v in policy.act(scene(rows, hero={"x": x, "y": y, "angle": 0, "hp": 50})))
            for tick in range(6):
                if move:
                    x += 9 * math.cos((move - 1) * math.pi / 4)
                    y -= 9 * math.sin((move - 1) * math.pi / 4)
                now = t + (tick + 1) / 60
                for i, (px, py, d) in enumerate(pellets):
                    a = math.radians(d)
                    dx, dy = x - px - SPEED * now * math.cos(a), y - py + SPEED * now * math.sin(a)
                    if abs(dx) < 60 and abs(dy) < 45:
                        met.add(i)
        return len(met)

    assert run(HeuristicPolicy(infer_stalls=False)) == 0


@pytest.mark.parametrize("dash_ready", [True, False])
def test_a_safe_stop_is_kept_in_a_lane(unmapped, dash_ready):
    """No walk and no dash: the pellet passes beside him."""
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(scene())
    if not dash_ready:
        policy._previous_button = DASH
    move, button, _ = (int(v) for v in policy.act(scene([(-250, 75, 0)])))
    assert policy._in_shot_lane and expected_hits([STILL], policy._pellets)[0] < 0.5
    assert (move, button) == (0, IDLE)


def test_when_no_walk_helps_he_still_steps_out(unmapped):
    (move, button, _), _ = act(scene(), scene([(-25, 0, 0)]))
    assert move


def test_another_hazard_keeps_the_lanes_rule(unmapped, monkeypatch):
    """He must not wait in a blast because a stop meets no pellet."""
    called = []
    monkeypatch.setattr("agent.policy.heuristic.expected_hits",
                        lambda paths, pellets: called.append(1) or expected_hits(paths, pellets))
    blast = _RangedZone((0, 10), 150.0)
    real = HeuristicPolicy._asphodel_threats

    def with_blast(self, *args):
        zones, late = real(self, *args)
        return [*zones, blast], late

    act(scene(), scene([(-250, 0, 0)]))
    assert called
    called.clear()
    monkeypatch.setattr(HeuristicPolicy, "_asphodel_threats", with_blast)
    (move, _, _), _ = act(scene(), scene([(-250, 0, 0)]))
    assert not called and move


@pytest.mark.parametrize("distance", [110, 150, 300])
def test_the_timed_walk_does_not_enter_another_hazard(unmapped, monkeypatch, distance):
    """The way he takes when free is refused once a blast lies across it, near or further on."""
    def choice(blast=None):
        policy = HeuristicPolicy(infer_stalls=False)
        policy.act(scene())
        real = HeuristicPolicy._asphodel_threats
        with monkeypatch.context() as patch:
            if blast is not None:
                patch.setattr(HeuristicPolicy, "_asphodel_threats",
                              lambda self, *args: ([*real(self, *args)[0], blast], False))
            seen = []
            patch.setattr("agent.policy.heuristic.expected_hits",
                          lambda paths, pellets: seen.append(paths) or expected_hits(paths, pellets))
            policy.act(scene([(-250, -25, 0)]))
        return [path for paths in seen for path in paths]

    free, guarded = choice(), choice(_RangedZone((0, distance), 80.0))
    gap = lambda path: np.hypot(path[:, 0], path[:, 1] - distance).min()
    assert min(map(gap, free)) < 80 <= min(map(gap, guarded))


def test_only_asphodel_uses_it(unmapped):
    """Elsewhere the same sprite can be a Witch's bolt at another speed."""
    _, policy = act(scene(room="A_Combat05"), scene([(-200, 0, 0)], room="A_Combat05"))
    assert policy._shot_zones and not policy._pellets


@pytest.mark.parametrize("facing", [0, 30, 45, 90, 180, 225, 270])
def test_a_drawn_pellet_and_its_fan_count_once(unmapped, facing):
    """Rows as ShotView makes them: one muzzle, shorter up and down the picture."""
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(scene())
    a, model = math.radians(facing), WEAPONS["SpreadShotWeapon"]
    x, y = -400 * math.cos(a), 300 * math.sin(a)
    policy._spread_shots = [((x, y), a, policy._game_now)]
    barrel = model.barrel * (1 - 0.35 * abs(math.sin(a)))
    rows = []
    for offset in model.fan:
        d = math.radians(facing + offset)
        rows.append((25 * round((x + barrel * math.cos(a) + 45 * math.cos(d)) / 25),
                     25 * round((y - barrel * math.sin(a) - 45 * math.sin(d)) / 25),
                     10 * round((facing + offset) / 10) % 360))
    policy.act(scene(rows))
    assert len(policy._pellets) == 5
    policy._spread_shots = [((x, y), a, policy._game_now)]
    policy.act(scene(rows[:3]))
    assert len(policy._pellets) == 5  # two without a row yet


def test_an_old_pellet_without_a_row_has_ended_only_inside_the_picture(unmapped):
    view = {"x": 0, "y": 0, "halfWidth": 1090.5, "halfHeight": 613.5}
    # The fan had a row (its middle pellet), or never did; it lies in the picture, or below it.
    for middle, y, left in ((True, 0.0, 1), (False, 0.0, 6), (True, -700.0, 6)):
        policy = HeuristicPolicy(infer_stalls=False)
        policy.act(scene(view=view))
        fan = (-400.0, y), 0.0, policy._game_now
        policy._spread_shots = [fan]
        policy.act(scene([(-275, y, 0)] if middle else [], view=view))
        assert (fan in policy._drawn_fans) == middle
        for _ in range(4):
            policy.act(scene([(700, 300, 0)], view=view))
        assert len(policy._pellets) == left


def test_a_better_walk_wins_over_the_last_heading_that_saves_too_little(unmapped, monkeypatch):
    monkeypatch.setattr("agent.policy.heuristic.expected_hits", lambda paths, pellets: np.array(
        [0.44] + [0.34 if path[-1][0] > 1 and abs(path[-1][1]) < 1 else 0.26 if path[-1][1] < -1 and abs(path[-1][0]) < 1
                  else 0.44 for path in paths[1:]]))
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(scene())
    policy._previous_move = 1
    assert policy.act(scene([(-250, 0, 0)]))[0] == 3


def test_a_fan_still_to_come_is_not_taken_for_a_drawn_pellet(unmapped):
    _, policy = act(scene(), scene())
    policy._pellets = [(0.0, 0.0, 0.0, 0.2)]
    policy._collect_pellets(scene([(0, 0, 0)]), (200.0, 0.0))
    assert len(policy._pellets) == 2


def test_on_a_trap_the_lanes_decide(unmapped, monkeypatch):
    import agent.policy.heuristic as heuristic
    real, called = heuristic._beam_step_clear, []
    monkeypatch.setattr(heuristic, "expected_hits", lambda *args: called.append(1) or expected_hits(*args))
    monkeypatch.setattr(heuristic, "_beam_step_clear",
                        lambda start, end, *args: start != end and real(start, end, *args))
    act(scene(), scene([(-250, 0, 0)]))
    assert not called


def test_later_guards_accept_the_timed_walk(unmapped, monkeypatch):
    """The lanes alone would refuse it, and he would stand still after all."""
    real, seen = HeuristicPolicy._evade_ranged, []

    def evade(self, *args, **options):
        found = real(self, *args, **options)
        if found is not None and found[0] and self._ranged_walk_check is not None:
            seen.append(self._ranged_walk_check(found[0]))
        return found

    monkeypatch.setattr(HeuristicPolicy, "_evade_ranged", evade)
    act(scene(), scene([(-250, -25, 0), (-275, 150, 0), (-275, -200, 0), (200, -400, 270), (-200, -400, 270)]))
    assert seen and all(seen)


def test_the_speed_is_the_spreaders():
    assert SPEED == WEAPONS["SpreadShotWeapon"].speed


def test_malformed_rows_are_ignored(unmapped):
    for shots in (None, "x", [None, {}, {"kind": "bolt", "x": None, "y": 0, "direction": 0}]):
        _, policy = act(scene(), scene(shots=()) | {"shots": shots})
        assert policy._pellets == []
    assert np.isfinite(expected_hits([STILL], [(0, 0, 0.0, 0.0)])).all()
