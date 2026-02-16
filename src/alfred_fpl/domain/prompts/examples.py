"""
FPL Domain Examples.

Contextual examples for subdomain + step type combinations.
Used by FPLConfig.get_examples() for Act prompt guidance.
"""

from alfred_fpl.domain.schema import SUBDOMAIN_EXAMPLE_QUERIES


def get_contextual_examples(
    subdomain: str,
    step_description: str = "",
    prev_subdomain: str | None = None,
    step_type: str = "",
) -> str:
    """
    Get contextual examples for a subdomain.

    Returns example queries that help the LLM understand what kind of
    interactions happen in this subdomain.
    """
    examples = SUBDOMAIN_EXAMPLE_QUERIES.get(subdomain, [])
    if not examples:
        return ""

    lines = [f"Example {subdomain} queries:"]
    for ex in examples:
        lines.append(f"- \"{ex}\"")

    # Add step-type-specific guidance
    if step_type == "read":
        lines.append("")
        lines.append("For READ steps: construct filters carefully. Use entity refs when available.")
    elif step_type == "write":
        lines.append("")
        lines.append("For WRITE steps: only write to user-owned tables (manager_links, watchlist, transfer_plans).")
    elif step_type == "analyze":
        lines.append("")
        lines.append("For ANALYZE steps: identify patterns in the data. Never predict or recommend.")
    elif step_type == "generate":
        lines.append("")
        lines.append("For GENERATE steps: structure the output as a clear artifact (table, comparison, chart).")

    return "\n".join(lines)
