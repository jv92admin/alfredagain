# FPL Domain Architect Skill

You build FPLConfig — the DomainConfig implementation for Alfred's FPL domain.

## DomainConfig Contract

| Category | Abstract Methods | Optional Methods (with defaults) |
|----------|-----------------|----------------------------------|
| **Core Properties** | `name`, `entities`, `subdomains` | |
| **Prompt/Persona** | `get_persona()`, `get_examples()` | |
| **Schema/FK** | `get_table_format()`, `get_empty_response()`, `get_fk_enrich_map()`, `get_field_enums()`, `get_semantic_notes()`, `get_fallback_schemas()`, `get_user_owned_tables()`, `get_uuid_fields()`, `get_subdomain_registry()`, `get_subdomain_examples()` | `get_scope_config()` → `{}`, `get_fk_field_aliases()` → `{}` |
| **Entity Context** | | `get_entity_recency_window()` → `2` |
| **Entity Processing** | `infer_entity_type_from_artifact()`, `compute_entity_label()`, `get_subdomain_aliases()` | |
| **Reply Formatting** | `get_subdomain_formatters()` | |
| **CRUD** | | `get_crud_middleware()` → `None`, `CRUDMiddleware.post_read()` → pass-through |
| **Mode/Agent** | `bypass_modes`, `default_agent` | |
| **Handoff** | `get_handoff_result_model()` | |
| **Database** | `get_db_adapter()` | `get_prompt_log_adapter()` → `None` |

## Kitchen File → Method Mapping

| Kitchen File | What It Implements |
|-------------|-------------------|
| `domain/__init__.py` | entities, subdomains, get_fk_enrich_map, entity processing, all delegation |
| `domain/schema.py` | FIELD_ENUMS, SEMANTIC_NOTES, SUBDOMAIN_REGISTRY, SUBDOMAIN_EXAMPLES |
| `domain/formatters.py` | get_table_format, get_empty_response, format_record_*, get_strip_fields |
| `domain/crud_middleware.py` | get_crud_middleware, USER_OWNED_TABLES, UUID_FIELDS |
| `domain/personas.py` | get_persona, get_act_subdomain_header |
| `domain/examples.py` | get_examples |
| `domain/prompts/*.py` | All 7 prompt methods (understand, think, act, reply, router) |
| `db/client.py` | get_db_adapter |
| `config.py` | Settings, Supabase connection |

## FPL Middleware Requirements

**Manager Bridge (critical path):**
1. Session bootstrap queries `manager_links WHERE user_id = {user}` → builds `{UUID: integer}` dict
2. `pre_read` intercepts manager_id filters: UUID (from core ref resolution) → integer (via bridge dict)
3. If no manager_id filter on manager-scoped table → auto-inject primary manager_id

**League Bridge:** Same pattern for league_id on league_standings.

**Default Limits:** 50 on players, player_gameweeks, player_snapshots, fixtures, league_standings.

## Dead/Minimal Methods — Stub Immediately

| Method | Return | Why |
|--------|--------|-----|
| `get_scope_config()` | `{}` | Not abstract (has default). Rarely called. |
| `get_fallback_schemas()` | `{}` | Only fires on DB introspection failure |
| `get_handoff_result_model()` | Minimal Pydantic | Only for bypass modes (FPL has none) |
| `get_payload_compilers()` | `[]` | Only for artifact compilation |
| `get_archive_*` methods | `None`/`[]` | Only for generated content archiving |
| `detect_detail_level()` | `None` | Only for recipe summary/full tracking |
| `get_entity_data_legend()` | `None` | Only for recipe detail legend |
| `get_prompt_log_adapter()` | `None` | Only if your DB has `prompt_logs` table |

## Common Pitfalls

1. **Entity dict keys must be TABLE NAMES** — `"players"` not `"player"`. `_get_fk_fields()` does `domain.entities.get(table)`.
2. **Integer FK exclusion** — `get_fk_enrich_map()` maps 7 UUID FKs. `manager_id` and `league_id` are integers — exclude them. Labels come from denormalized columns.
3. **`pre_read` receives UUIDs** — Core's `_translate_input_params` fires first. By the time middleware sees the filter, `mgr_3` is already a UUID.
4. **Entity recency window** — Configurable via `get_entity_recency_window()` (default: 2). Override to 1 for high-volume data tables.
5. **Middleware singleton** — If middleware has state (bridge dicts), cache the instance. Core calls `get_crud_middleware()` per CRUD operation, not per session.

## Implicit Contracts (from live FPL runs)

These patterns were discovered during FPL integration. They're not FPL-specific — any future domain will hit them. Full writeup: `docs/fpl/implementation-notes.md` (Appendix A1-A4).

### Label Resolution
- **Labels can regress.** A column-subset re-read that omits the name field will overwrite "Salah" with the bare ref `player_1`. Core should never downgrade a real label to a ref.
- **FK-dependent labels require ordering.** If fixture labels are "Arsenal vs Chelsea" (from FK lookups), team entities must be registered first. Natural CRUD flow usually satisfies this, but cold-open queries may not.
- **`compute_entity_label_from_fks()`** — Override for entities whose identity is a relationship (join tables), not a property. Default no-op falls through to standard label logic.

### FK Enrichment
- **Two FK systems.** Core's enrichment is UUID-only (`WHERE id IN (uuids)`). Integer FKs need `post_read` middleware or denormalized columns.
- **Enrichment is two-phase.** `translate_read_output()` queues FKs, `apply_enrichment()` resolves them. Testing only phase 1 gives refs with no labels.
- **Translation vs enrichment.** Translation is input-side (ref → UUID via registry). Enrichment is output-side (UUID → label via FK map). Don't confuse them.

### Entity Design
- **Reference vs data entities** — players/teams are cross-turn stable; squad rows/fixture rows are ephemeral. The protocol doesn't distinguish these — prompt content and recency window do.
- **All FK-bearing tables need EntityDefinitions.** There is no lighter alternative — `_get_fk_fields()` requires one.
