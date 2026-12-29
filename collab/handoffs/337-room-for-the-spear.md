# 337: Room for Theseus' spear
Status: DONE, for review (not merged)
Owner: Claude (lead); analysis by Antigravity (`runtime/analysis/337/report.md`)
## Goal
Alone with Theseus, the hero has walked far enough off when the spear is let go for a walk to clear it.
## Context
- Sword fights since 228 (live114 to live131): 46 of 370 plain throws hit (0.124). With Theseus alone 38 of 203
  (0.187): he aims 0.31 s shorter then (median 1.17 s against 1.48 s; `EnragedWaitMultiplier` 0.8).
- 34 of the 71 direct hits came while `_round_the_shield` had the walk, all with the dash ready. It backed out only
  to 500 units, on a slant, and stopped backing out 1.0 s into the aim. The median distance at the launch was 439.
- A walk clears the spear from about 480 units on: with 60 or more units across the line in flight 2 of 283 hit.
## Change (`agent/policy/heuristic.py`, `_round_the_shield`)
- While he aims, the walk leads to 650 units instead of 500, for the whole aim (no cut at 1.0 s).
- Nearer than 480 units it goes straight away from him first; with that way blocked, the slanted ways as before.
- Room up or down the picture takes Theseus out of it at 450 to 500 units. While the drawn marker on the hero says that
  he still aims, the hero goes on making room from where Theseus was last seen (first review).
- With no way out at all, square across the line rather than standing there with a cast (first review).
- Nothing new is read: his place, his angle and his drawn pose while he is in view, then the marker and his last place.
## Evidence
- The real policy from the recorded start of each of the 203 throws, on the map's floor, Theseus standing still
  (`runtime/analysis/337/lead/`, the reviewer's loop): median distance at the launch 452 to 646, under 480 units 144 to
  3; less than 55 units across the line 28 to 7, not counting those with a dash at the release. The
  first version, without the remembered place, was no better there (32). Not hit rates: a real dash is often too late.
- The analysis' own simpler model (38.5 hits before, 0 after) always has Theseus in view and does not run the policy.
- Cost: about 190 units farther off at the launch, some 0.35 s of walking in a cycle of 9.25 s.
- The new tests fail without the change. `test_stadium.py` had asked for a walk across the line at 197 units; now it asks
  for room, since he turns with the hero until the release.
## Second review (Antigravity: merge after fixes; done, tested, not re-reviewed)
The walk ends when Asterius is the target again (else a later aim took it up from an old place); no room behind a Call;
straight away means the one heading, and beside a wall no way leads nearer to him while under 650 units.
## Live check (`runtime/analysis/337/audit_all.py`)
At least 60 throws of Theseus alone; base 39 of 214 (0.182). Pass: at most 6 in 60, median distance at the launch 520
or more, damage a second to Theseus alone not over 10% lower. Revert: 11 or more in 60, or over 15% lower.
## Not in it
Two other faults the analysis found, each on its own: `wrath.py` takes two equal losses for Wrath in his first phase,
and `_spear_back` sees no danger when his last known place is over 1,200 units off.
