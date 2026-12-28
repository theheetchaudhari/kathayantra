# Design System — Kathayantra

**Status:** Implemented (Frontend Experience & Product Presentation Milestone)  
**Creative Direction:** Warm editorial technology  
**Source Brief:** [Kathayantra_Frontend_Design_Brief.md](file:///f:/kathayantra/docs/Kathayantra_Frontend_Design_Brief.md)

## 1. Brand Palette (Supplied Coolors Tokens)

Defined in `frontend/src/index.css` via Tailwind CSS v4 `@theme` and CSS custom properties:

| Token | Hex | CSS Variable | Role |
| --- | --- | --- | --- |
| Golden Sand | `#E1CE7A` | `--color-golden-sand` | Warm highlights, unplayed waveform bars, selected topic accents |
| Cream | `#FBFFB9` | `--color-cream` | Atmospheric highlights, display accents on Mauve Bark surfaces |
| Apricot Cream | `#FDD692` | `--color-apricot-cream` | Secondary warm highlight, subtle badges, text selection tint |
| Burnt Peach | `#EC7357` | `--color-burnt-peach` / `--color-brand` | Primary action CTA, active waveform progress, active timestamp chip |
| Mauve Bark | `#754F44` | `--color-mauve-bark` / `--color-brand-strong` | Deep brand anchor, italic display headings, active filter chips, demo banner |
| Mauve Bark Deep | `#563830` | `--color-mauve-bark-deep` | Footer canvas and recessed dark surface |
| Logo Cream | `#FDF6E1` | `--color-logo-cream` | Matches sampled corner background of `frontend/public/logo.png` |

### Supporting Warm Editorial Neutrals

- **Paper Canvas:** `#FFFDF6` (`--color-canvas`)
- **Surface:** `#FFFFFF` (`--color-surface`)
- **Surface Muted:** `#FAF4E4` (`--color-surface-muted`)
- **Surface Hover:** `#F2EAD5` (`--color-surface-hover`)
- **Borders:** `#E6DCD2` (`--color-border`), `#CFC0B3` (`--color-border-strong`)
- **Ink:** `#241B18` (`--color-ink`), `#5C4D46` (`--color-ink-secondary`), `#766D66` (`--color-ink-muted`)

### Verified Contrast Highlights (WCAG AA)

- `#241B18` on `#EC7357` (primary CTA): **5.75:1** (`--color-brand-ink` on `--color-brand`)
- `#B84228` on `#FFFDF6` (inline Burnt Peach text/links): **5.36:1** (`--color-brand-text`)
- `#241B18` on `#FFFDF6`: **16.57:1**
- `#766D66` on `#FFFDF6`: **4.97:1**
- `#FFFDF6` on `#754F44`: **7.10:1**
- `#FBFFB9` on `#754F44`: **6.80:1**
- `#FFFDF6` on `#563830`: **10.30:1**

## 2. Semantic Knowledge-Item Tokens

Harmonized to the warm editorial palette (zero neon indigo/cyan SaaS accents):

| Type | Foreground | Background | Border | Contrast |
| --- | --- | --- | --- | --- |
| `fact` | `#2B5B78` | `#EEF5F9` | `#BDD4E2` | 6.64:1 |
| `decision` | `#2F6B55` | `#EEF7F3` | `#B6D9CA` | 5.73:1 |
| `question` | `#945610` | `#FEF6E6` | `#EBD19A` | 5.43:1 |
| `action_item` | `#7A3F6E` | `#F8F0F6` | `#DFC0D8` | 6.80:1 |

Status tokens: `danger` (`#A62B2B` / `#FDF1F0`), `warning` (`#8F560E` / `#FEF6E6`), `info` (`#2B5B78` / `#EEF5F9`), `completed` (`decision` tokens).

## 3. Logo & Brand Asset Usage

- **Source file:** `frontend/public/logo.png` (`1536×1024` RGB PNG on `#FDF6E1` cream background; artwork bounds `x: 413..1122, y: 188..843`).
- **Component:** `frontend/src/components/ui/BrandMark.jsx`.
- **Rules:**
  - Never redraw, recolor, replace, or invent a substitute logo.
  - On light surfaces (`variant="light"`), rendered with `mix-blend-multiply` inside a tight rounded frame that crops blank outer padding visually without modifying the asset file.
  - On dark surfaces (`variant="dark"`, e.g. Mauve Bark footer), rendered unaltered inside a `#FDF6E1` cream medallion with a subtle Golden Sand border.

## 4. Typography

Loaded via Google Fonts in `frontend/index.html`:

- **Display / Hero (`--font-display`):** `Instrument Serif` (regular + italic) — reserved for oversized hero headlines, section titles, page headings, and the wordmark.
- **Interface / Body / Metadata (`--font-sans`):** `Manrope` (`400`, `500`, `600`, `700`) with `tabular-nums` for timestamps, durations, sizes, and counts.
- **Indic / Unicode Fallback:** `Noto Sans Devanagari` (`400`, `500`, `600`) with `.indic-text` (`line-height: 1.75; overflow-wrap: anywhere`).

## 5. Audio Player & Waveform Styling

- **WaveSurfer.js v8:** unplayed `#E1CE7A` (Golden Sand), played `#EC7357` (Burnt Peach), cursor `#754F44` (Mauve Bark), bar width `2`, bar gap `2`, bar radius `2`, height `52`.
- Play button shows `#EC7357` fill with `#241B18` icon (`5.75:1` contrast) and only displays a loading spinner during initial decoding or when fetching a URL before audio is ready.

## 6. Motion & GSAP Rules

- Controlled registration module: `frontend/src/lib/motion.js` registers `ScrollTrigger` once.
- Every effect checks `prefersReducedMotion()` and wraps animations inside `gsap.context()` with `ctx.revert()` cleanup (safe for React Strict Mode and route changes).
- Prefer GPU-composited properties (`transform`, `opacity`); no scroll hijacking or perpetual motion.
- CSS fallback under `@media (prefers-reduced-motion: reduce)` collapses transitions and disables smooth scroll.

## 7. Frontend Tooling

- **CSS:** Tailwind CSS v4 (`@tailwindcss/vite`)
- **Animation:** GSAP (`gsap` + `ScrollTrigger`)
- **Icons:** Lucide React
- **Audio Waveform:** WaveSurfer.js v8
- **Testing:** Vitest + React Testing Library + jsdom
- **Language:** JavaScript & JSX only (`.js`, `.jsx`) — zero TypeScript
