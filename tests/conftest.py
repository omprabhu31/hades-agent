"""Shared fixtures."""
import pytest

from agent.env import camera_view


@pytest.fixture
def open_view(monkeypatch):
    """Let every attack cue through the camera filter (handoff 162).

    For tests of a reflex's geometry that place, or were recorded with, the
    attacker beyond the cue box. In play such a cue is withheld: what the
    policy then does is covered by test_cue_view.py."""
    monkeypatch.setattr(camera_view, "cue_in_view", lambda hero, point: True)
