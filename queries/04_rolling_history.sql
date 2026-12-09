-- 04 · Rolling late rates from EARLIER days only (no leakage), with shrinkage for sparse routes
-- Engine: Spark (spark/build_features.py); the same window runs for route (30 and 365 days),
--         origin, origin x departure hour, destination and carrier
-- Operations: daily aggregate; window SUM over RANGE BETWEEN 30 PRECEDING AND 1 PRECEDING (today excluded);
--             join back to flights ON (keys, day); shrink toward the origin's 30-day rate (k = 20)
-- Result: 99.96% of 51.7 M feature rows have route history; one route rate recomputed by hand matched exactly
--         -> results/features_summary/
WITH daily AS (
  SELECT origin, dest, datediff(flight_date, DATE '1970-01-01') AS day,
         COUNT(*) AS n, SUM(arr_del15) AS late
  FROM operated_flights GROUP BY origin, dest, datediff(flight_date, DATE '1970-01-01')
), rolled AS (
  SELECT origin, dest, day,
         SUM(n)    OVER w AS route30_n,
         SUM(late) OVER w AS route30_late
  FROM daily
  WINDOW w AS (PARTITION BY origin, dest ORDER BY day RANGE BETWEEN 30 PRECEDING AND 1 PRECEDING)
)
SELECT f.*,
       (COALESCE(r.route30_late, 0) + 20 * f.orig30_rate) / (COALESCE(r.route30_n, 0) + 20) AS route30_rate,
       ln(1 + COALESCE(r.route30_n, 0))                                                    AS route30_logn
FROM operated_flights_with_orig30 f
LEFT JOIN rolled r ON r.origin = f.origin AND r.dest = f.dest AND r.day = f.day;
