"""Theseus' spin: a wind-up, a lunge at the hero and two blows (handoff 229)."""
import math

import pytest

from agent.env.actions import DASH, IDLE
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy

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
