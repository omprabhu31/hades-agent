from types import SimpleNamespace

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
    macro.obs = lambda: scene(character(-3000))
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
        return True

    macro._walk_geometry = walk
    visited = set()
    assert macro.search_character(visited, 13) == (900, 0)
    macro.obs = lambda: scene(character(3000))
    assert macro.search_character(visited, 30) == (1900, 0)
    assert calls == [((900, 0), 13), ((1900, 0), 17)]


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
