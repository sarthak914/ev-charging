# ChargeCast: forecasting EV charging congestion

A time-series analysis course project that asks one question:

> **Can we predict when EV charging stations will become congested?**

It uses real charging sessions from the Caltech Adaptive Charging Network (54 chargers in a
campus parking garage in Pasadena, California, 1 Sep 2018 to 30 Apr 2019), turns them into an
hourly series of **occupied chargers**, forecasts the next 24 hours, and flags **congested hours**
(80% or more of the 54 chargers in use, i.e. 44+ cars).

![ChargeCast website](docs/screenshot.png)

## Run it (no API key needed)

All the data is already in this repository as CSV files, so nothing has to be downloaded.
You only need **Python 3.12 or newer** ([python.org](https://www.python.org/downloads/); on Windows tick
"Add python.exe to PATH" when installing).

**Windows:** double-click `setup_and_run.bat`.

**macOS / Linux:**

```bash
bash setup_and_run.sh
```

The script creates a private Python environment in a `.venv` folder, installs the packages from
`requirements.txt`, starts the forecast API and opens the website at <http://127.0.0.1:8000>.
The first run takes about 10 to 15 minutes (package downloads, mostly PyTorch for the Phase 3 models);
later runs start in about 20 seconds.
To stop, close the "ChargeCast API" window (Windows) or press Ctrl+C (macOS / Linux).

Other useful addresses while it is running:

- <http://127.0.0.1:8000/docs>: try every API endpoint in the browser
- <http://127.0.0.1:8000/api/forecast?start=2019-04-17%2000:00>: a 24-hour forecast as JSON

### Run the notebooks (all the models)

The setup script also installs everything the notebooks need, including XGBoost, Prophet and
PyTorch for Phase 3 (about 1 GB, first run only). Then:

**Windows:** double-click `open_notebooks.bat`.

**macOS / Linux:** `.venv/bin/python -m jupyter lab`

Choose the "Python 3" kernel and run the notebooks in order (Phase 1, 2, 3). Each one reads the CSV
files in this folder, so no API key or download is needed.

### Optional: the Streamlit dashboard

`app.py` is an older Streamlit version of the dashboard. With the API running, start it with:

```powershell
.venv\Scripts\python -m streamlit run app.py
```

### Optional: settings and re-downloading the raw data

Everything works without a `.env` file. To change the host, port or data folder, or to download the
raw data again yourself, copy `.env.example` to `.env` and fill it in. Only `acn_download.ipynb`
needs an ACN-Data API key (free at <https://ev.caltech.edu/dataset>). Never commit your `.env` file;
`.gitignore` already keeps it out of git.

## Folder layout

| Path | What it is |
| --- | --- |
| `acn_download.ipynb` | Downloads the sessions from the ACN-Data API (needs your own key) and saves the CSV |
| `EV_Charging_Phase1_EDA.ipynb` | Phase 1: data quality, the hourly series, seasonality, the fee break, decomposition, ACF |
| `EV_Charging_Phase2_Models.ipynb` | Phase 2: stationarity tests and classical models (baselines, ARIMA/SARIMA, Holt-Winters, Profile + SARIMA) |
| `EV_Charging_Phase3_Models.ipynb` | Phase 3: XGBoost, Prophet, LSTM and an ensemble, compared with the classical models |
| `api.py` | FastAPI backend: loads the CSVs, fits the best model at start-up, serves JSON and the website |
| `web/` | The website (plain HTML, CSS and JavaScript) that gets all of its data from the API |
| `app.py` | Streamlit dashboard (optional) |
| `setup_and_run.bat`, `setup_and_run.sh` | One-click setup and start for Windows and for macOS / Linux |
| `open_notebooks.bat` | Opens JupyterLab with the project's `.venv` (Windows) |
| `start_demo.bat` | Starts the API with the Python already on your PATH (no `.venv`) |
| `requirements.txt`, `requirements-ml.txt` | Pinned package versions (website + notebooks, and the extra Phase 3 packages) |
| `acn_caltech_raw.json` | Raw API download (10,849 sessions) |
| `acn_caltech_sessions.csv` | Cleaned sessions, one row per charging session |
| `acn_hourly_timeseries.csv` | The hourly series: 5,801 hours with arrivals, occupied chargers, utilisation, congestion flag and calendar columns |
| `phase2_*.csv`, `phase3_*.csv` | Saved model results, test forecasts and the next-24-hour forecast used by the website |
| `.env.example` | Template for the optional settings file |

## Data

- **Source:** ACN-Data, Caltech site, 54 chargers, workplace charging.
- **Period:** 1 Sep 2018 to 30 Apr 2019 (California local time), 10,830 sessions, 263 registered users.
- **Target:** occupied chargers per hour (cars plugged in at any point during that hour).
- **Structural break:** charging was free until 1 Nov 2018 and then cost $0.12/kWh; usage roughly halved.
  The models are trained on the paid period only (Nov 2018 to Mar 2019) and tested on April 2019.

## Results (April 2019 test set, 24-hour-ahead forecasts)

| Model | MAE | RMSE |
| --- | --- | --- |
| **Profile + SARIMA(2,0,2)(1,0,1)24** (best) | **1.77** | **2.54** |
| Ensemble (best classical + best ML) | 1.85 | 2.72 |
| Hour-of-week average (baseline) | 1.91 | 2.60 |
| XGBoost (direct, depth 4, 150 trees) | 1.97 | 2.94 |
| LSTM (average of 3 networks) | 2.05 | 3.01 |
| Holt-Winters (s=168, damped trend) | 2.24 | 2.94 |
| Prophet | 2.36 | 2.93 |
| Seasonal naive, same hour last week (baseline) | 2.44 | 3.33 |

MAE and RMSE are in chargers. The hybrid model (an average weekday-hour profile plus SARIMA on what is
left over) beats the seasonal-naive baseline by 28% and the hour-of-week average by 7%. The machine-learning
models did not beat the simple hour-of-week average. The full tables, including precision and recall of
the high-demand flags, are in `phase2_model_comparison.csv` and `phase3_model_comparison.csv`.

Note: after the fee was introduced, the garage never reached the 80% congestion line, so the alerts on
the website also show a "high demand" level (50% of chargers) that the test month does reach.

## Reference

Lee, Z. J., Li, T., & Low, S. H. (2019). *ACN-Data: Analysis and Applications of an Open EV Charging
Dataset.* Proceedings of the Tenth ACM International Conference on Future Energy Systems (e-Energy '19).
