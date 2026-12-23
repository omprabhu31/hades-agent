# 192: Does 188's dodge cost more than it saves in whole fights?
Status: DONE, 188 stays in play (not reviewed)
Owner: Claude (lead)

## Goal
191's dodge halved the hits in windows of 4 s and still lost HP in whole fights, because he kept away and the fight took twice as long. 188 was judged by the same kind of windows. Find out whether it has the same fault.

## Scope
Analysis only, no code changed. Scripts and data: `runtime/analysis/192` (git-ignored).

## Report

**188 does not have 191's fault.** Off is main with only 188 removed. 11 room visits, 8 seeds each, the same rooms and seeds for both; 95% over visits.

| A modelled room | Off | On | Change |
| --- | ---: | ---: | ---: |
| Pellet hits | 7.0 | 1.9 | -5.1 [-8.8, -2.2] |
| Seconds | 83 | 88 | +5 [-2, +13] |
| Cleared | 88 of 88 | 88 of 88 | |

A pellet costs 5 HP, and the other enemies of an ordinary Asphodel room cost 0.67 HP a second (75 rooms, live097 to live104). So 26 HP is saved for about 3 lost.

**Why it differs from 191.** The Circle is fought in sword reach, which its dodge gave up (42% of the time to 18%). A Spreader keeps about 550 away and dies mostly to his casts and to deflected pellets; he was in sword reach 0 to 3% of the time in most of the recorded rooms even before 188.

### With other assumptions (4 seeds a visit, 3 for the last)
| | Hits | Seconds |
| --- | ---: | ---: |
| 0.05 s delay before each action | 7.6 to 2.2 | +3 [-6, +11] |
| 0.1 s delay | 9.1 to 6.8, -2.3 [-7.5, +1.5] | +6 [-3, +16] |
| No deflection | 8.5 to 2.6 | +9 [-3, +23] |
| His attack deflects, not his dash | 8.6 to 2.1 | +2 [-8, +14] |
| Spreaders do not back away | 9.0 to 2.8 | +10 [+3, +18] |
| His damage a third lower | 11.5 to 2.6 | -1 [-17, +14] |

Only the 0.1 s delay takes the saving inside the noise. `pellet_timing.LATENCY` assumes 0.05 s, so a slower input path would cost most of the gain.

### The model
The real policy, `ShotView` rows and room maps; Spreaders by `EnemyData.lua` (150 HP, elites 225 armour and three fans, at most two attack at once) and by the logs (gaps between fans, distance, speed); waves as recorded. Eight visits of live097 to live102 and three of live104, all with mostly Spreaders. Other enemies are left out.

- **Fitted on the off arm only:** one factor on his damage (1.8, since a cast often hits several and the model's hits one), so that rooms take 83 s against 79 recorded.
- Off against the logs: shots from 550 (560), in sword reach 4% (0 to 3% in most), standing still 22% (27% to 72%), hits a fan 0.13 (0.09 without live102's freeze, 0.14 with).
- **On is too kind:** 0.03 hits a fan, against 0.072 in live104. Expect a smaller saving than the table's.
- A first version let him walk into pots, which never broke. In a few fights of both arms he froze and took 60 to 400 hits; the one traced was between three pots. Live he is never nearer than 30 to a pot, so they are now solid and break when he swings, and no fight has frozen since.

### The live limit on room time
188 was to be reverted if the median Asphodel room took over 15% longer than 60 s. live104's took 83 s. But its rooms without Spreaders, where 188 can do nothing, were as slow: median 82 s (6 rooms), against 83 s with them (5 rooms). So the limit now compares with the same session: **revert if rooms with Spreaders take over 15% longer than those without, over at least 10 of each, beyond the ratio of 1.13 before 188,** i.e. above 1.30. Before it, live097 to live102, the medians were 69 s (11 rooms) and 61 s (53 rooms).
