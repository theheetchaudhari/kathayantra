# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Kathayantra serves five target user groups equally:

- **Students** recording lectures.
- **Developers** recording technical discussions.
- **Teams** recording meetings.
- **Researchers** conducting interviews.
- **Individuals** maintaining voice notes.

Shared situation and job: users have unstructured spoken recordings and need to understand, organize, retrieve, and revisit specific ideas, decisions, questions, and follow-ups without re-listening to the entire audio.

## Product Purpose

**Tagline:** Every recording has more to say. Find it.

Kathayantra is an AI-powered audio knowledge organization platform that transforms unstructured audio recordings into structured, hierarchical, searchable, and evidence-backed knowledge.

It is **not** merely an audio transcription app, podcast platform, or AI summarization tool. Success means a visitor can understand the product and explore a read-only sample recording before signing in, and an authenticated user can upload their own recording and reliably navigate from structured knowledge items back to verified transcript excerpts and exact original audio timestamps.

## Positioning

Unlike generic transcript dumps or ungrounded AI summaries, Kathayantra keeps the original stored transcript as the single source of truth and requires explicit, database-validated evidence links (`transcript_segments` IDs) between every extracted knowledge item and the spoken moment in the recording. Authoritative timestamps and speaker references are resolved from stored transcript records rather than invented by the language model; when evidence is insufficient, uncertainty is represented explicitly.

## Operating Context

- **Public surface (`/`):** Explains the product and the Audio → Transcript → Topics → Knowledge → Evidence transformation before sign-in.
- **Public read-only demo (`/demo`, `/demo/recordings/:demoId`):** Allows visitors to explore a clearly labeled static sample recording with real audio playback, transcript search, topic tree, knowledge items, and evidence-to-audio synchronization without creating an account, weakening RLS, or triggering paid AI processing.
- **Controlled demo authentication (`/login`):** Operator-provisioned Supabase Auth accounts; `/signup` redirects to `/login`.
- **Authenticated workspace (`/recordings`, `/recordings/:recordingId`):** Private recordings library, direct-to-Storage upload with progress/cancel/cleanup, 5-stage asynchronous processing timeline with stage-based safe retry, hierarchical Topic Tree + Knowledge Explorer (`overview`, `fact`, `decision`, `question`, `action_item`), paginated Unicode/Indic transcript viewer, and WaveSurfer.js playback synchronized with evidence timestamps.
- **Architecture & runtime:** React + Vite + Tailwind CSS v4 frontend (`.js`/`.jsx` only) separate from FastAPI backend, PostgreSQL-backed Python worker, private Supabase Storage, Supabase PostgreSQL with Row Level Security (`supabase/migrations/`), and Sarvam AI (`saaras:v4` Batch transcription, `sarvam-105b` knowledge extraction/merging).

## Capabilities and Constraints

- **Implemented MVP capabilities (in current build):**
  - Audio upload (`MP3`, `WAV`, `M4A`; private Storage bucket, 50 MiB limit, direct signed-URL upload handshake).
  - Asynchronous speech-to-text transcription (`saaras:v4` Batch), language detection, speaker diarization where supported, and timestamp preservation.
  - Hierarchical topic and subtopic generation with extraction of facts, decisions, questions, and action items.
  - Interactive hierarchical knowledge exploration with evidence links back to original transcript segments and audio timestamps.
  - Stage-based processing status and safe retry preserving completed earlier stages and cached payloads.
  - Public read-only sample demo isolated from user accounts, RLS, and Sarvam APIs.
- **Durable constraints:**
  - Initial maximum recording duration: 30 minutes (1800 seconds); development/testing baseline: 5-minute recording.
  - Never invent transcript excerpts, timestamps, speaker identities, decisions, facts, or evidence references.
  - All API credentials and privileged keys stay strictly on the backend; Row Level Security protects user-owned data; original recordings remain in private Storage.
  - Frontend uses JavaScript and JSX (`.js`, `.jsx`) only — no TypeScript (`.ts`/`.tsx`).
  - Controlled-demo authentication policy remains in effect (no self-service signup, password reset, or email verification).
- **Explicitly deferred / not in current build (do not fabricate or claim live):**
  - Ask Kathayantra / conversational evidence-backed Q&A UI.
  - Structured note exports (Markdown/JSON).
  - Public signup, password reset, email verification, multi-user collaborative editing, or team workspaces.
  - Billing, pricing plans, or payment flows.
  - Live real-time streaming transcription, podcast hosting/public feeds, and native mobile applications.
- **Open / unverified product facts:**
  - Regional-language transcription accuracy: live `saaras:v4` testing observed `hi-IN` (`0.996` confidence) with one Odia-script segment; Marathi and Gujarati accuracy are not yet verified or claimed.
  - Final full-text/semantic search indexing strategy (`tsvector` + GIN vs. `pgvector`) remains undecided.
  - Full live audio-to-knowledge E2E tuning on a 5-minute real recording remains recommended before scaling to the 30-minute cap.

## Brand Commitments

- **Product name & tagline:** Kathayantra — *"Every recording has more to say. Find it."*
- **Approved logo:** `frontend/public/logo.png` (rendered via `frontend/src/components/ui/BrandMark.jsx`; never redraw, recolor, replace, or invent a substitute logo).
- **Binding creative direction (preserve; do not replace with generic SaaS styling):** Warm editorial technology, documented in `docs/DESIGN_SYSTEM.md` and `docs/Kathayantra_Frontend_Design_Brief.md`.
- **Binding brand palette:** Coolors tokens in `frontend/src/index.css` — Golden Sand (`#E1CE7A`), Cream (`#FBFFB9`), Apricot Cream (`#FDD692`), Burnt Peach (`#EC7357`), Mauve Bark (`#754F44`), plus warm editorial neutrals.
- **Binding typography:** `Instrument Serif` (display/hero, regular & italic), `Manrope` (UI/body/tabular metadata), and `Noto Sans Devanagari` (Indic/Unicode fallback).
- **Binding motion direction:** GSAP + `ScrollTrigger` registered once in `frontend/src/lib/motion.js` with `gsap.context()` cleanup and `prefers-reduced-motion` support. No additional animation framework.
- **Honest communication:** Zero fabricated testimonials, customer logos, usage metrics, or unsupported feature claims.

## Evidence on Hand

- `frontend/public/logo.png` — Official brand logo (`1536×1024` RGB PNG on `#FDF6E1` cream background).
- `frontend/public/demo/architecture-review-demo.wav` — Locally synthesized two-speaker sample WAV (`2:10` / `130s`, `2.7 MB`, frame-exact timestamps) powering the public read-only demo.
- `frontend/src/data/demoRecordings.js` — Static precomputed demo dataset (`12` segments, `9` topics, `8` knowledge items) matching backend response shapes.
- `demo_recoording.mp3` — Root test audio artifact (used for backend/Storage QA only; not a public marketing claim).
- `docs/PRODUCT_CONTEXT.md`, `docs/DESIGN_SYSTEM.md`, `docs/Kathayantra_Frontend_Design_Brief.md`, `FRONTEND_EXPERIENCE_REPORT.md`, `docs/PROJECT_STATUS.md` — Authoritative repository documentation.
- **Explicit absences (do not fabricate):** No customer testimonials, no partner/customer logos, no production usage metrics, no press quotes, and no verified Marathi/Gujarati accuracy benchmarks.

## Product Principles

1. **Transcript as source of truth:** Every structured insight traces back to real, DB-validated transcript segments and resolved audio timestamps; uncertainty is explicit when evidence is insufficient.
2. **Honest presentation over hype:** Show the real product transformation and clearly label sample data as static and read-only; never fabricate capabilities, metrics, or testimonials.
3. **Calm, editorial comprehension over dashboard clutter:** Help users scan hierarchy, inspect evidence, and return to exact moments quickly instead of drowning them in generic SaaS chrome.
4. **Strict separation of public demo and private data:** Keep the public demo completely isolated from Supabase Auth, RLS, user libraries, and paid AI APIs.
5. **Preserve approved identity and engineering guardrails:** Maintain the brand palette, typography, logo, GSAP motion direction, JS/JSX convention, and backend/security boundaries across future iterations.

## Accessibility & Inclusion

- **WCAG AA contrast target** across light and dark editorial surfaces (verified in `docs/DESIGN_SYSTEM.md`).
- **Reduced motion:** Full `prefers-reduced-motion` support in both JS (`frontend/src/lib/motion.js`) and CSS (`@media (prefers-reduced-motion: reduce)`).
- **Indic / multilingual script support:** `Noto Sans Devanagari` fallback and `.indic-text` readability rules for Unicode transcript segments.
- **Responsive & keyboard standards:** Verified across `1440px`, `1280px`, `768px`, `390px`, and `360px` with zero horizontal overflow, semantic landmarks/headings, keyboard-accessible controls, visible focus states, accessible labels on icon-only controls, useful alt text, and never communicating state through color alone.
