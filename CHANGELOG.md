# Changelog

## 5.1.0 — 2026-12-01

Additive release: five gaps found while cutting real 16:9 anime edits with 5.0. No existing check changed level except `OPENING`, which can now WARN where it used to PASS.

### Added
- `verify.py check`: `SUBTITLES` check. Finds burned-in text in the bottom 25% of the frame (bright strokes against dark outlines, concentrated in a short run of rows at a stable height on at least a quarter of sampled frames). Changing text warns as subtitles; unchanging text warns as a caption bar or watermark. Thresholds in `data/gates.json` → `subtitles`.
- `verify.py check`: `OPENING` warns when the first 0.5 s is not black but nearly empty — low picture area or low edge detail, such as a small object on black. Thresholds in `data/gates.json` → `hook`.
- `verify.py sheet --subtitles`: runs the detector and boxes the detected band (red) or the scanned band (yellow).
- `verify.py check --upload ROUTE` and spec key `upload`: per-file upload limits from `data/platforms.json` → `_uploads` (`browser-extension`: 10 MB). `SIZE` blocks above the limit and reports `suggest_video_kbps` for a two-pass copy that fits.
- `verify.py strip FILE out.jpg --until 5 [--count 8]`: one-row hook strip of the opening for reviewers.
- `verify.py panel panel.json`: judge-panel aggregation. Ranks variants by summed hook/story/lore scores, ties to the hook lens; `PANEL_FACTS` warns on any flagged factual error, `PANEL_LENSES` is UNKNOWN when a lens has no reviewer.
- `scripts/import_shots.py`: converts a beat-indexed engine shot list (beat indices, source key, in-time, speed, text words on beats, beat map, song-in time) into a v5 `plan.json` for `plan.py lint`. Example in `tests/engine-shots-example.json`.
- Docs: judge-panel stage, engine shot lists, subtitle crop and two-pass upload recipes in `references/v5-montage.md`; new rows in `references/failures.md`.
- Tests: 22 new (pure detector, budget, panel and importer tests; render tests for subtitles, empty hook, upload limit, strip and sheet band). CI smoke test for the importer.

### Changed
- `data/gates.json`: new `hook` and `subtitles` sections; `size` gains `audio_kbps` and `bitrate_margin`.
- `CUTS` matches per-frame scene scores to planned cuts: confirmed, unconfirmed (similar shots), shifted by a frame (stray frame at the join) and extra scene changes inside shots; `cuts.min_confirmed` in `data/gates.json`.
- Rights (`RIGHTS`, `PACK_RIGHTS`) must open with a status word (`own`, `licensed`, `platform-library`, … or `not-cleared`); free text is UNKNOWN and an uncleared status warns.

## 5.0.0

Montage Guard: edit-plan lint, output gate, rough-cut assembler and failure catalogue.
