"""Paper lifecycle expiry uses the NY regular-session calendar, not option quotes."""
from datetime import date
from functools import lru_cache
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")

@lru_cache(maxsize=8)
def _calendar(year):
    import exchange_calendars
    return exchange_calendars.get_calendar(
        "XNYS", start=f"{year}-01-01", end=f"{year}-12-31")

def expired_session_close(position, now):
    """Return close only when every held leg has reached its expiration session close."""
    expirations = [date.fromisoformat(leg["expiration"]) for leg in position["legs"]]
    if not expirations or max(expirations) > now.astimezone(ET).date():
        return None
    expiry = max(expirations)
    calendar = _calendar(expiry.year)
    if not calendar.is_session(expiry.isoformat()):
        raise ValueError("EXPIRATION_SESSION_UNAVAILABLE")
    close = calendar.session_close(expiry.isoformat()).to_pydatetime().astimezone(ET)
    return close if now >= close else None
