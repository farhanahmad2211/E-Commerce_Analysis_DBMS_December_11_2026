/* Shared Dark/Light theme handler across all pages using localStorage key 'theme' */

(function () {
    const savedTheme = localStorage.getItem("theme") || "light";
    document.documentElement.setAttribute("data-theme", savedTheme);

    document.addEventListener("DOMContentLoaded", () => {
        const btn = document.getElementById("theme-toggle-btn");
        if (!btn) return;

        const updateLabel = (theme) => {
            btn.textContent = theme === "dark" ? "Light Mode" : "Dark Mode";
        };
        updateLabel(document.documentElement.getAttribute("data-theme") || "light");

        btn.addEventListener("click", () => {
            const current = document.documentElement.getAttribute("data-theme") || "light";
            const next = current === "dark" ? "light" : "dark";
            document.documentElement.setAttribute("data-theme", next);
            localStorage.setItem("theme", next);
            updateLabel(next);
            document.dispatchEvent(new CustomEvent("themechange", { detail: { theme: next } }));
        });
    });
})();
