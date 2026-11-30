# Feature: Fantasy_Blackjack's double-down rules

Fantasy_Blackjack's roadmap lacks double down. This spec is the rules only, as a
pure standalone module: whether a hand may double, and what a doubled hand
pays. Table, the API and the UI call these rules later; wiring them into
`Table._resolve_round()` happens outside the loop.

House rules (vault note, Fantasy_Blackjack.md): 6 decks, dealer stands on
soft 17, blackjack pays 3:2, double after split on, no resplitting aces.
Ranks are strings, so the module does not import Fantasy_Blackjack.

## What it must do

- DD-R1 (approved 2026-11-29): `can_double(ranks, after_split=False, split_aces=False)`
  says whether the hand may double now.
  - Ranks are `"A"`, `"2"` to `"10"`, `"J"`, `"Q"`, `"K"`; suits play no part.
  - Any two-card hand may double (no 9-11-only limit), including after a
    split, because double after split is on.
  - Three or more cards → `False` (the hand has already been hit).
  - A natural (an ace and a ten-value card) with `after_split` false →
    `False`: it settles before the player acts. After a split, ace plus a
    ten-value card is plain 21 and may double.
  - `split_aces` true → `False`: split aces get one card each and no further
    action.
  - Done when the examples below pass as fixed tests.
- DD-R2 (approved 2026-11-29): `doubled_result(bet, outcome)` is the
  player's net change in chips for a doubled hand. Doubling puts up a second
  stake equal to the first, and a doubled hand is never a blackjack, so it
  never pays 3:2.
  - `"win"` → `2 * bet`; `"push"` → `0` (both stakes come back);
    `"lose"` → `-2 * bet`.
  - Chips are whole numbers: `int` only, no floats, no rounding.
  - Done when the examples below pass as fixed tests.

## Errors — raise `ValueError`

- `doubled_result` with a `bet` that is not an `int` (a `bool` is not an
  `int` here), or a `bet` of 0 or less.
- `doubled_result` with an `outcome` other than `"win"`, `"push"` or
  `"lose"` (case matters; `"blackjack"` is refused).
- `ranks` is not a list.
- `ranks` has fewer than 2 cards.
- Any rank is not one of the 13 above (case matters: `"a"` is refused).
- `after_split` or `split_aces` is not a `bool`.
- `split_aces` true while `after_split` is false.

## Edge cases that must be handled

- Ten-value cards are `"10"`, `"J"`, `"Q"`, `"K"`: `["A", "Q"]` is a natural
  and cannot double; after a split it can.
- A pair of aces that has not been split is two cards and may double.
- Three cards totalling 11 still cannot double.
- `doubled_result(1, "lose")` is `-2`: the smallest bet still doubles.

## Non-functional

- Pure functions: no I/O, no clock, no randomness, no global state.
  Standard library only.
- The caller's list is never modified.

## Resources

none — pure calculation on strings and booleans; no infrastructure.

## Contract

- **Module:** `feature`
- **Public:** `can_double`, `doubled_result`
- **Signature:** `can_double(ranks: list[str], after_split: bool = False, split_aces: bool = False) -> bool`
- **Signature:** `doubled_result(bet: int, outcome: str) -> int`
- **Returns:** `can_double`: `True` when the hand may double now, otherwise `False`. `doubled_result`: the net chip change as an `int`.
- **Raises:** `ValueError` in every case listed under Errors
- **Side effects:** none.
- **Frozen:** yes

## Examples

- `can_double(["5", "6"])` → `True`
- `can_double(["10", "7"])` → `True`
- `can_double(["5", "3", "2"])` → `False`
- `can_double(["A", "K"])` → `False`
- `can_double(["K", "A"], True)` → `True`
- `can_double(["A", "9"], True, True)` → `False`
- `can_double(["9"])` raises `ValueError`
- `can_double(["a", "9"])` raises `ValueError`
- `can_double(["9", "9"], False, True)` raises `ValueError`
- `doubled_result(100, "win")` → `200`
- `doubled_result(100, "push")` → `0`
- `doubled_result(25, "lose")` → `-50`
- `doubled_result(0, "win")` raises `ValueError`
- `doubled_result(True, "win")` raises `ValueError`
- `doubled_result(100, "blackjack")` raises `ValueError`
- `doubled_result(100, "Win")` raises `ValueError`

## Do Not

- Do not decide the outcome: comparing totals and dealer play stay in
  `rules.py`.
- No bankroll or balance checks.
- No payout or stake arithmetic outside the approved requirements.
- No drawing, dealing or randomness.
- No imports from Fantasy_Blackjack.
- Do not modify the caller's list.
