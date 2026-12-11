/* Stage 3: Barebones frontend logic using relative API URLs */

let loadedQueries = [];

document.addEventListener("DOMContentLoaded", () => {
    setupPlaceholderNav();
    loadStatus();
    loadQueryCatalog();

    document.getElementById("refresh-status-btn").addEventListener("click", loadStatus);
    document.getElementById("load-samples-btn").addEventListener("click", fetchSampleOrders);
    document.getElementById("toggle-sample-sql-btn").addEventListener("click", () => {
        document.getElementById("sample-sql-box").classList.toggle("hidden");
    });

    document.getElementById("query-select").addEventListener("change", onQuerySelected);
    document.getElementById("run-query-btn").addEventListener("click", runSelectedQuery);
    document.getElementById("toggle-query-sql-btn").addEventListener("click", () => {
        document.getElementById("query-sql-box").classList.toggle("hidden");
    });
});

function setupPlaceholderNav() {
    const notice = document.getElementById("nav-notice");
    const links = document.querySelectorAll(".placeholder-nav");
    links.forEach((link) => {
        link.addEventListener("click", (event) => {
            event.preventDefault();
            const stage = link.dataset.stage || "a later stage";
            notice.textContent = `${link.textContent.trim()} is a placeholder for ${stage}. Use this Stage 3 page to test SQL connectivity and named queries.`;
            notice.classList.remove("hidden");
        });
    });
}

async function loadStatus() {
    const flaskEl = document.getElementById("flask-status");
    const mysqlEl = document.getElementById("mysql-status");
    const dbNameEl = document.getElementById("db-name");

    try {
        const response = await fetch("/api/status");
        const data = await response.json();

        flaskEl.textContent = data.flask_status === "online" ? "Online" : "Offline";
        flaskEl.className = "pill pill-ok";

        if (data.mysql_connected && data.counts) {
            mysqlEl.textContent = "Connected";
            mysqlEl.className = "pill pill-ok";
            dbNameEl.textContent = data.database || "ecommerce_db";

            document.getElementById("count-orders").textContent = data.counts.orders.toLocaleString();
            document.getElementById("count-customers").textContent = data.counts.customers.toLocaleString();
            document.getElementById("count-products").textContent = data.counts.products.toLocaleString();
            document.getElementById("count-sellers").textContent = data.counts.sellers.toLocaleString();
        } else {
            mysqlEl.textContent = "Disconnected";
            mysqlEl.className = "pill pill-error";
            dbNameEl.textContent = data.error || "Connection failed";
        }
    } catch (err) {
        flaskEl.textContent = "Unreachable";
        flaskEl.className = "pill pill-error";
        mysqlEl.textContent = "Unknown";
        mysqlEl.className = "pill pill-error";
    }
}

async function fetchSampleOrders() {
    const metaEl = document.getElementById("sample-meta");
    const wrapEl = document.getElementById("sample-table-wrap");
    const sqlBox = document.getElementById("sample-sql-box");
    const sqlBtn = document.getElementById("toggle-sample-sql-btn");

    metaEl.textContent = "Running SQL query...";
    wrapEl.innerHTML = "";

    try {
        const response = await fetch("/api/sample-orders");
        const data = await response.json();

        if (!response.ok) {
            metaEl.innerHTML = `<span class="error-text">${escapeHtml(data.error || "Failed to load sample orders")}</span>`;
            return;
        }

        sqlBox.textContent = `${data.sql_executed}\n\n-- Params: ${JSON.stringify(data.params)}`;
        sqlBtn.disabled = false;
        metaEl.textContent = `Returned ${data.row_count} rows in ${data.runtime_ms} ms`;
        renderTable(wrapEl, data.columns, data.rows);
    } catch (err) {
        metaEl.innerHTML = `<span class="error-text">Network error: ${escapeHtml(err.message)}</span>`;
    }
}

async function loadQueryCatalog() {
    const selectEl = document.getElementById("query-select");
    try {
        const response = await fetch("/api/queries");
        const data = await response.json();
        loadedQueries = data.queries || [];

        selectEl.innerHTML = "";
        loadedQueries.forEach((q, idx) => {
            const option = document.createElement("option");
            option.value = q.id;
            option.textContent = `${idx + 1}. ${q.title}`;
            selectEl.appendChild(option);
        });

        if (loadedQueries.length > 0) {
            onQuerySelected();
        }
    } catch (err) {
        document.getElementById("query-description").textContent = "Could not load query list from Flask API.";
    }
}

function onQuerySelected() {
    const selectedId = document.getElementById("query-select").value;
    const queryDef = loadedQueries.find((q) => q.id === selectedId);
    if (!queryDef) return;

    document.getElementById("query-description").textContent = queryDef.description;

    const tagsEl = document.getElementById("query-tags");
    tagsEl.innerHTML = "";
    (queryDef.concept_tags || []).forEach((tag) => {
        const span = document.createElement("span");
        span.className = "tag";
        span.textContent = tag;
        tagsEl.appendChild(span);
    });

    const formEl = document.getElementById("query-params-form");
    formEl.innerHTML = "";
    (queryDef.params_spec || []).forEach((param) => {
        const field = document.createElement("div");
        field.className = "param-field";

        const label = document.createElement("label");
        label.setAttribute("for", `param-${param.name}`);
        label.textContent = param.label;

        const input = document.createElement("input");
        input.id = `param-${param.name}`;
        input.name = param.name;
        input.type = param.type === "int" || param.type === "float" ? "number" : "text";
        if (param.type === "float") {
            input.step = "any";
        }
        input.value = param.default !== undefined && param.default !== null ? String(param.default) : "";

        field.appendChild(label);
        field.appendChild(input);
        formEl.appendChild(field);
    });

    document.getElementById("query-sql-box").classList.add("hidden");
    document.getElementById("toggle-query-sql-btn").disabled = true;
    document.getElementById("query-result-meta").textContent = "";
    document.getElementById("query-result-wrap").innerHTML = "";
}

async function runSelectedQuery() {
    const queryId = document.getElementById("query-select").value;
    const queryDef = loadedQueries.find((q) => q.id === queryId);
    if (!queryDef) return;

    const payload = {};
    (queryDef.params_spec || []).forEach((param) => {
        const inputEl = document.getElementById(`param-${param.name}`);
        if (inputEl) {
            payload[param.name] = inputEl.value;
        }
    });

    const metaEl = document.getElementById("query-result-meta");
    const wrapEl = document.getElementById("query-result-wrap");
    const sqlBox = document.getElementById("query-sql-box");
    const sqlBtn = document.getElementById("toggle-query-sql-btn");

    metaEl.textContent = "Executing parameterized SQL query...";
    wrapEl.innerHTML = "";

    try {
        const response = await fetch(`/api/run/${encodeURIComponent(queryId)}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
        });
        const data = await response.json();

        if (!response.ok) {
            metaEl.innerHTML = `<span class="error-text">${escapeHtml(data.error || "Query failed")}</span>`;
            return;
        }

        sqlBox.textContent = `${data.sql_executed}\n\n-- Bound Parameters: ${JSON.stringify(data.params)}`;
        sqlBtn.disabled = false;
        metaEl.textContent = `${data.title} — ${data.row_count} rows returned in ${data.runtime_ms} ms`;
        renderTable(wrapEl, data.columns, data.rows);
    } catch (err) {
        metaEl.innerHTML = `<span class="error-text">Network error: ${escapeHtml(err.message)}</span>`;
    }
}

function renderTable(container, columns, rows) {
    if (!columns || columns.length === 0) {
        container.innerHTML = `<p class="muted">No columns returned.</p>`;
        return;
    }
    if (!rows || rows.length === 0) {
        container.innerHTML = `<p class="muted">Query succeeded with 0 matching rows.</p>`;
        return;
    }

    const table = document.createElement("table");
    const thead = document.createElement("thead");
    const headerRow = document.createElement("tr");
    columns.forEach((col) => {
        const th = document.createElement("th");
        th.textContent = col;
        headerRow.appendChild(th);
    });
    thead.appendChild(headerRow);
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
