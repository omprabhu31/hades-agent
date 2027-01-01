from types import SimpleNamespace

import pytest

from agent.macro import fated_list, mirror


def button(id):
    return {"id": id, "x": id * 100, "y": 100}


def row(id, state="ready"):
    return button(id) | {"name": f"Prophecy{id}", "state": state}


class Visit:
    def __init__(self, pages):
        self.pages = pages
        self.page = 0
        self.obs = {"screen": "InGameUI", "screens": [], "house": {
            "map": "DeathAreaBedroom", "fatedList": button(10) | {"notice": True, "promptTarget": False},
        }}
        self.walks = 0
        self.interactions = 0
        self.clicks = []
        self.cancels = 0
        self.prompt_appears = True
        self.redraw = True
        self.close_click_works = True
        self.cancel_works = True
        self.unexpected = False

    def policy_obs(self):
        return self.obs

    def walk_to(self, x, y, *, radius, timeout, until, abort):
        self.walks += 1
        assert (x, y) == (1000, 100) and radius < 200 and timeout < 20
        if self.prompt_appears:
            self.obs["house"]["fatedList"]["promptTarget"] = True
            assert until(self.obs) and not abort(self.obs)

    def interact(self):
        self.interactions += 1
        if self.unexpected:
            self.obs["screens"] = ["Dialog"]
        else:
            self.obs["screens"] = [fated_list.SCREEN]
            self.show_page()
        return True

    def show_page(self):
        menu = {"close": button(90), "rows": [dict(row) for row in self.pages[self.page]]}
        if self.page + 1 < len(self.pages):
            menu["down"] = button(91)
        self.obs["fatedList"] = menu

    def click_ui(self, x, y, *, ready):
        assert ready(self.obs)
        # A row takes a click on its title only, which ends left of its place (live156).
        id = next((row["id"] for row in self.pages[self.page] if row["x"] - 70 <= x <= row["x"] - 10), None)
        if id is None and x in (9000, 9100):  # the close button and the arrow, each with a picture
            id = x // 100
        self.clicks.append(id)
        if id == 90:
            if self.close_click_works:
                self.obs["screens"] = []
        elif id == 91:
            self.page += 1
            self.show_page()
        elif id and self.redraw:
            for row in self.pages[self.page]:
                if row["id"] == id:
                    row["state"] = "collected"
            self.show_page()
        return True

    def close_screen(self):
        self.cancels += 1
        if self.cancel_works:
            self.obs["screens"] = []


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    elapsed = 0.0

    def sleep(delay):
        nonlocal elapsed
        elapsed += delay

    fake = SimpleNamespace(monotonic=lambda: elapsed, sleep=sleep)
    monkeypatch.setattr(fated_list, "time", fake)
    monkeypatch.setattr(mirror, "time", fake)
    return fake


def test_collects_multiple_rows_across_pages_and_stops_at_non_ready_rows():
    visit = Visit([[row(1), row(2)], [row(3), row(4, "open")], [row(5, "collected")]])
    result = fated_list.collect_prophecies(visit, visit)
    assert result["status"] == "collected"
    assert result["collected"] == ["Prophecy1", "Prophecy2", "Prophecy3"]
    assert visit.walks == visit.interactions == 1
    assert visit.clicks == [1, 2, 91, 3, 90]
    assert visit.obs["screens"] == []


def test_click_without_a_redraw_is_repeated_once_and_not_counted():
    visit = Visit([[row(1), row(2)]])
    visit.redraw = False
    result = fated_list.collect_prophecies(visit, visit)
    assert result["status"] == "collection_unconfirmed"
    assert result["collected"] == [] and 6 <= result["seconds"] < 7
    assert visit.clicks == [1, 1, 90] and visit.obs["screens"] == []


def test_a_first_click_that_came_too_early_is_made_up_for(monkeypatch):
    visit = Visit([[row(1), row(2)]])
    click, sent = visit.click_ui, []

    def early(x, y, *, ready):
        sent.append(x)
        visit.redraw = len(sent) > 1
        return click(x, y, ready=ready)

    monkeypatch.setattr(visit, "click_ui", early)
    result = fated_list.collect_prophecies(visit, visit)
    assert result["status"] == "collected" and result["collected"] == ["Prophecy1", "Prophecy2"]
    assert visit.clicks == [1, 1, 2, 90]


def test_an_interruption_leaves_the_confirmed_names_with_the_caller(monkeypatch):
    visit = Visit([[row(1), row(2)]])
    click, names = visit.click_ui, []

    def interrupted(x, y, *, ready):
        if x == 200 + fated_list._TITLE_X:
            raise KeyboardInterrupt
        return click(x, y, ready=ready)

    monkeypatch.setattr(visit, "click_ui", interrupted)
    with pytest.raises(KeyboardInterrupt):
        fated_list.collect_prophecies(visit, visit, names)
    assert names == ["Prophecy1"]


def test_unexpected_screen_is_left_to_its_own_handler():
    visit = Visit([[row(1)]])
    visit.unexpected = True
    assert fated_list.collect_prophecies(visit, visit)["status"] == "unexpected_screen"
    assert visit.clicks == [] and visit.cancels == 0


def test_first_look_with_no_ready_rows_closes_the_list():
    visit = Visit([[row(1, "open")]])
    result = fated_list.collect_prophecies(visit, visit)
    assert result["status"] == "nothing_ready" and result["collected"] == []
    assert visit.clicks == [90] and visit.obs["screens"] == []


def test_visit_deadline_leaves_time_to_close_after_the_last_confirmed_click(clock, monkeypatch):
    visit = Visit([[row(1), row(2), row(3)]])
    click = visit.click_ui

    def slow_click(x, y, *, ready):
        sent = click(x, y, ready=ready)
        if x != 900:
            clock.sleep(15)
        return sent

    monkeypatch.setattr(visit, "click_ui", slow_click)
    result = fated_list.collect_prophecies(visit, visit)
    assert result["status"] == "visit_timeout" and result["collected"] == ["Prophecy1", "Prophecy2"]
    assert visit.clicks == [1, 2, 90] and visit.obs["screens"] == []


@pytest.mark.parametrize("notice, prompt_appears, status, walks", [
    (False, True, "no_notice", 0),
    (True, False, "prompt_unavailable", 1),
])
def test_requires_a_notice_to_walk_and_the_scrolls_prompt_to_interact(notice, prompt_appears, status, walks):
    visit = Visit([[row(1)]])
    visit.obs["house"]["fatedList"]["notice"] = notice
    visit.prompt_appears = prompt_appears
    assert fated_list.collect_prophecies(visit, visit)["status"] == status
    assert visit.walks == walks and visit.interactions == 0 and visit.clicks == []


@pytest.mark.parametrize("cancel_works", [True, False])
def test_failed_close_uses_cancel_and_checks_the_actual_screen_flag(cancel_works):
    visit = Visit([[row(1)]])
    visit.close_click_works = False
    visit.cancel_works = cancel_works
    result = fated_list.collect_prophecies(visit, visit)
    assert result["collected"] == ["Prophecy1"]
    assert result["status"] == ("collected" if cancel_works else "close_unconfirmed")
    assert visit.clicks == [1, 90] and visit.cancels == 1
    assert result["seconds"] <= 4.1
