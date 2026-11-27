from agent.macro.driver import Macro


def make_macro(results):
    macro = Macro.__new__(Macro)  # no controller or bridge needed for this logic
    calls = []

    def walk_to(x, y, radius=90.0, timeout=10.0, until=None):
        calls.append((round(x), round(y), radius))
        return results.pop(0)

    macro.walk_to = walk_to
    macro.hero_xy = lambda: (0.0, 0.0)
    return macro, calls


def test_direct_walk_needs_no_detour():
    macro, calls = make_macro([True])
    assert macro.walk_with_detours(1000, 0)
    assert calls == [(1000, 0, 110.0)]


def test_stalled_walk_tries_a_flanking_waypoint_then_the_target():
    # direct fails, first waypoint walk, target fails, second waypoint, target succeeds
    macro, calls = make_macro([False, False, False, False, True])
    assert macro.walk_with_detours(1000, 0)
    assert calls[0] == (1000, 0, 110.0)
    assert calls[1][2] == 100 and calls[1][0] == 500 and calls[1][1] != 0  # beside the midpoint
    assert calls[-1] == (1000, 0, 110.0)


def test_gives_up_after_all_waypoints():
    macro, calls = make_macro([False] * 9)
    assert not macro.walk_with_detours(1000, 0)
    assert len(calls) == 9
