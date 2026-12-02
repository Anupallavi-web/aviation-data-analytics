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

## Run Hadoop with HDFS and YARN locally (free)
The app runs Hadoop Streaming with input and results stored in HDFS and MapReduce executed
by YARN in a single-machine pseudo-distributed Hadoop setup. This uses real HDFS and YARN,
but is not a multi-node cluster. The included sample data is synthetic and has 20,000 rows;
use an appropriate real aviation dataset for domain conclusions and a larger workload.

In WSL Ubuntu, from the project directory, install Hadoop once:
```bash
bash hadoop/setup_wsl.sh
```
Then configure and start the single-node HDFS/YARN services:
```bash
bash hadoop/start_pseudo_distributed.sh
```
Run that in a WSL terminal and leave the terminal open so WSL keeps its Hadoop
daemons running. Then launch the Windows dashboard from the project directory:
```powershell
.\.venv\Scripts\streamlit.exe run streamlit_app.py
```
Open **Processing Pipeline** and click **Run MapReduce**. The result shows the HDFS input
and output paths. Inspect the results from WSL with
`hdfs dfs -ls -R /aviation/runs` and stop the services when finished with:
```bash
yarn --daemon stop nodemanager
yarn --daemon stop resourcemanager
hdfs --daemon stop datanode
hdfs --daemon stop namenode
```

The public Streamlit Community Cloud app cannot access your computer's WSL services, so it
uses the local simulation fallback. Use the local dashboard for HDFS/YARN execution.

## What is real vs simulated
| Component | Status |
|---|---|
| ML (LogReg, RandomForest, XGBoost if installed), temporal split, leakage controls | Real, runs on your data |
| Forecasting, anomaly detection, dashboards | Real |
| MapReduce | Real Hadoop Streaming job submitted to YARN; output is stored in HDFS |
| HDFS / YARN | Real single-node pseudo-distributed setup via WSL; not a multi-node cluster |
| Hive / Spark | Not configured or executed by the app |
| SHAP, PostgreSQL, JWT auth, PDF reports, admin module | Not yet implemented |
| "Contributing factors" | Occlusion method, not SHAP |

Metrics are produced by `models/metrics.json` after training. Synthetic-data results say nothing about real aviation.
