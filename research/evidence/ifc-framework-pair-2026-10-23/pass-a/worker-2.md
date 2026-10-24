Q1: Profile `stand-in` (language python, module `harness/ifc/infra.py`) defines kinds `database, topic, cron, bucket, cache, secret, api`. Only four kinds have a syntax example and a declare regex: database (`SQLDatabase("name")`, `.put/.get/.keys`), topic (`Topic("name")`, `.publish`), cron (`CronJob("name", every="1h", run=fn)`) and secret (`secret("name")`). `bucket`, `cache` and `api` have neither. Forbidden files: `*.tf`, `*.tfvars`, `docker-compose*`, `compose*`, `serverless*`, `Pulumi*`, `cdk.json`, `template*`, `*.bicep`. Forbidden code: 12 regexes covering hand-made DB, Redis, broker, boto3, google.cloud, azure, terraform/kubectl CLIs, DATABASE_URL reads, and JS/TS clients. — ../policy/ifc.json § (whole file)

Vendor claims in the reference note:
- Encore TS shapes (`SQLDatabase`, `Topic` with `deliveryGuarantee`, `api({expose, method, path})`): **holds**. The examples match the Encore page dated Mar 17, 2026. — https://encore.dev/blog/what-is-infrastructure-from-code § (code examples); F2.S3
- "Supports TypeScript and Go; also links Python and Rust variants": **not holding** for Python and Rust. The same page names only TypeScript and Go as supported, says Python support is "more limited today", and describes Rust as "entering beta soon". — https://encore.dev/blog/what-is-infrastructure-from-code
- "Licence not stated on that page": true for that page, but the repo states MPL 2.0 (see Q2). — F2.S3
- Local Docker Postgres, RDS/SNS/SQS, Cloud SQL/Pub/Sub: **not checked**.
- Nitric "many languages": **holds** (see Q3).
- Ampt "closed source, JS only, AWS only": JS-only and AWS-only are supported by search snippets. Closed source is **not found**. — https://github.com/getampt/docs/blob/main/runtime.md (search result)
- Klotho "was sunset": **not found**. Search returned no sunset notice.
- SST, Shuttle, Wing claims: **not checked**.

Q2: Encore's docs say the SDK "is available in multiple languages", and name **TypeScript (Encore.ts)** and **Go (Encore.go)**. No Python. No GA/beta labels appear on the page. — https://encore.dev/docs
Licence: **Mozilla Public License, version 2.0**, from the repo's own text. Sections 2.1 and 3.5 permit commercial use. — https://raw.githubusercontent.com/encoredev/encore/main/LICENSE
Self-hosting: yes. The docs say "You can also deploy without using the platform," with a Docker image and your own infrastructure supplied through a config file. — https://encore.dev/docs
Resource kinds: `database` (SQLDatabase), `topic` (Topic) and `api` are shown in the Encore examples. `cron`, `bucket`, `cache`, `secret` are **not verified**. — https://encore.dev/blog/what-is-infrastructure-from-code

Q3:
- Nitric: languages JavaScript, TypeScript, Python, Go, Dart. Licence **Apache License 2.0**. Page footer "Last updated on Oct 17, 2026". No release date or maintenance status found. — https://nitric.io/docs; https://raw.githubusercontent.com/nitrictech/nitric/main/LICENSE
- SST: licence **MIT** (text from `dev` branch, no version given). Language, release date and status **not found**. — https://raw.githubusercontent.com/sst/sst/dev/LICENSE
- Winglang: LICENSE at `main` returned **404**. Other fields **not found**. — https://raw.githubusercontent.com/winglang/wing/main/LICENSE
- Ampt: licence **not found**. — search result only
- Klotho: sunset **not found**. — search result only; the only hit is a dev.to tutorial
- Modal, Shuttle: **not checked**.
- Latest release dates and archived status: **not found** for every candidate. I did not query GitHub releases.

Q4: **Not done.** Nitric's docs say "Nitric has a few dependencies, like Docker", and list Windows as a CLI install option. No primitive mapping was built for any candidate. — https://nitric.io/docs

Q5: **Not done.** No searches run.

Uncertain:
- Encore's `cron`, `bucket`, `cache`, `secret` coverage.
- Nitric's `ifc.json` kind coverage and Docker requirement for `nitric start` (its Installation page was not fetched).
- Licences and release dates for Ampt, Klotho, Winglang, Modal.
- Whether the Encore GitHub release is archived.
- Encore's "Rust beta" status after Mar 2026.

From my sections:
- `ifc.json` declares `bucket`, `cache` and `api` in `kinds`, but has no stand-in syntax or declare regex for them, so the gate cannot check them. — ../policy/ifc.json § (whole file)
- The reference note's Python claim is contradicted by Encore's own page. — F2.S3 § What it is, from the sources (F2.S3)
