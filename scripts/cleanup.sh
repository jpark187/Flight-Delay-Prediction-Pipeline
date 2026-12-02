#!/usr/bin/env bash
# cleanup.sh - delete everything this project created.
# Later stages add Cloud Run services and the Atlas cluster here.
set -uo pipefail
cd "$(dirname "$0")/.."
source env.sh

scripts/delete_cluster.sh
if gcloud run services describe flight-delay-api --region="$REGION" >/dev/null 2>&1; then
  gcloud run services delete flight-delay-api --region="$REGION" --quiet && scripts/log_time.sh DELETE run/flight-delay-api
fi
if gcloud run services describe flight-delay-dashboard --region="$REGION" >/dev/null 2>&1; then
  gcloud run services delete flight-delay-dashboard --region="$REGION" --quiet && scripts/log_time.sh DELETE run/flight-delay-dashboard
fi
gcloud artifacts repositories delete cloud-run-source-deploy --location="$REGION" --quiet 2>/dev/null \
  && scripts/log_time.sh DELETE "artifact-registry/cloud-run-source-deploy"
scripts/delete_nat.sh
for vm in flights-loader faa-poller; do
  if gcloud compute instances describe "$vm" --zone="$ZONE" >/dev/null 2>&1; then
    gcloud compute instances delete "$vm" --zone="$ZONE" --quiet && scripts/log_time.sh DELETE "vm/$vm"
  fi
done

read -r -p "Also delete bucket $BUCKET and ALL data in it? [y/N] " ans
if [ "${ans:-N}" = "y" ]; then
  gcloud storage rm -r "$BUCKET" && scripts/log_time.sh DELETE "bucket/${BUCKET#gs://}"
fi
echo "remaining VMs:"; gcloud compute instances list
