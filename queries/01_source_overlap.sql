-- 01 · BTS vs ASA Data Expo, month by month (the "checked against the source" test for the 1990s fill)
-- Engine: Spark (DataFrame code in spark/flights_to_parquet.py, written here as Spark SQL)
-- Joins:  monthly BTS summary ⨝ monthly Data Expo summary ON (year, month)
-- Result: 24 of 24 overlap months (1988, 2000) identical in flights, late rate and cancellation rate
--         -> results/source_overlap/
WITH bts AS (
  SELECT year, month, COUNT(*) AS flights, AVG(arr_del15) AS late_rate, AVG(cancelled) AS cancel_rate
  FROM bts_flights GROUP BY year, month
), expo AS (
  SELECT year, month, COUNT(*) AS flights, AVG(arr_del15) AS late_rate, AVG(cancelled) AS cancel_rate
  FROM expo_flights GROUP BY year, month          -- arr_del15 computed as (ArrDelay >= 15), null if no arrival
)
SELECT b.year, b.month,
       b.flights AS bts_flights, e.flights AS expo_flights, e.flights / b.flights - 1 AS flights_rel_diff,
       b.late_rate AS bts_late_rate, e.late_rate AS expo_late_rate,
       b.cancel_rate AS bts_cancel_rate, e.cancel_rate AS expo_cancel_rate
FROM bts b JOIN expo e USING (year, month)
ORDER BY year, month;
