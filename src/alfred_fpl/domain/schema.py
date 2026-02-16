"""
FPL Domain Schema Constants.

Field enums, semantic notes, subdomain registry, and empty responses.
Source: fpl-domain-spec.md sections 11, 12, 13.
"""

FIELD_ENUMS = {
    "scouting": {
        "players.status": ["a", "i", "d", "s", "u"],
    },
    "squad": {
        "squads.multiplier": ["0", "1", "2", "3"],
        "squads.slot": [str(i) for i in range(1, 16)],
    },
    "market": {
        "manager_seasons.chip_used": ["wildcard", "bboost", "3xc", "freehit", "null"],
    },
    "fixtures": {
        "fixtures.home_difficulty": ["1", "2", "3", "4", "5"],
        "fixtures.away_difficulty": ["1", "2", "3", "4", "5"],
    },
    "league": {
        "manager_links.is_primary": ["true", "false"],
    },
}

# Semantic notes keyed by SUBDOMAIN (core looks up by subdomain name at schema.py:379).
# Consolidates all spec section 11 notes into per-subdomain blocks.
SEMANTIC_NOTES: dict[str, str] = {
    "squad": (
        "**Squad composition:** 15 players: 2 GKP, 5 DEF, 5 MID, 3 FWD. Max 3 from any team. "
        "Starting XI: 1 GKP + at least 3 DEF. Common formations: 3-4-3, 3-5-2, 4-4-2, 4-3-3, 4-5-1, 5-4-1, 5-3-2.\n"
        "**Captaincy:** Captain earns 2x points. Vice-captain takes over if captain gets 0 minutes. "
        "Triple Captain chip = 3x. multiplier field: 0=bench, 1=playing, 2=captain, 3=triple captain.\n"
        "**Bench/autosubs:** Slots 12-15 are bench. If a starter gets 0 minutes, first eligible bench player auto-subs in. "
        "Slot 12 (bench GK) only subs for the starting GK.\n"
        "**Budget:** Total squad value starts at 100.0m. Bank = unspent budget. "
        "Selling price = purchase price + 50% of profit (rounded down). "
        "Alfred doesn't know purchase prices -- only current market price and bank/value from manager_seasons.\n"
        "**No predictions:** Alfred does NOT predict outcomes, forecast points, or recommend decisions."
    ),
    "scouting": (
        "**Player status:** 'a'=available, 'i'=injured, 'd'=doubtful, 's'=suspended, 'u'=unavailable. "
        "Always check before surfacing a player -- showing an injured player without flagging it is a data integrity failure.\n"
        "**Ownership:** selected_by_percent = global (12M+ managers). 'Template' = >25% owned. 'Differential' = <10% owned.\n"
        "**No predictions:** Alfred does NOT predict outcomes, forecast points, or recommend decisions."
    ),
    "market": (
        "**Price changes:** Prices change by 0.1m based on transfer activity. player_snapshots tracks this over time. "
        "Managers get 50% of profit when selling.\n"
        "**Transfer mechanics:** 1 free transfer per GW. Unused FTs roll over, max 5. Extra transfers cost 4 points each. "
        "Wildcard/Free Hit = unlimited free transfers.\n"
        "**Free transfer count:** NOT stored in any table. Must be derived by walking manager_seasons: "
        "start at 1, +1 per GW where transfers_made = 0, cap at 5. Known limitation -- flag as estimated.\n"
        "**Chips:** Wildcard (unlimited FTs, reset squad), Free Hit (unlimited FTs, reverts next GW), "
        "Bench Boost (all 15 score), Triple Captain (3x captain). Once per season each (wildcard has TWO).\n"
        "**No predictions:** Alfred does NOT predict outcomes, forecast points, or recommend decisions."
    ),
    "league": (
        "**Ownership:** Mini-league ownership must be calculated from league squads (not the global selected_by_percent).\n"
        "**Gameweek context:** 'This week' = is_current = true. 'Next week' = is_next = true.\n"
        "**No predictions:** Alfred does NOT predict outcomes, forecast points, or recommend decisions."
    ),
    "live": (
        "**Gameweek context:** 'This week' = is_current = true. 'Next week' = is_next = true. "
        "Between GWs: use most recent finished for results, next unfinished for planning.\n"
        "**Captaincy:** Captain earns 2x points. Vice-captain takes over if captain gets 0 minutes.\n"
        "**No predictions:** Alfred does NOT predict outcomes, forecast points, or recommend decisions."
    ),
    "fixtures": (
        "**Fixture difficulty:** FDR 1-5: 1=easiest, 5=hardest. Per-fixture per-team. Home advantage matters.\n"
        "**Gameweek context:** 'This week' = is_current = true. 'Next week' = is_next = true.\n"
        "**No predictions:** Alfred does NOT predict outcomes, forecast points, or recommend decisions."
    ),
}

SUBDOMAIN_REGISTRY = {
    "squad": {
        "primary_table": "squads",
        "tables": [
            "squads", "players", "teams", "positions", "gameweeks",
            "manager_seasons", "manager_links",
        ],
    },
    "scouting": {
        "primary_table": "players",
        "tables": [
            "players", "teams", "positions", "player_gameweeks",
            "player_snapshots", "fixtures", "gameweeks", "watchlist",
        ],
    },
    "market": {
        "primary_table": "player_snapshots",
        "tables": [
            "player_snapshots", "players", "teams", "transfers",
            "transfer_plans", "manager_seasons",
        ],
    },
    "league": {
        "primary_table": "league_standings",
        "tables": [
            "league_standings", "leagues", "squads", "manager_seasons",
            "players", "teams", "gameweeks", "manager_links",
        ],
    },
    "live": {
        "primary_table": "player_gameweeks",
        "tables": [
            "player_gameweeks", "squads", "players", "teams",
            "fixtures", "gameweeks", "manager_links",
        ],
    },
    "fixtures": {
        "primary_table": "fixtures",
        "tables": ["fixtures", "teams", "gameweeks"],
    },
}

SUBDOMAIN_EXAMPLES: dict[str, str] = {
    "squad": """## Examples

Read squad: `{"tool": "db_read", "params": {"table": "squads", "filters": [{"field": "gameweek", "op": "=", "value": 25}], "limit": 15}}`

Common queries: "show my squad", "who's my captain?", "what's my team value?", "show my bench"
""",
    "scouting": """## Examples

Filter players: `{"tool": "db_read", "params": {"table": "players", "filters": [{"field": "position_id", "op": "=", "value": "pos-mid"}], "columns": ["web_name", "team_id", "price", "form", "total_points", "status"], "order_by": "form", "order_dir": "desc", "limit": 20}}`

Common queries: "midfielders under 8m", "compare Salah and Saka", "show me differentials", "top scorers"
""",
    "market": """## Examples

Price risers: `{"tool": "db_read", "params": {"table": "player_snapshots", "filters": [{"field": "gameweek", "op": "=", "value": 25}], "columns": ["player_id", "price", "transfers_in_event", "selected_by_percent"], "order_by": "transfers_in_event", "order_dir": "desc", "limit": 20}}`

Common queries: "who's rising in price?", "most transferred in", "my team value over time"
""",
    "league": """## Examples

League standings: `{"tool": "db_read", "params": {"table": "league_standings", "filters": [{"field": "gameweek", "op": "=", "value": 25}], "order_by": "rank", "order_dir": "asc", "limit": 50}}`

Common queries: "show my league", "what's my rank?", "differentials vs the leader"
""",
    "live": """## Examples

Live GW points: `{"tool": "db_read", "params": {"table": "player_gameweeks", "filters": [{"field": "gameweek", "op": "=", "value": 25}], "columns": ["player_id", "total_points", "minutes", "goals_scored", "assists", "bonus"], "limit": 50}}`

Common queries: "how's my team doing?", "live score", "bonus points", "GW breakdown"
""",
    "fixtures": """## Examples

Upcoming fixtures: `{"tool": "db_read", "params": {"table": "fixtures", "filters": [{"field": "gameweek", "op": ">=", "value": 25}], "columns": ["home_team_id", "away_team_id", "gameweek", "home_difficulty", "away_difficulty", "kickoff_time"], "order_by": "kickoff_time", "order_dir": "asc", "limit": 50}}`

Common queries: "this week's fixtures", "Arsenal's next fixture", "easiest fixtures next 5"
""",
}

# List form for examples module (used by get_contextual_examples)
SUBDOMAIN_EXAMPLE_QUERIES: dict[str, list[str]] = {
    "squad": ["show my squad", "who's my captain?", "what's my team value?", "show my bench"],
    "scouting": ["midfielders under 8m", "compare Salah and Saka", "show me differentials", "top scorers"],
    "market": ["who's rising in price?", "most transferred in", "my team value over time", "show my transfers"],
    "league": ["show my league", "what's my rank?", "differentials vs the leader", "who gained most?"],
    "live": ["how's my team doing?", "live score", "bonus points", "GW breakdown"],
    "fixtures": ["this week's fixtures", "Arsenal's next fixture", "easiest fixtures next 5", "FDR chart"],
}

EMPTY_RESPONSES = {
    "squad": (
        "No squad found for this gameweek. Is your FPL account linked?"
    ),
    "scouting": (
        "No players match those filters. "
        "Try widening the price range or removing the status filter."
    ),
    "market": (
        "No transfer or price data for that period. "
        "The snapshot may not have been synced yet."
    ),
    "league": (
        "No league standings found. "
        "Check that the league ID is correct and standings have been synced."
    ),
    "live": (
        "No live data yet -- matches may not have started or data hasn't synced."
    ),
    "fixtures": (
        "No fixtures found for that range. "
        "The schedule may not be published yet."
    ),
}

# Positions lookup for filter resolution
POSITIONS = {"GKP": 1, "DEF": 2, "MID": 3, "FWD": 4}
