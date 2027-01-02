"""Gymnasium environment for a single combat encounter in a running game."""

from __future__ import annotations

import math
import re
import time
from time import thread_time

from agent.input.timing import wait
from collections import Counter
from collections.abc import Callable, Iterator
from copy import deepcopy
from dataclasses import dataclass, replace
from functools import partial
from typing import Protocol

import gymnasium as gym
import numpy as np

from agent.bridge.game import BridgeMessage
from agent.input import Action
from agent.input.watchdog import CombatInputWatchdog, RUSH_FIRES
from agent.macro.driver import MIN_PRESS_S, SETTLE_LATENCY, WALK_FASTEST, timed_pulse_reach

from .actions import AIM_SECTORS, BUTTONS, CALL, CAST, DASH, IDLE, MOVEMENTS, decode_action
from .camera_view import enemy_view
from .lightning import picture, visible_lightning
from .navigation import COMBAT_GUARD_STEP, Navigator, held_walk_room
from .observations import ATTACK_MEMORY_S, OBSERVATION_SIZE, HistoryEncoder, visible_hud
from .shot_view import ShotView

# The live032 pulse log measured a 5.10 ms maximum release call. At a
# 35 ms press, both 5.00 and 5.10 ms round up to five 120 Hz updates
# before the phase allowance in timed_pulse_reach.
_BANK_PULSE_GAME_SECONDS = 0.035


def bank_pulse_seconds(speed: float) -> float:
    return max(MIN_PRESS_S, _BANK_PULSE_GAME_SECONDS / max(1.0, speed))


def bank_pulse_reach(speed: float) -> float:
    return timed_pulse_reach(bank_pulse_seconds(speed), speed)


# A full walking step on an island route. The release is timed, so a slow
# decision cannot carry the hero past COMBAT_GUARD_STEP towards lava (Grok
# review of 2b63d86): timed_pulse_reach(0.1, 1) is under 99 units.
_ISLAND_WALK_GAME_SECONDS = 0.1


def island_walk_seconds(speed: float | None) -> float:
    return max(MIN_PRESS_S, _ISLAND_WALK_GAME_SECONDS / max(1.0, speed or 1.0))  # None: left as it is


# The held walk (handoff 194). In navigation.HELD_WALK_ROOMS a timed island step may keep
# its key down while he waits for the next frames, instead of standing still.
# Of 601 live holds 95% ended within 0.153 s, when the frames came (handoff 226).
# Late frames must not carry him past a turn or a takeoff.
HELD_WALK_LONGEST = 0.15
# From the pose the decision saw he went at most 80 units beyond the fastest
# walk times the hold, until he rested: 1,303 recorded walks (live098 to
# live104) on an observation at most HELD_WALK_AGE old, with no dash before.
HELD_WALK_MARGIN = 100.0
HELD_WALK_AGE = 0.1
MAGMA_SECONDS = 8.0 + 0.5   # a pool lasts 8 s from its landing; frames may run late
HELD_WALK_AFTER_DASH = 0.6  # a dash still carried him up to 212 units further


def held_walk_reach(seconds: float) -> float:
    """The floor that must be clear for a key held this long at normal speed."""
    return WALK_FASTEST * seconds + HELD_WALK_MARGIN


_FRAME_SECONDS = 0.05  # game time, mod/AgentBridge.lua's observation interval
# LastStand slows the game clock, so game-time observations can be about 2.6 s apart at 1x (live070).
DEATH_DEFIANCE_GRACE_S = 3.5
# A boss's death presentation runs between the combat flag turning false and
# the encounter completing (live075 A_Boss01: 158 frames, about 8 s, with no
# required enemy left). Keep waiting for the latched ending that long, capped
# in wall seconds (handoff 101).
ENCOUNTER_END_GRACE_S = 20.0
_SWORD_SWINGS = {"SwordWeapon", "SwordWeapon2", "SwordWeapon3", "SwordWeaponDash", "SwordWeaponWave"}
_WAVE_WEAPON = "SwordThrustWave"
_WAVE_SECONDS = 1.15  # 1050 units at 950 units/s, rounded up to one bridge frame


class Bridge(Protocol):
    latest_obs: BridgeMessage | None

    def policy_obs(self) -> dict | None: ...
    def command(self, cmd: str, timeout: float = 10.0, **fields) -> dict: ...


class InputController(Protocol):
    def apply(self, action: Action) -> None: ...
    def release_all(self) -> None: ...


@dataclass(frozen=True)
class RewardConfig:
    enemy_damage_scale: float = 100.0  # HP and armour points per reward unit
    hero_damage_weight: float = 2.0    # per max HP lost
    kill_bonus: float = 0.25
    room_clear_bonus: float = 2.0
    death_penalty: float = 2.0
    time_penalty: float = 0.01         # per decision
    # Minimum follow-up for a fired sword swing. Child projectiles can extend it.
    whiff_penalty: float = 0.0
    whiff_window_steps: int = 5        # 0.5 s of game time at two frames per step
    neutral_hp_penalty: float = 0.0    # per HP lost to Neutral sources
    revive_penalty: float = 0.5        # per Death Defiance spent
    last_revive_penalty: float = 0.0   # additional cost for the last pip
    lava_exposure_penalty: float = 0.0     # per game second
    poison_exposure_penalty: float = 0.0   # per game second
    # Per dash the hero fires (rush variants in the hidden fire ledger). Live
    # 2026-11-27 PPO cycle 1 dashed 64 times a game-minute at evaluation,
    # most with no wind-up near: the dash's invulnerability was free.
    dash_penalty: float = 0.0

    def __post_init__(self) -> None:
        if not math.isfinite(self.enemy_damage_scale) or self.enemy_damage_scale <= 0:
            raise ValueError("enemy_damage_scale must be positive and finite")
        if type(self.whiff_window_steps) is not int or self.whiff_window_steps < 1:
            raise ValueError("The whiff window must be at least one step")
        for name in ("whiff_penalty", "neutral_hp_penalty", "revive_penalty", "last_revive_penalty",
                     "lava_exposure_penalty", "poison_exposure_penalty", "dash_penalty"):
            value = getattr(self, name)
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} must be finite and non-negative")


@dataclass(frozen=True)
class CombatConfig:
    frames_per_step: int = 2
    max_steps: int = 1800  # three minutes at two 0.05 s frames per step
    # Boss and mini-boss rooms run longer: live 2026-12-04 (live052b, live052d)
    # two of four A_MiniBoss04 fights (the splitting Brimstone mini-boss, 43
    # and 44+ kills) were still being won when the 3-minute limit stopped the
    # runner and the unattended hero died. Ten minutes in mini-boss and boss
    # rooms (A_MiniBoss01, B_Boss01, D_Boss01, ...); None applies max_steps
    # everywhere, as an explicit cap does (Codex review of 92a0532).
    boss_max_steps: int | None = 6000
    reset_timeout: float = 60.0  # wall seconds, including manual room entry
    step_timeout: float = 3.0    # wall seconds
    poll_interval: float = 0.005
    game_speed: float | None = None  # None leaves the bridge's current speed in place
    # Route stalled walks round walls over known floor (agent/env/navigation.py).
    navigate: bool = True
    reward: RewardConfig = RewardConfig()
    # Experimental until measured against a live camera export.
    filter_offscreen_enemies: bool = False

    def __post_init__(self) -> None:
        for value in (self.frames_per_step, self.max_steps,
                      self.max_steps if self.boss_max_steps is None else self.boss_max_steps):
            if not isinstance(value, int) or value < 1:
                raise ValueError("Frame and step counts must be positive integers")
        for value in (self.reset_timeout, self.step_timeout, self.poll_interval):
            if not math.isfinite(value) or value <= 0:
                raise ValueError("Timeouts and poll interval must be positive and finite")
        if self.game_speed is not None and not 0.1 <= self.game_speed <= 10.0:
            raise ValueError("Game speed must be between 0.1 and 10.0")


@dataclass(frozen=True)
class _Snapshot:
    frame: int
    visible: dict
    message: BridgeMessage
    shown: dict | None = None  # the last well-formed `obs.view` of this room visit

    @property
    def ledger(self) -> dict:
        return self.message.data.get("info") or {}


@dataclass
class _Swing:
    deadline: int  # bridge frame through which to wait for every associated weapon
    fires: dict[int, tuple[str, float, float]]  # id -> weapon, fire time, seconds to impact
    answered: bool = False  # hit confirmed or attribution uncertain


def _combat(snapshot: _Snapshot) -> bool | None:
    return snapshot.visible.get("room", {}).get("combat")


def _dead(snapshot: _Snapshot) -> bool:
    # A zero HP frame can precede Death Defiance. The visible death state wins.
    return snapshot.visible.get("hero", {}).get("dead") is True


def death_defiance_pending(visible: dict | None) -> bool:
    """The visible zero-HP frame can precede Death Defiance or a final death."""
    hero = (visible or {}).get("hero") or {}
    return hero.get("hp") == 0 and hero.get("dead") is False


def _paused(snapshot: _Snapshot) -> bool:
    # Any engine menu on top (pause, the corrupted-save notice seen live as
    # "ExitConfirmDialog", ...) swallows input, so it is not a decision frame.
    return snapshot.visible.get("screen") not in (None, "InGameUI")


# Mini-boss and boss rooms by name family (A_MiniBoss01, B_Boss02, D_Boss01).
# PreBoss/PostBoss rooms and debug templates such as BaseStyxMiniBoss do not
# match (Codex review of 92a0532).
_BOSS_ROOM = re.compile(r"^[A-Z]_(?:MiniBoss|Boss)\d+$")


def step_limit(config: "CombatConfig", room: dict | None) -> int:
    """Steps allowed in this room: longer for boss and mini-boss rooms."""
    name = (room or {}).get("name") or ""
    if config.boss_max_steps is not None and _BOSS_ROOM.match(name):
        return config.boss_max_steps
    return config.max_steps


def _room_changed(before: _Snapshot, after: _Snapshot) -> bool:
    old = before.visible.get("room", {})
    new = after.visible.get("room", {})
    return any(key in old and key in new and old[key] != new[key] for key in ("name", "depth"))


def _policy_view(snapshot: _Snapshot, before: _Snapshot | None = None, *,
                 filter_offscreen_enemies: bool = False, magma_observations=(), shots=()) -> dict:
    """The visible observation, plus after a step the bridge frames (0.05 s
    of game time each) since the previous decision. That is elapsed game
    time, which the history encoder already takes as input; the heuristic
    times Meg's beam ticks with it (handoff 041). It is a difference, not
    the absolute frame, so the same steps give the same info.

    Fury lightning rows move from the logging-only ledger into the view only
    once their ring is drawn and on screen (agent/env/lightning.py, handoff
    091). Likewise `shots` holds only the gated rows of ShotView (handoff
    168). The encoded vector never sees either."""
    visible = enemy_view(snapshot.visible) if filter_offscreen_enemies else snapshot.visible
    view = deepcopy(visible)
    ledger = snapshot.ledger
    rows = ledger.get("groundWarnings") if isinstance(ledger, dict) else None
    # Only gated rows: anything else under this key is dropped.
    view.pop("groundWarnings", None)
    last = snapshot.shown
    if last is None and before is not None and not _room_changed(before, snapshot):
        last = before.shown or before.visible.get("view")
    lightning = visible_lightning(rows, view.get("hero"), view.get("view"), last)
    if lightning:
        view["groundWarnings"] = lightning
    view.pop("shots", None)
    if shots:
        view["shots"] = list(shots)
    if before is not None:
        view["elapsed_frames"] = max(0, snapshot.frame - before.frame)
        if snapshot.frame <= before.frame or snapshot.message.t < before.message.t:
            view.pop("magmaLandings", None)
            return view
        # Decisions sample the stream and can skip the frame of an impact.
        # Carry forward its visible event once, within this room visit.
        room = view.get("room") or {}
        landings = []
        for message in magma_observations:
            if (message.frame is None or not before.frame < message.frame < snapshot.frame
                    or not before.message.t < message.t <= snapshot.message.t):
                continue
            observed = message.data.get("obs") or {}
            source = observed.get("room") or {}
            if (source.get("name"), source.get("depth")) == (room.get("name"), room.get("depth")):
                elapsed = (snapshot.frame - message.frame) * _FRAME_SECONDS
                landings.extend({**row, "age": row.get("age", 0) + elapsed}
                                for row in observed.get("magmaLandings") or ()
                                if row.get("age", 0) + elapsed < 8)
        if landings:
            view["magmaLandings"] = landings + (view.get("magmaLandings") or [])
    return view


def _encounter_end_pending(snapshot: _Snapshot) -> bool:
    """Combat is over on screen and the bridge sees no live required enemy,
    but the encounter has not completed yet (hidden; wait timing and outcome
    only, never policy input). Menus count: after Hades dies his dialogue and
    the run-clear screen wait for input before the encounter completes
    (Grok, 101)."""
    return (_combat(snapshot) is False and not _dead(snapshot)
            and snapshot.ledger.get("requiredEnemies") is False)


def _decision_frame(snapshot: _Snapshot) -> bool:
    return _dead(snapshot) or (_combat(snapshot) is not None and not _paused(snapshot))


def _outcome(before: _Snapshot, after: _Snapshot) -> str | None:
    ending = after.ledger.get("encounterEnding") or {}
    encounter = before.ledger.get("encounterId")
    if encounter is not None and ending.get("id") == encounter:
        return ending.get("outcome")
    if _room_changed(before, after):
        return "room_changed"
    if _dead(after):
        return "dead"
    if _combat(after) is False and not _paused(after):
        # Live bridge snapshots require explicit completion. For older data,
        # a false flag can count only without known live required enemies.
        required = after.ledger.get("requiredEnemies")
        if required is None:
            required = any(row.get("required", True) and (row.get("hp") or 0) > 0
                           for row in _events(after.ledger, "enemyHealth"))
            if not isinstance(after.ledger.get("enemyHealth"), list):
                required |= bool(after.visible.get("enemies"))
        if not required and encounter is None:
            return "cleared"
    return None


def _events(data: dict, name: str) -> list[dict]:
    rows = data.get(name)
    return rows if isinstance(rows, list) else []


def _event_key(row: dict) -> tuple:
    if row.get("id") is not None:
        return ("id", row["id"])
    return tuple(sorted(row.items()))


def _new_events(old: dict, new: dict, name: str) -> Iterator[dict]:
    # Older rows can lack IDs. Subtract occurrences for those so identical
    # events on the same world tick still count separately.
    known = Counter(map(_event_key, _events(old, name)))
    for row in _events(new, name):
        key = _event_key(row)
        if known[key]:
            known[key] -= 1
        else:
            yield row


class EnemyProgress:
    """Encounter-local damage and confirmed kills, shared by reward and scoring."""

    def __init__(self, ledger: dict) -> None:
        self.minimum: dict[tuple, tuple[float, float]] = {}
        self.phase: dict[int, int | None] = {}
        self.dead = {row["id"] for row in _events(ledger, "enemyDeaths")}
        self.update(ledger)

    def update(self, ledger: dict) -> tuple[float, int]:
        damage, kills = 0.0, 0
        confirmed = _events(ledger, "enemyDeaths")
        for row in _events(ledger, "enemyHealth"):
            enemy_id = row["id"]
            if enemy_id in self.dead or row.get("hp") is None:
                continue
            hp, armour = max(0, row["hp"]), max(0, row.get("armor") or 0)
            phase = row.get("phase")
            key = (enemy_id, phase)
            low_hp, low_armour = self.minimum.get(key, (hp, armour))
            damage += max(0, low_hp - hp) + max(0, low_armour - armour)
            self.minimum[key] = min(low_hp, hp), min(low_armour, armour)
            self.phase[enemy_id] = phase
            if "enemyDeaths" not in ledger and hp == 0 and phase is None and not row.get("charmed"):
                confirmed = [*confirmed, row]

        for row in confirmed:
            enemy_id = row["id"]
            if enemy_id in self.dead:
                continue
            key = (enemy_id, row.get("phase", self.phase.get(enemy_id)))
            damage += sum(self.minimum.get(key, (0, 0)))
            self.dead.add(enemy_id)
            kills += 1
        return damage, kills


def _counter_delta(old: dict, new: dict, name: str) -> float | None:
    if old.get(name) is not None and new.get(name) is not None:
        return max(0, new[name] - old[name])
    return None


def hero_damage(old: dict, new: dict) -> tuple[float, float]:
    """Actual HP lost and the part attributed to Neutral sources."""
    total = _counter_delta(old, new, "heroDamageTotal")
    neutral = _counter_delta(old, new, "neutralDamageTotal")
    if total is not None and neutral is not None:
        return total, neutral

    # Older captures lack exact loss per hit. Reconstruct against available HP
    # and interleave the heals, including a recorded Last Stand heal.
    if isinstance(new.get("heroDamage"), list):
        available = old.get("heroHealth")
        hits = list(_new_events(old, new, "heroDamage"))
        heals = list(_new_events(old, new, "heroHeals"))
        events = [(row.get("t") or 0, False, row) for row in hits]
        events += [(row.get("t") or 0, True, row) for row in heals]
        total = neutral = 0.0
        for _, heal, row in sorted(events, key=lambda event: event[:2]):
            amount = max(0, row.get("amount") or 0)
            if heal:
                if available is not None:
                    available += amount
                continue
            loss = row.get("hpLost")
            if loss is None:
                loss = min(amount, max(0, available)) if available is not None else amount
            total += loss
            if row.get("neutral") is True:
                neutral += loss
            if row.get("hpAfter") is not None:
                available = row["hpAfter"]
            elif available is not None:
                available -= loss
        return total, neutral

    # Pre-ledger captures can only measure net loss.
    old_hp, new_hp = old.get("heroHealth"), new.get("heroHealth")
    return (max(0, old_hp - new_hp) if old_hp is not None and new_hp is not None else 0), 0


def _answers_swing(hit: dict, swing: _Swing) -> bool:
    fire_id = hit.get("fire")
    if fire_id is not None:
        return fire_id in swing.fires
    # When the bridge cannot choose a fire, all temporally plausible swings
    # with that weapon have ambiguous attribution. Exempt them from the cost.
    names = {hit.get("weapon"), hit.get("projectile")} - {None, ""}
    hit_time = hit.get("t")
    return any(
        (not names or weapon in names) and (hit_time is None or 0 <= hit_time - fired <= lifetime)
        for weapon, fired, lifetime in swing.fires.values()
    )


def _survival_cost(before: _Snapshot, after: _Snapshot, config: RewardConfig) -> float:
    old, new = before.ledger, after.ledger
    lost, neutral = hero_damage(old, new)
    max_hp = old.get("heroMaxHealth") or new.get("heroMaxHealth") or before.visible.get("hero", {}).get("maxHp")
    cost = config.hero_damage_weight * lost / max_hp if max_hp else 0.0
    cost += config.neutral_hp_penalty * neutral

    revives = _counter_delta(old, new, "reviveTotal")
    last_revives = _counter_delta(old, new, "lastReviveTotal")
    if revives is None or last_revives is None:
        events = list(_new_events(old, new, "revives"))
        revives = len(events)
        last_revives = sum(event.get("pipsAfter") == 0 for event in events)
    cost += config.revive_penalty * revives + config.last_revive_penalty * last_revives

    seconds = max(0, after.frame - before.frame) * _FRAME_SECONDS
    on_lava = (new.get("hero") or {}).get("onLava") is True
    poisoned = (after.visible.get("hero") or {}).get("poisoned") is True
    return cost + seconds * (config.lava_exposure_penalty * on_lava + config.poison_exposure_penalty * poisoned)


def _dash_cost(before: _Snapshot, after: _Snapshot, config: RewardConfig) -> float:
    if config.dash_penalty <= 0:
        return 0.0
    dashes = sum(fire.get("weapon") in RUSH_FIRES and fire.get("parent") is None
                 for fire in _new_events(before.ledger, after.ledger, "heroFires"))
    return config.dash_penalty * dashes


def _combat_reward(before: _Snapshot, after: _Snapshot, outcome: str | None, config: RewardConfig,
                   enemies: EnemyProgress | None = None) -> float:
    """Hidden bridge data is read here for reward calculation only."""
    reward = -config.time_penalty - _survival_cost(before, after, config)
    if not _room_changed(before, after):
        if enemies is None:
            enemies = EnemyProgress(before.ledger)
        damage, kills = enemies.update(after.ledger)
        reward += damage / config.enemy_damage_scale + config.kill_bonus * kills
        reward -= _dash_cost(before, after, config)
    if outcome == "cleared":
        reward += config.room_clear_bonus
    if outcome == "dead":
        reward -= config.death_penalty
    return reward


class HadesCombatEnv(gym.Env):
    """Drive one combat room. The caller owns the bridge lifecycle.

    Reset waits for the operator or macro layer to enter combat. The reset seed
    covers Gymnasium's RNG only. The live game retains its own state and RNG.
    """

    metadata = {"render_modes": []}

    def __init__(
        self,
        bridge: Bridge,
        controller: InputController,
        *,
        window_size: tuple[float, float] = (1920, 1080),
        config: CombatConfig | None = None,
        input_watchdog: CombatInputWatchdog | None = None,
        check_observations: Callable[[BridgeMessage | None], None] | None = None,
        advance_boss_dialogue: Callable[[], None] | None = None,
    ) -> None:
        if len(window_size) != 2 or any(not math.isfinite(side) or side <= 0 for side in window_size):
            raise ValueError("Window dimensions must be positive and finite")
        self.bridge = bridge
        self.controller = controller
        self.window_size = window_size
        self.config = config or CombatConfig()
        self.input_watchdog = input_watchdog
        self._check_observations = check_observations
        self._advance_boss_dialogue = advance_boss_dialogue
        self.action_space = gym.spaces.MultiDiscrete([len(MOVEMENTS), len(BUTTONS), AIM_SECTORS])
        self.observation_space = gym.spaces.Box(-1.0, 1.0, (OBSERVATION_SIZE,), np.float32)
        self._snapshot: _Snapshot | None = None
        self._last_seen: _Snapshot | None = None
        self._timed_out_pending: _Snapshot | None = None
        self.metrics_message: BridgeMessage | None = None
        self._enemies = EnemyProgress({})
        self._reward_encounter = None
        self._steps = 0
        self._pending_swings: dict[int, _Swing] = {}
        self._speed_set = False
        self._bank_release: tuple[float, BridgeMessage | None] | None = None
        self._bank_rest: _Snapshot | None = None
        self._held_heading = 0  # the movement whose keys are still down after the last step
        self._last_dash = -math.inf
        self._timed_heading = 0  # of the last step, if it was a timed one
        self._held_walk_frame: int | None = None  # the frame a held walk began on, for its step
        # Per-episode visible history (previous actions, motion), task 009.
        self._encoder = HistoryEncoder()
        self._navigator = Navigator() if self.config.navigate else None
        self._shot_view = ShotView()
        self.approach_pulse = False
        self.short_bank_pulse = False
        self.bank_guard_limit = None  # the policy's own, possibly narrower, pulse check
        self._returned_cpu = 0.0
        self._returned = self._waited = None  # when the last step ended, and how long it waited for its frames
        self.navigation_paused = False  # set by the caller while a reflex steers
        self.guarded_spawn_wait = False
        self.wading = 0
        self.known_enemies = None  # set by the caller: the rows its policy decided on
        self.cast_aim: tuple[int, float] | None = None  # sector and checked bearing for the next step
        self.spawn_wait_ranged_clear = None

    def reset_navigation(self) -> None:
        """Forget the current detour after a stuck-stand recovery.

        The walk graph, trap exit, lava alignment and gap-dash recharge stay.
        """
        if self._navigator is not None:
            self._navigator.reset_route()

    @property
    def bank_pulse_guard(self) -> float | None:
        speed = self.config.game_speed
        if speed is None or speed > 1.0 or self._navigator is None:
            return None
        guard = bank_pulse_reach(speed)
        return guard if guard < COMBAT_GUARD_STEP else None

    def _mark_bank_release(self) -> None:
        self._bank_release = time.time(), self.bridge.latest_obs
        self._bank_rest = None

    def _apply_bank_pulse(self, action: Action) -> None:
        try:
            self.controller.apply(action)
            # Like macro walks, start the hold once the movement keys are down.
            wait(bank_pulse_seconds(self.config.game_speed), sleep=time.sleep)
        finally:
            self.controller.release_all()
            self._mark_bank_release()

    def _apply_island_walk(self, action: Action) -> None:
        try:
            self.controller.apply(action)
            wait(island_walk_seconds(self.config.game_speed), sleep=time.sleep)
        finally:
            self.controller.release_all()
            # A bank pulse may follow. The hero has been coming to rest since
            # this release, so its settling wait need not start again.
            self._mark_bank_release()

    def _held_walk_seconds(self, after: _Snapshot, move: int) -> float:
        """How long this island step may keep its key down, or 0 for the timed press."""
        room = (after.visible.get("room") or {}).get("name")
        if (not held_walk_room(after.visible) or self._navigator is None
                or self.config.game_speed != 1.0
                or self._held_heading not in (0, move)  # the old heading would carry him sideways
                # So can the last timed step's. Only the Circle's floor is wide enough.
                or self._timed_heading not in (0, move) and room != "B_MiniBoss02"
                or time.monotonic() - self._last_dash < HELD_WALK_AFTER_DASH
                or not 0 <= time.time() - after.message.t <= HELD_WALK_AGE):
            return 0.0
        shortest = island_walk_seconds(self.config.game_speed)
        clear = self._navigator.clear_ahead(after.visible, move, magma=self._magma_pools(after),
                                            least=held_walk_reach(shortest), most=held_walk_reach(HELD_WALK_LONGEST))
        return (clear - HELD_WALK_MARGIN) / WALK_FASTEST if clear else 0.0

    def _magma_pools(self, after: _Snapshot) -> list[tuple[float, float]]:
        """Where magma landed in this room and may still burn. The bridge shows a
        landing in one frame only, and the pool stays drawn for 8 s."""
        recent = getattr(self.bridge, "recent_magma_observations", None)
        still = getattr(self.bridge, "still_frames", None)
        pools = []
        for message in (*(recent() if recent is not None else ()), after.message):
            shown = _Snapshot(message.frame, message.data.get("obs") or {}, message)
            if message.frame is None or _room_changed(shown, after):
                continue
            since = after.frame - message.frame
            if still is not None:  # a pool burns on while an interruption nearly stops the game
                since -= still(message.frame, after.frame)
            since *= _FRAME_SECONDS
            pools += [(row["x"], row["y"]) for row in shown.visible.get("magmaLandings") or ()
                      if None not in (row.get("x"), row.get("y"))
                      and abs(since) + (row.get("age") or 0) < MAGMA_SECONDS]
        return pools

    def _apply_held_walk(self, seconds: float, after: _Snapshot, action: Action) -> None:
        """Walk until the frames of this step have come, at most `seconds`.

        The keys are always up before the policy decides: a slow decision, or
        a timer that wakes late with a key down (agent.input.timing), would
        carry him past the checked floor."""
        started = time.monotonic()
        try:
            self.controller.apply(action)
            first = self.bridge.latest_obs
            self._held_walk_frame = None if first is None else first.frame
            while (left := started + seconds - time.monotonic()) > 0 and self._held_walk_frame is not None:
                message = self.bridge.latest_obs
                if self._check_observations is not None:
                    self._check_observations(message)
                if (message is None or message.frame is None or message.frame < self._held_walk_frame
                        or message.frame >= self._held_walk_frame + self.config.frames_per_step):
                    break
                now = _Snapshot(message.frame, message.data.get("obs") or {}, message)
                if (_outcome(after, now) is not None or not _decision_frame(now) or _combat(now) is not True
                        or now.visible.get("magmaLandings")):
                    break  # the room, a menu or the floor changed under the walk
                wait(min(self.config.poll_interval, left), sleep=time.sleep)
        finally:
            self.controller.release_all()
            self._mark_bank_release()
        self._log_island_step(self._held_walk_frame, action, seconds, time.monotonic() - started)

    def _log_island_step(self, frame, action: Action, allowed: float, held: float) -> None:
        """For the live check: every timed step in these rooms, `allowed` 0 for the short press."""
        if self.input_watchdog is not None:
            self.input_watchdog.log("held_walk", movement=action.movement, frame=frame,
                                    allowed=round(allowed, 3), held=round(held, 3))

    def _await_bank_pose(self, before: _Snapshot) -> _Snapshot | None:
        released, previous = self._bank_release
        ready_at = released + SETTLE_LATENCY
        # At slow configured speeds the expected observation gap increases.
        max_gap = max(SETTLE_LATENCY, 2 * _FRAME_SECONDS / self.config.game_speed)
        rest = self._bank_rest
        if rest is not None:
            previous = rest.message
        previous_pose = None

        def pose(snapshot: _Snapshot):
            hero = snapshot.visible.get("hero") or {}
            return hero.get("x"), hero.get("y")

        if rest is not None:
            previous_pose = pose(rest)

        def missed(since, snapshot: _Snapshot):
            """What arrived between two messages, in order; None if the reader no longer has `since`.

            By identity, not by frame number: numbers can start again."""
            recent = getattr(self.bridge, "recent_observations", None)
            kept = list(recent()) if recent is not None else []
            start = next((index for index, message in enumerate(kept) if message is since), None)
            if start is None:
                return None
            end = next((index for index, message in enumerate(kept) if message is snapshot.message), len(kept))
            return [_Snapshot(message.frame, message.data.get("obs") or {}, message)
                    for message in kept[start + 1:end] if message.frame is not None]

        def settled(snapshot: _Snapshot) -> bool:
            nonlocal previous_pose, ready_at
            if _outcome(before, snapshot) is not None:
                return True
            if not _decision_frame(snapshot) or _combat(snapshot) is not True:
                return False
            if rest is not None and snapshot.message is rest.message:
                return True
            # This loop does not see every frame. The reader keeps the last few, so
            # the rule below judges each, as if none had been missed (handoff 251).
            between = None if previous is None else missed(previous, snapshot)
            if rest is not None:
                # Planning can span several observations after a pulse has
                # settled. Reuse its certificate if the latest live pose is
                # still exactly there, and he was all the while, then recheck
                # terrain at input time.
                if (previous is rest.message and snapshot.frame > rest.frame and None not in previous_pose
                        and pose(snapshot) == previous_pose and 0 <= time.time() - snapshot.message.t <= max_gap
                        and all(pose(frame) == previous_pose for frame in between or ())):
                    return True
            if previous is not None and snapshot.frame == previous.frame:
                return False
            for frame in between or ():
                if _outcome(before, frame) is not None:
                    # Over and back again: nothing seen before it says that he rests.
                    previous_pose, ready_at = None, max(ready_at, frame.message.t + SETTLE_LATENCY)
                elif _decision_frame(frame) and _combat(frame) is True:
                    judge(frame)
            return judge(snapshot)

        def judge(snapshot: _Snapshot) -> bool:
            nonlocal ready_at, previous, previous_pose
            # The bridge timestamps receipt. As in walk_to, allow delivery
            # time after key-up, and restart that wait after a reader pause.
            received = snapshot.message.t
            consecutive = previous is not None and snapshot.frame == previous.frame + 1
            if previous is not None and (received - previous.t > max_gap or snapshot.frame < previous.frame):
                ready_at = max(ready_at, received + SETTLE_LATENCY)
                previous_pose = None
            previous = snapshot.message
            here = pose(snapshot)
            if received < ready_at or None in here:
                previous_pose = None
                return False
            still = consecutive and previous_pose is not None and math.dist(here, previous_pose) < 1.0
            previous_pose = here
            return still

        result = self._await_snapshot(settled, time.monotonic() + self.config.step_timeout, held=False,
                                     encounter_end=True)
        if result is not None and _outcome(before, result) is None:
            self._bank_rest = result
        return result

    def _latest_snapshot(self) -> _Snapshot | None:
        message = self.bridge.latest_obs
        if self._check_observations is not None:
            self._check_observations(message)
        if message is None or message.frame is None:
            return None
        visible = self.bridge.policy_obs()
        # The reader can publish a new message between these reads. Retry so
        # the vector and reward always describe the same frame.
        if visible is None or self.bridge.latest_obs is not message:
            return None
        # A pan or a boss introduction sends no view for many frames, so the
        # last one is carried through all of them, within the room visit.
        shown, previous = visible.get("view"), self._last_seen
        snapshot = _Snapshot(message.frame, visible, message)
        if picture(shown) is None:
            shown = previous.shown if previous is not None and not _room_changed(previous, snapshot) else None
        snapshot = replace(snapshot, shown=shown)
        self._last_seen = snapshot
        return snapshot

    def _await_snapshot(
        self, predicate: Callable[[_Snapshot], bool], deadline: float, held: bool = True,
        encounter_end: bool = False,
    ) -> _Snapshot | None:
        revive_started = revive_until = None
        # One encounter-end budget per wait: leaving and re-entering the
        # pending state must not restart it (Antigravity, 101).
        end_started = end_until = None
        next_dialogue_click = 0.0
        end_budget = ENCOUNTER_END_GRACE_S if encounter_end else 0.0
        self._timed_out_pending = None
        while True:
            snapshot = self._latest_snapshot()
            now = time.monotonic()
            if snapshot is not None:
                visible = snapshot.visible
                room = (visible.get("room") or {}).get("name") if encounter_end else None
                # Asterius walks out and speaks before the game kills his
                # required unit. Hydra cleanup can also leave required units
                # briefly present. Extend the wait on the visible HUD fade.
                presentation = (room in ("B_Boss01", "B_Boss02", "B_Boss03", "C_MiniBoss01")
                                and visible.get("hud") is False and _combat(snapshot) is False
                                and not _dead(snapshot))
                if encounter_end and (presentation or _encounter_end_pending(snapshot)):
                    if end_started is None and end_budget > 0:
                        end_started, end_until = now, now + end_budget
                elif end_started is not None:
                    used = min(now, end_until) - end_started
                    deadline += used
                    end_budget = max(0.0, end_budget - used)
                    end_started = None
                if death_defiance_pending(snapshot.visible):
                    if revive_started is None:
                        age = max(0.0, time.time() - snapshot.message.t)
                        revive_started = now
                        revive_until = now + max(0.0, DEATH_DEFIANCE_GRACE_S - age)
                elif revive_started is not None:
                    deadline += min(now, revive_until) - revive_started
                    revive_started = None
                if predicate(snapshot):
                    return snapshot
                if presentation and held:
                    self.controller.release_all()
                    held = False
                if (presentation and room == "C_MiniBoss01" and "Dialog" in (visible.get("screens") or ())
                        and "PauseScreen" not in (visible.get("screens") or ())
                        and self._advance_boss_dialogue is not None and now >= next_dialogue_click
                        and end_started is not None and now < end_until):
                    self._advance_boss_dialogue()
                    next_dialogue_click = time.monotonic() + 0.8
            remaining = deadline - now
            if end_started is not None:
                remaining += min(now, end_until) - end_started
            if revive_started is not None:
                # Keep the remaining decision budget while the presentation is
                # in progress, including time for the bank pose to settle afterwards.
                remaining += min(now, revive_until) - revive_started
            if remaining <= 0:
                if encounter_end and snapshot is not None and _encounter_end_pending(snapshot):
                    # The grace ran out with combat still over and no required
                    # enemy alive: the caller scores it as a clear.
                    self._timed_out_pending = snapshot
                return None
            # With input held it spins: a sleep wakes late with a key held
            # (agent.input.timing). Reset waits with everything released, so
            # it sleeps (review: it could spin for the whole reset timeout).
            if held:
                wait(min(self.config.poll_interval, remaining), sleep=time.sleep)
            else:
                time.sleep(min(self.config.poll_interval, remaining))

    def metrics_enemy_progress(self) -> EnemyProgress:
        """Copy the paid progress at reset for the episode's metrics."""
        return deepcopy(self._enemies)

    def reset(self, *, seed: int | None = None, options: dict | None = None) -> tuple[np.ndarray, dict]:
        super().reset(seed=seed)
        self.cast_aim = None
        self.close()
        if self.input_watchdog is not None:
            self.input_watchdog.reset()
        self._steps = 0
        self._returned = self._waited = None
        self._pending_swings.clear()
        deadline = time.monotonic() + self.config.reset_timeout

        def active(snapshot: _Snapshot) -> bool:
            return _combat(snapshot) is True and _outcome(snapshot, snapshot) is None and not _paused(snapshot)

        snapshot = self._await_snapshot(active, deadline, held=False)
        speed = self.config.game_speed
        if snapshot is not None and speed is not None and not self._speed_set:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("No time left to set game speed")
            options = {}
            if self._check_observations is not None:
                options["check_stop"] = lambda: self._check_observations(self.bridge.latest_obs)
            self.bridge.command("speed", timeout=remaining, value=speed, **options)
            self._speed_set = True
            snapshot = self._await_snapshot(active, deadline, held=False)
        if snapshot is None:
            raise TimeoutError(f"No active combat within {self.config.reset_timeout:g} wall seconds")
        self._snapshot = snapshot
        self.metrics_message = snapshot.message
        encounter = snapshot.ledger.get("encounterId")
        if encounter is None or encounter != self._reward_encounter:
            self._enemies = EnemyProgress(snapshot.ledger)
            self._reward_encounter = encounter
        else:
            # Reset can resume the same fight after a gap. Progress already
            # paid in this encounter remains spent and the gap itself scores nothing.
            self._enemies.update(snapshot.ledger)
        self._encoder.reset()
        if self._navigator is not None:
            self._navigator.reset()
        view = _policy_view(snapshot, filter_offscreen_enemies=self.config.filter_offscreen_enemies,
                            shots=self._shot_rows(snapshot))
        return self._encoder.encode(self._visible(snapshot), snapshot.frame), {"raw_obs": view}

    def step(self, action: np.ndarray) -> tuple[np.ndarray, float, bool, bool, dict]:
        cast_aim, self.cast_aim = self.cast_aim, None
        before = self._snapshot
        if before is None:
            raise gym.error.ResetNeeded("Call reset() before stepping into combat")
        try:
            return self._step(before, action, cast_aim)
        except BaseException as error:
            try:
                self.close()
            except BaseException as cleanup_error:
                error.add_note(f"Input cleanup failed: {cleanup_error!r}")
            raise

    def _step(self, before: _Snapshot, action: np.ndarray,
              cast_aim: tuple[int, float] | None = None) -> tuple[np.ndarray, float, bool, bool, dict]:
        # The scripted policy has one extra button. Keep Gym and the learned
        # action heads on their original five-button space.
        checked = action
        if np.shape(action) == (3,) and action[1] == CALL:
            checked = np.array(action)
            checked[1] = IDLE
        if not self.action_space.contains(checked):
            raise ValueError(f"Invalid combat action: {action!r}")

        began = time.monotonic()  # the caller's thinking ends here (handoff 238)
        thought = None if self._returned is None else began - self._returned
        # Of it, what this thread computed: the rest it waited for others (handoff 323).
        computed = None if self._returned is None else thread_time() - self._returned_cpu
        waited, self._waited = self._waited, None  # a step that sends nothing leaves no old wait behind
        self._last_seen = before
        watchdog_recovery = self.input_watchdog is not None and self.input_watchdog.recovering

        def ready(snapshot):
            return _outcome(before, snapshot) is not None or (
                _decision_frame(snapshot) and _combat(snapshot) is True)

        bank_guard = self.bank_pulse_guard if self.short_bank_pulse and action[1] == IDLE else None
        if bank_guard is not None:
            if self.bank_guard_limit is not None:
                bank_guard = min(bank_guard, self.bank_guard_limit)
            if self._bank_release is None:
                if self.input_watchdog is None:
                    self.controller.release_all()
                else:
                    self.input_watchdog.release_pulse(before.frame)
                self._mark_bank_release()
            after = self._await_bank_pose(before)
        else:
            self._bank_release = self._bank_rest = None
            # The room may have ended while the caller was deciding.
            after = self._await_snapshot(ready, time.monotonic() + self.config.step_timeout, encounter_end=True)
        settled = time.monotonic()
        outcome = None if after is None else _outcome(before, after)
        applied_action = None
        input_error = None
        if after is not None and outcome is None:
            # History records the action sent after navigation, including a
            # forced dash. PPO retains the policy's original sample.
            visible = self._visible(after)
            applied = action if self._navigator is None else self._navigator.adjust(
                action, visible, frame=after.frame, paused=self.navigation_paused,
                approach_pulse=self.approach_pulse, bank_guard=bank_guard,
                guarded_spawn_wait=self.guarded_spawn_wait, spawn_wait_ranged_clear=self.spawn_wait_ranged_clear,
                known_enemies=self.known_enemies, wading=self.wading)
            if applied[1] == CALL and (visible_hud(visible).get("callPips") or 0) < 1:
                applied = np.array([applied[0], IDLE, applied[2]])
            cast_bearing = None
            if cast_aim is not None and applied[1] == action[1] == CAST and applied[2] == action[2] == cast_aim[0]:
                cast_bearing = cast_aim[1]
            decoded = (Action(movement=MOVEMENTS[int(applied[0])]) if bank_guard is not None
                       else decode_action(applied, self.window_size, visible, cast_bearing=cast_bearing))
            pulse = None
            self._held_walk_frame = None
            if applied[0]:
                if bank_guard is not None:
                    pulse = self._apply_bank_pulse
                elif (self.approach_pulse and self.navigation_paused and applied[1] == IDLE
                      and ((visible.get("room") or {}).get("name") or "").startswith("B_")):
                    pulse = self._apply_island_walk
                    if (seconds := self._held_walk_seconds(after, int(applied[0]))) > 0:
                        pulse = partial(self._apply_held_walk, seconds, after)
            if self.input_watchdog is not None:
                self.input_watchdog.send(decoded, after.message, pulse=pulse,
                                         reason=getattr(self, "escape_reason", None),
                                         spent=lambda: (thought, settled - began, time.monotonic() - settled, waited, computed))
                self.escape_reason = None
            elif pulse is not None:
                pulse(decoded)
            else:
                self.controller.apply(decoded)
            if pulse == self._apply_island_walk and held_walk_room(after.visible):
                self._log_island_step(after.frame, decoded, 0.0, island_walk_seconds(self.config.game_speed))
            self._held_heading = int(applied[0]) if pulse is None else 0
            self._timed_heading = int(applied[0]) if pulse is not None and bank_guard is None else 0
            if applied[1] == DASH:
                self._last_dash = time.monotonic()
            applied_action = [int(value) for value in applied]
            self._encoder.record_action(applied)

            sent = time.monotonic()
            if pulse is not None and bank_guard is not None:
                after = self._await_bank_pose(before)
            else:
                # Count from the end of apply so pre-action frames cannot
                # shorten the interval while the game runs faster than us.
                message = self.bridge.latest_obs
                start_frame = after.frame if message is None or message.frame is None else message.frame
                if self._held_walk_frame is not None:
                    start_frame = self._held_walk_frame  # these frames came while he walked
                target_frame = start_frame + self.config.frames_per_step
                after = self._await_snapshot(
                    lambda snapshot: _outcome(before, snapshot) is not None or (
                        snapshot.frame >= target_frame and ready(snapshot)
                    ),
                    time.monotonic() + self.config.step_timeout, held=bank_guard is None and pulse is None,
                    encounter_end=True,
                )
                if pulse is not None and after is not None:
                    # Delivery was watched up to here, so only a later gap is a pause.
                    self._bank_release = self._bank_release[0], after.message
            self._waited = time.monotonic() - sent
            outcome = None if after is None else _outcome(before, after)
            if after is not None and outcome is None and self.input_watchdog is not None:
                input_error = self.input_watchdog.check(after.message)
                if self.input_watchdog.freed_keys:
                    self._held_heading = 0  # nothing is held any more (handoff 383)
                if input_error is not None:
                    outcome = "input_lost"

        self._steps += 1
        if after is None and self._timed_out_pending is not None:
            # The encounter-end grace ran out with no live required enemy and
            # combat off, e.g. Hades' dialogue and run-clear screen waiting for
            # input: a clear the latch could not confirm in time (Grok, 101).
            after = self._timed_out_pending
            outcome = "room_changed" if _room_changed(before, after) else "cleared"
        elif after is None:
            after = self._last_seen or before
            outcome = "timeout"
        elif outcome is None and self._steps >= step_limit(self.config, before.visible.get("room")):
            outcome = "step_limit"
        reward = _combat_reward(before, after, outcome, self.config.reward, self._enemies)
        if outcome not in ("timeout", "room_changed"):
            reward -= self._whiff_cost(before, after)

        terminated = outcome in ("cleared", "dead")
        truncated = outcome in ("timeout", "step_limit", "room_changed", "input_lost")
        self._snapshot = after
        self.metrics_message = after.message
        if terminated or truncated:
            self.close()
        magma = getattr(self.bridge, "recent_magma_observations", None)
        view = _policy_view(after, before, filter_offscreen_enemies=self.config.filter_offscreen_enemies,
                            magma_observations=magma() if magma is not None else (),
                            shots=self._shot_rows(after))
        info = {"raw_obs": view, "outcome": outcome, "applied_action": applied_action}
        if self.input_watchdog is not None and (watchdog_recovery or self.input_watchdog.recovering):
            info["watchdog_recovery"] = True
        if input_error is not None:
            info["input_error"] = input_error
        if self._navigator is not None and applied_action is not None:
            info["rerouted"] = self._navigator.rerouted
        encoded = self._encoder.encode(self._visible(after), after.frame)
        self._returned, self._returned_cpu = time.monotonic(), thread_time()
        return encoded, float(reward), terminated, truncated, info

    def _shot_rows(self, snapshot: _Snapshot) -> list[dict]:
        """The gated enemy shots at `snapshot`, after every observation since
        the last call: a death can fall between two decisions."""
        recent = getattr(self.bridge, "recent_observations", None)
        last = self._shot_view.frame
        still = getattr(self.bridge, "still_frames", None)
        if still is not None and last is not None and still(last, snapshot.frame):
            # The mod's clock may have stood still in the interruption while the
            # shots crept on (handoff 431): forget those launched before it.
            self._shot_view, last = ShotView(), None
        if recent is not None and last is not None:
            for message in recent():
                if message.frame is not None and last < message.frame < snapshot.frame:
                    self._shot_view.observe(message.frame, message.data.get("obs") or {},
                                            message.data.get("info") or {})
        self._shot_view.observe(snapshot.frame, snapshot.visible, snapshot.ledger)
        return self._shot_view.rows()

    def _visible(self, snapshot: _Snapshot) -> dict:
        """The bridge obs the encoder and navigator act on: off-screen enemy
        rows removed when the experimental camera filter is on (handoff 107).
        Unlike _policy_view it adds no lightning rows or frame counts.
        Attack cues out of view are still in it: the encoder drops them."""
        if self.config.filter_offscreen_enemies:
            return enemy_view(snapshot.visible)
        return snapshot.visible

    def _whiff_cost(self, before: _Snapshot, after: _Snapshot) -> float:
        cfg = self.config.reward
        if cfg.whiff_penalty <= 0:
            return 0.0
        if (after.frame - before.frame) * _FRAME_SECONDS >= ATTACK_MEMORY_S:
            # A gap at least as long as the ledger can hide the answering hit.
            self._pending_swings.clear()
            return 0.0

        old, new = before.ledger, after.ledger
        window_frames = cfg.whiff_window_steps * self.config.frames_per_step
        window_seconds = window_frames * _FRAME_SECONDS
        fires = [fire for fire in _new_events(old, new, "heroFires")
                 if fire.get("id") is not None and fire.get("t") is not None]
        for fire in fires:
            weapon, fire_id = fire.get("weapon"), fire["id"]
            if fire.get("parent") is None and weapon in _SWORD_SWINGS:
                self._pending_swings[fire_id] = _Swing(
                    after.frame + window_frames, {fire_id: (weapon, fire["t"], window_seconds)},
                )

        for fire in fires:
            weapon, fire_id, parent = fire.get("weapon"), fire["id"], fire.get("parent")
            swing = self._pending_swings.get(parent)
            if swing is not None:
                seconds = _WAVE_SECONDS if weapon == _WAVE_WEAPON else ATTACK_MEMORY_S
                swing.fires[fire_id] = weapon, fire["t"], seconds
                swing.deadline = max(swing.deadline, after.frame + math.ceil(seconds / _FRAME_SECONDS))
            elif weapon == _WAVE_WEAPON and parent is None:
                # A wave supplied without its parent cannot be charged to any
                # swing that could have spawned it on the same game tick.
                for root, candidate in self._pending_swings.items():
                    if abs(candidate.fires[root][1] - fire["t"]) <= _FRAME_SECONDS:
                        candidate.answered = True

        for hit in _new_events(old, new, "heroHits"):
            for swing in self._pending_swings.values():
                if _answers_swing(hit, swing):
                    swing.answered = True

        expired = [fire_id for fire_id, swing in self._pending_swings.items() if after.frame >= swing.deadline]
        return cfg.whiff_penalty * sum(not self._pending_swings.pop(fire_id).answered for fire_id in expired)

    def close(self) -> None:
        self._snapshot = None
        self._held_heading = 0
        self.controller.release_all()
        self._bank_release = self._bank_rest = None
