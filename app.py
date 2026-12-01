"""
EV Charging Congestion: an interactive story dashboard
=======================================================
Question: "Can we predict when EV charging stations will become congested?"
Data:     ACN-Data, Caltech parking garage (54 chargers), 1 Sep 2018 to 30 Apr 2019
          Lee, Z. J., Li, T., & Low, S. H. (2019). ACN-Data. ACM e-Energy '19.

How it fits together:
    api.py  (backend)  reads the CSV files, holds the model, answers requests with JSON
    app.py  (frontend) asks the API for data and draws the story + charts

Run it from this folder, in two terminals:
    python api.py                             (start the API first)
    python -m streamlit run app.py            (then the frontend)
Settings (API_URL) are read from the private .env file.

The app is split into six "chapters" that tell the project as a story:
    1. The question   2. The data   3. The fee shock
    4. The rhythm     5. The models 6. Tomorrow (next-24-hour forecast + alerts)
"""

import os
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
from dotenv import load_dotenv

# Where api.py is running: read from the .env file, with a default if it's missing
load_dotenv(Path(__file__).parent / ".env")
API = os.getenv("API_URL", "http://127.0.0.1:8000")

# ---------------------------------------------------------------------------
# 0. Constants (same values as the notebooks)
# ---------------------------------------------------------------------------
TOTAL_CHARGERS = 54
CONGESTION_LEVEL = 0.80 * TOTAL_CHARGERS    # 43.2 -> 44 or more cars = congested
HIGH_DEMAND_LEVEL = 0.50 * TOTAL_CHARGERS   # 27 cars = early-warning level
FEE_DATE = pd.Timestamp("2018-11-01")       # $0.12/kWh fee starts (structural break)
TRAIN_END = pd.Timestamp("2019-03-31 23:00")
TEST_START = pd.Timestamp("2019-04-01")
HORIZON = 24

# Project colours (same as the notebooks) + a red for congestion
BLUE, ORANGE, AQUA, GREY, RED = "#2a78d6", "#eb6834", "#1baf7a", "#8a8984", "#e34948"
LIME = "#7cf5b4"   # bright "charging" glow used for highlights

st.set_page_config(page_title="Will the chargers be full?", page_icon="⚡", layout="wide")


# ---------------------------------------------------------------------------
# 1. Look and feel: custom CSS so the app does not look like a default Streamlit page
# ---------------------------------------------------------------------------
st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;700&family=Inter:wght@400;500;600&display=swap');

html, body, [class*="css"], .stMarkdown, p, li {{ font-family: 'Inter', sans-serif; }}
h1, h2, h3, .hero-title, .chapter-title, .kpi-value {{ font-family: 'Space Grotesk', sans-serif !important; }}

/* Night-sky background with a faint electric glow in the corners */
.stApp {{
    background:
        radial-gradient(1200px 600px at 100% -10%, rgba(27,175,122,0.16), transparent 60%),
        radial-gradient(900px 500px at -10% 110%, rgba(42,120,214,0.16), transparent 60%),
        #070c16;
}}
.block-container {{ padding-top: 2rem; max-width: 1250px; }}
[data-testid="stSidebar"] {{ background: linear-gradient(180deg, #0b1424 0%, #070c16 100%);
                             border-right: 1px solid rgba(124,245,180,0.12); }}

/* Hero banner on the first chapter */
.hero {{
    position: relative; overflow: hidden; border-radius: 24px; padding: 48px 48px 40px;
    background: linear-gradient(135deg, rgba(27,175,122,0.20), rgba(42,120,214,0.14) 55%, rgba(7,12,22,0.6));
    border: 1px solid rgba(124,245,180,0.25);
}}
.hero-kicker {{ color: {LIME}; letter-spacing: .25em; text-transform: uppercase; font-size: .8rem; font-weight: 600; }}
.hero-title {{ font-size: 3.3rem; line-height: 1.05; font-weight: 700; margin: 12px 0 14px; color: #fff; }}
.hero-title span {{ background: linear-gradient(90deg, {LIME}, {AQUA} 40%, {BLUE}); -webkit-background-clip: text; color: transparent; }}
.hero-sub {{ color: #b9c6da; font-size: 1.1rem; max-width: 760px; }}
.hero-bolt {{ position: absolute; right: 48px; top: 36px; font-size: 7rem; opacity: .9;
              filter: drop-shadow(0 0 24px rgba(124,245,180,.6)); animation: pulse 2.4s ease-in-out infinite; }}
@keyframes pulse {{ 0%,100% {{ transform: scale(1); opacity:.85 }} 50% {{ transform: scale(1.06); opacity:1 }} }}

/* "Charging" bar that fills up, used in the hero */
.charge-track {{ margin-top: 28px; height: 10px; border-radius: 99px; background: rgba(255,255,255,.08); overflow: hidden; max-width: 560px; }}
.charge-fill {{ height: 100%; width: 87%; border-radius: 99px;
                background: linear-gradient(90deg, {AQUA}, {LIME}); box-shadow: 0 0 16px {LIME};
                animation: charge 3s ease-out; }}
@keyframes charge {{ from {{ width: 0% }} to {{ width: 87% }} }}

/* Chapter header: big faded number + title */
.chapter {{ display: flex; align-items: baseline; gap: 18px; margin: 6px 0 4px; }}
.chapter-num {{ font-family: 'Space Grotesk'; font-size: 3.6rem; font-weight: 700; color: transparent;
                -webkit-text-stroke: 1.5px rgba(124,245,180,.55); }}
.chapter-title {{ font-size: 2.2rem; font-weight: 700; color: #fff; }}
.chapter-lead {{ color: #a9b7cc; font-size: 1.05rem; margin-bottom: 18px; max-width: 900px; }}

/* KPI cards with a battery-style bar at the bottom */
.kpi {{ background: rgba(15,24,40,.75); border: 1px solid rgba(255,255,255,.07); border-radius: 18px;
        padding: 18px 20px 14px; height: 100%; backdrop-filter: blur(6px); }}
.kpi-label {{ color: #8fa0b8; font-size: .78rem; text-transform: uppercase; letter-spacing: .12em; }}
.kpi-value {{ font-size: clamp(1.3rem, 1.9vw, 2.1rem); white-space: nowrap; font-weight: 700; color: #fff; margin: 4px 0 2px; }}
.kpi-sub {{ color: #8fa0b8; font-size: .85rem; }}
.kpi-bar {{ margin-top: 12px; height: 6px; border-radius: 99px; background: rgba(255,255,255,.07); overflow: hidden; }}
.kpi-bar > div {{ height: 100%; border-radius: 99px; }}

/* Insight box ("Observation" in the notebooks) */
.insight {{ border-left: 3px solid {LIME}; background: rgba(27,175,122,.08); padding: 12px 16px;
            border-radius: 0 12px 12px 0; color: #d6e2f2; margin: 6px 0 22px; }}
.insight b {{ color: {LIME}; }}

/* Roadmap cards on the first chapter */
.road {{ background: rgba(15,24,40,.6); border: 1px solid rgba(255,255,255,.07); border-radius: 16px; padding: 16px; height: 100%; }}
.road-n {{ color: {LIME}; font-family: 'Space Grotesk'; font-weight: 700; }}
.road-t {{ color: #fff; font-weight: 600; margin: 2px 0 4px; }}
.road-d {{ color: #8fa0b8; font-size: .85rem; }}

/* 24 hourly "charger tiles" for the forecast */
.tiles {{ display: grid; grid-template-columns: repeat(12, 1fr); gap: 8px; margin: 8px 0 18px; }}
.tile {{ border-radius: 12px; padding: 8px 4px; text-align: center; border: 1px solid rgba(255,255,255,.08); }}
.tile .h {{ font-size: .72rem; color: #c9d4e5; }}
.tile .v {{ font-family: 'Space Grotesk'; font-size: 1.25rem; font-weight: 700; color: #fff; }}
.ok   {{ background: rgba(27,175,122,.16); }}
.warn {{ background: rgba(235,104,52,.25); border-color: rgba(235,104,52,.6); }}
.hot  {{ background: rgba(227,73,72,.35);  border-color: rgba(227,73,72,.9); box-shadow: 0 0 14px rgba(227,73,72,.5); }}

/* Alert banners */
.alert {{ border-radius: 14px; padding: 14px 18px; margin-bottom: 10px; font-size: 1rem; }}
.alert-red   {{ background: rgba(227,73,72,.15); border: 1px solid rgba(227,73,72,.6); }}
.alert-amber {{ background: rgba(235,104,52,.13); border: 1px solid rgba(235,104,52,.55); }}
.alert-green {{ background: rgba(27,175,122,.13); border: 1px solid rgba(27,175,122,.55); }}

.side-brand {{ font-family: 'Space Grotesk'; font-size: 1.35rem; font-weight: 700; color: #fff; }}
.side-brand span {{ color: {LIME}; }}
.foot {{ color: #6f7f96; font-size: .8rem; margin-top: 30px; }}
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# 2. Small HTML helpers (so each chapter's code stays short)
# ---------------------------------------------------------------------------
def chapter_header(number, title, lead):
    st.markdown(f"""<div class="chapter"><div class="chapter-num">{number:02d}</div>
                    <div class="chapter-title">{title}</div></div>
                    <div class="chapter-lead">{lead}</div>""", unsafe_allow_html=True)


def kpi(label, value, sub="", fill=None, color=AQUA):
    # fill = 0..1 draws a battery-style bar under the number
    bar = (f'<div class="kpi-bar"><div style="width:{fill*100:.0f}%;background:{color};'
           f'box-shadow:0 0 10px {color}"></div></div>') if fill is not None else ""
    return f'<div class="kpi"><div class="kpi-label">{label}</div><div class="kpi-value">{value}</div><div class="kpi-sub">{sub}</div>{bar}</div>'


def kpi_row(cards):
    for col, card in zip(st.columns(len(cards)), cards):
        col.markdown(card, unsafe_allow_html=True)


def insight(text):
    st.markdown(f'<div class="insight">{text}</div>', unsafe_allow_html=True)


def style(fig, height=420, title=None):
    # One place that gives every Plotly chart the same dark, clean look
    fig.update_layout(
        template="plotly_dark", height=height, title=title,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, sans-serif", color="#c9d4e5", size=13),
        title_font=dict(family="Space Grotesk, sans-serif", size=17, color="#ffffff"),
        title_y=0.98, title_yanchor="top",   # title at the very top, legend just under it
        margin=dict(l=10, r=10, t=95 if title else 40, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, bgcolor="rgba(0,0,0,0)"),
        hoverlabel=dict(bgcolor="#0f1828", font_family="Inter"),
    )
    fig.update_xaxes(gridcolor="rgba(255,255,255,0.06)", zeroline=False)
    fig.update_yaxes(gridcolor="rgba(255,255,255,0.06)", zeroline=False)
    return fig


def show(fig):
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


def threshold_lines(fig):
    # Draw the two alert levels used throughout the project
    fig.add_hline(y=CONGESTION_LEVEL, line=dict(color=RED, dash="dash", width=1.5),
                  annotation_text="Congestion · 80% (44 cars)", annotation_font_color=RED)
    fig.add_hline(y=HIGH_DEMAND_LEVEL, line=dict(color=ORANGE, dash="dot", width=1.5),
                  annotation_text="High demand · 50% (27 cars)", annotation_font_color=ORANGE)


# ---------------------------------------------------------------------------
# 3. Get data from the API (cached, so each request is made only once)
#    The model itself lives in api.py: Profile + SARIMA(2,0,2)(1,0,1)24
#      forecast = average for that (weekday, hour) slot      <- the "profile"
#               + SARIMA forecast of how far today is above/below that average
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False, ttl=60)   # remember answers for 60 s, so new result files show up
def get(endpoint, **params):
    # One helper for every API call: GET the URL and return the JSON answer
    response = requests.get(f"{API}/api{endpoint}", params=params, timeout=60)   # all data lives under /api
    response.raise_for_status()
    return response.json()


def get_optional(endpoint):
    # Same as get(), but returns None if the API says the file doesn't exist yet (HTTP 404)
    try:
        return get(endpoint)
    except requests.exceptions.HTTPError:
        return None


try:
    status = get("/")
except requests.exceptions.ConnectionError:
    st.error(f"The API is not running at {API}. Open a second terminal in this folder and run:  "
             "`python api.py`  then refresh this page.")
    st.stop()

# Hourly series -> DataFrame indexed by time
hourly = pd.DataFrame(get("/history"))
hourly["timestamp"] = pd.to_datetime(hourly["timestamp"])
hourly = hourly.set_index("timestamp")
hourly["period"] = np.where(hourly.index < FEE_DATE, "Free (Sep–Oct)", "Paid (Nov–Apr)")
occ = hourly["occupied_chargers"]

summary = get("/sessions/summary")    # numbers about the raw sessions (counts, missing values, ...)


def forecast_24h(origin):
    # Ask the API for the next 24 hours from `origin`
    fc = pd.DataFrame(get("/forecast", start=str(origin)))
    fc["timestamp"] = pd.to_datetime(fc["timestamp"])
    return fc.set_index("timestamp")


# ---------------------------------------------------------------------------
# 5. Sidebar: chapter navigation
# ---------------------------------------------------------------------------
CHAPTERS = ["01 · The question", "02 · The data", "03 · The fee shock",
            "04 · The rhythm", "05 · The models", "06 · Tomorrow"]

if "chapter" not in st.session_state:
    st.session_state.chapter = CHAPTERS[0]


def go_to(name):
    st.session_state.chapter = name


with st.sidebar:
    st.markdown('<div class="side-brand">⚡ Charge<span>Cast</span></div>'
                '<div style="color:#8fa0b8;font-size:.85rem;margin-bottom:18px">EV charging congestion forecasting · Caltech ACN</div>',
                unsafe_allow_html=True)
    st.radio("Chapters", CHAPTERS, key="chapter", label_visibility="collapsed")
    st.markdown("---")
    st.markdown(f"""<div style="font-size:.82rem;color:#8fa0b8;line-height:1.6">
        <b style="color:#fff">Site</b> · Caltech garage, Pasadena CA<br>
        <b style="color:#fff">Chargers</b> · {TOTAL_CHARGERS}<br>
        <b style="color:#fff">Period</b> · 1 Sep 2018 – 30 Apr 2019<br>
        <b style="color:{RED}">Congested</b> · ≥ 80% (44+ cars)<br>
        <b style="color:{ORANGE}">High demand</b> · ≥ 50% (27+ cars)</div>""", unsafe_allow_html=True)


def next_button(current):
    # "Continue the story" button at the bottom of every chapter except the last
    i = CHAPTERS.index(current)
    if i + 1 < len(CHAPTERS):
        st.markdown("<br>", unsafe_allow_html=True)
        st.button(f"Continue → {CHAPTERS[i + 1]}", on_click=go_to, args=(CHAPTERS[i + 1],), type="primary")


chapter = st.session_state.chapter

# ===========================================================================
# CHAPTER 1: THE QUESTION
# ===========================================================================
if chapter == CHAPTERS[0]:
    st.markdown(f"""
    <div class="hero">
      <div class="hero-bolt">⚡</div>
      <div class="hero-kicker">Time-series forecasting · ACN-Data</div>
      <div class="hero-title">Will the chargers<br><span>be full tomorrow?</span></div>
      <div class="hero-sub">Drivers arrive at a workplace garage with 54 EV chargers. When 44 or more are taken,
        late arrivals find nowhere to plug in. We use 8 months of real charging sessions to learn the garage's
        rhythm and forecast the next 24 hours, so congested hours can be flagged before they happen.</div>
      <div class="charge-track"><div class="charge-fill"></div></div>
    </div>""", unsafe_allow_html=True)
    st.markdown("<br>", unsafe_allow_html=True)

    congested = int(hourly["congested"].sum())
    kpi_row([
        kpi("Charging sessions", f"{summary['n_sessions']:,}", "1 Sep 2018 – 30 Apr 2019"),
        kpi("Hourly observations", f"{len(hourly):,}", "no missing hours"),
        kpi("Energy delivered", f"{summary['total_mwh']:,.0f} MWh", "to EV batteries"),
        kpi("Peak occupancy", f"{occ.max()} / {TOTAL_CHARGERS}", "chargers in use at once", occ.max() / TOTAL_CHARGERS, LIME),
        kpi("Congested hours", f"{congested}", f"{congested / len(hourly):.1%} of all hours", congested / len(hourly) * 5, RED),
    ])

    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("#### The story in six chapters")
    road = [("01", "The question", "Why congestion matters and how we define it."),
            ("02", "The data", "10,830 real sessions turned into an hourly series."),
            ("03", "The fee shock", "A $0.12/kWh fee halved demand overnight."),
            ("04", "The rhythm", "Daily and weekly cycles the models can learn."),
            ("05", "The models", "Nine forecasters vs a simple baseline."),
            ("06", "Tomorrow", "Next-24-hour forecast with congestion alerts.")]
    for col, (n, t, d) in zip(st.columns(6), road):
        col.markdown(f'<div class="road"><div class="road-n">{n}</div><div class="road-t">{t}</div><div class="road-d">{d}</div></div>',
                     unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)
    insight("<b>Definitions.</b> Target = <i>occupied chargers per hour</i> (cars plugged in at any point in that hour). "
            "Utilisation = occupied ÷ 54. An hour is <b>congested</b> when utilisation ≥ 80% (44+ cars). "
            "Because congestion almost vanished after the fee, we also use a <b>high-demand</b> early warning at 50% (27+ cars).")
    next_button(chapter)

# ===========================================================================
# CHAPTER 2: THE DATA
# ===========================================================================
elif chapter == CHAPTERS[1]:
    chapter_header(2, "The data", "Every row is one car plugging in. We turn those sessions into a clean hourly series: "
                                  "how many of the 54 chargers were in use, hour by hour.")

    kpi_row([
        kpi("Sessions", f"{summary['n_sessions']:,}", "after keeping the study period"),
        kpi("Registered users", f"{summary['n_users']:,}", "drivers who logged in"),
        kpi("Median time parked", f"{summary['median_hours_parked']:.1f} h", "plug-in to unplug"),
        kpi("Median energy", f"{summary['median_kwh']:.1f} kWh", "per session"),
    ])
    st.markdown("<br>", unsafe_allow_html=True)

    left, right = st.columns([3, 2])
    with left:
        st.markdown("##### A few raw sessions")
        sample = pd.DataFrame(summary["sample"])
        for col in ("connectionTime", "disconnectTime"):
            sample[col] = pd.to_datetime(sample[col]).dt.strftime("%Y-%m-%d %H:%M")
        st.dataframe(sample, hide_index=True, width="stretch")
    with right:
        missing = pd.Series(summary["missing_pct"]).sort_values()
        fig = go.Figure(go.Bar(x=missing.values, y=missing.index, orientation="h",
                               marker_color=[ORANGE if v > 0 else AQUA for v in missing.values],
                               text=[f"{v:.1f}%" for v in missing.values], textposition="outside"))
        fig.update_xaxes(range=[0, 60])
        show(style(fig, 340, "Missing values per column (%)"))
    insight("<b>Data quality.</b> userID is missing for 46% of sessions: these drivers simply didn't log in "
            "(an unclaimed session, not an error, and not needed for counting cars). doneChargingTime is missing for "
            "only 24 rows. No duplicates and no missing hours in the hourly series.")

    # Full hourly series, coloured by fee period, with a range slider to zoom
    fig = go.Figure()
    for name, color in [("Free (Sep–Oct)", AQUA), ("Paid (Nov–Apr)", BLUE)]:
        part = hourly[hourly["period"] == name]
        fig.add_trace(go.Scatter(x=part.index, y=part["occupied_chargers"], name=name, mode="lines",
                                 line=dict(color=color, width=1)))
    threshold_lines(fig)
    fig.update_xaxes(rangeslider=dict(visible=True, bgcolor="rgba(255,255,255,0.03)"))
    fig.update_yaxes(title="Occupied chargers", range=[0, TOTAL_CHARGERS + 2])
    show(style(fig, 470, "5,801 hours of the Caltech garage (drag the slider to zoom)"))
    insight("<b>How an hour is counted.</b> A car plugged in from 08:40 to 17:10 adds 1 to every hour from 08:00 to 17:00. "
            "The spikes are weekday daytimes, the flat valleys are nights and weekends, and the level drops sharply in November.")
    next_button(chapter)

# ===========================================================================
# CHAPTER 3: THE FEE SHOCK
# ===========================================================================
elif chapter == CHAPTERS[2]:
    chapter_header(3, "The fee shock", "On 1 November 2018 charging stopped being free and started costing $0.12 per kWh. "
                                       "Demand halved overnight, and so did congestion.")

    monthly = pd.Series(summary["monthly_sessions"])          # e.g. {"2018-09": 2315, ...}
    monthly.index = pd.PeriodIndex(monthly.index, freq="M")
    free_c = int(hourly.loc[hourly.index < FEE_DATE, "congested"].sum())
    paid_c = int(hourly.loc[hourly.index >= FEE_DATE, "congested"].sum())
    weekday = hourly[(hourly["is_weekend"] == 0) & (hourly["is_holiday"] == 0)]
    prof = weekday.groupby(["period", "hour"])["occupied_chargers"].mean().unstack(0)

    kpi_row([
        kpi("Sessions / month, free", f"{monthly[:'2018-10'].mean():,.0f}", "Sep–Oct 2018", 1.0, AQUA),
        kpi("Sessions / month, paid", f"{monthly['2018-11':].mean():,.0f}", "Nov 2018 – Apr 2019",
            monthly['2018-11':].mean() / monthly[:'2018-10'].mean(), BLUE),
        kpi("Weekday peak, free", f"{prof['Free (Sep–Oct)'].max():.0f} cars", "above the 44-car line",
            prof['Free (Sep–Oct)'].max() / TOTAL_CHARGERS, RED),
        kpi("Weekday peak, paid", f"{prof['Paid (Nov–Apr)'].max():.0f} cars", "never congested on average",
            prof['Paid (Nov–Apr)'].max() / TOTAL_CHARGERS, BLUE),
    ])
    st.markdown("<br>", unsafe_allow_html=True)

    left, right = st.columns(2)
    with left:
        labels = monthly.index.strftime("%b %y")
        colors = [AQUA if p < pd.Period("2018-11", "M") else BLUE for p in monthly.index]
        fig = go.Figure(go.Bar(x=labels, y=monthly.values, marker_color=colors,
                               text=[f"{v:,}" for v in monthly.values], textposition="outside"))
        fig.add_vline(x=1.5, line=dict(color=LIME, dash="dash"))
        fig.add_annotation(x=1.5, y=monthly.max() * 1.08, text="⚡ $0.12/kWh fee", showarrow=False,
                           font=dict(color=LIME), xanchor="left", xshift=6)
        fig.update_yaxes(title="Sessions", range=[0, monthly.max() * 1.18])
        show(style(fig, 420, "Charging sessions per month"))
    with right:
        fig = go.Figure()
        for name, color in [("Free (Sep–Oct)", AQUA), ("Paid (Nov–Apr)", BLUE)]:
            fig.add_trace(go.Scatter(x=prof.index, y=prof[name], name=name, mode="lines+markers",
                                     line=dict(color=color, width=3, shape="spline"), marker=dict(size=5)))
        threshold_lines(fig)
        fig.update_xaxes(title="Hour of day", dtick=2)
        fig.update_yaxes(title="Avg occupied chargers", range=[0, TOTAL_CHARGERS])
        show(style(fig, 420, "Average weekday, before vs after the fee"))

    fig = go.Figure(go.Bar(x=[free_c, paid_c], y=["Free (Sep–Oct)", "Paid (Nov–Apr)"], orientation="h",
                           marker_color=[RED, BLUE], text=[f"{free_c} hours", f"{paid_c} hours"], textposition="outside"))
    fig.update_xaxes(range=[0, free_c * 1.2], title="Congested hours (≥ 44 cars)")
    show(style(fig, 220, "Where did the congestion go?"))
    insight(f"<b>Structural break.</b> {free_c} of the {free_c + paid_c} congested hours happened in the 2 free months. "
            "Mixing both periods would teach a model a demand level that no longer exists, so the models are trained on the "
            "<b>paid period only</b> (Nov–Apr), and we add a 50% high-demand warning because 80% is now very rare.")
    next_button(chapter)

# ===========================================================================
# CHAPTER 4: THE RHYTHM
# ===========================================================================
elif chapter == CHAPTERS[3]:
    chapter_header(4, "The rhythm", "Demand is not random. It follows a strong daily cycle and a weekly cycle, "
                                    "and that repeating pattern is exactly what a forecaster can learn.")

    # Autocorrelation at the three key lags: how much the series "remembers"
    ac = {lag: occ.autocorr(lag) for lag in (1, 24, 168)}
    kpi_row([
        kpi("Lag 1 hour", f"{ac[1]:.2f}", "next hour ≈ this hour", ac[1], AQUA),
        kpi("Lag 24 hours", f"{ac[24]:.2f}", "same hour yesterday", ac[24], BLUE),
        kpi("Lag 168 hours", f"{ac[168]:.2f}", "same hour last week", ac[168], LIME),
    ])
    st.markdown("<br>", unsafe_allow_html=True)

    period_pick = st.segmented_control("Period", ["Paid (Nov–Apr)", "Free (Sep–Oct)", "All months"],
                                       default="Paid (Nov–Apr)", label_visibility="collapsed")
    data = hourly if period_pick in (None, "All months") else hourly[hourly["period"] == period_pick]

    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    heat = data.groupby(["day_name", "hour"])["occupied_chargers"].mean().unstack().reindex(days)
    fig = go.Figure(go.Heatmap(z=heat.values, x=heat.columns, y=[d[:3] for d in days], zmin=0, zmax=TOTAL_CHARGERS,
                               colorscale=[[0, "#0b1424"], [0.35, BLUE], [0.6, AQUA], [0.8, LIME], [1, RED]],
                               colorbar=dict(title="Cars"), hovertemplate="%{y} %{x}:00 → %{z:.1f} cars<extra></extra>"))
    fig.update_xaxes(title="Hour of day", dtick=1)
    fig.update_yaxes(autorange="reversed")
    show(style(fig, 360, f"When is the garage busy? Average occupied chargers · {period_pick or 'All months'}"))

    left, right = st.columns(2)
    with left:
        groups = {"Weekday": data[(data["is_weekend"] == 0) & (data["is_holiday"] == 0)],
                  "Weekend": data[data["is_weekend"] == 1],
                  "Holiday": data[data["is_holiday"] == 1]}
        fig = go.Figure()
        for (name, part), color in zip(groups.items(), [AQUA, BLUE, ORANGE]):
            if len(part):
                p = part.groupby("hour")["occupied_chargers"].mean()
                fig.add_trace(go.Scatter(x=p.index, y=p.values, name=name, line=dict(color=color, width=3, shape="spline")))
        fig.update_xaxes(title="Hour of day", dtick=3)
        fig.update_yaxes(title="Avg occupied chargers")
        show(style(fig, 380, "A day in the garage"))
    with right:
        by_dow = pd.Series(summary["avg_sessions_by_weekday"]).reindex(days)
        fig = go.Figure(go.Bar(x=[d[:3] for d in days], y=by_dow.values,
                               marker_color=[AQUA] * 5 + [BLUE] * 2, text=[f"{v:.0f}" for v in by_dow.values],
                               textposition="outside"))
        fig.update_yaxes(title="Avg sessions per day", range=[0, by_dow.max() * 1.2])
        show(style(fig, 380, "Sessions per day of the week (all months)"))

    insight("<b>Two cycles.</b> About 3–4 cars stay overnight; arrivals start around 8 am, occupancy peaks near 1 pm and "
            "drains after 5 pm. Weekends and public holidays (Thanksgiving, Christmas, New Year) look the same: quiet. "
            "The very high lag-168 autocorrelation is why <b>'same hour last week'</b> is our baseline to beat.")
    next_button(chapter)

# ===========================================================================
# CHAPTER 5: THE MODELS
# ===========================================================================
elif chapter == CHAPTERS[4]:
    chapter_header(5, "The models", "Train on Nov 2018 – Mar 2019, test on 4 unseen weeks of April 2019. Every morning at midnight "
                                    "each model forecasts the next 24 hours, using only the past. Is it better than just copying last week?")

    tables = get("/models")                                     # {"phase2": [...], "phase3": [...] if saved}
    comp2 = pd.DataFrame(tables["phase2"]).sort_values("MAE")
    preds = pd.DataFrame(get("/test-forecasts"))               # actual + every model's April forecasts
    preds["timestamp"] = pd.to_datetime(preds["timestamp"])
    preds = preds.set_index("timestamp")

    BASELINE = "Seasonal naive (168 h)"
    best = comp2.iloc[0]
    base = comp2.set_index("Model").loc[BASELINE]

    # Score every model on the 50% high-demand alert (precision / recall)
    def alert_scores(actual, fc, level=HIGH_DEMAND_LEVEL):
        a, f = actual >= level, fc >= level
        hits = (a & f).sum()
        p = hits / f.sum() if f.sum() else np.nan
        r = hits / a.sum() if a.sum() else np.nan
        return p, r, (2 * p * r / (p + r) if p + r else np.nan)

    best_p, best_r, best_f1 = alert_scores(preds["actual"], preds[best["Model"]])
    kpi_row([
        kpi("Best model", "Profile + SARIMA", best["Model"].replace("Profile + ", ""), 1, LIME),
        kpi("MAE", f"{best['MAE']:.2f} cars", f"baseline {base['MAE']:.2f} → {-best['MAE vs weekly naive']:.0f}% lower",
            best["MAE"] / base["MAE"], AQUA),
        kpi("RMSE", f"{best['RMSE']:.2f} cars", f"baseline {base['RMSE']:.2f}", best["RMSE"] / base["RMSE"], BLUE),
        kpi("High-demand alerts", f"F1 {best_f1:.2f}", f"precision {best_p:.0%} · recall {best_r:.0%}", best_f1, ORANGE),
    ])
    st.markdown("<br>", unsafe_allow_html=True)

    # Leaderboard: green = beats the baseline, grey = the baseline, red = worse
    board = comp2.sort_values("MAE", ascending=False)
    colors = [GREY if m == BASELINE else (AQUA if v < base["MAE"] else RED) for m, v in zip(board["Model"], board["MAE"])]
    fig = go.Figure(go.Bar(x=board["MAE"], y=board["Model"], orientation="h", marker_color=colors,
                           text=[f"{v:.2f}" for v in board["MAE"]], textposition="outside"))
    fig.add_vline(x=base["MAE"], line=dict(color=GREY, dash="dash"),
                  annotation_text="baseline: same hour last week", annotation_font_color="#c9d4e5")
    fig.update_xaxes(title="MAE: average error in cars (lower is better)", range=[0, board["MAE"].max() * 1.15])
    show(style(fig, 440, "Phase 2 leaderboard · 28 test days, 24-hour-ahead forecasts"))

    with st.expander("Full Phase 2 results table"):
        st.dataframe(comp2.round(2), hide_index=True, width="stretch")

    # Phase 3 models (XGBoost / Prophet / LSTM) appear automatically once their CSV exists
    if "phase3" in tables:
        comp3 = pd.DataFrame(tables["phase3"])
        st.markdown("##### Phase 3 · machine-learning models")
        if "MAE" in comp3.columns:
            both = pd.concat([comp2[["Model", "MAE"]].assign(Phase="Phase 2"),
                              comp3[["Model", "MAE"]].assign(Phase="Phase 3")]).drop_duplicates("Model")
            both = both.sort_values("MAE", ascending=False)
            fig = go.Figure(go.Bar(x=both["MAE"], y=both["Model"], orientation="h",
                                   marker_color=[LIME if ph == "Phase 3" else BLUE for ph in both["Phase"]],
                                   text=[f"{v:.2f}" for v in both["MAE"]], textposition="outside"))
            fig.add_vline(x=base["MAE"], line=dict(color=GREY, dash="dash"))
            fig.update_xaxes(title="MAE (cars)", range=[0, both["MAE"].max() * 1.15])
            show(style(fig, 520, "All models together · Phase 3 in green, Phase 2 in blue"))
        st.dataframe(comp3.round(3), hide_index=True, width="stretch")
        # (Phase 3 test forecasts, if saved, are already included by the API in /test-forecasts)

        # XGBoost feature importance: which inputs the model leans on most
        imp = get_optional("/phase3/feature_importance")
        if imp:
            imp = pd.DataFrame(imp)
            name_col = imp.columns[0]
            value_col = imp.select_dtypes("number").columns[0]   # first numeric column = importance
            imp = imp.sort_values(value_col).tail(15)
            fig = go.Figure(go.Bar(x=imp[value_col], y=imp[name_col].astype(str), orientation="h", marker_color=LIME))
            show(style(fig, 460, "XGBoost: the 15 most important features"))
    else:
        st.caption("Phase 3 models (XGBoost, Prophet, LSTM) will appear here automatically once phase3_model_comparison.csv is saved in this folder.")

    # Actual vs forecast, one test week at a time
    st.markdown("##### Actual vs forecast")
    model_cols = [c for c in preds.columns if c != "actual"]
    c1, c2 = st.columns([3, 1])
    picked = c1.multiselect("Models to draw", model_cols, default=[best["Model"], BASELINE])
    weeks = {f"Week {i + 1} · {d:%d %b}": d for i, d in enumerate(pd.date_range(TEST_START, periods=4, freq="7D"))}
    wk = weeks[c2.selectbox("Test week", list(weeks))]
    window = preds[wk: wk + pd.Timedelta("167h")]

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=window.index, y=window["actual"], name="Actual", line=dict(color="#ffffff", width=3)))
    palette = [LIME, ORANGE, BLUE, AQUA, "#b98cff", "#ffd166", GREY, RED, "#5ad1e6"]
    for i, m in enumerate(picked):
        fig.add_trace(go.Scatter(x=window.index, y=window[m], name=m,
                                 line=dict(color=palette[i % len(palette)], width=2, dash="dot" if m == BASELINE else "solid")))
    fig.add_hline(y=HIGH_DEMAND_LEVEL, line=dict(color=ORANGE, dash="dot", width=1))
    fig.update_yaxes(title="Occupied chargers")
    fig.update_layout(hovermode="x unified")
    show(style(fig, 460))

    insight(f"<b>Honest result.</b> Plain SARIMA on the raw series beats nothing but the 24-hour naive. The winner splits the job: "
            f"a weekday-hour <b>profile</b> captures the repeating shape and a <b>SARIMA</b> models what is left over. It cuts the "
            f"error of 'same hour last week' by {-best['MAE vs weekly naive']:.0f}% (MAE {best['MAE']:.2f} vs {base['MAE']:.2f} cars).")
    next_button(chapter)

# ===========================================================================
# CHAPTER 6: TOMORROW (next-24-hour forecast + alerts)
# ===========================================================================
elif chapter == CHAPTERS[5]:
    chapter_header(6, "Tomorrow", "Pick a starting hour and the best model forecasts the next 24 hours, "
                                  "then flags every hour that will be busy or congested.")

    last = occ.index[-1]   # last hour with data: 30 Apr 2019 16:00
    mode = st.segmented_control("Mode", ["Back-test a day in April (compare with reality)", "True future (after the last data point)"],
                                default="Back-test a day in April (compare with reality)", label_visibility="collapsed")
    if mode == "True future (after the last data point)":
        origin = last + pd.Timedelta("1h")
        st.caption(f"Data ends {last:%a %d %b %Y, %H:%M}. Forecasting {origin:%a %d %b %H:%M} → "
                   f"{origin + pd.Timedelta('23h'):%a %d %b %H:%M}. No actual values exist yet.")
    else:
        c1, c2 = st.columns(2)
        day = c1.date_input("Start day", pd.Timestamp("2019-04-17"), min_value=pd.Timestamp("2019-04-01"),
                            max_value=pd.Timestamp("2019-04-29"))
        hour = c2.slider("Start hour", 0, 23, 0, format="%d:00")
        origin = pd.Timestamp(day) + pd.Timedelta(hours=hour)

    fc = forecast_24h(origin)
    peak_time = fc["forecast"].idxmax()
    n_high = int((fc["forecast"] >= HIGH_DEMAND_LEVEL).sum())
    n_cong = int((fc["forecast"] >= CONGESTION_LEVEL).sum())
    n_possible = int((fc["upper_95"] >= HIGH_DEMAND_LEVEL).sum())

    # Alert banner: the "answer" a garage manager would read first
    if n_cong:
        st.markdown(f'<div class="alert alert-red">🔴 <b>Congestion alert:</b> {n_cong} hour(s) forecast at 44+ cars.</div>', unsafe_allow_html=True)
    if n_high:
        hrs = ", ".join(t.strftime("%H:%M") for t in fc.index[fc["forecast"] >= HIGH_DEMAND_LEVEL])
        st.markdown(f'<div class="alert alert-amber">🟠 <b>High-demand alert:</b> {n_high} hour(s) at 27+ cars ({hrs}). '
                    f'Suggest nudging drivers to arrive earlier or later.</div>', unsafe_allow_html=True)
    if not n_cong and not n_high:
        st.markdown('<div class="alert alert-green">🟢 <b>All clear:</b> no hour is forecast above the 50% high-demand level.</div>',
                    unsafe_allow_html=True)

    kpi_row([
        kpi("Forecast peak", f"{fc['forecast'].max():.0f} cars", f"at {peak_time:%a %H:%M}", fc["forecast"].max() / TOTAL_CHARGERS, LIME),
        kpi("Peak utilisation", f"{fc['forecast'].max() / TOTAL_CHARGERS:.0%}", "of 54 chargers",
            fc["forecast"].max() / TOTAL_CHARGERS, ORANGE if n_high else AQUA),
        kpi("High-demand hours", f"{n_high}", f"{n_possible} possible (upper 95% bound ≥ 27)", n_high / 24, ORANGE),
        kpi("Congested hours", f"{n_cong}", "forecast ≥ 44 cars", n_cong / 24, RED),
    ])
    st.markdown("<br>", unsafe_allow_html=True)

    # 24 tiles, one per hour, coloured by alert level
    tiles = ""
    for t, row in fc.iterrows():
        cls = "hot" if row["forecast"] >= CONGESTION_LEVEL else ("warn" if row["forecast"] >= HIGH_DEMAND_LEVEL else "ok")
        tiles += f'<div class="tile {cls}"><div class="h">{t:%a %H:%M}</div><div class="v">{row["forecast"]:.0f}</div></div>'
    st.markdown(f'<div class="tiles">{tiles}</div>', unsafe_allow_html=True)

    # Forecast chart with the 95% prediction interval
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=list(fc.index) + list(fc.index[::-1]),
                             y=list(fc["upper_95"]) + list(fc["lower_95"][::-1]),
                             fill="toself", fillcolor="rgba(124,245,180,0.12)", line=dict(width=0),
                             name="95% prediction interval", hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=fc.index, y=fc["forecast"], name="Forecast", mode="lines+markers",
                             line=dict(color=LIME, width=3), marker=dict(size=6)))
    if fc["actual"].notna().any():
        fig.add_trace(go.Scatter(x=fc.index, y=fc["actual"], name="Actual", mode="lines+markers",
                                 line=dict(color="#ffffff", width=2, dash="dot"), marker=dict(size=5, symbol="square")))
    threshold_lines(fig)
    fig.update_yaxes(title="Occupied chargers", range=[0, TOTAL_CHARGERS + 2])
    fig.update_xaxes(tickformat="%a %H:%M")
    fig.update_layout(hovermode="x unified")
    show(style(fig, 460, f"Next 24 hours from {origin:%a %d %b %Y, %H:%M}"))

    if fc["actual"].notna().all():
        err = (fc["actual"] - fc["forecast"]).abs()
        actual_high = fc["actual"] >= HIGH_DEMAND_LEVEL
        insight(f"<b>How did it do?</b> Average error on this day: <b>{err.mean():.1f} cars</b>. "
                f"Real high-demand hours: {int(actual_high.sum())}; caught by the forecast: "
                f"{int((actual_high & (fc['forecast'] >= HIGH_DEMAND_LEVEL)).sum())}.")

    with st.expander("Hour-by-hour table"):
        # The API already adds utilisation and an alert label to every hour
        st.dataframe(fc.round(2), width="stretch")

    p3_next = get_optional("/phase3/next24h")   # Phase 3's own next-24h forecast, if saved
    if p3_next:
        with st.expander("Phase 3 model · next-24-hour forecast (from phase3_next24h_forecast.csv)"):
            st.dataframe(pd.DataFrame(p3_next).round(2), hide_index=True, width="stretch")

    insight("<b>What it means.</b> After the fee the garage rarely reaches 80%, so the useful signal is the 50% high-demand "
            "warning around midday on weekdays. The shaded band shows the model's uncertainty: if its top edge crosses 27 cars, "
            "that hour is a <i>possible</i> high-demand hour worth watching.")

st.markdown('<div class="foot">Data: ACN-Data, Caltech (Lee, Li & Low, ACM e-Energy 2019) · Time-series course project</div>',
            unsafe_allow_html=True)
