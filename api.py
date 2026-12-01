"""
ChargeCast API: the backend of the EV charging congestion project
==================================================================
A small FastAPI server. It reads the saved CSV files, rebuilds the best Phase 2 model
(Profile + SARIMA) once at start-up, and answers web requests with JSON.
It also serves the story website in the web/ folder, which gets ALL its data from /api/...

Start it from this folder with:
    python api.py
(it uses API_HOST / API_PORT from the .env file, default 127.0.0.1:8000)
    http://127.0.0.1:8000/       the story website
    http://127.0.0.1:8000/docs   try every endpoint in the browser

Endpoints
    GET /api/health              health check + key settings
    GET /api/history             the hourly series (5,801 hours)
    GET /api/sessions/summary    numbers and tables about the raw charging sessions
    GET /api/models              model comparison tables (Phase 2, and Phase 3 if saved)
    GET /api/test-forecasts      every model's April test forecasts next to the actual values
    GET /api/forecast?start=...  next-24-hour forecast with a 95% interval
    GET /api/alerts?start=...    only the hours that are high-demand or congested
    GET /api/phase3/{name}       extra Phase 3 outputs: next24h, tuning, feature_importance
"""

import json
import os
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from dotenv import load_dotenv
from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pandas.tseries.holiday import USFederalHolidayCalendar
from statsmodels.tsa.statespace.sarimax import SARIMAX

warnings.filterwarnings("ignore")

# ---------------------------------------------------------------------------
# Constants (same as the notebooks)
# ---------------------------------------------------------------------------
TOTAL_CHARGERS = 54
CONGESTION_LEVEL = 0.80 * TOTAL_CHARGERS    # 43.2 -> 44+ cars
HIGH_DEMAND_LEVEL = 0.50 * TOTAL_CHARGERS   # 27 cars
FEE_DATE = pd.Timestamp("2018-11-01")       # $0.12/kWh fee starts
TRAIN_END = pd.Timestamp("2019-03-31 23:00")
HORIZON = 24

# Settings come from the .env file (private, not uploaded); the second value is the default
load_dotenv(Path(__file__).parent / ".env")
HERE = Path(__file__).parent / os.getenv("DATA_DIR", ".")    # folder with the CSV files
API_HOST = os.getenv("API_HOST", "127.0.0.1")
API_PORT = int(os.getenv("API_PORT", "8000"))

app = FastAPI(title="ChargeCast API", description="EV charging demand forecasting · Caltech ACN-Data")
api = APIRouter(prefix="/api")    # every data endpoint lives under /api/...  (the web page lives at /)


def to_json(df):
    # pandas -> plain JSON list. Going through to_json turns NaN into null (JSON has no NaN).
    return json.loads(df.to_json(orient="records", date_format="iso"))


# ---------------------------------------------------------------------------
# 1. Load the data once, when the server starts
# ---------------------------------------------------------------------------
hourly = pd.read_csv(HERE / "acn_hourly_timeseries.csv", parse_dates=["timestamp"], index_col="timestamp")
sessions = pd.read_csv(HERE / "acn_caltech_sessions.csv", parse_dates=["connectionTime", "disconnectTime"])
sessions = sessions[(sessions["connectionTime"] >= "2018-09-01") & (sessions["connectionTime"] < "2019-05-01")]
occ = hourly["occupied_chargers"]

# ---------------------------------------------------------------------------
# 2. Rebuild the best model: weekday-hour profile + SARIMA(2,0,2)(1,0,1)24 on what's left
# ---------------------------------------------------------------------------
HOLIDAYS = USFederalHolidayCalendar().holidays(start="2018-09-01", end="2019-12-31")


def day_type(index):
    # 0 = Monday ... 6 = Sunday; public holidays behave like Sundays
    return np.where(index.normalize().isin(HOLIDAYS), 6, index.dayofweek)


y = occ[FEE_DATE:].asfreq("h").astype(float)        # paid period only (after the fee break)
train = y[:TRAIN_END]                                # learn from Nov-Mar only, so April stays unseen
normal_days = train[~train.index.normalize().isin(HOLIDAYS)]
week_profile = normal_days.groupby([normal_days.index.dayofweek, normal_days.index.hour]).mean()


def profile_for(index):
    # Average occupancy for each timestamp's (day type, hour) slot
    return week_profile.reindex(list(zip(day_type(index), index.hour))).values


remainder = y - profile_for(y.index)                 # the part the profile can't explain
print("Fitting Profile + SARIMA model (about 10 seconds)...")
model = SARIMAX(remainder[:TRAIN_END], order=(2, 0, 2), seasonal_order=(1, 0, 1, 24)).fit(disp=False)
print("Model ready.")

LATEST_START = y.index[-1] + pd.Timedelta("1h")      # first hour with no data = the true future


def make_forecast(start):
    origin = pd.Timestamp(start).floor("h")
    if origin < pd.Timestamp("2019-04-01") or origin > LATEST_START:
        raise HTTPException(400, f"start must be between 2019-04-01 00:00 and {LATEST_START} (April = unseen test data)")
    idx = pd.date_range(origin, periods=HORIZON, freq="h")
    base = profile_for(idx)
    # Give the model only the history BEFORE the start hour, then forecast 24 hours ahead
    fc = model.apply(remainder[:origin - pd.Timedelta("1h")]).get_forecast(HORIZON)
    ci = fc.conf_int(alpha=0.05).values
    out = pd.DataFrame({
        "timestamp": idx,
        "forecast": np.clip(fc.predicted_mean.values + base, 0, TOTAL_CHARGERS),
        "lower_95": np.clip(ci[:, 0] + base, 0, TOTAL_CHARGERS),
        "upper_95": np.clip(ci[:, 1] + base, 0, TOTAL_CHARGERS),
        "actual": y.reindex(idx).values,             # null for hours we have no data for
    })
    out["utilisation"] = out["forecast"] / TOTAL_CHARGERS
    out["alert"] = np.select([out["forecast"] >= CONGESTION_LEVEL, out["forecast"] >= HIGH_DEMAND_LEVEL],
                             ["congested", "high demand"], "normal")
    out["possible_high_demand"] = out["upper_95"] >= HIGH_DEMAND_LEVEL
    return out


# ---------------------------------------------------------------------------
# 3. Endpoints
# ---------------------------------------------------------------------------
@api.get("/health")
def health():
    return {"status": "ok", "chargers": TOTAL_CHARGERS, "data_ends": str(y.index[-1]),
            "latest_forecast_start": str(LATEST_START),
            "congestion_level": CONGESTION_LEVEL, "high_demand_level": HIGH_DEMAND_LEVEL}


@api.get("/history")
def history():
    return to_json(hourly.reset_index())


@api.get("/sessions/summary")
def sessions_summary():
    hours_parked = (sessions["disconnectTime"] - sessions["connectionTime"]).dt.total_seconds() / 3600
    per_day = sessions.groupby(sessions["connectionTime"].dt.date).size()
    per_day.index = pd.to_datetime(per_day.index)
    return {
        "n_sessions": len(sessions),
        "n_users": int(sessions["userID"].nunique()),
        "median_hours_parked": round(float(hours_parked.median()), 2),
        "median_kwh": round(float(sessions["kWhDelivered"].median()), 2),
        "total_mwh": round(float(sessions["kWhDelivered"].sum() / 1000), 1),
        "missing_pct": (sessions.isna().mean() * 100).round(2).to_dict(),
        "monthly_sessions": {str(k): int(v) for k, v in sessions.groupby(sessions["connectionTime"].dt.to_period("M")).size().items()},
        "avg_sessions_by_weekday": per_day.groupby(per_day.index.day_name()).mean().round(1).to_dict(),
        "sample": to_json(sessions[["stationID", "connectionTime", "disconnectTime", "kWhDelivered"]].head(8)),
    }


@api.get("/models")
def models():
    result = {}
    for phase in ("phase2", "phase3"):
        path = HERE / f"{phase}_model_comparison.csv"
        if path.exists():
            table = pd.read_csv(path)
            result[phase] = to_json(table.rename(columns={table.columns[0]: "Model"}))   # 1st column = model names
    return result


@api.get("/test-forecasts")
def test_forecasts():
    table = pd.read_csv(HERE / "phase2_test_forecasts.csv", parse_dates=["timestamp"])
    p3 = HERE / "phase3_test_forecasts.csv"          # Phase 3 forecasts are added if they exist
    extra = pd.read_csv(p3) if p3.exists() else None
    if extra is not None and "timestamp" in extra.columns:
        extra["timestamp"] = pd.to_datetime(extra["timestamp"])
        extra = extra.drop(columns=["actual"], errors="ignore")
        table = table.merge(extra[["timestamp"] + [c for c in extra.columns if c not in table.columns]], on="timestamp", how="left")
    return to_json(table)


PHASE3_FILES = {"next24h": "phase3_next24h_forecast.csv",           # extra Phase 3 outputs,
                "tuning": "phase3_tuning_results.csv",              # served only if the file exists
                "feature_importance": "phase3_xgb_feature_importance.csv"}


@api.get("/phase3/{name}")
def phase3(name: str):
    if name not in PHASE3_FILES:
        raise HTTPException(404, f"Choose one of {list(PHASE3_FILES)}")
    path = HERE / PHASE3_FILES[name]
    if not path.exists():
        raise HTTPException(404, f"{path.name} has not been created yet")
    return to_json(pd.read_csv(path))


@api.get("/forecast")
def forecast(start: str = "2019-04-17 00:00"):
    return to_json(make_forecast(start))


@api.get("/alerts")
def alerts(start: str = "2019-04-17 00:00"):
    fc = make_forecast(start)
    flagged = fc[fc["alert"] != "normal"]
    return {"start": start, "high_demand_hours": int((fc["alert"] != "normal").sum()),
            "congested_hours": int((fc["alert"] == "congested").sum()), "hours": to_json(flagged)}


# ---------------------------------------------------------------------------
# 4. Plug the endpoints in, then serve the web page (web/index.html) at http://127.0.0.1:8000/
#    The page is plain HTML/CSS/JavaScript; it calls the /api endpoints above with fetch().
# ---------------------------------------------------------------------------
app.include_router(api)
app.mount("/", StaticFiles(directory=Path(__file__).parent / "web", html=True), name="web")


# `python api.py` starts the server on the host/port from .env
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=API_HOST, port=API_PORT)
