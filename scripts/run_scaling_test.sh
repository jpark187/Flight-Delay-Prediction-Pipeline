#!/usr/bin/env bash
# run_scaling_test.sh MIN_INSTANCES - one arm of the Stage 8 scaling measurement.
#   scripts/run_scaling_test.sh 0     # deploy min-instances 0, wait 20 min idle, load test
#   scripts/run_scaling_test.sh 2     # deploy min-instances 2, wait 20 min idle, load test
# Both arms get the same 20-minute idle period first: Cloud Run keeps an idle instance at most
# 15 minutes unless it is a minimum instance, so the min-0 arm starts from zero instances.
# Keep the Cloud Shell tab open during the wait. Afterwards: python3 scripts/scaling_summary.py
set -euo pipefail
cd "$(dirname "$0")/.."
MIN=${1:?usage: $0 MIN_INSTANCES}; IDLE_MIN=${IDLE_MIN:-20}
MIN_INSTANCES=$MIN scripts/deploy_api.sh
echo "== idle ${IDLE_MIN} min (until $(date -u -d "+${IDLE_MIN} min" +%H:%MZ)); keep this tab open"
for i in $(seq "$IDLE_MIN" -1 1); do printf "\r   %2d min left " "$i"; sleep 60; done; echo
python3 scripts/loadtest.py --label "min${MIN}"
