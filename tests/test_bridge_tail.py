import json

import pytest

from agent.bridge.tail import PAUSE_SPEED, LogTailBridge


def bridge_with(tmp_path, speeds):
    path = tmp_path / "x.jsonl"
    path.write_text("".join(json.dumps({"t": float(i), "k": "obs", "f": i, "d": {"obs": {}, "speed": speed}}) + "\n"
                            for i, speed in enumerate(speeds)))
    bridge = LogTailBridge(path)
    bridge.sent = []
    bridge.command = lambda cmd, timeout=10.0, **fields: bridge.sent.append((cmd, fields))
    return bridge


@pytest.mark.parametrize("speed, sent", [(PAUSE_SPEED, [("speed", {"value": 1.0})]), (0.1, []), (1.0, []), (4.0, [])])
def test_a_game_left_nearly_still_is_woken(tmp_path, speed, sent):
    """An agent killed during its pause cannot restore the speed itself (handoff 431)."""
    bridge = bridge_with(tmp_path, [1.0, speed])
    bridge.wake()
    assert bridge.sent == sent


def test_waking_is_best_effort(tmp_path, capsys):
    bridge = bridge_with(tmp_path, [1.0, PAUSE_SPEED])

    def command(*args, **fields):
        raise TimeoutError("no ack")

    bridge.command = command
    bridge.wake()
    assert "no ack" in capsys.readouterr().out


def test_the_frames_of_an_interruption_are_known(tmp_path):
    bridge = bridge_with(tmp_path, [1.0, 1.0, PAUSE_SPEED, PAUSE_SPEED, PAUSE_SPEED, 0.1, 1.0])
    assert bridge.still_frames(0, 6) == 3
    assert bridge.still_frames(2, 3) == 1
    assert bridge.still_frames(4, 6) == 0
