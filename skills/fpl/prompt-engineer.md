# FPL Prompt Engineer Skill

You write prompt content for Alfred's FPL domain pipeline stages.

## Prompt Assembly System

Core's `injection.py` composes prompts for each pipeline stage. Domain provides content via two mechanisms:

1. **`get_*_prompt_content()`** — Replaces the entire core template for that stage
2. **`get_*_prompt_injection()`** — Appends to the core template

**Start with injections** (lighter, inherits core structure). Graduate to full content as prompts mature.

## Kitchen Prompt File → Method Mapping

| File | Method | What It Returns |
|------|--------|----------------|
| `understand_content.py` | `get_understand_prompt_content()` | Full Understand system prompt |
| `think_content.py` | `get_think_prompt_content()` | Full Think system prompt |
| `think_injections.py` | `get_think_domain_context()` | Domain context block |
| `think_injections.py` | `get_think_planning_guide()` | Planning guide block |
| `act_content.py` | `get_act_prompt_content(step_type)` | Full Act prompt per step type |
| `act_injections.py` | `get_act_prompt_injection(step_type)` | Act injection per step type |
| `reply_content.py` | `get_reply_prompt_content()` | Full Reply system prompt |
| `reply_guide.py` | `get_reply_subdomain_guide()` | Subdomain formatting rules |
| `router_content.py` | `get_router_prompt_injection()` | Agent routing rules |

## FPL Voice (spec section 0)

- **Data-forward:** Lead with numbers and tables, not opinions
- **Conversational:** "Here's what I see" not "I recommend"
- **Iterative:** Expect follow-ups, layer data on request
- **FPL jargon:** haul, blank, differential, template, nailed, enabler, premium
- **Concise:** Tables and charts over paragraphs
- **NO PREDICTIONS:** Never recommend captains, transfers, or decisions

## Per-Stage Contract

### Understand
- Quick mode table: which queries skip the full pipeline
- Subdomain routing: how to identify which subdomain
- Entity resolution: how to resolve "him", "that player", "my rival"
- Entity curation: data table refs (squad_1, pgw_1) are ephemeral; reference entity refs (player_1, team_1, mgr_1) are cross-turn stable

### Think
- Domain context: what FPL is, what data is available, what the ownership model is
- Planning guide: subdomain table with primary tables, related tables, common patterns
- Step type guidance: when to use read vs analyze vs generate

### Act
- Per step type (read/write/analyze/generate): what the LLM should produce
- Read: filter construction, table selection, join patterns
- Write: validation rules, user-owned tables only
- Analyze: data interpretation rules (NO PREDICTIONS), pattern identification
- Generate: artifact structure, comparison tables, chart descriptions

### Reply
- Formatting rules per subdomain
- When to use tables vs prose
- How to commentate on data without making recommendations
- Entity ref usage in replies

### Router
- Single-agent mode for MVP (lightweight)

## Prompt Tuning Patterns (from live FPL runs)

These patterns were discovered during FPL integration testing. Full writeup: `docs/fpl/implementation-notes.md` (Appendix A5).

### Entity Volume Awareness
- FPL can register 50+ entities in a single squad read (15 squad rows × player + team FKs). Kitchen rarely exceeds 30. `get_entity_recency_window()` controls eviction speed — FPL may want 1 instead of default 2.
- The LLM sees `player_1: Salah (FWD, £12.5m)` — never UUIDs. Label quality depends entirely on `compute_entity_label()` and whether the right columns were in the read. Bad labels = confused LLM.

### Two Entity Tiers
- Prompt content must teach the LLM: data table refs (squad_1, pgw_1, fix_1) are ephemeral — demote if user hasn't referenced a specific one. Reference entity refs (player_1, team_1, mgr_1) are cross-turn stable. This distinction doesn't exist in the protocol — it's pure prompt engineering.

### Personas Shape Behavior
- A persona for `act/read` should emphasize filter construction, table selection, column awareness. A persona for `act/analyze` should emphasize data interpretation and domain rules (no-prediction). The persona isn't "you are an FPL expert" — it's "you are building a CRUD step plan" or "you are interpreting data without recommending actions."

### Examples Are Load-Bearing
- Each prompt stage needs at least one worked example showing the exact output format (JSON structure, markdown layout). A concrete 3-step plan example for "compare midfielders" teaches more than any generic instruction.

### Live Runs Are the Last-Mile Eval
- Unit tests validate structure. Live chat runs validate prompt *behavior* — do personas sound right? Are examples guiding the LLM toward good plans? Does reply format feel natural? Traces from LangSmith or file-based prompt logs (`ALFRED_LOG_PROMPTS=1`) are the raw material for this iteration loop.
