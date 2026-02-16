"""
FPL Domain Formatters.

Record formatting, strip fields, table format protocols.
Simpler than Kitchen -- FPL is primarily tabular data.
"""

# Fields to strip from records in prompt injections (reduce token usage)
INJECTION_STRIP_FIELDS = {
    "id", "user_id", "created_at", "updated_at",
    "fpl_id",  # Internal ID, not useful in prompts
}

# Fields to strip from records in reply formatting
REPLY_STRIP_FIELDS = {
    "id", "user_id", "created_at", "updated_at",
    "fpl_id",
}

# Table format protocols (minimal for MVP)
TABLE_FORMAT_PROTOCOLS: dict = {}


def format_squad_summary(records: list[dict]) -> str:
    """Format squad records for reply."""
    if not records:
        return "No squad data."
    lines = []
    starting = [r for r in records if r.get("multiplier", 0) > 0]
    bench = [r for r in records if r.get("multiplier", 0) == 0]
    if starting:
        lines.append("**Starting XI:**")
        for r in sorted(starting, key=lambda x: x.get("slot", 99)):
            captain = (
                " (C)" if r.get("is_captain")
                else " (VC)" if r.get("is_vice_captain")
                else ""
            )
            name = r.get("_player_id_label", r.get("player_id", "?"))
            lines.append(f"  {name}{captain}")
    if bench:
        lines.append("**Bench:**")
        for r in sorted(bench, key=lambda x: x.get("slot", 99)):
            name = r.get("_player_id_label", r.get("player_id", "?"))
            lines.append(f"  {name}")
    return "\n".join(lines)


def format_standings_summary(records: list[dict]) -> str:
    """Format league standings for reply."""
    if not records:
        return "No standings data."
    lines = ["**League Standings:**"]
    for r in sorted(records, key=lambda x: x.get("rank", 99)):
        name = r.get("manager_name", "Unknown")
        pts = r.get("total_points", 0)
        gw_pts = r.get("event_points", 0)
        lines.append(f"  {r.get('rank', '?')}. {name} -- {pts} pts (GW: {gw_pts})")
    return "\n".join(lines)


def format_record_for_context(record: dict, table: str | None = None) -> str:
    """Format a single record for Act prompt context."""
    parts = []
    for k, v in record.items():
        if k in INJECTION_STRIP_FIELDS:
            continue
        if v is None:
            continue
        parts.append(f"{k}: {v}")
    return ", ".join(parts)


def format_records_for_context(
    records: list[dict], table: str | None = None,
) -> list[str]:
    """Format multiple records for Act prompt context."""
    return [format_record_for_context(r, table) for r in records]
