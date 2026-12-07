---
plan-work-status: approved
---

# Photoshoot look (crop-out props + dramatic): Implementation Plan

> **For agentic workers:** implement this plan with the `orchestrate-with-subagents` skill, wave by wave, in the order **Delegation at a glance** gives: the tasks in a wave run in parallel, and each wave starts after the previous one is verified. Each task's **Delegate** line says which model implements it and which reviews it. Steps use checkbox (`- [ ]`) syntax for tracking.

<!-- Header: title and Request in Phase 0; the rest in Phase 5. -->

**Goal:** a reusable LightCraft "photoshoot" look for the user's studio/set shoots: dramatic tone, a per-photo crop that hides studio gear (≤ 35 % cut), shine toned down on faces, and a crop-aware left-right comparison as the standard review image. Applied first to this 45-photo Christmas shoot.

**Architecture:** the tone part is a normal preferences look (`look.photoshoot`) mirrored to a LightCraft preset. The crop and shine fix are per-photo steps in lightcraft:edit and lightcraft:face-lift, backed by small tested helpers: `cropfit.py` (crop maths), `cmp.py` (comparison images) and a `shine` subcommand in `facelift.py` (shine measure). Claude judges renders; the helpers enforce the hard rules (no person cut, cap, aspect).

**Tech stack:** Python 3.9+ with Pillow and numpy (scripts/), unittest, Markdown skills (SKILL.md), the LightCraft MCP/CLI (`lightcraft-cli run --connect`), LightCraft 0.22.

**Request:** "i want to create a photoshoot look that I can use in LightCraft. It is allow to crop the images (loose up to 35%) so that some of the set props are not visible. It should also make the photos a bit more dramatic. start lightcraft mcp first, study a few images, then do some initial edits, then have it reviewed by me"

## Goals, non-goals, anti-goals

<!-- Filled in Phase 2 (grilling). -->

**Goals:**

- G1: `look.photoshoot` (draft 3 tone values, approved) is in the user's preferences and in `preferences.example.md`, and `look.scene_map` sends studio/set shoots to it. (proved by: Task "look in preferences"; `looks.py` check)
- G2: The look's tone part is also a LightCraft preset clickable in the UI. (proved by: `presets.list` shows it; `looks.py presets` prints OK)
- G3: lightcraft:edit crops each photo of this look to remove studio gear, bare walls/curtains and empty floor: detect people first, then judge a render; original aspect when possible; ≤ 35 % cut, with anything over 35 % or off-aspect sent to review (three panels: original-aspect crop | chosen crop | uncropped). (proved by: crop task tests + live run)
- G4: Shiny faces are toned down only where shine shows (measured), with the approved mask recipe. (proved by: shine task tests + live run on photo 38)
- G5: A crop-aware left-right comparison (BEFORE full frame with the crop outlined and the cut dimmed | AFTER) is a script in `scripts/` and the standard review image in lightcraft:edit, lightcraft:face-lift and new-look approval. (proved by: script tests + skill text)
- G6: The finished look is run on all 45 photos of this shoot, with comparisons for review. (proved by: final live run)

**Non-goals:**

- N1: Removing props with pixel edits (PhotoCraft healing, erase). (why: user chose crop only)
- N2: Changes to lightcraft:cull. (why: user)
- N3: New export settings. (why: not asked for)

**Anti-goals:**

- A1: The crop never cuts any part of a person (head, hands, feet). (checked by: detection-box containment check in the crop helper + review of comparisons)
- A2: Faces stay natural: the look and shine fix never darken a face or shift skin colour. (checked by: the edit skill's skin-colour check, extended in Task 5 to `look.photoshoot` and the shine fix, on uncropped before/after renders)
- A3: The other looks (night, light_show, daylight) and their behaviour are unchanged. (checked by: diff review; `looks.py` still OK on existing looks)

## Delegation at a glance

Who does each task, under orchestrate-with-subagents routing (D2). Opus orchestrates throughout: it briefs each subagent, verifies the result, and integrates.

| Task | Work | Implementer | Reviewer | Depends on | Wave |
| --- | --- | --- | --- | --- | --- |
| 1 | `cmp.py`: crop-aware BEFORE / AFTER and 3-panel aspect review + tests | `sonnet` | `sonnet` | none | 1 |
| 2 | `cropfit.py`: crop from person boxes, cap, aspect + tests | `sonnet` | `opus` (subagent) | none | 1 |
| 3 | `facelift.py shine` measure + tests | `sonnet` | `sonnet` | none | 1 |
| 4 | `preferences.example.md`: look.photoshoot, crop and shine keys, scene map + looks test | `haiku` | `sonnet` | none | 1 |
| 5 | `skills/edit/SKILL.md`: crop step, look, review rules; README + plugin.json 0.4.0 | `sonnet` | `opus` (subagent) | 1, 2, 3, 4 | 2 |
| 6 | `skills/face-lift/SKILL.md` + `worker-brief.md`: shine section, comparison in its report | `sonnet` | `sonnet` | 1, 3, 4 | 2 |
| 7 | Live: user preferences + LightCraft preset round-trip, mask-under-crop check, calibrate shine on photos 1/12/38 | `opus` (inline) | `sonnet` | 5, 6 | 3 |
| 8 | Live: run the look on all 45 photos, review page for the user | `opus` (inline, workers per edit skill) | user + `looks.py check` | 7 | 4 |
| Final | Whole-branch review (review-code-loop) | n/a | `sonnet` | all | last |

**Totals (implementers):** 1 `haiku` · 5 `sonnet` · 2 `opus`. Tasks in the same wave run in parallel, and two tasks in a wave never touch the same file. Reviews always run in a separate subagent, never by the implementer reviewing its own work.

**Commits (D10):** implementer subagents never run git. After a task passes its review, Opus stages exactly that task's listed files (`git add <files>`, never `-A` or `commit -a`) and commits, one task at a time, so parallel wave-1 agents can't race on `.git/index.lock` or sweep up each other's files.

**Routing calls worth a second look:** Task 2 reviewer is `opus` because `cropfit.py` guards anti-goal A1 (never cut a person). Task 5 reviewer is `opus` because every run follows the edit skill, and its review-card rules change. Task 4 is `haiku` because it is exact text plus one small test.

## Context

- **Looks live in the user's preferences**, not in LightCraft: `look.<name>` bullets with `approved: true|false` and a JSON block of slider ids (`preferences.example.md:31-58`; runtime file `~/.claude/lightcraft/preferences.md`, path from `scripts/lc-env.sh:5-26`). `look.scene_map` maps scene types to looks.
- **The edit skill applies them** with `set_develop {values}` or, for speed, by saving each approved look once per run as a LightCraft preset (`preset.saveRecipe name="LC look.<name>" group="lightcraft"`) and `preset.apply` in batches (`skills/edit/SKILL.md:238-305`). `scripts/looks.py:83-112` checks saved presets against the preferences.
- **Crop is not part of a look today.** A recipe takes plain develop controls only (no white balance, geometry or crop, `SKILL.md:278`); crop is only set by straightening. There is no crop key in preferences. So the "crop out set props" half of this look needs a new per-photo crop rule in the edit skill, since a crop depends on where the people and props sit in each frame.
- **Tools available:** `mcp__lightcraft__crop {id, rect:[x0,y0,x1,y1]}` (normalized, straightened frame), `set_develop`, `render_photo`. Grading, vignette, clarity, dehaze and curve controls all exist (`list_controls`).
- **The shoot:** 45 JPEGs, Sony ILCE-7M4, 2026-11-30, a Christmas family studio set (arched backdrop with red bows, two trees, red gift boxes, rug, settee). Studio gear shows at the frame edges: softbox (left), light stands and a cabinet (right), ceiling pipes and lamps (top), side curtains and bare walls. Straight out of camera the photos are flat, slightly dark and greyish.
- **Tests:** `python -E -m unittest discover -s tests -v` (CI, `.github/workflows/tests.yml:32`); nothing covers `looks.py` yet. `tests/` has no `__init__.py` and test files do `from test_scripts import …`, so a single file runs as `python -E -m unittest discover -s tests -p test_X.py -v` (`-m unittest tests.test_X` fails on the import).
- **Face rects:** `faces.person name=X` (`result.confirmed[]`) and `faces.unnamed limit=N` (`faces[]`) both give each face's `photo` and `rect` `{x0,x1,y0,y1}` in full-frame fractions (checked live: `faces.unnamed` returns rects for this shoot, 200 unnamed faces). `facelift.face_rects` reads only the `confirmed[]` shape. `facelift.py boxes` turns a rect into a face box covering rect x 0.15–0.85, y 0.38–0.70 (`BANDS`, `facelift.py:37`) plus cheek boxes.
- **Frames:** face boxes and every `facelift.py` measure (`gains`, Measure, mask off/on) assume full-frame, same-geometry renders. A crop changes the rendered frame, so measurements must run on uncropped renders (D18).
- **Arguments:** `lcargs.fix_argv` turns `-Keep a b` into `-Keep=a b`, so a multi-value option (`nargs='+'`) keeps only the first value. Repeated options (`-Keep a -Keep b`, `action='append'`) work. `lcimg.parse_region` exits 1 with `Region must be …` and imports numpy via `lcimg`.
- **Prefs parsing:** `looks.load_prefs` (`looks.py:38`) matches ``^- `(look\.[a-z_]+)`(.*?)\n\s*```json`` with `re.S`, so any json fence below a `look.*` bullet (even several bullets later) is read as that look. No non-look json fence may follow a look bullet in the preferences.

## Decisions

<!-- From Phase 2 (grilling). One row per settled decision. -->

| # | Decision | Answer | Reason |
| --- | --- | --- | --- |
| D1 | How should edits be shown for review? | As a left-right comparison image: BEFORE (full original frame, crop outlined in yellow, cut area dimmed, % cut in the label) beside AFTER (the edited, cropped render). This becomes the standard review format in the lightcraft skills, not just for this look. | User: "it's hard to look into it in LightCraft. This comparison approach should be a standard and part of the lightcraft skills as well." The existing `scripts/sbs.py` only compares the same region of two same-geometry images, so it can't show a crop. Prototype: `scratchpad lookcmp.py` → `docs/plans/photoshoot-look-proto/cmp-{1,12,38}.jpg` |
| D2 | How is the plan executed? | With `robbydf:orchestrate-with-subagents`, wave by wave, following each task's Delegate line | User, 2026-12-06 |
| D3 | Drama level of draft 1? | Push it further | User, after the draft 1 comparisons |
| D4 | What should the crop remove? | Studio gear (softbox, light stands, cabinet, ceiling rig, cables), bare walls/curtains beyond the decorated backdrop, and empty floor below the rug. Gift boxes stay (part of the set). | User |
| D5 | Crop aspect? | Keep the original 3:2 / 2:3 whenever possible. When a photo needs another aspect, it goes on the review list, shown as three panels: original aspect crop vs the chosen crop vs uncropped. | User |
| D6 | How is the look stored? | `look.photoshoot` in preferences (tone values) plus a crop policy that lightcraft:edit applies per photo, **and** the tone part saved as a LightCraft preset clickable in the UI. | User |
| D7 | Draft 2 verdict? | Slightly less than draft 2 → draft 3 | User |
| D8 | How does lightcraft:edit choose each crop? | Detect, then judge: use LightCraft detection (faces.detect boxes; people/subject masks where available) to find a box that keeps every person, then Claude checks a 1000 px render for leftover props and adjusts | User |
| D9 | Anti-goals? | Never cut any part of a person; faces stay natural (no darkening or colour shift from the drama, lift if needed); other looks (night, light_show, daylight) and their behaviour unchanged. The user did not pick "never exceed 35 %" as an anti-goal (asked in round 3). | User |
| D10 | Commit per task? | Yes, one commit per task on this branch, no push | User |
| D11 | Approve draft 3 tone values? | Yes: draft 3 values become `look.photoshoot`, approved: true | User |
| D12 | Is 35 % a hard crop limit? | Soft: crops stay ≤ 35 % cut; a photo that needs more to hide the props goes on the review list with its comparison | User |
| D13 | Tone down shiny faces? | Yes, only where shine shows: measure each face and add a face mask that pulls down highlights only when the skin has bright hot spots | User asked mid-session ("if you can also tone down shiny faces that's going to be great"), then chose "only where shine shows" |
| D14 | Where is the left-right comparison the standard? | lightcraft:edit reviews, lightcraft:face-lift (lift and shine checks), and new-look approval. Not cull. | User |
| D15 | Shine fix strength? | Keep the photo 38 values: face prompt mask ∩ luminanceRange 0.74–1.0, `{exposure:-0.25, highlights:-60, whites:-30, texture:-10}`. **Superseded in Task 7** (the boy on 38 turned pale): luminanceRange 0.80–1.0, `{exposure:-0.10, highlights:-30, whites:-10, texture:-5}`, `shine.hot_luma` 170, new `shine.max_other_face_percent` 2; older values in Tasks 4–5 below are kept as written | User |
| D16 | Non-goals? | Pixel removal of props (no PhotoCraft healing; crop only) and cull changes. The user did **not** mark "editing all 45 photos" as a non-goal, so running the finished look on this shoot is in scope. Export settings are not part of the plan (not asked for). | User |
| D17 | When is look.photoshoot picked? | Add to `look.scene_map`: indoor studio session with a built set or backdrop → `look.photoshoot` | User |
| D18 | When is the look crop applied? | Worked out at step 2b (on the full frame), applied with `crop` as the **last** develop step, after face-lift, shine and the clipping check. Every measurement (lift, shine, gains, skin colour, clipping) uses uncropped renders; only the card's `ID-after.jpg` is cropped. | Plan review R1-1: face boxes are full-frame fractions, so measuring cropped renders would read the wrong pixels. Task 7 checks that masks stay put when a crop is added afterwards. |
| D19 | Where do person boxes come from? | Every face rect for the photo from `faces.person` and `faces.unnamed` (own people and strangers alike), grown to body boxes by `cropfit.py`; people with no face rect get a box read off the grid | Plan review R1-12: `faces.unnamed` gives rects for every unnamed face |

## Design alternatives

<!-- From Phase 3. List the alternatives even when the phase was skipped: then give the ones you weighed informally, and why one shape was obvious. -->

**Explored with design-alternatives:** Skipped: grilling and the prototype left one obvious shape. The repo's pattern is small single-purpose Python helpers in `scripts/` (Pillow/numpy, unittest-tested, run via `LCX`) plus procedure prose in each `SKILL.md`, and every user decision (D1–D17) pins what each piece does.

| Alternative | Lens / constraint | Shape in one line | Strengths | Weaknesses | Verdict |
| --- | --- | --- | --- | --- | --- |
| A: Helpers + skill prose | Follow repo conventions | New `cropfit.py` (crop from person boxes + margins + aspect + cap), `cmp.py` (crop-aware BEFORE/AFTER and 3-panel aspect review), shine measure added to `facelift.py`; `look.photoshoot` + `crop.*`/`shine.*` keys in preferences; edit/face-lift SKILL.md call them | Testable maths, repeatable crops, matches how looks/lift already work | More files to touch | **Chosen** |
| B: Prose only | Fewest files | SKILL.md tells Claude to eyeball each crop and shine, as in the drafts | Nothing to code | Not repeatable; no check that a person is never cut (A1); 35 % rule unenforced | Rejected: can't prove A1/G3 |
| C: Extend `sbs.py` | Reuse | Add a `-CropRect` mode to `sbs.py` instead of a new script | One fewer file | `sbs.py` compares one region of two same-geometry images; the crop view has different geometry on each side and a 3-panel mode, so the flags would fight | Rejected: keep `sbs.py` for same-geometry close-ups (still used for the shine check) |
| D: Crop inside the preset | Single artefact | Store the crop in the LightCraft preset | One click in the UI | Presets can't hold crop (`preset.saveRecipe` excludes geometry/crop), and a crop is per photo anyway | Rejected: impossible |

**Chosen design:** A. `look.photoshoot` (tone only) lives in preferences like the other looks and is mirrored to a LightCraft preset by the existing `preset.saveRecipe` flow. Cropping is a separate per-photo step that lightcraft:edit runs for looks that declare a `crop` policy:
1. Get person boxes: every face rect from `faces.person` / `faces.unnamed`, grown to body boxes by `cropfit.py -Faces` (D19), plus grid-read boxes for people with no face rect.
2. `cropfit.py` proposes the original-aspect rect that keeps every person box plus a margin, stays at or under the `crop.max_cut_percent` cap and leaves the least avoid area, then the largest crop among those.
3. Claude judges a 1000 px render of the proposal for leftover studio gear, bare walls or empty floor, and changes boxes (never the rect by hand) if needed.
4. Photos that need more than 35 % cut or another aspect go to review with `cmp.py three`.
5. The crop is applied last, after all measurements (D18).

The shine fix is a face-lift sub-step. `facelift.py shine` measures the share of near-white pixels in each face's shine box (forehead to upper lip, eye band left out). Above a threshold it adds the approved prompt-mask ∩ luminance-range mask. `cmp.py` makes the standard review image everywhere (D1, D14).

## Prototype

- **Question:** what tonal recipe and how much crop make this studio shoot read "a bit more dramatic" with the studio gear gone, within 35 % area loss?
- **Draft 1 (2026-12-06), awaiting the user's review:** applied in LightCraft to photos 1 (KEN03524, group of 9), 12 (KEN03914, couple on settee), 38 (KEN04744, portrait, father and son). Renders: `docs/plans/photoshoot-look-proto/{before,after,cmp}-{1,12,38}.jpg` (before = develop.reset render, then draft re-applied).
  - Values: `{"light.exposure": 0.25, "light.contrast": 30, "light.highlights": -25, "light.shadows": 5, "light.whites": 15, "light.blacks": -25, "effects.clarity": 15, "effects.dehaze": 10, "color.vibrance": 12, "color.saturation": -5, "vignette.amount": -35, "vignette.midpoint": 40, "vignette.feather": 70, "grading.shadows.hue": 210, "grading.shadows.sat": 12, "grading.highlights.hue": 40, "grading.highlights.sat": 15}`
  - Crops (original aspect kept): #1 `[0.08,0.10,0.94,0.96]` (26 % lost), #12 `[0.04,0.13,0.91,1.0]` (24 %), #38 `[0.08,0.12,0.92,0.96]` (29 %). Removed: softbox, light stands, cabinet, ceiling rig, most of the bare side walls.
- **Draft 1 verdict (user):** push the drama further; also trim empty floor (D3, D4).
- **Draft 2 (2026-12-06), awaiting review:** `{"light.exposure": 0.2, "light.contrast": 45, "light.highlights": -35, "light.shadows": 0, "light.whites": 20, "light.blacks": -40, "curve.darks": -10, "effects.clarity": 20, "effects.dehaze": 15, "color.vibrance": 15, "color.saturation": -8, "vignette.amount": -50, "vignette.midpoint": 35, "vignette.feather": 75, "grading.shadows.hue": 215, "grading.shadows.sat": 18, "grading.highlights.hue": 40, "grading.highlights.sat": 20}`. Crops: #1 `[0.08,0.07,0.93,0.92]` (28 %), #12 `[0.045,0.11,0.905,0.97]` (26 %), #38 `[0.08,0.06,0.92,0.90]` (29 %). Comparisons: `cmp2-{1,12,38}.jpg`.
- **Draft 3 (2026-12-06), awaiting review:** `{"light.exposure": 0.2, "light.contrast": 38, "light.highlights": -30, "light.shadows": 0, "light.whites": 18, "light.blacks": -32, "curve.darks": -6, "effects.clarity": 18, "effects.dehaze": 12, "color.vibrance": 14, "color.saturation": -6, "vignette.amount": -42, "vignette.midpoint": 38, "vignette.feather": 75, "grading.shadows.hue": 215, "grading.shadows.sat": 15, "grading.highlights.hue": 40, "grading.highlights.sat": 18}`, same crops as draft 2. Comparisons: `cmp3-{1,12,38}.jpg`.
- **Verdict:** draft 3 approved as `look.photoshoot` (D11). Shine-fix prototype on photo 38 worked: `mask.add kind=prompt text=face` (SAM 3, about 85 s on CPU here), then `mask.addComponent op=intersect kind=luminanceRange lo=0.74 hi=1.0`, then `mask.adjust {exposure:-0.25, highlights:-60, whites:-30, texture:-10}`. Forehead and nose hot spots calmer, skin colour unchanged (`shine-38-sbs.jpg`). Range checks: lo 0.65 took the whole face, lo 0.82 almost nothing. The existing `sbs.py` is fine for same-geometry close-ups like this.
- **Mask under a crop change (2026-12-06, plan review):** photo 38's prompt mask, made while the photo was cropped, was set to exposure −4, the crop reset, and a full-frame render showed the darkened spots still on both faces (forehead, nose, cheeks). The prompt mask is stored as a raster in image space, so a crop added or removed later leaves masks in place (basis for D18). Values and crop then restored. The face prompt also covered the son's face.
- **Task 7 calibration (2026-12-07), photos 1, 12, 38 reset, `LC look.photoshoot` applied, uncropped 2000 px renders:**
  - Presets: `LC look.photoshoot` round-trips (`curve.darks` and `grading.*` included, no `looks.py` fix). night, light_show and daylight had never been saved in this library (MISSING, not DIFF); saved, and all four print OK.
  - Faces: nobody in this shoot is named, so `boxes` found no face. Fixed: `face_rects` also reads `faces.unnamed`'s list as `Face<index>` (test `test_boxes_unnamed_faces`). 13 faces; the eye band sat on the eyes in all of them (no `:eyes` change).
  - `shine.hot_luma` 217 → **170**: the look's highlights −30 hold real shine at 170–190, so at 217 every face read 0 %. At 170 / min 2 %: 38 father 2.3 % `SHINE`; every other face ≤ 0.9 % (`ok`; at 160 the woman on 12 would flag at 2.5 %).
  - Mask, first try (lo 0.74, `{-0.25,-60,-30,-10}`): father 2.3 → 0.1 %, face luma −1 %, but the son's whole face fell in the range: −5 % luma, mean pixel change 4.8, fine detail −18 %. **User: "the boy's face became pale".** A wider feather (0.2) at lo 0.80 took him in again (−5 %). Strong values also left a flat grey patch on the father's forehead.
  - **Chosen (user feedback applied):** lo **0.80**, feather 0.1, values **`{"exposure":-0.10,"highlights":-30,"whites":-10,"texture":-5}`**: father 2.3 → 0.4 % (−83 %), face luma −0 %; son pixel change 0.2, detail −1 %. Variant A (`{-0.15,-40,-20,-10}`): father 0.2 %, slightly more patch. Comparisons: `$SP/cal/38-variants.jpg`, `38-variants2.jpg`.
  - Gates: `shine.min_drop_percent` 50 and `shine.max_face_drop_percent` 5 kept; new `shine.max_other_face_percent` 2 for faces under the mask that are not shiny. face-lift "Shine" now checks every face the mask covers and raises the floor in 0.03 steps (to 0.86) when an `ok` face lights up.
  - Step 4: with the final mask and crop `[0.08,0.06,0.92,0.90]` on 38, the overlay sat on the father's forehead and nose only, in place.
- **User review round 2 (2026-12-07), cmp.py pairs of 1, 12, 38 (`review/*.jpg`, `*-v2.jpg`):**
  - #1 "top needs more crop, I can see past the backdrop; the sides need trimming, but not too close to the people" → `[0.125,0.135,0.855,0.915]` (x0,y0,x1,y1), aspect 1.40, cut 43 %. 3:2 could not clear the sides without cutting feet or heads.
  - #12 "top needs more trim; the sides can be more aggressive, no person is near them" → `[0.127,0.25,0.793,1.0]`, 4:3, cut 50 %; round 3: "the left side still shows past the backdrop" (the studio in the gap behind the left tree) → `[0.20,0.333,0.793,1.0]`, 4:3, cut 60 % (`review/photo12-couple-v3.jpg`).
  - #38 "the forehead is still too shiny" → one mask per shiny face: prompt face ∩ luminanceRange 0.72 (feather 0.15) ∩ radial on the face (rx, ry 0.7 of its rect), `{exposure -0.30, highlights -60, whites -30, texture -10, saturation +15}`: father hot 1.8 → 0.1 % (175 px render), face −4 %, son 0 %. Close-up `review/photo38-forehead-v2.jpg`.
  - Written into prefs (`crop.max_cut_percent` 50, `crop.aspect` 4:3–3:2 free crops, `crop.remove` to the set's edges, `shine.mask`), edit "Look crop" steps 3 and 7, face-lift "Shine" step 2. `cropfit.py` failed under `python -I` (no `lcargs` on the path): fixed, with a test.
- **Where it lives:** LightCraft catalog (photos 1, 12, 38 carry draft 3 + crops; 38 also the `shine` mask, all undoable) and `docs/plans/photoshoot-look-proto/` (renders, comparisons, `lookcmp.py` prototype script)
- **Changed:** D1 (crop-aware comparison becomes the standard), D3/D7/D11 (tone values), D13 (shine fix added to scope)

## Global constraints

- Python 3.9-compatible (CI runs 3.9, 3.10, 3.13 on Windows/macOS/Ubuntu). Image scripts import Pillow and numpy only through `lcimg` (`from lcimg import ...`); `cropfit.py` is standard library only. Argument parsing through `lcargs.fix_argv`, as in `sbs.py`. Options that take several values are **repeated** (`-Keep R -Keep R`, argparse `action="append"`), never `nargs="+"`, because `fix_argv` keeps only the first value of a multi-value option.
- Region strings in scripts use the repo convention `x0,x1,y0,y1` (fractions, origin top-left). LightCraft's `crop` tool takes `[x0,y0,x1,y1]`, so every script that prints a crop also prints it in LightCraft order as `lc=[x0,y0,x1,y1]`. New scripts validate regions themselves (four numbers, 0 ≤ x0 < x1 ≤ 1, 0 ≤ y0 < y1 ≤ 1) instead of `lcimg.parse_region`, which exits 1 with its own text.
- Tests: new files under `tests/`, `unittest`. Image tests skip without Pillow/numpy via `HAVE_IMG` from `test_scripts`; `cropfit` tests never skip. Scripts run through `test_scripts.run(...)` (subprocess, `sys.executable -E`). One file: `python -E -m unittest discover -s tests -p test_X.py -v`. Full suite: `python -E -m unittest discover -s tests -v`. Test images are saved with `quality=95`.
- Comparison labels exactly: left `BEFORE`, right `AFTER`; the cut is shown as `cut NN%` (integer percent).
- Crop policy values: max cut 35 % (soft cap, D12); aspect `original` first (D5); person margin 0.03 of the frame's short edge; remove = studio gear, bare walls/curtains, empty floor (D4); keep = the decorated set (backdrop, trees, gift boxes, rug, furniture). The crop is applied last; every measurement uses uncropped renders (D18).
- Shine fix values (D15, recalibrated in Task 7 after the user saw the son turn pale): `mask.add kind=prompt text=face name=Shine`, then `mask.addComponent op=intersect kind=luminanceRange lo=0.80 hi=1.0`, then `mask.adjust {"exposure": -0.10, "highlights": -30, "whites": -10, "texture": -5}`.
- Commits (D10): one per task on branch `claude/lightcraft-photoshoot-look-3d30d9`, made by Opus after the task's review, staging only the task's listed files. Never push. Commit messages end with the session's Co-Authored-By line.
- Plugin version 0.3.0 → 0.4.0 in `.claude-plugin/plugin.json` (Task 5 only).

## File structure

| File | Create / Modify | Responsibility |
| --- | --- | --- |
| `scripts/cmp.py` | Create | Comparison images: `pair` (BEFORE full frame, crop outlined, cut dimmed, AFTER beside it) and `three` (named crops / uncropped panels) |
| `tests/test_cmp.py` | Create | Tests for `cmp.py` |
| `scripts/cropfit.py` | Create | Propose a crop: keep every person box + margin (boxes given or grown from face rects), drop as much avoid area as possible, original aspect, at or under the cap; report OVER_CAP / ASPECT alternatives with their rects |
| `tests/test_cropfit.py` | Create | Tests for `cropfit.py` |
| `scripts/facelift.py` | Modify | `boxes` also writes `NAME:shine` and `NAME:eyes` boxes; new `shine` subcommand: hot-pixel share per shine box (eye band left out), `SHINE` flag |
| `tests/test_shine.py` | Create | Tests for `facelift.py shine` and the new `boxes` keys |
| `preferences.example.md` | Modify | `look.photoshoot` JSON, `look.scene_map` line, new "Edit: look crop" and "Edit: shine" sections (no json fences), `review.phone_sbs` wording |
| `tests/test_looks_prefs.py` | Create | `looks.load_prefs` reads `look.photoshoot` from the example and nothing else new |
| `skills/edit/SKILL.md` | Modify | Look crop in Per-photo order (worked out at 2b, applied at 6b); look.photoshoot in Looks; skin-colour check covers photoshoot; new "## Look crop" section; review images via `cmp.py`; "On a phone" and helper lists; crop decide rule |
| `skills/face-lift/SKILL.md` | Modify | New "## Shine" section; report image via `cmp.py` |
| `skills/face-lift/worker-brief.md` | Modify | Workers make `ID-cmp.jpg` with `cmp.py pair` instead of `ID-sbs.jpg` |
| `README.md` | Modify | Layout list adds `cmp.py`, `cropfit.py` |
| `.claude-plugin/plugin.json` | Modify | Version 0.4.0 |
| `~/.claude/lightcraft/preferences.md` | Modify (user file, not committed) | Same additions as the example, approved: true |
| `docs/plans/2026-12-06-photoshoot-look.md`, `docs/plans/photoshoot-look-proto/lookcmp.py` | Commit in Task 7 | The plan and the prototype script (the prototype JPEGs stay untracked) |

## Tasks

### Task 1: `cmp.py` comparison images

**Delegate:** implement `sonnet` (`general-purpose`) · review `sonnet` · wave 1. Why this model: a well-specified Pillow script with exact outputs; the prototype `docs/plans/photoshoot-look-proto/lookcmp.py` shows the drawing.

**Files:**
- Create: `scripts/cmp.py`
- Test: `tests/test_cmp.py`

**Interfaces:**
- Consumes: `lcimg` (`Image, ImageDraw, font, save`), `lcargs.fix_argv`.
- Produces:
  - `cmp.py pair -Before B.jpg -After A.jpg [-Crop x0,x1,y0,y1] -Out OUT.jpg [-H 900]` → writes OUT and prints `saved WxH cut NN%`. Without `-Crop`, the BEFORE panel is undimmed and the line has no `cut`. `-H` is the panel height in px, with both panels scaled to it (width `round(w * H / h)`), a 16 px gap, a 44 px label bar on top and background (24,24,24).
  - `cmp.py three -Before B.jpg -Crop "Original aspect=x0,x1,y0,y1" -Crop "Chosen=x0,x1,y0,y1" -Out OUT.jpg [-H 700]` → one panel per repeated `-Crop NAME=REGION` (each cut from the unedited BEFORE image), then `Uncropped` (the whole BEFORE). Each panel is titled with its name and `cut NN%`. Prints `saved WxH`.
  - Module function `cut_percent(r) -> int` = `round(100 * (1 - (r[1]-r[0]) * (r[3]-r[2])))` for `r = [x0,x1,y0,y1]`.
  - A malformed region (see Global constraints) exits 2 with `bad crop: <text>`.
  - The output format follows `-Out`'s extension, as in `sbs.py`: `.png` gives PNG, anything else JPEG through `lcimg.save`.

**Done when:** `python -E -m unittest discover -s tests -p test_cmp.py -v` passes and the full suite still passes.

- [ ] **Step 1: Write the failing tests** in `tests/test_cmp.py` (class `Cmp`, skipped without `HAVE_IMG`). BEFORE is 800x600 grey (90,90,90) with a white square at x 350..450, y 250..350. AFTER is 680x510 solid (200,100,50). Pixel checks read a PNG output (`-Out o.png`) so JPEG chroma doesn't blur them.
  - `test_pair_size_and_cut`: `run("cmp.py","pair","-Before",b,"-After",a,"-Crop","0.1,0.95,0.1,0.95","-Out",o,"-H","300")` prints `saved 816x344 cut 28%` (400 + 16 + 400 wide, 300 + 44 high), and the file exists.
  - `test_pair_dims_outside_crop`: in the output, pixel (5, 49) is darker than 45 on every channel (grey 90 blended 60 % toward black = 36); pixel (200, 194), the centre of the white square, is ≥ 240 on every channel.
  - `test_pair_crop_outline`: pixel (200, 75), inside the 3 px outline drawn inward from the crop's top edge (panel rows 30–32, plus the 44 px bar), is yellow (R ≥ 200, G ≥ 180, B ≤ 60).
  - `test_pair_without_crop`: with no `-Crop` it prints `saved 816x344` with no `cut`, and pixel (5, 49) is within ±6 of 90.
  - `test_pair_portrait`: a 600x800 BEFORE with `-H 400` prints `saved 849x444` (BEFORE 300 px wide, AFTER `round(680*400/510)` = 533).
  - `test_three_panels`: `-Crop "Original aspect=0.1,0.9,0.1,0.9" -Crop "Chosen=0.2,0.8,0.1,0.9" -H 300` prints `saved 1132x344` (crop 640x480 → 400 px wide, crop 480x480 → 300 px, uncropped → 400 px, plus 2×16 gaps).
  - `test_cut_percent`: `cut_percent([0.04,0.91,0.13,1.0]) == 24` and `cut_percent([0,1,0,1]) == 0`.
  - `test_bad_crop_rejected`: `-Crop 0.9,0.1,0,1` exits 2 with a message containing `bad crop`.
- [ ] **Step 2: Run them and confirm they fail.** Run: `python -E -m unittest discover -s tests -p test_cmp.py -v`. Expected: FAIL (`cmp.py` missing).
- [ ] **Step 3: Implement `scripts/cmp.py`** with subcommands `pair` and `three` and `cut_percent(r)`, plus docstring usage lines in the style of `sbs.py`. Outside the crop: `Image.blend(panel, black, 0.6)`. Outline: `ImageDraw.rectangle(<crop pixel box>, outline=(255,215,0), width=3)` (Pillow draws it inward). Fonts via `lcimg.font(24)`.
- [ ] **Step 4: Run them and confirm they pass.** Run the single-file command, then `python -E -m unittest discover -s tests`. Expected: OK.
- [ ] **Step 5: Commit** (Opus, after review) `feat(scripts): cmp.py crop-aware before/after and aspect review images`, staging `scripts/cmp.py tests/test_cmp.py`.

### Task 2: `cropfit.py` crop proposal

**Delegate:** implement `sonnet` (`general-purpose`) · review `opus` · wave 1. Why this model: a small search algorithm with exact tests; the opus review guards A1.

**Files:**
- Create: `scripts/cropfit.py`
- Test: `tests/test_cropfit.py`

**Interfaces:**
- Consumes: `lcargs.fix_argv`; saved CLI outputs of `faces.person` (`{"ok": true, "result": {"confirmed": [{"photo", "rect": {x0,x1,y0,y1}}]}}`) and `faces.unnamed` (`{"ok": true, "result": {"faces": [{"photo", "rect": {...}}]}}`); the bare `result` object is accepted too. Standard library only.
- Produces:
  - CLI: `cropfit.py -W PX -H PX [-Keep R]... [-Faces FILE]... [-Id N] [-Avoid R]... [-MaxCut 35] [-Margin 0.03] [-Aspect original|free]`, each R `x0,x1,y0,y1`, each option repeatable. `-Faces` with `-Id` adds a body box (`body_box`) for every face rect of photo N in those files. Output:
    - First line: `CROP x0,x1,y0,y1 cut NN% aspect W:H avoid_left NN% lc=[x0,y0,x1,y1]` (coordinates to 3 decimals). `avoid_left` is the share of the total avoid area still inside the crop, 0 when there are no avoid boxes.
    - Then `KEEP x0,x1,y0,y1` per keep box used (given and grown), so the skill can check them on the grid.
    - Then, when relevant, `OVER_CAP needs NN% rect x0,x1,y0,y1 lc=[...]` (the least-cut original-aspect crop that leaves no avoid area exceeds `-MaxCut`; the rect is that crop) and/or `ASPECT free rect x0,x1,y0,y1 cut NN% avoid_left NN% lc=[...]` (a free-aspect crop within the cap leaves less avoid area than the original-aspect one).
    - Exit 0 with a result; no keep box at all exits 2 with `no keep box`. The margin is clamped to the frame, so a keep box always fits. A malformed region exits 2 with `bad region: <text>`.
  - Module functions:
    - `fit(w, h, keep, avoid, max_cut=35, margin=0.03, aspect="original") -> dict` with keys `rect` ([x0,x1,y0,y1]), `cut` (int), `avoid_left` (int), `over_cap` (`{"rect", "cut"}` or None) and `aspect_alt` (`{"rect", "cut", "avoid_left"}` or None).
    - `body_box(rect) -> [x0,x1,y0,y1]` for a face rect dict (w, h its size): x0 − 1.2w … x1 + 1.2w, y0 − 0.6h … y1 + 7.5h, clamped to 0..1.
    - `face_rects(paths, photo) -> list` of rect dicts for that photo. Each file is a saved CLI output `{"ok", "command", "result": {...}}` (unwrapped with `d.get("result", d)`, as `people.py` does), holding `confirmed[]` (faces.person) or `faces[]` (faces.unnamed). A file with `"ok": false` or neither list exits 2 with `bad faces file: <path>`.

**Done when:** `python -E -m unittest discover -s tests -p test_cropfit.py -v` passes and the full suite still passes.

- [ ] **Step 1: Write the failing tests** in `tests/test_cropfit.py` (class `CropFit`, `import cropfit` after `sys.path.insert(0, SCRIPTS)`, not skipped without `HAVE_IMG`). Frame 4608x3072 unless noted; float checks use `assertAlmostEqual(..., places=3)` or a 1e-3 tolerance.
  - `test_keep_always_inside`: keep `0.2,0.8,0.1,0.95`, avoid `0,0.08,0,1`. The rect contains the keep box grown by the margin (0.03 × 3072 px, as a fraction of each axis, clamped), and `rect[0] >= 0.08 - 1e-3`.
  - `test_original_aspect`: same input; `(rect[1]-rect[0])*4608 / ((rect[3]-rect[2])*3072)` is within 0.01 of 1.5.
  - `test_cap_respected`: keep `0.4,0.6,0.4,0.6`, avoid `0,0.3,0,1` and `0.7,1,0,1`. `cut <= 35`; `over_cap["cut"]` is 84 ± 1 (width ≤ 0.4 ⇒ scale 0.4); `over_cap["rect"]` lies within x 0.3–0.7 (± 1e-3) and contains the keep box plus margin.
  - `test_no_avoid_means_no_crop`: keep only ⇒ rect `[0,1,0,1]`, `cut == 0`, `avoid_left == 0`.
  - `test_keep_touching_edge`: keep `0.0,0.3,0.5,1.0`, avoid `0.7,1,0,0.2` ⇒ `rect[0]` ≈ 0 and `rect[3]` ≈ 1.
  - `test_full_frame_keep`: CLI with keep `0,1,0,1`, `-Margin 0.05`, avoid `0,0.1,0,1` exits 0 with `cut 0%`.
  - `test_bad_region_exit`: keep `0.5,0.2,0,1` exits 2 and prints `bad region`.
  - `test_aspect_alternative`: keep `0.05,0.95,0.3,0.7`, avoid `0,1,0,0.25` and `0,1,0.8,1` ⇒ `aspect_alt` is set, its `cut <= 35` and its `avoid_left` is lower than the main result's.
  - `test_cli_line`: the first CLI line matches `^CROP \d\.\d{3},\d\.\d{3},\d\.\d{3},\d\.\d{3} cut \d+% aspect 3:2 avoid_left \d+% lc=\[`; with the `test_cap_respected` input a line matches `^OVER_CAP needs 8[345]% rect `.
  - `test_repeated_options`: CLI with `-Keep 0.1,0.3,0.3,0.9 -Keep 0.6,0.8,0.3,0.9 -Avoid 0,0.05,0,1 -Avoid 0.95,1,0,1` prints two `KEEP` lines, `avoid_left 0%`, and a CROP rect containing both keep boxes.
  - `test_body_box`: `body_box({"x0":0.45,"x1":0.55,"y0":0.2,"y1":0.3})` ≈ `[0.33,0.67,0.14,1.0]` (y1 0.3 + 0.75 clamps); `body_box({"x0":0.45,"x1":0.55,"y0":0.1,"y1":0.15})` has y1 ≈ 0.525; a face at `x0 0.0` clamps to 0.
  - `test_faces_files`: a `faces.unnamed` file (wrapped `{"ok": true, "command": "faces.unnamed", "result": {"faces": [...]}}`, faces on photos 7 and 8) and a `faces.person` file (wrapped, `result.confirmed`, one face on photo 7); `face_rects([...], 7)` returns 2 rects; the CLI with `-Faces` both files `-Id 7` prints two `KEEP` lines. `test_faces_not_ok`: a file with `"ok": false` exits 2 with `bad faces file`.
  - `test_portrait_frame`: `-W 3072 -H 4608` with keep `0.3,0.7,0.3,0.9` prints `aspect 2:3`.
  - `test_speed`: the `test_aspect_alternative` input through the CLI finishes in under 2 s.
- [ ] **Step 2: Run them and confirm they fail.** Run: `python -E -m unittest discover -s tests -p test_cropfit.py -v`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement `scripts/cropfit.py`.**
  - Work on an integer grid of 0.005 (200 steps per axis) to avoid float drift.
  - Main search: scale `s` from 1.00 down to `sqrt(1 - max_cut/100)`; for each, only positions whose rect contains the union of keep+margin boxes and lies inside the frame (so x0 ≤ keep x0 and x1 ≥ keep x1, the same for y). Minimise (avoid_left, −area): the least leftover avoid area wins, then the largest crop.
  - `over_cap`: only when the main result has avoid_left > 0; the least-cut original-aspect crop with avoid_left 0, searching scales down to 0.2 without the cap; None if none exists.
  - `aspect_alt`: only when the main result has avoid_left > 0; independent width and height on the same grid, under the same cap, same containment; set only if its avoid_left is lower.
  - Aspect label: the frame's reduced ratio (`3:2`, `2:3`; otherwise `W:H` rounded to 2 decimals).
- [ ] **Step 4: Run them and confirm they pass**, then the full suite. Expected: OK.
- [ ] **Step 5: Commit** (Opus, after review) `feat(scripts): cropfit.py proposes a person-safe crop within a cut cap`, staging `scripts/cropfit.py tests/test_cropfit.py`.

### Task 3: `facelift.py shine`

**Delegate:** implement `sonnet` (`general-purpose`) · review `sonnet` · wave 1. Why this model: one subcommand and two extra box keys, following the file's existing `boxes` / `gains` patterns.

**Files:**
- Modify: `scripts/facelift.py` (in `cmd_boxes`: two more keys per face; new `cmd_shine`; an argparse subparser next to `gains`; docstring lines for `NAME:shine`, `NAME:eyes` and the `shine` usage)
- Test: `tests/test_shine.py`

**Interfaces:**
- Consumes: the BOXES.json format (`{"501": {"Ana": "x0,x1,y0,y1", "Ana:ckL": ..., "bg1": ...}}`), `folder_suffix` (unchanged), `lcimg.load_rgb`, `lcimg.gray`.
- Produces:
  - `facelift.py boxes` also writes, for each face rect `r` (w, h its size): `NAME:shine` = x `r.x0 + 0.15w … r.x0 + 0.85w`, y `r.y0 + 0.05h … r.y0 + 0.80h` (forehead to upper lip) and `NAME:eyes` = x `0.10w … 0.90w`, y `0.30h … 0.48h` (the eye band, left out of the shine count). It adds them to a face kept from an earlier run when they are missing. Other subcommands ignore them (they contain `:`).
  - `facelift.py shine BOXES.json --images DIR[:SUF] [--ids A-B] [--hot 217] [--min 2.0]`, reading `DIR/ID-SUF.jpg` with `folder_suffix` (SUF defaults to the folder name, as in `gains`). One line per `NAME:shine` key: `ID NAME hot N.N% blown N.N% SHINE`, or `... ok`. Counted pixels: inside `NAME:shine` and outside `NAME:eyes` (when present). Hot = share with luma ≥ `--hot`; blown = any channel at 255. A face with no `:shine` key prints `ID NAME no shine box (re-run boxes)`. Final line: `SHINE n of m faces`.

**Done when:** `python -E -m unittest discover -s tests -p test_shine.py -v` passes and the full suite still passes.

- [ ] **Step 1: Write the failing tests** (class `Shine`, `HAVE_IMG`). Image `501-after.jpg`, 400x400 skin (190,140,110), saved at quality 95, the A and E patches on the 8 px grid. Boxes (written directly to the JSON):
  - A: `A:shine` `0.1,0.4,0.1,0.4` (120x120), `A:eyes` `0.1,0.4,0.3,0.35` (120x20), so 12000 px counted; a 24x24 (245,240,235) patch at x 48–72, y 48–72.
  - E: `E:shine` `0.6,0.9,0.1,0.4`, `E:eyes` `0.6,0.9,0.2,0.3`; an 80x32 (250,250,250) patch at x 264–344, y 88–120, entirely in the eye band.
  - G: `G:shine` `0.45,0.55,0.1,0.4` (40x120 = 4800 px, no eyes key); a 4x4 (255,255,255) glint at x 184–188, y 96–100.
  - B: `B:shine` `0.6,0.9,0.6,0.9`, plain skin.
  - Plus `A`, `A:ckL` and `bg1` keys with any region.
  - `test_shine_flagged`: A's line has hot between 4.3 and 5.3 (576 / 12000 = 4.8 %) and ends `SHINE`.
  - `test_eye_band_ignored`: E's line has `hot 0.0%` and ends `ok`.
  - `test_glint_only_ok`: G (16 px = 0.3 %) ends `ok`.
  - `test_plain_ok`: B's line has `hot 0.0%` and ends `ok`.
  - `test_summary`: the last line is `SHINE 1 of 4 faces`.
  - `test_min_flag`: `--min 6` makes A `ok`.
  - `test_only_shine_keys`: there are exactly 4 face lines (no line for `A`, `A:ckL` or `bg1`).
  - `test_images_suffix`: `--images DIR:after` reads `501-after.jpg`; `--images DIR` without a suffix looks for `501-<dirname>.jpg` and prints a skip line, as `gains` does.
  - `test_boxes_adds_shine_keys`: `facelift.py boxes` with a `faces-Ana.json` (`result.confirmed`, photo 501, rect `{x0 0.4, x1 0.5, y0 0.2, y1 0.4}`) writes `Ana:shine` ≈ `0.415,0.485,0.21,0.36` and `Ana:eyes` ≈ `0.41,0.49,0.26,0.296`; a second run without `--replace` keeps `Ana` and still has both keys.
- [ ] **Step 2: Run and confirm FAIL.** Run: `python -E -m unittest discover -s tests -p test_shine.py -v`.
- [ ] **Step 3: Implement** the two `boxes` keys and `cmd_shine` in `scripts/facelift.py`, reusing `wanted`, `region` and `folder_suffix`.
- [ ] **Step 4: Run and confirm PASS**, then the full suite, including the existing `Gains` and `Boxes` tests.
- [ ] **Step 5: Commit** (Opus, after review) `feat(face-lift): shine measure per face`, staging `scripts/facelift.py tests/test_shine.py`.

### Task 4: Preferences example

**Delegate:** implement `haiku` (`general-purpose`) · review `sonnet` · wave 1. Why this model: exact text insertions plus one small test.

**Files:**
- Modify: `preferences.example.md` (after `look.daylight` in "## Edit: looks", lines 31-59; new sections just before "## Edit: exposure"; "## Review" at 99-102)
- Test: `tests/test_looks_prefs.py`

**Interfaces:**
- Produces (the exact preference keys later tasks read). **No json fence anywhere except `look.photoshoot`'s own** (`looks.load_prefs` would read a later fence as a look; see Context):
  - `look.photoshoot` (studio or set photoshoot: dramatic, with a look crop and the shine check), `approved: false` in the example. JSON fence = the draft 3 values: `{"light.exposure": 0.2, "light.contrast": 38, "light.highlights": -30, "light.shadows": 0, "light.whites": 18, "light.blacks": -32, "curve.darks": -6, "effects.clarity": 18, "effects.dehaze": 12, "color.vibrance": 14, "color.saturation": -6, "vignette.amount": -42, "vignette.midpoint": 38, "vignette.feather": 75, "grading.shadows.hue": 215, "grading.shadows.sat": 15, "grading.highlights.hue": 40, "grading.highlights.sat": 18}`
  - A new `look.scene_map` bullet: `- indoor studio session with a built set or backdrop: \`look.photoshoot\``
  - `## Edit: look crop`, one bullet each:
    - `crop.looks`: `look.photoshoot`
    - `crop.max_cut_percent`: 35 (soft: more goes to review)
    - `crop.aspect`: original (another aspect goes to review)
    - `crop.person_margin`: 0.03
    - `crop.remove`: studio gear (softboxes, light stands, cabinets, ceiling rig, cables), bare walls and curtains beyond the set, empty floor
    - `crop.keep`: the decorated set (backdrop, trees, gift boxes, rug, furniture)
    - `crop.approved`: false
  - `## Edit: shine`, one bullet each, values inline like the `lift.mask.*` bullets:
    - `shine.looks`: `look.photoshoot`
    - `shine.hot_luma`: 217
    - `shine.min_percent`: 2
    - `shine.min_drop_percent`: 50 (the fix must at least halve the hot share)
    - `shine.max_face_drop_percent`: 5 (face-box mean luma may drop at most this much)
    - `` `shine.mask`: `{"exposure": -0.25, "highlights": -60, "whites": -30, "texture": -10}` `` on a `kind=prompt text=face` mask ∩ `luminanceRange 0.74–1.0`, approved: false
  - The `review.phone_sbs` bullet text becomes: `true (also make a BEFORE | AFTER image per photo for phones, with cmp.py pair; the crop is outlined)`
- [ ] **Step 1: Failing tests** in `tests/test_looks_prefs.py` (class `LooksPrefs`, standard library only, `import looks` after `sys.path.insert(0, SCRIPTS)`):
  - `test_photoshoot_loaded`: `looks.load_prefs(<repo>/preferences.example.md)` returns `look.photoshoot` with 18 keys, `light.blacks == -32.0` and `grading.shadows.hue == 215.0`; `look.night` still has its 13 keys (A3).
  - `test_no_extra_looks`: the returned look names are exactly night, light_show, daylight and photoshoot (`look.scene_map` and the `shine.*` / `crop.*` bullets are not looks).
  - Run `python -E -m unittest discover -s tests -p test_looks_prefs.py -v`: FAIL.
- [ ] **Step 2: Edit `preferences.example.md`** with the text above, in the same bullet style as `look.daylight` and the `lift.mask.*` bullets.
- [ ] **Step 3: Run the test: PASS**, then the full suite.
- [ ] **Step 4: Commit** (Opus, after review) `feat(prefs): photoshoot look, look crop and shine preferences`, staging `preferences.example.md tests/test_looks_prefs.py`.

### Task 5: Edit skill, README, version

**Delegate:** implement `sonnet` (`general-purpose`) · review `opus` · wave 2. Why this model: prose edits to a long procedure, following an exact outline; Opus reviews because every run follows this file.

**Files:**
- Modify: `skills/edit/SKILL.md` (helper lists near 47-50 and 109-114; Per-photo order 219-236; Looks 238-368 incl. "Skin colour check" at 267; a new section after Straightening, which ends at 723; Showing results 858-940 incl. "On a phone" at 915)
- Modify: `README.md` (Layout list 82-107), `.claude-plugin/plugin.json:3`

**Interfaces:**
- Consumes: `cmp.py pair|three` (Task 1), `cropfit.py` with `-Faces/-Id/-Keep/-Avoid` and its `CROP` / `KEEP` / `OVER_CAP` / `ASPECT` lines (Task 2), `facelift.py shine` (Task 3), the prefs keys `crop.*`, `shine.*` and `look.photoshoot` (Task 4).
- Produces: the procedure Task 8 follows.

**Done when:** a reviewer can follow the new sections end to end with no undefined name, and `python -E -m unittest discover -s tests` passes.

- [ ] **Step 1: Per-photo order.**
  - After step 2 insert `2b. **Look crop: work it out**, if the photo's look is in \`crop.looks\` (see Look crop). Don't apply it yet: every measurement below uses uncropped renders, because face boxes are full-frame fractions.`
  - In step 4 add: "then `lightcraft:face-lift` Shine, when the look is in `shine.looks`."
  - After step 6 insert `6b. **Look crop: apply** the rect from 2b with \`crop\` (masks stay put; they are stored in image space). Then the after render.`
  - In step 7 add: "Keep the uncropped `after2k` render for measurements; `ID-after.jpg` for the card is the cropped render."
  - In step 6 / "Clipping check" add: on a look-crop photo, every whole-frame check (clipping, blown share, mean) runs on the uncropped render with `-Region <CROP rect from 2b>`, so studio gear that the crop removes (softbox, lamps) never triggers a clip fix or a card. Face and background boxes keep their full-frame fractions.
- [ ] **Step 2: Looks.**
  - Add `look.photoshoot` to the list of looks, with one line: studio/set photoshoots; dramatic tone; it comes with Look crop and the shine check (lightcraft:face-lift "Shine").
  - Add to "Classify by the light, not the place": "An indoor studio session with a built set or backdrop (studio lights or stands at the edges) is a photoshoot: `look.photoshoot`."
  - Change the heading and first line of "Skin colour check after a night or light-show look" to cover `look.photoshoot` too (its dehaze, grading and −6 saturation can shift skin), with the same `gains … --no-cover` command on uncropped `before2k` / `after2k` renders, run after the shine fix.
- [ ] **Step 3: A new `## Look crop` section** after Straightening:
  1. **Straightened photos:** if step 2 straightened the photo, skip cropfit and card it ("Crop by hand?"); straightening already crops, and a look crop must stay inside that crop.
  2. **Person boxes (every person, own or stranger):** save `faces.unnamed limit=20000` and `faces.person name=<n>` for each of `people.own` once per run (as Cull and Export do), and pass them all with `-Faces <file> … -Id ID`. `cropfit.py` grows each face rect to a body box. Draw its `KEEP` lines on an `M grid` 1000 px render of the unedited photo; extend a box that misses a foot, hand or seat edge, and add a `-Keep` box for anyone with no face rect (back turned, hidden face). Coordinates are full-frame fractions.
  3. **Avoid boxes:** from the same grid, one `-Avoid` box per thing in `crop.remove` that is in frame. Nothing from `crop.keep` is ever an avoid box.
  4. `-W` / `-H` are the unedited render's size or the photo's pixel size (only the ratio matters). Run `LCX cropfit.py -W <w> -H <h> -Faces … -Id ID [-Keep R]… [-Avoid R]… -MaxCut <crop.max_cut_percent> -Margin <crop.person_margin>` (each box its own repeated option).
  5. With no avoid boxes, no crop. Otherwise remember the `CROP` line's rect and `lc=[...]` for step 6b, and check it now: apply it with `crop`, render at 1000 px, Read it, then `crop reset=true` until 6b.
  6. **Never cut a person:** in that render, look at every edge for a cut head, hand, foot or body. If someone was missed or a box was short, fix the boxes and run step 4 again. Never change the rect by hand.
  7. **`OVER_CAP` or `ASPECT`:** keep the in-cap, original-aspect rect for 6b, and card the photo with `LCX cmp.py three -Before ID-before.jpg -Crop "Original aspect=<CROP rect>" -Crop "Chosen=<OVER_CAP rect, else ASPECT rect>" -Out ID-aspect.jpg`. The decide is "Which crop for this photo?", options "Original aspect", "Chosen", "Uncropped" (group "Needs the user").
  8. Record `crop=<x0,x1,y0,y1> cut=NN%` on the photo's done line in `edits.jsonl`.
- [ ] **Step 4: Showing results.**
  - In the worker step, every card gets `LCX cmp.py pair -Before ID-before.jpg -After ID-after.jpg [-Crop <rect>] -Out ID-cmp.jpg` as the first entry of `crops`: `["ID-cmp.jpg","Before | after (crop outlined, cut NN%)"]`. `-Crop` only when the photo was cropped.
  - Rewrite the "On a phone" standard output: the worker makes `ID-cmp.jpg` (the same file) instead of `ID-sbs.jpg`; `sbs.py -Region` stays only for same-geometry close-ups (a face, a sign) of uncropped renders.
  - Change the decide rule "a crop over 5 %" to: "a crop over 5 % **that no look crop policy covers** (a Look crop within `crop.max_cut_percent` and in the original aspect needs no decide)".
- [ ] **Step 5: Helper lists.** Add `cmp.py` to the image helpers that run only through `M` / `LCX` (around line 49) and `cropfit.py` to the standard-library list run with `python -I` (it needs no Pillow; `LCX` also works). Add both to the helper list at 109-114 with their usage lines.
- [ ] **Step 6: New looks.** Add: "Show a new look's sample as `cmp.py pair` images (left/right, crop outlined), never only inside LightCraft."
- [ ] **Step 7: README and version.** Add `cmp.py` and `cropfit.py` to the Layout list with one-line descriptions, and set `"version": "0.4.0"` in `.claude-plugin/plugin.json`.
- [ ] **Step 8: Run the full suite** (OK). Opus commits after review: `feat(edit): look crop step, photoshoot look, cmp.py review images (0.4.0)`, staging `skills/edit/SKILL.md README.md .claude-plugin/plugin.json`.

### Task 6: Face-lift shine

**Delegate:** implement `sonnet` (`general-purpose`) · review `sonnet` · wave 2. Why this model: one new section plus small edits, following an exact outline.

**Files:**
- Modify: `skills/face-lift/SKILL.md` (a new "## Shine" before "## Report" at 634; one line in "When to lift" at 98; Report at 634-648)
- Modify: `skills/face-lift/worker-brief.md` (line 51: `ID-sbs.jpg` → `ID-cmp.jpg` with `cmp.py pair`)

**Interfaces:**
- Consumes: `facelift.py boxes` (now with `NAME:shine` / `NAME:eyes`) and `facelift.py shine` (Task 3), the `shine.*` prefs (Task 4), `cmp.py pair` (Task 1), and the existing Path A mask steps (seg wait, coverage check).

**Done when:** the section names every command and value, and the full suite passes.

- [ ] **Step 1: The "## Shine" section:**
  - It runs when the photo's look is in `shine.looks`, after any lift, on **uncropped** renders (the edit skill applies its look crop afterwards).
  - **Measure:** `LCX facelift.py shine boxes.json --images "$SP/after2k:after" --ids ID --hot <shine.hot_luma> --min <shine.min_percent>`. Re-run `facelift.py boxes` first if a face has no `:shine` box.
  - **For each photo with a `SHINE` face:** make a separate mask, even if a lift mask already covers the person (the shine fix must not change the lift's values). One mask per photo covers all its faces: `mask.add kind=prompt text=face name=Shine`. Wait as in Path A, then run `mask.addComponent op=intersect kind=luminanceRange lo=0.74 hi=1.0` and `mask.adjust` with the `shine.mask` values.
  - **Coverage check:** use the colour overlay as in Path A step 3; only forehead, nose and cheek hot spots should light up. Then set the real values and confirm them with `develop.get`.
  - **Re-measure** on a new uncropped `after2k`: each SHINE face's hot % must drop by at least `shine.min_drop_percent`, and its face-box mean luma (`gains` on the same renders) must not drop by more than `shine.max_face_drop_percent` (A2). If either fails, delete the mask and card the photo with both numbers.
  - **Card crop:** a `sbs.py` face close-up of the uncropped before / after renders (same geometry), titled "Shine before | after".
  - **Gate:** if `shine.mask` isn't approved, show the first photo and wait (the same gate as `lift.mask.*`).
- [ ] **Step 2:** In "When to lift", add one line: shine is a separate check (see Shine) and is never a reason to lift.
- [ ] **Step 3:** In Report, say the before/after image is `cmp.py pair` (crop outlined when the edit skill cropped), and that lift and shine measurements use uncropped renders.
- [ ] **Step 4:** In `worker-brief.md`, replace the `ID-sbs.jpg` line with `ID-cmp.jpg` made by `LCX cmp.py pair` (lightcraft:edit, "On a phone").
- [ ] **Step 5:** Full suite (OK). Opus commits after review: `feat(face-lift): shine check and fix, cmp.py in the report`, staging `skills/face-lift/SKILL.md skills/face-lift/worker-brief.md`.

### Task 7: Live set-up and calibration

**Delegate:** implement `opus` (inline) · review `sonnet` · wave 3. Why this model: needs the open LightCraft session and judgment on real photos.

**Files:**
- Modify: `~/.claude/lightcraft/preferences.md` (a user file: first back it up to `preferences.md.bak-photoshoot`; not committed)
- Commit: this plan file and `docs/plans/photoshoot-look-proto/lookcmp.py`

**Done when:** `looks.py presets` prints OK for `LC look.photoshoot` and every other look, the shine thresholds and gate values are calibrated and recorded under **Prototype**, and the docs commit is made.

- [ ] **Step 1:** Copy the Task 4 additions into the user's preferences, with `approved: true` for `look.photoshoot`, `crop.approved` and `shine.mask` (D11, D12, D15). Step 2's `looks.py presets` output must list exactly the user's existing looks plus `look.photoshoot`.
- [ ] **Step 2: Preset round-trip.**
  - Run `preset.saveRecipe name="LC look.photoshoot" group="lightcraft"` with the look's 18 values, then `preset.export` and `python -I looks.py presets "$PREFS" looks.lcpreset`. It must print OK for every look (A3: night, light_show and daylight still OK).
  - Check that `curve.darks` and the `grading.*` keys are in the export and match. If they are missing or nested differently, or extra default keys show as DIFF: fix `looks.py`'s key mapping with a test in `tests/test_looks_prefs.py` (Opus inline, sonnet review), committed as `fix(looks): curve and grading keys in presets`. If `saveRecipe` rejects the keys, tell the user and apply the look with `set_develop` instead (G2 then needs their decision).
- [ ] **Step 3: Calibrate shine.**
  - `develop.reset ids=[1,12,38]` (removes the prototype crops and mask), then apply `look.photoshoot` to all three.
  - Save `faces.unnamed` / `faces.person` outputs, make face boxes for 1, 12 and 38 with `facelift.py boxes` (with the new `:shine` / `:eyes` keys), draw them and check the eye band sits on the eyes; adjust the `:eyes` fractions in `facelift.py` (with its test) if not.
  - Export uncropped `after2k` renders and run `facelift.py shine`. Expected: the father on 38 is `SHINE`, both faces on 12 are `ok`, and the faces on group photo 1 are judged by eye against their lines.
  - Run the full fix on 38 and on one more `SHINE` face (or, if there is none, on 38's son), re-render, and record hot % and face-box mean luma before and after. Set `shine.min_drop_percent` and `shine.max_face_drop_percent` so the approved fix passes where it looked right, and record the numbers under **Prototype**.
  - If the thresholds change, update both preference files (the example in a small follow-up commit). If the `:eyes` fractions change, commit `fix(face-lift): eye band from calibration`, staging `scripts/facelift.py tests/test_shine.py`, after a `sonnet` review.
- [ ] **Step 4: Mask under a later crop** (D18). Checked once in planning: photo 38's shine mask, made under a crop, stayed on both faces when the crop was reset. After Step 3's fix on 38 (mask first, then crop), re-check with an overlay render of the cropped photo; if the mask moves, stop and tell the user before Task 8.
- [ ] **Step 5:** The reviewer (`sonnet`) checks the preference file diff against Task 4's text, the `looks.py presets` output and the calibration numbers.
- [ ] **Step 6:** Commit `docs: photoshoot look plan and prototype script`, staging this plan file and `docs/plans/photoshoot-look-proto/lookcmp.py` only.

### Task 8: Run on the 45 photos

**Delegate:** implement `opus` (inline orchestration; workers as the edit skill assigns them) · review: the user via the review page, plus `looks.py check` · wave 4. Why this model: a full lightcraft:edit run with judgment calls on each photo.

**Done when:**
- All 45 photos carry the look, plus either a crop or a card explaining why not, plus the shine fix where it measured `SHINE`.
- `looks.py check` prints `BAD 0`.
- The review page is open for the user, with one card per photo.

- [ ] **Step 1:** Reset photos 1, 12 and 38 again with `develop.reset ids=[1,12,38]`, so the run treats all 45 alike.
- [ ] **Step 2:** Find the shoot: `query_photos` for capture date 2026-11-30 and camera ILCE-7M4; expect 45 ids. If the count differs, ask the user before going on.
- [ ] **Step 3:** Run lightcraft:edit on those ids, following the updated skill: Classify (photoshoot) → Look crop worked out → look via preset → face-lift (lift + Shine) → skin colour check → clipping check → Look crop applied → cards with `cmp.py`.
- [ ] **Step 4:** Run `looks.py check` on every photo's `develop.get`; expect `BAD 0`.
- [ ] **Step 5:** Build the review page (`review.py ... --title "Photoshoot look review"`), open it, and send the user the `cmp.py` image of every photo that has a decide.

## Review focus

1. A person touching the frame edge in the original → `cropfit.py` keeps that edge rather than failing (Task 2 `test_keep_touching_edge`).
2. A photo with no avoid boxes (a tight portrait) → no crop and no card question (Task 2 `test_no_avoid_means_no_crop`; Task 5 Step 3.5).
3. Portrait frames (2:3) → the aspect label and cut maths still hold (Task 2 `test_portrait_frame`, Task 1 `test_pair_portrait`).
4. Glasses glints or bright eye whites but no skin shine → stays `ok` (Task 3 `test_glint_only_ok`, `test_eye_band_ignored`).
5. Running the edit skill on a shoot that isn't a photoshoot → no crop step and no shine check (gated by `crop.looks` / `shine.looks`), so the other looks behave as before (A3; the Task 5 and Task 6 reviewers check the gate text).
6. Measurements never mix cropped and uncropped renders (D18; the Task 5 and Task 6 reviewers check every `after2k` / `gains` / `shine` use).

## Verification

- [ ] Full test suite: `python -E -m unittest discover -s tests -v`, expected `OK` (skips only where Pillow/numpy or bash are missing).
- [ ] G1: `looks.load_prefs` on both preference files returns `look.photoshoot` and no other new look (Task 4 test; Task 7 Step 1).
- [ ] G2: `presets.list` shows `LC look.photoshoot` in group lightcraft, and `looks.py presets` prints OK (Task 7 Step 2).
- [ ] G3: every Task 8 photo's `edits.jsonl` line has `crop=… cut=NN%` with NN ≤ 35, or has a card with the three-panel image. The comparisons show no studio gear left in the kept frame.
- [ ] G4: the Task 8 report shows `facelift.py shine` before/after numbers, and every fixed SHINE face meets `shine.min_drop_percent` and `shine.max_face_drop_percent`.
- [ ] G5: `cmp.py` exists and is tested; `grep -n "cmp.py" skills/edit/SKILL.md skills/face-lift/SKILL.md skills/face-lift/worker-brief.md` shows it in review, "On a phone", report and new-look approval.
- [ ] G6: 45 cards on the review page.
- [ ] A1: every cropped photo's CROP rect contains all its `KEEP` boxes (cropfit output), and a look through all `cmp.py` images finds no cut heads, hands or feet.
- [ ] A2: the skin-colour check (`facelift.py gains … --no-cover` on uncropped `before2k` / `after2k`) shows no `COLOUR` flag caused by the look or the shine fix, and every shine re-measure passes `shine.max_face_drop_percent`.
- [ ] A3: `git diff main -- preferences.example.md` changes no line of `look.night`, `look.light_show` or `look.daylight`; `test_no_extra_looks` passes; `looks.py presets` is still OK for them.
- [ ] Manual check: the user opens the review page and the `cmp.py` images and answers each card.
- [ ] Whole-branch review with review-code-loop (`sonnet`).

## Risks and open questions

- Shine calibration (Task 7) rests on one shiny face (38's father, 2.3 % at 170) and one child: the 0.80 floor and the 0.83/0.86 raise steps are not measured on other photos. Task 8's cards (every face under a mask shown) are the check; recalibrate if a card shows a missed shine or a changed face.

- Body boxes are grown from face rects by a fixed rule plus a grid check, so a missed limb is the main A1 risk. Mitigation: `KEEP` boxes drawn on the grid, the render check in Look crop step 6, and the user sees every crop outlined in its comparison.
- SAM 3 runs on the CPU here (about 85 s per prompt mask), so the shine fix on 45 photos is slow. Mitigation: only photos with a `SHINE` face get a mask, and one mask per photo covers all its faces.
- The shine thresholds (luma 217, 2 %) and the eye band come from one photo. Mitigation: Task 7 calibrates them on photos 1, 12 and 38 and sets the re-measure gate from measured numbers.
- The preset round-trip of `curve.darks` and `grading.*` is untested. Mitigation: Task 7 Step 2 checks it, with a `looks.py` fix as contingency.
- Added beyond the decisions, for the user to accept or cut: the `ASPECT` alternative search in `cropfit.py` (it feeds D5's review panels), the `-Faces` body-box growth (D19, from review), `shine.min_drop_percent` / `shine.max_face_drop_percent` (from review), and the plugin version bump to 0.4.0 (repo convention).
- Straightened photos skip the automatic look crop and get a card (rare for tripod studio shots).
- The prototype edits on photos 1, 12 and 38 stay in the catalog until Task 7 Step 3 resets them.

## Review

<!-- From Phase 6: the review-plan-loop report. One "Run" block per Phase 6 run, newest last; the Phase 8 gate reads the latest. -->

### Run 1

- **Rounds:** 3/5 · **Reviewer:** `opus`, agent ID `aed0811884f67c744` · **Verdict:** APPROVED
- **Unresolved Critical/Important findings and disagreements:** none

| ID | Severity | Summary | Action |
| --- | --- | --- | --- |
| R1-1 | Critical | Crop at 2b would make every measurement read cropped renders while face boxes are full-frame | Fixed: D18, crop worked out at 2b, applied last (6b); mask-under-crop verified live on photo 38 |
| R1-2 | Critical | A `shine.mask` json fence would be parsed as `look.scene_map` by `looks.load_prefs` | Fixed: `shine.mask` inline, no fence; regex documented in Context; `test_no_extra_looks` |
| R1-3 | Important | `-m unittest tests.test_X` fails (no `tests/__init__.py`) | Fixed: `discover -s tests -p test_X.py` everywhere |
| R1-4 | Important | `fix_argv` breaks multi-value options | Fixed: repeated options with `action=append`; `test_repeated_options` |
| R1-5 | Important | `test_cap_respected` unreachable with over-cap search to scale 0.5 | Fixed: search to 0.2; test expects 84 ± 1 |
| R1-6 | Important | OVER_CAP gave no rect for the three-panel "Chosen" | Fixed: `over_cap {rect, cut}`, printed rect, Chosen rule stated |
| R1-7 | Important | `parse_region` exit text/code contradicts tests | Fixed: own validation, exit 2 `bad crop` / `bad region`; cropfit stdlib-only |
| R1-8 | Important | Shine image suffix contradictory | Fixed: `folder_suffix`, `--images DIR:after`, `test_images_suffix` |
| R1-9 | Important | Face box misses forehead shine and includes eyes | Fixed: `NAME:shine` minus `NAME:eyes`; eye-band test; calibrate on 1/12/38 |
| R1-10 | Important | Skin-colour check didn't cover photoshoot | Fixed: Task 5 Step 2 extends it |
| R1-11 | Important | Shine re-measure gate unverified, likely too strict | Fixed: `shine.min_drop_percent` / `shine.max_face_drop_percent`, calibrated in Task 7 |
| R1-12 | Important | No person boxes for unnamed people | Fixed: D19, `cropfit -Faces/-Id`, `body_box`, `face_rects` (faces.unnamed rects verified live) |
| R1-13 | Important | Parallel subagent commits race | Fixed: Opus commits per task, staging listed files only |
| R1-14 | Important | worker-brief, "On a phone", helper lists still sbs.py | Fixed: Tasks 5 and 6 cover them |
| R1-15 | Important | Preset round-trip of curve/grading keys unverified | Fixed: Task 7 Step 2 check with looks.py contingency |
| R1-16..R1-27 | Minor | Straightened frames, blend/outline spec, JPEG tolerance, float grid, speed, wording, portrait size, Task 8 ids, docs commit, `-Label`, Shine in per-photo order | Fixed |
| R2-1 | Important | body_box width spec vs test mismatch | Fixed: x0 − 1.2w … x1 + 1.2w |
| R2-2 | Important | Wrapped CLI output not unwrapped for faces.unnamed; ok:false unnoticed | Fixed: unwrap both, exit 2 on ok:false, wrapped-shape tests |
| R2-3 | Important | Clipping check on uncropped renders would react to cropped-away gear | Fixed: whole-frame checks use `-Region <CROP rect>` |
| R2-4..R2-11 | Minor | Body height, looks.py command, mask re-check placement, eye-band commit, output format, -W/-H source, wording | Fixed |
| R3-1 | Minor | Task 7 mask re-check listed before the mask exists | Fixed: steps swapped (calibrate is Step 3, re-check Step 4) |

**Deferred Minor findings:** none
