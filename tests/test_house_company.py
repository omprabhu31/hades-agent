import math
import sys
from contextlib import contextmanager
from copy import deepcopy
from types import SimpleNamespace

import pytest

from agent.macro import house_company as company
from agent.macro.fishing import _BOOTH_SIDES, LOUNGE, lounge_way
from agent.macro.house_route import HouseVisits, hall_way


NYX = "NPC_Nyx_01"
HYPNOS = "NPC_Hypnos_01"
NECTAR = {"resource": "GiftPoints", "amount": 1}
AMBROSIA = {"resource": "SuperGiftPoints", "amount": 1}


def npc(name=NYX, *, id_=1, x=5440, prompt=True, gift=NECTAR, talk=True):
    return {"name": name, "id": id_, "x": x, "y": 4700,
            "promptTarget": prompt, "usePrompt": prompt,
            "giftPrompt": gift if prompt else None, "talkPrompt": talk if prompt else None}


class Hall:
    def __init__(self, monkeypatch, rows, *, nectar=25, refuses=False, stuck=False, choices=()):
        self.clock = 0
        self.rows = rows
        self.nectar = nectar
        self.refuses = refuses
        self.stuck = stuck
        self.choices = list(choices)
        self.x, self.y = 5400, 4700
        self.dialogue = None
        self.c = SimpleNamespace(tap=self.gift)
        self.inputs = []
        self.radii = []
        self.records = []
        self.visits = HouseVisits()
        self.visits.observe("DeathArea")
        self.company = company.HallCompany()
        self.walk_hook = None
        monkeypatch.setattr(company.time, "monotonic", lambda: self.clock)
        monkeypatch.setattr(company.time, "sleep", self.sleep)

    def sleep(self, delay):
        self.clock += delay

    @contextmanager
    def _input_stop(self, deadline):
        yield deadline

    def policy_obs(self):
        return {"house": {"map": "DeathArea", "characters": [] if self.dialogue else deepcopy(self.rows),
                          "nectar": None if self.dialogue else self.nectar},
                "screen": "InGameUI", "screens": ["Dialog"] if self.dialogue else [],
                "view": {"x": self.x, "y": self.y, "halfWidth": 1101, "halfHeight": 619},
                "hero": {"x": self.x, "y": self.y},
                "houseDialogueChoices": self.choices if self.dialogue == "talk" else []}

    def walk_to(self, x, y, *, radius, timeout, until, abort):
        self.inputs.append(("walk", x, y))
        self.radii.append((x, y, radius))
        if self.walk_hook:
            self.walk_hook(x, y, timeout)
        else:
            self.x, self.y = x, y
            target = next((row for row in self.rows if (row["x"], row["y"]) == (x, y)), None)
            if target:
                for row in self.rows:
                    row.update(usePrompt=row is target, promptTarget=row is target)
        return not abort(self.policy_obs())

    def gift(self, button):
        assert button == "gift"
        row = next(row for row in self.rows if row["promptTarget"])
        self.inputs.append((button, row["name"]))
        if not self.refuses:
            self.nectar -= row["giftPrompt"]["amount"]
            self.dialogue = "gift"
        row["giftPrompt"] = None

    def interact(self):
        row = next(row for row in self.rows if row["promptTarget"])
        self.inputs.append(("interact", row["name"]))
        self.dialogue = "talk"

    def click_ui(self, x, y, *, ready):
        assert ready(self.policy_obs())
        self.inputs.append(("click", x, y))
        if not self.stuck or self.dialogue == "gift":
            self.dialogue = None

    def run(self, *, owned=(), stop=60):
        self.company.visit(self, self, self.visits, known_keepsakes=owned, talk_first=None,
                           record=lambda **row: self.records.append(row), deadline=self.clock + stop)
        self.also = [row["also"] for row in self.records if "also" in row]
        gift, talk = [row for row in self.records if "also" not in row][-2:]
        return gift["gift"], talk["talk"]


@pytest.fixture(autouse=True)
def only_the_first_two(monkeypatch):
    """Most of these look at the first gift and the first talk alone."""
    monkeypatch.setattr(company, "MORE_COMPANY", 0)


def test_gift_and_talk_are_each_logged_once(monkeypatch):
    hall = Hall(monkeypatch, [npc()])
    gift, talk = hall.run()
    assert gift == {"target": NYX, "status": "gifted", "nectar_before": 25, "nectar_after": 24, "settled": True}
    assert talk == {"target": NYX, "status": "talked", "settled": True}
    assert [press for press in hall.inputs if press[0] in ("gift", "interact")] == [("gift", NYX), ("interact", NYX)]
    assert not company.company_due(hall.policy_obs(), hall.visits, errand=False, ending=False)


def test_unowned_keepsake_precedes_owned_when_both_have_been_seen(monkeypatch):
    known = npc(HYPNOS, id_=2, x=5410)
    missing = npc(prompt=False)
    hall = Hall(monkeypatch, [known, missing])
    def show_prompt(x, y, _timeout):
        assert (x, y) == (missing["x"], missing["y"])
        known.update(promptTarget=False, usePrompt=False, talkPrompt=False)
        missing.update(promptTarget=True, usePrompt=True, giftPrompt=NECTAR, talkPrompt=True)
    hall.walk_hook = show_prompt
    gift, _ = hall.run(owned={"BonusMoneyTrait"})
    assert gift["target"] == NYX and gift["status"] == "gifted"


def test_gift_refused_remembered_across_visits(monkeypatch):
    hall = Hall(monkeypatch, [npc(talk=False)], refuses=True)
    gift, _ = hall.run()
    assert gift["status"] == "refused"
    assert hall.company.refused == {NYX: "refused"}
    hall.visits.observe("DeathAreaBedroom")
    hall.visits.observe("DeathArea")
    gift, _ = hall.run()
    assert gift["status"] == "no_eligible_target"
    assert hall.inputs.count(("gift", NYX)) == 1


@pytest.mark.parametrize("prompt", [None, AMBROSIA])
def test_missing_or_ambrosia_gift_prompt(monkeypatch, prompt):
    hall = Hall(monkeypatch, [npc(gift=prompt, talk=False)])
    gift, talk = hall.run()
    assert gift["status"] == "nectar_prompt_unavailable"
    assert talk["status"] == "nothing_to_say"
    assert not [press for press in hall.inputs if press[0] in ("gift", "interact")]


@pytest.mark.parametrize("nectar, amount", [(20, 1), (21, 2)])
def test_reserve_applies_to_the_full_drawn_cost(monkeypatch, nectar, amount):
    hall = Hall(monkeypatch, [npc(gift={**NECTAR, "amount": amount}, talk=False)], nectar=nectar)
    gift, _ = hall.run()
    assert gift["status"] == "nectar_reserved"
    assert not any(press[0] == "gift" for press in hall.inputs)


def test_character_gone_and_offscreen_row_is_ignored(monkeypatch):
    hall = Hall(monkeypatch, [npc(prompt=False), npc(HYPNOS, id_=2, x=10000, prompt=True)])
    hall.walk_hook = lambda *_: hall.rows.pop(0) if len(hall.rows) == 2 else None
    gift, _ = hall.run()
    assert gift["status"] == "character_gone"
    assert ("walk", 10000, 4700) not in hall.inputs
    assert not any(press[0] == "gift" for press in hall.inputs)


def test_shared_deadline_applies_to_approach_and_skips_press(monkeypatch):
    hall = Hall(monkeypatch, [npc(prompt=False)])
    hall.walk_hook = lambda _x, _y, timeout: hall.sleep(timeout)
    gift, talk = hall.run(stop=2)
    assert gift["status"] == talk["status"] == "time_limit"
    assert hall.clock == 2
    assert not any(press[0] in ("gift", "interact", "click") for press in hall.inputs)


def test_stuck_dialogue_releases_control_at_visit_deadline(monkeypatch):
    hall = Hall(monkeypatch, [npc()], stuck=True)
    gift, talk = hall.run(stop=8)
    assert gift["status"] == "gifted"
    assert talk == {"target": NYX, "status": "dialogue_open", "settled": False}
    assert hall.clock == 8
    assert not company.company_due(hall.policy_obs(), hall.visits, errand=False, ending=False)


def test_drawn_choice_uses_bottom_button(monkeypatch):
    choices = ({"id": 20, "x": 840, "y": 880}, {"id": 19, "x": 840, "y": 820})
    hall = Hall(monkeypatch, [npc(gift=None)], choices=choices)
    _, talk = hall.run()
    assert talk["status"] == "talked"
    assert [press for press in hall.inputs if press[0] == "click"] == [("click", 840, 880)]


@pytest.mark.parametrize("errand, ending", [(True, False), (False, True), (True, True)])
def test_story_visits_are_excluded(monkeypatch, errand, ending):
    hall = Hall(monkeypatch, [npc()])
    assert not company.company_due(hall.policy_obs(), hall.visits, errand=errand, ending=ending)
    assert company.company_due(hall.policy_obs(), hall.visits, errand=False, ending=False)


def test_nyx_and_contractor_routes_avoid_the_recorded_blocked_approaches():
    west, middle, centre = (3241, 4262), (3670, 4720), (4570, 4540)
    assert hall_way((4027.1, 2790.6), (5478.5, 4706.1)) == [(2970, 3380), west, middle, centre]
    assert hall_way((2965.2, 3368.2), (4971.4, 4141.9)) == [west, middle, centre]


def test_nectar_must_be_drawn_at_the_press(monkeypatch):
    hall = Hall(monkeypatch, [npc(talk=False)], nectar=None)
    gift, _ = hall.run()
    assert gift["status"] == "nectar_count_unavailable"
    assert not any(press[0] == "gift" for press in hall.inputs)


def test_a_loading_frame_at_the_start_ends_the_stop(monkeypatch):
    hall = Hall(monkeypatch, [npc()])
    monkeypatch.setattr(hall, "policy_obs", lambda: None)
    gift, talk = hall.run()
    assert gift["status"] == talk["status"] == "house_unavailable" and not hall.inputs


def _change_at_the_press(monkeypatch, hall, act, change):
    """The offer changes while the last check before the press waits for the stream."""
    def safe():
        if sys._getframe(1).f_code.co_name == act:
            change(hall.rows[0])
    monkeypatch.setattr(company, "_safety", lambda macro: safe)


def test_an_offer_that_turns_into_ambrosia_is_not_pressed(monkeypatch):
    hall = Hall(monkeypatch, [npc(talk=False)])
    _change_at_the_press(monkeypatch, hall, "_give", lambda row: row.update(giftPrompt=AMBROSIA))
    gift, _ = hall.run()
    assert gift["status"] == "offer_changed"
    assert not any(press[0] == "gift" for press in hall.inputs)


def test_a_talk_prompt_that_goes_away_is_not_pressed(monkeypatch):
    hall = Hall(monkeypatch, [npc(gift=None)])
    _change_at_the_press(monkeypatch, hall, "_converse", lambda row: row.update(talkPrompt=False))
    _, talk = hall.run()
    assert talk["status"] == "prompt_changed"
    assert not any(press[0] == "interact" for press in hall.inputs)


# Places as recorded in live143; the camera is centred on him at the lookouts.
STANDS = {"NPC_Achilles_01": (2899, 3211), "NPC_Hades_01": (4665, 3761), "NPC_Cerberus_01": (4261, 3729)}


@pytest.mark.parametrize("name", STANDS)
def test_the_lookouts_show_those_who_stand_apart(monkeypatch, name):
    x, y = STANDS[name]
    hall = Hall(monkeypatch, [dict(npc(name, prompt=False), x=x, y=y)])
    def walk(to_x, to_y, _):
        hall.x, hall.y = to_x, to_y
        if (to_x, to_y) == (x, y):
            hall.rows[0].update(usePrompt=True, promptTarget=True, giftPrompt=NECTAR)
    hall.walk_hook = walk
    gift, _ = hall.run()
    assert gift["target"] == name and gift["status"] == "gifted"


def test_achilles_is_looked_for_before_another_gets_the_talk(monkeypatch):
    achilles = dict(npc("NPC_Achilles_01", id_=2, prompt=False), x=2899, y=3211)
    hall = Hall(monkeypatch, [npc(gift=None), achilles])

    def prompts(x, y, _):
        hall.x, hall.y = x, y
        for row in hall.rows:
            near = (row["x"], row["y"]) == (x, y)
            row.update(usePrompt=near, promptTarget=near, talkPrompt=near)
    hall.walk_hook = prompts
    hall.company.visit(hall, hall, hall.visits, known_keepsakes=None, talk_first="NPC_Achilles_01",
                       record=lambda **row: hall.records.append(row), deadline=60)
    assert hall.records[0]["gift"]["status"] == "ownership_unknown"
    assert hall.records[1]["talk"] == {"target": "NPC_Achilles_01", "status": "talked", "settled": True}


DUSA = "NPC_Dusa_01"


def dusa_hall(monkeypatch, *others, here=(5400, 4700)):
    """Dusa behind the tables (live158): her prompt is drawn from 100 units on."""
    hall = Hall(monkeypatch, [dict(npc(DUSA, id_=7, prompt=False), x=3714, y=5308), *others])
    hall.x, hall.y = here

    def walk(x, y, _):
        hall.x, hall.y = x, y
        for row in hall.rows:
            near = math.dist((row["x"], row["y"]), (x, y)) < 100
            row.update(usePrompt=near, promptTarget=near, talkPrompt=near, giftPrompt=None)
    hall.walk_hook = walk
    return hall


def visit(hall, first, owned=None):
    hall.company.visit(hall, hall, hall.visits, known_keepsakes=owned, talk_first=first,
                       record=lambda **row: hall.records.append(row), deadline=75)
    return hall.records[-1]["talk"], [point[1:] for point in hall.inputs if point[0] == "walk"]


def test_dusa_is_talked_to_by_way_of_the_lounges_points(monkeypatch):
    hall = dusa_hall(monkeypatch, npc(gift=None))
    talk, walks = visit(hall, DUSA)
    assert talk == {"target": DUSA, "status": "talked", "settled": True}
    assert walks == [(4830, 5100), *LOUNGE[:2], LOUNGE[1], (3714, 5308)]  # the lookout is the last point
    assert {(*point, 30) for point in LOUNGE[:2]} <= set(hall.radii)  # the door and a table stand close by


def test_from_dusa_he_goes_to_others_by_the_lounges_points(monkeypatch):
    hall = dusa_hall(monkeypatch, npc(HYPNOS, id_=8, gift=None, prompt=False), here=(3781, 5289))
    hall.rows[0]["name"] = "NPC_Thanatos_01"  # somebody he leaves alone
    talk, walks = visit(hall, HYPNOS)
    assert talk["target"] == HYPNOS and talk["status"] == "talked"
    assert walks[:2] == [LOUNGE[1], LOUNGE[0]]


def moved(hall, *place, gift=NECTAR):
    """Once they have met the game moves her about; her prompt then offers both."""
    hall.rows[0].update(x=place[0], y=place[1])
    walk = hall.walk_hook

    def prompts(x, y, timeout):
        walk(x, y, timeout)
        for row in hall.rows:
            row["giftPrompt"] = gift if row["usePrompt"] else None
    hall.walk_hook = prompts
    return hall


@pytest.mark.parametrize("place", [(5950, 4750), (3000, 3650), (3300, 4100)])
def test_dusa_is_looked_for_about_the_hall_before_others_get_anything(monkeypatch, place):
    hall = moved(dusa_hall(monkeypatch, npc(HYPNOS, id_=8, prompt=False), here=(4830, 5100)), *place)
    talk, _ = visit(hall, DUSA)
    assert hall.records[-2]["gift"]["target"] == DUSA and hall.records[-2]["gift"]["status"] == "gifted"
    assert talk["target"] == DUSA


def test_the_first_talk_with_dusa_needs_one_walk_and_the_gift_goes_to_another(monkeypatch):
    hall = dusa_hall(monkeypatch, npc(HYPNOS, id_=8, prompt=False))
    walk = hall.walk_hook

    def prompts(x, y, timeout):
        walk(x, y, timeout)
        hall.rows[1]["giftPrompt"] = NECTAR if hall.rows[1]["usePrompt"] else None
    hall.walk_hook = prompts
    talk, walks = visit(hall, DUSA, owned=())
    assert talk["target"] == DUSA and walks.count((3714, 5308)) == 1
    assert DUSA not in hall.company.missing  # not asked again on the visit
    assert hall.records[-2]["gift"]["target"] == HYPNOS and hall.records[-2]["gift"]["status"] == "gifted"


def test_without_dusa_the_others_get_both(monkeypatch):
    hall = dusa_hall(monkeypatch, npc(HYPNOS, id_=8, gift=None, prompt=False))
    del hall.rows[0]
    talk, _ = visit(hall, DUSA)
    assert talk["target"] == HYPNOS and talk["status"] == "talked"


def test_an_open_scene_with_dusa_ends_the_stop(monkeypatch):
    hall = dusa_hall(monkeypatch, npc(HYPNOS, id_=8, prompt=False))
    hall.stuck = True
    talk, _ = visit(hall, DUSA)
    assert talk["status"] == "dialogue_open" and hall.records[-2]["gift"]["status"] == "scene_open"


def test_a_dialogue_on_the_way_through_the_lounge_ends_the_walk(monkeypatch):
    hall = dusa_hall(monkeypatch, here=LOUNGE[0])
    walk = hall.walk_hook

    def opens(x, y, timeout):
        walk(x, y, timeout)
        if (x, y) == LOUNGE[1]:
            hall.dialogue = "talk"
    hall.walk_hook = opens
    _, walks = visit(hall, DUSA)
    assert walks[-1] == LOUNGE[1]


def test_a_walk_in_the_lounge_is_told_of_a_dialogue_with_every_frame(monkeypatch):
    hall = dusa_hall(monkeypatch, here=LOUNGE[0])
    asked = []
    plain = hall.walk_to

    def walk_to(x, y, *, radius, timeout, until, abort):
        if radius <= 90:  # with a key held, only `until` is asked
            asked.append(until(hall.policy_obs() | {"screens": ["Dialog"]}))
        return plain(x, y, radius=radius, timeout=timeout, until=until, abort=abort)
    monkeypatch.setattr(hall, "walk_to", walk_to)
    visit(hall, DUSA)
    assert asked and all(asked)


def test_from_the_kitchen_he_goes_round_dusa_to_the_others(monkeypatch):
    hall = dusa_hall(monkeypatch, npc(HYPNOS, id_=8, gift=None, prompt=False), here=LOUNGE[3])
    hall.rows[0]["name"] = "NPC_Thanatos_01"  # somebody he leaves alone
    talk, walks = visit(hall, HYPNOS)
    assert talk["status"] == "talked" and LOUNGE[2] not in walks
    assert walks[1:4] == [*_BOOTH_SIDES[0][::-1]]


def test_dusa_comes_first_only_twice_a_session(monkeypatch):
    firsts = []
    monkeypatch.setattr(company._Visit, "gift", lambda self, owned: {"status": "x"})
    monkeypatch.setattr(company._Visit, "talk", lambda self, first: firsts.append(first) or {"status": "x"})
    hall = Hall(monkeypatch, [npc()])
    for first in (DUSA, DUSA, "NPC_Achilles_01", DUSA):
        visit(hall, first)
    assert firsts == [DUSA, DUSA, "NPC_Achilles_01", None]


def test_megaera_at_the_lounges_door_needs_no_way_through_it():
    door = {"house": {"map": "DeathArea"}, "hero": {"x": 4830, "y": 5100}}
    assert lounge_way(door, (4462, 5366)) == ([], [LOUNGE[0]], True)
    assert lounge_way(door, (5440, 4700)) == ([], [], False)
    at_dusa = {"house": {"map": "DeathArea"}, "hero": {"x": 3781, "y": 5289}}
    assert lounge_way(at_dusa, (4462, 5366)) == ([LOUNGE[1]], [], True)
    assert lounge_way(at_dusa, (3714, 5308)) == ([], [], True)


def test_a_missing_gift_line_is_tried_again_on_the_next_visits(monkeypatch):
    hall = Hall(monkeypatch, [npc(gift=None, talk=False)])
    seen = []
    for _ in range(company._MISSING_LINES + 1):
        seen.append(hall.run()[0]["status"])
        hall.visits.observe("DeathAreaBedroom")
        hall.visits.observe("DeathArea")
    assert seen == ["nectar_prompt_unavailable"] * company._MISSING_LINES + ["no_eligible_target"]
    hall.rows[0]["giftPrompt"] = NECTAR  # drawn again: he takes it
    assert hall.run()[0]["status"] == "gifted"
    assert hall.company.missing == {}


def test_nobody_at_his_place_is_not_sought_again_on_the_visit(monkeypatch):
    hall = Hall(monkeypatch, [npc(prompt=False)])
    hall.walk_hook = lambda x, y, _: setattr(hall, "x", x) or setattr(hall, "y", y)  # no prompt ever
    gift, talk = hall.run()
    assert gift["status"] == "prompt_unavailable" and talk["status"] == "nothing_to_say"
    assert hall.inputs.count(("walk", 5440, 4700)) == 1


MEGAERA, CERBERUS, ORPHEUS = "NPC_FurySister_01", "NPC_Cerberus_01", "NPC_Orpheus_01"


def round_of(hall, monkeypatch, *, most=4, stop=300, **options):
    monkeypatch.setattr(company, "MORE_COMPANY", most)
    first = hall.run(stop=stop, **options)
    return first, hall.also


def five(monkeypatch, **options):
    names = (NYX, HYPNOS, MEGAERA, CERBERUS, ORPHEUS)
    rows = [npc(name, id_=k + 1, x=5440 + 60 * k, prompt=False) for k, name in enumerate(names)]
    hall = Hall(monkeypatch, rows, **{"nectar": 60, **options})

    def walk(x, y, _timeout):
        hall.x, hall.y = x, y
        for row in rows:
            at = (row["x"], row["y"]) == (x, y)
            new = at and row["id"] not in met
            row.update(usePrompt=at, promptTarget=at, giftPrompt=NECTAR if new else None, talkPrompt=new)
            if at:
                met.add(row["id"])

    met = set()
    hall.walk_hook = walk
    return hall


def pressed(hall, button):
    return [press[1] for press in hall.inputs if press[0] == button]


def test_after_the_first_gift_and_talk_he_goes_round_to_the_others(monkeypatch):
    hall = five(monkeypatch)
    (gift, talk), also = round_of(hall, monkeypatch)
    assert gift["target"] == talk["target"] == NYX
    assert [(row["target"], row["gift"], row["talk"]) for row in also[:4]] == [
        (name, "gifted", "talked") for name in (HYPNOS, MEGAERA, CERBERUS, ORPHEUS)]
    assert len(set(pressed(hall, "gift"))) == len(pressed(hall, "gift")) == 5
    assert len(set(pressed(hall, "interact"))) == len(pressed(hall, "interact")) == 5


def test_he_stops_after_the_set_number(monkeypatch):
    hall = five(monkeypatch)
    _, also = round_of(hall, monkeypatch, most=2)
    assert len(also) == 2 and len(pressed(hall, "gift")) == 3


def test_with_nobody_left_the_round_ends(monkeypatch):
    hall = Hall(monkeypatch, [npc()])
    _, also = round_of(hall, monkeypatch)
    assert also == [{"status": "nobody_else"}]


def test_the_round_keeps_the_nectar_reserve_but_talks_on(monkeypatch):
    hall = five(monkeypatch, nectar=company.NECTAR_RESERVE + 2)
    _, also = round_of(hall, monkeypatch)
    assert len(pressed(hall, "gift")) == 2 and len(pressed(hall, "interact")) == 5
    assert hall.nectar == company.NECTAR_RESERVE


def test_no_round_without_time_or_after_a_scene_left_open(monkeypatch):
    hall = five(monkeypatch)
    _, also = round_of(hall, monkeypatch, stop=60)
    assert also == [] and len(pressed(hall, "gift")) == 1
    hall = Hall(monkeypatch, [npc()], stuck=True)
    (_, talk), also = round_of(hall, monkeypatch)
    assert talk["status"] == "dialogue_open" and also == []


def test_the_round_has_a_time_limit_of_its_own(monkeypatch):
    hall = five(monkeypatch)
    walk = hall.walk_hook
    hall.walk_hook = lambda x, y, timeout: (hall.sleep(min(timeout, 8)), walk(x, y, timeout))
    monkeypatch.setattr(company, "MORE_SECONDS", 50.0)
    _, also = round_of(hall, monkeypatch)
    assert 1 <= len(also) < 4


def test_a_scene_that_stays_open_ends_the_round(monkeypatch):
    hall = five(monkeypatch)
    interact = hall.interact

    def second(*_):
        interact()
        hall.stuck = len(pressed(hall, "interact")) == 2

    hall.interact = second
    _, also = round_of(hall, monkeypatch)
    assert [(row["talk"], row["settled"]) for row in also] == [("dialogue_open", False)]


@pytest.mark.parametrize("known", ["missing", "refused"])
def test_who_refused_or_never_shows_a_gift_line_is_only_talked_to(monkeypatch, known):
    hall = five(monkeypatch)
    getattr(hall.company, known)[MEGAERA] = 3 if known == "missing" else "refused"
    walk = hall.walk_hook

    def without(x, y, timeout):
        walk(x, y, timeout)
        next(row for row in hall.rows if row["name"] == MEGAERA)["giftPrompt"] = None

    hall.walk_hook = without
    _, also = round_of(hall, monkeypatch)
    her = next(row for row in also if row["target"] == MEGAERA)
    assert "gift" not in her and her["talk"] == "talked"


def test_an_interruption_in_the_round_is_still_logged(monkeypatch):
    hall = five(monkeypatch)
    monkeypatch.setattr(company, "MORE_COMPANY", 4)
    monkeypatch.setattr(company._Visit, "another", lambda self, **_: (_ for _ in ()).throw(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        hall.run(stop=300)
    assert hall.records[-1] == {"also": {"status": "interrupted"}}


def test_the_round_has_time_of_its_own_after_a_long_first_stop(monkeypatch):
    hall = five(monkeypatch)
    walk = hall.walk_hook
    hall.walk_hook = lambda x, y, timeout: (hall.sleep(min(timeout, 8)), walk(x, y, timeout))
    monkeypatch.setattr(company, "COMPANY_SECONDS", 20.0)
    (gift, talk), also = round_of(hall, monkeypatch)
    assert gift["status"] == "gifted" and [row["status"] for row in also] == ["met"] * 3


def test_no_round_after_a_scene_with_dusa_that_stays_open(monkeypatch):
    hall = five(monkeypatch)
    monkeypatch.setattr(company, "MORE_COMPANY", 4)
    monkeypatch.setattr(company._Visit, "meet", lambda self, name: (None, {"status": "dialogue_open", "settled": False}))
    monkeypatch.setattr(company._Visit, "another", lambda self, **_: pytest.fail("went on"))
    visit(hall, DUSA)
    assert "scene_open" in str(hall.records)


def test_before_the_rack_is_read_the_round_gives_nothing(monkeypatch):
    hall = five(monkeypatch)
    (gift, _), also = round_of(hall, monkeypatch, owned=None)
    assert gift["status"] == "ownership_unknown" and not pressed(hall, "gift")
    assert [row.get("talk") for row in also[:4]] == ["talked"] * 4


def test_who_has_nothing_counts_and_is_logged(monkeypatch):
    hall = five(monkeypatch)
    walk = hall.walk_hook

    def nothing_from_hypnos(x, y, timeout):
        walk(x, y, timeout)
        next(row for row in hall.rows if row["name"] == HYPNOS).update(giftPrompt=None, talkPrompt=None)

    hall.walk_hook = nothing_from_hypnos
    _, also = round_of(hall, monkeypatch, most=2)
    assert [(row["target"], row["status"]) for row in also] == [(HYPNOS, "nothing_new"), (MEGAERA, "met")]


def test_a_gift_line_that_waited_for_the_talk_is_used(monkeypatch):
    hall = five(monkeypatch)
    walk, interact = hall.walk_hook, hall.interact
    her = next(row for row in hall.rows if row["name"] == HYPNOS)

    def without(x, y, timeout):
        walk(x, y, timeout)
        her["giftPrompt"] = None

    def then(*_):
        interact()
        if her["promptTarget"]:
            her["giftPrompt"] = NECTAR

    hall.walk_hook, hall.interact = without, then
    _, also = round_of(hall, monkeypatch, most=1)
    assert [(row["target"], row["gift"], row["talk"]) for row in also] == [(HYPNOS, "gifted", "talked")]


def test_the_round_looks_for_dusa_behind_the_tables_last(monkeypatch):
    dusa = dict(npc(DUSA, id_=2, x=3714, prompt=False), y=5308, giftPrompt=NECTAR, talkPrompt=True)
    hall = Hall(monkeypatch, [npc(), dusa])
    _, also = round_of(hall, monkeypatch, most=1)
    assert [(row["target"], row["gift"], row["talk"]) for row in also] == [(DUSA, "gifted", "talked")]
