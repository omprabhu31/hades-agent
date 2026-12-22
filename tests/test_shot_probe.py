"""Probe 163 logging stays in info, and the report script on synthetic logs."""
import json
from pathlib import Path

import numpy as np
import pytest

lupa52 = pytest.importorskip("lupa.lua52")
from agent.bridge import parse_line
from agent.policy import HeuristicPolicy
from scripts.shot_probe_report import analyse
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
      function GetName(a) return names and names[a.Id] end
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
    obs, info = snapshot(lua)
    ids = info.probe163.ids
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
    keys = info.probe163["keys"]["fire"]
    names = sorted(item.k for item in keys.values())
    assert "OwnerTable" in names and "name" in names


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
