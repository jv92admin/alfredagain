# FPL Domain Skill

Alfred's FPL domain makes Alfred an FPL data companion — on-demand analysis, squad views, league rivalry data, and transfer planning for Fantasy Premier League managers. FPL is the first domain built from the DomainConfig protocol after Kitchen.

## Package Structure

```
src/alfred_fpl/
├── __init__.py              # register_domain(FPL_DOMAIN)
├── config.py                # FPLSettings (Supabase URL/key)
├── domain/
│   ├── __init__.py          # FPLConfig(DomainConfig) + FPL_DOMAIN singleton
│   ├── schema.py            # FIELD_ENUMS, SEMANTIC_NOTES, SUBDOMAIN_REGISTRY
│   ├── formatters.py        # Record formatting, empty responses
│   ├── crud_middleware.py    # FPLMiddleware — manager_id translation, limits
│   └── prompts/             # One file per pipeline stage
├── db/
│   └── client.py            # Supabase client for FPL instance
```

## Guardrails

1. **Zero core changes.** `git diff src/alfred/` must be empty.
2. **No workarounds.** If DomainConfig doesn't fit, flag it — don't patch.
3. **Follow kitchen patterns.** Mirror `src/alfred_kitchen/domain/` structure.
4. **If it doesn't fit, it's a finding.** Document in `docs/fpl/core-findings.md`.

## Key References

| Doc | Path |
|-----|------|
| FPL Domain Spec | `docs/ideas/fpl-domain-spec.md` |
| Phase 0 Decisions | `docs/fpl/phase0-decisions.md` |
| Execution Plan | `docs/fpl/execution_plan.md` |
| Domain Implementation Guide | `docs/architecture/domain-implementation-guide.md` |
| Kitchen Reference | `src/alfred_kitchen/domain/__init__.py` |
| DomainConfig Protocol | `src/alfred/domain/base.py` |

## Entity / Subdomain Summary

**11 Entities:** players, teams, managers (manager_links), leagues, squads, player_gameweeks, player_snapshots, fixtures, transfers, transfer_plans, watchlist

**6 Subdomains:** squad, scouting, market, league, live, fixtures

**3 User-Owned Tables:** manager_links, watchlist, transfer_plans

## Key Middleware Behaviors

- `manager_id` UUID→integer translation via cached `manager_bridge`
- `league_id` UUID→integer translation via cached `league_bridge`
- Primary manager auto-injection when no manager_id filter
- Default limits (50) on large reference tables
- Headline column defaults on players, player_gameweeks

## Framework Validation Role

FPL is the second domain — the one that proves the API. Kitchen couldn't surface implicit contracts because it was built simultaneously with core. Every friction point FPL surfaces (label regression, FK ordering, composite labels, stateful middleware) is a pattern that domain #3 will hit. Document them — they become the framework guide.

**Key insight:** The more FPL is refined, the more it solidifies the seam — the metadata and contract required to snap on another domain. See `docs/fpl/implementation-notes.md` (Appendix: Lessons from FPL) for the 5 pattern categories discovered so far: entity design, label resolution, FK enrichment, middleware patterns, prompt tuning.

## When in Doubt

1. Read Kitchen's implementation first
2. Then adapt for FPL's data model
3. Flag friction in `docs/fpl/core-findings.md`
4. Document patterns in `docs/fpl/implementation-notes.md` — they're the framework guide raw material
