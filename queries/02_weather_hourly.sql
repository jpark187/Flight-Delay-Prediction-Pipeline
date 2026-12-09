-- 02 · One clean weather report per station and UTC hour
-- Engine: Spark (spark/weather_clean.py)
-- Operations: quality-code and range filters; window ROW_NUMBER to keep one report per station-hour
-- Result: curated/weather_hourly/ from 21,797 station-year files (329 columns -> 12 fields)
WITH obs AS (
  SELECT STATION AS station,
         to_timestamp(DATE, "yyyy-MM-dd'T'HH:mm:ss")                         AS obs_utc,
         date_trunc('hour', to_timestamp(DATE, "yyyy-MM-dd'T'HH:mm:ss") + INTERVAL 30 MINUTES) AS hour_utc,
         temperature_Report_Type                                              AS report_type,
         CASE WHEN (temperature_Quality_Code IS NULL OR temperature_Quality_Code NOT IN ('2','3','6','7'))
                   AND CAST(temperature AS DOUBLE) BETWEEN -60 AND 60
              THEN CAST(temperature AS DOUBLE) END                            AS temp_c,
         -- ... the same pattern for dew point, wind, gust, visibility, ceiling, precipitation, pressure
         COALESCE(pres_wx_MW1, pres_wx_AU1, pres_wx_AW1)                      AS pres_wx
  FROM ghcnh_raw
), ranked AS (
  SELECT *, ROW_NUMBER() OVER (
           PARTITION BY station, hour_utc
           ORDER BY CASE report_type WHEN 'FM15' THEN 1 WHEN 'FM16' THEN 2 WHEN 'FM12' THEN 3 ELSE 9 END,
                    obs_utc DESC) AS rk
  FROM obs WHERE obs_utc IS NOT NULL
)
SELECT * EXCEPT (rk), year(hour_utc) AS year FROM ranked WHERE rk = 1;
