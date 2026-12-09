-- 08 · Ask it twice (1 of 3): ORD's 2024 late rate in Spark SQL over the full curated history
-- Engine: Spark SQL (spark/build_serving_docs.py, verbatim)
-- Result: 275,505 flights, 65,275 late, 23.69%            -> results/ask_it_twice.csv
SELECT 'spark_sql' AS method, COUNT(*) AS flights, SUM(arr_del15) AS late,
       SUM(arr_del15) / COUNT(*) AS late_rate
FROM flights
WHERE origin = 'ORD' AND year = 2024 AND cancelled = 0 AND arr_del15 IS NOT NULL;
