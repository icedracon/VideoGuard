# VideoGuard 5.1 — Montage protocol

This layer guards an edit from plan to posted file. `plan.py` reads JSON only. `verify.py` and `assemble.py` call local `ffprobe` and `ffmpeg`; nothing is uploaded, published or purchased, and every result carries `"authorization": false`. Keep project files in a user-approved project directory, not in the skill directory.

## Stages and gates
| Stage | Artifact | Gate | Blocks on |
| --- | --- | --- | --- |
| Contract | brief in the plan (`promise`, `target`, `fit`, `rights`) | owner answers | — |
| Sources | probe facts, source contact sheets | `verify.py probe`, `sheet` | unreadable or missing source |
| Plan | `plan.json` (or `import_shots.py` from an engine shot list) | `plan.py lint` | gaps, wrong duration, speed mismatch, missed beat, rejected approach, bad text |
| Render | `out.mp4`, cached shots | `assemble.py` or your engine | blocked plan, short source |
| Output | `out.report.json`, `sheet.jpg` | `verify.py check`, `sheet`, then a look | stub file, wrong size, bars, black opening, silent track, upload copy over the route limit |
| Review | `strip.jpg`, `panel.json` | `verify.py strip`, judge panel, `verify.py panel` | — (warns on flagged factual errors) |
| Text | captions, titles | `verify.py text` | mis-decoded text, placeholders, captions past the end |
| Pack | `pack.json` | `verify.py pack` | file differs from the verified one |

Exit codes for the v5 scripts: `0` READY_FOR_REVIEW or REVIEW, `1` BLOCK, `2` invalid input or missing tool. Read the JSON, not just the exit code; never pipe a gate through `tail` or `head`, which hides both.

## Edit plan
One JSON file describes the edit. Times are seconds; `start`/`end` are on the final timeline, `in`/`out` are in the source. Paths are relative to the plan file.

```json
{
  "title": "Working title",
  "promise": "One sentence the first second tells the viewer.",
  "approach": "footage-edit",
  "target": "vertical",
  "fps": 30,
  "duration": 6.0,
  "fit": "fill",
  "rights": {"music": "platform-library: added at posting", "footage": "own recording"},
  "audio": {"file": "song.wav", "start": 31.5, "beats": [0.0, 1.0, 2.5, 4.0], "target_lufs": -14, "fade_out": 0.3},
  "shots": [
    {"id": "s01", "source": "a.mp4", "in": 12.0, "out": 13.0, "start": 0.0, "end": 1.0, "job": "hook: eyes open on the first beat", "focus": [0.5, 0.35]},
    {"id": "s02", "source": "a.mp4", "in": 30.0, "out": 33.0, "start": 1.0, "end": 2.5, "speed": 2.0, "sync": "beat", "job": "turn", "text": {"value": "WATCH", "box": [0.2, 0.3, 0.5, 0.1]}}
  ],
  "rejected": [{"approach": "motion-comic", "note": "owner rejected stills with overlays"}],
  "waivers": [{"check": "JOB", "reason": "bridge shot approved by owner"}]
}
```

- `target`: a profile from `data/platforms.json` (`vertical`, `reels`, `tiktok`, `shorts`, `landscape`, `youtube`, `square`), or give `width` and `height`.
- `fit`: `fill` scales and crops to the whole frame around `focus` (`[x, y]`, 0–1); `pad` adds black bars; `blur` puts the clip over a blurred copy of itself. Set it per plan or per shot. Anything other than `fill` tells the output gate that padding is designed rather than a mistake.
- `rights.music` and `rights.footage` must open with a status word. Cleared: `own`, `original`, `licensed`, `platform-library`, `public-domain`, `cc0`, `cc-by`, `cc-by-sa`, `permission`. Not cleared: `not-cleared`, `uncleared`, `unlicensed`, `third-party`. Anything after the word is a note (`licensed: invoice 12`). Free text and missing values stay UNKNOWN; a not-cleared status is a warning that only a waiver with the owner's written reason removes.
- `job`: what the shot does for the story (hook, establish, turn, answer a lyric, payoff, final image). A shot with no job is a candidate to cut.
- `speed`: constant rate; `(out - in) / speed` must equal the slot. `ramp: true` marks a speed curve owned by your engine; the assembler approximates it with the average rate.
- `sync: "beat"`: this cut must land on `audio.beats` within `plan.beat_tolerance_frames`. Not every cut needs it: put the strongest image on a change in the music, not on every drum hit.
- `kind`: mark an opening `title`, `card`, `logo` or `black` shot and lint will question it.
- `text.box`: `[x, y, width, height]` as fractions of the frame, checked against the profile's interface margins. `text.start`/`text.end` override the shot's duration for reading time.
- `audio.file` omitted: the assembler muxes a silent stereo track and the output gate expects silence. Use this when music is added from the platform's own library at posting.
- Image sources (`.png`, `.jpg`, `.webp`) are held for the slot; `in`/`out` are not needed.

## CLI contracts
- `python scripts/plan.py lint plan.json` → `{verdict, duration, frames, shots, cards, checks}`. Checks: `SIZE`, `TIMELINE`, `DURATION`, `DURATION_LIMIT`, `GRID`, `SHORT_SHOT`, `SPEED`, `JOB`, `REUSE`, `BEAT`, `PROMISE`, `HOOK`, `TEXT_SPEED`, `TEXT_ZONE`, `FIT`, `RIGHTS`, `REJECTED`, `MOJIBAKE`, `PLACEHOLDER`. It judges structure, not taste.
- `python scripts/assemble.py plan.json out.mp4 [--work DIR] [--dry-run]` → lints, renders each shot to a cached segment (re-runs skip finished shots, so an interrupted render resumes), joins them, normalises loudness in two passes, encodes H.264/AAC with `+faststart`, then runs the output gate and writes `out.report.json`. It refuses a BLOCK plan and stops if a source runs out before the slot is filled. No transitions, overlays, captions or source-audio mixing.
- `python scripts/verify.py probe FILE` → size, SHA-256, container, duration, displayed frame size (rotation and pixel aspect applied), frame rates, codecs, `faststart`.
- `python scripts/verify.py check FILE [--target NAME] [--spec spec.json] [--plan plan.json] [--upload ROUTE] [--out report.json]` → the output gate. Checks: `FILE`, `STREAMS`, `DIMENSIONS`, `PIXELS`, `FPS`, `CODEC`, `FASTSTART`, `SIZE`, `DURATION`, `DURATION_LIMIT`, `AV_LENGTH`, `OPENING`, `BLACK`, `FREEZE`, `LOUDNESS`, `SILENCE`, `BARS`, `PADDING`, `SUBTITLES`, `CUTS`, `MOJIBAKE`, `PLACEHOLDER`. A spec file may set `width`, `height`, `fps`, `duration`, `max_mb`, `upload` (a route from `_uploads` in `data/platforms.json`), `sound` (`required` or `silent`), `fill` (`required` or `designed`), `target_lufs`, `cuts` and `waivers`.
- `python scripts/verify.py sheet FILE sheet.jpg [--plan plan.json] [--count N] [--cols N] [--guides TARGET] [--subtitles]` → one image of frames (shot midpoints with a plan, evenly spaced without) and a JSON map from tile to timestamp. `--guides` draws the profile's text-safe box. `--subtitles` runs the subtitle detector and draws a red box around the detected text band, or a yellow box around the scanned bottom band when nothing was found.
- `python scripts/verify.py strip FILE strip.jpg [--until 5] [--count 8]` → hook strip: `count` frames evenly spaced across the first `until` seconds, in one row, for reviewers judging the opening.
- `python scripts/verify.py panel panel.json` → judge-panel aggregation (see Review loop).
- `python scripts/import_shots.py shots.json [--out plan.json]` → converts a beat-indexed engine shot list into a v5 plan (see Engine shot lists).
- `python scripts/verify.py text FILE... [--duration S]` → `.srt`/`.vtt` get caption timing, reading speed and encoding checks; `.json` and text files get encoding and placeholder checks.
- `python scripts/verify.py pack pack.json` → `{file, report, title, description, hashtags, credits, rights:{music,footage}, viewed:{by,how,sha256}, approval:{confirmed,by,sha256}, waivers}`. Blocks when the media is missing, has no report, or no longer matches the report's SHA-256.

## What the output gate measures, and what it cannot
- **Bars** are black edges found frame by frame, so bars that appear for only part of a clip are caught. Consistent geometry blocks; dark scenes with ragged edges only warn.
- **Padding** is found two ways: edge bands that never change while the middle moves (solid or gradient fill), and edge bands with far less fine detail than the centre (blurred fill). Static bands block only when the plan requires `fill`; blurred bands only warn. A deliberate layout — kinetic text on a plain background, a panel over a blurred copy — needs `fit` other than `fill` or a waiver with a reason.
- **Cuts** scores every frame against the one before it and compares strong changes with the plan. A strong change away from any planned cut means a source range spans a scene change or the timeline drifted. A planned cut whose strongest change lands one frame early or late has a single odd frame at the join: usually a stray frame from the neighbouring source shot, sometimes an impact flash in the footage. Look at it and trim the range, or waive it with the reason. A cut between two similar shots can score no higher than fast motion, so it is listed as unconfirmed rather than reported missing; only when most planned cuts are unconfirmed does the check warn.
- **Loudness** is measured on the delivered file, after the lossy audio encode, because encoding raises true peak.
- **Opening** blocks when the file opens on black. When it does not, the first `hook.seconds` (0.5 s) are sampled for picture area (share of pixels brighter than the bar luma) and edge detail (share of pixels on a visible luma step). Either below its floor (`min_area` 10%, `min_detail` 1%) is a WARN: a small object on black or a flat field passes the black test but reads as an empty screen and gets scrolled past. A deliberate slow reveal needs a waiver with a reason.
- **Subtitles** looks for burned-in text in the bottom `subtitles.band` (25%) of the frame: rows where bright strokes meet dark outlines far more often than in the rest of the picture (`ratio` × the upper-frame median), forming a run 1.5–20% of the height, at a stable height (`drift`) on at least a quarter of sampled frames. Text that changes between frames is reported as subtitles; text that never changes as a caption bar or watermark. Both WARN. It is tuned for outlined white or yellow subtitles; thin unoutlined text, text over very bright scenes and subtitles placed high can slip past, and a bright patterned floor can trip it, so confirm on `sheet --subtitles`. To remove the band, crop above it (for a 1920×1080 source with subtitles below row 860: `crop=1337:752:(iw-1337)/2:108,scale=1920:1080` keeps rows 108–860 and crops the width to match, so 16:9 output is not stretched) or pick a clean source.
- **Size** blocks when the spec carries `max_mb`, either directly or through an upload route. `--upload browser-extension` sets a 10 MB per-file cap (browser-extension uploads were observed to reject larger files); the BLOCK carries `suggest_video_kbps` for a copy that fits. Recipe for the upload copy, keeping the master untouched: video kbps = MB × 8000 × 0.93 / seconds − audio kbps. For ~24 s at 1080p60 under 10 MB that is ≈2,950 kbps video plus 160 kbps AAC:
  ```bash
  ffmpeg -y -i master.mp4 -c:v libx264 -preset slow -b:v 2950k -pass 1 -an -f null NUL   # /dev/null on Linux and macOS
  ffmpeg -i master.mp4 -c:v libx264 -preset slow -b:v 2950k -pass 2 -pix_fmt yuv420p -c:a aac -b:a 160k -movflags +faststart upload.mp4
  python scripts/verify.py check upload.mp4 --target landscape --upload browser-extension
  ```
- It does **not** judge faces, hands, identity drift, story, pacing, whether the right track is playing, lip sync, text legibility or rights. Those stay with a person or an explicitly briefed reviewer, and the report lists them under `not_checked`.
- A contact sheet shows a handful of frames. Viewing it supports claims about those frames only; say "sheet of 12 frames viewed", not "watched".

## Review loop
1. Run the gate. Fix every BLOCK at its source: plan, source range, framing or encode. Do not waive a finding to make a verdict pass.
2. Open the contact sheet. Check the first tile as a thumbnail, subjects inside the guide box, no source watermark or subtitle (`sheet --subtitles` marks the band), no cropped heads.
3. Where an independent look is available, run the judge panel below before showing the owner. The author of an edit is biased toward it.
4. Change one high-impact thing per iteration and re-run both gates. After two repeats of the same failure, change the approach and tell the owner.
5. Report with the five montage lines from `SKILL.md`.

## Judge panel (optional stage)
An independent look made repeatable. Use it to choose between hook variants or cuts, and before the owner sees a candidate.

1. **Material.** For each variant: `verify.py strip FILE strip.jpg --until 5` (8 frames across the first five seconds) and `verify.py sheet FILE sheet.jpg --plan plan.json`. Each reviewer gets only the brief (promise, audience, target) plus the strip and sheet of every variant, labelled A, B, C. No plan, no report, no author notes, no earlier scores: those anchor the reviewer on the author's view.
2. **Reviewers.** N fresh-context reviewers (subagents or another assistant), one lens each:
   - `hook` — would a viewer who does not know the source stop scrolling in the first second? Judge the first strip tiles as a thumbnail.
   - `story` — does the sequence of frames make a turn and a payoff that match the promise?
   - `lore` — for fan edits and factual content: are characters, events, order, names and claims correct for the source? This lens **must** list every factual or lore error it finds, with the variant and frame, even when it scores the variant high. A clean score with no error list is not a lore review.
   Run more reviewers per lens only if the budget allows; one per lens is the default.
3. **Answer format.** Each reviewer returns `{"lens": "hook", "scores": {"A": 7, "B": 4}, "notes": "...", "errors": []}` with integer scores 0–10, every variant scored, and errors as `{"variant", "frame", "claim", "fix"}`.
4. **Aggregate.** `python scripts/verify.py panel panel.json` with `{"reviews": [...]}`. The rule is fixed: rank by the sum of lens scores; ties go to the higher hook score, then by label. Any flagged error makes the verdict REVIEW and must be fixed before posting, whatever the ranking; a lens with no reviewer is UNKNOWN.
5. **Report.** Give the owner the ranking, the winner, every flagged error and what each lens saw. Panel scores are opinions from a few frames, not audience data; the owner decides.

## Engine shot lists
Custom effects engines often index shots by beat instead of seconds. `import_shots.py` converts such a list so `plan.py lint` (`BEAT`, `JOB`, `HOOK`, `TEXT_SPEED`, `SPEED`, `TIMELINE`, …) runs on edits the assembler never renders.

```json
{
  "fps": 60, "target": "landscape", "fit": "fill", "promise": "...", "rights": {"music": "...", "footage": "..."},
  "song": "song.wav", "song_in": 12.0, "beats": "beats.json",
  "sources": {"ep01": "sources/ep01.mp4"},
  "shots": [
    {"a": 4, "b": 6, "src": "ep01", "s": 312.4, "speed": 1.0, "job": "hook", "words": [{"text": "FIRST", "beat": 4.5}], "box": [0.3, 0.4, 0.4, 0.15]}
  ]
}
```

- `beats`: song times in seconds, as a list or a file holding a list (or `{"beats": [...]}`); `song_in` is the song time where the edit's beat clock starts.
- `a`/`b`: start and end beat indices into the map; fractional indices interpolate between beats. Timeline time = beat time − `song_in`, snapped to whole frames from the absolute beat time so rounding never accumulates; the first shot is rebased to 0 and `audio.start` moves with it.
- `src`: a key into `sources` (or a path); `s`: source in-time; `speed`: constant rate, so `out = s + slot × speed`.
- `words`: on-screen text words with the beat each appears on; they become `text.value`, starting at the first word and ending at `text_until` (a beat) or the shot end. `box`, `fit`, `focus`, `kind`, `ramp` and `transition` pass through.
- A shot that starts on a whole beat index gets `sync: "beat"`; the beat map in the plan is the song's beats inside the edit window.
- See `tests/engine-shots-example.json` and `tests/engine-beats-example.json`. Map your engine's field names to these before importing; the importer does not guess.

## Resume and handoff
The plan, the cached segments in `out.work/`, the reports and the pack are the project state. Before a session ends — especially when a usage limit is near — write a short handoff beside the plan: what is finished, the last verdict, what the owner approved or rejected, files you own, and the exact next command. A new session starts by reading the plan and the latest report, not by re-deriving the edit.
