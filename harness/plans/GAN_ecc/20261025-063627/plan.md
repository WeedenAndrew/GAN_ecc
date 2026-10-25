# GAN_ecc plan — GAN_ecc at 546dbe8f21

Made 2026-10-25T06:36:27 by `harness/gan.sh`, before any spec is written. Deprecated-call scan: none at GAN_ecc 546dbe8f21: run `harness/gan.sh GAN_ecc --scan`.

**A spec written against this plan puts this in its `## Steward` section:**

```
## Steward

- plan `harness/plans/GAN_ecc/20261025-063627/plan.json`
```

## Pins to move (this run applies them) (0)

None.

## Constraint pins for pulled-in packages (this run applies them) (0)

None.

## Deprecated calls in our code (one fix round per file) (0)

None.

## Needs a code change to pin (built by code, not a requirements file) (1)

- `harness/nitric_pytest.py`: opentelemetry-api 1.27.0 → opentelemetry-api==1.45.1, opentelemetry-sdk==1.45.1, opentelemetry-semantic-conventions==0.66b1

## Blocked (printed; the run goes on) (1)

- protobuf 4.23.3: 4 known vulnerabilities in 4.23.3 (GHSA-8qvm-5x2c-j2w7, GHSA-7gcm-g887-7qv7, PYSEC-2026-1806, PYSEC-2026-1805); pulled in by nitric → protobuf; googleapis-common-protos 1.73.0 requires protobuf!=4.21.1,!=4.21.2,!=4.21.3,!=4.21.4,!=4.21.5,<7.0.0,>=3.20.2; nitric 1.2.4 requires protobuf==4.23.3; opentelemetry-proto 1.27.0 requires protobuf<5.0,>=3.19; BLOCKED: the first fixed version is 5.29.6. nitric 1.2.4 (pinned) requires protobuf==4.23.3, and even its latest release, 1.2.4, requires protobuf==4.23.3; would also need to move: opentelemetry-proto (pulled in) 1.27.0 → 1.45.1, whose latest allows protobuf<8.0,>=5.0

## Venv tooling to upgrade in place (not pinned: `<venv python> -m pip install -U <name>`) (0)

None.

## Drifted venvs (reinstall from the pins) (0)

None.

## GAN_ecc's own harness (not changed by this run; steward/note.py) (0)

None.

**Deprecated calls in our code are not known yet** (no scan at this HEAD). A run refuses this plan until it has one: `harness/gan.sh GAN_ecc --scan`.
