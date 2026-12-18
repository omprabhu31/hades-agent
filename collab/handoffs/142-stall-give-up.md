# 142 - Recover a stalled escape attempt

Status: DONE
Owner: Codex

## Goal

Keep a live batch running after an out-of-combat room stall if the agent can abandon the escape and return to the House through the game's menus.

## Context

The previous watchdog stopped the batch after 240 seconds without visible room progress. The Give Up confirmation returns to the title screen, so recovery also needs to open Play and reload the training save. The batch uses Profile 2 by default. The `--save-slot` option identifies the active training slot if it is 3 or 4.

## Scope

The runner records stalls, caps recovery at three attempts per batch, and resumes its existing House logic after a fresh observation confirms the return. The runner and quit command share the pause and confirmation sequence. Recovery uses macOS Vision to verify the menus and the selected card's House location. It stops on an unclear menu, timeout or STOP request. A stall in the House still stops the batch. The game and live088 were left untouched.

## Acceptance criteria

- Fake-game tests cover successful recovery and the next escape, the cap, a missing pause or confirmation, a failed return, a House stall, STOP and the Profile 1 exclusion.
- The full test suite runs at nice level 19 with `HADES_TEST_RUNTIME` pointing at the main checkout's runtime fixtures. Pyflakes and the diff whitespace check pass.
- Commit on `fix/142-stall-give-up` based on `7d4d7d5`.

## Report

- `HADES_TEST_RUNTIME=$HOME/projects/hades-agent/runtime nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q tests` passed with 2,012 tests and 23 skips in 59.11 seconds.
- The focused test run passed 37 tests after correcting the House fake to stay in the House. Pyflakes and `git diff --check` passed.
- Offline Vision checks against archived screenshots recognised Pause, Give Up confirmation, Play and the occupied Profile 2 card showing the House. The check rejected a card showing Tartarus.
- The updated `environment.yml` pins the Vision dependency. The screenshot checks used an isolated temporary installation. Update the `hades` environment before a live trial. Live menu timing, capture permissions and the return to play remain to be verified.

### Review fixes (Claude, taking over from Codex, 2026-12-18)

Built on Codex's uncommitted partial edits.

- P1 Profile 1: the slot picker no longer counts boxes from the left. Each card is identified by where Vision places its text, as fractions of the window width measured offline from `runtime/live076/080/086/089_slots.png` (3024 x 1964): `LOCATION:` at 0.253/0.408/0.564/0.719 (left-aligned), `(EMPTY SAVE SLOT)` at 0.282/0.438/0.594/0.750 (centred), cards 0.156 apart; tolerance 0.015, minimum gap 0.12 between boxes, exactly four boxes on the label row. It refuses unless each card's position holds exactly one box, the target holds `LOCATION`, and exactly one location reading under it says The House of Hades. Before Escape it records size and mtime of every `Profile1*` file (stat only); after the House frame, and on a load timeout, it fails if any changed or `activeProfile` is not the training slot (the message for a change starts `PROFILE 1 FILES CHANGED`). It also refuses before Escape if the training slot is not active.
- P2 back-out: on a failure after Escape, it presses Escape only on a recognised menu (confirmation, pause, slot screen), at most three times in 8 s, and names where it left the game: "closed the menus and resumed the run" (fresh run frame; quit_game and `runtime/live_stop.sh` can finish), "left at the title screen (finish with quit_game --from-menu)" (live_stop.sh cannot finish from there: it needs the manual `--from-menu`), or "could not reach a quit-ready screen ... check the screen by hand" for an unreadable screen, which gets no Escape since it could be a loading save.
- P2: `agent/learn/live.py` passes `--save-slot`.
- Timeouts: per stage, 12 s for each menu read, 25 s for the save load, 8 s for the back-out. One fresh Python + Vision scan of a slot capture took 0.54-0.64 s at nice 19.
- Scans: a failed capture or malformed JSON is retried until the stage deadline and quoted in the error; the runner also catches `ValueError`. The runner logs a `stall_recovery` row in `stalls` with outcome `returned_to_house`, `failed` or `stopped` and the error.
- Tests (`tests/test_stall_recovery.py`): a fake screen state machine covers success, unreadable pause/confirmation/title, a confirmation without OK (backs out to play), a slot screen without the House (backs out to the title), STOP during the load, a malformed scan, a Profile 1 mtime change and Profile 1 made active; the picker refuses an inserted left label with a missed card (the review's scenario, with Profile 1 in the House), an inserted label, a duplicated label, a label between cards, a missing card, a Tartarus card, two readings, shifted cards; it reads the real `live089_slots.png` with Vision (slot 2 only); `run_live` passes its slot.
- `HADES_TEST_RUNTIME=$HOME/projects/hades-agent/runtime nice -n 19 /opt/miniconda3/envs/hades/bin/python -m pytest -q tests`: 2,062 passed, 23 skipped in 59.60 s. Pyflakes on `scripts agent` clean; `git diff --check` clean. Game not touched.
- Open: STOP during recovery still raises at once and may leave a menu open (input after STOP would break its meaning); a fully unreadable pause menu (e.g. no screen-capture permission) is left paused. Card positions assume the 3024 x 1964 window; any other size makes recovery refuse (fail closed). Live behaviour remains unverified.

### Follow-up on the merged code

The branch was advanced to `origin/main` at `c72919f`, which already includes the original review fixes. During failure recovery the runner now sends Escape once per recognised screen and waits for a screen change. If the load times out and the profile check still passes, it can also close a verified slot selector left open by a missed click. Added fake cases for both failures. The focused recovery and quit tests passed with 50 tests. Pyflakes on `scripts agent` passed.

The final full suite under nice level 19 passed with 2,066 tests and 23 skips in 86.35 seconds. No live verification was performed.
