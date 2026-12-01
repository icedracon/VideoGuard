<p align="center"><img src="assets/banner.svg" alt="VideoGuard — Montage Guard, Creative Detective and AI Generation Preflight" width="100%"></p>

<p align="center">
  <strong>Plan. Cut. Verify. Deliver.</strong><br>
  An agent skill that guards video work with evidence: montage and delivery checks, plus preflight for AI image and video generation.
</p>

<p align="center">
  <a href="SKILL.md"><img alt="Agent Skill for Claude Code and Codex" src="https://img.shields.io/badge/Agent%20Skill-Claude%20Code%20%C2%B7%20Codex-D97757?style=flat-square"></a>
  <img alt="Python 3.9+" src="https://img.shields.io/badge/Python-3.9%2B-3776AB?style=flat-square">
  <img alt="Version 5.1.0" src="https://img.shields.io/badge/version-5.1.0-6954DB?style=flat-square">
  <img alt="Zero external Python dependencies" src="https://img.shields.io/badge/dependencies-0-16A34A?style=flat-square">
  <a href="tests/TEST-RESULTS.txt"><img alt="Local tests: 158 passed" src="https://img.shields.io/badge/local%20tests-158%20passed-16A34A?style=flat-square"></a>
</p>

## Why VideoGuard?

Coding agents can cut video now. They also report "render complete" for files nobody opened, paste a landscape clip into a vertical frame so it fills a third of the screen, open on black, ship `â€”` in a title, and start from zero after every usage limit. VideoGuard is an agent skill for Claude Code and Codex, with a small Python engine, that turns those habits into gates: a plan that is linted before anything renders, an output check that measures the delivered file, and a pack that ties approval to one exact file.

AI generation has the same problem one step earlier: a beautiful prompt still fails when the reference image, motion, model capabilities or budget do not agree. The preflight engine finds those issues **before** credits are spent.

It never uploads, publishes or charges your account. It prepares, measures and explains.

## What's new in v5.1

Five gaps found while cutting real anime edits with v5.0:

- **Burned-in subtitles.** `verify.py check` adds `SUBTITLES`: stable bright-stroke/dark-outline text in the bottom quarter of the frame warns, as subtitles when it changes and as a caption bar or watermark when it does not. `sheet --subtitles` boxes the band.
- **Empty hooks.** `OPENING` now also warns when the first half second is not black but nearly empty (a small object on black, a flat field).
- **Upload routes.** `--upload browser-extension` caps a copy at 10 MB per file; `SIZE` blocks above it and suggests the two-pass video bitrate that fits.
- **Engine shot lists.** `import_shots.py` turns a beat-indexed shot list from a custom effects engine into a plan, so `plan.py lint` checks beats, jobs, hook and text speed.
- **Judge panel.** A documented review stage: fresh-context hook, story and lore reviewers see only the brief, a `verify.py strip` of the opening and the sheet; `verify.py panel` ranks by summed scores, ties to the hook lens, and warns on any flagged factual error.

See [CHANGELOG](CHANGELOG.md).

## v5 — Montage Guard

- **Edit plan as data.** One JSON file per edit; `plan.py lint` blocks timeline gaps, speed mismatches, cuts that miss the beat map, text outside the frame and approaches the owner already rejected.
- **Output gate.** `verify.py check` measures the rendered file: stub files, frame size, frame rate, codecs, `faststart`, black bars, padded or blurred fill, black or empty opening, burned-in subtitles, frozen spans, loudness and true peak, silent tracks, hidden scene cuts, upload size limits. Unmeasured stays UNKNOWN.
- **Contact sheets.** `verify.py sheet` makes the image an agent must actually look at, with text-safe guides.
- **Rough-cut assembler.** `assemble.py` renders a cut-only master from the plan, resumes from cached shots after an interruption and verifies its own output.
- **Text and pack checks.** Mis-decoded characters, leftover placeholders, caption timing, and a publication pack bound to the file's SHA-256.
- **Failure catalogue.** [Every guard traced to the mistake it prevents](references/failures.md).

```bash
python scripts/plan.py lint tests/plan-example.json
python scripts/assemble.py plan.json out.mp4          # needs FFmpeg
python scripts/verify.py check out.mp4 --plan plan.json --out out.report.json
python scripts/verify.py sheet out.mp4 sheet.jpg --plan plan.json --guides vertical --subtitles
python scripts/verify.py strip out.mp4 strip.jpg --until 5          # hook strip for the judge panel
python scripts/import_shots.py tests/engine-shots-example.json --out plan.json
```

See the [montage protocol](references/v5-montage.md), [delivery notes](references/delivery.md) and [engine and agent guide](references/engines.md). The gates measure structure and signal. They do not judge faces, story, taste, what the audio contains, or rights.

## v4 Studio Intelligence

- Shot timeline, narrative beat checklist, SLCT and versioned identity sheets.
- Three evidence-based QA gates: brief, reference and output.
- Scoped approval fingerprints; changed prompts or quotes require fresh approval.
- Spend and retry ledger, verified-input price routing and paired-trial metrics.
- Deterministic local tests; no real-world savings claimed.

```bash
python scripts/studio.py storyboard tests/studio-example.json
python scripts/studio.py compare tests/trial-example.json
```

The trial fixture is synthetic. See [Studio protocol and CLI contracts](references/v4-studio.md). No computer vision or payment interception is provided.

## Methods

| Method | Purpose |
| --- | --- |
| **Creative Detective / Grill Me** | Ask the next highest-impact question, one at a time. |
| **Dynamic Decision Tree** | Adapt questions to the brief and known constraints. |
| **Prompt Linting** | Flag contradictions, overloaded motion and preservation conflicts. |
| **Credit Preflight** | Check budget, retries and official Higgsfield cost-query inputs. |
| **Capability Registry** | Check known model-family constraints; mark unknowns for review. |
| **Nano Banana Prompt Compiler** | Structure image intent, composition, style and constraints. |
| **Style & Camera Registry** | Provide reusable creative vocabulary. |
| **Token Budget Optimization** | Prioritize supplied context estimates without dropping mandatory constraints. |
| **Image-to-Video Handoff** | Inspect supplied metadata and flag incompatible references. |
| **Failure Debugger** | Trace observed failures and identify affected downstream steps. |
| **Edit Plan Lint** | Check a montage plan's timeline, beat sync, text and framing before rendering. |
| **Output Gate** | Measure the delivered file: bars, padding, opening, subtitles, loudness, cuts, encoding, upload size. |
| **Judge Panel** | Fresh-context hook, story and lore reviewers; summed scores, hook breaks ties, lore errors flagged. |
| **Publication Pack** | Bind viewing record and owner approval to one file hash. |

## Methodology and safety

VideoGuard combines named production and engineering methods. These are design patterns, not claims of academic validation or provider-native features.

| Method | Application | Reference |
| --- | --- | --- |
| Grill Me / adaptive interviewing | Resolve high-impact uncertainties one question at a time | [RobMitt](https://github.com/RobMitt/grill-me-skill) |
| SLCT (Subject, Lighting, Camera, Technical) | Structure visual prompts | [Creatify AI](https://github.com/Creatify-AI/ai-ad-prompt-guide) |
| Character and reference sheets | Version recurring identities and approved attributes | [Square Zero Labs](https://github.com/Square-Zero-Labs/video-prompting-skill) |
| Stage-gate QA | Review brief, reference and generated output | [Studio protocol](references/v4-studio.md) |
| Fail-closed cost preflight | Treat missing quotes as unknown, not zero | [Higgsfield CLI](https://higgsfield.ai/blog/higgsfield-cli) |
| Dependency-aware repair | Revisit impacted steps rather than blindly regenerate | [Engine](references/v3-engine.md) |
| Paired A/B evaluation | Compare actual costs under matched settings | [Evaluation protocol](references/v4-studio.md) |

**Data leakage prevention:** keep private reference assets, API keys, client briefs and project ledgers outside this public repository. Never send them to a generation provider without authorization. This is an operating guideline, not an implemented DLP scanner.

<p align="center"><img src="assets/workflow.svg" alt="VideoGuard workflow from brief to approved generation, with feedback loop" width="100%"></p>

## Workflow

```mermaid
flowchart TD
    A[Creative brief] --> B[Adaptive interview]
    B --> C[Model and prompt selection]
    C --> D[Preflight validation]
    D --> E{Blockers?}
    E -->|Yes| B
    E -->|No| F[Credit and token budget]
    F --> G[User approval]
    G --> H[External generation tool]
    H --> I[Review output]
    I -->|Needs repair| J[Failure analysis and targeted retry]
    I -->|Accepted| K[Final asset]
    J --> C
```

## Install

### Claude Code

```bash
git clone https://github.com/icedracon/VideoGuard.git ~/.claude/skills/video-guard
```

Remove or back up an older installation first. Open Claude Code and run `/video-guard`.

### Codex

```bash
git clone https://github.com/icedracon/VideoGuard.git ~/.codex/skills/video-guard
```

Start a new session and ask for VideoGuard by name, or describe a video task.

### Requirements

Python 3.9 or later, no third-party packages. The montage scripts `verify.py` and `assemble.py` call `ffmpeg` and `ffprobe` from your PATH (or `VIDEOGUARD_FFMPEG` / `VIDEOGUARD_FFPROBE`); the plan lint and all preflight scripts need neither.

### Claude.ai

Download the source archive from **Code → Download ZIP**, extract it, rename the project directory to `video-guard`, and ZIP that directory with `SKILL.md` inside it. Upload it through Claude's custom Skills interface if available on your plan. Python execution and custom Skills availability depend on your environment.

## Quick start

For an edit, ask your agent:

> Use VideoGuard to cut a 20-second vertical edit from the clips in this folder to this track. Write the edit plan first, show me the cards, then render, verify and show me the contact sheet. Do not post anything.

For generation, ask:

> Use VideoGuard in Detective mode. Interview me one question at a time before preparing an image or video prompt. Check model compatibility, references, generation cost, protected elements and acceptance criteria. Ask for approval before any paid generation.

| Mode | Best for |
| --- | --- |
| QUICK | One straightforward image or video prompt |
| DETECTIVE | Unclear, expensive or preservation-critical tasks |
| SENIOR | Multi-shot planning, handoffs, budget and approval gates |

### Run the local engine

Python 3.9 or later. No third-party Python packages required.

```bash
python -m unittest discover -s tests -v
python scripts/guard.py preflight tests/example-brief.json
python scripts/higgsfield_quote.py tests/example-quote.json
```

The example includes unknown cost and capability information; a REVIEW verdict is expected. The second command prints cost-query arguments only. See the [engine reference](references/v3-engine.md) for additional commands.

### Example: architectural video

A client wants a night-time version of an architectural render without changing the building geometry. VideoGuard asks about the reference, desired camera movement, duration, strict preservation constraints and budget. It warns about camera moves that reveal unseen geometry, prepares a prompt, and recommends checking the resulting frames before accepting the clip.

### Example: credit ceiling

Four shots at 20 credits each need 80 credits for one attempt per shot. With one retry per shot the maximum rises to 160 credits. A 100-credit budget leaves only one extra attempt; VideoGuard's budget checker rejects the full retry plan. These are illustrative rates, not provider quotes.

## Supported workflows

Higgsfield / Seedance, Runway, Kling, Veo, GPT Image, Nano Banana, FLUX and other generators through model-specific prompt guidance. Direct generation API integrations are not included. The Higgsfield adapter can prepare a cost-only query; live use requires the official authenticated CLI and consent.

## Documentation

- [Agent skill](SKILL.md)
- [Montage protocol and CLI](references/v5-montage.md)
- [Failure catalogue](references/failures.md)
- [Delivery](references/delivery.md)
- [Engines and agents](references/engines.md)
- [Engine and CLI](references/v3-engine.md)
- [Interview method](references/interview.md)
- [Model guidance](references/models.md)
- [Image planning](references/image.md)
- [Image-to-video handoff](references/handoff.md)
- [Budget and retry strategy](references/cost.md)
- [Evaluation](references/evaluation.md)
- [Upstream inspiration and official sources](references/sources.md)

## Validation & limitations

The v5.1 package passes 158 local tests; 24 of them render and inspect synthetic clips and are skipped when FFmpeg is absent. The tests cover deterministic rules and signal measurements, not live model performance or editorial quality. Bar and padding detection are heuristics over sampled frames: a deliberate layout can trip them and unusual footage can slip past, which is why a waiver needs a written reason and a person still looks at the sheet. The subtitle and empty-hook detectors are tuned on synthetic clips: outlined white text in the bottom quarter and a small object on black; thin unoutlined text or subtitles placed high can slip past. Judge-panel scores are reviewer opinions over a few frames, not audience data. Interface margins and platform limits in `data/platforms.json` are heuristics to confirm. Prompt linting is heuristic, image compatibility uses metadata and agent inspection, and token estimates are not provider tokenizer counts. A passing preflight is not a guarantee of success. Prices and capabilities must be confirmed before paid actions. Actual credit savings and Claude/Higgsfield live compatibility have not been measured.

## Credits & references

Independent implementation inspired by adaptive interviewing, model-specific creative prompting and generation preflight practices:

- [Grill Me — RobMitt](https://github.com/RobMitt/grill-me-skill): sequential interview technique.
- [Higgsfield Seedance — hugojsfranca](https://github.com/hugojsfranca/higgsfield-seedance): preflight concept; repository access was unavailable during the prior review.
- [Nano Banana Image Skill — Emily2040](https://github.com/Emily2040/nano-banana-image-skill): model-aware prompt structure.
- [Higgsfield official CLI](https://higgsfield.ai/blog/higgsfield-cli): cost-query integration reference.
- [Claude Agent Skills](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview): skill conventions.

No upstream repository code is imported. See [all sources](references/sources.md). VideoGuard is not affiliated with Anthropic, OpenAI, Google, Runway or Higgsfield.

## License

[MIT](LICENSE). Third-party projects named above keep their own licences; none of their code is included here.

<p align="center"><strong>Think before you generate.</strong><br>Built by <a href="https://github.com/icedracon">icedracon</a>.</p>
