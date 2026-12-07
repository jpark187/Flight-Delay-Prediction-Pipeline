# AI disclosure (prompts.md)

I used Claude (Anthropic) throughout this project: to plan it, to write most of the code and
scripts, and to explain results. I ran every step myself in Google Cloud, read the outputs, and
reported back what happened; most of the corrections below started with an output I noticed was
wrong or incomplete. I am responsible for every line and every number in the submission.

How the work was checked, beyond reading the code:

- **Every stage was run on a small sample before the full data** (2024 flights and 30 airports first).
- **Results were checked against independent sources:** BTS vs the ASA Data Expo in all 24
  overlap months (identical); ORD's 2024 late rate computed by Spark SQL, DuckDB and MongoDB
  (identical: 275,505 flights, 65,275 late); monthly on-time rates against BTS's published Air
  Travel Consumer Report figures (within 0.2 points every month); Claude over the MongoDB MCP
  server returning the same ORD figure.
- **Claude's code was tested before it ran on real data:** locally on synthetic data shaped like
  the real schemas (time zones and daylight saving, "2400" departures, quality codes, streaming
  restarts), and with automated tests (the API reproduces Spark's probabilities on 200 saved
  flights; the dashboard renders every tab).

## Log: what I asked, what Claude produced, what I checked or corrected

| Date | What I asked | What Claude produced | What I checked or corrected |
|---|---|---|---|
| Oct 2026 | Project ideas from the course PDF; then the flight-delay project | Four ideas; a half-page proposal | Chose flight delays; set the scope to 2015–2025; rewrote the "why not one machine" paragraph around data size; added the pre-departure-only rule and the Airflow stretch |
| Oct 2026 | Revise after Steve's feedback (9.5/10) | Plan: full 1987 history, NOAA hourly weather, the FAA live feed, a named audience | Picked NOAA weather over the FAA feed for training because the FAA feed has no history; kept the FAA feed as the streaming source |
| Nov 8 | Check the plan against the second (200-point) rubric | Gap list: EDA missing, Cloud Run not on the tool list, big-data rule borderline on disk | Added EDA, Claude over the MongoDB MCP server, DuckDB and streaming; wrote `docs/ROADMAP.md` |
| Nov 8 | Stage 0–1 scripts (setup, loaders, poller, VMs) | Setup, three loaders, the FAA poller as a systemd service, verify and cleanup scripts | Bucket creation failed: names must be lowercase; fixed `env.sh` |
| Nov 8 | Push the repo to GitHub | Instructions | My first upload put files at the top level and committed `env.sh` with the project ID; deleted and recreated the repo, then pushed from Cloud Shell with the folder structure and `.gitignore` |
| Nov 9 | Run the sample load | — | 27 of 30 weather files: ORD, MSP and DCA missing. The nearest station was inactive; Claude rewrote the matcher to rank up to 5 candidate stations per airport and record the station actually used each year |
| Nov 9 | Rerun | — | 30/30, but the run stopped before uploading: a `grep` with no matches made the strict-mode script exit. Fixed with `\|\| true`; Claude's earlier test always had one missing airport, so it never hit this case |
| Nov 10 | The full BTS download stopped at 1990-01 | Diagnosis commands | Probed BTS: every month 1990–1995 returned 404, 2000+ returned 200, and the mirror lacked them too. Claude added missing-month handling and a loader for the ASA Data Expo (Harvard Dataverse) to fill 1990–1999 |
| Nov 10 | 404s were being retried ~2 minutes each | — | Removed retry-on-all-errors so the gap is skipped in seconds |
| Nov 10 | Stage 2 Spark jobs | `inspect_sources.sh` first, to print the real schemas | The real columns differed from assumptions (329 weather columns, text-typed values, three report types); the jobs were written against the inspected schemas and tested locally on fake data |
| Nov 10 | Run Stage 2 on the sample | — | Join coverage showed 29,476 flights (0.42%) with no time zone, all at PBI: the reference sources now list West Palm Beach as DJT. Added an alias table for time zones and the weather lookup; no-time-zone became 0.0 |
| Nov 10 | EDA on 2024 | DuckDB script, charts, `eda/FINDINGS.md` | Reviewed each finding and the design decision it drives |
| Nov 10–11 | Overnight full weather download | — | Only 1987–1988 finished overnight. Claude added download time limits, skipped the second server on 404s and raised parallelism to 16 |
| Nov 11 | Restart the weather load | — | It crashed in 1989 with zero files. Claude's "mirror 404 means no file" assumption was wrong: the AWS mirror lacks the older years. A 4-request probe confirmed it (1989: mirror 404, NCEI 200). Restored the NCEI fallback with the new time limits; zero-file years are no longer marked complete |
| Nov 11 | Background jobs kept dying | Moved the loader to a systemd service | Claude's earlier "died on disconnect" diagnoses were wrong; it was the same crash. Also learned that Ctrl+B is captured by Cloud Shell's own tmux, so detaching never reached the VM |
| Nov 11 | Full Stage 2 as a Dataproc workflow | Workflow launcher and status script | The status script never found the jobs (unsupported cluster-name filter); rewrote it to read the workflow's own record. Full run: 230,889,993 flights; BTS and the Data Expo identical in all 24 overlap months |
| Nov 11 | EDA over the full history | Spark aggregates plus local charts | Structural breaks in 2003 and 2018 (new reporting carriers) led to training on 2018–2023 only; fog and low ceilings matter far less than in the 1990s |
| Nov 11 | Stage 4 features | `build_features.py` | Checked one flight's 30-day route rate by hand against the 30 days before it: it matched, so there is no leakage from the flight's own day |
| Nov 16 | Stage 4 model | `train_model.py`, exported to `model.json` | Test AUC 0.718 vs a 0.602 baseline; storm-day predictions close to actual. Noted coefficient interplay (`turn_known`, `orig30_rate`) so I would not over-read single coefficients |
| Nov 17 | Stage 5: MongoDB, ask-it-twice, the BTS check | Serving documents, loader, three-way check | The Atlas SSL handshake failed because of the IP access list; added 0.0.0.0/0. Looked up BTS's published 2024 figures: 78.1% on time vs our 77.9% |
| Nov 18–21 | Stage 6 streaming | `stream_faa.py` with Secret Manager | Four fixes: (1) cluster creation failed with the pip-package setting and (2) the job could not reach PyPI, both because Dataproc 2.2 clusters have no external IP, so this job alone gets a public IP; (3) "bad auth": the secret I entered in the console did not match `env.sh` (compared hashes, re-added it from `env.sh`); (4) the FAA's section is "Ground Stop Programs", so 88 events were mislabelled and were relabelled in MongoDB |
| Nov 21 | Duplicate launches | — | I accidentally started several workflows; Claude added `cancel_workflows.sh` and a launcher guard that refuses to start while one is running |
| Dec 2 | Stage 7 API | FastAPI service on Cloud Run | Tests: the API rebuilds exactly the inputs Spark prepared (checked case by case against Spark's own code), and scoring from `model.json` (113 inputs) matches Spark's probabilities on 200 saved flights |
| Dec 2 | Stage 7 dashboard | Streamlit app with 6 tabs | It spun forever in Cloud Shell Web Preview; disabled the CORS/XSRF checks for the local preview only |
| Dec 2 | Claude over the MongoDB MCP server | Setup steps, read-only user, config | My config had two JSON objects, so the server never loaded; merged them. Claude answered ORD 2024 correctly (275,505 flights, 23.69%). Rotated the reader password after pasting it into chat |

## What I would do differently
Completion of this project was mostly smooth, with a series of small setbacks. There are a couple of things I would change, mostly small things that would have expedited the construction of the overall pipeline. One example is verifying assumptions before writing the code. The most avoidable errors weren't syntax errors but wrong beliefs: that a 404 error on the NOAA mirror meant no file existed, that background jobs were dying on disconnect, and that the Bureau of Transportation Statistics dataset contained data for every year. Each was resolved by a small probe, like four test requests or checking a file count. I probably would have saved a lot of time by performing these small checks before jumping into writing code. It is a good habit to develop, as it saves time on setup and leaves more time for deeper analysis. When working with Claude, I would ask it to test its assumptions on a small sample before building on them, since several of the wrong beliefs above came from its suggestions as well as my own.

On the modeling side, I would have tried more complex methods, such as gradient-boosted trees or a neural network. I chose logistic regression because this project focused on the data and on making the whole pipeline work at the scale of the dataset, and because its probabilities were well calibrated and simple to serve. Although performance is decent for a simple logistic regression, it would have been interesting to see how other techniques compare.

Overall, I had fun working on this project, and given the scale of the data and the use case, it was good practice for the type of analysis performed in industry.
