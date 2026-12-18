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
