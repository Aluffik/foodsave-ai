"""«Последний звонок»: evening pickup windows of Almaty venues, in Almaty time.

A venue's pickup window comes from its profile text, e.g. «19:00–21:30». Everything here is
pure Python (no Streamlit), so it is easy to test with any «now».
"""

from __future__ import annotations

import re
from datetime import datetime, time, timedelta, timezone
from typing import Any

try:
    from zoneinfo import ZoneInfo

    ALMATY_TZ = ZoneInfo("Asia/Almaty")
except Exception:  # no tz database (e.g. Windows without tzdata): Almaty is UTC+5 all year
    ALMATY_TZ = timezone(timedelta(hours=5))

SOON_HOURS = 3          # a window that opens within 3 h is shown as «скоро»
HOT_MINUTES = 45        # under 45 min to close → «Последний звонок»
DEMO_TIME = time(20, 15)  # «as if it were evening» for daytime demos

_WINDOW_RE = re.compile(r"(\d{1,2})[:.](\d{2})\s*[–—-]\s*(\d{1,2})[:.](\d{2})")

# Window states
OPEN, SOON, LATER, CLOSED = "open", "soon", "later", "closed"


def almaty_now() -> datetime:
    return datetime.now(ALMATY_TZ)


def demo_now(now: datetime | None = None) -> datetime:
    """Today in Almaty at DEMO_TIME — lets the evening feed be shown during the day."""
    now = now or almaty_now()
    return now.replace(hour=DEMO_TIME.hour, minute=DEMO_TIME.minute, second=0, microsecond=0)


def parse_window(hours: str | None) -> tuple[time, time] | None:
    """«19:00–21:30» → (19:00, 21:30); None when the text has no recognisable window."""
    m = _WINDOW_RE.search(hours or "")
    if not m:
        return None
    h1, m1, h2, m2 = (int(g) for g in m.groups())
    if not (h1 <= 24 and h2 <= 24 and m1 < 60 and m2 < 60):
        return None
    return time(h1 % 24, m1), time(h2 % 24, m2)


def window_status(hours: str | None, now: datetime) -> dict[str, Any] | None:
    """Where «now» is relative to the venue's pickup window (windows past midnight are supported).

    Returns {"state", "opens_at", "closes_at", "seconds_to_open", "seconds_to_close", "hot"} or None.
    """
    win = parse_window(hours)
    if not win:
        return None
    start_t, end_t = win
    # Try yesterday's, today's and tomorrow's window; pick the first that has not closed yet.
    for day_shift in (-1, 0, 1):
        day = (now + timedelta(days=day_shift)).date()
        opens = datetime.combine(day, start_t, tzinfo=now.tzinfo)
        closes = datetime.combine(day, end_t, tzinfo=now.tzinfo)
        if closes <= opens:  # e.g. 22:00–01:00
            closes += timedelta(days=1)
        if now < closes:
            break
    to_open = (opens - now).total_seconds()
    to_close = (closes - now).total_seconds()
    if to_open <= 0:
        state = OPEN
    elif to_open <= SOON_HOURS * 3600:
        state = SOON
    elif opens.date() == now.date():
        state = LATER
    else:
        state = CLOSED  # today's window is over; next one is tomorrow
    return {
        "state": state,
        "opens_at": opens,
        "closes_at": closes,
        "seconds_to_open": max(0, int(to_open)),
        "seconds_to_close": max(0, int(to_close)),
        "hot": state == OPEN and to_close <= HOT_MINUTES * 60,
    }


def fmt_duration(seconds: int) -> str:
    """5025 → «1:23:45», 725 → «12:05» (the same format the browser ticker uses)."""
    seconds = max(0, int(seconds))
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def build_feed(market, now: datetime):
    """Offers of venues whose window is open now or opens soon, most urgent first.

    Adds columns: lc_state, lc_hot, lc_to_open, lc_to_close, lc_closes (HH:MM).
    """
    if market is None or market.empty:
        return market
    status = market["shop_hours"].map(lambda h: window_status(h, now))
    df = market.assign(
        lc_state=status.map(lambda s: s["state"] if s else None),
        lc_hot=status.map(lambda s: bool(s and s["hot"])),
        lc_to_open=status.map(lambda s: s["seconds_to_open"] if s else 0),
        lc_to_close=status.map(lambda s: s["seconds_to_close"] if s else 0),
        lc_closes=status.map(lambda s: s["closes_at"].strftime("%H:%M") if s else ""),
    )
    df = df[df["lc_state"].isin([OPEN, SOON])]
    df = df.assign(_rank=(df["lc_state"] == SOON).astype(int))
    df = df.sort_values(["_rank", "lc_to_close", "discount_percent"], ascending=[True, True, False])
    return df.drop(columns="_rank")
