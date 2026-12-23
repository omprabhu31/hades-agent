import pytest

from agent.macro.house_route import MAX_HUD_WAKES, HouseVisits, HudWait, gift_done, mirror_done, rack_done, ready_for_action


def test_ordinary_cycle_and_reentry_are_new_visits():
    v = HouseVisits()
    v.observe("DeathArea")
    assert v.pending("gift")
    v.record("gift", done=True)
    assert not v.pending("gift")
    v.observe("DeathAreaBedroom")
    v.observe("DeathArea")          # walked back to the Hall: a new visit
    assert v.pending("gift")


def test_same_map_frames_do_not_start_visits():
    v = HouseVisits()
    for _ in range(5):
        v.observe("RoomPreRun")
    assert v.visit == 1


def test_leaving_the_house_and_returning_is_a_new_visit():
    v = HouseVisits()
    v.observe("RoomPreRun")
    v.record("rack", done=True)
    v.observe(None)                 # a run
    v.observe("RoomPreRun")
    assert v.pending("rack")


def test_proven_no_action_retries_once_then_stops():
    v = HouseVisits()
    v.observe("DeathArea")
    v.record("gift", gift_done({"status": "target_unreachable"}))
    assert v.pending("gift")
    v.record("gift", gift_done({"status": "target_unreachable"}))
    assert not v.pending("gift")


def test_possible_actions_latch():
    assert gift_done({"status": "unconfirmed"}) and gift_done({"status": "gifted"})
    assert gift_done({"status": "no_nectar"})          # final, nothing to retry
    assert not rack_done({"status": "menu_unavailable"}) and rack_done({"status": "close_timeout"})
    assert mirror_done([{"name": "x"}]) and not mirror_done([])


def test_ready_for_action():
    assert ready_for_action({"hud": True, "screens": [], "screen": "InGameUI"})
    assert not ready_for_action({"hud": False, "screens": []})
    assert not ready_for_action({"hud": True, "screens": ["Dialog"]})
    assert not ready_for_action({"hud": True, "screens": [], "screen": "LoadScreen"})


HIDDEN = {"hud": False, "screens": [], "screen": "InGameUI"}


def _hide(wait, seconds, start=0.0, house_map="DeathAreaBedroom"):
    """Steps asked for while the HUD stays hidden, polled every 0.2 s."""
    steps = []
    for tick in range(round(seconds / 0.2)):
        wait.observe(HIDDEN, house_map)
        steps.append(wait.step(start + tick * 0.2))
    return [step for step in steps if step]


def test_a_hud_that_never_comes_back_stops_holding_the_agent():
    wait = HudWait()
    assert _hide(wait, 8.0) and not wait.given_up      # longer than any blocking presentation
    _hide(wait, 4.0, start=8.0)
    assert wait.given_up and ready_for_action(HIDDEN, wait.given_up)
    assert not ready_for_action({**HIDDEN, "screens": ["Dialog"]}, True)
    assert not ready_for_action({**HIDDEN, "screen": "LoadScreen"}, True)


def test_steps_alternate():
    assert _hide(HudWait(), 6.0) == ["down", "up", "down", "up"]


@pytest.mark.parametrize("obs, house_map", [
    ({**HIDDEN, "hud": True}, "DeathAreaBedroom"),
    ({**HIDDEN, "screens": ["Dialog"]}, "DeathAreaBedroom"),
    ({**HIDDEN, "screen": "LoadScreen"}, "DeathAreaBedroom"),
    (HIDDEN, "RoomPreRun"),
    (HIDDEN, None),
], ids=["hud-drawn", "dialogue", "loading", "next-map", "left-the-house"])
def test_the_count_starts_again(obs, house_map):
    wait = HudWait()
    _hide(wait, 20.0)
    assert wait.wakes >= MAX_HUD_WAKES
    wait.observe(obs, house_map)
    assert wait.wakes == 0 and not wait.given_up


def test_a_new_hide_gets_its_full_second():
    wait = HudWait()
    wait.observe(HIDDEN, "DeathArea")
    assert wait.step(0.0) is None
    wait.observe({**HIDDEN, "hud": True}, "DeathArea")
    wait.observe(HIDDEN, "DeathArea")
    assert wait.step(5.0) is None and wait.step(5.9) is None and wait.step(6.1) == "down"
