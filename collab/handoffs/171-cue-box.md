# 171: The cue box follows the picture in zoomed-out rooms

Status: DONE (code), in review; needs a live session
Owner: Claude (lead)
Branch: `fix/171-cue-box`

## Goal

An attack that is plainly on screen is no longer withheld because the room
shows more than a Fury arena does.

## Context

162 withholds attack cues outside a box of 910 by 450 (half sizes). 166 put
the box where the camera is, but kept its size. Asphodel shows 1,090 by 613
and Elysium 1,199 by 674. 169 found that in live096's visit to B_Combat06,
19 of the 42 Wave-Maker hits came from launches inside the picture but outside
the box: 12 above it, 6 to the left and 1 below.

## Change

`cue_box` in `agent/env/lightning.py`, only where `obs.view` gives the picture:

- right: the picture's edge less 100 units, as in 166;
- bottom: 110 of the picture's 1,080 pixels, above the health bar, the Death
  Defiance pips and the coins, which are also drawn at a fixed size;
- left: 160 of the picture's 1,920 pixels, because the boon icons (to 100 px)
  and their "+N" badge (to 154 px) are drawn there at a fixed size;
- top: unchanged, because a body stands above its ground point and is cropped
  (162 looked at stills of this).

The left is narrower than before in rooms with a half width under about 1,092,
where the old box reached under the icons. A caller's own limit (the
splitter's 800 by 400) still holds on every side.

## Results

- Open-loop replay of live096, old box against new on the same 27,421
  decisions: 208 more enemy rows with an attack cue in the box and 14 fewer (on
  the left); 191 decisions change. Dashes 664 and 664, swings 2,143 and 2,142.
  Most changes are in B_Boss01 (65), B_Combat21 (22), A_Combat14 and B_Combat07
  (19 each). B_Combat06, the room that led here, hardly changes, because its
  withheld launches were at the top or beside the boon icons.
- A replay shows what would be pressed, not whether a dodge works. The top edge
  is where most of the withheld launches were, so the gain is small by design.
- Full suite in four parts and pyflakes: see the log entry for the merge.

## Review

A fresh Claude session: approve with changes, taken. The first version (da50eec)
kept 150 units on the left. The reviewer measured the HUD in seven clips and
viewed 30 events there: in about 8 the icons covered much of the body. The
margin is now in pixels, also where the old box was wider. The right and bottom
margins were judged readable in nearly all of 40 stills. Dash landings: no
counterexample in 200,000 random cases. Documents brought up to date.

Antigravity: approve with changes, taken. It measured the same HUD parts and
asked for pixels at the bottom too (the first version had 115 units there).
The replay above was repeated with the final margins.

## Open

A launch while the bridge sends no picture stays unknown if its enemy is outside
the narrower box, which errs on the strict side.
