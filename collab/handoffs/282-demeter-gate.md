# 282: no estimated shots while he holds a boon of Demeter
Status: BLOCKED (the user's decision; no code changed)
Owner: Claude (lead)

## Finding
In live120 the elite Dracons of B_Combat02 took 231 HP with 33 of their 45 darts. The policy was given none of the darts. Gate 5 of `168-shot-rows.md` gives no
row at all "with a slowing boon held", and every boon of Demeter counts as one. The first attempts of live119 and live120 both got `DemeterRushTrait` in the
opening room, where the god is not his to choose, so all of both attempts went without rows: Spreaders, Witches, Dracons, Wave-Makers and
ballistas alike. Before live119 Demeter never came up. A choice of doors would have changed neither attempt.

## Check
`runtime/analysis/282/slowed.py` switches the gate off for the analysis only, and compares each shot's calculated place with the place where the
log says it ended. Units, median and 90th percentile:

| weapon | with the boon | without |
|---|---|---|
| Spreader | n 124: 6, 9 | n 159: 5, 6 |
| elite Dracon | n 28: 6, 12 | too few |
| Witches | n 27: 4 to 6, 5 to 8 | - |
| Wave-Makers' waves | n 14: 22 to 24, 32 to 39 | 30 to 31 for two kinds, 10 for one |

Every launch had speed 1. So the boon does not change shots that have left. It slows the enemy itself (Chill): wind-ups, and the time between the
shots of a burst, can be up to half as long again (284). Rows start at a shot he could see leave, so a slower wind-up does not touch them.

## What it costs (live116 to live120)
`runtime/analysis/282/cost.py`: launches within 1,100 by 650 of him and the hits by them, for weapons he is normally given rows for. 2,821 s of fights with a boon of
Demeter in hand, 16,553 s without. A row counts launches, some of which are fans, so compare only along a row.

| weapon | with: launches, hits, HP | hits a launch | without | hits a launch |
|---|---|---:|---|---:|
| elite Dracon | 33, 33, 231 | 1.00 | 35, 8, 56 | 0.23 |
| ballista | 33, 7, 140 | 0.21 | 57, 5, 100 | 0.09 |
| Witch | 38, 19, 95 | 0.50 | 195, 7, 35 | 0.04 |
| Spreader | 55, 18, 90 | 0.33 | 485, 17, 85 | 0.04 |
| elite Wave-Makers | 31, 14, 98 | 0.45 | 213, 55, 377 | 0.26 |

Enemies without rows show no such gap in general (sword Shades 0.20 and 0.24, elite Witches 0.13 and 0.11), but there are few rooms with the boon, and they are not
the same rooms, so this is a comparison and not a test.

## Not checked
Demeter's cast, the crystal and the Call on the shots of a frozen enemy; bursts of a chilled enemy by themselves; `SLOWING_TRAITS` other than hers (two of them do
slow the shots, and stay out whatever is decided here).

## Question for the user
May the policy get the estimated shots while he holds a boon of Demeter, all the other gates unchanged? Until then gate 5 stands as it is.
