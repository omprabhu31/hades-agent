"""Gymnasium environment for a single combat encounter in a running game."""

from __future__ import annotations

import math
import re
import time

from agent.input.timing import wait
from collections import Counter
from collections.abc import Callable, Iterator
from copy import deepcopy
from dataclasses import dataclass
from typing import Protocol

import gymnasium as gym
import numpy as np

from agent.bridge.game import BridgeMessage
from agent.input import Action
from agent.input.watchdog import CombatInputWatchdog
from agent.macro.driver import MIN_PRESS_S, SETTLE_LATENCY, timed_pulse_reach

from .actions import AIM_SECTORS, BUTTONS, IDLE, MOVEMENTS, decode_action
from .lightning import visible_lightning
from .navigation import COMBAT_GUARD_STEP, Navigator
from .observations import ATTACK_MEMORY_S, OBSERVATION_SIZE, HistoryEncoder

# The live032 pulse log measured a 5.10 ms maximum release call. At a
# 35 ms press, both 5.00 and 5.10 ms round up to five 120 Hz updates
# before the phase allowance in timed_pulse_reach.
_BANK_PULSE_GAME_SECONDS = 0.035


def bank_pulse_seconds(speed: float) -> float:
    return max(MIN_PRESS_S, _BANK_PULSE_GAME_SECONDS / max(1.0, speed))


def bank_pulse_reach(speed: float) -> float:
    return timed_pulse_reach(bank_pulse_seconds(speed), speed)


_FRAME_SECONDS = 0.05  # game time, mod/AgentBridge.lua's observation interval
# LastStand slows the game clock, so game-time observations can be about 2.6 s apart at 1x (live070).
DEATH_DEFIANCE_GRACE_S = 3.5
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
    revive_penalty: float = 0.0        # per Death Defiance spent
    last_revive_penalty: float = 0.0   # additional cost for the last pip
    lava_exposure_penalty: float = 0.0     # per game second
    poison_exposure_penalty: float = 0.0   # per game second
    # Per dash the hero fires (RushWeapon in the hidden fire ledger). Live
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


def _policy_view(snapshot: _Snapshot, before: _Snapshot | None = None) -> dict:
    """The visible observation, plus after a step the bridge frames (0.05 s
    of game time each) since the previous decision. That is elapsed game
    time, which the history encoder already takes as input; the heuristic
    times Meg's beam ticks with it (handoff 041). It is a difference, not
    the absolute frame, so the same steps give the same info.

    Fury lightning rows move from the logging-only ledger into the view only
    once their ring is drawn and on screen (agent/env/lightning.py, handoff
    091). The encoded vector never sees them."""
    view = deepcopy(snapshot.visible)
    ledger = snapshot.ledger
    rows = ledger.get("groundWarnings") if isinstance(ledger, dict) else None
    # Only gated rows: anything else under this key is dropped.
    view.pop("groundWarnings", None)
    lightning = visible_lightning(rows, view.get("hero"))
    if lightning:
        view["groundWarnings"] = lightning
    if before is not None:
        view["elapsed_frames"] = max(0, snapshot.frame - before.frame)
    return view


def _decision_frame(snapshot: _Snapshot) -> bool:
    return _dead(snapshot) or (_combat(snapshot) is not None and not _paused(snapshot))


def _outcome(before: _Snapshot, after: _Snapshot) -> str | None:
    if _dead(after):
        return "dead"
    if _room_changed(before, after):
        return "room_changed"
    if _combat(after) is False:
        return "cleared"
    return None


def _enemy_health(reward_data: dict) -> dict | None:
    rows = reward_data.get("enemyHealth")
    if not isinstance(rows, list):
        return None
    return {
        row["id"]: max(0, row["hp"]) + max(0, row.get("armor") or 0)
        for row in rows
        if "id" in row and row.get("hp") is not None
    }


def _events(data: dict, name: str) -> list[dict]:
    rows = data.get(name)
    return rows if isinstance(rows, list) else []


def _new_events(old: dict, new: dict, name: str) -> Iterator[dict]:
    # The ledger is a rolling window. Subtract previous occurrences so even
    # identical events in one world tick are counted once per occurrence.
    known = Counter(tuple(sorted(row.items())) for row in _events(old, name))
    for row in _events(new, name):
        key = tuple(sorted(row.items()))
        if known[key]:
            known[key] -= 1
        else:
            yield row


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


def _survival_cost(before: _Snapshot, after: _Snapshot, config: RewardConfig, base_hp_cost: float) -> float:
    old, new = before.ledger, after.ledger
    cost = 0.0
    seconds = max(0, after.frame - before.frame) * _FRAME_SECONDS
    on_lava = (new.get("hero") or {}).get("onLava") is True
    poisoned = (after.visible.get("hero") or {}).get("poisoned") is True
    if config.neutral_hp_penalty or (on_lava and config.lava_exposure_penalty) or (
        poisoned and config.poison_exposure_penalty
    ):
        for hit in _new_events(old, new, "heroDamage"):
            hp_lost = max(0, hit.get("amount") or 0)
            neutral_cost = config.neutral_hp_penalty * hp_lost if hit.get("neutral") is True else 0.0
            cost += neutral_cost
            if hp_lost > 0 and (base_hp_cost > 0 or neutral_cost > 0):
                # Skip exposure in a decision interval where damage from the
                # same source was already charged. Other hits leave it intact.
                labels = (hit.get("attacker"), hit.get("effect"), hit.get("weapon"))
                on_lava &= not any(isinstance(label, str) and label.startswith("Lava") for label in labels)
                poisoned &= "StyxPoison" not in labels
    if config.revive_penalty or config.last_revive_penalty:
        for event in _new_events(old, new, "revives"):
            cost += config.revive_penalty
            if event.get("pipsAfter") == 0:
                cost += config.last_revive_penalty
    cost += seconds * (config.lava_exposure_penalty * on_lava + config.poison_exposure_penalty * poisoned)
    return cost


_DASH_WEAPON = "RushWeapon"


def _dash_cost(before: _Snapshot, after: _Snapshot, config: RewardConfig) -> float:
    if config.dash_penalty <= 0:
        return 0.0
    dashes = sum(fire.get("weapon") == _DASH_WEAPON and fire.get("parent") is None
                 for fire in _new_events(before.ledger, after.ledger, "heroFires"))
    return config.dash_penalty * dashes


def _combat_reward(before: _Snapshot, after: _Snapshot, outcome: str | None, config: RewardConfig) -> float:
    """Hidden bridge data is read here for reward calculation only."""
    old, new = before.ledger, after.ledger
    reward = -config.time_penalty

    old_enemies, new_enemies = _enemy_health(old), _enemy_health(new)
    if old_enemies is not None and new_enemies is not None:
        for enemy_id, health in old_enemies.items():
            if enemy_id in new_enemies:
                reward += max(0, health - new_enemies[enemy_id]) / config.enemy_damage_scale
            elif outcome != "dead":
                # A removed enemy in the same room is the available kill proxy.
                # On death the room may unload all units, so skip removals then.
                reward += health / config.enemy_damage_scale + config.kill_bonus

    old_hp, new_hp = old.get("heroHealth"), new.get("heroHealth")
    max_hp = before.visible.get("hero", {}).get("maxHp") or 0
    base_hp_cost = 0.0
    if old_hp is not None and new_hp is not None and max_hp > 0:
        base_hp_cost = config.hero_damage_weight * max(0, old_hp - new_hp) / max_hp
    reward -= base_hp_cost + _survival_cost(before, after, config, base_hp_cost)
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
    ) -> None:
        if len(window_size) != 2 or any(not math.isfinite(side) or side <= 0 for side in window_size):
            raise ValueError("Window dimensions must be positive and finite")
        self.bridge = bridge
        self.controller = controller
        self.window_size = window_size
        self.config = config or CombatConfig()
        self.input_watchdog = input_watchdog
        self._check_observations = check_observations
        self.action_space = gym.spaces.MultiDiscrete([len(MOVEMENTS), len(BUTTONS), AIM_SECTORS])
        self.observation_space = gym.spaces.Box(-1.0, 1.0, (OBSERVATION_SIZE,), np.float32)
        self._snapshot: _Snapshot | None = None
        self._steps = 0
        self._pending_swings: dict[int, _Swing] = {}
        self._speed_set = False
        self._bank_release: tuple[float, BridgeMessage | None] | None = None
        self._bank_rest: _Snapshot | None = None
        # Per-episode visible history (previous actions, motion), task 009.
        self._encoder = HistoryEncoder()
        self._navigator = Navigator() if self.config.navigate else None
        self.approach_pulse = False
        self.short_bank_pulse = False
        self.navigation_paused = False  # set by the caller while a reflex steers
        self.guarded_spawn_wait = False
        self.spawn_wait_ranged_clear = None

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

        def settled(snapshot: _Snapshot) -> bool:
            nonlocal ready_at, previous, previous_pose
            if not _decision_frame(snapshot):
                return False
            if _outcome(before, snapshot) is not None:
                return True
            if rest is not None and snapshot.message is rest.message:
                return True
            if previous is not None and snapshot.frame == previous.frame:
                return False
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

        result = self._await_snapshot(settled, time.monotonic() + self.config.step_timeout, held=False)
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
        return _Snapshot(message.frame, visible, message)

    def _await_snapshot(
        self, predicate: Callable[[_Snapshot], bool], deadline: float, held: bool = True,
    ) -> _Snapshot | None:
        revive_started = revive_until = None
        while True:
            snapshot = self._latest_snapshot()
            now = time.monotonic()
            if snapshot is not None:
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
            remaining = deadline - now
            if revive_started is not None:
                # Keep the remaining decision budget while the presentation is
                # in progress, including time for the bank pose to settle afterwards.
                remaining += min(now, revive_until) - revive_started
            if remaining <= 0:
                return None
            # With input held it spins: a sleep wakes late with a key held
            # (agent.input.timing). Reset waits with everything released, so
            # it sleeps (review: it could spin for the whole reset timeout).
            if held:
                wait(min(self.config.poll_interval, remaining), sleep=time.sleep)
            else:
                time.sleep(min(self.config.poll_interval, remaining))

    def reset(self, *, seed: int | None = None, options: dict | None = None) -> tuple[np.ndarray, dict]:
        super().reset(seed=seed)
        self.close()
        if self.input_watchdog is not None:
            self.input_watchdog.reset()
        self._steps = 0
        self._pending_swings.clear()
        deadline = time.monotonic() + self.config.reset_timeout

        def active(snapshot: _Snapshot) -> bool:
            return _combat(snapshot) is True and not _dead(snapshot) and not _paused(snapshot)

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
        self._encoder.reset()
        if self._navigator is not None:
            self._navigator.reset()
        return self._encoder.encode(snapshot.visible, snapshot.frame), {"raw_obs": _policy_view(snapshot)}

    def step(self, action: np.ndarray) -> tuple[np.ndarray, float, bool, bool, dict]:
        before = self._snapshot
        if before is None:
            raise gym.error.ResetNeeded("Call reset() before stepping into combat")
        try:
            return self._step(before, action)
        except BaseException as error:
            try:
                self.close()
            except BaseException as cleanup_error:
                error.add_note(f"Input cleanup failed: {cleanup_error!r}")
            raise

    def _step(self, before: _Snapshot, action: np.ndarray) -> tuple[np.ndarray, float, bool, bool, dict]:
        if not self.action_space.contains(action):
            raise ValueError(f"Invalid combat action: {action!r}")

        bank_guard = self.bank_pulse_guard if self.short_bank_pulse and action[1] == IDLE else None
        if bank_guard is not None:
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
            after = self._await_snapshot(_decision_frame, time.monotonic() + self.config.step_timeout)
        outcome = None if after is None else _outcome(before, after)
        applied_action = None
        input_error = None
        if after is not None and outcome is None:
            # The navigator may re-route the movement or add a gap dash. The
            # history records what was sent (review: a forced dash must show
            # in the dash recency), and so does PPO: it stores the sent action
            # (info["applied_action"]) with its log-probability (review 028).
            applied = action if self._navigator is None else self._navigator.adjust(
                action, after.visible, frame=after.frame, paused=self.navigation_paused,
                approach_pulse=self.approach_pulse, bank_guard=bank_guard,
                guarded_spawn_wait=self.guarded_spawn_wait, spawn_wait_ranged_clear=self.spawn_wait_ranged_clear)
            decoded = (Action(movement=MOVEMENTS[int(applied[0])]) if bank_guard is not None
                       else decode_action(applied, self.window_size))
            pulse = self._apply_bank_pulse if bank_guard is not None and applied[0] else None
            if self.input_watchdog is not None:
                self.input_watchdog.send(decoded, after.message, pulse=pulse)
            elif pulse is not None:
                pulse(decoded)
            else:
                self.controller.apply(decoded)
            applied_action = [int(value) for value in applied]
            self._encoder.record_action(applied)

            if pulse is not None:
                after = self._await_bank_pose(before)
            else:
                # Count from the end of apply so pre-action frames cannot
                # shorten the interval while the game runs faster than us.
                message = self.bridge.latest_obs
                start_frame = after.frame if message is None or message.frame is None else message.frame
                target_frame = start_frame + self.config.frames_per_step
                after = self._await_snapshot(
                    lambda snapshot: snapshot.frame >= target_frame and _decision_frame(snapshot),
                    time.monotonic() + self.config.step_timeout, held=bank_guard is None,
                )
            outcome = None if after is None else _outcome(before, after)
            if after is not None and outcome is None and self.input_watchdog is not None:
                input_error = self.input_watchdog.check(after.message)
                if input_error is not None:
                    outcome = "input_lost"

        self._steps += 1
        if after is None:
            outcome = "timeout"
            after = before
            reward = -self.config.reward.time_penalty
        elif outcome == "room_changed":
            reward = -self.config.reward.time_penalty
        else:
            if outcome is None and self._steps >= step_limit(self.config, before.visible.get("room")):
                outcome = "step_limit"
            reward = _combat_reward(before, after, outcome, self.config.reward)
            reward -= self._whiff_cost(before, after)

        terminated = outcome in ("cleared", "dead")
        truncated = outcome in ("timeout", "step_limit", "room_changed", "input_lost")
        self._snapshot = after
        if terminated or truncated:
            self.close()
        info = {"raw_obs": _policy_view(after, before), "outcome": outcome, "applied_action": applied_action}
        if input_error is not None:
            info["input_error"] = input_error
        if self._navigator is not None and applied_action is not None:
            info["rerouted"] = self._navigator.rerouted
        return self._encoder.encode(after.visible, after.frame), float(reward), terminated, truncated, info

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
        self.controller.release_all()
        self._bank_release = self._bank_rest = None
