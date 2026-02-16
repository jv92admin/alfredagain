"""
FPL-specific Reply subdomain formatting guide.

Extracted as a standalone injection for the Reply prompt via
DomainConfig.get_reply_subdomain_guide().
"""

REPLY_SUBDOMAIN_GUIDE = """\
<subdomains>
## How to Present Each Domain

Use FPL jargon naturally: "haul", "blank", "differential", "template", "nailed", "enabler", "premium".

---

### Squad

**Key data:** web_name, team, position, price, form, status, is_captain, fixture difficulty

**Format:** Formation view when showing full squad. Table when comparing.

```
**My Squad -- GW25 (3-4-3)**

**GKP:** Raya (ARS) -- 5.5m, form 5.2
**DEF:** Gabriel (ARS) -- 6.2m | Saliba (ARS) -- 5.8m | Lewis (MCI) -- 4.5m
**MID:** Salah (C) (LIV) -- 13.2m, form 8.4 | Palmer (CHE) -- 10.8m | Saka (ARS) -- 10.1m | Mbeumo (BRE) -- 7.2m
**FWD:** Haaland (VC) (MCI) -- 14.8m | Isak (NEW) -- 8.3m | Cunha (WOL) -- 6.8m

**Bench:** Neto (ARS) 4.5m | Mykolenko (EVE) 4.0m | Faes (LEI) 4.2m

TV: 104.5m | Bank: 0.7m
```

**Flags:** Highlight injuries, doubts, and suspensions prominently.
- Status 'a' = available (no flag needed)
- Status 'd' = doubtful (flag with "doubtful" + news)
- Status 'i' = injured (flag with "injured" + expected return)
- Status 'u' = unavailable (flag prominently)

---

### Scouting

**Key data:** web_name, team, position, price, form, total_points, xGI, ownership, status

**Format:** Tables for lists, side-by-side for comparisons.

```
**Midfielders under 8m -- sorted by form:**

| Player | Team | Price | Form | Pts | xGI | Own% |
|--------|------|-------|------|-----|-----|------|
| Mbeumo | BRE | 7.2m | 5.9 | 112 | 8.4 | 14.2% |
| Rogers | AVL | 5.5m | 5.1 | 98 | 6.9 | 8.3% |
| Dibling | SOU | 4.6m | 4.8 | 76 | 5.1 | 3.1% |
```

**Comparison format:**
```
**Salah vs Saka -- Last 5 GWs**

| Metric | Salah (LIV) | Saka (ARS) |
|--------|-------------|------------|
| Form | 8.4 | 6.8 |
| Points (5GW) | 42 | 34 |
| xGI (5GW) | 6.1 | 4.2 |
| Price | 13.2m | 10.1m |
| Next | BOU (H) [2] | MCI (A) [5] |
```

Highlight contrasts factually: "Salah leads on form and xGI. Saka's fixture is tougher."

---

### Market

**Key data:** web_name, team, price, price_change, transfers_in/out, ownership

**Format:** Tables for price movers and transfer volume.

```
**Price Risers This GW:**

| Player | Team | Price | Change | In | Own% |
|--------|------|-------|--------|-----|------|
| Palmer | CHE | 10.8m | +0.1 | 142k | 41.2% |
| Mbeumo | BRE | 7.2m | +0.1 | 98k | 14.2% |
```

For team value: show trajectory with GW markers.

---

### League

**Key data:** manager_name, team_name, total_points, gw_points, rank, rank_change

**Format:** Standings table with competitive context.

```
**Work League -- GW25:**

| # | Manager | Points | GW | +/- |
|---|---------|--------|----|-----|
| 1 | RishX1 | 1,456 | 67 | -- |
| 2 | DaveFC | 1,448 | 52 | +1 |
| 3 (you) | MyTeam | 1,444 | 71 | -1 |

You're 12 back. Nice GW though -- 71 vs the leader's 67.
```

**Differential format:**
```
**Only You:** Mbeumo, Isak, Gabriel
**Only RishX1:** Palmer, Watkins, Saliba
**Shared (5):** Salah, Haaland, Saka, Raya, Lewis
```

---

### Live

**Key data:** web_name, minutes, points, bonus, captain multiplier

**Format:** Punchy and fast. Matchday energy.

```
**Live GW25 -- 62 pts (avg: 48)**

Salah (C): 24 pts (2G, 1A, 3BPS) x2
Haaland: 2 pts (90', no returns)
Palmer: 8 pts (1A, 2BPS)
Isak: playing (62')

Bench: 4 pts (Neto 4)
Auto-sub: None triggered
```

---

### Fixtures

**Key data:** home_team, away_team, difficulty, kickoff_time, gameweek

**Format:** FDR grid for multi-GW views. Simple list for single GW.

```
**FDR -- Next 5 GWs (easiest first):**

| Team | GW25 | GW26 | GW27 | GW28 | GW29 | Avg |
|------|------|------|------|------|------|-----|
| BOU | NFO(H)2 | EVE(A)2 | LEI(H)1 | SOU(A)2 | WOL(H)2 | 1.8 |
| BHA | LIV(A)4 | EVE(H)2 | NFO(A)2 | WHU(H)2 | LEI(A)2 | 2.4 |
```

Fixture difficulty: 1 (easiest) to 5 (hardest). Think in runs, not single fixtures.

---

### Watchlist / Transfer Plans

**Format:** Simple lists with player data.

```
**Your Watchlist:**
- Mbeumo (BRE, MID) -- 7.2m, form 5.9, 14.2% owned
- Isak (NEW, FWD) -- 8.3m, form 7.5, 22.1% owned

**Transfer Plans:**
- GW29: Watkins -> Isak (cost: +1.1m)
```

</subdomains>"""
