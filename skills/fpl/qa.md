# FPL QA Skill

Testing infrastructure, validation patterns, and regression awareness for Alfred's FPL domain.

## Test Suites

### Structural Tests (`tests/fpl/test_domain.py`)

47 tests across 9 classes. No live database required — uses mocked Supabase and registered FPL_DOMAIN.

| Class | What It Validates |
|-------|-------------------|
| `TestDomainRegistration` | FPL_DOMAIN registers, DomainConfig protocol satisfied |
| `TestEntities` | 11 entities, correct table names as keys, FK fields present |
| `TestSubdomains` | 6 subdomains, primary tables, table lists |
| `TestFKEnrichment` | 7 UUID FK mappings, integer FKs excluded |
| `TestMiddleware` | Singleton pattern, bridge state persistence, manager_id translation |
| `TestPrompts` | All 11 prompt methods return non-empty strings |
| `TestEntityProcessing` | `infer_entity_type_from_artifact()`, `compute_entity_label()` |
| `TestSubdomainAliases` | Alias→subdomain resolution |
| `TestGraphWithFPL` | LangGraph compiles with FPL domain active |

### Integration Tests (`tests/fpl/test_integration.py`)

8 tests across 5 classes. Requires live Supabase (`FPL_INTEGRATION=1`).

| Class | Tests | What It Validates |
|-------|-------|-------------------|
| `TestQuickSquad` | 2 | Session bootstrap, manager_id bridge, squad read, multi-turn |
| `TestScouting` | 2 | Player search with filters, watchlist write |
| `TestCaptainData` | 1 | Analyze step, no-prediction rule in reply |
| `TestTransferPlanning` | 1 | Write to user-owned table, plan artifact |
| `TestLeagueRivalry` | 2 | League standings read, rival comparison across turns |

### Running Tests

```bash
# Structural (always safe, no external deps)
pytest tests/fpl/test_domain.py -v

# Integration (requires FPL Supabase + seeded data)
FPL_INTEGRATION=1 pytest tests/fpl/test_integration.py -v -s

# Single test class
pytest tests/fpl/test_domain.py -k TestMiddleware -v
```

## Validation Checklist

For each test conversation (integration or manual), verify:

1. **Session bootstrap**: `get_domain_snapshot()` returns current GW, manager links, session context markdown
2. **Middleware**: manager_id UUID→integer translation works. Default limits applied on large tables.
3. **Entity refs**: Players get `player_N` refs. Data tables get ephemeral refs. No UUIDs in prompts.
4. **FK enrichment**: UUID FK columns enriched with labels. Integer FKs excluded.
5. **Prompts**: FPL voice used, no-prediction rule present, correct persona loaded for subdomain.
6. **Zero core changes**: `git diff src/alfred/` must be empty.

## Known Weak Points

From Phase 4 integration testing:

| Area | Issue | Status |
|------|-------|--------|
| `position_id` filter | LLM sends unresolved position values instead of UUID FKs | Prompt refinement needed |
| League standings format | "(record updated)" placeholders in some responses | Formatting investigation needed |
| Prompt log audit | LangSmith traces not yet reviewed for voice/prediction compliance | Deferred |

## Regression Patterns

Things that broke during the build and could regress:

1. **FIELD_ENUMS must be strings** — Core does `', '.join(values)`. Integer/boolean values cause TypeError.
2. **SEMANTIC_NOTES keyed by subdomain** — Core does `.get(subdomain)`. Topic-keyed notes silently return empty.
3. **SUBDOMAIN_EXAMPLES must be strings** — Core does `parts.append(examples)`. Lists cause TypeError.
4. **Middleware singleton** — Bridge state lost if `get_crud_middleware()` returns a new instance.
5. **Column name: `fpl_manager_id`** — Not `manager_id` on `manager_links` table.
6. **Column name: `price`** — Not `now_cost`. DB stores decimal (8.0), not API tenths (80).

## Test Infrastructure

| File | Purpose |
|------|---------|
| `tests/fpl/__init__.py` | Package init |
| `tests/fpl/conftest.py` | FPL domain registration, mock Supabase, sample data fixtures |
| `tests/fpl/test_domain.py` | 47 structural tests |
| `tests/fpl/test_integration.py` | 8 live Supabase tests |
