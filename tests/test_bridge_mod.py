"""Run mod/AgentBridge.lua in a stock Lua (lupa) with stubbed game functions."""
import json
import math
from pathlib import Path

import numpy as np
import pytest

lupa52 = pytest.importorskip("lupa.lua52")  # the game runs Lua 5.2
from agent.bridge import lua_literal, parse_line
from agent.policy.pest_bombs import flight

MOD = Path(__file__).resolve().parents[1] / "mod" / "AgentBridge.lua"

STUBS = r"""
printed = {}
SaveIgnores = {}
function print(s) printed[#printed + 1] = s end
threads = {}
function thread(fn, ...) threads[#threads + 1] = { fn = fn, args = { ... } } end
function wait() coroutine.yield() end
function waitScreenTime() coroutine.yield() end
loadHooks = {}
function OnAnyLoad(t) loadHooks[#loadHooks + 1] = t[1] end
firedHooks = {}
function OnWeaponFired(t) firedHooks[#firedHooks + 1] = t[1] end
projectileDeathHooks = {}
function OnProjectileDeath(t) projectileDeathHooks[#projectileDeathHooks + 1] = t[1] end
locs = { [1] = { X = 10.04, Y = -5 }, [7] = { X = 1, Y = 2 } }
function GetLocation(a) return locs[a.Id] end
liveIds = {}
function IdExists(a) return liveIds[a.Id] == true or locs[a.Id] ~= nil end
function Destroy(a)
  local ids = a.Ids or { a.Id }
  for _, id in pairs(ids) do locs[id], liveIds[id] = nil, nil end
end
animationNames, animationChains, animationLoops = {}, {}, {}
function GetAnimationName(a) return animationNames[a.Id] end
function CancelFishing() end
function GetBaseDataValue(a)
  assert(a.Type == "Animation")
  if a.Property == "ChainTo" then return animationChains[a.Name] end
  assert(a.Property == "Loop")
  return animationLoops[a.Name] == true
end
function SetAnimation(a, ...)
  if a.Error then error(a.Error, 0) end
  local id = a.DestinationId or a.Id
  if id then animationNames[id] = a.Name end
  return a, ...
end
function CreateAnimation(a) end
function StopAnimation(a) end
function SetAlpha(a) end
function UnfreezePlayerUnit(name) end
function Flash(a) end
function CreateTextBox(a) end
function ModifyTextBox(a) end
function DestroyTextBox(a) end
costCalls = 0
function UpdateCostText(a, textExists)
  costCalls = costCalls + 1
  if a.Error then error(a.Error, 0) end
  return a, nil, textExists
end
Color = { White = {}, CostUnaffordable = {}, Yellow = {} }
WeaponData = { EnemyStrike = { AIData = { PreAttackAnimation = "ChargePose",
  IdleAnimation = "Passive", PreAttackFx = "TheseusSpinPreview", AttackWarningAnimation = "LobWarningDecal" } },
  HydraStrike = { AIData = { PreAttackAnimation = "EnemyHydraIdle" } },
  HydraLavaSpit = { AIData = { PreAttackAnimation = "EnemyHydraRangedPreAttack",
    FireAnimation = "EnemyHydraMouthOpening_Loop", PostAttackAnimation = "EnemyHydraMouthOpening_End" } },
  ShadeSpearThrust = { AIData = { PreAttackAnimation = "ShadeSpear_PreAttack",
    FireAnimation = "ShadeSpear_Fire2", PostAttackAnimation = "ShadeSpearAttacks_ReturnToIdle" } },
  HarpyBuildRage = { AIData = { PreAttackAnimation = "AlectoRageBuild_Start",
    SkipFireWeapon = true, DumbFireWeapons = { "HarpyBuildRageBlast" } } },
  ScriptedStrike = { AIData = { PreAttackAnimation = "ScriptedCharge",
    SkipFireWeapon = true, DumbFireWeapons = { "ScriptedBlast" } } },
  HydraRoar = { AIData = { PreAttackAnimation = "EnemyHydraRoarPreAttack",
    FireAnimation = "EnemyHydraRoarFire", PostAttackAnimation = "EnemyHydraRoarReturnToIdle" } },
  OtherStrike = { AIData = { PreAttackAnimation = "Passive" } } }
EnemyData = { HydraHeadWavemaker = { SwapAnimations = {
                EnemyHydraIdle = "EnemyHydraPurpleIdle", EnemyHydraRoarPreAttack = "EnemyHydraPurpleRoarPreAttack",
                EnemyHydraRangedPreAttack = "Passive", ChargePose = "PurpleIdle2",
                EnemyHydraRoarFire = "EnemyHydraPurpleRoarFire", EnemyHydraTaunt = "EnemyHydraPurpleTaunt",
                EnemyHydraBite_Charge = "EnemyHydraPurpleBite_Charge", ScriptedCharge = "PurpleScripted",
                EnemyHydraSlamCharge = "EnemyHydraPurpleSlamCharge" } },
              Chariot = { DefaultAIData = { PreAttackAnimation = "ChariotAttackCharge" } },
              SpikeTrap = { DamageType = "Neutral" },
              ArcherTrap = { DefaultAIData = { PreAttackAnimation = "ArcherTrapPreAttack",
                IdleAnimation = "ArcherTrapIdle", FireAnimation = "ArcherTrapIdle" } },
              PhalanxTrap = { DefaultAIData = { PreAttackAnimation = "PhalanxTrapPreAttack",
                IdleAnimation = "PhalanxTrapIdle", FireAnimation = "PhalanxTrapFire" } } }
function CreateTargetMarker(enemy, target, data)
  if enemy.TargetMarkerCreated then return end
  CreateAnimation({ Name = data.AIChargeTargetMarker, DestinationId = 51 })
  enemy.TargetMarkerCreated = { Id = 51, Anim = data.AIChargeTargetMarker }
  liveIds[51] = true
end
function FinishTargetMarker(enemy)
  local marker = enemy.TargetMarkerCreated
  StopAnimation({ Name = marker.Anim, DestinationId = marker.Id })
  enemy.TargetMarkerCreated = nil
end
function FireEvent(owner, name, volley, projectile, x, y)
  local args = { OwnerTable = owner, name = name, Volley = volley, ProjectileName = projectile,
                 TargetX = x or 0, TargetY = y or 0 }
  for _, h in ipairs(firedHooks) do h(args) end
  return args
end
volleys, queuedFires = {}, {}
function FireWeaponFromUnit(a)
  if a.Skip then return end
  if a.AutoEquip and volleys[a.Weapon] == nil then
    volleys[a.Weapon] = initialPooledVolley
  end
  if fireDelivery == "queued" then
    if a.Error then error(a.Error, 0) end
    if not volleys[a.Weapon] and a.AutoEquip and not deferAutoEquipVolley then
      volleys[a.Weapon] = 0
    end
    queuedFires[#queuedFires + 1] = { weapon = a.Weapon, owner = ActiveEnemies[a.Id] }
    return
  end
  volleys[a.Weapon] = (volleys[a.Weapon] or 0) + 1
  local owner = ActiveEnemies[a.Id] or CurrentRun.Hero
  if fireDelivery == "deferred" then
    queuedFires[#queuedFires + 1] = { weapon = a.Weapon, volley = volleys[a.Weapon] }
  elseif fireDelivery == "other coroutine" then
    local callback = coroutine.create(FireEvent)
    assert(coroutine.resume(callback, CurrentRun.Hero, a.Weapon, volleys[a.Weapon]))
  else
    FireEvent(owner, a.Weapon, volleys[a.Weapon], a.Projectile)
  end
  if a.Error then error(a.Error, 0) end
  return a, nil, "original"
end
function RequestLightning(id, time)
  local owner = ActiveEnemies[7]
  owner.ObjectId = 7
  _worldTime = time
  locs[id] = { X = id, Y = 50 }
  FireWeaponFromUnit({ Weapon = "HarpyLightning", Id = 7, DestinationId = id, AutoEquip = true })
  Destroy({ Id = id })
end
function LaunchQueuedLightning(index, time)
  local request = queuedFires[index]
  local weapon = request.weapon
  _worldTime = time
  volleys[weapon] = (volleys[weapon] or 0) + 1
  FireEvent(request.owner, weapon, volleys[weapon], weapon)
end
function CheckPlayerOnFirePowers(args)
  if args.name == "SwordWeapon" then
    FireWeaponFromUnit({ Id = args.OwnerTable.ObjectId, Weapon = "SwordThrustWave" })
  end
end
function DamageHero(victim, args) args.DamageAmount = math.ceil(args.DamageAmount) end
function Damage(victim, args)
  victim.Health = math.max(args.MinHealth or 0, victim.Health - args.DamageAmount)
  DamageHero(victim, args)
end
function DamageEnemy(victim, args) victim.Health = victim.Health - args.DamageAmount end
function Heal(victim, args)
  if victim.Health == victim.MaxHealth then return end
  local oldHealth = victim.Health
  victim.Health = math.min(victim.MaxHealth, victim.Health + args.HealAmount)
  args.ActualHealAmount = victim.Health - oldHealth
end
function PlayerLastStandHeal(victim)
  Heal(victim, { HealAmount = 15, SourceName = "LastStandHealTrait" })
end
speeds = {}
function AdjustSimulationSpeed(a) speeds[#speeds + 1] = a.Fraction end
calls = {}
function LeaveRoom(run, door) coroutine.yield() end
function LockCamera(args) end
function PanCamera(args, extra)
  calls[#calls + 1] = "PanCamera"
  if args.Error then error(args.Error, 0) end
  return args, nil, extra
end
function FocusCamera(args) end
function AdjustZoom(args, extra) return args, nil, extra end
function SetCameraClamp(args) end
function ClearCameraClamp(args) end
function UnlockCamera(args) end
function HaltCamera(args, extra) return args, nil, extra end
function CreateCameraWalls(args) end
function DestroyCameraWalls(args, extra) return args, nil, extra end
function LoadMap(args) end
function IsInputAllowed() return true end
function StartRoom(run, room)
  calls[#calls + 1] = "StartRoom:" .. room.Name
  if startRoomPresentation then startRoomPresentation(run, room) end
  return "orig"
end
function KillEnemy(v) calls[#calls + 1] = "KillEnemy" end
function Kill(v, args) v.IsDead = true; KillEnemy(v) end
function KillHero(v) v.IsDead = true end
function EndEncounterEffects(run, room, encounter) end
secret = 0
function DangerousGameFn() secret = secret + 1 end
CurrentRun = { Hero = { ObjectId = 1, Health = 39.2, MaxHealth = 50, LastStands = { {}, {} },
                        Traits = { { Name = "SwordBaseUpgrade", Rarity = "Common", Slot = "Melee", God = "Zeus", Secret = 1 } } },
               Money = 12,
               CurrentRoom = { Name = "A_Combat01" }, RunDepthCache = 3 }
ActiveEnemies = { [7] = { Name = "Skelly \"q\"", Health = 25, MaxHealth = 100 },
                  [8] = { Name = "BreakableAsphodel", Health = 1, MaxHealth = 1 },
                  [9] = { Name = "Ghost", Health = 5, MaxHealth = 10 } }  -- no location
locs[8] = { X = 3, Y = 4 }
function TableLength(t) local n = 0 for _ in pairs(t) do n = n + 1 end return n end
function IsEmpty(t) return next(t) == nil end
function GetAngle(a) return 90 end
function GetWeaponProperty(a)
  if a.Property == "Volley" then
    if fireDelivery == "queued" then return volleys[a.WeaponName] end
    return volleys[a.WeaponName] or 0
  end
  return 2
end
function GetWeaponMaxAmmo(a) return 3 end
function GetEquippedWeapon() return "SwordWeapon" end
function GetRunDepth(run) return 4 end
function IsCombatEncounterActive(run) return true end
ShowingCombatUI = true
MapState = { SimSpeedChanges = {} }
OfferedExitDoors = {}
ActiveScreens = {}
HeroData = { DefaultHero = { HeroAlliedUnits = { Dusa = true } } }
topScreen = "Hud"
function GetTopScreenName() return topScreen end
nextUnitId = 100
activationFx = {}
cameraTrackingPlayer = true
cameraZoom = 1
function GetCameraZoom() return cameraZoom end
function IsCameraTrackingPlayer() return cameraTrackingPlayer end
function GetThingDataValue(a)
  if a.Property == "ActivateFx" then return activationFx[a.Id] end
end
function SpawnUnit(a)
  if a.Error then error(a.Error, 0) end
  nextUnitId = nextUnitId + 1
  locs[nextUnitId] = { X = a.OffsetX or 0, Y = a.OffsetY or 0 }
  activationFx[nextUnitId] = a.TestFx or "EnemySummonRune"
  animationNames[nextUnitId] = a.TestGraphic
  return nextUnitId, "extra"
end
"""


@pytest.fixture
def lua(tmp_path):
    class Rt(lupa52.LuaRuntime):
        cmd_path = None
    rt = Rt(unpack_returned_tuples=True)
    rt.execute(STUBS)
    src = MOD.read_text().replace(
        '"@@AGENT_RUNTIME@@/cmd.lua"', json.dumps(str(tmp_path / "cmd.lua")))
    rt.execute(src)
    rt.cmd_path = tmp_path / "cmd.lua"
    return rt


def messages(rt):
    out = []
    for s in rt.globals().printed.values():
        m = parse_line(s)
        assert m is not None and m.kind != "bad_json", s
        out.append(m)
    return out


def test_fishing_rows_follow_the_drawn_assets_and_prompt(lua):
    lua.execute(r'''
      topScreen = "InGameUI"
      locs[70], locs[71] = { X = 180, Y = 110 }, { X = 180, Y = 110 }
      liveIds[80], liveIds[81] = true, true
      ScreenAnchors = { UsePrompts = { [70] = 80 } }
      CurrentRun.CurrentRoom.FishingPointId = 70
      CurrentRun.Hero.FishingState = "Perfect"
      CurrentRun.Hero.FishingInput = true
      function fishRow()
        local obs = AgentBridge.Snapshot()
        return obs.fishing
      end
    ''')
    assert lua.eval("fishRow()") is None  # The room's hidden ID and phase reveal nothing.
    lua.execute('SetAnimation({ DestinationId = 70, Name = "FishingPointActive_NoShadow" })')
    assert dict(lua.eval("fishRow().spot")) == {"id": 70, "x": 180, "y": 110, "promptTarget": False}
    lua.execute('CreateTextBox({ Id = 80, Text = "UseFishingPointLocked" })')
    assert lua.eval("fishRow().spot.promptTarget") is False
    lua.execute('CreateTextBox({ Id = 80, Text = "UseFishingPoint" })')
    assert lua.eval("fishRow().spot.promptTarget") is True
    lua.execute('ScreenAnchors.UsePrompts[7] = 81')
    assert lua.eval("fishRow().spot.promptTarget") is False
    lua.execute("locs[70].X = 2200")
    assert lua.eval("fishRow()") is None
    lua.execute(r'''
      SetAlpha({ Id = 70, Fraction = 0 })
      SetAnimation({ DestinationId = 1, Name = "ZagreusInteractionFishing_Start" })
      SetAnimation({ DestinationId = 71, Name = "FishingBobberIdle" })
      _worldTime = 2
      SetAnimation({ DestinationId = 71, Name = "FishingBobberFakeDunkA" })
      _worldTime = 2.22
    ''')
    assert dict(lua.eval("fishRow().bobber")) == {"pose": "false_dip", "age": 0.22}
    lua.execute(r'''
      SetAnimation({ DestinationId = 71, Name = "FishingBobberDunk" })
      _worldTime = 2.43
    ''')
    assert dict(lua.eval("fishRow().bobber")) == {"pose": "dip", "age": 0.21}
    assert set(lua.eval("fishRow()").keys()) == {"phase", "bobber"}
    lua.execute('locs[71].X = 2200')
    assert lua.eval("fishRow().bobber") is None
    lua.execute('locs[71].X = 180')
    assert lua.eval("fishRow().bobber") is None
    lua.execute(r'''
      SetAnimation({ DestinationId = 71, Name = "FishingBobberResurface" })
    ''')
    assert lua.eval("fishRow().bobber.pose") == "resurface"
    lua.execute(r'''
      SetAlpha({ Id = 71, Fraction = 0 })
      CreateTextBox({ Id = 81, Text = "Fishing_SuccessGoodTitle" })
    ''')
    assert dict(lua.eval("fishRow()")) == {"phase": "reeling", "result": "good"}
    lua.execute('UnfreezePlayerUnit("Fishing")')
    assert lua.eval("fishRow().phase") == "ready"
    lua.execute('topScreen = "PauseScreen"')
    assert lua.eval("fishRow()") is None
    lua.execute('topScreen = "InGameUI"; LoadMap({})')
    assert lua.eval("fishRow()") is None


def test_chef_reports_only_the_drawn_cue_and_turn_in_presentation(lua):
    lua.execute(r'''
      topScreen = "InGameUI"
      function GetMapName() return "DeathArea" end
      CurrentDeathAreaRoom = {}
      MapState.ActiveObstacles = { [423399] = { Name = "ChefGhost01" } }
      locs[423399] = { X = 180, Y = 110 }
      liveIds[80] = true
      ScreenAnchors = { UsePrompts = { [423399] = 80 } }
      GameState = { CaughtFish = { HiddenFish = 7 } }
      function chefRow()
        local obs = AgentBridge.Snapshot()
        return obs.house.chef
      end
    ''')
    assert dict(lua.eval("chefRow()")) == {"id": 423399, "x": 180, "y": 110,
                                          "notice": False, "promptTarget": False}
    lua.execute(r'''
      CreateAnimation({ Name = "StatusIconWantsToTalk", DestinationId = 423399 })
      CreateTextBox({ Id = 80, Text = "Fishing_ChefInteract" })
    ''')
    assert lua.eval("chefRow().notice") is True and lua.eval("chefRow().promptTarget") is True
    lua.execute(r'''
      StopAnimation({ Name = "StatusIconWantsToTalk", DestinationId = 423399 })
      ScreenAnchors.UsePrompts = {}
      SetAnimation({ DestinationId = 423399, Name = "ChefGhostChopOnion2_Start" })
    ''')
    assert lua.eval("chefRow().notice") is False and lua.eval("chefRow().serving") is True
    lua.execute('UnfreezePlayerUnit("Fishing")')
    assert lua.eval("chefRow().turnedIn") is True
    lua.execute("locs[423399].X = 2200")
    assert lua.eval("chefRow()") is None  # out of the picture nothing is said of him


def fishing_cast(lua):
    lua.execute(r'''
      topScreen = "InGameUI"
      locs[70], locs[71] = { X = 180, Y = 110 }, { X = 180, Y = 110 }
      liveIds[81] = true
      CurrentRun.Hero.FreezeInputKeys = { Fishing = {} }
      function fishRow() return AgentBridge.Snapshot().fishing end
      SetAnimation({ DestinationId = 70, Name = "FishingPointActive" })
      SetAlpha({ Id = 70, Fraction = 0 })
      SetAnimation({ DestinationId = 1, Name = "ZagreusInteractionFishing_Start" })
      SetAnimation({ DestinationId = 71, Name = "FishingBobberFakeDunkA" })
    ''')


def test_a_bobber_is_what_is_drawn_now(lua):
    fishing_cast(lua)
    assert lua.eval("fishRow().bobber.pose") == "false_dip"
    lua.execute('animationNames[71] = "FishingBobberIdle"')  # chained by the engine
    assert dict(lua.eval("fishRow().bobber")) == {"pose": "idle"}
    lua.execute('SetAnimation({ DestinationId = 71, Name = "FishingBobberDunk" }); animationNames[71] = nil')
    assert lua.eval("fishRow().bobber.pose") == "dip"  # its last frame is over, he is still down


def test_he_is_ready_only_once_nothing_holds_him(lua):
    fishing_cast(lua)
    lua.execute('CurrentRun.Hero.FreezeInputKeys = { Other = {} }; UnfreezePlayerUnit("Fishing")')
    assert lua.eval("fishRow().phase") == "casting"
    lua.execute('CurrentRun.Hero.FreezeInputKeys = {}; UnfreezePlayerUnit("Other")')
    assert lua.eval("fishRow().phase") == "ready"


def test_a_hit_ends_the_cast(lua):
    fishing_cast(lua)
    lua.execute("CancelFishing()")
    assert dict(lua.eval("fishRow()")) == {"phase": "reeling"}  # the end of the presentation still holds him
    lua.execute('CurrentRun.Hero.FreezeInputKeys = {}; UnfreezePlayerUnit("Fishing")')
    assert lua.eval("fishRow().phase") == "ready"
    fishing_cast(lua)
    lua.execute("CurrentRun.Hero.FreezeInputKeys = {}; CancelFishing()")
    assert lua.eval("fishRow().phase") == "ready"  # too early for any presentation


def test_the_banner_is_gone_when_its_title_has_faded(lua):
    fishing_cast(lua)
    lua.execute('_worldTime = 5; CreateTextBox({ Id = 81, Text = "Fishing_FailedTitle" }); _worldTime = 7')
    assert lua.eval("fishRow().result") == "failed"
    lua.execute("_worldTime = 8.1")
    assert lua.eval("fishRow().result") is None


def test_camera_queries_and_script_requests_are_logging_only(lua):
    lua.execute("""
      CurrentRun.CurrentRoom.ZoomFraction = 0.9
      CurrentRun.CurrentRoom.CameraWalls = false
      CurrentRun.CurrentRoom.CameraClamps = { 7, 1 }
      ScreenWidth, ScreenHeight = 1920, 1080
      GetCameraDynamicZoom = function(a) assert(type(a) == "table"); return 0.85 end
      cameraTrackingPlayer = false
      _worldTime = 5
      LockCamera({ Id = 7, OffsetX = -50, OffsetY = 20, Duration = 0, Fraction = 0.95 })
      FocusCamera({ Fraction = 0.98, Duration = 0.4, ZoomType = "Ease" })
      local args = { Ids = { 7, 1 }, EaseOut = 0.3, Retarget = false, Duration = 2 }
      local a, b, c = PanCamera(args, "tail")
      assert(a == args and b == nil and c == "tail")
      assert(#calls == 1 and args.Ids[1] == 7 and args.OffsetX == nil)
      args.Ids[1] = 999
      locs[7].X = 15
      SetCameraClamp({ Ids = { 7, 1 }, SoftClamp = 0.8 })
      SetCameraClamp({ SoftClampOnly = true, SoftClamp = 0.001 })
      CreateCameraWalls({})
      local err = {}
      local ok, actual = pcall(PanCamera, { Id = 1, Error = err })
      assert(not ok and actual == err)
      local o, i = AgentBridge.Snapshot()
      assert(o.camera == nil and SaveIgnores.AgentBridge == true)
      AgentBridge.Emit("obs", { obs = o, info = i })
    """)
    data = messages(lua)[-1].data
    assert "camera" not in data["obs"] and "errors" not in data["obs"]
    camera = data["info"]["camera"]
    assert (camera["zoom"], camera["dynamicZoom"], camera["trackingPlayer"]) == (1, 0.85, False)
    assert (camera["heroId"], camera["width"], camera["height"], camera["time"]) == (1, 1920, 1080, 5)
    assert camera["room"] == {"zoomFraction": 0.9, "cameraWalls": False, "clampIds": [7, 1]}
    assert camera["lock"] == {"command": "LockCamera", "Id": 7, "OffsetX": -50, "OffsetY": 20,
                              "Duration": 0, "Fraction": 0.95, "time": 5}
    assert camera["position"] == "pan"
    assert camera["pan"]["Ids"] == [7, 1] and camera["pan"]["Retarget"] is False
    assert camera["pan"]["points"][0] == {"id": 7, "x": 1, "y": 2}
    assert camera["targets"][0] == {"id": 7, "x": 15, "y": 2}
    assert camera["zoomRequest"] == {"command": "FocusCamera", "Fraction": 0.98, "Duration": 0.4,
                                     "ZoomType": "Ease", "time": 5}
    assert camera["clamp"]["Ids"] == [7, 1] and camera["clamp"]["SoftClamp"] == 0.8
    assert camera["softClamp"]["SoftClamp"] == 0.001 and camera["walls"]["command"] == "CreateCameraWalls"


def test_camera_trace_lifecycle_and_optional_queries(lua):
    lua.execute("""
      GetCameraZoom = function() error("unavailable") end
      IsCameraTrackingPlayer = nil
      LockCamera({ Ids = 7 })
      assert(AgentBridge.Snapshot().errors == nil)
    """)
    _, info = lua.eval("AgentBridge.Snapshot()")
    assert info.camera.zoom is None and info.camera.dynamicZoom is None and info.camera.trackingPlayer is None
    assert list(info.camera.lock.Ids.values()) == [7]
    lua.execute('''
      UnlockCamera({})
      SetCameraClamp({ Ids = { 7, 1 } })
      ClearCameraClamp({ LerpTime = 0 })
    ''')
    _, info = lua.eval("AgentBridge.Snapshot()")
    assert info.camera.position == "UnlockCamera" and info.camera.targets is None
    assert info.camera.clamp.command == "ClearCameraClamp" and info.camera.clamp.LerpTime == 0
    lua.execute("CurrentRun.CurrentRoom = { Name = CurrentRun.CurrentRoom.Name }")
    _, info = lua.eval("AgentBridge.Snapshot()")
    assert info.camera.lock is None and info.camera.clamp is None
    lua.execute("LockCamera({ Id = 7 }); LoadMap({}); PanCamera({ Id = 1 })")
    run_one_tick(lua)
    camera = messages(lua)[-1].data["info"]["camera"]
    assert "lock" not in camera and camera["position"] == "pan"
    lua.execute('topScreen = "LoadScreen"')
    _, info = lua.eval("AgentBridge.Snapshot()")
    assert info.camera is None


def test_camera_adjust_zoom_halt_and_wall_removal_are_observed(lua):
    lua.execute("""
      LockCamera({ Id = 1 })
      FocusCamera({ Fraction = 0.9 })
      CreateCameraWalls({})
      local function checkReturns(fn, args)
        local a, b, c = fn(args, "tail")
        assert(a == args and b == nil and c == "tail")
      end
      checkReturns(AdjustZoom, { Fraction = 1.2, LerpTime = 0.5 })
      checkReturns(HaltCamera, {})
      checkReturns(DestroyCameraWalls, {})
    """)
    _, info = lua.eval("AgentBridge.Snapshot()")
    assert info.camera.zoomRequest.command == "AdjustZoom"
    assert info.camera.zoomRequest.Fraction == 1.2 and info.camera.zoomRequest.LerpTime == 0.5
    assert info.camera.position == "HaltCamera" and info.camera.targets is None
    assert info.camera.walls.command == "DestroyCameraWalls"


@pytest.mark.parametrize("house_map", ["DeathAreaBedroom", "RoomPreRun"])
def test_camera_uses_house_room_and_discards_stale_run_trace(lua, house_map):
    lua.execute("""
      CurrentRun.CurrentRoom.ZoomFraction = 0.9
      CurrentRun.CurrentRoom.CameraClamps = { 7 }
      LockCamera({ Id = 7 })
      CurrentDeathAreaRoom = { ZoomFraction = 1.2, CameraWalls = false }
    """)
    lua.globals().houseMap = house_map
    lua.execute('function GetMapName() return houseMap end')
    _, info = lua.eval("AgentBridge.Snapshot()")
    assert dict(info.camera.room.items()) == {"zoomFraction": 1.2, "cameraWalls": False}
    assert info.camera.lock is None
    lua.execute("LockCamera({ Id = 1 })")
    _, info = lua.eval("AgentBridge.Snapshot()")
    assert info.camera.lock.Id == 1
    lua.execute("CurrentDeathAreaRoom = nil")
    _, info = lua.eval("AgentBridge.Snapshot()")
    assert info.camera.room is None and info.camera.lock is None


def run_one_tick(rt):
    """Fire OnAnyLoad and step the started loop once."""
    rt.execute("for _, h in ipairs(loadHooks) do h({}) end")
    rt.execute("co = coroutine.create(threads[#threads].fn); assert(coroutine.resume(co, table.unpack(threads[#threads].args)))")


def test_hello_and_observation_are_valid_json(lua):
    run_one_tick(lua)
    msgs = messages(lua)
    assert msgs[0].kind == "hello"
    obs = [m for m in msgs if m.kind == "obs"][-1].data
    assert "errors" not in obs["obs"], obs["obs"].get("errors")
    assert obs["obs"]["hero"] == {
        "x": 10.0, "y": -5, "angle": 90, "hp": 40, "maxHp": 50, "dead": False, "money": 12,
        "lastStands": 2, "castAmmo": 2, "castAmmoMax": 3, "weapon": "SwordWeapon",
        "lava": False, "poisoned": False, "petrified": False, "targeted": False,
        "traits": [{"name": "SwordBaseUpgrade", "rarity": "Common", "slot": "Melee", "god": "Zeus"}]}
    assert obs["obs"]["enemies"] == [
        {"id": 7, "name": 'Skelly "q"', "x": 1, "y": 2, "angle": 90, "hpFrac": 0.25, "boss": False}]
    assert obs["obs"]["room"] == {"name": "A_Combat01", "exitsUnlocked": False, "depth": 4, "combat": True}
    assert obs["obs"]["breakables"] == [{"id": 8, "x": 3, "y": 4, "name": "BreakableAsphodel"}]
    assert obs["obs"]["screen"] == "Hud"
    # Hidden values stay out of obs.
    assert obs["info"]["depth"] == 3 and obs["info"]["heroHealth"] == 39.2
    assert obs["info"]["hero"] == {"onLava": False}
    assert sorted(obs["info"]["enemyHealth"], key=lambda row: row["id"]) == [{"id": 7, "hp": 25}, {"id": 9, "hp": 5}]
    assert "39.2" not in json.dumps(obs["obs"])
    assert all("hp" not in e for e in obs["obs"]["enemies"])


def test_hooks_emit_event_and_call_original(lua):
    assert lua.eval('StartRoom(nil, { Name = "R1" })') == "orig"
    assert list(lua.globals().calls.values()) == ["StartRoom:R1"]
    ev = [m for m in messages(lua) if m.kind == "event"][-1]
    assert ev.data == {"type": "room_start", "detail": {"room": "R1"}}


def test_speed_command_applied_once(lua):
    lua.cmd_path.write_text("return " + lua_literal({"seq": 5, "cmd": "speed", "value": 3.0}))
    poll(lua)
    lua.execute("AgentBridge.PollCommand()")  # same seq again: ignored
    speeds = list(lua.globals().speeds.values())
    assert speeds and set(speeds) == {3}  # applied (and re-asserted each tick), never anything else
    acks = [m for m in messages(lua) if m.kind == "ack"]
    assert len(acks) == 1 and acks[0].data["value"] == 3


@pytest.mark.parametrize("asked, got", [(1.0, 1.0), (4.0, 4.0), (0.1, 0.1), (0.005, 0.005), (0, 0.005)])
def test_the_lowest_speed(lua, asked, got):
    lua.cmd_path.write_text("return " + lua_literal({"seq": 7, "cmd": "speed", "value": asked}))
    poll(lua)
    assert [m.data["value"] for m in messages(lua) if m.kind == "ack"] == [got]


@pytest.mark.parametrize("fps", [60, 120])
@pytest.mark.parametrize("clock", [10.0, 600.0, 1100.0, 2100.0, 6000.0])
@pytest.mark.parametrize("slow", [0.005, 0.1])
def test_the_command_to_go_on_is_read_in_time(lua, slow, clock, fps):
    """Handoff 431: the game's clock is a 32-bit float that runs through the
    session, and late in it a frame at 0.005 is too small to move it."""
    lua.execute("""
      function wait(s) coroutine.yield("game", s) end
      function waitScreenTime(s) coroutine.yield("screen", s) end
      _loop = coroutine.create(AgentBridge.Loop)
      function _round() local _, kind, s = coroutine.resume(_loop, AgentBridge.Gen); return kind, s end
    """)
    game, screen = np.float32(clock), 0.0
    resume = lua.globals()._round

    def acked(seq, value, limit):
        nonlocal game, screen
        lua.cmd_path.write_text("return " + lua_literal({"seq": seq, "cmd": "speed", "value": value}))
        sent = screen
        while screen - sent < limit:
            if kind_due():
                wake[:] = next_wait()
                if any(m.kind == "ack" and m.data["seq"] == seq for m in messages(lua)):
                    return True
            game = np.float32(game + np.float32(lua.globals().AgentBridge.Speed / fps))
            screen += 1 / fps
        return False

    def next_wait():
        kind, seconds = resume()
        return [kind, (float(game) if kind == "game" else screen) + seconds]

    def kind_due():
        return (float(game) if wake[0] == "game" else screen) >= wake[1]

    wake = next_wait()
    assert acked(11, slow, 5.0)
    for _ in range(fps * 20):  # a pause of 20 s, in which the loop goes on
        if kind_due():
            wake[:] = next_wait()
        game = np.float32(game + np.float32(slow / fps))
        screen += 1 / fps
    assert acked(12, 1.0, 4.0)


def test_the_speed_is_taken_back_soon_after_a_hit_effect_in_an_interruption(lua):
    """The game ends its effects at full speed (CombatPresentation.lua:2132)."""
    lua.cmd_path.write_text("return " + lua_literal({"seq": 7, "cmd": "speed", "value": 0.005}))
    poll(lua)
    lua.execute("""
      _waited = 0
      function waitScreenTime(s) _waited = _waited + s; coroutine.yield() end
      _loop = coroutine.create(AgentBridge.Loop)
      MapState = MapState or {}
      for _ = 1, 3 do coroutine.resume(_loop, AgentBridge.Gen) end
      MapState.SimSpeedChanges = { Hit = true }
      coroutine.resume(_loop, AgentBridge.Gen)
      MapState.SimSpeedChanges = {}
      speeds, _waited = {}, 0
      AdjustSimulationSpeed({ Fraction = 1.0 })
      while #speeds < 2 and _waited < 5 do coroutine.resume(_loop, AgentBridge.Gen) end
    """)
    assert list(lua.globals().speeds.values()) == [1.0, 0.005]
    assert lua.globals()._waited <= 0.1


def test_command_file_cannot_call_game_functions(lua):
    lua.cmd_path.write_text('DangerousGameFn(); return { seq = 1, cmd = "ping" }')
    lua.execute("AgentBridge.PollCommand()")
    assert lua.globals().secret == 0
    assert not [m for m in messages(lua) if m.kind == "pong"]


def test_unknown_command_is_rejected(lua):
    lua.cmd_path.write_text('return { seq = 2, cmd = "teleport" }')
    lua.execute("AgentBridge.PollCommand()")
    ack = [m for m in messages(lua) if m.kind == "ack"][-1]
    assert ack.data["error"] == "unknown command"


def test_lua_literal_round_trip(lua):
    lit = lua_literal({"seq": 1, "cmd": "x\"y\n", "value": 2.5, "flags": [True, None]})
    t = lua.execute("return " + lit)
    assert t.seq == 1 and t.cmd == 'x"y\n' and t.value == 2.5


def test_load_screen_hides_world(lua):
    lua.execute('topScreen = "LoadScreen"')
    run_one_tick(lua)
    obs = [m for m in messages(lua) if m.kind == "obs"][-1].data["obs"]
    assert obs == {"screen": "LoadScreen", "inRun": False, "loading": True}


def poll(lua):
    lua.execute("AgentBridge.Frame = 4")
    run_one_tick(lua)  # frame 5 polls commands


def test_command_env_is_empty(lua):
    # In an empty environment even print is nil.
    lua.cmd_path.write_text('return { seq = 3, cmd = "ping", probe = (print == nil) }')
    lua.execute("AgentBridge.PollCommand()")
    pong = [m for m in messages(lua) if m.kind == "pong"][-1]
    assert pong.data == {"seq": 3, "probe": True}


def test_non_finite_speed_falls_back_to_normal(lua):
    lua.cmd_path.write_text('return { seq = 4, cmd = "speed", value = 0/0 }')
    lua.execute("AgentBridge.PollCommand()")
    assert list(lua.globals().speeds.values()) == [1.0]


def test_bytecode_command_rejected(lua):
    lua.execute('local f = io.open(%s, "wb"); f:write(string.dump(load("return { seq = 9, cmd = \'ping\' }"))); f:close()'
                % json.dumps(str(lua.cmd_path)))
    lua.execute("AgentBridge.PollCommand()")
    assert not [m for m in messages(lua) if m.kind == "pong"]


def test_emit_failure_does_not_escape(lua):
    lua.execute("""
      local calls = 0
      local real = print
      function print(s) calls = calls + 1; if calls == 1 then error("boom") end; real(s) end
      AgentBridge.Emit("x", {})
      print = real
    """)
    err = [m for m in messages(lua) if m.kind == "error"][-1]
    assert err.data["where"] == "emit" and "boom" in err.data["msg"]


def test_parse_line_rejects_non_object():
    assert parse_line("AGB1 [1,2]").kind == "bad_json"
    assert parse_line("AGB1 null").kind == "bad_json"
    assert parse_line("noise AGB1 {}") is None


def test_enemy_kinds_and_bar_modes(lua):
    lua.execute("""
      locs[20] = { X = 0, Y = 0 }; locs[21] = { X = 0, Y = 0 }; locs[22] = { X = 0, Y = 0 }
      locs[23] = { X = 0, Y = 0 }; locs[24] = { X = 0, Y = 0 }
      ActiveEnemies = {
        [20] = { Name = "SpikeTrap", ToggleTrap = true, Health = 1, MaxHealth = 1 },
        [21] = { Name = "Dusa", Health = 1, MaxHealth = 1 },
        [22] = { Name = "Shielded", HitShields = 2, Health = 5, MaxHealth = 10 },
        [23] = { Name = "Armored", HealthBuffer = 30, MaxHealthBuffer = 40, Health = 10, MaxHealth = 10,
                 IsElite = true, EliteAttributes = { "Blink" } },
        [24] = { Name = "Meg", IsBoss = true, Health = 50, MaxHealth = 200, CurrentPhase = 1 },
      }
    """)
    run_one_tick(lua)
    obs = [m for m in messages(lua) if m.kind == "obs"][-1].data["obs"]
    by = {e["name"]: e for e in obs["enemies"]}
    assert set(by) == {"Shielded", "Armored", "Meg"}
    assert by["Shielded"]["hpFrac"] == 1 and by["Shielded"]["shields"] == 2
    assert by["Armored"]["armorFrac"] == 0.75 and "hpFrac" not in by["Armored"]
    assert by["Armored"]["eliteAttrs"] == ["Blink"]
    assert by["Meg"]["boss"] is True and by["Meg"]["hpFrac"] == 0.25
    assert obs["traps"] == [{"id": 20, "name": "SpikeTrap", "x": 0, "y": 0, "disabled": False}]


def test_door_reward_only_when_lit(lua):
    lua.execute("""
      locs[30] = { X = 5, Y = 6 }; locs[31] = { X = 7, Y = 8 }
      OfferedExitDoors = {
        [30] = { ReadyToUse = false, Room = { ChosenRewardType = "Boon", ForceLootName = "ZeusUpgrade" } },
        [31] = { ReadyToUse = true, CanBeRerolled = true, Room = { ChosenRewardType = "Boon", ForceLootName = "AresUpgrade" } },
      }
    """)
    run_one_tick(lua)
    doors = {d["id"]: d for d in [m for m in messages(lua) if m.kind == "obs"][-1].data["obs"]["doors"]}
    assert doors[30] == {"id": 30, "x": 5, "y": 6, "lit": False}
    assert doors[31]["reward"] == "Boon" and doors[31]["god"] == "AresUpgrade"
    assert doors[31]["reroll"] is False  # no rerolls left: the sparkle is not drawn


def test_boon_menu_lists_displayed_buttons(lua):
    lua.execute("""
      locs[40] = { X = 900, Y = 370 }
      ActiveScreens = { BoonMenu = true }
      ScreenAnchors = { ChoiceScreen = { SubjectName = "ZeusUpgrade", Components = {
        PurchaseButton1 = { Id = 40, UpgradeName = "ZeusUpgrade", Type = "Trait", Data = { Name = "ZeusWeaponTrait", Rarity = "Rare" } } } } }
    """)
    run_one_tick(lua)
    obs = [m for m in messages(lua) if m.kind == "obs"][-1].data["obs"]
    assert obs["screens"] == ["BoonMenu"]
    assert obs["boonMenu"] == {"subject": "ZeusUpgrade", "options": [
        {"index": 1, "name": "ZeusWeaponTrait", "god": "ZeusUpgrade", "type": "Trait", "rarity": "Rare",
         "locked": False, "x": 900, "y": 370, "duo": False}]}


def test_well_exports_only_drawn_world_and_store_controls(lua):
    lua.execute("""
      topScreen = "InGameUI"
      locs[1] = { X = 0, Y = 0 }
      locs[60], locs[61] = { X = -2500, Y = -2500 }, { X = 2500, Y = 2500 }
      ScreenWidth, ScreenHeight = 1920, 1080
      LockCamera({ Id = 1, Duration = 0 })
      SetCameraClamp({ Ids = { 60, 61 } })
      locs[40] = { X = 20, Y = 30 }
      animationNames[40] = "WellShopLocked"
      ScreenAnchors = { UsePrompts = {}, LifePipIds = { 41 } }
      animationNames[41] = "ExtraLifeEmpty"
      for i = 41, 49 do locs[i] = { X = 960, Y = 100 * (i - 40) } end
      CurrentRun.Money = 200
      CurrentRun.CurrentRoom.WellShop = { ObjectId = 40, ReadyToUse = true }
      CurrentRun.CurrentRoom.Store = {
        StoreOptions = { { Name = "UnrevealedItem" } },
        Screen = { KeepOpen = true, Components = {
          CloseButton = { Id = 49 },
          PurchaseButton1 = { Id = 42, OnPressedFunctionName = "HandleStorePurchase",
                             Data = { Name = "HealDropRange", Cost = 32, TooltipHeal = 64 } },
          PurchaseButtonTitle1 = { Id = 43 },
          PurchaseButton2 = { Id = 44, OnPressedFunctionName = "HandleStorePurchase",
                             Data = { Name = "LastStandDrop", Cost = 201 } },
          PurchaseButtonTitle2 = { Id = 45 },
          ItemBackingSoldOut3 = { Id = 46 },
        } },
      }
    """)

    def snapshot():
        run_one_tick(lua)
        return [m for m in messages(lua) if m.kind == "obs"][-1].data["obs"]

    closed = snapshot()
    assert closed["well"] == {"id": 40, "x": 20, "y": 30, "ready": False,
                              "usePrompt": False, "promptTarget": False}
    assert "wellShop" not in closed
    lua.execute('animationNames[40] = "WellShopUnlocked"; ScreenAnchors.UsePrompts[40] = 47')
    assert snapshot()["well"] == {**closed["well"], "ready": True, "usePrompt": True, "promptTarget": True}
    # The unlocking turns into a loop with its own name after 0.9 s (live118, handoff 278).
    lua.execute('animationNames[40] = "WellShopUnlockedLoop"')
    assert snapshot()["well"] == {**closed["well"], "ready": True, "usePrompt": True, "promptTarget": True}
    lua.execute('animationNames[40] = "WellShopRelock"')
    assert snapshot()["well"]["ready"] is False
    lua.execute('animationNames[40] = "SellTraitShopUnlocked"')
    assert "well" not in snapshot()
    lua.execute('animationNames[40] = "WellShopUnlockedLoop"')
    lua.execute("ScreenAnchors.UsePrompts[99] = 48")
    assert snapshot()["well"]["promptTarget"] is False
    lua.execute("ScreenAnchors.UsePrompts = {}; locs[40].X = 9000")
    assert "well" not in snapshot()
    lua.execute("ActiveScreens.Store = true; CurrentRun.CurrentRoom.Store.Screen.KeepOpen = false")
    assert "wellShop" not in snapshot()
    lua.execute("CurrentRun.CurrentRoom.Store.Screen.KeepOpen = true")
    opened = snapshot()
    assert "well" not in opened
    assert opened["wellShop"] == {
        "id": 49, "x": 960, "y": 900, "spentDefiance": True, "rows": [
            {"id": 42, "index": 1, "name": "HealDropRange", "x": 960, "y": 200, "cost": 32,
             "currency": "obols", "greyed": False, "soldOut": False, "healAmount": 64},
            {"id": 44, "index": 2, "name": "LastStandDrop", "x": 960, "y": 400, "cost": 201,
             "currency": "obols", "greyed": True, "soldOut": False},
            {"index": 3, "soldOut": True},
        ],
    }
    lua.execute("""
      local components = CurrentRun.CurrentRoom.Store.Screen.Components
      components.ItemBackingSoldOut1 = { Id = 47 }
      locs[42] = nil
      components.PurchaseButton2.Data = { Name = "DamageSelfDrop", Cost = 0, HealthCost = 999 }
    """)
    assert snapshot()["wellShop"]["rows"][0] == {"index": 1, "soldOut": True}
    health_price = snapshot()["wellShop"]["rows"][1]
    assert (health_price["currency"], health_price["cost"], health_price["greyed"]) == ("health", 999, True)
    lua.execute("ActiveScreens.Dialog = true")
    assert "wellShop" not in snapshot()
    lua.execute('ActiveScreens.Dialog = nil; topScreen = "PauseScreen"')
    assert "wellShop" not in snapshot()


def test_speed_reasserted_after_hit_pause(lua):
    lua.cmd_path.write_text('return { seq = 6, cmd = "speed", value = 2 }')
    poll(lua)
    def n():
        return len(list(lua.globals().speeds.values()))
    assert n() >= 1 and set(lua.globals().speeds.values()) == {2}
    # game starts a hit-pause: we must not touch speed while it runs
    before = n()
    lua.execute('MapState.SimSpeedChanges = { WeaponHit = {} }; AgentBridge.MaintainSpeed(); AgentBridge.MaintainSpeed()')
    assert n() == before
    # pause over (game set 1.0): we re-apply 2, and keep re-asserting every tick
    lua.execute('MapState.SimSpeedChanges = {}; AgentBridge.MaintainSpeed(); AgentBridge.MaintainSpeed()')
    assert n() == before + 2 and set(lua.globals().speeds.values()) == {2}
    # back to normal speed for evaluation: applied once, then left alone
    lua.execute('AgentBridge.Speed = 1.0; AgentBridge.SpeedDirty = true; AgentBridge.MaintainSpeed(); AgentBridge.MaintainSpeed()')
    assert list(lua.globals().speeds.values())[-1] == 1.0 and n() == before + 3


def test_pickups(lua):
    lua.execute("""
      locs[50] = { X = 1, Y = 1 }; locs[51] = { X = 2, Y = 2 }; locs[52] = { X = 3, Y = 3 }
      LootObjects = { [50] = { Name = "ZeusUpgrade" } }
      ActivatedObjects = { [50] = {} }
      function GetIds(a) if a.Name == "ConsumableItems" then return { 51, 52 } end return {} end
      function GetIdsByType(a) if a.Name == "AmmoPack" then return { 52 } end return {} end
    """)
    run_one_tick(lua)
    obs = [m for m in messages(lua) if m.kind == "obs"][-1].data["obs"]
    assert obs["pickups"] == [
        {"id": 50, "kind": "loot", "name": "ZeusUpgrade", "x": 1, "y": 1, "blocking": True},
        {"id": 51, "kind": "consumable", "x": 2, "y": 2, "blocking": False},
        {"id": 52, "kind": "consumable", "name": "AmmoPack", "x": 3, "y": 3, "blocking": False}]


@pytest.mark.parametrize("failed_scan", ['error("scan failed")', "return nil"])
def test_pickup_scan_distinguishes_failure_from_empty(lua, failed_scan):
    lua.execute("LootObjects = {}; function GetIds(a) return {} end")
    run_one_tick(lua)
    obs = [m for m in messages(lua) if m.kind == "obs"][-1].data["obs"]
    assert obs["pickups"] == []
    assert obs.get("pickupsComplete") is not False

    lua.execute(f"""
      locs[50] = {{ X = 1, Y = 1 }}
      LootObjects = {{ [50] = {{ Name = "ZeusUpgrade" }} }}
      function GetIds(a) {failed_scan} end
    """)
    run_one_tick(lua)
    obs = [m for m in messages(lua) if m.kind == "obs"][-1].data["obs"]
    assert obs["pickups"] == [
        {"id": 50, "kind": "loot", "name": "ZeusUpgrade", "x": 1, "y": 1, "blocking": False},
    ]
    assert obs["pickupsComplete"] is False


def test_world_shop_rows_follow_the_drawn_label_and_live_stock(lua):
    run_one_tick(lua)
    lua.execute("""
      CurrentRun.CurrentRoom.Name = "A_Shop01"
      topScreen = "InGameUI"
      LockCamera({ Id = CurrentRun.Hero.ObjectId, Duration = 0 })
      CurrentRun.CurrentRoom.Store = { SpawnedStoreItems = {} }
      local stock = CurrentRun.CurrentRoom.Store.SpawnedStoreItems
      LootObjects = {}
      function GetIds(a) if a.Name == "ConsumableItems" then return { 50, 51, 52, 53, 54, 55, 58 } end return {} end
      function addWare(id, name, cost)
        locs[id] = { X = 20 + 5 * (id - 50), Y = 30 }
        stock[#stock + 1] = { ObjectId = id, Cost = cost }
        return { ObjectId = id, Name = name, Cost = cost }
      end
      -- Supply the final label amount; this fixture exercises its pass-through.
      food = addWare(50, "RoomRewardHealDrop", 63)
      UpdateCostText(food)
      bag = addWare(51, "BlindBoxLoot", 125)
      bag.ReplaceWithRandomLoot = "HiddenBoon"
      UpdateCostText(bag)
      health = addWare(52, "ForbiddenShopItem", 25)
      health.HealthCost = 10
      UpdateCostText(health)
      invisible = addWare(53, "RoomRewardMaxHealthDrop", 125)
      UpdateCostText(invisible, true) -- recolour only: no label was created
      UpdateCostText(addWare(54, "ForbiddenShopItem", 0))
      UpdateCostText(addWare(55, "RoomRewardMaxHealthDrop", 125))
      DestroyTextBox({ Id = 55 })
      LootObjects[56] = addWare(56, "StackUpgrade", 80)
      UpdateCostText(LootObjects[56])
      LootObjects[57] = addWare(57, "WeaponUpgrade", 200)
      UpdateCostText(LootObjects[57])
      LootObjects[57].Purchased = true -- still alive during purchase animation
      UpdateCostText(addWare(58, "StoreRewardMetaPointDrop", 25))
      -- A stock option is not a spawned item.
      CurrentRun.CurrentRoom.Store.StoreOptions = {{ Name = "ZeusUpgrade", Cost = 150 }}
    """)

    def rows():
        obs, _ = lua.eval("AgentBridge.Snapshot()")
        return {row.id: (row.kind, row.cost, row.name) for row in obs.pickups.values()}

    assert rows() == {
        50: ("RoomRewardHealDrop", 63, None),
        51: ("ware", 125, None),
        52: ("consumable", None, None),
        53: ("consumable", None, None),
        54: ("consumable", None, None),
        55: ("consumable", None, None),
        56: ("StackUpgrade", 80, "StackUpgrade"),
        58: ("RoomRewardMetaPointDrop", 25, None),
    }
    # The consumed object disappears, even with a stale entry in spawned stock.
    lua.execute("Destroy({ Id = 50 })")
    assert set(rows()) == {51, 52, 53, 54, 55, 56, 58}


@pytest.fixture
def ware_in_range(lua):
    lua.execute("""
      locs[50] = { X = 90, Y = 30 }
      locs[70] = { X = 250, Y = 0 }
      LootObjects = { [70] = { Name = "ZeusUpgrade" } }
      liveIds[60] = true
      ScreenAnchors = { UsePrompts = { [50] = 60 } }
      topScreen = "InGameUI"
      CurrentRun.CurrentRoom.Store = { SpawnedStoreItems = {{ ObjectId = 50, Cost = 50 }} }
      function GetIds(a) return a.Name == "ConsumableItems" and { 50 } or {} end
      LockCamera({ Id = CurrentRun.Hero.ObjectId, Duration = 0 })
      UpdateCostText({ ObjectId = 50, Name = "RoomRewardHealDrop", Cost = 50 })
    """)

    def rows():
        obs, _ = lua.eval("AgentBridge.Snapshot()")
        assert not obs.errors
        return {row.id: row for row in obs.pickups.values()}

    return lua, rows


@pytest.mark.parametrize("change", [
    "co = coroutine.create(LeaveRoom); assert(coroutine.resume(co, CurrentRun, {}))",
    "locs[50].X = 121",
    "PanCamera({ Ids = 60, Duration = 1 })",
    "PanCamera = nil; GetCameraZoom = nil",
    "local err = {}; local ok, actual = pcall(PanCamera, { Id = 1, Error = err }); assert(not ok and err == actual)",
    "IsInputAllowed = function() error('input query failed') end",
])
def test_world_ware_gate_only_hides_price_and_icon(ware_in_range, change):
    lua, rows = ware_in_range
    lua.execute(change)
    observed = rows()
    assert observed[50].kind == "consumable" and observed[50].cost is None
    assert observed[50].ware is True and observed[50].usePrompt is None
    assert observed[70].name == "ZeusUpgrade"


@pytest.mark.parametrize("query", ["return nil", "error('screen query failed')"])
def test_unknown_screen_hides_ware_details_and_preserves_pickups(ware_in_range, query):
    lua, rows = ware_in_range
    assert rows()[50].cost == 50
    lua.execute("GetTopScreenName = function() " + query + " end")
    observed = rows()
    assert observed[50].kind == "consumable" and observed[50].cost is None
    assert observed[50].usePrompt is None and observed[70].name == "ZeusUpgrade"


def test_a_hero_pan_extends_camera_settling_even_after_another_lock(ware_in_range):
    lua, rows = ware_in_range
    assert rows()[50].cost == 50
    lua.execute("PanCamera({ Id = 1, Duration = 2 }); _worldTime = 1; LockCamera({ Ids = 1, Duration = 0 })")
    assert rows()[50].cost is None
    lua.execute("_worldTime = 2; GetCameraZoom = nil")
    assert rows()[50].cost == 50 and rows()[50].usePrompt is True
    lua.execute("locs[50].X = 121")
    assert rows()[50].cost is None
    lua.execute("locs[50].X = 90")
    assert rows()[50].cost == 50


def test_shop_labels_survive_load_callback_after_room_start(lua):
    lua.execute("""
      topScreen = "LoadScreen"
      CurrentRun.CurrentRoom = { Name = "A_Shop01", ChosenRewardType = "Shop" }
      locs[50] = { X = 80, Y = 30 }
      function GetIds(a) return a.Name == "ConsumableItems" and { 50 } or {} end
      function startRoomPresentation(run, room)
        -- The unthreaded shop reward spawns before the presentation's wait.
        local ware = { ObjectId = 50, Name = "RoomRewardHealDrop", Cost = 63 }
        UpdateCostText(ware)
        room.Store = { SpawnedStoreItems = {{ ObjectId = 50, Cost = 63 }} }
        coroutine.yield()
        LockCamera({ Id = run.Hero.ObjectId, Duration = 2 })
      end
      local start = coroutine.create(StartRoom)
      assert(coroutine.resume(start, CurrentRun, CurrentRun.CurrentRoom))
      -- RoomManager's load handler is registered before the bridge's.
      for _, h in ipairs(loadHooks) do h({ name = "A_Shop01" }) end
      assert(coroutine.resume(start))
      topScreen = "InGameUI"
      liveIds[60] = true
      ScreenAnchors = { UsePrompts = { [50] = 60 } }
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.pickups[1].cost is None
    lua.execute("_worldTime = 2")
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert (obs.pickups[1].kind, obs.pickups[1].cost, obs.pickups[1].usePrompt) == (
        "RoomRewardHealDrop", 63, True,
    )
    assert obs.wares is None
    assert info.wares.labelsAtLoad == 1 and info.wares.gate == "ready"
    assert info.wares["items"][1].price == "shown" and info.wares["items"][1].prompt == "drawn"

    # A new visit can reuse a room table and object ID. A recolour alone
    # cannot revive the label from the previous visit.
    lua.execute("""
      function startRoomPresentation(run, room)
        UpdateCostText({ ObjectId = 50, Name = "RoomRewardHealDrop", Cost = 63 }, true)
        LockCamera({ Id = run.Hero.ObjectId, Duration = 0 })
      end
      StartRoom(CurrentRun, CurrentRun.CurrentRoom)
    """)
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert obs.pickups[1].cost is None and obs.pickups[1].usePrompt is None
    assert info.wares["items"][1].price == "label_missing"


@pytest.mark.parametrize(("change", "gate", "price", "prompt"), [
    ("GetIds = function() return {} end", "ready", "pickup_not_seen", None),
    ("IsInputAllowed = function() return false end", "input_blocked_boolean", "input_blocked_boolean", None),
    ("IsInputAllowed = function() error('blocked') end", "input_query_failed", "input_query_failed", None),
    ("PanCamera({ Id = 60 })", "camera_unobserved", "camera_unobserved", None),
    ("locs[50].X = 121", "ready", "out_of_range", None),
    ("DestroyTextBox({ Ids = { 50 } })", "ready", "label_missing", None),
    ("ScreenAnchors.UsePrompts[50] = nil", "ready", "shown", "anchor_missing"),
    ("liveIds[60] = nil", "ready", "shown", "anchor_not_live"),
])
def test_shop_diagnostics_are_log_only(ware_in_range, change, gate, price, prompt):
    lua, _ = ware_in_range
    lua.execute(change)
    obs, info = lua.eval("AgentBridge.Snapshot()")
    if price != "pickup_not_seen":
        row = next(row for row in obs.pickups.values() if row.id == 50)
        assert bool(row.usePrompt) is False
        assert row.cost == (50 if price == "shown" else None)
    assert obs.wares is None
    assert info.wares.gate == gate
    assert info.wares["items"][1].price == price
    assert info.wares["items"][1].prompt == prompt


def test_preboss_room_with_a_regular_reward_reports_no_stock(lua):
    lua.execute("""
      CurrentRun.CurrentRoom = { Name = "A_PreBoss01", ForcedFirstReward = "Shop", ChosenRewardType = "StackUpgrade" }
    """)
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert obs.wares is None
    assert info.wares.gate == "no_stock" and info.wares.reward == "StackUpgrade"


def test_price_observer_preserves_arguments_returns_and_errors(lua):
    assert lua.eval("""
      (function()
        local ware = { ObjectId = 50, Cost = 63 }
        local result = table.pack(UpdateCostText(ware, false))
        local failure = {}
        local ok, err = pcall(UpdateCostText, { Error = failure })
        return AgentBridge.WareLabels ~= nil and AgentBridge.WareLabels[50].cost == 63 and costCalls == 2
          and result.n == 3 and result[1] == ware and result[2] == nil and result[3] == false
          and not ok and err == failure
      end)()
    """)


def test_house_overrides_stale_room(lua):
    lua.execute("""
      function GetMapName() return "DeathArea" end
      locs[60] = { X = 10, Y = 20 }; locs[61] = { X = 30, Y = 40 }
      MapState.ActiveObstacles = {
        [60] = { OnUsedFunctionName = "DeathAreaSwitchRoom", OnUsedFunctionArgs = { Name = "RoomPreRun" } } }
      function GetIdsByType(a) if a.Name == "NewRunDoor" then return { 61 } end return {} end
    """)
    run_one_tick(lua)
    obs = [m for m in messages(lua) if m.kind == "obs"][-1].data["obs"]
    assert obs["room"] == {"name": "DeathArea", "house": True, "combat": False}
    assert obs["enemies"] == [] and obs["doors"] == []
    assert obs["house"]["exits"] == [
        {"id": 60, "x": 10, "y": 20, "kind": "room", "to": "RoomPreRun", "usePrompt": False},
        {"id": 61, "x": 30, "y": 40, "kind": "run", "usePrompt": False}]


def test_bridge_is_excluded_from_game_saves(lua):
    # Hades pickles every global not in SaveIgnores; functions inside a table break the save.
    assert lua.eval('SaveIgnores["AgentBridge"]') is True
    bad = lua.eval("""(function()
      for k, v in pairs(_G) do
        if type(v) == "table" and not SaveIgnores[k] and k ~= "_G" and k:sub(1, 1) ~= "_" then
          for _, x in pairs(v) do if type(x) == "function" and k == "AgentBridge" then return k end end
        end
      end
      return nil end)()""")
    assert bad is None


def test_the_rails_rounds_only_while_they_are_drawn(lua):
    run_one_tick(lua)
    assert "gunAmmo" not in [m for m in messages(lua) if m.kind == "obs"][-1].data["obs"]["hero"]
    lua.execute("ScreenAnchors = ScreenAnchors or {}; ScreenAnchors.GunUI = 77")
    run_one_tick(lua)
    assert [m for m in messages(lua) if m.kind == "obs"][-1].data["obs"]["hero"]["gunAmmo"] == 2
    lua.execute("ShowingCombatUI = nil")
    run_one_tick(lua)
    assert "gunAmmo" not in [m for m in messages(lua) if m.kind == "obs"][-1].data["obs"]["hero"]


def test_hud_hidden_drops_hud_fields_and_hidden_traits(lua):
    lua.execute("""ShowingCombatUI = nil
      CurrentRun.Hero.Traits[2] = { Name = "Secret", Hidden = true }""")
    run_one_tick(lua)
    h = [m for m in messages(lua) if m.kind == "obs"][-1].data["obs"]["hero"]
    assert "hp" not in h and "money" not in h and "traits" not in h and "x" in h
    lua.execute("ShowingCombatUI = true")
    run_one_tick(lua)
    h = [m for m in messages(lua) if m.kind == "obs"][-1].data["obs"]["hero"]
    assert [t["name"] for t in h["traits"]] == ["SwordBaseUpgrade"]


def test_a_removed_boon_does_not_cut_the_tray_short(lua):
    """The game's RemoveValue leaves a hole; the new boon goes to the end."""
    lua.execute("""ShowingCombatUI = true
      local traits = CurrentRun.Hero.Traits
      for i, name in pairs({ [2] = "AresWeaponTrait", [3] = "AthenaRushTrait", [4] = "ZeusRangedTrait" }) do
        traits[i] = { Name = name, Slot = "S" .. i }
      end
      traits[2] = nil
      traits[7] = { Name = "DionysusWeaponTrait", Slot = "S2" }
      traits.Count = 5""")
    run_one_tick(lua)
    h = [m for m in messages(lua) if m.kind == "obs"][-1].data["obs"]["hero"]
    assert [t["name"] for t in h["traits"]] == ["SwordBaseUpgrade", "AthenaRushTrait", "ZeusRangedTrait",
                                                "DionysusWeaponTrait"]


def test_hidden_room_reward_masks_door(lua):
    lua.execute("""locs[70] = { X = 1, Y = 1 }
      function HasHeroTraitValue(k) return k == "HiddenRoomReward" end
      OfferedExitDoors = { [70] = { ReadyToUse = true, Room = { ChosenRewardType = "Boon", ForceLootName = "ZeusUpgrade" } } }""")
    run_one_tick(lua)
    d = [m for m in messages(lua) if m.kind == "obs"][-1].data["obs"]["doors"][0]
    assert d["reward"] == "Hidden" and "god" not in d


MIRROR_STUBS = """
mapName = "DeathAreaBedroom"
function GetMapName() return mapName end
function GetIdsByType(a)
  if a.Name == "MetaUpgradeScreen" then return { 80 } end
  return {}
end
locs[80] = { X = 480, Y = 190 }
locs[81] = { X = 954, Y = 996 }
locs[82] = { X = 1155, Y = 372 }
locs[83] = { X = 1155, Y = 417 }
locs[84] = { X = 1155, Y = 462 }
locs[85] = { X = 1155, Y = 507 }
locs[88] = { X = 650, Y = 478 }
GameState = {
  Resources = { MetaPoints = 62, LockKeys = 15 },
  MetaUpgrades = { StaminaMetaUpgrade = 1, UnseenMetaUpgrade = 4 },
  MetaUpgradesSelected = { "DoorHealMetaUpgrade", "HealthMetaUpgrade",
                           "StaminaMetaUpgrade", "FirstStrikeMetaUpgrade", "UnseenMetaUpgrade" },
}
function GetNumMetaUpgrades(name) return GameState.MetaUpgrades[name] or 0 end
function GetMetaUpgradePurchasePrice(data) return data.CostTable[GetNumMetaUpgrades(data.Name) + 1] end
ScreenAnchors = {
  ResourceShowing = { MetaPoints = true },
  ResourceAnchorIds = { MetaPoints = 86 },
  LevelUpScreen = {
    KeepOpen = true,
    Components = {
      CloseButton = { Id = 81 }, SubTitle = { Id = 87 },
      Backing1 = {}, Backing2 = {}, Backing3 = {}, Backing4 = {},
      RightArrowButton1 = { Id = 82, HandleType = "Add", LastEnabled = true,
                           Data = { Name = "DoorHealMetaUpgrade", NextCost = 10, CostTable = { 10, 20, 40 } } },
      RightArrowButton2 = { Id = 83, HandleType = "Add", LastEnabled = true,
                           Data = { Name = "HealthMetaUpgrade", NextCost = 40, CostTable = { 40, 45 } } },
      LockIcon2 = {},
      RightArrowButton3 = { Id = 84, HandleType = "Add", LastEnabled = false,
                           Data = { Name = "StaminaMetaUpgrade", CostTable = { 50 } } },
      RightArrowButton4 = { Id = 85, HandleType = "Add", LastEnabled = false,
                           Data = { Name = "FirstStrikeMetaUpgrade", NextCost = 70, CostTable = { 70, 90 } } },
      Backing4Swap = { Id = 88, Name = "FirstStrikeMetaUpgrade" },
      LockBacking5 = {},
    }
  }
}
"""


def test_mirror_is_located_in_bedroom_and_only_visible_darkness_is_exported(lua):
    lua.execute(MIRROR_STUBS)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.house.mirror.id == 80 and obs.house.mirror.x == 480 and obs.house.mirror.y == 190
    assert obs.house.darkness == 62
    assert obs.mirror is None  # Even if the screen anchor and saved ranks still exist.

    lua.execute('ScreenAnchors.ResourceShowing.MetaPoints = false')
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.house.darkness is None and obs.mirror is None

    lua.execute('mapName = "RoomPreRun"; ScreenAnchors.ResourceShowing.MetaPoints = true')
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.house.mirror is None and obs.house.darkness == 62


def test_mirror_menu_projects_only_visible_rows_and_controls(lua):
    lua.execute(MIRROR_STUBS)
    lua.execute('ActiveScreens.MetaUpgrade = {}; ShowingCombatUI = false')
    run_one_tick(lua)
    obs = [m for m in messages(lua) if m.kind == "obs"][-1].data["obs"]
    assert "errors" not in obs
    assert obs["house"]["darkness"] == 62
    assert obs["mirror"] == {
        "darkness": 62,
        "close": {"x": 954, "y": 996},
        "unlockButtons": [],
        "upgrades": [
            {"name": "DoorHealMetaUpgrade", "rank": 0, "nextCost": 10, "canBuy": True,
             "locked": False, "x": 1155, "y": 372},
            {"name": "HealthMetaUpgrade", "rank": 0, "canBuy": False, "locked": True, "x": 1155, "y": 417},
            {"name": "StaminaMetaUpgrade", "rank": 1, "maxRank": 1, "canBuy": False,
             "locked": False, "x": 1155, "y": 462},
            {"name": "FirstStrikeMetaUpgrade", "rank": 0, "nextCost": 70, "canBuy": False,
             "locked": False, "selected": "FirstStrikeMetaUpgrade", "swap": {"x": 650, "y": 478},
             "x": 1155, "y": 507},
        ],
    }


def test_mirror_waits_for_opening_and_purchase_redraw(lua):
    lua.execute(MIRROR_STUBS)
    lua.execute("ActiveScreens.MetaUpgrade = {}; ScreenAnchors.LevelUpScreen.KeepOpen = nil")
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.mirror is None

    lua.execute("ScreenAnchors.LevelUpScreen.KeepOpen = true; GameState.MetaUpgrades.DoorHealMetaUpgrade = 1")
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert all(row.name != "DoorHealMetaUpgrade" for row in obs.mirror.upgrades.values())

    lua.execute("ScreenAnchors.LevelUpScreen.Components.RightArrowButton1.Data.NextCost = 20")
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.mirror.upgrades[1].rank == 1 and obs.mirror.upgrades[1].nextCost == 20

    lua.execute('ActiveScreens.MetaUpgrade = nil; ShowingCombatUI = false')
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.mirror is None and obs.house.darkness is None


def test_read_only_mirror_has_no_purchase_controls(lua):
    lua.execute(MIRROR_STUBS)
    lua.execute("""
      ActiveScreens.MetaUpgrade = {}
      ShowingCombatUI = false
      local screen = ScreenAnchors.LevelUpScreen
      screen.ReadOnly = true
      screen.Components = { CloseButton = { Id = 81 }, Backing1 = {}, UpgradeValueTotal1 = {} }
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.house.darkness is None and obs.mirror.darkness is None
    assert obs.mirror["keys"] is None and len(obs.mirror.unlockButtons) == 0
    assert [dict(row) for row in obs.mirror.upgrades.values()] == [
        {"name": "DoorHealMetaUpgrade", "rank": 0, "canBuy": False, "locked": False},
    ]


HOUSE_GIFT_STUBS = """
mapName = "DeathArea"
function GetMapName() return mapName end
function GetIdsByType(a)
  if a.Name == "GiftRack" then return { 90 } end
  return {}
end
function Contains(t, wanted)
  for _, v in ipairs(t) do if v == wanted then return true end end
  return false
end
function IsAlive(a) return a.Id ~= 92 end
function IdExists(a) return a.Id == 98 or a.Id == 100 end
function GetGenusName(unit) return unit.GenusName or unit.Name end
function GetUseData(unit) return unit.DrawnUseData end
function NotifyOnInteract(a) return a.Notify end
function CanReceiveGift() error("The bridge must not recompute gift eligibility") end
function GetNextGiftResource() error("The bridge must not query hidden gift data") end
GiftIconData = { GiftPoints = { GiftText = "GiftUseText" },
                 SuperGiftPoints = { GiftText = "SuperGiftUseText" } }
locs[90] = { X = 480, Y = 190 }
locs[91] = { X = 34.07, Y = 180.23 }
locs[92] = { X = 41, Y = 195 }
locs[93] = { X = 60, Y = 211 }
locs[94] = { X = 205, Y = 280 }
locs[95] = { X = 323, Y = 280 }
locs[96] = { X = 441, Y = 280 }
locs[97] = { X = 960, Y = 1030 }
ActiveEnemies[91] = {
  Name = "NPC_Cerberus_01", Groups = { "NPCs", "EnemyTeam" }, CanReceiveGift = true,
  GiftText = { GiftPoints = "CerberusGiftAndPetText", SuperGiftPoints = "CerberusSuperGiftAndPetText" },
  DrawnUseData = { BaseUseText = "UseTalkToCerberus", GiftAvailable = "CerberusGiftAndPetText",
                   GiftResourceAmount = 1 },
}
ActiveEnemies[92] = { Name = "DeadNPC", Groups = { "NPCs" } }
ActiveEnemies[93] = { Name = "NonNPC", Groups = { "EnemyTeam" } }
GameState = {
  Gift = { NPC_Cerberus_01 = { Value = 5 }, HiddenNPC = { Value = 4 } },
  Resources = { GiftPoints = 3, SuperGiftPoints = 50 },
  LastAwardTrait = "MaxHealthKeepsakeTrait",
}
CurrentRun.Hero.Traits[2] = { Name = "MaxHealthKeepsakeTrait", Slot = "Keepsake", AnchorId = 98 }
ScreenAnchors = {
  UsePrompts = {},
  ResourceShowing = { GiftPoints = true },
  ResourceAnchorIds = { GiftPoints = 100 },
  AwardMenuScreen = {
    KeepOpen = true, LastTrait = "OldSelection", SelectedFrame = 99,
    Components = {
      UpgradeToggle1 = { Id = 94, Data = { Gift = "MaxHealthKeepsakeTrait", Unlocked = true } },
      UpgradeToggle2 = { Id = 95, Data = { Gift = "HiddenKeepsake", Unlocked = false } },
      UpgradeToggle3 = { Id = 96, Data = { Gift = "ReincarnationTrait", Unlocked = true }, Blocked = true },
      UpgradeToggle1Legendary = { Id = 93, Data = { Gift = "HiddenCompanion", Unlocked = true } },
      CloseButton = { Id = 97 },
    }
  },
}
"""


@pytest.fixture
def house_lua():
    rt = lupa52.LuaRuntime(unpack_returned_tuples=True)
    rt.execute(STUBS + HOUSE_GIFT_STUBS)
    rt.execute(MOD.read_text())
    return rt


def test_house_gift_uses_drawn_prompt_and_visible_nectar_only(house_lua):
    obs, _ = house_lua.eval("AgentBridge.Snapshot()")
    npc = obs.house.characters[1]
    assert len(obs.house.characters) == 1 and npc.name == "NPC_Cerberus_01"
    assert (npc.id, npc.x, npc.y) == (91, 34.1, 180.2)
    assert npc.giftPrompt is None and npc.usePrompt is False
    assert obs.house.nectar == 3 and obs.house.keepsakeRack is None
    assert obs.house.equippedKeepsake is None and obs.awardMenu is None

    house_lua.execute("""
      local npc = ActiveEnemies[91]
      assert(GetUseData(npc) == npc.DrawnUseData)
      ScreenAnchors.UsePrompts[91] = 101
      GameState.Gift.NPC_Cerberus_01.Value = 8
      npc.DrawnUseData.GiftAvailable = "CerberusSuperGiftAndPetText"
      npc.DrawnUseData.GiftResourceAmount = 2
      ScreenAnchors.ResourceShowing.GiftPoints = false
    """)
    obs, _ = house_lua.eval("AgentBridge.Snapshot()")
    npc = obs.house.characters[1]
    assert obs.house.nectar is None and npc.talkPrompt is True
    assert npc.usePrompt is True and npc.promptTarget is True
    assert dict(npc.giftPrompt) == {"resource": "GiftPoints", "amount": 1}

    house_lua.execute("GetUseData(ActiveEnemies[91]); ScreenAnchors.UsePrompts[90] = 102")
    obs, _ = house_lua.eval("AgentBridge.Snapshot()")
    npc = obs.house.characters[1]
    assert npc.usePrompt is True and npc.promptTarget is False
    assert dict(npc.giftPrompt) == {"resource": "SuperGiftPoints", "amount": 2}

    house_lua.execute('ActiveScreens.Dialog = {}')
    obs, _ = house_lua.eval("AgentBridge.Snapshot()")
    assert obs.house.characters is None and obs.awardMenu is None
    house_lua.execute('ActiveScreens.Dialog = nil; ActiveEnemies[91] = nil')
    obs, _ = house_lua.eval("AgentBridge.Snapshot()")
    assert len(obs.house.characters) == 0


def test_house_rack_names_and_selection_follow_drawn_icons(house_lua):
    house_lua.execute('mapName = "RoomPreRun"; ScreenAnchors.UsePrompts[90] = 102')
    obs, _ = house_lua.eval("AgentBridge.Snapshot()")
    assert dict(obs.house.keepsakeRack) == {"id": 90, "x": 480, "y": 190, "usePrompt": True, "promptTarget": True}
    assert obs.awardMenu is None and obs.house.equippedKeepsake is None

    house_lua.execute("ShowingCombatUI = false; ActiveScreens.AwardMenu = {}")
    run_one_tick(house_lua)
    obs = [m for m in messages(house_lua) if m.kind == "obs"][-1].data["obs"]
    assert "errors" not in obs
    assert "nectar" not in obs["house"] and "keepsakeRack" not in obs["house"]
    assert obs["awardMenu"] == {
        "close": {"id": 97, "x": 960, "y": 1030},
        "equipped": "MaxHealthKeepsakeTrait",
        "keepsakes": [
            {"id": 94, "index": 1, "name": "MaxHealthKeepsakeTrait", "x": 205, "y": 280,
             "available": True, "locked": False, "equipped": True},
            {"id": 95, "index": 2, "x": 323, "y": 280, "available": False, "locked": True, "equipped": False},
            {"id": 96, "index": 3, "name": "ReincarnationTrait", "x": 441, "y": 280,
             "available": False, "locked": True, "equipped": False},
        ],
    }
    house_lua.execute("ScreenAnchors.AwardMenuScreen.SelectedFrame = nil")
    obs, _ = house_lua.eval("AgentBridge.Snapshot()")
    assert obs.awardMenu.equipped is None

    house_lua.execute('ActiveScreens.MetaUpgrade = {}; ShowingCombatUI = true')
    obs, _ = house_lua.eval("AgentBridge.Snapshot()")
    assert obs.awardMenu is None
    house_lua.execute('ActiveScreens = {}; ScreenAnchors.TraitBacking = 103')
    obs, _ = house_lua.eval("AgentBridge.Snapshot()")
    assert obs.awardMenu is None and obs.house.equippedKeepsake == "MaxHealthKeepsakeTrait"
    house_lua.execute('topScreen = "PauseScreen"')
    obs, _ = house_lua.eval("AgentBridge.Snapshot()")
    assert obs.house.equippedKeepsake is None and obs.awardMenu is None


def fire(lua, owner, projectile=None, weapon="W"):
    proj = 'nil' if projectile is None else '"%s"' % projectile
    lua.execute("for _, h in ipairs(firedHooks) do h({ OwnerTable = { ObjectId = %d }, name = '%s', ProjectileName = %s }) end"
                % (owner, weapon, proj))


def test_only_visible_attackers_count_and_ages_use_world_time(lua):
    lua.execute("_worldTime = 10; locs[99] = { X = 5, Y = 5 }")  # 99 has a position but is not listed
    run_one_tick(lua)                      # enemy 7 is listed: a visible attacker
    fire(lua, 7, "BoneShot")
    fire(lua, 99, "LavaSplash")            # not listed (e.g. a lava tile): ignored
    fire(lua, 1, "Slash")                  # the hero: recorded in a separate ledger
    lua.execute("_worldTime = 10.4; AgentBridge.Interval = 0.2")  # interval change must not matter
    fired, nshots, shot_owner, shot_age, has_obs_shots = lua.eval("""(function()
      local o, i = AgentBridge.Snapshot()
      return o.enemies[1].firedAgo, #i.shots, i.shots[1].owner, i.shots[1].age, o.shots ~= nil end)()""")
    assert fired == 0.4 and nshots == 2 and shot_owner == 7 and shot_age == 0.4
    assert has_obs_shots is False          # shots are logging-only
    assert lua.eval("AgentBridge.Fired[99]") is None


def test_attack_memory_expires_and_reload_clears(lua):
    lua.execute("_worldTime = 0")
    run_one_tick(lua)
    fire(lua, 7, "P")
    lua.execute("_worldTime = 2.1")
    assert lua.eval("AgentBridge.Snapshot().enemies[1].firedAgo") is None
    assert lua.eval("#select(2, AgentBridge.Snapshot()).shots") == 0
    fire(lua, 7)
    lua.execute("for _, h in ipairs(loadHooks) do h({}) end")
    assert lua.eval("next(AgentBridge.Fired)") is None and lua.eval("next(AgentBridge.VisibleAttackers)") is None


def test_elysium_traps_export_facing_and_armed_pose(lua):
    lua.execute("""
      locs[1] = { X = 0, Y = 0 }
      locs[20] = { X = 10, Y = 20 }
      locs[21] = { X = 30, Y = 40 }
      locs[22] = { X = 5000, Y = 0 }
      ActiveEnemies[20] = { ObjectId = 20, Name = "ArcherTrap", ToggleTrap = true }
      ActiveEnemies[21] = { ObjectId = 21, Name = "PhalanxTrap", ToggleTrap = true }
      ActiveEnemies[22] = { ObjectId = 22, Name = "ArcherTrap", ToggleTrap = true }
      _worldTime = 5
      SetAnimation({ DestinationId = 20, Name = "ArcherTrapPreAttack" })
      SetAnimation({ DestinationId = 21, Name = "PhalanxTrapPreAttack" })
      SetAnimation({ DestinationId = 22, Name = "ArcherTrapPreAttack" })
      _worldTime = 5.4
    """)
    obs, _info = lua.eval("AgentBridge.Snapshot()")
    by = rows_by_id(obs.traps)
    assert by[20]["angle"] == 90
    assert by[20]["windup"]["name"] == "ArcherTrapPreAttack"
    assert by[20]["windup"]["ago"] == 0.4
    assert by[21]["angle"] == 90
    assert by[21]["windup"]["name"] == "PhalanxTrapPreAttack"
    # Off screen: position only. The pre-attack and a later launch are not cues.
    assert "angle" not in by[22] and "windup" not in by[22] and "firedAgo" not in by[22]
    fire(lua, 22, "ArcherTrapWeapon")
    obs, _info = lua.eval("AgentBridge.Snapshot()")
    far = rows_by_id(obs.traps)[22]
    assert "firedAgo" not in far and "windup" not in far
    # The idle graphic is not the armed tell.
    lua.execute('SetAnimation({ DestinationId = 20, Name = "ArcherTrapIdle" })')
    obs, _info = lua.eval("AgentBridge.Snapshot()")
    archer = rows_by_id(obs.traps)[20]
    assert "windup" not in archer
    assert archer["angle"] == 90


def test_offscreen_launch_is_not_remembered_when_the_hero_returns(lua):
    lua.execute("""
      locs[1] = { X = 0, Y = 0 }
      locs[20] = { X = 10, Y = 0 }
      ActiveEnemies[20] = { ObjectId = 20, Name = "ArcherTrap", ToggleTrap = true }
      _worldTime = 3
    """)
    lua.eval("AgentBridge.Snapshot()")
    # 810 from the statue: outside the 800 inset. The previous snapshot had it on screen.
    lua.execute("locs[1] = { X = 820, Y = 0 }; _worldTime = 3.05")
    fire(lua, 20, "ArcherTrapWeapon")
    lua.execute("locs[1] = { X = 0, Y = 0 }")
    obs, _info = lua.eval("AgentBridge.Snapshot()")
    trap = rows_by_id(obs.traps)[20]
    assert "firedAgo" not in trap


def test_stale_trap_graphic_is_not_exported_as_a_windup(lua):
    lua.execute("""
      locs[1] = { X = 0, Y = 0 }
      locs[20] = { X = 10, Y = 0 }
      ActiveEnemies[20] = { ObjectId = 20, Name = "ArcherTrap", ToggleTrap = true }
      _worldTime = 5
      SetAnimation({ DestinationId = 20, Name = "ArcherTrapPreAttack" })
      _worldTime = 7.25
      animationNames[20] = "ArcherTrapIdle"
    """)
    obs, _info = lua.eval("AgentBridge.Snapshot()")
    trap = rows_by_id(obs.traps)[20]
    assert "windup" not in trap
    assert trap["angle"] == 90


def test_invisible_trap_launch_is_not_exported_once_it_is_drawn(lua):
    lua.execute("""
      locs[1] = { X = 0, Y = 0 }
      locs[20] = { X = 10, Y = 0 }
      ActiveEnemies[20] = { ObjectId = 20, Name = "ArcherTrap", ToggleTrap = true, IsInvisible = true }
      _worldTime = 4
    """)
    lua.eval("AgentBridge.Snapshot()")
    fire(lua, 20, "ArcherTrapWeapon")
    lua.execute("ActiveEnemies[20].IsInvisible = false; _worldTime = 4.05")
    obs, _info = lua.eval("AgentBridge.Snapshot()")
    trap = rows_by_id(obs.traps)[20]
    assert "firedAgo" not in trap


def rows_by_id(rows):
    return {row.id: dict(row) for row in rows.values()}


def test_trap_classification_and_drawn_fuse_lifetime(lua):
    lua.execute("""
      locs[20] = { X = 3, Y = 5 }; locs[21] = { X = 4, Y = 6 }
      locs[22] = { X = 5, Y = 7 }; locs[23] = { X = 6, Y = 8 }
      ActiveEnemies[20] = { Name = "DartTrapEmitter" }
      ActiveEnemies[21] = { ObjectId = 21, Name = "BlastCubeFused", HideHealthBar = true,
        FuseActivated = true, FuseWarningAnimation = "BlastWarningDecal", FlashOnFuse = true }
      ActiveEnemies[22] = { Name = "LavaTileTriangle01", HideHealthBar = true }
      MapState.ActiveObstacles = { [23] = { Name = "TartarusRubble02", HideHealthBar = true, MaxHealth = 1 } }
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert set(rows_by_id(obs.enemies)) == {7}
    assert rows_by_id(obs.traps) == {20: {"id": 20, "x": 3, "y": 5, "name": "DartTrapEmitter", "disabled": False}}
    breakables = rows_by_id(obs.breakables)
    assert set(breakables) == {8, 21, 23} and "fusing" not in breakables[21]
    assert breakables[23]["name"] == "TartarusRubble02"

    lua.execute("""
      _worldTime = 10
      Flash({ Id = 21, Speed = 3, MinFraction = 0, MaxFraction = 0.5, Color = Color.Yellow, Duration = 1 })
      CreateAnimation({ DestinationId = 21, Name = "BlastWarningDecal" })
      FireEvent({ ObjectId = 20 }, "DartTrapWeapon", 1)
      StopAnimation({ DestinationId = 21, Name = "BlastWarningDecal" })
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert rows_by_id(obs.breakables)[21]["fusing"] is True  # Flash still active.
    assert obs.traps[1].firedAgo == 0
    lua.execute("_worldTime = 11")
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert "fusing" not in rows_by_id(obs.breakables)[21]

    lua.execute('CreateAnimation({ DestinationId = 21, Name = "BlastWarningDecal" })')
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert rows_by_id(obs.breakables)[21]["fusing"] is True
    lua.execute("ActiveEnemies[21] = nil")
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert 21 not in rows_by_id(obs.breakables)


def test_alecto_rage_loop_keeps_start_age_across_its_auxiliary_blast(lua):
    lua.execute("""
      ActiveEnemies[7].ObjectId = 7
      _worldTime = 12
      SetAnimation({ DestinationId = 7, Name = "AlectoRageBuild_Start" })
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert dict(obs.enemies[1].windup) == {"kind": "pose", "name": "AlectoRageBuild_Start", "ago": 0}
    assert obs.windupDiagnostics is None
    lua.execute("""
      _worldTime = 12.04
      FireEvent(ActiveEnemies[7], "HarpyBuildRageBlast", 1, "HarpyBeamAlecto")
    """)
    assert lua.eval("AgentBridge.Snapshot().enemies[1].windup.ago") == 0.04
    lua.execute("""
      _worldTime = 12.22
      animationNames[7] = "AlectoRageBuild_Loop"  -- native transition
    """)
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert dict(obs.enemies[1].windup) == {
        "kind": "pose", "name": "AlectoRageBuild_Start", "ago": 0.22,
    }
    assert info.windupDiagnostics.loopObserved == 1
    assert info.windupDiagnostics.loopResolved is None
    assert info.windupDiagnostics.loopReadFailed is None
    assert info.windupDiagnostics.loopFallback == 1
    lua.execute('_worldTime = 12.5; SetAnimation({ Id = 7, Name = "AlectoRageBuild_Loop" })')
    assert lua.eval("AgentBridge.Snapshot().enemies[1].windup.ago") == 0.5
    lua.execute('animationNames[7] = "Passive"')  # the engine can cancel the pose directly
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert obs.enemies[1].windup is None
    assert info.windupDiagnostics.rageGraphicChanged == "Passive"
    # A second draw that ends on another graphic keeps the first (076 P3),
    # and a repeat of a known graphic is not appended again.
    for ending in ("Stunned", "Passive"):
        lua.execute(f"""
          SetAnimation({{ DestinationId = 7, Name = "AlectoRageBuild_Start" }})
          animationNames[7] = "AlectoRageBuild_Loop"
        """)
        lua.eval("AgentBridge.Snapshot()")
        lua.execute(f'animationNames[7] = "{ending}"')
        obs, info = lua.eval("AgentBridge.Snapshot()")
        assert obs.enemies[1].windup is None
    assert info.windupDiagnostics.rageGraphicChanged == "Passive,Stunned"
    lua.execute("""
      SetAnimation({ DestinationId = 7, Name = "AlectoRageBuild_Start" })
      animationNames[7] = "AlectoRageBuild_Loop"
      SetAnimation({ Id = 7, Name = "AlectoRageBuild_End" })
      animationNames[7] = "AlectoRageBuild_Loop"
    """)
    assert lua.eval("AgentBridge.Snapshot().enemies[1].windup") is None


@pytest.mark.parametrize("weapon", ["HarpyBuildRage", "UnrelatedWeapon"])
def test_alecto_rage_pose_clears_on_non_auxiliary_fire(lua, weapon):
    lua.eval("""
      function(weapon)
        local enemy = ActiveEnemies[7]
        enemy.ObjectId = 7
        animationChains.AlectoRageBuild_Start = "AlectoRageBuild_Loop"
        animationLoops.AlectoRageBuild_Loop = true
        SetAnimation({ Id = 7, Name = "AlectoRageBuild_Start" })
        animationNames[7] = "AlectoRageBuild_Loop"
        assert(AgentBridge.Snapshot().enemies[1].windup)
        FireEvent(enemy, weapon, 1)
      end
    """)(weapon)
    assert lua.eval("AgentBridge.Snapshot().enemies[1].windup") is None


@pytest.mark.parametrize("native_loop", [None, True])
def test_alecto_rage_uses_shipped_pair_when_native_chain_disagrees(lua, native_loop):
    lua.eval("""
      function(nativeLoop)
        nativeReads = 0
        GetBaseDataValue = function(args)
          nativeReads = nativeReads + 1
          if args.Property == "ChainTo" then return string.char(0x9f, 0x21) end
          return nativeLoop
        end
        local enemy = ActiveEnemies[7]
        enemy.ObjectId, enemy.Name = 7, "Harpy2"
        _worldTime = 12
        SetAnimation({ DestinationId = 7, Name = "AlectoRageBuild_Start" })
        _worldTime = 12.03
        FireEvent(enemy, "HarpyBuildRageBlast", 1, "HarpyBeamAlecto")
      end
    """)(native_loop)
    # Like live070b, the first sample after the draw already includes the blast.
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert obs.enemies[1].windup is not None
    assert dict(obs.enemies[1].windup) == {
        "kind": "pose", "name": "AlectoRageBuild_Start", "ago": 0.03,
    }
    lua.execute('_worldTime = 12.4; animationNames[7] = "AlectoRageBuild_Loop"')
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert obs.enemies[1].windup is not None
    assert obs.enemies[1].windup.ago == 0.4
    assert obs.windupDiagnostics is None
    assert info.windupDiagnostics.loopFallback == 1
    assert info.windupDiagnostics.loopObserved == 1
    assert info.windupDiagnostics.loopReadFailed is None
    assert lua.globals().nativeReads == 0

    lua.execute("""
      SetAnimation({ Id = 7, Name = "AlectoRageBuild_End" })
      FireEvent(ActiveEnemies[7], "HarpyBuildRageBlast", 2, "HarpyBeamAlecto")
    """)
    assert lua.eval("AgentBridge.Snapshot().enemies[1].windup") is None


@pytest.mark.parametrize("weapon, start, release, recovery, idle", [
    ("EnemyStrike", "ChargePose", "ChargeFire", "ChargeRecover", "Passive"),
    ("HydraLavaSpit", "EnemyHydraRangedPreAttack", "EnemyHydraRangedFire",
     "EnemyHydraRangedPostAttack", "EnemyHydraIdle"),
    ("ShadeSpearThrust", "ShadeSpear_PreAttack", "ShadeSpear_Fire2",
     "ShadeSpearAttacks_ReturnToIdle", "ShadeSpear_Idle"),
])
def test_ordinary_attack_chain_clears_on_own_fire_and_release(lua, weapon, start, release, recovery, idle):
    lua.eval("""
      function(weapon, start, release, recovery, idle)
        local enemy = ActiveEnemies[7]
        enemy.ObjectId = 7
        animationChains[start], animationChains[release], animationChains[recovery] = release, recovery, idle
        local function windup() return AgentBridge.Snapshot().enemies[1].windup end
        SetAnimation({ Id = 7, Name = start })
        assert(windup().name == start)
        FireEvent(enemy, weapon, 1)
        assert(windup() == nil)
        SetAnimation({ Id = 7, Name = start })
        SetAnimation({ Id = 7, Name = release })
        assert(windup() == nil)
        SetAnimation({ Id = 7, Name = recovery })
        assert(windup() == nil)
        SetAnimation({ Id = 7, Name = idle })
        assert(windup() == nil)
      end
    """)(weapon, start, release, recovery, idle)


@pytest.mark.parametrize("successor, loops", [("ShadeSpear_Fire2", True), ("RageTransient", False)])
def test_scripted_attack_only_extends_into_non_release_loops(lua, successor, loops):
    lua.eval("""
      function(successor, loops)
        local enemy = ActiveEnemies[7]
        enemy.ObjectId = 7
        animationChains.ScriptedCharge = successor
        animationLoops[successor] = loops
        SetAnimation({ Id = 7, Name = "ScriptedCharge" })
        FireEvent(enemy, "ScriptedBlast", 1)
        assert(AgentBridge.Snapshot().enemies[1].windup == nil)
      end
    """)(successor, loops)


@pytest.mark.parametrize("read", ["chain", "loop"])
@pytest.mark.parametrize("failure", ["error", "non-string"])
def test_windup_native_chain_read_failure_preserves_hook_cue(lua, read, failure):
    """A scripted wind-up without a shipped pair still reads ChainTo and Loop
    natively; a failed read is counted and the drawn cue is kept (Antigravity
    review of 076: this coverage moved off AlectoRageBuild_Start)."""
    lua.eval("""
      function(read, failure)
        local function fail()
          if failure == "error" then error("native read failed") end
          return 123
        end
        local baseData = GetBaseDataValue
        GetBaseDataValue = function(args)
          if (read == "chain" and args.Property == "ChainTo")
            or (read == "loop" and args.Property == "Loop") then return fail() end
          return baseData(args)
        end
        ActiveEnemies[7].ObjectId = 7
        animationChains.ScriptedCharge = "ScriptedChargeLoop"
        animationLoops.ScriptedChargeLoop = true
        SetAnimation({ Id = 7, Name = "ScriptedCharge" })
      end
    """)(read, failure)
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert obs.enemies[1].windup.name == "ScriptedCharge"
    assert obs.windupDiagnostics is None
    assert info.windupDiagnostics[f"{read}ReadFailed"] == 1


@pytest.mark.parametrize("failure", ["error", "non-string"])
def test_alecto_windup_unreadable_graphic_preserves_hook_cue(lua, failure):
    lua.eval("""
      function(failure)
        GetAnimationName = function()
          if failure == "error" then error("native read failed") end
          return 123
        end
        ActiveEnemies[7].ObjectId = 7
        SetAnimation({ Id = 7, Name = "AlectoRageBuild_Start" })
      end
    """)(failure)
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert obs.enemies[1].windup.name == "AlectoRageBuild_Start"
    assert obs.windupDiagnostics is None
    assert info.windupDiagnostics.graphicReadFailed == 1
    lua.execute("""
      _worldTime = 0.05
      FireEvent(ActiveEnemies[7], "HarpyBuildRageBlast", 1, "HarpyBeamAlecto")
      SetAnimation({ Id = 7, Name = "AlectoRageBuild_Loop" })
    """)
    assert lua.eval("AgentBridge.Snapshot().enemies[1].windup.ago") == 0.05
    lua.execute('SetAnimation({ Id = 7, Name = "AlectoRageBuild_End" })')
    assert lua.eval("AgentBridge.Snapshot().enemies[1].windup") is None


@pytest.mark.parametrize("weapon", [f"Theseus{god}UpgradePassive" for god in (
    "Aphrodite", "Ares", "Artemis", "Athena", "Demeter", "Dionysus", "Poseidon", "Zeus")] + ["HarpyCollisionWeapon", "BaseCollisionWeapon"])
def test_shots_without_a_move_do_not_end_the_wind_up(lua, weapon):
    """Athena strikes the arena 17 times, 0.06 s apart, while he winds up his spin (handoff 269)."""
    lua.execute("_worldTime = 10")
    run_one_tick(lua)  # enemy 7 is listed: a visible attacker
    lua.execute("""
      SetAnimation({ DestinationId = 7, Name = "ChargePose" })
      CreateAnimation({ DestinationId = 7, Name = "TheseusSpinPreview" })
    """)
    for strike in range(1, 4):
        lua.execute(f"_worldTime = {10 + 0.06 * strike}")
        fire(lua, 7, "Bolt", weapon=weapon)
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert dict(obs.enemies[1].windup) == {"kind": "fx", "name": "TheseusSpinPreview", "ago": 0.18}
    assert obs.enemies[1].firedAgo is None
    assert len(info.shots) == 3  # still in the log
    fire(lua, 7, weapon="TheseusSpearSpinAthena")
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.enemies[1].windup is None and obs.enemies[1].firedAgo == 0


def test_windup_tracks_draw_and_clears_on_stop_cancel_fire_death_and_load(lua):
    lua.execute("""
      _worldTime = 10
      SetAnimation({ DestinationId = 7, Name = "EnemyHydraIdle" })
      SetAnimation({ DestinationId = 7, Name = "Passive" })
      SetAnimation({ DestinationId = 9, Name = "Unlisted" })
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.enemies[1].windup is None
    lua.execute('SetAnimation({ DestinationId = 7, Name = "ChargePose" }); _worldTime = 10.126')
    lua.execute('SetAnimation({ DestinationId = 7, Name = "ChargePose" })')
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert dict(obs.enemies[1].windup) == {"kind": "pose", "name": "ChargePose", "ago": 0.13}

    lua.execute("""
      CreateAnimation({ DestinationId = 7, Name = "TheseusSpinPreview" })
      CreateAnimation({ DestinationId = 7, Name = "LobWarningDecal" })
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.enemies[1].windup.kind == "warning"
    lua.execute('StopAnimation({ DestinationIds = { 7 }, Names = { "LobWarningDecal" } })')
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.enemies[1].windup.kind == "fx"
    lua.execute("_worldTime = 10.8")
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.enemies[1].windup.kind == "pose"
    lua.execute('SetAnimation({ DestinationId = 7, Name = "CancelPose" })')
    assert lua.eval("AgentBridge.Snapshot().enemies[1].windup") is None

    lua.execute('SetAnimation({ DestinationId = 7, Name = "ChargePose" })')
    fire(lua, 7)
    assert lua.eval("AgentBridge.Snapshot().enemies[1].windup") is None
    lua.execute('SetAnimation({ DestinationId = 7, Name = "ChariotAttackCharge" })')
    assert lua.eval("AgentBridge.Snapshot().enemies[1].windup.name") == "ChariotAttackCharge"
    lua.execute("KillEnemy(ActiveEnemies[7])")
    assert lua.eval("AgentBridge.Snapshot().enemies[1].windup") is None
    lua.execute('SetAnimation({ DestinationId = 7, Name = "ChargePose" })')
    run_one_tick(lua)
    assert lua.eval("AgentBridge.Snapshot().enemies[1].windup") is None


def purple_head(lua):
    lua.execute("""
      _worldTime = 10
      ActiveEnemies[7].Name = "HydraHeadWavemaker"
      ActiveEnemies[7].ObjectId = 7
      function draw(name) SetAnimation({ DestinationId = 7, Name = name }) end
      function cue() return AgentBridge.Snapshot().enemies[1].windup end
    """)


@pytest.mark.parametrize("ending", [
    'draw("EnemyHydraPurpleRoarFire")', 'draw("EnemyHydraPurpleIdle")', 'draw("EnemyHydraPurpleOnHit_1")',
    'StopAnimation({ DestinationId = 7, Name = "EnemyHydraPurpleRoarPreAttack" })',
    'FireEvent(ActiveEnemies[7], "HydraRoar", 1)', "KillEnemy(ActiveEnemies[7])",
])
def test_a_recoloured_wind_up_is_reported_under_its_base_name(lua, ending):
    purple_head(lua)
    lua.execute('draw("EnemyHydraPurpleRoarPreAttack"); _worldTime = 10.5')
    assert dict(lua.eval("cue()")) == {"kind": "pose", "name": "EnemyHydraRoarPreAttack", "ago": 0.5}
    lua.execute(ending)
    assert lua.eval("cue()") is None


@pytest.mark.parametrize("graphic", [
    "EnemyHydraPurpleBite_Charge", "EnemyHydraPurpleSlamCharge", "EnemyHydraPurpleTaunt",
    "EnemyHydraPurpleRoarFire", "EnemyHydraPurpleIdle",
    "Passive", "PurpleIdle2",  # an idle graphic is no cue, whatever it stands in for
])
def test_other_recoloured_graphics_stay_unreported(lua, graphic):
    purple_head(lua)
    lua.eval("draw")(graphic)
    assert lua.eval("cue()") is None


def test_a_recoloured_pose_counts_only_on_the_unit_that_swaps_it(lua):
    purple_head(lua)
    lua.execute('ActiveEnemies[7].Name = "Chariot"; draw("EnemyHydraPurpleRoarPreAttack")')
    assert lua.eval("cue()") is None


def test_the_swap_changes_no_game_data_and_no_drawn_name(lua):
    purple_head(lua)
    lua.execute('draw("EnemyHydraPurpleRoarPreAttack")')
    assert lua.eval("animationNames[7]") == "EnemyHydraPurpleRoarPreAttack"
    assert lua.eval("EnemyData.HydraHeadWavemaker.SwapAnimations.EnemyHydraRoarPreAttack") == (
        "EnemyHydraPurpleRoarPreAttack")
    assert lua.eval("WeaponData.HydraRoar.AIData.PreAttackAnimation") == "EnemyHydraRoarPreAttack"


def test_draw_hook_forwards_nil_arguments_returns_and_error_object(lua):
    lua.execute("""
      local args = { DestinationId = 7, Name = "ChargePose" }
      local returns = table.pack(SetAnimation(args, nil, 42, nil))
      assert(returns.n == 4 and returns[1] == args and returns[2] == nil and returns[3] == 42
        and returns[4] == nil)
      local expected = {}
      local ok, err = pcall(SetAnimation, { DestinationId = 7, Name = "IdlePose", Error = expected })
      assert(not ok and err == expected)
    """)
    assert lua.eval("AgentBridge.Snapshot().enemies[1].windup.name") == "ChargePose"


def test_invisibility_hides_enemy_and_live_stored_ammo_pips(lua):
    lua.execute("""
      ActiveEnemies[7].StoredAmmo = { {}, {}, {} }
      EnemyHealthDisplayAnchors = { [7] = 60, ["7storedAmmo"] = { { Id = 61 }, { Id = 62 } } }
      liveIds[60] = true; liveIds[61] = true
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.enemies[1].storedAmmo == 1
    lua.execute("ActiveEnemies[7].IsInvisible = true")
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert len(obs.enemies) == 0 and info.enemyHealth[1].id == 7 and info.invisibleEnemies[1].id == 7
    lua.execute("ActiveEnemies[7].IsInvisible = false; Destroy({ Id = 61 })")
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.enemies[1].storedAmmo is None


def test_hades_out_of_hiding_is_listed_from_half_his_fade_on_in_the_pose_he_has(lua):
    lua.execute("""
      _worldTime = 5
      ActiveEnemies[7].Name = "Hades"; ActiveEnemies[7].ObjectId = 7
      ActiveEnemies[7].IsInvisible = true
      SetAnimation({ DestinationId = 7, Name = "ChargePose" })
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert len(obs.enemies) == 0
    lua.execute("ActiveEnemies[7].IsInvisible = false; _worldTime = _worldTime + 0.1")
    obs, info = lua.eval("AgentBridge.Snapshot()")
    # Hardly drawn yet: only the log knows of him.
    assert len(obs.enemies) == 0 and info.invisibleEnemies[1].id == 7
    lua.execute("_worldTime = _worldTime + 0.06")
    pose = lua.eval("AgentBridge.Snapshot()")[0].enemies[1].windup
    assert (pose.name, pose.ago) == ("ChargePose", pytest.approx(0.16))
    lua.execute("_worldTime = _worldTime + 0.2")
    assert lua.eval("AgentBridge.Snapshot()")[0].enemies[1].windup.ago == pytest.approx(0.36)
    # The strike itself is no wind-up, and a pose read later is not from hiding.
    lua.execute("animationNames[7] = 'Strike'")
    assert lua.eval("AgentBridge.Snapshot()")[0].enemies[1].windup is None
    lua.execute("_worldTime = _worldTime + 1; animationNames[7] = 'ChargePose'")
    assert lua.eval("AgentBridge.Snapshot()")[0].enemies[1].windup is None


def test_a_wind_up_hades_begins_after_his_return_has_its_own_start(lua):
    lua.execute("""
      _worldTime = 5
      ActiveEnemies[7].Name = "Hades"; ActiveEnemies[7].ObjectId = 7
      ActiveEnemies[7].IsInvisible = true
    """)
    lua.eval("AgentBridge.Snapshot()")
    lua.execute("ActiveEnemies[7].IsInvisible = false; _worldTime = _worldTime + 0.2")
    assert lua.eval("AgentBridge.Snapshot()")[0].enemies[1].windup is None
    lua.execute("animationNames[7] = 'ChargePose'; _worldTime = _worldTime + 0.1")
    # Still within 0.4 s of hiding, but he was drawn without a pose before.
    assert lua.eval("AgentBridge.Snapshot()")[0].enemies[1].windup is None


def test_only_hades_is_noted_as_hidden(lua):
    lua.execute("_worldTime = 5; ActiveEnemies[7].IsInvisible = true")
    lua.eval("AgentBridge.Snapshot()")
    assert lua.eval("next(AgentBridge.UncoveredPoses)") is None


def test_an_ordinary_enemy_out_of_hiding_gets_no_pose(lua):
    lua.execute("""
      _worldTime = 5
      ActiveEnemies[7].ObjectId = 7; ActiveEnemies[7].IsInvisible = true
      SetAnimation({ DestinationId = 7, Name = "ChargePose" })
    """)
    lua.eval("AgentBridge.Snapshot()")
    lua.execute("ActiveEnemies[7].IsInvisible = false; _worldTime = _worldTime + 0.05")
    assert lua.eval("AgentBridge.Snapshot()")[0].enemies[1].windup is None


def test_trial_door_reads_drawn_gods_from_encounter(lua):
    lua.execute("""
      locs[20] = { X = 2, Y = 5 }; locs[21] = { X = 8, Y = 5 }
      local room = { ChosenRewardType = "Devotion", LootAName = "Wrong",
        Encounter = { LootAName = "ZeusUpgrade", LootBName = "PoseidonUpgrade" } }
      OfferedExitDoors = { [20] = { Room = room, ReadyToUse = true }, [21] = { Room = room } }
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    doors = rows_by_id(obs.doors)
    assert list(doors[20]["gods"].values()) == ["ZeusUpgrade", "PoseidonUpgrade"]
    assert "gods" not in doors[21]


def test_door_mark_is_the_drawn_preview_icon(lua):
    lua.execute("""
      for i = 20, 25 do locs[i] = { X = i, Y = 5 } end
      for i = 70, 75 do liveIds[i] = true end
      local function door(t, ready, icons)
        t.ChosenRewardType = "Boon"
        return { Room = t, ReadyToUse = ready, AdditionalIcons = icons }
      end
      local mini = "RoomElitePreview2"
      OfferedExitDoors = {
        [20] = door({ RewardPreviewIcon = mini }, true, { 69, 70 }),
        [21] = door({ RewardPreviewIcon = mini }, nil, { 71 }),
        [22] = door({}, true, { 72 }),
        [23] = door({ Encounter = { RewardPreviewIcon = "RoomElitePreview3" },
          RewardPreviewIcon = mini }, true, { 73 }),
        [24] = door({ RewardOverrides = { RewardPreviewIcon = "RoomElitePreview" },
          Encounter = { RewardPreviewIcon = "RoomElitePreview3" } }, true, { 74 }),
        [25] = door({ RewardPreviewIcon = "RoomElitePreview4", HideRewardPreview = true }, true, nil) }
    """)

    def marks():
        doors = rows_by_id(lua.eval("AgentBridge.Snapshot()")[0].doors)
        return {i: row["mark"] for i, row in doors.items() if "mark" in row}

    # 21 is not lit, 22 has no mark and 25 hides its whole preview.
    assert marks() == {20: "RoomElitePreview2", 23: "RoomElitePreview3", 24: "RoomElitePreview"}

    # Leaving the room destroys the icon; a reroll also clears the list, then draws a new one.
    lua.execute("liveIds[70] = nil; OfferedExitDoors[23].AdditionalIcons = nil")
    assert marks() == {24: "RoomElitePreview"}
    lua.execute("OfferedExitDoors[23].Room = { ChosenRewardType = 'Boon' }; OfferedExitDoors[23].AdditionalIcons = {}")
    assert marks() == {24: "RoomElitePreview"}

    lua.execute('HasHeroTraitValue = function(name) return name == "HiddenRoomReward" end')
    assert marks() == {}


def test_status_and_fountains_follow_presentation(lua):
    lua.execute("""
      CurrentRun.Hero.OnLava = true
      ScreenAnchors = { UsePrompts = { [20] = 25 } }
      locs[20] = { X = 2, Y = 5 }; locs[21] = { X = 8, Y = 5 }
      liveIds[25] = true
      MapState.ActiveObstacles = { [20] = { Name = "HealthFountainStyx" },
                                   [21] = { Name = "PoisonCureFountainStyx" } }
      ActiveEnemies[7].ObjectId = 7
    """)
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert obs.hero.lava is False and info.hero.onLava is True and obs.hero.onLava is None
    items = rows_by_id(obs.interactables)
    assert items[20] == {"id": 20, "name": "HealthFountainStyx", "kind": "fountain",
                         "x": 2, "y": 5, "ready": True, "usePrompt": True}
    assert items[21]["ready"] and not items[21]["usePrompt"]

    lua.execute("""
      ScreenAnchors.LavaVignette = 70; ScreenAnchors.PoisonVignette = 71
      CurrentRun.Hero.OnLava = nil
      CreateAnimation({ Name = "UnitFrozenFx", DestinationId = 1 })
      CreateTargetMarker(ActiveEnemies[7], 7, { AIChargeTargetMarker = "ShadeBowTargetMarker" })
      CreateTargetMarker(ActiveEnemies[7], 1, { AIChargeTargetMarker = "ShadeBowTargetMarker" })
      SetAnimation({ Name = "HealthFountainEmptyStyx", DestinationId = 20 })
      SetAnimation({ Name = "PoisonCureFountainEmpty", DestinationId = 21 })
      Destroy({ Id = 25 })
    """)
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert obs.hero.lava and not info.hero.onLava and obs.hero.poisoned and obs.hero.petrified
    assert obs.hero.targeted is False  # Non-hero marker and skipped duplicate.
    items = rows_by_id(obs.interactables)
    assert not items[20]["ready"] and not items[20]["usePrompt"] and not items[21]["ready"]

    lua.execute("""
      FinishTargetMarker(ActiveEnemies[7])
      CreateTargetMarker(ActiveEnemies[7], 1, { AIChargeTargetMarker = "ShadeBowTargetMarker" })
      SetAnimation({ Name = "PoisonCureFountainFull", DestinationId = 21 })
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.hero.targeted and rows_by_id(obs.interactables)[21]["ready"]
    lua.execute("""
      FinishTargetMarker(ActiveEnemies[7])
      StopAnimation({ Name = "UnitFrozenFx", DestinationId = 1 })
      ScreenAnchors.LavaVignette = nil; ScreenAnchors.PoisonVignette = nil
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert not any([obs.hero.lava, obs.hero.poisoned, obs.hero.targeted, obs.hero.petrified])


def test_boon_details_come_from_drawn_cards_and_reroll_label(lua):
    lua.execute("""
      ActiveScreens.BoonMenu = true
      locs[40] = { X = 800, Y = 300 }; locs[41] = { X = 800, Y = 400 }
      liveIds[42] = true; liveIds[43] = true; liveIds[44] = true; locs[45] = { X = 960, Y = 950 }
      local comps = {
        PurchaseButton1 = { Id = 40, Type = "Trait", Data = { Name = "DuoBoon", Rarity = "Legendary",
          TraitToReplace = "ExistingBoon", OldRarity = "Rare" } },
        PurchaseButton1Frame = { Id = 42 }, PurchaseButton1ExchangeIcon = { Id = 43 },
        PurchaseButton1ExchangeIconFrame = { Id = 44 },
        PurchaseButton2 = { Id = 41, Type = "TransformingTrait", Data = { Name = "Curse", Rarity = "Common" } },
        RerollPanel = { Id = 45, Cost = 2 },
      }
      ScreenAnchors = { ChoiceScreen = { SubjectName = "TrialUpgrade", Components = comps } }
      SetAnimation({ DestinationId = 42, Name = "Frame_Boon_Menu_Duo" })
      CreateTextBox({ Id = 41, Text = "ChaosCombo_Curse_Blessing", LuaValue = { Blessing = "Blessing" } })
      CreateTextBox({ Id = 45, Text = "RerollPanelMetaUpgrade_ShortTotal",
        Color = Color.CostUnaffordable, LuaValue = { Amount = 2 } })
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.boonMenu.options[1].duo is True
    assert dict(obs.boonMenu.options[1].replaces) == {"name": "ExistingBoon", "rarity": "Rare"}
    assert obs.boonMenu.options[2].name == "Curse" and obs.boonMenu.options[2].blessing == "Blessing"
    assert dict(obs.boonMenu.reroll) == {"cost": 2, "usable": False, "x": 960, "y": 950}
    lua.execute("""
      SetAnimation({ DestinationId = 42, Name = "Frame_Boon_Menu_Legendary" })
      Destroy({ Ids = { 43, 45 } })
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.boonMenu.options[1].duo is False and obs.boonMenu.options[1].replaces is None
    assert obs.boonMenu.reroll is None


def test_mirror_keys_and_unlock_follow_live_text_boxes(lua):
    lua.execute(MIRROR_STUBS)
    lua.execute("""
      ActiveScreens.MetaUpgrade = {}
      local comps = ScreenAnchors.LevelUpScreen.Components
      comps.SubTitleKeys = { Id = 91 }; liveIds[91] = true
      comps.UnlockNextPanelButton = { Id = 92, Cost = 5 }; locs[92] = { X = 920, Y = 610 }
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.mirror["keys"] is None and len(obs.mirror.unlockButtons) == 0
    lua.execute("""
      CreateTextBox({ Id = 91, Text = "MetaUpgradeMenu_Subtitle_Key", LuaValue = { CurrentKeys = 8 } })
      CreateTextBox({ Id = 92, Text = "MetaUpgrade_Locked_Keys", Color = Color.White, LuaValue = { Amount = 5 } })
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.mirror["keys"] == 8  # Inventory in the fixture was 15.
    assert dict(obs.mirror.unlockButtons[1]) == {"x": 920, "y": 610, "cost": 5, "affordable": True}
    lua.execute("""
      Destroy({ Ids = { 91, 92 } })  -- The game leaves both component entries on the last unlock.
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.mirror["keys"] is None and len(obs.mirror.unlockButtons) == 0


@pytest.mark.parametrize("delivery", ["same coroutine", "other coroutine", "deferred"])
def test_hero_fire_and_hit_ledger_keeps_overlapping_wave_parents(lua, delivery):
    lua.globals().fireDelivery = delivery
    lua.execute("""
      local hero = CurrentRun.Hero
      local enemy = ActiveEnemies[7]; enemy.ObjectId = 7
      -- Powers first for swing 1, then the bridge subscriber with a fresh event table.
      _worldTime = 10
      CheckPlayerOnFirePowers({ OwnerTable = hero, name = "SwordWeapon", Volley = 10 })
      FireEvent(hero, "SwordWeapon", 10)
      -- The opposite order for swing 2, reusing its event table.
      _worldTime = 10.2
      CheckPlayerOnFirePowers(FireEvent(hero, "SwordWeapon", 11))
      for i = #queuedFires, 1, -1 do
        local queued = queuedFires[i]
        FireEvent(hero, queued.weapon, queued.volley)
      end
      DamageEnemy(enemy, { AttackerId = 1, SourceWeapon = "SwordThrustWave",
        SourceProjectile = "SwordThrustWaveProjectile", ProjectileVolley = 1, DamageAmount = 5 })
      DamageEnemy(enemy, { AttackerId = 1, SourceWeapon = "SwordWeapon", DamageAmount = 3 })
      DamageEnemy(enemy, { AttackerId = 20, SourceWeapon = "SwordWeapon", DamageAmount = 4 })
    """)
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert obs.heroFires is None and obs.heroHits is None
    assert len(info.heroFires) == 4 and len(info.heroHits) == 2 and len(info.shots) == 0
    swings = [fire for fire in info.heroFires.values() if fire.weapon == "SwordWeapon"]
    waves = [fire for fire in info.heroFires.values() if fire.weapon == "SwordThrustWave"]
    deferred = delivery == "deferred"
    assert [wave.parent for wave in waves] == [swing.id for swing in (swings[::-1] if deferred else swings)]
    first_wave = waves[1] if deferred else waves[0]
    assert dict(info.heroHits[1]) == {"t": 10.2, "weapon": "SwordThrustWave", "victim": 7,
                                     "projectile": "SwordThrustWaveProjectile", "amount": 5, "fire": first_wave.id}
    assert info.heroHits[2].fire is None
    lua.execute("_worldTime = 12.21")
    _, info = lua.eval("AgentBridge.Snapshot()")
    assert len(info.heroFires) == len(info.heroHits) == 0


def test_hero_damage_heal_and_revive_ledger_samples_before_rounding_or_healing(lua):
    lua.execute("""
      _worldTime = 15
      local hero = CurrentRun.Hero
      hero.Health = 0
      DamageHero(hero, { AttackerName = "SpikeTrap", SourceWeapon = "SpikeTrapWeapon",
        EffectName = "HazardEffect", DamageAmount = 39.2 })
      table.remove(hero.LastStands)
      PlayerLastStandHeal(hero)
      _worldTime = 15.05
      Heal(hero, { HealAmount = 50, SourceName = "HealthFountain" })
      Heal(hero, { HealAmount = 50, SourceName = "HealthFountain", ActualHealAmount = 1 })
    """)
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert obs.heroDamage is None and obs.heroHeals is None and obs.revives is None
    assert dict(info.heroDamage[1]) == {"t": 15, "attacker": "SpikeTrap", "weapon": "SpikeTrapWeapon",
                                        "effect": "HazardEffect", "amount": 39.2, "hpLost": 39.2, "hpAfter": 0,
                                        "neutral": True, "pipsAfter": 2}
    assert [dict(x) for x in info.heroHeals.values()] == [
        {"t": 15, "source": "LastStandHealTrait", "amount": 15},
        {"t": 15.05, "source": "HealthFountain", "amount": 35}]
    assert dict(info.revives[1]) == {"t": 15, "pipsAfter": 1}
    run_one_tick(lua)
    _, info = lua.eval("AgentBridge.Snapshot()")
    assert len(info.heroDamage) == len(info.heroHeals) == len(info.revives) == 0


def test_run_characters_are_exported_in_a_run_and_not_in_the_house(lua):
    follow_hero(lua, [(2000, 2000), (8000, 8000)], 0, hero=(5000, 4950))
    lua.execute("""
    locs[71] = { X = 5000, Y = 4950 }
    ActiveEnemies[71] = { Name = "NPC_Sisyphus_01", Groups = { "NPCs" } }
    locs[73] = { X = 5300, Y = 4950 }
    ActiveEnemies[73] = { Name = "Theseus2", Groups = { "NPCs", "EnemyTeam", "RequiredKillEnemies" },
                          IsBoss = true, UseBossHealthBar = true, Health = 9000, MaxHealth = 9000 }
    ActiveEnemies[72] = { Name = "Ghost", Groups = { "Neutral" } }
    if Contains == nil then
      function Contains(t, wanted) for _, v in ipairs(t) do if v == wanted then return true end end return false end
    end
    if GetGenusName == nil then function GetGenusName(unit) return unit.Name end end
    if IsAlive == nil then function IsAlive(a) return true end end
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.inRun
    assert obs.npcs is not None and len(obs.npcs) == 1
    row = obs.npcs[1]
    assert (row.name, row.x, row.y, row.usePrompt) == (None, 5000, 4950, False)  # no internal name
    # Nowhere else in the observation either (review: enemies and breakables).
    text = str([[e.name for e in rows.values()] for rows in (obs.enemies, obs.breakables) if rows is not None])
    assert "Sisyphus" not in text
    # An Elysium boss in the NPCs group stays an enemy (review 028).
    assert any(e.name == "Theseus2" for e in obs.enemies.values())
    assert all(r.id != 73 for r in obs.npcs.values())


def test_run_character_exports_use_the_wide_picture_or_a_drawn_prompt(lua):
    follow_hero(lua, CLAMPS["rectangle"], 0, zoom=0.85)
    lua.execute("""
    locs[71] = { X = -917, Y = 0 }
    ActiveEnemies[71] = { Name = "NPC_Sisyphus_01", Groups = { "NPCs" } }
    function Contains(t, wanted) for _, v in ipairs(t) do if v == wanted then return true end end return false end
    function GetGenusName(unit) return unit.Name end
    function IsAlive(a) return true end
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.npcs[1].x == -917 and obs.npcs[1].usePrompt is False
    lua.execute("PanCamera({ Id = 1, Duration = 2 })")
    assert lua.eval("AgentBridge.Snapshot()")[0].npcs is None
    lua.execute("ScreenAnchors = { UsePrompts = { [71] = 101 } }")
    assert lua.eval("AgentBridge.Snapshot()")[0].npcs[1].usePrompt is True


def test_a_run_characters_gift_line_is_exported_only_while_drawn(house_lua):
    # Patroclus takes Nectar during a run; the label is the prompt's own (264).
    house_lua.execute("""
      function GetMapName() return "C_Story01" end
      function IdExists(a) return locs[a.Id] ~= nil end
      topScreen = "InGameUI"
      locs[101] = { X = 960, Y = 1050 }
      ActiveEnemies[91].DrawnUseData.GiftAvailable = GiftIconData.GiftPoints.GiftText
      ActiveEnemies[91].DrawnUseData.GiftResourceAmount = 1
      ActiveEnemies[91].GiftText = nil
      GetUseData(ActiveEnemies[91])
    """)
    follow_hero(house_lua, CLAMPS["rectangle"], 0)
    obs, _ = house_lua.eval("AgentBridge.Snapshot()")
    assert obs.house is None and obs.npcs[1].giftPrompt is None and obs.npcs[1].name is None
    house_lua.execute("""
      ScreenAnchors.UsePrompts[91] = 101
      function drawRunPrompt(data)
        CreateTextBox({ Id = 101, Text = "NPCInteractText", LuaKey = "TempTextData", LuaValue = data })
      end
      drawRunPrompt(ActiveEnemies[91].DrawnUseData)
    """)
    obs, _ = house_lua.eval("AgentBridge.Snapshot()")
    assert dict(obs.npcs[1].giftPrompt) == {"resource": "GiftPoints", "amount": 1}
    house_lua.execute("""
      ActiveEnemies[91].DrawnUseData.GiftAvailable = "Blank"
      ActiveEnemies[91].DrawnUseData.GiftResourceAmount = nil
      drawRunPrompt(ActiveEnemies[91].DrawnUseData)
    """)
    obs, _ = house_lua.eval("AgentBridge.Snapshot()")
    assert obs.npcs[1].giftPrompt is None  # given: the line is gone


def test_run_boon_gift_prompt_and_banner_require_live_drawn_text(lua):
    lua.execute("""
      topScreen = "InGameUI"
      locs[80] = { X = 40, Y = 10 }
      locs[81] = { X = 41, Y = 10 }
      liveIds[82], liveIds[83], liveIds[84] = true, true, true
      local loot = { Name = "ZeusUpgrade", GodLoot = true, CanReceiveGift = true }
      LootObjects = { [80] = loot }
      CurrentRun.GiftRecord = { ZeusUpgrade = true }
      GameState = { Gift = { ZeusUpgrade = { Value = 5 } }, Resources = { GiftPoints = 27 } }
      function CanReceiveGift() error("hidden eligibility") end
      function GetNextGiftResource() error("hidden resource") end
      GiftIconData = { GiftPoints = { GiftText = "GiftUseText" },
                       SuperGiftPoints = { GiftText = "SuperGiftUseText" } }
      ScreenAnchors = { UsePrompts = { [80] = 82 }, ResourceShowing = { GiftPoints = true },
                        ResourceAnchorIds = { GiftPoints = 84 } }
      function drawGift(label, amount, template)
        CreateTextBox({ Id = 82, Text = template or "NPCInteractText", LuaKey = "TempTextData",
                        LuaValue = { GiftAvailable = label, GiftResourceAmount = amount,
                                     GiftRecord = "hidden", GiftLevel = 5, CanReceiveGift = true } })
      end
      function boon()
        for _, row in ipairs(AgentBridge.Snapshot().pickups) do
          if row.id == 80 then return row end
        end
      end
    """)
    assert lua.eval("boon().giftPrompt") is None and lua.eval("boon().giftTarget") is None
    for template in ("unrecognised_template", "InGameUI_Use"):  # plain "Use" draws no gift line
        lua.globals().drawGift("GiftUseText", 1, template)
        assert lua.eval("boon().giftPrompt") is None
    lua.execute('drawGift("GiftUseText", 1); ScreenAnchors.UsePrompts[81] = 83')
    assert lua.eval("boon().giftPrompt") is None  # two prompts: whose key would it be?
    lua.execute('ScreenAnchors.UsePrompts[81] = nil')
    assert lua.eval("boon().giftPrompt.amount") == 1
    for name, offered in (("HermesUpgrade", 1), ("WeaponUpgrade", None)):
        lua.execute(f'LootObjects[80].Name, LootObjects[80].GodLoot = "{name}", false')
        assert lua.eval("boon().giftPrompt and boon().giftPrompt.amount") == offered
    lua.execute('LootObjects[80].Name, LootObjects[80].GodLoot = "ZeusUpgrade", true')
    for label, amount, resource in [("GiftUseText", 1, "GiftPoints"), ("GiftUseText", 2, "GiftPoints"),
                                    ("SuperGiftUseText", 1, "SuperGiftPoints")]:
        lua.globals().drawGift(label, amount)
        boon = dict(lua.eval("boon()"))
        assert dict(boon["giftPrompt"]) == {"resource": resource, "amount": amount}
        assert boon["giftTarget"] is True
        assert set(boon) == {"id", "x", "y", "name", "kind", "blocking", "giftPrompt", "giftTarget"}
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.runNectar == 27 and obs.GiftRecord is None and obs.Gift is None
    lua.execute('ScreenAnchors.ResourceShowing.GiftPoints = false; DestroyTextBox({ Id = 82 })')
    assert lua.eval("boon().giftPrompt") is None
    assert lua.eval("AgentBridge.Snapshot().runNectar") is None
    lua.execute('drawGift("GiftUseText", 1); ScreenAnchors.UsePrompts = { [81] = 82 }')
    assert lua.eval("boon().giftPrompt") is None
    lua.execute('CreateTextBox({ Id = 83, Text = "NewTraitUnlocked_Title" })')
    assert lua.eval("AgentBridge.Snapshot().runGiftBanner") is True
    lua.execute('Destroy({ Id = 83 })')
    assert lua.eval("AgentBridge.Snapshot().runGiftBanner") is None


def test_the_damage_ledger_keeps_the_games_front_and_rear_flags(lua):
    lua.execute("""
      DamageHero(CurrentRun.Hero, { AttackerName = "SpikeTrap", DamageAmount = 5, HitArmor = true })
      DamageHero(CurrentRun.Hero, { AttackerName = "SpikeTrap", DamageAmount = 5, HitVulnerability = true })
      DamageHero(CurrentRun.Hero, { AttackerName = "SpikeTrap", DamageAmount = 5 })
    """)
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert obs.heroDamage is None
    assert [(r.front, r.back) for r in info.heroDamage.values()] == [(True, None), (None, True), (None, None)]


def test_beam_fire_exports_the_drawn_brimstone_line(lua):
    lua.execute("""
      _worldTime = 10
      ActiveEnemies[7].Name = "HeavyRanged"
      ActiveEnemies[7].ObjectId = 7
      fireEnemy = ActiveEnemies[7]
    """)
    run_one_tick(lua)
    lua.execute("""
      savedFields = TableLength(fireEnemy)
      event = FireEvent(fireEnemy, "HeavyRangedWeapon", 1, "HeavyRangedWeapon")
      _worldTime = 10.1
    """)
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert obs.enemies[1].beamFiredAgo == 0.1
    assert obs.shots is None
    beam = obs.beams[1]
    # An estimate of the launch, not a measured segment. Hero (10.04, -5),
    # crystal (1, 2): the stored bearing is that aim, and it is not turned here.
    assert (beam.est, beam.firedAt, beam.id) == (True, 0.1, 7)
    assert beam.x == 1 and beam.y == 2
    assert beam.estBearing == 37.8
    assert beam.phase is None and beam.length is None and beam.angle is None
    assert info.shots[1].name == "HeavyRangedWeapon"
    assert lua.eval("TableLength(fireEnemy) == savedFields and fireEnemy.beamFiredAgo == nil")
    assert lua.eval("TableLength(event) == 6 and event.OwnerTable == fireEnemy")
    assert lua.eval("event.TargetX == 0 and event.TargetY == 0")
    # The 0.15 s cue ends. The drawn beam runs for TotalFuse 2.5 s.
    lua.execute("_worldTime = 10.2")
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.enemies[1].beamFiredAgo is None
    assert obs.beams[1].firedAt == 0.2 and obs.beams[1].estBearing == 37.8
    lua.execute("fireEnemy.IsInvisible = true")
    fire(lua, 7, "HeavyRangedWeapon")
    lua.eval("AgentBridge.Snapshot()")
    lua.execute("fireEnemy.IsInvisible = false")
    assert lua.eval("AgentBridge.Snapshot().enemies[1].beamFiredAgo") is None
    assert lua.eval("AgentBridge.Snapshot().beams") is None
    fire(lua, 7, "HeavyRangedWeapon")
    assert lua.eval("AgentBridge.Snapshot().enemies[1].beamFiredAgo") == 0
    assert lua.eval("AgentBridge.Snapshot().beams[1].est") is True
    lua.execute('_worldTime = 12.8; fireEnemy.Name = "HeavyRangedSplitterMiniboss"')
    fire(lua, 7, "HeavyRangedWeaponSplitter")
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert obs.enemies[1].beamFiredAgo is None
    assert obs.beams is None  # 2.6 s after the fire, past TotalFuse, and a splitter is not this beam
    assert any(shot.name == "HeavyRangedWeaponSplitter" for shot in info.shots.values())
    lua.execute("""
      _worldTime = 20
      fireEnemy.Name = "HeavyRanged"
      FireEvent(fireEnemy, "HeavyRangedWeapon", 1, "HeavyRangedWeapon")
      assert(AgentBridge.Snapshot().beams[1].est == true)
      for _, hook in ipairs(projectileDeathHooks) do
        hook({ name = "HeavyRangedWeapon", AttackerTable = fireEnemy, LocationX = 1, LocationY = 2 })
      end
      assert(AgentBridge.Snapshot().beams == nil)
    """)


@pytest.mark.parametrize("name,struck", [
    ("HeavyRanged", True), ("HeavyRangedElite", True), ("HeavyRangedForked", True),
    ("HeavyRangedForkedElite", True), ("ShadeSpearUnit", False)])
def test_a_crystal_that_is_hit_has_not_attacked(lua, name, struck):
    """It fires a weapon without a projectile then (handoff 299)."""
    lua.execute(f'_worldTime = 10; ActiveEnemies[7].Name = "{name}"')
    run_one_tick(lua)
    fire(lua, 7, "HeavyRangedWeaponFork", weapon="HeavyRangedWeaponFork")
    lua.execute("_worldTime = 10.4")
    fire(lua, 7, weapon="HeavyRangedOnHit")
    row = lua.eval("AgentBridge.Snapshot().enemies[1]")
    assert row.firedAgo == (0.4 if struck else 0)
    fire(lua, 7, "HeavyRangedWeaponFork", weapon="HeavyRangedWeaponFork")
    row = lua.eval("AgentBridge.Snapshot().enemies[1]")
    assert row.firedAgo == 0 and row.windup is None


def test_brimstone_launch_is_judged_when_it_fires_not_from_the_last_snapshot(lua):
    lua.execute("""
      _worldTime = 10
      ActiveEnemies[7].Name = "HeavyRanged"
      ActiveEnemies[7].ObjectId = 7
      -- No snapshot yet, so the previous visible-attacker list is empty.
      FireEvent(ActiveEnemies[7], "HeavyRangedWeapon", 1, "HeavyRangedWeapon")
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.beams[1].est is True
    assert obs.beams[1].estBearing == 37.8


def test_an_offscreen_brimstone_launch_is_not_exported(lua):
    lua.execute("""
      _worldTime = 10
      ActiveEnemies[7].Name = "HeavyRanged"
      ActiveEnemies[7].ObjectId = 7
      locs[7] = { X = 5000, Y = 5000 }
      FireEvent(ActiveEnemies[7], "HeavyRangedWeapon", 1, "HeavyRangedWeapon")
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.beams is None
    assert obs.enemies[1].beamFiredAgo is None


@pytest.mark.parametrize("remove", ["KillEnemy(ActiveEnemies[7])", "Destroy({ Id = 7 })"])
def test_beam_fire_cue_cleared_when_enemy_is_removed(lua, remove):
    lua.execute("""
      fireEnemy = ActiveEnemies[7]
      fireEnemy.Name = "HeavyRanged"
      fireEnemy.ObjectId = 7
    """)
    run_one_tick(lua)
    fire(lua, 7, "HeavyRangedWeapon")
    assert lua.eval("AgentBridge.BeamFired[fireEnemy]") is not None
    assert lua.eval("AgentBridge.Brimstones[fireEnemy]") is not None
    lua.execute(remove)
    assert lua.eval("AgentBridge.BeamFired[fireEnemy]") is None
    assert lua.eval("AgentBridge.Brimstones[fireEnemy]") is None


@pytest.mark.parametrize("delivery", ["inline", "deferred"])
def test_ground_warning_tracks_confirmed_lightning_decal(lua, delivery):
    lua.globals().fireDelivery = delivery
    lua.execute("""
      _worldTime = 12
      fireEnemy = ActiveEnemies[7]
      fireEnemy.ObjectId = 7
      locs[51] = { X = 123.44, Y = 456.74 }
      request = { Weapon = "HarpyLightning", Id = 7, DestinationId = 51,
                  Projectile = "HarpyLightning" }
      a, b, c = FireWeaponFromUnit(request)
      assert(a == request and b == nil and c == "original")
      Destroy({ Id = 51 })
    """)
    if delivery == "deferred":
        assert len(lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings")) == 0
        lua.execute('FireEvent(fireEnemy, "HarpyLightning", queuedFires[1].volley, "HarpyLightning")')
    lua.execute("local o, i = AgentBridge.Snapshot(); AgentBridge.Emit('obs', { obs = o, info = i })")
    data = messages(lua)[-1].data
    # Logging only until the live check (Codex review 050): never in obs.
    assert "groundWarnings" not in data["obs"]
    row, = data["info"]["groundWarnings"]
    # No radii until the drawn decal size is measured live (rule 5).
    assert row == {"kind": "HarpyLightning", "x": 123.4, "y": 456.7, "age": 0}
    lua.execute("_worldTime = 12.5")
    assert lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings[1].age") == 0.5
    lua.execute("_worldTime = 12.3337")
    assert lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings[1].age") == 0.33
    lua.execute("_worldTime = 12.75")
    assert len(lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings")) == 0


@pytest.mark.parametrize("god,projectile,fuse,scattered", [
    ("Athena", "TheseusAthenaBolt", 0.75, False),
    ("Artemis", "TheseusArtemisBolt", 1.0, False),
    ("Demeter", "TheseusDemeterBolt", 1.5, False),
    ("Zeus", "TheseusLightningBolt", 0.75, True),
])
def test_passive_marks_keep_their_own_fuse_and_log_impact(lua, god, projectile, fuse, scattered):
    lua.execute(f"""
      _worldTime = 12
      fireEnemy = ActiveEnemies[7]
      fireEnemy.ObjectId = 7
      locs[51] = {{ X = 120, Y = 456 }}
      passive = "Theseus{god}UpgradePassive"
      projectile = "{projectile}"
      FireWeaponFromUnit({{ Weapon = "Theseus{god}UpgradeWrath", Id = 7,
                            DestinationId = 51, Projectile = projectile }})
      FireWeaponFromUnit({{ Weapon = passive, Id = 7, DestinationId = 51, Projectile = projectile }})
      Destroy({{ Id = 51 }})
      _worldTime = 12 + {fuse} - 0.02
    """)
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert obs.groundWarnings is None
    row, = list(info.groundWarnings.values())
    assert (row.kind, row.targetX, row.targetY, row.volley) == (f"Theseus{god}UpgradePassive", 120, 456, 1)
    assert (row.x, row.y) == ((None, None) if scattered else (120, 456))
    assert row.age == pytest.approx(fuse - 0.02)
    impact_x = 440 if scattered else 120
    lua.globals().impactX = impact_x
    lua.execute("""
      for _, hook in ipairs(projectileDeathHooks) do
        hook({ name = projectile, WeaponName = passive, AttackerTable = fireEnemy,
               LocationX = impactX, LocationY = 456, ProjectileVolley = -1 })
      end
    """)
    _, info = lua.eval("AgentBridge.Snapshot()")
    # The event has no volley: a scattered row can only run out.
    assert len(info.groundWarnings) == (1 if scattered else 0)
    impact, = list(info.groundWarningImpacts.values())
    assert (impact.kind, impact.x, impact.y, impact.volley) == (row.kind, impact_x, 456, -1)
    lua.execute(f"_worldTime = 12 + {fuse}")
    assert len(lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings")) == 0


def test_passive_salvo_can_queue_all_seventeen_distinct_slots(lua):
    lua.globals().fireDelivery = "deferred"
    lua.execute("""
      _worldTime = 12
      fireEnemy = ActiveEnemies[7]
      fireEnemy.ObjectId = 7
      passive = "TheseusAthenaUpgradePassive"
      volleys[passive] = 0
      for i = 1, 17 do
        locs[51] = { X = 100 + i, Y = 456 }
        FireWeaponFromUnit({ Weapon = passive, Id = 7, DestinationId = 51 })
        Destroy({ Id = 51 })
      end
      for i = 1, 17 do
        FireEvent(fireEnemy, passive, queuedFires[i].volley, "TheseusAthenaBolt", 100 + i, 456)
      end
    """)
    rows = lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings")
    assert [(row.volley, row.x) for row in rows.values()] == [(i, 100 + i) for i in range(1, 18)]
    lua.execute("_worldTime = 12.75")
    assert len(lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings")) == 0



@pytest.mark.parametrize("late", [True, False])
def test_passive_salvo_without_event_targets_needs_prompt_events(lua, late):
    """The engine is known to pass a zero target: late events prove nothing, prompt ones do."""
    lua.globals().fireDelivery = "deferred"
    lua.globals().late = late
    lua.execute("""
      _worldTime = 12
      fireEnemy = ActiveEnemies[7]
      fireEnemy.ObjectId = 7
      passive = "TheseusAthenaUpgradePassive"
      volleys[passive] = 0
      local function event(i)
        FireEvent(fireEnemy, passive, queuedFires[i].volley, "TheseusAthenaBolt", 0, 0)
      end
      for i = 1, 5 do
        locs[51] = { X = 100 + i, Y = 456 }
        FireWeaponFromUnit({ Weapon = passive, Id = 7, DestinationId = 51 })
        Destroy({ Id = 51 })
        if not late then event(i) end
      end
      if late then for i = 1, 5 do event(i) end end
    """)
    info = lua.eval("select(2, AgentBridge.Snapshot())")
    assert [row.x for row in info.groundWarnings.values()] == ([] if late else [101, 102, 103, 104, 105])
    counts = info.groundWarningDiagnostics["7:TheseusAthenaUpgradePassive"]
    assert counts.eventTarget is None and counts.desync == (5 if late else None)


def test_a_state_left_by_an_older_bridge_does_not_break_the_snapshot(lua):
    lua.execute("AgentBridge.Snapshot(); AgentBridge.GroundWarnings.impacts = nil")
    assert lua.eval("select(2, AgentBridge.Snapshot())").groundWarningImpacts is None

def test_ground_warning_omits_unfired_slots_and_unmatched_launches(lua):
    lua.execute("""
      fireEnemy = ActiveEnemies[7]
      fireEnemy.ObjectId = 7
      locs[51] = { X = 11, Y = 21 }
      locs[52] = { X = 12, Y = 22 }
      locs[53] = { X = 13, Y = 23 }
      -- 51 was an unused slot. 52 did not fire. Only 53 draws a decal.
      FireWeaponFromUnit({ Weapon = "HarpyLightning", Id = 7, DestinationId = 52, Skip = true })
      assert(#select(2, AgentBridge.Snapshot()).groundWarnings == 0)
      -- Start a fresh room after the silently rejected request.
      CurrentRun.CurrentRoom = { Name = "A_Boss01" }
      fireDelivery = "deferred"
      FireWeaponFromUnit({ Weapon = "HarpyLightning", Id = 7, DestinationId = 53 })
      FireEvent(fireEnemy, "HarpyLightning", 1, "HarpyBeamSky")
      assert(#select(2, AgentBridge.Snapshot()).groundWarnings == 0)
      FireEvent(fireEnemy, "HarpyLightning", 1, "HarpyLightning")
      FireEvent(fireEnemy, "HarpyLightning", 1, "HarpyLightning")
    """)
    row, = lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings").values()
    assert (row.x, row.y) == (13, 23)


@pytest.mark.parametrize("already_equipped", [False, True])
def test_ground_warning_tracks_queued_gun_fire_after_target_is_destroyed(lua, already_equipped):
    # EnemyAI.lua:2522-2530 creates a target, submits a fire request, then
    # destroys the target. The native gun increments Volley on fire.
    lua.globals().fireDelivery = "queued"
    lua.globals().alreadyEquipped = already_equipped
    lua.execute("""
      _worldTime = 12
      fireEnemy = ActiveEnemies[7]
      fireEnemy.ObjectId = 7
      local weapon = "HarpyLightning"
      if alreadyEquipped then volleys[weapon] = 6 end
      local before = volleys[weapon] or 0
      locs[51] = { X = 123.44, Y = 456.74 }
      FireWeaponFromUnit({ Weapon = weapon, Id = 7, DestinationId = 51, AutoEquip = true })
      Destroy({ Id = 51 })
      assert(volleys[weapon] == before)
      assert(#select(2, AgentBridge.Snapshot()).groundWarnings == 0)
      _worldTime = 12.02
      volleys[weapon] = before + 1
      FireEvent(fireEnemy, weapon, volleys[weapon], "HarpyLightning")
      local o, i = AgentBridge.Snapshot()
      AgentBridge.Emit("obs", { obs = o, info = i })
    """)
    data = messages(lua)[-1].data
    assert "groundWarnings" not in data["obs"]
    assert "groundWarningDiagnostics" not in data["obs"]
    assert data["info"]["groundWarnings"] == [
        {"kind": "HarpyLightning", "x": 123.4, "y": 456.7, "age": 0},
    ]
    assert data["info"]["groundWarningDiagnostics"]["7:HarpyLightning"] == {
        "request": 1, "queued": 1, "queuedOnReturn": 1, "launchEvent": 1, "popped": 1, "published": 1,
    }


def test_ground_warning_drops_overlapping_requests_with_zero_launch_target(lua):
    lua.globals().fireDelivery = "queued"
    lua.execute("""
      RequestLightning(51, 12)
      RequestLightning(52, 12.01)
      volleys.HarpyLightning = 1
      FireEvent(ActiveEnemies[7], "HarpyLightning", 1, "HarpyLightning")
      LaunchQueuedLightning(2, 12.04)
    """)
    info = lua.eval("select(2, AgentBridge.Snapshot())")
    assert len(info.groundWarnings) == 0
    assert info.groundWarningDiagnostics["7:HarpyLightning"].desync == 2


@pytest.mark.parametrize("earlier_overlap", [False, True])
def test_ground_warning_does_not_reassign_late_launch_to_another_slot(lua, earlier_overlap):
    lua.globals().fireDelivery = "queued"
    lua.globals().earlierOverlap = earlier_overlap
    lua.execute("""
      RequestLightning(51, 12)
      local secondSlot = 52
      if earlierOverlap then
        RequestLightning(52, 12.01)
        secondSlot = 53
      end
      _worldTime = 12.8
      assert(#select(2, AgentBridge.Snapshot()).groundWarnings == 0)
      RequestLightning(secondSlot, 12.8)
      LaunchQueuedLightning(1, 12.82)
    """)
    info = lua.eval("select(2, AgentBridge.Snapshot())")
    assert len(info.groundWarnings) == 0
    assert info.groundWarningDiagnostics["7:HarpyLightning"].desync == 1


def test_ground_warning_recovers_after_four_overlapping_launches_drain(lua):
    lua.globals().fireDelivery = "queued"
    lua.execute("""
      RequestLightning(51, 12)
      RequestLightning(52, 12.025)
      LaunchQueuedLightning(1, 12.04)
      RequestLightning(53, 12.05)
      LaunchQueuedLightning(2, 12.065)
      RequestLightning(54, 12.075)
      LaunchQueuedLightning(3, 12.09)
      LaunchQueuedLightning(4, 12.115)
      local info = select(2, AgentBridge.Snapshot())
      assert(#info.groundWarnings == 0)
      assert(info.groundWarningDiagnostics["7:HarpyLightning"].desync == 4)
      RequestLightning(55, 12.12)
      LaunchQueuedLightning(5, 12.16)
    """)
    row, = lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings").values()
    assert (row.x, row.y) == (55, 50)


@pytest.mark.parametrize("target", ["zero", "missing"])
def test_ground_warning_accepts_single_launch_without_native_target(lua, target):
    lua.globals().fireDelivery = "queued"
    lua.globals().omitTarget = target == "missing"
    lua.execute("""
      RequestLightning(51, 12)
      assert(#select(2, AgentBridge.Snapshot()).groundWarnings == 0)
      if omitTarget then
        volleys.HarpyLightning = 1
        for _, hook in ipairs(firedHooks) do
          hook({ OwnerTable = ActiveEnemies[7], name = "HarpyLightning",
                 Volley = 1, ProjectileName = "HarpyLightning" })
        end
      else
        LaunchQueuedLightning(1, 12.04)
      end
    """)
    row, = lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings").values()
    assert (row.x, row.y) == (51, 50)


@pytest.mark.parametrize("failure", ["fireError", "unexpectedVolleyAfter"])
def test_ground_warning_removes_rejected_requests_immediately(lua, failure):
    lua.globals().fireDelivery = "queued"
    lua.globals().failure = failure
    lua.execute("""
      local getWeaponProperty = GetWeaponProperty
      volleys.HarpyLightning = 0
      if failure == "unexpectedVolleyAfter" then
        local reads = 0
        GetWeaponProperty = function(args)
          reads = reads + 1
          if reads == 2 then return nil end
          return getWeaponProperty(args)
        end
      end
    """)
    if failure == "fireError":
        lua.execute("""
          for id = 51, 55 do
            locs[id] = { X = id, Y = 50 }
            local ok = pcall(FireWeaponFromUnit, {
              Weapon = "HarpyLightning", Id = 7, DestinationId = id, Error = "fire error",
            })
            assert(not ok)
          end
        """)
    else:
        lua.execute("RequestLightning(51, 12)")
    assert lua.eval('#AgentBridge.GroundWarnings.pending["7:HarpyLightning"]') == 0
    info = lua.eval("select(2, AgentBridge.Snapshot())")
    assert info.groundWarningDiagnostics["7:HarpyLightning"][failure] >= 1
    assert len(info.groundWarnings) == 0


def test_ground_warning_rejection_stays_suppressed_after_native_launch_drains_fifo(lua):
    lua.globals().fireDelivery = "queued"
    lua.execute("""
      local getWeaponProperty = GetWeaponProperty
      local reads = 0
      volleys.HarpyLightning = 0
      GetWeaponProperty = function(args)
        reads = reads + 1
        if reads == 2 then return nil end
        return getWeaponProperty(args)
      end
      RequestLightning(51, 12)
      assert(#AgentBridge.GroundWarnings.pending["7:HarpyLightning"] == 0)
      RequestLightning(52, 12.01)
      LaunchQueuedLightning(1, 12.02)
      RequestLightning(53, 12.03)
      LaunchQueuedLightning(2, 12.04)
      assert(#select(2, AgentBridge.Snapshot()).groundWarnings == 0,
             "slot 52's launch exposed slot 53's coordinates")

      CurrentRun.CurrentRoom = { Name = "A_Boss01" }
      RequestLightning(54, 12.05)
      LaunchQueuedLightning(4, 12.06)
    """)
    row, = lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings").values()
    assert (row.x, row.y) == (54, 50)


def test_ground_warning_caps_pending_and_suppresses_source_until_reset(lua):
    lua.globals().fireDelivery = "queued"
    lua.execute("""
      for id = 51, 62 do RequestLightning(id, 12) end
      assert(#AgentBridge.GroundWarnings.pending["7:HarpyLightning"] == 8)
      for i = 1, 12 do LaunchQueuedLightning(i, 12) end
      RequestLightning(63, 12)
      LaunchQueuedLightning(13, 12)
      local info = select(2, AgentBridge.Snapshot())
      assert(#info.groundWarnings == 0)
      assert(info.groundWarningDiagnostics["7:HarpyLightning"].overflow == 5)
      CurrentRun.CurrentRoom = { Name = "A_Boss01" }
      RequestLightning(64, 12)
      LaunchQueuedLightning(14, 12)
    """)
    row, = lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings").values()
    assert (row.x, row.y) == (64, 50)


def test_ground_warning_suppresses_launches_after_a_silently_dropped_slot(lua):
    lua.globals().fireDelivery = "queued"
    lua.execute("""
      RequestLightning(51, 12)
      RequestLightning(52, 12.01)
      -- Slot 1 is dropped. Slot 2 inherits its native volley number.
      LaunchQueuedLightning(2, 12.02)
      RequestLightning(53, 12.8)
      LaunchQueuedLightning(3, 12.82)
      assert(#select(2, AgentBridge.Snapshot()).groundWarnings == 0)
    """)
    info = lua.eval("select(2, AgentBridge.Snapshot())")
    assert info.groundWarningDiagnostics["7:HarpyLightning"].desync == 2


@pytest.mark.parametrize("map_load", [False, True])
def test_ground_warning_discards_outstanding_queue_on_room_change(lua, map_load):
    lua.globals().fireDelivery = "queued"
    lua.execute("""
      RequestLightning(51, 12)
      RequestLightning(52, 12.01)
      CurrentRun.CurrentRoom = { Name = "A_Boss01" }
    """)
    if map_load:
        run_one_tick(lua)
    lua.execute("""
      local diagnostics = select(2, AgentBridge.Snapshot()).groundWarningDiagnostics
      assert(diagnostics["7:HarpyLightning"].droppedByReset == 2)
      LaunchQueuedLightning(1, 12.02)
      assert(#select(2, AgentBridge.Snapshot()).groundWarnings == 0)
      RequestLightning(53, 12.03)
      LaunchQueuedLightning(3, 12.04)
    """)
    row, = lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings").values()
    assert (row.x, row.y) == (53, 50)


def test_ground_warning_tracks_first_autoequip_with_unreadable_volley_on_return(lua):
    lua.globals().fireDelivery = "queued"
    lua.globals().deferAutoEquipVolley = True
    lua.execute("""
      local enemy, weapon = ActiveEnemies[7], "HarpyLightning"
      enemy.ObjectId = 7
      locs[51] = { X = 13, Y = 23 }
      FireWeaponFromUnit({ Weapon = weapon, Id = 7, DestinationId = 51, AutoEquip = true })
      Destroy({ Id = 51 })
      assert(volleys[weapon] == nil)
      assert(#select(2, AgentBridge.Snapshot()).groundWarnings == 0)
      volleys[weapon] = 1
      FireEvent(enemy, weapon, volleys[weapon], weapon)
    """)
    info = lua.eval("select(2, AgentBridge.Snapshot())")
    row, = info.groundWarnings.values()
    assert (row.x, row.y) == (13, 23)
    assert info.groundWarningDiagnostics["7:HarpyLightning"].queuedOnReturn == 1


@pytest.mark.parametrize("delivery", ["queued", "deferred", "inline"])
@pytest.mark.parametrize("weapon, projectile, pooled", [
    ("HarpyLightningChaseRage", "HarpyLightningAlecto", 19),
    ("HarpyLightningChase", "HarpyLightningAlecto", 0),
    ("HarpyLightning", "HarpyLightning", 0),
])
def test_first_equipped_lightning_matches_native_counter(lua, delivery, weapon, projectile, pooled):
    run = lua.eval("""
      function(delivery, weapon, projectile, pooled)
        local enemy = ActiveEnemies[7]
        enemy.ObjectId = 7
        GetWeaponProperty = function(args) return volleys[args.WeaponName] end
        fireDelivery, initialPooledVolley = delivery, pooled
        for i = 1, 2 do
          _worldTime = 12 + i
          local id = 50 + i
          locs[id] = { X = id, Y = 23 }
          FireWeaponFromUnit({ Weapon = weapon, Id = 7, DestinationId = id,
                               AutoEquip = true, Projectile = projectile })
          Destroy({ Id = id })
          if delivery == "queued" then
            volleys[weapon] = volleys[weapon] + 1
          elseif delivery == "deferred" then
            assert(volleys[weapon] == pooled + i and queuedFires[i].volley == volleys[weapon])
            assert(#select(2, AgentBridge.Snapshot()).groundWarnings == 0)
          end
          FireEvent(enemy, weapon, delivery == "deferred" and queuedFires[i].volley or volleys[weapon], projectile)
          FireEvent(enemy, weapon, volleys[weapon], projectile)
          local obs, info = AgentBridge.Snapshot()
          assert(obs.groundWarnings == nil)
          assert(#info.groundWarnings == 1)
          assert(info.groundWarnings[1].kind == projectile and info.groundWarnings[1].x == id)
        end
        return select(2, AgentBridge.Snapshot()).groundWarningDiagnostics["7:" .. weapon]
      end
    """)
    diagnostics = run(delivery, weapon, projectile, pooled)
    assert diagnostics.published == 2
    assert diagnostics.unexpectedVolleyAfter is None
    assert diagnostics.autoEquipBaseline == (1 if pooled else None)


def test_ground_warning_death_before_deferred_launch_drains_without_publishing(lua):
    lua.execute("""
      _worldTime = 12
      ActiveEnemies[7].ObjectId = 7
      locs[51] = { X = 51, Y = 50 }
      FireWeaponFromUnit({ Weapon = "HarpyLightning", Id = 7, DestinationId = 51,
                           Projectile = "HarpyLightning", AutoEquip = true })
      -- Two volleys at the same centre. The newer one dies before its
      -- deferred launch notification, while the older decal is still tracked.
      fireDelivery = "deferred"
      RequestLightning(51, 12.1)
      for _, hook in ipairs(projectileDeathHooks) do
        hook({ name = "HarpyLightning", WeaponName = "HarpyLightning",
               ProjectileVolley = 2,
               AttackerTable = ActiveEnemies[7], LocationX = 51, LocationY = 50 })
      end
      FireEvent(ActiveEnemies[7], "HarpyLightning", 2, "HarpyLightning")
      local _, info = AgentBridge.Snapshot()
      assert(#info.groundWarnings == 1 and info.groundWarnings[1].age == 0.1)
      assert(info.groundWarningDiagnostics["7:HarpyLightning"].deathBeforeLaunch == 1)
      RequestLightning(52, 13)
      FireEvent(ActiveEnemies[7], "HarpyLightning", 3, "HarpyLightning")
    """)
    row, = lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings").values()
    assert row.x == 52


@pytest.mark.parametrize("overlap", [False, True])
def test_pooled_lightning_rejects_counter_jump_or_overlapping_request(lua, overlap):
    lua.globals().overlap = overlap
    lua.execute("""
      local enemy, weapon = ActiveEnemies[7], "HarpyLightningChaseRage"
      enemy.ObjectId = 7
      fireDelivery, initialPooledVolley = "queued", 19
      locs[51], locs[52] = { X = 51, Y = 50 }, { X = 52, Y = 50 }
      FireWeaponFromUnit({ Weapon = weapon, Id = 7, DestinationId = 51, AutoEquip = true })
      if overlap then
        FireWeaponFromUnit({ Weapon = weapon, Id = 7, DestinationId = 52, AutoEquip = true })
      end
      volleys[weapon] = overlap and 20 or 21
      FireEvent(enemy, weapon, volleys[weapon], "HarpyLightningAlecto")
      if overlap then
        volleys[weapon] = 21
        FireEvent(enemy, weapon, 21, "HarpyLightningAlecto")
      end
      local _, info = AgentBridge.Snapshot()
      assert(#info.groundWarnings == 0)
      assert(info.groundWarningDiagnostics["7:" .. weapon].desync == (overlap and 2 or 1))
    """)


def test_ground_warning_observer_leaves_fire_error_intact(lua):
    lua.execute("""
      fireEnemy = ActiveEnemies[7]
      fireEnemy.ObjectId = 7
      locs[51] = { X = 13, Y = 23 }
      local failure = {}
      local ok, err = pcall(FireWeaponFromUnit, {
        Weapon = "HarpyLightning", Id = 7, DestinationId = 51,
        Projectile = "HarpyLightning", Error = failure,
      })
      assert(not ok and err == failure)
      FireEvent(fireEnemy, "HarpyLightning", 1, "HarpyLightning")
    """)
    assert len(lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings")) == 0


def test_ground_warning_retires_only_matching_decal_on_death_and_resets_on_load(lua):
    lua.execute("""
      fireEnemy = ActiveEnemies[7]
      fireEnemy.ObjectId = 7
      locs[51] = { X = 13, Y = 23 }
      locs[52] = { X = 14, Y = 24 }
      FireWeaponFromUnit({ Weapon = "HarpyLightningChase", Id = 7, DestinationId = 51,
                           Projectile = "HarpyLightningAlecto" })
      FireWeaponFromUnit({ Weapon = "HarpyLightningChase", Id = 7, DestinationId = 52,
                           Projectile = "HarpyLightningAlecto" })
      assert(#select(2, AgentBridge.Snapshot()).groundWarnings == 2)
      for _, hook in ipairs(projectileDeathHooks) do
        hook({ name = "HarpyLightningAlecto", AttackerTable = fireEnemy, LocationX = 13, LocationY = 23 })
      end
    """)
    row, = lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings").values()
    assert (row.kind, row.x, row.y) == ("HarpyLightningAlecto", 14, 24)
    run_one_tick(lua)
    assert len(lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings")) == 0
    assert lua.eval("SaveIgnores.AgentBridge") is True


def test_ground_warning_death_retires_one_row_after_a_reload(lua, tmp_path):
    # Codex review 050 (P3): a second load must not register a second death
    # handler over the same state, and each death retires one decal even if
    # the engine reuses one event table.
    src = MOD.read_text().replace(
        '"@@AGENT_RUNTIME@@/cmd.lua"', json.dumps(str(tmp_path / "cmd.lua")))
    lua.execute(src)
    lua.execute("""
      assert(#projectileDeathHooks == 1)
      fireEnemy = ActiveEnemies[7]
      fireEnemy.ObjectId = 7
      locs[51] = { X = 13, Y = 23 }
      locs[52] = { X = 13, Y = 23 }
      locs[53] = { X = 40, Y = 50 }
      for _, id in ipairs({ 51, 52, 53 }) do
        FireWeaponFromUnit({ Weapon = "HarpyLightningChase", Id = 7, DestinationId = id,
                             Projectile = "HarpyLightningAlecto" })
      end
      local function count() return #select(2, AgentBridge.Snapshot()).groundWarnings end
      assert(count() == 3)
      local death = { name = "HarpyLightningAlecto", AttackerTable = fireEnemy, LocationX = 13, LocationY = 23 }
      for _, hook in ipairs(projectileDeathHooks) do hook(death) end
      assert(count() == 2)
      for _, hook in ipairs(projectileDeathHooks) do hook(death) end
      assert(count() == 1)
      death.LocationX, death.LocationY = 40, 50  -- the same table, reused
      for _, hook in ipairs(projectileDeathHooks) do hook(death) end
      assert(count() == 0)
    """)


def test_ground_warning_needs_a_readable_volley(lua):
    lua.execute("""
      fireEnemy = ActiveEnemies[7]
      fireEnemy.ObjectId = 7
      locs[51] = { X = 13, Y = 23 }
      local original = GetWeaponProperty
      GetWeaponProperty = function(a)
        if a.Property == "Volley" then return nil end
        return original(a)
      end
      FireWeaponFromUnit({ Weapon = "HarpyLightning", Id = 7, DestinationId = 51,
                           Projectile = "HarpyLightning" })
      GetWeaponProperty = original
      FireEvent(fireEnemy, "HarpyLightning", volleys.HarpyLightning, "HarpyLightning")
      assert(#AgentBridge.GroundWarnings.pending["7:HarpyLightning"] == 0)
    """)
    assert len(lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings")) == 0


@pytest.mark.parametrize("delivery", ["inline", "deferred"])
def test_ground_warning_tracks_one_confirmed_bother_lob(lua, delivery):
    lua.globals().fireDelivery = delivery
    lua.execute("""
      _worldTime = 12
      fireEnemy = ActiveEnemies[7]
      fireEnemy.ObjectId = 7
      locs[51] = { X = 13, Y = 23 }
      request = { Weapon = "GrenadierWeapon", Id = 7, DestinationId = 51,
                  Projectile = "GrenadierWeapon" }
      local a, b, c = FireWeaponFromUnit(request)
      assert(a == request and b == nil and c == "original")
      assert(volleys.GrenadierWeapon == 1)
      locs[51] = { X = 140, Y = 240 }
    """)
    if delivery == "deferred":
        assert len(lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings")) == 0
        lua.execute('FireEvent(fireEnemy, "GrenadierWeapon", 1, "GrenadierWeapon")')
    lua.execute("local o, i = AgentBridge.Snapshot(); AgentBridge.Emit('obs', { obs = o, info = i })")
    data = messages(lua)[-1].data
    assert "groundWarnings" not in data["obs"]
    x, y = lua.eval("locs[7].X"), lua.eval("locs[7].Y")
    # On the line of the launch (straight up in these stubs), the barrel beyond the distance to the target.
    assert data["info"]["groundWarnings"] == [
        {"kind": "GrenadierWeapon", "x": x, "y": pytest.approx(y - math.dist((x, y), (13, 23)) - 55, abs=0.06), "age": 0}]
    lua.globals().ringY = y - math.dist((x, y), (13, 23)) - 55
    end = """
      for _, hook in ipairs(projectileDeathHooks) do
        hook({ name = "GrenadierWeapon", AttackerTable = %s, ProjectileVolley = -1,
               LocationX = locs[7].X + %d, LocationY = ringY - 14 })
      end
    """
    for owner, off in (("fireEnemy", 120), ("{ ObjectId = 8 }", 0)):  # another place, another thrower
        lua.execute(end % (owner, off))
        assert len(lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings")) == 1
    lua.execute(end % ("fireEnemy", 14))
    assert len(lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings")) == 0


def test_ground_warning_never_guesses_a_bomb_spread_or_an_undrawn_reticle(lua):
    lua.execute("""
      ActiveEnemies[7].ObjectId = 7
      locs[51] = { X = 13, Y = 23 }
      for weapon, projectile in pairs({
        GrenadierWeaponMiniboss = "GrenadierWeapon",
        BloodlessGrenadierRanged = "BloodlessGrenadierRanged",
        BloodlessGrenadierRangedElite = "BloodlessGrenadierRanged",
        BloodlessGrenadierCluster = "BloodlessGrenadierCluster",
      }) do
        FireWeaponFromUnit({ Weapon = weapon, Id = 7, DestinationId = 51, Projectile = projectile })
      end
    """)
    assert len(lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings")) == 0


def test_bother_marker_whose_end_is_missed_goes_when_the_lob_is_over(lua):
    lua.globals().fireDelivery = "deferred"
    lua.execute("""
      _worldTime = 10
      local owner = ActiveEnemies[7]
      owner.ObjectId = 7
      locs[7], locs[51] = { X = 0, Y = 0 }, { X = 600, Y = 0 }
      FireWeaponFromUnit({ Weapon = "GrenadierWeapon", Id = 7, DestinationId = 51, Projectile = "GrenadierWeapon" })
      _worldTime = 10.05
      FireEvent(owner, "GrenadierWeapon", 1, "GrenadierWeapon")
    """)
    lasts = flight(600) + 0.04  # from the request, not from the notice
    lua.globals()._worldTime = 10 + lasts - 0.01
    row, = lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings").values()
    assert (row.kind, row.x, row.y) == ("GrenadierWeapon", 0, -655)
    lua.globals()._worldTime = 10 + lasts + 0.01
    assert len(lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings")) == 0


def test_two_bother_markers_of_one_thrower_go_one_by_one_the_older_first(lua):
    lua.globals().fireDelivery = "inline"
    lua.execute("""
      local owner = ActiveEnemies[7]
      owner.ObjectId = 7
      locs[7], locs[51] = { X = 0, Y = 0 }, { X = 600, Y = 0 }
      for shot = 1, 2 do
        _worldTime = 10 + 0.2 * shot
        FireWeaponFromUnit({ Weapon = "GrenadierWeapon", Id = 7, DestinationId = 51, Projectile = "GrenadierWeapon" })
      end
      _worldTime = 11.7
      for _, hook in ipairs(projectileDeathHooks) do
        hook({ name = "GrenadierWeapon", AttackerTable = owner, ProjectileVolley = -1, LocationX = 3, LocationY = -650 })
      end
    """)
    row, = lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings").values()
    assert row.age == pytest.approx(1.3)


@pytest.mark.parametrize("change", ["GetAngle = function() return 0 end", "locs[7] = { X = 5, Y = 0 }"])
def test_no_bother_marker_if_its_thrower_is_no_longer_as_it_was(lua, change):
    lua.globals().fireDelivery = "deferred"
    lua.execute("""
      _worldTime = 10
      ActiveEnemies[7].ObjectId = 7
      locs[7], locs[51] = { X = 0, Y = 0 }, { X = 0, Y = -600 }
      FireWeaponFromUnit({ Weapon = "GrenadierWeapon", Id = 7, DestinationId = 51, Projectile = "GrenadierWeapon" })
      _worldTime = 10.02
      %s
      FireEvent(ActiveEnemies[7], "GrenadierWeapon", 1, "GrenadierWeapon")
    """ % change)
    assert len(lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings")) == 0
    assert lua.eval('AgentBridge.GroundWarnings.diagnostics["7:GrenadierWeapon"].noRing') == 1


def test_a_late_launch_notice_gives_no_bother_marker(lua):
    """The bomb may have come down, or its thrower turned, before the notice came."""
    lua.globals().fireDelivery = "deferred"
    lua.execute("""
      _worldTime = 10
      local owner = ActiveEnemies[7]
      owner.ObjectId = 7
      locs[7], locs[51] = { X = 0, Y = 0 }, { X = 0, Y = -100 }
      FireWeaponFromUnit({ Weapon = "GrenadierWeapon", Id = 7, DestinationId = 51, Projectile = "GrenadierWeapon" })
      _worldTime = 10.8
      for _, hook in ipairs(projectileDeathHooks) do
        hook({ name = "GrenadierWeapon", AttackerTable = owner, ProjectileVolley = -1, LocationX = 0, LocationY = -155 })
      end
      FireEvent(owner, "GrenadierWeapon", 1, "GrenadierWeapon")
    """)
    assert len(lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings")) == 0
    assert lua.eval('AgentBridge.GroundWarnings.diagnostics["7:GrenadierWeapon"].noRing') == 1


def test_the_bother_marker_whose_time_is_up_goes_first(lua):
    """Two throws to one place, the second from nearer: it lands first."""
    lua.globals().fireDelivery = "inline"
    lua.execute("""
      local owner = ActiveEnemies[7]
      owner.ObjectId = 7
      locs[51] = { X = 0, Y = -1000 }
      _worldTime = 10
      locs[7] = { X = 0, Y = 0 }
      FireWeaponFromUnit({ Weapon = "GrenadierWeapon", Id = 7, DestinationId = 51, Projectile = "GrenadierWeapon" })
      _worldTime = 10.2
      locs[7] = { X = 0, Y = -700 }
      FireWeaponFromUnit({ Weapon = "GrenadierWeapon", Id = 7, DestinationId = 51, Projectile = "GrenadierWeapon" })
    """)
    assert len(lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings")) == 2
    lua.globals()._worldTime = 10.2 + flight(300)
    lua.execute("""
      for _, hook in ipairs(projectileDeathHooks) do
        hook({ name = "GrenadierWeapon", AttackerTable = ActiveEnemies[7], ProjectileVolley = -1, LocationX = 0, LocationY = -1055 })
      end
    """)
    row, = lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings").values()
    assert row.age == pytest.approx(0.2 + flight(300), abs=0.01)


def test_no_bother_marker_without_the_line_of_the_launch(lua):
    lua.globals().fireDelivery = "inline"
    lua.execute("""
      ActiveEnemies[7].ObjectId = 7
      locs[51] = { X = 13, Y = 23 }
      GetAngle = function() error("gone") end
      FireWeaponFromUnit({ Weapon = "GrenadierWeapon", Id = 7, DestinationId = 51, Projectile = "GrenadierWeapon" })
    """)
    assert len(lua.eval("select(2, AgentBridge.Snapshot()).groundWarnings")) == 0
    assert lua.eval('AgentBridge.GroundWarnings.diagnostics["7:GrenadierWeapon"].noRing') == 1


def _rows(table):
    return [dict(row.items()) for row in table.values()] if table is not None else []


def test_spawn_circle_exported_until_activation_and_never_names_the_unit(lua):
    # Handoff 071: an encounter spawn is listed in ActiveEnemies while only its
    # circle is drawn; the unit appears when OnActivationFinished fires.
    lua.execute("""
      _worldTime = 10
      topScreen = "InGameUI"
      LockCamera({ Id = 1, Duration = 0 })
      circleId = SpawnUnit({ Name = "Brute", DestinationId = 5, OffsetX = 300, OffsetY = 200 })
      ActiveEnemies[circleId] = { Name = "HiddenBrute", Health = 80, MaxHealth = 80, IsElite = true }
      AgentBridge.Snapshot()
      _worldTime = 10.5
    """)
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert [row["id"] for row in _rows(obs.enemies)] == [7]
    assert _rows(obs.spawns) == [{"id": 101, "x": 300, "y": 200, "age": 0.5}]
    assert _rows(info.spawning) == [
        {"id": 101, "name": "HiddenBrute", "fx": "EnemySummonRune", "reason": "rune", "x": 300, "y": 200},
    ]
    assert {"id": 101, "hp": 80} in _rows(info.enemyHealth)  # reward still sees it
    lua.execute("local o, i = AgentBridge.Snapshot(); AgentBridge.Emit('obs', { obs = o, info = i })")
    data = [m for m in messages(lua) if m.kind == "obs"][-1].data
    assert data["obs"]["spawns"] == [{"id": 101, "x": 300, "y": 200, "age": 0.5}]
    assert "HiddenBrute" not in json.dumps(data["obs"]) and "HiddenBrute" in json.dumps(data["info"])
    # Activation finished: the enemy is drawn and the circle is gone.
    lua.execute("ActiveEnemies[circleId].ActivationFinished = true; _worldTime = 11.2")
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert sorted(row["id"] for row in _rows(obs.enemies)) == [7, 101]
    assert _rows(obs.spawns) == [] and info.spawning is None
    # Once activated it stays an enemy even if the flag were read again later.
    lua.execute("ActiveEnemies[circleId].ActivationFinished = nil")
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert _rows(obs.spawns) == []


def test_spawn_circle_skips_undrawn_spawns_and_clears_on_death_destroy_timeout_and_load(lua):
    lua.execute("""
      _worldTime = 0
      topScreen = "InGameUI"
      LockCamera({ Id = 1, Duration = 0 })
      quiet = SpawnUnit({ Name = "Split", DoActivatePresentation = false })
      ActiveEnemies[quiet] = { Name = "Split", Health = 5, MaxHealth = 5 }
      dying = SpawnUnit({ Name = "A" }); ActiveEnemies[dying] = { Name = "A", Health = 5, MaxHealth = 5 }
      gone = SpawnUnit({ Name = "B" }); ActiveEnemies[gone] = { Name = "B", Health = 5, MaxHealth = 5 }
      slow = SpawnUnit({ Name = "C" }); ActiveEnemies[slow] = { Name = "C", Health = 5, MaxHealth = 5 }
      _worldTime = 1
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert sorted(row["id"] for row in _rows(obs.spawns)) == [102, 103, 104]
    assert 101 in [row["id"] for row in _rows(obs.enemies)]  # no presentation: an enemy at once
    lua.execute("ActiveEnemies[dying].IsDead = true; Destroy({ Id = gone }); ActiveEnemies[gone] = nil")
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert [row["id"] for row in _rows(obs.spawns)] == [104]
    # The rune expires. Elapsed time alone cannot reveal the enemy.
    lua.execute("_worldTime = 4.5")
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert _rows(obs.spawns) == [] and 104 not in [row["id"] for row in _rows(obs.enemies)]
    assert _rows(info.spawning)[0]["reason"] == "rune_elapsed"
    # A map load forgets every circle.
    lua.execute("""
      fresh = SpawnUnit({ Name = "D" }); ActiveEnemies[fresh] = { Name = "D", Health = 5, MaxHealth = 5 }
    """)
    assert len(_rows(lua.eval("AgentBridge.Snapshot()")[0].spawns)) == 1
    run_one_tick(lua)
    assert _rows(lua.eval("AgentBridge.Snapshot()")[0].spawns) == []


def test_spawn_unit_wrapper_preserves_returns_and_errors(lua):
    assert lua.eval('SpawnUnit({ Name = "X" })') == (101, "extra")
    with pytest.raises(Exception, match="boom"):
        lua.execute('SpawnUnit({ Name = "Y", Error = "boom" })')
    assert lua.eval("AgentBridge.PendingSpawns[102]") is None


def test_drawn_spawn_rune_survives_camera_pan_and_hero_offset(lua):
    lua.execute("""
      topScreen = "InGameUI"
      LockCamera({ Id = CurrentRun.Hero.ObjectId, Duration = 2 })
      cameraTrackingPlayer = false
      wave = SpawnUnit({ Name = "Brute", OffsetX = 520 })
      ActiveEnemies[wave] = { Name = "Brute", Health = 80, MaxHealth = 80 }
      _worldTime = 0.5
    """)
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert _rows(obs.spawns) == [{"id": 101, "x": 520, "y": 0, "age": 0.5}]
    assert [row["id"] for row in _rows(obs.enemies)] == [7]
    assert _rows(info.spawning)[0]["reason"] == "rune"
    assert {"id": 101, "hp": 80} in _rows(info.enemyHealth)
    lua.execute('function GetMapName() return "DeathArea" end')
    assert _rows(lua.eval("AgentBridge.Snapshot()")[0].spawns) == []


@pytest.mark.parametrize(("fx", "graphic"), [
    ("EnemyBurrowEntrance", "UnknownEntrance"),
    ("UnrecognisedFx", None),
])
def test_unsupported_activation_never_exports_a_circle(lua, fx, graphic):
    spawn = lua.eval("SpawnUnit")
    lua.execute('topScreen = "InGameUI"; LockCamera({ Id = 1, Duration = 0 })')
    unit_id, _ = spawn(lua.table(Name="HeavyRangedForked", TestFx=fx, TestGraphic=graphic))
    lua.globals().ActiveEnemies[unit_id] = lua.table(Name="HeavyRangedForked", Health=80, MaxHealth=80)
    lua.execute("_worldTime = 0.5")
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert _rows(obs.spawns) == []
    assert unit_id not in [row["id"] for row in _rows(obs.enemies)]
    assert _rows(info.spawning)[0]["id"] == unit_id
    lua.globals().ActiveEnemies[unit_id].ActivationFinished = True
    assert unit_id in [row["id"] for row in _rows(lua.eval("AgentBridge.Snapshot()")[0].enemies)]


def test_forked_brimstone_burrow_exposes_only_the_cue_until_activation(lua):
    lua.execute("""
      topScreen = "InGameUI"
      LockCamera({ Id = 1, Duration = 0 })
      burrow = SpawnUnit({ Name = "HeavyRangedForked", OffsetX = 42,
                          TestFx = "null", TestGraphic = "HeavyRangedForkedBurrow" })
      ActiveEnemies[burrow] = { Name = "HeavyRangedForked", Health = 80, MaxHealth = 80,
                               HealthBuffer = 40, MaxHealthBuffer = 40, IsElite = true, HitShields = 3 }
      AgentBridge.Snapshot()
      _worldTime = 2.5
    """)
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert _rows(obs.spawns) == [{"id": 101, "x": 42, "y": 0, "age": 2.5}]
    assert [row["id"] for row in _rows(obs.enemies)] == [7]
    assert {"id": 101, "hp": 80, "armor": 40} in _rows(info.enemyHealth)
    assert _rows(info.spawning)[0]["reason"] == "burrow"
    lua.execute("ActiveEnemies[burrow].ActivationFinished = true")
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert _rows(obs.spawns) == [] and info.spawning is None
    assert [row for row in _rows(obs.enemies) if row["id"] == 101][0]["shields"] == 3


def test_reward_ledger_keeps_charm_and_distinguishes_cleanup_from_kills(lua):
    lua.execute("""
      local boss = ActiveEnemies[7]
      boss.ObjectId, boss.IsBoss, boss.CurrentPhase = 7, true, 2
    """)
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert obs.enemies[1].phase is None
    assert {row["id"]: row for row in _rows(info.enemyHealth)}[7]["phase"] == 2

    lua.execute("ActiveEnemies[7].Charmed = true")
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert len(obs.enemies) == 0
    assert {row["id"]: row for row in _rows(info.enemyHealth)}[7]["charmed"] is True

    # Kill runs while the charm is still set (CharmClear comes later in Kill),
    # so a lethal hit on a charmed unit must still count (review 098).
    lua.execute("""
      ActiveEnemies[9].ObjectId = 9
      ActiveEnemies[9].Charmed = true
      Kill(ActiveEnemies[9])
      ActiveEnemies[7].Health = 0
      Kill(ActiveEnemies[7], { Killed = true })
    """)
    _, info = lua.eval("AgentBridge.Snapshot()")
    assert _rows(info.enemyDeaths) == [{"id": 7, "phase": 2}]


@pytest.mark.parametrize("first", ["dead", "cleared"])
def test_encounter_ending_latches_through_cleanup_and_loading(lua, first):
    lua.execute("""
      run = CurrentRun
      room = run.CurrentRoom
      room.Encounter = { EncounterType = "Default", Completed = true }
      RequiredKillEnemies = { ActiveEnemies[7] }
      EndEncounterEffects(run, room, room.Encounter)
    """)
    _, info = lua.eval("AgentBridge.Snapshot()")
    assert info.encounterEnding is None
    encounter_id = info.encounterId

    if first == "dead":
        lua.execute("KillHero(run.Hero)")
    lua.execute("""
      ActiveEnemies[7].IsDead = true
      EndEncounterEffects(run, room, room.Encounter)
      AgentBridge.Snapshot()
      KillHero(run.Hero)
      topScreen = "LoadScreen"
    """)
    _, info = lua.eval("AgentBridge.Snapshot()")
    assert info.encounterEnding.outcome == first
    assert info.encounterEnding.id == encounter_id


def test_damage_totals_clamp_overkill_and_survive_ledger_expiry_and_loading(lua):
    lua.execute("""
      hero = CurrentRun.Hero
      Damage(hero, { DamageAmount = 100, MinHealth = 10, AttackerName = "SpikeTrap" })
      Damage(hero, { DamageAmount = 50 })
      Heal(hero, { HealAmount = 50 })
      ShowingCombatUI = false
    """)
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert obs.hero.maxHp is None and info.heroMaxHealth == 50
    assert info.heroDamageTotal == pytest.approx(39.2)
    assert info.neutralDamageTotal == pytest.approx(29.2)
    lua.execute('_worldTime = 60; topScreen = "LoadScreen"')
    run_one_tick(lua)
    _, info = lua.eval("AgentBridge.Snapshot()")
    assert info.heroDamageTotal == pytest.approx(39.2)


def test_contractor_exports_only_visible_work_orders_and_controls():
    rt = lupa52.LuaRuntime(unpack_returned_tuples=True)
    rt.execute(STUBS + """
        function GetMapName() return "DeathArea" end
        function GetIdsByType() return {} end
        function HasResource(currency, cost)
          assert(currency == "Gems")
          return cost <= 10
        end
        function GhostAdminUpdateVisibility(screen) screen.Rendered = true end

        MapState = { ActiveObstacles = {
          [70] = { OnUsedFunctionName = "UseGhostAdmin" },
        }}
        for id = 70, 84 do locs[id] = { X = id, Y = 40 } end
        ScreenAnchors = { UsePrompts = { [70] = 71 } }
        ActiveScreens = {}
        GameState = { Resources = { Gems = 10 }, CosmeticsAdded = { HiddenJob = true } }
        function order(id, name, cost, offered)
          local row = { Id = id, TitleId = id + 1, DisplayName = name,
                        Data = { Name = name, ResourceName = "Gems", ResourceCost = cost } }
          if offered then row.OnPressedFunctionName = "HandleGhostAdminPurchase" end
          return row
        end
        catalog = {
          KeepOpen = true, ActiveCategory = "Critical", ItemsPerPage = 2, NumItems = 3, ScrollOffset = 0,
          Components = {
            CloseButton = { Id = 72 }, ScrollUp = { Id = 73 }, ScrollDown = { Id = 74 },
            CategoryCritical = { Id = 75 },
            PurchaseButton1 = order(76, "QuestLog", 20, true),
            PurchaseButton2 = order(78, "PostBossGiftRack", 10, true),
            PurchaseButton3 = order(80, "TartarusReprieve", 0, false),
          },
        }
    """)
    rt.execute(MOD.read_text())
    rt.execute("""
        local o = AgentBridge.Snapshot()
        assert(o.house.contractor.id == 70 and o.house.contractor.promptTarget)
        ScreenAnchors.UsePrompts[99] = 82
        assert(not AgentBridge.Snapshot().house.contractor.promptTarget)
        MapState.ActiveObstacles[70] = nil
        assert(AgentBridge.Snapshot().house.contractor == nil)

        GhostAdminUpdateVisibility(catalog)
        assert(catalog.Rendered)
        assert(AgentBridge.Snapshot().contractor == nil)
        ActiveScreens.GhostAdmin = true
        o = AgentBridge.Snapshot()
        local menu = o.contractor
        assert(o.errors == nil and menu.workOrders and menu.down.id == 74 and menu.up == nil)
        assert(menu.gems == nil and #menu.rows == 2)
        assert(menu.rows[1].cost == 20 and not menu.rows[1].affordable)
        assert(menu.rows[2].name == "PostBossGiftRack" and menu.rows[2].affordable)

        catalog.ScrollOffset = 2
        GhostAdminUpdateVisibility(catalog)
        menu = AgentBridge.Snapshot().contractor
        assert(#menu.rows == 1 and menu.rows[1].purchased and menu.rows[1].cost == nil)
        assert(menu.up.id == 73 and menu.down == nil)

        catalog.ActiveCategory = "CosmeticMainHall"
        GhostAdminUpdateVisibility(catalog)
        menu = AgentBridge.Snapshot().contractor
        assert(not menu.workOrders and menu.workOrdersTab.id == 75 and #menu.rows == 0)

        ActiveScreens.Dialog = true
        assert(AgentBridge.Snapshot().contractor == nil)
    """)


def test_fated_list_exports_the_drawn_notice_and_only_the_visible_page(lua):
    lua.execute('function GetMapName() return "DeathAreaBedroom" end')
    follow_hero(lua, [(-2000, -1000), (2000, 1000)], 0)
    lua.execute("""
        Color.Black = { 0, 0, 0, 255 }
        local id = 421158
        local notice = "StatusIconWantsToTalkImportant"
        locs[id] = { X = 80, Y = 40 }
        for i = 70, 78 do locs[i] = { X = i, Y = 40 } end
        local scroll = { OnUsedFunctionName = "UseQuestLog" }
        MapState = { ActiveObstacles = { [id] = scroll } }
        ActiveScreens = {}
        ScreenAnchors = { UsePrompts = { [id] = 70 } }
        GameState = { QuestStatus = { First = "CashedOut" }, ScreensViewed = {} }
        local function snapshot()
          local obs = AgentBridge.Snapshot()
          assert(obs.errors == nil)
          return obs
        end
        local function world() return snapshot().house.fatedList end
        assert(world().id == id and world().promptTarget and not world().notice)
        CreateAnimation({ Name = notice, DestinationId = id })
        assert(world().notice)
        ScreenAnchors.UsePrompts[id] = nil
        locs[id].X = 1800
        assert(world() == nil)
        ScreenAnchors.UsePrompts[id] = 70
        local away = world()
        assert(away.promptTarget and away.x == nil and away.y == nil and not away.notice)
        locs[id].X = 80
        ScreenAnchors.UsePrompts[id] = 70
        ScreenAnchors.UsePrompts[1] = 71
        assert(not world().promptTarget)
        StopAnimation({ Names = { notice }, DestinationIds = { id } })
        assert(not world().notice)
        CreateAnimation({ Name = notice, DestinationId = id })
        MapState.ActiveObstacles[id] = { OnUsedFunctionName = "UseQuestLog" }
        assert(not world().notice)

        local screen = { KeepOpen = false, ScrollOffset = 0, ItemsPerPage = 2, NumItems = 3,
          Components = {
            CloseButton = { Id = 72 }, ScrollUp = { Id = 73 }, ScrollDown = { Id = 74 },
            QuestButton1 = { Id = 75, OnPressedFunctionName = "CashOutQuest",
              Data = { Name = "First", RewardResourceAmount = 99 } },
            QuestButton2 = { Id = 76, Data = { Name = "Second" } },
            QuestButton3 = { Id = 77, Data = { Name = "Third" } },
          },
        }
        ScreenAnchors.QuestLogScreen = screen
        ActiveScreens.QuestLog = true
        assert(snapshot().fatedList == nil)
        CreateTextBox({ Id = 75, Text = "First", Color = {245, 200, 47, 255} })
        screen.KeepOpen = true
        assert(snapshot().fatedList.rows == nil)
        screen.KeepOpen = false
        CreateTextBox({ Id = 76, Text = "Second", Color = {215, 215, 215, 255} })
        CreateTextBox({ Id = 77, Text = "Third", Color = Color.Black })
        assert(snapshot().fatedList == nil)
        screen.KeepOpen = true
        local menu = snapshot().fatedList
        assert(menu.close.id == 72 and menu.up == nil and menu.down.id == 74)
        assert(#menu.rows == 2 and menu.rows[1].name == "First" and menu.rows[1].state == "ready")
        assert(menu.rows[2].state == "open" and menu.rows[1].RewardResourceAmount == nil and menu.NumItems == nil)
        ModifyTextBox({ Id = 75, Color = Color.Black })
        assert(snapshot().fatedList.rows[1].state == "collected")
        screen.ScrollOffset = 2
        menu = snapshot().fatedList
        assert(#menu.rows == 1 and menu.rows[1].name == "Third" and menu.rows[1].state == "collected")
        assert(menu.up.id == 73 and menu.down == nil)
        ActiveScreens.Dialog = true
        assert(snapshot().fatedList == nil)
        ActiveScreens.Dialog = nil
        DestroyTextBox({ Id = 77 })
        assert(snapshot().fatedList.rows == nil)
        ActiveScreens.QuestLog = nil
        assert(snapshot().fatedList == nil)
    """)


def test_magma_exports_only_nearby_lob_impacts_in_the_next_observation(lua):
    lua.execute("""
      topScreen = "InGameUI"
      CurrentRun.CurrentRoom.Encounter = { InProgress = true }
      function projectileEnd(name, x, y)
        for _, hook in ipairs(projectileDeathHooks) do
          hook({ name = name, LocationX = x, LocationY = y })
        end
      end
      FireEvent({ ObjectId = 7 }, "LavaSplash", 1, "LavaSplash", 20, 30)
      assert(AgentBridge.Snapshot().magmaLandings == nil)
      projectileEnd("LavaPuddleLarge", 1, 2)
      projectileEnd("LavaSplash", 900, 0)
      projectileEnd("LavaSplash", 0, 900)
      projectileEnd("LavaSplash", 810, 395)
      projectileEnd("LavaSplash", 811, 0)
      projectileEnd("LavaSplash", 10, 396)
      projectileEnd("EliteLavaSplash", 21, 31)
      projectileEnd("HydraLavaSpit", 22, 32)
      projectileEnd("HydraLavaSpitAccurate", 23, 33)
      projectileEnd("HydraLavaSpit2", 24, 34)
    """)
    obs, info = lua.eval("AgentBridge.Snapshot()")
    assert _rows(obs.magmaLandings) == [
        {"x": 810, "y": 395, "age": 0}, {"x": 21, "y": 31, "age": 0},
        {"x": 22, "y": 32, "age": 0}, {"x": 23, "y": 33, "age": 0},
    ]
    assert info.magmaLandings is None
    assert lua.eval("AgentBridge.Snapshot().magmaLandings") is None
    lua.execute("""
      projectileEnd("LavaSplash", 20, 30)
      CurrentRun.CurrentRoom = { Encounter = { InProgress = true } }
      assert(AgentBridge.Snapshot().magmaLandings == nil)
      CurrentRun.CurrentRoom.Encounter.InProgress = false
      projectileEnd("LavaSplash", 20, 30)
    """)
    assert lua.eval("AgentBridge.Snapshot().magmaLandings") is None


def test_magma_impacts_survive_menu_and_nil_screen_until_eight_seconds(lua):
    lua.execute("""
      _worldTime = 100
      CurrentRun.CurrentRoom.Encounter = { InProgress = true }
      local hook = projectileDeathHooks[1]
      hook({ name = "LavaSplash", LocationX = 20, LocationY = 30 })
      topScreen = "PauseScreen"
      assert(AgentBridge.Snapshot().magmaLandings == nil)
      _worldTime = 105
      hook({ name = "LavaSplash", LocationX = 50, LocationY = 60 })
      topScreen = nil
      assert(AgentBridge.Snapshot().magmaLandings == nil)
      _worldTime = 108
      topScreen = "InGameUI"
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert _rows(obs.magmaLandings) == [{"x": 50, "y": 60, "age": 3}]
    assert lua.eval("AgentBridge.Snapshot().magmaLandings") is None


def test_stadium_observes_only_the_drawn_spear_and_air_loop(lua):
    lua.execute("""
      CurrentRun.CurrentRoom.Name = "C_Boss01"
      topScreen = "InGameUI"
      ActiveEnemies = { [7] = { Name = "Minotaur", Health = 50, MaxHealth = 100 } }
      locs[41] = { X = 65, Y = 80 }
      locs[42] = { X = -600, Y = -800 }
      animationNames[7] = "MinotaurAttackSwings_AirLoop"
      animationNames[41] = "TheseusSpearReturnPoint"
      animationNames[42] = "TheseusSpearReturnPoint"
      function GetIdsByType(a)
        return a.Name == "TheseusSpearReturnPoint" and {42, 41} or {}
      end
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.enemies[1].leaping is True
    assert dict(obs.theseusSpear) == {"x": 65, "y": 80}

    lua.execute('animationNames[41] = "null"; animationNames[7] = "MinotaurIdle"')
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.enemies[1].leaping is None
    assert obs.theseusSpear is None

    lua.execute('animationNames[41] = "TheseusSpearReturnPoint"; cameraTrackingPlayer = false')
    assert lua.eval("AgentBridge.Snapshot().theseusSpear") is None
    lua.execute('LockCamera({Id = 1, Duration = 1.25})')
    assert lua.eval("AgentBridge.Snapshot().theseusSpear") is None
    lua.execute('_worldTime = 2')
    assert lua.eval("AgentBridge.Snapshot().theseusSpear.x") == 65
    lua.execute('PanCamera({Id = 7, Duration = 0})')
    assert lua.eval("AgentBridge.Snapshot().theseusSpear") is None
    lua.execute('cameraTrackingPlayer = true; Destroy({Id = 41})')
    assert lua.eval("AgentBridge.Snapshot().theseusSpear") is None

    lua.execute("""
      CurrentRun.CurrentRoom.Name = "C_MiniBoss01"
      locs[41] = { X = 65, Y = 80 }
      animationNames[7] = "MinotaurAttackSwings_AirLoop"
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.enemies[1].leaping is None
    assert obs.theseusSpear is None


def test_splitshot_events_require_visible_launch_and_pop(lua):
    lua.execute("""
      topScreen = "InGameUI"
      CurrentRun.CurrentRoom.Name = "C_Combat14"
      CurrentRun.CurrentRoom.Encounter = { InProgress = true }
      splitter = { ObjectId = 30, Name = "SplitShotUnitElite", Health = 100, MaxHealth = 100 }
      ActiveEnemies[30] = splitter
      locs[30] = { X = 120, Y = 5 }
      _worldTime = 10
      FireEvent(splitter, "SplitShotWeaponElite", 1, "SplitShotWeapon")
      locs[30] = { X = 900, Y = 5 }
      FireEvent(splitter, "SplitShotWeaponElite", 2, "SplitShotWeapon")
      locs[30] = { X = 120, Y = 5 }
      splitter.IsInvisible = true
      FireEvent(splitter, "SplitShotWeaponElite", 3, "SplitShotWeapon")
      _worldTime = 10.1
      splitter.ObjectId = nil
      for _, h in ipairs(projectileDeathHooks) do
        h({ name = "SplitShotWeapon", AttackerTable = splitter, LocationX = 920, LocationY = 0 })
        h({ name = "SplitShotWeapon", AttackerTable = splitter, LocationX = 82, LocationY = 0 })
      end
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.errors is None
    assert all(row.owner is None for row in obs.splitShotEvents.values())
    assert [(row.kind, row.x, row.bearing, row.elite, row.age)
            for row in obs.splitShotEvents.values()] == [
                ("launch", 120, 90, True, 0.1), ("pop", 82, None, None, 0.0),
            ]
    lua.execute('topScreen = "BoonMenu"')
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.splitShotEvents is None
    lua.execute('topScreen = "InGameUI"; _worldTime = 10.5')
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.splitShotEvents is None


# -- obs.view: the place of the picture (handoff 166) --------------------------

CLAMPS = {"rectangle": [(-2000, -1500), (2000, 1500)],
          "polygon": [(0, -1000), (1000, 0), (300, 900), (-400, 1000), (-1000, 0)]}


def follow_hero(lua, points, soft, zoom=0.88, hero=(0, 0)):
    lua.execute("ScreenWidth, ScreenHeight, _worldTime = 1920, 1080, 5; topScreen = 'InGameUI'")
    lua.globals().cameraZoom = zoom
    for index, (x, y) in enumerate(points):
        lua.execute(f"locs[{200 + index}] = {{ X = {x}, Y = {y} }}")
    ids = ", ".join(str(200 + index) for index in range(len(points)))
    lua.execute(f"locs[1] = {{ X = {hero[0]}, Y = {hero[1]} }}; PanCamera({{ Id = 1, Duration = 2 }}); "
                f"SetCameraClamp({{ Ids = {{ {ids} }}, SoftClamp = {soft} }}); _worldTime = 8")


def emitted(lua):
    lua.execute("local o, i = AgentBridge.Snapshot(); AgentBridge.Emit('obs', { obs = o, info = i })")
    data = messages(lua)[-1].data
    return data["obs"], data["info"]


@pytest.mark.parametrize("shape", sorted(CLAMPS))
@pytest.mark.parametrize("soft", [0, 0.001, 0.75])
@pytest.mark.parametrize("mirror", [1, -1])
def test_view_is_the_clamped_centre_and_matches_the_python_copy(lua, shape, soft, mirror):
    from agent.env.camera_view import rendered_view
    follow_hero(lua, [(mirror * x, y) for x, y in CLAMPS[shape]], soft)
    moved = 0
    for hero in [(0, 0), (1900, 20), (-1700, 1450), (650, -1200), (333, 777), (-990, -40), (120, 960)]:
        lua.execute(f"locs[1] = {{ X = {mirror * hero[0]}, Y = {hero[1]} }}")
        obs, info = emitted(lua)
        view = obs["view"]
        assert sorted(view) == ["halfHeight", "halfWidth", "x", "y"]
        assert view == pytest.approx(rendered_view(info["camera"], obs["hero"]), abs=0.11)
        assert (view["halfWidth"], view["halfHeight"]) == (1090.5, 613.5)
        moved += abs(view["x"] - obs["hero"]["x"]) + abs(view["y"] - obs["hero"]["y"]) > 1
    assert moved >= (1 if soft == 0.001 else 3)


@pytest.mark.parametrize("change", [
    "PanCamera({ Id = 1, Duration = 5 })", "PanCamera({ Id = 7, Duration = 0 })", "LockCamera({ Ids = { 1, 7 }, Duration = 0 })",
    "LockCamera({ Id = 1, Duration = 0, OffsetX = 40 })", "HaltCamera({})", "UnlockCamera({})", "ClearCameraClamp({})",
    "SetCameraClamp({ Ids = { 200 } })", "SetCameraClamp({ Ids = { 200, 9999 } })", "AgentBridge.CameraTrace.clamp = nil",
    "GetCameraZoom = nil", "GetCameraZoom = function() error('no') end", "GetCameraZoom = function() return 0 end",
    "CurrentRun.CurrentRoom = { Name = 'B_Combat02' }", "ScreenWidth = nil", "AgentBridge.CameraTrace.clamp.points = 3",
])
def test_no_view_when_the_centre_is_unknown_and_the_snapshot_survives(lua, change):
    follow_hero(lua, CLAMPS["rectangle"], 0)
    assert "view" in emitted(lua)[0]
    lua.execute(change)
    obs, info = emitted(lua)
    assert "view" not in obs and "errors" not in obs
    assert obs["hero"]["x"] == 0 and "camera" in info


def test_a_settled_lock_on_another_unit_moves_the_view_there(lua):
    follow_hero(lua, CLAMPS["rectangle"], 0)
    lua.execute("locs[7] = { X = 600, Y = 100 }; LockCamera({ Id = 7, Duration = 1.25 }); _worldTime = 9")
    assert "view" not in emitted(lua)[0]
    lua.execute("_worldTime = 9.25")
    view = emitted(lua)[0]["view"]
    assert (view["x"], view["y"]) == (600, 100)


def test_bridge_cue_gate_follows_the_picture(lua):
    # The hero is 1000 units right of the centre: 909.5.
    follow_hero(lua, CLAMPS["rectangle"], 0, hero=(1910, 0))
    lua.execute("""
      locs[20], locs[21] = { X = 1800, Y = 0 }, { X = 200, Y = 0 }
      ActiveEnemies[20] = { ObjectId = 20, Name = "ArcherTrap", ToggleTrap = true }
      ActiveEnemies[21] = { ObjectId = 21, Name = "ArcherTrap", ToggleTrap = true }
    """)

    def facing():
        rows = {row["id"]: row for row in emitted(lua)[0]["traps"]}
        return "angle" in rows[20], "angle" in rows[21]

    assert facing() == (False, True)
    # Mid-pan: near the hero and inside the last known picture. Neither is.
    lua.execute("PanCamera({ Id = 1, Duration = 5 })")
    assert facing() == (False, False)
    lua.execute("locs[20] = { X = 1600, Y = 0 }")
    assert facing() == (True, False)
    # Nothing known in this room yet: the hero alone.
    lua.execute("AgentBridge.CameraTrace = nil; locs[20] = { X = 1800, Y = 0 }")
    assert facing() == (True, False)


@pytest.mark.parametrize("name", ["SplitShotUnit", "SplitShotUnitElite"])
def test_splitter_launch_uses_the_wider_known_picture_only(lua, name):
    follow_hero(lua, CLAMPS["rectangle"], 0, zoom=0.8)
    lua.globals().splitterName = name
    lua.execute("""
      CurrentRun.CurrentRoom.Name = "C_Combat14"
      CurrentRun.CurrentRoom.Encounter = { InProgress = true }
      splitter = { ObjectId = 30, Name = splitterName, Health = 100, MaxHealth = 100 }
      ActiveEnemies[30] = splitter
      function launch(x, y)
        locs[30] = { X = x, Y = y }
        FireEvent(splitter, "SplitShotWeapon", 1, "SplitShotWeapon")
      end
      launch(1000, 0)
      launch(-950, 0)
      launch(0, -440)
      launch(0, 530)
      launch(1101, 0)
      launch(-1005, 0)
      launch(0, -451)
      launch(0, 540)
      for _, hook in ipairs(projectileDeathHooks) do
        hook({ name = "SplitShotWeapon", AttackerTable = splitter, LocationX = 1000, LocationY = 0 })
      end
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert [(row.x, row.y) for row in obs.splitShotEvents.values()] == [
        (1000, 0), (-950, 0), (0, -440), (0, 530),
    ]
    assert all(row.kind == "launch" and row.launchUnit is None for row in obs.splitShotEvents.values())

    lua.execute("""
      PanCamera({ Id = 1, Duration = 5 })
      assert(AgentBridge.Snapshot().splitShotEvents == nil)
      _worldTime = 8.4
      launch(1000, 0)
      launch(600, 0)
      _worldTime = 8.5
      LockCamera({ Id = 1, Duration = 0 })
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert [row.x for row in obs.splitShotEvents.values()] == [600]


@pytest.mark.parametrize("name", ["SplitShotUnit", "SplitShotUnitElite"])
def test_splitter_launch_keeps_its_least_clearances_when_zoomed_in(lua, name):
    # Half sizes 564.5 by 317.4: here the fixed 100 and 115 are the larger insets.
    follow_hero(lua, CLAMPS["rectangle"], 0, zoom=1.7)
    lua.globals().splitterName = name
    lua.execute("""
      CurrentRun.CurrentRoom.Name = "C_Combat14"
      CurrentRun.CurrentRoom.Encounter = { InProgress = true }
      splitter = { ObjectId = 30, Name = splitterName, Health = 100, MaxHealth = 100 }
      ActiveEnemies[30] = splitter
      for _, at in ipairs({ { 463, 0 }, { -463, 0 }, { 0, -201 }, { 0, 201 },
                            { 466, 0 }, { -466, 0 }, { 0, -204 }, { 0, 204 } }) do
        locs[30] = { X = at[1], Y = at[2] }
        FireEvent(splitter, "SplitShotWeapon", 1, "SplitShotWeapon")
      end
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert [(row.x, row.y) for row in obs.splitShotEvents.values()] == [(463, 0), (-463, 0), (0, -201), (0, 201)]


def test_a_launch_during_a_pan_is_held_to_the_old_part_of_the_last_picture(lua):
    follow_hero(lua, CLAMPS["rectangle"], 0, zoom=0.8)
    lua.execute("""
      CurrentRun.CurrentRoom.Name = "C_Combat14"
      CurrentRun.CurrentRoom.Encounter = { InProgress = true }
      splitter = { ObjectId = 30, Name = "SplitShotUnit", Health = 100, MaxHealth = 100 }
      ActiveEnemies[30] = splitter
      assert(AgentBridge.Snapshot().view.x == 0)
      PanCamera({ Id = 1, Duration = 5 })
      -- Near the hero now, but only the wider area of the last picture holds 1000.
      locs[1] = { X = 400, Y = 0 }
      for _, x in ipairs({ 1000, 700 }) do
        locs[30] = { X = x, Y = 0 }
        FireEvent(splitter, "SplitShotWeapon", 1, "SplitShotWeapon")
      end
    """)
    obs, _ = lua.eval("AgentBridge.Snapshot()")
    assert obs.view is None
    assert [row.x for row in obs.splitShotEvents.values()] == [700]


def test_other_cues_keep_the_old_area_in_a_wide_picture(lua):
    follow_hero(lua, CLAMPS["rectangle"], 0, zoom=0.8)
    lua.execute("""
      CurrentRun.CurrentRoom.Encounter = { InProgress = true }
      brimstone = { ObjectId = 7, Name = "HeavyRanged", Health = 100, MaxHealth = 100 }
      ActiveEnemies[7] = brimstone
      ActiveEnemies[20] = { ObjectId = 20, Name = "ArcherTrap", ToggleTrap = true }
      function cues(x)
        locs[7], locs[20] = { X = x, Y = 0 }, { X = x, Y = 0 }
        FireEvent(brimstone, "HeavyRangedWeapon", 1, "HeavyRangedWeapon")
        for _, hook in ipairs(projectileDeathHooks) do
          hook({ name = "LavaSplash", LocationX = x, LocationY = 0 })
        end
        return AgentBridge.Snapshot()
      end
    """)
    for x, seen in ((1000, False), (700, True)):
        obs, _ = lua.eval(f"cues({x})")
        trap = next(row for row in obs.traps.values() if row.id == 20)
        assert (trap.angle is not None) is seen
        assert (obs.beams is not None) is seen
        assert (obs.magmaLandings is not None) is seen


def test_weapon_kits_export_drawn_prices_and_live_prompts_only():
    rt = lupa52.LuaRuntime(unpack_returned_tuples=True)
    rt.execute(STUBS + """
        function GetMapName() return "RoomPreRun" end
        function GetEquippedWeapon() return "SwordWeapon" end
        function UpdateLockedKeyPresentation(kit) kit.Rendered = true end
        function IsWeaponUnlocked() error("do not inspect weapon ownership") end
        for id = 70, 74 do locs[id] = { X = id, Y = 40 } end
        ActiveScreens = {}
        ScreenAnchors = { UsePrompts = { [70] = 73 }, ResourceShowing = { LockKeys = true },
                          ResourceAnchorIds = { LockKeys = 74 } }
        GameState = { Resources = { LockKeys = 24, SuperLockKeys = 9 } }
        bow = { Name = "BowWeapon", UseText = "UseWeaponKit_LockedHasKey",
                TextAnchorId = 72, UnlockCost = 1, ResourceName = "LockKeys" }
        MapState = { WeaponKits = {
            [70] = bow, [71] = { Name = "SwordWeapon", UseText = "Blank" },
            [75] = { Name = "FistWeapon", UnlockCost = 8 },
        }}
    """)
    rt.execute(MOD.read_text())
    rt.execute("""
        local o = AgentBridge.Snapshot()
        assert(o.errors == nil and #o.house.weaponKits == 2)
        assert(o.house.weaponKits[1].cost == nil and o.house.weaponKits[1].locked == nil)
        assert(o.house.weaponKits[2].locked == false and o.house.titanBlood == nil)
        UpdateLockedKeyPresentation(bow)
        assert(bow.Rendered)
        o = AgentBridge.Snapshot()
        assert(o.house.weaponKits[1].cost == 1 and o.house.weaponKits[1].locked)
        assert(o.house.weaponKits[1].promptTarget and o.house.keys == 24)
        locs[73] = nil
        locs[74] = nil
        o = AgentBridge.Snapshot()
        assert(not o.house.weaponKits[1].promptTarget and o.house.keys == nil)
        bow.UseText = "UseWeaponKit"
        o = AgentBridge.Snapshot()
        assert(o.house.weaponKits[1].locked == false and o.house.weaponKits[1].cost == nil)
        ActiveScreens.Dialog = true
        assert(AgentBridge.Snapshot().house.weaponKits == nil)
    """)


def test_aspect_exports_only_drawn_sword_rank_balance_and_upgrade_control():
    rt = lupa52.LuaRuntime(unpack_returned_tuples=True)
    rt.execute(STUBS + """
        function GetMapName() return "RoomPreRun" end
        for id = 70, 84 do locs[id] = { X = id, Y = 40 } end
        ActiveScreens = {}
        MapState = { WeaponKits = { [70] = { Name = "SwordWeapon" } } }
        ScreenAnchors = {}
        menu = { KeepOpen = true, CanClose = true, Components = {
          CloseButton = { Id = 71 },
          CurrentKeys = { Id = 72 },
          PurchaseButton1 = { Id = 73, WeaponName = "SwordWeapon", Index = 1 },
          PurchaseButton1Title = { Id = 74 },
          PurchaseButton1Level = { Id = 75 },
          PurchaseButton1KeyCost = { Id = 76 },
          PurchaseButton1Upgrade = { Id = 77, WeaponName = "SwordWeapon", Index = 1,
                                     OnPressedFunctionName = "HandleUpgradeWeaponUpgradeSelection" },
          PurchaseButton1Subtitle = { Id = 78 },
          PurchaseButton2Subtitle = { Id = 79 },
          PurchaseButton2Upgrade = { Id = 80 },
        }}
    """)
    rt.execute(MOD.read_text())
    rt.execute("""
        assert(not AgentBridge.Snapshot().house.weaponKits[1].aspectIcon)
        CreateAnimation({Name = "WeaponTitanBlood", DestinationId = 70})
        assert(AgentBridge.Snapshot().house.weaponKits[1].aspectIcon)
        StopAnimation({Name = "WeaponTitanBlood", DestinationId = 70})
        assert(not AgentBridge.Snapshot().house.weaponKits[1].aspectIcon)

        ScreenAnchors.WeaponUpgradeScreen = menu
        ActiveScreens.WeaponUpgradeScreen = true
        assert(AgentBridge.Snapshot().swordAspect == nil)
        CreateTextBox({Id = 72, Text = "MetaUpgrade_Available_SuperKeys", LuaValue = {Amount = "2"}})
        CreateTextBox({Id = 74, Text = "SwordWeapon_Unequipped"})
        CreateTextBox({Id = 76, Text = "MetaUpgrade_Locked_SuperKeys", LuaValue = {Amount = 1}})
        SetAnimation({DestinationId = 79, Name = "EquippedIcon"})
        local aspect = AgentBridge.Snapshot().swordAspect
        assert(aspect.rank == 0 and aspect.blood == 2 and aspect.equipped == 2)
        assert(aspect.upgrade.id == 77 and aspect.upgrade.cost == 1)
        ModifyTextBox({Id = 75, Text = "UI_TraitLevel_Upgrade", LuaValue = {OldLevel = 1, NewLevel = 2}})
        ModifyTextBox({Id = 72, Text = "MetaUpgrade_Available_SuperKeys", LuaValue = {Amount = "1"}})
        aspect = AgentBridge.Snapshot().swordAspect
        assert(aspect.rank == 1 and aspect.blood == 1)
        ModifyTextBox({Id = 75, Text = "UI_TraitLevel_Max"})
        ModifyTextBox({Id = 76, Text = "Blank"})
        aspect = AgentBridge.Snapshot().swordAspect
        assert(aspect.rank == 5 and aspect.upgrade == nil)
        menu.Components.PurchaseButton1.WeaponName = "BowWeapon"
        assert(AgentBridge.Snapshot().swordAspect == nil)
    """)


def test_hades_bedroom_gives_the_portrait_and_a_door_its_drawn_prompt():
    rt = lupa52.LuaRuntime(unpack_returned_tuples=True)
    rt.execute(STUBS + """
        map = "DeathAreaBedroomHades"
        function GetMapName() return map end
        for id = 70, 75 do locs[id] = { X = id, Y = 40 } end
        locs[555700] = { X = 6077.9, Y = 4541.8 }
        ScreenAnchors = { UsePrompts = { [70] = 71 } }
        CurrentDeathAreaRoom = { ObstacleData = { [70] = { OnUsedFunctionName = "DeathAreaSwitchRoom",
                                                           OnUsedFunctionArgs = { Name = "DeathArea" } } } }
        MapState = { ActiveObstacles = {} }
        ActiveScreens = {}
    """)
    rt.execute(MOD.read_text())
    rt.execute("""
        local house = AgentBridge.Snapshot().house
        assert(house.exits[1].to == "DeathArea" and house.exits[1].usePrompt)
        assert(house.portrait == nil)  -- the place of the picture is not known
        ScreenAnchors.UsePrompts = { [555700] = 72 }
        house = AgentBridge.Snapshot().house
        assert(house.portrait.usePrompt and not house.exits[1].usePrompt)
        ActiveScreens = { Dialog = true }
        assert(AgentBridge.Snapshot().house.portrait == nil)
        assert(AgentBridge.Snapshot().house.portraitDisplay == nil)
        ScreenAnchors.PortraitDisplayAnchor = 73
        assert(AgentBridge.Snapshot().house.portraitDisplay == true)
        locs[73] = nil
        assert(AgentBridge.Snapshot().house.portraitDisplay == nil)
        ActiveScreens = {}
        ScreenAnchors.PortraitDisplayAnchor = 74
        map = "DeathArea"
        assert(AgentBridge.Snapshot().house.portrait == nil)
        assert(AgentBridge.Snapshot().house.portraitDisplay == nil)
    """)


def test_broker_exports_only_rows_drawn_in_the_market_input_loop():
    rt = lupa52.LuaRuntime(unpack_returned_tuples=True)
    rt.execute(STUBS + """
        function GetMapName() return "DeathArea" end
        function HandleScreenInput(screen) screen.KeepOpen = true; return "native return" end
        for id = 70, 90 do locs[id] = { X = id, Y = 40 } end
        GameState = { Resources = { LockKeys = 39, SuperLockKeys = 1, GiftPoints = 80,
                                    SuperGems = 2, SuperGiftPoints = 1 } }
        ScreenAnchors = { UsePrompts = { [70] = 71 },
                          ResourceShowing = { LockKeys = true, GiftPoints = true, SuperGiftPoints = true },
                          ResourceAnchorIds = { LockKeys = 72, SuperLockKeys = 73, GiftPoints = 79,
                                                SuperGems = 80, SuperGiftPoints = 91 } }
        -- As in the Hall: the entry of its type has replaced the stall's own.
        CurrentDeathAreaRoom = { ObstacleData = { [70] = { OnUsedFunctionName = "UseMarketObject" } } }
        MapState = { ActiveObstacles = { [70] = { Emotes = {} } } }
        ActiveScreens = {}
        CurrentRun.MarketItems = { { BuyName = "HiddenOffer" } }
        market = { Name = "Market", Components = {
          CloseButton = { Id = 74 },
          PurchaseButton3 = { Id = 75, OnPressedFunctionName = "HandleMarketPurchase",
                              Data = { BuyName = "SuperLockKeys", BuyAmount = 1,
                                       CostName = "LockKeys", CostAmount = 15 } },
          PurchaseButtonTitle3 = { Id = 76 }, PurchaseButtonTitle3SellText = { Id = 77 },
          PurchaseButton4 = { Id = 78, OnPressedFunctionName = "HandleMarketPurchase",
                              Data = { BuyName = "HiddenOffer", BuyAmount = 1,
                                       CostName = "Gems", CostAmount = 10 } },
        }}
        local function priority(index, id, buy, cost, currency)
          market.Components["PurchaseButton" .. index] = { Id = id,
            OnPressedFunctionName = "HandleMarketPurchase", Data = { Priority = true,
              BuyName = buy, BuyAmount = 1, CostName = currency, CostAmount = cost } }
          market.Components["PurchaseButtonTitle" .. index] = { Id = id + 1 }
          market.Components["PurchaseButtonTitle" .. index .. "SellText"] = { Id = id + 2 }
        end
        priority(5, 82, "SuperGems", 10, "GiftPoints")
        priority(6, 85, "SuperGiftPoints", 2, "SuperGems")
        priority(7, 88, "SuperLockKeys", 1, "SuperGiftPoints")
    """)
    rt.execute(MOD.read_text())
    rt.execute("""
        local o = AgentBridge.Snapshot()
        assert(o.house.broker.x == 70 and o.house.broker.promptTarget)
        assert(o.house.keys == 39 and o.house.nectar == 80 and o.broker == nil)
        assert(o.house.titanBlood == nil and o.house.diamonds == nil and o.house.ambrosia == nil)
        locs[71] = nil
        assert(not AgentBridge.Snapshot().house.broker.promptTarget)
        MapState.ActiveObstacles[70] = nil  -- not set up yet
        assert(AgentBridge.Snapshot().house.broker == nil)
        ActiveScreens.Market = true
        assert(AgentBridge.Snapshot().broker == nil)
        assert(HandleScreenInput(market) == "native return")
        ScreenAnchors.ResourceShowing.SuperGems = true
        ScreenAnchors.ResourceShowing.SuperLockKeys = true
        locs[91] = { X = 91, Y = 40 }
        o = AgentBridge.Snapshot()
        assert(o.house.titanBlood == 1 and o.house.diamonds == 2 and o.house.ambrosia == 1)
        local menu = o.broker
        assert(#menu.rows == 4 and menu.rows[1].buy == "SuperLockKeys" and menu.rows[1].amount == 1)
        assert(menu.rows[1].currency == "LockKeys" and menu.rows[1].cost == 15 and menu.rows[1].limited)
        assert(menu.rows[2].buy == "SuperGems" and menu.rows[2].currency == "GiftPoints"
               and menu.rows[2].cost == 10 and menu.rows[2].limited == false)
        assert(menu.rows[3].buy == "SuperGiftPoints" and menu.rows[3].currency == "SuperGems"
               and menu.rows[3].cost == 2 and menu.rows[3].limited == false)
        assert(menu.rows[4].buy == "SuperLockKeys" and menu.rows[4].currency == "SuperGiftPoints"
               and menu.rows[4].cost == 1 and menu.rows[4].limited == false)
        market.Components.PurchaseButtonTitle3 = nil
        GameState.Resources.SuperGiftPoints = 0
        assert(#AgentBridge.Snapshot().broker.rows == 3 and AgentBridge.Snapshot().house.ambrosia == 0)
        ShowingCombatUI = false
        o = AgentBridge.Snapshot()
        assert(o.house.keys == nil and o.house.nectar == nil and o.house.titanBlood == nil
               and o.house.diamonds == nil and o.house.ambrosia == nil)
        ActiveScreens.Dialog = true
        assert(AgentBridge.Snapshot().broker == nil)
    """)


def test_the_portrait_comes_only_while_it_is_in_the_picture(lua):
    # Handoff 388: from the way into Hades' bedroom it is outside the camera's view.
    lua.execute("CurrentDeathAreaRoom = { ObstacleData = {} }; MapState = { ActiveObstacles = {} }; ActiveScreens = {}; "
                "function GetMapName() return 'DeathAreaBedroomHades' end; locs[555700] = { X = 1500, Y = 0 }")
    follow_hero(lua, CLAMPS["rectangle"], 0, zoom=1.0)
    obs = emitted(lua)[0]
    assert "view" in obs and "portrait" not in obs["house"]
    lua.execute("locs[1] = { X = 800, Y = 0 }")
    assert emitted(lua)[0]["house"]["portrait"] == {"id": 555700, "x": 1500, "y": 0, "usePrompt": False}


def test_persephones_talk_is_still_open_after_the_load_of_the_first_boat(lua):
    # Handoff 389: ResetUI empties ActiveScreens on the way; the backdrop is drawn anew.
    lua.execute("ActiveScreens = {}; locs[880] = { X = 960, Y = 540 }; ScreenAnchors = { DialogueBackgroundId = 880 }")
    for name, screens in (("Return01", ["Dialog"]), ("Return02", []), ("A_Combat01", [])):
        lua.execute(f"CurrentRun.CurrentRoom.Name = '{name}'")
        assert list(emitted(lua)[0]["screens"] or []) == screens
    lua.execute("CurrentRun.CurrentRoom.Name = 'Return01'; ActiveScreens = { Dialog = true }")
    assert emitted(lua)[0]["screens"] == ["Dialog"]
    lua.execute("ActiveScreens = {}; ScreenAnchors.DialogueBackgroundId = 9999")
    assert not emitted(lua)[0]["screens"]


def test_hall_dialogue_choices_are_recent_live_buttons(house_lua):
    house_lua.execute("""
      ActiveScreens.Dialog = true
      locs[98] = { X = 840, Y = 820 }
      locs[100] = { X = 840, Y = 880 }
      assert(NotifyOnInteract({ Notify = "NarrativeLineChoiceInput", Ids = { 98, 100, 99 } })
        == "NarrativeLineChoiceInput")
    """)
    obs, _ = house_lua.eval("AgentBridge.Snapshot()")
    assert obs.houseDialogueChoices is None
    house_lua.execute("GameState.WaitingForChoice = true")
    obs, info = house_lua.eval("AgentBridge.Snapshot()")
    assert [dict(button) for button in obs.houseDialogueChoices.values()] == [
        {"id": 98, "x": 840, "y": 820}, {"id": 100, "x": 840, "y": 880},
    ]
    assert obs.houseDialogueChoosing is True and info.houseDialogueChoices is None
    house_lua.execute('mapName = "DeathAreaBedroom"')
    obs, _ = house_lua.eval("AgentBridge.Snapshot()")
    assert obs.houseDialogueChoices is None and obs.houseDialogueChoosing is None
