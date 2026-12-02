#!/usr/bin/env bash
# try_api.sh [CARRIER ORIGIN DEST [HOURS_FROM_NOW]] - ask the deployed API about a flight departing soon.
#   scripts/try_api.sh UA ORD SFO 2
set -euo pipefail
cd "$(dirname "$0")/.."
URL=$(cat results/.api_url)
CARRIER=${1:-UA}; ORIGIN=${2:-ORD}; DEST=${3:-SFO}; AHEAD=${4:-2}
read -r DATE DEP < <(python3 -c "
import datetime as dt, zoneinfo, airportsdata
tz = zoneinfo.ZoneInfo(airportsdata.load('IATA')['$ORIGIN']['tz'])
t = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=$AHEAD)).astimezone(tz)
print(t.strftime('%Y-%m-%d'), t.strftime('%H:%M'))")
echo "GET $URL/predict?carrier=$CARRIER&origin=$ORIGIN&dest=$DEST&date=$DATE&dep=$DEP"
curl -s "$URL/predict?carrier=$CARRIER&origin=$ORIGIN&dest=$DEST&date=$DATE&dep=$DEP" | python3 -m json.tool
