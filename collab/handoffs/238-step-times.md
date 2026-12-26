# 238: where the time between two decisions goes
Status: IN PROGRESS (logging only; the answer needs live114)
Owner: Claude (lead)
## Finding
In Asphodel he often stands for 0.3 to 1 s after a step, long after he has come to rest: 97, 114, 94 and 129 s in live113 (half of it), live110, live112 and live111, 10 to 20% of the fighting time there. Of the stands over 0.3 s, 64 of 70 s (live113) and 40 of 72 s (live110) were in B_Combat05, where the Spreaders fire at him meanwhile.
- The policy's own computing explains little of it: replayed on a busy machine, all 1,476 decisions of live113's B_Combat05 take 10 s together, the longest under 0.2 s.
- The tap itself and its rest take 0.2 s, frames arrive every 0.05 to 0.07 s.
- The logs do not say whether the rest is thinking (slower live than in a replay: the recorder, the reader and the log share the process) or the wait for a settled pose (`_await_bank_pose`).
Scripts: `runtime/analysis/235/` (`slow.py`, `slow2.py`, `taps.py`, `tail.py`, `tail2.py`).
## The change
Each logged action has `spent`: seconds from the end of the last step to this one (thinking), from there to the keys, and the last step's wait for its frames. Nothing else changes.
- Suite in three parts: 1,372 passed; 1,464 passed, 10 skipped, 1 xfailed; 1,412 passed; pyflakes clean.
