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
