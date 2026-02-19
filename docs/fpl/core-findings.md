# FPL Domain — Core Findings

> Friction points discovered during FPL build. All resolved in Phase 6.
> Pattern: "Found X while doing Y. Impact: Z. Suggested fix: W."

---

## Finding 1: Entity Recency Window Hardcoded — RESOLVED

**Found during:** Phase 0, Q1 investigation
**Location:** `id_registry.py:996-1023`, `context/builders.py:357`, `context/entity.py:95`, `graph/nodes/act.py:793`
**Impact:** FPL data tables (50-row player_gameweeks reads) may want `turns_window=1` to evict faster. Currently hardcoded to `2` at all 4 call sites.
**Resolution:** Added `get_entity_recency_window()` to DomainConfig (default: 2). All 5 call sites updated to fetch from domain config. FPL can override to 1 when needed.

## Finding 2: No `post_read` Hook in CRUDMiddleware — RESOLVED

**Found during:** Phase 0, Q2 investigation
**Location:** `domain/base.py` — CRUDMiddleware base class
**Impact:** Integer FK enrichment (manager_id → name) can't be done via middleware. Workaround: denormalized columns.
**Resolution:** Added `async post_read(records, table, user_id) → list[dict]` to CRUDMiddleware base class. Hook called in `crud.py` after query execution. Default: pass-through.

## Finding 3: `get_scope_config()` is Abstract but Unused — RESOLVED

**Found during:** Phase 0, tensions review
**Location:** `domain/base.py` — abstract method
**Impact:** FPL must implement it (returns `{}`) to satisfy the protocol, but the implementation is dead code.
**Resolution:** Removed `@abstractmethod`. Added default `return {}`. Kitchen still overrides with real data.

## Finding 4: `alfred.config` Has Backwards-Compat Kitchen Import — RESOLVED

**Found during:** Phase 1A, config investigation
**Location:** `alfred/config.py:82-94` — `__getattr__` imports from `alfred_kitchen`
**Impact:** Core had a runtime dependency on kitchen via backwards-compat shim.
**Resolution:** Removed `__getattr__` shim from `config.py`. Updated 3 legacy scripts to import from `alfred_kitchen.config` directly. Also removed `db/__init__.py` shim (dead code) and `get_current_domain()` kitchen fallback (replaced with `RuntimeError`).

## Finding 5: `get_field_enums()` Assumes String Values — RESOLVED

**Found during:** Phase 4, Test 1 (quick squad)
**Location:** `tools/schema.py:375` — `', '.join(values)` in `get_subdomain_context()`
**Impact:** Core does `', '.join(values)` on field enum values, which fails with `TypeError` if values are non-strings.
**Resolution:** Changed to `', '.join(str(v) for v in values)`. FPL's string workaround in FIELD_ENUMS still works but is no longer required.

## Finding 6: Middleware State Requires Singleton Pattern — RESOLVED

**Found during:** Phase 4, pre-integration review
**Location:** `tools/crud.py` — `middleware = _get_domain().get_crud_middleware()`
**Impact:** Core calls `get_crud_middleware()` on every CRUD operation. Stateful middleware loses state without caching.
**Resolution:** Documented the singleton vs factory pattern in `get_crud_middleware()` docstring. Both patterns are now explicitly supported.

---

## Additional Decoupling (Phase 6)

Beyond the 6 findings, Phase 6 also resolved:

- **`parent_recipe_id` hardcoding in `id_registry.py`** — Replaced with `get_fk_field_aliases()` on DomainConfig. Kitchen returns `{"parent_recipe_id": "recipe_id"}`.
- **`prompt_logger.py` kitchen import** — Replaced with `get_prompt_log_adapter()` on DomainConfig. Kitchen returns its Supabase client. FPL/other domains return `None` (DB logging disabled, file logging still works).
- **`pyproject.toml` dependency split** — Core deps separated from `[kitchen]` extras (recipe-scrapers, extruct, fastapi, uvicorn, bcrypt, python-multipart, sse-starlette).

**Exit criterion verified:** `grep -r "alfred_kitchen" src/alfred/` returns zero results.

---

## Phase 7A: Live Run Findings

## Finding 7: `FILTER_SCHEMA` in Core Contains Kitchen-Specific Content — OPEN

**Found during:** Phase 7A, live chat run prompt log audit
**Location:** `tools/schema.py:288-314` — `FILTER_SCHEMA` constant
**Impact:** The `similar` operator docs and `_semantic` filter examples ("light summer dinner", "quick comfort food", recipes) are Kitchen-specific but hardcoded in core. Every domain's Act prompt inherits this Kitchen content. FPL users see recipe-oriented semantic search docs in their prompts.
**Suggested fix:** Make `FILTER_SCHEMA` domain-configurable or move domain-specific operators (semantic search) to a DomainConfig method (e.g., `get_custom_filter_operators()`). The base operators (`=`, `>`, `<`, `in`, `ilike`, `is_null`) stay in core; domain-specific ones are injected.

## Finding 8: `get_table_columns` RPC Assumed Available — OPEN

**Found during:** Phase 7A, live chat runs — all tables show "Schema unavailable"
**Location:** `tools/schema.py:135` — `client.rpc("get_table_columns", ...)`
**Impact:** Core calls a Supabase RPC function `get_table_columns` to discover table schemas. This function only exists in Kitchen's Supabase instance. Without it, the fallback path works but requires `get_fallback_schemas()` to be populated — a method that was documented as "dead/minimal stub immediately." In reality, it's **load-bearing** for any domain without the RPC function.
**Resolution (FPL-side):** Implemented `FALLBACK_SCHEMAS` for all 6 subdomains with real column definitions.
**Suggested core fix:** Document that `get_fallback_schemas()` is required unless the RPC function exists. Consider making schema discovery domain-configurable (RPC name, or an alternative column-listing approach).

## Finding 9: `translate_read_output` Assumes `id` in Every Record — RESOLVED

**Found during:** Phase 7B, middleware crash investigation
**Location:** `core/id_registry.py:192-332` — `translate_read_output` method
**Impact:** The `ref` variable is only assigned inside `if "id" in record and record["id"]:`. If a record lacks `id` (e.g., due to middleware column subsetting), `ref` is used uninitialized on line 315 → `UnboundLocalError`. Any domain that uses headline columns without `id` hits this crash.
**Resolution:** Added `ref = None` initialization before the loop. FPL-side: added `id` to all `HEADLINE_COLUMNS` entries.
**Implicit contract:** Middleware column subsetting MUST always include `id`. Core should document this or enforce it.

## Finding 10: "All IDs" Step Result Directive Causes Act Scope Creep — RESOLVED

**Found during:** Phase 7C, prompt log analysis (step 64_act from run 20260216_014941)
**Location:** `graph/nodes/act.py:693-699` — `_format_current_step_results()`
**Impact:** After every `db_read`, core auto-appends `**All IDs (N):** Use these in 'in' filter for next step` with all record IDs. The directive language ("Use these") causes Act to freelance — making additional reads not in Think's plan. Observed: Act read fixtures after a squad read instead of following Think's step. The `note_for_next_step` mechanism already exists for cross-step context, making the directive redundant and competing.
**Resolution:** Softened to `**IDs from this read (N):**` (informational). Improved `note_for_next_step` nudge in `injection.py` to ask Act to describe what it accomplished and which IDs the next step should use.
**Broader lesson:** System-generated instructions in step results compete with Think's plan. Keep step results factual; let the LLM's own `note_for_next_step` carry intent.
