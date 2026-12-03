"""Flight delay risk API (Cloud Run).

GET /predict?carrier=UA&origin=ORD&dest=SFO&date=2026-12-03&dep=18:30[&legs_before=2&turn_min=50]
    -> probability of arriving 15+ minutes late, what drives it, live FAA status, weather used
GET /airport/{code} -> live FAA status and late-rate history for one airport
GET /health

Data: model.json (baked into the image at deploy), MongoDB Atlas (route/airport/carrier documents
and live FAA status; connection string from Secret Manager via the MONGO_URI env var), and the
National Weather Service's latest observation at each airport.
"""
import datetime as dt, json, os, time
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo
import airportsdata, requests
from fastapi import FastAPI, HTTPException, Query
from features import history_features, weather_features, model_inputs, score

MODEL = json.load(open(os.path.join(os.path.dirname(__file__), "model.json")))
AIRPORTS = airportsdata.load("IATA")
NWS = "https://api.weather.gov/stations/{}/observations/latest"
UA = {"User-Agent": "flight-delay-pipeline (UChicago ADSP student project)", "Accept": "application/geo+json"}
WEATHER_HORIZON_H = 6          # beyond this, current weather says little about departure weather
_db = None
app = FastAPI(title="Flight delay risk", version="1.0")

# Instance identity, for the scaling test: each container gets an id at start-up and counts the
# requests it serves, so the load test can tell cold starts (request #1 on a new instance) apart.
import uuid
INSTANCE_ID, STARTED, _served = uuid.uuid4().hex[:8], time.time(), [0]

@app.middleware("http")
async def instance_headers(request, call_next):
    _served[0] += 1
    n = _served[0]
    response = await call_next(request)
    response.headers["X-Instance-Id"] = INSTANCE_ID
    response.headers["X-Instance-Request"] = str(n)
    response.headers["X-Instance-Age-S"] = f"{time.time() - STARTED:.1f}"
    return response

def db():
    global _db
    if _db is None:
        if os.environ.get("MONGO_TEST") == "mongomock":           # tests only
            import mongomock; _db = mongomock.MongoClient()[os.environ.get("MONGO_DB", "flights")]
        else:
            from pymongo import MongoClient
            _db = MongoClient(os.environ["MONGO_URI"], serverSelectionTimeoutMS=8000)[os.environ.get("MONGO_DB", "flights")]
    return _db

def _val(prop, factor=None):
    if not prop or prop.get("value") is None:
        return None
    v, unit = prop["value"], prop.get("unitCode", "")
    if factor is not None:
        return v * factor
    if unit.endswith("km_h-1"):
        return v / 3.6
    if unit.endswith(":m") and "precip" not in unit:
        return v
    return v

_wx_cache = {}                 # iata -> (fetched_at, (obs, status)); NWS observations update ~hourly
WX_TTL_S = 600

def cached_weather(iata):
    hit = _wx_cache.get(iata)
    if hit and time.time() - hit[0] < WX_TTL_S:
        return hit[1]
    result = nws_weather(iata)
    if result[0] is not None:                                   # don't cache failures
        _wx_cache[iata] = (time.time(), result)
    return result

def nws_weather(iata):
    """latest observation at the airport's station -> the fields weather_features() expects."""
    icao = (AIRPORTS.get(iata) or {}).get("icao")
    if not icao:
        return None, "no ICAO code"
    try:
        r = requests.get(NWS.format(icao), headers=UA, timeout=6)
        r.raise_for_status()
        p = r.json()["properties"]
    except Exception as e:                                      # weather is optional, never fatal
        return None, f"NWS unavailable ({type(e).__name__})"
    layers = [l for l in p.get("cloudLayers") or [] if l.get("amount") in ("BKN", "OVC", "VV")]
    ceil = min((l["base"]["value"] for l in layers if (l.get("base") or {}).get("value") is not None), default=None)
    precip = p.get("precipitationLastHour") or {}
    pv = precip.get("value")
    if pv is not None and precip.get("unitCode", "").endswith(":m"):
        pv *= 1000                                              # metres -> mm
    raw = " ".join(w.get("rawString", "") for w in p.get("presentWeather") or [] if w.get("rawString"))
    vis = _val(p.get("visibility"))
    obs = {"temp_c": _val(p.get("temperature")), "visibility_km": vis / 1000 if vis is not None else None,
           "ceiling_m": ceil, "wind_ms": _val(p.get("windSpeed")), "gust_ms": _val(p.get("windGust")),
           "precip_mm": pv, "raw": raw or None, "station": icao, "observed": p.get("timestamp"),
           "text": p.get("textDescription")}
    return obs, "ok"

def live_status(iata):
    d = db().airport_status.find_one({"_id": iata})
    return [{k: e.get(k) for k in ("type", "direction", "reason", "avg_min", "max_min", "trend", "end_time_text", "start")}
            for e in (d or {}).get("events", [])]

def band(p):
    return "low" if p < 0.15 else "moderate" if p < 0.30 else "high" if p < 0.50 else "very high"

@app.get("/health")
def health():
    return {"ok": True, "model_inputs": len(MODEL["features"]), "trained_on": MODEL["trained_on"]}

@app.get("/predict")
def predict(carrier: str, origin: str, dest: str,
            date: str = Query(..., description="scheduled departure date, YYYY-MM-DD (local)"),
            dep: str = Query(..., description="scheduled departure time, HH:MM (local)"),
            flight: str | None = None, legs_before: int | None = None, turn_min: float | None = None):
    t0 = time.time()
    carrier, origin, dest = carrier.upper(), origin.upper(), dest.upper()
    ap_o, ap_d = AIRPORTS.get(origin), AIRPORTS.get(dest)
    if not ap_o or not ap_d:
        raise HTTPException(404, "unknown airport code")
    try:
        local = dt.datetime.strptime(f"{date} {dep}", "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(ap_o["tz"]))
    except ValueError:
        raise HTTPException(422, "date must be YYYY-MM-DD and dep HH:MM")
    hours_ahead = (local - dt.datetime.now(dt.timezone.utc)).total_seconds() / 3600
    d = db()
    route = d.routes.find_one({"_id": f"{origin}-{dest}"})
    ao, ad, cd = d.airports.find_one({"_id": origin}), d.airports.find_one({"_id": dest}), d.carriers.find_one({"_id": carrier})

    use_wx = -1 <= hours_ahead <= WEATHER_HORIZON_H
    if use_wx:                                  # both airports at once; cached for 10 minutes
        with ThreadPoolExecutor(max_workers=2) as pool:
            (wo, so), (wd, sd) = pool.map(cached_weather, [origin, dest])
    else:
        wo, so = None, f"departure {hours_ahead:.0f} h away: weather not used"
        wd, sd = None, so
    assumed = []
    if legs_before is None:                     # not known without the aircraft's schedule
        legs_before = max(0, min(4, round((local.hour - 6) / 3.5))); assumed.append("legs_before")
    if turn_min is None and legs_before > 0:
        turn_min = 60.0; assumed.append("turn_min")
    distance = (route or {}).get("distance_mi") or 800.0
    duration = (route or {}).get("crs_elapsed_min") or 150.0
    vec = model_inputs(MODEL, carrier=carrier, dep_hour=local.hour, month=local.month, dow=local.isoweekday(),
                       distance_mi=distance, crs_elapsed_min=duration, legs_before=legs_before, turn_min=turn_min,
                       history=history_features(route, ao, ad, cd, local.hour),
                       origin_wx=weather_features(wo, "o_"), dest_wx=weather_features(wd, "d_"))
    p, groups = score(MODEL, vec)
    return {
        "flight": {"carrier": carrier, "flight": flight, "origin": origin, "dest": dest,
                   "scheduled_local": local.isoformat(), "hours_ahead": round(hours_ahead, 1)},
        "probability_late_15min": round(p, 4), "risk": band(p),
        "drivers": [{"factor": g, "effect": "raises risk" if v > 0 else "lowers risk", "log_odds": round(v, 3)}
                    for g, v in list(groups.items())[:4]],
        "route_history": {"flights_last_365d": (route or {}).get("n365", 0),
                          "late_rate_last_365d": round((route or {}).get("late365", 0) / route["n365"], 4) if route and route.get("n365") else None,
                          "data_through": (route or ao or {}).get("as_of")},
        "live_faa_status": {"origin": live_status(origin), "dest": live_status(dest),
                            "note": "shown as live context; not a model input"},
        "weather": {"origin": wo or so, "dest": wd or sd},
        "assumed_inputs": assumed,
        "model": {"auc_test_2025": next((m["auc_roc"] for m in MODEL.get("metrics", []) if m.get("split") == "test"), None)},
        "latency_ms": round((time.time() - t0) * 1000),
    }

@app.get("/airport/{code}")
def airport(code: str):
    code = code.upper()
    a = db().airports.find_one({"_id": code}, {"yearly": 1, "name": 1, "tz": 1, "dep_n30": 1, "dep_late30": 1, "as_of": 1})
    if not a:
        raise HTTPException(404, "unknown airport")
    return {"airport": code, "name": a.get("name"), "tz": a.get("tz"), "live_faa_status": live_status(code),
            "late_rate_last_30d": round(a["dep_late30"] / a["dep_n30"], 4) if a.get("dep_n30") else None,
            "yearly": a.get("yearly"), "data_through": a.get("as_of")}
