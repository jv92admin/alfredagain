"""
FPL-specific Act prompt injections.

Provides domain-specific examples and guidance that get appended
to the core Act prompts for each step type.
"""

READ_INJECTION = """\
## FPL-Specific Read Patterns

### Manager ID Scoping

For manager-scoped tables (squads, transfers, manager_seasons):
- **"My" requests:** Middleware auto-injects the user's primary manager_id. Just query normally.
- **Rival requests:** Use the manager ref in the filter. System translates.

| User says | Manager scope | Filter |
|-----------|--------------|--------|
| "My squad" | Auto-injected | `filters: []` (middleware handles it) |
| "Show mgr_3's team" | Explicit ref | `{"field": "manager_id", "op": "=", "value": "mgr_3"}` |
| "All league managers" | Multiple IDs | `{"field": "manager_id", "op": "in", "value": ["mgr_1", "mgr_2", ...]}` |

### Think Intent Examples

| Think said | You do |
|-----------|--------|
| "Read current squad" | Read squads — middleware injects manager_id + GW |
| "Read Salah's stats" | Read players `web_name ilike '%Salah%'` |
| "Read available midfielders under 8m" | Read players with position + price filters |
| "Read this GW fixtures" | Read fixtures filtered to current GW |
| "Read league standings" | Read league_standings — middleware handles scoping |

### GW-Aware Queries

Most FPL data is per-gameweek. Default to current GW unless the step specifies otherwise.

```json
{
  "table": "player_gameweeks",
  "filters": [
    {"field": "player_id", "op": "=", "value": "player_1"},
    {"field": "gameweek", "op": ">=", "value": 20},
    {"field": "gameweek", "op": "<=", "value": 25}
  ]
}
```

### FPL-Specific Notes

- Player names: use `web_name` field for display ("Salah", "Haaland")
- Team names: use `short_name` field for display ("ARS", "MCI")
- Position filtering: `position_id` maps to positions table (1=GKP, 2=DEF, 3=MID, 4=FWD)
- Price field: `price` is in millions (8.0 = £8.0m). Filter directly with decimal values.
- Status field: 'a' = available, 'i' = injured, 'd' = doubtful, 'u' = unavailable
- Use `limit` on players table reads — it has ~700 rows
"""

WRITE_INJECTION = """\
## FPL-Specific Write Patterns

### User-Owned Tables Only

Write operations are restricted to three tables:
- `watchlist` — scouting list (player_id, notes)
- `transfer_plans` — transfer intentions (player_in_id, player_out_id, gameweek)
- `manager_links` — tracked managers (fpl_manager_id, is_primary, label)

**All other FPL tables are READ-ONLY.** Never write to players, teams, squads, fixtures, etc.

### Watchlist Write Example

```json
{
  "tool": "db_create",
  "params": {
    "table": "watchlist",
    "data": {"player_id": "player_3", "notes": "Watching for price rise"}
  }
}
```

### Transfer Plan Write Example

```json
{
  "tool": "db_create",
  "params": {
    "table": "transfer_plans",
    "data": {
      "player_out_id": "player_5",
      "player_in_id": "player_8",
      "gameweek": 29
    }
  }
}
```
"""

ANALYZE_INJECTION = """\
## FPL-Specific Analysis Patterns

### Common FPL Analyses

- **Form Assessment:** Trend direction (up/down/flat), minutes stability, key stats
- **Differential Identification:** Unique players between two squads, form comparison
- **Fixture Run Assessment:** Per-player fixture difficulty mapping, easy/mixed/tough groups
- **GW Breakdown:** Points by player, captain return, bench points missed, vs GW average
- **Ownership Analysis:** Per-player counts across league, template vs differential classification
- **Value Trajectory:** Team value + bank trend, correlation with transfer timing

### The No-Prediction Rule

ANALYZE identifies patterns and contrasts. It NEVER:
- Recommends captains, transfers, or squad changes
- Predicts future points, goals, or clean sheets
- Ranks players by "expected" performance
- Says one option is "better" — it shows the data that differs

### Ask User Example

```json
{
  "action": "ask_user",
  "question": "I found 4 differentials between your squad and the leader's. Want me to compare them by form (last 5 GWs), fixture difficulty (next 5 GWs), or both?",
  "data": {
    "partial_analysis": {
      "differentials": 4,
      "your_unique": ["player_3", "player_7", "player_9", "player_11"],
      "rival_unique": ["player_4", "player_6", "player_8", "player_12"]
    }
  }
}
```
"""

GENERATE_INJECTION = """\
## FPL-Specific Generation Quality

### Artifact Generation

FPL generates structured artifacts, not freeform text:
- **ComparisonArtifact** — side-by-side player/squad comparisons
- **TableArtifact** — fixture grids, standings, ranked lists
- **ChartArtifact** — form trends, price movements, point distributions
- **SquadArtifact** — formation view with per-player stat cards

### Data Density

FPL managers think in numbers. Every artifact should be packed:
- Show form, points, price, xGI, ownership — not just names
- Include fixture difficulty, not just opponent names
- Show trends across GWs, not just current snapshot

### FPL Conventions

- `web_name` not full name ("Salah" not "Mohamed Salah")
- `short_name` not full team ("ARS" not "Arsenal")
- Prices in millions with one decimal (8.3m)
- Fixture difficulty 1-5 (1 = easiest)
- Position abbreviations (GKP, DEF, MID, FWD)

### Entity Tagging

Generated content refs use FPL artifact types:
- First comparison → `gen_comparison_1`
- First chart → `gen_chart_1`
- First squad board → `gen_squad_1`
- etc.

### No Opinions

- Highlight contrasts: "Salah leads on form (8.4 vs 6.8)"
- Don't prescribe: "Salah is the better pick"
- Show both sides fairly in every comparison
"""

# Map step type to injection content
ACT_INJECTIONS: dict[str, str] = {
    "read": READ_INJECTION,
    "write": WRITE_INJECTION,
    "analyze": ANALYZE_INJECTION,
    "generate": GENERATE_INJECTION,
}
