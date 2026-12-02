# Forecasting EV charging congestion (time-series analysis)

A time-series analysis course project that asks one question:

> **Can we predict when EV charging stations will become congested?**

It uses real charging sessions from the Caltech Adaptive Charging Network (54 chargers in a
campus parking garage in Pasadena, California, 1 Sep 2018 to 30 Apr 2019), turns them into an
hourly series of **occupied chargers**, forecasts the next 24 hours, and flags **congested hours**
(80% or more of the 54 chargers in use, i.e. 44+ cars). Everything, including all the charts,
lives in three Jupyter notebooks.

## Run it (no API key needed)

All the data is already in this repository as CSV files, so nothing has to be downloaded.
You only need **Python 3.12 or newer** ([python.org](https://www.python.org/downloads/); on Windows tick
"Add python.exe to PATH" when installing).

**Windows:** double-click `setup_and_run.bat`.

**macOS / Linux:**

```bash
bash setup_and_run.sh
```

The script creates a private Python environment in a `.venv` folder, installs every package from
`requirements.txt` and opens JupyterLab in your browser. The first run takes about 10 minutes
(package downloads, mostly PyTorch for the Phase 3 models); later runs open JupyterLab in a few seconds.

In JupyterLab, open the notebooks in order and choose **Run > Run All Cells**:

1. `EV_Charging_Phase1_EDA.ipynb`
2. `EV_Charging_Phase2_Models.ipynb`
3. `EV_Charging_Phase3_Models.ipynb` (the slowest: it trains XGBoost, Prophet and LSTM networks)

To stop, close the black setup window (Windows) or press Ctrl+C (macOS / Linux).

### Optional: re-downloading the raw data

Only `acn_download.ipynb` needs an ACN-Data API key (free at <https://ev.caltech.edu/dataset>).
Copy `.env.example` to `.env` and put your key after `ACN_API_KEY=`. Never commit your `.env` file;
`.gitignore` already keeps it out of git.

## Folder layout

| Path | What it is |
| --- | --- |
| `EV_Charging_Phase1_EDA.ipynb` | Phase 1: data quality, the hourly series, seasonality, the fee break, decomposition, ACF |
| `EV_Charging_Phase2_Models.ipynb` | Phase 2: stationarity tests and classical models (baselines, ARIMA/SARIMA, Holt-Winters, Profile + SARIMA) |
| `EV_Charging_Phase3_Models.ipynb` | Phase 3: XGBoost, Prophet, LSTM and an ensemble, compared with the classical models |
| `acn_download.ipynb` | Downloads the sessions from the ACN-Data API (needs your own key) and saves the CSV |
| `setup_and_run.bat`, `setup_and_run.sh` | One-click setup that opens JupyterLab (Windows, and macOS / Linux) |
| `requirements.txt` | Pinned package versions for all the notebooks |
| `acn_caltech_raw.json` | Raw API download (10,849 sessions) |
| `acn_caltech_sessions.csv` | Cleaned sessions, one row per charging session (input to Phase 1 and 2) |
| `acn_hourly_timeseries.csv` | The hourly series: 5,801 hours with arrivals, occupied chargers, utilisation, congestion flag and calendar columns |
| `phase2_*.csv`, `phase3_*.csv` | Model results and forecasts saved by the notebooks (Phase 3 reads the Phase 2 forecasts) |
| `.env.example` | Template for the optional settings file (API key) |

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

Note: after the fee was introduced, the garage never reached the 80% congestion line, so the notebooks
also flag a "high demand" level (50% of chargers) that the test month does reach.

## Reference

Lee, Z. J., Li, T., & Low, S. H. (2019). *ACN-Data: Analysis and Applications of an Open EV Charging
Dataset.* Proceedings of the Tenth ACM International Conference on Future Energy Systems (e-Energy '19).
