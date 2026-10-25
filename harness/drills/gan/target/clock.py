import datetime


def now_naive():
    """UTC now, without a timezone."""
    return datetime.datetime.utcnow()
