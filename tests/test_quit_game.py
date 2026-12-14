"""quit_game gives up an escape attempt only when the bridge shows one."""
from scripts.quit_game import _in_run


def test_in_run_needs_an_observation():
    assert _in_run(None) is None
    assert _in_run({}) is None


def test_house_is_never_given_up():
    assert _in_run({"house": {"map": "DeathArea"}, "inRun": True}) is False


def test_escape_attempt_is_given_up():
    assert _in_run({"inRun": True, "room": {"name": "A_Combat11"}}) is True
    assert _in_run({"inRun": False, "room": {"name": "A_Combat11"}}) is False
