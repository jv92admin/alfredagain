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

## Note 3: `manager_seasons` Has No EntityDef; `league_standings` Added in Phase 7B

**Spec ref:** Section 1, entity registration table
**Decision (Phase 4):** These tables have only integer FKs. No UUID FKs means no need for EntityDefs. The spec explicitly excludes them.
**Update (Phase 7B):** Added `league_standings` EntityDef with `type_name="standing"`, `label_fields=["manager_name", "team_name"]`. Without it, league standing records had bare ref labels (`league_standing_1`) — Reply hallucinated data from prompt examples because it had no real data to present. The EntityDef also enables `compute_entity_label` to build "Manager Name (Team Name)" labels. `manager_seasons` remains excluded (no current use case requiring entity tracking).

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

---

## Phase 7A: Live Chat Run Notes (2026-02-16)

## Note 23: Fallback Schemas Are Load-Bearing

**Spec ref:** N/A (core infrastructure)
**Decision:** Implemented `FALLBACK_SCHEMAS` for all 6 subdomains with real column definitions from the live DB.
**Rationale:** The FPL Supabase does not have the `get_table_columns` RPC function that core's `schema.py:135` calls. Without fallback schemas, every table shows "Schema unavailable" in Act prompts. The LLM must guess column names — causing most queries beyond simple auto-injected squad reads to fail. `get_fallback_schemas()` was initially documented as "dead/minimal stub immediately" — it is not dead. It's the LLM's view of the database when the RPC doesn't exist.

**Before fix:** Tests 2, 3, 4 failed on position filtering, column access, and player queries.
**After fix:** Tests 2, 3 turn 2, 4 turn 3, 5 turn 1 all pass with real data.

## Note 24: Position Filtering Is a Two-Step Operation

**Spec ref:** Section 10 (schema)
**Decision:** Updated scouting examples to show the two-step pattern: (1) read positions table for UUID, (2) filter players by position_id UUID.
**Rationale:** `position_id` on the players table is a UUID FK to the positions table. The original example used `"pos-mid"` — a fabricated value. The LLM needs to either: (a) read positions first and use the returned UUID, or (b) use the FK-enriched short_name in results. Pattern (a) is the correct approach for filters. This two-step pattern is also documented in the fallback schemas with a note.

## Note 25: FILTER_SCHEMA Kitchen Bleed

**Spec ref:** N/A (core issue)
**Observation:** Core's `FILTER_SCHEMA` constant (`tools/schema.py:288-314`) includes Kitchen-specific `similar` operator docs and `_semantic` filter examples about recipe queries. This content appears in every FPL Act prompt. Not a blocker but confusing.
**Action:** Logged as core-findings.md Finding #7. Not fixed here — core owns that constant.

## Note 26: Remaining Test Failures After Schema Fix — RESOLVED in Phase 7B

All crash-level failures from Phase 7A resolved. Root causes and fixes:

**Bug 1: HEADLINE_COLUMNS omitted `id` (crash).** Middleware's `HEADLINE_COLUMNS` for `players` and `player_gameweeks` didn't include `id`. Core's `translate_read_output` requires `id` for entity registration. Without it, `ref` was never assigned → `UnboundLocalError` on the FK-label fallback (line 315). **Fix:** Added `id` to both headline column lists.

**Bug 2: `translate_read_output` unguarded `ref` variable (crash).** When a record lacked `id`, the `ref` variable was never assigned but used on line 315. **Fix:** Initialize `ref = None` before the loop. (Core change: `id_registry.py`.)

**Bug 3: LLM passing null filter values (crash).** The LLM sometimes passes `{"field": "manager_id", "op": "=", "value": null}` when it doesn't know the value (expects middleware to fill it). The null value reaches Supabase as the string `"None"` → "invalid input syntax for type integer: 'None'". **Fix:** Middleware strips null-value filters before processing.

**Bug 4: `league_standings` in MANAGER_SCOPED_TABLES (logic).** Auto-injecting `manager_id` on league standings filters to just the user's row. League queries need ALL managers. **Fix:** Removed `league_standings` from `MANAGER_SCOPED_TABLES`.

**Bug 5: `league_standings` had no EntityDef (labels).** Without it, entity labels were bare refs (`league_standing_1`). Reply hallucinated data from prompt examples. **Fix:** Added EntityDef with `type_name="standing"`, label from `manager_name (team_name)`.

**Remaining quality issues (not crashes):** LLM occasionally uses wrong column names (e.g., `fixtures.event` instead of `gameweek`). Watchlist writes fail on ref→UUID translation in the create path. These are prompt tuning / iterative improvements.

## Note 27: HEADLINE_COLUMNS Must Include `id`

**Spec ref:** N/A (implicit core contract)
**Decision:** Always include `id` in any HEADLINE_COLUMNS entry.
**Rationale:** Core's `translate_read_output` assumes every record has an `id` field for entity registration. If middleware selects only headline columns and omits `id`, the registry cannot assign refs, track labels, or translate FK fields. The UnboundLocalError was the symptom; the missing `id` column was the cause. This is an implicit contract: **any column subsetting by middleware must preserve `id`.**

## Note 28: Null Filter Stripping in Middleware

**Spec ref:** N/A (LLM behavior mitigation)
**Decision:** FPL middleware strips filters where `value is None` before processing.
**Rationale:** When the Act LLM doesn't know a filter value (e.g., current gameweek, primary manager_id), it sometimes passes `null` instead of omitting the filter entirely. The prompt instructs "middleware auto-injects" but the LLM still adds the filter with null. Stripping null filters restores the "no filter present" state that triggers auto-injection. This is a domain-level mitigation for LLM behavior — core could also benefit from this pattern.

## Note 29: Act Column Name Bug — `event` vs `gameweek`

**Spec ref:** Act read injection (`act_injections.py`)
**Decision:** Fixed GW-aware query example from `"field": "event"` to `"field": "gameweek"`.
**Rationale:** The FPL API uses `event` internally, but our `player_gameweeks` table normalizes the column to `gameweek`. The Act read injection example was teaching the LLM the wrong column name. Act was observed using `event` in actual queries, causing Supabase errors or silent misses.

## Note 30: Core Act "All IDs" Directive + Step Note Nudge

**Spec ref:** Core act.py `_format_current_step_results()`, core injection.py `_build_decision_section()`
**Decision:** Softened the system-generated "All IDs" block from a directive ("Use these in `in` filter for next step") to informational ("IDs from this read"). Improved the `note_for_next_step` nudge to ask Act to describe what it accomplished and which IDs/refs the next step should use.
**Rationale:** The directive language was causing Act scope creep — after reading 15 squad records, Act would freelance (e.g., read fixtures) instead of following Think's plan. The `note_for_next_step` is the correct mechanism for cross-step context; the system-generated ID list should be informational, not instructional.

## Note 31: Future Work — Context Injection Tuning

**Status:** DEFERRED to post-repo-split domain iteration.
**Observation:** FPL's `INJECTION_STRIP_FIELDS` is minimal (id, user_id, created_at, updated_at, fpl_id). Live chat runs show noisy columns reaching the LLM — raw `manager_id` integers, `slot` numbers, repeated `gameweek` values across all rows. The existing `format_record_for_context()` already accepts `table` and respects strip fields, so per-table tuning is just configuration, not engineering. Decisions on what to strip (e.g., is `manager_name` useful for rival comparisons? is `gameweek` useful for multi-GW reads?) require more domain understanding through live iteration.

## Note 32: Future Work — Think Path Guidance

**Status:** DEFERRED to post-repo-split domain iteration.
**Observation:** FPL Think injections have good subdomain + workflow documentation, but lack the operational query chain guidance that Kitchen's Think has refined over time. Key gap: Think doesn't know that "show my players" requires squads (player_ids) → players (details) as a two-step chain. Similarly, captain comparison needs squads → player_gameweeks → fixtures as a three-step chain. Adding a "Query Chains" section to `think_injections.py` with explicit table→table paths per use case would reduce Act misdirection.

## Note 33: Future Work — Test Run Findings (run 20260218_213320, test5_league)

**Status:** DEFERRED to post-repo-split prompt tuning.
**Test:** "show my league standings" → "compare my squad with the league leader"
**Turn 1:** PASS — 22 real standings returned.
**Turn 2:** Partial — user's squad read works, leader's squad read fails silently.

**Finding A: Act skips reads when previous step data is in context.**
Step 2 goal: "Read current squad for Rishwanth R (league leader) for GW26." Act made 0 tool calls, immediately called `step_complete`, and passed the USER's squad data (from step 1) as the leader's. Result summary even says "Vignesh Jeyaraman" (the user) instead of the leader. Root cause: step 1's full 15-row squad result is injected into step 2's "Previous Step Results" section. gpt-4.1-mini sees squad data in context and takes the lazy path. This is a prompt discipline issue — Act needs stronger guardrails that read steps MUST make at least one db_read call.

**Finding B: Think step descriptions lack concrete filter handles for rival reads.**
Think said "Read current squad for Rishwanth R (league leader)" — a natural language description. Act doesn't know HOW to query this. The standings entity context shows `manager_id: 5324901` for the leader, but Act would need to know to extract that integer and filter `squads` by it. Fix: Think should include the entity ref or manager_id in step descriptions for rival reads, e.g., "Read squads filtered by manager_id from standing_1."

**Finding C: Reply reordered standings rankings.**
Entity data shows `standing_1: Krishanth Kanakarajah, rank: 1, total_points: 1503`. But Turn 1 Reply output showed "1. Rishwanth R" as the top manager. Reply hallucinated or reordered the rankings. This cascaded — Think referenced "Rishwanth R" as the leader (from the conversation summary) instead of Krishanth (the actual rank 1). Likely cause: Reply formatted standings from entity context but didn't sort by the `rank` field.

**Finding D: Act scope creep within step 1.**
Step 1 goal: "Read current squad for Vignesh Jeyaraman." Act correctly read squads (tool call 1), then players by ID (tool call 2 — good chaining). But then made a 3rd tool call to read the `teams` table for team short names — unnecessary since `_team_id_label` was already enriched in the player read results. This is the same scope creep pattern from earlier runs, now reduced but not eliminated.

---

## Appendix: Lessons from FPL — Implicit Contracts for Domain Builders

> FPL is Alfred's second domain — the one that proves the API. Kitchen couldn't surface these
> patterns because it was built simultaneously with core. Every discovery below — label regression
> on column subsets, FK-dependent label ordering, composite labels for relationship-only entities —
> is a pattern that any future domain builder will hit. They're not bugs, they're the implicit
> contract of building on Alfred's core.
>
> This appendix captures the raw material for a "Building Domains on Alfred" framework guide.
> Once FPL stabilizes, the universal patterns should be folded into
> `docs/architecture/domain-implementation-guide.md` so domain #3 gets them upfront.

### A1. Entity Design

Which tables get full EntityDefinitions, which are reference-only, when to use `detail_tracking`, and what `label_fields` actually controls.

**What we learned:**

- **All FK-bearing tables need EntityDefinitions.** There is no lighter alternative. Core's `_get_fk_fields()` requires an EntityDef to know which fields are FKs. If a table has FK columns and you want ref translation, it needs an EntityDef. Period.
- **Reference vs data entities are a real distinction.** Players, teams, managers, leagues are *reference entities* — cross-turn stable, low volume, worth keeping in context. Squad rows, gameweek stats, fixture rows are *data entities* — ephemeral, high volume, should be evicted aggressively. This distinction doesn't exist in the DomainConfig protocol; it lives in prompt content and `get_entity_recency_window()`.
- **`label_fields` drives what the LLM sees.** When a ref appears in the active entities block, the label comes from `compute_entity_label()` which uses `label_fields`. If your label fields aren't in the column subset returned by a read (e.g., headline columns mode), the label regresses to the bare ref. This is a silent correctness issue — the LLM loses the human-readable name.
- **`detail_tracking` is for summary/full distinction.** Only use it on entities where you want the Think node to know "this entity was read as a summary, a full read might add value." FPL uses it on `players` — headline columns return a summary, a follow-up "tell me more about player_3" triggers a full read.
- **Entities with no natural primary field** (like `manager_links`, a join between a user UUID and an FPL integer ID) need `compute_entity_label_from_fks()` to build composite labels from their FK targets. The entity itself has no name — its identity is the relationship it represents.

### A2. Label Resolution

How `primary_field` drives labels, what happens when columns are missing, how `compute_entity_label_from_fks()` works for join-identity entities, and the ordering dependency.

**What we learned:**

- **Labels can regress.** If entity `player_1` was labeled "Salah" on a full read, then a subsequent read returns the same row with a column subset that doesn't include `web_name`, core re-calls `compute_entity_label()` and gets back `player_1` (the bare ref) because the name field is absent. **Fix:** Core should never downgrade a real label to a bare ref. This is a universal correctness guard — affects Kitchen too if a recipe is re-read with a column subset missing `name`.
- **FK-dependent labels require ordering.** If `fixtures` entities are labeled "Arsenal vs Chelsea" using FK lookups on `team_h_id` and `team_a_id`, the team entities must already be in the registry when fixture rows are processed. In practice, this is naturally satisfied by how CRUD calls flow — squad reads pull in team FKs first. But a cold-open query like "show me this weekend's fixtures" (before any squad read) might not have teams registered yet. The label falls back to refs and upgrades on the next read that pulls in teams.
- **`compute_entity_label_from_fks()`** is the hook for entities whose identity is a relationship, not a property. Default is no-op (returns `None`, falls through to standard label logic). FPL overrides it for fixtures (team_h vs team_a). Kitchen doesn't need it because all Kitchen entities have natural names.

### A3. FK Enrichment

`get_fk_enrich_map()` for UUIDs, middleware `post_read` for integer FKs, the difference between enrichment (output-side) and translation (input-side).

**What we learned:**

- **Two completely different FK systems.** Core's FK enrichment pipeline (`_enrich_lazy_registrations`) works exclusively with UUIDs — it does `WHERE id IN (uuids)` to fetch labels. Integer FKs (`manager_id`, `league_id` in FPL) can't use this path. Integer FK labels must come from either (a) denormalized columns on the source table, or (b) `post_read` middleware that enriches after query.
- **Enrichment is output-side, translation is input-side.** When a user says "show player_3's stats", the ref `player_3` is *translated* to a UUID by the registry (input-side). When results come back with a `team_id` UUID, that UUID is *enriched* with the team name (output-side). Different paths: translation is `SessionIdRegistry._translate_input_params()`, enrichment is `_enrich_lazy_registrations()` → `apply_enrichment()`.
- **Enrichment is two-phase.** Phase 1: `translate_read_output()` assigns refs and queues FKs for enrichment. Phase 2: `apply_enrichment()` resolves the queue by fetching names from the target table. Testing only phase 1 gives you refs with no labels.
- **`get_fk_enrich_map()` must only include UUID FKs.** Including integer FKs causes core to attempt `WHERE id IN (integers)` on a UUID primary key column — silent failure, no enrichment, no error.

### A4. Middleware Patterns

When to use `pre_read` vs `post_read`, how to inject default filters, how to handle non-UUID foreign keys, and stateful middleware.

**What we learned:**

- **`pre_read` receives UUIDs, not refs.** Core's `_translate_input_params()` fires before `execute_crud()` passes params to middleware. By the time `pre_read` sees the filter, `mgr_3` has already been translated to a UUID. FPL then translates UUID → integer via the bridge dict. Two-stage translation: ref → UUID (registry) → integer (middleware).
- **`post_read` is for output-side enrichment.** Use it when your domain has FK types that core's UUID-based enrichment can't handle. FPL uses it to inject `manager_name` from the bridge dict into query results for tables with integer `manager_id` columns.
- **Stateful middleware requires a singleton.** Core calls `get_crud_middleware()` once per CRUD operation, not once per session. Without caching the instance, bridge dicts and other state are lost between calls. This is an undocumented contract — Kitchen's stateless middleware masks the issue entirely.
- **Default filter injection belongs in `pre_read`.** "If no manager_id filter on a manager-scoped table, auto-inject the primary manager" is middleware logic, not prompt engineering. The LLM shouldn't need to know about default scoping.
- **Default limits belong in middleware too.** Tables that can return 500+ rows need a default `limit: 50` injected in `pre_read` unless the LLM explicitly requested more. Protects against context window blowout.

### A5. Prompt Tuning

How entity counts affect context windows, what the LLM actually sees in the active entities block, how to write personas and examples that account for Alfred's read → analyze → generate flow.

**What we learned:**

- **Entity volume drives prompt design.** Kitchen has ~10-30 entities in context at any time. FPL can have 50+ (a full squad read registers 15 squad rows, each with player and team FKs — 45 entities in one read). `get_entity_recency_window()` directly controls how fast these evict from the active entities block that Think and Act see.
- **The LLM sees refs, not UUIDs.** In the active entities block, the LLM sees `player_1: Salah (FWD, £12.5m)` — never the underlying UUID. The quality of that label depends entirely on `compute_entity_label()` and whether the right columns were in the read. Bad labels = confused LLM.
- **Two entity tiers in prompts.** Prompt content must teach the LLM that data table refs (squad_1, pgw_1, fix_1) are ephemeral — demote them if the user hasn't referenced a specific one. Reference entity refs (player_1, team_1, mgr_1) are cross-turn stable and worth keeping. This isn't in the protocol — it's prompt engineering that accounts for the entity lifecycle.
- **Personas shape step behavior, not just tone.** A persona for `act/read` should emphasize filter construction and table selection. A persona for `act/analyze` should emphasize data interpretation and domain rules (e.g., no-prediction). The persona isn't just "you are an FPL expert" — it's "you are building a CRUD step plan" or "you are interpreting data without recommending actions."
- **Examples must show the actual output format.** The LLM doesn't learn from description alone. Each prompt stage needs at least one worked example showing the exact JSON/markdown structure expected. A concrete example of a 3-step plan for "compare midfielders" teaches more than any generic instruction.
- **Live chat runs are the last-mile eval.** Unit tests validate structure. Live runs validate prompt *behavior* — do personas sound right? Are examples guiding the LLM toward good plans? Does reply format feel natural? This feedback loop (run → observe → tune prompt → run again) is where prompt quality actually improves. Traces from LangSmith or file-based prompt logs (`ALFRED_LOG_PROMPTS=1`) are the raw material for this iteration.

### Meta: Why This Appendix Matters

The more we refine the FPL implementation, the more we solidify the seam — the metadata and the contract required to snap on another domain. FPL is the second customer. These aren't FPL-specific lessons; they're the framework guide that domain #3 won't have to learn the hard way.
