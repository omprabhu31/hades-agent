# 251: at rest, judged on every frame that arrived
Status: DONE (merged; live check open)
Owner: Claude (lead)
## Finding (answers 238)
With 238's times in live114's log (up to 16:55 UTC): thinking takes 4 ms a decision in Asphodel, not the 0.3 to 1 s of the long stands. Of the 97 s in steps over 0.3 s there, 61 s are the last step's wait for its frames and 20 s this step's wait, nearly all of it `_await_bank_pose` after the short pulse beside lava.
That wait ends when two frames in a row show the same pose, 0.12 s or more after the key went up. In 49 of 66 waits over 0.35 s the recorded frames showed that at least 0.15 s before it ended (`runtime/analysis/249/settle.py`): the frames came on time, 50 to 67 ms apart, with no pause and no menu.
What is left is that the loop does not see every frame. This is inferred, not measured. Then "two frames in a row" rarely holds, and with a look every third frame the gap passes 0.12 s, which counts as a pause of the reader and starts the 0.12 s anew.
## The change (`agent/env/combat.py`, `_await_bank_pose`)
The rule is unchanged. The reader keeps its last 64 messages (`recent_observations`), so each look first judges the frames that arrived since the last one, in the order they came and with their own times, and then the latest. The wait can end only on the latest frame. The certificate of an earlier rest is used again only if he had that pose in every frame since.
## Checks
`tests/test_env_combat.py`: `test_rest_is_judged_on_every_frame_also_those_the_loop_missed` (six cases, four of which fail on the old code) and five more for the certificate, frame numbers that start again and another room among the missed frames. A loop that looks every second or third frame ends at its first look at the rest that one that sees all finds; a burst of old frames after a pause of the reader starts the wait anew; out and back between two looks is no rest.
## Reviews
- Antigravity and Codex both reviewed a first version, which accepted the same pose in frames up to four apart and a longer gap. Both proved it unsafe (a burst after a pause; a movement out and back between two looks), so it was dropped for this one.
- Both then reviewed this version. Antigravity: merge; no earlier end than the every-frame rule in 3,500 random runs without a certificate. Codex: merge after fixes. Both found the same three gaps, fixed by the lead and tested: the certificate of rest was used without looking at the frames in between (so before this change too), numbers that start again were filtered out, and another room among the missed frames was not noticed.
## Live check
In Asphodel under 40 s a session in steps over 0.3 s (`runtime/analysis/249/spent.py LIVE`; 97 s in live114's first 45 minutes) and no more lava entries a minute than 226's limit. If the time does not fall, the inference is wrong: log the frames the loop sees.
