/* Stage 5: Interactive Analytics Dashboard */

let defaultDateBounds = { min_date: "", max_date: "" };
let chartInstances = {};
let lastChartsData = null;
let ordersPageState = { page: 1, totalPages: 1 };

document.addEventListener("DOMContentLoaded", () => {
    setupPlaceholderNav();
    setupSqlToggles();
    initDashboard();

    document.addEventListener("themechange", () => {
        if (lastChartsData) renderAllCharts(lastChartsData);
    });

    document.getElementById("apply-filters-btn").addEventListener("click", () => refreshAll(1));
    document.getElementById("reset-filters-btn").addEventListener("click", resetFilters);
    document.getElementById("toggle-filters-btn").addEventListener("click", () => {
        const form = document.getElementById("dashboard-filters-form");
        const btn = document.getElementById("toggle-filters-btn");
        const hidden = form.classList.toggle("hidden");
        btn.textContent = hidden ? "Expand" : "Collapse";
    });
    document.getElementById("export-csv-btn").addEventListener("click", exportCsv);

    document.getElementById("ord-sort-by").addEventListener("change", () => loadFilteredOrders(1));
    document.getElementById("ord-sort-dir").addEventListener("change", () => loadFilteredOrders(1));
    document.getElementById("ord-page-size").addEventListener("change", () => loadFilteredOrders(1));
    document.getElementById("ord-prev-btn").addEventListener("click", () => {
        if (ordersPageState.page > 1) loadFilteredOrders(ordersPageState.page - 1);
    });
    document.getElementById("ord-next-btn").addEventListener("click", () => {
        if (ordersPageState.page < ordersPageState.totalPages) loadFilteredOrders(ordersPageState.page + 1);
    });
});

function initTheme() {
    const saved = localStorage.getItem("theme") || "light";
    applyTheme(saved);
    document.getElementById("theme-toggle-btn").addEventListener("click", () => {
        const current = document.documentElement.getAttribute("data-theme") || "light";
        const next = current === "dark" ? "light" : "dark";
        applyTheme(next);
        localStorage.setItem("theme", next);
        if (lastChartsData) renderAllCharts(lastChartsData);
    });
}

function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    document.getElementById("theme-toggle-btn").textContent = theme === "dark" ? "Light Mode" : "Dark Mode";
}

function setupPlaceholderNav() {
    const notice = document.getElementById("nav-notice");
    document.querySelectorAll(".placeholder-nav").forEach((link) => {
        link.addEventListener("click", (event) => {
            event.preventDefault();
            const stage = link.dataset.stage || "a later stage";
            notice.textContent = `${link.textContent.trim()} is a placeholder for ${stage}.`;
            notice.classList.remove("hidden");
        });
    });
}

function setupSqlToggles() {
    document.getElementById("toggle-kpi-sql-btn").addEventListener("click", () => {
        document.getElementById("kpi-sql-box").classList.toggle("hidden");
    });
    document.getElementById("toggle-orders-sql-btn").addEventListener("click", () => {
        document.getElementById("orders-sql-box").classList.toggle("hidden");
    });
    document.querySelectorAll(".chart-sql-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
            document.getElementById(btn.dataset.target).classList.toggle("hidden");
        });
    });
}

async function initDashboard() {
    try {
        const res = await fetch("/api/dashboard/options");
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "Failed to load filter options");

        defaultDateBounds = { min_date: data.min_date, max_date: data.max_date };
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

        await refreshAll(1);
    } catch (err) {
        document.getElementById("orders-meta").innerHTML =
            `<span class="error-text">Error initializing dashboard: ${escapeHtml(err.message)}</span>`;
    }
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

function getActiveFilters() {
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
    document.getElementById("f-start-date").value = defaultDateBounds.min_date;
    document.getElementById("f-end-date").value = defaultDateBounds.max_date;
    document.getElementById("f-category").value = "";
    document.getElementById("f-payment").value = "";
    document.getElementById("f-state").value = "";
    document.getElementById("f-shipping").value = "";
    document.getElementById("f-min-value").value = "";
    refreshAll(1);
}

async function refreshAll(ordersPage) {
    renderFilterChips();
    await Promise.all([loadKpis(), loadCharts(), loadFilteredOrders(ordersPage)]);
}

function renderFilterChips() {
    const f = getActiveFilters();
    const chipsWrap = document.getElementById("active-filter-chips");
    const countBadge = document.getElementById("active-filter-count");
    if (!chipsWrap || !countBadge) return;

    const active = [];
    if (f.start_date && f.start_date !== defaultDateBounds.min_date) active.push({ id: "f-start-date", label: `From: ${f.start_date}` });
    if (f.end_date && f.end_date !== defaultDateBounds.max_date) active.push({ id: "f-end-date", label: `To: ${f.end_date}` });
    if (f.category) active.push({ id: "f-category", label: `Category: ${f.category.replace(/_/g, " ")}` });
    if (f.payment_type) active.push({ id: "f-payment", label: `Payment: ${f.payment_type}` });
    if (f.customer_state) active.push({ id: "f-state", label: `State: ${f.customer_state}` });
    if (f.shipping_mode) active.push({ id: "f-shipping", label: `Shipping: ${f.shipping_mode}` });
    if (f.min_order_value) active.push({ id: "f-min-value", label: `Min: R$ ${f.min_order_value}` });

    countBadge.textContent = `${active.length} active`;
    chipsWrap.innerHTML = "";
    active.forEach((item) => {
        const chip = document.createElement("span");
        chip.className = "filter-chip";
        chip.innerHTML = `${escapeHtml(item.label)} <button type="button" aria-label="Remove filter">&times;</button>`;
        chip.querySelector("button").addEventListener("click", () => {
            const el = document.getElementById(item.id);
            if (item.id === "f-start-date") el.value = defaultDateBounds.min_date;
            else if (item.id === "f-end-date") el.value = defaultDateBounds.max_date;
            else el.value = "";
            refreshAll(1);
        });
        chipsWrap.appendChild(chip);
    });
}

async function loadKpis() {
    const filters = getActiveFilters();
    const res = await fetch("/api/dashboard/kpis", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(filters),
    });
    const data = await res.json();
    if (!res.ok) return;

    const k = data.kpis;
    document.getElementById("kpi-revenue").textContent =
        `R$ ${Number(k.total_revenue_brl || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
    document.getElementById("kpi-orders").textContent = Number(k.total_orders || 0).toLocaleString();
    document.getElementById("kpi-aov").textContent =
        `R$ ${Number(k.avg_order_value_brl || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
    document.getElementById("kpi-customers").textContent = Number(k.unique_customers || 0).toLocaleString();
    document.getElementById("kpi-review").textContent =
        k.avg_review_score !== null && k.avg_review_score !== undefined ? `${k.avg_review_score} / 5` : "N/A";

    document.getElementById("kpi-sql-box").textContent = formatSqlBox(data);
}

async function loadCharts() {
    const filters = getActiveFilters();
    const res = await fetch("/api/dashboard/charts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(filters),
    });
    const data = await res.json();
    if (!res.ok) return;

    lastChartsData = data;
    document.getElementById("sql-chart-monthly").textContent = formatSqlBox(data.monthly);
    document.getElementById("sql-chart-categories").textContent = formatSqlBox(data.categories);
    document.getElementById("sql-chart-payments").textContent = formatSqlBox(data.payments);
    document.getElementById("sql-chart-states").textContent = formatSqlBox(data.states);

    renderAllCharts(data);
}

function renderAllCharts(data) {
    if (typeof Chart === "undefined") return;
    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
    const textColor = isDark ? "#e2e8f0" : "#1f2937";
    const gridColor = isDark ? "rgba(148, 163, 184, 0.2)" : "rgba(100, 116, 139, 0.15)";

    renderChart("chart-monthly", "line", data.monthly.labels, data.monthly.values, "Revenue (BRL)", {
        textColor,
        gridColor,
    });
    renderChart("chart-categories", "bar", data.categories.labels, data.categories.values, "Revenue (BRL)", {
        textColor,
        gridColor,
        indexAxis: "y",
    });
    renderChart("chart-payments", "doughnut", data.payments.labels, data.payments.values, "Payment Value (BRL)", {
        textColor,
        gridColor,
    });
    renderChart("chart-states", "bar", data.states.labels, data.states.values, "Revenue (BRL)", {
        textColor,
        gridColor,
    });
}

function renderChart(canvasId, type, labels, values, label, opts) {
    if (chartInstances[canvasId]) {
        chartInstances[canvasId].destroy();
    }
    const ctx = document.getElementById(canvasId).getContext("2d");
    const palette = ["#2563eb", "#0ea5e9", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6"];

    const dataset = {
        label,
        data: values,
        borderColor: type === "line" ? "#2563eb" : undefined,
        backgroundColor: type === "doughnut" ? palette : "rgba(37, 99, 235, 0.75)",
        tension: type === "line" ? 0.2 : undefined,
    };

    const scales = type === "doughnut"
        ? {}
        : {
              x: { ticks: { color: opts.textColor }, grid: { color: opts.gridColor } },
              y: { ticks: { color: opts.textColor }, grid: { color: opts.gridColor } },
          };

    chartInstances[canvasId] = new Chart(ctx, {
        type,
        data: { labels, datasets: [dataset] },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            indexAxis: opts.indexAxis || "x",
            plugins: {
                legend: { labels: { color: opts.textColor } },
            },
            scales,
        },
    });
}

async function loadFilteredOrders(page) {
    const payload = {
        ...getActiveFilters(),
        sort_by: document.getElementById("ord-sort-by").value,
        sort_dir: document.getElementById("ord-sort-dir").value,
        page,
        page_size: document.getElementById("ord-page-size").value,
    };

    const metaEl = document.getElementById("orders-meta");
    const wrapEl = document.getElementById("orders-table-wrap");
    metaEl.textContent = "Loading filtered orders...";

    const res = await fetch("/api/dashboard/orders", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
        metaEl.innerHTML = `<span class="error-text">${escapeHtml(data.error || "Failed to load orders")}</span>`;
        wrapEl.innerHTML = "";
        return;
    }

    ordersPageState = { page: data.page, totalPages: data.total_pages };
    document.getElementById("orders-sql-box").textContent = formatSqlBox(data);
    metaEl.textContent = `Showing ${data.rows.length} of ${data.total_rows.toLocaleString()} matching orders (${data.runtime_ms} ms)`;
    document.getElementById("ord-page-info").textContent = `Page ${data.page} of ${data.total_pages}`;
    document.getElementById("ord-prev-btn").disabled = data.page <= 1;
    document.getElementById("ord-next-btn").disabled = data.page >= data.total_pages;

    renderTable(wrapEl, data.columns, data.rows);
}

async function exportCsv() {
    const payload = {
        ...getActiveFilters(),
        sort_by: document.getElementById("ord-sort-by").value,
        sort_dir: document.getElementById("ord-sort-dir").value,
    };
    const res = await fetch("/api/dashboard/export", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
    });
    if (!res.ok) return;

    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "filtered_orders.csv";
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
}

function formatSqlBox(obj) {
    return `${obj.sql_executed}\n\n-- Params: ${JSON.stringify(obj.params)}\n-- Runtime: ${obj.runtime_ms} ms`;
}

function renderTable(container, columns, rows) {
    if (!rows || rows.length === 0) {
        container.innerHTML = `<p class="muted">No orders match the current filters.</p>`;
        return;
    }
    const table = document.createElement("table");
    const thead = document.createElement("thead");
    const hr = document.createElement("tr");
    columns.forEach((col) => {
        const th = document.createElement("th");
        th.textContent = col;
        hr.appendChild(th);
    });
    thead.appendChild(hr);
    table.appendChild(thead);

    const tbody = document.createElement("tbody");
    rows.forEach((row) => {
        const tr = document.createElement("tr");
        row.forEach((cell) => {
            const td = document.createElement("td");
            td.textContent = cell === null || cell === undefined ? "NULL" : String(cell);
            tr.appendChild(td);
        });
        tbody.appendChild(tr);
    });
    table.appendChild(tbody);

    container.innerHTML = "";
    container.appendChild(table);
}

function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = String(text);
    return div.innerHTML;
}
