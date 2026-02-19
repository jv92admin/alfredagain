"""
End-to-end translation chain test.

Exercises the full ref → UUID → integer path that spans 5 files:
  id_registry.py → crud.py → crud_middleware.py → __init__.py → schema.py

This is the most fragile path in the FPL domain. Any future change to entity
registration, CRUD dispatch, or middleware will need to pass this test.

Chain under test:
  1. translate_read_output: manager_links row → mgr_1 ref assigned
  2. translate_filters: mgr_1 → UUID (ref_to_uuid lookup)
  3. FPLMiddleware.pre_read: UUID → integer (manager_bridge lookup)
  4. Supabase receives integer manager_id in filter

See: docs/fpl/implementation-notes.md Note 33, Finding 3.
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
# Test data
# ---------------------------------------------------------------------------

MGR_PRIMARY_UUID = str(uuid.uuid4())
MGR_RIVAL_UUID = str(uuid.uuid4())

MANAGER_LINKS = [
    {
        "id": MGR_PRIMARY_UUID,
        "user_id": "uuid-user-1",
        "fpl_manager_id": 6578679,
        "is_primary": True,
        "label": "My Team",
        "league_id": 1486488,
    },
    {
        "id": MGR_RIVAL_UUID,
        "user_id": "uuid-user-1",
        "fpl_manager_id": 2901215,
        "is_primary": False,
        "label": "Rishwanth",
        "league_id": 1486488,
    },
]


def _make_registry(turn: int = 1):
    from alfred.core.id_registry import SessionIdRegistry
    reg = SessionIdRegistry(session_id="test-chain")
    reg.current_turn = turn
    return reg


# =========================================================================
# End-to-end chain: ref → UUID → integer
# =========================================================================


class TestTranslationChainEndToEnd:
    """Full 5-file chain: register entity → ref in filter → UUID → integer."""

    @pytest.mark.asyncio
    async def test_primary_manager_chain(self):
        """
        Chain: register manager_links → mgr_1 ref → filter with mgr_1 →
        translate_filters (mgr_1 → UUID) → middleware pre_read (UUID → 6578679).
        """
        from alfred_fpl.domain.crud_middleware import FPLMiddleware
        from alfred.tools.crud import DbReadParams, FilterClause

        # Step 1: Register manager entities via translate_read_output
        reg = _make_registry()
        translated = reg.translate_read_output(MANAGER_LINKS, "manager_links")

        # Verify refs assigned
        primary_ref = translated[0]["id"]
        rival_ref = translated[1]["id"]
        assert primary_ref.startswith("mgr_")
        assert rival_ref.startswith("mgr_")
        assert reg.ref_to_uuid[primary_ref] == MGR_PRIMARY_UUID
        assert reg.ref_to_uuid[rival_ref] == MGR_RIVAL_UUID

        # Step 2: Simulate LLM passing ref in a filter (what Act does)
        raw_filters = [{"field": "manager_id", "op": "=", "value": rival_ref}]

        # Step 3: translate_filters — ref → UUID
        translated_filters = reg.translate_filters(raw_filters)
        assert translated_filters[0]["value"] == MGR_RIVAL_UUID

        # Step 4: Middleware pre_read — UUID → integer
        mw = FPLMiddleware()
        mw.set_bridges(
            manager_bridge={MGR_PRIMARY_UUID: 6578679, MGR_RIVAL_UUID: 2901215},
            league_bridge={},
            primary_manager_id=6578679,
        )

        params = DbReadParams(
            table="squads",
            filters=[FilterClause(**translated_filters[0])],
        )
        result = await mw.pre_read(params, "uuid-user-1")

        # Step 5: Final value should be the integer FPL manager ID
        mgr_filters = [f for f in result.params.filters if f.field == "manager_id"]
        assert len(mgr_filters) == 1
        assert mgr_filters[0].value == 2901215  # Rival's integer ID

    @pytest.mark.asyncio
    async def test_auto_inject_when_no_filter(self):
        """
        Chain: no manager_id filter → middleware auto-injects primary integer.
        This is the "show my squad" path.
        """
        from alfred_fpl.domain.crud_middleware import FPLMiddleware
        from alfred.tools.crud import DbReadParams

        mw = FPLMiddleware()
        mw.set_bridges(
            manager_bridge={MGR_PRIMARY_UUID: 6578679},
            league_bridge={},
            primary_manager_id=6578679,
        )

        params = DbReadParams(table="squads", filters=[])
        result = await mw.pre_read(params, "uuid-user-1")

        mgr_filters = [f for f in result.params.filters if f.field == "manager_id"]
        assert len(mgr_filters) == 1
        assert mgr_filters[0].value == 6578679  # Primary auto-injected

    @pytest.mark.asyncio
    async def test_null_filter_stripped_then_auto_inject(self):
        """
        Chain: LLM passes null manager_id → middleware strips it →
        no filter present → auto-injects primary.
        """
        from alfred_fpl.domain.crud_middleware import FPLMiddleware
        from alfred.tools.crud import DbReadParams, FilterClause

        mw = FPLMiddleware()
        mw.set_bridges(
            manager_bridge={MGR_PRIMARY_UUID: 6578679},
            league_bridge={},
            primary_manager_id=6578679,
        )

        params = DbReadParams(
            table="squads",
            filters=[FilterClause(field="manager_id", op="=", value=None)],
        )
        result = await mw.pre_read(params, "uuid-user-1")

        mgr_filters = [f for f in result.params.filters if f.field == "manager_id"]
        assert len(mgr_filters) == 1
        assert mgr_filters[0].value == 6578679  # Null stripped, primary injected

    @pytest.mark.asyncio
    async def test_integer_passthrough(self):
        """
        Chain: Act passes raw integer manager_id (from entity context) →
        middleware sees non-UUID value → passes through unchanged.
        This is the path when Act reads manager_id from standings entities.
        """
        from alfred_fpl.domain.crud_middleware import FPLMiddleware
        from alfred.tools.crud import DbReadParams, FilterClause

        mw = FPLMiddleware()
        mw.set_bridges(
            manager_bridge={MGR_PRIMARY_UUID: 6578679},
            league_bridge={},
            primary_manager_id=6578679,
        )

        # Act saw manager_id: 2901215 in a standings entity and used it directly
        params = DbReadParams(
            table="squads",
            filters=[FilterClause(field="manager_id", op="=", value=2901215)],
        )
        result = await mw.pre_read(params, "uuid-user-1")

        mgr_filters = [f for f in result.params.filters if f.field == "manager_id"]
        assert len(mgr_filters) == 1
        assert mgr_filters[0].value == 2901215  # Integer passed through

    @pytest.mark.asyncio
    async def test_headline_columns_include_id(self):
        """
        Regression: HEADLINE_COLUMNS must include 'id' or translate_read_output
        crashes with UnboundLocalError. See implementation-notes Note 27.
        """
        from alfred_fpl.domain.crud_middleware import HEADLINE_COLUMNS

        for table, cols in HEADLINE_COLUMNS.items():
            assert "id" in cols, f"HEADLINE_COLUMNS['{table}'] must include 'id'"

    @pytest.mark.asyncio
    async def test_league_standings_not_manager_scoped(self):
        """
        Regression: league_standings must NOT be in MANAGER_SCOPED_TABLES.
        Auto-injecting manager_id filters league to user's row only.
        See implementation-notes Note 26.
        """
        from alfred_fpl.domain.crud_middleware import MANAGER_SCOPED_TABLES

        assert "league_standings" not in MANAGER_SCOPED_TABLES
