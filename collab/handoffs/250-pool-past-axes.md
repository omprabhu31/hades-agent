# 250: to a cure pool past axes that hang still
Status: DONE (merged; live check open)
Owner: Claude (lead)
## Finding
live114's first attempt beat Theseus and Asterius and was the first to reach the Temple of Styx. It died in D_Combat02 (depth 44) and lost 133 HP there, about 125 of them to the poison of the Satyrs' darts: two doses of about 8 s, with a full cure pool 480 to 850 units away all the time. He never got to a pool.
- `trap_zones` gave every axe a circle of 160 for good. The twelve axes of D_Combat02 cut the room into pieces: the planner found no way to either pool, and beside a circle the trap guards turned him back and forth.
- Those axes hang still until somebody steps on their plate (`AxeTrapTrigger`; `EnemyData.lua`: the plate waits 0.2 s, the axe 0.3 s more). None swung in that room. Another kind has no plate and swings by itself, every 2.3 s (D_Mini03).
- In D_Mini03 the map lets him no nearer to the pool than 147; the plan asked for 120. The prompt shows from 170.
## The change
- `agent/macro/walkgraph.py`, `trap_zones`: no zone for an axe in a room with an armed plate while nobody stands at a plate and no plate or axe there shows a swing (`_axes_rest`; the bridge gives `firedAgo` for 2 s). The plates keep their zone, so he does not set the axes off himself. Only swings and enemies in the picture count, whoever asks: the navigator gets the bridge's rows, which have the others too.
- `agent/policy/heuristic.py`: the way to a pool ends within 120 of it, or else within 150. He goes only to pools he has had in the picture in this room. The way is planned anew, and pools given up are tried again, when the trap zones change.
## Checks
- Policy walking by itself from each start of the poison in live114 (`runtime/analysis/249/poolwalk.py`; enemies and shots as recorded): at a pool's prompt after 2.7 and 2.8 s in D_Combat02, before never within 8 s. The third start, in D_Mini03, still finds no way: the axe that swings by itself blocks the passage.
- `tests/test_resting_axes.py` (22 cases).
- `AxeTrap` rows occur in no room of live112 to live114 outside the Styx, so nothing else changes there.
## Reviews
Codex and Grok, both of the first version, both "merge after fixes". Fixed by the lead and tested:
- Codex: a plate somebody stands on counted as rest; pools he had not seen; a stale route and stale failures; a test without its map.
- Grok: a swing out of the picture told the navigator and the policy different things; 3 s of rest could not be observed when the bridge shows 2; the wider pool distance (1,100) was not needed for D_Combat02, so it is 900 again. Grok also checked in `RoomDataStyx.lua` that no room of the Styx mixes both kinds of axe.
- Codex again, of the version after those fixes: a swing whose cue cannot be read, at the edge of the picture, lost its sweep although a walk could end beside it (now every swing in the picture counts); a plate out of the picture told him whether it was pressed, and one without a place counted (both fixed). Not changed: that a plate stands in the room is taken from the map also when it is out of the picture, as the zones of all traps are; and an axe that comes into the picture in the middle of a swing counts for the navigator but not for the policy, whose cues go through `CueView`. It is drawn then, and the navigator is the more careful of the two.
## Not in this change
Crossing past an axe that swings by itself between two swings; its real blow is much smaller than a circle of 160 (points at 128 by 63). The press at the prompt during a fight (`use_interactable("curePool", approach=False)`) has not yet happened live.
## Live check
Of the doses of poison with a ready pool within 900 and a way to it: at least half end at a pool, and no more than one hit by an axe in ten rooms with a plate.
