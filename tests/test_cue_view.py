"""No attack cue of an enemy the player cannot see reaches the policy (handoff 162)."""
import copy

import pytest

from agent.env.actions import ATTACK
from agent.env.camera_view import CueView, cue_in_view
from agent.env.lightning import cue_box
from agent.macro import planner
from agent.policy import HeuristicPolicy
from agent.policy.heuristic import _HYDRA_AIMED

INSIDE, SIDE, ABOVE = (800, 0), (1000, 0), (0, -500)


@pytest.fixture(autouse=True)
def no_terrain(monkeypatch):
    monkeypatch.setattr(planner, "load", lambda _: None)


def unit(x, y, ident=1, name="LightRanged", **fields):
    return {"id": ident, "name": name, "x": x, "y": y, "angle": 180, "hpFrac": 1, "los": True, **fields}


def pose(ago, name="Charge"):
    return {"kind": "pose", "name": name, "ago": ago}


def scene(*enemies, room="A_Combat01", frames=2, **fields):
    return {"room": {"name": room, "depth": 3, "combat": True}, "hero": {"x": 0, "y": 0, "angle": 0},
            "enemies": list(enemies), "elapsed_frames": frames, **fields}


def only(obs):
    return obs["enemies"][0]


@pytest.mark.parametrize("point,seen", [((910, 450), True), ((-910, -450), True), ((911, 0), False),
                                        ((0, 451), False), ((0, -451), False)])
def test_the_box_is_the_inset(point, seen):
    assert cue_in_view(cue_box({"x": 0, "y": 0}, None), point) is seen


@pytest.mark.parametrize("place", [SIDE, ABOVE])
def test_out_of_view_only_attack_cues_go(place):
    row = unit(*place, windup=pose(0.3), firedAgo=0.1, beamFiredAgo=0.1, leaping=True, storedAmmo=1, elite=True)
    obs = scene(row)
    before = copy.deepcopy(obs)
    seen = CueView().apply(obs, 0.1)
    assert only(seen) == {key: value for key, value in row.items()
                          if key not in ("windup", "firedAgo", "beamFiredAgo", "leaping")}
    assert obs == before  # the caller's observation is not edited


def test_a_frame_with_everything_in_view_is_passed_untouched():
    obs = scene(unit(*INSIDE, windup=pose(0.3), firedAgo=0.1), beams=[{"id": 1, "est": True, "x": 800, "y": 0,
                                                                      "estBearing": 180, "firedAt": 0.2}])
    assert CueView().apply(obs, 0.1) is obs


def test_without_a_hero_position_nothing_is_known_to_be_in_view():
    obs = scene(unit(*INSIDE, windup=pose(0.3))) | {"hero": {}}
    assert "windup" not in only(CueView().apply(obs, 0.1))


def test_a_pose_already_running_on_entry_counts_from_first_sight():
    view = CueView()
    view.apply(scene(unit(*SIDE, windup=pose(0.3))), 0.1)
    ages = [only(view.apply(scene(unit(*INSIDE, windup=pose(age))), 0.1))["windup"]["ago"] for age in (0.4, 0.5, 0.6)]
    assert ages == [0, 0.1, 0.2]
    # The next attack starts in view and keeps its own age.
    assert only(view.apply(scene(unit(*INSIDE, windup=pose(0.05))), 0.1))["windup"]["ago"] == 0.05


def test_a_pose_seen_before_keeps_its_age_after_a_gap():
    view = CueView()
    view.apply(scene(unit(*INSIDE, windup=pose(0.1))), 0.1)
    assert "windup" not in only(view.apply(scene(unit(*SIDE, windup=pose(0.2))), 0.1))
    assert only(view.apply(scene(unit(*INSIDE, windup=pose(0.3))), 0.1))["windup"]["ago"] == 0.3


def test_a_new_cast_of_the_same_pose_out_of_view_is_not_the_one_seen():
    view = CueView()
    view.apply(scene(unit(*INSIDE, windup=pose(0.5))), 0.1)
    view.apply(scene(unit(*SIDE, windup=pose(0.1))), 0.1)
    assert only(view.apply(scene(unit(*INSIDE, windup=pose(0.2))), 0.1))["windup"]["ago"] == 0
    # Also when one long gap hides that its age fell.
    view = CueView()
    view.apply(scene(unit(*INSIDE, windup=pose(0.1))), 0.1)
    view.apply(scene(unit(*SIDE, windup=pose(0.3))), 1.0)
    assert only(view.apply(scene(unit(*INSIDE, windup=pose(0.4))), 0.1))["windup"]["ago"] == 0


def test_an_enemy_that_appears_in_view_keeps_its_exported_age():
    view = CueView()
    view.apply(scene(), 0.1)
    assert only(view.apply(scene(unit(*INSIDE, windup=pose(0.2), firedAgo=0.1)), 0.1))["windup"]["ago"] == 0.2


def test_a_launch_counts_only_if_he_was_in_view_for_it():
    view = CueView()
    view.apply(scene(unit(*SIDE, firedAgo=0.05)), 0.1)
    for age in (0.15, 0.25):  # fired off screen, then walked in
        assert "firedAgo" not in only(view.apply(scene(unit(*INSIDE, firedAgo=age)), 0.1))
    assert only(view.apply(scene(unit(*INSIDE, firedAgo=0.02)), 0.1))["firedAgo"] == 0.02
    assert only(view.apply(scene(unit(*INSIDE, firedAgo=0.12)), 0.1))["firedAgo"] == 0.12
    assert "firedAgo" not in only(view.apply(scene(unit(*SIDE, firedAgo=0.22)), 0.1))


def test_a_launch_seen_before_keeps_its_age_after_a_gap():
    # Grok's review: stepping over the edge and back hid a shot he had seen.
    view = CueView()
    assert only(view.apply(scene(unit(*INSIDE, firedAgo=0.02)), 0.1))["firedAgo"] == 0.02
    assert "firedAgo" not in only(view.apply(scene(unit(*SIDE, firedAgo=0.12)), 0.1))
    assert only(view.apply(scene(unit(*INSIDE, firedAgo=0.22)), 0.1))["firedAgo"] == 0.22
    # A shot fired while he was out of view stays hidden, and so on return.
    assert "firedAgo" not in only(view.apply(scene(unit(*SIDE, firedAgo=0.05)), 0.1))
    assert "firedAgo" not in only(view.apply(scene(unit(*INSIDE, firedAgo=0.15)), 0.1))


def test_a_new_room_forgets_who_was_where():
    view = CueView()
    view.apply(scene(unit(*SIDE, windup=pose(0.3))), 0.1)
    obs = scene(unit(*INSIDE, windup=pose(0.4)), room="A_Combat02")
    assert view.apply(obs, 0.1) is obs


def test_an_estimated_beam_needs_a_sighting_and_then_lasts():
    def beam(x, age):
        return scene(unit(x, 0, name="HeavyRanged"),
                     beams=[{"id": 1, "est": True, "x": x, "y": 0, "estBearing": 180, "firedAt": age}])
    view = CueView()
    assert view.apply(beam(1000, 0.1), 0.1)["beams"] == []
    assert view.apply(beam(900, 0.2), 0.1)["beams"]
    assert view.apply(beam(1000, 0.3), 0.1)["beams"]  # he watched it fire
    assert view.apply(beam(1000, 0.05), 0.1)["beams"] == []  # the next one he did not
    drawn = scene(beams=[{"x": 2000, "y": 0, "angle": 0, "length": 100, "age": 0, "phase": "active"}])
    assert view.apply(drawn, 0.1) is drawn


def run(policy, *scenes):
    for obs in scenes:
        action = policy.act(obs)
    return action


def test_the_pose_clock_ignores_poses_out_of_view_and_survives_entry():
    policy = HeuristicPolicy(infer_stalls=False)
    before = policy.frame_seconds
    for index in range(8):  # ages that would calibrate 0.06 s a frame
        policy.act(scene(unit(*SIDE, windup=pose(0.12 * index))))
    assert not policy._pose_spans and not policy._frame_spans and policy.frame_seconds == before
    for index in range(8, 16):
        policy.act(scene(unit(*INSIDE, windup=pose(0.12 * index))))
    assert policy.frame_seconds == pytest.approx(0.06, abs=0.001)


def both(name, place_in, place_out, room, cue, attribute, warm=None, **fields):
    """The state a site keeps for the same attack in and out of view."""
    states = []
    for x, y in (place_in, place_out):
        policy = HeuristicPolicy(infer_stalls=False)
        policy.act(scene(unit(x, y, name=name, **fields, **(warm or {})), room=room))
        policy.act(scene(unit(x, y, name=name, **fields, **cue), room=room))
        states.append(getattr(policy, attribute))
    return states


def test_general_windup_reflex_needs_the_pose_in_view():
    bolt = "EnemyWretchCasterAttackCharge"
    reflexes = []
    for y in (-440, -460):
        policy = HeuristicPolicy(infer_stalls=False)
        policy.act(scene(unit(200, 0, 2, "Harpy", boss=True), unit(0, y, windup=pose(0.1, bolt)), room="A_Boss01"))
        reflexes.append((policy.reflex_movement, bool(policy._bolt_origins)))
    assert reflexes == [(True, True), (False, False)]


def test_a_finished_bolt_dodge_is_not_repeated_when_the_caster_was_out_of_view():
    # Claude's review: one decision out of view started the same dodge again.
    bolt = "EnemyWretchCasterAttackCharge"
    policy = HeuristicPolicy(infer_stalls=False)

    def at(x, y, age):
        obs = scene(unit(700, 0, 2, "Harpy", boss=True), unit(0, y, windup=pose(age, bolt)), room="A_Boss01")
        policy.act(obs | {"hero": {"x": x, "y": 0, "angle": 0}})
        return policy._bolt_origins.get((1, bolt))

    assert not at(0, -440, 0.1)[2]
    assert at(200, -440, 0.2)[2]  # 200 units off the line: done
    assert at(200, -460, 0.3)[2]
    assert at(200, -440, 0.4)[2]
    # The cast ends in view: its state goes, as before.
    policy.act(scene(unit(700, 0, 2, "Harpy", boss=True), unit(0, -440), room="A_Boss01"))
    assert not policy._bolt_origins


def test_a_hydra_pose_seen_late_is_not_taken_for_the_fan():
    # Its length from first sight is too short to tell the two dart attacks apart.
    policy = HeuristicPolicy(infer_stalls=False)

    def head(y, **cue):
        policy.act(scene(unit(0, y, name="HydraHeadImmortal", boss=True, **cue) | {"hpFrac": 0.9}, room="B_Boss01"))

    for tenth in range(20):
        head(-460 if tenth < 12 else -440, windup=pose(tenth / 10, "EnemyHydraRangedPreAttack"))
    head(-440, firedAgo=0.02)
    assert [dart.kind for dart in policy._hydra_darts] == [_HYDRA_AIMED]


def test_megaeras_beam_needs_the_pose_in_view():
    seen, unseen = both("Harpy", (0, -440), (0, -460), "A_Boss01", {"windup": pose(0.1, "FuryBeamCharge")},
                        "_meg_volley", boss=True)
    assert seen is not None and unseen is None


def test_hydra_darts_need_the_launch_in_view():
    seen, unseen = both("HydraHeadImmortal", (0, -440), (0, -460), "B_Boss01", {"firedAgo": 0.05}, "_hydra_darts",
                        warm={"windup": pose(1.5, "EnemyHydraRangedPreAttack")}, boss=True)
    assert seen and not unseen


@pytest.mark.parametrize("name,attribute", [("SpreadShotUnit", "_spread_shots"), ("BloodlessWaveFist", "_wave_shots")])
def test_spreader_and_wave_shots_need_the_launch_in_view(name, attribute):
    seen, unseen = both(name, (900, 0), (920, 0), "B_Combat02", {"firedAgo": 0.02}, attribute)
    assert len(seen) == 1 and not unseen


@pytest.mark.parametrize("room, attribute", [("A_Combat10", "_witch_flight"), ("A_Boss01", "_witch_bolts")])
@pytest.mark.parametrize("cue", [{"firedAgo": 0.05}, {"windup": pose(0.1, "EnemyWretchCasterAttackCharge")}])
def test_witch_bolts_need_the_launch_in_view(room, attribute, cue):
    if attribute == "_witch_bolts" and "windup" in cue:
        attribute = "_witch_volleys"
    seen, unseen = both("LightRangedElite", (0, -440), (0, -460), room, cue, attribute, boss="Boss" in room)
    if attribute == "_witch_flight":
        seen, unseen = seen._volleys, unseen._volleys
    assert len(seen) == 1 and not unseen


@pytest.mark.parametrize("name,attribute", [("SpreadShotUnit", "_spread_shots"), ("BloodlessWaveFist", "_wave_shots")])
def test_a_shot_seen_leaving_stays_after_the_shooter_goes_out_of_view(name, attribute):
    policy = HeuristicPolicy(infer_stalls=False)
    run(policy, scene(unit(900, 0, name=name), room="B_Combat02"),
        scene(unit(900, 0, name=name, firedAgo=0.02), room="B_Combat02"),
        scene(unit(950, 0, name=name, firedAgo=0.12), room="B_Combat02"))
    assert len(getattr(policy, attribute)) == 1


def test_an_enemy_out_of_view_is_still_a_target():
    policy = HeuristicPolicy(infer_stalls=False)
    move, button, _ = policy.act(scene(unit(1000, 0, windup=pose(0.2))))
    assert move and button != ATTACK  # its position is untouched: he walks to it


def test_a_trap_launch_counts_only_if_it_was_seen():
    view = CueView()

    def ago(x, age):
        return view.apply(scene(traps=[{"id": 9, "name": "GasTrapPassive", "x": x, "y": 0, "firedAgo": age}]),
                          0.1)["traps"][0].get("firedAgo")

    assert ago(1000, 0.1) is None
    assert ago(800, 0.2) is None   # came into view after it fired
    assert ago(800, 0.05) == 0.05  # a new launch in view
    assert ago(1000, 0.15) is None and ago(800, 0.25) == 0.25


def test_a_lit_fuse_is_known_from_when_it_was_seen():
    view = CueView()

    def lit(x):
        obs = scene(breakables=[{"id": 9, "name": "BlastCube", "x": x, "y": 0, "fusing": True}])
        before = copy.deepcopy(obs)
        row = view.apply(obs, 0.1)["breakables"][0]
        assert obs == before and row["name"] == "BlastCube"
        return row.get("fusing", False)

    assert not lit(1000)
    assert lit(800) and lit(1000)  # seen lit, then out of view: a player remembers it


def test_a_trap_that_fires_on_its_first_frame_in_view_started_unseen():
    view = CueView()
    view.apply(scene(traps=[{"id": 9, "name": "GasTrapPassive", "x": 1000, "y": 0}]), 0.1)
    row = {"id": 9, "name": "GasTrapPassive", "x": 800, "y": 0, "firedAgo": 0.05}
    assert "firedAgo" not in view.apply(scene(traps=[row]), 0.1)["traps"][0]


def test_rows_without_an_id_do_not_share_what_was_seen():
    def trap(x, age, **fields):
        return {"name": "GasTrapPassive", "x": x, "y": 0, "firedAgo": age, **fields}

    seen = CueView().apply(scene(traps=[trap(1000, 0.1), trap(800, 0.2)]), 0.1)["traps"]
    assert "firedAgo" not in seen[0] and seen[1]["firedAgo"] == 0.2
    fuse = {"name": "BlastCube", "y": 0, "fusing": True}
    view = CueView()
    view.apply(scene(breakables=[{**fuse, "x": 800}]), 0.1)
    assert "fusing" not in view.apply(scene(breakables=[{**fuse, "x": 1000}]), 0.1)["breakables"][0]
    # A trap and an enemy with the same id are two units.
    view = CueView()
    view.apply(scene(unit(1000, 0, ident=5), traps=[trap(800, 0.1, id=5)]), 0.1)
    assert view.lost_sight(5)


def test_a_fuse_lit_again_out_of_view_is_unknown():
    view = CueView()

    def lit(x, fusing):
        row = {"id": 9, "name": "BlastCube", "x": x, "y": 0, "fusing": fusing}
        return view.apply(scene(breakables=[row]), 0.1)["breakables"][0].get("fusing")

    assert lit(800, True)
    assert not lit(1000, False)
    assert lit(1000, True) is None


def test_a_mine_without_a_position_keeps_its_row():
    row = {"id": 9, "name": "BloodMine", "x": None, "y": None, "fusing": True}
    kept = {key: value for key, value in row.items() if key != "fusing"}
    assert CueView().apply(scene(breakables=[row]), 0.1)["breakables"] == [kept]
