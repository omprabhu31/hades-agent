"""Visible combat features and options for corrections to the heuristic."""

from dataclasses import dataclass
import math

import numpy as np
import torch
from torch import nn

from agent.policy.heuristic import _DASH_RANGE_TRAITS, _HERO_SPEED, gap_step_clear

from agent.env.actions import AIM_SECTORS, ATTACK, CALL, DASH, IDLE, MOVEMENTS, aim_sector
from agent.env.camera_view import CueView, cue_in_view
from agent.env.lightning import picture
from agent.env.observations import (
    DEFAULT_FRAME_STEP, FRAME_SECONDS, HistoryEncoder, OBSERVATION_SIZE, beam_hazards, nearest_units,
    unit_position, visible_hud,
)
from agent.env.navigation import COMBAT_GUARD_STEP, COMBAT_WALK_STEP, CombatApproach, LavaView
from agent.env.shot_view import WEAPONS
from agent.macro import planner

OPTIONS = ("teacher", "dash_away", "dash_left", "dash_right", "walk_away", "hold_attack")
FLAGS = ("reflex_movement", "stuck_recovery", "wading", "approach_pulse",
         "short_bank_pulse", "guarded_spawn_wait")
SHOT_KINDS = tuple(sorted({weapon.kind for weapon in WEAPONS.values()}))
SHOT_FIELDS = 6 + len(SHOT_KINDS)
SHOT_COUNT = 4
FEATURE_SIZE = OBSERVATION_SIZE + len(MOVEMENTS) + CALL + 1 + AIM_SECTORS + len(FLAGS) + SHOT_FIELDS * SHOT_COUNT + 8 + 3
# Raise this whenever a feature means something else, also at the same width.
FEATURE_VERSION = 5
OFFLINE_FEATURE_VERSIONS = (4, FEATURE_VERSION)
WALK_LENGTH = 3
_THREAT_DISTANCE = 700
_CLEARANCE_LIMIT = 400.0


@dataclass
class State:
    features: np.ndarray
    mask: np.ndarray
    threat: bool
    headings: tuple[int, ...] = ()
    walk_headings: tuple[int, ...] = ()


def is_walk(option: int) -> bool:
    return option == 4


def option_action(option: int, proposed: np.ndarray, headings: tuple[int, ...]) -> np.ndarray:
    if option == 0:
        return proposed
    action = proposed.copy()
    if option < 4:
        action[:2] = headings[option - 1], DASH
    elif is_walk(option):
        action[:2] = headings[3], IDLE
    else:
        action[1] = IDLE
    return action


def _terrain(raw, anchors, approach, base, position, dash_ready, shown):
    """Probe the teacher's aligned map. Never turn an uncertain map into permission.

    The map also covers ground outside the picture, which a player can't see: what
    ends outside `shown` is never clear. Before the first picture nothing is."""
    distances = np.zeros(8, dtype=np.float32)
    walk = np.zeros(8, dtype=bool)
    dash = walk.copy()
    if shown is None or position is None or not hasattr(base, "config"):
        return distances, walk, dash
    _, grid, (aligned, mirror) = approach.terrain_view({**raw, **anchors})
    if not aligned:
        return distances, walk, dash
    lava = LavaView(raw, grid, mirror, magma=raw["seen_magma"])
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
        if not cue_in_view(shown, nominal):
            continue
        # Recheck on each continuation. Also check the full nominal hold when
        # deciding to start it, with one pulse's normal guard beyond it.
        for reach in reaches:
            end = lava.end(position, move, reach)
            if not cue_in_view(shown, end):
                continue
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
            dash[index] = (cue_in_view(shown, near) and cue_in_view(shown, far) and grid.dash_clear(start, end)
                           and (not has_lava or (lava.landing_clear(near, far) and not lava.intervals(position, far)))
                           and (not has_pits or gap_step_clear(grid, start, end)))
    return distances, walk, dash


class Features:
    def __init__(self, approach=None):
        self.history = HistoryEncoder()
        # Terrain alignment can update route state. Keep the teacher out of it.
        self.approach = CombatApproach() if approach is None else approach
        self.frame = 0
        self.cues = CueView()
        self.magma = {}
        self.last_hp = None
        self.hit_frame = None
        self.last_button = IDLE
        self.anchors = {key: {} for key in ("doors", "breakables", "traps", "enemies")}

    def encode(self, raw: dict, teacher, proposed: np.ndarray) -> State:
        hero = raw.get("hero") or {}
        position = unit_position(hero)
        current_view = raw.get("view")
        elapsed = max(0, raw.get("elapsed_frames", DEFAULT_FRAME_STEP))
        # Before the first picture nobody can tell what is drawn. The cue view is
        # then told that nothing is, so a pose already running starts at age 0
        # when it first shows.
        blind = picture(current_view) is None and not self.cues.pictured
        raw = {**self.cues.apply({**raw, "hero": {}} if blind else raw, elapsed * FRAME_SECONDS), "hero": hero}
        box = self.cues.box if self.cues.pictured else None
        screen = box
        shown = picture(current_view)
        if shown is not None:
            x, y, wide, high = shown
            screen = x - wide, x + wide, y - high, y + high
            for key, remembered in self.anchors.items():
                for row in raw.get(key) or ():
                    point = unit_position(row)
                    if (not row.get("lastSeen") and cue_in_view(screen, point)
                            and (key != "enemies" or planner.is_lava_tile(row))):
                        remembered[row.get("id", point)] = row.copy()
        self.frame += max(1, elapsed)
        now = self.frame * FRAME_SECONDS
        self.magma = {point: expires for point, expires in self.magma.items() if expires > now}
        for row in raw.get("magmaLandings") or ():
            point, age = unit_position(row), row.get("age", 0)
            if shown is not None and cue_in_view(screen, point) and 0 <= age < 8:
                # The age of a landing he did not see is not his to know: such
                # a pool may last its full time from now.
                fresh = age <= elapsed * FRAME_SECONDS + 0.02
                self.magma[point] = now + 8 - age if fresh else self.magma.get(point, now + 8)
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
        shots = nearest_units(hero, raw.get("shots") or ()) if self.cues.pictured else []
        candidates = [unit_position(row) for key in ("enemies", "traps")
                      for row in visible[key] if row.get("windup")]
        if shots:
            candidates.append(unit_position(shots[0][3]))
        beam_away = None
        if position is not None:
            for beam in beam_hazards(raw):
                point = _beam_point(beam, position, screen) if beam.active else None
                if point is not None:
                    candidates.append(point)
                    if beam_away is None and math.dist(position, point) < 1e-6:
                        beam_away = beam.angle + math.pi / 2
        near = min(candidates, key=lambda point: math.dist(point, position), default=None) if position else None
        if near is not None and math.dist(near, position) > _THREAT_DISTANCE:
            near = None
        threat = threat or near is not None
        extra = np.zeros(FEATURE_SIZE - OBSERVATION_SIZE, dtype=np.float32)
        movement, button, aim = map(int, proposed)
        extra[movement] = 1
        extra[len(MOVEMENTS) + button] = 1
        extra[len(MOVEMENTS) + CALL + 1 + aim] = 1
        start = len(MOVEMENTS) + CALL + 1 + AIM_SECTORS
        flags = tuple(bool(getattr(teacher, flag, False)) for flag in FLAGS)
        if getattr(teacher, "escape_applied", False):
            flags = flags[0], True, *flags[2:]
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
        can_choose = (near is not None and not any(flags) and button in (IDLE, ATTACK)
                      and self.last_button != DASH)
        dash_ready = (not any(row.get("name") in _DASH_RANGE_TRAITS for row in hero.get("traits") or ())
                      and bool(getattr(base, "_protective_dash_ready", False)))
        anchors = {key: list(rows.values()) for key, rows in self.anchors.items()}
        movement_open = can_choose and not getattr(base, "rooted_by_cast", False)
        terrain = {**raw, **anchors, "seen_magma": self.magma}
        distances, walk, dash = _terrain(terrain, anchors, self.approach, base, position,
                                         dash_ready and movement_open, screen)
        extra[-11:-3] = distances
        headings = (0, 0, 0, 0)
        walk_headings = ()
        if near is not None:
            dx, dy = position[0] - near[0], near[1] - position[1]
            away = math.atan2(dy, dx) if dx or dy else beam_away or 0.0
            extra[-3:] = math.cos(away), math.sin(away), math.hypot(dx, dy) / _THREAT_DISTANCE
            if can_choose:
                if movement_open and (dx or dy or beam_away is not None):
                    left, right = away + math.pi / 2, away - math.pi / 2
                    walk_headings = _headings(away, walk, distances)
                    headings = tuple(next(iter(_headings(angle, dash, distances)), 0)
                                     for angle in (away, left, right)) + (next(iter(walk_headings), 0),)
                mask[1:5] = [bool(move) for move in headings]
                mask[5] = button == ATTACK
        return State(np.concatenate((self.history.encode(visible, self.frame), extra)), mask, threat, headings, walk_headings)

    def record_action(self, action):
        self.history.record_action(action)
        self.last_button = int(action[1])


def prior_logits(mask: torch.Tensor, threat: torch.Tensor, keep: float = 0.95) -> torch.Tensor:
    keep = torch.full_like(threat, keep, dtype=torch.float32)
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
        self.pooled = None

    @property
    def device(self):
        return self.actor[-1].weight.device

    def forward(self, features, prior):
        raw = self.actor(features)[..., 1:]
        scale = torch.where(raw >= 0, 6.0, 1.5)
        # Anchor the teacher logit so the alternatives cannot all vanish through it.
        corrections = scale * torch.tanh(raw / scale)
        logits = torch.cat((torch.zeros_like(prior[..., :1]), corrections), dim=-1) + prior
        return logits.log_softmax(dim=-1), self.critic(features).squeeze(-1)

    @torch.no_grad()
    def value(self, features):
        inputs = torch.as_tensor(features, device=self.device)
        return float(self.critic(inputs).squeeze(-1))

    @torch.no_grad()
    def decide(self, state, generator, *, keep=0.95, collect=False, greedy=False, distribution=False):
        if self.pooled is not None:
            probabilities = self.pooled.probabilities(state.features, state.mask, collect=collect)
            option = (int(torch.multinomial(torch.from_numpy(probabilities), 1, generator=generator))
                      if collect and state.mask.sum() > 1 else int(probabilities.argmax()))
            decision = (option, math.log(probabilities[option]), self.value(state.features))
            return (*decision, probabilities) if distribution else decision
        features = torch.as_tensor(state.features, device=self.device)
        prior = prior_logits(torch.as_tensor(state.mask, device=self.device),
                             torch.as_tensor(state.threat, device=self.device), keep)
        if collect:
            log_probs, value = prior.log_softmax(dim=-1), self.critic(features).squeeze(-1)
        else:
            log_probs, value = self(features, prior)
        if greedy:  # the behaviour policy takes its best option for certain
            option = int(log_probs.argmax())
            probabilities = np.eye(len(OPTIONS))[option]
            decision = (option, 0., float(value))
        else:
            probabilities = log_probs.exp().cpu().numpy()
            option = int(torch.multinomial(torch.from_numpy(probabilities), 1, generator=generator)) if state.mask.sum() > 1 else 0
            probabilities = probabilities.astype(np.float64)
            probabilities /= probabilities.sum()
            decision = (option, math.log(probabilities[option]), float(value))
        return (*decision, probabilities) if distribution else decision


def _headings(angle, allowed, clearance):
    """Test the three snapped headings nearest the bearing, within 45 degrees."""
    centre = aim_sector(angle)
    candidates = []
    for offset in (0, -1, 1):
        index = (centre + offset) % AIM_SECTORS
        error = abs(math.remainder(index * math.pi / 4 - angle, math.tau))
        if allowed[index] and error <= math.pi / 4 + 1e-9:
            candidates.append((-clearance[index], error, index + 1))
    return tuple(index for _, _, index in sorted(candidates))


def _beam_point(beam, hero, box):
    """Return the nearest point on the portion of an active beam in view."""
    if box is None:
        return None
    start, end = beam.origin, beam.end
    delta = end[0] - start[0], end[1] - start[1]
    entry, exit = 0.0, 1.0
    for origin, direction, low, high in zip(start, delta, box[::2], box[1::2], strict=True):
        if abs(direction) < 1e-9:
            if not low <= origin <= high:
                return None
        else:
            a, b = sorted(((low - origin) / direction, (high - origin) / direction))
            entry, exit = max(entry, a), min(exit, b)
    if entry > exit:
        return None
    fraction = sum((p - q) * d for p, q, d in zip(hero, start, delta, strict=True)) / beam.length ** 2
    return tuple(q + min(exit, max(entry, fraction)) * d for q, d in zip(start, delta, strict=True))
