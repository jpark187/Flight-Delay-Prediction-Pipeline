# Claude over the MongoDB MCP server

**Setup:** Claude Desktop with the official MongoDB MCP server (`mongodb-mcp-server --readOnly`),
connected to Atlas as a read-only database user (`read` on the `flights` database only). The
connection string lives in the local Claude Desktop config, never in the repo.
**Date:** December 2026. **Data:** the serving documents built by `spark/build_serving_docs.py`
(history through 2025-12-31).

## 1. ORD's 2024 late rate: checked against the pipeline

**Question:** In the flights database, what was the 2024 late rate for departures from ORD? Use
route_months and sum the n and late fields.

**What Claude did:** looked at a sample document first to confirm the field names, then filtered
`route_months` to `origin: "ORD"`, `year: 2024`, summed `n` and `late` over the matching documents
and divided. It reported covering 1,754 route-month documents, with all 12 months of 2024 present.

**Answer:** about 23.7%: 65,275 late flights out of 275,505.

**Check:** identical to the pipeline's three-engine check (`results/ask_it_twice.csv`): Spark SQL,
DuckDB and MongoDB all gave 275,505 flights, 65,275 late, 23.69%. **Verified.**

## 2. Which airlines improved most between 2015 and 2025?

**Question:** Using carriers.yearly, which airlines improved most between 2015 and 2025?

**What Claude did:** compared each carrier's stored `late_rate` for 2015 and 2025, in percentage
points, and checked that ranking by relative change gives the same answer.

**Answer:** only two carriers improved. Spirit (NK) improved most, from 29.7% to 21.4% late
(−8.3 points); Envoy (MQ) slightly, from 21.7% to 21.0% (−0.7). The other nine carriers with data
in both years got worse, most of all Alaska (AS, +10.1 points), American (AA, +7.4), Delta
(DL, +6.2) and Hawaiian (HA, +6.0). Claude noted that only 11 of the 34 carrier codes have both
years: EV, US and VX stopped reporting before 2025, and G4, OH and YX started after 2015.

**Check:** Independently checked against the EDA's carrier_year table, computed by Spark over
 the joined flight table, a separate code path from the carriers documents Claude queried.
 The 2015 and 2025 late rates for NK, MQ, AS, AA, DL and HA all match to the displayed decimal,
 and NK and MQ are again the only improvers. The one difference is rounding: Hawaiian's change
 is +5.9 points from the EDA table versus +6.0 from Claude, from the same 11.3% → 17.3% rates.**Verified.**

## 3. How does the late rate on ORD→LGA change through the day?

**Question:** From routes.by_hour, how does the late rate on ORD→LGA change through the day?

**What Claude did:** read the route document's `by_hour` array and checked that the hourly counts
add up to the route's `n365` (11,176), so it could state the period covered.

**Answer:** the late rate climbs from 7.7% for 5 AM departures and 10.4% at 6 AM to about one in
three by midday, peaking at 44.5% for 6 PM departures, then easing slightly after 7 PM (39.6% at
7 PM, 38.5% at 8 PM). Claude noted that the breakdown covers the 365 days ending 2025-12-31, and
that hours with only 170–370 flights (5 AM, 9 AM, 3 PM, 7 PM) are noisier, so the 3 PM dip may not
be meaningful.

**Check:** the counts summing to `n365` confirms the documents are internally consistent. The
shape matches the EDA's national pattern (`eda/FINDINGS.md`: 7–9% at 5 AM rising to 26–29% at
7–8 PM in every era), and is steeper on this route into congested LGA. **Consistent.**

## Takeaway

Claude inspected the schema before querying, reproduced the pipeline's key number exactly, checked
its own work (all 12 months present; hourly counts summing to the route total), and stated its
caveats unprompted: which carriers lacked one of the years, which period the hourly data covers,
and which hours had small samples. Read-only access meant it could explore freely without any risk
to the data.
