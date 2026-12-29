"""Live scorecard sections on small synthetic logs (handoff 161)."""
import json

import pytest

from scripts.live_scorecard import (
    dash_presses,
    hydra_fights,
    hydra_verdict,
    miniboss_visits,
    old_choose_door,
    score,
    shop_scan,
    shop_verdict,
    dash_verdict,
)


def write_log(path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    return path


def obs_row(frame, room, *, depth=1, combat=True, hero=None, enemies=None, doors=None,
            pickups=None, damage=None, fires=None, shots=None, clock=None, screens=None):
    hero = {"x": 0, "y": 0, "hp": 100, "maxHp": 200, "money": 100, **(hero or {})}
    info = {
        "camera": {"time": clock if clock is not None else frame * 0.05},
        "heroDamage": damage or [],
        "heroFires": fires or [],
        "shots": shots or [],
    }
    obs = {
        "hero": hero,
        "room": {"name": room, "depth": depth, "combat": combat, "biome": "Asphodel"},
        "enemies": enemies or [],
        "doors": doors or [],
        "pickups": pickups or [],
        "screens": screens,
        "inRun": True,
    }
    return {"t": 1000 + frame * 0.05, "f": frame, "k": "obs", "d": {"obs": obs, "info": info}}


def test_150_counts_shadows_hits_and_hp(tmp_path):
    rows = []
    for step in range(6):
        enemies = [{"id": 7, "name": "CrusherUnitElite", "x": 10, "y": 0}]
        if step >= 2:
            enemies[0]["windup"] = {"name": "FallingCrusherShadow", "ago": 0.05 * (step - 2)}
        damage = []
        if step >= 4:
            damage = [{"t": 1.0, "weapon": "CrusherUnitTouchdownElite", "hpAfter": 84,
                       "hpLost": 16, "amount": 16}]
        rows.append(obs_row(step, "B_MiniBoss01", depth=20, enemies=enemies, damage=damage,
                            hero={"hp": 100 if step < 4 else 84}))
    rows.append(obs_row(10, "B_Shop01", depth=21, combat=False))
    (visit,) = miniboss_visits(write_log(tmp_path / "live.jsonl", rows))
    assert visit.shadows == 1
    assert visit.touchdown_hits == 1
    assert visit.touchdown_hp == 16
    assert visit.hp == 16


def test_150_no_visit_is_an_empty_sample(tmp_path):
    write_log(tmp_path / "live.jsonl", [obs_row(1, "A_Combat01", depth=2)])
    assert list(miniboss_visits(tmp_path / "live.jsonl")) == []


def test_152_section_reuses_megagorgon_metrics(tmp_path, capsys):
    rows = []
    for step in range(8):
        enemies = [{"id": 1, "name": "HitAndRunUnitElite", "x": 370, "y": 0, "angle": 190}]
        info_shots = []
        if step >= 2:
            enemies[0]["firedAgo"] = step * 0.05 - 0.1
            info_shots = [{"name": "FreezeShotNonHoming", "owner": 1, "x": 370, "y": 0,
                           "angle": 190, "age": 0.0 if step == 2 else 0.05}]
        rows.append(obs_row(step, "B_MiniBoss01", depth=20, enemies=enemies, shots=info_shots))
    rows.append(obs_row(20, "B_Shop01", depth=21, combat=False))
    log = write_log(tmp_path / "live.jsonl", rows)
    score([log], runs_root=tmp_path / "runs")
    out = capsys.readouterr().out
    assert "== 152 Megagorgon petrifying shots ==" in out
    assert "sample: 1 visits" in out
    assert "figures only, no verdict" in out


def _door_obs(hp, money, shop_xy=(10, 0), other_xy=(0, 10)):
    return {
        "hero": {"x": 0, "y": 0, "hp": hp, "maxHp": 200, "money": money, "lastStands": 1},
        "room": {"name": "A_Combat20", "depth": 12, "biome": "Tartarus"},
        "doors": [
            {"reward": "Shop", "lit": True, "x": shop_xy[0], "y": shop_xy[1]},
            {"reward": "Boon", "lit": True, "x": other_xy[0], "y": other_xy[1]},
        ],
    }


def test_156_old_rule_keeps_the_shop_at_38():
    obs = _door_obs(40, 220)  # 20% health, 220 Obols: new rule takes the shop
    from agent.macro.rules import choose_door
    assert choose_door(obs)["reward"] == "Shop"
    assert old_choose_door(obs)["reward"] == "Boon"


def test_156_records_a_changed_shop_visit(tmp_path):
    rows = [
        obs_row(1, "A_Combat20", depth=12, combat=False, hero={"hp": 40, "maxHp": 200, "money": 220},
                doors=_door_obs(40, 220)["doors"]),
        obs_row(2, "A_Shop01", depth=13, combat=False, hero={"hp": 40, "maxHp": 200, "money": 220},
                pickups=[{"id": 1, "name": "RoomRewardHealDrop", "ware": True}]),
        obs_row(3, "A_Shop01", depth=13, combat=False, hero={"hp": 80, "maxHp": 200, "money": 170},
                pickups=[]),
        obs_row(4, "A_Boss01", depth=14, combat=True, hero={"hp": 80, "maxHp": 200, "money": 170}),
    ]
    exits, visits = shop_scan(write_log(tmp_path / "live.jsonl", rows))
    assert exits[0].old_reward == "Boon"
    (visit,) = visits
    assert visit.old_would_skip
    assert visit.kind == "ordinary"
    assert visit.hp_gain == 40
    assert visit.obols_spent == 50
    assert "RoomRewardHealDrop" in visit.bought
    assert visit.given_up == "Boon"
    assert visit.next_boss == "A_Boss01"
    assert visit.stocked
    assert visit.caused_by_156
    assert exits[0].new_reward == "Shop"


def test_156_same_door_under_both_rules_is_not_counted(tmp_path):
    # 39 Obols: 156 does not raise the shop, so a shop entry was not caused by it.
    doors = [
        {"reward": "Shop", "lit": True, "x": 10, "y": 0},
        {"reward": "StackUpgrade", "lit": True, "x": 0, "y": 10},
    ]
    rows = [
        obs_row(1, "A_Combat24", depth=12, combat=False, hero={"hp": 124, "maxHp": 200, "money": 39},
                doors=doors),
        obs_row(2, "A_PreBoss01", depth=13, combat=False, hero={"hp": 127, "maxHp": 200, "money": 39},
                pickups=[{"id": 1, "name": "AthenaUpgrade", "ware": True}]),
        obs_row(3, "A_Boss01", depth=14, combat=True),
    ]
    _, visits = shop_scan(write_log(tmp_path / "live.jsonl", rows))
    assert visits[0].stocked
    assert not visits[0].caused_by_156
    assert shop_verdict(visits, "pre-boss").startswith("not enough data")


def test_156_hidden_hud_uses_the_last_readable_frame(tmp_path):
    doors = _door_obs(40, 220)["doors"]
    hidden = obs_row(2, "A_Combat20", depth=12, combat=False, doors=doors)
    hidden["d"]["obs"]["hud"] = False
    hidden["d"]["obs"]["hero"] = {"x": 0, "y": 0}
    rows = [
        obs_row(1, "A_Combat20", depth=12, combat=False, hero={"hp": 40, "maxHp": 200, "money": 220},
                doors=doors),
        hidden,
        obs_row(3, "A_Shop01", depth=13, combat=False, hero={"hp": 40, "maxHp": 200, "money": 220},
                pickups=[{"id": 1, "name": "RoomRewardHealDrop", "ware": True}]),
        obs_row(4, "A_Boss01", depth=14, combat=True),
    ]
    exits, visits = shop_scan(write_log(tmp_path / "live.jsonl", rows))
    assert exits[0].score_frame == 1
    assert exits[0].new_reward == "Shop" and exits[0].old_reward == "Boon"
    assert visits[0].caused_by_156


@pytest.mark.parametrize("hp, money, by_333", [(40, 220, False), (80, 60, True)])
def test_the_visits_of_333_stay_out_of_156s_verdict(tmp_path, hp, money, by_333):
    rows = [
        obs_row(1, "A_Combat20", depth=9, combat=False, hero={"hp": hp, "maxHp": 200, "money": money},
                doors=_door_obs(hp, money)["doors"]),
        obs_row(2, "A_Shop01", depth=10, combat=False, hero={"hp": hp, "maxHp": 200, "money": money},
                pickups=[{"id": 1, "name": "RoomRewardHealDrop", "ware": True}]),
        obs_row(3, "A_Combat01", depth=11, combat=True),
    ]
    _, visits = shop_scan(write_log(tmp_path / "live.jsonl", rows))
    assert (visits[0].caused_by_156, visits[0].caused_by_333) == (not by_333, by_333)


def test_156_no_readable_hud_is_undecided(tmp_path):
    doors = _door_obs(40, 220)["doors"]
    hidden = obs_row(1, "A_Combat20", depth=12, combat=False, doors=doors)
    hidden["d"]["obs"]["hud"] = False
    hidden["d"]["obs"]["hero"] = {"x": 0, "y": 0}
    rows = [
        hidden,
        obs_row(2, "A_Shop01", depth=13, combat=False, hero={"hp": 40, "maxHp": 200, "money": 220},
                pickups=[{"id": 1, "name": "RoomRewardHealDrop", "ware": True}]),
    ]
    exits, visits = shop_scan(write_log(tmp_path / "live.jsonl", rows))
    assert exits[0].decided is False
    assert visits[0].undecided
    assert not visits[0].caused_by_156


def test_156_shop_bonus_matches_door_score():
    from agent.macro.rules import door_score
    from scripts.live_scorecard import OLD_SHOP_SCORE, _shop_bonus

    shop = {"reward": "Shop", "lit": True, "x": 0, "y": 0}
    cases = [
        (60, 200, 50, 99),    # 30% and 50 Obols
        (61, 200, 50, 92),    # just over 30% (333)
        (91, 200, 50, 38),    # just over 45%
        (60, 200, 49, 38),    # 49 Obols
        (90, 200, 200, 96),   # 45% and 200 Obols
        (91, 200, 200, 38),   # just over 45%, in Tartarus
        (90, 200, 199, 92),   # 199 Obols (333)
        (180, 200, 400, 38),  # healthy
    ]
    for hp, max_hp, money, expected in cases:
        obs = {"hero": {"hp": hp, "maxHp": max_hp, "money": money}, "room": {"biome": "Tartarus"}}
        assert door_score(shop, obs) == expected
        assert door_score(shop, obs) == OLD_SHOP_SCORE + _shop_bonus(obs)
    for hp, money, expected in [(120, 200, 76), (121, 200, 38), (120, 199, 38)]:
        obs = {"hero": {"hp": hp, "maxHp": 200, "money": money}, "room": {"biome": "Elysium"}}
        assert door_score(shop, obs) == expected == OLD_SHOP_SCORE + _shop_bonus(obs)


def test_156_preboss_without_a_shop_is_not_a_shop_visit(tmp_path):
    rows = [
        obs_row(1, "A_Combat17", depth=12, combat=False, hero={"hp": 40, "maxHp": 200, "money": 220},
                doors=_door_obs(40, 220)["doors"]),
        obs_row(2, "A_PreBoss01", depth=13, combat=False, hero={"hp": 40, "maxHp": 200, "money": 220},
                pickups=[{"id": 1, "name": "StackUpgrade", "kind": "loot"}]),
        obs_row(3, "A_Boss01", depth=14, combat=True),
    ]
    _, visits = shop_scan(write_log(tmp_path / "live.jsonl", rows))
    assert visits[0].stocked is False
    assert shop_verdict(visits, "pre-boss").startswith("not enough data")


def test_156_too_little_data_and_revert():
    class V:
        def __init__(self, gain, kind="ordinary"):
            self.kind = kind
            self.old_would_skip = True
            self.caused_by_156 = True
            self.stocked = True
            self.hp_gain = gain

    assert shop_verdict([V(40)] * 3, "ordinary").startswith("not enough data")
    assert shop_verdict([V(10)] * 8, "ordinary").startswith("revert")
    assert shop_verdict([V(40)] * 8, "ordinary").startswith("keep")


def test_157_counts_main_head_launches_and_hits(tmp_path):
    rows = []
    for step in range(6):
        shots = []
        damage = []
        fires = [{"t": 0.1, "weapon": "SwordWeapon", "id": 1}]
        if step >= 1:
            shots = [{"name": "HydraDart", "owner": 9, "x": 1, "y": 2, "angle": 0,
                      "age": 0.0 if step == 1 else 0.05 * (step - 1)}]
        if step >= 3:
            damage = [{"t": 0.2, "weapon": "HydraDart", "attacker": "HydraHeadImmortal",
                       "hpAfter": 93, "hpLost": 7, "amount": 7}]
        rows.append(obs_row(
            step, "B_Boss01", depth=24,
            enemies=[{"id": 9, "name": "HydraHeadImmortal", "hpFrac": 0.8}],
            shots=shots, damage=damage, fires=fires, clock=step * 0.05,
            hero={"hp": 100 if step < 3 else 93}))
    rows.append(obs_row(10, "B_PostBoss01", depth=25, combat=False))
    (fight,) = hydra_fights(write_log(tmp_path / "live.jsonl", rows))
    assert fight.main_launches == 1
    assert fight.main_hits == 1
    assert fight.raw_hp == 7
    assert fight.variant == "HydraHeadImmortal"


def test_157_lavamaker_fight_has_no_main_head_launches(tmp_path):
    rows = [
        obs_row(step, "B_Boss01", depth=24,
                enemies=[{"id": 3, "name": "HydraHeadImmortalLavamaker", "hpFrac": 0.5}],
                clock=step * 0.05)
        for step in range(4)
    ]
    rows.append(obs_row(10, "B_PostBoss01", depth=25, combat=False))
    (fight,) = hydra_fights(write_log(tmp_path / "live.jsonl", rows))
    assert fight.variant == "HydraHeadImmortalLavamaker"
    assert fight.main_launches == 0
    lines = hydra_verdict([fight, fight, fight], [], None, None)
    assert any("0 with any main-head HydraDart launches" in line for line in lines)
    assert any("need 3 and 100" in line for line in lines)
    lines = hydra_verdict([fight], [], None, None)
    assert any(line.startswith("verdict: not enough data") for line in lines)


def test_157_unfired_share_can_revert():
    class F:
        main_launches = 120
        main_hits = 10
        seconds = 60
        raw_hp = 70
        sword_fires = 80

    class P:
        def __init__(self, fired):
            self.room = "B_Boss01"
            self.fired = fired
            self.clock_only = False
            self.lava_after = False
            self.slam_roar_after = False

    presses = [P(True)] * 18 + [P(False)] * 2
    lines = hydra_verdict([F(), F(), F()], presses, 20.0, 80.0)
    assert any(line.startswith("verdict: revert") for line in lines)


def test_158_clock_only_press_and_missing_geometry(tmp_path):
    rows = []
    inputs = []
    # First dash at frame 1, second at frame 4: 0.15 s later, 3 decisions, not clock-only.
    # Third at frame 22: 0.90 s after the second, 18 frames = 9 obs but we count actions.
    frames_dash = {1, 4, 22}
    for step in range(1, 30):
        rows.append(obs_row(step, "B_Combat01", depth=17, clock=step * 0.05,
                            fires=[{"t": 0.06, "weapon": "RushWeapon", "id": 1}] if step >= 2 else []))
        buttons = ["dash"] if step in frames_dash else []
        inputs.append({"event": "action", "frame": step, "buttons": buttons, "movement": "right"})
    log = write_log(tmp_path / "live.jsonl", rows)
    presses, _ = dash_presses(log, inputs)
    clocks = [press.clock_only for press in presses]
    assert clocks[0] is False
    # 22 * 0.05 - 4 * 0.05 = 0.90 s, decisions from frame 4 to 22 = 18 >= 8, so not clock-only
    assert abs(presses[2].seconds_since - 0.9) < 1e-9
    # Make a clock-only case: dash, then 3 more decisions spanning 0.90 s
    rows = [obs_row(step, "B_Combat01", depth=17, clock=step * 0.3) for step in range(1, 8)]
    inputs = []
    for step in range(1, 8):
        buttons = ["dash"] if step in (1, 5) else []
        inputs.append({"event": "action", "frame": step, "buttons": buttons})
    presses, _ = dash_presses(write_log(tmp_path / "slow.jsonl", rows), inputs)
    assert presses[1].seconds_since >= 0.85
    assert presses[1].decisions_since < 8
    assert presses[1].clock_only


def test_158_too_little_data():
    lines = dash_verdict([], 1, 0, 0, 10.0, 50.0, None, None)
    assert any("not enough data" in line for line in lines)


def test_lava_polygon_overlap_does_not_revert(tmp_path):
    rows = []
    inputs = []
    for step in range(1, 25):
        rows.append(obs_row(step, "B_Combat01", depth=17, clock=step * 0.3, hero={"lava": False, "x": 10, "y": 10}))
        inputs.append({"event": "action", "frame": step, "buttons": ["dash"] if step % 2 else []})
    presses, _ = dash_presses(write_log(tmp_path / "live.jsonl", rows), inputs)
    assert len(presses) >= 12
    assert not any(press.lava_after for press in presses)
    for press in presses:
        press.clock_only = True
        press.combat = True
        press.room = "B_Combat01"
    lines = dash_verdict(presses, 3, 3, 3, 10.0, 50.0, 10.0, 50.0)
    assert not any(line.startswith("verdict: revert") for line in lines)


def test_scorecard_prints_one_section_per_fix(tmp_path, capsys):
    log = write_log(tmp_path / "live.jsonl", [obs_row(1, "A_Combat01", depth=2)])
    score([log], runs_root=tmp_path / "empty-runs")
    out = capsys.readouterr().out
    for title in ("150", "152", "156", "157", "158"):
        assert f"== {title} " in out


def test_157_counts_hydradart_only(tmp_path):
    rows = []
    for step in range(4):
        shots = []
        if step == 1:
            shots = [
                {"name": "HydraDart", "owner": 9, "x": 1, "y": 2, "angle": 0, "age": 0.0},
                {"name": "HydraDartVolley", "owner": 9, "x": 3, "y": 4, "angle": 10, "age": 0.0},
            ]
        rows.append(obs_row(step, "B_Boss01", depth=24,
                            enemies=[{"id": 9, "name": "HydraHeadImmortal", "hpFrac": 0.8}],
                            shots=shots, clock=step * 0.05))
    rows.append(obs_row(10, "B_PostBoss01", depth=25, combat=False))
    (fight,) = hydra_fights(write_log(tmp_path / "live.jsonl", rows))
    assert fight.main_launches == 1


def test_157_no_automatic_keep_without_presses():
    class F:
        main_launches = 40
        main_hits = 0
        seconds = 60
        raw_hp = 10
        sword_fires = 50
        hits_by_phase = {"open": 0, "mid": 0, "last": 0}

    lines = hydra_verdict([F(), F(), F()], [], 20.0, 50.0)
    assert not any(line.startswith("verdict: keep") for line in lines)
    assert any("numeric limits met, lead to check" in line for line in lines)
    assert any("dash presses were not read" in line for line in lines)


def test_158_no_automatic_keep_on_a_full_fixture():
    class P:
        clock_only = True
        room = "B_Combat01"
        combat = True
        fired = True
        lava_after = False
        swing_after = False

    lines = dash_verdict([P() for _ in range(20)], 3, 3, 3, 10.0, 50.0, 10.0, 50.0)
    assert not any(line.startswith("verdict: keep") for line in lines)
    assert any("numeric limits met, lead to check" in line for line in lines)
    assert any("clock-only candidates" in line for line in lines)


def test_158_traversal_needs_asphodel_combat(tmp_path):
    from scripts.live_scorecard import asphodel_combat
    rows = [
        obs_row(1, "A_Combat01", depth=2, combat=True, damage=[{"t": 0.1, "weapon": "Punch", "hpAfter": 90, "hpLost": 10}]),
        obs_row(2, "B_Combat01", depth=16, combat=False),
        obs_row(3, "B_Combat01", depth=16, combat=True,
                damage=[{"t": 0.2, "weapon": "Punch", "hpAfter": 80, "hpLost": 10}],
                fires=[{"t": 0.2, "weapon": "SwordWeapon", "id": 1}], clock=1.0),
        obs_row(4, "B_Combat01", depth=16, combat=True, clock=1.5),
        obs_row(5, "C_Combat01", depth=28, combat=True,
                damage=[{"t": 0.3, "weapon": "Punch", "hpAfter": 70, "hpLost": 10}], clock=2.0),
    ]
    entries, completed, qualified, seconds, hp, swords = asphodel_combat(write_log(tmp_path / "live.jsonl", rows))
    assert entries == 1
    assert completed == 0
    assert qualified == 0
    assert hp == 10
    assert swords == 1
    assert seconds == 0.5


def test_158_clock_only_candidates_are_labelled():
    lines = dash_verdict([], 0, 0, 0, None, None, None, None)
    assert any("clock-only candidates" in line for line in lines)
    assert any("navigator dash looks the same" in line for line in lines)


def test_fire_matching_and_unknown_and_lava_start(tmp_path):
    rows = []
    inputs = []
    for step in range(1, 6):
        fires = []
        if step >= 3:
            fires = [{"t": 0.12, "weapon": "RushWeapon", "id": 1}]
        hero = {"lava": step == 1}
        rows.append(obs_row(step, "B_Combat01", depth=17, clock=step * 0.05, fires=fires, hero=hero))
        inputs.append({"event": "action", "frame": step, "buttons": ["dash"] if step in (1, 2) else []})
    # two presses, one fire: only one press can claim it
    presses, _ = dash_presses(write_log(tmp_path / "live.jsonl", rows), inputs)
    assert sum(1 for press in presses if press.fired) == 1
    assert presses[0].started_in_lava
    assert presses[0].lava_after is False

    # a press at the end of the log stays unknown
    rows = [obs_row(1, "B_Combat01", depth=17, clock=0.05)]
    inputs = [{"event": "action", "frame": 1, "buttons": ["dash"]}]
    presses, _ = dash_presses(write_log(tmp_path / "end.jsonl", rows), inputs)
    assert presses[0].fired is None

    # the same input on both sides of a hello counts once
    rows = [
        obs_row(1, "B_Combat01", depth=17, clock=0.05),
        {"t": 1000.1, "f": 1, "k": "hello", "d": {}},
        obs_row(1, "B_Combat01", depth=17, clock=0.05),
    ]
    # write_log only writes dict rows; hello must be in the file for observations()
    path = tmp_path / "hello.jsonl"
    path.write_text("".join(json.dumps(row) + "\n" for row in [
        obs_row(1, "B_Combat01", depth=17, clock=0.05),
        {"t": 1000.06, "f": 0, "k": "hello", "d": {}},
        obs_row(1, "B_Combat01", depth=17, clock=0.10),
    ]))
    inputs = [{"event": "action", "frame": 1, "buttons": ["dash"], "time": "1970-01-01T00:16:40.050000+00:00"}]
    # wall-time filter may drop the input; count by frame uniqueness instead
    inputs = [{"event": "action", "frame": 1, "buttons": ["dash"]}]
    presses, _ = dash_presses(path, inputs)
    assert len(presses) == 1


def test_provenance_reads_code_tar(tmp_path):
    import io
    import tarfile
    from scripts.live_scorecard import run_has_fix

    run = tmp_path / "run"
    run.mkdir()
    archive = run / "code.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        data = b"def _protective_dash_ready(self):\n    return True\n"
        info = tarfile.TarInfo("agent/policy/heuristic.py")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    assert run_has_fix(run, "158") is True
    assert run_has_fix(run, "150") is False
    assert run_has_fix(tmp_path / "missing", "158") is None


def test_156_stale_exit_is_not_reused(tmp_path):
    doors = _door_obs(40, 220)["doors"]
    rows = [
        obs_row(1, "A_Combat20", depth=12, combat=False, hero={"hp": 40, "maxHp": 200, "money": 220},
                doors=doors),
        obs_row(2, "A_Combat16", depth=13, combat=True, hero={"hp": 40, "maxHp": 200, "money": 220}),
        obs_row(3, "A_Shop01", depth=14, combat=False, hero={"hp": 40, "maxHp": 200, "money": 220},
                pickups=[{"id": 1, "name": "RoomRewardHealDrop", "ware": True}]),
    ]
    _, visits = shop_scan(write_log(tmp_path / "live.jsonl", rows))
    assert not visits[0].caused_by_156


def test_156_boss_result_stays_in_the_same_attempt():
    from scripts.live_scorecard import attach_boss_results, ShopVisit
    visit = ShopVisit("live", "A_Shop01", 10, 1, "ordinary", attempt=1)
    visit.next_boss = "A_Boss01"
    episodes = [
        {"room": "A_Shop01", "depth": 10, "outcome": "cleared"},
        {"room": "A_Boss01", "depth": 14, "outcome": "dead"},
        {"room": "A_Combat01", "depth": 2, "outcome": "cleared"},
        {"room": "A_Shop01", "depth": 10, "outcome": "cleared"},
        {"room": "A_Combat16", "depth": 11, "outcome": "cleared"},
        {"room": "A_Boss01", "depth": 14, "outcome": "cleared"},
    ]
    attach_boss_results([visit], episodes)
    assert visit.next_boss == "A_Boss01 cleared"
    assert visit.next_fight == "A_Combat16 cleared"


def test_runs_for_matches_bridge_log(tmp_path):
    from scripts.live_scorecard import runs_for
    log = tmp_path / "live083.jsonl"
    log.write_text("")
    runs = tmp_path / "runs"
    for name in ("a-live083", "b-live083b", "c-other"):
        folder = runs / name
        folder.mkdir(parents=True)
        bridge = str(log if "083" in name else tmp_path / "other.jsonl")
        (folder / "meta.json").write_text(json.dumps({"bridge_log": bridge}))
    found = runs_for(log, runs)
    assert [path.name for path in found] == ["a-live083", "b-live083b"]


def test_156_baseline_hides_verdicts(tmp_path, capsys):
    log = write_log(tmp_path / "live.jsonl", [obs_row(1, "A_Combat01", depth=2)])
    score([log], runs_root=tmp_path / "runs")
    out = capsys.readouterr().out
    section = out.split("== 156 shop doors ==")[1].split("== 157")[0]
    assert not any(line.startswith("verdict") for line in section.splitlines())
    assert "figures only, no verdict" in section


def test_157_one_unfired_of_four_does_not_revert():
    class F:
        main_launches = 40
        main_hits = 0
        seconds = 60
        raw_hp = 10
        sword_fires = 50
        hits_by_phase = {}

    class P:
        def __init__(self, fired):
            self.room = "B_Boss01"
            self.fired = fired
            self.clock_only = False
            self.lava_after = False

    presses = [P(True)] * 3 + [P(False)]
    lines = hydra_verdict([F(), F(), F()], presses, 20.0, 50.0)
    assert not any(line.startswith("verdict: revert") for line in lines)


def test_157_only_dart_fights_count_toward_three():
    class F:
        def __init__(self, launches):
            self.main_launches = launches
            self.main_hits = 0
            self.seconds = 60
            self.raw_hp = 10
            self.sword_fires = 50
            self.hits_by_phase = {}

    lines = hydra_verdict([F(40), F(40), F(0)], [], 20.0, 50.0)
    assert any("2 fights with HydraDart launches" in line for line in lines)


def test_158_completed_traversal_and_three_rooms(tmp_path):
    from scripts.live_scorecard import asphodel_combat
    rows = []
    frame = 1
    for depth, room in ((16, "B_Combat01"), (17, "B_Combat02"), (18, "B_Combat03"), (24, "B_Boss01")):
        rows.append(obs_row(frame, room, depth=depth, combat=True, clock=frame * 0.05))
        frame += 1
    rows.append(obs_row(frame, "C_Combat01", depth=28, combat=True))
    entries, completed, qualified, *_ = asphodel_combat(write_log(tmp_path / "live.jsonl", rows))
    assert (entries, completed, qualified) == (1, 1, 1)


def test_hello_does_not_start_a_new_attempt(tmp_path):
    rows = [
        obs_row(1, "A_Combat20", depth=12, combat=False, hero={"hp": 40, "maxHp": 200, "money": 220},
                doors=_door_obs(40, 220)["doors"]),
        {"t": 1000.1, "f": 2, "k": "hello", "d": {}},
        obs_row(3, "A_Shop01", depth=13, combat=False, hero={"hp": 40, "maxHp": 200, "money": 220},
                pickups=[{"id": 1, "name": "RoomRewardHealDrop", "ware": True}]),
    ]
    path = tmp_path / "live.jsonl"
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    _, visits = shop_scan(path)
    assert visits[0].attempt == 0


def test_separate_baseline_options_exist():
    from scripts import live_scorecard
    text = str(__import__("inspect").signature(live_scorecard.score))
    assert "baseline_157_sword" in text
    assert "baseline_158_sword" in text
