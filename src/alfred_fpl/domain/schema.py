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

Find midfielders: First read positions to get the MID UUID: `{"tool": "db_read", "params": {"table": "positions", "filters": [{"field": "short_name", "op": "=", "value": "MID"}], "limit": 1}}`. Then use the returned id to filter players: `{"tool": "db_read", "params": {"table": "players", "filters": [{"field": "position_id", "op": "=", "value": "<position_uuid_from_step_1>"}, {"field": "price", "op": "<=", "value": 8.0}], "columns": ["id", "web_name", "team_id", "price", "form", "total_points", "status"], "order_by": "form", "order_dir": "desc", "limit": 20}}`

Find by name: `{"tool": "db_read", "params": {"table": "players", "filters": [{"field": "web_name", "op": "ilike", "value": "%Salah%"}]}}`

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


# =============================================================================
# Fallback Schemas (used when get_table_columns RPC doesn't exist)
# =============================================================================
# The FPL Supabase instance does not have the get_table_columns RPC function.
# Without fallback schemas, the LLM sees "Schema unavailable" for every table
# and must guess column names — causing most queries beyond simple squad reads
# to fail. These schemas are the LLM's view of the DB structure.

FALLBACK_SCHEMAS: dict[str, str] = {
    "squad": """## Available Tables (subdomain: squad)

### squads
| Column | Type | Nullable |
|--------|------|----------|
| id | uuid | No |
| manager_id | integer | No |
| manager_name | text | Yes |
| player_id | uuid | No |
| gameweek | integer | No |
| slot | integer | No |
| multiplier | integer | No |
| is_captain | boolean | No |
| is_vice_captain | boolean | No |

### players
| Column | Type | Nullable |
|--------|------|----------|
| id | uuid | No |
| fpl_id | integer | No |
| first_name | text | No |
| second_name | text | No |
| web_name | text | No |
| team_id | uuid | No |
| position_id | uuid | No |
| price | decimal | No |
| total_points | integer | No |
| form | decimal | Yes |
| points_per_game | decimal | Yes |
| minutes | integer | No |
| goals_scored | integer | No |
| assists | integer | No |
| clean_sheets | integer | No |
| bonus | integer | No |
| selected_by_percent | decimal | Yes |
| status | text | No |
| news | text | Yes |

### teams
| Column | Type | Nullable |
|--------|------|----------|
| id | uuid | No |
| fpl_id | integer | No |
| name | text | No |
| short_name | text | No |

### positions
| Column | Type | Nullable |
|--------|------|----------|
| id | uuid | No |
| fpl_id | integer | No |
| name | text | No |
| short_name | text | No |

**Position IDs:** To filter by position, first read the positions table to get the UUID for the desired position (GKP, DEF, MID, FWD), then filter players by position_id. Or use the FK-enriched short_name in results.

### gameweeks
| Column | Type | Nullable |
|--------|------|----------|
| id | uuid | No |
| fpl_id | integer | No |
| name | text | No |
| deadline_time | timestamptz | Yes |
| average_score | integer | Yes |
| highest_score | integer | Yes |
| finished | boolean | No |
| is_current | boolean | No |
| is_next | boolean | No |

### manager_seasons
| Column | Type | Nullable |
|--------|------|----------|
| id | uuid | No |
| manager_id | integer | No |
| manager_name | text | Yes |
| gameweek | integer | No |
| points | integer | Yes |
| total_points | integer | Yes |
| overall_rank | integer | Yes |
| percentile_rank | decimal | Yes |
| rank | integer | Yes |
| team_value | decimal | Yes |
| bank | decimal | Yes |
| transfers_made | integer | Yes |
| transfers_cost | integer | Yes |
| points_on_bench | integer | Yes |
| chip_used | text | Yes |

### manager_links
| Column | Type | Nullable |
|--------|------|----------|
| id | uuid | No |
| user_id | uuid | No |
| fpl_manager_id | integer | No |
| label | text | Yes |
| is_primary | boolean | No |
| league_id | integer | Yes |
""",
    "scouting": """## Available Tables (subdomain: scouting)

### players
| Column | Type | Nullable |
|--------|------|----------|
| id | uuid | No |
| fpl_id | integer | No |
| first_name | text | No |
| second_name | text | No |
| web_name | text | No |
| team_id | uuid | No |
| position_id | uuid | No |
| price | decimal | No |
| total_points | integer | No |
| form | decimal | Yes |
| points_per_game | decimal | Yes |
| minutes | integer | No |
| goals_scored | integer | No |
| assists | integer | No |
| clean_sheets | integer | No |
| bonus | integer | No |
| selected_by_percent | decimal | Yes |
| status | text | No |
| news | text | Yes |

### player_gameweeks
| Column | Type | Nullable |
|--------|------|----------|
| id | uuid | No |
| player_id | uuid | No |
| gameweek | integer | No |
| total_points | integer | No |
| minutes | integer | No |
| goals_scored | integer | No |
| assists | integer | No |
| clean_sheets | integer | No |
| goals_conceded | integer | No |
| bonus | integer | No |
| bps | integer | No |
| influence | decimal | Yes |
| creativity | decimal | Yes |
| threat | decimal | Yes |
| ict_index | decimal | Yes |
| expected_goals | decimal | Yes |
| expected_assists | decimal | Yes |
| expected_goal_involvements | decimal | Yes |
| expected_goals_conceded | decimal | Yes |
| value | integer | Yes |
| saves | integer | Yes |
| in_dreamteam | boolean | Yes |

### player_snapshots
| Column | Type | Nullable |
|--------|------|----------|
| id | uuid | No |
| player_id | uuid | No |
| gameweek | integer | No |
| price | decimal | No |
| form | decimal | Yes |
| points_per_game | decimal | Yes |
| selected_by_percent | decimal | Yes |
| transfers_in_event | integer | Yes |
| transfers_out_event | integer | Yes |
| snapshot_time | timestamptz | Yes |

### watchlist
| Column | Type | Nullable |
|--------|------|----------|
| id | uuid | No |
| user_id | uuid | No |
| player_id | uuid | No |
| notes | text | Yes |
| added_at | timestamptz | Yes |

### fixtures
| Column | Type | Nullable |
|--------|------|----------|
| id | uuid | No |
| fpl_id | integer | No |
| gameweek | integer | No |
| home_team_id | uuid | No |
| away_team_id | uuid | No |
| home_difficulty | integer | Yes |
| away_difficulty | integer | Yes |
| home_score | integer | Yes |
| away_score | integer | Yes |
| kickoff_time | timestamptz | Yes |
| finished | boolean | No |

**Position filtering:** position_id is a UUID FK to the positions table. To filter players by position, first read the positions table to get the UUID, then filter. Shorthand: read positions where short_name = 'MID', use the returned id.
""",
    "market": """## Available Tables (subdomain: market)

### player_snapshots
| Column | Type | Nullable |
|--------|------|----------|
| id | uuid | No |
| player_id | uuid | No |
| gameweek | integer | No |
| price | decimal | No |
| form | decimal | Yes |
| points_per_game | decimal | Yes |
| selected_by_percent | decimal | Yes |
| transfers_in_event | integer | Yes |
| transfers_out_event | integer | Yes |
| snapshot_time | timestamptz | Yes |

### transfers
| Column | Type | Nullable |
|--------|------|----------|
| id | uuid | No |
| manager_id | integer | No |
| manager_name | text | Yes |
| player_in_id | uuid | No |
| player_out_id | uuid | No |
| price_in | decimal | Yes |
| price_out | decimal | Yes |
| gameweek | integer | No |
| transfer_time | timestamptz | Yes |

### transfer_plans
| Column | Type | Nullable |
|--------|------|----------|
| id | uuid | No |
| user_id | uuid | No |
| player_in_id | uuid | Yes |
| player_out_id | uuid | Yes |
| notes | text | Yes |
| priority | integer | Yes |
| status | text | Yes |
| created_at | timestamptz | Yes |

### manager_seasons
| Column | Type | Nullable |
|--------|------|----------|
| id | uuid | No |
| manager_id | integer | No |
| manager_name | text | Yes |
| gameweek | integer | No |
| team_value | decimal | Yes |
| bank | decimal | Yes |
| transfers_made | integer | Yes |
| transfers_cost | integer | Yes |
""",
    "league": """## Available Tables (subdomain: league)

### league_standings
| Column | Type | Nullable |
|--------|------|----------|
| id | uuid | No |
| league_id | integer | No |
| league_name | text | Yes |
| manager_id | integer | No |
| manager_name | text | Yes |
| team_name | text | Yes |
| gameweek | integer | No |
| total_points | integer | No |
| event_points | integer | Yes |
| rank | integer | No |
| last_rank | integer | Yes |

### leagues
| Column | Type | Nullable |
|--------|------|----------|
| id | uuid | No |
| fpl_id | integer | No |
| name | text | No |
""",
    "live": """## Available Tables (subdomain: live)

### player_gameweeks
| Column | Type | Nullable |
|--------|------|----------|
| id | uuid | No |
| player_id | uuid | No |
| gameweek | integer | No |
| total_points | integer | No |
| minutes | integer | No |
| goals_scored | integer | No |
| assists | integer | No |
| clean_sheets | integer | No |
| goals_conceded | integer | No |
| bonus | integer | No |
| bps | integer | No |
| influence | decimal | Yes |
| creativity | decimal | Yes |
| threat | decimal | Yes |
| ict_index | decimal | Yes |
| expected_goals | decimal | Yes |
| expected_assists | decimal | Yes |
| expected_goal_involvements | decimal | Yes |
| saves | integer | Yes |
| in_dreamteam | boolean | Yes |

### squads
| Column | Type | Nullable |
|--------|------|----------|
| id | uuid | No |
| manager_id | integer | No |
| player_id | uuid | No |
| gameweek | integer | No |
| slot | integer | No |
| multiplier | integer | No |
| is_captain | boolean | No |
| is_vice_captain | boolean | No |
""",
    "fixtures": """## Available Tables (subdomain: fixtures)

### fixtures
| Column | Type | Nullable |
|--------|------|----------|
| id | uuid | No |
| fpl_id | integer | No |
| gameweek | integer | No |
| home_team_id | uuid | No |
| away_team_id | uuid | No |
| home_difficulty | integer | Yes |
| away_difficulty | integer | Yes |
| home_score | integer | Yes |
| away_score | integer | Yes |
| kickoff_time | timestamptz | Yes |
| finished | boolean | No |

### teams
| Column | Type | Nullable |
|--------|------|----------|
| id | uuid | No |
| fpl_id | integer | No |
| name | text | No |
| short_name | text | No |
""",
}
