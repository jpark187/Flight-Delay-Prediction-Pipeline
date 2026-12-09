-- 09 · Ask it twice (2 of 3): the same number in DuckDB, straight on the 2024 Parquet files (no Spark)
-- Engine: DuckDB (scripts/ask_it_twice.py). Runnable in Cloud Shell:
--   gcloud storage cp -r "$BUCKET/curated/flights/year=2024" ~/data/flights_2024/
--   python3 -c "import duckdb, os; print(duckdb.sql(open('queries/09_ask_twice_duckdb.sql').read().replace('~', os.path.expanduser('~'))))"
-- Result: 275,505 flights, 65,275 late, 23.69% (identical to Spark and MongoDB)
SELECT COUNT(*) AS flights, SUM(arr_del15)::BIGINT AS late, SUM(arr_del15) / COUNT(*) AS late_rate
FROM read_parquet('~/data/flights_2024/**/*.parquet', hive_partitioning = 1)
WHERE origin = 'ORD' AND cancelled = 0 AND arr_del15 IS NOT NULL;
