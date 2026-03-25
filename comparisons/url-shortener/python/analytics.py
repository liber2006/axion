"""Click tracking and analytics computation."""

from collections import Counter
from datetime import datetime, timezone

from store import ClickRecord, Store


def clicks_over_time(clicks: list[ClickRecord], bucket: str = "hour") -> list[dict]:
    """Aggregate clicks into time buckets.

    Args:
        clicks: List of click records.
        bucket: One of 'minute', 'hour', 'day'.

    Returns:
        List of {"bucket": str, "count": int} sorted by bucket.
    """
    fmt = {
        "minute": "%Y-%m-%d %H:%M",
        "hour": "%Y-%m-%d %H:00",
        "day": "%Y-%m-%d",
    }.get(bucket, "%Y-%m-%d %H:00")

    buckets: Counter[str] = Counter()
    for click in clicks:
        dt = datetime.fromtimestamp(click.timestamp, tz=timezone.utc)
        key = dt.strftime(fmt)
        buckets[key] += 1

    return [{"bucket": k, "count": v} for k, v in sorted(buckets.items())]


def top_referrers(clicks: list[ClickRecord], limit: int = 10) -> list[dict]:
    """Return the most common referrers.

    Args:
        clicks: List of click records.
        limit: Max number of referrers to return.

    Returns:
        List of {"referrer": str, "count": int} sorted descending by count.
    """
    referrers: Counter[str] = Counter()
    for click in clicks:
        ref = click.referrer or "(direct)"
        referrers[ref] += 1

    return [
        {"referrer": ref, "count": count}
        for ref, count in referrers.most_common(limit)
    ]


def top_user_agents(clicks: list[ClickRecord], limit: int = 10) -> list[dict]:
    """Return the most common user agents."""
    agents: Counter[str] = Counter()
    for click in clicks:
        ua = click.user_agent or "(unknown)"
        agents[ua] += 1

    return [
        {"user_agent": ua, "count": count}
        for ua, count in agents.most_common(limit)
    ]


def get_analytics(store: Store, code: str, bucket: str = "hour") -> dict | None:
    """Compute full analytics for a short code.

    Returns None if the code doesn't exist.
    """
    entry = store.get(code)
    if entry is None:
        return None

    clicks = store.get_clicks(code)

    return {
        "code": code,
        "original_url": entry.original_url,
        "total_clicks": entry.click_count,
        "created_at": entry.created_at,
        "clicks_over_time": clicks_over_time(clicks, bucket),
        "top_referrers": top_referrers(clicks),
        "top_user_agents": top_user_agents(clicks),
    }
