# FPL Domain Spec — PM Handoff

> **Status:** ✅ All 3 open questions resolved (2026-02-14). Answers verified
> against core code. See `docs/fpl/phase0-decisions.md` for full decision doc.
> Phase 2 (FPLConfig implementation) is unblocked.

---

## How to read the spec

The spec (`fpl-domain-spec.md`) defines `FPLConfig` — the domain protocol
that lets Alfred operate as an FPL data companion. It's organized in layers:

| Section | What it covers | Read for |
|---------|---------------|----------|
| 0. System Identity | Alfred's persona, tone, tenets | Product voice |
| 1. Entity Definitions | Every table's EntityDefinition + fk_fields | **Open Question 1** |
| 2. Data Model | Three layers: master, subview, user-owned | Architecture overview |
| 3. Subdomains | Six query domains (squad, scouting, market, league, live, fixtures) | Feature scope |
| 4. FK Enrichment Map | Column → table mappings for UUID FKs + denormalization rationale | **Open Question 2** |
| 5. Data Ownership | Binary ownership model (user_owned_tables vs reference) | Scoping rules |
| 6. Session Bootstrap | primary_manager_id, current_gw caching | Init sequence |
| 7. CRUD Patterns | Read/write/delete patterns per subdomain | Implementation reference |
| 8. UNDERSTAND Routing | Quick-mode vs full pipeline decision tree | Pipeline entry |
| 9. ANALYZE Layer | LLM-only analysis for MVP | Future boundary |
| 10. Schema + Middleware | Table definitions, RLS, middleware behaviors + hook order | **Open Question 3** |
| 11. Error Handling | Domain-specific error patterns | Edge cases |
| 12. Test Cases | 8 end-to-end scenarios | Validation |
| 13-16. | Edge cases, prompt templates, config summary, future work | Reference |

**Start with sections 1, 4, and 10** — those are where the open questions live.

---

## Key decisions already made

These were resolved across review rounds 1-3. Listed here so the PM doesn't
re-litigate them, but can flag concerns.

### 1. Dual-key pattern (UUID + integer)

Every FPL API table has a UUID `id` (PK for Supabase/Alfred) and an integer
`fpl_id` (natural key from the FPL API). Alfred's entity system uses UUIDs
internally. The FPL API integers are preserved for API lookups and
cross-referencing.

**Why:** Alfred core expects UUID PKs. FPL API returns integers. We need both.

### 2. Binary ownership model

`user_owned_tables = {"manager_links", "watchlist", "transfer_plans"}` —
everything else is read-only reference. No mixed ownership, no per-row
ownership on reference tables.

**Why:** Simplest model. Manager data is public (anyone can query any manager's
squad via the FPL API), so it's reference data filtered by manager_id, not
user-owned data.

### 3. manager_id INPUT translation via cached bridge

When the LLM writes `manager_id: mgr_3` in a filter:
1. Core's standard ref resolution converts `mgr_3` → UUID
2. FPL middleware `pre_read` does `manager_bridge[UUID]` → integer (O(1) dict lookup)
3. Query executes with the integer

The bridge is cached at session init — `manager_links WHERE user_id = {user}`
→ `{UUID: fpl_manager_id, ...}`. Same pattern for `league_bridge`. Middleware
never hits the DB for translation — effectively the same cost as core's
standard two-step ref resolution chain.

**Why:** `squads.manager_id` is an integer column (from FPL API), but Alfred's
entity ref system produces UUIDs. Cached bridge eliminates the DB round-trip.

### 4. Six subdomains (renamed from v1)

squad, scouting, market, league, live, fixtures. "Transfers" subdomain was
renamed to "market" to avoid confusion with the `transfers` table.

### 5. `fpl_player_id` → `player_id` rename

All tables now use `player_id` (UUID FK → players.id) instead of
`fpl_player_id`. Consistent with `team_id`, `position_id` naming.

### 6. Leagues as a dimension table

New `leagues` table: id, fpl_id (unique), name, created_at. Used as FK target
and for entity refs (`league_1` → "Work League").

---

## Open questions — decisions needed

### Question 1: EntityDefinitions for data tables

**Context:**

In the current spec, we've added EntityDefinitions for 11 tables (not just
the 4 "reference entities"). This is because `_get_fk_fields(table)` only
returns FK columns if the table has an EntityDefinition — without one, read
results contain raw UUIDs instead of entity refs.

For example, `squads` needs an EntityDefinition with `fk_fields: ["player_id"]`
so that when Alfred reads a squad, the player_id column gets translated to
`player_3` (Salah) instead of showing a raw UUID.

**The side effect:** Ref registration is unconditional in core. Every row with
an `id` field gets a ref assigned (`squad_1`, `pgw_1`, `fix_1`...) regardless
of whether anyone will reference it across turns. These refs are harmless if
they expire quickly, but could clutter the entity registry.

**What we need to know:**

1. **Does core handle "high-volume" EntityDefs gracefully?** A single
   `player_gameweeks` read could return 50 rows, each getting a ref
   (`pgw_1` through `pgw_50`). Across a few turns of exploration, the
   registry could have hundreds of refs for rows nobody will reference.
   Is there a TTL / eviction mechanism? Is there a performance concern?

2. **Is there a lighter-weight alternative?** Can a table get FK field
   translation on reads WITHOUT becoming a ref-producing entity? If so,
   we'd prefer that for data tables like `player_gameweeks`, `fixtures`,
   `league_standings` — they need FK translation but nobody says
   "that pgw_47" across turns.

3. **If no alternative exists, are we OK with the clutter?** The refs
   expire after 2 turns with no reference (per our understanding). If
   that's correct, the clutter is temporary and harmless. Confirm?

**Current spec position:** All 11 FK-bearing tables have EntityDefinitions.
See section 1, "Data tables (FK translation on reads)" block.

---

### Question 2: Denormalization for integer FK labels

**Context:**

`manager_id` and `league_id` are FPL API integers, not UUIDs. Core's
`_enrich_lazy_registrations` queries `WHERE id IN (uuids)` — this breaks
for integer FKs because `manager_links.id` is a UUID, not the integer.

We need human-readable labels on OUTPUT (e.g., showing "Rishwanth" instead
of `6578679` in squad results). Three options were considered:

| Option | What | Core change? | Trade-off |
|--------|------|:------------:|-----------|
| A. Core extension | Add `lookup_column` param to `_enrich_lazy_registrations` | Yes | Clean, but changes core for one domain's edge case |
| B. `post_read` hook | Add `post_read` to CRUDMiddleware, FPL overrides it | Yes (1 method) | Backwards-compatible, but still a core change |
| **C. Denormalize** | Add `manager_name`, `league_name` columns to tables during ingestion | **No** | Labels can go stale between syncs |

**What we need to know:**

1. **Is denormalization the right v1 call?** It's the simplest — zero core
   changes, labels come from the DB. The staleness window is small (re-sync
   fixes it, and FPL manager names rarely change mid-season).

2. **Should we plan for Option B (post_read) in v2?** If other domains hit
   similar integer FK patterns, a `post_read` hook would be the general
   solution. Worth flagging for the core roadmap?

3. **Which tables get denormalized columns?** Current spec says:
   - `manager_name` on: squads, transfers, manager_seasons, league_standings
   - `league_name` on: league_standings

   `transfer_plans` is explicitly skipped — it's user-owned and v1 only
   plans for the user's own team (manager_id is always the primary,
   auto-injected from session cache). No need to label "whose plans."

   Is this complete? Any tables we're missing?

**Current spec position:** Denormalization (Option C). See section 4,
"Integer FK columns — denormalized, not enriched."

---

### Question 3: Hook execution order

**Context:**

The spec documents this execution order for a read with manager_id:

```
1. Standard CRUD ref resolution: mgr_3 → UUID  (execute_crud → _translate_input_params)
2. FPL middleware pre_read: UUID → integer       (db_read → pre_read)
3. Query executes with integer manager_id        ✅
```

This was corrected in review round 3 — the original spec had the order
backwards (FPL middleware first, then standard ref resolution).

**What we need to know:**

1. **Does this match the actual code?** Specifically: does `_translate_input_params`
   in `execute_crud()` fire BEFORE `pre_read()` inside `db_read()`?

2. **Is `pre_read` the right hook?** The middleware needs to intercept
   filter params after ref resolution but before the query. `pre_read`
   inside `db_read` is our assumption. Is there a better hook point?

If the order is wrong, the entire manager_id translation breaks — standard
ref resolution would see an integer (already translated by middleware) and
either skip it or error.

**Current spec position:** Standard ref resolution first, then middleware.
See section 10, "Middleware Behaviors" → "Hook order" diagram.

---

## Implementation readiness (updated 2026-02-14)

| Work stream | Blocked on | Can start? |
|-------------|-----------|:----------:|
| **Schema migrations** | Nothing | ✅ Yes |
| **Pipeline (FPL API sync)** | Schema | ✅ Yes (after schema) |
| **Domain config (FPLConfig)** | ~~Questions 1-3~~ | ✅ **Unblocked** |
| **Tests** | Domain config | Yes (after FPLConfig) |

All 3 questions resolved. See `docs/fpl/phase0-decisions.md`.

---

## What we were asking for (resolved)
   approved, we break into the 4 work streams above.
