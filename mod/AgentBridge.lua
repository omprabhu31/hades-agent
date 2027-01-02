-- AgentBridge: read-only bridge between Hades and the Python agent.
--
-- Game -> Python: one line per message on stdout, "AGB1 <json>". The game's
-- Lua has no io library, but print() reaches the process's stdout when the
-- game binary is launched directly.
-- Python -> game: the Python side atomically writes runtime/cmd.lua, which
-- returns a table { seq = N, cmd = "...", ... }; loadfile() works on absolute
-- paths even without io. Only non-gameplay commands are accepted.
--
-- Hard rule (AGENTS.md 5): "obs" holds only what a human can see on screen.
-- Anything hidden goes in "info" and may be used for reward/logging only.
-- This file must never change game state other than the simulation speed.

AgentBridge = AgentBridge or {}
local AB = AgentBridge
-- Save() serialises every global table with luabins (Main.lua:1020-1035),
-- and a table holding functions makes the save fail: the game then reports
-- "Corrupted Save Data" (seen live 2026-11-26). Keep the bridge out of saves.
if SaveIgnores ~= nil then SaveIgnores["AgentBridge"] = true end
AB.Version = 2
-- install.sh replaces the placeholder with this checkout's runtime/ folder.
AB.CmdPath = "@@AGENT_RUNTIME@@/cmd.lua"
AB.Interval = 0.05      -- seconds of game time between observations
AB.LastCmdSeq = -1
AB.Frame = 0
AB.Speed = 1.0
AB.Gen = AB.Gen or 0

-- Minimal JSON encoder: tables with only 1..n keys become arrays.
local function encode(v, out)
  local t = type(v)
  if t == "nil" then out[#out + 1] = "null"
  elseif t == "boolean" then out[#out + 1] = v and "true" or "false"
  elseif t == "number" then
    if v ~= v or v == math.huge or v == -math.huge then out[#out + 1] = "null"
    elseif v == math.floor(v) and math.abs(v) < 1e15 then out[#out + 1] = string.format("%d", v)
    else out[#out + 1] = string.format("%.4f", v) end
  elseif t == "string" then
    out[#out + 1] = '"' .. v:gsub('[%c"\\]', function(c)
      if c == '"' then return '\\"' elseif c == "\\" then return "\\\\" end
      return string.format("\\u%04x", c:byte())
    end) .. '"'
  elseif t == "table" then
    local n = #v
    local isArray = true
    for k in pairs(v) do
      if type(k) ~= "number" or k < 1 or k > n or k ~= math.floor(k) then isArray = false break end
    end
    if isArray then
      out[#out + 1] = "["
      for i = 1, n do
        if i > 1 then out[#out + 1] = "," end
        encode(v[i], out)
      end
      out[#out + 1] = "]"
    else
      out[#out + 1] = "{"
      local first = true
      for k, val in pairs(v) do
        if type(val) ~= "function" and type(val) ~= "userdata" then
          if not first then out[#out + 1] = "," end
          first = false
          encode(tostring(k), out)
          out[#out + 1] = ":"
          encode(val, out)
        end
      end
      out[#out + 1] = "}"
    end
  else
    out[#out + 1] = "null"
  end
end

local function emitRaw(kind, payload)
  local out = {}
  encode({ k = kind, f = AB.Frame, d = payload }, out)
  print("AGB1 " .. table.concat(out))
end

-- Never lets an error escape into the game; the fallback uses the same
-- encoder so it is valid JSON too.
function AB.Emit(kind, payload)
  local ok, err = pcall(emitRaw, kind, payload)
  if not ok then pcall(emitRaw, "error", { where = "emit", kind = kind, msg = tostring(err) }) end
end

local function loc(id)
  local ok, l = pcall(GetLocation, { Id = id })
  if ok and l ~= nil then return l.X, l.Y end
  return nil, nil
end

local function round1(x) if x == nil then return nil end return math.floor(x * 10 + 0.5) / 10 end
local function now() return _worldTime or 0 end
local function ageOf(t) return math.floor((now() - t) * 100 + 0.5) / 100 end
local function liveId(id)
  return id ~= nil and IdExists ~= nil and IdExists({ Id = id }) == true
end

local function cameraIds(ids)
  if type(ids) == "number" then return { ids } end
  if type(ids) ~= "table" then return nil end
  local copy = {}
  for _, id in ipairs(ids) do
    if type(id) == "number" then copy[#copy + 1] = id end
  end
  return copy
end

local function cameraPoints(request)
  local ids = request.Ids or cameraIds(request.Id) or {}
  local points = {}
  for _, id in ipairs(ids) do
    local ok, exists = pcall(liveId, id)
    if ok and exists then
      local located, x, y = pcall(loc, id)
      if located and type(x) == "number" and type(y) == "number" then
        points[#points + 1] = { id = id, x = x, y = y }
      end
    end
  end
  return points
end

local function cameraQuery(fn, expectedType)
  if type(fn) ~= "function" then return nil end
  local ok, value = pcall(fn, {})
  if ok and type(value) == expectedType then return value end
end

local function isHouseMap(map)
  return type(map) == "string" and (map == "RoomPreRun" or map:sub(1, 9) == "DeathArea")
end

local function cameraRoom(run)
  local okMap, map = pcall(GetMapName, {})
  if okMap and isHouseMap(map) then return CurrentDeathAreaRoom end
  return run and run.CurrentRoom
end

local function cameraSnapshot(run)
  local room = cameraRoom(run)
  local camera = {
    zoom = cameraQuery(GetCameraZoom, "number"),
    dynamicZoom = cameraQuery(GetCameraDynamicZoom, "number"),
    trackingPlayer = cameraQuery(IsCameraTrackingPlayer, "boolean"),
    heroId = run.Hero.ObjectId, width = ScreenWidth, height = ScreenHeight,
    time = now(),
  }
  if room then
    camera.room = {
      zoomFraction = room.ZoomFraction, cameraWalls = room.CameraWalls,
      clampIds = cameraIds(room.CameraClamps), softClamp = room.SoftClamp,
      ignoreClamps = room.IgnoreClamps,
    }
  end
  local trace = AB.CameraTrace
  if trace and trace.room == room and trace.run == run then
    camera.lock, camera.pan, camera.position = trace.lock, trace.pan, trace.position
    local request = trace[trace.position or ""]
    if request then camera.targets = cameraPoints(request) end
    camera.zoomRequest = trace.zoomRequest
    camera.clamp, camera.softClamp, camera.walls = trace.clamp, trace.softClamp, trace.walls
  end
  return camera
end

-- The engine's rule for a camera that follows a point past its clamps
-- (Camera::ApplyClamp in the macOS build; handoff 166). Two points span a
-- rectangle, drawn in by half a view. More form a polygon in listed order.
local function clampCentre(x, y, points, soft, halfWidth, halfHeight)
  local px, py
  if #points == 2 then
    local a, b = points[1], points[2]
    local left, right = math.min(a.x, b.x), math.max(a.x, b.x)
    local top, bottom = math.min(a.y, b.y), math.max(a.y, b.y)
    if left == right or top == bottom then return x, y end
    -- In this order: a region smaller than the picture gives its far side.
    px = math.min(math.max(x, left + halfWidth), right - halfWidth)
    py = math.min(math.max(y, top + halfHeight), bottom - halfHeight)
  else
    local inside, best = false, math.huge
    for i, a in ipairs(points) do
      local b = points[i % #points + 1]
      if (a.y >= y) ~= (b.y >= y) and x < (b.x - a.x) * (y - a.y) / (b.y - a.y) + a.x then
        inside = not inside
      end
      local dx, dy = b.x - a.x, b.y - a.y
      local length, along = dx * dx + dy * dy, 0
      if length > 0 then
        along = math.min(1, math.max(0, ((x - a.x) * dx + (y - a.y) * dy) / length))
      end
      local nx, ny = a.x + along * dx, a.y + along * dy
      local gap = (nx - x) ^ 2 + (ny - y) ^ 2
      if gap < best then px, py, best = nx, ny, gap end
    end
    if inside then return x, y end
  end
  if soft <= 0 then return px, py end
  return x + soft * (px - x), y + soft * (py - y)
end

-- Where the picture is, in world units: its centre and half size, nothing
-- else. The engine has no call that reports the centre, so it is worked out
-- from the game's own camera requests. nil while the camera is moving to a
-- target, or when any part is unknown: never a guess.
local function cameraView(run)
  local trace, room = AB.CameraTrace, cameraRoom(run)
  if not trace or trace.room ~= room or trace.run ~= run then return nil end
  local position = trace.position
  if position ~= "lock" and position ~= "pan" then return nil end
  local request, clamp = trace[position], trace.clamp
  local ids = request.Ids or { request.Id }
  if #ids ~= 1 or (request.OffsetX or 0) ~= 0 or (request.OffsetY or 0) ~= 0
    or not (now() >= request.time + (request.Duration or 0.3)) then return nil end
  -- A pan to anything but the hero can leave the camera where that was.
  if ids[1] ~= run.Hero.ObjectId and (position == "pan" or not liveId(ids[1])) then return nil end
  if not clamp or clamp.command ~= "SetCameraClamp" or not clamp.points or #clamp.points < 2
    or #clamp.points ~= #(clamp.Ids or {}) then return nil end
  local zoom, x, y = cameraQuery(GetCameraZoom, "number"), loc(ids[1])
  if not (zoom and zoom > 0 and x and y and ScreenWidth and ScreenHeight) then return nil end
  local halfWidth, halfHeight = math.floor(ScreenWidth / zoom) * 0.5, math.floor(ScreenHeight / zoom) * 0.5
  local cx, cy = clampCentre(x, y, clamp.points, (trace.softClamp or clamp).SoftClamp or 0, halfWidth, halfHeight)
  local view = { x = round1(cx), y = round1(cy), halfWidth = halfWidth, halfHeight = halfHeight }
  trace.view = view
  return view
end

-- SpawnUnit starts the configured activation presentation before the enemy
-- finishes activating (RoomEvents.lua HandleNextSpawn, RoomManager.lua
-- OnActivationFinished). Only these ActivateFx assets draw a ground rune
-- (Game/Units/Enemies.sjson). They share 60 frames at 30 fps (Animations/Fx.sjson).
local SpawnRuneFx = {
  EnemySummonRune = true, EnemySummonRuneSmall = true,
  EnemySummonRuneMedium = true, EnemySummonRuneExtraLarge = true,
}
local SpawnRuneDuration = 2.0
AB.PendingSpawns = AB.PendingSpawns or {}

local function prunePendingSpawns()
  for id, spawn in pairs(AB.PendingSpawns) do
    local e = ActiveEnemies and ActiveEnemies[id]
    if not liveId(id) or (e and (e.IsDead or e.ActivationFinished))
      or (not e and now() - spawn.startedAt > SpawnRuneDuration) then
      AB.PendingSpawns[id] = nil
    end
  end
end

local function observePendingSpawn(spawn, id, name, x, y, spawns, info)
  local rune = SpawnRuneFx[spawn.fx] == true
  local reason = rune and "rune_elapsed" or "unsupported_fx"
  -- The forked Brimstone's drawn burrow is a cue even before its health
  -- display appears. The pose supplies no targetable enemy or elite details.
  local ok, pose = pcall(GetAnimationName, { Id = id })
  if ok and pose == "HeavyRangedForkedBurrow" then
    if spawn.cue ~= "burrow" then spawn.seenAt = now() end
    reason = "burrow"
  elseif rune and now() - spawn.startedAt < SpawnRuneDuration then
    spawn.seenAt = spawn.startedAt
    reason = "rune"
  end
  if reason == "rune" or reason == "burrow" then
    spawn.cue = reason
    spawns[#spawns + 1] = { id = id, x = round1(x), y = round1(y), age = ageOf(spawn.seenAt) }
  else
    spawn.cue = nil
  end
  info.spawning = info.spawning or {}
  info.spawning[#info.spawning + 1] = { id = id, name = name, fx = spawn.fx, reason = reason,
                                     x = round1(x), y = round1(y) }
end

local GroundWarningWeapons = {
  HarpyLightning = "HarpyLightning",
  HarpyLightningCone = "HarpyLightning",
  HarpyLightningConeRage = "HarpyLightning",
  HarpyLightningChase = "HarpyLightningAlecto",
  HarpyLightningChaseRage = "HarpyLightningAlecto",
  SummonAlectoLightningChase = "HarpyLightningAlecto",
  HarpyLightningLine = "HarpyLightningTisiphone",
  HarpyLightningCardinal = "HarpyLightningTisiphone",
  SummonTisiphoneBombingRun = "HarpyLightningTisiphone",
  -- This single lob has an engine reticle and an auto-adjusted destination.
  -- The spread volley has no one-to-one mapping from request to decal.
  GrenadierWeapon = "GrenadierWeapon",
  -- The Hydra's falling rocks: a stationary BlastWarningDecal from spawn, at
  -- a target made for each rock (EnemyProjectiles.sjson:1469, EnemyAI.lua:2628).
  -- Logging only: the policy view drops this kind (handoff 204).
  HydraSlamRockFallScattered = "HydraSlamRockFall",
  HydraSlamRockFallScattered2 = "HydraSlamRockFall",
  HydraSlamRockFallScatteredFrenzy = "HydraSlamRockFall",
}
-- The weapon distinguishes the passive from Wrath, which shares several bolts.
-- Zeus and Dionysus spawn away from the requested point. Their targets are
-- useful for calibration but do not locate a mark.
local TheseusWarnings = {
  TheseusZeusUpgradePassive = { projectile = "TheseusLightningBolt", fuse = 0.75, scattered = true },
  TheseusPoseidonUpgradePassive = { projectile = "TheseusPoseidonBoltPassive", fuse = 0.75 },
  TheseusAphroditeUpgradePassive = { projectile = "TheseusAphroditeBoltPassive", fuse = 0.75 },
  TheseusAthenaUpgradePassive = { projectile = "TheseusAthenaBolt", fuse = 0.75 },
  TheseusArtemisUpgradePassive = { projectile = "TheseusArtemisBolt", fuse = 1.0 },
  TheseusAresUpgradePassive = { projectile = "TheseusAresBoltPassive", fuse = 1.0 },
  TheseusDionysusUpgradePassive = { projectile = "TheseusDionysusBolt", fuse = 1.5, scattered = true },
  TheseusDemeterUpgradePassive = { projectile = "TheseusDemeterBolt", fuse = 1.5 },
}
for weapon in pairs(TheseusWarnings) do GroundWarningWeapons[weapon] = weapon end
-- The three lightning types and the Hydra's rocks have a visible floor graphic
-- from spawn, stationary and with the same fuse (EnemyProjectiles.sjson:6983-7093, 1469).
local GroundWarningFuse = 0.75
-- The Bother's bomb (handoff 306). Its marker lies where the lob comes down: on
-- the line of the launch, the barrel's length beyond the distance to the target
-- (EnemyWeapons.sjson, GrenadierWeapon). All 69 recorded bombs ended within 14
-- units of that. The row goes with the bomb's end; should that event be missed,
-- the time of the lob ends it (60 degrees from 101 up, gravity 1000).
-- (Of a pair thrown from 2,000 units off one ended 40 to 90 units from its own
-- marker and nearer to the other's: the time decides between them, handoff 325.)
local BotherBarrel, BotherEndSlack, BotherTimeSlack, BotherNotice = 55, 90, 0.04, 0.06
local GroundWarningQueueLimit = 8
-- Kept on AB so handlers always use the current room's queues.
local function resetGroundWarnings(room)
  local previous = AB.GroundWarnings
  local state = { room = room, pending = {}, drawn = {}, diagnostics = {}, impacts = {} }
  if previous then
    for source, counts in pairs(previous.diagnostics) do
      local queue = previous.pending[source]
      local dropped = queue and #queue or 0
      if room == previous.room then dropped = dropped + (counts.droppedByReset or 0) end
      if dropped > 0 then state.diagnostics[source] = { droppedByReset = dropped } end
    end
  end
  AB.GroundWarnings = state
  return state
end

local function groundWarningState()
  local room = CurrentRun and CurrentRun.CurrentRoom
  local state = AB.GroundWarnings
  if not state or state.room ~= room then return resetGroundWarnings(room) end
  state.impacts = state.impacts or {}  -- a table left by an older bridge
  return state
end

local function countGroundWarning(state, source, stage)
  local counts = state.diagnostics[source] or {}
  counts[stage] = (counts[stage] or 0) + 1
  state.diagnostics[source] = counts
end

local function groundWarnings()
  local time, state = now(), groundWarningState()
  local rows, keep = {}, {}
  for _, warning in ipairs(state.drawn) do
    local age = time - warning.drawn
    local timeout = warning.lasts or GroundWarningFuse
    if age >= 0 and age < timeout then
      keep[#keep + 1] = warning
      -- No radii: the drawn decal's on-screen size is not yet mapped to the
      -- damage footprint, so it counts as hidden until the live check (rule 5).
      if warning.published then
        local row = { kind = warning.kind, age = math.floor(age * 100 + 0.5) / 100 }
        local god = TheseusWarnings[warning.kind]
        if not god or not god.scattered then
          row.x, row.y = round1(warning.ringX or warning.x), round1(warning.ringY or warning.y)
        end
        if god then
          row.targetX, row.targetY = round1(warning.x), round1(warning.y)
          row.volley, row.owner, row.launchTime = warning.volley, warning.owner, warning.drawn
        end
        rows[#rows + 1] = row
      end
    end
  end
  state.drawn = keep
  local impacts = {}
  for _, impact in ipairs(state.impacts) do
    if impact.time <= time and time - impact.time < 1 then impacts[#impacts + 1] = impact end
  end
  state.impacts = impacts
  return rows, state.diagnostics, #impacts > 0 and impacts or nil
end

-- These map types spawn with the full graphic (Game/Obstacles/Gameplay.sjson).
-- Only the presentation calls change a fountain between full and empty.
local FountainKinds = {
  HealthFountain = "fountain", HealthFountainAsphodel = "fountain",
  HealthFountainElysium = "fountain", HealthFountainStyx = "fountain",
  PoisonCureFountainStyx = "curePool",
}
local FountainGraphics = {
  HealthFountainEmpty = false, HealthFountainEmptyAsphodel = false,
  HealthFountainEmptyElysium = false, HealthFountainEmptyStyx = false,
  HealthFountainFull = true, HealthFountainFullAsphodel = true,
  HealthFountainFullElysium = true, HealthFountainFullStyx = true,
  PoisonCureFountainEmpty = false, PoisonCureFountainFull = true,
}
-- Game/Units/Enemies.sjson: invisible tiles and units with no body graphic.
local UndrawnUnits = {
  LavaTile = true, LavaTileTriangle01 = true, LavaTileTriangle02 = true,
  HarpySupportUnit = true, PassiveRoomWeapon = true,
  ZeusUpgradeRoomWeapon = true, PoseidonUpgradeRoomWeapon = true,
  AthenaUpgradeRoomWeapon = true, AphroditeUpgradeRoomWeapon = true,
  ArtemisUpgradeRoomWeapon = true, AresUpgradeRoomWeapon = true,
  DionysusUpgradeRoomWeapon = true, DemeterUpgradeRoomWeapon = true,
}

local function ceil(x) if x == nil then return nil end return math.ceil(x) end
local function frac2(a, b)
  if a == nil or b == nil or b <= 0 then return nil end
  return math.floor(a / b * 100 + 0.5) / 100
end
local function angle(id)
  local ok, a = pcall(GetAngle, { Id = id })
  if ok and type(a) == "number" then return round1(a) end
  return nil
end

-- Same inset as the magma landing: 960 by 540 at unit zoom, pulled in so
-- camera lag cannot mark an off-screen trap as something the player saw. It
-- lies round the centre of the picture. While that is unknown a point must be
-- near the hero and inside the last picture known in this room.
-- agent/macro/styx.py has the same two numbers (PICTURE_HALF).
local PictureHalfWidth, PictureHalfHeight = 800, 400
-- Launches checked against recorded footage (handoff 304). Other cues,
-- including the Splitters' pops, use the original inset.
local WideLaunchUnits = { SplitShotUnit = true, SplitShotUnitElite = true }
local function inPicture(x, y, view)
  return math.abs(x - view.x) <= math.min(PictureHalfWidth, view.halfWidth - 100)
    and math.abs(y - view.y) <= math.min(PictureHalfHeight, view.halfHeight - 115)
end

local function inLaunchPicture(x, y, view)
  -- Same HUD insets and upper limit as the Splitters' wind-up in Python.
  local wide, high = view.halfWidth, view.halfHeight
  local dx, dy = x - view.x, y - view.y
  return dx >= -wide + math.max(100, 2 * wide * (160 / 1920)) and dx <= wide - 100
    and dy >= -math.min(450, high - 115) and dy <= high - math.max(115, 2 * high * (110 / 1080))
end

local function cueOnScreen(x, y, launchUnit)
  local run = CurrentRun
  local hero = run and run.Hero
  if hero == nil or type(x) ~= "number" or type(y) ~= "number" then return false end
  local known, view = pcall(cameraView, run)
  if known and view then
    if WideLaunchUnits[launchUnit] then return inLaunchPicture(x, y, view) end
    return inPicture(x, y, view)
  end
  local hx, hy = loc(hero.ObjectId)
  if hx == nil or hy == nil or math.abs(x - hx) > PictureHalfWidth or math.abs(y - hy) > PictureHalfHeight then return false end
  local trace = AB.CameraTrace
  if not (trace and trace.run == run and trace.room == cameraRoom(run) and trace.view) then return true end
  return inPicture(x, y, trace.view)
end

local function aimedTrap(name)
  return name == "ArcherTrap" or name == "PhalanxTrap" or name == "PhalanxTrapPassive"
end

-- Each section reads one part of the screen. Sections run under pcall, so a
-- failure in one (an engine call with an unexpected shape) only drops that
-- section and is reported in obs.errors.
-- Citations: docs/game_state_reference.md (task 002).
local Sections = {}

-- Hero: everything here is printed or drawn on the HUD (section 1 of the ref).
-- Reward bookkeeping stays local to the bridge and out of the save.
local encounterIds = setmetatable({}, { __mode = "k" })
local endedEncounters = setmetatable({}, { __mode = "k" })
local encounterSequence = 0
local lastEnding

local function activeEncounter(room)
  if not room then return nil end
  if room.StartedChallengeEncounter and room.ChallengeEncounter then return room.ChallengeEncounter end
  return room.Encounter
end

local function encounterId(encounter)
  if not encounter then return nil end
  if not encounterIds[encounter] then
    encounterSequence = encounterSequence + 1
    encounterIds[encounter] = encounterSequence
  end
  return encounterIds[encounter]
end

local function hasRequiredEnemies()
  for _, enemy in pairs(RequiredKillEnemies or {}) do
    if not enemy.IsDead then return true end
  end
  return false
end

local function endEncounter(encounter, outcome)
  if encounter and not endedEncounters[encounter] then
    endedEncounters[encounter] = true
    lastEnding = { id = encounterId(encounter), outcome = outcome, frame = AB.Frame }
  end
end

local heroDamageTotal, neutralDamageTotal, reviveTotal, lastReviveTotal = 0, 0, 0, 0
local enemyDeaths = {}

function Sections.hero(obs, info, run)
  local hero = run.Hero
  local hx, hy = loc(hero.ObjectId)
  local h = { x = round1(hx), y = round1(hy), angle = angle(hero.ObjectId),
              hp = ceil(hero.Health), maxHp = ceil(hero.MaxHealth),
              dead = hero.IsDead == true, money = run.Money }
  if hero.LastStands ~= nil then h.lastStands = TableLength(hero.LastStands) end
  local okA, ammo = pcall(GetWeaponProperty, { Id = hero.ObjectId, WeaponName = "RangedWeapon", Property = "Ammo" })
  local okM, maxAmmo = pcall(GetWeaponMaxAmmo, { Id = hero.ObjectId, WeaponName = "RangedWeapon" })
  if okA then h.castAmmo = ammo end
  if okM then h.castAmmoMax = maxAmmo end
  -- The rail's rounds are drawn beside Zagreus (UpdateGunUI, UIScripts.lua).
  if ScreenAnchors ~= nil and ScreenAnchors.GunUI ~= nil then
    local okG, rounds = pcall(GetWeaponProperty, { Id = hero.ObjectId, WeaponName = "GunWeapon", Property = "Ammo" })
    if okG then h.gunAmmo = rounds end
  end
  -- The call gauge is drawn as pips; raw points are hidden.
  if hero.SuperCost ~= nil and hero.SuperCost > 0 and hero.SuperMeter ~= nil and IsSuperValid ~= nil and IsSuperValid() then
    h.callPips = math.floor(hero.SuperMeter / hero.SuperCost)
    h.callPipPartial = frac2(hero.SuperMeter % hero.SuperCost, hero.SuperCost)
    info.superMeter = hero.SuperMeter
  end
  local anchors = ScreenAnchors or {}
  h.lava = not hero.IsDead and anchors.LavaVignette ~= nil
  h.poisoned = not hero.IsDead and anchors.PoisonVignette ~= nil
  h.petrified = not hero.IsDead and AB.Petrified == hero
  h.targeted = not hero.IsDead and AB.HeroTargeted(hero)
  if GetEquippedWeapon ~= nil then h.weapon = GetEquippedWeapon() end
  local traits = {}
  -- RemoveTraitData leaves a hole in this table (RemoveValue sets it to nil),
  -- and ipairs would stop there: one boon left on the tray after a swap.
  local keys = {}
  for key in pairs(hero.Traits or {}) do
    if type(key) == "number" then keys[#keys + 1] = key end
  end
  table.sort(keys)
  for _, key in ipairs(keys) do
    local t = hero.Traits[key]
    if not t.Hidden then  -- hidden traits never appear on the tray
      traits[#traits + 1] = { name = t.Name, rarity = t.Rarity, slot = t.Slot, god = t.God }
    end
  end
  h.traits = traits
  obs.hud = ShowingCombatUI == true
  if not obs.hud then
    -- HUD auto-hidden: its numbers and the boon tray are not on screen.
    for _, k in ipairs({ "hp", "maxHp", "money", "lastStands", "castAmmo", "castAmmoMax", "gunAmmo",
                         "callPips", "callPipPartial", "traits" }) do h[k] = nil end
  end
  obs.hero = h
  info.hero = { onLava = hero.OnLava == true }
  info.heroHealth = hero.Health
  info.heroMaxHealth = hero.MaxHealth
end

-- Room: name and biome are shown on doors/the boon list; combat state is
-- visible as live enemies and dark doors (section 4).
function Sections.room(obs, info, run)
  local room = run.CurrentRoom
  if room == nil then return end
  local r = { name = room.Name, biome = room.RoomSetName, exitsUnlocked = room.ExitsUnlocked == true }
  if GetRunDepth ~= nil then r.depth = GetRunDepth(run) end
  if IsCombatEncounterActive ~= nil then r.combat = IsCombatEncounterActive(run) == true end
  obs.room = r
  -- Hidden: future spawns.
  if room.Encounter ~= nil then info.remainingSpawns = room.Encounter.RemainingSpawns end
  local encounter = activeEncounter(room)
  info.encounterId = encounterId(encounter)
  info.requiredEnemies = hasRequiredEnemies()
  -- Timed encounters can clean up required enemies after EndEncounterEffects.
  if encounter and encounter.Completed and encounter.EncounterType ~= "NonCombat"
      and not run.Hero.IsDead and not info.requiredEnemies then
    endEncounter(encounter, "cleared")
  end
  info.encounterEnding = lastEnding
end

local function stadiumSpear(obs, room)
  local graphic = "TheseusSpearReturnPoint"
  local hero = obs.hero or {}
  local zoom = cameraQuery(GetCameraZoom, "number")
  local tracked = cameraQuery(IsCameraTrackingPlayer, "boolean")
  -- In the stadium the game uses LockCamera on Zagreus. The native tracking
  -- flag remains false. Reuse the settled hero-anchor check used in shops.
  local anchor, trace = AB.WareCamera, AB.CameraTrace
  local locked = anchor and anchor.room == room and now() >= anchor.settledAt
    and trace and trace.position == "lock"
  if type(GetIdsByType) ~= "function" or type(GetAnimationName) ~= "function"
    or not hero.x or not hero.y or hero.dead or not zoom or zoom <= 0
    or not (tracked or locked) then return end
  -- The lodged spear is a rendered obstacle. Use a conservative central
  -- inset while the camera tracks the hero, allowing for tracking lag.
  local scale = math.max(1, zoom)
  for _, id in pairs(GetIdsByType({ Name = graphic }) or {}) do
    if liveId(id) and GetAnimationName({ Id = id }) == graphic then
      local x, y = loc(id)
      if x and y and math.abs(x - hero.x) <= 480 / scale and math.abs(y - hero.y) <= 240 / scale then
        return { x = round1(x), y = round1(y) }
      end
    end
  end
end

-- A friendly character met in a run (Sisyphus, Eurydice, Patroclus). The
-- NPCs group alone is not enough: the Elysium bosses Theseus2 and Minotaur2
-- end with Groups = { "NPCs" } (a later duplicate key in EnemyData.lua) and
-- must stay enemies (review 028).
local function isRunCharacter(e)
  return e.Groups ~= nil and Contains(e.Groups, "NPCs") and not (e.IsBoss or e.UseBossHealthBar)
    and not Contains(e.Groups, "RequiredKillEnemies")
end

local function rewardEnemy(e, allied)
  local name = tostring(e.Name)
  return not UndrawnUnits[name] and not allied[name] and not isRunCharacter(e)
    and not e.ToggleTrap and name ~= "DartTrapEmitter"
    and not e.HideHealthBar and name:sub(1, 9) ~= "Breakable"
end

-- Enemies and traps (section 2). Health is exported the way the bar draws it.
function Sections.units(obs, info, run)
  local enemies, traps, breakables, spawns = {}, {}, {}, {}
  prunePendingSpawns()
  AB.VisibleAttackers = {}  -- ids listed below: the only units whose attacks count
  local allied = HeroData and HeroData.DefaultHero and HeroData.DefaultHero.HeroAlliedUnits or {}
  local exact = {}
  for id, e in pairs(ActiveEnemies or {}) do
    if not e.IsDead and not UndrawnUnits[e.Name] then
      if rewardEnemy(e, allied) then
        exact[#exact + 1] = { id = id, hp = e.Health, armor = e.HealthBuffer,
                             phase = e.CurrentPhase, charmed = e.Charmed and true or nil }
      end
      local ex, ey = loc(id)
      if ex ~= nil then
        local name = tostring(e.Name)
        local spawn = AB.PendingSpawns[id]
        if e.IsInvisible and name == "Hades" then AB.UncoveredPoses[e] = { hidden = now() } end
        if e.IsInvisible or AB.FadingIn(e) then
          if spawn then spawn.cue = nil end
          AB.UnitCues[e], AB.TargetMarkers[e] = nil, nil
          AB.ClearBeam(e)
          -- Faded to alpha 0 (EnemyInvisibility, EnemyAI.lua:3644-3662), e.g.
          -- Hades in phase 1: not on screen, so position is reward/log only.
          info.invisibleEnemies = info.invisibleEnemies or {}
          info.invisibleEnemies[#info.invisibleEnemies + 1] = { id = id, name = name, x = round1(ex), y = round1(ey) }
        elseif isRunCharacter(e) then
          -- Characters go out only as obs.npcs (position and prompt): the
          -- unit name can reveal one the game still shows as "? ? ?" (review).
        elseif e.ToggleTrap or name == "DartTrapEmitter" then
          local row = { id = id, name = name, x = round1(ex), y = round1(ey),
                        disabled = (e.AIDisabled or e.DisableAIWhenReady) == true }
          -- Facing and the pre-attack are drawn only while the statue is on
          -- screen. An off-screen launch is not a fire the player saw, so it
          -- is not stored for firedAgo either.
          if aimedTrap(name) then
            if cueOnScreen(ex, ey) then
              row.firedAgo = AB.FiredAgo(id)
              local facing = angle(id)
              if facing ~= nil then row.angle = facing end
              local windup = AB.Windup(e)
              -- The engine can change the graphic without a Lua SetAnimation.
              -- Export the tell only while that graphic is still the one drawn.
              local okG, graphic = pcall(GetAnimationName, { Id = id })
              if windup and okG and graphic == windup.name then row.windup = windup end
              AB.VisibleAttackers[id] = true
            end
          else
            row.firedAgo = AB.FiredAgo(id)
            AB.VisibleAttackers[id] = true
          end
          traps[#traps + 1] = row
        elseif e.HideHealthBar or name:sub(1, 9) == "Breakable" then
          breakables[#breakables + 1] = { id = id, x = round1(ex), y = round1(ey), name = name,
                                          fusing = AB.Fusing(e) }
        elseif spawn and not e.Charmed and not allied[name] then
          observePendingSpawn(spawn, id, name, ex, ey, spawns, info)
        elseif not e.Charmed and not allied[name] then
          local u = { id = id, name = name, x = round1(ex), y = round1(ey), angle = angle(id),
                      boss = (e.IsBoss or e.UseBossHealthBar) == true }
          -- Walls and pits are visible on screen; HasLineOfSight is an engine
          -- call no script uses, so its shape is unverified: keep the field
          -- only if it returns a boolean.
          if HasLineOfSight ~= nil then
            local okL, los = pcall(HasLineOfSight, { Id = run.Hero.ObjectId, DestinationId = id })
            if okL and type(los) == "boolean" then u.los = los end
          end
          if u.boss then
            u.hpFrac = frac2(e.Health, e.MaxHealth)
          elseif e.HitShields ~= nil and e.HitShields > 0 then
            u.hpFrac = 1
            u.shields = e.HitShields
          elseif e.HealthBuffer ~= nil and e.HealthBuffer > 0 then
            u.armorFrac = frac2(e.HealthBuffer, e.MaxHealthBuffer)
          else
            u.hpFrac = frac2(e.Health, e.MaxHealth)
          end
          if e.IsElite then
            u.elite = true
            local attrs = {}
            for _, a in ipairs(e.EliteAttributes or {}) do attrs[#attrs + 1] = a end
            u.eliteAttrs = attrs
          end
          u.firedAgo = AB.FiredAgo(id)
          local beamTime = AB.BeamFired[e]
          if beamTime and now() - beamTime <= 0.15 then u.beamFiredAgo = ageOf(beamTime) end
          local uncovered = AB.UncoveredWindup(e)  -- always asked: its first look decides
          u.windup = AB.Windup(e) or uncovered
          if obs.room and obs.room.name == "C_Boss01" and obs.room.combat and name == "Minotaur"
            and type(GetAnimationName) == "function" then
            local ok, graphic = pcall(GetAnimationName, { Id = id })
            if ok and graphic == "MinotaurAttackSwings_AirLoop" then u.leaping = true end
          end
          local anchors = EnemyHealthDisplayAnchors or {}
          local pips = 0
          if liveId(anchors[id]) then
            for _, pip in pairs(anchors[id.."storedAmmo"] or {}) do
              if liveId(pip.Id) then pips = pips + 1 end
            end
          end
          if pips > 0 then u.storedAmmo = pips end
          AB.VisibleAttackers[id] = true
          enemies[#enemies + 1] = u
        end
      end
    end
  end
  for id, o in pairs(MapState and MapState.ActiveObstacles or {}) do
    if not (ActiveEnemies and ActiveEnemies[id]) and o.HideHealthBar and o.MaxHealth
      and o.MaxHealth > 0 and not o.IsDead and not o.IsInvisible and liveId(id) then
      local x, y = loc(id)
      if x ~= nil then
        breakables[#breakables + 1] = { id = id, x = round1(x), y = round1(y), name = o.Name }
      end
    end
  end
  -- Not the drawn segment. HeavyRangedWeapon's live ray is unreadable
  -- (game_state_reference.md §3). This is the launch we saw: the crystal's
  -- current position, the bearing to the hero at that instant, and when it
  -- fired. TotalFuse is 2.5 s (EnemyProjectiles.sjson). The policy turns it
  -- at 16 degrees per second and stops it on the first wall.
  local beams, seen = {}, {}
  for _, u in ipairs(enemies) do
    local e = ActiveEnemies and ActiveEnemies[u.id]
    local beam = e and AB.Brimstones[e]
    if beam then
      seen[e] = true
      local age = now() - beam.t
      if age > 2.5 then
        AB.Brimstones[e] = nil
      else
        beams[#beams + 1] = {
          id = u.id, est = true, x = u.x, y = u.y,
          estBearing = round1(beam.bearing), firedAt = ageOf(beam.t),
        }
      end
    end
  end
  local drop = {}
  for e in pairs(AB.Brimstones) do
    if not seen[e] then drop[#drop + 1] = e end
  end
  for _, e in ipairs(drop) do AB.Brimstones[e] = nil end
  if #beams > 0 then obs.beams = beams end
  obs.enemies, obs.traps, obs.breakables, obs.spawns = enemies, traps, breakables, spawns
  -- Shot rows carry the shooter's pose, not a verified projectile path, and can
  -- come from units with no drawn cue (review 016): logging only, never obs.
  info.shots = AB.RecentShots()
  info.enemyHealth = exact  -- hidden exact values, reward only
end

function Sections.interactables(obs)
  local items = {}
  obs.interactables = items
  local prompts = ScreenAnchors and ScreenAnchors.UsePrompts or {}
  for id, o in pairs(MapState and MapState.ActiveObstacles or {}) do
    local kind = FountainKinds[o.Name]
    if kind and not o.IsDead and not o.IsInvisible and liveId(id) then
      local x, y = loc(id)
      if x ~= nil then
        items[#items + 1] = { id = id, kind = kind, name = o.Name, x = round1(x), y = round1(y),
                              ready = AB.FountainReady[id] ~= false, usePrompt = liveId(prompts[id]) }
      end
    end
  end
end

-- RoomManager draws the locked and unlocked Well on the challenge base. The
-- unlocking plays for 27 frames and then becomes a loop of its own (Fx.sjson).
local WellReady = { WellShopLocked = false, WellShopRelock = false, WellShopUnlocked = true, WellShopUnlockedLoop = true }
function Sections.well(obs, info, run)
  local room = run.CurrentRoom
  local well = room and room.WellShop
  local id = well and well.ObjectId
  if obs.screen == "InGameUI" and #obs.screens == 0 and liveId(id) then
    local x, y = loc(id)
    local prompts = (ScreenAnchors or {}).UsePrompts or {}
    local prompt = liveId(prompts[id])
    local view = not prompt and cameraView(run)
    if x ~= nil and y ~= nil and (prompt or (view and inPicture(x, y, view))) then
      local ok, graphic = pcall(GetAnimationName, { Id = id })
      local ready = WellReady[ok and graphic or ""]
      if ready ~= nil then
        local unique = prompt
        for target, promptId in pairs(prompts) do
          if target ~= id and liveId(promptId) then unique = false end
        end
        obs.well = { id = id, x = round1(x), y = round1(y), ready = ready,
                     usePrompt = prompt, promptTarget = unique }
      end
    end
  end

  if (obs.screen ~= "InGameUI" and obs.screen ~= "Store")
    or #obs.screens ~= 1 or obs.screens[1] ~= "Store" then return end
  local screen = room and room.Store and room.Store.Screen
  if not (screen and screen.KeepOpen and screen.Components) then return end
  local components = screen.Components
  local close = components.CloseButton
  if not (close and liveId(close.Id)) then return end
  local cx, cy = loc(close.Id)
  local menu = { id = close.Id, x = round1(cx), y = round1(cy), rows = {} }
  -- The outlined empty slots are present even after a purchase destroys its
  -- label and button. Read only the live components, never StoreOptions.
  for index = 1, 3 do
    local slot = components["ItemBackingSoldOut" .. index]
    local button = components["PurchaseButton" .. index]
    local title = components["PurchaseButtonTitle" .. index]
    if button and liveId(button.Id) then
      local data = button.Data
      if title and liveId(title.Id) and data and type(data.Cost) == "number"
        and button.OnPressedFunctionName == "HandleStorePurchase" then
        local x, y = loc(button.Id)
        if x ~= nil and y ~= nil then
          local health = data.HealthCost ~= nil
          local greyed
          if health then
            greyed = run.Hero.Health <= data.HealthCost
          else
            greyed = run.Money == nil or run.Money < data.Cost
          end
          menu.rows[#menu.rows + 1] = {
            id = button.Id, index = index, name = data.Name, x = round1(x), y = round1(y),
            cost = health and data.HealthCost or data.Cost, currency = health and "health" or "obols",
            greyed = greyed, soldOut = false,
            healAmount = data.Name == "HealDropRange" and data.TooltipHeal or nil,
          }
        end
      end
    elseif slot and liveId(slot.Id) then
      menu.rows[#menu.rows + 1] = { index = index, soldOut = true }
    end
  end
  if obs.hud and type(GetAnimationName) == "function" then
    -- UIScripts.UpdateLifePips draws this icon for an empty Death Defiance.
    for _, id in pairs((ScreenAnchors or {}).LifePipIds or {}) do
      if liveId(id) and GetAnimationName({ Id = id }) == "ExtraLifeEmpty" then
        menu.spentDefiance = true
        break
      end
    end
  end
  obs.wellShop = menu
end

-- Exit doors: position always; the reward only once the icon is lit (section 4).
function Sections.doors(obs, info, run)
  local doors = {}
  for id, door in pairs(OfferedExitDoors or {}) do
    local dx, dy = loc(id)
    if dx ~= nil then
      local d = { id = id, x = round1(dx), y = round1(dy), lit = door.ReadyToUse == true }
      if d.lit and door.Room ~= nil then
        local room = door.Room
        local hiddenReward = HasHeroTraitValue ~= nil and HasHeroTraitValue("HiddenRoomReward")
        -- Some doors draw no icon: the way back to the Temple's hub, its last
        -- door, Hades' way out, and the stairs into a region
        -- (CreateDoorRewardPreview, RoomPresentation.lua:1574). They carry no
        -- reward here. A Chaos gate has no icon either, but it is known by its looks.
        if door.Name == "SecretDoor" then d.reward = "TrialUpgrade"
        elseif door.HideRewardPreview or room.HideRewardPreview then d.reward = nil
        elseif room.NextRoomSet ~= nil then d.reward = "BiomeExit"
        elseif hiddenReward then d.reward = "Hidden"
        elseif room.ChosenRewardType == nil then d.reward = "Story"
        else
          d.reward = room.ChosenRewardType
          d.god = room.ForceLootName
          -- A Trial door draws its two god icons from room.Encounter (RoomPresentation.lua:1614).
          local enc = room.Encounter or {}
          if room.ChosenRewardType == "Devotion" then d.gods = { enc.LootAName, enc.LootBName } end
        end
        -- The small icon beside the reward, e.g. a mini-boss skull: same order as
        -- CreateDoorPreviewIcon (RoomPresentation.lua:1677), which adds its icon
        -- last. The game clears AdditionalIcons on a reroll and on leaving, and
        -- never fills it for a hidden preview, so a live icon means it is drawn.
        local icons = door.AdditionalIcons or {}
        if not hiddenReward and liveId(icons[#icons]) then
          d.mark = (room.RewardOverrides or {}).RewardPreviewIcon or (room.Encounter or {}).RewardPreviewIcon
            or room.RewardPreviewIcon
        end
        -- The reroll prompt is drawn only when rerolls remain (UIScripts.lua:2039).
        d.reroll = door.CanBeRerolled == true and (run.NumRerolls or 0) > 0
      end
      doors[#doors + 1] = d
    end
  end
  obs.doors = doors
end

-- Store variants reuse their base pickup graphics (ConsumableData.lua:900-966).
local WareIconNames = {
  StoreRewardMetaPointDrop = "RoomRewardMetaPointDrop",
  StoreRewardLockKeyDrop = "LockKeyDrop",
  StoreRewardGemDrop = "GemDrop",
  StoreRewardConsolationDrop = "RoomRewardConsolationPrize",
}

-- Pickups lying in the room: boon/hammer/pom orbs (LootObjects,
-- RoomManager.lua:2873) and consumables such as coins and hearts (group
-- "ConsumableItems", Interactables.lua:952). Both are drawn with a label or
-- icon. "blocking" means the exit stays shut until it is collected, which the
-- game shows with the locked-door text.
function Sections.pickups(obs, info, run)
  local items = {}
  local room = run.CurrentRoom
  local stock = room and room.Store and room.Store.SpawnedStoreItems
  local storeIds = {}
  local diagnostic
  if room and (room.Store or room.ChosenRewardType == "Shop" or room.ChangeReward == "Shop"
      or room.ForcedFirstReward == "Shop" or room.ForcedReward == "Shop") then
    diagnostic = { items = {}, reward = room.ChangeReward or room.ChosenRewardType,
                   labelsAtLoad = AB.WareLabelsAtLoad }
    info.wares = diagnostic
  end
  for _, item in pairs(stock or {}) do
    local row = { id = item.ObjectId, price = "pickup_not_seen" }
    storeIds[item.ObjectId] = row
    diagnostic.items[#diagnostic.items + 1] = row
  end
  obs.wareLabels = true
  local hero = obs.hero or {}
  local function priceGate()
    local camera = AB.WareCamera
    if next(storeIds) == nil then return "no_stock" end
    if AB.ExitingWareRoom == room then return "leaving_room" end
    if type(LockCamera) ~= "function" or type(PanCamera) ~= "function" then return "camera_api_missing" end
    if not camera then return "camera_unobserved" end
    if camera.room ~= room then return "camera_other_room" end
    if not (now() >= camera.settledAt) then return "camera_settling" end
    if run.Hero.IsDead then return "hero_dead" end
    if obs.screen ~= "InGameUI" then return "world_screen_inactive" end
    if next(ActiveScreens or {}) then return "overlay_open" end
    local inputOk, allowed = pcall(IsInputAllowed, {})
    if not inputOk then return "input_query_failed" end
    if allowed ~= true then return "input_blocked_" .. type(allowed) end
    return "ready"
  end
  local gate
  if diagnostic then
    local ok, status = pcall(priceGate)
    gate = ok and status or "room_gate_query_failed"
    diagnostic.gate = gate
  end

  local function wareDetails(id, x, y, loot)
    -- BaseLoot uses a 140-unit interaction radius (Gameplay.sjson:176-207).
    -- Read the label only well inside that distance from the visible hero.
    if hero.x == nil or hero.y == nil then return "hero_location_missing" end
    if (x - hero.x)^2 + (y - hero.y)^2 > 100^2 then return "out_of_range" end
    local label = AB.WareLabels[id]
    if not liveId(id) then return "pickup_id_not_live" end
    if not label then return "label_missing" end
    if label.room ~= room then return "label_other_room" end
    if loot and loot ~= label.object then return "label_object_mismatch" end
    if label.object.Purchased then return "purchased" end
    if label.object.HealthCost then return "health_cost" end
    local kind = label.object.Name
    if not kind then return "icon_missing" end
    if kind == "BlindBoxLoot" then kind = "ware" end
    local prompts = (ScreenAnchors or {}).UsePrompts or {}
    local promptId = prompts[id]
    local promptOk, prompt = pcall(liveId, promptId)
    local promptStatus = "drawn"
    if not promptOk then promptStatus = "query_failed"
    elseif not promptId then promptStatus = "anchor_missing"
    elseif not prompt then promptStatus = "anchor_not_live" end
    return "shown", WareIconNames[kind] or kind, label.cost, promptOk and prompt, promptStatus
  end

  local function pickup(id, kind, name, loot)
    local ware = storeIds[id]
    local x, y = loc(id)
    if x == nil then
      if ware then ware.price = "pickup_location_missing" end
      return
    end
    local blocking = ActivatedObjects ~= nil and ActivatedObjects[id] ~= nil
    local cost, usePrompt
    if loot and loot.Purchased then
      if ware then ware.price = "purchased" end
      return
    end
    if loot and not ware and loot.Cost and loot.Cost > 0 then return end
    if ware then
      ware.price = gate
      if gate == "ready" then
        local read, status, icon, price, prompt, promptStatus = pcall(wareDetails, id, x, y, loot)
        ware.price = read and status or "detail_query_failed"
        ware.prompt = promptStatus
        if read and icon then kind, cost, usePrompt = icon, price, prompt end
      end
    end
    items[#items + 1] = { id = id, kind = kind, name = name, ware = ware and true, cost = cost, usePrompt = usePrompt,
                          x = round1(x), y = round1(y), blocking = blocking }
  end

  for id, loot in pairs(LootObjects or {}) do pickup(id, "loot", loot.Name, loot) end
  -- Dropped Bloodstones (AmmoPack, RoomManager.lua:3038) are drawn on the
  -- floor; they are marked so the agent need not walk to them after combat:
  -- the game pulls every one back to Zagreus when he leaves the room
  -- (RoomManager.lua:5002) and after 25 s (ConsumableData.lua AmmoPack).
  local ammo = {}
  local okAmmo, ammoIds = pcall(GetIdsByType, { Name = "AmmoPack" })
  if okAmmo and type(ammoIds) == "table" then
    for _, id in ipairs(ammoIds) do ammo[id] = true end
  end
  local okIds, ids = pcall(GetIds, { Name = "ConsumableItems" })
  if okIds and type(ids) == "table" then
    for _, id in ipairs(ids) do
      pickup(id, "consumable", ammo[id] and "AmmoPack" or nil)
    end
  else
    -- Keep visible loot and ware rows, but do not infer disappearance.
    obs.pickupsComplete = false
  end
  obs.pickups = items
end

-- Open screens (section 5): Lua overlays in ActiveScreens, plus the boon menu
-- buttons that are actually displayed.
function Sections.screens(obs, info, run)
  local open = {}
  for flag, v in pairs(ActiveScreens or {}) do
    if v then open[#open + 1] = tostring(flag) end
  end
  -- Persephone's talk goes on over the load of the first boat room, where
  -- ResetUI forgets that it is open (UIScripts.lua:339, RoomManager.lua:155).
  -- The drawn backdrop tells (EventPresentation.lua:1776-1819, handoff 389).
  if obs.room and obs.room.name == "Return01" and not (ActiveScreens and ActiveScreens.Dialog)
      and liveId((ScreenAnchors or {}).DialogueBackgroundId) then
    open[#open + 1] = "Dialog"
  end
  table.sort(open)
  obs.screens = open
  if obs.screen ~= "PauseScreen" and ActiveScreens and ActiveScreens.BoonMenu
    and ScreenAnchors and ScreenAnchors.ChoiceScreen then
    local screen = ScreenAnchors.ChoiceScreen
    local comps = screen.Components or {}
    local options = {}
    for i = 1, 6 do
      local key = "PurchaseButton" .. i
      local b = comps[key]
      if b ~= nil and liveId(b.Id) then
        local bx, by = loc(b.Id)
        local trait = b.Data and (b.Data.Name or b.Data.ItemName) or b.UpgradeName
        local opt = b.LootData and b.LootData.UpgradeOptions and b.LootData.UpgradeOptions[i]
        local locked = opt ~= nil and opt.Blocked == true  -- drawn greyed out (UpgradeChoice.lua:290)
        local frame = comps[key.."Frame"]
        local row = { index = i, name = trait, god = b.UpgradeName, type = b.Type,
                      rarity = b.Data and b.Data.Rarity, locked = locked, x = round1(bx), y = round1(by),
                      duo = frame ~= nil and liveId(frame.Id) and AB.DuoFrames[frame.Id] == true }
        local exchange, exchangeFrame = comps[key.."ExchangeIcon"], comps[key.."ExchangeIconFrame"]
        if b.Data and b.Data.TraitToReplace and exchange and liveId(exchange.Id)
          and exchangeFrame and liveId(exchangeFrame.Id) then
          row.replaces = { name = b.Data.TraitToReplace, rarity = b.Data.OldRarity }
        end
        if b.Type == "TransformingTrait" then row.blessing = AB.ChaosTitles[b.Id] end
        options[#options + 1] = row
      end
    end
    obs.boonMenu = { subject = screen.SubjectName, options = options }
    local reroll = comps.RerollPanel
    local label = reroll and liveId(reroll.Id) and AB.RerollLabels[reroll.Id]
    if label then
      local x, y = loc(reroll.Id)
      obs.boonMenu.reroll = { cost = label.amount, usable = label.affordable, x = round1(x), y = round1(y) }
    end
  end
end

-- The House between runs (DeathArea*, RoomPreRun). CurrentRun.CurrentRoom
-- still names the room the hero died in, so report the loaded map instead,
-- plus the exits a player walks through: the courtyard door
-- (DeathAreaSwitchRoom, DeathLoopData.lua:3951) and the new-run door
-- (UseEscapeDoor / type NewRunDoor, DeathLoopData.lua:6200, PlayerAIData.lua:184).
function Sections.house(obs, info, run)
  local okMap, map = pcall(GetMapName, {})
  if not okMap or not isHouseMap(map) then return end
  obs.room = { name = map, house = true, combat = false }
  obs.doors, obs.enemies, obs.pickups, obs.spawns = {}, {}, {}, {}
  local exits, seen = {}, {}
  for id, o in pairs(MapState and MapState.ActiveObstacles or {}) do
    local fn = o.OnUsedFunctionName
    if fn == "DeathAreaSwitchRoom" or fn == "UseEscapeDoor" then
      local x, y = loc(id)
      if x ~= nil then
        seen[id] = true
        exits[#exits + 1] = { id = id, x = round1(x), y = round1(y),
                              kind = fn == "UseEscapeDoor" and "run" or "room",
                              to = o.OnUsedFunctionArgs and o.OnUsedFunctionArgs.Name }
      end
    end
  end
  -- House rooms declare their doors per object id in the room's ObstacleData
  -- (DeathLoopData.lua), which is not always mirrored in ActiveObstacles.
  local houseRoom = CurrentDeathAreaRoom
  for id, data in pairs(houseRoom and houseRoom.ObstacleData or {}) do
    local fn = type(data) == "table" and data.OnUsedFunctionName or nil
    if (fn == "DeathAreaSwitchRoom" or fn == "UseEscapeDoor") and not seen[id] then
      local x, y = loc(id)
      if x ~= nil then
        seen[id] = true
        exits[#exits + 1] = { id = id, x = round1(x), y = round1(y),
                              kind = fn == "UseEscapeDoor" and "run" or "room",
                              to = data.OnUsedFunctionArgs and data.OnUsedFunctionArgs.Name }
      end
    end
  end
  local okIds, ids = pcall(GetIdsByType, { Name = "NewRunDoor" })
  if okIds and type(ids) == "table" then
    for _, id in ipairs(ids) do
      local x, y = loc(id)
      if x ~= nil and not seen[id] then
        exits[#exits + 1] = { id = id, x = round1(x), y = round1(y), kind = "run" }
      end
    end
  end
  -- The drawn use prompt tells a door that can be used from a shut one.
  local prompts = (ScreenAnchors or {}).UsePrompts or {}
  for _, exit in ipairs(exits) do
    exit.usePrompt = liveId(prompts[exit.id]) and #obs.screens == 0
  end
  obs.house = { map = map, exits = exits }
  if map == "DeathAreaBedroomHades" and obs.screen ~= "PauseScreen"
      and liveId((ScreenAnchors or {}).PortraitDisplayAnchor) then
    -- The full-screen family portrait covers the dialogue during the ending.
    obs.house.portraitDisplay = true
  end
  if map == "DeathAreaBedroomHades" and #obs.screens == 0 and obs.screen ~= "PauseScreen" then
    -- The portrait on the nightstand (DeathLoopData.lua:4789), only while it is
    -- in the picture: from the way in it is not (handoff 388).
    local x, y = loc(555700)
    local prompt = liveId(prompts[555700])
    local view = not prompt and run and run.Hero and cameraView(run)
    if x ~= nil and y ~= nil and (prompt or (view and inPicture(x, y, view))) then
      obs.house.portrait = { id = 555700, x = round1(x), y = round1(y), usePrompt = prompt }
    end
  end
end

function Sections.mirror(obs, info, run)
  if obs.screen == "PauseScreen" then return end
  local house = obs.house
  local anchors = ScreenAnchors or {}
  local resources = GameState and GameState.Resources or {}
  if house ~= nil then
    if house.map == "DeathAreaBedroom" then
      -- The bedroom's usable map object is MetaUpgradeScreen
      -- (PlayerAIData.lua:215-225, ObstacleData.lua:674-677, MetaUpgrades.lua:92-106).
      local okIds, ids = pcall(GetIdsByType, { Name = "MetaUpgradeScreen" })
      if okIds and type(ids) == "table" then
        for _, id in ipairs(ids) do
          local x, y = loc(id)
          if x ~= nil and y ~= nil then
            house.mirror = { id = id, x = round1(x), y = round1(y) }
            break
          end
        end
      end
    end
    -- Darkness is only readable while its resource text is shown
    -- (UIScripts.lua:585-665, 668-681).
    if obs.hud and anchors.ResourceShowing and anchors.ResourceShowing.MetaPoints
      and anchors.ResourceAnchorIds and anchors.ResourceAnchorIds.MetaPoints then
      house.darkness = resources.MetaPoints
    end
  end

  -- The active flag is set before construction and cleared on close
  -- (MetaUpgrades.lua:124-155, 185-186, 363-371, 1736-1754).
  local screen = anchors.LevelUpScreen
  if not (ActiveScreens and ActiveScreens.MetaUpgrade and screen and screen.KeepOpen) then return end
  local comps = screen.Components
  local menu = { upgrades = {}, unlockButtons = {} }
  local keySubtitle = comps.SubTitleKeys
  if not screen.ReadOnly and keySubtitle and liveId(keySubtitle.Id) then
    menu.keys = AB.KeySubtitles[keySubtitle.Id]
  end
  local unlock = comps.UnlockNextPanelButton
  if not screen.ReadOnly and unlock and liveId(unlock.Id) then
    local label = AB.UnlockLabels[unlock.Id]
    local x, y = loc(unlock.Id)
    if label and x ~= nil and y ~= nil then
      menu.unlockButtons[1] = { x = round1(x), y = round1(y), cost = label.amount, affordable = label.affordable }
    end
  end
  if comps.SubTitle then
    -- MetaUpgrades.lua:216-221, 1133-1139.
    menu.darkness = resources.MetaPoints or 0
    if house then house.darkness = menu.darkness end
  end
  if comps.CloseButton then
    -- MetaUpgrades.lua:267-272.
    local x, y = loc(comps.CloseButton.Id)
    if x ~= nil and y ~= nil then menu.close = { x = round1(x), y = round1(y) } end
  end
  -- Follow the displayed rows, including sealed rows with disabled plus
  -- buttons. Covered panels have no UpgradeValueTotal component
  -- (MetaUpgrades.lua:278-359, 762-872, 2088-2106).
  local index = 1
  while comps["Backing" .. index] do
    local button = comps["RightArrowButton" .. index]
    local rankButton = button and button.HandleType == "Add"
    local name = rankButton and button.Data.Name
    if screen.ReadOnly and comps["UpgradeValueTotal" .. index] then
      -- The read-only viewer draws the row with no buy button (MetaUpgrades.lua:281-308, 866-930).
      name = GameState.MetaUpgradesSelected[index]
    end
    if name then
      local locked = comps["LockIcon" .. index] ~= nil
      local nextCost
      if rankButton and not locked then nextCost = button.Data.NextCost end
      -- A final-rank animation can yield before the visible row updates
      -- (MetaUpgrades.lua:1530-1535, 1593-1607; UIPresentation.lua:736-755).
      if not rankButton or locked or nextCost == GetMetaUpgradePurchasePrice(button.Data) then
        local rank = GetNumMetaUpgrades(name)
        local row = { name = name, rank = rank, locked = locked, nextCost = nextCost,
                      canBuy = rankButton == true and not locked and nextCost ~= nil and button.LastEnabled == true }
        if rankButton then
          local x, y = loc(button.Id)
          row.x, row.y = round1(x), round1(y)
          -- The cost label reveals the cap when it reads Maxed (MetaUpgrades.lua:1359-1386).
          if not locked and nextCost == nil then row.maxRank = rank end
        end
        if comps["Backing" .. index .. "Swap"] then
          -- The current side is visible via the swap control and row colour
          -- (MetaUpgrades.lua:841-845, 877-912; MetaUpgradeData.lua:882-896).
          row.selected = name
          -- Only the live menu's control swaps; the read-only viewer draws none.
          if not screen.ReadOnly then
            local x, y = loc(comps["Backing" .. index .. "Swap"].Id)
            if x ~= nil and y ~= nil then row.swap = { x = round1(x), y = round1(y) } end
          end
        end
        menu.upgrades[#menu.upgrades + 1] = row
      end
    end
    index = index + 1
  end
  obs.mirror = menu
end

-- GetUseData is called as the active use prompt is drawn (UIScripts.lua:2008-2022,
-- 2120-2162, 2214-2238). Keep just the labels it put on screen, keyed by the
-- live unit so a new room cannot inherit an old prompt for a reused object id.
local houseUseLabels = setmetatable({}, { __mode = "k" })
local getUseData = GetUseData
if type(getUseData) == "function" then
  GetUseData = function(unit, ...)
    local data = getUseData(unit, ...)
    -- Recording must never disturb the game's UI path, so it runs under pcall.
    pcall(function()
      if unit ~= nil and unit.CanReceiveGift and data ~= nil then
        houseUseLabels[unit] = { talk = data.BaseUseText ~= nil and data.BaseUseText ~= "Blank",
                                 gift = data.GiftAvailable, amount = data.GiftResourceAmount }
      end
    end)
    return data
  end
end

local function houseObject(id)
  if id == nil then return nil end
  local x, y = loc(id)
  if x ~= nil and y ~= nil then return { id = id, x = round1(x), y = round1(y) } end
end

local weaponKeyLabels = setmetatable({}, { __mode = "k" })
AB.AspectKitIcons = setmetatable({}, { __mode = "k" })
AB.AspectMenuLabels = setmetatable({}, { __mode = "k" })
local updateLockedKeyPresentation = UpdateLockedKeyPresentation
if type(updateLockedKeyPresentation) == "function" then
  UpdateLockedKeyPresentation = function(obstacle, ...)
    updateLockedKeyPresentation(obstacle, ...)
    -- UIPresentation.lua:399-440 draws this price next to the padlock.
    pcall(function()
      if obstacle.ResourceName == "LockKeys" and obstacle.UnlockCost and obstacle.TextAnchorId then
        weaponKeyLabels[obstacle] = { id = obstacle.TextAnchorId, cost = obstacle.UnlockCost }
      end
    end)
  end
end

local function drawnHouseResource(obs, resource)
  local anchors = ScreenAnchors or {}
  if obs.hud and (anchors.ResourceShowing or {})[resource]
    and liveId((anchors.ResourceAnchorIds or {})[resource]) then
    return (GameState and GameState.Resources or {})[resource]
  end
end

function Sections.houseWeapons(obs)
  local house = obs.house
  if not house or obs.screen == "PauseScreen" then return end
  house.keys = drawnHouseResource(obs, "LockKeys")
  house.titanBlood = drawnHouseResource(obs, "SuperLockKeys")
  house.nectar = drawnHouseResource(obs, "GiftPoints")
  if house.map == "DeathArea" then
    -- MarketScreen.lua opens with PersistCombatUI and draws the trade prices.
    -- The balances themselves are on the House HUD (UIScripts.lua:585-681).
    house.diamonds = drawnHouseResource(obs, "SuperGems")
    house.ambrosia = drawnHouseResource(obs, "SuperGiftPoints")
  end
  if house.map ~= "RoomPreRun" or #obs.screens ~= 0 then return end
  local prompts = (ScreenAnchors or {}).UsePrompts or {}
  local kits = {}
  -- RoomEvents.lua:2024-2123 attaches weapon identities to the pedestals it
  -- draws and destroys the remaining ones. Never query locked kit eligibility.
  for id, data in pairs(MapState and MapState.WeaponKits or {}) do
    local row = liveId(id) and houseObject(id)
    if row then
      row.weapon = data.Name
      if data.UseText == "UseWeaponKit_LockedHasKey" or data.UseText == "UseWeaponKit_LockedNoKey" then
        local label = weaponKeyLabels[data]
        if label and label.id == data.TextAnchorId and liveId(label.id) then
          row.locked = true
          row.cost = label.cost
        end
      elseif data.UseText == "UseWeaponKit" or data.UseText == "UseWeaponKit_MetaPointBonus"
        or data.UseText == "UseWeaponKit_MetaPointBonus2" or (obs.hero or {}).weapon == data.Name then
        row.locked = false
      end
      row.promptTarget = liveId(prompts[id]) and next(prompts) == id and next(prompts, id) == nil
      if (obs.hero or {}).weapon == data.Name and AB.AspectKitIcons[MapState.WeaponKits] == id then
        row.aspectIcon = true
      end
      kits[#kits + 1] = row
    end
  end
  table.sort(kits, function(a, b) return a.id < b.id end)
  house.weaponKits = kits
end

function Sections.swordAspect(obs)
  if not obs.house or obs.house.map ~= "RoomPreRun" or obs.screen == "PauseScreen"
    or #obs.screens ~= 1 or obs.screens[1] ~= "WeaponUpgradeScreen" then return end
  local screen = (ScreenAnchors or {}).WeaponUpgradeScreen
  if not (screen and screen.KeepOpen and screen.CanClose) then return end
  local components = screen.Components
  local labels = AB.AspectMenuLabels[screen]
  local row = components.PurchaseButton1
  local title = components.PurchaseButton1Title
  local level = components.PurchaseButton1Level
  local balance = components.CurrentKeys
  local close = components.CloseButton
  -- RequiredInvestmentTraitName is drawn under an alternate title at rank 0
  -- (WeaponUpgradeScripts.lua:121-158, 211-237). No other aspect is exported.
  if not (labels and row and row.WeaponName == "SwordWeapon" and row.Index == 1
    and liveId(row.Id) and title and liveId(title.Id) and level and liveId(level.Id)
    and balance and liveId(balance.Id) and close and liveId(close.Id)) then return end
  local rank = labels[level.Id]
  if rank == nil and labels[title.Id] == "SwordWeapon_Unequipped" then rank = 0 end
  if rank == nil or labels[balance.Id] == nil then return end
  local equipped
  for index = 1, 4 do
    local icon = components["PurchaseButton" .. index .. "Subtitle"]
    if equipped == nil and icon and liveId(icon.Id) and labels[icon.Id] == "EquippedIcon" then
      equipped = index
    end
  end
  local menu = { weapon = "SwordWeapon", name = "SwordBaseUpgradeTrait", rank = rank,
                 blood = labels[balance.Id], equipped = equipped, id = close.Id }
  local button = components.PurchaseButton1Upgrade
  local cost = components.PurchaseButton1KeyCost
  if button and button.OnPressedFunctionName == "HandleUpgradeWeaponUpgradeSelection"
    and button.Index == 1 and button.WeaponName == "SwordWeapon" and liveId(button.Id)
    and cost and liveId(cost.Id) and type(labels[cost.Id]) == "number" then
    menu.upgrade = houseObject(button.Id)
    if menu.upgrade then menu.upgrade.cost = labels[cost.Id] end
  end
  obs.swordAspect = menu
end

function Sections.broker(obs)
  local house = obs.house
  if not house or house.map ~= "DeathArea" or obs.screen == "PauseScreen" then return end
  if #obs.screens == 0 then
    local prompts = (ScreenAnchors or {}).UsePrompts or {}
    -- The room's own table, not ActiveObstacles: OnSpawn sets the stall up a
    -- second time from its type (BrokerGhost01, ObstacleData.lua:1116) and that
    -- entry, without the use function, replaces the first one there
    -- (RunManager.lua:2390-2455). The chef's (TurnInFish) goes the same way.
    local active = MapState and MapState.ActiveObstacles or {}
    local room = CurrentDeathAreaRoom
    for id, obstacle in pairs(room and room.ObstacleData or {}) do
      if type(obstacle) == "table" and obstacle.OnUsedFunctionName == "UseMarketObject"
        and active[id] and not active[id].IsInvisible and liveId(id) then
        local row = houseObject(id)
        if row then
          row.promptTarget = liveId(prompts[id]) and next(prompts) == id and next(prompts, id) == nil
          house.broker = row
          break
        end
      end
    end
    return
  end

  local screen = AB.MarketScreen
  if #obs.screens ~= 1 or obs.screens[1] ~= "Market" or not (screen and screen.KeepOpen) then return end
  local components = screen.Components
  local close = components.CloseButton
  if not (close and liveId(close.Id)) then return end
  local menu = { id = close.Id, rows = {} }
  for key, button in pairs(components) do
    local index = key:match("^PurchaseButton(%d+)$")
    if index and button.OnPressedFunctionName == "HandleMarketPurchase" and liveId(button.Id) then
      local title = components["PurchaseButtonTitle" .. index]
      local price = components["PurchaseButtonTitle" .. index .. "SellText"]
      if title and liveId(title.Id) and price and liveId(price.Id) then
        local row = houseObject(button.Id)
        local item = button.Data
        if row and item then
          row.buy, row.amount = item.BuyName, item.BuyAmount
          row.currency, row.cost = item.CostName, item.CostAmount
          row.limited = not item.Priority
          menu.rows[#menu.rows + 1] = row
        end
      end
    end
  end
  table.sort(menu.rows, function(a, b) return a.id < b.id end)
  obs.broker = menu
end

-- GhostAdmin keeps its screen local (GhostAdminScreen.lua:308-426).
-- Remember the screen passed to the native page renderer; never alter it.
local contractorScreen
local updateContractorVisibility = GhostAdminUpdateVisibility
if type(updateContractorVisibility) == "function" then
  GhostAdminUpdateVisibility = function(screen, ...)
    updateContractorVisibility(screen, ...)
    contractorScreen = screen
  end
end

function Sections.contractor(obs)
  local house = obs.house
  if not house or house.map ~= "DeathArea" or obs.screen == "PauseScreen" then return end
  if #obs.screens == 0 then
    -- SetupObstacle registers the desk only when active (RunManager.lua:2439-2454,
    -- DeathLoopData.lua:2524-2548). Interact only on its sole drawn use prompt.
    local prompts = ScreenAnchors and ScreenAnchors.UsePrompts or {}
    for id, obstacle in pairs(MapState and MapState.ActiveObstacles or {}) do
      if obstacle.OnUsedFunctionName == "UseGhostAdmin" and not obstacle.IsInvisible and liveId(id) then
        local row = houseObject(id)
        if row then
          row.promptTarget = liveId(prompts[id]) and next(prompts) == id and next(prompts, id) == nil
          house.contractor = row
          break
        end
      end
    end
    return
  end

  local screen = contractorScreen
  if #obs.screens ~= 1 or obs.screens[1] ~= "GhostAdmin" or not (screen and screen.KeepOpen) then return end
  local comps = screen.Components
  local function button(key)
    local component = comps[key]
    return component and liveId(component.Id) and houseObject(component.Id) or nil
  end
  local close = button("CloseButton")
  if not close then return end
  local menu = { close = close, rows = {}, workOrders = screen.ActiveCategory == "Critical" }
  if not menu.workOrders then
    menu.workOrdersTab = button("CategoryCritical")
  else
    local offset = screen.ScrollOffset
    local lastVisible = math.min(offset + screen.ItemsPerPage, screen.NumItems)
    if offset > 0 then menu.up = button("ScrollUp") end
    if lastVisible < screen.NumItems then menu.down = button("ScrollDown") end
    -- Native page boundaries and arrows (GhostAdminScreen.lua:718-783).
    -- Only live buttons with live title text contribute, in display order.
    for index = offset + 1, lastVisible do
      local item = comps["PurchaseButton" .. index]
      local row = button("PurchaseButton" .. index)
      if row and item.Data and liveId(item.TitleId) then
        local purchasable = item.OnPressedFunctionName == "HandleGhostAdminPurchase" and not item.Free
        row.name = item.DisplayName
        -- Work orders have no removal action; their disabled rows say Purchased
        -- (GhostAdminScreen.lua:193-267). Offer cost and colour: lines 102-139.
        row.purchased = item.OnPressedFunctionName == nil
        if purchasable then
          row.currency = item.Data.ResourceName
          row.cost = item.Data.ResourceCost
          row.affordable = HasResource(row.currency, row.cost)
        end
        menu.rows[#menu.rows + 1] = row
      end
    end
  end
  obs.contractor = menu
end

-- DeathLoopData.lua:4110-4145 draws the same notice for a first look and for
-- unclaimed rewards. Remember that draw, not the conditions behind it.
local fatedListId = 421158
local fatedListNotice = "StatusIconWantsToTalkImportant"
local fatedList = { titles = setmetatable({}, { __mode = "k" }) }

function Sections.fatedList(obs, _, run)
  local house = obs.house
  if not house or house.map ~= "DeathAreaBedroom" or obs.screen ~= "InGameUI" then return end
  local anchors = ScreenAnchors or {}
  if #obs.screens == 0 then
    local obstacle = (MapState and MapState.ActiveObstacles or {})[fatedListId]
    local scroll = obstacle and obstacle.OnUsedFunctionName == "UseQuestLog"
      and not obstacle.IsInvisible and liveId(fatedListId) and houseObject(fatedListId)
    if not scroll then return end
    local prompts = anchors.UsePrompts or {}
    local hasPrompt = liveId(prompts[fatedListId])
    local view = cameraView(run)
    local drawn = view ~= nil and inPicture(scroll.x, scroll.y, view)
    if not hasPrompt and not drawn then return end
    -- The prompt has a place of its own on the screen: it does not show where the scroll is.
    if not drawn then scroll.x, scroll.y = nil, nil end
    scroll.promptTarget = hasPrompt
    for target, prompt in pairs(prompts) do
      if target ~= fatedListId and liveId(prompt) then scroll.promptTarget = false end
    end
    scroll.notice = fatedList.notice == obstacle and drawn
      and inPicture(scroll.x, scroll.y - (obstacle.AnimOffsetZ or 0), view)
    house.fatedList = scroll
    return
  end

  local screen = anchors.QuestLogScreen
  if #obs.screens ~= 1 or obs.screens[1] ~= "QuestLog" or not (screen and screen.KeepOpen) then return end
  local comps = screen.Components
  local function button(key)
    local component = comps[key]
    return component and liveId(component.Id) and houseObject(component.Id) or nil
  end
  local close = button("CloseButton")
  if not close then return end
  local menu = { close = close, rows = {} }
  -- QuestLogScreen.lua:868-909 fades and disables off-page rows and arrows;
  -- their native ids survive the page turn.
  local last = math.min(screen.ScrollOffset + screen.ItemsPerPage, screen.NumItems)
  if screen.ScrollOffset > 0 then menu.up = button("ScrollUp") end
  if last < screen.NumItems then menu.down = button("ScrollDown") end
  local titles = fatedList.titles[screen] or {}
  for index = screen.ScrollOffset + 1, last do
    local key = "QuestButton" .. index
    local row = button(key)
    local title = row and titles[row.id]
    local component = comps[key]
    if title and component.Data and title.name == component.Data.Name then
      row.name, row.state = title.name, title.state
      menu.rows[#menu.rows + 1] = row
    end
  end
  if #menu.rows ~= last - screen.ScrollOffset then menu.rows = nil end
  obs.fatedList = menu
end

-- RoomPresentation.lua draws the point, the bobber and the hero's cast.
-- Keep their presentation separate from the game's fishing logic.
local fishing = {}
local runGiftText, giftBanner = {}, nil
local chefId = 423399  -- DeathLoopData.lua, Great Hall
local bobberPoses = {
  FishingBobberIdle = "idle", FishingBobberFakeDunkA = "false_dip",
  FishingBobberDunk = "dip", FishingBobberResurface = "resurface",
}
local fishingTitles = {
  Fishing_SuccessPerfectTitle = "perfect", Fishing_SuccessGoodTitle = "good",
  Fishing_FailedTitle = "failed",
}

local function fishingPrompt(id, label)
  local prompts = (ScreenAnchors or {}).UsePrompts or {}
  local prompt = prompts[id]
  return liveId(prompt) and fishing.promptId == prompt and fishing.promptLabel == label
    and next(prompts) == id and next(prompts, id) == nil
end

function Sections.fishing(obs, _, run)
  if obs.screen ~= "InGameUI" or #obs.screens ~= 0 then return end
  if obs.house then
    if obs.house.map ~= "DeathArea" then return end
    local room = CurrentDeathAreaRoom
    local active = (MapState and MapState.ActiveObstacles or {})[chefId]
    local chef = room and active and not active.IsInvisible and liveId(chefId) and houseObject(chefId)
    if chef and cueOnScreen(chef.x, chef.y) then
      chef.promptTarget = fishingPrompt(chefId, "Fishing_ChefInteract")
      chef.notice = fishing.chefIcon == room
      if fishing.chefScene == room then
        chef.serving = not fishing.chefFinished
        chef.turnedIn = fishing.chefFinished == true
      end
      obs.house.chef = chef
    end
    return
  end
  if fishing.room ~= run.CurrentRoom then return end
  local row = {}
  local id = fishing.spot
  local spot = liveId(id) and houseObject(id)
  if spot and cueOnScreen(spot.x, spot.y) then
    spot.promptTarget = fishingPrompt(id, "UseFishingPoint")
    row.spot = spot
  end
  local bobber = fishing.bobber
  if bobber then
    local x, y = loc(bobber.id)
    -- The engine chains a false dip and the bobber's return back to idle
    -- without a Lua call (Fx.sjson), so the graphic itself is asked too. The
    -- real dip is not chained: its last frame may end before he pulls.
    local okG, graphic = pcall(GetAnimationName, { Id = bobber.id })
    if liveId(bobber.id) and cueOnScreen(x, y) and okG and graphic ~= bobber.graphic
      and bobberPoses[graphic or ""] then
      row.bobber = { pose = bobberPoses[graphic] }
    elseif liveId(bobber.id) and cueOnScreen(x, y) then
      row.bobber = { pose = bobber.pose, age = ageOf(bobber.drawn) }
    else
      fishing.bobber = nil  -- an unseen dip cannot be reacquired
    end
  end
  row.phase = fishing.phase
  -- DisplayUnlockText fades the title after 3 s and destroys it 1 s later.
  if liveId(fishing.resultId) and (ageOf(fishing.resultAt) or 0) < 3 then row.result = fishing.result end
  if next(row) then obs.fishing = row end
end

local function giftPrompt(unit)
  local label = houseUseLabels[unit]
  if label == nil or label.amount == nil or label.gift == nil then return nil end
  -- Classify the rendered gift icon/text, including Cerberus's shared Gift/Pet
  -- prompt (GiftData.lua:48-71, NPCData.lua:5367-5374). A custom label shared
  -- across currencies does not reveal which resource it would spend.
  local matched
  for _, resource in ipairs({ "GiftPoints", "SuperGiftPoints" }) do
    local custom = unit.GiftText
    local customText = type(custom) == "table" and custom[resource] or custom
    local icon = GiftIconData and GiftIconData[resource]
    if label.gift == customText or (icon and label.gift == icon.GiftText) then
      if matched then return nil end
      matched = resource
    end
  end
  if matched then return { resource = matched, amount = label.amount } end
end

local function drawnRunGift(id, room)
  local anchor = ((ScreenAnchors or {}).UsePrompts or {})[id]
  local line = runGiftText[anchor]
  if not line or line.room ~= room or line.target ~= id or not liveId(anchor) then return end
  -- The gift key goes to the game's one use target: with two prompts drawn nobody can
  -- tell which that is, so there is no offer.
  local prompts = ScreenAnchors.UsePrompts
  local only = next(prompts)
  return next(prompts, only) == nil and line.offer or nil, true
end

function Sections.runGifts(obs, _, run)
  if obs.house or not obs.inRun then return end
  local room = run.CurrentRoom
  if obs.screen ~= "PauseScreen" and giftBanner and giftBanner.room == room and liveId(giftBanner.id) then
    obs.runGiftBanner = true
  end
  if obs.screen ~= "InGameUI" or #(obs.screens or {}) ~= 0 then return end
  obs.runNectar = drawnHouseResource(obs, "GiftPoints")
  for _, row in ipairs(obs.pickups or {}) do
    local loot = (LootObjects or {})[row.id]
    -- The god's emblem is drawn on the orb. Chaos and Hermes have their own
    -- (LootData.lua: neither is GodLoot).
    if loot and (loot.GodLoot or row.name == "TrialUpgrade" or row.name == "HermesUpgrade") and not row.ware then
      row.giftPrompt, row.giftTarget = drawnRunGift(row.id, room)
    end
  end
  for _, row in ipairs(obs.npcs or {}) do
    if row.usePrompt then row.giftPrompt = drawnRunGift(row.id, room) end
  end
end

-- Narrative.lua:649-715 builds and registers the actual on-screen buttons.
-- The same Dialog screen flag is used for ordinary text and for choices.
local dialogueChoiceIds
local notifyOnInteract = NotifyOnInteract
if type(notifyOnInteract) == "function" then
  NotifyOnInteract = function(args, ...)
    if type(args) == "table" and args.Notify == "NarrativeLineChoiceInput" then
      dialogueChoiceIds = args.Ids
    end
    return notifyOnInteract(args, ...)
  end
end

function Sections.houseGifts(obs, info, run)
  local house = obs.house
  if house == nil or obs.screen == "PauseScreen" then return end
  local anchors = ScreenAnchors or {}
  if house.map == "DeathArea" and #obs.screens == 1 and obs.screens[1] == "Dialog"
      and GameState and GameState.WaitingForChoice then
    obs.houseDialogueChoosing = true
    local choices = {}
    for _, id in ipairs(dialogueChoiceIds or {}) do
      if liveId(id) then
        local button = houseObject(id)
        if button then choices[#choices + 1] = button end
      end
    end
    if #choices > 0 then obs.houseDialogueChoices = choices end
  end
  if #obs.screens == 0 then
    -- An NPC must be a live, activated member of the game's NPC use group
    -- (RoomEvents.lua:162-197, RoomManager.lua:4041-4046, 4198-4199,
    -- Interactables.lua:230).
    local characters = {}
    local prompts = anchors.UsePrompts or {}
    local onlyPrompt = next(prompts)
    if onlyPrompt ~= nil and next(prompts, onlyPrompt) ~= nil then onlyPrompt = nil end
    for id, unit in pairs(ActiveEnemies or {}) do
      if unit.Groups and Contains(unit.Groups, "NPCs") and IsAlive({ Id = id }) then
        local row = houseObject(id)
        if row then
          row.name = GetGenusName(unit)
          row.usePrompt = prompts[id] ~= nil
          row.promptTarget = onlyPrompt == id
          if row.usePrompt then
            row.giftPrompt = giftPrompt(unit)
            local label = houseUseLabels[unit]
            row.talkPrompt = label ~= nil and label.talk
          end
          characters[#characters + 1] = row
        end
      end
    end
    table.sort(characters, function(a, b) return a.id < b.id end)
    house.characters = characters

    if house.map == "RoomPreRun" then
      -- The courtyard runs UpdateGiftRackShineStatus, which locates this type
      -- (DeathLoopData.lua:5839, 5850, 6014-6016, AwardMenuScripts.lua:1-19).
      local okIds, ids = pcall(GetIdsByType, { Name = "GiftRack" })
      if okIds and type(ids) == "table" then
        house.keepsakeRack = houseObject(ids[1])
        if house.keepsakeRack then
          house.keepsakeRack.usePrompt = prompts[ids[1]] ~= nil
          house.keepsakeRack.promptTarget = onlyPrompt == ids[1]
        end
      end
    end
  end

  -- Resource count and equipped icon only while their HUD anchors are drawn
  -- (UIScripts.lua:585-681, 1265-1339, 1558-1604).
  if obs.hud and #obs.screens == 0 and anchors.TraitBacking then
    for _, trait in pairs(run.Hero.Traits or {}) do
      if trait.Slot == "Keepsake" and not trait.Hidden and trait.AnchorId and IdExists({ Id = trait.AnchorId }) then
        house.equippedKeepsake = trait.Name
        break
      end
    end
  end

  local screen = anchors.AwardMenuScreen
  if #obs.screens ~= 1 or obs.screens[1] ~= "AwardMenu" or not (screen and screen.KeepOpen) then return end
  local comps = screen.Components
  local menu = { keepsakes = {}, close = comps.CloseButton and houseObject(comps.CloseButton.Id) }
  local index = 1
  -- Numbered UpgradeToggle buttons are keepsakes; companions have a
  -- Legendary suffix. The unknown slots have no name (AwardMenuScripts.lua:
  -- 250-281, 359-424, 560-574). The selected frame follows the new choice,
  -- while LastTrait is the selection when the menu opened (236, 669-681, 742-766).
  while comps["UpgradeToggle" .. index] do
    local button = comps["UpgradeToggle" .. index]
    local unlocked = button.Data.Unlocked == true
    local selected = unlocked and screen.SelectedFrame ~= nil and button.Data.Gift == GameState.LastAwardTrait
    local row = houseObject(button.Id) or {}
    row.index = index
    row.locked = not unlocked or button.Blocked == true
    row.available = not row.locked
    row.equipped = selected
    if unlocked then row.name = button.Data.Gift end
    if selected then menu.equipped = row.name end
    menu.keepsakes[#menu.keepsakes + 1] = row
    index = index + 1
  end
  obs.awardMenu = menu
end

-- VISIBLE: characters met during a run (Sisyphus, Eurydice, Patroclus,
-- Hermes's sprite is not a unit): drawn in the room, and a story room's
-- exit stays locked until the hero talks to one (live 2026-11-27, A_Story01).
-- Same NPC group test as the House characters above.
-- Three of them are told apart by their looks alone, before any name is shown:
-- the three-headed dog at the Temple's last door, the woman in the garden on
-- the surface, and the hooded boatman (handoff 236).
local RunCharacterLooks = { NPC_Cerberus_Field_01 = "cerberus", NPC_Persephone_01 = "persephone",
                            NPC_Charon_01 = "charon" }
function Sections.runCharacters(obs, info, run)
  if obs.house ~= nil or obs.inRun ~= true or obs.screen == "PauseScreen" then return end
  local prompts = (ScreenAnchors or {}).UsePrompts or {}
  local rows = {}
  local room = (run or {}).CurrentRoom or {}
  local roomName = room.Name or ""
  local pictureOnly = roomName:match("^[DE]_") ~= nil or roomName:match("^Return") ~= nil
  local checked, view = false, nil
  for id, unit in pairs(ActiveEnemies or {}) do
    if isRunCharacter(unit) and IsAlive({ Id = id }) and not unit.IsInvisible then
      -- Position and drawn prompt only: the internal name can reveal a
      -- character the game still labels "? ? ?" (Patroclus; review).
      local row = houseObject(id)
      -- Match cue_box(None, view) in Python. During a camera move the
      -- picture is unknown, so only a drawn prompt can reveal the character.
      if row and not pictureOnly and not checked then
        local ok, picture = pcall(cameraView, run)
        if ok then view = picture end
        checked = true
      end
      local inWidePicture = false
      if row and view then
        local dx, dy = row.x - view.x, row.y - view.y
        local wide, high = view.halfWidth, view.halfHeight
        inWidePicture = dx >= -wide + 2 * wide * (160 / 1920) and dx <= wide - 100
          and dy >= -math.min(450, high - 115) and dy <= high - 2 * high * (110 / 1080)
      end
      if row and (prompts[id] ~= nil or inWidePicture
          or (pictureOnly and cueOnScreen(row.x, row.y))) then
        row.usePrompt = prompts[id] ~= nil
        if pictureOnly then row.kind = RunCharacterLooks[unit.Name] end
        rows[#rows + 1] = row
      end
    end
  end
  if #rows > 0 then
    table.sort(rows, function(a, b) return a.id < b.id end)
    obs.npcs = rows
  end
end

local SectionOrder = { "hero", "room", "units", "interactables", "doors", "pickups", "screens", "well", "house", "mirror", "houseGifts",
                       "houseWeapons", "swordAspect", "contractor", "fatedList", "broker", "runCharacters", "fishing", "runGifts" }

AB.MagmaLandings = nil
AB.SplitShotEvents = {}

-- The engine provides launch/death notifications, not live projectile IDs.
-- Publish the visible instant and let the policy estimate subsequent travel.
local function noteSplitShot(row)
  local room = CurrentRun and CurrentRun.CurrentRoom
  if not (room and room.Encounter and room.Encounter.InProgress
      and GetTopScreenName({}) == "InGameUI" and cueOnScreen(row.x, row.y, row.launchUnit)) then return end
  row.time, row.room = now(), room
  local events = AB.SplitShotEvents
  events[#events + 1] = row
  if #events > 32 then table.remove(events, 1) end
end

-- Builds the observation. Everything in obs is on screen for a human;
-- hidden values go in info (reward and logging only, AGENTS.md rule 5).
function AB.Snapshot()
  local obs = { screen = nil }
  -- Preserve loss and the first ending across load screens and rolling
  -- ledger expiry, even if the reader sees only the latest frame.
  local info = { heroDamageTotal = heroDamageTotal, neutralDamageTotal = neutralDamageTotal,
                 reviveTotal = reviveTotal, lastReviveTotal = lastReviveTotal,
                 encounterEnding = lastEnding, enemyDeaths = enemyDeaths }
  local okScreen, screen = pcall(GetTopScreenName, {})
  if okScreen then obs.screen = screen end
  local landings = AB.MagmaLandings
  local run = CurrentRun
  if landings and (not run or landings.room ~= run.CurrentRoom) then
    AB.MagmaLandings, landings = nil, nil
  end
  -- Nothing of the world is drawn behind these screens.
  if obs.screen == "LoadScreen" then
    obs.inRun = false
    obs.loading = true
    return obs, info
  end
  if run == nil or run.Hero == nil or run.Hero.ObjectId == nil then
    obs.inRun = false
    return obs, info
  end
  obs.inRun = true
  for _, name in ipairs(SectionOrder) do
    local ok, err = pcall(Sections[name], obs, info, run)
    if not ok then
      obs.errors = obs.errors or {}
      obs.errors[#obs.errors + 1] = name .. ": " .. tostring(err)
    end
  end
  if obs.screen == "InGameUI" and obs.room and obs.room.name == "C_Boss01" and obs.room.combat then
    local ok, spear = pcall(stadiumSpear, obs, run.CurrentRoom)
    if ok then obs.theseusSpear = spear end
  end
  if landings then
    local publish = obs.screen == "InGameUI" and (obs.room or {}).combat
    local rows = {}
    local time = now()
    for _, landing in ipairs(landings.rows) do
      local age = time - landing.time
      if age >= 0 and age < 8 then
        rows[#rows + 1] = publish and { x = landing.x, y = landing.y, age = age } or landing
      end
    end
    if publish and #rows > 0 then obs.magmaLandings = rows end
    if publish or #rows == 0 then AB.MagmaLandings = nil else landings.rows = rows end
  end
  local recent = {}
  for _, cue in ipairs(AB.SplitShotEvents) do
    if cue.room == run.CurrentRoom and now() - cue.time <= 0.30 then
      recent[#recent + 1] = cue
      if obs.screen == "InGameUI" and (obs.room or {}).combat
          and cueOnScreen(cue.x, cue.y, cue.launchUnit) then
        obs.splitShotEvents = obs.splitShotEvents or {}
        local rows = obs.splitShotEvents
        rows[#rows + 1] = { kind = cue.kind, x = cue.x, y = cue.y,
                            bearing = cue.bearing, elite = cue.elite, age = ageOf(cue.time) }
      end
    end
  end
  AB.SplitShotEvents = recent
  info.depth = run.RunDepthCache
  -- Logging only: what decides whether a won run counts (handoff 236).
  local okHeat, heat = pcall(GetTotalSpentShrinePoints)
  info.run = { heat = okHeat and heat or nil }
  -- Only an explicit true or false: an absent option is unknown, not off.
  local easyMode = (ConfigOptionCache or {}).EasyMode
  if type(easyMode) == "boolean" then info.run.godMode = easyMode end
  info.run.godModeRaw = tostring(easyMode)
  -- Set once God Mode has touched the run (Combat.lua:766, RunManager.lua:292).
  if type(run.EasyModeLevel) == "number" then info.run.godModeLevel = run.EasyModeLevel end
  -- The player sees where the picture ends, so its place may go to the policy.
  -- Nothing else about the camera may (handoff 166).
  local okView, view = pcall(cameraView, run)
  if okView then obs.view = view end
  -- Camera diagnostics must stay out of obs, including on probe failure.
  local okCamera, camera = pcall(cameraSnapshot, run)
  if okCamera then info.camera = camera end
  -- Logging only until the live check confirms each row is on screen (the
  -- bridge has no camera check) and that the callback does not lag the decal
  -- (Codex review 050, P1 and P2). Then it moves to obs for the policy.
  info.groundWarnings, info.groundWarningDiagnostics, info.groundWarningImpacts = groundWarnings()
  info.windupDiagnostics = AB.WindupDiagnostics
  AB.HeroLedger(info)
  -- Probe 163, to info only (ShotView reads it). A failure here must not drop the snapshot.
  if AB.Probe163Enabled and AB.Probe163Snapshot then
    local okProbe, probe = pcall(AB.Probe163Snapshot, obs, info, run)
    if okProbe then info.probe163 = probe
    else info.probe163 = { on = true, error = tostring(probe) } end
  end
  return obs, info
end

-- Training speed. The game sets its own hit-pauses with AddSimSpeedChange and
-- resets to 1.0 when they end (CombatPresentation.lua:2124-2136). We never
-- touch its bookkeeping; we re-assert our speed only while no game speed
-- change is active, i.e. on load and after each hit-pause ends.
function AB.MaintainSpeed()
  local busy = MapState ~= nil and MapState.SimSpeedChanges ~= nil and not IsEmpty(MapState.SimSpeedChanges)
  -- Hit-pauses can be shorter than one poll, so with a training speed set,
  -- re-assert every tick outside a pause rather than only on its end.
  if not busy and (AB.SpeedDirty or AB.WasBusy or AB.Speed ~= 1.0) then
    AdjustSimulationSpeed({ Fraction = AB.Speed, LerpTime = 0 })
    AB.SpeedDirty = false
  end
  AB.WasBusy = busy
end

-- Commands accepted from Python. None of them changes gameplay.
local Commands = {
  ping = function(c)
    -- probe reports whether the command file ran in an empty environment
    AB.Emit("pong", { seq = c.seq, probe = c.probe })
  end,
  speed = function(c)
    local v = tonumber(c.value) or 1.0
    if v ~= v then v = 1.0 end
    -- The low end is for interruptions only: the game's own last stand
    -- effect runs at the same 0.005.
    if v < 0.005 then v = 0.005 elseif v > 10 then v = 10 end
    AB.Speed = v
    AB.SpeedDirty = true
    AB.MaintainSpeed()
    AB.Emit("ack", { seq = c.seq, cmd = "speed", value = v })
  end,
  interval = function(c)
    local v = tonumber(c.value) or 0.05
    if v ~= v or v > 1 then v = 0.05 end
    if v < 0.01 then v = 0.01 end
    AB.Interval = v
    AB.Emit("ack", { seq = c.seq, cmd = "interval", value = v })
  end,
}

function AB.PollCommand()
  -- The command file is data from our own Python side. Lua 5.2's loadfile
  -- takes an environment: an empty one means the file can only build a
  -- table, never call game functions. Text mode only (no bytecode).
  local okLoad, chunk = pcall(loadfile, AB.CmdPath, "t", {})
  if not okLoad or type(chunk) ~= "function" then return end
  local okRun, c = pcall(chunk)
  if not okRun or type(c) ~= "table" or type(c.seq) ~= "number" or c.seq ~= c.seq then return end
  if c.seq <= AB.LastCmdSeq then return end
  AB.LastCmdSeq = c.seq
  local handler = Commands[c.cmd]
  if handler == nil then
    AB.Emit("ack", { seq = c.seq, error = "unknown command" })
    return
  end
  local ok, err = pcall(handler, c)
  if not ok then AB.Emit("ack", { seq = c.seq, error = tostring(err) }) end
end

-- Each map load starts a new loop; a generation number makes any loop left
-- over from the previous map exit instead of emitting duplicates.
function AB.Loop(gen)
  while AB.Gen == gen do
    AB.Frame = AB.Frame + 1
    -- Commands are rare; polling every 5th frame keeps file loads cheap.
    if AB.Frame % 5 == 0 or AB.Speed < 0.1 then pcall(AB.PollCommand) end
    if AB.Speed ~= 1.0 or AB.SpeedDirty then pcall(AB.MaintainSpeed) end
    local ok, obs, info = pcall(AB.Snapshot)
    if ok then
      AB.Emit("obs", { obs = obs, info = info, speed = AB.Speed })
    else
      AB.Emit("error", { where = "snapshot", msg = tostring(obs) })
    end
    -- wait() runs on _worldTime, a 32-bit float that grows through the whole
    -- session: from about 1000 s on, a frame at the interruption speed is too
    -- small to move it, and the command to go on would never be read.
    if AB.Speed < 0.1 then
      -- The game's own hit effects end at full speed: take it back at once.
      for _ = 1, 10 do
        waitScreenTime(0.05)
        if AB.Gen ~= gen then return end
        pcall(AB.MaintainSpeed)
      end
    else
      wait(AB.Interval)
    end
  end
end

-- The observer sees the original arguments. A before observer can pass one
-- captured value to the after observer. Leave game errors and nil returns intact.
local function observe(name, before, after, cleanup)
  local base = _G[name]
  if type(base) ~= "function" or AB["hooked_" .. name] then return end
  AB["hooked_" .. name] = true
  _G[name] = function(...)
    local ok, captured
    if before then ok, captured = pcall(before, ...) end
    if cleanup then
      -- Lua 5.2 pcall is yieldable. Unwind our temporary context even if
      -- the game raises, and rethrow the original error object.
      local result = table.pack(pcall(base, ...))
      if ok then pcall(cleanup, captured, result[1], ...) end
      if not result[1] then error(result[2], 0) end
      return table.unpack(result, 2, result.n)
    end
    if not after then return base(...) end
    local result = table.pack(base(...))
    if ok == false then captured = nil end
    pcall(after, captured, ...)
    return table.unpack(result, 1, result.n)
  end
end

local function hook(name, kind, describe)
  observe(name, function(...)
    AB.Emit("event", { type = kind, detail = describe and describe(...) or nil })
  end)
end

hook("StartNewRun", "run_start")
local function resetWare()
  AB.WareLabels = {}
  AB.WareLabelsAtLoad = nil
  AB.WareCamera = nil
end
resetWare()
observe("LoadMap", function()
  resetWare()
  fishing = {}
  runGiftText, giftBanner = {}, nil
  AB.CameraTrace = nil
  AB.MagmaLandings = nil
  AB.SplitShotEvents = {}
end)
observe("RestoreUnlockRoomExits", resetWare)
hook("StartRoom", "room_start", function(run, room)
  -- Shop stock is drawn during StartRoom, before its first presentation wait
  -- and potentially before our own OnAnyLoad callback runs.
  resetWare()
  return { room = room and room.Name }
end)
hook("DoUnlockRoomExits", "room_cleared", function(run, room) return { room = room and room.Name } end)
hook("KillEnemy", "enemy_killed", function(victim)
  if victim then
    AB.UnitCues[victim], AB.TargetMarkers[victim] = nil, nil
    AB.ClearBeam(victim)
  end
  return { name = victim and victim.Name, boss = victim and victim.IsBoss == true }
end)
observe("EndEncounterEffects", function(run, room, encounter)
  if room == run.CurrentRoom and encounter == activeEncounter(room) and encounter.Completed
      and encounter.EncounterType ~= "NonCombat" and not run.Hero.IsDead and not hasRequiredEnemies() then
    endEncounter(encounter, "cleared")
  end
end)
observe("Kill", function(victim, args)
  local allied = HeroData and HeroData.DefaultHero and HeroData.DefaultHero.HeroAlliedUnits or {}
  -- Damage sets Killed before Kill. The Demeter shatter calls Kill with
  -- direct hero attribution. Cleanup and SelfDestruct have neither. A charmed
  -- unit killed by damage is a real death: Kill clears the charm only later
  -- (Combat.lua 3092), and CharmApply/CharmClear never call Kill.
  local hero = CurrentRun and CurrentRun.Hero
  local confirmed = args and (args.Killed or (hero and args.AttackerTable == hero))
  if confirmed and victim and ActiveEnemies and ActiveEnemies[victim.ObjectId] == victim
      and not (hero and hero.HandlingDeath) and not victim.IsDead and rewardEnemy(victim, allied) then
    enemyDeaths[#enemyDeaths + 1] = { id = victim.ObjectId, phase = victim.CurrentPhase }
  end
end)
hook("KillHero", "hero_died", function()
  AB.Petrified, AB.TargetMarkers = nil, {}
  endEncounter(activeEncounter(CurrentRun and CurrentRun.CurrentRoom), "dead")
end)
hook("RecordRunCleared", "run_cleared")
hook("LeaveRoom", "leave_room", function(run)
  -- The old room and its stock survive the exit pan and fade.
  AB.ExitingWareRoom = run and run.CurrentRoom
end)

local function clearWareCamera()
  local previous = AB.WareCamera
  AB.WareCamera = nil
  return previous
end

local function observeWareCamera(previous, args)
  local run = CurrentRun
  local hero = run and run.Hero
  local ids = args.Ids
  local target = args.Id
  if ids ~= nil then
    if type(ids) == "number" then target = ids
    elseif type(ids) == "table" and #ids == 1 then target = ids[1]
    else return end
    if args.Id ~= nil and args.Id ~= target then return end
  end
  if hero and target == hero.ObjectId and (args.OffsetX or 0) == 0 and (args.OffsetY or 0) == 0 then
    local duration = args.Duration or 0.3
    if type(duration) ~= "number" or not (duration >= 0 and duration < math.huge) then return end
    local settledAt = now() + duration
    if previous and previous.room == run.CurrentRoom then
      settledAt = math.max(previous.settledAt, settledAt)
    end
    AB.WareCamera = { room = run.CurrentRoom, settledAt = settledAt }
  end
end
do
  local fields = {
    "Id", "OffsetX", "OffsetY", "Fraction", "Duration", "EaseIn", "EaseOut",
    "Retarget", "FromCurrentLocation", "ZoomType", "LerpTime", "SoftClamp", "SoftClampOnly",
  }
  local function recordCamera(name, args)
    local run = CurrentRun
    local room = cameraRoom(run)
    local trace = AB.CameraTrace
    if not trace or trace.room ~= room or trace.run ~= run then
      trace = { run = run, room = room }
      AB.CameraTrace = trace
    end
    local request = { command = name, time = now() }
    if type(args) == "table" then
      for _, key in ipairs(fields) do
        local value = args[key]
        local kind = type(value)
        if kind == "number" or kind == "boolean" or kind == "string" then request[key] = value end
      end
      request.Ids = cameraIds(args.Ids)
      if name == "PanCamera" or name == "SetCameraClamp" then request.points = cameraPoints(request) end
    end
    if name == "LockCamera" then
      trace.lock, trace.position = request, "lock"
    elseif name == "PanCamera" then
      trace.pan, trace.position = request, "pan"
    elseif name == "UnlockCamera" or name == "HaltCamera" then
      trace.position = name
    elseif name == "FocusCamera" or name == "AdjustZoom" then
      trace.zoomRequest = request
    elseif name == "SetCameraClamp" and request.SoftClampOnly then
      trace.softClamp = request
    elseif name == "SetCameraClamp" or name == "ClearCameraClamp" then
      trace.clamp, trace.softClamp = request, nil
    else
      trace.walls = request
    end
  end

  for _, name in ipairs({ "LockCamera", "PanCamera" }) do
    observe(name, clearWareCamera, function(previous, args)
      pcall(observeWareCamera, previous, args)
      recordCamera(name, args)
    end)
  end
  for _, name in ipairs({ "UnlockCamera", "HaltCamera", "FocusCamera", "AdjustZoom",
                         "SetCameraClamp", "ClearCameraClamp", "CreateCameraWalls", "DestroyCameraWalls" }) do
    observe(name, nil, function(_, args) recordCamera(name, args) end)
  end
end

-- EnemyAI.lua draws these in AttackOnce and RamAILoop. An idle graphic is
-- never a wind-up, even when the game also uses it in PreAttackAnimation.
local function windupNames()
  local sources, idle, names, attackGraphics, poseOwners = {}, {}, {}, {}, {}
  for _, weapon in pairs(WeaponData or {}) do
    local data = weapon.AIData
    if data then
      sources[#sources + 1] = data
      local pose = data.PreAttackAnimation
      if type(pose) == "string" then
        if poseOwners[pose] == nil then poseOwners[pose] = data else poseOwners[pose] = false end
      end
    end
  end
  for _, enemy in pairs(EnemyData or {}) do
    sources[#sources + 1] = enemy.DefaultAIData or enemy
  end
  for _, data in ipairs(sources) do
    if type(data.IdleAnimation) == "string" then idle[data.IdleAnimation] = true end
    if type(data.FireAnimation) == "string" then attackGraphics[data.FireAnimation] = true end
    if type(data.PostAttackAnimation) == "string" then attackGraphics[data.PostAttackAnimation] = true end
  end
  local fields = { PreAttackAnimation = "pose", PreAttackFx = "fx", AttackWarningAnimation = "warning" }
  for _, data in ipairs(sources) do
    for field, kind in pairs(fields) do
      local name = data[field]
      if type(name) == "string" and not idle[name] and not name:lower():find("idle", 1, true) then
        local kinds = names[name] or {}
        kinds[kind] = true
        names[name] = kinds
      end
    end
  end
  return names, idle, attackGraphics, poseOwners
end
local WindupNames, IdleAnimations, AttackGraphics, PoseOwners = windupNames()
-- A unit's SwapAnimations recolour its poses: the Hydra's orange, green, blue
-- and purple heads (EnemyData.lua; EnemyAI.lua GetWeaponAIData swaps the names).
-- The picture is the same wind-up, so give it the base name. WindupNames then
-- decides as for the plain head: a base name that is no cue adds none.
local function swappedPoses()
  local units = {}
  for unit, enemy in pairs(EnemyData or {}) do
    if type(enemy.SwapAnimations) == "table" then
      local bases = {}
      for base, drawn in pairs(enemy.SwapAnimations) do
        if type(drawn) == "string" and not IdleAnimations[drawn]
          and not drawn:lower():find("idle", 1, true) then
          bases[drawn] = base
        end
      end
      if next(bases) then units[unit] = bases end
    end
  end
  return units
end
local SwappedPoses = swappedPoses()
local function basePose(enemy, name)
  local bases = SwappedPoses[enemy.Name]
  return bases and bases[name] or name
end
local WindupPriority = { "warning", "fx", "pose" }
-- CharacterAnim_EnemiesBosses_Furies.sjson declares this chain and Loop = true.
-- These pairs bypass the native animation data reads.
local KnownWindupLoops = { AlectoRageBuild_Start = "AlectoRageBuild_Loop" }

local function countWindup(stage)
  local counts = AB.WindupDiagnostics
  counts[stage] = (counts[stage] or 0) + 1
end

local function windupLoop(name)
  local owner = PoseOwners[name]
  -- Only a unique scripted attack with auxiliary fire can hold its wind-up
  -- through a shot. Ordinary attack chains commonly progress to release.
  if not owner or not owner.SkipFireWeapon or not next(owner.DumbFireWeapons or {}) then return end
  local knownLoop = KnownWindupLoops[name]
  if knownLoop then
    -- The macOS ChainTo reflection reads the interned ID as a string.
    countWindup("loopFallback")
    return knownLoop
  end
  local ok, successor = pcall(GetBaseDataValue, { Type = "Animation", Name = name, Property = "ChainTo" })
  if not ok or type(successor) ~= "string" or successor == "" or successor == "null" then
    countWindup("chainReadFailed")
    return
  end
  if successor == name or IdleAnimations[successor] or successor:lower():find("idle", 1, true)
    or AttackGraphics[successor] then return end
  local loopOk, loops = pcall(GetBaseDataValue, { Type = "Animation", Name = successor, Property = "Loop" })
  if not loopOk or type(loops) ~= "boolean" then
    countWindup("loopReadFailed")
  elseif loops then
    countWindup("loopResolved")
    return successor
  end
end
-- Self-expiring overlays use their rendered asset lifetime (Game/Animations/Fx.sjson).
-- LobWarningDecal and ShieldCharge chain into loops stopped by the game.
local FxLifetime = {
  CastDustBullRushLeft = 1 / 60 + 35 / 30,
  DevotionPreAttackBase_Demeter = 1, DevotionPreAttackBase_Poseidon = 1,
  FallingCrusherShadow = 0.5,
  HadesSpinPreview = 0.6, TheseusSpinPreview = 0.6,
  ThanatosCast = 0.5, ThanatosCastLong = 1.25, TheseusPetalShower = 5,
}

local function resetCues()
  AB.UnitCues = setmetatable({}, { __mode = "k" })
  AB.UncoveredPoses = setmetatable({}, { __mode = "k" })
  AB.WindupDiagnostics = {}
  AB.TargetMarkers = setmetatable({}, { __mode = "k" })
  AB.Petrified = nil
  AB.FountainReady, AB.DuoFrames, AB.ChaosTitles = {}, {}, {}
  AB.KeySubtitles, AB.UnlockLabels, AB.RerollLabels = {}, {}, {}
end
resetCues()

local function activeEnemy(id)
  local enemy = ActiveEnemies and ActiveEnemies[id]
  if enemy and not enemy.IsDead and not enemy.IsInvisible and not UndrawnUnits[enemy.Name] then return enemy end
end

function AB.Windup(enemy)
  local cues = AB.UnitCues[enemy]
  if not cues then return nil end
  for _, kind in ipairs(WindupPriority) do
    local cue = cues[kind]
    if cue then
      local visible = true
      if cue.loop then
        -- Engine chains need not call Lua SetAnimation. Read the unit's
        -- current main graphic so native cancellations also end the cue.
        local ok, graphic = pcall(GetAnimationName, { Id = enemy.ObjectId })
        if not ok or type(graphic) ~= "string" or graphic == "" or graphic == "null" then
          countWindup("graphicReadFailed")
        else
          visible = graphic == cue.drawn or graphic == cue.loop
          if graphic == cue.loop then countWindup("loopObserved") end
          if not visible then
            countWindup("graphicChanged")
            if KnownWindupLoops[cue.name] then
              -- Keep every distinct graphic that ended a rage cue in this room,
              -- so a later draw cannot overwrite an earlier mismatch (bounded).
              local seen = AB.WindupDiagnostics.rageGraphicChanged
              if seen == nil then
                AB.WindupDiagnostics.rageGraphicChanged = graphic
              elseif not string.find("," .. seen .. ",", "," .. graphic .. ",", 1, true) and #seen < 200 then
                AB.WindupDiagnostics.rageGraphicChanged = seen .. "," .. graphic
              end
            end
          end
        end
      end
      if visible and (cue.expires == nil or now() < cue.expires) then
        return { kind = kind, name = cue.name, ago = ageOf(cue.t) }
      end
      cues[kind] = nil
    end
  end
end

-- Hades leaves hiding with a fade of 0.3 s (InvisibilityFadeInDuration). In
-- its first half he counts as not seen yet.
function AB.FadingIn(enemy)
  local seen = AB.UncoveredPoses[enemy]
  return seen ~= nil and now() - seen.hidden < 0.15
end

-- Hades starts the wind-up of his strike out of hiding while he is invisible,
-- so no cue is kept for it. He then fades in in that pose and waits at most
-- another 0.5 s before the blow (EnemyHandleInvisibleAttack, EnemyAI.lua:3735;
-- 1456, 1539). Export the pose he is drawn in, its age counted from the start
-- of the fade, which can be told from how far it has come.
function AB.UncoveredWindup(enemy)
  local seen = AB.UncoveredPoses[enemy]
  if not seen then return nil end
  local ok, graphic = pcall(GetAnimationName, { Id = enemy.ObjectId })
  local drawn = ok and WindupNames[graphic] and WindupNames[graphic].pose
  if not seen.name and drawn and now() - seen.hidden < 0.4 then seen.name = graphic end
  if not drawn or seen.name ~= graphic then
    -- Drawn without that pose: any wind-up from here on is an ordinary one.
    AB.UncoveredPoses[enemy] = nil
    return nil
  end
  return { kind = "pose", name = graphic, ago = ageOf(seen.hidden) }
end

function AB.Fusing(enemy)
  local cues = AB.UnitCues[enemy]
  if cues and (cues.fuseWarning or (cues.flashUntil and now() < cues.flashUntil)) then return true end
end

function AB.HeroTargeted(hero)
  for enemy, marker in pairs(AB.TargetMarkers) do
    if marker.hero == hero and activeEnemy(enemy.ObjectId) == enemy
      and enemy.TargetMarkerCreated == marker.drawn and liveId(marker.drawn.Id) then
      return true
    end
  end
  return false
end

local function eachDestination(args, fn, ...)
  local id = args.DestinationId or args.Id
  if id then fn(id, args, ...) end
  for _, id in pairs(args.DestinationIds or {}) do fn(id, args, ...) end
end

local function drawAnimation(id, args, isPose)
  local name = args.Name
  if type(name) ~= "string" then return end
  if isPose then
    if FountainGraphics[name] ~= nil then AB.FountainReady[id] = FountainGraphics[name] end
    if name == "Frame_Boon_Menu_Duo" then
      AB.DuoFrames[id] = true
    else
      AB.DuoFrames[id] = nil
    end
  elseif name == "UnitFrozenFx" then
    local hero = CurrentRun and CurrentRun.Hero
    if hero and hero.ObjectId == id and not hero.IsDead then AB.Petrified = hero end
  end
  local enemy = activeEnemy(id)
  if not enemy then return end
  local cues = AB.UnitCues[enemy]
  local drawn = name  -- loops are compared by the graphic itself
  if isPose then name = basePose(enemy, name) end
  local names = WindupNames[name]
  local kind
  if isPose then
    local previous = cues and cues.pose
    if previous and previous.loop == drawn then
      -- Preserve the original cue and its timestamp on an explicit chain step.
      return
    elseif names and names.pose then
      kind = "pose"
    elseif cues then
      -- A normal animation is the AI's cancel/reset. Keep independent fuse cues.
      cues.pose, cues.fx, cues.warning = nil, nil, nil
    end
  elseif names then
    if names.warning then kind = "warning" elseif names.fx then kind = "fx" end
  end
  local fuseWarning = not isPose and name == enemy.FuseWarningAnimation
  if not kind and not fuseWarning then return end
  cues = cues or {}
  AB.UnitCues[enemy] = cues
  if fuseWarning then cues.fuseWarning = name end
  if kind then
    local t = now()
    local oldCue = cues[kind]
    local duration = args.Duration or FxLifetime[name]
    local first = oldCue and oldCue.name == name and (not oldCue.expires or t < oldCue.expires)
      and oldCue.t or t
    cues[kind] = { name = name, drawn = drawn, t = first, expires = duration and t + duration,
                   loop = isPose and windupLoop(drawn) }
  end
end

local function stopAnimation(id, _, name)
  if AB.Petrified and AB.Petrified.ObjectId == id and name == "UnitFrozenFx" then AB.Petrified = nil end
  if name == "Frame_Boon_Menu_Duo" then AB.DuoFrames[id] = nil end
  local enemy = ActiveEnemies and ActiveEnemies[id]
  local cues = enemy and AB.UnitCues[enemy]
  if cues then
    for _, kind in ipairs(WindupPriority) do
      local cue = cues[kind]
      if cue and (cue.name == name or cue.loop == name
          or kind == "pose" and cue.name == basePose(enemy, name)) then
        cues[kind] = nil
      end
    end
    if cues.fuseWarning == name then cues.fuseWarning = nil end
  end
  for attacker, marker in pairs(AB.TargetMarkers) do
    if marker.drawn.Id == id and marker.drawn.Anim == name then AB.TargetMarkers[attacker] = nil end
  end
end

local function isWindupAuxiliaryFire(pose, weapon)
  if not pose or not pose.loop then return false end
  for _, auxiliary in pairs(PoseOwners[pose.name].DumbFireWeapons) do
    if weapon == auxiliary then return true end
  end
  return false
end

-- Brimstones and Snakestones fire a weapon without a projectile each time they
-- are hit: all 195 such fires of live120 and live121 came with a hit on them.
local HitFiringCrystals = { HeavyRanged = true, HeavyRangedElite = true,
                            HeavyRangedForked = true, HeavyRangedForkedElite = true }

-- Shots an enemy owns without making a move for them: his own wind-up stays
-- drawn, and he has not just attacked. The god who helps Theseus in his second
-- phase strikes set places in the arena from a thread of its own (TheseusGodAI,
-- EnemyAI.lua:3988), Athena 17 times, 0.06 s apart. The collision weapons (of the
-- Furies and Theseus, and of every other enemy) fire when a body knocked away
-- meets a wall or another one.
local function isBackgroundFire(weapon)
  return type(weapon) == "string" and (string.find(weapon, "^Theseus%a+UpgradePassive$") ~= nil
    or weapon == "HarpyCollisionWeapon" or weapon == "BaseCollisionWeapon")
end

observe("SetAnimation", nil, function(_, args)
  eachDestination(args, drawAnimation, true)
  local id, name = args.DestinationId, args.Name
  local run = CurrentRun
  if id and run and run.Hero then
    if name == "FishingPointActive" or name == "FishingPointActive_NoShadow" then
      fishing.room, fishing.spot = run.CurrentRoom, id
      fishing.phase, fishing.bobber, fishing.resultId = nil, nil, nil
    elseif fishing.room == run.CurrentRoom and id == run.Hero.ObjectId
      and name == "ZagreusInteractionFishing_Start" then
      local x, y = loc(id)
      if cueOnScreen(x, y) then fishing.phase = "casting" end
    elseif fishing.room == run.CurrentRoom and fishing.phase == "casting" and bobberPoses[name] then
      local x, y = loc(id)
      fishing.bobber = cueOnScreen(x, y) and { id = id, graphic = name, pose = bobberPoses[name], drawn = now() } or nil
    elseif id == chefId and name == "ChefGhostChopOnion2_Start" then
      fishing.chefScene, fishing.chefFinished = CurrentDeathAreaRoom, nil
    elseif id == fishing.spot then
      fishing.spot = nil
    elseif fishing.bobber and id == fishing.bobber.id then
      fishing.bobber = nil
    end
  end
  local screen = (ScreenAnchors or {}).WeaponUpgradeScreen
  if screen and args.DestinationId and (args.Name == "EquippedIcon" or args.Name == "Blank") then
    local labels = AB.AspectMenuLabels[screen] or {}
    labels[args.DestinationId] = args.Name
    AB.AspectMenuLabels[screen] = labels
  end
end)
observe("CreateAnimation", nil, function(_, args)
  eachDestination(args, drawAnimation, false)
  if args.DestinationId == fatedListId and args.Name == fatedListNotice then
    fatedList.notice = (MapState and MapState.ActiveObstacles or {})[fatedListId]
  end
  if args.DestinationId == chefId and args.Name == "StatusIconWantsToTalk" then
    fishing.chefIcon = CurrentDeathAreaRoom
  end
  local kits = MapState and MapState.WeaponKits
  if kits and args.Name == "WeaponTitanBlood" and kits[args.DestinationId] then
    AB.AspectKitIcons[kits] = args.DestinationId
  end
end)
observe("StopAnimation", nil, function(_, args)
  if args.Name then eachDestination(args, stopAnimation, args.Name) end
  for _, name in pairs(args.Names or {}) do eachDestination(args, stopAnimation, name) end
  eachDestination(args, function(id)
    if id ~= fatedListId then return end
    if args.Name == fatedListNotice then fatedList.notice = nil end
    for _, name in pairs(args.Names or {}) do
      if name == fatedListNotice then fatedList.notice = nil end
    end
  end)
  if args.DestinationId == chefId and args.Name == "StatusIconWantsToTalk" then
    fishing.chefIcon = nil
  end
  local kits = MapState and MapState.WeaponKits
  if kits and args.Name == "WeaponTitanBlood" and AB.AspectKitIcons[kits] == args.DestinationId then
    AB.AspectKitIcons[kits] = nil
  end
end)

observe("SetAlpha", nil, function(_, args)
  if args.Fraction ~= 0 then return end
  if args.Id == fishing.spot then fishing.spot = nil end
  if fishing.bobber and args.Id == fishing.bobber.id then
    fishing.bobber, fishing.phase = nil, "reeling"
  end
end)

-- The presentation releases movement after the catch banner or chef tally.
-- Something else may still hold him then (UIScripts.lua, FreezeInputKeys): he
-- is free, as a player finds out by moving, once nothing does.
local function fishingReleased()
  if not (fishing.phase or fishing.chefScene) then return end
  local hero = CurrentRun and CurrentRun.Hero
  if not hero or next(hero.FreezeInputKeys or {}) then return end
  if fishing.phase == "casting" or fishing.phase == "reeling" then
    fishing.bobber, fishing.phase = nil, "ready"
  end
  if fishing.chefScene and fishing.chefScene == CurrentDeathAreaRoom then fishing.chefFinished = true end
end
observe("UnfreezePlayerUnit", nil, fishingReleased)
-- A hit ends the cast (Combat.lua:1158); early on no banner and no release follow.
observe("CancelFishing", nil, function()
  if fishing.phase == "casting" then fishing.bobber, fishing.phase = nil, "reeling" end
  fishingReleased()
end)

observe("Flash", nil, function(_, args)
  local enemy = args.Id and activeEnemy(args.Id)
  -- The yellow flash signature from ActivateFusePresentation (CombatPresentation.lua:3637).
  if enemy and enemy.FlashOnFuse and Color and args.Color == Color.Yellow
    and args.Speed == 3 and args.MinFraction == 0 and args.MaxFraction == 0.5 and args.Duration then
    local cues = AB.UnitCues[enemy] or {}
    cues.flashUntil = now() + args.Duration
    AB.UnitCues[enemy] = cues
  end
end)

observe("CreateTargetMarker", function(enemy)
  return enemy.TargetMarkerCreated
end, function(previous, enemy, targetId)
  local hero = CurrentRun and CurrentRun.Hero
  local marker = enemy.TargetMarkerCreated
  if marker and marker ~= previous and hero and targetId == hero.ObjectId
    and activeEnemy(enemy.ObjectId) == enemy then
    AB.TargetMarkers[enemy] = { hero = hero, drawn = marker }
  end
end)
observe("FinishTargetMarker", nil, function(_, enemy) AB.TargetMarkers[enemy] = nil end)

local function readMenuText(_, args)
  local id, label, value = args.Id, args.Text, args.LuaValue
  if not id then return end
  if label == "UseFishingPoint" or label == "Fishing_ChefInteract" then
    fishing.promptId, fishing.promptLabel = id, label
  elseif fishingTitles[label] and (fishing.phase == "casting" or fishing.phase == "reeling") then
    fishing.resultId, fishing.result, fishing.resultAt = id, fishingTitles[label], now()
  end
  local aspectScreen = (ScreenAnchors or {}).WeaponUpgradeScreen
  if aspectScreen then
    local labels = AB.AspectMenuLabels[aspectScreen] or {}
    if label == "SwordWeapon_Unequipped" then
      labels[id] = label
    elseif label == "UI_TraitLevel_Max" then
      labels[id] = 5  -- the base sword row in WeaponUpgradeData.lua:10-17
    elseif label == "Blank" then
      labels[id] = nil
    elseif type(value) == "table" then
      if label == "MetaUpgrade_Available_SuperKeys" or label == "MetaUpgrade_Locked_SuperKeys"
        or label == "UI_TraitLevel" then
        labels[id] = tonumber(value.Amount)
      elseif label == "UI_TraitLevel_Upgrade" then
        -- The hover preview draws old -> next; only the old rank is owned.
        labels[id] = tonumber(value.OldLevel)
      end
    end
    AB.AspectMenuLabels[aspectScreen] = labels
  end
  if type(value) ~= "table" then return end
  if label == "MetaUpgradeMenu_Subtitle_Key" and ActiveScreens and ActiveScreens.MetaUpgrade then
    AB.KeySubtitles[id] = value.CurrentKeys
  elseif label == "MetaUpgrade_Locked_Keys" or label == "RerollPanelMetaUpgrade_ShortTotal" then
    local labels = label == "MetaUpgrade_Locked_Keys" and AB.UnlockLabels or AB.RerollLabels
    if Color and args.Color and type(value.Amount) == "number" then
      labels[id] = { amount = value.Amount, affordable = args.Color ~= Color.CostUnaffordable }
    end
  elseif type(label) == "string" and label:sub(1, 11) == "ChaosCombo_" then
    AB.ChaosTitles[id] = value.Blessing
  end
end
-- Only the templates whose text draws the gift line (HelpText.en.sjson:5412-5425);
-- plain "Use" gets the same data without drawing it.
local runGiftTemplates = {
  NPCInteractText = true,
  GiftUseText = true, SuperGiftUseText = true,
}
observe("CreateTextBox", nil, function(_, args)
  readMenuText(nil, args)
  local id = args.Id
  local questScreen = (ScreenAnchors or {}).QuestLogScreen
  if id and questScreen and ActiveScreens and ActiveScreens.QuestLog then
    local titles = fatedList.titles[questScreen] or {}
    fatedList.titles[questScreen] = titles
    -- The row title's colour gives its state (QuestLogScreen.lua:106-195).
    local colour = args.Color
    if type(colour) == "table" and type(args.Text) == "string" then
      local state
      if Color and colour == Color.Black then state = "collected"
      elseif colour[1] == 245 and colour[2] == 200 and colour[3] == 47 then state = "ready"
      elseif colour[1] == 215 and colour[2] == 215 and colour[3] == 215 then state = "open" end
      if state then titles[id] = { name = args.Text, state = state } end
    end
  end
  local room = CurrentRun and CurrentRun.CurrentRoom
  if not id or not room then return end
  if args.Text == "NewTraitUnlocked_Title" then
    giftBanner = { id = id, room = room }
  end
  runGiftText[id] = nil
  if args.LuaKey ~= "TempTextData" or not runGiftTemplates[args.Text] then return end
  for target, anchor in pairs((ScreenAnchors or {}).UsePrompts or {}) do
    if anchor == id then
      local data = args.LuaValue
      local label = type(data) == "table" and data.GiftAvailable
      local amount = type(data) == "table" and data.GiftResourceAmount
      local offer
      if type(amount) == "number" then
        for _, resource in ipairs({ "GiftPoints", "SuperGiftPoints" }) do
          local icon = GiftIconData and GiftIconData[resource]
          if icon and label == icon.GiftText then
            offer = { resource = resource, amount = amount }
            break
          end
        end
      end
      runGiftText[id] = { room = room, target = target, offer = offer }
      break
    end
  end
end)

local function forgetGiftText(id)
  runGiftText[id] = nil
  if giftBanner and giftBanner.id == id then giftBanner = nil end
end
observe("ModifyTextBox", nil, function(_, args)
  readMenuText(nil, args)
  local titles = fatedList.titles[(ScreenAnchors or {}).QuestLogScreen]
  local title = titles and titles[args.Id]
  -- CashOutQuest keeps the original button and paints its title black.
  if title and Color and args.Color == Color.Black then title.state = "collected" end
  if args.Id and (args.Text ~= nil or args.LuaValue ~= nil) then
    runGiftText[args.Id] = nil
  end
end)
-- MarketScreen.lua:57-244 keeps the screen local and passes it to the input
-- loop only after its offers have been drawn.
observe("HandleScreenInput", function(screen)
  if screen.Name == "Market" then AB.MarketScreen = screen end
end)

-- StoreScripts.lua:463-493 creates the world label on the first update.
-- Later money UI updates only recolour it (UIScripts.lua:804-806).
observe("UpdateCostText", nil, function(_, object, textExists)
  if not textExists and type(object.Cost) == "number" and object.Cost > 0 then
    AB.WareLabels[object.ObjectId] = {
      room = CurrentRun.CurrentRoom, object = object, cost = object.Cost,
    }
  end
end)

observe("DestroyTextBox", nil, function(_, args)
  local function forget(id)
    AB.WareLabels[id] = nil
    forgetGiftText(id)
    local titles = fatedList.titles[(ScreenAnchors or {}).QuestLogScreen]
    if titles then titles[id] = nil end
    if id == fishing.promptId then fishing.promptId = nil end
    if id == fishing.resultId then fishing.resultId = nil end
  end
  if args.Id then forget(args.Id) end
  for _, id in pairs(args.Ids or {}) do forget(id) end
end)

local function forgetDrawnId(id)
  forgetGiftText(id)
  if id == fatedListId then fatedList.notice = nil end
  if id == fishing.spot then fishing.spot = nil end
  if fishing.bobber and id == fishing.bobber.id then fishing.bobber = nil end
  if id == chefId then fishing.chefIcon, fishing.chefScene = nil, nil end
  AB.WareLabels[id] = nil
  AB.FountainReady[id], AB.DuoFrames[id], AB.ChaosTitles[id] = nil, nil, nil
  AB.KeySubtitles[id], AB.UnlockLabels[id], AB.RerollLabels[id] = nil, nil, nil
  local enemy = ActiveEnemies and ActiveEnemies[id]
  if enemy then
    AB.UnitCues[enemy], AB.TargetMarkers[enemy] = nil, nil
    AB.ClearBeam(enemy)
  end
  if AB.Petrified and AB.Petrified.ObjectId == id then AB.Petrified = nil end
  AB.PendingSpawns[id] = nil
end

-- Record the activation request and the engine's resolved effect asset.
-- A presentation request alone is not evidence of a drawn circle.
if type(SpawnUnit) == "function" and not AB.hooked_SpawnUnit then
  AB.hooked_SpawnUnit = true
  local baseSpawnUnit = SpawnUnit
  SpawnUnit = function(args, ...)
    local result = table.pack(baseSpawnUnit(args, ...))
    pcall(function()
      local id = result[1]
      if type(args) == "table" and args.DoActivatePresentation ~= false and type(id) == "number" and id > 0 then
        local ok, fx = pcall(GetThingDataValue, { Id = id, Property = "ActivateFx" })
        AB.PendingSpawns[id] = { startedAt = now(), fx = ok and type(fx) == "string" and fx or nil }
      end
    end)
    return table.unpack(result, 1, result.n)
  end
end

observe("Destroy", nil, function(_, args)
  if args.Id then forgetDrawnId(args.Id) end
  for _, id in pairs(args.Ids or {}) do forgetDrawnId(id) end
end)

-- Enemy attacks (task 014). The swing or projectile is drawn the moment a
-- weapon fires, so "this unit just attacked" and where a shot left from is
-- visible. The game itself registers several OnWeaponFired handlers
-- (Combat.lua:70, 2259; Powers.lua:7, ...); this one only records, never
-- waits and never writes triggerArgs or game state. Projectile positions
-- after launch are not readable (docs/game_state_reference.md section 3),
-- so a shot is exported as origin + direction + age; the policy can learn
-- each projectile's travel from its name.
AB.Fired = AB.Fired or {}
AB.Shots = AB.Shots or {}
AB.BeamFired = setmetatable({}, { __mode = "k" })
-- Drawn Brimstone beam, kept until TotalFuse (see the enemies section).
AB.Brimstones = setmetatable({}, { __mode = "k" })
function AB.ClearBeam(enemy)
  if enemy == nil then return end
  AB.BeamFired[enemy] = nil
  if AB.Brimstones then AB.Brimstones[enemy] = nil end
end
AB.VisibleAttackers = AB.VisibleAttackers or {}
AB.AttackMemory = 2.0  -- seconds of game (world) time

-- Ages use the scheduler's world clock (Main.lua:2, 611-614), so they do not
-- depend on the polling interval (review 016).
function AB.FiredAgo(id)
  local t = AB.Fired[id]
  if t == nil or now() - t > AB.AttackMemory then return nil end
  return ageOf(t)
end

function AB.RecentShots()
  local out, keep = {}, {}
  for _, shot in ipairs(AB.Shots) do
    if now() - shot.time <= AB.AttackMemory then
      keep[#keep + 1] = shot
      out[#out + 1] = { owner = shot.owner, name = shot.name, x = shot.x, y = shot.y, angle = shot.angle,
                        age = ageOf(shot.time) }
    end
  end
  AB.Shots = keep
  return out
end

-- Hero combat events are logging-only. Match hits on the same weapon and
-- engine volley, which the game also uses to match bow shots (Powers.lua:1273).
local function resetLedger()
  AB.Ledger = { heroFires = {}, heroHits = {}, heroDamage = {}, heroHeals = {}, revives = {} }
  AB.FireArgs = setmetatable({}, { __mode = "k" })
  AB.FireKeys = {}
  AB.FireScopes = setmetatable({}, { __mode = "k" })
  AB.PendingParents = {}
end
AB.FireSequence = AB.FireSequence or 0
resetLedger()

local function heroUnit()
  return CurrentRun and CurrentRun.Hero
end

local function currentEvent(row)
  return now() - row.t <= AB.AttackMemory
end

function AB.HeroLedger(info)
  for key, rows in pairs(AB.Ledger) do
    local keep = {}
    for _, row in ipairs(rows) do
      if currentEvent(row) then
        keep[#keep + 1] = row
      elseif key == "heroFires" then
        AB.FireKeys[row] = nil
      end
    end
    AB.Ledger[key] = keep
    info[key] = keep
  end
  for weapon, byVolley in pairs(AB.PendingParents) do
    for volley, pending in pairs(byVolley) do
      if not currentEvent(pending) then byVolley[volley] = nil end
    end
    if next(byVolley) == nil then AB.PendingParents[weapon] = nil end
  end
end

local function recordFire(args, subscriber)
  local hero = heroUnit()
  if not hero or not args.OwnerTable or args.OwnerTable.ObjectId ~= hero.ObjectId
    or type(args.name) ~= "string" then return nil end
  local row = AB.FireArgs[args]
  if row then
    local key = AB.FireKeys[row]
    if key then key[subscriber] = true end
    return row
  end
  local t, weapon, volley = now(), args.name, args.Volley
  if volley ~= nil then
    -- A separate engine subscriber may receive another args table for
    -- the same event. Coalesce only across subscribers on the same shot.
    for i = #AB.Ledger.heroFires, 1, -1 do
      local other = AB.Ledger.heroFires[i]
      if other.t ~= t then break end
      local key = AB.FireKeys[other]
      if other.weapon == weapon and key.volley == volley and not key[subscriber] then
        key[subscriber] = true
        AB.FireArgs[args] = other
        return other
      end
    end
  end

  local parent
  local scope = AB.FireScopes[coroutine.running()]
  local request = scope and scope.request
  if request and request.weapon == weapon and not request.recorded then
    parent, request.recorded = request.parent, true
  elseif volley ~= nil then
    local byVolley = AB.PendingParents[weapon]
    local pending = byVolley and byVolley[volley]
    if pending and currentEvent(pending) then
      parent = pending.id or nil
      byVolley[volley] = nil
    end
  end
  AB.FireSequence = AB.FireSequence + 1
  row = { t = t, weapon = weapon, id = AB.FireSequence, parent = parent }
  AB.FireArgs[args] = row
  AB.FireKeys[row] = { volley = volley, [subscriber] = true }
  AB.Ledger.heroFires[#AB.Ledger.heroFires + 1] = row
  return row
end

observe("CheckPlayerOnFirePowers", function(args)
  local row = recordFire(args, "powers")
  if not row then return end
  local threadId = coroutine.running()
  local previous = AB.FireScopes[threadId]
  AB.FireScopes[threadId] = { fire = row.id }
  return { threadId = threadId, previous = previous, scopes = AB.FireScopes }
end, nil, function(context)
  if context then context.scopes[context.threadId] = context.previous end
end)

local function weaponVolley(args)
  local ok, volley = pcall(GetWeaponProperty, { Id = args.Id, WeaponName = args.Weapon, Property = "Volley" })
  if ok and type(volley) == "number" then return volley end
end

local function warningSource(owner, weapon)
  return owner .. ":" .. weapon
end

local function throwerPose(id)
  local x, y = loc(id)
  local ok, degrees = pcall(GetAngle, { Id = id })
  if type(x) == "number" and type(y) == "number" and ok and type(degrees) == "number" then return x, y, degrees end
end

local function stageGroundWarning(args, kind)
  if not args.Id then return end
  local state = groundWarningState()
  local source = warningSource(args.Id, args.Weapon)
  countGroundWarning(state, source, "request")
  local queue = state.pending[source] or {}
  state.pending[source] = queue
  -- Artemis has 42 slots, so one complete salvo must fit before callbacks drain.
  local limit = TheseusWarnings[kind] and 48 or GroundWarningQueueLimit
  if queue.suppression or #queue >= limit then
    -- Untracked requests may still launch. Keep this source suppressed
    -- for the room because the remaining queue cannot prove it drained.
    queue.suppression = queue.suppression or "overflow"
    countGroundWarning(state, source, queue.suppression)
    return
  end
  local x, y
  if liveId(args.DestinationId) then x, y = loc(args.DestinationId) end
  if type(x) ~= "number" or type(y) ~= "number" then
    x, y = nil, nil
    countGroundWarning(state, source, "missingDestination")
  end
  local before = weaponVolley(args)
  if before == nil and not args.AutoEquip then
    countGroundWarning(state, source, "missingVolleyBefore")
  end
  local tail = queue[#queue]
  local expected = math.max(before or 0, tail and tail.expected or 0) + 1
  local firstEquip = args.AutoEquip == true and before == nil and not tail
    and not state.diagnostics[source].launchEvent
  local request = { state = state, source = source, kind = kind, owner = args.Id,
                    weapon = args.Weapon, before = before, expected = expected, x = x, y = y,
                    firstEquip = firstEquip,
                    readable = before ~= nil or args.AutoEquip == true, staged = now() }
  if kind == "GrenadierWeapon" then
    local fromX, fromY, degrees = throwerPose(args.Id)
    request.pose = degrees and { x = fromX, y = fromY, degrees = degrees }
  end
  queue[#queue + 1] = request
  countGroundWarning(state, source, "queued")
  return request
end

local function placeBotherRing(request)
  -- Where the Bother's marker is drawn and until when. The thrower stands still
  -- and does not turn from 0.05 s before a launch to 0.05 s after it (54
  -- recorded ones). A notice that comes later, or finds it otherwise, says
  -- neither when the bomb was thrown nor whereto: no row then.
  local pose, x, y, degrees = request.pose, throwerPose(request.owner)
  if not pose or not degrees or now() - request.staged > BotherNotice or math.abs(x - pose.x) > 1
    or math.abs(y - pose.y) > 1 or math.abs((degrees - pose.degrees + 180) % 360 - 180) > 1 then return false end
  local reach = math.sqrt((request.x - x) ^ 2 + (request.y - y) ^ 2)
  request.ringX = x + math.cos(math.rad(degrees)) * (reach + BotherBarrel)
  request.ringY = y - math.sin(math.rad(degrees)) * (reach + BotherBarrel)
  -- Counted from the request: the notice may be some frames behind the launch.
  request.lasts = request.staged - now() + math.sqrt(2 * (reach * math.sqrt(3) + 101) / 1000) + BotherTimeSlack
  return true
end

local function publishGroundWarning(request)
  local state = groundWarningState()
  if state ~= request.state or not request.drawn or not request.accepted or request.dead then return end
  if state.pending[request.source].suppression then return end
  request.published = true
  countGroundWarning(state, request.source, "published")
end

local function matchesRequestVolley(request, volley)
  if not request.firstEquip then return volley == request.expected end
  local after = request.after
  return after == nil or volley == after or volley == after + 1
end

local function confirmGroundWarning(owner, weapon, kind, args)
  local state = groundWarningState()
  local source = warningSource(owner, weapon)
  local volley = args.Volley
  countGroundWarning(state, source, "launchEvent")
  local god = TheseusWarnings[kind]
  if (god and god.projectile or kind) ~= args.ProjectileName then
    countGroundWarning(state, source, "projectileMismatch")
    return
  elseif type(volley) ~= "number" then
    countGroundWarning(state, source, "missingEventVolley")
    return
  end
  local queue = state.pending[source]
  if queue and queue.lastVolley and volley <= queue.lastVolley then
    countGroundWarning(state, source, "duplicateOrOlderLaunch")
    return
  end
  local request = queue and table.remove(queue, 1)
  if not request then
    countGroundWarning(state, source, "noMatchingRequest")
    return
  end
  queue.lastVolley = volley
  countGroundWarning(state, source, "popped")

  -- Volley numbers successful launches. An overlapping request can inherit
  -- a dropped request's number, and the callback exposes no projectile ID.
  -- FireWeaponFromUnit passes a zero target vector (Game.macOS:0x1003272f8)
  -- for these weapons. PostFire can report it as TargetX = TargetY = 0.
  local x, y = args.TargetX, args.TargetY
  local hasTarget = type(x) == "number" and type(y) == "number" and (x ~= 0 or y ~= 0)
  local targetMatches = hasTarget and request.x and math.abs(x - request.x) < 0.1
    and math.abs(y - request.y) < 0.1
  local volleyMatches = matchesRequestVolley(request, volley)
  if request.firstEquip then
    -- AutoEquip can pick up a pooled gun whose counter already exceeds zero.
    -- Confirm against the named gun's counter and the baseline read on return.
    local current = weaponVolley({ Id = owner, Weapon = weapon })
    volleyMatches = volleyMatches and (current == volley or (current == nil and volley == 1))
  end
  if god and hasTarget then countGroundWarning(state, source, "eventTarget") end
  -- With requests still waiting, only an event that names its target proves
  -- that it is the oldest one's. Without (as documented above) a salvo whose
  -- events come late publishes nothing; the live check counts how often.
  if queue.suppression or queue.desynchronised or (#queue > 0 and not (god and targetMatches))
    or not request.readable or not request.x
    or not volleyMatches or (hasTarget and not targetMatches) then
    queue.desynchronised = true
    countGroundWarning(state, source, "desync")
  elseif kind == "GrenadierWeapon" and not placeBotherRing(request) then
    countGroundWarning(state, source, "noRing")
  elseif not request.dead then
    request.volley = volley
    if god then request.lasts = god.fuse end
    request.drawn = now()
    state.drawn[#state.drawn + 1] = request
    publishGroundWarning(request)
  end
  if #queue == 0 then queue.desynchronised = nil end
end

observe("FireWeaponFromUnit", function(args)
  -- ProcessAttackSlots calls here only for a selected slot, then destroys
  -- the destination (EnemyAI.lua:2479-2530),
  -- and a Bother can target the live hero. Copy the requested destination
  -- before fire, then require a matching native launch.
  local kind = GroundWarningWeapons[args.Weapon]
  if kind then return { warning = stageGroundWarning(args, kind) } end
  local scope = AB.FireScopes[coroutine.running()]
  local hero = heroUnit()
  if not scope or not hero or args.Id ~= hero.ObjectId or type(args.Weapon) ~= "string" then return end
  local request = { parent = scope.fire, weapon = args.Weapon, before = weaponVolley(args), seq = AB.FireSequence }
  local context = { request = request, scope = scope, previous = scope.request, generation = AB.Gen }
  scope.request = request
  return context
end, nil, function(context, ok, args)
  if not context then return end
  if not context.scope then
    local warning = context.warning
    local state = groundWarningState()
    if not warning or warning.state ~= state then return end
    local after = ok and weaponVolley(args) or nil
    local before = warning.before or 0
    -- AutoEquip can leave the first volley unreadable until the launch.
    local firstQueued = args.AutoEquip and warning.before == nil and after == nil
    local equipBaseline = warning.firstEquip and after ~= nil and after >= 0
    if not ok or (warning.firstEquip and warning.volley and after ~= nil and warning.volley ~= after)
      or (not firstQueued and not equipBaseline and after ~= before and after ~= before + 1) then
      local queue = state.pending[warning.source]
      -- The native launch can survive a rejected observer result. A Lua
      -- queue drain therefore cannot restore alignment before a room reset.
      queue.suppression = queue.suppression or "suppressedAfterRejection"
      for index, pending in ipairs(queue) do
        if pending == warning then
          table.remove(queue, index)
          break
        end
      end
      countGroundWarning(state, warning.source, not ok and "fireError" or "unexpectedVolleyAfter")
      return
    end
    warning.after = after
    if equipBaseline and after > 1 then
      countGroundWarning(state, warning.source, "autoEquipBaseline")
    else
      countGroundWarning(state, warning.source, after == before + 1 and "advancedOnReturn" or "queuedOnReturn")
    end
    warning.accepted = true
    publishGroundWarning(warning)
    return
  end
  context.scope.request = context.previous
  local request = context.request
  if not ok or context.generation ~= AB.Gen or request.recorded or request.before == nil then return end
  local volley = weaponVolley(args)
  if volley ~= request.before + 1 then return end
  -- A callback can also run on a different coroutine before the call returns.
  local match
  for i = #AB.Ledger.heroFires, 1, -1 do
    local row = AB.Ledger.heroFires[i]
    if row.id <= request.seq then break end
    if row.weapon == request.weapon and AB.FireKeys[row].volley == volley then
      if match then return end
      match = row
    end
  end
  if match then
    if not match.parent then match.parent = request.parent end
    return
  end
  -- The callback may arrive after the engine call returns. Save the parent
  -- against the confirmed increment, never the most recent swing by time.
  local byVolley = AB.PendingParents[request.weapon] or {}
  local previous = byVolley[volley]
  local parent = request.parent
  if previous and currentEvent(previous) then parent = false end
  byVolley[volley] = { t = now(), id = parent }
  AB.PendingParents[request.weapon] = byVolley
end)

local function matchingFire(weapon, volley)
  if not weapon or volley == nil then return nil end
  local id
  for _, fire in ipairs(AB.Ledger.heroFires) do
    if fire.weapon == weapon and currentEvent(fire) and AB.FireKeys[fire].volley == volley then
      if id then return nil end  -- volley reuse is ambiguous
      id = fire.id
    end
  end
  return id
end

observe("DamageEnemy", function(victim, args)
  local hero = heroUnit()
  if hero and victim ~= hero
    and (args.AttackerId == hero.ObjectId or args.AttackerTable == hero or args.ProjectileDeflected) then
    return { t = now(), victim = victim.ObjectId, weapon = args.SourceWeapon,
             projectile = args.SourceProjectile,
             fire = not args.ProjectileDeflected and matchingFire(args.SourceWeapon, args.ProjectileVolley) or nil }
  end
end, function(row, victim, args)
  if row and type(args.DamageAmount) == "number" and args.DamageAmount > 0 then
    row.amount = args.DamageAmount
    AB.Ledger.heroHits[#AB.Ledger.heroHits + 1] = row
  end
end)

local function pips(hero)
  return hero.LastStands and TableLength(hero.LastStands) or 0
end

-- DamageHero runs after Damage applies the HP floor and before Last Stand.
-- Capture the HP before Damage so overkill and HP floors charge actual loss.
local damageStart = setmetatable({}, { __mode = "k" })
observe("Damage", function(victim, args)
  if victim == heroUnit() and victim and args then
    local previous = damageStart[args]
    damageStart[args] = victim.Health
    return previous
  end
end, nil, function(previous, _, victim, args)
  if victim == heroUnit() and args then damageStart[args] = previous end
end)
observe("DamageHero", function(victim, args)
  if victim ~= heroUnit() or type(args.DamageAmount) ~= "number" or args.DamageAmount <= 0 then return end
  local attacker = args.AttackerTable or (EnemyData and EnemyData[args.AttackerName])
  local rows = AB.Ledger.heroDamage
  local neutral = attacker ~= nil and attacker.DamageType == "Neutral"
  local before = damageStart[args]
  local lost = before and math.max(0, before - math.max(0, victim.Health)) or args.DamageAmount
  heroDamageTotal = heroDamageTotal + lost
  if neutral then neutralDamageTotal = neutralDamageTotal + lost end
  rows[#rows + 1] = { t = now(), attacker = args.AttackerName or (attacker and attacker.Name),
                     weapon = args.SourceWeapon, effect = args.EffectName,
                     neutral = neutral, hpLost = lost,
                     -- The game's own front and rear flags (Combat.lua:467-471): for
                     -- judging the Bracer from the logs, never policy input.
                     front = args.HitArmor and true or nil, back = args.HitVulnerability and true or nil,
                     amount = args.DamageAmount, hpAfter = victim.Health, pipsAfter = pips(victim) }
end)

observe("Heal", function(victim)
  if victim and victim == heroUnit() then return victim.Health end
end, function(before, victim, args)
  if before and (args.ActualHealAmount or 0) > 0 and victim.Health > before then
    local rows = AB.Ledger.heroHeals
    rows[#rows + 1] = { t = now(), source = args.SourceName or args.AttackerName or "Unknown",
                       amount = args.ActualHealAmount }
  end
end)

observe("PlayerLastStandHeal", function(victim)
  if victim == heroUnit() then
    local rows = AB.Ledger.revives
    local remaining = pips(victim)
    reviveTotal = reviveTotal + 1
    if remaining == 0 then lastReviveTotal = lastReviveTotal + 1 end
    rows[#rows + 1] = { t = now(), pipsAfter = remaining }
  end
end)

OnWeaponFired{ function(triggerArgs)
  -- Probe 163 records first, in its own pcall, so a probe error cannot skip
  -- the game-facing bookkeeping below and a bookkeeping error cannot skip
  -- the probe. The switch is read inside the probe.
  if AB.Probe163OnFire then pcall(AB.Probe163OnFire, triggerArgs) end
  pcall(function()
    local owner = triggerArgs.OwnerTable
    local hero = heroUnit()
    if owner == nil or owner.ObjectId == nil or hero == nil then return end
    if owner.ObjectId == hero.ObjectId then
      recordFire(triggerArgs, "event")
      return
    end
    local weapon = triggerArgs.name
    local kind = GroundWarningWeapons[weapon]
    if kind then confirmGroundWarning(owner.ObjectId, weapon, kind, triggerArgs) end
    local enemy = ActiveEnemies and ActiveEnemies[owner.ObjectId]
    local cues = enemy and AB.UnitCues[enemy]
    -- A crystal that is hit has not attacked (299).
    local struck = enemy and triggerArgs.ProjectileName == nil and HitFiringCrystals[enemy.Name]
    local background = isBackgroundFire(weapon)
    if cues and not background then
      if not isWindupAuxiliaryFire(cues.pose, weapon) then cues.pose = nil end
      cues.fx, cues.warning = nil, nil
    end
    -- Only attackers the policy can see (listed as enemies or traps in the
    -- latest snapshot) count as "just attacked"; lava tiles, allies and
    -- auxiliary weapon owners are excluded (review 016, critical).
    -- A ballista or spear that has since left the screen is not a launch
    -- the player is watching: judge that at this moment, not from the
    -- previous snapshot (review 141).
    local seenLaunch = AB.VisibleAttackers[owner.ObjectId]
    if enemy and aimedTrap(tostring(enemy.Name)) then
      -- Drawn, like the units the snapshot exports, and inside the inset
      -- at this instant. An invisible statue in range is not a seen launch.
      local x, y = loc(owner.ObjectId)
      seenLaunch = activeEnemy(owner.ObjectId) ~= nil and cueOnScreen(x, y)
    end
    if seenLaunch and not background and not struck then
      AB.Fired[owner.ObjectId] = now()
    end
    -- A Brimstone launch counts only while that crystal is drawn and inside
    -- the same inset as a trap, judged now (review 141), not from the
    -- previous snapshot's VisibleAttackers list.
    local brim = enemy and (enemy.Name == "HeavyRanged" or enemy.Name == "HeavyRangedElite")
    if brim and triggerArgs.ProjectileName == "HeavyRangedWeapon" then
      local x, y = loc(owner.ObjectId)
      if activeEnemy(owner.ObjectId) ~= nil and cueOnScreen(x, y) then
        local t = now()
        AB.BeamFired[enemy] = t
        local hx, hy = loc(hero.ObjectId)
        local aim = angle(owner.ObjectId) or 0
        if x ~= nil and hx ~= nil then aim = math.deg(math.atan2(-(hy - y), hx - x)) end
        -- Initial bearing only. The policy turns and clips this estimate.
        AB.Brimstones[enemy] = { t = t, x = x, y = y, bearing = aim }
      end
    end
    if triggerArgs.ProjectileName == "SplitShotWeapon"
      and enemy and (enemy.Name == "SplitShotUnit" or enemy.Name == "SplitShotUnitElite")
      and activeEnemy(owner.ObjectId) then
      local x, y = loc(owner.ObjectId)
      local bearing = angle(owner.ObjectId)
      if bearing ~= nil then
        noteSplitShot({ kind = "launch", x = x, y = y,
                        bearing = bearing, elite = enemy.Name == "SplitShotUnitElite",
                        launchUnit = enemy.Name })
      end
    end
    if triggerArgs.ProjectileName ~= nil then
      local x, y = loc(owner.ObjectId)
      if x ~= nil then
        AB.Shots[#AB.Shots + 1] = { owner = owner.ObjectId, name = tostring(triggerArgs.ProjectileName),
                                    x = round1(x), y = round1(y), angle = angle(owner.ObjectId), time = now() }
        if #AB.Shots > 32 then table.remove(AB.Shots, 1) end
      end
    end
  end)
end }

-- Registered once per Lua state: a reload of this file would otherwise add a
-- second handler over the same AB.GroundWarnings, and one death would retire
-- two overlapping decals (Codex review 050, P3). The handler reads only AB, so
-- the first load's closure serves later loads too.
if OnProjectileDeath ~= nil and not AB.GroundWarningDeathHook then
  AB.GroundWarningDeathHook = true
  OnProjectileDeath{ function(args)
    if AB.Probe163OnDeath then pcall(AB.Probe163OnDeath, args) end
    pcall(function()
      -- Same single hook as the ground warnings (a second one doubles
      -- every death). The beam's graphic ends with the projectile.
      if args.name == "HeavyRangedWeapon" then AB.ClearBeam(args.AttackerTable) end
      if args.name == "SplitShotWeapon" then
        local owner = args.AttackerTable
        if owner and (owner.Name == "SplitShotUnit" or owner.Name == "SplitShotUnitElite") then
          noteSplitShot({ kind = "pop", x = args.LocationX, y = args.LocationY })
        end
      end
      if args.name == "LavaSplash" or args.name == "EliteLavaSplash"
        or args.name == "HydraLavaSpit" or args.name == "HydraLavaSpitAccurate" then
        local run = CurrentRun
        local room = run and run.CurrentRoom
        local hero = run and run.Hero
        local x, y = args.LocationX, args.LocationY
        if room and room.Encounter and room.Encounter.InProgress and hero and not hero.IsDead
          and type(x) == "number" and type(y) == "number" then
          -- Inset from the 960 by 540 half-extents at unit zoom to
          -- allow for roughly 110 units of camera lag at impact.
          if cueOnScreen(x, y) then
            local landings = AB.MagmaLandings
            if not landings or landings.room ~= room then
              landings = { room = room, rows = {} }
              AB.MagmaLandings = landings
            end
            landings.rows[#landings.rows + 1] = { x = round1(x), y = round1(y), time = now() }
          end
        end
      end
      -- Combat.lua's death event includes the source, name and world position.
      -- If strikes overlap, retire the oldest matching decal first.
      local owner = args.AttackerTable and args.AttackerTable.ObjectId
      if owner == nil or type(args.LocationX) ~= "number" or type(args.LocationY) ~= "number" then return end
      local state = groundWarningState()
      local drawn = state.drawn
      local volley = args.ProjectileVolley
      local god = TheseusWarnings[args.WeaponName]
      if god and args.name == god.projectile then
        -- Keep actual strike centres for comparing the launch rows to the clip.
        local impacts = state.impacts
        impacts[#impacts + 1] = { kind = args.WeaponName, volley = volley, owner = owner,
          x = round1(args.LocationX), y = round1(args.LocationY), time = now() }
        if #impacts > 48 then table.remove(impacts, 1) end
        if type(volley) == "number" and volley < 0 then volley = nil end
      end
      if args.name == "GrenadierWeapon" then
        -- This event has no volley number (-1). Of that thrower's markers that
        -- lie where the bomb ended, the one whose time is up goes: a later
        -- throw from nearer can land first.
        local ended, off
        for i, warning in ipairs(drawn) do
          if warning.owner == owner and warning.ringX and math.abs(warning.ringX - args.LocationX) < BotherEndSlack
            and math.abs(warning.ringY - args.LocationY) < BotherEndSlack then
            local late = math.abs(now() - warning.drawn - (warning.lasts - BotherTimeSlack))
            if not off or late < off then ended, off = i, late end
          end
        end
        if ended then
          countGroundWarning(state, table.remove(drawn, ended).source, "projectileDeath")
        end
        return
      end
      local function matches(warning)
        local spec = TheseusWarnings[warning.kind]
        if spec then
          if warning.owner ~= owner or args.WeaponName ~= warning.weapon or args.name ~= spec.projectile then
            return false
          end
          -- The event never says which volley ended (-1 in every recording), so
          -- a scattered strike has nothing to be paired by: its row runs out.
          if spec.scattered then return false end
        end
        return warning.owner == owner and (spec or warning.kind == args.name) and warning.x
          and (args.WeaponName == nil or args.WeaponName == warning.weapon)
          and math.abs(warning.x - args.LocationX) < 0.1 and math.abs(warning.y - args.LocationY) < 0.1
      end
      for i, warning in ipairs(drawn) do
        if matches(warning) and (volley == nil or warning.volley == volley) then
          table.remove(drawn, i)
          warning.dead = true
          countGroundWarning(state, warning.source, "projectileDeath")
          return
        end
      end
      -- A deferred launch notification can arrive after its death. Mark
      -- matching staged requests conservatively and let the launch drain
      -- the FIFO normally, so a dead strike cannot be published or reassigned.
      for _, queue in pairs(state.pending) do
        for _, warning in ipairs(queue) do
          if not warning.dead and matches(warning) and (volley == nil or matchesRequestVolley(warning, volley)) then
            warning.dead = true
            countGroundWarning(state, warning.source, "deathBeforeLaunch")
          end
        end
      end
    end)
  end }
end

OnAnyLoad{ function(triggerArgs)
  AB.Gen = AB.Gen + 1
  AB.MagmaLandings = nil
  AB.SplitShotEvents = {}
  enemyDeaths = {}
  AB.ExitingWareRoom = nil
  resetGroundWarnings(CurrentRun and CurrentRun.CurrentRoom)
  AB.Fired, AB.Shots, AB.VisibleAttackers = {}, {}, {}  -- ids are per map
  AB.PendingSpawns = {}
  AB.BeamFired = setmetatable({}, { __mode = "k" })
  AB.Brimstones = setmetatable({}, { __mode = "k" })
  resetCues()
  -- RoomManager registers its load handler before this bridge. Preserve new
  -- labels it already drew and count them for the shop diagnostics.
  local labels = 0
  local room = CurrentRun and CurrentRun.CurrentRoom
  for _, label in pairs(AB.WareLabels) do
    if label.room == room then labels = labels + 1 end
  end
  AB.WareLabelsAtLoad = labels
  resetLedger()
  AB.SpeedDirty = AB.Speed ~= 1.0  -- re-apply after every map load
  if AB.Probe163OnLoad then pcall(AB.Probe163OnLoad) end
  thread(AB.Loop, AB.Gen)
end }

-- BEGIN probe 163 ----------------------------------------------------------------
-- Read-only, from handoff 163. Output is info.probe163 only, never obs. Keep it:
-- ShotView (agent/env/shot_view.py, handoff 168) makes the policy's gated rows of
-- enemy shots from its launches, deaths and reflects. With this block deleted or
-- AB.Probe163Enabled = false there are no such rows, and no error says so. The
-- rest (ids, follow, keys, dashes) is logging for the probe report.
-- No engine write, no ExpireProjectiles, no SetThingProperty, no wait.
AB.Probe163Enabled = true
do
  local KEEP_S, KEEP_N, SEND_N, SNAP_CAP = 6.0, 256, 3, 32
  local ID_GAP_S, DASH_N, FOLLOW_N = 1.0, 50, 5
  local ID_EXAMINE, ID_MATCH_CAP, ID_GETNAME_CAP = 2000, 8, 100
  local ID_QUOTA = {
    LightRangedWeapon = 7, SpreadShotWeapon = 7, RangedBurrowerWeapon = 6,
  }
  local ID_GROUPS = { "FX_Standing_Add", "FX_Standing_Top", "FX_Add_Top", "Standing" }
  local DASH_WEAPONS = { RushWeapon = true, RamWeapon = true }
  local MISSING_NAME_CAP = 64

  local state = {
    launches = {}, deaths = {}, reflects = {},
    launchSeq = 0, deathSeq = 0, reflectSeq = 0,
    overflowLaunch = 0, overflowDeath = 0, overflowReflect = 0,
    lostLaunch = 0, lostDeath = 0, lostReflect = 0, lostFollow = 0,
    skipLaunchNoOwner = 0, skipLaunchNoProjectile = 0,
    skipDeathHero = 0, skipDeathNoLocation = 0, missingAttacker = 0,
    missingAttackerByName = {}, missingAttackerOther = 0,
    idRows = {}, idUsed = {
      LightRangedWeapon = 0, SpreadShotWeapon = 0, RangedBurrowerWeapon = 0,
    },
    lastIdT = nil, scan = nil, follow = {}, followRows = {},
    keys = {}, keysSent = 0, dashes = {}, dashSent = 0, dashLen = 0,
  }

  local function reset()
    state.launches, state.deaths, state.reflects = {}, {}, {}
    state.follow, state.followRows = {}, {}
    state.scan = nil
    state.lastIdT = nil
  end

  -- Event fields go to the JSON encoder, which has no cycle check: a table in
  -- one would lose the whole snapshot, obs included.
  local function scalar(v)
    local kind = type(v)
    if kind == "number" or kind == "string" or kind == "boolean" then return v end
    if v == nil then return nil end
    return "<" .. kind .. ">"
  end

  local function countUnsent(buf)
    local n = 0
    for _, row in ipairs(buf) do
      if (row.sent or 0) == 0 then n = n + 1 end
    end
    return n
  end

  local function roomName()
    local run = CurrentRun
    local room = run and run.CurrentRoom
    return room and scalar(room.Name) or nil
  end

  local function heroId()
    local hero = CurrentRun and CurrentRun.Hero
    return hero and hero.ObjectId
  end

  local function push(buf, row, overflowKey, lostKey)
    buf[#buf + 1] = row
    if #buf > KEEP_N then
      local dropped = table.remove(buf, 1)
      state[overflowKey] = state[overflowKey] + 1
      if (dropped.sent or 0) == 0 then
        state[lostKey] = state[lostKey] + 1
      end
    end
  end

  local function prune(buf, lostKey)
    local keep, t = {}, now()
    for _, row in ipairs(buf) do
      if t - row.t <= KEEP_S then keep[#keep + 1] = row
      elseif (row.sent or 0) == 0 then state[lostKey] = state[lostKey] + 1 end
    end
    return keep
  end

  local function sketchArgs(args)
    local keys = {}
    if type(args) ~= "table" then return keys end
    for k, v in pairs(args) do
      keys[#keys + 1] = { k = tostring(k), t = type(v) }
    end
    table.sort(keys, function(a, b) return a.k < b.k end)
    return keys
  end

  local function noteKeys(slot, args)
    if state.keys[slot] == nil then
      state.keys[slot] = sketchArgs(args)
      state.keysSent = 0
    end
  end

  local function collectIds(raw)
    local ids, held = {}, 0
    if type(raw) ~= "table" then return ids, 0 end
    for _, id in pairs(raw) do
      held = held + 1
      if type(id) == "number" then ids[#ids + 1] = id end
    end
    table.sort(ids, function(a, b) return a > b end)
    return ids, held
  end

  local function frenzyOf(owner)
    local attrs = owner and owner.EliteAttributes
    if type(attrs) ~= "table" then return false, nil end
    local list = {}
    for _, name in pairs(attrs) do
      if type(name) == "string" then
        list[#list + 1] = name
      end
    end
    local frenzy = false
    for _, name in ipairs(list) do
      if name == "Frenzy" then frenzy = true end
    end
    return frenzy, list
  end

  local function victimKind(triggeredById, hid)
    if triggeredById == nil then return "none" end
    if hid ~= nil and triggeredById == hid then return "hero" end
    if ActiveEnemies and ActiveEnemies[triggeredById] then return "enemy" end
    return "other"
  end

  local function slowMotion()
    local changes = MapState and MapState.SimSpeedChanges
    if type(changes) ~= "table" then return nil end
    return next(changes) ~= nil
  end

  function AB.Probe163OnLoad()
    if not AB.Probe163Enabled then return end
    state.lostLaunch = state.lostLaunch + countUnsent(state.launches)
    state.lostDeath = state.lostDeath + countUnsent(state.deaths)
    state.lostReflect = state.lostReflect + countUnsent(state.reflects)
    state.lostFollow = state.lostFollow + countUnsent(state.followRows)
    reset()
  end

  function AB.Probe163OnFire(args)
    if not AB.Probe163Enabled or type(args) ~= "table" then return end
    local owner = args.OwnerTable
    local hid = heroId()
    if owner == nil or owner.ObjectId == nil then
      state.skipLaunchNoOwner = state.skipLaunchNoOwner + 1
      noteKeys("fireEnemy", args)
      return
    end
    if hid ~= nil and owner.ObjectId == hid then
      noteKeys("fireHero", args)
      if DASH_WEAPONS[args.name] and #state.dashes < DASH_N then
        local danger = args.NearbyDangerId
        local exists = nil
        if type(danger) == "number" then
          local ok, value = pcall(IdExists, { Id = danger })
          if ok then exists = value == true end
        end
        state.dashes[#state.dashes + 1] = {
          t = now(), weapon = scalar(args.name), nearbyDangerId = scalar(danger), idExists = exists,
        }
      end
      return
    end
    noteKeys("fireEnemy", args)
    if args.ProjectileName == nil then
      state.skipLaunchNoProjectile = state.skipLaunchNoProjectile + 1
      return
    end
    local x, y = loc(owner.ObjectId)
    local hx, hy = nil, nil
    if hid ~= nil then hx, hy = loc(hid) end
    local frenzy, attrs = frenzyOf(owner)
    state.launchSeq = state.launchSeq + 1
    push(state.launches, {
      seq = state.launchSeq, t = now(), sent = 0,
      weapon = scalar(args.name), projectile = tostring(args.ProjectileName),
      volley = scalar(args.Volley), fireIndex = scalar(args.FireIndex),
      owner = scalar(owner.ObjectId), ownerName = scalar(owner.Name),
      x = x, y = y, angle = angle(owner.ObjectId),
      heroX = hx, heroY = hy, room = roomName(),
      speed = AB.Speed, slow = slowMotion(),
      elite = owner.IsElite == true, frenzy = frenzy,
      eliteAttrs = attrs, eliteSpeed = scalar(owner.EliteAdditionalSpeedMultiplier),
    }, "overflowLaunch", "lostLaunch")
  end

  function AB.Probe163OnDeath(args)
    if not AB.Probe163Enabled or type(args) ~= "table" then return end
    noteKeys("death", args)
    local attacker = args.AttackerTable
    local hid = heroId()
    local owner = attacker and attacker.ObjectId
    local heroOwned = hid ~= nil and owner == hid
    if heroOwned and not args.IsDeflected then
      state.skipDeathHero = state.skipDeathHero + 1
      return
    end
    -- An enemy shot the hero deflected may be credited to the hero. Keep it,
    -- without an owner, so the report joins it on volley and weapon.
    if heroOwned then owner = nil end
    if owner == nil and not heroOwned then
      state.missingAttacker = state.missingAttacker + 1
      local key = tostring(args.WeaponName or args.name or "?")
      local counts = state.missingAttackerByName
      if counts[key] ~= nil or (function()
        local n = 0
        for _ in pairs(counts) do n = n + 1 end
        return n < MISSING_NAME_CAP
      end)() then
        counts[key] = (counts[key] or 0) + 1
      else
        state.missingAttackerOther = state.missingAttackerOther + 1
      end
    end
    if type(args.LocationX) ~= "number" or type(args.LocationY) ~= "number" then
      state.skipDeathNoLocation = state.skipDeathNoLocation + 1
      return
    end
    -- The game's scripts test these flags for truth, not for `true`.
    state.deathSeq = state.deathSeq + 1
    push(state.deaths, {
      seq = state.deathSeq, t = now(), sent = 0,
      name = scalar(args.name), weapon = scalar(args.WeaponName),
      volley = scalar(args.ProjectileVolley), fireIndex = scalar(args.FireIndex),
      x = args.LocationX, y = args.LocationY, angle = scalar(args.Angle),
      deflected = args.IsDeflected and true or false,
      killedVictim = args.KilledVictim and true or false,
      invulnerableImpact = args.InvulnerableImpact and true or false,
      lastProjectileDeath = args.LastProjectileDeath and true or false,
      triggeredById = scalar(args.triggeredById),
      victim = victimKind(args.triggeredById, hid),
      heroOwned = heroOwned,
      owner = scalar(owner), onHero = hid ~= nil and args.triggeredById == hid,
      room = roomName(),
    }, "overflowDeath", "lostDeath")
  end

  function AB.Probe163OnReflect(args)
    if not AB.Probe163Enabled or type(args) ~= "table" then return end
    noteKeys("reflect", args)
    state.reflectSeq = state.reflectSeq + 1
    push(state.reflects, {
      seq = state.reflectSeq, t = now(), sent = 0,
      name = scalar(args.name or args.ProjectileName),
      attackerId = scalar(args.AttackerId), triggeredById = scalar(args.triggeredById),
      volley = scalar(args.ProjectileVolley or args.Volley),
    }, "overflowReflect", "lostReflect")
  end

  local function takeUnsent(buf)
    local out = {}
    for _, row in ipairs(buf) do
      if (row.sent or 0) < SEND_N then
        local copy = {}
        for k, v in pairs(row) do
          if k ~= "sent" then copy[k] = v end
        end
        out[#out + 1] = copy
        row.sent = (row.sent or 0) + 1
        if #out >= SNAP_CAP then break end
      end
    end
    return out
  end

  local function projectileStillExists(name)
    local ok, exists = pcall(ProjectileExists, { Names = { name } })
    if not ok then return nil, false end
    return exists == true, true
  end

  local function finishGroup(scan, group)
    local sample = scan.sample
    local shotAge = ageOf(scan.shotT)
    local exists, existsOk = projectileStillExists(scan.projectile)
    sample[group] = scan.found
    sample[group .. "Held"] = scan.held
    sample[group .. "Examined"] = scan.examined
    sample[group .. "NameFail"] = scan.nameFail
    sample[group .. "Incomplete"] = scan.examined < scan.held or scan.held > ID_EXAMINE
    sample[group .. "Ok"] = scan.groupOk
    sample[group .. "AgeStart"] = scan.ageStart
    sample[group .. "AgeEnd"] = shotAge
    sample[group .. "ExistsEnd"] = exists
    sample[group .. "ExistsEndOk"] = existsOk
    -- An empty list is evidence only if every id was read without an error
    -- and the shot was still alive at the end.
    sample[group .. "EmptyValid"] = #scan.found == 0 and exists == true
      and scan.groupOk == true and scan.nameFail == 0
      and not sample[group .. "Incomplete"]
  end

  local function startGroup(scan, group)
    scan.group = group
    scan.found, scan.examined, scan.nameFail = {}, 0, 0
    scan.ageStart = ageOf(scan.shotT)
    local ok, raw = pcall(GetIds, { Name = group })
    scan.groupOk = ok
    if ok then
      scan.ids, scan.held = collectIds(raw)
    else
      scan.ids, scan.held = {}, 0
    end
    scan.cursor = 1
  end

  local function continueScan()
    local scan = state.scan
    if scan == nil then return end
    local budget = ID_GETNAME_CAP
    -- One group per snapshot, at most 100 GetName calls.
    while scan.group ~= nil and budget > 0 do
      if scan.cursor > #scan.ids or scan.examined >= ID_EXAMINE then
        finishGroup(scan, scan.group)
        scan.groupIndex = scan.groupIndex + 1
        if scan.groupIndex > #ID_GROUPS then
          scan.group = nil
        else
          scan.pendingGroup = ID_GROUPS[scan.groupIndex]
          scan.group = nil
        end
        break
      else
        local id = scan.ids[scan.cursor]
        scan.cursor = scan.cursor + 1
        scan.examined = scan.examined + 1
        budget = budget - 1
        local ok, name = pcall(GetName, { Id = id })
        if not ok then
          scan.nameFail = scan.nameFail + 1
        elseif name == scan.projectile and #scan.found < ID_MATCH_CAP then
          scan.found[#scan.found + 1] = id
        end
      end
    end
    if scan.pendingGroup ~= nil and scan.group == nil then
      -- Next snapshot starts the next group.
      return
    end
    if scan.group == nil and scan.pendingGroup == nil then
      local sample = scan.sample
      local foundIds, seen = {}, {}
      local function add(ids)
        for _, id in ipairs(ids or {}) do
          if not seen[id] then seen[id] = true; foundIds[#foundIds + 1] = id end
        end
      end
      add(sample.byType)
      for _, group in ipairs(ID_GROUPS) do add(sample[group]) end
      if #foundIds > 0 then
        state.follow = { ids = foundIds, left = FOLLOW_N, rows = {} }
      end
      sample.sent = 0
      state.idRows[#state.idRows + 1] = sample
      -- Counted here, so a map load in mid-scan doesn't use up the quota.
      state.idUsed[sample.weapon] = (state.idUsed[sample.weapon] or 0) + 1
      state.scan = nil
    end
  end

  local function startSample()
    if state.scan ~= nil then return end
    local t = now()
    if state.lastIdT ~= nil and t - state.lastIdT < ID_GAP_S then return end
    local shot = nil
    for i = #state.launches, 1, -1 do
      local row = state.launches[i]
      local age = t - row.t
      local quota = ID_QUOTA[row.weapon]
      if quota ~= nil and (state.idUsed[row.weapon] or 0) < quota
          and age >= 0.1 and age <= 0.4 then
        shot = row
        break
      end
    end
    if shot == nil then return end
    local sample = {
      t = t, weapon = shot.weapon, projectile = shot.projectile,
      volley = shot.volley, age = ageOf(shot.t),
    }
    local exists, existsOk = projectileStillExists(shot.projectile)
    sample.exists, sample.existsOk = exists, existsOk
    local okType, byType = pcall(GetIdsByType, { Name = shot.projectile })
    sample.byTypeOk = okType
    if okType then
      local ids, held = collectIds(byType)
      local found = {}
      local examined = math.min(#ids, ID_EXAMINE)
      for i = 1, examined do
        if #found < ID_MATCH_CAP then found[#found + 1] = ids[i] end
      end
      table.sort(found)
      sample.byType, sample.byTypeHeld = found, held
      sample.byTypeExamined = examined
      sample.byTypeIncomplete = examined < held
    else
      sample.byType, sample.byTypeHeld, sample.byTypeExamined = {}, 0, 0
      sample.byTypeIncomplete = false
    end
    if type(shot.volley) == "number" then
      local okId, existsId = pcall(IdExists, { Id = shot.volley })
      sample.volleyIsId = okId and existsId == true or false
    end
    state.lastIdT = t
    state.scan = {
      sample = sample, shotT = shot.t, projectile = shot.projectile,
      groupIndex = 1,
    }
    startGroup(state.scan, ID_GROUPS[1])
  end

  local function followLocations()
    local follow = state.follow
    if follow.left == nil or follow.left <= 0 then return nil end
    local row = { t = now(), locs = {} }
    for _, id in ipairs(follow.ids or {}) do
      local x, y = loc(id)
      row.locs[#row.locs + 1] = { id = id, x = x, y = y }
    end
    follow.left = follow.left - 1
    row.sent = 0
    state.followRows[#state.followRows + 1] = row
    return row
  end

  local function takeMarked(buf, cap)
    local out = {}
    for _, row in ipairs(buf) do
      if (row.sent or 0) < SEND_N then
        local copy = {}
        for k, v in pairs(row) do
          if k ~= "sent" then copy[k] = v end
        end
        out[#out + 1] = copy
        row.sent = (row.sent or 0) + 1
        if cap ~= nil and #out >= cap then break end
      end
    end
    return out
  end

  function AB.Probe163Snapshot(obs, info, run)
    if not AB.Probe163Enabled then return nil end
    state.launches = prune(state.launches, "lostLaunch")
    state.deaths = prune(state.deaths, "lostDeath")
    state.reflects = prune(state.reflects, "lostReflect")
    local payload = {
      on = true, worldT = now(),
      launches = takeUnsent(state.launches),
      deaths = takeUnsent(state.deaths),
      reflects = takeUnsent(state.reflects),
      overflowLaunch = state.overflowLaunch, overflowDeath = state.overflowDeath,
      overflowReflect = state.overflowReflect,
      lostLaunch = state.lostLaunch, lostDeath = state.lostDeath,
      lostReflect = state.lostReflect, lostFollow = state.lostFollow,
      skipLaunchNoOwner = state.skipLaunchNoOwner,
      skipLaunchNoProjectile = state.skipLaunchNoProjectile,
      skipDeathHero = state.skipDeathHero,
      skipDeathNoLocation = state.skipDeathNoLocation,
      missingAttacker = state.missingAttacker,
      missingAttackerByName = state.missingAttackerByName,
      missingAttackerOther = state.missingAttackerOther,
      room = roomName(),
    }
    if state.scan ~= nil and state.scan.pendingGroup ~= nil then
      local group = state.scan.pendingGroup
      state.scan.pendingGroup = nil
      startGroup(state.scan, group)
    else
      startSample()
    end
    continueScan()
    followLocations()
    local ids = takeMarked(state.idRows, 3)
    if #ids == 1 then payload.ids = ids[1]
    elseif #ids > 1 then payload.ids = ids end
    local follow = takeMarked(state.followRows, 3)
    if #follow == 1 then payload.follow = follow[1]
    elseif #follow > 1 then payload.follow = follow end
    if state.keysSent < SEND_N and next(state.keys) ~= nil then
      payload.keys = state.keys
      state.keysSent = state.keysSent + 1
    end
    if #state.dashes > 0 then
      if state.dashLen ~= #state.dashes then
        state.dashLen = #state.dashes
        state.dashSent = 0
      end
      if state.dashSent < SEND_N then
        payload.dashes = state.dashes
        state.dashSent = state.dashSent + 1
      end
    end
    return payload
  end

  if OnProjectileReflect ~= nil and not AB.Probe163ReflectHook then
    AB.Probe163ReflectHook = true
    OnProjectileReflect{ function(args)
      pcall(AB.Probe163OnReflect, args)
    end }
  end
end
-- END probe 163 ------------------------------------------------------------------

AB.Emit("hello", { version = AB.Version })
