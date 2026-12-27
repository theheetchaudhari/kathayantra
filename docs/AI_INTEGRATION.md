# AI Integration — Kathayantra

**Status:** Docs & Runtime Live Verified (`saaras:v4` Batch Transcription in Phase 5; `sarvam-105b` Structured Extraction & Merge in Phase 6)

## 1. Approved AI Services

| Purpose | Provider / Model | Verified Model ID | SDK |
| --- | --- | --- | --- |
| Speech-to-text transcription | Sarvam Saaras V4 Batch API | `saaras:v4` | `sarvamai` |
| Knowledge generation & QA | Sarvam 105B | `sarvam-105b` | `sarvamai` |
| Optional future use | Sarvam Prism | — | Only when justified |

## 2. Official Documentation Verification Results

Verified against official Sarvam AI documentation (`docs.sarvam.ai`) and PyPI (`pypi.org/project/sarvamai/`):

### Sarvam Saaras V4 Batch API (`saaras:v4`)
- **Model ID:** `saaras:v4` (latest recommended model supporting REST, Batch, and Realtime; `saaras:v3` is legacy).
- **Capabilities:** 23 languages (22 Indian languages + English), Global English support, keyterm prompting, and speaker diarization (`with_diarization=True`).
- **Limits & Formats:** Batch API supports audio files up to **2 hours** and up to **20 files per job**. Supported formats include **MP3** (`mpeg`, `mp3`), **WAV** (`wav`, `x-wav`), and **M4A / MP4** (`mp4`, `x-m4a`), among others (AAC, FLAC, OGG/Opus, WebM).
- **Official Batch Workflow:**
  - REST endpoints: `POST /speech-to-text/job/v1` (create job) → `POST /speech-to-text/job/v1/upload-files` (get upload links & upload audio) → `POST /speech-to-text/job/v1/{job_id}/start` → poll status → `POST /speech-to-text/job/v1/download-files` (fetch output JSON).
  - Python SDK (`sarvamai`): Uses `SarvamAI(api_subscription_key=...)` / `AsyncSarvamAI` with `client.speech_to_text_job` (`create_job` / `initialise`, `get_upload_links`, `start`, `get_status`, `get_download_links`, `BulkJobCallbackParams`). Exact method signatures in the installed SDK version must be confirmed in `backend/.venv/` before Phase 4 coding.

### Sarvam 105B (`sarvam-105b`)
- **Model ID:** `sarvam-105b` (flagship MoE model with **128K token context window** for complex reasoning and long-context analysis; `sarvam-105b-conversations` is a 32K conversational variant).
- **API Contract:** Chat Completions (`POST /v2/chat/completions` or legacy `POST /v1/chat/completions`).
- **Python SDK (`sarvamai`):** `client.chat.completions(model="sarvam-105b", messages=[...], ...)` (note: native `sarvamai` SDK calls `.completions(...)` directly rather than `.completions.create(...)`).
- **Structured Outputs:** Supports `response_format={"type": "json_object"}` and `response_format={"type": "json_schema", "json_schema": {...}}`, plus `reasoning_effort` control for hybrid reasoning.

### Python 3.14.3 Compatibility — **`saaras:v4` & `sarvam-105b` Live Verified**
- PyPI metadata for `sarvamai` specifies `Requires-Python: >=3.8, <4.0` (which syntactically permits Python 3.14, though PyPI trove classifiers list up to Python 3.12).
- **Status:** `sarvamai 0.1.52` is installed in `backend/.venv/` (Python `3.14.3`, Windows 11) and verified end-to-end for both `saaras:v4` Batch transcription (private Storage upload, `40` persisted `transcript_segments` rows, and cleanup; `hi-IN` at `0.996` confidence with an Odia-script segment observed; Marathi/Gujarati accuracy not claimed) and `sarvam-105b` Chat Completions extraction + merge (`fallback: False`, `0` dropped evidence refs).
- **Verified Live Quirks & Mitigations:**
  1. `SpeechToTextJob.upload_files` hardcodes `Content-Type: audio/wav` → `app/services/sarvam_transcription.py` streams uploads with `httpx.Client.put` and real MIME `Content-Type`.
  2. `sarvam-105b` HTTP API rejects `reasoning_effort='none'` (HTTP 400; accepts `'low'`, `'medium'`, or `'high'`), so `SarvamReasoningEffort` is restricted to `Literal["low", "medium", "high"]`.
  3. On `sarvam-105b`, `response_format` (`json_schema` / `json_object`) currently runs with `reasoning_tokens=0` (and emits `"..."` placeholders without a concrete example in the prompt, or transposes UUID characters without aliasing). Including a concrete JSON example in the system prompt and compact segment aliases (`S0`/`S1` for extraction, `E0`/`E1` for merge) resolved deterministically back to UUIDs yielded valid strict JSON (`fallback: False`) in ~2.3–2.7s with zero dropped evidence refs.
  4. Without `response_format`, `sarvam-105b` spends thousands of tokens in `reasoning_content` (hitting `finish_reason='length'` if `max_tokens` is tight).
- Diarization output accuracy and Marathi/Gujarati regional-language accuracy remain unverified.

## 3. Pre-Implementation Verification Checklist

- [x] Verify official model identifiers (`saaras:v4`, `sarvam-105b`).
- [x] Verify Batch transcription workflow and MP3/WAV/M4A support in official docs.
- [x] Verify Chat Completions contract and structured JSON output support.
- [x] Verify `sarvamai` installation and basic `SarvamAI` import on Python `3.14.3` in `backend/.venv/` (`0.1.52`).
- [x] Verify exact installed `sarvamai 0.1.52` SDK helper signatures and real `saaras:v4` Batch E2E transcription (Storage upload, `40` persisted transcript segments, cleanup; observed `hi-IN` at `0.996` confidence with an Odia-script segment).
- [x] Verify live `sarvam-105b` structured-output extraction & merge calls (Phase 6: `fallback: False`, `0` dropped evidence refs, `json_schema` + concrete example + `S0`/`E0` aliases).
- [ ] Verify speaker diarization output accuracy and regional-language accuracy (Marathi/Gujarati not yet verified).

## 4. Reliability & Grounding Rules

1. **Transcript as source of truth:** Never trust the LLM to produce authoritative timestamps or speaker names.
2. **Evidence validation:** Every extracted topic/item must reference valid `transcript_segment_id` values verified against PostgreSQL for the same `recording_id`.
3. **No hallucinated facts:** If evidence is insufficient, return an explicit uncertainty / insufficient-evidence response.
4. **Chunking strategy:** Do not repeatedly send entire long transcripts to the LLM. Use manageable chunks with contextual overlap, followed by a global merge pass.
5. **Prompt versioning:** Keep AI prompts versioned and reusable in dedicated backend modules.
6. **Caching & usage tracking:** Cache successful stage outputs and log every AI call in `api_usage_logs`.
