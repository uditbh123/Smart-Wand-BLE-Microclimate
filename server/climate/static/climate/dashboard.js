const ZONES = [["canopy", "Canopy"], ["fruit", "Fruit"], ["root", "Root"]];
const LOW = Number(document.body.dataset.vpdLow);
const HIGH = Number(document.body.dataset.vpdHigh);
const byId = (id) => document.getElementById(id);
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const when = (time) => new Date(time).toLocaleString("en-FI", { weekday: "short", hour: "2-digit", minute: "2-digit" });

function element(tag, text, className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}

async function getJson(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${url} answered ${response.status}`);
  return response.json();
}

const healthyBand = {
  id: "healthyBand",
  beforeDatasetsDraw({ ctx, chartArea, scales }) {
    const top = scales.y.getPixelForValue(HIGH);
    ctx.fillStyle = css("--band");
    ctx.fillRect(chartArea.left, top, chartArea.width, scales.y.getPixelForValue(LOW) - top);
  },
};

const chart = new Chart(byId("chart"), {
  type: "line",
  plugins: [healthyBand],
  data: { datasets: ZONES.map(([, label]) => ({ label, data: [], borderWidth: 2, pointRadius: 0, pointHoverRadius: 4 })) },
  options: {
    animation: false,
    maintainAspectRatio: false,
    parsing: false,
    interaction: { mode: "index", intersect: false },
    scales: {
      x: { type: "linear", grid: { display: false }, ticks: { maxTicksLimit: 6, maxRotation: 0, callback: (value) => when(value) } },
      y: { min: 0, suggestedMax: 2, ticks: { maxTicksLimit: 6 } },
    },
    plugins: {
      legend: { labels: { usePointStyle: true, pointStyle: "line" } },
      tooltip: { callbacks: { title: (items) => items.length ? when(items[0].parsed.x) : "", label: (item) => `${item.dataset.label}: ${item.parsed.y.toFixed(2)} kPa` } },
    },
  },
});

function applyColours() {
  ZONES.forEach(([zone], i) => {
    chart.data.datasets[i].borderColor = chart.data.datasets[i].backgroundColor = css(`--${zone}`);
  });
  chart.options.scales.y.grid = { color: css("--line") };
  chart.options.scales.x.ticks.color = chart.options.scales.y.ticks.color = css("--muted");
  chart.options.plugins.legend.labels.color = css("--ink");
}

function showStatus({ zones, warnings }) {
  byId("warnings").replaceChildren(...warnings.map((text) => element("p", `⚠ ${text}`)));
  byId("source").hidden = !zones.some((zone) => zone.device === "simulator");
  byId("zones").replaceChildren(...zones.map((zone) => {
    const card = element("article", "", "zone");
    card.append(element("h2", zone.label));
    card.append(element("strong", zone.vpd === null ? "–" : `${zone.vpd.toFixed(2)} kPa`));
    card.append(element("p", zone.message, zone.state === "ok" ? "state" : "state bad"));
    if (zone.recorded_at) {
      card.append(element("p", `${zone.temperature} °C, ${zone.humidity}% humidity`));
      card.append(element("p", when(zone.recorded_at), "time"));
    }
    return card;
  }));
}

function showHistory({ hours, series }) {
  const rows = [];
  ZONES.forEach(([zone, label], i) => {
    chart.data.datasets[i].data = series[zone].map((point) => ({ x: Date.parse(point.time), y: point.vpd }));
    series[zone].slice(-50).reverse().forEach((point) => {
      const row = document.createElement("tr");
      row.append(element("td", label), element("td", when(point.time)), element("td", point.vpd.toFixed(2)));
      rows.push(row);
    });
  });
  chart.options.scales.x.min = Date.now() - hours * 3600e3;
  chart.options.scales.x.max = Date.now();
  chart.options.scales.x.ticks.stepSize = (hours * 3600e3) / 4;
  chart.update();
  byId("rows").replaceChildren(...rows);
}

async function refresh() {
  try {
    const [status, history] = await Promise.all([getJson("/api/status"), getJson(`/api/readings?hours=${byId("hours").value}`)]);
    showStatus(status);
    showHistory(history);
  } catch (error) {
    console.error(error);
    byId("warnings").replaceChildren(element("p", "⚠ Could not update. The values below may be out of date."));
  }
}

applyColours();
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { applyColours(); chart.update(); });
byId("hours").addEventListener("change", refresh);
refresh();
setInterval(refresh, 30000);
