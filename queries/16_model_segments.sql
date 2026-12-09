-- 16 · Model evaluation on storm days: actual vs predicted late rate (2025 test year)
-- Engine: Spark MLlib + Spark SQL (spark/train_model.py)
-- Joins:  model predictions on split = 'test' (features carry origin weather flags)
-- Result: thunderstorm at origin: 61.5% late; full model predicts 60.0%, baseline 26.7%, no-weather 33.6%
--         snow at origin: 58.9% late; full 55.6%, baseline 23.1%, no-weather 21.0%   -> results/segments/
SELECT 'origin_thunder' AS segment, COUNT(*) AS n, AVG(label) AS late_rate, AVG(p) AS mean_pred
FROM test_predictions WHERE o_wx_thunder = 1
UNION ALL
SELECT 'origin_snow', COUNT(*), AVG(label), AVG(p)
FROM test_predictions WHERE o_wx_snow = 1;
-- (AUC within each segment from BinaryClassificationEvaluator on the same filtered rows)
