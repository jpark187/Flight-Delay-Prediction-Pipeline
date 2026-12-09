#!/usr/bin/env bash
# check_live.sh - is everything a grader might touch up? (API, dashboard, MongoDB, FAA poller)
cd "$(dirname "$0")/.."; source env.sh
API=$(cat results/.api_url); DASH=$(cat results/.dashboard_url)
code() { curl -s -o /dev/null -w "%{http_code}" --max-time 60 "$1"; }
echo "API health:       $(code "$API/health")"
echo "API prediction:   $(code "$API/predict?carrier=UA&origin=ORD&dest=LGA&date=$(date -d '+7 days' +%F)&dep=18:00")"
echo "Dashboard:        $(code "$DASH")"
gcloud compute instances describe faa-poller --zone="$ZONE" --format="value(status)" 2>/dev/null | sed 's/^/FAA poller VM:    /'
python3 - << 'PY'
import os, datetime as dt
from pymongo import MongoClient
db = MongoClient(os.environ["MONGO_URI"], serverSelectionTimeoutMS=10000)["flights"]
s = db.faa_state.find_one({"_id": "active"}) or {}
print("MongoDB:          ok,", db.routes.estimated_document_count(), "routes;",
      db.airport_status.count_documents({}), "airports with live events; last FAA snapshot processed", s.get("last_ts"))
PY
