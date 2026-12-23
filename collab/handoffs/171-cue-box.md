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
- bottom: the picture's edge less 115, as in 166;
- left: the picture's edge less 150, because the boon icons are drawn there;
- top: unchanged, because a body stands above its ground point and is cropped
  (162 looked at stills of this).

It is never smaller than before. Without a picture nothing changes, and a
caller's own limit (the splitter's 800 by 400) still holds on every side.

## Results

- Open-loop replay of live096, old box against new on the same 27,421
  decisions: 268 more enemy rows with an attack cue in the box, none fewer; 235
  decisions change. Dashes 664 to 666, swings 2,143 to 2,142. Most changes are
  in B_Boss01 (65), B_Combat06 (48) and B_Combat21 (22).
- A replay shows what would be pressed, not whether a dodge works. The top edge
  is where most of the withheld launches were, so the gain is small by design.
- Full suite in four parts and pyflakes: see the log entry for the merge.

## Open

The margins cover the error of the modelled picture measured in 166. The 150
on the left is a judgement from one still in 162, not a measurement.
