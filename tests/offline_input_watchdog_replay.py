"""Replay a bridge log excerpt with projected heuristic decisions.

Run from the repo root with PYTHONPATH=. and pass the bridge JSONL path.
Select the relevant visit by frame range when the same room appears twice.
"""

import argparse
import json

from agent.bridge import BridgeMessage
from agent.env.actions import decode_action
from agent.env.navigation import Navigator
from agent.input.watchdog import CombatInputWatchdog
from agent.policy import HeuristicPolicy, UnstickPolicy


class ReplayController:
    """Discard synthetic input. Log the watcher's expected recovery instead."""

    def apply(self, action):
        pass

    def release_all(self):
        pass

    def ensure_safe(self):
        pass


def replay(path, first, last):
    policy = UnstickPolicy(HeuristicPolicy())
    navigator = Navigator()
    watchdog = CombatInputWatchdog(ReplayController(), lambda: None, log_event)
    visit, decision_at = None, None
    with open(path, encoding="utf-8") as lines:
        for line in lines:
            row = json.loads(line)
            frame = row["f"]
            if frame < first or frame > last or row["k"] != "obs":
                continue
            message = BridgeMessage("obs", frame, row["d"], row["t"])
            obs = message.data["obs"]
            room = obs.get("room") or {}
            key = (room.get("name"), room.get("depth"))
            if not room.get("combat") or (obs.get("hero") or {}).get("dead"):
                visit = decision_at = None
                continue
            if key != visit:
                visit = key
                decision_at = frame
                policy.reset()
                navigator.reset()
                watchdog.reset()
                print(f"combat start {key} frame {frame}")
            if frame < decision_at:
                continue
            if frame != decision_at:
                raise ValueError(f"Missing observation at decision frame {decision_at}")
            if watchdog.check(message):
                return
            requested = policy.act(obs)
            applied = navigator.adjust(requested, obs, frame=frame, paused=policy.reflex_movement,
                                       approach_pulse=policy.approach_pulse)
            watchdog.send(decode_action(applied, (1920, 1080)), message)
            policy.note_applied_movement(applied[0])
            if applied[1] != requested[1]:
                policy.note_applied_button(applied[1])
            decision_at = frame + 2


def log_event(event, **fields):
    if event != "action":
        print(json.dumps({"event": event, **fields}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path")
    parser.add_argument("--first", type=int, required=True)
    parser.add_argument("--last", type=int, required=True)
    args = parser.parse_args()
    replay(args.path, args.first, args.last)
