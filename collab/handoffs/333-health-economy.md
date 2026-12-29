# 333: what he does for his health between fights
Status: DONE, merged 2026-12-29 (first live in live131)
Owner: Antigravity (analysis), Claude (lead, change)
## Goal
He comes to the late bosses with more health and Death Defiances.
## Analysis (Antigravity; 16 sword sessions, live112 to live129 without live122 and live124; 50 attempts: 33 deaths, 3 wins, 14 cut short)
Correlations from few cases, no causes shown. Scripts and tables: `runtime/analysis/333/`.
- Theseus and Asterius: won 13 of 14 with two or more Death Defiances, 0 of 3 with fewer; 11 of 12 from half health up, 2 of 5 below. The Hydra: 24 of 24 with two or more, 10 of 15 with fewer.
- Obols left at death: median 211, mean 257 (SE 28), up to 840.
- Health a fight costs by region: Tartarus 9.6 (SE 0.9), Asphodel 44.4 (3.8), Elysium 78.9 (5.2). A shop costs none, and had food or a Heart in 20 of 28 visits at 80% health or less.
- Food, Hearts, fountains and story rooms: nothing affordable was missed that mattered.
- Shop doors passed by: 7 of 9 at 30 to 45% health with 50 to 199 Obols, 20 of 22 at 45 to 60% with 200 or more (11 in Elysium). 18 of the 27 were at depths 12, 22 and 34, where both doors lead to the quiet room before the boss: no fight is saved there (Claude's review).
- Wells: a Death Defiance (200 Obols) refused in 2 of 5 offers, food once at 115 of 225 health and no Death Defiance left, all for the Obols kept back for the next shop; one Well passed by with one Death Defiance and 204 Obols.
- Asphodel's boats, `B_Combat01`: a dry way to a poor reward won over a dash across the lava to a much better one in 5 exits. Two of them passed a shop at 35% and 30% health for Darkness and Gems; the attempts died six and two rooms later.
## Changes
1. `rules._reward_score`: a shop's door is worth 92 at 45% health or less with 50 Obols (before: 38 above 30%), and at 60% or less with 200 Obols in Asphodel and Elysium 76, or 72 (below a Heart and Hermes) at the exits to the room before the boss. Not in Tartarus, where a fight costs little.
2. `well.py`: a Death Defiance is bought at 200 Obols whenever the Well shows one spent, and the Well is visited for it with fewer than three pips. Food is bought without the reserve at 60% health or less, or with no pip left, and the Well is visited for it from 36 Obols.
3. `Macro._boat_route`: a boat 30 points better than the best one on dry ground is taken with a dash across the lava, never with a walk through it.
All of it reads the HUD, the open menus, the lit doors and the room's map.
## Live check
- Shops entered through the new scores, ordinary and pre-boss ones apart: after 10 each, the health gained there (before, at 60% health or less with 200 Obols: 58, SE 11, in 16 ordinary shops; 42, SE 12, in 18 pre-boss shops). Revert the 60% rule for ordinary doors under 25, for pre-boss doors under 35 (a Heart there gives 26 for certain).
- Wells: every Death Defiance offered with 200 Obols and a spent pip is bought (`wells.jsonl`). Look at what the next shop could then not sell him.
- Boats: `B_Combat01`, health lost on the way to the boat; revert at more than 10 a crossing over five, or at one stall.
- Overall, over six sessions: pips and health at Theseus' and Hades' doors (base 2.1 pips and 193 health over 17 fights; 1.8 and 231 over 5).

## Review by a Claude session (2026-12-29): merge after fixes
Replay of 589 recorded exits: 20 choices change, none clearly for the worse, no hammer or story room given up. Fixed by the lead, tested: the pre-boss exits (five of the 20 gave up a Heart there), the Well that a hurt hero with less than 200 Obols did not visit, the figures above. Known: with a Pom (68) on dry ground a shop worth 92 is not 30 points better, so live114's third case (depth 22) keeps the Pom.

## Review by Codex (2026-12-29): merge after fixes
Fixed by the lead, tested, not re-reviewed:
- The chosen dash could turn into a walk through the lava, because the way is planned again while he walks and other approaches follow a failure. A better boat is now marked "dash": its plans may not walk through lava, and if it fails the miss puts the dry boat first.
- The Well was not visited for the food he would now buy there (the same as Claude's second point).
- `live_scorecard.py` counted visits owed to 333 towards 156's verdict; they are listed apart now.
Left: with the keepsake Lucky Tooth a fourth pip could be spent while three are drawn; he wears the Collar.
Choosing a boat took 298 to 526 ms cold and 65 to 142 ms warm on six recorded frames of `B_Combat01` (188 to 282 and 48 to 79 before); no fight is on then.
