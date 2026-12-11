/* Stage 7: Sustainability & Societal Insights */

let defaultBounds = { min_date: "", max_date: "" };
let insightCharts = {};
let lastInsightsPayload = null;

document.addEventListener("DOMContentLoaded", () => {
    initInsightsPage();
    document.getElementById("apply-insights-btn").addEventListener("click", loadInsights);
    document.getElementById("reset-insights-btn").addEventListener("click", resetFilters);
    document.addEventListener("themechange", () => {
        if (lastInsightsPayload) renderInsights(lastInsightsPayload);
    });
});

async function initInsightsPage() {
    const res = await fetch("/api/dashboard/options");
    const data = await res.json();
    if (!res.ok) return;

    defaultBounds = { min_date: data.min_date, max_date: data.max_date };
    document.getElementById("f-start-date").value = data.min_date;
    document.getElementById("f-end-date").value = data.max_date;

    const catEl = document.getElementById("f-category");
    catEl.innerHTML = `<option value="">All Categories</option>`;
    data.categories.forEach((c) => {
        const opt = document.createElement("option");
        opt.value = c.product_category_name;
        opt.textContent = String(c.label || "").replace(/_/g, " ").replace(/\b\w/g, (ch) => ch.toUpperCase());
        catEl.appendChild(opt);
    });

    fillSelect("f-payment", data.payment_types, "All Payment Methods");
    fillSelect("f-state", data.states, "All States");
    fillSelect("f-shipping", data.shipping_modes, "All Shipping Modes");

    await loadInsights();
}

function fillSelect(id, items, allLabel) {
    const el = document.getElementById(id);
    el.innerHTML = `<option value="">${allLabel}</option>`;
    items.forEach((val) => {
        const opt = document.createElement("option");
        opt.value = val;
        opt.textContent = val;
        el.appendChild(opt);
    });
}

function getFilters() {
    return {
        start_date: document.getElementById("f-start-date").value,
        end_date: document.getElementById("f-end-date").value,
        category: document.getElementById("f-category").value,
        payment_type: document.getElementById("f-payment").value,
        customer_state: document.getElementById("f-state").value,
        shipping_mode: document.getElementById("f-shipping").value,
        min_order_value: document.getElementById("f-min-value").value,
    };
}

function resetFilters() {
    document.getElementById("f-start-date").value = defaultBounds.min_date;
    document.getElementById("f-end-date").value = defaultBounds.max_date;
    document.getElementById("f-category").value = "";
    document.getElementById("f-payment").value = "";
    document.getElementById("f-state").value = "";
    document.getElementById("f-shipping").value = "";
    document.getElementById("f-min-value").value = "";
    loadInsights();
}

async function loadInsights() {
    const statusEl = document.getElementById("insights-status");
    statusEl.textContent = "Running 8 SQL insight queries...";

    const res = await fetch("/api/insights", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(getFilters()),
    });
    const data = await res.json();
    if (!res.ok) {
        statusEl.innerHTML = `<span class="error-text">${escapeHtml(data.error || "Failed to load insights")}</span>`;
        return;
    }

    lastInsightsPayload = data;
    statusEl.textContent = "All 8 live SQL insights updated.";
    renderInsights(data);
}

function renderInsights(data) {
    const recList = document.getElementById("overall-recommendations");
    recList.innerHTML = "";
    (data.recommendations || []).forEach((rec) => {
        const li = document.createElement("li");
        li.textContent = rec;
        recList.appendChild(li);
    });

    Object.values(insightCharts).forEach((ch) => ch.destroy());
    insightCharts = {};

    const grid = document.getElementById("insights-grid");
    grid.innerHTML = "";

    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
    const textColor = isDark ? "#e2e8f0" : "#1f2937";
    const gridColor = isDark ? "rgba(148, 163, 184, 0.2)" : "rgba(100, 116, 139, 0.15)";
    const palette = ["#2563eb", "#0ea5e9", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6"];

    (data.insights || []).forEach((item) => {
        const card = document.createElement("div");
        card.className = "card";

        const canvasId = `canvas-${item.id}`;
        const sqlId = `sql-${item.id}`;

        card.innerHTML = `
            <div class="card-header">
                <h2>${escapeHtml(item.question)}</h2>
                <button type="button" class="btn btn-secondary" data-sql-target="${sqlId}">View SQL</button>
            </div>
            <div class="chart-canvas-wrap">
                <canvas id="${canvasId}"></canvas>
            </div>
            <p class="meta-line">${escapeHtml(item.takeaway)}</p>
            <p class="muted"><strong>Why it matters:</strong> ${escapeHtml(item.why_it_matters)}</p>
            <pre id="${sqlId}" class="sql-box hidden">${escapeHtml(item.sql_executed)}\n\n-- Params: ${escapeHtml(JSON.stringify(item.params))}\n-- Runtime: ${item.runtime_ms} ms</pre>
        `;

        card.querySelector(`[data-sql-target="${sqlId}"]`).addEventListener("click", () => {
            document.getElementById(sqlId).classList.toggle("hidden");
        });

        grid.appendChild(card);

        if (typeof Chart !== "undefined") {
            const ctx = document.getElementById(canvasId).getContext("2d");
            const isDoughnut = item.chart_type === "doughnut";
            insightCharts[item.id] = new Chart(ctx, {
                type: item.chart_type || "bar",
                data: {
                    labels: item.labels,
                    datasets: [{
                        label: item.dataset_label,
                        data: item.values,
                        backgroundColor: isDoughnut ? palette : "rgba(37, 99, 235, 0.75)",
                    }],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    indexAxis: item.index_axis || "x",
                    plugins: { legend: { labels: { color: textColor } } },
                    scales: isDoughnut
                        ? {}
                        : {
                              x: { ticks: { color: textColor }, grid: { color: gridColor } },
                              y: { ticks: { color: textColor }, grid: { color: gridColor } },
                          },
                },
            });
        }
    });
}

function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = String(text);
    return div.innerHTML;
}
