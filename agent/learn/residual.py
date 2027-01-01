"""Visible combat features and options for corrections to the heuristic."""

from dataclasses import dataclass
import math

import numpy as np
import torch
from torch import nn

from agent.policy.heuristic import _DASH_RANGE_TRAITS, _HERO_SPEED, gap_step_clear

from agent.env.actions import AIM_SECTORS, ATTACK, CALL, CAST, DASH, IDLE, MOVEMENTS, SPECIAL
from agent.env.camera_view import cue_box, cue_in_view
from agent.env.observations import (
    DEFAULT_FRAME_STEP, FRAME_SECONDS, HistoryEncoder, OBSERVATION_SIZE, nearest_units,
    unit_position, visible_hud,
)
from agent.env.navigation import COMBAT_GUARD_STEP, COMBAT_WALK_STEP, CombatApproach, LavaView
from agent.env.shot_view import WEAPONS
from agent.macro import planner

OPTIONS = ("teacher", *(f"dash_{move}" for move in MOVEMENTS[1:]),
           *(f"walk_{move}" for move in MOVEMENTS[1:]), "attack", "special", "cast")
FLAGS = ("reflex_movement", "stuck_recovery", "wading", "approach_pulse",
         "short_bank_pulse", "guarded_spawn_wait")
SHOT_KINDS = tuple(sorted({weapon.kind for weapon in WEAPONS.values()}))
SHOT_FIELDS = 6 + len(SHOT_KINDS)
SHOT_COUNT = 4
FEATURE_SIZE = OBSERVATION_SIZE + len(MOVEMENTS) + CALL + 1 + AIM_SECTORS + len(FLAGS) + SHOT_FIELDS * SHOT_COUNT + 8
WALK_LENGTH = 3
_THREAT_DISTANCE = 700
_CLEARANCE_LIMIT = 400.0


@dataclass
class State:
    features: np.ndarray
    mask: np.ndarray
    threat: bool


def is_walk(option: int) -> bool:
    return 9 <= option <= 16


def option_action(option: int, proposed: np.ndarray) -> np.ndarray:
    if option == 0:
        return proposed
    action = proposed.copy()
    if option < 9:
        action[:2] = option, DASH
    elif is_walk(option):
        action[:2] = option - 8, IDLE
    else:
        action[1] = (ATTACK, SPECIAL, CAST)[option - 17]
    return action


def _terrain(raw, approach, base, position, dash_ready):
    """Probe the teacher's aligned map. Never turn an uncertain map into permission."""
    distances = np.zeros(8, dtype=np.float32)
    walk = np.zeros(8, dtype=bool)
    dash = walk.copy()
    if position is None or not hasattr(base, "config"):
        return distances, walk, dash
    _, grid, (aligned, mirror) = approach.terrain_view(raw)
    if not aligned:
        return distances, walk, dash
    lava = LavaView(raw, grid, mirror, magma=getattr(base, "_magma_pools", ()))
    start = planner.transform(position, mirror)
    dash_distance = base.config.dash_distance
    has_lava = bool(lava.centres or lava.magma or grid.geometry.get("lava_polygons"))
    has_pits = bool(grid.geometry.get("gap_polygons"))
    stride = max(COMBAT_WALK_STEP, _HERO_SPEED * getattr(base, "_decision_seconds", 0))
    guard = COMBAT_GUARD_STEP + stride - COMBAT_WALK_STEP
    hold = guard + (WALK_LENGTH - 1) * stride
    reaches = sorted({_CLEARANCE_LIMIT, hold, guard, stride}, reverse=True)
    for index, move in enumerate(range(1, 9)):
        nominal = lava.end(position, move, stride)
        # Recheck on each continuation. Also check the full nominal hold when
        # deciding to start it, with one pulse's normal guard beyond it.
        for reach in reaches:
            end = lava.end(position, move, reach)
            mapped_end = planner.transform(end, mirror)
            if (not grid.terrain_step_clear(start, mapped_end, include_lava=False)
                    or (has_lava and not lava.walk_clear(position, nominal, end))):
                continue
            distances[index] = min(reach / _CLEARANCE_LIMIT, 1.0)
            walk[index] = reach >= hold
            break
        if dash_ready:
            near, far = lava.landing_span(position, move, dash_distance)
            end = planner.transform(far, mirror)
            # Keep crossings that need a planned takeoff with the teacher.
            dash[index] = (grid.dash_clear(start, end)
                           and (not has_lava or (lava.landing_clear(near, far) and not lava.intervals(position, far)))
                           and (not has_pits or gap_step_clear(grid, start, end)))
    return distances, walk, dash


class Features:
    def __init__(self, approach=None):
        self.history = HistoryEncoder()
        # Terrain alignment can update route state. Keep the teacher out of it.
        self.approach = CombatApproach() if approach is None else approach
        self.frame = 0
        self.last_view = None
        self.last_hp = None
        self.hit_frame = None
        self.last_button = IDLE

    def encode(self, raw: dict, teacher, proposed: np.ndarray) -> State:
        hero = raw.get("hero") or {}
        position = unit_position(hero)
        current_view = raw.get("view")
        box = cue_box(hero, current_view, self.last_view)
        self.last_view = current_view or self.last_view
        self.frame += max(1, raw.get("elapsed_frames", DEFAULT_FRAME_STEP))
        hud = visible_hud(raw)
        hp = hud.get("hp")
        if hp is not None:
            if self.last_hp is not None and hp < self.last_hp:
                self.hit_frame = self.frame
            self.last_hp = hp
        threat = self.hit_frame is not None and (self.frame - self.hit_frame) * FRAME_SECONDS <= 1

        # The legacy vector deliberately retains unit rows outside the camera.
        # Filter whole rows here so even its facing and position history are visible.
        visible = dict(raw)
        for key in ("enemies", "traps", "breakables", "interactables", "beams"):
            visible[key] = [row for row in raw.get(key) or ()
                            if not row.get("lastSeen") and cue_in_view(box, unit_position(row))]
        for key in ("enemies", "traps"):
            threat |= any(distance <= _THREAT_DISTANCE and row.get("windup")
                          for distance, _, _, row in nearest_units(hero, visible[key]))

        shots = nearest_units(hero, raw.get("shots") or ())
        threat |= bool(shots and shots[0][0] <= _THREAT_DISTANCE)
        extra = np.zeros(FEATURE_SIZE - OBSERVATION_SIZE, dtype=np.float32)
        movement, button, aim = map(int, proposed)
        extra[movement] = 1
        extra[len(MOVEMENTS) + button] = 1
        extra[len(MOVEMENTS) + CALL + 1 + aim] = 1
        start = len(MOVEMENTS) + CALL + 1 + AIM_SECTORS
        flags = tuple(bool(getattr(teacher, flag, False)) for flag in FLAGS)
        extra[start:start + len(FLAGS)] = flags
        start += len(FLAGS)
        for index, (_, dx, dy, row) in enumerate(shots[:SHOT_COUNT]):
            angle = math.radians(row["direction"])
            offset = start + index * SHOT_FIELDS
            extra[offset:offset + 6] = (
                min(1, max(-1, dx / 1000)), min(1, max(-1, dy / 1000)),
                math.cos(angle), math.sin(angle), min(row["age"], 1), 1,
            )
            extra[offset + 6:offset + SHOT_FIELDS] = [row.get("kind") == kind for kind in SHOT_KINDS]

        base = getattr(teacher, "base", teacher)
        mask = np.zeros(len(OPTIONS), dtype=bool)
        mask[0] = True
        protected = any(flags[1:]) or button == CALL
        dash_ready = (self.last_button != DASH
                      and not any(row.get("name") in _DASH_RANGE_TRAITS for row in hero.get("traits") or ())
                      and (button == DASH or bool(getattr(base, "_protective_dash_ready", False))))
        distances, walk, dash = _terrain(raw, self.approach, base, position, dash_ready and not protected)
        extra[-8:] = distances
        if not protected:
            mask[1:9] = dash
            mask[9:17] = walk if not flags[0] else False
            mask[17:20] = True, True, (hud.get("castAmmo") or 0) > 0
            if button in (ATTACK, SPECIAL, CAST):
                mask[17 + (ATTACK, SPECIAL, CAST).index(button)] = False
        return State(np.concatenate((self.history.encode(visible, self.frame), extra)), mask, threat)

    def record_action(self, action):
        self.history.record_action(action)
        self.last_button = int(action[1])


def prior_logits(mask: torch.Tensor, threat: torch.Tensor) -> torch.Tensor:
    keep = torch.where(threat, 0.95, 0.995)
    alternatives = mask.sum(dim=-1) - 1
    other = ((1 - keep) / alternatives.clamp_min(1)).log()
    follow = torch.where(alternatives > 0, keep.log(), 0.0)
    logits = torch.cat((follow.unsqueeze(-1), other.unsqueeze(-1).expand_as(mask[..., 1:])), dim=-1)
    return logits.masked_fill(~mask, -torch.inf)


class ResidualPolicy(nn.Module):
    def __init__(self):
        super().__init__()
        self.actor = nn.Sequential(nn.Linear(FEATURE_SIZE, 128), nn.Tanh(), nn.Linear(128, 128),
                                   nn.Tanh(), nn.Linear(128, len(OPTIONS)))
        self.critic = nn.Sequential(nn.Linear(FEATURE_SIZE, 128), nn.Tanh(), nn.Linear(128, 128),
                                    nn.Tanh(), nn.Linear(128, 1))
        nn.init.zeros_(self.actor[-1].weight)
        nn.init.zeros_(self.actor[-1].bias)

    @property
    def device(self):
        return self.actor[-1].weight.device

    def forward(self, features, prior):
        logits = self.actor(features) + prior
        return logits.log_softmax(dim=-1), self.critic(features).squeeze(-1)

    @torch.no_grad()
    def value(self, features):
        inputs = torch.as_tensor(features, device=self.device)
        return float(self.critic(inputs).squeeze(-1))

    @torch.no_grad()
    def decide(self, state, generator):
        features = torch.as_tensor(state.features, device=self.device)
        prior = prior_logits(torch.as_tensor(state.mask, device=self.device),
                             torch.as_tensor(state.threat, device=self.device))
        log_probs, value = self(features, prior)
        probs = log_probs.exp().cpu()
        option = int(torch.multinomial(probs, 1, generator=generator))
        return option, float(log_probs[option]), float(value)
