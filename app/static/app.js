const $ = (id) => document.getElementById(id);
const form = $("symptom-form");
const submitBtn = $("submit-btn");
const PATIENT_ID_RE = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/;
const MAX_DESCRIPTION = 200;
const DEFAULT_CHART_EMPTY = "No entries in the last 30 days, so there is nothing to chart yet.";
let chart;
let loadToken = 0;

const fmt = (iso) => new Date(iso).toLocaleString("en-US", {
  month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit" });
const patient = () => $("patient-id").value.trim();

function say(el, text, kind = "") {
  el.textContent = text;
  el.className = kind ? `status ${kind}` : "status";
}

function patientError(id) {
  if (!id) return "Enter a patient ID to see history.";
  if (!PATIENT_ID_RE.test(id)) {
    return "Patient ID must be 1-64 characters using letters, numbers, dots, underscores or hyphens.";
  }
  return "";
}

function descriptionError(description) {
  if (!description) return "Describe the symptom before saving.";
  if (description.length > MAX_DESCRIPTION) {
    return `Keep the description to ${MAX_DESCRIPTION} characters or fewer.`;
  }
  return "";
}

// One fetch wrapper covers the three failure modes: network, non-2xx, malformed body.
async function api(path, options) {
  let res;
  try { res = await fetch(path, options); }
  catch { throw new Error("Can't reach the server. Check that it is running, then try again."); }
  let data;
  try { data = await res.json(); }
  catch { throw new Error("The server sent a response we couldn't read. Please try again."); }
  if (!res.ok) throw new Error(data.message || `The server had a problem (error ${res.status}). Please try again.`);
  return data;
}

function severityBand(severity) {
  if (severity <= 3) return "low";
  if (severity <= 7) return "mid";
  return "high";
}

function renderRows(logs) {
  const body = $("rows");
  body.replaceChildren(...logs.map((log) => {
    const tr = document.createElement("tr");

    const when = document.createElement("td");
    when.textContent = fmt(log.timestamp);
    when.title = `${log.timestamp} (UTC)`;

    const symptom = document.createElement("td");
    symptom.textContent = log.symptom_description;

    const sev = document.createElement("td");
    const pill = document.createElement("span");
    pill.className = `pill ${severityBand(log.severity)}`;
    pill.textContent = `${log.severity} / 10`;
    sev.append(pill);

    tr.append(when, symptom, sev);
    return tr;
  }));

  const empty = $("empty");
  empty.textContent = "No entries yet. Log your first symptom on the left.";
  empty.hidden = logs.length > 0;

  const wrap = $("table-wrap");
  wrap.scrollTop = wrap.scrollHeight; // newest at the bottom
}

function renderStats(stats) {
  const container = $("stats");
  if (stats.total_logs === 0) {
    const message = document.createElement("p");
    message.className = "empty";
    message.textContent = "No entries yet, so there is nothing to summarise.";
    container.replaceChildren(message);
    return;
  }

  const tiles = [
    [stats.total_logs, "entries logged"],
    [stats.average_severity, "average severity"],
    [stats.max_severity, "highest severity"],
    [stats.top_symptoms.map((t) => `${t.symptom} (${t.count})`).join(", "), "most frequent symptoms"],
  ];
  container.replaceChildren(...tiles.map(([value, label]) => {
    const tile = document.createElement("div");
    tile.className = "stat";
    const strong = document.createElement("b");
    strong.textContent = value;
    const caption = document.createElement("span");
    caption.textContent = label;
    tile.append(strong, caption);
    return tile;
  }));
}

function disposeChart() {
  if (chart) { chart.dispose(); chart = undefined; }
}

function renderChart(trends) {
  const empty = trends.points.length === 0;
  $("chart").hidden = empty;
  $("chart-empty").hidden = !empty;
  if (empty) {
    disposeChart();
    $("chart-empty").textContent = DEFAULT_CHART_EMPTY;
    return;
  }

  if (!window.echarts) {
    disposeChart();
    $("chart").hidden = true;
    $("chart-empty").textContent = "The chart library did not load, so the trend cannot be drawn.";
    $("chart-empty").hidden = false;
    return;
  }

  chart = chart || echarts.init($("chart"));
  chart.setOption({
    grid: { left: 44, right: 20, top: 24, bottom: 44 },
    tooltip: { trigger: "axis" },
    xAxis: { type: "category", data: trends.points.map((p) => p.date) },
    yAxis: { type: "value", min: 0, max: 10, name: "avg severity" },
    series: [{
      type: "line",
      name: "Average severity",
      data: trends.points.map((p) => p.average_severity),
      symbolSize: 10,
      lineStyle: { width: 3, color: "#1f3bff" },
      itemStyle: { color: "#1f3bff", borderColor: "#15161a", borderWidth: 2 },
    }],
  }, true);
  chart.resize();
}

function clearViews(errorText) {
  renderRows([]);
  renderStats({ total_logs: 0 });
  disposeChart();
  $("chart").hidden = true;
  $("chart-empty").textContent = errorText ? "The trend could not be loaded." : DEFAULT_CHART_EMPTY;
  $("chart-empty").hidden = false;
  if (errorText) {
    $("empty").textContent = errorText;
    $("empty").hidden = false;
  }
  $("print-head").textContent = "";
}

async function load() {
  const id = patient();
  const problem = patientError(id);
  if (problem) {
    say($("history-status"), problem, "error");
    clearViews("History could not be loaded.");
    return;
  }

  // Ignore responses from an older patient request that finishes late.
  const token = ++loadToken;
  $("table-wrap").setAttribute("aria-busy", "true");
  say($("history-status"), "Loading history...");

  try {
    const [logs, stats, trends] = await Promise.all([
      api(`/api/patients/${encodeURIComponent(id)}/symptoms`),
      api(`/api/patients/${encodeURIComponent(id)}/summary`),
      api(`/api/patients/${encodeURIComponent(id)}/trends?days=30`),
    ]);
    if (token !== loadToken) return;

    renderRows(logs);
    renderStats(stats);
    renderChart(trends);
    say($("history-status"), "");
    $("print-head").textContent = `HealthTrack summary for ${id}, printed ${fmt(new Date().toISOString())}`;
  } catch (error) {
    if (token !== loadToken) return;
    clearViews(`History could not be loaded. ${error.message}`);
    say($("history-status"), error.message, "error");
  } finally {
    if (token === loadToken) $("table-wrap").setAttribute("aria-busy", "false");
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const id = patient();
  const description = $("description").value.trim();
  const severity = Number($("severity").value);
  const problem = patientError(id)
    || descriptionError(description)
    || (!Number.isInteger(severity) || severity < 1 || severity > 10
      ? "Severity must be a whole number from 1 to 10." : "");
  if (problem) {
    say($("status"), problem, "error");
    return;
  }

  submitBtn.disabled = true;
  submitBtn.textContent = "Saving...";
  say($("status"), "");
  try {
    await api("/api/symptoms", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        patient_id: id,
        symptom_description: description,
        severity,
      }),
    });
    $("description").value = "";
    say($("status"), "Entry saved.", "ok");
    await load();
  } catch (error) {
    say($("status"), `${error.message} Your entry is still in the form.`, "error");
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = "Save entry";
  }
});

$("severity").addEventListener("input", (event) => {
  $("severity-out").textContent = event.target.value;
});
$("patient-id").addEventListener("change", load);
$("print-btn").addEventListener("click", () => window.print());
window.addEventListener("resize", () => chart && chart.resize());

load();
