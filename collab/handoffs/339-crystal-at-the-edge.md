# 339: a crystal at the picture's edge
Status: DONE, merged 30 December 2026
Owner: analysis and patch by a Claude session (`runtime/analysis/339/report.md`), put in by the lead
## Goal
Burnt by a Snakestone near the picture's edge, the hero knows which crystal does it and leaves its beams.
## Context
- live131, D_Combat06: 311 HP to an elite's beams in one visit; 118 of them while he knew of no fan at all. 64 HP in 1.6 s: a throw had taken the crystal to the lower edge. 48 HP in 1.2 s: he stood swinging at a rat, with crystal and beams plainly in the picture (clip).
- `Fans` moved a crystal's place only while its cues can be read (the smaller cue box). When its old place came into view empty, the crystal was struck off, and `burnt` had nothing to blame.
## Change
`Fans.observe` keeps the place of a crystal whose body shows for certain also when its cues cannot be read (`CueView.drawn`: 100 units inside the picture). Its launch and wind-up stay unknown there. One gone from such a place, with the place in the picture, is struck off.
## Evidence
Closed-loop model of the four stands concerned: about 160 HP to 90 to 120 with the first version, which took any body not certainly out of the picture (`off_screen`). Codex, second reviewer: a crystal 115 units above the picture could be blamed, and one that had vanished stayed blamable; so now only what shows for certain. That gives up the stand at the lower edge (64 HP), as the analysis had measured. Replay of live131 with the final version: all five blamed crystals had fired (four of five before), 24 of 2,206 decisions change. Rare: 2 of 11 sessions had the case, so about 5 HP a session on average.
## Live check
A bad stand: three or more decisions running in which he is burnt with no crystal to blame while one is in the picture. Base 3 stands (132 HP) in 11 sessions. Pass: none in five sessions with Snakestones, and at most 46 HP a visit to forked beams. Revert: two fans blamed on an edge crystal that did not fire, or over 67 HP a visit over at least eight visits.
