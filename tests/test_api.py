"""Offline tests for the API (no network, no Atlas): python3 -m pytest tests/ -q
  1. scoring from model.json reproduces Spark's probabilities on the 200-flight sample
     (runs when results/scoring_sample/ exists: gcloud storage cp -r $BUCKET/curated/checks/scoring_sample results/)
  2. /predict works end to end against an in-memory MongoDB with weather stubbed
"""
import csv, glob, json, math, os, sys
import pytest
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "serving"))
os.environ["MONGO_TEST"] = "mongomock"
from features import score

MODEL_PATH = os.path.join(HERE, "..", "serving", "model.json")

@pytest.mark.skipif(not glob.glob(os.path.join(HERE, "..", "results", "scoring_sample", "*.csv"))
                    or not os.path.exists(MODEL_PATH), reason="needs model.json and results/scoring_sample")
def test_scoring_matches_spark():
    model = json.load(open(MODEL_PATH))
    rows = list(csv.DictReader(open(glob.glob(os.path.join(HERE, "..", "results", "scoring_sample", "*.csv"))[0])))
    worst = max(abs(score(model, [float(r[c]) for c in model["features"]])[0] - float(r["spark_p"])) for r in rows)
    assert worst < 1e-9, worst

def fake_model():
    hours, carriers = list(range(5, 24)), ["UA", "AA"]
    feats = (["h_early"] + [f"h_{h}" for h in hours] + [f"m_{m}" for m in range(1, 13)] + [f"dow_{w}" for w in range(1, 8)]
             + [f"c_{c}" for c in carriers] + ["log_distance", "crs_elapsed_min", "legs_c", "turn_c", "turn_known",
             "turn_short", "tail_ok", "route30_rate", "route365_rate", "orig30_rate", "orighr30_rate", "dest30_rate",
             "carr30_rate", "route30_logn", "route365_logn"] + [p + c for p in ("o_", "d_") for c in
             ["wx_missing", "vis", "ceil_low", "ceil_km", "wind", "gust", "precip", "precip_missing", "temp", "hot",
              "freezing_temp", "wx_thunder", "wx_snow", "wx_freezing", "wx_rain", "wx_showers", "wx_fog", "wx_mist_haze",
              "wx_heavy", "wx_light"]])
    coef = [0.5 if f in ("o_wx_snow", "h_18", "route30_rate") else 0.01 for f in feats]
    return {"features": feats, "mean": [0.0] * len(feats), "std": [1.0] * len(feats), "coefficients": coef,
            "intercept": -1.5, "carriers": carriers, "hours": hours, "trained_on": "test",
            "metrics": [{"split": "test", "auc_roc": 0.718}]}

@pytest.fixture()
def client(tmp_path, monkeypatch):
    import shutil, importlib
    real = os.path.exists(MODEL_PATH)
    if real:
        shutil.copy(MODEL_PATH, tmp_path / "model.json.bak")
    json.dump(fake_model(), open(MODEL_PATH, "w"))
    import app as appmod
    importlib.reload(appmod)
    d = appmod.db()
    for c in ("routes", "airports", "carriers", "airport_status"):
        d[c].drop()
    d.routes.insert_one({"_id": "ORD-SFO", "n30": 300, "late30": 90, "n365": 3600, "late365": 900,
                         "distance_mi": 1846.0, "crs_elapsed_min": 270.0, "as_of": "2025-12-31"})
    d.airports.insert_many([{"_id": "ORD", "dep_n30": 9000, "dep_late30": 2000, "arr_n30": 9000, "arr_late30": 1900,
                             "dep_by_hour30": [{"dep_hour": 18, "n": 600, "late": 200}], "as_of": "2025-12-31",
                             "name": "O'Hare", "tz": "America/Chicago", "yearly": [{"year": 2024, "n": 275505, "late_rate": 0.2369}]},
                            {"_id": "SFO", "dep_n30": 5000, "dep_late30": 900, "arr_n30": 5000, "arr_late30": 1000}])
    d.carriers.insert_one({"_id": "UA", "n30": 50000, "late30": 10000})
    d.airport_status.insert_one({"_id": "ORD", "events": [{"type": "ground_stop", "reason": "thunderstorms"}]})
    snow = {"temp_c": -3.0, "visibility_km": 2.0, "ceiling_m": 200.0, "wind_ms": 8.0, "gust_ms": None,
            "precip_mm": 1.0, "raw": "SN BR"}
    monkeypatch.setattr(appmod, "nws_weather", lambda iata: (snow if iata == "ORD" else None, "stub"))
    from fastapi.testclient import TestClient
    yield TestClient(appmod.app)
    os.remove(MODEL_PATH)
    if real:
        shutil.copy(tmp_path / "model.json.bak", MODEL_PATH)

def test_predict_end_to_end(client):
    import datetime as dt
    soon = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=2)).astimezone(__import__("zoneinfo").ZoneInfo("America/Chicago"))
    r = client.get("/predict", params={"carrier": "ua", "origin": "ORD", "dest": "SFO",
                                       "date": soon.strftime("%Y-%m-%d"), "dep": soon.strftime("%H:%M")})
    assert r.status_code == 200, r.text
    j = r.json()
    assert 0 < j["probability_late_15min"] < 1
    assert j["live_faa_status"]["origin"][0]["type"] == "ground_stop"
    assert j["route_history"]["flights_last_365d"] == 3600
    assert any(d["factor"] == "weather at origin" for d in j["drivers"])

def test_far_future_skips_weather(client):
    r = client.get("/predict", params={"carrier": "UA", "origin": "ORD", "dest": "SFO", "date": "2027-06-01", "dep": "08:00"})
    assert r.status_code == 200 and "weather not used" in str(r.json()["weather"]["origin"])

def test_bad_inputs(client):
    assert client.get("/predict", params={"carrier": "UA", "origin": "XXX9", "dest": "SFO", "date": "2027-06-01", "dep": "08:00"}).status_code == 404
    assert client.get("/predict", params={"carrier": "UA", "origin": "ORD", "dest": "SFO", "date": "June 1", "dep": "8am"}).status_code == 422

def test_nws_parsing(monkeypatch):
    """the NWS observation format -> weather inputs (units converted: km/h -> m/s, m -> km)"""
    import importlib, app as appmod
    payload = {"properties": {
        "timestamp": "2026-12-03T00:51:00+00:00", "textDescription": "Light Snow and Mist",
        "temperature": {"unitCode": "wmoUnit:degC", "value": -2.2},
        "windSpeed": {"unitCode": "wmoUnit:km_h-1", "value": 36.0},
        "windGust": {"unitCode": "wmoUnit:km_h-1", "value": None},
        "visibility": {"unitCode": "wmoUnit:m", "value": 2414.0},
        "precipitationLastHour": {"unitCode": "wmoUnit:mm", "value": 0.5},
        "presentWeather": [{"intensity": "light", "weather": "snow", "rawString": "-SN"}, {"weather": "fog_mist", "rawString": "BR"}],
        "cloudLayers": [{"base": {"unitCode": "wmoUnit:m", "value": 610}, "amount": "SCT"},
                        {"base": {"unitCode": "wmoUnit:m", "value": 240}, "amount": "OVC"}]}}
    class R:
        def raise_for_status(self): pass
        def json(self): return payload
    monkeypatch.setattr(appmod.requests, "get", lambda *a, **k: R())
    obs, status = appmod.nws_weather("ORD")
    assert status == "ok" and obs["station"] == "KORD"
    assert abs(obs["wind_ms"] - 10.0) < 1e-9 and abs(obs["visibility_km"] - 2.414) < 1e-9
    assert obs["ceiling_m"] == 240 and obs["gust_ms"] is None and obs["raw"] == "-SN BR"
    from features import weather_features
    w = weather_features(obs, "o_")
    assert w["o_wx_snow"] == 1 and w["o_wx_light"] == 1 and w["o_ceil_low"] == 1 and w["o_freezing_temp"] == 1
