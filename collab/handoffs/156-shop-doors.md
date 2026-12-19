# 156: A hurt hero takes the shop door
Status: IN REVIEW
Owner: Claude (lead)
## Goal
A badly hurt hero carrying Obols stops walking past lit shop doors.
## Context
- Found while analysing the Hydra deaths (155). Cause: `SHOP_BUYER = False` in `agent/macro/rules.py` gave every shop door a flat 38 whatever the health and purse. It was set on 28 November 2026 until live runs had measured regular shops; nobody went back to it once the agent could buy there.
- Inputs are the HUD's health and Obols and the lit doors' drawn rewards.
- Stocked shop visits in the logs, live069 to live095 (144 visits, `runtime/analysis/156/shops.jsonl`). "Healed" means health was higher on leaving than on the first visible HUD, including any Centaur Heart:

| On entry | Visits | Healed | Mean HP gained | Food on sale |
|---|---:|---:|---:|---:|
| 30% health or less, 50-124 Obols | 4 | 2 | 28 | 2 |
| 30% health or less, 125-199 Obols | 15 | 9 | 40 | 11 |
| 30% health or less, 200+ Obols | 14 | 9 | 42 | 7 |
| 30-45% health, 200+ Obols | 15 | 13 | 68 | 12 |

The same four rows by kind of shop (visits / healed / mean HP gained). Pre-boss shops carry most of the benefit; ordinary shops are few and mixed:

| On entry | Pre-boss | Ordinary |
|---|---:|---:|
| 30% or less, 50-124 | 1 / 0 / 0 | 3 / 2 / 37 |
| 30% or less, 125-199 | 10 / 9 / 60 | 5 / 0 / 0 |
| 30% or less, 200+ | 10 / 7 / 46 | 4 / 2 / 32 |
| 30-45%, 200+ | 13 / 11 / 66 | 2 / 2 / 80 |

A visit counts once at least one price was seen, so food the agent never got near can be missing from "Food on sale".

## Change
- Shop door: 102 at 30% health or less with 50+ Obols, 96 at 45% or less with 200+ Obols, otherwise the old base score of 38. These two scores were already written behind the switch.
- The switch's third branch (78 for any hero with 125+ Obols) is removed: it would pass up boons while healthy, and there is no evidence for that.
## Limits
- Last recorded door view of each exit with a lit shop in live084 to live095: see Report. This shows which door the rule picks, not what would have happened afterwards.
- The hero gives up the other door's reward (often a boon or a Pom). Whether the extra health wins more fights is untested until a live run.
- Two bypassed shops stay bypassed: Story at low health in Tartarus (100) and Max Health with no Death Defiance left (106).
- The 50-124 Obols case rests on four visits.
## Acceptance criteria
- Full tests and pyflakes clean; two reviews, neither by the author.
- Live, provisional thresholds. Count pre-boss and ordinary shops separately, and only visits where the old rule would have taken another door. Record HP gained, visits with no gain, the reward given up and whether the next fight was won. Revert the ordinary-shop part if its mean gain is under 25 HP over at least 8 such visits, and the pre-boss part likewise.
## Report
- Replay of 84 recorded exits with a lit shop: shop chosen 28 times before, 56 after. Of the 30 where the hero was hurt, could pay and walked past, 28 now take the shop. This calls `choose_door` alone; live, misses and Asphodel boat routes can still override it.
- 14 of the 28 led to a pre-boss room. 13 of those rooms held only the other door's free reward and no wares, so no shop was reached; the hero entered the boss with 11 to 92 HP and 135 to 644 Obols unspent (`runtime/analysis/156/preboss.py`). In the fourteenth, live087 frame 10681, the hero did reach a shop, so 27 of the changes are real.
- Codex review: approve with changes. Taken: the split table, the live check, the fixture's maximum health and the exact 45%/200 boundary. Not taken: its reading that all 14 pre-boss cases had already reached a shop, for the reason above.
- `pytest -q tests`: 2,161 passed, 23 skipped. `pyflakes scripts agent`: clean.
- Not tested live.
