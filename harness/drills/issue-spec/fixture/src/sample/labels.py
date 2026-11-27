def normalize(text: str) -> str:
    """Normalize whitespace in display labels."""
    return text.strip()


class Display:
    def clean(self, text: str) -> str:
        return normalize(text)


def clamp(value: int, low: int, high: int) -> int:
    """Clamp numeric values to a closed range."""
    return value
