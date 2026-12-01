# VideoGuard 5.0 — Montage protocol

This layer guards an edit from plan to posted file. `plan.py` reads JSON only. `verify.py` and `assemble.py` call local `ffprobe` and `ffmpeg`; nothing is uploaded, published or purchased, and every result carries `"authorization": false`. Keep project files in a user-approved project directory, not in the skill directory.

## Stages and gates
| Stage | Artifact | Gate | Blocks on |
| --- | --- | --- | --- |
| Contract | brief in the plan (`promise`, `target`, `fit`, `rights`) | owner answers | — |
| Sources | probe facts, source contact sheets | `verify.py probe`, `sheet` | unreadable or missing source |
| Plan | `plan.json` | `plan.py lint` | gaps, wrong duration, speed mismatch, missed beat, rejected approach, bad text |
| Render | `out.mp4`, cached shots | `assemble.py` or your engine | blocked plan, short source |
| Output | `out.report.json`, `sheet.jpg` | `verify.py check`, `sheet`, then a look | stub file, wrong size, bars, black opening, silent track |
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
- `python scripts/verify.py check FILE [--target NAME] [--spec spec.json] [--plan plan.json] [--out report.json]` → the output gate. Checks: `FILE`, `STREAMS`, `DIMENSIONS`, `PIXELS`, `FPS`, `CODEC`, `FASTSTART`, `SIZE`, `DURATION`, `DURATION_LIMIT`, `AV_LENGTH`, `OPENING`, `BLACK`, `FREEZE`, `LOUDNESS`, `SILENCE`, `BARS`, `PADDING`, `CUTS`, `MOJIBAKE`, `PLACEHOLDER`. A spec file may set `width`, `height`, `fps`, `duration`, `max_mb`, `sound` (`required` or `silent`), `fill` (`required` or `designed`), `target_lufs`, `cuts` and `waivers`.
- `python scripts/verify.py sheet FILE sheet.jpg [--plan plan.json] [--count N] [--cols N] [--guides TARGET]` → one image of frames (shot midpoints with a plan, evenly spaced without) and a JSON map from tile to timestamp. `--guides` draws the profile's text-safe box.
- `python scripts/verify.py text FILE... [--duration S]` → `.srt`/`.vtt` get caption timing, reading speed and encoding checks; `.json` and text files get encoding and placeholder checks.
- `python scripts/verify.py pack pack.json` → `{file, report, title, description, hashtags, credits, rights:{music,footage}, viewed:{by,how,sha256}, approval:{confirmed,by,sha256}, waivers}`. Blocks when the media is missing, has no report, or no longer matches the report's SHA-256.

## What the output gate measures, and what it cannot
- **Bars** are black edges found frame by frame, so bars that appear for only part of a clip are caught. Consistent geometry blocks; dark scenes with ragged edges only warn.
- **Padding** is found two ways: edge bands that never change while the middle moves (solid or gradient fill), and edge bands with far less fine detail than the centre (blurred fill). Static bands block only when the plan requires `fill`; blurred bands only warn. A deliberate layout — kinetic text on a plain background, a panel over a blurred copy — needs `fit` other than `fill` or a waiver with a reason.
- **Cuts** scores every frame against the one before it and compares strong changes with the plan. A strong change away from any planned cut means a source range spans a scene change or the timeline drifted. A planned cut whose strongest change lands one frame early or late has a single odd frame at the join: usually a stray frame from the neighbouring source shot, sometimes an impact flash in the footage. Look at it and trim the range, or waive it with the reason. A cut between two similar shots can score no higher than fast motion, so it is listed as unconfirmed rather than reported missing; only when most planned cuts are unconfirmed does the check warn.
- **Loudness** is measured on the delivered file, after the lossy audio encode, because encoding raises true peak.
- It does **not** judge faces, hands, identity drift, story, pacing, whether the right track is playing, lip sync, text legibility or rights. Those stay with a person or an explicitly briefed reviewer, and the report lists them under `not_checked`.
- A contact sheet shows a handful of frames. Viewing it supports claims about those frames only; say "sheet of 12 frames viewed", not "watched".

## Review loop
1. Run the gate. Fix every BLOCK at its source: plan, source range, framing or encode. Do not waive a finding to make a verdict pass.
2. Open the contact sheet. Check the first tile as a thumbnail, subjects inside the guide box, no source watermark or subtitle, no cropped heads.
3. Where an independent look is available — a fresh-context subagent or a second assistant given only the brief, the sheet and the report — use it before showing the owner. The author of an edit is biased toward it.
4. Change one high-impact thing per iteration and re-run both gates. After two repeats of the same failure, change the approach and tell the owner.
5. Report with the five montage lines from `SKILL.md`.

## Resume and handoff
The plan, the cached segments in `out.work/`, the reports and the pack are the project state. Before a session ends — especially when a usage limit is near — write a short handoff beside the plan: what is finished, the last verdict, what the owner approved or rejected, files you own, and the exact next command. A new session starts by reading the plan and the latest report, not by re-deriving the edit.
