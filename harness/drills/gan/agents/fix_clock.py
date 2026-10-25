import datetime


def now_naive():
    """UTC now, without a timezone, as before."""
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
