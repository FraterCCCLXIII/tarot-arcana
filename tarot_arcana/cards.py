"""Card definitions for Tarot Arcana.

A full 78-card tarot deck is generated from these rules. Each card is one of three
types: a numbered Familiar, a Court, or an Invocation (Major Arcana). Stats and costs
follow the formulas in GAME_DESIGN.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from math import ceil
from typing import Optional


class Suit(Enum):
    WANDS = "Wands"        # Fire  -> Haste
    SWORDS = "Swords"      # Air   -> Pierce
    CUPS = "Cups"          # Water -> Channel
    PENTACLES = "Pentacles"  # Earth -> Ward
    MAJOR = "Major"        # Major Arcana -> Wild energy


class CardType(Enum):
    FAMILIAR = "Familiar"
    COURT = "Court"
    INVOCATION = "Invocation"


# Suit -> keyword carried by every Familiar/Court of that suit.
SUIT_KEYWORD = {
    Suit.WANDS: "Haste",
    Suit.SWORDS: "Pierce",
    Suit.CUPS: "Channel",
    Suit.PENTACLES: "Ward",
}

COURT_RANKS = ["Page", "Knight", "Queen", "King"]

# Court stat lines: rank -> (cost, attack, health, ability)
COURT_STATS = {
    "Page":   (2, 2, 3, "Scout"),
    "Knight": (3, 4, 3, "Charge"),
    "Queen":  (4, 3, 6, "Patron"),
    "King":   (5, 6, 6, "Sovereign"),
}


@dataclass(frozen=True)
class Card:
    """An immutable card definition (the printed card).

    Mutable per-game state lives on ``Permanent`` in game.py, not here.
    """

    name: str
    card_type: CardType
    suit: Suit
    cost: int
    # Familiar/Court combat stats (0 for invocations)
    attack: int = 0
    health: int = 0
    keyword: Optional[str] = None
    # Court ability tag, or Major Arcana effect tag
    ability: Optional[str] = None
    # Major Arcana roman value (for ordering/flavor); pip value for minors
    value: int = 0

    @property
    def is_unit(self) -> bool:
        return self.card_type in (CardType.FAMILIAR, CardType.COURT)

    def energy_color(self) -> Suit:
        """Element produced when this card is used as a Font."""
        return self.suit

    def __repr__(self) -> str:  # concise for logs
        if self.is_unit:
            return f"{self.name}({self.attack}/{self.health},c{self.cost})"
        return f"{self.name}(inv,c{self.cost})"


def _familiar(suit: Suit, n: int) -> Card:
    names = {1: "Ace", 2: "Two", 3: "Three", 4: "Four", 5: "Five",
             6: "Six", 7: "Seven", 8: "Eight", 9: "Nine", 10: "Ten"}
    return Card(
        name=f"{names[n]} of {suit.value}",
        card_type=CardType.FAMILIAR,
        suit=suit,
        cost=ceil(n / 2),
        attack=n,
        health=n,
        keyword=SUIT_KEYWORD[suit],
        value=n,
    )


def _court(suit: Suit, rank: str) -> Card:
    cost, atk, hp, ability = COURT_STATS[rank]
    return Card(
        name=f"{rank} of {suit.value}",
        card_type=CardType.COURT,
        suit=suit,
        cost=cost,
        attack=atk,
        health=hp,
        keyword=SUIT_KEYWORD[suit],
        ability=ability,
        value={"Page": 11, "Knight": 12, "Queen": 13, "King": 14}[rank],
    )


# Major Arcana: (roman_value, name, cost, effect_tag)
MAJOR_ARCANA = [
    (0, "The Fool", 0, "fool"),
    (1, "The Magician", 2, "magician"),
    (2, "The High Priestess", 1, "priestess"),
    (3, "The Empress", 3, "empress"),
    (4, "The Emperor", 3, "emperor"),
    (5, "The Hierophant", 2, "hierophant"),
    (6, "The Lovers", 2, "lovers"),
    (7, "The Chariot", 3, "chariot"),
    (8, "Strength", 2, "strength"),
    (9, "The Hermit", 1, "hermit"),
    (10, "Wheel of Fortune", 4, "wheel"),
    (11, "Justice", 3, "justice"),
    (12, "The Hanged Man", 2, "hanged_man"),
    (13, "Death", 4, "death"),
    (14, "Temperance", 3, "temperance"),
    (15, "The Devil", 3, "devil"),
    (16, "The Tower", 5, "tower"),
    (17, "The Star", 2, "star"),
    (18, "The Moon", 3, "moon"),
    (19, "The Sun", 4, "sun"),
    (20, "Judgement", 5, "judgement"),
    (21, "The World", 6, "world"),
]


def _invocation(value: int, name: str, cost: int, tag: str) -> Card:
    return Card(
        name=name,
        card_type=CardType.INVOCATION,
        suit=Suit.MAJOR,
        cost=cost,
        ability=tag,
        value=value,
    )


def build_deck() -> list[Card]:
    """Build one full 78-card tarot deck."""
    deck: list[Card] = []
    for suit in (Suit.WANDS, Suit.SWORDS, Suit.CUPS, Suit.PENTACLES):
        for n in range(1, 11):
            deck.append(_familiar(suit, n))
        for rank in COURT_RANKS:
            deck.append(_court(suit, rank))
    for value, name, cost, tag in MAJOR_ARCANA:
        deck.append(_invocation(value, name, cost, tag))
    assert len(deck) == 78, f"deck has {len(deck)} cards"
    return deck
