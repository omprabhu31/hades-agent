# 382: A macOS prompt over the game pauses the run
Status: DONE, reviewed by a fresh Codex session and a fresh Claude session (merge after fixes, taken except as noted)
Owner: Claude lead
## Goal
A macOS prompt that takes the keyboard while Hades stays in front pauses the run like any other interruption, and the agent never knowingly presses a key while it is open.
## Context
- live140, 30 December, B_Boss01 at depth 24: "Allow accessory to connect? Do you want to connect iPhone to this Mac?" opened over the game. The window belonged to `UserNotificationCenter`, layer 8; the frontmost application was still Hades. The focus check (`QuartzBackend.window_bounds`) therefore saw nothing wrong.
- `runs/*live140/inputs.jsonl`: re-syncs at 17:41:03 and 17:41:20 UTC (each followed by `recovered`, so weak evidence), the lasting loss found at 17:41:27, a refocus at 17:41:33, `input_lost` at 17:41:36. Zagreus died with nobody steering, the session ended about 25 minutes early, and `scripts/quit_game.py` could not open the pause menu until the user had answered the prompt.
- When exactly the prompt opened is not logged. It was still open at 17:42:46.
- The worse risk: a key meant for the game could have answered the prompt. It is a trust decision and only the user's.
- Standing instruction in `AGENTS.md` (4 December): pop-ups must not end a run.
## Scope
`agent/input/quartz.py`, `scripts/run_agent.py`, `tests/test_interruption_pause.py`. Policy and mod untouched.
## Change
- `open_system_prompt()`: the owner of a visible window of `UserNotificationCenter`, `SecurityAgent` or `CoreServicesUIAgent`, or None.
- `window_bounds()` raises `SystemPromptOpen` (an `InputOverride`) while one is open. It looks at most every 0.1 s and remembers only a clear look. Every press (key or button down) takes a fresh look first. `focus_game` never activates Hades under a prompt. One look took 0.42 ms (median of 20, with live141 running).
- `InterruptionPause.wait`: no refocus and no key before the prompt is gone; then on with the usual rule of 20 s without input on the Mac. A `system_prompt` row names the owner.
- `quit_game.py` says that the prompt needs an answer and that it must be run again.
## Limits
- A prompt that opens between the look and the press, well under a millisecond, can still get that key.
- Releases still go out when a prompt is found (Codex asked to hold them back): alone they press nothing, a key left down for the whole Mac would be worse, and the re-sync after the pause frees the keys in the game.
- A prompt during the few seconds in which a stalled run is given up (`give_up_run`) still ends the session, as every other interruption there does.
- Unanswered for the whole pause budget (30 minutes), the run ends as before, and the game stays open until a person answers.
- Only the first of the three owners has been seen live; the other two are from general knowledge of macOS.
## Acceptance
Unit tests; full suite; with no game running, a real alert drawn by `UserNotificationCenter` is recognised. No live mark: such prompts are rare; note any `interrupted` row with "macOS prompt" in a session.
## Report
117 tests pass in `tests/test_interruption_pause.py` and `tests/test_input_controller.py` (eight new cases). The changes after the reviews are the lead's, tested, not reviewed again. Full suite and real alert: open.
