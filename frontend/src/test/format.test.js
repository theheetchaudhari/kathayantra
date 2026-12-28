import { describe, expect, it } from 'vitest';
import {
  MAX_UPLOAD_SIZE_BYTES,
  deriveTitleFromFilename,
  formatBytes,
  formatDurationSeconds,
  formatTimestampMs,
  isActiveProcessingStatus,
  validateAudioFile,
} from '../lib/format.js';

describe('format & upload validation helpers', () => {
  it('validates allowed audio formats and rejects invalid ones', () => {
    const mp3 = new File([new Uint8Array(1024)], 'lecture.mp3', { type: 'audio/mpeg' });
    expect(validateAudioFile(mp3)).toEqual({
      valid: true,
      mimeType: 'audio/mpeg',
      family: 'mp3',
    });

    const wav = new File([new Uint8Array(1024)], 'notes.wav', { type: 'audio/wav' });
    expect(validateAudioFile(wav).valid).toBe(true);

    const m4a = new File([new Uint8Array(1024)], 'voice.m4a', { type: 'audio/mp4' });
    expect(validateAudioFile(m4a).valid).toBe(true);

    const empty = new File([], 'empty.mp3', { type: 'audio/mpeg' });
    expect(validateAudioFile(empty).valid).toBe(false);

    const txt = new File([new Uint8Array(10)], 'doc.txt', { type: 'text/plain' });
    expect(validateAudioFile(txt).valid).toBe(false);

    const mismatch = new File([new Uint8Array(10)], 'song.mp3', { type: 'audio/wav' });
    expect(validateAudioFile(mismatch).valid).toBe(false);

    const huge = { name: 'big.mp3', type: 'audio/mpeg', size: MAX_UPLOAD_SIZE_BYTES + 1 };
    expect(validateAudioFile(huge).valid).toBe(false);
  });

  it('formats timestamps, durations, sizes, and titles accurately', () => {
    expect(formatTimestampMs(0)).toBe('0:00');
    expect(formatTimestampMs(65_000)).toBe('1:05');
    expect(formatTimestampMs(3_661_000)).toBe('1:01:01');
    expect(formatDurationSeconds(null)).toBe('—');
    expect(formatDurationSeconds(125)).toBe('2:05');
    expect(formatBytes(512)).toBe('512 B');
    expect(formatBytes(2048)).toBe('2.0 KB');
    expect(deriveTitleFromFilename('system_design-part_1.mp3')).toBe(
      'system design part 1'
    );
  });

  it('identifies active processing statuses for polling', () => {
    expect(isActiveProcessingStatus('queued')).toBe(true);
    expect(isActiveProcessingStatus('processing')).toBe(true);
    expect(isActiveProcessingStatus('completed')).toBe(false);
    expect(isActiveProcessingStatus('failed')).toBe(false);
    expect(isActiveProcessingStatus('uploading')).toBe(false);
  });
});
