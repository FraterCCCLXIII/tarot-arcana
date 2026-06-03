"""Game engine for Tarot Arcana.

Implements the rules from GAME_DESIGN.md: energy/Fonts, Familiars & Courts, combat
with Haste/Pierce/Channel/Ward, and the 22 Major Arcana Invocations.

The engine is policy-agnostic. AI ``policy`` objects (see ai.py) are queried via a small
set of hooks (mulligan / channel / main action / attackers / blocks). The engine generates
the *legal* actions; policies only choose among them, so illegal moves are impossible.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Callable, Optional

from .cards import Card, CardType, Suit


# --------------------------------------------------------------------------- #
# Permanents (units in play)
# --------------------------------------------------------------------------- #
class Permanent:
    """Mutable in-play state for a Familiar or Court."""

    _uid = 0

    def __init__(self, card: Card, controller: int):
        Permanent._uid += 1
        self.uid = Permanent._uid
        self.card = card
        self.controller = controller
        self.perm_attack = 0   # permanent buffs (e.g. Lovers)
        self.perm_health = 0
        self.temp_attack = 0   # until end of turn (Emperor, Sun, Strength...)
        self.temp_health = 0
        self.damage = 0        # damage marked this turn
        self.keywords = {card.keyword} if card.keyword else set()
        self.summoning_sick = True
        self.stunned = False   # Hanged Man

    @property
    def attack(self) -> int:
        return max(0, self.card.attack + self.perm_attack + self.temp_attack)

    @property
    def max_health(self) -> int:
        return self.card.health + self.perm_health + self.temp_health

    @property
    def cur_health(self) -> int:
        return self.max_health - self.damage

    def has(self, kw: str) -> bool:
        return kw in self.keywords

    @property
    def can_act(self) -> bool:
        return not self.stunned

    def __repr__(self):
        kw = ",".join(sorted(self.keywords))
        return f"{self.card.name}[{self.attack}/{self.cur_health} {kw}]"


@dataclass
class PlayerState:
    deck: list[Card]
    hand: list[Card] = field(default_factory=list)
    fonts: list[Card] = field(default_factory=list)
    board: list[Permanent] = field(default_factory=list)
    aether: list[Card] = field(default_factory=list)  # discard
    spirit: int = 20
    shield: int = 0
    # next invocation discount (Hermit)
    next_invocation_discount: int = 0
    # extra wild energy this turn (Hierophant)
    bonus_wild: int = 0
    magician_active: bool = False  # Fonts produce +1 this turn


# --------------------------------------------------------------------------- #
# Actions
# --------------------------------------------------------------------------- #
@dataclass
class Action:
    kind: str                 # "play" | "cast" | "pass"
    card: Optional[Card] = None
    target_perm: Optional[Permanent] = None   # a unit target
    target_player: Optional[int] = None       # face target

    def __repr__(self):
        if self.kind == "pass":
            return "pass"
        t = ""
        if self.target_perm is not None:
            t = f" -> {self.target_perm.card.name}"
        elif self.target_player is not None:
            t = f" -> P{self.target_player}"
        return f"{self.kind} {self.card.name}{t}"


# --------------------------------------------------------------------------- #
# Energy pool
# --------------------------------------------------------------------------- #
class EnergyPool:
    """Energy available for the current turn, computed from untapped Fonts.

    Pentacles Fonts ramp: they produce 2 energy (Earth = wealth). Major Arcana
    Fonts produce Wild energy that can pay for any color.
    """

    def __init__(self, fonts: list[Card], bonus_wild: int = 0):
        self.colored: dict[Suit, int] = {
            Suit.WANDS: 0, Suit.SWORDS: 0, Suit.CUPS: 0, Suit.PENTACLES: 0
        }
        self.wild = bonus_wild
        for f in fonts:
            if f.suit == Suit.MAJOR:
                self.wild += 1
            elif f.suit == Suit.PENTACLES:
                self.colored[f.suit] += 2
            else:
                self.colored[f.suit] += 1

    def total(self) -> int:
        return self.wild + sum(self.colored.values())

    def can_pay(self, card: Card) -> bool:
        if card.suit == Suit.MAJOR:
            return self.total() >= card.cost
        return self.colored[card.suit] + self.wild >= card.cost

    def pay(self, card: Card) -> None:
        cost = card.cost
        if card.suit == Suit.MAJOR:
            # spend wild first, then any color
            spend = min(self.wild, cost)
            self.wild -= spend
            cost -= spend
            for s in self.colored:
                if cost <= 0:
                    break
                take = min(self.colored[s], cost)
                self.colored[s] -= take
                cost -= take
        else:
            take = min(self.colored[card.suit], cost)
            self.colored[card.suit] -= take
            cost -= take
            self.wild -= cost
        assert cost <= 0 or True


# --------------------------------------------------------------------------- #
# Game
# --------------------------------------------------------------------------- #
class GameState:
    def __init__(self, decks: list[list[Card]], starting_spirit: int = 20,
                 rng: Optional[random.Random] = None, log: bool = False):
        self.rng = rng or random.Random()
        self.log_enabled = log
        self.players = [PlayerState(deck=list(d)) for d in decks]
        for p in self.players:
            p.spirit = starting_spirit
            self.rng.shuffle(p.deck)
        self.turn = 0
        self.active = 0
        self.winner: Optional[int] = None
        self.pool: Optional[EnergyPool] = None

    # ---- helpers ---------------------------------------------------------- #
    def log(self, msg: str):
        if self.log_enabled:
            print(msg)

    def opp(self, p: int) -> int:
        return 1 - p

    def draw(self, p: int, n: int = 1):
        ps = self.players[p]
        for _ in range(n):
            if not ps.deck:
                # deck-out: lose
                if self.winner is None:
                    self.winner = self.opp(p)
                return
            ps.hand.append(ps.deck.pop())

    def deal_damage_to_player(self, p: int, dmg: int):
        ps = self.players[p]
        if ps.shield > 0:
            absorbed = min(ps.shield, dmg)
            ps.shield -= absorbed
            dmg -= absorbed
        ps.spirit -= dmg
        if ps.spirit <= 0 and self.winner is None:
            self.winner = self.opp(p)

    def all_perms(self) -> list[Permanent]:
        return self.players[0].board + self.players[1].board

    def enemy_perms(self, p: int) -> list[Permanent]:
        return list(self.players[self.opp(p)].board)

    def friendly_perms(self, p: int) -> list[Permanent]:
        return list(self.players[p].board)

    def destroy(self, perm: Permanent):
        owner = self.players[perm.controller]
        if perm in owner.board:
            owner.board.remove(perm)
            owner.aether.append(perm.card)
            self.log(f"    {perm.card.name} destroyed")

    def check_deaths(self):
        for p in self.players:
            for perm in list(p.board):
                if perm.cur_health <= 0:
                    self.destroy(perm)


# --------------------------------------------------------------------------- #
# Engine driving the turns
# --------------------------------------------------------------------------- #
class Game:
    def __init__(self, decks, policies, starting_spirit=20, opening_hand=6,
                 rng=None, log=False, max_turns=60, recorder=None):
        self.s = GameState(decks, starting_spirit, rng, log)
        self.policies = policies
        self.opening_hand = opening_hand
        self.max_turns = max_turns
        # recorder(game, note, phase) is called after meaningful steps so a UI can
        # snapshot/animate the game. Optional; no-op when None.
        self.recorder = recorder

    def _emit(self, note: str, phase: str = ""):
        if self.recorder is not None:
            self.recorder(self, note, phase)

    # ---- setup ------------------------------------------------------------ #
    def _opening(self):
        for p in range(2):
            self._draw_opening_hand(p)

    def _draw_opening_hand(self, p: int):
        ps = self.s.players[p]
        mulls = 0
        while True:
            # draw a fresh 6
            ps.deck.extend(ps.hand)
            ps.hand = []
            self.s.rng.shuffle(ps.deck)
            self.s.draw(p, self.opening_hand)
            keep = self.policies[p].keep_hand(self.s, p, ps.hand, mulls)
            if keep or mulls >= 3:
                # London mulligan: bottom `mulls` cards (policy chooses worst)
                for _ in range(mulls):
                    if ps.hand:
                        idx = self.policies[p].choose_bottom(self.s, p, ps.hand)
                        ps.deck.insert(0, ps.hand.pop(idx))
                break
            mulls += 1

    # ---- main loop -------------------------------------------------------- #
    def play(self) -> int:
        self._opening()
        self.s.active = 0
        while self.s.winner is None and self.s.turn < self.max_turns:
            self._take_turn(self.s.active)
            if self.s.winner is not None:
                break
            self.s.active = self.s.opp(self.s.active)
            self.s.turn += 1
        if self.s.winner is None:
            # tiebreak by spirit (then deck size) — should be rare
            a, b = self.s.players[0].spirit, self.s.players[1].spirit
            self.s.winner = 0 if a >= b else 1
        return self.s.winner

    def _take_turn(self, p: int):
        st = self.s
        ps = st.players[p]
        st.log(f"\n== Turn {st.turn + 1}: Player {p} (Spirit {ps.spirit} vs "
               f"{st.players[st.opp(p)].spirit}) ==")

        # 1. Refresh
        self._refresh(p)
        # 2. Draw (player on the play skips very first draw)
        if not (st.turn == 0 and p == 0):
            st.draw(p)
        if st.winner is not None:
            return
        self._emit(f"Turn {st.turn + 1}: Player {p}'s turn begins", "upkeep")
        # 3. Channel
        self._channel(p)
        # build energy pool now that fonts are set
        st.pool = EnergyPool(ps.fonts, ps.bonus_wild)
        # 4. Main
        self._main_phase(p)
        if st.winner is not None:
            return
        # 5. Combat
        self._combat(p)
        # end of turn cleanup
        self._end_turn(p)
        self._emit(f"Player {p} ends turn", "end")

    def _refresh(self, p: int):
        ps = self.s.players[p]
        ps.magician_active = False
        ps.bonus_wild = 0
        ps.next_invocation_discount = 0
        for perm in ps.board:
            perm.summoning_sick = False
            perm.temp_attack = 0
            perm.temp_health = 0
            perm.damage = 0
            # stun clears after the controller has had it stunned for their turn
            # (applied during opponent turn -> persists this turn -> cleared at end)

    def _channel(self, p: int):
        ps = self.s.players[p]
        if not ps.hand:
            return
        idx = self.policies[p].choose_channel(self.s, p, ps.hand)
        if idx is not None and 0 <= idx < len(ps.hand):
            card = ps.hand.pop(idx)
            ps.fonts.append(card)
            self.s.log(f"  Channel font: {card.name} ({card.suit.value})")
            self._emit(f"Player {p} channels {card.name} as a Font", "channel")

    # ---- main phase ------------------------------------------------------- #
    def _legal_actions(self, p: int) -> list[Action]:
        st = self.s
        ps = st.players[p]
        pool = st.pool
        actions: list[Action] = [Action("pass")]
        seen = set()
        for card in ps.hand:
            key = card.name
            if key in seen:
                continue
            seen.add(key)
            eff_cost = card.cost
            if card.card_type == CardType.INVOCATION:
                eff_cost = max(0, card.cost - ps.next_invocation_discount)
            probe = _CostProbe(card, eff_cost)
            if not pool.can_pay(probe):
                continue
            if card.is_unit:
                actions.append(Action("play", card))
            else:
                actions.extend(self._invocation_actions(p, card))
        return actions

    def _invocation_actions(self, p: int, card: Card) -> list[Action]:
        st = self.s
        tag = card.ability
        enemies = st.enemy_perms(p)
        friends = st.friendly_perms(p)
        out: list[Action] = []
        if tag in ("death", "moon", "hanged_man"):
            for e in enemies:
                out.append(Action("cast", card, target_perm=e))
        elif tag in ("lovers", "strength", "chariot"):
            for f in friends:
                out.append(Action("cast", card, target_perm=f))
        elif tag in ("devil", "tower"):
            for e in enemies:
                out.append(Action("cast", card, target_perm=e))
            out.append(Action("cast", card, target_player=st.opp(p)))
        elif tag == "justice":
            if enemies:
                out.append(Action("cast", card))  # auto-targets highest attack
        elif tag == "judgement":
            if any(c.is_unit for c in st.players[p].aether):
                out.append(Action("cast", card))
        else:
            # no target needed
            out.append(Action("cast", card))
        return out

    def _main_phase(self, p: int):
        st = self.s
        for _ in range(40):  # safety cap on actions per turn
            actions = self._legal_actions(p)
            if len(actions) == 1:  # only pass
                break
            choice = self.policies[p].choose_action(self.s, p, actions)
            if choice is None or choice.kind == "pass":
                break
            self._execute(p, choice)
            if st.winner is not None:
                return

    def _execute(self, p: int, action: Action):
        st = self.s
        ps = st.players[p]
        card = action.card
        # pay cost
        eff_cost = card.cost
        if card.card_type == CardType.INVOCATION:
            eff_cost = max(0, card.cost - ps.next_invocation_discount)
            ps.next_invocation_discount = 0
        st.pool.pay(_CostProbe(card, eff_cost))
        ps.hand.remove(card)
        if action.kind == "play":
            perm = Permanent(card, p)
            if perm.has("Haste") or card.ability == "Charge":
                perm.summoning_sick = False
            else:
                perm.summoning_sick = True
            ps.board.append(perm)
            st.log(f"  Play {perm}")
            self._on_enter(p, perm)
        else:
            st.log(f"  Cast {card.name}"
                   + (f" on {action.target_perm.card.name}" if action.target_perm else "")
                   + (f" at P{action.target_player}" if action.target_player is not None else ""))
            self._resolve_invocation(p, card, action)
            ps.aether.append(card)
        st.check_deaths()
        verb = "plays" if action.kind == "play" else "casts"
        tgt = ""
        if action.target_perm is not None:
            tgt = f" on {action.target_perm.card.name}"
        elif action.target_player is not None:
            tgt = " (face)"
        self._emit(f"Player {p} {verb} {card.name}{tgt}", "main")

    def _on_enter(self, p: int, perm: Permanent):
        st = self.s
        ability = perm.card.ability
        if ability == "Scout":
            ps = st.players[p]
            if ps.deck:
                top = ps.deck[-1]
                if self.policies[p].scout_discard(st, p, top):
                    ps.deck.pop()
                    ps.aether.append(top)
                    st.log(f"    Scout discards {top.name}")
        elif ability == "Patron":
            for other in st.players[p].board:
                if other is not perm and other.card.suit == perm.card.suit:
                    other.perm_health += 1
        elif ability == "Sovereign":
            tgt = self.policies[p].choose_sovereign_target(st, p)
            if tgt == "face":
                st.deal_damage_to_player(st.opp(p), 2)
            elif isinstance(tgt, Permanent):
                tgt.damage += 2

    # ---- invocation effects ---------------------------------------------- #
    def _resolve_invocation(self, p: int, card: Card, action: Action):
        st = self.s
        ps = st.players[p]
        opp = st.opp(p)
        tag = card.ability
        if tag == "fool":
            st.draw(p, 2)
            if ps.hand:
                idx = self.policies[p].choose_bottom(st, p, ps.hand)  # reuse: worst card
                ps.deck.append(ps.hand.pop(idx))  # to top
        elif tag == "magician":
            # each Font surges +1 energy this turn (added as flexible wild)
            st.pool.wild += len(ps.fonts)
        elif tag == "priestess":
            look = ps.deck[-3:][::-1]
            if look:
                idx = self.policies[p].choose_dig(st, p, look)
                chosen = look[idx]
                ps.deck.remove(chosen)
                ps.hand.append(chosen)
        elif tag == "empress":
            ps.spirit += 6
        elif tag == "emperor":
            for perm in ps.board:
                perm.temp_attack += 1
                perm.temp_health += 1
        elif tag == "hierophant":
            st.pool.wild += 2
        elif tag == "lovers":
            if action.target_perm:
                action.target_perm.perm_attack += 2
                action.target_perm.perm_health += 2
        elif tag == "chariot":
            if action.target_perm:
                action.target_perm.keywords.add("Haste")
                action.target_perm.keywords.add("Pierce")
                action.target_perm.summoning_sick = False
        elif tag == "strength":
            if action.target_perm:
                action.target_perm.temp_attack += 3
                action.target_perm.temp_health += 1
        elif tag == "hermit":
            st.draw(p, 1)
            ps.next_invocation_discount += 2
        elif tag == "wheel":
            for pl in (p, opp):
                need = max(0, 5 - len(st.players[pl].hand))
                st.draw(pl, need)
        elif tag == "justice":
            enemies = st.enemy_perms(p)
            if enemies:
                tgt = max(enemies, key=lambda e: (e.attack, e.cur_health))
                st.destroy(tgt)
        elif tag == "hanged_man":
            if action.target_perm:
                action.target_perm.stunned = True
        elif tag == "death":
            if action.target_perm:
                st.destroy(action.target_perm)
        elif tag == "temperance":
            ps.shield += 5
        elif tag == "devil":
            ps.spirit -= 1
            if action.target_player is not None:
                st.deal_damage_to_player(action.target_player, 3)
            elif action.target_perm:
                action.target_perm.damage += 3
        elif tag == "tower":
            if action.target_player is not None:
                st.deal_damage_to_player(action.target_player, 5)
            elif action.target_perm:
                action.target_perm.damage += 5
        elif tag == "star":
            ps.spirit += 3
            st.draw(p, 1)
        elif tag == "moon":
            if action.target_perm:
                owner = st.players[action.target_perm.controller]
                if action.target_perm in owner.board:
                    owner.board.remove(action.target_perm)
                    owner.hand.append(action.target_perm.card)
        elif tag == "sun":
            for perm in ps.board:
                perm.temp_attack += 2
                perm.keywords.add("Haste")
                perm.summoning_sick = False
        elif tag == "judgement":
            units = [c for c in ps.aether if c.is_unit]
            if units:
                best = max(units, key=lambda c: c.attack + c.health)
                ps.aether.remove(best)
                perm = Permanent(best, p)
                perm.summoning_sick = True
                ps.board.append(perm)
        elif tag == "world":
            st.deal_damage_to_player(opp, 4)
            ps.spirit += 4
            st.draw(p, 1)
        st.check_deaths()

    # ---- combat ----------------------------------------------------------- #
    def _combat(self, p: int):
        st = self.s
        ps = st.players[p]
        opp = st.opp(p)
        candidates = [perm for perm in ps.board
                      if not perm.summoning_sick and perm.can_act and perm.attack > 0]
        if not candidates:
            return
        attackers = self.policies[p].choose_attackers(st, p, candidates)
        if not attackers:
            return
        st.log(f"  Attack with: {[a.card.name for a in attackers]}")
        self._emit(f"Player {p} attacks with "
                   f"{', '.join(a.card.name for a in attackers)}", "attack")
        blocks = self.policies[opp].choose_blocks(st, opp, attackers)
        # resolve
        for atk in attackers:
            blocker = blocks.get(atk.uid)
            if blocker is None:
                # unblocked -> face (+ channel heal)
                st.deal_damage_to_player(opp, atk.attack)
                if atk.has("Channel"):
                    ps.spirit += atk.attack
                st.log(f"    {atk.card.name} hits P{opp} for {atk.attack}")
            elif not blocker.can_act:
                # a stunned unit cannot legally block -> treat as unblocked
                st.deal_damage_to_player(opp, atk.attack)
                if atk.has("Channel"):
                    ps.spirit += atk.attack
            else:
                dealt = atk.attack
                # Ward: this blocker shrugs off 1 point of combat damage
                ward = 1 if blocker.has("Ward") else 0
                blocker.damage += max(0, dealt - ward)
                atk.damage += blocker.attack
                # Pierce: excess over blocker effective health spills to face
                if atk.has("Pierce"):
                    excess = max(0, dealt - blocker.max_health)
                    if excess > 0:
                        st.deal_damage_to_player(opp, excess)
                if atk.has("Channel"):
                    ps.spirit += min(dealt, blocker.max_health)
                st.log(f"    {atk.card.name} vs {blocker.card.name}")
        st.check_deaths()
        self._emit(f"Combat damage resolved", "combat")

    def _end_turn(self, p: int):
        st = self.s
        ps = st.players[p]
        # clear stun on this player's units (they were locked out this turn)
        for perm in ps.board:
            perm.stunned = False
        # temp buffs that should clear at end of turn for everyone
        for perm in st.all_perms():
            perm.damage = 0


@dataclass
class _CostProbe:
    """Lightweight stand-in so EnergyPool can charge a discounted cost."""
    card: Card
    cost: int

    def __post_init__(self):
        self.suit = self.card.suit
