# Balance Log — Tarot Arcana

Data-driven record of how the rules were validated and tuned with `simulate.py`.
Each game alternates who is on the play, and both players use a full, identical 78-card
tarot deck (matching the premise that each player duels with their own tarot deck).

## Methodology

Three matchups, 1000 games each:

1. **Skilled vs Naive** — measures whether *skill beats chance*. If the heuristic AI
   crushes the random-ish AI, decisions matter more than luck.
2. **Skilled mirror** — measures *fairness* (first-player bias) and game length.
3. **Naive mirror** — sanity check that the engine is symmetric.

Targets: skilled win rate ≥ 65%, mirror ≈ 50/50, average length 8–14 turns.

## Iteration 0 — initial ruleset (current)

Run: `python simulate.py --games 1000`

| Matchup | Result | Avg turns |
|---------|--------|-----------|
| Skilled vs Naive | **Skilled 83.0%** / Naive 17.0% | 12.5 (median 12, max 29) |
| Skilled mirror | 49.2% / 50.8% | 12.8 |
| Naive mirror | 50.4% / 49.6% | 13.4 |

**Verdict:** PASS.
- Skill is strongly dominant (83% ≫ 65% target), yet not 100% — chance still has a small
  say (a naive player occasionally high-rolls an aggressive curve), which is healthy.
- Mirror matches are ~50/50, so there is no meaningful first-player advantage and no
  degenerate dominant line.
- Game length (~12 turns) sits in the sweet spot: long enough for sequencing, blocking,
  removal, and energy decisions to compound; short enough to stay tense.

### Rule adjustments made during this iteration

These were finalized while wiring the engine and are reflected in `GAME_DESIGN.md`:

- **Pentacles = ramp.** A Pentacles Font produces **2** energy (was "+1 via Ward"). Gives
  Earth a clean, on-theme resource identity without a fiddly tap-for-mana board ability.
- **Ward = bulwark.** The original "must be attacked through first" didn't map onto the
  defender-chooses-blocks combat model, so Ward became "takes 1 less combat damage when
  blocking." Pentacles stay the defensive wall, mechanically and thematically.
- **The Magician** grants +1 energy per Font *this turn* as a flexible wild burst (instead
  of a persistent per-Font modifier) to avoid refunding already-spent energy mid-turn.
- **The Tower** targets a single target for 5 (face or one unit) rather than free-form
  splitting — easier to reason about and to AI; still a premium removal/burn spell.

## How to reproduce

```bash
python simulate.py --games 1000      # validation suite (numbers above)
python simulate.py --demo --seed 3   # one fully-logged example game
```

## Future tuning knobs (if rebalancing)

- Starting Spirit (currently 20) — lower to speed up, raise to favor control.
- Familiar cost formula `ceil(N/2)` — flatten the curve if big Familiars over/under-perform.
- Court stat lines & King's "deal 2" — strongest single cards; watch their win-rate weight.
- Burn spell costs (Tower 5, World 6, Devil 3) — the main reach/closing tools.
