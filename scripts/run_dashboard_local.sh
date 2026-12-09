#!/usr/bin/env bash
# run_dashboard_local.sh - run the dashboard in Cloud Shell; open it with Web Preview -> port 8080.
set -euo pipefail
cd "$(dirname "$0")/.."
source env.sh
pip install --user --quiet streamlit altair pymongo requests pandas
if [ ! -d dashboard/data/eda ]; then
  mkdir -p dashboard/data/eda dashboard/data/checks
  gcloud storage cp -r "${BUCKET}/curated/eda/*" dashboard/data/eda/
  for t in model_metrics calibration segments; do gcloud storage cp -r "${BUCKET}/curated/checks/$t" dashboard/data/checks/; done
fi
[ -f results/drivers.csv ] && cp results/drivers.csv dashboard/data/drivers.csv
API_URL=$(cat results/.api_url) MONGO_URI="$MONGO_URI" \
  python3 -m streamlit run dashboard/app.py --server.port 8080 --server.headless true --browser.gatherUsageStats false
