"""Residual room arms, option collection and encounter-local reward."""

import json
import math

from agent.env.combat import RewardConfig, hero_damage
from agent.env.observations import visible_hud

from .residual import Features, WALK_LENGTH, is_walk, option_action
from .residual_ppo import Transition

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


class ResidualRun:
    def __init__(self, trainer, *, evaluate=False, first_arm=0):
        self.trainer = trainer
        self.evaluate = evaluate
        self.visit = None
        self.visit_index = first_arm % 2 - 1
        self.failed = False
        self.recorder = None
        self.failure = None

    def arm(self, visit):
        if visit != self.visit:
            self.visit = visit
            self.visit_index += 1
            self.reward = RoomReward()
        return ("teacher", "learner")[self.visit_index % 2]

    def begin(self, env, raw, arm):
        self.arm_name = arm
        self.reward.start(raw, _ledger(env))
        self.features = Features()
        self.rows = []
        self.remaining = 0
        self.current = None
        self.valid = True
        self.decision = None

    def choose(self, raw, teacher, proposal):
        self.decision = None
        if self.failed:
            self.decision = {"option": 0, "probability": 1.0, "value": None,
                             "mask_size": 1, "threat": None, "continued": False}
            return proposal, False
        state = self.features.encode(raw, teacher, proposal)
        if self.arm_name == "teacher":
            # Compute comparable telemetry without letting the network choose,
            # consume sampling randomness or affect the teacher's inputs.
            try:
                value = self.trainer.policy.value(state.features)
                if not math.isfinite(value):
                    raise FloatingPointError("Non-finite residual value")
            except (RuntimeError, FloatingPointError) as error:
                self._fallback(error)
                return self.choose(raw, teacher, proposal)
            self.decision = {"option": 0, "probability": 1.0, "value": value,
                             "mask_size": 1, "threat": state.threat, "continued": False}
            self.features.record_action(proposal)
            return proposal, False
        continued = bool(self.remaining and state.mask[self.current.option])
        if continued:
            self.remaining -= 1
        else:
            try:
                option, log_prob, value = self.trainer.policy.decide(state, self.trainer.sampling)
                if not (math.isfinite(log_prob) and math.isfinite(value)):
                    raise FloatingPointError("Non-finite residual decision")
            except (RuntimeError, FloatingPointError) as error:
                self._fallback(error)
                return self.choose(raw, teacher, proposal)
            self.current = Transition(state, option, log_prob, value)
            if not self.evaluate:
                self.rows.append(self.current)
            self.remaining = WALK_LENGTH - 1 if is_walk(option) else 0
        row = self.current
        self.decision = {"option": row.option, "probability": math.exp(row.log_prob), "value": row.value,
                         "mask_size": int(state.mask.sum()), "threat": state.threat, "continued": continued}
        action = option_action(row.option, proposal)
        self.features.record_action(action)
        return action, is_walk(row.option)

    def observe(self, env, info):
        info["decision"] = self.decision
        reward = self.reward.step(info["raw_obs"], _ledger(env), info.get("outcome"))
        if self.current is not None and not self.evaluate and not self.failed:
            if not self.current.steps:
                self.current.delivered = info.get("applied_action") is not None
            self.valid = self.valid and not info.get("watchdog_recovery")
            self.current.add_reward(reward, self.trainer.config.gamma)
        return reward

    def _fallback(self, error):
        self.failed = True
        self.failure = {"kind": "residual_failed", "error": f"{type(error).__name__}: {error}"}
        print(json.dumps(self.failure), flush=True)

    def episode_end(self, record, recorder):
        self.recorder = recorder
        if self.failure is not None:
            self._log(self.failure)
            self.failure = None
        if self.failed or self.evaluate:
            return
        outcome = record["outcome"]
        if self.arm_name == "learner" and self.valid and outcome in ("cleared", "dead", "step_limit"):
            self.trainer.add_room(self.rows)
        if outcome not in ("cleared", "dead"):
            # A rescue or retry can still be needed before the fight is over.
            return
        try:
            metrics = self.trainer.update_ready()
        except Exception as error:
            self._fallback(error)
            self._log(self.failure)
            self.failure = None
            self.trainer.rooms.clear()
            self.trainer.steps = 0
            return
        if metrics:
            self._log({"kind": "update", "episode": record["episode"], **metrics})

    def _log(self, entry):
        with (self.recorder.dir / "train.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")
