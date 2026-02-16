# FPL Domain Build — Execution Plan

## Context

Alfred's core was abstracted from its kitchen domain. FPL is the first domain built from the protocol. **If FPLConfig works without modifying `src/alfred/`, the abstraction is real.** If it doesn't, we learn what the abstraction is missing — that's equally valuable.

This plan sets up the agents, skills, and sequencing to execute the FPL build. It does NOT rewrite the spec — agents read the spec directly and execute from it.

### Source of Truth Documents

| Document | Path | What it covers |
|----------|------|----------------|
| FPL Domain Spec | `docs/ideas/fpl-domain-spec.md` | Everything: entities, subdomains, schema, middleware, prompts, test conversations |
| PM Handoff | `docs/ideas/pm-handoff.md` | 3 open questions that need answers before FPLConfig |
| Domain Implementation Guide | `docs/architecture/domain-implementation-guide.md` | Step-by-step protocol for building a new domain |
| Core Domain Architecture | `docs/architecture/core-domain-architecture.md` | DomainConfig protocol (66 methods), import boundary |
| Kitchen Config (reference) | `src/alfred_kitchen/domain/` | Working implementation to pattern-match against |
| DomainConfig Protocol | `src/alfred/domain/base.py` | The contract — 24 abstract methods |

---

## Architectural Guardrails

These are non-negotiable. Every agent reads these before starting.

1. **Zero core changes.** `git diff src/alfred/` must be empty at the end. If FPL needs something core doesn't provide, STOP and flag it — don't patch core.

2. **No workarounds.** If a DomainConfig method doesn't fit FPL's needs cleanly, that's a design signal. Flag it as a spec tension. Don't write adapter shims, monkey-patches, or "FPL-specific overrides" that circumvent the protocol.

3. **Follow kitchen patterns.** Kitchen is the reference implementation. FPL should mirror its structure:
   - Config class delegates to specialist modules (not a 2000-line god class)
   - Prompts live in `domain/prompts/` as separate files per pipeline stage
   - Schema data (enums, notes, registries) lives in `domain/schema.py`
   - Middleware is a clean `CRUDMiddleware` subclass, nothing more

4. **If it doesn't fit, it's a finding.** The whole point of FPL is to validate the abstraction. Document friction points — they become the core roadmap.

5. **Spec is immutable during the build.** `docs/ideas/fpl-domain-spec.md` is the source of truth and stays read-only. Agents write to satellite docs that reference the spec by section number (see Document Protocol below).

6. **Stub aggressively, validate fast.** The goal is a working pipeline, not a polished product. Every abstract method gets a minimal implementation first. Test conversation 1 ("show my squad") should pass before any agent moves to complex flows. Velocity beats completeness — a working skeleton with rough prompts teaches more than a perfect FPLConfig that's never been run.

---

## Velocity Philosophy

The spec is comprehensive (16 sections, 15 tables, 11 entities, 6 subdomains). An agent without discipline will try to implement everything perfectly. Don't.

**The rule:** Make it work, then make it right, then make it pretty. At every phase boundary, we should have something that *runs*.

| Milestone | What proves it works | What can be rough |
|-----------|---------------------|-------------------|
| **Phase 1A done** | `from alfred_fpl.domain import FPLConfig` imports | Prompts can be empty strings |
| **Phase 2 checkpoint** | Test 1 passes ("show my squad") | Other 4 tests, prompt voice, ANALYZE patterns |
| **Phase 2 done** | `FPLConfig()` satisfies all 24 methods, middleware translates manager_id | Prompt content is structural, not polished |
| **Phase 3 done** | All 5 test conversations pass | Tone tuning, edge case handling |
| **Phase 4 done** | Zero core changes, clean prompt logs | Production readiness |

**Dead methods — stub immediately, don't design:**
- `get_scope_config()` → `return {}`
- `get_handoff_result_model()` → minimal Pydantic model
- `get_fallback_schemas()` → `return {}`
- All archive-related methods → `return []` / `return None`
- `get_payload_compilers()` → `return []`
- `detect_detail_level()` → `return None`
- `get_entity_data_legend()` → `return None`

That's 10+ methods resolved in minutes, not hours.

---

## Document Protocol

The spec stays untouched. Agents write to satellite docs that reference it.

| Doc | Purpose | Who writes |
|-----|---------|------------|
| `docs/fpl/ROADMAP.md` | Living task tracker — agents mark tasks done, add rationale for choices | All agents |
| `docs/fpl/core-findings.md` | Core limitations / extension opportunities discovered during build | Any agent |
| `docs/fpl/implementation-notes.md` | Decisions, deviations, and clarifications. References spec by section. | Build agents |
| `docs/fpl/db-contract.md` | Schema handoff for FPL data project (Phase 1B output) | Domain Architect |

**Pattern:** "Spec §10 says middleware does X. We implemented Y instead because Z. See `crud_middleware.py:45`."

**Roadmap update rules:**
- All agents update `ROADMAP.md` when completing a task: mark done, add 1-2 lines of rationale for significant choices
- PM/planning agents may expand tasks before beginning a phase (breaking into sub-tasks is expected, not exceptional)
- Agents CAN: add sub-tasks, reorder within a phase, annotate choices
- Agents CANNOT: modify phase boundaries, remove tasks, or change guardrails without explicit approval

---

## Phase 0: PM Pre-Flight ✅ COMPLETE

**Agent:** PM Agent
**Status:** All 3 questions answered, 4 tensions documented, zero decisions pending.
**Output:** `docs/fpl/phase0-decisions.md`

### Summary of Answers

| Question | Answer | Code Evidence |
|----------|--------|---------------|
| Q1: EntityDefs for data tables | All 11 FK-bearing tables need them. No lighter alternative. Ref clutter managed by `turns_window=2`. | `id_registry.py:808` — `_get_fk_fields` requires EntityDef |
| Q2: Denormalization | Correct call. `_enrich_lazy_registrations` hardcodes `WHERE id IN (uuids)` — integer FKs can't use it. No `post_read` hook. | `crud.py:594` — hardcoded `"id"` filter field |
| Q3: Hook order | Spec is correct. `_translate_input_params` (line 493) fires before `pre_read` (line 171 inside `db_read`). | `crud.py:493` → `crud.py:171` |

### Tensions Logged
1. `turns_window` hardcoded at 4 call sites (core roadmap item)
2. No `post_read` hook in CRUDMiddleware (v2 candidate)
3. `get_scope_config()` is abstract but dead (stub immediately)
4. Entity dict must be keyed by table name, not type_name (implementation gotcha)

---

## Phase 1: Scaffolding + Schema (parallel tracks)

### Track A: Package Scaffolding

**Agent:** Domain Architect
**Spec sections:** 1 (entities), 2 (data model), 3 (subdomains), 5 (ownership)

Create `src/alfred_fpl/` following kitchen's exact structure:

```
src/alfred_fpl/
├── __init__.py              # register_domain(FPL_DOMAIN)
├── config.py                # FPLSettings (Supabase URL/key)
├── domain/
│   ├── __init__.py          # FPLConfig(DomainConfig) + FPL_DOMAIN singleton
│   ├── schema.py            # FIELD_ENUMS, SEMANTIC_NOTES, SUBDOMAIN_REGISTRY, etc.
│   ├── formatters.py        # Record formatting, strip fields, table format protocols
│   ├── crud_middleware.py   # FPLMiddleware(CRUDMiddleware)
│   └── prompts/
│       ├── __init__.py
│       ├── system.md
│       ├── understand_content.py
│       ├── think_content.py
│       ├── think_injections.py
│       ├── act_content.py
│       ├── act_injections.py
│       ├── reply_content.py
│       ├── reply_guide.py
│       └── router_content.py
├── db/
│   └── client.py            # Supabase client for FPL instance
├── migrations/
│   └── 001_user_tables.sql  # manager_links, watchlist, transfer_plans + RLS
└── main.py                  # CLI entry point (optional)
```

**Pattern to follow:** `src/alfred_kitchen/__init__.py` → `src/alfred_kitchen/domain/__init__.py`

**Key files to read first:**
- `src/alfred_kitchen/__init__.py` (registration pattern)
- `src/alfred_kitchen/domain/__init__.py` (KitchenConfig — all 24 abstract methods + overrides)
- `src/alfred/domain/base.py` (EntityDefinition, SubdomainDefinition dataclasses)

### Track B: DB Contract

**Agent:** Domain Architect (or handed off to DB engineer)
**Spec sections:** 10 (schema), appendix (table access matrix)

This is a requirements doc for the separate FPL data project, NOT code we write here. Output:

1. **Reference table schemas** — exact column definitions from spec section 10
2. **Migration checklist** — the 13 migration steps from spec section 10
3. **RLS policy matrix** — from spec section 10
4. **Denormalization requirements** — `manager_name` on 4 tables, `league_name` on 1 table
5. **Test data requirements** — minimum seed data for validation (2+ managers, 1+ league, 5+ GWs)

**Deliverable:** `docs/fpl/db-contract.md` — a standalone doc the DB engineer can execute from without needing the full spec.

---

## Phase 2: FPLConfig Implementation

**Agent:** Domain Architect
**Depends on:** Phase 0 (questions answered), Phase 1A (scaffold exists)
**Spec sections:** 1-6, 10 (middleware), 11 (semantic notes), 12 (field enums)

### Step-by-step (follow `docs/architecture/domain-implementation-guide.md`):

1. **Entity definitions** — Translate spec section 1 YAML → Python EntityDefinition instances
   - Reference: `src/alfred_kitchen/domain/__init__.py` entities property
   - Key: 11 entities with correct `type_name`, `fk_fields`, `complexity`, `label_fields`

2. **Subdomain definitions** — Translate spec section 3 → SubdomainDefinition instances
   - 6 subdomains with correct `primary_table`, `related_tables`, aliases

3. **FK enrichment map** — Spec section 4 → `get_fk_enrich_map()` dict
   - 7 UUID FK columns ONLY → (target_table, label_column)
   - **Explicitly exclude `manager_id` and `league_id`** — these are integers, not UUIDs. Core's `_enrich_lazy_registrations` queries `WHERE id IN (uuids)` which breaks for integer FKs. Labels come from denormalized columns instead (spec §4).

4. **Schema data** (`domain/schema.py`) — Spec sections 11, 12, 13
   - `FIELD_ENUMS` from section 12
   - `SEMANTIC_NOTES` from section 11
   - `EMPTY_RESPONSES` from section 13
   - `SUBDOMAIN_REGISTRY` from spec section 3 + appendix

5. **Middleware** (`domain/crud_middleware.py`) — Spec section 10 middleware behaviors
   - `manager_id` UUID→integer translation via cached bridge
   - `league_id` UUID→integer translation via cached bridge
   - Primary manager auto-injection
   - Default limits (50 on large tables)
   - Default column selection (headline vs full)
   - Reference: `src/alfred_kitchen/domain/crud_middleware.py`

6. **Session bootstrap** — `get_domain_snapshot()` — Spec section 10 runtime context
   - current_gw, next_gw, gw_deadline, primary_manager_id
   - manager_bridge, league_bridge caching

7. **Database adapter** — `db/client.py`
   - Supabase client pointing at FPL instance
   - Reference: `src/alfred_kitchen/db/` (if exists) or Supabase SDK pattern

8. **All remaining abstract methods** — Walk through `base.py` and implement each one
   - `get_user_owned_tables()` → `{"manager_links", "watchlist", "transfer_plans"}`
   - `get_uuid_fields()` → from spec
   - `bypass_modes` → `{}` (no bypass modes for MVP)
   - `default_agent` → single-agent mode (same as kitchen)
   - etc.

9. **Dead/minimal abstract methods** — Stub immediately, don't over-engineer:

   | Method | Implementation | Why |
   |--------|---------------|-----|
   | `get_scope_config()` | Return `{}` | Dead code — defined in protocol, never called by any pipeline node. Flag in `core-findings.md` for cleanup. |
   | `get_handoff_result_model()` | Return minimal Pydantic model with `summary`, `action`, `action_detail` | Only used by bypass modes. FPL MVP has `bypass_modes = {}`. Becomes relevant if FPL adds modes later. |
   | `get_fallback_schemas()` | Return `{}` | Only fires when DB introspection fails. Fresh Supabase instance won't hit this path. |

### Known Finding: Entity Recency Window

The 2-turn automatic window in `get_active_entities(turns_window=2)` handles prompt-level eviction for high-volume reads (e.g., 50 `player_gameweeks` rows). After 2 turns without reference, they fall out of prompt context. Refs persist in registry memory but don't bloat prompts.

FPL may eventually want `turns_window=1` for data-heavy tables. The parameter plumbing exists (`get_active_entities` accepts `turns_window`) but is hardcoded at all 4 call sites. Making it domain-configurable is a small core change — but that violates guardrail #1.

**Action:** Start with `turns_window=2` (default). Document in `core-findings.md`: "Entity recency window should be domain-configurable via DomainConfig. Parameter exists but is hardcoded. FPL may want 1 for data tables."

### Success Criteria
```bash
python -c "from alfred_fpl.domain import FPLConfig; c = FPLConfig(); print(c.name, len(c.entities), len(c.subdomains))"
# → "fpl 11 6"
```

---

## Phase 3: Prompt Content

**Agent:** Prompt Engineer
**Can start:** Immediately (parallel with Phase 1-2, no dependencies)
**Spec sections:** 0 (identity), 6 (personas), 7 (CRUD patterns), 8-9 (examples + workflows), 11 (semantic notes)

### Deliverables (one file per pipeline stage):

1. **`system.md`** — System identity from spec section 0
2. **`understand_content.py`** — Quick mode table, reference resolution examples, subdomain aliases
   - Reference: `src/alfred_kitchen/domain/prompts/understand_content.py`
3. **`think_content.py`** + **`think_injections.py`** — Domain context, planning guide, subdomain table
   - Reference: kitchen's think_content.py + think_injections.py
4. **`act_content.py`** + **`act_injections.py`** — Per-step-type guidance (read/write/analyze/generate)
   - Spec section 7 CRUD patterns are the source material
   - Reference: kitchen's act_content.py (composable base + step-type additions)
5. **`reply_content.py`** + **`reply_guide.py`** — Subdomain formatting rules, example lines
6. **`router_content.py`** — Single-agent mode (lightweight, same as kitchen)

### Pattern to follow
- Kitchen prompts are the STRUCTURAL reference (how to compose, what methods return what)
- FPL spec is the CONTENT source (what the prompts actually say)
- Do NOT copy kitchen content — FPL has its own voice, entities, and patterns

### Coordination with Domain Architect
- Prompt methods must match what FPLConfig's `get_*_prompt_content()` methods call
- Read kitchen's config to see which prompt methods exist and what they return

### Critical: Curation Guidance for High-Volume Refs (Phase 2 ↔ Phase 3)

The spec gives 11 tables EntityDefinitions (4 reference + 7 data tables). Data table rows (`squad_1`, `pgw_1`, `fix_1`) get refs registered automatically — core has no opt-out. The 2-turn window handles prompt eviction, but `understand_content.py` MUST teach the LLM:

> "Data table rows like squad entries, gameweek stats, and fixture rows are ephemeral — demote them if the user hasn't referenced a specific one. Reference entities (players, teams, managers, leagues) are cross-turn stable."

This is a direct coupling between Phase 2's entity definitions and Phase 3's curation prompt. The Prompt Engineer needs to know about the 11-entity decision and its implications.

---

## Phase 4: Integration + QA

**Agent:** QA Agent
**Depends on:** Phases 2 + 3 complete
**Spec sections:** 14 (5 test conversations)

### Validation checklist:

1. **Structural validation**
   - `FPLConfig` satisfies all 24 abstract methods (no `NotImplementedError`)
   - `register_domain(FPL_DOMAIN)` works
   - `python -c "from alfred_fpl import *"` succeeds

2. **Zero core changes**
   - `git diff src/alfred/` is empty

3. **5 test conversations** (from spec section 14)
   - Test 1: Quick squad (quick_mode, auto-inject, FK enrichment)
   - Test 2: Scout + watchlist (WRITE batch, DELETE, entity refs across turns)
   - Test 3: Captain data view (complex Think, ANALYZE, GENERATE layering)
   - Test 4: Transfer planning (full CRUD cycle across 5 turns)
   - Test 5: League rivalry (3-way differential, multi-manager reads)

4. **Middleware validation**
   - `mgr_3` → UUID → integer translation works
   - Primary manager auto-injection works
   - Default limits fire on large tables

5. **Prompt log audit**
   - No raw UUIDs in any prompt
   - Correct subdomain routing
   - Personas match the step type

6. **Entity lifecycle**
   - Refs persist across turns
   - FK labels appear ("Salah" not UUID)
   - Stale refs expire

---

## Skills to Create

### `skills/fpl/SKILL.md` — FPL Domain Skill (all agents)

Lean reference doc containing:
- What FPL is (1 paragraph)
- Package structure (`src/alfred_fpl/`)
- The 4 guardrails (zero core changes, no workarounds, follow kitchen, findings are valuable)
- Links to spec, handoff, and architecture docs
- Entity/subdomain summary table (from spec, not duplicated — just names + types)
- Key middleware behaviors (manager_id translation, default limits)
- "When in doubt" rules: read kitchen first, then adapt

### `skills/fpl/domain-architect.md` — Domain Architect Skill

- DomainConfig contract summary (24 abstract methods, grouped by category)
- Kitchen file→method mapping (which file implements which methods)
- FPL-specific middleware requirements (manager_bridge, league_bridge)
- Dead/minimal methods table (stub `get_scope_config`, `get_handoff_result_model`, `get_fallback_schemas` immediately)
- Integer FK exclusion: `get_fk_enrich_map()` maps 7 UUID FKs only. `manager_id` and `league_id` are integers — excluded. Labels come from denormalized columns.
- Common pitfalls (integer FK gotcha, ref registration side effects, entity recency window)

### `skills/fpl/prompt-engineer.md` — Prompt Engineer Skill

- Prompt assembly system overview (how `injection.py` composes prompts)
- Kitchen prompt file→method mapping
- FPL voice/tone rules (from spec section 0)
- Per-pipeline-stage contract (what each method returns, how it's used)

---

## Sequencing

```
Phase 0 (PM Pre-Flight)     ← BLOCKING — answers needed before Phase 2
  │
  ├── Phase 1A (Scaffold)    ← Can start after Phase 0
  ├── Phase 1B (DB Contract) ← Can start immediately (separate repo)
  ├── Phase 3 (Prompts)      ← Can start immediately (no code deps)
  │
  └── Phase 2 (FPLConfig)    ← Needs Phase 0 answers + Phase 1A scaffold
       │
       └── Phase 4 (QA)       ← Needs Phases 2 + 3 complete
```

**Parallel tracks:** Phase 1B (DB contract) and Phase 3 (prompts) can run from day one. Phase 1A (scaffold) can start as soon as Phase 0 is done. Phase 2 is the critical path.

---

## Verification

### End-to-end test (after all phases):

```bash
# 1. Structural
python -c "from alfred_fpl.domain import FPLConfig; c = FPLConfig(); print(c.name, len(c.entities), len(c.subdomains))"

# 2. Zero core changes
git diff src/alfred/

# 3. Run Alfred with FPL domain
alfred chat  # (with FPL domain registered)

# 4. Test conversation: "show my squad"
# Expected: quick_mode, auto-injected manager_id, FK-enriched squad, formatted reply

# 5. Test conversation: "midfielders under 8m" → "watch the top 3" → "drop player_2"
# Expected: CRUD lifecycle works, entity refs persist, watchlist operations succeed
```

### What "done" looks like:
- `src/alfred_fpl/` exists with clean structure mirroring kitchen
- All 24 abstract methods implemented (including 3 dead/minimal stubs)
- 5 test conversations pass
- Zero changes to `src/alfred/`
- `docs/fpl/ROADMAP.md` — completed task tracker with rationale annotations
- `docs/fpl/core-findings.md` — friction points for core roadmap (entity recency window, dead methods, etc.)
- `docs/fpl/implementation-notes.md` — deviations from spec with references
- `docs/ideas/fpl-domain-spec.md` — UNTOUCHED
