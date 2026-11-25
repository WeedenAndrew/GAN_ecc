# Feature: Goblin-Flip's stage ladder, the rules behind the stage map

Goblin-Flip grows from one table (the Goblin's coin flip) into a ladder of
creatures. This spec is the ladder's rules only: which stages exist, when one
unlocks, and whether the player may enter it. The map screen and the swipe
between stages are Flutter and come later; they call these rules.

A stage unlocks **the first time** the balance reaches its threshold and stays
unlocked after later losses (Andrew, 2026-11-25 12:59 AM: "lets apply the gate
at the first time they hit 10k"). So the rules work on a high-water mark, the
highest balance ever reached, not on the current balance.

Starting stages: Goblin, then Dwarf. The Dragon boss is a later spec.

## Language

dart

## What it must do

- `stageIds` lists the stages in ladder order: `goblin`, then `dwarf`.
- `dwarfUnlockBalance` is 10000.
- `highWaterMark(previous, balance)` is the larger of the two: the highest
  balance the player has ever reached, once the new balance is seen.
- `unlockedStageIds(highWaterMark)` is every stage the player may enter, in
  ladder order. The Goblin is always unlocked. The Dwarf is unlocked when the
  high-water mark is 10000 or more.
- `canEnter(stageId, highWaterMark)` is true when that stage is unlocked,
  false when it exists but is still locked.

## Errors — raise `ArgumentError`

- `highWaterMark` with a negative `previous` or `balance`.
- `unlockedStageIds` or `canEnter` with a negative high-water mark.
- `canEnter` with a stage id that is not in `stageIds` (for example `dragon`,
  which does not exist yet).

## Edge cases that must be handled

- Exactly 10000 unlocks the Dwarf; 9999 does not.
- A high-water mark of 0 still unlocks the Goblin.
- A balance below the previous high-water mark leaves the mark unchanged
  (a loss never relocks a stage).
- Equal `previous` and `balance` give that same value.

## Non-functional

- Pure functions and constants: no I/O, no clock, no randomness, no global
  state. Plain Dart, no packages.
- The ladder is data: adding a stage later means a new id and threshold, not
  new branches in every function.

## Examples

- `highWaterMark(9000, 10000)` → `10000`
- `highWaterMark(12000, 50)` → `12000`
- `highWaterMark(0, 0)` → `0`
- `unlockedStageIds(0)` → `["goblin"]`
- `unlockedStageIds(9999)` → `["goblin"]`
- `unlockedStageIds(10000)` → `["goblin", "dwarf"]`
- `canEnter("goblin", 0)` → `true`
- `canEnter("dwarf", 12000)` → `true`
- `canEnter("dwarf", 9999)` → `false`
- `canEnter("dragon", 50000)` raises `ArgumentError`
- `highWaterMark(-1, 5)` raises `ArgumentError`
- `unlockedStageIds(-1)` raises `ArgumentError`

## Resources

none — pure rules on integers and strings; no infrastructure.

## Contract

- **Module:** `package:feature/feature.dart`
- **Public:** `stageIds`, `dwarfUnlockBalance`, `highWaterMark`, `unlockedStageIds`, `canEnter`
- **Signature:** `const List<String> stageIds`
- **Signature:** `const int dwarfUnlockBalance`
- **Signature:** `int highWaterMark(int previous, int balance)`
- **Signature:** `List<String> unlockedStageIds(int highWaterMark)`
- **Signature:** `bool canEnter(String stageId, int highWaterMark)`
- **Raises:** `ArgumentError` as listed under Errors
- **Side effects:** none.
- **Frozen:** yes
