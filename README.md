# Flight Delay Risk

<!-- live-links:start -->
> **Live during grading**
> - **Dashboard:** https://flight-delay-dashboard-auk2wxvx7q-uc.a.run.app
> - **Prediction API:** https://flight-delay-api-auk2wxvx7q-uc.a.run.app/docs (interactive) · example: [UA ORD → LGA, 6 PM](https://flight-delay-api-auk2wxvx7q-uc.a.run.app/predict?carrier=UA&origin=ORD&dest=LGA&date=2026-12-16&dep=18:00) · [health](https://flight-delay-api-auk2wxvx7q-uc.a.run.app/health)
>
> Both scale to zero when idle, so the first request after a quiet spell takes a few extra seconds.
<!-- live-links:end -->

**Will my flight be late?** For a scheduled US domestic flight, this pipeline estimates the chance it
arrives 15+ minutes late, using only information available before departure. It is for travelers
with tight connections and corporate travel desks deciding, on the day, whether to rebook or add
buffer time. Built on **230.9 million flights (Oct 1987 – Dec 2025)**, 39 years of NOAA hourly
weather and the live FAA airport-status feed.

## Results at a glance

| | |
|---|---|
| Data | 230,889,993 flights (BTS, with 1990–1999 from the ASA Data Expo); 21,797 weather station-years; 17,290+ FAA snapshots |
| Model | Logistic regression (Spark MLlib), trained 2018–2023, **test AUC 0.718 on 2025** vs 0.602 for the route-history baseline; calibrated |
| Storm days | Thunderstorm at origin: 61.5% actually late; model predicts **60.0%** (baseline 26.7%) |
| Checks | BTS vs Data Expo identical in all 24 overlap months; ORD 2024 late rate identical in Spark SQL, DuckDB and MongoDB (275,505 flights, 23.69%); monthly on-time rates within 0.2 pts of BTS's published figures |
| Scaling | Cloud Run min-instances 0 → 2: p95 6.4 s → 4.1 s under a burst, median unchanged, +$19.71/month idle → kept at 0 |

Findings: [eda/FINDINGS.md](eda/FINDINGS.md) · decisions and trade-offs: [docs/DECISIONS.md](docs/DECISIONS.md) ·
scaling: [results/scaling/summary.md](results/scaling/summary.md) · AI disclosure: [prompts.md](prompts.md) ·
original plan: [docs/ROADMAP.md](docs/ROADMAP.md)

<!-- drivers:start -->
## What moves the risk for a traveler

![What moves a flight's risk](docs/drivers.png)

Each row starts from an average flight and changes one thing a traveler would recognise, then
scores both versions with the trained model (`scripts/drivers_chart.py`, numbers in
[results/drivers.csv](results/drivers.csv); also on the dashboard's Model tab). Every other input
is held at its 2018–2023 training average, so the rows show each factor's own effect; real flights
often combine several (storms tend to coincide with busy evening hours).
<!-- drivers:end -->

<!-- queries:start -->
## Queries

The key queries are collected in [queries/](queries/README.md): what each one joins, which engine
runs it (Spark SQL, DuckDB, MongoDB), the job it comes from, and the result it produced, from the
flights × weather join and the rolling windows to the three-way ORD check and the MCP questions.
<!-- queries:end -->

## Architecture

![Architecture](docs/architecture.png)

(source: [docs/architecture.dot](docs/architecture.dot); render with `dot -Tpng docs/architecture.dot -o docs/architecture.png`)

| Tool | Job in the pipeline |
|---|---|
| Cloud Storage + Parquet | Data lake: raw files, curated Parquet partitioned by year/month, model, check tables |
| **Spark on Dataproc** | Clean, join flights to weather with time-zone conversion, rolling-window features, MLlib training, EDA aggregates, serving documents (workflows that create and delete their own clusters) |
| **Spark Structured Streaming** | FAA snapshots → event starts/ends → MongoDB, checkpointed |
| **MongoDB Atlas** | Serving store read by the API on every request; live FAA status |
| **DuckDB** | EDA and the ask-it-twice check directly on Parquet |
| **Claude + MongoDB MCP server** | Plain-English questions over the documents (read-only) |
| Cloud Run | Prediction API (FastAPI) and dashboard (Streamlit), scale to zero |
| Secret Manager | MongoDB connection string for the cluster and Cloud Run |

## Repository layout

```
loaders/   download BTS, Data Expo, NOAA weather; airport-station and time-zone tables
stream/    FAA poller (runs on a small VM as a systemd service)
spark/     Spark jobs: transform, EDA aggregates, features, training, serving docs, streaming
eda/       DuckDB EDA (2024 detail), full-history charts, FINDINGS.md
serving/   prediction API (FastAPI) for Cloud Run
dashboard/ Streamlit dashboard for Cloud Run
scripts/   setup, run, deploy, check, load-test and cleanup scripts
tests/     offline tests for the API and dashboard
results/   check tables, timings, scaling results, EDA charts
docs/      architecture diagram, decisions page, roadmap
```

## Quick path for a grader (about 1 hour, mostly waiting)

From a clean Google Cloud project (free trial; do not upgrade billing), in Cloud Shell:

```bash
git clone https://github.com/jpark187/Flight-Delay-Prediction-Pipeline.git flight-delay-pipeline
cd flight-delay-pipeline && cp env.sh.example env.sh && nano env.sh   # project, region, bucket, MONGO_URI
scripts/setup.sh                              # APIs + bucket
scripts/run_stage1.sh sample                  # 2024 flights + weather for 30 airports (minutes)
scripts/run_stage2.sh sample                  # Spark on a single-node Dataproc cluster, deleted after
cat results/join_coverage/*.csv               # flights with time zone and weather, 2024
python3 -m pytest tests/ -q                   # offline tests
scripts/deploy_api.sh && scripts/try_api.sh UA ORD SFO 2   # uses the released model if none was trained
scripts/cleanup.sh                            # delete everything this project created
```

The full history (1987–2025), the model, MongoDB, streaming and the dashboard use the same
scripts in `full` mode, described stage by stage below. `serving/model_release.json` is the trained
model (113 coefficients; no data or secrets), so the API can be deployed without retraining.
MongoDB Atlas (free tier) needs a cluster and a connection string in `env.sh` and Secret Manager;
see Stages 5–6. Without it, the API still answers, using default history rates.

## Data sources

| Source | Obtained by | Licence |
|---|---|---|
| BTS Reporting Carrier On-Time Performance, Oct 1987 – Dec 2025 | `loaders/load_bts.sh` (BTS PREZIP; GitHub mirror fallback) | US government, public domain |
| ASA Data Expo 2009 (BTS data, Oct 1987 – Apr 2008), used for 1990–1999, which BTS PREZIP no longer serves (404 for every month, checked Nov 10, 2026) | `loaders/load_expo.sh` (Harvard Dataverse, doi:10.7910/DVN/HG7NV7) | Public research dataset |
| NOAA GHCNh hourly weather (station-year Parquet) | `loaders/load_weather.sh` (NOAA AWS open-data mirror; NCEI fallback) | US government, public domain |
| OurAirports airport coordinates | `loaders/build_station_map.py` | Public domain |
| Airport time zones (`airportsdata` package) | `loaders/build_airport_tz.py` | MIT licence |
| FAA NAS airport status (live XML, 1 snapshot/min) | `stream/faa_poller.sh` on a free-tier VM | US government |

No data is stored in this repo; the loaders fetch it.

## Stage 0 · Setup (once)

Prerequisites: a Google Cloud project on the free trial (do **not** upgrade the billing account),
and a budget alert (Billing → Budgets & alerts, e.g. $10). Open **Cloud Shell**, then:

```bash
git clone https://github.com/jpark187/Flight-Delay-Prediction-Pipeline.git flight-delay-pipeline
cd flight-delay-pipeline
cp env.sh.example env.sh        # edit: PROJECT_ID, REGION, ZONE, BUCKET
scripts/setup.sh                # enables APIs, creates the bucket
```

Choose a bucket name that does not contain your project id. `env.sh` is git-ignored; never commit it.

## Stage 1 · Ingest

**1. Sample run (Cloud Shell, a few minutes).** 2024 flights plus 2024 weather for the 30 busiest airports. This is also the grader path.

```bash
scripts/run_stage1.sh sample
```

Expected: 12 monthly flight files, ~30 weather files, a matched-airport count, bytes per folder.
`build_station_map.py` also prints the NOAA station-list header and the match rate; check both.

**2. Start the FAA poller (runs until the demo).**

```bash
scripts/create_poller_vm.sh
scripts/check_poller.sh         # after ~3 minutes: count of today's snapshots + the latest one
```

**3. Full run (loader VM, several hours).**

```bash
scripts/create_loader_vm.sh     # prints the copy, ssh and tmux commands to run next
# ... when the full run has finished:
scripts/delete_loader_vm.sh
```

Both loaders are resumable: rerun the same command after any failure and finished months/years are skipped.

**4. Fill the 1990s gap (any machine, ~10 minutes).**

```bash
START_YEAR=1990 END_YEAR=1999 loaders/load_expo.sh
```

## Stage 2 · Transform (Spark on Dataproc)

```bash
scripts/check_quota.sh          # CPU quota caps the cluster size
scripts/run_stage2.sh sample    # 2024 only; single-node cluster, created and deleted by the script
scripts/run_stage2.sh full      # all years; WORKERS=2 WORKER_TYPE=e2-standard-4 by default
# or, for the long run, as a Dataproc workflow that needs no open terminal:
scripts/run_stage2_workflow.sh full && scripts/stage2_status.sh   # rerun status any time
```

Three jobs in `spark/`: `flights_to_parquet.py` (BTS + Data Expo → one schema, with a
month-by-month source comparison), `weather_clean.py` (one quality-checked report per
station-hour), `join_flights_weather.py` (scheduled departure converted to UTC with the
airport's time zone; latest weather report taken before departure at origin and destination).
Job run times are appended to `results/stage2_timings.csv`; check tables are copied to `results/`.

## Stage 3 · EDA (DuckDB, no cluster)

```bash
pip install --user duckdb pandas matplotlib
source env.sh && python3 eda/eda_2024.py      # charts + summary in results/eda/
```

Full history (230M flights) is too big for Cloud Shell, so Spark computes small aggregate tables
on a cluster and the charts are drawn locally from those:

```bash
WORKERS=3 scripts/run_eda_workflow.sh       # Dataproc workflow, ~30-45 min, cluster auto-deleted
WORKERS=3 scripts/stage2_status.sh           # until DONE
source env.sh && python3 eda/eda_full.py     # charts + summary in results/eda_full/
```

## Stage 4 · Features (Spark on Dataproc)

`spark/build_features.py` builds one row per operated flight for 2018–2025 using only information
available before departure: schedule, rolling late rates over the days *before* the flight
(route, origin, origin × hour, destination, carrier; sparse routes shrunk toward the origin),
aircraft rotation from the schedule, and decoded origin/destination weather. Split: train 2018,
2019, 2021–2023; 2020 flagged; valid 2024; test 2025.

```bash
WORKERS=3 scripts/run_workflow.sh features build_features    # no open terminal needed
WORKERS=3 scripts/stage2_status.sh                            # until DONE
```

### Model (Spark MLlib)

`spark/train_model.py` fits logistic regression on a 30% sample of the training split (two
variants: with and without weather), compares both against a baseline (the route's 30-day late
rate), evaluates on 2024, 2025 and 2020, and exports `model/model.json`, which the API scores
without Spark. A 200-flight scoring sample lets the API test reproduce Spark's probabilities.

```bash
WORKERS=3 scripts/run_workflow.sh train train_model
WORKERS=3 scripts/stage2_status.sh            # until DONE
python3 scripts/show_model_results.py         # metrics, calibration, segments, top inputs
```

## Stage 5 · MongoDB Atlas (serving store) and cross-checks

Spark builds small JSON-lines documents on the cluster; a Cloud Shell script loads them into an
Atlas M0 cluster, so Dataproc never holds database credentials. Documents are what the API looks
up by key on every request (route, airport, carrier); the flight history itself stays in Parquet.

```bash
WORKERS=3 scripts/run_workflow.sh serving build_serving_docs   # routes, airports, carriers, route_months
WORKERS=3 scripts/stage2_status.sh                              # until DONE
pip install --user pymongo duckdb
source env.sh && python3 scripts/load_mongo.py                  # needs MONGO_URI in env.sh
source env.sh && python3 scripts/ask_it_twice.py                # ORD 2024: Spark SQL = DuckDB = MQL
```

## Stage 6 · Streaming (Spark Structured Streaming → MongoDB)

`spark/stream_faa.py` reads FAA snapshots from `stream/faa/` as a checkpointed file stream, parses
every airport event, detects starts and ends by comparing consecutive snapshots, and writes
`airport_status` (live), `faa_events` (history) and `faa_snapshots` (counts over time) to MongoDB.
The connection string comes from Secret Manager (`mongo-uri`) at runtime. `PUBLIC_IP=1` gives this
one short-lived single-node cluster an external IP: Dataproc 2.2 clusters are internal-only by default
and can reach Google services but not MongoDB Atlas or PyPI.

```bash
WORKERS=0 PUBLIC_IP=1 scripts/run_workflow.sh faa stream_faa full    # backlog, then stop
WORKERS=0 PUBLIC_IP=1 scripts/run_workflow.sh faa stream_faa live    # 10-minute live run (demo)
```

## Stage 7 · Prediction API (Cloud Run)

`serving/` is a FastAPI service: for one flight it rebuilds the model's 97 inputs exactly as Spark
did (route/airport/carrier documents from MongoDB, the latest National Weather Service observation
at both airports, the schedule), scores them with `model.json`, and returns the probability, the
input groups that drive it, the route's history and any live FAA event at either airport.

```bash
python3 -m pytest tests/ -q            # offline tests (in-memory MongoDB, weather stubbed)
scripts/deploy_api.sh                  # build + deploy; prints the URL
scripts/try_api.sh UA ORD SFO 2        # a UA flight ORD->SFO departing in 2 hours
```

Weather is used only for departures within 6 hours (current conditions say little about later).
Without the aircraft's schedule, legs flown earlier that day and turnaround are estimated from the
departure hour and reported under `assumed_inputs`.

## Stage 7 · Dashboard (Streamlit on Cloud Run)

Six tabs: overview (38 years), when and where delays happen, weather effects by era and storm-day
predictions, model evaluation and calibration, the live FAA view (map, events over time, busiest
airports) and "check a flight", which calls the API. Aggregate tables come from Spark; live data
from MongoDB.

```bash
scripts/run_dashboard_local.sh     # in Cloud Shell: Web Preview -> port 8080
scripts/deploy_dashboard.sh        # public URL on Cloud Run
python3 -m pytest tests/ -q        # includes a smoke test of every tab
```

## Stage 8 · Scaling decision: Cloud Run min-instances 0 vs 2

One knob, one fixed load: 300 prediction requests, 30 at a time, the same 48 flights each run,
after the same 20-minute idle period. The API tags each response with its container id and request
number, so cold starts are counted directly.

```bash
scripts/run_scaling_test.sh 0       # ~25 min: deploy min 0, idle, load test
scripts/run_scaling_test.sh 2       # ~25 min: deploy min 2, idle, load test
python3 scripts/scaling_summary.py  # results/scaling/summary.md
MIN_INSTANCES=0 scripts/deploy_api.sh   # back to scale-to-zero (stops idle billing)
```

### Bucket layout

```
gs://BUCKET/
  raw/YYYY/MM/*.csv                      BTS monthly files
  weather/raw/YYYY/GHCNh_<id>_YYYY.parquet  NOAA station-years (+ _COMPLETE marker per full year)
  reference/airport_station_map.csv      airport -> nearest weather station
  raw_expo/YYYY.csv.bz2                  Data Expo years (1990-1999)
  weather/manifest/YYYY.csv              airport -> station actually used each year
  reference/airport_tz.csv               airport -> IANA time zone
  stream/faa/dt=YYYY-MM-DD/*.xml         FAA snapshots, one per minute
  curated/flights/  curated/weather_hourly/  curated/flights_wx/   Spark outputs (Parquet)
  curated/checks/                        source overlap, join coverage
```

## Cost discipline

Every create and delete is in `timestamps.txt` (scripts log as they go;
`scripts/reconcile_timestamps.py` fills gaps from Google Cloud's operation records and writes
`results/resource_lifetimes.csv`). `scripts/cleanup.sh` deletes the VMs, clusters, Cloud Run
services and container images and, on confirmation, the bucket.

| Resource | Lifetime | Approx. cost |
|---|---|---|
| Dataproc clusters | per job; workflows delete them, 30-min idle auto-delete otherwise | cents to ~$1 per full run |
| Loader VM (e2-small) | the full download only | cents |
| FAA poller VM (e2-micro, free tier) | Nov 9 until after the demo | external IP ~$3.65/month |
| Bucket (~100 GB raw + curated) | until cleanup | ~$0.02/GB-month |
| Cloud Run API and dashboard | min-instances 0 (scale to zero) | free tier at this traffic |
| MongoDB Atlas | free (M0) cluster | $0 |
| Secret Manager | one secret | free tier |

## AI disclosure

See `prompts.md`.
