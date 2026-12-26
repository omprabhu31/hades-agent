# 249: where an elite Witch's bolts go
Status: DONE (a finding and a comment; no change of behaviour)
Owner: Claude (lead)
## Why
Elite Witches cost 477 HP in live109 to live113, the most of any weapon in Tartarus, and no recent fix covers them.
## Findings
- **The direction is settled.** 145 could not tell whether the bolts follow the hero or her facing. The ends of the bolts (`info.probe163.deaths`, analysis only) show it: all 826 bolts of live107, live109, live110, live111 and live113 with a measurable path left within 9.7 degrees of her facing (median 4.5), so evenly over the 20 degrees of `Spread`. Where her facing and the way to the hero differed by 12 degrees or more, 7 of 74 bolts were nearer the hero.
- **Much of the damage has another cause.** 55 of the 116 bolts that hit in those sessions fell in live110's A_Combat08B, where he stood in a gap in the walls (fixed by 214, no such stand since).
- **Of the other 61 hits about 27 came from a Witch out of the picture** (over 900 to the side or 480 up or down from him, a rough box), whose charge he may not know of. Those in the picture hit with 34 of 480 bolts (0.07).
- **A wider lane does not help.** With her drawn facing as the line, each recorded volley replayed with his path chosen by the policy (151 volleys, 442 bolts, that room left out): 67 hits now, 62, 63 and 65 with 2, 6 and 10 degrees to either side. The model counts too many hits (55 on the recorded paths, really 39), and the sessions' room and enemies do not react to him.
## Left as it is
The bolts have no rows in `obs.shots`: their direction is random and not exported, so the estimate fails 163's live check (`LightRangedWeaponElite` failed in live096). A person sees them fly; he does not.
## Files
The comment above `_VOLLEY_CHARGE` in `agent/policy/heuristic.py`; scripts in `runtime/analysis/249/` (`witch.py LIVE`, `geo.py`, `all.sh ROOT OUT`, `realsum.py`, `vis.py`).
