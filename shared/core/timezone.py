"""
Korean Standard Time (KST) Timezone Utilities

Single source of truth for project timezone.
All datetime.now() calls should use KST for consistency.
"""
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

# Korean Standard Time (UTC+9)
KST = ZoneInfo("Asia/Seoul")


def now_kst() -> datetime:
    """Return current time in KST (timezone-aware)."""
    return datetime.now(KST)


def now_kst_naive() -> datetime:
    """Return current time in KST as naive datetime (for DB columns without TZ)."""
    return datetime.now(KST).replace(tzinfo=None)
