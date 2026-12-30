from types import SimpleNamespace

import pytest

from agent.macro import characters, driver, walkgraph


def scene(*rows, centre=0, room="C_Combat05", screens=()):
    return {
        "room": {"name": room, "depth": 4, "combat": False, "exitsUnlocked": False},
        "view": {"x": centre, "y": 0, "halfWidth": 1129, "halfHeight": 635},
        "hero": {"x": centre, "y": 0},
        "doors": [{"id": 10, "x": 2200, "y": 0, "lit": False}],
        "npcs": list(rows),
        "screens": list(screens),
    }


def character(x, prompt=False):
    return {"id": 1, "x": x, "y": 0, "usePrompt": prompt}


def test_a_seen_character_is_remembered_at_his_old_place_until_it_is_seen_empty():
    memory = characters.Sightings()
    assert memory.observe(scene(character(2100))) == []
    # This is outside the old inset, but inside the wide box.
    assert memory.observe(scene(character(917))) == [character(917)]
    assert memory.observe(scene(character(4000), centre=-500)) == [character(917)]
    assert memory.observe({**scene(character(4000)), "view": None}) == [character(917)]
    assert memory.observe(scene(character(4000), screens=("Dialog",))) == []
    assert memory.observe(scene(character(4000), centre=-500)) == [character(917)]
    assert memory.observe(scene(character(4000))) == []
    assert memory.observe(scene(character(4000), centre=-500)) == []
    assert memory.observe(scene(character(4000), centre=4000)) == [character(4000)]
    assert memory.observe(scene(room="A_Story01")) == []
    assert memory.observe(scene(centre=-500)) == []


def test_a_prompt_can_reveal_a_character_but_is_never_remembered():
    memory = characters.Sightings()
    frame = {**scene(character(2000, prompt=True)), "view": None}
    assert memory.observe(frame) == [character(2000, prompt=True)]
    assert memory.observe(scene(character(2400))) == [character(2000)]


def test_the_room_biome_also_applies_the_filter():
    frame = scene(character(2000), room="RoomOpening")
    frame["room"]["biome"] = "Tartarus"
    assert not characters.policy_rows(frame)


def test_search_looks_from_the_nearest_untried_mapped_points(monkeypatch):
    macro = driver.Macro.__new__(driver.Macro)
    monkeypatch.setattr(driver.time, "monotonic", lambda: 12)
    monkeypatch.setattr(walkgraph, "load_trails", lambda: {"C_Combat05": [[(1900, 0), (900, 0)]]})
    current = [scene(character(-3000))]
    macro.obs = lambda: current[0]
    macro._geometry_view = lambda _: (SimpleNamespace(geometry={}, anchors={}, room_extent=None), None)
    calls = []

    def walk(x, y, radius, deadline, *, until, **kwargs):
        calls.append(((x, y), deadline))
        assert not until(scene(character(-3000)))
        assert until(scene(character(917)))
        assert until(scene(character(-3000), screens=("Dialog",)))
        unlocked = scene(character(-3000))
        unlocked["room"]["exitsUnlocked"] = True
        assert until(unlocked)
        assert until(scene(room="C_Story01"))
        current[0] = {**current[0], "hero": {"x": x, "y": y}}
        return True

    macro._walk_geometry = walk
    visited = set()
    refused = {}
    assert macro.search_character(visited, refused, 13) == (900, 0)
    current[0] = scene(character(3000))
    assert macro.search_character(visited, refused, 30) == (1900, 0)
    assert calls == [((900, 0), 13), ((1900, 0), 22)]


def test_unaligned_story_falls_back_and_tries_the_map_again(monkeypatch):
    macro = driver.Macro.__new__(driver.Macro)
    monkeypatch.setattr(driver.time, "monotonic", lambda: 12)
    current = [scene(room="A_Story01")]
    macro.obs = lambda: current[0]
    views = iter([(None, None), (SimpleNamespace(geometry={}, anchors={10: (2200, 0)}), None)])
    macro._geometry_view = lambda _: next(views)
    calls = []

    def fallback(x, y, *, timeout, until):
        assert until(scene(character(917), room="A_Story01"))
        calls.append(((x, y), timeout))

    macro.seek_conversation = fallback
    def arrive(x, y, *args, **kwargs):
        current[0] = {**current[0], "hero": {"x": x, "y": y}}
        return True

    macro._walk_geometry = arrive
    visited, refused = set(), {}
    assert macro.search_character(visited, refused, 40) is None
    assert calls == [((2200, 0), 2)]
    assert macro.search_character(visited, refused, 40) == (2200, 0)
    assert visited == {(2200, 0)} and not refused


@pytest.mark.parametrize("early", [0, 0.7])  # no dash fits in the last 0.75 s
def test_cut_short_viewpoint_gets_one_retry(monkeypatch, early):
    macro = driver.Macro.__new__(driver.Macro)
    now = [12]
    monkeypatch.setattr(driver.time, "monotonic", lambda: now[0])
    macro.obs = lambda: scene()
    macro._geometry_view = lambda _: (SimpleNamespace(geometry={}, anchors={10: (2200, 0)}, room_extent=None), None)
    monkeypatch.setattr(walkgraph, "load_trails", lambda: {})

    def timeout(x, y, radius, deadline, **kwargs):
        assert kwargs["lava_walks"] is False
        now[0] = deadline - early
        return False

    macro._walk_geometry = timeout
    visited, refused = set(), {}
    assert macro.search_character(visited, refused, 40) == (2200, 0)
    assert not visited and refused == {(2200, 0): 1}
    assert macro.search_character(visited, refused, 40) == (2200, 0)
    assert not visited and refused == {(2200, 0): 2}
    assert macro.search_character(visited, refused, 40) is False


def test_talk_stops_when_the_remembered_place_comes_into_view_empty(monkeypatch):
    macro = driver.Macro.__new__(driver.Macro)
    frame = [scene(character(4000), centre=0)]
    macro.obs = lambda: frame[0]
    macro.cross_story_ledge = lambda *args, **kwargs: True
    monkeypatch.setattr(driver.time, "monotonic", lambda: 12)
    goals = []

    def walk(x, y, radius, deadline, *, until, **kwargs):
        goals.append((x, y))
        frame[0] = scene(character(4000), centre=2500)
        return until(frame[0])

    macro._walk_geometry = walk
    assert not macro.talk_to(1, 3000, 0)
    assert goals == [(3000, 0)]


def test_without_a_map_he_goes_to_where_he_last_saw_the_character():
    macro, walks = driver.Macro.__new__(driver.Macro), []
    macro.obs = lambda: scene(character(4000))
    macro._geometry_view = lambda _: (None, None)
    macro.seek_conversation = lambda x, y, **kwargs: walks.append((x, y))
    end = driver.time.monotonic() + 30
    assert macro.search_character(set(), {}, end, remembered=[(3000, 0), (1500, 0)]) is None
    assert walks == [(1500, 0)]
    macro.search_character(set(), {}, end)  # a fought room, nobody remembered
    assert walks == [(1500, 0)]


def test_a_search_that_ends_in_lava_leaves_it(monkeypatch):
    macro, frame, left = driver.Macro.__new__(driver.Macro), [scene()], []
    macro.obs = lambda: frame[0]
    macro._geometry_view = lambda _: (SimpleNamespace(geometry={}, anchors={10: (2200, 0)}, room_extent=None), None)
    monkeypatch.setattr(walkgraph, "load_trails", lambda: {})

    def walk(*args, **kwargs):
        frame[0] = {**frame[0], "hero": {"x": 500, "y": 0, "lava": True}}
        return False

    macro._walk_geometry = walk
    macro.leave_lava = lambda: left.append(getattr(macro, "_input_deadline", None))
    macro.search_character(set(), {}, driver.time.monotonic() + 30)
    assert len(left) == 1


def test_a_new_room_forgets_that_somebody_was_seen():
    memory = characters.Sightings()
    memory.observe(scene(character(917)))
    assert memory.seen
    memory.observe(scene(room="C_Combat06"))
    assert not memory.seen and not memory.places
