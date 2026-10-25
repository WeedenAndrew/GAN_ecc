import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from clock import now_naive  # noqa: E402


def test_now_is_naive():
    assert now_naive().tzinfo is None
