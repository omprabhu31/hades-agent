# 406: Nectar for those he meets in a run
Status: IN PROGRESS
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
