#!/usr/bin/env python3
"""sealed.py — the round state, encrypted at rest, with a key the builder never gets.

Between rounds the loop saves its state (box 4: in custom_Database). That
state holds the frozen tests, and the builder's sandbox can read the whole
disk, so the tests are saved only encrypted:

  - the key lives in the OS credential store (Windows Credential Manager on
    Andrew's machine), through `keyring`, never in a file or the environment;
  - it is made once, on first use, and read back on resume;
  - every agent is started with `agent_env()`, which drops the loop's own
    variables, so nothing of the loop's reaches an agent's environment;
  - the tests are decrypted only for grading, after the builder has exited.

The limit, stated in Projects/LangGraph-Link.md: any process running as
Andrew can ask the credential store for the key on purpose. This guards the
realistic paths (files, the environment, stored records), not a builder that
sets out to attack the orchestrator.
"""
from __future__ import annotations

import json
import os

import keyring
from cryptography.fernet import Fernet, InvalidToken

SERVICE = "gan-ecc"
USER = "round-state"

# Never handed to an agent. GAN_* are the loop's own; LANGGRAPH_AES_KEY is
# LangGraph's encryption key variable, in case anything ever sets it.
_DROP_PREFIXES = ("GAN_",)
_DROP_NAMES = {"LANGGRAPH_AES_KEY"}


class SealError(Exception):
    pass


def key() -> bytes:
    k = keyring.get_password(SERVICE, USER)
    if not k:
        k = Fernet.generate_key().decode()
        keyring.set_password(SERVICE, USER, k)
        if keyring.get_password(SERVICE, USER) != k:
            raise SealError("the credential store did not keep the key")
    return k.encode()


def seal(obj) -> str:
    return Fernet(key()).encrypt(json.dumps(obj).encode()).decode()


def unseal(token: str):
    try:
        return json.loads(Fernet(key()).decrypt(token.encode()))
    except InvalidToken as exc:
        raise SealError("the saved state does not open with this machine's key") from exc


def agent_env(environ: dict | None = None) -> dict:
    env = dict(os.environ if environ is None else environ)
    k = keyring.get_password(SERVICE, USER)
    for name in list(env):
        if name.startswith(_DROP_PREFIXES) or name in _DROP_NAMES or (k and k in env[name]):
            del env[name]
    return env
