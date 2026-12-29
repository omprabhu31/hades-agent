# 344: Wells on the way to Hades

Status: DONE, merged 30 December 2026

## Goal

Use the Wells of Charon in the Temple of Styx, and spend on health there before saving for the shop.

## Context

343's analysis (`runtime/analysis/343/report.md`): in the ten Styx attempts of live123 to live132 four Wells stood in cleared `D_Mini` rooms and none was visited. Three were wanted by `may_visit` and passed by for their distance alone:

| Session | Room, depth | Health | Obols | Way there | Detour |
| --- | --- | --- | ---: | ---: | ---: |
| live123 | D_Mini11, 46 | 68 of 300 | 49 | 446 | 845 |
| live127 | D_Mini04, 52 | 14 of 350 | 176 | 538 | 877 |
| live128 | D_Mini02, 43 | 130 of 225 | 120 | 698 | 1,230 |

In live132 (C_PostBoss01, depth 37, 193 of 250 health, 200 Obols) he refused `TemporaryDoorHealTrait` (45 Obols, a tenth of his health in each of three rooms, `TraitData.lua:19886`) to keep 250 for the shop, and died in the Styx at depth 48.

## Change

`agent/macro/well.py`:

- `well_target`: in a `D_` room a ready Well within 1,000 units is visited whatever the detour. The other regions keep 650 and 500. The walk stays bounded by 2.5 s and the visit by 11 s.
- `choose_offer`: in `C_PostBoss01` and the Styx `TemporaryDoorHealTrait` may use the reserve once a fifth of his health is missing, and food (`HealDropRange`) as soon as he can use all of it.

Only what is on the screen is read. `may_visit` is unchanged, so with fewer than 270 Obols he goes only when hurt or short of a Death Defiance.

## Expected

The analysis estimates 9 to 12 HP an attempt for the first part, from three Wells, so very uncertain. In its one recorded case the second part would have given at most 57 HP (what was missing). It can cost a purchase in the hub: with 125 to 169 Obols the Centaur Heart. Of the 14 recorded visits to `C_PostBoss01` it could change two (live130, live132).

## Verification

`tests/test_well.py`: 74 passed. The recorded rooms of live127, live128 and live132 are cases.

## Live check

`wells.jsonl`, rows of `D_` rooms (base: none in ten attempts). Pass: at least 8 of the next 10 wanted Wells opened, no `store_remaining`. Revert: two visits that leave the Store open or stall the room, or 5 of 10 not reached. D_Mini10 does not count when a pit lies between him and the Well (he then stops 513 to 585 units short, loses about 2.5 s and leaves as usual). Note what the hub's shop offered that he could no longer afford.

## Reviews (29 December): merge, both

- Codex: the visit is bounded and tried once a room; the walk may fail (D_Mini11 has no route on the map).
- Claude: the distance alone had stopped the three visits. On the real maps the walk, the press and the way to the door succeed in all three rooms (2.4 to 3.0 s; D_Mini11 through the straight walk, 13 of 14 starts).
- Added by the lead after them: food follows the same rule as the door heal, and cases at 990 and 1,010 units, a `D_Combat` room, the refill's order and a failed walk in a far Styx room.
