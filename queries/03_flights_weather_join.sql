-- 03 · Every flight joined to the weather it departed into (origin and destination)
-- Engine: Spark (spark/join_flights_weather.py)
-- Joins:  flights ⨝ airport_tz ON origin                       (local scheduled time -> UTC, with daylight saving)
--                 ⨝ airport_alias ON origin                    (older codes, e.g. PBI -> DJT)
--                 ⨝ station manifest ON (airport, year)        (which station describes the airport that year)
--                 ⨝ weather_hourly ON (station, hour)          (latest full hour whose reports are all before departure)
--         same three joins again for the destination; all LEFT joins, so the grain stays one row per flight
-- Result: 230,889,993 rows; weather for the exact hour on 88% of 1987–89 flights and 99%+ from 1997
--         -> results/join_coverage/
WITH f AS (
  SELECT fl.*, tz.tz,
         to_timestamp(concat_ws(' ',
             CAST(CASE WHEN crs_dep_hhmm = 2400 THEN date_add(flight_date, 1) ELSE flight_date END AS STRING),
             lpad(CAST(CASE WHEN crs_dep_hhmm = 2400 THEN 0 ELSE crs_dep_hhmm END AS STRING), 4, '0')),
           'yyyy-MM-dd HHmm')                                                  AS crs_dep_local
  FROM flights fl LEFT JOIN airport_tz tz ON tz.iata = fl.origin
), g AS (
  SELECT *, to_utc_timestamp(crs_dep_local, tz)                               AS crs_dep_utc,
         date_trunc('hour', to_utc_timestamp(crs_dep_local, tz) - INTERVAL 30 MINUTES) AS wx_hour_utc
  FROM f
)
SELECT g.*,
       mo.ghcn_id AS o_station, wo.temp_c AS o_temp_c, wo.visibility_km AS o_visibility_km, wo.pres_wx AS o_pres_wx,
       md.ghcn_id AS d_station, wd.temp_c AS d_temp_c, wd.visibility_km AS d_visibility_km, wd.pres_wx AS d_pres_wx
       -- ... all 12 weather fields for each side
FROM g
LEFT JOIN airport_alias ao  ON ao.code = g.origin
LEFT JOIN manifest      mo  ON mo.iata = COALESCE(ao.ref_code, g.origin) AND mo.year = year(g.wx_hour_utc)
LEFT JOIN weather_hourly wo ON wo.station = mo.ghcn_id AND wo.hour_utc = g.wx_hour_utc
LEFT JOIN airport_alias ad  ON ad.code = g.dest
LEFT JOIN manifest      md  ON md.iata = COALESCE(ad.ref_code, g.dest) AND md.year = year(g.wx_hour_utc)
LEFT JOIN weather_hourly wd ON wd.station = md.ghcn_id AND wd.hour_utc = g.wx_hour_utc;
