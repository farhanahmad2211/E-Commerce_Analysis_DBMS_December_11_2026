/* Shared UI/UX utilities: Theme, Toasts, SQL Copy & Syntax Highlighting */

(function () {
    const saved = localStorage.getItem("theme") || "light";
    document.documentElement.setAttribute("data-theme", saved);

    document.addEventListener("DOMContentLoaded", () => {
        initThemeToggle();
        initCopySqlButtons();
    });
})();

function initThemeToggle() {
    const btn = document.getElementById("theme-toggle-btn");
    if (!btn) return;

    const syncBtn = (theme) => {
        btn.setAttribute("aria-label", theme === "dark" ? "Switch to light mode" : "Switch to dark mode");
        btn.innerHTML =
            theme === "dark"
                ? `<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="5"/><path d="M12 1v2M12 21v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42M1 12h2M21 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42"/></svg><span>Light</span>`
                : `<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg><span>Dark</span>`;
    };

    syncBtn(document.documentElement.getAttribute("data-theme") || "light");

    btn.addEventListener("click", () => {
        const current = document.documentElement.getAttribute("data-theme") || "light";
        const next = current === "dark" ? "light" : "dark";
        document.documentElement.setAttribute("data-theme", next);
        localStorage.setItem("theme", next);
        syncBtn(next);
        document.dispatchEvent(new CustomEvent("themechange", { detail: { theme: next } }));
    });
}

function initCopySqlButtons() {
    document.querySelectorAll("pre.sql-box").forEach((pre) => {
        if (pre.dataset.copyEnhanced) return;
        pre.dataset.copyEnhanced = "true";

        const wrapper = document.createElement("div");
        wrapper.className = "sql-editor-wrap";
        pre.parentNode.insertBefore(wrapper, pre);
        wrapper.appendChild(pre);

        const copyBtn = document.createElement("button");
        copyBtn.type = "button";
        copyBtn.className = "sql-copy-btn";
        copyBtn.textContent = "Copy SQL";
        copyBtn.addEventListener("click", async () => {
            try {
                await navigator.clipboard.writeText(pre.textContent || "");
                copyBtn.textContent = "Copied!";
                setTimeout(() => (copyBtn.textContent = "Copy SQL"), 1500);
            } catch {
                copyBtn.textContent = "Failed";
            }
        });
        wrapper.appendChild(copyBtn);
    });
}

window.showToast = function (message, type = "info") {
    let container = document.getElementById("toast-container");
    if (!container) {
        container = document.createElement("div");
        container.id = "toast-container";
        document.body.appendChild(container);
    }
    const toast = document.createElement("div");
    toast.className = `toast toast-${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => {
        toast.classList.add("toast-hide");
        setTimeout(() => toast.remove(), 220);
    }, 3200);
};
