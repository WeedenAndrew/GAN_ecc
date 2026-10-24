"""Stand-in infrastructure-from-code module, for GAN_ecc's loop only.

NOT a real framework. It exists so rule 29's gate and drills can be proven
before a real framework is picked (vault project GAN-ecc-IfC, box 5). Every
declaration runs in memory. When the real framework is picked, policy/ifc.json
switches profile and this file is retired.
"""

_REGISTRY: dict[str, object] = {}


def _register(kind: str, name: str, obj):
    key = f"{kind}:{name}"
    if key in _REGISTRY:
        raise ValueError(f"{kind} '{name}' is declared twice")
    _REGISTRY[key] = obj
    return obj


class SQLDatabase:
    """A named table of key -> value, in memory."""

    def __init__(self, name: str):
        self.name = name
        self._rows: dict = {}
        _register("database", name, self)

    def put(self, key, value) -> None:
        self._rows[key] = value

    def get(self, key, default=None):
        return self._rows.get(key, default)

    def keys(self) -> list:
        return list(self._rows)


class Topic:
    def __init__(self, name: str):
        self.name = name
        self.messages: list = []
        _register("topic", name, self)

    def publish(self, message) -> None:
        self.messages.append(message)


class CronJob:
    def __init__(self, name: str, every: str, run):
        self.name, self.every, self.run = name, every, run
        _register("cron", name, self)


def secret(name: str) -> str:
    _register("secret", name, name)
    return f"<secret {name}>"
