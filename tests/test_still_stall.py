"""Long-stand recovery. A short notch step is not taken: a 35 ms pulse
overshoots into the plate that blocks the full guard step."""

import pytest

from agent.env.actions import IDLE
from agent.env.navigation import CombatApproach, Navigator
from agent.policy.heuristic import (
    HeuristicPolicy, _ALECTO_SAW_WINDOW, _DOOMSTONE, _STUCK_RECOVERY_SECONDS,
)
from agent.policy.unstick import UnstickPolicy


def _scene():
    return {
        "room": {"name": "A_Test", "combat": True},
        "hero": {"x": 100.0, "y": 200.0, "angle": 0, "hp": 40, "castAmmo": 0},
        "enemies": [{"id": 1, "name": "ThiefMineLayer", "x": 500.0, "y": 200.0, "hpFrac": 1}],
    }


def _advance(policy, obs, frames):
    step = {
        **obs,
        "elapsed_frames": frames,
        "hero": dict(obs["hero"]),
        "enemies": [dict(enemy) for enemy in obs.get("enemies") or ()],
    }
    if "traps" in obs:
        step["traps"] = [dict(trap) for trap in obs["traps"]]
    return policy.act(step)


def _stand(policy, obs):
    """Two decisions, together longer than the 12 s window, anchor left alone."""
    _advance(policy, obs, 20)
    return _advance(policy, obs, 260)


class _North:
    """North is mapped floor at any length. Every other heading is a wall."""

    def terrain_step_clear(self, start, end):
        return abs(end[0] - start[0]) < 1e-6 and end[1] < start[1] - 1

    def attack_clear(self, start, goal):
        return True


def test_recover_movement_refuses_the_only_heading_into_a_plate(monkeypatch):
    obs = _scene()
    # The 105-unit step north runs through this armed plate.
    obs["traps"] = [{"name": "SpikeTrap", "x": 100.0, "y": 140.0}]
    policy = HeuristicPolicy()
    policy.act(obs)

    def terrain_view(self, raw):
        return ("A_Test", 1), _North(), (True, None)

    monkeypatch.setattr(CombatApproach, "terrain_view", terrain_view)
    policy._lava_view = None
    move, button = HeuristicPolicy._recover_movement(
        policy, obs, (100.0, 200.0), 3, IDLE, 0, None)
    assert (move, button) == (0, IDLE)


def test_each_end_of_a_corridor_does_not_send_the_opposite_heading(monkeypatch):
    sent = []
    for x, sign in ((0.0, 1.0), (80.0, -1.0)):
        class _OneWay:
            lava_ids = ()
            def terrain_step_clear(self, start, end, **_kwargs):
                return (end[0] - start[0]) * sign > 20

            def attack_clear(self, start, goal):
                return True

            def zones_clear(self, *args, **kwargs):
                return True

        obs = _scene()
        obs["hero"]["x"] = x
        obs["traps"] = [{"name": "SpikeTrap", "x": x + sign * 40, "y": 200.0}]
        policy = HeuristicPolicy()
        policy.act(obs)
        monkeypatch.setattr(
            CombatApproach, "terrain_view",
            lambda self, raw, grid=_OneWay(): (("A_Test", 1), grid, (True, None)))
        policy._lava_view = None
        move, _ = HeuristicPolicy._recover_movement(policy, obs, (x, 200.0), 1, IDLE, 0, None)
        applied = Navigator({}, {}).adjust([move, IDLE, 0], obs, frame=1, paused=True)
        sent.append(int(applied[0]))
    assert sent == [0, 0]


def test_long_still_stand_clears_failed_routes_and_keeps_the_trap_exit():
    obs = _scene()
    policy = HeuristicPolicy()
    policy.act(obs)
    policy._failed_moves.add(4)
    policy._stall_origin = (100.0, 200.0)
    policy._combat_approach._legs = ("old-route",)
    policy._crush_no_search[(1,)] = 7
    policy._exit["plate"] = (1, 2)
    policy._lava_unreachable[(1, "ThiefMineLayer")] = ((0, 0), (1, 1))
    policy._skirt = (1, (100.0, 200.0))
    policy._island_stuck_decisions = 40
    policy._clear_stuck_route()
    assert policy._lava_unreachable == {}
    assert policy._skirt is None
    assert policy._crush_no_search[(1,)] == 7
    assert policy._exit["plate"] == (1, 2)
    assert policy._island_stuck_decisions == 40
    _stand(policy, obs)
    assert policy.stuck_recovery
    assert not policy._failed_moves
    assert policy._stall_origin is None
    assert policy._combat_approach._legs == ()
    _advance(policy, obs, 20)
    assert not policy.stuck_recovery


def test_still_stand_does_not_fire_during_a_wait():
    obs = _scene()
    policy = HeuristicPolicy()
    obs["enemies"][0]["windup"] = {"name": "Beam", "ago": 0.1}
    policy.act(obs)
    policy._failed_moves.add(4)
    _stand(policy, obs)
    assert not policy.stuck_recovery and 4 in policy._failed_moves

    obs = _scene()
    obs["enemies"][0]["hpFrac"] = 0
    policy = HeuristicPolicy()
    policy.act(obs)
    policy._failed_moves.add(4)
    _stand(policy, obs)
    assert not policy.stuck_recovery and 4 in policy._failed_moves

    obs = _scene()
    obs["enemies"][0]["invulnerable"] = True
    policy = HeuristicPolicy()
    policy.act(obs)
    policy._failed_moves.add(4)
    _stand(policy, obs)
    assert not policy.stuck_recovery and 4 in policy._failed_moves

    obs = _scene()
    obs["enemies"][0]["name"] = "BloodMine"
    policy = HeuristicPolicy()
    policy.act(obs)
    policy._failed_moves.add(4)
    _stand(policy, obs)
    assert not policy.stuck_recovery and 4 in policy._failed_moves

    obs = _scene()
    obs["spawns"] = [{"x": 100, "y": 100}]
    policy = HeuristicPolicy()
    policy.act(obs)
    policy._failed_moves.add(4)
    _stand(policy, obs)
    assert not policy.stuck_recovery and 4 in policy._failed_moves

    obs = _scene()
    obs["traps"] = [{"name": "SpikeTrap", "x": 100.0, "y": 200.0}]
    policy = HeuristicPolicy()
    policy.act(obs)
    policy._failed_moves.add(4)
    _stand(policy, obs)
    assert not policy.stuck_recovery and 4 in policy._failed_moves

    obs = _scene()
    obs["hero"]["lava"] = True
    policy = HeuristicPolicy()
    policy.act(obs)
    policy._failed_moves.add(4)
    _stand(policy, obs)
    assert not policy.stuck_recovery and 4 in policy._failed_moves


def test_armour_loss_and_a_kill_restart_the_window():
    obs = _scene()
    obs["enemies"][0]["armorFrac"] = 1
    policy = HeuristicPolicy()
    policy.act(obs)
    policy._failed_moves.add(4)
    _advance(policy, obs, 200)
    obs["enemies"][0]["armorFrac"] = 0.5
    _advance(policy, obs, 80)
    assert not policy.stuck_recovery and 4 in policy._failed_moves

    obs = _scene()
    obs["enemies"].append({"id": 2, "name": "ThiefMineLayer", "x": 520.0, "y": 200.0, "hpFrac": 1})
    policy = HeuristicPolicy()
    policy.act(obs)
    policy._failed_moves.add(4)
    _advance(policy, obs, 200)
    obs["enemies"][0]["hpFrac"] = 0
    _advance(policy, obs, 80)
    assert not policy.stuck_recovery and 4 in policy._failed_moves
    _advance(policy, obs, 260)
    assert policy.stuck_recovery


def _armoured(obs, frac=1):
    """The bridge's row for an armoured foe: armorFrac and no hpFrac."""
    del obs["enemies"][0]["hpFrac"]
    obs["enemies"][0]["armorFrac"] = frac
    return obs


def test_a_room_of_armoured_foes_still_arms_the_window():
    obs = _armoured(_scene())
    policy = HeuristicPolicy()
    policy.act(obs)
    policy._failed_moves.add(4)
    _stand(policy, obs)
    assert policy.stuck_recovery and not policy._failed_moves


def test_breaking_the_armour_restarts_the_window():
    obs = _armoured(_scene(), 0.2)
    policy = HeuristicPolicy()
    policy.act(obs)
    policy._failed_moves.add(4)
    _advance(policy, obs, 200)
    del obs["enemies"][0]["armorFrac"]
    obs["enemies"][0]["hpFrac"] = 1
    _advance(policy, obs, 80)
    assert not policy.stuck_recovery and 4 in policy._failed_moves


@pytest.mark.parametrize("row", [{"armorFrac": 1}, {"hpFrac": 1, "invulnerable": True}])
def test_a_windup_blocks_recovery_whether_or_not_its_owner_can_be_hurt(row):
    obs = _scene()
    obs["enemies"].append({"id": 2, "name": "ThiefMineLayer", "x": 520.0, "y": 200.0,
                           "windup": {"name": "Beam", "ago": 0.1}, **row})
    policy = HeuristicPolicy()
    policy.act(obs)
    policy._failed_moves.add(4)
    _stand(policy, obs)
    assert not policy.stuck_recovery and 4 in policy._failed_moves


def test_a_brief_cue_every_few_seconds_only_pauses_the_window():
    obs = _scene()
    policy = HeuristicPolicy()
    policy.act(obs)
    fired = []
    for cycle in range(8):
        _advance(policy, obs, 80)  # 4 s without a cue
        if policy.stuck_recovery:
            fired.append(cycle)
        obs["enemies"][0]["windup"] = {"name": "Beam", "ago": 0.1}
        _advance(policy, obs, 20)
        assert not policy.stuck_recovery
        del obs["enemies"][0]["windup"]
    # The clean time adds up to 12 s; the cues do not count towards it.
    assert fired and fired[0] >= 2


def test_a_route_nobody_walks_does_not_hold_off_recovery():
    obs = _scene()
    policy = HeuristicPolicy()
    policy.act(obs)
    policy._failed_moves.add(4)
    for _ in range(14):
        policy._combat_approach._legs = ((9000.0, 9000.0),)
        policy._observe_stuck({**obs, "hero": dict(obs["hero"])}, (100.0, 200.0))
        if policy.stuck_recovery:
            break
        policy._game_now += 1.0
    assert policy.stuck_recovery and not policy._failed_moves


def test_petrify_clears_a_recovery_and_restarts_the_window():
    obs = _scene()
    policy = HeuristicPolicy()
    policy.act(obs)
    policy._failed_moves.add(4)
    _advance(policy, obs, 200)
    policy.stuck_recovery = True
    obs["hero"]["petrified"] = True
    obs["elapsed_frames"] = 40
    policy.act(obs)
    assert policy.stuck_recovery is False
    obs["hero"]["petrified"] = False
    _advance(policy, obs, 40)
    assert not policy.stuck_recovery and 4 in policy._failed_moves


def test_saw_window_expires_even_if_the_field_stays_set():
    """The saw walk clears the field only when it runs. The stuck check uses the window."""
    obs = _scene()
    policy = HeuristicPolicy()
    policy.act(obs)
    position = (obs["hero"]["x"], obs["hero"]["y"])

    def ready(start):
        policy._alecto_saw_start = start
        policy._stuck_anchor = position
        policy._stuck_since = policy._game_now - _STUCK_RECOVERY_SECONDS - 1
        policy._stuck_hp = obs["hero"]["hp"]
        policy._stuck_toughness = {1: (1, 0, 0)}
        policy._stuck_clear_until = 0
        policy._observe_stuck(obs, position)

    ready(policy._game_now - _ALECTO_SAW_WINDOW - 1)
    assert policy.stuck_recovery and policy._alecto_saw_start is not None
    ready(policy._game_now)
    assert not policy.stuck_recovery and policy._alecto_saw_start is not None


def test_doomstone_spokes_block_recovery_on_the_decision_they_appear():
    obs = _scene()
    policy = HeuristicPolicy()
    policy.act(obs)
    _advance(policy, obs, 200)
    obs["enemies"][0].update(name=_DOOMSTONE, angle=0, firedAgo=0.0, hpFrac=1)
    _advance(policy, obs, 80)
    assert policy._splitter_cues
    assert not policy.stuck_recovery


def test_unstick_drops_an_escape_when_the_route_is_forgotten():
    obs = _scene()
    policy = UnstickPolicy(HeuristicPolicy())
    policy.act(obs)
    policy._escape = 4
    policy._escape_move = 1
    policy.base._failed_moves.add(2)
    _stand(policy, obs)
    assert policy.stuck_recovery
    assert policy._escape == 0 and not policy._trail


def test_route_reset_keeps_the_trap_exit_and_the_gap_dash():
    navigator = Navigator({}, {})
    alignment = navigator._lava_alignment
    navigator._exit_state["plate"] = (1, 2)
    navigator._next_gap_dash = 40
    navigator._route = [(1.0, 2.0)]
    navigator.reset_route()
    assert navigator._route == []
    assert navigator._exit_state["plate"] == (1, 2)
    assert navigator._next_gap_dash == 40
    assert navigator._lava_alignment is alignment


@pytest.mark.parametrize(("boss", "pattern"), [
    ("Harpy3", "_tisiphone_lunge"),
    ("Harpy2", "_alecto_release"),
])
def test_released_boss_pattern_pauses_still_recovery(boss, pattern):
    obs = _scene()
    number = boss[-1]
    obs["room"]["name"] = f"A_Boss0{number}"
    enemy = obs["enemies"][0]
    enemy.update(name=boss, boss=True, angle=0)
    policy = HeuristicPolicy()
    _advance(policy, obs, 20)
    policy._stuck_since -= _STUCK_RECOVERY_SECONDS
    enemy["windup"] = {"name": f"Fury{number}LungeCharge", "ago": 0.7}
    _advance(policy, obs, 1)
    assert getattr(policy, pattern) is not None
    del enemy["windup"]

    _advance(policy, obs, 1)
    assert getattr(policy, pattern) is not None
    assert not policy.stuck_recovery

    _advance(policy, obs, 100)
    assert getattr(policy, pattern) is None
    assert policy.stuck_recovery
