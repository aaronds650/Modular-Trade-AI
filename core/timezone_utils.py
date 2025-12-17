"""
Timezone utilities for consistent Mountain Time handling across the system.
"""
import pytz
from datetime import datetime

MOUNTAIN_TZ = pytz.timezone('US/Mountain')

def get_mountain_time() -> datetime:
    """Get current time in Mountain Time."""
    return datetime.now(MOUNTAIN_TZ)

def get_mountain_time_str(fmt: str = '%Y-%m-%d %H:%M:%S %Z') -> str:
    """Get current time in Mountain Time as formatted string."""
    return get_mountain_time().strftime(fmt)

def utc_to_mountain(utc_dt: datetime) -> datetime:
    """Convert UTC datetime to Mountain Time."""
    if utc_dt is None:
        return None
    if utc_dt.tzinfo is None:
        utc_dt = pytz.UTC.localize(utc_dt)
    return utc_dt.astimezone(MOUNTAIN_TZ)

def format_mountain_time(dt: datetime, fmt: str = '%Y-%m-%d %H:%M:%S %Z') -> str:
    """Format a datetime in Mountain Time."""
    if dt is None:
        return None
    mt_dt = utc_to_mountain(dt) if dt.tzinfo != MOUNTAIN_TZ else dt
    return mt_dt.strftime(fmt)

def iso_to_mountain(iso_str: str) -> str:
    """Convert ISO timestamp string to Mountain Time formatted string."""
    if not iso_str:
        return None
    try:
        dt = datetime.fromisoformat(iso_str.replace('Z', '+00:00'))
        return format_mountain_time(dt)
    except:
        return iso_str
