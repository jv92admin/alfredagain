"""
Alfred FPL - Configuration and settings.

FPLSettings extends CoreSettings with Supabase FPL project credentials
and FPL-specific development defaults.

Reads from ``fpl/.env`` first (FPL-specific vars), then falls back to the
root ``.env`` for shared vars (OPENAI_API_KEY, tracing, etc.).
"""

from functools import lru_cache

from alfred.config import CoreSettings
from pydantic_settings import SettingsConfigDict


class FPLSettings(CoreSettings):
    """
    FPL application settings.

    Extends CoreSettings with Supabase FPL credentials, session management,
    and FPL-specific development defaults.
    """

    model_config = SettingsConfigDict(
        env_file=("fpl/.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Supabase (FPL project -- separate from kitchen)
    supabase_fpl_url: str
    supabase_fpl_anon_key: str
    supabase_fpl_service_role_key: str

    # DB prompt logging (requires Supabase)
    alfred_log_to_db: bool = False
    alfred_log_keep_sessions: int = 4

    # Dev defaults -- used in CLI / tests when no auth context is available
    fpl_default_manager_id: int = 0
    fpl_default_league_id: int = 0
    fpl_default_rival_ids: str = ""  # comma-separated ints
    fpl_dev_user_id: str = ""

    # Session management
    session_active_timeout_minutes: int = 30
    session_expire_hours: int = 24


@lru_cache
def get_fpl_settings() -> FPLSettings:
    """Get cached FPLSettings instance."""
    return FPLSettings()


# Convenience singleton -- lazy loaded
class _SettingsProxy:
    """Lazy proxy for FPLSettings to avoid loading .env at import time."""

    _instance: FPLSettings | None = None

    def __getattr__(self, name: str):
        if self._instance is None:
            self._instance = get_fpl_settings()
        return getattr(self._instance, name)


fpl_settings = _SettingsProxy()
