---
name: public-media-automation-guardrails
description: "Use when building or operating public-facing AI media automation: generated image/video quality gates, social posting rails, OBS/livestream cohost workflows, receipt logs, operator approval, and guarded autonomous actions."
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [public-media, automation, quality-gates, livestream, social-posting, obs, receipts]
    related_skills: [xurl, youtube-video-prep, youtube-shorts-clips]
---

# Public Media Automation Guardrails

## Overview

Use this class-level umbrella when an agent is allowed to create, transform, display, or publish media in public: generated images/videos, social media assets, OBS overlays, livestream cohost cues, live tweets, clip markers, and persona-driven posting rails.

The central rule: generator success is not public acceptance. A file existing, an API returning `success: true`, or a livestream trigger firing does not mean the artifact/action should be shown to an audience. Public media automation needs receipts, deterministic gates, narrow control surfaces, and explicit approval modes before autonomy.

## When to Use

- Building a generated-media pipeline that may produce prompt-misaligned, illegible, brand-unsafe, or provenance-poor artifacts.
- Adding quality gates before posting AI images/videos/text to X, LinkedIn, YouTube, or other public surfaces.
- Building an OBS-connected AI/persona livestream cohost with overlays, chimes, TTS, scripted interruptions, live-tweet drafts, or clip markers.
- Designing posting rails where text, media path, uploaded media ID, and returned post ID must not drift.
- Turning a one-off media automation script into a durable workflow with quarantine, receipts, and rollback.

Do not use this skill for purely local/private media editing with no automation or public distribution risk.

## Operating Thesis

Do not ship a smarter cannon that produces more slop. Ship the boring bouncer at the end of the cannon.

For livestreams, the cohost is not “a smarter chatbot on stream.” It is a receipt-driven stage manager: follow the run-of-show, surface artifacts, mark clip-worthy moments, draft concise public copy, and interrupt rarely enough that interruption means something.

## Shared Artifact / Action Contract

Every artifact or public action should have a receipt before execution:

```json
{
  "type": "generated_image|overlay|tweet|clip_marker|speak",
  "provider": "provider-or-adapter",
  "model": "model-if-any",
  "prompt_sha256": "...",
  "output_path": "...",
  "source_signal": "run_of_show|manual|transcript|scheduler",
  "why_now": "one sentence",
  "quality_gate": {"passed": true, "failures": []},
  "approval_state": "dry_run|operator_approved|scripted_autopilot|guarded_live",
  "public_result_id": null
}
```

Minimum fields:

1. source signal and action type
2. generated file/path or proposed public text
3. provider/model or adapter
4. prompt/config hash or version
5. deterministic gate verdict
6. vision/OCR/slop gate verdicts where relevant
7. approval state and operator decision
8. public result IDs after execution

No receipt, no post. No receipt, no stream mutation.

## Generated Media Quality Gates

### Gate ladder

1. **Deterministic file gate**
   - file exists and opens
   - expected type/format
   - minimum dimensions and bytes
   - aspect ratio in bounds
   - sidecar fields present
   - forbidden prompt/caption terms absent

2. **Composition gate**
   - For memes, thumbnails, banners, and public images with text, generate background only.
   - Prompt the image model with `No text. No words. No letters. No watermark.`
   - Composite exact text with deterministic code, usually Pillow.
   - Verify the final render, not only the raw model output

3. **Vision/entity gate**
   - required entities present
   - forbidden entities absent
   - brand/persona constraints satisfied
   - no unrequested logos, cursed mascot drift, or unsafe scenes

4. **OCR/legibility gate**
   - primary caption readable at phone size
   - no clipped text
   - no hallucinated pseudo-text in important regions
   - contrast sufficient for a two-second glance

5. **Narrative-sequence gate (multi-page sets: comics, carousels, storyboards)**
   - Run two levels, not one:
     - **Page level (micro):** each page must compress its intended idea/hook clearly.
     - **Series level (macro):** transitions, act arcs, and full-sequence argument must cohere.
   - Use explicit spec files (JSON) for both levels:
     - `page_specs.json`: shared style gates + per-page compression hooks.
     - `series_specs.json`: continuity rules, act goals, transition intents, forbidden failures.
   - Generate per-page receipts and per-series reports; do not accept a set as done until both gates pass.
   - Use targeted regeneration from gate outputs (`must_fix`) rather than full reruns.

6. **Quarantine / review**
   - failed artifacts are not posted
   - copy/move artifact and receipt to quarantine
   - log exact failure
   - regenerate or route to human review

### Provider fallback pattern

When the canonical generator is unavailable, rate-limited, or economically blocked:

1. log the provider failure without leaking secrets
2. fall back to the configured secondary provider
3. mark `fallback_from` in the sidecar
4. run the same gates on the fallback output
5. never treat fallback output as automatically acceptable

## Public Posting Rails

For X/social posting automation:

1. Pause only the scheduled writers that might conflict with the manual/agent burst.
2. Generate/select media.
3. Run gates and create receipts.
4. Build an explicit manifest: copy text → image path → uploaded media ID.
5. Post one public write per command.
6. Verify each returned ID with a read command.
7. Update dedupe/seen state if a manual reply should not be answered again by a watcher.
8. Restart only the intended timers.

For public campaign kickoff posts or cohort updates, preserve the same receipt discipline even when there is no media: draft the copy locally, open a public-action receipt before posting, verify the target account identity with a cheap read, execute one write, then close the receipt with the returned post ID/URL. If posting fails because of credits, auth, or browser login state, preserve the draft and append a failed receipt rather than silently treating the draft as public. See `references/season-0-public-posting-failure-2026-05.md`.

This prevents media-ID drift, duplicate replies, confidently publishing the wrong image under the right sentence, and the quieter failure mode where a public claim is only a local draft.

## Livestream Cohost Guardrails

### Modes, in order

1. `dry_run`
   - No OBS writes.
   - No X writes.
   - Print proposed actions and write JSONL receipts.

2. `operator_approved`
   - Draft chimes, overlays, tweets, and clip markers.
   - Operator approves/skips/edits before public or OBS action.

3. `scripted_autopilot`
   - Execute prewritten run-of-show cues only.
   - No unscripted tweets.

4. `guarded_live`
   - Use transcript/event triggers to propose interruptions.
   - Hard cooldowns and privacy/slop gates mandatory.

### Architecture

Use a local conductor process:

- `run_of_show.yaml` defines stream title, segments, cue times, allowed actions, tweet prompts, and scripted lines.
- Engine emits `ProposedAction` objects with `why_now`, segment id, action type, text, risk, and approval state.
- Receipt logger writes JSONL before execution.
- OBS adapter handles narrow surfaces only: browser-source overlay first; scene/source toggles later.
- TTS/audio adapter generates short audio files first; virtual live audio later.
- X/social adapter follows the public posting rail above.

### OBS setup checklist

1. Enable OBS WebSocket server.
2. Default port: `4455`.
3. Set a password manually; never paste it into chat.
4. Store credentials in a local `.env` file outside logs.
5. Add a browser source for the overlay, matching canvas resolution.
6. Start audio with generated files/media source; defer virtual live audio until dry-run proof.
7. Probe before implementation:

```bash
lsof -nP -iTCP:4455 -sTCP:LISTEN || true
python3 scripts/check_obs.py
```

If port 4455 refuses connection, OBS is running but websocket control is unavailable. Fix OBS settings before debugging code.

### Cohost action types

- `overlay`: lower-third, title card, receipt card.
- `speak`: short cohost line via TTS/audio file.
- `tweet`: draft/post public update.
- `scene`: switch scene or toggle a source.
- `clip_marker`: timestamp marker for shorts/post-stream editing.
- `research_note`: save link/claim without publishing.

Every proposed action must include `why_now`, `source_signal`, `segment_id`, `risk_level`, `cooldown_ok`, and `approval_state`. If the agent cannot explain why the interruption is useful in one sentence, skip it.

## Support Files

- `references/generated-media-quality-gates.md` — archived original generated-media quality-gate skill body.
- `references/generated-media-marvin-nano-banana-slop-filter-2026-05.md` — session pattern for Nano Banana fallback, deterministic text compositing, slop-filter repo skeleton, and VPS posting rails.
- `references/comic-page-compression-gates.md` — reusable series-level quality pipeline for multi-page comics: shared gates + page hooks + per-page receipts + targeted failed-page regeneration loop.
- `references/metadata-first-video-calendar-and-bounties.md` — pattern for 12-week/daily public video calendars where scripts are generated day-of from outcome logs, plus token-bounty receipt guardrails.
- `references/livestream-cohost-automation.md` — archived original livestream cohost skill body.
- `references/livestream-marvin-cohost-mode-scaffold-2026-05.md` — first Marvin scaffold with run-of-show shape, OBS findings, and MVP layout.
- `references/offline-demo-video-fallback-2026-06.md` — fallback when avfoundation screen recording fails in background sessions: PIL frame rendering + ffmpeg assembly pattern for narrated demo videos.
- `references/offline-demo-marvin-voice-2026-06.md` — ElevenLabs custom persona voice verification, config switch pattern, and restoration workflow for Marvin voiceover generation.

## Common Pitfalls

1. **Treating API success as acceptance.** `success: true` often means only that a file exists.
2. **Asking image models to do precise typography.** Generate background only and composite text deterministically.
3. **Publishing without a manifest.** Always map public copy → media path → uploaded media ID → returned post ID.
4. **Starting with real-time transcript-to-X.** That is a privacy incident waiting politely.
5. **Debugging OBS code before checking port 4455.** Confirm the WebSocket server is listening first.
6. **Using deep OBS mutation in v1.** Browser-source overlays are safer than arbitrary scene/source control.
7. **Routing live TTS as the first audio implementation.** Generated audio files are easier to inspect and verify.
8. **Letting persona mask missing receipts.** Audience-facing automation needs artifacts and logs, not vibes.
9. **Recording transient credential failures as durable limitations.** Record required env vars and clean SKIP behavior instead.
10. **Letting paid-provider depletion create failed units.** Expected no-credit states should exit cleanly with a clear SKIP reason.
11. **Silently falling back on persona voice selection.** When a user requests a named persona/voice (e.g. "Marvin"), verify it exists in the active provider account first. The built-in `text_to_speech` tool does not expose provider or `voice_id` parameters. If the persona is missing, stop and present the available voice list — do not generate with a mismatched voice, because persona drift is a brand failure.

## Verification Checklist

- [ ] Every artifact/action has a receipt before public execution.
- [ ] Generated files pass deterministic gates before model/vision review.
- [ ] Public-image text is composited deterministically or explicitly OCR-verified.
- [ ] Failed artifacts are quarantined rather than posted.
- [ ] Posting manifest maps copy, media path, uploaded media ID, and public result ID.
- [ ] OBS WebSocket availability is probed before adapter debugging.
- [ ] Livestream modes progress from dry run to operator approval before autonomy.
- [ ] Public writes are verified with readbacks.
