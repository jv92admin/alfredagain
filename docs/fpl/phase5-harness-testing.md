# Phase 5: Pipeline Harness Testing — Execution Plan

> PM execution doc for validating that core's pipeline components work correctly with FPL domain data.
> This is a **discovery phase** — we test, document, and decide. We do not build features.

---

## 1. Phase Identity

**What this is:** Validate the deterministic pipeline harness with FPL data. Prove that if the LLM returns what we want, the surrounding machinery does the right thing — entity refs are assigned, FK enrichment works, middleware translates IDs, context is assembled correctly, turns are stored.

**What this is not:** Prompt iteration, feature development, or web UI wiring. No new domain code unless a test reveals a bug in existing FPL code.

**Why now:** Phase 4 proved "it runs" (8/8 integration tests pass). Phase 5 proves "it works right." This validation is the prerequisite for:
- Confidence in the repo split (the abstraction holds under scrutiny)
- Safe prompt iteration (know the harness is correct before tuning LLM behavior)
- Web UI wiring (don't discover entity management bugs through the frontend)

**Baseline finding:** Kitchen has never tested pipeline internals in isolation. SessionIdRegistry has 23 unit tests (with StubDomainConfig), but FK enrichment execution, context builders, middleware dispatch, and entity recency have zero isolated tests across any domain. We are creating the first pipeline harness tests for the entire project.

---

## 2. Decision Framework

### When to fix

| Situation | Action |
|-----------|--------|
| Bug in FPL domain code (`src/alfred_fpl/`) | Fix it, add test, note in `implementation-notes.md`, proceed |
| Bug in test fixtures/harness (`tests/fpl/`) | Fix it, proceed |
| Missing FPL domain method or wrong return type | Fix it, note in `implementation-notes.md` |
| Incorrect FPL entity definition (wrong FK fields, wrong table key) | Fix it, add structural test, note in `implementation-notes.md` |

### When to document only

| Situation | Action |
|-----------|--------|
| Bug or implicit assumption in core (`src/alfred/`) | Log in `core-findings.md`, do NOT modify core |
| Core expects format X but docs say Y | Log in `core-findings.md` with exact file:line |
| Core has no error handling for valid domain return types | Log in `core-findings.md` |
| Core behavior is correct but undocumented | Note in `implementation-notes.md` |
| Existing Kitchen test gap (not FPL-specific) | Note in `core-findings.md` as test coverage gap |

### When to escalate

| Situation | Action |
|-----------|--------|
| Ambiguous: could be FPL bug or core assumption | Ask user — present evidence for both interpretations |
| Test reveals architectural limitation (not a bug) | Ask user — this may change the testing strategy |
| Fixing an FPL bug would require changing the domain spec | Ask user — spec is the PM's document |
| Middleware bridge pattern isn't working as designed | Ask user — this is the novel FPL behavior, judgment call |
| More than 3 findings accumulate without a clear path forward | Pause and ask user — may need to reprioritize |

### The bright line

**`src/alfred/` is read-only for this phase.** No exceptions, no "small fixes," no "while we're here." Every core issue gets a finding number and goes in `core-findings.md`. The user decides when and how core gets modified (via the core-maintainer agent).

---

## 3. Seam Map

These are the exact integration points where core calls FPL domain methods. Each seam is a test target.

### Seam A: Entity Registration (CRUD results → SessionIdRegistry)

Core processes CRUD results through `id_registry.py`. For each row returned by `db_read`:

| Call Site | What It Does | FPL Concern |
|-----------|-------------|-------------|
| `id_registry.py:812` | `domain.entities.get(table)` → get `fk_fields` | Must use table name keys (`"players"` not `"player"`) |
| `id_registry.py:846` | `domain.compute_entity_label(record, type, ref)` → display label | Must handle all 11 FPL entity types |
| `id_registry.py:806` | `domain.table_to_type.get(table)` → entity type name | Must be bidirectional with `type_to_table` |
| `id_registry.py:666` | `domain.get_fk_enrich_map()` → FK field → (table, column) | 7 UUID FKs mapped; integer FKs excluded |
| `id_registry.py:218` | `domain.detect_detail_level(type, record)` → "summary"/"full"/None | FPL returns None (no detail tracking) |

**Test target:** Feed hardcoded CRUD results (15 player rows with UUID PKs and FK fields) through SessionIdRegistry with FPL_DOMAIN registered. Assert ref assignment, label computation, FK enrichment queue.

### Seam B: Middleware Dispatch (CRUD layer → domain middleware)

| Call Site | What It Does | FPL Concern |
|-----------|-------------|-------------|
| `crud.py:501` | `domain.get_crud_middleware()` → FPLMiddleware instance | Must return cached singleton (bridge state) |
| `crud.py:171` | `middleware.pre_read(params, user_id)` → ReadPreprocessResult | Must translate manager_id UUID→integer via bridge |
| `crud.py:163` | `domain.get_user_owned_tables()` → set of table names | Must auto-inject user_id for manager_links, watchlist, transfer_plans |
| `crud.py:256` | `domain.get_uuid_fields()` → set of FK field names | Must sanitize empty strings to None |

**Test target:** Create FPLMiddleware with populated bridges. Feed it a `DbReadParams` with a manager_id UUID filter. Assert the filter value is translated to the integer FPL manager ID.

### Seam C: Schema Context (Act prompt assembly → domain schema)

| Call Site | What It Does | FPL Concern |
|-----------|-------------|-------------|
| `schema.py:~351` (`__getattr__`) | `domain.get_subdomain_registry()` → subdomain→tables | 6 subdomains, each with `"tables"` key |
| `schema.py:324` | `domain.get_field_enums()` → subdomain→field→values | All values must be strings (core does `', '.join`) |
| `schema.py:329` | `domain.get_semantic_notes()` → subdomain→text | Keys must be subdomain names (core does `.get(subdomain)`) |
| `schema.py:339` | `domain.get_subdomain_examples()` → subdomain→text | Values must be strings (core does `parts.append`) |

**Test target:** Call `get_subdomain_context()` from `schema.py` with FPL domain active for each of the 6 subdomains. Assert the returned context string contains field enums, semantic notes, and examples without TypeError.

### Seam D: Prompt Assembly (pipeline nodes → domain prompt methods)

| Call Site | What It Does | FPL Concern |
|-----------|-------------|-------------|
| `understand.py:73` | `domain.get_understand_prompt_content()` → full prompt or "" | FPL returns full content |
| `think.py:88` | `domain.get_think_prompt_content()` → full prompt or "" | FPL returns full content |
| `think.py:197` | `domain.get_domain_snapshot(user_id)` → session context | Requires live Supabase (skip in harness) |
| `act.py:355` | `domain.get_act_prompt_content(step_type)` → per-type prompt | 4 step types: read, write, analyze, generate |
| `act.py:377` | `domain.get_act_prompt_injection(step_type)` → injection text | Appended after core layers |
| `reply.py:47` | `domain.get_reply_prompt_content()` → full prompt | FPL returns full content |

**Test target:** Call each prompt method. Assert non-empty return, no-prediction rule present in analyze/generate/reply, FPL jargon present. This is structural — we're not testing LLM behavior, just that the prompts are well-formed.

### Seam E: Context Builders (registry state → prompt context blocks)

| Call Site | What It Does | FPL Concern |
|-----------|-------------|-------------|
| `builders.py:327` | `domain.entities.get(table)` → check detail_tracking | FPL entities have detail_tracking=False |
| `builders.py:300` | `domain.get_entity_data_legend(type)` → legend text | FPL returns None |
| `builders.py:326` | `domain.type_to_table.get(type)` → table name | Must match entity definitions |

**Test target:** Populate a SessionIdRegistry with FPL entity refs. Call `build_think_context()` and `build_act_context()`. Assert the output contains the right ref labels and entity sections.

### Seam F: Entity Lifecycle (multi-turn ref management)

| Behavior | Where | FPL Concern |
|----------|-------|-------------|
| Ref assignment across turns | `id_registry.py` | Do player refs persist across turns? |
| Entity recency window | `id_registry.py:996-1023` | Hardcoded to 2 turns. FPL data refs should expire. |
| FK lazy registration | `id_registry.py` | FK refs (team_id, position_id) created on first encounter |

**Test target:** Simulate 3 turns of CRUD results through the registry. Assert: turn 1 refs still exist in turn 2 (within window), turn 1 data refs expired by turn 3 (outside window), reference entities (players, teams) persist.

---

## 4. Test Plan

### Layer 1: Entity Management Harness (no LLM, no network)

**Goal:** Prove the deterministic harness works with FPL data.

| Test | What It Validates | Seams |
|------|-------------------|-------|
| `test_player_ref_assignment` | 15 player rows → player_1..player_15 refs assigned | A |
| `test_team_ref_assignment` | Team rows → team_1..team_N refs with correct labels | A |
| `test_fk_enrichment_queued` | Player rows with team_id FK → enrichment queue populated | A |
| `test_entity_label_computation` | `compute_entity_label` returns correct labels for each type | A |
| `test_middleware_manager_translation` | UUID manager_id filter → integer via bridge | B |
| `test_middleware_auto_inject_primary` | No manager_id filter on squad table → primary injected | B |
| `test_middleware_league_translation` | UUID league_id filter → integer via bridge | B |
| `test_middleware_default_limits` | Large table query → limit capped at 50 | B |
| `test_user_owned_auto_scope` | Reads on watchlist/transfer_plans → user_id filter added | B |
| `test_multi_turn_ref_persistence` | Player refs from turn 1 accessible in turn 2 | F |
| `test_data_ref_expiry` | Data table refs (squad_1) expire after recency window | F |
| `test_reference_entity_persistence` | Player/team refs survive beyond recency window | F |
| `test_fk_lazy_registration` | First encounter of team_id FK → team ref created | F |

### Layer 2: Context Assembly (no LLM, no network)

**Goal:** Prove prompt inputs are assembled correctly from FPL state.

| Test | What It Validates | Seams |
|------|-------------------|-------|
| `test_schema_context_squad` | `get_subdomain_context("squad")` includes field enums + notes | C |
| `test_schema_context_all_subdomains` | All 6 subdomains produce valid context without TypeError | C |
| `test_think_context_with_fpl_refs` | Entity refs appear in Think prompt context | E |
| `test_act_context_with_fpl_refs` | Entity data appears in Act prompt context | E |
| `test_prompt_content_nonempty` | All 7 prompt methods return non-empty strings | D |
| `test_prompt_no_prediction_rule` | Analyze/generate/reply prompts contain no-prediction language | D |
| `test_prompt_fpl_voice` | Prompts contain FPL-specific jargon | D |

### Layer 3: Full Pipeline (requires LLM — deferred)

Not in scope for Phase 5. Layer 3 begins after Layer 1+2 are green and is essentially prompt iteration.

---

## 5. Agent and Skill Needs

### Current agents — sufficient?

| Agent | Role in Phase 5 | Sufficient? |
|-------|-----------------|-------------|
| `fpl-qa` | Runs tests, documents failures | Yes — recently pivoted to ongoing regression owner |
| `fpl-domain-architect` | Fixes FPL domain bugs found by tests | Yes — if tests reveal FPL code issues |
| `fpl-pm` | Maintains docs, coordinates | Yes |
| `core-maintainer` | Reads core findings, plans core fixes (not in Phase 5) | Not needed yet |

### Skills — one addition needed

| Skill | Status |
|-------|--------|
| `skills/fpl/qa.md` | Just created — has test suites, validation checklist, regression patterns |
| `skills/fpl/SKILL.md` | Has domain overview |
| `skills/orchestration/SKILL.md` | Has pipeline stages, SessionIdRegistry, context model |
| **`skills/fpl/seam-map.md`** | **NEW — should capture Section 3 of this doc as a durable reference** |

The seam map (Section 3) is detailed enough to warrant its own skill file. Tests will reference it. Future domains will use it as a template for their own seam validation.

**Decision: Create `skills/fpl/seam-map.md` at the start of Phase 5, extracted from this doc.**

---

## 6. Escalation Triggers

### Come back to the user when:

1. **A test reveals the harness assumption is wrong** — e.g., SessionIdRegistry doesn't work the way the docs describe. This could change the entire test strategy.

2. **More than 3 core findings accumulate** — Pattern recognition is more valuable than individual findings. Batch them for the user to review.

3. **Middleware bridge testing reveals the singleton pattern is insufficient** — This is FPL's most novel behavior. If it doesn't hold, we need an architectural discussion.

4. **Entity recency window doesn't behave as expected** — Hardcoded to 2 turns is a known limitation (Finding #1). Testing may reveal it's worse than expected.

5. **FK enrichment doesn't work for any of FPL's 7 UUID FK mappings** — This would mean entity labels are wrong in all prompts. Major.

6. **Layer 1 tests pass but Layer 2 context assembly produces malformed prompts** — Gap between "entities exist" and "entities appear correctly in prompts."

### Proceed autonomously when:

- FPL domain code has a straightforward bug (wrong field name, missing return, type mismatch) → fix, test, note
- Test fixture needs updating → fix, proceed
- A test needs to be restructured for better isolation → fix, proceed
- Findings are clean and well-documented → log and continue

---

## 7. Execution Sequence

```
Phase 5A: Seam Discovery (read-only, ~30 min)
├── Read core code at each seam from Section 3
├── Compare actual code to our mental model
├── Document any surprises in implementation-notes.md
└── Gate: Do we understand the seams well enough to write tests?

Phase 5B: Layer 1 Tests — Entity Management (write tests, ~2 hours)
├── Build test fixtures (hardcoded CRUD results, FPL entity data)
├── Write 13 harness tests from Layer 1 plan
├── Run, debug, document findings
└── Gate: All 13 tests green? Any core findings?

Phase 5C: Layer 2 Tests — Context Assembly (write tests, ~1 hour)
├── Build on Layer 1 state (registry populated from 5B)
├── Write 7 context assembly tests from Layer 2 plan
├── Run, debug, document findings
└── Gate: All 7 tests green? Prompts well-formed?

Phase 5D: Document and Decide (~30 min)
├── Update ROADMAP.md with Phase 5 results
├── Review all new core findings
├── Decision: ready for repo split? Ready for prompt iteration?
└── Present to user
```

---

## References

| Doc | Path |
|-----|------|
| FPL Domain Spec | `docs/ideas/fpl-domain-spec.md` |
| Core Findings | `docs/fpl/core-findings.md` |
| Implementation Notes | `docs/fpl/implementation-notes.md` |
| Phase 4 Results | `docs/fpl/ROADMAP.md` (Phase 4 section) |
| SessionIdRegistry Tests | `tests/core/test_id_registry.py` |
| FPL Structural Tests | `tests/fpl/test_domain.py` |
| FPL Integration Tests | `tests/fpl/test_integration.py` |
