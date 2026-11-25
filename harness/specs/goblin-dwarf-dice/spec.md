# Feature: the Dwarf's dice table, Goblin-Flip's second stage

The Dwarf rolls six-sided dice, two by default and more if the player chooses.
The player calls **high** or **low** against the middle of what those dice can
roll. Landing exactly on the middle is a **split**: the stake comes back.

This spec is the table's rules only: totals, which side a roll falls on, and
what a call returns. Rolling (the random source), the animation and the wager
screen are the app's; they call these rules with the dice already rolled, so
every result here is deterministic.

Rules from Andrew, 2026-11-25 3:20 AM ("exact is a split, on the dice roll";
then, choosing: a 7 on two dice returns the stake, the separate exact-total
bet is dropped, "but also implement the option for additional dice").

## Language

dart

## What it must do

- A roll is a `List<int>` of 1 to 6 dice, each showing 1 to 6.
- `diceTotal(dice)` is the sum of the dice.
- `rollSide(dice)` says where the total falls against the middle of the range,
  which is 3.5 times the number of dice:
  - above the middle → `"high"`;
  - below the middle → `"low"`;
  - exactly on the middle → `"split"`. That only happens with an even number of
    dice: 7 on two dice, 14 on four, 21 on six.
  - Compare with integers only: `2 * total` against `7 * dice.length`.
- `highLowResult(call, dice, wager)` is the player's net change in flips:
  - `call` is `"high"` or `"low"`.
  - The call matches the roll's side → `+wager`.
  - The roll is a split → `0` (the stake comes back).
  - Otherwise → `-wager`.

## Errors — raise `ArgumentError`

- An empty roll, or more than 6 dice.
- Any die below 1 or above 6.
- `highLowResult` with a `call` other than `"high"` or `"low"` (case matters;
  `"split"` is a result, not a call).
- A `wager` of 0 or less.
- The dice are checked first, so a bad roll is an error whatever is called.

## Edge cases that must be handled

- Two dice: 8 or more is high, 6 or less is low, 7 is a split.
- One die: 4 to 6 is high, 1 to 3 is low; one die never splits.
- Three dice: 11 or more is high, 10 or less is low; never a split.
- Four dice: 14 is a split.
- The highest and lowest rolls: six 6s is high, a single 1 is low.

## Non-functional

- Pure functions: no I/O, no clock, no randomness, no global state. Plain
  Dart, no packages.
- Integer arithmetic only; no doubles.
- The caller's list is never modified.

## Examples

- `diceTotal([3, 4])` → `7`
- `diceTotal([6, 6, 6])` → `18`
- `rollSide([3, 4])` → `"split"`
- `rollSide([4, 4])` → `"high"`
- `rollSide([1, 5])` → `"low"`
- `rollSide([4])` → `"high"`
- `rollSide([3])` → `"low"`
- `rollSide([5, 5, 1])` → `"high"`
- `rollSide([4, 3, 3])` → `"low"`
- `rollSide([4, 4, 3, 3])` → `"split"`
- `highLowResult("high", [4, 4], 100)` → `100`
- `highLowResult("low", [1, 5], 100)` → `100`
- `highLowResult("high", [1, 5], 100)` → `-100`
- `highLowResult("high", [3, 4], 100)` → `0`
- `highLowResult("low", [3, 4], 100)` → `0`
- `highLowResult("low", [1, 1, 1, 1, 1, 1], 25)` → `25`
- `diceTotal([])` raises `ArgumentError`
- `diceTotal([1, 1, 1, 1, 1, 1, 1])` raises `ArgumentError`
- `diceTotal([0, 4])` raises `ArgumentError`
- `rollSide([7, 1])` raises `ArgumentError`
- `highLowResult("split", [3, 4], 100)` raises `ArgumentError`
- `highLowResult("High", [3, 4], 100)` raises `ArgumentError`
- `highLowResult("high", [3, 4], 0)` raises `ArgumentError`

## Resources

none — pure rules on integers and strings; no infrastructure.

## Contract

- **Module:** `package:feature/feature.dart`
- **Public:** `diceTotal`, `rollSide`, `highLowResult`
- **Signature:** `int diceTotal(List<int> dice)`
- **Signature:** `String rollSide(List<int> dice)`
- **Signature:** `int highLowResult(String call, List<int> dice, int wager)`
- **Raises:** `ArgumentError` as listed under Errors
- **Side effects:** none.
- **Frozen:** yes
