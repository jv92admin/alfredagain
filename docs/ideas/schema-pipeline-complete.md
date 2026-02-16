# Schema & Pipeline — Complete

> **Date:** 2026-02-15
> **Status:** Implemented, synced, verified end-to-end.

---

## What's done

The two unblocked work streams from the PM handoff are complete:

1. **Schema** — Fresh Supabase schema matching spec section 10 exactly.
2. **Pipeline** — Full ETL from FPL API → Supabase, including all new tables
   and the UUID FK resolution layer the spec requires.

Both are live. The database has data in it right now.

---

## What was built

### Schema (`sql/001_schema.sql`)

14 tables, all with UUID primary keys (`gen_random_uuid()`), organized in
the three layers from spec section 2:

| Layer | Tables |
|-------|--------|
| **Master (dimensions)** | `positions`, `teams`, `gameweeks`, `leagues`, `players`, `fixtures` |
| **Master (facts)** | `player_gameweeks`, `player_snapshots` |
| **Manager subviews** | `squads`, `transfers`, `manager_seasons`, `league_standings` |
| **User-owned** | `manager_links`, `watchlist`, `transfer_plans` |

Every column, type, constraint, unique key, and index matches spec section 10.

**Key schema properties:**
- **Dual-key pattern**: UUID `id` (PK) + integer `fpl_id` (unique natural key) on
  all dimension tables — exactly as decided in PM handoff section "Key decisions
  already made #1."
- **UUID FK columns**: `team_id`, `position_id`, `player_id`, `home_team_id`,
  `away_team_id`, `player_in_id`, `player_out_id` are all UUID references. These
  are the columns that need `fk_fields` in EntityDefinitions (spec section 1).
- **Integer FK columns with denormalized labels**: `manager_id` and `league_id`
  remain integers (FPL API values). `manager_name` is denormalized onto `squads`,
  `transfers`, `manager_seasons`, `league_standings`. `league_name` and `team_name`
  are denormalized onto `league_standings`. This implements Option C from PM handoff
  Question 2.
- **RLS**: Enabled on user-owned tables (`manager_links`, `watchlist`,
  `transfer_plans`) with `auth.uid() = user_id` policies for full CRUD. Reference
  tables have RLS disabled for now — pipeline writes with the anon key during dev.
  Production should enable RLS with SELECT-only policies on reference tables.

### Pipeline (`src/pipeline.py`, `src/database.py`, `scripts/sync.py`)

The pipeline syncs all data from the FPL API into Supabase. The key addition
over the previous version is **UUID FK resolution** — the pipeline maintains
lookup caches (`{fpl_integer_id: supabase_uuid}`) for teams, positions, and
players, then uses them when writing to any table with UUID FK columns.

**Sync order (dependency-driven):**
```
Bootstrap:
  1. positions     → builds position UUID cache
  2. teams         → builds team UUID cache
  3. gameweeks     → no UUID FKs
  4. leagues       → no UUID FKs
  5. players       → uses team/position UUID caches, builds player UUID cache
  6. fixtures      → uses team UUID cache
  7. player_snapshots → uses player UUID cache

Gameweek sync:
  1. player_gameweeks  → uses player UUID cache
  2. league_standings  → integer FKs only, denormalized names from API
  3. squads            → uses player UUID cache, denormalized manager_name
  4. manager_seasons   → integer FKs only, denormalized manager_name
  5. transfers         → uses player UUID cache, denormalized manager_name
```

**New sync capabilities (vs previous version):**
- `sync_positions()` — syncs from bootstrap `element_types`
- `sync_leagues()` — extracts league metadata from standings endpoint
- `sync_manager_transfers()` — syncs from `/entry/{id}/transfers/`
- Manager name denormalization — fetches manager profiles, caches names,
  injects `manager_name` into squads/transfers/manager_seasons

---

## How to read the schema

**Option A: Supabase Dashboard (recommended)**

The schema is live in the Supabase project. Go to:
- **Table Editor** — browse tables, see rows, check column types
- **SQL Editor** — run queries directly

The project URL and anon key are in the `.env` file (or `env.example` for
the template). The project ref is `tptbhuadnqizujehmncj`.

**Option B: Read the SQL file**

`sql/001_schema.sql` is the single source of truth. It's structured in
sections:
1. DROP (cleanup)
2. Dimension tables (positions → teams → gameweeks → leagues → players)
3. Reference/fact tables (fixtures → player_gameweeks → player_snapshots)
4. Manager subview tables (squads → transfers → manager_seasons → league_standings)
5. User-owned tables (manager_links → watchlist → transfer_plans)
6. Indexes
7. RLS policies

Creation order respects FK dependencies — tables are created before any
table that references them.

**Option C: Spec section 10**

The spec's table definitions in section 10 are the design document. The
SQL file is a 1:1 implementation of those definitions.

---

## Connection details

| Property | Value |
|----------|-------|
| **Database** | Supabase (managed PostgreSQL) |
| **Client library** | `supabase-py` v2 (Python) |
| **Auth** | Anon key for pipeline writes (dev). Service role key for production. |
| **API style** | PostgREST (Supabase's REST layer over Postgres) |
| **RLS** | Enabled on user-owned tables. Disabled on reference tables (dev). |

The pipeline connects via `supabase.create_client(url, key)` and uses the
PostgREST API (not direct Postgres connections). All operations go through
the Supabase client's `.table().upsert()` / `.table().select()` methods.

For Alfred integration, the same Supabase project and tables are used. Alfred's
`db_read` / `db_create` / etc. would hit the same PostgREST API, with RLS
enforcing the ownership model.

---

## Current data (verified)

Last sync: 2026-02-15. Full sync completed successfully.

| Table | Records | Notes |
|-------|---------|-------|
| positions | 4 | GKP, DEF, MID, FWD |
| teams | 20 | All PL clubs |
| gameweeks | 38 | Full season, GW26 is current |
| leagues | 1 | "Abe Yaar" (configured league) |
| players | 817 | Full player pool with form, PPG, goals, assists, CS, bonus |
| fixtures | 380 | Full season schedule |
| player_snapshots | 817 | One snapshot (price, ownership, form) |
| player_gameweeks | 817 | GW26 stats |
| league_standings | 22 | All managers in "Abe Yaar" league |
| squads | 30 | 2 managers x 15 picks |
| manager_seasons | 52 | 2 managers x 26 GWs of history |
| transfers | 70 | Transfer history for 2 tracked managers |
| manager_links | 0 | User-owned, not populated by pipeline |
| watchlist | 0 | User-owned, not populated by pipeline |
| transfer_plans | 0 | User-owned, not populated by pipeline |

To backfill all gameweeks: `python scripts/sync.py --from-gw 1 --to-gw 26`

---

## What's still blocked (unchanged)

The 3 open questions from the PM handoff remain open. They block the
**Domain config (FPLConfig)** and **Tests** work streams — not schema or
pipeline.

The schema and pipeline are built to support whichever way those questions
resolve. Specifically:
- **Q1 (EntityDefinitions):** All UUID FK columns exist and are populated.
  Whether they get `fk_fields` on 4 tables or 11 tables is a config decision,
  not a schema change.
- **Q2 (Denormalization):** Already implemented. `manager_name` and `league_name`
  columns are populated during sync. If a `post_read` hook lands in v2, the
  columns stay (no harm) or can be dropped.
- **Q3 (Hook execution order):** The integer `manager_id` columns and UUID
  `player_id` columns coexist as specified. The middleware translation chain
  doesn't affect schema — it's pure FPLConfig logic.
