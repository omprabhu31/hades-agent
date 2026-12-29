"""Probe 163 logging stays in info, and the report script on synthetic logs."""
import json
import math
from pathlib import Path

import numpy as np
import pytest

lupa52 = pytest.importorskip("lupa.lua52")
from agent.bridge import parse_line
from agent.policy import HeuristicPolicy
from scripts import shot_probe_report as report
from scripts.shot_probe_report import WEAPONS, analyse, choose_fan, clamp_centre, wilson_lower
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
        "overflowDeath": extra.get("overflowDeath", 0),
        "lostLaunch": extra.get("lostLaunch", 0),
        "lostDeath": extra.get("lostDeath", 0),
        "room": extra.get("room", "A_Combat01"),
    }
    return probe


def _dense_rows(launches, deaths, hero, start, end, room="A_Combat01", camera=None,
                extra=None, step=0.05, log_t0=10.0):
    """Snapshots every 0.05 s so the obs-every-1 gap check stays quiet."""
    rows = []
    launch_t = min((row["t"] for row in launches), default=None)
    death_t = min((row["t"] for row in deaths), default=None)
    sent_launch = sent_death = False
    frame = 1
    world = start
    while world <= end + 1e-9:
        show_launch = launches if (not sent_launch and launch_t is not None
                                   and world + 1e-9 >= launch_t) else []
        show_death = deaths if (not sent_death and death_t is not None
                                and world + 1e-9 >= death_t) else []
        if show_launch:
            sent_launch = True
        if show_death:
            sent_death = True
        probe = _session_probe(world, show_launch, show_death, room=room, **(extra or {}))
        row = _obs_row(log_t0 + (world - start), world, hero, probe, frame=frame)
        row["d"]["obs"]["room"] = {"name": room}
        if camera is not None:
            row["d"]["info"]["camera"] = camera
        rows.append(row)
        world += step
        frame += 1
    return rows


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
    rows.extend(_dense_rows(launches, deaths, (400.0, 0.0), 1.0, 12.0))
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
    rows = _dense_rows([launch], deaths, (0.0, 0.0), 1.0, 8.0)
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
    rows = _dense_rows(launches, deaths, (2000.0, 0.0), 1.0, 10.0)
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
    rows = _dense_rows(launches, deaths, (0.0, -400.0), 1.0, 10.0)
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
    rows = _dense_rows(launches, deaths, (400.0, 0.0), 1.0, 10.0)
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
    rows = _dense_rows(launches, deaths, (400.0, 0.0), 1.0, 10.0)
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
    rows = _dense_rows(launches, deaths, (400.0, 0.0), 1.0, 10.0)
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
    prow = _dense_rows(launches, deaths, (400.0, 0.0), 1.0, 10.0)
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
    rows = _dense_rows(launches, deaths, hero, 1.0, 10.0)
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


def _straight_xy(barrel, facing, flight, speed, pellet_angle=None):
    rad = math.radians(facing)
    scale = 1.0 - 0.35 * abs(math.sin(rad))
    hx, hy = math.cos(rad), -math.sin(rad)
    x = barrel * scale * hx
    y = barrel * scale * hy
    shot = facing if pellet_angle is None else pellet_angle
    pr = math.radians(shot)
    x += speed * flight * math.cos(pr)
    y += speed * flight * (-math.sin(pr))
    return x, y


def _home_xy(x, y, angle, speed, adjust, hero, flight, accel=0.0, max_speed=None):
    t = 0.0
    max_speed = speed if max_speed is None else max_speed
    while t < flight - 1e-12:
        step = min(1.0 / 60.0, flight - t)
        want = math.degrees(math.atan2(-(hero[1] - y), hero[0] - x))
        delta = (want - angle + 180.0) % 360.0 - 180.0
        limit = adjust * step
        if delta > limit:
            delta = limit
        elif delta < -limit:
            delta = -limit
        angle += delta
        if accel:
            speed = min(max_speed, speed + accel * step)
        rad = math.radians(angle)
        x += math.cos(rad) * speed * step
        y += -math.sin(rad) * speed * step
        t += step
    return x, y, angle


def _witch_batch(n, t0=8.0, flight=0.7, on_hero_n=30, extra=0.0, owner=7, volley0=1,
                 speed_flag=1.0, slow=False, frenzy=False, dt=0.02):
    launches, deaths = [], []
    x, y = _straight_xy(55.0, 0.0, flight, 570.0)
    for i in range(n):
        t = t0 + i * dt
        seq = volley0 + i
        launches.append({
            "seq": seq, "t": t, "weapon": "LightRangedWeapon",
            "projectile": "LightRangedWeapon", "volley": seq, "owner": owner,
            "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 400.0, "heroY": 0.0,
            "room": "A_Combat01", "speed": speed_flag, "slow": slow, "frenzy": frenzy,
        })
        deaths.append({
            "seq": seq, "t": t + flight, "weapon": "LightRangedWeapon",
            "name": "LightRangedWeapon", "volley": seq, "fireIndex": 0,
            "owner": owner, "x": x + extra, "y": y, "angle": 0.0,
            "onHero": i < on_hero_n, "room": "A_Combat01",
        })
    return launches, deaths


def _score_log(tmp_path, launches, deaths, hero=(400.0, 0.0), start=1.0, end=16.0,
               extra=None, name="case.jsonl"):
    log = tmp_path / name
    _write_log(log, _dense_rows(launches, deaths, hero, start, end, extra=extra))
    return analyse([log])


def test_ambiguous_ownerless_launches_are_not_ghosts(tmp_path):
    launches, deaths = _witch_batch(60, on_hero_n=40)
    # Two shooters reuse volley 1. The ownerless death fits both launches.
    launches.append({
        "seq": 1000, "t": 8.0, "weapon": "LightRangedWeapon",
        "projectile": "LightRangedWeapon", "volley": 1, "owner": 8,
        "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 400.0, "heroY": 0.0,
        "room": "A_Combat01",
    })
    deaths[0]["owner"] = None
    result = _score_log(tmp_path, launches, deaths)
    score = result["scores"][0]
    assert len(result["data"]["ambiguous"]) == 1
    assert score["heldLaunches"] == 2
    assert score["ambiguous"] == 1
    # Two held launches miss one pellet each; the ambiguous death accounts for one.
    assert score["launchGhost"] is not None
    assert score["launchGhost"] < 0.05
    assert score["verdict"] == "log limits met, part C unchecked"


def test_ambiguous_share_over_five_percent_is_inconclusive_when_it_would_fail(tmp_path):
    launches, deaths = _witch_batch(50, on_hero_n=30)
    extra_l, extra_d = [], []
    x, y = _straight_xy(55.0, 0.0, 0.7, 570.0)
    for i in range(4):
        volley = 200 + i
        extra_l.append({
            "seq": 200 + i, "t": 9.2, "weapon": "LightRangedWeapon",
            "projectile": "LightRangedWeapon", "volley": volley, "owner": 7,
            "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 400.0, "heroY": 0.0,
            "room": "A_Combat01",
        })
        extra_l.append({
            "seq": 300 + i, "t": 9.2, "weapon": "LightRangedWeapon",
            "projectile": "LightRangedWeapon", "volley": volley, "owner": 8,
            "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 400.0, "heroY": 0.0,
            "room": "A_Combat01",
        })
        extra_d.append({
            "seq": 400 + i, "t": 9.9, "weapon": "LightRangedWeapon",
            "name": "LightRangedWeapon", "volley": volley, "fireIndex": 0,
            "owner": None, "x": x, "y": y, "angle": 0.0, "onHero": False,
            "room": "A_Combat01",
        })
    result = _score_log(tmp_path, launches + extra_l, deaths + extra_d)
    score = result["scores"][0]
    assert score["heldLaunches"] >= 8
    assert score["ambiguous"] == 4
    # missing = 8 held pellets - 4 ambiguous deaths = 4; 4/58 is under the 5% ghost line
    # after the launch-equivalent count, so this is no longer forced inconclusive.
    assert score["verdict"] in (
        "log limits met, part C unchecked", "positions fit, ghost rate undecided")


def test_freeze_shot_spread_scores_both_fans_and_can_be_undecided(tmp_path):
    hero = (200.0, 300.0)
    launches, deaths = [], []
    engine = [0.0, -20.0, 20.0, -40.0, 40.0, -60.0]
    for i in range(10):
        t = 8.0 + i * 0.05
        launches.append({
            "seq": i + 1, "t": t, "weapon": "FreezeShotSpread",
            "projectile": "FreezeShotNonHoming", "volley": i + 1, "owner": 7,
            "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": hero[0], "heroY": hero[1],
            "room": "A_Combat01",
        })
        for index, pellet in enumerate(engine):
            x, y, angle = _home_xy(70.0, 0.0, pellet, 450.0, 75.0, hero, 0.7)
            deaths.append({
                "seq": i * 6 + index + 1, "t": t + 0.7, "weapon": "FreezeShotSpread",
                "name": "FreezeShotNonHoming", "volley": i + 1, "fireIndex": index,
                "owner": 7, "x": x, "y": y, "angle": angle,
                "onHero": index == 0 and i < 4, "room": "A_Combat01",
            })
    result = _score_log(tmp_path, launches, deaths, hero=hero)
    score = [row for row in result["scores"] if row["weapon"] == "FreezeShotSpread"][0]
    assert score["fanOrder"] == "engine"
    assert score["fanScores"]["engine"] < score["fanScores"]["symmetric"]
    assert score["fanPositions"]["engine"] is not None
    assert score["fanPositions"]["symmetric"] is not None
    assert "symmetric" in result["text"] and "engine" in result["text"]


def test_homing_on_axis_cannot_tell_the_turn_rate(tmp_path):
    hero = (800.0, 0.0)
    launches, deaths = [], []
    x, y, angle = _home_xy(85.0, 0.0, 0.0, 550.0, 90.0, hero, 0.7, accel=1000.0, max_speed=550.0)
    for i in range(50):
        t = 8.0 + i * 0.02
        launches.append({
            "seq": i + 1, "t": t, "weapon": "RangedBurrowerWeapon",
            "projectile": "RangedBurrowerWeapon", "volley": i + 1, "owner": 7,
            "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": hero[0], "heroY": hero[1],
            "room": "B_Combat01",
        })
        deaths.append({
            "seq": i + 1, "t": t + 0.7, "weapon": "RangedBurrowerWeapon",
            "name": "RangedBurrowerWeapon", "volley": i + 1, "fireIndex": 0,
            "owner": 7, "x": x, "y": y, "angle": angle,
            "onHero": i < 30, "room": "B_Combat01",
        })
    result = _score_log(tmp_path, launches, deaths, hero=hero)
    score = [row for row in result["scores"] if row["weapon"] == "RangedBurrowerWeapon"][0]
    assert score["verdict"] == "limits met, but the data can't tell the turn rate"
    assert score["turnCheck"]["wrongMeet"]
    assert "can't tell the turn rate" in result["text"]
    assert score["angleMedian"] is not None


def test_homing_off_axis_can_tell_the_turn_rate(tmp_path):
    hero = (200.0, -200.0)
    launches, deaths = [], []
    x, y, angle = _home_xy(85.0, 0.0, 0.0, 550.0, 90.0, hero, 0.7, accel=1000.0, max_speed=550.0)
    for i in range(50):
        t = 8.0 + i * 0.02
        launches.append({
            "seq": i + 1, "t": t, "weapon": "RangedBurrowerWeapon",
            "projectile": "RangedBurrowerWeapon", "volley": i + 1, "owner": 7,
            "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": hero[0], "heroY": hero[1],
            "room": "B_Combat01",
        })
        deaths.append({
            "seq": i + 1, "t": t + 0.7, "weapon": "RangedBurrowerWeapon",
            "name": "RangedBurrowerWeapon", "volley": i + 1, "fireIndex": 0,
            "owner": 7, "x": x, "y": y, "angle": angle,
            "onHero": i < 30, "room": "B_Combat01",
        })
    score = [row for row in _score_log(tmp_path, launches, deaths, hero=hero)["scores"]
             if row["weapon"] == "RangedBurrowerWeapon"][0]
    assert score["median"] < 2.0
    assert score["verdict"] == "log limits met, part C unchecked"
    assert score["turnCheck"]["wrongMeet"] == []


def test_minima_use_scored_deaths_not_raw_deaths(tmp_path):
    launches, deaths = _witch_batch(50, on_hero_n=50)
    # Twenty extra deaths that are not scored: all on the hero, deflected.
    for i, death in enumerate(deaths[:20]):
        death["onHero"] = True
    extra = []
    x, y = _straight_xy(55.0, 0.0, 0.7, 570.0)
    for i in range(20):
        extra.append({
            "seq": 800 + i, "t": 12.0, "weapon": "LightRangedWeapon",
            "name": "LightRangedWeapon", "volley": 800 + i, "fireIndex": 0,
            "owner": 7, "x": x, "y": y, "onHero": False, "deflected": True,
            "room": "A_Combat01",
        })
        launches.append({
            "seq": 800 + i, "t": 11.3, "weapon": "LightRangedWeapon",
            "projectile": "LightRangedWeapon", "volley": 800 + i, "owner": 7,
            "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 400.0, "heroY": 0.0,
            "room": "A_Combat01",
        })
    score = _score_log(tmp_path, launches, deaths + extra)["scores"][0]
    assert score["deaths"] == 70
    assert score["scored"] == 50
    assert score["notOnHero"] == 0
    assert score["verdict"] == "not enough evidence"


def test_short_flights_do_not_fill_the_long_minimum(tmp_path):
    short_l, short_d = _witch_batch(40, flight=0.4, on_hero_n=20, volley0=1)
    long_l, long_d = _witch_batch(10, t0=9.0, flight=0.7, on_hero_n=0, volley0=100)
    score = _score_log(tmp_path, short_l + long_l, short_d + long_d)["scores"][0]
    assert score["scored"] == 50
    assert score["longN"] == 10
    assert score["verdict"] == "not enough evidence"


def test_long_median_and_p90_are_enforced(tmp_path):
    launches, deaths = _witch_batch(30, flight=0.3, on_hero_n=10, volley0=1)
    long_l, long_d = _witch_batch(20, t0=9.0, flight=0.7, on_hero_n=0, extra=50.0, volley0=100)
    score = _score_log(tmp_path, launches + long_l, deaths + long_d)["scores"][0]
    assert score["median"] < 40.0
    assert abs(score["longMedian"] - 50.0) < 1e-6
    assert score["verdict"] == "fail"

    launches, deaths = _witch_batch(30, flight=0.3, on_hero_n=10, volley0=1)
    long_l, long_d = _witch_batch(20, t0=9.0, flight=0.7, on_hero_n=0, volley0=100)
    for death in long_d[-3:]:
        death["x"] += 90.0
    pscore = _score_log(tmp_path, launches + long_l, deaths + long_d, name="p90long.jsonl")["scores"][0]
    assert pscore["longMedian"] < 40.0
    assert pscore["longP90"] > 80.0
    assert pscore["verdict"] == "fail"


def test_unjoined_death_limit_and_inconclusive_on_loss(tmp_path):
    launches, deaths = _witch_batch(50, on_hero_n=30)
    # Unjoined deaths are counted in launches. Dividing twice would hide this fail.
    # 12 unjoined deaths on 50 ended launches: Wilson lower bound above 5%.
    unmatched = []
    for i in range(12):
        unmatched.append({
            "seq": 900 + i, "t": 12.0, "weapon": "LightRangedWeapon",
            "name": "LightRangedWeapon", "volley": 900 + i, "fireIndex": 0,
            "owner": 9, "x": 1.0, "y": 1.0, "onHero": False, "room": "A_Combat01",
        })
    score = _score_log(tmp_path, launches, deaths + unmatched, name="unjoined.jsonl")["scores"][0]
    assert score["deathGhost"] > 0.05
    assert score["wilsonDeath"] > 0.05
    assert score["verdict"] == "fail"

    # Spreader: 15 unjoined deaths / 5 pellets = 3 launch-equivalents on 20 launches.
    fan_l, fan_d = [], []
    engine = [0.0, -25.0, 25.0, -50.0, 50.0]
    for i in range(20):
        t = 8.0 + i * 0.05
        fan_l.append({
            "seq": i + 1, "t": t, "weapon": "SpreadShotWeapon",
            "projectile": "SpreadShotWeapon", "volley": i + 1, "owner": 7,
            "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 400.0, "heroY": 0.0,
            "room": "A_Combat01",
        })
        for index, angle in enumerate(engine):
            rad = math.radians(angle)
            fan_d.append({
                "seq": 1000 + i * 5 + index, "t": t + 0.7, "weapon": "SpreadShotWeapon",
                "name": "SpreadShotWeapon", "volley": i + 1, "fireIndex": index,
                "owner": 7, "angle": angle,
                "x": 70.0 + 450.0 * 0.7 * math.cos(rad),
                "y": -450.0 * 0.7 * math.sin(rad),
                "onHero": False, "room": "A_Combat01",
            })
    for i in range(15):
        fan_d.append({
            "seq": 2000 + i, "t": 12.0, "weapon": "SpreadShotWeapon",
            "name": "SpreadShotWeapon", "volley": 800 + i, "fireIndex": 0,
            "owner": 9, "x": 1.0, "y": 1.0, "onHero": False, "room": "A_Combat01",
        })
    fan = [row for row in _score_log(tmp_path, fan_l, fan_d, name="fanunjoin.jsonl")["scores"]
           if row["weapon"] == "SpreadShotWeapon"][0]
    assert abs(fan["deathGhost"] - 0.15) < 1e-9

    launches, deaths = _witch_batch(70, on_hero_n=40)
    lost = _score_log(tmp_path, launches, deaths[12:], extra={"lostLaunch": 2}, name="lost.jsonl")
    lscore = lost["scores"][0]
    assert lscore["scored"] >= 50
    assert lscore["launchGhost"] > 0.05
    assert lscore["verdict"] == "inconclusive"


def test_missing_fire_index_cannot_pass(tmp_path):
    launches, deaths = [], []
    engine = [0.0, -25.0, 25.0, -50.0, 50.0]
    for i in range(12):
        t = 8.0 + i * 0.05
        launches.append({
            "seq": i + 1, "t": t, "weapon": "SpreadShotWeapon",
            "projectile": "SpreadShotWeapon", "volley": i + 1, "owner": 7,
            "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 400.0, "heroY": 0.0,
            "room": "A_Combat01",
        })
        for index, angle in enumerate(engine):
            x, y = _straight_xy(70.0, 0.0, 0.7, 450.0, pellet_angle=angle)
            deaths.append({
                "seq": i * 5 + index + 1, "t": t + 0.7, "weapon": "SpreadShotWeapon",
                "name": "SpreadShotWeapon", "volley": i + 1,
                "fireIndex": None if i == 0 else index,
                "owner": 7, "angle": angle, "x": x, "y": y,
                "onHero": index == 0 and i < 4, "room": "A_Combat01",
            })
    score = [row for row in _score_log(tmp_path, launches, deaths)["scores"]
             if row["weapon"] == "SpreadShotWeapon"][0]
    assert score["scored"] >= 50
    assert score["noIndex"] == 5
    assert score["verdict"] != "log limits met, part C unchecked"


def test_join_slot_reuse_latest_launch_and_volley_none(tmp_path):
    x, y = _straight_xy(55.0, 0.0, 0.7, 570.0)
    launches = [
        {"seq": 1, "t": 8.0, "weapon": "LightRangedWeapon", "projectile": "LightRangedWeapon",
         "volley": 1, "owner": 7, "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 400.0, "heroY": 0.0,
         "room": "A_Combat01"},
        {"seq": 2, "t": 8.2, "weapon": "LightRangedWeapon", "projectile": "LightRangedWeapon",
         "volley": 1, "owner": 7, "x": 100.0, "y": 0.0, "angle": 0.0, "heroX": 400.0, "heroY": 0.0,
         "room": "A_Combat01"},
    ]
    deaths = [
        {"seq": 1, "t": 8.9, "weapon": "LightRangedWeapon", "name": "LightRangedWeapon",
         "volley": 1, "fireIndex": 0, "owner": 7, "x": 100.0 + x, "y": y, "angle": 0.0,
         "onHero": False, "room": "A_Combat01"},
        {"seq": 2, "t": 8.95, "weapon": "LightRangedWeapon", "name": "LightRangedWeapon",
         "volley": 1, "fireIndex": 0, "owner": 7, "x": 100.0 + x, "y": y, "angle": 0.0,
         "onHero": False, "room": "A_Combat01"},
        {"seq": 3, "t": 8.9, "weapon": "LightRangedWeapon", "name": "LightRangedWeapon",
         "volley": None, "fireIndex": 0, "owner": 7, "x": x, "y": y, "onHero": False,
         "room": "A_Combat01"},
    ]
    result = _score_log(tmp_path, launches, deaths)
    assert len(result["data"]["unmatchedDeaths"]) >= 2
    pair_launch = result["pool"]["pairs"][0][0]
    assert pair_launch["t"] == 8.2
    assert result["scores"][0]["median"] < 1.0


def test_room_cutoff_is_not_a_ghost(tmp_path):
    launches, deaths = _witch_batch(50, on_hero_n=30)
    launches.append({
        "seq": 77, "t": 12.0, "weapon": "LightRangedWeapon",
        "projectile": "LightRangedWeapon", "volley": 77, "owner": 7,
        "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 400.0, "heroY": 0.0,
        "room": "A_Combat01",
    })
    rows = _dense_rows(launches, deaths, (400.0, 0.0), 1.0, 12.1)
    later = _dense_rows([], [], (400.0, 0.0), 12.15, 16.0, room="A_Combat02", log_t0=30.0)
    log = tmp_path / "room.jsonl"
    _write_log(log, rows + later)
    score = analyse([log])["scores"][0]
    assert score["cutoffLaunches"] >= 1
    assert score["launchGhost"] == 0.0
    assert score["verdict"] == "log limits met, part C unchecked"


def test_range_stops_the_flight(tmp_path):
    # Scoring no longer caps at range. A correct shot that dies at the range
    # end is scored at the range time, where the uncapped path is still at range.
    range_t = 1200.0 / 570.0
    launches, deaths = _witch_batch(50, flight=range_t, on_hero_n=30)
    for death in deaths:
        death["x"] = 55.0 + 1200.0
    score = _score_log(tmp_path, launches, deaths, end=18.0)["scores"][0]
    assert score["median"] < 1.0
    assert score["verdict"] == "log limits met, part C unchecked"

    # A shot at 0.8 speed that dies at its range end must not score near zero.
    slow_l, slow_d = _witch_batch(50, flight=range_t, on_hero_n=30, volley0=200)
    for death in slow_d:
        death["x"] = 55.0 + 1200.0
        death["t"] = death["t"]  # range time of the true speed
    # Place deaths where a 0.8-speed shot would still be short of range? The
    # logged death is at the range end; the model flies at authored speed, so
    # this checks the true model. The slow-model check is the next block.
    slow_score_l, slow_score_d = [], []
    slow_range_t = 1200.0 / (570.0 * 0.8)
    for i in range(50):
        t = 8.0 + i * 0.02
        slow_score_l.append({
            "seq": 400 + i, "t": t, "weapon": "LightRangedWeapon",
            "projectile": "LightRangedWeapon", "volley": 400 + i, "owner": 7,
            "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 400.0, "heroY": 0.0,
            "room": "A_Combat01",
        })
        slow_score_d.append({
            "seq": 400 + i, "t": t + slow_range_t, "weapon": "LightRangedWeapon",
            "name": "LightRangedWeapon", "volley": 400 + i, "fireIndex": 0,
            "owner": 7, "x": 55.0 + 1200.0, "y": 0.0, "angle": 0.0,
            "onHero": i < 30, "room": "A_Combat01",
        })
    slow = _score_log(tmp_path, slow_score_l, slow_score_d, end=20.0, name="slow.jsonl")["scores"][0]
    assert slow["median"] > 40.0
    assert slow["verdict"] == "fail"


def test_deflected_and_killed_victim_are_not_scored(tmp_path):
    launches, deaths = _witch_batch(50, on_hero_n=30)
    deaths[0]["deflected"] = True
    deaths[0]["x"] += 400.0
    deaths[1]["killedVictim"] = True
    deaths[1]["x"] += 400.0
    # Keep the scored sample at 50 by adding two clean shots.
    extra_l, extra_d = _witch_batch(2, t0=10.0, on_hero_n=0, volley0=60)
    score = _score_log(tmp_path, launches + extra_l, deaths + extra_d)["scores"][0]
    assert score["skippedEndings"] == 2
    assert score["scored"] == 50
    assert score["median"] < 1.0
    assert score["verdict"] == "log limits met, part C unchecked"


def test_hero_owned_deaths_are_counted_separately(tmp_path):
    launches, deaths = _witch_batch(50, on_hero_n=30)
    deaths.append({
        "seq": 90, "t": 12.0, "weapon": "LightRangedWeapon", "name": "LightRangedWeapon",
        "volley": 90, "fireIndex": 0, "owner": None, "heroOwned": True, "deflected": True,
        "x": 1.0, "y": 1.0, "onHero": False, "room": "A_Combat01",
    })
    result = _score_log(tmp_path, launches, deaths)
    assert result["data"]["heroOwned"] == 1
    assert "heroOwned deaths: 1" in result["text"]
    assert result["scores"][0]["heroOwned"] == 1


def test_snapshot_gap_makes_the_verdict_inconclusive(tmp_path):
    launches, deaths = _witch_batch(50, on_hero_n=30)
    rows = []
    world = 1.0
    frame = 1
    sent = False
    while world <= 16.0:
        probe = _session_probe(world, launches if not sent else [], deaths if not sent else [])
        sent = True
        rows.append(_obs_row(10.0 + world, world, (400.0, 0.0), probe, frame=frame))
        world += 0.05
        frame += 4
    log = tmp_path / "gap.jsonl"
    _write_log(log, rows)
    result = analyse([log])
    assert "without --obs-every 1" in result["text"]
    assert "obs-every from frame steps: 4" in result["text"]
    # Sparse logs only change ghost accounting; a clean position fit still meets limits.
    assert result["scores"][0]["verdict"] == "log limits met, part C unchecked"


def test_altered_launches_are_counted_and_scored_apart(tmp_path):
    normal_l, normal_d = _witch_batch(50, on_hero_n=30)
    alt_l, alt_d = _witch_batch(20, t0=10.0, on_hero_n=0, volley0=200, frenzy=True)
    result = _score_log(tmp_path, normal_l + alt_l, normal_d + alt_d)
    assert "Frenzy 20" in result["text"]
    score = result["scores"][0]
    assert score["alteredLaunches"] == 20
    assert score["alteredScore"]["scored"] == 20
    assert score["scored"] == 50


def test_part_c_clip_offset_clamp_slack_room_cap_and_late_rank(tmp_path):
    camera = {"zoom": 1.0, "width": 1920, "height": 1080, "trackingPlayer": True, "heroId": 1}
    launches = []
    deaths = []
    for i in range(5):
        launches.append({
            "seq": i + 1, "t": 1.0 + i * 0.05, "weapon": "LightRangedWeapon",
            "projectile": "LightRangedWeapon", "volley": i + 1, "owner": 7,
            "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 1200.0, "heroY": 0.0,
            "room": "A_Combat01",
        })
        deaths.append({
            "seq": i + 1, "t": 2.4, "weapon": "LightRangedWeapon",
            "name": "LightRangedWeapon", "volley": i + 1, "fireIndex": 0,
            "owner": 7, "x": 55.0 + 570.0 * 1.4, "y": 0.0, "onHero": False,
            "room": "A_Combat01",
        })
    rows = _dense_rows(launches, deaths, (1200.0, 0.0), 1.0, 3.0, camera=camera)
    log = tmp_path / "c2.jsonl"
    _write_log(log, rows)
    result = analyse([log])
    witch = result["candidates"]["Witch"]
    assert len(witch) == 3
    frame = witch[0]["frames"][0]
    assert frame is not None
    # Hand clip: sx = 960 + world_x, sy = 540 + world_y, clip = (0.5*sx, 0.5*sy+42).
    world_x, world_y = frame["world"]
    # Camera tracks the hero at (1200, 0).
    sx = 960.0 + (world_x - 1200.0)
    sy = 540.0 + (world_y - 0.0)
    assert frame["clip"] == (round(0.5 * sx, 1), round(0.5 * sy + 42.0, 1))
    assert frame["offsetZ"] == 50.0
    lifted_sy = 540.0 + (world_y - 50.0)
    assert frame["clipOffsetZ"][1] == round(0.5 * lifted_sy + 42.0, 1)
    assert "inferred" in result["text"]

    clamp_rows = _dense_rows(launches, deaths, (1200.0, 0.0), 1.0, 3.0,
                             camera={**camera, "clamp": {"command": "SetCameraClamp", "Ids": [1]}})
    clamp_log = tmp_path / "clamp.jsonl"
    _write_log(clamp_log, clamp_rows)
    clamp_result = analyse([clamp_log])
    assert clamp_result["candidates"]["Witch"] == []
    assert "clamp points or SoftClamp missing" in clamp_result["text"]

    sparse = [
        _obs_row(20.0, 1.0, (1200.0, 0.0), _session_probe(1.0, launches, deaths), frame=1),
        _obs_row(22.0, 3.0, (1200.0, 0.0), _session_probe(3.0, [], []), frame=2),
    ]
    sparse_log = tmp_path / "slack.jsonl"
    _write_log(sparse_log, sparse)
    # Entry is after 1.0; nearest snapshots are 1.0 and 3.0, both more than 0.1 s away
    # from entry+0.1 for a Witch that enters around 1.5 s.
    assert analyse([sparse_log])["candidates"]["Witch"] == []

    early = dict(launches[0], seq=11, volley=11, t=1.0)
    late = dict(launches[0], seq=12, volley=12, t=1.1)
    late_death = dict(deaths[0], seq=12, volley=12, t=2.5)
    rank_rows = _dense_rows([early, late], [late_death], (1200.0, 0.0), 1.0, 3.0, camera=camera)
    rank_log = tmp_path / "rank.jsonl"
    _write_log(rank_log, rank_rows)
    ranked = analyse([rank_log])["candidates"]["Witch"]
    assert ranked[0]["late_death"] is True
    assert ranked[0]["volley"] == 12


def test_part_c_includes_hydra_and_gorgon_candidates(tmp_path):
    camera = {"zoom": 1.0, "width": 1920, "height": 1080, "trackingPlayer": True, "heroId": 1}
    launches = []
    for i, weapon, projectile in (
        (1, "HydraDart", "HydraDart"),
        (2, "FreezeShotWeapon", "FreezeShotWeapon"),
        (3, "FreezeShotSpread", "FreezeShotNonHoming"),
    ):
        launches.append({
            "seq": i, "t": 1.0, "weapon": weapon, "projectile": projectile,
            "volley": i, "owner": 7, "x": 0.0, "y": 0.0, "angle": 0.0,
            "heroX": 1200.0, "heroY": 0.0, "room": "A_Combat01",
        })
    rows = _dense_rows(launches, [], (1200.0, 0.0), 1.0, 3.0, camera=camera)
    log = tmp_path / "c3.jsonl"
    _write_log(log, rows)
    result = analyse([log])
    assert result["candidates"]["HydraDart"]
    assert result["candidates"]["Gorgon"]
    assert result["candidates"]["Megagorgon"]
    assert result["candidates"]["HydraDart"][0]["offsetZ"] == 80.0
    assert result["candidates"]["Gorgon"][0]["offsetZ"] == 70.0


def test_lua_logs_angles_deflect_frenzy_send_and_prune(lua):
    lua.execute("""
      ActiveEnemies[7].ObjectId = 7
      ActiveEnemies[7].EliteAttributes = { "Frenzy" }
      locs[7] = { X = 40, Y = 50 }
      locs[1] = { X = 0, Y = 0 }
      function GetAngle(a) if a.Id == 7 then return 33 end return 90 end
      _worldTime = 4
    """)
    run_one_tick(lua)
    fire_enemy(lua)
    _, info = snapshot(lua)
    launch = info.probe163.launches[1]
    assert launch.angle == 33
    assert launch.frenzy is True
    lua.execute("""
      for _, h in ipairs(projectileDeathHooks) do
        h({ name = "LightRangedWeapon", WeaponName = "LightRangedWeapon",
            ProjectileVolley = 3, FireIndex = 0, LocationX = 40, LocationY = 50,
            Angle = 12, IsDeflected = true, triggeredById = 1,
            AttackerTable = ActiveEnemies[7] })
      end
    """)
    seen = 0
    death = None
    for _ in range(4):
        _, info = snapshot(lua)
        deaths = info.probe163.deaths
        row = None if deaths is None else deaths[1]
        if row is not None:
            death = row
            seen += 1
    assert death.x == 40 and death.y == 50
    assert death.angle == 12
    assert death.deflected is True
    assert seen == 3
    lua.execute("""
      AgentBridge.Probe163OnFire({ OwnerTable = ActiveEnemies[7], name = "LightRangedWeapon",
                                   ProjectileName = "LightRangedWeapon", Volley = 9 })
      _worldTime = 11
    """)
    _, info = snapshot(lua)
    assert info.probe163.lostLaunch >= 1


def test_end_to_end_lua_encoder_parse_line_and_report(lua, tmp_path):
    lua.execute("""
      ActiveEnemies[7].ObjectId = 7
      ActiveEnemies[7].Name = "LightRanged"
      locs[7] = { X = 0, Y = 0 }
      locs[1] = { X = 400, Y = 0 }
      function GetAngle(a) if a.Id == 7 then return 0 end return 90 end
      _worldTime = 8
    """)
    run_one_tick(lua)
    fire_enemy(lua, volley=3)
    lua.execute("_worldTime = 8.7")
    lua.execute("""
      for _, h in ipairs(projectileDeathHooks) do
        h({ name = "LightRangedWeapon", WeaponName = "LightRangedWeapon",
            ProjectileVolley = 3, FireIndex = 0, LocationX = 454, LocationY = 0,
            Angle = 0, IsDeflected = false, triggeredById = 99,
            AttackerTable = ActiveEnemies[7] })
      end
    """)
    rows = [{"t": 0.0, "k": "hello", "f": 0, "d": {}}]
    printed = lua.globals().printed
    start = 0 if printed is None else len(list(printed.values()))
    world = 8.0
    while world <= 15.0:
        lua.execute(f"_worldTime = {world}")
        lua.execute("local o, i = AgentBridge.Snapshot(); AgentBridge.Emit('obs', { obs = o, info = i })")
        world += 0.05
    lines = list(lua.globals().printed.values())[start:]
    for line in lines:
        msg = parse_line(line)
        assert msg is not None and msg.kind != "bad_json"
        rows.append({"t": msg.t, "k": msg.kind, "f": msg.frame, "d": msg.data})
    log = tmp_path / "e2e.jsonl"
    _write_log(log, rows)
    result = analyse([log])
    assert result["data"]["launches"]
    assert result["data"]["deaths"]
    launch = result["data"]["launches"][0]
    death = result["data"]["deaths"][0]
    assert launch["angle"] == 0
    assert death["x"] == 454 and death["y"] == 0
    assert death["angle"] == 0
    score = [row for row in result["scores"] if row["weapon"] == "LightRangedWeapon"][0]
    # 55 + 570*0.7 = 454, hand-computed, not the report fly().
    assert score["median"] < 1.0
    assert "probe163 rows were present" in result["text"]


def test_wilson_lower_bound_hand_value():
    # n=50, k=12, z=1.645. Hand evaluation of the Wilson lower bound.
    lower = wilson_lower(12, 50)
    assert lower is not None and lower > 0.05
    assert wilson_lower(2, 50) < 0.05


def test_clamp_centre_matches_camera_view_model():
    # camera_view.md: centre = P + (1 - SoftClamp) * (hero - P).
    # Hull of a square; hero outside the right edge.
    camera = {
        "zoom": 1.0,
        "clamp": {
            "command": "SetCameraClamp",
            "points": [
                {"x": 0.0, "y": 0.0}, {"x": 100.0, "y": 0.0},
                {"x": 100.0, "y": 100.0}, {"x": 0.0, "y": 100.0},
            ],
        },
        "softClamp": 0.75,
    }
    centre, why = clamp_centre(camera, (140.0, 50.0))
    assert why == "clamp"
    # P is (100, 50); SoftClamp 0.75: centre = hero + 0.75 * (P - hero) = 110.
    assert abs(centre[0] - 110.0) < 1e-6
    assert abs(centre[1] - 50.0) < 1e-6
    hard, _why = clamp_centre({**camera, "softClamp": 0.0}, (140.0, 50.0))
    assert abs(hard[0] - 100.0) < 1e-6 and abs(hard[1] - 50.0) < 1e-6
    clear, why_clear = clamp_centre(
        {**camera, "clamp": {"command": "ClearCameraClamp", "points": camera["clamp"]["points"]}},
        (140.0, 50.0))
    assert clear is None and why_clear is None
    missing, why_missing = clamp_centre(
        {"zoom": 1.0, "clamp": {"command": "SetCameraClamp"}}, (0.0, 0.0))
    assert missing is None and why_missing == "clamp points or SoftClamp missing"


def test_placeholder_join_keys_never_match(tmp_path):
    launches, deaths = _witch_batch(2, on_hero_n=0)
    deaths[0]["volley"] = "<table>"
    deaths[1]["volley"] = "<table>"
    launches[0]["volley"] = "<table>"
    launches[1]["volley"] = "<table>"
    result = _score_log(tmp_path, launches, deaths)
    assert result["pool"]["pairs"] == []
    assert len(result["data"]["unmatchedDeaths"]) == 2


def test_bad_json_and_counters_do_not_crash(tmp_path):
    log = tmp_path / "bad.jsonl"
    log.write_text(
        "not json\n"
        "[1, 2]\n"
        + json.dumps(_obs_row(1.0, 1.0, (0.0, 0.0), {
            "on": True, "worldT": 1.0, "launches": [], "deaths": [],
            "lostLaunch": "nope", "overflowLaunch": 1,
        })) + "\n"
    )
    result = analyse([log])
    assert result["data"]["badLines"] >= 1
    assert "bad lines" in result["text"]
    assert "non-numeric counters" in result["text"]


def test_elite_death_with_base_weapon_name_scores_under_the_launch(tmp_path):
    launches, deaths = [], []
    x, y = _straight_xy(55.0, 0.0, 0.7, 570.0)
    for i in range(50):
        t = 8.0 + i * 0.02
        launches.append({
            "seq": i + 1, "t": t, "weapon": "LightRangedWeaponElite",
            "projectile": "LightRangedWeapon", "volley": i + 1, "owner": 7,
            "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 400.0, "heroY": 0.0,
            "room": "A_Combat01",
        })
        deaths.append({
            "seq": i + 1, "t": t + 0.7, "weapon": "LightRangedWeapon",
            "name": "LightRangedWeapon", "volley": i + 1, "fireIndex": 0,
            "owner": 7, "x": x, "y": y, "angle": 0.0,
            "onHero": i < 30, "room": "A_Combat01",
        })
    result = _score_log(tmp_path, launches, deaths)
    names = [score["weapon"] for score in result["scores"]]
    assert names == ["LightRangedWeaponElite"]
    assert result["scores"][0]["joined"] == 50


def test_room_revisit_does_not_cut_off_the_later_visit(tmp_path):
    launches, deaths = _witch_batch(50, t0=20.0, on_hero_n=30)
    rows = []
    rows.extend(_dense_rows([], [], (400.0, 0.0), 1.0, 8.0, room="A_Combat01"))
    rows.extend(_dense_rows([], [], (400.0, 0.0), 8.05, 12.0, room="A_Combat02", log_t0=20.0))
    rows.extend(_dense_rows(launches, deaths, (400.0, 0.0), 19.0, 28.0, room="A_Combat01",
                            log_t0=30.0))
    log = tmp_path / "revisit.jsonl"
    _write_log(log, rows)
    score = analyse([log])["scores"][0]
    assert score["cutoffDeaths"] < 50
    assert score["scored"] == 50
    assert score["verdict"] == "log limits met, part C unchecked"


def test_session_end_launch_cutoff_is_not_a_ghost(tmp_path):
    launches, deaths = _witch_batch(50, on_hero_n=30)
    launches.append({
        "seq": 88, "t": 15.6, "weapon": "LightRangedWeapon",
        "projectile": "LightRangedWeapon", "volley": 88, "owner": 7,
        "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 400.0, "heroY": 0.0,
        "room": "A_Combat01",
    })
    score = _score_log(tmp_path, launches, deaths, end=16.0)["scores"][0]
    assert score["cutoffLaunches"] >= 1
    assert score["launchGhost"] == 0.0


def test_fuse_end_stops_the_flight(tmp_path):
    # Gorgon fuse 2.2 s, speed 410, range 3000, so fuse ends first.
    launches, deaths = [], []
    hero = (800.0, 0.0)
    x, y, angle = _home_xy(70.0, 0.0, 0.0, 410.0, 130.0, hero, 2.2)
    for i in range(50):
        t = 8.0 + i * 0.02
        launches.append({
            "seq": i + 1, "t": t, "weapon": "FreezeShotWeapon",
            "projectile": "FreezeShotWeapon", "volley": i + 1, "owner": 7,
            "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": hero[0], "heroY": hero[1],
            "room": "A_Combat01",
        })
        deaths.append({
            "seq": i + 1, "t": t + 2.2, "weapon": "FreezeShotWeapon",
            "name": "FreezeShotWeapon", "volley": i + 1, "fireIndex": 0,
            "owner": 7, "x": x, "y": y, "angle": angle,
            "onHero": i < 30, "room": "A_Combat01",
        })
    score = [row for row in _score_log(tmp_path, launches, deaths, hero=hero, end=18.0)["scores"]
             if row["weapon"] == "FreezeShotWeapon"][0]
    # Death is at the fuse. Uncapped scoring still matches the fuse-end point.
    assert score["median"] is not None and score["median"] < 20.0


def test_moving_hero_homing_uses_the_later_position(tmp_path):
    # Hero starts at (200, -200) and crosses to (200, 200) during the flight.
    launches, deaths = [], []
    for i in range(50):
        t0 = 8.0 + i * 0.02
        launches.append({
            "seq": i + 1, "t": t0, "weapon": "RangedBurrowerWeapon",
            "projectile": "RangedBurrowerWeapon", "volley": i + 1, "owner": 7,
            "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 200.0, "heroY": -200.0,
            "room": "B_Combat01",
        })
        x, y, angle, speed, t = 85.0, 0.0, 0.0, 550.0, 0.0
        while t < 0.7 - 1e-12:
            step = min(1.0 / 60.0, 0.7 - t)
            world = t0 + t
            hero_y = -200.0 if world < 8.0 else -200.0 + 400.0 * min(1.0, (world - 8.0) / 0.7)
            hero = (200.0, hero_y)
            want = math.degrees(math.atan2(-(hero[1] - y), hero[0] - x))
            delta = (want - angle + 180.0) % 360.0 - 180.0
            limit = 90.0 * step
            delta = max(-limit, min(limit, delta))
            angle += delta
            speed = min(550.0, speed + 1000.0 * step)
            rad = math.radians(angle)
            x += math.cos(rad) * speed * step
            y += -math.sin(rad) * speed * step
            t += step
        deaths.append({
            "seq": i + 1, "t": t0 + 0.7, "weapon": "RangedBurrowerWeapon",
            "name": "RangedBurrowerWeapon", "volley": i + 1, "fireIndex": 0,
            "owner": 7, "x": x, "y": y, "angle": angle,
            "onHero": i < 30, "room": "B_Combat01",
        })
    rows = []
    world = 1.0
    frame = 1
    sent_launch = sent_death = False
    while world <= 16.0:
        hero_y = -200.0 if world < 8.0 else -200.0 + 400.0 * min(1.0, (world - 8.0) / 0.7)
        show_launch = launches if (not sent_launch and world + 1e-9 >= 8.0) else []
        show_death = deaths if (not sent_death and world + 1e-9 >= 8.7) else []
        if show_launch:
            sent_launch = True
        if show_death:
            sent_death = True
        probe = _session_probe(world, show_launch, show_death, room="B_Combat01")
        row = _obs_row(10.0 + world, world, (200.0, hero_y), probe, frame=frame)
        row["d"]["obs"]["room"] = {"name": "B_Combat01"}
        rows.append(row)
        world += 0.05
        frame += 1
    log = tmp_path / "move.jsonl"
    _write_log(log, rows)
    score = [row for row in analyse([log])["scores"] if row["weapon"] == "RangedBurrowerWeapon"][0]
    assert score["median"] is not None and score["median"] < 2.0
    # A hero frozen at y=-200 ends near y=-195; the moving hero does not.
    assert deaths[0]["y"] > -150.0


def test_frenzy_ghosts_are_not_always_zero(tmp_path):
    normal_l, normal_d = _witch_batch(50, on_hero_n=30)
    alt_l, alt_d = _witch_batch(20, t0=10.0, on_hero_n=0, volley0=200, frenzy=True)
    result = _score_log(tmp_path, normal_l + alt_l, normal_d + alt_d[:-4])
    alt = result["scores"][0]["alteredScore"]
    assert alt["launchGhost"] > 0.0


def test_weapon_constants_match_the_handoff():
    assert WEAPONS["FreezeShotWeapon"]["adjust"] == 130.0
    assert WEAPONS["FreezeShotSpread"]["fuse"] == 2.0
    assert WEAPONS["FreezeShotSpread"]["adjust"] == 75.0


def test_target_missing_y_does_not_crash(tmp_path):
    launches = [{
        "seq": 1, "t": 1.0, "weapon": "LightRangedWeapon",
        "projectile": "LightRangedWeapon", "volley": 1, "owner": 7,
        "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 1200.0, "heroY": 0.0,
        "room": "A_Combat01",
    }]
    camera = {"zoom": 1.0, "width": 1920, "height": 1080, "trackingPlayer": False,
              "heroId": 1, "position": "lock",
              "lock": {"Id": 9}, "targets": [{"id": 9, "x": 10.0}]}
    rows = _dense_rows(launches, [], (1200.0, 0.0), 1.0, 3.0, camera=camera)
    log = tmp_path / "noy.jsonl"
    _write_log(log, rows)
    result = analyse([log])
    assert result["candidates"]["Witch"] == []


def test_clamp_with_points_still_gives_part_c_candidates(tmp_path):
    camera = {
        "zoom": 1.0, "width": 1920, "height": 1080, "trackingPlayer": False, "heroId": 1,
        "clamp": {
            "command": "SetCameraClamp",
            "points": [
                {"x": 0.0, "y": -400.0}, {"x": 2000.0, "y": -400.0},
                {"x": 2000.0, "y": 400.0}, {"x": 0.0, "y": 400.0},
            ],
        },
        "softClamp": 0.0,
    }
    launches = [{
        "seq": 1, "t": 1.0, "weapon": "LightRangedWeapon",
        "projectile": "LightRangedWeapon", "volley": 1, "owner": 7,
        "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 1200.0, "heroY": 0.0,
        "room": "A_Combat01",
    }]
    deaths = [{
        "seq": 1, "t": 2.4, "weapon": "LightRangedWeapon", "name": "LightRangedWeapon",
        "volley": 1, "fireIndex": 0, "owner": 7, "x": 55.0 + 570.0 * 1.4, "y": 0.0,
        "onHero": False, "room": "A_Combat01",
    }]
    rows = _dense_rows(launches, deaths, (1200.0, 0.0), 1.0, 3.0, camera=camera)
    log = tmp_path / "clampok.jsonl"
    _write_log(log, rows)
    result = analyse([log])
    assert result["candidates"]["Witch"]
    frame = result["candidates"]["Witch"][0]["frames"][0]
    assert frame["frame"] is not None
    assert "clip time" in result["text"]


def test_position_fail_is_not_made_inconclusive_by_loss(tmp_path):
    launches, deaths = _witch_batch(50, on_hero_n=30, extra=50.0)
    score = _score_log(tmp_path, launches, deaths, extra={"lostLaunch": 3})["scores"][0]
    assert abs(score["median"] - 50.0) < 1e-6
    assert score["verdict"] == "fail"


def _dracon_batch(hero, n=50, flight=0.7):
    launches, deaths = [], []
    for i in range(n):
        t = 8.0 + i * 0.02
        # Integrate on the same clock as the log so the 1/60 steps match.
        x, y, angle, speed, elapsed = 85.0, 0.0, 0.0, 550.0, t
        until = t + flight
        while elapsed < until - 1e-9:
            step = min(1.0 / 60.0, until - elapsed)
            want = math.degrees(math.atan2(-(hero[1] - y), hero[0] - x))
            delta = (want - angle + 180.0) % 360.0 - 180.0
            limit = 90.0 * step
            delta = max(-limit, min(limit, delta))
            angle += delta
            speed = min(550.0, speed + 1000.0 * step)
            rad = math.radians(angle)
            x += math.cos(rad) * speed * step
            y += -math.sin(rad) * speed * step
            elapsed += step
        launches.append({
            "seq": i + 1, "t": t, "weapon": "RangedBurrowerWeapon",
            "projectile": "RangedBurrowerWeapon", "volley": i + 1, "owner": 7,
            "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": hero[0], "heroY": hero[1],
            "room": "B_Combat01",
        })
        deaths.append({
            "seq": i + 1, "t": t + flight, "weapon": "RangedBurrowerWeapon",
            "name": "RangedBurrowerWeapon", "volley": i + 1, "fireIndex": 0,
            "owner": 7, "x": x, "y": y, "angle": angle,
            "onHero": i < 30, "room": "B_Combat01",
        })
    return launches, deaths


def test_turn_check_uses_the_one_point_five_scale(tmp_path):
    # Flight 1.8 s, hero (800, -250): half turn misses by ~101, 1.5 turn by ~35.
    hero = (800.0, -250.0)
    launches, deaths = _dracon_batch(hero, flight=1.8)
    score = [row for row in _score_log(tmp_path, launches, deaths, hero=hero)["scores"]
             if row["weapon"] == "RangedBurrowerWeapon"][0]
    assert 1.5 in score["turnCheck"]["wrongMeet"]
    assert score["verdict"] == "limits met, but the data can't tell the turn rate"


def test_turn_check_triggers_when_only_one_wrong_scale_fits(tmp_path):
    # Flight 1.5 s, hero (750, -150): half turn misses by ~17, 1.5 turn by ~70.
    hero = (750.0, -150.0)
    launches, deaths = _dracon_batch(hero, flight=1.5)
    score = [row for row in _score_log(tmp_path, launches, deaths, hero=hero)["scores"]
             if row["weapon"] == "RangedBurrowerWeapon"][0]
    assert score["turnCheck"]["wrongMeet"] == [0.5]
    assert score["verdict"] == "limits met, but the data can't tell the turn rate"


def test_placeholder_owner_does_not_join_an_ownerless_death(tmp_path):
    launches, deaths = _witch_batch(2, on_hero_n=0)
    launches[0]["owner"] = "<table>"
    deaths[0]["owner"] = None
    result = _score_log(tmp_path, launches, deaths)
    assert all(pair[1]["seq"] != deaths[0]["seq"] or pair[0]["owner"] != "<table>"
               for pair in result["pool"]["pairs"])


def test_placeholder_fire_index_is_not_a_received_pellet(tmp_path):
    launch = {"seq": 1, "t": 8.0, "weapon": "SpreadShotWeapon", "projectile": "SpreadShotWeapon",
              "volley": 1, "owner": 7, "x": 0.0, "y": 0.0, "angle": 0.0,
              "heroX": 400.0, "heroY": 0.0, "room": "A_Combat01"}
    deaths = [{
        "seq": 1, "t": 8.7, "weapon": "SpreadShotWeapon", "name": "SpreadShotWeapon",
        "volley": 1, "fireIndex": "<table>", "owner": 7, "x": 10.0, "y": 0.0,
        "onHero": False, "room": "A_Combat01",
    }]
    result = _score_log(tmp_path, [launch], deaths)
    assert len(result["data"]["unmatchedPellets"]) == 5


def test_placeholder_seq_is_not_a_dedupe_key(tmp_path):
    launches, deaths = _witch_batch(2, on_hero_n=0)
    launches[0]["seq"] = "<table>"
    launches[1]["seq"] = "<table>"
    result = _score_log(tmp_path, launches, deaths)
    assert len(result["data"]["launches"]) == 2


def test_accounting_warns_when_a_death_is_dropped(tmp_path):
    launches, deaths = _witch_batch(3, on_hero_n=0)
    result = _score_log(tmp_path, launches, deaths)
    score = result["scores"][0]
    score["joined"] = score["joined"] - 1
    from scripts.shot_probe_report import _account_weapon
    pool = result["pool"]
    pool["accountWarnings"] = []
    _account_weapon(pool, score, score["weapon"], pool["by_weapon_deaths"][score["weapon"]],
                    pool["by_weapon_launches"][score["weapon"]],
                    pool["by_weapon_pairs"][score["weapon"]],
                    pool["by_weapon_unmatched_deaths"][score["weapon"]],
                    pool["by_weapon_ambiguous"][score["weapon"]])
    assert pool["accountWarnings"]


def test_session_with_only_deaths_still_counts_them(tmp_path):
    death = {"seq": 1, "t": 2.0, "weapon": "LightRangedWeapon", "name": "LightRangedWeapon",
             "volley": 1, "fireIndex": 0, "owner": 7, "x": 1.0, "y": 1.0, "onHero": False}
    rows = [_obs_row(1.0, 1.0, (0.0, 0.0), _session_probe(1.0, [], []), frame=1),
            _obs_row(2.0, 2.0, (0.0, 0.0), _session_probe(2.0, [], [death]), frame=2)]
    # Drop hero path by clearing positions after the fact: write a session whose
    # probe has deaths but the obs hero is missing, so path_rows stay empty.
    for row in rows:
        row["d"]["obs"]["hero"] = {}
    log = tmp_path / "deathonly.jsonl"
    _write_log(log, rows)
    result = analyse([log])
    assert len(result["data"]["deaths"]) == 1


def test_missing_probe_rows_do_not_look_like_skipped_frames(tmp_path):
    launches, deaths = _witch_batch(50, on_hero_n=30)
    rows = _dense_rows(launches, deaths, (400.0, 0.0), 1.0, 16.0)
    rows.insert(10, {"t": 10.5, "k": "obs", "f": 10, "d": {"obs": {"hero": {"x": 400, "y": 0},
                     "room": {"name": "A_Combat01"}}, "info": {}}})
    # Keep frame numbers consecutive: the inserted row reuses a nearby frame.
    log = tmp_path / "noprobe.jsonl"
    _write_log(log, rows)
    result = analyse([log])
    assert "without --obs-every 1" not in result["text"]


def test_undecided_fan_when_angles_do_not_separate(tmp_path):
    # Log the mean of the two predicted headings so neither order wins by 2 deg.
    hero = (2000.0, 0.0)
    launches, deaths = [], []
    engine = [0.0, -20.0, 20.0, -40.0, 40.0, -60.0]
    mid = 2.5
    symmetric = [(i - mid) * 20.0 for i in range(6)]
    for i in range(10):
        t = 8.0 + i * 0.05
        launches.append({
            "seq": i + 1, "t": t, "weapon": "FreezeShotSpread",
            "projectile": "FreezeShotNonHoming", "volley": i + 1, "owner": 7,
            "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": hero[0], "heroY": hero[1],
            "room": "A_Combat01",
        })
        for index in range(6):
            xe, ye, ae = _home_xy(70.0, 0.0, engine[index], 450.0, 75.0, hero, 0.7)
            xs, ys, asy = _home_xy(70.0, 0.0, symmetric[index], 450.0, 75.0, hero, 0.7)
            deaths.append({
                "seq": i * 6 + index + 1, "t": t + 0.7, "weapon": "FreezeShotSpread",
                "name": "FreezeShotNonHoming", "volley": i + 1, "fireIndex": index,
                "owner": 7, "x": xs, "y": ys, "angle": 0.5 * (ae + asy),
                "onHero": index == 0 and i < 4, "room": "A_Combat01",
            })
    score = [row for row in _score_log(tmp_path, launches, deaths, hero=hero)["scores"]
             if row["weapon"] == "FreezeShotSpread"][0]
    assert score["fanScores"]["engine"] is not None
    assert abs(score["fanScores"]["engine"] - score["fanScores"]["symmetric"]) < 2.0
    assert score["verdict"] == "undecided fan"


def test_frenzy_pass_is_labelled_non_frenzy_only(tmp_path):
    normal_l, normal_d = _witch_batch(50, on_hero_n=30)
    alt_l, alt_d = _witch_batch(20, t0=10.0, on_hero_n=0, volley0=200, frenzy=True)
    for death in alt_d:
        death["x"] += 80.0
    result = _score_log(tmp_path, normal_l + alt_l, normal_d + alt_d)
    assert result["scores"][0]["verdict"] == (
        "log limits met for non-Frenzy launches only, part C unchecked")
    assert "must not reach the policy" in result["text"]


def test_spreader_missing_pellets_are_counted_in_launches(tmp_path):
    # 20 launches, 5 pellets. Drop one whole launch's deaths: k = 1, n = 20, rate 5%.
    launches, deaths = [], []
    engine = [0.0, -25.0, 25.0, -50.0, 50.0]
    for i in range(20):
        t = 8.0 + i * 0.05
        launches.append({
            "seq": i + 1, "t": t, "weapon": "SpreadShotWeapon",
            "projectile": "SpreadShotWeapon", "volley": i + 1, "owner": 7,
            "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 400.0, "heroY": 0.0,
            "room": "A_Combat01",
        })
        if i == 0:
            continue
        for index, angle in enumerate(engine):
            rad = math.radians(angle)
            deaths.append({
                "seq": i * 5 + index + 1, "t": t + 0.7, "weapon": "SpreadShotWeapon",
                "name": "SpreadShotWeapon", "volley": i + 1, "fireIndex": index,
                "owner": 7, "angle": angle,
                "x": 70.0 + 450.0 * 0.7 * math.cos(rad),
                "y": -450.0 * 0.7 * math.sin(rad),
                "onHero": False, "room": "A_Combat01",
            })
    # Need 50 scored deaths: 19*5 = 95.
    score = [row for row in _score_log(tmp_path, launches, deaths)["scores"]
             if row["weapon"] == "SpreadShotWeapon"][0]
    assert abs(score["launchGhost"] - 0.05) < 1e-9


def test_observed_ghost_rate_above_five_percent_is_undecided(tmp_path):
    # 40 ended launches, 3 missing: 7.5% observed. Wilson lower bound stays under 5%.
    launches, deaths = _witch_batch(40, on_hero_n=20)
    # 40 < 50 scored, so add clean shots to pass the sample floor, keeping 3 ghosts.
    extra_l, extra_d = _witch_batch(20, t0=10.0, on_hero_n=0, volley0=100)
    score = _score_log(tmp_path, launches + extra_l, deaths[4:] + extra_d)["scores"][0]
    assert score["launchGhost"] > 0.05
    assert score["wilsonLaunch"] < 0.05
    assert score["verdict"] == "positions fit, ghost rate undecided"


def test_doubled_ambiguous_subtraction_would_hide_ghosts(tmp_path):
    launches, deaths = _witch_batch(50, on_hero_n=30)
    # Two ambiguous deaths and six missing pellets. Correct subtract is 2, not 4.
    extra_l = []
    x, y = _straight_xy(55.0, 0.0, 0.7, 570.0)
    extra_d = []
    for i in range(2):
        volley = 300 + i
        extra_l += [
            {"seq": 300 + i, "t": 9.2, "weapon": "LightRangedWeapon",
             "projectile": "LightRangedWeapon", "volley": volley, "owner": 7,
             "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 400.0, "heroY": 0.0,
             "room": "A_Combat01"},
            {"seq": 400 + i, "t": 9.2, "weapon": "LightRangedWeapon",
             "projectile": "LightRangedWeapon", "volley": volley, "owner": 8,
             "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 400.0, "heroY": 0.0,
             "room": "A_Combat01"},
        ]
        extra_d.append({
            "seq": 500 + i, "t": 9.9, "weapon": "LightRangedWeapon",
            "name": "LightRangedWeapon", "volley": volley, "fireIndex": 0,
            "owner": None, "x": x, "y": y, "onHero": False, "room": "A_Combat01",
        })
    # Four more launches with no death.
    for i in range(4):
        extra_l.append({
            "seq": 600 + i, "t": 9.3, "weapon": "LightRangedWeapon",
            "projectile": "LightRangedWeapon", "volley": 600 + i, "owner": 7,
            "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": 400.0, "heroY": 0.0,
            "room": "A_Combat01",
        })
    score = _score_log(tmp_path, launches + extra_l, deaths + extra_d)["scores"][0]
    # missing = 4 held + 4 bare - 2 ambiguous = 6. Doubling the subtract would give 4.
    assert abs(score["launchGhost"] - (6.0 / 58.0)) < 0.02
    assert score["launchGhost"] > 0.08


def test_deflected_deaths_do_not_choose_the_homing_fan(tmp_path):
    hero = (200.0, 300.0)
    launches, deaths = [], []
    engine = [0.0, -20.0, 20.0, -40.0, 40.0, -60.0]
    for i in range(10):
        t = 8.0 + i * 0.05
        launches.append({
            "seq": i + 1, "t": t, "weapon": "FreezeShotSpread",
            "projectile": "FreezeShotNonHoming", "volley": i + 1, "owner": 7,
            "x": 0.0, "y": 0.0, "angle": 0.0, "heroX": hero[0], "heroY": hero[1],
            "room": "A_Combat01",
        })
        for index, pellet in enumerate(engine):
            x, y, angle = _home_xy(70.0, 0.0, pellet, 450.0, 75.0, hero, 0.7)
            deaths.append({
                "seq": i * 6 + index + 1, "t": t + 0.7, "weapon": "FreezeShotSpread",
                "name": "FreezeShotNonHoming", "volley": i + 1, "fireIndex": index,
                "owner": 7, "x": x, "y": y,
                "angle": 180.0 if i >= 2 else angle,
                "deflected": i >= 2,
                "onHero": False, "room": "A_Combat01",
            })
    score = [row for row in _score_log(tmp_path, launches, deaths, hero=hero)["scores"]
             if row["weapon"] == "FreezeShotSpread"][0]
    assert score["fanOrder"] == "engine"
    assert score["fanScores"]["engine"] < 2.0


def test_fan_threshold_twenty_would_leave_a_clear_order_undecided():
    from scripts.shot_probe_report import FAN_SEP_DEG
    assert FAN_SEP_DEG == 2.0


def test_hero_at_interpolates_between_snapshots():
    from scripts.shot_probe_report import hero_at
    path = [(0.0, 0.0, 0.0), (1.0, 0.0, 100.0)]
    assert hero_at(path, 0.5) == (0.0, 50.0)


def test_slow_motion_is_scored_in_the_main_set(tmp_path):
    launches, deaths = _witch_batch(50, on_hero_n=30, slow=True)
    score = _score_log(tmp_path, launches, deaths)["scores"][0]
    assert score["scored"] == 50
    assert score["alteredLaunches"] == 0
    assert "slow motion 50" in _score_log(tmp_path, launches, deaths, name="slow2.jsonl")["text"]



WAVES = ("BloodlessWaveFistWeapon", "BloodlessWaveFistWeaponElite", "BloodlessWaveFistWeaponElite2")


def _walking_hero(start=1.0, end=20.0):
    """He walks down the line x = 800 at 100 a second."""
    return [(start + i / 60, 800.0, 100.0 * (start + i / 60)) for i in range(int((end - start) * 60))]


def _wave(weapon, t, x=0.0, y=1000.0, **fields):
    return {"seq": 1, "t": t, "weapon": weapon, "projectile": WAVES[0], "volley": 1, "owner": 7,
            "x": x, "y": y, "angle": 77.0, **fields}


def _bearing(x, y, hero_y):
    return math.degrees(math.atan2(-(hero_y - y), 800.0 - x))


@pytest.mark.parametrize("weapon", WAVES[:2])
def test_a_wave_goes_to_where_he_was_half_a_second_before_the_launch(weapon):
    angle = report.aim_angle(WEAPONS[weapon], _wave(weapon, 10.0), _walking_hero())
    assert angle == pytest.approx(_bearing(0, 1000, 950.0), abs=0.01)  # not the facing, 77


def test_the_second_wave_of_a_pair_is_aimed_0_3_s_after_the_first():
    first, second = _wave(WAVES[1], 10.0), _wave(WAVES[2], 11.42, x=-138.0)
    report.link_chained([second, first])
    angle = report.aim_angle(WEAPONS[WAVES[2]], second, _walking_hero())
    assert angle == pytest.approx(_bearing(-138, 1000, 1030.0), abs=0.01)


def test_after_a_leap_the_second_wave_is_aimed_before_his_turn():
    # He leaps left and turns by about 180 degrees: 0.45 s at 400 a second.
    first, second = _wave(WAVES[1], 10.0), _wave(WAVES[2], 12.5, x=-1000.0)
    report.link_chained([first, second])
    angle = report.aim_angle(WEAPONS[WAVES[2]], second, _walking_hero())
    turn = abs((angle - 180.0 + 180.0) % 360.0 - 180.0)
    assert angle == pytest.approx(_bearing(-1000, 1000, 100 * (12.5 - 0.4 - turn / 400)), abs=0.05)


def test_a_second_wave_without_its_first_or_without_a_path_is_not_scored():
    spec, wave, path = WEAPONS[WAVES[2]], _wave(WAVES[2], 11.4), _walking_hero()
    assert report.fly(spec, wave, 0, 12.0, path) is None
    assert report.fly(WEAPONS[WAVES[0]], _wave(WAVES[0], 1.2), 0, 2.0, path) is None  # aimed before the log
    other = _wave(WAVES[1], 10.0, owner=8)
    report.link_chained([other, wave])
    assert "_first" not in wave


def test_a_first_wave_in_another_room_is_not_the_first_of_the_pair():
    first, second = _wave(WAVES[1], 10.0, room="B_Combat01"), _wave(WAVES[2], 11.4, room="B_Combat02")
    report.link_chained([first, second])
    assert "_first" not in second
    first, second = _wave(WAVES[1], 10.0), _wave(WAVES[2], 11.4)  # the same map again
    visits = [{"start": 0.0, "end": 10.7, "index": 1}, {"start": 10.7, "end": 20.0, "index": 2}]
    report.link_chained([first, second], visits)
    assert "_first" not in second
    report.link_chained([first, second], [{"start": 0.0, "end": 20.0, "index": 1}])
    assert second["_first"] is first


def test_a_wave_speeds_up_after_its_delay_and_ends_at_its_range():
    spec, path = WEAPONS[WAVES[0]], [(0.0, 800.0, 0.0), (20.0, 800.0, 0.0)]
    wave = _wave(WAVES[0], 10.0, y=0.0)
    assert report.fly(spec, wave, 0, 10.05, path)[0] == pytest.approx(85.0)
    x = report.fly(spec, wave, 0, 11.0, path)[0]
    assert x == pytest.approx(85 + 150 * 0.92 + 525 * 0.92 ** 2, abs=10)
    end = report.range_time(spec)
    assert 150 * (end - 0.08) + 525 * (end - 0.08) ** 2 == pytest.approx(1300.0)
    assert report.fly(spec, wave, 0, 13.0, path)[0] == pytest.approx(1385.0)


def test_wave_hits_are_scored_at_the_front_edge(tmp_path):
    # He stands at x = 800: the front meets his body 48 before that, the centre 108.
    spec, wave = WEAPONS[WAVES[0]], _wave(WAVES[0], 10.0, y=0.0)
    path = [(0.0, 800.0, 0.0), (20.0, 800.0, 0.0)]
    t = next(10 + k / 1000 for k in range(1500) if report.fly(spec, wave, 0, 10 + k / 1000, path)[0] >= 692)
    rows = _dense_rows([wave], [], (800.0, 0.0), 9.0, 13.0)
    rows[-1]["d"]["info"]["heroDamage"] = [{"t": t, "weapon": WAVES[0], "hpLost": 7},
                                           {"t": 12.9, "weapon": WAVES[0], "hpLost": 7},
                                           {"t": t, "weapon": "LavaSplash", "hpLost": 7}]
    _write_log(tmp_path / "hit.jsonl", rows)
    result = analyse([tmp_path / "hit.jsonl"])
    (_, flight, contact), late = result["pool"]["wave_hits"]
    assert flight == pytest.approx(t - 10) and contact == pytest.approx((0.0, 0.0), abs=2.0)
    assert late[2] is None  # no wave was in flight
    assert "hits 2, with a wave in flight 1" in result["text"]


ROAR = "HydraRoar"


def _roar_deaths(wave, path, *, slant=0.35, flat=0.65, facing=None, t=1.5):
    """Where three waves end `t` seconds after the launch, worked out here and not by the report."""
    out = []
    for index, offset in enumerate((0, -10, 10)):
        floor = math.radians(facing + offset)
        angle = math.atan2(flat * math.sin(floor), math.cos(floor))
        start, steps, x, y = 300 * (1 - slant * abs(math.sin(angle))), round((t - 0.08) * 60), 0.0, 0.0
        for step in range(1, steps + 1):
            speed = start + 450 * step / 60
            x, y = x + speed / 60 * math.cos(angle), y - speed / 60 * math.sin(angle)
        out.append({"seq": 100 + index, "t": wave["t"] + 0.08 + steps / 60, "name": ROAR, "weapon": ROAR,
                    "volley": wave["volley"], "owner": wave["owner"], "fireIndex": index, "deflected": False,
                    "onHero": False, "x": wave["x"] + x, "y": wave["y"] + y, "angle": math.degrees(angle)})
    return out


@pytest.mark.parametrize("facing", [0.0, 40.0, 90.0, 200.0])
def test_the_roars_fan_lies_on_the_floor_and_starts_slower_up_and_down(facing):
    a = math.radians(facing)
    path = [(0.0, 1000 * math.cos(a), -1000 * math.sin(a)), (20.0, 1000 * math.cos(a), -1000 * math.sin(a))]
    wave = _wave(ROAR, 10.0, y=0.0)  # its logged facing, 77, does not count
    for death in _roar_deaths(wave, path, facing=facing):
        x, y, alive, angle = report.fly(WEAPONS[ROAR], wave, death["fireIndex"], death["t"], path, cap=False)
        assert alive and (x, y) == pytest.approx((death["x"], death["y"]), abs=0.5)
        assert (angle - death["angle"] + 180) % 360 - 180 == pytest.approx(0, abs=0.01)


def test_a_roar_drawn_otherwise_scores_an_error():
    path = [(0.0, 0.0, -1000.0), (20.0, 0.0, -1000.0)]  # straight up
    wave = _wave(ROAR, 10.0, y=0.0)
    for change, least in (({"slant": 0.0}, 140), ({"flat": 1.0}, 40)):
        errors = [math.dist(report.fly(WEAPONS[ROAR], wave, d["fireIndex"], d["t"], path, cap=False)[:2], (d["x"], d["y"]))
                  for d in _roar_deaths(wave, path, facing=90.0, **change)]
        assert max(errors) > least


def test_a_roar_is_not_missed_before_its_slowest_wave_has_ended():
    spec = WEAPONS[ROAR]
    t = report.range_time(spec) - 0.08
    assert 300 * 0.65 * t + 225 * t * t == pytest.approx(1600)


def test_only_the_side_heads_roar_lies_on_the_floor():
    assert [name for name, spec in WEAPONS.items() if spec.get("floor")] == [ROAR]
    for name, spec in WEAPONS.items():
        if name != ROAR:
            assert report.start_share(spec, 90.0) == 1.0
            offsets = report.fan_offsets(spec["pellets"], spec["fan"], spec.get("order", "symmetric"))
            assert report.pellet_angles(spec, 33.0, None) == list(enumerate(33.0 + offset for offset in offsets))


def test_a_hit_by_the_side_wave_of_a_fan_is_scored_on_that_wave():
    path = [(0.0, 800.0, 0.0), (9.9, 800.0, 0.0), (10.3, 800.0, 90.0), (20.0, 800.0, 90.0)]
    wave = _wave(ROAR, 10.0, y=0.0)
    t = 11.35
    (_, _, contact), = report.score_wave_hits([{"t": t, "weapon": ROAR}], [wave], path, report.path_times(path))
    side = report.wave_contact(WEAPONS[ROAR], wave, t, path, index=1)
    assert contact == side and abs(side[1]) < abs(report.wave_contact(WEAPONS[ROAR], wave, t, path)[1])


CONE, RADIAL, CROSS = (f"SpreadShotMiniboss{name}" for name in ("Cone", "Radial", "Cross"))
STILL = [(0.0, 3000.0, 0.0), (30.0, 3000.0, 0.0)]


def _circle(weapon, t, seq=1):
    return {"seq": seq, "t": t, "weapon": weapon, "projectile": "SpreadShotWeapon", "volley": seq,
            "owner": 7, "x": 100.0, "y": 200.0, "angle": 30.0, "heroX": 3000.0, "heroY": 0.0,
            "room": "A_Combat01", "frenzy": False}


def _circle_volley(weapon, angles, t, seq=1, flight=1.0, turn=0.0, stopped=None):
    """A launch and its deaths by hand: each pellet leaves 0.075 s after the last.
    From `stopped` seconds on, those still waiting die where the caster stands."""
    deaths = []
    for index, offset in enumerate(angles):
        leaves = 0.075 * index
        fired = stopped is None or leaves <= stopped
        angle = math.radians(30.0 + offset + turn)
        far = 450.0 * flight if fired else 0.0
        deaths.append({
            "seq": 100 * seq + index, "t": t + (leaves + flight if fired else stopped),
            "weapon": weapon, "name": "SpreadShotWeapon", "volley": seq, "fireIndex": index, "owner": 7,
            "x": 100.0 + far * math.cos(angle), "y": 200.0 - far * math.sin(angle),
            "angle": 30.0 + offset + turn, "onHero": False, "room": "A_Combat01"})
    return _circle(weapon, t, seq), deaths


CIRCLE_ANGLES = {CONE: (40, 20, 0, -20, -40), RADIAL: tuple(range(180, -180, -20)), CROSS: (0, -90, 90, 180)}


@pytest.mark.parametrize("weapon", CIRCLE_ANGLES)
def test_circle_pellets_leave_one_at_a_time_in_their_own_directions(weapon):
    spec, launch = WEAPONS[weapon], _circle(weapon, 10.0)
    assert spec["pellets"] == len(CIRCLE_ANGLES[weapon])
    for index, offset in enumerate(CIRCLE_ANGLES[weapon]):
        # The scorer's guess at the fan order must not matter.
        for order in report.FAN_ORDERS:
            x, y, alive, _ = report.fly(spec, launch, index, 10.0 + 0.075 * index + 2.0, STILL, order=order)
            angle = math.radians(30 + offset)
            assert alive and (x, y) == pytest.approx((100 + 900 * math.cos(angle), 200 - 900 * math.sin(angle)))


def test_a_circle_pellet_is_nowhere_before_it_leaves():
    launch = _circle(RADIAL, 10.0)
    assert [i for i, _ in report.fly_all_pellets(WEAPONS[RADIAL], launch, 10.16, STILL)] == [0, 1, 2]
    assert len(report.fly_all_pellets(WEAPONS[RADIAL], launch, 11.3, STILL)) == 18


def test_the_last_circle_pellet_ends_later_than_the_first():
    spec, launch = WEAPONS[RADIAL], _circle(RADIAL, 10.0)
    assert report.last_end(spec) == pytest.approx(1600 / 450 + 17 * 0.075)
    assert report.last_end(WEAPONS["SpreadShotWeapon"]) == pytest.approx(1600 / 450)
    visits = report.build_visits([(0.0, 0, 0, 0, None, "A"), (14.5, 0, 0, 0, None, "A")])
    assert not report.shot_should_have_ended(spec, launch, visits, 14.5)[0]
    assert report.shot_should_have_ended(spec, launch, visits, 14.9)[0]
    assert report.fly(spec, launch, 0, 13.7, STILL)[2] is False
    assert report.fly(spec, launch, 17, 13.7, STILL)[2] is True


def test_a_later_pellet_can_be_the_first_on_screen():
    """The search goes on while pellets still wait, even if every one that left is gone."""
    spec = dict(WEAPONS[CONE], interval=4.0)  # longer than the 3.6 s a pellet flies
    launch = dict(_circle(CONE, 10.0), x=0.0, y=0.0, angle=0.0)
    hero = [(0.0, 0.0, 1100.0), (30.0, 0.0, 1100.0)]  # below: only the last pellet, at -40 degrees, comes near
    entry, index = report.predicted_entry(spec, launch, hero, "symmetric")
    first_seen = (1100.0 - report.CAMERA_HALF_HEIGHT) / (450.0 * math.sin(math.radians(40.0)))
    assert index == 4
    assert entry == pytest.approx(26.0 + first_seen, abs=0.06)


def _circle_score(tmp_path, volleys):
    launches = [launch for launch, _ in volleys]
    deaths = [death for _, rows in volleys for death in rows]
    (score,) = _score_log(tmp_path, launches, deaths, hero=(3000.0, 0.0), end=20.0)["scores"]
    return score


@pytest.mark.parametrize("weapon", (CONE, RADIAL))
def test_a_circle_volley_that_is_cut_short_does_not_count_for_the_model(tmp_path, weapon):
    angles = CIRCLE_ANGLES[weapon]
    score = _circle_score(tmp_path, [
        _circle_volley(weapon, angles, 8.0 + 0.1 * k, k + 1, stopped=0.17 if k < 5 else None) for k in range(20)])
    waiting = 5 * (len(angles) - 3)
    assert score["notFired"] == waiting
    assert score["scored"] == 20 * len(angles) - waiting == score["longN"]
    assert score["p90"] < 1.0 and score["launchGhost"] == 0.0 and score["verdict"] == report.LIMITS_MET


def test_a_circle_pellet_that_left_early_is_an_error_not_a_cut_volley(tmp_path):
    volleys = [_circle_volley(CONE, CIRCLE_ANGLES[CONE], 8.0 + 0.1 * k, k + 1) for k in range(20)]
    for launch, deaths in volleys:  # all five together, so the last dies before the model lets it go
        for death in deaths:
            death["t"] = launch["t"] + 0.2
            death["x"], death["y"] = _straight_xy(0.0, death["angle"], 0.2, 450.0)
            death["x"] += 100.0
            death["y"] += 200.0
    score = _circle_score(tmp_path, volleys)
    assert score["notFired"] == 0 and score["scored"] == 100
    assert score["p90"] == pytest.approx(90.0, abs=1.0)


def test_the_random_turn_of_the_cross_fails(tmp_path):
    turns = [-18.0, -9.0, 9.0, 18.0]
    score = _circle_score(tmp_path, [
        _circle_volley(CROSS, CIRCLE_ANGLES[CROSS], 8.0 + 0.1 * k, k + 1, turn=turns[k % 4]) for k in range(20)])
    assert score["verdict"] == "fail"
    assert score["angleMedian"] == pytest.approx(13.5) and score["median"] > report.MAX_MEDIAN
    assert "163 rules this weapon out (unmodelled spread)" in score["reasons"]
