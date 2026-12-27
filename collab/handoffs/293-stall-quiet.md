# 293: A short pause after a stall, on an overloaded Mac too
Status: DONE
Owner: Claude (lead)
## Goal
After a stall of the observation stream that nobody caused, the agent goes on after 1 s of quiet (254), also when the Mac is overloaded. Today it often waits the 20 s meant for a person at the Mac, while the game creeps on at a tenth of its speed.
## Context
- live121, A_Combat15: the agent's process stood still for 29 s while offline work ran on the Mac, then paused for 23.3 s. HP went from 126 to 21 or less in the stall and from 39 to 10 in the pause, all to a Brimstone's beam. Pauses after stalls: 23.1 s (live114, before 254), 31.1 s (live120), 23.3, 15.0 and 23.0 s (live121).
- Of the four since 254, three are longer than 20 s, so the agent must have believed that someone was at the Mac. The log did not say why, so which sign it was is not known.
- A fault that gives this sign: `own_input`, the time of the agent's own last input, was the clock minus the idle time, read in that order. If the process is held up for more than 0.02 s between the two readings, the agent's own key release later looks newer than that, and so a person's. The same if the release counts as input only after the 0.05 s allowed for it.
## Changes
- `agent/input/controller.py`: `Controller.last_input_at`, stamped after every key, button and cursor move that it sends.
- `scripts/run_agent.py`: after a stall, input is a person's when it is newer than that stamp plus 2 s (`OWN_INPUT_S`, a guess: how late input counts on an overloaded Mac has not been measured), wherever the stamp comes from: the release at the start of the pause, one made before it, or a resync cut short. The clock is read before the idle time, so a delay between the two only makes input look older. Nothing waits before the game is slowed down any more (0.05 s before). `inputs.jsonl` says why the full quiet was asked for (`disturbed` in `resumed` and `pause_stopped`: null, "override", "input", "focus" or the controller's message).
- `tests/test_interruption_pause.py`: fourteen cases more.
## What it cannot do
- It does not stop the stalls. Those come from load: while a game runs, offline work is now kept to one light process.
- A person's tap within 2 s of the agent's last input is taken for the agent's own. One who goes on using the Mac, moves the mouse away or covers the game is still seen. New: a tap during the stall itself, before the pause begins, now counts as a person's.
## Live check
Any stall with nobody at the Mac: `disturbed` null and a pause of a few seconds. If a sign is logged, it names the next fault.
## Reviews
**Antigravity (`ebc42942`, the first version, which waited for the release to count): merge after fixes.** The wait was skipped when a caller had already released the keys, it held up the slowdown and a STOP by up to 1 s, and a resync cut short looked like a person: all three gone with the stamp. Also taken: `is None` instead of truth, `disturbed` in `pause_stopped`, tests for these cases.
**Grok (`ebc42942`): merge after fixes.** The same two delays, and: with the stream still down, a release that counts after the wait's 1 s still gave the 20 s pause. The allowance is 2 s now, and a test has the release count at 1.6 s with the stream down for 3.
**Grok, second look at the new form: merge after fixes.** Every live input goes through the controller and is stamped. Left as they are: before the agent's first input of a run there is no stamp, so a person who typed during a stall and stopped before the pause is missed then; and the 2 s are unmeasured (a release that counts at 2.1 s would still wait the full time).
