# CLAUDE.md

This file defines Alfred's stable boundaries and non-negotiable constraints.
For implementation details, see `docs/` and `skills/`.

## What Alfred Is

Alfred is a LangGraph-based multi-agent assistant, split into two Python packages:

- **`alfred`** (core) — Domain-agnostic orchestration engine: pipeline, entity tracking, CRUD execution, prompt assembly, conversation memory
- **`alfred_kitchen`** (domain) — Kitchen-specific implementation: entities, subdomains, prompts, database adapter, bypass modes

Core never imports kitchen. Kitchen imports core freely. New domains implement `DomainConfig` and call `register_domain()`.

**Multi-domain:** Core is fully domain-agnostic. Kitchen is the reference implementation. New domains follow the same pattern: create a new package, implement `DomainConfig`, register it.

- **`alfred_fpl`** (FPL domain) — Fantasy Premier League data companion. 11 entities, 6 subdomains, separate Supabase instance (`fpl/.env`). Build status tracked in `docs/fpl/ROADMAP.md`. Skill context in `skills/fpl/SKILL.md`.

See `docs/bridge/alfred-domain-design-guide.md` for the design-level guide used to spec new domains, and `docs/architecture/domain-implementation-guide.md` for the implementation walkthrough.

**Core Principle:** Deterministic systems manage state. LLMs interpret and decide. The CRUD layer + SessionIdRegistry own entity lifecycle; LLMs reason over that state.

---

## System Boundaries

### Data Integrity Guarantees

- All entity lifecycle changes are deterministic (CRUD layer owns state)
- LLMs never see UUIDs (SessionIdRegistry translates to simple refs like `recipe_1`)
- Generated content (`gen_*` refs) requires explicit user approval before persistence
- Database-enforced RLS via Supabase Auth (no application-level trust)

### Public API Surface

- `POST /api/chat` — Main conversational endpoint
- `GET/POST/PUT/DELETE /api/{entity_type}/*` — Schema-driven CRUD
- `POST /api/onboarding/*` — User setup flow

All endpoints require valid JWT in `Authorization: Bearer <token>` header.

### Non-Negotiable Constraints

- Never expose UUIDs to LLM prompts
- Never auto-save generated content without user confirmation
- Never bypass RLS (always use `get_client()`, never raw DB access)
- Never commit secrets (.env, credentials) to version control
- Never duplicate state mutation logic — use single commit functions (`commit_conversation()`, `save_session()`)
- Never write directly to shared caches — always go through the owning function
- Review `skills/code-review-checklist.md` before proposing changes to state management or API contracts

---

## Development Commands

```bash
# Setup
python -m venv .venv
.venv\Scripts\activate  # Windows
pip install -e ".[dev]"

# Run
alfred health     # Check configuration
alfred chat       # Interactive CLI
alfred serve      # FastAPI server on :8000

# Frontend
cd frontend
npm install
npm run dev       # Vite dev server

# Quality
pytest            # All tests
ruff check src/   # Lint
ruff format src/  # Format
mypy src/         # Type check
```

---

## Migration & Breaking Changes

Before making changes that affect:

| Area | Action |
|------|--------|
| Database schema | Create numbered migration in `migrations/` |
| API contracts | Update `docs/architecture/capabilities.md` |
| Prompt structure | Update relevant `docs/prompts/*.md` |
| Entity lifecycle | Update `docs/architecture/sessions-context-entities.md` |

---

## Documentation Hierarchy

| Path | Purpose | Audience |
|------|---------|----------|
| `docs/architecture/overview.md` | Architecture index + pipeline diagram | All agents |
| `docs/architecture/core-domain-architecture.md` | Two-package split, DomainConfig protocol | All agents |
| `docs/architecture/core-public-api.md` | Entry points, extension protocols, extraction path | Implementers |
| `docs/architecture/domain-implementation-guide.md` | How to build a new domain | Implementers |
| `docs/architecture/` (4 internals docs) | CRUD, sessions, pipeline, prompts | Deep-dive |
| `docs/bridge/` | Domain design guides for cross-project LLM handoff | Domain designers |
| `skills/frontend/` | UI development context (**kitchen-specific**) | Frontend agents |
| `skills/backend/` | CRUD patterns (core) + kitchen specifics | Backend agents |
| `skills/orchestration/` | LLM node behavior, pipeline stages | Orchestration agents |
| `skills/fpl/SKILL.md` | FPL domain overview, guardrails, key references | FPL agents |
| `skills/fpl/domain-architect.md` | DomainConfig contract, Kitchen mapping, middleware reqs | FPL build agents |
| `skills/fpl/prompt-engineer.md` | Prompt assembly, pipeline stages, FPL voice | FPL prompt agents |
| `docs/fpl/execution_plan.md` | FPL build phases, sequencing, agent roles | FPL project |
| `docs/fpl/ROADMAP.md` | FPL task tracker with completion rationale | FPL project |
| `docs/fpl/phase0-decisions.md` | Resolved architectural questions (3 Qs, code evidence) | FPL project |
| `docs/fpl/core-findings.md` | Core limitations found during FPL build | Core roadmap |
| `docs/fpl/implementation-notes.md` | FPL build decisions + spec deviations | FPL project |
| `docs/specs/` | Feature specifications | Implementers |
| `docs/ideas/` | Brainstorming, vision | Designers |
| `docs/ROADMAP.md` | Active work, backlog | All |
