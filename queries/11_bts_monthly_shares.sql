-- 11 · Monthly on-time / delayed / cancelled / diverted shares, in the form BTS publishes them
-- Engine: Spark (spark/build_serving_docs.py)
-- Checked against: BTS Air Travel Consumer Reports
-- Result: 2024 on-time 77.9% vs BTS 78.10%; every month Aug–Dec 2024 within 0.2 points  -> results/bts_monthly/
SELECT year, month,
       COUNT(*) AS scheduled,
       AVG(CAST(COALESCE(cancelled = 0 AND diverted = 0 AND arr_del15 = 0, FALSE) AS INT)) AS on_time,
       AVG(CAST(COALESCE(arr_del15 = 1, FALSE) AS INT))                                  AS delayed,
       AVG(cancelled) AS cancelled, AVG(diverted) AS diverted
FROM flights WHERE year >= 2023
GROUP BY year, month ORDER BY year, month;
