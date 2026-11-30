## WHERE IT STANDS

- Adapters require version-1 `adapter.toml` command argv arrays, one JSON object on stdin/stdout, stderr logging, and no shell dispatch; completed test/compiler failures still exit 0, while dispatch errors exit 2. — `C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/README.md § Language adapter contract, version 1`
- The probe exercises all ten commands, including invalid-source rejection and restoration, exact test outcomes, slice rings, seams, dead-code inspection, and two compiling mutants. — `C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/probe.py § fixture; compile_check; dead; mutants`
- Missing tools, unresolved requested symbols, malformed responses, timeouts, and unfinished tests must fail closed. — `C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/README.md § Language adapter contract, version 1`
- Generated files must remain within the new language directory; the tool-disabled writer receives the evidence map, contract, and probe schema, with one repair retry. — `C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/README.md § Formulating a new adapter`
- Generated adapters remain “probed, unsigned”; successful probing does not make the real loader accept them. — `C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/README.md § Formulating a new adapter`

## THE MAP

```text
 [A: hand off current ledger] <--- [OFFLINE TYPESCRIPT EDIT ADAPTER]
       retain evidence gaps                    |
                                               v
                                 [B: close public-evidence gaps]
                                               |
                                               v
                                 same fixture-local design,
                                 then writer + runtime probe
```

The route split is a synthesis judgment, not an observed implementation result. [unverified]

## ROUTES

**A — Hand off the current ledger.** Scope: the copied-compiler design and evidence below, with unresolved details explicitly delegated to later verification. Estimated additional research: 1–2k tokens / 10–20 minutes / money unknown because execution and research rates were not supplied. [unverified] Tools: fixture-local TypeScript compiler API, Node filesystem APIs, `node:test`, strict assertions, and JUnit reporting; these have upstream precedent, but package layout and precise fixture behavior remain unresolved. Adoption requires copying and validating the compiler, implementing contract translation, and passing the probe; no additional test-runner package is required. — [Compiler API guide](https://github.com/microsoft/TypeScript/wiki/Using-the-Compiler-API), [Node test runner](https://nodejs.org/download/release/v26.5.0/docs/api/test.html), `C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/probe.py § fixture and _run`

**B — Close narrow public-evidence gaps, then hand off the same design.** Scope: establish the tagged package entry points, exact exported API signatures, explicit supported compiler options, and reporter failure/exit behavior before the tool-disabled writer proceeds; retain runtime-dependent checks as acceptance gates. Estimated additional research: 4–8k tokens / 30–60 minutes / money unknown. [unverified] Tools: authoritative upstream documentation and tagged source; Context7 was unavailable to the workers and was not consulted. [unverified: worker-reported tool limitation] Adoption adds evidence-review time; it introduces no proposed installation or alternative dependency stack. [unverified]

The following ledger is shared by both routes; route B resolves its identified documentation gaps before handoff.

| Command / concern | Evidence, supported shape, and remaining limits |
|---|---|
| **Environment and containment** | Supplied facts: **Node v26.5.0 and npm 11.17.0 are on PATH**; working **TypeScript 6.0.3** exists at **`C:/Users/andre/Desktop/projects/Fantasy_Blackjack/frontend/node_modules/typescript`**; running Node on its **`bin/tsc`** prints **`Version 6.0.3`**. These were not independently checked. [unverified: supplied environment facts] The source installation must remain read-only; copy it into the adapter fixture’s **`node_modules/typescript`**. Add files only under **`harness/adapters/typescript/`**, and keep every copied compiler, generated file, report, and probe artifact inside that adapter’s fixture; no global or npm network installs are authorized. [unverified: supplied scope requirements] |
| **Contract envelope** | Manifest version 1 uses `[commands]` argv arrays; commands exchange one UTF-8 JSON object, use absolute `project` paths and relative source paths, and return inclusive 1-based spans. Exit 2 carries a `ValueError`, `RuntimeError`, or `OSError` error object; exit 0 includes completed test/compiler failures. **The worker summaries do not preserve every command’s complete request/response JSON schema**, so this ledger cannot substitute for the contract and probe schema. — `C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/README.md § Language adapter contract, version 1` |
| **detect** | The probe requires acceptance of its fixture and rejection of an empty project. Missing-directory rejection is also required by the supplied brief. — `C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/probe.py § fixture and _run`; [unverified: supplied brief requirement] `tsconfig.json` has a documented compiler-discovery path through `findConfigFile`; a complete TypeScript-marker policy and exact filesystem predicate signatures were not established by the workers. — [Compiler API guide](https://github.com/microsoft/TypeScript/wiki/Using-the-Compiler-API); [unverified: evidence gap] |
| **setup** | Node documents `fsPromises.cp(source, destination, { recursive: true })`, and `.cjs` uses CommonJS with package resolution supporting local `node_modules`. Copy first, load the fixture copy, and verify its reported version; the probe expects nonempty argv and string output. **The exact TypeScript 6.0.3 package entry layout and version-access API remain unestablished**, as does evidence that the proposed copy procedure leaves source bytes untouched. — [Node filesystem](https://nodejs.org/download/release/v26.5.0/docs/api/fs.html), [Node packages](https://nodejs.org/download/release/v26.5.0/docs/api/packages.html), `C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/probe.py § fixture and _run`; [unverified: remaining checks] |
| **slice: loading and spans** | The documented sequence is `findConfigFile(root, ts.sys.fileExists, "tsconfig.json")`, `readConfigFile`, `parseJsonConfigFileContent`, then `createProgram` from parsed filenames/options. Traverse project `SourceFile`s with `forEachChild`. Declaration spans use `getStart(sourceFile)` and end-exclusive `getEnd()`; convert the first offset and `end - 1` to lines, then add 1. A newline outside the node does not extend its declaration span. Exact v6.0.3 exported declarations were not fully verified. — [Compiler API guide](https://github.com/microsoft/TypeScript/wiki/Using-the-Compiler-API), [TypeScript v6.0.3 types source](https://raw.githubusercontent.com/microsoft/TypeScript/v6.0.3/src/compiler/types.ts) |
| **slice: resolution and rings** | Candidate references come from syntax traversal; semantic identity uses `getSymbolAtLocation`, `getAliasedSymbol`, and `getResolvedSignature`. Signature/type APIs can support signature-type edges. Dynamic or unresolved edges remain unknown, and unresolved requested targets fail closed. The probe requires ring 0 to contain the seed without its caller and ring 1 to contain both. **A complete signature-type traversal policy, ambiguous-symbol handling, and version-specific API signatures remain unverified.** — [Compiler API guide](https://github.com/microsoft/TypeScript/wiki/Using-the-Compiler-API), [TypeScript types source](https://raw.githubusercontent.com/microsoft/TypeScript/v6.0.3/src/compiler/types.ts), `C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/probe.py § fixture and _run` |
| **seams** | Exact entry keys are `file`, `symbol`, `signature`, `changed`, `calls`; exact call keys are `file`, `caller`, `callee`, `line`. `changed` must be a boolean, paths relative, and call lines positive integers. Use resolved declarations for identities and source positions for call lines. Cache correctness includes source-inventory hashes and post-build symbol resolution. — `C:/Users/andre/Desktop/projects/GAN_ecc/harness/edit_cache.py § seam_map; validate_map; _key; module docstring` |
| **seams: signature subset** | A conservative proposed representation is `seed(value: number): number`: function name, simple parameter names/types, and return type, assembled without initializers, comments, or bodies. This example is a proposed sanitizer-safe subset, not a verified fixture result. [unverified] The local sanitizer rejects `=>`, `=`, semicolons, quotes, newlines, comments, and malformed delimiters; arbitrary checker-rendered types therefore require validation and rejection when unsupported. The supplied requirement excludes body braces; the worker reports that the sanitizer permits some brace forms, so sanitizer acceptance alone does not prove compliance with that stricter requirement. — `C:/Users/andre/Desktop/projects/GAN_ecc/harness/edit_cache.py § _signature and validate_map`; [unverified: supplied stricter requirement] |
| **test: runner and CLI** | Supported interfaces are `require('node:test')`, `require('node:assert/strict')`, and `node --test-reporter=junit --test-reporter-destination=<fixture-path> --test <one-file.cjs>`. Use one explicitly selected file containing one fixed-name, non-skipped test. `.cjs` avoids requiring external Node declarations for the test harness. Exact numeric process exit behavior and destination completion for this fixture were not established by the workers. — [Node v26.5.0 test runner](https://nodejs.org/download/release/v26.5.0/docs/api/test.html), [Node strict assertions](https://nodejs.org/api/assert.html), [Node packages](https://nodejs.org/download/release/v26.5.0/docs/api/packages.html); [unverified: fixture and exit checks] |
| **test: JUnit and classification** | The tagged reporter emits `<testsuites>` and `<testcase>`, uses `<failure>` for failures and `<skipped>` for skipped/todo cases, and provides name/classname plus a file attribute when available; it does not define an explicit stable testcase ID. The probe demands exactly one PASS or one assertion-based BEHAVIOUR failure per requested file, no skipped/contract case, and report bytes matching returned `junit`. **Exact wrapper/count behavior, collection-error XML, runner-path ID mapping, and distinguishing AssertionError from other failures require verification; `<failure>` alone is insufficient evidence.** — [Node v26.5.0 JUnit reporter](https://raw.githubusercontent.com/nodejs/node/v26.5.0/lib/internal/test_runner/reporter/junit.js), `C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/probe.py § fixture and _run`, `C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/README.md § Language adapter contract, version 1` |
| **Native TypeScript execution** | Node’s native support strips erasable types and **does not type-check**; transformation-requiring syntax is limited, and `.ts` imports require explicit extensions. If `.cjs` tests load `.ts` source, that execution path needs its own compatibility check. The workers did not establish every restriction concerning tsconfig, package boundaries, or unsupported syntax. — [Node v26.5.0 TypeScript support](https://nodejs.org/download/release/v26.5.0/docs/api/typescript.html); [unverified: fixture compatibility] |
| **compile and check** | Use a real `createProgram` and `getPreEmitDiagnostics` for configuration, options, syntax, global, semantic, and enabled declaration diagnostics. Diagnostic data includes `category`, `code`, `file`, `start`, `length`, and `messageText`; use `flattenDiagnosticMessageText` and source line conversion. Both commands must accept valid source, reject a genuinely invalid replacement as CONTRACT with relative file, positive line, and nonempty message, then accept restored source. Builder blame for library source and tester blame for test source are adapter classifications, not TypeScript behavior. Diagnostics without a source location need an explicit policy; one was not established. — [TypeScript program source](https://raw.githubusercontent.com/microsoft/TypeScript/v6.0.3/src/compiler/program.ts), [TypeScript types source](https://raw.githubusercontent.com/microsoft/TypeScript/v6.0.3/src/compiler/types.ts), `C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/probe.py § compile_check`; [unverified: unlocated-diagnostic policy] |
| **Compiler options and versions** | TypeScript 6 release notes describe changed defaults including strict checking, `module: esnext`, release-time target `es2025`, checked side-effect imports, `libReplacement: false`, config-directory `rootDir`, and empty default `types`. Explicit options are needed to make fixture behavior deliberate, but the workers did not establish the minimum complete option set. Do not infer a need for `ignoreDeprecations: "6.0"`; the notes describe it as temporary suppression, not an acceptance requirement. The release notes are version-6 documentation rather than a patch-pinned execution result. — [TypeScript 6.0 release notes](https://www.typescriptlang.org/docs/handbook/release-notes/typescript-6-0.html) |
| **literals** | ECMAScript defines lowercase `true`, `false`, and `null`; the cited NativeError family includes `EvalError`, `RangeError`, `ReferenceError`, `SyntaxError`, `TypeError`, and `URIError`. Worker B did not verify the exact literal passage, and the summaries did not separately establish the base `Error` constructor citation. The probe checks configured spellings and a nonempty error-name list. — [ECMAScript literals](https://tc39.es/ecma262/2026/multipage/ecmascript-language-expressions.html), [ECMAScript fundamental objects](https://tc39.es/ecma262/2026/multipage/fundamental-objects.html), `C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/probe.py § fixture and _run`; [unverified: passage/base-Error evidence gap] |
| **mutants** | Tagged TypeScript source provides operator/literal `SyntaxKind`s and scanner token offsets; AST traversal and node ranges support deterministic operator, numeric, and boolean text replacements. Compile candidates and retain distinct changed sources that pass; the probe requires at least two. Exact scanner initialization/export signatures and two concrete compiling candidates were not established. No model grading is needed for this proposed deterministic gate. — [TypeScript types source](https://raw.githubusercontent.com/microsoft/TypeScript/v6.0.3/src/compiler/types.ts), [TypeScript scanner source](https://raw.githubusercontent.com/microsoft/TypeScript/v6.0.3/src/compiler/scanner.ts), `C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/probe.py § mutants`; [unverified: candidate success] |
| **dead** | Inspection can enable `noUnusedLocals`, `noUnusedParameters`, and `allowUnreachableCode: false`; tagged diagnostics include **6133** for an unused declared value and **7027** for unreachable code. Map supported findings to the required UNUSED/DEAD_CODE/UNREACHABLE categories; a comprehensive mapping was not established. Keep inspection options separate from ordinary compilation so the dead-code replacement remains otherwise valid. For `apply=false`, preserve source bytes; unsupported application must fail closed rather than guess removal spans. — [TSConfig reference](https://www.typescriptlang.org/tsconfig/), [TypeScript diagnostic definitions](https://raw.githubusercontent.com/microsoft/TypeScript/v6.0.3/src/compiler/diagnosticMessages.json), `C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/probe.py § dead` |
| **Minimal fixture and proof sequence** | Required ingredients are a named seed and a distinct caller invoking it, recorded relative paths/spans, separate one-test passing and assertion-failing files, a genuinely invalid replacement, an ordinarily valid dead-code replacement, literal mappings, and at least two distinct compiling mutants. An imported alias is a useful additional resolution check, but its fixture behavior is unverified. Verify valid → invalid → restored results for both compile/check; ring membership and spans; changed seed/unchanged caller seams and edge; test XML/count/classification; dead inspection with unchanged bytes; and mutant compilation. No fixture or command was executed during this research. — `C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/probe.py § fixture; compile_check; dead; mutants`, `C:/Users/andre/Desktop/projects/GAN_ecc/harness/edit_cache.py § seam_map and validate_map`; [unverified: proposed alias check and execution status] |

## VECTORS

| Vector | A — Current-ledger handoff | B — Close evidence gaps |
|---|---|---|
| **GROUND** | Ten-command probe defines acceptance. — `C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/probe.py § fixture and _run` | Same acceptance boundary. — `C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/probe.py § fixture and _run` |
| **GATES** | Writer inherits unresolved documentation details; runtime acceptance remains outstanding. [unverified] | Close public-evidence gaps first; runtime proof remains outstanding. [unverified] |
| **FIT** | Copied compiler plus Node builtins matches the requested minimal design. [unverified: supplied preference] | Same design, with more complete writer inputs. [unverified] |
| **SOURCES** | Primary docs/tagged source exist, with specific gaps recorded above. — [Compiler API guide](https://github.com/microsoft/TypeScript/wiki/Using-the-Compiler-API), [Node test docs](https://nodejs.org/download/release/v26.5.0/docs/api/test.html) | Inspect missing tagged metadata/API/reporter passages; findings not checked yet. [unverified] |
| **COST** | Estimated 1–2k tokens / 10–20 minutes / money unknown. [unverified] | Estimated 4–8k tokens / 30–60 minutes / money unknown. [unverified] |
| **TOOLS** | Compiler API, filesystem copying, builtin tests/assertions/JUnit. — [Compiler guide](https://github.com/microsoft/TypeScript/wiki/Using-the-Compiler-API), [Node fs](https://nodejs.org/download/release/v26.5.0/docs/api/fs.html), [Node tests](https://nodejs.org/download/release/v26.5.0/docs/api/test.html) | Same runtime tools; additional upstream-source review. [unverified] |
| **PITFALLS** | Native stripping does not check types; JUnit lacks explicit stable IDs. — [Node TS](https://nodejs.org/download/release/v26.5.0/docs/api/typescript.html), [JUnit source](https://raw.githubusercontent.com/nodejs/node/v26.5.0/lib/internal/test_runner/reporter/junit.js) | Research can reduce API uncertainty, but cannot establish fixture execution results. [unverified] |
| **PRIOR ART** | Official compiler and builtin-runner examples; relevant upstream issue evidence not checked. — [Compiler guide](https://github.com/microsoft/TypeScript/wiki/Using-the-Compiler-API), [Node tests](https://nodejs.org/download/release/v26.5.0/docs/api/test.html) | Same precedent; no prior research map supplied. [unverified: supplied context] |
| **PROOF** | Documentation evidence only; probe success not checked. — `C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/probe.py § fixture and _run` | Stronger documentation is proposed; probe success still not checked. [unverified] |
| **INDEPENDENCE** | Node docs/reporter share one upstream origin; TypeScript docs/source share another. — [Node reporter](https://raw.githubusercontent.com/nodejs/node/v26.5.0/lib/internal/test_runner/reporter/junit.js), [TypeScript source](https://raw.githubusercontent.com/microsoft/TypeScript/v6.0.3/src/compiler/types.ts) | More passages from those origins improve completeness, not independent corroboration. [unverified] |
| **REWORK TRAPS** | Tool-disabled writer and one retry magnify omitted evidence. — `C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/README.md § Formulating a new adapter` | Resolve package/API/options/reporting gaps before that constrained handoff. [unverified] |

## RECOMMENDED

**B — Close the narrow public-evidence gaps**, because the tool-disabled writer has only one repair retry, making missing package/API/reporting details costly to leave implicit. — `C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/README.md § Formulating a new adapter`

## SOURCES

Local acceptance sources:

- `C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/README.md` — §§ Language adapter contract, version 1; Formulating a new adapter.
- `C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/probe.py` — whole file; worker references to fixture, `_run`, compile_check, dead, mutants, main.
- `C:/Users/andre/Desktop/projects/GAN_ecc/harness/edit_cache.py` — whole file; module docstring, `_signature`, `_key`, seam_map, validate_map.

Supplied paths and containment requirements, not independently inspected:

- `C:/Users/andre/Desktop/projects/Fantasy_Blackjack/frontend/node_modules/typescript`
- `C:/Users/andre/Desktop/projects/Fantasy_Blackjack/frontend/node_modules/typescript/bin/tsc`
- `harness/adapters/typescript/`
- Fixture-relative `node_modules/typescript`
- `research/run.sh` — supplied orchestration reference; not inspected.

Public sources used:

- [TypeScript Compiler API guide](https://github.com/microsoft/TypeScript/wiki/Using-the-Compiler-API)
- [TypeScript v6.0.3 program.ts](https://raw.githubusercontent.com/microsoft/TypeScript/v6.0.3/src/compiler/program.ts)
- [TypeScript v6.0.3 types.ts](https://raw.githubusercontent.com/microsoft/TypeScript/v6.0.3/src/compiler/types.ts)
- [TypeScript v6.0.3 scanner.ts](https://raw.githubusercontent.com/microsoft/TypeScript/v6.0.3/src/compiler/scanner.ts)
- [TypeScript v6.0.3 diagnosticMessages.json](https://raw.githubusercontent.com/microsoft/TypeScript/v6.0.3/src/compiler/diagnosticMessages.json)
- [TypeScript TSConfig reference](https://www.typescriptlang.org/tsconfig/)
- [TypeScript 6.0 release notes](https://www.typescriptlang.org/docs/handbook/release-notes/typescript-6-0.html)
- [Node v26.5.0 filesystem](https://nodejs.org/download/release/v26.5.0/docs/api/fs.html)
- [Node v26.5.0 packages](https://nodejs.org/download/release/v26.5.0/docs/api/packages.html)
- [Node v26.5.0 test runner](https://nodejs.org/download/release/v26.5.0/docs/api/test.html)
- [Node assert documentation — unversioned](https://nodejs.org/api/assert.html)
- [Node v26.5.0 JUnit reporter source](https://raw.githubusercontent.com/nodejs/node/v26.5.0/lib/internal/test_runner/reporter/junit.js)
- [Node v26.5.0 TypeScript support](https://nodejs.org/download/release/v26.5.0/docs/api/typescript.html)
- [ECMAScript 2026 expressions and literals](https://tc39.es/ecma262/2026/multipage/ecmascript-language-expressions.html)
- [ECMAScript 2026 fundamental objects](https://tc39.es/ecma262/2026/multipage/fundamental-objects.html)

## CONCEPTS

```concepts
fixture-local-compiler: Copy the supplied read-only compiler into the adapter fixture; exact package entry layout remains unverified. https://nodejs.org/download/release/v26.5.0/docs/api/fs.html
stripping-versus-checking: Native TypeScript execution strips types; actual checking requires the compiler path. https://nodejs.org/download/release/v26.5.0/docs/api/typescript.html
semantic-rings: Resolve symbols, aliases, and calls semantically; unresolved requested targets fail closed. C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/README.md § Language adapter contract, version 1
sanitized-seams: Exact seam keys and conservative signature validation are acceptance requirements. C:/Users/andre/Desktop/projects/GAN_ecc/harness/edit_cache.py § _signature and validate_map
junit-runtime-proof: Reporter source supports XML structure, while exact counts, identifiers, classification, and byte equality remain runtime checks. https://raw.githubusercontent.com/nodejs/node/v26.5.0/lib/internal/test_runner/reporter/junit.js
inspection-only-dead-code: Separate unused/unreachable inspection options from ordinary compilation and preserve bytes for apply=false. C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/probe.py § dead
evidence-before-handoff: A tool-disabled writer with one retry makes missing API evidence a rework risk. C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/README.md § Formulating a new adapter
```

## COVERAGE

Written by research/run.sh from the checked brief, not by a model. Every section of every source, and who read it in full.

| section | file | heading | chars | read by |
|---|---|---|---:|---|
| F1.S1 | C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/README.md | Language adapter contract, version 1 | 2847 | Worker A |
| F1.S2 | C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/README.md | Formulating a new adapter | 3449 | Worker A |
| F2.S1.1 | C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/probe.py | (whole file) (part 1/2) | 11996 | Worker A |
| F2.S1.2 | C:/Users/andre/Desktop/projects/GAN_ecc/harness/adapters/probe.py | (whole file) (part 2/2) | 150 | Worker A |
| F3.S1 | C:/Users/andre/Desktop/projects/GAN_ecc/harness/edit_cache.py | (whole file) | 8418 | Worker B |

Pivot round skipped: round 1 input tokens 998487 exceeded the ceiling 400000.

## YOUR CALL

Which route: hand off the smallest dependency-free design with the missing evidence explicitly recorded, or first establish the remaining public toolchain facts for that design?
