# Delivery

What is safe to state as convention, and what must be confirmed each time. Platform limits and interface layouts change; published guidance disagrees between sources. Treat every number below marked *confirm* as a starting point.

## Master
- H.264 video, `yuv420p`, square pixels, constant frame rate, AAC audio at 48 kHz, MP4 with the `moov` atom first (`-movflags +faststart`). Other pixel formats fail on many phones.
- Keep the source frame rate when the footage has fast motion; converting 60 fps to 30 fps is visibly choppy. Choose 30 only when the sources are 30 or lower, or the design is graphic.
- Encode once from the highest-quality intermediate. Keep the master; upload a smaller re-encode if the browser upload stalls. When the upload route has a hard per-file cap (a browser extension refused files over 10 MB), check the copy with `verify.py check --upload browser-extension` and encode it two-pass at video kbps = MB × 8000 × 0.93 / seconds − 160: about 2,950 kbps for 24 s under 10 MB. Recipe in `references/v5-montage.md`.
- Make the frame first, then burn captions, then export. Captions burned before a crop or resize land off-frame.
- Call an upscale an upscale. Do not label it native resolution.

## Vertical short-form (9:16, 1080×1920)
- Fill the frame. If the footage is landscape, reframe per shot around the subject instead of padding; upscale the master before cropping so the crop stays sharp.
- Interface margins (*confirm*, sources disagree): published tables range from roughly 6–15% at the top and 18–35% at the bottom, with a wider margin on the right for buttons. `data/platforms.json` uses the strictest set so one render survives every feed: top 15%, bottom 35%, left 9%, right 18%. Use the platform's own overlay when it offers one, then check `verify.py sheet --guides`.
- Feeds also show crops of the same file (grid thumbnails, 4:5 previews). Keep faces and the hook text near the centre.
- Duration limits (*confirm*): they have changed repeatedly. The profile carries only a soft limit for Shorts.

## Loudness
- Target −14 LUFS integrated, ±1.5 LU, true peak at or below −1.0 dBTP, measured on the muxed file.
- Normalise in two passes (measure, then apply linearly). Single-pass normalisation is dynamic and audibly pumps music.
- Quiet material — ambience, lo-fi, a spoken piece meant to sit low — should not be forced to −14. Set `audio.target_lufs` in the plan and record why.
- With a voice-over, the voice leads: duck music under it rather than compressing the voice.
- "Normalised" audio can still clip after transcoding; the true-peak check exists for that.

## Text and captions
- Reading time: at least 0.3 s per word or 17 characters per second, whichever is longer. Captions: at most two lines, about 32 characters per line on vertical video.
- High contrast, large type. Text that is readable on a monitor is often unreadable on a phone; judge it on the contact sheet at small size.
- One phrase at a time. No lyric walls, nothing over faces or the action.
- Write and read every text file as UTF-8. On Windows, pass text through files rather than command-line arguments, and give text filters an explicit font file.

## Hook and ending
- The first frame must show the subject or the start of an action; it is the thumbnail and the retention test.
- Something has to change within the first seconds, but fast cutting is not a rule: strong edits also hold an opening image. Decide per piece.
- End on an image worth replaying. Let the last sound fade rather than cutting dead.

## Rights and posting
- Record where the music and footage come from. Prefer the platform's own music library, added at posting, when nothing is licensed; then deliver a silent-track master and say so.
- Do not post a near-identical re-export as a new post, and do not leave third-party watermarks in.
- Posting, scheduling and account changes belong to the owner unless they give a fresh, specific instruction. After posting, confirm the public URL and store it with the file's SHA-256.
- Record results only when they were actually read. "Unavailable" is a valid value; zero is not a synonym for it.
