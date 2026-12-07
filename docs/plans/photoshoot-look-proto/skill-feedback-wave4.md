# Skill feedback from wave 4 (45-photo photoshoot run, 2026-12-07)

Collected from the three edit workers and the crop-redo worker (raw notes:
`scratchpad/edit/chunk{1,2,3}/skill-feedback.md`). Nothing here is applied yet: it waits for the user's
review. Ordered by impact.

## 1. Shine gate vs shine mask values (biggest issue)
- With the approved `shine.mask` (exposure -0.30, highlights -60, whites -30, texture -10, saturation 15,
  luminanceRange 0.72), the fix brought hot % under 2 % on **every** shiny face, but face-box luma
  dropped 6-19 % on 31 of 38 faces, against `shine.max_face_drop_percent` 5. Those masks were deleted
  and carded (20 photos ask "apply it?").
- It passed (luma -3 to -4 %) only on faces with lower shine (hot 2.2-4.5 %): 26, 27, 28, 32, 34, 36, 38.
  The shinier the face (hot 5-7 %), the bigger the luma drop: the 0.72 floor takes a larger share of the
  face.
- About 60 minutes of SAM time (85-130 s per mask on the CPU) went to masks the gate then deleted.
- Options for the user: (a) raise the gate for shiny faces (the luma drop *is* the shine removal), or
  measure luma only outside the hot pixels; (b) a weaker step first (exposure -0.15, highlights -40),
  then the full values only if hot % stays ≥ 2; (c) keep as is and decide per photo. Decide from the
  `ID-shine.jpg` close-ups.
- Test the gate on one face before masking the rest of a chunk.

## 2. Look crop
- **"Draw to the set's edge" was not enough.** Chunk 1 cut only 8-31 % and still showed ceiling and studio.
  What worked (chunks 2-3, redo): a full-width top avoid box down to where the set starts, side boxes
  in hard where no one is near (about 0.10-0.15 from each edge), bottom empty floor; and the calibration
  "photo 1 x 0.125-0.855 y 0.135-0.915 (43 %), photo 12 x 0.20-0.793 y 0.333-1.0 (60 %); expect 35-60 %,
  under 30 % on a frame with ceiling in it means the avoid boxes are too small". Put this in Look crop
  step 3. (A frame filled by the backdrop can rightly cut only ~15 %: 39, 43, 44.)
- **`cropfit.py` body boxes overshoot:** about 0.05 above heads, and for seated or kneeling people they run
  to the frame bottom, so a floor avoid box is never honoured (26-30 keep a floor strip; 38's crop lost
  the garland and kept bare floor, so it was set back to the user's approved rect by hand). The redo
  worker trimmed the boxes (top -0.025, bottom at the lowest foot) and passed them as `-Keep`. Add a
  body-box trim, or cap seated boxes at the feet.
- `cropfit.py`: print the aspect on the ASPECT line; rename `avoid_left N%` (it is the overlap with all
  avoid boxes) and say which box overlaps.
- A bottom avoid box at the keep+margin line collapses ASPECT to ~1.1: place it below keep+margin or
  leave it out when feet are within 0.03 of the edge.
- Conical side trees leave a small wall wedge in a top corner (3-8) or a thin sliver at an edge (9, 10)
  that no 4:3-3:2 rect clears. Needs a rule: accept the wedge, or cut into the tree.
- Couple frames need 53-60 % to clear the set, so they are always OVER_CAP (11-13 carded). Consider a
  higher cap for 2-person frames.
- Checking a crop costs a `crop` apply + render + reset per photo (30 history steps per chunk). Cheaper:
  cut the rect out of the `before2k` file and `M sheet` 6 at a time. Offer a preview/overlay mode
  (`cmp.py` or `cropfit.py`) that draws KEEP, avoid boxes and the rect on a 1400 px render.

## 3. Straightening on studio sets
- `M tilt` read 0-0.67° on tripod frames (noise) and carded 9 photos; `lfit.py` found no usable vertical
  (ceiling rods and stands lean by perspective: 1.9-26°). Rule for photoshoots: "no usable vertical: left
  as is, no card" unless a door frame or the backdrop's straight top edge is in frame. `lfit.py` should
  warn when inliers are under half the points.

## 4. Faces
- False faces (a bauble, a wall: 45 Face2, 32 Face3) become KEEP boxes and get SHINE verdicts (17 % hot).
  `facelift.py shine` should skip tiny boxes or take `--ignore ID:FaceN`.
- Cheek boxes in 9-person group frames are ~0.7 % of the width and land on hair: 5 false shadow flags.
  Read a face-crop sheet before acting on a ratio flag in group frames.
- Ship a shine-mask driver (`shine-mask.sh SP ID Face cx cy rx ry`) and a per-face "% lit" overlay check
  (`facelift.py cover`); chunk 1 hand-rolled both. Allow one mask per photo with one radial per face.

## 5. Speed and setup
- Exports were fast here (5 ids at 2000 px in 2-5 s on JPEGs, internal drive): "time the first call and
  raise the batch to 4-6 ids when under 10 s per id" instead of the fixed 2.
- A photo whose cursor is a number may still be unedited (ended at a Reset): `editlog.py start` could print
  the last history label.
- `M grid` lines at 2000 px hide faces; a sparser grid or ticks would read better.

## Worked well (keep)
`preset.apply` on 7-8 ids at once, `looks.py check` / `presets`, `editlog.py` start/done, `cards.py`
replacing cards by id, `cmp.py pair`, `facelift.py draw`, `faces-unnamed.json` with `cropfit -Faces`,
`runstate.py marks`.
