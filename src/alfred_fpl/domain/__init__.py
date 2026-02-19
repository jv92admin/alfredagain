"""
FPL Domain Configuration.

This module provides the FPL_DOMAIN singleton that implements
the DomainConfig protocol for Alfred's Fantasy Premier League assistant.

Usage:
    from alfred_fpl.domain import FPL_DOMAIN

    table = FPL_DOMAIN.type_to_table["player"]  # "players"
"""

import logging
from typing import Any, Callable

from alfred.domain.base import (
    DomainConfig,
    EntityDefinition,
    SubdomainDefinition,
)

logger = logging.getLogger(__name__)


# =============================================================================
# FPL HandoffResult (minimal for MVP -- no bypass modes)
# =============================================================================

def _get_handoff_result_model():
    """Lazy-build a minimal HandoffResult Pydantic model."""
    from pydantic import BaseModel, Field
    from typing import Literal

    class FPLHandoffResult(BaseModel):
        """Minimal handoff result for FPL domain."""
        summary: str = Field(description="Session summary.")
        action: Literal["save", "update", "close"] = Field(
            description="Recommended follow-up action."
        )
        action_detail: str = Field(description="What specifically to do.")

    return FPLHandoffResult


# =============================================================================
# FPLConfig
# =============================================================================


class FPLConfig(DomainConfig):
    """
    FPL domain configuration.

    Provides all FPL-specific entity definitions, subdomains,
    personas, and formatting rules for the Fantasy Premier League domain.

    Delegates to submodules (same pattern as KitchenConfig):
    - alfred_fpl.domain.crud_middleware  -> CRUD middleware + constants
    - alfred_fpl.domain.schema          -> field enums, semantic notes, registry
    - alfred_fpl.domain.formatters      -> strip fields, table format, formatters
    - alfred_fpl.domain.prompts.*       -> all prompt content
    """

    # =========================================================================
    # Core Properties
    # =========================================================================

    @property
    def name(self) -> str:
        return "fpl"

    @property
    def entities(self) -> dict[str, EntityDefinition]:
        return {
            # --- Core reference data ---
            "players": EntityDefinition(
                type_name="player",
                table="players",
                primary_field="web_name",
                fk_fields=["team_id", "position_id"],
                complexity="high",
                label_fields=["web_name"],
                detail_tracking=True,
            ),
            "teams": EntityDefinition(
                type_name="team",
                table="teams",
                primary_field="short_name",
                fk_fields=[],
                label_fields=["short_name"],
            ),
            # --- User-owned entities ---
            "manager_links": EntityDefinition(
                type_name="mgr",
                table="manager_links",
                primary_field="label",
                fk_fields=[],
                label_fields=["label"],
            ),
            "leagues": EntityDefinition(
                type_name="league",
                table="leagues",
                primary_field="name",
                fk_fields=[],
                label_fields=["name"],
            ),
            # --- Squad / performance ---
            "squads": EntityDefinition(
                type_name="squad",
                table="squads",
                primary_field="player_id",
                fk_fields=["player_id"],
                label_fields=["player_id"],
            ),
            "player_gameweeks": EntityDefinition(
                type_name="pgw",
                table="player_gameweeks",
                primary_field="player_id",
                fk_fields=["player_id"],
                label_fields=["player_id"],
            ),
            "player_snapshots": EntityDefinition(
                type_name="snap",
                table="player_snapshots",
                primary_field="player_id",
                fk_fields=["player_id"],
                label_fields=["player_id"],
            ),
            # --- Fixtures ---
            "fixtures": EntityDefinition(
                type_name="fix",
                table="fixtures",
                primary_field="home_team_id",
                fk_fields=["home_team_id", "away_team_id"],
                label_fields=["home_team_id", "away_team_id"],
            ),
            # --- Transfer tracking ---
            "transfers": EntityDefinition(
                type_name="xfer",
                table="transfers",
                primary_field="player_in_id",
                fk_fields=["player_in_id", "player_out_id"],
                label_fields=["player_in_id", "player_out_id"],
            ),
            "transfer_plans": EntityDefinition(
                type_name="plan",
                table="transfer_plans",
                primary_field="player_in_id",
                fk_fields=["player_in_id", "player_out_id"],
                label_fields=["player_in_id", "player_out_id"],
            ),
            # --- League standings ---
            "league_standings": EntityDefinition(
                type_name="standing",
                table="league_standings",
                primary_field="manager_name",
                fk_fields=[],
                label_fields=["manager_name", "team_name"],
            ),
            # --- Watchlist ---
            "watchlist": EntityDefinition(
                type_name="watch",
                table="watchlist",
                primary_field="player_id",
                fk_fields=["player_id"],
                label_fields=["player_id"],
            ),
        }

    @property
    def subdomains(self) -> dict[str, SubdomainDefinition]:
        return {
            "squad": SubdomainDefinition(
                name="squad",
                primary_table="squads",
                related_tables=[
                    "players", "teams", "positions", "gameweeks",
                    "manager_seasons", "manager_links",
                ],
                description=(
                    "Squad browsing -- the user's current GW squad, "
                    "captain choices, bench order, auto-subs."
                ),
            ),
            "scouting": SubdomainDefinition(
                name="scouting",
                primary_table="players",
                related_tables=[
                    "teams", "positions", "player_gameweeks",
                    "player_snapshots", "fixtures", "gameweeks", "watchlist",
                ],
                description=(
                    "Player exploration -- comparing stats, form, fixtures, "
                    "ownership, price changes, and ICT index."
                ),
            ),
            "market": SubdomainDefinition(
                name="market",
                primary_table="player_snapshots",
                related_tables=[
                    "players", "teams", "transfers",
                    "transfer_plans", "manager_seasons",
                ],
                description=(
                    "Transfer activity -- historical transfers, planned moves, "
                    "price tracking, team value management."
                ),
            ),
            "league": SubdomainDefinition(
                name="league",
                primary_table="league_standings",
                related_tables=[
                    "leagues", "squads", "manager_seasons",
                    "players", "teams", "gameweeks", "manager_links",
                ],
                description=(
                    "Mini-league standings -- rival comparison, H2H records, "
                    "differential picks, captaincy analysis."
                ),
            ),
            "live": SubdomainDefinition(
                name="live",
                primary_table="player_gameweeks",
                related_tables=[
                    "squads", "players", "teams",
                    "fixtures", "gameweeks", "manager_links",
                ],
                description=(
                    "Live GW performance -- real-time points, bonus projection, "
                    "auto-sub scenarios, effective ownership."
                ),
            ),
            "fixtures": SubdomainDefinition(
                name="fixtures",
                primary_table="fixtures",
                related_tables=["teams", "gameweeks"],
                description=(
                    "Fixture schedule -- upcoming matches, difficulty ratings, "
                    "blank / double gameweek planning."
                ),
            ),
        }

    # =========================================================================
    # Prompt/Persona Providers
    # =========================================================================

    def get_persona(self, subdomain: str, step_type: str) -> str:
        """Get persona for subdomain. Delegates to personas module."""
        from alfred_fpl.domain.prompts.personas import get_persona_for_subdomain
        return get_persona_for_subdomain(subdomain, step_type)

    def get_examples(
        self,
        subdomain: str,
        step_type: str,
        step_description: str = "",
        prev_subdomain: str | None = None,
    ) -> str:
        """Get examples for subdomain. Delegates to examples module."""
        from alfred_fpl.domain.prompts.examples import get_contextual_examples
        return get_contextual_examples(
            subdomain=subdomain,
            step_description=step_description,
            prev_subdomain=prev_subdomain,
            step_type=step_type,
        )

    def get_act_subdomain_header(self, subdomain: str, step_type: str) -> str:
        """Get subdomain intro + persona for Act prompt context."""
        from alfred_fpl.domain.prompts.personas import get_full_subdomain_content
        return get_full_subdomain_content(subdomain, step_type)

    def get_table_format(self, table: str) -> dict[str, Any]:
        """Get formatting rules for a table."""
        from alfred_fpl.domain.formatters import TABLE_FORMAT_PROTOCOLS
        return TABLE_FORMAT_PROTOCOLS.get(table, {})

    def get_empty_response(self, subdomain: str) -> str:
        """Get empty response message for a subdomain."""
        from alfred_fpl.domain.schema import EMPTY_RESPONSES
        return EMPTY_RESPONSES.get(subdomain, "No data found.")

    # =========================================================================
    # Schema/FK Resolution
    # =========================================================================

    def get_fk_enrich_map(self) -> dict[str, tuple[str, str]]:
        """
        FK field -> (target_table, name_column) for lazy enrichment.

        IMPORTANT: Only UUID FKs go here. manager_id and league_id are
        integers from the FPL API and are excluded from enrichment.
        """
        return {
            "team_id": ("teams", "short_name"),
            "position_id": ("positions", "short_name"),
            "home_team_id": ("teams", "short_name"),
            "away_team_id": ("teams", "short_name"),
            "player_id": ("players", "web_name"),
            "player_in_id": ("players", "web_name"),
            "player_out_id": ("players", "web_name"),
        }

    def get_field_enums(self) -> dict[str, dict[str, list[str]]]:
        """Get categorical field values per subdomain."""
        from alfred_fpl.domain.schema import FIELD_ENUMS
        return FIELD_ENUMS

    def get_semantic_notes(self) -> dict[str, str]:
        """Get subdomain-specific clarifications."""
        from alfred_fpl.domain.schema import SEMANTIC_NOTES
        return SEMANTIC_NOTES

    def get_fallback_schemas(self) -> dict[str, str]:
        """Get hardcoded schema fallbacks for all 6 subdomains.

        Required because the FPL Supabase instance does not have the
        get_table_columns RPC function. Without these, the LLM sees
        'Schema unavailable' and cannot construct valid queries.
        """
        from alfred_fpl.domain.schema import FALLBACK_SCHEMAS
        return FALLBACK_SCHEMAS

    def get_scope_config(self) -> dict[str, dict]:
        """Get cross-subdomain relationship configuration (empty for MVP)."""
        return {}

    # =========================================================================
    # CRUD Configuration
    # =========================================================================

    _middleware: "FPLMiddleware | None" = None

    def get_crud_middleware(self):
        """Get FPL CRUD middleware (singleton — preserves bridge state)."""
        if self._middleware is None:
            from alfred_fpl.domain.crud_middleware import FPLMiddleware
            self._middleware = FPLMiddleware()
        return self._middleware

    def get_user_owned_tables(self) -> set[str]:
        """Tables requiring user_id scoping."""
        from alfred_fpl.domain.crud_middleware import USER_OWNED_TABLES
        return USER_OWNED_TABLES

    def get_uuid_fields(self) -> set[str]:
        """FK field names containing UUIDs."""
        from alfred_fpl.domain.crud_middleware import UUID_FIELDS
        return UUID_FIELDS

    def get_subdomain_registry(self) -> dict[str, dict]:
        """Subdomain-to-tables mapping for schema introspection."""
        from alfred_fpl.domain.schema import SUBDOMAIN_REGISTRY
        return SUBDOMAIN_REGISTRY

    def get_subdomain_examples(self) -> dict[str, list[str]]:
        """Example queries per subdomain."""
        from alfred_fpl.domain.schema import SUBDOMAIN_EXAMPLES
        return SUBDOMAIN_EXAMPLES

    # =========================================================================
    # Entity Processing
    # =========================================================================

    def infer_entity_type_from_artifact(self, artifact: dict) -> str:
        """Infer entity type from artifact structure via field sniffing."""
        # Transfer plan: has player_in_id and player_out_id with priority/notes
        if "player_in_id" in artifact and "player_out_id" in artifact:
            if "priority" in artifact or "notes" in artifact:
                return "plan"
            return "xfer"
        # Watchlist: has player_id with target_price or notes but no gameweek
        if "player_id" in artifact and ("target_price" in artifact or "notes" in artifact):
            if "gameweek" not in artifact and "total_points" not in artifact:
                return "watch"
        # Player GW stats: has player_id + gameweek + points
        if "player_id" in artifact and "gameweek" in artifact:
            if "total_points" in artifact or "minutes" in artifact:
                return "pgw"
            if "price" in artifact or "selected_by_percent" in artifact:
                return "snap"
            return "pgw"
        # Fixture: has home_team_id and away_team_id
        if "home_team_id" in artifact and "away_team_id" in artifact:
            return "fix"
        # Player: has web_name or element_type
        if any(k in artifact for k in ("web_name", "element_type", "total_points", "price")):
            return "player"
        # Team: has short_name + strength
        if "short_name" in artifact and "strength" in artifact:
            return "team"
        # Manager link: has manager_id + label
        if "manager_id" in artifact and "label" in artifact:
            return "mgr"
        # League: has league_id + name
        if "league_id" in artifact and "name" in artifact:
            return "league"
        # Default fallback
        return "player"

    def compute_entity_label(
        self, record: dict, entity_type: str, ref: str
    ) -> str:
        """
        Compute human-readable label for an entity.

        - Players: web_name (e.g. "Salah")
        - Teams: short_name (e.g. "LIV")
        - Managers: label (e.g. "My Team")
        - Leagues: name
        - Everything else: try common fields, fallback to ref
        """
        # Player
        if entity_type == "player" and record.get("web_name"):
            return record["web_name"]
        # Team
        if entity_type == "team" and record.get("short_name"):
            return record["short_name"]
        # Manager link
        if entity_type == "mgr" and record.get("label"):
            return record["label"]
        # League
        if entity_type == "league" and record.get("name"):
            return record["name"]
        # Standing (league)
        if entity_type == "standing" and record.get("manager_name"):
            team = record.get("team_name", "")
            return f"{record['manager_name']} ({team})" if team else record["manager_name"]
        # Generic: try common fields
        if record.get("web_name"):
            return record["web_name"]
        if record.get("short_name"):
            return record["short_name"]
        if record.get("name"):
            return record["name"]
        if record.get("label"):
            return record["label"]
        # Fallback
        return ref

    def compute_entity_label_from_fks(
        self, entity_type: str, fk_labels: dict[str, str], ref: str
    ) -> str:
        """Build composite labels from resolved FK labels."""
        if entity_type == "fix":
            home = fk_labels.get("home_team_id", "")
            away = fk_labels.get("away_team_id", "")
            if home and away:
                return f"{home} v {away}"
        if entity_type == "xfer":
            pin = fk_labels.get("player_in_id", "")
            pout = fk_labels.get("player_out_id", "")
            if pin and pout:
                return f"{pout} → {pin}"
            if pin:
                return f"In: {pin}"
        return ref

    def compute_artifact_label(
        self, artifact: dict, entity_type: str, index: int
    ) -> str:
        """Extract label from a generated artifact."""
        if artifact.get("web_name"):
            return artifact["web_name"]
        if artifact.get("short_name"):
            return artifact["short_name"]
        if artifact.get("name"):
            return artifact["name"]
        if artifact.get("label"):
            return artifact["label"]
        return f"item_{index + 1}"

    def get_entity_data_legend(self, entity_type: str) -> str | None:
        """No special data legends for FPL MVP."""
        return None

    def detect_detail_level(self, entity_type: str, record: dict) -> str | None:
        """Detect detail level for players with detail_tracking=True."""
        if entity_type == "player":
            # If GW-level data is present, it's a full read
            if "player_gameweeks" in record or "player_snapshots" in record:
                return "full"
            return "summary"
        return None

    def get_tracked_entity_types(self) -> set[str]:
        """Entity types tracked across orchestration steps."""
        return {"players", "teams", "manager_links", "leagues",
                "player", "team", "mgr", "league"}

    def get_subdomain_aliases(self) -> dict[str, str]:
        """Natural language aliases for subdomain normalization."""
        return {
            # Singular -> canonical
            "player": "scouting",
            "players": "scouting",
            "scout": "scouting",
            "stats": "scouting",
            "form": "scouting",
            "compare": "scouting",
            "watchlist": "scouting",
            # Transfer jargon
            "transfer": "market",
            "transfers": "market",
            "trades": "market",
            "buy": "market",
            "sell": "market",
            "price": "market",
            "prices": "market",
            "value": "market",
            "wildcard": "market",
            "free hit": "market",
            # Squad jargon
            "team": "squad",
            "my team": "squad",
            "pick": "squad",
            "picks": "squad",
            "captain": "squad",
            "bench": "squad",
            "lineup": "squad",
            "starting": "squad",
            "selection": "squad",
            # League jargon
            "mini-league": "league",
            "mini league": "league",
            "rival": "league",
            "rivals": "league",
            "standings": "league",
            "h2h": "league",
            "head to head": "league",
            # Live jargon
            "gameweek": "live",
            "gw": "live",
            "points": "live",
            "bonus": "live",
            "bps": "live",
            "autosub": "live",
            # Fixtures
            "fixture": "fixtures",
            "match": "fixtures",
            "matches": "fixtures",
            "fdr": "fixtures",
            "blank": "fixtures",
            "double": "fixtures",
            "dgw": "fixtures",
            "bgw": "fixtures",
        }

    def get_archive_key_for_description(self, description: str) -> str | None:
        """No archive key inference for FPL MVP."""
        return None

    def get_archive_keys_for_subdomain(self, subdomain: str) -> list[str]:
        """No archive clearing for FPL MVP."""
        return []

    def get_entity_key_fields(self) -> list[str]:
        """Key fields for generic entity context cards."""
        return [
            "web_name", "short_name", "price", "total_points",
            "form", "position", "gameweek", "rank",
        ]

    def get_bold_skip_words(self) -> list[str]:
        """No bold-skip words for FPL."""
        return []

    def get_generated_content_markers(self) -> list[str]:
        """No generated content markers for FPL."""
        return []

    def get_generated_content_label(self) -> str:
        """Label for generated content in summaries."""
        return "analysis"

    def get_relevant_entity_types(self) -> set[str]:
        """Entity types relevant for conversation context."""
        return {"player", "mgr", "league"}

    # =========================================================================
    # Reply Formatting
    # =========================================================================

    def get_subdomain_formatters(self) -> dict[str, Callable]:
        """
        Get domain-specific reply formatters.

        Delegates to formatters module. Each formatter takes a list
        of records and returns formatted markdown.
        """
        from alfred_fpl.domain.formatters import (
            format_squad_summary,
            format_standings_summary,
        )
        return {
            "squad": format_squad_summary,
            "league": format_standings_summary,
        }

    def get_strip_fields(self, context: str = "injection") -> set[str]:
        """Get fields to strip from records."""
        from alfred_fpl.domain.formatters import (
            INJECTION_STRIP_FIELDS,
            REPLY_STRIP_FIELDS,
        )
        if context == "reply":
            return REPLY_STRIP_FIELDS
        return INJECTION_STRIP_FIELDS

    def format_entity_for_context(
        self, entity_type: str, ref: str, label: str, data: dict, **kwargs: Any
    ) -> list[str]:
        """Format entity data for Act context."""
        if entity_type == "player":
            return _format_player_data(ref, label, data)
        # Default: simple key-value
        return super().format_entity_for_context(entity_type, ref, label, data, **kwargs)

    def infer_table_from_record(self, record: dict) -> str | None:
        """Infer table name from record fields."""
        if not isinstance(record, dict):
            return None
        # Player: web_name is the giveaway
        if "web_name" in record or "element_type" in record:
            return "players"
        # Team: short_name + strength
        if "short_name" in record and "strength" in record:
            return "teams"
        # Fixture: home/away team IDs
        if "home_team_id" in record and "away_team_id" in record:
            return "fixtures"
        # Transfer plan: player_in + priority
        if "player_in_id" in record and "priority" in record:
            return "transfer_plans"
        # Transfer: player_in + player_out + gameweek
        if "player_in_id" in record and "player_out_id" in record:
            return "transfers"
        # Watchlist: player_id + target_price
        if "player_id" in record and "target_price" in record:
            return "watchlist"
        # Player GW: player_id + gameweek + total_points
        if "player_id" in record and "gameweek" in record and "total_points" in record:
            return "player_gameweeks"
        # Player snapshot: player_id + selected_by_percent
        if "player_id" in record and "selected_by_percent" in record:
            return "player_snapshots"
        # Squad: player_id + is_captain
        if "player_id" in record and "is_captain" in record:
            return "squads"
        # Manager link: manager_id + label
        if "manager_id" in record and "label" in record:
            return "manager_links"
        # League: league_id + name
        if "league_id" in record and "name" in record:
            return "leagues"
        return None

    def get_system_prompt(self) -> str:
        """Get FPL system prompt from prompts/system.md."""
        from pathlib import Path
        prompt_path = Path(__file__).parent / "prompts" / "system.md"
        try:
            return prompt_path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return (
                "You are Alfred FPL, a Fantasy Premier League assistant. "
                "You help managers make informed decisions about transfers, "
                "captain picks, squad selection, and league strategy using "
                "real FPL data."
            )

    def get_quick_write_confirmation(
        self, subdomain: str, count: int, action: str
    ) -> str | None:
        """FPL-specific write confirmations."""
        item_word = "item" if count == 1 else "items"
        if "add" in action.lower() or "create" in action.lower():
            if subdomain == "scouting":
                player_word = "player" if count == 1 else "players"
                return f"Added {count} {player_word} to your watchlist."
            elif subdomain == "market":
                plan_word = "transfer plan" if count == 1 else "transfer plans"
                return f"Created {count} {plan_word}."
            elif subdomain == "squad":
                return f"Linked {count} manager {item_word}."
        if "delete" in action.lower() or "remove" in action.lower():
            return f"Removed {count} {item_word}."
        return None

    def get_priority_fields(self) -> list[str]:
        """FPL-specific priority fields for record display."""
        return [
            "web_name", "short_name", "name", "label",
            "price", "total_points", "form", "position",
            "gameweek", "minutes", "goals_scored", "assists",
            "clean_sheets", "bonus", "selected_by_percent",
            "ict_index", "rank", "notes",
        ]

    def format_record_for_context(self, record: dict, table: str | None = None) -> str:
        """FPL-specific record formatting for Act prompt context."""
        from alfred_fpl.domain.formatters import format_record_for_context
        return format_record_for_context(record, table)

    def format_records_for_context(
        self, records: list[dict], table: str | None = None
    ) -> list[str]:
        """FPL-specific record list formatting for Act prompt context."""
        from alfred_fpl.domain.formatters import format_records_for_context
        return format_records_for_context(records, table)

    def format_records_for_reply(
        self, records: list[dict], table_type: str | None, indent: int = 2
    ) -> str | None:
        """FPL-specific record formatting for reply display."""
        # Delegate to generic formatter for MVP.
        # Future: custom player cards, fixture grids, etc.
        return None

    def get_item_tracking_keys(self) -> list[str]:
        """FPL keys for tracking items in result dicts."""
        return ["players", "teams", "squads", "fixtures", "transfers", "items"]

    # =========================================================================
    # Mode/Agent Registration
    # =========================================================================

    @property
    def bypass_modes(self) -> dict[str, type]:
        """No bypass modes for FPL MVP."""
        return {}

    @property
    def default_agent(self) -> str:
        """Default agent for single-agent mode."""
        return "main"

    @property
    def agents(self) -> list:
        """FPL agents -- empty for single-agent MVP."""
        return []

    @property
    def agent_router(self):
        """FPL router -- None for single-agent mode."""
        return None

    def get_payload_compilers(self) -> list:
        """No payload compilers for FPL MVP."""
        return []

    def get_understand_prompt_content(self) -> str:
        """FPL-specific Understand prompt content."""
        from alfred_fpl.domain.prompts.understand_content import UNDERSTAND_PROMPT_CONTENT
        return UNDERSTAND_PROMPT_CONTENT

    def get_think_prompt_content(self) -> str:
        """FPL-specific Think system prompt."""
        from alfred_fpl.domain.prompts.think_content import THINK_PROMPT_CONTENT
        return THINK_PROMPT_CONTENT

    def get_think_domain_context(self) -> str:
        """FPL domain context and philosophy for Think node."""
        from alfred_fpl.domain.prompts.think_injections import THINK_DOMAIN_CONTEXT
        return THINK_DOMAIN_CONTEXT

    def get_think_planning_guide(self) -> str:
        """FPL planning guide with subdomains, linked tables, etc."""
        from alfred_fpl.domain.prompts.think_injections import THINK_PLANNING_GUIDE
        return THINK_PLANNING_GUIDE

    def get_act_prompt_content(self, step_type: str) -> str:
        """FPL-specific full Act system prompt."""
        from alfred_fpl.domain.prompts.act_content import get_act_prompt
        return get_act_prompt(step_type)

    def get_act_prompt_injection(self, step_type: str) -> str:
        """FPL-specific Act prompt guidance."""
        from alfred_fpl.domain.prompts.act_injections import ACT_INJECTIONS
        return ACT_INJECTIONS.get(step_type, "")

    def get_reply_prompt_content(self) -> str:
        """FPL-specific Reply instructions."""
        from alfred_fpl.domain.prompts.reply_content import REPLY_PROMPT_CONTENT
        return REPLY_PROMPT_CONTENT

    def get_reply_subdomain_guide(self) -> str:
        """FPL subdomain formatting guide for Reply node."""
        from alfred_fpl.domain.prompts.reply_guide import REPLY_SUBDOMAIN_GUIDE
        return REPLY_SUBDOMAIN_GUIDE

    def get_router_prompt_injection(self) -> str:
        """FPL router content (empty for single-agent MVP)."""
        return ""

    def get_mode_llm_config(self) -> dict[str, dict]:
        """No bypass mode LLM configs for FPL MVP."""
        return {}

    def get_handoff_system_prompts(self) -> dict[str, str]:
        """No handoff prompts for FPL MVP (no bypass modes)."""
        return {}

    def get_handoff_result_model(self) -> type:
        """Get the FPL HandoffResult Pydantic model."""
        return _get_handoff_result_model()

    # =========================================================================
    # User Context (profile, dashboard, guidance)
    # =========================================================================

    async def get_user_profile(self, user_id: str) -> str:
        """Return formatted FPL user profile for prompt injection."""
        # Future: build from manager_links, preferences, etc.
        return ""

    async def get_domain_snapshot(self, user_id: str) -> str:
        """
        Return formatted FPL domain-state summary for Think node context.

        Queries gameweeks and manager_links to build session context so the
        LLM knows which GW is current and which managers are linked.
        Also populates the middleware bridge dicts for manager/league ID translation.
        """
        try:
            from alfred_fpl.db.client import get_client

            client = get_client()

            # Get current gameweek
            gw_resp = (
                client.table("gameweeks")
                .select("id, name, deadline_time, is_current, is_next, finished")
                .or_("is_current.eq.true,is_next.eq.true")
                .order("id")
                .limit(2)
                .execute()
            )
            gw_data = gw_resp.data if gw_resp.data else []

            # Get manager links for this user
            mgr_resp = (
                client.table("manager_links")
                .select("id, label, fpl_manager_id, is_primary, league_id")
                .eq("user_id", user_id)
                .limit(10)
                .execute()
            )
            mgr_data = mgr_resp.data if mgr_resp.data else []

            # --- Populate middleware bridges ---
            manager_bridge: dict[str, int] = {}
            league_bridge: dict[str, int] = {}
            primary_manager_id: int | None = None

            for mgr in mgr_data:
                uuid_id = mgr.get("id")
                fpl_id = mgr.get("fpl_manager_id")
                if uuid_id and fpl_id is not None:
                    manager_bridge[uuid_id] = fpl_id
                    if mgr.get("is_primary"):
                        primary_manager_id = fpl_id
                league_id = mgr.get("league_id")
                if uuid_id and league_id is not None:
                    league_bridge[uuid_id] = league_id

            middleware = self.get_crud_middleware()
            middleware.set_bridges(manager_bridge, league_bridge, primary_manager_id)
            logger.info(
                "FPL bridges populated: %d managers, %d leagues, primary=%s",
                len(manager_bridge), len(league_bridge), primary_manager_id,
            )

            # --- Build context markdown ---
            lines = ["## FPL Session Context"]

            # Gameweek info
            if gw_data:
                for gw in gw_data:
                    status = ""
                    if gw.get("is_current"):
                        status = " (CURRENT)"
                        if gw.get("finished"):
                            status = " (CURRENT - finished)"
                    elif gw.get("is_next"):
                        status = " (NEXT)"
                    deadline = gw.get("deadline_time", "unknown")
                    lines.append(
                        f"- {gw.get('name', 'GW?')}{status} "
                        f"| deadline: {deadline}"
                    )
            else:
                lines.append("- Gameweek data not yet loaded.")

            # Manager links
            if mgr_data:
                lines.append("")
                lines.append("### Linked Managers")
                for mgr in mgr_data:
                    primary_tag = " (PRIMARY)" if mgr.get("is_primary") else ""
                    lines.append(
                        f"- {mgr.get('label', 'Manager')}"
                        f"{primary_tag} "
                        f"(FPL ID: {mgr.get('fpl_manager_id', '?')})"
                    )
            else:
                lines.append("")
                lines.append(
                    "No FPL managers linked yet. "
                    "The user should provide their FPL manager ID."
                )

            return "\n".join(lines)

        except Exception as e:
            logger.warning(f"Failed to build FPL domain snapshot: {e}")
            return ""

    async def get_subdomain_guidance(self, user_id: str) -> dict[str, str]:
        """Return per-subdomain user guidance (empty for MVP)."""
        return {}

    # =========================================================================
    # Database Access
    # =========================================================================

    def get_db_adapter(self):
        """Return Supabase client as database adapter."""
        from alfred_fpl.db.client import get_client
        return get_client()


# =============================================================================
# Internal Helpers
# =============================================================================


def _format_player_data(ref: str, label: str, data: dict) -> list[str]:
    """Format player entity data for Act context with FPL-relevant fields."""
    lines = [f"### `{ref}`: {label} (player)"]

    # Core info
    meta_parts = []
    if data.get("team_id"):
        team_label = data.get("_team_id_label", data["team_id"])
        meta_parts.append(f"team: {team_label}")
    if data.get("position_id"):
        pos_label = data.get("_position_id_label", data["position_id"])
        meta_parts.append(f"pos: {pos_label}")
    if data.get("price") is not None:
        try:
            meta_parts.append(f"cost: {float(data['price']):.1f}m")
        except (TypeError, ValueError):
            meta_parts.append(f"cost: {data['price']}")
    if meta_parts:
        lines.append(f"  {' | '.join(meta_parts)}")

    # Performance
    perf_parts = []
    for field in ("total_points", "form", "points_per_game", "ict_index",
                   "selected_by_percent", "minutes"):
        val = data.get(field)
        if val is not None:
            perf_parts.append(f"{field}: {val}")
    if perf_parts:
        lines.append(f"  {' | '.join(perf_parts)}")

    # Status
    if data.get("status") and data["status"] != "a":
        lines.append(f"  STATUS: {data['status']} - {data.get('news', '')}")

    return lines


# Singleton instance
FPL_DOMAIN = FPLConfig()
