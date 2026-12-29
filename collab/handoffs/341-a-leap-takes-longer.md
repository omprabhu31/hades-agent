# 341: a leap takes longer than a glance away
Status: DONE, merged 30 December 2026
Owner: analysis by Antigravity (`runtime/analysis/341/report.md`), change by the lead
## Goal
After a short gap the hero still knows which pair of Asterius' swings comes, and dashes in time.
## Context
- C_Boss01, live121 to live131: 4,104 HP in 14 fights. Asterius' axe took 864 HP of it.
- After one leap the next pair is the combo's fourth and fifth swing, which come at 0.36 and 0.76 s instead of 0.81 and 1.32 s. If Asterius had not been seen for over 0.3 s, a second leap might have gone unseen: the pair counts as unsure for 6 s, and the hero does not dash before 0.46 s, too late for the fourth swing.
- 18 of 59 such pairs were unsure. Of the 16 really short ones among them 10 hit (224 HP, 14.0 a pair); of the 40 sure ones 9 (3.5 a pair).
- A leap takes 0.66 s at the least from the start of its wind-up to the landing (285 recorded), 0.41 s of it the drawn wind-up.
## Change (`agent/policy/heuristic.py`)
`_BULL_UNSEEN = 0.6` for this one test. `_BULL_GAP` stays 0.3 for his rush, the throw and the walk, which it also times.
## Evidence
Replay of all 213 pairs (`runtime/analysis/341/lead/eval.py`): unsure 57 to 17; short pairs taken for long ones 18 to 4 (241 HP to 79 HP of hits in them); long ones taken for short ones 1 as before; 94 decisions change. Expected about 8 HP a fight (SE 3.5).
## What could go wrong
A gap of 0.41 to 0.6 s can hide a leap's wind-up; a gap of over 0.36 s the short pair's own, and then the next long pair would be taken for a short one. The review (Claude: merge) found both, neither in 213 recorded pairs. So now a leap seen only in the air counts (`leaping`, in C_Boss01 only), and a leap over 5 s old no longer makes a pair short.
Second review (Codex: merge after fixes; done, tested, not re-reviewed): a launch seen without its wind-up ends the count, one flight counts once, and C_MiniBoss01, where the bridge tells of no flight, keeps the limit of 0.3 s.
## Live check
60 pairs after one leap (`audit_bull_pairs.py`): pass at 6 or fewer unsure, 15 or fewer hit, at most 2 long ones taken for short; revert at 4 or more of those, or over 24 hit.
