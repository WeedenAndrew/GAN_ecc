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

- 50.0.2 updates Windows, macOS, and Linux wheels to use OpenSSL 4.0.3. (https://cryptography.io/en/latest/changelog/)
- 50.0.2 adds `abi3.abi3t` wheels for free-threaded CPython 3.15 and later. (https://cryptography.io/en/latest/changelog/)
- 50.0.2 updates PyO3 to 0.29.2, fixing builds on Cygwin and MSYS2. (https://cryptography.io/en/latest/changelog/)
- Across the upgrade, 50.0.0 changes `pkcs7_decrypt_der()` and its PEM and S/MIME variants to avoid distinguishable errors or timing when unwrapping a `RecipientInfo`’s `encryptedKey`. (https://cryptography.io/en/latest/changelog/)
- 50.0.0 deprecates finite-field Diffie-Hellman key exchange and related types and key-loading support. (https://cryptography.io/en/latest/changelog/)
- Other changes that matter to the code lines given: not in the release notes I was given. (https://cryptography.io/en/latest/changelog/)

### DOES OUR CODE NEED TO CHANGE

No based on the supplied code line: `harness/sealed.py:26` imports `Fernet` and `InvalidToken`; the release notes do not identify changes to those names. (https://cryptography.io/en/latest/changelog/)

### WHAT ELSE TO UPDATE

Docs, other dependency pins, or settings touched by this upgrade: not in the release notes I was given. (https://cryptography.io/en/latest/changelog/)

## The change

- Branch `steward/cryptography-50.0.2` at `5da77f86c9`, one line: `harness/requirements-rounds.txt:7`.

## Gate: FAILED

The branch was checked out in a temporary worktree, with fresh venvs from its own pins.

```
$ C:\Program Files\Git\bin\bash.exe harness/drill-rounds.sh
E                    ~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^
E           File "C:\Users\andre\AppData\Local\Temp\steward-gate-t322ayts\repo\harness\.venv-rounds\Lib\site-packages\langgraph\_internal\_runnable.py", line 707, in invoke
E             input = context.run(step.invoke, input, config, **kwargs)
E           File "C:\Users\andre\AppData\Local\Temp\steward-gate-t322ayts\repo\harness\.venv-rounds\Lib\site-packages\langgraph\_internal\_runnable.py", line 447, in invoke
E             ret = self.func(*args, **kwargs)
E           File "C:\Users\andre\AppData\Local\Temp\steward-gate-t322ayts\repo\harness\rounds.py", line 225, in save
E             STORE.put(ctx["run_id"], rnd, record)
E             ~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E           File "C:\Users\andre\AppData\Local\Temp\steward-gate-t322ayts\repo\harness\state_store.py", line 131, in put
E             _call({"op": "put", "run": run_id, "round": rnd, "record": record})
E             ~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E           File "C:\Users\andre\AppData\Local\Temp\steward-gate-t322ayts\repo\harness\state_store.py", line 121, in _call
E             raise StoreError(f"no answer from the state store after {int(time.time() - t0)}s; "
E                              f"log: {PROJ / 'nitric-start.log'}")
E         state_store.StoreError: no answer from the state store after 13s; log: C:\Users\andre\AppData\Local\Temp\pytest-of-andre\pytest-15\test_case_stall_0\state\nitric-start.log
E         During task with name 'save' and id 'a6af47b6-12dc-829f-2787-d24b310137df'
E         During task with name 'loop' and id '6898412d-97c7-8ab5-799a-6f894c527fb7'
E         
E       assert 1 == 6
E        +  where 1 = CompletedProcess(args=['C:\\Users\\andre\\AppData\\Local\\Temp\\steward-gate-t322ayts\\repo\\harness\\.venv-rounds\\Scripts\\python.exe', 'C:\\Users\\andre\\AppData\\Local\\Temp\\steward-gate-t322ayts\\repo\\harness\\rounds.py', 'C:\\Users\\andre\\AppData\\Local\\Temp\\pytest-of-andre\\pytest-15\\test_case_stall_0\\spec'], returncode=1, stdout="   tester exit 0; output held in memory, not on disk\n   builder exit 0; output held in memory, not on disk\n\n\x1b[1m== round 1: IFC gate and grading (tooling only) ==\x1b[0m\n   IFC: PASS — profile nitric; resources: none; no hand-made infrastructure\n   =========================== short test summary info ===========================\n   FAILED tests/test_feature.py::test_case - AssertionError: counting is case-in...\n   1 failed, 5 passed in 0.12s\n   round 1 saved to custom_Database (namespace gan-run-2c0dba9e6863); tests sealed\n\n\x1b[1m== SIGN-OFF after round 1 ==\x1b[0m\n   passed 5 of 6\n   behaviour: test_case\n   round 1's tests, for review: C:\\Users\\andre\\AppData\\Local\\Temp\\pytest-of-andre\\pytest-15\\test_case_stall_0\\spec\\run\\review\\test_feature.py\n   Continue to the next round? [y/N] y\n   round 2: builder gets 1 c...site-packages\\langgraph\\_internal\\_runnable.py", line 447, in invoke\n    ret = self.func(*args, **kwargs)\n  File "C:\\Users\\andre\\AppData\\Local\\Temp\\steward-gate-t322ayts\\repo\\harness\\rounds.py", line 225, in save\n    STORE.put(ctx["run_id"], rnd, record)\n    ~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^\n  File "C:\\Users\\andre\\AppData\\Local\\Temp\\steward-gate-t322ayts\\repo\\harness\\state_store.py", line 131, in put\n    _call({"op": "put", "run": run_id, "round": rnd, "record": record})\n    ~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^\n  File "C:\\Users\\andre\\AppData\\Local\\Temp\\steward-gate-t322ayts\\repo\\harness\\state_store.py", line 121, in _call\n    raise StoreError(f"no answer from the state store after {int(time.time() - t0)}s; "\n                     f"log: {PROJ / \'nitric-start.log\'}")\nstate_store.StoreError: no answer from the state store after 13s; log: C:\\Users\\andre\\AppData\\Local\\Temp\\pytest-of-andre\\pytest-15\\test_case_stall_0\\state\\nitric-start.log\nDuring task with name \'save\' and id \'a6af47b6-12dc-829f-2787-d24b310137df\'\nDuring task with name \'loop\' and id \'6898412d-97c7-8ab5-799a-6f894c527fb7\'\n').returncode

harness\test_rounds.py:79: AssertionError
=========================== short test summary info ===========================
FAILED harness/test_rounds.py::test_case[stall] - AssertionError:    tester e...
================== 1 failed, 30 passed in 702.73s (0:11:42) ===================
exit 1
```

To merge, if Andrew agrees:

```
git -C C:\Users\andre\Desktop\projects\GAN_ecc merge --no-ff steward/cryptography-50.0.2
```
