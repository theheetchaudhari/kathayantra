# Kathayantra

> Every recording has more to say. Find it.

Kathayantra is an AI-powered audio knowledge organization platform that transforms unstructured audio recordings into structured, hierarchical, searchable, and evidence-backed knowledge.

## Repository Structure

```text
kathayantra/
├── AGENTS.md                  # Development agent instructions & project rules
├── docs/                      # Architecture, schema, API, AI, pipeline & status docs
│   ├── PRODUCT_CONTEXT.md
│   ├── ARCHITECTURE.md
│   ├── DATABASE_SCHEMA.md
│   ├── API_SPECIFICATION.md
│   ├── AI_INTEGRATION.md
│   ├── PROCESSING_PIPELINE.md
│   ├── DEVELOPMENT_PLAN.md
│   ├── DESIGN_SYSTEM.md
│   ├── TECHNICAL_DECISIONS.md
│   └── PROJECT_STATUS.md
├── frontend/                  # React + Vite (JS/JSX) web application
├── backend/                   # FastAPI API server & Python background worker
├── supabase/                  # Supabase config, migrations & RLS policies
├── .env.example               # Environment variable template
├── .gitignore
└── README.md
```

## Current Status

**Phase:** Phase 2 — Database & Security Implementation (Completed & Verified)  
See [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md) for detailed progress and blockers.

## Tech Stack (Approved)

- **Frontend:** React, Vite, JavaScript/JSX, Tailwind CSS v4, React Router DOM, Lucide React, Zustand, TanStack Query, WaveSurfer.js, Supabase JS SDK, Zod
- **Backend:** Python, FastAPI, Pydantic, SQLAlchemy, HTTPX, `sarvamai`, Pytest, Ruff
- **Database & Storage:** Supabase PostgreSQL, Supabase Storage, Supabase Auth
- **AI Services:** Sarvam Saaras V4 Batch API (transcription), Sarvam 105B (knowledge generation & QA)

## Local Setup

> Setup instructions will be finalized as backend and Supabase scaffolding are completed.

1. Copy `frontend/.env.example` to `frontend/.env.local` and `backend/.env.example` to `backend/.env`, then configure required credentials (see root `.env.example` for the combined reference).
2. Frontend:
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
3. Backend:
   ```bash
   cd backend
   # Activate .venv and verify/install dependencies declared in pyproject.toml
   ```
4. Supabase (Database & Storage):
   - Project config lives in `supabase/config.toml` and ordered SQL migrations live in `supabase/migrations/` (sole migration source — no Alembic).
   - Remote migrations are managed via Supabase CLI:
     ```bash
     supabase migration list --remote
     supabase db push --remote --dry-run
     supabase db advisors --remote --type all --level warn
     ```
   - To populate `SUPABASE_DB_URL` in `backend/.env` for direct SQLAlchemy/worker connections (Phase 3+), open the Supabase Dashboard → **Connect** (or **Project Settings → Database → Connection string**) → **URI** (use the **Session pooler** string on IPv4-only networks) and format as `postgresql+psycopg://...`. Never commit credentials.
   - Note: Backend uses `SUPABASE_SECRET_KEY` (legacy docs refer to `SUPABASE_SERVICE_ROLE_KEY`) and frontend uses `VITE_SUPABASE_PUBLISHABLE_KEY`.
