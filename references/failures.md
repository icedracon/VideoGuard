# Failure catalogue

Failures that coding agents repeat when they cut and deliver video, each with the guard that catches it. They come from real production sessions with two different assistants; the pattern matters more than the anecdote. "Manual" means no script can decide it — the skill makes the agent say so instead of passing silently.

## Claiming more than was checked
| Failure | Guard |
| --- | --- |
| "Render complete" reported for a file nobody opened | Rule 1; `verify.py check` + viewed contact sheet before any report |
| A crop bug wrote a 261-byte file and the script exited cleanly | `FILE` blocks stubs and unreadable containers |
| "Frame by frame check" that was really shot midpoints | Montage report line 3 states exactly what was viewed; sheet JSON carries the frame count |
| Audio described as heard when only loudness was measured | `not_checked`; pack `viewed.how` records "audio measured, not heard" |
| A numeric motion or sharpness score offered as proof the edit looks good | Scores are evidence for the report, never a substitute for the look |
| Faces and hands "passed" by a check that cannot see them | Listed in `not_checked`; needs a person or a briefed reviewer |
| A processing dialog or clicked button taken as proof of publication | Protocol step 8: confirm the public URL |

## Framing and picture
| Failure | Guard |
| --- | --- |
| A 16:9 master pasted into a 9:16 canvas with a gradient: the video used 32% of the screen | Plan `FIT` forces the decision; output `PADDING` (static bands) |
| Same, over a blurred copy of itself | `PADDING` (low-detail bands) |
| Generated clip with black letterbox bars for its first seconds only | `BARS` is measured per frame |
| Centre crop to vertical cut the subject out of wide shots | `focus` per shot; sheet with `--guides`; manual |
| Opening on black, a logo or a title card | Plan `HOOK`; output `OPENING` |
| A hook that opens on a tiny dot on black: not black, still an empty screen | `OPENING` warns on low picture area or edge detail in the first 0.5 s |
| A source range that crosses a scene change, flashing one wrong frame | `CUTS` reports extra scene changes |
| One stray frame of the next source shot before a cut | `CUTS` reports cuts shifted by a frame |
| A motion-smear frame used as the opening frame | `CUTS` flags a scene change on frame 1; check the first tile |
| Still held where a clip went missing | `FREEZE` |
| Burned-in subtitles in episode sources left in | `SUBTITLES` warns; `sheet --subtitles` marks the band; crop above it |
| Source watermarks or channel end screens left in | `SUBTITLES` catches static text in the bottom band; elsewhere manual, on the sheet |
| An upscale described as native resolution | Manual; say "upscaled from" in the pack |

## Time and music
| Failure | Guard |
| --- | --- |
| Shot times rounded one by one until the cut drifted off the music | Plan `TIMELINE`, `GRID`, `DURATION`; output `DURATION`, `CUTS` |
| Speed change that does not fill its slot | Plan `SPEED` |
| Cuts placed on a beat grid that was never measured | Plan `BEAT` is UNKNOWN without a beat map |
| Sub-frame sync precision claimed at 30 fps | `BEAT` reports the frame duration as the precision floor |
| Flash and shake on every beat; the same hero shot reused | Plan `REUSE`, `JOB`; manual |
| Audio stream shorter or longer than the picture | `AV_LENGTH` |
| Sound cut dead on the last frame | Assembler fades the bed; `SILENCE` shows gaps |

## Sound
| Failure | Guard |
| --- | --- |
| Single-pass loudness normalisation that pumps the music | Assembler uses two-pass `loudnorm` |
| Loudness measured before the AAC encode, clipping after it | `LOUDNESS` measures the delivered file |
| Silent or missing audio track delivered | `STREAMS`, `LOUDNESS` |
| Ambience normalised up to music loudness | `audio.target_lufs` per plan; do not chase −14 for quiet material |
| Music with unknown rights | Plan and pack `RIGHTS` stay UNKNOWN |
| Uncleared material described in free text and waved through | `RIGHTS` accepts only a status word; `not-cleared` warns until the owner waives it in writing |

## Text
| Failure | Guard |
| --- | --- |
| A dash turned into `â€”` in a published title | `MOJIBAKE` in plan, text and pack |
| Template values (old track credit, `{{TITLE}}`) shipped | `PLACEHOLDER`; pack lint |
| Captions showing the spoken spelling ("dot pdf") instead of display text | Protocol step 7: separate display text from narration text |
| Captions burned in, then a crop pushed them off-frame | Order: frame first, caption after; `TEXT_ZONE` |
| Text under the feed's buttons and caption block | `TEXT_ZONE`; sheet `--guides` |
| Text shown for less time than it takes to read | `TEXT_SPEED`, `CAPTION_SPEED` |
| Speech recognition output used as exact subtitles, or silently translated | Manual: recognised text is a draft |
| Missing glyphs rendered as boxes | Manual, on the sheet; pass an explicit font file |

## Process and environment
| Failure | Guard |
| --- | --- |
| A new render script written for every edit | Rule 2: one plan, one renderer |
| The agent hit a usage limit mid-render and the next session started over | Rule 8; segment cache; handoff note |
| Two assistants edited the same project files | Rule 8: declare ownership first |
| An approach the owner rejected was rebuilt later | Plan `REJECTED`, which cannot be waived |
| The verified file was re-exported, and the new one posted | Pack `PACK_REPORT`, `PACK_APPROVAL` bind to SHA-256 |
| A package install downgraded libraries the pipeline depended on | Rule 9: dry run, isolated environment |
| Local generation aborted repeatedly on heat or memory | Rule 9: check resources first; change route after two failures |
| A secret pasted into chat was written to a file | Rule 9: never store or echo credentials |
| A 99 MB master stalled a browser upload | `SIZE` warns; upload a re-encoded copy |
| A browser-extension upload refused a file over 10 MB | `--upload browser-extension` makes `SIZE` BLOCK and suggests a two-pass bitrate |
| An edit built in a custom effects engine was never linted | `import_shots.py` converts the beat-indexed shot list; then `plan.py lint` |
| The author's own review of a hook variant scored it well; viewers scrolled past | Judge panel: fresh-context hook, story and lore lenses on the strip and sheet only |
| A fan edit got a character or event wrong | Panel `lore` lens must list factual errors; `PANEL_FACTS` warns |
| Missing analytics recorded as zero | Rule 5 |
| A gate piped through `tail`, hiding its exit code | Read the JSON verdict |
