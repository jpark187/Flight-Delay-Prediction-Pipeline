# Queries: what each one joins, where it runs, what it returned

The pipeline's queries live inside the Spark jobs as DataFrame code. This folder collects the key
ones in one place, written as Spark SQL (or DuckDB SQL / MongoDB MQL where that is the engine),
each with its joins, the file it comes from, and the result it produced. Files 08–10 are the same
number computed three ways; 09 and 10 can be run as written.

| # | Query | Joins / operations | Engine · source | Result |
|---|---|---|---|---|
| [01](01_source_overlap.sql) | BTS vs Data Expo, month by month | monthly BTS ⨝ monthly Data Expo on (year, month) | Spark · `spark/flights_to_parquet.py` | 24 of 24 overlap months identical (flights, late, cancelled) |
| [02](02_weather_hourly.sql) | One clean report per station-hour | QC and range filters; `ROW_NUMBER` over (station, hour) | Spark · `spark/weather_clean.py` | 21,797 station-years → `weather_hourly` |
| [03](03_flights_weather_join.sql) | Flights × weather they departed into | flights ⨝ time zones ⨝ code aliases ⨝ station manifest ⨝ hourly weather, origin and destination (left joins) | Spark · `spark/join_flights_weather.py` | 230.9 M rows; weather for the exact hour on 99%+ of flights from 1997 |
| [04](04_rolling_history.sql) | Rolling late rates, earlier days only | daily aggregate; window `RANGE 30 PRECEDING … 1 PRECEDING`; join back on (keys, day); shrinkage | Spark · `spark/build_features.py` | 99.96% of 51.7 M rows have route history; hand check matched |
| [05](05_aircraft_rotation.sql) | Aircraft rotation | `ROW_NUMBER`, `LAG` over (tail, date) | Spark · `spark/build_features.py` | turnaround known for 73% (the rest are first flights) |
| [06](06_eda_yearly.sql) | Late rate and delay tail by year | aggregate + approximate percentiles over 230.9 M rows | Spark · `spark/eda_aggregates.py` | 19.7% late overall; 9.8% in 2020; p99 ~100 → 224 min |
| [07](07_weather_by_era.sql) | Weather effect by era | `CASE` bins; aggregate by era × bin | Spark · `spark/eda_aggregates.py` | visibility < 1 km: 45.7% → 29.7% late; 30 °C+: 19.7% → 26.9% |
| [08](08_ask_twice_spark.sql) | ORD 2024 late rate (1 of 3) | filter + aggregate | Spark SQL · `spark/build_serving_docs.py` | 275,505 flights, 65,275 late, 23.69% |
| [09](09_ask_twice_duckdb.sql) | ORD 2024 late rate (2 of 3) | filter + aggregate on Parquet | DuckDB · `scripts/ask_it_twice.py` | identical |
| [10](10_ask_twice_mongodb.js) | ORD 2024 late rate (3 of 3) | `$match` + `$group` over route-months | MongoDB · `scripts/ask_it_twice.py` | identical; Claude via MCP also identical |
| [11](11_bts_monthly_shares.sql) | Shares as BTS publishes them | aggregate by (year, month) | Spark · `spark/build_serving_docs.py` | 2024 on time 77.9% vs BTS 78.10%; months within 0.2 pts |
| [12](12_route_documents.sql) | Route documents for the API | 365-day ⨝ 30-day ⨝ by-hour ⨝ carriers on (origin, dest) | Spark · `spark/build_serving_docs.py` | 6,927 routes, 433 airports, 34 carriers, 535,742 route-months; ~50 MB |
| [13](13_api_lookups.js) | What the API reads per request | five lookups by `_id` | MongoDB · `serving/app.py` | median ~2.0 s per prediction under load |
| [14](14_faa_events.js) | Live FAA events | start/end detection across snapshots; upserts; `$group` by type | Structured Streaming → MongoDB · `spark/stream_faa.py` | 17,290 snapshots → 360 events (189 delays, 88 ground stops, 45 closures, 38 GDPs) |
| [15](15_carrier_trend_mcp.js) | Airlines that improved, 2015 → 2025 | `$unwind` yearly; `$group` by carrier | MongoDB via Claude + MCP · `results/mcp_session.md` | NK −8.3 pts, MQ −0.7; all others worse |
| [16](16_model_segments.sql) | Storm-day evaluation | test predictions filtered by origin weather | Spark MLlib · `spark/train_model.py` | thunderstorm: 61.5% late, model 60.0%, baseline 26.7% |

Table names in the SQL match the Parquet folders and DataFrames in the jobs (`flights` =
`curated/flights`, `flights_wx` = `curated/flights_wx`, `weather_hourly` = `curated/weather_hourly`,
`operated_flights` = flights with a known outcome after de-duplication).
