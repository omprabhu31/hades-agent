"""Optional post-reward fishing and the House chef's drawn interaction."""
from __future__ import annotations

import math
import time

from agent.input.controller import InputStopped

from . import planner
from .driver import MacroError, collectable_pickups
from .house_route import HALL, walk_hall
from .mirror import _safety, _wait_for
from .weapons import in_world

_WALK_SECONDS = 6.0
_FISH_SECONDS = 30.0
_START_SECONDS = 3.0
_POLL_SECONDS = 0.025
# A person needs 0.20 s from the dip they see. The age counts from the game's order
# for the graphic, a frame or two before it is drawn, so he waits a little longer.
# The game takes a press up to 0.68 s; the rest is for the way of the key.
_MIN_REEL_AGE = 0.25
_MAX_REEL_AGE = 0.50
# The game takes the press from up to 300 units (Gameplay.sjson, FishingPoint). The spot
# lies out over the edge, so he walks to floor beside it, never to the spot itself.
_CAST_REACH = 280.0
_PLACE_STEP = 20
_PLACES = 3
_PLACES_APART = 100.0
_PLACE_RADIUS = 30.0
_SEARCH_APART = 60.0  # and as far from a place no way leads to
_SEARCH_SECONDS = 1.0
_CHEF_SECONDS = 40.0
# Where the chef always stands, like the contractor's desk (DeathArea, id 423399). The
# bridge shows him only while he is on the screen.
CHEF = 3409.5, 5844.2
# The way through the lounge, from the last point of the Great Hall's net to the chef's counter,
# read from the game's map (handoff 417). Tables, seats and the lounge's door stand close by, so
# each point is walked to exactly, and he comes back by the same points (`leave_lounge`).
LOUNGE = ((4740.0, 5390.0), (4120.0, 5120.0), (3720.0, 5320.0), (3590.0, 5440.0), (3460.0, 5680.0))
# Dusa mostly hovers on the third point (live155 to live158, nine visits of ten) and stops him
# 106 units off, counted |dx| + 2|dy|. So that point is never walked to: he goes round it, by
# the bar's side first and, if that is shut, past the stools. Both are as good without her.
_BOOTH = LOUNGE[2]
_BOOTH_SIDES = (((3690.0, 5235.0), (3640.0, 5265.0), (3585.0, 5310.0)),
                ((3870.0, 5270.0), (3850.0, 5340.0), (3770.0, 5385.0), (3650.0, 5400.0)))
_BOOTH_SECONDS = 3.0  # a leg
_LOUNGE_RADIUS = 30.0
_LOUNGE_BACK_SECONDS = 25.0
_TALLY_SECONDS = 5.0
_LOUNGE_WIDTH = 250.0  # no nearer than this to any other place he walks to in the Hall
_LOUNGE_DOOR = 150.0  # as near as `walk_hall` comes to its points
LOUNGE_TRIES = 3  # a visit


def _unsafe(obs):
    room, hero = obs.get("room") or {}, obs.get("hero") or {}
    return (obs.get("screen") not in (None, "InGameUI") or obs.get("screens") or obs.get("boonMenu")
            or room.get("combat") or obs.get("enemies") or obs.get("spawns")
            or hero.get("dead") or hero.get("lava") or hero.get("poisoned") or hero.get("petrified"))


def fishing_spot(obs):
    room = obs.get("room") or {}
    # Leave timed, poisoned and boss chambers to their normal exit logic.
    if (room.get("biome") not in ("Tartarus", "Asphodel", "Elysium")
            or "Boss" in (room.get("name") or "").replace("PostBoss", "")
            or _unsafe(obs) or obs.get("pickupsComplete") is False or collectable_pickups(obs)
            or not any(door.get("lit") for door in obs.get("doors") or ())):
        return None
    return (obs.get("fishing") or {}).get("spot")


def _stand_safe(macro, obs):
    grid, mirror = macro._geometry_view(obs)
    here = macro._obs_xy(obs)
    if grid is None or None in here:
        return False
    here = planner.transform(here, mirror)
    zones = planner.transform_zones(planner.live_zones(obs), mirror)
    return grid.walk_clear(here, here, zones) and not any(grid.lava_intervals(here, here))


def _places(macro, obs, spot):
    """Up to three places beside the spot he can walk to, the nearest to it first. None without a map.

    A walk to the spot itself is never planned: that asks for a clear line to it, and
    the rail or edge it lies behind stops every one (live152, A_Combat03)."""
    grid, mirror = macro._geometry_view(obs)
    here = macro._obs_xy(obs)
    if grid is None or None in here:
        return None
    here = planner.transform(here, mirror)
    zones = planner.transform_zones(planner.live_zones(obs), mirror)
    steps = range(-int(_CAST_REACH), int(_CAST_REACH) + 1, _PLACE_STEP)
    near = sorted((math.hypot(dx, dy), spot["x"] + dx, spot["y"] + dy) for dx in steps for dy in steps)
    places, refused = [], []
    end = time.monotonic() + _SEARCH_SECONDS
    for away, x, y in near:
        if away > _CAST_REACH or len(places) == _PLACES or time.monotonic() >= end:
            break
        point = planner.transform((x, y), mirror)
        if (any(math.dist((x, y), place) < _PLACES_APART for place in places)
                or any(math.dist((x, y), place) < _SEARCH_APART for place in refused)
                or not grid.walk_clear(point, point, zones) or any(grid.lava_intervals(point, point))):
            continue
        # The far side of the water can be nearer to the spot than his own.
        way = math.dist(here, point) <= _PLACE_RADIUS or grid.plan(
            here, point, _PLACE_RADIUS, zones, allow_dash=False, approach=True, tight=bool(grid.lava_ids),
            narrow=True, walk_ok=lambda _: True, lava_walks=False)
        (places if way else refused).append((x, y))
    return places


def fish(macro, spot, log):
    """A single attempt. STOP and manual override propagate to the runner."""
    macro.fishing_tried = True
    log("spot_seen", spot=spot)
    started = time.monotonic()
    safe = _safety(macro)
    outcome, result = "bridge_lost", None
    try:
        safe()
        first = macro.obs()
        visit = macro._geometry_visit(first)
        hp = (first.get("hero") or {}).get("hp")

        def problem(obs):
            current_hp = (obs.get("hero") or {}).get("hp")
            if hp is not None and current_hp is not None and current_hp < hp:
                return "hit"
            if macro._geometry_visit(obs) != visit or _unsafe(obs):
                return "room_or_screen_changed"
            return None

        def let_go(obs):
            """One press ends a cast that holds him while he is in danger."""
            if (macro._geometry_visit(obs) == visit and not obs.get("screens") and not obs.get("boonMenu")
                    and obs.get("screen") in (None, "InGameUI") and not (obs.get("hero") or {}).get("dead")):
                safe()
                log("let_go")
                macro.interact()

        def at_prompt(obs):
            row = (obs.get("fishing") or {}).get("spot") or {}
            return row.get("id") == spot["id"] and row.get("promptTarget") and _stand_safe(macro, obs)

        candidate = fishing_spot(first)
        if candidate is None or candidate["id"] != spot["id"]:
            outcome = "spot_unavailable"
            return
        walk_end = started + _WALK_SECONDS
        if not at_prompt(first):
            # Use the pickup planner's foot routes and clearance checks. A
            # missing map or a route needing a dash is a reason to skip the spot.
            places = _places(macro, first, spot)
            log("places", places=places)
            with macro._input_stop(walk_end):
                for x, y in places or ():
                    macro._walk_geometry(
                        x, y, _PLACE_RADIUS, walk_end, until=at_prompt,
                        walk_ok=lambda point: True, lava_walks=False, retry=True,
                        rescue_lava=False, abort=problem,
                    )
                    current = macro.obs()
                    if at_prompt(current) or problem(current) or time.monotonic() >= walk_end:
                        break
        safe()
        current, _, speed, received = macro._snapshot()
        abort = problem(current)
        outcome = abort or "prompt_unavailable"
        if (abort or not at_prompt(current) or time.monotonic() >= walk_end
                or time.monotonic() - received > 0.15):
            return
        if speed is not None and _MIN_REEL_AGE * speed > _MAX_REEL_AGE:
            outcome = "reaction_window_unavailable"
            return
        log("reached")
        safe()
        current, frame, _, received = macro._snapshot()
        abort = problem(current)
        if (abort or not at_prompt(current) or time.monotonic() >= walk_end
                or time.monotonic() - received > 0.15):
            outcome = abort or "prompt_lost"
            return
        opened = time.monotonic()
        if not macro.interact():
            outcome = "cast_refused"
            return
        macro.fishing_until = opened + _FISH_SECONDS
        outcome = "timeout"
        started_cast, pulled = False, False
        last_pose, last_age = None, None
        while time.monotonic() < macro.fishing_until:
            safe()
            obs, newer, speed, received = macro._snapshot()
            if abort := problem(obs):
                outcome = abort
                if started_cast and not pulled:
                    let_go(obs)
                return
            row = obs.get("fishing") or {}
            if (newer is None or frame is None or newer > frame) and time.monotonic() - received <= 0.15:
                frame = newer
                result = row.get("result") or result
                phase = row.get("phase")
                bobber = row.get("bobber") or {}
                pose, age = bobber.get("pose"), bobber.get("age")
                started_cast = started_cast or phase in ("casting", "reeling") or bool(bobber)
                if started_cast and phase == "ready":
                    outcome = "finished"
                    return
                if pose in ("false_dip", "dip", "resurface") and (
                    pose != last_pose or (age is not None and last_age is not None and age < last_age)
                ):
                    log("bobber", pose=pose, age=age)
                last_pose, last_age = pose, age
                speed = speed if isinstance(speed, (int, float)) and speed > 0 else 1.0
                if (pose == "dip" and age is not None and not pulled
                        and age >= _MIN_REEL_AGE * max(1.0, speed)):
                    # Age is rounded to centiseconds by the bridge. Allow
                    # for delivery time and the rounding error before pressing.
                    press_age = age + (time.monotonic() - received) * speed
                    if press_age <= _MAX_REEL_AGE:
                        if not macro.interact():
                            outcome = "reel_refused"
                            return
                        pulled = True
                        log("reel", dip_age=round(press_age, 3), frame_age=age)
            if not started_cast and time.monotonic() >= opened + _START_SECONDS:
                outcome = "cast_unconfirmed"
                return
            time.sleep(_POLL_SECONDS)
    except InputStopped:
        outcome = "interrupted"
        raise
    except MacroError:
        outcome = "bridge_lost"
    finally:
        log("end", status=outcome, shown_result=result, seconds=time.monotonic() - started)


def turn_in_fish(macro, bridge, *, deadline=None):
    """Use the chef's sole drawn prompt and let the visible tally finish.

    He may still be in the lounge afterwards: the caller sends him out with
    `leave_lounge` once the House is playable again."""
    safe = _safety(macro)
    end = time.monotonic() + _CHEF_SECONDS
    if deadline is not None:
        end = min(end, deadline)

    def prompt(obs):
        chef = (obs.get("house") or {}).get("chef") or {}
        return in_world(obs, HALL) and chef.get("promptTarget")

    def to_counter():
        if not walk_hall(macro, bridge, LOUNGE[0], until=prompt, deadline=end):
            return
        for point in LOUNGE:
            if (prompt(bridge.policy_obs() or {})
                    or not lounge_leg(macro, bridge, point, end, inward=True, until=prompt)):
                return
        if not prompt(bridge.policy_obs() or {}):
            _walk_lounge(macro, CHEF, end, radius=90, until=prompt)

    safe()
    if not in_world(bridge.policy_obs() or {}, HALL) or time.monotonic() >= end:
        return {"status": "chef_unavailable"}
    try:
        with macro._input_stop(end):
            if not prompt(bridge.policy_obs() or {}):
                to_counter()
            safe()
            if not prompt(bridge.policy_obs() or {}) or time.monotonic() >= end:
                return {"status": "chef_unreachable"}
            if not macro.interact():
                return {"status": "turn_in_refused"}
    except MacroError:
        return {"status": "chef_unreachable"}

    def finished(frame):
        return not in_world(frame, HALL) or (frame.get("house", {}).get("chef") or {}).get("turnedIn")

    frame = _wait_for(bridge, finished, max(0.0, end - time.monotonic()), safe=safe) or {}
    confirmed = in_world(frame, HALL) and (frame["house"].get("chef") or {}).get("turnedIn")
    return {"status": "turned_in" if confirmed else "turn_in_unconfirmed"}


def lounge_leg(macro, bridge, point, end, *, inward, until=None):
    """One of the lounge's points, exactly; ends at once where `until` holds or the Hall is not playable."""
    if point == _BOOTH:
        return _pass_booth(macro, bridge, end, inward=inward, until=until)
    return _walk_lounge(macro, point, end, radius=_LOUNGE_RADIUS, until=until)


def _pass_booth(macro, bridge, end, *, inward, until=None):
    """Round whoever hovers between the tables and the kitchen, by one side or the other."""
    def walk(point):
        return _walk_lounge(macro, point, end, radius=_LOUNGE_RADIUS, until=until, seconds=_BOOTH_SECONDS)

    def over():
        obs = bridge.policy_obs() or {}
        return not in_world(obs, HALL) or (until is not None and until(obs))

    for side in _BOOTH_SIDES:
        # Up to the next point of the way: a side is open only once its last leg is walked.
        points = (*side, LOUNGE[3]) if inward else (*side[::-1], LOUNGE[1])
        for done, point in enumerate(points):
            passed = walk(point)
            if over():
                return passed
            if not passed:
                break
        else:
            return True
        for point in points[:done][::-1]:  # back the way he came before the other side
            walk(point)
            if over():
                return False
    return False


def _walk_lounge(macro, point, end, *, radius, until=None, seconds=6.0):
    left, broken = end - time.monotonic(), False

    def over(frame):
        # `walk_to` looks at `abort` only between two held keys, at `until` with every frame.
        nonlocal broken
        broken = not in_world(frame, HALL)
        return broken or (until is not None and until(frame))

    return (left > 0 and macro.walk_to(*point, radius=radius, timeout=min(seconds, left), until=over,
                                       abort=lambda frame: not in_world(frame, HALL)) and not broken)


def lounge_way_out(obs):
    """The points from where he stands in the lounge back to its entrance; none anywhere else."""
    hero = obs.get("hero") or {}
    here = hero.get("x"), hero.get("y")
    if None in here or (obs.get("house") or {}).get("map") != HALL or math.dist(here, LOUNGE[0]) <= _LOUNGE_DOOR:
        return []
    # Behind the counter, which runs from the kitchen's first point to the south-east, either side
    # of the booth will do. Before it he goes back by the side he stands on: the other way would
    # lead through Dusa or the table.
    kx, ky = LOUNGE[3]
    if here[1] - ky >= 0.4 * (here[0] - kx) - _LOUNGE_RADIUS:
        legs = [((*LOUNGE, CHEF), leg) for leg in (2, 3, 4)]
    else:
        legs = [((*LOUNGE[:2], *side, LOUNGE[3]), leg) for side in _BOOTH_SIDES for leg in range(len(side) + 2)]

    def off(row):
        way, leg = row
        (ax, ay), (bx, by) = way[leg], way[leg + 1]
        dx, dy = bx - ax, by - ay
        along = ((here[0] - ax) * dx + (here[1] - ay) * dy) / (dx * dx + dy * dy)
        along = min(1.0, max(0.0, along))
        return math.dist(here, (ax + along * dx, ay + along * dy))

    way, leg = nearest = min(legs, key=off)
    if off(nearest) > _LOUNGE_WIDTH:
        return []
    return list(way[leg + (way[leg] == _BOOTH)::-1])  # between the booth and the kitchen: from the kitchen


def lounge_way(obs, goal):
    """The lounge's points between his place and `goal`, out of it and into it, and whether `goal` lies in it.

    Into it no farther than the tables: nobody he visits stands beyond them."""
    out = lounge_way_out(obs)
    inside = lounge_way_out({"house": {"map": HALL}, "hero": {"x": goal[0], "y": goal[1]}})
    into = [] if not inside else LOUNGE[:1] if inside == [LOUNGE[0]] else LOUNGE[:2]
    return [p for p in out if p not in into], [p for p in into if p not in out], bool(inside)


def leave_lounge(macro, bridge):
    """Out to the lounge's entrance, where the Hall's net begins: no other walk knows the way from here."""
    safe = _safety(macro)
    end = time.monotonic() + _LOUNGE_BACK_SECONDS

    def served(frame):
        return not in_world(frame, HALL) or not (frame.get("house", {}).get("chef") or {}).get("serving")

    _wait_for(bridge, served, _TALLY_SECONDS, safe=safe)
    try:
        with macro._input_stop(end):
            for point in lounge_way_out(bridge.policy_obs() or {}):
                safe()
                if not lounge_leg(macro, bridge, point, end, inward=False):
                    break
    except MacroError:
        pass
    return {"status": "still_inside" if lounge_way_out(bridge.policy_obs() or {}) else "left"}
