/* =============================================================================
   ChargeCast: data + charts
   Every number on the page comes from the FastAPI backend (api.py):
     /api/history          hourly series, Sep 2018 to Apr 2019
     /api/sessions/summary sessions per month
     /api/models           model comparison tables (Phase 2 and Phase 3)
     /api/test-forecasts   every model's April forecasts next to the actual values
     /api/forecast?start=  next-24-hour forecast with a 95% range
   The charts are plain SVG built from text, so there is no chart library to learn.
   Sections: 1 helpers · 2 hero · 3 fee · 4 rhythm · 5 models · 6 forecast · 7 start
   ============================================================================= */

const TOTAL = 54;          // chargers in the garage
const FULL = 44;           // congested: 80% of 54 = 43.2, so 44 or more cars
const HIGH = 27;           // high demand: 50% of 54
const FEE_DATE = "2018-11-01";
const BLUE = "#2a78d6", ORANGE = "#eb6834", GREY = "#8a8984", LIGHT = "#c3cad2";
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;

/* ---------- 1. Helpers ---------- */
const $ = (sel) => document.querySelector(sel);
const getJSON = (path) => fetch(path).then((r) => { if (!r.ok) throw new Error(path); return r.json(); });
const clock = (h) => String(h).padStart(2, "0") + ":00";
const clamp = (n) => Math.min(Math.max(n, 0), TOTAL);   // a bay can turn over twice in an hour, so cap at 54
const fmtDay = (d) => d.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
const fmtTime = (d) => `${fmtDay(d)}, ${clock(d.getHours())}`;
const svg = (w, h, inner, label) => `<svg viewBox="0 0 ${w} ${h}" role="img" aria-label="${label}">${inner}</svg>`;
const path = (pts) => pts.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");

// One tooltip for the whole page: any SVG element with data-tip="..." shows its text on hover
const tip = $("#tip");
document.addEventListener("pointermove", (e) => {
  const target = e.target.closest?.("[data-tip]");
  if (!target) return (tip.hidden = true);
  tip.textContent = target.dataset.tip;
  tip.hidden = false;
  tip.style.left = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8) + "px";
  tip.style.top = e.clientY + 14 + "px";
});

// Charts animate once, the first time they scroll into view
const reveal = new IntersectionObserver((entries) => entries.forEach((en) => {
  if (en.isIntersecting) { en.target.classList.add("seen"); reveal.unobserve(en.target); }
}), { threshold: 0.3 });
function show(id, html) {
  const box = document.getElementById(id);
  box.innerHTML = html;
  box.querySelectorAll(".draw").forEach((p) => p.style.setProperty("--len", p.getTotalLength()));
  reveal.observe(box);
}

/* ---------- 2. Hero: two garages, an average weekday before and after the fee ---------- */
// A fixed shuffle of the 54 bays, so cars spread out instead of filling left to right
const fillOrder = [...Array(TOTAL).keys()].sort((a, b) => ((a * 29) % TOTAL) - ((b * 29) % TOTAL));

function garageSVG() {
  const W = 30, H = 52, AISLE = 34;          // bay width, bay depth, aisle between the two rows
  let s = "";
  for (let i = 0; i < TOTAL; i++) {
    const row = i < 27 ? 0 : 1, x = (i % 27) * W, y = row ? H + AISLE : 0;
    s += `<rect class="bay" x="${x}" y="${y}" width="${W}" height="${H}"/>
      <rect class="post" x="${x + W / 2 - 5}" y="${row ? y + H - 5 : y + 1}" width="10" height="4" rx="1"/>
      <g class="car" style="--from:${row ? -24 : 24}px">
        <rect x="${x + 5}" y="${y + 8}" width="${W - 10}" height="${H - 16}" rx="6"/>
        <rect class="glass" x="${x + 8}" y="${row ? y + 13 : y + H - 21}" width="${W - 16}" height="8" rx="2"/>
      </g>`;
  }
  return svg(27 * W, 2 * H + AISLE, s, "Top-down plan of the 54 charging bays");
}

function startHero(days) {
  // Average chargers in use for each hour of a normal weekday in a date range
  const avgDay = (from, to) => {
    const picked = Object.entries(days).filter(([d, h]) =>
      d >= from && d < to && h.length === 24 && ![0, 6].includes(new Date(d + "T12:00").getDay()));
    return [...Array(24).keys()].map((h) => Math.round(picked.reduce((s, [, v]) => s + v[h], 0) / picked.length));
  };
  const sides = [
    { el: $("#garage-free"), values: avgDay("2018-09-01", FEE_DATE) },
    { el: $("#garage-paid"), values: avgDay(FEE_DATE, "2019-05-01") },
  ];
  sides.forEach((s) => (s.el.querySelector(".garage").innerHTML = garageSVG()));

  function render(h) {
    $("#hero-clock").textContent = clock(h);
    sides.forEach(({ el, values }) => {
      const n = values[h], cars = el.querySelectorAll(".car");
      fillOrder.forEach((bay, k) => cars[bay].classList.toggle("on", k < n));
      el.classList.toggle("full", n >= FULL);
      el.querySelector(".count b").textContent = n;
    });
  }

  // Play the day on a loop (0.9 s per hour). The button pauses it; reduced motion starts paused at 13:00.
  let hour = reduceMotion ? 13 : 5, timer = null;
  const button = $("#hero-toggle");
  const play = () => { timer = setInterval(() => render((hour = (hour + 1) % 24)), 900); button.textContent = "Pause"; button.setAttribute("aria-pressed", "false"); };
  const pause = () => { clearInterval(timer); timer = null; button.textContent = "Play"; button.setAttribute("aria-pressed", "true"); };
  button.addEventListener("click", () => (timer ? pause() : play()));
  render(hour);
  reduceMotion ? pause() : play();
}

/* ---------- 3. The fee: sessions per month, then the congested hours ---------- */
function drawMonths(monthly) {
  const months = Object.entries(monthly);                       // [["2018-09", 2315], ...]
  const W = 1000, H = 300, top = 30, bw = 70, step = W / months.length;
  const y = (v) => H - (v / 2600) * (H - top);
  let s = "";
  months.forEach(([m, v], i) => {
    const x = i * step + (step - bw) / 2, paid = m >= "2018-11";
    const name = new Date(m + "-15").toLocaleDateString("en-US", { month: "short" });   // "Sep", not "Sept"
    s += `<rect class="grow" x="${x}" y="${y(v)}" width="${bw}" height="${H - y(v)}" rx="4" fill="${paid ? BLUE : GREY}"
            data-tip="${name}: ${v.toLocaleString()} sessions"/>
          <text class="label" x="${x + bw / 2}" y="${y(v) - 8}" text-anchor="middle">${v.toLocaleString()}</text>
          <text class="axis" x="${x + bw / 2}" y="${H + 22}" text-anchor="middle">${name}</text>`;
  });
  const feeX = 2 * step;                                         // between October and November
  s += `<line class="limit" x1="${feeX}" x2="${feeX}" y1="0" y2="${H}"/>
        <text class="label strong" x="${feeX - 10}" y="12" text-anchor="end">Free</text>
        <text class="label strong" x="${feeX + 10}" y="12">$0.12 per kWh from 1 Nov 2018</text>`;
  show("chart-months", svg(W, H + 30, s, "Charging sessions per month"));
}

function drawCongested(rows) {
  // Every congested hour as one small square, split at the fee date
  const hot = rows.filter((r) => r.congested);
  const groups = [hot.filter((r) => r.timestamp < FEE_DATE), hot.filter((r) => r.timestamp >= FEE_DATE)];
  const SIZE = 13, GAP = 3, COLS = 40;
  let s = "", height = 0;
  groups.forEach((g, gi) => {
    const x0 = gi ? COLS * (SIZE + GAP) + 80 : 0;
    s += `<text class="label strong" x="${x0}" y="14">${gi ? "After the fee" : "Before the fee"}: ${g.length} hours</text>`;
    g.forEach((r, i) => {
      const x = x0 + (i % COLS) * (SIZE + GAP), y = 30 + Math.floor(i / COLS) * (SIZE + GAP);
      height = Math.max(height, y + SIZE);
      s += `<rect class="cell" style="transition-delay:${i * 3}ms" x="${x}" y="${y}" width="${SIZE}" height="${SIZE}" rx="3"
              fill="${ORANGE}" data-tip="${fmtTime(new Date(r.timestamp))}\n${clamp(r.occupied_chargers)} of 54 in use"/>`;
    });
  });
  show("chart-congested", svg(1000, height + 4, s, "308 congested hours before the fee and 6 after"));
}

/* ---------- 4. The rhythm: weekday x hour heatmap after the fee ---------- */
function drawHeatmap(rows) {
  const sum = {}, count = {};
  rows.filter((r) => r.timestamp >= FEE_DATE && !r.is_holiday).forEach((r) => {
    const d = new Date(r.timestamp), key = `${(d.getDay() + 6) % 7}-${d.getHours()}`;   // 0 = Monday
    sum[key] = (sum[key] || 0) + clamp(r.occupied_chargers);
    count[key] = (count[key] || 0) + 1;
  });
  const avg = (day, h) => sum[`${day}-${h}`] / count[`${day}-${h}`];
  const max = Math.max(...Object.keys(sum).map((k) => sum[k] / count[k]));
  // One-hue scale: light blue for few cars, dark blue for many
  const shade = (v) => { const t = v / max, mix = (a, b) => Math.round(a + (b - a) * t);
    return `rgb(${mix(234, 22)},${mix(241, 82)},${mix(251, 160)})`; };

  const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], LEFT = 50, CW = 39, CH = 34;
  let s = "";
  DAYS.forEach((name, day) => {
    s += `<text class="axis" x="0" y="${day * (CH + 2) + 22}">${name}</text>`;
    for (let h = 0; h < 24; h++) {
      const v = avg(day, h);
      s += `<rect class="cell" x="${LEFT + h * (CW + 1)}" y="${day * (CH + 2)}" width="${CW}" height="${CH}" rx="3"
              fill="${shade(v)}" data-tip="${name} ${clock(h)}\n${v.toFixed(1)} chargers in use"/>`;
    }
  });
  [0, 6, 12, 18, 23].forEach((h) => (s += `<text class="axis" x="${LEFT + h * (CW + 1) + CW / 2}" y="${7 * (CH + 2) + 16}" text-anchor="middle">${clock(h)}</text>`));
  // Colour key under the chart
  const ky = 7 * (CH + 2) + 44;
  s += `<defs><linearGradient id="key"><stop offset="0" stop-color="${shade(0)}"/><stop offset="1" stop-color="${shade(max)}"/></linearGradient></defs>
        <text class="axis" x="${LEFT}" y="${ky + 11}">0</text>
        <rect x="${LEFT + 16}" y="${ky}" width="160" height="12" rx="3" fill="url(#key)"/>
        <text class="axis" x="${LEFT + 184}" y="${ky + 11}">${Math.round(max)} chargers in use</text>`;
  show("chart-heatmap", svg(LEFT + 24 * (CW + 1), ky + 16, s, "Average chargers in use by weekday and hour"));
}

/* ---------- 5. The models: error bars, then one forecast week ---------- */
// Short, plain names for the models we show (the full table is in the Phase 3 notebook)
const MODELS = [
  ["Profile + SARIMA(2, 0, 2)", "Profile + SARIMA", BLUE],
  ["Ensemble", "Ensemble (Profile + SARIMA and LSTM)", LIGHT],
  ["Hour-of-week average", "Hour-of-week average (baseline)", GREY],
  ["XGBoost", "XGBoost", LIGHT],
  ["LSTM", "LSTM", LIGHT],
  ["Holt-Winters", "Holt-Winters", LIGHT],
  ["Prophet", "Prophet", LIGHT],
  ["Seasonal naive (168 h)", "Same hour last week (baseline)", GREY],
];

function drawModels(models) {
  const table = models.phase3 || models.phase2;
  const rows = MODELS.map(([prefix, name, color]) => ({ name, color, mae: table.find((r) => r.Model.startsWith(prefix))?.MAE }))
                     .filter((r) => r.mae != null);
  const W = 1000, LEFT = 300, RH = 40, x = (v) => (v / 2.6) * (W - LEFT - 60);
  let s = "";
  rows.forEach((r, i) => {
    const y = i * RH, best = i === 0;
    s += `<text class="label ${best ? "strong" : ""}" x="${LEFT - 16}" y="${y + 21}" text-anchor="end">${r.name}</text>
          <rect class="grow-x" x="${LEFT}" y="${y + 6}" width="${x(r.mae)}" height="${RH - 14}" rx="4" fill="${r.color}"
                data-tip="${r.name}\nMAE ${r.mae.toFixed(2)} chargers"/>
          <text class="label ${best ? "strong" : ""}" x="${LEFT + x(r.mae) + 10}" y="${y + 21}">${r.mae.toFixed(2)}</text>`;
  });
  show("chart-models", svg(W, rows.length * RH, s, "Average error of each model, lower is better"));
}

// A line chart of chargers in use, shared by the week chart and the forecast chart
function lineChart({ times, series, band, W = 1000, H = 300, xLabels }) {
  const LEFT = 34, n = times.length;
  const x = (i) => LEFT + (i / (n - 1)) * (W - LEFT);
  const y = (v) => H - (v / TOTAL) * H;
  let s = "";
  [0, HIGH, FULL, TOTAL].forEach((v) => (s += `<text class="axis" x="0" y="${y(v) + 4}">${v}</text>`));
  s += `<line class="grid" x1="${LEFT}" x2="${W}" y1="${H}" y2="${H}"/>
        <line class="limit" x1="${LEFT}" x2="${W}" y1="${y(HIGH)}" y2="${y(HIGH)}"/>
        <line class="limit full" x1="${LEFT}" x2="${W}" y1="${y(FULL)}" y2="${y(FULL)}"/>
        <text class="axis" x="${LEFT + 6}" y="${y(HIGH) - 6}">High demand, 27</text>
        <text class="axis" x="${LEFT + 6}" y="${y(FULL) - 6}">Congested, 44</text>`;
  if (band) {   // the 95% range: upper edge left to right, then lower edge back again
    const upper = band.map((b, i) => [x(i), y(b[1])]), lower = band.map((b, i) => [x(i), y(b[0])]).reverse();
    s += `<path d="${path(upper.concat(lower))} Z" fill="rgba(42,120,214,.18)"/>`;
  }
  series.forEach(({ values, color, width }) => {
    const pts = values.map((v, i) => (v == null ? null : [x(i), y(clamp(v))])).filter(Boolean);
    if (pts.length > 1) s += `<path class="draw" d="${path(pts)}" fill="none" stroke="${color}" stroke-width="${width}" stroke-linejoin="round"/>`;
  });
  xLabels.forEach(([i, text]) => (s += `<text class="axis" x="${x(i)}" y="${H + 22}" text-anchor="middle">${text}</text>`));
  // Invisible column per hour: hovering it shows that hour's numbers
  times.forEach((t, i) => {
    const lines = [fmtTime(t), ...series.map((sr) => sr.values[i] == null ? null : `${sr.name}: ${clamp(sr.values[i]).toFixed(1)}`).filter(Boolean)];
    s += `<rect class="hit" x="${x(i) - (W - LEFT) / (n - 1) / 2}" y="0" width="${(W - LEFT) / (n - 1)}" height="${H}" data-tip="${lines.join("\n")}"/>`;
  });
  return { s, H };
}

function drawWeek(testRows) {
  const best = Object.keys(testRows[0]).find((k) => k.startsWith("Profile + SARIMA(2, 0, 2)"));
  const week = testRows.filter((r) => r.timestamp >= "2019-04-15" && r.timestamp < "2019-04-22");
  const times = week.map((r) => new Date(r.timestamp));
  const { s, H } = lineChart({
    times,
    series: [{ name: "Actual", values: week.map((r) => r.actual), color: "#1c2430", width: 2 },
             { name: "Forecast", values: week.map((r) => r[best]), color: BLUE, width: 2.5 }],
    xLabels: times.map((t, i) => [i, t]).filter(([, t]) => t.getHours() === 12).map(([i, t]) => [i, fmtDay(t)]),
  });
  show("chart-week", svg(1000, H + 30, s, "Actual and forecast chargers in use, 15 to 21 April 2019"));
}

/* ---------- 6. The forecast: next 24 hours with alerts ---------- */
// Slider 1 to 29 = that April day from 00:00; 30 = the first hour after the data ends (30 Apr 17:00)
const startFor = (day) => (day >= 30 ? "2019-04-30 17:00" : `2019-04-${String(day).padStart(2, "0")} 00:00`);
const sliderLabel = (day) => fmtTime(new Date(startFor(day).replace(" ", "T"))) + (day >= 30 ? ", after the data ends" : "");

async function drawForecast(day) {
  const box = $("#chart-forecast");
  box.classList.add("loading");
  try {
    const rows = await getJSON(`/api/forecast?start=${encodeURIComponent(startFor(day))}`);
    const times = rows.map((r) => new Date(r.timestamp));
    const { s, H } = lineChart({
      times,
      band: rows.map((r) => [r.lower_95, r.upper_95]),
      series: [{ name: "Forecast", values: rows.map((r) => r.forecast), color: BLUE, width: 3 },
               { name: "Actual", values: rows.map((r) => r.actual), color: "#1c2430", width: 2 }],
      xLabels: times.map((t, i) => [i, clock(t.getHours())]).filter((_, i) => i % 3 === 0),
    });
    // Alert strip under the chart: one cell per hour, blue = high demand (27+), orange = congested (44+)
    const STEP = (1000 - 34) / 23;   // same spacing as the hours on the chart, so each cell sits under its hour
    let strip = "";
    rows.forEach((r, i) => {
      const level = r.forecast >= FULL ? ["Congested", ORANGE] : r.forecast >= HIGH ? ["High demand", BLUE] : ["Normal", "#e4e8ec"];
      const cx = 34 + i * STEP, w = i === 0 || i === 23 ? STEP / 2 : STEP;   // half cells at the two ends
      strip += `<rect x="${i === 0 ? cx : cx - STEP / 2}" y="${H + 40}" width="${w - 2}" height="18" rx="3" fill="${level[1]}"
                  data-tip="${fmtTime(times[i])}\n${level[0]}, ${r.forecast.toFixed(1)} forecast"/>`;
    });
    box.innerHTML = svg(1000, H + 60, s + strip, "Forecast of chargers in use for the next 24 hours");
    box.querySelectorAll(".draw").forEach((p) => p.style.setProperty("--len", p.getTotalLength()));
    box.classList.add("seen");

    // The alert numbers in plain words
    const high = rows.filter((r) => r.forecast >= HIGH).length, congested = rows.filter((r) => r.forecast >= FULL).length;
    const peak = rows.reduce((a, b) => (b.forecast > a.forecast ? b : a));
    $("#alerts").innerHTML = `
      <div><b class="${congested ? "hot" : ""}">${congested}</b><span>congested hours (44 or more)</span></div>
      <div><b>${high}</b><span>high-demand hours (27 or more)</span></div>
      <div><b class="num">${clock(new Date(peak.timestamp).getHours())}</b><span>busiest hour, about ${Math.round(peak.forecast)} in use</span></div>`;
    const future = rows.every((r) => r.actual == null);
    $("#forecast-range").textContent = `${fmtTime(times[0])} to ${fmtTime(times[23])}. ` +
      (future ? "These hours are past the end of the data, so there is nothing to compare yet." : "The black line shows what really happened.");
  } catch (err) {
    $("#forecast-range").textContent = "Couldn't load the forecast. Check that api.py is running, then reload the page.";
  }
  box.classList.remove("loading");
}

/* ---------- 7. Start: fetch everything, then draw ---------- */
Promise.all([getJSON("/api/history"), getJSON("/api/sessions/summary"), getJSON("/api/models"), getJSON("/api/test-forecasts")])
  .then(([history, summary, models, testRows]) => {
    const days = {};   // { "2018-09-01": [24 hourly values], ... }
    history.forEach((r) => (days[r.timestamp.slice(0, 10)] ??= []).push(clamp(r.occupied_chargers)));
    startHero(days);
    drawMonths(summary.monthly_sessions);
    drawCongested(history);
    drawHeatmap(history);
    drawModels(models);
    drawWeek(testRows);
  })
  .catch(() => { $(".lead").textContent = "Couldn't load the data. Check that api.py is running, then reload the page."; });

const slider = $("#forecast-start");
slider.addEventListener("input", () => ($("#forecast-start-label").textContent = sliderLabel(+slider.value)));
slider.addEventListener("change", () => drawForecast(+slider.value));   // fetch only when the slider is released
$("#forecast-start-label").textContent = sliderLabel(+slider.value);
drawForecast(+slider.value);
