# UPDATE NOTE — cryptography 46.0.7 → 50.0.2 (GAN_ecc)

Written 2026-10-25 by `steward/note.py`, from the report's finding. Andrew merges; nothing here touched `main`.

## The facts (from the report; no model)

- **Verdict:** out of support
- **Why:** 7 known vulnerabilities in 46.0.7 (GHSA-537c-gmf6-5ccf, GHSA-m2h6-j472-rp4c, GHSA-g6cj-pr64-35w5, GHSA-jwv3-5hgf-82ww, PYSEC-2026-3552, PYSEC-2026-3553, PYSEC-2026-3554); fixed in 48.0.1, 49.0.0, 50.0.0; latest is 50.0.2
- **Where it is pinned:** `GAN_ecc/harness/requirements-rounds.txt:7`
- **Change:** `cryptography==46.0.7` → `cryptography==50.0.2`
- **Sources:** https://pypi.org/pypi/cryptography/json, https://pypi.org/pypi/cryptography/46.0.7/json, https://pypi.org/simple/cryptography/
- **Our code that uses it** (1 line(s)):
  - `harness/sealed.py:26: from cryptography.fernet import Fernet, InvalidToken`

## What changed and what to do (one model call)

*Written by codex gpt-6-luna (low) from the release notes only.*

### WHAT CHANGED

- Windows, macOS, and Linux wheels now use OpenSSL 4.0.3. (https://cryptography.io/en/latest/changelog/)
- Added `abi3.abi3t` wheels for free-threaded CPython 3.15 and later. (https://cryptography.io/en/latest/changelog/)
- Updated to PyO3 0.29.2, fixing builds on Cygwin and MSYS2. (https://cryptography.io/en/latest/changelog/)
- Version 50.0.0 changed `pkcs7_decrypt_der()` and its PEM and S/MIME variants to avoid distinguishable errors or timing when unwrapping `RecipientInfo` encrypted keys. (https://cryptography.io/en/latest/changelog/)
- Version 50.0.0 deprecated finite-field Diffie-Hellman key exchange and its related types and key-loading support. (https://cryptography.io/en/latest/changelog/)

### DOES OUR CODE NEED TO CHANGE

No change is indicated by the supplied code line: `harness/sealed.py:26` imports `Fernet` and `InvalidToken`. The relevant release-note changes above concern wheels/builds, PKCS7 decryption, and finite-field Diffie-Hellman; no impact on this import is stated. (https://cryptography.io/en/latest/changelog/)

### WHAT ELSE TO UPDATE

- Python and platform requirements, additional pins, or settings to update: not in the release notes I was given. (https://cryptography.io/en/latest/changelog/)

## The change

- Branch `steward/cryptography-50.0.2` at `8f34c715ec`, one line: `harness/requirements-rounds.txt:7`.

## Gate: PASSED

The branch was checked out in a temporary worktree, with fresh venvs from its own pins.

```
$ C:\Program Files\Git\bin\bash.exe harness/drill-rounds.sh
harness/test_state_store.py::test_a_start_that_gives_no_answer_is_tried_once_more PASSED [ 35%]
harness/test_state_store.py::test_two_failures_report_both_and_the_log PASSED [ 38%]
harness/test_state_store.py::test_a_store_error_that_is_not_a_missing_answer_is_not_retried PASSED [ 41%]
harness/test_rounds.py::test_case[cap] PASSED                            [ 44%]
harness/test_rounds.py::test_case[fix] PASSED                            [ 47%]
harness/test_rounds.py::test_case[halt] PASSED                           [ 50%]
harness/test_rounds.py::test_case[ifc] PASSED                            [ 52%]
harness/test_rounds.py::test_case[noanswer] PASSED                       [ 55%]
harness/test_rounds.py::test_case[pass] PASSED                           [ 58%]
harness/test_rounds.py::test_case[snoop] PASSED                          [ 61%]
harness/test_rounds.py::test_case[stall] PASSED                          [ 64%]
harness/test_rounds.py::test_case[stopped] PASSED                        [ 67%]
harness/test_rounds.py::test_case[tester-fault] PASSED                   [ 70%]
harness/test_rounds.py::test_fix_feedback_is_the_budget PASSED           [ 73%]
harness/test_rounds.py::test_tester_fault_rewrites_one_test_only PASSED  [ 76%]
harness/test_rounds.py::test_stall_counts_builder_rounds PASSED          [ 79%]
harness/test_rounds.py::test_regression_in_frozen_test_is_the_builders PASSED [ 82%]
harness/test_rounds.py::test_signoff_blocks_until_answered PASSED        [ 85%]
harness/test_rounds.py::test_snooping_builder_finds_nothing PASSED       [ 88%]
harness/test_rounds.py::test_saved_records_hold_no_test_text PASSED      [ 91%]
harness/test_rounds.py::test_kill_mid_round_then_resume_matches PASSED   [ 94%]
harness/test_rounds.py::test_resume_refuses_with_nothing_saved PASSED    [ 97%]
harness/test_rounds.py::test_rule29_gate_on_the_loops_own_state PASSED   [100%]

======================= 34 passed in 735.09s (0:12:15) ========================
exit 0
```

To merge, if Andrew agrees:

```
git -C C:\Users\andre\Desktop\projects\GAN_ecc merge --no-ff steward/cryptography-50.0.2
```
