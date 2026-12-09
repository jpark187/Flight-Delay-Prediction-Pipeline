"""Dashboard smoke test: every tab renders without errors on small fake tables, an in-memory
MongoDB and a stubbed API.   python3 -m pytest tests/test_dashboard.py -q"""
import os, sys
import pandas as pd
import pytest

APP = os.path.join(os.path.dirname(__file__), "..", "dashboard", "app.py")

def write(root, group, name, df):
    d = root / group / name; d.mkdir(parents=True, exist_ok=True); df.to_csv(d / "part-0.csv", index=False)

@pytest.fixture()
def data(tmp_path, monkeypatch):
    eras = ["1987-1999", "2000-2009", "2010-2019", "2020-2025"]
    write(tmp_path, "eda", "yearly", pd.DataFrame({"year": range(1987, 2026), "flights": 6_000_000, "late_rate": .2, "cancel_rate": .015}))
    write(tmp_path, "eda", "era_hour", pd.DataFrame([{"era": e, "hour": h, "n": 1000, "late": .07 + h / 100} for e in eras for h in range(5, 24)]))
    write(tmp_path, "eda", "year_month", pd.DataFrame([{"year": y, "month": m, "n": 1, "late": .2, "cancelled": .01} for y in range(1987, 2026) for m in range(1, 13)]))
    write(tmp_path, "eda", "carrier_year", pd.DataFrame([{"carrier": c, "year": y, "n": 300_000, "late": .2, "cancelled": .01} for c in ("UA", "DL") for y in range(2015, 2026)]))
    write(tmp_path, "eda", "weather_bins_era", pd.DataFrame([{"era": e, "bin": b, "n": 10, "late": .2, "variable": v}
          for e in eras for v, k in (("visibility_km", 5), ("wind_speed_ms", 5), ("temp_c", 6), ("precip_mm", 3), ("ceiling_m", 5)) for b in range(k)]))
    write(tmp_path, "checks", "model_metrics", pd.DataFrame([{"model": m, "split": s, "auc_roc": .7, "auc_pr": .4, "brier": .15, "late_rate": .22, "mean_pred": .21}
          for m in ("baseline", "no_weather", "full") for s in ("valid", "test", "covid")]))
    write(tmp_path, "checks", "calibration", pd.DataFrame([{"model": "full", "split": "test", "decile": d, "n": 100, "mean_pred": d / 10 + .05, "actual": d / 10 + .05} for d in range(10)]))
    write(tmp_path, "checks", "segments", pd.DataFrame([{"model": m, "split": "test", "segment": s, "auc_roc": .65, "n": 1000, "late_rate": .6, "mean_pred": p}
          for s in ("origin_thunder", "origin_snow") for m, p in (("baseline", .25), ("no_weather", .3), ("full", .58))]))
    pd.DataFrame([{"driver": "Departure time", "low": "6 AM", "p_low": .08, "high": "7 PM", "p_high": .29, "change_pts": 21.0},
                  {"driver": "Heat at origin", "low": "20 °C", "p_low": .18, "high": "34 °C", "p_high": .17, "change_pts": -1.0}]
                 ).to_csv(tmp_path / "drivers.csv", index=False)
    monkeypatch.setenv("DASH_DATA", str(tmp_path)); monkeypatch.setenv("MONGO_TEST", "mongomock")
    monkeypatch.setenv("API_URL", "https://api.example")
    import mongomock
    sys._dash_mock = mongomock.MongoClient(); db = sys._dash_mock["flights"]
    db.airports.insert_one({"_id": "ORD", "lat": 41.97, "lon": -87.9, "name": "O'Hare"})
    db.airport_status.insert_one({"_id": "ORD", "as_of": "2026-12-02T05:00:00Z", "events": [{"type": "ground_stop", "reason": "thunderstorms", "start": "2026-12-02T04:30:00Z"}]})
    db.faa_events.insert_many([{"airport": "ORD", "type": "ground_stop", "start": "2026-11-10T01:00:00Z"}, {"airport": "SEA", "type": "ground_delay_program", "start": "2026-11-11T01:00:00Z"}])
    db.faa_snapshots.insert_many([{"ts": "2026-11-10T01:00:00Z", "active": 3}, {"ts": "2026-11-10T01:01:00Z", "active": 4}])
    class R:
        def raise_for_status(self): pass
        def json(self):
            return {"probability_late_15min": .31, "risk": "high", "route_history": {"late_rate_last_365d": .25, "flights_last_365d": 5000},
                    "live_faa_status": {"origin": [{"type": "ground_stop", "reason": "thunderstorms"}], "dest": []},
                    "drivers": [{"factor": "departure time", "effect": "raises risk"}]}
    import requests; monkeypatch.setattr(requests, "get", lambda *a, **k: R())
    yield
    del sys._dash_mock

def test_all_tabs_render(data):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception, at.exception
    assert len(at.tabs) == 6
    at.button[0].click().run()
    assert not at.exception, at.exception
    assert any("31%" in m.value for m in at.metric)
    assert any("ground stop" in w.value for w in at.warning)
