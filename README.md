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

**Phase:** Project Foundation & Documentation  
See [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md) for detailed progress and blockers.

## Tech Stack (Approved)

- **Frontend:** React, Vite, JavaScript/JSX, Tailwind CSS v4, React Router DOM, Lucide React, Zustand, TanStack Query, WaveSurfer.js, Supabase JS SDK, Zod
- **Backend:** Python, FastAPI, Pydantic, SQLAlchemy, HTTPX, `sarvamai`, Pytest, Ruff
- **Database & Storage:** Supabase PostgreSQL, Supabase Storage, Supabase Auth
- **AI Services:** Sarvam Saaras V4 Batch API (transcription), Sarvam 105B (knowledge generation & QA)

## Local Setup

> Setup instructions will be finalized as backend and Supabase scaffolding are completed.

1. Copy `.env.example` to `.env` and configure required credentials.
2. Frontend:
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
3. Backend:
   ```bash
   cd backend
   # Activate virtual environment and install dependencies (pending pyproject.toml/requirements.txt)
   ```
