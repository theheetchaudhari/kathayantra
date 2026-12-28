import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  AudioWaveform,
  BookOpen,
  CheckCircle2,
  FileText,
  FolderTree,
  Layers,
  Mic,
  Play,
  ShieldCheck,
  Sparkles,
  Users,
} from 'lucide-react';
import { DEMO_RECORDINGS } from '../data/demoRecordings.js';
import { formatTimestampMs } from '../lib/format.js';
import { ensureGsapRegistered, prefersReducedMotion } from '../lib/motion.js';
import { PublicHeader } from '../components/layout/PublicHeader.jsx';
import { PublicFooter } from '../components/layout/PublicFooter.jsx';
import { HeroPreview } from '../components/home/HeroPreview.jsx';
import { ItemTypeBadge } from '../components/ui/Badge.jsx';

const TRANSFORM_STAGES = [
  {
    key: 'recording',
    label: 'Recording',
    eyebrow: '01 · Raw audio',
    title: 'An unstructured conversation',
    description:
      'Original MP3, WAV, or M4A audio stays private inside object storage, ready to stream via short-lived signed URLs.',
    icon: AudioWaveform,
  },
  {
    key: 'transcript',
    label: 'Transcript',
    eyebrow: '02 · Source of truth',
    title: 'Timestamped speaker segments',
    description:
      'Speech-to-text output preserves segment boundaries, Unicode text, detected language, and speaker turns verbatim.',
    icon: FileText,
  },
  {
    key: 'topics',
    label: 'Topics',
    eyebrow: '03 · Hierarchy',
    title: 'Parent & child topic tree',
    description:
      'Long recordings are chunked with overlap, merged globally, and organized into navigable themes and subtopics.',
    icon: FolderTree,
  },
  {
    key: 'knowledge',
    label: 'Knowledge',
    eyebrow: '04 · Structured items',
    title: 'Facts, decisions, questions & actions',
    description:
      'Every takeaway is typed explicitly so you can scan decisions or open questions without reading a wall of text.',
    icon: Layers,
  },
  {
    key: 'evidence',
    label: 'Evidence',
    eyebrow: '05 · Grounded proof',
    title: 'Linked back to the exact second',
    description:
      'The backend validates every cited segment ID against the database and resolves authoritative timestamps and speakers.',
    icon: ShieldCheck,
  },
];

const HOW_IT_WORKS = [
  {
    step: '01',
    title: 'Add a recording',
    body: 'Upload MP3, WAV, or M4A files up to 30 minutes directly to private Supabase Storage using short-lived signed upload URLs.',
  },
  {
    step: '02',
    title: 'Transcribe & structure it',
    body: 'A dedicated background worker runs five explicit stages—transcription, chunking, extraction, merging, and validation—with stage-level retries.',
  },
  {
    step: '03',
    title: 'Explore topics & knowledge',
    body: 'Navigate the generated overview, nested topic tree, and typed facts, decisions, questions, and action items with filters and search.',
  },
  {
    step: '04',
    title: 'Return to the exact moment',
    body: 'Click any evidence timestamp to jump WaveSurfer playback and highlight the exact verified transcript segment.',
  },
];

const USE_CASES = [
  {
    icon: BookOpen,
    title: 'Lectures & study notes',
    description:
      'Turn long classes into nested topics, core facts, and unresolved questions you can revisit right before exams.',
  },
  {
    icon: Layers,
    title: 'Technical discussions',
    description:
      'Preserve architecture trade-offs, system constraints, and rationale with direct links to the sentence where each choice happened.',
  },
  {
    icon: Users,
    title: 'Team meetings',
    description:
      'Separate decisions from follow-up action items so teammates can verify what was agreed without scrubbing a timeline.',
  },
  {
    icon: Mic,
    title: 'Research interviews',
    description:
      'Keep every structured observation anchored to the speaker’s actual transcript segment instead of detached summaries.',
  },
];

export function HomePage() {
  const pageRef = useRef(null);
  const progressBarRef = useRef(null);
  const [stageKey, setStageKey] = useState('recording');

  const sample = DEMO_RECORDINGS[0];
  const activeStageIndex = TRANSFORM_STAGES.findIndex((s) => s.key === stageKey);
  const activeStage = TRANSFORM_STAGES[activeStageIndex] || TRANSFORM_STAGES[0];

  useEffect(() => {
    if (prefersReducedMotion()) return undefined;
    const { gsap } = ensureGsapRegistered();

    const ctx = gsap.context(() => {
      // Hero entrance — crisp, fast, above-the-fold clarity
      const heroTl = gsap.timeline({ defaults: { ease: 'power3.out' } });
      heroTl
        .from('[data-hero="kicker"]', { y: 14, opacity: 0, duration: 0.45 })
        .from('[data-hero="line"]', { y: 34, opacity: 0, duration: 0.65, stagger: 0.08 }, '-=0.25')
        .from('[data-hero="copy"]', { y: 16, opacity: 0, duration: 0.5 }, '-=0.35')
        .from('[data-hero="cta"]', { y: 14, opacity: 0, duration: 0.45, stagger: 0.06 }, '-=0.3')
        .from('[data-hero="preview"]', { y: 26, opacity: 0, scale: 0.985, duration: 0.7 }, '-=0.55');

      // Scrubbed editorial progress line inside the transformation band
      if (progressBarRef.current) {
        gsap.fromTo(
          progressBarRef.current,
          { scaleX: 0.14 },
          {
            scaleX: 1,
            ease: 'none',
            scrollTrigger: {
              trigger: '[data-transform-band]',
              start: 'top 78%',
              end: 'bottom 45%',
              scrub: 0.4,
            },
          }
        );
      }

      // Section reveals
      gsap.utils.toArray('[data-reveal]').forEach((el) => {
        gsap.from(el, {
          y: 26,
          opacity: 0,
          duration: 0.65,
          ease: 'power2.out',
          clearProps: 'transform,opacity',
          scrollTrigger: {
            trigger: el,
            start: 'top 84%',
            once: true,
          },
        });
      });

      // Staggered steps & use cases
      gsap.from('[data-step-row]', {
        y: 20,
        opacity: 0,
        duration: 0.55,
        stagger: 0.08,
        ease: 'power2.out',
        clearProps: 'transform,opacity',
        scrollTrigger: {
          trigger: '#how-it-works',
          start: 'top 78%',
          once: true,
        },
      });
    }, pageRef);

    return () => ctx.revert();
  }, []);

  return (
    <div ref={pageRef} className="min-h-screen flex flex-col bg-canvas text-ink">
      <PublicHeader />

      <main className="flex-1">
        {/* ── Hero ─────────────────────────────────────────────────── */}
        <section className="relative overflow-hidden border-b border-border/80">
          <div
            className="pointer-events-none absolute inset-0 paper-grid opacity-70"
            aria-hidden="true"
          />
          <div
            className="pointer-events-none absolute -top-24 right-[-6%] h-[420px] w-[420px] rounded-full bg-cream/65 blur-3xl"
            aria-hidden="true"
          />
          <div
            className="pointer-events-none absolute top-40 -left-24 h-[320px] w-[320px] rounded-full bg-apricot-cream/35 blur-3xl"
            aria-hidden="true"
          />

          <div className="relative mx-auto max-w-[1320px] px-4 sm:px-8 pt-10 pb-16 sm:pt-14 sm:pb-24 lg:pt-16 lg:pb-24">
            <div className="grid gap-10 lg:gap-12 lg:grid-cols-[minmax(0,1.08fr)_minmax(0,0.92fr)] lg:items-center">
              <div className="min-w-0 max-w-2xl">
                <p
                  data-hero="kicker"
                  className="inline-flex items-center gap-2 rounded-full border border-sand-border bg-sand-soft/75 px-3.5 py-1 text-xs font-semibold text-mauve-bark"
                >
                  <Sparkles className="h-3.5 w-3.5 text-brand-text shrink-0" aria-hidden="true" />
                  Audio knowledge organization workspace
                </p>

                <h1 className="mt-6 font-display text-[clamp(2.65rem,6.4vw,5.4rem)] leading-[0.98] tracking-[-0.025em] text-ink">
                  <span data-hero="line" className="block">
                    Your recordings are
                  </span>
                  <span data-hero="line" className="block italic text-mauve-bark">
                    full of knowledge.
                  </span>
                  <span data-hero="line" className="block">
                    Find it<span className="text-burnt-peach">.</span>
                  </span>
                </h1>

                <p
                  data-hero="copy"
                  className="mt-6 max-w-xl text-[15px] sm:text-[17px] leading-[1.68] text-ink-secondary"
                >
                  Kathayantra turns long, unstructured recordings into hierarchical topics,
                  decisions, facts, questions, and action items—every one linked directly
                  back to the original transcript and exact audio timestamp.
                </p>

                <div className="mt-8 flex flex-wrap items-center gap-3">
                  <Link
                    data-hero="cta"
                    to="/demo"
                    className="inline-flex h-12 items-center gap-2.5 rounded-full bg-burnt-peach px-6 text-sm font-semibold text-brand-ink border border-mauve-bark/10 hover:bg-brand-hover transition-colors shadow-xs"
                  >
                    Explore the demo
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </Link>
                  <Link
                    data-hero="cta"
                    to="/login"
                    className="inline-flex h-12 items-center gap-2 rounded-full border border-mauve-bark/30 bg-surface px-6 text-sm font-semibold text-ink hover:bg-surface-muted transition-colors"
                  >
                    Sign in
                  </Link>
                </div>

                <ul
                  data-hero="cta"
                  className="mt-5 text-xs font-medium text-ink-muted flex flex-wrap items-center gap-x-4 gap-y-1.5"
                >
                  <li className="inline-flex items-center gap-1.5">
                    <span className="h-1 w-1 rounded-full bg-burnt-peach shrink-0" aria-hidden="true" />
                    No login needed for demo
                  </li>
                  <li className="inline-flex items-center gap-1.5">
                    <span className="h-1 w-1 rounded-full bg-golden-sand shrink-0" aria-hidden="true" />
                    Read-only sample recording
                  </li>
                  <li className="inline-flex items-center gap-1.5">
                    <span className="h-1 w-1 rounded-full bg-mauve-bark shrink-0" aria-hidden="true" />
                    MP3, WAV &amp; M4A uploads
                  </li>
                </ul>
              </div>

              <div data-hero="preview" className="min-w-0 lg:pl-2">
                <HeroPreview />
              </div>
            </div>
          </div>
        </section>

        {/* ── Audio → Knowledge Transformation Band ────────────────── */}
        <section
          id="product-preview"
          data-transform-band
          className="bg-surface-muted border-b border-border py-20 sm:py-24"
        >
          <div className="mx-auto max-w-[1320px] px-5 sm:px-8">
            <div data-reveal className="max-w-3xl">
              <p className="text-xs font-semibold uppercase tracking-[0.14em] text-brand-text">
                The transformation
              </p>
              <h2 className="mt-3 font-display text-[clamp(2.3rem,4.4vw,3.6rem)] leading-[1.04] tracking-[-0.02em] text-ink">
                From raw audio to <span className="italic text-mauve-bark">verifiable structure.</span>
              </h2>
              <p className="mt-4 text-sm sm:text-base text-ink-secondary leading-relaxed max-w-2xl">
                Most tools hand you a wall of transcribed text or a summary you cannot trust.
                Kathayantra keeps every layer connected so you can move from insight straight
                back to the spoken record.
              </p>
            </div>

            {/* Progress track + selectable stages */}
            <div className="mt-10">
              <div className="h-[3px] w-full overflow-hidden rounded-full bg-border-strong/60 mb-5">
                <div
                  ref={progressBarRef}
                  className="h-full origin-left bg-burnt-peach"
                />
              </div>

              <div
                className="flex flex-wrap gap-2"
                role="tablist"
                aria-label="Recording transformation stages"
              >
                {TRANSFORM_STAGES.map((stage, index) => {
                  const Icon = stage.icon;
                  const active = stage.key === stageKey;
                  return (
                    <button
                      key={stage.key}
                      type="button"
                      role="tab"
                      aria-selected={active}
                      onClick={() => setStageKey(stage.key)}
                      className={`inline-flex items-center gap-2 rounded-full border px-4 py-2 text-xs sm:text-sm font-semibold transition-colors cursor-pointer ${
                        active
                          ? 'bg-mauve-bark text-canvas border-mauve-bark'
                          : 'bg-surface text-ink-secondary border-border hover:border-mauve-bark/40 hover:text-ink'
                      }`}
                    >
                      <span
                        className={`text-[11px] tabular-nums ${
                          active ? 'text-apricot-cream' : 'text-ink-muted'
                        }`}
                      >
                        0{index + 1}
                      </span>
                      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      <span>{stage.label}</span>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Live stage view */}
            <div
              data-reveal
              className="mt-6 rounded-[24px] border border-mauve-bark/15 bg-surface p-6 sm:p-9 shadow-card"
            >
              <div className="grid gap-8 lg:grid-cols-[minmax(0,0.85fr)_minmax(0,1.15fr)] lg:items-center">
                <div className="space-y-4">
                  <p className="text-xs font-semibold uppercase tracking-[0.12em] text-mauve-bark">
                    {activeStage.eyebrow}
                  </p>
                  <h3 className="font-display text-3xl sm:text-4xl leading-tight text-ink">
                    {activeStage.title}
                  </h3>
                  <p className="text-sm sm:text-base text-ink-secondary leading-relaxed">
                    {activeStage.description}
                  </p>
                  <div className="pt-2">
                    <Link
                      to={`/demo/recordings/${sample.id}`}
                      className="inline-flex items-center gap-2 text-sm font-semibold text-brand-text hover:text-ink transition-colors"
                    >
                      Inspect this stage in the live sample
                      <ArrowRight className="h-4 w-4" aria-hidden="true" />
                    </Link>
                  </div>
                </div>

                {/* Right visual driven by real sample data */}
                <div className="rounded-2xl border border-border bg-canvas p-5 sm:p-6 min-h-[240px] flex flex-col justify-center">
                  {stageKey === 'recording' && (
                    <div className="space-y-4">
                      <div className="flex items-center justify-between text-xs text-ink-muted tabular-nums">
                        <span className="font-semibold text-ink">
                          {sample.recording.original_filename}
                        </span>
                        <span>2:10 · WAV · 2 speakers</span>
                      </div>
                      <div className="flex items-center gap-[4px] h-24" aria-hidden="true">
                        {[
                          22, 40, 74, 58, 92, 34, 62, 86, 48, 28, 66, 94, 42, 70, 52, 88, 30,
                          64, 78, 44, 60, 82, 36, 72, 54, 90, 40, 58, 76, 46, 84, 38,
                        ].map((h, i) => (
                          <span
                            key={i}
                            className={`flex-1 rounded-full ${
                              i < 13 ? 'bg-burnt-peach' : 'bg-golden-sand/75'
                            }`}
                            style={{ height: `${h}%` }}
                          />
                        ))}
                      </div>
                      <p className="text-xs text-ink-secondary">
                        Original recordings stay private in Supabase Storage and are never
                        re-sent to the LLM for every visit.
                      </p>
                    </div>
                  )}

                  {stageKey === 'transcript' && (
                    <ol className="space-y-3">
                      {sample.transcript.items.slice(2, 5).map((seg) => (
                        <li
                          key={seg.id}
                          className="rounded-xl border border-border bg-surface px-4 py-3"
                        >
                          <div className="flex items-center gap-2 text-xs mb-1">
                            <span className="rounded-full bg-sand-soft px-2 py-0.5 font-semibold text-mauve-bark tabular-nums">
                              {formatTimestampMs(seg.start_ms)}
                            </span>
                            <span className="font-semibold text-ink">{seg.speaker_label}</span>
                          </div>
                          <p className="text-sm text-ink-secondary leading-relaxed">{seg.text}</p>
                        </li>
                      ))}
                    </ol>
                  )}

                  {stageKey === 'topics' && (
                    <div className="space-y-3">
                      {sample.knowledge.topics.map((topic) => (
                        <div key={topic.id} className="rounded-xl border border-border bg-surface p-3.5">
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-sm font-semibold text-ink">{topic.title}</span>
                            <span className="text-[11px] text-ink-muted tabular-nums">
                              {topic.children.length} subtopics
                            </span>
                          </div>
                          <div className="mt-2.5 flex flex-wrap gap-1.5 pl-3 border-l-2 border-golden-sand">
                            {topic.children.map((child) => (
                              <span
                                key={child.id}
                                className="rounded-full border border-border bg-surface-muted px-2.5 py-0.5 text-xs font-medium text-ink-secondary"
                              >
                                {child.title}
                              </span>
                            ))}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  {stageKey === 'knowledge' && (
                    <div className="grid gap-2.5 sm:grid-cols-2">
                      {[
                        sample.knowledge.knowledge_items[0],
                        sample.knowledge.knowledge_items[2],
                        sample.knowledge.knowledge_items[5],
                        sample.knowledge.knowledge_items[6],
                      ].map((item) => (
                        <div
                          key={item.id}
                          className="rounded-xl border border-border bg-surface p-3.5 space-y-2"
                        >
                          <ItemTypeBadge itemType={item.item_type} />
                          <p className="text-xs text-ink leading-relaxed">{item.content}</p>
                        </div>
                      ))}
                    </div>
                  )}

                  {stageKey === 'evidence' && (
                    <div className="space-y-3">
                      <div className="rounded-xl border border-decision-border bg-decision-soft/60 p-4">
                        <div className="flex items-center justify-between gap-2">
                          <ItemTypeBadge itemType="decision" />
                          <span className="text-xs font-semibold text-decision inline-flex items-center gap-1">
                            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                            Segment ID validated
                          </span>
                        </div>
                        <p className="mt-2 text-sm font-medium text-ink">
                          {sample.knowledge.knowledge_items[2].content}
                        </p>
                      </div>
                      <div className="rounded-xl border border-sand-border bg-sand-soft/65 p-4">
                        <div className="flex items-center justify-between text-xs font-semibold text-mauve-bark tabular-nums">
                          <span>Speaker 2</span>
                          <span>0:37 – 0:48</span>
                        </div>
                        <p className="mt-1.5 text-sm text-ink leading-relaxed">
                          “{sample.transcript.items[3].text}”
                        </p>
                      </div>
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* ── How It Works ─────────────────────────────────────────── */}
        <section id="how-it-works" className="bg-canvas py-20 sm:py-24 border-b border-border">
          <div className="mx-auto max-w-[1320px] px-5 sm:px-8">
            <div className="grid gap-12 lg:grid-cols-[minmax(0,0.85fr)_minmax(0,1.15fr)] items-start">
              <div data-reveal className="lg:sticky lg:top-28">
                <p className="text-xs font-semibold uppercase tracking-[0.14em] text-brand-text">
                  How it works
                </p>
                <h2 className="mt-3 font-display text-[clamp(2.3rem,4.4vw,3.5rem)] leading-[1.04] tracking-[-0.02em] text-ink">
                  Built for reliable, <span className="italic text-mauve-bark">grounded</span> recall.
                </h2>
                <p className="mt-4 text-sm sm:text-base text-ink-secondary leading-relaxed max-w-md">
                  Every stage runs asynchronously with PostgreSQL-backed job tracking and
                  deterministic validation—so completed work is never discarded when a single
                  stage needs a retry.
                </p>
              </div>

              <ol className="divide-y divide-border border-t border-b border-border">
                {HOW_IT_WORKS.map((item) => (
                  <li
                    key={item.step}
                    data-step-row
                    className="grid gap-3 sm:grid-cols-[72px_minmax(0,1fr)] py-7 sm:py-8 items-baseline"
                  >
                    <span className="font-display text-4xl leading-none text-burnt-peach tabular-nums">
                      {item.step}
                    </span>
                    <div>
                      <h3 className="text-lg sm:text-xl font-semibold tracking-[-0.015em] text-ink">
                        {item.title}
                      </h3>
                      <p className="mt-2 text-sm sm:text-[15px] text-ink-secondary leading-relaxed max-w-xl">
                        {item.body}
                      </p>
                    </div>
                  </li>
                ))}
              </ol>
            </div>
          </div>
        </section>

        {/* ── Demo Invitation Banner ───────────────────────────────── */}
        <section className="bg-mauve-bark text-canvas py-20 sm:py-24">
          <div className="mx-auto max-w-[1320px] px-5 sm:px-8">
            <div
              data-reveal
              className="grid gap-10 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,0.75fr)] lg:items-center"
            >
              <div>
                <p className="inline-flex items-center gap-2 rounded-full border border-apricot-cream/35 bg-mauve-bark-deep/55 px-3.5 py-1 text-xs font-semibold text-cream">
                  Read-only public sample · No login required
                </p>
                <h2 className="mt-5 font-display text-[clamp(2.5rem,5vw,4.1rem)] leading-[1.01] tracking-[-0.02em] text-canvas">
                  Hear the recording.{' '}
                  <span className="italic text-cream">Click any insight.</span>{' '}
                  Land on the exact second.
                </h2>
                <p className="mt-5 max-w-xl text-sm sm:text-base text-canvas/85 leading-relaxed">
                  Explore a preloaded two-speaker architecture review with playable audio,
                  hierarchical topics, extracted decisions, open questions, action items, and
                  synchronized transcript navigation—served statically with zero API calls.
                </p>
                <div className="mt-8 flex flex-wrap items-center gap-3">
                  <Link
                    to={`/demo/recordings/${sample.id}`}
                    className="inline-flex h-12 items-center gap-2.5 rounded-full bg-burnt-peach px-6 text-sm font-semibold text-brand-ink hover:bg-brand-hover transition-colors shadow-xs"
                  >
                    <Play className="h-4 w-4 fill-current" aria-hidden="true" />
                    Launch interactive demo
                  </Link>
                  <Link
                    to="/demo"
                    className="inline-flex h-12 items-center gap-2 rounded-full border border-canvas/30 px-6 text-sm font-semibold text-canvas hover:bg-canvas/10 transition-colors"
                  >
                    View demo library
                  </Link>
                </div>
              </div>

              {/* Minimal visual cue of sample contents */}
              <div className="rounded-[22px] border border-canvas/18 bg-mauve-bark-deep/65 p-6 space-y-5">
                <div className="flex items-center justify-between text-xs text-apricot-cream font-semibold">
                  <span>Inside the sample workspace</span>
                  <span className="tabular-nums">2:10 audio</span>
                </div>
                <dl className="grid grid-cols-2 gap-4 text-canvas">
                  <div className="border-t border-canvas/15 pt-3">
                    <dt className="text-xs text-canvas/70">Transcript segments</dt>
                    <dd className="mt-1 font-display text-4xl leading-none text-cream tabular-nums">
                      {sample.transcript.total}
                    </dd>
                  </div>
                  <div className="border-t border-canvas/15 pt-3">
                    <dt className="text-xs text-canvas/70">Structured topics</dt>
                    <dd className="mt-1 font-display text-4xl leading-none text-cream tabular-nums">
                      {sample.knowledge.counts.topics}
                    </dd>
                  </div>
                  <div className="border-t border-canvas/15 pt-3">
                    <dt className="text-xs text-canvas/70">Knowledge items</dt>
                    <dd className="mt-1 font-display text-4xl leading-none text-apricot-cream tabular-nums">
                      {sample.knowledge.counts.knowledge_items}
                    </dd>
                  </div>
                  <div className="border-t border-canvas/15 pt-3">
                    <dt className="text-xs text-canvas/70">Verified links</dt>
                    <dd className="mt-1 font-display text-4xl leading-none text-apricot-cream tabular-nums">
                      {sample.knowledge.counts.evidence_links}
                    </dd>
                  </div>
                </dl>
              </div>
            </div>
          </div>
        </section>

        {/* ── Use Cases ────────────────────────────────────────────── */}
        <section id="use-cases" className="bg-canvas py-20 sm:py-24 border-b border-border">
          <div className="mx-auto max-w-[1320px] px-5 sm:px-8">
            <div data-reveal className="max-w-2xl">
              <p className="text-xs font-semibold uppercase tracking-[0.14em] text-brand-text">
                Use cases
              </p>
              <h2 className="mt-3 font-display text-[clamp(2.3rem,4.4vw,3.5rem)] leading-[1.04] tracking-[-0.02em] text-ink">
                Designed for people who <span className="italic text-mauve-bark">revisit</span> what was said.
              </h2>
            </div>

            <div
              data-reveal
              className="mt-12 grid gap-x-12 gap-y-10 md:grid-cols-2 border-t border-border pt-10"
            >
              {USE_CASES.map(({ icon: Icon, title, description }) => (
                <article key={title} className="flex items-start gap-4">
                  <span className="mt-0.5 inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl border border-sand-border bg-sand-soft/75 text-mauve-bark">
                    <Icon className="h-5 w-5" aria-hidden="true" />
                  </span>
                  <div>
                    <h3 className="text-lg font-semibold text-ink tracking-[-0.015em]">
                      {title}
                    </h3>
                    <p className="mt-1.5 text-sm sm:text-[15px] text-ink-secondary leading-relaxed">
                      {description}
                    </p>
                  </div>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* ── Closing CTA ──────────────────────────────────────────── */}
        <section className="relative overflow-hidden bg-surface-muted/70 py-20 sm:py-28">
          <div
            className="pointer-events-none absolute -bottom-24 left-1/2 -translate-x-1/2 h-[300px] w-[720px] rounded-full bg-cream/65 blur-3xl"
            aria-hidden="true"
          />
          <div data-reveal className="relative mx-auto max-w-3xl px-5 sm:px-8 text-center">
            <h2 className="font-display text-[clamp(2.5rem,5.2vw,4.3rem)] leading-[1.02] tracking-[-0.025em] text-ink">
              Stop scrubbing timelines to remember{' '}
              <span className="italic text-mauve-bark">one decision.</span>
            </h2>
            <p className="mt-5 text-sm sm:text-base text-ink-secondary max-w-xl mx-auto leading-relaxed">
              Start with the preloaded read-only sample, or sign in with your workspace
              account to upload and process your own audio recordings.
            </p>
            <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
              <Link
                to="/demo"
                className="inline-flex h-12 items-center gap-2 rounded-full bg-burnt-peach px-7 text-sm font-semibold text-brand-ink border border-mauve-bark/10 hover:bg-brand-hover transition-colors shadow-xs"
              >
                Explore the demo
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>
              <Link
                to="/login"
                className="inline-flex h-12 items-center gap-2 rounded-full border border-mauve-bark/30 bg-surface px-7 text-sm font-semibold text-ink hover:bg-surface-muted transition-colors"
              >
                Sign in to workspace
              </Link>
            </div>
          </div>
        </section>
      </main>

      <PublicFooter />
    </div>
  );
}
