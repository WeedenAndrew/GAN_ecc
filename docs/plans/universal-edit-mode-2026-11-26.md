# Universal edit mode: language adapters that formulate themselves (2026-11-26) — SIGNED 2026-11-26 10:57 AM

Andrew 10:52 AM: "lets evolve the universal language adapter to be a universal edit mode, that utilizes the adapter and our doc research to understand scope of the language and formulate itself, I'm approving 2 and 3". Goal (Projects/GAN_ecc.md § Finalized goal): score well on SWE-bench Verified against Prism's 82.0%, also on PrismML's Bonsai models locally. SWE-bench is Python patches to existing repos, so Python is the first adapter that must be real.

## 1. The adapter contract (one per language)
Today edit mode is Dart-wired: `dart_tools/slice.dart`, `seams.dart`, `dart test` JSON in `edit_rounds.py`, `dart_mutate.py`, Dart literals in `anchors.py`, `dart_units.py` splicing. Each becomes a call through an adapter:

`harness/adapters/<language>/adapter.toml` + small scripts, exposing one JSON-in / JSON-out command per job:
- `detect`: is this project this language (markers like pubspec.yaml, pyproject.toml/setup.py)?
- `setup`: install dependencies into an isolated env (pub get; venv + pip install -e .).
- `slice FILE SYMBOL --rings N`: the declaration's span plus one ring (callers' enclosing declarations, project callees, signature types), each file+lines. Same JSON shape `edit_slice.py` reads today.
- `seams SPANS`: signatures only, for the blind-spot map.
- `test PROJECT [IDS]` → JUnit XML (the one format `classify.py` already reads); `compile`/`check` → errors mapped to CONTRACT blame.
- `literals`: the example dialect (true/false/null vs True/False/None) and the core error names.
- `mutants FILE`: rule-based mutants for the Gated Quest.
- `dead FILE`: unused declarations after an edit, for the overseer cleanup commit.
Everything language-neutral stays shared and unchanged: the slice gate (no changed line outside the spans), edit cache, seam tests, widening, cleanup commit, ratchet, classify, Quest. Dart is ported behind the contract first, byte-identical (its drills are the proof), then Python is added.

## 2. Python adapter (approved item 2)
- slice/seams from the stdlib `ast` + a project-wide name index (callers found by name and import resolution; dynamic calls recorded as unknown, never guessed). Tree-sitter only if `ast` proves too weak on real repos.
- test: pytest with `--junit-xml`, in the project's own venv; compile/check: `python -m py_compile` + import of the touched modules.
- mutants: reuse `mutation.py`'s Python rules; literals: Python, as today.
- `## Edit` accepts `## Language python` (or no Language); rule 2's edit amendment applies unchanged.
- Proof: the edit drill ported to a Python fixture (slice, in-slice edit passes the gate, out-of-slice refused, seam tests, cleanup commit), plus the Dart edit drill still identical.

## 3. Self-formulating adapters (the "formulate itself" part)
For a language with no adapter, `harness/adapters/formulate.py LANG`:
1. **Doc research**: a research-runner question (Codex, cheap pins) plus Context7 for the language's public toolchain docs (test runner and its machine-readable reporter, package manager, parser/analyzer able to give declarations and references, compiler diagnostics) → an evidence ledger with sources.
2. **Draft**: a model writes `adapter.toml` + scripts from that ledger only.
3. **Probe gate (tooling, never a model)**: a generated tiny fixture project in that language must pass every contract command: detect, setup, a passing and a failing test converted to JUnit, a compile error mapped, a slice of a known function with its known caller, seams, at least N mutants that compile. Any miss → the draft goes back once with the exact failure, then stops.
4. **Andrew signs** a probed adapter before any real run uses it (like approved-jobs.txt).
The formulator never edits shared code; it only adds `harness/adapters/<language>/`.

## 4. Issue to spec, no human (approved item 3)
`harness/issue_spec.py ISSUE REPO`: for SWE-bench-style runs.
- Locate: chunker BM25 + the Python adapter's name index find candidate symbols from the issue text and any traceback; the top few become `## Edit` symbols (widening handles misses).
- Write: a model drafts What it must do, Errors and Edge cases from the issue alone; `## Examples` only from code the issue itself shows (reproduction snippets, expected vs actual), never invented. A spec flag `## Autonomous` marks it, and spec_check accepts an empty Examples section only there.
- Blindness: SWE-bench's hidden tests are never read by any role; the tester writes tests from the spec, as today.
- Gate: spec_check as usual; no Andrew interview, but the run's evidence records that the spec was machine-written.

## 5. SWE-bench harness (after 1–4)
On the lab track's Linux VM: the official SWE-bench harness (Docker) scores patches; `research/quality`-style ledger per instance (resolved, rounds, tokens, cost). First milestone: 10 SWE-bench Verified instances end to end, hosted models; then the same 10 on Bonsai locally.

## Order and size
1 contract + Dart port (medium) → 2 Python adapter (medium) → 4 issue to spec (medium) → 3 formulator (large) → 5 harness (medium, needs the VM). Items 1–2 do not touch Monday's comparison: Dart behaviour must stay byte-identical.

## Signature
Andrew 2026-11-26 10:57 AM: "step 5 can be parked for later, and I'm signing the medium work to be ran now and then 3 to be worked after monday". Now: 1 (contract + Dart port), 2 (Python adapter), 4 (issue to spec), as Codex job universal-edit-mode. After Monday's comparison: 3 (formulator). Parked: 5 (SWE-bench harness).

Andrew 2026-11-26 11:03 AM: "I used a usage reset, so you can launch the bigger steps now as well": item 3 (formulator) moves from after Monday to now, as Codex job adapter-formulator, which starts only after universal-edit-mode is DONE (it builds on the adapter contract). Item 5 stays parked.
