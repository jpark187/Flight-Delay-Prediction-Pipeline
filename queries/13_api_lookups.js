// 13 · What the prediction API reads on every request (serving/app.py): five lookups by _id
// Engine: MongoDB Atlas, from Cloud Run
// Result: with the NWS weather fetch and scoring, median ~2.0 s under a 30-concurrent burst
//         (results/scaling/summary.md); every lookup is by primary key
db.routes.findOne({ _id: "ORD-SFO" });          // n30, late30, n365, late365, distance, duration
db.airports.findOne({ _id: "ORD" });            // dep_n30, dep_late30, dep_by_hour30 (origin x hour)
db.airports.findOne({ _id: "SFO" });            // arr_n30, arr_late30 (destination arrivals)
db.carriers.findOne({ _id: "UA" });             // n30, late30
db.airport_status.findOne({ _id: "ORD" });      // live FAA events (shown as context)
