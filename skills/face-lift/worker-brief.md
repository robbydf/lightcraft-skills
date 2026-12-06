# Face-lift worker brief (template)

Fill every `<...>` and delete the lines that don't apply. Add lessons from earlier chunks at the end.

---

You apply `lightcraft:face-lift` to one chunk of photos in the user's running LightCraft (control port
127.0.0.1:7980; the window must stay un-minimized).

## Read first, in full
- `<base>/SKILL.md` : the skill you apply.
- `<base>/../edit/SKILL.md` : Setup, "Before the first change to a photo", Revert, Looks, Marks, the
  end-of-batch `looks.py check`, and the review card format.

## Setup (repeat in every Bash call)
    source "<base>/../../scripts/lc-env.sh"
    RUN="$RUNS/<library>"; OUT="$RUN/<round>"; SP="$OUT/<chunk folder>"; mkdir -p "$SP"
- Ids: `<comma list, or the path of chunkNN.txt>`. Edit-log round: `<round>`.
- Face rectangles: `<paths of faces-<Name>.json>`. Marks saved before the run: `<path>`.
- Own people, and what they wear today: `<list>`.
- Looks approved: `<names and preset ids>` (the orchestrator has checked the presets against the
  preferences). Venue lines for these ids: `<lines or none>`.

## Task
- `<new lifts | check old masks for missed faces | redo>`.
- Look: give a photo with no look the one that fits; keep an existing one. A user's own hand edit
  with no look stays untouched: report it.
- Nothing else: no straightening, crop, denoise, local fixes, ratings, flags or labels.

## Rules
- Before the first change, check one original is readable (`photo.allMetadata`). If not, stop and report.
- Record each photo with `editlog.py start` before changing anything, and `done` with `ladder=`,
  `mask=`, `global=` and `box=` afterwards. A rerun skips ids already done in this round.
- Every CLI call starts with `library.select 'ids=[ID]'`. Never `edit.undo` / `edit.redo`. Never
  change `app.gpu`, `denoise.settings` or `segment.settings`. Never touch an id outside the chunk.
- Run `seg-batch.sh`, `seg-chain.sh`, `seg-wait.sh` and `mask-off.sh` as background tool calls, never
  with `&`. Run no other LightCraft command while a mask is being made.
- One export call at a time, at most `<6; 4 with originals on an external drive; 2 while GPU
  rendering is off too>` ids. After an export timeout, wait for `library.state`, then one id at a time.
- Apply looks per small sub-batch. `touch "$SP/stop"` means stop after the current photo (the batch
  helpers exit 3). `rm -f "$SP/stop"` before starting a batch again.
- Give `mask-off.sh` a folder inside `$SP` (it reads `$SP/stop`). If any `*.amounts` file is left there,
  run `mask-off.sh --restore <folder>` before anything else: it holds the amounts of a killed run.
- "closed before a complete reply line" twice: stop and report. Only the orchestrator restarts.

## Output (in $SP)
- `boxes.json` (`facelift.py boxes`, checked with `draw`).
- Cards with `cards.py` (group "Face lift" on cards with a `decide` only), one per changed photo, with `before`, `after` and a
  `summary` of: scene, look, table row, decision, mask path and values, face before -> after,
  background. `decide` only when there is a choice.
- `ID-cmp.jpg` per changed photo, made by `LCX cmp.py pair` (lightcraft:edit, "On a phone").
- `report.md`.

## Finish
`looks.py check` on fresh `develop.get` dumps of your ids (explain any FAIL), the marks check (0
changed), every mask at amount 100, nothing running (`segment.model.status` busy false, no background
job of yours).

## Report (about 30 lines, no images)
Counts (looks applied, lifts added, no mask with reasons, not finished), ids that need the user,
problems, and "Improvements" (at most 6 lines).

## Lessons from earlier chunks
- `<add here>`
