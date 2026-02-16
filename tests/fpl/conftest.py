"""
FPL test fixtures — FPL_DOMAIN registered, Supabase mocks available.

These fixtures enable testing alfred_fpl features that depend on
the FPL domain configuration and its entities.
"""

import os
import pytest
from unittest.mock import MagicMock

# Set test environment before importing alfred modules
os.environ["ALFRED_ENV"] = "development"
os.environ["ALFRED_USE_ADVANCED_MODELS"] = "false"

# Import alfred_fpl triggers FPL_DOMAIN registration
import alfred_fpl  # noqa: F401
from alfred.domain import register_domain
from alfred_fpl.domain import FPL_DOMAIN


@pytest.fixture(autouse=True)
def ensure_fpl_domain():
    """Ensure FPL_DOMAIN is registered for every FPL test."""
    register_domain(FPL_DOMAIN)
    yield


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_supabase():
    """Mock Supabase client for unit tests."""
    mock_client = MagicMock()

    mock_table = MagicMock()
    mock_table.select.return_value = mock_table
    mock_table.insert.return_value = mock_table
    mock_table.update.return_value = mock_table
    mock_table.delete.return_value = mock_table
    mock_table.eq.return_value = mock_table
    mock_table.or_.return_value = mock_table
    mock_table.order.return_value = mock_table
    mock_table.limit.return_value = mock_table
    mock_table.execute.return_value = MagicMock(data=[])

    mock_client.table.return_value = mock_table

    return mock_client


@pytest.fixture
def sample_players():
    """Sample FPL players for testing."""
    return [
        {
            "id": "p-1",
            "web_name": "Salah",
            "team_id": "t-liv",
            "position_id": "pos-mid",
            "price": 13.0,
            "total_points": 180,
            "form": "8.5",
            "status": "a",
            "selected_by_percent": "45.2",
        },
        {
            "id": "p-2",
            "web_name": "Haaland",
            "team_id": "t-mci",
            "position_id": "pos-fwd",
            "price": 14.5,
            "total_points": 165,
            "form": "7.2",
            "status": "a",
            "selected_by_percent": "62.1",
        },
        {
            "id": "p-3",
            "web_name": "Saka",
            "team_id": "t-ars",
            "position_id": "pos-mid",
            "price": 10.0,
            "total_points": 140,
            "form": "6.8",
            "status": "d",
            "news": "Knee - 75% chance of playing",
            "selected_by_percent": "38.7",
        },
    ]


@pytest.fixture
def sample_manager_links():
    """Sample manager links for testing bridge population."""
    return [
        {
            "id": "uuid-mgr-primary",
            "user_id": "uuid-user-1",
            "fpl_manager_id": 6578679,
            "is_primary": True,
            "label": "My Team",
            "league_id": 1486488,
        },
        {
            "id": "uuid-mgr-rival",
            "user_id": "uuid-user-1",
            "fpl_manager_id": 6655564,
            "is_primary": False,
            "label": "Rishwanth",
            "league_id": 1486488,
        },
    ]


@pytest.fixture
def sample_squad():
    """Sample squad data for testing."""
    return [
        {"id": "sq-1", "player_id": "p-1", "manager_id": 6578679, "gameweek": 25, "slot": 1, "multiplier": 2, "is_captain": True, "is_vice_captain": False},
        {"id": "sq-2", "player_id": "p-2", "manager_id": 6578679, "gameweek": 25, "slot": 2, "multiplier": 1, "is_captain": False, "is_vice_captain": True},
        {"id": "sq-3", "player_id": "p-3", "manager_id": 6578679, "gameweek": 25, "slot": 3, "multiplier": 1, "is_captain": False, "is_vice_captain": False},
    ]
