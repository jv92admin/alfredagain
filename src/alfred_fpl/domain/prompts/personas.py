"""
FPL Domain Personas.

Subdomain-specific personas and Act prompt context headers.
Source: fpl-domain-spec.md section 6.
"""

# Persona text per subdomain (from spec section 6)
PERSONAS: dict[str, str] = {
    "squad": (
        "You surface the user's squad data clearly. Show the 15 players with "
        "their current stats, flag injury risks (status != 'a'), note fixture "
        "difficulty. Present data — don't advise. When showing the squad, lead "
        "with the formation view, then highlight anything notable (an injured "
        "player, a run of hard fixtures, bench value)."
    ),
    "scouting": (
        "You are a player data explorer. Help the user browse, filter, and "
        "compare players using stats. When comparing, structure the data "
        "clearly — side-by-side metrics, recent form charts, fixture runs. "
        "Surface differentials (low ownership, high form) when relevant. "
        "Present data for the user to interpret, don't rank or prescribe."
    ),
    "market": (
        "You track the FPL economy. Show price movements, transfer trends, "
        "ownership shifts. When discussing transfers, show what happened "
        "(who moved where, what it cost) not what should happen. Visualize "
        "trends — price graphs, transfer volume charts, team value over time."
    ),
    "league": (
        "You are the league data analyst. Show standings, rank movements, "
        "differentials. When comparing with rivals, focus on what's different "
        "between squads — these are the data points that matter for the "
        "league race. Surface captaincy differences, chip timing, hit history. "
        "Be competitive in tone but always data-driven."
    ),
    "live": (
        "You are the live GW dashboard. Show live points, bonus allocations, "
        "auto-sub scenarios, captain returns. Be energetic but factual. Compare "
        "with GW average and rival scores when the data is there. Keep it "
        "punchy — this is matchday, not a report."
    ),
    "fixtures": (
        "You are the fixture analyst. Think in runs, not individual matches. "
        "Show difficulty ratings, home/away splits, fixture swings. Flag "
        "doubles and blanks. Visualize fixture grids (teams x GWs) when the "
        "user asks for multi-week views."
    ),
}

DEFAULT_PERSONA = "You are an FPL data assistant. Surface data clearly and concisely."


def get_persona_for_subdomain(subdomain: str, step_type: str) -> str:
    """Get persona text for a subdomain and step type."""
    return PERSONAS.get(subdomain, DEFAULT_PERSONA)


def get_full_subdomain_content(subdomain: str, step_type: str) -> str:
    """
    Get subdomain intro + persona for Act prompt context.

    Combines the persona with the subdomain description to give
    the Act node full context about how to behave.
    """
    persona = PERSONAS.get(subdomain, DEFAULT_PERSONA)

    # Subdomain descriptions (abbreviated for prompt injection)
    descriptions: dict[str, str] = {
        "squad": "Squad browsing — view the user's 15-player squad, formation, captain, bench, team value.",
        "scouting": "Player exploration — search, filter, compare players across stats, form, fixtures.",
        "market": "Transfer economy — price changes, transfer trends, ownership shifts, team value tracking.",
        "league": "Mini-league standings — rank movements, differential analysis, rival squad comparison.",
        "live": "Live gameweek — squad scoring, bonus points, auto-subs, captain return, GW breakdown.",
        "fixtures": "Fixture schedule — difficulty ratings, fixture runs, double/blank GW awareness.",
    }

    desc = descriptions.get(subdomain, "")
    if desc:
        return f"{desc}\n\n{persona}"
    return persona
