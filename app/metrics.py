from collections import defaultdict, Counter
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP
from math import ceil


def fraction(n, d, m=100):
    return (
        float(
            (Decimal(n * m) / Decimal(d)).quantize(
                Decimal(".01"), rounding=ROUND_HALF_UP
            )
        )
        if d
        else 0.0
    )


def summarize(events, scope, config):
    start, end, city, station, _ = scope
    roll = Counter()
    stations = {
        x["name"]: x
        for x in config["stations"]
        if city in (None, x["city"]) and station in (None, x["name"])
    }
    region = defaultdict(Counter)
    channels = defaultdict(Counter)
    trend = defaultdict(Counter)
    daily = defaultdict(Counter)
    latencies = []
    gap_counter = Counter()
    flags = 0
    for row in events:
        day, site, src, k, ms, val, gap = row
        for ctr in [roll, region[site], channels[src], trend[day]]:
            ctr[k] += 1
        if k == "agent.first_reply":
            latencies.append(val)
        elif k == "candidate.created":
            daily[day][ms] += 1
        elif k == "session.closed":
            daily[day][ms] -= 1
        elif k == "qa.review":
            flags += val
            if gap:
                gap_counter[gap] += 1
    entries = roll["candidate.created"]
    latencies.sort()
    booked = roll["booking.created"] - roll["booking.cancelled"]
    kpi = dict(
        entries=entries,
        ai_rate=fraction(len(latencies), entries),
        completion_rate=fraction(roll["candidate.completed"], entries),
        mean_ms=fraction(sum(latencies), len(latencies), 1),
        p95_ms=latencies[ceil(0.95 * len(latencies)) - 1] if latencies else 0,
        attendance_rate=fraction(roll["booking.done"], booked),
        handoff_rate=fraction(roll["handoff.requested"], entries),
        hired=roll["candidate.hired"],
    )
    funnel = [
        entries,
        roll["candidate.completed"],
        booked,
        roll["booking.done"],
        roll["candidate.hired"],
    ]
    trendrows = []
    for d in range((end - start).days + 1):
        day = start + timedelta(days=d)
        t = trend[day]
        trendrows.append(
            dict(
                day=day.isoformat(),
                entries=t["candidate.created"],
                hired=t["candidate.hired"],
                completed=t["candidate.completed"],
                ai=t["agent.first_reply"],
            )
        )
    by_channel = []
    for src, c in channels.items():
        n = c["candidate.created"]
        by_channel.append(
            dict(
                channel=src,
                entries=n,
                completed=c["candidate.completed"],
                booked=c["booking.created"] - c["booking.cancelled"],
                onsite=c["booking.done"],
                hired=c["candidate.hired"],
                conversion=fraction(c["candidate.hired"], n),
            )
        )
    by_channel.sort(key=lambda x: (-x["entries"], x["channel"]))
    sites = []
    for site, s in stations.items():
        hired = region[site]["candidate.hired"]
        sites.append(
            dict(
                station=site,
                city=s["city"],
                quota=s["open_quota"],
                hired=hired,
                gap=max(0, s["open_quota"] - hired),
                filled_pct=fraction(hired, s["open_quota"]),
            )
        )
    sites.sort(key=lambda x: (-x["gap"], x["station"]))
    peaks = [0] * 24
    for deltas in daily.values():
        current = 0
        for ms, inc in sorted(deltas.items()):
            current += inc
            hour = ms // 3600000
            if hour < 24:
                peaks[hour] = max(peaks[hour], current)
                if inc < 0:
                    peaks[hour] = max(peaks[hour], current - inc)
    return dict(
        events=len(events),
        kpi=kpi,
        funnel=funnel,
        channels=by_channel,
        stations=sites,
        trend=trendrows,
        concurrency=dict(capacity=config["capacity"], peak=peaks),
        qa=dict(
            sampled=roll["qa.review"],
            violations=flags,
            gaps=[dict(topic=k, count=v) for k, v in gap_counter.most_common(5)],
        ),
    )


async def load_metrics(conn, filters, config):
    records = await conn.fetch(
        """
      SELECT cohort, station, channel, kind, at_ms, amount, gap
      FROM flow_event WHERE cohort BETWEEN $1 AND $2
      AND ($3::text IS NULL OR city=$3)
      AND ($4::text IS NULL OR station=$4)
      AND ($5::text IS NULL OR channel=$5) ORDER BY seq""",
        *filters,
    )
    return summarize(records, filters, config)
