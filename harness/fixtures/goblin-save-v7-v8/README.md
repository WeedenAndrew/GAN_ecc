# Goblin-Flip save v7 -> v8 (migration fixture)

First case for the `migrate` contract job (docs/plans/universal-language-adapter-2026-12-01.md, item 3).
Goblin-Flip itself is read-only here; nothing in it was changed.

Goblin-Flip keeps its save in secure storage (`lib/game_state_store.dart:27`, key
`goblin_flip.game_state.v1`), so the repository holds no save files to copy. The two saves in
`saves/` are written field for field from `GameState.toJson` (`lib/game_state.dart:658-673`,
nested `PendingWager.toJson` :64 and `PendingSpeedFlip.toJson` :152) at Goblin-Flip commit
f784e46, with `currentSchemaVersion = 7` (`lib/game_state.dart:210`). v8 does not exist yet: a
spec that adds it declares this section, and its runner prints the migrated save on stdout.

    ## Migration
    - from `7`
    - to `8`
    - fixtures `saves`
    - runner `tool/migrate_save.dart`

`migration.md` holds the same section as a spec would. `fixtures` is relative to the spec's directory (copy this folder beside the spec); `runner` is
relative to the project and receives one copied save path as its only argument.
