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

## Not checked
Demeter's cast, the crystal and the Call on the shots of a frozen enemy; bursts of a chilled enemy by themselves; `SLOWING_TRAITS` other than hers (two of them do
slow the shots, and stay out whatever is decided here).

## Question for the user
May the policy get the estimated shots while he holds a boon of Demeter, all the other gates unchanged? Until then gate 5 stands as it is.
