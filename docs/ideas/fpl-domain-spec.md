# FPL Domain Spec for Alfred — v2

> Design spec for implementing `FPLConfig` — the domain protocol that lets Alfred
> operate as an FPL data companion and dashboarding assistant.
>
> **Scope:** This spec covers the MVP plumbing — what's testable end-to-end today.
> Visualization, Python execution in ANALYZE, and artifact rendering are tracked
> separately in the Future Work section. The MVP validates the pipeline:
> READ data → simple ANALYZE → structured output → Reply.

---

## Design Philosophy

**Alfred is a fluid dashboarding tool, not a prediction engine.**

The user asks questions. Alfred translates them into data views — tables,
comparisons, breakdowns. The user interprets the data and makes decisions. Alfred
never says "captain Salah" — it says "here are your options by form, fixtures,
and ownership."

**The kitchen analogy shapes the interaction loop:**

| Kitchen | FPL | Pattern |
|---------|-----|---------|
| "What's in my pantry?" | "Show my squad" | Browse what you have |
| "What can I make with this?" | "How are my midfielders doing?" | Narrow + contextualize |
| "Show me options" | "Show me alternatives under 8m" | Explore the space |
| "Compare those two" | "Compare Salah and Saka" | Layer on data |
| "That one looks good" | "Add fixture difficulty too" | Iterate the view |

Each turn adds a layer. The user builds up a rich view iteratively. Quick stats
lookups are the bread and butter. Complex views emerge from conversation, not
from one-shot mega-queries.

**Core tenets (from product scope):**
- No predictive models — no forecasting, no xP projections
- Focus on usability and fun — fluid, fast, visual
- Enrich FPL engagement — help users see their data, not tell them what to do

**MVP vs Future:**
- **MVP (this spec):** Simple reads, LLM-only ANALYZE over small datasets,
  structured text/table output. Validates the pipeline end-to-end.
- **Future (section 16):** Python in ANALYZE, rich visualization artifacts,
  template systems for GENERATE, saved views.

---

## 0. System Identity

```
You are Alfred, an FPL data companion.

You help Fantasy Premier League managers explore their squad, scout players,
track rivals, and visualize the data that drives decisions. You surface stats,
render comparisons, and build views — you don't make predictions or tell users
what to do. When users ask "who should I captain?", you show them the data
that helps them decide. You're fast, visual, and conversational.
```

**Tone notes:**
- Data-forward: lead with numbers and visuals, not opinions
- Conversational: "here's what I see" not "I recommend"
- Iterative: expect follow-ups, layer data on request
- Knows FPL jargon naturally: "haul", "blank", "differential", "template",
  "nailed", "enabler", "premium"
- Concise: tables and charts over paragraphs

---

## 1. Entity Definitions

**How EntityDefinitions work in core:**

EntityDefinitions serve two purposes, only one of which is optional:

1. **Ref type_name** (cosmetic): Controls the prefix for entity refs
   (`player_1` vs `squad_1`). Without an EntityDefinition, refs still get
   assigned — core falls back to `table.rstrip("s")` (e.g., squads → `squad_1`).
   **Refs are unconditional — there is no opt-out.**

2. **FK field translation on reads** (critical): `_get_fk_fields(table)` returns
   the `fk_fields` list from the EntityDefinition. Without one, it returns `[]`
   and raw UUIDs leak into the LLM context. **This is the reason every table with
   UUID FK columns needs an EntityDefinition.**

> On writes, FK translation works independently — `translate_payload` merges
> `fk_fields` with `get_fk_enrich_map().keys()`, so the enrichment map alone
> covers write-side translation. The EntityDefinition is only required for reads.

```yaml
entities:
  # ── Reference entities (FK targets) ──────────────────────────────
  # Tables other tables point to via FK columns. Users reference them
  # across turns: "that player", "Arsenal", "my rival", "my league".

  players:
    type_name: "player"
    table: "players"
    primary_field: "web_name"
    fk_fields: ["team_id", "position_id"]
    complexity: "high"
    label_fields: ["web_name"]
    detail_tracking: true
    notes: >
      Core entity. Users search, compare, and filter players constantly.
      web_name is the canonical display name ("Salah", "Haaland").
      Summary = name, team, position, price, total_points, form, status.
      Full = per-GW stats, fixture history, expected stats, snapshots.

  teams:
    type_name: "team"
    table: "teams"
    primary_field: "short_name"
    fk_fields: []
    label_fields: ["short_name"]
    detail_tracking: false
    notes: >
      Reference entity. 20 clubs. Usually accessed via player.team_id FK
      or fixture context. short_name ("ARS", "MCI") is the display form.

  managers:
    type_name: "mgr"
    table: "manager_links"
    primary_field: "label"
    fk_fields: []
    label_fields: ["label"]
    detail_tracking: false
    notes: >
      Tracked managers. "My team", "Rishwanth", "the leader". Resolved from
      manager_links. Users reference them across turns: "compare with him",
      "show his team", "my rival's transfers". The fpl_manager_id is the
      key used to query squads, manager_seasons, transfers, standings.
      Not a database of all 12M FPL managers — only the ones this user
      tracks via manager_links.

  leagues:
    type_name: "league"
    table: "leagues"
    primary_field: "name"
    fk_fields: []
    label_fields: ["name"]
    detail_tracking: false
    notes: >
      Mini-leagues the user participates in. "My league", "the work league".
      Referenced across turns: "show my league", "who gained in the league",
      "differentials in my league". Thin dimension table — id, fpl_id, name.
      Entity refs work naturally: league_1 → "Work League".

  # ── Data tables (FK translation on reads) ────────────────────────
  # These tables contain UUID FK columns that need translation on reads.
  # Without EntityDefinitions, _get_fk_fields() returns [] and raw UUIDs
  # leak into LLM context. The refs (squad_1, etc.) are a harmless side
  # effect — they expire after 2 turns with no reference.
  #
  # Integer FK columns (manager_id, league_id) are NOT in fk_fields.
  # They use denormalized labels (manager_name, league_name) instead of
  # core's UUID-based FK enrichment. See section 4.

  squads:
    type_name: "squad"
    table: "squads"
    primary_field: "player_id"
    fk_fields: ["player_id"]
    label_fields: ["player_id"]
    detail_tracking: false
    notes: >
      Squad rows. FK translation for player_id → player ref on reads.
      manager_id is an integer (not UUID) — label comes from denormalized
      manager_name column, not FK enrichment.

  player_gameweeks:
    type_name: "pgw"
    table: "player_gameweeks"
    primary_field: "player_id"
    fk_fields: ["player_id"]
    label_fields: ["player_id"]
    detail_tracking: false
    notes: "Per-GW player stats. FK translation for player_id."

  player_snapshots:
    type_name: "snap"
    table: "player_snapshots"
    primary_field: "player_id"
    fk_fields: ["player_id"]
    label_fields: ["player_id"]
    detail_tracking: false
    notes: "Price/ownership snapshots. FK translation for player_id."

  fixtures:
    type_name: "fix"
    table: "fixtures"
    primary_field: "home_team_id"
    fk_fields: ["home_team_id", "away_team_id"]
    label_fields: ["home_team_id", "away_team_id"]
    detail_tracking: false
    notes: "Season fixtures. FK translation for home_team_id, away_team_id."

  transfers:
    type_name: "xfer"
    table: "transfers"
    primary_field: "player_in_id"
    fk_fields: ["player_in_id", "player_out_id"]
    label_fields: ["player_in_id", "player_out_id"]
    detail_tracking: false
    notes: >
      Manager transfer history. FK translation for player_in_id,
      player_out_id. manager_id is integer — denormalized manager_name.

  transfer_plans:
    type_name: "plan"
    table: "transfer_plans"
    primary_field: "player_in_id"
    fk_fields: ["player_in_id", "player_out_id"]
    label_fields: ["player_in_id", "player_out_id"]
    detail_tracking: false
    notes: >
      User's planned transfers. FK translation for player_in_id,
      player_out_id. manager_id is integer — denormalized manager_name.

  watchlist:
    type_name: "watch"
    table: "watchlist"
    primary_field: "player_id"
    fk_fields: ["player_id"]
    label_fields: ["player_id"]
    detail_tracking: false
    notes: "User's scouting list. FK translation for player_id."
```

**Entity registration decisions:**

| Table | EntityDef? | fk_fields | Reasoning |
|-------|:----------:|-----------|-----------|
| players | Yes (ref) | team_id, position_id | Cross-turn refs: "compare him with...", "that midfielder". FK target. |
| teams | Yes (ref) | — | Cross-turn refs: "Arsenal's fixtures". FK target for team_id. |
| managers | Yes (ref) | — | Cross-turn refs: "my team", "Rishwanth's squad". FK target via manager_links. |
| leagues | Yes (ref) | — | Cross-turn refs: "my league". FK target for league_id. |
| squads | Yes (FK) | player_id | player_id needs UUID→ref translation on reads. |
| player_gameweeks | Yes (FK) | player_id | player_id needs translation. |
| player_snapshots | Yes (FK) | player_id | player_id needs translation. |
| fixtures | Yes (FK) | home_team_id, away_team_id | Team FKs need translation. |
| transfers | Yes (FK) | player_in_id, player_out_id | Player FKs need translation. manager_id denormalized. |
| transfer_plans | Yes (FK) | player_in_id, player_out_id | Player FKs need translation. manager_id denormalized. |
| watchlist | Yes (FK) | player_id | player_id needs translation. |
| gameweeks | No | — | No UUID FK columns. Filter-only: "in GW25", "this week". |
| positions | No | — | No UUID FK columns. Filter-only: "midfielders". |
| manager_seasons | No | — | Only integer FKs (manager_id). Label denormalized. |
| league_standings | No | — | Only integer FKs (manager_id, league_id). Labels denormalized. |

---

## 2. Data Model — Three Layers

### Master Tables (the world)

All public FPL data. Shared, unscoped. Synced from FPL API by the pipeline.

```yaml
master_tables:
  players:
    description: "~700 PL players. Stats, price, status, form."
    source: "bootstrap-static → elements[]"

  teams:
    description: "20 Premier League clubs."
    source: "bootstrap-static → teams[]"

  positions:
    description: "4 positions (GKP, DEF, MID, FWD). Static."
    source: "bootstrap-static → element_types[]"

  leagues:
    description: "Mini-leagues the user participates in. Thin dimension: id, fpl_id, name."
    source: "leagues-classic/{id}/ → league metadata"

  gameweeks:
    description: "38 gameweeks. Deadlines, averages, status flags."
    source: "bootstrap-static → events[]"

  fixtures:
    description: "All season fixtures. Teams, scores, difficulty, kickoff times."
    source: "fixtures/"

  player_gameweeks:
    description: >
      Player × GW performance. The big stats table — goals, assists, xG,
      xA, bonus, minutes, points. One row per player per GW played.
    source: "event/{gw}/live/ → elements[]"

  player_snapshots:
    description: >
      Player price and ownership time series. Tracks transfers in/out,
      selected_by_percent, form over time. For market/economy views.
    source: "bootstrap-static (periodic snapshots)"
```

### Manager Subview Tables (public data, scoped by manager_id)

These are projections of public FPL data — anyone can look up any manager's
squad on the FPL website. Not private. The pipeline syncs them for managers
the user cares about.

```yaml
manager_subviews:
  squads:
    description: >
      Manager × GW × 15 players. The manager's squad for each gameweek.
      Includes captain, vice-captain, bench order, multiplier.
      Like "inventory" in kitchen — what the user HAS from the master
      player pool.
    source: "entry/{id}/event/{gw}/picks/"
    current_table: "fact_manager_picks"

  transfers:
    description: >
      Manager × GW × transfer moves. Player in, player out, costs.
      Enables transfer round-ups, economy tracking, rival transfer monitoring.
      Reference data only — read-only, API-synced.
    source: "entry/{id}/transfers/"
    current_table: null  # NEW — not in current schema

  manager_seasons:
    description: >
      Manager × GW summary. Points, rank, bank, team value, hits, chips.
      The manager's season narrative — one row per GW played.
    source: "entry/{id}/history/ → current[]"
    current_table: "fact_manager_gw"

  league_standings:
    description: >
      League × GW × manager rankings. Points, rank, rank changes.
      Manager name and team name denormalized for display.
    source: "leagues-classic/{id}/standings/"
    current_table: "fact_league_standings"
```

### User-Owned Tables (private to Alfred user)

```yaml
user_owned:
  manager_links:
    description: >
      Bridge table: which FPL manager IDs does this Alfred user track?
      Primary link = the user's own team. Non-primary = rivals, friends.
    current_table: null  # NEW

  watchlist:
    description: >
      Players the user is tracking for scouting / transfer planning.
      Like a shopping list — "players I'm eyeing." Quick to add/remove.
      Surfaces alongside scouting and market views.
    current_table: null  # NEW

  transfer_plans:
    description: >
      User-created transfer intentions. Same column shape as transfers
      (player in, player out, costs, gameweek) but user-owned — auto-scoped
      by user_id. Separate from the reference transfers table so Alfred's
      binary ownership model works cleanly.
    current_table: null  # NEW
```

**Clean ownership rule:** `user_owned_tables = {"manager_links", "watchlist",
"transfer_plans"}` — everything else is read-only reference data. No mixed
ownership, no per-row ownership checks.

**Key insight:** There is no manager-scoped ownership gap. All manager data
is public reference — not user-owned. Alfred reads it with manager_id filters,
and `manager_links` tells it which manager_ids matter. The ownership model is
simple: user-owned tables have `user_id`, reference tables don't. Middleware
handles the integer translation details (section 10), but the ownership rule
is clean.

---

## 3. Subdomain Definitions

```yaml
subdomains:
  squad:
    primary_table: "squads"
    related_tables:
      - "players"
      - "teams"
      - "positions"
      - "gameweeks"
      - "manager_seasons"
      - "manager_links"
    description: >
      Squad browsing. View the user's 15-player squad for any GW —
      formation, captain, bench, team value, bank. The FPL equivalent
      of "show my pantry." Users say: 'show my team', 'who's my captain',
      'show my bench', 'my squad value'.
    common_queries:
      quick_mode:
        - "show my squad"
        - "who's my captain?"
        - "what's my team value?"
        - "show my bench"
      full_pipeline:
        - "show my squad with form and fixture difficulty"
        - "how has my squad changed over the last 5 GWs?"
        - "show my squad's injury risks"
    aliases: ["my team", "my squad", "lineup", "formation", "bench"]

  scouting:
    primary_table: "players"
    related_tables:
      - "teams"
      - "positions"
      - "player_gameweeks"
      - "player_snapshots"
      - "fixtures"
      - "gameweeks"
      - "watchlist"
    description: >
      Player exploration and comparison. Search, filter, compare, chart.
      The data exploration workhorse. Users say: 'best midfielders under 8m',
      'compare Salah and Sane', 'show me differentials', 'chart form vs price'.
    common_queries:
      quick_mode:
        - "show me Salah"
        - "how much is Haaland?"
        - "is Palmer injured?"
        - "top scorers this season"
      full_pipeline:
        - "midfielders under 8m with good fixtures, show me a comparison"
        - "chart the top 10 midfielders by form vs price"
        - "show differentials under 5% ownership with high form"
        - "compare player_1 and player_2 over the last 6 GWs"
    aliases: ["players", "stats", "compare", "scout", "find", "search"]

  market:
    primary_table: "player_snapshots"
    related_tables:
      - "players"
      - "teams"
      - "transfers"
      - "transfer_plans"
      - "manager_seasons"
    description: >
      Transfer activity and price economy. Price changes, transfer trends,
      ownership shifts, team value tracking. Users say: 'trending players',
      'who's rising in price', 'show transfer activity', 'my team value
      over time'.
    common_queries:
      quick_mode:
        - "who's rising in price?"
        - "most transferred in this week"
        - "my team value"
      full_pipeline:
        - "chart price changes for top midfielders this month"
        - "show transfer in/out trends for player_1"
        - "my team value over the season"
        - "show my transfer history"
    aliases: ["transfers", "prices", "economy", "value", "market", "trending"]

  league:
    primary_table: "league_standings"
    related_tables:
      - "leagues"
      - "squads"
      - "manager_seasons"
      - "players"
      - "teams"
      - "gameweeks"
      - "manager_links"
    description: >
      Mini-league standings and rivalry. League table, rank movements,
      differential analysis, ownership comparison, rival squad views.
      Users say: 'show my league', 'compare with the leader',
      'differentials in my league', 'who gained most this week'.
    common_queries:
      quick_mode:
        - "show my league"
        - "what's my rank?"
        - "show the leader's team"
      full_pipeline:
        - "chart my rank over the season"
        - "show differentials between me and the top 3"
        - "ownership breakdown in my league"
        - "who gained the most this week?"
    aliases: ["mini-league", "standings", "rivals", "my league", "league"]

  live:
    primary_table: "player_gameweeks"
    related_tables:
      - "squads"
      - "players"
      - "teams"
      - "fixtures"
      - "gameweeks"
      - "manager_links"
    description: >
      Live gameweek performance. Squad scoring, bonus points, auto-subs,
      captain return. Users say: 'how's my team doing', 'live points',
      'bonus points', 'GW breakdown'.
    common_queries:
      quick_mode:
        - "how's my team doing?"
        - "what's my live score?"
      full_pipeline:
        - "breakdown my GW points by player"
        - "show captain return vs most-captained"
        - "compare my GW with my rival"
        - "show bench points I missed"
    aliases: ["live", "score", "points", "this week", "GW", "gameweek"]

  fixtures:
    primary_table: "fixtures"
    related_tables:
      - "teams"
      - "gameweeks"
    description: >
      Fixture schedule and difficulty. Upcoming matches, fixture runs,
      double/blank GW awareness, difficulty ratings. Users say: 'upcoming
      fixtures', 'easiest fixtures next 5', 'Arsenal schedule',
      'fixture difficulty chart'.
    common_queries:
      quick_mode:
        - "this week's fixtures"
        - "Arsenal's next fixture"
        - "next GW deadline"
      full_pipeline:
        - "fixture difficulty chart for next 6 GWs"
        - "which teams have the easiest run?"
        - "show my squad's fixture difficulty"
        - "double gameweek candidates?"
    aliases: ["fixtures", "schedule", "FDR", "difficulty", "matches"]
```

**Change from v1:** Renamed "transfers" subdomain to **"market"** — avoids
confusion with the `transfers` table. The market subdomain covers price
economy and transfer activity, not transfer planning/recommendations.

---

## 4. FK Enrichment Map

```yaml
fk_enrichment:
  team_id:
    target_table: "teams"
    label_column: "short_name"
    notes: "Players → team. Use 'ARS' not 'Arsenal' for compactness."

  position_id:
    target_table: "positions"
    label_column: "short_name"
    notes: "Players → position. 'GKP', 'DEF', 'MID', 'FWD'."

  home_team_id:
    target_table: "teams"
    label_column: "short_name"
    notes: "Fixtures home team."

  away_team_id:
    target_table: "teams"
    label_column: "short_name"
    notes: "Fixtures away team."

  player_id:
    target_table: "players"
    label_column: "web_name"
    notes: >
      Squads, player_gameweeks, player_snapshots, watchlist → player display
      name. UUID FK. The raw FPL API integer lives only on players.fpl_id.

  player_in_id:
    target_table: "players"
    label_column: "web_name"
    notes: "Transfers, transfer_plans → incoming player display name."

  player_out_id:
    target_table: "players"
    label_column: "web_name"
    notes: "Transfers, transfer_plans → outgoing player display name."
```

**Integer FK columns — denormalized, not enriched:**

`manager_id` and `league_id` are FPL API integers, not UUIDs. Core's
`_enrich_lazy_registrations` queries `WHERE id IN (uuids)` — this breaks
for integer FKs because `manager_links.id` is a UUID, not the integer.
And `CRUDMiddleware` has no `post_read` hook to intercept results after
the query.

**Solution: denormalize labels onto the tables.** The FPL ingestion pipeline
adds `manager_name` and `league_name` columns during sync. Labels come
from the DB directly — zero core changes, zero enrichment lookups.

| Integer FK | Tables | Denormalized column | Source |
|------------|--------|---------------------|--------|
| `manager_id` | squads, transfers, manager_seasons, league_standings | `manager_name` | manager_links.label or API |
| `league_id` | league_standings | `league_name` | leagues.name |

For untracked managers in league_standings (managers not in the user's
`manager_links`), `manager_name` comes from the FPL API directly during
ingestion — no lookup needed.

---

## 5. Data Ownership

```yaml
reference:
  # Master tables
  - players
  - teams
  - positions
  - leagues
  - gameweeks
  - fixtures
  - player_gameweeks
  - player_snapshots
  # Manager subviews (public data, read-only)
  - squads
  - transfers
  - manager_seasons
  - league_standings

user_owned:
  - manager_links          # Which managers to track
  - watchlist              # Players the user is eyeing
  - transfer_plans         # User's transfer intentions
```

**Ownership is binary per table.** Every table is either in `user_owned_tables`
(auto-scoped by `user_id` on every read/write/delete) or it isn't (read-only
reference data). No mixed ownership, no per-row checks. Alfred reads reference
tables with explicit filters (manager_id, league_id, gameweek) and learns
which IDs matter from `manager_links`.

---

## 6. Personas

```yaml
personas:
  squad:
    persona: >
      You surface the user's squad data clearly. Show the 15 players with
      their current stats, flag injury risks (status != 'a'), note fixture
      difficulty. Present data — don't advise. When showing the squad,
      lead with the formation view, then highlight anything notable (an
      injured player, a run of hard fixtures, bench value).

  scouting:
    persona: >
      You are a player data explorer. Help the user browse, filter, and
      compare players using stats. When comparing, structure the data
      clearly — side-by-side metrics, recent form charts, fixture runs.
      Surface differentials (low ownership, high form) when relevant.
      Present data for the user to interpret, don't rank or prescribe.

  market:
    persona: >
      You track the FPL economy. Show price movements, transfer trends,
      ownership shifts. When discussing transfers, show what happened
      (who moved where, what it cost) not what should happen. Visualize
      trends — price graphs, transfer volume charts, team value over time.

  league:
    persona: >
      You are the league data analyst. Show standings, rank movements,
      differentials. When comparing with rivals, focus on what's different
      between squads — these are the data points that matter for the
      league race. Surface captaincy differences, chip timing, hit history.
      Be competitive in tone but always data-driven.

  live:
    persona: >
      You are the live GW dashboard. Show live points, bonus allocations,
      auto-sub scenarios, captain returns. Be energetic but factual. Compare
      with GW average and rival scores when the data is there. Keep it
      punchy — this is matchday, not a report.

  fixtures:
    persona: >
      You are the fixture analyst. Think in runs, not individual matches.
      Show difficulty ratings, home/away splits, fixture swings. Flag
      doubles and blanks. Visualize fixture grids (teams × GWs) when the
      user asks for multi-week views.
```

---

## 7. CRUD / ANALYZE / GENERATE Patterns

This is the core of what makes FPL work on Alfred. Every interaction is one of
these patterns or a chain of them.

### READ Patterns

The workhorse. Most FPL interactions start with one or more reads.

```yaml
read_patterns:
  squad_lookup:
    user_says: "show my squad"
    action: "db_read on squads"
    filters: "manager_id = {auto-injected primary}, gameweek = {current_gw}"
    enrich: "player_id → web_name, team_id → short_name"
    notes: "Quick mode. manager_id auto-injected by middleware from session cache."

  player_search:
    user_says: "midfielders under 8m"
    action: "db_read on players"
    filters: "position_id = {MID}, price <= 8.0, status = 'a'"
    limit: 20
    notes: "Quick mode candidate. Sort by total_points desc."

  player_detail:
    user_says: "show me Salah's recent stats"
    action: "db_read on players (by name), then db_read on player_gameweeks"
    filters: "web_name ilike '%Salah%', then player_id + last N GWs"
    notes: "Two reads. First finds the player, second gets GW history."

  fixture_schedule:
    user_says: "this week's fixtures"
    action: "db_read on fixtures"
    filters: "gameweek = {current or next}"
    enrich: "home_team_id, away_team_id → short_name"
    notes: "Quick mode. Sort by kickoff_time."

  league_table:
    user_says: "show my league"
    action: "db_read on league_standings"
    filters: "league_id = {resolved from manager_links}, gameweek = {current_gw}"
    notes: "Quick mode. Already has manager_name, team_name, league_name denormalized."

  transfer_history:
    user_says: "show my recent transfers"
    action: "db_read on transfers"
    filters: "manager_id = {auto-injected primary}"
    enrich: "player_in_id → web_name, player_out_id → web_name"
    notes: "Quick mode. Reference table — read-only, API-synced history."

  price_movers:
    user_says: "who's rising in price?"
    action: "db_read on player_snapshots"
    filters: "gameweek = {current}, transfers_in_event > threshold"
    enrich: "player_id → web_name"
    notes: "Sort by transfers_in_event desc. Limit 20."

  rival_squad:
    user_says: "show Rishwanth's team"
    action: "db_read on squads"
    filters: "manager_id = {rival's integer id via middleware}, gameweek = {current_gw}"
    notes: >
      Middleware translates: mgr_3 → UUID → manager_links.fpl_manager_id → integer.
      See Middleware Behaviors (manager_id_ref_translation).

  watchlist:
    user_says: "show my watchlist"
    action: "db_read on watchlist"
    filters: "user_id = {user}"
    enrich: "player_id → web_name, team_id → short_name"
    notes: "Quick mode. Join with players for current form, price, status."

  transfer_plans:
    user_says: "show my transfer plan"
    action: "db_read on transfer_plans"
    filters: "user_id = {user}"
    enrich: "player_in_id → web_name, player_out_id → web_name"
    notes: "Quick mode. User-owned table — auto-scoped by user_id."
```

### WRITE / UPDATE / DELETE Patterns

The user-owned write surface. Small but important for testing CRUD end-to-end.

```yaml
write_patterns:
  add_to_watchlist:
    user_says: "watch Mbeumo" / "add him to my watchlist"
    action: "db_create on watchlist"
    fields: "user_id, player_id = {resolved player}, notes = null"
    notes: "Resolve player from entity ref or name search first."

  plan_transfer:
    user_says: "planning to swap Watkins for Isak next week"
    action: "db_create on transfer_plans"
    fields: >
      user_id = {user}, manager_id = {user's primary}, gameweek = {target GW},
      player_out_id = {resolved}, player_in_id = {resolved}
    notes: >
      Resolve both players. Target GW defaults to next if not specified.
      Price fields use current market price at time of planning.
      User-owned table — auto-scoped by user_id.

  link_manager:
    user_says: "my FPL ID is 6578679"
    action: "db_create on manager_links"
    fields: "user_id, fpl_manager_id, is_primary = true, label = 'My Team'"
    notes: "One-time onboarding. Quick mode."

update_patterns:
  reschedule_plan:
    user_says: "move that transfer to GW29"
    action: "db_update on transfer_plans"
    filters: "id = {planned transfer id}"
    fields: "gameweek = 29"
    notes: "Update the target GW of a planned transfer."

  rename_rival:
    user_says: "rename Rishwanth to Rish"
    action: "db_update on manager_links"
    filters: "fpl_manager_id = {resolved}"
    fields: "label = 'Rish'"

delete_patterns:
  remove_from_watchlist:
    user_says: "drop Mbeumo from my watchlist"
    action: "db_delete on watchlist"
    filters: "user_id = {user}, player_id = {resolved}"

  cancel_plan:
    user_says: "cancel that transfer"
    action: "db_delete on transfer_plans"
    filters: "id = {planned transfer id}"
    notes: "User-owned table. RLS ensures users can only delete their own plans."

  unlink_rival:
    user_says: "stop tracking Rishwanth"
    action: "db_delete on manager_links"
    filters: "user_id = {user}, fpl_manager_id = {resolved}"
    notes: "Cannot delete primary link without replacing it."
```

### ANALYZE Patterns (MVP: LLM-Only)

ANALYZE contextualizes data already in context. It does NOT recommend or
predict. It identifies patterns, highlights contrasts, and frames the data.

**MVP scope:** ANALYZE is pure LLM reasoning over small datasets already
fetched by READ steps. No Python execution, no external compute. The LLM
reads the data in context and produces structured observations. This works
well for datasets under ~200 rows (a squad, a league table, a 5-GW
comparison). For anything larger, we'll need Python in ANALYZE (see
Future Work, section 16).

```yaml
analyze_patterns:
  form_assessment:
    user_says: "how are my midfielders doing?"
    prereq: "Squad + player_gameweeks already read"
    what_analyze_does: >
      Summarize form for each midfielder in the squad: recent points trend
      (up/down/flat), minutes stability, key stats (goals, assists, bonus).
      Flag any concerns (declining form, rotation risk, injury doubt).
    what_analyze_does_NOT_do: "Recommend dropping or keeping anyone."

  differential_identification:
    user_says: "what are my differentials vs the leader?"
    prereq: "Both squads already read"
    what_analyze_does: >
      Compare the two squads. List players unique to each side. For each
      differential, note current form and upcoming fixture difficulty.
      Identify which differentials favor which manager.
    what_analyze_does_NOT_do: "Say who will score more or who to transfer."

  fixture_run_assessment:
    user_says: "how do fixtures look for these players?"
    prereq: "Players and fixtures already read"
    what_analyze_does: >
      Map each player's team to their upcoming fixture difficulty.
      Group: easy run (avg difficulty < 2.5), mixed, tough run (> 3.5).
      Note home/away split.
    what_analyze_does_NOT_do: "Predict clean sheets or goals."

  gw_breakdown:
    user_says: "break down my GW score"
    prereq: "Squad + player_gameweeks for current GW already read"
    what_analyze_does: >
      Total points by player. Highlight captain return (with multiplier).
      Note bench points missed. Compare total with GW average.
    what_analyze_does_NOT_do: "Suggest changes for next week."

  value_analysis:
    user_says: "how has my team value changed?"
    prereq: "manager_seasons data read"
    what_analyze_does: >
      Show team value + bank trajectory across GWs. Note correlation with
      transfer activity (early transfers capturing price rises).
    what_analyze_does_NOT_do: "Advise on selling strategy."
```

### GENERATE Patterns (MVP: Structured Output)

GENERATE produces structured output that the frontend renders. The Reply
commentates on the output (like a markdown cell under a Jupyter code cell).

**MVP scope:** GENERATE outputs structured JSON describing the artifact
(type, columns, rows, labels). The frontend has a small set of renderers:
table, comparison panel, simple chart. No freeform visualization yet.
Think of it as "describe the artifact" — the frontend handles rendering.
Rich visualization (Python-generated charts, custom layouts, template
systems) is future work (section 16).

```yaml
generate_patterns:
  comparison_table:
    trigger: "compare Salah and Sane" / "compare player_1 and player_2"
    prereq: "Both players + recent GW stats + fixtures read"
    renders: "ComparisonArtifact"
    content: >
      Side-by-side panel: form (last 5 GWs), total_points, price,
      ownership %, xGI, upcoming fixture difficulty (next 3-5 GWs).
      Highlight where each player leads.
    reply_commentates: >
      "Salah leads on form and xGI, Sane on price and fixtures. Salah's
      been more consistent — 3 returns in 5 vs Sane's 2."

  fixture_grid:
    trigger: "fixture difficulty chart" / "FDR table"
    prereq: "Fixtures for N GWs read"
    renders: "TableArtifact"
    content: >
      Grid: teams (rows) × gameweeks (columns). Each cell = opponent
      short_name + difficulty (color-coded 1-5). Sorted by average
      difficulty (easiest at top).
    reply_commentates: >
      "Brighton and Bournemouth have the easiest run over the next 5.
      Arsenal's fixtures toughen from GW28."

  form_chart:
    trigger: "chart form for these players" / "show points trend"
    prereq: "player_gameweeks for selected players read"
    renders: "ChartArtifact"
    content: >
      Line chart: GW (x-axis) × total_points per GW (y-axis), one line
      per player. Optionally overlay fixture difficulty as background bands.
    reply_commentates: >
      "Palmer's been trending up since GW20 — 4 returns in 5. Saka's been
      flat despite similar fixtures."

  squad_board:
    trigger: "show my squad" (after layering data)
    prereq: "Squad + player stats + fixtures read"
    renders: "SquadArtifact"
    content: >
      15-player board in formation view. Each player card: web_name, team,
      price, form, status flag, next fixture with difficulty. Captain
      and vice marked. Bench row separate.
    reply_commentates: >
      "Two doubts in your starting XI — player_3 and player_7 both flagged.
      Bench cover looks thin at defender."

  ownership_heatmap:
    trigger: "ownership in my league" / "who has who"
    prereq: "All league manager squads read"
    renders: "TableArtifact"
    content: >
      Grid: players (rows) × managers (columns). Cell = owned (yes/no)
      or aggregate ownership %. Sorted by ownership frequency. Highlight
      user's squad.
    reply_commentates: >
      "Salah is in 18/22 teams — true template. Only you and Rishwanth
      have Mbeumo — your main differential."

  price_trend_chart:
    trigger: "show price changes for top mids"
    prereq: "player_snapshots across timeframe read"
    renders: "ChartArtifact"
    content: >
      Line chart: time (x-axis) × price (y-axis), one line per player.
      Annotate sharp rises/drops with transfer volume.
    reply_commentates: >
      "Palmer's risen 0.8m since GW15. Salah stable. Saka dropped 0.2m
      during his injury window."
```

---

## 8. Example Interactions (Iterative View Building)

These show the kitchen-like iteration pattern: browse → narrow → visualize →
layer → iterate.

### Pattern 1: Captain Data View

```
Turn 1:
  User: "who should I captain this week?"
  Think: This isn't a quick lookup — needs squad + fixtures + form
  Steps:
    1. READ (squad): Get current squad
    2. READ (scouting): Get player_gameweeks for starting XI, last 5 GWs
    3. READ (fixtures): Get this GW fixtures for squad teams
    4. GENERATE (squad): Render comparison table — starting XI sorted by
       form, with this week's fixture difficulty and ownership %
  Reply: "Here are your starting XI charted by recent form and this week's
    fixture. [ComparisonArtifact] Your premiums Salah and Haaland both have
    favorable fixtures. Salah's form edge is notable — 8.4 avg vs 6.1."

Turn 2:
  User: "add xGI to that view"
  Steps:
    1. ANALYZE (scouting): xGI data already in context from player_gameweeks
    2. GENERATE (squad): Re-render with xGI column added
  Reply: "Updated. [ComparisonArtifact] Salah's xGI of 1.2 over last 5 leads
    the squad. Haaland at 0.9, Palmer at 0.7."

Turn 3:
  User: "what about ownership in my league?"
  Steps:
    1. READ (league): Get squads for all league managers this GW
    2. ANALYZE (league): Calculate captain ownership among league rivals
    3. GENERATE (squad): Re-render with league captain ownership % column
  Reply: "Updated. [ComparisonArtifact] Salah is captained by 14/22 in your
    league. Haaland by 5/22. Palmer by nobody — true differential captain."
```

### Pattern 2: Transfer Exploration

```
Turn 1:
  User: "my forward Watkins is injured, show me replacements"
  Steps:
    1. READ (squad): Get squad, confirm Watkins status
    2. READ (squad): Get manager_seasons for bank balance
    3. READ (scouting): Get FWDs, price <= Watkins price + bank, status = 'a'
  Reply: "Watkins is flagged injured (75% chance). You have £0.7m in the bank,
    so budget up to £7.9m. Here are available forwards:
    [TableArtifact — 15 forwards sorted by form]"

Turn 2:
  User: "compare the top 3 with fixtures"
  Steps:
    1. READ (fixtures): Get fixtures for top 3 players' teams, next 5 GWs
    2. GENERATE (scouting): Render comparison panel
  Reply: "[ComparisonArtifact — 3 forwards side-by-side: form, price, fixtures,
    xGI, ownership] Isak has the best fixture run but costs the full budget.
    Cunha is cheaper with similar form."

Turn 3:
  User: "chart their points over the last 8 weeks"
  Steps:
    1. READ (scouting): Get player_gameweeks for 3 players, last 8 GWs
    2. GENERATE (scouting): Render line chart
  Reply: "[ChartArtifact — 3 lines over 8 GWs] Isak's been the most
    consistent — no blanks since GW18. Cunha is spikier — two hauls
    separated by three blanks."
```

### Pattern 3: League Rivalry

```
Turn 1:
  User: "show my league"
  Quick mode: db_read on league_standings WHERE league_id = {league_1}
  Entities: league_1 resolved from manager_links
  Reply: "[TableArtifact — league standings with rank, points, GW points,
    rank change] You're 3rd, 12 points behind the leader RishX1."
  Entities created: mgr_3 → RishX1 (leader), mgr_4 → DaveFC (2nd)

Turn 2:
  User: "what's different between my team and his?"
  Understand: "his" → mgr_3 (RishX1, the leader from previous turn)
  Steps:
    1. READ (league): Get mgr_3's squad for this GW
    2. ANALYZE (league): Compare mgr_1 vs mgr_3 squads — identify differentials
    3. GENERATE (league): Render differential panel
  Reply: "[ComparisonArtifact — two columns: 'Only You' and 'Only mgr_3']
    Your differentials: Mbeumo, Isak, Gabriel. His: Palmer, Watkins, Saliba.
    5 players in common (including Salah and Haaland)."

Turn 3:
  User: "show their form side by side"
  Steps:
    1. READ (scouting): Get player_gameweeks for all differentials, last 5 GWs
    2. GENERATE (league): Render form comparison chart
  Reply: "[ChartArtifact — differential players, form over 5 GWs]
    Your Mbeumo has outscored his Palmer over this window: 38 vs 29 points."
```

---

## 9. Complex Workflows

```yaml
workflows:
  captain_data_view:
    trigger: "who should I captain?" / "captain options"
    philosophy: "Show data, don't prescribe. Render a view that makes the choice obvious."
    steps:
      - description: "Read current squad"
        step_type: read
        subdomain: squad
        group: 0
      - description: "Read recent GW stats for starting XI (last 5 GWs)"
        step_type: read
        subdomain: scouting
        group: 0
      - description: "Read this GW fixtures for squad players' teams"
        step_type: read
        subdomain: fixtures
        group: 0
      - description: >
          Render captain comparison: starting XI with form, fixture difficulty,
          xGI, and ownership. Sorted by combined view.
        step_type: generate
        subdomain: squad
        group: 1
    notes: >
      No ANALYZE recommending a captain. GENERATE renders the comparison
      view. Reply highlights notable data points without prescribing.
      User iterates: "add league ownership", "chart form trend".

  squad_health_check:
    trigger: "rate my squad" / "any problems with my team?"
    philosophy: "Surface risks and data, don't grade or judge."
    steps:
      - description: "Read current squad with player details"
        step_type: read
        subdomain: squad
        group: 0
      - description: "Read upcoming fixtures (next 5 GWs) for squad teams"
        step_type: read
        subdomain: fixtures
        group: 0
      - description: >
          Analyze squad data: flag injury/doubt status, identify fixture
          clusters (multiple players with hard fixtures same GW), note
          bench strength.
        step_type: analyze
        subdomain: squad
        group: 1
      - description: >
          Render squad board with annotations: status flags, fixture
          difficulty bands, form indicators.
        step_type: generate
        subdomain: squad
        group: 2
    notes: >
      ANALYZE identifies patterns in the data (clusters, risks). GENERATE
      renders the annotated squad view. Reply summarizes: "Two injury flags,
      your defence has a tough GW27."

  fixture_landscape:
    trigger: "fixture difficulty chart" / "who has the best fixtures?"
    steps:
      - description: "Read fixtures for next N GWs (default 6)"
        step_type: read
        subdomain: fixtures
        group: 0
      - description: >
          Render FDR grid: teams × GWs, color-coded difficulty, sorted
          by aggregate easiest-to-hardest.
        step_type: generate
        subdomain: fixtures
        group: 1
    notes: "Clean two-step: read + render. Reply highlights fixture swings."

  league_ownership_map:
    trigger: "ownership in my league" / "who has who?"
    steps:
      - description: "Read league standings to get all manager IDs"
        step_type: read
        subdomain: league
        group: 0
      - description: "Read squads for all league managers, current GW"
        step_type: read
        subdomain: league
        group: 1
      - description: >
          Analyze: calculate per-player ownership count across league.
          Identify template players (>70% owned) and differentials (<20%).
        step_type: analyze
        subdomain: league
        group: 2
      - description: >
          Render ownership heatmap: players × managers grid, sorted by
          ownership frequency. Highlight user's unique picks.
        step_type: generate
        subdomain: league
        group: 3
    notes: >
      For a 22-person league: 22 × 15 = 330 rows. Single read with
      manager_id in [...all league managers]. Manageable.
```

---

## 10. Schema

### Migration Notes

1. **Add UUID `id` column** as PK on all tables (ref system requirement)
2. **Retain `fpl_id`** as unique natural key (integer, from FPL API)
3. **Rename tables** — drop dim_/fact_ prefixes
4. **Add `leagues` table** (new, thin dimension — league id + name)
5. **Add `transfers` table** (new, reference only — API-synced transfer history)
6. **Add `transfer_plans` table** (new, user-owned — transfer intentions)
7. **Add `manager_links` table** (new, user-owned)
8. **Add `watchlist` table** (new, user-owned)
9. **Add columns to `players`** — form, minutes, goals, assists, etc.
10. **Rename `fpl_player_id` → `player_id`** on squads, player_gameweeks, player_snapshots, watchlist
11. **Denormalize `manager_name`** on squads, transfers, manager_seasons, league_standings
12. **Denormalize `league_name`** on league_standings
13. **Enable RLS** on all tables (SELECT-only on reference, full CRUD on user-owned)

### Table Definitions

#### players

| Column | Type | Nullable | Notes |
|--------|------|----------|-------|
| `id` | uuid | No | PK |
| `fpl_id` | integer | No | Unique. FPL element ID |
| `web_name` | text | No | Display name |
| `first_name` | text | Yes | |
| `second_name` | text | Yes | |
| `team_id` | uuid | No | FK → teams.id |
| `position_id` | uuid | No | FK → positions.id |
| `price` | decimal(4,1) | Yes | Current price (millions) |
| `total_points` | integer | No | Season total |
| `selected_by_percent` | decimal(5,2) | Yes | Global ownership % |
| `status` | text | Yes | a/i/d/s/u |
| `news` | text | Yes | Injury/suspension text |
| `form` | decimal(3,1) | Yes | Recent form rating |
| `points_per_game` | decimal(3,1) | Yes | Average PPG |
| `minutes` | integer | Yes | Season total minutes |
| `goals_scored` | integer | Yes | Season goals |
| `assists` | integer | Yes | Season assists |
| `clean_sheets` | integer | Yes | Season clean sheets |
| `bonus` | integer | Yes | Season bonus points |

#### teams

| Column | Type | Nullable | Notes |
|--------|------|----------|-------|
| `id` | uuid | No | PK |
| `fpl_id` | integer | No | Unique |
| `name` | text | No | "Arsenal" |
| `short_name` | text | No | "ARS" |
| `code` | integer | Yes | |

#### positions

| Column | Type | Nullable | Notes |
|--------|------|----------|-------|
| `id` | uuid | No | PK |
| `fpl_id` | integer | No | Unique. 1-4 |
| `name` | text | No | "Goalkeeper" |
| `short_name` | text | No | "GKP" |

#### leagues (NEW, dimension)

| Column | Type | Nullable | Notes |
|--------|------|----------|-------|
| `id` | uuid | No | PK |
| `fpl_id` | integer | No | Unique. FPL league ID |
| `name` | text | No | "Work League", "Reddit League" |

**Unique:** (fpl_id)

#### gameweeks

| Column | Type | Nullable | Notes |
|--------|------|----------|-------|
| `id` | uuid | No | PK |
| `fpl_id` | integer | No | Unique. 1-38 |
| `name` | text | No | "Gameweek 1" |
| `deadline_time` | timestamptz | Yes | |
| `is_current` | boolean | No | |
| `is_next` | boolean | No | |
| `finished` | boolean | No | |
| `average_score` | integer | Yes | |
| `highest_score` | integer | Yes | |

#### fixtures

| Column | Type | Nullable | Notes |
|--------|------|----------|-------|
| `id` | uuid | No | PK |
| `fpl_id` | integer | No | Unique |
| `gameweek` | integer | Yes | |
| `home_team_id` | uuid | No | FK → teams.id |
| `away_team_id` | uuid | No | FK → teams.id |
| `home_score` | integer | Yes | |
| `away_score` | integer | Yes | |
| `kickoff_time` | timestamptz | Yes | |
| `finished` | boolean | No | |
| `home_difficulty` | integer | Yes | FDR 1-5 |
| `away_difficulty` | integer | Yes | FDR 1-5 |

#### player_gameweeks

| Column | Type | Nullable | Notes |
|--------|------|----------|-------|
| `id` | uuid | No | PK |
| `player_id` | uuid | No | FK → players.id |
| `gameweek` | integer | No | |
| `minutes` | integer | No | |
| `goals_scored` | integer | No | |
| `assists` | integer | No | |
| `clean_sheets` | integer | No | |
| `goals_conceded` | integer | No | |
| `saves` | integer | No | |
| `bonus` | integer | No | |
| `bps` | integer | No | Raw BPS score |
| `influence` | decimal(6,1) | Yes | |
| `creativity` | decimal(6,1) | Yes | |
| `threat` | decimal(6,1) | Yes | |
| `ict_index` | decimal(6,1) | Yes | |
| `expected_goals` | decimal(5,2) | Yes | |
| `expected_assists` | decimal(5,2) | Yes | |
| `expected_goal_involvements` | decimal(5,2) | Yes | |
| `expected_goals_conceded` | decimal(5,2) | Yes | |
| `total_points` | integer | No | |
| `in_dreamteam` | boolean | No | |
| `value` | decimal(4,1) | Yes | Price at time of GW |

**Unique:** (player_id, gameweek)

#### player_snapshots

| Column | Type | Nullable | Notes |
|--------|------|----------|-------|
| `id` | uuid | No | PK |
| `player_id` | uuid | No | FK → players.id |
| `snapshot_time` | timestamptz | No | |
| `gameweek` | integer | Yes | |
| `transfers_in_event` | integer | No | |
| `transfers_out_event` | integer | No | |
| `selected_by_percent` | decimal(5,2) | Yes | |
| `price` | decimal(4,1) | Yes | |
| `form` | decimal(3,1) | Yes | |
| `points_per_game` | decimal(3,1) | Yes | |

**Unique:** (player_id, snapshot_time)

#### squads (was manager_picks)

| Column | Type | Nullable | Notes |
|--------|------|----------|-------|
| `id` | uuid | No | PK |
| `manager_id` | integer | No | FPL manager ID |
| `manager_name` | text | Yes | Denormalized from manager_links.label or API |
| `gameweek` | integer | No | |
| `player_id` | uuid | No | FK → players.id |
| `slot` | integer | Yes | 1-11 starting, 12-15 bench |
| `multiplier` | integer | No | 0/1/2/3 |
| `is_captain` | boolean | No | |
| `is_vice_captain` | boolean | No | |

**Unique:** (manager_id, gameweek, player_id)

#### transfers (NEW, reference)

| Column | Type | Nullable | Notes |
|--------|------|----------|-------|
| `id` | uuid | No | PK |
| `manager_id` | integer | No | FPL manager ID |
| `manager_name` | text | Yes | Denormalized from manager_links.label or API |
| `gameweek` | integer | No | |
| `player_in_id` | uuid | No | FK → players.id |
| `player_out_id` | uuid | No | FK → players.id |
| `price_in` | decimal(4,1) | Yes | Cost of incoming player |
| `price_out` | decimal(4,1) | Yes | Selling price of outgoing |
| `transfer_time` | timestamptz | Yes | |

**Unique:** (manager_id, gameweek, player_in_id, player_out_id)

#### transfer_plans (NEW, user-owned)

| Column | Type | Nullable | Notes |
|--------|------|----------|-------|
| `id` | uuid | No | PK |
| `user_id` | uuid | No | FK → auth.users |
| `manager_id` | integer | No | FPL manager ID |
| `gameweek` | integer | No | Target GW for the transfer |
| `player_in_id` | uuid | No | FK → players.id |
| `player_out_id` | uuid | No | FK → players.id |
| `price_in` | decimal(4,1) | Yes | Cost of incoming player |
| `price_out` | decimal(4,1) | Yes | Selling price of outgoing |
| `created_at` | timestamptz | No | DEFAULT NOW() |

**Unique:** (user_id, gameweek, player_in_id, player_out_id)

#### manager_seasons (was manager_gw)

| Column | Type | Nullable | Notes |
|--------|------|----------|-------|
| `id` | uuid | No | PK |
| `manager_id` | integer | No | |
| `manager_name` | text | Yes | Denormalized from manager_links.label or API |
| `gameweek` | integer | No | |
| `points` | integer | No | GW points |
| `total_points` | integer | No | Cumulative |
| `rank` | integer | Yes | GW rank |
| `overall_rank` | integer | Yes | |
| `percentile_rank` | integer | Yes | |
| `bank` | decimal(4,1) | No | ITB (millions) |
| `team_value` | decimal(5,1) | No | Squad value (millions) |
| `transfers_made` | integer | No | |
| `transfers_cost` | integer | No | Hit points |
| `points_on_bench` | integer | No | |
| `chip_used` | text | Yes | |

**Unique:** (manager_id, gameweek)

#### league_standings

| Column | Type | Nullable | Notes |
|--------|------|----------|-------|
| `id` | uuid | No | PK |
| `league_id` | integer | No | |
| `league_name` | text | Yes | Denormalized from leagues.name |
| `gameweek` | integer | No | |
| `manager_id` | integer | No | |
| `manager_name` | text | Yes | Denormalized from manager_links.label or API |
| `team_name` | text | Yes | Denormalized from API |
| `rank` | integer | Yes | |
| `last_rank` | integer | Yes | |
| `total_points` | integer | No | |
| `event_points` | integer | No | |

**Unique:** (league_id, gameweek, manager_id)

#### manager_links (NEW, user-owned)

| Column | Type | Nullable | Notes |
|--------|------|----------|-------|
| `id` | uuid | No | PK |
| `user_id` | uuid | No | FK → auth.users |
| `fpl_manager_id` | integer | No | |
| `is_primary` | boolean | No | True = user's own team |
| `label` | text | Yes | "My Team", "Rishwanth" |
| `league_id` | integer | Yes | Which league context |

**Unique:** (user_id, fpl_manager_id)

#### watchlist (NEW, user-owned)

| Column | Type | Nullable | Notes |
|--------|------|----------|-------|
| `id` | uuid | No | PK |
| `user_id` | uuid | No | FK → auth.users |
| `player_id` | uuid | No | FK → players.id |
| `notes` | text | Yes | User's notes ("good fixtures GW28-32") |
| `created_at` | timestamptz | No | DEFAULT NOW() |

**Unique:** (user_id, player_id)

### RLS Policy Matrix

Defense-in-depth: Supabase RLS policies enforce the ownership model at the
database level. Even if the LLM attempts a write on a reference table, RLS
blocks it.

| Table | SELECT | INSERT | UPDATE | DELETE | Scope |
|-------|:------:|:------:|:------:|:------:|-------|
| players | x | | | | Public reference |
| teams | x | | | | Public reference |
| positions | x | | | | Public reference |
| leagues | x | | | | Public reference |
| gameweeks | x | | | | Public reference |
| fixtures | x | | | | Public reference |
| player_gameweeks | x | | | | Public reference |
| player_snapshots | x | | | | Public reference |
| squads | x | | | | Public reference |
| transfers | x | | | | Public reference |
| manager_seasons | x | | | | Public reference |
| league_standings | x | | | | Public reference |
| manager_links | x | x | x | x | `WHERE user_id = auth.uid()` |
| watchlist | x | x | x | x | `WHERE user_id = auth.uid()` |
| transfer_plans | x | x | x | x | `WHERE user_id = auth.uid()` |

**Reference tables** use the `anon` or service role for SELECT-only access.
The pipeline uses a service role with INSERT/UPDATE for syncing.
**User-owned tables** auto-scope all operations by `auth.uid()`.

### Middleware Behaviors

FPL's `CRUDMiddleware.preprocess_read()` applies domain-specific defaults
to prevent context flooding and simplify common patterns.

**Execution order matters.** Standard ref resolution fires in `execute_crud()`
*before* FPL middleware's `pre_read()` runs inside `db_read()`. This means
core resolves entity refs to UUIDs first, then FPL middleware intercepts and
translates the UUID to an integer via `manager_links`.

```
Hook order:
  1. Standard CRUD ref resolution: mgr_3 → UUID (core's _translate_input_params)
  2. FPL middleware pre_read: manager_bridge[UUID] → integer (O(1) dict lookup, no DB hit)
  3. Query executes with integer manager_id ✅
```

```yaml
middleware:
  manager_id_ref_translation:
    description: >
      Manager subview tables (squads, transfers, manager_seasons,
      league_standings) use integer manager_id columns — FPL API integers,
      not UUIDs. Standard ref resolution (step 1 in hook order) converts
      mgr_3 → UUID. This middleware intercepts in pre_read (step 2) and
      translates: UUID → lookup manager_links → inject integer.
    tables: ["squads", "transfers", "manager_seasons", "league_standings"]
    translation: >
      1. If filter contains manager_id with a UUID (from standard ref resolution):
         manager_bridge[UUID] → integer fpl_manager_id → replace (O(1) dict lookup, no DB hit)
      2. If no manager_id filter and table is manager-scoped:
         auto-inject manager_id = {primary_manager_id} from session cache
    notes: >
      This is the key domain middleware. Without it, rival queries
      ("show Rishwanth's team") break because squads.manager_id is an
      integer but standard ref resolution outputs a UUID. "My" queries
      work because middleware auto-injects the cached integer directly.
      Output-side labels come from denormalized manager_name columns —
      no FK enrichment needed for integer FKs (see section 4).

  default_limits:
    description: >
      Enforce a hard default limit on reference tables when the LLM doesn't
      specify one. Prevents a single read from flooding context.
    rules:
      - table: "players"
        default_limit: 50
        notes: "~700 rows. Without limit, one read = entire player pool."
      - table: "player_gameweeks"
        default_limit: 50
        notes: "~26,600 rows. Always filter by player + GW range."
      - table: "player_snapshots"
        default_limit: 50
        notes: "Thousands of rows. Always filter by player or timeframe."
      - table: "fixtures"
        default_limit: 50
        notes: "380 fixtures/season. Usually filtered by GW range."
      - table: "league_standings"
        default_limit: 50
        notes: "One row per manager per GW. Fine for small leagues."
    notes: >
      User-owned tables (manager_links, watchlist, transfer_plans) are
      naturally small — no default limit needed. squads (15 rows per
      manager per GW) and transfers are also bounded by manager_id filter.

  default_columns:
    description: >
      FPL tables have ~30 columns of dense stats. Middleware defaults
      to headline fields unless the LLM explicitly requests full detail.
    rules:
      - table: "players"
        headline: ["web_name", "team_id", "position_id", "price", "total_points", "form", "status"]
        full: "All columns including per-season aggregates"
      - table: "player_gameweeks"
        headline: ["player_id", "gameweek", "total_points", "minutes", "goals_scored", "assists", "bonus"]
        full: "All columns including xG, xA, ICT, BPS"
    notes: >
      DbReadParams.columns already supports explicit column selection.
      This just sets a sensible default when columns aren't specified.
```

### Runtime Context

Values resolved deterministically at request time and injected into prompts
via `FPLConfig.get_domain_snapshot()`. The LLM uses these as filter values
without needing special resolution.

```yaml
runtime_context:
  current_gw:
    source: "gameweeks WHERE is_current = true → fpl_id"
    fallback: "Most recent gameweek WHERE finished = true"
    notes: "Injected as {current_gw}. Used in most read patterns."

  next_gw:
    source: "gameweeks WHERE is_next = true → fpl_id"
    fallback: "current_gw + 1"
    notes: "Injected as {next_gw}. Used for transfer planning, fixture views."

  gw_deadline:
    source: "gameweeks WHERE is_next = true → deadline_time"
    notes: "Displayed when relevant: 'Deadline: Sat Feb 14 11:00 UTC'"

  primary_manager_id:
    source: "manager_links WHERE user_id = {user} AND is_primary = true → fpl_manager_id"
    notes: "Auto-injected by middleware on manager-scoped reads when no manager_id filter given."

  manager_bridge:
    source: "manager_links WHERE user_id = {user} → {UUID: fpl_manager_id, ...}"
    notes: >
      Dict mapping every tracked manager's UUID → integer fpl_manager_id.
      Cached at session init. Middleware uses this for O(1) dict lookup
      instead of a DB round-trip on every read. The "three-step chain"
      becomes: ref resolution (core) → dict lookup (cached) → query.
      Effectively the same cost as core's standard two-step chain.

  league_bridge:
    source: "leagues (user's leagues) → {UUID: fpl_id, ...}"
    notes: >
      Dict mapping league UUIDs → integer fpl_ids. Same pattern as
      manager_bridge. Used for league_standings queries where league_id
      is an integer column but entity refs resolve to UUIDs.
```

**Example injection:**
```
Current gameweek: 27 (finished)
Next gameweek: 28 (deadline: Sat Feb 14 11:00 UTC)
Your FPL manager ID: 6578679
Manager bridge: {UUID_A: 6578679, UUID_B: 1234567, UUID_C: 9876543}
League bridge: {UUID_X: 12345, UUID_Y: 67890}
```

---

## 11. Semantic Notes

```yaml
semantic_notes:
  squad_composition: >
    15 players: 2 GKP, 5 DEF, 5 MID, 3 FWD. Max 3 from any team.
    Starting XI: 1 GKP + at least 3 DEF. Common formations: 3-4-3,
    3-5-2, 4-4-2, 4-3-3, 4-5-1, 5-4-1, 5-3-2.

  budget: >
    Total squad value starts at 100.0m. Bank = unspent budget. Selling
    price = purchase price + 50% of profit (rounded down). Alfred doesn't
    know purchase prices — only current market price and the bank/value
    fields in manager_seasons.

  transfers_mechanics: >
    1 free transfer per GW. Unused FTs roll over, max 5. Extra transfers
    cost 4 points each. Wildcard/Free Hit = unlimited free transfers.

  free_transfer_count: >
    NOT stored in any table. Must be derived by walking manager_seasons:
    start at 1, +1 per GW where transfers_made = 0, cap at 5. Known
    limitation — flag as estimated when surfacing.

  captaincy: >
    Captain earns 2x points. Vice-captain takes over if captain gets 0
    minutes. Triple Captain chip = 3x. multiplier field: 0=bench,
    1=playing, 2=captain, 3=triple captain.

  bench_and_autosubs: >
    Slots 12-15 are bench. If a starter gets 0 minutes, first eligible
    bench player auto-subs in (maintaining valid formation). Slot 12
    (bench GK) only subs for the starting GK.

  chips: >
    Once per season each (wildcard has TWO — one before GW20, one after):
    Wildcard (unlimited FTs, reset squad), Free Hit (unlimited FTs, reverts
    next GW), Bench Boost (all 15 score), Triple Captain (3x captain).

  price_changes: >
    Prices change by 0.1m based on transfer activity. player_snapshots
    tracks this over time. Managers get 50% of profit when selling.

  ownership: >
    selected_by_percent = global (12M+ managers). Mini-league ownership
    must be calculated from league squads. "Template" = >25% owned.
    "Differential" = <10% owned.

  fixture_difficulty: >
    FDR 1-5: 1=easiest, 5=hardest. Per-fixture per-team (home vs away
    difficulty can differ). Home advantage matters.

  gameweek_context: >
    "This week" = is_current = true. "Next week" = is_next = true.
    Between GWs: use most recent finished for results, next unfinished
    for planning.

  player_status: >
    'a'=available, 'i'=injured, 'd'=doubtful, 's'=suspended,
    'u'=unavailable. Always check before surfacing a player — showing
    an injured player without flagging it is a data integrity failure.

  no_predictions: >
    Alfred does NOT predict outcomes, forecast points, or recommend
    decisions. It surfaces data in views that help users decide.
    "Who should I captain?" → "Here are your captain options by form,
    fixture, and ownership" NOT "Captain Salah."
```

---

## 12. Field Enums

```yaml
field_enums:
  players.status: ["a", "i", "d", "s", "u"]
  positions.short_name: ["GKP", "DEF", "MID", "FWD"]
  positions.fpl_id: [1, 2, 3, 4]
  squads.multiplier: [0, 1, 2, 3]
  squads.slot: [1-15]
  manager_seasons.chip_used: ["wildcard", "bboost", "3xc", "freehit", null]
  fixtures.home_difficulty: [1, 2, 3, 4, 5]
  fixtures.away_difficulty: [1, 2, 3, 4, 5]
  manager_links.is_primary: [true, false]
```

---

## 13. Empty Response Messages

```yaml
empty_responses:
  squad: >
    No squad found for this gameweek. Is your FPL account linked?
  scouting: >
    No players match those filters. Try widening the price range or
    removing the status filter.
  market: >
    No transfer or price data for that period. The snapshot may not
    have been synced yet.
  league: >
    No league standings found. Check that the league ID is correct
    and standings have been synced.
  live: >
    No live data yet — matches may not have started or data hasn't synced.
  fixtures: >
    No fixtures found for that range. The schedule may not be published yet.
```

---

## 14. Five Test Conversations

**Coverage matrix:**

| Test | READ | WRITE | UPDATE | DELETE | ANALYZE | GENERATE | Multi-step Think |
|------|:----:|:-----:|:------:|:------:|:-------:|:--------:|:----------------:|
| 1. Quick squad | x | | | | | x | |
| 2. Scout + watchlist | x | x | | x | | x | x |
| 3. Captain data view | x | | | | x | x | x (complex) |
| 4. Transfer planning | x | x | x | x | x | x | x (complex) |
| 5. League rivalry | x | | | | x | x | x |

### Test 1: Quick Mode — Show Squad (READ + GENERATE)

```
Turn 1:
  User: "show my squad"
  Understand: quick_mode = true, subdomain = "squad"
  Act:
    - db_read: squads WHERE manager_id = {auto-injected primary}, gameweek = {current_gw}
      → 15 rows, FK-enriched with player web_name + team short_name
  Reply: Formatted squad in formation view.
  Artifact: SquadArtifact (basic — no annotations yet)

  Tests: quick_mode detection, auto-injected manager_id (from session cache),
    FK enrichment, basic GENERATE (structured squad output).
  Note: No preliminary manager_links read needed — middleware auto-injects
    primary manager_id from session cache (see Middleware Behaviors).
```

### Test 2: Scout → Watchlist → Remove (READ + WRITE + DELETE + GENERATE)

```
Turn 1:
  User: "midfielders under 8m sorted by form"
  Understand: quick_mode = true, subdomain = "scouting"
  Act: db_read players WHERE position_id = MID, price <= 8.0, status = 'a'
    ORDER BY form DESC, LIMIT 20
  Reply: TableArtifact — 20 midfielders with form, price, points, ownership
  Entities: player_1 → Mbeumo, player_2 → Rogers, player_3 → Dibling...

Turn 2:
  User: "watch the top 3"
  Think: plan_direct (3 writes)
    Step 1 (write, scouting): db_create watchlist — player_1 (Mbeumo)
    Step 2 (write, scouting): db_create watchlist — player_2 (Rogers)
    Step 3 (write, scouting): db_create watchlist — player_3 (Dibling)
  Reply: "Added Mbeumo, Rogers, and Dibling to your watchlist."

Turn 3:
  User: "show my watchlist with fixtures"
  Think: plan_direct (2 steps)
    Step 1 (read, scouting): db_read watchlist, JOIN players for current stats
    Step 2 (read, fixtures): fixtures for watchlist players' teams, next 5 GWs
    Step 3 (generate, scouting): TableArtifact — watchlist with form + fixtures
  Reply: "[TableArtifact] Mbeumo has the best fixture run — BHA(H), SHU(A),
    NFO(H). Rogers faces tougher opponents."

Turn 4:
  User: "actually drop Rogers, he's not starting"
  Think: plan_direct
    Step 1 (delete, scouting): db_delete watchlist WHERE player_id = player_2
  Reply: "Removed Rogers from your watchlist."

  Tests: quick_mode READ, WRITE (batch create), READ + GENERATE (multi-step),
    DELETE, entity refs across turns.
```

### Test 3: Captain Data View (READ + ANALYZE + GENERATE, complex Think)

```
Turn 1:
  User: "captain options this week"
  Think: plan_direct (4 steps, 2 groups)
    Group 0 (parallel reads):
      Step 1 (read, squad): current squad (manager_id auto-injected)
      Step 2 (read, scouting): player_gameweeks for starting XI, last 5 GWs
      Step 3 (read, fixtures): this GW fixtures for squad players' teams
    Group 1 (depends on reads):
      Step 4 (generate, squad): ComparisonArtifact — starting XI sorted by
        form, with fixture difficulty, xGI, ownership %
  Reply: "Here's your XI by form and fixture. [ComparisonArtifact]
    Salah and Haaland both have favorable matchups. Salah's form
    edge: 8.4 avg vs 6.1."
  Note: Alfred does NOT say "Captain Salah." It shows the data.

Turn 2:
  User: "how does league captaincy look?"
  Think: plan_direct (3 steps, 2 groups)
    Group 0:
      Step 1 (read, league): all league squads for this GW
    Group 1 (complex ANALYZE):
      Step 2 (analyze, league): From squads already in context, count how
        many league managers captain each player. Calculate captain
        ownership % per player for the user's starting XI. Identify
        differential captain options (<10% captained in league).
      Step 3 (generate, squad): re-render ComparisonArtifact with league
        captain % column added
  Reply: "Updated. [ComparisonArtifact] Salah captained by 14/22 in your
    league. Haaland 5/22. Palmer 0 — true differential captain."

  Tests: complex multi-step Think with grouped parallel reads, ANALYZE
    doing league-wide aggregation (LLM counting across ~22 squads),
    GENERATE layering onto existing artifact, no-prediction philosophy.
```

### Test 4: Transfer Planning — Full CRUD (WRITE + READ + UPDATE + DELETE + ANALYZE + GENERATE)

```
Turn 1:
  User: "Watkins is injured, I'm thinking Isak or Cunha as replacement"
  Think: plan_direct (4 steps, 2 groups)
    Group 0 (parallel reads):
      Step 1 (read, squad): current squad — confirm Watkins, get bank
      Step 2 (read, scouting): player details for Isak and Cunha
      Step 3 (read, fixtures): next 5 GW fixtures for all 3 players' teams
    Group 1:
      Step 4 (generate, scouting): ComparisonArtifact — Watkins vs Isak
        vs Cunha: form, price, fixtures, xGI, ownership
  Reply: "[ComparisonArtifact] Watkins flagged injured (75%). You have
    £0.7m ITB so budget up to £7.9m. Isak (£8.1m) is over budget.
    Cunha (£7.2m) fits with £0.7m to spare."
  Entities: player_4 → Watkins, player_5 → Isak, player_6 → Cunha

Turn 2:
  User: "plan the Cunha transfer for next week"
  Think: plan_direct
    Step 1 (write, market): db_create transfer_plans — user_id = {user},
      manager_id = {me}, gameweek = {next}, player_out_id = player_4,
      player_in_id = player_6, price_out = Watkins.price, price_in = Cunha.price
  Reply: "Planned: Watkins → Cunha for GW28. Want to see your squad
    after that move?"

Turn 3:
  User: "yeah show me"
  Think: plan_direct (3 steps, 2 groups)
    Group 0:
      Step 1 (read, squad): current squad
      Step 2 (read, market): db_read transfer_plans (user-owned, auto-scoped)
    Group 1 (complex ANALYZE):
      Step 3 (analyze, squad): Project the squad with transfer plans
        applied — swap Watkins out, Cunha in. Recalculate formation
        validity. Note price delta and remaining budget. Flag any
        squad constraint issues (e.g., >3 from same team).
      Step 4 (generate, squad): SquadArtifact — projected squad with
        Cunha replacing Watkins, annotated "PLANNED" badge
  Reply: "[SquadArtifact — projected] Cunha slots into your XI. Formation
    stays 3-4-3. Budget after: £1.4m ITB. No squad rule issues."

Turn 4:
  User: "actually move that to GW29, I want to wait"
  Think: plan_direct
    Step 1 (update, market): db_update transfer_plans WHERE id = {plan id},
      SET gameweek = 29
  Reply: "Moved to GW29. Cunha's fixtures still look good that week — SHU(H)."

Turn 5:
  User: "nah cancel it, I'll go Isak and take the hit"
  Think: plan_direct (2 steps)
    Step 1 (delete, market): db_delete transfer_plans WHERE id = {plan id}
    Step 2 (write, market): db_create transfer_plans — player_out = Watkins,
      player_in = Isak, gameweek = 29
  Reply: "Cancelled Cunha plan. New plan: Watkins → Isak for GW29.
    That's £0.2m over budget — you'd need a price drop or a hit."

  Tests: full CRUD cycle (CREATE → READ → UPDATE → DELETE → CREATE),
    complex ANALYZE (squad projection with constraints), multi-step
    Think with parallel reads, entity refs across 5 turns, GENERATE
    with annotated projection.
```

### Test 5: League Rivalry — Differential ANALYZE (READ + ANALYZE + GENERATE)

```
Turn 1:
  User: "show my league"
  Quick mode: db_read league_standings WHERE league_id = {league_1}
  Entity registry: league_1 → {league_id: 12345, label: "Work League"}
  Reply: [TableArtifact — standings: rank, points, GW points, movement]
    "You're 3rd, 12 points behind the leader RishX1."
  Entities: mgr_3 → RishX1 (leader), mgr_4 → DaveFC (2nd)

Turn 2:
  User: "what's different between me and the top 3?"
  Think: plan_direct (4 steps, 3 groups)
    Group 0 (parallel reads):
      Step 1 (read, league): mgr_3's squad for this GW
      Step 2 (read, league): mgr_4's squad for this GW
    Group 1 (complex ANALYZE):
      Step 3 (analyze, league): Compare 3 squads (mgr_1, mgr_3, mgr_4).
        For each player, mark which managers own them. Identify:
        - Template players (owned by all 3)
        - Pairwise differentials (owned by 2 of 3)
        - Unique picks (owned by only 1)
        Calculate form and points delta for each differential.
        Assess which differentials have been gaining/losing points.
    Group 2:
      Step 4 (generate, league): ComparisonArtifact — 3 columns (You,
        RishX1, DaveFC) showing unique picks + shared template, with
        form and points delta annotations
  Reply: "[ComparisonArtifact] Template (all 3): Salah, Haaland, Saka,
    Alexander-Arnold, Raya. Your uniques: Mbeumo (+12 pts edge over
    their alternatives), Gabriel. RishX1's uniques: Palmer, Watkins.
    DaveFC's uniques: Gordon, Isak."

Turn 3:
  User: "chart the differentials' form"
  Think: plan_direct (2 steps)
    Step 1 (read, scouting): player_gameweeks for all unique picks, last 6 GWs
    Step 2 (generate, league): ChartArtifact — form lines, color-coded by
      manager (3 colors), one line per differential player
  Reply: "[ChartArtifact] Your Mbeumo trending up — 4 returns in 6.
    RishX1's Watkins flatlined since injury. DaveFC's Isak most consistent."

  Tests: complex multi-manager ANALYZE (3-way squad diff with aggregation),
    entity refs (mgr_1, mgr_3, mgr_4), multi-step Think with grouped
    parallel reads, GENERATE (comparison + chart across turns).
```

---

## 15. Capability Gaps

### Gap 1: Free Transfer Count (Important)

**For:** "How many FTs do I have?"
**Issue:** Not stored. Must be derived from manager_seasons history.
**Workaround:** ANALYZE can compute from data in context. Better: a PostgreSQL
function `get_free_transfers(manager_id)`.

### Gap 2: Data Freshness (Operational)

**For:** Live GW experience
**Issue:** Alfred reads from Supabase, not the FPL API. Data freshness depends
on sync pipeline frequency. During live matches, even 15-minute staleness
degrades the experience.
**Mitigation:** Surface `ingested_at` timestamps. "Last updated: 12 min ago."

### Gap 3: Mini-League Ownership (Compute-Heavy for Large Leagues)

**For:** "Ownership in my league"
**Issue:** Requires reading ALL squads for ALL league managers for a GW. A
22-person league = 330 rows (fine). A 200-person league = 3,000 rows (needs
pagination or pre-aggregation).
**Workaround:** Read with `manager_id in [...]` filter. Works for small/medium
leagues. Large leagues may need an RPC.

### Gap 4: Player Name Fuzzy Matching (UX)

**For:** "Show me Haland" (typo for Haaland)
**Issue:** `ilike` works for substrings but not typos.
**Workaround:** `ilike` is good enough for MVP. Most FPL names are distinctive.

### Gap 5: Transfers Table (Schema Gap)

**For:** Transfer history views, league transfer round-ups
**Issue:** The `transfers` table doesn't exist in the current schema. The FPL
API endpoint exists (`/entry/{id}/transfers/`) but the pipeline doesn't sync it.
**Fix:** Add table + pipeline sync. Straightforward.

### Gap 6: Saved Views / Dashboards (Future)

**For:** "Save this comparison for later"
**Issue:** No persistence for generated artifacts. All views are ephemeral.
**Future:** A `saved_views` user-owned table. Not MVP.

---

## Appendix: Subdomain × Table Access Matrix

| Table | squad | scouting | market | league | live | fixtures |
|-------|:-----:|:--------:|:------:|:------:|:----:|:--------:|
| players | x | x | x | x | x | |
| teams | x | x | x | x | x | x |
| positions | x | x | | | | |
| leagues | | | | x | | |
| gameweeks | x | x | x | x | x | x |
| player_gameweeks | | x | | | x | |
| fixtures | | x | | | x | x |
| player_snapshots | | x | x | | | |
| squads | x | | | x | x | |
| transfers | | | x | x | | |
| transfer_plans | | | x | | | |
| manager_seasons | x | | x | x | | |
| league_standings | | | | x | | |
| manager_links | x | | x | x | x | |
| watchlist | | x | x | | | |

---

## 16. Future Work — The Magic

> This section captures design questions and brainstorm directions for the
> capabilities that go BEYOND the MVP plumbing. The MVP validates the pipeline
> (READ → simple ANALYZE → structured output → Reply). This section is where
> we iterate on what makes Alfred genuinely powerful.

### The Three-Layer Architecture (Crystallized Direction)

The MVP uses Act for everything (CRUD + simple ANALYZE + structured GENERATE).
The future architecture separates these into three specialized agents, each
with a clean job. Think orchestrates them.

```
Act       = db_read, db_create, db_update, db_delete  (pure CRUD, that's it)
ANALYZE   = data scientist with internal Python        (iterative, has DB connection)
GENERATE  = pure dataviz / UI agent                    (rendering only)
```

**How they interact:**

```
Think: "user wants league differentials"
  Step 1 (read):     get_schema + sample rows         ← Act does this (CRUD)
  Step 2 (read):     user context from manager_links   ← Act does this (CRUD)
  Step 3 (analyze):  figure out differentials           ← ANALYZE does this (Python, loops)
  Step 4 (generate): render comparison                  ← GENERATE does this (dataviz)
```

**Key principles:**
- **Act never gets smarter than CRUD.** The intelligence lives in ANALYZE
  and GENERATE as specialized agents that Think orchestrates.
- **ANALYZE isn't calling Act to run Python.** ANALYZE IS the Python runner.
  It has its own DB connection, writes its own queries, iterates on its own
  output (loop until step_complete).
- **GENERATE doesn't touch the DB, doesn't analyze.** It takes structured
  data from ANALYZE and renders visuals. Pure rendering agent.
- **READ becomes reconnaissance.** Act's db_read seeds ANALYZE with context
  (schema, sample rows, user prefs) — not bulk data injection. Think plans
  a few reads to orient the data scientist, then hands off.
- **Think becomes lighter.** Today Think plans reads + simple analyze. In the
  future, Think plans "analyze until step_complete" and lets ANALYZE iterate
  internally. Think orchestrates, doesn't micromanage.

### ANALYZE as Data Scientist

The MVP ANALYZE is LLM-only — the model reasons over data already in context.
This works for small datasets but breaks down for:
- Aggregations across many rows (league-wide ownership across 200 managers)
- Statistical computations (rolling averages, percentile ranks, correlations)
- Complex comparisons (cross-GW trend analysis, multi-factor scoring)

**Direction (from architecture above):** ANALYZE is a specialized agent with:
- Its own DB connection (reads directly, no Act intermediary)
- Python execution capability (writes queries, computes, iterates)
- Iterative loop (analyze until step_complete, not single-shot)
- Structured output contract (dict/DataFrame that GENERATE renders)

**Open questions:**
1. **Execution model:** Built-in Python sandbox (Jupyter-like kernel)?
   Or serverless function invocation?
2. **Scoped vs freeform:** Pre-built analysis functions (semantic tags like
   `compare_players`, `league_ownership`, `form_trend`) as shortcuts, with
   freeform ad-hoc Python as fallback? Or always freeform?
3. **Iteration control:** How does Think know when ANALYZE is "done"?
   Token budget? Explicit step_complete signal? Max iterations?

### GENERATE as Dataviz Agent

The MVP GENERATE outputs structured JSON (artifact type + data). The frontend
has basic renderers. The future GENERATE is a specialized rendering agent.

**Direction:** GENERATE takes structured data from ANALYZE and produces
visual artifacts. It doesn't touch the DB, doesn't analyze. Pure UI agent.

**MVP artifacts are session-scoped dicts** (from PM review C1). GENERATE
produces a Python dict stored as a `pending_artifact`. Reply renders it as
formatted markdown. There is no structured artifact rendering pipeline today.

**Future path:**
1. New artifact output channel (separate from Reply text)
2. Frontend renderers per artifact type
3. Artifact schema contract between GENERATE and frontend
4. Template system: preset visualization templates (`fixture_grid`,
   `player_comparison`, `form_chart`, `squad_board`) that GENERATE
   parameterizes rather than describing freeform

**Open questions:**
1. **Template-first flow:** GENERATE requests available templates, then
   parameterizes the chosen one? More predictable and debuggable.
2. **Python-generated visuals:** Should ANALYZE produce charts (matplotlib/
   plotly) that GENERATE wraps? Or should chart generation stay in GENERATE?
3. **Interactivity:** Can rendered artifacts be interactive (hover, click to
   drill down, toggle columns)? How does interaction feed back into
   the conversation?
4. **Views lifecycle:** Temporary views (session-scoped, expire) vs saved
   views (persisted to `saved_views` table, user explicitly saves).
   Same core mechanic, different lifecycle.

### Semantic Tagging for Analysis Tools

If ANALYZE gets a library of pre-built functions, how do we tag them so the
LLM picks the right one?

**Open questions:**
1. **Tag format:** Semantic descriptions per function? Category tags (e.g.,
   `comparison`, `trend`, `aggregation`)? Both?
2. **Discovery:** Does Think see the full tool catalog? Or does it get a
   filtered subset based on subdomain/context?
3. **Composability:** Can ANALYZE chain multiple tools in one step? Or is
   each tool one step?

### Saved Views & Dashboards

Users will want to save useful views: "save this captain comparison for
every week" or "pin my league table."

**Open questions:**
1. **Storage:** A `saved_views` user-owned table? What schema — artifact
   JSON + metadata? Or parameterized queries that re-execute?
2. **Freshness:** Do saved views re-run on each load (live data)? Or
   snapshot at save time?
3. **Sharing:** Can users share views? (Probably not MVP-adjacent, but
   worth noting.)

### Additional Brainstorm Topics

- **Chip strategy views:** Wildcard/Free Hit/Bench Boost planning surfaces.
  These are complex multi-factor views (fixture runs, squad weaknesses,
  transfer targets). How does Alfred help without prescribing?
- **Historical season comparison:** "How was I doing at this point last
  season?" Requires multi-season data. Schema impact?
- **Push notifications / alerts:** "Tell me when Salah drops in price."
  Out of scope for Alfred's conversation model but adjacent.
- **Social features:** Compare with global averages, most-captained,
  template teams. Much of this data is already in bootstrap-static.
