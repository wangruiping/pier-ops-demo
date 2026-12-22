-- Standalone calculation, separate from the dashboard's aggregation.
-- Invoke with $1 inclusive start, $2 inclusive end, $3 city, $4 station, $5 channel (NULL=all).
WITH activity AS (
 SELECT ref, kind, at_ms FROM flow_event
 WHERE cohort BETWEEN $1 AND $2
 AND ($3::text IS NULL OR city=$3) AND ($4::text IS NULL OR station=$4)
 AND ($5::text IS NULL OR channel=$5)
), customer AS (
 SELECT ref,
 min(at_ms) FILTER(WHERE kind='candidate.created') t0,
 min(at_ms) FILTER(WHERE kind='agent.first_reply') t1,
 bool_or(kind='candidate.completed') AS filled,
 bool_or(kind='booking.created') AND NOT bool_or(kind='booking.cancelled') AS reserved,
 bool_or(kind='booking.done') AS onsite,
 bool_or(kind='handoff.requested') AS human,
 bool_or(kind='candidate.hired') AS hired
 FROM activity GROUP BY ref
)
SELECT count(*)::int AS entries,
 coalesce(round(count(t1)*100.0/nullif(count(*),0),2),0)::float AS ai_rate,
 coalesce(round(100.0*sum(filled::int)/nullif(count(*),0),2),0)::float AS completion_rate,
 coalesce(round(avg(t1-t0),2),0)::float AS mean_ms,
 coalesce(percentile_disc(0.95) within group(order by t1-t0),0)::int AS p95_ms,
 coalesce(round(100.0*sum(onsite::int)/nullif(sum(reserved::int),0),2),0)::float AS attendance_rate,
 coalesce(round(100.0*sum(human::int)/nullif(count(*),0),2),0)::float AS handoff_rate,
 coalesce(sum(hired::int),0)::int AS hired
FROM customer;
