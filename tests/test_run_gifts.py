from types import SimpleNamespace

import pytest

from agent.input.controller import InputOverride, InputStopped
from agent.macro import driver, run_gifts


NECTAR = {"resource": "GiftPoints", "amount": 1}


class GiftRoom:
    def __init__(self, monkeypatch, offer=NECTAR, nectar=21):
        self.now = 0.0
        self.actions, self.log, self.excluded = [], [], []
        self.item = {"id": 5, "kind": "loot", "name": "ZeusUpgrade", "x": 10, "y": 0,
                     "blocking": True, "giftTarget": True, "giftPrompt": offer}
        self.obs = {"screen": "InGameUI", "screens": [], "hero": {"x": 0, "y": 0, "hp": 44},
                    "room": {"name": "A_Combat03", "depth": 4, "combat": False},
                    "pickups": [self.item], "runNectar": nectar}
        self.frame = 100
        self.error = None
        self.macro = driver.Macro(self, SimpleNamespace(ensure_safe=self.safe, tap=self.tap), None)
        self.macro.run_gifts = self.gifts = run_gifts.RunGifts(lambda **row: self.log.append(row))
        self.macro._settle_after_walk = lambda: None
        self.macro.interact = self.interact
        self.macro.click_ui = self.click_ui
        clock = SimpleNamespace(monotonic=lambda: self.now, time=lambda: self.now)
        monkeypatch.setattr(driver, "time", clock)
        monkeypatch.setattr(run_gifts, "time", clock)
        monkeypatch.setattr(driver, "_wait", self.advance)

    @property
    def latest_obs(self):
        return SimpleNamespace(t=self.now, frame=self.frame, data={"obs": self.obs, "speed": 1.0})

    def policy_obs(self):
        return self.obs

    def safe(self):
        if self.error:
            raise self.error

    def tap(self, key):
        self.actions.append(key)

    def interact(self):
        self.actions.append("interact")
        self.obs = {**self.obs, "pickups": [], "boonMenu": {"subject": self.item["name"]}}

    def click_ui(self, x, y, ready):
        assert (x, y) == (1150, 850) and ready(self.obs)
        self.actions.append("click_answer")

    def advance(self, seconds):
        self.now += seconds
        self.frame += 1

    def press_pickup(self):
        return self.macro._press_pickup(self.item, self.macro._geometry_visit(self.obs))[1]

    def poll(self, seconds, **fields):
        self.advance(seconds)
        self.obs.update(fields)
        return self.gifts.poll(self.macro, self.obs, exclude_time=self.excluded.append)

    def finish_boon(self):
        assert self.press_pickup()
        self.gifts.picked_boon(self.item["name"])


@pytest.mark.parametrize("offer, nectar, gift", [
    (None, 30, False),
    ({"resource": "GiftPoints", "amount": 2}, 30, False),
    ({"resource": "SuperGiftPoints", "amount": 1}, 30, False),
    (NECTAR, 20, False),
    (NECTAR, 21, True),
    (NECTAR, None, True),
])
def test_missed_or_ineligible_gift_preserves_the_boon(monkeypatch, offer, nectar, gift):
    room = GiftRoom(monkeypatch, offer, nectar)
    if gift:
        assert not room.press_pickup()
        assert not room.press_pickup()  # a restarted pickup pass still yields to the gift
        assert room.actions == ["gift"]
        assert room.poll(3.5)
        assert not room.poll(0.5)  # the key may have been lost, or the answer never opened
        assert sum(room.excluded) == 4.0
        room.finish_boon()
    else:
        room.finish_boon()
    assert room.actions == (["gift", "interact"] if gift else ["interact"])
    row, = room.log
    assert row["pressed"] is gift and row["offer_seen"] is bool(offer)
    assert not row["answer_opened"] and row["after"] == "boon_taken"


def test_answer_and_banner_finish_before_the_ordinary_boon_press(monkeypatch):
    room = GiftRoom(monkeypatch)
    assert not room.press_pickup()
    assert room.poll(1.2, screens=["Dialog"])
    assert room.poll(0.75, screens=[])
    assert room.poll(1.25, runGiftBanner=True)
    assert room.poll(4.0)
    assert not room.poll(0.1, runGiftBanner=False)
    room.finish_boon()
    assert room.actions == ["gift", "click_answer", "interact"]
    assert room.log[0]["answer_opened"] and room.log[0]["status"] == "settled"


def test_no_drawn_boon_prompt_uses_normal_pickup(monkeypatch):
    room = GiftRoom(monkeypatch)
    room.item["giftTarget"] = False
    assert room.press_pickup()
    assert room.actions == ["interact"]


def test_interruption_during_tap_cannot_restart_it(monkeypatch):
    room = GiftRoom(monkeypatch)

    def interrupted_tap(key):
        room.tap(key)
        raise InputOverride("interrupt after key-down")

    room.macro.c.tap = interrupted_tap
    with pytest.raises(InputOverride):
        room.press_pickup()
    room.advance(20)
    room.gifts.pause(20)
    assert room.poll(1.2, screens=["Dialog"])
    assert room.poll(0.8, screens=[])
    assert not room.poll(2.5)
    room.finish_boon()
    assert room.actions == ["gift", "click_answer", "interact"]
    row, = room.log
    assert row["press_uncertain"] and row["interrupted"] and row["after"] == "boon_taken"
    assert row["seconds"] == pytest.approx(4.5)


def test_stop_during_answer_prevents_any_further_input(monkeypatch):
    room = GiftRoom(monkeypatch)
    assert not room.press_pickup()
    room.error = InputStopped("STOP")
    with pytest.raises(InputStopped):
        room.poll(1.2, screens=["Dialog"])
    room.gifts.close()
    assert room.actions == ["gift"]
    assert room.log[0]["status"] == "stopped"


def test_interruption_during_answer_keeps_the_same_deadline_and_gift_press(monkeypatch):
    room = GiftRoom(monkeypatch)
    assert not room.press_pickup()
    room.error = InputOverride("before answering the dialogue")
    with pytest.raises(InputOverride):
        room.poll(1.2, screens=["Dialog"])
    room.advance(50)
    room.gifts.pause(50)
    room.error = None
    assert room.poll(0)
    assert room.poll(0.8, screens=[])
    assert room.poll(1.3, runGiftBanner=True)
    assert not room.poll(4.1, runGiftBanner=False)
    room.finish_boon()
    assert room.actions == ["gift", "click_answer", "interact"]
    assert room.log[0]["seconds"] == pytest.approx(7.4)


@pytest.mark.parametrize("fields", [
    {"room": {"name": "A_Combat03", "depth": 4, "combat": True}},
    {"hero": {"x": 0, "y": 0, "hp": 43}},
    {"hero": {"x": 0, "y": 0, "hp": 44, "poisoned": True}},
])
def test_danger_during_gift_returns_control_to_normal_loop(monkeypatch, fields):
    room = GiftRoom(monkeypatch)
    assert not room.press_pickup()
    safe = room.obs.copy()
    assert not room.poll(1.2, **fields)
    assert room.actions == ["gift"]
    room.obs = safe
    room.finish_boon()
    assert room.actions == ["gift", "interact"]
    assert room.log[0]["status"] == "unsafe_or_left"


@pytest.mark.parametrize("fields", [
    {"boonMenu": {"subject": "PoseidonUpgrade"}},
    {"screens": ["Dialog"]},
    {"screen": "PauseScreen"},
    {"room": {"name": "A_Combat03", "depth": 4, "combat": True}},
    {"room": {"name": "A_Combat04", "depth": 5, "combat": False}},
])
def test_a_scene_that_changes_before_the_press_gets_no_press_at_all(monkeypatch, fields):
    room = GiftRoom(monkeypatch)
    before, snapshot = dict(room.obs), room.macro._snapshot

    def changed():
        room.obs = {**before, **fields}
        return snapshot()

    visit = room.macro._geometry_visit(before)
    room.macro._snapshot = changed
    assert room.gifts.at_prompt(room.macro, before, "boon", 5) is None
    room.macro._snapshot = snapshot
    room.obs = before
    real = room.gifts.at_prompt

    def late(*args):
        room.obs = {**before, **fields}  # between the pick-up's look and the gift's
        return real(*args)

    room.gifts.at_prompt = late
    assert not room.macro._press_pickup(room.item, visit)[1]
    assert room.actions == [] and not room.log


@pytest.mark.parametrize("fields", [{"screen": "Unknown"}, {"runGiftBanner": True}])
def test_an_odd_screen_or_a_banner_that_stays_does_not_hold_up_the_boon(monkeypatch, fields):
    room = GiftRoom(monkeypatch)
    room.obs.update(fields)
    assert room.press_pickup()
    assert room.actions == ["interact"]


def test_what_a_fight_took_does_not_spend_the_gift(monkeypatch):
    room = GiftRoom(monkeypatch)
    fight = {**room.obs, "hero": {"x": 0, "y": 0, "hp": 60}, "room": {**room.obs["room"], "combat": True}}
    room.gifts.poll(room.macro, {**fight, "room": room.obs["room"]}, exclude_time=lambda _: None)
    room.gifts.poll(room.macro, fight, exclude_time=lambda _: None)
    room.poll(0)  # 44 left after it
    room.advance(0.9)
    assert not room.press_pickup()
    assert room.actions == ["gift"]


@pytest.mark.parametrize("fresh", [True, False])
def test_an_old_frame_is_waited_out_before_the_ordinary_press(monkeypatch, fresh):
    room = GiftRoom(monkeypatch)
    age, waited = [0.2], []
    snapshot = room.macro._snapshot
    room.macro._snapshot = lambda: (*snapshot()[:3], room.now - age[0])

    def frame_after(frame):
        waited.append(frame)
        if fresh:
            age[0] = 0.0

    room.macro._frame_after = frame_after
    assert room.gifts.at_prompt(room.macro, room.obs, "boon", 5) is fresh
    assert waited == [100]


def test_no_answer_is_clicked_over_a_banner_or_a_boon_menu(monkeypatch):
    room = GiftRoom(monkeypatch)
    assert not room.press_pickup()
    assert room.poll(1.2, screens=["Dialog"], runGiftBanner=True)
    assert room.actions == ["gift"]
    assert not room.poll(0.1, runGiftBanner=False, boonMenu={"subject": "ZeusUpgrade"})
    assert room.actions == ["gift"]


@pytest.mark.parametrize("name", ["A_Shop01", "B_PreBoss01", "D_MiniBoss01", "D_Combat01"])
def test_shop_and_styx_keep_the_ordinary_pickup(monkeypatch, name):
    room = GiftRoom(monkeypatch)
    room.obs["room"]["name"] = name
    assert room.press_pickup()
    assert room.actions == ["interact"]


def test_stuck_dialogue_yields_at_its_own_deadline(monkeypatch):
    room = GiftRoom(monkeypatch)
    assert not room.press_pickup()
    assert room.poll(1.2, screens=["Dialog"])
    assert not room.poll(28.8)
    assert room.actions == ["gift", "click_answer"]
    room.gifts.close()
    assert room.log[0]["status"] == "scene_timeout"
