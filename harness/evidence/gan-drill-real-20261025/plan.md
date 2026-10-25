# GAN_ecc plan — drill-target at 469eb7843c

Made 2026-10-25T03:23:44 by `harness/gan.sh`, before any spec is written. Deprecated-call scan: scanned now, at drill-target 469eb7843c.

**A spec written against this plan puts this in its `## Steward` section:**

```
## Steward

- plan `Users/andre/AppData/Local/Temp/gan-drill-cjzy40hl/plans/drill-target/20261025-032344/plan.json`
```

## Pins to move (this run applies them) (1)

- `requirements.txt:1` cryptography 46.0.7 → 50.0.2 — 7 known vulnerabilities in 46.0.7 (GHSA-537c-gmf6-5ccf, GHSA-m2h6-j472-rp4c, GHSA-g6cj-pr64-35w5, GHSA-jwv3-5hgf-82ww, PYSEC-2026-3552, PYSEC-2026-3553, PYSEC-2026-3554); fixed in 48.0.1, 49.0.0, 50.0.0; latest is 50.0.2

## Constraint pins for pulled-in packages (this run applies them) (0)

None.

## Deprecated calls in our code (one fix round per file) (1)

- `clock.py:6` DeprecationWarning: datetime.datetime.utcnow() is deprecated and scheduled for removal in a future version. Use timezone-aware objects to represent datetimes in UTC: datetime.datet

## Needs a code change to pin (built by code, not a requirements file) (0)

None.

## Blocked (printed; the run goes on) (0)

None.

## Drifted venvs (reinstall from the pins) (0)

None.

## GAN_ecc's own harness (not changed by this run; steward/note.py) (0)

None.
