"""
FPL CRUD Middleware.

Domain-specific CRUD intelligence for FPL:
- manager_id UUID->integer translation via cached manager_bridge
- league_id UUID->integer translation via cached league_bridge
- Primary manager auto-injection on manager-scoped tables
- Default limits on large reference tables
- Headline column defaults on stats-heavy tables
"""

import logging
from typing import Any

from alfred.domain.base import CRUDMiddleware, ReadPreprocessResult

logger = logging.getLogger(__name__)

# Tables that use integer manager_id (need UUID->integer translation)
MANAGER_SCOPED_TABLES = {"squads", "transfers", "manager_seasons"}

# Tables that use integer league_id
LEAGUE_SCOPED_TABLES = {"league_standings"}

# User-owned tables (auto-scoped by user_id via core)
USER_OWNED_TABLES = {"manager_links", "watchlist", "transfer_plans"}

# FK field names containing UUIDs (for empty string -> None sanitization)
UUID_FIELDS = {
    "id", "user_id", "player_id", "team_id", "position_id",
    "home_team_id", "away_team_id", "player_in_id", "player_out_id",
}

# Default limits for large tables (prevent context flooding)
DEFAULT_LIMITS = {
    "players": 50,
    "player_gameweeks": 50,
    "player_snapshots": 50,
    "fixtures": 50,
    "league_standings": 50,
}

# Headline columns -- used when LLM doesn't specify columns
HEADLINE_COLUMNS = {
    "players": [
        "id", "web_name", "team_id", "position_id", "price",
        "total_points", "form", "status",
    ],
    "player_gameweeks": [
        "id", "player_id", "gameweek", "total_points", "minutes",
        "goals_scored", "assists", "bonus",
    ],
}


class FPLMiddleware(CRUDMiddleware):
    """FPL-specific CRUD middleware."""

    def __init__(self):
        self._manager_bridge: dict[str, int] = {}  # UUID -> integer fpl_manager_id
        self._league_bridge: dict[str, int] = {}    # UUID -> integer fpl_league_id
        self._primary_manager_id: int | None = None  # User's own team integer ID

    def set_bridges(
        self,
        manager_bridge: dict[str, int],
        league_bridge: dict[str, int],
        primary_manager_id: int | None = None,
    ):
        """Set cached bridge dicts from session bootstrap."""
        self._manager_bridge = manager_bridge
        self._league_bridge = league_bridge
        self._primary_manager_id = primary_manager_id

    async def pre_read(self, params: Any, user_id: str) -> ReadPreprocessResult:
        """
        Pre-process reads with FPL-specific logic.

        Order of operations (params already have UUIDs from core's _translate_input_params):
        1. Translate manager_id UUID -> integer on manager-scoped tables
        2. Auto-inject primary manager_id if missing on manager-scoped tables
        3. Translate league_id UUID -> integer on league-scoped tables
        4. Apply default limits on large tables
        5. Apply headline columns on stats-heavy tables
        """
        from alfred.tools.crud import DbReadParams, FilterClause

        table = params.table
        filters = list(params.filters) if params.filters else []
        modified = False

        # --- Strip null filters (LLM sometimes passes null values) ---
        null_filter_indices = [
            i for i, f in enumerate(filters)
            if f.value is None
        ]
        if null_filter_indices:
            filters = [f for i, f in enumerate(filters) if i not in null_filter_indices]
            modified = True
            logger.info(
                "FPL middleware: stripped %d null-value filters", len(null_filter_indices)
            )

        # --- Manager ID translation ---
        if table in MANAGER_SCOPED_TABLES:
            manager_filter_idx = None
            for i, f in enumerate(filters):
                if f.field == "manager_id":
                    manager_filter_idx = i
                    break

            if manager_filter_idx is not None:
                # UUID -> integer translation
                uuid_val = filters[manager_filter_idx].value
                if isinstance(uuid_val, str) and len(uuid_val) > 20:
                    # Looks like a UUID -- translate via bridge
                    integer_id = self._manager_bridge.get(uuid_val)
                    if integer_id is not None:
                        filters[manager_filter_idx] = FilterClause(
                            field="manager_id",
                            op=filters[manager_filter_idx].op,
                            value=integer_id,
                        )
                        modified = True
                        logger.info(
                            "FPL middleware: manager_id UUID->%d", integer_id
                        )
                    else:
                        logger.warning(
                            "FPL middleware: UUID %s... not in manager_bridge",
                            str(uuid_val)[:8],
                        )
            elif self._primary_manager_id is not None:
                # No manager_id filter -- auto-inject primary
                filters.append(FilterClause(
                    field="manager_id",
                    op="=",
                    value=self._primary_manager_id,
                ))
                modified = True
                logger.info(
                    "FPL middleware: auto-injected primary manager_id=%d",
                    self._primary_manager_id,
                )

        # --- League ID translation ---
        if table in LEAGUE_SCOPED_TABLES:
            for i, f in enumerate(filters):
                if f.field == "league_id":
                    uuid_val = f.value
                    if isinstance(uuid_val, str) and len(uuid_val) > 20:
                        integer_id = self._league_bridge.get(uuid_val)
                        if integer_id is not None:
                            filters[i] = FilterClause(
                                field="league_id",
                                op=f.op,
                                value=integer_id,
                            )
                            modified = True
                            logger.info(
                                "FPL middleware: league_id UUID->%d", integer_id
                            )

        # --- Default limits ---
        limit = params.limit
        if table in DEFAULT_LIMITS and not limit:
            limit = DEFAULT_LIMITS[table]
            modified = True

        # --- Headline columns ---
        columns = params.columns
        if table in HEADLINE_COLUMNS and not columns:
            columns = HEADLINE_COLUMNS[table]
            modified = True

        # --- Build result ---
        if modified:
            modified_params = DbReadParams(
                table=params.table,
                filters=filters,
                or_filters=params.or_filters,
                columns=columns,
                limit=limit,
                order_by=params.order_by,
                order_dir=params.order_dir,
            )
        else:
            modified_params = params

        return ReadPreprocessResult(params=modified_params)
