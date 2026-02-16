"""
Phase 5B — Pipeline Harness Tests (Layer 1: Entity Management).

Tests the deterministic pipeline machinery with FPL domain data.
No LLM calls, no network. Hardcoded CRUD results fed through
SessionIdRegistry and middleware.

Seam references are from docs/fpl/phase5-harness-testing.md.
"""

import os
import uuid
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

os.environ["ALFRED_ENV"] = "development"
os.environ["ALFRED_USE_ADVANCED_MODELS"] = "false"

import alfred_fpl  # noqa: F401 — triggers domain registration
from alfred.domain import register_domain
from alfred_fpl.domain import FPL_DOMAIN


@pytest.fixture(autouse=True)
def ensure_fpl_domain():
    """Register FPL_DOMAIN before each test."""
    register_domain(FPL_DOMAIN)
    yield


# ---------------------------------------------------------------------------
# Test data — hardcoded CRUD results (simulates what db_read returns)
# ---------------------------------------------------------------------------

TEAM_LIV_UUID = str(uuid.uuid4())
TEAM_MCI_UUID = str(uuid.uuid4())
TEAM_ARS_UUID = str(uuid.uuid4())
POS_MID_UUID = str(uuid.uuid4())
POS_FWD_UUID = str(uuid.uuid4())

PLAYER_UUIDS = [str(uuid.uuid4()) for _ in range(5)]

HARDCODED_PLAYERS = [
    {
        "id": PLAYER_UUIDS[0],
        "web_name": "Salah",
        "team_id": TEAM_LIV_UUID,
        "position_id": POS_MID_UUID,
        "price": 13.0,
        "total_points": 180,
        "form": "8.5",
        "status": "a",
    },
    {
        "id": PLAYER_UUIDS[1],
        "web_name": "Haaland",
        "team_id": TEAM_MCI_UUID,
        "position_id": POS_FWD_UUID,
        "price": 14.5,
        "total_points": 165,
        "form": "7.2",
        "status": "a",
    },
    {
        "id": PLAYER_UUIDS[2],
        "web_name": "Saka",
        "team_id": TEAM_ARS_UUID,
        "position_id": POS_MID_UUID,
        "price": 10.0,
        "total_points": 140,
        "form": "6.8",
        "status": "d",
    },
]

TEAM_UUID = str(uuid.uuid4())
HARDCODED_TEAMS = [
    {"id": TEAM_UUID, "short_name": "LIV", "name": "Liverpool"},
]

SQUAD_UUIDS = [str(uuid.uuid4()) for _ in range(3)]
HARDCODED_SQUADS = [
    {
        "id": SQUAD_UUIDS[0],
        "player_id": PLAYER_UUIDS[0],
        "manager_id": 6578679,
        "gameweek": 25,
        "slot": 1,
    },
    {
        "id": SQUAD_UUIDS[1],
        "player_id": PLAYER_UUIDS[1],
        "manager_id": 6578679,
        "gameweek": 25,
        "slot": 2,
    },
]

# Manager bridge data (UUID → integer)
MGR_PRIMARY_UUID = str(uuid.uuid4())
MGR_RIVAL_UUID = str(uuid.uuid4())
MANAGER_BRIDGE = {MGR_PRIMARY_UUID: 6578679, MGR_RIVAL_UUID: 6655564}
LEAGUE_BRIDGE = {}
PRIMARY_MANAGER_ID = 6578679


def _make_registry(turn: int = 1):
    """Create a fresh SessionIdRegistry at the given turn."""
    from alfred.core.id_registry import SessionIdRegistry
    reg = SessionIdRegistry(session_id="test-session")
    reg.current_turn = turn
    return reg


# =========================================================================
# Seam A: Entity Registration
# =========================================================================


class TestPlayerRefAssignment:
    """Seam A — CRUD results → SessionIdRegistry ref assignment."""

    def test_player_refs_assigned_sequentially(self):
        """3 player rows → player_1, player_2, player_3."""
        reg = _make_registry()
        translated = reg.translate_read_output(HARDCODED_PLAYERS, "players")

        assert len(translated) == 3
        assert translated[0]["id"] == "player_1"
        assert translated[1]["id"] == "player_2"
        assert translated[2]["id"] == "player_3"

    def test_uuids_never_in_output(self):
        """No raw UUIDs should appear in translated id fields."""
        reg = _make_registry()
        translated = reg.translate_read_output(HARDCODED_PLAYERS, "players")

        for row in translated:
            assert not row["id"].startswith(PLAYER_UUIDS[0][:8])
            # Verify UUID format is gone
            assert "_" in row["id"]  # refs have underscores (player_1)

    def test_uuid_to_ref_bidirectional(self):
        """Registry maintains bidirectional UUID ↔ ref mapping."""
        reg = _make_registry()
        reg.translate_read_output(HARDCODED_PLAYERS, "players")

        for i, puuid in enumerate(PLAYER_UUIDS[:3]):
            ref = f"player_{i + 1}"
            assert reg.ref_to_uuid[ref] == puuid
            assert reg.uuid_to_ref[puuid] == ref

    def test_reread_same_uuid_keeps_ref(self):
        """Reading the same UUID twice should return the same ref."""
        reg = _make_registry()
        reg.translate_read_output(HARDCODED_PLAYERS[:1], "players")
        assert reg.uuid_to_ref[PLAYER_UUIDS[0]] == "player_1"

        # Read the same player again
        result = reg.translate_read_output(HARDCODED_PLAYERS[:1], "players")
        assert result[0]["id"] == "player_1"  # Same ref, not player_2


class TestTeamRefAssignment:
    """Seam A — team entity refs."""

    def test_team_refs_have_correct_type(self):
        """Teams should get team_N refs."""
        reg = _make_registry()
        translated = reg.translate_read_output(HARDCODED_TEAMS, "teams")

        assert translated[0]["id"] == "team_1"
        assert reg.ref_types["team_1"] == "team"


class TestEntityLabelComputation:
    """Seam A — domain.compute_entity_label() for each entity type."""

    def test_player_label_is_web_name(self):
        """Players should use web_name as label."""
        reg = _make_registry()
        reg.translate_read_output(HARDCODED_PLAYERS, "players")

        assert reg.ref_labels["player_1"] == "Salah"
        assert reg.ref_labels["player_2"] == "Haaland"
        assert reg.ref_labels["player_3"] == "Saka"

    def test_team_label_is_short_name(self):
        """Teams should use short_name as label."""
        reg = _make_registry()
        reg.translate_read_output(HARDCODED_TEAMS, "teams")

        assert reg.ref_labels["team_1"] == "LIV"


class TestFKEnrichmentQueued:
    """Seam A — FK fields trigger lazy registration + enrichment queue."""

    def test_team_id_fk_creates_team_ref(self):
        """player.team_id (UUID FK) should lazy-register a team ref."""
        reg = _make_registry()
        translated = reg.translate_read_output(HARDCODED_PLAYERS[:1], "players")

        # team_id should now be a ref, not a UUID
        team_ref = translated[0]["team_id"]
        assert team_ref.startswith("team_")
        assert reg.ref_to_uuid[team_ref] == TEAM_LIV_UUID

    def test_position_id_fk_creates_position_ref(self):
        """player.position_id (UUID FK) should lazy-register a position ref."""
        reg = _make_registry()
        translated = reg.translate_read_output(HARDCODED_PLAYERS[:1], "players")

        pos_ref = translated[0]["position_id"]
        # position_id maps to "positions" table → type should be derived
        assert reg.ref_to_uuid[pos_ref] == POS_MID_UUID

    def test_fk_enrichment_queue_populated(self):
        """Lazy-registered FK refs should be queued for name enrichment."""
        reg = _make_registry()
        reg.translate_read_output(HARDCODED_PLAYERS[:1], "players")

        # Check enrichment queue has entries for team and position
        assert len(reg._lazy_enrich_queue) >= 1
        # At least team should be queued (from get_fk_enrich_map)
        team_ref = reg.uuid_to_ref[TEAM_LIV_UUID]
        assert team_ref in reg._lazy_enrich_queue

    def test_fk_enrichment_applied(self):
        """apply_enrichment() should update ref labels from placeholder to real name."""
        reg = _make_registry()
        reg.translate_read_output(HARDCODED_PLAYERS[:1], "players")

        team_ref = reg.uuid_to_ref[TEAM_LIV_UUID]
        # Before enrichment: label is the ref itself (placeholder)
        assert reg.ref_labels[team_ref] == team_ref

        # Apply enrichment (simulates what CRUD layer does after querying team names)
        reg.apply_enrichment({team_ref: "Liverpool"})
        assert reg.ref_labels[team_ref] == "Liverpool"

    def test_same_fk_uuid_reuses_ref(self):
        """Two players on same team should share the team ref."""
        reg = _make_registry()
        # Both players have team_id = TEAM_MCI_UUID... but only Haaland does.
        # Use two players with same team_id
        players_same_team = [
            {"id": str(uuid.uuid4()), "web_name": "Foden", "team_id": TEAM_MCI_UUID,
             "position_id": POS_MID_UUID, "price": 9.5},
            {"id": str(uuid.uuid4()), "web_name": "Haaland", "team_id": TEAM_MCI_UUID,
             "position_id": POS_FWD_UUID, "price": 14.5},
        ]
        translated = reg.translate_read_output(players_same_team, "players")

        # Same team UUID → same ref
        assert translated[0]["team_id"] == translated[1]["team_id"]


class TestDetailLevelDetection:
    """Seam A — domain.detect_detail_level() for FPL entities."""

    def test_player_summary_level(self):
        """Player without nested GW data should be 'summary'."""
        reg = _make_registry()
        reg.translate_read_output(HARDCODED_PLAYERS[:1], "players")

        tracking = reg.ref_detail_tracking.get("player_1", {})
        assert tracking.get("level") == "summary"

    def test_player_full_level(self):
        """Player with player_gameweeks nested data should be 'full'."""
        reg = _make_registry()
        full_player = {**HARDCODED_PLAYERS[0], "player_gameweeks": [{"id": str(uuid.uuid4()), "gw": 25}]}
        reg.translate_read_output([full_player], "players")

        tracking = reg.ref_detail_tracking.get("player_1", {})
        assert tracking.get("level") == "full"

    def test_non_player_no_detail_tracking(self):
        """Non-player entities should have no detail tracking."""
        reg = _make_registry()
        reg.translate_read_output(HARDCODED_TEAMS, "teams")

        assert "team_1" not in reg.ref_detail_tracking


# =========================================================================
# Seam B: Middleware Dispatch
# =========================================================================


class TestMiddlewareManagerTranslation:
    """Seam B — FPLMiddleware translates UUID manager_id → integer."""

    @pytest.mark.asyncio
    async def test_manager_uuid_translated_to_integer(self):
        """pre_read should translate manager_id UUID filter to integer."""
        from alfred_fpl.domain.crud_middleware import FPLMiddleware
        from alfred.tools.crud import DbReadParams, FilterClause

        mw = FPLMiddleware()
        mw.set_bridges(MANAGER_BRIDGE, LEAGUE_BRIDGE, PRIMARY_MANAGER_ID)

        params = DbReadParams(
            table="squads",
            filters=[FilterClause(field="manager_id", op="=", value=MGR_PRIMARY_UUID)],
        )

        result = await mw.pre_read(params, "test-user-id")
        # The manager_id filter should now have the integer value
        manager_filters = [f for f in result.params.filters if f.field == "manager_id"]
        assert len(manager_filters) == 1
        assert manager_filters[0].value == 6578679

    @pytest.mark.asyncio
    async def test_auto_inject_primary_manager(self):
        """Reads on manager-scoped tables without manager_id should inject primary."""
        from alfred_fpl.domain.crud_middleware import FPLMiddleware
        from alfred.tools.crud import DbReadParams

        mw = FPLMiddleware()
        mw.set_bridges(MANAGER_BRIDGE, LEAGUE_BRIDGE, PRIMARY_MANAGER_ID)

        params = DbReadParams(
            table="squads",
            filters=[],  # No manager_id filter
        )

        result = await mw.pre_read(params, "test-user-id")
        # Primary manager_id should be auto-injected
        manager_filters = [f for f in result.params.filters if f.field == "manager_id"]
        assert len(manager_filters) == 1
        assert manager_filters[0].value == PRIMARY_MANAGER_ID

    @pytest.mark.asyncio
    async def test_default_limit_on_large_tables(self):
        """Large reference tables should get default limit of 50."""
        from alfred_fpl.domain.crud_middleware import FPLMiddleware
        from alfred.tools.crud import DbReadParams

        mw = FPLMiddleware()
        mw.set_bridges(MANAGER_BRIDGE, LEAGUE_BRIDGE, PRIMARY_MANAGER_ID)

        params = DbReadParams(
            table="players",
            filters=[],
            limit=None,  # No explicit limit
        )

        result = await mw.pre_read(params, "test-user-id")
        assert result.params.limit is not None
        assert result.params.limit <= 50


class TestUserOwnedAutoScope:
    """Seam B — user-owned tables auto-scoped with user_id."""

    def test_user_owned_tables_defined(self):
        """FPL should declare 3 user-owned tables."""
        tables = FPL_DOMAIN.get_user_owned_tables()
        assert "manager_links" in tables
        assert "watchlist" in tables
        assert "transfer_plans" in tables

    def test_non_user_owned_excluded(self):
        """Reference tables should NOT be user-owned."""
        tables = FPL_DOMAIN.get_user_owned_tables()
        assert "players" not in tables
        assert "teams" not in tables
        assert "fixtures" not in tables


# =========================================================================
# Seam F: Entity Lifecycle (multi-turn)
# =========================================================================


class TestMultiTurnRefPersistence:
    """Seam F — refs persist across turns within recency window."""

    def test_refs_persist_to_next_turn(self):
        """Player refs from turn 1 should be accessible in turn 2."""
        reg = _make_registry(turn=1)
        reg.translate_read_output(HARDCODED_PLAYERS[:1], "players")

        # Advance to turn 2
        reg.current_turn = 2
        # The ref should still resolve
        assert "player_1" in reg.ref_to_uuid
        assert reg.ref_to_uuid["player_1"] == PLAYER_UUIDS[0]

    def test_refs_in_active_within_window(self):
        """Refs from within turns_window should appear in recent list."""
        reg = _make_registry(turn=1)
        reg.translate_read_output(HARDCODED_PLAYERS[:1], "players")

        # Turn 2: within window (turns_window=2, current_turn - last_ref <= 2)
        reg.current_turn = 2
        recent, retained = reg.get_active_entities(turns_window=2)
        assert "player_1" in recent

    def test_data_ref_outside_window(self):
        """Refs not touched for >turns_window turns should leave recent list."""
        reg = _make_registry(turn=1)
        reg.translate_read_output(HARDCODED_PLAYERS[:1], "players")

        # Turn 4: outside window (4 - 1 = 3 > 2)
        reg.current_turn = 4
        recent, retained = reg.get_active_entities(turns_window=2)
        assert "player_1" not in recent

    def test_ref_still_in_registry_after_window(self):
        """Expired refs leave the active list but stay in the registry for re-use."""
        reg = _make_registry(turn=1)
        reg.translate_read_output(HARDCODED_PLAYERS[:1], "players")

        reg.current_turn = 10  # Way past window
        # Not active
        recent, retained = reg.get_active_entities(turns_window=2)
        assert "player_1" not in recent
        # But still in registry (can be re-read)
        assert "player_1" in reg.ref_to_uuid

    def test_reread_refreshes_recency(self):
        """Re-reading a player in a later turn refreshes ref_turn_last_ref."""
        reg = _make_registry(turn=1)
        reg.translate_read_output(HARDCODED_PLAYERS[:1], "players")
        assert reg.ref_turn_last_ref["player_1"] == 1

        # Turn 5: re-read the same player
        reg.current_turn = 5
        reg.translate_read_output(HARDCODED_PLAYERS[:1], "players")
        assert reg.ref_turn_last_ref["player_1"] == 5

        # Should now be active again
        reg.current_turn = 6
        recent, _ = reg.get_active_entities(turns_window=2)
        assert "player_1" in recent


class TestFKLazyRegistration:
    """Seam F — FK refs created on first encounter, reused thereafter."""

    def test_fk_ref_created_on_first_read(self):
        """First read of player with team_id FK creates a team ref."""
        reg = _make_registry()
        reg.translate_read_output(HARDCODED_PLAYERS[:1], "players")

        # team_id FK should have created a team ref
        assert TEAM_LIV_UUID in reg.uuid_to_ref
        team_ref = reg.uuid_to_ref[TEAM_LIV_UUID]
        assert reg.ref_actions[team_ref] == "linked"

    def test_fk_ref_reused_on_second_read(self):
        """Second read with same team_id FK should reuse the team ref."""
        reg = _make_registry()
        result1 = reg.translate_read_output(HARDCODED_PLAYERS[:1], "players")
        team_ref_1 = result1[0]["team_id"]

        # Read a different player with a different team
        result2 = reg.translate_read_output(HARDCODED_PLAYERS[1:2], "players")
        team_ref_2 = result2[0]["team_id"]

        # Different teams → different refs
        assert team_ref_1 != team_ref_2

        # Now re-read first player — should still use team_ref_1
        result3 = reg.translate_read_output(HARDCODED_PLAYERS[:1], "players")
        assert result3[0]["team_id"] == team_ref_1

    def test_direct_team_read_merges_with_fk_ref(self):
        """If a team was lazy-registered via FK, then read directly, same ref is used."""
        reg = _make_registry()
        # FK lazy-registers the team
        reg.translate_read_output(HARDCODED_PLAYERS[:1], "players")
        team_ref = reg.uuid_to_ref[TEAM_LIV_UUID]

        # Now read the team directly
        direct_team = [{"id": TEAM_LIV_UUID, "short_name": "LIV", "name": "Liverpool"}]
        result = reg.translate_read_output(direct_team, "teams")

        # Should reuse the same ref, now with a proper label
        assert result[0]["id"] == team_ref
        assert reg.ref_labels[team_ref] == "LIV"
        # Action should be upgraded from "linked" to "read"
        assert reg.ref_actions[team_ref] == "read"


# =========================================================================
# Seam A+B: table_to_type / type_to_table consistency
# =========================================================================


class TestTypeMappingConsistency:
    """Seam A — bidirectional type ↔ table mapping."""

    def test_table_to_type_all_entities(self):
        """Every FPL entity table should map to a type."""
        mapping = FPL_DOMAIN.table_to_type
        assert mapping["players"] == "player"
        assert mapping["teams"] == "team"
        assert mapping["squads"] == "squad"

    def test_type_to_table_all_entities(self):
        """Every FPL entity type should map back to its table."""
        mapping = FPL_DOMAIN.type_to_table
        assert mapping["player"] == "players"
        assert mapping["team"] == "teams"
        assert mapping["squad"] == "squads"

    def test_bidirectional_consistency(self):
        """table_to_type and type_to_table should be exact inverses."""
        t2t = FPL_DOMAIN.table_to_type
        tt2 = FPL_DOMAIN.type_to_table
        for table, etype in t2t.items():
            assert tt2[etype] == table, f"type_to_table[{etype}] != {table}"
