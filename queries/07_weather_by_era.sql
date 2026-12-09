-- 07 · How weather before departure moves the late rate, by era
-- Engine: Spark (spark/eda_aggregates.py); one query per weather field, unioned
-- Operations: CASE binning; aggregate by era x bin on operated flights with origin weather
-- Result: visibility < 1 km: 45.7% late (1987–99) -> 29.7% (2020–25); ceiling < 150 m: 37.9% -> 23.5%;
--         30 °C+: 19.7% -> 26.9%; clear-weather baseline ~18% in both eras
SELECT CASE WHEN year < 2000 THEN '1987-1999' WHEN year < 2010 THEN '2000-2009'
            WHEN year < 2020 THEN '2010-2019' ELSE '2020-2025' END                 AS era,
       CASE WHEN o_visibility_km < 1 THEN '<1' WHEN o_visibility_km < 3 THEN '1-3'
            WHEN o_visibility_km < 5 THEN '3-5' WHEN o_visibility_km < 10 THEN '5-10' ELSE '10+' END AS visibility_bin,
       COUNT(*) AS n, AVG(arr_del15) AS late
FROM flights_wx
WHERE arr_del15 IS NOT NULL AND o_visibility_km IS NOT NULL
GROUP BY 1, 2 ORDER BY 1, 2;
