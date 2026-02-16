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
