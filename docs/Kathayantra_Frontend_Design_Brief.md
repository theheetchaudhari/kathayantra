# Kathayantra — Frontend Experience & Visual Design Brief

**Document type:** Product design and implementation brief  
**Product:** Kathayantra  
**Tagline:** Every recording has more to say. Find it.  
**Status:** Proposed direction for the next frontend phase  
**Scope:** Public homepage, interactive preloaded demo, and refinement of the existing authenticated application

---

## 1. Product experience goal

Make Kathayantra understandable and explorable before a visitor signs in or uploads anything.

A first-time visitor should be able to:
1. Understand what Kathayantra does within a few seconds.
2. See how a recording becomes structured, searchable knowledge.
3. Open a precomputed sample recording and explore its transcript, topics, knowledge items, evidence and audio timestamps.
4. Enter the existing authenticated application to upload and process their own recordings.

The public demo is an introduction to the product, not a fake replacement for the real workflow. Clearly label sample content as demo data.

## 2. Product surfaces and route model

Keep the public experience separate from the authenticated product.

| Surface | Proposed route | Access |
|---|---|---|
| Public homepage | `/` | Public |
| Interactive demo library / entry | `/demo` | Public |
| Sample recording workspace | `/demo/recordings/:demoId` | Public, read-only |
| Existing controlled login | `/login` | Public |
| Existing recordings application | `/recordings` | Authenticated |
| Existing recording workspace | `/recordings/:recordingId` | Authenticated |

Preserve existing authenticated routes and session behavior. Verify current routing before changing it. Do not break redirects, auth restoration, ownership checks, RLS, or protected routes.

## 3. Brand palette

Use the supplied Coolors palette as the primary brand palette:

| Token | Hex | Suggested role |
|---|---|---|
| Golden Sand | `#E1CE7A` | Warm highlight, selected states, small accent surfaces |
| Cream | `#FBFFB9` | Light background, subtle panels, generous negative space |
| Apricot Cream | `#FDD692` | Secondary accent, illustrations, timeline highlights |
| Burnt Peach | `#EC7357` | Primary CTA, active indicators, important emphasis |
| Mauve Bark | `#754F44` | Deep brand tone, headings, dark surfaces and footer |

### Usage rules
- Treat `#754F44` as the deep anchor and `#EC7357` as the strongest action accent.
- Use `#FBFFB9` and warm off-white neutrals for light surfaces.
- Use `#E1CE7A` and `#FDD692` sparingly to add warmth and depth.
- Do not place small cream/yellow text on pale yellow backgrounds.
- Check text and interactive-state contrast. Where palette colors do not meet contrast requirements, use a suitable near-black or white foreground rather than forcing the palette.
- Avoid turning every section into a different solid palette stripe. Use the colors as a coherent system with neutral supporting tones.
- Avoid generic purple-blue AI gradients and excessive glassmorphism.

Suggested CSS custom properties:

```css
:root {
  --color-golden-sand: #E1CE7A;
  --color-cream: #FBFFB9;
  --color-apricot-cream: #FDD692;
  --color-burnt-peach: #EC7357;
  --color-mauve-bark: #754F44;

  --color-ink: #241B18;
  --color-paper: #FFFDF6;
  --color-muted: #766D66;
  --color-border: rgba(117, 79, 68, 0.16);

  --font-display: "Instrument Serif", Georgia, serif;
  --font-sans: "Manrope", system-ui, sans-serif;
}
```

These are starting tokens, not permission to ignore the current design system. Inspect existing CSS and consolidate rather than duplicating token systems.

## 4. Logo and brand assets

The Kathayantra logo is already expected to exist in the frontend public assets.

Before implementation:
- Inspect `frontend/public/` and identify the exact logo files.
- Use the existing approved logo; do not redraw, replace, recolor or invent a new logo.
- Check available light/dark variants and transparent padding.
- Use the correct logo variant against each surface.
- Do not hardcode a guessed asset filename. Confirm the actual path first.
- Set useful alt text for meaningful logo images.

## 5. Visual direction

**Creative direction: warm editorial technology.**

The interface should feel like a thoughtful audio research instrument: precise, tactile, calm, expressive and human. It should not look like a generic AI dashboard template.

### Typography — premium editorial pairing

Typography is a major part of the brand. Do not settle for the default Inter/Arial-only SaaS look.

Use this proposed pairing unless the existing project already has an equally strong, properly licensed pairing:

- **Display / hero:** `Instrument Serif` — use for oversized editorial headlines, selected section titles and occasional italic emphasis. Its expressive, literary character should make the brand feel thoughtful and memorable.
- **Interface / body:** `Manrope` — use for navigation, paragraphs, buttons, labels, dashboard UI and readable product text.
- **Technical accents:** use `Manrope` with tabular numerals for timestamps, durations, audio metadata and data-heavy labels. Do not introduce a third font unless there is a clear design reason.

Implementation guidance:
- Load fonts using a reliable, production-appropriate method. Prefer self-hosted WOFF2 files where practical; otherwise use the official Google Fonts CSS endpoint with sensible fallbacks.
- Check font licensing and ensure the selected weights are actually available.
- Define reusable CSS font-family and weight tokens. Do not scatter arbitrary font-family declarations through components.
- Use Instrument Serif selectively. Do not set long paragraphs, buttons or dense dashboard controls in the display font.
- Create a deliberate type scale for desktop and mobile using responsive sizing such as `clamp()`.
- Use strong hierarchy, generous line-height, readable line lengths and carefully controlled letter spacing.
- Avoid fake luxury styling, excessive all-caps labels and overly thin body text.
- Do not justify paragraphs by default. Use left-aligned text for readability; reserve centered alignment for short hero statements or intentional section moments.
- Verify contrast, wrapping and layout after fonts load, including on narrow mobile screens.

### Layout
- Use a clear grid, deliberate asymmetry and large whitespace.
- Use strong section transitions and visual rhythm.
- Keep product UI denser and more functional than the marketing homepage.
- Use consistent spacing, radii, borders and elevation tokens.
- Avoid card nesting and repetitive grids of identical rounded cards.

### Imagery and product visuals
- Prioritize real product screenshots or carefully composed UI mockups based on the actual application.
- Build a visual explanation of the transformation:
  **Recording → Transcript → Topics → Knowledge → Evidence**
- Audio waveforms, timestamp markers, transcript excerpts and connected topic structures can become distinctive visual motifs.
- Do not use unrelated stock photos of people wearing headphones as the main product explanation.
- Do not fabricate capabilities that do not exist.

## 5A. Sound and music direction

Sound can reinforce the identity because Kathayantra is an audio product, but it must never get in the visitor's way.

- Do not autoplay music or sound effects.
- The homepage must be fully understandable and usable with sound off.
- Do not add a persistent soundtrack merely to make the site feel premium.
- If an ambient sound layer is explored, make it subtle, optional and controlled by a clearly labeled sound toggle that is off by default. Start playback only after an explicit user gesture.
- Prefer a short, original, abstract sonic texture inspired by a recording resolving into organized knowledge: a soft tonal bed, gentle pulse or restrained transition cue.
- Do not use commercial songs, recognizable melodies or copyrighted music.
- Keep all essential information visual; never communicate status only through sound.
- Respect reduced-motion and reduced-sensory preferences. Provide a way to mute all optional audio immediately.
- Keep audio assets small and avoid loading them until the user opts in.
- In the actual demo workspace, prioritize the sample recording itself. Do not mix background music into sample playback.

The premium feeling should come primarily from typography, composition, motion, spacing, color and product storytelling—not from adding background music.

## 6. Homepage structure

### A. Navigation
- Existing Kathayantra logo.
- Short links: Product, How it works, Demo.
- Primary CTA: Explore demo.
- Secondary action: Sign in.
- Responsive mobile navigation with keyboard support.

### B. Hero
- Oversized, high-impact editorial headline.
- Suggested headline: **“Your recordings are full of knowledge. Find it.”**
- Supporting copy that explains the transformation from long audio to structured, searchable, evidence-backed knowledge.
- Primary CTA: Explore the demo.
- Secondary CTA: Sign in.
- A distinctive product preview composed from real interface elements: waveform, transcript, topic map and evidence timestamp.
- Strong first-screen composition; do not make visitors scroll to understand the product.

### C. Interactive product preview
Show a short sample recording being transformed into:
- Transcript segments.
- Speakers and timestamps where supported by the sample.
- Topics and subtopics.
- Facts, decisions, questions and action items.
- Evidence links that jump to the relevant transcript moment.

### D. How it works
Three or four clear steps:
1. Add a recording.
2. Transcribe and structure it.
3. Explore topics and extracted knowledge.
4. Return to the exact moment with evidence.

Only describe functionality that the current backend supports.

### E. Demo invitation
A prominent section that opens the preloaded demo immediately. State that it is sample content and read-only.

### F. Use cases / feature explanation
Explain relevant use cases such as lectures, technical discussions, meetings and interviews without inventing customers, testimonials or performance claims.

### G. Closing CTA and footer
Repeat the demo CTA, provide sign-in access, and include concise product navigation.

## 7. Preloaded demo experience

The demo should be a real, explorable, read-only sample experience.

### Demo content
Prepare one carefully selected sample recording with:
- A playable sample audio asset.
- Transcript segments and timestamps.
- Speaker labels only if supported by the prepared sample.
- Hierarchical topics and subtopics.
- Knowledge items across supported categories.
- Evidence links from each item to transcript segments and timestamps.
- A concise recording overview.

### Data and isolation
- Prefer a dedicated seeded demo tenant/recording or a dedicated read-only demo data path after inspecting the existing schema and RLS design.
- Do not expose another user's data or weaken RLS.
- Do not put a service-role key or privileged database credential in the browser.
- Never let public visitors modify or delete shared demo data.
- Do not trigger Sarvam processing each time the demo opens.
- Do not silently mix demo records with a real user's recordings.
- Keep demo labeling visible in the interface.
- If a secure public read path cannot be implemented without changing security boundaries, report the required design before implementing it.

### Demo interactions
- Browse sample recordings (one is sufficient for the first release).
- Play, pause, seek and change playback speed.
- Select a topic and inspect its subtopics and knowledge items.
- Select a knowledge item and jump to its evidence timestamp.
- Navigate to the matching transcript segment.
- Search within the prepared demo transcript if practical.
- Show a clear “Upload your own recording” CTA that leads to the existing login/application workflow.

## 8. Existing authenticated product UI

Preserve and improve the existing application:
- Login and session restoration.
- Recordings list and empty state.
- Upload modal and upload progress.
- Processing status, failure explanation and retry.
- Recording workspace.
- Knowledge panel and topic tree.
- Transcript viewer and pagination.
- Audio player and evidence synchronization.

Improve visual consistency, responsive behavior, feedback, loading/empty/error states and interaction clarity. Do not replace working API behavior with static mock data.

## 9. Motion and GSAP

Use GSAP for purposeful, polished motion:
- Hero text entrance with staggered word/line reveal.
- Hero product visual reveal.
- Scroll-triggered section entrances.
- Subtle pinned or scrubbed transformation sequence showing audio becoming structured knowledge, only if it improves comprehension.
- Small transitions for topic selection and evidence navigation where appropriate.

Implementation rules:
- Use GSAP and `ScrollTrigger` only where they add meaning.
- Register plugins once in a controlled module.
- Use `gsap.context()` and clean up with `ctx.revert()` in React effects.
- Avoid creating duplicate ScrollTriggers during route changes or React Strict Mode.
- Respect `prefers-reduced-motion`; provide a meaningful no-motion experience.
- Do not animate essential content in a way that delays access.
- Avoid scroll hijacking, excessive parallax, perpetual motion and animation that harms mobile performance.
- Keep animation performant: prefer transforms and opacity.
- Test on mobile and lower-powered hardware.

## 10. Technical constraints

- Frontend: React, Vite, JavaScript and JSX.
- Tailwind CSS v4 remains in use.
- Use `.js` and `.jsx` only. No TypeScript or TSX.
- Preserve existing router, state management, query caching, validation and API client conventions unless a demonstrated issue requires change.
- GSAP may be added as a frontend dependency.
- Do not add another animation framework.
- Do not change backend, database schema, authentication architecture or AI pipeline merely to support visual design.
- No fake AI processing or fabricated live status.
- No API secrets in frontend code.
- Do not change the existing controlled-demo authentication policy.

## 11. Responsive and accessibility requirements

Verify at minimum:
- Desktop: 1440px and 1280px.
- Tablet: 768px.
- Mobile: 390px and 360px.

Requirements:
- No horizontal overflow.
- Semantic headings and landmarks.
- Keyboard-accessible navigation and controls.
- Visible focus states.
- Accessible labels for icon-only controls.
- Sufficient text contrast.
- Reduced-motion support.
- Useful alt text.
- Do not communicate state through color alone.

## 12. Quality bar and acceptance criteria

The work is complete only when:
- The public homepage works at `/`.
- The existing login works at `/login`.
- Existing authenticated routes remain protected and functional.
- Visitors can enter and explore the read-only preloaded demo without signing in.
- Demo audio playback, transcript navigation and evidence timestamp navigation work.
- Demo data cannot be modified or leaked into user accounts.
- The real authenticated upload and recording workflow still uses the existing backend.
- The visual design consistently uses the supplied palette and existing logo.
- GSAP animations work without console errors, duplicate triggers or reduced-motion violations.
- Desktop and mobile layouts are visually inspected.
- Lint, tests and production build pass.
- Any remaining limitation is documented honestly.

## 13. Explicit non-goals

Do not implement in this phase:
- Ask Kathayantra / conversational Q&A.
- Markdown or JSON export.
- Public signup, password reset or email verification.
- Billing, pricing plans or payment flows.
- New AI capabilities.
- Unrequested backend or database redesign.
- Fake testimonials, customer logos, usage numbers or unsupported claims.

---

**Design principle:** The homepage persuades. The demo proves. The authenticated application delivers.
