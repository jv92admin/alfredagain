# Alfred Domain Abstraction: Core Extraction Plan

## Goal
Extract Alfred's orchestration engine into `alfred-core` - a reusable library that both kitchen and future domains (FPL) can import and extend.

## Architecture Decisions

1. **Import Core approach**: `alfred-core` as shared library, domains import and extend
2. **Web layer domain-specific**: Each domain builds its own FastAPI routes around ChatEngine
3. **Local package first**: `pip install ../alfred-core` from sibling directory (no PyPI yet)

```
alfred-core/ (sibling directory)  alfred-kitchen/ (this repo)    alfred-fpl/ (future)
├── graph/ (workflow engine)      ├── pip install ../alfred-core ├── pip install ../alfred-core
├── core/ (id registry, modes)    ├── domain_config.py           ├── domain_config.py
├── context/ (3-layer system)     ├── web/ (FastAPI routes)      ├── web/ (FastAPI routes)
├── llm/ (client, routing)        ├── prompts/ (chef personas)   ├── prompts/ (FPL personas)
└── domain/base.py (protocol)     ├── frontend/ (React app)      ├── frontend/ (FPL dashboard)
                                  └── modes/ (cook, brainstorm)  └── modes/ (gameweek, etc)
```

---

## Current State Analysis

### Already Domain-Agnostic (→ alfred-core)
| Component | Location | Notes |
|-----------|----------|-------|
| LangGraph Workflow | `src/alfred/graph/workflow.py` | Node structure, routing, streaming |
| SessionIdRegistry | `src/alfred/core/id_registry.py` | Needs configurable type mappings |
| Mode System | `src/alfred/core/modes.py` | Quick/Plan/Create complexity |
| Context Architecture | `src/alfred/context/*.py` | Entity, Conversation, Reasoning |
| LLM Client | `src/alfred/llm/*.py` | Works with any Pydantic model |

### Mixed Files (Need Interface Extraction)
| File | Kitchen Content to Extract |
|------|---------------------------|
| `tools/schema.py` | `SUBDOMAIN_REGISTRY`, `FIELD_ENUMS`, `SEMANTIC_NOTES`, `FALLBACK_SCHEMAS` |
| `core/id_registry.py` | `_table_to_type()`, `_get_fk_fields()`, `_fk_field_to_type()`, `_fk_field_to_enrich_info()`, `_compute_entity_label()`, V7 recipe tracking |
| `graph/nodes/act.py` | `_subdomain_to_table()`, `_subdomain_to_entity_type()`, `_normalize_subdomain()`, `_infer_entity_type_from_artifact()` |
| `graph/state.py` | `RouterOutput.agent: Literal["pantry", "coach", "cellar"]` → should be `str`, `_create_default_router_output()` hardcodes "pantry" |
| `prompts/injection.py` | `_TABLE_FORMAT_PROTOCOLS` (40+ table rules) |
| `graph/nodes/reply.py` | `EMPTY_RESPONSES`, 7 kitchen-specific formatters |
| `graph/workflow.py` | `TYPE_TO_TABLE` (4 occurrences), @-mention resolution hardcoding |
| `memory/conversation.py` | `TABLE_TO_ENTITY_TYPE`, `_looks_like_recipe_content()`, `_summarize_recipe_content()` (note: `_looks_like_item_list()` is generic, stays in core) |
| `context/entity.py` | `RECIPE_DATA_LEGEND` constant |
| `modes/handoff.py` | `HandoffResult.recipe_content` field, `_HANDOFF_SYSTEM_PROMPTS` — consider `BaseHandoffResult` in core + `KitchenHandoffResult` in domain |
| `web/background_worker.py` | Mode routing (`if mode == "cook"`) — consumes `DomainConfig.bypass_modes` |

### Purely Kitchen-Specific (→ alfred-kitchen)
- `prompts/personas.py` (~1,069 lines) - Chef personas
- `prompts/examples.py` (~296 lines) - Kitchen CRUD examples
- `prompts/*.md` - think.md, cook.md, brainstorm.md
- `models/entities.py` - 11 kitchen entities
- `modes/cook.py`, `brainstorm.py` - Graph bypass modes
- `recipe_import/` - Entire module
- `onboarding/` - Cuisines, staples, cooking style
- `migrations/` - 16 kitchen tables
- `db/context.py` - V2 remnant with hardcoded kitchen context types (get_inventory, get_recipes, etc.)

---

## DomainConfig Protocol (Lives in alfred-core)

```python
# alfred_core/domain/base.py

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Callable

@dataclass
class EntityDefinition:
    """Single entity type configuration."""
    type_name: str            # "recipe", "inv", "player"
    table: str                # "recipes", "inventory", "players"
    primary_field: str        # Field for display label
    fk_fields: list[str]      # Foreign key columns
    complexity: str | None    # "high", "medium", None (for Think planning)
    # NEW (from code review):
    label_fields: list[str]   # For _compute_entity_label (e.g., ["name"] or ["date", "meal_type"])
    nested_relations: list[str] | None  # e.g., ["recipe_ingredients"] for recipes
    detail_tracking: bool     # V7-style tracking (summary vs full reads)

@dataclass
class SubdomainDefinition:
    """Logical grouping of related tables."""
    name: str                 # "recipes", "inventory", "transfers"
    primary_table: str
    related_tables: list[str]
    description: str          # For Think prompt guidance

class DomainConfig(ABC):
    """Protocol that domain implementations must satisfy."""

    # === Core Properties ===
    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def entities(self) -> dict[str, EntityDefinition]: ...

    @property
    @abstractmethod
    def subdomains(self) -> dict[str, SubdomainDefinition]: ...

    # Computed lookups (auto-derived from entities)
    @property
    def table_to_type(self) -> dict[str, str]: ...

    @property
    def type_to_table(self) -> dict[str, str]: ...

    # === Prompt/Persona Providers ===
    @abstractmethod
    def get_persona(self, subdomain: str, step_type: str) -> str: ...

    @abstractmethod
    def get_examples(self, subdomain: str, step_type: str) -> str: ...

    @abstractmethod
    def get_table_format(self, table: str) -> dict: ...

    @abstractmethod
    def get_empty_response(self, subdomain: str) -> str: ...

    # === NEW: Schema/FK Resolution (from id_registry analysis) ===
    @abstractmethod
    def get_fk_enrich_map(self) -> dict[str, tuple[str, str]]:
        """FK field → (target_table, name_column) for lazy enrichment."""
        ...

    @abstractmethod
    def get_field_enums(self) -> dict[str, dict[str, list[str]]]:
        """Categorical field values per subdomain (for Act prompts)."""
        ...

    @abstractmethod
    def get_semantic_notes(self) -> dict[str, str]:
        """Subdomain-specific clarifications for LLM."""
        ...

    @abstractmethod
    def get_fallback_schemas(self) -> dict[str, str]:
        """Hardcoded schema fallbacks per subdomain."""
        ...

    @abstractmethod
    def get_scope_config(self) -> dict[str, dict]:
        """SUBDOMAIN_SCOPE — cross-domain relationships."""
        ...

    # === NEW: Entity Processing (from id_registry analysis) ===
    @abstractmethod
    def infer_entity_type_from_artifact(self, artifact: dict) -> str:
        """Domain-specific artifact type inference."""
        ...

    @abstractmethod
    def compute_entity_label(self, record: dict, entity_type: str, ref: str) -> str:
        """Domain-specific label computation."""
        ...

    # === NEW: Reply Formatting ===
    @abstractmethod
    def get_subdomain_formatters(self) -> dict[str, Callable]:
        """Domain-specific reply formatters per subdomain."""
        ...

    # === NEW: Mode/Agent Registration ===
    @property
    @abstractmethod
    def bypass_modes(self) -> dict[str, type]:
        """Domain-specific graph-bypass mode handlers (cook, brainstorm, etc.).

        Consumed by: web/background_worker.py for mode routing.
        """
        ...

    @property
    @abstractmethod
    def default_agent(self) -> str:
        """Default agent name for single-agent mode (e.g., 'pantry', 'fpl_main').

        Used by: _create_default_router_output() in state.py.
        """
        ...

    @abstractmethod
    def get_handoff_result_model(self) -> type:
        """Return domain-specific HandoffResult Pydantic model.

        Base has: summary, action, action_detail.
        Kitchen adds: recipe_content.
        FPL might add: transfer_plan, squad_changes.
        """
        ...
```

---

## Package Structure After Extraction

```
alfred-core/                          # NEW: Sibling directory (pip install ../alfred-core)
├── pyproject.toml
├── src/alfred_core/
│   ├── __init__.py
│   ├── engine.py                    # ChatEngine - main entry point
│   ├── graph/
│   │   ├── workflow.py              # LangGraph workflow
│   │   ├── state.py                 # Base state definitions
│   │   └── nodes/
│   │       ├── understand.py        # Intent parsing
│   │       ├── think.py             # Planning (uses domain.subdomains)
│   │       ├── act.py               # Execution (uses domain.tools)
│   │       ├── reply.py             # Response synthesis
│   │       └── summarize.py         # Memory management
│   ├── core/
│   │   ├── id_registry.py           # SessionIdRegistry
│   │   └── modes.py                 # Mode system (Quick/Plan/Create)
│   ├── context/                     # 3-layer context system
│   │   ├── builders.py
│   │   ├── conversation.py
│   │   ├── entity.py
│   │   └── reasoning.py
│   ├── llm/
│   │   ├── client.py                # LLM wrapper
│   │   └── model_router.py
│   ├── tools/                       # Tool infrastructure
│   │   ├── base.py                  # Tool protocol, ToolRegistry
│   │   ├── crud.py                  # Generic CRUD tools
│   │   └── mcp.py                   # Future MCP adapter
│   ├── domain/
│   │   └── base.py                  # DomainConfig protocol
│   └── events.py                    # Streaming event types

alfredagain/                          # THIS REPO: alfred-kitchen
├── pyproject.toml                    # dependency: ../alfred-core
├── src/alfred/
│   ├── __init__.py
│   ├── domain/
│   │   └── kitchen/
│   │       ├── __init__.py           # KITCHEN_DOMAIN config + tool registration
│   │       ├── personas.py           # Chef personas
│   │       ├── examples.py           # Kitchen examples
│   │       └── formatters.py         # Table formatting
│   ├── tools/                        # Kitchen-specific tools
│   │   ├── recipe_import.py          # Import from URL
│   │   ├── normalize.py              # Ingredient normalization
│   │   └── semantic_search.py        # Recipe semantic search
│   ├── modes/
│   │   ├── cook.py                   # Kitchen-specific
│   │   └── brainstorm.py
│   ├── web/                          # FastAPI routes (domain-specific)
│   │   ├── app.py
│   │   ├── chat_routes.py
│   │   └── entity_routes.py
│   ├── onboarding/
│   └── models/
│       └── entities.py
├── frontend/                         # React app (kitchen UI)
├── prompts/                          # Kitchen-specific markdown
│   ├── think.md
│   ├── cook.md
│   └── brainstorm.md
└── migrations/                       # Kitchen database
```

---

## Migration Phases (Updated with Review Feedback)

**Total estimated time: 15-20 days** (50% buffer from original estimate)

### Phase 0: Pre-Work — DRY Up workflow.py (1-2 days)
**Goal**: Reduce entanglement surface area before extraction.

1. Extract shared logic between `run_alfred()` and `run_alfred_streaming()` into common function
2. Create `_resolve_mentions()` helper that can accept domain config
3. Consolidate 4× `TYPE_TO_TABLE` occurrences into single source
4. **Tests must pass** — no behavior change

### Phase 1: Define the Interface (2-3 days)
**Goal**: Create `DomainConfig` protocol without moving any code yet.

1. Create `src/alfred/domain/base.py` with full protocol (all ~15 methods identified in review)
2. Create `src/alfred/domain/kitchen/__init__.py` with `KITCHEN_DOMAIN` implementing protocol
3. Add `get_current_domain() -> DomainConfig` function
4. **No changes to existing code** - parallel structure

### Phase 2: Wire Up Domain Config (3-4 days)
**Goal**: Make existing code consume domain config instead of hardcoded mappings.

1. `core/id_registry.py`:
   - Add `domain: DomainConfig` param to `__init__`
   - Replace `_table_to_type()` with `domain.table_to_type[table]`
   - Replace `_get_fk_fields()` with `domain.entities[table].fk_fields`
   - Replace `_fk_field_to_enrich_info()` with `domain.get_fk_enrich_map()`
   - Replace `_compute_entity_label()` with `domain.compute_entity_label()`

2. `tools/schema.py`:
   - Replace `SUBDOMAIN_REGISTRY` with `domain.subdomains`
   - Replace `FIELD_ENUMS` with `domain.get_field_enums()`
   - Replace `SEMANTIC_NOTES` with `domain.get_semantic_notes()`
   - Keep old constants as deprecated aliases

3. `graph/nodes/act.py`:
   - Replace `_subdomain_to_table()` with domain lookup
   - Replace `_infer_entity_type_from_artifact()` with `domain.infer_entity_type_from_artifact()`

4. `graph/workflow.py`:
   - Replace `TYPE_TO_TABLE` with domain lookup
   - Make @-mention resolution use domain config

5. `memory/conversation.py`:
   - Replace `TABLE_TO_ENTITY_TYPE` with domain lookup
   - Replace `_looks_like_recipe_content()` with domain-aware check

6. `context/entity.py`:
   - Replace `RECIPE_DATA_LEGEND` with domain config

### Phase 2.5: Agent Protocol (1-2 days)
**Goal**: Define multi-agent extension point (lightweight, ~100 lines).

1. Create `src/alfred/agents/base.py`:
   - `AgentProtocol` ABC
   - `AgentRouter` ABC
   - `MultiAgentOrchestrator` class

2. Formalize bypass modes as agents:
   - Add `agents` property to `DomainConfig`
   - Add `router` property (optional, None = single-agent)
   - Cook/Brainstorm modes implement `AgentProtocol`

3. Keep current single-agent flow as default

### Phase 3: Extract Personas & Formatters (3-4 days)
**Goal**: Move kitchen-specific content to domain module.

1. Create `domain/kitchen/personas.py`:
   - Move `SUBDOMAIN_INTRO`, `SUBDOMAIN_PERSONAS`, `SUBDOMAIN_SCOPE`
   - Implement all persona/example methods

2. Create `domain/kitchen/formatters.py`:
   - Move `_TABLE_FORMAT_PROTOCOLS` from `prompts/injection.py`
   - Move `EMPTY_RESPONSES` and 7 formatters from `graph/nodes/reply.py`
   - Implement `get_table_format()`, `get_empty_response()`, `get_subdomain_formatters()`

3. Create `domain/kitchen/schema.py`:
   - Move `FIELD_ENUMS`, `SEMANTIC_NOTES`, `FALLBACK_SCHEMAS`

4. Update consumers to use domain methods

5. **Prompt management**:
   - `prompts/act/base.md`, `prompts/act/crud.md` → stay in core (domain-agnostic)
   - `prompts/think.md`, `prompts/cook.md`, `prompts/brainstorm.md` → domain-specific
   - Add `get_prompt_path(prompt_name)` to DomainConfig

### Phase 4: Extract to Separate Package (3-4 days)
**Goal**: Create `alfred-core` package that can be pip-installed.

1. Create `alfred-core/` directory structure
2. Copy domain-agnostic code:
   - `graph/workflow.py`, `graph/state.py`, `graph/nodes/`
   - `core/id_registry.py`, `core/modes.py`
   - `context/*.py`
   - `llm/*.py`
   - `tools/base.py`, `tools/crud.py` (generic CRUD)
   - `agents/base.py`
   - `domain/base.py`
3. **Create DatabaseAdapter protocol** (`db/base.py`)
4. Create `SupabaseAdapter` in alfred-kitchen
5. Update imports to `alfred_core.*`
6. Create `pyproject.toml` for alfred-core
7. Update this repo's `pyproject.toml` to depend on alfred-core

### Phase 5: Validate & Document (2-3 days)
1. Run full test suite (core + kitchen)
2. Manual test all workflows
3. Create `docs/architecture/domain-config.md`
4. Create `docs/guides/adding-a-domain.md`
5. Document DatabaseAdapter and AgentProtocol

---

## Key Files to Modify (Phases 0-3)

| File | Changes Required |
|------|------------------|
| `graph/workflow.py` | DRY up run_alfred/run_alfred_streaming, extract @-mention resolution, consolidate TYPE_TO_TABLE |
| `graph/state.py` | Change `RouterOutput.agent` from `Literal["pantry", "coach", "cellar"]` to `str`, update `_create_default_router_output()` to use `domain.default_agent` |
| `core/id_registry.py` | Inject domain config, replace 5 hardcoded methods, remove V7 recipe-specific tracking |
| `tools/schema.py` | Replace SUBDOMAIN_REGISTRY, FIELD_ENUMS, SEMANTIC_NOTES, FALLBACK_SCHEMAS |
| `graph/nodes/act.py` | Replace 4 subdomain/entity mapping functions |
| `prompts/injection.py` | Replace _TABLE_FORMAT_PROTOCOLS with domain dispatch |
| `graph/nodes/reply.py` | Replace EMPTY_RESPONSES + 7 formatters with domain dispatch |
| `memory/conversation.py` | Replace TABLE_TO_ENTITY_TYPE, _looks_like_recipe_content |
| `context/entity.py` | Replace RECIPE_DATA_LEGEND |
| `modes/handoff.py` | Move to domain-specific |

## New Files to Create

| File | Purpose |
|------|---------|
| `src/alfred/domain/base.py` | DomainConfig protocol (~15 methods) |
| `src/alfred/domain/kitchen/__init__.py` | KITCHEN_DOMAIN implementation |
| `src/alfred/domain/kitchen/personas.py` | Chef personas, examples |
| `src/alfred/domain/kitchen/formatters.py` | Table formatting, empty responses, subdomain formatters |
| `src/alfred/domain/kitchen/schema.py` | FIELD_ENUMS, SEMANTIC_NOTES, FALLBACK_SCHEMAS |
| `src/alfred/agents/base.py` | AgentProtocol, AgentRouter, MultiAgentOrchestrator |
| `src/alfred/agents/cook.py` | CookAgent (wrap existing cook mode) |
| `src/alfred/agents/brainstorm.py` | BrainstormAgent (wrap existing brainstorm mode) |
| `alfred-core/src/alfred_core/db/base.py` | DatabaseAdapter protocol (Phase 4) |
| `src/alfred/db/supabase_adapter.py` | SupabaseAdapter implementation (Phase 4) |

---

## Testing Strategy

### StubDomainConfig (for Core Tests)

```python
# alfred-core/tests/fixtures/stub_domain.py

class StubDomainConfig(DomainConfig):
    """Minimal domain for testing core in isolation."""
    name = "stub"
    entities = {
        "items": EntityDefinition(type_name="item", table="items", ...),
        "child_items": EntityDefinition(type_name="child", fk_fields=["item_id"], ...),
    }
    subdomains = {
        "items": SubdomainDefinition(name="items", primary_table="items", ...),
    }
    def get_persona(self, subdomain, step_type): return "Test persona"
    def get_examples(self, subdomain, step_type): return "Test example"
```

### Test Matrix

| Package | Test Type | Domain Config | Database |
|---------|-----------|---------------|----------|
| alfred-core | Unit | StubDomainConfig | Mock |
| alfred-core | Integration | StubDomainConfig | Test SQLite |
| alfred-kitchen | Unit | KITCHEN_DOMAIN | Mock |
| alfred-kitchen | Integration | KITCHEN_DOMAIN | Test Postgres |

### Test Files to Create

```
alfred-core/tests/
├── conftest.py              # StubDomainConfig fixture
├── test_workflow.py         # Graph transitions
├── test_id_registry.py      # Ref translation
├── test_context.py          # Context builders
├── test_crud.py             # Generic CRUD
└── fixtures/stub_domain.py

alfred-kitchen/tests/
├── conftest.py              # KITCHEN_DOMAIN, test DB
├── test_integration.py      # Full workflow
├── test_personas.py         # Kitchen personas
├── test_formatters.py       # Table formatting
└── test_tools.py            # recipe_import, normalize
```

---

## Verification Plan

1. **After Phase 1**: All existing tests pass (no behavior change)
2. **After Phase 2**:
   - `pytest` passes
   - Entity refs work (recipe_1, inv_2)
   - Subdomain routing works in Act node
3. **After Phase 3**:
   - Personas appear in prompt logs
   - Table formatting matches current behavior
4. **After Phase 4**:
   - `pip install -e ./alfred-core`
   - `pip install -e .` (kitchen)
   - Core tests pass with StubDomainConfig
   - Kitchen tests pass with KITCHEN_DOMAIN
   - Full E2E workflow test

---

## Risk Mitigation

- **Parallel structure first**: Build new without touching old
- **Deprecation aliases**: Old constants stay as deprecated wrappers
- **Phase gates**: Tests must pass before next phase
- **Rollback path**: Can revert to hardcoded if issues arise

---

## Repository Strategy

**Approach: Work in place, then extract**

1. **Phases 1-3**: Work in THIS repo to create abstraction (no breaking changes)
2. **Phase 4**: Create NEW repo `alfred-core`, copy out orchestration code
3. **This repo continues** as `alfred-kitchen`, adds `alfred-core` as dependency

Why not fork?
- Forking creates two full copies; we want one lean core + one domain
- Git history for core is less important (it's extracted infrastructure)
- Kitchen keeps its full history and continues working

---

## Core ↔ Frontend API Surface

### What Core Provides (Outputs)

```python
# Event types for streaming
@dataclass
class ChunkEvent:
    content: str

@dataclass
class ProgressEvent:
    step_index: int
    step_type: str        # "read", "write", "analyze", "generate"
    subdomain: str        # Domain-specific (e.g., "recipes", "players")
    status: str           # "started", "complete", "error"

@dataclass
class HandoffEvent:
    summary: str
    action: str           # Domain-specific (e.g., "offer_cook_mode")
    action_detail: str

@dataclass
class EntityContextEvent:
    entities: dict[str, EntityInfo]  # ref -> {label, type, action}

@dataclass
class JobEvent:
    job_id: str
    status: str           # "started", "complete", "error"
```

### What Core Needs (Inputs)

```python
@dataclass
class ChatRequest:
    message: str
    mode: str                        # "quick", "plan", or domain-specific
    ui_changes: list[UIChange]       # User edits outside chat
    mode_init: dict | None           # Mode-specific context

@dataclass
class UIChange:
    action: str           # "created:user", "updated:user", "deleted:user"
    entity_type: str      # Domain-specific (e.g., "recipe", "player")
    id: str               # Entity UUID
    label: str            # Display name
    data: dict | None     # Entity data for creates/updates
```

### What's Domain-Specific (NOT in Core)

| Feature | Kitchen Example | FPL Example |
|---------|-----------------|-------------|
| @mention types | recipes, inventory, tasks | players, teams, fixtures |
| UI change types | recipe, meal_plan | transfer, squad |
| Handoff actions | offer_cook_mode | offer_gameweek_view |
| Mode implementations | cook.py, brainstorm.py | gameweek.py, transfer.py |
| Step subdomains | recipes, inventory | players, transfers |
| Domain-specific tools | recipe_import, normalize | fpl_sync, fixture_fetch |

---

## Tool Architecture

### Tool Protocol (in Core)

```python
# alfred_core/tools/base.py

class Tool(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def description(self) -> str: ...  # For LLM understanding

    @property
    @abstractmethod
    def parameters(self) -> dict: ...  # JSON Schema

    @abstractmethod
    async def execute(self, **kwargs) -> ToolResult: ...

class ToolRegistry:
    def register(self, tool: Tool): ...
    def get_tools_for_step(self, step_type: str) -> list[Tool]: ...
    def get_tool(self, name: str) -> Tool | None: ...
```

### CRUD Tools (Generic in Core)

```python
# alfred_core/tools/crud.py

class CRUDTools(Tool):
    """Generic database CRUD - table-agnostic."""

    async def db_read(self, table: str, filters: list[dict]) -> list[dict]: ...
    async def db_create(self, table: str, payload: dict) -> dict: ...
    async def db_update(self, table: str, id: str, payload: dict) -> dict: ...
    async def db_delete(self, table: str, id: str) -> dict: ...
```

**CRUD stays generic** because:
- Every domain needs read/write
- Table names come from `DomainConfig.entities`
- Validation/schema comes from domain

### Domain Tool Registration

```python
# alfred-kitchen/domain/kitchen/__init__.py

class KitchenConfig(DomainConfig):
    @property
    def tools(self) -> ToolRegistry:
        registry = ToolRegistry()
        registry.register(CRUDTools())              # Generic from core
        registry.register(RecipeImportTool())       # Kitchen-specific
        registry.register(IngredientNormalizeTool()) # Kitchen-specific
        return registry
```

### Future MCP Support

```python
# Extension point for MCP tools
from alfred_core.tools import MCPToolAdapter

registry.register(MCPToolAdapter(
    server="recipe-scraper-mcp",
    tools=["scrape_recipe", "parse_ingredients"]
))
```

### Tool Layer Summary

| Component | Location | Notes |
|-----------|----------|-------|
| Tool protocol | alfred-core | `Tool` ABC, `ToolRegistry` |
| CRUD tools | alfred-core | Generic `db_read/create/update/delete` |
| Domain tools | alfred-kitchen | `recipe_import`, `normalize` |
| MCP adapter | alfred-core | Future extension point |
| Tool registration | DomainConfig | `tools` property returns registry |

---

## Database Adapter (Gap Identified in Review)

The plan was missing database abstraction. Currently `db/client.py` is Supabase-specific.

### DatabaseAdapter Protocol (in Core)

```python
# alfred_core/db/base.py

class DatabaseAdapter(ABC):
    """Abstract database interface for domain-agnostic CRUD."""

    @abstractmethod
    async def read(self, table: str, filters: list[dict], limit: int | None = None) -> list[dict]: ...

    @abstractmethod
    async def create(self, table: str, data: dict | list[dict]) -> list[dict]: ...

    @abstractmethod
    async def update(self, table: str, filters: list[dict], data: dict) -> list[dict]: ...

    @abstractmethod
    async def delete(self, table: str, filters: list[dict]) -> list[dict]: ...

    @abstractmethod
    async def get_schema(self, table: str) -> dict: ...

    @abstractmethod
    async def semantic_search(self, table: str, query: str, limit: int) -> list[dict]: ...
```

### Implementations

| Adapter | Location | Use Case |
|---------|----------|----------|
| `SupabaseAdapter` | alfred-kitchen | Production (current) |
| `SqliteAdapter` | alfred-core/tests | Core unit tests |
| `PostgresAdapter` | alfred-fpl (future) | If FPL uses raw Postgres |

This is a **Phase 4 deliverable** — not blocking Phase 1-3.

---

## Multi-Agent Coordination (Gap Identified in Review)

The codebase has remnants of multi-agent design (RouterOutput has `agent: Literal["pantry", "coach", "cellar"]`). Bypass modes (Cook, Brainstorm) are effectively agents.

### Agent Protocol (in Core)

```python
# alfred_core/agents/base.py

class AgentProtocol(ABC):
    """A specialized agent within a domain.

    Agents can be either:
    1. Graph-based (full pipeline): Uses LangGraph, returns final state
       Example: PipelineAgent.process() -> await graph.ainvoke(state)

    2. Standalone/streaming (bypass mode): Single LLM call, yields chunks
       Example: CookAgent.process() -> async for chunk in run_session(state): yield chunk

    The bypass_modes property on DomainConfig handles the routing distinction.
    """

    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def capabilities(self) -> list[str]: ...

    @abstractmethod
    async def process(self, state: AgentState) -> AgentState | AsyncIterator[StreamEvent]:
        """Execute the agent. Returns state (graph) or yields events (streaming)."""
        ...

class AgentRouter(ABC):
    """Routes requests to the appropriate agent."""

    @abstractmethod
    async def route(self, message: str, context: dict) -> str: ...

class MultiAgentOrchestrator:
    """Coordinates multiple agents within a domain."""

    def __init__(self, agents: list[AgentProtocol], router: AgentRouter):
        self.agents = {a.name: a for a in agents}
        self.router = router

    async def process(self, state: AgentState) -> AgentState:
        agent_name = await self.router.route(state["user_message"], state["context"])
        return await self.agents[agent_name].process(state)
```

### How Bypass Modes Become Agents

Current Cook/Brainstorm modes should be formalized as agents:

```python
# alfred-kitchen/agents/cook.py
class CookAgent(AgentProtocol):
    name = "cook"
    capabilities = ["step-by-step cooking guidance", "substitution advice"]

    async def process(self, state: AgentState) -> AgentState:
        # Current cook mode logic
        ...

# alfred-kitchen/domain/kitchen/__init__.py
class KitchenConfig(DomainConfig):
    @property
    def agents(self) -> list[AgentProtocol]:
        return [CookAgent(), BrainstormAgent()]

    @property
    def router(self) -> AgentRouter | None:
        return None  # Single-agent mode (default)
```

This is **Phase 2.5** — lightweight extension point (~100 lines of protocol code).

### Interface Boundary Diagram

```
┌────────────────────────────────────────────────────────────────┐
│                        alfred-core                              │
│  ┌────────────────────────────────────────────────────────────┐│
│  │ ChatEngine                                                  ││
│  │  process_message(request, domain_config) -> Response        ││
│  │  stream_response(request, domain_config) -> Iterator[Event] ││
│  └────────────────────────────────────────────────────────────┘│
│  ┌────────────────────────────────────────────────────────────┐│
│  │ DomainConfig Protocol                                       ││
│  │  entities, subdomains                                       ││
│  │  get_persona(), get_examples(), get_table_format()          ││
│  │  get_handoff_actions() <- NEW                               ││
│  │  get_mode_handler(mode) <- NEW                              ││
│  └────────────────────────────────────────────────────────────┘│
└────────────────────────────────────────────────────────────────┘
                              ↑
                   domain_config injection
                              ↑
┌────────────────────────────────────────────────────────────────┐
│ alfred-kitchen                                                  │
│  KitchenConfig implements DomainConfig                          │
│  - entities: {recipes, inventory, meal_plans, ...}              │
│  - modes: {cook: CookHandler, brainstorm: BrainstormHandler}    │
│  - handoffs: {offer_cook_mode, offer_brainstorm}                │
└────────────────────────────────────────────────────────────────┘
                              ↑
                      FastAPI routes
                              ↑
┌────────────────────────────────────────────────────────────────┐
│ Frontend (current React app)                                    │
│  - ChatView: renders chunks, progress, handoffs                 │
│  - EntityAutocomplete: @mentions from entity context            │
│  - UIChangeTracker: sends user edits to chat                    │
└────────────────────────────────────────────────────────────────┘
```

### Frontend Stays in This Repo

The React frontend (`frontend/`) stays in alfred-kitchen because:
1. It's kitchen-specific (recipe cards, meal plan views, etc.)
2. FPL would have completely different UI components
3. Only the API contracts need to be consistent

**What frontend needs from any alfred-core domain:**
- Streaming events (same schema)
- Entity context (same structure, different entity types)
- Job recovery (same pattern)

---

## Plan Assessment Summary

After code review validation:

| Dimension | Score | Notes |
|-----------|-------|-------|
| Boundary identification | 9/10 | Core analysis spot-on, added missed entanglements |
| Protocol design | 9/10 | Expanded from ~6 to ~15 methods based on actual code |
| Phasing strategy | 9/10 | Added Phase 0 (DRY) and Phase 2.5 (agents) |
| Multi-agent readiness | 8/10 | Added AgentProtocol as lightweight extension |
| Database abstraction | 8/10 | Added DatabaseAdapter for Phase 4 |
| Timeline realism | 8/10 | Increased from ~10 days to 15-20 days |
| Risk mitigation | 8/10 | Deprecation aliases + rollback + phase gates |

**Conclusion**: The plan is ready for implementation. The codebase has matured enough that domain-agnostic patterns are clear. Extract now before adding FPL.
