/* Stage 4: Data Management & Table Explorer frontend logic */

let manageOptions = null;
let explorerState = { page: 1, totalPages: 1 };

document.addEventListener("DOMContentLoaded", () => {
    setupPlaceholderNav();
    setupTabs();
    loadManageOptions();

    document.getElementById("add-customer-form").addEventListener("submit", handleAddCustomer);
    document.getElementById("add-product-form").addEventListener("submit", handleAddProduct);
    document.getElementById("update-price-form").addEventListener("submit", handleUpdatePrice);
    document.getElementById("delete-product-form").addEventListener("submit", handleDeleteProduct);
    document.getElementById("place-order-form").addEventListener("submit", handlePlaceOrder);
    document.getElementById("update-order-status-form").addEventListener("submit", handleUpdateOrderStatus);
    document.getElementById("add-order-item-btn").addEventListener("click", () => addOrderItemRow());

    document.getElementById("explorer-table").addEventListener("change", onExplorerTableChange);
    document.getElementById("explorer-load-btn").addEventListener("click", () => loadExplorerPage(1));
    document.getElementById("explorer-prev-btn").addEventListener("click", () => {
        if (explorerState.page > 1) loadExplorerPage(explorerState.page - 1);
    });
    document.getElementById("explorer-next-btn").addEventListener("click", () => {
        if (explorerState.page < explorerState.totalPages) loadExplorerPage(explorerState.page + 1);
    });
    document.getElementById("toggle-explorer-sql-btn").addEventListener("click", () => {
        document.getElementById("explorer-sql-box").classList.toggle("hidden");
    });
});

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

function setupTabs() {
    const tablesBtn = document.getElementById("btn-tab-tables");
    const crudSelect = document.getElementById("crud-section-select");
    const panels = document.querySelectorAll(".tab-panel");

    const showPanel = (panelId) => {
        panels.forEach((p) => p.classList.add("hidden"));
        document.getElementById(panelId).classList.remove("hidden");
    };

    tablesBtn.addEventListener("click", () => {
        tablesBtn.classList.add("active");
        crudSelect.value = "";
        showPanel("tab-tables");
        if (document.getElementById("explorer-table-wrap").innerHTML === "") {
            loadExplorerPage(1);
        }
    });

    crudSelect.addEventListener("change", () => {
        if (!crudSelect.value) return;
        tablesBtn.classList.remove("active");
        showPanel(crudSelect.value);
    });

    // Load Database Tables by default
    loadExplorerPage(1);
}

async function loadManageOptions() {
    try {
        const res = await fetch("/api/manage/options");
        const data = await res.json();
        if (!res.ok) {
            showFeedback(false, data.error || "Failed to load dropdown options.", "ROLLED BACK", []);
            return;
        }
        manageOptions = data;
        populateDropdowns(data);
        if (document.getElementById("order-items-container").children.length === 0) {
            addOrderItemRow();
        }
    } catch (err) {
        showFeedback(false, `Network error loading options: ${err.message}`, "ERROR", []);
    }
}

function formatCategoryLabel(raw) {
    if (!raw) return "Uncategorized";
    return String(raw)
        .replace(/_/g, " ")
        .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

function populateDropdowns(data) {
    // Categories (English only, clean Title Case)
    const catSelect = document.getElementById("prod-category");
    catSelect.innerHTML = `<option value="">-- Uncategorized --</option>`;
    data.categories.forEach((c) => {
        if (!c.product_category_name_english) return;
        const opt = document.createElement("option");
        opt.value = c.product_category_name;
        opt.textContent = formatCategoryLabel(c.product_category_name_english);
        catSelect.appendChild(opt);
    });

    // Customers (clean Title Case, no hex IDs)
    const custSelect = document.getElementById("order-customer-select");
    custSelect.innerHTML = "";
    data.customers.forEach((c, idx) => {
        const opt = document.createElement("option");
        opt.value = c.customer_id;
        const city = formatCategoryLabel(c.customer_city);
        const ordWord = c.order_count === 1 ? "order" : "orders";
        opt.textContent = `Customer #${idx + 1} — ${city}, ${c.customer_state} (${c.order_count} ${ordWord})`;
        custSelect.appendChild(opt);
    });

    // Products (for price update & delete — clean English, no hex IDs)
    const priceSelect = document.getElementById("price-product-select");
    const delSelect = document.getElementById("delete-product-select");
    priceSelect.innerHTML = "";
    delSelect.innerHTML = "";
    data.products.forEach((p, idx) => {
        const cat = formatCategoryLabel(p.category_label);
        const priceLabel = p.current_price !== null ? `R$ ${Number(p.current_price).toFixed(2)}` : "Price Not Set";
        const refWord = p.item_ref_count === 1 ? "order" : "orders";
        const text = `Product #${idx + 1} — ${cat} (${priceLabel}, ${p.item_ref_count} ${refWord})`;

        const opt1 = document.createElement("option");
        opt1.value = p.product_id;
        opt1.textContent = text;
        priceSelect.appendChild(opt1);

        const opt2 = document.createElement("option");
        opt2.value = p.product_id;
        opt2.textContent = text;
        delSelect.appendChild(opt2);
    });

    // Orders & Statuses (clean Title Case, no hex IDs)
    const orderSelect = document.getElementById("status-order-select");
    orderSelect.innerHTML = "";
    data.orders.forEach((o, idx) => {
        const opt = document.createElement("option");
        opt.value = o.order_id;
        const city = formatCategoryLabel(o.customer_city);
        const status = formatCategoryLabel(o.order_status);
        opt.textContent = `Order #${idx + 1} — ${city}, ${o.customer_state} (${status})`;
        orderSelect.appendChild(opt);
    });

    fillSimpleSelect("order-status-select", data.allowed_order_statuses, "created");
    fillSimpleSelect("new-order-status", data.allowed_order_statuses, "shipped");
    fillSimpleSelect("order-payment-type", data.allowed_payment_types, "credit_card");
    fillSimpleSelect("order-packaging", data.allowed_packaging, "recycled");
    fillSimpleSelect("order-shipping-mode", data.allowed_shipping_modes, "standard");

    // Explorer tables
    const tableSelect = document.getElementById("explorer-table");
    if (tableSelect.options.length === 0) {
        data.explorer_tables.forEach((t) => {
            const opt = document.createElement("option");
            opt.value = t.name;
            opt.textContent = t.is_snapshot ? `${t.name} (Stage 2 Snapshot)` : t.name;
            tableSelect.appendChild(opt);
        });
        onExplorerTableChange();
    }
}

function fillSimpleSelect(elementId, values, defaultVal) {
    const el = document.getElementById(elementId);
    el.innerHTML = "";
    values.forEach((val) => {
        const opt = document.createElement("option");
        opt.value = val;
        opt.textContent = val;
        if (val === defaultVal) opt.selected = true;
        el.appendChild(opt);
    });
}

function addOrderItemRow() {
    if (!manageOptions) return;
    const container = document.getElementById("order-items-container");
    const row = document.createElement("div");
    row.className = "item-row params-grid";

    const prodSelect = document.createElement("select");
    prodSelect.className = "item-product";
    manageOptions.products.forEach((p, idx) => {
        const opt = document.createElement("option");
        opt.value = p.product_id;
        opt.dataset.price = p.current_price !== null ? p.current_price : "";
        opt.textContent = `Product #${idx + 1} — ${formatCategoryLabel(p.category_label)}`;
        prodSelect.appendChild(opt);
    });

    const sellerSelect = document.createElement("select");
    sellerSelect.className = "item-seller";
    manageOptions.sellers.forEach((s, idx) => {
        const opt = document.createElement("option");
        opt.value = s.seller_id;
        opt.textContent = `Seller #${idx + 1} — ${formatCategoryLabel(s.seller_city)}, ${s.seller_state} (${s.items_sold} sold)`;
        sellerSelect.appendChild(opt);
    });

    const priceInput = document.createElement("input");
    priceInput.type = "number";
    priceInput.step = "0.01";
    priceInput.min = "0";
    priceInput.required = true;
    priceInput.className = "item-price";
    priceInput.placeholder = "Price (BRL)";
    priceInput.value = prodSelect.selectedOptions[0]?.dataset.price || "59.90";

    prodSelect.addEventListener("change", () => {
        const preset = prodSelect.selectedOptions[0]?.dataset.price;
        if (preset) priceInput.value = preset;
    });

    const freightInput = document.createElement("input");
    freightInput.type = "number";
    freightInput.step = "0.01";
    freightInput.min = "0";
    freightInput.required = true;
    freightInput.className = "item-freight";
    freightInput.placeholder = "Freight (BRL)";
    freightInput.value = "15.00";

    const removeBtn = document.createElement("button");
    removeBtn.type = "button";
    removeBtn.className = "btn btn-secondary";
    removeBtn.textContent = "Remove";
    removeBtn.addEventListener("click", () => {
        if (container.children.length > 1) row.remove();
    });

    row.appendChild(wrapField("Product", prodSelect));
    row.appendChild(wrapField("Seller", sellerSelect));
    row.appendChild(wrapField("Price (BRL)", priceInput));
    row.appendChild(wrapField("Freight (BRL)", freightInput));
    row.appendChild(wrapField("Action", removeBtn));
    container.appendChild(row);
}

function wrapField(labelText, control) {
    const div = document.createElement("div");
    div.className = "param-field";
    const label = document.createElement("label");
    label.textContent = labelText;
    div.appendChild(label);
    div.appendChild(control);
    return div;
}

async function handleAddCustomer(event) {
    event.preventDefault();
    const payload = {
        customer_city: document.getElementById("cust-city").value.trim(),
        customer_state: document.getElementById("cust-state").value.trim().toUpperCase(),
        customer_zip_code_prefix: document.getElementById("cust-zip").value.trim(),
    };
    const res = await fetch("/api/customers", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
    });
    const data = await res.json();
    showFeedback(res.ok, data.message || data.error, data.transaction_status, data.statements_executed || []);
    if (res.ok) {
        event.target.reset();
        loadManageOptions();
    }
}

async function handleAddProduct(event) {
    event.preventDefault();
    const payload = {
        product_category_name: document.getElementById("prod-category").value,
        current_price: document.getElementById("prod-price").value,
        product_weight_g: document.getElementById("prod-weight").value,
        product_length_cm: document.getElementById("prod-length").value,
        product_height_cm: document.getElementById("prod-height").value,
        product_width_cm: document.getElementById("prod-width").value,
        product_photos_qty: document.getElementById("prod-photos").value,
    };
    const res = await fetch("/api/products", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
    });
    const data = await res.json();
    showFeedback(res.ok, data.message || data.error, data.transaction_status, data.statements_executed || []);
    if (res.ok) {
        event.target.reset();
        loadManageOptions();
    }
}

async function handleUpdatePrice(event) {
    event.preventDefault();
    const productId = document.getElementById("price-product-select").value;
    const newPrice = document.getElementById("new-product-price").value;
    const res = await fetch(`/api/products/${encodeURIComponent(productId)}/price`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ current_price: newPrice }),
    });
    const data = await res.json();
    showFeedback(res.ok, data.message || data.error, data.transaction_status, data.statements_executed || []);
    if (res.ok) loadManageOptions();
}

async function handleDeleteProduct(event) {
    event.preventDefault();
    const selectEl = document.getElementById("delete-product-select");
    const productId = selectEl.value;
    const confirmed = window.confirm(`Are you sure you want to delete product ${productId}?`);
    if (!confirmed) return;

    const res = await fetch(`/api/products/${encodeURIComponent(productId)}`, { method: "DELETE" });
    const data = await res.json();
    showFeedback(res.ok, data.message || data.error, data.transaction_status, data.statements_executed || []);
    if (res.ok) loadManageOptions();
}

async function handlePlaceOrder(event) {
    event.preventDefault();
    const items = [];
    document.querySelectorAll("#order-items-container .item-row").forEach((row) => {
        items.push({
            product_id: row.querySelector(".item-product").value,
            seller_id: row.querySelector(".item-seller").value,
            price: row.querySelector(".item-price").value,
            freight_value: row.querySelector(".item-freight").value,
        });
    });

    const payload = {
        customer_id: document.getElementById("order-customer-select").value,
        order_status: document.getElementById("order-status-select").value,
        payment_type: document.getElementById("order-payment-type").value,
        payment_installments: document.getElementById("order-installments").value,
        packaging_type: document.getElementById("order-packaging").value,
        shipping_mode: document.getElementById("order-shipping-mode").value,
        items,
    };

    const res = await fetch("/api/orders", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
    });
    const data = await res.json();
    showFeedback(res.ok, data.message || data.error, data.transaction_status, data.statements_executed || []);
    if (res.ok) loadManageOptions();
}

async function handleUpdateOrderStatus(event) {
    event.preventDefault();
    const orderId = document.getElementById("status-order-select").value;
    const newStatus = document.getElementById("new-order-status").value;
    const res = await fetch(`/api/orders/${encodeURIComponent(orderId)}/status`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ order_status: newStatus }),
    });
    const data = await res.json();
    showFeedback(res.ok, data.message || data.error, data.transaction_status, data.statements_executed || []);
    if (res.ok) loadManageOptions();
}

function showFeedback(ok, message, txStatus, statements) {
    const card = document.getElementById("tx-feedback-card");
    const badge = document.getElementById("tx-status-badge");
    const msgEl = document.getElementById("tx-message");
    const sqlEl = document.getElementById("tx-sql-box");

    card.classList.remove("hidden");
    badge.textContent = txStatus || (ok ? "COMMITTED" : "ROLLED BACK");
    badge.className = ok ? "pill pill-ok" : "pill pill-error";
    msgEl.textContent = message;
    msgEl.className = ok ? "meta-line" : "meta-line error-text";

    if (statements && statements.length > 0) {
        sqlEl.textContent = statements
            .map((s, idx) => `-- Statement ${idx + 1}\n${s.sql}\n-- Params: ${JSON.stringify(s.params)}`)
            .join("\n\n");
        sqlEl.classList.remove("hidden");
    } else {
        sqlEl.textContent = txStatus === "ROLLED BACK"
            ? "-- Transaction rolled back (database error or validation failure)."
            : "-- No SQL statements executed (blocked by input validation).";
    }
    if (typeof window.showToast === "function") {
        window.showToast(message, ok ? "success" : "error");
    }
    card.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function onExplorerTableChange() {
    if (!manageOptions) return;
    const tableName = document.getElementById("explorer-table").value;
    const cfg = manageOptions.explorer_tables.find((t) => t.name === tableName);
    if (!cfg) return;

    const sortEl = document.getElementById("explorer-sort-by");
    sortEl.innerHTML = "";
    cfg.columns.forEach((col) => {
        const opt = document.createElement("option");
        opt.value = col;
        opt.textContent = col;
        sortEl.appendChild(opt);
    });

    const warnEl = document.getElementById("snapshot-warning");
    warnEl.classList.toggle("hidden", !cfg.is_snapshot);
}

async function loadExplorerPage(page) {
    const tableName = document.getElementById("explorer-table").value;
    const search = document.getElementById("explorer-search").value.trim();
    const sortBy = document.getElementById("explorer-sort-by").value;
    const sortDir = document.getElementById("explorer-sort-dir").value;
    const pageSize = document.getElementById("explorer-page-size").value;

    const params = new URLSearchParams({ search, sort_by: sortBy, sort_dir: sortDir, page, page_size: pageSize });
    const res = await fetch(`/api/tables/${encodeURIComponent(tableName)}?${params.toString()}`);
    const data = await res.json();

    const metaEl = document.getElementById("explorer-meta");
    const wrapEl = document.getElementById("explorer-table-wrap");
    const sqlBox = document.getElementById("explorer-sql-box");

    if (!res.ok) {
        metaEl.innerHTML = `<span class="error-text">${escapeHtml(data.error || "Failed to load table")}</span>`;
        wrapEl.innerHTML = "";
        return;
    }

    explorerState = { page: data.page, totalPages: data.total_pages };
    sqlBox.textContent = `${data.sql_executed}\n\n-- Params: ${JSON.stringify(data.params)}`;
    metaEl.textContent = `Showing ${data.rows.length} of ${data.total_rows.toLocaleString()} total rows`;
    document.getElementById("explorer-page-info").textContent = `Page ${data.page} of ${data.total_pages}`;
    document.getElementById("explorer-prev-btn").disabled = data.page <= 1;
    document.getElementById("explorer-next-btn").disabled = data.page >= data.total_pages;

    renderTable(wrapEl, data.columns, data.rows);
}

function renderTable(container, columns, rows) {
    if (!rows || rows.length === 0) {
        container.innerHTML = `<p class="muted">No matching rows found.</p>`;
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
