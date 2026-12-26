# AI Integration — Kathayantra

**Status:** Docs Verified; Runtime & Credentials Pending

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

### Python 3.14.3 Compatibility — **Import Verified; Live API Pending**
- PyPI metadata for `sarvamai` specifies `Requires-Python: >=3.8, <4.0` (which syntactically permits Python 3.14, though PyPI trove classifiers list up to Python 3.12).
- **Status:** `sarvamai 0.1.52` is installed in `backend/.venv/` (Python `3.14.3`, Windows 11), and `from sarvamai import SarvamAI` imports cleanly with `speech_to_text_job` and `chat` attributes present in `__init__`. Live API calls and diarization output shape verification remain pending `SARVAM_API_KEY`.

## 3. Pre-Implementation Verification Checklist

- [x] Verify official model identifiers (`saaras:v4`, `sarvam-105b`).
- [x] Verify Batch transcription workflow and MP3/WAV/M4A support in official docs.
- [x] Verify Chat Completions contract and structured JSON output support.
- [x] Verify `sarvamai` installation and basic `SarvamAI` import on Python `3.14.3` in `backend/.venv/` (`0.1.52`).
- [ ] Verify exact installed `sarvamai` SDK helper signatures and live diarization JSON output shape using a 5-minute test recording and `SARVAM_API_KEY`.

## 4. Reliability & Grounding Rules

1. **Transcript as source of truth:** Never trust the LLM to produce authoritative timestamps or speaker names.
2. **Evidence validation:** Every extracted topic/item must reference valid `transcript_segment_id` values verified against PostgreSQL for the same `recording_id`.
3. **No hallucinated facts:** If evidence is insufficient, return an explicit uncertainty / insufficient-evidence response.
4. **Chunking strategy:** Do not repeatedly send entire long transcripts to the LLM. Use manageable chunks with contextual overlap, followed by a global merge pass.
5. **Prompt versioning:** Keep AI prompts versioned and reusable in dedicated backend modules.
6. **Caching & usage tracking:** Cache successful stage outputs and log every AI call in `api_usage_logs`.
