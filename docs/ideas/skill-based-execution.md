# Skill-Based Execution Architecture

> Alfred's pipeline is a sequence of LLM calls, each with a different I/O
> pattern, each with different tools and context loaded. This document describes
> the four execution patterns that Think plans and Act dispatches, the Reply
> synthesis stage, how skills extend the patterns, and what happens when the
> skill vocabulary grows.

---

## 1. Execution Patterns and Reply

Alfred's pipeline decomposes any user request into a chain of **planned steps**
followed by a **synthesis stage**. Think plans the steps; Act executes them;
Reply synthesizes the outcome.

### The Four Execution Patterns

Think plans steps. Each step follows one of four execution patterns:

| Pattern | What it does | Input → Output | Side effects |
|---------|-------------|----------------|--------------|
| **Read** | Pull data in | Query → external data | None |
| **Analyze** | Reason over what you have | Prior step data → insights | None |
| **Generate** | Produce an artifact | Template + context → structured content | None |
| **Write** | Push data out | Data → persisted state | **Yes** |

These map directly to `step_type: Literal["read", "analyze", "generate", "write"]`
in `ThinkStep`. Think decides which patterns a request needs and in what order.
Act dispatches each step according to its pattern — loading pattern-specific
tools, prompts, and context.

### Reply: The Synthesis Stage

After all planned steps complete, Reply runs. It is a separate graph node, not
a step that Think plans or Act dispatches. Reply has access to everything — all
step results, conversation history, entity context — and synthesizes the full
reasoning chain into a user-facing response.

Reply is architecturally similar to Analyze in mechanic (LLM call with context
→ text output) but fundamentally different in role: Analyze reasons over one
step's data within the plan; Reply processes the *entire* step chain after
execution is complete. It always runs. It is not optional, not controllable by
Think, and not part of the skill vocabulary.

### The Data Flow

```
Think plans: Read → Analyze → Generate → Write
Act executes each step
Reply synthesizes the outcome → user sees this
```

Not every request uses all four patterns. "Show my squad" is Read → Reply.
"Compare Haaland and Watkins" is Read → Analyze → Reply. "Build a transfer
plan and save it" is Read → Analyze → Generate → Write → Reply. Think decides
which of the four patterns a request needs; Reply always follows.

### Read

Pull data from any source. The LLM constructs the query; a tool fetches the
result. Today the only source is Supabase (`db_read`). But a Read step could
query a vector store, search Google Drive, hit a REST API, or scrape a web
page — same pattern, different tool.

| Property | Value |
|----------|-------|
| Tools | Source-specific (`db_read`, `vector_search`, `gdrive_search`, ...) |
| Context | Source schema or metadata |
| Model tier | Low — query construction is mechanical |
| Result | The tool's output (rows, documents, search hits) |

### Analyze

Reason over data already in context. The LLM's job is thinking — comparison,
recommendation, pattern detection, scoring. Analyze does not reach out to
external sources. It works with what prior steps have produced.

| Property | Value |
|----------|-------|
| Tools | Internal only (calculators, stat functions) or none |
| Context | Prior step results + user profile + domain guidance |
| Model tier | High — reasoning quality matters here |
| Result | The LLM's output (insights, comparisons, recommendations) |

### Generate

Produce a structured artifact. Format, assemble, fill a template. Generate
follows structure — a meal plan, a transfer shortlist, a formatted report.
It does not need to be the smartest model; it needs to follow the schema.

| Property | Value |
|----------|-------|
| Tools | None (structured output) |
| Context | Source schema + artifacts + profile + guidance |
| Model tier | Medium — structure adherence over deep reasoning |
| Result | The LLM's output (structured content, artifacts) |

### Write

Push data to any destination. The world is different after this step. Today
the destinations are database tables (`db_create`, `db_update`, `db_delete`).
But a Write step could edit a Google Doc, add items to an Instacart cart,
create a Linear ticket, or post a Slack message — same pattern, different tool.

| Property | Value |
|----------|-------|
| Tools | Destination-specific (`db_create`, `instacart_add_to_cart`, `linear_create_issue`, ...) |
| Context | Schema + generated artifacts + confirmation state |
| Model tier | Low — execution is mechanical |
| Result | The tool's output (confirmation, created record) |

---

## 2. From Patterns to Skills

Each of the four execution patterns defines *how* a step runs — tools vs. text
output, what context loads, how results are stored. A **skill** is a specific
instance of a pattern with concrete tools, prompt, and context.

`step_type: "read"` is a pattern. `db_read`, `rag_search`, and `drive_search`
are three different skills that all follow the Read pattern.

| Component | Comes from the pattern | Comes from the skill |
|-----------|----------------------|---------------------|
| Result handling (tool output vs LLM output) | ✓ | |
| Broad context categories (schema? profile? artifacts?) | ✓ | |
| Specific tools available | | ✓ |
| System prompt / instructions | | ✓ |
| Specific context details (which schema, which metadata) | | ✓ |
| Model tier | | ✓ |
| Domain-specific examples | | ✓ |

### The ThinkStep Contract

Current:

```python
class ThinkStep(BaseModel):
    description: str
    step_type: Literal["read", "analyze", "generate", "write"]
    subdomain: str
    group: int = 0
```

With explicit skill selection:

```python
class ThinkStep(BaseModel):
    description: str
    step_type: Literal["read", "analyze", "generate", "write"]  # Pattern
    skill: str | None = None  # Specific skill (defaults to step_type)
    subdomain: str
    group: int = 0
```

`step_type` stays — it controls the execution pattern (result handling, broad
context). `skill` refines it — which tools, which prompt, which specific
context. When `skill` is `None`, it defaults to the step_type's built-in
behavior. All existing plans work unchanged.

### How Act Dispatches

Act already resolves `step_type` at runtime to determine what to load:

```python
# Today: step_type drives everything
system_prompt = _get_system_prompt(step_type)            # read.md, analyze.md, ...
tools = TOOLS_BY_TYPE[step_type]                         # db_read, db_create, ...
schema = get_schema(subdomain) if step_type in (...) else None
```

With skills, the dispatch becomes:

```python
# Tomorrow: skill refines the pattern
skill_def = resolve_skill(step_type, skill_name)         # Lookup from registry
system_prompt = skill_def.system_prompt                   # Skill-specific instructions
tools = skill_def.tools                                   # Skill-specific tools
schema = load_context(skill_def)                          # Skill-specific context
```

The Act loop itself — call LLM, dispatch tool, collect result, check if done —
does not change.

---

## 3. The Skill Registry

### Skill Template

A skill template defines everything Act needs to execute a step of that type:

```python
@dataclass
class SkillTemplate:
    name: str                     # "db_read", "rag_search", "compare", ...
    pattern: str                  # "read", "analyze", "generate", "write"

    # Prompt
    system_prompt: str            # Markdown instructions for this skill
    tools: list[str]              # Available tool names (empty = text-only)
    response_model: type          # Pydantic output schema

    # Context policy
    requires_schema: bool         # Load source schema / metadata?
    requires_profile: bool        # Load user profile?
    requires_artifacts: bool      # Load prior generated content?
    requires_prior_results: bool  # Load results from earlier steps?
    custom_context: list[str]     # Additional named context loaders

    # Execution
    model_tier: str               # "low", "medium", "high"
    max_tool_calls: int           # Tool loop budget (0 = single output)
    timeout_seconds: int          # Hard ceiling for external calls
```

### Core Skills (Ship With Alfred)

| Skill | Pattern | Tools | Description |
|-------|---------|-------|-------------|
| `db_read` | read | `db_read` | Query Supabase/Postgres tables |
| `db_write` | write | `db_create`, `db_update`, `db_delete` | Mutate database records |
| `analyze` | analyze | — | Reason over data from prior steps |
| `generate` | generate | — | Produce structured content |

These are the defaults when `skill` is `None`. A domain that registers no
custom skills works exactly as Alfred works today.

### Domain Skills: Read Pattern

Any source of data is a Read skill:

| Skill | Pattern | Tools | Description |
|-------|---------|-------|-------------|
| `rag_search` | read | `vector_search`, `chunk_retrieve` | Semantic search over embeddings (Pinecone, pgvector) |
| `drive_search` | read | `gdrive_search`, `gdrive_read` | Find and read Google Drive files via MCP |
| `sheet_read` | read | `gsheets_query` | Query Google Sheets via MCP |
| `email_search` | read | `gmail_search`, `gmail_read` | Search email via MCP |
| `web_search` | read | `web_search`, `fetch_url` | Search the internet and extract content |
| `scrape_page` | read | `browser_navigate`, `browser_snapshot` | Navigate and extract from dynamic pages |
| `query_api` | read | `http_get`, `http_post` | Call an external REST/GraphQL API |
| `notion_query` | read | `notion_search`, `notion_read_page` | Query Notion knowledge base via MCP |
| `slack_search` | read | `slack_search_messages`, `slack_read_thread` | Search Slack conversations via MCP |
| `github_search` | read | `github_search_repos`, `github_read_file` | Search code and issues via MCP |

They all follow the same execution pattern: LLM constructs a query, tool
fetches data, result is the tool's output. They differ in tools, prompts,
and context.

### Domain Skills: Write Pattern

Any destination that accepts mutations is a Write skill:

| Skill | Pattern | Tools | Description |
|-------|---------|-------|-------------|
| `order_groceries` | write | `instacart_search`, `instacart_add_to_cart`, `instacart_checkout` | Build and submit a grocery order |
| `send_notification` | write | `email_send`, `sms_send`, `push_notify` | Notify through any channel |
| `book_reservation` | write | `opentable_search`, `opentable_reserve` | Find and book restaurant reservations |
| `create_calendar_event` | write | `gcal_create`, `gcal_check_availability` | Schedule events with conflict detection |
| `create_issue` | write | `linear_create_issue`, `linear_update_status` | Project management via MCP |
| `post_message` | write | `slack_post_message` | Post to Slack via MCP |
| `place_trade` | write | `broker_quote`, `broker_submit_order` | Execute financial trades |
| `control_home` | write | `ha_turn_on`, `ha_set_temperature` | Smart home control via MCP |
| `edit_document` | write | `gdoc_edit`, `notion_update_page` | Edit documents in external systems |

### Domain Skills: Analyze Pattern

Specialized reasoning over specific data shapes:

| Skill | Pattern | Tools | Description |
|-------|---------|-------|-------------|
| `compare` | analyze | — | Side-by-side entity comparison with stat formatting |
| `recommend` | analyze | — | Recommendation with reasoning and constraints |
| `simulate` | analyze | — | "What if" scenario modeling |
| `diagnose` | analyze | — | Root cause analysis over error logs or metrics |
| `score` | analyze | `calculator` | Quantitative scoring with formula evaluation |
| `summarize` | analyze | — | Compress large data into executive summary |

### Domain Skills: Generate Pattern

Specialized content production:

| Skill | Pattern | Tools | Description |
|-------|---------|-------|-------------|
| `draft_report` | generate | — | Produce a formatted multi-section report |
| `plan_meals` | generate | — | Multi-day meal plan with variety balancing |
| `build_transfer_plan` | generate | — | Transfer strategy with budget and position constraints |
| `compose_email` | generate | — | Draft an email from context and intent |
| `build_chart_spec` | generate | — | Produce a chart/visualization specification |

### Composite Skills

Some skills span multiple patterns. A composite skill is a mini-pipeline
within a single Act step — it may read, reason, and produce output:

| Skill | Patterns | Tools | Description |
|-------|----------|-------|-------------|
| `research` | read + analyze | `web_search`, `fetch_url`, `db_read` | Multi-source research: search, cross-reference, synthesize |
| `price_compare` | read + analyze | `instacart_search`, `amazon_search`, `web_search` | Compare prices across sources |
| `meal_to_cart` | read + write | `db_read`, `instacart_search`, `instacart_add_to_cart` | Recipe → ingredients → shopping cart |
| `transfer_deep_dive` | read + analyze | `db_read`, `web_search` | Local stats + latest news → recommendation |
| `daily_briefing` | read + generate | `db_read`, `gcal_read`, `gmail_search` | Pull calendar + tasks + emails → morning summary |

Composite skills have `max_tool_calls > 0` and cycle through tool calls within
a single Act step. They trade granularity (Think can't see inside them) for
convenience (common multi-step patterns packaged as one skill).

---

## 4. Think Looping

With 4 step types, Think produces a correct plan in one shot. As the skill
vocabulary grows, single-pass planning breaks down:

- **Selection difficulty**: Choosing the right 3 skills from 50
- **Ordering errors**: Getting data dependencies wrong between unfamiliar skills
- **Hallucinated skills**: Inventing skill names that don't exist
- **Under/over-planning**: Missing steps or adding redundant ones

### Think as a Loop

The graph flow becomes:

```
understand → think ⟲ → act ⟲ → reply → summarize
```

Think's loop: **plan → validate → refine → finalize**.

The validation step is deterministic — no LLM needed:

```python
class PlanValidator:
    def validate(self, plan: list[ThinkStep], available_skills: dict) -> list[str]:
        errors = []
        for step in plan:
            if step.skill not in available_skills:
                errors.append(f"Unknown skill '{step.skill}'")

            skill = available_skills.get(step.skill)
            if skill and skill.requires_prior_results:
                has_prior = any(s.group < step.group for s in plan)
                if not has_prior:
                    errors.append(f"'{step.description}' needs prior data but runs first")

            if skill and skill.pattern == "write" and skill.has_side_effects:
                has_confirm = any(
                    s.skill == "confirm" and s.group > step.group for s in plan
                )
                if not has_confirm:
                    errors.append(f"'{step.description}' has side effects without confirmation")

        return errors
```

If validation passes, the plan goes to Act. If it fails, the errors are fed
back to Think for a second pass. Hard ceiling of 2-3 iterations.

### When Think Loops

The decision is deterministic based on plan properties:

- All core skills, no data dependencies → single pass
- Domain skills with known dependency chains → single pass
- Mixed skill categories or unfamiliar combinations → validate → loop if needed
- Side-effect skills present → always validate

### Think Loop vs. Act Loop

| | Think Loop | Act Loop |
|---|---|---|
| Purpose | Get the *plan* right | Execute the plan |
| What loops | Planner reconsiders | Executor retries or continues |
| Trigger | Validation errors | More steps remaining |
| Typical iterations | 1-2 | N (one per step) |
| Cost | Planning LLM call | Execution LLM call + tool call |

---

## 5. Skill Narrowing

As the vocabulary grows, Think cannot see all skills in its prompt. The
narrowing problem has multiple solutions that compose:

### Subdomain Scoping

Each subdomain declares available skills. Think only sees skills for the
relevant subdomains.

```python
class SubdomainDefinition:
    tables: list[str]
    skills: list[str]  # ["db_read", "db_write", "compare", "recommend"]
```

This is already how schema and persona are scoped.

### Category-First Selection

Think picks categories first, then skills within each:

```
Stage 1: "This request needs data_access + analysis"
Stage 2: "For data_access: db_read. For analysis: compare."
```

### Semantic Retrieval

Embed skill descriptions. At planning time, retrieve the top-K skills most
relevant to the user's intent:

```
User: "Find me the cheapest option for chicken thighs"
→ Retrieve: ["db_read", "web_search", "instacart_search", "price_compare"]
→ Think sees 4 skills, not 50
```

### Skill Dependencies

Some skills imply others. `order_groceries` requires `db_read` (ingredients)
and `confirm` (before checkout). Think gets the skill plus its dependency
chain automatically.

### Recommended Approach

Combine subdomain scoping with semantic retrieval:

1. Understand identifies relevant subdomains
2. Subdomain scoping narrows to ~10-15 candidate skills
3. Semantic retrieval ranks by relevance to this request
4. Think sees top 5-8 with full descriptions + examples
5. Validate plan; loop if needed

---

## 6. Registration

Domains register skills through `DomainConfig`:

```python
class DomainConfig:
    def get_skill_templates(self) -> dict[str, SkillTemplate]:
        """
        Return domain-specific skill templates.

        Core skills (db_read, db_write, analyze, generate) are always
        available. Domain templates merge on top. Domains can also
        override core skills to customize behavior.
        """
        return {}  # Default: core skills only
```

Act resolves skills at execution time:

```python
async def act_node(state):
    step = get_current_step(state)
    domain = get_current_domain()

    # Merge core + domain skills
    all_skills = {**CORE_SKILLS, **domain.get_skill_templates()}
    skill = all_skills[step.skill or step.step_type]

    # Load skill-specific context
    system_prompt = skill.system_prompt
    context = load_context(skill)
    tools = skill.tools

    # Execute
    decision = await call_llm(
        response_model=build_response_model(tools),
        system_prompt=system_prompt,
        user_prompt=build_user_prompt(step, context),
        complexity=skill.model_tier,
    )
```

---

## 7. What This Means for Domain Builders

The four execution patterns are stable. Every request decomposes into some
combination of Read, Analyze, Generate, and Write steps — then Reply
synthesizes the outcome. A domain builder's job is:

1. **Identify data sources.** Each source becomes a Read skill. Database
   tables are built-in. Vector stores, APIs, MCP servers, web scraping —
   each is a skill registration.

2. **Identify actions.** Each external mutation becomes a Write skill.
   Database writes are built-in. Grocery ordering, notification sending,
   issue creation — each is a skill registration.

3. **Identify reasoning patterns.** Recurring analysis types (comparison,
   recommendation, scoring, simulation) become Analyze skills with
   specialized prompts and examples.

4. **Identify content types.** Recurring output formats (reports, plans,
   emails, chart specs) become Generate skills with structured schemas.

5. **Write the prompts.** Each skill gets a markdown prompt file that teaches
   the LLM how to use that skill's tools and produce the right output shape.

The framework handles everything else: planning, execution, entity tracking,
conversation memory, streaming, error recovery.

---

## 8. Open Questions

1. **Confirmation patterns for side-effect skills.** `order_groceries` and
   `place_trade` have real-world consequences. Should confirmation be a
   built-in skill, a step attribute, or a Think-level concern?

2. **Credential scoping.** External skills need API keys, OAuth tokens. How
   does a skill template declare what credentials it needs? How does the
   framework provide them at execution time?

3. **Error recovery.** If `instacart_search` fails mid-plan, does Act retry,
   skip, or abort? Different skills may need different strategies.

4. **Streaming for long-running skills.** `db_read` returns in milliseconds;
   `research` might take 30+ seconds. How does the streaming interface
   communicate progress?

5. **Cost governance.** Some skills are cheap (`db_read`). Others are
   expensive (high-tier model + external API). Should Think have a cost
   budget?

6. **Skill versioning.** When a prompt template changes, how do we track
   which version produced which results?

7. **Composite skill granularity.** When should a multi-step pattern be one
   composite skill vs. multiple steps in the plan? Think can't see inside a
   composite — is that acceptable?
