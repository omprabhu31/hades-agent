# 382: A macOS prompt over the game pauses the run
Status: IN REVIEW
Owner: Claude lead
## Goal
A macOS prompt that takes the keyboard while Hades stays in front pauses the run like any other interruption, and the agent never sends a key while it is open.
## Context
- live140, 30 December, B_Boss01 at depth 24: "Allow accessory to connect? Do you want to connect iPhone to this Mac?" opened over the game. The window belonged to `UserNotificationCenter`, layer 8; the frontmost application was still Hades. The focus check (`QuartzBackend.window_bounds`) therefore saw nothing wrong.
- `runs/*live140/inputs.jsonl`: re-syncs at 17:41:03, 17:41:20 and 17:41:27 UTC, a refocus at 17:41:33, `input_lost` at 17:41:36. Zagreus died with nobody steering, the session ended about 25 minutes early, and `scripts/quit_game.py` could not open the pause menu until the user had answered the prompt.
- When exactly the prompt opened is not logged. It was still open at 17:42:46.
- The worse risk: a key meant for the game could have answered the prompt. It is a trust decision and only the user's.
- Standing instruction in `AGENTS.md` (4 December): pop-ups must not end a run.
## Scope
`agent/input/quartz.py`, `scripts/run_agent.py`, `tests/test_interruption_pause.py`. Policy and mod untouched.
## Change
- `open_system_prompt()`: the owner of a visible window of `UserNotificationCenter`, `SecurityAgent` or `CoreServicesUIAgent`, or None.
- `window_bounds()` raises `SystemPromptOpen` (an `InputOverride`) while one is open. It looks at most every 0.1 s and remembers only a clear look. One look took 0.42 ms (median of 20, with live141 running).
- `InterruptionPause.wait`: no refocus and no key before the prompt is gone; then the usual 20 s of quiet.
## Limits
- A key sent in the 0.1 s before the prompt is noticed can still reach it.
- Unanswered for the whole pause budget (30 minutes), the run ends as before, and the game stays open until a person answers.
- Only the first of the three owners has been seen live; the other two are from general knowledge of macOS.
## Acceptance
Unit tests; full suite; with no game running, a real alert drawn by `UserNotificationCenter` is recognised. No live mark: such prompts are rare; note any `interrupted` row with "macOS prompt" in a session.
## Report
114 tests pass in `tests/test_interruption_pause.py` and `tests/test_input_controller.py` (five new cases). Full suite and real alert: open.
