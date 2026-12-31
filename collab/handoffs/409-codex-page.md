# 409: read a story character's page in the Codex, so that Patroclus takes the Nectar
Status: DONE, merged 2026-12-31 (live check open)
Owner: Claude (lead)
## Goal
Patroclus takes the Nectar and gives the Broken Spearpoint (264: about a fifth of the recorded damage falls inside its window). First use of the Codex (Stage B of `docs/plan.md`).
## Finding
- 315 (a talk with Achilles, so that the Codex is his) was not enough. Patroclus was met in 21 visits in live126 to live149 and once in live150 with Achilles talked to in most sessions, and still no gift line. In live150 he said "Begone from here, we've nothing to discuss.", one of the ten `PatroclusStandoffish` sets, which hide the gift (`InitialGiftableOffSource`, GiftScripts.lua:146).
- They end with `PatroclusMeeting02`, which needs his Codex entry (NPCData.lua:40276). The test, `HasCodexEntryBeenFound` (RunManager.lua:5657), also fails while the entry is marked `New`, and only `CodexOpenEntry` (CodexScripts.lua:630) takes that mark away: the page must have been READ. The agent has never opened the Codex.
- With nothing else open, C opens it (CodexScripts.lua:1089), out of a fight. It then selects the page of whoever is nearest within 600 units, if that page is unlocked (`SelectNearbyUnlockedEntry`, line 220), and shows it, which marks it read. His first entry unlocks at one talk (CodexData.lua:513, Interactables.lua:306).
- That the unread mark is what holds him back is an inference from the scripts; the save was not read.
## Change
- `agent/macro/codex_page.py` `read_page`: only in the open world, out of danger, with a drawn character within 450 units: C, wait for the `Codex` screen (2 s), 1.5 s on the page, then `close_blocking_screens` (Escape only on a newer frame that shows the book, so that it cannot open the pause menu).
- `scripts/run_agent.py`: in the three story rooms, once a visit, after an approach to the character and once a door is lit (one more look after "not_now", which presses nothing). After "not_closed", or two "not_opened" in a row, not again in the session. A book left open by an interruption is closed by the loop, and before a run is given up. `codex.jsonl`: room, depth, status. Off switch `--no-codex`.
- No change to the mod, no new input for the policy.
## Checked
- `runtime/analysis/409/when.py live149 live150`: in all five story visits the first look at which it may open is 2.2 s after the talk, with the character 48 to 69 units away and no reward on the floor.
- `tests/test_codex_page.py`, one test in `tests/test_stall_recovery.py`.
## Live check
- `codex.jsonl` says "shown" and the clip shows the right page and the book closed; each reading costs under 6 s.
- The visit to Patroclus after the first reading: a new talk or a gift line, by the second at the latest `Nectar given`, and the Spearpoint owned and worn at the next rack. If two visits after a reading still show no gift line: wear the Myrmidon Bracer for one attempt (`PatroclusAboutBracer01C` needs no Codex, 315).
- Switch off with `--no-codex` if the book ever stays open or a pause menu opens by it.
## Reviews
Both on `df06d226`, both "merge after fixes"; the lead's fixes are tested, not re-reviewed.
- **Codex** (GPT-6.2 Sol) and **Claude** (Opus 5.6), the same first finding: an override, a call or a failed closing left the book open, and the loop then pressed E until the room watchdog, whose way out does not work over an open book. Fixed: the loop answers an open Codex with `close_blocking_screens`, and `give_up_run` closes it first.
- Codex: the status claimed more than is known, as the nearest thing may be another: it is "shown" now, and the clip says whose page. The closing had only Escape: the book's own button takes turns with it. The fresh check now compares the visit too.
- Claude: one refused C no longer ends it for the session, "not_now" no longer spends the visit, and the conditions no test covered (six of sixteen removed one at a time) have tests where they matter.
- Both confirm the claim in the scripts: all ten standoffish sets hide the gift, `PatroclusMeeting02` ends them, and displaying the page takes the unread mark away. The save was not read, so it stays an inference until the live check.
