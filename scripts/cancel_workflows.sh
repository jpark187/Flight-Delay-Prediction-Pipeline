#!/usr/bin/env bash
# cancel_workflows.sh - cancel every running Dataproc workflow and delete any leftover workflow
# clusters (flights-wf-*). Safe to run when nothing is running.
set -uo pipefail
cd "$(dirname "$0")/.."
source env.sh
ops=$(gcloud dataproc operations list --region="$REGION" --format=json | python3 -c "
import json, sys
for o in json.load(sys.stdin):
    if not o.get('done') and 'Workflow' in o.get('metadata', {}).get('@type', ''):
        print(o['name'].split('/')[-1])")
for op in $ops; do
  echo "cancelling workflow $op"
  gcloud dataproc operations cancel "$op" --region="$REGION" --quiet 2>&1 | grep -v "network connectivity" | tail -1
done
[ -z "$ops" ] && echo "no running workflows"
echo "waiting 60 s for Dataproc to start removing clusters..."; sleep 60
for c in $(gcloud dataproc clusters list --region="$REGION" \
            --format="value(clusterName,status.state)" | awk '$1 ~ /^flights-wf/ && $2 != "DELETING" {print $1}'); do
  echo "deleting cluster $c"
  gcloud dataproc clusters delete "$c" --region="$REGION" --quiet --async
done
echo "remaining clusters:"; gcloud dataproc clusters list --region="$REGION" --format="table(clusterName,status.state)"
