/* Stage 6: Normalization Explorer */

document.addEventListener("DOMContentLoaded", () => {
    setupPlaceholderNav();
    setupTabs();
    loadSampleOrders();
    loadStorageComparison();

    document.getElementById("norm-load-btn").addEventListener("click", () => {
        const typed = document.getElementById("norm-order-input").value.trim();
        const selected = document.getElementById("norm-order-select").value;
        inspectOrder(typed || selected);
    });
    document.getElementById("norm-order-select").addEventListener("change", (e) => {
        document.getElementById("norm-order-input").value = "";
        inspectOrder(e.target.value);
    });
    document.getElementById("refresh-storage-btn").addEventListener("click", loadStorageComparison);
});

function initTheme() {
    const saved = localStorage.getItem("theme") || "light";
    applyTheme(saved);
    document.getElementById("theme-toggle-btn").addEventListener("click", () => {
        const current = document.documentElement.getAttribute("data-theme") || "light";
        const next = current === "dark" ? "light" : "dark";
        applyTheme(next);
        localStorage.setItem("theme", next);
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
            notice.textContent = `${link.textContent.trim()} is a placeholder for ${link.dataset.stage || "a later stage"}.`;
            notice.classList.remove("hidden");
        });
    });
}

function setupTabs() {
    const buttons = document.querySelectorAll(".tab-btn");
    const panels = document.querySelectorAll(".tab-panel");
    buttons.forEach((btn) => {
        btn.addEventListener("click", () => {
            buttons.forEach((b) => b.classList.remove("active"));
            panels.forEach((p) => p.classList.add("hidden"));
            btn.classList.add("active");
            document.getElementById(btn.dataset.tab).classList.remove("hidden");
        });
    });
}

async function loadSampleOrders() {
    const select = document.getElementById("norm-order-select");
    const res = await fetch("/api/normalization/samples");
    const data = await res.json();
    if (!res.ok) return;

    select.innerHTML = "";
    (data.orders || []).forEach((o, idx) => {
        const opt = document.createElement("option");
        opt.value = o.order_id;
        opt.textContent = `Sample Order #${idx + 1} — ${o.item_count} items, ${o.payment_count} payments (${o.raw_row_count} raw rows)`;
        select.appendChild(opt);
    });

    if (data.orders && data.orders.length > 0) {
        inspectOrder(data.orders[0].order_id);
    }
}

async function inspectOrder(orderId) {
    const statusEl = document.getElementById("norm-status");
    statusEl.textContent = `Loading order ${orderId}...`;

    const res = await fetch(`/api/normalization/order/${encodeURIComponent(orderId)}`);
    const data = await res.json();
    if (!res.ok) {
        statusEl.innerHTML = `<span class="error-text">${escapeHtml(data.error || "Failed to load order")}</span>`;
        return;
    }
    statusEl.textContent = `Inspecting order ${data.order_id}`;

    // UNF
    document.getElementById("unf-json-box").textContent = JSON.stringify(data.unf_conceptual, null, 2);

    // 1NF
    renderTable(document.getElementById("1nf-table-wrap"), data.raw_sales_log.columns, data.raw_sales_log.rows);

    // 2NF (Conceptual intermediate relations)
    const twoNfWrap = document.getElementById("2nf-wrap");
    twoNfWrap.innerHTML = `
        <h3>Conceptual <code>orders_and_customer</code> (1 row)</h3>
        <pre class="sql-box">${escapeHtml(JSON.stringify({ order: data.normalized.orders.rows[0], customer: data.normalized.customers.rows[0] }, null, 2))}</pre>
        <h3>Conceptual <code>order_items_with_product_seller</code> (${data.normalized.order_items.rows.length} rows)</h3>
        <div id="2nf-items-table" class="table-wrap"></div>
    `;
    renderTable(document.getElementById("2nf-items-table"), data.normalized.order_items.columns, data.normalized.order_items.rows);

    // 3NF (Actual MySQL tables)
    const threeNfWrap = document.getElementById("3nf-wrap");
    threeNfWrap.innerHTML = "";
    Object.entries(data.normalized).forEach(([tableName, resObj]) => {
        const h3 = document.createElement("h3");
        h3.textContent = `${tableName} (${resObj.rows.length} row${resObj.rows.length === 1 ? "" : "s"})`;
        const div = document.createElement("div");
        div.className = "table-wrap";
        renderTable(div, resObj.columns, resObj.rows);
        threeNfWrap.appendChild(h3);
        threeNfWrap.appendChild(div);
    });

    // Anomaly Simulation
    const sim = data.anomaly_simulation;
    document.getElementById("anomaly-body").innerHTML = `
        <p><strong>Simulated Target:</strong> <code>customer_id = ${escapeHtml(sim.customer_id)}</code> (current city: <code>${escapeHtml(sim.current_city)}</code>, <code>customer_unique_id = ${escapeHtml(sim.customer_unique_id)}</code>)</p>
        <ul>
            <li><strong>Denormalized <code>raw_sales_log</code>:</strong> Would require updating <strong>${sim.raw_sales_log_rows_affected}</strong> row(s) — missing any row causes an update anomaly.</li>
            <li><strong>Normalized <code>customers</code> (3NF):</strong> Requires updating <strong>${sim.normalized_customers_rows_affected}</strong> row(s).</li>
        </ul>
        <pre class="sql-box">-- Hypothetical (NOT executed):
${escapeHtml(sim.hypothetical_raw_sql)}  -- affects ${sim.raw_sales_log_rows_affected} row(s)
${escapeHtml(sim.hypothetical_norm_sql)} -- affects ${sim.normalized_customers_rows_affected} row(s)</pre>
    `;
}

async function loadStorageComparison() {
    const res = await fetch("/api/normalization/storage");
    const data = await res.json();
    if (!res.ok) return;

    const cols = ["Table Name", "Model", "Exact Rows (COUNT*)", "Data KB (Est.)", "Index KB (Est.)", "Total KB (Est.)"];
    const rows = (data.tables || []).map((t) => [
        t.table_name,
        t.category,
        t.exact_rows,
        t.data_kb_est,
        t.index_kb_est,
        t.total_kb_est,
    ]);
    renderTable(document.getElementById("storage-table-wrap"), cols, rows);
}

function renderTable(container, columns, rows) {
    if (!rows || rows.length === 0) {
        container.innerHTML = `<p class="muted">No rows found for this order.</p>`;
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
