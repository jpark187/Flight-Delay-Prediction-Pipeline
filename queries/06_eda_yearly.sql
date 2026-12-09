-- 06 · Late rate, cancellations and the delay tail by year, over the full history
-- Engine: Spark (spark/eda_aggregates.py)
-- Operations: aggregate over 230.9 M rows; approximate percentiles
-- Result: 19.7% late overall; 9.8% in 2020; median arrival 4 min late (1987) -> 6 min early (2016+);
--         99th percentile ~100 min -> 224 min (2025)          -> results/eda_full/eda_full_summary.md
SELECT year,
       COUNT(*)                                                   AS flights,
       AVG(cancelled)                                             AS cancel_rate,
       AVG(arr_del15)                                             AS late_rate,
       percentile_approx(arr_delay_min, array(0.5, 0.9, 0.99), 2000) AS delay_quantiles,
       AVG(CAST(arr_delay_min < 0 AS INT))                        AS early_share,
       COUNT(DISTINCT carrier)                                    AS carriers,
       COUNT(DISTINCT origin)                                     AS airports
FROM flights_wx
GROUP BY year ORDER BY year;
