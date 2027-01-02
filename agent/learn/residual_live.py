"""Residual room arms, option collection and encounter-local reward."""

import json
import math
import random
import re
from shutil import copyfileobj

import numpy as np

from agent.env.combat import RewardConfig, hero_damage
from agent.env.observations import visible_hud

from .residual import FEATURE_SIZE, OPTIONS, Features, State, WALK_LENGTH, is_walk, option_action
from .residual_ppo import Transition, save_checkpoint
from .residual_data import Decision, UNSENT_ACTION, atomic_file, save_rollout

REWARD = RewardConfig(hero_damage_weight=10, revive_penalty=3, death_penalty=10,
                      room_clear_bonus=2, time_penalty=0.002, kill_bonus=0)
DAMAGE_BUDGET = REWARD.death_penalty - 0.25
NORMAL_DAMAGE = 0.25
BOSS_DAMAGE = 2.0
STEP_LIMIT_PENALTY = 3.0
END_RECORD = "residual_end.json"  # written once the session is over, with the number of visits
# How an episode that has no end of its own closes its trace. Only a pause and
# STOP cannot depend on what was chosen. A lost input or a stalled step may, so
# it is charged like a step limit.
CUTOFFS = {"step_limit": "step_limit", "stopped": "stopped", "interrupted": "pause",
            "timeout": "fault", "input_lost": "fault"}


def cut_penalty(reason):
    return STEP_LIMIT_PENALTY if reason in ("step_limit", "fault") else 0.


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
    def __init__(self, trainer, *, evaluate=False, collect=False, keep=None, seed=0, checkpoint=""):
        if trainer.policy.pooled is not None and not (evaluate or collect):
            raise ValueError("Use --evaluate or --collect with a pooled residual checkpoint")
        self.trainer = trainer
        self.evaluate = evaluate
        self.collect = collect
        self.keep = trainer.config.keep if keep is None else keep
        self.checkpoint = checkpoint
        self.visit = None
        self.visit_index = 0
        self.random = random.Random(seed)
        self.seed = seed
        self.blocks = {}
        self.failed = False
        self.recorder = None
        self.visit_data = []
        self.segment = 0
        self.open_segment = False
        self.pending = None
        self.journal = []
        self.clips = set()
        self.episode = None

    def arm(self, visit, room=None):
        if visit != self.visit:
            self.visit = visit
            self.visit_index += 1
            self.visit_data = []
            self.retry_count = 0
            self.segment = 0
            self.rescued = self.rescue_finished = False
            self.rescue_outcome = ""
            self.rescue_hp = (np.nan, np.nan)
            self.rescue_loss = 0.
            self.cut_draws = []
            self.hp_start = self.hp_end = (np.nan, np.nan)
            self.final_features = np.full(FEATURE_SIZE, np.nan, dtype=np.float32)
            self.visit_usable = True
            self.visit_update = self.trainer.updates
            self.journal.clear()
            self.episode = self.pending = None
            group = "B" if room == "B_Wrapping01" else None
            if boss := _BOSS_ROOM.fullmatch(room or ""):
                group = boss.group(1)
            if self.evaluate:
                self.assigned = "learner" if self.random.random() < .5 else "teacher"
            else:
                block = self.blocks.setdefault(group, [])
                if not block:
                    block.extend(["teacher"] + ["learner"] * 3)
                    self.random.shuffle(block)
                self.assigned = block.pop()
            self.fault_reason = "prior_fault" if self.failed else ""
            self.last_draw = -1
            self.first_value = np.nan
            self.environment_control = self.failed
            self.reward = RoomReward()
            self.anchors = None
        return "fallback" if self.failed else self.assigned

    @staticmethod
    def _hp(raw, ledger):
        hud = visible_hud(raw)
        hp, maximum = ledger.get("heroHealth", hud.get("hp")), ledger.get("heroMaxHealth", hud.get("maxHp"))
        return (np.nan if hp is None else hp, np.nan if maximum is None else maximum)

    def begin(self, env, raw, arm, episode=None):
        self._note_cut_draw("pause")
        if self.segment and self.open_segment:
            self._close_trace("pause")  # no episode end came: a pause in mid-fight
        if episode is not None and self.episode is not None:
            self.retry_count += 1
        self.episode = episode
        self.segment += 1
        self.open_segment = True
        self.arm_name = arm
        self.rows = []
        self.remaining = 0
        self.current = self.pending = None
        self.valid = True
        self.decision = None
        self.last_raw = None
        try:
            ledger = _ledger(env)
            if self.segment == 1:
                self.hp_start = self._hp(raw, ledger)
            self.hp_end = self._hp(raw, ledger)
            self.reward.start(raw, ledger)
            if self.failed:
                return
            self.features = Features()
            if self.anchors is not None:
                self.features.anchors = self.anchors
            self.anchors = self.features.anchors
        except Exception as error:
            self._fallback(error)

    def _note_cut_draw(self, reason):
        """List a draw whose step was never observed."""
        row, self.pending = self.pending, None
        if row is not None and not row.environment and not row.continued and row.state.mask.sum() > 1:
            self.cut_draws.append((row.option, reason))

    def choose(self, raw, teacher, proposal):
        try:
            return self._choose(raw, teacher, proposal)
        except Exception as error:
            self._fallback(error)
            if self.pending is None:
                self._unseen_choice(proposal)
            else:  # the draw stands, and the teacher plays in its place
                self.pending.replaced = self.pending.option != 0
            return proposal, False

    def _unseen_choice(self, proposal):
        """A step of the teacher after a fault of the learner. Nothing is known
        of its state, but its reward belongs to the draws before it."""
        mask = np.arange(len(OPTIONS)) == 0
        state = State(np.zeros(FEATURE_SIZE, dtype=np.float32), mask, False)
        proposed = tuple(map(int, proposal))
        self.pending = Decision(state, 0, False, 0., 0., proposed, proposed,
                                self.episode or 0, self.segment,
                                probabilities=mask.astype(float), environment=True)

    def _choose(self, raw, teacher, proposal):
        self.pending = None
        self.last_raw = raw  # where the trace ends if this step's outcome is never seen
        if self.failed:
            self._unseen_choice(proposal)
            return proposal, False
        self.teacher, self.proposal = teacher, proposal
        state = self.features.encode(raw, teacher, proposal)
        if self.segment == 1 and not self.visit_data:
            # Before any draw, and for both arms: what the evaluation adjusts for.
            self.first_value = self.trainer.policy.value(state.features)
        continued = False
        if self.arm_name == "teacher" or self.environment_control:
            mask = np.zeros_like(state.mask)
            mask[0] = True
            state.mask = mask
            option, log_prob, value = 0, 0.0, self.trainer.policy.value(state.features)
            probabilities = mask.astype(float)
        else:
            continued = bool(self.remaining and self.walk_heading in state.walk_headings)
            if continued:
                self.remaining -= 1
                option, log_prob = self.current.option, self.current.log_prob
                probabilities = self.walk_probabilities
                value = self.trainer.policy.value(state.features)
            else:
                option, log_prob, value, probabilities = self.trainer.policy.decide(
                    state, self.trainer.sampling, keep=self.keep, collect=self.collect,
                    greedy=self.evaluate, distribution=True)
                self.current = Transition(state, option, log_prob, value)
                self.rows.append(self.current)
                self.remaining = WALK_LENGTH - 1 if is_walk(option) else 0
                self.walk_heading = state.headings[3]
                self.walk_probabilities = probabilities
                if state.mask.sum() > 1:
                    self.last_draw = option
        if not math.isfinite(log_prob):
            raise FloatingPointError("Non-finite residual decision")
        headings = (*state.headings[:3], self.walk_heading) if continued else state.headings
        proposed = tuple(map(int, proposal))
        self.pending = Decision(state, option, continued, log_prob, value, proposed,
                                proposed, self.episode or 0, self.segment, probabilities=probabilities,
                                environment=self.environment_control)
        if not math.isfinite(value):
            self.pending.value = 0.
            raise FloatingPointError("Non-finite residual value")
        chosen = option_action(option, proposal, headings)
        self.pending.selected = tuple(map(int, chosen))
        return chosen, is_walk(option)

    def observe(self, env, info, default_reward):
        row, self.pending = self.pending, None
        if row is None:
            return default_reward
        applied = info.get("applied_action")
        row.applied = tuple(map(int, applied)) if applied is not None else UNSENT_ACTION
        row.sent = applied is not None and applied[1] == row.selected[1]
        if 1 <= row.option <= 4:
            row.sent = row.sent and applied[0] == row.selected[0]
        # `applied_action` is what was asked of the keyboard, also when it failed.
        lost = info.get("outcome") == "input_lost" or info.get("watchdog_recovery")
        row.sent = bool(row.sent and not row.replaced and not lost)
        self.visit_data.append(row)
        row.reward = default_reward
        try:
            self.last_raw = info["raw_obs"]
            ledger = _ledger(env)
            self.hp_end = self._hp(self.last_raw, ledger)
            reward = self.reward.step(self.last_raw, ledger, info.get("outcome"))
            if not math.isfinite(reward):
                raise FloatingPointError("Non-finite residual reward")
            row.reward = reward
            if applied is not None and not self.failed:
                self.features.record_action(applied)
            self.valid = self.valid and not info.get("watchdog_recovery")
            if info.get("watchdog_recovery"):
                # What follows in this visit answers to the draws before it. The
                # teacher plays it, and nothing in it is drawn.
                self.environment_control = True
                self.remaining = 0
                self.fault_reason = self.fault_reason or "watchdog"
            if self.current is not None:
                self.current.delivered &= row.sent
                self.current.add_reward(reward, self.trainer.config.gamma)
            return reward
        except Exception as error:
            self._fallback(error)
            return default_reward

    def _fallback(self, error):
        if not self.failed:
            self.failed = True
            self.environment_control = True
            self.fault_reason = type(error).__name__
            self.arm_name = "fallback"
            self.visit_usable = False
            detail = error.strerror if isinstance(error, OSError) else str(error)
            self._report({"kind": "residual_failed", "error": f"{type(error).__name__}: {detail}"})

    def _report(self, entry):
        try:
            if self.recorder is not None:
                self._log(entry)
                return
        except Exception:
            pass
        print(json.dumps(entry), flush=True)

    def episode_end(self, record, recorder):
        self.recorder = recorder
        outcome = record["outcome"]
        self.open_segment = False
        reason, state = CUTOFFS.get(outcome, outcome), None
        if reason == "fault" and self.pending is not None:
            # The step that failed may have failed because of its choice: it is
            # kept as not sent, and the fault below is charged to it.
            self.visit_data.append(self.pending)
            state = self.pending.state.features
            self.pending = None
        self._note_cut_draw(reason)
        usable = self.valid and not self.failed and not record.get("interrupted") and outcome in (
            "cleared", "dead", "step_limit")
        self.visit_usable &= usable
        if record.get("clip"):
            self.clips.add(record["clip"])
        self._close_trace(CUTOFFS.get(outcome, ""), state if state is not None and state.any() else None)
        if self.visit_data or self.evaluate or self.last_draw >= 0:
            try:
                self._save_rollout(record)
                if self.visit_data:
                    self._write_decisions(record)
            except Exception as error:
                self._fallback(error)
                # A journal failure after the archive must also invalidate that archive.
                try:
                    self._save_rollout(record)
                except Exception:
                    pass
        if not self.evaluate and not self.collect and not self.failed:
            try:
                if self.arm_name == "learner" and usable:
                    self.trainer.add_room([row for row in self.rows if row.steps])
                if outcome in ("cleared", "dead"):
                    self._update(record)
            except Exception as error:
                self._drop_training(error, record)

    def _close_trace(self, reason, final=None):
        """`final`: the last state, if the choice there has encoded it already."""
        if not self.visit_data or self.visit_data[-1].segment != self.segment or self.last_raw is None:
            return
        if self.failed and not reason:
            return
        row = self.visit_data[-1]
        if reason:
            # Stands if the learner can no longer tell what the room is worth.
            row.cutoff, row.bootstrap = reason, -cut_penalty(reason)
            row.final_features = np.full(FEATURE_SIZE, np.nan, dtype=np.float32)
        try:
            if final is None:
                final = self.features.encode(self.last_raw, self.teacher, self.proposal).features
            self.final_features = final
            if reason:
                value = self.trainer.policy.value(final)
                if not math.isfinite(value):
                    raise FloatingPointError("Non-finite residual bootstrap")
                row.final_features, row.bootstrap = final, value - cut_penalty(reason)
                if self.current is not None:
                    self.current.bootstrap = row.bootstrap
        except Exception as error:
            self._fallback(error)

    def _update(self, record):
        metrics = self.trainer.update_ready()
        if metrics:
            path = self.recorder.dir / "checkpoints" / f"update_{metrics['update']:06d}.pt"
            save_checkpoint(path, self.trainer)
            self._log({"kind": "update", "episode": record["episode"], **metrics})

    def _drop_training(self, error, record):
        self._fallback(error)
        self.trainer.rooms.clear()
        self.trainer.choices = self.trainer.steps = 0
        if self.visit_data or self.evaluate or self.last_draw >= 0:
            try:
                self._save_rollout(record)
            except Exception:
                pass

    def rescue_end(self, record, recorder):
        """Add how the room went on after a step limit. `episode_end` has
        scored and archived the learner's part before this; the rescue's own
        gains and losses stay out of it."""
        self.recorder = recorder
        self.rescued |= bool(record.get("rescued"))
        self.rescue_finished = bool(record.get("rescue_finished"))
        outcome = record.get("rescue_outcome")
        self.rescue_outcome = "stopped" if outcome in (None, "step_limit") and not self.rescued else outcome
        hp, maximum = record.get("room_hp_end"), record.get("room_max_hp_end")
        self.rescue_hp = np.nan if hp is None else hp, np.nan if maximum is None else maximum
        before, bar = self.hp_end
        if bar > 0 and before > 0:
            # Net of healing, in bars. A death, or a rescue whose end nobody saw, costs all he had.
            after = 0. if self.rescue_outcome == "dead" else hp
            if after is None:
                after = 0. if self.rescued else before
            self.rescue_loss += max(0., before - after) / bar
        if self.visit_data:
            try:
                self._save_rollout(record)
            except Exception as error:
                self._fallback(error)
        if (not self.evaluate and not self.collect and not self.failed
                and self.rescue_outcome in ("cleared", "dead")):
            try:
                self._update(record)
            except Exception as error:
                self._drop_training(error, record)

    def finish(self):
        if self.recorder is None:
            return
        try:
            # What the archives are checked against: a visit missing here was never assigned.
            with atomic_file(self.recorder.dir / END_RECORD) as stream:
                stream.write(json.dumps({"visits": self.visit_index}).encode())
        except Exception as error:
            self._report({"kind": "end_record_failed", "error": type(error).__name__})
        try:
            broken_clips = getattr(self.recorder, "broken_episode_clips", lambda: ())
            for clip in sorted(self.clips.intersection(broken_clips())):
                self._report({"kind": "clip_unavailable", "clip": clip})
        except Exception as error:
            self._report({"kind": "clip_check_failed", "error": type(error).__name__})
        if not self.evaluate and not self.collect:
            try:
                save_checkpoint(self.recorder.dir / "checkpoints" / "final.pt", self.trainer)
            except Exception as error:
                self._fallback(error)

    def _save_rollout(self, record):
        path = self.recorder.dir / "rollouts" / f"room_{self.visit_index:04d}.npz"
        room = record.get("room") or ""
        depth = record.get("depth")
        save_rollout(path, self.visit_data, {
            "usable": self.visit_usable and not self.failed, "arm": "fallback" if self.failed else self.arm_name,
            "room": room, "depth": -1 if depth is None else depth, "region": room.partition("_")[0],
            "visit": self.visit_index, "last_episode": record.get("episode") or 0, "retry": self.retry_count, "outcome": record["outcome"],
            "rescued": self.rescued, "rescue_finished": self.rescue_finished,
            "rescue_outcome": self.rescue_outcome or "",
            "rescue_hp_end": self.rescue_hp[0], "rescue_max_hp_end": self.rescue_hp[1],
            "rescue_loss": self.rescue_loss,
            "cut_draws": np.array([option for option, _ in self.cut_draws], dtype=int),
            "cut_reasons": np.array([reason for _, reason in self.cut_draws], dtype=str),
            "hp_start": self.hp_start[0], "max_hp_start": self.hp_start[1],
            "hp_end": self.hp_end[0], "max_hp_end": self.hp_end[1],
            "gamma": self.trainer.config.gamma, "keep": np.nan if self.trainer.policy.pooled else self.keep,
            "checkpoint": self.checkpoint, "assigned_arm": self.assigned,
            "assignment_seed": self.seed, "arm_probability": .5 if self.evaluate else np.nan,
            "fault_reason": self.fault_reason, "last_draw": self.last_draw, "first_value": self.first_value,
            "complete_capture": True,
            "pooled": self.trainer.policy.pooled is not None,
            "update": self.visit_update,
            "mode": "collect" if self.collect else "evaluate" if self.evaluate else "train",
        }, self.final_features)

    def _write_decisions(self, record):
        path = self.recorder.dir / "decisions.jsonl"
        rows = self.visit_data[len(self.journal):]
        with atomic_file(path) as target:
            if path.exists():
                with path.open("rb") as source:
                    copyfileobj(source, target)
            for row in rows:
                entry = {"episode": row.episode or record["episode"], "arm": self.arm_name,
                         "option": row.option, "probability": math.exp(row.log_prob), "value": row.value,
                         "mask_size": int(row.state.mask.sum()), "threat": row.state.threat,
                         "continued": row.continued}
                target.write((json.dumps(entry) + "\n").encode())
        self.journal.extend(rows)

    def _log(self, entry):
        with (self.recorder.dir / "train.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")
