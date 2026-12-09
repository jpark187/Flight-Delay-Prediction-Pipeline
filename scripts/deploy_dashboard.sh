#!/usr/bin/env bash
# deploy_dashboard.sh - copy the small Spark aggregate tables into the image and deploy the
# Streamlit dashboard to Cloud Run (live FAA data from MongoDB; "Check a flight" calls the API).
set -euo pipefail
cd "$(dirname "$0")/.."
source env.sh
SERVICE=flight-delay-dashboard
API_URL=$(cat results/.api_url 2>/dev/null || true)
[ -n "$API_URL" ] || { echo "deploy the API first (scripts/deploy_api.sh)"; exit 1; }
rm -rf dashboard/data && mkdir -p dashboard/data/eda dashboard/data/checks
gcloud storage cp -r "${BUCKET}/curated/eda/*" dashboard/data/eda/
for t in model_metrics calibration segments source_overlap bts_monthly; do
  gcloud storage cp -r "${BUCKET}/curated/checks/$t" dashboard/data/checks/ 2>/dev/null || true
done
[ -f results/drivers.csv ] || python3 scripts/drivers_chart.py
cp results/drivers.csv dashboard/data/drivers.csv
NEW=$(gcloud run services describe "$SERVICE" --region="$REGION" >/dev/null 2>&1 && echo 0 || echo 1)
gcloud run deploy "$SERVICE" --source dashboard --region="$REGION" --allow-unauthenticated \
    --set-secrets=MONGO_URI=mongo-uri:latest --set-env-vars="MONGO_DB=flights,API_URL=${API_URL}" \
    --min-instances=0 --max-instances=2 --memory=1Gi --cpu=1 --timeout=300 --session-affinity --quiet
[ "$NEW" = "1" ] && scripts/log_time.sh CREATE "run/$SERVICE"
URL=$(gcloud run services describe "$SERVICE" --region="$REGION" --format='value(status.url)')
echo "$URL" > results/.dashboard_url
echo "Dashboard: $URL"
