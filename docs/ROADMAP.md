# Alfred Roadmap

**Last Updated:** 2026-02-10

---

## Documentation Structure

| Path | Purpose | Update Frequency |
|------|---------|------------------|
| [../CLAUDE.md](../CLAUDE.md) | System constitution (stable) | Rarely |
| [../skills/](../skills/) | Agent-scoped context | When patterns change |
| [architecture/overview.md](architecture/overview.md) | Architecture index + pipeline diagram | Major changes |
| [architecture/core-domain-architecture.md](architecture/core-domain-architecture.md) | Two-package split, DomainConfig protocol | Protocol changes |
| [architecture/core-public-api.md](architecture/core-public-api.md) | Entry points, extension points, extraction | API changes |
| [architecture/domain-implementation-guide.md](architecture/domain-implementation-guide.md) | How to build a new domain | Protocol changes |
| [architecture/crud-and-database.md](architecture/crud-and-database.md) | CRUD executor, middleware, filters | CRUD changes |
| [architecture/sessions-context-entities.md](architecture/sessions-context-entities.md) | SessionIdRegistry, entity lifecycle, context | Context changes |
| [architecture/pipeline-stages.md](architecture/pipeline-stages.md) | Graph nodes, routing, state shape | Pipeline changes |
| [architecture/prompt-assembly.md](architecture/prompt-assembly.md) | Template loading, injection, domain overrides | Prompt changes |
| [architecture/capabilities.md](architecture/capabilities.md) | User-facing capabilities | Feature changes |
| [specs/onboarding-spec.md](specs/onboarding-spec.md) | User onboarding | Onboarding changes |
| [specs/post-onboarding-education-spec.md](specs/post-onboarding-education-spec.md) | Home dashboard, capabilities, nudging | Post-onboarding changes |
| [specs/session-persistence-spec.md](specs/session-persistence-spec.md) | Session timeout, resume flow | Session changes |
| [bridge/alfred-domain-design-guide.md](bridge/alfred-domain-design-guide.md) | Cross-project LLM handoff for domain design | Domain design changes |

---

## Active Work

| Area | Status | Description | Spec |
|------|--------|-------------|------|
| FPL Domain Design | In Progress | FPL agent producing initial domain spec (entities, subdomains, CRUD patterns) | [bridge/alfred-domain-design-guide.md](bridge/alfred-domain-design-guide.md) |
| FPL Domain Implementation | Blocked (waiting on spec) | Scaffold `alfred_fpl/` package, validate DomainConfig protocol | [domain-implementation-guide.md](architecture/domain-implementation-guide.md) |
| DomainConfig Restructure | Deferred | Phase 5c: DomainSpec (data) + DomainBehavior (protocol). Deferred until FPL validates current protocol. | [core-domain-architecture.md](architecture/core-domain-architecture.md) |

### Core Extraction Readiness

Core → standalone `pip install alfred` extraction. Blocked on FPL MVP proving multi-domain works.

| Remaining Blocker | Effort | Notes |
|-------------------|--------|-------|
| `db/__init__.py` shim imports `alfred_kitchen.db.client` | Small | Remove shim, callers use domain adapter |
| `config.py` shim imports `alfred_kitchen.config` | Small | Remove shim, callers import kitchen directly |
| `parent_recipe_id` edge case in `id_registry.py:823` | Trivial | Move to kitchen's FK mapping |
| Single `pyproject.toml` | Small | Split into 3 (core, kitchen, FPL) |

Phase 3 refactoring (act.py, id_registry.py kitchen-specific code) is **complete** — all delegation to DomainConfig verified working.

### Target End-State (Post FPL MVP)

Three independent projects:
1. **`alfred-core`** — Standalone pip package. Orchestration engine, no domain knowledge.
2. **Personal assistant** (kitchen + coach) — Product using alfred-core. Own Supabase, own frontend, own deployment.
3. **FPL site** — Separate product using alfred-core. Own Supabase, own frontend, own deployment.

---

## Recently Completed

### 2026-02-10: FPL Domain Design + Dev Environment Setup

Bridge document and dev environment updates to support multi-domain development.

- **Bridge Document** (`docs/bridge/alfred-domain-design-guide.md`)
  - ~750 line guide teaching Alfred's domain model to external LLM agents
  - Covers: subdomains, entities, all 6 operation types, linked tables, modes, multi-turn, personas, 13 deliverables (0-12)
  - Uses kitchen as worked example throughout
  - Key architectural decisions documented: GENERATE as render step, Reply as insight commentator, smart READs via RPCs, ANALYZE tool-calling future path
  - Corrected: scope_config is dead code → SUBDOMAIN_REGISTRY controls table access

- **Skills & CLAUDE.md Updates**
  - `CLAUDE.md` — Added multi-domain paragraph, bridge doc reference, domain-specific skill warnings
  - `skills/backend/SKILL.md` — Rewritten as domain-agnostic (CRUD patterns, DatabaseAdapter, middleware hooks)
  - `skills/backend/kitchen.md` — Original kitchen-specific backend skill preserved
  - `skills/orchestration/SKILL.md` — Subdomain section made domain-agnostic, added prompt-assembly.md reference

- **Dead Code Identified**
  - `scope_config` / `get_scope_config()` — defined in DomainConfig, implemented in kitchen, never called by any pipeline node
  - `get_scope_for_subdomain()` in schema.py — zero invocations
  - Table access controlled by `SUBDOMAIN_REGISTRY` only

### 2026-02-08: Architecture Documentation — Full Rewrite

7 new architecture docs covering the two-package structure after the domain abstraction refactoring.

- **Tier 1 — Internals:**
  - [crud-and-database.md](architecture/crud-and-database.md) — CRUD executor, DatabaseAdapter, middleware, filter system
  - [sessions-context-entities.md](architecture/sessions-context-entities.md) — SessionIdRegistry, entity lifecycle, context builders
  - [pipeline-stages.md](architecture/pipeline-stages.md) — Graph nodes, routing, state shape, contracts
  - [prompt-assembly.md](architecture/prompt-assembly.md) — Template loading, injection.py, domain overrides

- **Tier 2 — Architecture:**
  - [core-domain-architecture.md](architecture/core-domain-architecture.md) — Two-package split, DomainConfig (66 methods), import boundary
  - [core-public-api.md](architecture/core-public-api.md) — Entry points, capabilities, extension points, extraction path
  - [domain-implementation-guide.md](architecture/domain-implementation-guide.md) — Step-by-step guide with FPL worked example

- **Tier 3 — Updates:**
  - [overview.md](architecture/overview.md) — Rewritten as 30-line index page
  - `context-and-session.md` — Merged into sessions-context-entities.md, deleted
  - [CLAUDE.md](../CLAUDE.md) — Updated with two-package structure
  - [ROADMAP.md](ROADMAP.md) — Updated documentation table, Phase 4 completion
  - [README.md](../README.md) — Rewritten for current architecture

### 2026-02-07: Domain Abstraction Phase 4 — Package Extraction

Alfred split into two installable packages: `alfred` (core) and `alfred_kitchen` (domain).

- **Phase 4a: Structural Prerequisites**
  - Prompt templates relocated: `prompts/` → `src/alfred/prompts/templates/`
  - Profile builder abstracted: `get_user_profile()`, `get_domain_snapshot()` on DomainConfig
  - DatabaseAdapter protocol: `db/adapter.py` — thin wrapper with `table()` and `rpc()`
  - Config split: `CoreSettings` (core) vs `KitchenSettings` (extends core)
  - Domain factory: strict `register_domain()` / `get_current_domain()` with no auto-import fallback

- **Phase 4b-c: Package Creation + Import Migration**
  - `src/alfred_kitchen/` created with domain/, modes/, tools/, prompts/, web/, db/, background/, models/, recipe_import/
  - ~80 import lines updated (kitchen-to-kitchen internal imports)
  - `alfred_kitchen/__init__.py` auto-registers `KITCHEN_DOMAIN` at import time

- **Phase 4d: Integration & Deployment Sweep**
  - Fixed string-based module paths (uvicorn, Dockerfile, Procfile)
  - Fixed onboarding and script imports
  - All entry points verified: CLI, server, cook mode, brainstorm mode

- **Refactoring plan:** See extraction plan in `.claude/plans/`

### 2026-02-01: Post-Onboarding Education System — Home Dashboard + Capabilities

New users now land on a Home Dashboard instead of the About page after onboarding. Smart nudging guides them through first actions based on kitchen state.

- **Home Dashboard** (`/home`) — `frontend/src/components/Views/HomeView.tsx`
  - Stat cards: recipes, pantry, shopping, meals, tasks (from existing CRUD endpoints)
  - Smart nudge cards with priority logic (recipes → pantry → meal plan → shopping)
  - Recipe nudge: "Ask Alfred to Create" (primary, chat-first) + "Import from URL" (secondary, RecipeImportModal)
  - Pantry nudge: frames inventory as fuel for better suggestions
  - Time-of-day greeting

- **Capabilities Page** (`/capabilities`) — `frontend/src/components/Views/CapabilitiesView.tsx`
  - 6 anchored sections: recipes, pantry, meal planning, shopping, cook mode, @mentions
  - Deep-linkable via URL hash (e.g., `/capabilities#meal-planning`)
  - "Try asking Alfred" prompts per section with chat prefill navigation

- **Chat Prompt Prefill** — `ChatView.tsx`
  - `location.state.prefillPrompt` mechanism for navigating to chat with pre-written prompt
  - Prompt prefilled but not auto-sent (user can edit before sending)

- **Routing + Navigation Changes**
  - Post-onboarding redirect: `/about` → `/home`
  - Catch-all: `/` → `/home`
  - Home + Capabilities added to sidebar, hamburger menu, BrowseDrawer
  - Logo (desktop + mobile) now clickable → `/home`
  - About page simplified: scrollytelling + @mentions sections removed, link to `/capabilities` added

- **No backend changes.** All data from existing `/api/entities/{table}` endpoints.

- **Spec:** [specs/post-onboarding-education-spec.md](specs/post-onboarding-education-spec.md)

### 2026-01-28: Job Durability Phase 2.5 + 3 — Background Execution

Workflows survive client disconnects. Phone lock, network blip, or app switch no longer kills Alfred mid-response.

- **Phase 2.5: Jobs Table** (`migrations/030_jobs_table.sql`, `src/alfred/web/jobs.py`)
  - `jobs` table tracks request lifecycle (pending → running → complete → failed)
  - Single-owner module: `create_job`, `start_job`, `complete_job`, `fail_job`, `acknowledge_job`
  - Recovery endpoints: `GET /api/jobs/active`, `GET /api/jobs/{id}`, `POST /api/jobs/{id}/ack`

- **Phase 3: Background Execution** (`src/alfred/web/background_worker.py`)
  - Workflow runs in `asyncio.create_task` — decoupled from SSE request lifecycle
  - SSE stream is an observer reading from `asyncio.Queue`, not the executor
  - `CancelledError` handler: client disconnect logs info, background task continues
  - Events relayed via queue; if queue fills (client too slow), events dropped gracefully

- **Frontend Recovery**
  - `App.tsx`: checks `GET /api/jobs/active` on load, recovers missed responses
  - `ChatView.tsx`: tracks `job_id` from SSE, polls on disconnect, acknowledges on receive
  - "Alfred is still working..." indicator during job recovery

- **Spec:** [ideas/job-durability-spec.md](ideas/job-durability-spec.md)

### 2026-01-27: Session Persistence Phase 2 — Database Persistence

Conversation state now survives server restarts via DB persistence with single-point-of-mutation architecture.

- **`commit_conversation()`** — Single function for all conversation state mutations (timestamps + cache + DB save)
  - Replaced scattered `touch_session()` + cache write + `save_to_db()` calls across 4 endpoints
  - `touch_session()` removed entirely (absorbed into `commit_conversation()`)
  - `_save_to_db()` and `_ensure_metadata()` made private

- **`conversations` table** (`migrations/029_conversations_table.sql`)
  - JSONB state column + separate timestamp columns
  - RLS enforced, auto-update trigger on `last_active_at`
  - `load_conversation_from_db()` merges column timestamps into dict

- **Bug Fixes**
  - RLS edge case returning None (defensive check)
  - `last_active_at` null from API (was only selecting JSONB, not columns)
  - `context_updated` event overwriting state without save

- **Engineering Skills Created**
  - `skills/backend/session-architecture.md` — `commit_conversation()` contract
  - `skills/code-review-checklist.md` — DRY, single point of mutation, schema sync

- **Spec:** [specs/session-persistence-spec.md](specs/session-persistence-spec.md)

### 2026-01-26: Recipe Import from URL

Import recipes from external websites with LLM-powered ingredient parsing.

- **Backend: Extraction Pipeline** (`src/alfred/recipe_import/`)
  - `extract_recipe()` - Tries recipe-scrapers (400+ sites), falls back to JSON-LD
  - `parse_and_link_ingredients()` - LLM parses raw strings into structured data
  - Dynamic schema injection via `get_table_schema()` for future-proofing
  - Auto-links parsed ingredients to master ingredients DB via `lookup_ingredient()`

- **Backend: New Endpoints**
  - `POST /api/recipes/import` - Extract recipe from URL, return preview
  - `POST /api/recipes/import/confirm` - Save reviewed recipe to database

- **Frontend: Import Wizard** (`frontend/src/components/Recipe/`)
  - `RecipeImportModal` - URL input with extraction status
  - `RecipePreviewForm` - Editable preview with structured ingredients
  - `ImportFallback` - Chat fallback when extraction fails
  - Responsive design: stacked layout on mobile, horizontal on desktop

- **LLM Ingredient Parsing** (gpt-4.1-mini)
  - Extracts: name (canonical), quantity, unit, notes (prep instructions), is_optional
  - "to taste" NOT marked optional (flexible amount ≠ optional)
  - Only explicit "optional", "if desired" triggers `is_optional: true`

- **Context Injection Updates** (`injection.py`, `schema.py`)
  - `source_url` now visible in recipe context
  - `notes`, `is_optional` visible in recipe_ingredients context
  - Semantic notes guide AI on proper ingredient handling

- **Tests:** 35 unit tests for extraction and normalization

- **Spec:** [ideas/Recipe Import Feature Specification.txt](ideas/Recipe%20Import%20Feature%20Specification.txt)

### 2026-01-26: Session Management Phase 1 - Timeout + Resume Prompt

Session timeout and resume flow for returning users.

- **Backend: Session Module** (`src/alfred/web/session.py`)
  - `get_session_status()` - Returns active/stale/none based on timestamps
  - `touch_session()` - Updates last_active_at on each chat request
  - `create_fresh_session()` - Initializes conversation with session metadata
  - `is_session_expired()` - Checks 24h expiration threshold

- **Backend: New Endpoint**
  - `GET /api/conversation/status` - Returns session status with preview
  - Auto-clears expired sessions (>24h)

- **Frontend: ResumePrompt Component**
  - Dismissible modal shown after 30 min inactivity
  - Shows last message preview and relative time
  - [Resume] continues with backend context, [Start Fresh] resets

- **Bug Fix: New Chat Button**
  - `handleNewChat` now calls `/api/chat/reset` (was only clearing frontend)

- **Configurable Timeouts** (`config.py`)
  - `session_active_timeout_minutes: 30`
  - `session_expire_hours: 24`

- **Spec:** [specs/session-persistence-spec.md](specs/session-persistence-spec.md)

### 2026-01-25: Streaming Architecture Phase A - Active Context Events

Rich entity metadata now flows from SessionIdRegistry to frontend via streaming events.

- **Backend: SessionIdRegistry**
  - `get_active_context_for_frontend()` - Returns active entities with full metadata
  - `_last_snapshot_refs` field enables "+N new" change tracking between events
  - Metadata includes: ref, type, label, action, turnCreated, turnLastRef, isGenerated, retentionReason

- **Backend: Streaming Events**
  - `active_context` event emitted after Understand, Act steps, Act Quick, Reply
  - `done` event includes final `active_context` payload
  - Change tracking shows which entities were added since last event

- **Frontend: ActiveContextDisplay Component**
  - Collapsible inline display showing "AI Context (Turn N)"
  - Action-aware badges: read (gray), created (green), generated (amber), linked (blue), updated (cyan)
  - User action styles: mentioned:user, created:user, updated:user
  - "+N new" indicator with pulse animation for entities added this phase
  - Clickable entities navigate to relevant views

- **Shared Types**
  - `types/chat.ts` - ActiveContext, ActiveContextEntity interfaces

- **Spec:** [../CLAUDE.plans/fluffy-mixing-sun.md](../CLAUDE.plans/fluffy-mixing-sun.md)

### 2026-01-25: Streaming Architecture Phase B - Inline Progress Display

Full visibility into Alfred's execution with inline progress, tool calls, and context updates.

- **Backend: New Events**
  - `think_complete` event with goal and step count
  - `step_complete` now includes `tool_calls` array (tool, table, count)
  - `_extract_tool_calls()` helper in workflow.py

- **Frontend: StreamingProgress Component**
  - Replaces ProgressTrail with phase-aware display
  - Shows: Understanding → Planning (goal + steps) → Act steps → Response
  - Inline tool call display: `read(inventory) → 12 items`
  - Inline ActiveContextDisplay after each phase
  - State machine pattern (`createInitialPhaseState`, `updatePhaseState`)

- **ChatView Refactor**
  - Phase-based state tracking instead of simple progress array
  - All events routed through `updatePhaseState`
  - Quick Mode vs Plan Mode rendering

- **Legacy Cleanup**
  - Removed EntityCard component (replaced by ActiveContextDisplay)
  - Removed legacy entity tracking from ChatView

- **Spec:** [../CLAUDE.plans/fluffy-mixing-sun.md](../CLAUDE.plans/fluffy-mixing-sun.md)

### 2026-01-25: Schema-Driven CRUD + User Context Integration

Full CRUD across all subdomains with AI context awareness.

- **Phase 1-2: Schema-Driven UI Infrastructure**
  - Backend: Schema API (`/api/schema/*`), Entity CRUD (`/api/entities/*`)
  - Frontend: `useSchema` hooks, `FieldRenderer`, `EntityForm`, `EntityFormModal`
  - Custom editors: `IngredientsEditor`, `StepsEditor`, `RecipePicker`, `MealPlanPicker`

- **Full CRUD for All Subdomains**
  | View | Create | Update | Delete |
  |------|--------|--------|--------|
  | Inventory | ✅ | ✅ | ✅ |
  | Shopping | ✅ | ✅ | ✅ |
  | Tasks | ✅ | ✅ | ✅ |
  | Recipes | ✅ | ✅ | ✅ |
  | Meal Plans | ✅ | ✅ | ✅ |

- **Phase 3a: UI Changes → SessionIdRegistry**
  - `ChatContext` with `pushUIChange()` tracks frontend CRUD
  - `register_from_ui()` method registers UI-created entities
  - UI changes sent with next chat message, injected into `turn_step_results`

- **Phase 3b: @-Mention Autocomplete**
  - `/api/context/entities` search endpoint
  - Frontend autocomplete dropdown in `ChatInput`
  - Format: `@[Label](type:uuid)` → AI receives full entity data

- **Phase 3d: Prompt Optimization**
  - Action tags: `[created:user]`, `[updated:user]`, `[mentioned:user]`, `[read]`, `[linked]`
  - Turn numbers in entity context (e.g., `T5` for turn 5)
  - 5-line legend added to Act/Think/Understand prompts

- **Spec:** [ideas/vision-feasibility-assessment.md](ideas/vision-feasibility-assessment.md) — Implementation plan

### 2026-01-24: V9 Unified Context API for Generated Entities
- **Tier 1:** Generated entities treated like DB entities
  - `get_entity_data(ref)` — single source of truth for entity data availability
  - `update_entity_data(ref, content)` — unified modification API
  - Read rerouting uses unified method (removed `startswith("gen_")` checks)
- **Tier 2:** Centralized history/turn logic
  - Entity tier logic unified in entity.py
  - ThinkContext aligned with entity.py patterns
- **Tier 2b:** Reply bug fix → true unification
  - Reply now has access to `pending_artifacts` (same view as Think/Act)
  - All nodes see same generated content
- **Tier 3:** Act injection fix
  - `injection.py` now injects `## 5. Generated Data` for write/generate/analyze (was write-only)
  - Fixes "No data to analyze" bug when Act tries to reason about generated content
- **Tier 4:** Think prompt - multi-entity operations
  - Added guidance for compare/match/diff operations requiring multiple data sources
  - Think must verify ALL sources are in context before planning `analyze`
- **Spec:** [archive/pr-unified-context-api.md](archive/pr-unified-context-api.md) — Full PR documentation

### 2026-01-23: Context API Migration
- Unified naming convention: `build_{node}_context()` for all nodes
- Migrated Understand, Think to use builders.py
- Act uses `build_act_entity_context()` (lives in act.py due to SessionIdRegistry dependencies)
- Removed legacy formatters from id_registry.py
- **Spec:** [specs/context-api-spec.md](specs/context-api-spec.md) — Migration Path section

### 2026-01-22: Onboarding Flow
- Auto-apply preferences during onboarding
- Preferences view for users
- **Spec:** [specs/onboarding-spec.md](specs/onboarding-spec.md)

### Earlier: V8 Architecture
- Google OAuth + Supabase Auth
- Database-enforced RLS
- SessionIdRegistry as single source of truth
- Three-layer context model (Entity, Conversation, Reasoning)

---

## Backlog

### Core Platform
- [ ] Observability: structured logging, metrics, prompt cost tracking
- [ ] Core extraction: remove 2 shims, split pyproject, publish `alfred-core`
- [ ] Remove dead code: `scope_config`, `get_scope_for_subdomain()`
- [ ] Domain-onboarding skill (after first FPL spec round-trip)
- [ ] Eval framework: spec validation tests, conversation regression

### Kitchen Domain
- [ ] Recipe scaling (multiply servings, adjust ingredients)
- [ ] Meal plan templates (weekly patterns)
- [ ] Shopping list grouping by store section
- [ ] Ingredient substitution suggestions

### FPL Domain
- [ ] Entity definitions + subdomain structure (from FPL agent spec)
- [ ] Database schema + Supabase project
- [ ] CRUD middleware (result capping for large reference tables)
- [ ] Smart RPCs (pre-aggregated player queries)
- [ ] Prompt layer (personas, examples, GENERATE-as-render)
- [ ] Frontend: visualization artifact renderers (tables, charts)

### Low Priority / Ideas
- [ ] Voice input support
- [ ] Multi-user households (shared pantry)
- [ ] Nutritional information integration
- [ ] ANALYZE tool-calling (sandboxed Python execution)

---

## How to Use This File

**Starting new work:**
1. Move item from Backlog → Active Work
2. Create spec in `docs/` if needed
3. Update status as you progress

**Completing work:**
1. Move from Active Work → Recently Completed with date
2. Update relevant spec's status section
3. Update CLAUDE.md if system behavior changed

**Session handoff:**
- This file is the entry point for "what's happening"
- Specs have implementation details
- CLAUDE.md has operational knowledge
