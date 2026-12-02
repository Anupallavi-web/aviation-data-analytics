import json
import os

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from hadoop import run_local
from machine_learning import analytics, data as D, train as T


st.set_page_config(page_title="Aviation Data Analytics", page_icon="✈️", layout="wide")
os.makedirs("models", exist_ok=True)


def load_data():
    if "flight_data" not in st.session_state:
        st.session_state.flight_data = D.load()
    return st.session_state.flight_data


def show_overview(df):
    st.title("Executive Overview")
    if df.is_synthetic.any():
        st.warning("Synthetic demo data is in use; these results are not real aviation records.")

    prepared = T.prep(df)
    operating = prepared[prepared.cancelled == 0]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Flights", f"{len(prepared):,}")
    c2.metric("On-time", f"{100 * (1 - operating.delayed.mean()):.1f}%")
    c3.metric("Cancelled", f"{100 * prepared.cancelled.mean():.2f}%")
    c4.metric("Average arrival delay", f"{operating.arr_delay.clip(lower=0).mean():.1f} min")

    monthly = prepared.assign(month=prepared.flight_date.dt.to_period("M").astype(str))
    monthly = monthly.groupby("month").agg(
        delay=("delayed", "mean"), cancellation=("cancelled", "mean")
    ).reset_index()
    routes = (
        operating.groupby("route").delayed.agg(["mean", "size"])
        .query("size > 30").nlargest(8, "mean").reset_index()
    )
    left, right = st.columns(2)
    with left:
        fig = px.line(monthly, x="month", y=["delay", "cancellation"],
                      title="Monthly delay and cancellation rates")
        st.plotly_chart(fig, width="stretch")
    with right:
        fig = px.bar(routes, x="route", y="mean", title="Most delayed routes",
                     labels={"mean": "Delay rate", "route": "Route"})
        st.plotly_chart(fig, width="stretch")


def show_data_explorer(df):
    st.title("Data Explorer")
    st.caption("Upload a CSV to validate and replace the active dataset.")
    st.info("Required columns: " + ", ".join(D.REQUIRED))
    uploaded = st.file_uploader("Upload flight data (CSV)", type=["csv"])
    if uploaded is not None and st.button("Validate and use uploaded data"):
        try:
            new_data, report = D.validate_clean(pd.read_csv(uploaded))
            new_data.to_csv(D.DATA, index=False)
            with open(D.META, "w", encoding="utf-8") as meta_file:
                json.dump({"name": uploaded.name,
                           "is_synthetic": bool(new_data.is_synthetic.any())}, meta_file)
            st.session_state.flight_data = new_data
            st.success("Dataset replaced. Retrain models to use it.")
            st.json(report)
            df = new_data
        except (ValueError, pd.errors.ParserError, UnicodeDecodeError) as exc:
            st.error(f"Could not validate this CSV: {exc}")

    airline = st.selectbox("Filter by airline", ["All"] + sorted(df.airline.unique().tolist()))
    preview = df if airline == "All" else df[df.airline == airline]
    st.dataframe(preview.head(100), width="stretch")
    st.download_button("Download processed CSV", df.to_csv(index=False).encode("utf-8"),
                       file_name="processed_flights.csv", mime="text/csv")


def show_airports(df):
    st.title("Airport Performance")
    prepared = T.prep(df)
    stats = prepared.groupby("origin").agg(
        flights=("airline", "size"), delay=("delayed", "mean"),
        cancellation=("cancelled", "mean"), passengers=("passengers", "sum")
    ).reset_index()
    stats["lat"] = stats.origin.map(lambda airport: D.AIRPORTS.get(airport, (None, None))[0])
    stats["lon"] = stats.origin.map(lambda airport: D.AIRPORTS.get(airport, (None, None))[1])
    known = stats.dropna(subset=["lat", "lon"])

    left, right = st.columns(2)
    with left:
        fig = px.scatter_geo(known, lat="lat", lon="lon", color="delay", size="flights",
                             hover_name="origin", scope="asia", title="Delay rate by airport",
                             color_continuous_scale="YlOrRd")
        fig.update_geos(center={"lat": 21, "lon": 80}, projection_scale=4)
        st.plotly_chart(fig, width="stretch")
    with right:
        heat = prepared.groupby(["origin", "sched_hour"]).delayed.mean().unstack().fillna(0)
        fig = px.imshow(heat, aspect="auto", color_continuous_scale="YlOrRd",
                        labels={"x": "Scheduled hour", "y": "Airport", "color": "Delay rate"},
                        title="Delay rate by airport and hour")
        st.plotly_chart(fig, width="stretch")
    st.dataframe(stats.drop(columns=["lat", "lon"]).round(3), width="stretch")


def show_forecast(df):
    st.title("Passenger Demand Forecast")
    result = analytics.forecast(df)
    history = pd.DataFrame(result["history"])
    forecast = pd.DataFrame(result["forecast"])
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=history.date, y=history.y, name="History"))
    fig.add_trace(go.Scatter(x=forecast.date, y=forecast.y, name="Forecast"))
    fig.add_trace(go.Scatter(x=forecast.date, y=forecast.hi, line={"width": 0},
                             showlegend=False, hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=forecast.date, y=forecast.lo, fill="tonexty",
                             line={"width": 0}, name="95% interval"))
    fig.update_layout(title="Daily passenger forecast", xaxis_title="Date",
                      yaxis_title="Passengers")
    st.plotly_chart(fig, width="stretch")
    st.caption(result["note"])
    st.subheader("Held-out forecast metrics")
    metrics = pd.DataFrame(result["metrics"]).T
    st.dataframe(metrics, width="stretch")
    st.subheader("Predicted peak days")
    st.dataframe(pd.DataFrame(list(result["peaks"].items()),
                              columns=["Date", "Passengers"]), width="stretch")


def show_models():
    st.title("Model Training and Evaluation")
    st.caption("Temporal 70/15/15 split; the best model is selected on validation AUC.")
    metrics_path = "models/metrics.json"
    if st.button("Train all models", type="primary"):
        with st.spinner("Training models; this may take a minute..."):
            try:
                results = T.train_all(load_data())
                st.session_state.model_metrics = results
            except Exception as exc:
                st.error(f"Model training failed: {exc}")

    results = st.session_state.get("model_metrics")
    if results is None and os.path.exists(metrics_path):
        with open(metrics_path, encoding="utf-8") as metrics_file:
            results = json.load(metrics_file)
    if results:
        st.dataframe(pd.DataFrame(results), width="stretch")
    else:
        st.info("No models trained yet.")


def show_prediction(df, task):
    title = "Flight Delay Prediction" if task == "delay" else "Cancellation Risk"
    st.title(title)
    airlines = sorted(df.airline.unique().tolist())
    airports = sorted(df.origin.unique().tolist())
    with st.form(f"{task}_form"):
        airline = st.selectbox("Airline", airlines)
        origin = st.selectbox("Origin", airports)
        destination = st.selectbox("Destination", airports,
                                   index=min(1, len(airports) - 1))
        sched_hour = st.number_input("Scheduled departure hour", 0, 23, 18)
        day_of_week = st.number_input("Day of week (0=Monday)", 0, 6, 4)
        month = st.number_input("Month", 1, 12, 7)
        weather = st.number_input("Weather severity (0–10)", 0.0, 10.0, 4.0, step=0.5)
        submitted = st.form_submit_button("Predict")

    if submitted:
        try:
            result = T.predict(task, {
                "airline": airline, "origin": origin, "dest": destination,
                "sched_hour": sched_hour, "day_of_week": day_of_week,
                "month": month, "weather_severity": weather
            })
            if task == "delay":
                st.subheader(f"{result['prediction']} — {result['category']}")
            else:
                st.subheader(f"{result['risk']} risk")
            st.metric("Probability", f"{100 * result['probability']:.1f}%")
            st.caption(f"Model: {result['model']} · Threshold: {result['threshold']}")
            st.dataframe(pd.DataFrame(result["factors"]), width="stretch")
            if result.get("actions"):
                st.subheader("Suggested actions")
                for action in result["actions"]:
                    st.write(f"- {action}")
                st.caption(result["note"])
            st.caption("Factors use occlusion, not SHAP values.")
        except (FileNotFoundError, ValueError) as exc:
            st.error(str(exc))


def show_pipeline():
    st.title("Processing Pipeline")
    st.info("Runs Hadoop Streaming with HDFS input/output and YARN through WSL after the single-node cluster is started. Without Hadoop, this page uses the local simulation; Streamlit Cloud cannot access your computer's WSL cluster.")
    if st.button("Run Hadoop MapReduce"):
        try:
            result = run_local.run(D.DATA)
            st.write(f"Mode: {result['mode']}")
            st.write(f"Hadoop binary found: {result['hadoop_binary_found']}")
            st.write(f"Runtime: {result['seconds']} seconds")
            st.write(f"Output groups: {result['output_groups']}")
            if result.get("hdfs_input_path"):
                st.write(f"HDFS input: `{result['hdfs_input_path']}`")
                st.write(f"HDFS output: `{result['hdfs_output_path']}`")
            if result["stderr"]:
                st.error(result["stderr"])
            st.dataframe(pd.DataFrame(result["sample"],
                                      columns=["Airline | Origin | Month", "Delayed, cancelled, flights"]),
                         width="stretch")
        except (OSError, RuntimeError, ValueError) as exc:
            st.error(f"Pipeline failed: {exc}")


def show_anomalies(df):
    st.title("Anomaly Detection")
    st.caption("Isolation Forest and robust z-scores flag unusual airport-days; these are not ground-truth labels.")
    st.dataframe(pd.DataFrame(analytics.anomalies(df)), width="stretch")


df = load_data()
pages = {
    "Executive Overview": lambda: show_overview(df),
    "Data Explorer": lambda: show_data_explorer(df),
    "Airport Performance": lambda: show_airports(df),
    "Demand Forecast": lambda: show_forecast(df),
    "Anomaly Detection": lambda: show_anomalies(df),
    "Model Training": show_models,
    "Delay Prediction": lambda: show_prediction(df, "delay"),
    "Cancellation Risk": lambda: show_prediction(df, "cancellation"),
    "Processing Pipeline": show_pipeline,
}
st.sidebar.title("Aviation Analytics")
page = st.sidebar.radio("Dashboard", list(pages))
pages[page]()
