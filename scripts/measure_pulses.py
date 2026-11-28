"""Live measurement (STATUS task 034): how far one short key pulse moves the hero.

walk_to's trap safety depends on how the game turns a short key press into
movement: whether a pulse shorter than a frame registers at all, and how many
game updates a pulse touches once the controller's own delays (press and
release checks, sleep overshoot) are included. Offline models disagree, so this
measures it. Each pulse is sent the way walk_to sends a confirmed step
(Controller.apply with a movement, sleep, Controller.apply with none), from
rest, and the displacement is read from bridge frames after he has settled.
Left and right alternate so he stays put.

Run with the hero standing on open floor (the House courtyard by the spawn
point, or a cleared room) and nothing else driving the game:

    python -m scripts.measure_pulses [--repeats 20]

Writes runtime/analysis/pulses-<stamp>.json and restores speed 1.0 (rule 6).
"""
import argparse
import json
import math
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

from agent.bridge import running_game_pids, send_command
from agent.input import Action, Controller
from agent.input.timing import wait
from agent.input.quartz import QuartzBackend, focus_game

LOG = Path("runtime/logs/unset.jsonl")  # set in main() from runtime/logs/CURRENT
PULSES = (0.004, 0.008, 0.0117, 0.0167, 0.025, 0.05, 0.1)
SPEEDS = (1.0, 3.0)


def last_obs():
    with open(LOG, "rb") as f:
        f.seek(0, 2)
        f.seek(max(0, f.tell() - 200_000))
        lines = f.read().decode(errors="replace").splitlines()[1:]
    for line in reversed(lines):
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if m.get("k") == "obs":
            return m
    return None


def hero_at_rest(timeout=3.0):
    return _require(_hero_at_rest(timeout))


def _require(here):
    if here is None:
        raise RuntimeError("No hero position in the bridge log: is the game running with the mod?")
    return here


def _hero_at_rest(timeout=3.0):
    """Hero position once two frames 0.15 s apart agree to within 1 unit."""
    t0 = time.time()
    prev = None
    while time.time() - t0 < timeout:
        m = last_obs()
        h = ((m or {}).get("d", {}).get("obs") or {}).get("hero") or {}
        if h.get("x") is not None:
            here = (h["x"], h["y"])
            if prev is not None and math.dist(here, prev) < 1.0:
                return here
            prev = here
        time.sleep(0.15)
    return prev


def wait_ack(seq, timeout=5.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        with open(LOG, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 100_000))
            for line in f.read().decode(errors="replace").splitlines()[1:]:
                try:
                    m = json.loads(line)
                except ValueError:
                    continue
                if m.get("k") == "ack" and m["d"].get("seq") == seq:
                    return m["d"]
        time.sleep(0.1)
    return None


def main() -> int:
    global LOG
    LOG = Path("runtime/logs") / (Path("runtime/logs/CURRENT").read_text().strip() + ".jsonl")
    p = argparse.ArgumentParser()
    p.add_argument("--repeats", type=int, default=20)
    p.add_argument("--diagonal", action="store_true",
                   help="pulse up_right/down_left instead of right/left (two keys per press, review)")
    p.add_argument("--approach", default=None, help="direction to walk first, at 1x, onto open floor")
    p.add_argument("--approach-s", type=float, default=0.5)
    a = p.parse_args()
    if len(running_game_pids()) != 1:
        print("Exactly one Hades instance must be running (rule 7)")
        return 2
    wid, _ = focus_game()
    time.sleep(0.3)
    rows = []
    try:
        with Controller(QuartzBackend(wid)) as c:
            if a.approach:
                c.apply(Action(movement=a.approach))
                wait(a.approach_s)  # a key is held: spin (agent.input.timing)
                c.apply(Action())
                print("approached to", hero_at_rest(), flush=True)
            for speed in SPEEDS:
                print("speed", speed, "ack", wait_ack(send_command("speed", value=speed)), flush=True)
                # Reference: full walking speed from short holds (0.3 s of
                # real time at 1x, 0.1 s at 3x: about 160 units either way).
                hold = 0.3 / speed
                pair = ("up_right", "down_left") if a.diagonal else ("right", "left")
                for direction in pair:
                    p0 = hero_at_rest()
                    c.apply(Action(movement=direction))
                    wait(hold)
                    c.apply(Action())
                    p1 = hero_at_rest()
                    rows.append({"speed": speed, "kind": "hold", "seconds": hold, "direction": direction,
                                 "moved": round(math.dist(p0, p1), 1)})
                for pulse in PULSES:
                    for i in range(a.repeats):
                        direction = pair[i % 2]
                        start = hero_at_rest()
                        t0 = time.perf_counter()
                        c.apply(Action(movement=direction))
                        sent = time.perf_counter()
                        wait(pulse)
                        before_up = time.perf_counter()
                        c.apply(Action())
                        released = time.perf_counter()
                        end = hero_at_rest()
                        rows.append({"speed": speed, "kind": "pulse", "seconds": pulse, "direction": direction,
                                     "moved": round(math.dist(start, end), 1),
                                     "dx": round(end[0] - start[0], 1), "dy": round(end[1] - start[1], 1),
                                     "press_call_ms": round((sent - t0) * 1000, 2),
                                     "held_ms": round((before_up - sent) * 1000, 2),
                                     "release_call_ms": round((released - before_up) * 1000, 2),
                                     "key_down_to_up_ms": round((released - t0) * 1000, 2)})
                    moved = [r["moved"] for r in rows if r["kind"] == "pulse" and r["speed"] == speed
                             and r["seconds"] == pulse]
                    print(f"speed {speed} pulse {pulse * 1000:.1f} ms: moved min {min(moved)} median "
                          f"{statistics.median(moved)} max {max(moved)}; zero {sum(m < 1 for m in moved)}"
                          f"/{len(moved)}", flush=True)
    finally:
        print("restore speed 1.0 ack", wait_ack(send_command("speed", value=1.0)), flush=True)
        out = Path("runtime/analysis") / f"pulses-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"log": str(LOG), "rows": rows}, indent=1))
        print("wrote", out, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
