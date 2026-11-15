# What is the best-practice way for Andrew to learn Go through real projects, and which of his projects should carry it

Andrew, 2026-11-15 14:22: "lets go with 1 moving it into a future learning
experience for studier with potential project plans to be utilized alongside
a gan research call for best practices". Option 1 dropped custom_Database's Go
front server (DoD box 6): every caller of the cache is Python and calls it
in-process, so a Go server in front would add hops with no job. Go is still
one of his skill tracks (Studier's certification plan: "the Tour of Go, then
the Phase 2 ingest service"), and CKAD pairs with it. He learns by reworking
what the loop builds, with LearnHarness teaching and Studier tracking, never by
having an agent write his learning code.

What he already has: Go is not installed yet (latest stable go1.27.4,
checked 2026-11-15); every API endpoint and resource must be declared in code
through Nitric (rule 29; the Nitric Go SDK's latest release is v1.2.0,
2025-09-05, with `NewApi` and `NewSqlDatabase`); everything runs locally under
`nitric start`, nothing is deployed. Known from custom_Database (2026-11-15):
Nitric's local gateway decodes a path before routing it, answers 500 for an
unmatched route, and serves APIs at `http://localhost:4001`.

What to answer, as of November 2026, from official sources first (go.dev,
the Go blog, pkg.go.dev, nitric.io, the Kubernetes and CNCF docs), with the
date each was read:
1. **A learning path** from zero to a production-shaped HTTP service in Go:
   the order of topics (modules, errors, interfaces, context, concurrency,
   `net/http`, `encoding/json`, `database/sql` and pgx, testing, profiling),
   with the official material for each, and what "best practice" means at
   each step (project layout, error wrapping, context cancellation, timeouts,
   table-driven tests, `go vet` and staticcheck).
2. **Which of his projects should carry the Go practice**, ranked, using the
   attached notes: pairs_Tracker's Phase 2 ingest service (N-PORT by filing
   date, daily prices, into PostgreSQL); a namespace-isolation gateway in
   front of custom_Database's HTTP service (per-agent tokens, each tied to one
   namespace), and whether that is a sound exercise or a false boundary when
   the service's own URL stays reachable locally; anything else in the notes.
   For each: what it teaches, what it needs first, and its size.
3. **Go with Nitric v1.2.0:** how to declare APIs and SQL databases in Go,
   how to test a Go service inside `nitric start` (and against a Python
   service there), and any known limits or open issues of the Go SDK.
4. **Go and CKAD:** which Go knowledge helps for CKAD (it is a kubectl exam,
   not a Go exam), so the two tracks are not oversold to each other.
5. A short list of mistakes that beginners in Go commonly make in HTTP
   services, each with the official guidance that prevents it.

Out of scope: writing any of the Go code; other languages; cloud
deployment; exam prices.

file: ../../~~vaults~~/engineering_Journal/Projects/Studier.md
file: ../../~~vaults~~/engineering_Journal/Projects/custom_Database.md
file: ../../~~vaults~~/engineering_Journal/Projects/pairs_Tracker.md
