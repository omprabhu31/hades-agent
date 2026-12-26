"""A Grenadier's three bombs (handoff 247)."""
import math

import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.policy import bomb_bursts
from agent.policy.heuristic import _BombZone, _HERO_SPEED, _RangedZone, HeuristicPolicy

CHARGE = "Enemy_BloodlessGrenadierAttack_Charge"
STEP = 0.1


def _obs(*bombers, hero=(0.0, 0.0), room="B_Combat22", frames=2):
    return {"room": {"name": room, "depth": 9, "combat": True},
            "hero": {"x": hero[0], "y": hero[1], "angle": 0.0, "hp": 80, "maxHp": 150},
            "enemies": list(bombers), "elapsed_frames": frames}


def _bomber(x, y, angle=180.0, name="BloodlessGrenadierElite", ident=1, **more):
    return {"id": ident, "name": name, "x": x, "y": y, "angle": angle, "hpFrac": 1.0, "armorFrac": 1.0, **more}


def _watch(policy, bomber, hero=(0.0, 0.0), room="B_Combat22", since=1.5):
    """It stands in view without a charge, its last shot long over."""
    for tick in range(7):
        bomber["firedAgo"] = since + tick * STEP
        policy.act(_obs(bomber, hero=hero, room=room))


def _hits(where, bomber, angle):
    """Bombs of the burst that catch him. `where` gives his place at a time after the shot, or None in a dash."""
    count = 0
    for after, turn in ((0.75, 0), (0.825, -120), (0.90, 120)):
        way = math.radians(angle + turn)
        x, y = bomber[0] + 217 * math.cos(way), bomber[1] - 0.75 * 217 * math.sin(way)
        if (place := where(after)) is not None:
            count += math.hypot((place[0] - x) / 280, (place[1] - y) / 162.4) < 1
    return count


def _play(policy, bomber, hero, room="B_Combat22", first=0.04, off=0.0):
    """Closed loop on open floor after the shot. Returns bombs that hit and the buttons."""
    spot, angle = (bomber["x"], bomber["y"]), bomber["angle"]
    now, track, dash, buttons = first, [(0.0, *hero)], None, []
    x, y = hero
    while now < 1.0:
        bomber["firedAgo"] = round(now, 2)
        bomber["angle"] = (angle + 60) % 360  # it has turned to leap away
        if now > 0.4:
            bomber["x"] = spot[0] + 700 * (now - 0.4)
        move, button, _ = policy.act(_obs(bomber, hero=(x, y), room=room))
        buttons.append(button)
        speed = 0.0
        if button == DASH and move:
            dash, speed = now, policy.config.dash_distance / STEP
        elif move and button != ATTACK:
            speed = _HERO_SPEED
        dx, dy = combat_direction(move - 1) if move else (0.0, 0.0)
        x, y, now = x + dx * speed * STEP, y + dy * speed * STEP, now + STEP
        track.append((now + 0.05, x, y))

    def where(after):
        if dash is not None and dash + 0.052 <= after <= dash + 0.292:
            return None
        (t0, x0, y0), (t1, x1, y1) = next((a, b) for a, b in zip(track, track[1:]) if b[0] >= after)
        part = (after - t0) / (t1 - t0)
        return x0 + part * (x1 - x0), y0 + part * (y1 - y0)
    return _hits(where, spot, angle + off), buttons


@pytest.mark.parametrize(("facing", "hero", "bomb"), [
    # Recorded hits (live107, live111): the Grenadier's facing before the shot, his place from it, which bomb.
    (137, (76, 258), 2), (148, (-320, -117), 0), (330, (176, 147), 0), (76, (254, -127), 0), (68, (56, -310), 0),
    (217, (-353, 186), 0), (204, (365, 218), 2), (251, (-100, 291), 0), (26, (106, 204), 1),
])
def test_blasts_cover_recorded_hits(facing, hero, bomb):
    centre, _ = bomb_bursts.Burst((0, 0), math.radians(facing), 10.0).blasts(10.0)[bomb]
    assert bomb_bursts.caught(hero, centre)


def test_a_blast_is_dropped_once_it_is_over():
    burst = bomb_bursts.Burst((0, 0), 0.0, 10.0)
    assert [len(burst.blasts(10 + t)) for t in (0.7, 0.82, 0.89, 0.96)] == [3, 2, 1, 0]


@pytest.mark.parametrize("room", ["A_MiniBoss01", "B_Combat22"])
@pytest.mark.parametrize("name", ["BloodlessGrenadierElite", "BloodlessGrenadier"])
@pytest.mark.parametrize("hero", [(0, 0), (-90, 40), (100, 90), (-200, -60)])
@pytest.mark.parametrize("off", [-4, 0, 4])
def test_no_bomb_of_a_burst_hits_him(room, name, hero, off):
    bomber = _bomber(100.0, 0.0, name=name)
    policy = HeuristicPolicy(infer_stalls=False)
    _watch(policy, bomber, hero, room)
    hits, _ = _play(policy, bomber, hero, room, off=off)
    assert hits == 0


def test_standing_still_would_be_hit():
    assert _hits(lambda _: (0, 0), (100.0, 0.0), 180.0) >= 1


def test_the_facing_before_the_shot_counts():
    bomber = _bomber(100.0, 0.0, angle=90.0)
    policy = HeuristicPolicy(infer_stalls=False)
    _watch(policy, bomber)
    bomber.update(firedAgo=0.05, angle=170.0)
    policy.act(_obs(bomber))
    (burst,) = policy._cluster_launches.values()
    assert burst.axis == pytest.approx(math.radians(90))
    assert burst.launch == pytest.approx(policy._game_now - 0.05)


def test_a_drawn_charge_means_a_lob():
    bomber = _bomber(200.0, 0.0)
    policy = HeuristicPolicy(infer_stalls=False)
    _watch(policy, bomber)
    for ago in (0.1, 0.2, 0.3, 0.4):
        bomber["windup"] = {"name": CHARGE, "ago": ago}
        policy.act(_obs(bomber))
    del bomber["windup"]
    bomber["firedAgo"] = 0.03
    policy.act(_obs(bomber))
    assert not policy._cluster_launches and policy._lob_zones


def test_a_leap_is_no_burst():
    # The leap resets the same clock. The Grenadier has hardly moved at the first look, but has at the next.
    bomber = _bomber(100.0, 0.0)
    policy = HeuristicPolicy(infer_stalls=False)
    _watch(policy, bomber)
    bomber.update(firedAgo=0.02, x=106.0)
    policy.act(_obs(bomber))
    assert policy._cluster_launches
    bomber.update(firedAgo=0.12, x=190.0)
    policy.act(_obs(bomber))
    assert not policy._cluster_launches
    # Its end resets the clock again.
    for ago in (0.22, 0.32, 0.42):
        bomber["firedAgo"] = ago
        policy.act(_obs(bomber))
    bomber["firedAgo"] = 0.02
    policy.act(_obs(bomber))
    assert not policy._cluster_launches


def test_the_bombs_outlive_the_grenadier():
    bomber = _bomber(100.0, 0.0)
    policy = HeuristicPolicy(infer_stalls=False)
    _watch(policy, bomber)
    bomber["firedAgo"] = 0.04
    policy.act(_obs(bomber))
    policy.act(_obs(_bomber(900.0, 0.0, name="Swarmer", ident=2)))
    assert policy._cluster_launches
    for _ in range(10):
        policy.act(_obs(_bomber(900.0, 0.0, name="Swarmer", ident=2)))
    assert not policy._cluster_launches


def test_he_dashes_as_the_bombs_go_off_if_no_walk_gets_him_out():
    bomber = _bomber(100.0, 0.0)
    policy = HeuristicPolicy(infer_stalls=False)
    _watch(policy, bomber)
    ages, now = [], 0.04
    while now < 0.75:
        bomber["firedAgo"] = round(now, 2)
        move, button, _ = policy.act(_obs(bomber))  # held in place
        if button == DASH:
            ages.append(now)
        now += STEP
    assert len(ages) == 1
    assert ages[0] + 0.052 <= 0.75 and ages[0] + 0.292 >= 0.90


def test_a_shot_after_a_blind_spell_is_no_burst():
    # Near the picture's edge its poses cannot be read, so a lob's charge may have gone unseen.
    bomber = _bomber(100.0, 0.0)
    policy = HeuristicPolicy(infer_stalls=False)
    _watch(policy, bomber)
    policy._cue_view.lost_sight = lambda ident: True
    bomber["firedAgo"] = 2.3
    policy.act(_obs(bomber))
    del policy._cue_view.lost_sight
    bomber["firedAgo"] = 0.03
    policy.act(_obs(bomber))
    assert not policy._cluster_launches


def test_a_burst_is_known_from_beyond_its_selection_range():
    # 11 of 45 recorded bursts were thrown with him 305 to 453 away: he had walked off in its last half second.
    bomber = _bomber(400.0, 0.0)
    policy = HeuristicPolicy(infer_stalls=False)
    _watch(policy, bomber)
    bomber["firedAgo"] = 0.04
    policy.act(_obs(bomber))
    assert policy._cluster_launches


@pytest.mark.parametrize("delay", [0.0, 0.1, 0.2])
def test_two_bursts_at_once(delay):
    """Both Grenadiers beside him, closed loop: no bomb of the first, at most one of the second."""
    spots, facing = ((120.0, 0.0), (-120.0, 30.0)), (180.0, 0.0)
    bombers = [_bomber(*spot, angle=angle, ident=i + 1) for i, (spot, angle) in enumerate(zip(spots, facing))]
    policy = HeuristicPolicy(infer_stalls=False)
    for tick in range(7):
        for bomber in bombers:
            bomber["firedAgo"] = 1.5 + tick * STEP
        policy.act(_obs(*bombers))
    x, y, now, track, dash = 0.0, 0.0, 0.04, [(0.0, 0.0, 0.0)], None
    while now < 1.25:
        for bomber, start in zip(bombers, (0.0, delay)):
            bomber["firedAgo"] = round(now - start, 2) if now >= start else 2.2 + now
        move, button, _ = policy.act(_obs(*bombers, hero=(x, y)))
        speed = _HERO_SPEED if button not in (ATTACK, DASH) else 0.0
        if button == DASH and move:
            dash, speed = now, policy.config.dash_distance / STEP
        dx, dy = combat_direction(move - 1) if move else (0.0, 0.0)
        x, y, now = x + dx * speed * STEP, y + dy * speed * STEP, now + STEP
        track.append((now + 0.05, x, y))

    def where(after):
        if dash is not None and dash + 0.052 <= after <= dash + 0.292:
            return None
        (t0, x0, y0), (t1, x1, y1) = next((a, b) for a, b in zip(track, track[1:]) if b[0] >= after)
        part = (after - t0) / (t1 - t0)
        return x0 + part * (x1 - x0), y0 + part * (y1 - y0)
    hits = [_hits(lambda after, start=start: where(after + start), spot, angle)
            for spot, angle, start in zip(spots, facing, (0.0, delay))]
    assert hits[0] == 0 and hits[1] <= 1
    for _ in range(3):
        for bomber in bombers:
            bomber["firedAgo"] = 1.6
        policy.act(_obs(*bombers, hero=(x, y)))
    assert not policy._cluster_launches


@pytest.mark.parametrize("shift", [20.0, 45.0])
def test_a_shove_does_not_undo_a_burst(shift):
    bomber = _bomber(100.0, 0.0)
    policy = HeuristicPolicy(infer_stalls=False)
    _watch(policy, bomber)
    bomber["firedAgo"] = 0.04
    policy.act(_obs(bomber))
    bomber.update(firedAgo=0.14, x=100.0 + shift)
    policy.act(_obs(bomber))
    assert policy._cluster_launches


def test_what_he_cannot_see_does_not_undo_a_burst():
    bomber = _bomber(100.0, 0.0)
    policy = HeuristicPolicy(infer_stalls=False)
    _watch(policy, bomber)
    bomber["firedAgo"] = 0.04
    policy.act(_obs(bomber))
    policy._cue_view.lost_sight = lambda ident: True
    bomber.update(firedAgo=0.14, x=400.0)
    policy.act(_obs(bomber))
    assert policy._cluster_launches


@pytest.mark.parametrize(("clock", "known"), [(3.55, True), (0.3, False)])
def test_a_gap_between_two_looks(clock, known):
    # The clock ran on: no shot in the gap, and a charge would still be drawn. Otherwise it has just fired.
    bomber = _bomber(100.0, 0.0, firedAgo=3.0)
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(_obs(bomber))
    bomber["firedAgo"] = clock
    policy.act(_obs(bomber, frames=11))
    policy._cluster_launches.clear()
    bomber["firedAgo"] = 0.04
    policy.act(_obs(bomber))
    assert bool(policy._cluster_launches) == known


@pytest.mark.parametrize("room", ["A_MiniBoss01", "B_Combat22"])
def test_a_shot_early_in_a_long_step_is_still_seen(room):
    bomber = _bomber(100.0, 0.0)
    policy = HeuristicPolicy(infer_stalls=False)
    _watch(policy, bomber, room=room)
    bomber["firedAgo"] = 0.19
    policy.act(_obs(bomber, room=room, frames=5))
    (burst,) = policy._cluster_launches.values()
    assert burst.launch == pytest.approx(policy._game_now - 0.19)


def test_a_walk_lasts_at_least_until_his_next_decision():
    # Codex's case: 0.25 s between decisions carry him north into the second bomb.
    blasts = [((0.0, 123.0), 0.225), ((0.0, -290.0), 0.30)]
    headings = {move: combat_direction(move - 1) for move in range(1, 9)}
    short = bomb_bursts.ways_out((0.0, 0.0), headings, blasts, _HERO_SPEED)
    ways = bomb_bursts.ways_out((0.0, 0.0), headings, blasts, _HERO_SPEED, least=0.25 * _HERO_SPEED)
    assert 3 in short and 3 not in ways
    for move, way in ways.items():
        dx, dy = headings[move]
        for centre, left in blasts:
            walked = min(way, (left - bomb_bursts.LATENCY) * _HERO_SPEED)
            assert way >= 135 and not bomb_bursts.caught((dx * walked, dy * walked), centre)


def _north_only(threats, release_dash=False):
    """What he does with every other way closed (Codex's cases, review of 417ec648)."""
    policy, obs = HeuristicPolicy(infer_stalls=False), _obs(_bomber(500.0, 0.0))
    policy.act(obs)
    policy._failed_moves = set(range(1, 9)) - {3}
    policy._previous_button, policy._dash_wait, policy._decision_seconds = IDLE, 0, 0.15
    return policy._evade_ranged(threats, obs, (0.0, 0.0), 0.0, [], [], [], release_dash, replan=True)


def _blast(x, y, left):
    return _BombZone((x, y), 305, y_scale=0.58, left=left, strike=290)


@pytest.mark.parametrize("left", [0.40, 0.55])
def test_an_urgent_bolt_comes_before_a_walk_out_of_the_bombs(left):
    bolt = _RangedZone((0.0, 30.0), 100, ((0.0, 1.0),))
    assert _north_only([_blast(0, -50, left), bolt], release_dash=True)[:2] == (3, DASH)


def test_no_dash_from_one_bomb_onto_two():
    action = _north_only([_blast(0, 0, 0.2), _blast(-145, -300, 0.46), _blast(145, -300, 0.535)])
    assert action is None or action[1] != DASH


def test_from_two_bombs_he_dashes_onto_one():
    action = _north_only([_blast(0, 0, 0.2), _blast(0, 40, 0.24), _blast(0, -300, 0.46)])
    assert action[:2] == (3, DASH)


@pytest.mark.parametrize(("frames", "known"), [(5, True), (7, False)])
def test_a_shot_long_after_the_last_look_may_be_a_lob(frames, known):
    bomber = _bomber(100.0, 0.0)
    policy = HeuristicPolicy(infer_stalls=False)
    _watch(policy, bomber)
    bomber["firedAgo"] = 0.04
    policy.act(_obs(bomber, frames=frames))
    assert bool(policy._cluster_launches) == known


def test_a_burst_keeps_its_facing_when_its_clock_vanishes_for_a_look():
    bomber = _bomber(100.0, 0.0)
    policy = HeuristicPolicy(infer_stalls=False)
    _watch(policy, bomber)
    bomber["firedAgo"] = 0.04
    policy.act(_obs(bomber))
    (before,) = policy._cluster_launches.values()
    del bomber["firedAgo"]
    bomber["angle"] = 270.0
    policy.act(_obs(bomber))
    bomber["firedAgo"] = 0.24
    policy.act(_obs(bomber))
    assert list(policy._cluster_launches.values()) == [before]
