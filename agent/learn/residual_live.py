"""Residual room arms, option collection and encounter-local reward."""

import json
import math
import random
import re

import numpy as np

from agent.env.combat import RewardConfig, hero_damage
from agent.env.observations import visible_hud

from .residual import Features, WALK_LENGTH, is_walk, option_action
from .residual_ppo import Transition, save_checkpoint

REWARD = RewardConfig(hero_damage_weight=10, revive_penalty=3, death_penalty=10,
                      room_clear_bonus=2, time_penalty=0.002, kill_bonus=0)
DAMAGE_BUDGET = REWARD.death_penalty - 0.25
NORMAL_DAMAGE = 0.25
BOSS_DAMAGE = 2.0


def _ledger(env):
    message = env.metrics_message
    return (message.data.get("info") or {}) if message is not None else {}


class RoomReward:
    """Use health bars for denominators and the ledger for confirmed outcomes."""

    def __init__(self):
        self.low = {}
        self.units = {}
        self.dead = set()
        self.damage_paid = 0.0

    def _observe(self, raw, ledger, *, credit):
        phases = {row["id"]: row.get("phase") for row in ledger.get("enemyHealth") or ()}
        score = 0.0
        for row in raw.get("enemies") or ():
            enemy = row.get("id")
            hp = row.get("hpFrac")
            if enemy is None or enemy in self.dead or hp is None or row.get("shields"):
                continue
            previous = self.units.get(enemy)
            phase = phases.get(enemy, previous[0] if previous else None)
            boss = bool(row.get("boss"))
            if boss and previous is not None and phase is not None:
                old_phase, _ = previous
                if old_phase is not None and phase > old_phase:
                    old_key = enemy, old_phase
                    score += BOSS_DAMAGE * self.low.pop(old_key, 0.0)
            key = enemy, phase if boss else None
            hp = min(1.0, max(0.0, hp))
            low = self.low.get(key, hp)
            score += (BOSS_DAMAGE if boss else NORMAL_DAMAGE) * max(0, low - hp)
            self.low[key] = min(low, hp)
            self.units[enemy] = phase, boss
        for row in ledger.get("enemyDeaths") or ():
            enemy = row["id"]
            if enemy in self.dead:
                continue
            self.dead.add(enemy)
            phase, boss = self.units.pop(enemy, (None, False))
            score += (BOSS_DAMAGE if boss else NORMAL_DAMAGE) * self.low.pop((enemy, phase if boss else None), 0.0)
        if not credit:
            return 0.0
        # Repeated summons and long ordinary fights have no fixed unit count.
        # Once the encounter has paid its budget, only survival and clear pay.
        score = min(score, max(0.0, DAMAGE_BUDGET - self.damage_paid))
        self.damage_paid += score
        return score

    def start(self, raw, ledger):
        self.previous = ledger
        self._observe(raw, ledger, credit=False)

    def step(self, raw, ledger, outcome, config=REWARD):
        old, self.previous = self.previous, ledger
        lost, _ = hero_damage(old, ledger)
        maximum = old.get("heroMaxHealth") or ledger.get("heroMaxHealth") or visible_hud(raw).get("maxHp")
        revives = max(0, (ledger.get("reviveTotal") or 0) - (old.get("reviveTotal") or 0))
        damage = 0.0 if outcome == "room_changed" else self._observe(raw, ledger, credit=True)
        return (damage - config.time_penalty - config.revive_penalty * revives
                - (config.hero_damage_weight * lost / maximum if maximum else 0)
                + config.room_clear_bonus * (outcome == "cleared") - config.death_penalty * (outcome == "dead"))


_BOSS_ROOM = re.compile(r"^([A-Z])_(?:MiniBoss|Boss)\d+$")


class ResidualRun:
    def __init__(self, trainer, *, evaluate=False, seed=0):
        self.trainer = trainer
        self.evaluate = evaluate
        self.visit = None
        self.random = random.Random(seed)
        self.blocks = {}
        self.failed = False
        self.recorder = None
        self.clips = set()
        self.saved = []
        self.episode = None

    def arm(self, visit, room=None):
        if self.failed:
            return "fallback"
        if visit != self.visit:
            self.visit = visit
            boss = _BOSS_ROOM.fullmatch(room or "")
            group = boss.group(1) if boss else None
            block = self.blocks.setdefault(group, [])
            if not block:
                block.extend(["teacher"] + ["learner"] * (1 if self.evaluate else 3))
                self.random.shuffle(block)
            self.assigned = block.pop()
            try:
                self.reward = RoomReward()
            except Exception as error:
                self._fallback(error)
                return "fallback"
            self.anchors = None
        return self.assigned

    def begin(self, env, raw, arm, episode=None):
        if episode is None or episode != self.episode:
            self.segments = []
        self.episode = episode
        self.arm_name = arm
        self.rows = []
        self.segments.append(self.rows)
        self.remaining = 0
        self.current = None
        self.valid = True
        self.decision = None
        if self.failed:
            return
        try:
            self.reward.start(raw, _ledger(env))
            self.features = Features()
            if self.anchors is not None:
                self.features.anchors = self.anchors
            self.anchors = self.features.anchors
        except Exception as error:
            self._fallback(error)

    def choose(self, raw, teacher, proposal):
        try:
            return self._choose(raw, teacher, proposal)
        except Exception as error:
            self._fallback(error)
            return self._choose(raw, teacher, proposal)

    def _choose(self, raw, teacher, proposal):
        if self.failed:
            self.decision = {"option": 0, "probability": 1.0, "value": None,
                             "mask_size": 1, "threat": None, "continued": False}
            return proposal, False

        self.teacher, self.proposal = teacher, proposal
        state = self.features.encode(raw, teacher, proposal)
        if self.arm_name == "teacher":
            value = self.trainer.policy.value(state.features)
            if not math.isfinite(value):
                raise FloatingPointError("Non-finite residual value")
            self.decision = {"option": 0, "probability": 1.0, "value": value,
                             "mask_size": 1, "threat": state.threat, "continued": False}
            self.chosen = proposal
            return proposal, False

        continued = bool(self.remaining and self.walk_heading in state.walk_headings)
        if continued:
            self.remaining -= 1
        else:
            option, log_prob, value = self.trainer.policy.decide(state, self.trainer.sampling)
            if not (math.isfinite(log_prob) and math.isfinite(value)):
                raise FloatingPointError("Non-finite residual decision")
            self.current = Transition(state, option, log_prob, value)
            self.rows.append(self.current)
            self.remaining = WALK_LENGTH - 1 if is_walk(option) else 0
            self.walk_heading = state.headings[3]
        row = self.current
        self.decision = {"option": row.option, "probability": math.exp(row.log_prob), "value": row.value,
                         "mask_size": int(state.mask.sum()), "threat": state.threat, "continued": continued}
        headings = (*state.headings[:3], self.walk_heading) if continued else state.headings
        self.chosen = option_action(row.option, proposal, headings)
        return self.chosen, is_walk(row.option)

    def observe(self, env, info, default_reward):
        info["decision"] = self.decision
        if self.failed:
            return default_reward
        try:
            applied = info.get("applied_action")
            if applied is not None:
                self.features.record_action(applied)
            outcome = info.get("outcome")
            reward = self.reward.step(info["raw_obs"], _ledger(env), outcome)
            if not math.isfinite(reward):
                raise FloatingPointError("Non-finite residual reward")
            if self.current is not None:
                row = self.current
                matches = applied is not None and applied[1] == self.chosen[1]
                if 1 <= row.option <= 4:
                    matches = matches and applied[0] == self.chosen[0]
                row.delivered &= bool(matches)
                self.valid = self.valid and not info.get("watchdog_recovery")
                row.add_reward(reward, self.trainer.config.gamma)
                if outcome == "step_limit":
                    # Score the last observed frame without advancing the teacher
                    # a second time. Condition the critic on its last proposal.
                    last = self.features.encode(info["raw_obs"], self.teacher, self.proposal)
                    row.bootstrap = self.trainer.policy.value(last.features) - 3
                    if not math.isfinite(row.bootstrap):
                        raise FloatingPointError("Non-finite step-limit value")
            return reward
        except Exception as error:
            self._fallback(error)
            return default_reward

    def _fallback(self, error):
        if not self.failed:
            self.failed = True
            self.arm_name = "fallback"
            detail = error.strerror if isinstance(error, OSError) else str(error)
            entry = {"kind": "residual_failed", "error": f"{type(error).__name__}: {detail}"}
            if self.recorder is not None:
                try:
                    self._log(entry)
                    return
                except OSError:
                    pass
            print(json.dumps(entry), flush=True)

    def episode_end(self, record, recorder):
        self.recorder = recorder
        if self.failed:
            return
        try:
            outcome = record["outcome"]
            if record.get("clip"):
                self.clips.add(record["clip"])
            usable = self.valid and not record.get("interrupted") and outcome in ("cleared", "dead", "step_limit")
            if self.arm_name == "learner" and any(self.segments):
                self._save_rollout(record, usable)
                if usable and not self.evaluate:
                    self.trainer.add_room(self.rows)
            if self.evaluate or outcome not in ("cleared", "dead"):
                return  # rescue and retries run before optimisation
            metrics = self.trainer.update_ready()
            if metrics:
                path = recorder.dir / "checkpoints" / f"update_{metrics['update']:06d}.pt"
                save_checkpoint(path, self.trainer)
                self.saved.append((path, frozenset(self.clips)))
                self._log({"kind": "update", "episode": record["episode"], **metrics})
        except Exception as error:
            self._fallback(error)
            # A failed rollout should not immediately fail again on resume.
            self.trainer.rooms.clear()
            self.trainer.steps = 0

    def finish(self):
        if self.recorder is None or self.evaluate:
            return
        broken = set(self.recorder.broken_episode_clips())
        for path, dependencies in self.saved:
            if dependencies & broken:
                path.unlink(missing_ok=True)
        if broken:
            return  # retain the last numbered checkpoint with verified data
        try:
            path = self.recorder.dir / "checkpoints" / "final.pt"
            save_checkpoint(path, self.trainer)
        except Exception as error:
            self._fallback(error)

    def _save_rollout(self, record, usable):
        directory = self.recorder.dir / "rollouts"
        directory.mkdir(exist_ok=True)
        rows = [row for segment in self.segments for row in segment if row.steps]
        if not rows:
            return
        groups = [index for index, segment in enumerate(self.segments) for row in segment if row.steps]
        np.savez(directory / f"room_{record['episode']:04d}.npz",
                 features=np.stack([row.state.features for row in rows]),
                 mask=np.stack([row.state.mask for row in rows]), threat=[row.state.threat for row in rows],
                 option=[row.option for row in rows], log_prob=[row.log_prob for row in rows],
                 value=[row.value for row in rows], reward=[row.reward for row in rows],
                 steps=[row.steps for row in rows], sent=[row.delivered for row in rows],
                 bootstrap=[row.bootstrap for row in rows], segment=groups, usable=usable, arm=self.arm_name,
                 room=record.get("room") or "", outcome=record["outcome"])

    def _log(self, entry):
        with (self.recorder.dir / "train.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")
