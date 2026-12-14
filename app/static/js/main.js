/* Shared helpers for every signed-in page. Data always comes from our own /api. */
(function () {
    "use strict";

    const csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";

    /** Call our REST API. Throws an Error with the server's message on 4xx/5xx. */
    async function api(path, options = {}) {
        const init = { credentials: "same-origin", headers: {}, ...options };
        if (init.body && !(init.body instanceof FormData)) {
            init.headers["Content-Type"] = "application/json";
            init.body = JSON.stringify(init.body);
        }
        if (init.method && init.method !== "GET") init.headers["X-CSRF-Token"] = csrf;
        let response;
        try {
            response = await fetch(path, init);
        } catch (error) {
            throw new Error("Cannot reach the server. Check your connection and try again.");
        }
        if (response.status === 401) {
            window.location.href = "/login";
            throw new Error("Your session ended. Please sign in again.");
        }
        if (response.status === 204) return null;
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(data.error || `Request failed (${response.status}).`);
        return data;
    }

    /** Escape text before it goes into innerHTML. */
    function esc(value) {
        return String(value ?? "").replace(/[&<>"']/g, (c) => (
            { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
        ));
    }

    const num = (value, digits = 2) => (value === null || value === undefined || value === "")
        ? "—" : Number(value).toFixed(digits);

    function gradePill(grade, remark) {
        const failed = remark === "Failed" || Number(grade) >= 5;
        return `<span class="pill ${failed ? "pill-fail" : "pill-pass"}">${num(grade)}</span>`;
    }

    // Names are stored as "First Last" (last names can have spaces), so show them as stored.
    const splitName = (fullName) => String(fullName || "").trim();

    function state(target, message, kind = "") {
        target.innerHTML = kind
            ? `<div class="alert alert-${kind}">${esc(message)}</div>`
            : `<div class="state">${message === "loading" ? '<span class="spinner"></span> Loading…' : esc(message)}</div>`;
    }

    /** Fill a <select> with the classes that have grades; remembers the choice. */
    async function classPicker(select, onChange) {
        const classes = await api("/api/classes");
        const grades = await api("/api/grades");
        const withGrades = new Set(grades.map((g) => g.class_id));
        const list = classes.filter((c) => withGrades.has(c.id));
        const options = list.length ? list : classes;
        select.innerHTML = options.map((c) => `<option value="${c.id}">${esc(c.code)} · ${esc(c.name)}</option>`).join("");
        const saved = localStorage.getItem("classId");
        if (saved && options.some((c) => String(c.id) === saved)) select.value = saved;
        select.addEventListener("change", () => {
            localStorage.setItem("classId", select.value);
            onChange(Number(select.value));
        });
        onChange(Number(select.value));
        return options;
    }

    // Phone menu
    document.addEventListener("click", (event) => {
        const toggle = event.target.closest("[data-menu-toggle]");
        const sidebar = document.querySelector(".sidebar");
        if (toggle && sidebar) {
            const open = sidebar.classList.toggle("open");
            toggle.setAttribute("aria-expanded", String(open));
        } else if (sidebar?.classList.contains("open") && !event.target.closest(".sidebar")) {
            sidebar.classList.remove("open");
        }
    });

    window.App = { api, esc, num, gradePill, splitName, state, classPicker };
})();
