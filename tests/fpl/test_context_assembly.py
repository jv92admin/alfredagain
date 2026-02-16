"""
Phase 5C — Context Assembly Tests (Layer 2).

Tests that FPL entity state is assembled correctly into prompt context blocks.
No LLM calls, no network. Uses populated SessionIdRegistry from Layer 1 patterns.

Seam references are from docs/fpl/phase5-harness-testing.md.
"""

import os
import uuid
import pytest

os.environ["ALFRED_ENV"] = "development"
os.environ["ALFRED_USE_ADVANCED_MODELS"] = "false"

import alfred_fpl  # noqa: F401
from alfred.domain import register_domain
from alfred_fpl.domain import FPL_DOMAIN


@pytest.fixture(autouse=True)
def ensure_fpl_domain():
    register_domain(FPL_DOMAIN)
    yield


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

PLAYER_UUID = str(uuid.uuid4())
TEAM_UUID = str(uuid.uuid4())
POS_UUID = str(uuid.uuid4())


def _populated_registry(turn: int = 1):
    """Create a registry with FPL player data already translated."""
    from alfred.core.id_registry import SessionIdRegistry

    reg = SessionIdRegistry(session_id="test-ctx")
    reg.current_turn = turn

    # Simulate a db_read on players table
    players = [
        {
            "id": PLAYER_UUID,
            "web_name": "Salah",
            "team_id": TEAM_UUID,
            "position_id": POS_UUID,
            "price": 13.0,
            "total_points": 180,
            "status": "a",
        },
    ]
    reg.translate_read_output(players, "players")

    # Apply enrichment for the team FK
    team_ref = reg.uuid_to_ref[TEAM_UUID]
    reg.apply_enrichment({team_ref: "Liverpool"})

    return reg


def _make_state(registry, turn: int = 1):
    """Build a minimal AlfredState dict from a populated registry."""
    return {
        "id_registry": registry,
        "conversation": {},
        "current_turn": turn,
        "user_message": "Show my squad",
        "mode": "plan",
    }


# =========================================================================
# Seam C: Schema Context (get_subdomain_context)
# =========================================================================


class TestSchemaContextAssembly:
    """Seam C — get_subdomain_context() with FPL domain active."""

    def test_squad_context_has_field_enums(self):
        """Squad subdomain context should include field enums."""
        from alfred.tools.schema import get_subdomain_context
        ctx = get_subdomain_context("squad")
        # Squad should have slot, multiplier, or is_captain enums
        assert "slot" in ctx.lower() or "multiplier" in ctx.lower() or "captain" in ctx.lower()

    def test_squad_context_has_semantic_notes(self):
        """Squad subdomain context should include semantic notes."""
        from alfred.tools.schema import get_subdomain_context
        ctx = get_subdomain_context("squad")
        # Should have some domain-specific guidance
        assert len(ctx) > 100  # Not just the filter schema

    def test_all_subdomains_no_type_error(self):
        """All 6 subdomains should produce valid context without TypeError."""
        from alfred.tools.schema import get_subdomain_context
        subdomains = ["squad", "scouting", "market", "league", "live", "fixtures"]
        for sd in subdomains:
            ctx = get_subdomain_context(sd)
            assert isinstance(ctx, str), f"{sd} returned {type(ctx)}"
            # Should at least have the filter schema
            assert "filter" in ctx.lower() or "Filter" in ctx, f"{sd} missing filter schema"

    def test_subdomain_context_has_examples(self):
        """Subdomain context should include CRUD examples."""
        from alfred.tools.schema import get_subdomain_context
        ctx = get_subdomain_context("squad")
        # Should have CRUD example content (db_read patterns)
        assert "db_read" in ctx or "read" in ctx.lower()


# =========================================================================
# Seam D: Prompt Assembly (domain prompt methods)
# =========================================================================


class TestPromptContentWellFormed:
    """Seam D — domain prompt methods return well-formed content."""

    def test_all_prompt_methods_nonempty(self):
        """All prompt content methods should return non-empty strings."""
        methods = {
            "understand": FPL_DOMAIN.get_understand_prompt_content,
            "think": FPL_DOMAIN.get_think_prompt_content,
            "reply": FPL_DOMAIN.get_reply_prompt_content,
        }
        for name, method in methods.items():
            content = method()
            assert isinstance(content, str), f"{name} returned {type(content)}"
            assert len(content) > 100, f"{name} content too short ({len(content)} chars)"

    def test_act_prompt_per_step_type(self):
        """Act prompt should return content for all 4 step types."""
        for step_type in ("read", "write", "analyze", "generate"):
            content = FPL_DOMAIN.get_act_prompt_content(step_type)
            assert isinstance(content, str), f"act({step_type}) returned {type(content)}"
            assert len(content) > 100, f"act({step_type}) too short"

    def test_act_injection_per_step_type(self):
        """Act injection should return content for CRUD step types."""
        for step_type in ("read", "write", "analyze", "generate"):
            injection = FPL_DOMAIN.get_act_prompt_injection(step_type)
            assert isinstance(injection, str), f"injection({step_type}) returned {type(injection)}"

    def test_no_prediction_in_analyze(self):
        """Analyze prompt should contain no-prediction language."""
        content = FPL_DOMAIN.get_act_prompt_content("analyze")
        lower = content.lower()
        assert "predict" in lower or "recommend" in lower or "never" in lower, \
            "Analyze prompt missing no-prediction rule"

    def test_no_prediction_in_reply(self):
        """Reply prompt should contain no-prediction language."""
        content = FPL_DOMAIN.get_reply_prompt_content()
        lower = content.lower()
        assert "predict" in lower or "recommend" in lower or "never" in lower, \
            "Reply prompt missing no-prediction rule"

    def test_fpl_jargon_present(self):
        """At least some FPL jargon should appear in think/reply prompts."""
        think = FPL_DOMAIN.get_think_prompt_content().lower()
        reply = FPL_DOMAIN.get_reply_prompt_content().lower()
        combined = think + reply

        jargon = ["haul", "blank", "differential", "template", "nailed", "enabler", "premium"]
        found = [j for j in jargon if j in combined]
        assert len(found) >= 3, f"Only found {found} jargon terms in prompts"


# =========================================================================
# Seam E: Context Builders (registry state → prompt context)
# =========================================================================


class TestThinkContextWithFPLRefs:
    """Seam E — Think context correctly includes FPL entity refs."""

    def test_think_context_contains_player_ref(self):
        """Think context should show player_1 in entity section."""
        from alfred.context.builders import build_think_context

        reg = _populated_registry(turn=1)
        state = _make_state(reg, turn=1)
        ctx = build_think_context(state)
        formatted = ctx.format_entity_context()

        assert "player_1" in formatted
        assert "Salah" in formatted

    def test_think_context_shows_detail_level(self):
        """Think context should show summary/full detail level for players."""
        from alfred.context.builders import build_think_context

        reg = _populated_registry(turn=1)
        state = _make_state(reg, turn=1)
        ctx = build_think_context(state)
        formatted = ctx.format_entity_context()

        # Player was read without nested GW data → summary
        assert "summary" in formatted

    def test_think_context_shows_fk_enriched_label(self):
        """FK-enriched team ref should show team name, not just ref."""
        from alfred.context.builders import build_think_context

        reg = _populated_registry(turn=1)
        state = _make_state(reg, turn=1)
        ctx = build_think_context(state)
        formatted = ctx.format_entity_context()

        # The team was enriched to "Liverpool"
        team_ref = reg.uuid_to_ref[TEAM_UUID]
        assert team_ref in formatted
        assert "Liverpool" in formatted

    def test_think_context_expired_refs_not_in_active(self):
        """Refs from 5 turns ago should not appear in active section."""
        from alfred.context.builders import build_think_context

        reg = _populated_registry(turn=1)
        reg.current_turn = 5
        state = _make_state(reg, turn=5)
        ctx = build_think_context(state)
        formatted = ctx.format_entity_context()

        # player_1 was last referenced at turn 1, now at turn 5 (5-1=4 > 2)
        # Should NOT be in ACTIVE ENTITIES section
        assert "ACTIVE ENTITIES" not in formatted or "player_1" not in formatted.split("ACTIVE ENTITIES")[-1].split("Long Term")[0]
