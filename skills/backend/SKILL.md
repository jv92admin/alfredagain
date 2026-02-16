# Backend Skill

> **Scope:** Backend development — CRUD implementation, database patterns, API endpoints
>
> This skill covers **domain-agnostic** core patterns. For kitchen-specific tables, entities, and routes, see `skills/backend/kitchen.md`.

---

## Core Architecture

- **Framework:** FastAPI
- **Database:** Supabase (Postgres + PostgREST query builder)
- **Auth:** Supabase Auth with JWT (RLS enforced)
- **Orchestration:** `alfred` core — LangGraph pipeline, domain-agnostic

---

## Database Patterns

### Client Access

The database adapter is provided by the domain via `DomainConfig.get_db_adapter()`. Core's CRUD executor calls `adapter.table(name).select(...).eq(...).execute()` — the query builder must support PostgREST-style fluent methods.

```python
# DatabaseAdapter protocol (src/alfred/db/adapter.py)
class DatabaseAdapter(Protocol):
    def table(self, name: str) -> Any      # query builder
    def rpc(self, function_name: str, params: dict) -> Any  # stored procedures
```

**Never bypass RLS for user-facing requests.**

### Table Requirements

Every table in a domain must follow these rules:

| Requirement | Why |
|-------------|-----|
| UUID `id` primary key | Ref system translates these to `player_1`, `recipe_1`, etc. |
| `user_id` column (user-owned tables) | CRUD auto-scopes queries by authenticated user |
| FK fields reference UUID PKs | For ref↔UUID translation and FK enrichment |
| RLS policies enabled | All access goes through authenticated Supabase client |

Reference tables (shared data like players, ingredients) don't need `user_id` — they aren't auto-scoped.

### Smart Reads via RPCs

For data-heavy domains, READ steps can call stored procedures instead of simple table queries:

```python
# Domain middleware routes queries to RPCs
adapter.rpc("top_players_by_metric", {"metric": "xGI", "position": "MID", "limit": 20})
```

Design RPCs around common query patterns to keep result sets manageable.

---

## CRUD Layer

**Location:** `src/alfred/tools/crud.py`

The CRUD layer is domain-agnostic — it works with any table that follows the requirements above.

Key functions:
- `db_read(table, filters, limit)` — Query with ID translation
- `db_create(table, data)` — Insert with ID registration
- `db_update(table, filters, data)` — Update with translation
- `db_delete(table, filters)` — Delete with translation

### ID Translation (Automatic)

```python
# Input (from LLM):
db_delete("recipes", [{"field": "id", "op": "=", "value": "recipe_1"}])

# CRUD layer translates:
db_delete("recipes", [{"field": "id", "op": "=", "value": "abc123-uuid..."}])
```

### Filter Operators

`eq`, `neq`, `gt`, `gte`, `lt`, `lte`, `like`, `ilike`, `in`, `is`, `contains`, `overlaps`

### CRUD Middleware

Optional domain intelligence layer. Intercepts operations before they hit the database.

```python
class CRUDMiddleware:
    async def pre_read(self, params, user_id) -> ReadPreprocessResult
    async def pre_write(self, table, records) -> list[dict]
    def deduplicate_batch(self, table, records) -> list[dict]
```

Returned by `DomainConfig.get_crud_middleware()`. Common uses: result capping for large reference tables, smart ingredient matching, default sort orders.

---

## API Implementation

### Schema-Driven CRUD

All entity endpoints use shared schema system:

```python
# Endpoints follow pattern:
GET    /api/{entity_type}         # List all
GET    /api/{entity_type}/{id}    # Get one
POST   /api/{entity_type}         # Create
PUT    /api/{entity_type}/{id}    # Update
DELETE /api/{entity_type}/{id}    # Delete
```

### Chat Endpoint

```python
@router.post("/api/chat")
async def chat(request: ChatRequest):
    response, conversation = await run_alfred(
        user_message=request.message,
        user_id=user_id,  # From JWT
        conversation=request.conversation,
        ui_changes=request.ui_changes,
    )
    return ChatResponse(response=response, conversation=conversation)
```

### Auth Middleware

JWT validation in `src/alfred/web/app.py`:
- Extract token from `Authorization: Bearer <token>`
- Validate via Supabase
- Set user_id in request context

---

## Entity Definitions

Entities are defined by the domain via `EntityDefinition` dataclass:

```python
from alfred.domain.base import EntityDefinition

EntityDefinition(
    type_name="player",          # Refs: player_1, player_2 (2-6 chars)
    table="players",
    primary_field="web_name",    # Display label field (NOT the PK)
    fk_fields=["team_id"],       # For ref↔UUID translation
    complexity="high",           # Think node model routing hint
    label_fields=["web_name"],
    detail_tracking=True,        # Track summary vs full reads
    nested_relations=None,       # Child tables to auto-include
)
```

See `docs/architecture/domain-implementation-guide.md` for the full entity setup walkthrough.

---

## Subdomain Registry

Each subdomain declares which tables it can access:

```python
SUBDOMAIN_REGISTRY = {
    "transfers": {
        "tables": ["user_squad", "players", "teams", "fixtures"],
        "description": "Transfer planning. Find replacements, plan moves."
    },
}
```

A table can appear in multiple subdomains. This is how cross-cutting workflows access data across concerns.

---

## Testing Patterns

```python
@pytest.mark.asyncio
async def test_workflow():
    response, conv = await run_alfred(
        user_message="Show my inventory",
        user_id="test_user_123",
    )
    assert "inventory" in response.lower()

# Multi-turn test pattern
response1, conv = await run_alfred("Add eggs", user_id="test")
response2, conv = await run_alfred("Show inventory", user_id="test", conversation=conv)
```

---

## Key Files

| File | Purpose |
|------|---------|
| `src/alfred/web/app.py` | FastAPI application, auth middleware |
| `src/alfred/web/entity_routes.py` | CRUD endpoints |
| `src/alfred/db/adapter.py` | DatabaseAdapter protocol |
| `src/alfred/tools/crud.py` | CRUD with ID translation |
| `src/alfred/domain/base.py` | DomainConfig, EntityDefinition, CRUDMiddleware |
| `src/alfred/core/id_registry.py` | SessionIdRegistry — ref↔UUID translation |

---

## Commands

```bash
# Run server
alfred serve           # FastAPI on :8000

# Testing
pytest                 # All tests
pytest tests/test_graph.py  # Single file
pytest -k "test_name"  # By name

# Quality
ruff check src/        # Lint
ruff format src/       # Format
mypy src/              # Type check
```

---

## Domain-Specific Skills

For domain-specific backend details (tables, entities, middleware implementations):

| Domain | Skill File |
|--------|-----------|
| Kitchen | `skills/backend/kitchen.md` |

---

## Related Docs

- [docs/architecture/overview.md](../../docs/architecture/overview.md) — System architecture
- [docs/architecture/crud-and-database.md](../../docs/architecture/crud-and-database.md) — CRUD deep dive
- [docs/architecture/domain-implementation-guide.md](../../docs/architecture/domain-implementation-guide.md) — Building a new domain
- [docs/architecture/sessions-context-entities.md](../../docs/architecture/sessions-context-entities.md) — Entity lifecycle
