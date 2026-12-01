# Design references (checked 2026-11-17)
Independent implementation inspired by publicly documented approaches; no external repository code imported.
- Grill Me: https://github.com/RobMitt/grill-me-skill/blob/main/SKILL.md (sequential interview)
- Higgsfield Seedance: https://github.com/hugojsfranca/higgsfield-seedance (preflight and budget workflow; source access previously unavailable)
- Nano Banana Image Skill: https://github.com/Emily2040/nano-banana-image-skill (model-aware image prompting)
- Claude skill format: https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview
- Claude interactive tooling: https://github.com/anthropics/claude-code/blob/main/plugins/plugin-dev/skills/command-development/references/interactive-commands.md
- Higgsfield official cost CLI: https://higgsfield.ai/blog/higgsfield-cli
- Higgsfield pricing: https://higgsfield.ai/pricing
- Gemini Image prompting: https://deepmind.google/models/gemini-image/prompt-guide/
- Runway model input constraints: https://docs.dev.runwayml.com/assets/inputs/
Model schemas and prices change; consult current official documentation at point of use.

## v4 design references
- Serge Shima — https://github.com/smixs/visual-skills (CC BY 4.0; narrative checklist adapted in our own wording).
- https://github.com/Creatify-AI/ai-ad-prompt-guide (SLCT and staged quality review inspiration).
- https://github.com/Square-Zero-Labs/video-prompting-skill (identity sheet and handoff workflow).
No upstream code imported.

## v5 design references (checked 2026-12-01)
The montage guards restate practices that recur across publicly available agent skills for FFmpeg, Remotion and HTML-timeline video work, and the mistakes recorded in our own production notes. Ideas only; no code or text imported.
- Loudness: EBU R 128 — https://tech.ebu.ch/publications/r128 ; true peak per ITU-R BS.1770 — https://www.itu.int/rec/R-REC-BS.1770
- Detection filters (`blackdetect`, `freezedetect`, `silencedetect`, `ebur128`, `loudnorm`, scene score): https://ffmpeg.org/ffmpeg-filters.html
- Deliverable verification, contact-sheet review and per-platform delivery checks: ffmpeg-skill (kajisho5, MIT).
- Gated production stages with dated human review; beat-grid tolerance of half a frame: motion-video-production.
- Critique rounds on contact sheets; onset-aligned hits: motion-reel (Aries Spring, MIT).
- Independent clean-context final review; honest sync precision at 30 fps: video-shotcraft (Wei Yihao, Apache-2.0).
- Reading-speed rule and strictest-of-three safe area for vertical text: remotion-shorts-skill (MIT).
- Reels interface margins: Meta's Reels placement guidance, as summarised by instagram-skill (MIT).
Interface margins, duration limits and model behaviour change; confirm at point of use.
