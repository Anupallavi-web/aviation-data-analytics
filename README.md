# Aviation Data Analytics: Hadoop Ecosystem Approach to Predictive Analytics

## Run
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run streamlit_app.py  # open the local Streamlit URL shown in the terminal
pytest -q tests          # API/ML tests
```
First launch generates a **SYNTHETIC** 20,000-row dataset (data/flights.csv). The UI flags this. Upload real data
(columns listed in the Data Explorer) to replace it, then click *Train all models*.

The original FastAPI interface is also available with `python app.py` at
http://127.0.0.1:8000.

## Deploy on Streamlit Community Cloud
1. Sign in at https://share.streamlit.io/ with the GitHub account that owns this repository.
2. Choose **Create app**, select `Anupallavi-web/aviation-data-analytics` and branch `main`.
3. Set the app file path to `streamlit_app.py`, then deploy.
4. Streamlit Community Cloud will install dependencies from `requirements.txt` and provide a shareable `*.streamlit.app` URL.

## Run a real Hadoop job locally (free)
The Processing Pipeline page detects Hadoop in WSL on Windows and uses Hadoop Streaming's
real standalone local runner. This executes the Hadoop MapReduce engine, but does not use a
distributed cluster or HDFS. The public Streamlit Community Cloud app cannot reach Hadoop
installed on your computer, so its pipeline uses the clearly labeled local simulation.

In WSL Ubuntu, from the project directory, run:
```bash
bash hadoop/setup_wsl.sh
```
Then use `streamlit run streamlit_app.py` inside WSL, or run the Windows Streamlit app
after Hadoop is installed in WSL. The pipeline status shows which mode actually ran.

## What is real vs simulated
| Component | Status |
|---|---|
| ML (LogReg, RandomForest, XGBoost if installed), temporal split, leakage controls | Real, runs on your data |
| Forecasting, anomaly detection, dashboards | Real |
| MapReduce | Mapper/reducer are real Hadoop Streaming scripts, run via LOCAL PIPE = **simulation** |
| HDFS / Hive / Spark | Scripts in `hadoop/` (run_job.sh, hive/ddl.sql). **Not executed by the app**; need a cluster |
| SHAP, PostgreSQL, JWT auth, PDF reports, admin module | Not yet implemented |
| "Contributing factors" | Occlusion method, not SHAP |

Metrics are produced by `models/metrics.json` after training. Synthetic-data results say nothing about real aviation.
