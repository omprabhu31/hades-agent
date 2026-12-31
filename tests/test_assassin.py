"""The assassin's close reappearance, through the ordinary policy entry point."""

from agent.env.actions import ATTACK, DASH, IDLE
from agent.policy import HeuristicPolicy
from agent.policy.assassin import ENEMY, ROOM


def act(policy, enemy_x=None, *, room=ROOM, view=0, frames=2):
    enemies = [] if enemy_x is None else [
        {"id": 7, "name": ENEMY, "hpFrac": 1.0, "x": enemy_x, "y": 0, "los": True, "angle": 0}
    ]
    return tuple(policy.act({
        "room": {"name": room, "depth": 8, "combat": True},
        "hero": {"x": 0, "y": 0, "angle": 180, "weapon": "SwordWeapon"},
        "hud": {},
        "enemies": enemies,
        "view": {"x": view, "y": 0, "halfWidth": 1000, "halfHeight": 550},
        "elapsed_frames": frames,
    }))


def test_close_reappearance_releases_sword_then_dashes():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, 500)
    act(policy)
    assert act(policy, -100)[:2] == (1, IDLE)  # immediately walk away, with no swing
    move, button, _ = act(policy, -100)
    assert move and button == DASH
    assert act(policy, -100)[:2] == (0, IDLE)  # keep dash invulnerability
    assert act(policy, -100)[:2] == (0, IDLE)
    assert ATTACK in [act(policy, -100)[1] for _ in range(6)]  # back to swinging in the recovery


def test_jump_between_decisions_is_also_visible():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, 500)
    assert act(policy, -100)[:2] == (1, IDLE)
    assert act(policy, -100)[1] == DASH


def test_offscreen_row_supplies_no_position_or_trigger():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, 500)
    act(policy)
    assert act(policy, -100, view=1900)[1] != DASH
    assert policy._assassin_stab.began is None


def test_first_sighting_far_reappearance_and_other_room():
    policy = HeuristicPolicy(infer_stalls=False)
    assert act(policy, -100)[1] == ATTACK  # first sighting alone supplies no tell
    act(policy)
    assert act(policy, 450)[1] != DASH
    assert policy._assassin_stab.began is None
    control = HeuristicPolicy(infer_stalls=False)
    for x in (500, None, -100, -100):
        assert act(policy, x, room="A_Combat01") == act(control, x, room="A_Combat01")


def test_blocked_dash_keeps_the_guarded_walk(monkeypatch):
    policy = HeuristicPolicy(infer_stalls=False)
    monkeypatch.setattr(policy, "_safe_dash", lambda *args, **kwargs: 0)
    act(policy, 500)
    act(policy)
    assert act(policy, -100)[:2] == (1, IDLE)
    assert act(policy, -100)[:2] == (1, IDLE)
