import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, Pause, Play } from 'lucide-react';
import { DEMO_RECORDINGS } from '../data/demoRecordings.js';
import { formatTimestampMs } from '../lib/format.js';
import { ensureGsapRegistered, prefersReducedMotion } from '../lib/motion.js';
import { PublicHeader } from '../components/layout/PublicHeader.jsx';
import { PublicFooter } from '../components/layout/PublicFooter.jsx';
import { BrandMark } from '../components/ui/BrandMark.jsx';
import { ItemTypeBadge } from '../components/ui/Badge.jsx';
import { HeroPreview } from '../components/home/HeroPreview.jsx';

// 72 normalized RMS amplitude peaks extracted directly from
// frontend/public/demo/architecture-review-demo.wav (PCM 11025 Hz, mono, 130.264s).
const DEMO_WAVEFORM_PEAKS = [
  16, 17, 13, 17, 13, 12, 12, 50, 88, 99, 99, 99, 100, 98, 25, 12, 12, 13, 14, 16,
  56, 96, 98, 70, 99, 99, 60, 12, 18, 16, 12, 80, 98, 75, 81, 82, 68, 99, 94, 12,
  17, 15, 12, 95, 70, 98, 89, 99, 97, 97, 67, 17, 18, 16, 16, 53, 72, 97, 97, 99,
  77, 12, 13, 16, 17, 49, 99, 100, 98, 83, 98, 75,
];

const FEATURED_SEGMENT_ID = 'd1000000-0000-4000-8000-000000000004';
const FEATURED_ITEM_ID = 'd1i00000-0000-4000-8000-000000000003';
const FEATURED_PARENT_TOPIC_ID = 'd1t00000-0000-4000-8000-000000000001';
const FEATURED_CHILD_TOPIC_ID = 'd1t00000-0000-4000-8000-000000000012';

const TRANSFORM_STAGES = [
  {
    key: 'recording',
    number: '01',
    label: 'Recording',
    title: 'Original audio, intact',
    description:
      'Your file remains untouched as the reference record. This eleven-second exchange from 0:37 to 0:48 is highlighted directly on the waveform.',
  },
  {
    key: 'transcript',
    number: '02',
    label: 'Transcript',
    title: 'Word for word with timing',
    description:
      'Speaker turns and exact start and end times stay attached to each line so nothing loses context.',
  },
  {
    key: 'topics',
    number: '03',
    label: 'Topics',
    title: 'Grouped into clear themes',
    description:
      'The exchange is filed inside a parent topic and a focused subtopic, making long conversations easy to scan.',
  },
  {
    key: 'knowledge',
    number: '04',
    label: 'Knowledge',
    title: 'Typed takeaways you can filter',
    description:
      'Facts, decisions, questions, and action items are pulled into separate lists instead of blending into one summary.',
  },
  {
    key: 'evidence',
    number: '05',
    label: 'Evidence',
    title: 'Checked against the spoken record',
    description:
      'Every note cites the exact transcript entry it came from, resolving the real speaker and timestamp from stored records.',
  },
];

const HOW_IT_WORKS = [
  {
    step: '01',
    title: 'Upload a recording',
    body: 'Add MP3, WAV, or M4A audio up to 30 minutes long. Original recordings stay private to your workspace.',
  },
  {
    step: '02',
    title: 'Process in stages',
    body: 'Kathayantra transcribes the audio, organizes topics, extracts key items, and checks every citation. If one step hits an issue, only that step runs again.',
  },
  {
    step: '03',
    title: 'Browse the structure',
    body: 'Read the overview, open the nested topic outline, or filter directly to facts, decisions, questions, and follow-ups.',
  },
  {
    step: '04',
    title: 'Jump to the moment',
    body: 'Select any citation to move audio playback to the exact second and highlight the matching transcript line.',
  },
];

const USE_CASES = [
  {
    group: 'Students',
    title: 'Lectures',
    description:
      'Follow long classes by topic, pull out key facts, and keep open questions handy before exams without replaying the full hour.',
  },
  {
    group: 'Developers',
    title: 'Technical discussions',
    description:
      'Keep design trade-offs, system constraints, and agreed choices connected to the moment each option was discussed.',
  },
  {
    group: 'Teams',
    title: 'Meetings',
    description:
      'Separate final decisions from follow-up tasks so anyone can confirm what was agreed in a few seconds.',
  },
  {
    group: 'Researchers',
    title: 'Interviews',
    description:
      'Tie themes and observations back to what each speaker actually said instead of relying on detached paraphrases.',
  },
  {
    group: 'Individuals',
    title: 'Personal voice notes',
    description:
      'Turn everyday voice memos into organized thoughts, reminders, and open questions you can actually find months later.',
  },
];

export function HomePage() {
  const pageRef = useRef(null);
  const progressBarRef = useRef(null);
  const sealRingRef = useRef(null);
  const heroPlayerRef = useRef(null);
  const tabRefs = useRef([]);

  const [stageKey, setStageKey] = useState('recording');
  const [heroPlayback, setHeroPlayback] = useState({
    isPlaying: false,
    currentTimeSec: 0,
    durationSec: DEMO_RECORDINGS[0].recording.duration_seconds,
  });

  const sample = DEMO_RECORDINGS[0];

  const evidenceBundle = useMemo(() => {
    const segment =
      sample.transcript.items.find((s) => s.id === FEATURED_SEGMENT_ID) ||
      sample.transcript.items[3];
    const item =
      sample.knowledge.knowledge_items.find((i) => i.id === FEATURED_ITEM_ID) ||
      sample.knowledge.knowledge_items[2];
    const citedEvidence =
      item.evidence.find((e) => e.transcript_segment_id === segment.id) || segment;
    const parentTopic =
      sample.knowledge.topics.find((t) => t.id === FEATURED_PARENT_TOPIC_ID) ||
      sample.knowledge.topics[0];
    const childTopic =
      parentTopic.children.find((c) => c.id === FEATURED_CHILD_TOPIC_ID) ||
      parentTopic.children[1];

    const subtopicCount = sample.knowledge.topics.reduce(
      (total, topic) => total + topic.children.length,
      0
    );

    return {
      segment,
      item,
      citedEvidence,
      parentTopic,
      childTopic,
      mainTopicCount: sample.knowledge.topics.length,
      subtopicCount,
    };
  }, [sample]);

  const { segment, item, citedEvidence, parentTopic, childTopic, mainTopicCount, subtopicCount } =
    evidenceBundle;

  const activeStageIndex = Math.max(
    0,
    TRANSFORM_STAGES.findIndex((s) => s.key === stageKey)
  );
  const activeStage = TRANSFORM_STAGES[activeStageIndex];

  const segmentTimeRange = `${formatTimestampMs(citedEvidence.start_ms)}–${formatTimestampMs(
    citedEvidence.end_ms
  )}`;
  const isPlayingFeaturedWindow =
    heroPlayback.isPlaying &&
    heroPlayback.currentTimeSec * 1000 >= citedEvidence.start_ms &&
    heroPlayback.currentTimeSec * 1000 <= citedEvidence.end_ms;

  const featuredStartRatio = citedEvidence.start_ms / (sample.recording.duration_seconds * 1000);
  const featuredEndRatio = citedEvidence.end_ms / (sample.recording.duration_seconds * 1000);

  const handleStageKeyDown = (event, index) => {
    let nextIndex = null;
    if (event.key === 'ArrowRight') {
      nextIndex = (index + 1) % TRANSFORM_STAGES.length;
    } else if (event.key === 'ArrowLeft') {
      nextIndex = (index - 1 + TRANSFORM_STAGES.length) % TRANSFORM_STAGES.length;
    } else if (event.key === 'Home') {
      nextIndex = 0;
    } else if (event.key === 'End') {
      nextIndex = TRANSFORM_STAGES.length - 1;
    }
    if (nextIndex !== null) {
      event.preventDefault();
      setStageKey(TRANSFORM_STAGES[nextIndex].key);
      tabRefs.current[nextIndex]?.focus();
    }
  };

  const handlePlayExcerpt = () => {
    heroPlayerRef.current?.playFrom(citedEvidence.start_ms / 1000);
  };

  useEffect(() => {
    if (prefersReducedMotion()) return undefined;
    const { gsap } = ensureGsapRegistered();

    const ctx = gsap.context(() => {
      // Crisp hero entrance that settles quickly
      const heroTl = gsap.timeline({ defaults: { ease: 'power3.out' } });
      heroTl
        .from('[data-hero="line"]', {
          y: 26,
          opacity: 0,
          duration: 0.6,
          stagger: 0.08,
          clearProps: 'transform,opacity',
        })
        .from(
          '[data-hero="copy"]',
          { y: 14, opacity: 0, duration: 0.5, clearProps: 'transform,opacity' },
          '-=0.35'
        )
        .from(
          '[data-hero="cta"]',
          { y: 12, opacity: 0, duration: 0.45, stagger: 0.06, clearProps: 'transform,opacity' },
          '-=0.3'
        )
        .from(
          '[data-hero="artifact"]',
          { y: 18, opacity: 0, duration: 0.65, clearProps: 'transform,opacity' },
          '-=0.45'
        );

      // Scrubbed hairline progress rule across the five-stage transformation band
      if (progressBarRef.current) {
        gsap.fromTo(
          progressBarRef.current,
          { scaleX: 0.2 },
          {
            scaleX: 1,
            ease: 'none',
            scrollTrigger: {
              trigger: '[data-transform-band]',
              start: 'top 78%',
              end: 'bottom 48%',
              scrub: 0.45,
            },
          }
        );
      }

      // Signature scroll-linked moment: circular text ring gently revolving around the unaltered logo
      if (sealRingRef.current) {
        gsap.fromTo(
          sealRingRef.current,
          { rotation: -22 },
          {
            rotation: 68,
            ease: 'none',
            transformOrigin: '50% 50%',
            scrollTrigger: {
              trigger: '[data-closing-section]',
              start: 'top bottom',
              end: 'bottom top',
              scrub: 0.65,
            },
          }
        );
      }

      // Subtle scroll-linked row lifts — always start visible (no opacity: 0 trap)
      gsap.from('[data-step-row]', {
        y: 20,
        duration: 0.55,
        stagger: 0.06,
        ease: 'power2.out',
        clearProps: 'transform',
        scrollTrigger: {
          trigger: '#how-it-works',
          start: 'top 86%',
          once: true,
        },
      });

      gsap.from('[data-usecase-row]', {
        y: 18,
        duration: 0.5,
        stagger: 0.05,
        ease: 'power2.out',
        clearProps: 'transform',
        scrollTrigger: {
          trigger: '#use-cases',
          start: 'top 86%',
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
        <section className="border-b border-border bg-canvas">
          <div className="mx-auto max-w-[1320px] px-5 sm:px-8 pt-10 pb-14 sm:pt-14 sm:pb-20 lg:pt-16 lg:pb-24">
            <div className="grid gap-12 lg:gap-16 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.02fr)] lg:items-start">
              <div className="min-w-0 max-w-xl lg:pt-4">
                <h1 className="font-display text-[clamp(3rem,6.4vw,5.35rem)] leading-[0.96] tracking-[-0.028em] text-ink">
                  <span data-hero="line" className="block">
                    Every recording
                  </span>
                  <span data-hero="line" className="block">
                    has more to say.
                  </span>
                  <span data-hero="line" className="block text-mauve-bark">
                    Find it<span className="text-burnt-peach">.</span>
                  </span>
                </h1>

                <p
                  data-hero="copy"
                  className="mt-7 max-w-[46ch] text-[15px] sm:text-[17px] leading-[1.66] text-ink-secondary"
                >
                  Turn spoken recordings into structured topics, facts, decisions, questions,
                  and action items. Every note links back to the exact words and moment in the
                  audio.
                </p>

                <div className="mt-8 flex flex-wrap items-center gap-3">
                  <Link
                    data-hero="cta"
                    to="/demo"
                    className="inline-flex h-12 items-center gap-2.5 rounded-full bg-burnt-peach px-6 text-sm font-semibold text-brand-ink border border-mauve-bark/10 hover:bg-brand-hover transition-colors"
                  >
                    Explore the demo
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </Link>
                  <Link
                    data-hero="cta"
                    to="/login"
                    className="inline-flex h-12 items-center gap-2 rounded-full border border-mauve-bark/30 bg-transparent px-6 text-sm font-semibold text-ink hover:bg-surface-muted transition-colors"
                  >
                    Sign in
                  </Link>
                </div>
              </div>

              <div data-hero="artifact" className="min-w-0">
                <HeroPreview
                  ref={heroPlayerRef}
                  waveformPeaks={DEMO_WAVEFORM_PEAKS}
                  onPlaybackChange={setHeroPlayback}
                />
              </div>
            </div>
          </div>
        </section>

        {/* ── Five-Stage Hairline Transformation ───────────────────── */}
        <section
          id="product-preview"
          data-transform-band
          className="bg-surface-muted/75 border-b border-border py-18 sm:py-24"
        >
          <div className="mx-auto max-w-[1320px] px-5 sm:px-8">
            <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,0.8fr)] lg:items-end">
              <h2 className="font-display text-[clamp(2.4rem,4.6vw,3.85rem)] leading-[1.02] tracking-[-0.025em] text-ink">
                One moment, five layers deep.
              </h2>
              <p className="text-sm sm:text-[15px] leading-[1.65] text-ink-secondary max-w-[52ch] lg:justify-self-end">
                Follow the same spoken exchange from {segmentTimeRange} in the sample recording
                as it moves from audio to a linked decision.
              </p>
            </div>

            {/* Scrubbed editorial hairline */}
            <div className="mt-10 h-px w-full bg-border-strong/70 overflow-hidden" aria-hidden="true">
              <div ref={progressBarRef} className="h-full origin-left bg-burnt-peach" />
            </div>

            {/* Flat hairline-ruled five-stage selector */}
            <div
              role="tablist"
              aria-label="Five stages from recording to evidence"
              className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 lg:border-b lg:border-border-strong/70"
            >
              {TRANSFORM_STAGES.map((stage, index) => {
                const active = stage.key === stageKey;
                return (
                  <button
                    key={stage.key}
                    ref={(el) => {
                      tabRefs.current[index] = el;
                    }}
                    type="button"
                    role="tab"
                    id={`stage-tab-${stage.key}`}
                    aria-selected={active}
                    aria-controls={`stage-panel-${stage.key}`}
                    tabIndex={active ? 0 : -1}
                    onClick={() => setStageKey(stage.key)}
                    onKeyDown={(event) => handleStageKeyDown(event, index)}
                    className={`group flex items-baseline gap-2.5 py-3.5 lg:py-4 pr-4 text-left border-b-2 -mb-px transition-colors cursor-pointer focus-visible:outline-2 focus-visible:outline-mauve-bark focus-visible:-outline-offset-2 ${
                      active
                        ? 'border-burnt-peach text-ink'
                        : 'border-border-strong/40 lg:border-transparent text-ink-muted hover:text-ink'
                    }`}
                  >
                    <span
                      className={`text-xs font-semibold tabular-nums ${
                        active ? 'text-brand-text' : 'text-ink-muted'
                      }`}
                    >
                      {stage.number}
                    </span>
                    <span className="text-sm font-semibold">{stage.label}</span>
                  </button>
                );
              })}
            </div>

            {/* Open hairline-ruled stage detail */}
            <div
              role="tabpanel"
              id={`stage-panel-${activeStage.key}`}
              aria-labelledby={`stage-tab-${activeStage.key}`}
              className="grid gap-10 lg:grid-cols-[minmax(0,0.82fr)_minmax(0,1.18fr)] pt-10 pb-10 border-b border-border"
            >
              <div className="space-y-4 max-w-[44ch]">
                <h3 className="font-display text-[2rem] sm:text-[2.45rem] leading-[1.06] tracking-[-0.02em] text-ink">
                  {activeStage.title}
                </h3>
                <p className="text-sm sm:text-[15px] leading-[1.68] text-ink-secondary">
                  {activeStage.description}
                </p>
                <div className="pt-2">
                  <Link
                    to={`/demo/recordings/${sample.id}`}
                    className="inline-flex items-center gap-1.5 text-sm font-semibold text-brand-text hover:text-ink transition-colors"
                  >
                    Open this recording in the demo
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </Link>
                </div>
              </div>

              <div className="lg:border-l lg:border-border lg:pl-10 min-w-0">
                {stageKey === 'recording' && (
                  <div className="space-y-5">
                    <div className="flex flex-wrap items-baseline justify-between gap-2 text-xs text-ink-muted tabular-nums">
                      <span className="font-semibold text-ink">
                        {sample.recording.original_filename}
                      </span>
                      <span>
                        Excerpt {segmentTimeRange} of {formatTimestampMs(sample.recording.duration_seconds * 1000)}
                      </span>
                    </div>

                    <div className="flex items-center gap-[2px] sm:gap-[3px] h-20" aria-hidden="true">
                      {DEMO_WAVEFORM_PEAKS.map((peak, index) => {
                        const ratio = index / DEMO_WAVEFORM_PEAKS.length;
                        const inWindow =
                          ratio >= featuredStartRatio && ratio <= featuredEndRatio;
                        return (
                          <span
                            key={index}
                            className={`flex-1 rounded-[1px] ${
                              inWindow ? 'bg-burnt-peach' : 'bg-golden-sand/55'
                            }`}
                            style={{ height: `${peak}%` }}
                          />
                        );
                      })}
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-border">
                      <span className="text-xs text-ink-secondary tabular-nums">
                        {citedEvidence.speaker_label} · {segmentTimeRange}
                      </span>
                      <button
                        type="button"
                        onClick={handlePlayExcerpt}
                        className="inline-flex items-center gap-2 text-xs font-semibold text-brand-text hover:text-ink transition-colors cursor-pointer"
                      >
                        {isPlayingFeaturedWindow ? (
                          <Pause className="h-3.5 w-3.5 fill-current" aria-hidden="true" />
                        ) : (
                          <Play className="h-3.5 w-3.5 fill-current" aria-hidden="true" />
                        )}
                        <span>
                          {isPlayingFeaturedWindow
                            ? `Playing ${segmentTimeRange}`
                            : `Play excerpt from ${formatTimestampMs(citedEvidence.start_ms)}`}
                        </span>
                      </button>
                    </div>
                  </div>
                )}

                {stageKey === 'transcript' && (
                  <div className="space-y-4">
                    <div className="flex flex-wrap items-baseline justify-between gap-2 pb-3 border-b border-border text-xs tabular-nums">
                      <span className="font-semibold text-mauve-bark">
                        {citedEvidence.speaker_label} · {segmentTimeRange}
                      </span>
                      <span className="text-ink-muted break-all">
                        Segment {segment.id}
                      </span>
                    </div>
                    <blockquote className="font-display text-[1.55rem] sm:text-[1.85rem] leading-[1.3] text-ink">
                      “{segment.text}”
                    </blockquote>
                  </div>
                )}

                {stageKey === 'topics' && (
                  <div className="space-y-5">
                    <div className="pb-4 border-b border-border">
                      <p className="text-xs font-medium text-ink-muted">Parent topic</p>
                      <p className="mt-1 font-display text-[1.75rem] leading-tight text-ink">
                        {parentTopic.title}
                      </p>
                    </div>
                    <div className="pl-5 sm:pl-7 border-l border-burnt-peach space-y-2">
                      <p className="text-xs font-medium text-brand-text">Subtopic</p>
                      <p className="text-lg font-semibold text-ink">{childTopic.title}</p>
                      <p className="text-sm text-ink-secondary leading-relaxed">
                        {childTopic.summary}
                      </p>
                      <p className="pt-1 text-xs text-ink-muted tabular-nums">
                        Anchored to {citedEvidence.speaker_label} · {segmentTimeRange}
                      </p>
                    </div>
                  </div>
                )}

                {stageKey === 'knowledge' && (
                  <div className="space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-border">
                      <ItemTypeBadge itemType={item.item_type} />
                      <span className="text-xs text-ink-muted tabular-nums">
                        {childTopic.title} · {segmentTimeRange}
                      </span>
                    </div>
                    <p className="text-lg sm:text-[1.2rem] leading-[1.55] font-medium text-ink max-w-[54ch]">
                      {item.content}
                    </p>
                    <p className="pt-2 border-t border-border text-xs text-ink-secondary tabular-nums">
                      Cites {citedEvidence.speaker_label} at {segmentTimeRange}
                    </p>
                  </div>
                )}

                {stageKey === 'evidence' && (
                  <dl className="divide-y divide-border text-sm">
                    <div className="grid gap-1 sm:grid-cols-[150px_minmax(0,1fr)] pb-3.5">
                      <dt className="text-xs font-medium text-ink-muted">Extracted note</dt>
                      <dd className="space-y-2">
                        <ItemTypeBadge itemType={item.item_type} />
                        <p className="text-ink leading-relaxed">{item.content}</p>
                      </dd>
                    </div>
                    <div className="grid gap-1 sm:grid-cols-[150px_minmax(0,1fr)] py-3.5">
                      <dt className="text-xs font-medium text-ink-muted">Transcript record</dt>
                      <dd className="text-ink-secondary tabular-nums break-all">
                        {segment.id}
                      </dd>
                    </div>
                    <div className="grid gap-1 sm:grid-cols-[150px_minmax(0,1fr)] py-3.5">
                      <dt className="text-xs font-medium text-ink-muted">Speaker &amp; time</dt>
                      <dd className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-mauve-bark tabular-nums">
                          {citedEvidence.speaker_label} · {segmentTimeRange}
                        </span>
                        <button
                          type="button"
                          onClick={handlePlayExcerpt}
                          className="text-xs font-semibold text-brand-text hover:text-ink transition-colors cursor-pointer underline underline-offset-4 decoration-burnt-peach/50 hover:decoration-ink"
                        >
                          Play from {formatTimestampMs(citedEvidence.start_ms)}
                        </button>
                      </dd>
                    </div>
                    <div className="grid gap-1 sm:grid-cols-[150px_minmax(0,1fr)] pt-3.5">
                      <dt className="text-xs font-medium text-ink-muted">Spoken quote</dt>
                      <dd className="text-ink leading-relaxed">“{segment.text}”</dd>
                    </div>
                  </dl>
                )}
              </div>
            </div>

            {/* Single honest sample-content caption */}
            <p className="mt-5 text-xs sm:text-[13px] text-ink-muted tabular-nums">
              Sample recording: {formatTimestampMs(sample.recording.duration_seconds * 1000)}{' '}
              audio, {sample.transcript.total} transcript segments, {mainTopicCount} main topics
              with {subtopicCount} subtopics, and {sample.knowledge.counts.knowledge_items}{' '}
              extracted items. Prepared locally and read-only.
            </p>
          </div>
        </section>

        {/* ── How It Works ─────────────────────────────────────────── */}
        <section id="how-it-works" className="bg-canvas py-18 sm:py-24 border-b border-border">
          <div className="mx-auto max-w-[1320px] px-5 sm:px-8">
            <div className="grid gap-12 lg:grid-cols-[minmax(0,0.82fr)_minmax(0,1.18fr)] items-start">
              <div className="lg:sticky lg:top-28 max-w-md">
                <h2 className="font-display text-[clamp(2.35rem,4.4vw,3.6rem)] leading-[1.03] tracking-[-0.025em] text-ink">
                  Built to keep your words intact.
                </h2>
                <p className="mt-4 text-sm sm:text-[15px] text-ink-secondary leading-[1.68]">
                  Processing runs step by step in the background, so completed work is kept if a
                  later step needs to run again.
                </p>
              </div>

              <ol className="divide-y divide-border border-t border-b border-border">
                {HOW_IT_WORKS.map((step) => (
                  <li
                    key={step.step}
                    data-step-row
                    className="grid gap-3 sm:grid-cols-[68px_minmax(0,1fr)] py-7 sm:py-8 items-baseline"
                  >
                    <span className="font-display text-4xl leading-none text-burnt-peach tabular-nums">
                      {step.step}
                    </span>
                    <div>
                      <h3 className="text-lg sm:text-xl font-semibold tracking-[-0.015em] text-ink">
                        {step.title}
                      </h3>
                      <p className="mt-2 text-sm sm:text-[15px] text-ink-secondary leading-[1.65] max-w-[54ch]">
                        {step.body}
                      </p>
                    </div>
                  </li>
                ))}
              </ol>
            </div>
          </div>
        </section>

        {/* ── Asymmetric Typographic Use-Case Index ────────────────── */}
        <section id="use-cases" className="bg-canvas py-18 sm:py-24 border-b border-border">
          <div className="mx-auto max-w-[1320px] px-5 sm:px-8">
            <h2 className="font-display text-[clamp(2.35rem,4.4vw,3.6rem)] leading-[1.03] tracking-[-0.025em] text-ink max-w-2xl">
              Made for anyone who needs to find what was said.
            </h2>

            <ul className="mt-12 divide-y divide-border border-t border-b border-border">
              {USE_CASES.map((entry, idx) => (
                <li
                  key={entry.group}
                  data-usecase-row
                  className={`grid gap-3 sm:gap-6 py-7 sm:py-8 md:grid-cols-[minmax(0,0.42fr)_minmax(0,0.9fr)_minmax(0,1.28fr)] md:items-baseline ${
                    idx % 2 === 1 ? 'md:pl-8 lg:pl-14' : ''
                  }`}
                >
                  <span className="text-xs font-semibold uppercase tracking-[0.12em] text-mauve-bark">
                    {entry.group}
                  </span>
                  <h3 className="font-display text-[1.95rem] sm:text-[2.25rem] leading-[1.06] tracking-[-0.02em] text-ink">
                    {entry.title}
                  </h3>
                  <p className="text-sm sm:text-[15px] leading-[1.65] text-ink-secondary max-w-[50ch]">
                    {entry.description}
                  </p>
                </li>
              ))}
            </ul>
          </div>
        </section>

        {/* ── Decisive Editorial Ending with Scroll-Linked Logo Seal ─ */}
        <section
          data-closing-section
          className="bg-surface-muted/55 py-20 sm:py-28 overflow-x-clip"
        >
          <div className="mx-auto max-w-[1320px] px-5 sm:px-8">
            <div className="grid gap-12 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,0.75fr)] lg:items-center">
              <div className="max-w-2xl">
                <h2 className="font-display text-[clamp(2.75rem,5.4vw,4.5rem)] leading-[0.98] tracking-[-0.028em] text-ink">
                  Every recording has more to say. Find it<span className="text-burnt-peach">.</span>
                </h2>
                <p className="mt-5 max-w-[48ch] text-sm sm:text-base leading-[1.68] text-ink-secondary">
                  Open the prepared architecture review directly in your browser, or sign in to
                  upload and organize your own recordings.
                </p>
                <div className="mt-8 flex flex-wrap items-center gap-3">
                  <Link
                    to={`/demo/recordings/${sample.id}`}
                    className="inline-flex h-12 items-center gap-2.5 rounded-full bg-burnt-peach px-6 text-sm font-semibold text-brand-ink border border-mauve-bark/10 hover:bg-brand-hover transition-colors"
                  >
                    Open interactive demo
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </Link>
                  <Link
                    to="/login"
                    className="inline-flex h-12 items-center gap-2 rounded-full border border-mauve-bark/30 bg-canvas px-6 text-sm font-semibold text-ink hover:bg-surface-muted transition-colors"
                  >
                    Sign in
                  </Link>
                </div>
              </div>

              {/* Scroll-driven revolving circular text around the unaltered logo */}
              <div className="flex justify-start lg:justify-end">
                <div className="relative flex h-[196px] w-[196px] sm:h-[228px] sm:w-[228px] items-center justify-center shrink-0">
                  <svg
                    ref={sealRingRef}
                    viewBox="0 0 240 240"
                    className="h-full w-full will-change-transform"
                    aria-hidden="true"
                  >
                    <defs>
                      <path
                        id="kathayantra-seal-path"
                        d="M 120,120 m -92,0 a 92,92 0 1,1 184,0 a 92,92 0 1,1 -184,0"
                      />
                    </defs>
                    <circle
                      cx="120"
                      cy="120"
                      r="74"
                      fill="none"
                      stroke="#E6DCD2"
                      strokeWidth="1"
                    />
                    <text
                      fill="#754F44"
                      fontSize="10.2"
                      fontWeight="600"
                      letterSpacing="2.4"
                      textLength="552"
                    >
                      <textPath href="#kathayantra-seal-path" startOffset="0%">
                        EVERY RECORDING HAS MORE TO SAY · FIND IT ·
                      </textPath>
                    </text>
                  </svg>

                  <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
                    <BrandMark size={86} showWordmark={false} />
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>
      </main>

      <PublicFooter />
    </div>
  );
}
