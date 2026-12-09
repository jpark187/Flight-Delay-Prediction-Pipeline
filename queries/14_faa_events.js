// 14 · Live FAA events: what the streaming job writes, and queries over the result
// Engine: Spark Structured Streaming (spark/stream_faa.py) -> MongoDB Atlas
// Logic per micro-batch: parse each snapshot -> set of active (airport, type, direction) keys;
//   key in current but not previous snapshot -> START (upsert a new faa_events doc)
//   key in previous but not current          -> END   (set end time)
//   key in both                              -> update last_seen and peak delay
// Result: 17,290 snapshots (Nov 9 – Dec 1) -> 360 events: 189 delays at 30 airports, 88 ground stops at 25,
//         45 closures at 17, 38 ground delay programs at 12      -> results/faa_stream_summary/
db.faa_events.updateOne(                                   // the upsert for an event that just started
  { _id: "ORD|ground_stop||2026-11-10T01:00:00Z" },
  { $setOnInsert: { airport: "ORD", type: "ground_stop", start: "2026-11-10T01:00:00Z" },
    $set: { active: true, last_seen: "2026-11-10T01:00:00Z" }, $inc: { snapshots: 1 } },
  { upsert: true });
db.faa_events.aggregate([                                  // events by type, with the number of airports
  { $group: { _id: "$type", events: { $sum: 1 }, airports: { $addToSet: "$airport" } } },
  { $project: { events: 1, airports: { $size: "$airports" } } },
  { $sort: { events: -1 } }
]);
