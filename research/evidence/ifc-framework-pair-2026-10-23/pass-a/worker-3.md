Q1: The iaa pipeline, once it runs as a service, needs these resource kinds. The sections name them, but none of them exists yet:
- **Scheduled collectors:** recurring pulls of IAA listing and history data, and of VinCheck Read B. It must not scrape bot-protected pages. (`F6.S4`, `F6.S7`)
- **Storage:** raw snapshots in gitignored `data/raw/`, such as the VinCheck CSV (13,194 rows at `generatedAt` 2026-10-23). (`F6.S7`)
- **Database:** normalized comparables and a separate record per read. Make names are truncated and 3,631 rows are case-split duplicates, so normalization is needed first. (`F6.S7`, `docs/vincheck-profile.md`)
- **Secrets:** a visor.vin API key (paid per call) and an IAA account credential, which does not exist yet. (`F6.S7`)
- **Model or compute jobs:** ratio and scenario estimates per route. Forecasting horizon is an open question. (`F6.S2`, `F6.S5`)
- **Constraints:** authorised sources only. IAA Buy Now returned an Imperva bot-protection response and was not worked around. The third-party IAA scraper is rejected. VinCheck (CC BY 4.0) needs attribution. The two price reads (asking vs auction sale) are never averaged. (`F6.S7`)

Q2: Encore TypeScript: test command is `encore test`, which "automatically sets up all necessary infrastructure in test mode" after you set the `test` script in `package.json`; Vitest is recommended. Pytest does not apply, so Vitest or `encore test` replaces it. — https://encore.dev/docs/ts/develop/testing.md
- Docker or cloud account for tests: the testing page does not say. Install page says Docker is needed for `encore run` (local PostgreSQL). — https://encore.dev/docs/ts/install
- Encore Go: not fetched; no test command verified. Not found.
- Nitric Python: no testing docs found on nitric.io/docs (Python supported; `nitric start` runs locally; no test command shown). Python SDK needs 3.11+ (search snippet, not verified on PyPI). Pytest would have to be the grader by default, but no official Nitric test command was found. — https://nitric.io/docs

Q3: Encore: Free plan uses Encore Cloud free "subject to Fair Use limits"; more than 2 cloud environments needs Pro; Pro lists previews, custom domains and guaranteed retention; 14-day Pro trial. Prices and fair-use limits are not on the billing page. — https://encore.dev/docs/platform/management/billing (points to https://encore.dev/pricing, not fetched). Third-party only: Pro $49/user/month and conflicting free tracing allowances (1M vs 10M events). Not verified.
- Self-host: Encore framework is open source; for production you use your own AWS or GCP account and pay the provider directly. — https://encore.dev/docs/platform/management/billing
- Nitric: no official pricing page found. Third-party says the framework is free, Apache 2.0, with cloud costs paid to the provider. Not verified. — https://nitric.io/docs (pricing not found)

Q4: Encore: built-in local dashboard (service catalog, API explorer, tracing) opened by `encore run`. Snippet only, not fetched. — https://encore.dev/docs/dev-dash
- Windows install: `iwr https://encore.dev/install.ps1 | iex`, plus Docker running. Low cost. — https://encore.dev/docs/ts/install
- Eject: `encore build docker` produces a Docker image; Terraform provider for resources Encore does not manage. — https://encore.dev/docs/migrate-away.md
- MCP or LLM instructions file: not found in my searches for either framework.
- Nitric: local emulator via `nitric start`; dashboard for schedules and topics. Windows has no install command on the page; use pre-built binaries from the releases page. Docker is a listed prerequisite (Buildx and Git too). Cost: manual binary plus Docker. — https://nitric.io/docs/installation, https://nitric.io/docs
- Nitric MCP or LLM guidance: not found.

Q5: No dated, Windows-specific or lock-in issue thread was found.
- Encore: the cached issues page is from about mid-2024 and lists no Windows issue. Stale. — https://redirect.github.com/encoredev/encore/issues
- Encore lock-in: the official migrate-away page says under 1% of code is Encore-specific. Undated, vendor-written. — https://encore.dev/docs/migrate-away.md
- Nitric: SDK described as early stage with possible breaking changes (undated libraries.io snippet). — https://libraries.io/pypi/nitric
- Nitric: release 1.16.1 (2024-11-29) fixed GCP provider output issues. — https://data.safetycli.com/changelogs/nitric
- Nitric: about 44 open issues on the main repo (AlternativeTo, undated). — https://alternativeto.net/software/nitric/about
- Not found: Ejecting complaints, missing resource types, Python SDK gap issues, HN or Reddit threads, abandonment signals, with dates.

Uncertain:
- Whether `encore test` needs Docker or a cloud account (not stated).
- Encore Go and Nitric Python test commands.
- Encore pricing and tracing allowance (official pricing page not fetched).
- Nitric pricing: no official source found.
- Encore dev dashboard detail (snippet only).
- Currency of all version and date claims: no page showed a release date except the Nitric changelog entry.
