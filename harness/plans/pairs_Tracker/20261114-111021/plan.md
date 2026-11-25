# GAN_ecc plan — pairs_Tracker at aa780080b7

Made 2026-11-14T11:10:21 by `harness/gan.sh`, before any spec is written. Deprecated-call scan: scanned now, at pairs_Tracker aa780080b7.

**A spec written against this plan puts this in its `## Steward` section:**

```
## Steward

- plan `harness/plans/pairs_Tracker/20261114-111021/plan.json`
```

## Pins to move (this run applies them) (0)

None.

## Constraint pins for pulled-in packages (this run applies them) (0)

None.

## Deprecated calls in our code (one fix round per file) (0)

None.

## Needs a code change to pin (built by code, not a requirements file) (0)

None.

## Blocked (printed; the run goes on) (1)

- protobuf 4.23.3: 4 known vulnerabilities in 4.23.3 (GHSA-8qvm-5x2c-j2w7, GHSA-7gcm-g887-7qv7, PYSEC-2026-1806, PYSEC-2026-1805); pulled in by nitric → protobuf; googleapis-common-protos 1.73.0 requires protobuf!=4.21.1,!=4.21.2,!=4.21.3,!=4.21.4,!=4.21.5,<7.0.0,>=3.20.2; nitric 1.2.4 requires protobuf==4.23.3; opentelemetry-proto 1.27.0 requires protobuf<5.0,>=3.19; BLOCKED: the first fixed version is 5.29.6. nitric 1.2.4 (pinned) requires protobuf==4.23.3, and even its latest release, 1.2.4, requires protobuf==4.23.3; would also need to move: opentelemetry-proto (pulled in) 1.27.0 → 1.45.2, whose latest allows protobuf<8.0,>=5.0

## Venv tooling to upgrade in place (not pinned: `<venv python> -m pip install -U <name>`) (1)

- pip 26.1.2 → 26.2.0 in pairs_Tracker/venv: 2 known vulnerabilities in 26.1.2 (PYSEC-2026-3721, GHSA-qwm4-qh6w-59xr); installed, not pinned; can move: pip==26.2.0 fixes them, and its parents allow it

## Drifted venvs (reinstall from the pins) (0)

None.

## GAN_ecc's own harness (not changed by this run; steward/note.py) (1)

- opentelemetry-api 1.27.0: 2 known vulnerabilities in 1.27.0 (GHSA-xcq7-p3pf-p88h, GHSA-mf5v-w3w3-f6cg); pulled in by nitric → opentelemetry-api; nitric 1.2.4 requires opentelemetry-api (any version); opentelemetry-exporter-otlp-proto-grpc 1.27.0 requires opentelemetry-api~=1.15; opentelemetry-instrumentation 0.48b0 requires opentelemetry-api~=1.4; opentelemetry-instrumentation-grpc 0.48b0 requires opentelemetry-api~=1.12; opentelemetry-sdk 1.27.0 requires opentelemetry-api==1.27.0; opentelemetry-semantic-conventions 0.48b0 requires opentelemetry-api==1.27.0; can move only together with its parents: opentelemetry-api==1.45.2, and opentelemetry-sdk (pulled in) 1.27.0 → 1.45.2; opentelemetry-semantic-conventions (pulled in) 0.48b0 → 0.66b2
