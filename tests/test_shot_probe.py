"""Probe 163 logging stays in info, and the report script on synthetic logs."""
import json
import math
from pathlib import Path

import numpy as np
import pytest

lupa52 = pytest.importorskip("lupa.lua52")
from agent.bridge import parse_line
from agent.policy import HeuristicPolicy
from scripts.shot_probe_report import WEAPONS, analyse, choose_fan
from tests.test_bridge_mod import STUBS, run_one_tick

MOD = Path(__file__).resolve().parents[1] / "mod" / "AgentBridge.lua"


@pytest.fixture
def lua(tmp_path):
    rt = lupa52.LuaRuntime(unpack_returned_tuples=True)
    rt.execute(STUBS)
    rt.execute("""
      function OnProjectileReflect(t) reflectHooks = reflectHooks or {}; reflectHooks[#reflectHooks + 1] = t[1] end
      function ProjectileExists(a) return projectileExists == true end
      function GetIdsByType(a) return idsByType or {} end
      function GetIds(a) return idsByGroup and idsByGroup[a.Name] or {} end
      function GetName(a) getNameCalls = (getNameCalls or 0) + 1; return names and names[a.Id] end
      getNameCalls = 0
      projectileExists = true
    """)
    src = MOD.read_text().replace(
        '"@@AGENT_RUNTIME@@/cmd.lua"', json.dumps(str(tmp_path / "cmd.lua")))
    rt.execute(src)
    return rt


def snapshot(lua):
    return lua.eval("AgentBridge.Snapshot()")


def fire_enemy(lua, weapon="LightRangedWeapon", projectile="LightRangedWeapon", volley=3):
    lua.execute(
        "for _, h in ipairs(firedHooks) do h({ OwnerTable = ActiveEnemies[7], name = %s, "
        "ProjectileName = %s, Volley = %d }) end"
        % (json.dumps(weapon), json.dumps(projectile), volley)
    )


def kill_shot(lua, **fields):
    payload = {
        "name": "LightRangedWeapon",
        "WeaponName": "LightRangedWeapon",
        "ProjectileVolley": 3,
        "FireIndex": 0,
        "LocationX": 40,
        "LocationY": 50,
        "Angle": 0,
        "IsDeflected": False,
        "triggeredById": 1,
        "AttackerTable": None,
    }
    payload.update(fields)
    lua.execute("deathArgs = " + lua_table(payload))
    lua.execute("deathArgs.AttackerTable = ActiveEnemies[7]")
    lua.execute("for _, h in ipairs(projectileDeathHooks) do h(deathArgs) end")


def lua_table(payload):
    parts = []
    for key, value in payload.items():
        if value is None:
            continue
        if isinstance(value, bool):
            encoded = "true" if value else "false"
        elif isinstance(value, str):
            encoded = json.dumps(value)
        else:
            encoded = str(value)
        parts.append(f"{key} = {encoded}")
    return "{ " + ", ".join(parts) + " }"


def obs_plain(value):
    if hasattr(value, "items"):
        items = list(value.items())
        keys = [k for k, _ in items]
        if keys and all(isinstance(k, int) for k in keys) and sorted(keys) == list(range(1, len(keys) + 1)):
            ordered = [None] * len(keys)
            for k, v in items:
                ordered[k - 1] = obs_plain(v)
            return ordered
        return {str(k): obs_plain(v) for k, v in items}
    return value


def test_probe_rows_stay_out_of_obs(lua):
    lua.execute("""
      ActiveEnemies[7].ObjectId = 7
      ActiveEnemies[7].Name = "LightRanged"
      locs[7] = { X = 100, Y = 0 }
      locs[1] = { X = 0, Y = 0 }
      _worldTime = 1
    """)
    run_one_tick(lua)
    fire_enemy(lua)
    kill_shot(lua)
    obs, info = snapshot(lua)
    dumped_obs = json.dumps(obs_plain(obs))
    assert "probe163" not in dumped_obs
    assert obs.probe163 is None
    assert info.probe163 is not None
    assert info.probe163.on is True
    assert len(list(info.probe163.launches.values())) == 1
    assert len(list(info.probe163.deaths.values())) == 1
    launch = info.probe163.launches[1]
    assert launch.weapon == "LightRangedWeapon" and launch.owner == 7
    death = info.probe163.deaths[1]
    assert death.onHero is True and death.fireIndex == 0


def test_policy_actions_ignore_probe163(lua):
    lua.execute("ActiveEnemies[7].ObjectId = 7; locs[7] = { X = 80, Y = 0 }; _worldTime = 2")
    run_one_tick(lua)
    fire_enemy(lua)
    obs, info = snapshot(lua)
    visible = obs_plain(obs)
    policy = HeuristicPolicy()
    without = policy.act(visible)
    leaked = dict(visible)
    leaked["probe163"] = obs_plain(info.probe163)
    leaked["info"] = {"probe163": obs_plain(info.probe163)}
    again = HeuristicPolicy().act(visible)
    with_probe = HeuristicPolicy().act(leaked)
    np.testing.assert_array_equal(without, again)
    np.testing.assert_array_equal(without, with_probe)


def test_switch_off_leaves_bridge_output_unchanged(lua):
    lua.execute("ActiveEnemies[7].ObjectId = 7; locs[7] = { X = 4, Y = 5 }; _worldTime = 3")
    run_one_tick(lua)
    fire_enemy(lua, weapon="W", projectile="BoneShot", volley=1)
    lua.execute("AgentBridge.Probe163Enabled = false")
    obs_off, info_off = snapshot(lua)
    lua.execute("AgentBridge.Probe163Enabled = true")
    obs_on, info_on = snapshot(lua)
    assert info_off.probe163 is None
    assert info_on.probe163 is not None
    assert obs_plain(obs_off) == obs_plain(obs_on)
    info_on_plain = obs_plain(info_on)
    info_on_plain.pop("probe163")
    assert obs_plain(info_off) == info_on_plain


def test_probe_error_does_not_break_snapshot_or_handlers(lua):
    lua.execute("""
      ActiveEnemies[7].ObjectId = 7
      locs[7] = { X = 4, Y = 5 }
      _worldTime = 4
    """)
    run_one_tick(lua)
    lua.execute("""
      AgentBridge.Probe163OnFire = function() error("probe fire") end
      AgentBridge.Probe163OnDeath = function() error("probe death") end
      AgentBridge.Probe163Snapshot = function() error("probe snapshot") end
    """)
    fire_enemy(lua, weapon="W", projectile="BoneShot", volley=1)
    kill_shot(lua, name="BoneShot", WeaponName="W", ProjectileVolley=1)
    obs, info = snapshot(lua)
    assert obs.enemies[1].firedAgo is not None
    assert info.shots[1].name == "BoneShot"
    assert info.probe163.error is not None


def test_part_a_records_empty_id_lists_and_arg_keys(lua):
    lua.execute("""
      ActiveEnemies[7].ObjectId = 7
      ActiveEnemies[7].Name = "LightRanged"
      locs[7] = { X = 30, Y = 0 }
      _worldTime = 10
    """)
    run_one_tick(lua)
    fire_enemy(lua)
    lua.execute("_worldTime = 10.2")
    ids = None
    for _ in range(6):
        _, info = snapshot(lua)
        if info.probe163.ids is not None:
            ids = info.probe163.ids
    assert ids is not None
    assert ids.exists is True
    assert list(ids.byType.values()) == []
    assert ids.volleyIsId is False
    lua.execute("""
      for _, h in ipairs(firedHooks) do
        h({ OwnerTable = CurrentRun.Hero, name = "RushWeapon", NearbyDangerId = 99, Volley = 1 })
      end
    """)
    _, info = snapshot(lua)
    assert info.probe163.dashes[1].nearbyDangerId == 99
    keys = info.probe163["keys"]["fireEnemy"]
    names = sorted(item.k for item in keys.values())
    assert "OwnerTable" in names and "name" in names
    hero_keys = info.probe163["keys"]["fireHero"]
    assert hero_keys is not None


def _write_log(path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))


def _obs_row(t, world, hero, probe, frame=1):
    return {
        "t": t, "k": "obs", "f": frame,
        "d": {
            "obs": {"hero": {"x": hero[0], "y": hero[1]}, "room": {"name": "A_Combat01"}},
            "info": {
                "camera": {"zoom": 1.0, "width": 1920, "height": 1080,
                           "trackingPlayer": True, "heroId": 1},
                "probe163": probe,
            },
        },
    }


def test_report_dedupes_repeats_and_flags_missing_overflow_and_unmatched(tmp_path):
    launch = {"seq": 1, "t": 1.0, "weapon": "LightRangedWeapon", "projectile": "LightRangedWeapon",
              "volley": 4, "owner": 7, "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 400.0, "heroY": 0.0}
    death = {"seq": 1, "t": 1.5, "weapon": "LightRangedWeapon", "name": "LightRangedWeapon",
             "volley": 4, "fireIndex": 0, "owner": 7, "x": 55 + 570 * 1.5, "y": 0.0,
             "onHero": False}
    unmatched_death = {"seq": 2, "t": 9.0, "weapon": "LightRangedWeapon", "name": "LightRangedWeapon",
                       "volley": 99, "fireIndex": 0, "owner": 8, "x": 1.0, "y": 1.0, "onHero": False}
    probe = {
        "on": True, "worldT": 1.5, "launches": [launch], "deaths": [death, unmatched_death],
        "overflowLaunch": 2, "overflowDeath": 1, "lostLaunch": 2, "lostDeath": 0,
        "ids": {"t": 1.2, "exists": True, "byType": [], "Standing": [],
                "FX_Standing_Add": [], "FX_Standing_Top": [], "FX_Add_Top": [],
                "volleyIsId": False},
        "keys": {"fire": [{"k": "Volley", "t": "number"}]},
        "dashes": [{"t": 0.5, "weapon": "RushWeapon", "nearbyDangerId": 12, "idExists": False}],
    }
    rows = [
        _obs_row(10.0, 1.0, (400.0, 0.0), {**probe, "worldT": 1.0, "deaths": []}),
        _obs_row(10.5, 1.5, (400.0, 0.0), probe, frame=2),
        _obs_row(11.0, 2.0, (400.0, 0.0), probe, frame=3),
        {"t": 11.1, "k": "obs", "f": 4, "d": {"obs": {"hero": {"x": 0, "y": 0}}, "info": {}}},
    ]
    log = tmp_path / "probe.jsonl"
    _write_log(log, rows)
    result = analyse([log])
    text = result["text"]
    assert result["data"]["duplicateLaunch"] == 2
    assert result["data"]["duplicateDeath"] == 2
    assert "overflow launches 2" in text
    assert "lost unsent launches 2" in text
    assert "unmatched deaths: 1" in text
    assert "obs rows without probe163: 1" in text
    assert "never print" not in text
    score = result["scores"][0]
    assert score["weapon"] == "LightRangedWeapon"
    assert score["verdict"] == "not enough evidence"
    assert "pass" not in score["verdict"]


def test_report_never_passes_without_sample_sizes(tmp_path):
    log = tmp_path / "empty.jsonl"
    _write_log(log, [_obs_row(1.0, 1.0, (0.0, 0.0), None)])
    result = analyse([log])
    assert "no probe163 rows" in result["text"]
    assert result["scores"] == []
    for score in result["scores"]:
        assert score["verdict"] != "pass"


def test_report_lists_part_c_candidates_from_outside_the_inset(tmp_path):
    launches = []
    rows = []
    t = 1.0
    for i in range(3):
        launches.append({
            "seq": i + 1, "t": t, "weapon": "LightRangedWeapon",
            "projectile": "LightRangedWeapon", "volley": i + 1, "owner": 7,
            "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 1200.0, "heroY": 0.0,
        })
        t += 0.2
    probe = {"on": True, "worldT": 1.0, "launches": launches, "deaths": [],
             "overflowLaunch": 0, "overflowDeath": 0, "lostLaunch": 0, "lostDeath": 0}
    # Hero path so the shot can enter the inset.
    for step in range(20):
        world = 1.0 + step * 0.05
        rows.append(_obs_row(20.0 + step * 0.05, world, (1200.0, 0.0),
                             {**probe, "worldT": world, "launches": launches if step == 0 else []},
                             frame=step + 1))
    log = tmp_path / "c.jsonl"
    _write_log(log, rows)
    result = analyse([log])
    witch = result["candidates"]["Witch"]
    assert 1 <= len(witch) <= 10
    assert witch[0]["frames"][0]["screen"] is not None
    assert "part C" in result["text"]
    assert "wall may have stopped the shot" in result["text"]


def test_part_a_finds_a_shot_that_is_last_in_a_group_of_300(lua):
    lua.execute("""
      ActiveEnemies[7].ObjectId = 7
      ActiveEnemies[7].Name = "LightRanged"
      locs[7] = { X = 30, Y = 0 }
      names = {}
      local standing = {}
      for i = 1, 299 do
        standing[i] = 1000 + i
        names[1000 + i] = "OtherThing"
      end
      standing[300] = 9999
      names[9999] = "LightRangedWeapon"
      idsByGroup = { Standing = standing }
      _worldTime = 10
    """)
    run_one_tick(lua)
    fire_enemy(lua)
    lua.execute("_worldTime = 10.2; getNameCalls = 0")
    ids = None
    for _ in range(8):
        _, info = snapshot(lua)
        if info.probe163.ids is not None:
            ids = info.probe163.ids
        assert (lua.eval("getNameCalls") or 0) <= 100
        lua.execute("getNameCalls = 0")
    found = list(ids.Standing.values())
    assert 9999 in found
    assert ids.StandingHeld == 300
    assert ids.StandingExamined == 300
    assert ids.StandingIncomplete is False


def test_part_a_sample_time_with_a_large_group(lua):
    lua.execute("""
      ActiveEnemies[7].ObjectId = 7
      locs[7] = { X = 30, Y = 0 }
      names = {}
      local standing = {}
      for i = 1, 300 do
        standing[i] = 2000 + i
        names[2000 + i] = "OtherThing"
      end
      idsByGroup = { Standing = standing }
      _worldTime = 20
    """)
    run_one_tick(lua)
    fire_enemy(lua)
    lua.execute("_worldTime = 20.2")
    import time
    t0 = time.perf_counter()
    ids = None
    for _ in range(8):
        _, info = snapshot(lua)
        if info.probe163.ids is not None:
            ids = info.probe163.ids
    elapsed = time.perf_counter() - t0
    assert ids is not None
    assert elapsed < 1.0
    test_part_a_sample_time_with_a_large_group.elapsed = elapsed


def test_death_with_missing_attacker_is_kept_and_counted(lua):
    lua.execute("""
      ActiveEnemies[7].ObjectId = 7
      locs[7] = { X = 4, Y = 5 }
      _worldTime = 4
    """)
    run_one_tick(lua)
    fire_enemy(lua)
    lua.execute("""
      for _, h in ipairs(projectileDeathHooks) do
        h({ name = "LightRangedWeapon", WeaponName = "LightRangedWeapon",
            ProjectileVolley = 3, FireIndex = 0, LocationX = 40, LocationY = 50,
            Angle = 0, triggeredById = 1 })
      end
    """)
    _, info = snapshot(lua)
    death = info.probe163.deaths[1]
    assert death.owner is None
    assert info.probe163.missingAttacker == 1
    assert info.probe163.missingAttackerByName.LightRangedWeapon == 1


def test_skipped_launches_and_load_loss_are_counted(lua):
    lua.execute("ActiveEnemies[7].ObjectId = 7; locs[7] = { X = 4, Y = 5 }; _worldTime = 5")
    run_one_tick(lua)
    lua.execute("""
      for _, h in ipairs(firedHooks) do
        h({ name = "LightRangedWeapon", ProjectileName = "LightRangedWeapon", Volley = 1 })
        h({ OwnerTable = ActiveEnemies[7], name = "EnemyStrike", Volley = 2 })
      end
    """)
    fire_enemy(lua)
    _, info = snapshot(lua)
    assert info.probe163.skipLaunchNoOwner == 1
    assert info.probe163.skipLaunchNoProjectile == 1
    lua.execute("""
      AgentBridge.Probe163OnFire({ OwnerTable = ActiveEnemies[7], name = "LightRangedWeapon",
                                   ProjectileName = "LightRangedWeapon", Volley = 9 })
      for _, h in ipairs(loadHooks) do h({}) end
    """)
    _, info = snapshot(lua)
    assert info.probe163.lostLaunch >= 1


def _session_probe(world, launches, deaths, **extra):
    probe = {
        "on": True, "worldT": world, "launches": launches, "deaths": deaths,
        "overflowLaunch": extra.get("overflowLaunch", 0),
        "overflowDeath": 0, "lostLaunch": extra.get("lostLaunch", 0), "lostDeath": 0,
        "room": extra.get("room", "A_Combat01"),
    }
    return probe


def _witch_shot(seq, t, death_t, on_hero, owner=7, volley=None):
    volley = seq if volley is None else volley
    launch = {"seq": seq, "t": t, "weapon": "LightRangedWeapon",
              "projectile": "LightRangedWeapon", "volley": volley, "owner": owner,
              "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 400.0, "heroY": 0.0,
              "room": "A_Combat01"}
    flight = death_t - t
    death = {"seq": seq, "t": death_t, "weapon": "LightRangedWeapon",
             "name": "LightRangedWeapon", "volley": volley, "fireIndex": 0,
             "owner": owner, "x": 55.0 + 570.0 * flight, "y": 0.0,
             "angle": 0.0,
             "onHero": on_hero, "room": "A_Combat01"}
    return launch, death


def _clean_witch_log(path, shots=50, missing=0):
    rows = [{"t": 0.0, "k": "hello", "f": 0, "d": {"version": 2}}]
    launches, deaths = [], []
    on_hero_n = shots - 20
    for i in range(shots):
        launch, death = _witch_shot(i + 1, 1.0 + i * 0.05, 1.7 + i * 0.05, on_hero=(i < on_hero_n))
        launches.append(launch)
        if i >= missing:
            deaths.append(death)
    # Repeat rows, then hold the room past 6 s so ended shots are judged.
    for step in range(8):
        world = 1.0 + step * 0.05
        rows.append(_obs_row(10.0 + step * 0.05, world, (400.0, 0.0),
                             _session_probe(world, launches if step < 3 else [],
                                            deaths if step < 3 else []),
                             frame=step + 1))
    rows.append(_obs_row(20.0, 12.0, (400.0, 0.0), _session_probe(12.0, [], []), frame=20))
    _write_log(path, rows)


def test_two_sessions_with_the_same_seq_are_not_collapsed(tmp_path):
    launch_a, death_a = _witch_shot(1, 1.0, 1.4, False)
    launch_b, death_b = _witch_shot(1, 1.0, 1.4, False)
    rows = [
        {"t": 0.0, "k": "hello", "f": 0, "d": {}},
        {"t": 0.1, "k": "hello", "f": 0, "d": {}},
        _obs_row(1.0, 1.0, (0.0, 0.0), _session_probe(1.0, [launch_a], []), frame=1),
        _obs_row(1.4, 1.4, (0.0, 0.0), _session_probe(1.4, [], [death_a]), frame=2),
        {"t": 2.0, "k": "hello", "f": 0, "d": {}},
        _obs_row(1.0, 1.0, (50.0, 0.0), _session_probe(1.0, [launch_b], []), frame=1),
        _obs_row(1.4, 1.4, (50.0, 0.0), _session_probe(1.4, [], [death_b]), frame=2),
    ]
    log = tmp_path / "two.jsonl"
    _write_log(log, rows)
    result = analyse([log])
    assert result["data"]["sessions"] == 3
    assert len(result["data"]["launches"]) == 2
    assert len(result["data"]["deaths"]) == 2
    assert result["scores"][0]["deaths"] == 2


def test_clean_joined_hits_meet_log_limits(tmp_path):
    log = tmp_path / "clean.jsonl"
    _clean_witch_log(log)
    result = analyse([log])
    score = result["scores"][0]
    assert score["weapon"] == "LightRangedWeapon"
    assert score["deaths"] == 50
    assert score["notOnHero"] == 20
    assert score["median"] < 1.0
    assert score["verdict"] == "log limits met, part C unchecked"
    assert score["longN"] >= 20


def test_ten_percent_missing_deaths_fail_the_ghost_limit(tmp_path):
    log = tmp_path / "missing.jsonl"
    # 60 shots so that 10% missing still leaves the 50-death sample.
    _clean_witch_log(log, shots=60, missing=6)
    result = analyse([log])
    score = result["scores"][0]
    assert score["deaths"] >= 50
    assert score["verdict"] == "fail"
    assert score["launchGhost"] > 0.05


def test_spreader_counts_unmatched_pellets(tmp_path):
    launch = {"seq": 1, "t": 1.0, "weapon": "SpreadShotWeapon", "projectile": "SpreadShotWeapon",
              "volley": 1, "owner": 7, "x": 0.0, "y": 0.0, "angle": 0.0,
              "heroX": 0.0, "heroY": 0.0, "room": "A_Combat01"}
    deaths = [
        {"seq": 1, "t": 1.4, "weapon": "SpreadShotWeapon", "name": "SpreadShotWeapon",
         "volley": 1, "fireIndex": 0, "owner": 7, "x": 10.0, "y": 0.0, "onHero": False,
         "room": "A_Combat01"},
        {"seq": 2, "t": 1.4, "weapon": "SpreadShotWeapon", "name": "SpreadShotWeapon",
         "volley": 1, "fireIndex": 1, "owner": 7, "x": 10.0, "y": 0.0, "onHero": False,
         "room": "A_Combat01"},
    ]
    rows = [
        _obs_row(1.0, 1.0, (0.0, 0.0), _session_probe(1.0, [launch], []), frame=1),
        _obs_row(1.4, 1.4, (0.0, 0.0), _session_probe(1.4, [], deaths), frame=2),
        _obs_row(8.0, 8.0, (0.0, 0.0), _session_probe(8.0, [], []), frame=3),
    ]
    log = tmp_path / "fan.jsonl"
    _write_log(log, rows)
    result = analyse([log])
    assert len(result["data"]["unmatchedPellets"]) == 3
    assert "unmatched pellets: 3" in result["text"]


def test_hydra_is_not_failed_for_spread_alone_and_unknown_weapons_have_no_model(tmp_path):
    launches, deaths = [], []
    for i in range(50):
        t = 1.0 + i * 0.05
        launches.append({"seq": i + 1, "t": t, "weapon": "HydraDart", "projectile": "HydraDart",
                         "volley": i + 1, "owner": 7, "x": 0.0, "y": 0.0, "angle": 0.0,
                         "heroX": 2000.0, "heroY": 0.0, "room": "A_Combat01"})
            # Independent integrator: barrel 150 at angle 0, speed stays 550
            # because MaxSpeed is 550. Hero stays far ahead so the shot flies +X.
        x, speed, elapsed = 150.0, 550.0, 0.0
        while elapsed < 0.3 - 1e-12:
            step = min(1.0 / 60.0, 0.3 - elapsed)
            speed = min(550.0, speed + 1000.0 * step)
            x += speed * step
            elapsed += step
        deaths.append({"seq": i + 1, "t": t + 0.3, "weapon": "HydraDart", "name": "HydraDart",
                       "volley": i + 1, "fireIndex": 0, "owner": 7,
                       "x": x, "y": 0.0, "onHero": i < 30, "room": "A_Combat01"})
    launches.append({"seq": 99, "t": 2.0, "weapon": "MysteryWeapon", "projectile": "MysteryShot",
                     "volley": 99, "owner": 8, "x": 0.0, "y": 0.0, "angle": 0.0,
                     "heroX": 0.0, "heroY": 0.0, "room": "A_Combat01"})
    deaths.append({"seq": 99, "t": 2.2, "weapon": "MysteryWeapon", "name": "MysteryShot",
                   "volley": 99, "fireIndex": 0, "owner": 8, "x": 1.0, "y": 0.0,
                   "onHero": False, "room": "A_Combat01"})
    rows = [
            _obs_row(1.0, 1.0, (2000.0, 0.0), _session_probe(1.0, launches, []), frame=1),
            _obs_row(2.5, 2.5, (2000.0, 0.0), _session_probe(2.5, [], deaths), frame=2),
            _obs_row(10.0, 10.0, (2000.0, 0.0), _session_probe(10.0, [], []), frame=3),
    ]
    log = tmp_path / "hydra.jsonl"
    _write_log(log, rows)
    result = analyse([log])
    by_name = {score["weapon"]: score for score in result["scores"]}
    assert "unmodelled spread" not in " ".join(by_name["HydraDart"]["reasons"])
    assert by_name["HydraDart"]["median"] is not None
    assert by_name["HydraDart"]["median"] < 5.0
    assert by_name["MysteryWeapon"]["verdict"] == "no model"
    assert by_name["MysteryWeapon"]["deaths"] == 1
    assert "FreezeShotSpread" in WEAPONS
    assert WEAPONS["FreezeShotSpread"]["pellets"] == 6


def test_hand_computed_straight_shot_and_join_rules(tmp_path):
    # Angle 90: barrel 55 * (1 - 0.35) = 35.75, heading (0, -1).
    # After 0.7 s at 570: y = -35.75 - 399 = -434.75.
    launches, deaths = [], []
    for i in range(50):
        t = 1.0 + i * 0.02
        launches.append({"seq": i + 1, "t": t, "weapon": "LightRangedWeapon",
                         "projectile": "LightRangedWeapon", "volley": i + 1, "owner": 7,
                         "x": 0.0, "y": 0.0, "angle": 90.0, "heroX": 0.0, "heroY": -400.0,
                         "room": "A_Combat01"})
        deaths.append({"seq": i + 1, "t": t + 0.7, "weapon": "LightRangedWeapon",
                       "name": "LightRangedWeapon", "volley": i + 1, "fireIndex": 0,
                       "owner": 7, "x": 0.0, "y": -434.75, "angle": 90.0,
                       "onHero": i < 30, "room": "A_Combat01"})
    # Wrong owner and missing volley must not join.
    # A launch whose only death has the wrong owner must stay unmatched.
    launches.append({"seq": 80, "t": 1.2, "weapon": "LightRangedWeapon",
                     "projectile": "LightRangedWeapon", "volley": 80, "owner": 7,
                     "x": 0.0, "y": 0.0, "angle": 90.0, "heroX": 0.0, "heroY": -400.0,
                     "room": "A_Combat01"})
    deaths.append({"seq": 80, "t": 1.9, "weapon": "LightRangedWeapon",
                   "name": "LightRangedWeapon", "volley": 80, "fireIndex": 0,
                   "owner": 99, "x": 0.0, "y": -434.75, "onHero": False, "room": "A_Combat01"})
    deaths.append({"seq": 81, "t": 1.8, "weapon": "LightRangedWeapon",
                   "name": "LightRangedWeapon", "volley": None, "fireIndex": 0,
                   "owner": 7, "x": 0.0, "y": -434.75, "onHero": False, "room": "A_Combat01"})
    deaths.append({"seq": 82, "t": 1.8, "weapon": "LightRangedWeapon",
                   "name": "LightRangedWeapon", "volley": 999, "fireIndex": 0,
                   "owner": 7, "x": 0.0, "y": -434.75, "onHero": False, "room": "A_Combat01"})
    rows = [
        _obs_row(1.0, 1.0, (0.0, -400.0), _session_probe(1.0, launches, []), frame=1),
        _obs_row(2.0, 2.0, (0.0, -400.0), _session_probe(2.0, [], deaths), frame=2),
        _obs_row(10.0, 10.0, (0.0, -400.0), _session_probe(10.0, [], []), frame=3),
    ]
    log = tmp_path / "hand.jsonl"
    _write_log(log, rows)
    result = analyse([log])
    score = result["scores"][0]
    assert score["median"] < 0.05
    assert score["p90"] < 0.05
    assert score["verdict"] == "log limits met, part C unchecked"
    assert len(result["data"]["unmatchedDeaths"]) == 3
    assert len(result["data"]["unmatchedLaunches"]) == 1
    assert result["scores"][0]["deaths"] == 53


def test_spreader_fan_is_chosen_from_death_angle(tmp_path):
    # Engine order FireIndex 1 is -25 deg. Symmetric order would be -50.
    launches, deaths = [], []
    for i in range(50):
        t = 1.0 + i * 0.02
        launches.append({"seq": i + 1, "t": t, "weapon": "SpreadShotWeapon",
                         "projectile": "SpreadShotWeapon", "volley": i + 1, "owner": 7,
                         "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 400.0, "heroY": 0.0,
                         "room": "A_Combat01"})
        for index, angle in enumerate((0.0, -25.0, 25.0, -50.0, 50.0)):
            rad = math.radians(angle)
            barrel = 70.0
            flight = 0.7
            deaths.append({
                "seq": i * 5 + index + 1, "t": t + flight, "weapon": "SpreadShotWeapon",
                "name": "SpreadShotWeapon", "volley": i + 1, "fireIndex": index,
                "owner": 7, "angle": angle,
                "x": barrel + 450.0 * flight * math.cos(rad),
                "y": -450.0 * flight * math.sin(rad),
                "onHero": index == 0 and i < 30, "room": "A_Combat01",
            })
    rows = [
        _obs_row(1.0, 1.0, (400.0, 0.0), _session_probe(1.0, launches, []), frame=1),
        _obs_row(2.0, 2.0, (400.0, 0.0), _session_probe(2.0, [], deaths), frame=2),
        _obs_row(10.0, 10.0, (400.0, 0.0), _session_probe(10.0, [], []), frame=3),
    ]
    log = tmp_path / "fan.jsonl"
    _write_log(log, rows)
    result = analyse([log])
    score = [row for row in result["scores"] if row["weapon"] == "SpreadShotWeapon"][0]
    assert score["fanOrder"] == "engine"
    assert score["fanScores"]["engine"] < 0.1
    assert score["fanScores"]["symmetric"] > 10.0
    assert score["median"] < 1.0
    assert score["p90"] < 1.0


def test_elite_witch_auto_fails_and_short_sample_is_not_enough(tmp_path):
    log = tmp_path / "elite.jsonl"
    launches, deaths = [], []
    for i in range(50):
        t = 1.0 + i * 0.02
        launches.append({"seq": i + 1, "t": t, "weapon": "LightRangedWeaponElite",
                         "projectile": "LightRangedWeapon", "volley": i + 1, "owner": 7,
                         "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 400.0, "heroY": 0.0,
                         "room": "A_Combat01"})
        deaths.append({"seq": i + 1, "t": t + 0.7, "weapon": "LightRangedWeaponElite",
                       "name": "LightRangedWeapon", "volley": i + 1, "fireIndex": 0,
                       "owner": 7, "x": 55.0 + 570.0 * 0.7, "y": 0.0, "angle": 0.0,
                       "onHero": i < 30, "room": "A_Combat01"})
    rows = [
        _obs_row(1.0, 1.0, (400.0, 0.0), _session_probe(1.0, launches, []), frame=1),
        _obs_row(2.0, 2.0, (400.0, 0.0), _session_probe(2.0, [], deaths), frame=2),
        _obs_row(10.0, 10.0, (400.0, 0.0), _session_probe(10.0, [], []), frame=3),
    ]
    _write_log(log, rows)
    score = analyse([log])["scores"][0]
    assert score["verdict"] == "fail"
    assert "unmodelled spread" in " ".join(score["reasons"])


def test_error_limits_and_sample_floor(tmp_path):
    launches, deaths = [], []
    for i in range(50):
        t = 1.0 + i * 0.02
        launches.append({"seq": i + 1, "t": t, "weapon": "LightRangedWeapon",
                         "projectile": "LightRangedWeapon", "volley": i + 1, "owner": 7,
                         "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 400.0, "heroY": 0.0,
                         "room": "A_Combat01"})
        deaths.append({"seq": i + 1, "t": t + 0.7, "weapon": "LightRangedWeapon",
                       "name": "LightRangedWeapon", "volley": i + 1, "fireIndex": 0,
                       "owner": 7, "x": 55.0 + 570.0 * 0.7 + 50.0, "y": 0.0, "angle": 0.0,
                       "onHero": i < 30, "room": "A_Combat01"})
    rows = [
        _obs_row(1.0, 1.0, (400.0, 0.0), _session_probe(1.0, launches, []), frame=1),
        _obs_row(2.0, 2.0, (400.0, 0.0), _session_probe(2.0, [], deaths), frame=2),
        _obs_row(10.0, 10.0, (400.0, 0.0), _session_probe(10.0, [], []), frame=3),
    ]
    log = tmp_path / "err.jsonl"
    _write_log(log, rows)
    score = analyse([log])["scores"][0]
    assert score["median"] == 50.0
    assert score["verdict"] == "fail"

    short = tmp_path / "short.jsonl"
    _clean_witch_log(short, shots=30)
    short_score = analyse([short])["scores"][0]
    assert short_score["deaths"] == 30
    assert short_score["verdict"] == "not enough evidence"

    # Median under 40 but p90 over 80 must fail.
    launches, deaths = [], []
    for i in range(50):
        t = 1.0 + i * 0.02
        launches.append({"seq": i + 1, "t": t, "weapon": "LightRangedWeapon",
                         "projectile": "LightRangedWeapon", "volley": i + 1, "owner": 7,
                         "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 400.0, "heroY": 0.0,
                         "room": "A_Combat01"})
        extra = 0.0 if i < 40 else 90.0
        deaths.append({"seq": i + 1, "t": t + 0.7, "weapon": "LightRangedWeapon",
                       "name": "LightRangedWeapon", "volley": i + 1, "fireIndex": 0,
                       "owner": 7, "x": 55.0 + 570.0 * 0.7 + extra, "y": 0.0, "angle": 0.0,
                       "onHero": i < 30, "room": "A_Combat01"})
    prow = [
        _obs_row(1.0, 1.0, (400.0, 0.0), _session_probe(1.0, launches, []), frame=1),
        _obs_row(2.0, 2.0, (400.0, 0.0), _session_probe(2.0, [], deaths), frame=2),
        _obs_row(10.0, 10.0, (400.0, 0.0), _session_probe(10.0, [], []), frame=3),
    ]
    plog = tmp_path / "p90.jsonl"
    _write_log(plog, prow)
    pscore = analyse([plog])["scores"][0]
    assert pscore["median"] < 40.0
    assert pscore["p90"] > 80.0
    assert pscore["verdict"] == "fail"


def test_homing_turns_toward_an_off_axis_hero(tmp_path):
    # Launch along +X, hero at (200, -200). Turn rate 90 deg/s.
    # Independent integrator, not the report's fly().
    x, y, angle, speed, t = 85.0, 0.0, 0.0, 550.0, 0.0
    hero = (200.0, -200.0)
    while t < 0.7 - 1e-12:
        step = min(1.0 / 60.0, 0.7 - t)
        want = math.degrees(math.atan2(-(hero[1] - y), hero[0] - x))
        delta = (want - angle + 180.0) % 360.0 - 180.0
        limit = 90.0 * step
        if delta > limit:
            delta = limit
        elif delta < -limit:
            delta = -limit
        angle += delta
        rad = math.radians(angle)
        x += math.cos(rad) * speed * step
        y += -math.sin(rad) * speed * step
        t += step
    launches, deaths = [], []
    for i in range(50):
        t0 = 1.0 + i * 0.02
        launches.append({"seq": i + 1, "t": t0, "weapon": "RangedBurrowerWeapon",
                         "projectile": "RangedBurrowerWeapon", "volley": i + 1, "owner": 7,
                         "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 200.0, "heroY": -200.0,
                         "room": "B_Combat01"})
        deaths.append({"seq": i + 1, "t": t0 + 0.7, "weapon": "RangedBurrowerWeapon",
                       "name": "RangedBurrowerWeapon", "volley": i + 1, "fireIndex": 0,
                       "owner": 7, "x": x, "y": y, "angle": angle,
                       "onHero": i < 30, "room": "B_Combat01"})
    rows = []
    for step in range(20):
        world = 1.0 + step * 0.05
        rows.append(_obs_row(10.0 + step * 0.05, world, hero,
                             _session_probe(world, launches if step == 0 else [],
                                            deaths if step == 0 else []),
                             frame=step + 1))
    rows.append(_obs_row(20.0, 10.0, hero, _session_probe(10.0, [], []), frame=30))
    log = tmp_path / "home.jsonl"
    _write_log(log, rows)
    score = [row for row in analyse([log])["scores"] if row["weapon"] == "RangedBurrowerWeapon"][0]
    assert score["median"] < 2.0
    assert y < -20.0




def test_scan_does_not_stop_at_a_hole_and_death_endings_are_logged(lua):
    lua.execute("""
      ActiveEnemies[7].ObjectId = 7
      locs[7] = { X = 30, Y = 0 }
      names = { [11] = "Other", [13] = "LightRangedWeapon" }
      idsByGroup = { Standing = { [1] = 11, [3] = 13 } }
      _worldTime = 30
    """)
    run_one_tick(lua)
    fire_enemy(lua)
    _, first = snapshot(lua)
    assert first.probe163.launches[1].speed == 1
    lua.execute("_worldTime = 30.2")
    ids = None
    for _ in range(8):
        _, info = snapshot(lua)
        if info.probe163.ids is not None:
            ids = info.probe163.ids
    assert 13 in list(ids.Standing.values())
    lua.execute("""
      for _, h in ipairs(projectileDeathHooks) do
        h({ name = "LightRangedWeapon", WeaponName = "LightRangedWeapon",
            ProjectileVolley = 3, FireIndex = 0, LocationX = 40, LocationY = 50,
            Angle = 0, triggeredById = 1, KilledVictim = 1,
            InvulnerableImpact = false, LastProjectileDeath = true,
            AttackerTable = ActiveEnemies[7] })
      end
      for _, h in ipairs(reflectHooks) do
        h({ name = "LightRangedWeapon", AttackerId = 7, triggeredById = 1, ProjectileVolley = 3 })
      end
    """)
    _, info = snapshot(lua)
    death = info.probe163.deaths[1]
    assert death.killedVictim is True and death.lastProjectileDeath is True
    assert death.victim == "hero" and death.triggeredById == 1
    assert info.probe163.reflects[1].attackerId == 7


def test_one_odd_or_deflected_shot_does_not_choose_the_fan():
    engine = [0.0, -25.0, 25.0, -50.0, 50.0]
    pairs = [({"angle": 10.0}, {"angle": 10.0 + offset, "fireIndex": index})
             for index, offset in enumerate(engine) for _ in range(4)]
    # One wild shot, then many deflected ones.
    pairs.append(({"angle": 0.0}, {"angle": 180.0, "fireIndex": 0}))
    pairs += [({"angle": 0.0}, {"angle": 170.0, "fireIndex": 0, "deflected": True})] * 30
    order, scores = choose_fan(WEAPONS["SpreadShotWeapon"], pairs)
    assert order == "engine"
    assert scores["engine"] == 0.0 and scores["symmetric"] == 25.0


def _start_part_a(lua, extra=""):
    lua.execute("""
      ActiveEnemies[7].ObjectId = 7
      locs[7] = { X = 30, Y = 0 }
      _worldTime = 10
    """ + extra)
    run_one_tick(lua)


def _sample_ids(lua, start, ticks=60):
    """Fire once at `start` and return the part A samples completed after it."""
    lua.execute(f"_worldTime = {start}")
    fire_enemy(lua)
    lua.execute(f"_worldTime = {start + 0.2}")
    seen = {}
    for _ in range(ticks):
        _, info = snapshot(lua)
        ids = info.probe163.ids
        if ids is not None:
            for row in [ids] if ids.t is not None else list(ids.values()):
                seen[row.t] = row
    return seen


@pytest.mark.parametrize("setup, group", [
    ("function GetIds(a) if a.Name == 'Standing' then error('x') end return {} end", "Standing"),
    ("idsByGroup = { FX_Add_Top = { 1, 2 } }; "
     "function GetName(a) if a.Id == 2 then error('x') end return 'Other' end", "FX_Add_Top"),
    ("big = {}; for i = 1, 2001 do big[i] = i end; idsByGroup = { Standing = big }", "Standing"),
])
def test_an_empty_list_from_a_failed_or_cut_scan_is_not_evidence(lua, setup, group):
    _start_part_a(lua, setup)
    row, = _sample_ids(lua, 20).values()
    assert list(row[group].values()) == []
    assert row[group + "EmptyValid"] is False
    assert row["FX_Standing_AddEmptyValid"] is True


def test_a_map_load_in_mid_scan_keeps_the_quota(lua):
    _start_part_a(lua, "big = {}; for i = 1, 500 do big[i] = i end; idsByGroup = { Standing = big }")
    for index in range(3):
        assert _sample_ids(lua, 20 + 10 * index, ticks=2) == {}
        lua.execute("AgentBridge.Probe163OnLoad()")
    done = {}
    for index in range(9):
        done.update(_sample_ids(lua, 60 + 10 * index))
    assert len(done) == 7


def test_a_table_in_an_event_field_never_reaches_the_encoder(lua):
    _start_part_a(lua, "loop = {}; loop.self = loop")
    lua.execute("""
      for _, h in ipairs(firedHooks) do
        h({ OwnerTable = CurrentRun.Hero, name = "RushWeapon", NearbyDangerId = loop })
        h({ OwnerTable = ActiveEnemies[7], name = loop, ProjectileName = "P",
            Volley = loop, FireIndex = loop })
      end
      for _, h in ipairs(projectileDeathHooks) do
        h({ name = loop, WeaponName = loop, ProjectileVolley = loop, FireIndex = loop,
            LocationX = 1, LocationY = 2, Angle = loop, triggeredById = loop,
            AttackerTable = ActiveEnemies[7] })
      end
      for _, h in ipairs(reflectHooks) do
        h({ name = loop, AttackerId = loop, triggeredById = loop, ProjectileVolley = loop })
      end
    """)
    _, info = snapshot(lua)
    probe = info.probe163
    for row in (probe.launches[1], probe.deaths[1], probe.reflects[1], probe.dashes[1]):
        assert row is not None
        assert not any(hasattr(value, "items") for _, value in row.items())


def test_a_deflected_shot_credited_to_the_hero_is_kept_without_an_owner(lua):
    _start_part_a(lua)
    lua.execute("""
      for _, h in ipairs(projectileDeathHooks) do
        for _, deflected in ipairs({ true, false }) do
          h({ name = "LightRangedWeapon", WeaponName = "LightRangedWeapon", ProjectileVolley = 3,
              FireIndex = 0, LocationX = 1, LocationY = 2, Angle = 0, IsDeflected = deflected,
              AttackerTable = CurrentRun.Hero })
        end
      end
    """)
    _, info = snapshot(lua)
    probe = info.probe163
    row, = probe.deaths.values()
    assert row.deflected is True and row.heroOwned is True and row.owner is None
    assert probe.skipDeathHero == 1 and probe.missingAttacker == 0
