"""JSON serialization for cards and live game state, used by the web UI.

Keeps all display text in one place so the rules text shown in the UI stays in sync
with the engine and GAME_DESIGN.md.
"""

from __future__ import annotations

from .cards import Card, CardType, Suit, build_deck

SUIT_SYMBOL = {
    Suit.WANDS: "\U0001F525",       # fire
    Suit.SWORDS: "\u2694\uFE0F",    # crossed swords
    Suit.CUPS: "\U0001F4A7",        # droplet
    Suit.PENTACLES: "\U0001FA99",   # coin
    Suit.MAJOR: "\u2728",           # sparkles
}

KEYWORD_TEXT = {
    "Haste": "Haste \u2014 may attack the turn it enters play.",
    "Pierce": "Pierce \u2014 excess combat damage over a blocker hits the opponent's Spirit.",
    "Channel": "Channel \u2014 when this deals combat damage, you heal that much Spirit.",
    "Ward": "Ward \u2014 a bulwark: takes 1 less combat damage when it blocks.",
}

COURT_TEXT = {
    "Scout": "Scout \u2014 on enter, look at the top card of your deck; you may discard it.",
    "Charge": "Charge \u2014 has Haste regardless of suit.",
    "Patron": "Patron \u2014 your other Familiars of this suit get +1 Health.",
    "Sovereign": "Sovereign \u2014 on enter, deal 2 damage to any target.",
}

INVOCATION_TEXT = {
    "fool": "Draw 2 cards, then put one card from your hand on top of your deck.",
    "magician": "Until end of turn, each of your Fonts surges for +1 energy.",
    "priestess": "Look at the top 3 cards of your deck; draw one, put the rest back.",
    "empress": "Heal 6 Spirit.",
    "emperor": "Your Familiars get +1/+1 until end of turn.",
    "hierophant": "Add 2 Wild energy this turn only.",
    "lovers": "Target Familiar gets +2/+2 permanently.",
    "chariot": "Target Familiar gains Haste and Pierce until end of turn.",
    "strength": "Target Familiar gets +3/+1 until end of turn.",
    "hermit": "Draw a card; your next Invocation this turn costs 2 less.",
    "wheel": "Each player draws until they have 5 cards (you draw first).",
    "justice": "Destroy the Familiar with the highest Attack.",
    "hanged_man": "Stun target Familiar: it can't attack or block on its next turn.",
    "death": "Destroy target Familiar.",
    "temperance": "Gain a 5-point Spirit Shield (prevents the next 5 damage).",
    "devil": "Deal 3 damage to any target; you lose 1 Spirit.",
    "tower": "Deal 5 damage to any one target.",
    "star": "Heal 3 Spirit and draw a card.",
    "moon": "Return target Familiar to its owner's hand.",
    "sun": "Your Familiars get +2/+0 and Haste until end of turn.",
    "judgement": "Return a Familiar from your Aether (discard) to play.",
    "world": "Deal 4 damage to the opponent, heal 4 Spirit, and draw a card.",
}


def card_text(card: Card) -> str:
    if card.card_type == CardType.INVOCATION:
        return INVOCATION_TEXT.get(card.ability, "")
    parts = []
    if card.keyword:
        parts.append(KEYWORD_TEXT.get(card.keyword, card.keyword))
    if card.ability and card.ability in COURT_TEXT:
        parts.append(COURT_TEXT[card.ability])
    return " ".join(parts)


def card_dict(card: Card) -> dict:
    return {
        "name": card.name,
        "type": card.card_type.value,
        "suit": card.suit.value,
        "symbol": SUIT_SYMBOL[card.suit],
        "cost": card.cost,
        "attack": card.attack,
        "health": card.health,
        "keyword": card.keyword,
        "ability": card.ability,
        "value": card.value,
        "isUnit": card.is_unit,
        "text": card_text(card),
    }


def all_cards() -> list[dict]:
    """Every distinct card in a 78-card deck, in display order."""
    return [card_dict(c) for c in build_deck()]


# --------------------------------------------------------------------------- #
# Live game state
# --------------------------------------------------------------------------- #
def perm_dict(perm) -> dict:
    return {
        "uid": perm.uid,
        "name": perm.card.name,
        "suit": perm.card.suit.value,
        "symbol": SUIT_SYMBOL[perm.card.suit],
        "attack": perm.attack,
        "health": perm.cur_health,
        "maxHealth": perm.max_health,
        "keywords": sorted(perm.keywords),
        "summoningSick": perm.summoning_sick,
        "stunned": perm.stunned,
        "controller": perm.controller,
        "text": card_text(perm.card),
    }


def player_dict(st, seat: int, reveal_hand: bool) -> dict:
    ps = st.players[seat]
    # copy collections first: the game may run on a worker thread in play mode
    fonts = list(ps.fonts)
    board = list(ps.board)
    hand = list(ps.hand)
    font_colors: dict[str, int] = {}
    for f in fonts:
        font_colors[f.suit.value] = font_colors.get(f.suit.value, 0) + 1
    data = {
        "seat": seat,
        "spirit": ps.spirit,
        "shield": ps.shield,
        "deckCount": len(ps.deck),
        "handCount": len(hand),
        "aetherCount": len(ps.aether),
        "fontCount": len(fonts),
        "fontColors": font_colors,
        "board": [perm_dict(p) for p in board],
    }
    if reveal_hand:
        data["hand"] = [card_dict(c) for c in hand]
    return data


def state_dict(st, reveal=(False, False), human_seat=None) -> dict:
    return {
        "turn": st.turn + 1,
        "active": st.active,
        "winner": st.winner,
        "humanSeat": human_seat,
        "players": [player_dict(st, s, reveal[s]) for s in range(2)],
    }


def action_dict(action, index: int) -> dict:
    return {
        "index": index,
        "kind": action.kind,
        "card": action.card.name if action.card else None,
        "cardCost": action.card.cost if action.card else None,
        "targetPerm": action.target_perm.uid if action.target_perm is not None else None,
        "targetPermName": action.target_perm.card.name if action.target_perm is not None else None,
        "targetPlayer": action.target_player,
        "label": _action_label(action),
    }


def _action_label(action) -> str:
    if action.kind == "pass":
        return "End turn / pass"
    verb = "Play" if action.kind == "play" else "Cast"
    label = f"{verb} {action.card.name}"
    if action.target_perm is not None:
        label += f" \u2192 {action.target_perm.card.name}"
    elif action.target_player is not None:
        label += " \u2192 opponent's face"
    return label
