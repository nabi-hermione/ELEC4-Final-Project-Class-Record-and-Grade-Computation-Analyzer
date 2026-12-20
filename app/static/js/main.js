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

    /** Fill a <select> with the signed-in instructor's classes. */
    async function classPicker(select, onChange) {
        const classes = await api("/api/classes");
        if (!classes.length) {
            select.innerHTML = '<option value="">No classes available</option>';
            select.disabled = true;
            return classes;
        }
        select.disabled = false;
        select.innerHTML = classes.map((c) => `<option value="${c.id}">${esc(c.code)} · ${esc(c.name)}</option>`).join("");
        const saved = localStorage.getItem("classId");
        if (saved && classes.some((c) => String(c.id) === saved)) select.value = saved;
        select.addEventListener("change", () => {
            localStorage.setItem("classId", select.value);
            onChange(Number(select.value));
        });
        onChange(Number(select.value));
        return classes;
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

// Paginate dynamic tables without recreating editable inputs on page changes.
(() => {
    function attachPager(target, label) {
        if (!target) return;
        const anchor = target.closest(".table-wrap") || target.closest("table") || target;
        const nav = document.createElement("nav");
        nav.className = "toolbar";
        nav.style.cssText = "margin-top:14px;justify-content:space-between;font-size:.88rem";
        nav.setAttribute("aria-label", label + " pages");
        nav.innerHTML = `
            <label>Rows per page
                <select class="input input-sm" style="width:auto">
                    <option>10</option><option>25</option><option>50</option>
                </select>
            </label>
            <span role="status" aria-live="polite"></span>
            <div class="toolbar">
                <button type="button" class="btn btn-sm">Previous</button>
                <button type="button" class="btn btn-sm">Next</button>
            </div>`;
        anchor.after(nav);
        const size = nav.querySelector("select");
        const status = nav.querySelector("span");
        const [prev, next] = nav.querySelectorAll("button");
        let rows = [], page = 1;
        function show(requested) {
            const limit = Number(size.value);
            const count = rows.length;
            const pages = Math.max(1, Math.ceil(count / limit));
            page = Math.max(1, Math.min(requested, pages));
            const start = (page - 1) * limit;
            const end = Math.min(start + limit, count);
            rows.forEach((row, i) => { row.hidden = i < start || i >= end; });
            nav.hidden = count <= 10 && limit === 10;
            prev.disabled = page === 1;
            next.disabled = page === pages;
            status.textContent = count ? `${start + 1}–${end} of ${count} · Page ${page} of ${pages}` : "No rows";
        }
        function refresh() {
            const body = target.tagName === "TBODY" ? target : target.querySelector("tbody");
            rows = body ? Array.from(body.rows) : [];
            if (rows.length <= 10) size.value = "10";
            show(1);
        }
        function move(to) {
            show(to);
            if (anchor.getBoundingClientRect().top < 0) anchor.scrollIntoView({block: "start"});
        }
        prev.onclick = () => move(page - 1);
        next.onclick = () => move(page + 1);
        size.onchange = () => move(1);
        // The app replaces direct children on search, class changes and uploads.
        new MutationObserver(refresh).observe(target, {childList: true});
        window.addEventListener("beforeprint", () => rows.forEach(row => { row.hidden = false; }));
        window.addEventListener("afterprint", () => show(page));
        refresh();
    }
    const tables = {
        rows: "Students", risk: "At-risk students", "r-rows": "Computed grades",
        "r-rejected": "Skipped rows", errors: "Pipeline errors"
    };
    for (const [id, label] of Object.entries(tables)) attachPager(document.getElementById(id), label);
})();
