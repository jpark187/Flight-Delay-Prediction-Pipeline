#!/usr/bin/env bash
# deploy_api.sh - build and deploy the prediction API to Cloud Run (Stage 7).
#   scripts/deploy_api.sh                 # min-instances 0 (scales to zero; first request after idle is a cold start)
#   MIN_INSTANCES=2 scripts/deploy_api.sh # keeps 2 warm instances (the Stage 8 scaling comparison)
# The MongoDB connection string is injected from Secret Manager (mongo-uri); nothing secret is in the image.
set -euo pipefail
cd "$(dirname "$0")/.."
source env.sh
SERVICE=flight-delay-api
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com >/dev/null
if ! gcloud storage cp "${BUCKET}/model/model.json" serving/model.json 2>/dev/null; then
  echo "no trained model in ${BUCKET}/model/: using the released model in serving/model_release.json"
  cp serving/model_release.json serving/model.json
fi
NEW=$(gcloud run services describe "$SERVICE" --region="$REGION" >/dev/null 2>&1 && echo 0 || echo 1)
gcloud run deploy "$SERVICE" --source serving --region="$REGION" --allow-unauthenticated \
    --set-secrets=MONGO_URI=mongo-uri:latest --set-env-vars=MONGO_DB=flights \
    --min-instances="${MIN_INSTANCES:-0}" --max-instances=3 --concurrency=20 \
    --memory=512Mi --cpu=1 --timeout=30 --quiet
[ "$NEW" = "1" ] && scripts/log_time.sh CREATE "run/$SERVICE"
scripts/log_time.sh DEPLOY "run/$SERVICE (min-instances ${MIN_INSTANCES:-0})"
URL=$(gcloud run services describe "$SERVICE" --region="$REGION" --format='value(status.url)')
echo "$URL" > results/.api_url
echo "API: $URL"
curl -s "$URL/health"; echo
