import {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useMemo,
  useRef,
  useState,
} from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  ArrowUpRight,
  Pause,
  Play,
  RotateCcw,
  RotateCw,
  Volume2,
  VolumeX,
} from 'lucide-react';
import { DEMO_RECORDINGS } from '../../data/demoRecordings.js';
import { formatTimestampMs } from '../../lib/format.js';
import { ItemTypeBadge } from '../ui/Badge.jsx';

const FEATURED_SEGMENT_ID = 'd1000000-0000-4000-8000-000000000004';
const FEATURED_ITEM_ID = 'd1i00000-0000-4000-8000-000000000003';
const PLAYBACK_RATES = [1, 1.25, 1.5, 2];

function findSegmentAtTime(segments, timeMs) {
  if (!segments?.length) return null;
  for (let i = 0; i < segments.length; i += 1) {
    const seg = segments[i];
    if (timeMs >= seg.start_ms && timeMs <= seg.end_ms) {
      return seg;
    }
    if (seg.start_ms > timeMs) {
      return i > 0 ? segments[i - 1] : seg;
    }
  }
  return segments[segments.length - 1];
}

export const HeroPreview = forwardRef(function HeroPreview(
  { waveformPeaks, onPlaybackChange },
  ref
) {
  const sample = DEMO_RECORDINGS[0];
  const segments = sample.transcript.items;

  const featuredSegment = useMemo(
    () => segments.find((s) => s.id === FEATURED_SEGMENT_ID) || segments[3],
    [segments]
  );
  const featuredItem = useMemo(
    () =>
      sample.knowledge.knowledge_items.find((i) => i.id === FEATURED_ITEM_ID) ||
      sample.knowledge.knowledge_items[2],
    [sample]
  );

  const audioRef = useRef(null);
  const scrubRef = useRef(null);
  const isDraggingRef = useRef(false);

  const [isPlaying, setIsPlaying] = useState(false);
  const [hasInteracted, setHasInteracted] = useState(false);
  const [currentTimeSec, setCurrentTimeSec] = useState(0);
  const [durationSec, setDurationSec] = useState(sample.recording.duration_seconds);
  const [isMuted, setIsMuted] = useState(false);
  const [playbackRate, setPlaybackRate] = useState(1);
  const [audioError, setAudioError] = useState('');

  useEffect(() => {
    if (typeof onPlaybackChange === 'function') {
      onPlaybackChange({ isPlaying, currentTimeSec, durationSec });
    }
  }, [isPlaying, currentTimeSec, durationSec, onPlaybackChange]);

  const clampTime = useCallback(
    (seconds) => {
      const max = durationSec > 0 ? durationSec : sample.recording.duration_seconds;
      return Math.min(Math.max(0, seconds), max);
    },
    [durationSec, sample.recording.duration_seconds]
  );

  const seekTo = useCallback(
    (seconds, { autoPlay = false } = {}) => {
      const audio = audioRef.current;
      const next = clampTime(seconds);
      setHasInteracted(true);
      setCurrentTimeSec(next);
      setAudioError('');
      if (audio) {
        try {
          audio.currentTime = next;
        } catch {
          // Ignore seek errors before metadata is loaded in restricted environments.
        }
        if (autoPlay) {
          const playPromise = audio.play();
          if (playPromise && typeof playPromise.catch === 'function') {
            playPromise.catch(() => {
              setIsPlaying(false);
            });
          }
        }
      }
    },
    [clampTime]
  );

  const togglePlay = useCallback(() => {
    const audio = audioRef.current;
    if (!audio) return;
    setHasInteracted(true);
    setAudioError('');
    if (audio.paused) {
      const playPromise = audio.play();
      if (playPromise && typeof playPromise.catch === 'function') {
        playPromise.catch(() => {
          setIsPlaying(false);
          setAudioError('Playback could not start in this browser. Try clicking Play again.');
        });
      }
    } else {
      audio.pause();
    }
  }, []);

  useImperativeHandle(
    ref,
    () => ({
      playFrom: (seconds) => seekTo(seconds, { autoPlay: true }),
      togglePlay,
    }),
    [seekTo, togglePlay]
  );

  const handleSkip = (deltaSeconds) => {
    const audio = audioRef.current;
    const base = audio && Number.isFinite(audio.currentTime) ? audio.currentTime : currentTimeSec;
    seekTo(base + deltaSeconds, { autoPlay: false });
  };

  const handleToggleMute = () => {
    const audio = audioRef.current;
    const nextMuted = !isMuted;
    setIsMuted(nextMuted);
    if (audio) {
      audio.muted = nextMuted;
    }
  };

  const handleCycleRate = () => {
    const nextRate =
      PLAYBACK_RATES[(PLAYBACK_RATES.indexOf(playbackRate) + 1) % PLAYBACK_RATES.length];
    setPlaybackRate(nextRate);
    if (audioRef.current) {
      audioRef.current.playbackRate = nextRate;
    }
  };

  const seekFromClientX = (clientX) => {
    const track = scrubRef.current;
    if (!track) return;
    const rect = track.getBoundingClientRect();
    if (rect.width <= 0) return;
    const ratio = Math.min(1, Math.max(0, (clientX - rect.left) / rect.width));
    seekTo(ratio * durationSec, { autoPlay: false });
  };

  const handlePointerDown = (event) => {
    isDraggingRef.current = true;
    event.currentTarget.setPointerCapture?.(event.pointerId);
    seekFromClientX(event.clientX);
  };

  const handlePointerMove = (event) => {
    if (!isDraggingRef.current) return;
    seekFromClientX(event.clientX);
  };

  const handlePointerUp = (event) => {
    if (!isDraggingRef.current) return;
    isDraggingRef.current = false;
    event.currentTarget.releasePointerCapture?.(event.pointerId);
  };

  const handleScrubKeyDown = (event) => {
    if (event.key === 'ArrowRight' || event.key === 'ArrowUp') {
      event.preventDefault();
      handleSkip(event.shiftKey ? 15 : 5);
    } else if (event.key === 'ArrowLeft' || event.key === 'ArrowDown') {
      event.preventDefault();
      handleSkip(event.shiftKey ? -15 : -5);
    } else if (event.key === 'Home') {
      event.preventDefault();
      seekTo(0);
    } else if (event.key === 'End') {
      event.preventDefault();
      seekTo(durationSec);
    } else if (event.key === ' ') {
      event.preventDefault();
      togglePlay();
    }
  };

  const currentTimeMs = Math.floor(currentTimeSec * 1000);
  const durationMs = Math.floor(durationSec * 1000);
  const progressRatio = durationSec > 0 ? Math.min(1, Math.max(0, currentTimeSec / durationSec)) : 0;
  const activeBarIndex = Math.min(
    waveformPeaks.length - 1,
    Math.floor(progressRatio * waveformPeaks.length)
  );

  const featuredStartRatio = featuredSegment.start_ms / (durationSec * 1000 || 130264);
  const featuredEndRatio = featuredSegment.end_ms / (durationSec * 1000 || 130264);

  const displayedSegment = hasInteracted
    ? findSegmentAtTime(segments, currentTimeMs)
    : featuredSegment;

  const isInsideFeatured =
    currentTimeMs >= featuredSegment.start_ms && currentTimeMs <= featuredSegment.end_ms;

  return (
    <figure
      className="border-t border-b border-mauve-bark/30 py-6 sm:py-7"
      aria-label="Playable sample recording artifact"
    >
      <audio
        ref={audioRef}
        src={sample.audioUrl}
        preload="metadata"
        onLoadedMetadata={(event) => {
          const dur = event.currentTarget.duration;
          if (Number.isFinite(dur) && dur > 0) {
            setDurationSec(dur);
          }
        }}
        onDurationChange={(event) => {
          const dur = event.currentTarget.duration;
          if (Number.isFinite(dur) && dur > 0) {
            setDurationSec(dur);
          }
        }}
        onTimeUpdate={(event) => {
          if (!isDraggingRef.current) {
            setCurrentTimeSec(event.currentTarget.currentTime || 0);
          }
        }}
        onPlay={() => setIsPlaying(true)}
        onPause={() => setIsPlaying(false)}
        onEnded={() => {
          setIsPlaying(false);
          setCurrentTimeSec(durationSec);
        }}
        onError={() => {
          setIsPlaying(false);
          setAudioError('Sample audio could not be loaded.');
        }}
      />

      {/* Artifact header — open typography, no window chrome */}
      <figcaption className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <div className="min-w-0">
          <h2 className="font-display text-[1.65rem] sm:text-[1.9rem] leading-[1.08] tracking-[-0.015em] text-ink">
            {sample.title}
          </h2>
          <p className="mt-1 text-xs text-ink-muted tabular-nums">
            {sample.recording.original_filename}
          </p>
        </div>
        <p className="text-xs font-medium text-ink-secondary tabular-nums whitespace-nowrap">
          {formatTimestampMs(durationMs)} · WAV · 2 speakers
        </p>
      </figcaption>

      {/* Real waveform scrub bar built from PCM RMS peaks */}
      <div className="mt-6">
        <div
          ref={scrubRef}
          role="slider"
          tabIndex={0}
          aria-label="Seek sample audio position"
          aria-valuemin={0}
          aria-valuemax={Math.round(durationSec)}
          aria-valuenow={Math.round(currentTimeSec)}
          aria-valuetext={`${formatTimestampMs(currentTimeMs)} of ${formatTimestampMs(durationMs)}`}
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
          onPointerCancel={handlePointerUp}
          onKeyDown={handleScrubKeyDown}
          className="relative flex items-center gap-[2px] sm:gap-[3px] h-16 cursor-pointer select-none touch-none py-1 focus-visible:outline-2 focus-visible:outline-mauve-bark focus-visible:outline-offset-4"
        >
          {waveformPeaks.map((peak, index) => {
            const barRatio = index / waveformPeaks.length;
            const isPast = hasInteracted && index < activeBarIndex;
            const isHead = hasInteracted && index === activeBarIndex;
            const inFeaturedWindow =
              barRatio >= featuredStartRatio && barRatio <= featuredEndRatio;
            return (
              <span
                key={index}
                aria-hidden="true"
                className={`flex-1 rounded-[1px] transition-colors duration-150 ${
                  isHead
                    ? 'bg-mauve-bark'
                    : isPast
                      ? 'bg-burnt-peach'
                      : inFeaturedWindow
                        ? 'bg-burnt-peach/45'
                        : 'bg-golden-sand/70'
                }`}
                style={{ height: `${peak}%` }}
              />
            );
          })}
        </div>

        {/* Highlight bracket labeling the exact 0:37–0:48 evidence window */}
        <div className="relative h-5 mt-1" aria-hidden="true">
          <div
            className="absolute top-0 border-t border-burnt-peach flex items-center justify-center pt-1"
            style={{
              left: `${featuredStartRatio * 100}%`,
              width: `${Math.max(10, (featuredEndRatio - featuredStartRatio) * 100)}%`,
            }}
          >
            <span className="text-[11px] font-semibold text-brand-text tabular-nums whitespace-nowrap">
              {formatTimestampMs(featuredSegment.start_ms)}–{formatTimestampMs(featuredSegment.end_ms)}
            </span>
          </div>
        </div>
      </div>

      {/* Genuine playback controls */}
      <div className="mt-4 flex items-center justify-between gap-2">
        <div className="flex items-center gap-1 sm:gap-1.5 min-w-0">
          <button
            type="button"
            onClick={togglePlay}
            aria-label={isPlaying ? 'Pause sample audio' : 'Play sample audio'}
            className="inline-flex h-10 shrink-0 items-center gap-1.5 sm:gap-2 rounded-full bg-burnt-peach px-3.5 sm:px-4 text-sm font-semibold text-brand-ink border border-mauve-bark/10 hover:bg-brand-hover transition-colors cursor-pointer"
          >
            {isPlaying ? (
              <Pause className="h-3.5 w-3.5 fill-current" aria-hidden="true" />
            ) : (
              <Play className="h-3.5 w-3.5 fill-current ml-0.5" aria-hidden="true" />
            )}
            <span>{isPlaying ? 'Pause' : 'Play'}</span>
          </button>

          <button
            type="button"
            onClick={() => handleSkip(-5)}
            aria-label="Rewind 5 seconds"
            title="Rewind 5 seconds"
            className="inline-flex h-8 w-8 sm:h-9 sm:w-9 shrink-0 items-center justify-center rounded-full text-ink-secondary hover:bg-surface-muted hover:text-ink transition-colors cursor-pointer"
          >
            <RotateCcw className="h-4 w-4" aria-hidden="true" />
          </button>

          <button
            type="button"
            onClick={() => handleSkip(5)}
            aria-label="Forward 5 seconds"
            title="Forward 5 seconds"
            className="inline-flex h-8 w-8 sm:h-9 sm:w-9 shrink-0 items-center justify-center rounded-full text-ink-secondary hover:bg-surface-muted hover:text-ink transition-colors cursor-pointer"
          >
            <RotateCw className="h-4 w-4" aria-hidden="true" />
          </button>

          <span className="ml-0.5 sm:ml-1.5 text-xs text-ink-secondary tabular-nums whitespace-nowrap">
            <span className="font-semibold text-ink">{formatTimestampMs(currentTimeMs)}</span>
            <span className="mx-1 text-ink-muted">/</span>
            <span>{formatTimestampMs(durationMs)}</span>
          </span>
        </div>

        <div className="flex items-center gap-0.5 sm:gap-1 shrink-0">
          <button
            type="button"
            onClick={handleCycleRate}
            aria-label={`Playback speed ${playbackRate}x`}
            className="h-8 rounded-full px-2 sm:px-2.5 text-xs font-semibold text-ink-secondary hover:bg-surface-muted hover:text-ink transition-colors cursor-pointer tabular-nums"
          >
            {playbackRate}x
          </button>
          <button
            type="button"
            onClick={handleToggleMute}
            aria-label={isMuted ? 'Unmute audio' : 'Mute audio'}
            className="inline-flex h-8 w-8 sm:h-9 sm:w-9 shrink-0 items-center justify-center rounded-full text-ink-secondary hover:bg-surface-muted hover:text-ink transition-colors cursor-pointer"
          >
            {isMuted ? (
              <VolumeX className="h-4 w-4 text-ink-muted" aria-hidden="true" />
            ) : (
              <Volume2 className="h-4 w-4" aria-hidden="true" />
            )}
          </button>
        </div>
      </div>

      {audioError && (
        <p
          role="alert"
          className="mt-3 flex items-center gap-2 text-xs font-medium text-danger"
        >
          <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>{audioError}</span>
        </p>
      )}

      {/* Synced excerpt rule */}
      <div className="mt-5 border-t border-border pt-4">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <span className="font-semibold text-mauve-bark tabular-nums">
            {displayedSegment.speaker_label} · {formatTimestampMs(displayedSegment.start_ms)}–
            {formatTimestampMs(displayedSegment.end_ms)}
          </span>
          <span className="text-ink-muted">
            {hasInteracted ? 'Playing transcript line' : 'Highlighted excerpt'}
          </span>
        </div>
        <blockquote className="mt-2 text-[14px] sm:text-[15px] leading-[1.62] text-ink">
          “{displayedSegment.text}”
        </blockquote>
      </div>

      {/* Linked decision & direct jump action */}
      <div className="mt-5 border-t border-border pt-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <ItemTypeBadge itemType={featuredItem.item_type} />
          <button
            type="button"
            onClick={() => seekTo(featuredSegment.start_ms / 1000, { autoPlay: true })}
            className="text-xs font-semibold text-brand-text hover:text-ink transition-colors tabular-nums cursor-pointer underline underline-offset-4 decoration-burnt-peach/50 hover:decoration-ink"
          >
            {isPlaying && isInsideFeatured
              ? 'Playing 0:37–0:48'
              : `Play from ${formatTimestampMs(featuredSegment.start_ms)}`}
          </button>
        </div>
        <p className="text-[13px] sm:text-sm leading-[1.58] text-ink-secondary">
          {featuredItem.content}
        </p>
        <div className="pt-1">
          <Link
            to={`/demo/recordings/${sample.id}`}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-mauve-bark hover:text-ink transition-colors"
          >
            Open full sample workspace
            <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
      </div>
    </figure>
  );
});
