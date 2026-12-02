import io, json, os
import pandas as pd
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from hadoop import run_local
from machine_learning import analytics, data as D, train as T

app = FastAPI(title="Aviation Data Analytics")
app.mount("/frontend", StaticFiles(directory="frontend"), name="frontend")
S = {"df": None, "meta": {}}
def df():
    if S["df"] is None:
        S["df"] = D.load(); S["meta"] = json.load(open(D.META)) if os.path.exists(D.META) else {}
    return S["df"]

class Flight(BaseModel):
    airline: str; origin: str; dest: str
    sched_hour: int = Field(ge=0, le=23); day_of_week: int = Field(ge=0, le=6)
    month: int = Field(ge=1, le=12); weather_severity: float = Field(ge=0, le=10)

@app.get("/")
def index(): return FileResponse("frontend/index.html")

@app.get("/api/overview")
def overview():
    d = T.prep(df()); ok = d[d.cancelled == 0]
    mon = d.assign(m=d.flight_date.dt.to_period("M").astype(str)).groupby("m").agg(delay=("delayed", "mean"), cancel=("cancelled", "mean"), n=("airline", "size")).reset_index()
    rt = ok.groupby("route").delayed.agg(["mean", "size"]).query("size>30").nlargest(8, "mean").reset_index()
    return {"synthetic": bool(d.is_synthetic.any()), "flights": len(d), "ontime_pct": round(100*(1-ok.delayed.mean()), 1),
            "cancel_pct": round(100*d.cancelled.mean(), 2), "avg_delay": round(float(ok.arr_delay.clip(lower=0).mean()), 1),
            "monthly": mon.to_dict("list"), "top_routes": rt.round(3).to_dict("list")}

@app.get("/api/airports")
def airports():
    d = T.prep(df()); g = d.groupby("origin").agg(flights=("airline", "size"), delay=("delayed", "mean"), cancel=("cancelled", "mean"), pax=("passengers", "sum")).reset_index()
    g["lat"] = g.origin.map(lambda a: D.AIRPORTS.get(a, (None, None))[0]); g["lon"] = g.origin.map(lambda a: D.AIRPORTS.get(a, (None, None))[1])
    h = d.groupby(["origin", "sched_hour"]).delayed.mean().unstack().fillna(0)
    return {"table": g.round(3).to_dict("records"), "heat": {"z": h.round(3).values.tolist(), "x": h.columns.tolist(), "y": h.index.tolist()}}

@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    try: new, rep = D.validate_clean(pd.read_csv(io.BytesIO(await file.read())))
    except Exception as e: raise HTTPException(422, str(e))
    new.to_csv(D.DATA, index=False); json.dump({"name": file.filename, "is_synthetic": bool(new.is_synthetic.any())}, open(D.META, "w"))
    S["df"] = new; rep["note"] = "Dataset replaced. Retrain models."; return rep

@app.get("/api/preview")
def preview(n: int = 25, airline: str = ""):
    d = df(); d = d[d.airline == airline] if airline else d
    return {"columns": list(d.columns), "rows": json.loads(d.head(n).to_json(orient="values", date_format="iso")), "airlines": sorted(df().airline.unique().tolist())}

@app.get("/api/download")
def download(): return FileResponse(D.DATA, filename="processed_flights.csv")

@app.post("/api/pipeline/run")
def pipeline(): return run_local.run(D.DATA)

@app.post("/api/train")
def train(): return T.train_all(df())

@app.get("/api/models")
def models():
    return json.load(open("models/metrics.json")) if os.path.exists("models/metrics.json") else []

@app.post("/api/predict/{task}")
def predict(task: str, f: Flight):
    if task not in ("delay", "cancellation"): raise HTTPException(404, "unknown task")
    try: return T.predict(task, f.model_dump())
    except (FileNotFoundError, ValueError) as e: raise HTTPException(400, str(e))

@app.get("/api/forecast")
def forecast(): return analytics.forecast(df())

@app.get("/api/anomalies")
def anomalies(): return analytics.anomalies(df())

@app.get("/api/options")
def options():
    d = df(); return {"airlines": sorted(d.airline.unique().tolist()), "airports": sorted(d.origin.unique().tolist())}
