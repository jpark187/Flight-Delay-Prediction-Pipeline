-- 12 · Route documents for MongoDB: the exact counts the API needs to rebuild the route features
-- Engine: Spark (spark/build_serving_docs.py), written to JSON lines, loaded by scripts/load_mongo.py
-- Joins:  365-day route counts ⨝ 30-day route counts ⨝ by-hour rates ⨝ carriers on the route, ON (origin, dest)
-- Result: 6,927 route documents (plus 433 airports, 34 carriers, 535,742 route-months); ~50 MB on disk in Atlas
WITH last365 AS (SELECT * FROM operated_flights WHERE flight_date > date_sub(DATE '2025-12-31', 365)),
     last30  AS (SELECT * FROM operated_flights WHERE flight_date > date_sub(DATE '2025-12-31', 30))
SELECT concat_ws('-', a.origin, a.dest) AS _id, a.origin, a.dest,
       a.n365, a.late365, a.distance_mi, a.crs_elapsed_min,
       COALESCE(b.n30, 0) AS n30, COALESCE(b.late30, 0) AS late30,
       '2025-12-31' AS as_of
FROM (SELECT origin, dest, COUNT(*) AS n365, SUM(arr_del15) AS late365,
             percentile_approx(distance_mi, 0.5) AS distance_mi,
             percentile_approx(crs_elapsed_min, 0.5) AS crs_elapsed_min
      FROM last365 GROUP BY origin, dest) a
LEFT JOIN (SELECT origin, dest, COUNT(*) AS n30, SUM(arr_del15) AS late30
           FROM last30 GROUP BY origin, dest) b USING (origin, dest);
-- (by_hour and carriers arrays are built the same way and joined on (origin, dest))
