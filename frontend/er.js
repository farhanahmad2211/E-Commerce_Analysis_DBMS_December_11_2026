/* Stage 6: Custom SVG Interactive ER Diagram */

const SVG_NS = "http://www.w3.org/2000/svg";
const DEFAULT_POSITIONS = {
    categories: { x: 30, y: 30 },
    products: { x: 30, y: 210 },
    sellers: { x: 30, y: 470 },
    order_items: { x: 320, y: 310 },
    customers: { x: 640, y: 30 },
    orders: { x: 640, y: 220 },
    payments: { x: 930, y: 60 },
    reviews: { x: 930, y: 250 },
    shipping_sustainability: { x: 930, y: 460 },
};

let erSchema = null;
let positions = {};
let zoomScale = 1.0;
let selectedEntity = null;
let activeRelConstraint = null;

document.addEventListener("DOMContentLoaded", () => {
    setupPlaceholderNav();
    loadErSchema();

    document.addEventListener("themechange", () => {
        if (erSchema) renderErDiagram();
    });

    document.getElementById("zoom-in-btn").addEventListener("click", () => {
        zoomScale = Math.min(1.6, zoomScale + 0.12);
        applyZoom();
    });
    document.getElementById("zoom-out-btn").addEventListener("click", () => {
        zoomScale = Math.max(0.55, zoomScale - 0.12);
        applyZoom();
    });
    document.getElementById("reset-layout-btn").addEventListener("click", () => {
        zoomScale = 1.0;
        positions = JSON.parse(JSON.stringify(DEFAULT_POSITIONS));
        selectedEntity = null;
        renderErDiagram();
    });
    document.getElementById("er-run-rel-btn").addEventListener("click", runSelectedRelationshipQuery);
});

function initTheme() {
    const saved = localStorage.getItem("theme") || "light";
    applyTheme(saved);
    document.getElementById("theme-toggle-btn").addEventListener("click", () => {
        const current = document.documentElement.getAttribute("data-theme") || "light";
        const next = current === "dark" ? "light" : "dark";
        applyTheme(next);
        localStorage.setItem("theme", next);
        if (erSchema) renderErDiagram();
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

async function loadErSchema() {
    const res = await fetch("/api/er/schema");
    const data = await res.json();
    if (!res.ok) return;
    erSchema = data;
    positions = JSON.parse(JSON.stringify(DEFAULT_POSITIONS));
    renderErDiagram();
    renderAuxiliaryButtons();
}

function applyZoom() {
    const vp = document.getElementById("er-viewport");
    vp.setAttribute("transform", `scale(${zoomScale})`);
}

function getBoxSize(entity) {
    const width = 235;
    const height = 34 + entity.columns.length * 19 + 8;
    return { width, height };
}

function renderErDiagram() {
    const vp = document.getElementById("er-viewport");
    vp.innerHTML = "";
    applyZoom();

    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
    const boxFill = isDark ? "#1e293b" : "#ffffff";
    const headerFill = isDark ? "#0f172a" : "#1e293b";
    const textFill = isDark ? "#f1f5f9" : "#1f2937";
    const borderStroke = isDark ? "#475569" : "#cbd5e1";

    const relGroup = document.createElementNS(SVG_NS, "g");
    const entGroup = document.createElementNS(SVG_NS, "g");
    vp.appendChild(relGroup);
    vp.appendChild(entGroup);

    const entityMap = {};
    erSchema.entities.forEach((e) => {
        entityMap[e.name] = e;
        if (!positions[e.name]) positions[e.name] = { x: 60, y: 60 };
    });

    const fkColsByTable = {};
    erSchema.relationships.forEach((r) => {
        fkColsByTable[r.from_table] = fkColsByTable[r.from_table] || new Set();
        fkColsByTable[r.from_table].add(r.from_column);
    });

    // Draw relationship lines
    erSchema.relationships.forEach((rel) => {
        const fromEnt = entityMap[rel.from_table];
        const toEnt = entityMap[rel.to_table];
        if (!fromEnt || !toEnt) return;

        const p1 = positions[rel.from_table];
        const p2 = positions[rel.to_table];
        const s1 = getBoxSize(fromEnt);
        const s2 = getBoxSize(toEnt);

        const x1 = p1.x + s1.width / 2;
        const y1 = p1.y + s1.height / 2;
        const x2 = p2.x + s2.width / 2;
        const y2 = p2.y + s2.height / 2;

        const line = document.createElementNS(SVG_NS, "line");
        line.setAttribute("x1", x1);
        line.setAttribute("y1", y1);
        line.setAttribute("x2", x2);
        line.setAttribute("y2", y2);
        const isRelated = selectedEntity && (rel.from_table === selectedEntity || rel.to_table === selectedEntity);
        line.setAttribute("class", isRelated ? "er-rel-line highlighted" : "er-rel-line");
        line.addEventListener("click", (ev) => {
            ev.stopPropagation();
            showRelationshipDetails(rel);
        });
        relGroup.appendChild(line);

        const label = document.createElementNS(SVG_NS, "text");
        label.setAttribute("x", (x1 + x2) / 2);
        label.setAttribute("y", (y1 + y2) / 2 - 6);
        label.setAttribute("text-anchor", "middle");
        label.setAttribute("font-size", "11");
        label.setAttribute("font-weight", "bold");
        label.setAttribute("fill", isRelated ? "#2563eb" : textFill);
        label.textContent = rel.optional_child ? `${rel.cardinality} (0..1)` : rel.cardinality;
        relGroup.appendChild(label);
    });

    // Draw entity boxes
    erSchema.entities.forEach((entity) => {
        const pos = positions[entity.name];
        const size = getBoxSize(entity);
        const g = document.createElementNS(SVG_NS, "g");
        g.setAttribute("class", "er-entity-group");
        g.setAttribute("transform", `translate(${pos.x}, ${pos.y})`);

        const isHighlighted =
            selectedEntity === entity.name ||
            erSchema.relationships.some(
                (r) =>
                    (r.from_table === selectedEntity && r.to_table === entity.name) ||
                    (r.to_table === selectedEntity && r.from_table === entity.name)
            );

        const rect = document.createElementNS(SVG_NS, "rect");
        rect.setAttribute("width", size.width);
        rect.setAttribute("height", size.height);
        rect.setAttribute("rx", 6);
        rect.setAttribute("fill", boxFill);
        rect.setAttribute("stroke", isHighlighted ? "#2563eb" : borderStroke);
        rect.setAttribute("stroke-width", isHighlighted ? "2.5" : "1.5");
        g.appendChild(rect);

        const hdr = document.createElementNS(SVG_NS, "rect");
        hdr.setAttribute("width", size.width);
        hdr.setAttribute("height", 28);
        hdr.setAttribute("rx", 6);
        hdr.setAttribute("fill", selectedEntity === entity.name ? "#2563eb" : headerFill);
        g.appendChild(hdr);

        const title = document.createElementNS(SVG_NS, "text");
        title.setAttribute("x", 10);
        title.setAttribute("y", 19);
        title.setAttribute("fill", "#ffffff");
        title.setAttribute("font-size", "12.5");
        title.setAttribute("font-weight", "bold");
        title.textContent = entity.name;
        g.appendChild(title);

        const pkSet = new Set(entity.primary_key);
        const fkSet = fkColsByTable[entity.name] || new Set();

        entity.columns.forEach((col, idx) => {
            const txt = document.createElementNS(SVG_NS, "text");
            txt.setAttribute("x", 10);
            txt.setAttribute("y", 46 + idx * 19);
            txt.setAttribute("font-size", "11");
            txt.setAttribute("fill", textFill);

            const badges = [];
            if (pkSet.has(col.name)) badges.push("PK");
            if (fkSet.has(col.name)) badges.push("FK");
            const prefix = badges.length ? `[${badges.join(",")}] ` : "";
            txt.textContent = `${prefix}${col.name} : ${col.type}`;
            g.appendChild(txt);
        });

        enableDrag(g, entity.name);
        g.addEventListener("click", () => {
            selectedEntity = entity.name;
            renderErDiagram();
            showEntityDetails(entity);
        });
        entGroup.appendChild(g);
    });
}

function enableDrag(groupEl, tableName) {
    let dragging = false;
    let startX = 0;
    let startY = 0;
    let origX = 0;
    let origY = 0;

    groupEl.addEventListener("mousedown", (e) => {
        dragging = true;
        startX = e.clientX;
        startY = e.clientY;
        origX = positions[tableName].x;
        origY = positions[tableName].y;
    });

    window.addEventListener("mousemove", (e) => {
        if (!dragging) return;
        const dx = (e.clientX - startX) / zoomScale;
        const dy = (e.clientY - startY) / zoomScale;
        positions[tableName] = { x: Math.max(0, origX + dx), y: Math.max(0, origY + dy) };
        renderErDiagram();
    });

    window.addEventListener("mouseup", () => {
        dragging = false;
    });
}

function renderAuxiliaryButtons() {
    const wrap = document.getElementById("aux-buttons");
    wrap.innerHTML = "";
    (erSchema.auxiliary || []).forEach((obj) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn btn-secondary";
        btn.textContent = `${obj.name} (${obj.table_type})`;
        btn.addEventListener("click", () => showEntityDetails(obj));
        wrap.appendChild(btn);
    });
}

async function showEntityDetails(entity) {
    activeRelConstraint = null;
    const card = document.getElementById("er-details-card");
    const runBtn = document.getElementById("er-run-rel-btn");
    const body = document.getElementById("er-details-body");
    const sqlBox = document.getElementById("er-sql-box");
    const metaEl = document.getElementById("er-sample-meta");
    const wrapEl = document.getElementById("er-sample-wrap");

    card.classList.remove("hidden");
    runBtn.classList.add("hidden");
    document.getElementById("er-details-title").textContent = `Entity: ${entity.name} (${entity.table_type})`;

    const checksHtml = entity.checks.length
        ? entity.checks.map((c) => `<li><code>${escapeHtml(c.name)}</code>: <code>${escapeHtml(c.clause)}</code></li>`).join("")
        : "<li>None</li>";

    body.innerHTML = `
        <p><strong>Primary Key:</strong> ${entity.primary_key.join(", ") || "None"} |
           <strong>Unique Columns:</strong> ${entity.unique_columns.join(", ") || "None"}</p>
        <p><strong>CHECK Constraints:</strong></p>
        <ul>${checksHtml}</ul>
    `;

    metaEl.textContent = "Loading 5 sample rows from MySQL...";
    wrapEl.innerHTML = "";
    const res = await fetch(`/api/er/sample/${encodeURIComponent(entity.name)}`);
    const data = await res.json();
    if (!res.ok) {
        metaEl.innerHTML = `<span class="error-text">${escapeHtml(data.error)}</span>`;
        return;
    }

    sqlBox.textContent = `${data.sql_executed}\n-- Params: ${JSON.stringify(data.params)}`;
    sqlBox.classList.remove("hidden");
    metaEl.textContent = `Showing ${data.rows.length} sample rows (${data.runtime_ms} ms)`;
    renderTable(wrapEl, data.columns, data.rows);
}

function showRelationshipDetails(rel) {
    activeRelConstraint = rel.constraint_name;
    const card = document.getElementById("er-details-card");
    const runBtn = document.getElementById("er-run-rel-btn");
    const body = document.getElementById("er-details-body");
    const sqlBox = document.getElementById("er-sql-box");

    card.classList.remove("hidden");
    runBtn.classList.remove("hidden");
    document.getElementById("er-details-title").textContent = `Relationship: ${rel.from_table} -> ${rel.to_table}`;
    body.innerHTML = `
        <p><strong>Constraint:</strong> <code>${escapeHtml(rel.constraint_name)}</code> |
           <strong>Cardinality:</strong> ${escapeHtml(rel.cardinality)} ${rel.optional_child ? "(Optional / Nullable FK)" : "(Mandatory)"}</p>
        <p><strong>JOIN Condition:</strong> <code>${escapeHtml(rel.join_condition)}</code></p>
    `;
    sqlBox.textContent = `SELECT c.*, p.*\nFROM \`${rel.from_table}\` c\nINNER JOIN \`${rel.to_table}\` p\n    ON c.\`${rel.from_column}\` = p.\`${rel.to_column}\`\nLIMIT 10;`;
    sqlBox.classList.remove("hidden");
    document.getElementById("er-sample-meta").textContent = "Click 'Run Sample JOIN Query' to execute.";
    document.getElementById("er-sample-wrap").innerHTML = "";
}

async function runSelectedRelationshipQuery() {
    if (!activeRelConstraint) return;
    const metaEl = document.getElementById("er-sample-meta");
    const wrapEl = document.getElementById("er-sample-wrap");
    const sqlBox = document.getElementById("er-sql-box");
    metaEl.textContent = "Running JOIN query...";

    const res = await fetch("/api/er/relationship", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ constraint_name: activeRelConstraint }),
    });
    const data = await res.json();
    if (!res.ok) {
        metaEl.innerHTML = `<span class="error-text">${escapeHtml(data.error)}</span>`;
        return;
    }

    sqlBox.textContent = `${data.sql_executed}\n-- Params: ${JSON.stringify(data.params)}`;
    metaEl.textContent = `Returned ${data.rows.length} joined rows (${data.runtime_ms} ms)`;
    renderTable(wrapEl, data.columns, data.rows);
}

function renderTable(container, columns, rows) {
    if (!rows || rows.length === 0) {
        container.innerHTML = `<p class="muted">No rows found.</p>`;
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
