import { useCallback, useEffect, useRef, useState } from 'react';
import WaveSurfer from 'wavesurfer.js';
import {
  AlertCircle,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  RotateCw,
  Volume2,
  VolumeX,
} from 'lucide-react';
import { formatTimestampMs } from '../../lib/format.js';
import { useWorkspaceStore } from '../../stores/workspaceStore.js';
import { Button } from '../ui/Button.jsx';
import { Spinner } from '../ui/Spinner.jsx';

function findActiveSegmentId(segments, timeMs) {
  if (!segments || segments.length === 0) return null;
  // Segments are guaranteed ascending by segment_index / start_ms.
  // If timeMs is outside the loaded page bounds, avoid falsely highlighting an edge segment.
  if (timeMs > segments[segments.length - 1].end_ms) {
    return null;
  }
  let candidate = null;
  for (let i = 0; i < segments.length; i += 1) {
    const seg = segments[i];
    if (timeMs >= seg.start_ms && timeMs <= seg.end_ms) {
      return seg.id;
    }
    if (seg.start_ms <= timeMs) {
      candidate = seg.id;
    } else {
      break;
    }
  }
  return candidate;
}

export function AudioPlayer({
  audioUrl,
  isFetchingUrl = false,
  urlError = null,
  onRefreshUrl,
  segments = [],
  durationHintSeconds = null,
}) {
  const containerRef = useRef(null);
  const wsRef = useRef(null);
  const segmentsRef = useRef(segments);
  const isReadyRef = useRef(false);
  const pendingSeekRef = useRef(null);
  const pinnedSeekRef = useRef(null);
  const lastLoadedUrlRef = useRef(null);
  const resumeTimeOnReloadRef = useRef(null);
  const autoRefreshAttemptedRef = useRef(false);
  const lastEmitMsRef = useRef(-1);

  const [isPlaying, setIsPlaying] = useState(false);
  const [isReady, setIsReady] = useState(false);
  const [isDecoding, setIsDecoding] = useState(false);
  const [isMuted, setIsMuted] = useState(false);
  const [playbackRate, setPlaybackRate] = useState(1);
  const [currentTimeMs, setCurrentTimeMs] = useState(0);
  const [durationMs, setDurationMs] = useState(0);
  const [playerError, setPlayerError] = useState(null);
  const [reloadNonce, setReloadNonce] = useState(0);

  const displayedDurationMs =
    durationMs > 0 ? durationMs : durationHintSeconds ? durationHintSeconds * 1000 : 0;

  const pendingSeekRequest = useWorkspaceStore((s) => s.pendingSeekRequest);
  const clearPendingSeek = useWorkspaceStore((s) => s.clearPendingSeek);

  useEffect(() => {
    segmentsRef.current = segments;
  }, [segments]);

  const applySeek = useCallback((ws, { timeMs, autoPlay, segmentId = null }) => {
    const safeSec = Math.max(0, timeMs / 1000);
    const totalSec = ws.getDuration() || 0;
    const clampedSec = totalSec > 0 ? Math.min(safeSec, Math.max(0, totalSec - 0.05)) : safeSec;
    const seekMs = Math.floor(clampedSec * 1000);
    lastEmitMsRef.current = seekMs;
    pinnedSeekRef.current = segmentId ? { segmentId, timeMs: seekMs } : null;
    ws.setTime(clampedSec);
    setCurrentTimeMs(seekMs);
    const segId = segmentId || findActiveSegmentId(segmentsRef.current, seekMs);
    useWorkspaceStore.getState().setActiveAudioState(seekMs, segId);
    if (autoPlay) {
      ws.play().catch(() => {
        // Ignore autoplay policy rejections; user can click Play directly.
      });
    }
  }, []);

  const refreshHandlerRef = useRef(onRefreshUrl);
  useEffect(() => {
    refreshHandlerRef.current = onRefreshUrl;
  }, [onRefreshUrl]);

  // Create WaveSurfer instance once and destroy cleanly on unmount.
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return undefined;

    const ws = WaveSurfer.create({
      container,
      waveColor: '#E1CE7A',
      progressColor: '#EC7357',
      cursorColor: '#754F44',
      cursorWidth: 2,
      barWidth: 2,
      barGap: 2,
      barRadius: 2,
      height: 52,
      normalize: true,
      dragToSeek: true,
    });

    wsRef.current = ws;
    isReadyRef.current = false;

    const emitTime = (seconds, force = false) => {
      const timeMs = Math.max(0, Math.floor(seconds * 1000));
      if (!force && Math.abs(timeMs - lastEmitMsRef.current) < 120) {
        return;
      }
      lastEmitMsRef.current = timeMs;
      setCurrentTimeMs(timeMs);
      let activeSegId = findActiveSegmentId(segmentsRef.current, timeMs);
      if (pinnedSeekRef.current) {
        if (Math.abs(timeMs - pinnedSeekRef.current.timeMs) < 500) {
          activeSegId = pinnedSeekRef.current.segmentId;
        } else {
          pinnedSeekRef.current = null;
        }
      }
      useWorkspaceStore.getState().setActiveAudioState(timeMs, activeSegId);
    };

    const handleReady = () => {
      isReadyRef.current = true;
      setIsReady(true);
      setIsDecoding(false);
      setPlayerError(null);
      autoRefreshAttemptedRef.current = false;
      const dur = ws.getDuration();
      if (Number.isFinite(dur) && dur > 0) {
        setDurationMs(Math.floor(dur * 1000));
      }

      if (pendingSeekRef.current) {
        const queued = pendingSeekRef.current;
        pendingSeekRef.current = null;
        applySeek(ws, queued);
      } else if (resumeTimeOnReloadRef.current != null) {
        const resumeMs = resumeTimeOnReloadRef.current;
        resumeTimeOnReloadRef.current = null;
        applySeek(ws, { timeMs: resumeMs, autoPlay: false });
      }
    };

    const handlePlay = () => setIsPlaying(true);
    const handlePause = () => setIsPlaying(false);
    const handleFinish = () => {
      setIsPlaying(false);
      emitTime(ws.getDuration() || 0, true);
    };
    const handleTimeUpdate = (seconds) => emitTime(seconds, false);
    const handleSeeking = (seconds) => emitTime(seconds, true);
    const handleInteraction = (seconds) => emitTime(seconds, true);
    const handleError = () => {
      isReadyRef.current = false;
      setIsReady(false);
      setIsDecoding(false);
      setIsPlaying(false);
      // Attempt one silent signed-URL refresh in case the previous signed URL expired.
      if (!autoRefreshAttemptedRef.current && typeof refreshHandlerRef.current === 'function') {
        autoRefreshAttemptedRef.current = true;
        resumeTimeOnReloadRef.current = lastEmitMsRef.current > 0 ? lastEmitMsRef.current : null;
        refreshHandlerRef.current();
        return;
      }
      setPlayerError('Audio could not be loaded. The playback link may have expired.');
    };

    ws.on('ready', handleReady);
    ws.on('play', handlePlay);
    ws.on('pause', handlePause);
    ws.on('finish', handleFinish);
    ws.on('timeupdate', handleTimeUpdate);
    ws.on('seeking', handleSeeking);
    ws.on('interaction', handleInteraction);
    ws.on('error', handleError);

    return () => {
      ws.un('ready', handleReady);
      ws.un('play', handlePlay);
      ws.un('pause', handlePause);
      ws.un('finish', handleFinish);
      ws.un('timeupdate', handleTimeUpdate);
      ws.un('seeking', handleSeeking);
      ws.un('interaction', handleInteraction);
      ws.un('error', handleError);
      ws.destroy();
      wsRef.current = null;
      isReadyRef.current = false;
      lastLoadedUrlRef.current = null;
    };
  }, [applySeek]);

  // Load or reload signed audio URL safely.
  useEffect(() => {
    const ws = wsRef.current;
    if (!ws || !audioUrl) {
      return;
    }
    const loadKey = `${reloadNonce}:${audioUrl}`;
    if (lastLoadedUrlRef.current === loadKey) {
      return;
    }
    lastLoadedUrlRef.current = loadKey;
    isReadyRef.current = false;
    setIsReady(false);
    setIsDecoding(true);
    setPlayerError(null);
    ws.load(audioUrl).catch(() => {
      // Errors are also surfaced via WaveSurfer 'error' event handler.
    });
  }, [audioUrl, reloadNonce]);

  // Consume external evidence/transcript seek requests.
  useEffect(() => {
    if (!pendingSeekRequest) return;
    const ws = wsRef.current;
    if (ws && isReadyRef.current) {
      applySeek(ws, pendingSeekRequest);
    } else {
      pendingSeekRef.current = pendingSeekRequest;
    }
    clearPendingSeek(pendingSeekRequest.seq);
  }, [pendingSeekRequest, applySeek, clearPendingSeek]);

  const handleTogglePlay = () => {
    const ws = wsRef.current;
    if (!ws || !isReadyRef.current) return;
    ws.playPause();
  };

  const handleSkip = (deltaSeconds) => {
    const ws = wsRef.current;
    if (!ws || !isReadyRef.current) return;
    const target = Math.max(
      0,
      Math.min(ws.getDuration() || 0, ws.getCurrentTime() + deltaSeconds)
    );
    ws.setTime(target);
    const ms = Math.floor(target * 1000);
    setCurrentTimeMs(ms);
    useWorkspaceStore.getState().setActiveAudioState(ms, findActiveSegmentId(segmentsRef.current, ms));
  };

  const handleToggleMute = () => {
    const ws = wsRef.current;
    if (!ws) return;
    const nextMuted = !isMuted;
    ws.setMuted(nextMuted);
    setIsMuted(nextMuted);
  };

  const handleCycleRate = () => {
    const ws = wsRef.current;
    if (!ws) return;
    const rates = [1, 1.25, 1.5, 2];
    const nextRate = rates[(rates.indexOf(playbackRate) + 1) % rates.length];
    ws.setPlaybackRate(nextRate);
    setPlaybackRate(nextRate);
  };

  const handleManualRefresh = () => {
    autoRefreshAttemptedRef.current = false;
    resumeTimeOnReloadRef.current = currentTimeMs > 0 ? currentTimeMs : null;
    setPlayerError(null);
    lastLoadedUrlRef.current = null;
    setReloadNonce((n) => n + 1);
    if (typeof onRefreshUrl === 'function') {
      onRefreshUrl();
    }
  };

  const visibleError = playerError || urlError;

  return (
    <section
      aria-label="Audio playback controls"
      className="rounded-2xl border border-border bg-surface px-4 sm:px-5 py-3.5 shadow-card"
    >
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:gap-4">
        {/* Transport buttons */}
        <div className="flex items-center gap-1.5 shrink-0">
          <Button
            variant="ghost"
            size="icon"
            onClick={() => handleSkip(-5)}
            disabled={!isReady}
            aria-label="Rewind 5 seconds"
            title="Rewind 5 seconds"
          >
            <RotateCcw className="h-4 w-4" aria-hidden="true" />
          </Button>
          <button
            type="button"
            onClick={handleTogglePlay}
            disabled={isDecoding || !audioUrl || Boolean(visibleError)}
            aria-label={isPlaying ? 'Pause audio' : 'Play audio'}
            className="inline-flex h-10 w-10 items-center justify-center rounded-full bg-brand text-brand-ink border border-mauve-bark/10 hover:bg-brand-hover transition-colors cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed shadow-xs"
          >
            {isDecoding || (isFetchingUrl && !isReady) ? (
              <Spinner size="sm" className="text-brand-ink" label="Loading audio..." />
            ) : isPlaying ? (
              <Pause className="h-4 w-4 fill-current" aria-hidden="true" />
            ) : (
              <Play className="h-4 w-4 fill-current ml-0.5" aria-hidden="true" />
            )}
          </button>
          <Button
            variant="ghost"
            size="icon"
            onClick={() => handleSkip(5)}
            disabled={!isReady}
            aria-label="Forward 5 seconds"
            title="Forward 5 seconds"
          >
            <RotateCw className="h-4 w-4" aria-hidden="true" />
          </Button>

          <span className="ml-1 font-mono text-xs text-ink-secondary tabular-nums whitespace-nowrap">
            <span className="text-ink font-medium">{formatTimestampMs(currentTimeMs)}</span>
            <span className="mx-1 text-ink-muted">/</span>
            <span>{formatTimestampMs(displayedDurationMs)}</span>
          </span>
        </div>

        {/* Waveform container */}
        <div className="relative flex-1 min-w-0">
          <div
            ref={containerRef}
            className={`w-full min-h-[52px] ${visibleError ? 'opacity-30' : ''}`}
          />
          {visibleError && (
            <div className="absolute inset-0 flex items-center justify-between gap-2 rounded-lg bg-danger-soft/95 border border-danger-border px-3 text-xs text-danger">
              <span className="inline-flex items-center gap-1.5 min-w-0 truncate">
                <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span className="truncate">{visibleError}</span>
              </span>
              {onRefreshUrl && (
                <Button variant="secondary" size="sm" onClick={handleManualRefresh}>
                  <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                  Reload audio
                </Button>
              )}
            </div>
          )}
        </div>

        {/* Speed & mute */}
        <div className="flex items-center gap-1 shrink-0 self-end lg:self-center">
          <button
            type="button"
            onClick={handleCycleRate}
            aria-label={`Playback speed ${playbackRate}x`}
            className="h-8 rounded-lg px-2 font-mono text-xs font-medium text-ink-secondary hover:bg-surface-muted hover:text-ink transition-colors cursor-pointer tabular-nums"
          >
            {playbackRate}x
          </button>
          <Button
            variant="ghost"
            size="icon"
            onClick={handleToggleMute}
            aria-label={isMuted ? 'Unmute audio' : 'Mute audio'}
          >
            {isMuted ? (
              <VolumeX className="h-4 w-4 text-ink-muted" aria-hidden="true" />
            ) : (
              <Volume2 className="h-4 w-4" aria-hidden="true" />
            )}
          </Button>
        </div>
      </div>
    </section>
  );
}
