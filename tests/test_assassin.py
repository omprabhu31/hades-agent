"""The assassin's close reappearance, through the ordinary policy entry point."""

from agent.env.actions import ATTACK, DASH, IDLE
from agent.env.navigation import combat_direction
from agent.policy import HeuristicPolicy
from agent.policy.assassin import ENEMY, ROOM


def act(policy, enemy_x=None, *, room=ROOM, view=0, frames=2, hero=(0, 0), fired=None):
    enemies = [] if enemy_x is None else [
        {"id": 7, "name": ENEMY, "hpFrac": 1.0, "x": enemy_x, "y": 0, "los": True, "angle": 0}
    ]
    if enemies and fired is not None:
        enemies[0]["firedAgo"] = fired
    return tuple(policy.act({
        "room": {"name": room, "depth": 8, "combat": True},
        "hero": {"x": hero[0], "y": hero[1], "angle": 180, "weapon": "SwordWeapon"},
        "hud": {},
        "enemies": enemies,
        "view": {"x": view, "y": 0, "halfWidth": 1000, "halfHeight": 550},
        "elapsed_frames": frames,
    }))


def test_close_reappearance_releases_sword_then_dashes():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, 500)
    act(policy)
    act(policy, -100)  # he is only fading in: no answer yet
    assert act(policy, -100)[:2] == (1, IDLE)  # walk away, with no swing
    move, button, _ = act(policy, -100)
    assert move and button == DASH
    assert act(policy, -100)[:2] == (0, IDLE)  # keep dash invulnerability
    assert act(policy, -100)[:2] == (0, IDLE)
    assert ATTACK in [act(policy, -100)[1] for _ in range(6)]  # back to swinging in the recovery


def test_jump_between_decisions_is_also_visible():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, 500)
    act(policy, -100)
    assert act(policy, -100)[:2] == (1, IDLE)
    assert act(policy, -100)[1] == DASH


def test_a_look_without_him_where_he_stands_is_no_return():
    for x in (-100, -500):
        policy, control = HeuristicPolicy(infer_stalls=False), HeuristicPolicy(infer_stalls=False)
        act(policy, x), act(control, x)
        act(policy), act(control, x)
        for _ in range(4):
            act(policy, x), act(control, x)
            assert policy._assassin_tells.began is None and policy._assassin_tells.volley is None


def test_his_lunge_is_not_a_second_return():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, 500)
    act(policy, -190)
    began = policy._assassin_tells.began
    for x in (-190, -190, -30, 120):  # the stab carries him past the hero
        act(policy, x)
    assert policy._assassin_tells.close_at == began and policy._assassin_tells.began == began
    assert ATTACK in [act(policy, 120)[1] for _ in range(4)]


def test_a_stall_forgets_where_he_was():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, 500)
    act(policy, -100, frames=6)
    assert policy._assassin_tells.began is None


def test_the_dart_walk_ends_with_the_volley():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, -500)
    act(policy)
    act(policy, 600)
    volley = policy._assassin_tells.volley
    assert volley.active(volley.began + 1.2, 900) and not volley.active(volley.began + 1.3, 900)
    volley.fired = volley.began + 0.4
    # Three darts 0.2 s apart, each 0.1 s after its shot, 3,000 units a second.
    for distance, last in ((180, 0.64), (600, 0.78), (1500, 0.88)):
        assert volley.active(volley.fired + last - 0.03, distance)
        assert not volley.active(volley.fired + last + 0.03, distance)


def test_he_swings_as_soon_as_the_last_dart_is_past_him():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, -500)
    act(policy)
    act(policy, 450)
    act(policy, 450, fired=0.03)
    orders = [act(policy, 450, fired=round(0.13 + 0.1 * n, 2), hero=(270, 0))[1] for n in range(8)]
    assert orders[:5] == [IDLE] * 5  # until 0.53 s after the first shot
    assert ATTACK in orders[6:]  # the last passes him at 0.56 s


def test_the_dash_does_not_land_in_a_drawn_zone(monkeypatch):
    policy = HeuristicPolicy(infer_stalls=False)
    clear = policy._heading_clear
    monkeypatch.setattr(policy, "_heading_clear", lambda obs, pos, move, reach, fuses, zones=(), ranged=(), *more: (
        ranged == () and clear(obs, pos, move, reach, fuses, zones, ranged, *more)))
    act(policy, 500)
    assert DASH not in [act(policy, -100)[1] for _ in range(4)]


def test_offscreen_row_supplies_no_position_or_trigger():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, 500)
    act(policy)
    assert act(policy, -100, view=1900)[1] != DASH
    assert policy._assassin_tells.began is None


def test_first_sighting_far_reappearance_and_other_room():
    policy = HeuristicPolicy(infer_stalls=False)
    assert act(policy, -100)[1] == ATTACK  # first sighting alone supplies no tell
    act(policy)
    assert act(policy, 450)[1] != DASH
    assert policy._assassin_tells.began is None
    control = HeuristicPolicy(infer_stalls=False)
    for x in (500, None, -100, -100):
        assert act(policy, x, room="A_Combat01") == act(control, x, room="A_Combat01")


def test_blocked_dash_keeps_the_guarded_walk(monkeypatch):
    policy = HeuristicPolicy(infer_stalls=False)
    monkeypatch.setattr(policy, "_safe_dash", lambda *args, **kwargs: 0)
    act(policy, 500)
    act(policy)
    act(policy, -100)
    assert act(policy, -100)[:2] == (1, IDLE)
    assert act(policy, -100)[:2] == (1, IDLE)


def test_distant_reappearance_walks_in_and_across_on_one_side():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, -500)
    act(policy)
    act(policy, 600)
    move, button, _ = act(policy, 600)
    dx, dy = combat_direction(move - 1)
    assert move and button == IDLE and dx > 0 and abs(dy) > 0.5

    # Crossing continues through the visible fire, on the same side.
    move, button, _ = act(policy, 600, fired=0.03)
    assert move and button == IDLE and dy * combat_direction(move - 1)[1] > 0

    # With the boss offscreen, there is no current answer to the volley.
    act(policy, 600, view=-1700, fired=0.13)
    assert policy._assassin_tells.volley is None


def test_dart_walk_uses_open_flank(monkeypatch):
    policy = HeuristicPolicy(infer_stalls=False)
    monkeypatch.setattr(policy, "_heading_clear",
                        lambda obs, pos, move, *_: move > 0 and combat_direction(move - 1)[1] > 0)
    act(policy, -500)
    act(policy)
    act(policy, 600)
    move, button, _ = act(policy, 600)
    assert move and button == IDLE and combat_direction(move - 1)[1] > 0


def test_dart_walk_yields_to_safe_sword_swing_after_crossing():
    policy = HeuristicPolicy(infer_stalls=False)
    act(policy, -500)
    act(policy)
    act(policy, 450)
    move, _, _ = act(policy, 450)
    _, dy = combat_direction(move - 1)
    sign = 1 if dy > 0 else -1
    act(policy, 450, fired=0.03, hero=(315, 20 * sign))
    assert act(policy, 450, fired=0.13, hero=(365, 120 * sign))[1] == ATTACK
