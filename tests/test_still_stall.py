"""Stall recovery when a full step is walled in, and the long-stand reset."""

import math

from agent.env.navigation import COMBAT_WALK_STEP, CombatApproach, combat_direction
from agent.policy.heuristic import HeuristicPolicy, _STUCK_RECOVERY_SECONDS
from agent.policy.unstick import UnstickPolicy


def _scene():
    return {
        "room": {"name": "A_Test", "combat": True},
        "hero": {"x": 100.0, "y": 200.0, "angle": 0, "hp": 40, "castAmmo": 0},
        "enemies": [{"id": 1, "name": "ThiefMineLayer", "x": 500.0, "y": 200.0, "hpFrac": 1}],
    }


class _Notch:
    """Only a short step due north is on the floor. A full guard step is not."""

    def terrain_step_clear(self, start, end):
        dx, dy = end[0] - start[0], end[1] - start[1]
        if abs(dx) > 1e-6 or dy >= -1:
            return False
        return math.hypot(dx, dy) <= COMBAT_WALK_STEP + 1e-6

    def attack_clear(self, start, goal):
        return True


def _patch_notch(monkeypatch):
    def terrain_view(self, obs):
        return ("A_Test", 1), _Notch(), (True, None)

    monkeypatch.setattr(CombatApproach, "terrain_view", terrain_view)


def test_stall_recovery_takes_the_short_step_out_of_a_notch(monkeypatch):
    obs = _scene()
    policy = HeuristicPolicy()
    policy.act(obs)
    _patch_notch(monkeypatch)
    policy._stall_origin = (obs["hero"]["x"], obs["hero"]["y"])
    policy._previous_position = policy._stall_origin
    move = int(policy.act(obs)[0])
    dx, dy = combat_direction(move - 1)
    assert move and dy < 0 and abs(dx) < 1e-6


def test_short_step_still_stops_at_a_plate(monkeypatch):
    obs = _scene()
    # The hero is already inside this plate, and north goes further in.
    obs["traps"] = [{"name": "SpikeTrap", "x": 100.0, "y": 140.0}]
    policy = HeuristicPolicy()
    policy.act(obs)
    _patch_notch(monkeypatch)
    policy._stall_origin = (100.0, 200.0)
    policy._previous_position = policy._stall_origin
    assert int(policy.act(obs)[0]) == 0


def _advance(policy, obs, frames):
    obs = {**obs, "elapsed_frames": frames, "hero": dict(obs["hero"]), "enemies": [dict(obs["enemies"][0])]}
    return policy.act(obs)


def test_long_still_stand_clears_the_failed_route():
    obs = _scene()
    policy = HeuristicPolicy()
    policy.act(obs)
    policy._failed_moves.add(4)
    policy._stall_origin = (100.0, 200.0)
    policy._combat_approach._legs = ("old-route",)
    # 0.1 s from the first decision, then 12.5 s. The window is 12 s.
    action = _advance(policy, obs, 250)
    assert policy.stuck_recovery
    assert action is not None
    assert not policy._failed_moves
    assert policy._stall_origin is None
    assert policy._combat_approach._legs == ()
    _advance(policy, obs, 20)
    assert not policy.stuck_recovery


def test_still_stand_does_not_fire_during_a_wait():
    obs = _scene()
    policy = HeuristicPolicy()
    policy.act(obs)
    policy._failed_moves.add(4)
    obs["enemies"][0]["windup"] = {"name": "Beam", "ago": 0.1}
    _advance(policy, obs, 250)
    assert not policy.stuck_recovery and 4 in policy._failed_moves

    obs["enemies"][0].pop("windup")
    obs["enemies"][0]["hpFrac"] = 0
    policy._stuck_anchor = None
    _advance(policy, obs, 250)
    assert not policy.stuck_recovery and 4 in policy._failed_moves

    obs["enemies"][0]["hpFrac"] = 1
    obs["spawns"] = [{"x": 100, "y": 100}]
    policy._stuck_anchor = None
    _advance(policy, obs, 250)
    assert not policy.stuck_recovery and 4 in policy._failed_moves

    obs.pop("spawns")
    obs["hero"]["lava"] = True
    policy._stuck_anchor = None
    _advance(policy, obs, 250)
    assert not policy.stuck_recovery and 4 in policy._failed_moves


def test_still_stand_waits_out_a_boss_pattern_and_a_hit():
    obs = _scene()
    policy = HeuristicPolicy()
    policy.act(obs)
    policy._failed_moves.add(4)
    policy._beam_left = 1
    _advance(policy, obs, 250)
    assert not policy.stuck_recovery and 4 in policy._failed_moves

    policy._beam_left = 0
    policy._stuck_anchor = None
    _advance(policy, obs, 10)
    obs["hero"]["hp"] = 30
    _advance(policy, obs, 250)
    assert not policy.stuck_recovery and 4 in policy._failed_moves


def test_unstick_drops_an_escape_when_the_route_is_forgotten():
    obs = _scene()
    policy = UnstickPolicy(HeuristicPolicy())
    policy.act(obs)
    policy._escape = 4
    policy._escape_move = 1
    policy.base._failed_moves.add(2)
    _advance(policy, obs, 250)
    assert policy.stuck_recovery
    assert policy._escape == 0 and not policy._trail


def test_recovery_window_is_longer_than_the_longest_ordinary_stand():
    # live076 A_Combat21 stood 11.2 s and then the room moved on. The
    # step-limit stands were 154 s and 338 s.
    assert _STUCK_RECOVERY_SECONDS == 12.0
