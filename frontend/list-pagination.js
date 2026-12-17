(function() {
  "use strict";
  function install() {
    (() => {
      const SIZE = 100, states = /* @__PURE__ */ new Map(), mounted = /* @__PURE__ */ new Map();
      let queued = false;
      const excluded = ".contract-original,.contract-original-dialog,.el-overlay,dialog,.modal,.mask,.sheet,.offline-modal,.offline-overlay,.history-modal,#sheet,#overlay,#historyOverlay";
      function keyFor(table) {
        return table.id || table.tBodies[0]?.id || table.getAttribute("aria-label") || table.dataset.columnKey || table.closest("[id]")?.id;
      }
      function update(table) {
        if (table.hasAttribute("data-vue-owned") || table.dataset.pagination === "server" || table.dataset.paymentTable) {
          const entry2 = mounted.get(table);
          if (entry2) {
            entry2.nav.remove();
            mounted.delete(table);
          }
          return;
        }
        if (!table.tHead?.rows[0] || table.closest(excluded)) return;
        const key = keyFor(table);
        if (!key) return;
        const rows = [...table.tBodies].flatMap((b) => [...b.rows]).filter((r) => ![...r.cells].some((c) => c.colSpan > 1));
        let state = states.get(key);
        if (!state) {
          state = { page: 1 };
          states.set(key, state);
        }
        let entry = mounted.get(table);
        if (!entry) {
          const nav2 = document.createElement("nav");
          nav2.className = "platform-pagination";
          nav2.setAttribute("aria-label", "列表分页");
          nav2.innerHTML = '<span class="platform-page-count" role="status"></span><button type="button" data-page-prev>上一页</button><button type="button" data-page-next>下一页</button>';
          entry = { nav: nav2, state };
          mounted.set(table, entry);
          const go = (page) => {
            state.page = page;
            table.dataset.pageScroll = "1";
            refresh(table);
          };
          nav2.querySelector("[data-page-prev]").onclick = () => go(state.page - 1);
          nav2.querySelector("[data-page-next]").onclick = () => go(state.page + 1);
        }
        const { nav } = entry, pages = Math.max(1, Math.ceil(rows.length / SIZE));
        const schema = [...table.tHead.rows[0].cells].map((c) => c.dataset.columnKey || c.textContent.trim()).sort().join("|");
        if (state.schema && state.schema !== schema) state.page = 1;
        state.schema = schema;
        state.page = Math.max(1, Math.min(state.page, pages));
        const changed = entry.page !== state.page || entry.total !== rows.length || entry.firstRow !== rows[0] || entry.lastRow !== rows.at(-1);
        Object.assign(entry, { page: state.page, total: rows.length, firstRow: rows[0], lastRow: rows.at(-1) });
        const start = (state.page - 1) * SIZE, end = start + SIZE;
        rows.forEach((row, i) => {
          const hidden = i < start || i >= end;
          if (row.classList.contains("platform-page-hidden") !== hidden) row.classList.toggle("platform-page-hidden", hidden);
        });
        const cards = table.closest("#orders")?.querySelectorAll(".order-cards>.order");
        cards?.forEach((card, i) => {
          const hidden = i < start || i >= end;
          if (card.classList.contains("platform-page-hidden") !== hidden) card.classList.toggle("platform-page-hidden", hidden);
        });
        const cardView = cards?.length && getComputedStyle(table).display === "none";
        const shell = table.closest(".platform-table-shell");
        if (shell && !cardView) {
          const dock = shell.querySelector(".platform-table-dock") || shell;
          if (nav.parentElement !== dock) dock.append(nav);
        } else {
          const anchor = cardView ? table.closest("#orders").querySelector(".order-cards") : table;
          if (nav.previousElementSibling !== anchor) anchor.after(nav);
        }
        const text = `第 ${state.page} / ${pages} 页`;
        if (nav.firstElementChild.textContent !== text) nav.firstElementChild.textContent = text;
        nav.querySelector("[data-page-prev]").disabled = state.page === 1;
        nav.querySelector("[data-page-next]").disabled = state.page === pages;
        return changed;
      }
      function refresh(table) {
        if (update(table)) table.dispatchEvent(new CustomEvent("platform:pagechange", { bubbles: true }));
      }
      const collections = /* @__PURE__ */ new Map();
      function pageCollection(container) {
        const items = [...container.children].filter((x) => x.matches("details.audit-item,.person"));
        let entry = collections.get(container);
        if (!entry) {
          const nav = document.createElement("nav");
          nav.className = "platform-pagination";
          nav.setAttribute("aria-label", "列表分页");
          nav.innerHTML = '<span role="status"></span><button type="button">上一页</button><button type="button">下一页</button>';
          entry = { nav, page: 1 };
          collections.set(container, entry);
          const buttons2 = nav.querySelectorAll("button");
          buttons2[0].onclick = () => {
            entry.page--;
            pageCollection(container);
            container.scrollIntoView({ block: "start" });
          };
          buttons2[1].onclick = () => {
            entry.page++;
            pageCollection(container);
            container.scrollIntoView({ block: "start" });
          };
        }
        const pages = Math.max(1, Math.ceil(items.length / SIZE));
        entry.page = Math.max(1, Math.min(entry.page, pages));
        items.forEach((item, i) => item.classList.toggle("platform-page-hidden", i < (entry.page - 1) * SIZE || i >= entry.page * SIZE));
        if (entry.nav.previousElementSibling !== container) container.after(entry.nav);
        entry.nav.firstChild.textContent = `第 ${entry.page} / ${pages} 页`;
        const buttons = entry.nav.querySelectorAll("button");
        buttons[0].disabled = entry.page === 1;
        buttons[1].disabled = entry.page === pages;
      }
      function scan() {
        queued = false;
        observer.disconnect();
        for (const [table, entry] of mounted) if (!table.isConnected) {
          entry.nav.remove();
          mounted.delete(table);
        }
        document.querySelectorAll("table").forEach(refresh);
        for (const [container, entry] of collections) if (!container.isConnected) {
          entry.nav.remove();
          collections.delete(container);
        }
        document.querySelectorAll("#auditRows,.directory").forEach(pageCollection);
        observer.observe(document.body, { childList: true, subtree: true });
      }
      function schedule() {
        if (!queued) {
          queued = true;
          requestAnimationFrame(scan);
        }
      }
      const observer = new MutationObserver((records) => {
        if (records.some((r) => !r.target.closest?.(".platform-pagination"))) schedule();
      });
      function reset(event) {
        const target = event.target;
        if (target.closest?.(".platform-pagination," + excluded)) return;
        if (event.type === "click" && !target.closest?.("th,.stats,#offlineSummary,[data-off-tab],[data-off-summary]")) return;
        if (target.closest?.("th") && target.closest?.("input,select,textarea")) return;
        if (target.closest?.("td")) return;
        for (const [table, entry] of mounted) if (entry.nav.getClientRects().length) entry.state.page = 1;
        for (const [container, entry] of collections) if (container.getClientRects().length) entry.page = 1;
        schedule();
      }
      for (const type of ["input", "change", "click"]) document.addEventListener(type, reset, true);
      window.addEventListener("resize", schedule, { passive: true });
      window.ListPagination = { pageSize: SIZE, refresh: () => scan() };
      scan();
    })();
  }
  install();
})();
