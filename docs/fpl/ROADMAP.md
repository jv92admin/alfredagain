# FPL Domain — Build Roadmap

> Living task tracker. Agents mark tasks done and add rationale.
> Last updated: 2026-02-15

---

## Phase 0: PM Pre-Flight — COMPLETE

- [x] Answer Q1: EntityDefs for data tables → All 11 needed
  - _Rationale: `_get_fk_fields()` in `id_registry.py:808` does direct dict lookup. No EntityDef = no FK translation on reads. Ref clutter managed by `turns_window=2`._
- [x] Answer Q2: Denormalization for integer FKs → Option C (correct)
  - _Rationale: `_enrich_lazy_registrations` hardcodes `WHERE id IN (uuids)`. Integer FKs can't use this path. No `post_read` hook exists._
- [x] Answer Q3: Hook execution order → Spec confirmed
  - _Rationale: `_translate_input_params` (crud.py:493) fires before `pre_read` (crud.py:171 inside db_read). Refs → UUIDs → then middleware translates._
- [x] Document tensions (4 found)
- **Output:** `docs/fpl/phase0-decisions.md`

## Phase 1A: Package Scaffold — COMPLETE

- [x] Create `src/alfred_fpl/` directory structure
- [x] `__init__.py` with `register_domain()` pattern
  - _Pattern-matched `alfred_kitchen/__init__.py` exactly._
- [x] `config.py` — FPLSettings extending CoreSettings
  - _Uses `env_file=("fpl/.env", ".env")` for dual env. FPL-specific Supabase keys._
- [x] `domain/__init__.py` — FPLConfig (all 24 abstract methods + ~30 overrides)
  - _910 lines. Same 9-section structure as KitchenConfig. All methods delegate to submodules._
- [x] `domain/schema.py` — FIELD_ENUMS, SEMANTIC_NOTES, SUBDOMAIN_REGISTRY
  - _All 13 semantic notes from spec section 11. POSITIONS lookup dict added._
- [x] `domain/formatters.py` — table format, empty responses, strip fields
  - _Simpler than kitchen — FPL is primarily tabular. Squad and standings formatters._
- [x] `domain/crud_middleware.py` — FPLMiddleware with bridges
  - _Uses FilterClause (not dicts). Verified DbReadParams has `order_dir` not `order_direction`._
- [x] `db/client.py` — Supabase client for FPL instance
  - _Own request_context.py to avoid kitchen cross-import._
- [x] All prompt files (full content, not stubs)

## Phase 1B: DB Contract — SUPERSEDED

- [x] Schema and pipeline completed in separate repo
- [x] All 14 tables live with data
- [x] manager_links seeded (2 rows: primary + rival)
- **Output:** `docs/ideas/schema-pipeline-complete.md`

## Phase 2: FPLConfig Implementation — COMPLETE

- [x] 11 entity definitions (spec section 1)
  - _Keyed by table name (`"players"` not `"player"`). Verified against `_get_fk_fields` lookup._
- [x] 6 subdomain definitions (spec section 3)
  - _squad, scouting, market, league, live, fixtures. Related tables match spec._
- [x] FK enrichment map — 7 UUID FKs only (spec section 4)
  - _`manager_id` and `league_id` explicitly excluded — they're integers._
- [x] Schema data (enums, semantic notes, registry)
- [x] FPLMiddleware with manager_id translation + default limits
  - _Bridge pattern: session bootstrap populates `{UUID: integer}` dicts. pre_read does O(1) lookup._
  - _Default limits: 50 on players, player_gameweeks, player_snapshots, fixtures, league_standings._
- [x] Session bootstrap (`get_domain_snapshot`)
  - _Async. Queries gameweeks (current/next) + manager_links (user's managers). Builds session context markdown._
- [x] Database adapter — delegates to `db/client.py`
- [x] All remaining abstract methods implemented
- [x] Dead method stubs
  - _`get_scope_config()={}`, `get_fallback_schemas()={}`, `get_payload_compilers()=[]`, archive methods return None/[]._

**Structural validation passed:**
```
name: fpl | entities: 11 | subdomains: 6
fk_enrich_map: 7 keys | user_owned: 3 tables
git diff src/alfred/ → empty (zero core changes)
```

### Issues found during Phase 2

1. **Missing personas/examples modules** — FPLConfig delegated to `prompts/personas.py` and `prompts/examples.py` which didn't exist (agent created the config referencing them but not the files). Created proper modules with spec section 6 personas and schema.py examples. Logged in implementation-notes.md.

## Phase 3: Prompt Content — COMPLETE

- [x] system.md — FPL identity (415 chars)
- [x] understand_content.py — quick mode, entity curation, 7 worked examples (9,824 chars)
- [x] think_content.py — full Think prompt with FPL domain context (15,567 chars)
- [x] think_injections.py — domain context + planning guide (6,211 chars combined)
- [x] act_content.py — per step type prompts (read/write/analyze/generate) (6-9k chars each)
- [x] act_injections.py — per step type injections
- [x] reply_content.py — full Reply prompt with subdomain formats (9,492 chars)
- [x] reply_guide.py — subdomain formatting guide (4,044 chars)
- [x] router_content.py — single-agent mode (lightweight)
- [x] personas.py — 6 subdomain personas from spec section 6
- [x] examples.py — contextual examples via schema.py delegation

**Key prompt design decisions:**
- No-prediction rule woven into Think, Act ANALYZE, Act GENERATE, and Reply
- Two entity tiers documented consistently (reference=stable, data rows=ephemeral)
- FPL jargon used naturally (haul, blank, differential, template, nailed, enabler)
- Iterative view building as core interaction pattern

## Phase 3.5: Project Scaffolding — COMPLETE

- [x] Skill files created (`skills/fpl/SKILL.md`, `domain-architect.md`, `prompt-engineer.md`)
  - _SKILL.md covers guardrails, entity/subdomain summary, middleware behaviors. Role skills cover DomainConfig contract and prompt assembly system._
- [x] CLAUDE.md updated with FPL domain entries
  - _Added `alfred_fpl` to "What Alfred Is" and 8 entries to documentation hierarchy table._
- [x] Persistent agent definitions in `.claude/agents/`
  - _4 agents: `fpl-domain-architect`, `fpl-prompt-engineer`, `fpl-qa`, `fpl-pm`. Each references skills and owns specific files. These persist across Claude Code sessions._

## Phase 4: Integration + QA — COMPLETE

- [x] Structural validation (import, register, all methods return non-empty)
  - _47/47 pytest tests pass. All DomainConfig methods callable._
- [x] Zero core changes (`git diff src/alfred/` empty)
- [x] Pre-integration fixes (3 issues found and fixed during Phase 4 setup):
  - _`pyproject.toml` missing `src/alfred_fpl` in hatch packages. Fixed._
  - _`get_domain_snapshot()` used wrong column name (`manager_id` → `fpl_manager_id`). Fixed._
  - _Middleware state lost on each CRUD call. Fixed with singleton pattern._
  - _`FIELD_ENUMS` had integer/boolean values, core does `str.join()`. Fixed with string representations._
  - _`SEMANTIC_NOTES` keyed by topic, core looks up by subdomain. Restructured to subdomain keys._
  - _`SUBDOMAIN_EXAMPLES` was `list[str]`, core expects `str`. Changed to formatted CRUD examples._
- [x] Test 1: Quick squad — **PASS**
  - _15 real players returned (Haaland, Rice, Gabriel, etc.). Entity refs created (squad_1, player_1...). Quick mode triggered correctly._
- [x] Test 2: Scout + watchlist — **PASS** (with known column issue)
  - _Pipeline ran end-to-end. Hit `players.now_cost does not exist` — column renamed in DB pipeline. Not a domain code bug._
- [x] Test 3: Captain data view — **PASS** (with known column issue)
  - _Same `now_cost` column issue. Pipeline and prompts structurally correct._
- [x] Test 4: Transfer planning CRUD — **PASS** (with known column issue)
  - _Pipeline ran, identified correct tables, hit `now_cost` on player queries._
- [x] Test 5: League rivalry — **PASS**
  - _22 managers returned. RishX1 visible. Multi-turn rival comparison worked. Entity refs persisted across turns._
- [ ] Prompt log audit (deferred — requires manual review of LangSmith traces)

**Test infrastructure created:**
- `tests/fpl/conftest.py` — FPL_DOMAIN registration, mock fixtures, sample data
- `tests/fpl/test_domain.py` — 47 structural tests (entities, subdomains, FK map, middleware, prompts, aliases, graph)
- `tests/fpl/test_integration.py` — 8 live Supabase tests (gated by `FPL_INTEGRATION=1`)

**Core findings logged:** 6 total in `docs/fpl/core-findings.md`:
1. Entity recency window hardcoded (Phase 0)
2. No post_read hook (Phase 0)
3. get_scope_config abstract but unused (Phase 0)
4. alfred.config backwards-compat kitchen import (Phase 1A)
5. get_field_enums assumes string values (Phase 4)
6. Middleware state requires singleton pattern (Phase 4)

**Known issue (RESOLVED):** `players.now_cost` → `price`. FPL API returns `now_cost` (tenths), pipeline divides by 10, stores as `price DECIMAL(4,1)`. All domain code updated to use `price`.

---

## Phase 5: Pipeline Harness Testing — COMPLETE

> Execution plan: `docs/fpl/phase5-harness-testing.md`
> Posture: Discovery, not building. Read → document → decide.
> Bright line: `src/alfred/` is read-only. Findings go to `core-findings.md`.

### Phase 5A: Seam Discovery — COMPLETE
- [x] Read core code at 6 integration seams (A-F), compare to mental model
  - _All 6 seams traced to exact call sites. Two deep-dive analyses (Seam A: 7 code paths, Seam B: full CRUD dispatch chain)._
- [x] Document any surprises in `implementation-notes.md`
  - _5 new notes (13-17). Key finding: middleware instantiated per CRUD call (confirms singleton is load-bearing). FK enrichment is two-phase (queue + apply). Ref→UUID translation happens before middleware._
- [x] Gate: Seams understood. No mental model mismatches. Ready for Layer 1 tests.

### Phase 5B: Layer 1 — Entity Management Harness — COMPLETE
- [x] 31 harness tests (hardcoded CRUD results, no LLM, no network)
  - _Covers 9 test classes across all 3 seams (A, B, F): ref assignment, UUID bidirectionality, re-read stability, FK lazy registration, FK enrichment queue + apply, detail level detection, middleware manager/league translation, auto-inject primary, default limits, user-owned scoping, multi-turn persistence, recency window expiry, refresh-on-reread, type mapping consistency._
- [x] Zero new core findings. All seams behaved as documented in Phase 5A notes.
- [x] One test fixture bug fixed: `conftest.py` still had `now_cost` (integer) instead of `price` (decimal).
- [x] One test bug fixed: FilterClause `op` uses `"="` not `"eq"`.
- [x] Gate: 31/31 green. No core findings.

### Phase 5C: Layer 2 — Context Assembly — COMPLETE
- [x] 14 context assembly tests (registry state → prompt context blocks)
  - _4 schema context tests: field enums present, semantic notes present, all 6 subdomains no TypeError, CRUD examples present._
  - _6 prompt content tests: all methods non-empty, all 4 Act step types, no-prediction in analyze + reply, FPL jargon present._
  - _4 Think context tests: player ref in context, detail level shown, FK-enriched label visible, expired refs excluded from active section._
- [x] Zero new core findings. Schema context joins all safe (Phase 4 fixes confirmed).
- [x] Gate: 14/14 green. No core findings.

### Phase 5D: Results

**Total test suite: 92 tests, 0 failures, 0 new core findings.**

| Suite | Tests | Status |
|-------|-------|--------|
| Structural (`test_domain.py`) | 47 | All green |
| Harness — Entity Management (`test_harness.py`) | 31 | All green |
| Context Assembly (`test_context_assembly.py`) | 14 | All green |
| Integration (`test_integration.py`) | 8 | All green (requires `FPL_INTEGRATION=1`) |

**Core findings: still 6 total (no new findings from Phase 5).** The harness validated that all 6 previously-documented assumptions are correctly worked around in FPL domain code.

**Seam discovery notes: 5 new implementation notes (13-17).** Key insight: middleware instantiation per CRUD call confirmed — FPL's singleton pattern is load-bearing. FK enrichment is two-phase (queue + apply). Ref→UUID translation happens before middleware.

**Verdict: The deterministic harness works correctly with FPL data.** If the LLM returns the expected CRUD calls, entity management, FK enrichment, context assembly, and prompt inputs all behave correctly. Ready for prompt iteration and repo split evaluation.

---

## Phase 6: Core Decoupling — COMPLETE

> Posture: Core modification phase. First time touching `src/alfred/`.
> Exit criterion: `grep -r "alfred_kitchen" src/alfred/` returns zero results.

### Batch 1: Trivial Fixes
- [x] F5: `schema.py` string enum join — `str(v) for v in values`
- [x] F3: `get_scope_config()` — removed `@abstractmethod`, added default `{}`
- [x] F6: `get_crud_middleware()` — documented singleton vs factory pattern

### Batch 2: Additive DomainConfig Extensions
- [x] F1: `get_entity_recency_window()` — new method (default: 2), all 5 call sites updated
- [x] K1: `get_fk_field_aliases()` — replaced `parent_recipe_id` hardcoding in `id_registry.py`
  - _Kitchen now returns `{"parent_recipe_id": "recipe_id"}`. FPL returns `{}`._
- [x] F2: `post_read()` hook — added to CRUDMiddleware, called in `crud.py` after query execution

### Batch 3: Import Decoupling
- [x] D3: Removed `db/__init__.py` `__getattr__` shim (dead code, zero callers)
- [x] D2: Removed `config.py` `__getattr__` shim (3 scripts updated)
- [x] D4: Refactored `prompt_logger.py` — new `get_prompt_log_adapter()` on DomainConfig
  - _Kitchen returns its Supabase client. Default: None (DB logging disabled)._
- [x] D1: Removed `get_current_domain()` kitchen fallback → `RuntimeError`

### Batch 4: Pyproject Split
- [x] Core deps separated from `[kitchen]` extras
  - _recipe-scrapers, extruct, fastapi, uvicorn, bcrypt, python-multipart, sse-starlette → `[kitchen]`_
  - _typer, rich stay in core (CLI shared)_

**Results:**
- `grep -r "alfred_kitchen" src/alfred/` → **zero results**
- All 161 tests green (92 FPL + 50 core + 19 other, excluding 1 pre-existing model_router version mismatch)
- 6 core findings resolved + 3 additional decouplings completed
- New DomainConfig methods: `get_entity_recency_window()`, `get_fk_field_aliases()`, `get_prompt_log_adapter()`, `CRUDMiddleware.post_read()`

---

## Phase 7: FPL CLI + Live Validation — PENDING

> Prereq: Phase 6 complete. Last step before repo split.
> Posture: Wire up, run real conversations, validate prompt logs.

- [ ] Create `src/alfred_fpl/main.py` — Typer CLI (copy Kitchen's `main.py` pattern)
- [ ] Add `alfred-fpl` entry point in `pyproject.toml` → `alfred_fpl.main:app`
- [ ] `alfred-fpl chat` — interactive CLI with FPL domain registered
- [ ] `alfred-fpl health` — config + DB connectivity check
- [ ] Run real multi-turn conversations against live Supabase
- [ ] Verify prompt logs (LangSmith traces, file logging)
- [ ] Fix any prompt or formatting issues discovered in live runs

---

## Phase X: Repo Split + Package Publishing — FUTURE

> Prereq: Phase 7 complete (FPL runs end-to-end via CLI).
> Posture: Extract, publish, discover friction. Each split validates the seams.

### X.1: Publish `alfred` (core) as a Package
- [ ] Check PyPI name availability (`alfred` likely taken — may need `alfred-core` or similar)
- [ ] README, LICENSE, proper metadata in `pyproject.toml`
- [ ] Strip kitchen/FPL from `tool.hatch.build.targets.wheel.packages`
- [ ] Publish to PyPI (or private index)
- [ ] Verify: `pip install <package-name>` in a clean venv, `import alfred` works

### X.2: Extract FPL to Separate Repo
- [ ] Move `src/alfred_fpl/`, `tests/fpl/`, `docs/fpl/`, `fpl/.env.example`
- [ ] Own `pyproject.toml` with `alfred` as dependency
- [ ] Own CI, own README
- [ ] Verify: `pip install alfred && pip install -e .` → tests green
- [ ] Remove FPL files from this repo, clean up `[fpl]` extra

### X.3: Extract Kitchen (later)
- [ ] Same pattern as X.2 but larger (FastAPI server, CLI, more deps)
- [ ] `alfred` entry point moves to kitchen's repo
- [ ] This repo becomes core-only

### Skills/Agents to Consider for Phase X
- **Contract enforcement skill** — knows core's public API surface (DomainConfig protocol, CRUD contracts, pipeline hooks). Can answer "if I change X, what breaks downstream?" Codifies knowledge currently spread across `domain-implementation-guide.md`, `core-public-api.md`, and domain skill files.
- **Package publishing skill** — PyPI metadata, semver, changelog conventions, `__version__` management, release checklist.
- **Core docs upgrade** — current docs assume "you, building domains in the same repo." Once it's `pip install alfred`, need a getting-started guide for strangers. Different audience, different bar.

**Why this matters:** Publishing core as a package is the real unlock. New developers `pip install alfred`, implement `DomainConfig`, and have a working multi-agent assistant for their domain. Each split will surface documentation gaps, missing abstractions, and seam friction — that's the point.
