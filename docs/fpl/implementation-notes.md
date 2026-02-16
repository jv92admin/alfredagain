# FPL Domain — Implementation Notes

> Decisions, deviations, and clarifications. References spec by section.
> Pattern: "Spec section N says X. We did Y because Z."

---

## Note 1: Config Reads from `fpl/.env` + Root `.env`

**Spec ref:** Section 10, Runtime Context
**Decision:** `FPLSettings` uses `env_file=("fpl/.env", ".env")` — FPL-specific vars from `fpl/.env`, shared vars (OPENAI_API_KEY) from root `.env`.
**Rationale:** Kitchen's `.env` at root has kitchen Supabase keys. FPL has its own Supabase project. Dual env file avoids key collision while sharing the OpenAI key.

## Note 2: Entity Dict Keyed by Table Name

**Spec ref:** Section 1
**Decision:** `entities` dict uses table names as keys (`"players"`, `"squads"`) not type_names (`"player"`, `"squad"`).
**Rationale:** `_get_fk_fields()` in `id_registry.py:808` does `domain.entities.get(table)` — direct lookup by table name. Kitchen follows this pattern. See Phase 0 tension #4.

## Note 3: `manager_seasons` and `league_standings` Have No EntityDef

**Spec ref:** Section 1, entity registration table
**Decision:** These tables have only integer FKs. No UUID FKs means no need for EntityDefs. The spec explicitly excludes them.
**Rationale:** `_get_fk_fields` only matters for UUID FK translation on reads. These tables have `manager_id` (integer) and `league_id` (integer) — labels come from denormalized columns.

## Note 4: Personas and Examples Are Separate Modules

**Spec ref:** Section 6 (personas)
**Decision:** Created `prompts/personas.py` and `prompts/examples.py` as proper modules rather than inlining into FPLConfig.
**Rationale:** FPLConfig delegated to these via lazy imports (matching Kitchen's pattern) but the build agent created the config references without creating the modules. Caught during structural validation — `get_persona("squad", "read")` raised `ModuleNotFoundError`. Fixed by creating proper modules. Inlining was attempted but reverted to maintain Kitchen's delegation pattern and avoid hidden logic.

## Note 5: DbReadParams Uses `order_dir` Not `order_direction`

**Spec ref:** Section 10 (middleware)
**Decision:** FPLMiddleware reconstructs `DbReadParams` using `order_dir` field name.
**Rationale:** Discovered by reading `src/alfred/tools/crud.py:65` — the actual dataclass field is `order_dir`, not `order_direction` as one might assume. Also uses `FilterClause` (Pydantic BaseModel with dot notation) not plain dicts for filters.

## Note 6: Request Context Copied, Not Shared

**Spec ref:** N/A (infrastructure)
**Decision:** `alfred_fpl/db/request_context.py` is a copy of Kitchen's, not a shared import.
**Rationale:** Importing from `alfred_kitchen.db.request_context` would create a cross-domain dependency. The file is pure context variable machinery (6 functions, no domain logic). Context var names use `"fpl_access_token"` / `"fpl_user_id"` to avoid collision with Kitchen's vars if both domains are loaded.

## Note 7: FIELD_ENUMS Must Be Strings

**Spec ref:** Section 11 (field enums)
**Decision:** All FIELD_ENUMS values are strings (`"0"`, `"1"`, `"true"`, `"false"`) even though the underlying DB types are integer/boolean.
**Rationale:** Core's `schema.py:375` does `', '.join(values)` which fails on non-string types. Kitchen's enums happen to all be strings. FPL has integer enums (slot: 1-15, multiplier: 0-3, FDR: 1-5) and booleans. Logged as core-findings.md #5.

## Note 8: SEMANTIC_NOTES Keyed by Subdomain, Not Topic

**Spec ref:** Section 11
**Decision:** `SEMANTIC_NOTES` restructured from topic keys (`"captaincy"`, `"budget"`) to subdomain keys (`"squad"`, `"market"`). Each subdomain gets a combined block of all relevant notes.
**Rationale:** Core's `schema.py:379` does `_get_semantic_notes().get(subdomain, "")` — direct lookup by subdomain name. Kitchen's notes are keyed by subdomain. Spec section 11 lists notes by topic, but the core consumption pattern requires subdomain keys. All 13 spec notes are preserved, just reorganized.

## Note 9: SUBDOMAIN_EXAMPLES Must Be Formatted Strings

**Spec ref:** Section 7 (CRUD patterns)
**Decision:** `SUBDOMAIN_EXAMPLES` are formatted multi-line strings with CRUD JSON examples (matching Kitchen's pattern), not `list[str]` of query phrases.
**Rationale:** Core's `schema.py:384-386` does `parts.append(examples)` where `examples` is expected to be a `str`. Kitchen uses `dict[str, str]` with inline CRUD JSON. A separate `SUBDOMAIN_EXAMPLE_QUERIES` dict preserves the list form for the `get_contextual_examples()` function.

## Note 10: Middleware Singleton for Bridge State

**Spec ref:** Section 10 (middleware behaviors)
**Decision:** `get_crud_middleware()` returns a cached singleton via `_middleware` class attribute.
**Rationale:** Core calls `get_crud_middleware()` on every CRUD operation (`crud.py:501`). Kitchen creates a new stateless instance each time. FPL's middleware has bridge state (`{UUID: integer}` dicts). A new instance loses the bridge, breaking manager_id translation. `get_domain_snapshot()` populates bridges on the singleton during session init.

## Note 11: `manager_links` Column is `fpl_manager_id`

**Spec ref:** Section 10 (runtime context)
**Decision:** `get_domain_snapshot()` selects `id, label, fpl_manager_id, is_primary, league_id` from `manager_links`.
**Rationale:** The DB column is `fpl_manager_id` (integer), not `manager_id`. Initial code used `manager_id` based on the column name used in other tables (squads, transfers). Discovered during integration testing — Supabase returned `column manager_links.manager_id does not exist`.

---

## Phase 5A: Seam Discovery Notes (2026-02-15)

## Note 13: Middleware Instantiated Per CRUD Call (Confirmed)

**Seam ref:** Seam B, `crud.py:501`
**Observation:** Core calls `_get_domain().get_crud_middleware()` inside `execute_crud()` — once per CRUD operation, not once per session. No caching in core.
**Impact:** Confirms Note 10 was correct. FPL's singleton pattern is load-bearing. Without it, every `db_read` would get a fresh middleware with empty bridges. Kitchen is unaffected (stateless middleware).

## Note 14: Ref → UUID Translation Happens BEFORE Middleware

**Seam ref:** Seam B, `crud.py:492-493`
**Observation:** `_translate_input_params()` converts all refs to UUIDs before `execute_crud()` passes params to `db_read()`. By the time `middleware.pre_read(params, user_id)` fires, all filter values are UUIDs, not refs.
**Impact:** FPL's `pre_read` receives a UUID `manager_id` filter (translated from `mgr_1` by the registry), then translates UUID → integer via the bridge. The two-stage translation is: ref → UUID (registry) → integer (middleware). This is the correct design but must be tested.

## Note 15: `table_to_type` and `type_to_table` Are Computed Properties

**Seam ref:** Seam A, `base.py:223-241`
**Observation:** These are `@property` methods on DomainConfig that rebuild the dict from `self.entities` on every access. Not cached.
**Impact:** Performance concern is negligible (11 entities), but tests should call these properties and verify bidirectional consistency. The fallback in `_table_to_type()` is `table.rstrip("s")` — works for "players"→"player" but would fail for irregular plurals. FPL has no irregular plurals.

## Note 16: FK Enrichment Is Two-Phase (Lazy Queue + Apply)

**Seam ref:** Seam A, `id_registry.py:265-270`, `:748-762`
**Observation:** When a FK UUID is first encountered in a CRUD result, the registry (a) assigns a ref immediately, (b) queues it for enrichment via `_lazy_enrich_queue`. A separate `apply_enrichment()` call resolves the queue by fetching names from the target table. The enrichment is triggered by the CRUD layer AFTER `translate_read_output()` returns.
**Impact:** Harness tests need to simulate both phases: (1) translate_read_output to queue enrichments, (2) apply_enrichment to resolve labels. Testing only phase 1 would show refs with no human-readable labels.

## Note 17: `get_subdomain_context()` String Join Confirmed Safe

**Seam ref:** Seam C, `schema.py:360-388`
**Observation:** Verified the three join patterns that caused Phase 4 failures:
- Line 375: `', '.join(values)` — FPL FIELD_ENUMS now all strings (Note 7) ✓
- Line 379: `.get(subdomain, "")` — FPL SEMANTIC_NOTES now keyed by subdomain (Note 8) ✓
- Line 384-386: `parts.append(examples)` — FPL SUBDOMAIN_EXAMPLES now strings (Note 9) ✓
**Impact:** These seams should pass cleanly. Layer 2 tests will confirm.

---

## Note 12: `price` Not `now_cost`

**Spec ref:** Section 10 (schema)
**Decision:** All FPL domain code uses `price` (decimal, in millions — e.g., 8.0) not `now_cost` (integer, in tenths — e.g., 80).
**Rationale:** The FPL API returns `now_cost` in tenths of millions (80 = £8.0m). The data pipeline (`fpl_client.py:207`) divides by 10 and stores as `price DECIMAL(4,1)` on the players table. The spec section 10 schema defines `price` on both `players` and `player_snapshots`. All domain code (entity processing, prompts, examples, headline columns, formatting) was updated. No `/10` conversion needed — the DB already has the decimal value.

---

## Phase 6: Core Decoupling Notes (2026-02-15)

## Note 18: `get_entity_recency_window()` — Configurable Turns Window

**Finding ref:** Core Finding #1
**Decision:** Added `get_entity_recency_window() -> int` to DomainConfig (default: 2). Updated 5 call sites to fetch from domain instead of hardcoding.
**Rationale:** FPL data tables (50-row player_gameweeks) may want `turns_window=1` to evict faster. `id_registry.py:get_active_entities()` now accepts `turns_window: int | None = None` — if None, fetches from domain. `builders.py:_get_active_entities()` is special: it reimplements recency logic on serialized `registry_data` dict (not a registry call), so it imports `get_current_domain` inline.

## Note 19: `get_fk_field_aliases()` — Domain-Driven FK Remapping

**Finding ref:** Extraction item #3 (parent_recipe_id)
**Decision:** Added `get_fk_field_aliases() -> dict[str, str]` to DomainConfig (default: `{}`). Replaced `id_registry.py:823` hardcoded `parent_recipe_id` check with `aliases.get(fk_field, fk_field)`.
**Rationale:** `parent_recipe_id` is kitchen-specific. Kitchen returns `{"parent_recipe_id": "recipe_id"}`. FPL inherits empty default.

## Note 20: `CRUDMiddleware.post_read()` Hook

**Finding ref:** Core Finding #2
**Decision:** Added `async post_read(records, table, user_id) -> list[dict]` to CRUDMiddleware. Inserted in `crud.py:db_read()` between `query.execute()` and `return`.
**Rationale:** Integer FK enrichment (manager_id → name) can't use UUID-based FK enrichment. `post_read` lets domains transform results after query. Default: pass-through.

## Note 21: `get_prompt_log_adapter()` — Domain-Driven Logging

**Finding ref:** Decoupling item D4
**Decision:** Added `get_prompt_log_adapter()` to DomainConfig (default: `None`). Kitchen returns its Supabase client. `prompt_logger.py` uses domain adapter instead of importing kitchen.
**Rationale:** `prompt_logs` table only exists in Kitchen's Supabase. `None` return cleanly disables DB logging for other domains. File logging still works. Existing try/except preserved.

## Note 22: Pyproject Extras Split

**Finding ref:** Extraction item #4
**Decision:** Core deps stay in `[project.dependencies]`. Kitchen-specific deps moved to `[project.optional-dependencies.kitchen]`. FPL has no extra deps.
**Rationale:** typer/rich stay in core (CLI shared). recipe-scrapers, extruct, fastapi, uvicorn, bcrypt, python-multipart, sse-starlette → `[kitchen]` only.
