import os, sys
sys.path.insert(0, os.getcwd())
from fastapi.testclient import TestClient
from backend.main import app
c = TestClient(app)
def test_overview(): assert c.get("/api/overview").json()["synthetic"] in (True, False)
def test_predict_before_train_or_after():
    r = c.post("/api/train"); assert r.status_code == 200 and len(r.json()) >= 4
    ok = c.post("/api/predict/delay", json=dict(airline="IndiGo", origin="DEL", dest="BOM", sched_hour=18, day_of_week=4, month=7, weather_severity=4))
    assert ok.status_code == 200 and 0 <= ok.json()["probability"] <= 1
def test_validation(): assert c.post("/api/predict/delay", json=dict(airline="X", origin="DEL", dest="BOM", sched_hour=99, day_of_week=1, month=1, weather_severity=1)).status_code == 422
def test_bad_upload(): assert c.post("/api/upload", files={"file": ("a.csv", b"a,b\n1,2")}).status_code == 422
def test_forecast_anoms(): assert c.get("/api/forecast").json()["metrics"]["model"]["MAE"] >= 0 and len(c.get("/api/anomalies").json()) > 0
def test_mapreduce(): assert c.post("/api/pipeline/run").json()["output_groups"] > 0
