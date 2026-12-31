# 406: Nectar for those he meets in a run
Status: DONE (live check open)
Owner: Codex (implementation), Claude (lead)
## Goal
In an escape attempt the agent gives one Nectar to each god and each character who will take it, as a player does, without costing it the boon, the talk, the heal or the attempt. This is Stage B of `docs/plan.md` ("character conversations and gifting until relationships max out").
## Context
- He holds about 186 Nectar (`house.jsonl`, `nectar_before`) and owns five keepsakes. In the House he gives one Nectar a visit (393). In a run only Patroclus gets one, and only while the Spearpoint is missing (264): `talk_to(gift=True)` in `agent/macro/driver.py`, `PATROCLUS_ROOM` in `scripts/run_agent.py`, `giftPrompt` in `mod/AgentBridge.lua`. Read handoffs 264, 393 and 377.
- Game scripts (`Content/Scripts`): `AttemptGift` and `CanReceiveGift` (GiftScripts.lua:28-160): one gift a character a run (`GiftRecord`), none before the first meeting, some lines forbid it for the visit (`GiftableOffSource`). The prompt's gift line: UIScripts.lua:2072-2160. Gods take theirs at their boon, before it is opened. Read how the boon behaves after a gift (its lines, whether it opens by itself, the keepsake's banner, about 5 s after the dialogue at Patroclus) and write what you find with file and line.
- Interruptions, STOP, stalls and clips as in 405: time spent on a gift must not count as a stall, and a missed gift falls back to the ordinary way.
## Hard rules
- **Visible information only.** The offer is known only from the prompt that is drawn (its text and amount), as `giftPrompt` does now. Never gift levels, `GiftRecord`, `CanReceiveGift`, whether a character would accept, or what a gift will bring. An unlabelled character stays unlabelled. If a gift line cannot be told from the drawn text, there is no gift.
- Only offers of exactly one Nectar (`GiftPoints`), never Ambrosia. Keep 20 Nectar in reserve when the count is on the HUD.
- The mod stays read-only; new globals in `SaveIgnores`. New `obs` keys must not change the policy's encoder.
- One press a prompt, never a second, whatever is seen. The talk, the choice, the boon and the pick-up go on after it as before.
- Never touch the game, the saves or the installed mod. All offline.
## Wanted
1. Gods: with the reward's prompt drawn, out of combat, and a Nectar offer on it: press the gift, wait for the answer and the banner to end, then pick the boon up as before. Its own time limit. Not in a shop, not while anything hurts him, not in the timed or poisoned rooms of the Styx.
2. Sisyphus and Eurydice (and Patroclus after the Spearpoint is owned, if the offer is drawn): the gift first, then the talk and their offer, as for Patroclus now. His rule for the Spearpoint stays as it is.
3. A switch `--no-run-gifts`, default on. Rows in `gifts.jsonl`: room, target as drawn or the kind of boon, offer seen, pressed, whether an answer opened, seconds, what came after (the boon taken, the talk opened).
4. Tests with a fake bridge: offer drawn or not, two Nectar, Ambrosia, the reserve, a key that is lost, an answer that never opens, STOP and an interruption in the middle, combat starting, the boon still taken afterwards, no second press after a restart of the loop; mod tests for the rows, and that no hidden field is exported.
## Scope
`mod/AgentBridge.lua`, `agent/macro/`, `scripts/run_agent.py`, tests, this handoff's Report. Not `agent/policy/`, not STATUS, LOG, README, AGENTS.
## Acceptance
Focused tests and pyflakes clean. State what only a live session can show, and what to look at there first.
## Report

- Added one optional gift before using a god's boon orb (including Chaos) or talking in the three story rooms. The gift key is latched once per target and visit before key-down. The rack survey still gates the attempt for Patroclus, and while the Spearpoint is missing he still gets at most one attempt per session. A known Spearpoint allows another visit's drawn offer. The House uses its existing rules.
- The bridge takes the currency and amount from the active prompt's rendered text box. It exports the HUD Nectar balance only while drawn and keeps unnamed characters anonymous. The gift offer rejects Ambrosia and amounts other than one, and preserves 20 Nectar when the balance is visible. The macro skips shops, Styx and the surface, combat, recent damage and visible danger. The bridge adds no global table and the combat encoder is untouched.
- The gift owns a 30-second window outside the room stall clock, with an earlier fallback when no answer opens. After the answer it waits for a drawn keepsake banner to disappear, allowing a short window for that banner to begin. An interruption pauses the window, and STOP, a room change or renewed danger takes control back. A missed gift leaves the normal talk or pickup path available. `--no-run-gifts` disables the detour. `gifts.jsonl` records the target id, boon kind where applicable, offer, press, answer, elapsed time, outcome and follow-up. A boon counts as taken after a choice and the menu's close.
- `UIScripts.lua:2008-2023,2120-2162,2214-2238` ties the text box to the active use target. `GiftScripts.lua:10-25,46-101,133-161` routes the shared gift control, spends the Nectar, plays the gift lines and restores the use prompt. Zeus's gift lines use `BoonInteractPresentation` (`LootData.lua:1633-1651`), which supplies the effect and wait (`RoomPresentation.lua:3525-3574`). The normal pickup separately destroys the orb and opens the choice menu (`Interactables.lua:752,774-836`). The gift path leaves the orb for that pickup.
- The gift animation waits 1.15 game seconds before the answer (`EventPresentation.lua:607-616`). For a first keepsake there is a further 1-second wait before the presentation (`GiftScripts.lua:88-99`). The presentation draws its title after 0.25 seconds, holds it for 3 seconds and allows 1 second for the exit and cleanup (`EventPresentation.lua:633-652`, `UIPresentation.lua:100-113,123-137,196-213`). That puts control back about 5.25 game seconds after the answer, consistent with the roughly 5.3 seconds in handoff 264. Later gifts can finish without this banner.
- Offline verification through the shared lock, with stdin closed. `-m pytest -q -p no:cacheprovider --tb=short tests/test_run_gifts.py tests/test_macro_walk_detours.py tests/test_blocking_pickups.py tests/test_story_room_recovery.py tests/test_fishing.py tests/test_preboss_shop.py tests/test_house_company.py tests/test_bridge_mod.py` passed all 717 tests. `-m pyflakes scripts agent` and `git diff --check` passed. The first broader pass caught a misplaced boon-menu read, an extra clock read in door timing and two story test doubles that needed the gift keyword. All four passed on rerun.
- First live check at normal speed: record a returning god that visibly offers one Nectar, preferably an unowned keepsake. Compare the clip and `gifts.jsonl` for one press, the answer, banner clearance and a selected boon before the exit. Then check a repeat gift without a banner and a story-room gift followed by the usual conversation, reward choice and heal where applicable. Check a first meeting or a missing offer for a direct pickup. Live confirmation is needed for the actual prompt template, title lifetime and input recovery. The game, saves and installed mod were left alone.

## Reviews
Codex and Claude (fresh sessions): both merge after fixes; neither found a way for a gift to cost him the attempt. Taken by the lead, tested, not re-reviewed:
- a scene that has changed by the gift's look (a menu, a dialogue, combat, another room) gets no press at all, where the ordinary press went on from the older look; an odd screen name or a banner that stays does not hold up the ordinary press;
- an offer counts only while a single prompt is drawn, as the gift key goes to the game's one use target;
- Hermes too (he is not `GodLoot`);
- the plain "Use" template draws no gift line, so nothing is read from it;
- no click on an answer over a banner or a boon menu;
- health lost in a fight no longer reads as a fresh hit at the orb after it;
- a frame older than 0.15 s is waited out before the talk goes ahead without the gift;
- tests of the runner's loop with the real `RunGifts` (gift, answer, boon, door; an interruption; the stall clock; one Nectar a session for Patroclus without the Spearpoint). Each of the four faults of Claude's review put back makes one fail (`runtime/analysis/406/mutate.py`).

Left: `runNectar` is the game's count while the HUD shows it, as for the House, not the drawn digits (only the reserve of 20 uses it). Changed from 264 for Patroclus: the attempt is spent before the key goes down, the reserve and the safety checks hold for him too, and his gift is in `gifts.jsonl`, no longer in `house.jsonl`.

Live check: every row of `gifts.jsonl` with its clip at first. `other_screen`, `no_answer` or `unsafe` in more than one of four, of at least eight pressed or offered: look at each. Switch off with `--no-run-gifts` if a gift costs a boon, a talk or over 30 s in a room.
