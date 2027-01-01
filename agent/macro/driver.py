"""Live macro actions: walking, interacting, menus. Uses the bridge + Controller."""
from __future__ import annotations

import contextlib
from collections import deque
import math
import time

from agent.input.timing import wait as _spin_wait

from agent.env.actions import aim_point
from agent.input import Action
from agent.input.controller import InputOverride, InputStopped

from . import characters, planner, styx, walkgraph
from .rules import _SECTORS, boon_decision, choose_door, forced_choice, door_score, last_styx_door, detour_points, door_route, ui_to_window, \
    preboss_shop, ware_approach_order, ware_is_food, ware_meal_candidate, ware_room, ware_wanted, world_dir_to_movement, \
    should_reroll_boon


def allows_geometry_gap_dash(biome):
    return biome == "Tartarus"



class _StopGate:
    """The macro's controller under a shop deadline: after `stop_at`
    (time.monotonic) a press becomes a release and a tap is dropped, checked
    right at the controller call. Releases always pass."""

    def __init__(self, inner, stop_at: float):
        self._inner, self._stop_at = inner, stop_at

    def _past(self) -> bool:
        return time.monotonic() >= self._stop_at

    def apply(self, action: Action) -> None:
        if self._past() and (action.movement is not None or action.buttons or action.aim is not None):
            action = Action()
        self._inner.apply(action)

    def tap(self, button: str, hold_s: float = 0.08) -> bool:
        if self._past():
            return False
        return self._inner.tap(button, hold_s=hold_s) is not False

    def __getattr__(self, name):
        return getattr(self._inner, name)

class MacroError(RuntimeError):
    pass


MAX_PICKUP_TRIES = 3
# One retry recovers an affordable interact press that the game missed.
MAX_WARE_PRESSES = 2
SHOP_VISIT_S = 8.0
WARE_WALK_S = 3.0
WARE_PRESS_RESERVE_S = 0.9
# The wares stand up to 2,000 units from a shop's entrance. With 3 s a ware
# and 8 s in all, every recorded visit to B_PreBoss01 ended without a price
# read (live082 and live083: 3 of 3, with 113 to 334 Obols). First prices came
# 3.8 to 5.4 s after the HUD from 1,300 to 1,900 units away, so a walk from
# beyond WARE_NEAR gets extra time, at a pace slow enough for a detour.
WARE_NEAR = 600.0
WARE_TRAVEL_SPEED = 250.0
WARE_TRAVEL_MAX_S = 8.0
# A door walk or a walk back to the room start that moved the hero less than
# this was no headway: try elsewhere rather than repeat it (handoff 073).
ROOM_START_MIN_MOVE = 50.0
# Live 2026-12-04 (live052c and live052): ware pedestals keep the hero 51-82
# units from a ware centre, depending on the shop, and the use prompt is drawn
# at 51-99 units, one ware at a time. Leave room for the final waypoint
# tolerance, then close in only if the target still needs its own prompt.
WARE_DETAIL_RADIUS = 100
WARE_PROMPT_GOAL = 97
WARE_APPROACH_RADIUS = 40
PICKUP_WALK_RADIUS = 60
# BaseLoot's use distance is 140 (Gameplay.sjson). Leave room for the
# waypoint tolerance and use eight distinct poses after a refused approach.
BLOCKING_PICKUP_USE_DISTANCE = 140
# A boon's or miniboss reward's own body keeps him 75 units from its centre
# from some sides (live107 to live111), so a walk to PICKUP_WALK_RADIUS never
# arrived and circled for its whole 25 s before the first press.
BLOCKING_PICKUP_WALK_RADIUS = 100
MAX_PICKUP_RESTARTS = 3  # rounds of tries on a visit's rewards after the first
# _press_pickup: longest wait, in game seconds, for a pressed pickup to vanish
# or open its menu; a god boon's presentation took 1.87 s at 1x in live069.
PICKUP_CONFIRM_S = 2.6
# The input block includes 0.3 + 0.8 game seconds of presentation
# (RoomPresentation.lua and EventPresentation.lua).
_BOON_REROLL_TIMEOUT = 2.5
_BOON_REDRAW_TIMEOUT = 10.0
_BOON_REDRAW_SETTLE = 0.4
_MAX_BOON_REROLLS = 6
BLOCKING_PICKUP_RING_RADIUS = 100
BLOCKING_PICKUP_RING_POINTS = 8
MAX_BLOCKING_PICKUP_TRIES = 1 + BLOCKING_PICKUP_RING_POINTS
DOOR_DASHES = 3  # take_door: dashes towards a door the walk cannot reach
MAX_REPLANS = 8  # walk_planned: links dropped and paths re-planned per call
TRAIL_STRETCH = 3.0  # walk_planned: a trail may be this many times the straight distance...
TRAIL_SLACK = 400.0  # ...plus this much
TRAIL_SHARE = 0.5  # walk_planned: share of the budget a trail may use before the graph is tried


def _wait(seconds: float) -> None:
    """Spin rather than sleep (agent.input.timing): a sleep with a key held
    wakes up to 100 ms late. Uses this module's time, which tests replace."""
    _spin_wait(seconds, sleep=time.sleep)

WALK_UNCHECKED = 90.0  # walk_to: units a held key may carry the hero past its frame's receipt
WALK_REACH = WALK_UNCHECKED + 70.0  # walk_to: a held key's reach past its frame's receipt, plus the guard's step at 1x
WALK_REACH_MARGIN = 20.0  # walk_to: margin round a trap zone for that reach
SIDESTEP_CONFIRMED = 6  # walk_to: confirmed steps in a sidestep near traps (about 0.3 s of walking)
TURN_SAMPLE = 150.0  # walk_to: spacing of points checked along the held direction before a turn
HOLD_FLOOR = 15.0  # walk_to: shortest hold distance towards a near target
SETTLE_LATENCY = 0.12  # walk_to: s after a key-up before a frame counts as captured after it (measured p99 under 70 ms)
WALK_FASTEST = 760.0  # walk_to: hero units per game second at the fastest walk (540, +40% boons)
TRAIL_FAIL_COOLDOWN = 10.0  # s: a trail leg that stalled is avoided this long, then tried again
# Door walks end within this distance of the door centre (live032: A_Combat09
# refused presses at 182-213 units and took one at 129; the legacy walk used 120).
DOOR_WALK_RADIUS = 120
BOAT_CROSSING_GAIN = 30  # points a boat across the lava must be ahead of one on dry ground
TALK_RADIUS = 60  # talk_to closes to this (live032: no prompt at 118, prompt at 55)
TALK_RING = 65  # then tries points this far round the character
TALK_POINTS = 6
# A character that moved this far since his ring was built gets a new one
# (Codex review of a8c75b5: Thanatos walks or teleports after his contest).
TALK_RING_MOVED = 100.0
CHARACTER_SEARCH_LEG_S = 10.0
CHARACTER_SEARCH_LEDGE_S = 24.0
CHARACTER_SEARCH_FALLBACK_S = 2.0
CHARACTER_SEARCH_STEP = 350.0  # separate looks around the room
CHARACTER_LOOK_SPAN = (900.0, 550.0)  # coarse spacing for a combat chamber's viewpoints
CHARACTER_SEARCH_RADIUS = 120.0
# The walkway beyond the entry fence in A_Story01. The route through it
# was recorded in 056 and crosses the same bend in live133.
CHARACTER_LOOKOUTS = {"A_Story01": ((5050.0, 5300.0),)}
TALK_ESCAPE_DISTANCE = 120.0  # step far enough to replan beyond the contact point
TALK_ESCAPE_RADIUS = 20.0
TALK_STALL_DISTANCE = 10.0
# Eurydice's kitchen (B_Story01) is closed by a low wall the hero can dash
# over but not walk over, so the map shows no route to her or back out. Live
# 2026-12-17 (live083): 12 walks failed, then one dash up-left from the first
# point landed at the second. The first touches the wall, where the map has no
# clearance, so a route ends at the third and a straight walk does the rest.
# Map coordinates.
STORY_LEDGES = {"B_Story01": ((8969.0, 9584.0), (8685.0, 9442.0), (8912.5, 9687.5))}
# The way round the wall corner between the third point and the first. All 10
# recorded walks that reached the takeoff from below passed here, found by
# sidesteps after many stuck ones; live100's last visit never found it (182).
STORY_LEDGE_CORNERS = {"B_Story01": ((8916.0, 9663.0), (8959.0, 9639.0))}
# Those walks turned right from y 9668 or less: stop no lower than 9671.
STORY_LEDGE_CORNER_RADIUS = 8.0
STORY_LEDGE_CORNER_S = 1.0
STORY_LEDGE_TRIES = 3
STORY_LEDGE_HOP_S = 0.75  # press, dash and settle
STORY_LEDGE_APPROACH = 80.0  # the straight walk to the takeoff starts this near the route's end
LAVA_EXIT_STEP, LAVA_EXIT_REACH = 15, 600  # how the nearest dry ground is sought
LAVA_EXIT_OFF_MAP = 60  # and from ground that burns although the map calls it dry
LAVA_FADE_S = 1.0  # `hero.lava`, the red edge of the screen, lasts up to 0.8 s longer than the lava (live122)
TALK_PACE = 150.0  # units a second at least on the way to a character, stops beside lava included
STORY_LEDGE_REACH = 40.0  # dash only from this near the takeoff: there is lava beside the stairs


def in_kitchen(x, y):
    """On Eurydice's side of the low wall (map coordinates)."""
    return 8000 < x < 8850 and 9200 < y < min(9640.0, 9763 - 0.511 * (x - 8536))


# After a press that did not take the hero through (the run loop calls
# take_door again in the same visit), only press from within this distance
# (accepted at 129 in live032), so the route fallbacks run instead of a second
# press from the permissive door_in_range distance (Antigravity review of 64b1545).
DOOR_RETRY_PRESS = 130
DOOR_REFUSED_RADIUS = 100  # close in after a confirmed refusal in an ordinary room
MAX_FAR_PRESSES = 2  # far presses per region exit and visit
REGION_EXIT_APPROACH = 395  # live032 reached the stairs' prompt at 394 units
DOOR_LAST_RESORT = 450  # final region-exit press reach after the close approaches
GEOMETRY_LEG_MIN_S = 2.0  # _walk_geometry: a leg with less budget than this cannot mark the target failed (as walk_planned)
OFF_FLOOR_S = 3.0  # Longest step back onto the floor before a talk or door walk replans.
OFF_FLOOR_DOOR_DISTANCE = 300.0  # Nearer a door the older approaches try from where he is.
PICKUP_CLEARANCE_ATTEMPTS = 24  # Local exit and bend candidates per ring side.
PICKUP_CLEARANCE_SHORT_LEG = 1.5 * planner.CELL
PICKUP_CLEARANCE_CENTRE_RADIUS = 9.0  # Minimum bend tolerance for discrete updates.
PICKUP_CLEARANCE_LEG_S = 1.25  # Leave time to try another candidate on a stall.


def ring_points(tx: float, ty: float, hx: float, hy: float, radius: float = 320.0, count: int = 8):
    """Points on a circle round a target, nearest to the hero first."""
    points = [(tx + radius * math.cos(2 * math.pi * k / count), ty + radius * math.sin(2 * math.pi * k / count))
              for k in range(count)]
    return sorted(points, key=lambda p: (p[0] - hx) ** 2 + (p[1] - hy) ** 2)


# Measured live 2026-11-28 (scripts.measure_pulses, live031, accurate waits):
# he moves in whole game updates of about 4.5 units at 1x and 13 at 3x, so
# the game updates about 120 times a second; a 4 ms press can register no
# update at all.
GAME_UPDATES = 120.0
PULSE_GAME_S = 0.05  # a confirmed step holds the key this long in game time
# Shortest key press sent: 1.5 game updates, so it always spans an update
# boundary (live031: 4 ms presses registered nothing 5-9 times in 16).
MIN_PRESS_S = 1.5 / GAME_UPDATES
# How much later than planned a key release can take effect: the release
# call took at most 3.5 ms in 448 live pulses (live031), plus margin.
KEY_RELEASE_ALLOWANCE = 0.005
# Out of lava between fights, where he walks at about half his pace. The key is held
# until a frame shows him far enough, and at most this long (game seconds).
LAVA_HOLD_MAX_S = 1.0
# From what a frame shows to the key-up that answers it: delivery (p99 under 70 ms),
# one look and the release. So long he still walks on.
LAVA_LOOK_LAG_S = 0.1
LAVA_LANDING_LAG = 30.0  # before a landing: up to 45 units in lava in that time, less its radius of 15
LAVA_HOLD_LEAST = 30.0  # units; for less a pulse does
# With release allowance these can span at most two updates or one update.
# A short recovery tap can miss an update, so observe before trying again.
PICKUP_SHORT_HOLDS = (0.010, 0.003)


def pulse_seconds(speed: float) -> float:
    """Real seconds a confirmed step holds its key: PULSE_GAME_S of game
    time. Measured live (live031): 50 ms at 1x moved 23-32 units, 16.7 ms at
    3x 25-39 units, both well inside guard_step."""
    return max(PULSE_GAME_S / max(1.0, speed), MIN_PRESS_S)  # MIN_PRESS_S above 4x (review)


def timed_pulse_reach(seconds: float, speed: float, *, sampled: bool = False, margin: float = 10.0) -> float:
    """Cover game updates during a timed key press, with release and drift margins."""
    ticks = (seconds + KEY_RELEASE_ALLOWANCE) * GAME_UPDATES
    # From rest with movement sampled on each update, an interval can contain
    # at most floor(ticks) + 1 samples, whatever the phase of the key-down.
    updates = (math.floor(ticks + 1e-9) if sampled else math.ceil(ticks - 1e-9)) + 1
    return updates * WALK_FASTEST * max(1.0, speed) / GAME_UPDATES + margin


def _walk_cap_seconds(distance: float, speed: float) -> float:
    return max(MIN_PRESS_S, max(HOLD_FLOOR, min(WALK_UNCHECKED, distance))
               * (1.0 / (WALK_FASTEST * max(1.0, speed))))


def _along(start, movement):
    """Gives how far a point lies from `start` in the direction of a movement."""
    from agent.env.navigation import combat_direction
    dx, dy = combat_direction(_SECTORS.index(movement))
    return lambda point: (point[0] - start[0]) * dx + (point[1] - start[1]) * dy


def _guarded_pulse_end(start, movement, cap_seconds, speed, *, margin=10.0):
    from agent.env.navigation import combat_direction
    hold = min(pulse_seconds(speed), cap_seconds)
    reach = timed_pulse_reach(hold, speed, sampled=True, margin=margin)
    dx, dy = combat_direction(_SECTORS.index(movement))
    return start[0] + dx * reach, start[1] + dy * reach


def _short_guarded_move(start, goal, heading, speed, clear):
    """Find a checked nudge when the normal pulse cannot fit in a tight bend."""
    dx, dy = goal[0] - start[0], goal[1] - start[1]
    headings = [heading]
    if _SECTORS.index(heading) % 2:
        # A tap of two bindings could register just one of them. Use a
        # checked cardinal tap at bends, trying the larger component first.
        axes = [(dx, 0), (0, dy)]
        headings = [world_dir_to_movement(*axis) for axis in
                    sorted(axes, key=lambda axis: -math.hypot(*axis)) if any(axis)]
    # A sideways tap can overshoot a small component at high speed.
    # Require progress even at maximum travel, before adding the guard margin.
    distance = math.dist(start, goal)
    for movement in headings:
        for hold in PICKUP_SHORT_HOLDS:
            end = _guarded_pulse_end(start, movement, hold, speed, margin=0)
            if (math.dist(end, goal) < distance
                    and clear(_guarded_pulse_end(start, movement, hold, speed))):
                return movement, hold
    return None


def guard_step(speed: float) -> float:
    """Guard reach for a decision walk or confirmed macro pulse."""
    from agent.env.navigation import SAFE_STEP  # local: agent.env imports agent.macro
    return max(SAFE_STEP, timed_pulse_reach(pulse_seconds(speed), speed))


def _off_traps(movement: str | None, obs: dict, hx: float, hy: float, exit_state: dict | None = None,
               speed: float = 1.0) -> str | None:
    """The movement to send, kept off armed plates and axe sweeps in view by
    the navigator's final guard (review: a stall sidestep, or an 8-way step
    off a checked line, entered a plate's trigger). None: stand."""
    zones = walkgraph.trap_zones(obs)
    if movement is None or not zones:
        if exit_state is not None:
            exit_state.clear()  # a stand or an empty view ends a kept way off (review)
        return movement
    from agent.env.navigation import _keep_off_traps  # local: agent.env imports agent.macro
    sector = _keep_off_traps(_SECTORS.index(movement) + 1, (hx, hy), zones, exit_state, step=guard_step(speed))
    return _SECTORS[sector - 1] if sector else None


def walk_reach(speed: float) -> float:
    """How far past a frame's captured position the hero can be before the
    next decision: travel while the frame was in flight (up to
    SETTLE_LATENCY at the fastest walk and the game speed; review: leaving it
    out let a held key carry him 75 units from a plate at 3x with 60 ms
    delivery), the unchecked hold, and the guard's step at that speed."""
    return WALK_FASTEST * max(1.0, speed) * SETTLE_LATENCY + WALK_UNCHECKED + guard_step(speed)


def _overshoot_hits(obs: dict, px: float, py: float, held: str | None, movement: str | None, speed: float) -> bool:
    """Whether he, possibly carried past (px, py) along `held` by frames in
    flight and the hold, could reach a trap by walking `movement` from any
    point of that way: sampled every TURN_SAMPLE units (review)."""
    if held is None or movement is None:
        return False
    k = _SECTORS.index(held)
    ahead = walk_reach(speed) - guard_step(speed)  # in flight and held, without the guard's step
    n = max(1, math.ceil(ahead / TURN_SAMPLE))
    return any(_reach_hits(obs, px + math.cos(k * math.pi / 4) * ahead * i / n,
                           py - math.sin(k * math.pi / 4) * ahead * i / n, movement, speed)
               for i in range(0, n + 1))


def _reach_hits(obs: dict, hx: float, hy: float, movement: str | None, speed: float = 1.0) -> bool:
    """Whether walking `movement` from (hx, hy) could reach an armed trap zone
    in view before the next decision: within the unchecked distance plus the
    guard's step, with a margin. Only then is walking done in confirmed steps
    (review: confirming every step near any trap was too slow on long
    trap-lined routes)."""
    if movement is None:
        return False
    k = _SECTORS.index(movement)
    reach = walk_reach(speed)
    end = (hx + math.cos(k * math.pi / 4) * reach, hy - math.sin(k * math.pi / 4) * reach)
    return any(walkgraph._segment_gap((zx, zy), (hx, hy), end) <= zr + WALK_REACH_MARGIN
               for zx, zy, zr in walkgraph.trap_zones(obs))


def is_ware(pickup: dict, obs: dict) -> bool:
    """Identify priced wares and ambiguous rows from an older bridge."""
    return pickup.get("ware") is True or "cost" in pickup or (
        not obs.get("wareLabels") and not pickup.get("blocking")
        and ware_room((obs.get("room") or {}).get("name"))
    )


def collectable_pickups(obs: dict) -> list[dict]:
    """List coarse shop candidates before the price is readable."""
    hero = obs.get("hero") or {}
    room_state = obs.get("room") or {}
    room = room_state.get("name")
    rows = obs.get("pickups") or []
    money = hero.get("money")
    # Asphodel's pre-boss entrance walk starts on a blocked geometry cell.
    # The exit unlocks once the hero is on the shop floor. Keep the shop's
    # walk budget for that pose and still allow an ordinary room reward.
    entering_shop = room == "B_PreBoss01" and room_state.get("exitsUnlocked") is False
    legacy_shop = (preboss_shop(room) and not obs.get("wareLabels")
                   and not any("cost" in p for p in rows))
    return [
        p for p in rows
        if (p.get("name") != "AmmoPack" or p.get("blocking"))
        and (not is_ware(p, obs)
             or (not entering_shop and (p.get("ware") is True or "cost" in p
                                        or (legacy_shop and (money is None or money > 0)))))
    ]


# Destructible scenery that stops the hero and breaks when hit. Only the names
# with contacts in the logs: he rarely gets within 20 units of an Asphodel
# rock's centre (53 of 20,500 frames), while he walks through Tartarus rubble.
# AsphodelTerrainRock04 to 06 can't be broken (Asphodel.sjson:420-458).
BLOCKING_SCENERY = ("Breakable", "AsphodelTerrainRock01", "AsphodelTerrainRock02", "AsphodelTerrainRock03",
                    "AsphodelSkull")


def blocking_pot(obs: dict, hx: float, hy: float, tx: float, ty: float) -> dict | None:
    """Find an obstructing pot or rock that can be swung at without hitting a fuse hazard."""
    rows = obs.get("breakables") or ()
    if not rows or any(not row.get("name") or "x" not in row or "y" not in row for row in rows):
        return None
    dx, dy = tx - hx, ty - hy
    distance = math.hypot(dx, dy)
    if not distance:
        return None

    def project(row, ux, uy):
        x, y = row["x"] - hx, row["y"] - hy
        return x * ux + y * uy, abs(x * uy - y * ux)

    pots = []
    for row in rows:
        if row["name"].startswith(BLOCKING_SCENERY) and not row.get("fusing"):
            along, across = project(row, dx / distance, dy / distance)
            if 0 < along <= distance and across <= 55 and math.hypot(along, across) <= 140:
                pots.append((along, row))
    if not pots:
        return None
    _, pot = min(pots, key=lambda pair: pair[0])
    px, py = pot["x"] - hx, pot["y"] - hy
    reach = math.hypot(px, py)
    tray = (obs.get("hero") or {}).get("traits")
    wave = tray is None or any(trait.get("name") == "SwordThrustWaveTrait" for trait in tray)
    for row in rows:
        name = row["name"]
        if row.get("fusing") or name.startswith("BlastCube") or name in ("BloodMine", "ImpulseMine"):
            along, across = project(row, px / reach, py / reach)
            # Conservative hit envelope around the melee arc or the wave's
            # 1050-unit path. Also give nearby explosives room behind the hero.
            melee = -35 <= along and math.hypot(along, across) <= 260 and across <= max(75, along)
            wave_hit = wave and 0 <= along <= 1050 and across <= 75
            if melee or wave_hit:
                return None
    return pot


def door_in_range(here, target):
    return None not in here and math.dist(here, target) < 260


class Macro:
    _check_observations = None
    use_special = False  # the policy's setting; run_agent sets it, boon ranking reads it
    run_gifts = None
    fishing_tried = False
    fishing_until = 0.0

    wanted_door = None  # id of a lit door the runner asks for, before the rules' choice

    def __init__(self, bridge, controller, window_bounds, check_observations=None) -> None:
        self.bridge = bridge
        self.c = controller
        self.bounds = window_bounds  # agent.input.controller.Bounds of the game window
        self._check_observations = check_observations
        self._fountain_room = None
        self._used_fountains: set = set()

    def obs(self) -> dict:
        if self._check_observations is None:
            o = self.bridge.policy_obs()
        else:
            latest = self._guard_observations()
            o = latest.data.get("obs") if latest is not None else None
        if o is None:
            raise MacroError("no observation")
        return o

    def _guard_observations(self):
        if self._check_observations is not None:
            latest = self.bridge.latest_obs
            self._check_observations(latest)
            return latest

    def hero_xy(self) -> tuple[float, float]:
        h = self.obs().get("hero") or {}
        return h.get("x"), h.get("y")

    def walk_to(self, x: float, y: float, radius: float = 90.0, timeout: float = 10.0,
                until=None, lava_walk=None, precise=False, abort=None, *, sidestep=True, step_ok=None,
                short_guarded=False) -> bool:
        """Walk in a straight line (8 directions) until within radius.

        If progress stalls (a wall), sidestep with the neighbouring direction
        for a moment when sidestep is enabled. Returns True when arrived, or
        as soon as `until(obs)` is true on the frame being acted on (e.g. the target's use
        prompt is on screen, which can happen well outside `radius` for large
        characters such as Cerberus).
        An optional `abort(obs)` ends the walk unsuccessfully from a fresh
        frame with movement released. A step_ok(obs, start, end) predicate
        checks the full reach of each confirmed pulse before sending it.
        With short_guarded, a blocked pulse may use a checked short tap.

        Every input is decided on a bridge frame newer than the last one acted
        on, read as one message (position, frame number, speed), and passes
        the navigator's trap guard (a step of guard_step(speed) from that position).
        When the direction walked (or the key still held) could reach an
        armed trap zone before the next decision (_reach_hits), the walk goes
        in confirmed steps: one 0.05 s game step, release, and the next
        decision only once two consecutive frames received at least
        SETTLE_LATENCY after the key-up show him at rest, so every decision
        near a trap starts from where he really is. SETTLE_LATENCY is a
        best-effort bound on delivery delay, not a guarantee: it is set from
        measured frame gaps, and a constant delay beyond it cannot be told
        apart from Python without a game-side capture time; press_latency
        records press-to-first-movement delays live as evidence for it.
        Otherwise a key is held while the hero can have
        walked at most WALK_UNCHECKED units since the frame's receipt, then
        released if no newer frame came (reviews: holding through late
        frames, timing the hold, turning on an old frame, and counting frames
        after a release each let a move outrun the guard near a plate).
        """
        deadline = time.monotonic() + timeout
        # An enclosing absolute stop (walk_with_detours with a shop deadline)
        # caps every walk below it, so no stage can extend it with a stale
        # relative timeout (Codex reviews of 74a0c49 to 05e859e).
        stop_at = self.__dict__.get("_walk_stop_at")
        if stop_at is not None:
            deadline = min(deadline, stop_at)
        last_d, stall_t, stalls = None, time.monotonic(), 0
        closest = math.inf  # closest to the target this walk, from frames
        exit_state: dict = {}  # a kept way off a plate, across this walk's inputs (review)
        seen = {"frame": None, "speed": 1.0, "captured": time.monotonic(), "hold_until": None,
                "hitch": None, "settle": None, "held": None, "confirmed": False}

        def met(obs) -> bool:
            return until is not None and bool(until(obs))

        def fresh() -> dict | None:
            obs, frame, speed, captured = self._snapshot()
            press = seen.get("press")
            if press is not None and frame is not None and frame != press[2]:
                # The first new frame showing him moving after a press from
                # rest, settle or not (review: timed at the settle's end it
                # read 0.25 s for a 0.06 s delivery).
                press[2] = frame
                hero = obs.get("hero") or {}
                here = (hero.get("x"), hero.get("y"))
                if None not in here and math.dist(here, press[1]) > 1.0:
                    self.__dict__.setdefault("press_latency", []).append(round(captured - press[0], 4))
                    del self.press_latency[:-500]
                    seen["press"] = None
                elif time.monotonic() - press[0] > 1.0:
                    seen["press"] = None  # blocked: no movement to time
            if speed:
                seen["speed"] = speed
            settling = False
            if seen["settle"] is not None and frame is not None:
                # After a confirmed step: decide again only on two consecutive
                # frames, both received at least SETTLE_LATENCY after the key
                # went up, showing him at rest. A frame received that late is
                # taken as captured after the key-up (the measured delivery
                # gap: 99th percentile 62 ms at 1x and 67 ms at 3x over about
                # 250,000 frames of live030), so its position is where he
                # stopped, or where he stood if a wall blocked the step
                # (reviews: rest frames, a frame count, or movement seen in
                # frames could all be captures from before the press or the
                # key-up under long delivery delays). A lower frame number is
                # the bridge's counter starting again, and counting restarts.
                hero = obs.get("hero") or {}
                here = (hero.get("x"), hero.get("y"))
                st = seen["settle"]
                if frame < st["last"]:
                    st.update(last=frame, prev=None)
                    settling = True
                elif frame > st["last"] and None not in here and captured >= st["released"] + SETTLE_LATENCY:
                    if st.get("received") is not None and captured - st["received"] > SETTLE_LATENCY:
                        # A reader pause longer than the bound: frames drained
                        # after it may be old, so the settle starts again from
                        # this receipt (review).
                        st.update(released=captured, prev=None, received=captured, last=frame)
                        settling = True
                    else:
                        at_rest = st["prev"] is not None and math.dist(here, st["prev"]) < 1.0
                        st["last"], st["prev"], st["received"] = frame, here, captured
                        settling = not at_rest
                else:
                    if frame > st["last"]:
                        st["last"] = frame  # too early to count: skipped
                        if st.get("received") is not None and captured - st["received"] > SETTLE_LATENCY:
                            st["released"] = captured  # a pause before the floor: start the floor again
                        st["received"] = captured
                    settling = True
            # Only the same frame number is stale: a lower one is the bridge's
            # counter starting again (review).
            if settling or (seen["settle"] is None and frame is not None and frame == seen["frame"]):
                left = None if seen["hold_until"] is None else seen["hold_until"] - time.monotonic()
                if left is not None and left > 0:
                    _wait(min(0.005, left))  # still within the unchecked distance: hold
                    return None
                if seen["hold_until"] is not None:
                    self.c.apply(Action())
                    near = any(math.hypot(lx - zx, ly - zy) - zr < 2 * walk_reach(seen["speed"])
                               for zx, zy, zr in walkgraph.trap_zones(seen.get("last_obs") or {})
                               for lx, ly in [seen.get("last_pos") or (math.inf, math.inf)])
                    seen["hold_until"], seen["hitch"], seen["held"] = None, time.monotonic(), None  # released
                    if near and not settling:
                        # Released on a stale frame near traps: decide again
                        # only from a frame after the stop (review: the next
                        # unchecked hold started from a pre-release frame).
                        settle_after_release()
                _wait(0.005 if settling else 0.01)
                return None
            if seen["settle"] is not None:
                seen["moved_at"] = None  # settled: he is at rest where this frame shows him
                seen["settled"] = True
                if not seen["confirmed"]:
                    # A settle after a held key takes longer than the open-floor
                    # stall wait: progress is measured afresh, not read as a
                    # wall (review: a settle near a bend started 90-degree
                    # sidesteps that carried him 500 units off). Confirmed steps
                    # against a wall keep their stall clock.
                    seen["just_settled"] = True
            seen["frame"], seen["captured"], seen["settle"] = frame, captured, None
            hero = obs.get("hero") or {}
            if hero.get("x") is not None and hero.get("y") is not None:
                seen["last_obs"], seen["last_pos"] = obs, (hero["x"], hero["y"])
            return obs

        def settle_after_release() -> None:
            # "received": the last receipt before the release, so a reader
            # pause before the first settle frame is caught too (review).
            seen["settle"] = None if seen["frame"] is None else {
                "last": seen["frame"], "prev": None, "released": time.monotonic(), "received": seen["captured"]}

        def lava_view(obs):
            room = (obs.get("room") or {}).get("name") or ""
            if not room.startswith("B_") and not any(planner.visible_lava(obs)):
                return None
            from agent.env.navigation import LavaView
            grid, mirror = self._geometry_view(obs)
            return LavaView(obs, grid, mirror)

        def lava_reach(view, start, movement, reach):
            return bool(view and movement and view.intervals(
                start, view.end(start, _SECTORS.index(movement) + 1, reach)))

        def lava_hold_clear(obs, view, here, move, left):
            """Whether the map shows clear floor as far as he can get before the key
            is up again, `left` units on at the latest, and dry after this lava."""
            reach = max(0.0, left) + LAVA_LOOK_LAG_S * WALK_FASTEST * max(1.0, seen["speed"]) + 10
            end = view.end(here, move, reach)
            from agent.env.navigation import lava_escape_zones
            return (all(entry * reach <= max(0.0, left) + 1 for entry, _ in view.intervals(here, end))
                    and view.terrain_clear(here, end)
                    and planner.RoomGrid.zones_clear(here, end, lava_escape_zones(obs), escape=True, tight=True))

        def lava_hold(obs, view, start, move, distance):
            """Units through lava after which to let the key go, or None for a pulse.

            Pulses with a settle after each took 4 s for some 70 units (live159,
            80 HP; handoff 424). Visible tiles alone say nothing about walls."""
            if step_ok is not None or not view.grid:
                return None
            while distance >= LAVA_HOLD_LEAST:
                if lava_hold_clear(obs, view, start, move, distance):
                    return distance
                distance /= 2
            return None

        def hold_through_lava(obs, start, move, distance, hold_end):
            """Keep the key down until a frame shows him `distance` on, or that the walk is over."""
            along = _along(start, _SECTORS[move - 1])
            room, last, looked = obs.get("room") or {}, seen["frame"], time.monotonic()
            while (now := time.monotonic()) < hold_end and now - looked < LAVA_LOOK_LAG_S:
                self._ensure_safe()
                obs, frame, _, _ = self._snapshot()
                if frame is None:
                    return  # no frame numbers: nothing tells a new look from an old one
                if frame != last:
                    last, looked = frame, now
                    hero, current = obs.get("hero") or {}, obs.get("room") or {}
                    here = hero.get("x"), hero.get("y")
                    if (None in here or obs.get("screens") or any(
                            current.get(key) != room.get(key) for key in ("name", "depth", "combat"))
                            or met(obs) or abort is not None and abort(obs)):
                        return
                    gone = along(here)
                    if gone >= distance or not lava_hold_clear(obs, lava_view(obs), here, move, distance - gone):
                        return
                _wait(0.005)

        def must_settle(obs, start):
            return (lava_reach(lava_view(obs), start, seen["held"], walk_reach(seen["speed"]))
                    or _reach_hits(obs, *start, seen["held"], seen["speed"]))

        def step(movement, obs, px, py, end, cap: float | None = None, confirm: bool = False):
            """Send one input decided at (px, py) and hold it as long as is safe."""
            tick = PULSE_GAME_S / max(1.0, seen["speed"])
            # A hold towards a near target covers no more than what is left
            # (review: after each settle, full-length holds overshot a
            # 20-unit arrival radius again and again and the walk timed out).
            # Freshness uses the full budget from the frame's receipt; the cap
            # limits the hold from the key press (review: a 15-unit cap timed
            # from receipt expired before a frame read 8 ms late could be
            # walked on, and he stood until the timeout).
            unit_time = 1.0 / (WALK_FASTEST * max(1.0, seen["speed"]))
            hold_until = seen["captured"] + WALK_UNCHECKED * unit_time
            cap_until = math.inf
            cap_seconds = math.inf
            if cap is not None:
                # At least MIN_PRESS_S, so the press spans a game update
                # (review: a 6.6 ms pulse at 3x could register nothing).
                cap_seconds = _walk_cap_seconds(cap, seen["speed"])
                cap_until = time.monotonic() + cap_seconds
                hold_until = min(hold_until, cap_until)
            held = seen["held"]
            here = px, py
            wade = None  # units to hold the key for on the way out of the lava he is in
            view = lava_view(obs)
            lava_near = lava_reach(view, here, movement, walk_reach(seen["speed"]))
            if view:
                move = _SECTORS.index(movement) + 1 if movement else 0
                reach = guard_step(seen["speed"])
                if precise and cap is not None and cap <= 110:
                    hold = min(pulse_seconds(seen["speed"]), max(MIN_PRESS_S, max(HOLD_FLOOR, cap) * unit_time))
                    updates = math.ceil((hold + KEY_RELEASE_ALLOWANCE) * GAME_UPDATES) + 1
                    reach = min(reach, updates * WALK_FASTEST * max(1.0, seen["speed"]) / GAME_UPDATES + 10)
                    confirm = True
                from agent.env.navigation import lava_escape_zones
                wet = bool(view.intervals(here, here))
                if lava_walk is not None:
                    launch, heading = lava_walk
                    end_pos = view.end(here, heading, reach)
                    # Every pulse stays on the planned crossing corridor,
                    # with no sidestep into newly visible hazards.
                    ahead = sum((goal - pos) * (end - pos) for goal, pos, end in zip((x, y), here, end_pos))
                    move = heading if (ahead > 0
                                       and walkgraph._segment_gap(here, launch, (x, y)) <= planner.DASH_RADIUS
                                       and view.terrain_clear(here, end_pos)
                                       and planner.RoomGrid.zones_clear(
                                           here, end_pos, lava_escape_zones(obs), escape=True, tight=True)) else 0
                    if move and not wet:
                        remaining = ahead / reach
                        projected = view.end(here, heading, remaining)
                        water = view.intervals(here, projected)
                        if water and (water[-1][1] - water[0][0]) * remaining > planner.MAX_LAVA_WALK:
                            move = 0
                    elif move:
                        water = view.intervals(here, view.end(here, heading, ahead / reach))
                        if water and water[0][0] == 0:
                            # He is to stop on the landing, not behind it.
                            wade = lava_hold(obs, view, here, heading, min(water[0][1] * ahead / reach,
                                                                           ahead / reach - LAVA_LANDING_LAG))
                    if not move and wet:
                        zones = lava_escape_zones(obs)
                        escape = view.escape(here, reach, zones=zones) or view.escape(here, reach)
                        move = escape[1] if escape else heading
                        if escape:
                            wade = lava_hold(obs, view, here, move, escape[0])
                    elif not move:
                        return "crossing_blocked"
                    lava_near = True
                else:
                    zones = lava_escape_zones(obs) if wet else ()
                    original = move
                    escape = view.escape(here, reach, zones=zones) if wet else None
                    move = escape[1] if escape else view.walk_move(here, move, reach, zones=zones)
                    if escape:
                        wade = lava_hold(obs, view, here, move, escape[0])
                    if not move and original and precise and cap is not None and cap <= 110:
                        short_reach = ((math.ceil((MIN_PRESS_S + KEY_RELEASE_ALLOWANCE) * GAME_UPDATES) + 1)
                                       * WALK_FASTEST * max(1.0, seen["speed"]) / GAME_UPDATES + 10)
                        goal = x, y
                        zones = lava_escape_zones(obs)
                        choices = [(math.dist(goal, view.end(here, choice, short_reach / 2)), choice)
                                   for choice in range(1, 9)
                                   if view.walk_move(here, choice, short_reach)
                                   and view.terrain_clear(here, view.end(here, choice, short_reach))
                                   and planner.RoomGrid.zones_clear(
                                       here, view.end(here, choice, short_reach),
                                       zones, escape=True, tight=True)]
                        if choices:
                            distance, choice = min(choices)
                            if distance < math.dist(here, goal):
                                move = choice
                                cap_until = time.monotonic() + MIN_PRESS_S
                movement = _SECTORS[move - 1] if move else None
                lava_near |= bool(move and wet)
            short_hold = None
            if step_ok is not None and movement is not None:
                end_pos = _guarded_pulse_end(here, movement, cap_seconds, seen["speed"])
                if not step_ok(obs, here, end_pos):
                    nudge = (short_guarded and math.dist(here, (x, y)) <= PICKUP_CLEARANCE_SHORT_LEG
                             and _short_guarded_move(here, (x, y), movement, seen["speed"],
                                                    lambda end: step_ok(obs, here, end)))
                    if not nudge:
                        return "step_blocked"
                    movement, short_hold = nudge
                    # Bridge frames can keep retries at the same phase of the
                    # game update. Shift a missed tap before trying it again.
                    if seen.get("last_nudge_origin") == here:
                        _wait(0.5 / GAME_UPDATES)
                    seen["last_nudge_origin"] = here
                    if time.monotonic() >= end:
                        return "step_blocked"
                confirm = True
            if movement is not None and time.monotonic() >= hold_until:
                movement = None  # the frame is already too old to walk on (review): stand
            if movement is not None and stop_at is not None and time.monotonic() >= deadline:
                # Under a shop deadline: no movement after it, even when the
                # frame read that preceded it ran past (Codex review of
                # 05e859e). Walks without one keep their old timing (review of
                # 089016c).
                movement = None
            if movement is not None and held is not None and movement != held:
                # Turning while a key is still held: he may already be well
                # past the frame's position along the held direction. Check
                # the new direction from there too, and if it could reach a
                # trap, stop and settle before turning (review: overshooting
                # a route bend under late frames, the first step of the next
                # leg came 94 units from a plate).
                if (lava_near or must_settle(obs, here)
                        or _overshoot_hits(obs, px, py, held, movement, seen["speed"])):
                    self.c.apply(Action())
                    seen["hold_until"], seen["held"] = None, None
                    settle_after_release()
                    return "settling"
            seen["confirmed"] = movement is not None and (confirm or lava_near
                                                          or _reach_hits(obs, px, py, movement, seen["speed"])
                                                          or _reach_hits(obs, px, py, seen["held"], seen["speed"]))
            if seen["confirmed"]:
                # Confirmed step: one game step, release, then decide again
                # only once he is seen at rest.
                if short_hold is not None:
                    short_end = time.monotonic() + short_hold
                self.c.apply(Action(movement=movement))
                seen["moved_at"] = time.monotonic()
                # Measured live: press (from rest only, review) to the first
                # frame that shows him moving, as evidence for SETTLE_LATENCY.
                if seen["held"] is None:
                    seen["press"] = [time.monotonic(), (px, py), seen["frame"]]
                # The near-target cap limits the pulse too (review: a forced
                # confirmed step after a settle took a full tick past a near
                # bend, again and again until the timeout).
                # Timed from the key-down, never under MIN_PRESS_S (review: the
                # floor was on the cap, timed before apply, so the press itself
                # could be shorter and miss an update).
                pressed_at = seen["moved_at"]
                left = min(pressed_at + pulse_seconds(seen["speed"]),
                           max(min(end, cap_until), pressed_at + MIN_PRESS_S)) - time.monotonic()
                if short_hold is not None:
                    left = min(end, short_end) - time.monotonic()
                elif wade is not None:
                    # Out of the lava first; how near the target is matters after that.
                    left = 0
                    hold_through_lava(obs, here, move, wade,
                                      min(end, pressed_at + LAVA_HOLD_MAX_S / max(1.0, seen["speed"])))
                if left > 0:
                    _wait(left)
                self.c.apply(Action())
                seen["hold_until"], seen["held"] = None, None
                settle_after_release()
                return
            self.c.apply(Action(movement=movement))
            seen["hold_until"] = None if movement is None else hold_until
            seen["held"] = movement
            if movement is not None:
                seen["moved_at"], seen["last_held"] = time.monotonic(), movement
            seen["stepped"] = movement is not None
            limit = min(time.monotonic() + tick, hold_until if movement is not None else end, end)
            left = limit - time.monotonic()
            if left > 0:
                _wait(left)

        # The previous walk may have ended with him still moving (a route
        # bend reached on a late frame): its frames still in flight would put
        # him where he no longer is, so this walk starts with a settle
        # (review: the next leg's first step came 94 units from a plate).
        released = self.__dict__.get("_walk_released_at")
        if released is not None and time.monotonic() - released < 1.0:
            obs0, frame0, speed0, received0 = self._snapshot()
            hero0 = obs0.get("hero") or {}
            hx0, hy0 = hero0.get("x"), hero0.get("y")
            prev = self.__dict__.get("_walk_released_held")
            # Only when the overshoot along the previous walk's direction could
            # bring a trap within reach of this walk's heading (review: with
            # any trap in view, settling every leg of a planned route made it
            # 3-6x slower and ran out its budget). With no known direction or
            # position, any trap in view counts.
            if hx0 is None or hy0 is None or prev is None:
                risky = step_ok is not None or bool(walkgraph.trap_zones(obs0))
            else:
                heading = world_dir_to_movement(x - hx0, y - hy0)
                # A bend in a planned route settles too, traps or not: from a
                # stale frame an overshot waypoint looked reached, the next
                # leg stalled, and the route's link was dropped (review). A
                # straight leg keeps walking.
                risky = (step_ok is not None or heading != prev
                         or _overshoot_hits(obs0, hx0, hy0, prev, heading, speed0 or 1.0))
            if frame0 is not None and risky:
                seen["frame"] = frame0
                seen["settle"] = {"last": frame0, "prev": None, "released": released, "received": received0}
        try:
            while time.monotonic() < deadline:
                self._ensure_safe()  # sleeps below hold keys without sending input (review 026)
                obs = fresh()
                if obs is None:
                    continue
                if met(obs):
                    return True
                if abort is not None and seen["held"] is None and abort(obs):
                    return False
                if seen["hitch"] is not None:
                    # Released through a bridge hitch long enough to stop him:
                    # progress is measured afresh, not read as a wall. Brief
                    # releases (frame jitter at speed 3) keep the stall clock,
                    # or a wall would never be noticed (review).
                    if time.monotonic() - seen["hitch"] > 0.1 / max(1.0, seen["speed"]):
                        stall_t, last_d = time.monotonic(), None
                    seen["hitch"] = None
                if seen.pop("just_settled", False):
                    stall_t, last_d = time.monotonic(), None
                hero = obs.get("hero") or {}
                hx, hy = hero.get("x"), hero.get("y")
                if hx is None or hy is None:
                    return False
                if seen["hold_until"] is not None and must_settle(obs, (hx, hy)):
                    # The key held from open floor could now reach a trap: stop
                    # first, and decide once he is seen at rest (review).
                    self.c.apply(Action())
                    seen["hold_until"], seen["held"] = None, None
                    settle_after_release()
                    continue
                dist = math.hypot(x - hx, y - hy)
                view = lava_view(obs)
                wet = view and view.intervals((hx, hy), (hx, hy))
                if dist <= radius and not wet:
                    return True
                if lava_walk is not None or wet:
                    # Distance to the original waypoint says nothing about an
                    # emergency exit across the nearer bank.
                    outcome = step(world_dir_to_movement(x - hx, y - hy), obs, hx, hy, deadline)
                    if outcome in {"crossing_blocked", "step_blocked"}:
                        return False
                    last_d, stall_t = None, time.monotonic()
                    continue
                near = seen["confirmed"]
                # Confirmed steps cover less ground per decision: a wall is
                # judged over a longer wait there.
                if last_d is not None and last_d - dist < (2 if near else 5):
                    # The stall wait and the sidestep are game time, as the inputs are
                    # (review: at speed 3 a 0.3 s sidestep was 0.9 s of walking).
                    stall_wait = (0.8 if near else 0.4) / max(1.0, seen["speed"])
                    if seen.get("last_nudge_origin") is not None:
                        # A tap shorter than an update can miss. Allow several
                        # settled retries within this leg's original timeout.
                        stall_wait = max(stall_wait, 0.8)
                    if time.monotonic() - stall_t > stall_wait:
                        if not sidestep:
                            return False
                        pot = blocking_pot(obs, hx, hy, x, y)
                        if pot is not None and not self._past_walk_stop():  # no swing after a shop deadline
                            self.c.apply(Action(aim=self._aim_towards(obs, hx, hy, pot["x"], pot["y"])))
                            seen["hold_until"] = None  # movement released for the swing
                            self.c.tap("attack", hold_s=0.06)
                            _wait(0.25 / max(1.0, seen["speed"]))
                            self._ensure_safe()
                        # Sidestep 90 degrees, alternating sides on repeated stalls,
                        # in short inputs each on a fresh frame (review).
                        sign = 1 if (stalls % 2 == 0) else -1
                        side = world_dir_to_movement(-sign * (y - hy), sign * (x - hx))
                        # 0.3 s of game time on open floor; near traps, where each
                        # input is a confirmed step, as many steps as that covers
                        # (review: the time limit allowed one or two, and he
                        # ping-ponged on a wall wider than 50 units).
                        side_end = time.monotonic() + 0.3 / max(1.0, seen["speed"])
                        side_steps = 0
                        # As many confirmed steps as cover the same ground with
                        # the pulse in use (shorter above 1x, review).
                        sidestep_steps = math.ceil(SIDESTEP_CONFIRMED * (PULSE_GAME_S / max(1.0, seen["speed"]))
                                                   / pulse_seconds(seen["speed"]) - 1e-9)
                        settling_start = False  # a settle begun before the first sidestep step
                        while time.monotonic() < deadline and (
                                settling_start or time.monotonic() < side_end or 0 < side_steps < sidestep_steps):
                            sobs = fresh()
                            if sobs is None:
                                continue
                            if settling_start:
                                # The settle is not part of the sidestep: its time starts
                                # now (review: at speed 3 a 0.1 s sidestep ended inside
                                # the 0.12 s settle).
                                settling_start = False
                                side_end = time.monotonic() + 0.3 / max(1.0, seen["speed"])
                            if met(sobs):
                                return True  # e.g. a use prompt on this very frame (review)
                            if abort is not None and seen["held"] is None and abort(sobs):
                                return False
                            sh = sobs.get("hero") or {}
                            sx, sy = sh.get("x"), sh.get("y")
                            if sx is None or sy is None:
                                break
                            if math.hypot(x - sx, y - sy) <= radius:
                                return True  # arrived while stepping aside (review)
                            if seen["hold_until"] is not None and must_settle(sobs, (sx, sy)):
                                # As in the forward walk: stop and settle before
                                # turning near a trap (review).
                                self.c.apply(Action())
                                seen["hold_until"], seen["held"] = None, None
                                settle_after_release()
                                if side_steps == 0:
                                    settling_start = True
                                continue
                            outcome = step(_off_traps(side, sobs, sx, sy, exit_state, seen["speed"]), sobs, sx, sy,
                                           deadline if seen["confirmed"] else min(side_end, deadline))
                            if outcome == "step_blocked":
                                return False
                            if outcome == "settling":
                                # A turn into a trap's reach stopped him first: the
                                # settle is not part of the sidestep (review).
                                if side_steps == 0:
                                    settling_start = True
                                continue
                            if seen["confirmed"]:
                                side_steps += 1
                            elif side_steps:
                                break  # out of reach of traps again: back to the time limit
                        stalls += 1
                        stall_t = time.monotonic()
                        last_d = None  # measure progress afresh from the new position
                        # and the overshoot afresh too: the detour's distance
                        # is not an overshoot (review: repeated confirmed
                        # steps after a sidestep timed out a long walk).
                        closest = math.inf
                        continue  # re-read the position before the next forward input
                else:
                    stall_t = time.monotonic()
                seen["stepped"] = True  # a confirmed step or a settle counts as an attempt
                # Overshoot: he came within a held key's reach of the target
                # and is now further from it than at his closest. Near the
                # target the walk then goes in confirmed steps, so it converges
                # instead of swinging past again (review: at 3x with 60 ms
                # delivery a short leg swung hundreds of units round its
                # target until the timeout). Judged against the closest
                # distance this walk, not the last frame, so a settle in
                # between does not hide it; and only near the target, so a
                # sidestep or a knockback far from it does not slow the rest
                # of the walk (review).
                reach = walk_reach(seen["speed"])
                converge = closest <= reach and dist > closest + 5.0 and dist <= 2 * reach
                closest = min(closest, dist)
                direct = world_dir_to_movement(x - hx, y - hy)
                guarded = _off_traps(direct, obs, hx, hy, exit_state, seen["speed"])
                # The near-target cap applies once this walk has settled or
                # overshot (moved away from the target): capping every leg made
                # 40-unit route legs hold for less than a frame and slowed or
                # timed out planned routes (review).
                capped = (precise and dist < reach) or seen.get("settled") or (last_d is not None and dist > last_d)
                # After a settle, a move the trap guard turned aside goes as a
                # confirmed step: a full hold in the guard's direction carried
                # him past the bend (review: a route bend beside a plate timed
                # out at 3x with 60 ms delivery).
                outcome = step(guarded, obs, hx, hy, deadline, cap=(dist - radius / 2) if capped else None,
                               confirm=converge or (bool(seen.get("settled")) and guarded != direct))
                if outcome == "step_blocked":
                    return False
                # Progress is measured only from forward moves actually sent: a
                # stand on a stale frame is not a wall (review).
                if seen["stepped"]:
                    last_d = dist
                else:
                    last_d, stall_t = None, time.monotonic()
        finally:
            self.c.apply(Action())
            if seen["settle"] is not None:
                self._walk_released_at = seen["settle"]["released"]  # still settling
                self._walk_released_held = seen.get("last_held") or self.__dict__.get("_walk_released_held")
            elif seen.get("moved_at") is not None:
                self._walk_released_at = time.monotonic()  # he may still be moving: the next walk settles first
                self._walk_released_held = seen.get("last_held")
            elif seen.get("settled") or released is None or time.monotonic() - released >= 1.0:
                self._walk_released_at, self._walk_released_held = None, None  # at rest: nothing to settle
            # else: this walk neither moved nor settled (it returned on a
            # stale frame): the previous walk's record stands (review: a leg
            # that ended at once cleared it, and the next bend skipped its
            # settle).
        # A short leg can run out of time before the observation watchdog.
        # Once input is up, wait out the gap so it cannot look like a failed
        # approach. The deadline still caps input throughout the walk.
        latest = self._guard_observations()
        if latest is not None and time.time() - latest.t >= SETTLE_LATENCY:
            frame = latest.frame
            while latest is not None and latest.frame == frame:
                self._ensure_safe()
                _wait(0.025)
                latest = self._guard_observations()
        return False

    def _snapshot(self) -> tuple[dict, int | None, float | None, float]:
        """(visible observation, frame number, game speed, capture time on the
        monotonic clock) from one bridge message; frame and speed None where
        unknown (then the observation comes from obs() and counts as captured
        now)."""
        now = time.monotonic()
        latest = getattr(getattr(self, "bridge", None), "latest_obs", None)
        if self._check_observations is not None:
            self._check_observations(latest)
        data = getattr(latest, "data", None)
        if not isinstance(data, dict) or not isinstance(data.get("obs"), dict):
            return self.obs(), None, None, now
        frame = getattr(latest, "frame", None)
        speed = data.get("speed")
        received = getattr(latest, "t", None)
        # The message's wall-clock receive time, as an age; an old frame keeps
        # its age so it is not walked on (review: a 1.05 s old frame counted
        # as fresh). A negative age (clock trouble) counts as now.
        age = time.time() - received if isinstance(received, (int, float)) else 0.0
        captured = now - age if age >= 0.0 else now
        return (data["obs"],
                frame if isinstance(frame, int) and not isinstance(frame, bool) else None,
                float(speed) if isinstance(speed, (int, float)) and not isinstance(speed, bool) and speed > 0
                else None,
                captured)

    def _ensure_safe(self) -> None:
        check = getattr(self.c, "ensure_safe", None)
        if check is not None:
            check()

    def _aim_towards(self, obs, hx, hy, tx, ty) -> tuple[float, float]:
        theta = math.atan2(-(ty - hy), tx - hx)
        return aim_point(theta, (self.bounds.width, self.bounds.height), {**obs, "hero": {"x": hx, "y": hy}})

    def wake_hud(self, movement: str = "down") -> None:
        """Take one short step. The House hides the combat HUD while the hero
        stands still and redraws it on movement (seen live 2026-11-26)."""
        self._guard_observations()
        try:
            self.c.apply(Action(movement=movement))
            _wait(0.15)
        finally:
            self.c.apply(Action())

    def seek_conversation(self, x: float, y: float, timeout: float = 20.0, *, until=None) -> bool:
        """Follow the exit route until a screen opens or the caller stops the walk.

        Story rooms (A_Story01, Sisyphus) keep their exit locked until the
        hero talks to the character, and the bridge has no in-run NPC rows
        (live 2026-11-27: a run stood 240 s in A_Story01). The character
        stands between the entrance and the exit, so walking to the exit
        with interact pressed meets him; the run loop then reads the dialogue.
        With a stop predicate the walk leaves interaction to the caller.
        """
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            obs = self.obs()
            if obs.get("screens") or (until is not None and until(obs)):
                return True
            self.walk_to(x, y, radius=150, timeout=min(0.6, deadline - time.monotonic()), until=until)
            if until is None:
                self.interact()
                _wait(0.2)
            if self.obs().get("screens"):
                return True
            hx, hy = self.hero_xy()
            if hx is not None and math.hypot(x - hx, y - hy) <= 150:
                break
        return bool(self.obs().get("screens"))

    def search_character(self, visited, refused, deadline, npc_id=None, remembered=()):
        """Look from one viewpoint. False means the aligned map has no more places."""
        first = self.obs()
        visit = self._geometry_visit(first)

        def stop(obs):
            room = obs.get("room") or {}
            doors = obs.get("doors") or ()
            return (self._geometry_visit(obs) != visit or room.get("combat")
                    or room.get("exitsUnlocked") is not False
                    or (obs.get("hero") or {}).get("dead") or None in self._obs_xy(obs)
                    or not characters.clear_view(obs)
                    or not doors or any(d.get("lit") for d in doors)
                    or obs.get("pickupsComplete") is False or collectable_pickups(obs) or obs.get("interactables")
                    or any(npc_id is None or row["id"] == npc_id for row in characters.visible(obs)))

        here = self._obs_xy(first)
        if stop(first) or None in here or time.monotonic() >= deadline:
            return None
        story = "Story" in visit[0]
        grid, mirror = self._geometry_view(first)
        if grid is None:
            # Without a map: to where he was last seen, else in a story room to a door.
            towards = [*remembered] or [(d["x"], d["y"]) for d in first["doors"] if story]
            if towards:
                x, y = min(towards, key=lambda point: math.dist(here, point))
                with self._input_stop(deadline):
                    self.seek_conversation(x, y, until=stop,
                                           timeout=min(CHARACTER_SEARCH_FALLBACK_S, deadline - time.monotonic()))
            return None
        # Trail points are floor he has walked before. Entrances and exits
        # provide viewpoints where there is little or no prior coverage.
        points = {}
        # Trail archives hold world coordinates with no orientation metadata.
        # Use the aligned map alone when the current room is mirrored.
        trails = walkgraph.load_trails().get(visit[0], ()) if mirror is None else ()
        for trail in trails:
            for x, y in trail:
                bucket = (math.floor(x / CHARACTER_SEARCH_STEP), math.floor(y / CHARACTER_SEARCH_STEP))
                points.setdefault(bucket, (x, y))
        exit_anchors = [grid.anchors[d.get("id")] for d in first.get("doors") or ()
                        if d.get("id") in grid.anchors]
        mapped = [*grid.geometry.get("starts", ()), *grid.geometry.get("entrances", ()),
                  *exit_anchors, *CHARACTER_LOOKOUTS.get(visit[0], ())]
        entrances = {planner.transform(tuple(p), mirror) for p in grid.geometry.get("entrances", ())}
        if visit[0] in STORY_LEDGES:
            mapped.append(STORY_LEDGES[visit[0]][1])
        if not story and grid.room_extent is not None:
            # Some chambers have few trails. Sample the map's open floor at
            # about one picture's spacing, leaving route checks to the walker.
            x0, x1, y0, y1 = grid.room_extent
            exterior = grid.room_exterior
            dx, dy = (round(span / planner.CELL) for span in CHARACTER_LOOK_SPAN)
            mapped.extend(planner.centre((cx, cy))
                          for cx in range(x0 + dx // 2, x1, dx)
                          for cy in range(y0 + dy // 2, y1, dy)
                          if (cx, cy) not in grid.cells and (cx, cy) not in exterior)
        candidates = (*points.values(), *(planner.transform(tuple(p), mirror) for p in mapped))

        def separate(point, seen):
            if story:
                return math.dist(point, seen) >= CHARACTER_SEARCH_STEP
            dx = (point[0] - seen[0]) / CHARACTER_LOOK_SPAN[0]
            dy = (point[1] - seen[1]) / CHARACTER_LOOK_SPAN[1]
            return math.hypot(dx, dy) >= 1

        def available(point):
            return point not in visited and refused.get(point, 0) < 2

        nearby = (point for point in candidates if all(separate(point, p) for p in visited)
                  and (separate(point, here) or refused.get(point) == 1
                       and math.dist(point, here) > CHARACTER_SEARCH_RADIUS))
        goal = min((point for point in remembered if available(point)
                    and math.dist(point, here) > CHARACTER_SEARCH_RADIUS),
                   key=lambda point: math.dist(point, here), default=None)
        if goal is None:
            goal = min(filter(available, nearby), key=lambda point: math.dist(point, here), default=None)
        if goal is None:
            return False
        ledge = visit[0] in STORY_LEDGES and in_kitchen(*planner.transform(goal, mirror))
        limit = CHARACTER_SEARCH_LEDGE_S if ledge else CHARACTER_SEARCH_LEG_S
        leg_end = min(deadline, time.monotonic() + limit)

        def walk(retry=False):
            return self._walk_geometry(*goal, CHARACTER_SEARCH_RADIUS, leg_end, until=stop,
                                       recover_off_floor=True, retry=retry, lava_walks=False, rescue_lava=False)

        reached = False
        with self._input_stop(leg_end):
            if not ledge or self.cross_story_ledge(*goal, timeout=leg_end - time.monotonic(),
                                                  until=stop, lava_walks=False):
                reached = walk(retry=True)
                current = self.obs()
                if not reached and not stop(current):
                    if goal in entrances and math.dist(here, goal) <= 2 * CHARACTER_SEARCH_STEP:
                        reached = self.walk_to(*goal, radius=CHARACTER_SEARCH_RADIUS, until=stop,
                                               timeout=max(0.0, leg_end - time.monotonic()))
                    elif visit[0] == "A_Story01" and self._escape_story_stall(
                            self._obs_xy(current), goal, visit, leg_end, stop):
                        reached = walk(retry=True)
        current = self.obs()
        if not stop(current):
            if reached and math.dist(self._obs_xy(current), goal) <= CHARACTER_SEARCH_RADIUS:
                visited.add(goal)
            else:
                # A leg cut short by its time limit can be tried once more. The
                # walkers stop before it when no dash fits in any more.
                cut = time.monotonic() >= leg_end - STORY_LEDGE_HOP_S
                refused[goal] = refused.get(goal, 0) + (1 if cut else 2)
        if self._geometry_visit(current) == visit and (current.get("hero") or {}).get("lava"):
            self.leave_lava()
        return goal

    def leave_lava(self, timeout: float = 4.0) -> bool:
        """Walk to the nearest dry ground if he was left standing in lava.

        A walk that runs out of time on a crossing ends in the lava, and no
        route starts from there, so every later one failed at once too (live122,
        B_Combat06: he burnt through all his lives waiting for a character;
        handoff 300). The seconds are not the caller's: burning costs more than
        a late answer. Returns whether he stands dry."""
        def burning(obs):
            return bool((obs.get("hero") or {}).get("lava"))

        first = self.obs()
        visit = self._geometry_visit(first)

        def busy(obs):
            return (bool((obs.get("room") or {}).get("combat") or obs.get("screens"))
                    or self._geometry_visit(obs) != visit or None in self._obs_xy(obs))

        if not burning(first) or busy(first):
            return not burning(first)
        from agent.env.navigation import AIM_SECTORS, LavaView, lava_escape_zones
        deadline = time.monotonic() + timeout
        refused, faded = set(), 0.0
        while time.monotonic() < deadline:
            obs = self.obs()
            if not burning(obs) or busy(obs):
                break
            here = self._obs_xy(obs)
            grid, mirror = self._geometry_view(obs)
            view = LavaView(obs, grid, mirror)
            if grid is None and not view.centres:
                return False  # nothing tells which way is dry
            dry = not view.intervals(here, here)
            if dry and faded < LAVA_FADE_S:
                _wait(0.1)  # the red edge of the screen outlasts the lava
                faded += 0.1
                continue
            faded = 0.0

            def margin(point):
                at = planner.transform(point, mirror)
                return grid.lava_clearance(at, at, planner.HERO_RADIUS) if grid else planner.HERO_RADIUS

            zones, ways = lava_escape_zones(obs), []
            for move in range(1, AIM_SECTORS + 1):
                narrow = None
                # Where the map calls it dry and he burns on, it is a little off there.
                for reach in range(LAVA_EXIT_OFF_MAP if dry else LAVA_EXIT_STEP, LAVA_EXIT_REACH, LAVA_EXIT_STEP):
                    # Dry there, and for a body's width beyond.
                    point, beyond = view.end(here, move, reach), view.end(here, move, reach + planner.HERO_RADIUS)
                    if (move in refused or not view.terrain_clear(here, beyond)
                            or not planner.RoomGrid.zones_clear(here, beyond, zones, escape=True, tight=True)):
                        break
                    if not view.intervals(point, beyond):
                        room = margin(beyond)
                        if room >= planner.HERO_RADIUS - 1:
                            ways.append((False, reach, -room, move, beyond))
                            narrow = None
                            break
                        narrow = narrow or (True, reach, -room, move, beyond)
                if narrow:
                    ways.append(narrow)
            if not ways:
                break
            *_, move, point = min(ways)
            refused.add(move)  # another way if this one does not get him out
            self.walk_to(*point, radius=8, timeout=deadline - time.monotonic(), sidestep=False, abort=busy,
                         lava_walk=(here, move))
        return not burning(self.obs())

    def talk_to(self, npc_id, x: float, y: float, timeout: float = 12.0, *, gift: bool = False) -> bool:
        """Open a story character's dialogue (the caller has its bridge row).

        Live032 (A_Story01): the approach stopped 118 units from Sisyphus,
        beside his boulder, where no prompt showed, and the run stood 240 s;
        from 55 units on his far side the prompt showed. So: close in until
        his own prompt is drawn, else try points round him, resuming at the
        next untried point on a later call (review of beb7cce: a 12 s budget
        could skip the only usable side on every retry). A stationary
        A_Story01 approach also tries a short step away from its heading
        before replanning (live055). Interact is pressed
        only while his prompt shows, and only a dialogue counts (review: a
        press beside Bouldy or a well opened the wrong screen).

        With `gift`, the gift scene can take over before the talk. Some
        characters cannot be used again once they have talked (UseableOffSource)."""
        deadline = time.monotonic() + timeout
        first = self.obs()
        had_pickups = bool(collectable_pickups(first))
        was_unlocked = (first.get("room") or {}).get("exitsUnlocked") is True

        def prompt(obs=None) -> bool:
            obs = obs if obs is not None else self.obs()
            return any(n.get("id") == npc_id and n.get("usePrompt") for n in characters.policy_rows(obs))

        def dialogue() -> bool:
            return "Dialog" in (self.obs().get("screens") or ())

        def press() -> bool:
            if dialogue():
                return True
            obs = self.obs()
            if (obs.get("screens") or self._geometry_visit(obs) != visit
                    or (obs.get("room") or {}).get("combat") or not prompt(obs)):
                return False
            gifts = self.run_gifts
            if gift and gifts is not None:
                taken = gifts.at_prompt(self, obs, "character", npc_id)
                if taken is not False:
                    return bool(taken)
            sent = self.interact()
            if sent is not False and gifts is not None:
                gifts.ordinary_press("character", npc_id)
            _wait(0.3)
            opened = dialogue()
            if opened and gifts is not None:
                gifts.followed("character", npc_id)
            return opened

        def changed(obs) -> bool:
            # A reward appearing or the exits unlocking mid-walk is the run
            # loop's to handle (Codex review of a8c75b5: Thanatos's reward
            # can spawn while the hero walks to him).
            return ((not had_pickups and bool(collectable_pickups(obs)))
                    or (not was_unlocked and (obs.get("room") or {}).get("exitsUnlocked") is True))

        def place_changed(obs):
            if not characters.tracked_room(obs) or not characters.clear_view(obs):
                return False
            from agent.env.lightning import in_box

            sightings = getattr(self, "_character_sightings", None)
            if sightings is not None and sightings.visit == self._geometry_visit(obs):
                remembered = sightings.places.get(npc_id)
                if remembered is None or math.dist((x, y), remembered) > TALK_RING_MOVED:
                    return True
            current = next((n for n in characters.visible(obs) if n["id"] == npc_id), None)
            if current is None:
                return in_box(characters.picture_box(obs), (x, y))
            return math.dist((x, y), (current["x"], current["y"])) > TALK_RING_MOVED

        def stop(obs) -> bool:
            # End a leg on his prompt, or on any screen opening mid-walk
            # (review of c807fcb: a well screen appearing during a ring leg
            # kept the walk sending input).
            return (prompt(obs) or bool(obs.get("screens")) or changed(obs) or place_changed(obs)
                    or self._geometry_visit(obs) != visit or bool((obs.get("room") or {}).get("combat")))

        def overlay() -> bool:
            screens = self.obs().get("screens") or ()
            return bool(screens) and "Dialog" not in screens

        visit = self._geometry_visit(first)

        def move(px, py, radius, cap):
            # Each leg is capped: a blocked walk would otherwise spend the
            # whole budget (the straight approach stops at his boulder).
            left = min(cap, deadline - time.monotonic())
            if left <= 0 or overlay() or self._geometry_visit(self.obs()) != visit:
                return False
            # A point the planner refused from an earlier position may route
            # from here (review of eb1a2a5: the per-visit failure memory
            # blacklisted the only usable ring point).
            self.__dict__.setdefault("_geometry_failures", set()).discard(
                (visit, px, py))
            # The planner's walk avoids lava, pits and traps where a map
            # exists (review: ring legs used only walk_to's trap guard).
            leg_end = time.monotonic() + left
            reached = self._walk_geometry(px, py, radius, leg_end, until=stop, recover_off_floor=True)
            if reached is not None:
                return reached
            left = leg_end - time.monotonic()  # what the planner left of the cap (Claude review)
            return left > 0 and not overlay() and self.walk_to(px, py, radius=radius, timeout=left, until=stop)

        def approach(px, py, radius, cap):
            start = self.hero_xy()
            reached = move(px, py, radius, cap)
            if not reached:
                self.leave_lava()  # the cap can run out on a crossing
            if reached or visit[0] != "A_Story01":
                return
            obs = self.obs()
            here = self._obs_xy(obs)
            if (None in start or None in here or math.dist(start, here) >= TALK_STALL_DISTANCE
                    or stop(obs) or time.monotonic() >= deadline):
                return
            if self._escape_story_stall(here, (px, py), visit, deadline, stop):
                move(px, py, radius, cap)

        if press():
            return True
        if overlay() or place_changed(self.obs()):
            return False
        rings = self.__dict__.setdefault("_talk_rings", {})
        key = visit, npc_id
        if key in rings and math.dist(rings[key][2], (x, y)) > TALK_RING_MOVED:
            del rings[key]  # he moved: approach him afresh and ring his new place
        if not self.cross_story_ledge(x, y, timeout=deadline - time.monotonic(), until=stop):
            return press()
        if key not in rings:  # the straight approach once per place; retries go round him
            here = self.hero_xy()
            far = math.dist(here, (x, y)) if None not in here else 0.0
            approach(x, y, TALK_RADIUS, max(4.0, far / TALK_PACE))
            if press():
                return True
            if changed(self.obs()) or place_changed(self.obs()):
                return dialogue()
        hx, hy = self.hero_xy()
        if hx is None:
            return False
        if key not in rings:
            rings[key] = [ring_points(x, y, hx, hy, radius=TALK_RING, count=TALK_POINTS), 0, (x, y)]
        points, start, _ = rings[key]
        for k in range(len(points)):
            if time.monotonic() >= deadline:
                break
            index = (start + k) % len(points)
            approach(*points[index], 20, 2.0)
            if press():
                rings[key][1] = index + 1
                return True
            if overlay() or changed(self.obs()) or place_changed(self.obs()):
                # Another screen opened (a well, a pickup), a reward appeared
                # or the exits unlocked: the run loop handles it; this point
                # is not spent (review of eb1a2a5).
                rings[key][1] = index
                return False
            rings[key][1] = index + 1  # a later call resumes after this point
        return dialogue()

    def _escape_story_stall(self, here, target, visit, deadline, stop):
        """Change the first walking heading when the fence defeats a planned leg."""
        obs = self.obs()
        grid, mirror = self._geometry_view(obs)
        if grid is None:
            return False
        # The 055 fence pose was free in the raster. Several planned routes
        # would start with the same up-left input. Try a different heading on floor
        # the local geometry allows, then use the observed pose to replan.
        direct = world_dir_to_movement(target[0] - here[0], target[1] - here[1])
        points = ring_points(*here, *target, radius=TALK_ESCAPE_DISTANCE, count=len(_SECTORS))
        start = planner.transform(here, mirror)

        def interrupted(current):
            return (stop(current) or self._geometry_visit(current) != visit
                    or (current.get("room") or {}).get("combat")
                    or (current.get("hero") or {}).get("dead"))

        for point in points:
            left = deadline - time.monotonic()
            obs = self.obs()
            if left <= 0 or interrupted(obs):
                break
            heading = world_dir_to_movement(point[0] - here[0], point[1] - here[1])
            if heading == direct:
                continue
            end = planner.transform(point, mirror)
            zones = planner.transform_zones(planner.live_zones(obs), mirror)
            if not (grid.terrain_step_clear(start, end)
                    and grid.zones_clear(start, end, zones, escape=True)):
                continue
            self.walk_to(*point, radius=TALK_ESCAPE_RADIUS, timeout=min(0.8, left),
                         until=interrupted, sidestep=False)
            obs = self.obs()
            now = self._obs_xy(obs)
            if interrupted(obs) or None in now:
                break
            if math.dist(now, here) >= TALK_STALL_DISTANCE:
                return True
        return False

    def cross_story_ledge(self, x, y, timeout=12.0, *, until=None, lava_walks=True) -> bool:
        """Dash over the low wall when (x, y) is on its other side.

        True once the hero is on the target's side, or at once when he
        already is or the room has no such wall."""
        obs = self.obs()
        visit = self._geometry_visit(obs)
        ledge = STORY_LEDGES.get(visit[0])
        grid, mirror = self._geometry_view(obs) if ledge else (None, None)
        if grid is None:
            return True
        inside = in_kitchen(*planner.transform((x, y), mirror))

        def across(current):
            here = self._obs_xy(current)
            return None not in here and in_kitchen(*planner.transform(here, mirror)) == inside

        def blocked(current):
            return ((until is not None and until(current)) or self._geometry_visit(current) != visit
                    or bool(current.get("screens"))
                    or current.get("screen") not in (None, "InGameUI") or None in self._obs_xy(current)
                    or (current.get("room") or {}).get("combat") or (current.get("hero") or {}).get("dead"))

        takeoff, landing = (planner.transform(point, mirror) for point in (ledge[:2] if inside else ledge[1::-1]))
        start = planner.transform(ledge[2], mirror) if inside else takeoff
        corners = [planner.transform(point, mirror)
                   for point in (STORY_LEDGE_CORNERS.get(visit[0], ()) if inside else ())]
        movement = world_dir_to_movement(landing[0] - takeoff[0], landing[1] - takeoff[1])
        deadline = time.monotonic() + timeout
        for _ in range(STORY_LEDGE_TRIES):
            obs = self.obs()
            if across(obs):
                return True
            left = deadline - time.monotonic()
            if left <= STORY_LEDGE_HOP_S or blocked(obs):
                return False
            options = {} if lava_walks else {"lava_walks": False, "rescue_lava": False}
            self._walk_geometry(*start, 40, time.monotonic() + left, until=blocked, retry=True, **options)
            x, y = self.hero_xy()  # missing on a load screen; `blocked` below ends the hop then
            if x is not None and y is not None and math.dist((x, y), start) <= STORY_LEDGE_APPROACH:
                for corner in corners:
                    self.walk_to(*corner, radius=STORY_LEDGE_CORNER_RADIUS, until=blocked, sidestep=False,
                                 timeout=min(STORY_LEDGE_CORNER_S, max(0.0, deadline - time.monotonic())))
                # No sidestep: at the wall it would slide him off the takeoff.
                self.walk_to(*takeoff, radius=25, timeout=min(2.0, max(0.0, deadline - time.monotonic())),
                             until=blocked, sidestep=False)
                hx, hy = self.hero_xy()
                if hx is not None and hy is not None and math.dist((hx, hy), takeoff) > STORY_LEDGE_REACH:
                    # live084 and live085: from the start the straight line
                    # runs into the wall corner and the hero stays 112 units
                    # short. The hop that worked (live083b) went round it,
                    # up and then right. The reach check below still decides.
                    self.walk_to(*takeoff, radius=25, timeout=min(2.0, max(0.0, deadline - time.monotonic())),
                                 until=blocked, sidestep=True)
            obs = self.obs()
            if (blocked(obs) or self._past_walk_stop()
                    or deadline - time.monotonic() < STORY_LEDGE_HOP_S):
                return False
            if math.dist(self._obs_xy(obs), takeoff) > STORY_LEDGE_REACH:
                continue
            self._ensure_safe()
            try:
                self.c.apply(Action(movement=movement))
                self.c.tap("dash", hold_s=0.06)
                _wait(0.3)
            finally:
                self.c.apply(Action())
            _wait(0.3)
        return across(self.obs())

    def _known_landing(self, hx: float, hy: float, x: float, y: float) -> bool:
        """The dash's landing (250-400 along the line) is floor the hero has
        stood on and clear of hazards in view (review 028: three blind dashes
        could fall into a pit before the planned route was tried)."""
        obs = self.obs()
        edges = walkgraph.load().get((obs.get("room") or {}).get("name")) or {}
        if not edges or (x == hx and y == hy):
            return False
        # The dash runs along the 8-way movement actually sent, not the exact
        # line to the door (up to 22.5 degrees apart; review 028).
        sector = round(math.atan2(-(y - hy), x - hx) / (math.pi / 4)) % 8
        ux, uy = math.cos(sector * math.pi / 4), -math.sin(sector * math.pi / 4)
        blocked = walkgraph.hazard_cells(obs)
        cells = walkgraph.cells_on_segment((hx + ux * 250, hy + uy * 250), (hx + ux * 400, hy + uy * 400))
        return all(c in edges and c not in blocked for c in cells)

    def dash_towards(self, x: float, y: float, *, takeoff=None, door_target=None, static_view=None):
        """Face the point and dash. Some exits sit across a gap the hero can
        only dash over (live 2026-11-27, A_Combat08A's east door: every walk
        failed, three dashes crossed). Return the validated span for a static
        gap dash during the supplied room visit."""
        static_gap = static_view is not None
        if static_gap:
            self._settle_after_walk()
        span = None
        obs = self.obs() if takeoff is not None else None
        if static_gap and self._geometry_visit(obs) != static_view[0]:
            return
        hx, hy = self.hero_xy() if obs is None else self._obs_xy(obs)
        if hx is None or hy is None:
            return
        movement = world_dir_to_movement(x - hx, y - hy)
        if movement is None:
            return
        if takeoff is None:
            if not self._known_landing(hx, hy, x, y):
                return
        else:
            room = obs.get("room") or {}
            if (room.get("combat") or not allows_geometry_gap_dash(room.get("biome")) or obs.get("screens")
                    or (obs.get("hero") or {}).get("dead")
                    or math.dist((hx, hy), takeoff) > planner.DASH_RADIUS):
                return
            grid, mirror = self._geometry_view(obs)
            if grid is None or movement != world_dir_to_movement(x - takeoff[0], y - takeoff[1]):
                return
            ignored = (grid.target_meshes(planner.transform(door_target, mirror), door=True)
                       if door_target is not None else ())
            launch, landing = planner.transform(takeoff, mirror), planner.transform((x, y), mirror)
            if not static_gap and not grid.gap_crossing(launch, landing, ignored=ignored):
                return
            # Check the controller heading over the measured link length.
            sector = _SECTORS.index(movement)
            length = math.dist(takeoff, (x, y))
            end = hx + length * math.cos(sector * math.pi / 4), hy - length * math.sin(sector * math.pi / 4)
            if not grid.dash_clear(planner.transform((hx, hy), mirror), planner.transform(end, mirror),
                                   ignored=ignored):
                return
            if static_gap:
                if mirror != static_view[1]:
                    return
                start = planner.transform((hx, hy), mirror)
                mapped_sector = sector if mirror is None else (4 - sector) % 8
                validated = grid.static_gap_span(start, mapped_sector)
                if validated is None:
                    return
                near, _, far = validated
                span = near, far
                end = planner.transform(far, mirror)
            hazard_cells = walkgraph.hazard_cells(obs)
            if (any(planner.zone_gap(zone, (hx, hy), end) <= zone[2] + planner.DASH_RADIUS
                    for zone in planner.live_zones(obs))
                    or any(cell in hazard_cells for cell in walkgraph.cells_on_segment((hx, hy), end))):
                return
            self._ensure_safe()
        if self._past_walk_stop():
            return None  # no dash after an enclosing deadline (Codex review of 05e859e)
        try:
            self.c.apply(Action(movement=movement))
            # A measured link starts at the current position. Hold direction
            # through the dash without walking towards the lip beforehand.
            if takeoff is None:
                _wait(0.15)
            if self._past_walk_stop():
                return None  # the direction key took the last of it: release, no dash (review of 089016c)
            self.c.tap("dash", hold_s=0.06)
            if not static_gap:
                _wait(0.45)
        finally:
            self.c.apply(Action())
        if static_gap:
            _wait(0.45)
        return span

    def _past_walk_stop(self) -> bool:
        """True once an enclosing walk_with_detours deadline has passed."""
        stop_at = self.__dict__.get("_walk_stop_at")
        return stop_at is not None and time.monotonic() >= stop_at

    def interact(self) -> bool:
        self._guard_observations()
        return self.c.tap("interact", hold_s=0.08) is not False

    def close_screen(self) -> None:
        """Close the open overlay (Esc), e.g. a shop the hero walked into."""
        self._guard_observations()
        self.c.tap("escape", hold_s=0.08)

    def _frame_after(self, frame, timeout=0.6):
        """The observation of the first frame seen after `frame`, or None."""
        end = time.monotonic() + timeout
        while True:
            _wait(0.02)
            obs, newer, *_ = self._snapshot()
            if newer is not None and (frame is None or newer > frame):
                return obs
            if time.monotonic() >= end:
                return None

    def click_ui(self, x: float, y: float, *, ready=None) -> bool:
        """Click a place of the UI. With `ready(obs)` the click is only sent
        when a frame newer than the settled cursor still fulfils it. False:
        no click was sent."""
        self._guard_observations()
        u, v = ui_to_window(x, y, self.bounds.width, self.bounds.height)
        self.c.apply(Action(aim=(u, v)))
        _wait(0.15)
        self._guard_observations()
        if ready is not None:
            obs = self._frame_after(self._snapshot()[1])
            if obs is None or not ready(obs):
                return False
        self.c.tap("attack", hold_s=0.06)
        return True

    def close_blocking_screens(self, rounds: int = 3) -> bool:
        """Close the screens over which the game opens no pause menu: Escape,
        then the screen's own close button, by turns, each only on a newer
        frame that still shows it in the same visit. True when none is left."""
        def blocking(obs):
            return next((name for name in styx.BLOCKING_SCREENS if name in (obs.get("screens") or ())), None)

        visit = self._geometry_visit(self.obs())
        for attempt in range(2 * rounds):
            obs, frame, *_ = self._snapshot()
            name = blocking(obs)
            if name is None or self._geometry_visit(obs) != visit:
                break

            def showing(seen):
                return name in (seen.get("screens") or ()) and self._geometry_visit(seen) == visit

            button = styx.BLOCKING_SCREENS[name]
            if name == styx.RUN_CLEAR:
                button = styx.RUN_CLEAR_CLICKS[attempt // 2 % len(styx.RUN_CLEAR_CLICKS)]
            if attempt % 2 and button is not None:
                self.click_ui(*button, ready=showing)
            else:
                seen = self._frame_after(frame)
                if seen is None or not showing(seen):
                    continue
                self.close_screen()
            end = time.monotonic() + 1.5
            while showing(self.obs()) and time.monotonic() < end:
                _wait(0.05)
        return blocking(self.obs()) is None

    # -- composite steps ------------------------------------------------------
    def boon_menu_closed(self) -> None:
        """The run loop saw the menu close after a pick: the next menu starts
        clean, even with the same cards (review of 19d3dd9)."""
        self._last_pick = None
        self._refused_picks = {}
        self._rerolled_menu = None

    def reset_boon_rerolls(self) -> None:
        """The House ends the press budget for the previous escape attempt."""
        self._boon_reroll_presses = 0
        self.boon_menu_closed()

    def nonware_pickup_seconds(self) -> float:
        """Time the last collect_pickups call spent on ordinary pickups, which
        the runner's room watchdog still counts (Claude review of 57d93a0)."""
        return self.__dict__.get("_nonware_seconds", 0.0)

    def last_pass_pressed(self) -> bool:
        """Whether the last collect_pickups call pressed interact on anything.
        An unconfirmed press keeps the runner on its pickups (bounded by the
        per-pickup tries) instead of leaving by a lit door (Grok review of
        1fc3f94)."""
        return bool(self.__dict__.get("_pressed_any"))

    def last_pass_pressed_ware(self) -> bool:
        """Whether the last collect_pickups call pressed a ware."""
        return bool(self.__dict__.get("_pressed_ware"))

    def pause_shop_budget(self, seconds: float) -> None:
        """Credit time spent outside shopping, including interruptions."""
        deadline = self.__dict__.get("_shop_deadline")
        if deadline is not None:
            self._shop_deadline = deadline + seconds

    def _reroll_boon(self, obs: dict, log: dict) -> dict | None:
        menu = obs.get("boonMenu") or {}
        subject = menu.get("subject")
        visit = self._geometry_visit(obs)
        key = visit, subject
        presses = getattr(self, "_boon_reroll_presses", 0)
        if (presses >= _MAX_BOON_REROLLS or getattr(self, "_rerolled_menu", None) == key
                or getattr(self, "_last_pick", None) is not None
                or not should_reroll_boon(menu, obs.get("hero") or {},
                                         biome=(obs.get("room") or {}).get("biome"),
                                         use_special=self.use_special)):
            return obs

        def same_menu(seen):
            current = seen.get("boonMenu") or {}
            return self._geometry_visit(seen) == visit and current.get("subject") == subject

        button = menu["reroll"]
        self._rerolled_menu = key  # One attempt even if a later pick is refused or input is interrupted.
        # An interruption can arrive after mouse-down, so reserve the press
        # before touching input. The label shows price and affordability.
        self._boon_reroll_presses = presses + 1
        log.update(before=menu, after=None, dice_left=None, outcome="interrupted")
        if not self.click_ui(button["x"], button["y"],
                             ready=lambda seen: same_menu(seen) and seen.get("boonMenu") == menu):
            self._boon_reroll_presses = presses
            self._rerolled_menu = None
            log.clear()
            return self.obs()

        started = time.monotonic()
        deadline = started + _BOON_REDRAW_TIMEOUT
        settle_until = None
        saw_redraw = False
        while True:
            self._ensure_safe()
            obs = self.obs()
            if not same_menu(obs):
                log["outcome"] = "menu_unavailable"
                return None
            after = obs["boonMenu"]
            cards = after.get("options") or ()
            now = time.monotonic()
            if cards:
                if not saw_redraw and cards != menu["options"]:
                    saw_redraw = True
                    settle_until = now + _BOON_REDRAW_SETTLE
                price = (after.get("reroll") or {}).get("cost")
                confirmed = saw_redraw or price not in (None, button["cost"])
                # Price alone can change while the old cards are still drawn.
                if saw_redraw or now - started >= _BOON_REROLL_TIMEOUT:
                    log.update(after=after, outcome="confirmed" if confirmed else "unconfirmed")
                    if not confirmed or (settle_until is not None and now >= settle_until):
                        return obs
                    if settle_until is None:
                        settle_until = now + _BOON_REDRAW_SETTLE
            else:
                settle_until = None
            if now >= deadline:
                log.update(after=after, outcome="redraw_pending")
                return None
            time.sleep(min(0.05, deadline - now))

    def pick_boon(self, *, reroll_log: dict | None = None) -> dict | None:
        reroll = reroll_log if reroll_log is not None else {}
        obs = self._reroll_boon(self.obs(), reroll)
        if obs is None:
            return None
        hero = obs.get("hero") or {}
        menu = obs.get("boonMenu")
        # Live033: the game refused every click on one hammer card (Double
        # Edge) although it was shown and not locked, and the loop picked it
        # for 240 s; the next card was accepted at once. When the same menu is
        # still open after a pick, that card is set aside for this menu.
        options = (self._geometry_visit(obs),
                   tuple(sorted(str(o.get("name")) for o in (menu or {}).get("options") or ())))
        previous = getattr(self, "_last_pick", None)
        refused = dict(getattr(self, "_refused_picks", {})) if previous is not None and previous[0] == options else {}
        if previous is not None and previous[0] == options:
            refused[previous[1]] = refused.get(previous[1], 0) + 1
        if menu and refused:
            # Untried cards first; when every unlocked card has been refused
            # once, give each one more try (transient input loss), then stop
            # (review of 19d3dd9: exhaustion fell back to card 1 for ever).
            unlocked = [o for o in menu.get("options") or () if not o.get("locked")]
            for limit in (1, 2):
                remaining = [o for o in unlocked if refused.get(o.get("name"), 0) < limit]
                if remaining:
                    menu = {**menu, "options": remaining}
                    break
            else:
                self._refused_picks = refused
                return None
        choice, band, baseline = boon_decision(
            menu, hero.get("traits"), hero=hero, biome=(obs.get("room") or {}).get("biome"),
            use_special=self.use_special)
        forced = choice is None and baseline is not None
        if forced:
            # Every card is one the rules refuse (a Pom offering only Divine
            # Dash, live 2026-11-28; an all-curse Chaos menu), but a boon menu
            # cannot be closed without a pick (UpgradeChoice.lua has no close
            # control; review): take the least harmful card.
            choice = forced_choice(menu, hero.get("traits"))
        if choice is None or choice.get("x") is None or choice.get("y") is None:
            self._refused_picks = refused
            return None
        if reroll:
            # A late redraw during cursor movement can put another card at
            # the same coordinates. Only count a pick if the click was sent.
            def ready(seen):
                return (self._geometry_visit(seen) == options[0]
                        and seen.get("boonMenu") == obs.get("boonMenu"))

            if not self.click_ui(choice["x"], choice["y"], ready=ready):
                return None
        else:
            self.click_ui(choice["x"], choice["y"])
        self._last_pick = options, choice.get("name")
        self._refused_picks = refused
        return {**choice, "band": band, "rarity_first": baseline, "forced": forced}

    def use_interactable(self, kind: str, *, approach: bool = True) -> bool:
        """Approach a ready fountain or cure pool and use its visible prompt."""
        def room_key(obs):
            room = obs.get("room") or {}
            return room.get("name"), room.get("depth")

        def eligible(obs, target_id=None):
            if room_key(obs) != room or obs.get("screens") or obs.get("screen") not in (None, "InGameUI"):
                return []
            hero = obs.get("hero") or {}
            if hero.get("dead") or (kind == "curePool" and not hero.get("poisoned")):
                return []
            return [row for row in obs.get("interactables") or ()
                    if row.get("kind") == kind and row.get("ready") and row.get("id") is not None
                    and (target_id is None or row["id"] == target_id)
                    and (kind != "fountain" or row["id"] not in self._used_fountains)]

        obs = self.obs()
        room = room_key(obs)
        if room != self._fountain_room:
            self._used_fountains.clear()
            self._fountain_room = room
        rows = eligible(obs)
        if not rows:
            return False
        hero = obs.get("hero") or {}
        hx, hy = hero.get("x", 0), hero.get("y", 0)
        target = min(rows, key=lambda row: (not row.get("usePrompt"), math.hypot(row["x"] - hx, row["y"] - hy)))

        def prompt_or_unavailable(obs=None):
            current = eligible(obs if obs is not None else self.obs(), target["id"])
            return not current or current[0].get("usePrompt")

        if not target.get("usePrompt"):
            if not approach:
                return False
            deadline = time.monotonic() + 6
            routed = self._walk_geometry(target["x"], target["y"], 45, deadline,
                                         until=prompt_or_unavailable)
            if not routed:
                self.walk_to(target["x"], target["y"], radius=45, timeout=6, until=prompt_or_unavailable)
        current = eligible(self.obs(), target["id"])
        if not current or not current[0].get("usePrompt"):
            return False
        self.interact()
        if kind == "fountain":
            self._used_fountains.add(target["id"])
        return True

    def _shop_front(self, obs):
        """A_Shop01's counter runs along the visible row of pedestals."""
        if self._geometry_visit(obs)[0] != "A_Shop01":
            return None
        counter = getattr(self, "_shop_counter", None)
        if counter is None:
            slots = sorted((w["x"], w["y"]) for w in obs.get("pickups") or ()
                           if is_ware(w, obs))
            if len(slots) < 2 or slots[0][0] == slots[-1][0]:
                return None
            (ax, ay), (bx, by) = slots[0], slots[-1]
            counter = self._shop_counter = ax, ay, (by - ay) / (bx - ax)
        x, y, slope = counter
        # In either room orientation the customer floor is below the row.
        return lambda point: point[1] >= y + slope * (point[0] - x)

    @staticmethod
    def _ware_ruled_out(ware, obs):
        room = (obs.get("room") or {}).get("name")
        return (ware.get("cost") is not None and bool(ware.get("kind"))
                and not ware_wanted(ware, obs.get("hero"), room, approach=True))

    def _ware_at_arrival(self, ware_id, visit, deadline: float, *, meal_only=False) -> dict:
        obs = self.obs()
        woke_hud = False
        # Allow a fresh frame for the HUD, prompt or camera to settle.
        for _ in range(10):
            ware = next((p for p in obs.get("pickups") or () if p.get("id") == ware_id), None)
            if (self._geometry_visit(obs) != visit or obs.get("screens")
                    or (obs.get("hero") or {}).get("dead")):
                break
            if ware is None:
                if obs.get("pickupsComplete") is not False:
                    break
            elif self._ware_ruled_out(ware, obs) or (meal_only and self._readable_nonfood(ware)):
                break
            left = deadline - time.monotonic()
            if left <= 0:
                break
            if ware is not None and ware.get("usePrompt") is True:
                money = (obs.get("hero") or {}).get("money")
                if money is not None and ware.get("cost") is not None:
                    break
                if money is None and not woke_hud and left >= 0.15:
                    # Nudge into the pedestal so the HUD can redraw while
                    # staying near the prompt. Recheck after releasing input.
                    here = self._obs_xy(obs)
                    if None not in here:
                        movement = world_dir_to_movement(ware["x"] - here[0], ware["y"] - here[1])
                        if movement:
                            with self._input_stop(deadline):
                                self.wake_hud(movement)
                            woke_hud = True
                            obs = self.obs()
                            continue
            _wait(min(0.1, left))
            obs = self.obs()
        return obs

    def _leave_shop_entrance(self, target, deadline, until):
        """Walk off the pre-boss entrance footprint before retrying geometry."""
        obs = self.obs()
        if until(obs):
            return
        grid, mirror = self._geometry_view(obs)
        if grid is None or None in self._obs_xy(obs):
            return

        def on_floor(frame):
            here = self._obs_xy(frame)
            return (None not in here
                    and planner.cell_at(*planner.transform(here, mirror)) not in grid.cells)

        left = deadline - time.monotonic()
        if left > 0 and not on_floor(obs):
            self.walk_to(*target, radius=WARE_APPROACH_RADIUS, timeout=min(0.6, left),
                         until=lambda frame: until(frame) or on_floor(frame))

    @staticmethod
    def _pickup_at(obs, pickup):
        pickup_id = pickup.get("id")
        rows = obs.get("pickups") or ()
        if pickup_id is None:
            return pickup if pickup in rows else None
        return next((p for p in rows if p.get("id") == pickup_id), None)

    def _press_pickup(self, pickup, visit, *, ware=False):
        """Confirm the target disappeared on a newer frame of this visit."""
        if pickup.get("blocking"):
            self._settle_after_walk()
        current, frame, speed, _ = self._snapshot()
        room = current.get("room") or {}
        row = self._pickup_at(current, pickup)
        if (self._geometry_visit(current) != visit or current.get("screen") == "LoadScreen"
                or room.get("combat") or (current.get("hero") or {}).get("dead")
                or current.get("screens") or current.get("boonMenu") or row is None):
            return current, False
        here = self._obs_xy(current)
        if pickup.get("blocking"):
            if None in here or math.dist(here, (row["x"], row["y"])) > BLOCKING_PICKUP_USE_DISTANCE:
                return current, False
        if not ware and None not in here:
            # Interact uses the nearest usable object: with a door nearer, the
            # press goes to the door (live069: key 41, door 33). Grok review
            # of 1fc3f94: a ring stop at 119 from the key and 113 from the
            # door was counted as a collection in the replay. A lit door
            # would even leave the room (Antigravity re-check of 6fd62c6).
            reach = math.dist(here, (row["x"], row["y"]))
            if any(math.dist(here, (d["x"], d["y"])) <= reach for d in current.get("doors") or ()
                   if d.get("x") is not None and d.get("y") is not None):
                return current, False
            # A character's or fountain's drawn prompt means the press goes to
            # it, and its dialogue would pass for the reward's (reviews of 223).
            if any(other.get("usePrompt") for other in (*characters.policy_rows(current),
                                                       *(current.get("interactables") or ()))):
                return current, False
        if ware and self._past_walk_stop():
            return current, False
        gifts = self.run_gifts
        if not ware and row.get("giftTarget") and gifts is not None:
            if gifts.at_prompt(self, current, "boon", row["id"]) is not False:
                return current, False
        if self.interact() is False:
            return current, False
        if gifts is not None and not ware:
            gifts.ordinary_press("boon", pickup.get("id"))
        if ware:
            self._pressed_ware = True
        self._pressed_any = True
        pressed_at = time.monotonic()
        _wait(0.8)
        # The presentation runs in game time (Antigravity re-review of 1fc3f94).
        game_speed = min(max(speed, 0.1), 10.0) if isinstance(speed, (int, float)) and speed > 0 else 1.0
        give_up = pressed_at + max(0.8, PICKUP_CONFIRM_S / game_speed)
        # Only loot (boons, hammers, Poms) opens a menu or dialogue when taken;
        # any other screen means the press hit something else, such as a
        # nearby Well or Pool (Antigravity re-review of 1fc3f94).
        menu_loot = pickup.get("kind") == "loot" and not ware
        while True:
            current, after, _, _ = self._snapshot()
            fresh = frame is not None and after is not None and after > frame
            same_visit = (self._geometry_visit(current) == visit and current.get("screen") != "LoadScreen"
                          and not (current.get("hero") or {}).get("dead"))
            if not same_visit:
                return current, False
            if (fresh and isinstance(current.get("pickups"), list)
                    and current.get("pickupsComplete") is not False
                    and self._pickup_at(current, pickup) is None):
                if gifts is not None and not ware:
                    gifts.followed("boon", pickup.get("id"))
                return current, True
            # A god boon stays in the room's loot list through its pick-up
            # presentation (about 1.8 s at 1x, live069 frames 89631-89667) or
            # its dialogue, until the boon menu opens. A screen opening after
            # the press means it was taken (Antigravity review of 1567bb8).
            opened = current.get("boonMenu") or {"BoonMenu", "Dialog"} & set(current.get("screens") or ())
            if fresh and menu_loot and opened:
                if gifts is not None:
                    gifts.followed("boon", pickup.get("id"))
                return current, True
            if fresh and (current.get("screens") or current.get("boonMenu")):
                return current, False
            if time.monotonic() >= give_up:
                return current, False
            _wait(0.1)

    def _walk_to_blocking_pickup(self, pickup, key, attempt, here, doors=()):
        target = pickup["x"], pickup["y"]
        if attempt == 1:
            return self.walk_with_detours(*target, radius=BLOCKING_PICKUP_WALK_RADIUS, timeout=10,
                                          deadline=time.monotonic() + 25)
        if None in here:
            return False
        # In live069 the hero was already 41 units away when every press
        # failed. Retrying the same radius returned without moving. Try
        # separate sides of the reward while keeping the walk guards active.
        rings = self.__dict__.setdefault("_pickup_rings", {})
        if key not in rings:
            points = ring_points(0, 0, here[0] - target[0], here[1] - target[1],
                                 radius=BLOCKING_PICKUP_RING_RADIUS, count=BLOCKING_PICKUP_RING_POINTS)
            # Interact picks the nearest usable object, so a side nearer to a
            # door than to the pickup can press the door instead (Claude
            # review of 1567bb8: the side that worked live came fifth).
            # live069: every press failed with the door 33 units away and the
            # key 41; the manual pose that worked had them at 103 and 100.
            # Sides closer to the pickup than to every visible door go first,
            # with near-ties (within 5 units) counted on the pickup's side as
            # at that manual pose. The sort is stable, so each group stays
            # nearest to the hero first.
            doors = [(d["x"], d["y"]) for d in doors or ()
                     if d.get("x") is not None and d.get("y") is not None]

            def door_side(offset):
                point = target[0] + offset[0], target[1] + offset[1]
                return any(math.dist(point, door) < BLOCKING_PICKUP_RING_RADIUS - 5 for door in doors)

            rings[key] = sorted(points, key=door_side)
        dx, dy = rings[key][attempt - 2]
        return self.walk_with_detours(target[0] + dx, target[1] + dy, radius=20, timeout=3,
                                      deadline=time.monotonic() + 3, respect_geometry_rejection=True)

    @staticmethod
    def _readable_nonfood(ware):
        return ware.get("cost") is not None and bool(ware.get("kind")) and not ware_is_food(ware)

    def _approach_shop_ware(self, ware, current, visit, walk_deadline, *, meal_only=False):
        room = visit[0]
        target = ware["x"], ware["y"]

        def decided(frame):
            if (self._geometry_visit(frame) != visit or frame.get("screens")
                    or (frame.get("hero") or {}).get("dead")):
                return True
            row = next((w for w in frame.get("pickups") or () if w.get("id") == ware["id"]), None)
            if row is None:
                return frame.get("pickupsComplete") is not False
            return (row.get("usePrompt") is True or self._ware_ruled_out(row, frame)
                    or (meal_only and self._readable_nonfood(row)))

        front = self._shop_front(current)
        others = [(w["x"], w["y"]) for w in current.get("pickups") or ()
                  if w.get("id") != ware["id"] and is_ware(w, current)]

        def prompt_goal(point):
            distance = math.dist(point, target)
            return distance >= 51 and all(distance < math.dist(point, w) for w in others)

        tartarus_shop = room in {"A_Shop01", "A_PreBoss01"}
        with self._input_stop(walk_deadline):
            if room == "A_PreBoss01":
                self._leave_shop_entrance(target, walk_deadline, decided)
            arrived = decided(self.obs())
            if not arrived and (room != "A_Shop01" or front is not None):
                # A bad starting pose should not poison a later
                # approach after moving on to another pedestal.
                arrived = self._walk_geometry(
                    *target, WARE_PROMPT_GOAL if tartarus_shop else WARE_DETAIL_RADIUS,
                    walk_deadline, until=decided, retry=True, walk_ok=front,
                    goal_ok=prompt_goal if tartarus_shop else None, world_goal=True)
            left = walk_deadline - time.monotonic()
            if left > 0 and not decided(self.obs()):
                approached = self.walk_to(*target, radius=WARE_APPROACH_RADIUS,
                                          timeout=left, until=decided)
                arrived = arrived or approached
            arrived = arrived or decided(self.obs())
        return arrived

    def _check_shop_meal(self, purchase, current, visit, candidates, deadline):
        """Return the original purchase if no check is needed, or a meal if found."""
        here = self._obs_xy(current)
        if None in here:
            return purchase, current
        nearby = []
        for pickup in candidates:
            candidate = self._pickup_at(current, pickup)
            if (candidate is not None and is_ware(candidate, current)
                    and ware_meal_candidate(candidate, purchase, current.get("hero"), visit[0])):
                distance = math.dist((purchase["x"], purchase["y"]), (candidate["x"], candidate["y"]))
                if distance <= WARE_NEAR:
                    nearby.append((candidate, distance))
        if not nearby:
            return purchase, current

        # Both legs are sized at the slow shop pace: at full walking speed a
        # snagged return lost the Heart as well as the meal (160 review).
        return_time = max(distance for _, distance in nearby) / WARE_TRAVEL_SPEED + 0.5
        reach_time = min(math.dist(here, (w["x"], w["y"])) for w, _ in nearby) / WARE_TRAVEL_SPEED
        now = time.monotonic()
        check_until = min(now + WARE_WALK_S, deadline - return_time - WARE_PRESS_RESERVE_S)
        if check_until - now < max(0.75, reach_time):
            return purchase, current

        nearby.sort(key=lambda item: (ware_approach_order(item[0]), math.dist(here, (item[0]["x"], item[0]["y"]))))
        for candidate, _ in nearby:
            if time.monotonic() >= check_until:
                break
            if self._approach_shop_ware(candidate, current, visit, check_until, meal_only=True):
                current = self._ware_at_arrival(candidate["id"], visit, check_until, meal_only=True)
            else:
                current = self.obs()
            if (self._geometry_visit(current) != visit or current.get("screens")
                    or (current.get("hero") or {}).get("dead")):
                break
            row = self._pickup_at(current, candidate)
            if (row is not None and row.get("usePrompt") is True
                    and ware_is_food(row) and ware_wanted(row, current.get("hero"), visit[0])):
                # Buy it here even if the purse covers both: walking back to
                # the Heart first may leave no time to return.
                return row, current
        return None, current

    def collect_pickups(self) -> int:
        """Count confirmed pickups, with a separate budget for shop wares."""
        n = 0
        self._nonware_seconds = 0.0
        self._pressed_ware = False
        self._pressed_any = False
        obs = self.obs()
        room = (obs.get("room") or {}).get("name")
        visit = self._geometry_visit(obs)
        tries = self.__dict__.setdefault("_pickup_tries", {})
        pressed = self.__dict__.setdefault("_ware_presses", {})
        skipped = self.__dict__.setdefault("_ware_skipped", set())
        rows = [p for p in collectable_pickups(obs)
                if tries.get((room, p.get("id")), 0)
                < (MAX_BLOCKING_PICKUP_TRIES if p.get("blocking") else MAX_PICKUP_TRIES)
                and (room, p.get("id")) not in skipped
                and pressed.get((room, p.get("id")), 0) < MAX_WARE_PRESSES]
        if not rows:
            # The exits stay shut until a blocking pickup is taken, so there is
            # nothing better than to start again from where he stands now, on
            # the next pass (live111: all tries went by without one press, out
            # of reach, and he stood there for the 240 s limit). Not for ever:
            # a dialogue in between would reset that limit (reviews of 223).
            spent = [p for p in collectable_pickups(obs) if p.get("blocking")
                     and tries.get((room, p.get("id")), 0) >= MAX_BLOCKING_PICKUP_TRIES]
            if spent and self.__dict__.setdefault("_pickup_restarts", 0) < MAX_PICKUP_RESTARTS:
                self._pickup_restarts += 1
                for p in spent:
                    del tries[(room, p.get("id"))]
                    self.__dict__.get("_pickup_rings", {}).pop((room, p.get("id")), None)
                    # A side given up for lack of a route from the old place
                    # may have one from here.
                    failures = self.__dict__.get("_geometry_failures", set())
                    failures -= {key for key in failures if key[0] == visit
                                 and math.dist(key[1:3], (p["x"], p["y"])) <= BLOCKING_PICKUP_RING_RADIUS + 1}

        def priority(pickup, here):
            if not is_ware(pickup, obs):
                return not pickup.get("blocking"), 0, 0
            distance = math.dist(here, (pickup["x"], pickup["y"])) if None not in here else 0
            return True, ware_approach_order(pickup), distance

        current = obs
        deferred = []
        return_to = None
        checked_meal = False
        while rows or deferred or return_to is not None:
            here = self._obs_xy(current)
            returning = return_to is not None
            if returning:
                p, return_to = return_to, None
            else:
                if not rows:
                    rows, deferred = deferred, []
                p = min(rows, key=lambda pickup: priority(pickup, here))
                rows.remove(p)
            row = self._pickup_at(current, p)
            if row is None:
                if not returning or current.get("pickupsComplete") is not False:
                    continue
                # One failed scan does not show that the deferred Heart is
                # gone, so walk back to where it stood.
                row = p
            p = row
            key = (room, p.get("id"))
            if is_ware(p, obs):
                travel = 0.0
                if None not in here:
                    travel = min(WARE_TRAVEL_MAX_S, max(
                        0.0, (math.dist(here, (p["x"], p["y"])) - WARE_NEAR) / WARE_TRAVEL_SPEED))
                if "_shop_deadline" not in self.__dict__:
                    self._shop_deadline = time.monotonic() + SHOP_VISIT_S + travel
                    self._shop_refund = WARE_TRAVEL_MAX_S
                deadline = self._shop_deadline
                approach_end = deadline - WARE_PRESS_RESERVE_S if returning else deadline
                if time.monotonic() >= approach_end:
                    continue
                modern = obs.get("wareLabels") or p.get("ware") or "cost" in p
                walk_deadline = min(approach_end, time.monotonic() + WARE_WALK_S + travel)
                if modern:
                    arrived = self._approach_shop_ware(p, current, visit, walk_deadline)
                else:
                    # An old bridge: 045's detour walk, within the shop budget
                    # (Codex review of 57d93a0: a blocked direct approach left
                    # the meal unbought).
                    arrived = self.walk_with_detours(p["x"], p["y"], radius=60,
                                                     timeout=max(0.0, deadline - time.monotonic()),
                                                     deadline=deadline)
                ready = arrived and time.monotonic() < approach_end
                current = self._ware_at_arrival(p["id"], visit, approach_end) if ready and modern else self.obs()
                if (self._geometry_visit(current) != visit or current.get("screens")
                        or (current.get("hero") or {}).get("dead")):
                    break
                ware = self._pickup_at(current, p)
                # An interrupted walk or an incomplete scan cannot spend a try
                # for a ware whose state we could not establish.
                previous_tries = tries.get(key, 0)
                if ware is not None or current.get("pickupsComplete") is not False:
                    tries[key] = previous_tries + 1
                if returning and (not ready or (ware is not None and ware.get("usePrompt") is not True)):
                    if (ware is not None and tries[key] < MAX_PICKUP_TRIES
                            and not self._ware_ruled_out(ware, current)):
                        return_to = ware
                    continue
                if not ready:
                    # A ware he cannot get to must not use up the next one's time.
                    refund = min(travel, self._shop_refund)
                    self._shop_refund -= refund
                    self._shop_deadline += refund
                    continue
                if ware is None:
                    continue
                if modern:
                    hero = current.get("hero")
                    if self._ware_ruled_out(ware, current):
                        skipped.add(key)
                        continue
                    if ware.get("usePrompt") is not True or not ware_wanted(ware, hero, room):
                        if tries[key] < MAX_PICKUP_TRIES:
                            deferred.append(ware)
                        continue
                elif ware not in collectable_pickups(current):
                    skipped.add(key)
                    continue
                if modern and not checked_meal and room != "D_Hub":
                    try:
                        meal, current = self._check_shop_meal(ware, current, visit, rows + deferred, deadline)
                    except InputOverride:
                        tries[key] = previous_tries
                        raise
                    if (self._geometry_visit(current) != visit or current.get("screens")
                            or (current.get("hero") or {}).get("dead")):
                        break
                    if meal is not ware:
                        checked_meal = True
                    if meal is None:
                        # The first approach reached this purchase. Count
                        # only the return attempts against the retry limit.
                        tries[key] = previous_tries
                        return_to = ware
                        continue
                    ware = meal
                left = deadline - time.monotonic()
                if left <= 0 or (left < WARE_PRESS_RESERVE_S and not (modern and ware_is_food(ware))):
                    continue
                press_key = (room, ware.get("id"))
                if press_key != key:
                    tries[key] = previous_tries
                    tries[press_key] = tries.get(press_key, 0) + 1
                try:
                    with self._input_stop(deadline):
                        _, confirmed = self._press_pickup(ware, visit, ware=True)
                except InputOverride:
                    tries[press_key] -= 1
                    raise
                if self._pressed_ware:
                    pressed[press_key] = pressed.get(press_key, 0) + 1
                return n + int(confirmed)  # choose the next ware with fresh HP and Obols
            attempt = tries.get(key, 0) + 1
            ordinary_started = time.monotonic()
            try:
                if p.get("blocking"):
                    arrived = self._walk_to_blocking_pickup(p, key, attempt, here, current.get("doors"))
                else:
                    arrived = self.walk_with_detours(p["x"], p["y"], radius=PICKUP_WALK_RADIUS, timeout=10)
                # A walk to an off-map side can fail with the hero already in
                # use range; _press_pickup's own distance gate still applies
                # (Claude review of 1567bb8).
                if arrived or p.get("blocking"):
                    current, confirmed = self._press_pickup(p, visit)
                    if self.run_gifts is not None and self.run_gifts.active:
                        return n  # the gift spent no pickup try
                    n += int(confirmed)
                else:
                    current = self.obs()
                tries[key] = attempt
                if (self._geometry_visit(current) != visit or current.get("screens") or current.get("boonMenu")
                        or (current.get("hero") or {}).get("dead")):
                    break
            finally:
                spent = time.monotonic() - ordinary_started
                self._nonware_seconds += spent
                # Ordinary pickups are not shopping: give the time back to a
                # shop budget already running (Claude review of 5affe9f).
                self.pause_shop_budget(spent)
        return n

    @staticmethod
    def _obs_xy(obs):
        hero = obs.get("hero") or {}
        return hero.get("x"), hero.get("y")

    @staticmethod
    def _geometry_visit(obs):
        room = obs.get("room") or {}
        return room.get("name"), room.get("depth")

    def _geometry_view(self, obs):
        visit = self._geometry_visit(obs)
        grid = planner.load(visit[0])
        if grid is None or not grid.cells:
            return None, None
        if visit[0] == "B_Wrapping01" and any(
                door.get("lit") and door.get("id") in grid.boat_interactions for door in obs.get("doors") or ()):
            grid = grid.after_wrapping
        if visit[0] == styx.HUB and self.__dict__.get("_hub_open") == visit:
            grid = styx.open_hub(grid)
        previous = getattr(self, "_planner_alignment", None)
        aligned, mirror = grid.alignment(obs.get("doors") or (),
                                         previous[1] if previous and previous[0] == visit else None,
                                         breakables=obs.get("breakables") or ())
        if not aligned:
            return None, None
        self._planner_alignment = visit, (aligned, mirror)
        return grid, mirror

    def _lava_dash_movement(self, obs, grid, mirror, leg):
        from agent.env.navigation import LavaView

        here = self._obs_xy(obs)
        takeoff, landing = (planner.transform(point, mirror) for point in (leg.takeoff, leg.point))
        movement = world_dir_to_movement(landing[0] - takeoff[0], landing[1] - takeoff[1])
        move = _SECTORS.index(movement) + 1
        view = LavaView(obs, grid, mirror)
        far = view.end(here, move, planner.LAVA_DASH_DISTANCE * planner.LAVA_DASH_FRACTIONS[-1])
        if (math.dist(here, takeoff) <= planner.DASH_RADIUS
                and not view.intervals(here, here)
                and view.dash_clear(here, move, planner.LAVA_DASH_DISTANCE)
                and grid.zones_clear(here, far, planner.live_zones(obs), escape=True, tight=True)):
            return movement
        return None

    def _settle_after_walk(self):
        released = getattr(self, "_walk_released_at", None)
        if released is not None:
            remaining = SETTLE_LATENCY - (time.monotonic() - released)
            if remaining > 0:
                _wait(remaining)

    def _lava_dash(self, visit, leg, mirror):
        self._settle_after_walk()
        obs = self.obs()
        grid, current_mirror = self._geometry_view(obs)
        if (self._geometry_visit(obs) != visit or (obs.get("room") or {}).get("combat")
                or obs.get("screens") or (obs.get("hero") or {}).get("dead")
                or grid is None or current_mirror != mirror or None in self._obs_xy(obs)):
            return False
        movement = self._lava_dash_movement(obs, grid, mirror, leg)
        if movement is None:
            return False
        self._ensure_safe()
        if self._past_walk_stop():
            return False  # no dash after an enclosing deadline (Codex review of 05e859e)
        try:
            self.c.apply(Action(movement=movement))
            if self._past_walk_stop():
                return False  # released in the finally, no dash (review of 089016c)
            self.c.tap("dash", hold_s=0.06)
        finally:
            self.c.apply(Action())
        _wait(0.45)
        return True

    def _walk_geometry(self, *args, rescue_lava=True, **options):
        """`_planned_walk`, which does not end with him standing in lava: the
        callers go on to other walks and waits (handoff 300)."""
        reached = self._planned_walk(*args, **options)
        if rescue_lava and reached is False and (self.obs().get("hero") or {}).get("lava"):
            self.leave_lava()
        return reached

    def _planned_walk(self, x, y, radius, deadline, *, until=None, door=False, boat=False, goal_ok=None,
                      retry=False, walk_ok=None, world_goal=False, recover_unsnapped_start=False,
                      recover_off_floor=False, lava_walks=True, abort=None):
        """Try local geometry, caching failed goals unless retries are enabled.

        `walk_ok` is always in world coordinates. `goal_ok` is in map coordinates
        (the boat callers build it with the mirror) unless `world_goal` is set or
        `walk_ok` is given, in which case it is converted like `walk_ok`.

        Both recoveries step back onto the mapped floor and plan once more.
        `recover_unsnapped_start` does so only when no search could start.
        `recover_off_floor` does so whenever no route is found from a pose
        off that floor: live106 stood beside an island's edge where the narrow
        search could start but led nowhere, and the other searches could not."""
        if deadline <= time.monotonic():
            return None
        obs = self.obs()
        room = obs.get("room") or {}
        if room.get("combat") or obs.get("screens"):
            return None
        visit = self._geometry_visit(obs)
        failures = self.__dict__.setdefault("_geometry_failures", set())
        key = visit, x, y
        if not (boat or retry) and key in failures:
            return False
        grid, mirror = self._geometry_view(obs)
        if grid is None or None in self._obs_xy(obs):
            return None
        target = planner.transform((x, y), mirror)
        narrow = walk_ok is not None
        if goal_ok is not None and (narrow or world_goal):
            # Grok review of 79e3151: A_PreBoss01 passes a world-space goal
            # without walk_ok, so a mirrored room compared map with world points.
            world_goal_ok = goal_ok
            goal_ok = lambda point: world_goal_ok(planner.transform(point, mirror))
        if narrow:
            world_walk_ok = walk_ok
            walk_ok = lambda point: world_walk_ok(planner.transform(point, mirror))

        def remember_failure():
            if not (boat or retry):
                failures.add(key)

        def arrived(current):
            if until is not None and until(current):
                return True
            here = self._obs_xy(current)
            if None in here:
                return False
            mapped = planner.transform(here, mirror)
            return ((goal_ok is None or goal_ok(mapped))
                    and (walk_ok is None or walk_ok(mapped))
                    and grid.arrived(mapped, target, radius, door=door))

        def valid(current):
            return (self._geometry_visit(current) == visit and not (current.get("room") or {}).get("combat")
                    and not current.get("screens") and not (current.get("hero") or {}).get("dead")
                    and None not in self._obs_xy(current) and (abort is None or not abort(current)))

        plan_options = {"report_unsnapped": True} if recover_unsnapped_start else {}
        if not lava_walks:
            plan_options["lava_walks"] = False
        previous_start = None
        corrections = 2  # One correction if the hero settles short of a corner.
        while corrections:
            corrections -= 1
            obs = self.obs()
            if not valid(obs) or deadline <= time.monotonic():
                break
            if arrived(obs):
                return True
            start = planner.transform(self._obs_xy(obs), mirror)
            zones = planner.transform_zones(planner.live_zones(obs), mirror)
            if (start, zones) == previous_start:
                break
            first_plan = previous_start is None
            previous_start = start, zones
            legs = grid.plan(start, target, radius, zones,
                             allow_dash=not narrow and allows_geometry_gap_dash(room.get("biome")),
                             approach=True, door=door, tight=bool(grid.lava_ids), lava_crossing=not narrow,
                             goal_ok=goal_ok, narrow=narrow, walk_ok=walk_ok, **plan_options)
            off_floor = (recover_off_floor and legs is None and planner.cell_at(*start) in grid.cells
                         and not (door and math.dist(start, target) <= OFF_FLOOR_DOOR_DISTANCE))
            if legs is planner.UNSNAPPED_START or off_floor:
                if not first_plan:
                    break
                if off_floor:
                    back = self._leave_pickup_clearance(
                        grid, mirror, start, zones, min(deadline, time.monotonic() + OFF_FLOOR_S),
                        lambda current: valid(current) and not (until is not None and until(current)))
                    if not back and until is not None and until(self.obs()):
                        return True
                else:
                    back = self._leave_pickup_clearance(grid, mirror, start, zones, deadline, valid)
                if back:
                    corrections = 2  # The onward route gets its own corner correction.
                    continue
                break
            if not legs:
                break
            for i, leg in enumerate(legs):
                current = self.obs()
                if not valid(current):
                    break
                if arrived(current):
                    return True
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                here = planner.transform(self._obs_xy(current), mirror)
                zones = planner.transform_zones(planner.live_zones(current), mirror)
                wx, wy = planner.transform(leg.point, mirror)
                if leg.takeoff is not None:
                    if remaining < 0.6:
                        return False
                    if leg.lava_walk:
                        launch = planner.transform(leg.takeoff, mirror)
                        movement = world_dir_to_movement(wx - launch[0], wy - launch[1])
                        if not self.walk_to(wx, wy, radius=planner.WAYPOINT_RADIUS, timeout=min(6, remaining),
                                            lava_walk=(launch, _SECTORS.index(movement) + 1)):
                            break
                    elif grid.lava_ids:
                        if not self._lava_dash(visit, leg, mirror):
                            break
                    elif leg.static_gap:
                        takeoff = planner.transform(leg.takeoff, mirror)
                        door_target = (x, y) if door else None
                        span = self.dash_towards(wx, wy, takeoff=takeoff,
                                                 door_target=door_target, static_view=(visit, mirror))
                        if span is None:
                            # An ordinary waypoint can leave the hero short of
                            # the heading's safe launch window.
                            current = self.obs()
                            if not valid(current) or deadline - time.monotonic() <= 0.6:
                                break
                            here = planner.transform(self._obs_xy(current), mirror)
                            zones = planner.transform_zones(planner.live_zones(current), mirror)
                            if not grid.walk_clear(here, leg.takeoff, zones):
                                break
                            self.walk_to(*takeoff, radius=3, timeout=min(2, deadline - time.monotonic() - 0.6),
                                         until=arrived, precise=True)
                            current = self.obs()
                            if not valid(current) or deadline - time.monotonic() < 0.6:
                                break
                            if arrived(current):
                                return True
                            span = self.dash_towards(wx, wy, takeoff=takeoff,
                                                     door_target=door_target, static_view=(visit, mirror))
                        current = self.obs()
                        if span is not None and valid(current):
                            landed = planner.transform(self._obs_xy(current), mirror)
                            if grid.static_gap_landed(landed, *span):
                                corrections = 2
                            else:
                                remember_failure()
                                return False
                        # The next leg must start at the observed landing.
                        break
                    else:
                        self.dash_towards(wx, wy, takeoff=planner.transform(leg.takeoff, mirror),
                                          door_target=(x, y) if door else None)
                    hx, hy = self.hero_xy()
                    if hx is None or hy is None or math.dist((hx, hy), (wx, wy)) > 2 * planner.DASH_RADIUS:
                        if grid.lava_ids:
                            # The dash changed the starting bank or pose. Give
                            # the onward route its own corner correction.
                            if None not in (hx, hy) and math.dist((hx, hy), self._obs_xy(current)) > planner.DASH_RADIUS:
                                corrections = 2
                            break
                        remember_failure()
                        return False
                else:
                    launch = (grid.lava_ids and i + 1 < len(legs) and legs[i + 1].takeoff == leg.point)
                    if narrow:
                        clear = (walk_ok(leg.point) and grid.terrain_step_clear(here, leg.point)
                                 and grid.zones_clear(here, leg.point, zones, escape=i == 0, tight=True))
                    else:
                        clear = grid.walk_clear(here, leg.point, zones, escape=i == 0, tight=bool(grid.lava_ids))
                    if not clear and grid.lava_ids:
                        clear = (grid.terrain_step_clear(here, leg.point, include_lava=False)
                                 and not any(grid.lava_intervals(here, leg.point))
                                 and grid.zones_clear(here, leg.point, zones, escape=i == 0, tight=True))
                    if not clear and i and legs[i - 1].takeoff is None and not (narrow or grid.lava_ids):
                        # He counts as there within WAYPOINT_RADIUS of a bend,
                        # and a wall can cover the next leg from beside it.
                        # Planning again gives the same bend, so every walk
                        # ended where he stood (live129, C_Story01: 13 units
                        # short, twelve approaches in two seconds). Go onto it.
                        bend = legs[i - 1].point
                        if (3 < math.dist(here, bend) <= 2 * planner.WAYPOINT_RADIUS
                                and grid.walk_clear(here, bend, zones, escape=True)):

                            def pulse_clear(seen, a, b):
                                # The whole reach of each short step: a held key
                                # runs past a point this near (Codex's review: 55
                                # units, into a pit).
                                a, b = planner.transform(a, mirror), planner.transform(b, mirror)
                                hazards = planner.transform_zones(planner.live_zones(seen), mirror)
                                return (valid(seen) and not any(grid._intersecting_polygons(a, b))
                                        and grid.zones_clear(a, b, hazards, escape=True, tight=True))

                            self.walk_to(*planner.transform(bend, mirror), radius=3, until=arrived, sidestep=False,
                                         timeout=min(1.0, remaining), step_ok=pulse_clear, short_guarded=True)
                            current = self.obs()
                            if not valid(current):
                                break
                            if arrived(current):
                                return True
                            remaining = deadline - time.monotonic()
                            if remaining <= 0:
                                break
                            here = planner.transform(self._obs_xy(current), mirror)
                            zones = planner.transform_zones(planner.live_zones(current), mirror)
                            clear = grid.walk_clear(here, leg.point, zones)
                    if not clear:
                        break
                    # A final approach may end at a point beside the target.
                    # Stop when the caller's interaction radius and sight both hold.
                    reach = radius if leg.point == target else min(radius, planner.WAYPOINT_RADIUS)
                    if door and grid.lava_ids and i == len(legs) - 1 and leg.point != target:
                        # The waypoint tolerance must not end a boat approach
                        # farther from the interaction centre than its use range.
                        reach = min(reach, max(3.0, radius - math.dist(leg.point, target)))
                    if goal_ok is not None and i == len(legs) - 1 and leg.point != target:
                        # A retry pose must actually be reached: a 15-unit
                        # waypoint tolerance stopped 14 units into a 27-unit leg,
                        # short of the 20-unit separation, and the same waypoint
                        # was planned again until the budget ran out (fresh
                        # Codex review of 0cb5d5a).
                        reach = min(reach, 3.0)
                    budget = min(remaining, 6.0)
                    near_lava = grid.lava_ids and grid.lava_clearance(leg.point, leg.point, 60) < 60
                    options = {"precise": True} if launch or near_lava or narrow else {}
                    if abort is not None:
                        options["abort"] = lambda current: not valid(current)
                        options["sidestep"] = False

                        def checked_step(seen, a, b):
                            a, b = planner.transform(a, mirror), planner.transform(b, mirror)
                            hazards = planner.transform_zones(planner.live_zones(seen), mirror)
                            return valid(seen) and grid.walk_clear(a, b, hazards)

                        options["step_ok"] = checked_step
                        options["short_guarded"] = True
                    until_leg = arrived
                    walk_radius = 8 if launch else reach
                    if launch and not legs[i + 1].lava_walk:
                        dash_leg = legs[i + 1]
                        bank_since = None

                        def reached_dash_bank(current):
                            return arrived(current) or (valid(current) and self._lava_dash_movement(
                                current, grid, mirror, dash_leg))

                        def abort_dash_bank(current):
                            nonlocal bank_since
                            if not valid(current):
                                return True
                            distance = math.dist(self._obs_xy(current), (wx, wy))
                            if distance <= 1.0:
                                return True  # settled at the planned point and launch still fails
                            now = time.monotonic()
                            if bank_since is None and distance <= planner.DASH_RADIUS:
                                bank_since = now
                            # Allow several confirmed nudges from a short
                            # or overshot pose before replanning the bank.
                            return bank_since is not None and now - bank_since >= 1.0

                        until_leg = reached_dash_bank
                        options["abort"] = abort_dash_bank
                        # A pose a few units short can put the short dash
                        # landing in lava. Wait for the launch check itself.
                        walk_radius = 0
                    if not self.walk_to(wx, wy, radius=walk_radius,
                                        timeout=budget, until=until_leg, **options):
                        stopped = self.obs()
                        # Remember the target as failed only for a real stall: the
                        # leg had a usable budget and made no progress. A leg that
                        # started with less than that, cut short by the caller's
                        # deadline, says nothing about the route (review of 72c4b89).
                        # walk_to returns False on timeout, and the budget is the time
                        # left whenever that is under 6 s, so the deadline itself
                        # cannot tell a stall from a cut (review of 1d17368).
                        stalled = budget >= GEOMETRY_LEG_MIN_S
                        if not valid(stopped):
                            return False
                        end = planner.transform(self._obs_xy(stopped), mirror)
                        if stalled and math.dist(here, leg.point) - math.dist(end, leg.point) < 5:
                            remember_failure()
                        if grid.lava_ids and end != here:
                            break
                        return False
            current = self.obs()
            if (valid(current) and arrived(current)) or (abort is None and until is not None and until(current)):
                return True
        if valid(self.obs()) and time.monotonic() < deadline:
            remember_failure()
        return False

    def _leave_pickup_clearance(self, grid, mirror, start, zones, deadline, valid):
        def mapped(obs):
            return planner.transform(self._obs_xy(obs), mirror)

        def clear(a, b, hazards):
            return (not any(grid._intersecting_polygons(a, b))
                    and grid.zones_clear(a, b, hazards, escape=True, tight=True))

        def step_ok(obs, here, end):
            a, b = planner.transform(here, mirror), planner.transform(end, mirror)
            hazards = planner.transform_zones(planner.live_zones(obs), mirror)
            return valid(obs) and clear(a, b, hazards)

        def edge_clear(here, point, retry=True):
            if (point in tried or (planner.cell_at(*here), point) in tried
                    or (not retry and point in failed_exits)
                    or here == point or not clear(here, point, zones)):
                return False
            world_start = planner.transform(here, mirror)
            world_goal = planner.transform(point, mirror)
            heading = world_dir_to_movement(world_goal[0] - world_start[0], world_goal[1] - world_start[1])
            distance = math.dist(here, point)
            cap = _walk_cap_seconds(distance, speed)

            def pulse_clear(end):
                return clear(here, planner.transform(end, mirror), zones)

            return (pulse_clear(_guarded_pulse_end(world_start, heading, cap, speed))
                    or (planner.cell_at(*point) in grid.cells
                        and distance <= PICKUP_CLEARANCE_SHORT_LEG
                        and _short_guarded_move(world_start, world_goal, heading, speed, pulse_clear) is not None))

        # Exclude failed targets for the rest of this attempt. Retreating
        # across a cell boundary can leave the same obstruction in the way.
        tried = set()
        failed_exits = set()
        origin = planner.cell_at(*start)
        _, _, speed, _ = self._snapshot()
        speed = speed or 1.0
        path = deque()
        for attempt in range(PICKUP_CLEARANCE_ATTEMPTS):
            if time.monotonic() >= deadline:
                break
            if not path:
                # Untried exits first; retry a failed exit from a new cell
                # only when no route to an untried one remains.
                legs = PICKUP_CLEARANCE_ATTEMPTS - attempt
                path.extend(grid.clearance_path(start, origin, lambda a, b: edge_clear(a, b, retry=False), legs)
                            or grid.clearance_path(start, origin, edge_clear, legs))
            left = deadline - time.monotonic()
            if not path or left <= 0:
                break
            point = path.popleft()
            # Landing up to half a minimum pulse away can be the closest
            # achievable pose at high speed.
            minimum_reach = timed_pulse_reach(MIN_PRESS_S, speed, sampled=True, margin=0)
            centre_radius = max(PICKUP_CLEARANCE_CENTRE_RADIUS, minimum_reach / 2)

            def reached(obs):
                if not valid(obs):
                    return False
                here = mapped(obs)
                if planner.cell_at(*here) not in grid.cells:
                    return True
                if not path or math.dist(here, point) > centre_radius:
                    return False
                if edge_clear(here, path[0]):
                    return True
                if here == start:
                    return False
                # The pulse can land on a different side of the bend.
                # Replan there if the landing opens another route.
                alternate = grid.clearance_path(
                    here, origin, lambda a, b: b != point and edge_clear(a, b), len(path))
                if not alternate:
                    return False
                path.clear()
                path.extend(alternate)
                return True

            # A bend is usable only once the observed pose can begin the
            # next leg. Entering the near edge can leave a corner in the way.
            arrived = self.walk_to(*planner.transform(point, mirror), radius=0,
                                   timeout=min(left, PICKUP_CLEARANCE_LEG_S), until=reached,
                                   abort=lambda obs: not valid(obs), precise=True, sidestep=False,
                                   step_ok=step_ok, short_guarded=planner.cell_at(*point) in grid.cells)
            obs, _, observed_speed, _ = self._snapshot()
            if not valid(obs):
                break
            here = mapped(obs)
            if planner.cell_at(*here) not in grid.cells:
                return True
            # A free-floor exit that failed from this cell can still be
            # reached through a bend; only a failed bend is excluded outright.
            if planner.cell_at(*point) in grid.cells:
                tried.add(point)
            else:
                tried.add((planner.cell_at(*start), point))
                failed_exits.add(point)
            if not arrived:
                path.clear()
            live_zones = planner.transform_zones(planner.live_zones(obs), mirror)
            if live_zones != zones or (observed_speed and observed_speed != speed):
                path.clear()
            start, zones, speed = here, live_zones, observed_speed or speed
        return False

    def walk_planned(self, x: float, y: float, radius: float = 110.0, total_timeout: float = 25.0,
                     deadline: float | None = None) -> bool:
        """Follow a path over floor the hero has walked before (walkgraph).

        Bounded overall: each waypoint has 4 s, and a long path used to take
        minutes when its waypoints kept stalling (live 2026-11-27).

        `total_timeout` starts after the hero read and the graph load, as
        before. An absolute `deadline` (time.monotonic), when given, caps the
        whole call, setup included (Codex review of d6cc4a4: setup ran past
        the shop deadline; review of 74a0c49: callers without a deadline keep
        their old timing)."""
        hard = deadline
        hx, hy = self.hero_xy()
        room = (self.obs().get("room") or {}).get("name")
        if hx is None or not room:
            return False
        edges = walkgraph.load().get(room) or {}
        deadline = time.monotonic() + total_timeout
        if hard is not None:
            deadline = min(deadline, hard)
        # The trail gets half the budget when the graph has a route to fall
        # back on, all of it when not (review: half cut a 1.1 s trail at 1.0 s
        # with no graph route).
        if time.monotonic() >= deadline:
            return False
        graph_route = walkgraph.plan(edges, hx, hy, x, y, spacing=walkgraph.CELL,
                                     blocked=walkgraph.hazard_cells(self.obs()))
        if time.monotonic() >= deadline:  # planning may use up the rest (review of 74a0c49)
            return False
        if self._walk_trail(room, x, y, radius, deadline, share=TRAIL_SHARE if graph_route else 1.0):
            return True
        for _ in range(MAX_REPLANS):
            # A replan only while time is left, before and after the search
            # (Codex review of b4f7fe0: a replan after the trail ran 0.4 s on).
            if time.monotonic() >= deadline:
                return False
            hx, hy = self.hero_xy()
            if hx is None:
                return False
            # Every cell of the path: thinning to 150-unit points cut the
            # corners the graph routes round (live 2026-11-27, A_Combat08A).
            waypoints = walkgraph.plan(edges, hx, hy, x, y, spacing=walkgraph.CELL,
                                       blocked=walkgraph.hazard_cells(self.obs()))
            if not waypoints or time.monotonic() >= deadline:
                return False
            previous = (hx, hy)
            blocked = False
            for wx, wy in waypoints:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                sx, sy = self.hero_xy()
                source = None if sx is None else walkgraph.cell(sx, sy)
                # 20 units: inside the waypoint's 50-unit cell, so the next
                # link starts from the cell it belongs to (review).
                target = walkgraph.cell(wx, wy)

                def entered(obs=None, target=target) -> bool:
                    hero = (obs or {}).get("hero") or {} if obs is not None else {}
                    hx, hy = (hero.get("x"), hero.get("y")) if obs is not None else self.hero_xy()
                    return hx is not None and hy is not None and walkgraph.cell(hx, hy) == target

                if not self.walk_to(wx, wy, radius=20, timeout=min(2.5, remaining), until=entered):
                    # That link may cross a wall the grid could not see. Count
                    # it only for a real try that started in the link's own
                    # cell, not a budget too short to move (review); then plan
                    # again from here.
                    if remaining >= 2.0 and source == walkgraph.cell(*previous):
                        walkgraph.block(edges, previous, (wx, wy))
                    blocked = True
                    break
                previous = (wx, wy)
            else:
                remaining = deadline - time.monotonic()
                return remaining > 0 and self.walk_to(x, y, radius=radius, timeout=min(6.0, remaining))
            if not blocked:
                return False
        return False

    def new_visit(self) -> None:
        """Forget per-visit walking memory; the run loop calls this on every
        room change (review: a later visit at the same depth kept it)."""
        self._failed_trail_cells = {}  # cell -> time a trail leg stalled there
        self._trail_visit = None
        self._planner_alignment = None
        self._geometry_failures = set()
        # Pickup tries are per visit too: keyed by room and id they outlived
        # the visit, and the opening room's boon (the same id every escape)
        # was never collected after a few escapes; live 2026-11-28 the room
        # watchdog then ended PPO cycle 2 in RoomOpening.
        self._pickup_tries = {}
        self._pickup_rings = {}
        self._pickup_restarts = 0
        self.fishing_tried = False
        self.fishing_until = 0.0
        self.__dict__.pop("_shop_deadline", None)
        self._ware_skipped = set()
        self._shop_counter = None
        self._ware_presses = {}  # the pre-boss wares have the same ids every escape
        self._door_presses = {}
        self._door_walk_failures = {}
        self._talk_rings = {}
        self._hub_open = None
        self._far_presses = {}

    def _walk_trail(self, room: str, x: float, y: float, radius: float, deadline: float,
                    share: float = TRAIL_SHARE) -> bool:
        """Follow a stretch of the hero's own walked trail towards (x, y), as
        the combat navigator does. Live 2026-11-28 (A_Combat08A): the cell
        graph linked across a low wall in front of the east door, the door
        walk failed twice and the room watchdog ended the evaluation, while a
        walked trail went round the wall. False if no trail serves or a leg
        stalls; the caller then plans over the graph."""
        hx, hy = self.hero_xy()
        trails = walkgraph.load_trails().get(room) or []
        if hx is None or not trails:
            return False
        obs = self.obs()
        here = obs.get("room") or {}
        # Trails are walked backwards only where the floor has no one-way
        # drops (review): Tartarus and the House.
        reverse = here.get("biome") == "Tartarus" or bool(here.get("house"))
        # Bounded against the straight distance, and given only part of the
        # budget, so the graph keeps time to try (review: a 34,688-unit trail
        # in A_Combat03 used the whole 25 s; the graph reached it in 2 s).
        # Stretches that stalled earlier in this room visit are not offered
        # again (review: take_door retries re-picked the same stalled stretch).
        visit = (room, here.get("depth"))
        if self.__dict__.get("_trail_visit") != visit:
            # Only the trail's own memory: pickup tries are reset by the run
            # loop's new_visit, not by the first trail walk of a visit (review).
            self._failed_trail_cells, self._trail_visit = {}, visit
        # Cells where a trail leg stalled after a full try this visit: routes
        # through them are not offered again, other stretches from the same
        # start still are (review: a whole anchor was blacklisted).
        failed = self._failed_trail_cells
        # A stall is held against its cell only for a while: a passing enemy
        # can block a corridor that is the only way (review); with no route
        # left, the stalled cells are tried again.
        cooling = {c for c, at in failed.items() if time.monotonic() - at < TRAIL_FAIL_COOLDOWN}
        limit = TRAIL_STRETCH * math.dist((hx, hy), (x, y)) + TRAIL_SLACK
        hazards = walkgraph.hazard_cells(obs)
        route = walkgraph.trail_route(trails, (hx, hy), (x, y), goal_radius=max(radius, 120.0),
                                      blocked=hazards | cooling, reverse=reverse, max_length=limit)
        if not route and cooling:
            route = walkgraph.trail_route(trails, (hx, hy), (x, y), goal_radius=max(radius, 120.0),
                                          blocked=hazards, reverse=reverse, max_length=limit)
        if not route:
            return False
        trail_deadline = time.monotonic() + share * max(0.0, deadline - time.monotonic())
        # The saved trail is already thinned to about 40 units: every point is
        # a leg, so no corner is cut (review); the anchor is skipped when the
        # hero is already on it.
        legs = [point for k, point in enumerate(route) if k or math.dist(point, (hx, hy)) > 20.0]
        if not legs or math.dist(legs[-1], (x, y)) > 1.0:
            legs.append((x, y))  # the final approach

        def clear(a, b) -> bool:
            # From a fresh view each leg: the leg as walked, not just its saved
            # points, stays out of every armed trap zone (planning radius, a
            # margin over the true trigger; review: an 8-way walk between two
            # clear samples passed 95 from a plate), and its cells are free of
            # hazards that armed since the route was chosen (review).
            now = self.obs()
            hazards = walkgraph.hazard_cells(now)
            if any(c in hazards for c in walkgraph.cells_on_segment(a, b)):
                return False
            return all(walkgraph._segment_gap((zx, zy), a, b) > zr for zx, zy, zr in walkgraph.trap_zones(now))

        for i, (wx, wy) in enumerate(legs):
            final = i == len(legs) - 1
            remaining = trail_deadline - time.monotonic()
            here_xy = self.hero_xy()
            if remaining <= 0 or here_xy[0] is None or not clear(here_xy, (wx, wy)):
                return False
            limit = 6.0 if final else 2.5
            if not self.walk_to(wx, wy, radius=radius if final else 30, timeout=min(limit, remaining)):
                if remaining >= limit and not final:
                    failed[walkgraph.cell(wx, wy)] = time.monotonic()  # a full try, not a budget cut short (review)
                return False
        return True

    def walk_with_detours(self, x: float, y: float, radius: float = 110.0, timeout: float = 20.0,
                          deadline: float | None = None, *, respect_geometry_rejection: bool = False) -> bool:
        """walk_to, then try waypoints beside the straight line if it stalls.

        Live 2026-11-27: after gifting Achilles in the Great Hall, the straight
        walk to the bedroom door stalled on the hall furniture for 30 minutes.

        `deadline` (time.monotonic) bounds the whole attempt, every stage
        included; without it each stage keeps its own limit as before. The
        shop passes its budget here (Codex review of 5affe9f: the stages ran
        past the shop deadline).

        Pickup ring retries stop on a geometry rejection so the next attempt
        can try another side. If geometry is unavailable, they use the usual
        fallback.
        """
        if deadline is not None:
            # Every walk below this call stops at the deadline, whatever
            # relative timeout it was handed (Codex review of 05e859e), and
            # every input below it goes through a gate that turns a press
            # after the deadline into a release (Codex reviews of 089016c and
            # 344f625: checks placed before slow steps let presses through a
            # few milliseconds late). Planning and searches can still start
            # just after it; they send no input and take milliseconds.
            with self._input_stop(deadline) as stop:
                return self._walk_with_detours(x, y, radius, timeout, stop, respect_geometry_rejection)
        return self._walk_with_detours(x, y, radius, timeout, deadline, respect_geometry_rejection)

    @contextlib.contextmanager
    def _input_stop(self, deadline: float):
        """Within the block, no walk outlasts `deadline` (time.monotonic) and
        no press reaches the controller after it; nested blocks keep the
        earlier stop. Yields that stop. The stage budgets below use it too
        (Antigravity review of 607977f: a looser inner deadline was used)."""
        outer = self.__dict__.get("_walk_stop_at")
        stop = deadline if outer is None else min(outer, deadline)
        controller = self.__dict__.get("c")
        self._walk_stop_at = stop
        if controller is not None:
            self.c = _StopGate(controller, stop)
        try:
            yield stop
        finally:
            self._walk_stop_at = outer
            if controller is not None:
                self.c = controller

    def _walk_with_detours(self, x, y, radius, timeout, deadline, respect_geometry_rejection) -> bool:
        def left(limit, now=None):
            if deadline is None:
                return limit
            return min(limit, deadline - (time.monotonic() if now is None else now))

        # Each stage reads the clock once and passes that same value on, so a
        # stage never starts with a non-positive timeout or a deadline past
        # the shop's (Codex reviews of d6cc4a4 and 74a0c49).
        now = time.monotonic()
        limit = left(timeout, now)
        if limit <= 0:
            return False
        routed = self._walk_geometry(x, y, radius, now + limit,
                                     recover_unsnapped_start=respect_geometry_rejection)
        if routed:
            return True
        if respect_geometry_rejection and routed is False:
            return False
        limit = left(timeout)
        if limit > 0 and self.walk_to(x, y, radius=radius, timeout=limit):
            return True
        limit = left(25.0)
        if limit > 0 and self.walk_planned(x, y, radius=radius, total_timeout=limit, deadline=deadline):
            return True
        hx, hy = self.hero_xy()
        if hx is None:
            return False
        for wx, wy in detour_points(hx, hy, x, y):
            limit = left(5)
            if limit <= 0:
                return False
            self.walk_to(wx, wy, radius=100, timeout=limit)
            limit = left(8)
            if limit > 0 and self.walk_to(x, y, radius=radius, timeout=limit):
                return True
        return False

    def _boat_goal(self, obs, door, mirror):
        key = self._geometry_visit(obs), door["id"]
        previous = getattr(self, "_boat_press_poses", {}).get(key)
        if previous is None:
            return None
        previous = planner.transform(previous, mirror)
        return lambda point: math.dist(point, previous) >= planner.HERO_RADIUS

    def _boat_choice(self, obs):
        """Prefer a lit boat with fewer misses this visit, then a dry route.

        `take_door` already records a boat it chose and failed to use. Within
        one miss count the search is the old one: a plan that stays off the
        magma, then a crossing, and among those the higher door score and the
        nearer boat. A boat with no route is skipped, so another lit boat is
        still tried (handoff 082)."""
        grid, mirror = self._geometry_view(obs)
        here = self._obs_xy(obs)
        if grid is None or None in here or not grid.boat_interactions:
            return None
        boats = [door for door in obs.get("doors") or ()
                 if door.get("lit") and door.get("reward") != "TrialUpgrade"
                 and door.get("id") in grid.boat_interactions]
        boats.sort(key=lambda door: (-door_score(door, obs), math.dist(here, (door["x"], door["y"]))))
        missed = self.__dict__.setdefault("_door_walk_failures", {}).get(self._geometry_visit(obs)) or {}
        groups = {}
        for door in boats:
            groups.setdefault(missed.get(self._door_key(door), 0), []).append(door)
        start = planner.transform(here, mirror)
        zones = planner.transform_zones(planner.live_zones(obs), mirror)
        for count in sorted(groups):
            chosen = self._boat_route(obs, grid, mirror, start, zones, groups[count])
            if chosen is not None:
                return chosen
        return None

    def _boat_route(self, obs, grid, mirror, start, zones, boats):
        """The first dry route in `boats`, else a crossing, else a magma walk.

        A much better boat (BOAT_CROSSING_GAIN) is worth a dash across the
        lava, not a walk through it: live114 and live118 took Darkness and
        Gems instead of a shop at 35 and 30% health, for a dry way there, and
        died soon after (handoff 333)."""
        for i, door in enumerate(boats):
            found = self._planned_boat(obs, grid, mirror, start, zones, door, crossing=False)
            if found is None:
                continue
            enough = door_score(door, obs) + BOAT_CROSSING_GAIN
            for better in boats[:i]:
                if door_score(better, obs) < enough:
                    continue
                crossing = self._planned_boat(obs, grid, mirror, start, zones, better, crossing=True)
                if crossing is not None and not any(leg.lava_walk for leg in crossing[0]):
                    return *crossing[1][:3], "dash"  # and it stays one: `take_door` never walks through
            return found
        walking = None
        for door in boats:
            found = self._planned_boat(obs, grid, mirror, start, zones, door, crossing=True)
            if found is None:
                continue
            route, candidate = found
            if not any(leg.lava_walk for leg in route):
                return candidate
            if walking is None:
                walking = candidate
        return walking

    def _planned_boat(self, obs, grid, mirror, start, zones, door, *, crossing):
        x, y, radius = grid.boat_interactions[door["id"]]
        target = x, y
        route = grid.plan(start, target, radius, zones, allow_dash=False, approach=True, door=True, tight=True,
                          lava_crossing=crossing, goal_ok=self._boat_goal(obs, door, mirror))
        if route is None:
            return None
        candidate = door, planner.transform(target, mirror), radius, crossing
        if crossing:
            return route, candidate
        return candidate

    def _walk_boat(self, target, radius, deadline, goal_ok, *, crossing):
        return self._walk_at_crossing_speed(
            lambda until: self._walk_geometry(*target, radius, until, door=True, boat=True, goal_ok=goal_ok,
                                              **({"lava_walks": False} if crossing == "dash" else {})),
            deadline, slow=crossing or self._lava_room())

    def _lava_room(self) -> bool:
        # Any planned walk in a mapped lava room may replan into a magma
        # crossing (Antigravity review 057: dry boat routes and the legacy
        # door fallback both plan with lava_crossing).
        grid, _ = self._geometry_view(self.obs())
        return bool(grid is not None and grid.lava_ids)

    def _walk_at_crossing_speed(self, walk, deadline, *, slow):
        """Run walk(until) at 1x when slow and the run is faster.

        At training speed even a minimum pulse can reach the magma ahead
        of a safe takeoff. Approach the bank at 1x so the same guard can
        admit shorter movements, and restore the speed before interacting."""
        speed = self._snapshot()[2] if slow else None
        if speed is None or speed <= 1.0:
            return walk(deadline)
        speed_timeout = 1.0
        self._ensure_safe()
        # Reserve the restore's acknowledgement, and give the slow-down a
        # whole timeout too: the bridge polls every 0.05 s (review 057).
        walk_deadline = deadline - speed_timeout
        if walk_deadline - time.monotonic() < speed_timeout:
            return False
        try:
            self._set_speed(1.0, speed_timeout)
        except InputStopped:
            raise
        except (TimeoutError, OSError, RuntimeError):
            # The game may have slowed without an acknowledgement.
            self._restore_speed(speed, speed_timeout)
            return False
        try:
            reached = walk(walk_deadline)
        except BaseException:
            self._restore_speed(speed, speed_timeout)
            raise
        # Not unwinding: a STOP or override during this acknowledgement ends
        # the crossing before any boat press (Grok review 057).
        self._restore_speed(speed, speed_timeout, check_stop=self._ensure_safe)
        return reached

    def _set_speed(self, value, timeout):
        # LogTailBridge (the live runner's bridge) only has command(); STOP and
        # a human override still end the wait (review 057).
        return self.bridge.command("speed", value=value, timeout=timeout, check_stop=self._ensure_safe)

    def _restore_speed(self, speed, timeout, check_stop=None):
        """Best effort: never replace the exception being unwound (an
        interruption pause or STOP); 1x is the safe side for a failed restore.
        With check_stop, a STOP or override still propagates."""
        try:
            self.bridge.command("speed", value=speed, timeout=timeout, check_stop=check_stop)
        except InputStopped:
            raise
        except Exception as error:
            print("could not restore speed", speed, "after a boat crossing:", error, flush=True)

    def take_door(self, budget: float | None = None, before_press=None) -> dict | None:
        """Walk to the chosen lit door and use it, within `budget` seconds
        (the caller's room watchdog; review: the fallbacks used to run past it).

        Unreachable doors and refused presses count as misses per visit.
        The next call clears cached geometry failures and prefers the lit
        door or boat with the fewest misses. For an ordinary door it may
        walk back to the room's start to plan from there (handoff 073: one
        unreachable door must not end a live batch). A missed boat yields
        to another lit boat that still has a route (handoff 082)."""
        self._door_attempt = None
        started = time.monotonic()
        target = choose_door(self.obs())
        if target is not None:
            # A failed hop still falls through, so the miss is counted below.
            self.cross_story_ledge(target["x"], target["y"], timeout=12.0 if budget is None else min(12.0, budget))
        if budget is not None:
            budget = max(0.0, budget - (time.monotonic() - started))
        door = self._take_door(budget, before_press)
        if door is None:
            self._record_door_miss()
        return door

    def record_door_refusal(self):
        """The runner observed no exit or screen after the last press."""
        self._record_door_miss()

    def _record_door_miss(self):
        if self._door_attempt is None:
            return
        visit, key = self._door_attempt
        missed = self.__dict__.setdefault("_door_walk_failures", {}).setdefault(visit, {})
        missed[key] = missed.get(key, 0) + 1
        self._door_attempt = None

    @staticmethod
    def _door_key(door):
        return door.get("id"), door.get("x"), door.get("y")

    def _door_by_misses(self, obs, missed):
        """choose_door's order, after the fewest earlier misses this visit."""
        first = choose_door(obs)
        wanted = [d for d in obs.get("doors") or () if d.get("lit") and d.get("id") == self.wanted_door]
        if wanted and self.wanted_door is not None:
            return wanted[0]
        if first is None or not missed:
            return first
        hero = obs.get("hero") or {}
        lit = [d for d in obs.get("doors") or [] if d.get("lit") and d.get("reward") != "TrialUpgrade"]
        def misses(d):
            # One miss must not send him from the last door into another wing.
            count = missed.get(self._door_key(d), 0)
            return max(0, count - 2) if last_styx_door(d, obs) else count

        return min(lit, key=lambda d: (misses(d), -door_score(d, obs),
                                       math.hypot(d["x"] - hero.get("x", 0), d["y"] - hero.get("y", 0))))

    def _room_start_points(self, obs):
        """World points where the hero enters this room, from its map."""
        grid, mirror = self._geometry_view(obs)
        if grid is None:
            return []
        points = [*grid.geometry.get("starts", ()), *grid.geometry.get("entrances", ())]
        return [planner.transform(tuple(point), mirror) for point in points]

    def _door_via_room_start(self, door, radius, left, slow):
        """Walk back towards where the hero entered, then plan to the door
        again from there. The entry is floor he has stood on this visit, and a
        plan from a ledge or corner can fail where one from the entry does not
        (handoff 073)."""
        here = self.hero_xy()
        if None in here:
            return False
        for point in sorted(self._room_start_points(self.obs()), key=lambda p: math.dist(p, here)):
            for x, y, reach, door_walk in ((*point, 150, False), (door["x"], door["y"], radius, True)):
                limit = left(15.0)
                if limit <= 1.0:
                    return False
                before = self.hero_xy()
                reached = self._walk_at_crossing_speed(
                    lambda until, x=x, y=y, reach=reach, door_walk=door_walk: self._walk_geometry(
                        x, y, reach, until, door=door_walk, retry=True, recover_off_floor=True),
                    time.monotonic() + limit, slow=slow)
                if door_walk and reached:
                    return True
                after = self.hero_xy()
                if (not door_walk and not reached and None not in before and None not in after
                        and math.dist(before, after) < ROOM_START_MIN_MOVE):
                    # The walk back went nowhere: a door leg from the same pose
                    # would repeat the failed plan (Antigravity review of 073).
                    break
        return False

    def _walk_to_stand(self, place, offset, reach, deadline, until=None):
        """Walk to free floor from which something with a known use range can
        be used. True once he stands in that range (handoff 236)."""
        visit = self._geometry_visit(self.obs())
        grid, mirror = self._geometry_view(self.obs())
        here = self.hero_xy()
        if grid is None or None in here:
            return False
        use = planner.transform(place, mirror)
        use = use[0] + offset[0], use[1] + offset[1]

        def in_range(obs):
            at = self._obs_xy(obs)
            return (self._geometry_visit(obs) == visit and None not in at
                    and math.dist(planner.transform(at, mirror), use) <= 0.95 * reach)

        for point in styx.stand_points(grid.cells, planner.transform(here, mirror), use, reach):
            if time.monotonic() >= deadline:
                break
            reached = self._walk_geometry(*planner.transform(point, mirror), 20, deadline, retry=True,
                                          recover_off_floor=True, until=until)
            if in_range(self.obs()) and (reached or until is None):
                return True
            if reached is None or (until is not None and until(self.obs())):
                break
        return in_range(self.obs())

    def _styx_door(self, door, visit, left, before_press, attempt):
        """Walk into a Temple door's own use range and press. False: not pressed."""
        reach = styx.door_use(visit[0], door.get("id"))
        if reach is None or left(12.0) <= 1.0:
            return False
        target = door["x"], door["y"]
        if visit[0] in styx.PITS:
            self._cross_styx_pit(visit, left, attempt)

        def ready(obs):
            return (self._geometry_visit(obs) == visit and not obs.get("screens") and not obs.get("boonMenu")
                    and obs.get("screen") in (None, "InGameUI") and not (obs.get("room") or {}).get("combat")
                    and not (obs.get("hero") or {}).get("dead")
                    and any(d.get("lit") and self._door_key(d) == self._door_key(door) for d in obs.get("doors") or ()))

        if not self._walk_to_stand(target, reach[:2], reach[2], time.monotonic() + left(12.0)):
            return False
        if left(1.0) <= 0 or not ready(self.obs()):
            return False
        if before_press is not None:
            before_press()
        if left(1.0) <= 0 or not ready(self.obs()):
            return False
        self.interact()
        return True

    def _cross_styx_pit(self, visit, left, attempt):
        """Dash over the pit between a small room's entrance and its door."""
        takeoffs, heading = styx.PITS[visit[0]]
        for k in range(2):
            obs = self.obs()
            grid, mirror = self._geometry_view(obs)
            here = self._obs_xy(obs)
            if (grid is None or None in here or self._geometry_visit(obs) != visit or obs.get("screens")
                    or (obs.get("room") or {}).get("combat") or (obs.get("hero") or {}).get("dead")):
                return
            near = styx.reachable_cells(grid.cells, planner.transform(here, mirror))
            start = takeoffs[(attempt + k) % len(takeoffs)]
            if planner.cell_at(*start) not in near:
                return  # over it already
            limit = left(6.0)
            takeoff = planner.transform(start, mirror)
            if limit <= 1.0 or not self._walk_geometry(*takeoff, 20, time.monotonic() + limit, retry=True):
                continue
            end = planner.transform((start[0] + heading[0], start[1] + heading[1]), mirror)
            self._ensure_safe()
            try:
                self.c.apply(Action(movement=world_dir_to_movement(end[0] - takeoff[0], end[1] - takeoff[1])))
                self.c.tap("dash", hold_s=0.06)
                _wait(0.3)
            finally:
                self.c.apply(Action())
            _wait(0.2)

    def feed_cerberus(self, timeout: float = 12.0) -> bool:
        """Go to Cerberus' place and open his talk, which hands over the sack.

        The place is a fixed landmark of the hub. The character himself counts
        only once he is in the picture."""
        def prompt(current):
            row = styx.cerberus(current)
            return bool(current.get("screens")) or (row is not None and bool(row.get("usePrompt")))

        self._walk_to_stand(styx.CERBERUS, styx.CERBERUS_USE, styx.CERBERUS_REACH, time.monotonic() + 10.0, prompt)
        row = styx.cerberus(self.obs())
        return row is not None and self.talk_to(row["id"], row["x"], row["y"], timeout=timeout)

    def walk_road(self, points, until=None) -> bool:
        """Follow fixed points at the slow pace of the road to the surface.

        Each leg has a limit for that pace. False: a leg failed or the scene
        changed; the caller looks again and starts from the nearest point."""
        obs = self.obs()
        visit = self._geometry_visit(obs)
        here = self._obs_xy(obs)
        if None in here:
            return False

        def changed(current):
            return (self._geometry_visit(current) != visit or bool(current.get("screens"))
                    or bool((current.get("hero") or {}).get("dead")) or (until is not None and until(current)))

        first = min(range(len(points)), key=lambda i: math.dist(points[i], here))
        for point in points[first:]:
            here = self.hero_xy()
            if None in here or changed(self.obs()):
                return False
            limit = 5.0 + 1.5 * math.dist(point, here) / styx.SLOW_WALK
            if not self.walk_to(*point, radius=40, timeout=limit, until=changed) or changed(self.obs()):
                return False
        return True

    def allow_fountain_again(self):
        """Forget the presses on this room's fountains (the exit waits on one)."""
        self._used_fountains.clear()

    def _take_door(self, budget, before_press):
        obs = self.obs()
        deadline = None if budget is None else time.monotonic() + budget
        missed = self.__dict__.setdefault("_door_walk_failures", {}).get(self._geometry_visit(obs)) or {}
        if missed:
            # The hero has moved since the walk failed: plan afresh from here.
            visit = self._geometry_visit(obs)
            self._geometry_failures = {key for key in self.__dict__.get("_geometry_failures", ())
                                       if key[0] != visit}

        def left(cap: float) -> float:
            return cap if deadline is None else max(0.0, min(cap, deadline - time.monotonic()))

        asphodel = ((obs.get("room") or {}).get("name") or "").startswith("B_")
        if asphodel:
            from agent.env.navigation import LavaView
            grid, mirror = self._geometry_view(obs)

            def dry(current):
                here = self._obs_xy(current)
                view = LavaView(current, grid, mirror)
                return None not in here and not view.intervals(here, here)

            here = self._obs_xy(obs)
            if None not in here and not dry(obs):
                limit = left(4.0)
                if limit <= 0 or not self.walk_to(*here, radius=0, timeout=limit, until=dry):
                    return None
                obs = self.obs()
        boat = self._boat_choice(obs) if asphodel else None
        door = boat[0] if boat else self._door_by_misses(obs, missed)
        if door is None:
            return None
        presses = self.__dict__.setdefault("_door_presses", {})
        visit = self._geometry_visit(obs)
        target = door["x"], door["y"]
        self._door_attempt = visit, self._door_key(door)
        press_key = visit, door.get("id"), *target
        press_count = presses.get(press_key, 0)
        retry = press_count > 0  # an earlier press this visit did not take him through
        postboss = "PostBoss" in (visit[0] or "")
        region_exit = door.get("reward") == "BiomeExit" or postboss or visit[0] in styx.FAR_EXITS
        far_presses = self.__dict__.setdefault("_far_presses", {})
        known_boat = asphodel and grid is not None and door.get("id") in grid.boat_interactions
        exit_grid, exit_mirror = self._geometry_view(obs) if postboss and not known_boat else (None, None)
        close_retry = retry and missed.get(self._door_key(door), 0) > 0 and not region_exit and not known_boat
        walk_radius = DOOR_REFUSED_RADIUS if close_retry else DOOR_WALK_RADIUS
        retry_radius = DOOR_REFUSED_RADIUS if close_retry else DOOR_RETRY_PRESS

        # Every second try in the Temple leaves out its own way and uses the
        # ordinary approaches below, which stay the fallback of the first.
        self._hub_open = visit if visit[0] == styx.HUB and door.get("id") == styx.LAST_DOOR else None
        if (visit[0] or "").startswith("D_") and missed.get(self._door_key(door), 0) % 2 == 0:
            if self._styx_door(door, visit, left, before_press, missed.get(self._door_key(door), 0) // 2):
                presses[press_key] = press_count + 1
                return door

        def away_from_services(point):
            return not (postboss and exit_grid is not None and exit_grid.travel_service_near(
                planner.transform(point, exit_mirror), DOOR_LAST_RESORT))

        def exit_reach(current, radius):
            here = self._obs_xy(current)
            if (self._geometry_visit(current) != visit or current.get("screens") or current.get("boonMenu")
                    or current.get("screen") not in (None, "InGameUI")
                    or (current.get("room") or {}).get("combat") or (current.get("hero") or {}).get("dead")
                    or None in here or not any(d.get("lit") and d.get("id") == door.get("id")
                                               and (d.get("x"), d.get("y")) == target
                                               for d in current.get("doors") or ())):
                return False
            distance = math.dist(here, target)
            if distance > radius or (asphodel and not dry(current)):
                return False
            if door_in_range(here, target):
                return True
            # The aligned map covers services whose prompts the bridge omits.
            if ((postboss and exit_grid is None) or not away_from_services(here)
                    or far_presses.get(press_key, 0) >= MAX_FAR_PRESSES):
                return False
            for key in ("interactables", "pickups", "npcs", "doors"):
                rows = characters.policy_rows(current) if key == "npcs" else current.get(key) or ()
                for row in rows:
                    if key == "pickups" and row.get("name") == "AmmoPack":
                        continue
                    if key == "doors" and (row.get("id") == door.get("id") or not row.get("lit")):
                        continue
                    point = row.get("x"), row.get("y")
                    if row.get("usePrompt") or ((key == "doors" or row.get("blocking"))
                                               and None not in point and math.dist(here, point) <= distance):
                        return False
            return True

        def press_region_exit(ready):
            if left(1.0) <= 0 or not ready(self.obs()):
                return None
            if before_press is not None:
                before_press()
            current = self.obs()
            if left(1.0) <= 0 or not ready(current):
                return None
            self.interact()
            presses[press_key] = presses.get(press_key, 0) + 1
            if not door_in_range(self._obs_xy(current), target):
                far_presses[press_key] = far_presses.get(press_key, 0) + 1
            return door

        # Doors in alcoves cannot always be reached to 120 units, but the use
        # prompt works from further away; try whenever reasonably close. Once
        # a press here was refused, only from close in (live032, A_Combat09).
        def close_enough() -> bool:
            here = self.hero_xy()
            if retry:
                return None not in here and math.dist(here, target) <= retry_radius
            return door_in_range(here, (door["x"], door["y"]))

        def walk(x, y, radius, timeout) -> bool:
            limit = left(timeout)
            return limit > 0 and self.walk_to(x, y, radius=radius, timeout=limit)

        def press_boat(current):
            if before_press is not None:
                before_press()
            self.interact()
            poses = self.__dict__.setdefault("_boat_press_poses", {})
            poses[self._geometry_visit(current), door["id"]] = self._obs_xy(current)
            presses[press_key] = presses.get(press_key, 0) + 1
            return door

        if boat is not None:
            _, boat_target, radius, crossing = boat
            _, mirror = self._geometry_view(obs)
            goal_ok = self._boat_goal(obs, door, mirror)
            # Leave part of the caller's budget for the legacy approaches
            # when the mapped route cannot be executed.
            limit = left(20.0)
            if deadline is not None:
                limit = min(limit, max(0.0, left(math.inf) - 0.25))
            if limit > 0 and self._walk_boat(boat_target, radius, time.monotonic() + limit, goal_ok, crossing=crossing):
                current = self.obs()
                if dry(current):
                    mapped = planner.transform(self._obs_xy(current), mirror)
                    if (left(1.0) > 0 and (goal_ok is None or goal_ok(mapped))
                            and grid.arrived(mapped, planner.transform(boat_target, mirror), radius, door=True)):
                        return press_boat(current)
            if crossing == "dash":
                # Not by the approaches below, which may walk through the lava
                # (Codex's review of 333). The miss puts the dry boat first.
                return None

        # The stairs' anchor can lie inside solid tiles. Plan to their use
        # range while there are far presses left. The mapped B_PostBoss01
        # stairs have no close approach, even after a refused first press.
        far_count = far_presses.get(press_key, 0)
        early_exit = exit_grid is not None and press_count == far_count < MAX_FAR_PRESSES

        def at_exit(current):
            return exit_reach(current, REGION_EXIT_APPROACH) and exit_grid.arrived(
                planner.transform(self._obs_xy(current), exit_mirror),
                planner.transform(target, exit_mirror), REGION_EXIT_APPROACH, door=True)

        # A boat can be offshore. For a first attempt plan up to the
        # existing interaction range so a dry bank is a valid destination.
        room_name = (self.obs().get("room") or {}).get("name") or ""
        approach_radius = 240 if room_name.startswith("B_") and not retry else walk_radius
        approach = {}
        if early_exit:
            approach_radius = REGION_EXIT_APPROACH
            approach = dict(until=at_exit, goal_ok=away_from_services, world_goal=True, retry=True)
        # A close press can also fail. Replan from the room entry before
        # going back to this door, or try a flank where there is no entry route.
        fresh_approach = close_retry and (press_count >= 2 or close_enough())
        reached = False
        if fresh_approach:
            reached = self._door_via_room_start(door, walk_radius, left, self._lava_room())
            here = self.hero_xy()
            if not reached and None not in here:
                other_sides = ring_points(*target, *here)[1:]
                if other_sides:
                    walk(*other_sides[(press_count - 1) % len(other_sides)], 100, 5)
        walk_from = self.hero_xy()
        limit = left(10.0)
        reached = reached or (limit > 0 and self._walk_at_crossing_speed(
                lambda until: self._walk_geometry(door["x"], door["y"], approach_radius, until,
                                                  door=True, boat=known_boat, recover_off_floor=not known_boat, **approach),
                time.monotonic() + limit, slow=self._lava_room()))
        if early_exit and press_region_exit(at_exit):
            return door
        walk_to = self.hero_xy()
        # Walk back to the room start only when the walk made no headway
        # towards the door. Not at the post-boss stairs, whose anchor is in
        # solid tiles so the walk always "fails" (Antigravity review of 073).
        gained = (math.dist(walk_from, target) - math.dist(walk_to, target)
                  if None not in walk_from and None not in walk_to else 0.0)
        if (not reached and missed and not fresh_approach and not early_exit and not postboss and not known_boat
                and gained < ROOM_START_MIN_MOVE):
            reached = self._door_via_room_start(door, approach_radius, left, self._lava_room())
        if not reached or (early_exit and not close_enough()):
            if early_exit:
                limit = left(10.0)
                if limit > 0:
                    self.walk_to(*target, radius=walk_radius, timeout=limit, until=at_exit)
                    if press_region_exit(at_exit):
                        return door
            else:
                walk(*target, walk_radius, 10)
        # Only in Tartarus: these fallbacks rely on known gap landings.
        dashes = DOOR_DASHES if (self.obs().get("room") or {}).get("biome") == "Tartarus" else 0
        for _ in range(dashes):
            # Cheap first fallback: dash across a gap, then walk on.
            if close_enough() or left(1.0) < 1.0:
                break
            self.dash_towards(door["x"], door["y"])
            walk(door["x"], door["y"], walk_radius, 3)
        if not close_enough() and left(25.0) > 0:
            self.walk_planned(door["x"], door["y"], radius=walk_radius, total_timeout=left(25.0))
        if not close_enough():
            hx, hy = self.hero_xy()
            if hx is not None:
                for wx, wy in detour_points(hx, hy, door["x"], door["y"]):
                    walk(wx, wy, 100, 4)
                    walk(door["x"], door["y"], walk_radius, 6)
                    if close_enough():
                        break
        if not close_enough():
            # Second fallback: approach the door from another side. Live
            # 2026-11-27 (A_Combat08A) the door was reachable from the left but
            # a wall blocked the right, where the flanking detours all lay.
            hx, hy = self.hero_xy()
            if hx is not None:
                for wx, wy in ring_points(door["x"], door["y"], hx, hy):
                    walk(wx, wy, 100, 5)
                    walk(door["x"], door["y"], walk_radius, 6)
                    if close_enough():
                        break
        if not close_enough():
            # Last fallback: a route recorded from a successful exit.
            hx, hy = self.hero_xy()
            room = (self.obs().get("room") or {}).get("name")
            if hx is not None:
                for wx, wy in door_route(room, door["x"], door["y"], hx, hy):
                    walk(wx, wy, 90, 6)
                walk(door["x"], door["y"], walk_radius, 6)
        # The press itself keeps the permissive distance even on a retry: if
        # every fallback failed to close in, a press is still the last resort
        # (alcove doors take presses from up to ~250); the run loop counts a
        # press that changes nothing as a failed attempt and stops after a few.
        here = self.hero_xy()
        if asphodel:
            current = self.obs()
            if not dry(current):
                return None
            here = self._obs_xy(current)
        if known_boat:
            goal_ok = self._boat_goal(current, door, mirror)
            if goal_ok is not None and not goal_ok(planner.transform(here, mirror)):
                return None
            if door_in_range(here, (door["x"], door["y"])) and left(1.0) > 0:
                return press_boat(current)
        if door_in_range(here, target) and left(1.0) > 0:
            if before_press is not None:
                before_press()  # e.g. mark the room clip's end once there is footage (review)
            self.interact()
            presses[press_key] = presses.get(press_key, 0) + 1
            return door
        # The stairs may report "Story". Other BiomeExit doors keep their
        # normal approach and can use this press only after the fallbacks.
        if region_exit and not known_boat:
            return press_region_exit(lambda current: exit_reach(current, DOOR_LAST_RESORT))
        return None
