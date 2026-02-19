"""
Tests for FPL domain configuration.

Validates that FPLConfig correctly implements the DomainConfig protocol:
entities, subdomains, middleware, prompts, and formatting.
"""

import pytest
from alfred.domain import get_current_domain
from alfred_fpl.domain import FPL_DOMAIN, FPLConfig


class TestDomainRegistration:
    """Test that FPL domain registers and is accessible."""

    def test_domain_is_registered(self):
        domain = get_current_domain()
        assert domain.name == "fpl"

    def test_domain_is_fpl_config(self):
        domain = get_current_domain()
        assert isinstance(domain, FPLConfig)

    def test_singleton_identity(self):
        assert get_current_domain() is FPL_DOMAIN


class TestEntities:
    """Test entity definitions."""

    def test_entity_count(self):
        assert len(FPL_DOMAIN.entities) == 12

    def test_entity_keys_are_table_names(self):
        """Entity dict must be keyed by table name, not type_name."""
        for key, entity in FPL_DOMAIN.entities.items():
            assert key == entity.table, (
                f"Entity key '{key}' != table '{entity.table}'. "
                "Keys must be table names for _get_fk_fields() lookup."
            )

    def test_required_entities_present(self):
        required = {
            "players", "teams", "manager_links", "leagues",
            "squads", "player_gameweeks", "player_snapshots",
            "fixtures", "transfers", "transfer_plans", "watchlist",
            "league_standings",
        }
        assert required == set(FPL_DOMAIN.entities.keys())

    def test_player_entity(self):
        player = FPL_DOMAIN.entities["players"]
        assert player.type_name == "player"
        assert player.primary_field == "web_name"
        assert "team_id" in player.fk_fields
        assert "position_id" in player.fk_fields
        assert player.complexity == "high"

    def test_manager_entity(self):
        mgr = FPL_DOMAIN.entities["manager_links"]
        assert mgr.type_name == "mgr"
        assert mgr.primary_field == "label"
        assert mgr.fk_fields == []  # No UUID FKs


class TestSubdomains:
    """Test subdomain definitions."""

    def test_subdomain_count(self):
        assert len(FPL_DOMAIN.subdomains) == 6

    def test_required_subdomains_present(self):
        required = {"squad", "scouting", "market", "league", "live", "fixtures"}
        assert required == set(FPL_DOMAIN.subdomains.keys())

    def test_squad_subdomain(self):
        squad = FPL_DOMAIN.subdomains["squad"]
        assert squad.primary_table == "squads"
        assert "players" in squad.related_tables
        assert "teams" in squad.related_tables


class TestFKEnrichment:
    """Test FK enrichment map."""

    def test_fk_enrich_map_count(self):
        """7 UUID FK columns mapped."""
        assert len(FPL_DOMAIN.get_fk_enrich_map()) == 7

    def test_integer_fks_excluded(self):
        """manager_id and league_id are integers — must NOT be in the map."""
        fk_map = FPL_DOMAIN.get_fk_enrich_map()
        assert "manager_id" not in fk_map
        assert "league_id" not in fk_map

    def test_uuid_fks_present(self):
        fk_map = FPL_DOMAIN.get_fk_enrich_map()
        assert "team_id" in fk_map
        assert "player_id" in fk_map
        assert "home_team_id" in fk_map
        assert "away_team_id" in fk_map
        assert "position_id" in fk_map
        assert "player_in_id" in fk_map
        assert "player_out_id" in fk_map


class TestMiddleware:
    """Test CRUD middleware."""

    def test_middleware_exists(self):
        middleware = FPL_DOMAIN.get_crud_middleware()
        assert middleware is not None

    def test_middleware_is_singleton(self):
        """Middleware should be cached (bridge state must persist)."""
        mw1 = FPL_DOMAIN.get_crud_middleware()
        mw2 = FPL_DOMAIN.get_crud_middleware()
        assert mw1 is mw2

    def test_bridge_population(self, sample_manager_links):
        """set_bridges should populate manager and league bridges."""
        middleware = FPL_DOMAIN.get_crud_middleware()

        manager_bridge = {}
        league_bridge = {}
        primary = None
        for mgr in sample_manager_links:
            manager_bridge[mgr["id"]] = mgr["fpl_manager_id"]
            if mgr.get("league_id"):
                league_bridge[mgr["id"]] = mgr["league_id"]
            if mgr.get("is_primary"):
                primary = mgr["fpl_manager_id"]

        middleware.set_bridges(manager_bridge, league_bridge, primary)

        assert middleware._manager_bridge == {
            "uuid-mgr-primary": 6578679,
            "uuid-mgr-rival": 6655564,
        }
        assert middleware._primary_manager_id == 6578679

    def test_user_owned_tables(self):
        owned = FPL_DOMAIN.get_user_owned_tables()
        assert owned == {"manager_links", "watchlist", "transfer_plans"}


class TestPrompts:
    """Test prompt content methods return non-empty strings."""

    def test_system_prompt(self):
        result = FPL_DOMAIN.get_system_prompt()
        assert len(result) > 100

    def test_understand_prompt(self):
        result = FPL_DOMAIN.get_understand_prompt_content()
        assert len(result) > 1000

    def test_think_prompt(self):
        result = FPL_DOMAIN.get_think_prompt_content()
        assert len(result) > 1000

    def test_think_domain_context(self):
        result = FPL_DOMAIN.get_think_domain_context()
        assert len(result) > 100

    def test_think_planning_guide(self):
        result = FPL_DOMAIN.get_think_planning_guide()
        assert len(result) > 100

    def test_act_prompt_read(self):
        result = FPL_DOMAIN.get_act_prompt_content("read")
        assert len(result) > 1000

    def test_act_prompt_write(self):
        result = FPL_DOMAIN.get_act_prompt_content("write")
        assert len(result) > 1000

    def test_act_prompt_analyze(self):
        result = FPL_DOMAIN.get_act_prompt_content("analyze")
        assert len(result) > 1000

    def test_act_prompt_generate(self):
        result = FPL_DOMAIN.get_act_prompt_content("generate")
        assert len(result) > 1000

    def test_reply_prompt(self):
        result = FPL_DOMAIN.get_reply_prompt_content()
        assert len(result) > 1000

    def test_reply_subdomain_guide(self):
        result = FPL_DOMAIN.get_reply_subdomain_guide()
        assert len(result) > 100

    def test_persona_for_each_subdomain(self):
        for subdomain in FPL_DOMAIN.subdomains:
            result = FPL_DOMAIN.get_persona(subdomain, "read")
            assert len(result) > 50, f"Empty persona for {subdomain}"

    def test_examples_for_each_subdomain(self):
        for subdomain in FPL_DOMAIN.subdomains:
            result = FPL_DOMAIN.get_examples(subdomain, "read")
            assert len(result) > 0, f"Empty examples for {subdomain}"


class TestEntityProcessing:
    """Test entity type inference and label computation."""

    def test_infer_player(self):
        assert FPL_DOMAIN.infer_entity_type_from_artifact({"web_name": "Salah"}) == "player"

    def test_infer_team(self):
        assert FPL_DOMAIN.infer_entity_type_from_artifact({"short_name": "ARS", "strength": 5}) == "team"

    def test_infer_fixture(self):
        assert FPL_DOMAIN.infer_entity_type_from_artifact({"home_team_id": "t1", "away_team_id": "t2"}) == "fix"

    def test_infer_transfer_plan(self):
        assert FPL_DOMAIN.infer_entity_type_from_artifact(
            {"player_in_id": "p1", "player_out_id": "p2", "priority": 1}
        ) == "plan"

    def test_infer_watchlist(self):
        assert FPL_DOMAIN.infer_entity_type_from_artifact(
            {"player_id": "p1", "target_price": 8.0}
        ) == "watch"

    def test_compute_player_label(self):
        label = FPL_DOMAIN.compute_entity_label(
            {"web_name": "Salah", "team_id": "t1"}, "player", "player_1"
        )
        assert label == "Salah"

    def test_compute_team_label(self):
        label = FPL_DOMAIN.compute_entity_label(
            {"short_name": "LIV", "strength": 5}, "team", "team_1"
        )
        assert label == "LIV"

    def test_compute_manager_label(self):
        label = FPL_DOMAIN.compute_entity_label(
            {"label": "My Team", "fpl_manager_id": 123}, "mgr", "mgr_1"
        )
        assert label == "My Team"

    def test_fallback_label(self):
        label = FPL_DOMAIN.compute_entity_label({}, "unknown", "ref_1")
        assert label == "ref_1"


class TestSubdomainAliases:
    """Test natural language alias resolution."""

    def test_player_aliases(self):
        aliases = FPL_DOMAIN.get_subdomain_aliases()
        assert aliases["player"] == "scouting"
        assert aliases["stats"] == "scouting"

    def test_squad_aliases(self):
        aliases = FPL_DOMAIN.get_subdomain_aliases()
        assert aliases["my team"] == "squad"
        assert aliases["captain"] == "squad"
        assert aliases["bench"] == "squad"

    def test_league_aliases(self):
        aliases = FPL_DOMAIN.get_subdomain_aliases()
        assert aliases["rival"] == "league"
        assert aliases["standings"] == "league"

    def test_fixture_aliases(self):
        aliases = FPL_DOMAIN.get_subdomain_aliases()
        assert aliases["dgw"] == "fixtures"
        assert aliases["bgw"] == "fixtures"

    def test_live_aliases(self):
        aliases = FPL_DOMAIN.get_subdomain_aliases()
        assert aliases["gw"] == "live"
        assert aliases["bonus"] == "live"


class TestGraphWithFPL:
    """Test that the graph compiles with FPL domain active."""

    def test_graph_compiles(self):
        from alfred.graph.workflow import create_alfred_graph
        graph = create_alfred_graph()
        assert graph is not None

    def test_graph_has_expected_nodes(self):
        from alfred.graph.workflow import create_alfred_graph
        graph = create_alfred_graph()
        node_names = set(graph.nodes.keys())
        expected = {"understand", "think", "act", "reply"}
        assert expected.issubset(node_names), f"Missing nodes: {expected - node_names}"
