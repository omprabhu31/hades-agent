"""Scripted, sword-oriented baseline using only visible observations."""

import itertools
import math
from collections import Counter, deque
from dataclasses import dataclass, field, replace
from functools import partial
from time import perf_counter

import numpy as np

from agent.env import navigation
from agent.env.actions import AIM_RADIUS_FRACTION, AIM_SECTORS, ATTACK, CALL, CAST, DASH, IDLE, SPECIAL, SECTOR_ANGLE, aim_sector
from agent.env.last_seen import LastSeen, SEARCH_ID, SEARCH_NAME, boss_bars
from agent.env.camera_view import CueView, cue_in_view, EDGE_MARGIN as _VIEW_EDGE_MARGIN, on_screen as _in_view
from agent.env.lightning import EDGE_HEIGHT, cue_box, in_box, landing_box, picture
from agent.env.shot_view import BOX, chilled, unmeasured_slow
from agent.macro import planner, styx as temple, walkgraph
from agent.macro.planner import blast_shape as _blast_shape
from agent.env.navigation import COMBAT_GUARD_STEP, COMBAT_WALK_STEP, CombatApproach, LavaView, combat_direction, lava_escape_zones

from agent.env.observations import (
    SPECIAL_HISTORY_STEPS, UnitRow, enemy_threat_class,
    hazard_class, nearest_units, recent_beam_fire, unit_position, visible_hud,
)

from agent.policy import alecto_saws
from agent.policy import assassin
from agent.policy import bomb_bursts
from agent.policy import brimstones
from agent.policy import bull_sweep
from agent.policy import far_crystals
from agent.policy import lava_ways
from agent.policy import petrify_shots
from agent.policy import snakestones
from agent.policy import pits
from agent.policy import styx
from agent.policy import theseus_spin
from agent.policy import tiny_vermin
from agent.policy.butterflies import Butterflies
from agent.policy.elysium_splitter import SplitterThreat
from agent.policy.far_crystals import FarCrystals
from agent.policy.fetch_stones import _FLOOR_LIFETIME, PICKUP_REACH, StoneFetch, detour_budget
from agent.policy.pest_bombs import MARKER, THROWERS, PestBombs
from agent.policy.puddles import GasClouds, Puddles
from agent.policy.god_marks import SURE, GodMarks
from agent.policy.wrath import Wrath
from agent.policy import rail
from agent.policy import roar_waves
from agent.policy.pellet_timing import WALKS, expected_hits, walk_path
from agent.policy.witch_bolts import WitchBolts

# The Calls (handoff 230), from TraitData.lua AddShout, ShoutScripts.lua and
# PlayerWeapons/PlayerProjectiles.sjson: pips of a full gauge, then for (one pip,
# a full gauge) the seconds it runs and how near a foe must be for it to be worth
# a press. Rarer boons last longer, so the seconds are the least it can be.
_CALLS = {
    "AphroditeShoutTrait": (4, (0.25, 0.25), (1500, 1500)),
    "AresShoutTrait": (4, (1.2, 6.0), (300, 300)),
    "ArtemisShoutTrait": (5, (0.8, 0.8), (1000, 1000)),
    "AthenaShoutTrait": (4, (1.5, 9.0), (300, 300)),
    "DemeterShoutTrait": (4, (5.0, 10.0), (750, 1500)),
    "DionysusShoutTrait": (4, (1.5, 9.0), (600, 600)),
    "PoseidonShoutTrait": (4, (1.2, 7.2), (400, 400)),
    "ZeusShoutTrait": (4, (1.5, 9.0), (400, 400)),
}
_SURGE_SPEED = {"PoseidonShoutTrait": 1200, "AresShoutTrait": 1.5 * 600}  # he can not attack during these
_SHIELD_CALLS = {*_SURGE_SPEED, "AthenaShoutTrait"}
_SEEKING_CALLS = {"AphroditeShoutTrait", "ArtemisShoutTrait", "DemeterShoutTrait"}  # walls do not stop these
_PIP_CALLS = {"ZeusShoutTrait", "DionysusShoutTrait", "ArtemisShoutTrait", "DemeterShoutTrait"}  # worth it one by one
_CALL_CAPPED = "RegeneratingCappedSuperTrait"  # Smouldering Air: the gauge refills, but never past one pip
_CALL_NEAR = 600  # "near" for a crowd
_CALL_SHIELD_MARGIN = 0.4  # he dodges again this long before the shield ends
_CALL_LAST_FOE_HP = 0.15
_CALL_LOW_HP = 0.25
_ARES_CONTACT = 95  # his blades reach 150 round him
# Without a drain by then the press did not take. A full gauge first plays 1.15 s
# of presentation with the HUD hidden, but at a tenth of the speed: 0.13 s of game time.
_CALL_RETRY = 0.6
_CALL_AFTER_DASH = 0.21  # a press would stop him in the middle of it
_CALL_WALK = 0.3  # about how long a drawn wind-up leaves him to walk clear
# Whether this boss fight will fill the gauge: forecast from the share of the
# bosses' bars gone so far. Both numbers are guesses, no fight was measured.
_CALL_FORECAST_FROM = 0.15  # too little to go by before
_CALL_FORECAST_TRUST = 0.8  # the end of a fight charges it less than the start
_CALL_BOSS_NEARLY_DEAD = 0.10
_TWO_BARS = {"Hades"}  # his bar fills again once


@dataclass
class _BossBar:
    start: float  # shares: the drawn one, and one for each bar still to come
    left: float
    bars: int
    lowest: float  # of the bar now drawn
    later: int  # bars still to come
    place: tuple | None = None


@dataclass
class _CallPress:
    trait: str
    at: float
    gauge: float  # in pips, as drawn
    cost: int
    duration: float
    low: float = math.inf  # the least the gauge has shown since
    began: float = 0.0  # when it was first seen to drain
    changed_at: float = 0.0


# Within each region, equal ranks fall back to distance. A Wringer outside
# grab range falls back to the ordinary nearest-enemy rule.
_KILL_PRIORITY = {
    "brimstone": 1, "witch": 2, "wringer": 3, "lout": 4, "thug": 5,
    "gorgon": 1, "bomber": 2, "shield_crystal": 1, "flame_wheel": 2,
    "satyr": 1, "snakestone": 2,
}
_WRINGER_GRAB_RANGE = 150.0
_ADD_CLEAR_RANGE = 250.0  # boss rooms: adds this close are dealt with first
_PLATE_TRIGGER = 110.0  # SpikeTrap AIAttackDistance 100, plus a margin
_AXE_SWEEP = 160.0
SKIRT_COMMIT = 6        # decisions spent going round after a detected loop
# Conservative working radii inside SwordParry's 446 x 213 ellipse, leaving
# room for movement during the 0.3 s charge (Player{Weapons,Projectiles}.sjson).
_NOVA_X, _NOVA_Y = 300.0, 150.0
_NOVA_BARREL = 80.0  # SwordParry offsets the blast along the aim
# These traits change the base attack, the thrust charge, or the thrust's
# reach and damage trade-off. Keep the established tap for these builds.
# Cruel Thrust (SwordCriticalTrait, TraitData.lua:20212) is not one of them:
# it triples the third hit and adds 40% crit chance without new timing.
_SWORD_COMBO_TAP_TRAITS = frozenset({
    "SwordHeavySecondStrikeTrait", "SwordThirdStrikeChargeTrait",
    "SwordThrustWaveTrait", "SwordConsecrationTrait",
})
_SWORD_COMBO_FIRST_TIME = 0.3  # hit 1 charge plus its attack lock, rounded up
_SWORD_COMBO_SECOND_TIME = 0.4  # hit 2 charge plus its attack lock
_SWORD_COMBO_THRUST_RECOVERY = 0.85  # 0.3 s charge plus 33 frames of rotation lock
_SWORD_COMBO_THRUST_PATH = 240  # conservative clearance along the thrust heading

# The Rail (handoff 295). Who holds a shield before him, how far round it reaches
# (PlayerProjectiles stop at it), and half the picture's height if not sent.
_RAIL_SHIELDS = frozenset({"ShadeShieldUnit", "ShadeShieldUnitElite", "Theseus"})
_RAIL_SHIELD_ARC = math.radians(75)
_RAIL_HALF_HEIGHT = 600.0
_NOVA_HOLD = 4  # 0.4 s on the default decision grid, including a charge margin
# The special between swings (handoff 218), in game seconds from its press.
# PlayerWeapons.sjson, SwordParry: it fires itself after 0.3 s of charge, locks
# him for 14 frames and is ready again 0.5 s after it fired. The blast is an
# ellipse on the ground (radius 380, 1.175 by 0.56) and stuns for 0.7 s, a
# swing for 0.5 s. The reach here keeps a margin for enemies on the move.
_WEAVE_FIRED, _WEAVE_HOLD, _WEAVE_SWING, _WEAVE_AGAIN = 0.3, 0.36, 0.55, 0.8
_WEAVE_AFTER_SWING = 0.2  # swing 1: 4 frames of charge, 5 that nothing cancels
_WEAVE_X, _WEAVE_Y = 340.0, 165.0
# With these he taps (TraitData.lua): Arthur charges the special for 0.5 s,
# Dash Nova throws him at an enemy and shuts the dash for 0.19 s, Flayed costs
# health for each special, World Splitter does 90 a swing, and Cursed Slash
# heals by swings only.
_WEAVE_TAP_TRAITS = frozenset({
    "SwordConsecrationTrait", "SwordBlinkTrait", "ChaosCurseSecondaryAttackTrait",
    "SwordHeavySecondStrikeTrait", "SwordCursedLifeStealTrait",
})
# Witches fire to 1200 and Bomber bombs cover a large area. Press these
# targets and nearby Swarmers instead of spending the approach on cast taps
# (enemies_bosses.md, live029/030 attacker ledger).
_CLOSE_THREATS = {"witch", "bomber", "numbskull", "brimstone"}
_HOLD_CLOSE = _CLOSE_THREATS - {"bomber"}
# Bombers and Brimstones get one stone each on the way in (handoff 178): a
# lodged stone raises the sword's damage, and more of them add nothing.
# Witches' bolts are too frequent.
_OPENING_CAST_THREATS = {"bomber", "brimstone"}
_CAST_ROOT_SECONDS = 0.62  # 13 frames of charge and 24 of lock at 60 a second
_CAST_ROOTS_LONGEST = 1.5  # one cast upon the other for longer than this may be casts at a wall: then Unstick decides again
_CAST_LODGED_SECONDS = 16.0  # a stone falls out of a living enemy after this
# So many casts at one enemy that left it as it was, and he closes in on it for a while
# instead: something the map does not show stops them (D_Mini09, 249 in a row; handoff 419).
_CASTS_IN_VAIN = 8
_CASTS_OFF_SECONDS = 15.0
_CAST_LANDS = 1.0  # from the press to the last moment the stone may take hold
_CAST_COAST = 30.0  # a walking frame before the root takes hold, 27 units at 540 a second
_ADJACENT_FIRE_WINDOW = 0.6  # include the existing post-swing punish window
_STALL_DISPLACEMENT = 5.0  # same world-unit tolerance as the combat strafe
_STALL_WINDOW = 10  # 1 s on the default 0.1 s combat decision grid
_STALL_MIN_MOVES = 8  # allow for release decisions and brief search holds
_STALL_HEADING_RETRY = 15  # retry after 1.5 s at the default decision cadence
_WEDGE_SECONDS = 1.0  # of ordered walking; longer than a blow holds him
_WEDGE_TRAVEL = 0.3  # of the way those orders should have gone: live164's turns between the vases made up to a quarter
_WEDGE_POT = 50.0  # from him to a pot he leans on: 33 to 42 in live164
_WEDGE_POTS = 75.0  # the pots one swing is aimed at; it broke some 110 away
_WEDGE_SWING = 0.5  # the press and its recovery, in which he would not walk anyway
_WEDGE_TRIES = 4  # swings in one place; what still stands then does not break
_FLOOR_TRAIL = 16  # poses remembered for the way out of a slot in the walls (handoff 214)
_ESCAPE_STALL_WINDOW = 3  # advance to the next heading if the committed step also fails
# A way out of the lava may be this much longer than the shortest to keep clear of a
# drawn blast, or because he is on it already. Lava costs more with every tick.
_LAVA_EXIT_SLACK = 300.0
_LAVA_STILL_LOOKS = 4  # so many looks in a row without a step, and something shuts this way out
# Live076-080: the longest clean stand in a fight that then moved again was
# 11.2 s (A_Combat21). The two step-limit stands were 154 s and 338 s.
_STUCK_RECOVERY_SECONDS = 12.0
# A heading that failed during a ranged dodge gets another try after this long
# on mapped floor, even if the hero has not moved. The recovery above never
# runs under steady fire: a drawn threat pauses its clock and a hit restarts
# it. In live102 the hero stood 47 s between two Spreaders with every open
# heading remembered as failed (handoff 186). The retry passes the same wall,
# lava and shot checks as any step, and one that fails again waits again.
_RANGED_STALL_SECONDS = 3.0
# A closed ledge in Asphodel (handoff 179): how long he stands before leaving
# it, how long one try may take, and how many tries a room gets.
_LEDGE_WAIT_SECONDS = 3.0
_LEDGE_PACE_SECONDS = 6.0  # the same when he paces inside it
_LEDGE_FIRE_SECONDS = 6.0  # a stand this long under fire is no wait for a shot to pass
_LEDGE_FIRE_LIMIT = 12.0  # nor is this one for a landing clear of shots, or pacing under fire
_LEDGE_WIDTH = 150.0
_LEDGE_TRY_SECONDS = 5.0
_LEDGE_TRIES = 3
_LEDGE_EXITS = 8  # exits a room that give their try back, so that no loop is endless
_LEDGE_DASH_SECONDS = 1.0  # a dash that worked has carried him off by then
_CRUSHER_APPROACH_PULSES = 16
_CRUSHER_RETRY_COOLDOWN = 64  # combat decisions before revisiting a failed approach

# Visible charge poses and their approximate reach. The ranges are starting
# points for live checks, based on the attacks in docs/knowledge/enemies_bosses.md.
_LUNGE_REACH = {
    "EnemyWretchThugAttackCharge": 320, "EnemyWretchThugAttackChargeFast": 320,
    "EnemyWretchGluttonAttackCharge": 600,
    "EnemyWringerAttack_Start": 255, "EnemyWretchSwarmerAttackCharge": 350,
    "EnemySkellyAttackCharge": 370, "Enemy_BloodlessNakedBerserkAttacks_Start": 500,
    "ShadeSword_PreAttack": 420, "ShadeSpear_PreAttack": 450, "ShadeShield_AttackCharge": 420,
    "ChariotAttackCharge": 600, "SuicideChariotAttackCharge": 800,
    "FuryLungeCharge": 700, "Fury2LungeCharge": 700, "Fury3LungeCharge": 1200,
    # Tisiphone's lasso reaches about 1100 (handoff 084) and was in obs for
    # the full 1.0 s before every lasso hit in session 070.
    "TisiphoneWhipLassoCharge": 1100,
    "Minotaur_BullRushCharge": 800, "CastDustBullRushLeft": 500,
    # A lob lands where the hero stood when it was thrown, so a sidestep on the
    # throw pose dodges it at any range. Live 2026-11-27 the elite
    # Inferno-Bomber mini-boss (A_MiniBoss01) killed the baseline three times
    # with lobs (436 of 436 damage taken there).
    "Enemy_BloodlessGrenadierAttack_Charge": 1400,
}
_CHARIOT_CUE = "ChariotAttackCharge"
_CHARIOTS = {"Chariot", "ChariotElite", "ChariotSuperElite"}
_CHARIOT_WINDUP = 0.50
_CHARIOT_CHASE = 2.0
# Ordinary movement in the recording is about 250 units/s. A fast ram can
# momentarily turn away from the hero before coming back around.
_CHARIOT_CLOSING_SPEED = 320.0
_CHARIOT_RUSH_SPEED = 450.0
_CHARIOT_TURN_GRACE = 0.18
_CHARIOT_CONTACT = 160.0
# The ram is over once within 80 of him (RamDistance); then the Chariot stands
# for 2 s. Its box reaches 160 ahead (handoff 219). Speeds from Enemies.sjson plus
# 600; recorded: 850.
_RAM_SPEEDS = {"Chariot": 900.0, "ChariotElite": 1000.0, "ChariotSuperElite": 1100.0}
_RAM_HITS_FROM = 160.0
_RAM_DASH_LEAD = 0.15  # the dash starts about 0.05 s after its decision, seldom 0.11, and decisions vary
_RAM_EARLIEST = 0.12  # left of the wind-up: a dash made sooner is over before the ram starts
# Elysium ballista. The muzzle is 180 in front of the sprite (EnemyWeapons
# ArcherTrapWeapon BarrelLength) and the bolt moves at 500. The two matched
# live086 hits sat 52 and 56 off the logged line.
_ARCHER_POSE = "ArcherTrapPreAttack"
_ARCHER_BARREL = 180.0
_ARCHER_SPEED = 500.0
_ARCHER_MARGIN = 80.0
_ARCHER_LIMIT = 4000.0  # a room-length cap when no wall map is aligned
# Hoplite spear. The trigger ellipse is centred 120 in front of the statue
# (SearchDistanceOffset) with radius 100 and Y scale 0.7. The spear itself
# starts 50 out (BarrelLength) and travels 150, so it covers about 50 to 200.
_PHALANX_NAMES = ("PhalanxTrap", "PhalanxTrapPassive")
_PHALANX_POSE = "PhalanxTrapPreAttack"
_PHALANX_FIRE = 1.5
_PHALANX_OFFSET = 120.0
_PHALANX_BARREL = 50.0
_PHALANX_RANGE = 150.0
_PHALANX_END = _PHALANX_BARREL + _PHALANX_RANGE
_PHALANX_TRIGGER = 100.0
_PHALANX_SCALE_Y = 0.7
_PHALANX_HALF = 54.0  # PhalanxTrapSpear graphic half-width
# The spear's centre stops at _PHALANX_END. Its body is 32 longer and he is
# hit by his own edge: 26 hits in six sessions lay up to 254 along and 72 to
# the side, and no strike touched him from 260 on (handoff 217).
_PHALANX_REACH = 260.0
_PHALANX_REACH_SIDE = 80.0
_PHALANX_CHARGE = 0.5  # the drawn pose, then the strike
_PHALANX_STRIKE = 0.15  # the spear is out this long
_PHALANX_FLIGHT = 0.06  # 150 units at 2500 a second
# The two statues by the narrow passage of C_Combat06, by the ids of the map, and
# how near one of them he is on his way in and out. The room has eight more.
_SPEAR_GAP = frozenset({526303, 526304})
_SPEAR_GAP_NEAR = 350
_PHALANX_SPENT = 0.2  # time to leave the trigger of a spear that has struck
# Flame wheel death blast (ChariotRamDeathWeapon): radius 220, scales 0.9 and 0.5.
_FLAME_WHEEL_POSE = "SuicideChariotAttackCharge"
# Median running speeds in the visible samples from live107–live113.
_FLAME_WHEEL_SPEEDS = {"ChariotSuicide": 592.0, "ChariotSuicideElite": 639.0}
_FLAME_WHEEL_WINDUP = 0.5
_FLAME_WHEEL_CHASE = 6.0
# Its self-destruct weapon reaches 160 ahead, but recorded wheels were last seen
# 32 to 140 from him (median 93), about 35 units before they went off.
_FLAME_WHEEL_CONTACT = 100.0
_FLAME_WHEEL_TURN = math.radians(520)
_FLAME_WHEEL_DASH_START = 0.052
_FLAME_WHEEL_DASH_TIME = 0.24
_FLAME_WHEEL_RADIUS = 220.0
_FLAME_WHEEL_SCALE_X = 0.9
_FLAME_WHEEL_SCALE_Y = 0.5

# In a boss room the hero stays on the boss, so ranged adds keep firing from
# afar: a regular Witch (LightRanged, Range 1200, 0.5 s charge drawn as this pose,
# EnemyData.lua BaseCaster) is answered by walking across the line (review).
_BOSS_ROOM_REACH = {"EnemyWretchCasterAttackCharge": 1200}
_ELITE_WITCH_CHARGE = "EnemyWretchCasterAttackCharge"
_DOOMSTONE = "HeavyRangedSplitterMiniboss"
_ELITE_BOMBER = "BloodlessGrenadierElite"
_BOMBERS = {"BloodlessGrenadier", _ELITE_BOMBER}
# The splitter's eight staggered rays can persist for the last 0.25 s
# interval times seven plus the inherited 2.5 s TotalFuse.
# A bow Shade's aim follows him until it lets go, so its line cannot be left
# beforehand. The arrow comes off 0.1 s later at 3000 a second: whoever walks
# across the line meanwhile is missed (0 of 26 hit, else 36 of 191; handoff 220).
# Seconds from the end of the drawn pose to the first arrow, and arrows.
_BOW_POSE = "ShadeBowStart"
_BOW_SHADES = {"ShadeBowUnit": (0.5, 1), "ShadeBowUnitElite": (0.35, 3)}
_BOW_NEXT = 0.46  # between the elite's arrows
_BOW_DELAY, _BOW_SPEED, _BOW_RANGE = 0.1, 3000.0, 1255.0
_BOW_UNSEEN, _BOW_FAR = "unseen", 850.0  # out of view and not seen before: taken to be about this far
_BOW_CLOSE = 200.0  # in sword range a swing staggers it instead
_BOW_ACROSS = 0.8  # share of his speed across the line that is enough
_BOW_ROOT = 0.25  # a swing, special or cast holds him about this long
_BOW_SIDE = 60.0  # observed hit offsets reached 57 units in live139 and live140
_BOW_IMPACT_LEAD = 0.04  # hits precede the bolt reaching the hero's centre
# Longspear Shades (handoff 221): from the pose's start to the hit, in game
# seconds. Sometimes the pose is held for longer: the hit then comes 0.05 s
# (leap 0.31 s) after its end. A thrust keeps the facing it is drawn with and
# goes off along it. One whose pose is held turns to him again, once, and goes
# off a whole pose after that turn (175 of 190 held ones, handoff 378). The
# elite's first thrust is always followed by its second, and that by its third,
# late when it was struck in between (306 of 306, up to 2.5 s).
_SPEAR_LEAP, _SPEAR_THRUST = "ShadeSpear_LeapPreAttack", "ShadeSpear_PreAttack"
_SPEAR_POSED = (0.5, 0.3, 0.15)  # how long each thrust's pose is drawn
_SPEAR_HITS = (0.55, 0.40, 0.24)
_SPEAR_HELD = 1.13  # the first thrust's hit when its pose is held (39 of 51 went off 0.97 to 1.18 s after its start)
_SPEAR_NEXT = 0.45  # from one hit to the next pose, unless it is struck
_SPEAR_CHAIN = 3.0  # how long he waits for the next thrust of an elite that was struck
_SPEAR_TURN = 2.0  # degrees: a new facing, not a rounded one
_SPEAR_REACH, _SPEAR_LANE = 600.0, 95.0  # the thrust's box with his body: length and half its width
_LEAP_POSED, _LEAP_HITS = 0.55, 0.855
_LEAP_FLIGHT = 0.305  # from the end of a leap's pose to its hit
_LEAP_FROM, _LEAP_TO = 300.0, 415.0  # how far along its facing the leap comes down (handoff 379)
_LEAP_BLAST = 375.0, 225.0  # half axes of the blast (350 and 210) with his body
# A dash protects him from 0.05 to 0.29 s after its decision.
_SPEAR_DASH = (0.07, 0.24)
_SPEAR_DASHED = 0.26  # from the decision to the landing
# Theseus' Wrath (handoff 274): seconds of a way played forward, the first leg, and a swing's hold
_WRATH_AHEAD, _WRATH_LEG, _WRATH_HOLD = 1.3, 0.4, 0.42
_WRATH_DASH = 2  # strikes that a dash must save
_WRATH_OVER = 3  # strikes on the walk out of another attack before he gives that up: 10 HP each, a charge does 18 to 24
# The small mines of Wretched Pests (handoff 273): seconds from the lighting
_MINE_DODGE = 0.65  # to the dash, safe from 0.05 to 0.29 s after its decision
_MINE_KEPT = 2.0  # until the mine is surely gone
# Snakestones' fans (handoff 267)
_FAN_AHEAD = 1.2  # seconds of a way played forward
_FAN_ROOM = (600.0, 450.0, 300.0, 200.0, 120.0, 60.0)
_FAN_DASH = 2  # burns that a dash must save
_FAN_SWING = 1  # burns that a swing may cost
_FAN_DODGE = 4  # burns that must be at stake to turn another dodge (a burn is 2 HP)
_FAN_DOSE, _GAS_DOSES = 10.0, 0.8  # burns that a dose of poison counts for, seconds between two (a dose takes up to 50 HP)
_BOMB_POISON, _BOMB_POISONED = 0.8, 0.2  # bombs (25 HP) that a step into poison counts for (29 spells: 20 HP), and if he has it already
_BOMB_OVER = 0.51  # bombs that a dash must save, or a walk out of another attack may cost: more than a tight way out
_BOMB_EARLY = 0.2  # seconds to spare when he leaves a bomb's ring: his way out bends and stops (handoff 325)
_BOMB_LANDED = 0.75  # seconds from the order of a dash until he can be out of a ring he landed in
_FAN_BOMB = 12.0  # burns that a Pest's bomb counts for (25 HP)
_FAN_LOSS = 12  # health lost to closed fans between two decisions: 1 to 10 in live120 and live121; a saw takes 20
_FAN_OVER_POISON = 3  # health lost between two decisions that poison alone does not take (one a dose)
_FAN_DRIFT = 50.0  # a crystal does not leap: this near the edge and not to be seen, it has gone
_FAN_GAP = 0.35  # game seconds: a decision that took longer says nothing about when the health went
_FAN_LAG = 0.1  # seconds from a decision to the first step
# Behind a wall he is safe and would wait there for good. Kept standing for so
# many seconds, he lets a way cost some burns for as many again.
_FAN_PATIENCE, _FAN_BOLD = 3.0, 6
_SHARDS_DASH = (0.03, 0.24)  # the shards of a Splitter's orb (handoff 266): a try at the last moment costs nothing
_EDGE_LEAP = 160.0  # the furthest a Shade gets between two decisions, in a leap
_SPEAR_BACK_IN = 0.3  # this close before a thrust's hit he stays out of its lane
_SPEAR_VIEWED = 1.2  # an elite in view for less may be at its second thrust, not its first
_SPEAR_HOLD = 0.45  # no new swing this close before the hit: it would root him through the dash's moment
_SPLITTER_WINDOW = 4.25
# In live058b the ray source was rooted through each logged launch; generic
# fragment fire could arrive while it was walking or from the same pose.
_SPLITTER_SETTLED_STEP = 15.0
_SPLITTER_REPOSITION_STEP = 45.0
_SPLITTER_ROOTED_WINDOW = 3.75
_SPLITTER_REFIRE_QUIET = 1.5
_SPLITTER_SAME_AXIS = math.radians(2)
_DECISION_GAME_SECONDS = 0.1
# A bridge frame is one wait(Interval) in mod/AgentBridge.lua: 0.05 s by
# default, but each wait ends on the first render frame after it (live032:
# 0.0514-0.0525 s) and the interval can be changed. Seconds per frame are
# calibrated from visible pose ages (see _observe_frame), seeded here and
# clamped to a plausible range.
_FRAME_SECONDS = 0.05
_FRAME_SECONDS_RANGE = (0.04, 0.1)
_CALIBRATION_MIN_FRAMES = 2  # pose ages are rounded to 0.01 s
_CALIBRATION_HISTORY = 20  # recent pose spans pooled into the estimate
# The walk is sized from the lower median of the last few decision lengths,
# so one or two long decisions do not stretch it and a lasting slowdown
# does within three.
_DECISION_HISTORY = 5
_SPLITTER_CLEARANCE = 50.0
_SPLITTER_REACH = 3000.0
# A Grenadier's shot is a lob or a burst of three bombs (handoff 247). A lob's
# charge was drawn until 0.29 s or less before each of 295 recorded lobs; before
# each of 45 bursts none had been drawn for 1.42 s or more. A leap aside resets
# the same clock (32 recorded), but then the Grenadier moves at once or comes to
# rest about 0.5 s after the last reset. After a burst it stands for 0.35 s.
_CLUSTER_SELECTION_RANGE = 300.0
# Seen for this long without a charge. A gap before the last look does not matter:
# in 300 recorded lobs the shot came at most 0.06 s after the charge was last drawn,
# so a charge begun in a gap is still drawn after it, or its shot has reset the clock.
_BURST_WATCHED = 0.5
_BURST_AFTER_CHARGE = 1.3
_BURST_AFTER_FIRE = 0.9
_BURST_STANDS = 0.35
_BURST_STILL = 12.0
_BURST_LEAP = 60.0  # a leap is past 100 units within 0.2 s; a blow may shove it a little
_BURST_BLIND = 0.25  # from the last look to the shot: any longer can hide a whole charge
_BURST_DASH = (0.06, 0.28)  # a blast this many seconds after the decision meets the dash
_BURST_SWING = 0.45
_BURST_STRIKE = 290.0  # the blast itself, with a little for rounding
# Decisions without progress, with no way to the target and nothing to cast at it,
# before he takes a crossing of the map for a target that hovers over the lava
# (handoff 276); for one on a bank it is 48, about 5 s (262)
_LAVA_HOVER_STALL = 12
# Seconds without hurting anybody after which he takes a crossing with a wet
# landing, however far he has walked on his own bank (handoff 277)
_LAVA_APART = 3.0
_WADE_HEALTH = 30  # a wet landing costs 2 to 4 HP, but petrified in it for a second he burns for 14 to 19
_WADE_REST = 6.0  # seconds without wet landings after `LavaWays.step` got no nearer to one
_HOVER_REACH = 230.0  # a swing from the bank still reaches what hovers this far out
_WITCH_SPREAD = math.tan(math.radians(20))
_WITCH_CHARGE_CLEARANCE = 105.0
# Megagorgon shots in B_MiniBoss01 (handoff 152): expected shots landing before
# a dodge is worth it, the least it must save, and how close the first contact
# must be for a dash's 0.24 s of invulnerability to cover it.
_PETRIFY_WORTH_DODGING = 0.6
_PETRIFY_GAIN = 0.5
_PETRIFY_DASH_LEAD = 0.3
# A swing or cast ends the dash's invulnerability (RushWeaponInvulnerable is
# Cancelable), so hold them until it would have ended anyway.
_PETRIFY_DASH_HOLD = 0.24
_PETRIFY_HOLD_DECISIONS = 5  # hard limit, should the frame clock stall (0.24 s is five frames)
_PETRIFY_WET = 0.1  # shots' worth of preference for a dash over dry ground
# EnemyProjectiles.sjson, LightRangedWeapon: vertices at lateral ±24.
# Pad to a 55-unit full lane for the rounded pose and projectile proxy.
_BOLT_HALF_WIDTH = 27.5
_BOLT_REFLEX_CLEARANCE = 150.0
_LUNGE_REFLEX_CLEARANCE = 55.0
_BOLT_REACH = 1200.0
_BOLT_SPEED = 570.0  # LightRangedWeapon, EnemyProjectiles.sjson
_BOLT_BARREL = 55.0  # LightRangedWeapon, EnemyWeapons.sjson
_BOLT_INITIAL_GUARD = 0.7
# The elite Witch volley (handoff 145). LightRangedElite draws its charge
# pose for PreAttackDuration 0.25 s, then fires AIFireTicks 3 bolts
# AIFireTicksCooldown 0.15 s apart (EnemyData.lua), each 570 units/s from a
# 55-unit barrel to 1200 (EnemyWeapons.sjson, EnemyProjectiles.sjson).
# Each leaves in a random direction up to 10 degrees either side of her facing
# (Spread = 20), which stays where the hero stood when the charge began: all 826
# bolts of live107 to live113 with a path long enough to measure (handoff 249).
# The step was built when that was not known, so it guards both the fixed lane
# and bolts aimed at him; the whole fan instead of the lane took as many hits in
# a replay (65 and 67 of 442), so it stays. It leaves the fixed lane on
# the hero's own side and never re-enters it, and against bolts aimed at him
# at release it keeps him walking across every volleying Witch's line until
# the last bolt has passed (runtime/analysis/145/tracking_risk.txt, per bolt
# with a uniform aim error of up to 10 / 20 degrees: walking straight at her
# 60-100% / 30-100%, the 2:1 diagonal 0% / 0-15% from 400 units out and
# 24-33% / 20% at 250, straight across 0%). Out of swing range the diagonal
# is enough, so the hero still closes in (straight across only, with four
# Witches out of step, never gets there); in swing range the step goes
# straight across. A hold becomes such a step; swings, casts and dashes are
# never changed.
_VOLLEY_CHARGE = 0.25
_VOLLEY_LAST_SHOT = _VOLLEY_CHARGE + 2 * 0.15
_VOLLEY_SLACK = 0.1  # one decision of sampling
_VOLLEY_AIM_LEAD = 0.08  # aim taken this long before the pose's first drawn frame (measured)
# Lane half-width: bolt vertices at 24 plus planner.HERO_RADIUS 20, a 10-unit
# margin, and twice the measured facing error (2 degrees) along the lane.
_VOLLEY_HALF_WIDTH = 24.0 + 20.0 + 10.0
_VOLLEY_AIM_ERROR = math.tan(math.radians(2.0))
# Straight across a Witch's line: the sideways share of a step at least
# 0.85, which a level step against a level line (1.0) and a 2:1 diagonal
# against an upright one (0.89) meet, and the 2:1 diagonal against a level
# line (0.45) does not. Out of swing range 0.4 is enough, which every
# diagonal meets.
_VOLLEY_ACROSS = 0.85
_VOLLEY_ACROSS_CLOSING = 0.4
_BOLT_LATE_LOOKAHEAD = 0.45
_BOLT_SAMPLE_SLACK = 0.15
_JOINT_BEAM_WINDOW = 0.6  # let a four-pulse diagonal escape clear the 100-unit buffer
# HeavyRangedWeapon (EnemyProjectiles.sjson): TotalFuse 2.5, Range 840 from a
# barrel of 30, MaxAdjustRate 16. Homing writes that property with math.rad, so
# 16 is degrees per second. The projectile has no Thing.Points; contact is the
# hero's own polygon (PlayerUnits.sjson _PlayerUnit, furthest vertex).
_BRIMSTONE_FUSE = brimstones.FUSE
_BRIMSTONE_TURN = math.radians(brimstones.TURN)
_BRIMSTONE_RANGE = 870.0
_BRIMSTONE_WARM = brimstones.WARM  # harmless until then
_BRIMSTONE_TICK = 2  # health lost between two decisions on a beam: a point every 0.1 s
_BRIMSTONE_LEAD = 0.3  # to walk off its line, on top of a swing's lock
_BRIMSTONE_HALF = math.hypot(48.0, 8.0)
# SwordWeapon hit 1 locks the attack for 11 frames (PlayerWeapons.sjson
# SwordDisableCancelableAndLockTrigger); the clock is 60 Hz.
_SWORD_COMMIT_S = 11 / 60
_LAVA_CLEARANCE = 150.0  # also used by walkgraph for visible lava tile centres
_RANGED_WALK_STRIDE = 54.0  # nominal movement; guard the full pulse separately
_FUSE_REPOSITION_PULSES = 7
_LOB_CHARGE = "Enemy_BloodlessGrenadierAttack_Charge"
_LOB_CHARGE_MEMORY = 0.6
_LOB_APPROACH_RANGE = 600.0  # close under the charge and save the dash for release
# Pad the 280-unit blast proxy for coarse release sampling and aim spread.
# The hold window is a replay-tuned estimate from the visible launch cue.
_LOB_BLAST_RADIUS = 280.0
_LOB_CLEARANCE = 315.0
_LOB_WINDOW = 1.25
# live059's cue gap lasts one bridge frame, about 0.05 s. The release
# observation follows within two frames (up to 0.11 s from the last pose).
_ASPHODEL_CUE_GRACE = 0.12
_DIVE_CHARGE = "Enemy_BloodlessGrenadierSelfDestruct_Charge"
_DIVE_UNITS = {"BloodlessSelfDestruct", "BloodlessSelfDestructElite"}
_DIVE_BARREL = 150.0
_DIVE_RELEASE = 0.32
_DIVE_RADIUS = 380.0  # 340 plus hero clearance; widen Y during the tracking charge
_DEATH_LOB_RADIUS = 240.0
_DEATH_LOB_WINDOW = 0.95  # 0.05 delay + 2 * 1300 / 3500 flight, padded for sampling
_DEATH_DROP_RADIUS = 310.0  # BloodlessGrenadierDrop DamageRadius 280 + clearance
_DEATH_DROP_WINDOW = 0.85  # StartDelay 0.15 + short drop + 0.3 fuse, padded
_PITCHER_UNITS = {"BloodlessPitcher", "BloodlessPitcherElite", "BloodlessPitcherSuperElite"}
_PITCHER_CHARGE = "Enemy_BloodlessPitcherAttack_Charge"
_PITCHER_RANGE = 1400.0
# Either ball leaves along the facing drawn during the charge, fixed for the last
# 0.48 s or more before each of 240 recorded throws (handoff 248). The Pitcher
# turns as it throws, so its facing after that is not the line.
_PITCHER_RELEASE = 0.51  # after the pose's start; later if the pose begins anew
_PITCHER_BARREL = 65.0
_PITCHER_HALF = 40.0  # of the ball, with a little for the way he stands
_PITCHER_FAST = 1650.0, 450.0  # speed, and the loss of it a second
_PITCHER_CURVE = 900.0, 100.0
_PITCHER_BEND = 290.0  # times the cube of its flight: how far the curve ball follows him
_PITCHER_BEND_MOST = 220.0
_PITCHER_FLIGHT = 1.4
_PITCHER_LOCKED = 0.48  # its facing is still for at least this long before a throw
_PITCHER_POSE_GONE = 0.45  # a throw this long after the pose was last seen is still its throw
_PITCHER_STEP = 150.0  # moved farther between two looks: another Pitcher with the same id
_PITCHER_FIRST_RELEASE = 0.12
_PITCHER_RECENT_FIRE = 0.35
_SPREAD_CHARGE = "EnemyWretchCasterAttackCharge_SpreadShot"
_SHOOTER_CHARGES = frozenset({_SPREAD_CHARGE, _ELITE_WITCH_CHARGE})
_SPREAD_CHARGE_TIMES = {"SpreadShotUnit": 0.25, "SpreadShotUnitElite": 0.5}
_SPREAD_BARREL = 70.0
_SPREAD_SPEED = 450.0
_SPREAD_RANGE = 1600.0
_SPREAD_MARGIN = 52.0  # projectile half-width, hero footprint and pose sampling
_SPREAD_LOOKAHEAD = 0.5
_SPREAD_FAN = (-50, -25, 0, 25, 50)
# The timed dodge (pellet_timing, handoff 188).
_PELLET_ROW_WAIT = 0.35  # a drawn pellet has a row by then
_PELLET_ROW_EDGE = 60.0  # and this far inside the picture's box
_PELLET_GAIN = 0.15      # expected hits a walk must save over a stop
_PELLET_CERTAIN = 0.5    # a stop expects this many hits: if no walk helps, the lanes decide
# Enemy shots drawn on screen (obs.shots, handoff 168). A row gives a rounded
# position and direction only, so one zone covers the Witch's bolt (570 units/s)
# and the Spreader's pellet (450), which look the same.
_SHOT_KIND = "bolt"
_SHOT_SPEED = 570.0
_SHOT_LOOKAHEAD = 0.5
# Bolt vertices at 24, a 4-unit margin and the 12.5 of rounding. The hero's own
# half width across the shot comes on top (_hero_half_width).
_SHOT_MARGIN = 24.0 + 4.0 + 12.5
_SHOT_ROUNDING = 12.5
# The ballista's bolt (handoff 199): slower, 32 to each side, and 192 long behind
# its tip, all of which hits. In 13 logged hits he was up to 62 beside it and 216
# behind the tip; passes 78 and more beside it missed him.
_BALLISTA_ROW = "ballista"
_BALLISTA_SPEED = 500.0
_BALLISTA_MARGIN = 32.0 + 4.0 + _SHOT_ROUNDING
_BALLISTA_PASSED = 192.0 + 48.0
_BALLISTA_SAME = 80.0  # a row this near a followed bolt is that bolt; other lines are 260 and more apart
# The Temple's saw blade (handoff 290). Its outline (EnemyProjectiles.sjson, SawTrapWeapon)
# lies on the floor and does not turn with its way, so it is widest when it flies up or down.
_SAW_ROW = "saw"
_SAW_SPEED = 700.0
_SAW_CORNERS = ((32.0, 48.0), (96.0, 16.0))
_SAW_LANDING = 0.2  # seconds from the decision to a dash's landing; the dash protects him for longer
_SHOT_TURN = math.tan(math.radians(5.0))  # direction to the nearest 10 degrees
# A bolt whose centre is this far past the hero's has gone by: the rounding on
# both axes (18) and the median error along the path in live096 (up to 10).
_SHOT_PASSED = 30.0
# PlayerUnits.sjson, _PlayerUnit Thing.Points, mirrored in both axes.
_HERO_CORNERS = ((16.0, 24.0), (48.0, 8.0))
_WITCHES_CIRCLE = "B_MiniBoss02"
_CIRCLE_CASTER = "SpreadShotUnitMiniboss"
# WeaponData.lua and EnemyWeapons.sjson: the three patterns share the
# 0.5 s charge. The cone has five pellets, staggered from the left.
_CIRCLE_CHARGE = 0.5
_CIRCLE_PELLET_INTERVAL = 0.075
_CIRCLE_PELLET_OFFSETS = (40, 20, 0, -20, -40)
_WAVE_CHARGE = "Enemy_BloodlessWaveAttacks_Start"
_WAVE_ELITE = "BloodlessWaveFistElite"
_WAVE_UNITS = {"BloodlessWaveFist", _WAVE_ELITE}
_WAVE_BARREL = 85.0
_WAVE_RANGE = 1300.0
_WAVE_SPEED = 150.0
_WAVE_ACCELERATION = 1050.0
_WAVE_DELAY = 0.08
_WAVE_HALF_LENGTH = 65.0
_WAVE_CLEARANCE = 120.0  # projectile half-width, hero footprint and aim sampling
_WAVE_RECOIL = 120.0  # observed motion along the launch line before the next sample
_WAVE_RECENT_FIRE = 0.4
_WAVE_WALK_GUARD = 150.0  # held walk of about 95, plus a late frame or a faster hero
_WAVE_OUTWARD = 20.0  # least sideways gain of a substituted 105-unit walk inside a lane
# A wave drawn on screen (obs.shots, handoff 174). In live096 and live097 no wave
# hit him from further than 107 to its side, so _WAVE_CLEARANCE covers the
# rounded position too. The rounded direction (_SHOT_TURN) comes on top.
_WAVE_ROW = "wave"
# Speeds, all errors measured on live096 against the model (handoff 174).
# Until a second row, the median of 100 first rows whose release was not seen.
_WAVE_UNSEEN_SPEED = 985.0
_WAVE_POSE_ERROR = 30.0    # of the speed from a release that was seen (the largest)
# From rows 0.2 s apart the speed is at most 80 too high in 95 of 100. Each of
# the two places is rounded by up to _SHOT_ROUNDING, which covers that.
_WAVE_BASELINE = 0.2
_WAVE_AGE_STEP = 0.9, 1.3  # of the row's age to the policy's clock (5th percentile 0.93)
_WAVE_AGE_SLACK = 0.03
# From the picture to the first movement of a walk, 90th percentiles in live096:
# 0.02 to the key press (27,421 decisions) and 0.054 from there (390 walks in
# walk_latency.jsonl).
_WAVE_WALK_LATENCY = 0.074
_WAVE_ROW_TRACK = 60.0  # furthest a row may be from the line of the one before
_WAVE_ROW_TURN = 0.26   # radians between a row and the pose lane of the same wave
_WAVE_ROW_GAP = 250.0   # and the distance along it: the pose's launch time and place are samples
# A wave whose tail leaves him within this time is past any dodge, and must not
# stand in the way of a dodge of the next one.
_WAVE_ROW_LAG = 0.05
# A dash through a wave (handoff 174). Over both logs nothing hit him in the
# first 0.22 s of 1,511 dashes unless he swung or cast. The wave's tail must
# have passed him by then, with the dash starting at the soonest after 0.03 s.
_WAVE_DASH_COVER = 0.2
_WAVE_DASH_LATENCY = 0.03
_WAVE_DASH_SECONDS = 0.21  # RushWeapon BlinkDuration
_WAVE_BODY = 48.0          # half of the hero's length (_HERO_CORNERS)
_WAVE_ROW_ERROR = 50.0     # rounding and the model's error along the path (90th percentile 39)
_WAVE_FLIGHT = _WAVE_DELAY + (
    math.sqrt(_WAVE_SPEED ** 2 + 2 * _WAVE_ACCELERATION * _WAVE_RANGE) - _WAVE_SPEED
) / _WAVE_ACCELERATION
_WAVE_TOP_SPEED = math.sqrt(_WAVE_SPEED ** 2 + 2 * _WAVE_ACCELERATION * _WAVE_RANGE)


# Meg's beam (WeaponData.lua HarpyBeam): FuryBeamCharge for 0.5 s, then five
# projectiles 35 degrees apart for 15 ticks, turning after the hero.
# Live 2026-11-28 it did 64 of 77 damage in the second Meg fight.
_BEAM_CUES = {"FuryBeamCharge"}
_BEAM_REACH = 2000
_MEG_BEAM_MARGIN = 45.0  # projectile half-width 14 plus the hero's footprint
# Game/Weapons/EnemyWeapons.sjson HarpyBeam and EnemyProjectiles.sjson
# HarpyBeam: BarrelLength 90, Speed 800, Spread 5 degrees (taken as +-2.5).
# WeaponData.lua HarpyBeam AIData: PreAttackDuration 0.5, FireTicks 15,
# FireCooldown 0.25, AIAngleTowardsPlayerWhileFiring (EnemyAI.lua:2380):
# every tick re-aims the five-projectile fan at the hero.
_MEG_BEAM_CHARGE = 0.5
_MEG_BEAM_TICKS = 15
_MEG_BEAM_INTERVAL = 0.25
_MEG_BEAM_BARREL = 90.0
_MEG_BEAM_SPEED = 800.0
_MEG_BEAM_SPREAD = math.tan(math.radians(2.5))
# Pad the far end of each projectile's travel for the frame quantisation
# of the clock and the game's own tick timing.
_MEG_BEAM_CLOCK_SLACK = 1.3
# She keeps turning towards the hero between ticks, so her facing after a
# tick is off the shot by up to 17 degrees (live032: median 5, p90 14,
# modulo the 35-degree spokes). In live032 each shot lay between her facings
# at the samples either side of it, so score that wedge.
_MEG_BEAM_TURN = 30.0
_HERO_SPEED = 540.0  # Game/Units/PlayerUnits.sjson
_MEG_LUNGE_CUE = "FuryLungeCharge"
_MEG_LUNGE_CHARGE = 0.82
# Game seconds after the 0.82 s charge: 700 units at 3000/s is about 0.23 s,
# and the 0.2 s fuse ends inside that. In live032 the launch came 0.81-0.83 s
# after the charge started (p90 of 141), and lunge hits showed up 0.03-0.23 s
# after launch by shot age (20 hits). 0.35 s covers both, with half a
# decision to spare for the step that starts just before the end.
_MEG_LUNGE_RELEASE = 0.35
# HarpyLunge (EnemyProjectiles.sjson:6327) is attached to Meg with an offset
# box: X -30 to 125 along her facing, Y -50 to 150 across it. Live032 lunge
# hits sat 34-184 units on the positive side of the (sin, cos) normal used by
# _RangedZone, so +Y is that side. Pad by the hero's 24-48 unit footprint.
_MEG_LUNGE_ALONG = (-78.0, 875.0)
_MEG_LUNGE_ACROSS = (-75.0, 200.0)
# A Lout's lunge (PunchingBagUnitWeapon, handoff 201) keeps to the line it faces
# when its pose starts: 1 degree off in the median of 422. It fires after 0.66 s,
# and 102 hits came 0.60 to 1.02 s after the start. The box is 60 to each side
# (EnemyProjectiles.sjson) and rides on the Lout, which gets up to 650 units.
_LOUT_CUE = "EnemyWretchGluttonAttackCharge"
_LOUTS = {"PunchingBagUnit", "PunchingBagUnitElite"}
_LOUT_CHARGE = 0.66
_LOUT_SOONEST = 0.3  # a pose that ends after this may have fired; under Frenzy it lasts 0.44 s
_LOUT_RELEASE = 0.36
_LOUT_AGAIN = 1.5  # two of his poses start at least 2.3 s apart (583 of them)
_LOUT_HALF_WIDTH = 60.0 + 5.0
_LOUT_ALONG = (-120.0, 730.0)
# A Numbskull's lunge (SwarmerMelee, handoff 225) is of the same kind: it did not
# turn in the pose (p90 of 1,179), fires 0.5 s after it starts and goes up to 530
# units. 221 hits came 0.59 to 0.75 s after it started (p10 to p90), 210 of 213
# with him within 90 of the line. The box is 40 to each side, 50 ahead. Only in
# Tartarus (592 of the 658 HP): in Asphodel a lunge costs 3 HP and the lava more,
# and a hero after their spawner takes them on purpose (_SKULL_LUNGE).
_SWING_ROOTS = 0.25  # a swing on their line needs this long before he can walk off it
_NUMBSKULL_CUE = "EnemyWretchSwarmerAttackCharge"
# Whom Hades calls up (EnemySets.lua, EnemiesHadesLarge and Small), and who goes first. A fallen Shade's soul
# takes up its weapon again, at full health, unless it is caught (EnemyAI.lua, ProcessPickup); the shield crystal
# makes him and the others invulnerable (ShieldAlliesAoE). Left out: the Dracon and the hand, who hardly hurt.
_HADES_HELPERS = {"ShadeNakedSuperElite": 0, "ShieldRangedSuperElite": 1, **{f"{name}SuperElite": 2 for name in (
    "BloodlessPitcher", "ShadeShieldUnit", "ShadeSpearUnit", "ShadeSwordUnit", "ShadeBowUnit", "PunchingBagUnit",
    "LightRanged", "BloodlessNaked", "Chariot", "Swarmer")}}
_HELPER_LIMIT, _HELPER_ASIDE = 8.0, 10.0  # seconds without hurting one, and how long Hades comes first then
_HADES_NUMBSKULL = "SwarmerSuperElite"  # lunges at 3200, not 1800, and bites for 10, not 3 (handoff 286)
_NUMBSKULLS = {"Swarmer", "SwarmerElite"}

# A plain Bloodless (BloodlessMelee, handoff 241) lunges too: it fires 0.52 s after
# the pose starts and gets 216 units in the 0.15 s that the blow lasts (p90 of
# 192). The box is 60 to 90 to each side and 200 ahead: 18 of 56 lunges hit him
# within 90 of the line, 1 of 111 farther off.
_BLOODLESS_CUE = "EnemySkellyAttackCharge"
_BLOODLESS = {"BloodlessNaked", "BloodlessNakedElite"}
_HADES_BLOODLESS = "BloodlessNakedSuperElite"  # 10 lunges of live119: up to 262 units while the blow lasts
# A Thug (HeavyMelee, handoff 243) strikes 0.54 s after its pose starts, goes about
# 100 units and hits for 0.18 s, 310 ahead and up to 80 to each side: 72 of 186
# blows hit him within 120 of the line and up to 434 ahead, 0 of 344 elsewhere.
_THUG_CUE = "EnemyWretchThugAttackCharge"
_THUGS = {"HeavyMelee", "HeavyMeleeElite"}


@dataclass(frozen=True)
class _Wave:
    """A box that leaves a unit's blow and runs along the line it faces."""
    ahead: float  # its middle at the start, from the unit
    box: float    # half its length
    speed: float
    gain: float   # units a second it gets faster each second

    def reaches(self, distance: float) -> float:
        """Seconds after the blow at which the front of the wave is that far out."""
        way = max(0.0, distance - self.ahead - self.box)
        return (math.sqrt(self.speed ** 2 + 2 * self.gain * way) - self.speed) / self.gain

    def tail(self, age: float) -> float:
        """How far out the wave's tail is, `age` seconds after the blow."""
        return self.ahead - self.box + self.speed * age + self.gain / 2 * age * age if age > 0 else 0.0


@dataclass(frozen=True)
class _Lunge:
    """How a unit lunges along the line it faces when its pose starts."""
    cue: str
    charge: float  # from the pose to the lunge
    soonest: float
    release: float  # how long the lunge can hit
    again: float
    half_width: float
    along: tuple[float, float]
    wave: _Wave | None = None  # not the unit but a wave runs along the line (handoff 242)
    ways: tuple[float, ...] = ()  # degrees off the facing, for several waves at once
    y_scale: float = 1.0  # of the floor on which `ways` are laid out
    barrel: float = 0.0  # `along` and the wave count from this far ahead of the unit
    patient: bool = False  # its line does not matter while he could end a swing and still walk off it
    last: float = 0.0  # of several waves the last leaves so much after the first
    shown: bool = False  # its launch always shows: a pose that ends without one was called off


# A shield Shade's slam (ShadeHunkerDown, handoff 242): 0.37 s after its pose
# starts a wave leaves 115 ahead of it at 300 units a second and gains 1,450 a
# second for 1 s. The box is 60 ahead and behind and 80 to each side. The elite
# sends three waves 17 degrees apart, laid out on the foreshortened floor
# (ProjectileAngleOffsetScaleY), the middle one too; all between them counts.
_SLAM_CUE = "ShadeShield_PreSlam"
_SLAM_WAVE = _Wave(115.0, 60.0, 300.0, 1450.0)
_SLAM_DASHED = 0.25  # a dash is over, and still protects him, so long after its decision
_SLAM_SPARE = 0.16  # a decision and the start of a dash
_SLAM_NEARER = 0.1  # of the line's half width: a step towards its edge, not along it
_SLAM = _Lunge(_SLAM_CUE, 0.37, 0.25, 1.0, 1.5, 80.0, (0.0, 1250.0), wave=_SLAM_WAVE)
_ELITE_SLAM = replace(_SLAM, ways=(-17.0, -8.5, 0.0, 8.5, 17.0), y_scale=0.5)
# A sword Shade's overhead blow (ShadeSwordOverhead, handoff 372) does not reach
# him itself: 0.50 s after its pose starts a wave leaves it, 80 wide and 900 far.
# In 123 launches of live131 to live135 the Shade kept the facing of the pose's
# start, so the line is known 0.5 s before. It leaves from 115 ahead of the Shade.
# The elite sends a second one the other way from that same point, through itself.
_OVERHEAD = _Lunge("ShadeSword_AttackSwordOverHeadPreAttack", 0.50, 0.42, 1.36, 1.5, 40.0, (-80.0, 980.0),
                   wave=_Wave(0.0, 30.0, 250.0, 650.0), barrel=115.0, patient=True, shown=True)
_ELITE_OVERHEAD = replace(_OVERHEAD, ways=(0.0, 180.0), last=0.04)


# Any of them may begin its wind-up anew while the pose stays drawn: it turns, and
# fires as long after the turn as after the start of a pose (100 of 330 plain
# Bloodless, 58 of 396 Louts, 21 of 805 Numbskulls, 152 of 566 Thugs; handoff 241). Every pose was
# drawn until 0.06 s before the shot or less.
_LUNGE_TURN = 3.0  # degrees
_SHOWN_SLACK = 0.1  # after the reckoned launch, for one whose pose has ended but that he has not seen
_LUNGE_SHIFT = 20.0  # a blow pushes an armoured Thug in its pose: 37 of 264 elites went farther than this
_LOUT_LUNGE = _Lunge(_LOUT_CUE, _LOUT_CHARGE, _LOUT_SOONEST, _LOUT_RELEASE, _LOUT_AGAIN, _LOUT_HALF_WIDTH, _LOUT_ALONG)
_LUNGES = {**dict.fromkeys(_LOUTS, _LOUT_LUNGE),
           **dict.fromkeys(_NUMBSKULLS, _Lunge(_NUMBSKULL_CUE, 0.50, 0.3, 0.33, 0.6, 45.0, (-40.0, 580.0))),
           **dict.fromkeys(_BLOODLESS, _Lunge(_BLOODLESS_CUE, 0.52, 0.3, 0.20, 0.7, 90.0, (-20.0, 450.0))),
           **dict.fromkeys(_THUGS, _Lunge(_THUG_CUE, 0.54, 0.3, 0.22, 0.9, 80.0, (-30.0, 440.0))),
           "ShadeShieldUnit": _SLAM, "ShadeShieldUnitElite": _ELITE_SLAM,
           "ShadeSwordUnit": _OVERHEAD, "ShadeSwordUnitElite": _ELITE_OVERHEAD}
# Those that Hades calls up, in his room only (handoff 286). Of the elite shield
# Shade's two attacks theirs only has the slam.
_HADES_LUNGES = {"PunchingBagUnitSuperElite": _LOUT_LUNGE,
                 _HADES_NUMBSKULL: _Lunge(_NUMBSKULL_CUE, 0.50, 0.3, 0.33, 0.6, 45.0, (-40.0, 1010.0)),
                 _HADES_BLOODLESS: _Lunge(_BLOODLESS_CUE, 0.52, 0.3, 0.20, 0.7, 90.0, (-20.0, 500.0)),
                 "ShadeShieldUnitSuperElite": _ELITE_SLAM}
_ALL_LUNGES = {**_LUNGES, **_HADES_LUNGES}
# Elite shield Shades follow the visible punch with two spin blows (handoff 258).
_SHIELD_PUNCH = "ShadeShield_AttackCharge"
_SHIELD_ELITE = "ShadeShieldUnitElite"
_SHIELD_CHARGE = 0.55
_SHIELD_EARLY = 0.08  # a full wind-up may look this much shorter
_SHIELD_GAP = 0.25  # from the last sight of the pose to the first of the launch
_SHIELD_SWING = 0.20  # so long into the pose he may still begin a swing that is ready
_SHIELD_CLEAR = 280.0  # from here the punch needs no dash
_SHIELD_FOLLOW = 0.26
_SHIELD_SPIN_POSE = 0.05
_SHIELD_NO_SPIN = 0.08  # a pose drawn for longer is a punch's, also with some Chill
_SHIELD_REST = 1.5  # after a spin's launch a pose is left over; the soonest new one came after 2.4 s
_SHIELD_STRIKES = (0.10, 0.20)
# Chill and the like slow all of it alike (live120: wind-up 0.81, spin 0.39 later, blows 0.14 and
# 0.29 after that). The punch's drawn wind-up tells by how much; up to this much longer is chance.
# Full Chill makes it 1.5, and a launch 0.44 s or more after the punch began another lunge.
_SHIELD_SLOWED, _SHIELD_SLOWEST = 1.15, 1.6
_SHIELD_LUNGE = 270.0
_SHIELD_LUNGE_TIME = 0.25
# Leave room for a slightly different lunge and the spacing of observations.
_SHIELD_MARGIN, _SHIELD_HEIGHT = 410.0, 270.0
# A blow this long after a dash is ordered finds him protected. It ends at 0.24: of 19
# blows after 0.24 to 0.28 s 12 hit, of 71 before none (handoff 361).
_SHIELD_DASH_START, _SHIELD_DASH_END = 0.06, 0.23
# An elite one's lunge and shield reach up to 490; from 420 on he turned back into it (handoff 361).
_SHIELD_PUNCH_REACH = 560

# Sword Shades (handoff 232), from 45 recorded wind-ups and 61 pairs of swings.
_BLADE_CUE = "ShadeSword_PreAttack"
_BLADE_FIRST = 0.55  # from the wind-up to the first swing at the latest: 0.54, median 0.53 (handoff 260)
_BLADE_SOONEST = 0.42  # and at the earliest: 11 of 64 (handoff 260)
_BLADE_NEXT = 0.35  # from the first to the second
_BLADE_LASTS = 0.04  # 15 of 17 hits came within 0.02 s of the second, the others 0.05 and 0.06 s after
_BLADE_STEP = 58.0  # how far it steps along its facing with each swing, within _BLADE_STEPS
_BLADE_STEPS = 0.12
_BLADE_FOES = 2  # with more of them in view, staying out lengthens the fight more than it saves
_BLADE_POSED = 0.40  # a pose gone sooner was broken off (drawn for about 0.49 s)
_BLADE_REACH = 340.0
# A Bone-Raker's chain (BloodlessMeleeBerserkerCombo1, handoff 224): six strikes
# at these times after its first pose starts (84 chains of live107 to live111,
# nearly all within 0.05 s), turning to him and 155 to 220 units nearer with each.
# With him within 250 a strike hit 71 times of 121, from 300 on 2 of 171. The
# circle he keeps out of is wider, as it comes nearer while he walks.
_RAKERS = {"BloodlessNakedBerserker", "BloodlessNakedBerserkerElite"}
_RAKER_START = "Enemy_BloodlessNakedBerserkAttacks_Start"
_RAKER_AGAIN = "Enemy_BloodlessNakedBerserkAttacks_PreFire2"
_RAKER_STRIKES = (0.50, 0.90, 1.25, 1.65, 2.00, 2.40)
_RAKER_SECOND = 0.80  # the second pose of a chain starts then, the others later
_RAKER_QUIET = 0.65  # no two signs of a running chain are further apart
_RAKER_HITS = 250.0
_RAKER_CLEAR = 350.0
_RAKER_CLOSES = 500.0  # units a second, in the 0.3 s after each strike
# The ten rage bolts can overlap near their source before the one-frame
# AlectoRageBuild_Start pose is sampled (live052c 128010-128011).
_ALECTO_RAGE_SPACING = 120.0
_ALECTO_POINT_BLANK = 95.0  # overlapping rage spokes even when the pose is missed
_ALECTO_RAGE_ESCAPE = 235.0
# HarpyBuildRageBlast fires five volleys 0.75 s apart. Allow the last
# 800-unit/s volley to travel through the close-range zone.
_ALECTO_RAGE_HOLD = 3.4
# HarpyBuildRageBlast fires ten HarpyBeamAlecto bolts from her facing,
# 36 degrees apart. The bolt is 14 units wide on each side of its axis;
# live071-074 volleys put the practical clearance with the hero at 45.
_ALECTO_SPOKE_MARGIN = 45.0
_ALECTO_SPOKE_REACH = 2000.0  # HarpyBeam range
# Fury lightning (HarpyLightning, HarpyLightningAlecto, HarpyLightningTisiphone):
# a 300 x 150 strike ellipse 0.75 s after launch
# (Game/Projectiles/EnemyProjectiles.sjson). The env passes only rows whose
# ring is drawn and on screen (agent/env/lightning.py, handoff 091).
_LIGHTNING_KINDS = frozenset({"HarpyLightning", "HarpyLightningAlecto", "HarpyLightningTisiphone"})
_LIGHTNING_RADIUS = 330.0  # 300 x 150 blast plus hero clearance
# The Hydra's falling rocks (HydraSlamRockFall): 180 by 90, same fuse. All 20
# hits of live107 had his centre inside that ellipse (0.99 of it at most).
_ROCK_KIND = "HydraSlamRockFall"
_ROCK_RADIUS = 210.0
_ROCK_STRIKE = 185.0  # the ellipse alone, with a little for rounding
_LIGHTNING_FUSE = 0.75
_NEAR_ON_BANK = 420.0  # an enemy this near on his bank comes before a crossing a dodge has interrupted
_ALECTO_FAST_CHARGE_FACTOR = 0.65  # Harpy2 EnragedWaitMultiplier in EnemyData.lua
_ALECTO_POSES = {
    "Fury2BeamCharge": (0.5, 0.2),  # short whip arc
    "Fury2LungeCharge": (0.7, 0.35),
    "AlectoWhipShotCharge": (1.0, 0.6),  # guard the saw's departure, then it homes
}
# Her enraged lunge also fires HarpyLungeRageBeamAlecto (WeaponData.lua
# HarpyLungeAlecto RageDumbFireWeapons): FireTicks 3, each a HarpyWhipRageBeam
# fan of five HarpyBeamAlecto bolts 30 degrees apart (EnemyWeapons.sjson,
# NumProjectiles 5, ProjectileAngleOffset 30, Spread 0), centred on the lunge
# like Meg's HarpyBeam fan, 800 units/s, range 2000. The facing is fixed for
# the charge (AITrackTargetDuringCharge false). In the live089 shot ledger
# the three volleys leave from her lunge start and 300-306 and 603-621 units
# along her facing, about 0.1 s apart, from the launch 0.44-0.59 s after the
# drawn Fury2LungeCharge pose. Only an enraged lunge fires them. At or below a quarter of her
# bar her last AIStage runs EnrageHarpyPermanent (EnemyData.lua), drawn as
# the "Permanently Enraged" text and her red colour grade. In the Alecto
# fights of live084, live088 and live089 every lunge there fired early (28
# of 28); above it 13 of 57 did, which the pose alone does not tell apart
# (handoff 147).
_ALECTO_FAN_HP = 0.25
_ALECTO_FAN_SPOKES = tuple(math.radians(30 * spoke) for spoke in (-2, -1, 0, 1, 2))
_ALECTO_FAN_STEP = 303.0
# All five bolts leave one point ahead of her. BarrelLength says 150, but the recorded hits and
# misses of 14 sessions fit 125 better, each session judged by the others (handoff 350).
_ALECTO_FAN_BARREL = 125.0
_ALECTO_FAN_SAME = 0.3  # pose starts closer than this are one lunge (sampling jitter)
_ALECTO_FAN_VOLLEYS = 3
_ALECTO_FAN_FIRING = 0.3  # first to last volley, with a frame of slack
_ALECTO_FAN_SPEED = 800.0
_ALECTO_FAN_REACH = 2000.0
# The homing saw (HarpyWhipShot, 400 units/s, 12 s fuse) is not in obs once
# thrown. In live071-074, 66 of 93 saw hits came within 4 s of the drawn
# AlectoWhipShotCharge pose, which covered 13% of decisions and 33 of 473
# attack presses (handoff 100). During the window the hero keeps walking round
# her (540 units/s outruns the saw) instead of holding still or swinging
# within reach, and steps outwards when closer than the orbit radius.
_ALECTO_SAW_POSE = "AlectoWhipShotCharge"
# Two more seconds cover late hits after a drawn throw in live076-078b
# (handoff 116) without assuming that a particular saw is still on screen.
_ALECTO_SAW_WINDOW = 6.0
_ALECTO_SAW_ORBIT = 320.0
# Within ORBIT + BAND an approach towards her is taken over too, so the
# hero keeps one ring (about 260-380 units) instead of walking in to 240
# and stepping out again (Antigravity, 100 round 1). Only closer than
# ORBIT - BAND does the orbit also step outwards; elsewhere it walks
# tangentially. Closed-loop replay, handoff 100 round 2.
_ALECTO_SAW_BAND = 60.0
# Smooth movement (handoff 100 round 3; round 2 dithered in the closed-loop
# replay). Once the walk has taken over inside ORBIT + BAND it keeps the
# combat chooser's approaches until the hero is beyond RELEASE (a Schmitt
# trigger, not one 380 boundary). The lowest radial component allowed falls
# smoothly from 0 at ORBIT - BAND to -INWARD at ORBIT + BAND, so there is no
# cliff where steep inward headings switch on. The previous heading earns
# HOLD over the best heading while it stays clear, so the hero turns only
# when the ring has moved about 45 degrees round, and the orbit side flips
# only after that side has been blocked on consecutive decisions.
_ALECTO_SAW_RELEASE = 430.0
_ALECTO_SAW_INWARD = 0.4
_ALECTO_SAW_HOLD = 0.25
# Distance from ORBIT over which the walk bends fully outwards (or half
# inwards). 120 rather than BAND: fewer flips in the closed-loop replay.
_ALECTO_SAW_BEND = 120.0
# With the room map, a cloud of guesses (agent/policy/alecto_saws.py, handoff
# 154) replaces the fixed window: each choice is charged the saw hits the
# cloud expects within LOOK seconds. The cloud ranks risk and is
# over-confident, so these are tuned scores, not probabilities. The combat
# chooser's action stands while it is below CALM, or while nothing clear
# beats it by more than SWING (a swing in reach) or GAIN (anything else).
_ALECTO_SAW_LOOK = 0.6
_ALECTO_SAW_CALM = 0.15
_ALECTO_SAW_SWING = 0.5
_ALECTO_SAW_GAIN = 0.15
_ALECTO_SAW_TURN = 0.05  # cost of a full turn away from the previous heading
_ALECTO_SAW_STRAY = 0.1  # cost per 100 units beyond RELEASE from her
_ALECTO_SAW_DASH = 0.2, 0.24  # seconds a dash travels, and until saws hit him again (handoff 302)
_ALECTO_SAW_DASH_GAIN = 0.15  # hits it must save against his own action
_ALECTO_SAW_DASH_INTO = 1.5  # the price, in saw hits (7 HP), of landing in something drawn (4 to 13 HP)
# Tisiphone (Harpy3). One drawn pose, Fury3BeamCharge, starts two attacks
# (WeaponData.lua): the whip chain (HarpyWhipCombo1, 0.65 s charge, then
# combo2 with a 0.1 s charge and the 450-radius combo3 burst) and the ring
# (HarpySlowBeam360, 0.5 s charge). In live070b and live070d a charge still
# drawn after 0.55 s was the whip every time and one gone by 0.50 s was the
# ring (handoff 084), so the last sampled age tells them apart. The short
# combo2 charge (gone by about 0.1 s) belongs to the whip.
_TISIPHONE = "Harpy3"
_TISIPHONE_CHARGE = "Fury3BeamCharge"
_TISIPHONE_WHIP_RADIUS = 520.0  # combo3 DamageRadius 450 plus the hero's footprint
_TISIPHONE_RING_AGES = (0.35, 0.52)  # last sampled age of a ring-length charge
_TISIPHONE_WHIP_FROM = 0.50  # a charge sampled this late may still be combo1
# The whip and ring ages overlap on purpose: a charge last sampled between
# 0.50 and 0.52 s starts both the ring and the whip hold, since either may
# follow (the decision interval can miss the last frames of a long charge).
# Hold the disc round her after the charge ends: live070b and live070d had
# combo3 1.3 to 1.4 s after combo1, and the combo2 pose (1-2 bridge frames)
# can fall between decisions. After a sampled combo2 charge, combo3 is next.
_TISIPHONE_WHIP_HOLD = 1.6
_TISIPHONE_COMBO2_HOLD = 0.8
# The whip does not swing in place (handoff 092). Combo1 and combo2 are a box
# attached to her, 460 forward and 210 to either side at the far end
# (HarpyWhipCombo1), carried 410 to 610 units along her facing in the 0.4 s
# after the charge. She neither moves nor turns during the charge, so the
# slash covers a corridor along the facing she shows: 230 to either side (210
# plus the hero) and 1100 long (the box plus the lunge). Backing straight out
# keeps the hero in it. The disc round her stays, so a step that leaves the
# corridor still gains distance (the ring core, if the charge is the ring).
_TISIPHONE_WHIP_SIDE = 230.0
_TISIPHONE_WHIP_REACH = 1100.0
_TISIPHONE_WHIP_BACK = -40.0  # the box starts at her: only the hero's footprint behind
_TISIPHONE_WHIP_LUNGE = 0.5  # keep the corridor this long after the charge (0.4 s lunge plus a frame)
# Combo2 re-aims at the hero on a 1-2 frame charge, lunges again along the new
# facing, and combo3's 450-radius burst follows about 0.55 s after that
# charge where the lunge ended (up to 610 along). A charge this soon after a
# long one is combo2: combo3 and its 1.5 s recovery come before any new attack.
_TISIPHONE_COMBO2_WITHIN = 1.3
# Combo2's charge was last sampled at 0.01 to 0.09 s in all 31 chains of
# sessions 070 and 071 (handoff 093 round 3). A charge drawn past that, plus
# a bridge frame, is not combo2 even within 1.3 s of a long one.
_TISIPHONE_COMBO2_MAX_AGE = 0.14
# A stall failure recorded with terrain unknown is dropped on mapped floor only
# this far from where it failed: four times the 5-unit stall test, so position
# jitter across a mapped wall edge does not reset it.
_UNKNOWN_STALL_CLEAR = 20.0
_TISIPHONE_COMBO2_LUNGE = 610.0
# The long charge may dash only while the dash recovers (dash_cooldown_steps
# decisions at the current decision interval) before combo2's charge can
# show. In the five session 070 and 071 fights the first combo2 pose sample
# came 1.00 to 1.60 s after the long charge's first sample (31 chains,
# handoff 093 round 2). At the usual 0.1 s decision that is an age of 0.2 s.
_TISIPHONE_COMBO2_DASH_BY = 1.0
_TISIPHONE_BURST = 470.0  # combo3 DamageRadius 450 plus the hero
# HarpySlowBeam360 (EnemyWeapons.sjson, WeaponData.lua): 3 ticks 0.9 s
# apart; each fires 36 HarpySlowBeam orbs 0.025 s apart and 10 degrees apart
# from her position, speed 475, range 2000. She is rooted while firing. The
# launch axis is her drawn facing. The positive turn fits more recorded
# hits, but a few land near that axis at the opposite spiral's timing.
# Keep both timings in that sector without filling the gaps behind her.
_TISIPHONE_RING_CHARGE = 0.5
_TISIPHONE_RING_TICKS = 3
_TISIPHONE_RING_TICK = 0.9
_TISIPHONE_RING_SPOKES = 36
_TISIPHONE_RING_SPOKE_TIME = 0.025
_TISIPHONE_RING_SPOKE_TURN = math.radians(10)
_TISIPHONE_RING_REVERSE_SPOKES = 6  # ambiguous timing within 60 degrees of her facing
_TISIPHONE_RING_RAYS = tuple(
    (spoke, sign * spoke * _TISIPHONE_RING_SPOKE_TURN)
    for spoke in range(_TISIPHONE_RING_SPOKES)
    for sign in ((1, -1) if 0 < min(spoke, _TISIPHONE_RING_SPOKES - spoke)
                 <= _TISIPHONE_RING_REVERSE_SPOKES else (1,))
)
_TISIPHONE_RING_SPEED = 475.0
_TISIPHONE_RING_RANGE = 2000.0
_TISIPHONE_RING_MARGIN = 40.0  # baseline allowance for the orb and hero
_TISIPHONE_RING_MAX_MARGIN = 46.0
_TISIPHONE_RING_HALF_GAP = math.sin(_TISIPHONE_RING_SPOKE_TURN / 2)
_TISIPHONE_RING_CLOCK_PAD = 0.05  # one bridge frame of clock error each way
_TISIPHONE_RING_LATE_PAD = 0.12  # extra time for recorded late arrivals (handoff 096)
_TISIPHONE_RING_REACH = 400.0  # only orbs that can meet a walk or dash this decision
# Inside this radius neighbouring spokes are closer than two margins
# (2 * 40 / sin 10 degrees), so there is no gap to stand in: keep out of it
# until the last tick's orbs have passed it.
_TISIPHONE_RING_DENSE = 2 * _TISIPHONE_RING_MARGIN / math.sin(math.radians(10))
# Handoff 185: a ring whose charge was read in part or not at all (she was out
# of view for the rest, often through the hero's own dodge). A charge last
# sampled at up to 0.60 s can still be the ring: the pose lingers a frame or
# two, and at 0.1 s a decision the whip's 0.65 s looks the same (live096).
# Whichever attack an ambiguous charge was, her next move tells: the ring
# roots her until the last tick, the whip carries her 410 units or more, or
# at least 80 (of 104 recorded) when something blocks the lunge.
_TISIPHONE_WHIP_CHARGE = 0.65
_TISIPHONE_RING_LATEST = 0.60
_TISIPHONE_ROOTED = 40.0  # still standing where she charged
_TISIPHONE_CARRIED = 150.0  # certainly not rooted there
_TISIPHONE_RULED_BY = 0.25  # after the whip's release she has visibly lunged
# A launch seen with no charge is taken for a ring tick if she stands still
# and nothing else explains it: her lightning launches every 0.03 to 0.07 s,
# combo3 comes about 0.5 s after combo2 and 1.6 s at most after combo1's
# charge, while ring ticks are 0.9 s apart. Contact with her body counts as a
# launch too, but she has just moved or turned then; none of 104 rings turned
# more than 5 degrees between the first tick and the last.
_TISIPHONE_LAUNCH_AGES = (0.08, 0.85)
_TISIPHONE_TICK_GAP = 0.8  # a launch sooner than this after another is no ring tick
_TISIPHONE_OTHER_POSE = 2.0
_TISIPHONE_STEADY = (0.8, 5.0, math.radians(5))  # for this long before a launch: units, turn
_TISIPHONE_TICK_SLACK = 0.2
# TisiphoneWhipLassoCharge tracks the hero for 1.0 s (AITrackTargetDuringCharge),
# so a dash early in the charge is re-aimed. Walk across her line and dash
# once the release is near.
_TISIPHONE_LASSO = "TisiphoneWhipLassoCharge"
_DASH_FROM_AGE = {_TISIPHONE_LASSO: 0.75}
# Tisiphone's lunge (HarpyLassoLunge, chained after the lasso): drawn
# Fury3LungeCharge for 0.7 s, facing fixed at the start of the charge
# (AITrackTargetDuringCharge false). On release she lunges along that facing
# and, from the same moment, the dumb-fire HarpyLungeSurgeBeam fires 8 ticks
# (FireCooldown 0.02, WeaponData.lua), each two HarpyBeamTisiphone beams at
# +90 and +270 degrees to her facing (ProjectileAngleStartOffset 90,
# ProjectileAngleOffset 180, EnemyWeapons.sjson), speed 800, range 2000,
# 4 damage (EnemyProjectiles.sjson). Each tick fires from where she is on the
# lunge, so the beams form two walls, one on each side of the lunge line,
# between her start and about 707 units along it, moving outwards. In
# live070b and live070d the shot origins were 97-105 units apart (her lunge
# speed of about 4000 at one tick each 0.025 s), and the eight recorded hits
# sat 27-382 units along her line and 168-410 units to either side, within
# 6-38 units of the rebuilt beam front (the hit ledger lags a frame). A wall
# outruns a walk or a dash sideways, so the only ways out are behind her start
# or past the far end of the walls (off the lunge line itself).
_TISIPHONE_LUNGE = "Fury3LungeCharge"
_TISIPHONE_LUNGE_CHARGE = 0.7
_TISIPHONE_LUNGE_RELEASE = 0.35  # 1381 units at most in session 070, about 4000 a second
# The lunge box inherits HarpyLunge, as Alecto's does; her lunge carried
# her up to 1381 units in session 070, so the front reaches past that.
_TISIPHONE_LUNGE_ALONG = (-78.0, 1550.0)
_TISIPHONE_BEAM_TICKS = 8
_TISIPHONE_BEAM_TICK = 0.025
_TISIPHONE_BEAM_SPACING = 101.0
_TISIPHONE_BEAM_SPEED = 800.0
_TISIPHONE_BEAM_RANGE = 2000.0
# Beam half-width 14 plus the hero's 20 plus padding. Over half the spacing,
# so the wall has no gap to stand in.
_TISIPHONE_BEAM_MARGIN = 55.0
_SIDE_BEAM_SAMPLE = 10.0  # spacing of clearance samples along a step
# Her fastest movement along the lunge line (one tick's spacing per tick,
# plus a tenth), used to bound where a tick fired from a later sighting.
_TISIPHONE_LUNGE_SPEED = 1.1 * _TISIPHONE_BEAM_SPACING / _TISIPHONE_BEAM_TICK
# Seconds of escape slack at which an in-wall position scores 0.75 (and
# -0.25 s scores 0.25); only the order matters to the scorer.
_TISIPHONE_BEAM_SLACK = 0.25
_BEAM_DASH_THROUGH = 280  # a dash this close ends past her
# The pose ends when the volleys start: 15 volleys 0.25 s apart, each
# re-aimed at the hero (EnemyAI.lua), so keep circling her for about 4 s
# while still swinging (review).
_BEAM_VOLLEY_DECISIONS = 40
_WHIRL_RADIUS = {
    # No Hydra slam entry: its wind-up pose is an idle animation (WeaponData.lua:7403),
    # so the mod never exports one (review 026).
    "FuryWhipWhirlCharge": 550, "FallingCrusherShadow": 380,
    _DIVE_CHARGE: 340,  # fallback for poses without a supported source row
    "ShadeShield_PreSlam": 310, "TheseusSpearSpin_PreAttack": 400, "TheseusSpinPreview": 400,
    "HadesBattleAttackSpin_Start": 600, "HadesSpinPreview": 600,
}
# How far off each melee wind-up is dodged (_windup_reflex_rows).
_MELEE_CUE_REACH = {**_LUNGE_REACH, **{name: radius + 40 for name, radius in _WHIRL_RADIUS.items()}}
# Beyond these distances the cue is far enough off that walking across its
# line is enough, so the dodge steps instead of spending a dash. Live
# 2026-11-27 (heuristic-v3b) 161 of 297 dashes answered Numbskull
# (WretchSwarmer) lunges and 36 the Lout's 0.66 s wind-up (PunchingBagUnitWeapon,
# WeaponData.lua:14175); a lob is aimed where the hero stood, so walking off
# that spot is enough at range. Starting values for the live check.
_DASH_WITHIN = {
    "EnemyWretchSwarmerAttackCharge": 200,
    "EnemyWretchGluttonAttackCharge": 350,
    "EnemyWretchCasterAttackCharge": 0,  # a bolt: always walk across it
}
# A spike plate fires at a unit within 100 of it (SpikeTrap AIAttackDistance,
# EnemyData.lua) 0.2 s later and hits its own body, so a dash must not end
# near an armed plate. The dash covered a median 303 units in 0.25 s live
# (75th percentile 380), so landing is checked at several fractions of it.
_LANDING_CLEARANCE = 120.0
_LANDING_FRACTIONS = (0.75, 1.0, 1.3)
_HALF_TURN = AIM_SECTORS // 2
_QUARTER_TURN = AIM_SECTORS // 4
# Skull-Crusher touchdown (handoff 150). The drawn FallingCrusherShadow fx
# (0.5 s, mod FxLifetime) precedes a blast of DamageRadius 380 (Elite 420)
# with DamageRadiusScaleY 0.6 (Game/Projectiles/EnemyProjectiles.sjson,
# CrusherUnitTouchdown{,Elite}). Live087-090 B_MiniBoss01: blasts landed
# 0.60-0.73 s after the cue, hit at an elliptical 403-412 and missed from 420.
# A north or south escape therefore needs 0.6 of the east or west distance.
_CRUSHER_SHADOW = "FallingCrusherShadow"
_TOUCHDOWN_RADIUS, _TOUCHDOWN_ELITE_RADIUS = 380.0, 420.0
_TOUCHDOWN_Y_SCALE = 0.6
_TOUCHDOWN_MARGIN = 40.0  # sampling lag before the blast and the hero's body
_TOUCHDOWN_LANDS = 0.8  # game seconds from cue onset; the recorded maximum was 0.73 s
_ASPHODEL_SKIRMISHES = ("B_Combat", "B_MiniBoss")
_CLOSE_RETREAT_SECONDS = 0.35
_LAVA_CONTACT_SECONDS = 1.0
_UNMAPPED_LAVA_CONTACT_CLEARANCE = 35.0
_SPAWN_REVERSE_SECONDS = 0.6


# Decisions without a route, with the visit-wide island search budgets spent,
# before Crush Shot may use the old 550 range at a target whose own search
# never ran (about 3 s at 0.1 s per decision).
CRUSH_NO_SEARCH_DECISIONS = 30
# The same wait while escalation is still allowed: the 48-decision stall that
# starts it, up to 128 escalation slices, then the 30 above.
CRUSH_ESCALATION_WAIT_DECISIONS = 48 + 128 + 30

@dataclass(frozen=True)
class HeuristicConfig:
    weapon: str = "SwordWeapon"  # what the runner picks up in the courtyard; he fights with what he holds
    # Initial values in world units. Calibrate against the actual weapon and room.
    preferred_min: float = 180.0
    preferred_max: float = 240.0
    # Walking turns Zagreus to face his movement, so backing off to the
    # preferred band turned him away and the next decision walked him back:
    # a 120-168 ping-pong with a swing only now and then (simulated with
    # facing following movement, review 2026-11-27). Back off only when
    # nearly on top of the target.
    retreat_below: float = 100.0
    attack_range: float = 240.0
    attack_cooldown_steps: int = 5  # minimum interval between presses on the decision grid
    facing_tolerance: float = 45.0  # degrees
    dash_range: float = 95.0       # close-range fallback after visible damage
    dash_distance: float = 300.0   # provisional base range, see synthesis section 4
    cast_min: float = 280.0
    cast_max: float = 550.0
    # Crush Shot (AphroditeRangedTrait) swaps in AphroditeProjectile: a straight
    # shot with range 200 and a blast radius of 200, launched 25 degrees off
    # the aim. The trait's own AutoLockRange is 440 (TraitData.lua). In
    # live070c, 51 of 70 casts below 440 hit and 11 of 70 from 440 up did
    # (9 of 48 from 440 to 550, 2 of 22 beyond 550), which is where the
    # session's cast hit rate fell. Cap the spend there. A failed island
    # search may still fire out to cast_max when no bank inside this cap
    # can be reached.
    crush_cast_max: float = 440.0
    recent_damage_steps: int = 3  # includes the decision that sees the HP drop
    # Reflex dashes (wind-up dodges, the close-range fallback) wait this many
    # decisions (0.1 s of game time each, 0.12 s measured) after a dash; lava
    # and lit fuse escapes do not.
    # RushWeapon's clip refills 0.74 s after its first dash (PlayerWeapons.sjson).
    # The save has had two charges since Greater Reflex was bought on
    # 2026-11-27, but the policy plans with one: a press with none left is
    # dropped while its cue counts as answered. Eight decisions is at least
    # 0.8 s of game time (review: seven is exactly 0.70 s at the 0.1 s floor).
    # The encoder's dash recency feature spans the same window.
    dash_cooldown_steps: int = 8
    sword_combo: bool = False
    nova_weave: bool = False  # the special between the swings (handoff 218); not `use_special`, which has its own rule
    use_call: bool = False  # the live heuristic can press a button outside the learned action space
    use_special: bool = False  # opt in after verifying Nova fires live
    # Drawn spawn circles (obs.spawns, handoff 071) with no enemy on screen:
    # wait in this band from the nearest circle. Live069 units became
    # hittable about 1.75 s after the circle appeared, and attacks or casts
    # at a circle before then hit 18-28% of the time against 90% (attacks)
    # and 67% (casts) at drawn enemies. Inside the band the first swing or a
    # short step reaches the enemy when it appears, without standing on it.
    spawn_standoff_min: float = navigation.SPAWN_CLEARANCE
    spawn_standoff_max: float = 320.0


def _bearing(row: UnitRow, facing: float) -> float:
    distance, dx, dy, _ = row
    return math.atan2(-dy, dx) if distance else facing


def _hero_half_width(normal: tuple[float, float]) -> float:
    """How far the hero's collision shape reaches along a unit vector."""
    return max(x * abs(normal[0]) + y * abs(normal[1]) for x, y in _HERO_CORNERS)


def _away(aim: int) -> int:
    return (aim + _HALF_TURN) % AIM_SECTORS + 1


# Spawners keep refilling the room; live 2026-11-27 two of six baseline deaths
# were in the Skullomat room A_Combat07 (Witch shots and Numbskull bites).
# A Soul Catcher sends 18 butterflies every 11 s that home on him for 15 s and die
# with it (EnemyProjectiles.sjson, DieWithOwner). It keeps away from him, so as the
# nearest enemy it was always the last: 0 to 27 HP lost when dead within 11 s, 48 to
# 169 after 20 s and more (handoff 288). Only a flame wheel comes before it, and
# a neighbour that winds up (`_adjacent_target`). To strike every enemy in reach on
# the way cost the whole gain in the model.
_CATCHER = "FlurrySpawner"
_SPAWNER_PRIORITY = {"LightSpawner": 2, _CATCHER: 3}
_CATCHER_STAY = 150.0  # of two Catchers he stays on the one he goes for, unless the other is so much nearer
_CATCHER_PAUSE = 60  # decisions that he leaves one alone after no way to it was found
# The mini-boss Soul Catcher of C_MiniBoss02: new Shades come without end until
# it is dead (EncounterData.lua, CancelSpawnsOnKillAll), so nothing else there
# is worth a pursuit (handoff 255).
_ENDLESS_SPAWNER = "FlurrySpawnerElite"
_CATCHERS = {_CATCHER, _ENDLESS_SPAWNER}
# It stands between two bands of pits and hardly moves, and the way round them
# is long (handoff 322). A dash must save so many seconds, since he is then without one.
_OVER_ROOM, _OVER_SAVES, _OVER_REACH = "C_MiniBoss02", 0.8, 220.0
_OVER_PLACES = 90  # of about 1,050 reckoned at each decision; he makes 13 or more before it appears
_OVER_LANDS = 0.35  # by then a dash that was sent has carried him over, or it came to nothing
_OVER_PAUSE = 8.0  # then he goes round for so long
_OVER_NEARER, _OVER_NO_NEARER, _OVER_GOAL_MOVED = 0.1, 1.0, 100.0  # seconds of way, seconds of walking, units
_OVER_BLOWS = {**_MELEE_CUE_REACH, _BOW_POSE: _BOW_RANGE}  # how far off a wind-up counts
_OVER_UNREAD = 350.0  # how far off one counts whose pose the picture is too low to read: the slam of a shield Shade
_OVER_IGNORED = (0.18, 130.0)  # so long after a press he has come farther than this, or the game took no dash
_OVER_TOUCHES = 0.5  # butterflies expected before the next dash
# Boons that change how far a dash goes (TraitData.lua, WeaponRange of the rush weapons), by 0.5 to 1.5 times.
_DASH_RANGE_TRAITS = {"ChaosCurseDashRangeTrait", "SpearDashMultiStrike", "FistDetonateTrait",
                      "RapidRushTrait", "HermesPlannedRushTrait"}
_ISLAND_SPAWNERS = {"LightSpawner", "FlurrySpawner"}
# A live080 bank pose took 599 decisions to reach a swing in offline play.
_SPAWNER_STALL_DECISIONS = 400
# New ground along a bank can go on counting for the whole visit (Grok review
# of 3229100), so getting no nearer ends the pursuit as well.
_SPAWNER_NO_NEARER_DECISIONS = 800
_SPAWNER_RETRY_DECISIONS = 48
# After a timeout the search still has budget, so a short pause would go
# straight back to the same crossing.
_SPAWNER_TIMEOUT_RETRY_DECISIONS = 150
_SPAWNER_DEFENCE_INTERVAL = 12
# A skull's lunge costs 3 HP. Dodging each one kept the hero from a spawner
# 4 to 7 s away for four minutes (live082, B_Combat09), so a pursuit takes them.
# Only while it gets closer: pinned for this long, it dodges again (review).
_SKULL_LUNGE = "EnemyWretchSwarmerAttackCharge"
_SKULL_LUNGE_PROGRESS_DECISIONS = 80
# The burn vignette lingers for about 1.4 s after one touch. On mapped ground
# this far from where it started (or last cost HP) the escape is over; without
# a limit it ran 500 units across the bank and back into the lava (live082).
_UNMAPPED_LAVA_ESCAPE = 150.0
# Lava ticks every 0.2 s. A single loss beside an enemy that has just attacked
# is taken for its hit, not for a new burn (review).
_BURN_TICK_GAP = 0.45
_BURN_ATTACKER_RANGE = 250.0

# The Bone Hydra (handoff 128; measured on the two fights in live082, B_Boss01).
# Its slam has no wind-up pose: the main head fires from idle, hops, and the
# 510 by 0.55 blast follows 0.55 s later (17 of 17 such cues were slams). The
# blast front grows at 2000 units/s, so it takes another 0.25 s to the edge.
_HYDRA_SLAM_WINDOW = 0.95
_HYDRA_SLAM_CLEARANCE = 540.0
_HYDRA_SLAM_Y_SCALE = 0.55
# In the last stage (HydraSlamFrenzy) the next slam fires 0.65 s after the last
# one, right after its blast, so a decision can miss the blast's own cue.
_HYDRA_SLAM_LAND = 0.62
_HYDRA_LAST_STAGE = 0.33  # health bar
_HYDRA_CHAIN = 1.0  # a side head's fires closer together than this are one attack
# The side Slammer opens a slam and a bite with the same cue. For the bite it
# pulls back about 100 units within two frames; for a slam it stays or leaps at
# the hero (handoff 184: 26 slams at 0 or more, 104 of 106 bites under -30).
_HYDRA_PULL_AGE = 0.08
_HYDRA_PULL_BACK = 15.0
_HYDRA_LANDS_BY = 0.7  # the blast cues 0.55 s after the slam, the snap 0.8 s after the bite
# Any side head's bite (handoff 297): it pulls back from him (85 of 87 bites by more
# than 30 units, 5 of 64 other attacks), then neither moves nor turns until the snap.
# The head lunges with the snap: 51 of 53 hits took heroes up to 380 ahead of where it
# stood (the others at 427 and 479), none more than 96 to the side. A dash protects him from
# 0.05 to 0.29 s after its decision, so one after the snap comes too late.
_HYDRA_BITE_PULL = 30.0
_HYDRA_BITE_SNAP = 0.8
_HYDRA_BITE_DASH = 0.23
_HYDRA_BITE_HALF = 150.0
_HYDRA_BITE_BEHIND, _HYDRA_BITE_AHEAD = 50.0, 380.0
# HydraDart leaves the mouth 150 units out (BarrelLength), so it starts beyond
# a hero who stands against the head: 0 of 15 darts hit at 33 to 55 units,
# while 4 or 5 of each volley of 5 hit a hero standing at 97 to 215.
_HYDRA_DART_POSE = "EnemyHydraRangedPreAttack"
_HYDRA_LUNGE_POSE = "EnemyHydraLungePreAttack"
_HYDRA_DART_BARREL = 150.0
_HYDRA_DART_CONTACT = 45.0  # replays 33 of the 40 recorded hits, most to the frame
_HYDRA_DART_DASH = 0.3  # dash across a dart this long before it arrives
# A Dartmaker's shot at a hero closer than this hits as it leaves the barrel, so
# the dash goes by the rhythm he has seen: 1.6 s of pose, then five 0.6 s apart.
_HYDRA_DART_CLOSE = 300.0
_HYDRA_DART_BEAT = 0.6
_HYDRA_DART_LEAD = 0.2
_HYDRA_DART_STALE = 1.9  # its pose can stay drawn for 9 s after the darts; a bite after that is no dart
# A dart drawn on screen (obs.shots, handoff 196). Its place is rounded to 25
# units each way, so up to 18 off. Within that of a followed one it is the same.
_HYDRA_DART_ROW = "dart"
# A Dracon's dart flies the same way: 550 units/s, turning 90 degrees/s (handoff 200).
# It touched him at 23 to 61 units in 121 logged hits.
_BONE_DART_ROW = "bone_dart"
# A Gorgon's petrifying shot: slower, and it turns faster (handoff 373).
_PETRIFY_ROW = "petrify"
_HYDRA_DART_ROUNDING = 18.0
_HYDRA_DART_SAME = 120.0
_HYDRA_DART_SAME_TURN = math.radians(45)
_HYDRA_DART_SIGHT = 0.6  # seconds a drawn dart is followed ahead
# Dash across, or else step aside from, one that arrives sooner than this after
# the next decision. Earlier steps cost more swings than they save (handoff 196).
_HYDRA_DART_NOTICE = 0.1
_HYDRA_DART_SIDESTEP = 0.2
_BRIMSTONES = ("HeavyRanged", "HeavyRangedElite")  # they float, also out over a rail or a pit (handoff 404)
_FAR_AHEAD = 12  # cells of the way to a far crystal (380) at the end of which he heads
# The decision cooldown can outlast the 0.74 s clip refill during slow
# walks. Allow for input latency and error in the visible frame clock
# (handoffs 157 and 158). Measure from the most recent press, including a
# navigator dash, so the same bound works with or without Greater Reflex.
_DASH_RECHARGE = 0.85  # game seconds
# He stands at the landing before he can walk on. From the press to the next
# step: median 0.45 s in live116, 0.43 s in live115, one in ten over 0.7 s
# (handoff 260).
_DASH_REST = 0.70
_DASH_CARRIED = 110.0  # units: farther than he walks in a slow decision before the press
_PIT_STRICT = 20  # decisions he looks for a place with room for every length of dash
# Over the pit the first 4 presses of cast hit and the other 101 did not, from
# 524 units on (live116), though elsewhere casts from there hit as often as from
# nearer. They must not keep him on his bank: only from here, and for so long.
_PIT_CAST = 500.0
_PIT_CASTS = 6.0
_PIT_STEPS = 60  # decisions on the way to a dash over a pit; as many again without it, then anew
# A press locks him for up to 0.4 s (navigation.LOCK_FRAMES) and a stall takes
# two decisions to show, so one that ends within this time of the first look
# after a press says nothing about the floor. A hit does not count: under the
# Soul Catcher's butterflies he would never look for another way (257).
_HELD_SECONDS = 0.5
_HYDRA_HUG = 55.0
_HYDRA_HUG_RANGE = 350.0
_HYDRA_HUG_WALKS = 8  # decisions; 350 units take seven
# HydraRoar*: waves 120 by 160, 10 degrees apart, speed 300 + 450/s: 3 from a
# side Wavemaker; from the main one 5 (Roar2), 12 (Roar3) or a volley of 11
# single aimed waves 0.15 s apart (EnemyWeapons.sjson, WeaponData.lua).
_HYDRA_ROAR_POSE = "EnemyHydraRoarPreAttack"
_HYDRA_SUMMONER = "HydraHeadImmortalSummoner"
# Earliest and latest measured Crusher hits, with room for a bridge frame.
# Most land at 0.91 s, but live133 also had impacts around 0.66 s.
_HYDRA_BOULDER_EARLY = 0.64
_HYDRA_BOULDER_OVER = 1.02
_HYDRA_BOULDER_REACH = 400  # 380 by 228, plus room for launch-position error
_HYDRA_BOULDER_WALK_HOLD = 0.50  # the longest changed hold in the replay was 0.49 s
_HYDRA_ROAR_CLEARANCE = 110.0
_HYDRA_ROAR_RANGE = 1600.0
_HYDRA_ROAR_ENOUGH = 0.4  # a dash out of the wide fan must land this clear; waiting for 1 costs more hits
_HYDRA_ROAR_DELAY = 0.08
_HYDRA_ROAR_HALF = math.radians(10)
_HYDRA_ROAR2_HALF = math.radians(20)
_HYDRA_ROAR3_HALF = math.radians(55)
# ProjectileAngleOffsetScaleY: the fan is laid out on the foreshortened floor, so
# it looks wider when it points up or down (Roar3: 65 degrees) than sideways (43).
_HYDRA_ROAR_Y_SCALE = 0.65
_HYDRA_ROAR_VOLLEY = 0.4  # shots closer than this are a volley, not a fan
# A volley's shots leave 0.16 s apart. Two cues this far apart are one even if
# its pose was never in view: a slam's cues are 0.07 or 0.55 s and more apart.
_HYDRA_VOLLEY_GAPS = 0.12, _HYDRA_ROAR_VOLLEY
_HYDRA_ROAR_CHARGE = 1.1  # length of the drawn pose
_HYDRA_ROAR_LATE = 0.15   # a volley's first wave came up to 1.23 s after it began; later none is due
# In 37 recorded hits a wave touches the hero up to 85 units ahead of its
# centre, and still hits him again about 130 behind it.
_HYDRA_ROAR_FRONT = 85.0
_HYDRA_ROAR_TAIL = 130.0
_HYDRA_ROAR_DASH = 0.3  # dash this long before the front arrives
# Without the drawn pose the pull-back tells: from just before the cue a Roar
# nets 60 to 80 units, a bite 130 or more (34 Roars, 26 bites).
_HYDRA_ROAR_AGE = 0.1
_HYDRA_ROAR_PULL = 95.0
# A Wavemaker stops turning to him 0.5 s before a Roar and turns again just
# before its fire cue can be read. Its facing before the cue is the way the
# waves go: right within 1 degree for all of 242 Roars; 0.05 s after the launch
# for 134 of 240 (327).
_HYDRA_ROAR_AIMED = 0.45
# A drawn wave and one followed from its cue are the same if this close.
_HYDRA_ROAR_SAME = 200.0
_HYDRA_ROAR_SAME_TURN = math.radians(12)
_HYDRA_ROAR_SIGHT = 1000.0  # how far ahead of a drawn wave its lane is kept clear


@dataclass(frozen=True)
class _DartKind:
    charge: float  # length of the drawn pose
    window: float  # from the first shot past the last, and before the next attack can start
    speed: float
    turn: float  # radians per second
    life: float


# HydraDart: five aimed shots 0.6 s apart. HydraDartVolley, once the bar is
# below 66% and the head is open again: 13 shots 0.1 s apart, fanned 90 degrees
# each way (WeaponData.lua, EnemyProjectiles.sjson). Both draw the same pose,
# but the fan's lasts 1.3 s instead of 1.6. The fan is not in any log yet.
_HYDRA_AIMED = _DartKind(1.6, 3.0, 550.0, math.radians(90), 2.9)
_HYDRA_FAN = _DartKind(1.3, 2.0, 1200.0, math.radians(110), 1.7)
_GORGON_SHOT = _DartKind(0.0, 0.0, 410.0, math.radians(130), 2.2)  # FreezeShotWeapon
_DRAWN_DARTS = {_HYDRA_DART_ROW: _HYDRA_AIMED, _BONE_DART_ROW: _HYDRA_AIMED, _PETRIFY_ROW: _GORGON_SHOT}
_HYDRA_FAN_HEALTH = 0.66
# A Lavamaker spits from the same pose: up to 2.7 s of lobs at most 0.3 s apart
# (HydraLavaSpit*). They are no darts, and no slam.
_HYDRA_SPIT = _DartKind(1.0, 3.0, 0.0, 0.0, 0.0)
_HYDRA_SPIT_GAP = 0.5


@dataclass
class _HydraHead:
    """One head's attack, read from its drawn pose and fire cue."""

    fired: float = math.inf  # last firedAgo
    onset: float = -math.inf  # when it last fired
    posed: float = -math.inf  # when the dart pose was last drawn
    pose_age: float = 0.0
    pose_late: bool = False  # it was already running when the head came into view
    lunged: float = -math.inf  # when the lunge pose was last drawn
    kind: _DartKind = _HYDRA_AIMED
    release: float = -math.inf  # first dart of this attack
    opening: tuple[tuple[float, float], tuple[float, float]] | None = None  # place and hero bearing, slam or bite
    slam: float = -math.inf
    landed: tuple[float, float] | None = None  # where the slam came down
    wave: tuple[tuple[float, float], float] | None = None  # place and axis of a fire cue: Roar or bite
    # A fire cue that may open a bite: when, the head's place before it and the hero's bearing.
    cue: tuple[float, tuple[float, float], tuple[float, float]] | None = None
    snap: float = -math.inf  # when the jaws of a bite close
    walks: int = 0  # decisions spent walking in during this attack
    stalls: int = 0
    gap: float = math.inf  # distance at the last of them
    seen: tuple[float, tuple[float, float]] | None = None  # when and where at the last decision
    facing: tuple[float, float] | None = None  # when and which way, in radians, at the last decision


@dataclass
class _HydraDart:
    x: float
    y: float
    heading: float
    launch: float
    kind: _DartKind
    known: bool = False  # a drawn one that has replaced a followed one


# The main Wavemaker's Roars: a volley's shots, or a frenzy's up to five fans 0.65 s apart.
_HYDRA_ROARS = _DartKind(1.1, 3.5, 0.0, 0.0, 0.0)
_HYDRA_ROAR_GAP = 0.9


@dataclass
class _HelperChase:
    """Hades' helper he goes for, in one visit."""
    visit: tuple
    ident: int | None = None
    left: float = math.inf  # its health and armour, as shares
    since: float = -math.inf  # when it last lost some, or he turned to it
    failed: int | None = None  # the last he got nowhere with
    pause: float = -math.inf  # until then Hades comes first


@dataclass
class _HydraRoar:
    origin: tuple[float, float]
    axis: float
    launch: float
    half: float  # half the fan's angle; 0 for one wave of a volley
    owner: int | None
    side: bool = False  # a side head's: its waves start slower up and down the picture (327)

    @property
    def drawn(self) -> float:
        """The way the middle wave really flies: the head's facing, flattened
        like the fan. 0.0 degrees off in the median of 176 volley shots, where
        the facing itself is up to 12 off (handoff 197)."""
        return math.atan2(_HYDRA_ROAR_Y_SCALE * math.sin(self.axis), math.cos(self.axis))

    @property
    def start(self) -> float:
        """The speed the waves start with."""
        return 300 * (1 - 0.35 * abs(math.sin(self.drawn))) if self.side else 300.0

    def centre(self, now) -> float:
        """How far the waves have come."""
        age = max(0.0, now - self.launch - _HYDRA_ROAR_DELAY)
        return self.start * age + 225 * age * age


def _hydra_goals(targets: list[UnitRow]) -> list[UnitRow]:
    """Drop the Hydra's main head while its side heads live.

    At 66% and 33% health it summons them and takes no damage, under a drawn
    dome, until they are dead (EnemyData.lua, HydraHeadImmortal AIStages). In
    the first fight (live082) the hero kept swinging at it from 66% on."""
    def side(row):
        name = row[3].get("name") or ""
        return name.startswith("HydraHead") and not name.startswith("HydraHeadImmortal")
    if not any(side(row) for row in targets):
        return targets
    return [row for row in targets if not (row[3].get("name") or "").startswith("HydraHeadImmortal")]


def _point_segment_distance(p: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    ax, ay = b[0] - a[0], b[1] - a[1]
    length2 = ax * ax + ay * ay
    if not length2:
        return math.dist(p, a)
    t = max(0.0, min(1.0, ((p[0] - a[0]) * ax + (p[1] - a[1]) * ay) / length2))
    return math.dist(p, (a[0] + t * ax, a[1] + t * ay))


def _along(start: tuple[float, float], end: tuple[float, float], sector: int) -> float:
    """Distance from start to end along a 0-based sector's direction."""
    return (end[0] - start[0]) * math.cos(sector * SECTOR_ANGLE) - (end[1] - start[1]) * math.sin(sector * SECTOR_ANGLE)


def _danger_rows(hazards: list[UnitRow]) -> list[UnitRow]:
    """Hazard rows that can hurt the hero; pots, rubble and decoration are not."""
    return [row for row in hazards
            if hazard_class(row[3]) in ("plate", "lane", "fuse", "lava") and not row[3].get("disabled")
            and not walkgraph.small_mine(row[3])]


def _fuse_rows(hazards: list[UnitRow]) -> list[UnitRow]:
    """Whatever can blow up near him, but for the small mines (`_out_of_mines`)."""
    return [row for row in hazards if hazard_class(row[3]) == "fuse" and not walkgraph.small_mine(row[3])]


def _landing_rows(hazards: list[UnitRow]) -> list[UnitRow]:
    """Hazards a dash must not end on: armed plates and lit fuses."""
    rows = []
    for row in hazards:
        unit, kind = row[3], hazard_class(row[3])
        name = unit.get("name") or ""
        if kind == "plate" and not unit.get("disabled"):
            rows.append(row)
        elif kind == "fuse" and (unit.get("fusing") or name.startswith("ImpulseMine")):
            rows.append(row)
    return rows


def _lands_clear(position, end, landing: list[UnitRow]) -> bool:
    """Whether a step ends clear of the hazards of `_landing_rows`."""
    for _, dx, dy, unit in landing:
        rx, ry = position[0] + dx - end[0], position[1] + dy - end[1]
        if (_in_blast(unit.get("name") or "", rx, ry) if hazard_class(unit) == "fuse"
                else math.hypot(rx, ry) <= _LANDING_CLEARANCE):
            return False
    return True


def _target_priority(row: UnitRow) -> int:
    # Unarmed Exalted can rearm and regain a body. Take the visible shade
    # first while it is in sword reach, before starting another pursuit.
    if row[0] <= _ADD_CLEAR_RANGE and (row[3].get("name") or "").startswith("ShadeNaked"):
        return 0
    spawner = _SPAWNER_PRIORITY.get((row[3].get("name") or "").removesuffix("Elite"))
    # A Catcher that he only remembers is no better a goal than another enemy.
    if spawner is not None and not (row[3].get("name") == _CATCHER and row[3].get("lastSeen")):
        return spawner
    threat = enemy_threat_class(row[3])
    if threat == "wringer" and row[0] > _WRINGER_GRAB_RANGE:
        return 6
    return _KILL_PRIORITY.get(threat, 6)


def _is_crusher(enemy: dict) -> bool:
    return (enemy.get("name") or "").startswith("CrusherUnit")


def _touchdown_gap(point, origin) -> float:
    """Distance in the touchdown blast's ellipse, in its east-west units."""
    return math.hypot(point[0] - origin[0], (point[1] - origin[1]) / _TOUCHDOWN_Y_SCALE)


def _room_visit(obs: dict) -> tuple:
    room = obs.get("room") or {}
    return room.get("name"), room.get("depth")


def _in_blast(name: str, dx: float, dy: float) -> bool:
    radius, y_scale = _blast_shape(name)
    return math.hypot(dx, dy / y_scale) <= radius


def _facing_axes(angle_deg: float) -> tuple[tuple[float, float], tuple[float, float]]:
    """Unit along and left vectors for a drawn facing. World Y increases down."""
    theta = math.radians(angle_deg)
    along = (math.cos(theta), -math.sin(theta))
    side = (-along[1], along[0])
    return along, side


def _axis_offset(origin: tuple[float, float], along, side, point) -> tuple[float, float]:
    dx, dy = point[0] - origin[0], point[1] - origin[1]
    return dx * along[0] + dy * along[1], dx * side[0] + dy * side[1]


@dataclass
class _Bow:
    """A bow Shade's volley as he has seen it: when the next arrow comes, at the
    earliest and at the latest, and how many are left. `origin` is None for one
    he has not seen: only the marker on him told of it."""
    early: float
    late: float
    left: int
    drawn: bool
    origin: tuple[float, float] | None
    los: bool | None
    shot: float | None = None  # when this arrow was seen to leave
    live: bool = False  # he has begun to cross its line
    lane: tuple | None = None  # the place and facing seen at release


@dataclass
class _Spear:
    """A Longspear Shade's drawn attack: a leap (nth 0) or its nth thrust."""
    nth: int
    start: float
    hits: float
    seen: float  # when its pose was last drawn
    origin: tuple[float, float]
    angle: float
    last: bool  # no further thrust follows
    place: tuple[float, float]  # where it was last seen
    unsure: bool = False  # it may be the second thrust: he did not see what came before
    pose: float = 0.0  # when the pose came up; `start` is the last look before it turned, if it has


def _flame_wheel_contains(dx: float, dy: float) -> bool:
    """Whether (dx, dy) from a flame wheel lies in its death-blast ellipse."""
    return math.hypot(dx / _FLAME_WHEEL_SCALE_X, dy / _FLAME_WHEEL_SCALE_Y) <= _FLAME_WHEEL_RADIUS


def _walk_endpoint(position: tuple[float, float], move: int, step: float) -> tuple[float, float]:
    angle = (move - 1) * SECTOR_ANGLE
    return position[0] + math.cos(angle) * step, position[1] - math.sin(angle) * step


def _beam_step_clear(
    position: tuple[float, float], end: tuple[float, float],
    zones: list[tuple[float, float, float]], fuses: list[UnitRow],
) -> bool:
    for x, y, radius in zones:
        centre = (x, y)
        start_distance = math.dist(centre, position)
        closest = _point_segment_distance(centre, position, end)
        if start_distance <= radius:
            # Already on a plate or in an axe sweep. Accept outward progress
            # even when this step cannot clear the entire zone.
            if math.dist(centre, end) <= start_distance or closest < start_distance - 1e-6:
                return False
        elif closest <= radius:
            return False
    for _, dx, dy, unit in fuses:
        if unit.get("fusing"):
            radius, y_scale = _blast_shape(unit.get("name") or "")
            start = (-dx, -dy / y_scale)
            finish = (end[0] - position[0] - dx, (end[1] - position[1] - dy) / y_scale)
            if _point_segment_distance((0, 0), start, finish) <= radius:
                return False
    return True


def _brimstone_records(obs: dict) -> list[dict]:
    """Launch estimates only. A row without `est` is not a measured ray."""
    records = []
    for row in obs.get("beams") or ():
        if not isinstance(row, dict) or row.get("est") is not True:
            continue
        values = [row.get(key) for key in ("x", "y", "estBearing", "firedAt")]
        if not all(isinstance(value, (int, float)) and math.isfinite(value) for value in values):
            continue
        _, _, _, age = values
        if age < 0 or age > _BRIMSTONE_FUSE:
            continue
        records.append(row)
    return records


def _path_hits(hits, start, end) -> bool:
    """True if any sample of the swept step meets `hits`, not only the ends."""
    span = math.dist(start, end)
    samples = max(1, math.ceil(span / _SIDE_BEAM_SAMPLE))
    for step in range(samples + 1):
        portion = step / samples
        if hits((start[0] + (end[0] - start[0]) * portion, start[1] + (end[1] - start[1]) * portion)):
            return True
    return False


def _brimstone_frame(row: dict):
    theta = math.radians(row["angle"])
    along = (math.cos(theta), -math.sin(theta))
    side = (-along[1], along[0])
    return (row["x"], row["y"]), along, side, float(row["length"]), float(row["age"]), row.get("id")


def _brimstone_line_distance(frame, point) -> float:
    origin, along, _, length, _, _ = frame
    dx, dy = point[0] - origin[0], point[1] - origin[1]
    along_d = dx * along[0] + dy * along[1]
    clamped = min(max(along_d, 0.0), length)
    nearest = (origin[0] + along[0] * clamped, origin[1] + along[1] * clamped)
    return math.hypot(point[0] - nearest[0], point[1] - nearest[1])


def _brimstone_turn_time(frame, point) -> float:
    """Seconds for this beam to rotate onto the body at `point`.

    Zero on the drawn segment. Infinite past the beam's length. The rate is
    `_BRIMSTONE_TURN` (16 degrees per second), not the rest of the fuse.
    """
    if _brimstone_line_distance(frame, point) <= _BRIMSTONE_HALF:
        return 0.0
    origin, along, _, length, _, _ = frame
    dx, dy = point[0] - origin[0], point[1] - origin[1]
    reach = math.hypot(dx, dy)
    if reach < 1.0 or reach > length:
        return math.inf
    bearing = math.atan2(-dy, dx)
    beam_angle = math.atan2(-along[1], along[0])
    delta = abs(math.remainder(bearing - beam_angle, math.tau))
    alpha = math.asin(min(1.0, _BRIMSTONE_HALF / reach))
    if delta <= alpha:
        return 0.0
    return (delta - alpha) / _BRIMSTONE_TURN


def _brimstone_hits(frame, point) -> bool:
    """On the estimated segment, or a turn that lands during the swing.

    The swing window is the sword lock, and no longer than the fuse still left.
    """
    age = frame[4]
    if age + _SWORD_COMMIT_S < _BRIMSTONE_WARM - _BRIMSTONE_LEAD:
        return False
    window = min(_SWORD_COMMIT_S, max(0.0, _BRIMSTONE_FUSE - age))
    return _brimstone_turn_time(frame, point) <= window


def _safe_to_fire(
    fuses: list[UnitRow], targets: list[UnitRow], aim: int, *, line_range: float, melee_facing: float | None = None,
    bearing: float | None = None,
) -> bool:
    angle = aim * SECTOR_ANGLE if bearing is None else bearing
    for distance, dx, dy, unit in fuses:
        along = dx * math.cos(angle) - dy * math.sin(angle)
        across = dx * math.sin(angle) + dy * math.cos(angle)
        # Pad the swing arc and projectile path to allow for object width.
        swing_can_hit = False
        if melee_facing is not None and distance <= 280:
            body_along = dx * math.cos(melee_facing) - dy * math.sin(melee_facing)
            swing_can_hit = max(along, body_along) >= -40
        line_can_hit = line_range > 0 and -40 <= along <= line_range + 40 and abs(across) <= 80
        if swing_can_hit or line_can_hit:
            name = unit.get("name") or ""
            if _in_blast(name, dx, dy) or not any(
                _in_blast(name, foe_x - dx, foe_y - dy) for _, foe_x, foe_y, _ in targets
            ):
                return False
    return True


@dataclass
class _BeamFireCue:
    origin: tuple[float, float]
    normal: tuple[float, float]
    age: float
    side: int = 0

    def offset(self, position: tuple[float, float]) -> float:
        return ((position[0] - self.origin[0]) * self.normal[0]
                + (position[1] - self.origin[1]) * self.normal[1])

    def step_rank(self, start: float, end: float) -> int:
        if abs(end) <= 1e-6 or (abs(start) > 1e-6 and start * end < 0):
            return 3  # touches the initial bearing at some point along the guard step
        if not self.side:
            return 0
        if self.side * end <= 0:
            return 2
        return 0 if self.side * (end - start) > 1e-6 else 1


@dataclass(frozen=True)
class _RangedZone:
    origin: tuple[float, float]
    margin: float
    normals: tuple[tuple[float, float], ...] = ()
    spread: float = 0.0
    y_scale: float = 1.0
    forward_reach: float | None = None
    near: float = 0.0  # with forward_reach: the along range starts here, not at the origin

    def clearance(self, start, end):
        """Minimum clearance along a step, in units of the hazard margin."""
        ax, ay = start[0] - self.origin[0], start[1] - self.origin[1]
        bx, by = end[0] - self.origin[0], end[1] - self.origin[1]
        if not self.normals:
            return _point_segment_distance((0, 0), (ax, ay / self.y_scale),
                                           (bx, by / self.y_scale)) / self.margin
        result = math.inf
        for nx, ny in self.normals:
            a, b = ax * nx + ay * ny, bx * nx + by * ny
            if self.forward_reach is not None:
                along_start, along_end = ax * ny - ay * nx, bx * ny - by * nx
                lo, hi = self.near - self.margin, self.forward_reach + self.margin
                if max(along_start, along_end) < lo or min(along_start, along_end) > hi:
                    continue
                if along_end != along_start:
                    entry, exit = sorted(((lo - along_start) / (along_end - along_start),
                                          (hi - along_start) / (along_end - along_start)))
                    delta = b - a
                    a, b = a + delta * max(0.0, entry), a + delta * min(1.0, exit)
            lateral = 0.0 if a * b <= 0 else min(abs(a), abs(b))
            if self.spread:
                reach = max(0.0, ax * ny - ay * nx, bx * ny - by * nx)
                lateral -= reach * self.spread
            result = min(result, lateral / self.margin)
        return result

    def landing_clearance(self, near, far):
        """Clearance over the range in which a dash may land."""
        return self.clearance(near, far)

    def walkable(self, position) -> bool:
        """Whether a hazard with a known end is over before a walk can reach it."""
        return False


@dataclass(frozen=True)
class _PuddleZone(_RangedZone):
    """A rat brute's poison puddle (handoff 279). It lies there for 15 s and strikes nobody beside it."""


@dataclass(frozen=True)
class _RockZone(_RangedZone):
    """The ring of a falling rock (handoff 205). It strikes once, `left` seconds on."""
    left: float = 0.0
    strike: float = _ROCK_STRIKE

    def landing_clearance(self, near, far):
        # The walking margin allows for the tracking of a slow way out. A dash
        # needs only the ellipse itself, or a ring beside its way costs him
        # the escape from a slam (Codex review of 57f37f5e).
        return self.clearance(near, far) * self.margin / self.strike

    def walkable(self, position):
        gap = (self.clearance(position, position) * self.margin - self.strike) * self.y_scale
        return self.left * _HERO_SPEED < gap


@dataclass(frozen=True)
class _BombZone(_RockZone):
    """One bomb of a Grenadier's burst (handoff 247)."""
    over: bool = False  # it goes off while the dash protects him, or before

    def clearance(self, start, end):
        return math.inf if self.over else super().clearance(start, end)

    def after_dash(self, taken=False):
        """The bomb as a dash of now lands; `taken`: he accepts this one."""
        return replace(self, margin=self.strike, over=taken or self.left < _BURST_DASH[1])

    def landing_clearance(self, near, far):
        return self.after_dash().clearance(near, far)


@dataclass
class _ShieldSpin:
    """The last drawn punch and the progress of its lunge."""
    began: float
    late: bool
    place: tuple[float, float]
    axis: float
    seen: float
    punch: float | None = None
    spin: float | None = None
    stopped: bool = False
    slow: float = 1.0  # its time against the usual one
    guessed: bool = False  # from the spin's own short pose; the punch's was not seen


@dataclass(frozen=True)
class _ShieldSpinZone(_RangedZone):
    left: float = 0.0
    over: bool = False

    def clearance(self, start, end):
        return math.inf if self.over else super().clearance(start, end)

    def after_dash(self):
        # If the blow meets the dash, the landing does not have to clear it.
        return replace(self, over=True) if self.protected else self

    @property
    def protected(self):
        return _SHIELD_DASH_START <= self.left <= _SHIELD_DASH_END

    def landing_clearance(self, near, far):
        return math.inf if self.protected else self.clearance(near, far)

    def walk_clearance(self, start, end):
        # The ellipse ceases to matter after the blow, even if the decision
        # is still held. Keep some room for the sampling of both clocks.
        reach = _HERO_SPEED * max(0.0, self.left - 0.04) + 20
        distance = math.dist(start, end)
        if distance > reach:
            part = reach / distance
            end = (start[0] + (end[0] - start[0]) * part, start[1] + (end[1] - start[1]) * part)
        return self.clearance(start, end)


@dataclass(frozen=True)
class _SlamZone(_RangedZone):
    """The line of a slam's wave that lies ahead of its tail (handoff 242)."""
    landed: float = 0.0  # where the line begins once a dash of now is over
    left: float = 0.0  # seconds until the wave is at him
    wave: _Wave = _SLAM_WAVE

    def after_dash(self):
        # The wave runs on while the dash protects him, so he may land behind it.
        return replace(self, near=self.landed)

    def landing_clearance(self, near, far):
        return self.after_dash().clearance(near, far)

    def leaving(self, start, end):
        """Whether a walk that begins on the line gets off it, or well nearer to
        its edge with time to dash after all, before the wave is there."""
        before, after = self.clearance(start, start), self.clearance(end, end)
        far, near = math.dist(self.origin, start), math.dist(self.origin, end)
        left = self.left + self.wave.reaches(near) - self.wave.reaches(far) - math.dist(start, end) / _HERO_SPEED
        return before < 1 and after > before + _SLAM_NEARER and left > (0.0 if after >= 1 else _SLAM_SPARE)


_RING_SPEED, _RING_TAIL = 875.0, 20.0  # as in styx.py
_RING_DASH = 300.0
_RING_SLACK = 35.0  # 0.04 s of its way
_RING_SAFE = 0.06, 0.28  # of a dash, after its decision

@dataclass(frozen=True)
class _StoneRing(_RangedZone):
    """A growing ring, by the dashes that get him through it (handoff 281).

    Wherever he walks it catches him. A dash is played against it: the ring
    must pass while the dash protects him, not before and not after."""
    start: tuple[float, float] = (0.0, 0.0)  # his place at this decision
    front: float = 0.0  # how far it has grown
    reach: float = math.inf  # and will at most
    passing: bool = True  # this dash is to get him past it; else it only must not run into it
    dashed: bool = False

    def after_dash(self):
        return replace(self, dashed=True)

    def landing_clearance(self, near, far):
        return self.after_dash().clearance(near, far)

    def ways(self, headings):
        """How many of these headings of a dash lead through it: safely, and at all."""
        rates = [self._rate(combat_direction(way)) for way in headings]
        return sum(rate == 1.0 for rate in rates), sum(rate > 0 for rate in rates)

    def clearance(self, start, end):
        if not self.dashed:
            return 0.0
        dx, dy = end[0] - self.start[0], end[1] - self.start[1]
        length = math.hypot(dx, dy)
        if not length:
            return 0.0
        way = dx / length, dy / length
        # About 300 units are usual. One that also works with this length is better.
        return self._rate(way) * (1.0 if self._passes(way, 0.0, length) else 0.8)

    def _rate(self, way):
        """1 if a dash that way gets through it even if the ring is a little
        early or late, less if only just."""
        if not self._passes(way, 0.0):
            return 0.0
        return 1.0 if self._passes(way, -_RING_SLACK) and self._passes(way, _RING_SLACK) else 0.6

    def _passes(self, way, off, length=_RING_DASH):
        for k in range(60):
            t = k * 0.01
            if _RING_SAFE[0] <= t <= _RING_SAFE[1]:
                continue
            gone = length * min(1.0, max(0.0, t - 0.05) / 0.2)
            x, y = self.start[0] + way[0] * gone - self.origin[0], self.start[1] + way[1] * gone - self.origin[1]
            front = self.front + off + _RING_SPEED * t
            ahead = math.hypot(x, y / self.y_scale) - front
            # Until the stone bursts there is no ring, however near he is.
            if 0 <= front <= self.reach and (-_RING_TAIL < ahead < self.margin) or (
                    self.passing and t > _RING_SAFE[1] and 0 < ahead < self.reach + self.margin - front):
                return False  # it hits him, or is still to come
        return True


# Heat 0 stadium cues (handoff 140). Spear ranges/speeds and the axe reach
# come from EnemyProjectiles; widths include room for the hero and sampling.
_STADIUM = "C_Boss01"
_SPEAR_CHARGE = "TheseusSpearThrow_Charge"
_SPEAR_CATCH = "TheseusSpearThrow_CatchLoop"
_THESEUS_SPINS = ("TheseusSpearSpin_PreAttack", "TheseusSpinPreview")
_BULL_CRESCENT = "Minotaur_PreCrescentStrike"
_BULL_LEAP = "MinotaurAttackSwings_PreAttackLeap"
_BULL_SWING = "MinotaurAttackSwings_PreAttack"
# He flies up to 580 and strikes round where he lands. A quarter of the leaps came
# down 25 degrees or more off the line of the wind-up's first look, and 6 of the 9
# that hit (of 253, handoff 345): before the take-off no side of him is safe.
_LEAP_REACH = 780.0
# Asterius swings in pairs (handoff 227): 51 pairs of five fights fired at these
# times after the wind-up's start, all within 0.03 s, and 71 of 101 swings hit.
# The later pair of his five-swing combo has a short wind-up. Exactly one leap
# since the last pair told it from a new attack in 51 of 51.
# He turns to the hero in the wind-up only; the second swing keeps the line.
# Each swing covers 350 ahead over 210 degrees and lunges about 205 units, and
# hits up to 0.2 s after it fires (half of them within 0.05 s).
_BULL_ROOMS = (_STADIUM, "C_MiniBoss01")
_BULL_PAIR = (0.81, 1.32)
_BULL_LATE_PAIR = (0.36, 0.76)
_BULL_SHORT = _BULL_LATE_PAIR[0] + 0.1  # a wind-up drawn for longer can only be the long one
_BULL_TAKEOFF = 0.405  # from a leap's wind-up to its launch
# With all of Demeter's Chill on him everything takes 1.13 times as long (handoff 355). One wind-up is
# read to 0.04 only, so he is taken for slowed like that or not at all. The cold lasts 8 s.
_BULL_CHILLED, _BULL_COLD = 1.13, 8.0
_BULL_STRUCK = 300.0  # so near a blow of the sword is taken to reach him
_BULL_EITHER = 0.45  # between the two swings of a pair that may be either
_FAN_PAST = math.radians(130)  # from here on the ordinary approach meets no beam
_FAN_NEAR = 600.0
_UNSEEN_ROOM = 350.0  # open floor ahead while Hades is unseen: a dash and a little
# Poison takes about 8 a second for 8 s (StyxPoison). From this far a pool is
# under 2 s away, so most of a fresh dose is saved.
_POOL_NEAR = 900.0
# With the poison still fresh he goes farther: a dose just taken costs some 60 HP.
_POOL_FAR, _POOL_GAIN = 1500.0, 1.5  # as long as so many seconds of it are saved
_POOL_CLOSE = 700.0  # of a pool: a dose hurts from 0.85 s on, and the pool takes it soon after
_PUDDLE_SIDE = 1.0  # seconds without a step round a puddle, after which either side will do
_PUDDLE_WALK = 90.0  # units to the edge of a puddle, from which on he dashes
# Its prompt shows from 170. From some sides the map lets him no nearer than 147 (D_Mini03).
_POOL_REACH = 120.0, 150.0
# So many units before the next turn of his way he dashes: with a free way, and past brutes that bar it.
_POOL_RUSH, _POOL_LEAP = 400.0, 250.0
_POOL_REPLAN = 1.0
_POOL_PATIENCE = 1.5  # without getting nearer, or at the prompt without a cure
_POOL_AT_MOST = 4.0  # without getting nearer than ever before
_POOL_DASH_REST = 0.3  # after a dash on the way that a bomb or a beam forbade
_POOL_REST = 1.0  # then he leaves that pool alone for so long
_POOL_REFILL = 3.05  # a used pool is full again after 3 s (CooldownDuration, ObstacleData.lua; 6 of 6 recorded)
_POOL_BODY = 90.0
_BULL_GAP = 0.3  # not seen for longer, his rush, throw or walk is not followed on
# Not seen for longer, he may have leapt: 0.41 s of wind-up and 0.26 s in the air,
# never under 0.66 s in 285 recorded leaps (handoff 341). A shorter gap can hide
# the wind-up, but then he is still seen in the air. The bridge tells of that only
# in the stadium: in the mini-boss' room a gap may not hide the wind-up, whose pose
# gives way to the flight's 0.354 s after its start at the earliest (322 leaps, 353).
_BULL_UNSEEN = {_STADIUM: 0.6, "C_MiniBoss01": 0.34}
_BULL_LEAPT = 5.0  # the pair after a leap began 1.6 to 4.3 s after it: later the count is of an old combo
_BULL_COMBO = 6.0  # no combo lasts longer
_BULL_HITS = 0.2
_BULL_REACH = 390.0
_BULL_LUNGE = 205.0
# A dash out of the marks of Theseus' god: protected from and until when, with a
# little to spare, and until when after the order a mark counts against its landing.
_MARK_COVER, _MARK_LANDED = (0.07, 0.27), 0.6
_BULL_CLEAR = 560.0  # from him at the first swing: its lunge and reach
_BULL_BEHIND = 0.0  # the arc covers a little of his back, but he lunges away from it
_BULL_CLOSE = 220.0  # within this a dash through him ends behind him
_BULL_FIGHTS = 0.4  # so near he fights on until this long before the swing
# Of the time left. The dash protects him from 0.05 to 0.29 s after its decision.
# Later than this most of the swing's hits are over, and the next swing is due.
_BULL_DASH = (-0.05, 0.15)
# His charge (handoff 310; 15 of them in live114 to live123, 5 hits). He runs at
# the hero 0.45 to 1.5 s after the wind-up, turning with him, and rams at 40 to
# 125 units. The dash went at the wind-up's first look, long before that.
_BULL_CHARGE = "Minotaur_BullRushCharge"
_RUSH_WINDS = 0.7, 1.0  # seconds of the wind-up; the second with his bar at half or less
_RUSH_SPEED = 1030.0
_RUSH_RAMS = 125.0
_RUSH_WIDTH = 130.0
_RUSH_LASTS = 2.0
_RUSH_DASH = 0.20  # so long before he can ram
_RUSH_PAST = 70.0  # the dash should end at least so far behind him, or he turns and is back too soon
_RUSH_AHEAD = 600.0  # no dash away from him gets out of this
_RUSH_HOLD = 0.45  # from here on no swing: it would still hold the hero
_RUSH_SLACK = 0.1  # a wind-up gone so much too soon was broken off
_RUSH_STOPS = 0.5  # of that speed; he walks at 0.46 of it
_RUSH_ASIDE = 40.0  # the lane lies so far to one side of the hero, or his way out would change with each look
# The pair's throw: Asterius crouches, Theseus walks up to him (150 at most) or
# has just thrown his spear beside him, turns to the hero, stands and is thrown
# 0.23 to 0.40 s later (0.53 to 0.62 s after a spear). One who stood there all
# the time was not thrown. If he turns only after he has come to stand, it takes
# 0.34 to 0.40 s from the turn, else 0.23 to 0.30 s. The crouch lasts up to 4 s, its age tells nothing.
_PAIR_CROUCH = "Minotaur_Crouch"
_PAIR_NEAR = 160.0
_PAIR_FACES = math.radians(15)
_PAIR_DASH = 0.12, 0.60  # after he has come to stand
_PAIR_LATEST = 0.30  # a dash ordered later than this comes too late for most throws
_PAIR_RESTS = 0.30  # after a launch of his own; before that it is no sign of the throw
_PAIR_WALK = 255.0  # units a second
_PAIR_TURN = math.radians(10)
_PAIR_TURNED = 0.08  # later, if he turned only after he had come to stand
_PAIR_STRIKES = 250.0  # from farther off he flies a little before he strikes
_PAIR_SPEED = 3000.0
_PAIR_LETS_GO = 0.25  # after the crouch he may still be thrown
_PAIR_RANGE = 750.0
_PAIR_WIDTH = 120.0  # he strikes 200 to each side, but he aims anew as he flies: the dash has to protect, not to lead out
_DASH_SHIELD = 0.25  # after a dash through a blow no weapon for so long: a press ends its protection (handoff 311)
_SPEAR_RANGE = 1200
_SPEAR_WIDTH = 100
_SPEAR_BEHIND = 350  # farther than he walks before it is back at Theseus
_SPEAR_SPEED = 4000
# While Theseus aims, the game draws a marker on the hero. It ended with the
# launch, 1.34 to 1.80 s after it appeared, in 31 of 31 throws (handoff 228).
# None of 11 spears hit when he moved over 60 units across its line in flight,
# 13 of 27 when he did not.
_SPEAR_AIM = 1.30
# The spear came back 0.26 to 0.63 s after the throw (45 throws, live116 and
# live117), and flies up to 0.2 s. Theseus may stand outside the picture.
_SPEAR_BACK = 0.85
_SPEAR_BROKEN = 0.9  # an aim that ends sooner is broken off (the shortest of the 45 lasted 1.08 s)
# Theseus' spin (handoff 229). The wind-up ends 0.6 s after it starts. He then
# turns to the hero, lunges about 390 units in 0.3 s and strikes twice, each time
# in an ellipse around the place he has reached (game data: 440 by 280). The
# wind-up is no longer drawn by then: in 5 of 5 the hero dashed out in time and
# walked back into the blows.
_SPIN_LAUNCH = 0.6
# A wind-up gone sooner than this without a launch was broken off. Later it has
# run its time: the picture often ends a frame before the launch is known.
_SPIN_BROKEN = 0.45
_SPIN_OVERDUE = 0.06  # so long after its time the launch would have shown
_SPIN_STRIKES = (0.2, 0.4)  # after the launch
_SPIN_SPEED = 1350.0  # of the lunge, which starts 0.01 s after the launch
_SPIN_LUNGE = 390.0  # and ends here, or sooner against a wall or the hero
_SPIN_REACH = 470.0  # across the picture, with room for the hero
_SPIN_FLAT = 0.64  # up and down it is this much shorter
_SPIN_CLEAR = 640.0  # from him at the launch: walking on from there outruns the lunge
_SPIN_CLEAR_FLAT = 0.75
_SPIN_COVER = 0.22  # a dash ordered so long before a strike still protects from it
_SPIN_BETTER = 0.05  # clearance at the second strike worth another walk
_SPIN_DASH = (-0.05, 0.15)  # of the time left to a strike
# Theseus' shield stops everything from the 140 degrees in front of him
# (InvulnerableCoverage in Enemies.sjson). After a throw or a spin he does not
# turn for 1.2 to 2.7 s (handoff 231), long enough to walk round him.
_SHIELD_HALF = math.radians(75)
_SHIELD_PAST = math.radians(100)  # once begun, the walk round him goes on to here
_SHIELD_BACK = math.radians(115)  # and heads for here
_SHIELD_TURN = math.radians(50)  # of it at a time, so that it keeps clear of his body
_SHIELD_ORBIT = 140.0
_SHIELD_NEAR = 350.0  # from farther off, the ordinary approach
_SHIELD_PATIENCE = 3.0  # if he turns with the hero, no longer than this; then the ordinary fight for as long
# Crush Shot flies 200 units and bursts over 200 more. Ordered from nearer than
# this on Theseus' open side, half did damage; from farther off a tenth, and in
# front of the shield a twenty-fifth (handoff 399).
_SHIELD_CRUSH = 400.0
_SPEAR_ROOM = 650.0  # room for a walk to clear the spear after the release (handoff 337)
_SPEAR_WALK = 480.0  # from nearer than this no walk clears it: straight away from him first
_SPEAR_NEAR = 600.0  # from farther off, the ordinary approach
# A dash out of a god's mark comes no nearer to either than this: there Asterius
# swings, and Theseus' shield is in the way.
_PAIR_BODIES = {"Minotaur": theseus_spin.BULL, "Theseus": _SHIELD_ORBIT}


@dataclass
class _StadiumSpear:
    owner: int
    cue: str = ""
    seen: float = -math.inf
    flight: _RangedZone | None = None
    flight_until: float = -math.inf
    outbound_at: float | None = None
    tip: tuple[float, float] | None = None
    tip_seen: float = -math.inf


@dataclass
class _BullPair:
    """Two swings of Asterius, from the wind-up's start."""
    began: float
    strikes: tuple[float, float]  # after `began`
    origin: tuple[float, float]
    posed: float = 0.0  # how old the wind-up was when last drawn
    late: bool = False  # it ran already when he came into view: since when is not known
    unsure: bool = False  # a leap may have gone unseen: which of the two pairs it is shows only later
    axis: float | None = None  # the line he keeps from the first swing on
    facing: float | None = None  # the same line, as he is drawn just before that swing
    seen: float = 0.0  # when he was at `origin`
    left: float = math.inf  # until the next swing, at this decision
    slow: float = 1.0  # how many times as long as usual he takes, as far as seen

    @property
    def times(self):
        """When the two swings come."""
        return tuple(self.began + at * self.slow for at in self.strikes)


@dataclass(frozen=True)
class _BullSweep(_RangedZone):
    """The places where what is left of Asterius' pair meets a hero who stays there
    (handoff 353). While a dash still carries him, `drift` is the rest of its way."""
    swings: bull_sweep.Swings | None = None
    drift: tuple[float, float] = (0.0, 0.0)
    cover: tuple[float, float] | None = None

    def clearance(self, start, end):
        place = end[0] + self.drift[0], end[1] + self.drift[1]
        return self.swings.miss(lambda at: place, self.cover) / bull_sweep.ENOUGH


@dataclass
class _Rush:
    """Asterius' charge, from the wind-up's first look until he stops."""
    starts: float  # when he sets off: reckoned from the wind-up, then from the launch
    seen: float
    place: tuple[float, float]
    sure: bool = True  # False: the wind-up ran already when he came into view
    launched: bool = False
    aside: "_Aside" = field(default_factory=lambda: _Aside())


@dataclass
class _Aside:
    """To which side the hero leaves a lane that is aimed at him anew at each look."""
    side: int = 0

    def axis(self, gap, axis, move):
        """The lane's axis, turned a little towards the side he is not on his way to with `move`."""
        if not self.side and move:
            dx, dy = combat_direction(move - 1)
            across = dx * math.sin(axis) + dy * math.cos(axis)
            self.side = (across > 0.3) - (across < -0.3)
        return axis + self.side * math.atan2(_RUSH_ASIDE, gap)


@dataclass
class _Throw:
    """The pair's throw, one crouch of Asterius."""
    seen: float  # when he was last seen crouched
    age: float
    speared: float = -math.inf  # when Theseus was last seen aiming his spear
    told: bool = False  # Theseus has done something that comes before the throw
    walked: bool = False  # he was still walking at the look before
    stands: float | None = None  # since when he has stood by, turned to the hero
    spent: bool = False  # the dash for it has been made
    aside: _Aside = field(default_factory=_Aside)


@dataclass
class _Spin:
    """Theseus' spin, from the wind-up's start."""
    began: float
    origin: tuple[float, float]
    late: bool = False  # it ran already when he came into view: `began` is only the latest start
    drawn: bool = True  # the last decision saw the wind-up
    ran: bool = False  # the wind-up has run its time in his sight, the launch has not shown yet
    told: bool = False  # `began` is reckoned back from a launch that was seen
    axis: float | None = None  # the line of his lunge, once he has launched
    seen: tuple[float, tuple[float, float]] | None = None  # when and where he was last seen in the lunge
    stopped: bool = False

    @staticmethod
    def gone(clock) -> float:
        """How far a free lunge has come so long after the launch."""
        return min(_SPIN_LUNGE, max(0.0, _SPIN_SPEED * (clock - 0.01)))


@dataclass(frozen=True)
class _SpinStrike(_RangedZone):
    """One strike of the spin, `left` seconds on."""
    left: float = 0.0


@dataclass(frozen=True)
class _SpinWindup(_RangedZone):
    """The spin before its launch, which comes in `left` seconds."""
    left: float = 0.0


def _stadium_goals(room, targets):
    if room == _STADIUM:
        bull = [row for row in targets if row[3].get("name") == "Minotaur"]
        if bull:
            return bull
    return targets


def _stadium_lane(origin, axis, reach, width):
    return _RangedZone(origin, width, ((math.sin(axis), math.cos(axis)),), forward_reach=reach)


@dataclass(frozen=True)
class _FlyingBolt(_RangedZone):
    """The stretch of lane a released bolt covers over the next decisions."""

    def exit_clearance(self, start, end):
        """Endpoint clearance, but none for a step back through the bolt.

        A long step (slow decisions) can start ahead of the bolt and end in
        the free space behind it, meeting it on the way (Grok, 118 review).
        """
        nx, ny = self.normals[0]
        ax, ay = start[0] - self.origin[0], start[1] - self.origin[1]
        bx, by = end[0] - self.origin[0], end[1] - self.origin[1]
        tail = self.near - self.margin
        along_start, along_end = ax * ny - ay * nx, bx * ny - by * nx
        if along_end < tail <= along_start:
            part = (along_start - tail) / (along_start - along_end)
            side = ax * nx + ay * ny
            if abs(side + part * (bx * nx + by * ny - side)) < self.margin:
                return 0.0
        return self.clearance(end, end)

    def arrives(self, along):
        """Seconds until it reaches a hero so far ahead of its middle."""
        return (along - self.margin) / (self.forward_reach / _SHOT_LOOKAHEAD)


@dataclass(frozen=True)
class _SawBlade(_FlyingBolt):
    """Longer than wide, or wider than long: its lane does not begin and end `margin` from its middle."""

    def arrives(self, along):
        return (along - (self.margin - self.near)) / _SAW_SPEED

    def landing_clearance(self, near, far):
        # By the end of a dash its tail has flown on (Codex, late review of 290).
        return replace(self, near=self.near + _SAW_SPEED * _SAW_LANDING).clearance(near, far)


@dataclass(frozen=True)
class _BallistaBolt(_FlyingBolt):
    """Its body is so long that the rounded direction matters behind the tip as well."""

    def clearance(self, start, end):
        nx, ny = self.normals[0]
        behind = max((self.origin[0] - x) * ny - (self.origin[1] - y) * nx for x, y in (start, end))
        tail = min(max(0.0, behind), _BALLISTA_PASSED)
        return super().clearance(start, end) - tail * self.spread / self.margin


@dataclass(frozen=True)
class _RoarZone(_RangedZone):
    """A fan of waves moving out: clear beside it, and inside `near`, where it has passed.

    A dash along the axis stays in it. One across it, or in through the front, does not."""

    axis: float = 0.0
    half: float = 0.0  # on the floor; `_edges` has it as drawn
    behind: float = _HYDRA_ROAR_TAIL  # clear this far behind the head; the waves start on it

    def __post_init__(self):
        floor = math.atan2(math.sin(self.axis) / _HYDRA_ROAR_Y_SCALE, math.cos(self.axis))
        edges = [math.atan2(_HYDRA_ROAR_Y_SCALE * math.sin(floor + turn), math.cos(floor + turn))
                 for turn in (-self.half, self.half)]
        object.__setattr__(self, "_edges", edges)
        object.__setattr__(self, "_spreads", [math.remainder(edge - self.axis, math.tau) for edge in edges])

    def _point_clearance(self, point):
        dx, dy = point[0] - self.origin[0], self.origin[1] - point[1]
        distance = math.hypot(dx, dy)
        if distance <= self.near:
            return 1.0 + (self.near - distance) / self.margin
        if distance > self.forward_reach + self.margin:
            return distance / (self.forward_reach + self.margin)
        bearing = math.atan2(dy, dx)
        off = min(abs(math.remainder(bearing - edge, math.tau)) for edge in self._edges)
        if self._spreads[0] < math.remainder(bearing - self.axis, math.tau) < self._spreads[1]:
            off = -off
        if off > math.pi / 2:  # behind even the outermost wave
            return distance / self.behind
        lateral = distance * math.sin(off)
        if self.half > _HYDRA_ROAR2_HALF:
            lateral = max(0.0, lateral)  # too wide to walk out of: no side is better than another
        return lateral / self.margin

    def clearance(self, start, end):
        steps = max(1, math.ceil(math.dist(start, end) / 30.0))
        return min(self._point_clearance((start[0] + (end[0] - start[0]) * i / steps,
                                          start[1] + (end[1] - start[1]) * i / steps))
                   for i in range(steps + 1))


def _saw_reach(normal) -> float:
    """From the middle of a saw blade to his own middle along a unit vector, when they just touch."""
    return (max(x * abs(normal[0]) + y * abs(normal[1]) for x, y in _SAW_CORNERS)
            + 4.0 + _SHOT_ROUNDING + _hero_half_width(normal))


def _shot_zone(shot, seconds) -> _FlyingBolt | None:
    """The lane a row of `obs.shots` covers over the next `seconds`."""
    if not isinstance(shot, dict) or shot.get("kind") not in (_SHOT_KIND, _BALLISTA_ROW, _SAW_ROW):
        return None
    values = [shot.get(key) for key in ("x", "y", "direction")]
    if not all(isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
               for value in values):
        return None
    x, y, direction = values
    angle = math.radians(direction)
    normal = math.sin(angle), math.cos(angle)
    if shot["kind"] == _SAW_ROW:
        margin, length = _saw_reach(normal), _saw_reach((normal[1], normal[0]))
        return _SawBlade((x, y), margin, (normal,), spread=_SHOT_TURN,
                         forward_reach=_SAW_SPEED * seconds + length - margin, near=margin - length)
    kind, half, speed, passed = _FlyingBolt, _SHOT_MARGIN, _SHOT_SPEED, _SHOT_PASSED
    if shot["kind"] == _BALLISTA_ROW:
        kind, half, speed, passed = _BallistaBolt, _BALLISTA_MARGIN, _BALLISTA_SPEED, _BALLISTA_PASSED
    margin = half + _hero_half_width(normal)
    return kind((x, y), margin, (normal,), spread=_SHOT_TURN,
                       forward_reach=speed * seconds, near=margin - passed)


def _exit_clearance(zone, start, end):
    """Clearance of a step that starts inside `zone`: its nominal endpoint."""
    if isinstance(zone, _FlyingBolt):
        return zone.exit_clearance(start, end)
    return zone.clearance(end, end)


def _dash_need(zone, gap):
    """Clearance that a dash's landing needs to leave a `zone` in which the hero stands."""
    if isinstance(zone, _RoarZone) and zone.half > _HYDRA_ROAR2_HALF:
        return max(gap + 0.1, _HYDRA_ROAR_ENOUGH)
    return 1 if zone.normals else gap


@dataclass(frozen=True)
class _WaveLane(_RangedZone):
    """The part of a released wave's corridor that its tail has yet to leave."""

    age: float = 0.0
    launch: float = 0.0
    owner: int = 0

    def side_distance(self, point):
        nx, ny = self.normals[0]
        return (point[0] - self.origin[0]) * nx + (point[1] - self.origin[1]) * ny

    def exit_distance(self, start, direction):
        nx, ny = self.normals[0]
        speed = nx * direction[0] + ny * direction[1]
        if abs(speed) < 1e-6:
            return math.inf
        return (math.copysign(self.margin + 5.0, speed) - self.side_distance(start)) / speed

    def time_to_front(self, point):
        nx, ny = self.normals[0]
        dx, dy = point[0] - self.origin[0], point[1] - self.origin[1]
        along = dx * ny - dy * nx
        distance = max(0.0, along - _WAVE_BARREL - _WAVE_HALF_LENGTH)
        travel = (math.sqrt(_WAVE_SPEED ** 2 + 2 * _WAVE_ACCELERATION * distance) - _WAVE_SPEED)
        return _WAVE_DELAY + travel / _WAVE_ACCELERATION - self.age


@dataclass(frozen=True)
class _DrawnWaveLane(_WaveLane):
    """The same corridor from the wave's own drawn position. `age` is not used."""

    speed: float = 0.0
    measured: bool = False  # the speed is known well enough to dash through
    error: float = 0.0      # and how far it can be off

    def along(self, point):
        nx, ny = self.normals[0]
        return (point[0] - self.origin[0]) * ny - (point[1] - self.origin[1]) * nx

    def time_to_front(self, point, reserve=_SHOT_ROUNDING + _WAVE_BODY):
        distance = max(0.0, self.along(point) - _WAVE_HALF_LENGTH - reserve)
        return (math.sqrt(self.speed ** 2 + 2 * _WAVE_ACCELERATION * distance) - self.speed) / _WAVE_ACCELERATION

    def latest_front(self, point):
        """The same without the reserve for his body and the rounding: a last
        resort that comes a little late can still succeed. Zero once the front
        is on him, when a walk is no way out."""
        return self.time_to_front(point, reserve=0.0)

    def dash_passes(self, point, direction, dash_distance):
        """Whether a dash from `point` meets the wave and is through it while
        the hero can't be hurt."""
        nx, ny = self.normals[0]
        towards = -(direction[0] * ny - direction[1] * nx)
        along = self.along(point)
        if not self.measured or along <= 0 or towards < 0.7:
            return False
        closed = ((self.speed - self.error) * (_WAVE_DASH_LATENCY + _WAVE_DASH_COVER)
                  + towards * dash_distance * min(1.0, _WAVE_DASH_COVER / _WAVE_DASH_SECONDS))
        return along + _WAVE_HALF_LENGTH + _WAVE_BODY + _WAVE_ROW_ERROR <= closed


@dataclass
class _WaveTrack:
    """One drawn wave from row to row."""
    owner: int
    launch: float
    time: float
    age: float
    point: tuple[float, float]
    direction: float
    speed: float
    measured: bool
    error: float
    posed: float | None = None  # its speed at the first row, if its release was seen
    first_age: float = 0.0
    flown: float = 0.0


_UNION_TIE_WEIGHT = 0.2
_UNION_TIE_REACH = 1100.0
_UNION_FLOOR_GAIN = 1e-6  # least gain in distance that counts, far above rounding at these sizes


class _UnionZone:
    """A union of discs and rectangles, scored by the walk out of it.

    Inside, clearance is 1 minus the distance to the nearest point outside
    every shape, over `margin`; outside, 1 plus the distance to the union.
    With one disc of radius `margin` this is the disc's own clearance, so
    adding shapes to that disc only steers the heading towards the nearest
    way out of all of them (Tisiphone's whip, handoff 093).
    """

    def __init__(self, margin, discs=(), rects=(), floor=None):
        # discs: (centre, radius); rects: (origin, forward unit, back, front, half-width)
        # floor: (centre, radius, start): a point nearer the centre than
        # radius is worse than any other, so no step ends there (the ring
        # core). With a start (the hero, inside the core), any other point
        # must also be strictly farther than radius: a step may not keep his
        # distance by rounding.
        self.margin = margin
        self.floor = floor
        self.discs = tuple(discs)
        self.rects = tuple((origin, forward, (-forward[1], forward[0]), back, front, half)
                           for origin, forward, back, front, half in rects)
        # Union corners do not depend on the point: rectangle corners and the
        # crossings of shape boundaries, kept if no shape covers them.
        corners = []
        edges = [edge for rect in self.rects for edge in self._edges(rect)]
        for origin, forward, normal, back, front, half in self.rects:
            for along in (back, front):
                for side in (-half, half):
                    corners.append(self._point(origin, forward, normal, along, side))
        for a, b in edges:
            for centre, radius in self.discs:
                corners.extend(_circle_segment_crossings(centre, radius, a, b))
        for i, (a, b) in enumerate(edges):
            for c, d in edges[i + 1:]:
                crossing = _segment_crossing(a, b, c, d)
                if crossing is not None:
                    corners.append(crossing)
        for i, (c1, r1) in enumerate(self.discs):
            for c2, r2 in self.discs[i + 1:]:
                corners.extend(_circle_crossings(c1, r1, c2, r2))
        self._corners = tuple(point for point in corners if not self._covered(point))

    @staticmethod
    def _point(origin, forward, normal, along, side):
        return (origin[0] + forward[0] * along + normal[0] * side,
                origin[1] + forward[1] * along + normal[1] * side)

    def _edges(self, rect):
        origin, forward, normal, back, front, half = rect
        a, b, c, d = (self._point(origin, forward, normal, along, side)
                      for along, side in ((back, -half), (front, -half), (front, half), (back, half)))
        return (a, b), (b, c), (c, d), (d, a)

    @staticmethod
    def _local(rect, point):
        origin, forward, normal = rect[:3]
        dx, dy = point[0] - origin[0], point[1] - origin[1]
        return dx * forward[0] + dy * forward[1], dx * normal[0] + dy * normal[1]

    def _covered(self, point, tolerance=1e-6):
        """Strictly inside some shape."""
        for centre, radius in self.discs:
            if math.dist(point, centre) < radius - tolerance:
                return True
        for rect in self.rects:
            along, side = self._local(rect, point)
            back, front, half = rect[3:]
            if back + tolerance < along < front - tolerance and abs(side) < half - tolerance:
                return True
        return False

    def _outside(self, point):
        """Distance to the union from a point not covered by it."""
        best = math.inf
        for centre, radius in self.discs:
            best = min(best, math.dist(point, centre) - radius)
        for rect in self.rects:
            along, side = self._local(rect, point)
            back, front, half = rect[3:]
            best = min(best, math.hypot(max(back - along, 0.0, along - front), max(abs(side) - half, 0.0)))
        return max(0.0, best)

    def _depth(self, point):
        """Distance from a covered point to the nearest point outside the union."""
        candidates = list(self._corners)
        for centre, radius in self.discs:
            dx, dy = point[0] - centre[0], point[1] - centre[1]
            length = math.hypot(dx, dy)
            if length > 1e-9:
                candidates.append((centre[0] + dx / length * radius, centre[1] + dy / length * radius))
            else:
                candidates.extend((centre[0] + math.cos(k * math.pi / 8) * radius,
                                   centre[1] + math.sin(k * math.pi / 8) * radius) for k in range(16))
        for rect in self.rects:
            for a, b in self._edges(rect):
                vx, vy = b[0] - a[0], b[1] - a[1]
                t = ((point[0] - a[0]) * vx + (point[1] - a[1]) * vy) / (vx * vx + vy * vy)
                if 0.0 < t < 1.0:
                    candidates.append((a[0] + vx * t, a[1] + vy * t))
        return min((math.dist(point, q) for q in candidates if not self._covered(q)), default=0.0)

    def _point_clearance(self, point):
        if self.floor is not None:
            centre, radius, start = self.floor
            gap = math.dist(point, centre) - radius
            # From outside, a point on the core's rim (to rounding) is not in
            # it; from inside, the gain must be real.
            if gap < -_UNION_FLOOR_GAIN if start is None else (gap <= _UNION_FLOOR_GAIN and point != start):
                return -1.0
        if self._covered(point):
            # With a rectangle in the union, of two points equally deep the
            # one farther from the first disc's centre (her) ranks higher:
            # the eight walk headings often tie, and the tie-break that
            # follows leans towards the target. A disc alone is unchanged.
            depth = self._depth(point)
            if self.discs and self.rects:
                far = min(math.dist(point, self.discs[0][0]), _UNION_TIE_REACH) / _UNION_TIE_REACH
                depth *= 1.0 - _UNION_TIE_WEIGHT * far
            return 1.0 - depth / self.margin
        return 1.0 + self._outside(point) / self.margin

    def clearance(self, start, end):
        """Minimum clearance along a step, sampled every _SIDE_BEAM_SAMPLE units."""
        samples = max(1, math.ceil(math.dist(start, end) / _SIDE_BEAM_SAMPLE))
        return min(self._point_clearance((start[0] + (end[0] - start[0]) * k / samples,
                                          start[1] + (end[1] - start[1]) * k / samples))
                   for k in range(samples + 1))


def _segment_crossing(a, b, c, d):
    rx, ry = b[0] - a[0], b[1] - a[1]
    sx, sy = d[0] - c[0], d[1] - c[1]
    cross = rx * sy - ry * sx
    if abs(cross) < 1e-12:
        return None
    qx, qy = c[0] - a[0], c[1] - a[1]
    t, u = (qx * sy - qy * sx) / cross, (qx * ry - qy * rx) / cross
    if 0.0 <= t <= 1.0 and 0.0 <= u <= 1.0:
        return a[0] + rx * t, a[1] + ry * t
    return None


def _circle_segment_crossings(centre, radius, a, b):
    vx, vy = b[0] - a[0], b[1] - a[1]
    fx, fy = a[0] - centre[0], a[1] - centre[1]
    qa, qb, qc = vx * vx + vy * vy, 2 * (fx * vx + fy * vy), fx * fx + fy * fy - radius * radius
    disc = qb * qb - 4 * qa * qc
    if qa < 1e-12 or disc < 0:
        return []
    root = math.sqrt(disc)
    return [(a[0] + vx * t, a[1] + vy * t) for t in ((-qb - root) / (2 * qa), (-qb + root) / (2 * qa))
            if 0.0 <= t <= 1.0]


def _circle_crossings(c1, r1, c2, r2):
    d = math.dist(c1, c2)
    if d < 1e-9 or d > r1 + r2 or d < abs(r1 - r2):
        return []
    a = (r1 * r1 - r2 * r2 + d * d) / (2 * d)
    h = math.sqrt(max(0.0, r1 * r1 - a * a))
    ux, uy = (c2[0] - c1[0]) / d, (c2[1] - c1[1]) / d
    mx, my = c1[0] + ux * a, c1[1] + uy * a
    return [(mx - uy * h, my + ux * h), (mx + uy * h, my - ux * h)]


@dataclass
class _TimedRangedZone:
    zone: _RangedZone
    elapsed: float
    age: float


@dataclass(frozen=True)
class _WaveSample:
    time: float
    origin: tuple[float, float]
    axis: float
    fired_age: float | None


@dataclass
class _SplitterVolley:
    zone: _RangedZone
    axis: float
    elapsed: float


@dataclass
class _SideBeamWalls:
    """The beams of Tisiphone's lunge (HarpyLungeSurgeBeam) still to pass,
    rebuilt from her visible lunge pose and sightings (handoff 086).

    Tick i fires at release + i * tick from somewhere between low[i] and
    i * spacing along her line, so its beams sweep that band (padded by the
    margin) outwards at 800 a second. A point is threatened only by the
    bands it lies in whose beams have not yet passed its distance from her
    line. Inside, the clearance ranks the better of the two ways out (back
    past her start, or on past the last band) by the time to spare when
    walking there before the beams on the way arrive; outside, it grows with
    the distance to the nearest band still to pass.
    """
    origin: tuple[float, float]
    forward: tuple[float, float]
    side: tuple[float, float]
    release: float
    now: float
    low: tuple[float, ...]
    margin: float = _TISIPHONE_BEAM_MARGIN

    def _bands(self, lateral):
        """(back edge, front edge, first contact time from now) of each tick
        whose beams have still to pass this distance from her line."""
        pad = _TISIPHONE_RING_CLOCK_PAD
        bands = []
        for tick in range(_TISIPHONE_BEAM_TICKS):
            fired = self.release + tick * _TISIPHONE_BEAM_TICK
            front = _TISIPHONE_BEAM_SPEED * (self.now - fired - pad)
            if front > lateral + self.margin or lateral - self.margin > _TISIPHONE_BEAM_RANGE:
                continue
            far = tick * _TISIPHONE_BEAM_SPACING
            first = fired - pad + (lateral - self.margin) / _TISIPHONE_BEAM_SPEED - self.now
            bands.append((min(far, self.low[tick]) - self.margin, far + self.margin, first))
        return bands

    def reaches(self, position, reach):
        """Whether a band still to pass lies within reach of the position: at
        the farthest distance from her line in reach for the passing, the
        nearest for the range, and overlapping along her line."""
        dx, dy = position[0] - self.origin[0], position[1] - self.origin[1]
        along = dx * self.forward[0] + dy * self.forward[1]
        lateral = abs(dx * self.side[0] + dy * self.side[1])
        if max(0.0, lateral - reach) - self.margin > _TISIPHONE_BEAM_RANGE:
            return False
        # Probe the passing at the farthest distance in reach, but no further
        # than the beams' range: past it _bands drops every tick, and a
        # step that also reaches inside the range would lose a live beam.
        farthest = min(lateral + reach, _TISIPHONE_BEAM_RANGE + self.margin)
        return any(back < along + reach and front > along - reach
                   for back, front, _ in self._bands(farthest))

    @staticmethod
    def _exit_slack(along, bands, sign):
        """Seconds to spare walking straight back (sign -1) or on (+1) past
        every band in the way before its beams arrive."""
        slack = math.inf
        for back, front, first in bands:
            far = along - back if sign < 0 else front - along
            if far > 0:  # this band is in the way
                slack = min(slack, first - far / _HERO_SPEED)
        return slack

    def _point(self, point):
        dx, dy = point[0] - self.origin[0], point[1] - self.origin[1]
        along = dx * self.forward[0] + dy * self.forward[1]
        bands = self._bands(abs(dx * self.side[0] + dy * self.side[1]))
        if not bands:
            return math.inf
        if not any(back < along < front for back, front, _ in bands):
            gap = min(back - along if along <= back else along - front for back, front, _ in bands)
            return 1.0 + gap / self.margin
        slack = max(self._exit_slack(along, bands, -1), self._exit_slack(along, bands, 1))
        return 0.5 + 0.5 * slack / (abs(slack) + _TISIPHONE_BEAM_SLACK)

    def clearance(self, start, end):
        """As _RangedZone.clearance: below 1 inside, sampled along a step."""
        if start == end:
            return self._point(end)
        # Sample at most _SIDE_BEAM_SAMPLE apart, well under a band's width
        # (twice the margin), so that a long stride cannot step over a band
        # between samples (Codex review of 0c051d6).
        steps = max(4, math.ceil(math.dist(start, end) / _SIDE_BEAM_SAMPLE))
        return min(self._point((start[0] + (end[0] - start[0]) * k / steps,
                                start[1] + (end[1] - start[1]) * k / steps)) for k in range(steps + 1))


def _lightning_exit_seconds(zone: _RangedZone, position, move) -> float:
    """Seconds to walk out of a lightning ellipse along heading `move` (1 to
    8); infinite when holding still."""
    if not move:
        return math.inf
    dx, dy = combat_direction(move - 1)
    a, b = zone.margin, zone.margin * zone.y_scale
    px, py = position[0] - zone.origin[0], position[1] - zone.origin[1]
    # Positive root of ((px + t dx) / a)^2 + ((py + t dy) / b)^2 = 1.
    qa = (dx / a) ** 2 + (dy / b) ** 2
    qb = 2 * (px * dx / a ** 2 + py * dy / b ** 2)
    qc = (px / a) ** 2 + (py / b) ** 2 - 1
    if qc >= 0:
        return 0.0
    return (-qb + math.sqrt(qb * qb - 4 * qa * qc)) / (2 * qa) / _HERO_SPEED


def _lightning_walk_seconds(zone: _RangedZone, position) -> float:
    """Seconds to walk out of a lightning ellipse along the nearer of its
    axes from the hero's position (the short axis from its centre)."""
    across = zone.margin
    down = across * zone.y_scale
    dx, dy = position[0] - zone.origin[0], position[1] - zone.origin[1]
    vertical = down * math.sqrt(max(0.0, 1 - (dx / across) ** 2)) - abs(dy)
    horizontal = across * math.sqrt(max(0.0, 1 - (dy / down) ** 2)) - abs(dx)
    return max(0.0, min(vertical, horizontal)) / _HERO_SPEED


def _meg_lunge_zone(origin, axis, along=_MEG_LUNGE_ALONG):
    """Meg's offset lunge box as a symmetric lane around a shifted line."""
    forward = math.cos(axis), -math.sin(axis)
    normal = math.sin(axis), math.cos(axis)
    (back, front), (left, right) = along, _MEG_LUNGE_ACROSS
    margin = (right - left) / 2
    centre = (left + right) / 2
    start = back + margin  # _RangedZone pads the along range by the margin
    shifted = (origin[0] + forward[0] * start + normal[0] * centre,
               origin[1] + forward[1] * start + normal[1] * centre)
    return _RangedZone(shifted, margin, (normal,), forward_reach=front - margin - start)


@dataclass
class _LoutLane:
    zone: _RangedZone
    began: float  # the pose, as far as he saw
    fires: float
    late: bool    # the pose was running already when the Lout came into view
    place: tuple[float, float] | None  # last seen there; None once it is out of view
    angle: float = 0.0  # degrees
    origin: tuple[float, float] = (0.0, 0.0)  # where the zone was laid
    released: bool = False  # he saw a slam's pose end: its wave is under way


@dataclass
class _Blade:
    """A sword Shade's pair of swings (handoff 232): the second comes _BLADE_NEXT after the first, without a new aim."""
    began: float  # its wind-up
    place: tuple[float, float]
    angle: float | None
    late: bool = False  # it ran already when it came into view: `began` is only the latest start
    first: float | None = None  # the first swing, once he saw it go


@dataclass
class _RakerChain:
    began: float  # its first pose, as far as he saw
    sign: float   # the last drawn pose or strike
    origin: tuple[float, float]
    late: bool = False  # it ran already when the Bone-Raker came into view: since when he can't tell
    away: bool = False  # out of view, as far as he knows still running


@dataclass(frozen=True)
class _RakerZone(_RangedZone):
    """The reach of a chain. Between its strikes it does no harm: no reason to step into magma."""


@dataclass
class _MegVolley:
    """Meg's beam fans reconstructed from her pose timing and facing."""
    origin: tuple[float, float]
    first: float
    fired: int = 0
    shots: list = field(default_factory=list)

    def tick(self, index):
        return self.first + index * _MEG_BEAM_INTERVAL

    def lanes(self, now, step):
        """Where each fired projectile can be over the next decision: a
        wedge between the facings that bound the shot, widened by the
        spread, between the near and far ends of its travel."""
        zones = []
        for fired, low, high in self.shots:
            age = now - fired
            near = _MEG_BEAM_BARREL + _MEG_BEAM_SPEED * age
            far = _MEG_BEAM_BARREL + _MEG_BEAM_SPEED * (age * _MEG_BEAM_CLOCK_SLACK + step)
            if near > _BEAM_REACH:
                continue
            centre, half = (low + high) / 2, (high - low) / 2
            spread = math.tan(half) + _MEG_BEAM_SPREAD
            for spoke in range(-2, 3):
                ray = centre + math.radians(35 * spoke)
                zones.append(_RangedZone(self.origin, _MEG_BEAM_MARGIN, ((math.sin(ray), math.cos(ray)),),
                                         spread=spread, forward_reach=far, near=near))
        return zones



def gap_step_clear(grid, start, end):
    """A mapped step keeps the hero's width out of every pit, or leaves the
    pit he already overlaps (reviews of f49c3a7 and 9c88ed2: the all-blocked
    fallback walked into a gap; a centreline test missed hero-width overlap
    and rejected every way out for a hero whose centre was inside a gap)."""
    # Every ~5 units, so a thin pit cannot slip between samples (review of 43a8bbe).
    length = math.dist(start, end)
    count = max(11, int(length / 5) + 2)
    xs = np.linspace(start[0], end[0], count)
    ys = np.linspace(start[1], end[1], count)
    if length:
        # One unit along first: the direction of the step out of a pit the
        # hero already overlaps is decided right at the start.
        ux, uy = (end[0] - start[0]) / length, (end[1] - start[1]) / length
        xs = np.insert(xs, 1, start[0] + ux)
        ys = np.insert(ys, 1, start[1] + uy)
    reach = math.dist(start, end) + planner.HERO_RADIUS
    for item in grid.geometry.get("gap_polygons") or ():
        vertices = item["vertices"]
        vx, vy = zip(*vertices)
        if (min(vx) - reach > start[0] or max(vx) + reach < start[0]
                or min(vy) - reach > start[1] or max(vy) + reach < start[1]):
            continue
        distance = planner.signed_polygon_distance(xs, ys, vertices)
        if distance[0] < planner.HERO_RADIUS:
            # Already overlapping: only a step that moves steadily out is
            # allowed, not one that crosses the pit (review of 2be8ac7).
            if distance[-1] <= distance[0] or bool(np.any(np.diff(distance) < -1e-6)):
                return False
            continue
        if float(distance.min()) < planner.HERO_RADIUS:
            return False
    return True

class HeuristicPolicy:
    def __init__(self, config: HeuristicConfig | None = None, *, infer_stalls: bool = True) -> None:
        self.config = config or HeuristicConfig()
        self.nova_weave = self.config.nova_weave  # a trial switches it from room to room (handoff 218)
        # Seconds per bridge frame depend on the machine, the game speed and
        # the bridge interval, not the room, so the calibration outlives
        # reset() (called for every room).
        self._frame_spans: deque[tuple[float, int]] = deque(maxlen=_CALIBRATION_HISTORY)
        self._pose_spans: dict = {}  # pose -> (name, first age, frame count at it, last age, frames)
        self._frame_count = 0
        self.frame_seconds = _FRAME_SECONDS
        # Wall inference compares this policy's last movement with the hero's
        # motion; turn it off when replay motion does not follow our choices.
        self.infer_stalls = infer_stalls
        self.bank_pulse_guard = self._full_bank_guard = None
        self._takeoff_narrowed = False
        self.reset()

    def configure_bank_pulses(self, guard: float | None) -> None:
        self.bank_pulse_guard = self._full_bank_guard = guard

    @property
    def short_bank_pulse(self) -> bool:
        return self.approach_pulse and self._following_approach and self._combat_approach.short_bank_pulse

    @property
    def rooted_by_cast(self) -> bool:
        """Whether his own cast still holds him, with any weapon: that he gets nowhere then is no sign of an obstacle (handoff 318)."""
        return self._cast_holds() and self._game_now - self._root_since < _CAST_ROOTS_LONGEST

    def _cast_holds(self) -> bool:
        """Within the root of the last cast, which a dash cuts short.

        Traits that shorten it (RapidCastTrait, PoseidonAresProjectileTrait) are not known here."""
        return (0 <= self._game_now - self._cast_at < _CAST_ROOT_SECONDS
                and not (self._dash_at is not None and self._dash_at >= self._cast_at))

    def reset(self) -> None:
        self._reset(CombatApproach())

    def retry_room(self) -> None:
        room = self._magma_room
        magma = {point: expiry - self._game_now for point, expiry in self._magma_pools.items()}
        last_seen = self._last_seen
        self._reset((self._kept_approach or self._combat_approach).fresh_attempt())
        self._last_seen = last_seen  # the same room: he still knows where they were
        self._magma_room, self._magma_pools = room, magma

    def _reset(self, approach: CombatApproach) -> None:
        self._combat_approach = approach
        self._assassin_tells = assassin.AssassinTells()
        self._call = self._call_room = None
        self._call_protected = self._call_frozen = self._call_danger = self._call_now = False
        self._call_zones = []  # what is on him, for whether a walk gets clear
        self._boss_bars, self._call_gained, self._call_gauge = {}, 0.0, None
        self._kept_approach = None  # the enemies' own, while he searches with another
        self._search_goal = None
        self._last_seen = LastSeen()  # where he last saw each enemy (handoff 234)
        self.known_enemies = None  # the rows decided on, for the navigator
        self.cast_aim: tuple[int, float] | None = None
        self._opening_bearing = None
        self.bank_pulse_guard = self._full_bank_guard
        self._takeoff_narrowed = False
        self._spawner_pursuit = None
        self._spawner_deferred = {}
        self._catcher = None  # the id of the Soul Catcher he goes for
        self._spawner_progress_at = self._spawner_nearer_at = 0
        self._spawner_route_gain = 0.0
        self._spawner_progress_poses = []
        self._spawner_best_distance = math.inf
        self._spawner_defend_at = 0
        self._island_progress_visit = None
        self._island_recovery_visit = None
        self._island_idle_decisions = 0
        self._island_idle_target, self._island_idle_from = None, 0
        self._island_stuck_decisions = 0  # like idle, but a new route alone does not clear it
        self._lava_bank_stalled = False
        self._lava_bank_kept = None  # his bank, the bank he is crossing to and the place there
        self._lava_apart_at, self._lava_apart_bank = math.inf, None
        self._lava_wade_from = -math.inf
        self._lava_bank_taps = deque(maxlen=3)
        self._lava_bank_target = None
        self._lava_bank_plan = lava_ways.BankPlan()
        self._lava_bank_tap = 0
        self._lava_bank_saved_guard = None
        self._island_route_gain = 0.0
        self._island_hp = {}
        self._island_toughness = {}
        self._lava_target_context = None
        self._lava_unreachable = {}
        self._crush_no_search = {}  # (visit, enemy key) -> decisions with no search left
        self._following_approach = False
        self._approach_progress = None
        self._approach_retry_target = None
        self._crusher_retry_visit = None
        self._crusher_retry_after = {}
        self._previous_approach_pulse = False
        self._motion_trail = deque(maxlen=_STALL_WINDOW)
        self._stall_origin = None
        self._stall_headings: dict[int, int] = {}  # heading to next eligible decision
        self._floor_trail: deque = deque(maxlen=_FLOOR_TRAIL)  # (visit, pose), a hero's width apart
        self._wedge_failed: tuple = (None, {})  # the slot, and heading to when it last failed there
        self._wedge_steps: deque = deque()  # (seconds, distance, place it began) of the last walks, newest last
        self._wedge_free = -math.inf  # from when on standing still tells of an obstacle
        self._wedge_tries = None, 0, frozenset()  # (visit, place), swings there, headings dashed there
        self._wedge_due = None  # the swing (0) or the dash (its heading) chosen at the last look
        self._in_beam = False  # whether an estimated Brimstone beam lies on him
        self._motion_decision = 0
        self._escape_heading = 0
        self._stuck_anchor: tuple[float, float] | None = None
        self._stuck_since = 0.0
        self._stuck_seen = 0.0
        self._stuck_hp: float | None = None
        self._stuck_toughness: dict = {}
        self._stuck_clear_until = 0.0
        self._clear_ledge()
        self.stuck_recovery = False
        self._previous_hp: float | None = None
        self._held_until = -math.inf  # a press may still hold him: no wall is inferred
        self._damage_steps = 0
        self._hydra_heads: dict = {}
        self._hydra_darts: list = []  # _HydraDart rows, dead reckoned
        self._hydra_drawn: list = []  # _HydraDart rows, from the picture
        self._hydra_shielded = False  # side heads live, so the main head takes no damage
        self._hydra_roars: list = []  # _HydraRoar rows
        self._hydra_boulder_pose = None
        self._hydra_boulder_volley = None
        self._hydra_boulder = None
        self._hydra_dart_dodge = False  # this decision's dash is meant for a dart
        self._hydra_waves: list = []  # RoarWave rows, from the picture
        self._hydra_waves_gone: list = []  # and those without a row just now
        self._stadium_spear: _StadiumSpear | None = None
        self._spear_aimed: float | None = None  # since when Theseus aims at him
        self._spear_flies = -math.inf  # until when his spear can still come
        self._spear_back = None  # until when it can come back, and its lane
        self._theseus_place: tuple[float, float] | None = None  # last seen there
        self._aim_watched = -1  # the decision in which his aim was looked at
        self._spin: _Spin | None = None
        self._spin_due = False  # only a dash helps against it now
        self._styx = styx.StyxFights(_RangedZone, _StoneRing)
        self._styx_due = False  # the same for an attack in the Temple of Styx
        self._styx_walk = 0  # heading while Hades is unseen
        self._pools_seen: set = set()  # the ids of those he has had in the picture in this room
        self._pools_spent: dict = {}  # those of them that were used up when he last saw them: since when he knows
        self._pool_route = None  # to a cure pool: its id, the way there, when it was planned, the traps
        # and puddles then, and whether a way was found; the id goes with whether a pit lies between
        # Its id, how much of the way was left at best since the last setback and how long he has tried
        # since, and the same without regard to setbacks.
        self._pool_try = None
        self._pools_left = {}  # pools given up: until when
        self._shield_side = 0  # which way round Theseus he walks
        self._shield_since = 0.0
        self._shield_step = None  # the last step of that walk: heading and place
        self._shield_blocked = {}  # headings that did not move him, and where: his room has no map
        self._stadium_bull: tuple[int, str, float] | None = None
        self._bull_pair: _BullPair | None = None
        self._mark_due = False  # this decision's dash goes through a mark or a bomb coming down
        self._bull_sweep: _BullSweep | None = None  # what is left of his pair, once its line is known
        self._bull_zone: _RangedZone | None = None  # where he should not be for its sake at this decision
        self._bull_near = self._bull_due = False  # in reach of his next swing; and only a dash helps now
        self._rush: _Rush | None = None
        self._bull_at = None  # when and where he was last in the picture
        self._vermin, self._vermin_dash = tiny_vermin.TinyVermin(), None
        self._bull_runs = 0  # looks in a row at which he came on as fast as in a charge
        self._throw: _Throw | None = None
        self._theseus_at = None  # when and where he was last seen, and his facing
        self._rush_near = self._rush_due = False  # one of the two is about to come; and only a dash helps now
        self._throw_due = False
        self._dash_through = False  # the last dash is to carry him through a blow, not only out of its way
        self._rush_zones: list = []  # this decision's walks out of the way of either
        self._stadium_zones: list = []  # all that the pair does at this decision, also where he is clear of it
        self._bull_leaps: int | None = None  # leaps since his last pair; None before the first
        self._bull_leapt = -math.inf  # when the last one began
        self._bull_flew = -math.inf  # when he was last seen in the air
        self._bull_pose: tuple[str, float, float] | None = None  # his last wind-up, its age and when that was
        self._bull_crouch = None  # when the wind-up of his last leap began, if that was seen
        self._bull_struck = -math.inf  # the hero's last blow near him
        self._bull_pace = 1.0, -math.inf  # how many times as long as usual his last wind-up took, and when
        self._bull_watched = (-math.inf, -math.inf)  # when he was last in view, and the end of the last gap
        self._previous_button = IDLE
        self._petrify_press = False  # the held button was an escape press
        self._attack_cooldown = 0
        self._swing_before = 0, -math.inf
        self._sword_chain = None
        self._sword_opening = None
        self._rail = rail.Rail()
        self._rail_proposed_attack = False
        self._special_hold = 0
        self._special_aim = 0
        self._special_wait = 0
        self._weave_at = self._swing_at = -math.inf  # last press of the special and of a swing
        self._weaving = False  # the special is held down
        self._previous_position: tuple[float, float] | None = None
        self._on_lava = False
        self._lava_shut: set[int] = set()  # ways out he could not move on, for this stay in the lava
        self._lava_still = 0
        self._lava_exit_heading = None
        self._cast_visit = self._cast_ammo = None
        self._cast_meant = None  # enemy id of this decision's cast
        self._cast_for: tuple | None = None  # enemy id and time of the last cast sent
        self._cast_bars: dict = {}  # enemy id -> bars and stones in it, as last seen
        self._vain_casts: dict = {}  # enemy id -> casts in a row that changed neither
        self._casts_off: dict = {}  # enemy id -> no cast at it before this time
        self._unmapped_lava_heading = None
        self._lava_bank_exit = False
        self._recent_lava_contact = None
        self._magma_room = None
        self._magma_pools: dict[tuple[float, float], float] = {}
        self._magma_crossing = 0
        self._magma_exit = False
        self._burn_origin = None
        self._burn_escaped = False
        self._burn_loss_at = -math.inf
        self._lava_vignette = False
        self._close_retreat = None
        self._spawn_heading = 0
        self._spawn_heading_until = 0.0
        self._lava_escape: int | None = None
        self._sidestep: tuple[tuple[float, float], int, int] | None = None
        self._blocked_move: int | None = None
        self._dodge_cue: tuple[tuple, float, int] | None = None
        self._whirl_cue: tuple[tuple, float] | None = None
        # Skull-Crusher touchdowns seen drawn: id -> (origin, reach, game time it lands, room).
        self._touchdowns: dict = {}
        self._cue_view = CueView()  # what the player saw of each attack (handoff 162)
        self._petrify_shots = petrify_shots.PetrifyShots()
        self._petrify_hold = -math.inf, 0  # game time the hold ends, decisions left
        self._pit, self._pit_visit, self._pit_steps, self._crossing = pits.PitCrossing(), None, 0, False
        self._pool_step = None  # (movement, button) on the way over a pit to a cure pool, checked
        self._pit_dash = 0  # the heading of the dash over a pit he means to make in this decision
        self._pool_walk = None  # the step (0: none) that a dash on the way to a pool took the place of
        self._pool_dash_rest = -math.inf  # game time until which he offers no such dash: a bomb or beam forbade one
        self._pit_counted = False  # and whether `_pit_steps` counts it
        self._pit_since = 0.0  # game time from which every enemy has been on another bank
        self._over_ways = None  # the room's ways over its pits
        # The last dash over one, until it is seen what came of it: where from, when, which way, whether sent.
        self._over_dash = None
        self._over_walk = None  # (least seconds left, seconds walked since, last heading, the Catcher's place)
        self._over_pause = -math.inf  # until then he goes round them
        self._over_ignored = -math.inf  # when a dash over a pit last did not move him at all
        self._dash_wait = 0
        self._blade_near = False
        self._dash_from = self._game_place = None  # where he pressed it, and where he is
        self._dash_move = 0  # its heading, as sent
        self._dash_at: float | None = None  # game time of the decision that set _dash_wait
        self._dash_before = 0, None, None, False
        self._previous_move = 0
        self._opening_cast: tuple | None = None  # this decision's plain approach walk and its cast aim
        self._opening_cast_until = -math.inf  # game time the root of the last one ends
        self._opening_casts: dict = {}  # (room visit, enemy id) -> game time of its last one
        self._cast_at = -math.inf  # game time of the last cast press, whichever rule sent it
        self._root_since = -math.inf  # and of the first of those that hold him without a break
        self._was_rooted = False  # whether a cast held him at the last decision, however long
        self._root_before = -math.inf, -math.inf, False  # the three before the last press
        self._walk_cue: tuple | None = None
        self._bolt_origins: dict = {}
        self._beam_left = 0
        # Game time from the bridge frame, and the recent decision lengths
        # in this room (see _observe_frame).
        self._game_now = 0.0
        self._stones = StoneFetch()
        self._far_crystals, self._far_move = FarCrystals(), 0
        self._stone_target = self._stone_context = None
        self._decision_index = 0
        self._frame_room: tuple | None = None
        self._chariot_samples: dict[int, tuple[tuple[float, float], float, float]] = {}
        # Archer lines kept after the 2 s fire memory, until the bolt's flight ends.
        self._archer_armed: dict = {}  # id -> (angle, x, y, end) while the pre-attack is drawn
        self._phalanx_posed: dict = {}  # id -> when its pose was last drawn
        self._bows: dict = {}  # bow Shade's id -> _Bow, "unseen" for one out of view
        self._bow_seen: dict = {}  # id -> name and last seen place
        self._bow_view: set = set()  # bow Shades in view at the last decision
        self._bow_shots: dict = {}  # id -> when it was last seen to shoot
        self._targeted_at = None  # last decision at which the aim marker was drawn on him
        self._bow_move = 0
        self._bow_steps = 0, None  # decisions that heading was held but did not move him, and where he was
        self._bow_blocked: set = set()  # headings that did not move him
        self._rapid_fire = False
        self._bow_walk_score = self._bow_dash_score = None
        self._spears: dict = {}  # Longspear Shade's id -> _Spear
        self._leap_out = None  # the near way out of a leap he walks away from
        self._arrow_lines: list = []  # of the arrows let go or in flight at this decision
        self._splitter_orbs = None, []  # decision and what was observed then
        self._spear_next: dict = {}  # elite Longspear's id -> its next thrust, and until when he waits for it
        self._spear_view: dict = {}  # Longspear Shades in view at the last decision: since when
        self._archer_flights: dict = {}  # id -> (angle, x, y, fire_at, end) after a seen launch
        self._archer_commit: dict = {}  # id -> +1 or -1, the side being left
        self._dash_kept = False  # for a blow of Hades', while a helper of his is there
        self._elysium_splitter = SplitterThreat()
        self.elysium_splitter_steps = True  # off only for open-loop replay
        self._brim_side: dict = {}  # brimstone id -> +1 or -1 while leaving its beam
        self._brimstones = brimstones.Brimstones()
        self._fans = snakestones.Fans()
        self._fan_hp = None, None, -math.inf, True, False  # visit, health, time, poisoned, a loss as from a beam
        self._wrath, self._pest_bombs = Wrath(), PestBombs()
        self._spin_chill = theseus_spin.Chill()
        self._shielded_until = -math.inf  # by a Call
        self._launch_dash: int | None = None  # a dash whose protection needs to outlast the press
        self._puddles, self._gas = Puddles(), GasClouds()
        self._puddle_side = 0, -math.inf  # which way round a puddle he walks, and when he last did
        self._mines_visit, self._mines_lit = None, {}  # id of a small mine: when it was seen to light
        self._fan_kept = None, 0.0  # (visit, seconds) for which a fan kept him standing since his last swing
        self._fan_bold = -math.inf  # until when a way may cost _FAN_BOLD burns
        self._fan_walls: dict = {}  # (visit, crystal's place, bearing) -> how far a beam gets
        self._helper: _HelperChase | None = None
        self._brim_hp = None, None  # room visit, health in the HUD at the last decision
        self.escape_reason = None  # (branch, trap id, hold seconds) while that escape is the action
        self._chariot_move = 0
        self._flame_wheel_samples: dict[int, tuple[tuple[float, float], float]] = {}
        self._decision_steps: deque[float] = deque(maxlen=_DECISION_HISTORY)
        self._held_steps: deque[float] = deque(maxlen=_DECISION_HISTORY)
        self._decision_seconds = _DECISION_GAME_SECONDS
        self._held_decision_seconds = _DECISION_GAME_SECONDS
        self._meg_before: tuple[float, ...] = ()
        self._meg_volley: _MegVolley | None = None
        self._lout_lunges: dict[tuple, _LoutLane] = {}
        self._shield_spins: dict[int, _ShieldSpin] = {}
        self._chills = False  # he holds a boon of Demeter's
        self._god_marks, self._marks = GodMarks(), None  # of Theseus' god: all he remembers, and those in reach
        self._bull_answer = None  # the walk that `bull_plan` gave as this decision's action
        self._marks_chilled = self._marks_unknown = False  # what his boons do to their time
        self._chilling_blows = False  # the one that puts her Chill on each blow of his sword
        self._shield_rests: dict[int, float] = {}  # until when a pose is left over from the last attack
        self._raker_chains: dict[tuple, _RakerChain] = {}
        self._lout_near = False  # one of them matters for this decision
        self._blades = {}  # sword Shades between their wind-up and their second swing
        self._skull_soon = False  # too little time left on a Numbskull's, Thug's or slam's line to swing first
        self._cast_crossed = False  # a sword Shade's wave would reach him before he had cast and walked off
        self._meg_lunge: tuple[_RangedZone, float] | None = None  # lane and the game time it ends
        self._meg_source: tuple | None = None
        self._alecto_source: tuple | None = None
        self._alecto_release: tuple[_RangedZone, float, float] | None = None
        self._alecto_rage_until = 0.0
        self._alecto_rage_spokes: _RangedZone | None = None
        # Enraged lunge beam fans, one per lunge, each kept until its own end:
        # (pose start, lanes, earliest release, end), game time.
        self._alecto_fans: list[tuple[float, tuple[_RangedZone, ...], float, float]] = []
        self._alecto_saws = alecto_saws.SawCloud()  # where thrown saws may be (154, 187)
        self._alecto_saw_start: float | None = None  # game time the saw pose first entered view
        self._alecto_saw_pose_visible = False
        self._alecto_saw_side = 0  # orbit direction round her while a saw may be alive
        self._alecto_saw_engaged = False  # took over inside the ring; holds until RELEASE
        self._alecto_saw_blocked_at: int | None = None  # decision index, even when game time stands still
        self._under_lightning = False
        # Drawn lightning circles this decision, and those holding the hero
        # with the seconds left before they strike (handoff 091).
        self._lightning_drawn = False
        self._lightning_zones: list[_RangedZone] = []
        self._lightning_urgent: list[tuple[_RangedZone, float]] = []
        self._alecto_close_escape = self._alecto_saw_cast_fallback = False
        self._tisiphone_source: tuple | None = None
        self._tisiphone_origin: tuple[float, float] | None = None
        self._tisiphone_pose: tuple | None = None  # (last age, game time, origin, facing)
        self._tisiphone_ring: tuple | None = None  # (origin, facing in radians, first orb time)
        self._tisiphone_ring_guessed = False  # known from a seen launch, so its tick number is not
        self._tisiphone_unsure = False  # the last charge may have been the ring or the whip
        self._tisiphone_late = False  # that charge was already running when she came into view
        self._tisiphone_stands: list = []  # (time, position, facing in radians) while she stays in view
        self._tisiphone_launch: float | None = None  # when her last seen launch happened
        self._tisiphone_launch_gap: float | None = None  # and how long after the one before
        self._tisiphone_launch_read: tuple | None = None  # (time, launch time) as last read
        self._tisiphone_other_pose = -math.inf  # when she last showed another attack's pose
        self._tisiphone_whip_seen = -math.inf  # when a charge that may be the whip's last ended
        self._tisiphone_whip_until = 0.0
        # (combo2?, origin, forward unit, corridor until) of the latest whip charge
        self._tisiphone_whip: tuple | None = None
        self._tisiphone_combo1_end: float | None = None  # when the last long charge ended
        self._tisiphone_lunge: tuple | None = None  # (origin, facing in radians, release time)
        self._tisiphone_lunge_low: tuple | None = None  # nearest each tick can have fired from
        self._tisiphone_exposed = False
        # Landings a dash out should prefer when any heading has them (093).
        self._dash_landing_preference = None
        self._meg_origin: tuple[float, float] | None = None
        self._witch_charges: dict[tuple, _TimedRangedZone] = {}
        self._joint_beams: dict[tuple, _TimedRangedZone] = {}
        self._witch_ages: dict[tuple, float] = {}
        self._witch_bolts: list[tuple[_RangedZone, float]] = []
        self._witch_flight = WitchBolts()  # outside the Furies' rooms
        self._butterflies = Butterflies()  # of the Soul Catchers whose cast he saw
        self.witch_volley_steps = True  # handoff 145; off only for replay baselines
        # Per elite Witch: [charge start, latest release since, Witch position, aim point].
        self._witch_volleys: dict[tuple, list] = {}
        self._cluster_launches: dict[tuple, bomb_bursts.Burst] = {}
        self._bomber_samples: dict[tuple, tuple] = {}
        self._lob_pose_seen: dict[tuple, float] = {}  # when its charge was last drawn
        self._hero_trail: deque[tuple[float, tuple[float, float]]] = deque(maxlen=16)
        self._dive_charges: dict[tuple, tuple[float, float]] = {}
        self._death_lob_sources: dict = {}
        self._death_track: dict[int, tuple[float, float, float, float, float]] = {}
        self._asphodel_blasts: list[tuple[_RangedZone, float]] = []
        self._asphodel_blast_owners: dict[int, int] = {}
        self._death_bomb_dash_until = 0.0
        # when and where he last saw it, its shot's age, and the line of its charge:
        # when last drawn, from where, the facing, since when still
        self._pitcher_samples: dict[tuple, tuple[float, tuple[float, float], float | None, tuple | None]] = {}
        self._pitcher_shots: list[tuple[tuple[float, float], float, float, tuple]] = []
        self._spread_charges: dict[tuple, tuple[float, float, tuple[float, float], float]] = {}
        self._spread_ages: dict = {}
        self._spread_shots: list[tuple[tuple[float, float], float, float]] = []
        self._drawn_fans: set[tuple] = set()  # those of them that have had a row
        self._circle_launches: dict[int, float] = {}
        self._circle_volleys: list[tuple[tuple[float, float], float, float]] = []
        self._wave_samples: dict[int, _WaveSample] = {}
        self._wave_shots: list[tuple[tuple[float, float], float, float, int]] = []
        self._wave_lanes: list[_WaveLane] = []
        self._wave_commitment: tuple[int, float, int] | None = None
        self._wave_tracks: list[_WaveTrack] = []
        self._wave_row_count = 0
        self._asphodel_zones: list[_RangedZone] = []
        self._stall_windup = None  # the footprint of a drawn lunge or slam near him
        self._lava_ranged = ()
        self._shot_zones: list[_RangedZone] = []
        self._in_shot_lane = False
        self._pellets: list[tuple[float, float, float, float]] = []  # for pellet_timing
        self._pellet_lanes: list[_RangedZone] = []
        self._lob_zones: list[tuple[tuple, _RangedZone, float]] = []
        self._ranged_walk_check = self._spilt_walk = None
        self._ranged_terrain_unknown = False
        self._previous_terrain_unknown = False
        self._splitter_only_guard = False
        self._gap_veto = None
        self._spawn_walks = None
        self.guarded_spawn_wait = False
        self.spawn_wait_ranged_clear = None
        self.ranged_guard_only = False
        self._splitter_samples: dict[tuple, tuple] = {}
        self._splitter_anchors: dict[tuple, tuple] = {}
        self._splitter_cues: dict[tuple, list[_SplitterVolley]] = {}
        self._ranged_walk = False
        self._beam_from: tuple | None = None
        self._beam_fire_escape = False
        self._beam_fire_cues: dict[tuple, _BeamFireCue] = {}
        self._orbit_move = 0
        self._orbited = False
        self._strafe_side = 1
        self._strafed = False
        self._skirt: tuple[int, tuple[float, float]] | None = None  # (sense, zone) while going round a plate
        self._skirt_trail: deque = deque(maxlen=8)  # positions while skirting, for loop detection
        self._skirt_commit = 0
        self._exit: dict = {}  # a kept way off a trap zone (walkgraph.step_off)
        self._strafe_steps = 0
        self._strafe_move = 0
        self._failed_moves: set[int] = set()
        self._ranged_stall_origins: dict[int, tuple[float, float]] = {}
        self._ranged_stall_times: dict[int, float] = {}
        self._unknown_terrain_failures: set[int] = set()
        self._recovery_target: tuple | None = None
        self._adjacent_focus: tuple | None = None
        self._adjacent_room: tuple | None = None
        self._adjacent_turn_key: tuple | None = None
        self._adjacent_turn_move = self._adjacent_fuse_move = 0
        self._adjacent_turn_blocked: set[int] = set()
        self._adjacent_fuse_key: tuple | None = None
        self._adjacent_fuse_trail: deque = deque(maxlen=8)
        self._piercing_wave = False
        self._cast_reach, self._crush_shot = self.config.cast_max, False
        self.approach_pulse = False
        self.reflex_movement = False  # the wrapper yields movement when a reflex is active
        self.wading = 0  # the heading of a dash that may land short of a bank (handoff 277)
        self._hold_spawn_position = self._island_repositioning = self._ranged_walk = False

    def _observe_frame(self, raw_obs: dict) -> None:
        """Game time from `elapsed_frames`, the bridge frames since the last
        decision that the env adds to raw_obs after a step (elapsed game
        time, which the v4 encoder also takes; not a hidden timer).

        A frame is not exactly 0.05 s (review of 10b1b6d), so seconds per
        frame are calibrated from visible pose ages, which advance over the
        same interval as the frames, so a hitch cannot bias them (see
        _calibrate).
        Without frames (the first decision of an episode, old logs,
        scripted tests) a decision counts as 0.1 s, the normal-speed step
        that every version before round 3 assumed. Decision lengths for the
        walk are kept per room."""
        self._decision_index += 1
        room = _room_visit(raw_obs)
        if room != self._frame_room:
            self._frame_room = room
            self._assassin_tells.reset()
            self._vermin.reset()
            self._dash_from = None  # he is somewhere else now, not carried there by a dash
            self._alecto_saws.reset()
            self._chariot_samples.clear()
            self._flame_wheel_samples.clear()
            self._chariot_move = 0
            self._archer_armed.clear()
            self._archer_flights.clear()
            self._phalanx_posed.clear()
            self._bows.clear()
            self._bow_seen.clear()
            self._spears.clear()
            self._spear_next.clear()
            self._spear_view.clear()
            self._bow_view.clear()
            self._bow_shots.clear()
            self._targeted_at = None
            self._bow_move, self._bow_steps = 0, (0, None)
            self._bow_blocked.clear()
            self._archer_commit.clear()
            self._brim_side.clear()
            self._elysium_splitter = SplitterThreat()
            self._recent_lava_contact = None
            self._magma_crossing = 0
            self._magma_exit = False
            self._burn_origin = None
            self._lava_vignette = False
            self._close_retreat = None
            self._spawn_heading_until = 0.0
            self._decision_steps.clear()
            self._held_steps.clear()
            self._lout_lunges.clear()
            self._shield_spins.clear()
            self._shield_rests.clear()
            self._raker_chains.clear()
            self._witch_charges.clear()
            self._witch_ages.clear()
            self._witch_bolts.clear()
            self._witch_flight.reset()
            self._butterflies.reset()
            self._witch_volleys.clear()
            self._lob_zones.clear()
            self._dive_charges.clear()
            self._death_lob_sources.clear()
            self._death_track.clear()
            self._asphodel_blasts.clear()
            self._asphodel_blast_owners.clear()
            self._death_bomb_dash_until = 0.0
            self._pitcher_samples.clear()
            self._pitcher_shots.clear()
            self._spread_charges.clear()
            self._spread_ages.clear()
            self._spread_shots.clear()
            self._circle_launches.clear()
            self._circle_volleys.clear()
            self._wave_samples.clear()
            self._wave_shots.clear()
            self._wave_tracks.clear()
            self._hydra_heads.clear()
            self._hydra_darts.clear()
            self._hydra_roars.clear()
            self._hydra_boulder_pose = self._hydra_boulder_volley = self._hydra_boulder = None
            self._hydra_waves.clear()
            self._hydra_waves_gone.clear()
            self._stadium_spear = self._stadium_bull = None
            self._bull_pair = self._bull_leaps = self._bull_pose = self._bull_sweep = None
            self._bull_leapt = self._bull_flew = -math.inf
            self._rush = self._throw = self._bull_at = self._theseus_at = None
            self._bull_runs, self._dash_through = 0, False
            self._rush_zones, self._stadium_zones = [], []
            self._bull_watched = -math.inf, -math.inf
            self._bull_pace, self._bull_crouch, self._bull_struck = (1.0, -math.inf), None, -math.inf
            self._spear_aimed = self._theseus_place = self._spin = None
            self._shield_side, self._shield_blocked = 0, {}
            self._styx.reset()
            self._styx_due, self._styx_walk, self._pool_route = False, 0, None
            self._pool_try, self._pools_left, self._pool_dash_rest = None, {}, -math.inf
            self._pools_seen, self._pools_spent = set(), {}
            self._puddle_side = 0, -math.inf
            self._blades = {}
            self._spear_flies = -math.inf
            self._spear_back = None
            self._wave_commitment = None
            self._lob_pose_seen.clear()
            self._hero_trail.clear()
            self._bomber_samples.clear()
            self._cluster_launches.clear()
            self._splitter_samples.clear()
            self._splitter_anchors.clear()
            self._splitter_cues.clear()
        elapsed = raw_obs.get("elapsed_frames")
        framed = type(elapsed) is int and elapsed >= 0
        if framed:
            self._frame_count += elapsed
        self._calibrate(raw_obs, room, framed)
        if framed:
            seconds = elapsed * self.frame_seconds
            if seconds > 0:
                self._decision_steps.append(seconds)
                # Still the last decision's flag: a bank pulse rests before
                # the next observation, so its step says nothing of a held walk.
                if not self.short_bank_pulse:
                    self._held_steps.append(seconds)
        else:
            seconds = _DECISION_GAME_SECONDS
        self._frame_delta_seconds = seconds
        self._game_now += seconds
        steps = sorted(self._decision_steps)
        self._decision_seconds = (max(_DECISION_GAME_SECONDS, steps[(len(steps) - 1) // 2]) if steps
                                  else _DECISION_GAME_SECONDS)
        steps = sorted(self._held_steps)
        self._held_decision_seconds = (max(_DECISION_GAME_SECONDS, steps[(len(steps) - 1) // 2]) if steps
                                       else _DECISION_GAME_SECONDS)

    def _calibrate(self, raw_obs: dict, room: tuple, framed: bool) -> None:
        """Seconds per frame from each visible pose's whole run of samples:
        its age advance over the frames between its first and latest
        sample, which keeps the 0.01 s rounding of pose ages small. The
        estimate pools recent runs (total age over total frames)."""
        low, high = _FRAME_SECONDS_RANGE
        spans = {}
        if framed:
            for enemy in raw_obs.get("enemies") or []:
                windup = enemy.get("windup") or {}
                age = windup.get("ago")
                if not (windup.get("name") and enemy.get("id") is not None and isinstance(age, (int, float))):
                    continue
                key, age = (room, enemy["id"]), float(age)
                run = self._pose_spans.get(key)
                if run is not None and run[0] == windup["name"] and age > run[3]:
                    frames = self._frame_count - run[2]
                    if low * frames <= age - run[1] <= high * frames:
                        spans[key] = (run[0], run[1], run[2], age, frames)
                        continue
                spans[key] = (windup["name"], age, self._frame_count, age, 0)
        # A run ends when its pose is no longer seen at the next decision.
        for key, run in self._pose_spans.items():
            if spans.get(key, (None, None, None))[:3] != run[:3] and run[4] >= _CALIBRATION_MIN_FRAMES:
                self._frame_spans.append((run[3] - run[1], run[4]))
        self._pose_spans = spans
        runs = [*self._frame_spans, *((run[3] - run[1], run[4]) for run in spans.values()
                                       if run[4] >= _CALIBRATION_MIN_FRAMES)]
        frames = sum(count for _, count in runs)
        if frames:
            self.frame_seconds = min(high, max(low, sum(age for age, _ in runs) / frames))

    def movement_allowed(self, move: int) -> bool:
        """Check the current hazard vetoes before a wrapper substitutes a walk."""
        return ((self._gap_veto is None or self._gap_veto(move))
                and (self._ranged_walk_check is None or self._ranged_walk_check(move))
                and not self._enters_shot(self._previous_position, move)
                and (self._spawn_walks is None or move in self._spawn_walks))

    def _observe_spawner_pursuit(self, obs, position):
        visit = _room_visit(obs)
        combat = (obs.get("room") or {}).get("combat")
        if visit != self._adjacent_room or not combat:
            self._spawner_deferred.clear()
        key = self._spawner_pursuit
        if key is None:
            return
        if key[0] != visit or not combat:
            self._spawner_pursuit = None
            return
        if position is None or obs.get("screens"):
            return
        enemy = next((row for row in obs.get("enemies") or ()
                      if (row.get("id"), row.get("name")) == key[1:]), None)
        if enemy is None or unit_position(enemy) is None:
            self._spawner_pursuit = None
            return
        approach = self._combat_approach
        gain = approach.route_progress(position, enemy)
        if gain is not None:
            self._spawner_route_gain += gain
        distance = math.dist(position, unit_position(enemy))
        # Detours can lead away from the target. Credit routed progress
        # only on new ground so repeated replans cannot reward a loop.
        routed_gain = self._spawner_route_gain >= COMBAT_GUARD_STEP
        closer = distance <= self._spawner_best_distance - COMBAT_GUARD_STEP
        if closer:
            self._spawner_nearer_at = self._decision_index
        if routed_gain or closer:
            self._spawner_route_gain = 0.0
            if closer or all(math.dist(position, past) >= COMBAT_GUARD_STEP / 2
                             for past in self._spawner_progress_poses):
                self._spawner_progress_at = self._decision_index
                self._spawner_progress_poses.append(position)
                self._spawner_best_distance = min(self._spawner_best_distance, distance)
        spent = (self._following_approach and approach.no_route
                 and approach.island_searches_spent(key[1:]))
        if (spent or self._decision_index - self._spawner_progress_at >= _SPAWNER_STALL_DECISIONS
                or self._decision_index - self._spawner_nearer_at >= _SPAWNER_NO_NEARER_DECISIONS):
            self._spawner_deferred[key] = self._decision_index + (
                _SPAWNER_RETRY_DECISIONS if spent else _SPAWNER_TIMEOUT_RETRY_DECISIONS)
            self._spawner_pursuit = None
            # Keep the narrow-bank counter and pulse (handoff 112): the hero
            # is still on the same bank.
            approach.interrupt()

    def _observe_island_progress(self, obs, position):
        tap, self._lava_bank_tap = self._lava_bank_tap, 0
        visit = _room_visit(obs)
        if self._island_progress_visit != visit or not (obs.get("room") or {}).get("combat"):
            self._island_progress_visit = None
            self._island_recovery_visit = None
            self._island_idle_decisions = 0
            self._island_stuck_decisions = 0
            self._island_route_gain = 0.0
            self._island_hp.clear()
            self._island_toughness.clear()
            self._lava_bank_stalled = False
            self._lava_bank_kept = None
            self._lava_apart_at, self._lava_apart_bank = math.inf, None
            self._lava_wade_from = -math.inf
            self._lava_bank_taps.clear()
            self._lava_bank_target = None
            self._lava_bank_plan = lava_ways.BankPlan()
            self.bank_pulse_guard = self._full_bank_guard
            return
        if position is None or obs.get("screens"):
            self._lava_bank_taps.clear()
            self._lava_bank_plan.stop_taps()
            return
        if (tap and tap == self._previous_move and self._previous_button == IDLE
                and self.short_bank_pulse and self._island_repositioning
                and self._previous_position is not None):
            dx, dy = combat_direction(tap - 1)
            travel = math.dist(position, self._previous_position)
            along = dx * (position[0] - self._previous_position[0]) + dy * (position[1] - self._previous_position[1])
            if (navigation.BANK_PULSE_STEP - navigation.BANK_PLAN_SLACK <= travel <= navigation.NARROW_BANK_TAP
                    and along >= travel * math.cos(SECTOR_ANGLE / 2)):
                if self._lava_bank_taps and tap != self._lava_bank_taps[-1]:
                    self._lava_bank_taps.clear()
                self._lava_bank_taps.append(tap)
            else:
                self._lava_bank_taps.clear()
        else:
            self._lava_bank_taps.clear()
        enemies = obs.get("enemies") or ()
        if self._spawner_pursuit is not None:
            # Damage to summons does not make the crossing any closer.
            key = self._spawner_pursuit
            focus = [enemy for enemy in enemies
                     if (visit, enemy.get("id"), enemy.get("name")) == key]
            enemies = focus or enemies
        health = {(enemy.get("id"), enemy.get("name")): enemy["hpFrac"]
                  for enemy in enemies if enemy.get("hpFrac") is not None}
        damaged = any(hp < self._island_hp.get(key, hp) for key, hp in health.items())
        self._island_hp = health
        self._island_route_gain += self._combat_approach.route_progress(position) or 0.0
        progressed = damaged or self._island_route_gain >= COMBAT_GUARD_STEP
        if progressed:
            self._island_recovery_visit = None
            self._island_idle_decisions = 0
            self._island_route_gain = 0.0
        elif not self._combat_approach.escalation_holding:
            self._island_idle_decisions += 1
        # Armour and shields stand in for health while they last. The bridge
        # omits them once gone, so a bar that disappears was broken.
        toughness = {(enemy.get("id"), enemy.get("name")): (
                         enemy.get("hpFrac"), enemy.get("armorFrac") or 0, enemy.get("shields") or 0)
                     for enemy in enemies}
        hurt = any(None not in (now, then) and now < then
                   for key, values in toughness.items() if key in self._island_toughness
                   for now, then in zip(values, self._island_toughness[key]))
        self._island_toughness = toughness
        if hurt or damaged:
            self._lava_apart_at = self._game_now
        if hurt:
            self.bank_pulse_guard = self._full_bank_guard
        if hurt or progressed:
            self._island_stuck_decisions = 0
            self._lava_bank_stalled = False
            if hurt or damaged:
                self._lava_bank_kept = None
            self._lava_bank_taps.clear()
        elif not self._combat_approach.escalation_holding:
            self._island_stuck_decisions += 1

    def _island_stalled(self, enemy) -> bool:
        """Whether progress has been missing for long enough to search wider for this enemy.

        The ordinary wait spans changes of target. The short one of a target
        with its searches spent counts only the decisions spent on it.
        """
        key = enemy.get("id"), enemy.get("name")
        idle = self._island_idle_decisions
        if key != self._island_idle_target:
            self._island_idle_target, self._island_idle_from = key, idle
        self._island_idle_from = min(self._island_idle_from, idle)
        return (idle >= navigation.ISLAND_STALL_DECISIONS
                or idle - self._island_idle_from >= self._combat_approach.stall_decisions(enemy))

    def _narrow_takeoff_check(self, enemy):
        """Use the narrow tap check for the rest of a takeoff the full one keeps missing."""
        if self._full_bank_guard is None:
            return
        lining_up = self._combat_approach.lining_up_short(enemy)
        if lining_up and self.bank_pulse_guard == self._full_bank_guard:
            self.bank_pulse_guard = min(self._full_bank_guard, navigation.NARROW_BANK_GUARD)
            self._takeoff_narrowed = True
        elif self._takeoff_narrowed and not lining_up:
            self.bank_pulse_guard = self._full_bank_guard
            self._takeoff_narrowed = False

    def _narrow_stuck_bank(self, obs, position):
        """Last resort after a long stall: a shorter pulse check and a new search."""
        if (self._full_bank_guard is None or position is None
                or self._island_stuck_decisions < navigation.NARROW_BANK_IDLE_DECISIONS
                # On lava the route under way is the way off: wait until dry.
                # The vignette and the mapped footprint can each lead.
                or (obs.get("hero") or {}).get("lava")
                or (self._lava_view is not None and self._lava_view.intervals(position, position))):
            return
        # Failures found under the wider check say nothing about the narrow
        # one, and a spent budget must not be final.
        self._island_stuck_decisions = 0
        self._takeoff_narrowed = self._ledge_narrowed = False  # this one lasts until an enemy is hurt
        self.bank_pulse_guard = min(self._full_bank_guard, navigation.NARROW_BANK_GUARD)
        self._combat_approach = self._combat_approach.refunded_attempt()
        self._island_recovery_visit = None
        self._island_idle_decisions = 0
        self._lava_unreachable.clear()
        self._stall_origin = None
        self._stall_headings.clear()
        self._motion_trail.clear()

    def _observe_motion(self, obs, position):
        visit = _room_visit(obs)
        if position is not None and (not self._floor_trail or self._floor_trail[-1][0] != visit
                                     or math.dist(position, self._floor_trail[-1][1]) >= planner.HERO_RADIUS):
            self._floor_trail.append((visit, position))
        if (not self.infer_stalls or position is None or self._previous_position is None
                or self._adjacent_room != _room_visit(obs) or not (obs.get("room") or {}).get("combat")
                or obs.get("screens")):
            self._motion_trail.clear()
            self._stall_origin = None
            self._stall_headings.clear()
            self._escape_heading = 0
            return
        if self._stall_origin is not None and math.dist(position, self._stall_origin) >= COMBAT_GUARD_STEP:
            self._stall_origin = None
            self._stall_headings.clear()
            self._escape_heading = 0
            self._motion_trail.clear()
        self._motion_decision += 1
        self._stall_headings = {move: retry for move, retry in self._stall_headings.items()
                                if retry > self._motion_decision}
        # The input guard can deliberately hold still while a hazard passes.
        # Only movement sent to the controller provides evidence of a stall.
        self._motion_trail.append((self._previous_position, self._previous_move))
        if self._escape_heading and len(self._motion_trail) >= _ESCAPE_STALL_WINDOW:
            recent = list(self._motion_trail)[-_ESCAPE_STALL_WINDOW:]
            if all(move == self._escape_heading and math.dist(position, point) <= _STALL_DISPLACEMENT
                   for point, move in recent):
                self._stall_headings[self._escape_heading] = self._motion_decision + _STALL_HEADING_RETRY
                self._escape_heading = 0
                self._motion_trail.clear()
                return
        if len(self._motion_trail) < _STALL_WINDOW:
            return
        if any(math.dist(position, point) > _STALL_DISPLACEMENT for point, _ in self._motion_trail):
            return
        moves = Counter(move for _, move in self._motion_trail if move)
        if sum(moves.values()) < _STALL_MIN_MOVES:
            return
        if self._stall_origin is None:
            self._stall_origin = position
            self._combat_approach.abandon_stalled_route()
            self._reset_skirt()
            self._exit.clear()
        # Keep isolated dodges available. A blocked committed recovery step
        # is remembered along with any other heading tried repeatedly here.
        retry = self._motion_decision + _STALL_HEADING_RETRY
        self._stall_headings.update({move: retry for move, count in moves.items() if count >= 2})
        self._stall_headings[moves.most_common(1)[0][0]] = retry
        if self._escape_heading in self._stall_headings:
            self._escape_heading = 0
        self._motion_trail.clear()

    def _observe_wedge(self, obs, position) -> None:
        """Remember how far the walks really sent have carried him, for `_break_pots`.

        The stall memory wants him still within 5 units; between vases he moves
        more than that as the orders turn (live164). A hold tells nothing, unless
        walks have failed here and a beam lies on him: then it only means that
        its dodge has no heading left."""
        due, self._wedge_due = self._wedge_due, None
        if due is not None and self._previous_button == (DASH if due else ATTACK):  # really pressed
            slot, tries, dashes = self._wedge_tries
            self._wedge_tries = slot, tries + (not due), dashes | {due} if due else dashes
        hp = (obs.get("hero") or {}).get("hp")
        if (not self.infer_stalls or None in (position, self._previous_position, hp) or hp <= 0
                or self._adjacent_room != _room_visit(obs) or not (obs.get("room") or {}).get("combat")
                or obs.get("screens") or obs.get("screen") not in (None, "InGameUI")):
            self._wedge_steps.clear()
            return
        if self._previous_button != IDLE or self._cast_holds():
            self._wedge_free = self._game_now + _WEDGE_SWING
        # Health lost this look: a blow stops him on the spot, a beam's burning does not.
        if self._damage_steps == self.config.recent_damage_steps and not self._in_beam:
            self._wedge_steps.clear()
        if self._game_now < self._wedge_free:
            self._wedge_steps.clear()
        elif self._previous_move or self._held_in_beam:
            steps = self._wedge_steps
            steps.append((self._frame_delta_seconds, math.dist(position, self._previous_position),
                          self._previous_position))
            while sum(step[0] for step in steps) - steps[0][0] >= _WEDGE_SECONDS - 1e-6:
                steps.popleft()
        elif math.dist(position, self._previous_position) > _STALL_DISPLACEMENT:
            self._wedge_steps.clear()  # something else carried him off

    @property
    def _held_in_beam(self) -> bool:
        return self._stall_origin is not None and self._in_beam

    def _break_pots(self, obs, position):
        """The swing at the pots that hold him as (move, button, aim), or None (handoff 432).

        Only after a second of walking that got him nowhere, beside a pot that
        is drawn. Never towards lava, a pit or a trap, as the swing steps
        forward, nor where it could set off a fuse. When the swings have not
        freed him and a beam lies on him, a dash off it is the last resort."""
        steps = self._wedge_steps
        walked = sum(step[0] for step in steps)
        if (position is None or walked < _WEDGE_SECONDS - 1e-6
                or sum(step[1] for step in steps) > _WEDGE_TRAVEL * _HERO_SPEED * walked
                or math.dist(position, steps[0][2]) > _WEDGE_POTS  # slowly, but on his way
                or self._attack_blocked_by_hazard(position)):
            return None
        pots = [row for row in nearest_units(obs["hero"], obs.get("breakables") or ())
                if hazard_class(row[3]) == "pot" and row[0] <= _WEDGE_POTS
                and self._cue_view.drawn((row[3]["x"], row[3]["y"]))]
        visit, (slot, tries, dashes) = _room_visit(obs), self._wedge_tries
        if slot is None or slot[0] != visit or math.dist(slot[1], position) > _WEDGE_POTS:
            slot, tries, dashes = (visit, position), 0, frozenset()
        # After the last swing the dash stays open although no pot is left.
        if (not pots or pots[0][0] > _WEDGE_POT) and tries < _WEDGE_TRIES:
            return None
        self._wedge_tries = slot, tries, dashes
        if tries >= _WEDGE_TRIES:
            dash = self._dash_off_beam(obs, position, dashes) if self._held_in_beam else 0
            self._wedge_due = dash or None
            return (dash, DASH, dash - 1) if dash else None
        view, (_, hazards) = self._lava_view, planner.combat_zones(obs)
        middle = sum(row[1] for row in pots), sum(row[2] for row in pots)
        for dx, dy in (middle, *(row[1:3] for row in pots)):  # most of them at once, else one
            aim = aim_sector(math.atan2(-dy, dx))
            end = LavaView.end(position, aim + 1, COMBAT_GUARD_STEP)
            if ((view is None or not view.intervals(position, end))
                    and self._dash_clears_pits(obs, position, aim + 1, reach=COMBAT_GUARD_STEP)
                    and planner.RoomGrid.zones_clear(position, end, hazards, tight=True)
                    and self._standing_swing_clear(obs, aim)):
                self._wedge_due = 0
                return 0, ATTACK, aim
        return None

    def _dash_off_beam(self, obs, position, tried) -> int:
        """A dash that the ordinary checks allow and that ends off every beam, or 0. No heading twice."""
        if not self._protective_dash_ready or self._previous_button == DASH:
            return 0
        beams = self.estimate_brimstone(obs, position)
        fuses = _fuse_rows(nearest_units(obs["hero"], [*(obs.get("traps") or ()), *(obs.get("breakables") or ())]))
        reach = self.config.dash_distance * _LANDING_FRACTIONS[-1]

        def ends(move):
            return [LavaView.end(position, move, self.config.dash_distance * part) for part in _LANDING_FRACTIONS]

        def gap(move):
            return min((_brimstone_line_distance(beam, end) for beam in beams for end in ends(move)), default=math.inf)

        return self._safe_dash(obs, position, lambda move: -gap(move), allowed=lambda move: (
            move not in tried and not any(_brimstone_hits(beam, end) for beam in beams for end in ends(move))
            and self._brimstone_step_clear(obs, position, move, reach, fuses)))

    def _observe_lava_exit(self, hero, position) -> None:
        """Note a way out of the lava as shut when he stays where he is although he walks on it.

        For the whole stay: taken up again after a while it would draw him back to the same wall."""
        # Rooted by a cast, in the pause before an extra life or turned to stone he stands whatever he presses.
        free = ((hero.get("hp") is None or hero["hp"] > 0) and not hero.get("petrified")
                and not self.rooted_by_cast and self._previous_button != DASH)
        heading = self._lava_exit_heading
        if (free and heading and self._previous_move == heading and self._previous_position is not None
                and math.dist(position, self._previous_position) <= _STALL_DISPLACEMENT):
            self._lava_still += 1
        else:
            self._lava_still = 0
        if self._lava_still >= _LAVA_STILL_LOOKS:
            self._lava_shut.add(heading)
            self._lava_still = 0

    def _hittable_enemy(self, enemy) -> bool:
        """A foe the sword can hurt. Invulnerable rows and hazards are not."""
        if enemy.get("invulnerable") or hazard_class(enemy) is not None:
            return False
        # An armoured foe's row carries armorFrac and no hpFrac until the
        # armour breaks (mod/AgentBridge.lua).
        return (enemy.get("hpFrac") or 0) > 0 or (enemy.get("armorFrac") or 0) > 0

    @staticmethod
    def _toughness(enemy) -> tuple:
        # Armour and shields vanish from the row once broken, same as the
        # island bank counter.
        return (enemy.get("hpFrac"), enemy.get("armorFrac") or 0, enemy.get("shields") or 0)

    def _pattern_active(self) -> bool:
        """Boss patterns that are still inside their own window.

        `_alecto_saw_start` is left set after the saw walk's window, so the
        field alone would block recovery for the rest of the fight.
        """
        now = self._game_now
        saw = self._alecto_saw_start
        if saw is not None and now - saw <= _ALECTO_SAW_WINDOW:
            return True
        if (now < self._alecto_rage_until or self._alecto_release is not None
                or self._alecto_fans or self._meg_volley is not None or self._meg_lunge is not None):
            return True
        if (self._tisiphone_ring is not None or self._tisiphone_lunge is not None
                or now < self._tisiphone_whip_until):
            return True
        return False

    def _drawn_stuck_threat(self, obs, position, fire=True) -> bool:
        """Something drawn this decision that makes standing a real wait.

        Without `fire`, shots and the windups of shooters do not count.
        """
        if obs.get("spawns") or self.guarded_spawn_wait or self._spawn_walks is not None:
            return True
        if self._pattern_active() or self._beam_left or self._beam_fire_cues or self._joint_beams:
            return True
        if (self._witch_bolts or self._witch_flight.active(self._game_now) or self._wave_lanes or self._wave_shots or self._asphodel_blasts
                or self._lout_near or self._lob_zones or self._splitter_cues or self._splitter_only_guard
                or self._lightning_zones or fire and (self._asphodel_zones or self._shot_zones)):
            return True
        hero = obs.get("hero") or {}
        if hero.get("lava") or hero.get("petrified"):
            return True
        for enemy in obs.get("enemies") or ():
            # A foe that cannot be hurt right now can still land this hit.
            windup = enemy.get("windup")
            if windup and (fire or not isinstance(windup, dict) or windup.get("name") not in _SHOOTER_CHARGES):
                return True
        if position is None:
            return False
        view = self._lava_view
        if view is not None and view.intervals(position, position):
            return True
        routes, _ = planner.combat_zones(obs)
        for zone in routes:
            # Pot bodies share this list. An armed plate, lane or blast does not.
            if len(zone) == 3 and abs(zone[2] - planner.POT_RADIUS) < 1:
                continue
            if planner.zone_gap(zone, position, position) <= zone[2]:
                return True
        return False

    def _clear_ledge(self) -> None:
        self._ledge_room = None
        self._ledge_still = None  # (position, since when) without a step
        self._ledge_near = None  # the same, within a ledge's width and without a press
        self._ledge_try = None  # when the try under way ends
        self._ledge_fire = False  # that try goes on under fire
        self._ledge_narrowed = False  # this try narrowed the tap guard
        self._ledge_health: dict = {}
        self._ledge_failed: list = []  # (point, dash move) already pressed
        self._ledge_pressed = -math.inf  # game time of the last of them, until it worked
        self._ledge_tries = 0
        self._ledge_exits = 0

    def _restore_ledge_guard(self) -> None:
        if self._ledge_narrowed:
            self.bank_pulse_guard = self._full_bank_guard
        self._ledge_narrowed = False

    def _end_ledge_try(self) -> None:
        self._restore_ledge_guard()
        self._ledge_try = self._ledge_still = self._ledge_near = None
        self._ledge_fire = False

    def _leave_ledge(self, obs, position, movement, button):
        """Get off ground that the guards let no walk leave (handoff 179).

        A dodge can carry him over an obstacle on to a closed ledge, where he
        stands, or paces if one full step fits. After a real stall there, tap
        to the nearest pose with a certified way off and take it. The tries
        are bounded: once they are spent he behaves as before.
        """
        visit, now = _room_visit(obs), self._game_now
        if self._ledge_room != visit:
            self._end_ledge_try()
            self._clear_ledge()
            self._ledge_room = visit
        if (now <= self._ledge_pressed + _LEDGE_DASH_SECONDS
                and math.dist(position, self._ledge_failed[-1][0]) > _LEDGE_WIDTH):
            # That dash worked: it may be used again, and costs no try.
            self._ledge_pressed = -math.inf
            self._ledge_exits += 1
            if self._ledge_exits <= _LEDGE_EXITS:
                self._ledge_failed.pop()
                self._ledge_tries -= 1
        view = self._lava_view
        still, near = self._ledge_still, self._ledge_near
        if (not (visit[0] or "").startswith("B_") or not (obs.get("room") or {}).get("combat") or obs.get("screens")
                or view is None or view.grid is None or not view.grid.lava_ids or self._full_bank_guard is None
                or button != IDLE or not any(self._hittable_enemy(enemy) for enemy in obs.get("enemies") or ())):
            self._end_ledge_try()
            if button == DASH:
                # A dodge into the wall leaves him where he was. One that
                # carries him off restarts both waits by the distance.
                self._ledge_still, self._ledge_near = still, near
            return movement, button
        health = {enemy.get("id"): self._toughness(enemy) for enemy in obs.get("enemies") or ()}
        hurt = any(None not in (new, old) and new < old for ident, before in self._ledge_health.items()
                   if ident in health for new, old in zip(health[ident], before))
        self._ledge_health = health
        if self._ledge_try is not None and (hurt or now > self._ledge_try):
            self._end_ledge_try()  # a hurt enemy means the fight goes on
        if movement or self._ledge_still is None or math.dist(position, self._ledge_still[0]) > _STALL_DISPLACEMENT:
            self._ledge_still = position, now
        if self._ledge_near is None or math.dist(position, self._ledge_near[0]) > _LEDGE_WIDTH:
            self._ledge_near = position, now
        stuck = (now - self._ledge_still[1] >= _LEDGE_WAIT_SECONDS
                 or now - self._ledge_near[1] >= _LEDGE_PACE_SECONDS)
        if self._ledge_try is None and (self._ledge_tries >= _LEDGE_TRIES or not stuck):
            return movement, button
        approach = self._combat_approach
        # Shooters across the lava always have a shot or a windup drawn, and
        # he would stand there until he died (live109, B_Combat05).
        still = now - self._ledge_still[1]
        fire = (self._ledge_fire or still >= _LEDGE_FIRE_SECONDS
                or now - self._ledge_near[1] >= _LEDGE_FIRE_LIMIT)
        if (self._drawn_stuck_threat(obs, position, fire=not fire)
                or approach.escalation_holding or approach._island_pending or self._dash_wait
                or self._previous_button == DASH):
            self._restore_ledge_guard()  # the narrow check is for this try's own taps only
            return movement, button
        zones, _ = planner.combat_zones(obs)
        search = partial(view.ledge_exit, position, self.config.dash_distance, zones=zones,
                         hop_zones=lava_escape_zones(obs), avoid=self._ledge_failed)

        def clear(point, move, near, far):
            """Not into a lunge or a Crusher's blast, nor, for a while, into a shot."""
            return ((self._stall_windup is None or self._stall_windup.clearance(near, far) >= 1)
                    and self._touchdown_step_safe(point, move, DASH)
                    and (still >= _LEDGE_FIRE_LIMIT
                         or all(zone.clearance(near, far) >= 1 for zone in self._lava_ranged)))

        way = search(clear=clear)
        if way is None and search() is None:
            # No way off, or open ground, where another rule holds him.
            # Look again after another wait.
            self._end_ledge_try()
            return movement, button
        taps, dash = way or ((), 0)
        after = view.end(position, taps[0], navigation.BANK_TAP) if taps else position
        if way is None or still < _LEDGE_FIRE_LIMIT and any(
                zone.clearance(position, after) < min(1.0, zone.clearance(position, position))
                for zone in self._lava_ranged):
            # Something is where he would land or tap to. It is soon gone, so
            # this wait costs no try.
            self._restore_ledge_guard()
            if self._ledge_try is not None:
                self._ledge_try = now + _LEDGE_TRY_SECONDS
            return movement, button
        if self._ledge_try is None:
            self._ledge_tries += 1
            self._ledge_try = now + _LEDGE_TRY_SECONDS
        self._ledge_fire |= fire
        if taps:
            # A 35 ms tap: the navigator checks it again at the input pose.
            if self.bank_pulse_guard > navigation.NARROW_BANK_GUARD:
                self.bank_pulse_guard, self._ledge_narrowed = navigation.NARROW_BANK_GUARD, True
            self._following_approach = self.approach_pulse = approach.short_bank_pulse = True
            self.reflex_movement = False
            return taps[0], IDLE
        self._end_ledge_try()
        self._ledge_failed.append((position, dash))
        self._ledge_pressed = now
        self.reflex_movement = True
        self.approach_pulse = approach.short_bank_pulse = False
        return dash, DASH

    def _clear_stuck_route(self) -> None:
        """Drop remembered failures that keep the hero from trying again.

        Left in place, because clearing them would drop a guard or a shot
        that is still the right action: the certified trap exit (`_exit`),
        the lava-contact timer and exit heading, the narrow-bank idle counter
        (handoff 112), and `_crush_no_search` (zeroing it postpones the only
        cast left once the searches are spent). Island search budgets stay
        spent, as they do on a retry. The navigator drops only its detour.
        """
        self._stall_origin = None
        self._stall_headings.clear()
        self._motion_trail.clear()
        self._escape_heading = 0
        self._failed_moves.clear()
        self._ranged_stall_origins.clear()
        self._ranged_stall_times.clear()
        self._unknown_terrain_failures.clear()
        self._walk_cue = None
        self._lava_unreachable.clear()
        self._lava_target_context = None
        self._approach_progress = None
        self._approach_retry_target = None
        self._crusher_retry_visit = None
        self._crusher_retry_after.clear()
        self._reset_skirt()
        self._adjacent_turn_blocked.clear()
        self._adjacent_fuse_trail.clear()
        self._combat_approach = self._combat_approach.fresh_attempt()
        self._following_approach = False
        self._island_idle_decisions = 0
        self._island_route_gain = 0.0
        self._island_recovery_visit = None

    def _restart_stuck(self, obs, enemies) -> None:
        self._stuck_since = self._stuck_seen = self._game_now
        self._stuck_hp = (obs.get("hero") or {}).get("hp")
        self._stuck_toughness = {enemy.get("id"): self._toughness(enemy) for enemy in enemies}

    def _observe_stuck(self, obs, position) -> None:
        """After a long still stand with a hittable enemy and no drawn threat,
        forget the failed route. The same stand in live080 lasted 154 s."""
        self.stuck_recovery = False
        room = obs.get("room") or {}
        enemies = [enemy for enemy in obs.get("enemies") or () if self._hittable_enemy(enemy)]
        approach = self._combat_approach
        # A search in hand ends by itself. Route legs do not: when every step
        # is vetoed later, nothing retires them (live078, 195 s on one leg).
        searching = approach.escalation_holding or approach._island_pending
        if position is None or not room.get("combat") or obs.get("screens") or not enemies or searching:
            self._stuck_anchor = None
            return
        if self._stuck_anchor is None or math.dist(position, self._stuck_anchor) > _STALL_DISPLACEMENT:
            self._stuck_anchor = position
            self._restart_stuck(obs, enemies)
            return
        waited = self._game_now - self._stuck_seen
        self._stuck_seen = self._game_now
        if self._drawn_stuck_threat(obs, position):
            # Pause the clock. Restarting it would let one far windup every
            # few seconds hold off recovery for good.
            self._stuck_since += waited
            return
        hero_hp = (obs.get("hero") or {}).get("hp")
        hurt = hero_hp is not None and self._stuck_hp is not None and hero_hp < self._stuck_hp - 1e-6
        current = {enemy.get("id"): self._toughness(enemy) for enemy in enemies}
        dealt = False
        for ident, old in self._stuck_toughness.items():
            now = current.get(ident)
            # Gone, or a bar that reached 0: the fight moved on.
            if now is None or (old[0] is not None and now[0] is not None and now[0] <= 0):
                dealt = True
                break
            if any(None not in (left, right) and left < right for left, right in zip(now, old)):
                dealt = True
                break
        if hurt or dealt:
            self._restart_stuck(obs, enemies)
            return
        if (self._game_now - self._stuck_since < _STUCK_RECOVERY_SECONDS
                or self._game_now < self._stuck_clear_until):
            return
        self._clear_stuck_route()
        self.stuck_recovery = True
        self._restart_stuck(obs, enemies)
        self._stuck_clear_until = self._game_now + _STUCK_RECOVERY_SECONDS

    def _recover_movement(self, obs, position, movement, button, aim, check_walk):
        if self._leaving_lava or self._emergency_move or self._stall_windup is not None:
            return movement, button
        if (self._damage_dash and button == DASH and movement and movement not in self._stall_headings
                and self._dash_clears_pits(obs, position, movement)):
            # A close hit's escape dash already passed _pick_dash's landing,
            # trap and fuse checks; walking instead leaves the hero in reach
            # (Codex review of f2eeedb). _pick_dash does not check mapped
            # pits, so a dash into one falls through to the checked walk
            # (Codex review of 6697086).
            return movement, button
        if self._crossing and movement and (button == DASH or movement not in self._stall_headings):
            return movement, button  # the crossing of a pit has checked its walk and its landing on the map
        if self._ranged_walk and movement and (button == DASH or movement not in self._stall_headings):
            # The ranged reflex can accept a small clearance trade-off which
            # the stricter check for substitute walks would reject.
            return movement, button
        if button in (CAST, SPECIAL) or (button == ATTACK and not self._ranged_walk):
            return 0, button
        _, grid, (aligned, mirror) = self._combat_approach.terrain_view(obs)
        start = planner.transform(position, mirror)
        zones, _ = planner.combat_zones(obs)
        reference = movement or aim + 1
        # A dodge prefers its original side. A stalled approach first tries
        # moving across the failed route.
        turns = (0, 1, -1, 2, -2, 3, -3, 4) if self.reflex_movement else (2, -2, 1, -1, 0, 3, -3, 4)
        choices = [self._escape_heading, *((reference - 1 + turn) % AIM_SECTORS + 1 for turn in turns)]
        view = self._lava_view
        bank = (view is not None and view.grid is not None and view.grid.lava_ids
                and not view.intervals(position, position))
        retry_walk = 0
        for move in choices:
            if not move or (check_walk is not None and not check_walk(move)):
                continue
            end = LavaView.end(position, move, COMBAT_GUARD_STEP)
            if bank and not view.walk_clear(position, view.end(position, move, navigation.COMBAT_WALK_STEP), end):
                continue
            if view is not None and view.intervals(position, end):
                continue
            if aligned and not grid.terrain_step_clear(start, planner.transform(end, mirror)):
                continue
            if not planner.RoomGrid.zones_clear(position, end, zones, escape=True, tight=True):
                continue
            if move in self._stall_headings:
                retry_walk = retry_walk or move
                continue
            self._escape_heading = move
            self.approach_pulse = True  # the Navigator may veto this checked walk
            return move, IDLE if button == DASH else button
        # When the bank leaves no untried walking heading, check whether a
        # dash can escape it before waiting for the blocked headings to expire.
        if (bank and self._protective_dash_ready and self._previous_button != DASH
                and button == IDLE and not self._ranged_walk and not self._asphodel_zones):
            distance = self.config.dash_distance
            for move in choices[1:]:
                _, far = view.landing_span(position, move, distance)
                if (view.dash_clear(position, move, distance)
                        and planner.RoomGrid.zones_clear(position, far, zones, escape=True, tight=True)):
                    return move, DASH
        # On a dry bank the cooldown may exclude the only safe walk. Keep
        # probing it while the dash recharges or until the hero changes pose.
        self._escape_heading = 0
        if bank and retry_walk and not self._ranged_walk:
            self.approach_pulse = True
            return retry_walk, IDLE if button == DASH else button
        # Keep the ranged reflex available even if every alternative fails.
        if self._ranged_walk:
            return movement, button
        # Rooms with lava have their own way off closed ground (`_leave_ledge`).
        if aligned and view is None and button in (IDLE, DASH) and not any(
                grid.terrain_step_clear(start, planner.transform(LavaView.end(position, move, COMBAT_GUARD_STEP), mirror))
                for move in range(1, AIM_SECTORS + 1)) and (
                move := self._leave_wedge(obs, position, grid, mirror, zones, check_walk, choices[1:])):
            self._escape_heading = move
            self.approach_pulse = False
            return move, IDLE
        # A shorter step is not used here. A 35 ms pulse travels a median of
        # 18 units and about 1% go past 54, so the only north step out of the
        # live080 notch (clear at 50, into the plate at 105) cannot be
        # certified. Holding the key for a whole decision walks even further.
        return 0, IDLE if button == DASH else button

    def _leave_wedge(self, obs, position, grid, mirror, zones, check_walk, choices):
        """A heading out of a slot narrower than the map lets anyone stand in.

        He slid into it, so the way he came is open, but the map refuses every
        step there (live110, A_Combat08B: 105 s under fire). Walls only stop
        or turn a walk, so the map's walls are left out here. Pits, traps and
        shots are not. Headings that did not get him out of this slot come
        last, oldest first: the stall memory alone forgets the first ones
        before he has tried the rest.
        """
        visit = _room_visit(obs)
        slot, failed = self._wedge_failed
        if slot is None or slot[0] != visit or math.dist(slot[1], position) > planner.HERO_RADIUS:
            slot, failed = (visit, position), {}
        failed.update(self._stall_headings)
        self._wedge_failed = slot, failed
        floor = next((pose for room, pose in reversed(self._floor_trail) if room == visit and grid.terrain_step_clear(
            planner.transform(pose, mirror), planner.transform(pose, mirror))), None)
        if floor is not None:
            back = floor[0] - position[0], floor[1] - position[1]
            choices = sorted(range(1, AIM_SECTORS + 1), key=lambda move: -(
                back[0] * combat_direction(move - 1)[0] + back[1] * combat_direction(move - 1)[1]))
        for move in sorted(choices, key=lambda move: failed.get(move, 0)):
            end = LavaView.end(position, move, COMBAT_GUARD_STEP)
            if ((check_walk is None or check_walk(move)) and not self._enters_shot(position, move)
                    and self._dash_clears_pits(obs, position, move, reach=COMBAT_GUARD_STEP)
                    and planner.RoomGrid.zones_clear(position, end, zones, escape=True, tight=True)):
                return move
        return 0

    @property
    def _protective_dash_ready(self) -> bool:
        return not self._dash_kept and self._dash_recharged

    @property
    def _dash_recharged(self) -> bool:
        # Outside B_Boss01, a routed approach still counts decisions so it
        # cannot spend a newly recharged dash ahead of the next reflex.
        return not self._weave_lock_left and (
            not self._dash_wait or (self._dash_at is not None
                                    and self._game_now - self._dash_at >= _DASH_RECHARGE - 1e-6))

    @property
    def _weave_lock_left(self) -> float:
        """Seconds for which the special that just fired still roots him, or 0.

        Nothing he presses counts until then. A charge that has not fired
        doesn't: letting go of it frees him at once."""
        since = self._game_now - self._weave_at + 1e-9
        return _WEAVE_SWING - since if self.nova_weave and _WEAVE_FIRED <= since < _WEAVE_SWING else 0.0

    def act(self, raw_obs: dict) -> np.ndarray:
        """Choose [movement, button, aim] from the env's visible raw_obs."""
        self.cast_aim = self._opening_bearing = None
        self._swing_before = self._attack_cooldown, self._swing_at
        self._rail_proposed_attack = False
        self.wading = 0
        # A narrow fallback pulse is local to that decision. An ordinary
        # route found now uses its own guard again.
        if self._lava_bank_saved_guard is not None:
            self.bank_pulse_guard, self._lava_bank_saved_guard = self._lava_bank_saved_guard, None
        hero = raw_obs.get("hero", {})
        hud = visible_hud(raw_obs)
        hp = hud.get("hp")
        lost_hp = hp is not None and self._previous_hp is not None and hp < self._previous_hp
        if lost_hp:
            self._damage_steps = self.config.recent_damage_steps
        if lost_hp or self._previous_button == DASH:
            self._lava_bank_tap = 0
            self._lava_bank_taps.clear()
            self._lava_bank_plan.stop_taps()
        if self._previous_button != IDLE:
            self._held_until = self._game_now + _HELD_SECONDS
        self._previous_hp = hp
        self._cast_reach, self._crush_shot = self.config.cast_max, False
        if "traits" in hud:
            self._piercing_wave = any(trait.get("name") == "SwordThrustWaveTrait" for trait in hud["traits"])
            self._chills = any((trait.get("name") or "").startswith("Demeter") for trait in hud["traits"])
            self._marks_chilled = chilled(hud["traits"])
            self._marks_unknown = unmeasured_slow(hud["traits"])
            self._chilling_blows = any(trait.get("name") == "DemeterWeaponTrait" for trait in hud["traits"])
            # Visible boon tray. Absent traits leave the base stone's range.
            if any(trait.get("name") == "AphroditeRangedTrait" for trait in hud["traits"]):
                self._cast_reach, self._crush_shot = min(self.config.cast_max, self.config.crush_cast_max), True

        room = (raw_obs.get("room") or {}).get("name") or ""
        if (room.startswith(_ASPHODEL_SKIRMISHES) and self._frame_room == _room_visit(raw_obs)
                and self._spawn_walks is not None and self._previous_move):
            self._spawn_heading = self._previous_move
            self._spawn_heading_until = self._game_now + _SPAWN_REVERSE_SECONDS
        position = unit_position(hero)
        # Before the pose clock and every reflex: nothing below may read an
        # attack cue of an enemy the player cannot see (AGENTS.md rule 5).
        elapsed = raw_obs.get("elapsed_frames")
        raw_obs = self._cue_view.apply(
            raw_obs, elapsed * self.frame_seconds if type(elapsed) is int and elapsed > 0 else 0.0)
        bars = boss_bars(raw_obs)  # drawn all the time, also of a boss out of the picture
        # Nor the place of an enemy out of the picture: from here on it is where he last saw it.
        raw_obs = self._last_seen.apply(
            raw_obs, elapsed * self.frame_seconds if type(elapsed) is int and elapsed >= 0 else _DECISION_GAME_SECONDS,
            self._combat_approach.terrain_view)
        self._cue_view.lost = self._last_seen.lost
        self.known_enemies = raw_obs.get("enemies")
        self._follow_search()
        self._observe_frame(raw_obs)
        if room == tiny_vermin.ROOM:
            vermin = next((enemy for enemy in raw_obs.get("enemies") or ()
                           if enemy.get("name") == tiny_vermin.ENEMY and not enemy.get("lastSeen")
                           and self._cue_view.drawn(unit_position(enemy))), None)
            self._vermin.observe(self._game_now, position, vermin)
        if room == assassin.ROOM:
            self._watch_assassin(raw_obs, position)
        self._hydra_dart_dodge = False
        if position is not None and room.startswith("B_Boss"):
            if not self._hero_trail or self._hero_trail[-1][0] < self._game_now:
                self._hero_trail.append((self._game_now, position))
            for enemy in raw_obs.get("enemies") or ():
                if enemy.get("name") == _HYDRA_SUMMONER and enemy.get("id") is not None:
                    self._note_hydra_boulder(position, enemy)
        self._watch_over_pits(raw_obs, position)
        self._stones.observe(self._frame_room, self._game_now, hud.get("castAmmo"),
                             raw_obs.get("pickups"), self._cue_view.drawn)
        self._observe_casts(raw_obs, hud.get("castAmmo"))
        if self.config.use_call:
            self._observe_call(raw_obs, hud, bars)
        if room == "B_Boss01" and self._protective_dash_ready:
            self._dash_wait = 0
        if self._magma_room != self._frame_room:
            self._magma_room = self._frame_room
            self._magma_pools.clear()
        self._magma_pools = {point: expiry for point, expiry in self._magma_pools.items()
                             if expiry > self._game_now}
        for landing in raw_obs.get("magmaLandings") or ():
            point = unit_position(landing)
            age = landing.get("age", 0)
            if point is not None and all(math.isfinite(axis) for axis in point) and 0 <= age < 8:
                self._magma_pools[point] = self._game_now + 8.0 - age
        # Before the petrify return: a shadow drawn while the hero is stone
        # must still be remembered for the first mobile decisions (review).
        self._observe_touchdowns(raw_obs)
        for trap in raw_obs.get("traps") or ():
            if (isinstance(trap, dict) and trap.get("id") is not None
                    and (trap.get("windup") or {}).get("name") == _PHALANX_POSE):
                self._phalanx_posed[trap["id"]] = self._game_now
        self._game_place = position
        self._petrify_shots.observe(_room_visit(raw_obs), self._game_now, position, raw_obs.get("enemies"),
                                    raw_obs.get("view"))
        if position is not None:
            beams = self.estimate_brimstone(raw_obs, position)  # each decision: it follows them step by step
            self._in_beam = any(_brimstone_hits(beam, position) for beam in beams)
            here, before = (_room_visit(raw_obs), hp), self._brim_hp
            if (hp is not None and before[1] is not None and here[0] == before[0]
                    and 0 < before[1] - hp <= _BRIMSTONE_TICK and room.startswith("A_") and not hero.get("lava")):
                # Before the bridge's first picture a row may be of a crystal he has never seen.
                known = [enemy for enemy in raw_obs.get("enemies") or ()
                         if self._cue_view.pictured or not self._cue_view.lost_sight(enemy.get("id"))]
                self._brimstones.burnt(self._game_now, position, known, any(
                    beam[4] >= _BRIMSTONE_WARM and _path_hits(
                        lambda point, beam=beam: _brimstone_line_distance(beam, point) <= _BRIMSTONE_HALF,
                        self._brimstones.came_from, position) for beam in beams))
            self._brim_hp = here
            if self._in_styx():
                # Before the bridge's first picture a row may be of a crystal he has never seen.
                self._fans.observe(_room_visit(raw_obs), self._game_now, position,
                                   raw_obs.get("enemies") if self._cue_view.pictured else (),
                                   self._cue_view.lost_sight, lambda place: self._fell(place, _FAN_DRIFT),
                                   self._cue_view.drawn)
        if hero.get("petrified"):
            self._lava_bank_tap = 0
            self._lava_bank_taps.clear()
            self._lava_bank_plan.stop_taps()
            return self._break_petrify(raw_obs, hero, position)
        self._observe_spawner_pursuit(raw_obs, position)
        self._observe_island_progress(raw_obs, position)
        self._observe_motion(raw_obs, position)
        self._observe_wedge(raw_obs, position)
        # Not in Hades' room: a dash for a leap (10 HP) is missing for his spin (40),
        # and costs as much as it saves (model of handoff 286).
        if room.startswith("C_") and position is not None:
            self._observe_longspears(raw_obs)
        if position is not None:
            # Like the motion stall headings, the ranged stall memory expires
            # one terrain guard step from the failed input, or with time.
            # Failures on unknown terrain only expire by distance: they have
            # a retry of their own (`retry_unknown_terrain`, handoff 094).
            expired = [move for move, origin in self._ranged_stall_origins.items()
                       if math.dist(position, origin) >= COMBAT_GUARD_STEP
                       or (move not in self._unknown_terrain_failures
                           and self._game_now - self._ranged_stall_times[move] >= _RANGED_STALL_SECONDS)]
            for move in expired:
                self._failed_moves.discard(move)
                del self._ranged_stall_origins[move], self._ranged_stall_times[move]
        self._observe_sidestep(position)
        recovering = self._dash_rests()
        if (self._adjacent_room != _room_visit(raw_obs) or position is None
                or self._previous_position is None
                or math.dist(position, self._previous_position) >= _STALL_DISPLACEMENT):
            self._adjacent_turn_blocked.clear()
        elif (self.infer_stalls and not recovering and self._adjacent_turn_move
              and self._adjacent_turn_move == self._previous_move):
            self._adjacent_turn_blocked.add(self._adjacent_turn_move)
        self._adjacent_turn_move = 0
        self.reflex_movement = self._crossing = False
        self._far_move = 0
        self._pool_step = self._pool_walk = None
        if self._pit_counted and self._previous_button != DASH:
            self._pit_steps -= 1  # something held the dash back: it says nothing about the way over
        self._pit_dash, self._pit_counted = 0, False
        self.escape_reason = None
        self._strafed = False
        self._beam_fire_escape = self._brimstone_escape = self._ranged_walk = False
        self._following_approach = False
        self._island_repositioning = False
        self._lava_failed_target = None
        self._previous_approach_pulse = self.approach_pulse and bool(self._previous_move)
        self._opening_cast = self._cast_meant = None
        self.approach_pulse = False
        self._bow_walk_score = self._bow_dash_score = None
        self._bow_dash_eligible, self._bow_stride = False, 0
        self._launch_dash = None
        self._ranged_walk_check = self._spilt_walk = None
        self._ranged_magma_check = None
        # The stall check in _evade_ranged runs after this reset, so keep the
        # terrain state of the decision whose input it judges.
        self._previous_terrain_unknown = self._ranged_terrain_unknown
        self._ranged_terrain_unknown = False
        self._splitter_only_guard = False
        self._gap_veto = None
        self._lava_view = None
        self._spawn_walks = None
        self._hold_spawn_position = False
        self._guard_lava_reentry = False
        self.spawn_wait_ranged_clear = None
        self._lava_ranged = ()
        self._dash_kept = False
        self._wave_lanes = []  # rebuilt from the remembered shots by _observe_waves
        self._leaving_lava = self._emergency_move = False
        self._stall_windup = None
        self._damage_dash = False
        self._under_lightning = False
        self._lightning_drawn = False
        self._lightning_zones = []
        self._lightning_urgent = []
        self._alecto_close_escape = self._alecto_saw_cast_fallback = False
        self._tisiphone_exposed = False
        self._dash_landing_preference = None
        if position is not None and (self._magma_pools or room.startswith("B_")
                                     or any(planner.visible_lava(raw_obs))):
            _, grid, (aligned, mirror) = self._combat_approach.terrain_view(raw_obs)
            self._lava_view = LavaView(raw_obs, grid if aligned else None, mirror, magma=self._magma_pools)
            self._on_bank(position)
        self._narrow_stuck_bank(raw_obs, position)
        self._sword_opening = None
        self._vermin_dash = None
        self._bull_answer = None
        self._see_god_marks(raw_obs, position)
        movement, button, aim = chosen_action = self._choose(raw_obs, hero, hud, position)
        planned_pulse = (movement, button) if self._following_approach and self.approach_pulse else None
        search_hold = self._following_approach and self._combat_approach.escalation_holding
        if not self._adjacent_turn_move:
            self._adjacent_fuse_move = 0
        if not self._following_approach:
            self._combat_approach.pause()
        self._orbited = False
        if self._walk_cue is not None and not self.reflex_movement and self._walk_cue[0] == "beam fire":
            self._walk_cue = None
        checked_move = movement
        check_walk = self._ranged_walk_check
        if self._call_protected:
            self._beam_left = max(0, self._beam_left - 1)
        elif self._beam_left > 0 and not self._leaving_lava:
            orbit_state = self._orbit_move, self._strafe_side, self.reflex_movement
            movement = self._circle_beam_source(movement, button, raw_obs, position)
            if movement != checked_move and (check_walk is not None and not check_walk(movement)
                                             or self._enters_shot(position, movement)):
                movement = checked_move
                self._orbit_move, self._strafe_side, self.reflex_movement = orbit_state
                self._orbited = False
        if button != DASH:
            chosen = movement
            if (search_hold or self._leaving_lava or self._beam_fire_escape or self._brimstone_escape
                    or (self._ranged_walk and movement) or self.approach_pulse):
                self._skirt_trail.clear()
            else:
                movement = self._keep_off_traps(movement, position, raw_obs)
                if movement != chosen and check_walk is not None and not check_walk(movement):
                    movement = chosen
                    self._reset_skirt()
            if self._strafe_move and chosen == self._strafe_move:
                self._strafe_move = movement  # the wall check compares the move actually sent (review)
            if self._orbited:
                self._orbit_move = movement  # likewise for the orbit round Meg (review)
        contact_active = (self._guard_lava_reentry and self._recent_lava_contact is not None
                          and self._game_now < self._recent_lava_contact[1])
        contact_blocked = False
        if contact_active:
            gap_veto = self._gap_veto
            self._gap_veto = lambda move: (
                (gap_veto is None or gap_veto(move)) and self._lava_contact_clear(raw_obs, position, move)
            )
            contact_blocked = button != DASH and not self._lava_contact_clear(raw_obs, position, movement)
        if self._lava_view is not None and not self._leaving_lava and not self._brimstone_escape:
            movement, button = self._guard_lava(raw_obs, position, movement, button, aim, check_walk)
        stall_recovery = None
        splitter_hold = self._splitter_only_guard and not movement and not self.reflex_movement
        if (self._stall_origin is not None and not (
                splitter_hold or search_hold or self._island_repositioning or self._brimstone_escape)
                and self._spawn_walks is None):
            recovery_walk = check_walk
            if contact_active:
                # Rank only walks that clear the recent contact. Dashes use
                # their own landing checks inside recovery.
                recovery_walk = lambda move: (
                    (check_walk is None or check_walk(move)) and self._lava_contact_clear(raw_obs, position, move)
                )
            movement, button = self._recover_movement(raw_obs, position, movement, button, aim, recovery_walk)
            if not self.reflex_movement and self._stall_windup is None:
                stall_recovery = movement, button
            self.reflex_movement = True  # keep the vetted recovery heading through the wrappers
        if self._spawn_walks is not None and not self._brimstone_escape:
            if contact_active:
                self._spawn_walks = [move for move in self._spawn_walks
                                     if self._lava_contact_clear(raw_obs, position, move)]
                self._hold_spawn_position |= not self._spawn_walks
            if movement not in self._spawn_walks:
                movement = next(iter(self._spawn_walks), 0)
                self._exit.clear()
                self._reset_skirt()
            # Retain an intentional reversal hold through Unstick and the
            # navigator. Moving spawn waits still use input-time safety checks.
            self.reflex_movement = self._hold_spawn_position
        if contact_active and button != DASH and not self._brimstone_escape:
            if not self._lava_contact_clear(raw_obs, position, movement):
                # The stall recovery can pick a new heading after the guard.
                contact_blocked = True
                movement = 0
                self.approach_pulse = False
            if not movement and contact_blocked:
                self.reflex_movement = True
                if button == ATTACK and not self._standing_swing_clear(raw_obs, aim):
                    button = IDLE
        if (movement and self._alecto_close_escape or self._tisiphone_exposed) and button in (ATTACK, SPECIAL):
            # An attack can root Zagreus even with movement held.
            button = IDLE
        # Terrain and recovery can stop a moving cast after the saw fallback.
        if self._alecto_saw_cast_fallback and not movement and button == CAST:
            button = IDLE
        if button == ATTACK and self._attack_blocked_by_hazard(position):
            button = IDLE
        if room == _WITCHES_CIRCLE and position is not None and not contact_blocked:
            movement = self._circle_step(raw_obs, position, movement, button, check_walk)
        # Before the guards below, so that each of them has the last word.
        off_spears = False
        bow_action = None
        if self._call_protected and room.startswith("C_") and position is not None:
            # Nothing here can hurt him now, but their clocks must be right
            # for the first decision after the shield.
            self._arrow_lines = self._bow_lines(raw_obs, position, 0.0)
            self._theseus_lines(raw_obs, position, 0.0)
            self._observe_splitters(raw_obs, position)
        elif room.startswith("C_") and position is not None:
            planned = movement, button
            movement, button = self._cross_bow_lines(raw_obs, position, movement, button, check_walk)
            if self._bow_dash_eligible:
                bow_action = movement, button
            if (self._bull_near and button in (ATTACK, SPECIAL, CAST)
                    and self._bull_pair is not None and self._bull_pair.left <= _BULL_FIGHTS):
                button = IDLE  # it would hold him in the swing's way
            if self._rush_near and (button in (SPECIAL, CAST) or button == ATTACK and not rail.held(hero)):
                button = IDLE  # the same for the charge and the pair's throw; the rail's shots hold nobody
            movement, button = self._dash_through_spears(raw_obs, position, movement, button)
            movement, button = self._keep_off_spears(raw_obs, position, movement, button, check_walk)
            off_spears = (movement, button) != planned or self._bow_steps[1] is not None
        if (self.elysium_splitter_steps and room.startswith("C_") and position is not None
                and not self._call_protected):
            movement, button = self._dash_out_of_burst(raw_obs, position, movement, button)
            movement, button = self._splitshot_step(raw_obs, position, movement, button, check_walk)
        if room.startswith("C_") and position is not None:
            movement, button, aim = self._flame_wheel_guard(
                raw_obs, position, (movement, button, aim),
                recovering_stall=not off_spears and stall_recovery == (movement, button))
        if position is not None:
            movement, button = self._leave_ledge(raw_obs, position, movement, button)
        if not self._call_protected:
            movement, button = self._dodge_petrify(raw_obs, position, movement, button, check_walk)
            button = self._hold_for_petrify_dash(button)
            movement, button = self._guard_touchdowns(raw_obs, position, movement, button)
            movement, button = self._guard_hydra_boulder(raw_obs, position, movement, button, check_walk)
        if bow_action == (movement, button):
            dash = self._dash_across_bow(raw_obs, position, movement, button, check_walk)
            if dash:
                movement, button, off_spears = dash, DASH, True
                self._launch_dash = dash
                self._bow_move, self._bow_steps = 0, (0, None)
                self._skirt_trail.clear()
                self._combat_approach.interrupt()
                self.approach_pulse = self._following_approach = False
        # Unstick and the navigator must not turn a step off the spears back.
        self.reflex_movement |= off_spears
        self._call_danger |= off_spears
        # A Bloodstone can replace only the ordinary action that made it
        # through the escape and terrain guards. Its own short step is checked too.
        if (self._stone_context is not None and (movement, button, aim) == chosen_action
                and not (self._orbited or off_spears or self._spawn_walks is not None)):
            fetch = self._fetch_stone(raw_obs, hero, hud, position, chosen_action, *self._stone_context)
            if fetch is not None:
                movement, button, aim = fetch
                self._combat_approach.pause()
                self._opening_cast = None
                check_walk = self._ranged_walk_check
        walk = button
        if not off_spears:  # a cast would root him on the line he is crossing
            movement, button, aim = self._cast_on_approach(movement, button, aim)
        opening_cast = walk == IDLE and button == CAST
        pots = (self._break_pots(raw_obs, position)
                if not self._leaving_lava and (
                    button == IDLE and (movement or stall_recovery is not None)
                    or self._held_in_beam and button in (IDLE, CAST, SPECIAL)) else None)
        if pots is not None:
            # Whatever the walk was for, it does not happen: a beam's dodge too.
            movement, button, aim = pots
            self.reflex_movement = True
            self.approach_pulse = self._following_approach = False
            self._spawn_walks = None
            self._combat_approach.interrupt()
            self._skirt_trail.clear()
        # A walk to the enemy is steered like a reflex too, but it is no dodge.
        dodging = self.reflex_movement and not self._following_approach
        # Keep the check for Unstick's cached escape when the base policy holds.
        self._ranged_walk_check = check_walk if not movement and not self.reflex_movement else None
        # Unstick and the live navigator must retain the checked action.
        self.ranged_guard_only = (
            check_walk is not None and not self._ranged_terrain_unknown and not self.reflex_movement
            and bool(movement) and not self.short_bank_pulse
        )
        # Navigation can recheck ranged and lava contact clearance at the latest pose.
        self.guarded_spawn_wait = (
            self._spawn_walks is not None and (check_walk is not None or contact_active or bool(self._shot_zones))
            and not self._hold_spawn_position
        )
        if self.guarded_spawn_wait and contact_active:
            ranged_clear = self.spawn_wait_ranged_clear
            self.spawn_wait_ranged_clear = lambda origin, move: (
                (ranged_clear is None or ranged_clear(origin, move))
                and self._lava_contact_clear(raw_obs, origin, move)
            )
        if self.guarded_spawn_wait and self._shot_zones:
            others_clear = self.spawn_wait_ranged_clear
            self.spawn_wait_ranged_clear = lambda origin, move: (
                (others_clear is None or others_clear(origin, move)) and not self._enters_shot(origin, move))
        if not self.guarded_spawn_wait:
            self.spawn_wait_ranged_clear = None
        self.reflex_movement |= self.ranged_guard_only or self.guarded_spawn_wait
        if self._following_approach and not self._combat_approach.no_route:
            self._combat_approach.record_move(position, movement if (movement, button) == planned_pulse else 0)
        self._previous_position = position
        self._previous_move = int(movement)
        self._adjacent_room = _room_visit(raw_obs)
        if self._adjacent_fuse_key is not None and self._adjacent_fuse_key[0] != self._adjacent_room:
            self._adjacent_fuse_key = None
            self._adjacent_fuse_trail.clear()
        self._damage_steps = max(0, self._damage_steps - 1)

        # A held button emits one down event. Nova needs the hold to charge.
        # Insert a release between the other presses.
        # A special left held by the petrify escape must also come up first.
        continuing_sword = False
        before = self._swing_at, self._weave_at, self._special_wait, self._attack_cooldown
        if self.config.sword_combo:
            button, continuing_sword = self._sword_combo_button(movement, button, aim)
        rail_held = rail.held(hero)
        if rail_held and button == ATTACK:
            # The trigger stays down while there are rounds; letting go of the empty rail reloads it.
            continuing_sword = True
            if not self._rail.loaded(self._game_now, hud.get("gunAmmo")):
                button = IDLE
        if (button == self._previous_button and not continuing_sword
                and (button != SPECIAL or self._petrify_press or rail_held)):
            button = IDLE
        self._petrify_press = False
        # After every other hold, so a stall or a spawn wait cannot stand in
        # a Brimstone beam that is still drawn. Early returns from _choose
        # never reached the first check.
        if position is not None and not self._call_protected and self._brimstones.beams and pots is None:
            hazards = nearest_units(hero, [*raw_obs.get("traps", []), *raw_obs.get("breakables", [])])
            beam_fuses = _fuse_rows(hazards)
            movement, button, aim = self._off_brimstone(
                raw_obs, position, (movement, button, aim), beam_fuses)
        if position is not None and self._in_styx():
            self._feel_fan(raw_obs, hero, position)
            bombs = self._pest_bombs
            # Without the bridge's picture nobody can say that a ring is gone.
            shown = self._cue_view.box if picture(raw_obs.get("view")) else None
            bombs.observe(_room_visit(raw_obs), self._game_now,
                          lambda at: self._hero_position_at(at, position),
                          [(enemy.get("id"), unit_position(enemy), enemy.get("firedAgo"))
                           for enemy in raw_obs.get("enemies") or ()
                           if enemy.get("name") in THROWERS and unit_position(enemy) is not None
                           and not enemy.get("lastSeen")],
                          [(unit_position(row), row["age"]) for row in raw_obs.get("groundWarnings") or ()
                           if row.get("kind") == MARKER and unit_position(row) is not None],
                          lambda place: in_box(shown, place))
        if (position is not None and self._pit_dash and (movement, button) == (self._pit_dash, DASH)
                and self._fire_beyond_pit(raw_obs, position, movement)):
            movement, button, self._crossing, self.reflex_movement = 0, IDLE, False, False
        if (position is not None and self._pool_walk is not None and self._pool_step == (movement, button)
                and self._fire_beyond_pit(raw_obs, position, movement)):
            # The bombs and beams are known only now. He walks on instead, and out of them;
            # where he can not, the next looks let him fight.
            movement, button, self._crossing, self.reflex_movement = self._pool_walk, IDLE, False, False
            self._pool_step, self._pool_dash_rest = None, self._game_now + _POOL_DASH_REST
        if position is not None and not self._call_protected and self._in_styx() and self._fans.fans:
            movement, button = self._out_of_fans(raw_obs, position, movement, button)
        if position is not None and room == _STADIUM:
            self._wrath.observe(_room_visit(raw_obs), self._game_now, position, hud.get("hp"), next(
                (enemy for enemy in raw_obs.get("enemies") or () if enemy.get("name") == "Theseus"
                 and not enemy.get("lastSeen") and not self._cue_view.lost_sight(enemy.get("id"))), None),
                next((bar["hpFrac"] for bar in bars.values() if bar["name"] == "Theseus"), None))
            if not self._call_protected and self._wrath.live(self._game_now):
                meant = movement, button
                movement, button = self._out_of_marks(
                    raw_obs, position, movement, button, self._wrath, _WRATH_DASH, _WRATH_OVER, check_walk)
                dodging |= (movement, button) != meant  # no Call now
            elif (not self._call_protected and not off_spears and not self._throw_due
                  and not (self._bull_due or self._rush_near or self._spin_due)
                  and self._bull_answer != (movement, button)  # `bull_plan` chose this one and has heeded them
                  and self._marks is not None and self._marks.near):
                # In the way of something else he walks out of that one no slower,
                # and keeps the dash for it, as he does beside Asterius before a swing.
                marks, meant = self._marks, (movement, button)
                beset = self._bull_near or any(zone.clearance(position, position) < 1 for zone in self._stadium_zones)
                movement, button = self._out_of_marks(
                    raw_obs, position, movement, button, marks, SURE, SURE,
                    self._walk_off_the_pair(raw_obs, position, check_walk, movement if dodging else 0),
                    refused=len(marks.marks) + 1, ahead=1.5,
                    dash_clear=None if beset else self._dash_off_the_pair(raw_obs, position), may_dash=not beset)
                dodging |= (movement, button) != meant
        if position is not None and self._in_styx():
            bombs = self._pest_bombs
            if not self._call_protected and bombs.live(self._game_now):
                meant = movement, button
                # Another check than the one of the evasion refuses for reasons of its own.
                spills = self._spilt_walk[1:] if self._spilt_walk and self._spilt_walk[0] is check_walk else ()
                movement, button = self._out_of_marks(
                    raw_obs, position, movement, button, bombs, _BOMB_OVER, _BOMB_OVER, check_walk, _BOMB_EARLY,
                    refused=2, spills=spills, spilt=_BOMB_POISONED if hero.get("poisoned") else _BOMB_POISON)
                dodging |= (movement, button) != meant
        shielded = (self._dash_through and self._dash_at is not None
                    and 0 <= self._game_now - self._dash_at < _DASH_SHIELD - 1e-6)
        # Flurry Slash (on the trait tray) keeps swinging for up to 0.45 s after a
        # press and drops or delays a dash; without it a hold only costs swings.
        flurry_hold = (self._styx.hold_weapon and bool(self._frame_room)
                       and self._frame_room[0] == styx.HADES_ROOM
                       and any(isinstance(row, dict) and row.get("name") == "SwordTwoComboTrait"
                               for row in hud.get("traits") or ()))
        if self._vermin.wave is not None and position is not None and not hero.get("poisoned"):
            movement, button = self._keep_off_wave(position, movement, button, aim)
        if (shielded or flurry_hold or self._vermin.hold_weapon(self._game_now, position)) and button in (ATTACK, SPECIAL, CAST):
            button = IDLE
            self._sword_chain = None  # this swing is not taken
        if self.nova_weave and not rail_held:
            if button in (ATTACK, CAST, DASH) and button != self._previous_button and self._weave_lock_left:
                button = IDLE  # the special still locks him: this press would be lost
            if button == SPECIAL:
                if movement:
                    button = IDLE  # a guard moves him, and the charge would root him
                else:
                    self.reflex_movement = True  # Unstick's cached sidestep would move him
            if button == SPECIAL and self._previous_button != SPECIAL:
                self._weave_at, self._special_aim = self._game_now, aim
                self._attack_cooldown = 0  # the clock above paces the next swing, also at slow decisions
            elif button != SPECIAL and self._weaving and self._game_now - self._weave_at + 1e-9 < _WEAVE_FIRED:
                self._weave_at = -math.inf  # let go before it fired
            self._weaving = button == SPECIAL
            if button == ATTACK:
                self._swing_at = self._game_now
        elif button == SPECIAL and rail_held:
            self._special_hold = 0  # the bomb leaves when he lets go
        elif button == SPECIAL:
            if self._previous_button != SPECIAL:
                self._special_hold = _NOVA_HOLD
                self._special_aim = aim
                self._special_wait = SPECIAL_HISTORY_STEPS
            self._special_hold -= 1
        else:
            self._special_hold = 0
        self._special_wait = max(0, self._special_wait - 1)
        # Last, so that every dodge, dash, held special and running combo goes
        # first (a rescue behind a shield waits only for the dash and the held
        # special, see `_call_escape`). Only a swing or a special that would start now gives way: the
        # two in turn leave no decision free beside a boss. Flurry Slash is
        # held without an end, so it gives way at any moment.
        begun = self._sword_chain
        starts = button == ATTACK and (begun[0][3] or begun[1:] == (1, self._game_now) if begun is not None
                                       else self._previous_button != ATTACK) or button == SPECIAL
        if (self.config.use_call and button != DASH and not self._leaving_lava and not self._on_lava
                and not self._weave_lock_left
                and (self._dash_at is None or self._game_now - self._dash_at >= _CALL_AFTER_DASH)):
            free = ((starts or button == IDLE and self._sword_chain is None and not self._attack_cooldown)
                    and not dodging and not self._emergency_move and self._previous_button not in (SPECIAL, CAST)
                    and not shielded)  # a rescue behind a Call's own shield still goes
            held = button == SPECIAL and self._previous_button == SPECIAL
            press = self._call_press(raw_obs, hud, position, movement, free,
                                     (False, False) if held else self._call_escape(position, movement))
            if press is not None:
                (movement, aim), button = press, CALL
                self._sword_chain, self._weaving, self._special_hold = None, False, 0
                self._swing_at, self._weave_at, self._special_wait, self._attack_cooldown = before
                if self.approach_pulse:
                    # Only a step without a button is sent as a timed pulse:
                    # held for a whole decision it could leave the bank. The
                    # way of Poseidon's surge was checked for longer than that.
                    if self._call.trait != "PoseidonShoutTrait":
                        movement = 0
                    self.approach_pulse = False
                    self._combat_approach.note_applied_movement(0)
                self._previous_move = int(movement)
                # The step was checked for this press: no wrapper may turn it,
                # and the navigator may not dash instead.
                self.reflex_movement = True
        if self._pool_step == (movement, DASH) and button not in (DASH, CALL):
            # Without its dash this is a walk into the pit, or on open floor the walk it took the place of.
            movement = self._previous_move = self._pool_walk or 0
        self._previous_button = button
        if rail_held:
            self._rail_proposed_attack = button == ATTACK
            self._rail.note(self._game_now, self._rail_proposed_attack)
            if button == SPECIAL:
                self._rail.bomb_at = self._game_now
        rooted = self._cast_holds()
        if button == CAST:
            self._root_before = self._cast_at, self._root_since, self._was_rooted
            # A press just after the root is no break: he has had no free decision.
            if not rooted and not self._was_rooted:
                self._root_since = self._game_now
            self._cast_at, rooted = self._game_now, True
            self._cast_for = (self._opening_cast[3][1] if opening_cast else self._cast_meant), self._game_now
        self._was_rooted = rooted and button != DASH
        if button == CAST:
            if opening_cast:
                self._opening_cast_until = self._game_now + _CAST_ROOT_SECONDS
                self._opening_casts[self._opening_cast[3]] = self._game_now
        elif button == DASH:
            self._opening_cast_until = -math.inf
        if button == ATTACK:
            self._attack_cooldown = self.config.attack_cooldown_steps
        self._attack_cooldown = max(0, self._attack_cooldown - 1)
        if button == DASH:
            self._dash_before = self._dash_wait, self._dash_at, self._dash_from, self._dash_through
            self._dash_wait = self.config.dash_cooldown_steps
            self._dash_at, self._dash_from = self._game_now, self._game_place
            if self._vermin_dash is not None:
                self._vermin.note_dash(wave=self._vermin_dash == "wave")
                self._vermin_before = self._dash_before[:2]
            self._dash_through = (self._vermin_dash is not None or self._rush_due or self._styx_due or self._spin_due or self._bull_due
                                  or self._mark_due or movement and movement == self._launch_dash or movement and self._dash_meets_bomb(raw_obs, position, movement))
            if self._throw_due and self._throw is not None:
                self._throw.spent, self._throw.stands = True, None
            self._reset_skirt()  # a dash bypasses the trap filter and moves him far: start afresh (review 028)
            self._exit.clear()
        self._dash_wait = max(0, self._dash_wait - 1)
        # Threats for this decision exist only after _choose. A check any
        # earlier misses a Doomstone volley that 119 holds still inside.
        self._observe_stuck(raw_obs, position)
        if self.cast_aim is not None and (button != CAST or aim != self.cast_aim[0]):
            self.cast_aim = None
        return np.array([movement, button, aim], dtype=np.int64)

    def _observe_call(self, obs, hud, bars):
        """Follow the Call he pressed by the drawn gauge, which drains evenly while it runs.

        `bars`: `boss_bars` of the bridge's rows. Those in `obs` are only what he knows of."""
        was_protected = self._call_protected
        self._call_protected = self._call_frozen = self._call_danger = self._call_now = False
        self._call_zones = []
        if self._call_room != self._frame_room or (obs.get("room") or {}).get("combat") is False:
            self._call, self._call_room = None, self._frame_room
            self._boss_bars, self._call_gained, self._call_gauge = {}, 0.0, None
            self._shielded_until = -math.inf
        self._observe_bosses(obs, hud, bars)
        if self._call is not None:
            self._follow_call(self._call, obs, hud)
        if was_protected and not self._call_protected:
            # What the skipped dodges remember is from before the shield: a
            # cue already "dodged" or a line already crossed may be a new one.
            self._dodge_cue = self._whirl_cue = self._walk_cue = self._sidestep = None
            self._bolt_origins.clear()
            self._bow_move, self._bow_steps = 0, (0, None)
            self._archer_commit.clear()
            self._brim_side.clear()
            self._petrify_hold = -math.inf, 0
            self._shield_side, self._shield_step = 0, None

    def _follow_call(self, press, obs, hud):
        now, pips = self._game_now, hud.get("callPips")
        if pips is None:
            # The full Call hides the HUD and holds him, unhurt, until it starts.
            self._call_protected = self._call_frozen = (
                press.cost > 1 and press.low == math.inf and obs.get("hud") is False
                and now - press.at < _CALL_RETRY)
            return
        gauge = pips + (hud.get("callPipPartial") or 0)
        if press.low == math.inf:
            press.gauge = max(press.gauge, gauge)  # a blow taken just before it starts still fills it
        spent = press.gauge - gauge
        if spent > 0.01 and gauge < press.low:
            if press.low == math.inf:
                press.began = now
            press.low, press.changed_at = gauge, now
        if press.low == math.inf:
            if now - press.at >= _CALL_RETRY:
                self._call = None  # it did not take
            return
        # It fills again only once the Call is over; standing still tells the
        # same. The slowest drain, Demeter's, takes 0.2 s for a point.
        if gauge > press.low + 0.01 or now - press.changed_at >= 0.35:
            self._call = None
            return
        left = min(press.began + press.duration - now, press.duration * (1 - spent / press.cost))
        self._call_protected = press.trait in _SHIELD_CALLS and left > _CALL_SHIELD_MARGIN
        if self._call_protected:
            self._shielded_until = now + left

    def _observe_bosses(self, obs, hud, bars):
        """The bosses' bars and the pips gained in this fight, both as drawn."""
        if hud.get("callPips") is not None:
            gauge = hud["callPips"] + (hud.get("callPipPartial") or 0)
            if self._call_gauge is not None:
                self._call_gained += max(0.0, gauge - self._call_gauge)
            self._call_gauge = gauge
        places = {row.get("id"): unit_position(row) for row in obs.get("enemies") or () if not row.get("lastSeen")}
        for ident, row in bars.items():
            shown, bar = row["hpFrac"], self._boss_bars.get(ident)
            if bar is None:
                count = 2 if row.get("name") in _TWO_BARS else 1
                bar = self._boss_bars[ident] = _BossBar(shown + count - 1, shown + count - 1, count, shown, count - 1)
            elif bar.later and shown > bar.lowest + 0.5:
                bar.later, bar.lowest = bar.later - 1, shown  # the next bar, however fast it fills
            bar.lowest = min(bar.lowest, shown)
            bar.left = shown + bar.later
            if cue_in_view(self._cue_view.box, places.get(ident)):
                bar.place = places[ident]
        for ident, bar in self._boss_bars.items():
            # Gone from the middle of the picture beside another boss: dead.
            # A lone one is only unseen, or the fight would be over.
            if bars and ident not in bars and bar.place is not None and self._fell(bar.place):
                bar.left = 0.0

    def _boss_share_left(self) -> float:
        return sum(bar.left for bar in self._boss_bars.values()) / sum(bar.bars for bar in self._boss_bars.values())

    def _call_falls_short(self, full_pips) -> bool:
        """Whether the gauge will not be full before the bosses are dead."""
        if not self._boss_bars or self._call_gauge is None:
            return False
        left = self._boss_share_left()
        lost = sum(bar.start for bar in self._boss_bars.values()) / sum(
            bar.bars for bar in self._boss_bars.values()) - left
        return (lost >= _CALL_FORECAST_FROM - 1e-9 and self._call_gauge
                + _CALL_FORECAST_TRUST * self._call_gained / lost * left < full_pips - 1e-9)

    def _call_escape(self, position, movement) -> tuple[bool, bool]:
        """Whether a blow is coming that he may not escape, and that he surely can not.

        He decided against a dash, or has none. The walk must leave what is on
        him in one decision if it lands now, else in about the time of a wind-up."""
        if not self._call_danger or position is None:
            return False, False
        seconds = self._decision_seconds if self._call_now else _CALL_WALK
        end = LavaView.end(position, movement, _HERO_SPEED * seconds) if movement else position
        late = not movement or any(zone.clearance(end, end) < 1 for zone in self._call_zones)
        no_dash = not self._protective_dash_ready
        return late or no_dash, late and no_dash

    def _call_press(self, obs, hud, position, movement, free, blow) -> tuple[int, int] | None:
        """(movement, aim) of a Call worth pressing now, or None (handoff 230).

        `free`: no dodge, combo or charge is going on. `blow`: see `_call_escape`."""
        room, pips = obs.get("room") or {}, hud.get("callPips") or 0
        if (self._call is not None or pips < 1 or position is None or room.get("combat") is not True
                or obs.get("screens") or obs.get("loading") or obs.get("screen") not in (None, "InGameUI")):
            return None
        names = {row.get("name") for row in hud.get("traits") or ()}
        trait = next((name for name in _CALLS if name in names), None)
        if trait is None:
            return None
        full_pips, durations, reaches = _CALLS[trait]
        full, capped = pips >= full_pips, _CALL_CAPPED in names
        name, hp, most = room.get("name") or "", hud.get("hp"), hud.get("maxHp")
        low = hp is not None and bool(most) and hp < most * _CALL_LOW_HP
        # The bosses' bars stay on the screen, also of one out of view.
        bosses = bool(self._boss_bars) or "_Boss" in name
        boss_room = bosses or "_MiniBoss" in name
        reach = reaches[full] if boss_room else min(_CALL_NEAR, reaches[full])

        def health(enemy):
            return 1.0 if enemy.get("hpFrac") is None else enemy["hpFrac"]

        foes = [row for row in nearest_units(obs["hero"], obs.get("enemies") or ())
                if not row[3].get("invulnerable") and hazard_class(row[3]) is None and health(row[3]) > 0
                and not row[3].get("lastSeen") and cue_in_view(self._cue_view.box, unit_position(row[3]))]
        # Demeter's winter is an ellipse half as high as it is wide.
        near = [row for row in foes
                if (math.hypot(row[1], 2 * row[2]) if trait == "DemeterShoutTrait" else row[0]) <= reach
                and (trait in _SEEKING_CALLS or row[3].get("los") is not False)
                and (row[3].get("boss") or not bosses)]

        may_not_escape, can_not_escape = blow
        saves = trait in _SHIELD_CALLS and (may_not_escape and low or can_not_escape and bosses and (
            full or capped or self._call_falls_short(full_pips)))
        if not saves:
            if not free or not near:
                return None
            if boss_room:
                # Smouldering Air refills the one pip in 5 s, so there is
                # nothing to save it for.
                if not (full or capped or bosses and (
                        low or self._boss_bars and self._boss_share_left() <= _CALL_BOSS_NEARLY_DEAD
                        or trait in _PIP_CALLS and self._call_falls_short(full_pips))):
                    return None
            elif len(near) < 2 and not (near[0][3].get("elite") and (
                    len(foes) > 1 or health(near[0][3]) > _CALL_LAST_FOE_HP)):
                return None
        facing = math.radians(obs["hero"].get("angle") or 0)
        aim = aim_sector(_bearing(near[0], facing) if near else facing)
        if trait in _SURGE_SPEED:
            # Ares' surge has no speed of its own, so he can start it standing.
            movement = self._surge_heading(obs, position, movement or (0 if trait == "AresShoutTrait" else aim + 1), trait)
            if not movement and trait == "PoseidonShoutTrait":
                return None
        self._call = _CallPress(trait, self._game_now, pips + (hud.get("callPipPartial") or 0),
                                full_pips if full else 1, durations[full])
        return movement, aim

    def _surge(self, obs, position, facing, goals):
        """Steer Poseidon's or Ares' surge into a foe. It hurts what it touches; he can not attack."""
        trait = self._call.trait
        foes = [row for row in goals if self._hittable_enemy(row[3]) and not row[3].get("lastSeen")
                and not self._cue_view.off_screen(row[3].get("id"))]
        target = next((row for row in foes if row[3].get("boss")), foes[0] if foes else None)
        aim = aim_sector(facing if target is None else _bearing(target, facing))
        self.reflex_movement = True  # neither wrapper may turn him
        # Ares' blades turn round him where he stands. Poseidon's wave carries
        # him on whatever he does, so it always needs a clear heading.
        if trait == "AresShoutTrait" and (target is None or target[0] <= _ARES_CONTACT):
            return 0, IDLE, aim
        return self._surge_heading(obs, position, aim + 1, trait), IDLE, aim

    def _surge_heading(self, obs, position, wish, trait) -> int:
        """The clear heading nearest to `wish`, or 0."""
        return next((move for turn in ((0, 1, -1, 2, -2, 3, -3, 4) if wish else ())
                     if self._surge_step_clear(obs, position, move := (wish - 1 + turn) % AIM_SECTORS + 1, trait)), 0)

    def _surge_step_clear(self, obs, position, move, trait):
        # The RAM speeds are higher than the normal navigation lookahead.
        stride = _SURGE_SPEED[trait] * self._held_decision_seconds + COMBAT_GUARD_STEP
        end = LavaView.end(position, move, stride)
        return (self._dash_clears_pits(obs, position, move, reach=stride)
                and self._walk_clears_walls(obs, position, move, stride)
                and (self._lava_view is None or not self._lava_view.intervals(position, end)))

    def _follow_search(self) -> None:
        """A search walks with an approach of its own, new for each part of
        the room: its routes must not spend the enemies' search budgets."""
        goal = self._last_seen.goal
        if goal == self._search_goal:
            return
        if self._search_goal is None:
            self._combat_approach.interrupt()
            self._kept_approach = self._combat_approach
        self._search_goal = goal
        self._combat_approach = CombatApproach() if goal is not None else self._kept_approach
        self._combat_approach._view = self._kept_approach._view  # the way round the map lies
        if goal is None:
            self._kept_approach = None
        self._island_recovery_visit = None
        self._island_idle_decisions = self._island_stuck_decisions = 0
        self._island_route_gain = 0.0
        self._lava_unreachable.pop((SEARCH_ID, SEARCH_NAME), None)

    def _break_petrify(self, raw_obs, hero, position) -> np.ndarray:
        """Tap out of the stone drawn on the hero.

        Only button presses count, each taking 1.3 s off a nominal 6 s;
        movement does nothing (Scripts/Combat.lua:3822-3848). Attack and
        special take turns, so each press also releases the other and every
        decision is a fresh one. A press landing late costs a swing, not a
        dash, a cast stone or the Call.
        """
        button = SPECIAL if self._previous_button == ATTACK else ATTACK
        # Petrify returns before the stuck check. Drop a recovery armed on
        # the previous decision, and start the still window again afterwards.
        self.stuck_recovery = False
        self._stuck_anchor = None
        self._end_ledge_try()
        # The hero cannot move, so this is no evidence about walls, and the
        # plans made before it are stale.
        self._combat_approach.interrupt()
        self._motion_trail.clear()
        self._sidestep = None
        self._walk_cue = None
        self._skirt_trail.clear()
        self._following_approach = self.approach_pulse = self._previous_approach_pulse = False
        self._strafed = self._orbited = False
        self._adjacent_turn_move = self._adjacent_fuse_move = 0
        self._ranged_walk_check = self.spawn_wait_ranged_clear = None
        self._shot_zones = []
        self.ranged_guard_only = self.guarded_spawn_wait = False
        self.reflex_movement = True  # neither wrapper nor navigator may steer
        self._special_hold = 0
        if self._weaving and self._game_now - self._weave_at + 1e-9 < _WEAVE_FIRED:
            self._weave_at = -math.inf  # the stone broke off the charge
        self._weaving, self._swing_at = False, -math.inf
        self._sword_chain = None
        self._damage_steps = max(0, self._damage_steps - 1)
        self._attack_cooldown = max(0, self._attack_cooldown - 1)
        self._special_wait = max(0, self._special_wait - 1)
        self._dash_wait = max(0, self._dash_wait - 1)
        # Keep the position from before the stone: the lava exits back out
        # along the way in, and the hero has not moved since.
        if self._previous_position is None:
            self._previous_position = position
        self._previous_move = 0
        self._previous_button = button
        self._petrify_press = True
        self._adjacent_room = _room_visit(raw_obs)
        return np.array([0, button, aim_sector(math.radians(hero.get("angle") or 0.0))], dtype=np.int64)

    def _attack_blocked_by_hazard(self, position):
        if self._call_protected:
            return False
        return self._under_lightning or (
            position is not None and any(zone.clearance(position, position) <= _LOB_BLAST_RADIUS / zone.margin
                                         for _, zone, _ in self._lob_zones)
        )

    def _lava_contact_clear(self, obs, position, movement):
        if not movement or position is None:
            return True
        contact, _, known_footprint = self._recent_lava_contact
        # A mapped contact marks a patch of lava. Leave a full walking
        # step around it, including approaches from a different side.
        clearance = COMBAT_GUARD_STEP if known_footprint else _UNMAPPED_LAVA_CONTACT_CLEARANCE
        reach = self.bank_pulse_guard if self.short_bank_pulse else COMBAT_GUARD_STEP
        end = LavaView.end(position, movement, reach)
        initial = math.dist(contact, position)
        if _point_segment_distance(contact, position, end) >= min(initial, clearance) - 1e-6:
            return True
        # Leave an active hazard even if its only exit heads toward the old
        # contact. The ordinary terrain and lava checks still apply.
        return any(planner.zone_gap(zone, position, position) < zone[2] for zone in lava_escape_zones(obs))

    def _standing_swing_clear(self, obs, aim):
        # A stationary swing turns towards the cursor before it fires.
        hero = obs.get("hero") or {}
        hazards = (*obs.get("traps", []), *obs.get("breakables", []))
        fuses = nearest_units(hero, [unit for unit in hazards
                                      if hazard_class(unit) == "fuse" and not walkgraph.small_mine(unit)])
        return not fuses or _safe_to_fire(
            fuses, nearest_units(hero, obs.get("enemies", [])), aim,
            line_range=1050 if self._piercing_wave else 0, melee_facing=aim * SECTOR_ANGLE)

    def _guard_lava(self, obs, position, movement, button, aim, check_walk):
        view = self._lava_view
        if view.intervals(position, position):
            return movement, button  # the escape and legacy fallback handle initial overlap

        def dry(move, reach):
            return not move or not view.intervals(position, view.end(position, move, reach))

        walk_veto = self._gap_veto

        rejected = self._lava_failed_target
        route_failed = self._following_approach and self._combat_approach.no_route
        route_zones, _ = planner.combat_zones(obs) if route_failed else ((), ())

        walk_guard = self.bank_pulse_guard if self.short_bank_pulse else COMBAT_GUARD_STEP

        def walk_dry(move):
            if not move:
                return True
            end = view.end(position, move, walk_guard)
            nominal = view.end(position, move, min(navigation.COMBAT_WALK_STEP, walk_guard))
            return (view.walk_clear(position, nominal, end)
                    and (rejected is None or _point_segment_distance(rejected, position, end)
                         >= math.dist(position, rejected) - 1e-6)
                    and (walk_veto is None or walk_veto(move))
                    and (not route_failed or (
                        view.terrain_clear(position, end)
                        and planner.RoomGrid.zones_clear(position, end, route_zones, escape=True, tight=True))))

        self._gap_veto = walk_dry
        reach = (self.config.dash_distance * planner.LAVA_DASH_FRACTIONS[-1]
                 if button == DASH else walk_guard)
        end = view.end(position, movement, reach) if movement else position
        crosses_pool = bool(movement and any(
            planner.zone_gap(zone, position, end) <= zone[2] + navigation.LAVA_WALK_CLEARANCE / zone[3]
            for zone in view.magma))
        bank_detour = self.short_bank_pulse and not walk_dry(movement)
        if bank_detour:
            # A substituted heading would no longer be the certified pulse.
            self._following_approach = self.approach_pulse = False
            self._combat_approach.abandon_stalled_route()
            if not crosses_pool:
                return 0, button
            walk_guard = COMBAT_GUARD_STEP
        if not movement:
            return movement, button
        if button == DASH:
            if self._lava_dash_ok(position, movement) or movement == self.wading and view.wade_clear(
                    position, movement, self.config.dash_distance, lava_escape_zones(obs)):
                return movement, button
        elif (not bank_detour and walk_dry(movement)
              and (self._ranged_magma_check is None or check_walk is None or check_walk(movement))):
            if route_failed:
                self.reflex_movement = self.approach_pulse = True
            return movement, button

        self.reflex_movement = True
        self._following_approach = self.approach_pulse = False
        self._combat_approach.interrupt()
        standing_attack = (crosses_pool and button in (ATTACK, SPECIAL) and (check_walk is None or check_walk(0))
                           and (button != ATTACK or self._standing_swing_clear(obs, aim)))
        if standing_attack:
            return 0, button
        walk_button = IDLE if button == DASH or (crosses_pool and button in (ATTACK, SPECIAL)) else button
        turns = (0, 1, -1, 2, -2, 3, -3, 4)
        zones = lava_escape_zones(obs)
        if button == DASH:
            distance = self.config.dash_distance
            for turn in turns[1:]:
                choice = (movement - 1 + turn) % AIM_SECTORS + 1
                near, far = view.landing_span(position, choice, distance)
                if (view.dash_clear(position, choice, distance)
                        and planner.RoomGrid.zones_clear(near, far, zones, tight=True)
                        and all(zone.clearance(near, far) >= 1 for zone in (*self._lava_ranged, *self._wave_lanes))):
                    return choice, DASH
        def dry_turn(turn):
            choice = (movement - 1 + turn) % AIM_SECTORS + 1
            if (walk_dry(choice) and (check_walk is None or check_walk(choice))
                    and view.terrain_clear(position, view.end(position, choice, COMBAT_GUARD_STEP))
                    and planner.RoomGrid.zones_clear(
                        position, view.end(position, choice, COMBAT_GUARD_STEP),
                        zones, escape=True, tight=True)
                    and (button != DASH or (
                        (abs(turn) <= 1 or crosses_pool and abs(turn) > 2)
                        and self._lava_dodge_walk(position, choice)))):
                return choice
            return 0

        forward, rear = (turns[:5], turns[5:]) if crosses_pool else (turns, ())
        for turn in forward:
            if choice := dry_turn(turn):
                self.approach_pulse = route_failed
                return choice, walk_button
        if crosses_pool:
            # When a pool fills the way forward, keep the static safety
            # checks and let the next decision continue through the pool.
            static = LavaView(obs, view.grid, view.mirror)
            crossing_check = self._ranged_magma_check or check_walk
            if (static.open_walk(position, movement, zones)
                    and (walk_veto is None or walk_veto(movement))
                    and (crossing_check is None or crossing_check(movement))
                    and self._wave_walk_clear(position, movement)):
                self._gap_veto = walk_veto
                self._leaving_lava = True  # keep the certified crossing through stall recovery
                if button == DASH and view.dash_clear(position, movement, self.config.dash_distance):
                    return movement, DASH
                self._magma_crossing = movement
                return movement, walk_button
        for turn in rear:
            if choice := dry_turn(turn):
                self.approach_pulse = route_failed
                return choice, walk_button
        return 0, walk_button

    def _lava_dodge_walk(self, position, move):
        end = LavaView.end(position, move, COMBAT_GUARD_STEP)
        for zone in self._lava_ranged:
            initial = zone.clearance(position, position)
            if zone.clearance(position, end) < min(1.0, initial):
                return False
            if initial < 1 and zone.clearance(end, end) <= initial:
                return False
        return True

    def _observe_sidestep(self, position: tuple[float, float] | None) -> None:
        if self._sidestep is None:
            return
        if not self.infer_stalls:
            # Replay: the logged player may not have dashed at all (review).
            self._sidestep = None
            return
        origin, move, remaining = self._sidestep
        if position is None:
            self._sidestep = None
        elif math.dist(position, origin) >= self.config.dash_distance / 2:
            self._blocked_move = None
            self._sidestep = None
        elif remaining == 1:
            self._blocked_move = move
            self._sidestep = None
        else:
            # The first sample can be partway through the dash animation.
            self._sidestep = origin, move, remaining - 1

    def _dash_clear(self, sector: int, landing: list[UnitRow]) -> bool:
        """True if a dash in this 0-based sector ends clear of every landing hazard."""
        ux, uy = math.cos(sector * SECTOR_ANGLE), -math.sin(sector * SECTOR_ANGLE)
        for fraction in _LANDING_FRACTIONS:
            lx, ly = ux * fraction * self.config.dash_distance, uy * fraction * self.config.dash_distance
            for _, dx, dy, unit in landing:
                rx, ry = dx - lx, dy - ly
                if hazard_class(unit) == "fuse":
                    if _in_blast(unit.get("name") or "", rx, ry):
                        return False
                elif math.hypot(rx, ry) <= _LANDING_CLEARANCE:
                    return False
        return True

    def _pick_dash(self, sectors: list[int], landing: list[UnitRow],
                   avoid: set[int] | frozenset[int] = frozenset()) -> tuple[int, bool]:
        """First 0-based sector whose dash lands clear, as a 1-based move.

        Moves in `avoid` (walled during this cue) never count as clear: a dash
        into a wall spends the cue and leaves the hero on the line (review).
        Returns (move, clear); when none is clear, the first choice with False,
        and the caller walks that way instead of dashing.
        """
        for sector in sectors:
            if sector + 1 not in avoid and self._dash_clear(sector, landing):
                return sector + 1, True
        return sectors[0] + 1, False

    def _sidestep_order(self, angle: float, away: int, dangers: list[UnitRow]) -> list[int]:
        """0-based sectors to try for a dodge across the axis `angle`: the
        preferred side, the other side, then each side's diagonal away from
        the attacker (`away`, 0-based)."""
        clockwise = (aim_sector(angle) - _QUARTER_TURN) % AIM_SECTORS
        anticlockwise = (clockwise + _HALF_TURN) % AIM_SECTORS
        side_x, side_y = math.cos(anticlockwise * SECTOR_ANGLE), -math.sin(anticlockwise * SECTOR_ANGLE)
        first, second = anticlockwise, clockwise
        if self._blocked_move is not None:
            blocked = (self._blocked_move - 1) * SECTOR_ANGLE
            alignment = side_x * math.cos(blocked) - side_y * math.sin(blocked)
            if abs(alignment) > 0.01:
                first, second = (clockwise, anticlockwise) if alignment > 0 else (anticlockwise, clockwise)
        elif dangers:
            _, dx, dy, _ = dangers[0]
            if side_x * dx + side_y * dy > 0:
                first, second = clockwise, anticlockwise
        order = [first, second]
        for side in (first, second):
            # The sector next to `away` on this side's half. When the enemy's
            # facing is off its bearing a side can equal `away` or point at
            # the attacker; neither has a diagonal (review: averaging opposite
            # vectors quantised rounding noise).
            delta = (side - away) % AIM_SECTORS
            if delta in (0, _HALF_TURN):
                continue
            diagonal = (away + (1 if delta < _HALF_TURN else -1)) % AIM_SECTORS
            if diagonal not in order:
                order.append(diagonal)
        return order

    def note_applied_movement(self, movement: int) -> None:
        """A wrapper (UnstickPolicy) or the env replaced this decision's movement."""
        if self._lava_bank_tap and self._lava_bank_tap != movement:
            self._lava_bank_tap = 0
            self._lava_bank_taps.clear()
        if self._following_approach and self.approach_pulse and self._previous_move != movement:
            self._combat_approach.note_applied_movement(movement)
        self._previous_move = int(movement)
        if self._strafed:
            self._strafe_move = int(movement)  # the strafe's wall check compares the move sent (review)
        if self._orbited:
            self._orbit_move = int(movement)

    def note_applied_button(self, button: int, *, learner_override: bool = False) -> None:
        """Correct provisional button state after navigation or a residual override."""
        if learner_override and button == self._previous_button:
            return
        if button == DASH:
            self._lava_bank_plan.stop_taps()
        if button != IDLE:
            self._lava_bank_tap = 0
            self._lava_bank_taps.clear()
        if self._following_approach and self.approach_pulse and self._previous_button != button:
            self._combat_approach.note_applied_movement(0)
        if self._previous_button == ATTACK and button != ATTACK:
            if learner_override:
                cooldown, self._swing_at = self._swing_before
                self._attack_cooldown = max(0, cooldown - 1)
                if self._rail_proposed_attack:
                    self._rail.note(self._game_now, False)
            else:
                if self._sword_chain is None:
                    self._attack_cooldown = 0
                self._swing_at = -math.inf
            self._sword_chain = None
        if self._previous_button == SPECIAL and button != SPECIAL:
            self._special_hold = 0
            if self._weaving and self._game_now - self._weave_at + 1e-9 < _WEAVE_FIRED:
                self._weave_at = -math.inf
            self._weaving = False
        if self._previous_button == CALL and button != CALL and self._call is not None and self._call.low == math.inf:
            self._call = None  # it was never sent
        if self._previous_button == DASH and button != DASH:
            if learner_override:
                before, self._dash_at, self._dash_from, self._dash_through = self._dash_before
                self._dash_wait = max(0, before - 1)
            else:
                self._dash_from, self._dash_through = None, False
            if self._vermin_dash is not None:
                self._vermin.note_dash(wave=self._vermin_dash == "wave", sent=False)
                if not learner_override:
                    self._dash_wait, self._dash_at = self._vermin_before
        if self._previous_button == CAST and button != CAST:
            self._cast_at, self._root_since, self._was_rooted = self._root_before  # it was never sent
            self._cast_for = None
        if button == DASH or self._previous_button == CAST and button != CAST:
            self._opening_cast_until = -math.inf  # a dash took over, or the stone was never thrown
        if button == DASH and self._previous_button != DASH:
            self._dash_wait = self.config.dash_cooldown_steps - 1
            self._dash_at, self._dash_from = self._game_now, self._game_place
            self._dash_through = False
            self._reset_skirt()  # like a dash of its own (review 028)
            self._exit.clear()
        self._previous_button = int(button)

    def _dash_rests(self) -> bool:
        """Whether standing still may be the end of a dash and not a wall (handoff 260).

        A dash that has not carried him anywhere was stopped by the wall itself."""
        return (self._dash_wait > self.config.dash_cooldown_steps - 3
                or self._dash_at is not None and self._game_now - self._dash_at < _DASH_REST
                and None not in (self._dash_from, self._game_place)
                and math.dist(self._dash_from, self._game_place) >= _DASH_CARRIED)

    def _note_stall(self, cue: tuple, position: tuple[float, float] | None) -> None:
        """Remember a walk that made no progress during this cue.

        Under 5 units since the last decision counts as a wall, so a blocked
        dodge works through the alternatives instead of flipping between two
        walls (review). Skipped while he may still rest after a dash, and
        when the applied movement is unknown (log replay: `infer_stalls` off).
        """
        changed_cue = self._walk_cue != cue
        gap_walk_changed = changed_cue and (
            cue[-1] == "rage spokes" or (self._walk_cue and self._walk_cue[-1] == "rage spokes")
        )
        if changed_cue:
            self._walk_cue, self._failed_moves = cue, set()
            self._ranged_stall_origins.clear()
            self._ranged_stall_times.clear()
            self._unknown_terrain_failures.clear()
        recovering = self._dash_rests()
        # Held by his own cast, now or at the last look, he gets nowhere whatever the ground is (handoff 402).
        held = self.rooted_by_cast or self._was_rooted and self._game_now - self._root_since < _CAST_ROOTS_LONGEST
        if (self.infer_stalls and not gap_walk_changed and not recovering and not held and self._previous_move
                and position is not None and self._previous_position is not None
                and math.dist(position, self._previous_position) < 5):
            self._failed_moves.add(self._previous_move)
            # `act` drops a ranged failure once the hero has left the spot,
            # and one on mapped floor after a while. A hit or a cast can hold
            # him for a moment as well as a wall, and the cue lasts as long as
            # the shots do. The same goes for the saw cloud's walks.
            if cue[0] in ("ranged", "alecto cloud"):
                self._ranged_stall_origins[self._previous_move] = self._previous_position
                self._ranged_stall_times[self._previous_move] = self._game_now
            # The saw walk can follow a ranged walk on unknown terrain whose
            # threat just expired; that stall keeps its marker (Codex, 100 r2).
            if cue[0] in ("ranged", "alecto saw", "alecto cloud") and self._previous_terrain_unknown:
                self._unknown_terrain_failures.add(self._previous_move)
            else:
                self._unknown_terrain_failures.discard(self._previous_move)

    def _walk_choice(self, moves: list[int]) -> int:
        """First 1-based move not yet stopped by a wall during this cue."""
        return next((move for move in moves if move not in self._failed_moves), moves[0])

    def _untried(self, sectors: list[int]) -> list[int]:
        """0-based sectors reordered so directions walled during this cue come last."""
        return ([s for s in sectors if s + 1 not in self._failed_moves]
                + [s for s in sectors if s + 1 in self._failed_moves])

    def _meg_lanes(self, obs, targets, position):
        """Contested lanes from Meg's visible attack pose and facing.

        The lunge is locked to her facing when the charge starts. The beam
        fan is re-aimed at the hero on every tick, so lanes come from the
        projectiles already fired (her facing at each tick), plus the line
        through the hero just before the next tick. Meg is rooted while
        firing, so between ticks the usual approach and swing still run when
        the hero is clear of every lane. Returns the lanes and whether a
        release dash is allowed.
        """
        room = _room_visit(obs)
        meg = next((row[3] for row in targets if row[3].get("name") == "Harpy"), None)
        key = (room, meg.get("id")) if meg is not None else None
        if (key is not None or room != (self._meg_source or (None,))[0]) and key != self._meg_source:
            # A new Meg or a new room. A single observation without her keeps
            # the volley: its shots are still in flight (review of c8116bc).
            self._meg_source = key
            self._meg_volley = None
            self._meg_lunge = None
            self._meg_before = ()
            self._beam_left = 0
            self._meg_origin = None
        if position is None:
            return [], False
        if meg is None or meg.get("angle") is None:
            if self._meg_volley is None and self._meg_lunge is None:
                return [], False
            # She is missing from this observation but rooted while firing
            # and turning to face the hero: keep scoring the shots already
            # reconstructed, and the ticks still due, from where she was
            # (review of 10b1b6d).
            cue, ago = None, 0.0
            origin = self._meg_volley.origin if self._meg_volley is not None else self._meg_origin or position
            axis = math.atan2(-(position[1] - origin[1]), position[0] - origin[0])
        else:
            windup = meg.get("windup") or {}
            cue = windup.get("name")
            ago = windup.get("ago") or 0.0
            origin = unit_position(meg)
            axis = math.radians(meg["angle"])
        if meg is None or not self._cue_view.off_screen(meg.get("id")):
            self._meg_origin = origin  # where he last saw her
        # Game time comes from the bridge frames (see _observe_frame), so the
        # tick clock needs no estimate of the decision length (reviews of
        # b8a0d24, c8116bc and 172a2b0: every estimate from her pose ages
        # failed under hitches, missed samples or cadence changes).
        now = self._game_now
        step = self._decision_seconds

        volley = self._meg_volley
        if cue in _BEAM_CUES:
            first = now + max(0.0, _MEG_BEAM_CHARGE - ago)
            if volley is None or volley.fired:
                volley = self._meg_volley = _MegVolley(origin, first)
            else:
                volley.first = first
        elif cue and volley is not None and volley.fired < _MEG_BEAM_TICKS:
            volley.fired = _MEG_BEAM_TICKS  # a new pose ends the volley; shots stay in flight
        if volley is not None:
            bounds = [axis]
            for angle in self._meg_before:
                if abs(math.remainder(angle - axis, math.tau)) <= math.radians(_MEG_BEAM_TURN):
                    bounds.append(axis + math.remainder(angle - axis, math.tau))
            low, high = min(bounds), max(bounds)
            while volley.fired < _MEG_BEAM_TICKS and volley.tick(volley.fired) <= now + 1e-9:
                volley.shots.append((volley.tick(volley.fired), low, high))
                volley.fired += 1
            if volley.fired >= _MEG_BEAM_TICKS and all(
                    _MEG_BEAM_BARREL + _MEG_BEAM_SPEED * (now - fired) > _BEAM_REACH
                    for fired, _, _ in volley.shots):
                volley = self._meg_volley = None

        if cue == _MEG_LUNGE_CUE:
            # Keep the lane for the rest of the charge plus the release, to
            # a game time fixed from the samples, so a slow decision or a
            # faster game cannot drop it before the release (review of
            # 56ba1c7).
            until = now + max(0.0, _MEG_LUNGE_CHARGE - ago) + _MEG_LUNGE_RELEASE
            if self._meg_lunge is not None:
                until = max(until, self._meg_lunge[1])
            self._meg_lunge = (_meg_lunge_zone(origin, axis), until)
        elif self._meg_lunge:
            zone, until = self._meg_lunge
            self._meg_lunge = (zone, until) if until - now > 1e-9 and not cue else None

        lanes = []
        if volley is not None:
            lanes.extend(volley.lanes(now, step))
            if (volley.fired < _MEG_BEAM_TICKS
                    and volley.tick(volley.fired) - now <= step + 1e-9):
                # The next tick aims at wherever the hero is: be moving off
                # the current line when it fires.
                dx, dy = position[0] - origin[0], position[1] - origin[1]
                distance = math.hypot(dx, dy)
                if distance > 1e-6:
                    lanes.append(_RangedZone(
                        origin, _MEG_BEAM_MARGIN + distance * _MEG_BEAM_SPREAD,
                        ((-dy / distance, dx / distance),), forward_reach=_BEAM_REACH))
        if self._meg_lunge:
            lanes.append(self._meg_lunge[0])
        exposed = any(lane.clearance(position, position) < 1 for lane in lanes)
        dash = bool(self._meg_lunge or math.dist(position, origin) <= _BEAM_DASH_THROUGH)
        # Her facing now bounds a tick that fires before the next decision.
        self._meg_before = (axis,)
        return lanes, dash and exposed

    def _lunge_of(self, enemy) -> _Lunge | None:
        """How this unit lunges, if its line is kept clear in this room."""
        name, room = enemy.get("name"), self._frame_room[0] or ""
        if name in _HADES_LUNGES:
            return _HADES_LUNGES[name] if room == styx.HADES_ROOM else None
        if name in _NUMBSKULLS and not room.startswith("A_"):
            return None
        return _LUNGES.get(name)

    def _blade_zones(self, targets, position):
        """The reach of sword Shades' swings from the wind-up to the second, and whether only a dash still helps.

        In 14 of 17 hits by the second he had dodged the first and gone back in
        (handoff 232). The first hit 9 of the 15 times he stood within 300 of
        it, though he had dashed on the wind-up: a step to the side ends inside
        its reach (handoff 260)."""
        now, seen = self._game_now, set()
        for row in targets:
            enemy = row[3]
            key, place = enemy.get("id"), unit_position(enemy)
            if (key is None or place is None or not (enemy.get("name") or "").startswith("ShadeSword")
                    or self._cue_view.lost_sight(key)):
                continue
            seen.add(key)
            windup, fired, blade = enemy.get("windup") or {}, enemy.get("firedAgo"), self._blades.get(key)
            if windup.get("name") == _BLADE_CUE:
                self._blades[key] = _Blade(now - (windup.get("ago") or 0.0), place, enemy.get("angle"),
                                           bool(windup.get("late")))
            elif windup and blade is not None:
                del self._blades[key]  # another attack
            elif blade is not None:
                # Later than this, it is the second swing of a pair whose first he missed.
                if (blade.first is None and fired is not None
                        and (-0.02 if blade.late else 0.3) < now - fired - blade.began <= _BLADE_FIRST + 0.15):
                    blade.first = now - fired
                if blade.first is None and (
                        now < blade.began + _BLADE_POSED and not blade.late
                        or now > blade.began + _BLADE_FIRST + self._decision_seconds):
                    del self._blades[key]  # broken off
                    continue
                blade.place, blade.angle = place, enemy.get("angle")
        zones, urgent, self._blade_near = [], False, False
        for key, blade in list(self._blades.items()):
            first = blade.began + _BLADE_FIRST if blade.first is None else blade.first
            left = first + _BLADE_NEXT - now
            if left < -_BLADE_LASTS or key not in seen and self._fell(blade.place):
                del self._blades[key]
                continue
            winding = left > _BLADE_NEXT
            if position is None or winding and blade.late:
                continue  # one seen from its middle has no time: the general reflex takes it
            # The first swing costs no more time than the reflex it replaces,
            # so it counts however many Shades are in view.
            counts = winding or len(seen) <= _BLADE_FOES
            due = left  # the latest it can come, and the soonest
            if winding:
                due, left = left - _BLADE_NEXT, blade.began + _BLADE_SOONEST - now
            step = 0.0
            if not winding and key in seen and blade.angle is not None:  # what is left of the step of the first swing
                step = _BLADE_STEP * max(0.0, 1 - (now - first) / _BLADE_STEPS)
            axis = math.radians(blade.angle or 0.0)
            zone = _RangedZone((blade.place[0] + step * math.cos(axis), blade.place[1] - step * math.sin(axis)),
                               _BLADE_REACH)
            gap = zone.clearance(position, position)
            if gap < 1.5 and counts:
                zones.append(zone)
            # The dash protects from 0.05 to 0.29 s after its decision. With
            # slow decisions the next one would come too late.
            self._blade_near |= winding and gap < 1  # a swing of his own would hold him there
            urgent |= (gap < 1 and counts and 0.02 <= due and left <= min(0.24, max(0.17, 0.05 + self._decision_seconds))
                       and (1 - gap) * _BLADE_REACH / _HERO_SPEED > left - 0.05)
        return zones, urgent

    def _shield_spin_zones(self, targets, position):
        """Keep each elite's two spin blows from its visible punch onwards."""
        now = self._game_now
        seen = {}
        for _, _, _, enemy in targets:
            if enemy.get("name") != _SHIELD_ELITE:
                continue
            key = enemy.get("id")
            if key is not None and not self._cue_view.lost_sight(key) and unit_position(enemy) is not None:
                seen[key] = enemy

        for key, enemy in seen.items():
            place = unit_position(enemy)
            pose = enemy.get("windup") or {}
            winding = pose.get("name") == _SHIELD_PUNCH
            age = pose.get("ago")
            began = now - (age or 0.0)
            heading = enemy.get("angle")
            fired = enemy.get("firedAgo")
            launch = now - fired if fired is not None else -math.inf
            chain = self._shield_spins.get(key)
            if (chain is not None and chain.guessed and chain.spin is None and winding
                    and age is not None and age > _SHIELD_NO_SPIN and launch < chain.punch + 0.1):
                # A wrong guess: this is a punch being wound up after another
                # attack. It is followed from its start like any other.
                del self._shield_spins[key]
                self._shield_rests.pop(key, None)
                chain = None
            if chain is not None and chain.punch is None:
                # A late sighting still needs to last longer than the spin's
                # own 0.05 s pose before it can be mistaken for a new punch.
                # In a full one the punch comes when the pose is over; a launch
                # well before that is another attack after a broken-off punch.
                earliest = chain.began + (0.07 if chain.late else _SHIELD_CHARGE - _SHIELD_EARLY)
                fresh = launch >= chain.seen - 0.02
                if (not pose or winding) and fresh and launch >= earliest:
                    # A very slow decision can see the spin fire after missing
                    # the punch. Its short pose is otherwise identical. A pose
                    # held for longer has its punch after he last saw it. With
                    # a Chill of his the punch itself can come as late.
                    lasted = (launch - chain.began) / _SHIELD_CHARGE
                    if (not chain.late and launch - chain.began > _SHIELD_CHARGE + 0.16
                            and launch - _SHIELD_FOLLOW >= chain.seen - 0.02
                            and not (self._chills and lasted <= _SHIELD_SLOWEST)):
                        chain.punch, chain.spin = launch - _SHIELD_FOLLOW, launch
                    else:
                        chain.punch = launch
                        if not chain.late and _SHIELD_SLOWED < lasted <= _SHIELD_SLOWEST:
                            chain.slow = lasted
                elif not winding and (pose or fresh or now - chain.seen > _SHIELD_GAP
                                      or now - chain.began < _SHIELD_CHARGE - _SHIELD_EARLY):
                    del self._shield_spins[key]  # the punch was broken off in view
                    continue
                # Otherwise the pose has just ended and the launch is not
                # shown yet: for one observation there is neither.
            if chain is not None and chain.punch is not None:
                if 0.17 <= launch - chain.punch <= _SHIELD_FOLLOW * _SHIELD_SLOWEST:
                    chain.spin = launch
                    # A Shade slowed since its punch shows it by the later spin.
                    follow = (launch - chain.punch) / _SHIELD_FOLLOW
                    chain.slow = follow if follow > _SHIELD_SLOWED else 1.0
                if pose and not winding and chain.spin is None:
                    del self._shield_spins[key]  # a different attack interrupted the chain
                    continue
                lunge = _SHIELD_LUNGE_TIME * chain.slow
                elapsed = min(now, chain.punch + lunge) - max(chain.seen, chain.punch)
                if elapsed >= 0.05:
                    # A wall or the hero can stop the lunge before its usual end.
                    chain.stopped = math.dist(chain.place, place) < 0.4 * _SHIELD_LUNGE * elapsed / lunge
                chain.place, chain.seen = place, now
                if heading is not None and now <= chain.punch + lunge:
                    chain.axis = math.radians(heading)
            elif winding and heading is not None and began >= self._shield_rests.get(key, -math.inf):
                chain = _ShieldSpin(began, bool(pose.get("late")), place, math.radians(heading), now)
                # The spin has the same pose as the punch. A fresh pose about
                # 0.05 s before the follow-up, with its preceding launch seen,
                # can warn us even if the long punch pose was missed.
                if (not chain.late and age is not None and 0 <= age <= _SHIELD_SPIN_POSE
                        and _SHIELD_FOLLOW - _SHIELD_SPIN_POSE - 0.02 <= began - launch <= _SHIELD_FOLLOW):
                    chain.punch, chain.guessed = launch, True
                self._shield_spins[key] = chain

        zones, due, last_chance, first, swing_late = [], False, False, False, False
        cadence = max(self._decision_seconds, self._held_decision_seconds)
        for key, chain in list(self._shield_spins.items()):
            punch = chain.punch
            if punch is None:
                if key not in seen:
                    del self._shield_spins[key]  # the punch itself was never seen
                continue
            spin = chain.spin if chain.spin is not None else punch + _SHIELD_FOLLOW * chain.slow
            self._shield_rests[key] = spin + _SHIELD_REST
            if (now >= spin + _SHIELD_STRIKES[-1] * chain.slow
                    or key not in seen and self._fell(chain.place, _SHIELD_LUNGE + 45)):
                del self._shield_spins[key]
                continue
            if position is None:
                continue
            on = 0.0 if chain.stopped else _SHIELD_LUNGE * max(
                0.0, 1 - max(0.0, chain.seen - punch) / (_SHIELD_LUNGE_TIME * chain.slow))
            centre = (chain.place[0] + on * math.cos(chain.axis), chain.place[1] - on * math.sin(chain.axis))
            for strike in _SHIELD_STRIKES:
                left = spin + strike * chain.slow - now
                if left <= 0:
                    continue
                zone = _ShieldSpinZone(centre, _SHIELD_MARGIN, y_scale=_SHIELD_HEIGHT / _SHIELD_MARGIN, left=left)
                gap = zone.clearance(position, position)
                # If even a dash landing cannot reach the ellipse, it has no
                # bearing on the current decision.
                reach = max(self.config.dash_distance * _LANDING_FRACTIONS[-1],
                            _HERO_SPEED * cadence + COMBAT_GUARD_STEP)
                if gap > 1 + reach / _SHIELD_HEIGHT:
                    continue
                zones.append(zone)
                if gap < 1:
                    radial = math.dist(position, centre) / gap if gap else _SHIELD_HEIGHT
                    walk = (1 - gap) * radial / _HERO_SPEED + _SHIELD_DASH_START
                    # With room to spare: a decision that falls just before
                    # the window has no second chance before the blow.
                    now_or_never = zone.protected and left <= cadence + 1.5 * _SHIELD_DASH_START
                    last_chance |= now_or_never
                    due |= now_or_never and walk >= left
                    first |= zone.protected and left <= cadence + _SHIELD_DASH_START
                    swing_late |= walk + _SWING_ROOTS >= left
        return zones, due, last_chance, first, swing_late

    def _lout_lanes(self, targets, position):
        """The lines of the Louts' and Numbskulls' lunges, from the drawn pose until they are over.

        In 40 of 94 hits he had stepped off the line and walked back on to it
        before the lunge (handoff 201). Returns the lanes near enough to matter
        for this decision, and whether he stands in one that he can no longer
        walk out of."""
        now, louts, shots = self._game_now, {}, {}
        for row in targets:
            enemy = row[3]
            lunge = self._lunge_of(enemy)
            if lunge is None or enemy.get("id") is None or self._cue_view.lost_sight(enemy["id"]):
                continue
            key, windup = (enemy.get("id"), enemy["name"]), enemy.get("windup") or {}
            louts[key] = windup.get("name") == lunge.cue
            if enemy.get("firedAgo") is not None:
                shots[key] = now - enemy["firedAgo"]
            began, lane = now - (windup.get("ago") or 0.0), self._lout_lunges.get(key)
            if lane is not None:
                lane.place = unit_position(enemy)
            if not louts[key] or enemy.get("angle") is None:
                continue
            axis, origin = math.radians(enemy["angle"]), unit_position(enemy)
            late, same = bool(windup.get("late")), False
            if lane is not None and abs(math.remainder(enemy["angle"] - lane.angle, 360)) > _LUNGE_TURN:
                began, late = now, False
            elif lane is not None and began - lane.began < (lunge.charge if lane.released else lunge.again):
                if lane.released or not lunge.wave and math.dist(lane.origin, origin) <= _LUNGE_SHIFT:
                    continue  # rooted: the first sight of a pose holds until it turns
                same = True  # his blow has pushed it along in its pose, or a shield Shade walks in it
            forward, normal = (math.cos(axis), -math.sin(axis)), (math.sin(axis), math.cos(axis))
            margin = lunge.half_width + _hero_half_width(normal)
            back, front = lunge.along  # _RangedZone pads both ends by the margin
            start = back + margin
            if lunge.wave:
                ways = [math.atan2(lunge.y_scale * math.sin(way), math.cos(way))
                        for way in (axis + math.radians(off) for off in lunge.ways)] or [axis]
                margin = lunge.half_width + max(_hero_half_width((math.sin(way), math.cos(way))) for way in ways)
                source = origin[0] + lunge.barrel * forward[0], origin[1] + lunge.barrel * forward[1]
                zone = _SlamZone(source, margin, tuple((math.sin(way), math.cos(way)) for way in ways),
                                 near=back + margin, forward_reach=front - margin, wave=lunge.wave)
            else:
                zone = _RangedZone((origin[0] + forward[0] * start, origin[1] + forward[1] * start), margin,
                                   (normal,), forward_reach=front - margin - start)
            if same:
                lane.zone, lane.origin = zone, origin
            else:
                self._lout_lunges[key] = _LoutLane(zone, began, began + lunge.charge, late, origin,
                                                   enemy["angle"], origin)
        for key, lane in list(self._lout_lunges.items()):
            lunge = _ALL_LUNGES[key[1]]
            if key not in louts and lane.place is not None:
                # Rooted until it fires; then it may lunge out of the picture.
                # A wave that he did not see leave is not his to reckon with (hard rule 5).
                if (lunge.wave and not lane.released
                        or self._fell(lane.place, _EDGE_LEAP if now < lane.fires else lunge.along[1])):
                    del self._lout_lunges[key]
                    continue
                lane.place = None  # out of view: the lane stands until its time is over
            if louts.get(key) and now >= lane.fires and not lane.released:
                lane.fires = now + self._decision_seconds
            if lunge.shown and louts.get(key) is False and not lane.released:
                if shots.get(key, -math.inf) >= lane.began:
                    lane.fires = shots[key]  # the wave's clock starts where he saw it leave
                elif now >= lane.fires + _SHOWN_SLACK:
                    del self._lout_lunges[key]  # called off
                    continue
                else:
                    continue  # the pose ends a moment before the launch
            if louts.get(key) is False and now < lane.fires:
                if lane.late or now - lane.began >= lunge.soonest or shots.get(key, -math.inf) >= lane.began:
                    # Nobody saw how long the pose had lasted, or it was a
                    # faster one, as under Frenzy: this can be the lunge. It is
                    # one if he saw it fire, however short the pose was.
                    lane.fires, lane.late = now, False
                else:
                    del self._lout_lunges[key]  # stopped before it fired
                    continue
            if louts.get(key) is False and lunge.wave and not lane.released:
                lane.released, lane.late = True, False  # he saw the slam
            if now >= lane.fires + lunge.release + lunge.last:
                del self._lout_lunges[key]
        if position is None:
            return [], False
        near, urgent = [], False
        reach = max(self.config.dash_distance * _LANDING_FRACTIONS[-1],
                    _HERO_SPEED * self._decision_seconds + COMBAT_GUARD_STEP)
        self._skull_soon = self._cast_crossed = False
        for key, lane in self._lout_lunges.items():
            zone, comes = lane.zone, lane.fires - now
            if (wave := _ALL_LUNGES[key[1]].wave) is not None:
                # Behind the wave the line is free again, for all of his own size.
                size = max(_hero_half_width((across[1], across[0])) for across in zone.normals)
                near_by = zone.margin - size
                gone = lane.fires + _ALL_LUNGES[key[1]].last  # the line is free behind the last of them
                began = max(0.0, comes) if not lane.late else 0.0  # the soonest that it can leave
                comes = began + wave.reaches(math.dist(zone.origin, position) - size) + min(0.0, comes)
                zone = replace(zone, near=max(zone.near, wave.tail(now - gone) + near_by), left=comes,
                               landed=max(zone.near, wave.tail(now + _SLAM_DASHED - gone) + near_by))
            gap = zone.clearance(position, position)
            walk = max(0.0, 1 - gap) * zone.margin / _HERO_SPEED + self._decision_seconds
            if _ALL_LUNGES[key[1]].patient and gap < 1:
                self._cast_crossed |= comes <= walk + _CAST_ROOT_SECONDS + self._decision_seconds
            if _ALL_LUNGES[key[1]].patient and comes > walk + _SWING_ROOTS + self._decision_seconds:
                continue
            if gap < 1:
                urgent |= lane.late and not isinstance(zone, _SlamZone) or walk >= comes
                skull = key[1] in _NUMBSKULLS | _THUGS or key[1] == _HADES_NUMBSKULL
                self._skull_soon |= (skull or isinstance(zone, _SlamZone)) and (
                    lane.late and not isinstance(zone, _SlamZone) or comes < walk + _SWING_ROOTS)
            elif all(zone.clearance(position, LavaView.end(position, move, reach)) >= 1
                     for move in range(1, AIM_SECTORS + 1)):
                continue  # no step of his can enter it: it must not change what he does
            near.append(zone)
        return near, urgent

    def _alecto_threats(self, obs, targets, position):
        """Score Alecto's visible poses and ground decals with other hazards."""
        room = _room_visit(obs)
        if (obs.get("room") or {}).get("name") != "A_Boss02":
            self._alecto_source = self._alecto_release = None
            self._alecto_fans = []
            self._alecto_rage_until = 0.0
            self._alecto_rage_spokes = None
            self._reset_alecto_saw()
            return [], False

        boss = next((row[3] for row in targets if row[3].get("name") == "Harpy2"), None)
        key = (room, boss.get("id")) if boss is not None else None
        if key is not None and key != self._alecto_source:
            self._alecto_source = key
            self._alecto_release = None
            self._alecto_fans = []
            self._alecto_rage_until = 0.0
            self._alecto_rage_spokes = None
            self._reset_alecto_saw()
            self._alecto_saws.reset()
        now = self._game_now
        _, grid, (aligned, mirror) = self._combat_approach.terrain_view(obs)
        in_view = boss is not None and cue_in_view(self._cue_view.box, unit_position(boss))
        self._alecto_saws.observe(room, now, obs, boss, grid, aligned, mirror, in_view)
        windup = (boss or {}).get("windup") or {}
        pose = windup.get("name")
        age = windup.get("ago") or 0.0
        saw_visible = pose == _ALECTO_SAW_POSE
        if saw_visible and not self._alecto_saw_pose_visible:
            if self._alecto_saw_start is None or now - self._alecto_saw_start > _ALECTO_SAW_WINDOW:
                # A fresh throw after the last window ended starts afresh.
                self._reset_alecto_saw()
            # A frame showing the pose does not establish when it began.
            self._alecto_saw_start = now
        self._alecto_saw_pose_visible = saw_visible
        if pose == "AlectoRageBuild_Start":
            self._alecto_rage_until = now + _ALECTO_RAGE_HOLD - age
        raging = now < self._alecto_rage_until
        if not raging:
            self._alecto_rage_spokes = None
        elif boss is not None and boss.get("angle") is not None:
            # Each volley uses Alecto's pose at fire time, including after
            # the build pose disappears. Keep the last anchor if facing is absent.
            axes = [math.radians(boss["angle"] + 36 * spoke) for spoke in range(10)]
            normals = tuple((math.sin(axis), math.cos(axis)) for axis in axes)
            self._alecto_rage_spokes = _RangedZone(unit_position(boss), _ALECTO_SPOKE_MARGIN, normals,
                                                  forward_reach=_ALECTO_SPOKE_REACH)
        if position is None:
            return [], False
        threats = []
        urgent = []
        zone = None
        if boss is not None:
            origin = unit_position(boss)
            spacing = _RangedZone(origin, _ALECTO_RAGE_ESCAPE if raging else _ALECTO_RAGE_SPACING)
            inside_spacing = spacing.clearance(position, position) < 1
            self._alecto_close_escape = inside_spacing and (
                raging or math.dist(origin, position) < _ALECTO_POINT_BLANK
            )
            # Only a rage hold or an escape from point-blank range needs
            # spacing. A permanent zone blocks turns and trap detours.
            if raging or inside_spacing:
                threats.append(spacing)
            if raging:
                urgent.append(spacing)
            if pose in _ALECTO_POSES:
                charge, tail = _ALECTO_POSES[pose]
                if pose == "Fury2BeamCharge":
                    zone = _RangedZone(origin, 400.0)
                elif boss.get("angle") is not None:
                    axis = math.radians(boss["angle"])
                    if pose == "Fury2LungeCharge":
                        zone = _meg_lunge_zone(origin, axis)  # inherits HarpyLunge's geometry
                    else:
                        # A homing saw has no reliable position after launch
                        # in the policy observation. Clear its departure lane.
                        zone = _RangedZone(origin, 200.0, ((math.sin(axis), math.cos(axis)),),
                                           forward_reach=440.0)
                if zone is not None:
                    # React at the earliest plausible release using the visible
                    # pose's age. Keep the lane through the normal release tail.
                    release = now + charge * _ALECTO_FAST_CHARGE_FACTOR - age
                    end = now + max(0.0, charge - age) + tail
                    self._alecto_release = zone, release, end
                    if pose == "Fury2LungeCharge":
                        self._alecto_fan_lanes(boss, origin, axis, position, now - age, release)

        if self._alecto_release is not None:
            active_zone, release, end = self._alecto_release
            # A replacement pose cancels the old lane. If the pose simply
            # vanishes, retain the tail only once the attack could have fired.
            if now < end and (zone is not None or (not pose and now >= release)):
                threats.append(active_zone)
                if now + 2 * self._decision_seconds >= release:
                    urgent.append(active_zone)
            else:
                self._alecto_release = None
        # A lunge pose that ends before its earliest release was cancelled:
        # drop its pending fan, as the lunge lane above is dropped. Fans
        # already released keep flying whatever she does next.
        if pose != "Fury2LungeCharge":
            self._alecto_fans = [fan for fan in self._alecto_fans if now >= fan[2]]
        self._alecto_fans = [fan for fan in self._alecto_fans if now < fan[3]]
        for _, lanes, release, _ in self._alecto_fans:
            threats.extend(lanes)
            if now + 2 * self._decision_seconds >= release:
                urgent.extend(lanes)
        return threats, any(zone.clearance(position, position) < 1 for zone in urgent)

    def _alecto_fan_lanes(self, boss, origin, axis, position, start, release):
        """Lanes of the beam fans an enraged lunge fires (_ALECTO_FAN_*).

        Only while her drawn bar is at or below _ALECTO_FAN_HP, where she is
        permanently enraged on screen. The fans fly from fixed points on her
        lunge line along fixed headings, so once fired they stay where they
        are drawn whatever she does next. Held until the last volley has
        flown past the hero's distance from the farthest launch point.
        A second lunge adds its own fan; the same pose (start within
        _ALECTO_FAN_SAME) refreshes its fan until the release."""
        fraction = boss.get("hpFrac")
        if fraction is None or fraction > _ALECTO_FAN_HP:
            return
        forward = math.cos(axis), -math.sin(axis)
        lanes = []
        for volley in range(_ALECTO_FAN_VOLLEYS):
            step = _ALECTO_FAN_BARREL + volley * _ALECTO_FAN_STEP
            point = origin[0] + forward[0] * step, origin[1] + forward[1] * step
            normals = tuple((math.sin(axis + turn), math.cos(axis + turn)) for turn in _ALECTO_FAN_SPOKES)
            lanes.append(_RangedZone(point, _ALECTO_SPOKE_MARGIN, normals, forward_reach=_ALECTO_FAN_REACH))
        reach = (math.dist(origin, position) + _ALECTO_FAN_BARREL
                 + (_ALECTO_FAN_VOLLEYS - 1) * _ALECTO_FAN_STEP + _ALECTO_SPOKE_MARGIN)
        flight = min(_ALECTO_FAN_REACH, reach) / _ALECTO_FAN_SPEED
        fan = start, tuple(lanes), release, release + _ALECTO_FAN_FIRING + flight
        fans = self._alecto_fans
        if fans and abs(fans[-1][0] - start) < _ALECTO_FAN_SAME:
            if self._game_now < fans[-1][2]:
                fans[-1] = fan  # the same charge, sampled again before it fires
        else:
            fans.append(fan)

    def _lightning_threats(self, obs, position):
        """Drawn Fury lightning circles (handoff 091), for every Fury, and
        the rings of the Hydra's falling rocks (handoff 205).

        The policy view holds only rows the env has gated as drawn and on
        screen: kind, centre and age. Each circle is the published 300 x 150
        strike ellipse plus clearance. Walking out is preferred; the ranged
        evasion ranks headings by clearance, so the short (vertical) axis
        wins when the walk can clear it. A dash out is allowed once the time
        left before the strike no longer covers the walk out plus two
        decisions. Dash landings are ranked against every other zone, traps
        and mapped terrain by the shared guards in _evade_ranged.
        Returns the zones and whether a dash out is allowed."""
        if position is None:
            return [], False
        threats, late = [], False
        for warning in obs.get("groundWarnings", ()):
            kind = warning.get("kind")
            if kind not in _LIGHTNING_KINDS and kind != _ROCK_KIND:
                continue
            origin = unit_position(warning)
            age = warning.get("age")
            if (origin is None or isinstance(age, bool) or not isinstance(age, (int, float))
                    or not 0 <= age < _LIGHTNING_FUSE):
                continue
            zone = (_RockZone(origin, _ROCK_RADIUS, y_scale=0.5, left=_LIGHTNING_FUSE - age)
                    if kind == _ROCK_KIND else _RangedZone(origin, _LIGHTNING_RADIUS, y_scale=0.5))
            threats.append(zone)
            # Only for the Furies' volleys: the landing inset (091) is sized
            # for their wide circles just off the screen.
            self._lightning_drawn |= kind != _ROCK_KIND
            if zone.clearance(position, position) < 1:
                # A sword swing can root the hero while the circle is underfoot.
                self._under_lightning = True
                left = _LIGHTNING_FUSE - age
                self._lightning_urgent.append((zone, left))
                late |= left <= _lightning_walk_seconds(zone, position) + 2 * self._decision_seconds
        self._lightning_zones = threats
        return threats, late

    def _lightning_walk_misses(self, position, move) -> bool:
        """Whether walking on heading `move` leaves some drawn circle holding
        the hero only after it strikes (with two decisions of reaction)."""
        return position is not None and any(
            left <= _lightning_exit_seconds(zone, position, move) + 2 * self._decision_seconds
            for zone, left in self._lightning_urgent)

    def _lightning_overshoot_key(self, position, move) -> tuple[bool, float]:
        """How a dash on `move` sits with the off-screen inset while circles
        are drawn (review of fc52acb): whether every landing, the 1.3
        overshoot included, stays inside it, and, when the overshoot leaves
        it, the overshoot's clearance from the nearest drawn circle. Only
        horizontal and diagonal dashes of the default length keep the whole
        range inside; a vertical overshoot reaches 390 of the 300
        (up) or about 335 (down, where the picture is known) allowed.
        Larger is better: a heading inside the inset first, then the one whose
        overshoot lands farthest from the drawn volley, since a withheld
        circle belongs to a volley whose other circles may be drawn."""
        dx, dy = combat_direction(move - 1)
        ends = [(position[0] + dx * self.config.dash_distance * fraction,
                 position[1] + dy * self.config.dash_distance * fraction) for fraction in _LANDING_FRACTIONS]
        if all(self._lightning_landing_clear(end) for end in ends):
            return True, 0.0
        return False, min((zone.clearance(ends[-1], ends[-1]) for zone in self._lightning_zones), default=0.0)

    def _lightning_landing_clear(self, end) -> bool:
        """While circles are drawn, a dash must not land where a circle
        centred beyond the camera gate (agent/env/lightning.py), which the
        player cannot see, could strike (review of 375cfac)."""
        return not self._lightning_drawn or in_box(landing_box(self._cue_view.box), end)

    def _tisiphone_threats(self, obs, targets, position):
        """Tisiphone's whip disc and orb ring, timed from her drawn charge.

        Inputs are her visible position, facing and Fury3BeamCharge age. The
        ring's orbs are reconstructed from where she stood and faced when the
        charge ended, as Meg's fan is; the shot ledger is never read.
        Returns the zones and whether a dash out is allowed.
        """
        room = _room_visit(obs)
        boss = next((row[3] for row in targets if row[3].get("name") == _TISIPHONE), None)
        key = (room, boss.get("id")) if boss is not None else None
        if key is not None and key != self._tisiphone_source or (
                key is None and (self._tisiphone_source or (None,))[0] != room):
            # A new Tisiphone or a new room. A single observation without her
            # keeps the ring: its orbs are still in flight.
            self._tisiphone_source = key
            self._tisiphone_origin = None
            self._tisiphone_pose = self._tisiphone_ring = None
            self._tisiphone_lunge = self._tisiphone_lunge_low = None
            self._tisiphone_whip_until = 0.0
            self._tisiphone_whip = self._tisiphone_combo1_end = None
            self._tisiphone_ring_guessed = self._tisiphone_unsure = self._tisiphone_late = False
            self._tisiphone_stands = []
            self._tisiphone_launch = self._tisiphone_launch_gap = self._tisiphone_launch_read = None
            self._tisiphone_other_pose = self._tisiphone_whip_seen = -math.inf
        if position is None or self._tisiphone_source is None:
            return [], False
        if boss is not None:
            self._tisiphone_origin = unit_position(boss)
        origin = self._tisiphone_origin
        if origin is None:
            return [], False
        now = self._game_now
        windup = (boss or {}).get("windup") or {}
        pose = windup.get("name")
        threats, urgent = [], []
        low, high = _TISIPHONE_RING_AGES
        in_view = boss is not None and not self._cue_view.lost_sight(boss.get("id"))
        charge_age = (windup.get("ago") or 0.0) if pose == _TISIPHONE_CHARGE else None
        if charge_age is None and self._tisiphone_pose is not None and boss is not None:
            last, seen, _, _ = self._tisiphone_pose
            whip = self._tisiphone_whip
            if not in_view and not (whip is not None and whip[0]) and now - seen + last < _TISIPHONE_RING_CHARGE:
                # She left the view in the middle of the charge: it is still
                # running, timed from when it was first seen.
                charge_age = now - seen + last
        if (pose and self._tisiphone_unsure and self._tisiphone_ring is not None
                and now < self._tisiphone_ring[2] + (_TISIPHONE_RING_TICKS - 1) * _TISIPHONE_RING_TICK):
            # A new pose (combo2's, or another attack's) before the last tick
            # was due: the charge was the whip.
            self._tisiphone_ring = None
        if pose == _TISIPHONE_CHARGE:
            # Either attack may follow: get off her while it is drawn.
            age = windup.get("ago") or 0.0
            self._tisiphone_late = bool(windup.get("late"))
            self._tisiphone_unsure = False
            self._tisiphone_pose = age, now, origin, boss.get("angle")
            self._tisiphone_whip_until = 0.0
            combo2 = (self._tisiphone_combo1_end is not None and age <= _TISIPHONE_COMBO2_MAX_AGE
                      and now - self._tisiphone_combo1_end <= _TISIPHONE_COMBO2_WITHIN)
            if boss.get("angle") is not None:
                # Her facing during the charge is the lunge line (she does not
                # turn while it is drawn; combo2 has turned before it shows).
                axis = math.radians(boss["angle"])
                self._tisiphone_whip = combo2, origin, (math.cos(axis), -math.sin(axis)), math.inf
            elif self._tisiphone_whip is not None and self._tisiphone_whip[0] != combo2:
                self._tisiphone_whip = None
        elif self._tisiphone_pose is not None and boss is not None and charge_age is None:
            last, seen, at, facing = self._tisiphone_pose
            self._tisiphone_pose = None
            whip = self._tisiphone_whip
            combo2 = whip is not None and whip[0]
            since = now - seen + last  # age of the charge had it gone on
            # Its end was not seen, or its start: ring and whip both stay open.
            # A long gap between decisions hides the end as well as leaving does.
            unseen_end = not combo2 and last <= _TISIPHONE_RING_LATEST and (
                not in_view or last < low and since >= _TISIPHONE_RING_CHARGE)
            unseen_start = not combo2 and in_view and self._tisiphone_late and last <= _TISIPHONE_RING_LATEST
            ring = low <= last <= _TISIPHONE_RING_LATEST or unseen_end or unseen_start
            if ring and facing is not None:
                start = (seen + now) / 2 if unseen_start else seen + max(0.0, _TISIPHONE_RING_CHARGE - last)
                self._tisiphone_ring = at, math.radians(facing), start
                self._tisiphone_ring_guessed = False
            if unseen_end or unseen_start:
                self._tisiphone_unsure = facing is not None
                released = now if unseen_start else max(now, seen + _TISIPHONE_WHIP_CHARGE - last)
                self._tisiphone_whip_until = released + _TISIPHONE_WHIP_HOLD
                self._tisiphone_combo1_end = released
                if whip is not None:
                    self._tisiphone_whip = (*whip[:3], released + _TISIPHONE_WHIP_LUNGE)
            elif last >= _TISIPHONE_WHIP_FROM:
                self._tisiphone_unsure = ring and facing is not None
                self._tisiphone_whip_until = now + _TISIPHONE_WHIP_HOLD
                self._tisiphone_combo1_end = now
                if whip is not None and not whip[0]:
                    self._tisiphone_whip = (*whip[:3], now + _TISIPHONE_WHIP_LUNGE)
            elif last < low:
                self._tisiphone_whip_until = now + _TISIPHONE_COMBO2_HOLD
                if whip is not None and whip[0]:
                    self._tisiphone_whip = (*whip[:3], self._tisiphone_whip_until)
                else:
                    self._tisiphone_whip = None
            else:
                self._tisiphone_whip = None  # the ring: its orbs are scored below
        if pose and pose != _TISIPHONE_CHARGE:
            self._tisiphone_whip_until = 0.0  # another attack: the chain is over
            self._tisiphone_whip = self._tisiphone_combo1_end = None
            self._tisiphone_unsure = False
            self._tisiphone_other_pose = now
        if self._tisiphone_combo1_end is not None:
            self._tisiphone_whip_seen = max(self._tisiphone_whip_seen, self._tisiphone_combo1_end)
        self._tisiphone_rule_out(in_view, origin, now)
        self._tisiphone_seen_launch(boss, in_view, pose, origin, now)
        if self._tisiphone_combo1_end is not None and now - self._tisiphone_combo1_end > _TISIPHONE_WHIP_HOLD:
            self._tisiphone_combo1_end = None
        if not in_view and boss is not None:
            # Out of view with the attack undecided: guard where she was last
            # seen charging, not where she may have gone since.
            if self._tisiphone_pose is not None:
                origin = self._tisiphone_pose[2]
            elif self._tisiphone_unsure and self._tisiphone_ring is not None:
                origin = self._tisiphone_ring[0]
        if charge_age is not None or now < self._tisiphone_whip_until:
            whip = self._tisiphone_whip
            if whip is not None and now >= whip[3]:
                whip = self._tisiphone_whip = None
            floor = None
            if (charge_age is not None and not (whip is not None and whip[0])
                    and charge_age <= high):
                # Still possibly the ring: no step may end nearer her than
                # the hero is now, nor inside the ring's core from outside it.
                inside = math.dist(position, origin) < _TISIPHONE_RING_DENSE
                floor = (origin, math.dist(position, origin), tuple(position)) if inside else (
                    origin, _TISIPHONE_RING_DENSE, None)
            disc = self._tisiphone_whip_zone(origin, whip, floor)
            threats.append(disc)
            # The dash is kept for combo2 (handoff 093). Any other charge
            # (combo1 or the ring) may spend it only early, while it will be
            # ready again before combo2's charge can show; its landings must
            # keep the ring floor (scored above) and leave the slash corridor
            # if any heading's landings do. Later, and in the hold after a
            # long charge, the hero walks. A short charge that did not follow
            # a long one keeps the dash, as before.
            if charge_age is not None:
                combo2 = whip is not None and whip[0]
                recharge = self.config.dash_cooldown_steps * self._decision_seconds
                early = charge_age + recharge <= _TISIPHONE_COMBO2_DASH_BY
                dash = combo2 or early
                if early and not combo2 and whip is not None:
                    corridor = _UnionZone(_TISIPHONE_WHIP_SIDE, rects=[
                        (whip[1], whip[2], _TISIPHONE_WHIP_BACK, _TISIPHONE_WHIP_REACH, _TISIPHONE_WHIP_SIDE)])
                    self._dash_landing_preference = disc, lambda ends: all(
                        corridor.clearance(end, end) >= 1 for end in ends)
            else:
                dash = whip is not None and whip[0] or self._tisiphone_combo1_end is None
            if dash:
                urgent.append(disc)
        if self._tisiphone_ring is not None:
            lanes = self._tisiphone_ring_lanes(position, now)
            if lanes is None:
                self._tisiphone_ring = None
            else:
                threats.extend(lanes)
                urgent.extend(lanes)
                at, _, start = self._tisiphone_ring
                if now < start + self._tisiphone_ring_last + _TISIPHONE_RING_DENSE / _TISIPHONE_RING_SPEED:
                    core = _RangedZone(at, _TISIPHONE_RING_DENSE)
                    threats.append(core)
                    urgent.append(core)
        lunge_threats, lunge_urgent = self._tisiphone_lunge_threats(boss, pose, windup, position, now)
        threats.extend(lunge_threats)
        urgent.extend(lunge_urgent)
        self._tisiphone_exposed = any(zone.clearance(position, position) < 1 for zone in threats)
        return threats, any(zone.clearance(position, position) < 1 for zone in urgent)

    def _tisiphone_rule_out(self, in_view, origin, now):
        """Drop the ring or the whip once where she stands excludes it."""
        if not in_view or self._tisiphone_ring is None or not self._tisiphone_unsure:
            return
        at, _, start = self._tisiphone_ring
        moved = math.dist(origin, at)
        if moved > _TISIPHONE_CARRIED and now < start + (_TISIPHONE_RING_TICKS - 1) * _TISIPHONE_RING_TICK:
            self._tisiphone_ring, self._tisiphone_unsure = None, False
        elif (moved <= _TISIPHONE_ROOTED and self._tisiphone_combo1_end is not None
                and now >= self._tisiphone_combo1_end + _TISIPHONE_RULED_BY):
            self._tisiphone_unsure = False
            self._tisiphone_whip_seen = -math.inf
            self._tisiphone_whip_until = 0.0
            self._tisiphone_whip = self._tisiphone_combo1_end = None

    def _tisiphone_seen_launch(self, boss, in_view, pose, origin, now):
        """The ring from a tick seen fired when its charge was not.

        `firedAgo` reaches here only for a launch that happened in view
        (CueView), as a player sees the orbs leave her."""
        span, shift, turn = _TISIPHONE_STEADY
        facing = math.radians(boss["angle"]) if in_view and boss.get("angle") is not None else None
        stands = [row for row in self._tisiphone_stands if now - row[0] <= span + _TISIPHONE_LAUNCH_AGES[1]]
        self._tisiphone_stands = [*stands, (now, origin, facing)] if in_view else []

        def turned(other):
            return (facing is not None and other is not None
                    and abs(math.remainder(facing - other, math.tau)) > turn)
        ago = boss.get("firedAgo") if in_view else None
        if ago is not None:
            fired = now - ago
            # The hero's clock runs up to a tenth faster than the pose ages, so
            # the same launch creeps forward a little from decision to decision.
            read, self._tisiphone_launch_read = self._tisiphone_launch_read, (now, fired)
            if read is None or fired - read[1] > 0.02 + 0.1 * (now - read[0]):
                last, self._tisiphone_launch = self._tisiphone_launch, fired
                self._tisiphone_launch_gap = None if last is None else fired - last
        fired, tick, ring = self._tisiphone_launch, _TISIPHONE_RING_TICK, self._tisiphone_ring
        end = None if ring is None else ring[2] + (_TISIPHONE_RING_TICKS - 1) * tick + _TISIPHONE_TICK_SLACK
        if (ring is not None and self._tisiphone_ring_guessed and in_view and now > end
                and stands and stands[0][0] <= end - 2 * _TISIPHONE_TICK_SLACK
                and fired < end - 2 * _TISIPHONE_TICK_SLACK):
            # In view all the while and no tick followed: the one seen was the last.
            self._tisiphone_ring = *ring[:2], ring[2] - tick
            self._tisiphone_ring_guessed = False
            return
        if (ring is not None and (self._tisiphone_ring_guessed or self._tisiphone_unsure)
                and now <= end and turned(ring[1])):
            # She turns while she should be rooted: it was no ring.
            self._tisiphone_ring, self._tisiphone_ring_guessed, self._tisiphone_unsure = None, False, False
            return
        early, late = _TISIPHONE_LAUNCH_AGES
        gap = self._tisiphone_launch_gap
        if (ago is None or not early <= ago <= late or pose or facing is None or not stands
                or any(math.dist(at, origin) > shift or turned(axis)
                       for when, at, axis in stands if when >= fired - span)
                or fired - self._tisiphone_whip_seen < _TISIPHONE_WHIP_HOLD
                or fired - self._tisiphone_other_pose < _TISIPHONE_OTHER_POSE
                or gap is not None and gap < _TISIPHONE_TICK_GAP
                or end is not None and fired <= end):
            return
        # Which tick it was is unknown: take the second, so one more is due.
        # If yet another comes after that, the first one seen was tick one.
        third = (self._tisiphone_ring_guessed and ring is not None
                 and abs(fired - ring[2] - _TISIPHONE_RING_TICKS * tick) <= _TISIPHONE_TICK_SLACK)
        self._tisiphone_ring = origin, facing, fired - (2 if third else 1) * tick
        self._tisiphone_ring_guessed = not third

    @staticmethod
    def _tisiphone_whip_zone(origin, whip, floor=None):
        """The disc round her, plus the slash corridor along the whip's
        facing and, for combo2, the 450 burst anywhere along its lunge.
        `floor` keeps steps out of the ring core (see _UnionZone)."""
        discs, rects = [(origin, _TISIPHONE_WHIP_RADIUS)], []
        if whip is not None:
            combo2, at, forward, _ = whip
            rects.append((at, forward, _TISIPHONE_WHIP_BACK, _TISIPHONE_WHIP_REACH, _TISIPHONE_WHIP_SIDE))
            if combo2:
                end = at[0] + forward[0] * _TISIPHONE_COMBO2_LUNGE, at[1] + forward[1] * _TISIPHONE_COMBO2_LUNGE
                discs += [(at, _TISIPHONE_BURST), (end, _TISIPHONE_BURST)]
                rects.append((at, forward, 0.0, _TISIPHONE_COMBO2_LUNGE, _TISIPHONE_BURST))
        if len(discs) == 1 and not rects and floor is None:
            return _RangedZone(origin, _TISIPHONE_WHIP_RADIUS)
        return _UnionZone(_TISIPHONE_WHIP_RADIUS, discs, rects, floor)

    def _tisiphone_lunge_threats(self, boss, pose, windup, position, now):
        """The lunge box and the strip the side-beam walls sweep, rebuilt from
        her drawn Fury3LungeCharge: her position and facing, and the pose age
        for the release time. The shot ledger is never read. Returns the zones
        and the urgent ones."""
        if pose == _TISIPHONE_LUNGE and boss is not None and boss.get("angle") is not None:
            # Timed from the latest sample; after the pose the walls keep it.
            age = windup.get("ago") or 0.0
            self._tisiphone_lunge = (unit_position(boss), math.radians(boss["angle"]),
                                     now + max(0.0, _TISIPHONE_LUNGE_CHARGE - age))
            self._tisiphone_lunge_low = None
        if self._tisiphone_lunge is None:
            return [], []
        at, axis, release = self._tisiphone_lunge
        pad = _TISIPHONE_BEAM_SPEED * _TISIPHONE_RING_CLOCK_PAD
        last_tick = release + (_TISIPHONE_BEAM_TICKS - 1) * _TISIPHONE_BEAM_TICK
        if _TISIPHONE_BEAM_SPEED * (now - last_tick) - pad > _TISIPHONE_BEAM_RANGE:
            self._tisiphone_lunge = None
            return [], []
        forward = math.cos(axis), -math.sin(axis)
        side = math.sin(axis), math.cos(axis)
        # Both are urgent from the first sample: her facing is fixed for the
        # whole charge, so a dash out early is not re-aimed.
        threats, urgent = [], []
        if now < release + _TISIPHONE_LUNGE_RELEASE:
            box = _meg_lunge_zone(at, axis, _TISIPHONE_LUNGE_ALONG)
            threats.append(box)
            urgent.append(box)
        # Where each tick fired from. Unblocked, tick i fires i * spacing
        # along her line; a lunge stopped short (by a wall or the hero)
        # fires the rest from where she stopped, nearer her start. Until she
        # is seen after the release, any tick may have fired from anywhere
        # between her start and its unblocked origin. A sighting d along her
        # line at time t puts the ticks fired after t at d or beyond, and an
        # earlier tick no nearer than she could have come since.
        low = list(self._tisiphone_lunge_low or (0.0,) * _TISIPHONE_BEAM_TICKS)
        if boss is not None and pose != _TISIPHONE_LUNGE and now >= release:
            bx, by = unit_position(boss)
            seen = (bx - at[0]) * forward[0] + (by - at[1]) * forward[1]
            clock = _TISIPHONE_RING_CLOCK_PAD
            for tick in range(_TISIPHONE_BEAM_TICKS):
                fired = release + tick * _TISIPHONE_BEAM_TICK
                bound = seen - _TISIPHONE_LUNGE_SPEED * max(0.0, now - fired + clock)
                low[tick] = min(tick * _TISIPHONE_BEAM_SPACING, max(low[tick], bound))
            self._tisiphone_lunge_low = tuple(low)
        # The walls: each point is threatened only by the ticks whose band
        # it lies in and whose beams have not yet passed it. Once they have,
        # no walk meets a beam, and a dash out through one is covered by the
        # dash's 0.24 s of invulnerability.
        walls = _SideBeamWalls(at, forward, side, release, now, tuple(low))
        # Only while a band still to pass is within reach of any candidate
        # step (the longest dash landing or the walk guard): otherwise the
        # zone would engage the ranged guard for nothing (review of 67db0b0).
        walk = max(_RANGED_WALK_STRIDE, _HERO_SPEED * self._decision_seconds)
        reach = max(self.config.dash_distance * planner.LAVA_DASH_FRACTIONS[-1],
                    walk + COMBAT_GUARD_STEP - _RANGED_WALK_STRIDE)
        if walls.reaches(position, reach):
            threats.append(walls)
            urgent.append(walls)
        return threats, urgent

    # Game seconds from the first orb to the last orb of the last tick.
    _tisiphone_ring_last = ((_TISIPHONE_RING_TICKS - 1) * _TISIPHONE_RING_TICK
                            + (_TISIPHONE_RING_SPOKES - 1) * _TISIPHONE_RING_SPOKE_TIME)

    @staticmethod
    def _tisiphone_ring_margin(distance):
        # Cover the midpoint between adjacent spokes as they spread apart,
        # up to the bounded allowance for observed hits between spokes.
        return max(_TISIPHONE_RING_MARGIN,
                   min(_TISIPHONE_RING_MAX_MARGIN, distance * _TISIPHONE_RING_HALF_GAP))

    def _tisiphone_ring_lanes(self, position, now):
        """Each ring orb's path over the next decision, or None once every
        orb of the last tick is past its range."""
        at, facing, start = self._tisiphone_ring
        step = self._decision_seconds
        last = start + self._tisiphone_ring_last + _TISIPHONE_RING_LATE_PAD
        if now - last > _TISIPHONE_RING_RANGE / _TISIPHONE_RING_SPEED + _TISIPHONE_RING_CLOCK_PAD:
            return None
        distance = math.dist(position, at)
        margin = self._tisiphone_ring_margin(distance)
        pad = _TISIPHONE_RING_SPEED * _TISIPHONE_RING_CLOCK_PAD
        lanes = []
        for tick in range(_TISIPHONE_RING_TICKS):
            for spoke, offset in _TISIPHONE_RING_RAYS:
                age = now - (start + tick * _TISIPHONE_RING_TICK + spoke * _TISIPHONE_RING_SPOKE_TIME)
                if age + step + _TISIPHONE_RING_CLOCK_PAD < 0:
                    continue  # not fired before the next decision
                # Allow later arrivals while keeping the nominal start of
                # the sweep.
                near = max(0.0, _TISIPHONE_RING_SPEED * (age - _TISIPHONE_RING_LATE_PAD) - pad)
                far = _TISIPHONE_RING_SPEED * max(0.0, age + step) + pad
                if near > _TISIPHONE_RING_RANGE:
                    continue
                if (far + margin < distance - _TISIPHONE_RING_REACH
                        or near - margin > distance + _TISIPHONE_RING_REACH):
                    continue
                ray = facing + offset
                lanes.append(_RangedZone(at, margin, ((math.sin(ray), math.cos(ray)),),
                                         forward_reach=min(far, _TISIPHONE_RING_RANGE), near=near))
        return lanes

    def _beam_dodge(self, row, windup, name, facing, position, dangers, landing):
        """Meg's beam fan: up close, dash through her once (the fan points
        forward from her and turns after the hero); otherwise, and after the
        dash, walk across its line."""
        distance, _, _, enemy = row
        angle = _bearing(row, facing)
        aim = aim_sector(angle)
        self.reflex_movement = True
        cue, age = (enemy.get("id"), enemy.get("name"), name), windup.get("ago") or 0.0
        self._note_stall(cue, position)
        away = (aim + _HALF_TURN) % AIM_SECTORS
        spent = self._dodge_cue is not None and self._dodge_cue[0] == cue and age >= self._dodge_cue[1]
        self._beam_left = _BEAM_VOLLEY_DECISIONS  # the volleys follow the pose (review)
        self._beam_from = (enemy.get("id"), enemy.get("name"))
        if (not spent and distance <= _BEAM_DASH_THROUGH and self._protective_dash_ready
                and self._previous_button != DASH and self._dash_clear(aim, landing)):
            self._dodge_cue = cue, age, aim + 1
            return aim + 1, DASH, aim
        if spent:
            self._dodge_cue = cue, age, self._dodge_cue[2]
        order = self._sidestep_order(angle, away, dangers)
        return self._walk_choice([s + 1 for s in order]), IDLE, aim

    def _chariot_pursuit(self, targets):
        """Track the drawn ram pose and the visible rush that follows it."""
        now = self._game_now
        samples, threats = {}, []
        for row in targets:
            distance, dx, dy, enemy = row
            ident = enemy.get("id")
            if enemy.get("name") not in _CHARIOTS or ident is None:
                continue
            if self._cue_view.lost_sight(ident):
                # Where it is and how it stands is not to be seen: only the
                # last sight of it is kept, for when it comes back.
                if ident in self._chariot_samples:
                    samples[ident] = self._chariot_samples[ident]
                continue
            origin = unit_position(enemy)
            pose = enemy.get("windup") or {}
            age = pose.get("ago", 0.0)
            if pose.get("name") == _CHARIOT_CUE and age < _CHARIOT_WINDUP + _CHARIOT_CHASE:
                # The pose stays drawn into the chase. A fresh pose can
                # replace the previous charge for the same Chariot.
                expires = now + _CHARIOT_WINDUP + _CHARIOT_CHASE - age
                release_near = age + self._decision_seconds >= _CHARIOT_WINDUP
                samples[ident] = origin, expires, now if release_near else -math.inf
                active = True
            elif not pose and ident in self._chariot_samples:
                previous, expires, moving_at = self._chariot_samples[ident]
                if now >= expires or moving_at == -math.inf:
                    continue
                elapsed = self._frame_delta_seconds
                if elapsed > 0:
                    mx, my = origin[0] - previous[0], origin[1] - previous[1]
                    closing = -(mx * dx + my * dy) > _CHARIOT_CLOSING_SPEED * elapsed * max(1.0, distance)
                    sprinting = math.hypot(mx, my) > _CHARIOT_RUSH_SPEED * elapsed
                    if closing or sprinting:
                        moving_at = now
                samples[ident] = origin, expires, moving_at
                # A ram can briefly slow at a wall before turning back. Keep
                # steering through that gap, including outside sword range.
                active = now - moving_at <= _CHARIOT_TURN_GRACE
            else:
                continue
            if active and distance <= _LUNGE_REACH[_CHARIOT_CUE]:
                threats.append(row)
        self._chariot_samples = samples
        if not threats:
            self._chariot_move = 0
        return threats

    def _chariot_other_windups(self, targets, facing):
        """Add other drawn attacks to the shared guard during a ram dodge."""
        zones = []
        for row in targets:
            enemy = row[3]
            cue = (enemy.get("windup") or {}).get("name")
            if not cue or enemy.get("name") in _CHARIOTS:
                continue
            name = enemy.get("name") or ""
            if cue == "ShadeSword_AttackSwordOverHeadPreAttack":
                zones.append(self._windup_escape_zone(row, facing, reach=900))
            elif cue in _LUNGE_REACH or cue in _WHIRL_RADIUS or cue in _BEAM_CUES:
                zones.append(self._windup_escape_zone(row, facing))
            elif name.startswith("ShadeSpearUnit"):
                # The leap can land short of or past the hero's current point.
                # Guard the approach and landing corridor along the drawn facing.
                zones.append(self._windup_escape_zone(row, facing, reach=400, clearance=210))
            elif name.startswith("FlurrySpawner"):
                # Give the drawn swarm space around its source during release.
                zones.append(_RangedZone(unit_position(enemy), 315))
        return zones

    def _chariot_escape(self, obs, position, facing, threats, hazards, fuses, check_reflex):
        def waits(row):
            """Seconds left of its drawn wind-up."""
            pose = row[3].get("windup") or {}
            return max(0.0, _CHARIOT_WINDUP - (pose.get("ago") or 0.0)) if pose.get("name") == _CHARIOT_CUE else 0.0

        def contact(row):
            """Seconds until this ram can hit him if he stays, or inf while it faces elsewhere."""
            if row[0] and row[3].get("angle") is not None and abs(math.remainder(
                    math.radians(row[3]["angle"]) - math.atan2(row[2], -row[1]), math.tau)) > math.radians(75):
                return math.inf
            return waits(row) + max(0.0, row[0] - _RAM_HITS_FROM) / _RAM_SPEEDS[row[3]["name"]]

        # The one that can hit him first; the nearest if none faces him.
        first = min(threats, key=contact)
        distance, dx, dy, enemy = first
        aim = aim_sector(_bearing(first, facing))
        # A winding Chariot can face away before it turns towards the hero.
        # Cross the current line between them, using the actual key movement
        # vectors (diagonals travel farther in X than in Y).
        if distance:
            ux, uy = -dx / distance, -dy / distance
        else:
            angle = math.radians(enemy.get("angle") or 0.0)
            ux, uy = math.cos(angle), -math.sin(angle)
        self._note_stall(("chariot ram", self._frame_room), position)
        _, grid, (aligned, mirror) = self._combat_approach.terrain_view(obs)
        start = planner.transform(position, mirror)
        traps = walkgraph.trap_zones(obs)
        landing = _landing_rows(hazards)
        stride = max(COMBAT_GUARD_STEP, _HERO_SPEED * self._decision_seconds + 45.0)
        directions = {move: combat_direction(move - 1) for move in range(1, AIM_SECTORS + 1)}

        def rank(move):
            x, y = directions[move]
            across, away = abs(ux * y - uy * x), ux * x + uy * y
            lateral = across >= 0.45 and away >= -0.25
            return lateral, move == self._chariot_move and lateral, across if lateral else away

        centres = [unit_position(row[3]) for row in threats]

        def endpoint(move, reach):
            x, y = directions[move]
            return position[0] + x * reach, position[1] + y * reach

        def terrain_clear(end):
            return ((not aligned or grid.terrain_step_clear(start, planner.transform(end, mirror)))
                    and _beam_step_clear(position, end, traps, fuses))

        def clear(move, reach):
            end = endpoint(move, reach)
            return terrain_clear(end) and all(
                _point_segment_distance(centre, position, end)
                >= min(math.dist(position, centre), _CHARIOT_CONTACT) - 1e-6
                for centre in centres)

        order = sorted(directions, key=rank, reverse=True)
        # Prefer terrain-checked moves, retrying previously blocked headings
        # only if all fresh ones fail. A shorter walk can still round a corner.
        order.sort(key=lambda move: move in self._failed_moves)
        dash_reach = self.config.dash_distance * _LANDING_FRACTIONS[-1]

        def through(move):
            """How far beside the Chariot this dash passes, or None if it leads away or is not safe.

            No limit: the ram turns after him, so it meets him all the same."""
            (x, y), (cx, cy) = directions[move], (first[1], first[2])
            length = math.hypot(x, y)
            ahead, beside = (x * cx + y * cy) / length, abs(x * cy - y * cx) / length
            end = endpoint(move, dash_reach)
            if (ahead <= 0 or not terrain_clear(end)
                    or any(_point_segment_distance(unit_position(row[3]), position, end)
                           < min(row[0], _CHARIOT_CONTACT) - 1e-6 for row in threats if row is not first)):
                return None
            return beside

        # A dash away from it, or before it runs, is wasted: the ram turns and
        # catches him while the dash recharges. Wait until one more decision
        # would be too late, then go through it: he cannot be hurt for 0.24 s,
        # and the ram ends (handoff 219).
        candidates = []
        if (contact(first) <= _RAM_DASH_LEAD + self._decision_seconds and waits(first) <= _RAM_EARLIEST
                and self._protective_dash_ready and self._previous_button != DASH):
            spears = [trap for trap in obs.get("traps") or () if isinstance(trap, dict) and self._phalanx_hot(trap)]
            wheels = [unit_position(unit) for unit in obs.get("enemies") or ()
                      if self._visible_flame_wheel(unit) and unit_position(unit) is not None
                      and (unit.get("windup") or {}).get("name") == _FLAME_WHEEL_POSE]

            def lands_clear(move):
                """Not under a hoplite's spear, in a Flame Wheel's blast or on a ballista's line."""
                ends = [endpoint(move, self.config.dash_distance * part) for part in _LANDING_FRACTIONS]
                return self._dash_clear(move - 1, landing) and not any(
                    self._on_bolt_line(end) or any(self._phalanx_contains(trap, end) for trap in spears)
                    or any(_flame_wheel_contains(end[0] - x, end[1] - y) for x, y in wheels) for end in ends)

            landings = [move for move in order if move not in self._failed_moves and lands_clear(move)]
            straight = {move: beside for move in landings if (beside := through(move)) is not None}
            candidates.extend((move, DASH) for move in sorted(straight, key=straight.get))
            candidates.extend((move, DASH) for move in landings if rank(move)[0] and clear(move, dash_reach))
        for reach in (stride, stride / 2):
            walks = [(move, IDLE) for move in order if clear(move, reach)]
            if walks:
                candidates.extend(walks)
                break
        if not candidates:
            # Between a wall and the Chariot, every open step can initially
            # get closer. Keep moving along the floor with the most clearance.
            tucked = [(min(math.dist(end, centre) for centre in centres), move) for move in order
                      if terrain_clear(end := endpoint(move, stride / 2))]
            tucked.sort(key=lambda option: option[0], reverse=True)
            candidates = [(move, IDLE) for _, move in tucked]
        fallback = None
        for move, button in candidates:
            action = move, button, aim
            checked = check_reflex(action, source=unit_position(enemy))
            if checked is None:
                return action
            if fallback is None:
                fallback = checked
        return fallback or (0, IDLE, aim)

    def _touchdown_reflex(self, targets, landing, facing, position):
        """Leave a Skull-Crusher's landing ellipse until its blast lands.

        The footprint is remembered from the drawn shadow until the blast
        lands, since the shadow fx ends about 0.15 s before it (handoff 150).
        North and south leave the ellipse in 0.6 of the east-west distance,
        so escapes are ranked by how far out of it each landing reaches.
        """
        if position is None:
            return None
        rows = {row[3].get("id"): row for row in targets if _is_crusher(row[3])}
        engaged = []
        for key, (origin, reach, lands, _) in self._touchdowns.items():
            gap = _touchdown_gap(position, origin)
            if key in rows and gap <= reach + 40:
                engaged.append((gap / reach, key, origin, reach, lands))
        if not engaged:
            return None
        _, key, origin, reach, lands = min(engaged, key=lambda zone: zone[0])
        row = rows[key]
        enemy = row[3]
        aim = aim_sector(_bearing(row, facing))
        self.reflex_movement = True
        enemy_key = (enemy.get("id"), enemy.get("name"))
        self._recovery_target = enemy_key
        cue, age = (*enemy_key, _CRUSHER_SHADOW), self._game_now - (lands - _TOUCHDOWN_LANDS)
        self._note_stall(cue, position)
        if _touchdown_gap(position, origin) > reach:
            return (0, IDLE, aim), row
        dx, dy = position[0] - origin[0], position[1] - origin[1]
        away = (aim_sector(math.atan2(-dy, dx)) if math.hypot(dx, dy) > 1
                else (aim + _HALF_TURN) % AIM_SECTORS)

        def score(sector):
            ux, uy = combat_direction(sector)
            stride = self.config.dash_distance
            gap = _touchdown_gap((position[0] + ux * stride, position[1] + uy * stride), origin)
            turn = abs((sector - away + _HALF_TURN) % AIM_SECTORS - _HALF_TURN)
            # Every landing well clear counts the same; then nearest to away.
            return -round(min(gap, reach + 60)), turn

        # Lava-safe landings first, by the lava pass's own dash test; otherwise
        # that pass turns a dash onto lava by angle, not by this ellipse.
        fan = sorted(range(AIM_SECTORS), key=lambda sector: (not self._lava_dash_ok(position, sector + 1),
                                                             *score(sector)))[:5]
        move, clear = self._pick_dash(self._untried(fan), landing, self._failed_moves)
        spent = (self._whirl_cue is not None and cue == self._whirl_cue[0]
                 and age >= self._whirl_cue[1])
        if spent:
            self._whirl_cue = cue, age
        if spent or not clear or not self._protective_dash_ready or self._previous_button == DASH:
            walks = ([s + 1 for s in fan if self._dash_clear(s, landing)]
                     + [s + 1 for s in fan if not self._dash_clear(s, landing)])
            return (self._walk_choice(walks), IDLE, aim), row
        self._whirl_cue = cue, age
        return (move, DASH, aim), row

    def _observe_touchdowns(self, raw_obs) -> None:
        """Remember each drawn Skull-Crusher shadow until its blast lands."""
        present = set()
        for enemy in raw_obs.get("enemies") or ():
            if not _is_crusher(enemy):
                continue
            present.add(enemy.get("id"))
            windup = enemy.get("windup") or {}
            origin = unit_position(enemy)
            if windup.get("name") == _CRUSHER_SHADOW and origin is not None:
                radius = _TOUCHDOWN_ELITE_RADIUS if "Elite" in enemy["name"] else _TOUCHDOWN_RADIUS
                lands = self._game_now - (windup.get("ago") or 0.0) + _TOUCHDOWN_LANDS
                self._touchdowns[enemy.get("id")] = origin, radius + _TOUCHDOWN_MARGIN, lands, self._frame_room
        self._touchdowns = {key: zone for key, zone in self._touchdowns.items()
                            if key in present and zone[3] == self._frame_room and self._game_now <= zone[2] + 1e-6}

    def _touchdown_step_safe(self, position, move, button) -> bool:
        """A final step or dash landing stays out of every remembered blast,
        or, from inside one, does not go deeper."""
        if not move:
            return True
        ux, uy = combat_direction(move - 1)
        strides = ([self.config.dash_distance * f for f in _LANDING_FRACTIONS] if button == DASH
                   else [COMBAT_GUARD_STEP])
        for origin, reach, _, _ in self._touchdowns.values():
            start = _touchdown_gap(position, origin)
            for stride in strides:
                end = _touchdown_gap((position[0] + ux * stride, position[1] + uy * stride), origin)
                if end <= reach and end < start:
                    return False
        return True

    def _guard_touchdowns(self, raw_obs, position, movement, button):
        """Keep the final heading, after every movement pass, out of a
        remembered blast. Turn to the nearest safe heading (lava-checked);
        else stand. The button is kept, so swings still go out (review)."""
        if not self._touchdowns or position is None or self._touchdown_step_safe(position, movement, button):
            return movement, button
        self.reflex_movement = True
        self._following_approach = self.approach_pulse = False
        view = self._lava_view
        # A turned heading must also pass the armed trap zones and, for walks,
        # the same lava gap veto _guard_lava applies (150 re-check review).
        trap_zones = walkgraph.trap_zones(raw_obs)
        for turn in (1, -1, 2, -2, 3, -3, 4):
            choice = (movement - 1 + turn) % AIM_SECTORS + 1
            if choice in self._failed_moves or not self._touchdown_step_safe(position, choice, button):
                continue
            reach = self.config.dash_distance if button == DASH else COMBAT_GUARD_STEP
            if not _beam_step_clear(position, LavaView.end(position, choice, reach), trap_zones, []):
                continue
            if button == DASH:
                if self._lava_dash_ok(position, choice):
                    return choice, button
            elif ((view is None or not view.intervals(position, view.end(position, choice, COMBAT_GUARD_STEP)))
                  and (self._gap_veto is None or self._gap_veto(choice))):
                if self._recent_lava_contact is None or self._lava_contact_clear(raw_obs, position, choice):
                    return choice, button
        # Never trade a lava escape for standing in magma (150 Codex re-check):
        # keep the chosen exit when no replacement also clears the pool.
        if movement and (self._leaving_lava or (view is not None and view.intervals(position, position))
                         or (raw_obs.get("hero") or {}).get("lava")):
            return movement, button
        return 0, IDLE if button == DASH else button

    def _guard_hydra_boulder(self, obs, position, movement, button, check_walk):
        """Walk out of the Summoner's aimed boulder and stay out until it lands."""
        if position is None or self._hydra_boulder is None or button == CALL:
            return movement, button
        origin, launch = self._hydra_boulder
        age = self._game_now - launch
        view = self._lava_view
        if (age >= _HYDRA_BOULDER_OVER or self._leaving_lava or self._emergency_move or self._brimstone_escape
                or view is None or view.intervals(position, position)):
            return movement, button

        reach = _HYDRA_BOULDER_REACH
        start = _touchdown_gap(position, origin)
        stride = _HERO_SPEED * max(_HYDRA_BOULDER_WALK_HOLD, self._held_decision_seconds)
        end = LavaView.end(position, movement, stride) if movement else position
        zone = _RangedZone(origin, reach, y_scale=_TOUCHDOWN_Y_SCALE)
        other_danger = any(other.clearance(position, position) < 1
                           for other in (*self._lava_ranged, *self._wave_lanes))
        pulse = False
        if button == DASH:
            landing = view.end(position, movement, self.config.dash_distance)
            if (not movement or other_danger or self._hydra_dart_dodge
                    or _touchdown_gap(landing, origin) >= min(start, reach)):
                return movement, button
            movement, button = 0, IDLE  # an inferred Slam must not spend a dash on the boulder
            self.reflex_movement = True
        if start >= reach:
            if other_danger or not movement or (
                    zone.clearance(position, end) >= 1 and not view.intervals(position, end)):
                return movement, button
            near = view.end(position, movement, COMBAT_GUARD_STEP)
            if button == IDLE and zone.clearance(position, near) >= 1 and not view.intervals(position, near):
                choice, attack, pulse = movement, button, True  # nearer, but no further than that
            else:
                # Stop on dry ground at the edge, still free to use the weapon.
                choice, attack = 0, button
        else:
            fuses = _fuse_rows(nearest_units(obs["hero"], obs.get("breakables") or []))
            # Keep the attack if there is still time for a dry walk after its
            # root. Pick a direction whose entire exit is clear of lava.
            def clear(move, guard):
                return (self._brimstone_step_clear(obs, position, move, guard, fuses)
                        and self._dash_clears_pits(obs, position, move, reach=guard)
                        and (check_walk is None or check_walk(move))
                        and (self._gap_veto is None or self._gap_veto(move))
                        and not self._enters_shot(position, move))

            left = max(0.0, _HYDRA_BOULDER_EARLY - age)
            x = position[0] - origin[0]
            y = (position[1] - origin[1]) / _TOUCHDOWN_Y_SCALE
            walks, short_walks = [], []
            for move in range(1, AIM_SECTORS + 1):
                if move in self._failed_moves:
                    continue
                dx, dy = combat_direction(move - 1)
                dy /= _TOUCHDOWN_Y_SCALE
                along, speed = x * dx + y * dy, dx * dx + dy * dy
                if along < -1e-6:
                    continue
                distance = (math.sqrt(along * along + speed * (reach * reach - start * start)) - along) / speed
                if clear(move, max(stride, distance)):
                    walks.append((distance, move))
                elif clear(move, max(COMBAT_GUARD_STEP, distance)):
                    short_walks.append((distance, move))
            choice, attack = movement, button
            in_time = left * _HERO_SPEED
            if short_walks and not any(travel <= in_time for travel, _ in walks) and (
                    not walks or any(travel <= in_time for travel, _ in short_walks)):
                walks, pulse = short_walks, True  # the long way round would come too late
            if walks:
                distance, walk = min(walks, key=lambda option: (round(option[0]), option[1] != movement))
                moves_freely = button == IDLE or button == ATTACK and rail.held(obs["hero"])
                if not pulse and moves_freely and any(move == movement and travel <= left * _HERO_SPEED
                                                      for travel, move in walks):
                    return movement, button
                delay = self._decision_seconds + (0 if moves_freely else 0.20)
                if (not pulse and button != IDLE and not (self.reflex_movement and movement)
                        and (not movement or not view.intervals(position, end))
                        and distance <= (left - delay) * _HERO_SPEED):
                    return movement, button
                choice, attack = walk, IDLE
            elif movement and not other_danger and view.intervals(position, end):
                choice = 0
            if (self._protective_dash_ready and self._previous_button != DASH
                    and 0.36 <= age <= 0.86
                    and (not walks or distance > left * _HERO_SPEED)):
                for move in sorted(range(1, AIM_SECTORS + 1), key=lambda move:
                                   -_touchdown_gap(view.end(position, move, self.config.dash_distance), origin)):
                    near = self.config.dash_distance * _LANDING_FRACTIONS[0]
                    far = self.config.dash_distance * _LANDING_FRACTIONS[-1]
                    if (move not in self._failed_moves
                            and zone.landing_clearance(view.end(position, move, near),
                                                       view.end(position, move, far)) >= 1
                            and clear(move, far) and self._lava_dash_ok(position, move)):
                        choice, attack = move, DASH
                        pulse = False
                        break
            if (age >= _HYDRA_BOULDER_EARLY - self._decision_seconds
                    and attack != DASH and not self._protective_dash_ready
                    and not any(travel <= left * _HERO_SPEED for travel, _ in walks)):
                self._call_danger = True
                self._call_zones = [*self._call_zones, zone]
        if pulse or (choice, attack) != (movement, button):
            self.reflex_movement = True
            self._following_approach = False
            self.approach_pulse = pulse
            self._opening_cast = None
            if pulse:
                self._stone_context = None  # a pickup would replace the timed walk
        return choice, attack

    def _dodge_petrify(self, raw_obs, position, movement, button, check_walk):
        """Dash through, or walk off, petrifying shots about to land (152).

        Only when the estimate says this action lets shots land and another
        saves at least half a shot. A dash waits until the first contact is
        close, since its invulnerability lasts 0.24 s. A swing, cast or held
        special is never given up, nor a move another pass insists on. Inside
        a drawn touchdown the escape already chosen stands: a blast costs 16
        HP, a shot 2.
        """
        shots = self._petrify_shots
        charging = self.nova_weave and button == SPECIAL  # worth 50 damage, not a stone gaze
        if (position is None or not shots.shots or not (button == IDLE or charging)
                or self._leaving_lava or self._emergency_move
                or self._brimstone_escape or (raw_obs.get("hero") or {}).get("lava")
                or self._spawn_walks is not None or self._hold_spawn_position or self._stall_origin is not None
                or self._sword_chain is not None
                or (self._following_approach and self._combat_approach.escalation_holding)
                or any(_touchdown_gap(position, origin) <= reach for origin, reach, _, _ in self._touchdowns.values())):
            return movement, button
        pulse = self.short_bank_pulse
        walking = movement and not pulse
        contacts = []
        expected = shots.landing(position, LavaView.end(position, movement, _HERO_SPEED * 0.2) if walking else position,
                                 0.2, contacts=contacts)
        if expected < _PETRIFY_WORTH_DODGING:
            return movement, button
        head = next((unit_position(enemy) for enemy in raw_obs.get("enemies") or ()
                     if (enemy.get("name") or "").startswith(petrify_shots.HEAD)), None)

        def rank(landed, end):
            # Between equal escapes, stay within reach of the Megagorgon.
            return round(landed, 2), max(0.0, math.dist(end, head) - 200.0) if head else 0.0

        hazards = nearest_units(raw_obs.get("hero") or {},
                                [*raw_obs.get("traps", []), *raw_obs.get("breakables", [])])
        fuses = _fuse_rows(hazards)
        trap_zones = walkgraph.trap_zones(raw_obs)
        headings = [move for move in range(1, AIM_SECTORS + 1)
                    if move not in self._failed_moves and move not in self._stall_headings]
        view = self._lava_view

        best, choice = (expected - _PETRIFY_GAIN, 0.0), None
        if self._protective_dash_ready and self._previous_button != DASH and min(contacts) <= _PETRIFY_DASH_LEAD:
            for move in headings:
                end = LavaView.end(position, move, self.config.dash_distance)
                if (not self._walk_clears_walls(raw_obs, position, move, self.config.dash_distance)
                        or not _beam_step_clear(position, end, trap_zones, fuses)
                        or not all(zone.clearance(end, end) >= 1 for zone in (*self._lava_ranged, *self._wave_lanes))
                        or not self._lava_dash_ok(position, move)
                        or not self._dash_clears_pits(raw_obs, position, move)
                        or not self._touchdown_step_safe(position, move, DASH)):
                    continue
                landed, reach = rank(shots.landing(position, end, petrify_shots.DASH_SECONDS, dash=True), end)
                if view is not None and view.intervals(position, end):
                    landed += _PETRIFY_WET
                if (landed, reach) < best:
                    best, choice = (landed, reach), (move, DASH)
        for move in headings:
            guard = LavaView.end(position, move, COMBAT_GUARD_STEP)
            if (not self._brimstone_step_clear(raw_obs, position, move, COMBAT_GUARD_STEP, fuses)
                    or not self._dash_clears_pits(raw_obs, position, move, reach=COMBAT_GUARD_STEP)
                    or (check_walk is not None and not check_walk(move))
                    or (self._gap_veto is not None and not self._gap_veto(move))
                    # The veto of a short bank pulse covers only that pulse.
                    or (pulse and view is not None and not view.walk_clear(
                        position, view.end(position, move, navigation.COMBAT_WALK_STEP), guard))
                    or (self._recent_lava_contact is not None
                        and not self._lava_contact_clear(raw_obs, position, move))
                    or not self._touchdown_step_safe(position, move, IDLE)):
                continue
            end = LavaView.end(position, move, _HERO_SPEED * 0.3)
            landed, reach = rank(shots.landing(position, end, 0.3), end)
            score = landed + 0.05, reach  # a dash wins a tie
            if score < best:
                best, choice = score, (move, IDLE)
        if choice is None:
            return movement, button
        self.reflex_movement = True
        self._following_approach = self.approach_pulse = False
        self._skirt_trail.clear()
        self._combat_approach.interrupt()
        if choice[1] == DASH:
            self._petrify_hold = self._game_now + _PETRIFY_DASH_HOLD, _PETRIFY_HOLD_DECISIONS
        return choice

    def _hold_for_petrify_dash(self, button):
        """No swing or cast while a petrify dash still protects him."""
        until, left = self._petrify_hold
        if button == DASH or not left:
            return button
        if self._game_now >= until - 1e-6:
            self._petrify_hold = -math.inf, 0
            return button
        self._petrify_hold = until, left - 1
        return IDLE

    def _lava_dash_ok(self, position, move) -> bool:
        """The dash test _guard_lava applies before it turns a dash."""
        view = self._lava_view
        if view is None or view.intervals(position, position):
            return True
        distance = self.config.dash_distance
        near, far = view.landing_span(position, move, distance)
        end = view.end(position, move, distance * planner.LAVA_DASH_FRACTIONS[-1])
        return ((not view.intervals(position, end) and view.landing_clear(near, far))
                or view.dash_clear(position, move, distance))

    def _windup_reflex(
        self, targets: list[UnitRow], hazards: list[UnitRow], facing: float,
        position: tuple[float, float] | None, *, far_punch: bool = True,
    ) -> tuple[tuple[int, int, int], UnitRow] | None:
        dangers, landing = _danger_rows(hazards), _landing_rows(hazards)
        boss_room = any(row[3].get("boss") for row in targets)
        # Every bolt cue still drawn keeps its state, even if a nearer attack
        # takes the reflex this decision (review).
        live_bolts = {(row[3].get("id"), (row[3].get("windup") or {}).get("name")) for row in targets
                      if (row[3].get("windup") or {}).get("name") in _BOSS_ROOM_REACH}
        try:
            return self._windup_reflex_rows(
                targets, dangers, landing, boss_room, live_bolts, facing, position, far_punch)
        finally:
            # A bolt cue that is no longer drawn forgets its dodge state. One
            # whose caster only left the view keeps it: coming back would
            # start a finished dodge again (162 review).
            for key in [k for k in self._bolt_origins
                        if k not in live_bolts and not self._cue_view.lost_sight(k[0])]:
                del self._bolt_origins[key]

    def _track_beam(self, targets):
        for row in targets:
            enemy = row[3]
            if ((enemy.get("windup") or {}).get("name") in _BEAM_CUES and row[0] <= _BEAM_REACH
                    and not (enemy.get("name") == "Harpy" and enemy.get("angle") is not None)):
                self._beam_left = _BEAM_VOLLEY_DECISIONS
                self._beam_from = (enemy.get("id"), enemy.get("name"))
                break

    def _windup_reflex_rows(self, targets, dangers, landing, boss_room, live_bolts, facing, position, far_punch):
        # Meg's beam is tracked even when a nearer wind-up takes this decision's
        # reflex: the volley orbit must still follow (review 028: a closer add
        # hid the beam for the whole volley).
        self._track_beam(targets)
        touchdown = self._touchdown_reflex(targets, landing, facing, position)
        if touchdown is not None:
            return touchdown
        for row in targets:
            distance, _, _, enemy = row
            windup = enemy.get("windup") or {}
            if (position is not None and windup.get("name") == _CRUSHER_SHADOW
                    and _is_crusher(enemy)):
                continue  # outside its landing ellipse: _touchdown_reflex let it go
            name = windup.get("name")
            if (self._frame_room[0] == tiny_vermin.ROOM and name == tiny_vermin.RAM_CUE
                    and enemy.get("name") == tiny_vermin.ENEMY and self._vermin.ram is not None):
                continue  # the dedicated reflex keeps its dash for contact
            if name == _SHIELD_PUNCH and enemy.get("name") == _SHIELD_ELITE:
                chain = self._shield_spins.get(enemy.get("id"))
                began = self._game_now - (windup.get("ago") or 0.0)
                if (began < self._shield_rests.get(enemy.get("id"), -math.inf)
                        or chain is not None and (chain.punch is not None or not chain.late
                        and distance <= self.config.attack_range  # a swing, not a cast from farther off
                        and self._attack_cooldown <= 0 and self._game_now - chain.began < _SHIELD_SWING)):
                    continue  # early enough to swing, or the short pose of the spin
            if name == _BULL_CHARGE and self._rush is not None:
                continue  # the dash is for his arrival (handoff 310)
            if name in _THESEUS_SPINS and self._spin is not None:
                continue  # kept with the other ranged threats until its last blow (handoff 229)
            if (name == _FLAME_WHEEL_POSE and (self._frame_room[0] or "").startswith("C_")
                    and enemy.get("name") in _FLAME_WHEEL_SPEEDS):
                continue  # the late collision guard leaves time for a swing during the wind-up
            if name in styx.CUES and self._in_styx() and position is not None:
                continue  # timed with the other ranged threats (handoff 237)
            if (name == _BLADE_CUE and position is not None and (blade := self._blades.get(enemy.get("id"))) is not None
                    and not blade.late and not self._cue_view.lost_sight(enemy.get("id"))):
                continue  # both its swings are timed (handoffs 232 and 260)
            if name == _SPEAR_THRUST and self._spear_timed(enemy):
                continue  # its hit is timed (handoff 221)
            if (name == _RAKER_START and enemy.get("name") in _RAKERS and position is not None
                    and enemy.get("id") is not None):
                continue  # the whole chain is kept with the other ranged threats (handoff 224)
            if name == _LOB_CHARGE and enemy.get("name") in _BOMBERS and distance <= _LOB_APPROACH_RANGE:
                continue  # Close or swing during the charge and save the dash for the visible release.
            if enemy.get("name") == "LightRangedElite" and name == _ELITE_WITCH_CHARGE:
                continue  # the sustained volley reflex also covers the released shots
            if (name == _SKULL_LUNGE and self._spawner_pursuit is not None
                    and self._decision_index - self._spawner_progress_at < _SKULL_LUNGE_PROGRESS_DECISIONS):
                continue
            if (enemy.get("name") == "Harpy" and enemy.get("angle") is not None
                    and (name in _BEAM_CUES or name == _MEG_LUNGE_CUE)):
                continue  # Meg's aimed lanes are scored with the other ranged threats.
            if (self._tisiphone_source is not None and enemy.get("name") == _TISIPHONE
                    and name == _TISIPHONE_LUNGE and enemy.get("angle") is not None):
                continue  # her lunge box and side-beam walls are scored with the ranged threats
            if (self._alecto_source is not None and enemy.get("name") == "Harpy2"
                    and name == "Fury2LungeCharge" and enemy.get("angle") is not None):
                continue  # Alecto's lunge lane is scored with the other ranged threats.
            if ((lunge := self._lunge_of(enemy)) is not None and name == lunge.cue and enemy.get("angle") is not None
                    and enemy.get("id") is not None and position is not None):
                continue  # its lane is kept with the other ranged threats until the lunge is over
            if name == _DIVE_CHARGE and enemy.get("name") in _DIVE_UNITS and position is not None:
                continue  # score the offset blast with the ranged threats
            if name in _BEAM_CUES and distance <= _BEAM_REACH:
                return self._beam_dodge(row, windup, name, facing, position, dangers, landing), row
            radius = _WHIRL_RADIUS.get(name, 0)
            reach = _LUNGE_REACH.get(name, 0) or (_BOSS_ROOM_REACH.get(name, 0) if boss_room else 0)
            if far_punch and name == _SHIELD_PUNCH and enemy.get("name") == _SHIELD_ELITE:
                reach = _SHIELD_PUNCH_REACH
            if name in _BOSS_ROOM_REACH and reach and position is not None:
                # A bolt flies straight: once 150 units across its line, go
                # back to the boss rather than walk out the whole charge (review).
                key = (enemy.get("id"), name)
                age = windup.get("ago") or 0.0
                caster = unit_position(enemy)
                origin, last_age, done, line = self._bolt_origins.get(key, (position, age, False, caster))
                if age < last_age:  # a new cast: start over (review)
                    origin, done, line = position, False, caster
                if line is not None and not done:
                    # Clear once 150 units off the line from the caster to
                    # where the hero stood at the cast (review: plain distance
                    # counted a walk along the line).
                    ux, uy = origin[0] - line[0], origin[1] - line[1]
                    length = math.hypot(ux, uy) or 1.0
                    offset = abs((position[0] - line[0]) * uy - (position[1] - line[1]) * ux) / length
                    done = offset >= _BOLT_REFLEX_CLEARANCE
                self._bolt_origins[key] = (origin, age, done, line)
                if done:
                    continue
            if not (radius and distance <= radius + 40 or reach and distance <= reach):
                continue
            angle = _bearing(row, facing)
            aim = aim_sector(angle)
            self.reflex_movement = True
            enemy_key = (enemy.get("id"), enemy.get("name"))
            self._recovery_target = enemy_key
            cue, age = (*enemy_key, name), windup.get("ago") or 0.0
            away = (aim + _HALF_TURN) % AIM_SECTORS
            self._note_stall(cue, position)
            if radius:
                if distance > radius:
                    return (0, IDLE, aim), row
                # One dash per wind-up: live 2026-11-27 this branch re-dashed
                # every other decision while the pose lasted. Afterwards walk
                # out of the radius.
                move, clear = self._pick_dash(
                    self._untried([(away + turn) % AIM_SECTORS for turn in (0, 1, -1, 2, -2)]), landing,
                    self._failed_moves)
                spent = (self._whirl_cue is not None and cue == self._whirl_cue[0]
                         and age >= self._whirl_cue[1])
                if spent:
                    self._whirl_cue = cue, age
                if spent or not clear or not self._protective_dash_ready or self._previous_button == DASH:
                    # The cue is marked spent only by an actual dash, so a
                    # blocked or cooling dodge is retried next decision. Walk
                    # out, clear landings first, past any walled direction.
                    fan = [(away + turn) % AIM_SECTORS for turn in (0, 1, -1, 2, -2)]
                    walks = ([s + 1 for s in fan if self._dash_clear(s, landing)]
                             + [s + 1 for s in fan if not self._dash_clear(s, landing)])
                    return (self._walk_choice(walks), IDLE, aim), row
                self._whirl_cue = cue, age
                return (move, DASH, aim), row

            if self._dodge_cue is not None:
                last_cue, last_age, move = self._dodge_cue
                if cue == last_cue and age >= last_age:
                    # Keep crossing until the lunge fires, past any wall.
                    attack_axis = math.radians(enemy["angle"]) if enemy.get("angle") is not None else angle
                    others = [s + 1 for s in self._sidestep_order(attack_axis, away, dangers) if s + 1 != move]
                    self._dodge_cue = cue, age, move
                    return (self._walk_choice([move, *others]), IDLE, aim), row
            attack_axis = math.radians(enemy["angle"]) if enemy.get("angle") is not None else angle
            # A dash never turns back into a wall this cue's walk found (review).
            order = self._untried(self._sidestep_order(attack_axis, away, dangers))
            move, clear = self._pick_dash(order, landing, self._failed_moves)
            walks = [move, *(s + 1 for s in order if s + 1 != move)]
            shield_punch = name == _SHIELD_PUNCH and enemy.get("name") == _SHIELD_ELITE
            if (not clear or name == _LOB_CHARGE or distance > _DASH_WITHIN.get(name, math.inf)
                    or age < _DASH_FROM_AGE.get(name, 0.0)
                    or shield_punch and (age < _SHIELD_CHARGE - 0.10 or distance > _SHIELD_CLEAR)):
                if shield_punch:
                    # He turns with the hero until the punch, so a step aside
                    # gains nothing: out of its reach, or the dash goes on the
                    # punch and is missing for the spin.
                    fan = [(away + turn) % AIM_SECTORS for turn in (0, 1, -1, 2, -2)]
                    walks = ([s + 1 for s in fan if self._dash_clear(s, landing)]
                             + [s + 1 for s in fan if not self._dash_clear(s, landing)])
                # No safe landing, or far enough to walk across the line. The
                # cue is not stored, so distance and landing are re-read next
                # decision (review: a Numbskull closing to 80 kept the walk).
                return (self._walk_choice(walks), IDLE, aim), row
            if not self._protective_dash_ready or self._previous_button == DASH:
                # Walk now, dash once the cooldown ends.
                return (self._walk_choice(walks), IDLE, aim), row
            self._dodge_cue = cue, age, move
            if position is not None:
                self._sidestep = position, move, 2
            return (move, DASH, aim), row

        self._dodge_cue = None
        self._whirl_cue = None
        if self._walk_cue is not None and self._walk_cue[0] not in ("beam fire", "ranged", "alecto saw", "alecto cloud"):
            self._walk_cue = None
        return None

    def _circle_beam_source(self, movement: int, button: int, obs: dict,
                            position: tuple[float, float] | None) -> int:
        """Through Meg's volleys (each re-aimed at the hero), keep moving
        round her in one sense. Counted on every decision after the cue;
        a reflex (lunge, whirl, the beam's own dash) keeps its movement, and
        the trap filter still applies afterwards (review).

        Not when a swing is ready and she is in reach: the swing needs him
        facing her (45 degrees) and the orbit turns him away, so the
        ordinary decision (turn, swing) runs; the orbit fills the recovery
        between swings. It counts as a reflex, so UnstickPolicy cannot turn
        it into a walk along her firing line; a wall reverses the orbit."""
        self._beam_left -= 1
        if self.reflex_movement or button in (DASH, ATTACK, SPECIAL) or position is None:
            return movement
        source = next((e for e in obs.get("enemies", [])
                       if (e.get("id"), e.get("name")) == self._beam_from and unit_position(e) is not None), None)
        if source is None:
            return movement
        distance = math.hypot(source["x"] - position[0], source["y"] - position[1])
        if distance <= self.config.attack_range and self._attack_cooldown <= 1:
            return movement  # a swing is due: let the ordinary decision face her
        if (self.infer_stalls and self._orbit_move and self._previous_move == self._orbit_move
                and self._previous_position is not None
                and _along(self._previous_position, position, self._orbit_move - 1) < 5):
            self._strafe_side = -self._strafe_side  # a wall stopped the orbit
        bearing = math.atan2(-(source["y"] - position[1]), source["x"] - position[0])
        self._orbit_move = aim_sector(bearing + self._strafe_side * math.pi / 2) + 1
        self.reflex_movement = True
        self._orbited = True
        return self._orbit_move

    @staticmethod
    def _nova_worthwhile(targets: list[UnitRow], fuses: list[UnitRow], aim: int) -> bool:
        angle = aim * SECTOR_ANGLE
        cos, sin = math.cos(angle), math.sin(angle)
        nearby = []
        for _, dx, dy, unit in targets:
            along = dx * cos - dy * sin - _NOVA_BARREL
            across = dx * sin + dy * cos
            if (along / _NOVA_X) ** 2 + (across / _NOVA_Y) ** 2 <= 1 and unit.get("los") is not False:
                nearby.append(unit)
        # Conservatively guard an urn anywhere inside the full reach
        # (446 units along the aim plus 80 of barrel offset).
        if any(distance <= 530 for distance, *_ in fuses):
            return False
        return len(nearby) >= 2 or any((unit.get("armorFrac") or 0) > 0 for unit in nearby)

    def _keep_off_traps(self, movement: int, position: tuple[float, float] | None, obs: dict) -> int:
        """Movement filter for armed plates and axes: step off one the hero
        stands on, and never step onto one; the swing and aim are untouched.

        Live 2026-11-27 (v13, A_Combat10 at depth 5): as a full reflex that
        returned no swing, the plate skirt held 1493 of 1759 decisions among
        the plates round an elite Lout; the hero took 143 and died with 8 kills.
        A plate fires at a unit within 100 (SpikeTrap AIAttackDistance), 0.2 s
        later; an armed axe sweeps about 160 round its post. Going round a
        plate keeps one side until past it (review: alternating sides
        re-created the A_Combat04 oscillation), and directions a wall has
        stopped during the current cue are not chosen to step off.
        """
        zones = walkgraph.trap_zones(obs)
        if position is None or not zones:
            self._reset_skirt()
            self._exit.clear()
            return movement
        if self._skirt is not None and all((z[0], z[1]) != self._skirt[1] for z in zones):
            self._reset_skirt()  # the plate it was going round is gone (disabled)
        reflex_moving = self.reflex_movement and movement != 0
        if reflex_moving:
            # A dodge moves the hero in ways the skirt did not choose: the
            # loop trail starts afresh after it, on every path below (review:
            # two dodges read as a loop; a dodge off a plate returned early).
            self._skirt_trail.clear()

        def inside(x, y):
            return any(math.hypot(x - tx, y - ty) <= radius for tx, ty, radius in zones)

        def step(sector):
            ux, uy = math.cos(sector * SECTOR_ANGLE), -math.sin(sector * SECTOR_ANGLE)
            return position[0] + ux * COMBAT_GUARD_STEP, position[1] + uy * COMBAT_GUARD_STEP

        def crosses(sector, zone):
            return _point_segment_distance(zone[:2], position, step(sector)) <= zone[2]

        def blocked(sector):
            return any(crosses(sector, zone) for zone in zones)

        walled = self._failed_moves if self._walk_cue is not None else set()
        if not inside(*position):
            self._exit.clear()
        if inside(*position):
            # Stepping off, judged against every plate's true trigger (zone
            # radius minus the planning margin), so that stepping off one
            # cannot land on the next (review 028: a ping-pong between two
            # plates). The rules are in walkgraph.step_off.
            true_zones = [(zx, zy, radius - walkgraph.TRAP_MARGIN) for zx, zy, radius in zones]
            tx, ty, _ = min(zones, key=lambda t: math.hypot(position[0] - t[0], position[1] - t[1]) - t[2])
            away = aim_sector(math.atan2(-(position[1] - ty), position[0] - tx))
            heading = movement - 1 if movement else away
            # Directions no wall has stopped during this cue, the heading asked
            # for first; all of them if every one has been stopped.
            order = [(heading + turn) % AIM_SECTORS for turn in (0, 1, -1, 2, -2, 3, -3, 4)]
            sectors = [s for s in order if s + 1 not in walled] or order
            last = (math.dist(position, self._previous_position)
                    if self._previous_position is not None else None)
            # The rule the navigator's final guard uses too (review 028).
            return walkgraph.step_off(position, true_zones, sectors, COMBAT_GUARD_STEP, self._exit, last) + 1
        if self._skirt is not None:
            away_from = math.hypot(position[0] - self._skirt[1][0], position[1] - self._skirt[1][1])
            if away_from > 450 or (self._skirt_commit == 0 and away_from > 300):
                # Well past that plate; a commitment is kept through its
                # detour but not 450 away from it (review 028).
                self._reset_skirt()
        looped = False
        if self._skirt is not None and not reflex_moving:
            # Every other decision while going round counts for loop detection
            # (a back-step and a free step forward alternate, review sweep).
            # Back near any saved position after real movement since: a loop
            # of any period up to the trail (review 028 found 4-step cycles);
            # checked before this position is saved (review). Standing through
            # a swing's recovery is not one.
            trail = [*self._skirt_trail, position]
            for i in range(len(trail) - 3, -1, -1):
                walked = sum(math.dist(a, b) for a, b in zip(trail[i:], trail[i + 1:]))
                if math.dist(position, trail[i]) < 30 and walked > 40:
                    looped = True
                    break
            self._skirt_trail.append(position)
            if looped:
                # Looping: go round the other way, and keep going round for
                # a few decisions even when the way forward looks free.
                self._skirt = (-self._skirt[0], self._skirt[1])
                self._skirt_trail.clear()
                self._skirt_commit = SKIRT_COMMIT
        # A dodge or escape whose own step is trap-clear is not overridden
        # by the commitment (review).
        reflex_clear = (self.reflex_movement and movement != 0 and movement not in walled
                        and not blocked(movement - 1))  # and not a known wall (review)
        committed = self._skirt is not None and self._skirt_commit > 0 and movement != 0 and not reflex_clear
        if committed:
            self._skirt_commit -= 1
        if movement == 0 or (not committed and not blocked(movement - 1)):
            return movement
        # Go round the zone in its way on a tangent, in one sense chosen once
        # per plate (the side the heading leans), until well past it.
        # The zone the step enters, not merely the closest (review 028); while
        # committed to going round, the zone being skirted.
        entered = [z for z in zones if crosses(movement - 1, z)]
        if committed and not entered:
            # The step enters no zone: keep going round the committed one
            # rather than any nearby plate. A step that does enter a zone goes
            # round that one (review 028).
            entered = [z for z in zones if (z[0], z[1]) == self._skirt[1]]
        entered = entered or zones
        tx, ty, _ = min(entered, key=lambda t: math.hypot(position[0] - t[0], position[1] - t[1]) - t[2])
        to_zone = math.atan2(-(ty - position[1]), tx - position[0])
        if self._skirt is None:
            lean = math.remainder((movement - 1) * SECTOR_ANGLE - to_zone, math.tau)
            self._skirt = (1 if lean >= 0 else -1, (tx, ty))
        elif self._skirt[1] != (tx, ty):
            # On to another zone while still going round: keep the sense
            # (review: re-choosing it per plate looped between two plates).
            self._skirt = (self._skirt[0], (tx, ty))
        sense = self._skirt[0]
        # The chosen side first; if another zone closes it, the other side
        # (and keep that one from now on) rather than stand (review).
        # Round the zone on either side before any step back: a back-step
        # alternated with a free step forward (review sweep).
        order = ((sense, 110), (sense, 90), (-sense, 110), (-sense, 90),
                 (sense, 135), (-sense, 135), (sense, 160), (-sense, 160))
        if committed:
            # While committed, back away on the committed side before giving
            # up on it: swinging to the other side re-entered the pocket the
            # loop came from (review 028 sweep, case 154).
            order = ((sense, 110), (sense, 90), (sense, 135), (sense, 160),
                     (-sense, 110), (-sense, 90), (-sense, 135), (-sense, 160))
        for side, offset in order:
            sector = aim_sector(to_zone + side * math.radians(offset))
            if sector + 1 not in walled and not blocked(sector):
                if looped:
                    # The decision that broke the loop keeps its new sense and
                    # commitment even when backing out goes the other way
                    # (review 028: reverting here left the loop unbroken).
                    self._skirt = (sense, (tx, ty))
                    return sector + 1
                if committed and side != sense:
                    self._skirt_commit = 0  # blocked on the committed side: end it, do not swing back
                self._skirt = (side, (tx, ty))
                return sector + 1
        if committed and not blocked(movement - 1) and movement not in walled:
            self._skirt_commit = 0  # no detour left: take the clear step asked for (review)
            return movement
        return 0

    def _reset_skirt(self) -> None:
        self._skirt = None
        self._skirt_trail.clear()
        self._skirt_commit = 0

    def _beam_fire_move(
        self, obs: dict, target: UnitRow, position: tuple[float, float],
        angle: float, aim: int, fuses: list[UnitRow],
    ) -> int:
        enemy = target[3]
        key = (enemy.get("id"), enemy.get("name"))
        cue = self._beam_fire_cues.get(key)
        if cue is None:
            # Keep the initial source-to-hero bearing as a reference for this
            # reflex. A fresh bearing through the moving hero would erase the
            # distance gained by the preceding step.
            cue = _BeamFireCue(position, (math.sin(angle), math.cos(angle)), enemy["beamFiredAgo"])
            self._beam_fire_cues[key] = cue
            if self._walk_cue == ("beam fire", key):
                self._walk_cue = None
        self._note_stall(("beam fire", key), position)
        self.reflex_movement = self._beam_fire_escape = True

        zones = walkgraph.trap_zones(obs)
        fan = [(aim + offset) % AIM_SECTORS for offset in (2, -2, 1, 3, -1, -3)]
        axial = [aim, _away(aim) - 1]
        ends = {sector: _walk_endpoint(position, sector + 1, COMBAT_GUARD_STEP)
                for sector in range(AIM_SECTORS)}
        start = cue.offset(position)
        offsets = {sector: cue.offset(end) for sector, end in ends.items()}
        ranks = {sector: cue.step_rank(start, end) for sector, end in offsets.items()}
        candidates = fan + [sector for sector in axial if ranks[sector] < 3]
        clear = [sector for sector in candidates if _beam_step_clear(position, ends[sector], zones, fuses)]
        fresh = [sector for sector in clear if sector + 1 not in self._failed_moves]
        chosen = min(fresh, key=ranks.get, default=None)

        if chosen is None or ranks[chosen] > 0:
            # While on a plate, the planning margin can block an exit that
            # clears the true triggers. Keep a parallel exit as a last resort.
            true_zones = [(x, y, radius - walkgraph.TRAP_MARGIN) for x, y, radius in zones]
            held = [zone for zone in true_zones if math.dist(position, zone[:2]) <= zone[2]]
            if held:
                others = [zone for zone in true_zones if zone not in held]
                exits = [sector for sector in [*fan, *axial]
                         if sector + 1 not in self._failed_moves
                         and _beam_step_clear(position, ends[sector], others, fuses)
                         and all(math.dist(ends[sector], zone[:2]) > math.dist(position, zone[:2])
                                 for zone in held)]
                best_exit = min((ranks[sector] for sector in exits), default=4)
                if best_exit < (ranks[chosen] if chosen is not None else 4):
                    best_sectors = [sector for sector in exits if ranks[sector] == best_exit]
                    last = (math.dist(position, self._previous_position)
                            if self._previous_position is not None else None)
                    chosen = walkgraph.step_off(position, true_zones, best_sectors,
                                                COMBAT_GUARD_STEP, self._exit, last)

        if chosen is None:
            chosen = min(clear, key=ranks.get, default=None)
        if chosen is None:
            return 0
        if abs(offsets[chosen]) > 1e-6:
            cue.side = 1 if offsets[chosen] > 0 else -1
        return chosen + 1

    def _raker_zones(self, targets, position, *, pressed=False, in_lava=False):
        """The reach of each Bone-Raker's running chain of strikes, from its
        first drawn pose until the last strike (handoff 224).

        He stood in it: of 125 chains 52 hit him. Returns the circles near
        enough to matter for this decision, and whether a strike comes that
        only a dash can still meet. In lava (`in_lava`) none: it burns him
        meanwhile. `pressed`: he stands in another threat, which comes first."""
        now, before, self._raker_chains = self._game_now, self._raker_chains, {}
        drawn = set()
        for row in targets:
            enemy = row[3]
            if (enemy.get("name") not in _RAKERS or enemy.get("id") is None
                    or self._cue_view.lost_sight(enemy["id"])):
                continue
            key, pose = (enemy["id"], enemy["name"]), enemy.get("windup") or {}
            drawn.add(key)
            name, fired, chain = pose.get("name"), enemy.get("firedAgo"), before.get(key)
            began = now - (pose.get("ago") or 0.0)
            if name == _RAKER_START and (chain is None or began - chain.began > 0.12):
                chain = _RakerChain(began, now, unit_position(enemy), late=bool(pose.get("late")))
            elif name == _RAKER_AGAIN and (chain is None or chain.late):
                # The second pose of the chain or a later one: he can't tell.
                # The next strike comes 0.1 s after each, and _RAKER_QUIET ends it.
                chain = _RakerChain(began - _RAKER_SECOND, now, unit_position(enemy))
            if chain is None:
                continue
            chain.origin = unit_position(enemy)
            if name in (_RAKER_START, _RAKER_AGAIN) or chain.away:
                chain.sign = now  # back in view it has as long as any other to show a sign
            elif fired is not None and now - fired > chain.sign:
                chain.sign = now - fired
                if chain.late:
                    chain.began, chain.late = chain.sign - _RAKER_STRIKES[0], False
            chain.away = False
            self._raker_chains[key] = chain
        for key, chain in before.items():
            # Not drawn: it fell before his eyes, or it left the picture and
            # stays where he last saw it. Whether it still has a row must not
            # be asked (hard rule 5).
            if key not in drawn and (chain.away or not self._fell(chain.origin)):
                chain.away = True
                self._raker_chains[key] = chain
        for key, chain in list(self._raker_chains.items()):
            if (now > chain.began + _RAKER_STRIKES[-1] + 0.05
                    or not chain.away and now - chain.sign > _RAKER_QUIET):
                del self._raker_chains[key]
        if position is None or in_lava:
            return [], False
        zones, urgent = [], False
        reach = max(self.config.dash_distance * _LANDING_FRACTIONS[-1],
                    _HERO_SPEED * self._decision_seconds + COMBAT_GUARD_STEP)
        latest = max(_SPEAR_DASH[1], _SPEAR_DASH[0] + self._decision_seconds)
        for chain in self._raker_chains.values():
            distance = math.dist(position, chain.origin)
            if distance >= _RAKER_CLEAR + reach:
                continue  # no step of his can enter it: it must not change what he does
            nth, left = next(((nth, chain.began + at - now) for nth, at in enumerate(_RAKER_STRIKES)
                              if chain.began + at - now >= _SPEAR_DASH[0]), (0, math.inf))
            if pressed:
                # He stands in something else as well. Only a strike about to
                # come counts then, and only as far as it reaches.
                if left <= latest + self._decision_seconds or chain.late:
                    zones.append(_RakerZone(chain.origin, _RAKER_HITS))
            else:
                zones.append(_RakerZone(chain.origin, _RAKER_CLEAR))
            away = distance + _HERO_SPEED * (left - 0.05)
            if nth:  # it follows each strike for 0.3 s, and stands in the first pose
                away -= _RAKER_CLOSES * max(0.0, left - 0.1)
            urgent |= left <= latest and away < _RAKER_HITS or chain.late and distance < _RAKER_HITS
        return zones, urgent

    def _asphodel_threats(self, position, obs, targets):
        """Track whole volleys and brief blasts from visible enemy observations."""
        threats = []
        late_dive = False
        dive_charges, lob_sources, spread_charges, spread_ages = {}, {}, {}, {}
        death_track = {}
        pitcher_samples = {}
        now = self._game_now
        asphodel = (self._frame_room[0] or "").startswith("B_")
        if position is None:
            return threats, late_dive

        for row in targets:
            enemy = row[3]
            name, ident = enemy.get("name"), enemy.get("id")
            key = ident, name
            origin = unit_position(enemy)
            if ident is not None:
                prev_pos = self._death_track.get(ident)
                vel = (0.0, 0.0)
                if prev_pos is not None and now > prev_pos[0]:
                    inv_dt = 1.0 / (now - prev_pos[0])
                    vel = ((origin[0] - prev_pos[1]) * inv_dt, (origin[1] - prev_pos[2]) * inv_dt)
                death_track[ident] = (now, origin[0], origin[1], vel[0], vel[1])
            pose = enemy.get("windup") or {}
            fired = enemy.get("firedAgo")
            missing = not pose and fired is None
            if name in _DIVE_UNITS:
                health = enemy.get("hpFrac")
                if ident is not None and health is not None and health <= 0.25:
                    lob_sources[ident] = (origin, _DEATH_LOB_RADIUS, _DEATH_LOB_WINDOW, False)
                charge = self._dive_charges.get(key)
                if pose.get("name") == _DIVE_CHARGE:
                    charge = now, pose.get("ago") or 0
                    charging = True
                else:
                    charging = missing and charge is not None and now - charge[0] <= _ASPHODEL_CUE_GRACE
                released = (charge is not None and fired is not None and fired <= _DIVE_RELEASE
                            and -_FRAME_SECONDS <= now - fired - charge[0] <= _ASPHODEL_CUE_GRACE)
                if charging or released:
                    # The barrel is ahead of the attacker. During the charge
                    # the blast can turn towards the hero when the pose ends.
                    axis = (_bearing(row, 0.0) + math.pi if charging or enemy.get("angle") is None
                            else math.radians(enemy["angle"]))
                    impact = (origin[0] + _DIVE_BARREL * math.cos(axis),
                              origin[1] - _DIVE_BARREL * math.sin(axis))
                    blast = _RangedZone(impact, _DIVE_RADIUS, y_scale=0.8 if charging else 0.68)
                    if charging:
                        dive_charges[key] = charge
                        threats.append(blast)
                        age = charge[1] + now - charge[0]
                        late_dive |= age >= 0.55 and blast.clearance(position, position) < 1
                    else:
                        self._asphodel_blasts.append((blast, now + _DIVE_RELEASE - fired))
            elif asphodel and name in _BOMBERS:
                health = enemy.get("hpFrac")
                if ident is not None and enemy.get("armorFrac") is None and health is not None and health <= 0.70:
                    lob_sources[ident] = (origin, _DEATH_DROP_RADIUS, _DEATH_DROP_WINDOW, True)
            elif asphodel and name in _PITCHER_UNITS:
                health = enemy.get("hpFrac")
                if ident is not None and enemy.get("armorFrac") is None and health is not None and health <= 0.70:
                    lob_sources[ident] = (origin, _DEATH_LOB_RADIUS, _DEATH_LOB_WINDOW, True)
                facing = math.radians(enemy["angle"]) if enemy.get("angle") is not None else None
                prev = self._pitcher_samples.get(key)
                old_age = prev[2] if prev is not None else None
                dt = now - prev[0] if prev is not None else _DECISION_GAME_SECONDS
                line = prev[3] if prev is not None and math.dist(origin, prev[1]) <= _PITCHER_STEP else None
                thrown = line  # the line of a throw between the two looks
                if pose.get("name") == _PITCHER_CHARGE and facing is not None:
                    ago = pose.get("ago") or 0.0
                    if line is None or line[0] < now - ago:
                        since = now - ago  # the first look at this pose
                    else:
                        since = line[3] if abs(math.remainder(line[2] - facing, math.tau)) <= 0.02 else now
                    line = now, origin, facing, since
                    if thrown is None and fired is not None and ago > fired:
                        thrown = line  # he sees it only now, its charge still drawn
                    if row[0] <= _PITCHER_RANGE:
                        # The picture can show one long pose while the charge begins
                        # anew. Then only the turn to him tells when the throw can come.
                        due = max(_PITCHER_RELEASE - ago, _PITCHER_LOCKED - (now - since))
                        late_dive |= self._add_pitch(threats, origin, facing, max(0.0, due), position) and due > -0.1
                pitcher_samples[key] = (now, origin, fired, line)
                if (fired is not None
                        # A unit first seen with an old shot is no news. One seen
                        # before without a shot fired since that sample.
                        and fired <= (_PITCHER_FIRST_RELEASE if prev is None
                                      else dt + _FRAME_SECONDS if old_age is None
                                      else max(_PITCHER_RECENT_FIRE, dt + _FRAME_SECONDS))
                        and (old_age is None or fired < old_age
                             or (dt > 0.35 and fired < dt - 0.10 and fired + 0.08 < old_age + dt))):
                    launch = now - fired
                    start, axis = origin, facing if facing is not None else _bearing(row, 0.0) + math.pi
                    if thrown is not None and launch - thrown[0] <= _PITCHER_POSE_GONE:
                        start, axis = thrown[1:3]
                    if not any(shot[3] == key and abs(shot[2] - launch) <= _ASPHODEL_CUE_GRACE
                               for shot in self._pitcher_shots):
                        self._pitcher_shots.append((start, axis, launch, key))
            elif name in _SPREAD_CHARGE_TIMES:
                # The Spreader locks its heading during the drawn charge.
                # Retain this sample over a cue gap and track each visible
                # release independently, including each tick of an elite burst.
                axis = math.radians(enemy["angle"]) if enemy.get("angle") is not None else None
                charge = self._spread_charges.get(key)
                if pose.get("name") == _SPREAD_CHARGE and axis is not None:
                    charge = now, pose.get("ago") or 0, origin, axis
                elif not (missing and charge is not None and now - charge[0] <= _ASPHODEL_CUE_GRACE):
                    charge = None
                if charge is not None:
                    spread_charges[key] = charge
                    seen, age, charge_origin, charge_axis = charge
                    windup_left = max(0.0, _SPREAD_CHARGE_TIMES[name] - age - (now - seen))
                    self._pellet_lanes.extend(self._spread_lanes(charge_origin, charge_axis, -windup_left))
                    self._add_fan(charge_origin, charge_axis, -windup_left)
                elif fired is not None:
                    if axis is not None and fired <= 0.25 and fired < self._spread_ages.get(key, math.inf):
                        self._spread_shots.append((origin, axis, now - fired))
                    spread_ages[key] = fired

        kept_blasts = []
        present = {enemy.get("id") for enemy in obs.get("enemies", [])} if "enemies" in obs else set()
        for blast, end in self._asphodel_blasts:
            owner = self._asphodel_blast_owners.get(id(blast))
            if now < end and (owner is None or owner not in present):
                kept_blasts.append((blast, end))
            else:
                self._asphodel_blast_owners.pop(id(blast), None)
        self._asphodel_blasts = kept_blasts

        if "enemies" in obs:
            hero = obs.get("hero") or {}
            room_name = (obs.get("room") or {}).get("name") or ""
            for key, (origin, radius, window, dash_on_spawn) in self._death_lob_sources.items():
                if key not in present:
                    if self._cue_view.lost_sight(key):
                        continue  # he found nobody where he last saw it: no death
                    # Skip disappearing units near or outside the camera's padded
                    # view edge (including leaping units moving out of view) so
                    # an off-screen filter cull never triggers a false death blast.
                    track = self._death_track.get(key)
                    predicted = origin
                    if track is not None:
                        dt_gap = min(max(now - track[0], 0.0), 0.75)
                        predicted = (origin[0] + track[3] * dt_gap, origin[1] + track[4] * dt_gap)
                    if (not _in_view(hero, room_name, {"x": origin[0], "y": origin[1]},
                                     margin=_VIEW_EDGE_MARGIN - 100.0, view=obs.get("view"))
                            or not _in_view(hero, room_name, {"x": predicted[0], "y": predicted[1]},
                                            margin=_VIEW_EDGE_MARGIN, view=obs.get("view"))):
                        continue
                    # The bridge drops the defeated unit before exporting a
                    # projectile. Its near-empty bar and disappearance are
                    # the observable proxy for the vertical death drop/lob.
                    blast = _RangedZone(origin, radius, y_scale=0.68)
                    self._asphodel_blasts.append((blast, now + window))
                    self._asphodel_blast_owners[id(blast)] = key
                    if dash_on_spawn and blast.clearance(position, position) < 1:
                        self._death_bomb_dash_until = max(self._death_bomb_dash_until, now + 0.25)
        self._dive_charges, self._death_lob_sources = dive_charges, lob_sources
        self._death_track = death_track
        self._spread_charges, self._spread_ages = spread_charges, spread_ages
        self._pitcher_samples = pitcher_samples
        threats.extend(blast for blast, _ in self._asphodel_blasts)
        if now <= self._death_bomb_dash_until:
            if any(blast.clearance(position, position) < 0.75
                   or (self._decision_seconds > 0.15 and blast.clearance(position, position) < 1)
                   for blast, _ in self._asphodel_blasts):
                late_dive = True
        self._pitcher_shots = [(origin, axis, launch, key)
                               for origin, axis, launch, key in self._pitcher_shots
                               if now - launch <= _PITCHER_FLIGHT]
        for origin, axis, launch, _ in self._pitcher_shots:
            late_dive |= self._add_pitch(threats, origin, axis, launch - now, position)
        self._spread_shots = [(origin, axis, launch) for origin, axis, launch in self._spread_shots
                              if now - launch <= _SPREAD_RANGE / _SPREAD_SPEED]
        for origin, axis, launch in self._spread_shots:
            self._pellet_lanes.extend(self._spread_lanes(origin, axis, now - launch))
        threats.extend(self._pellet_lanes)
        # Ignore remote footprints that cannot intersect a guarded decision.
        reach = max(self.config.dash_distance * _LANDING_FRACTIONS[-1],
                    _HERO_SPEED * self._decision_seconds + COMBAT_GUARD_STEP)
        threats = [zone for zone in threats if self._asphodel_zone_near(zone, position, reach)]
        return threats, late_dive

    def _shot_threats(self, obs, position):
        """Shots drawn near the hero, from the gated rows of `obs.shots` only.

        Returns the lanes they cover over the next half second, if he is in
        one or some heading would enter it, whether he is in one, and whether
        one arrives before a walk out of it, so that a dash is allowed."""
        shots = obs.get("shots")
        if position is None or not isinstance(shots, list):
            return [], False, False
        zones, inside, late = [], False, False
        walk = _HERO_SPEED * self._decision_seconds
        reach = max(self.config.dash_distance * _LANDING_FRACTIONS[-1], walk + COMBAT_GUARD_STEP)
        for shot in shots:
            zone = _shot_zone(shot, _SHOT_LOOKAHEAD)
            if zone is None:
                continue
            if zone.clearance(position, position) < 1:
                inside = True
                (x, y), margin, (normal,) = zone.origin, zone.margin, zone.normals
                dx, dy = position[0] - x, position[1] - y
                along, across = dx * normal[1] - dy * normal[0], abs(dx * normal[0] + dy * normal[1])
                out = margin + max(0.0, along) * _SHOT_TURN - across
                late |= zone.arrives(along) <= (out + walk) / _HERO_SPEED
                # A dash straight away from the bolt stays in front of it.
                zone = replace(zone, forward_reach=zone.forward_reach + reach)
            elif all(zone.clearance(position, LavaView.end(position, move, reach)) >= 1
                     for move in range(1, AIM_SECTORS + 1)):
                continue
            zones.append(zone)
        return zones, inside, late

    def _enters_shot(self, position, move, button=IDLE) -> bool:
        """Whether a walk crosses the lane of a drawn shot, or a dash lands in one.

        A walk that starts in a lane counts unless it gets him further out."""
        if not move or position is None or not self._shot_zones:
            return False
        dash = button == DASH
        if dash:
            start, end = (LavaView.end(position, move, self.config.dash_distance * fraction)
                          for fraction in (_LANDING_FRACTIONS[0], _LANDING_FRACTIONS[-1]))
        else:
            stride = max(_RANGED_WALK_STRIDE, _HERO_SPEED * self._decision_seconds)
            start, end = position, LavaView.end(position, move, stride + COMBAT_GUARD_STEP - _RANGED_WALK_STRIDE)

        def entered(zone):
            gap = zone.clearance(position, position)
            if dash:
                return zone.landing_clearance(start, end) < 1
            if gap >= 1:
                return zone.clearance(start, end) < 1
            out = zone.clearance(end, end)
            return out <= gap or zone.exit_clearance(start, end) < out  # or back through the shot

        return any(map(entered, self._shot_zones))

    def _stadium_threats(self, obs, position, targets):
        self._bull_due = self._bull_near = self._spin_due = self._rush_near = self._rush_due = self._throw_due = False
        self._mark_due = False
        self._rush_zones, self._stadium_zones = [], []
        if position is None or self._frame_room[0] not in _BULL_ROOMS:
            return [], False, None
        zones, urgent, walk_spear = [], False, None
        pair, due = self._bull_swings(position, targets)
        self._bull_zone = pair
        if pair is not None:
            zones.append(pair)
            self._bull_near = pair.clearance(position, position) < 1
            if self._bull_sweep is not None and self._bull_sweep is not pair:
                zones.append(self._bull_sweep)
                self._bull_near |= self._bull_sweep.clearance(position, position) < 1
            urgent = self._bull_due = due and self._bull_near
        spins, self._spin_due = self._spin_zones(position, targets)
        zones.extend(spins)
        if self._frame_room[0] == _STADIUM:
            launch = self._spin.began + _SPIN_LAUNCH if self._spin is not None and self._spin.seen is not None else None
            self._spin_chill.observe(_room_visit(obs), self._game_now, visible_hud(obs).get("hp"), launch,
                                     self._dash_at if self._dash_at is not None else -math.inf,
                                     launch is not None and self._spin.told and launch > self._shielded_until)
        urgent |= self._spin_due
        if spins and self._spin.axis is None:
            walk_spear = spins[0]  # a hit meanwhile must not spend the dash
        rush, throw = self._bull_rush(position, targets), self._pair_throw(position, targets)
        self._rush_near = rush[1]  # by the time alone: the hold begins farther off than the walk
        for zone, near, due in (rush, throw):
            if zone is not None and zone.clearance(position, position) < 1:
                zones.append(zone)
                self._rush_zones.append(zone)
                self._rush_near |= near
                self._rush_due |= due
                self._throw_due |= due and zone is throw[0]
                walk_spear = walk_spear or zone  # a hit meanwhile must not spend the dash
        urgent |= self._rush_due
        rows = [row[3] for row in targets if row[3].get("name") in ("Theseus", "Minotaur")
                and not self._cue_view.lost_sight(row[3].get("id"))]
        if self._stadium_spear is not None and not any(row["name"] == "Theseus" for row in rows):
            # His spear flies on when he is out of view, row or no row (hard rule 5).
            rows.append({"name": "Theseus", "id": self._stadium_spear.owner})
        if self._frame_room[0] == _STADIUM:
            self._watch_the_aim(obs, position)
        back = self._spear_back[1] if self._spear_back is not None and self._game_now <= self._spear_back[0] else None
        for enemy in rows:
            name = enemy["name"]
            if name == "Theseus":
                zone, late = self._stadium_spear_lane(obs, position, enemy)
                back = None if zone is not None else back
            else:
                zone, late = self._stadium_bull_lane(position, enemy)
            if zone is not None:
                zones.append(zone)
                urgent |= late and zone.clearance(position, position) < 1
                if name == "Theseus" and not late:
                    walk_spear = zone
        if back is not None:
            zones.append(back)
            walk_spear = walk_spear or back
        # The two lanes that are turned aside to steer his walk count here as they are aimed.
        self._stadium_zones = ([zone for zone in zones if not any(zone is lane for lane in self._rush_zones)]
                               + [self._as_aimed(zone, position) for zone, _, _ in (rush, throw) if zone is not None])
        return zones, urgent, walk_spear

    @staticmethod
    def _as_aimed(zone, position):
        """The lane of a charge or a throw without the turn of `_Aside`: straight at the hero."""
        gap = math.dist(zone.origin, position)
        if not zone.normals or zone.near or gap < 1:  # a circle, or the strip for the dash: never turned
            return zone
        return replace(zone, normals=(((zone.origin[1] - position[1]) / gap, (position[0] - zone.origin[0]) / gap),))

    def _see_god_marks(self, obs, position):
        """The marks of Theseus' god that can reach him (handoffs 342 and 354)."""
        self._marks = None
        if self._frame_room[0] != _STADIUM:
            return
        shown = self._cue_view.box if picture(obs.get("view")) else None
        # What else slows Theseus or his shots was not measured: no marks then.
        self._god_marks.observe(_room_visit(obs), self._game_now, () if self._marks_unknown else obs.get("groundWarnings"),
                                chilled=self._marks_chilled, in_view=lambda place: in_box(shown, place))
        if position is not None and not self._call_protected:
            marks = self._god_marks.around(self._game_now, position, _HERO_SPEED, self.config.dash_distance)
            self._marks = marks if marks.marks else None

    def _marks_after_dash(self, position, move, until=_MARK_LANDED):
        """How many marks of Theseus' god strike him within `until` seconds of a dash ordered now, if he then runs on."""
        if self._marks is None:
            return 0
        dx, dy = combat_direction(move - 1)

        def way(at):
            gone = self.config.dash_distance * min(1.0, max(0.0, at - 0.05) / 0.21) + _HERO_SPEED * max(0.0, at - 0.26)
            return position[0] + dx * gone, position[1] + dy * gone
        return self._marks.strikes(self._game_now, way, until, _MARK_COVER)

    def _pair_bodies(self, obs):
        """Theseus and Asterius as far as he sees them, with the room their bodies need."""
        return [_RangedZone(unit_position(enemy), _PAIR_BODIES[enemy["name"]]) for enemy in obs.get("enemies") or ()
                if enemy.get("name") in _PAIR_BODIES and unit_position(enemy) is not None
                and not enemy.get("lastSeen")  # a bar that looks empty may be a living one's: the dead have no row
                and (not self._cue_view.lost_sight(enemy.get("id")) or self._cue_view.drawn(unit_position(enemy)))]

    def _walk_off_the_pair(self, obs, position, check_walk, instead=0):
        """`check_walk`, and that a walk out of a mark leads into nothing of the
        pair's that he is clear of, no deeper into what he stands in, and not up to either body.
        Out of what he stands in it leads as far as the dodge `instead` of which he takes it."""
        zones = self._stadium_zones + self._pair_bodies(obs)
        if self._stadium_spear is not None and self._stadium_spear.flight is not None and self._game_now <= self._stadium_spear.flight_until:
            zones.append(self._stadium_spear.flight)
        stood = [min(1.0, zone.clearance(position, position)) for zone in zones]
        stride = max(COMBAT_GUARD_STEP, _HERO_SPEED * self._decision_seconds)
        if instead:
            end = LavaView.end(position, instead, stride)
            stood = [gap if gap >= 1 else max(gap, min(1.0, zone.clearance(end, end))) for zone, gap in zip(zones, stood)]
        inside = [zone.clearance(position, position) < 1 for zone in zones]

        def clear(move):
            end = LavaView.end(position, move, stride)
            return ((check_walk is None or check_walk(move))
                    and all(zone.clearance(end if within else position, end) >= gap - 1e-6
                            for zone, gap, within in zip(zones, stood, inside)))
        return clear

    def _dash_off_the_pair(self, obs, position, *, spin=True):
        """Whether a dash keeps clear of all that Theseus and Asterius do, and
        of both bodies (handoff 345). For a dash that is not meant for them.

        Such a dash is gone when their blow comes. So it must end outside of
        everything drawn, also of what he stands in now, and may not lead
        through anything he is clear of. Without `spin` Theseus' spin does not count."""
        now, zones = self._game_now, [zone for zone in self._stadium_zones
                                      if spin or not isinstance(zone, (_SpinWindup, _SpinStrike))]
        # What `_stadium_threats` leaves out because he fights on or walks for now.
        if self._bull_pair is not None and self._bull_pair.axis is None:
            zones.append(_RangedZone(self._bull_pair.origin, _BULL_CLEAR))  # he still turns to the hero
        if self._rush is not None and not self._rush.launched:  # then the lane counts, until he is past
            zones.append(_RangedZone(self._rush.place, _BULL_CLEAR))
        zones += [_RangedZone(unit_position(enemy), _LEAP_REACH) for enemy in obs.get("enemies") or ()
                  if enemy.get("name") == "Minotaur" and (enemy.get("windup") or {}).get("name") == _BULL_LEAP
                  and not enemy.get("leaping") and not enemy.get("lastSeen")
                  and not self._cue_view.lost_sight(enemy.get("id"))]
        spear = self._stadium_spear
        if spear is not None and spear.flight is not None and now <= spear.flight_until:
            zones.append(spear.flight)
        # He turns with the hero until he lets go: the lane is the one through where the hero is.
        landed = _SPEAR_DASHED + _SPEAR_WIDTH / _HERO_SPEED  # and has walked out of a lane
        blind = False
        for line in self._theseus_lines(obs, position, landed) if self._spear_aimed is not None else ():
            blind |= line is None
            if line is not None:
                place = self._theseus_place
                zones.append(_stadium_lane(place, math.atan2(line[1], -line[0]),
                                           max(_SPEAR_RANGE, math.dist(place, position) + _SPEAR_BEHIND), _SPEAR_WIDTH))
        bodies = self._pair_bodies(obs)
        stood = [zone.clearance(position, position) for zone in zones]
        beside = [min(1.0, body.clearance(position, position)) for body in bodies]

        def clear(move):
            near, far = (LavaView.end(position, move, self.config.dash_distance * part)
                         for part in (_LANDING_FRACTIONS[0], _LANDING_FRACTIONS[-1]))
            return (not blind and all(zone.clearance(position if gap >= 1 else near, far) >= 1
                                      for zone, gap in zip(zones, stood))
                    # He may fight right beside one, but the dash goes no nearer.
                    and all(body.clearance(position, far) >= gap - 1e-6 for body, gap in zip(bodies, beside)))
        return clear

    def _stadium_opportunistic_swing(self, obs, position, facing, targets, goals, fuses, ranged):
        # Keep Asterius as the approach goal. Take a stationary swing at
        # Theseus between approaches when Asterius cannot be reached in melee.
        if (self._frame_room[0] != _STADIUM or goals is targets or position is None
                or self._attack_cooldown or self._previous_button == ATTACK or self._special_hold or self._weaving
                or (self._damage_steps and targets[0][0] < self.config.dash_range)
                or self._attack_blocked_by_hazard(position)
                or any(zone.clearance(position, position) < 1 for zone in ranged)):
            return None
        if any(row[0] <= self.config.attack_range and self._adjacent_attack_clear(obs, position, row)
               for row in goals):
            return None
        for row in targets:
            if row[0] > self.config.attack_range:
                break
            if row[3].get("name") != "Theseus" or row[3].get("invulnerable"):
                continue
            off = self._shield_off(position, row[3])
            if off is None or abs(off) < _SHIELD_HALF:
                continue
            aim = aim_sector(_bearing(row, facing))
            if (self._adjacent_attack_clear(obs, position, row)
                    and _safe_to_fire(fuses, targets, aim, line_range=1050 if self._piercing_wave else 0,
                                      melee_facing=aim * SECTOR_ANGLE)):
                return 0, ATTACK, aim
        return None

    def _shield_off(self, position, enemy) -> float | None:
        """How far round from the middle of Theseus' shield the hero stands, or None if he can't see."""
        place = unit_position(enemy)
        if enemy.get("angle") is None or place is None or self._cue_view.lost_sight(enemy.get("id")):
            return None
        bearing = math.atan2(place[1] - position[1], position[0] - place[0])
        return math.remainder(bearing - math.radians(enemy["angle"]), math.tau)

    def _observe_casts(self, obs, ammo) -> None:
        """Count the casts in a row that took nothing off the enemy they were meant for.

        What he sees of it: his stones go down after the press, and the enemy's bar stays as it was
        and no stone sticks in it. Bosses have their own rules, and across lava there is no closing in."""
        visit, now = _room_visit(obs), self._game_now
        if self._cast_visit != visit:
            self._cast_visit, self._cast_ammo, self._cast_for = visit, None, None
            self._vain_casts.clear()
            self._casts_off.clear()
        seen = {enemy.get("id"): (self._toughness(enemy), enemy.get("storedAmmo") or 0)
                for enemy in obs.get("enemies") or ()
                if not enemy.get("lastSeen") and not enemy.get("boss") and not self._cue_view.off_screen(enemy.get("id"))}
        for ident, run in list(self._vain_casts.items()):
            bars, stones = seen.get(ident, (run["bars"], run["stones"]))
            if bars != run["bars"] or stones > run["stones"]:
                del self._vain_casts[ident]
                continue
            run["stones"] = stones
            if run["count"] >= _CASTS_IN_VAIN and now - run["last"] >= _CAST_LANDS:
                del self._vain_casts[ident]
                self._casts_off[ident] = now + _CASTS_OFF_SECONDS
        thrown = ammo is not None and self._cast_ammo is not None and ammo < self._cast_ammo
        self._cast_ammo = ammo  # None while the HUD is hidden: what happened meanwhile is anyone's guess
        if thrown and self._cast_for is not None:
            (ident, pressed), self._cast_for = self._cast_for, None
            before = self._cast_bars.get(ident)
            if (before is not None and seen.get(ident) == before and now - pressed < _CAST_LANDS
                    and (obs.get("hero") or {}).get("weapon") == "SwordWeapon" and not (visit[0] or "").startswith("B_")):
                run = self._vain_casts.setdefault(ident, {"count": 0, "bars": before[0], "stones": before[1]})
                run["count"], run["last"] = run["count"] + 1, now
        self._cast_bars = seen

    def _cast_wasted(self, position, row) -> bool:
        """Whether casts at this enemy have been in vain, or Crush Shot would burst on
        Theseus' shield or short of him.

        The cast roots the hero and throws him back, so he closes in instead."""
        ident = row[3].get("id")
        if (self._game_now < self._casts_off.get(ident, -math.inf)
                or ident in self._vain_casts and self._vain_casts[ident]["count"] >= _CASTS_IN_VAIN):  # the last may yet land
            return True
        if (not self._crush_shot or self._frame_room[0] != _STADIUM or position is None
                or row[3].get("name") != "Theseus"):
            return False
        off = self._shield_off(position, row[3])
        return row[0] > _SHIELD_CRUSH or off is not None and abs(off) < _SHIELD_HALF

    def _round_the_shield(self, obs, position, facing, goals, fuses):
        """Walk round Theseus instead of swinging at his shield, and make room for a dodge while he aims."""
        if (self._frame_room[0] != _STADIUM or position is None or not goals
                or goals[0][3].get("name") != "Theseus"):
            self._shield_side = 0  # a walk begun must not go on when Theseus is the target again
            return None
        distance, _, _, boss = goals[0]
        off, pose = self._shield_off(position, boss), boss.get("windup") or {}
        at = self._theseus_place
        if (off is None and self._shield_side and not self._call_protected and at is not None and math.dist(at, position) >= 1
                and (obs.get("hero") or {}).get("targeted") is True):
            # Room up or down the picture takes him out of it, but his marker is still on the
            # hero, so he goes on making it from where Theseus was last seen.
            off, distance, pose = 0.0, math.dist(at, position), {"name": _SPEAR_CHARGE}
            boss = {**boss, "x": at[0], "y": at[1], "windup": pose,
                    "angle": math.degrees(math.atan2(at[1] - position[1], position[0] - at[0]))}
        # He turns with the hero until the release. Behind a Call's shield no room is needed.
        aims = pose.get("name") == _SPEAR_CHARGE and not self._call_protected
        near = _SHIELD_NEAR if not aims else _SPEAR_NEAR + 100 * bool(self._shield_side)
        if (off is None or distance > near
                or not aims and abs(off) >= (_SHIELD_PAST if self._shield_side else _SHIELD_HALF)):
            self._shield_side = 0
            return None
        if not self._shield_side:
            self._shield_side, self._shield_since = 1 if off >= 0 else -1, self._game_now
        if aims or self._game_now - self._shield_since > 2 * _SHIELD_PATIENCE:
            self._shield_since = self._game_now
        if (self._game_now - self._shield_since > _SHIELD_PATIENCE or self._weaving or self._special_hold
                or self._damage_steps and distance < self.config.dash_range):
            return None  # he turns too fast, a special is on its way, or a dash is due after a hit
        sent, self._shield_step = self._shield_step, None
        if (sent and self._previous_move == sent[0] and self._previous_button == IDLE
                and self._game_now - sent[2] < 0.5 and math.dist(sent[1], position) < 5):
            self._shield_blocked[sent[0]] = position
        self._shield_blocked = {move: at for move, at in self._shield_blocked.items() if math.dist(at, position) < 60}
        place, aim = unit_position(boss), aim_sector(_bearing(goals[0], facing))
        # Alone he throws 1.0 to 1.4 s after he begins to aim, so there is no
        # late part of the aim in which to go across his line only.
        orbit = max(distance, _SPEAR_ROOM) if aims else _SHIELD_ORBIT
        ways = [(side, _SHIELD_TURN / 2 if aims else min(_SHIELD_TURN, _SHIELD_BACK - side * off))
                for side in (self._shield_side, -self._shield_side)]
        if aims and distance < _SPEAR_WALK:
            ways.insert(0, (self._shield_side, 0.0))
        if aims:  # in a pocket, square across his line rather than nowhere
            square = max(_SHIELD_TURN / 2, math.acos(min(1.0, distance / orbit)))
            ways += [(self._shield_side, square), (-self._shield_side, square)]
        for side, step in ways:
            on = off + side * step + math.radians(boss["angle"])
            goal = place[0] + orbit * math.cos(on), place[1] - orbit * math.sin(on)
            reach = max(COMBAT_GUARD_STEP, _HERO_SPEED * self._decision_seconds)

            def along(move):
                dx, dy = combat_direction(move - 1)
                return dx * (goal[0] - position[0]) + dy * (goal[1] - position[1])

            for move in sorted(range(1, AIM_SECTORS + 1), key=along, reverse=True)[:3 if step else 1]:
                dx, dy = combat_direction(move - 1)
                nearer = dx * (position[0] - place[0]) + dy * (position[1] - place[1]) < -0.1 * distance
                if (not (aims and distance < _SPEAR_ROOM and nearer) and move not in self._failed_moves and move not in self._shield_blocked
                        and self._dash_clears_pits(obs, position, move, reach=reach)
                        and self._heading_clear(obs, position, move, reach, fuses, (), ())):
                    self._shield_side, self._shield_step = side, (move, position, self._game_now)
                    self.approach_pulse = self._following_approach = False
                    self._skirt_trail.clear()
                    self._combat_approach.interrupt()
                    return move, IDLE, aim
        return None

    def _stadium_spear_lane(self, obs, position, enemy):
        now = self._game_now
        origin = unit_position(enemy)
        angle = math.radians(enemy.get("angle") or 0)
        pose = enemy.get("windup") or {}
        cue = pose.get("name")
        age = pose.get("ago", 0)
        fired = enemy.get("firedAgo")
        state = self._stadium_spear
        if state is None or state.owner != enemy.get("id"):
            state = self._stadium_spear = _StadiumSpear(enemy.get("id"))
        tip = obs.get("theseusSpear")
        if isinstance(tip, dict) and all(isinstance(tip.get(key), (int, float)) for key in ("x", "y")):
            state.tip = tip["x"], tip["y"]
            state.tip_seen = now

        # During the charge Theseus tracks the hero. Hold the current ray
        # after release, when the projectile cannot track any more.
        if cue == _SPEAR_CHARGE:
            if state.cue != cue:
                state.tip = state.flight = None
                state.outbound_at = None
                state.tip_seen = -math.inf
            state.cue, state.seen = cue, now
            # He turns with the hero, so no place is out of the lane yet: see
            # `_theseus_lines` for the walk across it.
            return None, False

        if state.cue == _SPEAR_CHARGE and now - state.seen <= 0.32 and fired is not None and fired <= 0.30:
            state.flight = _stadium_lane(origin, angle, _SPEAR_RANGE, _SPEAR_WIDTH)
            state.outbound_at = now - fired
            state.flight_until = state.outbound_at + _SPEAR_RANGE / _SPEAR_SPEED
            if state.tip is None:
                # Older observations have no lodged spear. Extend the visible
                # release heading to full range as an estimate of its line.
                state.tip = origin[0] + _SPEAR_RANGE * math.cos(angle), origin[1] - _SPEAR_RANGE * math.sin(angle)
                state.tip_seen = now

        if cue == _SPEAR_CATCH:
            if state.tip is not None and now - state.tip_seen <= 1.0:
                dx, dy = state.tip[0] - origin[0], state.tip[1] - origin[1]
                state.flight = _stadium_lane(origin, math.atan2(-dy, dx), math.hypot(dx, dy), _SPEAR_WIDTH)
                # Up to 0.3 s of recall travel after the catch pose goes away.
                state.flight_until = now + 0.30
                state.outbound_at = None
            state.cue, state.seen = cue, now
            return (state.flight, age >= 0.12) if now <= state.flight_until else (None, False)

        state.cue = ""
        if state.flight is None or now > state.flight_until:
            return None, False
        if state.outbound_at is None:
            return state.flight, True
        # A release observed after the spear has passed cannot usefully dash.
        nx, ny = state.flight.normals[0]
        ox, oy = state.flight.origin
        along = (position[0] - ox) * ny - (position[1] - oy) * nx
        until_contact = along / _SPEAR_SPEED - (now - state.outbound_at)
        lateral = abs((position[0] - ox) * nx + (position[1] - oy) * ny)
        walk_time = max(0, _SPEAR_WIDTH - lateral) / _HERO_SPEED
        if 0 < until_contact < walk_time and self._protective_dash_ready:
            return state.flight, True
        # The walk across it goes on in `_theseus_lines`. The lane itself could
        # send him back to the side he came from.
        return None, False

    def _spin_zones(self, position, targets):
        """Where Theseus' spin will strike, from its wind-up to the second blow,
        and whether only a dash still helps."""
        now, spin = self._game_now, self._spin
        him = next((row[3] for row in targets if row[3].get("name") == "Theseus"
                    and not self._cue_view.lost_sight(row[3].get("id"))), None)
        pose = (him or {}).get("windup") or {}
        fired = (him or {}).get("firedAgo")
        winds_up = pose.get("name") in _THESEUS_SPINS
        if winds_up:
            spin = _Spin(now - (pose.get("ago") or 0.0), unit_position(him), bool(pose.get("late")))
        elif spin is not None and spin.axis is None and him is not None:
            launched = fired is not None and now - fired > spin.began + (-0.02 if spin.late else _SPIN_BROKEN)
            if launched:
                spin.began, spin.ran, spin.told = now - fired - _SPIN_LAUNCH, False, True
            elif spin.drawn and (spin.late or now - spin.began < _SPIN_BROKEN):
                spin = None  # broken off before his eyes
            elif spin.drawn or spin.ran:
                spin.ran = True
                if now - spin.began > _SPIN_LAUNCH + _SPIN_OVERDUE:
                    spin = None  # nothing came of it
            elif not spin.drawn and spin.late:
                # Back in view without a wind-up: launched meanwhile, and his place tells how long ago.
                spin.began = (now - _SPIN_LAUNCH - 0.01
                              - math.dist(unit_position(him), spin.origin) / _SPIN_SPEED)
            elif not spin.drawn and now - spin.began < _SPIN_LAUNCH - 0.05:
                spin = None  # broken off out of view
        elif spin is not None and him is None and self._fell(spin.origin, _SPIN_LUNGE + 45):
            spin = None  # he fell before the hero's eyes
        if spin is not None and now > spin.began + _SPIN_LAUNCH + _SPIN_STRIKES[-1] - _SPIN_DASH[0]:
            spin = None
        self._spin = spin
        if spin is None:
            return [], False
        spin.drawn = winds_up
        since = now - spin.began - _SPIN_LAUNCH
        waits = spin.ran and him is not None
        if since >= -1e-6 and not winds_up and not waits:
            if him is not None and him.get("angle") is not None:
                spin.axis = math.radians(him["angle"])
            elif spin.axis is None:
                # He turned to the hero with the launch. Out of view, that is all one knows.
                spin.axis = math.atan2(spin.origin[1] - position[1], position[0] - spin.origin[0])
        # With slow decisions the next one would come too late.
        latest = min(0.24, max(_SPIN_DASH[1], _SPIN_DASH[0] + 0.1 + self._decision_seconds))
        if spin.axis is None:  # the dash is for the blow
            zone = _SpinWindup(spin.origin, _SPIN_CLEAR, y_scale=_SPIN_CLEAR_FLAT, left=max(0.0, -since))
            return [zone], (not spin.late and not waits and _SPIN_STRIKES[0] - since <= latest
                            and zone.clearance(position, position) < 1)
        if him is not None:
            place = unit_position(him)
            if spin.seen is not None:
                way = spin.gone(since) - spin.gone(spin.seen[0] - spin.began - _SPIN_LAUNCH)
                if way > 20:
                    spin.stopped = math.dist(place, spin.seen[1]) < way / 2
            spin.seen = now, place
        base, clock = ((spin.origin, 0.0) if spin.seen is None
                       else (spin.seen[1], spin.seen[0] - spin.began - _SPIN_LAUNCH))
        zones, due = [], False
        for at in _SPIN_STRIKES:
            if at - since < _SPIN_DASH[0]:
                continue
            on = 0.0 if spin.stopped else max(0.0, spin.gone(at) - spin.gone(clock))
            place = base[0] + on * math.cos(spin.axis), base[1] - on * math.sin(spin.axis)
            zone = _SpinStrike(place, _SPIN_REACH, y_scale=_SPIN_FLAT, left=at - since)
            zones.append(zone)
            due |= at - since <= latest and zone.clearance(position, position) < 1
        return zones, due

    def _bull_swings(self, position, targets):
        """The reach of Asterius' two swings, from the wind-up until the second
        has hit, and whether only a dash can still meet the next one."""
        now, pair, self._bull_sweep = self._game_now, self._bull_pair, None
        if self._previous_button == DASH:
            self._dash_move = self._previous_move
        bull = next((row[3] for row in targets if row[3].get("name") == "Minotaur"
                     and not self._cue_view.lost_sight(row[3].get("id"))), None)
        if bull is not None:
            pose, fired = bull.get("windup") or {}, bull.get("firedAgo")
            cue, began = pose.get("name"), now - (pose.get("ago") or 0.0)
            if self._previous_button == ATTACK and math.dist(position, unit_position(bull)) < _BULL_STRUCK:
                if now - self._bull_struck > _BULL_COLD:  # the Chill has worn off, and builds up anew
                    self._bull_pace = 1.0, -math.inf
                self._bull_struck = now
            last, gap = self._bull_watched
            unseen = _BULL_UNSEEN.get(self._frame_room[0], _BULL_GAP)
            self._bull_watched = now, now if -math.inf < last < now - unseen else gap
            if cue == _BULL_CRESCENT:
                self._bull_leaps = None  # that combo ends here
            if cue in (_BULL_SWING, _BULL_LEAP):
                last, self._bull_pose = self._bull_pose, (cue, pose.get("ago") or 0.0, now)
                fresh = last is None or last[0] != cue or self._bull_pose[1] < last[1] - 0.01 or now - last[2] > 1.0
            else:
                fresh = False
                if bull.get("leaping"):
                    if now - self._bull_leapt > 1.0 and now - self._bull_flew > 0.3:  # its wind-up went unseen
                        self._bull_leaps = None if self._bull_leaps is None else self._bull_leaps + 1
                        self._bull_leapt, pair = now - 0.41, None
                    self._bull_flew = now
                elif (self._bull_leaps == 1 and pair is None and fired is not None
                        and now - fired > self._bull_leapt + 1.2):  # no landing: the short pair, its wind-up unseen
                    self._bull_leaps = None
            if fresh:
                if cue == _BULL_LEAP:
                    self._bull_leaps = None if self._bull_leaps is None else self._bull_leaps + 1
                    self._bull_leapt = began
                    pair = None
                else:
                    # One leap after a pair: the combo's fourth swing.
                    short = self._bull_leaps == 1 and began - self._bull_leapt < _BULL_LEAPT
                    pair = _BullPair(began, _BULL_LATE_PAIR if short else _BULL_PAIR, unit_position(bull),
                                     late=bool(pose.get("late")))
                    if now - self._bull_watched[1] < _BULL_COMBO and not pair.late:
                        pair.strikes, pair.unsure = _BULL_PAIR, True
                    pair.slow = self._bull_guess()
                    self._bull_leaps = None if short else 0
            if cue in (_BULL_SWING, _BULL_LEAP):
                self._bull_crouch = began if cue == _BULL_LEAP and not pose.get("late") else None
            elif self._bull_crouch is not None and fired is not None and now - fired > self._bull_crouch:
                self._bull_timed(self._bull_crouch, now - fired, _BULL_TAKEOFF)
                self._bull_crouch = None
            if pair is not None:
                pair.origin, pair.seen = unit_position(bull), now
                if cue == _BULL_SWING:
                    pair.began = began  # by the pose's own clock
                    pair.posed = max(pair.posed, now - pair.began)
                    if (pair.posed > _BULL_SHORT and pair.axis is None and not pair.late
                            and pair.strikes == _BULL_LATE_PAIR):
                        pair.strikes, pair.slow, self._bull_leaps = _BULL_PAIR, self._bull_guess(), 0
                    if self._chills and not pair.late and pair.axis is None and now > pair.times[0] + 0.02:
                        # Still no swing: he is slowed after all.
                        pair.slow = _BULL_CHILLED
                shot = None if fired is None else now - fired
                # A launch from before he came into view is never shown.
                if shot is not None and shot >= pair.began + (0.0 if pair.late else 0.2) and pair.axis is None:
                    self._bull_swung(pair, shot)
                    pair.axis = math.radians(bull.get("angle") or 0)
                elif (pair.axis is None and not pair.late and bull.get("angle") is not None
                        and 0 <= pair.times[0] - now <= bull_sweep.SETTLED * pair.slow):
                    pair.facing = math.radians(bull["angle"])
        elif pair is not None and self._fell(pair.origin, _BULL_LUNGE + 45):
            pair = None  # he fell before the hero's eyes
        if pair is not None and now > pair.times[1] + _BULL_HITS * pair.slow:
            pair = None
        self._bull_pair = pair
        if pair is None:
            return None, False
        first, second = (at - now for at in pair.times)
        distance = math.dist(position, pair.origin)
        # With slow decisions the next one would come too late.
        latest = max(_BULL_DASH[1], _BULL_DASH[0] + 0.1 + self._decision_seconds)
        pair.left = left = first if first > _BULL_DASH[0] else second
        due = _BULL_DASH[0] <= left <= latest
        axis = pair.axis
        since = self._since_dash()
        carried = since < bull_sweep.DASH_LAG + bull_sweep.DASH_SECONDS
        if axis is not None or pair.facing is not None and since < now - pair.began and since <= bull_sweep.COVER[1]:
            self._bull_sweep = self._sweep_zone(pair, since)
            if axis is None or carried:
                return self._bull_sweep, False  # the dash carries him; what counts is where he goes from there
        if axis is None:  # he still turns to the hero
            if pair.unsure and now - pair.began <= _BULL_SHORT:
                return _RangedZone(pair.origin, _BULL_CLEAR), False  # no dash before it is known
            if pair.late:  # it may come at any moment
                return _RangedZone(pair.origin, _BULL_CLEAR), distance < _BULL_REACH
            near = distance <= _BULL_CLOSE and self._dash_ready_in(first - latest)
            if near and first > latest:
                # He fights on, then waits for the dash. A step aside would only
                # lengthen the way through him.
                self._bull_near = first <= _BULL_FIGHTS
                return None, False
            if not near and first > _BULL_DASH[0]:
                return _RangedZone(pair.origin, _BULL_CLEAR), due
            axis = math.atan2(pair.origin[1] - position[1], position[0] - pair.origin[0])
        lunges = 1 + (first > _BULL_DASH[0])
        ahead = _BULL_LUNGE * lunges if left > 0 else _BULL_LUNGE * (1 - min(1.0, -left / _BULL_HITS))
        return _RangedZone(pair.origin, _BULL_REACH, ((math.sin(axis), math.cos(axis)),),
                           near=_BULL_REACH - _BULL_BEHIND, forward_reach=ahead), due

    def _bull_timed(self, began, launch, usual) -> float:
        """He was seen to begin a wind-up and to launch: that shows whether he is slowed."""
        slow = (launch - began) / usual
        if not 0.9 <= slow <= 1.25:  # it was not the launch of this wind-up
            return 1.0
        self._bull_pace = _BULL_CHILLED if slow > (1 + _BULL_CHILLED) / 2 else 1.0, launch
        return self._bull_pace[0]

    def _bull_guess(self) -> float:
        """How slow his next pair is taken to be: as the last wind-up seen, if the hero's own
        blows keep the Chill up. That of a Call wears off between two pairs, and a dash timed
        for a slowed swing that comes at the usual time costs more than the other way round."""
        slow, seen = self._bull_pace
        return slow if self._chilling_blows and self._game_now - min(seen, self._bull_struck) <= _BULL_COLD else 1.0

    def _since_dash(self) -> float:
        return self._game_now - self._dash_at if self._dash_at is not None and self._dash_from is not None else math.inf

    def _bull_swings_left(self, pair, clear=None):
        """What is left of the pair, as `bull_sweep` reckons it, or None while his line is not known."""
        now, axis = self._game_now, pair.facing if pair.axis is None else pair.axis
        if axis is None:
            return None
        lefts = tuple(at - now for at in pair.times)
        origin, ago = pair.origin, now - pair.seen
        if ago > 0:  # out of view: he lunges on from where he was seen
            origin = bull_sweep.Swings(origin, axis, tuple(left + ago for left in lefts), clear, pair.slow).place(ago)
        return bull_sweep.Swings(origin, axis, lefts, clear, pair.slow)

    def _sweep_zone(self, pair, since):
        drift, cover = (0.0, 0.0), None
        if since <= bull_sweep.COVER[1]:
            cover = tuple(at - since for at in bull_sweep.COVER)
            if self._dash_move:
                way, landed = bull_sweep.dashed((0.0, 0.0), self._dash_move, since)
                drift = way(landed)
        return _BullSweep(pair.origin, bull_sweep.ENOUGH, swings=self._bull_swings_left(pair), drift=drift, cover=cover)

    def _in_sight(self, targets, name):
        if not self._cue_view.pictured:
            return None  # until the first picture nobody can tell what is in view (hard rule 5)
        return next((row[3] for row in targets if row[3].get("name") == name
                     and not self._cue_view.lost_sight(row[3].get("id"))), None)

    def _bull_rush(self, position, targets):
        """Asterius' charge: what to keep clear of, whether he is about to
        arrive, and whether it is time for the dash."""
        now, bull = self._game_now, self._in_sight(targets, "Minotaur")
        read = bull is not None
        if not read:  # too far up or down to read a pose, but his place may be in the picture
            bull = next(({"x": row[3]["x"], "y": row[3]["y"]} for row in targets if row[3].get("name") == "Minotaur"
                         and not row[3].get("lastSeen") and self._cue_view.drawn(unit_position(row[3]))), None)
        last, self._bull_at = self._bull_at, bull and (now, unit_position(bull), math.dist(position, unit_position(bull)))
        if (self._rush is None and last and bull and not bull.get("windup") and not bull.get("leaping")
                and self._bull_pair is None and 0 < now - last[0] < _BULL_GAP):
            # Nothing else he does is as fast for so long, his leap is faster.
            pace = math.dist(last[1], self._bull_at[1]) / (now - last[0])
            nearer = math.dist(last[1], position) - self._bull_at[2]
            self._bull_runs = self._bull_runs + 1 if (abs(pace / _RUSH_SPEED - 1) < 0.2
                                                      and nearer > 0.6 * pace * (now - last[0])) else 0
            if self._bull_runs >= 2:
                self._rush = _Rush(last[0], last[0], last[1], launched=True)
        else:
            self._bull_runs = 0
        if self._rush is not None and now > self._rush.starts + _RUSH_LASTS:
            self._rush = None
        if bull is None:  # he may come back into view still running
            return None, False, False
        place, pose, fired = unit_position(bull), bull.get("windup") or {}, bull.get("firedAgo")
        gap, latest = math.dist(position, place), max(_RUSH_DASH, 0.05 + self._decision_seconds)
        comes = max(0.0, gap - _RUSH_RAMS) / _RUSH_SPEED
        if pose.get("name") == _BULL_CHARGE:
            bar = bull.get("hpFrac")
            winds = max(0.0, _RUSH_WINDS[bar is not None and bar <= 0.5] - (pose.get("ago") or 0.0))
            # Of a wind-up that ran before he came into view only the latest end is known.
            self._rush = _Rush(now + winds, now, place, sure=not pose.get("late"))
            if (winds if self._rush.sure else 0.0) + comes > _RUSH_HOLD:
                return None, False, False  # time to fight on: he turns with the hero, walking off gains little
            if winds + comes > latest:
                return _RangedZone(place, _BULL_CLEAR), True, False
            return self._rush_strip(position, place), True, True
        rush = self._rush
        if rush is None:
            return None, False, False
        if read and not rush.launched:
            if fired is not None and now - fired > rush.seen - 0.02:
                rush.starts, rush.launched = now - fired, True
            elif rush.sure and now < rush.starts - _RUSH_SLACK:
                self._rush = None  # broken off
                return None, False, False
            else:
                rush.starts = min(rush.starts, now)
            rush.sure = True
        # He runs, or he has stopped. A launch does not tell: the ram has one too,
        # and may miss. After a long time out of view he may have run a bend.
        ran = now - max(rush.seen, rush.starts)
        slow = _RUSH_STOPS if now - rush.seen < _BULL_GAP else 0.3
        if (pose.get("name") or bull.get("leaping")
                or ran > 0.08 and math.dist(place, rush.place) < slow * _RUSH_SPEED * ran):
            self._rush = None
            return None, False, False
        rush.seen, rush.place = now, place
        axis = math.atan2(place[1] - position[1], position[0] - place[0])
        if (now - rush.starts > 0.1 and bull.get("angle") is not None
                and abs(math.remainder(axis - math.radians(bull["angle"]), math.tau)) > math.pi / 2):
            return None, False, False  # past the hero
        left = max(0.0, rush.starts - now) + comes
        # Walking towards him the hero meets him sooner: then the next decision may be too late.
        nearer = last[2] - gap if last and 0 < now - last[0] < _BULL_GAP else 0.0
        if left > latest and gap - nearer > _RUSH_RAMS + 60:
            axis = rush.aside.axis(gap, axis, self._previous_move)
            return _stadium_lane(place, axis, gap + _RUSH_RAMS, _RUSH_WIDTH), left <= _RUSH_HOLD, False
        return self._rush_strip(position, place), True, True

    @staticmethod
    def _rush_strip(position, place):
        """What the dash has to leave. He turns with the hero and is faster:
        only behind him, where he will be at the end of the dash, is out of the
        way. So the dash goes through him."""
        axis = math.atan2(place[1] - position[1], position[0] - place[0])
        on = min(math.dist(position, place), _RUSH_SPEED * _RUSH_DASH)
        place = place[0] + on * math.cos(axis), place[1] - on * math.sin(axis)
        return _RangedZone(place, _BULL_REACH, ((math.sin(axis), math.cos(axis)),),
                           near=_BULL_REACH - _RUSH_PAST, forward_reach=_RUSH_AHEAD)

    def _pair_throw(self, position, targets):
        """Theseus about to be thrown by Asterius: the same three."""
        now, bull, him = self._game_now, self._in_sight(targets, "Minotaur"), self._in_sight(targets, "Theseus")
        nothing = None, False, False
        last = self._theseus_at
        if any(row[3].get("name") in ("Theseus", "Minotaur") and row[3].get("hpFrac") == 0 for row in targets):
            self._throw = None  # one of them is dead; if his row is gone, the gap below does the same
            return nothing
        if self._throw is not None and (last is None or now - last[0] > _BULL_GAP):
            # What he did before he was out of view for so long tells nothing any more.
            # (After as long without Asterius' crouch the whole throw is let go below.)
            self._throw.told, self._throw.walked, self._throw.stands = False, False, None
            self._throw.speared = -math.inf
        if him is not None and him.get("angle") is not None:
            self._theseus_at = now, unit_position(him), math.radians(him["angle"])
        pose, throw = (bull or {}).get("windup") or {}, self._throw
        crouches = pose.get("name") == _PAIR_CROUCH
        if crouches:
            age = pose.get("ago") or 0.0
            if throw is None or age < throw.age - 0.02:
                throw = self._throw = _Throw(now, age)
            throw.seen, throw.age = now, age
        elif throw is not None and (pose or (bull or {}).get("leaping") or now - throw.seen > _PAIR_LETS_GO):
            throw = self._throw = None
        if throw is None or bull is None or self._theseus_at is None or self._theseus_at[0] != now:
            if throw is not None:
                throw.stands = None
            return nothing
        _, place, facing = self._theseus_at
        if him.get("windup"):
            throw.stands, throw.told = None, False
            if him["windup"].get("name") == _SPEAR_CHARGE:
                throw.speared = now
            return nothing
        walks, comes, turns, stopped = False, False, False, now
        if last is not None and 0 < now - last[0] < _BULL_GAP:
            pace = math.dist(place, last[1]) / (now - last[0]) / _PAIR_WALK
            walks = pace > 0.8
            nearer = math.dist(last[1], unit_position(bull)) - math.dist(place, unit_position(bull))
            comes = walks and nearer > 0.5 * math.dist(place, last[1])
            turns = (not walks and not throw.walked
                     and abs(math.remainder(facing - last[2], math.tau)) > _PAIR_TURN)
            # Between the two looks he has gone the rest of his way, or turned where he stood.
            stopped = (now + last[0]) / 2 + _PAIR_TURNED if turns and pace < 0.1 else (
                last[0] + (now - last[0]) * min(1.0, pace))
        fired = him.get("firedAgo")
        rests = fired is None or fired >= _PAIR_RESTS
        throw.walked = walks
        if comes:
            throw.spent = False  # he comes anew
        elif walks:
            throw.told = False  # he goes elsewhere
        # Blows of his own that do not end in the throw (the Wrath's) turn him too.
        speared = fired is not None and abs(now - fired - throw.speared) < 0.2
        if speared:
            stopped = now - fired + _PAIR_RESTS
        throw.told |= (comes or turns) and rests or speared
        axis = math.atan2(place[1] - position[1], position[0] - place[0])
        if (walks or not rests or math.dist(place, unit_position(bull)) > _PAIR_NEAR
                or abs(math.remainder(axis - facing, math.tau)) > _PAIR_FACES):
            throw.stands = None
            return nothing
        if throw.stands is None and crouches and throw.told and not throw.spent:
            throw.stands, throw.told, throw.aside = stopped, False, _Aside()
        if throw.stands is None or now - throw.stands > _PAIR_DASH[1]:
            return nothing
        flight = max(0.0, math.dist(position, place) - _PAIR_STRIKES) / _PAIR_SPEED
        stood = now - throw.stands
        # With slow decisions the next one may come after the blow.
        due = (not crouches or stood >= _PAIR_DASH[0] + flight
               or stood + self._decision_seconds > _PAIR_LATEST + flight)
        axis = throw.aside.axis(max(1.0, math.dist(position, place)), axis, self._previous_move)
        return _stadium_lane(place, axis, _PAIR_RANGE, _PAIR_WIDTH), True, due

    def _bull_swung(self, pair, shot) -> None:
        """The first launch seen tells which pair it is, and where in it he is."""
        after = shot - pair.began
        if not pair.late:
            self._bull_watched = self._bull_watched[0], -math.inf  # the combo is known again
        if pair.late:
            pair.strikes, first = (_BULL_PAIR[0], _BULL_PAIR[0] + _BULL_EITHER), True
        else:
            kinds = (_BULL_PAIR,) if pair.posed > _BULL_SHORT else (_BULL_LATE_PAIR, _BULL_PAIR)
            # At either speed, whatever was guessed.
            paces = (1.0, _BULL_CHILLED) if self._chills else (1.0,)
            pair.strikes, first, _ = min(((at, one, pace) for at in kinds for one in (True, False) for pace in paces),
                                         key=lambda pick: abs(pick[0][not pick[1]] * pick[2] - after))
            slow = self._bull_timed(pair.began, shot, pair.strikes[not first])
            pair.slow = slow if self._chills else 1.0
        pair.began, pair.late, pair.unsure = shot - pair.strikes[not first] * pair.slow, False, False
        self._bull_leaps = 0 if pair.strikes == _BULL_PAIR else None

    def _cross_pit(self, obs, position, target, targets, can_cast=False):
        """Over the pit of a room cut in two, once nobody is left on his bank (handoff 261).

        Casts come first, but not for long."""
        if (obs.get("room") or {}).get("name") not in temple.PITS or position is None:
            return None
        _, grid, (aligned, mirror) = self._combat_approach.terrain_view(obs)
        if not aligned:
            return None
        if target[3].get("name") == SEARCH_NAME:
            return None  # a place to look at, not an enemy
        # One he saw on his own bank and has out of view for a moment still counts there.
        places = [planner.transform(unit_position(row[3]), mirror) for row in targets
                  if row[3].get("name") != SEARCH_NAME]
        here, *others = self._pit.banks(grid, planner.transform(position, mirror), *places)
        if self._pit_visit != _room_visit(obs) or here is None or here in others:
            self._pit_visit, self._pit_steps, self._pit_since = _room_visit(obs), 0, self._game_now
        if here is None or here in others or can_cast and self._game_now - self._pit_since < _PIT_CASTS:
            return None
        if self._pit_steps >= _PIT_STEPS:
            # Something the map does not show is in the way: leave it to the others for a while.
            self._pit_steps = (self._pit_steps + 1) % (2 * _PIT_STEPS)
            return None
        step = self._pit.step(grid, mirror, position, unit_position(target[3]),
                              planner.transform_zones(planner.combat_zones(obs)[1], mirror),
                              loose=self._pit_steps >= _PIT_STRICT)
        if step is None:
            return None
        self.reflex_movement = self._crossing = True  # it knows its way: no sidestep
        move, dash = step
        if dash and (not self._protective_dash_ready or self._previous_button == DASH):
            return 0, IDLE
        self._pit_steps += 1
        if dash:
            self._pit_dash, self._pit_counted = move, True
        return move, DASH if dash else IDLE

    def _watch_over_pits(self, obs, position):
        """Reckon the room's ways a little further, and see what became of the last dash over a pit."""
        if _room_visit(obs)[0] != _OVER_ROOM:
            self._over_ways = self._over_dash = self._over_walk = None
            return
        if position is None:
            return
        _, grid, (aligned, mirror) = self._combat_approach.terrain_view(obs)
        if aligned:
            self._over_ways = planner.pit_ways(grid)
            self._over_ways.build(planner.transform(position, mirror), _OVER_PLACES)
        if self._over_dash is None:
            return
        place, when, move, sent = self._over_dash
        if self._dash_at != when or self._dash_from is None or not sent and self._previous_move != move:
            self._over_dash = None  # another rule or the navigator took it back: it was never sent so
        elif self._game_now - when < _OVER_LANDS:
            self._over_dash = place, when, move, True
            if (self._game_now - when >= _OVER_IGNORED[0] and math.dist(place, position) < _OVER_IGNORED[1]
                    and self._game_now - self._over_ignored > _OVER_PAUSE):
                self._over_ignored, self._over_dash = self._game_now, None  # 5 of 145 presses: once more
        else:
            self._over_dash = None
            if not aligned or next(grid._intersecting_polygons(
                    planner.transform(place, mirror), planner.transform(position, mirror), kind="gap"), None) is None:
                # The pit is not between the two places: something the map does not show stopped him.
                self._over_pause = self._game_now + _OVER_PAUSE

    def _over_stuck(self, move, seconds, goal):
        """Whether the steps sent towards a takeoff have got him no nearer for too long."""
        best, spent, last, place = self._over_walk or (math.inf, 0.0, 0, goal)
        if last and last == self._previous_move and self._previous_button == IDLE:
            spent += self._frame_delta_seconds
        if seconds < best - _OVER_NEARER or math.dist(place, goal) > _OVER_GOAL_MOVED:
            best, spent, place = seconds, 0.0, goal
        self._over_walk = best, spent, move, place
        if spent <= _OVER_NO_NEARER:
            return False
        self._over_walk, self._over_pause = None, self._game_now + _OVER_PAUSE
        return True

    def _over_pits(self, obs, position, target, threats):
        """(movement, button) to the mini-boss Soul Catcher by a dash over a pit, where that saves
        much of the way round (handoff 322); None for the ordinary approach."""
        ways, goal = self._over_ways, unit_position(target[3])
        if position is None or ways is None or not ways.ready or self._game_now < self._over_pause:
            return None
        # Only towards one he sees, or has seen: before the first picture every row passes.
        if not target[3].get("lastSeen") and not self._cue_view.drawn(goal):
            return None
        traits = (obs.get("hero") or {}).get("traits")
        if traits is None or any(trait.get("name") in _DASH_RANGE_TRAITS for trait in traits):
            return None
        if self._call is not None and self._call.trait == "AresShoutTrait":
            return None  # in its surge the game takes no dash
        _, _, (aligned, mirror) = self._combat_approach.terrain_view(obs)
        if not aligned:
            return None
        if target[0] <= self.config.attack_range and self._adjacent_attack_clear(obs, position, target):
            self._over_walk = None
            return None
        # Where a blow is being drawn, or the second one of a sword follows, he
        # would come down with no dash left. A row out of the picture has no wind-up.
        blows = [(planner.transform(unit_position(row[3]), mirror),
                  _BLADE_REACH if row[3].get("id") in self._blades else
                  _OVER_BLOWS.get(row[3]["windup"].get("name"), 450.0))
                 for row in threats if row[3].get("name") not in _CATCHERS and not row[3].get("lastSeen")
                 and (row[3].get("windup") or row[3].get("id") in self._blades)]
        # Far up or down the picture shows an enemy whose pose is not read: it may be posing.
        blows += [(planner.transform(unit_position(row[3]), mirror), _OVER_UNREAD) for row in threats
                  if row[3].get("name") not in _CATCHERS and row[3].get("name") != SEARCH_NAME
                  and not row[3].get("lastSeen") and self._cue_view.lost_sight(row[3].get("id"))
                  and self._cue_view.drawn(unit_position(row[3]))]
        ready = self._protective_dash_ready and self._previous_button != DASH
        step = ways.step(
            planner.transform(position, mirror), planner.transform(goal, mirror), _OVER_REACH,
            planner.transform_zones(planner.combat_zones(obs)[0], mirror),
            wait=0.0 if ready else max(1, self._dash_wait) * _DECISION_GAME_SECONDS, least=_OVER_SAVES,
            stride=max(planner.PitWays.STEP, _HERO_SPEED * self._held_decision_seconds),
            barred=lambda near, far: any(_point_segment_distance(place, near, far) <= reach for place, reach in blows))
        if step is None:
            self._over_walk = None
            return None
        sector, dash, seconds = step
        move = 0 if sector is None else ((_HALF_TURN - sector) % AIM_SECTORS if mirror is not None else sector) + 1
        if dash:
            if self._enters_shot(position, move, DASH) or self._over_swarm(position, move):
                return None
            self._over_dash = position, self._game_now, move, False
        elif move and (move in self._stall_headings or self._enters_shot(position, move)
                       or self._over_stuck(move, seconds, goal)):
            return None
        self.reflex_movement = self._crossing = True  # it knows its way: no sidestep
        return move, DASH if dash else IDLE

    def _over_swarm(self, position, move):
        """Whether butterflies he knows of would meet him where he comes down, before he can dash again."""
        if not self._butterflies.near(position):
            return False
        return self._butterflies.dash_meets(position, combat_direction(move - 1), planner.PitWays.USUAL) > _OVER_TOUCHES

    def _cross_lava_bank(self, obs, position, target, targets):
        """Use a map crossing only after the ordinary approach has failed."""
        if (target[3].get("name") == SEARCH_NAME
                or self.config.dash_distance != planner.LAVA_DASH_DISTANCE):
            return None
        deadline = perf_counter() + 0.005
        view = self._lava_view
        start = planner.transform(position, view.mirror)
        # Refunding the ordinary search resets its idle count. The map
        # fallback remains eligible until there is observed progress. A
        # short-lived ordinary route can vanish on the next dodge before
        # an entire walking pulse has advanced the pursuit.
        self._lava_bank_stalled |= self._island_stuck_decisions >= navigation.ISLAND_STALL_DECISIONS
        if not self._crossing_due(position, target, targets):
            return None
        ways = lava_ways.for_grid(view.grid)
        if ways is None:
            return None
        target_key = target[3].get("id"), target[3].get("name")
        if target_key != self._lava_bank_target:
            self._lava_bank_taps.clear()
            self._lava_bank_target = target_key
            self._lava_bank_plan = lava_ways.BankPlan()
        here = ways.bank(start)
        # The route search has nowhere to lead him for a target over the lava,
        # so for that one the shorter wait will do.
        health = visible_hud(obs).get("hp")
        wet = self._lava_apart(here, targets) and health is not None and health > _WADE_HEALTH
        if here is None or any(
                row[0] <= self.config.attack_range and row[3].get("name") != SEARCH_NAME
                and (ways.bank(planner.transform(unit_position(row[3]), view.mirror)) == here
                     or self._adjacent_attack_clear(obs, position, row))
                for row in targets):
            return None
        goal = self._lava_bank_goal(ways, here, target, targets)
        if goal is None:
            return None
        routes, _ = planner.combat_zones(obs)
        zones = planner.transform_zones((*routes, *view.magma), view.mirror)

        def first_clear(move, dash):
            if dash:
                far = view.landing_span(position, move, planner.LAVA_DASH_DISTANCE)[1]
                return (not self._enters_shot(position, move, DASH)
                        and all(lane.clearance(position, far) >= 1 for lane in self._wave_lanes))
            return not self._enters_shot(position, move) and self._wave_walk_clear(position, move)

        guard = self.bank_pulse_guard
        narrow_move = self._lava_bank_taps[-1] if len(self._lava_bank_taps) == self._lava_bank_taps.maxlen else 0
        melee = []
        for row in targets:
            enemy = row[3]
            reach = _MELEE_CUE_REACH.get((enemy.get("windup") or {}).get("name"))
            if reach is None and enemy_threat_class(enemy) in {"thug", "lout", "numbskull"}:
                reach = self.config.attack_range
            if reach is not None:
                melee.append((unit_position(enemy), reach))

        def crowded(near, far):
            return sum(_point_segment_distance(enemy, near, far) <= reach for enemy, reach in melee) >= 2

        step = ways.step(view, position, goal, zones, guard,
                         blocked=self._stall_headings, first_clear=first_clear, plan=self._lava_bank_plan,
                         crowded=crowded if len(melee) >= 2 else None, narrow_move=narrow_move, deadline=deadline,
                         wet=wet)
        if self._lava_bank_plan.soft_stall >= lava_ways._SOFT_STALL:
            self._lava_bank_plan.soft_left, self._lava_bank_plan.soft_stall = math.inf, 0
            self._lava_wade_from = self._game_now + _WADE_REST  # something in the way: the other searches have a turn
        if step is None:
            return None
        if goal != unit_position(target[3]):  # begun for one over the lava
            self._lava_bank_kept = here, ways.bank(planner.transform(goal, view.mirror)), goal
        move, dash, short = step
        self.reflex_movement = self._island_repositioning = True
        if dash:
            if not self._protective_dash_ready or self._previous_button == DASH:
                return 0, IDLE
            if wet and not self._lava_dash_ok(position, move):
                self.wading = move
            return move, DASH
        self.approach_pulse = True
        self._combat_approach.short_bank_pulse = short
        if short:
            self._lava_bank_tap = move
            if move == narrow_move and guard > navigation.NARROW_BANK_GUARD:
                self._lava_bank_saved_guard = guard
                self.bank_pulse_guard = navigation.NARROW_BANK_GUARD
        return move, IDLE

    def _on_bank(self, position):
        """The bank he stands on; on another one the seconds apart begin anew (handoff 277)."""
        view = self._lava_view
        ways = view and view.grid and lava_ways.for_grid(view.grid)
        here = ways.bank(planner.transform(position, view.mirror)) if ways else None
        if here not in (self._lava_apart_bank, None):
            self._lava_apart_at, self._lava_apart_bank = self._game_now, here
        return here

    def _lava_apart(self, here, targets):
        """Whether he has hurt nobody for `_LAVA_APART` seconds, with nobody in sight on his own bank."""
        if here is None or self._game_now < max(self._lava_apart_at + _LAVA_APART, self._lava_wade_from):
            return False
        view = self._lava_view
        ways = lava_ways.for_grid(view.grid)
        return not any(ways.bank(planner.transform(unit_position(row[3]), view.mirror)) == here
                       for row in targets if row[3].get("name") != SEARCH_NAME and not row[3].get("lastSeen"))

    def _crossing_due(self, position, target, targets):
        """Whether a crossing by the map may begin now (262), or goes on (handoff 276).

        The route search has nowhere to lead him for a target over the lava, so
        for that one the shorter wait will do."""
        view = self._lava_view
        ways = view and view.grid and lava_ways.for_grid(view.grid)
        if not ways:
            return False
        here = self._on_bank(position)
        if self._lava_bank_stalled or self._lava_apart(here, targets):
            return True
        bank = ways.bank(planner.transform(unit_position(target[3]), view.mirror))
        kept = self._lava_bank_kept
        if kept is not None and here not in (kept[0], None):
            kept = self._lava_bank_kept = None  # he is over
        return (kept is not None and bank in (None, kept[1])
                or bank is None and self._island_stuck_decisions >= _LAVA_HOVER_STALL)

    def _lava_bank_goal(self, ways, here, target, targets):
        """Where to cross to (handoff 276): his target if it is on a bank. For one
        over the lava the dry place nearest to it on a bank he can get to, else the
        enemy nearest to it on such a bank. None if he can fight from his own bank."""
        mirror = self._lava_view.mirror
        mapped = planner.transform(unit_position(target[3]), mirror)
        if ways.bank(mapped) is not None:
            return unit_position(target[3])
        places = [(bool(row[3].get("lastSeen")), planner.transform(unit_position(row[3]), mirror))
                  for row in targets if row[3].get("name") != SEARCH_NAME]
        if ways.beside(mapped, _HOVER_REACH, {here}) or any(
                not remembered and ways.bank(place) == here for remembered, place in places):
            return None
        if self._lava_bank_kept is not None and self._lava_bank_kept[0] == here:
            return self._lava_bank_kept[2]
        near = [bank for bank in ways.links if bank != here and here in ways.hops_to(bank)]
        goal = ways.beside(mapped, _HOVER_REACH, near) or min(
            (row for row in places if ways.bank(row[1]) in near),
            key=lambda row: (row[0], math.dist(row[1], mapped)), default=(None, None))[1]
        return None if goal is None else planner.transform(goal, mirror)

    def _exalted_here(self) -> bool:
        """Whether Elysium's fighters can be here: there, or called up by Hades (handoff 286)."""
        room = self._frame_room[0] or "" if self._frame_room else ""
        return room.startswith("C_") or room == styx.HADES_ROOM

    def _hades_helper(self, targets):
        """The one of Hades' helpers to go for before Hades himself, or None (handoff 301).

        They die in about ten swings, and he calls them only twice; left alone
        two bow Shades shot at him for 35 s in live121. When he gets nowhere with one,
        Hades has his turn before the next."""
        visit = self._frame_room
        if visit[0] != styx.HADES_ROOM or not self._cue_view.pictured:
            return None
        now, chase = self._game_now, self._helper
        if chase is None or chase.visit != visit or now < chase.since:
            chase = self._helper = _HelperChase(visit)
        if now < chase.pause:
            return None
        rows = {row[3].get("id"): row for row in targets if row[3].get("name") in _HADES_HELPERS}
        if not rows:
            chase.ident = None
            return None
        rank = {key: _HADES_HELPERS[row[3]["name"]] for key, row in rows.items()}
        if chase.ident not in rows or min(rank.values()) < rank[chase.ident]:
            chase.ident = min(rows, key=lambda key: (key == chase.failed, rank[key], rows[key][0]))
            chase.left, chase.since = math.inf, now
        row = rows[chase.ident]
        left = (row[3].get("hpFrac") or 0.0) + (row[3].get("armorFrac") or 0.0)
        if left < chase.left:
            chase.left, chase.since = left, now
        elif now - chase.since > _HELPER_LIMIT:
            chase.failed, chase.ident, chase.pause = chase.ident, None, now + _HELPER_ASIDE
            return None
        return row

    def _hades_first(self) -> bool:
        """Whether Hades' next blow needs the dash that a dodge of his helper would spend.

        His blows cost 20 to 40, theirs 8 to 19. One that comes while this dash
        still protects him, or once the next is ready, does not count."""
        return (self._frame_room[0] == styx.HADES_ROOM
                and _SPEAR_DASH[1] < self._styx.dash_for < _DASH_RECHARGE + self._decision_seconds)

    def _in_styx(self) -> bool:
        return bool(self._frame_room) and (self._frame_room[0] or "").startswith("D_")

    def _styx_threats(self, obs, position):
        """Timed attacks of the Temple of Styx and of Hades (handoff 237)."""
        if not self._in_styx():
            return [], False
        units = [unit for unit in obs.get("enemies") or () if isinstance(unit, dict)]
        breakables = obs.get("breakables") if self._frame_room[0] == styx.HADES_ROOM else None
        return self._styx.look(self._game_now, self._decision_seconds, position, units,
                               self._cue_view.lost_sight, self._dash_ready_in, self._cue_view.box,
                               self._cue_view.drawn, lambda: [way for way in range(AIM_SECTORS) if self._heading_clear(
                                   obs, position, way + 1, self.config.dash_distance * _LANDING_FRACTIONS[-1], (), (), ())],
                               breakables=breakables,
                               chill=(self._chills, self._chilling_blows, self._previous_button == ATTACK))

    def _open_walk(self, obs, position, order, reach):
        """The first of these headings that is open for that far, or 0."""
        return next((move for move in order if move not in self._failed_moves
                     and self._heading_clear(obs, position, move, reach, (), (), ())), 0)

    def _walk_while_unseen(self, obs, position, facing):
        """Hades has faded: keep moving, and where a dash has room each way."""
        turns = (0, 1, -1, 2, -2, 3, -3, 4)
        order = [(max(self._styx_walk, 1) - 1 + turn) % AIM_SECTORS + 1 for turn in turns]
        move = (self._open_walk(obs, position, order, _UNSEEN_ROOM)
                or self._open_walk(obs, position, order, COMBAT_GUARD_STEP))
        self._styx_walk = move
        return move, IDLE, aim_sector(facing)

    def _puddle_zones(self, obs, hero, position):
        """The brutes' puddles that he knows of, and whether to dash out of one."""
        if not self._in_styx() or position is None:
            return [], False
        self._puddles.observe(_room_visit(obs), self._game_now, position, bool(hero.get("poisoned")),
                              visible_hud(obs).get("hp"),
                              # Before the bridge's first picture a launch may be of a brute he has never seen.
                              obs.get("enemies") if self._cue_view.pictured else (), self._cue_view.lost_sight)
        self._gas.observe(_room_visit(obs), self._game_now, obs.get("traps"))
        pools = self._pools_near(obs, hero, position)
        shaken = not pools  # else the way to a pool comes first
        zones = [_PuddleZone(place, clear, y_scale=scale)
                 for place, clear, scale in self._off_pools(self._puddles.zones(shaken), self._gas.zones(self._game_now),
                                                            [unit_position(pool) for pool in pools])]
        # A walk that takes longer than the time between two doses costs one more.
        return zones, any((1 - zone.clearance(position, position)) * zone.margin * zone.y_scale > _PUDDLE_WALK
                          for zone in zones)

    @staticmethod
    def _off_pools(puddles, gas, pools):
        """Without what the way to these pools leads through: puddles close by, and a cloud that covers one.

        A cloud beside a pool stays: it grows to several times a puddle (live119's lay 667 from its pool)."""
        return [*(row for row in puddles if all(math.dist(row[0], pool) > _POOL_CLOSE for pool in pools)),
                *(row for row in gas if all(math.hypot(pool[0] - row[0][0], (pool[1] - row[0][1]) / row[2]) >= row[1]
                                            for pool in pools))]

    def _lying_poison(self, step=100.0):
        """The poison he knows of: what the way to a cure pool leads round, besides armed traps."""
        return [*self._puddles.zones(), *self._gas.zones(self._game_now, step)]

    def _beside_puddles(self, obs, position, facing, targets, goals, fuses, ranged, evade):
        """What to do where a puddle bars the step he meant: swing at whom he reaches from here, or walk round it.

        The brutes stand in their own puddles, and he would wait at the edge until these are gone."""
        if any(zone.clearance(position, position) < 1 for zone in ranged):
            return None
        for row in targets:
            if row[0] > self.config.attack_range:
                break
            aim = aim_sector(_bearing(row, facing))
            if (not row[3].get("lastSeen") and self._adjacent_attack_clear(obs, position, row)
                    and _safe_to_fire(fuses, targets, aim, line_range=1050 if self._piercing_wave else 0,
                                      melee_facing=aim * SECTOR_ANGLE)):
                if self._attack_cooldown or self._previous_button == ATTACK or self._attack_blocked_by_hazard(position):
                    return 0, IDLE, aim
                return 0, ATTACK, aim
        if not goals:
            return None
        meant = goals[0][1], goals[0][2]
        if self._game_now - self._puddle_side[1] > _PUDDLE_SIDE:
            self._puddle_side = 0, -math.inf
        ahead = aim_sector(math.atan2(-meant[1], meant[0]))
        reach = max(COMBAT_GUARD_STEP, _HERO_SPEED * self._decision_seconds)

        def step(turn):
            move = (ahead + turn) % AIM_SECTORS + 1
            action = move, IDLE, aim_sector(facing)
            if self._open_walk(obs, position, [move], reach) and evade(ranged, False, action, replan=True) is None:
                return action
            return None

        for turn in (0, 1, -1):
            if (action := step(turn)) is not None:
                return action
        if self._protective_dash_ready and self._previous_button != DASH:
            # Nobody is near, and no dose is taken in a dash.
            def lands_clear(move):
                return all(zone.clearance(end, end) >= 1 for zone in ranged for end in (
                    LavaView.end(position, move, self.config.dash_distance * part) for part in _LANDING_FRACTIONS))

            over = self._safe_dash(obs, position, lambda move: (not lands_clear(move), abs(
                (move - 1 - ahead + _HALF_TURN) % AIM_SECTORS - _HALF_TURN)))
            if over and lands_clear(over) and abs((over - 1 - ahead + _HALF_TURN) % AIM_SECTORS - _HALF_TURN) <= 1:
                return over, DASH, aim_sector(facing)
        # Along the edge, and on round the same way as before.
        for side in (self._puddle_side[0],) if self._puddle_side[0] else (1, -1):
            for turn in (2, 3):
                if (action := step(turn * side)) is not None:
                    self._puddle_side = side, self._game_now
                    return action
        self._puddle_side = 0, -math.inf
        return None

    def _round_the_beams(self, obs, position, facing, zones):
        """Beside Hades' three beams, walk on round to his back, where he can be hit."""
        if self._styx.fan is None or position is None:
            return None
        place, axis = self._styx.fan
        off = math.remainder(math.atan2(place[1] - position[1], position[0] - place[0]) - axis, math.tau)
        if (abs(off) >= _FAN_PAST or math.dist(place, position) > _FAN_NEAR
                or any(zone.clearance(position, position) < 1 for zone in zones)):
            return None
        on = axis + off + math.copysign(_SHIELD_TURN, off)
        goal = place[0] + _SHIELD_ORBIT * math.cos(on), place[1] - _SHIELD_ORBIT * math.sin(on)
        reach = max(COMBAT_GUARD_STEP, _HERO_SPEED * self._decision_seconds)

        def along(move):
            dx, dy = combat_direction(move - 1)
            return dx * (goal[0] - position[0]) + dy * (goal[1] - position[1])

        order = [move for move in sorted(range(1, AIM_SECTORS + 1), key=along, reverse=True)[:4]
                 if all(zone.clearance(position, LavaView.end(position, move, reach)) >= 1 for zone in zones)]
        move = self._open_walk(obs, position, order, reach)
        return (move, IDLE, aim_sector(facing)) if move else None

    def _note_pools(self, obs):
        """The bridge gives every pool of the room; he knows of those he has seen, and as they were then.

        Without the bridge's picture (before the first one, or while the camera moves) nobody can say what shows."""
        shown = picture(obs.get("view"))
        if shown is None:
            return
        left, right, top, bottom = self._cue_view.box
        # A pool lies on the ground: it shows higher up than the pose of an enemy can be read. The margin
        # allows for an error in the picture's centre, and for a camera that lags behind a dash.
        pool_top = min(top, shown[1] - shown[3] + EDGE_HEIGHT)
        pool_view = left, right, pool_top, bottom
        for row in obs.get("interactables") or ():
            if row.get("kind") == "curePool" and cue_in_view(pool_view, unit_position(row)):
                self._pools_seen.add(row.get("id"))
                since = self._pools_spent.pop(row.get("id"), self._game_now)
                if not row.get("ready"):  # it was emptied no later than he first saw it so
                    self._pools_spent[row.get("id")] = since if self._game_now - since < _POOL_REFILL else self._game_now
                    if self._pool_try is not None and self._pool_try[0] == row.get("id"):
                        self._pool_try = None  # the way to it was made: the next one begins anew

    def _pools_near(self, obs, hero, position):
        """The cure pools worth a walk now."""
        if not hero.get("poisoned") or position is None:
            return []
        now = self._game_now
        near = max(_POOL_NEAR, min(_POOL_FAR, _HERO_SPEED * (self._puddles.poison_left(now) - _POOL_GAIN)))
        return [row for row in obs.get("interactables") or ()
                if row.get("kind") == "curePool" and unit_position(row) is not None
                and row.get("id") in self._pools_seen
                and now - self._pools_spent.get(row.get("id"), -math.inf) >= _POOL_REFILL
                and math.dist(position, unit_position(row)) <= near
                and now >= self._pools_left.get(row.get("id"), -math.inf)]

    def _pit_between(self, obs, position, place) -> bool:
        if (obs.get("room") or {}).get("name") not in temple.PITS:
            return False
        _, grid, (aligned, mirror) = self._combat_approach.terrain_view(obs)
        here, there = (self._pit.banks(grid, *(planner.transform(point, mirror) for point in (position, place)))
                       if aligned else (None, None))
        return None not in (here, there) and here != there

    def _pit_hazards(self, obs, mirror):
        """What he may not land in: also the poison round the pool, which the walk to one passes through."""
        return planner.transform_zones([*walkgraph.trap_zones(obs), *planner.fuse_zones(obs), *(
            (*place, clear, scale) for place, clear, scale in self._lying_poison())], mirror)

    def _dash_to_pool(self, obs, position, place):
        """The dash from here over the pit to a pool's bank, or 0."""
        if not self._pit_between(obs, position, place):
            return 0
        _, grid, (_, mirror) = self._combat_approach.terrain_view(obs)
        return self._pit.dash(grid, mirror, position, place, self._pit_hazards(obs, mirror))

    def _pit_step_clear(self, obs, position, step, threats) -> bool:
        """Whether nothing drawn strikes this step or where this dash lands.

        `_evade_ranged` lets no dash over a pit, however far off its zones are. For the way
        back to the enemies (`_cross_pit`) that is left so: cured, he waits on the safe bank
        until the puddles he knows of have dried, and that pays (handoff 324)."""
        move, button = step
        if button != DASH:
            end = LavaView.end(position, move, max(_RANGED_WALK_STRIDE, _HERO_SPEED * self._decision_seconds))
            return all(zone.clearance(position, end) >= min(1.0, zone.clearance(position, position)) for zone in threats)
        near, far = (LavaView.end(position, move, reach) for reach in pits.LANDINGS[False])
        return (self._protective_dash_ready and self._previous_button != DASH and picture(obs.get("view")) is not None
                and all(zone.landing_clearance(near, far) >= 1 for zone in threats))

    def _fire_beyond_pit(self, obs, position, move) -> bool:
        """Whether a Pest's bomb or a Snakestone's beams catch him where this dash over a pit
        sets him down, before he can walk on, and do not where he stands."""
        now, far = self._game_now, LavaView.end(position, move, self.config.dash_distance)

        def way(at):
            part = min(1.0, max(0.0, at - 0.05) / 0.21)
            return tuple(a + (b - a) * part for a, b in zip(position, far))

        def cost(way, shielded=(math.inf, math.inf)):
            return (self._pest_bombs.strikes(now, way, _DASH_REST, shielded)
                    + self._fans.burns(now, way, _DASH_REST, self._fan_wall(obs), shielded))
        return cost(way, (0.05, _DASH_SHIELD)) > cost(lambda at: position)

    def _to_cure_pool(self, obs, hero, position, facing, threats=()):
        """Walk to a near cure pool while poisoned. The runner presses use at its prompt."""
        if not self._in_styx() or not hero.get("poisoned") or position is None:
            self._pool_route = self._pool_try = None
            return None
        now = self._game_now
        zones = walkgraph.trap_zones(obs), self._lying_poison()
        if self._pool_route is not None and self._pool_route[3] != zones:
            # Another way may be open now, or the planned one shut.
            self._pool_route, self._pools_left = None, {}
        pools = self._pools_near(obs, hero, position)
        for pool in sorted(pools, key=lambda row: math.dist(position, unit_position(row))):
            ident = pool.get("id")
            dash = 0 if pool.get("usePrompt") else self._dash_to_pool(obs, position, unit_position(pool))
            way = ([position, unit_position(pool)] if pool.get("usePrompt") or dash
                   else self._way_to_pool(obs, position, pool))
            if way is not None:
                left = sum(math.dist(*pair) for pair in zip(way, way[1:]))
                best = self._pool_try
                if best is None or best[0] != ident:
                    best = ident, left, 0.0, left, 0.0
                _, near, tried, nearest, since = best
                if left < near - 40.0:
                    near, tried = left, 0.0
                elif left > near + 40.0:
                    near = left  # a dodge took him back: what he then makes good again is progress too,
                if left < nearest - 40.0:
                    nearest, since = left, 0.0  # but not for ever
                step = self._decision_seconds  # of trying, not of dodging
                self._pool_try = ident, near, tried + step, nearest, since + step
                if tried <= _POOL_PATIENCE and since <= _POOL_AT_MOST:
                    if pool.get("usePrompt"):
                        return 0, IDLE, aim_sector(facing)  # it takes one press
                    step = (dash, DASH) if dash else (self._step_to_pool(obs, position, way[1]), IDLE)
                    move = step[0]
                    if dash or move and self._pool_route is not None and self._pool_route[0][1]:
                        if self._pit_step_clear(obs, position, step, threats):
                            self._pool_step, self._pit_dash = step, dash
                            return *step, aim_sector(facing)
                        if dash:
                            return None  # he fights on until the far bank is safe
                    if now >= self._pool_dash_rest and math.dist(position, way[1]) > (_POOL_RUSH if move else _POOL_LEAP):
                        leap = self._dash_on_way(obs, position, way[1], threats, 1 if move else 3)
                        if leap:
                            walk = move if move and self._pit_step_clear(obs, position, (move, IDLE), threats) else 0
                            self._pool_step, self._pool_walk, self._pool_route = (leap, DASH), walk, None
                            return leap, DASH, aim_sector(facing)
                    # One step blocked is no reason to turn to another pool.
                    return (move, IDLE, aim_sector(facing)) if move else None
            # No way there, or he gets no farther on it: try the next one.
            self._pools_left[ident], self._pool_try = now + _POOL_REST, None
        return None

    def _way_to_pool(self, obs, position, pool):
        """The points from here to that pool, or None without a way."""
        place = unit_position(pool)
        _, grid, (aligned, mirror) = self._combat_approach.terrain_view(obs)
        if not aligned:
            return [position, place]
        start, goal, route = planner.transform(position, mirror), planner.transform(place, mirror), self._pool_route
        across = self._pit_between(obs, position, place)
        ident = pool.get("id"), across

        def plan():
            traps, puddles = walkgraph.trap_zones(obs), self._lying_poison()
            if across:
                way = self._pit.route(grid, start, goal, self._pit_hazards(obs, mirror))
            else:
                around = self._off_pools(self._puddles.zones(), self._gas.zones(self._game_now, 100.0), [place])
                zones = planner.transform_zones(
                    [*traps, *((*spot, clear, scale) for spot, clear, scale in around)], mirror)
                legs = next(filter(None, (grid.plan(start, goal, reach, zones, allow_dash=False, approach=True)
                                          for reach in _POOL_REACH)), None)
                way = [leg.point for leg in legs] if legs else None
            self._pool_route = ident, way or [], self._game_now, (traps, puddles), bool(way)
            return self._pool_route[1]

        def ahead(points):
            while points and math.dist(start, points[0]) < 45:
                points.pop(0)
            return points

        fresh = route is None or route[0] != ident or self._game_now - route[2] > _POOL_REPLAN
        points = ahead(plan() if fresh else route[1])
        there = not across and math.dist(position, place) <= _POOL_REACH[-1] + 30
        if not points and not there and not fresh and route[4]:
            points = ahead(plan())  # he has walked all of it and is elsewhere: a dodge, or a takeoff just missed
        if not points and not there:
            return None
        return [position, *(planner.transform(point, mirror) for point in points), place]

    def _dash_on_way(self, obs, position, goal, threats, headings):
        """The dash towards that point by one of so many nearest headings, or 0.

        It goes through the brutes: standing before them he takes one dose after the other (handoff 397)."""
        if not self._combat_approach.terrain_view(obs)[2][0]:
            return 0  # no wall is known here
        dx, dy = goal[0] - position[0], goal[1] - position[1]

        def off(move):
            x, y = combat_direction(move - 1)
            return -(x * dx + y * dy) / math.hypot(x, y)
        return next((move for move in sorted(range(1, AIM_SECTORS + 1), key=off)[:headings]
                     if self._open_walk(obs, position, [move], pits.LANDINGS[False][1])
                     and self._pit_step_clear(obs, position, (move, DASH), threats)), 0)

    def _step_to_pool(self, obs, position, goal):
        """The heading towards that point past walls and the enemies he sees, or 0."""
        dx, dy = goal[0] - position[0], goal[1] - position[1]
        bodies = [_RangedZone(unit_position(unit), _POOL_BODY) for unit in obs.get("enemies") or ()
                  if unit_position(unit) is not None and unit.get("name") != styx.AMMO and not unit.get("lastSeen")
                  and not self._cue_view.lost_sight(unit.get("id"))]

        def along(move):
            x, y = combat_direction(move - 1)
            return (x * dx + y * dy) / math.hypot(x, y)

        reach = min(COMBAT_GUARD_STEP, max(40.0, math.hypot(dx, dy)))

        def past(move):
            end = LavaView.end(position, move, reach)
            # Beside one already, any step that does not lead closer.
            return all(body.clearance(position, end) >= min(1.0, body.clearance(position, position)) - 1e-6
                       for body in bodies)

        order = [move for move in sorted(range(1, AIM_SECTORS + 1), key=along, reverse=True)[:5] if past(move)]
        return self._open_walk(obs, position, order, reach)

    def _vermin_escape(self, obs, position, facing, targets, ranged, other_due, evade, check_reflex):
        vermin, now = self._vermin, self._game_now
        ram_due = vermin.ram_due(now, position, self._decision_seconds)
        if not ram_due and vermin.wave is None:
            return None

        adds = [row for row in targets if row[3].get("name") != tiny_vermin.ENEMY
                and not row[3].get("lastSeen") and not self._cue_view.lost_sight(row[3].get("id"))]
        other_threats = [*ranged, *self._chariot_other_windups(adds, facing)]
        threats = other_threats.copy()
        wave_due = False
        if vermin.wave is not None:
            threats.append(_RangedZone(vermin.wave[1], tiny_vermin.WAVE_RADIUS))
            wave_due = vermin.wave_due(now, position, self._decision_seconds)
        if ram_due:
            x, y = vermin.place
            dx, dy = position[0] - x, position[1] - y
            length = math.hypot(dx, dy)
            normal = ((-dy / length, dx / length),) if length else ()
            threats.append(_RangedZone(vermin.place, tiny_vermin.RAM_WIDTH, normal))

        due = ram_due or wave_due
        dodge = evade(threats, due or other_due, replan=True,
                      reserve_dash=not (due or other_due or self._in_shot_lane))
        if (due and (dodge is None or dodge[1] != DASH) and self._protective_dash_ready
                and self._previous_button != DASH):
            # No walk gets him out any more: the ram follows him, and the wave is due
            # only when the way is too long. Use the shield even if the best safe
            # landing is still inside this blow; without one the walk stays.
            source = vermin.place if ram_due else vermin.wave[1]
            aim = aim_sector(math.atan2(position[1] - source[1], source[0] - position[0]))

            def rank(move):
                end = LavaView.end(position, move, self.config.dash_distance)
                return -math.dist(source, end)

            def allowed(move):
                return check_reflex((move, DASH, aim), threats=other_threats) is None

            move = self._safe_dash(obs, position, rank, allowed=allowed)
            if move:
                self.reflex_movement = self._ranged_walk = True
                dodge = move, DASH, aim
        if dodge is not None:
            if dodge[1] == DASH and due:
                self._vermin_dash = "ram" if ram_due else "wave"
            return dodge
        return None

    def _keep_off_wave(self, position, movement, button, aim):
        """Outside the wave's circle he fights on, but nothing takes him back in
        before it has burst. A dodge or the way out of poison goes first."""
        place = self._vermin.wave[1]
        if (math.dist(position, place) < tiny_vermin.WAVE_RADIUS or self._emergency_move
                or self._ranged_walk or self._vermin_dash is not None):
            return movement, button

        def enters(move, reach):
            return any(math.dist(place, LavaView.end(position, move, reach * part)) < tiny_vermin.WAVE_RADIUS
                       for part in (0.5, 1.0))

        reach = self.config.dash_distance if button == DASH else (
            max(_RANGED_WALK_STRIDE, _HERO_SPEED * self._decision_seconds) + 25.0)
        if movement and enters(movement, reach):
            movement, button = 0, IDLE if button == DASH else button
        if button in (ATTACK, SPECIAL) and enters(aim + 1, tiny_vermin.SWING_STEP):
            button = IDLE  # the swing carries him forward
        return movement, button

    def _bull_dash(self, position, targets, ranged, evade):
        """The dash through a swing about to come. It goes before the reflexes
        for single wind-ups, which know nothing of the other boss."""
        if (position is None or not (self._bull_due or self._spin_due or self._rush_due or self._styx_due) or not self._protective_dash_ready
                or self._previous_button == DASH):
            return None
        return evade(ranged, True)

    def _dash_ready_in(self, seconds) -> bool:
        """Whether his dash will have recharged by then."""
        if self._dash_recharged:
            return True
        left = self._dash_wait * self._decision_seconds
        if self._dash_at is not None:
            left = min(left, self._dash_at + _DASH_RECHARGE - self._game_now)
        return left <= seconds

    def _stadium_bull_lane(self, position, enemy):
        now = self._game_now
        pose = enemy.get("windup") or {}
        cue = pose.get("name")
        leap = enemy.get("leaping") or cue == _BULL_LEAP
        ident = enemy.get("id")
        if leap or cue == _BULL_SWING:
            self._stadium_bull = ident, _BULL_LEAP if leap else _BULL_SWING, now
        elif self._stadium_bull and self._stadium_bull[0] == ident and not cue:
            _, previous, seen = self._stadium_bull
            fired = enemy.get("firedAgo")
            leap = previous == _BULL_LEAP and now - seen <= 0.50 and fired is not None and fired <= 0.40
        if not leap:
            return None, False
        origin = unit_position(enemy)
        axis = math.radians(enemy.get("angle") or 0)
        if cue == _BULL_LEAP and not enemy.get("leaping"):
            # Before take-off model the line Asterius can turn towards. In
            # flight his silhouette supplies the forward direction.
            axis = math.atan2(origin[1] - position[1], position[0] - origin[0])
        late = not cue or enemy.get("leaping") or pose.get("ago", 0) >= 0.24
        return _stadium_lane(origin, axis, _LEAP_REACH, 150), late

    def _note_hydra_boulder(self, position, enemy) -> None:
        """The green Summoner shares the purple Wavemaker's pose, but throws
        boulders. Its ordinary Slam and summons have different animations."""
        if enemy.get("lastSeen") or self._cue_view.lost_sight(enemy.get("id")):
            return
        now, ident = self._game_now, enemy["id"]
        pose = enemy.get("windup") or {}
        fired = enemy.get("firedAgo")
        if pose.get("name") == _HYDRA_ROAR_POSE and ((pose.get("ago") or 0) >= 0.55 or pose.get("late")):
            self._hydra_boulder_pose = ident, now
        elif pose.get("name") and pose.get("name") != _HYDRA_ROAR_POSE:
            self._hydra_boulder_pose = self._hydra_boulder_volley = None
        if fired is None or not 0 <= fired <= self._frame_delta_seconds + 0.06:
            return
        launch = now - fired
        volley = self._hydra_boulder_volley
        if volley is not None and volley[0] == ident and abs(launch - volley[1]) < 0.08:
            self._hydra_boulder_pose = None
            return
        drawn = self._hydra_boulder_pose
        first = (drawn is not None and drawn[0] == ident
                 and -0.08 <= launch - drawn[1] <= max(0.22, self._frame_delta_seconds + 0.06))
        # The second and third rocks have no new wind-up. Their distinct
        # releases follow the first by one or two intervals of about 1.25 s.
        repeat = (volley is not None and volley[0] == ident and volley[2] < volley[3]
                  and 1.18 <= launch - volley[1] <= 1.60)
        if first or repeat:
            self._hydra_boulder_pose = None
            health = enemy.get("hpFrac")
            throws = (3 if health <= 0.34 else 2 if health <= 0.67 else 1) if health is not None else 1
            self._hydra_boulder_volley = ((ident, launch, 1, throws) if first
                                          else (ident, launch, volley[2] + 1, volley[3]))
            self._hydra_boulder = self._hero_position_at(launch, position), launch
            return
        self._hydra_boulder_volley = None

    def _hydra_threats(self, position, targets):
        """Slam blasts and Roar lanes; also dead reckons the darts in flight."""
        if position is None or not (self._frame_room[0] or "").startswith("B_Boss"):
            return [], False
        now, threats, dash = self._game_now, [], False
        self._fly_hydra_darts(position)
        self._hydra_shielded = len(_hydra_goals(targets)) < len(targets)
        for row in targets:
            enemy = row[3]
            name = enemy.get("name") or ""
            if not name.startswith("HydraHead"):
                continue
            head = self._hydra_heads.setdefault(enemy.get("id"), _HydraHead())
            if name == "HydraHeadDartmaker" and enemy.get("windup"):
                held = enemy["windup"].get("ago") or 0.0
                if held > _HYDRA_DART_STALE or head.release >= now - held:  # long over, or its darts have begun
                    enemy = enemy | {"windup": None}
            origin = unit_position(enemy)
            fired = enemy["firedAgo"] if enemy.get("firedAgo") is not None else math.inf
            pose = enemy.get("windup") or {}
            rock = self._hydra_boulder_volley
            boulder = (name == _HYDRA_SUMMONER and rock is not None and rock[0] == enemy.get("id")
                       and rock[2] == 1 and abs(now - fired - rock[1]) < 0.08
                       and not enemy.get("lastSeen") and not self._cue_view.lost_sight(rock[0]))
            # The Summoner's falling Crusher has the Roar's pose too, and no waves.
            if pose.get("name") == _HYDRA_DART_POSE or pose.get("name") == _HYDRA_ROAR_POSE and "Wavemaker" in name:
                if now - head.posed > 0.3 or head.release >= head.posed:  # a new attack
                    head.walks = head.stalls = 0
                    head.gap = math.inf
                    head.kind = self._hydra_pose_kind(enemy, pose, targets)
                head.posed, head.pose_age = now, pose.get("ago") or 0.0
                head.pose_late = bool(pose.get("late"))
            elif pose.get("name") == _HYDRA_LUNGE_POSE:
                head.lunged = now
            launch = now - fired
            firing = head.release >= head.posed and launch - head.release <= head.kind.window
            # The fan's shots, and a last-stage slam after the blast of the one
            # before, are closer together than the decisions: compare launches.
            rapid = (head.kind in (_HYDRA_FAN, _HYDRA_ROARS) if firing else now - head.slam <= _HYDRA_SLAM_WINDOW
                     and (enemy.get("hpFrac") or 1) <= _HYDRA_LAST_STAGE)
            rapid = rapid or head.opening is not None  # a long decision can span the next cue
            fresh = fired < head.fired or rapid and launch - head.onset > 0.04
            if fresh and fired <= self._frame_delta_seconds + 0.1:
                axis = math.radians(enemy["angle"]) if enemy.get("angle") is not None else _bearing(row, 0) + math.pi
                if boulder:
                    pass  # no immediate Slam at the head's feet
                elif name.startswith("HydraHeadImmortal"):
                    self._hydra_main_fire(head, enemy, row[0], axis, launch, firing)
                elif name == "HydraHeadSlammer":
                    self._hydra_side_fire(head, origin, position, launch)
                elif name.startswith("HydraHeadWavemaker"):
                    if head.facing is not None and launch - head.facing[0] <= _HYDRA_ROAR_AIMED:
                        axis = head.facing[1]
                    self._hydra_wave_fire(head, enemy, origin, axis, position, launch)
                elif name == "HydraHeadDartmaker":
                    self._hydra_dart_fire(head, enemy, row[0], axis, launch, firing)
                if (not name.startswith("HydraHeadImmortal") and launch - head.onset > _HYDRA_CHAIN
                        and launch - head.posed > 0.3):
                    start = head.seen[1] if head.seen and now - head.seen[0] <= 0.25 else origin
                    dx, dy = position[0] - start[0], position[1] - start[1]
                    length = math.hypot(dx, dy) or 1.0
                    head.cue = launch, start, (dx / length, dy / length)
                head.onset = launch
            elif fired < head.fired and not name.startswith("HydraHeadImmortal"):
                # Too late to dodge, but what follows it must not open a new attack.
                head.onset = launch
            head.fired = fired
            if head.wave is not None and now - head.onset >= _HYDRA_ROAR_AGE:
                (x, y), axis = head.wave
                if (origin[0] - x) * math.cos(axis) - (origin[1] - y) * math.sin(axis) >= -_HYDRA_ROAR_PULL:
                    self._hydra_roars.append(_HydraRoar((x, y), axis, head.onset, _HYDRA_ROAR_HALF, enemy.get("id"),
                                                         side=True))
                head.wave = None
            head.seen = now, origin
            head.facing = None if enemy.get("angle") is None else (now, math.radians(enemy["angle"]))
            if head.opening is not None and now - head.onset >= _HYDRA_PULL_AGE:
                (x, y), (ux, uy) = head.opening
                if (origin[0] - x) * ux + (origin[1] - y) * uy >= -_HYDRA_PULL_BACK:
                    head.slam, head.landed = head.onset, None
                head.opening = None
            if head.cue is not None and now - head.cue[0] >= _HYDRA_PULL_AGE:
                launch, (x, y), (ux, uy) = head.cue
                # A roar pulls the Wavemaker back too, by less than a bite.
                pull = _HYDRA_ROAR_PULL if name.startswith("HydraHeadWavemaker") else _HYDRA_BITE_PULL
                if (origin[0] - x) * ux + (origin[1] - y) * uy <= -pull:
                    head.snap = launch + _HYDRA_BITE_SNAP
                head.cue = None
            if 0 <= head.snap - now <= _HYDRA_BITE_DASH and enemy.get("angle") is not None:
                axis = math.radians(enemy["angle"])
                bite = _RangedZone(origin, _HYDRA_BITE_HALF, ((math.sin(axis), math.cos(axis)),),
                                   forward_reach=_HYDRA_BITE_AHEAD - _HYDRA_BITE_HALF,
                                   near=_HYDRA_BITE_HALF - _HYDRA_BITE_BEHIND)
                threats.append(bite)
                dash |= bite.clearance(position, position) < 1
            if now - head.slam <= _HYDRA_SLAM_WINDOW:
                blast = _RangedZone(head.landed or origin, _HYDRA_SLAM_CLEARANCE, y_scale=_HYDRA_SLAM_Y_SCALE)
                threats.append(blast)
                dash |= blast.clearance(position, position) < 1
        self._hydra_roars = [roar for roar in self._hydra_roars
                             if roar.centre(now) - _HYDRA_ROAR_TAIL <= _HYDRA_ROAR_RANGE]
        for roar in self._hydra_undrawn_roars() + self._hydra_due_roars(targets):
            # A dash ends about 0.2 s from now, when the waves are that much further out.
            zone = _RoarZone(roar.origin, _HYDRA_ROAR_CLEARANCE, ((math.sin(roar.drawn), math.cos(roar.drawn)),),
                             forward_reach=_HYDRA_ROAR_RANGE,
                             near=max(0.0, roar.centre(now + 0.2) - _HYDRA_ROAR_TAIL), axis=roar.drawn, half=roar.half,
                             behind=max(1.0, _HYDRA_ROAR_TAIL - roar.centre(now + 0.2)))
            threats.append(zone)
            inside = zone.clearance(position, position)
            arrives = roar.centre(now + _HYDRA_ROAR_DASH) + _HYDRA_ROAR_FRONT >= math.dist(position, roar.origin)
            dash |= inside < 1 and arrives
        reach = max(self.config.dash_distance * _LANDING_FRACTIONS[-1],
                    _HERO_SPEED * self._decision_seconds + COMBAT_GUARD_STEP)
        for wave in self._hydra_waves:
            # One that has passed him, or that no step or dash can meet, must not even be in
            # the list: that it holds anything changes how he walks.
            if (wave.along(position) < -_HYDRA_ROAR_TAIL
                    or wave.aside(position) > reach + _HYDRA_ROAR_CLEARANCE):
                continue
            tail = wave.travel(0.2) - _HYDRA_ROAR_TAIL  # as for the lanes above
            zone = _RangedZone(wave.point, _HYDRA_ROAR_CLEARANCE, ((math.sin(wave.heading), math.cos(wave.heading)),),
                               forward_reach=_HYDRA_ROAR_SIGHT, near=tail + _HYDRA_ROAR_CLEARANCE)
            threats.append(zone)
            arrives = wave.travel(_HYDRA_ROAR_DASH) + _HYDRA_ROAR_FRONT >= wave.along(position)
            dash |= zone.clearance(position, position) < 1 and arrives
        return [zone for zone in threats if math.dist(position, zone.origin) <= reach + zone.margin
                or zone.normals], dash

    def _hydra_undrawn_roars(self):
        """The Roars followed from a cue, without the waves that are drawn.

        A drawn wave takes the place of its own one of the three. The others
        may be out of the box for the rows, so they are still followed."""
        lanes = [[replace(roar, axis=roar.axis + turn, half=0.0) for turn in (-roar.half, 0.0, roar.half)]
                 if roar.half == _HYDRA_ROAR_HALF and self._hydra_waves else None for roar in self._hydra_roars]
        # One wave is one lane, also where the fans of two heads cross: the best pairs first.
        pairs = []
        for fan, lane, one in ((fan, lane, one) for fan, three in enumerate(lanes) for lane, one in enumerate(three or ())):
            flown = one.centre(self._game_now)
            due = one.origin[0] + flown * math.cos(one.drawn), one.origin[1] - flown * math.sin(one.drawn)
            for number, wave in enumerate(self._hydra_waves):
                turn = abs(math.remainder(one.drawn - wave.heading, math.tau))
                if (turn <= _HYDRA_ROAR_SAME_TURN and wave.aside(one.origin) <= _HYDRA_ROAR_SAME
                        and abs(-wave.along(one.origin) - flown) <= _HYDRA_ROAR_SAME):
                    pairs.append((math.dist(due, wave.point) + _HYDRA_ROAR_SAME * turn, fan, lane, number))
        drawn, taken = set(), set()
        for _, fan, lane, number in sorted(pairs):
            if (fan, lane) in drawn or number in taken:
                continue
            drawn.add((fan, lane))
            taken.add(number)
            wave, own = self._hydra_waves[number], lanes[fan][lane]
            if not wave.followed:
                age = max(0.0, self._game_now - own.launch - _HYDRA_ROAR_DELAY)
                wave.followed, wave.speed = True, own.start + 450.0 * age
        rows = []
        for fan, roar in enumerate(self._hydra_roars):
            left = [one for lane, one in enumerate(lanes[fan] or ()) if (fan, lane) not in drawn]
            rows.extend(left if lanes[fan] and len(left) < 3 else [roar])
        return rows

    def _hydra_pose_kind(self, enemy, pose, targets):
        """The attack that a head's drawn pose announces."""
        health = enemy.get("hpFrac") or 1
        if (enemy.get("name") or "").endswith("Lavamaker"):
            return _HYDRA_SPIT
        goal = any(row[3] is enemy for row in _hydra_goals(targets))
        if pose.get("name") == _HYDRA_ROAR_POSE:
            return _HYDRA_ROARS
        fan = goal and health <= _HYDRA_FAN_HEALTH
        if enemy.get("name") == "HydraHeadDartmaker":
            return _HYDRA_AIMED
        return _HYDRA_FAN if fan else _HYDRA_AIMED

    def _hydra_main_fire(self, head, enemy, distance, axis, launch, firing):
        """Sort one fire cue of the main head into dart, slam or slam landing."""
        if launch - head.posed <= 0.3 and head.release < head.posed:
            head.release, firing = max(launch, head.posed), True
            # A pose seen late has no known length: keep the kind its health suggests.
            if head.kind in (_HYDRA_FAN, _HYDRA_AIMED) and not head.pose_late:
                length = head.pose_age + launch - head.posed
                head.kind = _HYDRA_FAN if length < (_HYDRA_FAN.charge + _HYDRA_AIMED.charge) / 2 else _HYDRA_AIMED
        if firing and head.kind in (_HYDRA_FAN, _HYDRA_AIMED):
            self._hydra_launch(head, enemy, distance, axis, launch)
            return
        if firing and head.kind is _HYDRA_SPIT and (launch <= head.release or launch - head.onset <= _HYDRA_SPIT_GAP):
            return  # a new stage can cut the lobs short and slam (live098, 1.75 s after the first)
        if launch - head.lunged <= 0.3:
            return  # the lunge itself
        if firing and head.kind is _HYDRA_ROARS and (launch <= head.release or launch - head.onset <= _HYDRA_ROAR_GAP):
            self._hydra_main_roar(head, enemy, axis, launch)
            return
        low, high = _HYDRA_VOLLEY_GAPS
        if "Wavemaker" in enemy["name"] and low <= launch - head.onset <= high:
            # He walked into view of a volley, and its first cue passed for a slam.
            head.kind, head.posed, head.release = _HYDRA_ROARS, head.onset, head.onset
            head.slam, head.landed = -math.inf, None
            self._hydra_main_roar(head, enemy, axis, launch)
            return
        since = launch - head.slam
        health = enemy.get("hpFrac")
        missed = since > _HYDRA_SLAM_LAND and health is not None and health <= _HYDRA_LAST_STAGE
        if head.landed is None and since <= _HYDRA_SLAM_WINDOW and not missed:
            head.landed = unit_position(enemy)  # it pulls back at once; the blast stays
        else:
            head.slam, head.landed = launch, None

    def _hydra_side_fire(self, head, origin, position, launch):
        """Sort one fire cue of the side Slammer: an opening, a landing or a snap."""
        since = launch - head.onset
        if since > _HYDRA_CHAIN:
            # Measure from the last decision, before it could pull back.
            start = head.seen[1] if head.seen and self._game_now - head.seen[0] <= 0.5 else origin
            dx, dy = position[0] - start[0], position[1] - start[1]
            length = math.hypot(dx, dy) or 1.0
            head.opening = start, (dx / length, dy / length)
        elif since <= _HYDRA_LANDS_BY:
            if head.opening is not None:  # one long decision hid the whole leap
                head.slam, head.opening = head.onset, None
            if launch - head.slam <= _HYDRA_SLAM_WINDOW and head.landed is None:
                head.landed = origin
        else:
            head.opening = None  # the snap of a bite

    def _hydra_launch(self, head, enemy, distance, axis, launch):
        """Follow a dart from its fire cue, unless the hero stands inside its start."""
        if distance > _HYDRA_DART_BARREL + _HYDRA_DART_CONTACT:
            x, y = unit_position(enemy)
            flown = _HYDRA_DART_BARREL + head.kind.speed * (self._game_now - launch)
            self._hydra_darts.append(_HydraDart(x + flown * math.cos(axis), y - flown * math.sin(axis),
                                                axis, launch, head.kind))

    def _hydra_dart_fire(self, head, enemy, distance, axis, launch, firing):
        """One fire cue of a Dartmaker: a dart after its drawn pose, else a bite."""
        if launch - head.posed <= 0.3 and head.release < head.posed:
            head.release, firing = max(launch, head.posed), True
        if firing:
            self._hydra_launch(head, enemy, distance, axis, launch)

    def _hydra_next_dart(self, goals, facing):
        """Heading of a Dartmaker's shot about to leave its barrel right beside the hero."""
        now = self._game_now
        for row in goals:
            distance, enemy = row[0], row[3]
            head = self._hydra_heads.get(enemy.get("id"))
            if enemy.get("name") != "HydraHeadDartmaker" or distance > _HYDRA_DART_CLOSE or head is None:
                continue
            if head.posed == now and head.release < head.posed:
                due = now + head.kind.charge - head.pose_age
            elif head.release >= head.posed and head.onset - head.release <= 3.5 * _HYDRA_DART_BEAT:
                due = head.onset + _HYDRA_DART_BEAT
            else:
                continue
            due += max(0.0, distance - _HYDRA_DART_BARREL - _HYDRA_DART_CONTACT) / head.kind.speed
            if 0.0 < due - now <= _HYDRA_DART_LEAD:
                return _bearing(row, facing) + math.pi
        return None

    def _hydra_wave_fire(self, head, enemy, origin, axis, position, launch):
        """One fire cue of a side Wavemaker: a Roar after its drawn pose, else a Roar or a bite."""
        if launch - head.posed <= 0.3 and head.release < head.posed:
            head.release = launch
            head.wave = None
            self._hydra_roars.append(_HydraRoar(origin, axis, launch, _HYDRA_ROAR_HALF, enemy.get("id"), side=True))
        elif launch - head.onset > _HYDRA_CHAIN:
            start = head.seen[1] if head.seen and self._game_now - head.seen[0] <= 0.5 else origin
            head.wave = start, math.atan2(start[1] - position[1], position[0] - start[0])
        else:
            head.wave = None

    def _hydra_main_roar(self, head, enemy, axis, launch):
        """One fire cue of the main Wavemaker's Roar. Its fan widens with the
        stages the health bar shows; quick shots are a volley of single waves."""
        if head.facing is not None and launch - head.facing[0] < self._game_now - launch:
            axis = head.facing[1]  # it turns on as soon as a shot has left: the facing seen closer to that (363)
        volley = launch > head.release and launch - head.onset <= _HYDRA_ROAR_VOLLEY
        if volley:
            for roar in self._hydra_roars:
                if roar.owner == enemy.get("id") and roar.launch >= head.release - 0.05:
                    roar.half = 0.0
        half = 0.0 if volley else self._hydra_fan_half(enemy)
        self._hydra_roars.append(_HydraRoar(unit_position(enemy), axis, launch, half, enemy.get("id")))

    def _hydra_fan_half(self, enemy) -> float:
        wide = (enemy.get("hpFrac") or 1) <= _HYDRA_FAN_HEALTH and not self._hydra_shielded
        return _HYDRA_ROAR3_HALF if wide else _HYDRA_ROAR2_HALF

    def _hydra_due_roars(self, targets):
        """A Wavemaker's Roar that its drawn pose is about to end in.

        Beside the head the waves hit 0.08 s after they leave, too soon to
        answer the fire cue: all three fans of live105 that hit did so, and
        a side head's within 200 units hit in 14 of 44 (363)."""
        due = []
        for row in targets:
            enemy = row[3]
            head = self._hydra_heads.get(enemy.get("id"))
            name = enemy.get("name") or ""
            side = name.startswith("HydraHeadWavemaker")
            if (head is not None and (side or name.startswith("HydraHeadImmortal"))
                    and head.kind is _HYDRA_ROARS and head.posed == self._game_now and not head.pose_late
                    and head.release < head.posed and enemy.get("angle") is not None
                    and head.pose_age <= _HYDRA_ROAR_CHARGE + _HYDRA_ROAR_LATE):
                launch = max(self._game_now, self._game_now + _HYDRA_ROAR_CHARGE - head.pose_age)
                roar = _HydraRoar(unit_position(enemy), math.radians(enemy["angle"]), launch,
                                  _HYDRA_ROAR_HALF if side else self._hydra_fan_half(enemy), enemy.get("id"), side=side)
                front = roar.centre(self._game_now + _HYDRA_ROAR_DASH)
                if front > 0 and front + _HYDRA_ROAR_FRONT >= row[0]:  # on him before a dash would be over
                    due.append(roar)
        return due

    def _fly_hydra_darts(self, position):
        step, flying = 0.025, []
        for dart in self._hydra_darts:
            kind = dart.kind
            if self._game_now - dart.launch > kind.life:
                continue
            for _ in range(round(self._frame_delta_seconds / step)):
                turn = math.remainder(math.atan2(dart.y - position[1], position[0] - dart.x) - dart.heading, math.tau)
                dart.heading += max(-kind.turn * step, min(kind.turn * step, turn))
                dart.x += kind.speed * step * math.cos(dart.heading)
                dart.y -= kind.speed * step * math.sin(dart.heading)
                if math.dist((dart.x, dart.y), position) <= _HYDRA_DART_CONTACT:
                    break
            else:
                flying.append(dart)
        self._hydra_darts = flying

    def _see_hydra_darts(self, obs):
        """The darts drawn on screen, from the gated rows of `obs.shots`.

        Most of those that hit came from a head out of view, so there was no cue
        to follow them from (handoff 195). A row replaces the followed dart.
        The Dracons' darts and the Gorgons' shots come here too: they are
        dodged in the same way."""
        rows, before, self._hydra_drawn = obs.get("shots"), self._hydra_drawn, []
        for row in rows if isinstance(rows, list) else ():
            if not isinstance(row, dict) or row.get("kind") not in tuple(_DRAWN_DARTS):
                continue
            kind = _DRAWN_DARTS[row["kind"]]
            values = [row.get(key) for key in ("x", "y", "direction")]
            if all(isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) < 1e6
                   for value in values):  # also false for nan
                x, y, direction = values
                self._hydra_drawn.append(_HydraDart(x, y, math.radians(direction), self._game_now, kind))
        for row in self._hydra_drawn:
            # Each row is one of the followed darts at most, and never a fan's. A
            # dart that has replaced one already does not take another.
            old = min((dart for dart in before if dart.known and dart.kind is row.kind), default=None,
                      key=lambda dart: self._hydra_row_gap(dart, row))
            if old is not None and self._hydra_row_gap(old, row) <= _HYDRA_DART_SAME:
                before.remove(old)
                row.known = True
                continue
            if row.kind is _GORGON_SHOT:
                continue  # never one of the Hydra's, which were followed from her pose
            same = min((dart for dart in self._hydra_darts if dart.kind is _HYDRA_AIMED
                        and abs(math.remainder(dart.heading - row.heading, math.tau)) <= _HYDRA_DART_SAME_TURN),
                       default=None, key=lambda dart: math.dist((dart.x, dart.y), (row.x, row.y)))
            if same is not None and math.dist((same.x, same.y), (row.x, row.y)) <= _HYDRA_DART_SAME:
                self._hydra_darts = [dart for dart in self._hydra_darts if dart is not same]
                row.known = True

    @staticmethod
    def _hydra_row_gap(old, row) -> float:
        """How far a row is from where an earlier row's dart has flown since."""
        if abs(math.remainder(old.heading - row.heading, math.tau)) > _HYDRA_DART_SAME_TURN:
            return math.inf
        flown = old.kind.speed * (row.launch - old.launch)
        return math.dist((old.x + flown * math.cos(old.heading), old.y - flown * math.sin(old.heading)), (row.x, row.y))

    @staticmethod
    def _hydra_dart_arrives(dart, position, move=0) -> float:
        """Seconds until a drawn dart touches a hero who stands still, or walks
        that way, or infinity. One that has turned its back on him has passed."""
        x, y, heading, step = dart.x, dart.y, dart.heading, 0.025
        for index in range(round(_HYDRA_DART_SIGHT / step)):
            dx, dy = position[0] - x, position[1] - y
            if (math.hypot(dx, dy) <= _HYDRA_DART_CONTACT + _HYDRA_DART_ROUNDING
                    and dx * math.cos(heading) - dy * math.sin(heading) >= 0):
                return index * step
            turn = math.remainder(math.atan2(-dy, dx) - heading, math.tau)
            heading += max(-dart.kind.turn * step, min(dart.kind.turn * step, turn))
            x += dart.kind.speed * step * math.cos(heading)
            y -= dart.kind.speed * step * math.sin(heading)
            if move:
                position = LavaView.end(position, move, _HERO_SPEED * step)
        return math.inf

    def _hydra_dart_sidestep(self, obs, position, facing, goals, check_reflex):
        """Walk aside from the drawn darts, for when the dash is not ready.

        Nearer than about 340 units a hero who walks across a dart's way moves
        round it faster than its 90 degrees a second can follow. Two heads have
        a dart arrive every 0.45 s, and the dash takes 0.85 s to come back."""
        def outcome(move):
            touched = [self._hydra_dart_arrives(dart, position, move) for dart in self._hydra_drawn]
            return sum(map(math.isfinite, touched)), -min(touched, default=math.inf)

        standing = outcome(0)
        if -standing[1] > self._decision_seconds + _HYDRA_DART_SIDESTEP:
            return None
        aim = aim_sector(_bearing(goals[0], facing)) if goals else aim_sector(facing)
        # The key stays down until the next decision, which on a routed walk is 0.25 s off.
        reach = (_HERO_SPEED * max(self._decision_seconds, self._held_decision_seconds)
                 + COMBAT_GUARD_STEP - _HERO_SPEED * _DECISION_GAME_SECONDS)
        ways = sorted((outcome(sector + 1), -math.cos((sector - aim) * SECTOR_ANGLE), sector)
                      for sector in range(AIM_SECTORS))
        for found, _, sector in ways:
            if found >= standing:
                return None  # no way left is better than to go on as he is
            move = sector + 1
            if (self._walk_clears_walls(obs, position, move, reach)
                    and self._dash_clears_pits(obs, position, move, reach=reach)
                    and (self._lava_view is None
                         or self._lava_view.walk_clear(position, LavaView.end(position, move, COMBAT_WALK_STEP),
                                                       LavaView.end(position, move, reach)))
                    and self._hydra_step_clear((move, IDLE, aim), check_reflex)):
                self.reflex_movement = True
                return move, IDLE, aim
        return None

    def _hydra_step_clear(self, action, check_reflex) -> bool:
        """Whether the shared guards take this action as it is; leaves no trace if not."""
        flags = self.reflex_movement, self._ranged_walk
        # The guards keep what they found about the walk they were asked for.
        found = ("_walk_cue", "_ranged_walk_check", "_ranged_magma_check", "_ranged_terrain_unknown",
                 "_gap_veto", "spawn_wait_ranged_clear")
        before = {name: getattr(self, name) for name in found}
        clear = check_reflex(action) is None
        self.reflex_movement, self._ranged_walk = flags
        if not clear:
            for name, value in before.items():
                setattr(self, name, value)
        return clear

    def _hydra_hug(self, position, facing, targets, goals, fuses, check_reflex):
        """Stand against the main head while it fires, inside its darts' start.

        Only while it is the goal: beside a live side head the hero keeps to
        that one (handoff 127). He gives it up for the rest of the attack when
        he gets no closer, so that he swings and dashes as usual."""
        row = next((row for row in goals if (row[3].get("name") or "").startswith("HydraHeadImmortal")), None)
        head = self._hydra_heads.get(row[3].get("id")) if row is not None else None
        if head is None or row[0] > _HYDRA_HUG_RANGE or head.kind not in (_HYDRA_FAN, _HYDRA_AIMED):
            return None
        if self._burn_origin is not None and _point_segment_distance(
                self._burn_origin, position, unit_position(row[3])) < _UNMAPPED_LAVA_ESCAPE:
            return None  # the puddle he just left lies between them, or under the head
        now = self._game_now
        charging = head.posed == now and head.pose_age >= head.kind.charge - row[0] / _HERO_SPEED - 0.3
        firing = head.release >= head.posed and now - head.release <= head.kind.window
        if not (charging or firing):
            return None
        aim = aim_sector(_bearing(row, facing))
        if row[0] > _HYDRA_HUG:
            view = self._lava_view
            pool_ahead = view and view.magma and view.intervals(
                position, view.end(position, aim + 1, COMBAT_GUARD_STEP), magma_only=True)
            if pool_ahead:
                if row[0] > self.config.attack_range or self._hydra_darts or self._hydra_drawn:
                    # The ordinary approach routes round the pool, and this
                    # far out the darts still reach him: let him dash them.
                    return None
            else:
                head.stalls += head.gap - row[0] < 15
                if head.stalls >= 2 or head.walks >= _HYDRA_HUG_WALKS:
                    return None
                if not self._hydra_step_clear((aim + 1, IDLE, aim), check_reflex):
                    return None
                head.walks += 1
                head.gap = row[0]
                self.reflex_movement = True
                return aim + 1, IDLE, aim
        self.reflex_movement = True
        if not self._attack_cooldown and _safe_to_fire(
                fuses, targets, aim, line_range=1050 if self._piercing_wave else 0,
                melee_facing=aim * SECTOR_ANGLE):
            return 0, ATTACK, aim
        return 0, IDLE, aim

    def _hydra_dart_dash(self, obs, position, facing, goals, hazards, check_reflex):
        """Dash across the nearest dart just before it arrives: it turns too slowly to follow.

        On a routed walk he decides only every 0.25 s, in which a dart flies 140
        units, so a drawn one counts as soon as the next decision would be late."""
        if not self._protective_dash_ready or self._previous_button == DASH:
            return None
        arrivals = [(self._hydra_dart_arrives(dart, position), index) for index, dart in enumerate(self._hydra_drawn)]
        arrival, index = min(arrivals, default=(math.inf, 0))
        dart = min(self._hydra_darts, default=None,
                   key=lambda row: math.dist((row.x, row.y), position) / row.kind.speed)
        if arrival <= self._decision_seconds + _HYDRA_DART_NOTICE:
            heading = self._hydra_drawn[index].heading
        elif dart is not None and math.dist((dart.x, dart.y), position) <= _HYDRA_DART_DASH * dart.kind.speed:
            heading = dart.heading
        else:
            heading = self._hydra_next_dart(goals, facing)
            if heading is None:
                return None
        across = aim_sector(heading + math.pi / 2)
        aim = aim_sector(_bearing(goals[0], facing)) if goals else aim_sector(facing)
        # Keep to the side the target is on, to lose less time on it.
        # A dash slanting back past the dart is the fallback beside magma.
        sides = sorted(((across + turn) % AIM_SECTORS for turn in (0, _HALF_TURN, 1, _HALF_TURN - 1)),
                       key=lambda sector: ((sector - across) % _HALF_TURN != 0,
                                           -math.cos((sector - aim) * SECTOR_ANGLE)))
        landing = _landing_rows(hazards)
        reach = self.config.dash_distance * _LANDING_FRACTIONS[-1]
        for sector in sides:
            dodge = sector + 1, DASH, aim
            if (self._dash_clear(sector, landing)
                    and self._dash_clears_pits(obs, position, sector + 1)
                    and self._walk_clears_walls(obs, position, sector + 1, reach)
                    and (self._lava_view is None
                         or self._lava_view.dash_clear(position, sector + 1, self.config.dash_distance))
                    and self._hydra_step_clear(dodge, check_reflex)):
                self.reflex_movement = self._hydra_dart_dodge = True
                return dodge
        return None

    def _observe_waves(self, obs, targets):
        self._wave_lanes = []
        if not (_room_visit(obs)[0] or "").startswith(_ASPHODEL_SKIRMISHES):
            return
        seen = {}
        now = self._game_now
        for _, _, _, enemy in targets:
            ident = enemy.get("id")
            if enemy.get("name") not in _WAVE_UNITS or ident is None:
                continue
            previous = self._wave_samples.get(ident)
            angle = enemy.get("angle")
            if angle is None and previous is None:
                continue
            origin = unit_position(enemy)
            axis = math.radians(angle) if angle is not None else previous.axis
            fired = enemy.get("firedAgo")
            seen[ident] = _WaveSample(now, origin, axis, fired)
            old_age = previous.fired_age if previous is not None else None
            dt = now - previous.time if previous is not None else 0.0
            # A bank pulse can rest for longer than the recent-fire window.
            # A shot fired since the caster's last sample still counts.
            if fired is None or fired > max(_WAVE_RECENT_FIRE, dt + _FRAME_SECONDS):
                continue
            if old_age is not None and fired >= old_age and fired + 0.16 >= old_age + dt:
                continue
            launch = now - fired
            if any(shot[3] == ident and abs(shot[2] - launch) <= _ASPHODEL_CUE_GRACE
                   for shot in self._wave_shots):
                continue
            pose = enemy.get("windup") or {}
            if previous is not None and pose.get("name") == _WAVE_CHARGE and (pose.get("ago") or 0.0) <= fired:
                axis = previous.axis  # already charging the next shot
            if previous is not None and fired <= dt + _FRAME_SECONDS:
                # Even an animation-free sample just before fire supplies
                # a pre-recoil position. Use the final locked launch facing.
                launch_origin = previous.origin
            else:
                # The first observation may already be post-release. Recoil
                # is along the shot's axis, so this only shifts its endpoints.
                recoil = min(_WAVE_RECOIL, fired * 1200.0)
                launch_origin = (origin[0] + recoil * math.cos(axis),
                                 origin[1] - recoil * math.sin(axis))
            self._wave_shots.append((launch_origin, axis, launch, ident))
        self._wave_samples = seen
        self._wave_shots = [shot for shot in self._wave_shots if now - shot[2] < _WAVE_FLIGHT + 0.12]
        for origin, axis, launch, owner in self._wave_shots:
            age = now - launch
            elapsed = max(0.0, age - _WAVE_DELAY - 0.12)
            travelled = min(_WAVE_RANGE, elapsed * (_WAVE_SPEED + 0.5 * _WAVE_ACCELERATION * elapsed))
            near = _WAVE_BARREL + travelled - _WAVE_HALF_LENGTH
            far = _WAVE_BARREL + _WAVE_RANGE + _WAVE_HALF_LENGTH
            self._wave_lanes.append(_WaveLane(
                origin, _WAVE_CLEARANCE, ((math.sin(axis), math.cos(axis)),),
                near=near + _WAVE_CLEARANCE, forward_reach=far - _WAVE_CLEARANCE,
                age=age, launch=launch, owner=owner,
            ))

    def _observe_drawn_waves(self, obs, position):
        """Lanes of the waves drawn on screen, from the gated rows of `obs.shots`.

        A wave whose release was also seen has a lane already. The drawn one
        takes its place, and its key, so that a sidestep under way goes on."""
        shots = obs.get("shots")
        now, before, self._wave_tracks = self._game_now, self._wave_tracks, []
        if position is None or not isinstance(shots, list):
            return
        reach = max(self.config.dash_distance * _LANDING_FRACTIONS[-1],
                    _HERO_SPEED * self._held_decision_seconds + COMBAT_GUARD_STEP)
        for row in shots:
            if not isinstance(row, dict) or row.get("kind") != _WAVE_ROW:
                continue
            values = [row.get(key) for key in ("x", "y", "direction", "age")]
            if not all(isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
                       for value in values):
                continue
            point, direction, age = (values[0], values[1]), math.radians(values[2]), values[3]
            lane = self._drawn_wave_lane(point, direction, position)
            track = self._follow_wave(before, point, direction, age, now)
            # The lane of a pose is rebuilt at every decision, so it must not go
            # to the second wave of a pair when the first has it already.
            taken = {(other.owner, other.launch) for other in (*before, *self._wave_tracks) if other is not track}
            posed = min((other for other in self._wave_lanes
                         if (other.owner, other.launch) not in taken and self._same_wave(other, lane)),
                        key=lambda other: abs(self._pose_gap(other, point)), default=None)
            if track is None:
                self._wave_row_count += 1
                # Ids of enemies are positive, so these never meet them.
                key = (posed.owner, posed.launch) if posed is not None else (-self._wave_row_count, now)
                if posed is not None:
                    speed, error = self._wave_speed_after(posed.age), _WAVE_POSE_ERROR
                else:
                    speed, error = _WAVE_UNSEEN_SPEED, 0.0  # no dash through on a guess
                track = _WaveTrack(*key, now, age, point, direction, speed, posed is not None, error,
                                   speed if posed is not None else None, age)
            else:
                before.remove(track)
            self._wave_tracks.append(track)
            if posed is not None:
                self._wave_lanes.remove(posed)
            lane = replace(lane, owner=track.owner, launch=track.launch, speed=track.speed,
                           measured=track.measured, error=track.error, near=lane.near + track.speed * _WAVE_ROW_LAG,
                           forward_reach=lane.forward_reach - track.flown)
            if lane.forward_reach > lane.near and self._asphodel_zone_near(lane, position, reach):
                self._wave_lanes.append(lane)

    @staticmethod
    def _wave_speed_after(flight):
        return min(_WAVE_TOP_SPEED, _WAVE_SPEED + _WAVE_ACCELERATION * max(0.0, flight - _WAVE_DELAY))

    @staticmethod
    def _drawn_wave_lane(point, direction, position):
        normal = math.sin(direction), math.cos(direction)
        lane = _DrawnWaveLane(point, _WAVE_CLEARANCE, (normal,))
        margin = _WAVE_CLEARANCE + max(0.0, lane.along(position)) * _SHOT_TURN
        end = _WAVE_HALF_LENGTH + _SHOT_ROUNDING
        # How much of its range is left can't be seen, only what it has flown since.
        return replace(lane, margin=margin, near=margin - end, forward_reach=_WAVE_RANGE + end - margin)

    @staticmethod
    def _plain_width(lane):
        extra = lane.margin - _WAVE_CLEARANCE
        if not isinstance(lane, _DrawnWaveLane) or extra <= 0:
            return lane
        return replace(lane, margin=_WAVE_CLEARANCE, near=lane.near - extra, forward_reach=lane.forward_reach + extra)

    @staticmethod
    def _pose_gap(posed, point):
        """How far a drawn wave is ahead of where the lane of a pose has its centre."""
        nx, ny = posed.normals[0]
        along = (point[0] - posed.origin[0]) * ny - (point[1] - posed.origin[1]) * nx
        age = max(0.0, posed.age - _WAVE_DELAY)
        return along - _WAVE_BARREL - age * (_WAVE_SPEED + 0.5 * _WAVE_ACCELERATION * age)

    def _same_wave(self, posed, drawn):
        if isinstance(posed, _DrawnWaveLane):
            return False
        (ax, ay), (bx, by) = posed.normals[0], drawn.normals[0]
        return (ax * bx + ay * by >= math.cos(_WAVE_ROW_TURN)
                # The drawn line must come from the shooter. The pose's own line
                # is off by degrees, so far out it can miss its own wave.
                and abs(drawn.side_distance(posed.origin)) <= _WAVE_CLEARANCE
                and abs(self._pose_gap(posed, drawn.origin)) <= _WAVE_ROW_GAP)

    @staticmethod
    def _follow_wave(tracks, point, direction, age, now):
        """The track this row carries on, brought up to date, or None."""
        found = []
        for track in tracks:
            dt, step = now - track.time, age - track.age
            dx, dy = point[0] - track.point[0], point[1] - track.point[1]
            along = dx * math.cos(track.direction) - dy * math.sin(track.direction)
            across = abs(dx * math.sin(track.direction) + dy * math.cos(track.direction))
            expected = track.speed * step + 0.5 * _WAVE_ACCELERATION * step * step
            if (track.direction == direction and step > 0 and across <= _WAVE_ROW_TRACK
                    and _WAVE_AGE_STEP[0] * dt - _WAVE_AGE_SLACK <= step <= _WAVE_AGE_STEP[1] * dt + _WAVE_AGE_SLACK
                    and _WAVE_SPEED * step - 3 * _SHOT_ROUNDING <= along
                    <= _WAVE_TOP_SPEED * step + 3 * _SHOT_ROUNDING):
                found.append((abs(along - expected), len(found), track, along))
        if not found:
            return None
        _, _, track, along = min(found)
        track.flown += along
        track.time, track.age, track.point = now, age, point
        base = age - track.first_age
        if track.posed is not None:
            speed = track.posed + _WAVE_ACCELERATION * base
        else:
            # The mean speed since its first row, brought on to now.
            speed = track.flown / base + _WAVE_ACCELERATION * base / 2
            track.measured = base >= _WAVE_BASELINE - 0.005  # ages are rounded to 0.01
            track.error = 2 * _SHOT_ROUNDING / base
        track.speed = min(_WAVE_TOP_SPEED, max(_WAVE_SPEED, speed))
        return track

    def _wave_dash_through(self, position, heading, exposed, dash_distance):
        """Whether the dash carries him through every wave he stands in the way of."""
        direction = combat_direction(heading - 1)
        return all(isinstance(lane, _DrawnWaveLane) and lane.dash_passes(position, direction, dash_distance)
                   for lane in exposed)

    def _wave_walk_clear(self, position, move):
        """Whether a substituted walk enters no lane, and gets clearly nearer the edge of any it is in."""
        end = LavaView.end(position, move, COMBAT_GUARD_STEP)
        return not move or all(
            lane.clearance(position, end) >= 1 if lane.clearance(position, position) >= 1
            else lane.side_distance(position) * lane.side_distance(end) >= 0
            and abs(lane.side_distance(end)) >= abs(lane.side_distance(position)) + _WAVE_OUTWARD
            for lane in self._wave_lanes)

    def _wave_sidestep(self, obs, position, preferred, ranged, fuses):
        """Commit to a dry heading until outside the remaining sweep."""
        if not self._wave_lanes or position is None:
            self._wave_commitment = None
            return None
        move, button, aim = preferred
        exposed = [lane for lane in self._wave_lanes if lane.clearance(position, position) < 1]
        # The sidestep is a held walk, and an earlier bank pulse has already
        # come to rest before this observation, so only held steps count.
        cadence = self._held_decision_seconds
        walk_guard = max(_WAVE_WALK_GUARD, _HERO_SPEED * cadence + 50)
        if not exposed:
            # Outside every lane, allow stationary attacks and hold only a
            # movement that would enter one, whichever lane was dodged.
            current = next((lane for lane in self._wave_lanes if self._wave_commitment is not None
                            and (lane.owner, lane.launch) == self._wave_commitment[:2]), None)
            if current is None or abs(current.side_distance(position)) < current.margin:
                self._wave_commitment = None  # the wave has passed along the lane
            if move:
                reach = (self.config.dash_distance * _LANDING_FRACTIONS[-1] if button == DASH
                         else self.bank_pulse_guard if self.short_bank_pulse else COMBAT_GUARD_STEP)
                end = LavaView.end(position, move, reach)
                if any(lane.clearance(position, end) < 1 for lane in self._wave_lanes):
                    return 0, IDLE if button == DASH else button, aim
            return None
        view = self._lava_view
        if view is None or view.grid is None or view.intervals(position, position):
            return None

        committed = self._wave_commitment
        available = min(lane.time_to_front(position) for lane in exposed)
        first = next((lane for lane in exposed if committed is not None
                      and (lane.owner, lane.launch) == committed[:2]), None)
        kept = committed[2] if first is not None else None
        if first is None:
            first = min(exposed, key=lambda lane: lane.time_to_front(position))
        zones = lava_escape_zones(obs)
        clear_lanes = [lane for lane in self._wave_lanes if lane not in exposed]

        def safe(end):
            return (view.terrain_clear(position, end) and not view.intervals(position, end)
                    and planner.RoomGrid.zones_clear(position, end, zones, escape=True, tight=True)
                    and _beam_step_clear(position, end, [], fuses)
                    and all(zone.clearance(position, end) >= 1 for zone in (*ranged, *clear_lanes)))

        # A drawn wave's time is exact enough to count only the real delay.
        start = _WAVE_WALK_LATENCY if all(isinstance(lane, _DrawnWaveLane) for lane in exposed) else cadence
        walks, dashes = [], []
        dash_ready = self._protective_dash_ready and self._previous_button != DASH
        dash_distance = self.config.dash_distance
        # Keep the committed heading while it still works. Lava, a hazard, a
        # stall or a later lane can close it, so then search the others.
        headings = [move for move in range(1, AIM_SECTORS + 1) if move != kept]
        for heading in ([kept] if kept else []) + headings:
            if heading != kept and kept and (walks or dashes):
                break
            if heading in self._failed_moves or heading in self._stall_headings:
                continue
            direction = combat_direction(heading - 1)
            distance = max(lane.exit_distance(position, direction) for lane in exposed)
            if distance > dash_distance or not math.isfinite(distance):
                continue
            turn = abs((heading - (self._previous_move or move or heading) + 4) % AIM_SECTORS - 4)
            if start + distance / _HERO_SPEED <= available:
                end = LavaView.end(position, heading, max(distance + 25.0, walk_guard))
                # _guard_lava would replace a walk that fails its own margin.
                nominal = LavaView.end(position, heading, navigation.COMBAT_WALK_STEP)
                if safe(end) and view.walk_clear(position, nominal, end):
                    # An ordinary walk that already clears the wave needs
                    # no input change. Keep it as the committed heading.
                    priority = (heading != move or button != IDLE, turn == _HALF_TURN)
                    walks.append((priority, distance + 8 * turn, heading))
            elif dash_ready and distance < dash_distance * _LANDING_FRACTIONS[0]:
                near, far = view.landing_span(position, heading, dash_distance)
                if safe(far) and view.landing_clear(near, far):
                    dashes.append((turn == _HALF_TURN, distance + 8 * turn, heading))
        if not walks and not dashes:
            # A lane widened for the rounded direction can leave no way out.
            # Half a dodge is better than none, so try the plain width.
            wide, narrow = self._wave_lanes, [self._plain_width(lane) for lane in self._wave_lanes]
            if narrow != wide:
                self._wave_lanes = narrow
                try:
                    return self._wave_sidestep(obs, position, preferred, ranged, fuses)
                finally:
                    self._wave_lanes = wide
        if not walks and not dashes and dash_ready:
            for heading in range(1, AIM_SECTORS + 1):
                if (heading in self._failed_moves or heading in self._stall_headings
                        or not self._wave_dash_through(position, heading, exposed, dash_distance)):
                    continue
                near, far = view.landing_span(position, heading, dash_distance)
                if safe(far) and view.landing_clear(near, far):
                    turn = abs((heading - (self._previous_move or move or heading) + 4) % AIM_SECTORS - 4)
                    dashes.append((turn == _HALF_TURN, turn, heading))
            if dashes:  # a swing or cast would end the protection
                self._petrify_hold = self._game_now + _PETRIFY_DASH_HOLD, _PETRIFY_HOLD_DECISIONS
        if (not walks and not dashes
                and any(isinstance(lane, _DrawnWaveLane) for lane in exposed)):
            latest = min(lane.latest_front(position) if isinstance(lane, _DrawnWaveLane)
                         else lane.time_to_front(position) for lane in exposed)
            for heading in range(1, AIM_SECTORS + 1):
                if heading in self._failed_moves or heading in self._stall_headings:
                    continue
                distance = max(lane.exit_distance(position, combat_direction(heading - 1)) for lane in exposed)
                if distance > dash_distance or start + distance / _HERO_SPEED > latest:
                    continue
                end = LavaView.end(position, heading, max(distance + 25.0, walk_guard))
                nominal = LavaView.end(position, heading, navigation.COMBAT_WALK_STEP)
                if safe(end) and view.walk_clear(position, nominal, end):
                    walks.append((0, distance, heading))
        if not walks and not dashes:
            self._wave_commitment = None
            return None
        _, _, chosen = min(walks or dashes)
        self._wave_commitment = first.owner, first.launch, chosen
        return chosen, IDLE if walks else DASH, aim

    def _circle_step(self, obs, position, move, button, check_walk):
        """Steer idle steps around likely pellets without vetoing the combat plan."""
        if not (obs.get("room") or {}).get("combat") or obs.get("screens"):
            return move
        targets = nearest_units(obs["hero"], [
            enemy for enemy in obs.get("enemies", []) if enemy.get("name") == _CIRCLE_CASTER
        ])
        lanes = list(self._circle_cone_threats(targets))
        view = self._lava_view
        # Leave vetted reflex moves and holds (stall recovery, spawn holds,
        # escapes) and sword chains alone, as _splitshot_step does (148c review).
        if (not targets or button != IDLE or self.reflex_movement or self._hold_spawn_position
                or self._sword_chain is not None or self._leaving_lava or self._emergency_move
                or self.short_bank_pulse or self._adjacent_turn_move or obs["hero"].get("lava")
                or view.intervals(position, position)):
            return move
        stride = max(navigation.COMBAT_WALK_STEP, _HERO_SPEED * self._decision_seconds)
        guard = stride + COMBAT_GUARD_STEP - navigation.COMBAT_WALK_STEP
        lanes = [lane for lane in lanes if self._asphodel_zone_near(lane, position, guard)]
        gaps = [lane.clearance(position, position) for lane in lanes]

        def clearance(choice):
            end = view.end(position, choice, stride) if choice else position
            return tuple(sorted(min(1.0, lane.clearance(position, end) if gap >= 1
                                    else lane.clearance(end, end))
                                for lane, gap in zip(lanes, gaps)))

        preferred = clearance(move)
        distance, dx, dy, target = targets[0]
        in_reach = distance <= self.config.attack_range
        # Only steer when an estimated pellet lane threatens the planned step;
        # a safe hold is not turned into an approach (148c review).
        if all(gap >= 1 for gap in preferred):
            return move
        hazards = nearest_units(obs["hero"], [*obs.get("traps", []), *obs.get("breakables", [])])
        fuses = _fuse_rows(hazards)
        zones, _ = planner.combat_zones(obs)
        toward = aim_sector(math.atan2(-dy, dx)) + 1
        destination = unit_position(target)
        offsets = (1, -1) if move else (0, 1, -1, 2, -2)
        options = []
        for offset in offsets:
            choice = ((move or toward) - 1 + offset) % AIM_SECTORS + 1
            if choice in self._failed_moves or choice in self._stall_headings:
                continue
            if self._spawn_walks is not None and choice not in self._spawn_walks:
                continue
            end = view.end(position, choice, stride)
            far = view.end(position, choice, guard)
            if (not view.walk_clear(position, end, far) or view.intervals(position, far)
                    or not planner.RoomGrid.zones_clear(position, far, zones, escape=True, tight=True)
                    or not self._heading_clear(
                        obs, position, choice, guard, fuses, (), (*self._lava_ranged, *self._wave_lanes))
                    or (self._gap_veto is not None and not self._gap_veto(choice))
                    or (check_walk is not None and not check_walk(choice))):
                continue
            score = clearance(choice)
            remaining = math.dist(end, destination)
            if (move or in_reach) and score <= preferred:
                continue
            if not move and remaining >= distance and score <= preferred:
                continue
            # Never leave a hold for a step with less pellet clearance.
            if not move and score < preferred:
                continue
            # Stay within melee reach on recovery if already there.
            if in_reach and remaining > self.config.attack_range:
                continue
            options.append((score, -remaining, choice))

        if options:
            self.reflex_movement = True
            self.approach_pulse = self._following_approach = False
            self._skirt_trail.clear()
            self._combat_approach.interrupt()
            return max(options)[2]
        return move

    def _circle_cone_threats(self, targets):
        """Estimate likely cone paths using the caster's visible charge and fire.

        The other patterns share the cue. Limit the estimate to the moving
        cone pellets rather than treating every possible spoke as occupied.
        """
        now = self._game_now
        lookahead = max(0.14, self._decision_seconds)
        live_for = _SPREAD_RANGE / _SPREAD_SPEED + 4 * _CIRCLE_PELLET_INTERVAL + 0.08
        self._circle_volleys = [volley for volley in self._circle_volleys if now - volley[2] <= live_for]
        self._circle_launches = {ident: launch for ident, launch in self._circle_launches.items()
                                 if now - launch <= live_for}
        anticipated = []
        for _, _, _, enemy in targets:
            if enemy.get("name") != _CIRCLE_CASTER or enemy.get("angle") is None:
                continue
            ident = enemy.get("id")
            origin = unit_position(enemy)
            axis = math.radians(enemy["angle"])
            age = enemy.get("firedAgo")
            pose = enemy.get("windup") or {}
            if pose.get("name") == _SPREAD_CHARGE:
                left = max(0.0, _CIRCLE_CHARGE - (pose.get("ago") or 0.0))
                anticipated.append((origin, axis, now + left))
            elif (ident is not None and age is not None
                  and age <= max(0.20, self._decision_seconds + _FRAME_SECONDS)):
                launch = now - age
                # Drift between the bridge clock and the estimated policy clock
                # is smaller than the interval between successive cone volleys.
                if launch - self._circle_launches.get(ident, -math.inf) > 0.15:
                    self._circle_launches[ident] = launch
                    self._circle_volleys.append((origin, axis, launch))

        for origin, axis, launch in (*self._circle_volleys, *anticipated):
            for index, offset in enumerate(_CIRCLE_PELLET_OFFSETS):
                age = now - launch - index * _CIRCLE_PELLET_INTERVAL
                if not -lookahead <= age <= _SPREAD_RANGE / _SPREAD_SPEED + 0.08:
                    continue
                near = max(0.0, age - 0.08) * _SPREAD_SPEED
                far = min(_SPREAD_RANGE, (age + lookahead) * _SPREAD_SPEED)
                angle = axis + math.radians(offset)
                yield _RangedZone(origin, _SPREAD_MARGIN, ((math.sin(angle), math.cos(angle)),),
                                  forward_reach=far, near=near)

    def _add_fan(self, origin, axis, age):
        """The pellets of a fan, `age` seconds after its launch, for the timed dodge."""
        # One muzzle for all five, shorter up and down the tilted picture, as in ShotView.
        barrel = _SPREAD_BARREL * (1 - 0.35 * abs(math.sin(axis)))
        x, y = origin[0] + barrel * math.cos(axis), origin[1] - barrel * math.sin(axis)
        flown = max(0.0, age) * _SPREAD_SPEED
        for offset in _SPREAD_FAN:
            angle = axis + math.radians(offset)
            self._pellets.append((x + flown * math.cos(angle), y - flown * math.sin(angle), angle, max(0.0, -age)))

    def _collect_pellets(self, obs, position):
        """The drawn pellets, and those of a fan too young to have a row."""
        if not (self._frame_room[0] or "").startswith("B_") or position is None:
            self._pellets = []
            return
        now, rows = self._game_now, obs.get("shots")
        drawn = [(row["x"], row["y"], math.radians(row["direction"]), 0.0)
                 for row in (rows if isinstance(rows, list) else ()) if _shot_zone(row, _SHOT_LOOKAHEAD) is not None]

        def has_row(pellet):
            return any(math.dist(pellet[:2], other[:2]) < 60 and math.cos(pellet[2] - other[2]) > 0.96
                       for other in drawn)

        # Some fans never get rows (no map, a slowing boon, Frenzy): he follows
        # those to the end of their range. If a fan had one, an older pellet of
        # it that should be in the picture and has no row has ended.
        box = cue_box(obs.get("hero") or {}, obs.get("view"), None, half=tuple(side - _PELLET_ROW_EDGE for side in BOX))
        self._drawn_fans &= set(self._spread_shots)
        for fan in self._spread_shots:
            origin, axis, launch = fan
            first = len(self._pellets)
            self._add_fan(origin, axis, now - launch)
            if any(map(has_row, self._pellets[first:])):
                self._drawn_fans.add(fan)
            if fan in self._drawn_fans and now - launch > _PELLET_ROW_WAIT:
                self._pellets[first:] = [pellet for pellet in self._pellets[first:] if not in_box(box, pellet[:2])]
        self._pellets = drawn + [pellet for pellet in self._pellets if pellet[3] > 0 or not has_row(pellet)]

    @staticmethod
    def _spread_lanes(origin, axis, age):
        # Restrict each spoke to the pellet's current and imminent travel.
        # A little trailing slack covers the sampled recoil and frame clock.
        near = _SPREAD_BARREL + max(0.0, age - 0.12) * _SPREAD_SPEED
        far = _SPREAD_BARREL + min(_SPREAD_RANGE, (age + _SPREAD_LOOKAHEAD) * _SPREAD_SPEED)
        for offset in _SPREAD_FAN:
            angle = axis + math.radians(offset)
            yield _RangedZone(origin, _SPREAD_MARGIN, ((math.sin(angle), math.cos(angle)),),
                              forward_reach=far, near=near)

    @staticmethod
    def _add_pitch(threats, origin, axis, due, position) -> bool:
        """The line of a Pitcher's ball that leaves in `due` seconds (handoff 248).

        He cannot see which ball it is, so the line holds for both: as wide as
        the curve ball can bend by the time it is at him, until that slower one
        is past, with half a width to spare: on its bend it falls a little back.
        Returns whether a ball meets him before he can walk off."""
        normal = math.sin(axis), math.cos(axis)
        dx, dy = position[0] - origin[0], position[1] - origin[1]
        along, lateral = dx * normal[1] - dy * normal[0], abs(dx * normal[0] + dy * normal[1])
        way = max(0.0, along - _PITCHER_BARREL)

        def flight(speed, loss):
            return (speed - math.sqrt(max(0.0, speed * speed - 2 * loss * way))) / loss

        fast, curve = flight(*_PITCHER_FAST), flight(*_PITCHER_CURVE)
        half = _PITCHER_HALF + _hero_half_width(normal)
        wide = half + min(_PITCHER_BEND_MOST, _PITCHER_BEND * curve ** 3)
        flown = max(0.0, -due)
        behind = _PITCHER_BARREL + _PITCHER_CURVE[0] * flown - _PITCHER_CURVE[1] * flown * flown / 2 if due < 0 else 0.0
        if along + half < behind:
            return False
        threats.append(_RangedZone(origin, wide, (normal,), forward_reach=_PITCHER_RANGE,
                                   near=max(0.0, behind - half) + (wide - half if due < 0 else 0.0)))
        return along > 0 and any(
            lateral < width and -0.05 < due + seconds < (width - lateral) / _HERO_SPEED + 0.05
            for width, seconds in ((half, fast), (wide, curve)))

    @staticmethod
    def _asphodel_zone_near(zone, position, reach):
        if not zone.normals:
            return math.dist(position, zone.origin) <= reach + zone.margin
        nx, ny = zone.normals[0]
        dx, dy = position[0] - zone.origin[0], position[1] - zone.origin[1]
        along, lateral = dx * ny - dy * nx, dx * nx + dy * ny
        return (abs(lateral) <= reach + zone.margin
                and zone.near - reach - zone.margin <= along <= zone.forward_reach + reach + zone.margin)

    def _hero_position_at(self, target_time: float, fallback: tuple[float, float]) -> tuple[float, float]:
        """Interpolate the recorded hero position at `target_time` in the current room."""
        trail = self._hero_trail
        if not trail:
            return fallback
        if target_time >= trail[-1][0]:
            return trail[-1][1]
        for (t0, p0), (t1, p1) in zip(trail, list(trail)[1:]):
            if t0 <= target_time <= t1:
                span = t1 - t0
                if span <= 1e-6:
                    return p1
                frac = (target_time - t0) / span
                return (p0[0] + frac * (p1[0] - p0[0]), p0[1] + frac * (p1[1] - p0[1]))
        return trail[0][1]

    def _note_witch_volley(self, key, origin, position, pose_age, fired_age) -> None:
        """Time and place the elite Witch volley from its drawn charge and the releases that follow.

        Only a drawn charge starts a volley; its lane runs from the Witch
        through the hero's own recorded position when the charge began. A
        release with no charge seen is left to the bolt lane guard in
        _ranged_threats."""
        volley = self._witch_volleys.get(key)
        current = volley is not None and self._game_now - volley[0] <= _VOLLEY_LAST_SHOT + _VOLLEY_SLACK
        if pose_age is not None and origin is not None and position is not None:
            begun = self._game_now - pose_age
            if not current or begun < volley[0]:
                aim = self._hero_position_at(begun - _VOLLEY_AIM_LEAD, position)
                release = volley[1] if current else None
                self._witch_volleys[key] = [begun, release, origin, aim]
        elif fired_age is not None and current:
            volley[1] = self._game_now - fired_age

    def _volley_lanes(self, position):
        """(Witch position, lane direction or None) of every elite Witch volley a bolt may still come from.

        Kept from the stored charge, so a Witch that dies or leaves view
        mid-volley still leaves her lane and line guarded until its last
        bolt passes."""
        lanes, live = [], {}
        for key, volley in self._witch_volleys.items():
            start, release, origin, aim = volley
            distance = math.dist(position, origin)
            flight = min(max(0.0, distance - _BOLT_BARREL), _BOLT_REACH) / _BOLT_SPEED
            last_shot = max(start + _VOLLEY_LAST_SHOT, release if release is not None else -math.inf)
            if self._game_now > last_shot + flight + _VOLLEY_SLACK:
                continue
            live[key] = volley
            length = math.dist(origin, aim)
            lane = (((aim[0] - origin[0]) / length, (aim[1] - origin[1]) / length) if length >= 1 else None)
            lanes.append((origin, lane))
        self._witch_volleys = live
        return lanes

    @staticmethod
    def _lane_offset(lane, point):
        """Signed sideways offset of `point` from the lane, and its clearance (negative inside)."""
        (ox, oy), (ux, uy) = lane
        dx, dy = point[0] - ox, point[1] - oy
        along = dx * ux + dy * uy
        side = ux * dy - uy * dx
        if along < -_VOLLEY_HALF_WIDTH or along > _BOLT_REACH + _VOLLEY_HALF_WIDTH:
            return side, math.inf
        return side, abs(side) - (_VOLLEY_HALF_WIDTH + max(0.0, along) * _VOLLEY_AIM_ERROR)

    def _witch_volley_step(self, action, obs, position, targets, fuses):
        """Guard each elite Witch volley until its last bolt has passed.

        Uses the drawn charge pose, the visible releases, the Witch's
        position and the hero's own path. Swings, casts and dashes are kept.
        A walk is kept when it stays out of every fixed lane (or leaves the
        one he is in on his own side) and goes across every volleying
        Witch's line (diagonally will do out of swing range, straight across
        in it). Otherwise the step that does both and keeps
        closest to the original heading is taken; if walls leave none, a
        step on the hero's own side of the lanes comes before the tracking
        rule, and a lane's centre is crossed only when that side is blocked.
        With no Witch in bolt reach, the lanes alone decide."""
        if not self.witch_volley_steps or position is None:
            return action
        volleys = self._volley_lanes(position)
        move, button, aim = action
        if not volleys or button != IDLE:
            return action
        lanes = [(origin, lane) for origin, lane in volleys if lane is not None]
        lines = []
        for origin, _ in volleys:
            distance = math.dist(position, origin)
            if 1 <= distance <= _BOLT_BARREL + _BOLT_REACH + _VOLLEY_HALF_WIDTH:
                lines.append(((origin[0] - position[0]) / distance, (origin[1] - position[1]) / distance))
        # The guard checks the whole path for safety; progress out of a lane
        # and the ranking use the step the hero really walks this decision.
        stride = max(_RANGED_WALK_STRIDE, _HERO_SPEED * self._decision_seconds)
        guard = stride + COMBAT_GUARD_STEP - _RANGED_WALK_STRIDE

        def unit(choice):
            dx, dy = combat_direction(choice - 1)
            norm = math.hypot(dx, dy)
            return dx / norm, dy / norm

        def reach(choice, length):
            dx, dy = unit(choice)
            return position[0] + dx * length, position[1] + dy * length

        def path(choice):
            return [position] if not choice else [reach(choice, guard * k / 4) for k in range(5)]

        start = [self._lane_offset(lane, position) for lane in lanes]

        def lane_fits(choice, *, keep_side):
            """Never enter a lane the hero is clear of; leave one he is in by at
            least 0.3 of the real step (a 2:1 diagonal against a level lane,
            0.45, does; a walk along it does not); with keep_side, never cross
            a lane's centre. A hold fits only outside every lane."""
            points = path(choice)
            end = reach(choice, stride) if choice else position
            for lane, (side0, gap0) in zip(lanes, start):
                if gap0 < 0 and self._lane_offset(lane, end)[1] < gap0 + 0.3 * stride:
                    return False
                offsets = [self._lane_offset(lane, point) for point in points]
                if gap0 >= 0 and any(gap < 0 for _, gap in offsets):
                    return False
                if keep_side and gap0 < 0 and any(side * side0 < 0 for side, _ in offsets):
                    return False
            return True

        closing = not targets or targets[0][0] > self.config.attack_range
        share = _VOLLEY_ACROSS_CLOSING if closing else _VOLLEY_ACROSS

        def across(choice):
            if not lines:
                return True  # no Witch in bolt reach: the lanes alone decide, a hold included
            if not choice:
                return False
            dx, dy = unit(choice)
            return all(abs(dx * ly - dy * lx) >= share for lx, ly in lines)

        if lane_fits(move, keep_side=True) and across(move):
            return action
        if move:
            want = unit(move)
        elif targets and unit_position(targets[0][3]) is not None:
            tx, ty = unit_position(targets[0][3])
            gap = math.hypot(tx - position[0], ty - position[1])
            want = ((tx - position[0]) / gap, (ty - position[1]) / gap) if gap >= 1 else (0.0, 0.0)
        else:
            want = (0.0, 0.0)
        check = self._ranged_walk_check
        zones = walkgraph.trap_zones(obs)
        view = self._lava_view
        excluded = self._failed_moves - self._unknown_terrain_failures

        def clear(choice):
            if choice in excluded or choice in self._stall_headings:
                return False
            end = reach(choice, guard)
            return (self._walk_clears_walls(obs, position, choice, guard)
                    and self._dash_clears_pits(obs, position, choice, reach=guard)
                    and planner.RoomGrid.zones_clear(position, end, zones, escape=True, tight=True)
                    and _beam_step_clear(position, end, [], fuses)
                    and (view is None or not view.intervals(position, end))
                    and (check is None or check(choice)))

        def rank(choice):
            dx, dy = unit(choice)
            progress = dx * want[0] + dy * want[1]
            end = reach(choice, stride)
            margin = min((self._lane_offset(lane, end)[1] for lane in lanes), default=math.inf)
            # Out of every lane in one step first; then closest to the plan.
            return margin >= 0, progress >= -1e-6, round(progress, 6), margin

        choice = None
        # The hero's own side of a lane comes before the tracking rule: a step
        # across a lane's centre walks through the bolts' fixed path.
        for keep_side, crossing in ((True, True), (True, False), (False, True), (False, False)):
            ranked = sorted((choice for choice in range(1, AIM_SECTORS + 1)
                             if lane_fits(choice, keep_side=keep_side) and (not crossing or across(choice))),
                            key=rank, reverse=True)
            choice = next((choice for choice in ranked if clear(choice)), None)
            if choice is not None:
                break
        if choice is None:
            return action
        self.reflex_movement = self._ranged_walk = True
        self._spawn_walks = None
        self._island_repositioning = False
        self._following_approach = self.approach_pulse = False
        return choice, IDLE, aim

    def _fury_room(self) -> bool:
        return (self._frame_room[0] or "").startswith("A_Boss")

    def _open_ways(self, obs, position, fuses):
        """`clear(heading, distance, dash)`: whether a way is open and leads into no other threat's lane."""
        check, view, traps = self._ranged_walk_check, self._lava_view, walkgraph.trap_zones(obs)
        excluded = self._failed_moves - self._unknown_terrain_failures
        guard = max(COMBAT_GUARD_STEP, _HERO_SPEED * self._decision_seconds + COMBAT_GUARD_STEP - _RANGED_WALK_STRIDE)
        beams = self.estimate_brimstone(obs, position)
        # Another threat's lane is not entered, and one he is in is left.
        lanes = [(zone, zone.clearance(position, position) >= 1) for zone in (*self._lava_ranged, *self._wave_lanes)]

        def clear(choice, far, dash):
            if not choice:
                return (all(outside for _, outside in lanes)
                        and not any(_brimstone_hits(beam, position) for beam in beams))
            if choice in excluded or choice in self._stall_headings:
                return False
            end = LavaView.end(position, choice, far)
            landing = far * 1.3 if dash else max(far, guard)
            last = LavaView.end(position, choice, landing)
            if not dash:
                end = last  # what he walks before the next decision may be more than `far`
            return (all(zone.clearance(end, end) >= 1 and (dash or not outside or zone.clearance(position, end) >= 1)
                        for zone, outside in lanes)
                    and not any(_brimstone_hits(beam, point) for beam in beams
                                for point in (end, last if dash else LavaView.end(position, choice, landing / 2)))
                    and self._walk_clears_walls(obs, position, choice, landing)
                    and self._dash_clears_pits(obs, position, choice, reach=landing)
                    and planner.RoomGrid.zones_clear(position, last, traps, escape=True, tight=True)
                    and _beam_step_clear(position, last, [], fuses)
                    and (view is None or not view.intervals(position, last))
                    and (check is None or check(choice)))

        return clear

    def _step_goal(self, action, obs, position, targets):
        """(unit vector he wants to go, whether he fires the Rail)."""
        move, button, _ = action
        place = unit_position(targets[0][3]) if targets else None
        firing = button == ATTACK and rail.held(obs.get("hero") or {})  # breaking off costs him a round, not a swing
        if move and button == IDLE:
            goal = combat_direction(move - 1)
        elif firing:
            goal = 0.0, 0.0
        elif place is not None and math.dist(place, position) >= 1:
            gap = math.dist(place, position)
            goal = (place[0] - position[0]) / gap, (place[1] - position[1]) / gap
        else:
            goal = 0.0, 0.0
        return goal, firing

    def _butterfly_step(self, action, obs, position, targets, fuses):
        """Another step if it meets clearly fewer of a Soul Catcher's butterflies (handoff 307).

        Not in place of a dodge: a butterfly costs less than most of what he dodges,
        and where he stands still for a dodge he does so on purpose."""
        move, button, aim = action
        if button not in (IDLE, ATTACK) or not self._butterflies.near(position):
            return action
        goal, firing = self._step_goal(action, obs, position, targets)
        ready = self._protective_dash_ready and self._previous_button != DASH
        found = self._butterflies.step(
            position, {choice: combat_direction(choice - 1) for choice in range(1, AIM_SECTORS + 1)},
            move, button == ATTACK and not firing, goal, self._open_ways(obs, position, fuses),
            self.config.dash_distance if ready else None, firing)
        if found is None:
            return action
        return self._shot_step(found, aim)

    def _shot_step(self, found, aim):
        self.reflex_movement = self._ranged_walk = True
        self._spawn_walks = None
        self._island_repositioning = False
        self._following_approach = self.approach_pulse = False
        return found[0], DASH if found[1] else IDLE, aim

    def _witch_bolt_step(self, action, obs, position, targets, fuses, *, dodging=False):
        """Another step if it meets clearly fewer bolts of elite Witches (handoff 294).

        Not in the Furies' rooms, whose rules reckon with the lanes above.
        Casts, dashes and Calls are kept. If he is `dodging` another shot, he
        does not stop for a bolt, and his way out changes only for much."""
        move, button, aim = action
        bolts = self._witch_flight.flying(self._game_now) if position is not None else []
        if not bolts or button not in (IDLE, ATTACK):
            return action
        clear = self._open_ways(obs, position, fuses)
        goal, firing = self._step_goal(action, obs, position, targets)
        ready = self._protective_dash_ready and self._previous_button != DASH
        found = self._witch_flight.step(
            bolts, position, {choice: combat_direction(choice - 1) for choice in range(1, AIM_SECTORS + 1)},
            move, button == ATTACK and not firing, goal, clear, self.config.dash_distance if ready else None, dodging)
        if found is None:
            return action
        return self._shot_step(found, aim)

    def _ranged_threats(self, position, facing, targets):
        """Track visible poses and generic fire cues independently of movement."""
        if position is not None and (not self._hero_trail or self._hero_trail[-1][0] < self._game_now):
            self._hero_trail.append((self._game_now, position))
        asphodel = (self._frame_room[0] or "").startswith("B_")
        charges, witch_ages, splitters = {}, {}, {}
        # The bombs fly on whatever becomes of the Grenadier.
        clusters = {key: burst for key, burst in self._cluster_launches.items() if burst.blasts(self._game_now)}
        bomber_samples, lob_poses = {}, {}
        splitter_samples, splitter_anchors = {}, {}
        threats, release_dash = [], False
        self._lob_zones = [(key, zone, expires) for key, zone, expires in self._lob_zones
                           if self._game_now < expires - 1e-6]
        for row in targets:
            distance, _, _, enemy = row
            name = enemy.get("name")
            key = (enemy.get("id"), name)
            origin = unit_position(enemy)
            age = enemy.get("firedAgo")
            if age is None:
                age = math.inf
            if name in _CATCHERS:
                if origin is not None and not enemy.get("lastSeen") and self._cue_view.launch_seen(origin):
                    self._butterflies.observe(
                        key, self._game_now, origin,
                        math.radians(enemy["angle"]) if enemy.get("angle") is not None else _bearing(row, facing) + math.pi,
                        age if math.isfinite(age) else None, name != _CATCHER)
            elif name == "LightRangedElite":
                pose = enemy.get("windup") or {}
                charging = pose.get("name") == _ELITE_WITCH_CHARGE
                previous_age = self._witch_ages.get(key, math.inf)
                witch_ages[key] = age
                if not self._fury_room():
                    if origin is not None:
                        self._witch_flight.observe(
                            key, self._game_now, origin,
                            math.radians(enemy["angle"]) if enemy.get("angle") is not None else _bearing(row, facing) + math.pi,
                            pose.get("ago") or 0.0 if charging else None, age if age <= 0.15 and age < previous_age else None,
                            watched=not pose and not enemy.get("lastSeen") and not self._cue_view.lost_sight(enemy.get("id"))
                            and cue_in_view(self._cue_view.box, origin))
                    continue
                self._note_witch_volley(key, origin, position, pose.get("ago") or 0 if charging else None,
                                        age if age <= 0.15 and age < previous_age else None)
                if (not charging and age <= 0.15 and (key in self._witch_charges or age < previous_age)
                        and distance <= _BOLT_REACH):
                    angle = (math.radians(enemy["angle"]) if enemy.get("angle") is not None
                             else _bearing(row, facing))
                    normal = (math.sin(angle), math.cos(angle))
                    zone = _RangedZone(origin, _BOLT_HALF_WIDTH, (normal,), forward_reach=_BOLT_REACH)
                    self._witch_bolts.append((zone, self._game_now - age))
                    release_dash |= distance <= 400
                if charging and distance <= _BOLT_REACH:
                    pose_age = pose.get("ago") or 0
                    charge = self._witch_charges.get(key)
                    if charge is None or pose_age < charge.age:
                        angle = _bearing(row, facing)
                        normal = (math.sin(angle), math.cos(angle))
                        zone = _RangedZone(origin, _WITCH_CHARGE_CLEARANCE, (normal,), _WITCH_SPREAD)
                        charge = _TimedRangedZone(zone, 0, pose_age)
                    charge.age = pose_age
                    charges[key] = charge
                    threats.append(charge.zone)
            elif name in _BOMBERS:
                prev = self._bomber_samples.get(key)
                previous_age, previous_origin, prev_now, previous_axis, since = (
                    prev if prev is not None else (math.inf, origin, self._game_now - _DECISION_GAME_SECONDS,
                                                   None, self._game_now))
                if self._cue_view.lost_sight(enemy.get("id")):
                    since = self._game_now  # near the picture's edge no charge would show
                dt = max(0.0, self._game_now - prev_now)
                axis = math.radians(enemy["angle"]) if enemy.get("angle") is not None else None
                bomber_samples[key] = age, origin, self._game_now, axis, since
                posed = self._lob_pose_seen.get(key, -math.inf)
                if (enemy.get("windup") or {}).get("name") == _LOB_CHARGE:
                    posed = self._game_now
                if self._game_now - posed <= _BURST_AFTER_CHARGE:
                    lob_poses[key] = posed
                shown = clusters.get(key)
                if (shown is not None and self._game_now - shown.launch <= _BURST_STANDS
                        and not self._cue_view.lost_sight(enemy.get("id"))
                        and math.dist(origin, shown.origin) > _BURST_LEAP):
                    del clusters[key]  # he sees it leap: no shot after all

                fresh_fire = (
                    asphodel and prev is not None and age <= max(0.45, dt + _FRAME_SECONDS)
                    and (not math.isfinite(previous_age) or age < previous_age
                         or (dt > 0.35 and age < dt - 0.10 and age + 0.08 < previous_age + dt))
                ) or (age <= max(0.15, min(0.45, dt + _FRAME_SECONDS)) and age < previous_age)
                if fresh_fire:
                    fraction = min(1.0, age / max(dt if asphodel or age > 0.15 else _DECISION_GAME_SECONDS, _FRAME_SECONDS))
                    launch_origin = origin
                    launch_hero = position
                    launch_distance = distance
                    if position is not None and prev is not None:
                        launch_origin = tuple(a + fraction * (b - a) for a, b in zip(origin, previous_origin))
                        if asphodel and age > _DECISION_GAME_SECONDS:
                            launch_hero = self._hero_position_at(self._game_now - age, position)
                        elif self._previous_position is not None:
                            launch_hero = tuple(a + fraction * (b - a)
                                                for a, b in zip(position, self._previous_position))
                        launch_distance = math.dist(launch_origin, launch_hero)
                    launched = self._game_now - age
                    facing_then = previous_axis if previous_axis is not None else axis
                    burst = (launched - posed >= _BURST_AFTER_CHARGE and launched - since >= _BURST_WATCHED
                             and previous_age + launched - prev_now >= _BURST_AFTER_FIRE
                             and math.dist(origin, previous_origin) <= _BURST_STILL
                             and launched - prev_now <= _BURST_BLIND and facing_then is not None)
                    lob = not burst and (launched - posed <= _LOB_CHARGE_MEMORY or (
                        asphodel and dt > 0.25 and launch_distance > _CLUSTER_SELECTION_RANGE
                        and age <= max(0.45, dt + _FRAME_SECONDS)))
                    if lob and launch_hero is not None:
                        release_dash |= distance <= self.config.attack_range
                        zone = _RangedZone(launch_hero, _LOB_CLEARANCE, y_scale=bomb_bursts.FLAT)
                        self._lob_zones.append((key, zone, self._game_now + _LOB_WINDOW - age))
                    # Its clock can vanish for a look: the same shot is not a new one.
                    if burst and (shown is None or abs(shown.launch - launched) > 0.1):
                        clusters[key] = bomb_bursts.Burst(previous_origin, facing_then, launched)
            elif name == _DOOMSTONE and distance <= _SPLITTER_REACH and enemy.get("angle") is not None:
                axis = math.radians(enemy["angle"])
                previous_age, previous_origin = self._splitter_samples.get(key, (math.inf, origin))
                splitter_samples[key] = age, origin
                anchor = self._splitter_anchors.get(key)
                patterns = self._splitter_cues.get(key, [])
                if patterns:
                    interval = (age - previous_age if math.isfinite(age) and age > previous_age
                                else self._frame_delta_seconds)
                    for cue in patterns:
                        cue.elapsed += interval
                patterns = [cue for cue in patterns if cue.elapsed <= _SPLITTER_WINDOW + 1e-6
                            and (cue.elapsed >= _SPLITTER_ROOTED_WINDOW
                                 or math.dist(origin, cue.zone.origin) <= _SPLITTER_REPOSITION_STEP
                                 or abs(math.remainder(axis - cue.axis, math.tau)) <= _SPLITTER_SAME_AXIS)]
                # Generic fire resets also arrive during movement and repeatedly
                # from the same pose. A ray volley starts from settled ground.
                # Keep the original expiry for repeat cues from that pose.
                # An early walk and turn discredits a moving or pre-shot cue.
                # Retain the tail of a full volley after the source moves.
                same_pose = (anchor is not None
                             and math.dist(origin, anchor[0]) <= _SPLITTER_SETTLED_STEP
                             and abs(math.remainder(axis - anchor[1], math.pi / 4)) <= _SPLITTER_SAME_AXIS)
                # A same-pose reset can be a new volley after a quiet interval.
                # Require the old volley to expire so fragment resets cannot
                # stack or refresh a guard from the same position and axis.
                quiet_refire = not patterns and previous_age >= _SPLITTER_REFIRE_QUIET
                if (age <= 0.15 and age < previous_age
                        and math.dist(origin, previous_origin) <= _SPLITTER_SETTLED_STEP
                        and (not same_pose or quiet_refire)):
                    angles = [axis + index * math.pi / 4 for index in range(4)]
                    normals = tuple((math.sin(angle), math.cos(angle)) for angle in angles)
                    patterns.append(_SplitterVolley(_RangedZone(origin, _SPLITTER_CLEARANCE, normals), axis, age))
                    anchor = origin, axis
                if anchor is not None:
                    splitter_anchors[key] = anchor
                if patterns:
                    splitters[key] = patterns
                    threats.extend(cue.zone for cue in patterns)
        self._witch_charges, self._witch_ages = charges, witch_ages
        for key in self._witch_flight.keys():
            if key not in witch_ages and key[0] not in self._cue_view.lost:
                self._witch_flight.dead(key, self._game_now)
        witch_bolts = self._witch_flight.active(self._game_now)
        catchers = {(row[3].get("id"), row[3].get("name")) for row in targets}
        for key in self._butterflies.keys():
            if key not in catchers and key[0] not in self._cue_view.lost:
                self._butterflies.dead(key)
        self._butterflies.advance(self._game_now, position)
        # A bolt is still in flight after its caster moves or dies. Keep the
        # early volley guard, then guard only the part the bolt can still reach
        # on the next few decisions. The visible release supplied its axis.
        bolts = []
        for zone, launch in self._witch_bolts:
            age = self._game_now - launch
            rear = _BOLT_BARREL + max(0.0, age - _BOLT_SAMPLE_SLACK) * _BOLT_SPEED
            if rear > _BOLT_REACH:
                continue
            bolts.append((zone, launch))
            if age <= _BOLT_INITIAL_GUARD + 1e-9:
                threats.append(zone)
            else:
                front = min(_BOLT_REACH, _BOLT_BARREL + (age + _BOLT_LATE_LOOKAHEAD) * _BOLT_SPEED)
                threats.append(_FlyingBolt(zone.origin, zone.margin, zone.normals,
                                           forward_reach=front, near=rear))
        self._witch_bolts = bolts
        self._cluster_launches, self._splitter_cues = clusters, splitters
        self._splitter_samples, self._splitter_anchors = splitter_samples, splitter_anchors
        self._bomber_samples, self._lob_pose_seen = bomber_samples, lob_poses
        for burst in clusters.values():
            threats.extend(_BombZone(centre, bomb_bursts.RADIUS + bomb_bursts.WALK_ROOM, y_scale=bomb_bursts.FLAT,
                                     left=left, strike=_BURST_STRIKE)
                           for centre, left in burst.blasts(self._game_now))
        # When the same attacker moves on to a cluster, give its fresh
        # cluster cue priority over its older inferred lob centre.
        for key, zone, expires in self._lob_zones:
            if key in clusters:
                continue
            threats.append(zone)
            if (asphodel and position is not None and zone.clearance(position, position) < 1
                    and (self._decision_seconds > 0.15
                         or (expires - self._game_now <= _LOB_WINDOW - 0.30
                             and zone.clearance(position, position) < 0.75))):
                release_dash = True
        beams = {}
        for row in targets:
            enemy = row[3]
            key = (enemy.get("id"), enemy.get("name"))
            beam = self._joint_beams.get(key)
            if beam is not None:
                beam.elapsed += _DECISION_GAME_SECONDS
            if (threats or witch_bolts or beam is not None) and recent_beam_fire(enemy):
                age = enemy["beamFiredAgo"]
                if beam is None or age < beam.age:
                    cue = self._beam_fire_cues.get(key)
                    angle = _bearing(row, facing)
                    origin = cue.origin if cue else position
                    normal = cue.normal if cue else (math.sin(angle), math.cos(angle))
                    beam = _TimedRangedZone(_RangedZone(origin, 100.0, (normal,)), age, age)
                beam.age = age
            if beam is not None and beam.elapsed <= _JOINT_BEAM_WINDOW:
                beams[key] = beam
        self._joint_beams = beams
        threats.extend(beam.zone for beam in beams.values())
        return threats, release_dash

    def _ranged_attack(self, targets, facing, fuses):
        for row in targets:
            angle = _bearing(row, facing)
            if row[0] > self.config.attack_range:
                break
            if abs(math.remainder(angle - facing, math.tau)) > math.radians(self.config.facing_tolerance):
                continue
            aim = aim_sector(angle)
            wave = 1050 if self._piercing_wave else 0
            if _safe_to_fire(fuses, targets, aim, line_range=wave, melee_facing=facing):
                return aim
        return None

    def _windup_escape_zone(self, row, facing, *, reach=None, clearance=None):
        """Geometry of the particular visible cue that triggered the reflex."""
        enemy = row[3]
        touchdown = self._touchdowns.get(enemy.get("id")) if _is_crusher(enemy) else None
        if touchdown is not None:
            return _RangedZone(touchdown[0], touchdown[1], y_scale=_TOUCHDOWN_Y_SCALE)
        name = enemy["windup"]["name"]
        origin = unit_position(enemy)
        radius = _WHIRL_RADIUS.get(name)
        if radius:
            return _RangedZone(origin, radius)
        angle = _bearing(row, facing)
        if name == _SHIELD_PUNCH and enemy.get("name") == _SHIELD_ELITE:
            reach = reach or _SHIELD_PUNCH_REACH
        reach = reach or _LUNGE_REACH.get(name) or _BOSS_ROOM_REACH.get(name) or _BEAM_REACH
        if name in _BOSS_ROOM_REACH:
            hero_at_cast, _, _, origin = self._bolt_origins[enemy.get("id"), name]
            if origin != hero_at_cast:
                angle = math.atan2(origin[1] - hero_at_cast[1], hero_at_cast[0] - origin[0])
        elif name not in _BEAM_CUES and enemy.get("angle") is not None:
            angle = math.radians(enemy["angle"])
        # Use a narrow buffer around the drawn lunge direction. Walking
        # dodges may leave it over several pulses, unlike a dash landing.
        if clearance is None:
            clearance = _BOLT_REFLEX_CLEARANCE if name in _BOSS_ROOM_REACH else _LUNGE_REFLEX_CLEARANCE
        return _RangedZone(origin, clearance, ((math.sin(angle), math.cos(angle)),), forward_reach=reach)

    def _walk_clears_walls(self, obs, position, move, stride) -> bool:
        _, grid, (aligned, mirror) = self._combat_approach.terrain_view(obs)
        if not aligned or position is None:
            return True
        dx, dy = combat_direction(move - 1)
        end = position[0] + dx * stride, position[1] + dy * stride
        # Walls only: the pit test is separate, and a segment starting inside
        # a pit fails the combined test for every heading (review of 43a8bbe).
        start, end = planner.transform(position, mirror), planner.transform(end, mirror)
        return not any(grid._intersecting_polygons(start, end, kind="wall"))

    def _dash_clears_pits(self, obs, position, move, *, reach=None) -> bool:
        if position is None or not move:
            return True
        _, grid, (aligned, mirror) = self._combat_approach.terrain_view(obs)
        if not aligned:
            return True
        dx, dy = combat_direction(move - 1)
        if reach is None:
            reach = self.config.dash_distance * _LANDING_FRACTIONS[-1]
        end = position[0] + dx * reach, position[1] + dy * reach
        return gap_step_clear(grid, planner.transform(position, mirror), planner.transform(end, mirror))

    def _evade_ranged(self, threats, obs, position, facing, targets, hazards, fuses, release_dash,
                      preferred=None, *, reflex=False, emergency=False, source=None, escape_zone=None,
                      inset_preference=True, retry_failed=False, rage_spokes=None, reserve_dash=False, replan=False):
        # The way out and the aim must not follow an enemy he can not see (hard rule 5).
        gone = self._cue_view.lost_sight if self._frame_room[0] in _BULL_ROOMS else self._cue_view.off_screen
        targets = [row for row in targets if not row[3].get("lastSeen") and not gone(row[3].get("id"))]
        if not threats or position is None:
            if self._walk_cue and self._walk_cue[0] == "ranged":
                self._walk_cue = None
            return None
        room = obs.get("room") or {}
        guarded_escape = bool(self._asphodel_zones) or ((room.get("name") or "").startswith("B_") and bool(threats))
        # The preferred-action pass uses the same stall evidence as the
        # first pass. Recording it again can blacklist the previous cue's walk.
        if preferred is None and not reflex and not retry_failed and not replan:
            cue = ("ranged", room.get("name"), room.get("depth"))
            # A failed gap walk is local to the build. A later attack can
            # need the same heading for a dodge from a different position.
            self._note_stall(cue + ("rage spokes",) if rage_spokes is not None else cue, position)
        _, grid, (aligned, mirror) = self._combat_approach.terrain_view(obs)
        mapped_start = planner.transform(position, mirror)
        lava_zones = [(*unit_position(row[3]), _LAVA_CLEARANCE) for row in hazards
                      if hazard_class(row[3]) == "lava" and not row[3].get("disabled")
                      and (self._lava_view is None
                          or self._lava_view.grid is None or row[3].get("id") not in self._lava_view.grid.lava_ids)]
        zones = [*walkgraph.trap_zones(obs), *lava_zones]

        # A decision can span more than 0.1 s of game time (slow decisions or
        # a faster game, measured from the bridge frames). Size the walk and its
        # guard to how far the hero really walks in one decision (review of
        # f5ff6e3: a 162-unit walk at 0.3 s crossed the lunge box).
        walk_stride = max(_RANGED_WALK_STRIDE, _HERO_SPEED * self._decision_seconds)
        walk_guard = walk_stride + COMBAT_GUARD_STEP - _RANGED_WALK_STRIDE

        def endpoint(move, stride):
            dx, dy = combat_direction(move - 1)
            return position[0] + dx * stride, position[1] + dy * stride

        def mapped_clear(move, stride):
            return grid.terrain_step_clear(mapped_start, planner.transform(endpoint(move, stride), mirror),
                                           include_lava=False)

        # An aligned room can still put the observed hero inside mapped
        # clearance. If every heading fails, ignore terrain for this pulse.
        terrain_unknown = aligned and not any(
            mapped_clear(move, COMBAT_GUARD_STEP) for move in range(1, AIM_SECTORS + 1)
        )
        if not terrain_unknown and self._unknown_terrain_failures:
            # Back on mapped floor the terrain check vetoes walls itself, so
            # failures recorded while it was off no longer hold (Grok, 094 r3:
            # otherwise the hero idles on the first clear cells near the wall).
            # Only once the hero has left the stall: a position jittering
            # across the mapped wall edge keeps them (Grok, 094 r4 livelock).
            cleared = [move for move in self._unknown_terrain_failures
                       if move not in self._ranged_stall_origins
                       or math.dist(position, self._ranged_stall_origins[move]) >= _UNKNOWN_STALL_CLEAR]
            for move in cleared:
                self._failed_moves.discard(move)
                self._ranged_stall_origins.pop(move, None)
                self._ranged_stall_times.pop(move, None)
                self._unknown_terrain_failures.discard(move)

        def no_gap(move, stride):
            # Even with wall clearance unknown, never step into a mapped pit.
            return gap_step_clear(grid, mapped_start, planner.transform(endpoint(move, stride), mirror))

        def terrain_clear(move, stride):
            if not aligned:
                return True
            if terrain_unknown and not guarded_escape:
                return no_gap(move, stride)
            return mapped_clear(move, stride)

        initial = [zone.clearance(position, position) for zone in threats]
        start = tuple(sorted(min(1.0, gap) for gap in initial))
        exposed = start[0] < 1

        def walk_clearance(zone, end):
            if isinstance(zone, _ShieldSpinZone):
                return zone.walk_clearance(position, end)
            return zone.clearance(position, end)

        def score(end, *, guard_end=None, pairs=None):
            # Rank worst clearance first. From safety guard the whole walk;
            # when escaping, require progress at the nominal endpoint.
            gaps = (walk_clearance(zone, guard_end) if gap >= 1 and guard_end is not None
                    else _exit_clearance(zone, position, end)
                    for zone, gap in (zip(threats, initial) if pairs is None else pairs))
            return tuple(sorted(min(1.0, gap) for gap in gaps))

        if self._spawn_walks is not None:
            def ranged_clear(origin, move):
                if not move:
                    return True
                end = LavaView.end(origin, move, walk_stride)
                guard_end = LavaView.end(origin, move, walk_guard)
                for zone in threats:
                    gap = zone.clearance(origin, origin)
                    # Check the full guard from safety. Inside a footprint,
                    # compare clearance at the start and nominal endpoint.
                    if (zone.clearance(origin, guard_end) if gap >= 1
                            else _exit_clearance(zone, origin, end)) < min(1.0, gap):
                        return False
                return True

            self.spawn_wait_ranged_clear = ranged_clear

        damage = self._damage_steps == self.config.recent_damage_steps
        if targets:
            close_damage = self._damage_steps and targets[0][0] < self.config.dash_range
            aim = aim_sector(_bearing(targets[0], facing))
        else:
            # Meg can briefly disappear while her shots are in flight.
            close_damage = False
            origin = self._meg_origin or position
            aim = aim_sector(math.atan2(-(origin[1] - position[1]), origin[0] - position[0])
                             if origin != position else facing)
        away = (aim + _HALF_TURN) % AIM_SECTORS
        headings = range(1, AIM_SECTORS + 1)
        # On mapped floor the terrain check vetoes walls itself, so failures
        # recorded with terrain unknown do not exclude a heading there; they
        # are kept for the next unknown sample until the hero has left
        # (Grok and Antigravity, 094 r5: an idle within 20 units otherwise).
        excluded = (self._failed_moves if terrain_unknown
                    else self._failed_moves - self._unknown_terrain_failures)
        moves = [move for move in headings if move not in excluded]
        if retry_failed or (terrain_unknown and not moves):
            moves = list(headings)

        can_retry = terrain_unknown and len(moves) < AIM_SECTORS

        def retry_unknown_terrain():
            # The untried headings may all fail pit or hazard checks. Give
            # the failed headings a turn through the same checks before idling.
            return self._evade_ranged(
                threats, obs, position, facing, targets, hazards, fuses, release_dash, preferred,
                reflex=reflex, emergency=emergency, source=source, escape_zone=escape_zone,
                inset_preference=inset_preference, retry_failed=True, rage_spokes=rage_spokes,
                reserve_dash=reserve_dash, replan=replan,
            )

        blasts_taken = ()  # bombs due after a dash of now that he accepts, if no landing is free

        def landed(zone):
            if isinstance(zone, _BombZone):
                return zone.after_dash(any(zone is bomb for bomb in blasts_taken))
            return zone.after_dash() if isinstance(zone, (_SlamZone, _ShieldSpinZone, _StoneRing)) else zone

        def dash_score(move):
            if move not in moves:
                return None
            ends = [endpoint(move, self.config.dash_distance * fraction) for fraction in _LANDING_FRACTIONS]
            dash_reach = self.config.dash_distance * _LANDING_FRACTIONS[-1]
            if guarded_escape:
                view = self._lava_view
                near = endpoint(move, self.config.dash_distance * planner.LAVA_DASH_FRACTIONS[0])
                dash_reach = self.config.dash_distance * planner.LAVA_DASH_FRACTIONS[-1]
                far = endpoint(move, dash_reach)
                if ((view is not None and not view.landing_clear(near, far))
                        or not _beam_step_clear(near, far, zones, [])
                        or not planner.RoomGrid.zones_clear(position, far, escape_zones, escape=True, tight=True)
                        or any((landed(zone).clearance(near, far) if isinstance(zone, _BombZone) else zone.landing_clearance(near, far))
                               < (1 if gap >= 1 else _dash_need(zone, gap))
                               for zone, gap in zip(threats, initial))):
                    return None
            if (not terrain_clear(move, dash_reach)
                    or (self._lava_view is not None
                        and self._lava_view.intervals(position, endpoint(
                            move, self.config.dash_distance * planner.LAVA_DASH_FRACTIONS[-1]))
                        and not self._lava_view.dash_clear(position, move, self.config.dash_distance))):
                return None
            # Off-screen circles can reach the nominal landings (0.75 and 1.0
            # of the dash) only beyond the camera gate's inset.
            if not all(self._lightning_landing_clear(end)
                       for end, fraction in zip(ends, _LANDING_FRACTIONS) if fraction <= 1):
                return None
            for end in ends:
                if any(math.dist(end, centre[:2]) <= centre[2] for centre in landings):
                    return None
                if any(_in_blast(unit.get("name") or "", end[0] - position[0] - dx,
                                 end[1] - position[1] - dy) for _, dx, dy, unit in landing_fuses):
                    return None
            # A reflex dash while circles are drawn must not land in a zone
            # the hero is clear of, even when it improves the worst clearance:
            # out of one circle into the next is no escape (review of fc52acb).
            if reflex and self._lightning_drawn and any(
                    gap >= 1 and zone.clearance(end, end) < 1 for zone, gap in zip(threats, initial) for end in ends):
                return None
            if reflex and any(isinstance(zone, _RockZone) and gap >= 1 and zone.landing_clearance(end, end) < 1
                              for zone, gap in zip(threats, initial) for end in ends):
                return None  # the same for the rings of falling rocks
            pairs = [(landed(zone), gap) for zone, gap in zip(threats, initial)]
            return min(score(end, pairs=pairs) for end in ends)

        def landing_key(move, rank):
            # While circles are drawn, a dash that clears every zone at every
            # landing ranks first; among those, one whose whole landing range,
            # the 1.3 overshoot included, stays inside the off-screen inset,
            # then the overshoot farthest from the drawn circles (lead
            # decision on the review of fc52acb). A heading that lands in a
            # drawn circle never beats one that clears it.
            if not self._lightning_drawn:
                return ()
            if rank is None or rank[0] < 1:
                return (False,)
            return (True, *self._lightning_overshoot_key(position, move))

        escape_zones = lava_escape_zones(obs) if guarded_escape else ()
        landing_rows = _landing_rows(hazards)
        landings = [(*unit_position(row[3]), _LANDING_CLEARANCE) for row in landing_rows
                    if hazard_class(row[3]) == "plate"] + lava_zones
        landing_fuses = [row for row in landing_rows if hazard_class(row[3]) == "fuse"]

        view = self._lava_view
        static = LavaView(obs, view.grid, view.mirror) if view and view.magma else view

        def walk_score(move, *, guard=walk_guard, allow_magma=False, pairs=None):
            pairs = list(zip(threats, initial)) if pairs is None else pairs
            if move not in moves:
                return None
            stride = min(walk_stride, guard)
            end = endpoint(move, guard)
            lava = static if allow_magma else view
            if guarded_escape and (
                (lava is not None and not lava.walk_clear(position, endpoint(move, stride), end))
                or not planner.RoomGrid.zones_clear(position, end, escape_zones, escape=True, tight=True)
                or any(gap >= 1 and zone.clearance(position, end) < 1 for zone, gap in pairs)
            ):
                return None
            if (terrain_clear(move, guard) and _beam_step_clear(position, end, zones, fuses)
                    and (lava is None or not lava.intervals(position, end))):
                return score(endpoint(move, stride), guard_end=end, pairs=pairs)
            return None

        def timed_dodge():
            """The walk that meets the fewest pellets, 0 if a stop is as good, or
            None if a hit is likely whatever he does (handoff 188).

            Lanes say where pellets will be, not when. Everything that is not
            a pellet keeps its ordinary checks."""
            others = [(zone, gap) for zone, gap in zip(threats, initial)
                      if not any(zone is lane for lane in (*self._shot_zones, *self._pellet_lanes))]

            def not_clear(move, guard):
                rank = walk_score(move, guard=guard, pairs=others)
                return rank is None or any(gap < 1 for gap in rank)

            paths, options = [walk_path(position, (0.0, 0.0), 0.0)], [(0, 0.0)]
            for move in moves:
                if not_clear(move, walk_guard):
                    continue
                for seconds in WALKS:
                    distance = seconds * _HERO_SPEED
                    if distance > walk_guard and not_clear(move, distance + 25):
                        break
                    paths.append(walk_path(position, combat_direction(move - 1), seconds))
                    options.append((move, seconds))
            hits = expected_hits(paths, self._pellets)
            better = [i for i in range(1, len(options)) if hits[0] - hits[i] >= _PELLET_GAIN]
            if better:
                return options[min(better, key=lambda i: (
                    round(float(hits[i]), 1), options[i][0] != self._previous_move, options[i][1]))][0]
            return 0 if hits[0] < _PELLET_CERTAIN else None

        def burst_dodge():
            """Out of a Grenadier's three bombs: (action, or None; whether to wait for the dash).

            He walks if a walk gets him clear of each bomb by its time. If he is
            still on one when it is due, he dashes: the dash protects him."""
            nonlocal blasts_taken
            due = min((zone.left for zone, gap in zip(threats, initial)
                       if isinstance(zone, _BombZone) and gap < 1), default=0.0) - self._decision_seconds
            if due <= _BURST_DASH[0] and any(zone.left <= _BURST_DASH[1] and bomb_bursts.caught(position, zone.origin, 0)
                                             for zone in threats if isinstance(zone, _BombZone)):
                # Now or never. If every landing lies on a bomb that is due after the
                # dash, he takes as few of those as he can, and fewer than where he is.
                held = sum(bomb_bursts.caught(position, zone.origin, 0) for zone in threats if isinstance(zone, _BombZone))
                late = [zone for zone in threats if isinstance(zone, _BombZone) and zone.left >= _BURST_DASH[1]]
                for blasts_taken in itertools.chain.from_iterable(
                        itertools.combinations(late, count) for count in range(min(3, held))):
                    if (dash := escape_dash()) is not None:
                        return dash, False
                blasts_taken = ()
            others = [(zone, gap) for zone, gap in zip(threats, initial) if not isinstance(zone, _BombZone)]
            if release_dash and any(gap < 1 for _, gap in others) and (dash := escape_dash()) is not None:
                return dash, False  # another attack that is on him cannot wait for a walk
            before = tuple(sorted(min(1.0, gap) for _, gap in others))
            bombs = [zone for zone in threats if isinstance(zone, _BombZone)]
            ways = bomb_bursts.ways_out(position, {move: combat_direction(move - 1) for move in moves},
                                        [(zone.origin, zone.left) for zone in bombs], _HERO_SPEED,
                                        least=self._decision_seconds * _HERO_SPEED)
            for move, way in sorted(ways.items(), key=lambda row: (
                    round(row[1] / _RANGED_WALK_STRIDE), row[0] != self._previous_move, row[0])):
                rank = walk_score(move, guard=max(walk_guard, way + 25), pairs=others)
                if rank is not None and rank >= before:
                    return (move, IDLE, aim), False
            # Another attack that is on him now may still take the dash.
            return None, due > _BURST_DASH[0] and all(gap >= 1 for _, gap in others)

        def walk_clear(move):
            if not move:
                return True
            rank = walk_score(move)
            return rank is not None and rank >= start

        self._ranged_walk_check = walk_clear
        # If poison is all he evades: that check, whether a heading passes it but for the poison, and the puddles.
        self._spilt_walk = ((walk_clear, lambda move: walk_score(move, pairs=()) is not None, tuple(threats))
                            if threats and all(isinstance(zone, _PuddleZone) for zone in threats) else None)
        if room.get("name") == "C_MiniBoss02" and aligned and not terrain_unknown:
            self._bow_walk_score = lambda move: walk_score(move) if move else start
            self._bow_dash_score = dash_score

        def magma_crossing_clear(move):
            rank = walk_score(move, allow_magma=True)
            return rank is not None and rank >= start

        self._ranged_magma_check = None
        self._ranged_terrain_unknown = terrain_unknown
        # Unstick may still rewrite the move while terrain is unknown; it must
        # not turn it into a pit (review of 9c88ed2).
        self._gap_veto = (lambda move: not move or no_gap(move, COMBAT_GUARD_STEP)) if terrain_unknown else None

        if rage_spokes is not None and preferred is not None:
            initial_gap = rage_spokes.clearance(position, position)

            def gap_walk(move):
                if not move or not walk_clear(move):
                    return False
                if initial_gap >= 1:
                    return rage_spokes.clearance(position, endpoint(move, walk_guard)) >= 1
                end = endpoint(move, walk_stride)
                return rage_spokes.clearance(end, end) > initial_gap + 1e-9

            move, button, preferred_aim = preferred
            self._ranged_walk_check = gap_walk
            if initial_gap >= 1 and (
                not move or (button != DASH and gap_walk(move))
                or (button == DASH and dash_score(move) == start and all(
                    rage_spokes.clearance(end, end) >= 1
                    for end in (endpoint(move, self.config.dash_distance * fraction)
                                for fraction in _LANDING_FRACTIONS)
                ))
            ):
                return None
            self.reflex_movement = self._ranged_walk = True
            if initial_gap < 1:
                # From a spoke take the walk that opens the most lateral
                # clearance. The spacing and terrain guard still vets it.
                candidates = []
                for choice in moves:
                    if gap_walk(choice):
                        end = endpoint(choice, walk_stride)
                        candidates.append((rage_spokes.clearance(end, end), choice == self._previous_move, choice))
                if candidates:
                    return max(candidates)[-1], IDLE, preferred_aim
            if initial_gap >= 1 and button == ATTACK:
                return 0, ATTACK, preferred_aim
            if can_retry:
                return retry_unknown_terrain()
            return 0, IDLE, preferred_aim

        def heading_rank(move, rank):
            return (rank, math.cos((move - 1 - aim) * SECTOR_ANGLE),
                    math.cos((move - self._previous_move) * SECTOR_ANGLE))

        if reflex:
            move, button, reflex_aim = preferred
            rank_move = dash_score if button == DASH else walk_score
            if not move and not terrain_unknown and not (guarded_escape and exposed):
                return None
            preferred_rank = rank_move(move) if move else None
            accepted = preferred_rank is not None and preferred_rank >= start
            # An accepted dash that lands in a drawn circle, or whose overshoot
            # leaves the off-screen inset, gives way to one that lands better
            # by landing_key, if any (Antigravity review of 5d4ab22).
            ranked_dash = button == DASH and inset_preference and self._lightning_drawn
            deferred = accepted and ranked_dash and landing_key(move, preferred_rank)[:2] != (True, True)
            if accepted and not deferred:
                return None
            reference = move or _away(reflex_aim)

            def alignment(choice):
                return math.cos((choice - reference) * SECTOR_ANGLE)

            def preserves_escape(choice, *, dash):
                if source is not None:
                    sx, sy = source[0] - position[0], source[1] - position[1]
                    dx, dy = combat_direction(choice - 1)
                    if ((sx or sy) and sx * dx + sy * dy
                            >= math.hypot(sx, sy) * math.hypot(dx, dy) * (math.sqrt(0.5) - 1e-9)):
                        return False
                if escape_zone is None:
                    # With no visible lava edge, continue back towards the
                    # entry side instead of guessing a different exit.
                    return alignment(choice) > 1e-9
                if dash:
                    for fraction in _LANDING_FRACTIONS:
                        end = endpoint(choice, self.config.dash_distance * fraction)
                        if escape_zone.clearance(end, end) < 1:
                            return False
                    return True
                end = endpoint(choice, walk_stride)
                initial_gap = escape_zone.clearance(position, position)
                if initial_gap >= 1:
                    return escape_zone.clearance(position, endpoint(choice, walk_guard)) >= 1
                return escape_zone.clearance(end, end) > initial_gap + 1e-9

            candidates = [((*landing_key(choice, rank), rank) if ranked_dash else rank, alignment(choice), choice)
                          for choice in moves
                          if preserves_escape(choice, dash=button == DASH)
                          and (rank := rank_move(choice)) is not None and rank >= start]
            if deferred and (not candidates or max(candidates)[0][:-1] <= landing_key(move, preferred_rank)):
                return None
            self._ranged_walk = True
            if candidates:
                return max(candidates)[-1], button, reflex_aim
            if emergency:
                # Keep the immediate escape when every heading conflicts.
                return None
            if button == DASH or terrain_unknown:
                candidates = [(rank, alignment(choice), choice) for choice in moves
                              if preserves_escape(choice, dash=False)
                              and (rank := walk_score(choice)) is not None
                              and (rank >= start or terrain_unknown)]
                if candidates:
                    return max(candidates)[-1], IDLE, reflex_aim
            if can_retry:
                return retry_unknown_terrain()
            return 0, IDLE, reflex_aim

        lob_only = not self._cluster_launches and len(threats) == len(self._lob_zones)
        bomber = next((row for row in targets if row[3].get("name") in _BOMBERS), None) if lob_only else None
        stone = next((row for row in targets if row[3].get("name") == _DOOMSTONE), None)
        stone_only = stone is not None and len(threats) == sum(map(len, self._splitter_cues.values()))
        self._splitter_only_guard = stone_only and not exposed

        # Theseus' spin on a known floor, with nothing else that calls for the dash.
        spin_alone = (self._frame_room[0] == _STADIUM and aligned and not terrain_unknown
                      and not (self._bull_due or self._rush_due or self._shot_zones or self._lightning_drawn
                               or self._wrath.live(self._game_now)))

        def floor_clear(begin, end):
            return grid.terrain_step_clear(planner.transform(begin, mirror), planner.transform(end, mirror),
                                           include_lava=False)

        def spin_dash():
            """The heading that ends farthest outside the second strike. The dash
            itself protects from the first, and a wall may cut it short."""
            strikes = [zone for zone in threats if isinstance(zone, _SpinStrike)]
            if (not spin_alone or not strikes or strikes[-1].left <= _DASH_SHIELD
                    or len(strikes) > 1 and strikes[0].left > _SPIN_COVER):
                return None
            others = [(zone, gap) for zone, gap in zip(threats, initial) if not isinstance(zone, _SpinStrike)]
            if any(gap < 1 for _, gap in others):
                return None  # the ordinary dash gets him out of that one too
            way = theseus_spin.carried(strikes[-1].left)
            # Where he will be, and where he is if the hero should stop him.
            seen = self._spin.seen
            bosses = [strikes[-1].origin] + ([seen[1]] if seen is not None else [])
            options = []
            for move in moves:
                end = theseus_spin.reach(position, move, way, floor_clear)
                free = dash_score(move) is not None
                if (not free and (
                        landings or landing_fuses or not no_gap(move, self.config.dash_distance * _LANDING_FRACTIONS[-1])
                        or not _beam_step_clear(position, end, zones, fuses))
                        or any(zone.clearance(end, end) < 1 for zone, _ in others)):
                    continue
                space = min(theseus_spin.room(end, boss) for boss in bosses)
                options.append((space >= 1, -self._marks_after_dash(position, move), round(space, 2), free,
                                math.cos((move - 1 - away) * SECTOR_ANGLE), move))
            return max(options)[-1] if options else None

        def bull_plan(way):
            """Asterius' pair as `way`, a dash or a walk of `bull_sweep`, answers it, if nothing else
            is on the hero: whether to follow it, and the heading (handoff 353)."""
            pair, sweep = self._bull_pair, self._bull_sweep
            own = [zone for zone in threats if zone is sweep or zone is self._bull_zone]
            others = [(zone, gap) for zone, gap in zip(threats, initial) if not any(zone is one for one in own)]
            if (self._frame_room[0] not in _BULL_ROOMS or not own or pair is None or any(gap < 1 for _, gap in others)
                    or self._shot_zones or self._lightning_drawn):
                return False, 0
            clear = floor_clear if aligned and not terrain_unknown else None
            swings = self._bull_swings_left(pair, clear)
            if swings is None:
                return False, 0
            before = tuple(sorted(min(1.0, gap) for _, gap in others))

            def walks(move):
                return move in moves and (rank := walk_score(move, pairs=others)) is not None and rank >= before

            def dashes(move):
                if dash_score(move) is None:
                    return False
                ends = [endpoint(move, self.config.dash_distance * part) for part in _LANDING_FRACTIONS]
                return all(zone.clearance(end, end) >= 1 for zone, _ in others for end in ends)

            def struck(shield):
                """The marks of Theseus' god on a way, with a dash's protection from and until when."""
                return None if self._marks is None else lambda along, until: self._marks.strikes(now, along, until, shield)

            now = self._game_now
            if way is bull_sweep.dash:
                free, move = way(position, swings, clear, allowed=dashes, struck=struck(_MARK_COVER))
                return free > 0, move
            since = self._since_dash()
            place, wait, cover = (lambda at: position), 0.0, None
            if since <= bull_sweep.COVER[1]:
                cover = tuple(at - since for at in bull_sweep.COVER)
                if self._dash_move:
                    place, wait = bull_sweep.dashed(position, self._dash_move, since, clear)
            free, move = way(place, swings, clear, wait=wait, cover=cover, allowed=walks, struck=struck(cover))
            return free > 0, move

        def through_launch_open(spin):
            """Whether a dash through the launch of `spin` can be had at all."""
            return (spin_alone and self._spin_chill.known and not self._spin.late and not self._spin.ran
                    and not replan and self._protective_dash_ready and self._previous_button != DASH
                    and not landings and not landing_fuses
                    and all(gap >= 1 for zone, gap in zip(threats, initial) if zone is not spin))

        def spin_walk(chosen):
            """During its wind-up: another walk than `chosen`, if only that one
            leads to where a dash gets him out of the second strike."""
            spin = next((zone for zone in threats if isinstance(zone, _SpinWindup)), None)
            if spin is None or not spin_alone:
                return None

            after = partial(theseus_spin.after_walk, position, spin.origin, left=spin.left, clear=floor_clear)
            chill, early = self._spin_chill, spin.left - theseus_spin.EARLY
            if early >= theseus_spin.THROUGH[0] and through_launch_open(spin):
                through = partial(theseus_spin.through_walk, position, spin.origin, left=early, clear=floor_clear,
                                  cold=chill.left(self._game_now), share=chill.dash)
                if any(through(move, best=theseus_spin.OUT) > theseus_spin.OUT for move in moves):
                    after = through  # towards a dash through the launch (handoff 347)
            best, better = after(chosen) if chosen else 0.0, None
            others = [(zone, gap) for zone, gap in zip(threats, initial) if zone is not spin]
            if any(gap < 1 for _, gap in others):
                return None  # the ordinary walk gets him out of that one
            before = tuple(sorted(min(1.0, gap) for _, gap in others))
            bull = self._in_sight(targets, "Minotaur")
            for move in moves:
                if best >= theseus_spin.ENOUGH:
                    break
                if (move == chosen or (rank := walk_score(move, pairs=others)) is None or rank < before
                        or bull is not None and theseus_spin.past(
                            position, move, spin.left + theseus_spin.ORDER + theseus_spin.DASH_LAG, unit_position(bull))):
                    continue
                gain = after(move, best=best + _SPIN_BETTER)
                if gain > best + _SPIN_BETTER:
                    best, better = gain, move
            return better

        def dash_through_launch():
            """With Demeter as his god: the dash whose protection keeps the
            launch's cold off, if it leads out of both strikes (handoff 347)."""
            spin = next((zone for zone in threats if isinstance(zone, _SpinWindup)), None)
            if spin is None or not through_launch_open(spin):
                return None  # the dash held back (`reserve_dash`) is held for this
            left = spin.left - theseus_spin.EARLY
            if not theseus_spin.THROUGH[0] <= left <= theseus_spin.THROUGH[1]:
                return None
            length = self._spin_chill.length(self._game_now)
            off_the_pair = self._dash_off_the_pair(obs, position, spin=False)
            stays = self._marks.strikes(self._game_now, lambda at: position, _MARK_LANDED) if self._marks is not None else 0

            def allowed(move):
                end = theseus_spin.reach(position, move, length, floor_clear)
                return (no_gap(move, length) and _beam_step_clear(position, end, zones, fuses) and off_the_pair(move)
                        and self._marks_after_dash(position, move) <= stays  # into no mark of his god's
                        and all(zone.clearance(end, end) >= 1 for zone in threats if zone is not spin))

            free, move = theseus_spin.through(position, spin.origin, left, floor_clear, length, allowed=allowed)
            if free < theseus_spin.OUT:
                return None
            self._launch_dash = move
            self.reflex_movement = self._ranged_walk = True
            return move, DASH, aim

        def escape_dash(*, prefer_away=False, allow_equal=False, close_to=None, require_in_range=False):
            if reserve_dash or not self._protective_dash_ready or self._previous_button == DASH:
                return None
            if close_to is None and (move := spin_dash()) is not None:
                self.reflex_movement = self._ranged_walk = True
                return move, DASH, aim
            if close_to is None and self._bull_due:
                found, move = bull_plan(bull_sweep.dash)
                if found:
                    self.reflex_movement = self._ranged_walk = True
                    return move, DASH, aim
            candidates = []
            for move in moves:
                rank = dash_score(move)
                away_alignment = math.cos((move - 1 - away) * SECTOR_ANGLE)
                if close_to is not None:
                    if rank is not None and rank[0] >= 1:
                        distance = math.dist(endpoint(move, self.config.dash_distance), close_to)
                        if not require_in_range or distance <= self.config.attack_range:
                            candidates.append(((*landing_key(move, rank), -distance, away_alignment), move))
                    continue
                if rank is not None and (rank > start or (allow_equal and rank == start)):
                    key = (away_alignment, rank) if prefer_away else (rank, away_alignment)
                    # A preferred landing (093: out of Tisiphone's slash
                    # corridor) ranks below the landing key, whether the dash
                    # clears every zone, and whether it clears every zone but
                    # the one the preference belongs to, so it never trades
                    # another hazard (lightning, traps' zones) for the corridor.
                    preferred = ()
                    if self._dash_landing_preference is not None:
                        owner, prefer = self._dash_landing_preference
                        ends = [endpoint(move, self.config.dash_distance * fraction)
                                for fraction in _LANDING_FRACTIONS]
                        others = all(zone.clearance(end, end) >= 1 for zone in threats
                                     if zone is not owner for end in ends)
                        # With no dash clear of the other zones, rank decides
                        # (Antigravity review of 4bd4d6d).
                        preferred = rank[0] >= 1, others, others and prefer(ends)
                    candidates.append(((*landing_key(move, rank), *preferred, *key), move))
            if candidates:
                self.reflex_movement = self._ranged_walk = True
                return max(candidates)[1], DASH, aim
            return None

        def wall_dash():
            """Use the dash's protection if a wall cuts short an improving exit."""
            offer = self._styx.wall_dash_offer
            if (self._frame_room[0] != styx.HADES_ROOM or offer is None
                    or len(threats) != 1 or threats[0] is not offer[0]
                    or not aligned or terrain_unknown or reserve_dash or not self._protective_dash_ready
                    or self._previous_button == DASH or self._shot_zones or landings or landing_fuses):
                return None
            reach = self.config.dash_distance * _LANDING_FRACTIONS[-1]
            options = []
            for move in moves:
                far = endpoint(move, reach)
                if (terrain_clear(move, reach) or not no_gap(move, reach)
                        or not _beam_step_clear(position, far, zones, fuses)
                        or self._walk_clears_walls(obs, position, move, reach)):
                    continue
                rank = walk_score(move, guard=walk_stride)
                if rank is not None and rank > start:
                    options.append((heading_rank(move, rank), move))
            if options:
                self.reflex_movement = self._ranged_walk = True
                # Leave 0.02 s for input and timing error. The ordinary walk
                # guard still checks the full movement pulse for hazards.
                walk_reach = min(walk_stride, _HERO_SPEED * max(0.0, offer[1] - 0.02))
                for _, move in sorted(options, reverse=True):
                    if (walk_score(move) is not None
                            and threats[0].clearance(endpoint(move, walk_reach), endpoint(move, walk_reach)) >= 1):
                        return move, IDLE, aim
                return max(options)[1], DASH, aim
            return None

        # A hit can expose an inaccurate spoke proxy even in a predicted gap.
        stone_damage = damage and not close_damage and bool(self._splitter_cues)
        bombed = any(isinstance(zone, _BombZone) and gap < 1 for zone, gap in zip(threats, initial))
        # A swing holds him for about this long: with a bomb due sooner, none.
        swing_late = bombed and min(zone.left for zone, gap in zip(threats, initial)
                                    if isinstance(zone, _BombZone) and gap < 1) < _BURST_SWING
        await_blast = False
        if preferred is None:
            if (dash := dash_through_launch()) is not None:
                return dash
            if bombed:
                found, await_blast = burst_dodge()
                if found is not None:
                    self.reflex_movement = self._ranged_walk = True
                    if found[1] != DASH:
                        # The blasts' times allow this walk; their shapes alone would refuse it.
                        self._ranged_walk_check = lambda move: move == found[0] or walk_clear(move)
                    return found
            if exposed and bomber is not None:
                dash = escape_dash(close_to=unit_position(bomber[3]),
                                   require_in_range=not (release_dash or close_damage or damage))
                if dash is not None:
                    return dash
            if release_dash and any(isinstance(zone, _ShieldSpinZone) and zone.protected and gap < 1
                                    for zone, gap in zip(threats, initial)):
                # A protected landing in sword range spends less of the
                # opening after the spin coming back to the enemy.
                near = next((row[3] for row in targets if not self._cue_view.lost_sight(row[3].get("id"))), None)
                if near is not None:
                    dash = escape_dash(close_to=unit_position(near), require_in_range=True)
                    if dash is not None:
                        return dash
            # Another attack that calls for the dash now still gets it.
            if (exposed and release_dash) or not await_blast and (
                    (exposed and damage) or stone_damage or close_damage):
                dash = escape_dash(prefer_away=bool(close_damage and not exposed), allow_equal=not exposed)
                if dash is not None:
                    return dash
                if exposed and release_dash and (dash := wall_dash()) is not None:
                    return dash
            if not exposed:
                return None

        attack = (None if swing_late or exposed and (room.get("name") in _BULL_ROOMS or self._skull_soon
                                                     or self._blade_near or self._in_styx())
                  else self._ranged_attack(targets, facing, fuses))
        # The rail's shots hold nobody: he fires on while he walks out of the charge's or the throw's way.
        fires = exposed and rail.held(obs.get("hero") or {}) and all(
            gap >= 1 or any(zone is lane for lane in self._rush_zones) for zone, gap in zip(threats, initial))
        if fires:
            kept = self.cast_aim  # only a shot is taken from here, never a cast
            press = self._rail_press(obs, visible_hud(obs), position, facing, targets, targets, hazards, fuses,
                                     None, bomb=False)
            self.cast_aim = kept
            attack = press[2] if press is not None and press[1] == ATTACK else None
        if exposed:
            clear = {move: rank for move in moves if (rank := walk_score(move)) is not None and rank > start}
            # In another hazard as well, the lanes decide: he must not wait there.
            if self._pellets and _beam_step_clear(position, position, zones, fuses) and all(gap >= 1 or any(zone is lane for lane in (*self._shot_zones, *self._pellet_lanes))
                                     for zone, gap in zip(threats, initial)):
                timed = timed_dodge()
                if timed:
                    self.reflex_movement = self._ranged_walk = True
                    # The lanes would refuse this walk where it is checked again.
                    self._ranged_walk_check = lambda move: move == timed or walk_clear(move)
                    return timed, IDLE, aim
                if timed == 0:
                    # The lanes would walk or dash him out of a safe place.
                    self.reflex_movement = self._ranged_walk = True
                    if attack is not None and self._attack_cooldown == 0:
                        return 0, ATTACK, attack
                    return 0, IDLE, aim
            if not clear and self._splitter_cues and len(start) > 1:
                # A marginally worse worst spoke can be worth crossing if the
                # next overlapping hazard opens up substantially.
                clear = {move: rank for move in moves if (rank := walk_score(move)) is not None
                         and rank[0] >= start[0] - 0.05 and rank[1] > start[1]}
            if not clear and terrain_unknown and not guarded_escape:
                clear = {move: rank for move in moves if (rank := walk_score(move)) is not None}
            if (move := spin_walk(max(clear, key=lambda move: heading_rank(move, clear[move]), default=0))) is not None:
                self.reflex_movement = self._ranged_walk = True
                # It may lead past him, which the zone of the wind-up alone would refuse.
                self._ranged_walk_check = lambda choice: choice == move or walk_clear(choice)
                return move, IDLE, aim
            if self._bull_sweep is not None:
                found, way_out = bull_plan(bull_sweep.walk)
                if found:
                    self.reflex_movement = self._ranged_walk = True
                    self._ranged_walk_check = lambda choice: choice == way_out or walk_clear(choice)
                    self._bull_answer = way_out, IDLE
                    return way_out, IDLE, aim
            if clear:
                move = max(clear, key=lambda move: heading_rank(move, clear[move]))
                if bomber is not None and len(threats) == 1:
                    # One additional walk pulse can keep the escape on the
                    # Bomber's side of the lob. The current pulse is checked
                    # above and the next one will be checked again.
                    zone = threats[0]
                    dest = unit_position(bomber[3])
                    exits = []
                    for choice in clear:
                        for steps in range(1, 7):
                            end = endpoint(choice, steps * walk_stride)
                            if zone.clearance(end, end) >= 1:
                                exits.append((steps, math.dist(end, dest), choice))
                                break
                    if exits:
                        shortest = min(exits)[0]
                        move = min((distance, steps, choice) for steps, distance, choice in exits
                                   if steps <= shortest + 1)[2]
                self.reflex_movement = self._ranged_walk = True
                if attack is not None and (fires or self._attack_cooldown == 0) and not guarded_escape:
                    return move, ATTACK, attack
                return move, IDLE, aim
            if not await_blast and (guarded_escape or self._splitter_cues
                                    or not any(walk_score(move) is not None for move in moves)):
                dash = escape_dash(close_to=unit_position(bomber[3])) if bomber is not None else None
                if dash is None:
                    dash = escape_dash()
                if dash is not None:
                    return dash
            if static is not view and any(gap < 1 and not isinstance(zone, _RakerZone)
                                          for zone, gap in zip(threats, initial)):
                crossings = [(heading_rank(move, rank), move) for move in moves
                             if (rank := walk_score(move, allow_magma=True)) is not None and rank > start]
                if crossings:
                    self._ranged_magma_check = magma_crossing_clear
                    self.reflex_movement = self._ranged_walk = True
                    return max(crossings)[1], IDLE, aim
            preferred_aim = aim
        else:
            move, button, preferred_aim = preferred
            if (button == IDLE and bomber is not None and bomber[0] <= self.config.attack_range
                    and self._attack_cooldown == 0 and preferred_aim == aim_sector(_bearing(bomber, facing))
                    and self._adjacent_attack_clear(obs, position, bomber)):
                wave = 1050 if self._piercing_wave else 0
                if _safe_to_fire(fuses, targets, preferred_aim, line_range=wave,
                                 melee_facing=preferred_aim * SECTOR_ANGLE):
                    # Aim from safety instead of spending a pulse turning back
                    # towards the Bomber after the escape.
                    self.reflex_movement = self._ranged_walk = True
                    return 0, ATTACK, preferred_aim
            if (move and (dash_score(move) == start if button == DASH else walk_clear(move))
                    or not move and not terrain_unknown):
                return None
            if guarded_escape and move:
                if self.short_bank_pulse and button == IDLE and walk_score(move, guard=self.bank_pulse_guard) == start:
                    return None
                # Skirt an imminent lane from safety, without reversing the
                # route or turning a rejected dash into an uncertified dash.
                turns = [(move - 1 + offset) % AIM_SECTORS + 1 for offset in (0, 1, -1)]
                for choice in turns:
                    if walk_clear(choice):
                        self.reflex_movement = self._ranged_walk = True
                        return choice, IDLE, preferred_aim
            # A fan can block the walk to a Spreader while leaving a dry
            # landing beside it. Use the dash only when the whole landing
            # span puts the sword in reach.
            if (move and button == IDLE and aligned and not terrain_unknown and view is not None
                    and (room.get("name") or "").startswith("B_Combat")
                    and (obs.get("hero") or {}).get("weapon") == "SwordWeapon"
                    and targets and targets[0][0] > self.config.attack_range
                    and not (self._cast_holds() or self._crossing or self._spawn_walks is not None
                             or self._sword_chain is not None or reserve_dash)
                    and self._protective_dash_ready and self._previous_button != DASH
                    and self._cue_view.pictured and not self._wave_lanes and self._wave_commitment is None
                    and all(any(zone is lane for lane in (*self._pellet_lanes, *self._shot_zones))
                            for zone in threats)):
                reach = self.config.attack_range
                distance = self.config.dash_distance
                for target in targets:
                    enemy = target[3]
                    if target[0] > distance + reach:
                        break
                    if (enemy.get("name") not in _SPREAD_CHARGE_TIMES or enemy.get("los") is not True
                            or enemy.get("invulnerable")):
                        continue
                    goal = unit_position(enemy)
                    mapped_goal = planner.transform(goal, mirror)
                    # A second Spreader in reach is welcome there, anybody else is not.
                    others = [unit_position(row[3]) for row in targets if row[3].get("name") not in _SPREAD_CHARGE_TIMES]
                    for choice in sorted(moves, key=lambda heading: math.dist(endpoint(heading, distance), goal)):
                        near, far = view.landing_span(position, choice, distance)
                        if (math.dist(near, goal) <= reach and math.dist(far, goal) <= reach
                                and all(min(math.dist(near, at), math.dist(far, at)) > reach for at in others)
                                and dash_score(choice) == start and view.dash_clear(position, choice, distance)
                                and all(grid.attack_clear(planner.transform(end, mirror), mapped_goal)
                                        for end in (near, far))):
                            self.reflex_movement = self._ranged_walk = True
                            return choice, DASH, preferred_aim
            walls = [zone for zone in threats if isinstance(zone, _SideBeamWalls)]
            if (move and button != DASH and walls and aligned and not terrain_unknown
                    and (move not in moves
                         or all(zone.clearance(position, endpoint(move, walk_guard)) >= 1
                                for zone in walls))):
                # The route's heading is refused, but not by the walls: it
                # failed to move the hero before (review of 67db0b0, live070b
                # 40224) or the map rejects it (review of 751d5cb, 40052).
                # Take the nearest heading the guard verifies rather than
                # hold. Only on an aligned map, so that the candidate is
                # checked against mapped walls and pits (Codex review of
                # 0c051d6), and only with Tisiphone's side-beam walls, so
                # that the other rooms' decisions are unchanged.
                for offset in (1, -1, 2, -2):
                    choice = (move - 1 + offset) % AIM_SECTORS + 1
                    if walk_clear(choice):
                        self.reflex_movement = self._ranged_walk = True
                        return choice, button, preferred_aim
            if terrain_unknown:
                walks = [(heading_rank(move, rank), move) for move in moves
                         if (rank := walk_score(move)) is not None]
                if walks:
                    self.reflex_movement = self._ranged_walk = True
                    return max(walks)[1], button if button != DASH else IDLE, preferred_aim
            approach = stone if stone_only else bomber
            if approach is not None and approach[0] > self.config.attack_range:
                dest = unit_position(approach[3])
                walks = [(math.dist(endpoint(choice, walk_stride), dest), choice)
                         for choice in moves if walk_clear(choice)]
                if walks:
                    remaining, choice = min(walks)
                    if remaining < approach[0]:
                        self.reflex_movement = self._ranged_walk = True
                        approach_aim = aim_sector(_bearing(approach, facing)) if stone_only else preferred_aim
                        return choice, IDLE, approach_aim
                if stone_only and attack is None and not self._dash_wait:
                    dash = escape_dash(close_to=dest, require_in_range=True)
                    if dash is not None:
                        return dash

        if can_retry:
            return retry_unknown_terrain()

        # Aim from the current position if the route would enter a live zone.
        self.reflex_movement = self._ranged_walk = not self._splitter_only_guard
        if (self._splitter_only_guard and stone[0] <= self.config.attack_range
                and stone[3].get("los") is True and not stone[3].get("invulnerable")
                and self._attack_cooldown == 0 and self._previous_button != ATTACK
                and self._adjacent_attack_clear(obs, position, stone)):
            # Turn with the cursor while holding the gap. Walking to turn
            # would cross a spoke, and killing the main stone clears its adds.
            stone_aim = aim_sector(_bearing(stone, facing))
            wave = 1050 if self._piercing_wave else 0
            if _safe_to_fire(fuses, targets, stone_aim, line_range=wave,
                             melee_facing=stone_aim * SECTOR_ANGLE):
                return 0, ATTACK, stone_aim
        if attack is not None and (fires or self._attack_cooldown == 0):
            return 0, ATTACK, attack
        if (not exposed and static is not view and move and button != DASH and not walk_clear(move)
                and view.intervals(position, endpoint(move, walk_guard), magma_only=True)
                and (magma_crossing_clear(move) or any(walk_clear(choice) for choice in moves))):
            # The ordinary lava guard still tries dry forward headings first.
            self._ranged_magma_check = magma_crossing_clear
            return None
        if (preferred is not None and button == CAST and not exposed and not self._skull_soon and not self._cast_crossed
                and all(isinstance(zone, _SlamZone) for zone in threats)):
            return 0, CAST, preferred_aim  # only the way on is closed: he may cast from beside the line
        return 0, IDLE, preferred_aim

    def _adjacent_attack_clear(self, obs, position, row: UnitRow) -> bool:
        _, grid, (aligned, mirror) = self._combat_approach.terrain_view(obs)
        return (not aligned or position is None
                or grid.attack_clear(planner.transform(position, mirror),
                                     planner.transform(unit_position(row[3]), mirror)))

    def _same_catcher(self, rows: list[UnitRow], target: UnitRow) -> UnitRow:
        """He does not waver between two Soul Catchers that are about as far away."""
        last, self._catcher = self._catcher, None
        if target[3].get("name") != _CATCHER or target[3].get("lastSeen"):
            return target
        target = next((row for row in rows if row[3].get("id") == last and row[3].get("name") == _CATCHER
                       and not row[3].get("lastSeen") and row[0] < target[0] + _CATCHER_STAY), target)
        self._catcher = target[3].get("id")
        return target

    def _adjacent_target(self, obs: dict, position, targets: list[UnitRow]) -> UnitRow | None:
        if self._adjacent_room != _room_visit(obs):
            self._adjacent_focus = None

        # Use the sword's existing attack range, rather than the much longer
        # distance from which a charged enemy can reach the hero.
        in_reach = [row for row in targets if row[0] <= self.config.attack_range]
        target = None
        for row in in_reach:
            enemy = row[3]
            fired_ago = enemy.get("firedAgo")
            active = enemy.get("windup") or (fired_ago is not None and 0 <= fired_ago <= _ADJACENT_FIRE_WINDOW)
            focused = (enemy.get("id"), enemy.get("name")) == self._adjacent_focus
            if (active or focused) and self._adjacent_attack_clear(obs, position, row):
                target = row
                if active:
                    break
        # Keep facing the attacker through the release and swing cooldown.
        self._adjacent_focus = None
        if target is not None and target[3].get("id") is not None:
            self._adjacent_focus = target[3]["id"], target[3].get("name")
        return target

    def _round_facing(self, angle) -> float:
        """Tenth of a degree, matching the bridge, so a drawn facing does not flicker."""
        return round(float(angle) % 360, 1)

    def _same_facing(self, left: float, right: float) -> bool:
        return abs((left - right + 180) % 360 - 180) <= 1

    def _bolt_stop(self, obs, origin: tuple[float, float], angle: float) -> float:
        """Along-distance where the bolt meets the first wall, measured from the trap."""
        along, _side = _facing_axes(angle)
        muzzle = (origin[0] + along[0] * _ARCHER_BARREL, origin[1] + along[1] * _ARCHER_BARREL)
        _, grid, (aligned, mirror) = self._combat_approach.terrain_view(obs)
        if not aligned:
            return _ARCHER_BARREL + _ARCHER_LIMIT
        start = planner.transform(muzzle, mirror)
        far = planner.transform(
            (muzzle[0] + along[0] * _ARCHER_LIMIT, muzzle[1] + along[1] * _ARCHER_LIMIT), mirror)
        if not grid.shot_stopped(start, far):
            return _ARCHER_BARREL + _ARCHER_LIMIT
        lo, hi = 0.0, _ARCHER_LIMIT
        for _step in range(14):
            mid = (lo + hi) / 2
            end = planner.transform(
                (muzzle[0] + along[0] * mid, muzzle[1] + along[1] * mid), mirror)
            if grid.shot_stopped(start, end):
                hi = mid
            else:
                lo = mid
        return _ARCHER_BARREL + lo

    def _remember_archers(self, obs, traps: list[dict]) -> None:
        """Track a ballista only while its tell is drawn, or after a launch we saw.

        A `firedAgo` on a trap that was not armed on the previous decision is
        not a launch the player just watched: the bolt may already have left
        an off-screen statue. A wind-up that ends without a fire is dropped.
        """
        now = self._game_now
        rows = obs.get("shots")
        drawn = [(row["x"], row["y"], math.radians(row["direction"])) for row in (rows if isinstance(rows, list) else ())
                 if isinstance(_shot_zone(row, _SHOT_LOOKAHEAD), _BallistaBolt)]
        armed = {}
        grace = max(self._frame_delta_seconds, 0.05) + 0.05
        for trap in traps:
            if trap.get("name") != "ArcherTrap" or trap.get("disabled"):
                continue
            ident = trap.get("id")
            angle = trap.get("angle")
            origin = unit_position(trap)
            if ident is None or angle is None or origin is None:
                continue
            angle = self._round_facing(angle)
            windup = (trap.get("windup") or {}).get("name") == _ARCHER_POSE
            fired = trap.get("firedAgo")
            fired = float(fired) if isinstance(fired, (int, float)) and fired >= 0 else None
            was = self._archer_armed.get(ident)
            if (was is not None and self._same_facing(was[0], angle) and not windup
                    and fired is not None and fired <= grace):
                angle = was[0]
                end = self._bolt_stop(obs, origin, angle)
                self._archer_flights[ident] = (angle, origin[0], origin[1], now - fired, end)
            if windup:
                armed[ident] = (angle, origin[0], origin[1], self._bolt_stop(obs, origin, angle))
        self._archer_armed = armed
        live = {}
        for ident, record in self._archer_flights.items():
            angle, x, y, fire_at, end = record
            flown = _ARCHER_BARREL + _ARCHER_SPEED * (now - fire_at)
            tip = x + flown * math.cos(angle), y - flown * math.sin(angle)
            # Once the bolt has a row, that is the better one, and it ends when the bolt does.
            if flown < end and not any(math.dist(tip, row[:2]) <= _BALLISTA_SAME
                                       and math.cos(row[2] - angle) > 0.96 for row in drawn):
                live[ident] = record
        self._archer_flights = live

    def _archer_side(self, record, hero: tuple[float, float], *, flight: bool) -> float | None:
        """Signed distance off a live bolt line, or None when the hero is clear of it.

        Behind a bolt that has already passed, the line is clear. In front of
        it, the line runs only as far as the first wall.
        """
        angle, x, y, fire_at, end = record if flight else (*record[:3], None, record[3])
        along_v, _side_v = _facing_axes(angle)
        along, side = _axis_offset((x, y), along_v, _side_v, hero)
        if abs(side) >= _ARCHER_MARGIN or along > end:
            return None
        if flight:
            bolt = _ARCHER_BARREL + _ARCHER_SPEED * (self._game_now - fire_at)
            if along < bolt:
                return None
        elif along < _ARCHER_BARREL - _ARCHER_MARGIN:
            return None
        return side

    def _on_bolt_line(self, point) -> bool:
        """Whether a point is on the line of an armed ballista or ahead of a seen bolt."""
        return any(self._archer_side(record, point, flight=flight) is not None
                   for records, flight in ((self._archer_armed, False), (self._archer_flights, True))
                   for record in records.values())

    @staticmethod
    def _near_spear_gap(obs, position) -> bool:
        """A drawn spear by the narrow approach in the split Elysium room."""
        return (_room_visit(obs)[0] == "C_Combat06"
                and any(isinstance(trap, dict) and trap.get("name") in _PHALANX_NAMES
                        and trap.get("id") in _SPEAR_GAP and not trap.get("disabled")
                        and trap.get("angle") is not None
                        and (origin := unit_position(trap)) is not None
                        and math.dist(position, origin) < _SPEAR_GAP_NEAR
                        for trap in obs.get("traps") or ()))

    def _phalanx_hot(self, trap: dict) -> bool:
        if trap.get("disabled") or (trap.get("name") or "") not in _PHALANX_NAMES:
            return False
        if (trap.get("windup") or {}).get("name") == _PHALANX_POSE:
            return True
        fired = trap.get("firedAgo")
        return isinstance(fired, (int, float)) and 0 <= fired <= _PHALANX_FIRE or self._phalanx_due(trap)

    def _phalanx_due(self, trap: dict) -> bool:
        """The pose has just ended and the spear is not out yet (one decision in the logs).

        Off screen a statue loses its facing with its pose: that is no strike."""
        posed = self._phalanx_posed.get(trap.get("id"))
        return (trap.get("firedAgo") is None and trap.get("angle") is not None and (trap.get("windup") or {}).get("name") != _PHALANX_POSE
                and posed is not None and 0 <= self._game_now - posed <= _PHALANX_STRIKE)

    def _phalanx_strikes(self, trap: dict) -> bool:
        """Whether a strike is on: the pose, the moment after it, or the spear just out."""
        fired = trap.get("firedAgo")
        return ((trap.get("windup") or {}).get("name") == _PHALANX_POSE or self._phalanx_due(trap)
                or isinstance(fired, (int, float)) and 0 <= fired <= _PHALANX_STRIKE)

    def _phalanx_contains(self, trap: dict, point: tuple[float, float]) -> bool:
        """Whether a point is on the trigger, or where a drawn strike reaches."""
        origin = unit_position(trap)
        if origin is None:
            return False
        dx, dy = point[0] - origin[0], point[1] - origin[1]
        strike = self._phalanx_strikes(trap)
        end = _PHALANX_REACH if strike else _PHALANX_END
        angle = trap.get("angle")
        if angle is None:
            # No facing: the spear may point anywhere.
            return math.hypot(dx, dy) <= end
        along_v, side_v = _facing_axes(self._round_facing(angle))
        along, side = _axis_offset(origin, along_v, side_v, point)
        trigger = math.hypot(along - _PHALANX_OFFSET, side / _PHALANX_SCALE_Y) <= _PHALANX_TRIGGER
        if strike:
            return trigger or 0.0 <= along <= end and abs(side) <= _PHALANX_REACH_SIDE
        return trigger or _PHALANX_BARREL <= along <= end and abs(side) <= _PHALANX_HALF

    def _away_from(self, dx: float, dy: float, facing: float, hazards, *, dash: bool):
        """Move out from a hazard at hero-relative (dx, dy). Dash when asked and the landing is clear."""
        toward = aim_sector(math.atan2(-dy, dx)) if dx or dy else aim_sector(facing)
        away = (toward + _HALF_TURN) % AIM_SECTORS
        order = [(away + turn) % AIM_SECTORS for turn in (0, 1, -1, 2, -2, 3, -3, 4)]
        button = DASH if dash and self._protective_dash_ready and self._previous_button != DASH else IDLE
        if button == DASH:
            move, clear = self._pick_dash(order, _landing_rows(hazards))
            if not clear:
                button = IDLE
                move = self._walk_choice([sector + 1 for sector in order])
        else:
            move = self._walk_choice([sector + 1 for sector in order])
        self.reflex_movement = self._emergency_move = True
        return move, button, toward

    def _note_escape(self, branch: str, ident, hold) -> None:
        self.escape_reason = (branch, ident, round(float(hold or 0.0), 2))
        self.reflex_movement = self._emergency_move = True

    def _elysium_close_escape(self, obs, position, facing, hazards, fuses, targets, chariots, ranged, check_reflex):
        """Hoplite spear. The ballista waits until after the ram."""
        if position is None:
            return None
        traps = [unit for unit in obs.get("traps") or [] if isinstance(unit, dict)]
        self._remember_archers(obs, traps)

        hot = [trap for trap in traps if self._phalanx_hot(trap)]
        if self._near_spear_gap(obs, position):
            # Once the visible strike ends, this crossing fits within the
            # reset interval. Keep reacting to a pose or spear still out.
            hot = [trap for trap in hot
                   if trap.get("id") not in _SPEAR_GAP or trap.get("angle") is None or self._phalanx_strikes(trap)]
        inside = [trap for trap in hot if self._phalanx_contains(trap, position)]
        if inside:
            trap = min(inside, key=lambda item: math.dist(position, unit_position(item)))
            origin = unit_position(trap)
            dx, dy = origin[0] - position[0], origin[1] - position[1]
            action = self._spear_exit(obs, position, facing, hazards, fuses, chariots, ranged, hot, inside, (dx, dy))
            if action is None:
                return None  # walled in: another dodge may still have a way
            windup = trap.get("windup") or {}
            hold = windup.get("ago") if windup.get("name") == _PHALANX_POSE else trap.get("firedAgo")
            checked = check_reflex(action, emergency=True, source=origin) or action
            self._note_escape("spear", trap.get("id"), hold)
            return checked
        return None

    def _spear_exit(self, obs, position, facing, hazards, fuses, chariots, ranged, hot, inside, offset):
        """The heading that is soonest clear of every live spear, or None.

        A dash only if no walk is clear before the first strike that reaches him."""
        def due(trap):
            windup = trap.get("windup") or {}
            if windup.get("name") == _PHALANX_POSE:
                return _PHALANX_CHARGE - (windup.get("ago") or 0.0)
            return _PHALANX_SPENT if (trap.get("firedAgo") or 0.0) > _PHALANX_FLIGHT else 0.0

        left = max(0.0, min(due(trap) for trap in inside) - self._weave_lock_left)
        toward = aim_sector(math.atan2(-offset[1], offset[0])) if any(offset) else aim_sector(facing)
        order = [(toward + _HALF_TURN + turn) % AIM_SECTORS + 1 for turn in (0, 1, -1, 2, -2, 3, -3, 4)]

        def free(point):
            return not any(self._phalanx_contains(trap, point) for trap in hot)

        stride = _HERO_SPEED * self._decision_seconds

        def walk(rams, shots, strict):
            """The shortest clear walk out, as (distance, turn, move)."""
            walks = []
            for turn, move in enumerate(order):
                for distance in range(30, 331, 30):
                    end = LavaView.end(position, move, distance)
                    # One decision's step may carry him on, into the next spear.
                    past = max(distance, stride)
                    if free(end) and free(LavaView.end(position, move, past)):
                        if (not (strict and self._on_bolt_line(end))
                                and self._dash_clears_pits(obs, position, move, reach=past)
                                and self._heading_clear(obs, position, move, past, fuses, rams, shots)):
                            walks.append((distance, turn, move))
                        break
            return min(walks, default=None)

        def dash(rams, shots, strict):
            if not self._protective_dash_ready or self._previous_button == DASH:
                return None
            for move in order:
                landings = [LavaView.end(position, move, self.config.dash_distance * fraction)
                            for fraction in _LANDING_FRACTIONS]
                if (all(free(point) and not (strict and self._on_bolt_line(point)) for point in landings)
                        and self._dash_clear(move - 1, _landing_rows(hazards))
                        and self._dash_clears_pits(obs, position, move)
                        and self._heading_clear(obs, position, move, math.dist(position, landings[-1]),
                                                fuses, rams, shots)):
                    return move
            return None

        clear = walk(chariots, ranged, True)
        if clear is not None and clear[0] <= _HERO_SPEED * left:
            return clear[-1], IDLE, toward
        # Rather through another attack than to stay under the spear.
        move = dash(chariots, ranged, True) or dash((), (), False)
        if move:
            return move, DASH, toward
        loose = walk((), (), False)
        if clear is None or loose is not None and loose[0] <= _HERO_SPEED * left:
            clear = loose
        if clear is not None:
            return clear[-1], IDLE, toward
        # No whole way out: a part of it, but never into a wall or a pit.
        for move in order[:5]:
            if (self._dash_clears_pits(obs, position, move, reach=stride)
                    and self._heading_clear(obs, position, move, stride, fuses, (), ())):
                return move, IDLE, toward
        return None

    def _keep_off_spears(self, obs, position, movement, button, check_walk):
        """No ordinary step from safe ground back under a drawn strike (handoff 217).

        He used to step out, turn round to the fight and be hit. An emergency
        goes first. A dodge from a shot or a melee wind-up is only turned, never held."""
        if not movement or self._emergency_move:
            return movement, button
        strikes = [trap for trap in obs.get("traps") or () if isinstance(trap, dict)
                   and self._phalanx_hot(trap) and self._phalanx_strikes(trap)]
        if not strikes or any(self._phalanx_contains(trap, position) for trap in strikes):
            return movement, button
        dash = button == DASH
        stride = max(_RANGED_WALK_STRIDE, _HERO_SPEED * self._decision_seconds) + 25.0
        reaches = ([self.config.dash_distance * part for part in _LANDING_FRACTIONS] if dash
                   else [stride * part / 8 for part in range(1, 9)])  # a corner crossed counts

        def enters(move):
            return any(self._phalanx_contains(trap, LavaView.end(position, move, reach))
                       for trap in strikes for reach in reaches)

        if not enters(movement):
            return movement, button
        dodging = self.reflex_movement and (self._ranged_walk or any(
            math.dist(position, unit_position(enemy)) <= _MELEE_CUE_REACH.get((enemy.get("windup") or {}).get("name"), -1)
            for enemy in obs.get("enemies") or () if isinstance(enemy, dict) and unit_position(enemy) is not None))
        hazards = nearest_units(obs.get("hero") or {}, [*(obs.get("traps") or ()), *(obs.get("breakables") or ())])
        fuses = _fuse_rows(hazards)
        for turn in (1, -1, 2, -2):
            move = (movement - 1 + turn) % AIM_SECTORS + 1
            if (not enters(move) and (dash or check_walk is None or check_walk(move))
                    and not self._enters_shot(position, move, button)
                    and not any(self._on_bolt_line(LavaView.end(position, move, reach)) for reach in reaches)
                    and (not dash or self._dash_clear(move - 1, _landing_rows(hazards)))
                    and self._touchdown_step_safe(position, move, button)
                    and self._dash_clears_pits(obs, position, move, reach=max(reaches))
                    and self._heading_clear(obs, position, move, max(reaches), fuses, (), ())):
                break
        else:
            if dodging:
                return movement, button
            move, button = 0, IDLE if dash else button
        self.approach_pulse = False
        return move, button

    def _fell(self, place, leap=_EDGE_LEAP) -> bool:
        """Whether an enemy no longer drawn must have fallen: he last saw it
        too far inside the picture for it to have walked or leapt out since.

        This is all he can tell, so whether it still has a row must not be
        asked (hard rule 5)."""
        box = self._cue_view.box
        return box is not None and cue_in_view(
            (box[0] + leap, box[1] - leap, box[2] + leap, box[3] - leap), place)

    def _spear_timed(self, enemy) -> bool:
        """Whether the hit of the thrust now drawn has a time of its own.
        The general wind-up reflex takes the others: no facing, or first seen half-way."""
        spear = self._spears.get(enemy.get("id"))
        return (spear is not None and spear.nth > 0 and spear.seen == self._game_now
                and not (enemy.get("windup") or {}).get("late"))

    def _observe_longspears(self, obs) -> None:
        """Remember each drawn leap and thrust until it has hit. One out of
        view keeps what was last seen of it."""
        now, before, self._spear_view = self._game_now, self._spear_view, {}
        for enemy in obs.get("enemies") or ():
            origin = unit_position(enemy) if isinstance(enemy, dict) else None
            if origin is None or not (enemy.get("name") or "").startswith("ShadeSpearUnit"):
                continue
            ident = enemy.get("id")
            if ident is None or self._cue_view.lost_sight(ident):
                continue
            since = self._spear_view[ident] = before.get(ident, now)
            watched = ident in before  # else its last pose may have been broken off out of view
            pose, spear, elite = enemy.get("windup") or {}, self._spears.get(ident), "Elite" in enemy["name"]
            if spear is not None:
                spear.place = origin
            if pose.get("name") not in (_SPEAR_LEAP, _SPEAR_THRUST) or enemy.get("angle") is None:
                if spear is not None:
                    self._spear_let_go(ident, spear)
                    if not watched:  # still a threat, but it starts no chain
                        self._spear_next.pop(ident, None)
                        spear.last = True
                continue
            if pose.get("late"):
                continue  # it began out of view: when it hits he can't tell
            start = now - (pose.get("ago") or 0.0)
            if spear is None or start - spear.pose > 0.12 or (pose["name"] == _SPEAR_LEAP) != (spear.nth == 0):
                nth = 0
                if spear is not None:
                    self._spear_let_go(ident, spear, start)
                    spear = self._spears.get(ident)
                    if not watched:
                        self._spear_next.pop(ident, None)
                if pose["name"] == _SPEAR_THRUST:
                    chained = watched and spear is not None and not spear.last and start - spear.hits < _SPEAR_NEXT + 0.3
                    nth, until = self._spear_next.get(ident, (1, 0.0))
                    nth = spear.nth + 1 if chained else nth if now <= until else 1
                else:
                    self._spear_next.pop(ident, None)
                hits = start + (_SPEAR_HITS[nth - 1] if nth else _LEAP_HITS)
                spear = self._spears[ident] = _Spear(nth, start, hits, now, origin, enemy["angle"],
                                                     nth in (0, 3) or not elite, origin,
                                                     elite and nth == 1 and start - since < _SPEAR_VIEWED, start)
            elif spear.nth and abs(math.remainder(enemy["angle"] - spear.angle, 360)) > _SPEAR_TURN:
                # Turned at some moment since he last saw it: its time runs anew.
                spear.start = spear.seen
                spear.hits = max(now + 0.1, (spear.seen + now) / 2 + _SPEAR_HITS[spear.nth - 1])
            spear.seen, age = now, now - spear.start
            if age > (_SPEAR_POSED[spear.nth - 1] if spear.nth else _LEAP_POSED) + 0.02:  # held
                if not spear.nth:  # until the pose ends he has the whole flight, and it often turns first
                    spear.hits = now + _LEAP_HITS
                elif spear.start > spear.pose:  # it has turned already: any moment now
                    spear.hits = now + 0.1
                elif spear.nth == 1 and age <= _SPEAR_HELD:
                    spear.hits = max(now + 0.1, spear.start + _SPEAR_HELD)
                else:  # it will turn first
                    spear.hits = now + _SPEAR_HITS[spear.nth - 1] + 0.05
            spear.origin, spear.angle = origin, enemy["angle"]
        for ident, spear in list(self._spears.items()):
            if not spear.nth and ident not in self._spear_view and spear.hits >= spear.seen + _LEAP_HITS - 0.001:
                # Last seen in its pose: he can't see it end, so once held it may have taken off right then.
                spear.hits = max(spear.start + _LEAP_HITS, spear.seen + _LEAP_FLIGHT + 0.05)
            left = spear.hits + (0.05 if spear.last else _SPEAR_NEXT + 0.3)
            if now > left or ident in before and ident not in self._spear_view and self._fell(spear.place):
                del self._spears[ident]
        # What one does out of view he can't tell.
        self._spear_next = {ident: after for ident, after in self._spear_next.items()
                            if ident in self._spear_view and now <= after[1]}

    def _spear_let_go(self, ident, spear, start=None) -> None:
        """Its pose is no longer drawn, or a new one began at `start`: it
        attacks now, or it was broken off."""
        posed = _SPEAR_POSED[spear.nth - 1] if spear.nth else _LEAP_POSED
        end = self._game_now if start is None else min(self._game_now, start)
        if spear.hits <= end or spear.seen >= spear.start + posed - 0.02:
            if spear.last:
                self._spear_next.pop(ident, None)
            elif spear.nth:
                self._spear_next[ident] = spear.nth + 1, spear.hits + _SPEAR_CHAIN
            if spear.nth:  # a held thrust follows the end of its pose at once
                spear.hits = min(spear.hits, max(end, spear.seen) + 0.05)
            else:
                # It took off between his last look at the pose and the next.
                spear.hits = min(spear.hits, (min(spear.seen, end) + end) / 2 + _LEAP_FLIGHT)
        elif end < spear.start + posed - 0.02:
            if (spear.unsure and spear.seen - spear.start <= _SPEAR_POSED[1] + 0.02
                    and end - spear.start >= _SPEAR_POSED[1] - 0.02):
                spear.nth, spear.hits, spear.unsure = 2, spear.start + _SPEAR_HITS[1], False
            else:
                del self._spears[ident]  # broken off

    @staticmethod
    def _spear_offset(spear, position):
        """How far along and beside the attack's facing he is."""
        angle = math.radians(spear.angle)
        dx, dy = position[0] - spear.origin[0], position[1] - spear.origin[1]
        return dx * math.cos(angle) - dy * math.sin(angle), abs(dx * math.sin(angle) + dy * math.cos(angle))

    def _under_spear(self, spear, position) -> bool:
        """Whether the thrust or the leap's blast would reach him there."""
        along, beside = self._spear_offset(spear, position)
        if spear.nth:
            return -60 < along <= _SPEAR_REACH and beside <= _SPEAR_LANE
        if beside <= 90 and -60 < along <= _LEAP_TO + 60:
            return True  # it ends against him
        angle = math.radians(spear.angle)
        for part in range(5):
            flown = _LEAP_FROM + (_LEAP_TO - _LEAP_FROM) * part / 4
            dx = position[0] - spear.origin[0] - flown * math.cos(angle)
            dy = position[1] - spear.origin[1] + flown * math.sin(angle)
            if math.hypot(dx / _LEAP_BLAST[0], dy / _LEAP_BLAST[1]) <= 1:
                return True
        return False

    def _spear_lines(self, obs, position, root) -> list:
        """Unit vectors along the attacks of Longspear Shades that he should be crossing."""
        now, lines, self._leap_out = self._game_now, [], None
        first = math.inf
        for spear in self._spears.values():
            distance = math.dist(position, spear.origin)
            if not 1 < distance <= (_SPEAR_REACH if spear.nth else _LEAP_TO + _LEAP_BLAST[0]):
                continue
            if spear.nth == 2 and now + 0.05 >= spear.hits:
                crossing = True  # the third comes too fast to start only when it is drawn
            elif spear.nth >= 2 or spear.nth and not self._protective_dash_ready:
                along, beside = self._spear_offset(spear, position)
                crossing = (now + 0.05 < spear.hits < now + 0.5 + root and along > -100
                            and beside <= _SPEAR_LANE + 40)  # a step beside the lane must not lead back into it
            elif not spear.nth:
                # Without a dash he walks out of its blast from the pose on: it is wide.
                crossing = now + 0.05 < spear.hits and self._under_spear(spear, position) and (
                    not self._protective_dash_ready
                    or spear.hits < now + 0.5 + root and not self._spear_dash(obs, position, 0, spear))
            else:
                crossing = (now + 0.05 < spear.hits < now + 0.5 + root and self._under_spear(spear, position)
                            and (not self._protective_dash_ready or not self._spear_dash(obs, position, 0, spear)))
            if crossing and (not spear.nth or now + 0.05 < spear.hits):
                line = math.cos(math.radians(spear.angle)), -math.sin(math.radians(spear.angle))
                lines.append(line)
                side = line[0] * (position[1] - spear.origin[1]) - line[1] * (position[0] - spear.origin[0])
                if abs(side) > 1 and spear.hits < first:  # the near way out, of two the one that hits first
                    first = spear.hits
                    self._leap_out = -line[1] * math.copysign(1, side), line[0] * math.copysign(1, side)
            elif crossing:  # the third will turn to him first
                lines.append(((spear.origin[0] - position[0]) / distance, (spear.origin[1] - position[1]) / distance))
        return lines

    def _dash_through_spears(self, obs, position, movement, button):
        """Dash at the moment a Longspear's thrust or leap hits (handoff 221)."""
        now = self._game_now
        if button == DASH or self._emergency_move or self._leaving_lava or self._brimstone_escape or self._chariot_move:
            return movement, button
        due = [spear for spear in self._spears.values() if now < spear.hits <= now + _SPEAR_HOLD
               and self._under_spear(spear, position)]
        across = self._arrow_lines and self._bow_steps[1] is not None  # an arrow's line: that walk goes on
        if not due and movement and not across and (not self.reflex_movement or self._plain_approach(movement)):
            # Out of the way he does not walk back into a thrust or a blast about to come.
            step = self._decision_seconds + 0.05
            if any(now < spear.hits <= now + _SPEAR_BACK_IN and any(self._under_spear(spear, LavaView.end(
                    position, movement, _HERO_SPEED * min(step, spear.hits + 0.05 - now) * part)) for part in (0.5, 1.0))
                   for spear in self._spears.values()):
                self.approach_pulse = self._following_approach = False
                self._combat_approach.interrupt()
                return 0, button
        if not due:
            return movement, button
        if button in (ATTACK, SPECIAL, CAST) and self._protective_dash_ready:
            button = IDLE
        # One too near for the dash to start in time must not hide the next.
        due = [spear for spear in due if _SPEAR_DASH[0] <= spear.hits - now <= _SPEAR_DASH[1]]
        if not due or not self._protective_dash_ready or self._previous_button == DASH:
            return movement, button
        spear = min(due, key=lambda spear: spear.hits)
        if spear.nth > 1 and movement:
            stride = _HERO_SPEED * (spear.hits - now - 0.05)
            if not self._under_spear(spear, LavaView.end(position, movement, stride)):
                return movement, button  # he walks out in time
        move = self._spear_dash(obs, position, movement, spear)
        if not move:
            return movement, button
        self.approach_pulse = self._following_approach = False
        self._skirt_trail.clear()
        self._combat_approach.interrupt()
        return move, DASH

    def _spear_dash(self, obs, position, movement, spear) -> int:
        """The heading of a dash through this attack, or 0 if none lands safely."""
        angle = math.radians(spear.angle)
        crossing = self._bow_move if self._bow_steps[1] is not None else 0  # of an arrow's line
        wish = self._bow_move or movement or self._previous_move
        orbs = self._observe_splitters(obs, position)

        def turn(move, to):
            return min((move - to) % AIM_SECTORS, (to - move) % AIM_SECTORS) if to else 0

        def rank(move):
            (ux, uy), end = combat_direction(move - 1), LavaView.end(position, move, self.config.dash_distance)
            return (self._crosses_arrow(move),
                    self._elysium_splitter.step_cost(end, end, self._game_now + _SPEAR_DASHED, 0.1, orbs) > 0,
                    turn(move, crossing) > 1,  # not back into the arrow
                    not spear.nth and self._under_spear(spear, end),
                    -round(abs(ux * math.sin(angle) + uy * math.cos(angle)), 1), turn(move, wish))

        return self._safe_dash(obs, position, rank)

    def _crosses_arrow(self, move) -> bool:
        """Whether a dash this way runs along an arrow's line, not across it."""
        ux, uy = combat_direction(move - 1)
        return any(abs(ux * line[1] - uy * line[0]) < _BOW_ACROSS / 2 for line in self._arrow_lines if line)

    def _dash_meets_bomb(self, obs, position, move) -> bool:
        """Whether only the dash's protection carries him through a Pest's bomb (handoff 325)."""
        now, bombs = self._game_now, self._pest_bombs
        if position is None or not self._in_styx() or not bombs.live(now, _room_visit(obs)):
            return False
        end = LavaView.end(position, move, self.config.dash_distance)

        def way(at):
            part = min(1.0, max(0.0, at - 0.05) / 0.21)
            return tuple(a + (b - a) * part for a, b in zip(position, end))
        return bombs.strikes(now, way, 0.29) > 0

    def _safe_dash(self, obs, position, rank, *, allowed=None) -> int:
        """The first heading by `rank` whose dash and landing are safe, or 0."""
        hazards = nearest_units(obs.get("hero") or {}, [*(obs.get("traps") or ()), *(obs.get("breakables") or ())])
        fuses = _fuse_rows(hazards)
        landing, reach = _landing_rows(hazards), self.config.dash_distance * _LANDING_FRACTIONS[-1]
        now, bombs = self._game_now, self._pest_bombs
        if self._in_styx() and bombs.live(now, _room_visit(obs)):
            first = rank

            def rank(move):
                """Rather not to where a bomb comes down before he can walk on (handoff 325)."""
                end = LavaView.end(position, move, self.config.dash_distance)
                return bombs.strikes(now, lambda at: end, _BOMB_LANDED, (0.0, 0.29)), first(move)
        return next((move for move in sorted(range(1, AIM_SECTORS + 1), key=rank)
                     if (move not in self._failed_moves and (allowed is None or allowed(move))
                         and self._dash_clear(move - 1, landing) and not self._enters_shot(position, move, DASH)
                         and not any(self._on_bolt_line(LavaView.end(position, move, self.config.dash_distance * part))
                                     for part in _LANDING_FRACTIONS)
                         and self._touchdown_step_safe(position, move, DASH)
                         and self._dash_clears_pits(obs, position, move, reach=reach)
                         and self._heading_clear(obs, position, move, reach, fuses, (), ()))), 0)

    def _bow_lines(self, obs, position, root) -> list:
        """Unit vectors from him to the bow Shades (None: from where, he can't
        tell) whose arrow is let go or on its way during this step, or while
        the button now chosen roots him.

        Only what he sees counts. While any Shade aims, the game draws a marker
        on him: if it ends without a bow in view let down, an unseen one lets
        go, as far as he knows from where he last saw it. Whether a Shade out
        of view still has a row tells him nothing, so it is not used."""
        now, step, lines, let_down = self._game_now, self._decision_seconds, [], False
        self._rapid_fire = False
        rows = {enemy["id"]: enemy for enemy in obs.get("enemies") or ()
                if isinstance(enemy, dict) and enemy.get("name") in _BOW_SHADES and enemy.get("id") is not None
                and unit_position(enemy) is not None}
        view = {ident for ident in rows if not self._cue_view.lost_sight(ident)}
        for ident in self._bow_view - view:
            bow = self._bows.get(ident)
            if self._fell(self._bow_seen[ident][1]):
                # It fell before his eyes: only an arrow in flight is left.
                let_down |= bow is not None and bow.drawn
                self._bow_seen.pop(ident, None)
                if bow is not None and bow.shot is not None:
                    bow.left = 1
                else:
                    self._bows.pop(ident, None)
            elif bow is not None and bow.drawn:
                del self._bows[ident]  # out of view while it aims: the marker tells the rest
        self._bow_view = view
        shots = {}
        for ident in view:
            enemy, origin = rows[ident], unit_position(rows[ident])
            self._bow_seen[ident] = enemy["name"], origin
            first, arrows = _BOW_SHADES[enemy["name"]]
            drawn = (enemy.get("windup") or {}).get("name") == _BOW_POSE
            fired = enemy.get("firedAgo")
            shot = shots[ident] = now - fired if fired is not None and fired >= 0 else None
            bow = self._bows.get(ident)
            if drawn:
                bow = self._bows[ident] = _Bow(now + first, now + first, arrows, True, origin, enemy.get("los"))
            elif (bow is None and shot is not None and fired <= 0.3
                    and shot > self._bow_shots.get(ident, -math.inf) + 0.1):
                # It drew out of view and shoots in view: there may be more to come.
                bow = self._bows[ident] = _Bow(shot, shot, arrows, False, origin, enemy.get("los"))
            if bow is not None:
                early = bow.early - 0.1
                if bow.drawn and not drawn:
                    bow.late = now + first  # let down at some moment since the last look
                    early -= first  # a third of the shots come at once, without the hold
                    let_down = True
                bow.drawn, bow.origin, bow.los = drawn, origin, enemy.get("los")
                if shot is not None and not drawn and early <= shot <= bow.late + 0.2:
                    bow.early = bow.late = bow.shot = shot  # seen: the clock follows it
            if shot is not None:
                angle = enemy.get("angle")
                if (bow is not None and not drawn and isinstance(angle, (int, float))
                        and math.isfinite(angle) and fired <= step + 0.05
                        and shot > self._bow_shots.get(ident, -math.inf) + 0.1):
                    bow.lane = shot, origin, _facing_axes(angle)
                self._bow_shots[ident] = shot
        if (obs.get("hero") or {}).get("targeted") is True:
            self._targeted_at = now
        elif self._targeted_at is not None:
            if not let_down and self._frame_room[0] != _STADIUM:  # Theseus' spear has the same marker
                away = [seen for ident, seen in self._bow_seen.items() if ident not in view]
                kinds = [_BOW_SHADES[name] for name, _ in away] or list(_BOW_SHADES.values())
                self._bows[_BOW_UNSEEN] = _Bow(
                    self._targeted_at + min(first for first, _ in kinds), now + max(first for first, _ in kinds),
                    max(arrows for _, arrows in kinds), False, away[0][1] if len(away) == 1 else None, None)
            self._targeted_at = None
        for ident, bow in list(self._bows.items()):
            distance = _BOW_FAR if bow.origin is None else math.dist(bow.origin, position)
            flight = _BOW_DELAY + min(distance, _BOW_RANGE) / _BOW_SPEED
            waits = False
            while bow.left:
                shot = shots.get(ident)
                if shot is not None and bow.shot is None and not bow.drawn and shot >= bow.early - 0.1:
                    # It may be a later arrow than the one awaited, after a long step.
                    bow.left -= min(max(0, round((shot - bow.late) / _BOW_NEXT)), bow.left - 1)
                    bow.early = bow.late = bow.shot = shot
                if ident in view and bow.shot is None and not bow.drawn:
                    if now > bow.late + 0.2:
                        bow.left = 0  # he would have seen it: the volley was broken off
                    waits = now + 0.05 >= bow.late + flight
                    break
                if now + 0.05 < bow.late + flight:
                    break
                # Past him before he could move again: the next one.
                bow.early, bow.late, bow.left, bow.shot = bow.early + _BOW_NEXT, bow.late + _BOW_NEXT, bow.left - 1, None
                bow.live &= distance > _BOW_CLOSE
            if not bow.left:
                del self._bows[ident]
                continue
            # Out of view it may stand anywhere. In view its reach counts, but
            # one step over the edge does not end a crossing.
            elite = self._bow_seen.get(ident, (None, None))[0] == "ShadeBowUnitElite"
            armoured = elite and ident in view and (rows[ident].get("armorFrac") or 0) > 0
            near = (1 < distance and (ident not in view
                    or distance <= _BOW_RANGE + 200 and bow.live
                    or distance <= _BOW_RANGE and (armoured or distance > _BOW_CLOSE)))
            # A key moves him about 0.05 s after the decision.
            if (waits or now + 0.05 + max(step, root) > bow.early - 0.05 + 1e-6 and now + 0.05 < bow.late + flight) and (
                    near and bow.los is not False):
                self._rapid_fire |= elite
                bow.live = True
                lines.append(None if bow.origin is None else (
                    (bow.origin[0] - position[0]) / distance, (bow.origin[1] - position[1]) / distance))
        return lines

    def _theseus_lines(self, obs, position, root) -> list:
        """The line of Theseus' spear while it can be let go or flies: a unit
        vector from the hero to where he last saw Theseus, or None if he can't tell."""
        if self._frame_room[0] != _STADIUM:
            return []
        self._watch_the_aim(obs, position)
        now, place = self._game_now, self._theseus_place
        distance = _SPEAR_RANGE if place is None else math.dist(place, position)
        if self._spear_aimed is not None:
            if now + 0.05 + max(self._decision_seconds, root) <= self._spear_aimed + _SPEAR_AIM:
                return []
        elif now >= self._spear_flies:
            return []
        return [None if place is None or distance < 1 else (
            (place[0] - position[0]) / distance, (place[1] - position[1]) / distance)]

    def _watch_the_aim(self, obs, position) -> None:
        """Since when Theseus aims at him and, once he has let go, the line of
        the throw. Looked at once in a decision, by whoever asks first."""
        if self._aim_watched == self._decision_index:
            return
        self._aim_watched = self._decision_index
        now, aims = self._game_now, (obs.get("hero") or {}).get("targeted") is True
        for enemy in obs.get("enemies") or ():
            if (isinstance(enemy, dict) and enemy.get("name") == "Theseus" and unit_position(enemy) is not None
                    and not self._cue_view.lost_sight(enemy.get("id"))):
                self._theseus_place = unit_position(enemy)
                pose = enemy.get("windup") or {}
                if pose.get("name") == _SPEAR_CHARGE:
                    aims = True
                    self._spear_aimed = min(now - (pose.get("ago") or 0.0),
                                            now if self._spear_aimed is None else self._spear_aimed)
        if aims:
            self._spear_aimed = now if self._spear_aimed is None else self._spear_aimed
        elif self._spear_aimed is not None:
            place, lasted, self._spear_aimed = self._theseus_place, now - self._spear_aimed, None
            distance = _SPEAR_RANGE if place is None else math.dist(place, position)
            self._spear_flies = now + min(distance, _SPEAR_RANGE) / _SPEAR_SPEED
            # He let go somewhere between the last look and this one.
            before = self._previous_position or position
            here = (before[0] + position[0]) / 2, (before[1] + position[1]) / 2
            if place is not None and lasted >= _SPEAR_BROKEN and math.dist(place, here) >= 1:
                # It comes back to Theseus along the line of the throw. He may
                # have come nearer since he was last seen, so the lane reaches past the
                # hero, and too far for him to back out of its end.
                length = max(_SPEAR_RANGE, math.dist(place, here) + _SPEAR_BEHIND)
                self._spear_back = now + _SPEAR_BACK, _stadium_lane(
                    place, math.atan2(place[1] - here[1], here[0] - place[0]), length, _SPEAR_WIDTH)

    def _plain_approach(self, movement) -> bool:
        """Whether the chosen step is just the planner's walk to an enemy.

        The planner sets `reflex_movement` so that no wrapper turns its route,
        but the walk dodges nothing: a dodge may take its place (handoff 235)."""
        if movement and movement == self._far_move:
            return True
        return bool(movement and self._following_approach and self.approach_pulse and self._stall_origin is None
                    and not self._ranged_walk and not self._hold_spawn_position
                    and not self._island_repositioning and not self.short_bank_pulse)

    def _dash_across_bow(self, obs, position, movement, button, check_walk):
        """A dash for a seen elite arrow after the other defences have chosen."""
        if (self._frame_room[0] != "C_MiniBoss02" or button in (DASH, CALL)
                or not self._protective_dash_ready or self._previous_button == DASH):
            return 0
        now = self._game_now
        landed = now + _SPEAR_DASHED
        duration = max(0.1, self._held_decision_seconds)
        if (any(now <= spear.hits <= landed + duration for spear in self._spears.values())
                or any(not self._cue_view.lost_sight(enemy.get("id"))
                       and (enemy.get("name") in _CHARIOTS or self._visible_flame_wheel(enemy))
                       for enemy in obs.get("enemies") or ())):
            return 0
        ranged_score = None
        if self._bow_walk_score is not None:
            ranged_score = self._bow_walk_score(movement if button == IDLE else 0)
            if ranged_score is None:
                return 0
        elif check_walk is not None:
            return 0  # a ranged guard is active and its dash clearance is unknown
        lanes = {ident: bow.lane for ident, bow in self._bows.items() if bow.lane is not None and bow.los is not False}
        due = []
        for ident, (shot, origin, axes) in lanes.items():
            if self._bow_seen.get(ident, (None, None))[0] != "ShadeBowUnitElite":
                continue
            distance, offset = _axis_offset(origin, *axes, position)
            left = shot + _BOW_DELAY + distance / _BOW_SPEED - _BOW_IMPACT_LEAD - now
            if not (0 < distance <= _BOW_RANGE and abs(offset) < _BOW_SIDE and _SPEAR_DASH[0] <= left <= _SPEAR_DASH[1]):
                continue
            if movement and button == IDLE:
                dx, dy = combat_direction(movement - 1)
                time = left - 0.05
                if movement != self._bow_stride:
                    time = min(self._held_decision_seconds, time)
                if abs(offset + _HERO_SPEED * time * (dx * axes[1][0] + dy * axes[1][1])) >= _BOW_SIDE:
                    continue
            due.append((offset, axes[1]))
        if not due:
            return 0

        orbs = self._observe_splitters(obs, position)
        reach = self.config.dash_distance
        furthest = reach * _LANDING_FRACTIONS[-1]
        for ident, bow in self._bows.items():
            lane = lanes.get(ident)
            if bow.drawn or bow.los is False or (lane is not None and bow.shot is not None
                                                and abs(lane[0] - bow.shot) <= 0.1):
                continue
            # If another arrow may reach the landing but its line was unseen,
            # there is no heading whose clearance we can check.
            distance = _BOW_FAR if bow.origin is None else math.dist(bow.origin, position)
            if distance - furthest > _BOW_RANGE:
                continue
            first = bow.early + _BOW_DELAY + max(0, distance - furthest) / _BOW_SPEED - _BOW_IMPACT_LEAD
            last = bow.late + _BOW_DELAY + min(_BOW_RANGE, distance + furthest) / _BOW_SPEED
            if first <= landed + duration and last >= now + _DASH_SHIELD:
                return 0

        def allowed(move):
            if move in self._bow_blocked:
                return False
            if ranged_score is not None:
                score = self._bow_dash_score(move)
                if score is None or score < ranged_score:
                    return False
            ends = [LavaView.end(position, move, reach * fraction) for fraction in _LANDING_FRACTIONS]
            near, far = ends[0], ends[-1]
            for shot, origin, axes in lanes.values():
                near_along, near_side = _axis_offset(origin, *axes, near)
                far_along, far_side = _axis_offset(origin, *axes, far)
                earliest, latest = sorted((near_along, far_along))
                arrive = shot + _BOW_DELAY - _BOW_IMPACT_LEAD + max(0, earliest) / _BOW_SPEED
                passed = shot + _BOW_DELAY + min(latest, _BOW_RANGE) / _BOW_SPEED
                if (latest >= 0 and earliest <= _BOW_RANGE and arrive <= landed + duration
                        and passed >= now + 0.05
                        and (abs(near_side) < _BOW_SIDE or abs(far_side) < _BOW_SIDE or near_side * far_side < 0)):
                    return False
            # Check the span and each nominal stop; the dash can end at any of them.
            splitter = self._elysium_splitter
            return not (splitter.step_cost(near, far, landed, duration, orbs)
                        or any(splitter.step_cost(end, end, landed, duration, orbs) for end in ends))

        def rank(move):
            dx, dy = combat_direction(move - 1)
            shortest = reach * _LANDING_FRACTIONS[0]
            return -min(abs(offset + shortest * (dx * sx + dy * sy)) for offset, (sx, sy) in due)

        return self._safe_dash(obs, position, rank, allowed=allowed)

    def _cross_bow_lines(self, obs, position, movement, button, check_walk):
        """Walk across a bow Shade's line while its arrow is let go and flies (handoff 220).

        In the Soul Catcher fight a crossing can share a ranged guard's step
        if it gives at least the same clearance from that guard's threats."""
        roots = button in (ATTACK, SPECIAL, CAST)
        self._arrow_lines = self._bow_lines(obs, position, _BOW_ROOT if roots else 0.0)
        lines = (self._arrow_lines + self._spear_lines(obs, position, _BOW_ROOT if roots else 0.0)
                 + self._theseus_lines(obs, position, _BOW_ROOT if roots else 0.0))
        if not lines:
            self._bow_move, self._bow_steps = 0, (0, None)
            if not self._bows:
                self._bow_blocked.clear()
            return movement, button
        stuck, before = self._bow_steps
        # Only a heading that was really sent can have failed: later guards may change it.
        sent = self._bow_move and self._previous_move == self._bow_move and self._previous_button == IDLE
        advanced = sent and before is not None and math.dist(before, position) >= 10
        self._bow_stride = self._bow_move if advanced else 0
        stuck = stuck + 1 if sent and before is not None and not advanced else 0
        if stuck >= 2:
            self._bow_blocked.add(self._bow_move)  # a wall the map does not have
            self._bow_move = stuck = 0
        self._bow_steps = 0, None
        if button == DASH or self._emergency_move or self._leaving_lava or self._brimstone_escape:
            return movement, button
        ranged_score = None
        if self.reflex_movement and not self._plain_approach(movement):
            if (not self._rapid_fire or not self._ranged_walk or self._bow_walk_score is None
                    or self._crossing or self._stall_origin is not None or self._spawn_walks is not None):
                return movement, button
            ranged_score = self._bow_walk_score(movement)
            if ranged_score is None:
                return movement, button
        self._bow_dash_eligible = self._rapid_fire

        def across(move):
            ux, uy = combat_direction(move - 1)
            return min((abs(ux * line[1] - uy * line[0]) for line in lines if line), default=1.0)

        def turns_back(move):
            """Whether it undoes the way made across a line, back into the arrow, or goes deeper into a leap."""
            ux, uy = combat_direction(move - 1)
            if self._leap_out is not None and ux * self._leap_out[0] + uy * self._leap_out[1] < -1e-6:
                return True
            if not self._bow_move:
                return False
            px, py = combat_direction(self._bow_move - 1)
            return any((ux * line[1] - uy * line[0]) * (px * line[1] - py * line[0]) < 0 if line
                       else ux * px + uy * py < 0 for line in lines)

        def keep(move):
            self._bow_steps = (stuck if move == self._bow_move else 0), position
            self._bow_move = move
            if self._following_approach:
                self._combat_approach.interrupt()  # its route is not told of what becomes of this step
            # A real walk, also when the planner had marked its own as a reflex.
            # `act` marks it as one once the guards after it have looked.
            self.approach_pulse = self._following_approach = self.reflex_movement = False

        steady = (movement and not roots and across(movement) >= _BOW_ACROSS and not turns_back(movement)
                  and movement not in self._bow_blocked)
        walk = movement if steady else 0
        if not walk:
            hazards = nearest_units(obs.get("hero") or {}, [*(obs.get("traps") or ()), *(obs.get("breakables") or ())])
            fuses = _fuse_rows(hazards)
            reach = max(COMBAT_GUARD_STEP, _HERO_SPEED * self._decision_seconds)
            wish = self._bow_move or movement or self._previous_move

            def rank(move):
                turn = min((move - wish) % AIM_SECTORS, (wish - move) % AIM_SECTORS) if wish else 0
                return turns_back(move), -min(across(move), _BOW_ACROSS), turn

            # Two lines may leave no heading that crosses both well: the best then.
            for move in sorted((move for move in range(1, AIM_SECTORS + 1) if across(move) >= _BOW_ACROSS / 2), key=rank):
                if ((check_walk is None or check_walk(move)) and (self._gap_veto is None or self._gap_veto(move))
                        and move not in self._failed_moves | self._bow_blocked
                        and (ranged_score is None or (score := self._bow_walk_score(move)) is not None
                             and score >= ranged_score)
                        and not self._enters_shot(position, move)
                        and not self._on_bolt_line(LavaView.end(position, move, reach))
                        and self._touchdown_step_safe(position, move, IDLE)
                        and self._dash_clears_pits(obs, position, move, reach=reach)
                        and self._heading_clear(obs, position, move, reach, fuses, (), ())):
                    walk = move
                    break
        walk_button = IDLE if walk and not steady else button
        if walk:
            if ranged_score is not None and (walk, walk_button) == (movement, button):
                return movement, button
            keep(walk)
            if not steady:
                self._skirt_trail.clear()
                self._combat_approach.interrupt()
            return walk, walk_button
        return movement, button

    def _heading_clear(self, obs, position, move, reach, fuses, rams, ranged) -> bool:
        """Whether a step stays off walls, drawn ram bodies and the other live hazards."""
        if not move or position is None:
            return False
        dx, dy = combat_direction(move - 1)
        end = (position[0] + dx * reach, position[1] + dy * reach)
        _, grid, (aligned, mirror) = self._combat_approach.terrain_view(obs)
        if aligned and not grid.terrain_step_clear(
                planner.transform(position, mirror), planner.transform(end, mirror)):
            return False
        if not _beam_step_clear(position, end, walkgraph.trap_zones(obs), fuses):
            return False
        for row in rams:
            centre = unit_position(row[3])
            if centre is not None and _point_segment_distance(centre, position, end) < min(
                    math.dist(position, centre), _CHARIOT_CONTACT) - 1e-6:
                return False
        return all(zone.clearance(position, end) >= 1 or isinstance(zone, _SlamZone) and zone.leaving(position, end)
                   for zone in ranged)

    def _visible_flame_wheel(self, enemy):
        return (isinstance(enemy, dict) and enemy.get("name") in _FLAME_WHEEL_SPEEDS
                and not enemy.get("lastSeen") and not self._cue_view.lost_sight(enemy.get("id")))

    def _flame_wheel_guard(self, obs, position, action, *, recovering_stall=False):
        """Dash through visible contact, or keep a running lead while recharging.

        Real Chariot rams, ballista walks and the arrow, spear and orb guards
        have already picked their moves. A wheel must give way to those dodges.
        """
        wheels = nearest_units(obs["hero"], [enemy for enemy in obs.get("enemies") or ()
                                            if self._visible_flame_wheel(enemy)])
        previous = self._flame_wheel_samples
        now = self._game_now
        self._flame_wheel_samples = {row[3]["id"]: (unit_position(row[3]), now) for row in wheels
                                     if row[3].get("id") is not None}
        move, button, aim = action
        # A ranged hold may lend a walk, but only through its own clearance check.
        ranged_hold = self._ranged_walk and not move and button == IDLE
        if (not wheels or self._call_protected or button == DASH or self._emergency_move
                or self._arrow_lines or self._bow_steps[1] is not None or (self._ranged_walk and not ranged_hold)
                or self._stall_windup is not None or self._spawn_walks is not None):
            return action

        def timing(row):
            distance, dx, dy, enemy = row
            pose = enemy.get("windup") or {}
            age = pose.get("ago") or 0.0
            pace = _FLAME_WHEEL_SPEEDS[enemy["name"]]
            # Compare consecutive sights only: a wheel reappearing across the
            # room has not sprinted there in one decision.
            before, seen = previous.get(enemy.get("id"), (None, -math.inf))
            elapsed = now - seen
            travel = (math.dist(before, unit_position(enemy))
                      if before is not None and 0 < elapsed <= self._frame_delta_seconds + 1e-6 else None)
            # One that his own blow throws back is as fast, but goes away from him.
            sprinting = (travel is not None and travel >= _CHARIOT_RUSH_SPEED * elapsed
                         and math.dist(before, position) > distance)
            posed = pose.get("name") == _FLAME_WHEEL_POSE and age < _FLAME_WHEEL_WINDUP + _FLAME_WHEEL_CHASE
            running_pose = posed and (pose.get("late") or age >= _FLAME_WHEEL_WINDUP)
            if sprinting:
                wait = 0.0
            elif running_pose:
                # A wheel blocked at a wall still shows the pose. Leave time
                # for a swing when consecutive sights show it barely moved.
                # In the first moment of a run the last sight is still of the wind-up.
                ran = bool(pose.get("late")) or age - elapsed >= _FLAME_WHEEL_WINDUP
                if ran and travel is not None and travel < _STALL_DISPLACEMENT:
                    return math.inf, math.inf
                wait = 0.0
            elif posed:
                wait = _FLAME_WHEEL_WINDUP - age
            else:
                return math.inf, math.inf
            turn = 0.0
            if distance and enemy.get("angle") is not None:
                angle = math.radians(enemy["angle"])
                turn = abs(math.remainder(angle - math.atan2(dy, -dx), math.tau)) / _FLAME_WHEEL_TURN
            contact = max(wait, turn) + max(0.0, distance - _FLAME_WHEEL_CONTACT) / pace
            return wait, contact

        timed = [(wheel, *timing(wheel)) for wheel in wheels]
        row, wait, contact = min(timed, key=lambda item: item[2])
        distance, dx, dy, enemy = row
        cadence = self._held_decision_seconds
        in_blast = any(_flame_wheel_contains(other[1], other[2]) for other in wheels)
        recharging = not self._protective_dash_ready or self._previous_button == DASH
        # A normal approach can give up the dash's lead in one turn. Only
        # take it over while a visible runner could close within half a recharge.
        run_window = _DASH_RECHARGE / 2
        # Leave the first part of a dash alone. Set the next walk before
        # protection ends, so the first unprotected step can carry him away.
        dash_starting = self._dash_at is not None and now - self._dash_at < (
            _FLAME_WHEEL_DASH_START + _FLAME_WHEEL_DASH_TIME / 2)
        urgent = contact <= cadence + 0.10
        running = recharging and not dash_starting and wait == 0 and contact <= run_window
        blade_lane = None
        if self.reflex_movement and not (ranged_hold or recovering_stall or self._plain_approach(move)):
            # A Shade's sidestep can run out of floor while its pose is still
            # up. Reroute only a blocked walk that has already left its line.
            if not running or urgent or not move or button != IDLE or self._dodge_cue is None:
                return action
            ident, name, cue = self._dodge_cue[0]
            if cue != _BLADE_CUE or self._dodge_cue[2] != move or self._cue_view.lost_sight(ident):
                return action
            blade = nearest_units(obs["hero"], [
                shade for shade in obs.get("enemies") or ()
                if isinstance(shade, dict) and shade.get("id") == ident and shade.get("name") == name
                and not shade.get("lastSeen")
                and (shade.get("windup") or {}).get("name") == cue
            ])
            if not blade:
                return action
            blade_lane = self._windup_escape_zone(blade[0], aim * SECTOR_ANGLE)
            walk_reach = max(COMBAT_GUARD_STEP, _HERO_SPEED * cadence)
            if (blade_lane.clearance(position, position) < 1
                    or self._heading_clear(obs, position, move, walk_reach, (), (), self._lava_ranged)):
                return action
        if contact > _CAST_ROOT_SECONDS + cadence and not in_blast and not running:
            return action
        self._opening_cast = None  # the approach can schedule a cast after this guard

        if any(now < spear.hits <= now + contact and self._under_spear(spear, position)
               for spear in self._spears.values()):
            return action
        hazards = nearest_units(obs["hero"], [*(obs.get("traps") or ()), *(obs.get("breakables") or ())])
        fuses = _fuse_rows(hazards)
        spears = [trap for trap in obs.get("traps") or () if self._phalanx_hot(trap)]
        orbs = self._observe_splitters(obs, position)
        toward = aim_sector(math.atan2(-dy, dx)) if distance else aim
        stride = _HERO_SPEED * cadence
        release = _FLAME_WHEEL_DASH_START
        protection = release + _FLAME_WHEEL_DASH_TIME

        def off_orbs(start, end, seconds):
            splitter = self._elysium_splitter
            return (not orbs and not splitter.bursts
                    or splitter.step_cost(start, end, self._game_now, seconds, orbs) == 0)

        def clear(heading, reach, press, ends):
            return (heading not in self._failed_moves and not self._enters_shot(position, heading, press)
                    and not any(self._on_bolt_line(end) or any(self._phalanx_contains(trap, end) for trap in spears)
                                for end in ends)
                    and (not ranged_hold or self._ranged_walk_check is None or self._ranged_walk_check(heading))
                    and (blade_lane is None or blade_lane.clearance(position, ends[-1]) >= 1)
                    and self._touchdown_step_safe(position, heading, press)
                    and self._dash_clears_pits(obs, position, heading, reach=reach)
                    and self._heading_clear(obs, position, heading, reach, fuses, (), self._lava_ranged))

        # A new cast can root him through the last chance to dash. A sword
        # swing is shorter, so still take it from outside the death ellipse.
        roots = button in (ATTACK, SPECIAL, CAST)
        root = _CAST_ROOT_SECONDS if button == CAST else 0.25
        if not urgent and not in_blast and not running:
            if roots and contact <= cadence + release + root:
                self._sword_opening = None
                return move, IDLE, aim
            return action

        def dash_rank(heading):
            ux, uy = combat_direction(heading - 1)
            return ux * dx + uy * dy, -abs(ux * dy - uy * dx)

        def landing_risk(end, other, delay, through):
            origin = unit_position(other[3])
            if other is row and through:
                return False  # the dash passes this wheel while it protects him
            if _flame_wheel_contains(end[0] - origin[0], end[1] - origin[1]):
                return True
            # A second wheel can chase into the landing before he is free to
            # move again. It cannot cover more than this much in that time.
            return (other is not row and delay < protection
                    and math.dist(end, origin) < _FLAME_WHEEL_CONTACT
                    + _FLAME_WHEEL_SPEEDS[other[3]["name"]] * (protection - delay))

        # Too close for a head-on dash if the blast can go off before the
        # press takes effect. At that point prefer getting out of the ellipse.
        if (urgent and wait <= _RAM_EARLIEST and not recharging and not ranged_hold
                and off_orbs(position, position, cadence)):
            reach = self.config.dash_distance * _LANDING_FRACTIONS[-1]
            through_ready = contact >= release
            future_spears = [spear for spear in self._spears.values() if spear.hits > now + protection]
            landings = _landing_rows(hazards)
            candidates = []
            for heading in range(1, AIM_SECTORS + 1):
                ahead, lateral = dash_rank(heading)
                forward = ahead > 1e-6
                through = through_ready and forward
                ends = [LavaView.end(position, heading, self.config.dash_distance * part)
                        for part in _LANDING_FRACTIONS]
                if not clear(heading, reach, DASH, ends) or not self._dash_clear(heading - 1, landings):
                    continue
                if any(landing_risk(end, other, delay, through)
                       for end in ends for other, delay, _ in timed):
                    continue
                if not all(off_orbs(end, end, cadence) for end in ends):
                    continue
                # Often no forward heading is clear of the leap at every length: fewer is better.
                spear_risk = sum(any(self._under_spear(spear, end) for spear in future_spears) for end in ends)
                # Try forward crossings first if the dash will start in time.
                # Sideways and outward dashes still need to clear this wheel.
                fallback = forward != through_ready
                candidates.append((fallback, spear_risk, -ahead if through else ahead, -lateral, heading))
            if candidates:
                heading = min(candidates)[-1]
                self._note_escape("wheel dash", enemy.get("id"), contact)
                self.approach_pulse = self._following_approach = False
                return heading, DASH, toward

        def blast_clearance(point):
            return min(math.hypot((point[0] - x) / _FLAME_WHEEL_SCALE_X, (point[1] - y) / _FLAME_WHEEL_SCALE_Y)
                       for _, _, _, other in wheels for x, y in [unit_position(other)])

        keep_running = running and not urgent
        pursuers = [unit_position(other[3]) for other, delay, arrival in timed
                    if delay == 0 and arrival <= run_window] if keep_running else []

        def running_gap(point):
            return min(math.dist(point, pursuer) for pursuer in pursuers)

        current = blast_clearance(position)
        lead = running_gap(position) if keep_running else 0.0
        previous_heading = self._previous_move
        if keep_running and move and not roots and blade_lane is None:
            end = LavaView.end(position, move, stride)
            deeper = blast_clearance(end)
            if (running_gap(end) >= lead + stride / 2 and not self.approach_pulse
                    and not (deeper <= current + 1e-6 and deeper <= _FLAME_WHEEL_RADIUS)
                    and clear(move, max(stride, COMBAT_GUARD_STEP), IDLE, (end,)) and off_orbs(position, end, cadence)):
                return action
        full_reach = max(stride, COMBAT_GUARD_STEP)
        # A continuing run holds the heading, so check the full step. With wheels
        # all round him every step comes nearer to one of them: then take the
        # step that keeps the most room, rather than wait for them.
        tries = ((full_reach, True), (full_reach, False)) if keep_running else (
            (full_reach, True), (stride / 2.0, True))
        for reach, strict in tries:
            candidates = []
            for heading in range(1, AIM_SECTORS + 1):
                end = LavaView.end(position, heading, min(stride, reach))
                rank = blast_clearance(end)
                if rank <= current + 1e-6 and rank <= _FLAME_WHEEL_RADIUS:
                    continue
                if keep_running:
                    gap = running_gap(end)
                    if strict and gap < lead:
                        continue
                    turn = math.cos((heading - previous_heading) * SECTOR_ANGLE) if previous_heading else 0.0
                    rank = gap + stride / 3 * turn
                candidates.append((rank, heading, end))
            for _, heading, end in sorted(candidates, key=lambda candidate: candidate[0], reverse=True):
                if (clear(heading, reach, IDLE, (LavaView.end(position, heading, reach),))
                        and off_orbs(position, end, cadence)):
                    self._note_escape("wheel walk", enemy.get("id"), contact if math.isfinite(contact) else 0.0)
                    self.approach_pulse = self._following_approach = False
                    return heading, IDLE, toward
        if ranged_hold or blade_lane is not None:
            return action
        if running or (urgent and wait == 0):
            # Every way out is blocked or hurts more than the blast.
            self._note_escape("wheel hold", enemy.get("id"), contact)
            self.approach_pulse = self._following_approach = False
            return 0, IDLE, toward
        if in_blast and roots:
            self._sword_opening = None
            return move, IDLE, aim
        return action

    def _elysium_ballista(self, obs, position, facing, hazards, fuses, targets, chariots, ranged, check_reflex):
        """Step off a ballista line without walking into a ram, another hazard or a wall.

        Runs only after the Nemean ram dodge has had the decision. Returns None
        when every off-line heading is blocked, so a walled dodge is not forced.
        """
        if position is None:
            return None
        exposed = []
        for ident, record in self._archer_armed.items():
            side = self._archer_side(record, position, flight=False)
            if side is not None:
                exposed.append((abs(side), side, ident, record, False))
        for ident, record in self._archer_flights.items():
            side = self._archer_side(record, position, flight=True)
            if side is not None:
                exposed.append((abs(side), side, ident, record, True))
        if not exposed:
            self._archer_commit.clear()
            return None
        live = {item[2] for item in exposed}
        self._archer_commit = {key: sign for key, sign in self._archer_commit.items() if key in live}
        _gap, side, ident, record, flight = min(exposed, key=lambda item: item[0])
        angle = record[0]
        _along_v, side_v = _facing_axes(angle)
        # Stay with the side already being left. Flipping when a short step
        # crosses the line keeps the hero inside the band. A wall on that
        # side is different: try the other side, and adopt it only if a step
        # there is actually clear.
        preferred = self._archer_commit.get(ident)
        if preferred is None:
            preferred = 1 if side >= 0 else -1
        rams = list(chariots)
        seen = {row[3].get("id") for row in rams}
        for row in targets:
            enemy = row[3]
            if (enemy.get("name") in _CHARIOTS and (enemy.get("windup") or {}).get("name") == _CHARIOT_CUE
                    and enemy.get("id") not in seen):
                rams.append(row)
        stride = max(COMBAT_GUARD_STEP, _HERO_SPEED * self._decision_seconds + 45.0)
        if flight:
            along, _off = _axis_offset((record[1], record[2]), *_facing_axes(angle), position)
            bolt_at = _ARCHER_BARREL + _ARCHER_SPEED * (self._game_now - record[3])
            dash = abs(along - bolt_at) < 250 and self._protective_dash_ready and self._previous_button != DASH
            hold = self._game_now - record[3]
        else:
            dash = False
            hold = 0.0
            for trap in obs.get("traps") or []:
                if trap.get("id") == ident:
                    hold = (trap.get("windup") or {}).get("ago") or 0.0
                    break
        dash_reach = self.config.dash_distance * _LANDING_FRACTIONS[-1]
        aim = aim_sector(facing)
        origin = (record[1], record[2])

        def search(sign):
            direction = side_v if sign > 0 else (-side_v[0], -side_v[1])
            sector = aim_sector(math.atan2(-direction[1], direction[0]))
            order = [(sector + turn) % AIM_SECTORS + 1 for turn in (0, 1, -1, 2, -2, 3, -3, 4)]

            def further(move, distance):
                """The step keeps moving out on this side of the line."""
                mx, my = combat_direction(move - 1)
                end = (position[0] + mx * distance, position[1] + my * distance)
                end_side = _axis_offset(origin, _along_v, side_v, end)[1]
                return (end_side - side) * sign > 1

            for move in order:
                # A blocked dash must not hide a walk that already leaves the line.
                walk_ok = further(move, stride) and self._heading_clear(
                    obs, position, move, stride, fuses, rams, ranged)
                dash_ok = (dash and further(move, dash_reach)
                           and self._heading_clear(obs, position, move, dash_reach, fuses, rams, ranged)
                           and self._dash_clear(move - 1, _landing_rows(hazards)))
                if not walk_ok and not dash_ok:
                    continue
                action = move, (DASH if dash_ok else IDLE), aim
                if check_reflex(action, source=origin) is None:
                    return action
            return None

        action = search(preferred)
        chosen = preferred
        if action is None:
            action = search(-preferred)
            chosen = -preferred
        if action is None:
            return None
        self._archer_commit[ident] = chosen
        self._note_escape("ballista", ident, hold)
        return action

    def _observe_splitters(self, obs, position) -> list:
        """The Splitters' orbs, observed once in a decision."""
        room = obs.get("room") or {}
        if (not self.elysium_splitter_steps or not room.get("combat") or obs.get("screen") not in (None, "InGameUI")):
            return []
        if self._splitter_orbs[0] != self._decision_index:
            self._splitter_orbs = self._decision_index, self._elysium_splitter.observe(
                obs, position, self._game_now,
                lambda point, angle, reach: self._projectile_wall_stop(obs, point, angle, reach))
        return self._splitter_orbs[1]

    def _dash_out_of_burst(self, obs, position, movement, button):
        """Dash through the shards of a Splitter's orb that burst on him (handoff 266).

        The orb's hit stuns him for as long as its shards wait, so a step can't
        take him out of their way. A dash ends the stun."""
        orbs = self._observe_splitters(obs, position)
        due = self._elysium_splitter.shards_in(position, self._game_now, _SHARDS_DASH)
        if (due is None or button == DASH
                or not self._protective_dash_ready or self._previous_button == DASH or self._leaving_lava):
            return movement, button
        if not due[1] and (self._emergency_move or self._brimstone_escape or self._chariot_move):
            return movement, button  # he can still walk, and something worse is on its way
        wish = movement or self._previous_move
        landed = self._game_now + _SPEAR_DASHED
        wheels = [unit_position(enemy) for enemy in obs.get("enemies") or () if self._visible_flame_wheel(enemy)]
        chariots = [unit_position(enemy) for enemy in obs.get("enemies") or ()
                    if isinstance(enemy, dict) and enemy.get("name") in _CHARIOTS and not enemy.get("lastSeen")
                    and not self._cue_view.lost_sight(enemy.get("id"))]

        def rank(move):
            end = LavaView.end(position, move, self.config.dash_distance)
            return (any(_flame_wheel_contains(x - end[0], y - end[1]) for x, y in wheels)
                    or any(place is not None and math.dist(place, end) < _CHARIOT_CONTACT for place in chariots),
                    self._crosses_arrow(move), self._elysium_splitter.step_cost(end, end, landed, 0.1, orbs) > 0,
                    any(self._under_spear(spear, end) for spear in self._spears.values() if spear.hits > landed),
                    min((move - wish) % AIM_SECTORS, (wish - move) % AIM_SECTORS) if wish else 0)

        move = self._safe_dash(obs, position, rank)
        if not move:
            return movement, button
        self.escape_reason = None  # of the walk it replaces
        self.reflex_movement = True
        self.approach_pulse = self._following_approach = False
        self._skirt_trail.clear()
        self._combat_approach.interrupt()
        return move, DASH

    def _see_mines(self, visit, hazards) -> None:
        """Note when each small mine was first seen lit."""
        now = self._game_now
        if visit != self._mines_visit:
            self._mines_visit, self._mines_lit = visit, {}
        self._mines_lit = {key: at for key, at in self._mines_lit.items() if 0 <= now - at < _MINE_KEPT}
        for _, _, _, unit in hazards:
            if unit.get("id") is not None and unit.get("fusing") and walkgraph.small_mine(unit):
                self._mines_lit.setdefault(unit["id"], now)

    def _out_of_mines(self, obs, position, hazards):
        """A dash for the moment the small mines round him blow, or None.

        They blow 0.90 to 1.0 s after they are seen to light (live114 to
        live117). Until then he goes on with what he was doing, which mostly
        takes him through; dashing at once only took him back. 5 HP a mine are
        not worth a dash into anything else."""
        if position is None or not self._protective_dash_ready or self._previous_button == DASH:
            return None
        due = [row for row in hazards
               if row[3].get("fusing") and walkgraph.small_mine(row[3]) and _in_blast(row[3]["name"], row[1], row[2])
               and self._game_now - self._mines_lit.get(row[3].get("id"), math.inf) >= _MINE_DODGE - 1e-6]
        if not due:
            return None
        _, dx, dy, _ = min(due, key=lambda row: self._mines_lit[row[3]["id"]])
        aim = aim_sector(math.atan2(-dy, dx))
        away = (aim + _HALF_TURN) % AIM_SECTORS

        def rank(move):
            turn = (move - 1 - away) % AIM_SECTORS
            return move != self._previous_move, min(turn, AIM_SECTORS - turn)

        move = self._safe_dash(obs, position, rank)
        if not move:  # against a wall the dash protects him as well
            landing = _landing_rows(hazards)
            move = next((move for move in sorted(range(1, AIM_SECTORS + 1), key=rank)
                         if self._dash_clear(move - 1, landing) and not self._enters_shot(position, move, DASH)
                         and self._touchdown_step_safe(position, move, DASH)
                         and self._dash_clears_pits(obs, position, move)), 0)
        return (move, DASH, aim) if move else None

    def _feel_fan(self, obs, hero, position):
        """A beam that burns him although he saw nobody fire it (handoff 299).

        Twice running: nothing else in the Temple takes a little health again
        and again but poison, and he knows where that lies."""
        visit, last, then, sick, burnt = self._fan_hp
        now, hp, poisoned = self._game_now, visible_hud(obs).get("hp"), bool(hero.get("poisoned"))
        wall = self._fan_wall(obs)
        lost = last - hp if hp and last is not None and visit == _room_visit(obs) and 0 < now - then <= _FAN_GAP else 0
        loss = pierced = False
        if (0 < lost <= _FAN_LOSS and self._cue_view.pictured and (obs.get("room") or {}).get("combat") is True
                and not self._fans.on_him(now, position, wall)):
            loss = not sick and not poisoned and not any(
                _PuddleZone(place, clear, y_scale=scale).clearance(position, position) < 1
                for place, clear, scale in self._lying_poison(0.0))
            # One loss is enough where a beam he saw fired lies, but for a wall of
            # the map. Poison takes one at a time: more than two are not its doing.
            pierced = (loss or lost >= _FAN_OVER_POISON) and (
                self._fans.pierced(now, position, wall)
                or self._marks_chilled and self._fans.lingers(now, position, wall))
        if lost > 0:
            self._fans.hurt(position, wall)
        elif not lost:  # health gained can hide a burn
            known = hp and last is not None and visit == _room_visit(obs) and 0 < now - then <= _FAN_GAP
            safe = self._call_protected or (None not in (self._dash_at, self._dash_from)
                                            and 0 <= then - self._dash_at < _DASH_SHIELD)
            self._fans.spare(now, position, wall, now - then if known and not safe else 0.0)
        loss = loss and not pierced  # explained: it says nothing about a fan he did not see
        self._fan_hp = _room_visit(obs), hp, now, poisoned, loss
        if loss and burnt:
            self._fans.burnt(now, position, wall)

    def _fan_wall(self, obs):
        """How far a beam gets from a place on a bearing, as `Fans` asks it."""
        aligned, visit = self._combat_approach.terrain_view(obs)[2][0], _room_visit(obs)

        def wall(place, bearing, reach):
            key = visit, round(place[0]), round(place[1]), round(bearing) % 360
            if not aligned:
                return reach  # no walls known yet: nothing to keep
            if key not in self._fan_walls:
                if len(self._fan_walls) > 2000:
                    self._fan_walls.clear()
                self._fan_walls[key] = self._projectile_wall_stop(obs, place, key[3], reach, beam=True)
            return self._fan_walls[key]
        return wall

    def _out_of_fans(self, obs, position, movement, button):
        """Leave a Snakestone's closing fan of beams, or dash through it (handoff 267).

        Every way is played forward against the turning beams. What he meant to
        do stays unless another way saves him a burn."""
        frame = obs.get("room") or {}
        if (button == DASH or frame.get("combat") is not True or obs.get("screen") not in (None, "InGameUI")
                or self._emergency_move or self._brimstone_escape or self._leaving_lava):
            return movement, button
        dodging = self.reflex_movement and bool(movement) and not self._plain_approach(movement)
        now, fans, stride = self._game_now, self._fans, self._brimstone_stride()
        wall, visit = self._fan_wall(obs), _room_visit(obs)
        until = min(_FAN_AHEAD, max(fan.launch + fan.fuse for fan in fans.fans.values()) - now)

        poison = [_PuddleZone(place, clear, y_scale=scale) for place, clear, scale in self._lying_poison(0.0)]
        inside = any(zone.clearance(position, position) < 1 for zone in poison)
        bombs = self._pest_bombs if self._pest_bombs.live(now) else None

        def burns(way, shielded=(math.inf, math.inf)):
            """What the beams cost him that way, the poison lying there and the bombs coming down."""
            cost = fans.burns(now, way, until, wall, shielded)
            if poison:
                times = [0.05 * k for k in range(1, math.ceil((until + 1e-9) / 0.05))]
                spent = 0.05 * sum(any(zone.clearance(way(at), way(at)) < 1 for zone in poison) for at in times
                                   if not shielded[0] <= at <= shielded[1])
                # The first dose comes at once, unless he has it already.
                cost += _FAN_DOSE * (spent / _GAS_DOSES + (spent > 0 and not inside))
            if bombs:  # and the Pests' bombs (handoff 325)
                cost += _FAN_BOMB * bombs.strikes(now, way, _FAN_AHEAD, shielded)
            return cost

        def room(start, move):
            """How far he can walk this way."""
            return next((reach for reach in _FAN_ROOM if self._walk_clears_walls(obs, start, move, reach)
                         and self._dash_clears_pits(obs, start, move, reach=reach)), 0.0)

        def walk(start, move, free, since=0.0):
            dx, dy = combat_direction(move - 1) if move else (0.0, 0.0)

            def way(at):
                gone = min(free, _HERO_SPEED * max(0.0, at - since))
                return start[0] + dx * gone, start[1] + dy * gone
            return way

        # What he meant to do for this decision, then the best way from there.
        roots = button in (ATTACK, SPECIAL, CAST)
        if roots or self._fan_kept[0] != visit:
            self._fan_kept, self._fan_bold = (visit, 0.0), -math.inf
        spare = max(_FAN_BOLD if now < self._fan_bold else 0, _FAN_DODGE - 1 if dodging else _FAN_SWING if roots else 0)
        held = _FAN_LAG + (max(self._held_decision_seconds, _SWORD_COMMIT_S) if roots
                           else self._held_decision_seconds)
        lead = walk(position, 0 if roots else movement, room(position, movement) if movement and not roots else 0.0)
        first = lead(held)

        def then(move):
            after = walk(first, move, room(first, move) if move else 0.0, held)
            return lambda at: after(at) if at > held else lead(at)

        meant = math.inf
        for move in (0, *sorted(range(1, AIM_SECTORS + 1), key=lambda move: abs(move - movement))):
            meant = min(meant, burns(then(move)))
            if meant <= spare:
                return movement, button

        hazards = nearest_units(obs.get("hero") or {}, [*(obs.get("traps") or ()), *(obs.get("breakables") or ())])
        fuses = _fuse_rows(hazards)
        # Standing still takes the place of no dodge.
        steps = {} if dodging else {0: burns(walk(position, 0, 0.0))}
        for move in range(1, AIM_SECTORS + 1):
            if (move in self._failed_moves or self._spawn_walks is not None and move not in self._spawn_walks
                    or self._enters_shot(position, move) or not self._touchdown_step_safe(position, move, IDLE)
                    or not self._brimstone_step_clear(obs, position, move, stride, fuses)
                    or not self._dash_clears_pits(obs, position, move, reach=stride)):
                continue
            steps[move] = burns(walk(position, move, max(stride, room(position, move)), _FAN_LAG))
        least = min([meant, *steps.values()])
        keep = meant <= least + spare
        if keep and least < _FAN_DASH:
            return movement, button

        wish = movement or self._previous_move

        def turn(move):
            return min((move - wish) % AIM_SECTORS, (wish - move) % AIM_SECTORS) if move and wish else 0

        dash = 0
        if least >= _FAN_DASH and self._protective_dash_ready and self._previous_button != DASH:
            dashes = {}

            def rank(move):
                dx, dy = combat_direction(move - 1)
                reach = self.config.dash_distance + room(LavaView.end(position, move, self.config.dash_distance), move)

                def way(at):
                    gone = min(reach, self.config.dash_distance * min(1.0, max(0.0, at - 0.05) / 0.21)
                               + _HERO_SPEED * max(0.0, at - _SPEAR_DASHED))
                    return position[0] + dx * gone, position[1] + dy * gone

                dashes[move] = burns(way, (0.05, 0.29))
                return dashes[move], turn(move)

            dash = self._safe_dash(obs, position, rank)
            if dash and dashes[dash] > least - _FAN_DASH:
                dash = 0
        if keep and not dash:
            return movement, button
        best = dash or min(steps, key=lambda move: (steps[move], turn(move)))
        if movement and not best:
            self._fan_kept = visit, self._fan_kept[1] + self._decision_seconds
            if self._fan_kept[1] >= _FAN_PATIENCE:
                self._fan_kept, self._fan_bold = (visit, 0.0), now + _FAN_PATIENCE
        if best != movement:
            self.escape_reason = None  # of the walk it replaces
        self.reflex_movement = True
        self.approach_pulse = self._following_approach = False
        self._skirt_trail.clear()
        self._combat_approach.interrupt()
        return best, DASH if dash else IDLE

    def _out_of_marks(self, obs, position, movement, button, marks, worth, over, check_walk=None, early=0.0,
                      refused=None, *, ahead=_WRATH_AHEAD, dash_clear=None, may_dash=True, spills=(), spilt=0.0):
        """Out from under strikes whose place and time he knows: Theseus' Wrath
        (handoff 274) and the armoured Pest's bombs (275).

        `marks.strikes` counts those that hit him on a given way; a dash must
        save `worth` of them, and a walk out of another attack goes on unless
        it costs `over`. As many strikes weighs a way that `check_walk` refuses:
        it leads into another attack (`refused`, if that is to weigh something else).

        What he meant to do stays if it costs no strike more than the best way:
        a swing fits in when he can still leave its marks in time. With `early`
        a way that is clear so many seconds sooner is better than one that is
        just in time, by half a strike. No dash goes along a heading that
        `dash_clear` refuses, and none at all without `may_dash`. `spills`, if
        all that `check_walk` evades is poison: whether a heading passes it but
        for the poison, and the puddles. A way into one weighs `spilt`."""
        frame = obs.get("room") or {}
        if (button == DASH or frame.get("combat") is not True or obs.get("screen") not in (None, "InGameUI")
                or self._emergency_move):
            return movement, button
        now, rooms = self._game_now, {}

        def room(start, move):
            key = round(start[0]), round(start[1]), move
            if key not in rooms:
                rooms[key] = next((reach for reach in _FAN_ROOM if self._walk_clears_walls(obs, start, move, reach)
                                   and self._dash_clears_pits(obs, start, move, reach=reach)), 0.0)
            return rooms[key]

        def leg(start, move, since):
            """The way from `start` at `since` seconds, as far as the room allows."""
            dx, dy = combat_direction(move - 1) if move else (0.0, 0.0)
            free = room(start, move) if move else 0.0

            def way(at):
                gone = min(free, _HERO_SPEED * max(0.0, at - since))
                return start[0] + dx * gone, start[1] + dy * gone
            return way

        hazards = nearest_units(obs.get("hero") or {}, [*(obs.get("traps") or ()), *(obs.get("breakables") or ())])
        fuses = [row for row in hazards if hazard_class(row[3]) == "fuse"]
        stride = max(COMBAT_GUARD_STEP, _HERO_SPEED * self._decision_seconds)

        def other(move, dash=False):
            clear = check_walk is None or check_walk(move)
            if not spills or check_walk is None:
                return 0 if clear else over if refused is None else refused
            passes, puddles = spills
            if not clear and not passes(move):  # a trap, a wall or a pit, whatever poison there is
                return over if refused is None else refused
            if dash:  # over the poison, but not into it, wherever in its range he lands
                ends = [LavaView.end(position, move, self.config.dash_distance * part) for part in _LANDING_FRACTIONS]
                clear = all(zone.clearance(end, end) >= 1 for zone in puddles for end in ends)
            return 0 if clear else spilt

        def cost(first, turn_at, shielded=None, along=0, stands=False):
            """The strikes on `first` until `turn_at`, then on the best way from there.
            `along`: the heading of `first`, tried first, as it is often clear. If he `stands`
            until then, the poison round him still bars that way: leaving later is no cheaper."""
            place = first(turn_at)

            def then(move):
                after = leg(place, move, turn_at)
                return lambda at: first(at) if at <= turn_at else after(at)

            def weigh(way, least, more=0):
                hits = marks.strikes(now, way, ahead, shielded) + more
                if early and hits < least:
                    hits += 0.5 * min(1, marks.strikes(now, way, ahead, shielded, early))
                return min(least, hits)

            least = weigh(first, math.inf) if stands and spills else math.inf
            for move in sorted(range(1, AIM_SECTORS + 1), key=lambda move: move != along):
                least = weigh(then(move), least, other(move) if stands and spills else 0)
                if not least:
                    break
            return least

        roots = button in (ATTACK, SPECIAL, CAST)
        meant = (cost(leg(position, 0, 0.0), _WRATH_HOLD, stands=True) if roots or not movement
                 else cost(leg(position, movement, 0.05), _WRATH_LEG, along=movement))
        if not meant or self.reflex_movement and movement and not self._plain_approach(movement) and meant < over:
            return movement, button
        wish = movement or self._previous_move

        def turn(move):
            return min((move - wish) % AIM_SECTORS, (wish - move) % AIM_SECTORS) if wish else 0

        steps = {}
        for move in sorted(range(1, AIM_SECTORS + 1), key=turn):
            if (move in self._failed_moves or self._enters_shot(position, move)
                    or not self._touchdown_step_safe(position, move, IDLE)
                    or not self._heading_clear(obs, position, move, stride, fuses, (), ())):
                continue
            worse = other(move)
            # Not played out if it can't be taken anyway: the look at the map is the dear part.
            steps[move] = worse if worse > meant else cost(leg(position, move, 0.05), _WRATH_LEG, along=move) + worse
            if not steps[move]:
                break  # none can be better
        best = min(steps, key=lambda move: (steps[move], turn(move)), default=0)
        least = min(meant, steps[best]) if best else meant
        dash = 0
        if may_dash and least >= worth and self._protective_dash_ready and self._previous_button != DASH:
            costs = {}

            def rank(move):
                if dash_clear is not None and not dash_clear(move):
                    costs[move] = math.inf
                    return math.inf, 0
                dx, dy = combat_direction(move - 1)
                length = self.config.dash_distance

                def way(at):
                    gone = length * min(1.0, max(0.0, at - 0.05) / 0.21)
                    return position[0] + dx * gone, position[1] + dy * gone
                costs[move] = cost(way, _SPEAR_DASHED, (0.05, 0.29), move) + other(move, True)
                return costs[move], turn(move)

            dash = self._safe_dash(obs, position, rank)
            if dash and costs[dash] > least - worth:
                dash = 0
        if not dash and (not best or steps[best] >= meant):
            return movement, button
        if (dash or best) != movement:
            self.escape_reason = None  # of the walk it replaces
        self.reflex_movement = True
        self.approach_pulse = self._following_approach = False
        self._skirt_trail.clear()
        self._combat_approach.interrupt()
        self._mark_due = bool(dash)
        return (dash, DASH) if dash else (best, IDLE)

    def _splitshot_step(self, obs, position, move, button, check_walk):
        room = obs.get("room") or {}
        if not room.get("combat") or obs.get("screen") not in (None, "InGameUI"):
            return move, button
        threat, orbs = self._elysium_splitter, self._observe_splitters(obs, position)
        if ((not orbs and not threat.bursts) or button == DASH
                or self.reflex_movement and not self._plain_approach(move)
                or self._brimstone_escape or self._emergency_move or self._leaving_lava):
            return move, button

        duration = self._held_decision_seconds
        stride = _HERO_SPEED * duration

        def cost(heading):
            end = LavaView.end(position, heading, stride) if heading else position
            return threat.step_cost(position, end, self._game_now, duration, orbs)

        walking_cost = cost(move)
        roots = button in (ATTACK, SPECIAL, CAST)
        holding_cost = cost(0) if roots and move else walking_cost
        if walking_cost == holding_cost == 0:
            return move, button

        # Reuse the skirt's armed zones and full guard distance. Candidate
        # checks must not advance its detour or loop state for untaken steps.
        trap_zones = walkgraph.trap_zones(obs)

        def guard_clear(heading):
            if self._spawn_walks is not None and heading not in self._spawn_walks:
                return False
            end = LavaView.end(position, heading, max(stride, COMBAT_GUARD_STEP)) if heading else position
            return _beam_step_clear(position, end, trap_zones, [])

        best, best_cost = (0, holding_cost) if roots and guard_clear(0) else (move, walking_cost)
        if best_cost > 0:
            hazards = nearest_units(obs.get("hero") or {}, [*obs.get("traps", []), *obs.get("breakables", [])])
            fuses = _fuse_rows(hazards)
            primary = move or self._previous_move
            headings = sorted(range(AIM_SECTORS + 1), key=lambda heading: (
                min((heading - primary) % AIM_SECTORS, (primary - heading) % AIM_SECTORS)
                if heading and primary else AIM_SECTORS))
            for heading in headings:
                if (heading == best or not guard_clear(heading)
                        or (check_walk is not None and not check_walk(heading))):
                    continue
                candidate_cost = cost(heading)
                if candidate_cost >= best_cost - 1e-6:
                    continue
                if not self._brimstone_step_clear(obs, position, heading, stride, fuses, lava_limit=0.0):
                    continue
                if heading and not self._dash_clears_pits(obs, position, heading, reach=stride):
                    continue
                best, best_cost = heading, candidate_cost
                if best_cost == 0:
                    break
        # Keep a safe rooted swing. Release the button only if the hero
        # actually needs to walk to improve clearance.
        best_button = IDLE if roots and best and best_cost < holding_cost - 1e-6 else button
        if (best, best_button) != (move, button):
            self.reflex_movement = True
            self.approach_pulse = self._following_approach = False
            self._skirt_trail.clear()
            self._combat_approach.interrupt()
        return best, best_button

    def _projectile_wall_stop(self, obs, origin, angle_deg: float, reach: float, beam=False) -> float:
        """Clip a visible launch estimate against the aligned room walls."""
        along, _side = _facing_axes(angle_deg)
        _, grid, (aligned, mirror) = self._combat_approach.terrain_view(obs)
        if not aligned:
            return reach
        stopped = grid.beam_stopped if beam else grid.shot_stopped
        start = planner.transform(origin, mirror)
        far = planner.transform(
            (origin[0] + along[0] * reach, origin[1] + along[1] * reach), mirror)
        if not stopped(start, far):
            return reach
        lo, hi = 0.0, reach
        for _step in range(14):
            mid = (lo + hi) / 2
            end = planner.transform(
                (origin[0] + along[0] * mid, origin[1] + along[1] * mid), mirror)
            if stopped(start, end):
                hi = mid
            else:
                lo = mid
        return lo

    def estimate_brimstone(self, obs, hero=None):
        """The beams he saw fired, as they lie now, up to the first wall."""
        if hero is None:
            hero = unit_position(obs.get("hero") or {})
        if hero is None:
            return []
        self._brimstones.observe(_room_visit(obs), self._game_now, hero, _brimstone_records(obs),
                                 obs.get("enemies"), self._cue_view.lost_sight, self._fell)
        frames = []
        for ident, beam in self._brimstones.beams.items():
            length = (_BRIMSTONE_RANGE if beam.pierces else
                      self._projectile_wall_stop(obs, beam.place, beam.bearing, _BRIMSTONE_RANGE))
            along, side = _facing_axes(beam.bearing)
            frames.append((beam.place, along, side, length, self._game_now - beam.launch, ident))
        return frames

    def _brimstone_stride(self) -> float:
        """Distance this decision's walk actually covers."""
        return max(_RANGED_WALK_STRIDE, _HERO_SPEED * self._decision_seconds)

    def _brimstone_end(self, position, move, stride):
        if not move:
            return position
        return LavaView.end(position, move, stride)

    def _brimstone_lava(self, position, end):
        """Visible lava along a step: (starts in it, submerged fraction, pools crossed)."""
        view = getattr(self, "_lava_view", None)
        if view is None:
            return False, 0.0, 0
        spans = view.intervals(position, end)  # merged and clipped to [0, 1]
        return bool(spans) and spans[0][0] <= 1e-4, sum(b - a for a, b in spans), len(spans)

    def _brimstone_step_clear(self, obs, position, move, stride, fuses, *,
                              lava_limit=None, vetted=False) -> bool:
        """The real step, not a longer planned endpoint.

        Starting inside lava does not veto a step that is already leaving it.
        Entering lava, a wall, a plate, a fuse or another live hazard does.
        A replacement that starts in lava must not leave one pool for another,
        nor stay submerged longer than `lava_limit` (the fraction of the step
        the vetted exit spends in lava). `vetted` is the incoming action, which
        the lava guard has already judged.
        """
        if not move:
            return True
        end = self._brimstone_end(position, move, stride)
        if not self._walk_clears_walls(obs, position, move, stride):
            return False
        starts_in, exposure, pools = self._brimstone_lava(position, end)
        if pools and not starts_in:
            return False
        if starts_in and not vetted:
            if pools > 1:
                return False
            if lava_limit is not None and exposure > lava_limit + 1e-3:
                return False
        zones = list(walkgraph.hazard_zones(obs))
        if not _beam_step_clear(position, end, zones, fuses):
            return False
        ranged = getattr(self, "_lava_ranged", ()) or ()
        lanes = getattr(self, "_wave_lanes", ()) or ()
        # A step that starts inside another threat may leave it.
        return all(zone.clearance(position, end) >= 1 or (inside := zone.clearance(position, position)) < 1
                   and _exit_clearance(zone, position, end) > inside for zone in (*ranged, *lanes))

    def _off_brimstone(self, obs, position, action, fuses):
        """Stay off the estimated beam, and swing while it cannot arrive.

        No estimate leaves the action untouched, including the 0.15 s cue.
        A non-dash exit is kept unless a replacement leaves the beam without
        entering any hazard that exit was already clear of.
        """
        frames = self.estimate_brimstone(obs, position)
        self._brim_side = {ident: side for ident, side in self._brim_side.items()
                           if any(frame[5] == ident for frame in frames)}  # the next beam may lie otherwise
        if not frames or position is None or action[1] == DASH:
            return action
        move, button, aim = action
        stride = self._brimstone_stride()

        def hits(point):
            return any(_brimstone_hits(frame, point) for frame in frames)

        def side_offset(frame, point):
            origin, _, side, _, _, _ = frame
            return (point[0] - origin[0]) * side[0] + (point[1] - origin[1]) * side[1]

        def outward(frame, end):
            """Away from this beam for the whole step, never across its segment."""
            start_lat, end_lat = side_offset(frame, position), side_offset(frame, end)
            if start_lat * end_lat < 0:
                # The straight step meets the centreline at one point. Crossing
                # it beside the drawn segment, behind the crystal or past the
                # wall, is not contact.
                portion = start_lat / (start_lat - end_lat)
                point = (position[0] + (end[0] - position[0]) * portion,
                         position[1] + (end[1] - position[1]) * portion)
                origin, along, _, length, _, _ = frame
                reach = (point[0] - origin[0]) * along[0] + (point[1] - origin[1]) * along[1]
                if -_BRIMSTONE_HALF <= reach <= length + _BRIMSTONE_HALF:
                    return False
            start_d = _brimstone_line_distance(frame, position)
            if _brimstone_line_distance(frame, end) <= start_d + 1:
                return False
            # Not only the end: near the tip a step can close in before it
            # moves away. Distance to a segment is convex along a straight
            # step, so the first half unit settles it; the samples are a check.
            span = math.dist(position, end)
            portions = [min(1.0, 0.5 / span)] if span else []
            samples = max(1, math.ceil(span / _SIDE_BEAM_SAMPLE))
            portions.extend(step / samples for step in range(1, samples))
            for portion in portions:
                point = (position[0] + (end[0] - position[0]) * portion,
                         position[1] + (end[1] - position[1]) * portion)
                if _brimstone_line_distance(frame, point) < start_d - 1e-6:
                    return False
            return True

        def crosses(move):
            """From outside, any contact along the step. From on it, a sweep that
            does not move outward from every beam it starts in, or touches another."""
            end = self._brimstone_end(position, move, stride)
            if not hits(position):
                return _path_hits(hits, position, end)
            if not move:
                return True
            for frame in frames:
                if _brimstone_hits(frame, position):
                    if not outward(frame, end):
                        return True
                elif _path_hits(lambda point, frame=frame: _brimstone_hits(frame, point), position, end):
                    return True
            return False

        # The incoming walk has passed the lava guard. When it starts in lava,
        # no replacement may stay submerged longer, or reach another pool.
        # The limit holds even when that walk itself touches a second pool
        # beyond the guard's check: its total submerged fraction is the bar.
        lava_limit = None
        if move:
            starts_in, exposure, _pools = self._brimstone_lava(
                position, self._brimstone_end(position, move, stride))
            if starts_in:
                lava_limit = exposure

        def wide_enough(step):
            _, grid, (aligned, mirror) = self._combat_approach.terrain_view(obs)
            return not aligned or grid.terrain_step_clear(
                planner.transform(position, mirror),
                planner.transform(self._brimstone_end(position, step, stride), mirror), include_lava=False)

        def step_clear(step):
            # Once walks have failed here, neither the failed ones nor those the map gives too
            # little room for his width (live164: 15 s up against a wall, in the beam).
            if self._stall_origin is not None and (step in self._stall_headings or not wide_enough(step)):
                return False
            return self._brimstone_step_clear(obs, position, step, stride, fuses, lava_limit=lava_limit)

        def action_clear():
            return self._brimstone_step_clear(obs, position, move, stride, fuses, vetted=True)

        if not hits(position) and not crosses(move):
            return action
        if not hits(position):
            # Off the estimate. Do not walk across it. A stationary swing still lands.
            if button == ATTACK:
                return 0, ATTACK, aim
            safe = [sector + 1 for sector in range(AIM_SECTORS)
                    if not crosses(sector + 1)
                    and step_clear(sector + 1)]
            if move in safe:
                return action
            if not safe:
                if button != DASH and action_clear():
                    return action
                return 0, IDLE, aim
            best = max(safe, key=lambda step: math.cos((step - 1 - (move - 1)) * SECTOR_ANGLE) if move else -1)
            self._brimstone_escape = True
            self.reflex_movement = True
            return best, IDLE, aim

        # On the estimate, or it reaches the body during the swing.
        touching = min(frames, key=lambda frame: _brimstone_line_distance(frame, position))
        origin, _, side, _, _, ident = touching
        dx, dy = position[0] - origin[0], position[1] - origin[1]
        lateral = dx * side[0] + dy * side[1]
        committed = self._brim_side.get(ident)
        if committed not in (1, -1):
            committed = 1 if lateral >= 0 else -1

        def order_for(sign):
            base = aim_sector(math.atan2(-(side[1] * sign), side[0] * sign))
            return [(base + turn) % AIM_SECTORS for turn in (0, 1, -1, 2, -2, 3, -3, 4)]

        def clear_steps(sign):
            found = []
            for sector in order_for(sign):
                step = sector + 1
                if step_clear(step):
                    found.append(sector)
            return found

        def rank(sector, sign):
            point = self._brimstone_end(position, sector + 1, stride)
            offset = (point[0] - origin[0]) * side[0] + (point[1] - origin[1]) * side[1]
            crossed = crosses(sector + 1)
            return (0 if not crossed else 1, -sign * offset, sector)

        pool = [sector for sector in clear_steps(committed) if not crosses(sector + 1)]
        if not pool:
            committed = -committed
            pool = [sector for sector in clear_steps(committed) if not crosses(sector + 1)]
        if not pool:
            # No step leaves the beam without entering a hazard. Keep a
            # non-dash exit that is itself clear, including one that starts
            # in lava and is already walking out.
            if button != DASH and action_clear():
                # Where walks have failed, a cast or a special would only hold him in it longer.
                return (move, IDLE, aim) if self._stall_origin is not None and button in (CAST, SPECIAL) else action
            return 0, IDLE, aim
        chosen = min(pool, key=lambda sector: rank(sector, committed))
        point = self._brimstone_end(position, chosen + 1, stride)
        gained = ((point[0] - origin[0]) * side[0] + (point[1] - origin[1]) * side[1]) - lateral
        if committed * gained < 1:
            other = [sector for sector in clear_steps(-committed) if not crosses(sector + 1)]
            if other:
                committed = -committed
                pool = other
                chosen = min(pool, key=lambda sector: rank(sector, committed))
        self._brim_side[ident] = committed
        self._brimstone_escape = True
        self.reflex_movement = True
        return chosen + 1, IDLE, aim

    def _watch_assassin(self, obs, position):
        if (position is None or not obs["room"].get("combat") or obs.get("screens")
                or obs.get("loading") or obs.get("screen") not in (None, "InGameUI")):
            self._assassin_tells.reset()
            return
        sight = None
        for enemy in obs.get("enemies") or ():
            if enemy.get("name") != assassin.ENEMY or enemy.get("lastSeen"):
                continue
            place = unit_position(enemy)
            if self._cue_view.drawn(place):
                sight = enemy.get("id"), place, enemy.get("firedAgo")
                break
        self._assassin_tells.observe(self._game_now, sight, position,
                                    lambda place: self._cue_view.drawn(place, before=True))

    def _answer_assassin(self, obs, position, fuses, ranged):
        tell = self._assassin_tells
        age = tell.age(self._game_now)
        if age is None or position is None:
            return None
        _, centre, _ = tell.last
        aim = aim_sector(math.atan2(position[1] - centre[1], centre[0] - position[0]))
        away = position[0] - centre[0], position[1] - centre[1]

        def outward(move):
            dx, dy = combat_direction(move - 1)
            return dx * away[0] + dy * away[1]

        if tell.dashed:
            return 0, IDLE, aim  # leave the dash protected until the blade passes
        if (assassin.DASH_AFTER <= age <= assassin.DASH_UNTIL
                and self._protective_dash_ready and self._previous_button != DASH):
            # Stay near enough to punish the long recovery. The shared
            # guards can reject either flank or send him farther out.
            short = self.config.dash_distance * _LANDING_FRACTIONS[0]

            def flank(move):
                distance = math.dist(centre, LavaView.end(position, move, short))
                return (max(0, assassin.CLEAR_LANDING - distance), distance, move != self._previous_move)

            dash = self._safe_dash(obs, position, flank, allowed=lambda move: (
                outward(move) >= -1e-6
                and self._heading_clear(obs, position, move, short, fuses, (), ranged)))
            if dash:
                tell.dashed = True
                return dash, DASH, aim
        # Let the sword go and open a little distance before the dash. The
        # same walk is the fallback when the dash or its landing is blocked.
        for move in sorted(range(1, AIM_SECTORS + 1), key=outward, reverse=True):
            if (outward(move) > 0 and move not in self._failed_moves
                    and not self._enters_shot(position, move)
                    and self._heading_clear(obs, position, move, COMBAT_GUARD_STEP, fuses, (), ranged)
                    and self._dash_clears_pits(obs, position, move, reach=COMBAT_GUARD_STEP)):
                return move, IDLE, aim
        return 0, IDLE, aim

    def _cross_assassin_darts(self, obs, position, fuses, ranged, preferred):
        tell = self._assassin_tells
        volley = tell.volley
        if position is None or volley is None:
            return None
        _, centre, _ = tell.last
        if not volley.active(self._game_now, math.dist(position, centre)):
            return None
        aim = aim_sector(math.atan2(position[1] - centre[1], centre[0] - position[0]))
        if volley.fired is None and self._game_now - volley.began < assassin.DART_WALK_AFTER:
            move, button, _ = preferred
            if button == DASH:
                return None
            return move, IDLE, aim  # keep closing and leave the cast button up
        sx, sy = volley.across
        if volley.firing_look is not None and volley.side:
            x, y = volley.firing_look
            clearance = volley.side * ((position[0] - x) * sx + (position[1] - y) * sy)
            move, button, _ = preferred
            reach = self.config.dash_distance * _LANDING_FRACTIONS[-1] if button == DASH else COMBAT_GUARD_STEP
            if move:
                dx, dy = combat_direction(move - 1)
                clearance += min(0, volley.side * (dx * sx + dy * sy) * reach)
            if clearance >= assassin.DART_CROSSING:
                return None  # the ordinary approach or swing keeps the cleared side
        choices = []
        for move in range(1, AIM_SECTORS + 1):
            dx, dy = combat_direction(move - 1)
            across = dx * sx + dy * sy
            side = 1 if across > 0 else -1
            if abs(across) < 0.50 or (volley.side and side != volley.side):
                continue
            end = LavaView.end(position, move, COMBAT_GUARD_STEP)
            choices.append((math.dist(end, centre), move != self._previous_move, move, side))
        for _, _, move, side in sorted(choices):
            if (move not in self._failed_moves and not self._enters_shot(position, move)
                    and self._heading_clear(obs, position, move, COMBAT_GUARD_STEP, fuses, (), ranged)
                    and self._dash_clears_pits(obs, position, move, reach=COMBAT_GUARD_STEP)):
                volley.side = side
                return move, IDLE, aim
        return None

    def _choose(
        self, obs: dict, hero: dict, hud: dict, position: tuple[float, float] | None,
    ) -> tuple[int, int, int]:
        self._stone_target = self._stone_context = None
        facing = math.radians(hero.get("angle") or 0.0)
        hazards = nearest_units(hero, [*obs.get("traps", []), *obs.get("breakables", [])])
        targets = nearest_units(hero, [enemy for enemy in obs.get("enemies", [])
                                       if hazard_class(enemy) is None])
        goals = _stadium_goals(self._frame_room[0], _hydra_goals(targets))
        adjacent = self._adjacent_target(obs, position, goals)
        fuses = _fuse_rows(hazards)
        self._see_mines(_room_visit(obs), hazards)  # before any reflex returns

        if self._beam_fire_cues:
            active_cues = {}
            for _, _, _, enemy in targets:
                key = (enemy.get("id"), enemy.get("name"))
                cue = self._beam_fire_cues.get(key)
                if cue is not None and recent_beam_fire(enemy) and cue.age <= enemy["beamFiredAgo"]:
                    cue.age = enemy["beamFiredAgo"]
                    active_cues[key] = cue
            self._beam_fire_cues = active_cues

        chariots = []
        if position is not None and self._exalted_here():
            chariots = self._chariot_pursuit(targets)

        if self._in_styx():
            self._note_pools(obs)
        ranged, release_dash = self._ranged_threats(position, facing, targets)
        meg_lanes, meg_dash = self._meg_lanes(obs, targets, position)
        ranged.extend(meg_lanes)
        release_dash |= meg_dash
        lout_lanes, lout_dash = self._lout_lanes(targets, position)
        self._lout_near = bool(lout_lanes)
        ranged.extend(lout_lanes)
        release_dash |= lout_dash
        blade_zones, blade_dash = self._blade_zones(targets, position)
        ranged.extend(blade_zones)
        release_dash |= blade_dash
        alecto_threats, alecto_dash = self._alecto_threats(obs, targets, position)
        ranged.extend(alecto_threats)
        release_dash |= alecto_dash
        tisiphone_threats, tisiphone_dash = self._tisiphone_threats(obs, targets, position)
        ranged.extend(tisiphone_threats)
        release_dash |= tisiphone_dash
        lightning_threats, lightning_dash = self._lightning_threats(obs, position)
        ranged.extend(lightning_threats)
        release_dash |= lightning_dash
        self._pellets, self._pellet_lanes = [], []
        self._asphodel_zones, asphodel_dash = self._asphodel_threats(position, obs, targets)
        ranged.extend(self._asphodel_zones)
        release_dash |= asphodel_dash
        if (self._frame_room[0] or "").startswith("B_Boss"):
            self._hydra_waves = roar_waves.follow(self._hydra_waves, obs.get("shots"), self._game_now,
                                                  self._hydra_waves_gone)
        hydra_threats, hydra_dash = self._hydra_threats(position, targets)
        self._see_hydra_darts(obs)
        ranged.extend(hydra_threats)
        release_dash |= hydra_dash
        stadium_threats, stadium_dash, walk_spear = self._stadium_threats(obs, position, targets)
        ranged.extend(stadium_threats)
        release_dash |= stadium_dash
        styx_zones, self._styx_due = self._styx_threats(obs, position)
        # From here on every dodge walks instead, whichever rule it comes from.
        self._dash_kept = (not self._styx_due and self._hades_first()
                           and any((row[3].get("name") or "").endswith("SuperElite") for row in targets))
        ranged.extend(styx_zones)
        release_dash |= self._styx_due
        puddles, puddle_dash = self._puddle_zones(obs, hero, position)
        ranged.extend(puddles)
        release_dash |= puddle_dash
        self._shot_zones, self._in_shot_lane, shot_dash = self._shot_threats(obs, position)
        # The burning at the screen's edge lingers after he has left the lava.
        burning = hero.get("lava") and not self._lava_bank_exit and self._lava_exit_heading is None
        in_lava = position is not None and (bool(burning) or self._lava_view is not None
                                            and bool(self._lava_view.intervals(position, position)))
        raker_zones, raker_dash = self._raker_zones(
            targets, position, in_lava=in_lava, pressed=self._in_shot_lane or position is not None
            and any(zone.clearance(position, position) < 1 for zone in ranged))
        ranged.extend(raker_zones)
        release_dash |= raker_dash
        shield_spins, shield_due, shield_last, shield_first, shield_swing_late = self._shield_spin_zones(targets, position)
        self._collect_pellets(obs, position)
        self._observe_waves(obs, targets)
        self._observe_drawn_waves(obs, position)
        # For checks of single steps. `ranged` stays without the shots: that it
        # holds anything at all changes decisions, also ones no shot can touch.
        self._lava_ranged = drawn = [*ranged, *self._shot_zones]

        def evade(threats, release_dash, action=None, *, rage_spokes=None, replan=False, **options):
            """`_evade_ranged`, with the drawn shots only if they matter: the
            hero is in a lane, or the action or what replaces it enters one."""
            def run(threats, release_dash, **more):
                return self._evade_ranged(threats, obs, position, facing, targets, hazards, fuses, release_dash,
                                          action, **options, **more)

            found = None
            if not self._in_shot_lane and (action is None or not self._enters_shot(position, *action[:2])):
                found = run(threats, release_dash, rage_spokes=rage_spokes, replan=replan)
                if found is None or not self._enters_shot(position, *found[:2]):
                    return found
            planned = run([*threats, *self._shot_zones], release_dash or shot_dash, rage_spokes=rage_spokes,
                          replan=replan or found is not None)
            if planned is None and not options.get("emergency"):
                return found
            return planned  # in an emergency, None keeps the caller's own escape

        def check_reflex(action, *, emergency=False, source=None, escape_zone=None, inset_preference=True,
                         threats=None):
            return evade(ranged if threats is None else threats, False, action, reflex=True, emergency=emergency,
                         source=source, escape_zone=escape_zone, inset_preference=inset_preference)

        def lightning_reflex_dash(action, source):
            """A reflex that walks (or holds) inside a drawn circle that will
            strike before the walk leaves it becomes a dash (reviews of
            375cfac and fc52acb). Headings: the reflex's own, then the others
            in order of how far they turn from it. Every heading, the reflex's
            own included, must point more than 45 degrees off the reflex's
            source and keep every landing clear of its escape zone, as the
            reflex check requires of its own alternatives. Every landing
            (0.75, 1.0 and 1.3 of the dash) must clear every drawn circle,
            and the dash must pass the shared reflex guards (terrain, traps,
            no landing in a zone the hero is clear of, the off-screen inset).
            A dash whose whole landing range stays inside the inset is
            preferred to one that keeps only 0.75 and 1.0 inside it. If no
            heading passes, the reflex stands."""
            move, button, reflex_aim = action
            if (button == DASH or not self._protective_dash_ready or self._previous_button == DASH
                    or not self._lightning_walk_misses(position, move)):
                return action
            late = [zone for zone, _ in self._lightning_urgent]
            # Holding still has no heading: take the quickest way out.
            reference = move or min(range(1, AIM_SECTORS + 1), key=lambda choice: max(
                _lightning_exit_seconds(zone, position, choice) for zone in late))
            origin = unit_position(source[3])
            passing = []
            for offset in (0, 1, -1, 2, -2, 3, -3, 4):
                choice = (reference - 1 + offset) % AIM_SECTORS + 1
                dx, dy = combat_direction(choice - 1)
                ends = [(position[0] + dx * self.config.dash_distance * fraction,
                         position[1] + dy * self.config.dash_distance * fraction) for fraction in _LANDING_FRACTIONS]
                if any(zone.clearance(end, end) < 1 for zone in self._lightning_zones for end in ends):
                    continue
                if origin is not None:
                    sx, sy = origin[0] - position[0], origin[1] - position[1]
                    if (sx or sy) and sx * dx + sy * dy >= math.hypot(sx, sy) * (math.sqrt(0.5) - 1e-9):
                        continue
                if self._stall_windup is not None and any(
                        self._stall_windup.clearance(end, end) < 1 for end in ends):
                    continue
                dash = choice, DASH, reflex_aim
                # None: the reflex guards accept this dash as it is. This
                # search ranks the inset itself, so the guard must not.
                if check_reflex(dash, source=origin, escape_zone=self._stall_windup,
                                inset_preference=False) is not None:
                    continue
                passing.append((self._lightning_overshoot_key(position, choice), -abs(offset), dash))
            if passing:
                # Inside the inset first, then the overshoot farthest from the
                # drawn circles, then the smallest turn from the reflex.
                self.reflex_movement = True
                return max(passing, key=lambda row: row[:2])[2]
            return action

        view = self._lava_view
        mapped_lava = view is not None and view.grid is not None and bool(view.grid.lava_ids)
        on_pool = bool(view and view.magma and position is not None
                       and view.intervals(position, position, magma_only=True))
        on_visible_lava = ((on_pool or mapped_lava or bool(hero.get("lava"))) and view is not None
                           and bool(view.intervals(position, position)))
        if view is not None and (self._frame_room[0] or "").startswith(_ASPHODEL_SKIRMISHES):
            vignette = bool(hero.get("lava"))
            # Refresh the last mapped contact until back on dry ground. Off
            # the map only the onset is local evidence: the vignette lingers.
            if on_pool:
                self._recent_lava_contact = None  # the ellipse replaces the contact estimate
            elif on_visible_lava or (vignette and not self._lava_vignette and not self._lava_exit_heading):
                self._recent_lava_contact = position, self._game_now + _LAVA_CONTACT_SECONDS, on_visible_lava
            self._lava_vignette = vignette
        was_on_mapped_lava = self._lava_exit_heading is not None
        just_left_pool = was_on_mapped_lava and self._magma_exit and not on_pool
        if on_visible_lava:
            choices = view.escapes(position, COMBAT_GUARD_STEP, zones=lava_escape_zones(obs))
            if on_pool and self._magma_crossing and not view.intervals(
                    position, position, include_magma=False):
                # Recheck the committed crossing at this pose. A new shot
                # or an approaching bank can make a different exit safer.
                guard = max(COMBAT_GUARD_STEP, _HERO_SPEED * self._decision_seconds
                            + COMBAT_GUARD_STEP - _RANGED_WALK_STRIDE)
                avoided = [zone for zone in drawn if not zone.walkable(position)]

                def shot_clear(end):
                    return all(zone.clearance(position, end) >= min(1.0, zone.clearance(position, position))
                               for zone in avoided)

                def clear_exits():
                    return [(distance, move) for distance, move in choices
                            if shot_clear(view.end(position, move, min(distance + 5, COMBAT_GUARD_STEP)))
                            and self._wave_walk_clear(position, move)]

                unshot = clear_exits()
                if not unshot and self._in_shot_lane:
                    # In two lanes at once every step leaves one and nears the
                    # other. Waiting there would cost the shot and the lava.
                    avoided = [zone for zone in ranged if not zone.walkable(position)]
                    unshot = clear_exits()
                if choices and not unshot:
                    # Every way out crosses a shot. It passes sooner than the pool ends.
                    self._leaving_lava = self.reflex_movement = True
                    return 0, IDLE, aim_sector(facing)
                checked = []
                for distance, move in unshot:
                    end = view.end(position, move, guard)
                    if (view.terrain_clear(position, end)
                            and not view.intervals(position, end, include_magma=False) and shot_clear(end)):
                        checked.append((distance, move))
                # `escapes` has checked each exit itself. A bank further on
                # is no reason to stay in the pool and burn.
                choices = checked or unshot

            if not on_pool:
                # A heading he could not move on is no way out, whatever the map says, and no
                # blast is worth a walk across the whole lava (418).
                self._observe_lava_exit(hero, position)
                choices = [choice for choice in choices if choice[1] not in self._lava_shut] or choices
                shortest = min((distance for distance, _ in choices), default=0.0)
                choices = [choice for choice in choices if choice[0] <= shortest + _LAVA_EXIT_SLACK]

            def ranked(choice):
                distance, move = choice
                end = view.end(position, move, min(distance + 5, COMBAT_GUARD_STEP))
                def clearance(zone):
                    initial = zone.clearance(position, position)
                    sweep = zone.clearance(position, end)
                    return min(1.0, zone.clearance(end, end) if initial < 1 and sweep >= initial else sweep)

                safety = tuple(sorted(clearance(zone) for zone in drawn))
                if on_pool:
                    across = move == self._magma_crossing and not view.intervals(
                        position, view.end(position, move, distance + 5), include_magma=False)
                    return safety, across, -distance
                return safety, move == self._lava_exit_heading, -distance

            if choices:
                distance, move = max(choices, key=ranked)
                self._lava_exit_heading = move
                self._magma_exit = on_pool
                self._on_lava, self._lava_escape = True, None
                self._leaving_lava = self.reflex_movement = True
                button = IDLE
                reach = self.config.dash_distance * _LANDING_FRACTIONS[-1]
                end = view.end(position, move, reach)
                if (not on_pool and _RANGED_WALK_STRIDE / 2 < distance < self.config.dash_distance * _LANDING_FRACTIONS[0]
                        and self._protective_dash_ready and self._previous_button != DASH
                        and view.dash_clear(position, move, self.config.dash_distance)
                        and planner.RoomGrid.zones_clear(position, end, lava_escape_zones(obs),
                                                        escape=True, tight=True)
                        and all(zone.clearance(position, end) >= 1 for zone in drawn)):
                    button = DASH
                return move, button, aim_sector(facing)
        else:
            self._lava_exit_heading = None
            self._lava_shut.clear()
            self._lava_still = 0
            self._magma_crossing = 0
            if not hero.get("lava"):
                self._magma_exit = False

        if not hero.get("lava") or (not mapped_lava and not self._magma_exit) or on_visible_lava:
            self._lava_bank_exit = False
        elif was_on_mapped_lava:
            self._lava_bank_exit = True
        unmapped_lava = mapped_lava and hero.get("lava") and not on_visible_lava and not self._lava_bank_exit
        if not hero.get("lava"):
            self._burn_origin, self._burn_escaped = None, False
        elif position is not None:
            burned = False
            if self._damage_steps == self.config.recent_damage_steps and not just_left_pool:
                attacked = any(row[0] <= _BURN_ATTACKER_RANGE
                               and 0 <= (row[3].get("firedAgo") if row[3].get("firedAgo") is not None else -1)
                               <= _ADJACENT_FIRE_WINDOW for row in targets)
                burned = not attacked or self._game_now - self._burn_loss_at <= _BURN_TICK_GAP
                self._burn_loss_at = self._game_now
            if burned and self._magma_exit:
                self._magma_exit = self._lava_bank_exit = False
                unmapped_lava = mapped_lava and not on_visible_lava
            if self._burn_origin is None or burned:
                self._burn_origin, self._burn_escaped = position, False
                if burned and (self._frame_room[0] or "").startswith(_ASPHODEL_SKIRMISHES):
                    # The vignette's onset was an older burn: keep off this one.
                    self._recent_lava_contact = position, self._game_now + _LAVA_CONTACT_SECONDS, on_visible_lava
            self._burn_escaped |= math.dist(position, self._burn_origin) >= _UNMAPPED_LAVA_ESCAPE
            unmapped_lava = unmapped_lava and not self._burn_escaped
        if not unmapped_lava:
            self._unmapped_lava_heading = None

        # The vignette can linger after leaving a tile. On an aligned map,
        # prefer the footprint, while retaining the emergency entry-side
        # fallback when an exit cannot be resolved or the map is unavailable.
        lava = (bool(hero.get("lava")) and not mapped_lava and not self._lava_bank_exit) or on_visible_lava
        if lava and not self._on_lava:
            # Backtrack the path into the lava when the existing rows do not
            # tell us where the lava edge lies.
            move = _away(aim_sector(facing))
            if position is not None and self._previous_position is not None and position != self._previous_position:
                px, py = self._previous_position
                move = aim_sector(math.atan2(position[1] - py, px - position[0])) + 1
            self._lava_escape = move
        self._on_lava = lava
        if not lava:
            self._lava_escape = None
        if self._lava_escape is not None:
            self._emergency_move = True
            move = self._lava_escape
            if self._previous_button != DASH:
                self._lava_escape = None
            self.reflex_movement = True
            dodge = move, DASH, aim_sector(facing)
            source = next((unit_position(row[3]) for row in targets
                           if not row[3].get("lastSeen")
                           and not self._cue_view.off_screen(row[3].get("id"))), None)
            checked = check_reflex(dodge, emergency=True, source=source)
            unsafe_mapped_dash = (mapped_lava and on_visible_lava
                                  and not view.dash_clear(position, move, self.config.dash_distance))
            if checked is None and (unsafe_mapped_dash or not self._dash_clears_pits(obs, position, move)):
                # The emergency keeps the backtrack, but never into a mapped
                # pit: walk it if that is clear, else the nearest clear heading,
                # else hold (reviews of 9c88ed2 and 2be8ac7).
                stride = COMBAT_GUARD_STEP
                turns = [(move - 1 + turn) % AIM_SECTORS + 1 for turn in (0, 1, -1, 2, -2, 3, -3, 4)]
                pit_clear = [choice for choice in turns
                             if self._dash_clears_pits(obs, position, choice, reach=stride)]
                # Prefer a heading that also clears mapped walls (review of 06b9254).
                for choice in pit_clear:
                    if self._walk_clears_walls(obs, position, choice, stride):
                        return choice, IDLE, aim_sector(facing)
                if pit_clear:
                    return pit_clear[0], IDLE, aim_sector(facing)
                return 0, IDLE, aim_sector(facing)
            return checked or dodge

        for _, dx, dy, unit in () if self._call_protected else fuses:
            if unit.get("fusing") and _in_blast(unit.get("name") or "", dx, dy):
                self.reflex_movement = self._emergency_move = True
                aim = aim_sector(math.atan2(-dy, dx)) if dx or dy else aim_sector(facing)
                away = (aim + _HALF_TURN) % AIM_SECTORS
                # A 300-unit dash at right angles also leaves a 300 blast, so
                # the sideways sectors are fallbacks before a plate landing.
                # Dash out even if no landing is clear: the blast is worse.
                move, _ = self._pick_dash([(away + turn) % AIM_SECTORS for turn in (0, 1, -1, 2, -2)],
                                          _landing_rows(hazards))
                dodge = move, DASH, aim
                source = unit_position(unit)
                radius, y_scale = _blast_shape(unit.get("name") or "")
                blast = _RangedZone(source, radius, y_scale=y_scale)
                return check_reflex(dodge, emergency=True, source=source, escape_zone=blast) or dodge

        if self._call_protected:
            if unmapped_lava:
                escape = self._leave_unmapped_lava(obs, position, facing)
                if escape is not None:
                    self._leaving_lava = self.reflex_movement = True
                    return escape
            self._guard_lava_reentry = not lava
            self._wave_lanes, self._wave_commitment = [], None
            self._alecto_close_escape = self._alecto_saw_cast_fallback = self._tisiphone_exposed = False
            self._track_beam(targets)
            if self._call_frozen:
                self.reflex_movement = True
                return 0, IDLE, aim_sector(facing)  # a press now would be lost, and a dash spent for nothing
            if self._call.trait in _SURGE_SPEED and position is not None:
                return self._surge(obs, position, facing, goals)
            # Theseus' shield stops the sword also now.
            round_him = self._round_the_shield(obs, position, facing, goals, fuses)
            if round_him is not None:
                return round_him
            return self._choose_combat(obs, hero, hud, position, facing, goals, hazards, fuses, lava,
                                       combined=False, adjacent=adjacent, threats=targets)

        if self.config.use_call and position is not None:
            self._call_zones = [zone for zone in (*ranged, *self._shot_zones) if zone.clearance(position, position) < 1]
            self._call_now = bool(release_dash or shot_dash)
            self._call_danger = bool(self._call_now or self._call_zones or chariots)
        elysium = self._elysium_close_escape(
            obs, position, facing, hazards, fuses, targets, chariots, ranged, check_reflex)
        if elysium is not None:
            return elysium

        if chariots:
            ram_threats = ranged + self._chariot_other_windups(targets, facing)

            def check_ram(action, *, source):
                return check_reflex(action, source=source, threats=ram_threats)

            if self._styx_due and self._protective_dash_ready:
                dodge = evade(ram_threats, True)  # Hades' own blow first
                if dodge is not None and dodge[1] == DASH:
                    return dodge
            dodge = self._chariot_escape(obs, position, facing, chariots, hazards, fuses, check_ram)
            self._chariot_move = dodge[0]
            self.reflex_movement = self._emergency_move = self._ranged_walk = True
            return dodge

        bolt = self._elysium_ballista(
            obs, position, facing, hazards, fuses, targets, chariots, ranged, check_reflex)
        if bolt is not None:
            return bolt

        dodge = self._bull_dash(position, targets, ranged, evade)
        if dodge is not None:
            return dodge

        # Poisoned, he walks to the pool and only the dash at the blow itself comes first.
        if position is not None and self._frame_room[0] == tiny_vermin.ROOM and (
                not hero.get("poisoned")
                or self._vermin.ram_due(self._game_now, position, self._decision_seconds)
                or self._vermin.wave_due(self._game_now, position, self._decision_seconds)):
            dodge = self._vermin_escape(obs, position, facing, targets, ranged,
                                        release_dash or shot_dash, evade, check_reflex)
            if dodge is not None and (dodge[1] == DASH or not hero.get("poisoned")):
                return dodge

        previous_dodge = self._dodge_cue, self._whirl_cue, self._sidestep
        # A blow close by that needs the dash, or a spin, comes before a punch far off.
        windup = self._windup_reflex(targets, hazards, facing, position, far_punch=not (release_dash or shield_spins))
        if windup is not None:
            dodge, source = windup
            self._call_danger = True
            if self.config.use_call and position is not None:
                self._call_zones.append(self._windup_escape_zone(source, facing))
            if (self._stall_origin is not None or ranged or self._in_shot_lane
                    or self._enters_shot(position, *dodge[:2])):
                self._stall_windup = self._windup_escape_zone(source, facing)
            checked = check_reflex(dodge, source=unit_position(source[3]), escape_zone=self._stall_windup)
            if checked is None:
                return lightning_reflex_dash(dodge, source)
            if dodge[1] == DASH:
                if checked[1] != DASH:
                    self._dodge_cue, self._whirl_cue, self._sidestep = previous_dodge
                else:
                    if self._dodge_cue is not previous_dodge[0]:
                        self._dodge_cue = (*self._dodge_cue[:2], checked[0])
                    if self._sidestep is not previous_dodge[2]:
                        self._sidestep = (position, checked[0], self._sidestep[2])
            return lightning_reflex_dash(checked, source)
        # Go to a gap only after the existing escape and wind-up reflexes
        # have had their turn. Saw, lunge and lightning zones take priority.
        rage_spokes = None
        if (len(ranged) == len(alecto_threats) == 1 and not self._alecto_close_escape
                and self._game_now < self._alecto_rage_until and self._alecto_release is None):
            rage_spokes = self._alecto_rage_spokes
        # A recent hit alone should not spend the dash on a tracking or
        # already-passed spear. Other exposed hazards keep their normal guard.
        reserve_dash = (walk_spear is not None and not release_dash
                        and walk_spear.clearance(position, position) < 1
                        and all(zone is walk_spear or zone.clearance(position, position) >= 1 for zone in ranged))
        urns = ()
        if (self._frame_room[0] == styx.HADES_ROOM and self._styx.urn_escape
                and not release_dash and not shot_dash and not self._in_shot_lane
                and not shield_due and all(zone.clearance(position, position) >= 1
                                           for zone in (*ranged, *shield_spins))):
            urns = self._styx.urn_escape
        dodge = evade(ranged, release_dash, rage_spokes=rage_spokes, reserve_dash=reserve_dash)
        if dodge is None and urns:
            flags = self.reflex_movement, self._ranged_walk, self._ranged_walk_check, self._gap_veto
            dodge = evade([*ranged, *urns], False, reserve_dash=True, replan=True)
            if dodge is not None and dodge[:2] == (0, IDLE):
                # A blocked urn retreat must not take over the whole attack window.
                self.reflex_movement, self._ranged_walk, self._ranged_walk_check, self._gap_veto = flags
                urns, dodge = (), None
        if dodge is not None:
            dodge = self._alecto_saw_walk(dodge, obs, position, targets, fuses, threats=ranged)
            return self._witch_bolt_step(dodge, obs, position, targets, fuses, dodging=True)
        if shield_spins:
            # Earlier reflexes and released attacks keep their choice. The
            # spin uses the same terrain and landing guards when they clear.
            self._skull_soon |= shield_swing_late
            dodge = evade([*ranged, *shield_spins], shield_due, reserve_dash=not shield_due, replan=True)
            if shield_last and not shield_due and dodge is not None and dodge[:2] == (0, IDLE):
                # He counted on walking out, but a wall is in the way.
                dodge = evade([*ranged, *shield_spins], True, replan=True) or dodge
            if shield_first and (dodge is None or dodge[:2] == (0, IDLE)):
                # No later dash covers this blow, and none of now the next one too.
                dash = evade([*ranged, *(zone for zone in shield_spins if zone.protected)], True, replan=True)
                dodge = dash if dash is not None and dash[1] == DASH else dodge
            if dodge is not None:
                return dodge
        dodge = self._out_of_mines(obs, position, hazards)
        if dodge is not None:
            self.reflex_movement = self._emergency_move = True
            return dodge
        if self._frame_room[0] == assassin.ROOM:
            dodge = self._answer_assassin(obs, position, fuses, drawn)
            if dodge is not None:
                self.reflex_movement = True
                return dodge

        def check_dodge(action):
            """Also not into what only a later step looks at, or none does (reviews of 200).

            In a Wave-Maker's lane no step passes, so the escape from it decides."""
            move, button, _ = action
            if not move:
                return check_reflex(action)
            dash = button == DASH
            stride = max(COMBAT_GUARD_STEP, _HERO_SPEED * self._held_decision_seconds)
            ends = [LavaView.end(position, move, self.config.dash_distance * fraction)
                    for fraction in _LANDING_FRACTIONS] if dash else [
                        LavaView.end(position, move, stride * part) for part in (0.5, 1.0)]
            beams = self.estimate_brimstone(obs, position)
            blocked = (any(lane.clearance(position, ends[-1]) < 1 for lane in self._wave_lanes)
                       or any(_brimstone_hits(beam, end) for beam in beams for end in ends)
                       or not dash and (not _beam_step_clear(position, ends[-1], walkgraph.trap_zones(obs), fuses)
                                        or not _lands_clear(position, ends[-1], _landing_rows(hazards))))
            return action if blocked else check_reflex(action)

        # A Gorgon's shot costs 2 HP and half a second of stone: it waits for the swing or cast below.
        every_dart = self._hydra_drawn
        stoning = any(dart.kind is _GORGON_SHOT for dart in every_dart)
        self._hydra_drawn = [dart for dart in every_dart if dart.kind is not _GORGON_SHOT]
        hold = None
        if (self._hydra_heads or self._hydra_drawn) and position is not None and not unmapped_lava:  # a puddle comes first
            hold = (self._hydra_hug(position, facing, targets, goals, fuses, check_dodge)
                    or self._hydra_dart_dash(obs, position, facing, goals, hazards, check_dodge)
                    or self._hydra_dart_sidestep(obs, position, facing, goals, check_dodge))
        self._hydra_drawn = every_dart
        if hold is not None:
            return hold
        if unmapped_lava:
            # A fuse, wind-up or released projectile can demand another
            # direction while the vignette from temporary magma lingers.
            escape = self._leave_unmapped_lava(obs, position, facing)
            if escape is not None:
                self._leaving_lava = self.reflex_movement = True
                return escape
        strafe = self._strafe_side, self._strafe_steps, self._strafe_move
        preferred = self._stadium_opportunistic_swing(
            obs, position, facing, targets, goals, fuses, ranged)
        if preferred is None:
            preferred = self._round_the_shield(obs, position, facing, goals, fuses)
        if preferred is None and styx_zones:
            preferred = self._round_the_beams(obs, position, facing, styx_zones)
        if preferred is None:
            preferred = self._to_cure_pool(obs, hero, position, facing,
                                           (*ranged, *self._shot_zones, *shield_spins, *urns))
        if preferred is None:
            # A rock's ring matters to a combo only on him or on his way to the enemy.
            ahead = ((position[0] + goals[0][1], position[1] + goals[0][2]) if goals and position is not None
                     else position)
            crowded = self._in_shot_lane or any(
                not isinstance(zone, (_RockZone, _PuddleZone)) or zone.clearance(position, ahead) < 1 for zone in ranged
                # Beside Hades' beams, or before his blow, he fights on.
                if not any(zone is mine and zone.clearance(position, position) >= 1 for mine in styx_zones))
            preferred = self._choose_combat(obs, hero, hud, position, facing, goals, hazards, fuses, lava,
                                            combined=crowded, adjacent=adjacent, threats=targets)
        if self._cast_crossed and preferred[1] == CAST and not self._protective_dash_ready:
            preferred = preferred[0], IDLE, preferred[2]  # nothing would end the cast before the wave is there
        if self._pool_step is not None:
            self._crossing = self.reflex_movement = True  # checked against all of these: no dodge, no sidestep
        elif ranged or self._shot_zones or shield_spins or urns:
            # Together, or the way round the one could lead into the other.
            dodge = evade([*ranged, *shield_spins, *urns], False, preferred, rage_spokes=rage_spokes,
                          replan=bool(shield_spins), reserve_dash=bool(urns))
            if (dodge is not None and dodge[:2] == (0, IDLE) and preferred[0] and preferred[1] == CAST
                    and (obs.get("room") or {}).get("name") in temple.PITS):
                # Only the step of a cast at the other bank is refused: he throws it from where he stands.
                still = 0, CAST, preferred[2]
                if evade([*ranged, *shield_spins, *urns], False, still, rage_spokes=rage_spokes,
                         replan=bool(shield_spins), reserve_dash=bool(urns)) in (None, still):
                    dodge, preferred = None, still
            if dodge is not None and puddles and preferred[0] and dodge[:2] == (0, IDLE):
                dodge = self._beside_puddles(obs, position, facing, targets, goals, fuses, ranged, evade) or dodge
            if dodge is not None:
                self._spawn_walks = None
                self._island_repositioning = False
                self._following_approach = self.approach_pulse = self._strafed = False
                self._strafe_side, self._strafe_steps, self._strafe_move = strafe
                dodge = self._alecto_saw_walk(dodge, obs, position, targets, fuses, threats=ranged)
                return self._witch_bolt_step(dodge, obs, position, targets, fuses, dodging=True)
        if stoning and preferred[1] == IDLE and self._pool_step is None and position is not None and not unmapped_lava:
            # The dash is kept for a touchdown or a wave that is on its way already.
            dodge = (None if self._touchdowns or self._wave_lanes
                     else self._hydra_dart_dash(obs, position, facing, goals, hazards, check_dodge))
            dodge = dodge or self._hydra_dart_sidestep(obs, position, facing, goals, check_dodge)
            if dodge is not None:
                self._guard_lava_reentry = not lava
                self._spawn_walks = None
                self._island_repositioning = False
                self._following_approach = self.approach_pulse = self._strafed = False
                self._strafe_side, self._strafe_steps, self._strafe_move = strafe
                return dodge
        if self._wave_lanes or self._wave_commitment is not None:
            wave_dodge = self._wave_sidestep(obs, position, preferred, drawn, fuses)
            if position is not None and any(
                    lane.clearance(position, LavaView.end(position, heading, COMBAT_GUARD_STEP)) < 1
                    for lane in self._wave_lanes for heading in range(1, AIM_SECTORS + 1)):
                # The lava guard, stall recovery and the wrappers may replace
                # this move, or the ordinary one beside a lane.
                check = self._ranged_walk_check
                self._ranged_walk_check = lambda move: (
                    (check is None or check(move)) and self._wave_walk_clear(position, move))
            if wave_dodge is not None:
                # Take over even when the heading matches the plan: a planned
                # bank pulse would travel 18 units and stay in the lane.
                self._spawn_walks = None
                self._following_approach = self.approach_pulse = self._strafed = False
                self._island_repositioning = False
                self.reflex_movement = self._ranged_walk = True
                self._strafe_side, self._strafe_steps, self._strafe_move = strafe
                return wave_dodge
        if self._frame_room[0] == assassin.ROOM:
            dodge = self._cross_assassin_darts(obs, position, fuses, drawn, preferred)
            if dodge is not None:
                self._following_approach = self.approach_pulse = self._strafed = False
                self._strafe_side, self._strafe_steps, self._strafe_move = strafe
                self.reflex_movement = True
                return dodge
        self._guard_lava_reentry = not lava
        if self._spawner_pursuit is not None and not lava and preferred[1] == IDLE:
            defence = self._spawner_defence(obs, position, facing, targets, fuses, preferred)
            if defence is not None:
                return defence
        action = self._alecto_saw_walk(preferred, obs, position, targets, fuses, takeover=True, threats=ranged)
        # The volley step (145) first, then the beam pass (146), which is final.
        action = self._witch_volley_step(action, obs, position, targets, fuses)
        action = self._witch_bolt_step(action, obs, position, targets, fuses)
        action = self._butterfly_step(action, obs, position, targets, fuses)
        action = self._off_brimstone(obs, position, action, fuses)
        if action == preferred and self._stone_target is not None:
            self._stone_context = targets, fuses, shield_spins
        if action == preferred and action[0] and action[1] == IDLE and not (ranged or shield_spins or self._strafed):
            shown = [row for row in targets
                     if _in_view(hero, _room_visit(obs)[0] or "", row[3], margin=0, view=obs.get("view"))]
            exposed = self._rooting_exposed(obs, hero, position, shown, fuses)
            aim = None if exposed else self._opening_cast_aim(
                obs, hud, position, facing, shown, targets, fuses, action[0])
            if aim is not None:
                self._opening_bearing = self._checked_cast_aim(obs, position, shown[0], targets, fuses, aim)
            self._opening_cast = action, aim, exposed, (_room_visit(obs), shown[0][3].get("id")) if shown else None
        return action

    def _fetch_stone(self, obs, hero, hud, position, action, targets, fuses, shield_spins):
        room = obs.get("room") or {}
        visit = _room_visit(obs)
        ammo = hud.get("castAmmo")
        target = self._stone_target
        if (room.get("combat") is not True or position is None or ammo is None
                or room.get("name") == "C_MiniBoss02" or hero.get("poisoned")
                or self._near_spear_gap(obs, position)
                or target[3].get("lastSeen") or self._cue_view.off_screen(target[3].get("id"))
                # Hades faded, and the wind-ups that a boss's own rule answers only later on
                or self._in_styx() and self._styx.unseen
                or any(row[3].get("boss") and row[3].get("windup") and row[3].get("name") != "Hades"
                       and not (row[3].get("name") or "").startswith("Hydra") and not row[3].get("lastSeen")
                       for row in targets)
                or (room.get("name") == "D_Boss01" and not any(
                    row[3].get("name") == "Hades" and not row[3].get("lastSeen")
                    and not self._cue_view.off_screen(row[3].get("id")) for row in targets))
                or action[1] not in (IDLE, ATTACK, SPECIAL) or self._petrify_press or self._crossing or self._strafed
                or self.reflex_movement and not self._following_approach
                or self._combat_approach.escalation_holding and self._following_approach
                or self._stall_origin is not None or self._sword_chain or self._weave_lock_left
                or self._beam_left or self._brimstones.beams or self._wave_commitment is not None
                or self._fans.fans or self._wrath.live(self._game_now) or self._pest_bombs.live(self._game_now)
                or self._petrify_shots.shots or self._touchdowns or self._ranged_terrain_unknown
                or ((visit[0] or "").startswith("C_") and (
                    self._arrow_lines or self._bow_steps[1] is not None or self._spears
                    or self._theseus_lines(obs, position, 0.0) or self._spear_aimed is not None  # in this order
                    or self._splitter_orbs[1]
                    or any(self._visible_flame_wheel(row[3]) for row in targets)))
                or self._previous_button in (DASH, CAST) or self._dash_rests()):
            return None

        stones = self._stones.visible
        if not stones:
            self._stones.active = None
            return None

        # Use the same terrain and hazard footprints as an approach. A pickup
        # is optional, so require dry ground and a clear line to the stone too.
        _, grid, (aligned, mirror) = self._combat_approach.terrain_view(obs)
        if (visit[0] or "").startswith("B_") and not aligned:
            return None  # the other bank is not distinguishable without its map
        zones, _ = planner.combat_zones(obs)
        zones.extend((*unit_position(row[3]), _CHARIOT_CONTACT if
                      enemy_threat_class(row[3]) == "chariot" else 95.0)
                     for row in targets if not row[3].get("lastSeen")
                     and not self._cue_view.off_screen(row[3].get("id")))
        windups = []
        for row in targets:
            pose = (row[3].get("windup") or {}).get("name")
            if pose and not row[3].get("lastSeen"):
                windups.append(_RangedZone(unit_position(row[3]), _HYDRA_SLAM_CLEARANCE, y_scale=_HYDRA_SLAM_Y_SCALE)
                               if pose == _HYDRA_LUNGE_POSE else
                               _RangedZone(unit_position(row[3]), max(350, _LUNGE_REACH.get(pose, 0))))
        threats = (*self._lava_ranged, *shield_spins, *self._wave_lanes, *windups)

        def clear(end):
            if aligned:
                start, finish = planner.transform(position, mirror), planner.transform(end, mirror)
                if not grid.terrain_step_clear(start, finish) or not gap_step_clear(grid, start, finish):
                    return False
            return (not (self._lava_view and self._lava_view.intervals(position, end))
                    and planner.RoomGrid.zones_clear(position, end, zones, escape=True, tight=True)
                    and _beam_step_clear(position, end, [], fuses)
                    and all(zone.clearance(position, end) >= 1 for zone in threats))

        stride = max(COMBAT_GUARD_STEP, _HERO_SPEED * self._held_decision_seconds)
        prior = self._ranged_walk_check

        def step_clear(move):
            return (move not in self._failed_moves and (prior is None or prior(move))
                    and (self._gap_veto is None or self._gap_veto(move))
                    and self._wave_walk_clear(position, move) and clear(LavaView.end(position, move, stride)))

        def step(point):
            gap = math.dist(position, point)
            # He need not stand on it: many lie at the feet of the enemy they fell from, or against a wall.
            touch = 1 - PICKUP_REACH / max(gap, PICKUP_REACH)
            if not clear(tuple(a + (b - a) * touch for a, b in zip(position, point))):
                return 0
            heading = aim_sector(math.atan2(position[1] - point[1], point[0] - position[0]))
            for turn in (0, 1, -1):
                move = (heading + turn) % AIM_SECTORS + 1
                end = LavaView.end(position, move, stride)
                if ((_point_segment_distance(point, position, end) <= PICKUP_REACH
                     or math.dist(point, end) < gap - 1)
                        and step_clear(move)):
                    return move
            return 0

        in_reach = target[0] <= self.config.attack_range and self._adjacent_attack_clear(obs, position, target)
        budget = detour_budget(hud.get("traits"), ammo, _HERO_SPEED, all_on_floor=self._stones.all_on_floor)
        if in_reach and not budget:
            return None
        move = self._stones.choose(self._game_now, position, stones, unit_position(target[3]),
                                   in_reach, budget, step)
        if not move:
            return None
        self._following_approach = self.approach_pulse = self.reflex_movement = False
        self._sword_opening = None
        self._ranged_walk_check = step_clear
        return move, IDLE, action[2]

    def _crystal_in_reach(self, obs, position, targets, enemies, target):
        """Among nothing but Snakestones he goes for one the sword gets to from his floor,
        not for a nearer one out over a pit (handoff 380)."""
        if (len(enemies) < 2 or position is None or not self._in_styx()
                or (obs.get("room") or {}).get("name") in temple.PITS
                or any(row[3].get("name") not in snakestones.SIDES for row in enemies)):
            self._far_crystals.chosen = None
            return target
        visit, grid, (aligned, mirror) = self._combat_approach.terrain_view(obs)
        if not aligned:
            return target
        chosen = self._far_crystals.goal(
            visit, grid, planner.transform(position, mirror),
            {row[3].get("id"): planner.transform(unit_position(row[3]), mirror) for row in enemies}, target[3].get("id"))
        return next((row for row in targets if row[3].get("id") == chosen), target)

    def _to_far_crystals(self, obs, hud, position, enemies, facing, fuses, aim):
        """Against Snakestones out over a pit, beyond his sword (handoff 380): a throw where the
        line is clear, the walk to such a place, to a stone or out of the beams. None in any other fight."""
        ammo = hud.get("castAmmo")
        room = obs.get("room") or {}
        if (room.get("combat") is not True or position is None or ammo is None
                or room.get("name") in temple.PITS  # there he dashes over to them (261)
                or not self._stones.most_held or enemies[0][0] <= self.config.attack_range
                or any(row[3].get("name") not in snakestones.SIDES for row in enemies)):
            return None
        visit, grid, (aligned, mirror) = self._combat_approach.terrain_view(obs)
        if not aligned:
            return None
        here = planner.transform(position, mirror)
        places = [planner.transform(unit_position(row[3]), mirror) for row in enemies]
        if not self._far_crystals.out_of_reach(visit, grid, here, [(row[3], at) for row, at in zip(enemies, places)]):
            return None
        return self._far_work(obs, ammo, position, grid, mirror, enemies, places, enemies, facing, fuses, aim)

    def _past_the_floor(self, obs, hud, position, targets, enemies, target, facing, fuses):
        """(target, what to do about it or None) where `target` is a Brimstone that no place on his
        floor lets him swing at (handoff 404): behind a rail he walked up and down under its beam
        for four minutes. With a stone he goes to where a throw gets there. Without one, or without
        such a place, another enemy has its turn, and if there is none he fetches a stone or hides.
        Asked only where nothing else comes first: a way not taken would count as one that got him no nearer."""
        room = obs.get("room") or {}
        if (target[3].get("name") not in _BRIMSTONES or room.get("combat") is not True or position is None
                or hud.get("castAmmo") is None or room.get("name") in temple.PITS or self._stall_origin is not None
                or self._damage_steps or recent_beam_fire(target[3])
                or target[0] <= self.config.attack_range and self._adjacent_attack_clear(obs, position, target)):
            return target, None
        visit, grid, (aligned, mirror) = self._combat_approach.terrain_view(obs)
        if not aligned:
            return target, None
        here = planner.transform(position, mirror)
        aim = aim_sector(_bearing(target, facing))

        def off(row):
            return (row[3].get("name") in _BRIMSTONES and self._far_crystals.off_floor(
                visit, grid, here, row[3].get("id"), planner.transform(unit_position(row[3]), mirror)))

        if not off(target):  # the ordinary approach looks only for places nearer than he can swing from
            zones = self._floor_hazards(obs)
            found = self._far_crystals.to_swing(self._game_now, here, planner.transform(unit_position(target[3]), mirror),
                                                planner.transform_zones(zones, mirror))
            return target, self._far_step(position, grid, mirror, found[1], zones, fuses, aim) if found and found[1] else None
        others = [row for row in targets if row is not target and not off(row)]
        rows = [row for row in targets if row not in others]
        ammo = hud["castAmmo"]
        if ammo or len(rows) == len(enemies):
            places = [planner.transform(unit_position(row[3]), mirror) for row in rows]
            found = self._far_work(obs, ammo, position, grid, mirror, rows, places, enemies, facing, fuses, aim)
            if found is not None:
                return target, found
        return (min(others, key=_target_priority) if others else target), None

    def _far_work(self, obs, ammo, position, grid, mirror, rows, places, enemies, facing, fuses, aim):
        """A throw at one of `rows`, crystals out of the sword's reach at `places` on the map,
        or the walk to where one gets there, to a stone or out of the beams."""
        here = planner.transform(position, mirror)
        for row, place in sorted(zip(rows, places), key=lambda pair: (pair[0][3].get("hpFrac") or 1.0, pair[0][0])):
            sector = aim_sector(_bearing(row, facing))
            if (ammo and self.config.cast_min < row[0] <= self._cast_reach and not row[3].get("invulnerable")
                    and not row[3].get("lastSeen") and not self._cue_view.off_screen(row[3].get("id"))
                    and grid.attack_clear(here, place)
                    and _safe_to_fire(fuses, enemies, sector, line_range=self._cast_reach)):
                return self._cast_action(obs, position, row, enemies, fuses, 0, sector)
        zones = self._floor_hazards(obs)
        found = self._far_crystals.way(
            self._game_now, here, places, ammo,
            [(planner.transform(point, mirror), _FLOOR_LIFETIME - (self._game_now - born))
             for point, born in self._stones.floor.values()],
            (self.config.cast_min, self._cast_reach), planner.transform_zones(zones, mirror))
        if found is None:
            return None
        if found[0] == "hide":
            self._last_seen.wait(far_crystals.WAIT)
        return self._far_step(position, grid, mirror, found[1], zones, fuses, aim) if found[1] else (0, IDLE, aim)

    def _to_crystal_in_reach(self, obs, position, target, can_cast, fuses, aim):
        """The walk to the crystal `_crystal_in_reach` chose, where the approach knows no way (handoff 380)."""
        if target[3].get("id") != self._far_crystals.chosen or position is None:
            return None
        visit, grid, (aligned, mirror) = self._combat_approach.terrain_view(obs)
        if not aligned or (target[0] <= self.config.attack_range or can_cast) and self._adjacent_attack_clear(
                obs, position, target):
            return None
        zones = self._floor_hazards(obs)
        found = self._far_crystals.swing(
            self._game_now, planner.transform(position, mirror), target[3].get("id"),
            planner.transform(unit_position(target[3]), mirror), planner.transform_zones(zones, mirror))
        return self._far_step(position, grid, mirror, found[1], zones, fuses, aim) if found and found[1] else None

    def _floor_hazards(self, obs):
        """What the walks to and from far crystals lead round: traps, fuses and the poison he knows of."""
        zones, _ = planner.combat_zones(obs)
        return [*zones, *((*place, clear, scale) for place, clear, scale in self._lying_poison())]

    def _far_step(self, position, grid, mirror, way, zones, fuses, aim):
        """The next step along a way of `FarCrystals`, None if none is clear."""
        here = planner.transform(position, mirror)
        stride = max(COMBAT_GUARD_STEP, _HERO_SPEED * self._held_decision_seconds)

        def step_clear(move, length=stride):
            end = LavaView.end(position, move, length)
            finish = planner.transform(end, mirror)
            return (move not in self._failed_moves and (self._gap_veto is None or self._gap_veto(move))
                    and grid.terrain_step_clear(here, finish) and gap_step_clear(grid, here, finish)
                    and planner.RoomGrid.zones_clear(position, end, zones, escape=True, tight=True)
                    and _beam_step_clear(position, end, [], fuses))

        ahead = next((point for point in reversed(way[:_FAR_AHEAD]) if grid.terrain_step_clear(here, point)), way[0])
        ahead = planner.transform(ahead, mirror)
        gap = math.dist(position, ahead)
        for length in (stride, pits.STEP):  # near a corner only the step he really takes is free
            moves = [(math.dist(LavaView.end(position, move, min(length, gap)), ahead), move)
                     for move in range(1, AIM_SECTORS + 1)]
            move = next((move for left, move in sorted(moves) if left < gap - 1 and step_clear(move, length)), 0)
            if move:
                self._far_move = move
                self._ranged_walk_check = lambda move: step_clear(move, length)
                return move, IDLE, aim
        return None

    def _opening_cast_aim(self, obs, hud, position, facing, shown, targets, fuses, move):
        """The aim of a cast at the nearest enemy on screen, if that is a
        Bomber or a Brimstone in range with a clear line to it, the walk
        `move` leads to it, and it has had no stone lately."""
        if (not shown or position is None or not (hud.get("castAmmo") or 0) > 0
                or self._stall_origin is not None or self._spawner_pursuit is not None
                or self._island_repositioning or self.short_bank_pulse):
            return None
        row = shown[0]
        enemy, aim = row[3], aim_sector(_bearing(row, facing))
        if (enemy_threat_class(enemy) not in _OPENING_CAST_THREATS or enemy.get("invulnerable")
                or not self.config.cast_min < row[0] <= self._cast_reach
                or enemy.get("los") is False or not self._adjacent_attack_clear(obs, position, row)
                or not _safe_to_fire(fuses, targets, aim, line_range=self._cast_reach)):
            return None
        off = math.remainder(_bearing(row, facing) - (move - 1) * SECTOR_ANGLE, math.tau)
        last = self._opening_casts.get((_room_visit(obs), enemy.get("id")), -math.inf)
        if abs(off) > math.pi / 4 + 1e-6 or self._game_now < last + _CAST_LODGED_SECONDS:
            return None
        view, target, contact = self._lava_view, unit_position(enemy), self._recent_lava_contact
        if ((_room_visit(obs)[0] or "").startswith("B_") and (view is None or view.grid is None)
                or view is not None and view.intervals(position, target)
                or contact is not None and self._game_now < contact[1]
                and _point_segment_distance(contact[0], position, target) < COMBAT_GUARD_STEP):
            return None
        return aim

    def _rooting_exposed(self, obs, hero, position, shown, fuses):
        """Whether something drawn can hit the hero if he stands still for a cast's root."""
        if (position is None or hero.get("lava") or self._brimstones.beams
                or self._attack_blocked_by_hazard(position)
                or any(enemy.get("windup") or recent_beam_fire(enemy) for _, _, _, enemy in shown)
                or any(zone.clearance(position, position) < 1 for zone in self._wave_lanes)):
            return True
        # A bomb not yet lit counts too: his swings, a stray hit or an enemy can light it.
        if any(_in_blast(unit.get("name") or "", dx, dy) for _, dx, dy, unit in fuses if not unit.get("disabled")):
            return True
        # Plates, axes and the lanes of saws, darts and spears. Pots only block the way.
        zones = [*walkgraph.trap_zones(obs), *planner._walk_obstacles({**obs, "breakables": ()})]
        if any(planner.zone_gap(zone, position, position) <= zone[2] + _CAST_COAST for zone in zones):
            return True
        lookahead = _CAST_ROOT_SECONDS + self._decision_seconds
        shots = obs.get("shots")
        lanes = [_shot_zone(shot, lookahead) for shot in (shots if isinstance(shots, list) else ())]
        return any(lane is not None and lane.clearance(position, position) < 1 for lane in lanes)

    def _cast_on_approach(self, movement, button, aim):
        """Turn this decision's plain approach walk into a cast.

        Only a walk that every later check left as it was, so no dodge, swing
        or detour gives way. While he is rooted the same walk is held back:
        sent, it would look like a stall to the route and to Unstick. A new
        threat ends the hold, and `act` starts it only if the cast is sent."""
        plan = self._opening_cast
        if plan is None or plan[0] != (movement, button, aim):
            return movement, button, aim
        if self._game_now >= self._opening_cast_until - 1e-6:
            if (plan[1] is None or self._previous_button == CAST
                    or self._game_now < self._cast_at + _CAST_ROOT_SECONDS - 1e-6):
                return movement, button, aim
            button, aim = CAST, plan[1]
            self.cast_aim = self._opening_bearing
        elif plan[2]:
            return movement, button, aim
        self.approach_pulse = False
        self.reflex_movement = True  # keep the cast and the hold through Unstick
        return 0, button, aim

    def _checked_cast_aim(self, obs, position, target, targets, fuses, sector, *, reach=None):
        """Keep the checked sector if the direct line is unseen or unsafe."""
        enemy = target[3]
        if (position is None or not target[0] or enemy.get("lastSeen") or enemy.get("los") is False
                or self._cue_view.off_screen(enemy.get("id")) or not self._cue_view.drawn(unit_position(enemy))):
            return None
        bearing = _bearing(target, sector * SECTOR_ANGLE)
        if (_safe_to_fire(fuses, targets, sector, line_range=self._cast_reach if reach is None else reach,
                          bearing=bearing)
                and self._adjacent_attack_clear(obs, position, target)):
            return sector, bearing
        return None

    def _cast_action(self, obs, position, target, targets, fuses, movement, sector, *, reach=None):
        self.cast_aim = self._checked_cast_aim(obs, position, target, targets, fuses, sector, reach=reach)
        self._cast_meant = target[3].get("id")
        return movement, CAST, sector

    def _reset_alecto_saw(self):
        """Forget the saw window, its orbit side and its stall cue together."""
        self._alecto_saw_start = None
        self._alecto_saw_pose_visible = False
        self._alecto_saw_side = 0
        self._alecto_saw_engaged = False
        self._alecto_saw_blocked_at = None
        if self._walk_cue is not None and self._walk_cue[0] == "alecto saw":
            self._walk_cue = None

    def _alecto_step_clear(self, obs, position, choice, reach, fuses) -> bool:
        """A straight step clears the walls, pits, traps, fuses and lava."""
        dx, dy = combat_direction(choice - 1)
        end = position[0] + dx * reach, position[1] + dy * reach
        view = self._lava_view
        return (self._walk_clears_walls(obs, position, choice, reach)
                and self._dash_clears_pits(obs, position, choice, reach=reach)
                and planner.RoomGrid.zones_clear(position, end, walkgraph.trap_zones(obs), escape=True, tight=True)
                and _beam_step_clear(position, end, [], fuses)
                and (view is None or not view.intervals(position, end)))

    def _alecto_saw_steer(self, action, obs, position, origin, swing, fuses):
        """Keep the combat chooser's action unless a clear walk expects
        clearly fewer saw hits (SawCloud.landing over LOOK seconds).

        Nothing in flight, or little expected: the action stands, so the hero
        swings and closes in freely. Otherwise he walks the clear heading with
        the lowest expected hits, with small costs for turning about and for
        straying from her. Walks use IDLE, since a cast roots him.

        Every walk, his own included, is scored along the part of it that
        the terrain lets him walk, then standing. A heading that failed opens
        again as for the ranged walks (handoff 186)."""
        saws = self._alecto_saws
        if not saws.alive:
            return action
        move, button, aim = action
        rooted = swing or button == CAST or not move

        guard = max(_RANGED_WALK_STRIDE, _HERO_SPEED * self._decision_seconds) + COMBAT_GUARD_STEP - _RANGED_WALK_STRIDE
        full = max(guard, _HERO_SPEED * _ALECTO_SAW_LOOK)

        def reach(choice):
            """How far he can walk this heading: the whole look, half way
            from one decision's guard to it, the guard, or nothing."""
            return next((far for far in (full, (full + guard) / 2, guard)
                         if self._alecto_step_clear(obs, position, choice, far, fuses)), 0.0)

        def walk(choice, far):
            dx, dy = combat_direction(choice - 1)
            return ((far / _HERO_SPEED, (position[0] + dx * far, position[1] + dy * far)),), 0.0

        own = ((), 0.0) if rooted else walk(move, reach(move))
        stand = saws.landing([own], _ALECTO_SAW_LOOK)[0]
        if stand < _ALECTO_SAW_CALM:
            return action
        room = obs.get("room") or {}
        if self._walk_cue is not None and self._walk_cue[0] == "ranged":
            terrain_unknown = self._ranged_terrain_unknown
        else:
            self._note_stall(("alecto cloud", room.get("name"), room.get("depth")), position)
            terrain_unknown = False
        excluded = set(self._stall_headings) | (
            self._failed_moves if terrain_unknown else self._failed_moves - self._unknown_terrain_failures)
        check, previous = self._ranged_walk_check, self._previous_move
        steps = {choice: far for choice in range(1, AIM_SECTORS + 1)
                 if choice not in excluded and (check is None or check(choice)) and (far := reach(choice))}
        if not steps:
            return action
        costs = []
        for choice, hits in zip(steps, saws.landing([walk(*step) for step in steps.items()], _ALECTO_SAW_LOOK)):
            turn = abs(choice - previous) if previous else 0
            turn = min(turn, AIM_SECTORS - turn) / (AIM_SECTORS / 2)
            dx, dy = combat_direction(choice - 1)
            far = math.dist(origin, (position[0] + dx * guard, position[1] + dy * guard)) - _ALECTO_SAW_RELEASE
            costs.append((hits + _ALECTO_SAW_TURN * turn + _ALECTO_SAW_STRAY * max(0.0, far) / 100, choice))
        cost, choice = min(costs)
        if choice == move and not rooted or stand - cost < (_ALECTO_SAW_SWING if swing else _ALECTO_SAW_GAIN):
            return action
        self.reflex_movement = self._ranged_walk = True
        self._spawn_walks = None
        self._island_repositioning = False
        self._following_approach = self.approach_pulse = False
        return choice, IDLE, aim

    def _alecto_saw_dash(self, action, obs, position, origin, fuses, threats):
        """Dash off a saw that rides along with him (handoff 302).

        It flies at 400 units/s against his 540 and reaches 230 units to the
        side, so walking ahead of it takes four or five hits. After two
        running he dashes the way the cloud expects the fewest hits, if that
        is clearly fewer than his own action takes. A landing in anything
        drawn (`threats`: lightning, her lunge and bolts, Louts) has a price."""
        saws = self._alecto_saws
        if not (saws.alive and saws.riding(self._game_now) and self._protective_dash_ready
                and self._previous_button != DASH):
            return None
        (travel, immune), dash = _ALECTO_SAW_DASH, self.config.dash_distance

        def point(move, far):
            dx, dy = combat_direction(move - 1)
            return position[0] + dx * far, position[1] + dy * far

        def reach(move, *lengths):
            return next((far for far in lengths if self._alecto_step_clear(obs, position, move, far, fuses)), 0.0)

        def price(move):
            ends = [point(move, dash * part) for part in _LANDING_FRACTIONS]
            if not all(self._lightning_landing_clear(end) for end, part in zip(ends, _LANDING_FRACTIONS) if part <= 1):
                return None
            return _ALECTO_SAW_DASH_INTO * any(zone.clearance(end, end) < 1 for zone in threats for end in ends)

        prices = {move: price(move) for move in range(1, AIM_SECTORS + 1)}
        moves = [move for move in prices if prices[move] is not None]
        if not moves:
            return None
        rest = _HERO_SPEED * (_ALECTO_SAW_LOOK - travel)
        plans = []
        for move in moves:
            legs = [(travel, point(move, dash))]
            on = reach(move, dash + rest, dash + rest / 2) - dash  # he walks on as far as the floor lets him
            if on > 0:
                legs.append((on / _HERO_SPEED, point(move, dash + on)))
            plans.append((legs, immune))
        move, button, aim = action
        walk = reach(move, _HERO_SPEED * _ALECTO_SAW_LOOK, _HERO_SPEED * _ALECTO_SAW_LOOK / 2) if move and button == IDLE else 0.0
        own = [(walk / _HERO_SPEED, point(move, walk))] if walk else ()
        stay, *hits = saws.landing([(own, 0.0), *plans], _ALECTO_SAW_LOOK)
        hits = {choice: value + prices[choice] for choice, value in zip(moves, hits)
                if stay - value - prices[choice] > _ALECTO_SAW_DASH_GAIN}

        def rank(choice):
            if choice not in hits:
                return math.inf
            return hits[choice] + _ALECTO_SAW_STRAY * max(0.0, math.dist(origin, point(choice, dash)) - _ALECTO_SAW_RELEASE) / 100

        move = self._safe_dash(obs, position, rank)
        if move not in hits:
            return None
        self.reflex_movement = True
        self._spawn_walks = None
        self._island_repositioning = False
        self._following_approach = self.approach_pulse = False
        self._combat_approach.interrupt()
        return move, DASH, aim

    def _alecto_saw_walk(self, action, obs, position, targets, fuses, *, takeover=False, threats=()):
        """Keep walking round Alecto while a thrown saw may be alive.

        The saw is invisible once thrown, so for _ALECTO_SAW_WINDOW after
        first seeing AlectoWhipShotCharge a hold (no movement, no dash)
        or a swing within attack range becomes a walk round her: tangential
        to the line from her, bending outwards inside ORBIT and inwards
        outside it, so the hero keeps a ring of about ORBIT. With
        `takeover` (the combat chooser's own action), an approach towards
        her within ORBIT + BAND can also engage the orbit. Once engaged,
        ordinary combat walks go through the orbit until RELEASE. A walk
        supplied by the orbit uses IDLE so a cast cannot root the hero.

        Movement stays smooth (round 3): the lowest radial component allowed
        changes continuously with the distance (none inward inside ORBIT -
        BAND), the previous heading is kept while it is clear and close to
        the best one, a 180-degree turn against it is taken only when
        nothing else is clear, and the orbit side flips only after it has
        been blocked on the immediately preceding decision and is still
        blocked independently of the current ranged guard. If just the
        ranged guard blocks that side, take a clear step on the other side
        for this decision and keep the established side.
        Headings must pass the walls, pits, traps, lava, this decision's
        ranged guard and the stall memory the ranged walks use.
        The rage hold (handoff 097), close-range escape and moving reflexes
        keep priority. Uses the first sighting of her pose, her position and the
        hero's own movement history."""
        start = self._alecto_saw_start
        saws = self._alecto_saws
        if start is None or self._game_now - start > _ALECTO_SAW_WINDOW:
            self._reset_alecto_saw()
            if not saws.alive:
                if self._walk_cue is not None and self._walk_cue[0] == "alecto cloud":
                    self._walk_cue = None
                return action
        if position is None or self._game_now < self._alecto_rage_until or self._alecto_close_escape:
            return action
        boss = next((row[3] for row in targets if row[3].get("name") == "Harpy2"), None)
        origin = unit_position(boss) if boss is not None else None
        if origin is None:
            return action
        move, button, aim = action
        rx, ry = position[0] - origin[0], position[1] - origin[1]
        distance = math.hypot(rx, ry)
        if distance < 1:
            return action
        rx, ry = rx / distance, ry / distance
        if distance > _ALECTO_SAW_RELEASE:
            self._alecto_saw_engaged = False
        # Size the step to how far the hero really walks in one decision,
        # as the ranged guard does (Codex, 100 round 1: 0.3 s carries 162).
        stride = max(_RANGED_WALK_STRIDE, _HERO_SPEED * self._decision_seconds)
        guard = stride + COMBAT_GUARD_STEP - _RANGED_WALK_STRIDE

        def endpoint(choice, reach):
            dx, dy = combat_direction(choice - 1)
            return position[0] + dx * reach, position[1] + dy * reach

        def radial(choice):
            dx, dy = combat_direction(choice - 1)
            return dx * rx + dy * ry

        def tangential(choice):
            dx, dy = combat_direction(choice - 1)
            return -ry * dx + rx * dy

        planted = not move and button != DASH
        swing = button in (ATTACK, SPECIAL) and distance < self.config.attack_range
        if saws.ready and button != DASH:
            off = self._alecto_saw_dash(action, obs, position, origin, fuses, threats)
            if off is not None:
                return off  # also instead of a walk out of something else's way
        # A drawn throw without a cloud keeps the orbit below, as before 154.
        if saws.ready and not saws.uncovered(self._game_now, _ALECTO_SAW_WINDOW):
            if button == DASH or not (takeover or planted or swing):
                return action  # a moving dodge of something drawn keeps priority
            return self._alecto_saw_steer(action, obs, position, origin, swing, fuses)
        approach = (takeover and move and button in (IDLE, CAST) and not self.reflex_movement
                    and distance < _ALECTO_SAW_ORBIT + _ALECTO_SAW_BAND and radial(move) < -1e-6)
        # The planner sets reflex_movement to protect its own route from
        # generic detours. It is still an ordinary walk for the saw orbit.
        orbit_walk = (self._alecto_saw_engaged and takeover and move and button != DASH
                      and (not self.reflex_movement or self.approach_pulse))
        if not (planted or swing or approach or orbit_walk):
            return action

        # The same stall memory as the ranged walks (Antigravity, 100 r1).
        # A ranged cue noted this decision by _evade_ranged is shared;
        # otherwise the saw walk keeps a cue of its own, which also drops
        # failures left by an earlier, unrelated walk.
        room = obs.get("room") or {}
        if self._walk_cue is not None and self._walk_cue[0] == "ranged":
            terrain_unknown = self._ranged_terrain_unknown
        else:
            self._note_stall(("alecto saw", room.get("name"), room.get("depth")), position)
            terrain_unknown = False
        excluded = (self._failed_moves if terrain_unknown
                    else self._failed_moves - self._unknown_terrain_failures)
        inner = _ALECTO_SAW_ORBIT - _ALECTO_SAW_BAND
        # Lowest radial component allowed: 0 inside the inner edge, falling
        # linearly to -INWARD at the outer edge (Codex and Antigravity, r2:
        # a cliff at ORBIT made it dive in and bounce out).
        lowest = -_ALECTO_SAW_INWARD * min(1.0, max(0.0, distance - inner) / (2 * _ALECTO_SAW_BAND))
        # Desired radial bend: outwards inside the ring, inwards outside it.
        bend = min(1.0, max(-0.5, (_ALECTO_SAW_ORBIT - distance) / _ALECTO_SAW_BEND))
        check = self._ranged_walk_check
        previous = self._previous_move
        reverse = (previous - 1 + AIM_SECTORS // 2) % AIM_SECTORS + 1 if previous else 0

        def clear(choice, *, guard_ranged):
            if choice in excluded or choice in self._stall_headings:
                return False
            return (self._alecto_step_clear(obs, position, choice, guard, fuses)
                    and (not guard_ranged or check is None or check(choice)))

        def heading(side, *, guard_ranged=True):
            want_x, want_y = -side * ry + bend * rx, side * rx + bend * ry
            norm = math.hypot(want_x, want_y)
            ranked = []
            for choice in range(1, AIM_SECTORS + 1):
                dx, dy = combat_direction(choice - 1)
                alignment = (dx * want_x + dy * want_y) / norm
                if alignment <= 0.38:  # beyond about 67 degrees of the ring
                    continue
                if tangential(choice) * side <= 1e-6:
                    continue  # no motion in this orbit's sense (Codex, 100 r1)
                if radial(choice) < lowest - 1e-6:
                    continue
                # Keep the heading already walked while it is clear and
                # near the best; never prefer a 180-degree turn (100 r2).
                score = alignment + (_ALECTO_SAW_HOLD if choice == previous else 0.0)
                ranked.append((choice != reverse, score, choice))
            return next((choice for _, _, choice in sorted(ranked, reverse=True)
                         if clear(choice, guard_ranged=guard_ranged)), None)

        established = self._alecto_saw_side
        # Seed from the last move if it had a tangential sense.
        side = established or (-1 if previous and tangential(previous) < -1e-6 else 1)
        choice = heading(side)
        ranged_only = (choice is None and check is not None
                       and heading(side, guard_ranged=False) is not None)
        if choice is None and (ranged_only or not established
                               or self._alecto_saw_blocked_at == self._decision_index - 1):
            choice = heading(-side)
            if not ranged_only or not established:
                side = -side
        if established and previous and choice == reverse:
            # Compare the reverse with other clear steps at the same
            # nominal endpoint used by the ranged guard. A centreline step
            # can pass that guard by tying the current clearance. Prefer
            # progress out of occupied zones before avoiding the turn.
            exposed = sorted(((zone, gap) for zone in self._lava_ranged
                              if (gap := zone.clearance(position, position)) < 1),
                             key=lambda row: row[1])

            def detour_rank(step):
                end = endpoint(step, stride)
                stalled = tuple(zone.clearance(end, end) <= gap + 1e-9 for zone, gap in exposed)
                turn = abs(step - previous)
                return stalled, min(turn, AIM_SECTORS - turn)

            steps = [step for step in range(1, AIM_SECTORS + 1)
                     if step != reverse and radial(step) >= lowest - 1e-6
                     and clear(step, guard_ranged=True)]
            detour = min([choice, *steps], key=detour_rank)
            if detour != choice:
                choice = detour
                side = established
        orbit_blocked = choice is None
        if orbit_blocked and (planted or swing):
            # A clear step away is preferable to standing still while a
            # saw homes. Keep the blocked-side history for the next orbit step.
            outward = sorted((step for step in range(1, AIM_SECTORS + 1) if radial(step) > 0.9),
                             key=lambda step: (step != reverse, radial(step)), reverse=True)
            choice = next((step for step in outward if clear(step, guard_ranged=True)), None)
        if choice is not None:
            if orbit_blocked:
                self._alecto_saw_blocked_at = None if ranged_only else self._decision_index
            else:
                self._alecto_saw_side = side
                self._alecto_saw_blocked_at = None
                if distance < _ALECTO_SAW_ORBIT + _ALECTO_SAW_BAND:
                    self._alecto_saw_engaged = True
            self.reflex_movement = self._ranged_walk = True
            self._spawn_walks = None
            self._island_repositioning = False
            self._following_approach = self.approach_pulse = False
            # RangedWeapon roots the hero while casting (handoff 100 r3b).
            return choice, IDLE, aim
        # No orbit step passed. Retain the original movement and let the
        # usual recovery run. A temporary ranged veto cannot start a flip.
        self._alecto_saw_blocked_at = None if ranged_only else self._decision_index
        if swing or (button == CAST and not move):
            return move, IDLE, aim
        self._alecto_saw_cast_fallback = button == CAST
        return action

    def _await_spawns(self, obs, hero, facing):
        """Hold fire and take up a position while only spawn circles are drawn.

        A circle is not a target: nothing is there to hit until the enemy
        appears (handoff 071). Only the circles' drawn positions are used.
        """
        config = self.config
        circles = nearest_units(hero, obs.get("spawns") or [])
        if not circles:
            self._spawn_heading_until = 0.0
            if self._in_styx() and self._styx.unseen and unit_position(hero) is not None:
                return self._walk_while_unseen(obs, unit_position(hero), facing)
            return 0, IDLE, aim_sector(facing)
        aim = aim_sector(_bearing(circles[0], facing))
        radius = config.spawn_standoff_min
        intent = 0
        if circles[0][0] < radius:
            intent = _away(aim)
        elif circles[0][0] > config.spawn_standoff_max:
            intent = aim + 1
        lava = self._lava_view
        if lava is None:
            _, grid, (aligned, mirror) = self._combat_approach.terrain_view(obs)
            lava = LavaView(obs, grid if aligned else None, mirror)
        self._spawn_walks = navigation.spawn_wait_walks(obs, unit_position(hero), circles, intent, lava, radius)
        move = next(iter(self._spawn_walks), 0)
        if (move and circles[0][0] >= radius and self._game_now < self._spawn_heading_until
                and (move - self._spawn_heading) % AIM_SECTORS in (3, 4, 5)):
            position = unit_position(hero)
            if (not hero.get("lava") and lava.walk_clear(position, position, position)
                    and lava.terrain_clear(position, position)
                    and not any(planner.zone_gap(zone, position, position) <= zone[2]
                                for zone in lava_escape_zones(obs))):
                self._spawn_walks = [0]
                self._hold_spawn_position = True
        return next(iter(self._spawn_walks), 0), IDLE, aim

    def _leave_unmapped_lava(self, obs, position, facing):
        view = self._lava_view
        zones = lava_escape_zones(obs)
        aim = aim_sector(facing)
        if self._unmapped_lava_heading is None:
            previous = self._previous_position
            self._unmapped_lava_heading = (
                aim_sector(math.atan2(position[1] - previous[1], previous[0] - position[0])) + 1
                if previous is not None and previous != position else _away(aim)
            )
        heading = self._unmapped_lava_heading
        moves = [(heading - 1 + turn) % AIM_SECTORS + 1 for turn in (0, 1, -1, 2, -2, 3, -3, 4)]

        def clear(end):
            return (view.terrain_clear(position, end) and not view.intervals(position, end)
                    and planner.RoomGrid.zones_clear(position, end, zones, escape=True, tight=True)
                    and all(zone.clearance(position, end) >= min(1, zone.clearance(position, position))
                            and (zone.clearance(position, position) >= 1
                                 or zone.clearance(end, end) > zone.clearance(position, position))
                            for zone in self._lava_ranged))

        if self._protective_dash_ready and self._previous_button != DASH:
            blasts = tuple(planner.fuse_zones(obs))
            for move in moves:
                near, far = view.landing_span(position, move, self.config.dash_distance)
                if (clear(far) and view.landing_clear(near, far)
                        and planner.RoomGrid.zones_clear(near, far, blasts, tight=True)
                        and all(zone.clearance(near, far) >= 1 for zone in self._lava_ranged)):
                    self._unmapped_lava_heading = move
                    return move, DASH, aim
        for move in moves:
            if clear(view.end(position, move, COMBAT_GUARD_STEP)):
                self._unmapped_lava_heading = move
                return move, IDLE, aim
        return None

    def _turn_to_adjacent(self, obs, position, target, angle, aim, fuses) -> int:
        self._adjacent_fuse_move = 0
        enemy = target[3]
        key = _room_visit(obs), enemy.get("id"), enemy.get("name"), aim
        if key != self._adjacent_turn_key:
            self._adjacent_turn_key = key
            self._adjacent_turn_blocked.clear()

        if not self._adjacent_turn_blocked:
            self._adjacent_turn_move = aim + 1
            return aim + 1

        # Try the best untried heading that faces the enemy and clears the
        # whole pulse. Keep the aim on the enemy while waiting or turning.
        _, grid, (aligned, mirror) = self._combat_approach.terrain_view(obs)
        start = planner.transform(position, mirror)
        zones = walkgraph.trap_zones(obs)
        tolerance = math.radians(self.config.facing_tolerance)
        choices = []
        for move in range(1, AIM_SECTORS + 1):
            if move in self._adjacent_turn_blocked:
                continue
            dx, dy = combat_direction(move - 1)
            error = abs(math.remainder(math.atan2(-dy, dx) - angle, math.tau))
            if error > tolerance:
                continue
            end = position[0] + dx * COMBAT_GUARD_STEP, position[1] + dy * COMBAT_GUARD_STEP
            if aligned and not grid.terrain_step_clear(start, planner.transform(end, mirror)):
                continue
            if not _beam_step_clear(position, end, zones, fuses):
                continue
            if self._lava_view is not None and self._lava_view.intervals(position, end):
                continue
            choices.append((error, move))

        self._adjacent_turn_move = min(choices)[1] if choices else 0
        self.reflex_movement = bool(self._adjacent_turn_move)
        return self._adjacent_turn_move

    def _guarded_heading(self, obs, position, preferred, fuses) -> int:
        """The heading nearest `preferred` whose guard-length pulse stays out
        of lit fuse blasts and armed traps; 0 when none does. The fallback
        walk is not paused, so the navigator would not check lit fuses
        (fresh Codex review of 3bc6a4f: it walked into a lit blast)."""
        if not preferred or position is None:
            return preferred
        zones = walkgraph.trap_zones(obs)
        for turn in (0, 1, -1, 2, -2, 3, -3, 4):
            move = (preferred - 1 + turn) % AIM_SECTORS + 1
            dx, dy = combat_direction(move - 1)
            end = position[0] + dx * COMBAT_GUARD_STEP, position[1] + dy * COMBAT_GUARD_STEP
            if _beam_step_clear(position, end, zones, fuses):
                return move
        return 0

    def _step_around_adjacent_fuse(self, obs, position, target, targets, fuses, aim, wave_reach) -> int:
        key = _room_visit(obs), target[3].get("id"), target[3].get("name"), aim
        if self._adjacent_turn_key is None or key[:3] != self._adjacent_turn_key[:3]:
            self._adjacent_turn_blocked.clear()
        self._adjacent_turn_key = key
        _, grid, (aligned, mirror) = self._combat_approach.terrain_view(obs)
        enemy = unit_position(target[3])
        mapped_enemy = planner.transform(enemy, mirror)
        zones = walkgraph.trap_zones(obs)
        fuse_units = [row[3] for row in fuses]
        enemies = [row[3] for row in targets]
        fuse_layout = frozenset((unit_position(unit), unit.get("name"), bool(unit.get("fusing")))
                                for unit in fuse_units)
        fuse_key = (*key[:3], fuse_layout)
        if fuse_key != self._adjacent_fuse_key:
            self._adjacent_fuse_key = fuse_key
            self._adjacent_fuse_trail.clear()

        def can_swing(point):
            if math.dist(point, enemy) > self.config.attack_range:
                return False
            if aligned and not grid.attack_clear(planner.transform(point, mirror), mapped_enemy):
                return False
            hero = {"x": point[0], "y": point[1]}
            aim = aim_sector(math.atan2(point[1] - enemy[1], enemy[0] - point[0]))
            return _safe_to_fire(nearest_units(hero, fuse_units), nearest_units(hero, enemies),
                                 aim, line_range=wave_reach, melee_facing=aim * SECTOR_ANGLE)

        def steps(start, first_move, seen):
            mapped_start = planner.transform(start, mirror)
            hero = {"x": start[0], "y": start[1]}
            rows = fuses if not first_move else nearest_units(hero, fuse_units)
            for move in range(1, AIM_SECTORS + 1):
                if not first_move and (move in self._adjacent_turn_blocked or (
                        self._ranged_walk_check is not None and not self._ranged_walk_check(move))):
                    continue
                dx, dy = combat_direction(move - 1)
                end = start[0] + dx * _RANGED_WALK_STRIDE, start[1] + dy * _RANGED_WALK_STRIDE
                location = round(end[0], 4), round(end[1], 4)
                if location in seen or any(
                        math.dist(end, recent) < _RANGED_WALK_STRIDE / 2 for recent in self._adjacent_fuse_trail):
                    continue
                guard = start[0] + dx * COMBAT_GUARD_STEP, start[1] + dy * COMBAT_GUARD_STEP
                if aligned and not grid.terrain_step_clear(mapped_start, planner.transform(guard, mirror)):
                    continue
                if not _beam_step_clear(start, guard, zones, rows):
                    continue
                if self._lava_view is not None and self._lava_view.intervals(start, guard):
                    continue
                # An unlit fuse can be approached from outside its ellipse,
                # but the full pulse must stay outside. A lit fuse is checked above.
                for _, fx, fy, unit in rows:
                    if unit.get("fusing"):
                        continue
                    radius, scale = _blast_shape(unit.get("name") or "")
                    offset = (fx, fy / scale)
                    guard_delta = (guard[0] - start[0], (guard[1] - start[1]) / scale)
                    if math.hypot(*offset) > radius >= _point_segment_distance(offset, (0, 0), guard_delta):
                        break
                else:
                    yield end, location, first_move or move

        # Look a few pulses ahead so a locally better angle does not lead to
        # a dead end. Apply only the first step, then replan from the observed pose.
        frontier = [(position, 0)]
        seen = {(round(position[0], 4), round(position[1], 4))}
        move = 0
        for _ in range(_FUSE_REPOSITION_PULSES):
            next_frontier = []
            for start, first_move in frontier:
                for end, location, heading in steps(start, first_move, seen):
                    seen.add(location)
                    if can_swing(end):
                        move = heading
                        break
                    next_frontier.append((end, heading))
                if move:
                    break
            if move or not next_frontier:
                break
            frontier = next_frontier

        if move:
            self._adjacent_fuse_trail.append(position)
        self._adjacent_turn_move = self._adjacent_fuse_move = move
        self.reflex_movement = self._ranged_walk = bool(move)
        return move

    def _spawner_defence(self, obs, position, facing, targets, fuses, preferred):
        if (position is None or self._attack_cooldown or self._previous_button == ATTACK
                or self._decision_index < self._spawner_defend_at
                or self._attack_blocked_by_hazard(position)
                or any(zone.clearance(position, position) < 1
                       for zone in (*self._lava_ranged, *self._wave_lanes))):
            return None
        # A stalled hero can clear a blocker once on the spawner's bank.
        # While crossing, reserve defensive swings for active threats.
        stalled_on_bank = self._stall_origin is not None and any(
            (row[3].get("id"), row[3].get("name")) == self._spawner_pursuit[1:]
            and not self._lava_view.intervals(position, unit_position(row[3]), include_magma=False)
            for row in targets
        )
        for row in targets:
            enemy = row[3]
            if row[0] > self.config.attack_range:
                break
            if ((enemy.get("id"), enemy.get("name")) == self._spawner_pursuit[1:] or enemy.get("invulnerable")
                    or enemy.get("los") is False or not self._adjacent_attack_clear(obs, position, row)):
                continue
            fired_ago = enemy.get("firedAgo")
            if not (stalled_on_bank or enemy.get("windup")
                    or (fired_ago is not None and 0 <= fired_ago <= _ADJACENT_FIRE_WINDOW)):
                continue
            aim = aim_sector(_bearing(row, facing))
            # Walk and swing together if both actions face the threat.
            # Otherwise let the cursor turn him for one stationary press.
            move = preferred[0] if preferred[0] == aim + 1 else 0
            if not _safe_to_fire(fuses, targets, aim, line_range=1050 if self._piercing_wave else 0,
                                 melee_facing=aim * SECTOR_ANGLE):
                continue
            self._spawner_defend_at = self._decision_index + _SPAWNER_DEFENCE_INTERVAL
            if not move:
                self.approach_pulse = False
                self.reflex_movement = True
            return move, ATTACK, aim
        return None

    def _rail_press(self, obs, hud, position, facing, targets, threats, hazards, fuses, lava, bomb=True):
        """Shoot from where he stands (handoff 295), or None: nobody to shoot from here.

        Every dodge has had its turn already. The ways round a shield and to
        an enemy out of reach or behind a wall are those of the sword."""
        near = threats[0]
        if position is None or lava or near[0] < self.config.dash_range and self._damage_steps:
            return None
        now = self._game_now

        def open_to(row):
            enemy = row[3]
            if (row[0] > rail.REACH or enemy.get("lastSeen") or enemy.get("invulnerable") or enemy.get("los") is False
                    or self._cue_view.off_screen(enemy.get("id")) or not self._adjacent_attack_clear(obs, position, row)):
                return False
            if enemy.get("name") in _RAIL_SHIELDS and enemy.get("angle") is not None:
                # From the front the shield takes it all.
                back = _bearing(row, facing) + math.pi
                if abs(math.remainder(math.radians(enemy["angle"]) - back, math.tau)) < _RAIL_SHIELD_ARC:
                    return False
            return _safe_to_fire(fuses, targets, aim_sector(_bearing(row, facing)), line_range=row[0])

        rows = [row for row in targets if open_to(row)]
        if not rows:
            return None
        bosses = [row for row in rows if row[3].get("boss")]
        close = [row for row in rows if row[0] <= _ADD_CLEAR_RANGE]
        target = bosses[0] if bosses and bosses[0][0] <= min((row[0] for row in close), default=math.inf) else min(
            [row for row in close if row not in bosses] or bosses or rows, key=_target_priority)
        aim = aim_sector(_bearing(target, facing))
        loaded = self._rail.loaded(now, hud.get("gunAmmo"))
        if bomb and self._rail.bomb_ready(now) and self._previous_button != SPECIAL:
            thrown = AIM_RADIUS_FRACTION * 2 * ((obs.get("view") or {}).get("halfHeight") or _RAIL_HALF_HEIGHT)
            ways = sorted(range(AIM_SECTORS), key=lambda way: abs(math.remainder((way - aim) * SECTOR_ANGLE, math.tau)))
            covered = {way: sum(rail.bomb_covers(row[1], row[2], way * SECTOR_ANGLE, thrown) for row in rows) for way in ways}
            way = max(ways, key=covered.__getitem__)
            if covered[way] and _safe_to_fire(fuses, targets, way, line_range=thrown + rail.BOMB_WIDE):
                return 0, SPECIAL, way
        if loaded:
            return 0, ATTACK, aim
        if (hud.get("castAmmo") or 0) > 0 and self.config.cast_min < target[0] <= self._cast_reach and (
                _safe_to_fire(fuses, targets, aim, line_range=self._cast_reach)) and self._previous_button != CAST and not self._cast_wasted(position, target):
            return self._cast_action(obs, position, target, targets, fuses, 0, aim)
        if near[0] < rail.KEEP_OFF:
            away = _away(aim_sector(_bearing(near, facing)))
            zones, view = walkgraph.trap_zones(obs), self._lava_view
            for turn in (0, 1, -1, 2, -2):
                move = (away - 1 + turn) % AIM_SECTORS + 1
                end = LavaView.end(position, move, COMBAT_GUARD_STEP)
                if (move not in self._failed_moves and move not in self._stall_headings
                        and self._walk_clears_walls(obs, position, move, COMBAT_GUARD_STEP)
                        and self._dash_clears_pits(obs, position, move, reach=COMBAT_GUARD_STEP)
                        and planner.RoomGrid.zones_clear(position, end, zones, escape=True, tight=True)
                        and _beam_step_clear(position, end, [], fuses)
                        and (view is None or not view.intervals(position, end))):
                    return move, IDLE, aim
        return 0, IDLE, aim

    def _choose_combat(self, obs, hero, hud, position, facing, targets, hazards, fuses, lava, *, combined, adjacent,
                       threats=None):
        """Pick a target among `targets`; `threats` are all enemies, for dodging."""
        config = self.config
        if not targets:
            self._spawner_pursuit = None
            self._close_retreat = None
            return self._await_spawns(obs, hero, facing)
        self._spawn_heading_until = 0.0
        if rail.held(hero):
            press = self._rail_press(obs, hud, position, facing, targets, threats or targets, hazards, fuses, lava)
            if press is not None:
                self._spawner_pursuit = self._close_retreat = None
                return press

        # Boss rooms: hit the boss unless an add is close enough to hit back.
        # Live 2026-11-27 the first Meg fight dealt 1634 damage in 66 s but
        # took Meg (4400 HP) only from 1.00 to 0.83: the kill order sent the
        # sword after the summoned Thugs and Witches across the arena.
        doomstone = next((row for row in targets if row[3].get("name") == _DOOMSTONE), None)
        # The live bridge does not always mark the named Doomstone as a boss.
        bosses = [doomstone] if doomstone else [row for row in targets if row[3].get("boss")]
        source = None if bosses else next((row for row in targets if row[3].get("name") == _ENDLESS_SPAWNER), None)
        mapped_lava = (not bosses and not lava and self._lava_view is not None
                       and self._lava_view.grid is not None and bool(self._lava_view.grid.lava_ids))
        cast_ammo = (hud.get("castAmmo") or 0) > 0
        spawner = local_spawner = past_floor = off_floor = floor_cast_aim = None
        visit = _room_visit(obs)
        if mapped_lava:
            # Keep the same goal after the crossing, when the straight line
            # no longer intersects lava. Immediate dodge reflexes still run.
            for row in targets:
                enemy = row[3]
                if (visit, enemy.get("id"), enemy.get("name")) == self._spawner_pursuit:
                    spawner = row
                    break
            if spawner is None:
                for row in targets:
                    enemy = row[3]
                    key = visit, enemy.get("id"), enemy.get("name")
                    if ((enemy.get("name") or "").removesuffix("Elite") not in _ISLAND_SPAWNERS
                            or self._decision_index < self._spawner_deferred.get(key, 0)):
                        continue
                    if self._lava_view.intervals(position, unit_position(enemy), include_magma=False):
                        spawner = spawner or row
                    else:
                        local_spawner = local_spawner or row
                    if spawner is not None and local_spawner is not None:
                        # Prefer the dry approach before committing to a crossing.
                        spawner = None
                        break
                else:
                    # With no competing crossing, use ordinary same-bank combat.
                    local_spawner = None
        if spawner is not None:
            key = visit, spawner[3].get("id"), spawner[3].get("name")
            if self._spawner_pursuit != key:
                self._spawner_progress_at = self._spawner_nearer_at = self._decision_index
                self._spawner_route_gain = 0.0
                self._spawner_progress_poses = [position]
                self._spawner_best_distance = spawner[0]
            self._spawner_pursuit = key
            adjacent = adjacent if adjacent is spawner else None
        elif not lava:
            self._spawner_pursuit = None
        add_range = config.attack_range if doomstone else _ADD_CLEAR_RANGE
        close_adds = [row for row in targets if row not in bosses and row[0] <= add_range]
        helper = self._hades_helper(targets) if bosses and not doomstone and not rail.held(hero) else None
        if self._helper is not None and self._game_now < self._helper.pause:  # one he cannot get at, however near
            close_adds = [row for row in close_adds if row[3].get("id") != self._helper.failed]
        if helper is not None:
            target = helper
        elif bosses and (not close_adds or (doomstone and doomstone[0] <= config.attack_range)):
            target = bosses[0]
        elif bosses:
            target = min(close_adds, key=_target_priority)
        elif source is not None:
            target = source
            adjacent = adjacent if adjacent is source else None
        elif spawner is not None or local_spawner is not None:
            target = spawner or local_spawner
        else:
            # A spawner just given up on ranks first in the kill order. Leave
            # it out until its pause ends, unless nothing else is left.
            open_targets = [row for row in targets if self._decision_index >= self._spawner_deferred.get(
                (visit, row[3].get("id"), row[3].get("name")), 0)] or targets
            target = self._same_catcher(open_targets, min(open_targets, key=_target_priority))
            target = self._crystal_in_reach(obs, position, targets, threats or targets, target)
            if not lava and not mapped_lava and adjacent is None:
                target, past_floor = self._past_the_floor(
                    obs, hud, position, open_targets, threats or targets, target, facing, fuses)
                # Another target or a dodge can still take the crystal's turn.
                floor_cast_aim, self.cast_aim = self.cast_aim, None
                off_floor = target
            if (self.infer_stalls and self._lava_view is not None
                    and self._lava_view.grid is not None and self._lava_view.grid.lava_ids
                    and (target[3].get("name") or "").startswith("CrusherUnit")):
                target = self._retry_lava_approach(obs, position, open_targets, target, hud, facing, fuses)
            elif mapped_lava and self._lava_view.intervals(
                    position, unit_position(target[3]), include_magma=False):
                target = self._reachable_lava_target(obs, position, open_targets, hazards, fuses, cast_ammo, facing)
        # Give the attacker we just dodged a brief opening after the active
        # swing, when it is close enough to punish.
        for row in (targets if spawner is None and source is None else ()):
            enemy = row[3]
            fired_ago = enemy.get("firedAgo")
            # In a boss room an add beyond the add range is not worth the
            # walk away from the boss, even to punish (review).
            in_reach = row[0] <= (add_range if bosses and row not in bosses else 360)
            if ((enemy.get("id"), enemy.get("name")) == self._recovery_target
                    and fired_ago is not None and 0.25 <= fired_ago <= 0.6 and in_reach
                    and not enemy.get("windup")):
                target = row
                break
        if (spawner is None and adjacent is None and targets[0][0] <= config.attack_range < target[0]
                and self.infer_stalls and self._adjacent_room == _room_visit(obs)
                and self._previous_move and position is not None and self._previous_position is not None
                and math.dist(position, self._previous_position) < _STALL_DISPLACEMENT):
            adjacent = next((row for row in targets if row[0] <= config.attack_range
                             and self._adjacent_attack_clear(obs, position, row)), None)
            if adjacent is not None and adjacent[3].get("id") is not None:
                self._adjacent_focus = adjacent[3]["id"], adjacent[3].get("name")
        if spawner is None and self._stall_origin is not None:
            adjacent = adjacent or next((row for row in targets if row[0] <= config.attack_range
                                         and self._adjacent_attack_clear(obs, position, row)), None)
        if adjacent is not None:
            target = adjacent
        if (source is None and spawner is None and local_spawner is None and not lava):
            self._stone_target = target

        distance = target[0]
        angle = _bearing(target, facing)
        aim = aim_sector(angle)
        toward, away = aim + 1, _away(aim)
        facing_delta = math.remainder(angle - facing, math.tau)
        facing_target = abs(facing_delta) <= math.radians(config.facing_tolerance)
        threats = threats or targets
        if threats[0][0] < config.dash_range and self._damage_steps and not self._call_protected:
            self.reflex_movement = True
            close_away = (aim_sector(_bearing(threats[0], facing)) + _HALF_TURN) % AIM_SECTORS
            move, clear = self._pick_dash(
                [(close_away + turn) % AIM_SECTORS for turn in (0, 1, -1, 2, -2)], _landing_rows(hazards))
            self._damage_dash = bool(clear and self._protective_dash_ready and not self._vermin.reserve_dash)
            return move, (DASH if self._damage_dash else IDLE), aim

        threat = enemy_threat_class(target[3])
        if (self._stall_origin is None and not self._call_protected and not combined and recent_beam_fire(target[3])
                and distance > config.attack_range and position is not None):
            return self._beam_fire_move(obs, target, position, angle, aim, fuses), IDLE, aim

        if self._special_hold:
            return 0, SPECIAL, self._special_aim
        if (config.use_special and not self.nova_weave and hero.get("weapon") == "SwordWeapon"
                and self._special_wait == 0 and self._attack_cooldown == 0
                and self._nova_worthwhile(targets, fuses, aim)):
            return 0, SPECIAL, aim

        if self.nova_weave:
            press = self._nova_weave_press(obs, hud, position, targets, threats, fuses, aim,
                                           combined or lava or bool(self._wave_lanes or self._wave_commitment))
            if press is not None:
                return press
        if config.sword_combo and not (combined or lava or self._wave_lanes or self._wave_commitment):
            self._sword_opening = self._sword_combo_opening(obs, hud, position, target, threats, fuses, aim)

        can_cast = (threat not in _CLOSE_THREATS and cast_ammo and not target[3].get("lastSeen")
                    and config.cast_min < distance <= self._cast_reach
                    and _safe_to_fire(fuses, targets, aim, line_range=self._cast_reach))
        can_cast = can_cast and not self._cast_wasted(position, target)
        if mapped_lava:
            can_cast = can_cast and self._adjacent_attack_clear(obs, position, target)
            if adjacent is None and distance > config.attack_range and not can_cast:
                pot_aim = self._blocking_lava_pot(obs, position, hazards, targets, fuses)
                if pot_aim is not None:
                    self.reflex_movement = True
                    return 0, IDLE if self._attack_cooldown else ATTACK, pot_aim
        crossing = self._cross_pit(obs, position, target, targets, can_cast and distance <= _PIT_CAST)
        if crossing is not None:
            return *crossing, aim
        if past_floor is not None and target is off_floor and self._stall_origin is None:
            self._stone_target = None
            self.cast_aim = floor_cast_aim
            return past_floor
        if self._in_styx() and self._stall_origin is None and not lava:
            far = (self._to_far_crystals(obs, hud, position, threats, facing, fuses, aim)
                   or self._to_crystal_in_reach(obs, position, target, can_cast, fuses, aim))
            if far is not None:
                self._stone_target = None
                return far
        if source is not None and target is source and not can_cast and not lava and self._stall_origin is None:
            over = self._over_pits(obs, position, target, threats)
            if over is not None:
                return *over, aim
        island = (mapped_lava and not (target[3].get("name") or "").startswith("CrusherUnit")
                  and bool(self._lava_view.intervals(
                      position, unit_position(target[3]), include_magma=False)))
        wave_reach = 1050 if self._piercing_wave else 0
        turn_key = _room_visit(obs), target[3].get("id"), target[3].get("name")
        repositioning = (
            self._adjacent_fuse_move and self._previous_move == self._adjacent_fuse_move
            and self._adjacent_turn_key is not None and self._adjacent_turn_key[:3] == turn_key
        )
        if (self._stall_origin is None and repositioning and position is not None
                and fuses and not lava and not self._beam_left):
            # A detour can briefly leave melee reach or cross behind a wall.
            # Keep looking for the safe swing while this is still our target.
            if distance <= config.attack_range and self._adjacent_attack_clear(obs, position, target):
                adjacent = target
            else:
                movement = self._step_around_adjacent_fuse(obs, position, target, targets, fuses, aim, wave_reach)
                if movement:
                    return movement, IDLE, aim
        replan = island and self._island_stalled(target[3])
        if (self._stall_origin is None or replan) and position is not None and not lava and not self._beam_left:
            # Check the shot at the planned bank position, where the fuse
            # bearings can differ from those at the current hero position.
            # Nothing is cast at a place he only remembers, so its bank must be one to swing from.
            cast_range = (self._cast_reach if island and cast_ammo and threat not in _CLOSE_THREATS
                          and not target[3].get("lastSeen") else 0)

            def cast_from(point):
                dx, dy = target[3]["x"] - point[0], target[3]["y"] - point[1]
                if not config.cast_min < math.hypot(dx, dy) <= cast_range:
                    return False
                if not fuses:
                    return True
                pose = {"x": point[0], "y": point[1]}
                return _safe_to_fire(nearest_units(pose, [row[3] for row in fuses]),
                                     nearest_units(pose, [row[3] for row in targets]),
                                     aim_sector(math.atan2(-dy, dx)), line_range=cast_range)

            if island:
                self._island_progress_visit = _room_visit(obs)
                self._narrow_takeoff_check(target[3])
            self._combat_approach.held = self._game_now < self._held_until
            movement = self._combat_approach.move(
                obs, position, target[3], config.attack_range, can_cast, infer_stalls=self.infer_stalls,
                cast_range=cast_range, cast_ok=cast_from if cast_range else None, island=island,
                bank_guard=self.bank_pulse_guard, replan=replan,
                magma=self._lava_view.magma if self._lava_view and not island else (),
                spear_gap=targets[0][0] > config.attack_range and self._near_spear_gap(obs, position),
            )
            if self._combat_approach.no_route and target[3].get("name") == _CATCHER and len(targets) > 1:
                self._spawner_deferred[visit, target[3].get("id"), _CATCHER] = self._decision_index + _CATCHER_PAUSE
            if self._combat_approach.escalation_started or self._combat_approach.route_adopted:
                if self._combat_approach.route_adopted:
                    self._island_recovery_visit = None
                self._island_idle_decisions = 0
                self._island_route_gain = 0.0
                # Dry pulses sent while searching give no evidence about the new route.
                self._stall_origin = None
                self._stall_headings.clear()
                self._escape_heading = 0
                self._motion_trail.clear()
            self._following_approach = True  # retain retry state when the route is unavailable
            if self._combat_approach.escalation_holding:
                self.reflex_movement = True  # retain the hold through Unstick
                return 0, IDLE, aim
            if (island and not self._combat_approach.no_route and not can_cast and adjacent is None
                    and (not self._lava_bank_plan.skipped or self._lava_apart(self._on_bank(position), threats))
                    and self._crossing_due(position, target, threats)):
                # A route that comes and goes must not turn him round on the
                # way to a launch (handoff 276). Once a launch has failed the
                # route search has its turn: it is the better one at the
                # takeoffs a few units wide (206).
                crossing = self._cross_lava_bank(obs, position, target, threats)
                if crossing is not None:
                    self._lava_failed_target = None
                    return *crossing, aim
            if island and self._combat_approach.no_route:
                key = target[3].get("id"), target[3].get("name")
                # The 440 cap is right when a closer bank exists. When the
                # search has already failed to find one, the old 550 range is
                # the only shot left across the magma.
                if (not can_cast and adjacent is None and cast_ammo
                        and self._crush_cast_after_failed_bank(
                            obs, position, target, targets, fuses, aim)):
                    return self._cast_action(obs, position, target, targets, fuses, 0, aim, reach=config.cast_max)
                self._lava_failed_target = unit_position(target[3])
                self._lava_unreachable.setdefault(key, (position, self._lava_failed_target))
                toward = away
                if not can_cast and adjacent is None:
                    crossing = self._cross_lava_bank(obs, position, target, threats)
                    if crossing is not None:
                        self._lava_failed_target = None
                        return *crossing, aim
                    reposition = self._island_reposition(obs, position, [spawner] if spawner else targets, cast_ammo)
                    if reposition:
                        self._lava_failed_target = None
                        self._island_repositioning = self.approach_pulse = True
                        self._combat_approach.short_bank_pulse = self.bank_pulse_guard is not None and not (
                            self._lava_view.open_walk(position, reposition, planner.combat_zones(obs)[0]))
                        self.reflex_movement = not self.short_bank_pulse
                        return reposition, IDLE, aim
            if isinstance(movement, tuple):
                if not self._dash_wait and self._previous_button != DASH and not self._vermin.reserve_dash:
                    self.reflex_movement = True
                    move, button = movement
                    return move, button, aim
                return 0, IDLE, aim
            if movement is not None:
                # Timed pulses are independently protected by both wrappers.
                # Keep untimed route movements out of generic detours too.
                self.approach_pulse = bool(movement)
                self.reflex_movement = not island or (self.approach_pulse and not self.short_bank_pulse)
                return movement, IDLE, aim

        movement = 0
        aimed_from_standstill = False
        asphodel = (_room_visit(obs)[0] or "").startswith(_ASPHODEL_SKIRMISHES)
        retreat = ((adjacent is None or threat == "bomber") and distance < config.retreat_below
                   and facing_target and threat not in _HOLD_CLOSE)
        if asphodel:
            # Once backing away, the movement itself turns Zagreus. Finish
            # the short retreat without using facing to decide whether to stop.
            # After it expires, require the usual cues to start another.
            if threat == "bomber" and not target[3].get("windup"):
                retreat = False
                self._close_retreat = None
            elif (self._close_retreat is not None and self._close_retreat[0] == turn_key
                  and distance < config.preferred_min
                  and self._game_now < self._close_retreat[1]):
                retreat = True
            else:
                self._close_retreat = (turn_key, self._game_now + _CLOSE_RETREAT_SECONDS) if retreat else None
        if retreat:
            movement = away
        elif ((asphodel or (not combined and not lava and target[3].get("los") is True
                            and not target[3].get("invulnerable") and not target[3].get("windup")))
              and distance <= config.attack_range and not facing_target
              and self._attack_cooldown == 0 and self._previous_button != ATTACK
              and not self._attack_blocked_by_hazard(position)
              and (not fuses or adjacent is None)
              and self._adjacent_attack_clear(obs, position, target)
              and _safe_to_fire(fuses, targets, aim, line_range=wave_reach, melee_facing=aim * SECTOR_ANGLE)):
            # Let the aimed press turn him. Keep moving on recovery decisions.
            self._adjacent_fuse_trail.clear()
            return 0, ATTACK, aim
        elif (threat == "bomber" and self._attack_cooldown > 1
              and (distance <= config.attack_range if asphodel else
                   facing_target and distance <= config.preferred_max)):
            # Circle a bomber instead of standing still between swings. The
            # elite's cluster mortar fires only with the hero within 300, after
            # a 0.5 s wind-up drawn as its idle pose, and lands three bombs
            # round where he stood (WeaponData.lua BloodlessGrenadierCluster;
            # live 2026-11-27: 72 of 108 damage in the fatal mini-boss fight,
            # most with no visible cue). Switch side every 10 decisions or at
            # once when a wall stops the strafe.
            self._strafe_steps += 1
            if self._strafe_steps >= 10 or (
                    self.infer_stalls and position is not None and self._previous_position is not None
                    and self._previous_move == self._strafe_move and self._strafe_move
                    and math.dist(position, self._previous_position) < 5):
                self._strafe_side, self._strafe_steps = -self._strafe_side, 0
            # Only while the last swing recovers: the body turns to the step,
            # so he stands (and faces the bomber again) before the next press
            # (review). 45 degrees off the target keeps the turn small.
            movement = (aim + self._strafe_side) % AIM_SECTORS + 1
            self._strafe_move = movement
            self._strafed = True
        elif adjacent is not None and not facing_target and position is not None:
            if not repositioning and self._stall_origin is None:
                movement = self._turn_to_adjacent(obs, position, target, angle, aim, fuses)
            # The controller places the cursor before pressing Attack. Aim
            # from this pose if turning is blocked or would undo a fuse detour.
            aimed_from_standstill = movement == 0
        elif distance > config.preferred_max or not facing_target:
            # Movement turns Zagreus if his body is still facing away.
            movement = toward

        if (distance <= config.attack_range and self._attack_cooldown == 0
                and (facing_target or aimed_from_standstill)):
            # The controller aims the cursor before a stationary press. The
            # engine turns Zagreus to it, even if the last walk faced elsewhere.
            swing_facing = (aim * SECTOR_ANGLE if movement == 0 and (adjacent is not None or aimed_from_standstill)
                            else facing)
            if _safe_to_fire(fuses, targets, aim, line_range=wave_reach, melee_facing=swing_facing):
                self._adjacent_fuse_trail.clear()
                return movement, ATTACK, aim
            if movement == 0 and adjacent is not None and position is not None:
                movement = self._step_around_adjacent_fuse(
                    obs, position, target, targets, fuses, aim, wave_reach,
                )
                if movement:
                    return movement, IDLE, aim
                movement = self._guarded_heading(obs, position, toward, fuses)
            elif movement == 0 and (facing_target or aimed_from_standstill):
                # The swing would light an urn: step sideways to a new angle
                # instead of standing idle in front of the target (review).
                movement = (aim + _QUARTER_TURN) % AIM_SECTORS + 1
        if self._stall_origin is not None and (hud.get("castAmmo") or 0) > 0:
            # A higher-priority target can be out of reach while another has
            # a clear cast line. Melee still gets the first chance to fire.
            for row in (target, *(row for row in targets if row is not target)):
                if (not config.cast_min < row[0] <= self._cast_reach or row[3].get("lastSeen")
                        or self._cast_wasted(position, row)):
                    continue
                cast_aim = aim_sector(_bearing(row, facing))
                if (self._adjacent_attack_clear(obs, position, row)
                        and _safe_to_fire(fuses, targets, cast_aim, line_range=self._cast_reach)):
                    return self._cast_action(obs, position, row, targets, fuses, 0, cast_aim)
        elif can_cast:
            return self._cast_action(obs, position, target, targets, fuses, 0 if island else movement, aim)
        return movement, IDLE, aim

    def _nova_weave_press(self, obs, hud, position, targets, threats, fuses, aim, pressed_hard):
        """The special if it is being charged or can start now, else None for
        the ordinary choice.

        One swing fits between two specials: 70 base damage in 0.95 s against
        38 a second for the taps. A dodge never comes here, so it lets go of
        the button, and a charge let go early is lost."""
        now, since = self._game_now, self._game_now - self._weave_at + 1e-9
        if (pressed_hard or position is None or self._damage_steps or self._lightning_drawn
                or self._attack_blocked_by_hazard(position)
                or not planner.RoomGrid.zones_clear(position, position, lava_escape_zones(obs), tight=True)):
            return None  # this also breaks off a charge
        if self._weaving and self._previous_button == SPECIAL and since < _WEAVE_HOLD:
            return 0, SPECIAL, self._special_aim
        if (since < _WEAVE_AGAIN or now - self._swing_at + 1e-9 < _WEAVE_AFTER_SWING
                or hud.get("weapon") != "SwordWeapon" or self._previous_button == SPECIAL
                or hud.get("traits") is None
                or any(trait.get("name") in _WEAVE_TAP_TRAITS for trait in hud["traits"])
                # Some follow-ups are never drawn, so any blow or shot just now counts too (review).
                or any(unit.get("windup") or ((age := unit.get("firedAgo")) is not None and 0 <= age <= 0.3)
                       for *_, unit in threats)
                or any(distance <= 530 for distance, *_ in fuses)):
            return None
        cos, sin = math.cos(aim * SECTOR_ANGLE), math.sin(aim * SECTOR_ANGLE)
        if any(((dx - _NOVA_BARREL * cos) / _WEAVE_X) ** 2 + ((dy + _NOVA_BARREL * sin) / _WEAVE_Y) ** 2 <= 1
               and unit.get("los") is True and not unit.get("invulnerable") for _, dx, dy, unit in targets):
            return 0, SPECIAL, aim
        return None

    def _sword_combo_opening(self, obs, hud, position, target, targets, fuses, aim):
        enemy = target[3]
        if (hud.get("weapon") != "SwordWeapon" or hud.get("traits") is None
                or position is None or enemy.get("id") is None or enemy.get("los") is not True
                or enemy.get("invulnerable") or target[0] > min(200, self.config.attack_range)
                or any(unit.get("windup") or ((age := unit.get("firedAgo")) is not None and 0 <= age <= 0.3)
                       for *_, unit in targets)
                or self._damage_steps or self._lightning_drawn or self._attack_blocked_by_hazard(position)
                or not self._adjacent_attack_clear(obs, position, target)
                or not _safe_to_fire(fuses, targets, aim, line_range=0, melee_facing=aim * SECTOR_ANGLE)):
            return None
        traits = {trait.get("name") for trait in hud["traits"]}
        if traits & _SWORD_COMBO_TAP_TRAITS:
            return None
        zones = lava_escape_zones(obs)
        if not planner.RoomGrid.zones_clear(position, position, zones, tight=True):
            return None
        key = (_room_visit(obs), enemy["id"], aim, "SwordTwoComboTrait" in traits)
        # The thrust moves Zagreus even with neutral movement. Check its path
        # against the same walls, pits and hazard footprints as combat movement.
        end = LavaView.end(position, aim + 1, _SWORD_COMBO_THRUST_PATH)
        thrust_clear = (
            self._walk_clears_walls(obs, position, aim + 1, _SWORD_COMBO_THRUST_PATH)
            and self._dash_clears_pits(obs, position, aim + 1, reach=_SWORD_COMBO_THRUST_PATH)
            and (self._lava_view is None or not self._lava_view.intervals(position, end))
            and planner.RoomGrid.zones_clear(position, end, zones, tight=True)
            and not any(zone.clearance(position, end) < 1 for zone in self._lightning_zones)
            and not any(distance <= _SWORD_COMBO_THRUST_PATH + _blast_shape(unit.get("name") or "")[0]
                        for distance, _, _, unit in fuses)
        )
        return key, thrust_clear

    def _sword_combo_button(self, movement, button, aim):
        """Schedule physical edges and charges after the existing safety vetoes."""
        opening = self._sword_opening
        chain = self._sword_chain
        if (movement or self.reflex_movement or self._petrify_press or self._dash_wait
                or button not in (IDLE, ATTACK) or opening is None or opening[0][2] != aim
                or (chain is not None and chain[0] != opening[0])):
            self._sword_chain = None
            # A tap while a swap is still armed could start the attack we
            # just decided to cancel. Keep any escape movement or button.
            return (IDLE if chain is not None and button == ATTACK else button), False
        key, thrust_clear = opening
        now = self._game_now
        if chain is None:
            self._sword_chain = (key, 1, now) if button == ATTACK and self._previous_button != ATTACK else None
            return button, False

        _, hit, pressed = chain
        elapsed = now - pressed + 1e-9
        if key[3]:
            # Flurry switches the first two attacks to automatic and loops.
            return ATTACK, True
        if hit == 1 and elapsed < _SWORD_COMBO_FIRST_TIME:
            return IDLE, False
        if hit == 1 and elapsed < 4 / 60 + 0.425 and self._previous_button != ATTACK:
            self._sword_chain = key, 2, now
            return ATTACK, False
        if hit == 2 and elapsed < 0.2:
            return ATTACK, True
        if hit == 2 and elapsed < _SWORD_COMBO_SECOND_TIME:
            return IDLE, False
        if hit == 2 and elapsed < 10 / 60 + 0.35 and thrust_clear and self._previous_button != ATTACK:
            self._sword_chain = key, 3, now
            return ATTACK, False
        if hit == 2 and elapsed < 10 / 60 + 0.35:
            return IDLE, False
        if hit == 3 and elapsed < 0.35:
            if thrust_clear:
                return ATTACK, True
            self._sword_chain = None
            return IDLE, False
        if hit == 3 and elapsed < _SWORD_COMBO_THRUST_RECOVERY:
            return IDLE, False
        self._sword_chain = (key, 1, now) if button == ATTACK and self._previous_button != ATTACK else None
        return button, False

    def _crush_cast_after_failed_bank(self, obs, position, target, targets, fuses, aim) -> bool:
        """Whether Crush Shot may use the old stone range after the near bank is gone.

        The island search goals sit inside crush_cast_max. A capped or failed
        search means no dry pose in that band was reachable, so a clear shot
        out to cast_max is the remaining attack. A route that is still being
        walked never gets here: the caller only asks after no_route.
        """
        config = self.config
        if self._cast_reach >= config.cast_max or position is None:
            return False
        distance = target[0]
        if not (self._cast_reach < distance <= config.cast_max and config.cast_min < distance):
            return False
        enemy = target[3]
        if enemy_threat_class(enemy) in _CLOSE_THREATS or enemy.get("lastSeen"):
            return False
        view = self._lava_view
        if view is None or view.grid is None:
            return False
        key = enemy.get("id"), enemy.get("name")
        zones, _ = planner.combat_zones(obs)
        mapped = frozenset(planner.transform_zones(zones, view.mirror))
        reach = max(config.attack_range, self._cast_reach)
        approach = self._combat_approach
        # The target's own search must have run: the visit-wide cap alone
        # says nothing about this target's banks (Codex review of 4378fdb).
        exhausted = approach.island_target_capped(key) or approach.island_failed_at(
            planner.transform(position, view.mirror),
            planner.transform(unit_position(enemy), view.mirror),
            key, reach, mapped)
        if not exhausted and approach.island_search_capped(key):
            # The visit-wide search budget is spent, so this target may never
            # get a search of its own (Codex review of fe72629: a short bank
            # where recovery cannot move 150 units). After a bounded wait
            # without a route, the far shot is the only attack left. While
            # escalation is still allowed it gets its turn first (Claude
            # re-check of 2c2e26a), but a longer wait covers an escalation
            # that never starts because the idle count keeps resetting
            # (Claude re-check of f0d850a).
            wait_key = _room_visit(obs), key
            self._crush_no_search[wait_key] = self._crush_no_search.get(wait_key, 0) + 1
            limit = (CRUSH_NO_SEARCH_DECISIONS if approach.island_searches_spent(key)
                     else CRUSH_ESCALATION_WAIT_DECISIONS)
            exhausted = self._crush_no_search[wait_key] >= limit
        if not exhausted:
            return False
        if not self._adjacent_attack_clear(obs, position, target):
            return False
        return _safe_to_fire(fuses, targets, aim, line_range=config.cast_max)

    def _island_reposition(self, obs, position, targets, cast_ammo):
        """Find a dry pulse towards a new search position after all targets fail."""
        view = self._lava_view
        zones, _ = planner.combat_zones(obs)
        visit = _room_visit(obs)
        if self._island_recovery_visit != visit:
            mapped_zones = frozenset(planner.transform_zones(zones, view.mirror))
            start = planner.transform(position, view.mirror)
            for _, _, _, enemy in targets:
                goal = unit_position(enemy)
                key = enemy.get("id"), enemy.get("name")
                reach = self.config.attack_range
                if cast_ammo and enemy_threat_class(enemy) not in _CLOSE_THREATS and not enemy.get("lastSeen"):
                    reach = max(reach, self._cast_reach)
                if (not view.intervals(position, goal, include_magma=False) or (
                        not self._combat_approach.island_search_capped(key)
                        and not self._combat_approach.island_failed_at(
                            start, planner.transform(goal, view.mirror), key, reach, mapped_zones)
                        and not self._combat_approach.escalation_failed_at(position, enemy, mapped_zones))):
                    return 0
            # A fresh search can still fail just outside an old failure disc.
            # Keep exploring after that failure until a route or attack succeeds.
            self._island_recovery_visit = visit

        guard = self.bank_pulse_guard or COMBAT_GUARD_STEP
        goals = [unit_position(row[3]) for row in targets]
        choices = []
        for move in range(1, AIM_SECTORS + 1):
            if move in self._stall_headings:
                continue
            end = view.end(position, move, guard)
            pulse = view.end(position, move, min(navigation.COMBAT_WALK_STEP, guard))
            if (view.terrain_clear(position, end) and view.walk_clear(position, pulse, end)
                    and planner.RoomGrid.zones_clear(position, end, zones, escape=True, tight=True)):
                # The guard can extend well past the distance actually walked.
                # Score returns along the pulse, even if its endpoint overshoots.
                revisits = 0
                for point, _ in self._motion_trail:
                    gap = _point_segment_distance(point, position, pulse)
                    if gap < min(math.dist(position, point), navigation.COMBAT_WALK_STEP / 2):
                        revisits += 1
                choices.append((revisits, min(math.dist(pulse, goal) for goal in goals), move))
        return min(choices)[2] if choices else 0

    def _reachable_lava_target(self, obs, position, targets, hazards, fuses, cast_ammo, facing):
        """Defer a disconnected target until the pose or obstacles change."""
        context = (_room_visit(obs), cast_ammo, tuple(planner.fuse_zones(obs)), frozenset(
            (row.get("id"), unit_position(row))
            for _, _, _, row in hazards if hazard_class(row) == "pot" and not row.get("disabled")))
        if self._lava_target_context != context:
            self._lava_target_context = context
            self._lava_unreachable.clear()
        candidates = []
        for row in targets:
            enemy = row[3]
            key = enemy.get("id"), enemy.get("name")
            rejected = self._lava_unreachable.get(key)
            if (rejected is None or math.dist(position, rejected[0]) >= navigation.ISLAND_RETRY_DISTANCE
                    or math.dist(unit_position(enemy), rejected[1]) >= navigation.ISLAND_RETRY_DISTANCE):
                self._lava_unreachable.pop(key, None)
                candidates.append(row)
        for row in candidates:
            direct = (row[0] <= self.config.attack_range
                      or (cast_ammo and self.config.cast_min < row[0] <= self._cast_reach
                          and not row[3].get("lastSeen") and enemy_threat_class(row[3]) not in _CLOSE_THREATS
                          and _safe_to_fire(fuses, targets, aim_sector(_bearing(row, facing)),
                                            line_range=self._cast_reach)))
            if direct and self._adjacent_attack_clear(obs, position, row):
                return row
        following = next((row for row in targets if self._combat_approach.following(row[3])), None)
        if following is not None:
            # After a dodge he may turn on an enemy that has come close on his own bank.
            near = [row for row in candidates if row[0] <= _NEAR_ON_BANK
                    and not self._lava_view.intervals(position, unit_position(row[3]))
                    ] if self._combat_approach.interrupted else ()
            return min(near, key=_target_priority) if near else following
        zones, _ = planner.combat_zones(obs)
        route_zones = frozenset(planner.transform_zones(zones, self._lava_view.mirror))
        alternatives = [row for row in targets
                        if not self._combat_approach.escalation_failed_at(position, row[3], route_zones)]
        eligible = [row for row in alternatives if row in candidates]
        return min(eligible or alternatives or candidates or targets, key=_target_priority)

    def _blocking_lava_pot(self, obs, position, hazards, targets, fuses):
        """Find a safe swing when pots block every otherwise dry step."""
        view = self._lava_view
        routes, _ = planner.combat_zones(obs)
        pots = [row for row in hazards if hazard_class(row[3]) == "pot" and not row[3].get("disabled")]
        # Only swings that can reach a pot intersecting the guarded pulse
        # are candidates. A farther pot cannot be the blocker.
        swing_reach = min(self.config.attack_range, COMBAT_GUARD_STEP + planner.POT_RADIUS)
        if not pots or pots[0][0] > swing_reach:
            return None
        pot_zones = {(*unit_position(row[3]), planner.POT_RADIUS) for row in pots}
        other_zones = [zone for zone in routes if zone not in pot_zones]
        dry_steps = []
        for move in range(1, AIM_SECTORS + 1):
            end = view.end(position, move, COMBAT_GUARD_STEP)
            if (view.terrain_clear(position, end) and not view.intervals(position, end)
                    and planner.RoomGrid.zones_clear(position, end, other_zones, escape=True, tight=True)):
                dry_steps.append(end)
        if not dry_steps or any(planner.RoomGrid.zones_clear(position, end, routes, escape=True, tight=True)
                                for end in dry_steps):
            return None
        for distance, dx, dy, pot in pots:
            if distance > swing_reach:
                break
            zone = (*unit_position(pot), planner.POT_RADIUS)
            if all(planner.RoomGrid.zones_clear(position, end, [zone], escape=True, tight=True)
                   for end in dry_steps):
                continue
            aim = aim_sector(math.atan2(-dy, dx))
            if (self._adjacent_attack_clear(obs, position, (distance, dx, dy, pot))
                    and _safe_to_fire(fuses, targets, aim, line_range=1050 if self._piercing_wave else 0,
                                      melee_facing=aim * SECTOR_ANGLE)):
                return aim
        return None

    def _retry_lava_approach(self, obs, position, targets, target, hud, facing, fuses):
        """Defer stalled approaches while retaining viable attack opportunities."""
        visit = _room_visit(obs)
        if self._crusher_retry_visit != visit:
            self._crusher_retry_visit = visit
            self._crusher_retry_after.clear()
            self._approach_progress = self._approach_retry_target = None

        peers = [row for row in targets if (row[3].get("name") or "").startswith("CrusherUnit")
                 and _target_priority(row) == _target_priority(target) and not row[3].get("windup")]
        if target not in peers:
            return target

        config = self.config
        for row in peers:
            distance = row[0]
            can_cast = ((hud.get("castAmmo") or 0) > 0 and not row[3].get("lastSeen")
                        and config.cast_min < distance <= self._cast_reach
                        and _safe_to_fire(fuses, targets, aim_sector(_bearing(row, facing)),
                                          line_range=self._cast_reach))
            if ((distance <= config.attack_range or can_cast)
                    and self._adjacent_attack_clear(obs, position, row)):
                self._approach_progress = self._approach_retry_target = None
                self._crusher_retry_after.pop(row[3].get("id"), None)
                return row

        now = self._motion_decision
        cooldowns = {key: until for key, until in self._crusher_retry_after.items() if until > now}
        self._crusher_retry_after = cooldowns

        def next_peer(rows):
            return min(rows, key=lambda row: cooldowns.get(row[3].get("id"), 0))

        target = next((row for row in peers if row[3].get("id") == self._approach_retry_target),
                      next_peer(peers))
        enemy = target[3]
        key = enemy.get("id")
        enemy_position = unit_position(enemy)
        progress = self._approach_progress
        if (progress is None or progress[0] != key
                or math.dist(enemy_position, progress[1]) >= COMBAT_GUARD_STEP):
            self._approach_progress = key, enemy_position, 0.0, 0
        elif self._previous_approach_pulse:
            _, original_enemy_position, gained, attempts = progress
            advance = self._combat_approach.route_progress(position, enemy)
            if advance is None:
                advance = math.dist(self._previous_position, enemy_position) - target[0]
            gained += advance
            attempts += 1
            if gained >= COMBAT_GUARD_STEP:
                self._approach_progress = key, enemy_position, 0.0, 0
            elif attempts >= _CRUSHER_APPROACH_PULSES and len(peers) > 1:
                cooldowns[key] = now + _CRUSHER_RETRY_COOLDOWN
                target = next_peer([row for row in peers if row is not target])
                key = target[3].get("id")
                self._approach_progress = key, unit_position(target[3]), 0.0, 0
                self._combat_approach.interrupt()
            else:
                self._approach_progress = key, original_enemy_position, gained, attempts
        self._approach_retry_target = key
        return target
