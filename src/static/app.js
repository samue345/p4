const socket = io();
const statusEl = document.getElementById("status");
const tableBody = document.getElementById("latest-table");
const latestBySwitch = new Map();
const samplesBySwitch = new Map();
const maxPoints = 80;

const palette = [
  "#2563eb",
  "#16a34a",
  "#dc2626",
  "#9333ea",
  "#ea580c",
  "#0891b2",
  "#4f46e5",
  "#be123c",
];

const charts = {
  packet_count: createLineChart("packetChart", "Pacotes"),
  byte_count: createLineChart("byteChart", "Bytes"),
  min_ttl: createLineChart("ttlChart", "TTL minimo"),
  udp_count: createLineChart("udpChart", "UDP"),
  avg_pkt_size: createLineChart("avgChart", "Bytes por pacote"),
};

socket.on("connect", () => {
  statusEl.textContent = "Conectado";
  statusEl.classList.add("online");
});

socket.on("disconnect", () => {
  statusEl.textContent = "Desconectado";
  statusEl.classList.remove("online");
});

socket.on("history", (history) => {
  latestBySwitch.clear();
  samplesBySwitch.clear();

  Object.entries(history).forEach(([switchId, samples]) => {
    samplesBySwitch.set(String(switchId), samples.slice(-maxPoints));
    if (samples.length > 0) {
      latestBySwitch.set(String(switchId), samples[samples.length - 1]);
    }
  });

  renderAll();
});

socket.on("telemetry", (sample) => {
  const switchId = String(sample.switch_id);
  const samples = samplesBySwitch.get(switchId) || [];
  samples.push(sample);
  if (samples.length > maxPoints) {
    samples.shift();
  }

  samplesBySwitch.set(switchId, samples);
  latestBySwitch.set(switchId, sample);
  renderAll();
});

function createLineChart(canvasId, label) {
  const ctx = document.getElementById(canvasId);
  return new Chart(ctx, {
    type: "line",
    data: { labels: [], datasets: [] },
    options: {
      animation: false,
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "nearest", intersect: false },
      plugins: {
        legend: { labels: { boxWidth: 12, color: "#334155" } },
        tooltip: { callbacks: { title: (items) => items[0]?.label || "" } },
      },
      scales: {
        x: {
          ticks: { color: "#64748b", maxTicksLimit: 8 },
          grid: { color: "rgba(148, 163, 184, 0.18)" },
        },
        y: {
          beginAtZero: true,
          ticks: { color: "#64748b" },
          grid: { color: "rgba(148, 163, 184, 0.22)" },
          title: { display: true, text: label, color: "#475569" },
        },
      },
    },
  });
}

function renderAll() {
  renderTable();
  updateCharts();
}

function renderTable() {
  const rows = Array.from(latestBySwitch.values()).sort((a, b) => a.switch_id - b.switch_id);

  if (rows.length === 0) {
    tableBody.innerHTML = '<tr><td colspan="8" class="empty">Aguardando telemetria...</td></tr>';
    return;
  }

  tableBody.innerHTML = rows
    .map(
      (sample) => `
        <tr>
          <td><span class="switch-pill">s${sample.switch_id}</span></td>
          <td>${sample.window_id}</td>
          <td>${formatTime(sample.timestamp)}</td>
          <td>${formatNumber(sample.packet_count)}</td>
          <td>${formatNumber(sample.byte_count)}</td>
          <td>${sample.min_ttl}</td>
          <td>${formatNumber(sample.udp_count)}</td>
          <td>${Number(sample.avg_pkt_size).toFixed(2)} B</td>
        </tr>
      `
    )
    .join("");
}

function updateCharts() {
  Object.entries(charts).forEach(([metric, chart]) => {
    const switchIds = Array.from(samplesBySwitch.keys()).sort((a, b) => Number(a) - Number(b));
    const longest = switchIds.reduce((acc, id) => {
      const length = samplesBySwitch.get(id)?.length || 0;
      return length > acc.length ? samplesBySwitch.get(id) : acc;
    }, []);

    chart.data.labels = longest.map((sample) => labelFor(sample));
    chart.data.datasets = switchIds.map((switchId, index) => {
      const samples = samplesBySwitch.get(switchId) || [];
      const color = palette[index % palette.length];
      return {
        label: `Switch ${switchId}`,
        data: samples.map((sample) => sample[metric]),
        borderColor: color,
        backgroundColor: `${color}22`,
        borderWidth: 2,
        tension: 0.25,
        pointRadius: 2,
        pointHoverRadius: 4,
      };
    });
    chart.update("none");
  });
}

function labelFor(sample) {
  return `j${sample.window_id} ${formatTime(sample.timestamp)}`;
}

function formatTime(value) {
  if (!value) {
    return "-";
  }
  return value.includes("T") ? value.split("T")[1] : value;
}

function formatNumber(value) {
  return Number(value || 0).toLocaleString("pt-BR");
}
