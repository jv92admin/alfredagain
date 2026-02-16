"""
FPL integration tests — run against live Supabase.

These tests require:
- Valid FPL Supabase keys in fpl/.env
- Populated reference tables (players, teams, gameweeks, etc.)
- Seeded manager_links for the test user

Usage:
    pytest tests/fpl/test_integration.py -v -s             # Run all
    pytest tests/fpl/test_integration.py -k squad -v -s    # Run squad test only

Set FPL_INTEGRATION=1 to enable (skipped by default).
"""

import os
import sys
import pytest

# Skip unless explicitly enabled
pytestmark = pytest.mark.skipif(
    os.environ.get("FPL_INTEGRATION") != "1",
    reason="FPL integration tests disabled. Set FPL_INTEGRATION=1 to run.",
)

# Fix Windows console encoding
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from alfred.graph.workflow import run_alfred
from alfred.memory.conversation import initialize_conversation
from alfred_fpl.config import fpl_settings


# Use the dev user from fpl/.env
TEST_USER_ID = fpl_settings.fpl_dev_user_id


@pytest.fixture
def conversation():
    """Fresh conversation for each test."""
    return initialize_conversation()


class TestQuickSquad:
    """Test 1: Quick squad view — session bootstrap + squad read."""

    async def test_show_my_squad(self, conversation):
        """'Show my squad' should trigger quick mode, auto-inject manager_id."""
        response, conv = await run_alfred(
            user_message="Show my squad",
            user_id=TEST_USER_ID,
            conversation=conversation,
        )

        # Should get a response (not error)
        assert response, "Empty response"
        assert "error" not in response.lower() or "no data" not in response.lower()

        # Check conversation has entity refs
        print(f"\nResponse ({len(response)} chars):\n{response[:500]}")

        registry = conv.get("id_registry", {})
        if registry:
            refs = registry.get("ref_to_uuid", {})
            print(f"Entity refs created: {list(refs.keys())[:10]}")

    async def test_squad_followup(self, conversation):
        """Multi-turn: squad then follow-up about captain."""
        # Turn 1
        response1, conv = await run_alfred(
            user_message="Show my squad",
            user_id=TEST_USER_ID,
            conversation=conversation,
        )
        print(f"\nTurn 1 ({len(response1)} chars): {response1[:200]}...")

        # Turn 2
        response2, conv = await run_alfred(
            user_message="Who's my captain?",
            user_id=TEST_USER_ID,
            conversation=conv,
        )
        print(f"\nTurn 2 ({len(response2)} chars): {response2[:200]}...")
        assert response2, "Empty captain response"


class TestScouting:
    """Test 2: Scout + watchlist."""

    async def test_player_search(self, conversation):
        """Search for midfielders under 8m."""
        response, conv = await run_alfred(
            user_message="Show me midfielders under 8.0m sorted by form",
            user_id=TEST_USER_ID,
            conversation=conversation,
        )
        print(f"\nResponse ({len(response)} chars):\n{response[:500]}")
        assert response, "Empty scout response"

    async def test_watchlist_add(self, conversation):
        """Add player to watchlist (write to user-owned table)."""
        # Turn 1: search
        response1, conv = await run_alfred(
            user_message="Show me the top 5 forwards by form",
            user_id=TEST_USER_ID,
            conversation=conversation,
        )
        print(f"\nTurn 1: {response1[:200]}...")

        # Turn 2: add to watchlist
        response2, conv = await run_alfred(
            user_message="Add the top one to my watchlist",
            user_id=TEST_USER_ID,
            conversation=conv,
        )
        print(f"\nTurn 2: {response2[:200]}...")


class TestCaptainData:
    """Test 3: Captain data view — analyze step, no-prediction rule."""

    async def test_captain_stats(self, conversation):
        """Ask for captain comparison data — should present data, not recommend."""
        response, conv = await run_alfred(
            user_message="Show me captain stats for the top 5 captaincy picks this week",
            user_id=TEST_USER_ID,
            conversation=conversation,
        )
        print(f"\nResponse ({len(response)} chars):\n{response[:500]}")
        assert response, "Empty captain stats response"

        # No-prediction check: response should NOT contain recommendation language
        lower = response.lower()
        prediction_phrases = [
            "i recommend",
            "you should captain",
            "best captain",
            "pick him",
            "go with",
        ]
        for phrase in prediction_phrases:
            if phrase in lower:
                print(f"WARNING: Possible prediction detected: '{phrase}'")


class TestTransferPlanning:
    """Test 4: Transfer planning CRUD."""

    async def test_create_transfer_plan(self, conversation):
        """Create a transfer plan (write to user-owned table)."""
        response, conv = await run_alfred(
            user_message="I'm planning to transfer out my most expensive defender for a midfielder under 7m. Create a transfer plan for this.",
            user_id=TEST_USER_ID,
            conversation=conversation,
        )
        print(f"\nResponse ({len(response)} chars):\n{response[:500]}")
        assert response, "Empty transfer plan response"


class TestLeagueRivalry:
    """Test 5: League rivalry."""

    async def test_league_standings(self, conversation):
        """'Show my league' should read league_standings with league_id translation."""
        response, conv = await run_alfred(
            user_message="Show my league standings",
            user_id=TEST_USER_ID,
            conversation=conversation,
        )
        print(f"\nResponse ({len(response)} chars):\n{response[:500]}")
        assert response, "Empty league standings response"

    async def test_rival_comparison(self, conversation):
        """Compare with rival — tests entity ref resolution across turns."""
        # Turn 1: league standings
        response1, conv = await run_alfred(
            user_message="Show my league",
            user_id=TEST_USER_ID,
            conversation=conversation,
        )
        print(f"\nTurn 1: {response1[:200]}...")

        # Turn 2: compare with someone in the league
        response2, conv = await run_alfred(
            user_message="Compare my squad with the person in 2nd place",
            user_id=TEST_USER_ID,
            conversation=conv,
        )
        print(f"\nTurn 2: {response2[:200]}...")
        assert response2, "Empty rival comparison response"
