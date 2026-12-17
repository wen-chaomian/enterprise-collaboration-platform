(function() {
  "use strict";
  function install() {
    window.ListSort = (() => {
      const collator = new Intl.Collator("zh-CN", { numeric: true, sensitivity: "base" });
      const clean = (v) => String(v ?? "").normalize("NFKC").trim().replace(/\s+/g, " ").toLowerCase();
      const compare = (a, b) => {
        a = clean(a);
        b = clean(b);
        return !a || !b ? a ? -1 : b ? 1 : 0 : collator.compare(a, b);
      };
      const recent = (a, b) => {
        const av = a.updated_at || a.updatedAt || a.created_at || a.createdAt || "", bv = b.updated_at || b.updatedAt || b.created_at || b.createdAt || "";
        if (!av && !bv) return 0;
        return (!clean(av) || !clean(bv) ? compare(av, bv) : -compare(av, bv)) || compare(b.id, a.id);
      };
      const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
      function create(fields, changed = () => {
      }) {
        const rules = [];
        function toggle(key) {
          const f = fields[key];
          if (!f) return;
          const i = rules.findIndex((r2) => r2.key === key), r = rules[i];
          if (!r) rules.splice(0, rules.length, { key, direction: f.time ? "desc" : "asc" });
          else if (f.time && r.direction === "desc") r.direction = "asc";
          else rules.splice(i, 1);
          changed();
        }
        function header(key) {
          const f = fields[key], i = rules.findIndex((r2) => r2.key === key), r = rules[i];
          return `<button type="button" class="list-sort-button${r ? " is-sorted" : ""}" data-list-sort="${esc(key)}" aria-pressed="${!!r}" title="${r ? "当前排序；" : ""}${f.time ? "降序、升序、取消；默认按最新操作时间排列" : "相同及相近内容集中排列，再次点击取消"}">${esc(f.label)} <span aria-hidden="true">${f.time ? `<span class="${r?.direction === "asc" ? "active-direction" : ""}">↑</span><span class="${r?.direction === "desc" ? "active-direction" : ""}">↓</span>` : "↓"}</span></button>`;
        }
        function paint(root) {
          for (const th of root.querySelectorAll("thead th")) {
            let keys = th.dataset.listSortKeys;
            if (!keys) {
              const text = th.textContent.trim();
              keys = Object.keys(fields).filter((k) => fields[k].column === text || !fields[k].column && fields[k].label === text).join(",");
              if (keys) th.dataset.listSortKeys = keys;
            }
            if (!keys) continue;
            const html = keys.split(",").map(header).join(" / ");
            if (th.innerHTML !== html) th.innerHTML = html;
            const active = keys.split(",").map((k) => rules.find((r) => r.key === k)).filter(Boolean);
            th.setAttribute("aria-sort", active.length ? rules.length > 1 || !fields[active[0].key].time ? "other" : active[0].direction === "asc" ? "ascending" : "descending" : "none");
          }
        }
        function bind(root) {
          root.addEventListener("click", (e) => {
            const b = e.target.closest("[data-list-sort]");
            if (b && root.contains(b)) {
              e.preventDefault();
              toggle(b.dataset.listSort);
            }
          });
          paint(root);
        }
        function sort(rows, fallback = recent) {
          return [...rows].sort((a, b) => {
            for (const r of rules) {
              const f = fields[r.key], av = f.value ? f.value(a) : a[r.key], bv = f.value ? f.value(b) : b[r.key];
              if (!clean(av) || !clean(bv)) {
                const c2 = compare(av, bv);
                if (c2) return c2;
                continue;
              }
              const c = compare(av, bv);
              if (c) return c * (r.direction === "desc" ? -1 : 1);
            }
            return fallback(a, b);
          });
        }
        return { rules, toggle, header, paint, bind, sort, json: () => JSON.stringify(rules), reset() {
          rules.length = 0;
        }, remove(key) {
          const i = rules.findIndex((r) => r.key === key);
          if (i >= 0) rules.splice(i, 1);
        } };
      }
      const style = document.createElement("style");
      style.textContent = ".list-sort-button{border:0!important;background:transparent!important;padding:0!important;color:inherit!important;font:inherit!important;cursor:pointer;white-space:nowrap}.list-sort-button.is-sorted{color:#1769e0!important}.list-sort-button .active-direction{font-weight:800;text-decoration:underline}";
      document.head.append(style);
      return { create, compare, recent };
    })();
  }
  install();
})();
