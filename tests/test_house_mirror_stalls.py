"""House and Mirror macros pause on an observation stall (handoff 081).

The real Macro carries the runner's freshness guard (handoff 079). These tests
freeze the stream at chosen points and check that the macros raise the guard's
ObservationStalled instead of timing out, that no tap reaches a frozen game,
and that an interrupted gift is not latched for the House visit.
"""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from agent.macro import house, mirror
from agent.macro.driver import Macro
from agent.macro.house_route import HouseVisits, gift_done
from scripts.run_agent import ObservationStalled

CERBERUS = {"id": 10, "name": "NPC_Cerberus_01", "x": 480, "y": 360,
            "usePrompt": True, "promptTarget": True, "giftPrompt": {"resource": "GiftPoints", "amount": 1}}
HALL = {"house": {"map": "DeathArea", "nectar": 1, "characters": [CERBERUS]}, "screens": ()}
BEDROOM = {"house": {"map": "DeathAreaBedroom", "mirror": {"x": 480, "y": 190}}}


@pytest.fixture
def clock(monkeypatch):
    elapsed = 0.0

    def sleep(seconds):
        nonlocal elapsed
        elapsed += seconds

    clock = SimpleNamespace(monotonic=lambda: elapsed, sleep=sleep)
    monkeypatch.setattr(house, "time", clock)
    monkeypatch.setattr(mirror, "time", clock)
    return clock


class Rig:
    """A real Macro whose guard raises once the test freezes the stream."""

    def __init__(self, obs):
        self.frozen = False
        self.taps = []
        self.bridge = Mock()
        self.bridge.policy_obs.return_value = obs
        self.controller = Mock()
        self.controller.tap.side_effect = lambda key, **kwargs: self.on_tap(key)
        self.macro = Macro(self.bridge, self.controller, SimpleNamespace(width=1920, height=1080),
                           check_observations=self.guard)
        self.freeze_on_tap = None

    def guard(self, message):
        if self.frozen:
            raise ObservationStalled(7, 2.0)

    def on_tap(self, key):
        self.taps.append(key)
        if key == self.freeze_on_tap:
            self.frozen = True


def test_stall_after_gift_tap_pauses_and_does_not_latch_the_gift(clock):
    rig = Rig(HALL)
    rig.freeze_on_tap = "gift"
    visits = HouseVisits()
    visits.observe("DeathArea")
    with pytest.raises(ObservationStalled):
        # The runner records the step only when gift_nectar returns.
        visits.record("gift", gift_done(house.gift_nectar(rig.macro, rig.bridge, known_keepsakes=[])))
    assert rig.taps == ["gift"]
    assert clock.monotonic() < house._GIFT_TIMEOUT
    assert visits.pending("gift")


def test_gift_tap_checks_the_stream_first(clock):
    rig = Rig(HALL)
    reads = 0

    def read():
        nonlocal reads
        reads += 1
        if reads == 2:  # the prompt wait's read: the stream freezes right after it
            rig.frozen = True
        return HALL

    rig.bridge.policy_obs.side_effect = read
    with pytest.raises(ObservationStalled):
        house.gift_nectar(rig.macro, rig.bridge, known_keepsakes=[])
    assert rig.taps == []


def test_rack_cancel_tap_checks_the_stream_first(clock):
    menu = {**HALL, "house": {"map": "RoomPreRun"}, "screens": ["AwardMenu"], "awardMenu": {"keepsakes": []}}
    rig = Rig(menu)
    rig.frozen = True
    with pytest.raises(ObservationStalled):
        house._close_rack(rig.macro, rig.bridge, "RoomPreRun")
    assert rig.taps == []


def test_house_wait_raises_on_a_stall(clock):
    rig = Rig(HALL)
    rig.frozen = True
    with pytest.raises(ObservationStalled):
        house._wait(rig.bridge, "DeathArea", lambda obs: False, house._UPDATE_TIMEOUT, safe=house._safety(rig.macro))
    assert clock.monotonic() < house._UPDATE_TIMEOUT


def test_mirror_wait_raises_on_a_stall(clock):
    rig = Rig(BEDROOM)
    rig.frozen = True
    with pytest.raises(ObservationStalled):
        mirror._wait_for(rig.bridge, lambda obs: False, mirror._OPEN_TIMEOUT, safe=mirror._safety(rig.macro))
    assert clock.monotonic() < mirror._OPEN_TIMEOUT


def test_mirror_cancel_tap_checks_the_stream_first(clock):
    # No close coordinates, so this takes the direct Cancel path.
    menu = {**BEDROOM, "screens": ["MetaUpgrade"], "mirror": {"upgrades": []}}
    rig = Rig(menu)
    rig.frozen = True
    with pytest.raises(ObservationStalled):
        mirror._close_mirror(rig.macro, rig.bridge)
    assert rig.taps == []

    def close(key):
        rig.on_tap(key)
        rig.bridge.policy_obs.return_value = BEDROOM

    rig.frozen = False
    rig.controller.tap.side_effect = close
    mirror._close_mirror(rig.macro, rig.bridge)
    assert rig.taps == ["escape"]
    assert clock.monotonic() == 0


def test_stall_after_mirror_purchase_click_sends_no_cancel(clock):
    upgrade = {"name": "HealthMetaUpgrade", "rank": 0, "nextCost": 40, "canBuy": True,
               "locked": False, "x": 1155, "y": 372}
    # No close coordinates, so closing would fall back to the Esc tap.
    rig = Rig({**BEDROOM, "screens": ["MetaUpgrade"], "mirror": {"darkness": 100, "upgrades": [upgrade]}})
    rig.freeze_on_tap = "attack"  # click_ui's press on the upgrade row
    with pytest.raises(ObservationStalled):
        mirror.spend_darkness(rig.macro, rig.bridge)
    assert rig.taps == ["attack"]
    assert clock.monotonic() < mirror._PURCHASE_TIMEOUT
