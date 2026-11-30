# Feature: Fantasy_Blackjack's split rules

Fantasy_Blackjack's roadmap lacks split. This spec is the rules only, as a
pure standalone module: whether a hand may split, and what one split hand
pays. Table, the API and the UI call these rules later; wiring them into
`Table` happens outside the loop.

House rules (vault note, Fantasy_Blackjack.md): 6 decks, dealer stands on
soft 17, blackjack pays 3:2, double after split on, no resplitting aces.
Ranks are strings, so the module does not import Fantasy_Blackjack.

## What it must do

- SP-R1 (approved 2026-11-29): `can_split(ranks, hands=1, split_aces=False)`
  says whether the hand may split now.
  - Ranks are `"A"`, `"2"` to `"10"`, `"J"`, `"Q"`, `"K"`; suits play no part.
  - Exactly two cards of the same rank → `True`. Two different ten-value
    cards (`["K", "Q"]`) → `False`: only matching ranks split.
  - Three or more cards → `False` (the hand has already been hit).
  - `split_aces` true → `False`: aces are not resplit.
  - `hands` is how many hands the player holds from this starting hand
    (1 = not split). At most 4 hands, so `hands` 4 → `False`.
  - Done when the examples below pass as fixed tests.
- SP-R2 (approved 2026-11-29): `split_result(bet, outcome)` is the player's
  net change in chips for one split hand. Each split hand carries a stake
  equal to the original bet. A split hand is never a blackjack (a split ace
  plus a ten-value card is plain 21), so it never pays 3:2.
  - `"win"` → `bet`; `"push"` → `0`; `"lose"` → `-bet`.
  - Chips are whole numbers: `int` only, no floats, no rounding.
  - Done when the examples below pass as fixed tests.

## Errors — raise `ValueError`

- `ranks` is not a list.
- `ranks` has fewer than 2 cards.
- Any rank is not one of the 13 above (case matters: `"a"` is refused).
- `hands` is not an `int` (a `bool` is not an `int` here), or is below 1 or above 4.
- `split_aces` is not a `bool`.
- `split_aces` true while `hands` is 1.
- `split_result` with a `bet` that is not an `int` (a `bool` is not an
  `int` here), or a `bet` of 0 or less.
- `split_result` with an `outcome` other than `"win"`, `"push"` or
  `"lose"` (case matters; `"blackjack"` is refused).

## Edge cases that must be handled

- `["10", "10"]` splits; `["10", "J"]` does not.
- A pair of aces that has not been split may split once; split aces may not split again.
- Three matching cards (`["8", "8", "8"]`) cannot split.
- `split_result(1, "win")` is `1`: the smallest bet still settles.

## Non-functional

- Pure functions: no I/O, no clock, no randomness, no global state.
  Standard library only.
- The caller's list is never modified.

## Resources

none — pure calculation on strings, ints and booleans; no infrastructure.

## Contract

- **Module:** `feature`
- **Public:** `can_split`, `split_result`
- **Signature:** `can_split(ranks: list[str], hands: int = 1, split_aces: bool = False) -> bool`
- **Signature:** `split_result(bet: int, outcome: str) -> int`
- **Returns:** `can_split`: `True` when the hand may split now, otherwise `False`. `split_result`: the net chip change as an `int`.
- **Raises:** `ValueError` in every case listed under Errors
- **Side effects:** none.
- **Frozen:** yes

## Examples

- `can_split(["8", "8"])` → `True`
- `can_split(["10", "10"])` → `True`
- `can_split(["K", "Q"])` → `False`
- `can_split(["A", "A"])` → `True`
- `can_split(["8", "8", "8"])` → `False`
- `can_split(["8", "8"], 3)` → `True`
- `can_split(["8", "8"], 4)` → `False`
- `can_split(["A", "A"], 2, True)` → `False`
- `can_split(["8"])` raises `ValueError`
- `can_split(["8", "8"], 0)` raises `ValueError`
- `can_split(["8", "8"], True)` raises `ValueError`
- `can_split(["8", "8"], 1, True)` raises `ValueError`
- `split_result(100, "win")` → `100`
- `split_result(100, "push")` → `0`
- `split_result(25, "lose")` → `-25`
- `split_result(1, "win")` → `1`
- `split_result(0, "win")` raises `ValueError`
- `split_result(True, "win")` raises `ValueError`
- `split_result(100, "blackjack")` raises `ValueError`
- `split_result(100, "Win")` raises `ValueError`

## Do Not

- Do not deal or draw the second card of each split hand.
- No bankroll or bet checks.
- Do not decide the outcome: comparing totals and dealer play stay in `rules.py`.
- No 3:2 payout anywhere in this module.
- A split hand that is then doubled is settled by `doubled_result`
  (blackjack-double-down), not here.
- No totalling of hands across a split.
- No imports from Fantasy_Blackjack.
- Do not modify the caller's list.
