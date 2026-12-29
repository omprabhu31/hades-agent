#!/usr/bin/env python3
"""Score the live checks waiting after a session (handoffs 150, 152, 156, 157, 158).

Each section prints the sample, the figures and the written limit. 152 and 156
may print keep, revert or not enough data. 157 and 158 print not enough data,
revert only from observed presses or lava, or that the numeric limits are met
and the lead should check the rest. A baseline, unknown or mixed sample prints
figures only. Nothing is filled in by estimate.

Logs are streamed. A lava landing is hero.lava turning on, or lava damage,
after a dash that did not start in lava.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import datetime
import json
import math
from pathlib import Path
import sys
import tarfile

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.macro.rules import PREBOSS_EXITS, choose_door, door_score
from scripts.megagorgon_metrics import fights as megagorgon_fights
from scripts.megagorgon_metrics import verdict as megagorgon_verdict
from scripts.sword_combat_metrics import observations

# Markers in the code that actually ran (runs/*/code.tar.gz).
FIX_MARKERS = {
    "150": ("agent/policy/heuristic.py", "def _touchdown_reflex"),
    "152": ("agent/policy/heuristic.py", "def _dodge_petrify"),
    "156": ("agent/macro/rules.py", "return 99"),
    "157": ("agent/policy/heuristic.py", "_DASH_RECHARGE"),
    "158": ("agent/policy/heuristic.py", "def _protective_dash_ready"),
}
# 157 shipped first as _HYDRA_DASH_RECHARGE; 158 renamed the same bound.
FIX_MARKERS_ALT = {
    "157": ("agent/policy/heuristic.py", "_HYDRA_DASH_RECHARGE"),
}
OLD_SHOP_SCORE = 38
DASH_RECHARGE = 0.85
DASH_DECISIONS = 8
FIRE_MATCH = 0.30
CLOCK_ONLY_WINDOW = 1.0  # lava, slam or Roar after a clock-allowed dash
POST_DASH_SWING = 0.24
MINIBOSS_ROOM = "B_MiniBoss01"
HYDRA_ROOM = "B_Boss01"
CRUSHER_SHADOW = "FallingCrusherShadow"
# 156
SHOP_MIN_VISITS = 8
SHOP_MIN_GAIN = 25.0
# 157 keep / revert, as written in the handoff
HYDRA_MIN_FIGHTS = 3
HYDRA_MIN_LAUNCHES = 100
HYDRA_KEEP_HIT_RATE = 0.15
HYDRA_UNFIRED = 0.05
UNFIRED_MIN_PRESSES = 20  # lead decision, 2026-12-19: 157 gives no minimum
UNFIRED_MIN_COUNT = 2
# 158
DASH_MIN_REQUESTS = 20
DASH_MIN_TRAVERSALS = 3
ASPHODEL_PREFIX = "B_"


def stream_obs(path):
    """Yield observation rows, resetting on a hello, without loading the log."""
    yield from observations(path)


def runs_for(log: Path, runs_root: Path | None = None) -> list[Path]:
    """Every run whose meta.json bridge_log is this log, oldest first."""
    roots = []
    if runs_root is not None:
        roots.append(runs_root)
    if log.parent.name == "logs":
        roots.append(log.parent.parent.parent / "runs")
    roots.append(Path("runs"))
    found = []
    seen = set()
    log_name = log.name
    log_resolved = log.resolve() if log.exists() else log
    for root in roots:
        root = root.resolve() if root.exists() else root
        if root in seen or not root.is_dir():
            continue
        seen.add(root)
        for path in root.iterdir():
            meta = path / "meta.json"
            if not path.is_dir() or not meta.is_file():
                continue
            bridge = json.loads(meta.read_text()).get("bridge_log")
            if not bridge:
                continue
            bridge_path = Path(bridge)
            if bridge_path.name == log_name or (bridge_path.exists() and bridge_path.resolve() == log_resolved):
                found.append(path)
    return sorted(found)


def archive_has_marker(archive: Path, member: str, marker: str) -> bool | None:
    try:
        with tarfile.open(archive, "r:gz") as tar:
            handle = tar.extractfile(member)
            if handle is None:
                return False
            text = handle.read().decode("utf-8", "replace")
    except (OSError, tarfile.TarError, KeyError):
        return None
    return marker in text


def run_has_fix(run: Path | None, fix: str) -> bool | None:
    """True if the run's code.tar.gz contains the fix marker, else False or unknown."""
    if run is None:
        return None
    archive = run / "code.tar.gz"
    if not archive.is_file():
        return None
    member, marker = FIX_MARKERS[fix]
    found = archive_has_marker(archive, member, marker)
    if found:
        return True
    alt = FIX_MARKERS_ALT.get(fix)
    if alt:
        other = archive_has_marker(archive, alt[0], alt[1])
        if other:
            return True
        if found is None or other is None:
            return None
    return found


def load_inputs(runs: list[Path]) -> list[dict] | None:
    rows = []
    found = False
    for run in runs:
        path = run / "inputs.jsonl"
        if not path.is_file():
            continue
        found = True
        with path.open() as stream:
            for line in stream:
                if not line.endswith("\n"):
                    break
                row = json.loads(line)
                if row.get("event") == "action":
                    rows.append(row)
    return rows if found else None


def load_episodes(runs: list[Path]) -> list[dict]:
    rows = []
    for run in runs:
        path = run / "episodes.jsonl"
        if not path.is_file():
            continue
        with path.open() as stream:
            for line in stream:
                if line.endswith("\n"):
                    rows.append(json.loads(line))
    return rows


def log_has_fix(runs: list[Path], fix: str) -> bool | str | None:
    """True, False, None if unknown, or 'mixed' if the run archives disagree."""
    if not runs:
        return None
    flags = [run_has_fix(run, fix) for run in runs]
    if any(flag is None for flag in flags):
        return None
    if all(flags):
        return True
    if not any(flags):
        return False
    return "mixed"


def dedupe_damage(store: dict, events) -> None:
    for event in events or ():
        key = (event.get("t"), event.get("weapon"), event.get("hpAfter"), event.get("amount"))
        store[key] = event


def hp_lost(event) -> float:
    if event.get("hpLost") is not None:
        return float(event["hpLost"])
    if event.get("amount") is not None:
        return float(event["amount"])
    return 0.0


def hud_hp(obs) -> tuple[float | None, float | None, float | None]:
    hero = obs.get("hero") or {}
    if obs.get("hud") is False:
        return None, None, None
    return hero.get("hp"), hero.get("maxHp"), hero.get("money")


def hud_readable(obs) -> bool:
    """True when the bridge is drawing HP, max HP and Obols."""
    hp, max_hp, money = hud_hp(obs)
    return hp is not None and bool(max_hp) and money is not None


def camera_time(info) -> float | None:
    clock = (info.get("camera") or {}).get("time")
    return float(clock) if clock is not None else None


def is_shop_room(name: str | None) -> bool:
    return bool(name) and ("_Shop" in name or "_PreBoss" in name)


def is_boss_room(name: str | None) -> bool:
    return bool(name) and "_Boss" in name and "MiniBoss" not in name and "PreBoss" not in name and "PostBoss" not in name


def shop_kind(name: str | None) -> str:
    if name and "_PreBoss" in name:
        return "pre-boss"
    return "ordinary"


def old_choose_door(obs: dict) -> dict | None:
    """The door choice with every shop kept at the old base score of 38."""
    hero = obs.get("hero") or {}
    lit = [d for d in obs.get("doors") or [] if d.get("lit") and d.get("reward") != "TrialUpgrade"]

    def score(door):
        current = door_score(door, obs)
        if door.get("reward") != "Shop":
            return current
        # door_score already applied any mini-boss penalty. Undo only the
        # hurt-hero shop bonus so the shop sits on the old base of 38.
        bonus = _shop_bonus(obs)
        return current - bonus

    def key(door):
        dist = math.hypot(door["x"] - hero.get("x", 0), door["y"] - hero.get("y", 0))
        return (-score(door), dist)

    return min(lit, key=key, default=None)


def _shop_bonus(obs) -> int:
    """The extra shop score 156 and 333 added above the old base of 38."""
    hero = obs.get("hero") or {}
    hp, max_hp = hero.get("hp"), hero.get("maxHp")
    money = hero.get("money")
    if hp is None or not max_hp or money is None:
        return 0
    fraction = hp / max_hp
    if money >= 50 and fraction <= 0.30:
        return 99 - OLD_SHOP_SCORE
    if money >= 200 and fraction <= 0.45:
        return 96 - OLD_SHOP_SCORE
    if money >= 50 and fraction <= 0.45:
        return 92 - OLD_SHOP_SCORE
    if money >= 200 and fraction <= 0.60 and (obs.get("room") or {}).get("biome") in ("Asphodel", "Elysium"):
        return (72 if (obs.get("room") or {}).get("depth") in PREBOSS_EXITS else 76) - OLD_SHOP_SCORE
    return 0


# --- 150 -------------------------------------------------------------------

@dataclass
class MiniBossVisit:
    log: str
    depth: int | None
    frame: int
    shadows: int = 0
    touchdowns: dict = field(default_factory=dict)
    hp: float = 0.0
    damage: dict = field(default_factory=dict)

    @property
    def touchdown_hits(self) -> int:
        return len(self.touchdowns)

    @property
    def touchdown_hp(self) -> float:
        return sum(hp_lost(event) for event in self.touchdowns.values())


def miniboss_visits(path):
    visit = None
    live_shadows = set()
    for row in stream_obs(path):
        if row is None:
            if visit:
                yield visit
            visit, live_shadows = None, set()
            continue
        obs = row["d"].get("obs") or {}
        room = obs.get("room") or {}
        name, depth = room.get("name"), room.get("depth")
        if visit and (name != MINIBOSS_ROOM or depth != visit.depth):
            yield visit
            visit, live_shadows = None, set()
        if name != MINIBOSS_ROOM or not room.get("combat") or obs.get("screens"):
            continue
        if visit is None:
            visit = MiniBossVisit(Path(path).stem, depth, row["f"])
        now = set()
        for enemy in obs.get("enemies") or ():
            if not (enemy.get("name") or "").startswith("Crusher"):
                continue
            if (enemy.get("windup") or {}).get("name") == CRUSHER_SHADOW:
                now.add(enemy.get("id"))
                if enemy.get("id") not in live_shadows:
                    visit.shadows += 1
        live_shadows = now
        info = row["d"].get("info") or {}
        dedupe_damage(visit.damage, info.get("heroDamage"))
        for event in info.get("heroDamage") or ():
            weapon = event.get("weapon") or ""
            if "Touchdown" in weapon:
                visit.touchdowns[(event.get("t"), event.get("hpAfter"))] = event
        visit.hp = sum(hp_lost(event) for event in visit.damage.values())
    if visit:
        yield visit


# --- 156 -------------------------------------------------------------------

@dataclass
class DoorExit:
    log: str
    frame: int
    room: str
    depth: int | None
    hp: float | None
    max_hp: float | None
    money: float | None
    old_reward: str | None
    new_reward: str | None
    shop_lit: bool
    next_room: str | None = None
    decided: bool = True
    score_frame: int | None = None
    by_333: bool = False  # the shop's score came from 333's lower thresholds


@dataclass
class ShopVisit:
    log: str
    room: str
    depth: int | None
    frame: int
    kind: str
    hp_in: float | None = None
    hp_out: float | None = None
    money_in: float | None = None
    money_out: float | None = None
    bought: list = field(default_factory=list)
    given_up: str | None = None
    next_boss: str | None = None
    next_fight: str | None = None
    attempt: int = 0
    old_would_skip: bool = False
    ware_ids: set = field(default_factory=set)
    ware_names: dict = field(default_factory=dict)
    stocked: bool = False
    caused_by_156: bool = False
    caused_by_333: bool = False
    undecided: bool = False
    new_reward: str | None = None
    old_reward: str | None = None
    score_frame: int | None = None

    @property
    def hp_gain(self) -> float | None:
        if self.hp_in is None or self.hp_out is None:
            return None
        return self.hp_out - self.hp_in

    @property
    def obols_spent(self) -> float | None:
        if self.money_in is None or self.money_out is None:
            return None
        return self.money_in - self.money_out


def shop_scan(path):
    """Last lit-door view of each exit, then the shop visit that followed."""
    exits, visits = [], []
    last_door = None
    last_room = None
    pending_exit = None
    visit = None
    next_boss_for = None
    saw_lit_shop = False
    attempt = 0
    last_depth = None

    def close_visit():
        nonlocal visit
        if visit is not None:
            visits.append(visit)
            visit = None

    for row in stream_obs(path):
        if row is None:
            # A hello can be a bridge reconnect. Keep the attempt unless depth
            # later falls, so a boss result cannot jump back to the previous run.
            close_visit()
            last_door = last_room = pending_exit = None
            saw_lit_shop = False
            continue
        obs = row["d"].get("obs") or {}
        room = obs.get("room") or {}
        name, depth = room.get("name"), room.get("depth")
        if depth is not None and last_depth is not None and depth < last_depth:
            attempt += 1
        if depth is not None:
            last_depth = depth
        key = (name, depth)
        if name and last_room and key != last_room:
            if last_door is not None:
                last_door.next_room = name
                exits.append(last_door)
                pending_exit = last_door
            close_visit()
            last_door = None
            saw_lit_shop = False
        if name:
            last_room = key

        doors = obs.get("doors") or []
        hp, max_hp, money = hud_hp(obs)
        # driver.take_door calls choose_door on the current observation and
        # does not restore a hidden HUD. Interact is not written to the input
        # log, so the take_door frame is not recorded. Score the last lit-door
        # frame whose HUD was readable, which is the last frame on which
        # choose_door could see HP, Obols and traits.
        if doors and any(d.get("lit") and d.get("reward") == "Shop" for d in doors):
            saw_lit_shop = True
        if (doors and any(d.get("lit") for d in doors) and hud_readable(obs)
                and (obs.get("hero") or {}).get("x") is not None):
            old = old_choose_door(obs)
            new = choose_door(obs)
            last_door = DoorExit(
                Path(path).stem, row["f"], name, depth, hp, max_hp, money,
                None if old is None else old.get("reward"),
                None if new is None else new.get("reward"),
                any(d.get("lit") and d.get("reward") == "Shop" for d in doors),
                decided=True, score_frame=row["f"],
                by_333=0 < _shop_bonus(obs) < 96 - OLD_SHOP_SCORE,
            )
        elif saw_lit_shop and last_door is None and doors and any(d.get("lit") for d in doors):
            last_door = DoorExit(
                Path(path).stem, row["f"], name, depth, None, None, None,
                None, None, True, decided=False, score_frame=None,
            )

        if pending_exit is not None and name and name != pending_exit.next_room:
            pending_exit = None
        if is_shop_room(name):
            if visit is None:
                visit = ShopVisit(Path(path).stem, name, depth, row["f"], shop_kind(name), attempt=attempt)
                if pending_exit is not None and pending_exit.next_room == name:
                    visit.undecided = not pending_exit.decided
                    visit.old_reward = pending_exit.old_reward
                    visit.new_reward = pending_exit.new_reward
                    visit.score_frame = pending_exit.score_frame
                    visit.old_would_skip = (
                        pending_exit.shop_lit and pending_exit.old_reward not in (None, "Shop"))
                    caused = (
                        pending_exit.decided and pending_exit.shop_lit
                        and pending_exit.new_reward == "Shop"
                        and pending_exit.old_reward not in (None, "Shop"))
                    visit.caused_by_156 = caused and not pending_exit.by_333
                    visit.caused_by_333 = caused and pending_exit.by_333
                    if visit.old_would_skip:
                        visit.given_up = pending_exit.old_reward
                pending_exit = None
            if hp is not None:
                if visit.hp_in is None:
                    visit.hp_in, visit.money_in = hp, money
                visit.hp_out, visit.money_out = hp, money
            wares = (row["d"].get("info") or {}).get("wares") or {}
            if (name and "_Shop" in name) or wares.get("reward") == "Shop" or wares.get("items"):
                visit.stocked = True
            for pickup in obs.get("pickups") or ():
                if pickup.get("ware") or pickup.get("cost") or pickup.get("price"):
                    visit.stocked = True
                    ident = pickup.get("id")
                    visit.ware_ids.add(ident)
                    visit.ware_names[ident] = pickup.get("name") or pickup.get("kind") or "ware"
            present = {pickup.get("id") for pickup in obs.get("pickups") or ()}
            gone = [ident for ident in list(visit.ware_ids) if ident not in present]
            for ident in gone:
                label = visit.ware_names.get(ident) or "ware"
                if label not in visit.bought:
                    visit.bought.append(label)
                visit.ware_ids.discard(ident)
        elif visit is not None:
            close_visit()

        if visit is None and visits and is_boss_room(name) and visits[-1].next_boss is None:
            next_boss_for = visits[-1]
        if next_boss_for is not None and is_boss_room(name):
            next_boss_for.next_boss = name
        if next_boss_for is not None and name and not is_boss_room(name) and not is_shop_room(name):
            if next_boss_for.next_boss and name != next_boss_for.next_boss:
                next_boss_for = None

    close_visit()
    if last_door is not None:
        exits.append(last_door)
    return exits, visits


def episode_attempts(episodes):
    """Number episodes by attempt: depth falling starts a new attempt."""
    attempt = 0
    last_depth = None
    numbered = []
    for row in episodes:
        depth = row.get("depth")
        if depth is not None and last_depth is not None and depth < last_depth:
            attempt += 1
        if depth is not None:
            last_depth = depth
        numbered.append((attempt, row))
    return numbered


def attach_boss_results(visits, episodes):
    """Fill next-boss and, for ordinary shops, the next fight from the same attempt."""
    if not episodes:
        for visit in visits:
            if visit.kind == "ordinary" and visit.next_fight is None:
                visit.next_fight = "not computable"
            if visit.next_boss and " " not in str(visit.next_boss):
                visit.next_boss = f"{visit.next_boss} not computable"
        return
    numbered = episode_attempts(episodes)
    for visit in visits:
        # Shop rooms are often missing from episodes.jsonl. Use the last
        # earlier room of the same attempt, then the next boss or fight.
        prior = [index for index, (attempt, row) in enumerate(numbered)
                 if attempt == visit.attempt and (visit.depth is None or (row.get("depth") or 0) < visit.depth)]
        if not prior:
            if visit.next_boss:
                visit.next_boss = f"{visit.next_boss} not computable"
            if visit.kind == "ordinary":
                visit.next_fight = "not computable"
            continue
        index = prior[-1]
        attempt = visit.attempt
        later = [row for later_attempt, row in numbered[index + 1:] if later_attempt == attempt]
        boss = next((row for row in later if is_boss_room(row.get("room"))), None)
        fight = next((row for row in later if row.get("outcome") and not is_shop_room(row.get("room"))), None)
        if boss:
            visit.next_boss = f"{boss['room']} {boss.get('outcome')}"
        elif visit.next_boss:
            visit.next_boss = f"{visit.next_boss} not computable"
        if visit.kind == "ordinary":
            visit.next_fight = (f"{fight['room']} {fight.get('outcome')}" if fight
                                else "not computable")


def shop_verdict(visits, kind) -> str:
    chosen = [visit for visit in visits if visit.kind == kind and visit.caused_by_156 and visit.stocked]
    gains = [visit.hp_gain for visit in chosen if visit.hp_gain is not None]
    if len(gains) < SHOP_MIN_VISITS:
        return (f"not enough data: {len(gains)} {kind} shop visits caused by 156, "
                f"need {SHOP_MIN_VISITS}")
    mean = sum(gains) / len(gains)
    if mean < SHOP_MIN_GAIN:
        return f"revert: mean HP gain {mean:.1f} over {len(gains)} {kind} visits, under {SHOP_MIN_GAIN:.0f}"
    return f"keep: mean HP gain {mean:.1f} over {len(gains)} {kind} visits, limit {SHOP_MIN_GAIN:.0f}"


# --- dashes, 157 and 158 ---------------------------------------------------

@dataclass
class DashPress:
    log: str
    frame: int
    room: str
    depth: int | None
    clock: float | None
    decisions_since: int | None
    seconds_since: float | None
    clock_only: bool
    fired: bool | None
    lava_after: bool | None
    started_in_lava: bool
    swing_after: bool
    combat: bool = False


def dash_presses(path, inputs) -> tuple[list[DashPress], str | None]:
    """Fresh dash presses with clock, decision count and whether they fired."""
    if inputs is None:
        return [], "the run record has no inputs.jsonl, so dash presses cannot be read"
    by_frame = {}
    for index, action in enumerate(inputs):
        by_frame.setdefault(action.get("frame"), []).append((index, action))

    presses = []
    last_press_clock = None
    last_press_decisions = 0
    decisions = 0
    held = False
    pending = []
    used_inputs = set()
    used_fires = set()
    last_room = None
    last_clock = None

    def close_pending(clock, hero, damage, ending=False):
        still = []
        for press in pending:
            if press.clock is None or clock is None:
                if ending and press.lava_after is None:
                    press.lava_after = False
                still.append(press)
                continue
            if clock - press.clock <= CLOCK_ONLY_WINDOW and not ending:
                if not press.started_in_lava and hero.get("lava"):
                    press.lava_after = True
                if not press.started_in_lava:
                    for event in damage:
                        weapon = event.get("weapon") or ""
                        if weapon.startswith("Lava") and 0 <= event.get("t", -1) - press.clock <= CLOCK_ONLY_WINDOW:
                            press.lava_after = True
                still.append(press)
            elif press.lava_after is None:
                press.lava_after = False
        pending[:] = still

    def finish_fires(clock, ending=False):
        for press in pending:
            if press.fired is not None or press.clock is None:
                continue
            if clock is not None and clock - press.clock > FIRE_MATCH:
                press.fired = False
            elif ending:
                press.fired = None  # unknown: the matching window is cut off

    for row in stream_obs(path):
        if row is None:
            finish_fires(last_clock, ending=True)
            close_pending(last_clock, {}, (), ending=True)
            last_press_clock, last_press_decisions, decisions, held = None, 0, 0, False
            pending.clear()
            last_room = None
            last_clock = None
            continue
        obs = row["d"].get("obs") or {}
        info = row["d"].get("info") or {}
        room = obs.get("room") or {}
        name, depth = room.get("name"), room.get("depth")
        clock = camera_time(info)
        hero = obs.get("hero") or {}
        combat = bool(room.get("combat")) and not obs.get("screens")
        if name and last_room and (name, depth) != last_room:
            finish_fires(clock, ending=True)
            close_pending(clock, hero, info.get("heroDamage") or (), ending=True)
            last_press_clock, last_press_decisions, held = None, 0, False
            pending.clear()
        if name:
            last_room = (name, depth)
        if clock is not None:
            last_clock = clock

        actions = []
        for index, action in by_frame.get(row["f"]) or ():
            if index in used_inputs:
                continue
            stamp = action.get("time")
            if stamp:
                try:
                    wall = datetime.fromisoformat(stamp).timestamp()
                except ValueError:
                    wall = None
                if wall is not None and abs(wall - row["t"]) > 1.0:
                    continue
            used_inputs.add(index)
            actions.append(action)
        for action in actions:
            decisions += 1
            buttons = action.get("buttons") or []
            pressed = "dash" in buttons
            if pressed and not held:
                seconds = None if last_press_clock is None or clock is None else clock - last_press_clock
                steps = None if last_press_clock is None else decisions - last_press_decisions
                clock_only = (seconds is not None and steps is not None
                              and seconds >= DASH_RECHARGE - 1e-6 and steps < DASH_DECISIONS)
                press = DashPress(Path(path).stem, row["f"], name or "", depth, clock,
                                  steps, seconds, clock_only, None, None, bool(hero.get("lava")),
                                  False, combat)
                presses.append(press)
                pending.append(press)
                last_press_clock, last_press_decisions = clock, decisions
            held = pressed

        close_pending(clock, hero, info.get("heroDamage") or ())

        recent_fires = []
        for event in info.get("heroFires") or ():
            key = (event.get("t"), event.get("weapon"), event.get("id"))
            if (event.get("weapon") or "").startswith(("RushWeapon", "SwordWeapon")):
                recent_fires.append(event)
        for press in pending:
            if press.clock is None:
                continue
            if press.fired is None:
                later = [other.clock for other in pending
                         if other is not press and other.clock is not None
                         and press.clock < other.clock <= press.clock + FIRE_MATCH]
                for event in recent_fires:
                    key = (event.get("t"), event.get("weapon"), event.get("id"))
                    if key in used_fires:
                        continue
                    if not (event.get("weapon") or "").startswith("RushWeapon"):
                        continue
                    if 0 <= event["t"] - press.clock <= FIRE_MATCH and (not later or event["t"] < min(later)):
                        press.fired = True
                        used_fires.add(key)
                        break
                if press.fired is None and clock is not None and clock - press.clock > FIRE_MATCH:
                    press.fired = False
            if clock is None:
                continue
            dt = clock - press.clock
            if 0 < dt <= POST_DASH_SWING:
                for event in recent_fires:
                    weapon = event.get("weapon") or ""
                    if weapon.startswith("SwordWeapon") and 0 < event["t"] - press.clock <= POST_DASH_SWING:
                        press.swing_after = True

    finish_fires(last_clock, ending=True)
    close_pending(last_clock, {}, (), ending=True)
    for press in presses:
        if press.lava_after is None:
            press.lava_after = False
    return presses, None


# --- 157 -------------------------------------------------------------------

@dataclass
class HydraFight:
    log: str
    depth: int | None
    frame: int
    launches: list = field(default_factory=list)
    hits: dict = field(default_factory=dict)
    damage: dict = field(default_factory=dict)
    fires: dict = field(default_factory=dict)
    t0: float | None = None
    t1: float | None = None
    owners: set = field(default_factory=set)
    variant: str | None = None
    phase_min: float | None = None
    phase_now: float | None = None
    hits_by_phase: dict = field(default_factory=lambda: {"open": 0, "mid": 0, "last": 0})

    @property
    def seconds(self) -> float:
        if self.t0 is None or self.t1 is None:
            return 0.0
        return max(0.0, self.t1 - self.t0)

    @property
    def main_launches(self) -> int:
        return sum(1 for owner, name, *_ in self.launches if owner in self.owners and name == "HydraDart")

    @property
    def main_hits(self) -> int:
        return sum(1 for event in self.hits.values()
                   if event.get("weapon") == "HydraDart"
                   and (event.get("attacker") or "").startswith("HydraHeadImmortal"))

    @property
    def raw_hp(self) -> float:
        return sum(hp_lost(event) for event in self.damage.values())

    @property
    def sword_fires(self) -> int:
        return sum(1 for event in self.fires.values()
                   if (event.get("weapon") or "").startswith("SwordWeapon"))


def hydra_fights(path):
    fight = None
    for row in stream_obs(path):
        if row is None:
            if fight:
                yield fight
            fight = None
            continue
        obs = row["d"].get("obs") or {}
        room = obs.get("room") or {}
        name, depth = room.get("name"), room.get("depth")
        if fight and (name != HYDRA_ROOM or depth != fight.depth):
            yield fight
            fight = None
        if name != HYDRA_ROOM or not room.get("combat") or obs.get("screens"):
            continue
        info = row["d"].get("info") or {}
        clock = camera_time(info)
        if fight is None:
            fight = HydraFight(Path(path).stem, depth, row["f"])
        if clock is not None:
            fight.t0 = clock if fight.t0 is None else fight.t0
            fight.t1 = clock
        for enemy in obs.get("enemies") or ():
            if (enemy.get("name") or "").startswith("HydraHeadImmortal"):
                fight.owners.add(enemy.get("id"))
                fight.variant = enemy.get("name")
                frac = enemy.get("hpFrac")
                if frac is not None:
                    fight.phase_now = frac
                    fight.phase_min = frac if fight.phase_min is None else min(fight.phase_min, frac)
        for shot in info.get("shots") or ():
            sname = shot.get("name") or ""
            # Handoff 157 counts HydraDart only, not HydraDartVolley.
            if sname == "HydraDart" and clock is not None and (shot.get("age") or 0) <= 0.06:
                start = clock - (shot.get("age") or 0)
                owner, angle = shot.get("owner"), shot.get("angle")
                if not any(prev_owner == owner and prev_name == sname
                           and abs((prev_angle or 0) - (angle or 0)) < 1.0
                           and abs(prev_start - start) <= 0.08
                           for prev_owner, prev_name, prev_angle, prev_start in fight.launches):
                    fight.launches.append((owner, sname, angle, start))
        for event in info.get("heroDamage") or ():
            fight.damage[(event.get("t"), event.get("weapon"), event.get("hpAfter"))] = event
            if (event.get("weapon") == "HydraDart"
                    and (event.get("attacker") or "").startswith("HydraHeadImmortal")):
                key = (event.get("t"), event.get("hpAfter"))
                if key not in fight.hits:
                    fight.hits[key] = event
                    phase = fight.phase_now
                    if phase is None or phase > 0.66:
                        fight.hits_by_phase["open"] += 1
                    elif phase > 0.33:
                        fight.hits_by_phase["mid"] += 1
                    else:
                        fight.hits_by_phase["last"] += 1
                else:
                    fight.hits[key] = event
        for event in info.get("heroFires") or ():
            fight.fires[(event.get("t"), event.get("weapon"), event.get("id"))] = event
    if fight:
        yield fight


def hydra_verdict(fights, presses, baseline_hp_per_min, baseline_sword_per_min) -> list[str]:
    lines = []
    launches = sum(fight.main_launches for fight in fights)
    hits = sum(fight.main_hits for fight in fights)
    seconds = sum(fight.seconds for fight in fights)
    raw = sum(fight.raw_hp for fight in fights)
    swords = sum(fight.sword_fires for fight in fights)
    minutes = seconds / 60.0 if seconds else 0.0
    rate = hits / launches if launches else None
    hp_per_min = raw / minutes if minutes else None
    sword_per_min = swords / minutes if minutes else None
    hydra_presses = [press for press in presses if press.room == HYDRA_ROOM]
    unfired = [press for press in hydra_presses if press.fired is False]
    unknown = [press for press in hydra_presses if press.fired is None]
    clock_only = [press for press in hydra_presses if press.clock_only]
    lava = [press for press in clock_only if press.lava_after]
    phases = {"open": 0, "mid": 0, "last": 0}
    for fight in fights:
        for key, count in getattr(fight, "hits_by_phase", {}).items():
            phases[key] += count

    with_launches = sum(1 for fight in fights if fight.main_launches)
    lines.append(f"sample: {len(fights)} fights, {with_launches} with any main-head HydraDart launches, "
                 f"{launches} HydraDart launches, {hits} HydraDart hits")
    lines.append(f"hits by phase: open {phases['open']}, mid {phases['mid']}, last {phases['last']}")
    if rate is None:
        lines.append("hits per launch: not computable: no main-head launches")
    else:
        lines.append(f"hits per launch: {hits}/{launches} = {rate:.3f} (keep at most {HYDRA_KEEP_HIT_RATE:.2f})")
    if hp_per_min is None:
        lines.append("raw HP per minute: not computable: fight length is missing")
    else:
        lines.append(f"raw HP per minute: {hp_per_min:.1f}")
    if sword_per_min is None:
        lines.append("sword fires per minute: not computable: fight length is missing")
    else:
        lines.append(f"sword fires per minute: {sword_per_min:.1f}")
    if hydra_presses:
        share = len(unfired) / len(hydra_presses)
        lines.append(f"dash presses: {len(hydra_presses)}, unfired {len(unfired)} ({share:.3f}), "
                     f"unknown {len(unknown)}, clock-only candidates {len(clock_only)}")
    else:
        lines.append("dash presses: not computable: no dash presses were read")
    lines.append("clock-only candidates: delivered dashes at least 0.85 s after the previous press "
                 "and before eight decisions. The detector sees inputs, not the policy's reason, "
                 "and a navigator dash looks the same.")
    lines.append(f"clock-only candidate dashes that entered lava: {len(lava)}")
    lines.append("a dash leading into a slam or a Roar: not computable: a later hit is not proof the dash caused it")
    lines.append("slam, Roar or lava escape with no dash after a dart dash: not computable: "
                 "the logs do not record that a protective dash was wanted and refused")
    if baseline_hp_per_min is None:
        lines.append("total raw HP per minute does not rise: not computable: no comparable baseline was given")
    else:
        lines.append(f"baseline raw HP per minute: {baseline_hp_per_min:.1f}")
    if baseline_sword_per_min is None:
        lines.append("sword fires within 5% of comparable fights: not computable: no comparable baseline was given")
    else:
        lines.append(f"baseline sword fires per minute: {baseline_sword_per_min:.1f}")

    revert_reasons = []
    if len(lava) >= 2:
        revert_reasons.append(f"{len(lava)} clock-only candidate dashes entered lava")
    decided = [press for press in hydra_presses if press.fired is not None]
    if (len(decided) >= UNFIRED_MIN_PRESSES and len(unfired) >= UNFIRED_MIN_COUNT
            and len(unfired) / len(decided) > HYDRA_UNFIRED):
        revert_reasons.append(f"{len(unfired)} of {len(decided)} decided dash presses did not fire")
    if revert_reasons:
        lines.append("limit: revert if a clock-allowed dash leads into lava, a slam or a Roar twice, "
                     "or if more than 5% of dash presses do not fire")
        lines.append("verdict: revert: " + "; ".join(revert_reasons))
        return lines

    lines.append("limit: keep for further evaluation after at least 3 fights and 100 main-head launches, "
                 "hits at most 15% of launches, total raw HP per minute does not rise, "
                 "sword fires per minute within 5% of comparable fights")
    dart_fights = sum(1 for fight in fights if fight.main_launches)
    if dart_fights < HYDRA_MIN_FIGHTS or launches < HYDRA_MIN_LAUNCHES:
        lines.append(f"verdict: not enough data: {dart_fights} fights with HydraDart launches and {launches} launches, "
                     f"need {HYDRA_MIN_FIGHTS} and {HYDRA_MIN_LAUNCHES}")
        return lines
    unchecked = []
    if not hydra_presses:
        unchecked.append("dash presses were not read")
    if hp_per_min is None or sword_per_min is None:
        unchecked.append("fight rates were not measured")
    if baseline_hp_per_min is None:
        unchecked.append("raw HP per minute against a comparable baseline")
    if baseline_sword_per_min is None:
        unchecked.append("sword fires within 5% of comparable fights")
    unchecked.append("slam or Roar after a clock-allowed dash")
    unchecked.append("a protective dash refused after a dart dash")
    if rate is not None and rate > HYDRA_KEEP_HIT_RATE:
        lines.append(f"verdict: not enough data: hits per launch {rate:.3f} is above {HYDRA_KEEP_HIT_RATE:.2f}")
        return lines
    if baseline_hp_per_min is not None and hp_per_min is not None and hp_per_min > baseline_hp_per_min:
        lines.append("verdict: not enough data: raw HP per minute rose")
        return lines
    if (baseline_sword_per_min is not None and sword_per_min is not None
            and abs(sword_per_min - baseline_sword_per_min) > 0.05 * baseline_sword_per_min):
        lines.append("verdict: not enough data: sword fires per minute moved by more than 5%")
        return lines
    lines.append("verdict: numeric limits met, lead to check: " + "; ".join(unchecked))
    return lines


# --- 158 -------------------------------------------------------------------

def asphodel_combat(path) -> tuple[int, int, int, float, float, float]:
    """Asphodel entries, completed traversals and combat rates from B_ combat rooms.

    Lead decision, 2026-12-19: print entries that include a fight and completed
    traversals that reached B_PostBoss01 or B_Boss01. The minimum of 3 uses
    entries with at least 3 combat rooms, so a death in the first room does
    not count.
    """
    entries = completed = qualified = 0
    last_depth = None
    in_asphodel = False
    combat_rooms = set()
    reached_end = False
    seconds = 0.0
    last_clock = None
    last_combat = False
    damage = {}
    fires = {}

    def close():
        nonlocal entries, completed, qualified, combat_rooms, reached_end, in_asphodel
        if in_asphodel and combat_rooms:
            entries += 1
            if len(combat_rooms) >= 3:
                qualified += 1
            if reached_end:
                completed += 1
        in_asphodel = False
        combat_rooms = set()
        reached_end = False

    for row in stream_obs(path):
        if row is None:
            close()
            last_depth = None
            last_clock, last_combat = None, False
            continue
        obs = row["d"].get("obs") or {}
        info = row["d"].get("info") or {}
        room = obs.get("room") or {}
        depth = room.get("depth")
        name = room.get("name") or ""
        if depth is not None and last_depth is not None and depth < last_depth:
            close()
        if depth:
            last_depth = depth
        asphodel = name.startswith(ASPHODEL_PREFIX)
        if asphodel:
            in_asphodel = True
            if name in ("B_Boss01", "B_PostBoss01"):
                reached_end = True
        elif in_asphodel and name:
            close()
        clock = camera_time(info)
        combat = asphodel and bool(room.get("combat")) and not obs.get("screens")
        if combat:
            combat_rooms.add((name, depth))
        if combat and last_combat and clock is not None and last_clock is not None and clock >= last_clock:
            seconds += clock - last_clock
        last_clock, last_combat = clock, combat
        if combat:
            for event in info.get("heroDamage") or ():
                damage[(event.get("t"), event.get("weapon"), event.get("hpAfter"))] = event
            for event in info.get("heroFires") or ():
                fires[(event.get("t"), event.get("weapon"), event.get("id"))] = event
    close()
    hp = sum(hp_lost(event) for event in damage.values())
    swords = sum(1 for event in fires.values() if (event.get("weapon") or "").startswith("SwordWeapon"))
    return entries, completed, qualified, seconds, hp, swords


def dash_verdict(presses, entries, completed, traversals, hp_per_min, sword_per_min,
                 baseline_hp, baseline_sword) -> list[str]:
    clock_only = [press for press in presses
                  if press.clock_only and press.room.startswith(ASPHODEL_PREFIX) and press.combat]
    delivered = clock_only
    unfired = [press for press in delivered if press.fired is False]
    unknown = [press for press in delivered if press.fired is None]
    lava = [press for press in delivered if press.lava_after]
    swings = [press for press in delivered if press.swing_after]
    lines = [
        f"sample: {entries} Asphodel entries with a fight, {completed} completed traversals, "
        f"{traversals} entries with at least 3 combat rooms, {len(delivered)} delivered clock-only candidates "
        f"(old 8-decision counter would still have refused them)",
        "clock-only candidates: delivered dashes at least 0.85 s after the previous press "
        "and before eight decisions. The detector sees inputs, not the policy's reason, "
        "and a navigator dash looks the same.",
        f"clock-only candidates that fired: {sum(1 for press in delivered if press.fired)} of {len(delivered)}"
        f" ({len(unknown)} unknown)",
        f"clock-only candidates with a sword fire within {POST_DASH_SWING:.2f} s: {len(swings)}",
        f"clock-only candidate dashes that entered lava: {len(lava)}",
    ]
    lines.append("navigator lava vetoes: not computable: a veto never appears in the delivered inputs")
    lines.append("later slam, ring, petrify or lava escape left uncovered: not computable: "
                 "the logs do not record that a protective dash was wanted and refused")
    if hp_per_min is None:
        lines.append("raw HP lost per combat minute: not computable: combat time is missing")
    else:
        lines.append(f"raw HP lost per combat minute: {hp_per_min:.1f}")
    if sword_per_min is None:
        lines.append("sword fires per combat minute: not computable: combat time is missing")
    else:
        lines.append(f"sword fires per combat minute: {sword_per_min:.1f}")
    if baseline_hp is None:
        lines.append("raw HP per combat minute at or below the comparable baseline: "
                     "not computable: no comparable baseline was given")
    if baseline_sword is None:
        lines.append("sword fires within 5% of comparable fights: not computable: no comparable baseline was given")

    lines.append("limit: revert if two clock-only dashes land in lava or leave a later escape uncovered; "
                 "revert if more than 5% of delivered clock-only presses have no fire after 20 requests; "
                 "keep provisionally after 3 Asphodel traversals and 20 delivered clock-only requests, "
                 "at least 95% firing, HP per combat minute at or below baseline, sword fires within 5%")
    decided = [press for press in delivered if press.fired is not None]
    if len(lava) >= 2:
        lines.append(f"verdict: revert: {len(lava)} clock-only candidate dashes entered lava")
        return lines
    if len(decided) >= DASH_MIN_REQUESTS and len(unfired) / len(decided) > HYDRA_UNFIRED:
        lines.append(f"verdict: revert: {len(unfired)} of {len(decided)} clock-only candidates had no fire")
        return lines
    if traversals < DASH_MIN_TRAVERSALS or len(delivered) < DASH_MIN_REQUESTS:
        lines.append(f"verdict: not enough data: {traversals} traversals and {len(delivered)} "
                     f"clock-only candidates, need {DASH_MIN_TRAVERSALS} and {DASH_MIN_REQUESTS}")
        return lines
    unchecked = []
    if not delivered:
        unchecked.append("press records")
    if unknown:
        unchecked.append("presses whose fire window was cut off")
    if hp_per_min is None or sword_per_min is None:
        unchecked.append("Asphodel combat rates")
    if baseline_hp is None:
        unchecked.append("raw HP per combat minute against a comparable baseline")
    if baseline_sword is None:
        unchecked.append("sword fires within 5% of comparable fights")
    unchecked.append("navigator lava vetoes")
    unchecked.append("a later escape left uncovered")
    fired_share = (sum(1 for press in decided if press.fired) / len(decided)) if decided else None
    if fired_share is not None and fired_share < 0.95:
        lines.append(f"verdict: not enough data: only {fired_share:.3f} of decided clock-only candidates fired")
        return lines
    if baseline_hp is not None and hp_per_min is not None and hp_per_min > baseline_hp:
        lines.append("verdict: not enough data: raw HP per combat minute is above the baseline")
        return lines
    if (baseline_sword is not None and sword_per_min is not None
            and abs(sword_per_min - baseline_sword) > 0.05 * baseline_sword):
        lines.append("verdict: not enough data: sword fires per combat minute moved by more than 5%")
        return lines
    lines.append("verdict: numeric limits met, lead to check: " + "; ".join(unchecked))
    return lines


# --- report ----------------------------------------------------------------

def baseline_note(logs_meta, fix) -> str | None:
    missing = []
    unknown = []
    present = []
    for stem, has in logs_meta:
        if has == "mixed":
            missing.append(stem + " mixed")
        elif has is False:
            missing.append(stem)
        elif has is None:
            unknown.append(stem)
        else:
            present.append(stem)
    if any(item.endswith(" mixed") for item in missing) or (missing and present):
        return ("mixed sample: code.tar.gz disagrees or lacks this fix in " + ", ".join(missing)
                + "; figures only, no verdict")
    if missing:
        return ("baseline: code.tar.gz lacks this fix in " + ", ".join(missing)
                + "; figures only, no verdict")
    if unknown:
        return ("unknown: code.tar.gz missing for " + ", ".join(unknown)
                + "; figures only, no verdict")
    return None


def print_section(title, figures, verdicts, note):
    print(f"== {title} ==")
    for line in figures:
        print(line)
    if note:
        print(note)
    else:
        for line in verdicts:
            print(line)
    print()


def split_verdicts(lines):
    figures = [line for line in lines if not line.startswith("verdict:")]
    verdicts = [line for line in lines if line.startswith("verdict:")]
    return figures, verdicts


def score(logs, runs_root=None, baseline_157_hp=None, baseline_157_sword=None,
          baseline_158_hp=None, baseline_158_sword=None):
    logs = [Path(path) for path in logs]

    logs_meta = []
    runs = {}
    for log in logs:
        found = runs_for(log, runs_root)
        runs[log] = found
        logs_meta.append((log.stem, {fix: log_has_fix(found, fix) for fix in FIX_MARKERS}))

    # 150
    visits_150 = [visit for log in logs for visit in miniboss_visits(log)]
    body = [f"sample: {len(visits_150)} B_MiniBoss01 visits"]
    for visit in visits_150:
        body.append(f"{visit.log} depth {visit.depth} frame {visit.frame}: "
                    f"{visit.shadows} touchdown shadows, {visit.touchdown_hits} touchdown hits, "
                    f"{visit.touchdown_hp:.0f} touchdown HP, {visit.hp:.0f} HP lost")
    body.append("limit: none written; report only, no verdict")
    print_section("150 Skull-Crusher touchdown", body, [], baseline_note(
        [(stem, flags["150"]) for stem, flags in logs_meta], "150"))

    # 152, reused
    fights_152 = [fight for log in logs for fight in megagorgon_fights(log)]
    body = [f"sample: {len(fights_152)} visits, {sum(fight.shots for fight in fights_152)} shots"]
    body.append("log depth frame seconds shots hits hits/shot dashes stone_s touchdown_hits after_dash lava_entries gap_s idle_s")
    for fight in fights_152:
        body.append(" ".join(str(part) for part in (
            fight.log, fight.depth, fight.frame, f"{fight.seconds:.1f}", fight.shots, len(fight.hits),
            f"{len(fight.hits) / max(1, fight.shots):.2f}", len(fight.dashes), f"{fight.stone:.1f}",
            len(fight.touchdowns), fight.touchdowns_after_dash, fight.lava_entries,
            f"{fight.gap:.1f}", f"{fight.idle:.1f}")))
    body.append("limit: keep at 0.40 hits per shot or less after 3 visits and 150 shots; "
                "revert at 0.50 or more, or at once on more than 4 touchdown hits in a visit, "
                "a swing gap over 15 s, or no swing or cast for over 35 s in one visit or over 15 s in two")
    raw = megagorgon_verdict(fights_152)
    mapped = raw.replace("too early", "not enough data").replace("undecided", "not enough data")
    print_section("152 Megagorgon petrifying shots", body, ["verdict: " + mapped], baseline_note(
        [(stem, flags["152"]) for stem, flags in logs_meta], "152"))

    # 156
    all_exits, all_shops = [], []
    for log in logs:
        exits, visits = shop_scan(log)
        attach_boss_results(visits, load_episodes(runs[log]))
        all_exits.extend(exits)
        all_shops.extend(visits)
    skipped = [visit for visit in all_shops if visit.caused_by_156 and visit.stocked]
    other = [visit for visit in all_shops if visit.stocked and not visit.caused_by_156]
    undecided = [door for door in all_exits if door.shop_lit and not door.decided]
    changed_exits = [door for door in all_exits
                     if door.decided and door.shop_lit and door.new_reward == "Shop" and not door.by_333
                     and door.old_reward not in (None, "Shop")]
    body = [
        "driver: take_door scores choose_door on the current observation and does not restore a hidden HUD; "
        "interact is not in the input log, so the take_door frame is not recorded. "
        "Each exit is scored from its last lit-door frame with a readable HUD.",
        f"sample: {len(skipped)} shop visits caused by 156 "
        "(new rule chooses the shop, old rule chooses another lit door, hero entered the shop)",
        f"exits where 156 would change the door: {len(changed_exits)}",
        f"undecided exits: {len(undecided)} (lit shop, no readable HUD while the doors were lit)",
    ]
    for kind in ("pre-boss", "ordinary"):
        group = [visit for visit in skipped if visit.kind == kind]
        gains = [visit.hp_gain for visit in group if visit.hp_gain is not None]
        mean = f"{sum(gains) / len(gains):.1f}" if gains else "n/a"
        body.append(f"{kind}: {len(group)} visits, mean HP gain {mean}")
        for visit in group:
            body.append(
                f"  {visit.log} {visit.room} depth {visit.depth} frame {visit.frame} "
                f"scored at {visit.score_frame}: "
                f"HP {visit.hp_in} -> {visit.hp_out}, Obols spent {visit.obols_spent}, "
                f"bought {visit.bought or '-'}, gave up {visit.given_up}, next boss {visit.next_boss}"
                + (f", next fight {visit.next_fight}" if visit.kind == "ordinary" else ""))
    for kind in ("pre-boss", "ordinary"):
        gains = [visit.hp_gain for visit in all_shops
                 if visit.caused_by_333 and visit.stocked and visit.kind == kind and visit.hp_gain is not None]
        body.append(f"caused by 333, {kind}: {len(gains)} visits, mean HP gain "
                    + (f"{sum(gains) / len(gains):.1f}" if gains else "n/a") + " (its bars are in handoff 333)")
    body.append(f"not caused by 156: {len(other)} stocked shop visits, outside the mean")
    for visit in other:
        why = "undecided HUD" if visit.undecided else (
            f"new {visit.new_reward}, old {visit.old_reward}")
        body.append(
            f"  {visit.log} {visit.room} depth {visit.depth} frame {visit.frame}: "
            f"{why}; HP {visit.hp_in} -> {visit.hp_out}, Obols spent {visit.obols_spent}"
            + (f", next fight {visit.next_fight}" if visit.kind == "ordinary" else ""))
    body.append("limit: revert the ordinary-shop part if its mean HP gain is under 25 over at least 8 such visits, "
                "and the pre-boss part likewise")
    print_section("156 shop doors", body, [
        "verdict ordinary: " + shop_verdict(all_shops, "ordinary"),
        "verdict pre-boss: " + shop_verdict(all_shops, "pre-boss"),
    ], baseline_note([(stem, flags["156"]) for stem, flags in logs_meta], "156"))

    all_presses = []
    missing_inputs = []
    for log in logs:
        inputs = load_inputs(runs[log])
        presses, _ = dash_presses(log, inputs)
        all_presses.extend(presses)
        if inputs is None:
            missing_inputs.append(log.stem)

    fights_157 = [fight for log in logs for fight in hydra_fights(log)]
    body = []
    if missing_inputs:
        body.append("dash presses: not computable: no inputs.jsonl for " + ", ".join(missing_inputs))
    for fight in fights_157:
        minutes = fight.seconds / 60.0 if fight.seconds else 0.0
        body.append(
            f"{fight.log} depth {fight.depth} frame {fight.frame}: "
            f"variant {fight.variant or 'unknown'}, "
            f"{fight.main_launches} HydraDart launches, {fight.main_hits} hits, "
            f"phase hits {fight.hits_by_phase}, "
            f"{fight.raw_hp:.0f} raw HP, {fight.seconds:.1f} s, "
            f"phase min {fight.phase_min}, "
            f"sword fires {fight.sword_fires}"
            + (f", {fight.raw_hp / minutes:.1f} HP/min" if minutes else ""))
    figures, verdicts = split_verdicts(
        hydra_verdict(fights_157, all_presses, baseline_157_hp, baseline_157_sword))
    body.extend(figures)
    print_section("157 Hydra dash recharge", body, verdicts, baseline_note(
        [(stem, flags["157"]) for stem, flags in logs_meta], "157"))

    entries = completed = traversals = 0
    seconds = hp = swords = 0.0
    for log in logs:
        e, c, t, s, h, w = asphodel_combat(log)
        entries += e
        completed += c
        traversals += t
        seconds += s
        hp += h
        swords += w
    minutes = seconds / 60.0 if seconds else 0.0
    hp_per_min = hp / minutes if minutes else None
    sword_per_min = swords / minutes if minutes else None
    figures, verdicts = split_verdicts(
        dash_verdict(all_presses, entries, completed, traversals, hp_per_min, sword_per_min,
                     baseline_158_hp, baseline_158_sword))
    if missing_inputs:
        figures.insert(0, "clock-only requests: not computable: no inputs.jsonl for " + ", ".join(missing_inputs))
    print_section("158 protective dash recharge", figures, verdicts, baseline_note(
        [(stem, flags["158"]) for stem, flags in logs_meta], "158"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", type=Path, nargs="+", help="bridge JSONL logs")
    parser.add_argument("--runs", type=Path, help="directory of run records")
    parser.add_argument("--baseline-157-hp-per-min", type=float)
    parser.add_argument("--baseline-157-sword-per-min", type=float)
    parser.add_argument("--baseline-158-hp-per-min", type=float)
    parser.add_argument("--baseline-158-sword-per-min", type=float)
    args = parser.parse_args()
    score(args.logs, args.runs, args.baseline_157_hp_per_min, args.baseline_157_sword_per_min,
          args.baseline_158_hp_per_min, args.baseline_158_sword_per_min)


if __name__ == "__main__":
    main()
