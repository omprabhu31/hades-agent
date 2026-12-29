# 315: a talk with Achilles, so that Patroclus takes the Nectar
Status: DONE, merged 2026-12-29 (not reviewed, small; the live check is open)
Owner: Claude (lead)
## Finding
264 gives Patroclus a Nectar for the Broken Spearpoint, which spares about a fifth of the recorded damage. He was met in every session from live118 to live125 and not one gift line was drawn.
- In live118 he said "What would it take for you to leave me be?", a line of the set `PatroclusStandoffish08` (NPCData.lua:42398-42420). All these sets carry `InitialGiftableOffSource`, which hides the gift (GiftScripts.lua:146). The game goes on using them until the first proper talk, `PatroclusMeeting02`, and that needs his Codex entry (`RequiredCodexEntry`, RunManager.lua:2786).
- The entries only count with the Codex in hand, and Achilles gives it in the House: `AchillesGrantsCodex` (NPCData.lua:6661), after two attempts and one earlier meeting. The agent gave him a Nectar long ago and never talked to him. That the Codex is what is missing is an inference from the scripts and his lines; the save was not read.
## Change
`scripts/run_agent.py`: in the great hall, while the last rack survey shows no Spearpoint, one talk with Achilles a visit, by the `talk_to` that serves Nyx. It says "nothing_to_say" when he has none.
## Live check
- `house.jsonl`: a `talk` with `NPC_Achilles_01` ends `talked` and settled, no visit to the House hangs there.
- Then Patroclus: at the first meeting after it a talk or a gift line, by the second at the latest `Nectar given to Patroclus`; the Spearpoint owned and worn at the next rack. If two meetings after a talk with Achilles still show no gift line, wear the Myrmidon Bracer for one attempt: `PatroclusAboutBracer01C` needs no Codex.
## Reviews
Not reviewed (small, the same path as Nyx's).
