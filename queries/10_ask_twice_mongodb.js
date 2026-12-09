// 10 · Ask it twice (3 of 3): the same number as a MongoDB aggregation over route-by-month documents
// Engine: MongoDB Atlas (scripts/ask_it_twice.py); run in mongosh against the flights database
// Joins: none at query time; route_months was built by Spark from curated/flights (one doc per route x month)
// Result: 275,505 flights, 65,275 late, 23.69%; Claude over the MongoDB MCP server returned the same answer
db.route_months.aggregate([
  { $match: { origin: "ORD", year: 2024 } },
  { $group: { _id: null, flights: { $sum: "$n" }, late: { $sum: "$late" } } },
  { $project: { _id: 0, flights: 1, late: 1, late_rate: { $divide: ["$late", "$flights"] } } }
]);
