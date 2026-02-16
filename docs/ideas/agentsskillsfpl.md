FPL on Alfred — Project Kickoff
What we're building
An FPL data companion powered by Alfred's domain-abstracted chat engine. Users ask questions about their Fantasy Premier League teams, players, leagues, and transfers. Alfred translates those questions into data views — tables, comparisons, breakdowns — through its existing pipeline (Understand → Think → Act → Reply).
This is a validation exercise. Alfred's core was abstracted from its kitchen domain. FPL is the first domain built from the protocol. If FPLConfig works without modifying src/alfred/, the abstraction is real.
Repo Structure
Two repos, one shared database.
Repo 1: alfredagain (this repo — Alfred mono-repo)
Owns the core engine, the kitchen domain, and the new FPL domain config.
src/├── alfred/                     # Core engine (UNTOUCHED — zero changes allowed)│   ├── domain/base.py          #   DomainConfig protocol, CRUDMiddleware│   ├── graph/                  #   Pipeline nodes (Understand, Think, Act, Reply, Summarize)│   ├── tools/crud.py           #   CRUD executor, ref translation, FK enrichment│   ├── core/id_registry.py     #   Entity refs, session registry│   ├── prompts/templates/      #   Core prompt shells (11 .md files)│   └── ...│├── alfred_kitchen/             # Kitchen domain (existing, reference implementation)│   ├── domain/                 #   KitchenConfig, middleware, prompts│   ├── web/                    #   Kitchen web app│   └── ...│├── alfred_fpl/                 # FPL domain (NEW)│   ├── __init__.py             #   register_domain(FPL_DOMAIN)│   ├── config.py               #   FPLSettings (Supabase URL/key for FPL instance)│   ├── domain/│   │   ├── __init__.py         #   FPLConfig(DomainConfig) — all abstract methods│   │   ├── middleware.py       #   FPLMiddleware(CRUDMiddleware)│   │   │                      #     - manager_id UUID→integer translation│   │   │                      #     - primary_manager_id auto-injection│   │   │                      #     - default limits on large tables│   │   │                      #     - default column selection│   │   └── prompts/│   │       ├── understand_content.py│   │       ├── think_content.py│   │       ├── act_content.py│   │       ├── reply_content.py│   │       └── router_content.py│   ├── migrations/│   │   └── 001_user_tables.sql #   manager_links, watchlist, transfer_plans + RLS│   └── main.py                 #   CLI entry point│docs/├── architecture/               # Core + domain architecture (exists)├── bridge/│   └── alfred-domain-design-guide.md  # PM onboarding doc (exists)├── ideas/│   ├── fpl-domain-spec.md      # Approved spec (exists)│   └── pm-handoff.md           # Handoff with answered questions (exists)└── plans/    └── fpl-kickoff.md          # This document
Repo 2: FPL Data Project (existing, separate)
Owns the database schema, ingestion pipeline, and all reference data.
(existing FPL project)├── ingestion/                  # FPL API → Supabase sync scripts├── migrations/                 # Schema: all 12 reference tables│   ├── 001_base_tables.sql     #   players, teams, positions, gameweeks│   ├── 002_stats_tables.sql    #   player_gameweeks, player_snapshots│   ├── 003_manager_tables.sql  #   squads, transfers, manager_seasons│   ├── 004_league_tables.sql   #   leagues, league_standings│   └── 005_alfred_compat.sql   #   UUID PKs, column renames, denormalization└── ...
Database Ownership
One Supabase instance, two owners.
Owner	Tables	Responsibilities
FPL Data Project	players, teams, positions, leagues, gameweeks, fixtures, player_gameweeks, player_snapshots, squads, transfers, manager_seasons, league_standings (12 tables)	Schema design, migrations, API ingestion, data freshness, column renames (fpl_player_id → player_id), denormalization (manager_name, league_name), UUID PK addition, SELECT-only RLS
Alfred FPL Domain	manager_links, watchlist, transfer_plans (3 tables)	Schema for user-owned tables, full CRUD RLS (WHERE user_id = auth.uid()), application-layer migrations
The contract between them is fpl-domain-spec.md section 10. The FPL data project delivers tables matching that spec. The Alfred domain consumes them.
Why this split:
The ingestion pipeline (cron jobs, API calls, data transforms) has nothing to do with chat orchestration
Reference data is shared infrastructure — other apps (web dashboard, etc.) could consume it too
User-owned tables are Alfred-specific — only Alfred writes manager_links, watchlist, transfer_plans
When alfred_fpl extracts to its own repo later, only Python code moves — zero DB migration
Team / Agent Roles
Agent 1: Data Engineer — Schema & Pipeline
Works in: FPL Data Project repo
Owns: The 12 reference tables and the pipeline that fills them.
Task	Detail
Migrate existing tables	Rename dim_/fact_ prefixes, add UUID id PKs, retain fpl_id as unique natural key
Create new tables	leagues (dimension), transfers (reference — API-synced transfer history)
Column renames	fpl_player_id → player_id on squads, player_gameweeks, player_snapshots, watchlist
Denormalize labels	manager_name on squads, transfers, manager_seasons, league_standings. league_name on league_standings
RLS policies	SELECT-only on all 12 reference tables. Service role INSERT/UPDATE for pipeline sync
Seed test data	≥ 2 managers, ≥ 1 league, ≥ 5 GWs of data, current + next GW flags set
Input: Spec section 10 (Schema), section 2 (Data Model), pm-handoff.md Q2 (denormalization decision)
Done when: All 12 tables match the spec schema. SELECT * FROM squads WHERE manager_id = 6578679 AND gameweek = 27 returns 15 rows with UUID PKs and player_id as UUID FK.
Agent 2: Domain Architect — FPLConfig & Middleware
Works in: Alfred mono-repo (src/alfred_fpl/)
Owns: The FPLConfig class, middleware, and structural wiring.
Task	Detail
FPLConfig(DomainConfig)	Implement all abstract methods from src/alfred/domain/base.py
11 EntityDefinitions	4 reference (players, teams, managers, leagues) + 7 FK translation (squads, player_gameweeks, player_snapshots, fixtures, transfers, transfer_plans, watchlist)
6 SubdomainDefinitions	squad, scouting, market, league, live, fixtures — with aliases
FK enrichment map	7 UUID FK columns → target table + label column
User-owned tables	get_user_owned_tables() → {manager_links, watchlist, transfer_plans}
User table migrations	001_user_tables.sql — CREATE TABLE + RLS for the 3 user-owned tables
FPLMiddleware	manager_id UUID→integer translation via cached bridge, primary_manager_id auto-injection, default limits (50 on large tables), default columns (headline vs full)
Session bootstrap	get_domain_snapshot() — current_gw, next_gw, gw_deadline, primary_manager_id
Domain registration	register_domain(FPL_DOMAIN) in __init__.py
Input: domain-implementation-guide.md (step-by-step), core-domain-architecture.md, spec sections 1-6 + 10 (middleware), pm-handoff.md Q1/Q3, Kitchen config as reference (src/alfred_kitchen/domain/)
Depends on: Agent 1 (reference tables must exist for middleware to query manager_links)
Done when: FPLConfig satisfies the protocol. python -c "from alfred_fpl.domain import FPLConfig; c = FPLConfig(); print(c.entities().keys())" runs without error. Middleware unit test confirms mgr_3 → integer translation.
Agent 3: Prompt Engineer — Domain Voice & Content
Works in: Alfred mono-repo (src/alfred_fpl/domain/prompts/)
Owns: Every word the LLM reads that's FPL-specific.
Task	Detail
System identity	"You are Alfred, an FPL data companion" — tone, tenets, no-predictions philosophy
Understand content	Quick mode table (FPL commands), reference resolution examples (player names, "my team", "the leader"), valid subdomain names, curation examples
Think content	Domain context (what FPL is, what Alfred enables), planning guide (subdomain table, cross-subdomain patterns), conversation management examples (iterative view building), output contract examples
Act content	Per-step-type guidance: READ (player search, squad lookup, fixture schedule), WRITE (watchlist, transfer plans), ANALYZE (form assessment, differential identification, fixture runs), GENERATE (comparison tables, fixture grids, form charts)
Reply content	Subdomain formatting guide (squad as formation, players as stat table, fixtures as grid, league as standings table), example lines
6 personas	squad, scouting, market, league, live, fixtures
Semantic notes	Squad composition, budget rules, captaincy, chips, price changes, ownership, no-predictions
Empty response messages	Per subdomain fallback text
Input: Spec sections 0, 6, 7, 11-13. Kitchen prompts as structural reference (src/alfred_kitchen/domain/prompts/). prompt-assembly.md for how injection works.
Depends on: Nothing — can start day one. Coordinate with Agent 4 on what routing/planning needs to "know."
Done when: Each get_*_prompt_content() method returns content. Assembled prompts (visible in prompt logs) read coherently and match the FPL spec's tone and examples.
Agent 4: QA Lead — Test Runs & Validation
Works in: Alfred mono-repo (running the chat, reading prompt logs)
Owns: End-to-end validation that the system works.
Task	Detail
5 test conversations	From spec section 14: (1) Quick squad, (2) Scout + watchlist, (3) Captain data view, (4) Transfer planning full CRUD, (5) League rivalry
Prompt log audit	After each run: correct routing? Sensible plan? Clean execution? Good formatting?
Entity lifecycle	Refs persist across turns? FK labels appear ("Salah" not UUID)? Stale refs expire after 2 turns?
Middleware validation	mgr_3 resolves to integer? Auto-injection works for "show my squad"? Default limits fire?
Zero-UUID check	No raw UUIDs reach the LLM in any prompt log
RLS validation	User A can't see User B's watchlist
Edge cases	Player name typos, ambiguous refs ("him"), empty results, over-budget transfers
Regression sweep	Core src/alfred/ has zero modifications
Input: Spec sections 7-9, 14 (test conversations). pipeline-stages.md, sessions-context-entities.md, crud-and-database.md for expected behavior.
Depends on: Agents 1-3 (needs working schema + config + prompts)
Done when: All 5 test conversations pass. Prompt logs are clean. Entity refs work across turns. git diff src/alfred/ shows no changes.
Sequencing
            Week 1              Week 2              Week 3          ┌──────────┐       ┌──────────┐       ┌──────────┐Agent 1   │ Schema + │       │ Seed     │       │ On-call  │(DB)      │ Pipeline │       │ test data│       │ for fixes│          └──────────┘       └──────────┘       └──────────┘                                  │Agent 3   ┌──────────┐       ┌───▼──────┐       ┌──────────┐(Prompts) │ Draft all│       │ Wire into│       │ Iterate  │          │ content  │       │ FPLConfig│       │ from logs│          └──────────┘       └──────────┘       └──────────┘                                  │Agent 2   │ (blocked) │      ┌───▼──────┐       ┌──────────┐(Config)  │           │      │ FPLConfig│       │ Fix bugs │          │           │      │ + Middle.│       │ from QA  │                             └──────────┘       └──────────┘                                                     │Agent 4   │           │      │           │      ┌───▼──────┐(QA)      │           │      │           │      │ 5 tests  │          │           │      │           │      │ + audit  │                                                └──────────┘
Week 1: Agent 1 (schema) and Agent 3 (prompt content) run in parallel — no dependencies
Week 2: Agent 2 builds FPLConfig once tables exist. Agent 3 wires content into the config methods
Week 3: Agent 4 runs test conversations. Agents 2 + 3 iterate based on prompt logs and failures
Success Criteria
MVP Validated
"Show my squad" → 15 players with web_names and team short_names, quick mode
"Midfielders under 8m" → filtered, sorted player table with FK-enriched labels
"Watch the top 3" → 3 watchlist creates; "drop X" → 1 delete
"Compare Salah and Saka" → structured comparison artifact
"Show my league" → "what's different between me and the leader?" → correct entity refs across turns, rival squad via integer middleware
Zero raw UUIDs in any prompt log
RLS enforced on all user-owned tables
Architecture Validated
git diff src/alfred/ is empty — zero core changes
FPLConfig implements DomainConfig with no workarounds
Middleware handles UUID → integer bridge cleanly
Entity context doesn't flood prompts (50 refs don't persist past 2 turns)
Key Documents
Document	Path	Read by
FPL Domain Spec (approved)	docs/ideas/fpl-domain-spec.md	All agents
PM Handoff (3 Qs answered)	docs/ideas/pm-handoff.md	Agents 1, 2
Domain Implementation Guide	docs/architecture/domain-implementation-guide.md	Agent 2
Alfred Design Guide (PM doc)	docs/bridge/alfred-domain-design-guide.md	Agent 3
Prompt Assembly	docs/architecture/prompt-assembly.md	Agent 3
Pipeline Stages	docs/architecture/pipeline-stages.md	Agent 4
CRUD and Database	docs/architecture/crud-and-database.md	Agents 1, 2
Sessions, Context, Entities	docs/architecture/sessions-context-entities.md	Agent 4
Core Domain Architecture	docs/architecture/core-domain-architecture.md	Agent 2
Core Public API	docs/architecture/core-public-api.md	Agent 2
Kitchen Config (reference)	src/alfred_kitchen/domain/	Agents 2, 3
DomainConfig Protocol	src/alfred/domain/base.py	Agent 2 (contract)
