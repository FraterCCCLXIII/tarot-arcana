# Tarot Arcana — The Duel

A two-player, skill-based dueling card game played with **two standard 78-card tarot
decks** (one per player) — in the spirit of *Magic: The Gathering*, but every card already
exists in a tarot deck. Only the written rules are layered on top of the familiar 78 cards.

- **[GAME_DESIGN.md](GAME_DESIGN.md)** — full rules: elements, energy, card stats, the 22
  Major Arcana Invocations, turn structure, and combat.
- **[BALANCE_LOG.md](BALANCE_LOG.md)** — how the design was validated and tuned with data.

## The pitch

- **Suits are elements.** Wands = Fire (Haste), Swords = Air (Pierce), Cups = Water
  (Channel/lifegain), Pentacles = Earth (Ward + ramp).
- **Any card can be energy.** Each turn you may bury one card from hand as a *Font*. This
  removes TCG "mana screw/flood" luck — you always curve out, so wins come from decisions.
- **Major Arcana are spells** with bespoke written rules (removal, burn, buffs, card draw).
- **Numbered Minor Arcana are creatures**: a card of value `N` is an `N/N` for `ceil(N/2)`
  energy of its suit. Courts (Page/Knight/Queen/King) are premium units with abilities.

## Simulator

A pure-Python engine and two AIs prove the game is skill-based, not chance-based.

```bash
python simulate.py                 # validation suite (1000 games per matchup)
python simulate.py --games 2000    # more games
python simulate.py --demo --seed 3 # one fully-logged example game
```

Representative output:

```
[Skilled vs Naive]  Skilled 83.0%  Naive 17.0%   avg turns 12.5
[Skilled mirror]    P_a 49.2%  P_b 50.8%
[Naive mirror]      P_a 50.4%  P_b 49.6%
```

A heuristic ("skilled") AI beats a random ("naive") AI **83%** of the time, while mirror
matches stay ~50/50 — i.e. better play wins reliably and neither seat is favored.

## Web UI

A zero-dependency web app (stdlib HTTP server wrapping the engine) lets you:

- **Browse all 78 cards** in a Magic-style framed gallery with search and suit/type filters.
- **Watch an AI vs. AI duel** play out move-by-move with playback controls.
- **Play against the computer** — you're prompted for every meaningful decision
  (mulligan, channeling Fonts, plays, attackers, blockers).

```bash
python -m webapp.server          # then open http://localhost:8000
PORT=8910 python -m webapp.server # or pick another port
```

## Project layout

```
tarot_arcana/
  cards.py      # the 78-card deck: stats, costs, keywords, Major Arcana effects
  game.py       # rules engine: energy/Fonts, turns, combat, Invocation resolution
  ai.py         # SkilledPolicy / NaivePolicy / HumanPolicy
  serialize.py  # cards + live game state -> JSON for the UI
simulate.py     # runs the matchups and reports win rates / game length
webapp/
  server.py     # stdlib HTTP server: /api/cards, /api/watch, /api/new + /api/act
  static/       # index.html, styles.css, app.js (vanilla JS, no build step)
```

Requires **Python 3.10+** (standard library only — no dependencies).
