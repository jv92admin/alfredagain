"""
FPL-specific Router prompt content.

Provides the agent routing table for FPL domain. Currently single-agent
(all FPL queries go to the same pipeline), but structured for future
expansion if specialized agents are added.
"""

ROUTER_CONTENT = """\
## Agents Available

| Agent | Handles | Examples |
|-------|---------|----------|
| `fpl` | Squad, scouting, market, league, live scores, fixtures | "Show my squad", "Compare Salah and Saka", "Who's rising in price?" |

**Default to `fpl`** for all Fantasy Premier League queries."""
