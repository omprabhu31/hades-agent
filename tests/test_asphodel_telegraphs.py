"""The two Asphodel telegraphs use only drawn poses and visible fire ages."""

import pytest

from agent.env.actions import ATTACK, DASH, IDLE
from agent.macro import planner
from agent.policy.heuristic import HeuristicPolicy

WAVE = "Enemy_BloodlessWaveAttacks_Start"
SWING = "Enemy_BloodlessNakedBerserkAttacks_PreFire2"


def enemy(name="BloodlessWaveFist", pose=WAVE, *, ident=1, age=0.7, x=-140, y=0, angle=0):
    return {"name": name, "id": ident, "x": x, "y": y, "angle": angle,
            "windup": {"name": pose, "ago": age}}


def scene(*enemies, room="B_Combat06", y=0, **fields):
    return {"room": {"name": room, "combat": True}, "hero": {"x": 0, "y": y, "angle": 180},
            "enemies": list(enemies), **fields}


def release(unit, *, age=0.02):
    unit.pop("windup")
    unit["firedAgo"] = age


def test_wave_watches_early_charge_and_preserves_an_attack_beside_it():
    policy = HeuristicPolicy(infer_stalls=False)
    unit = enemy(age=0.1)
    assert policy.act(scene(unit))[1] == ATTACK
    unit["windup"]["ago"] = 0.75
    other = HeuristicPolicy(infer_stalls=False)
    assert other.act(scene(unit, y=130))[1] == ATTACK
    assert not policy._asphodel_zones


def test_wave_walks_across_late_lane_then_keeps_pre_recoil_origin():
    policy = HeuristicPolicy(infer_stalls=False)
    unit = enemy()
    obs = scene(unit)
    move, button, _ = policy.act(obs)
    assert move in (2, 3, 4, 6, 7, 8) and button == IDLE
    release(unit)
    unit["x"] = -200
    policy.act(obs)
    assert [shot[0] for shot in policy._wave_shots] == [(-140, 0)]
    unit["firedAgo"] = 0.12
    policy.act(obs)
    assert len(policy._wave_shots) == 1
    obs["enemies"].clear()
    policy.act(obs)
    assert policy._wave_shots  # a wave already in flight survives its source
    obs["elapsed_frames"] = 40
    policy.act(obs)
    assert not policy._wave_shots


def test_nearby_released_wave_prefers_a_dash_when_the_walk_is_too_late():
    policy = HeuristicPolicy(infer_stalls=False)
    unit = enemy()
    assert policy.act(scene(unit))[1] == IDLE
    release(unit, age=0.18)
    assert policy.act(scene(unit, elapsed_frames=4))[1] == DASH


def test_wave_flight_only_guards_near_the_front_and_expires_on_room_change():
    policy = HeuristicPolicy(infer_stalls=False)
    unit = enemy(x=-1000)
    obs = scene(unit)
    policy.act(obs)
    release(unit)
    policy.act(obs)
    assert policy._wave_shots and not policy._asphodel_zones
    obs["elapsed_frames"] = 17
    unit["firedAgo"] = 0.87
    policy.act(obs)
    assert policy._asphodel_zones
    obs["room"]["depth"] = 18
    policy.act(obs)
    assert not policy._wave_shots


@pytest.mark.parametrize("dies", [False, True])
def test_interrupted_wave_never_turns_into_a_shot(dies):
    policy = HeuristicPolicy(infer_stalls=False)
    unit = enemy()
    policy.act(scene(unit))
    unit.pop("windup")
    policy.act(scene() if dies else scene(unit))
    unit["firedAgo"] = 0.01
    policy.act(scene(unit))
    assert not policy._wave_shots and not policy._asphodel_zones


def test_simultaneous_wave_makers_and_short_elite_followup_keep_separate_launches():
    policy = HeuristicPolicy(infer_stalls=False)
    elite = enemy("BloodlessWaveFistElite")
    other = enemy(ident=2, x=0, y=-140, angle=270)
    policy.act(scene(elite, other))
    assert len(policy._asphodel_zones) == 2
    release(elite)
    release(other)
    policy.act(scene(elite, other))
    assert len(policy._wave_shots) == 2
    elite.update(x=0, y=140, angle=90, firedAgo=0.72, windup={"name": WAVE, "ago": 0.3})
    policy.act(scene(elite, elapsed_frames=14))
    assert any(zone.origin == (0, 140) for zone in policy._asphodel_zones)
    release(elite)
    policy.act(scene(elite, elapsed_frames=2))
    assert [(origin, round(axis, 2)) for origin, axis, _ in policy._wave_shots] == [
        ((-140, 0), 0), ((0, -140), 4.71), ((0, 140), 1.57)]


def test_elite_second_release_can_land_between_drawn_charge_samples():
    policy = HeuristicPolicy(infer_stalls=False)
    elite = enemy("BloodlessWaveFistElite")
    policy.act(scene(elite))
    release(elite)
    policy.act(scene(elite))
    elite.update(x=-240, firedAgo=1.4)
    policy.act(scene(elite, elapsed_frames=27))
    elite.update(x=-300, firedAgo=0.02)
    policy.act(scene(elite, elapsed_frames=2))
    assert policy._wave_shots[-1][0] == (-240, 0)
    assert not policy._wave_samples


@pytest.mark.parametrize("name,pose,button", [
    ("BloodlessWaveFist", WAVE, IDLE), ("BloodlessNakedBerserker", SWING, DASH),
])
@pytest.mark.parametrize("both", [False, True])
def test_asphodel_sidestep_rejects_lava(name, pose, button, both, monkeypatch):
    # A narrow strip allows east/west movement but puts lava on both sides
    # of the wave corridor. A single bank leaves the opposite sidestep open.
    def band(y1, y2, ident):
        return {"id": ident, "vertices": [(-1500, y1), (1500, y1), (1500, y2), (-1500, y2)]}

    lava = [band(-1000, -30, 20)]
    if both:
        lava.append(band(30, 1000, 21))
    walls = ([{"id": ident, "vertices": [(x1, -100), (x2, -100), (x2, 100), (x1, 100)]}
              for x1, x2, ident in [(-500, -100, 30), (100, 500, 31)]]
             if both and pose == WAVE else [])
    grid = planner.RoomGrid({"blocking_polygons": walls, "gap_polygons": [], "lava_polygons": lava,
                             "anchors": {10: (0, 0)}})
    monkeypatch.setattr(planner, "load", lambda _: grid)
    unit = enemy(name, pose, x=-180 if pose == SWING else (-210 if both else -140))
    policy = HeuristicPolicy(infer_stalls=False)
    move, chosen, _ = policy.act(scene(unit, doors=[{"id": 10, "x": 0, "y": 0}]))
    if both and pose == WAVE:
        assert (move, chosen) == (0, IDLE)
    else:
        assert move and chosen == button
        stride = 300 if button == DASH else 54
        end = policy._lava_view.end((0, 0), move, stride)
        assert not policy._lava_view.intervals(end, end)


@pytest.mark.parametrize("room,name,pose", [
    ("A_Combat06", "BloodlessWaveFist", WAVE),
    ("A_Boss01", "BloodlessNakedBerserker", SWING),
    ("B_Combat06", "BloodlessGrenadier", WAVE),
    ("B_Combat06", "BloodlessWaveFist", SWING),
])
def test_telegraphs_are_scoped_to_the_correct_asphodel_enemy(room, name, pose):
    policy = HeuristicPolicy(infer_stalls=False)
    policy.act(scene(enemy(name, pose), room=room))
    assert not policy._asphodel_zones and not policy._wave_samples


def test_bone_followup_beyond_swing_reach_preserves_ordinary_action():
    policy = HeuristicPolicy(infer_stalls=False)
    unit = enemy("BloodlessNakedBerserker", SWING, x=-225)
    baseline = HeuristicPolicy(infer_stalls=False)
    ordinary = {key: value for key, value in unit.items() if key != "windup"}
    assert tuple(policy.act(scene(unit))) == tuple(baseline.act(scene(ordinary)))
