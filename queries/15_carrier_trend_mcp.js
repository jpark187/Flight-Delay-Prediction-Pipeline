// 15 · Which airlines improved most, 2015 -> 2025 (asked in plain English through the MongoDB MCP server)
// Engine: MongoDB Atlas, queried by Claude (read-only user). This is an equivalent pipeline; Claude's own
//         tool calls and answer are in results/mcp_session.md
// Result: only Spirit (NK, 29.7% -> 21.4%, -8.3 pts) and Envoy (MQ, -0.7) improved; Alaska worst (+10.1);
//         verified against the EDA's carrier_year table (Spark), a separate code path
db.carriers.aggregate([
  { $unwind: "$yearly" },
  { $match: { "yearly.year": { $in: [2015, 2025] } } },
  { $group: { _id: "$_id",
              r2015: { $max: { $cond: [{ $eq: ["$yearly.year", 2015] }, "$yearly.late_rate", null] } },
              r2025: { $max: { $cond: [{ $eq: ["$yearly.year", 2025] }, "$yearly.late_rate", null] } } } },
  { $match: { r2015: { $ne: null }, r2025: { $ne: null } } },
  { $project: { change_pts: { $multiply: [{ $subtract: ["$r2025", "$r2015"] }, 100] }, r2015: 1, r2025: 1 } },
  { $sort: { change_pts: 1 } }
]);
