# Decisions and trade-offs (one page)

**Problem:** the day-of chance that a US domestic flight arrives 15+ minutes late, for travelers
with tight connections and corporate travel desks, using only information known before departure.

## Why these tools (each has one job)

- **GCS + Parquet (data lake):** 80 GB of BTS CSVs, 12 Data Expo years and 21,797 weather
  station-years land raw; curated Parquet partitioned by year/month cut 2024's 3.2 GB to 84 MB.
- **Spark on Dataproc (scale out):** 230.9M flights joined to 39 years of hourly weather with
  time-zone conversion, six rolling windows and model training. One 4-vCPU machine handles a
  year; the full history ran on 14 vCPUs as Dataproc workflows that create and delete their own
  clusters, so nothing idles.
- **Spark Structured Streaming:** the FAA feed is live-only; a checkpointed file stream turns
  17,290+ one-minute snapshots into event starts and ends exactly once, across runs.
- **MongoDB Atlas (serving store):** the API looks up a route, two airports and a carrier by key
  on every request, and the stream upserts live status. Documents fit that access pattern;
  the store is about 50 MB on disk (23 MB of compressed data plus 27 MB of indexes), a tenth
  of the free tier, while the 230.9M-flight history stays in Parquet.
- **DuckDB:** EDA and the "ask it twice" check straight on Parquet, with no cluster.
- **Cloud Run:** the prediction API and the dashboard scale to zero between uses.
- **Claude + MongoDB MCP server:** plain-English questions over the documents, read-only user
  plus `--readOnly`; it reproduced ORD 2024 exactly (275,505 flights, 23.69% late).

## Key decisions

- **Pre-departure only:** weather from the last report before departure; history windows end the
  day before; delay causes and departure delay never used. Weather only for departures within 6 h.
- **Train 2018–2023 (no 2020), validate 2024, test 2025:** BTS added reporting carriers in 2003
  and 2018, and weather effects shifted over decades (fog matters far less than in the 1990s).
- **Logistic regression, not a tree ensemble:** calibrated probabilities (predicted 30% ≈ 30%
  late), explainable input groups, and a 113-input model the API scores without Spark. Test AUC
  0.718 vs 0.602 baseline; on thunderstorm days it predicts 60% vs 61.5% actual.
- **Fill the BTS 1990–1999 gap from the ASA Data Expo:** identical to BTS in all 24 overlap months.
- **Secrets:** `env.sh` (git-ignored) and Secret Manager; a public IP only for the short-lived
  streaming cluster, which must reach Atlas.
- **Scaling: min-instances 0.** Two warm instances cut p95 from 6.4 s to 4.1 s under a burst
  but cost $19.71/month idle; the median (2.0 s) is set by per-request database work, not start-up.

## What it cost:
 About $9 at list price from Nov 8 to Dec 6 (Cloud Storage $3.57 for ~100 GB of raw and curated data; Compute
Enginer $3.20 for the loader and poller VMs and the Dataproc clusters; networking $2.29, mostly the poller's external IP;
Cloud Run $0.05). MongoDB Atlas (free tier) and Secret Manager cost nothing. Everything was covered by the free-trial credit ($285.64 
of $300 left), with no billing upgrade. The Google Cloud project also carries $2.39 from other course assignments (Cloud Composer,
Vertex AI), not included here. Full history and 230.9M flights for about $9 came from Dataproc workflows that delete their clusters, 
Cloud Run scaling to zero and free-tier VMs and databases. 
 Resource lifetimes are in `results/resource_lifetimes.csv`; every create/delete is in `timestamps.txt`.

## With twice the time

- Compare gradient-boosted trees against the calibrated logistic model.
- Use the aircraft's real schedule for rotation features instead of estimating them.
- Make FAA status a model input once enough history has been collected.
- Cut the API median: one MongoDB aggregation instead of four lookups, Atlas in the same region,
  and warm connections and weather at container start-up.
- Use NWS forecasts for flights more than 6 hours out; tag FAA "closures" that only restrict
  private aviation; refresh monthly with Airflow and monitor drift.

**Known limits:** history documents run through 2025-12-31; rotation inputs are estimated in the
API; 65 small airports (mostly Alaska) have no weather station within 15 km.
