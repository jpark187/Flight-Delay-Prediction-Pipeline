-- 05 · Aircraft rotation from the schedule: legs flown earlier that day and scheduled turnaround
-- Engine: Spark (spark/build_features.py)
-- Operations: window ROW_NUMBER and LAG over (tail number, date) ordered by scheduled departure
-- Result: every feature row has a leg count; 73% have a turnaround (the rest are mostly first flights of the day)
SELECT *,
       ROW_NUMBER() OVER w - 1                                                     AS legs_before,
       CASE WHEN LAG(dest) OVER w = origin
             AND (unix_timestamp(crs_dep_local) - unix_timestamp(LAG(crs_arr_local_est) OVER w)) / 60 BETWEEN 0 AND 1440
            THEN (unix_timestamp(crs_dep_local) - unix_timestamp(LAG(crs_arr_local_est) OVER w)) / 60 END
                                                                                   AS turn_min
FROM operated_flights
WHERE length(regexp_replace(tail_num, '[^A-Za-z0-9]', '')) >= 3
WINDOW w AS (PARTITION BY tail_num, flight_date ORDER BY crs_dep_local);
