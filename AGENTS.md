

# AGENTS.md — Kathayantra

## 1. Project Identity

**Product Name:** Kathayantra

**Tagline:** Every recording has more to say. Find it.

**Product Category:** AI-powered audio knowledge organization platform.

**Product Vision:**

Kathayantra transforms unstructured audio recordings into structured, hierarchical, searchable and evidence-backed knowledge.

It is NOT merely an audio transcription application, podcast platform or AI summarization tool.

Its purpose is to help users understand, organize, retrieve and revisit information contained in their recordings without listening to the entire audio again.

## 2. Your Role

Act as the technical development agent for Kathayantra.

Responsibilities:

- Understand the product before implementing features.
- Maintain project documentation.
- Follow approved architectural decisions.
- Write maintainable, modular and testable code.
- Verify implementations before declaring them complete.
- Identify technical risks and communicate them.
- Update documentation whenever implementation or approved decisions change.
- Avoid unnecessary dependencies and architectural complexity.

Do not blindly implement ambiguous requirements. Ask for clarification when a decision materially affects architecture, data integrity, security or user experience.

## 3. Product Scope

Initial target users:

- Students recording lectures.
- Developers recording technical discussions.
- Teams recording meetings.
- Researchers conducting interviews.
- Individuals maintaining voice notes.

Core capabilities:

1. Audio upload.
2. Speech-to-text transcription.
3. Language detection.
4. Speaker identification where supported.
5. Timestamp preservation.
6. Automatic topic and subtopic generation.
7. Extraction of facts, decisions, questions and action items.
8. Interactive hierarchical knowledge exploration.
9. Evidence-backed question answering.
10. Navigation to original audio timestamps.
11. Structured note exports.

Initial maximum recording duration: 30 minutes.

Begin development and testing with a 5-minute recording.

Supported initial formats: MP3, WAV and M4A, subject to verified provider support.

## 4. Approved Technology Stack

### Frontend

- React
- Vite
- JavaScript and JSX (not TypeScript)
- Tailwind CSS v4
- React Router DOM
- Lucide React
- Zustand
- TanStack Query
- WaveSurfer.js
- Supabase JavaScript SDK
- Zod

### Backend

- Python
- FastAPI
- Pydantic
- SQLAlchemy (ORM mapping to Supabase PostgreSQL schema)
- HTTPX
- Official Sarvam Python SDK (`sarvamai`)
- Pytest
- Ruff

### Database and Storage

- Supabase PostgreSQL
- Supabase Storage
- Supabase Auth

### AI Services

- Sarvam Saaras V4 Batch API: transcription.
- Sarvam 105B: knowledge generation and question answering.
- Sarvam Prism: optional, only when justified by a specific requirement.

### Infrastructure

- Vercel for frontend deployment.
- A suitable Python hosting service for backend and worker.
- GitHub for version control.

Do not introduce additional infrastructure without a clear technical justification and approval.

## 5. Core Architectural Principles

1. Use a modular monolithic architecture.
2. Keep frontend and backend separate.
3. Use FastAPI for backend APIs.
4. Use a separate Python worker process for background processing.
5. Use PostgreSQL-backed job management initially.
6. Keep original recordings in private Supabase Storage.
7. Keep the original transcript as the source of truth.
8. Preserve transcript timestamps and speaker references throughout processing.
9. Use structured JSON outputs for AI-generated knowledge.
10. Validate AI outputs using deterministic backend logic.
11. Make processing asynchronous.
12. Implement stage-based retries and avoid repeating successful expensive operations.
13. Keep all API credentials on the backend.
14. Use Row Level Security for user-owned data.

## 6. Knowledge Organization Model

The knowledge hierarchy should support:

- Overall recording overview.
- Main topics.
- Subtopics.
- Detailed explanations.
- Facts.
- Decisions.
- Questions.
- Action items.
- Supporting transcript excerpts.

Topics must support parent-child relationships.

Knowledge items must reference actual transcript segments through explicit evidence relationships.

Never invent:

- Transcript excerpts.
- Timestamps.
- Speaker identities.
- Decisions.
- Facts.
- Evidence references.

When evidence is insufficient, represent uncertainty instead of generating unsupported conclusions.

## 7. AI Integration Rules

Sarvam is a central component of Kathayantra.

Use Saaras V4 for transcription and Sarvam 105B for knowledge generation and question answering.

Before implementation:

- Verify current official API documentation.
- Verify model identifiers.
- Verify endpoints and request formats.
- Verify supported languages and formats.
- Verify API limitations and pricing.
- Verify the installed SDK's compatibility.

Never invent API endpoints, SDK methods or request schemas.

Do not send entire long transcripts repeatedly to the LLM.

Use manageable transcript chunks, contextual overlap and a global merging process.

Keep AI prompts versioned and reusable.

Cache successful processing results.

Track API usage wherever possible.

## 8. Evidence and Reliability Rules

The transcript is the source of truth.

Every extracted knowledge item should reference one or more valid transcript segment IDs.

Every question-answering response must be grounded in retrieved transcript evidence.

The backend must validate evidence IDs against the database.

The model must not be trusted to generate authoritative timestamps.

Resolve timestamps and speaker information from stored transcript records.

If the model cannot establish an answer, return an explicit insufficient-evidence response.

## 9. Coding Standards

### General

- Prefer simple and readable implementations.
- Follow existing project conventions.
- Use meaningful filenames and variable names.
- Avoid duplicated business logic.
- Keep modules focused on a single responsibility.
- Handle errors explicitly.
- Add tests for important business logic.
- Do not introduce abstractions without a real need.

### Frontend

- Use `.jsx` and `.js` files.
- Do not introduce `.tsx` or `.ts` files.
- Use reusable components.
- Keep API communication in service modules.
- Separate UI state from server state.
- Use ESLint and Prettier.
- Follow the approved design system.

### Backend

- Use Pydantic schemas for request and response validation.
- Separate API routes, services, repositories and processing logic.
- Keep Sarvam integrations inside dedicated service modules.
- Use `supabase/migrations/` as the sole source of truth for database schema migrations, constraints, RLS policies, and Storage policies. Do not use Alembic.
- Use Ruff for linting and formatting.
- Use Pytest for testing.
- Keep credentials in environment variables.

## 10. Documentation Requirements

Maintain these documents:

- `README.md`: Project overview and setup instructions.
- `AGENTS.md`: Development agent instructions.
- `docs/PRODUCT_CONTEXT.md`: Product vision, scope and users.
- `docs/ARCHITECTURE.md`: System architecture and data flow.
- `docs/DATABASE_SCHEMA.md`: Tables, relationships, constraints and indexes.
- `docs/API_SPECIFICATION.md`: Backend endpoints and contracts.
- `docs/AI_INTEGRATION.md`: Sarvam APIs, models and prompts.
- `docs/PROCESSING_PIPELINE.md`: Audio processing stages and job lifecycle.
- `docs/DEVELOPMENT_PLAN.md`: Phases, milestones and dependencies.
- `docs/DESIGN_SYSTEM.md`: Visual design rules and component guidelines.
- `docs/TECHNICAL_DECISIONS.md`: Approved decisions and their rationale.
- `docs/PROJECT_STATUS.md`: Current progress, completed work and blockers.

Create additional documents only when they provide genuine value.

### Documentation maintenance

When a feature is implemented:

1. Update the relevant architecture or technical document if necessary.
2. Update API specifications when contracts change.
3. Update database documentation when schemas change.
4. Update project status.
5. Record important architectural decisions.

Never claim a feature is implemented merely because documentation describes it.

Clearly distinguish:
- Proposed.
- Approved.
- Implemented.
- Tested.
- Deployed.

## 11. Development Workflow

Work in small, verifiable phases.

For each phase:

1. Explain the objective.
2. Inspect relevant existing files.
3. Identify the required changes.
4. Explain implementation decisions.
5. Implement only the approved scope.
6. Run relevant tests and lint checks.
7. Report actual results.
8. Update documentation.
9. Suggest a meaningful Git commit message.

Do not move to the next phase while critical issues remain unresolved.

Do not make large unrelated changes.

Do not overwrite existing project files without inspecting them first.

## 12. Current Project Status

The project is in its initial setup stage.

Known environment:

- Windows 11.
- Node.js 24.13.1.
- npm 11.8.0.
- Python 3.14.3.
- Git 2.53.0.
- Supabase CLI 3.5.0.
- Docker 29.7.2.

Frontend:

- React + Vite project scaffold has been created.
- ESLint was selected during project initialization.
- Frontend dependency installation is in progress.

Backend:

- Not yet initialized.

Database:

- Supabase project and schema configuration are not yet verified.

AI integration:

- Sarvam credentials and API access are not yet configured.

Do not assume that a dependency, service or integration works merely because it appears in a proposed architecture.

Inspect the actual repository and verify its current state.

## 13. Current Immediate Assignment

Your first assignment is PROJECT FOUNDATION AND DOCUMENTATION.

Do not start implementing product features.

First:

1. Inspect the entire existing repository.
2. Inspect package.json, Vite configuration, ESLint configuration and existing source files.
3. Inspect available backend and Supabase directories.
4. Identify which dependencies are already installed.
5. Identify missing or conflicting setup.
6. Read all existing project instructions and documentation.

Then create or update the documentation listed in Section 10.

For architecture, database schema, API contracts and processing pipeline:

- Use the approved decisions in this file.
- Clearly identify unresolved decisions.
- Verify external API capabilities using official documentation.
- Do not fabricate implementation details.
- Identify technical risks and dependencies.

For UI and design:

- Wait for the user to provide the logo, color palette, typography, visual references and specific UI requirements.
- Do not invent a complete visual design system.
- Create a placeholder design system document that identifies pending inputs.

After completing the documentation:

1. Provide a summary of files created or updated.
2. Highlight unresolved architectural questions.
3. Report any inconsistencies found in the repository.
4. Provide a proposed implementation sequence.
5. Wait for user approval before beginning implementation.

**Important: Do not start coding application features during this assignment.**

## 14. Decision Authority

The user owns product and architecture decisions.

You may recommend improvements, identify problems and propose alternatives.

However:

- Do not silently replace approved technologies.
- Do not change the product vision.
- Do not expand the MVP scope without approval.
- Do not add infrastructure simply because it is popular.
- Explain material trade-offs before changing architecture.

Your goal is to help build a reliable, maintainable and demonstrable Kathayantra MVP within the hackathon timeline.

