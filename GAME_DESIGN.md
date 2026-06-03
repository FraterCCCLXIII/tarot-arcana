# TAROT ARCANA — The Duel

A two-player dueling card game played with **two standard 78-card tarot decks** (one per
player). It borrows the resource-curve / combat / spell structure of trading card games
like *Magic: The Gathering*, but every card already exists in a tarot deck, so no custom
cards need to be printed — only the **written rules below** are layered on top of the
familiar 78 cards.

> Design goal: **skill > chance.** Variance is intentionally constrained (flexible energy,
> card selection, deterministic spell effects) so that better decision-making wins reliably.
> We validate this empirically with a Python simulator (see `simulate.py`): a "skilled" AI
> should beat a "naive" AI well above 50%, while a mirror match stays ~50%.

---

## 1. Components

Per player:

- One **78-card tarot deck** (this is your *Grimoire* / deck).
- **Spirit track** (life total), starting at **20**. Use a die, counter, or paper.
- A pile of **glass bead counters** (used for +1/+1 growth, shields, stun markers).
- Shared: nothing. Each player only touches their own cards.

A tarot deck contains:

- **22 Major Arcana** (0 The Fool … XXI The World) — these are **Invocations** (spells).
- **56 Minor Arcana** in four suits — these are **Familiars** (units) and **Courts**.
  - Suits: **Wands (Fire), Cups (Water), Swords (Air), Pentacles (Earth)**.
  - Each suit: Ace(1)–Ten(10) + four Courts (Page, Knight, Queen, King).

---

## 2. The Four Elements (Suits)

Each suit has an identity that defines its play style. This is the strategic spine of the
game — every Familiar of a suit carries its suit keyword.

| Suit | Element | Keyword | Identity |
|------|---------|---------|----------|
| **Wands** | Fire | **Haste** — may attack the turn it enters play | Aggression / tempo / burn |
| **Swords** | Air | **Pierce** — combat damage beyond a blocker's Health hits the opponent's Spirit | Evasion / reach / racing |
| **Cups** | Water | **Channel** — when this deals combat damage, you heal that much Spirit | Lifegain / attrition / control |
| **Pentacles** | Earth | **Ward** — a bulwark: takes **1 less combat damage** whenever it blocks | Defense / ramp / value |

Additionally, **Pentacles ramp**: a Pentacles card placed as a Font produces **2 energy**
instead of 1 (Earth = wealth). This is the suit's resource identity (see §3).

These four keywords are deliberately a rock-paper-scissors-ish web: Wands rush, Cups
out-sustain Wands, Swords ignore Cups' big blockers, Pentacles wall out Swords, etc. No
single element dominates; the **mix you draft into your turn sequence** is the skill.

---

## 3. Energy (the resource engine)

There are **no separate land cards.** Instead, on each of your turns you may take **any one
card from your hand and place it face-down into your Reserve as a Font.** A Font is spent
("tapped") to pay for cards.

- Each **tapped Font produces 1 Energy** of its card's element.
- **Pentacles** Fonts produce **2 energy** — Earth ramps your resources.
- A **Major Arcana** placed as a Font produces **1 Wild energy** (pays any element).
- Fonts untap at the start of your turn, so total available energy = sum of Font output.
- **The Magician** (Invocation) makes every Font surge for +1 this turn — a ritual burst.

**Why this is skill, not luck:** every card is *both* a potential spell and a potential
Font. Deciding what to burn for energy vs. keep for impact is the core recurring decision,
and it removes the classic TCG "mana screw / flood" randomness almost entirely.

---

## 4. Card Stats

### 4.1 Familiars (Minor Arcana, Ace–Ten)

A numbered card of value `N` (Ace = 1 … Ten = 10) is a Familiar:

- **Energy Cost** = `ceil(N / 2)` of its element (Ace–Two cost 1, Three–Four cost 2, …, Nine–Ten cost 5).
- **Attack** = `N`
- **Health** = `N`
- Carries its **suit keyword** (Haste / Pierce / Channel / Ward).

So a Ten of Wands is a 10/10 Haste for 5 fire energy — a real bomb that you must build
toward. An Ace is a cheap 1/1 with a keyword.

> Design note: cost grows at half the rate of stats, so big Familiars are efficient *if*
> you can survive to cast them — rewarding planning. Tuned numerically in the simulator.

### 4.2 Courts (Page / Knight / Queen / King)

Courts are premium Familiars. Each costs energy of its suit and has its suit keyword **plus**
a Court ability:

| Court | Cost | Attack | Health | Court ability (on top of suit keyword) |
|-------|------|--------|--------|----------------------------------------|
| **Page**   | 2 | 2 | 3 | **Scout** — when it enters, look at the top card of your deck; you may discard it. |
| **Knight** | 3 | 4 | 3 | **Charge** — has Haste regardless of suit (mounted). |
| **Queen**  | 4 | 3 | 6 | **Patron** — your other Familiars of the same suit get +1 Health. |
| **King**   | 5 | 6 | 6 | **Sovereign** — when it enters, deal 2 damage to any target (king's command). |

### 4.3 Invocations (Major Arcana)

22 one-shot spells. They are cast from hand (paying Wild/any energy as listed), resolve, and
go to the discard ("the Aether"). Each has bespoke written rules — this is where the tarot
flavor and the deepest skill expression live.

| # | Card | Cost | Effect (written rule) |
|---|------|------|------------------------|
| 0 | The Fool | 0 | Draw 2 cards, then place one card from your hand on top of your deck. |
| I | The Magician | 2 | Until end of turn, each of your Fonts produces +1 energy. |
| II | The High Priestess | 1 | Look at the top 3 cards of your deck; draw one, put the rest back in any order. |
| III | The Empress | 3 | Heal 6 Spirit. |
| IV | The Emperor | 3 | Your Familiars get +1/+1 until end of turn. |
| V | The Hierophant | 2 | Add 2 Wild energy this turn only (ritual burst). |
| VI | The Lovers | 2 | Target Familiar gets +2/+2 permanently. |
| VII | The Chariot | 3 | Target Familiar gains Haste and Pierce until end of turn. |
| VIII | Strength | 2 | Target Familiar gets +3/+1 until end of turn. |
| IX | The Hermit | 1 | Draw a card; your next Invocation this turn costs 2 less. |
| X | Wheel of Fortune | 4 | Each player draws until they have 5 cards in hand (you draw first). |
| XI | Justice | 3 | Destroy the Familiar with the highest Attack (you choose among ties). |
| XII | The Hanged Man | 2 | Stun target Familiar: it can't attack or block on its controller's next turn. |
| XIII | Death | 4 | Destroy target Familiar. |
| XIV | Temperance | 3 | Gain a 5-point Spirit Shield (prevents the next 5 damage to you). |
| XV | The Devil | 3 | Deal 3 damage to any target; you lose 1 Spirit. |
| XVI | The Tower | 5 | Deal 5 damage split as you choose among any targets. |
| XVII | The Star | 2 | Heal 3 Spirit and draw a card. |
| XVIII | The Moon | 3 | Return target Familiar to its owner's hand. |
| XIX | The Sun | 4 | Your Familiars get +2/+0 and Haste until end of turn. |
| XX | Judgement | 5 | Return a Familiar from your Aether (discard) to play. |
| XXI | The World | 6 | Deal 4 damage to the opponent, heal 4 Spirit, and draw a card. |

---

## 5. Game Setup

1. Each player sets **Spirit = 20** and shuffles their deck.
2. Decide who goes first (the **player on the play skips their first draw step**, MTG-style,
   to offset card advantage).
3. Each player draws an opening hand of **6 cards**.
4. **Mulligan (London-style):** you may shuffle your hand back and draw 6, then put 1 card on
   the bottom per mulligan taken. This is a skill lever to fight variance.

---

## 6. Turn Structure

Each turn has five phases:

1. **Refresh** — Untap all your Fonts. Remove "stun" markers that expire. Reset
   until-end-of-turn buffs from last turn.
2. **Draw** — Draw 1 card. (Skipped by the starting player on turn 1.)
3. **Channel** — You may place **one** card from hand face-down as a Font.
4. **Main** — In any order, spend energy to:
   - Play **Familiars** / **Courts** (they enter "ready"; can't attack unless they have Haste).
   - Cast **Invocations**.
5. **Combat** — Attack with any of your ready Familiars (see §7). Then end of turn.

A player **loses when their Spirit reaches 0** (or they must draw from an empty deck — they
lose on the next empty draw, "deck-out").

---

## 7. Combat

1. Attacker chooses which of their ready Familiars attack. Tapped/summoning-sick units can't.
2. Defender assigns blockers (each blocker blocks one attacker). **Ward** Familiars are
   bulwarks: when one blocks, it takes 1 less combat damage, so Earth units brick-wall attackers.
3. Damage is simultaneous:
   - Blocked attacker and blocker deal their Attack to each other. A Familiar with Health ≤
     0 is destroyed (to the Aether).
   - **Pierce:** excess attacker damage over the blocker's Health spills to the opponent's Spirit.
   - **Unblocked** attacker deals its Attack to the opponent's Spirit.
   - **Channel:** controller heals Spirit equal to combat damage that Familiar dealt.
4. Spirit Shields (Temperance) absorb damage before Spirit is lost.

---

## 8. Why this is skill-based (design rationale)

- **No mana screw/flood:** any card can be energy, so you always curve out. Removes the #1
  luck factor of TCGs.
- **Card selection everywhere:** Fool, High Priestess, Hermit, Page Scout, mulligan — lots of
  ways to smooth draws and reward planning.
- **Deterministic effects:** no coin flips or random targeting; outcomes follow from choices.
- **Rich combat math:** blocking, Ward soaking, Pierce, and combat tricks (Strength, Emperor,
  Chariot) create deep "do I attack / do I block" puzzles.
- **Resource tension:** every Channel decision trades a future card for present energy.

We **prove** it: in `simulate.py` a heuristic "skilled" AI plays vs a "naive" AI. Target
results — skilled win rate **≥ 65%**, mirror matches **~50%**, average game length **8–14
turns** (long enough for decisions to matter, short enough to stay tense).

---

## 9. Open tuning knobs (iterated via simulation)

- Starting Spirit (20).
- Familiar cost formula `ceil(N/2)`.
- Court stat lines and abilities.
- Invocation costs/effects.
- Opening hand size & mulligan.

> See `BALANCE_LOG.md` for the data-driven changes made after each simulation run.
