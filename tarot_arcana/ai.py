"""AI policies for Tarot Arcana.

Two policies are provided:

* ``NaivePolicy``  — a weak baseline: keeps any hand, channels a random card, plays
  random affordable cards, attacks with everything, and never blocks.
* ``SkilledPolicy`` — heuristic decision making: mulligans bad hands, channels its
  least valuable card while respecting colors, curves out / removes threats, attacks
  only when profitable, and blocks to trade well and avoid lethal.

The gap between them is the empirical measure of how skill-based the game is.
"""

from __future__ import annotations

import random
from typing import Optional

from .cards import Card, CardType, Suit
from .game import Action, GameState, Permanent


# --------------------------------------------------------------------------- #
# Base interface
# --------------------------------------------------------------------------- #
class Policy:
    def keep_hand(self, st, p, hand, mulls) -> bool: ...
    def choose_bottom(self, st, p, hand) -> int: ...
    def choose_channel(self, st, p, hand) -> Optional[int]: ...
    def choose_action(self, st, p, actions) -> Optional[Action]: ...
    def scout_discard(self, st, p, top) -> bool: ...
    def choose_sovereign_target(self, st, p): ...
    def choose_dig(self, st, p, look) -> int: ...
    def choose_attackers(self, st, p, candidates) -> list: ...
    def choose_blocks(self, st, p, attackers) -> dict: ...


# --------------------------------------------------------------------------- #
# Shared valuation helpers
# --------------------------------------------------------------------------- #
KEYWORD_BONUS = {"Haste": 1.0, "Pierce": 1.5, "Channel": 1.0, "Ward": 0.5}

# Rough value of each Major Arcana effect, used for keep/channel/play decisions.
INVOCATION_VALUE = {
    "fool": 3.0, "magician": 2.5, "priestess": 2.0, "empress": 3.0, "emperor": 3.5,
    "hierophant": 1.5, "lovers": 3.0, "chariot": 3.0, "strength": 2.5, "hermit": 2.0,
    "wheel": 2.5, "justice": 5.0, "hanged_man": 2.5, "death": 6.0, "temperance": 3.0,
    "devil": 3.5, "tower": 5.5, "star": 2.5, "moon": 3.0, "sun": 4.0,
    "judgement": 4.5, "world": 6.0,
}


def card_value(card: Card) -> float:
    """Generic standalone value of a card (higher = keep it)."""
    if card.is_unit:
        kw = KEYWORD_BONUS.get(card.keyword, 0.0)
        ability_bonus = {"Sovereign": 2.0, "Patron": 1.0, "Charge": 1.0,
                         "Scout": 0.5}.get(card.ability, 0.0)
        # stats-per-cost efficiency plus raw board impact
        return card.attack + card.health * 0.8 + kw + ability_bonus
    return INVOCATION_VALUE.get(card.ability, 2.0) + card.cost * 0.2


# --------------------------------------------------------------------------- #
# Naive baseline
# --------------------------------------------------------------------------- #
class NaivePolicy(Policy):
    def __init__(self, rng: Optional[random.Random] = None):
        self.rng = rng or random.Random()

    def keep_hand(self, st, p, hand, mulls):
        return True

    def choose_bottom(self, st, p, hand):
        return self.rng.randrange(len(hand))

    def choose_channel(self, st, p, hand):
        if not hand:
            return None
        return self.rng.randrange(len(hand))

    def choose_action(self, st, p, actions):
        non_pass = [a for a in actions if a.kind != "pass"]
        if not non_pass:
            return None
        # sometimes just stop, but mostly dump cards
        if self.rng.random() < 0.1:
            return None
        return self.rng.choice(non_pass)

    def scout_discard(self, st, p, top):
        return self.rng.random() < 0.3

    def choose_sovereign_target(self, st, p):
        return "face"

    def choose_dig(self, st, p, look):
        return self.rng.randrange(len(look))

    def choose_attackers(self, st, p, candidates):
        return list(candidates)  # swing with everything, always

    def choose_blocks(self, st, p, attackers):
        return {}  # never blocks


# --------------------------------------------------------------------------- #
# Skilled heuristic AI
# --------------------------------------------------------------------------- #
class SkilledPolicy(Policy):
    def __init__(self, rng: Optional[random.Random] = None):
        self.rng = rng or random.Random()

    # ---- mulligan ---- #
    def keep_hand(self, st, p, hand, mulls):
        if mulls >= 2:
            return True
        low_drops = sum(1 for c in hand if c.cost <= 2)
        units = sum(1 for c in hand if c.is_unit)
        # keep hands that can actually do things early
        return low_drops >= 2 and units >= 1

    def choose_bottom(self, st, p, hand):
        # bottom the most expensive / lowest-value card
        return max(range(len(hand)),
                   key=lambda i: (hand[i].cost, -card_value(hand[i])))

    # ---- channel ---- #
    def choose_channel(self, st, p, hand):
        if not hand:
            return None
        ps = st.players[p]
        fonts = len(ps.fonts)
        # Stop flooding energy once we have plenty and a full grip to spend it.
        if fonts >= 7:
            return None
        # color we most need = colors required by the units in hand
        need: dict = {}
        for c in hand:
            if c.is_unit:
                need[c.suit] = need.get(c.suit, 0) + 1
        # candidate to channel: lowest value card; prefer feeding a needed color,
        # and prefer NOT to burn premium spells/bombs.
        def channel_cost(i):
            c = hand[i]
            val = card_value(c)
            color_help = -1 if c.suit in need else 0  # negative = better to channel
            return (val + color_help, c.cost)
        idx = min(range(len(hand)), key=channel_cost)
        # don't channel a high-value card if we already have >=3 energy
        if fonts >= 3 and card_value(hand[idx]) >= 6.0:
            return None
        return idx

    # ---- main phase ---- #
    def choose_action(self, st, p, actions):
        opp = st.opp(p)
        opp_spirit = st.players[opp].spirit + st.players[opp].shield
        best = None
        best_score = 0.0
        for a in actions:
            if a.kind == "pass":
                continue
            score = self._score_action(st, p, a, opp_spirit)
            if score > best_score:
                best_score = score
                best = a
        return best  # None -> pass

    def _score_action(self, st, p, a: Action, opp_spirit: int) -> float:
        opp = st.opp(p)
        card = a.card
        if a.kind == "play":
            base = card_value(card)
            # value early development a bit more
            return base + 1.0
        # invocations
        tag = card.ability
        enemies = st.enemy_perms(p)
        biggest = max((e.attack for e in enemies), default=0)
        if tag in ("tower", "devil", "world") and a.target_player is not None:
            dmg = {"tower": 5, "devil": 3, "world": 4}[tag]
            if opp_spirit <= dmg:
                return 100.0  # lethal!
            return 2.0  # usually save burn for removal/face later
        if tag in ("death", "justice"):
            # great when opponent has a real threat
            return 4.0 + biggest * 0.6 if enemies else 0.0
        if tag in ("tower", "devil") and a.target_perm is not None:
            kills = a.target_perm.cur_health <= (5 if tag == "tower" else 3)
            return (3.0 + a.target_perm.attack * 0.6) if kills else 1.0
        if tag == "moon" and a.target_perm is not None:
            return 2.0 + a.target_perm.attack * 0.4
        if tag == "hanged_man" and a.target_perm is not None:
            return 1.5 + a.target_perm.attack * 0.3
        if tag in ("lovers", "strength", "chariot"):
            # only buff if we have a creature and ideally are attacking
            return 1.5 if st.friendly_perms(p) else 0.0
        if tag in ("emperor", "sun"):
            n = len(st.friendly_perms(p))
            return n * 1.2 if n >= 2 else 0.5
        if tag in ("fool", "priestess", "star", "hermit", "wheel"):
            # card advantage: more valuable when hand is low
            low = max(0, 4 - len(st.players[p].hand))
            return 1.0 + low * 0.8
        if tag == "empress":
            return 2.5 if st.players[p].spirit <= 10 else 0.8
        if tag == "temperance":
            return 2.5 if st.players[p].spirit <= 12 else 1.0
        if tag == "judgement":
            return 4.0
        if tag in ("magician", "hierophant"):
            return 0.5  # ramp; low priority unless enabling something (kept simple)
        return 1.0

    def scout_discard(self, st, p, top):
        # discard a redundant high-cost card to dig toward action
        return top.cost >= 5

    def choose_sovereign_target(self, st, p):
        enemies = st.enemy_perms(p)
        # kill a 2-health unit if possible, else go face
        killable = [e for e in enemies if e.cur_health <= 2]
        if killable:
            return max(killable, key=lambda e: e.attack)
        return "face"

    def choose_dig(self, st, p, look):
        return max(range(len(look)), key=lambda i: card_value(look[i]))

    # ---- combat: attacking ---- #
    def choose_attackers(self, st, p, candidates):
        opp = st.opp(p)
        blockers = [b for b in st.players[opp].board if b.can_act]
        my_board = len(candidates)
        attackers = []
        for atk in candidates:
            # evasive / lifegain creatures love attacking
            evasive = atk.has("Pierce")
            # would the best possible block kill us for nothing?
            lethal_block = any(b.attack >= atk.cur_health and b.cur_health > atk.attack
                               for b in blockers)
            if evasive:
                attackers.append(atk)
            elif not blockers:
                attackers.append(atk)
            elif not lethal_block:
                # attack if we trade up or they likely take it to the face
                attackers.append(atk)
            elif my_board > len(blockers):
                # we're ahead on board; pressure even into a bad block sometimes
                attackers.append(atk)
        return attackers

    # ---- combat: blocking ---- #
    def choose_blocks(self, st, p, attackers):
        me = st.players[p]
        my_blockers = [b for b in me.board if b.can_act]
        incoming = sum(a.attack for a in attackers if not a.has("Pierce")) + \
            sum(a.attack for a in attackers)  # rough upper bound for lethal check
        total_face = sum(a.attack for a in attackers)
        lethal = total_face >= (me.spirit + me.shield)

        blocks: dict = {}
        used = set()
        # sort attackers by damage, biggest first
        ordered = sorted(attackers, key=lambda a: a.attack, reverse=True)

        # 1) make value trades: block where blocker kills attacker and survives
        for atk in ordered:
            best = None
            for b in my_blockers:
                if b.uid in used:
                    continue
                ward = 1 if b.has("Ward") else 0
                survives = b.cur_health > (atk.attack - ward)
                kills = b.attack >= atk.cur_health
                if kills and survives:
                    if best is None or b.cur_health < best.cur_health:
                        best = b  # use the most expendable sufficient blocker
            if best is not None:
                blocks[atk.uid] = best
                used.add(best.uid)

        # 2) if still facing lethal, chump-block the largest remaining attackers
        if lethal:
            remaining_face = sum(a.attack for a in ordered if a.uid not in blocks)
            for atk in ordered:
                if remaining_face < (me.spirit + me.shield):
                    break
                if atk.uid in blocks:
                    continue
                free = [b for b in my_blockers if b.uid not in used]
                if not free:
                    break
                # chump with least valuable creature
                chump = min(free, key=lambda b: (b.attack + b.cur_health))
                blocks[atk.uid] = chump
                used.add(chump.uid)
                remaining_face -= atk.attack
        return blocks


# --------------------------------------------------------------------------- #
# Human player (drives the web UI)
# --------------------------------------------------------------------------- #
class HumanPolicy(Policy):
    """A policy whose key decisions block until a human supplies them via ``bridge``.

    ``bridge.ask(request)`` posts a structured decision request to the web session and
    blocks the game thread until the frontend answers. Minor sub-decisions (mulligan
    bottoming, scry order, scout, the King's 2 damage) are delegated to a heuristic so
    the UI stays focused on the meaningful plays: channel, main actions, attacks, blocks.
    """

    def __init__(self, bridge, rng: Optional[random.Random] = None):
        self.bridge = bridge
        self.fallback = SkilledPolicy(rng)

    # ---- human-driven decisions ---- #
    def keep_hand(self, st, p, hand, mulls):
        if mulls >= 3:
            return True
        resp = self.bridge.ask({
            "type": "mulligan",
            "seat": p,
            "mulligans": mulls,
            "hand": [c.name for c in hand],
        })
        return bool(resp.get("keep", True))

    def choose_channel(self, st, p, hand):
        resp = self.bridge.ask({"type": "channel", "seat": p})
        idx = resp.get("handIndex", None)
        if idx is None or not (0 <= idx < len(hand)):
            return None
        return idx

    def choose_action(self, st, p, actions):
        from .serialize import action_dict
        resp = self.bridge.ask({
            "type": "action",
            "seat": p,
            "actions": [action_dict(a, i) for i, a in enumerate(actions)],
        })
        idx = resp.get("actionIndex", None)
        if idx is None or not (0 <= idx < len(actions)):
            return None
        return actions[idx]

    def choose_attackers(self, st, p, candidates):
        resp = self.bridge.ask({
            "type": "attackers",
            "seat": p,
            "candidates": [c.uid for c in candidates],
        })
        chosen = set(resp.get("uids", []))
        return [c for c in candidates if c.uid in chosen]

    def choose_blocks(self, st, p, attackers):
        my_board = {b.uid: b for b in st.players[p].board if b.can_act}
        resp = self.bridge.ask({
            "type": "blocks",
            "seat": p,
            "attackers": [a.uid for a in attackers],
        })
        out = {}
        for atk_uid, blk_uid in resp.get("assignments", {}).items():
            atk_uid = int(atk_uid)
            if blk_uid is None:
                continue
            blk = my_board.get(int(blk_uid))
            if blk is not None and blk.uid not in (b.uid for b in out.values()):
                out[atk_uid] = blk
        return out

    # ---- delegated minor decisions ---- #
    def choose_bottom(self, st, p, hand):
        return self.fallback.choose_bottom(st, p, hand)

    def scout_discard(self, st, p, top):
        return self.fallback.scout_discard(st, p, top)

    def choose_sovereign_target(self, st, p):
        return self.fallback.choose_sovereign_target(st, p)

    def choose_dig(self, st, p, look):
        return self.fallback.choose_dig(st, p, look)
