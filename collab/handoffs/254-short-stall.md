# 254: a short pause after a stall that nobody caused
Status: DONE (reviewed by Grok and Antigravity; the last fixes tested, not re-reviewed; live check open)
Owner: Claude (lead)

## Finding
live114, B_Combat03, 17:20 UTC. From 17:19:58 the agent's own process ran slowly (a decision took 0.4 s instead of 0.01 s) and from 17:20:03.8 it did nothing for 3.8 s, with "down" held. He walked 1,150 units and into lava. The game and the mod were fine: the bridge's own log has a frame every 0.05 to 0.07 s throughout. When the agent woke, its newest frame was 1.6 s old, so it took the stream for stalled and paused as after a phone call: speed 0.1 until the Mac had been left alone for 20 s. He stood in the lava for those 23 s (2.4 s of game time) and lost 31 health.

Such a stall came once each in live093, live100, live102, live104, live110 and live114. The likely cause is load: in live114 three subagents and tests ran beside the game. Not proven.

## Change
`scripts/run_agent.py`, `InterruptionPause.wait`: after a stall the quiet time asked for is 1 s instead of 20 s, as long as the cursor is where the agent left it, the Hades window is in front and no key or button has been used since the agent let go of its own (it sends nothing while it waits, so newer input is a person's; the time of the last input is compared with that of its own releases; found missing by both reviews). Hades refusing to come to the front counts too. If any of these fails once during the pause, or for any other interruption (a call, a moved mouse), it is 20 s as before. New frames are needed in both cases, and a STOP file still ends the run at once.

## Not changed
The key held while the agent's process stands still. A thread of the same process would stand still with it.

## Live check
The next stall: `resumed` in `inputs.jsonl` within 5 s of the first new frame, and no input sent while someone uses the Mac.
