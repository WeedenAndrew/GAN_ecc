# Edit rounds drill

`test_edit_rounds.py` copies fixture into a temporary Git repository and uses
`stub_agent.py` for every agent call. No model is called. Cases are inside,
outside-then-fixed, and missed-caller. The last adds a negative-input guard to
cartTotal in its temporary fixture: its stack identifies lib/cart.dart, beyond
doubleValue's initial one-ring slice. Round two widens and removes that guard.
An additional frozen-regression case passes the generated negative-input tests
but breaks both existing positive-input tests; only a builder repair can pass.

Run with harness/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider
harness/test_edit_rounds.py. End-to-end cases launch the existing rounds venv
with Git Bash; Dart and the analyzer tool's dependencies must be installed.

Edit specs use `- project \`folder\`` (relative to spec.md), repeatable
`- symbol \`lib/file.dart\` \`symbol\``, and optional `- new \`lib/new.dart\``.
The project must have a clean Git checkout and cached pub dependencies.
Runs clone that baseline locally, then create a branch/worktree under run for
each build. The source checkout's index, branches and working tree stay intact.
Builder JSON is documented in edit_rounds.py. Final rounds.json records the
worktree/branch, frozen project test identities, and any widening.
