"""Leakage-safe training: temporal split, train-only preprocessing, real metrics only."""
import json, os
import joblib, numpy as np, pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, confusion_matrix, f1_score, precision_score,
                             recall_score, roc_auc_score)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
try:
    from xgboost import XGBClassifier
except Exception:
    XGBClassifier = None
CAT, NUM = ["airline", "origin", "dest"], ["sched_hour", "dow", "month", "weather_severity", "distance", "hist_rate"]

def prep(df):
    d = df.copy(); d["flight_date"] = pd.to_datetime(d.flight_date)
    d = d.sort_values("flight_date").reset_index(drop=True)
    d["dow"], d["month"] = d.flight_date.dt.dayofweek, d.flight_date.dt.month
    d["route"] = d.origin + "-" + d.dest
    d["delayed"] = (d.arr_delay >= 15).astype(int)
    return d

def models(pos_w):
    m = {"LogisticRegression": LogisticRegression(max_iter=1000, class_weight="balanced"),
         "RandomForest": RandomForestClassifier(200, min_samples_leaf=5, class_weight="balanced", n_jobs=-1, random_state=42)}
    if XGBClassifier: m["XGBoost"] = XGBClassifier(n_estimators=200, max_depth=4, learning_rate=0.08,
                        scale_pos_weight=pos_w, eval_metric="logloss", random_state=42)
    return m

def train_task(d, target, task):
    d = d.copy()
    # hist_rate: strictly past data for the route (shifted expanding mean) -> no leakage
    d["hist_rate"] = d.groupby("route")[target].transform(lambda s: s.shift().expanding().mean())
    n = len(d); i1, i2 = int(.7*n), int(.85*n); tr, va, te = d[:i1].copy(), d[i1:i2].copy(), d[i2:].copy()
    for s in (tr, va, te): s["hist_rate"] = s.hist_rate.fillna(tr[target].mean())
    pos_w = (1-tr[target].mean())/max(tr[target].mean(), 1e-6)
    pre = ColumnTransformer([("c", OneHotEncoder(handle_unknown="ignore"), CAT), ("n", StandardScaler(), NUM)])
    out, fitted = [], {}
    for name, clf in models(pos_w).items():
        p = Pipeline([("pre", pre), ("clf", clf)]).fit(tr[CAT+NUM], tr[target])
        pv = p.predict_proba(va[CAT+NUM])[:, 1]
        thr = max(np.linspace(.05, .95, 91), key=lambda t: f1_score(va[target], pv >= t, zero_division=0))
        pt = p.predict_proba(te[CAT+NUM])[:, 1]; yp = (pt >= thr).astype(int)
        out.append({"task": task, "algorithm": name, "threshold": round(float(thr), 2),
                    "val_auc": float(roc_auc_score(va[target], pv)),
                    "accuracy": accuracy_score(te[target], yp), "precision": precision_score(te[target], yp, zero_division=0),
                    "recall": recall_score(te[target], yp, zero_division=0), "f1": f1_score(te[target], yp, zero_division=0),
                    "roc_auc": float(roc_auc_score(te[target], pt)),
                    "confusion_matrix": confusion_matrix(te[target], yp).tolist(),
                    "train_range": [str(tr.flight_date.min().date()), str(tr.flight_date.max().date())],
                    "test_range": [str(te.flight_date.min().date()), str(te.flight_date.max().date())],
                    "n_train": len(tr), "n_test": len(te), "positive_rate_test": float(te[target].mean())})
        fitted[name] = (p, thr, pv)
    best = max(out, key=lambda r: r["val_auc"])["algorithm"]   # selected on VALIDATION, not test
    p, thr, pv = fitted[best]
    joblib.dump({"model": p, "threshold": thr, "algorithm": best,
                 "route_rate": tr.groupby("route")[target].mean().to_dict(), "base_rate": float(tr[target].mean()),
                 "route_dist": tr.groupby("route").distance.median().to_dict(),
                 "baseline": {**{c: tr[c].mode()[0] for c in CAT}, **{c: float(tr[c].median()) for c in NUM}},
                 "risk_cuts": [float(np.quantile(pv, .75)), float(np.quantile(pv, .95))]},
                f"models/{task}.joblib")
    for r in out: r["selected"] = r["algorithm"] == best
    return out

def train_all(df):
    d = prep(df); res = train_task(d[d.cancelled == 0], "delayed", "delay") + train_task(d, "cancelled", "cancellation")
    json.dump(res, open("models/metrics.json", "w"), indent=1); return res

def predict(task, inp):
    path = f"models/{task}.joblib"
    if not os.path.exists(path): raise FileNotFoundError("Model not trained yet. Run training first.")
    b = joblib.load(path); route = inp["origin"]+"-"+inp["dest"]
    if route not in b["route_dist"]: raise ValueError(f"Route {route} not seen in training data")
    row = {**{k: inp[k] for k in CAT}, "sched_hour": inp["sched_hour"], "dow": inp["day_of_week"], "month": inp["month"],
           "weather_severity": inp["weather_severity"], "distance": b["route_dist"][route],
           "hist_rate": b["route_rate"].get(route, b["base_rate"])}
    prob = lambda r: float(b["model"].predict_proba(pd.DataFrame([r])[CAT+NUM])[:, 1][0])
    p0 = prob(row); factors = []
    for k in CAT+NUM:   # occlusion: swap one feature for training baseline, measure probability change (NOT SHAP)
        alt = {**row, k: b["baseline"][k]}; factors.append({"feature": k, "value": row[k], "effect": round(p0-prob(alt), 4)})
    factors = sorted(factors, key=lambda f: -abs(f["effect"]))[:5]
    res = {"probability": round(p0, 4), "model": b["algorithm"], "threshold": round(float(b["threshold"]), 2), "factors": factors}
    if task == "delay":
        res["prediction"] = "Delayed" if p0 >= b["threshold"] else "On-time"
        res["category"] = "Low risk" if p0 < b["threshold"] else "Minor" if p0 < .6 else "Moderate" if p0 < .8 else "Severe"
    else:
        m, h = b["risk_cuts"]; res["risk"] = "High" if p0 >= h else "Medium" if p0 >= m else "Low"
        top = factors[0]["feature"]
        res["actions"] = {"weather_severity": ["Prepare weather contingency", "Notify passengers early"],
                          "sched_hour": ["Review early-morning crew/aircraft readiness"]}.get(top, ["Monitor route; keep standby aircraft/crew ready"])
        res["note"] = "Risk bands are the 75th/95th percentile of validation probabilities."
    return res
