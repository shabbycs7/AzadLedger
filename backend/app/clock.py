"""One place to ask 'what time is it', so demo mode can simulate day 7 without waiting a week."""
from datetime import date, datetime, timedelta, timezone

PAKISTAN = timezone(timedelta(hours=5))  # no summer time, so no time zone files are needed on Windows


def now() -> datetime:
    return datetime.now(timezone.utc)


def today() -> date:
    """The calendar day in Pakistan. After midnight there it is still yesterday in UTC, and due dates must not slip by a day."""
    return now().astimezone(PAKISTAN).date()


def days(n: float) -> timedelta:
    return timedelta(days=n)
