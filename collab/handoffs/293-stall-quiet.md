# 293: A short pause after a stall, on an overloaded Mac too
Status: IN REVIEW
Owner: Claude (lead)
## Goal
After a stall of the observation stream that nobody caused, the agent goes on after 1 s of quiet (254), also when the Mac is overloaded. Today it often waits the 20 s meant for a person at the Mac, while the game creeps on at a tenth of its speed.
## Context
- live121, A_Combat15: the agent's process stood still for 29 s while offline work ran on the Mac, then paused for 23.3 s. HP went from 126 to 21 or less in the stall and from 39 to 10 in the pause, all to a Brimstone's beam. Pauses after stalls: 23.1 s (live114, before 254), 31.1 s (live120), 23.3, 15.0 and 23.0 s (live121).
- Of the four since 254, three are longer than 20 s, so the agent must have believed that someone was at the Mac. The log did not say why, so which sign it was is not known.
- A fault that gives this sign: `own_input`, the time of the agent's own last input, was the clock minus the idle time, read in that order. If the process is held up for more than 0.02 s between the two readings, the agent's own key release later looks newer than that, and so a person's. The same if the release counts as input only after the 0.05 s allowed for it.
## Changes
- `scripts/run_agent.py`: the idle time is read before the clock for `own_input` (and after it for the check, as before), so a delay errs the other way. If a key was down, the agent waits up to 1 s (`RELEASE_SEEN_S`) until its release counts as input. The `resumed` event in `inputs.jsonl` says why the full quiet was asked for (`disturbed`: null, "override", "input", "focus" or the controller's message).
- `agent/input/controller.py`: `Controller.holding`.
- `tests/test_interruption_pause.py`: six tests; five fail without the change.
## What it cannot do
- It does not stop the stalls. Those come from load: while a game runs, offline work is now kept to one light process.
- A person's tap in the first second after a stall can be taken for the agent's own release if that has not counted yet. One who goes on using the Mac is still seen.
## Live check
Any stall with nobody at the Mac: `disturbed` null and a pause of a few seconds. If a sign is logged, it names the next fault.
