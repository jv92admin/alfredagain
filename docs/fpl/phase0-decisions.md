# FPL Domain — Phase 0 Decision Doc

> **Status:** All 3 open questions resolved. Verified against core code.
> **Date:** 2026-02-14
> **Blocks:** Phase 2 (FPLConfig Implementation)

---

## Question 1: EntityDefinitions for Data Tables

**PM Handoff Reference:** `docs/ideas/pm-handoff.md` → Question 1
**Spec Reference:** `fpl-domain-spec.md` § 1

### Decision: All 11 FK-bearing tables get EntityDefinitions. Spec is correct.

### Evidence

**1a. FK translation requires EntityDefinitions — confirmed.**

`src/alfred/core/id_registry.py:808`:
```python
def _get_fk_fields(self, table: str) -> list[str]:
    domain = _get_domain()
    entity = domain.entities.get(table)
    if entity:
        return entity.fk_fields
    return []
```

Direct `dict.get(table)` lookup. No EntityDefinition = `[]` = raw UUIDs in LLM context. No alternative path exists. Every table with UUID FK columns **must** have an EntityDefinition or FK translation silently breaks on reads.

**1b. No lighter-weight alternative exists — confirmed.**

There is no mechanism to register FK fields without also registering the table as a ref-producing entity. The `entities` dict is the single source of truth for both. This is a core design choice, not a bug — the two concerns are coupled in `id_registry.py`.

**1c. Ref clutter is managed — confirmed.**

`src/alfred/core/id_registry.py:996-1023` — `get_active_entities(turns_window=2)`:

```python
if self.current_turn - last_ref_turn <= turns_window:
    recent_refs.append(ref)
elif ref in self.ref_active_reason:
    retained_refs.append(ref)
```

Refs from data table rows (e.g., `pgw_1` through `pgw_50`) fall out of **prompt context** after 2 turns with no reference. They persist in registry memory (`ref_to_uuid` dict) but are invisible to the LLM. Memory growth is bounded by session lifetime.

Additionally, `Understand` actively curates: it can call `set_active_reason()` to retain important refs or let ephemeral ones expire naturally. The spec's prompt guidance ("data table rows are ephemeral — demote them") aligns with this mechanism.

**Hardcoded call sites:** `turns_window=2` appears at 4 locations:
- `context/builders.py:357` — Think/Act context
- `context/entity.py:95` — Entity context builder
- `graph/nodes/act.py:793` — Act node
- `core/id_registry.py:1058` — Frontend context

Making `turns_window` domain-configurable is a small core change (add to DomainConfig protocol, pass through at call sites). **Not for v1** — violates guardrail #1 (zero core changes). Document in `core-findings.md` for future.

### Action
- Implement all 11 EntityDefinitions as specified in `fpl-domain-spec.md` § 1
- Prompt engineer: add curation guidance to `understand_content.py` — data table refs are ephemeral, reference entity refs are cross-turn stable
- Log in `core-findings.md`: "Entity recency window (`turns_window`) should be domain-configurable via DomainConfig"

---

## Question 2: Denormalization for Integer FK Labels

**PM Handoff Reference:** `docs/ideas/pm-handoff.md` → Question 2
**Spec Reference:** `fpl-domain-spec.md` § 4

### Decision: Denormalize (Option C). Spec is correct.

### Evidence

**2a. Core's enrichment path genuinely breaks for integer FKs — confirmed.**

`src/alfred/tools/crud.py:594-598`:
```python
result = await db_read(
    DbReadParams(
        table=table,
        filters=[{"field": "id", "op": "in", "value": uuids}],
        columns=["id", name_col],
    ),
    user_id,
)
```

`_enrich_lazy_registrations` queries `WHERE id IN (uuids)`. The `id` field is a UUID PK. For `manager_links`, the `id` is a UUID but the `fpl_manager_id` (the integer the LLM needs to label) is a different column entirely. There's no `lookup_column` parameter — the function hardcodes `"id"` as the filter field. Integer FKs cannot go through this path.

**2b. No `post_read` hook exists — confirmed.**

`CRUDMiddleware` in `src/alfred/domain/base.py:110` has `pre_read()` only. There is no `post_read()` method in the base class. Adding one would be a core change (guardrail #1 violation).

**2c. Denormalization is the correct v1 call.**

- Zero core changes required
- Labels come from the DB directly — no enrichment lookup, no middleware complexity
- Staleness window is negligible: FPL manager names don't change mid-season, league names are static, and re-sync fixes any drift
- The ingestion pipeline already touches these tables — adding a `manager_name` column during sync is trivial

**2d. Table coverage is complete — confirmed.**

| Integer FK | Tables with denormalized column | Column |
|------------|--------------------------------|--------|
| `manager_id` | squads, transfers, manager_seasons, league_standings | `manager_name` |
| `league_id` | league_standings | `league_name` |

`transfer_plans` correctly excluded — user-owned, always the user's own team (manager_id auto-injected from session cache). No labeling needed.

### Action
- Implement denormalized columns as specified
- `get_fk_enrich_map()` returns 7 UUID FK columns ONLY — `manager_id` and `league_id` explicitly excluded
- Log in `core-findings.md`: "`post_read` hook would be the general solution for integer FK enrichment. Consider adding to CRUDMiddleware for v2 if other domains hit similar patterns."

---

## Question 3: Hook Execution Order

**PM Handoff Reference:** `docs/ideas/pm-handoff.md` → Question 3
**Spec Reference:** `fpl-domain-spec.md` § 10

### Decision: Spec's hook order is correct. `pre_read` is the right hook.

### Evidence

**3a. Execution order verified in code.**

`src/alfred/tools/crud.py` — `execute_crud()`:

```
Line 493:  _translate_input_params()     ← refs → UUIDs (core's standard resolution)
Line 501:  middleware = get_crud_middleware()
Line 506:  result = await db_read(...)    ← enters db_read()
```

Inside `db_read()`:
```
Line 171:  middleware.pre_read(params, user_id)  ← receives params with UUIDs already resolved
Line 188+: build Supabase query
Line 245:  execute query
```

The sequence is exactly:
1. `_translate_input_params()` — `mgr_3` → UUID (core)
2. `pre_read()` — UUID → integer via `manager_bridge[UUID]` (FPL middleware)
3. Query executes with integer `manager_id`

**3b. `pre_read` is the correct hook point — confirmed.**

`pre_read` in `CRUDMiddleware` (base.py:110) receives `DbReadParams` and returns `ReadPreprocessResult`. It can:
- Modify params (rewrite filters) — exactly what FPL needs for UUID→integer translation
- Add select additions, pre-filter IDs, OR conditions
- Short-circuit with empty results

The filter rewrite capability is the key: FPL middleware detects `manager_id` with a UUID value in the filters, looks up `manager_bridge[UUID]` → integer, and replaces the filter value. Clean, no DB hit, O(1) dict lookup.

**3c. Edge case: "my squad" (no manager_id filter).**

When the user says "show my squad" without specifying a manager, the LLM omits `manager_id` from filters. `pre_read` must detect this for manager-scoped tables and auto-inject `manager_id = {primary_manager_id}` from the session cache. This is the same `pre_read` hook — it checks for missing manager_id on tables in `["squads", "transfers", "manager_seasons", "league_standings"]`.

### Action
- Implement `FPLMiddleware.pre_read()` with two behaviors:
  1. UUID → integer translation when `manager_id` filter contains a UUID
  2. Auto-injection of primary `manager_id` when no filter present on manager-scoped tables
- Same pattern for `league_id` on `league_standings`

---

## Tensions Found

### Tension 1: `turns_window` is hardcoded

`get_active_entities(turns_window=2)` is called at 4 sites, all hardcoded to `2`. FPL data tables (50-row `player_gameweeks` reads) may want `turns_window=1` to evict faster. Not blocking — 2 is fine for MVP. Core roadmap item.

### Tension 2: No `post_read` hook

`CRUDMiddleware` has `pre_read` but no `post_read`. FPL works around this via denormalization. If a future domain needs to transform *results* (not just filters), core needs a `post_read` method. Low priority — denormalization is adequate.

### Tension 3: `get_scope_config()` is abstract but appears dead

Defined in protocol, required to implement, but not called by any pipeline node in current core. FPL should return `{}` and flag for cleanup.

### Tension 4: Entity dict must be keyed by table name

`_get_fk_fields()` does `domain.entities.get(table)` — table name, not `type_name`. The spec's EntityDefinitions use `type_name: "player"` but the dict key must be `"players"` (the table). Not a tension per se, but a gotcha that will bite if the implementer uses type_name as keys.

---

## Decisions Needed: None

All 3 questions are resolved by reading code. No product judgment calls required.
The spec's positions on all 3 questions are correct. Proceed to Phase 2.
