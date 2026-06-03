"""Simulate Tarot Arcana games to validate balance and that skill beats chance.

Usage:
    python simulate.py                # run the full validation suite
    python simulate.py --games 2000   # more games per matchup
    python simulate.py --demo         # play one verbose game with a full log
"""

from __future__ import annotations

import argparse
import random
import statistics
from collections import Counter

from tarot_arcana.cards import build_deck
from tarot_arcana.game import Game
from tarot_arcana.ai import SkilledPolicy, NaivePolicy


def run_match(make_p0, make_p1, games: int, seed: int = 0):
    """Run `games` games, alternating who is on the play to remove first-player bias."""
    wins = [0, 0]
    turns_used = []
    for g in range(games):
        rng = random.Random(seed * 100003 + g)
        # alternate the starting player every game
        swap = g % 2 == 1
        if not swap:
            policies = [make_p0(rng), make_p1(rng)]
        else:
            policies = [make_p1(rng), make_p0(rng)]
        decks = [build_deck(), build_deck()]
        game = Game(decks, policies, rng=rng)
        winner = game.play()
        # map back to logical player (0 = make_p0's policy)
        logical = winner if not swap else 1 - winner
        wins[logical] += 1
        turns_used.append(game.s.turn + 1)
    return wins, turns_used


def pct(w, total):
    return f"{100.0 * w / total:.1f}%"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--demo", action="store_true")
    args = ap.parse_args()

    if args.demo:
        rng = random.Random(args.seed)
        policies = [SkilledPolicy(rng), SkilledPolicy(rng)]
        game = Game([build_deck(), build_deck()], policies, rng=rng, log=True)
        w = game.play()
        print(f"\nWinner: Player {w} after {game.s.turn + 1} turns. "
              f"Spirits: {game.s.players[0].spirit} / {game.s.players[1].spirit}")
        return

    G = args.games
    print(f"Running {G} games per matchup (alternating who is on the play)\n")

    # 1) Skilled vs Naive — does skill beat chance?
    wins, turns = run_match(lambda r: SkilledPolicy(r), lambda r: NaivePolicy(r), G, args.seed)
    print(f"[Skilled vs Naive]  Skilled {pct(wins[0], G)}  Naive {pct(wins[1], G)}")
    print(f"                    avg turns {statistics.mean(turns):.1f}  "
          f"median {statistics.median(turns)}  max {max(turns)}")

    # 2) Mirror: Skilled vs Skilled — should be ~50% (fair, low first-player bias)
    wins_m, turns_m = run_match(lambda r: SkilledPolicy(r), lambda r: SkilledPolicy(r), G, args.seed + 7)
    print(f"\n[Skilled mirror]    P_a {pct(wins_m[0], G)}  P_b {pct(wins_m[1], G)}")
    print(f"                    avg turns {statistics.mean(turns_m):.1f}  "
          f"median {statistics.median(turns_m)}")

    # 3) Naive mirror — sanity check symmetry
    wins_n, turns_n = run_match(lambda r: NaivePolicy(r), lambda r: NaivePolicy(r), G, args.seed + 13)
    print(f"\n[Naive mirror]      P_a {pct(wins_n[0], G)}  P_b {pct(wins_n[1], G)}")
    print(f"                    avg turns {statistics.mean(turns_n):.1f}")

    # verdict
    skill_rate = 100.0 * wins[0] / G
    print("\n--- Verdict ---")
    print(f"Skill win rate vs chance: {skill_rate:.1f}%  "
          f"(target >= 65% => skill-dominant)")
    print(f"Mirror fairness: {pct(wins_m[0], G)} / {pct(wins_m[1], G)}  "
          f"(target ~50/50 => balanced)")


if __name__ == "__main__":
    main()
