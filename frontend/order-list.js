(function() {
  "use strict";
  function install() {
    (() => {
      if (typeof MutationObserver === "undefined" || typeof ResizeObserver === "undefined") return;
      const states = /* @__PURE__ */ new Map();
      let queued = false;
      const boundedRows = ["service", "repair", "finance", "cashier", "purchase", "research"].includes(document.body.dataset.workspace);
      const excluded = ".contract-original,.contract-original-dialog,.el-overlay,dialog,.modal,.mask,.sheet,#sheet,#overlay,#historyOverlay";
      function dockServerPager(state) {
        if (state.table.dataset.pagination !== "server" && !state.table.dataset.paymentTable) return;
        const selector = ".payment-pager,.return-paging,.admin-return-paging,.pager,.platform-pagination";
        if (state.dock.querySelector(selector)) return;
        for (let parent = state.shell.parentElement; parent && parent !== document.body; parent = parent.parentElement) {
          if (parent.querySelectorAll("table").length !== 1) break;
          const pager = parent.querySelector(selector);
          if (pager) {
            state.dock.append(pager);
            return;
          }
        }
      }
      const canvas = document.createElement("canvas"), textContext = canvas.getContext("2d");
      function fitColumns(state) {
        const { table, scroll } = state, headers = [...table.tHead?.rows[0]?.cells || []];
        if (!headers.length || !table.getClientRects().length || getComputedStyle(table).display === "none") return;
        const action = headers.findIndex((th) => th.textContent.trim() === "操作");
        if (action < 0) return;
        const rows = [...table.tBodies].flatMap((body) => [...body.rows]).filter((row) => row.cells.length === headers.length);
        const widths = headers.map((th, index) => {
          const configuredWidth = Number(th.dataset.columnWidth);
          if (configuredWidth > 0) return configuredWidth;
          const label = th.textContent.trim(), isAction = index === action;
          let width2 = isAction ? 150 : /沟通|检测说明|备注|产品|客户型号|收件|客户资料/.test(label) ? 190 : /单号/.test(label) ? 165 : /时间|日期/.test(label) ? 125 : 110;
          const nowrap = /单号|公司|姓名|收款方|付款方|发票|开票状态|负责人|归属客服|维修单位|供应商|状态|申请人|渠道|收费信息/.test(label);
          if (isAction || nowrap) {
            for (const row of rows) {
              const cell = row.cells[index], style = getComputedStyle(cell);
              const nodes = isAction ? [...cell.querySelectorAll("button,a")] : [cell];
              for (const node of nodes) {
                const font = getComputedStyle(node);
                textContext.font = font.font || `${font.fontSize} ${font.fontFamily}`;
                const lines = (node.innerText || node.textContent || "").split(/\n/);
                const textWidth = Math.max(0, ...lines.map((line) => textContext.measureText(line.trim()).width));
                const padding = parseFloat(style.paddingLeft || 0) + parseFloat(style.paddingRight || 0) - Number(cell.dataset.columnGap || 0) + (isAction ? parseFloat(font.paddingLeft || 0) + parseFloat(font.paddingRight || 0) + 12 : 12);
                width2 = Math.max(width2, Math.ceil(textWidth + padding));
              }
            }
          }
          if (table.dataset.unboundedRows && ["账户名称", "开户银行", "开户支行", "收款账号", "公司类型"].includes(label.replace(/[↑↓]/g, "").trim())) {
            for (const row of rows) {
              const cell = row.cells[index], style = getComputedStyle(cell);
              textContext.font = style.font || `${style.fontSize} ${style.fontFamily}`;
              for (const field of cell.querySelectorAll(".unit-account-field")) width2 = Math.max(width2, Math.ceil(textContext.measureText(field.textContent).width + parseFloat(style.paddingLeft) + parseFloat(style.paddingRight) + 12));
            }
          }
          if (label === "沟通信息" || label.replace(/[↑↓]/g, "").trim() === "维修方案") {
            for (const row of rows) {
              const cell = row.cells[index], meta = cell.querySelector(".communication-cell small");
              if (!meta) continue;
              const font = getComputedStyle(meta), style = getComputedStyle(cell);
              textContext.font = font.font || `${font.fontSize} ${font.fontFamily}`;
              width2 = Math.max(width2, Math.ceil(textContext.measureText(meta.textContent).width + parseFloat(style.paddingLeft) + parseFloat(style.paddingRight) + 4));
            }
            return width2;
          }
          if (label === "收款账户" && table.dataset.unboundedRows) {
            for (const row of rows) {
              const cell = row.cells[index], style = getComputedStyle(cell);
              for (const account of cell.querySelectorAll(".unit-account")) {
                const content = [...account.children].reduce((sum, node) => sum + node.getBoundingClientRect().width, 0);
                width2 = Math.max(width2, Math.ceil(content + 10 + parseFloat(style.paddingLeft) + parseFloat(style.paddingRight)));
              }
            }
            return width2;
          }
          return boundedRows && !isAction ? Math.min(width2, 280) : width2;
        });
        const available = scroll.clientWidth;
        const gaps = headers.map((th, i) => i === action ? 0 : Number(th.dataset.columnGap || 0));
        const adjusted = widths.map((width2, i) => width2 + gaps[i]);
        const total = adjusted.reduce((sum, width2) => sum + width2, 0);
        const weights = headers.map((th, i) => i === action ? 0 : th.hasAttribute("data-column-flex") ? Math.max(0, Number(th.dataset.columnFlex) || 0) : 1);
        const weightTotal = weights.reduce((sum, w) => sum + w, 0);
        const extra = weightTotal ? Math.max(0, available - total) / weightTotal : 0;
        const final = adjusted.map((width2, i) => width2 + extra * weights[i]);
        let group = table.querySelector(":scope>colgroup");
        if (!group) {
          group = document.createElement("colgroup");
          table.insertBefore(group, table.firstChild);
        }
        while (group.children.length > headers.length) group.lastElementChild.remove();
        while (group.children.length < headers.length) group.append(document.createElement("col"));
        [...group.children].forEach((col, i) => {
          if (headers[i].dataset.columnKey) col.dataset.columnKey = headers[i].dataset.columnKey;
          const width2 = final[i] + "px";
          if (col.style.width !== width2) col.style.setProperty("width", width2, "important");
        });
        const width = Math.max(total, available) + "px";
        if (table.style.width !== width) table.style.setProperty("width", width, "important");
        table.classList.add("platform-sized-table");
      }
      const previewText = /* @__PURE__ */ new WeakMap();
      function restoreText(box) {
        box.querySelectorAll("[data-preview-hidden]").forEach((el) => el.removeAttribute("data-preview-hidden"));
        const walker = document.createTreeWalker(box, NodeFilter.SHOW_TEXT), nodes = [];
        while (walker.nextNode()) {
          const node = walker.currentNode, previous = previewText.get(node);
          const full = previous && node.data === previous.shown ? previous.full : node.data;
          if (node.data !== full) node.data = full;
          previewText.set(node, { full, shown: full });
          nodes.push(node);
        }
        return nodes;
      }
      function clipText(box, height) {
        const nodes = restoreText(box), fullText = box.innerText;
        const bottom = box.getBoundingClientRect().top + height;
        const fits = () => {
          for (const node of nodes) {
            if (!node.data.trim()) continue;
            const range = document.createRange();
            range.selectNodeContents(node);
            for (const rect of range.getClientRects()) if (rect.bottom > bottom + 0.5 || rect.right > box.getBoundingClientRect().right + 0.5) return false;
          }
          return true;
        };
        if (fits()) {
          delete box.dataset.cellFullText;
          if (!box.hasAttribute("data-full-text")) box.removeAttribute("tabindex");
          return false;
        }
        const parts = nodes.map((node) => Array.from(previewText.get(node).full));
        const total = parts.reduce((sum, part) => sum + part.length, 0);
        const show = (count) => {
          let remaining = count, last = -1;
          const values = parts.map((part, i) => {
            const size = Math.min(remaining, part.length);
            remaining -= size;
            if (size) last = i;
            return part.slice(0, size).join("");
          });
          if (last < 0) last = parts.findIndex((part) => part.length);
          if (last >= 0) values[last] = values[last].trimEnd() + "…";
          nodes.forEach((node, i) => {
            if (node.data !== values[i]) node.data = values[i];
            previewText.get(node).shown = values[i];
          });
        };
        let low = 0, high = Math.max(0, total - 1);
        while (low < high) {
          const mid = Math.ceil((low + high) / 2);
          show(mid);
          if (fits()) low = mid;
          else high = mid - 1;
        }
        show(low);
        box.querySelectorAll("*").forEach((el) => {
          if (!el.textContent.trim() && !el.querySelector("input,select,img,svg") && !el.matches("input,select,img,svg")) el.dataset.previewHidden = "1";
        });
        box.dataset.cellFullText = fullText;
        box.tabIndex = 0;
        return true;
      }
      function fitRows(table) {
        if (!boundedRows || table.dataset.unboundedRows) return;
        const headers = [...table.tHead?.rows[0]?.cells || []];
        for (const body of table.tBodies) for (const row of body.rows) {
          const action = row.querySelector(".platform-action-cell") || (table.tBodies[0]?.id === "billingRows" ? [...row.cells].filter((cell) => cell.querySelector("button,a")).sort((a, b) => b.querySelectorAll("button,a").length - a.querySelectorAll("button,a").length)[0] : null);
          if (!action || row.querySelector("td[colspan]") || !row.getClientRects().length) continue;
          const range = document.createRange();
          range.selectNodeContents(action);
          const lineHeight = parseFloat(getComputedStyle(action).lineHeight) || 22;
          const minimumLines = document.body.dataset.workspace === "service" && body.id === "rows" ? 3 : 2;
          let height = Math.max(Math.ceil(lineHeight * minimumLines), Math.ceil(range.getBoundingClientRect().height));
          const fields = [...row.cells].filter((cell) => cell !== action && !cell.hasAttribute("data-full-display")).map((cell) => {
            let box = cell.querySelector(":scope>.platform-cell-preview");
            if (!box) {
              box = document.createElement("div");
              box.className = "platform-cell-preview";
              while (cell.firstChild) box.append(cell.firstChild);
              cell.append(box);
            }
            restoreText(box);
            box.style.height = "auto";
            const communication = box.querySelector(".communication-cell");
            box.classList.toggle("platform-communication-preview", !!communication);
            const date = /时间|日期/.test(headers[cell.cellIndex]?.textContent || "");
            if (date) height = Math.max(height, Math.ceil(box.scrollHeight));
            if (communication) {
              const text = communication.querySelector(".communication-text");
              const meta = [...communication.children].filter((el) => el !== text);
              const required = meta.reduce((sum, el) => {
                const style = getComputedStyle(el);
                return sum + el.getBoundingClientRect().height + parseFloat(style.marginTop || 0) + parseFloat(style.marginBottom || 0);
              }, 0) + (text ? parseFloat(getComputedStyle(text).lineHeight) || lineHeight : 0);
              height = Math.max(height, Math.ceil(required));
            }
            return { box, date, communication };
          });
          for (const { box, date, communication } of fields) {
            box.style.height = height + "px";
            delete box.dataset.cellFullText;
            box.removeAttribute("tabindex");
            let clipped = false;
            if (communication) {
              const text = communication.querySelector(".communication-text");
              clipped = text ? clipText(text, text.clientHeight) : false;
            } else if (!date) clipped = clipText(box, height);
            box.classList.toggle("platform-cell-truncated", clipped);
          }
        }
      }
      const preview = document.createElement("div");
      preview.className = "platform-cell-tooltip";
      preview.hidden = true;
      preview.setAttribute("role", "tooltip");
      document.body.append(preview);
      function hidePreview() {
        preview.hidden = true;
      }
      function showPreview(event) {
        const box = event.target.closest?.("[data-cell-full-text]");
        if (!box) return;
        if (event.target.closest("[data-full-text]")) return;
        preview.textContent = box.dataset.cellFullText;
        preview.hidden = false;
        const r = box.getBoundingClientRect(), up = r.top > innerHeight - r.bottom;
        preview.style.maxHeight = Math.max(40, Math.min(innerHeight * 0.7, (up ? r.top : innerHeight - r.bottom) - 13)) + "px";
        preview.style.left = Math.max(8, Math.min(r.left, innerWidth - preview.offsetWidth - 8)) + "px";
        preview.style.top = Math.max(8, Math.min(up ? r.top - preview.offsetHeight - 5 : r.bottom + 5, innerHeight - preview.offsetHeight - 8)) + "px";
      }
      document.addEventListener("pointerover", showPreview);
      document.addEventListener("pointermove", (e) => {
        if (preview.hidden) showPreview(e);
      });
      document.addEventListener("focusin", showPreview);
      document.addEventListener("pointerout", (e) => {
        if (!e.relatedTarget?.closest?.(".platform-cell-tooltip,[data-cell-full-text]")) hidePreview();
      });
      document.addEventListener("focusout", hidePreview);
      window.addEventListener("resize", hidePreview);
      document.addEventListener("scroll", (e) => {
        if (e.target !== preview) hidePreview();
      }, true);
      function placeDangerActionsLast(cell) {
        if (document.body.dataset.workspace === "service" && cell.closest("tbody")?.id === "rows") return;
        const buttons = [...cell.querySelectorAll("button,a")].filter((button) => {
          if (button.closest(".platform-danger-actions")) return false;
          const color = getComputedStyle(button).color.match(/[\d.]+/g)?.map(Number) || [];
          return button.textContent.trim() === "删除" || button.matches(".danger,.text-red-600,.text-red-500") || color[0] > 150 && color[0] > color[1] * 1.4 && color[0] > color[2] * 1.4;
        });
        if (!buttons.length) return;
        let tail = cell.querySelector(":scope > .platform-danger-actions");
        if (!tail) {
          tail = document.createElement("div");
          tail.className = "platform-danger-actions";
          cell.append(tail);
        }
        buttons.forEach((button) => {
          if (button.textContent.trim() === "删除") button.classList.add("platform-delete-action");
          tail.append(button);
        });
        if (buttons.length === 1) {
          const label = buttons[0].textContent.trim(), table = cell.closest("table");
          const partner = table?.dataset.paymentTable ? { "退回": "确认付款", "删除": "开票信息" }[label] : label === "退款" ? "收款与发票" : table?.dataset.columnKey === "return-orders-service" ? "完整档案" : null;
          const billing = partner && [...cell.querySelectorAll("button,a")].find((button) => button.textContent.trim() === partner);
          if (billing) {
            tail.prepend(billing);
            tail.classList.add("platform-final-action-pair");
          }
        }
        cell.querySelectorAll(".platform-action-row,.payment-action-row").forEach((row) => {
          if (!row.closest(".platform-danger-actions")) row.replaceWith(...row.childNodes);
        });
        cell.querySelectorAll("div").forEach((box) => {
          if (box !== tail && !box.children.length && !box.textContent.trim()) box.remove();
        });
      }
      function packActions(parent) {
        if (document.body.dataset.workspace === "service" && parent.closest("tbody")?.id === "rows") {
          if (!parent.querySelector(".service-repair-top-actions")) {
            const buttons2 = [...parent.querySelectorAll("button")];
            const urgent = buttons2.find((button) => ["加急置顶", "取消加急"].includes(button.textContent.trim()));
            const edit = buttons2.find((button) => button.textContent.trim() === "编辑");
            if (urgent && edit) {
              const line = document.createElement("div");
              line.className = "service-repair-top-actions";
              urgent.before(line);
              line.append(urgent, edit);
            }
          }
          if (!parent.querySelector(".service-repair-mark-actions")) {
            const buttons2 = [...parent.querySelectorAll("button")], archive = buttons2.find((b) => b.textContent.trim() === "完整档案"), flag = buttons2.find((b) => b.textContent.trim() === "标记");
            if (archive && flag) {
              const line = document.createElement("div");
              line.className = "service-repair-mark-actions";
              flag.before(line);
              line.append(archive, flag);
            }
          }
          parent.querySelectorAll("button").forEach((button) => {
            if (button.textContent.trim() === "删除") button.style.color = "#c43b32";
          });
          return;
        }
        if (parent.matches(".platform-action-row,.payment-action-row,[data-preserve-action-pair]")) return;
        const children = [...parent.children];
        for (const child of children) if (!child.matches("button,a")) packActions(child);
        const buttons = [...parent.children].filter((child) => child.matches("button,a"));
        if (buttons.length < 2) return;
        const marker = document.createComment("order actions");
        buttons[0].before(marker);
        while (buttons.length) {
          const first = buttons.shift(), line = document.createElement("div");
          line.className = "platform-action-row";
          line.append(first);
          const length = (button) => button.textContent.trim().replace(/\s+/g, "").length;
          const next = length(first) >= 4 ? buttons.findIndex((button) => length(button) < 4) : buttons.length ? 0 : -1;
          if (next >= 0) line.append(buttons.splice(next, 1)[0]);
          marker.before(line);
        }
        marker.remove();
      }
      function measure(state) {
        if (state.vue) {
          const headers = [...state.table.tHead?.rows[0]?.cells || []];
          const action = headers.findIndex((th) => th.textContent.trim() === "操作");
          if (action >= 0) {
            headers.forEach((th, i) => th.classList.toggle("platform-action-cell", i === action));
            for (const row of state.table.tBodies[0]?.rows || []) if (row.cells.length === headers.length) row.cells[action].classList.add("platform-action-cell");
            fitColumns(state);
            for (const row of state.table.tBodies[0]?.rows || []) {
              if (row.cells.length !== headers.length) continue;
              const cell = row.cells[action], range = document.createRange();
              range.selectNodeContents(cell);
              const line = parseFloat(getComputedStyle(cell).lineHeight) || 22;
              const height = Math.max(line * 2, Math.ceil(range.getBoundingClientRect().height));
              row.style.setProperty("--order-preview-height", height + "px");
              row.style.setProperty("--order-preview-lines", Math.max(2, Math.floor(height / line)));
            }
          }
          positionDock(state);
          return;
        }
        const { table, shell, scroll, dock, bottom, spacer } = state;
        const visible = !!table.getClientRects().length, available = scroll.clientWidth;
        if (!state.dirty && state.available === available && state.visible === visible) {
          dockServerPager(state);
          positionDock(state);
          return;
        }
        state.dirty = false;
        state.available = available;
        state.visible = visible;
        if (table.hasAttribute("data-vue-rows")) {
          fitColumns(state);
          dockServerPager(state);
          positionDock(state);
          return;
        }
        table.querySelectorAll("tbody .platform-action-cell").forEach((cell) => {
          placeDangerActionsLast(cell);
          packActions(cell);
        });
        table.querySelectorAll("tbody .platform-cell-preview").forEach(restoreText);
        fitColumns(state);
        fitRows(table);
        dockServerPager(state);
        positionDock(state);
      }
      function positionDock(state) {
        const { table, shell, scroll, dock, bottom, spacer } = state;
        const pager = dock.querySelector(".platform-pagination,.return-paging,.admin-return-paging,.payment-pager,.pager");
        const visible = (!!pager || table.dataset.fixedScroll === "true") && !!table.getClientRects().length && getComputedStyle(table).display !== "none";
        shell.classList.toggle("platform-table-docked", visible);
        bottom.hidden = !visible || scroll.scrollWidth <= scroll.clientWidth + 1;
        const height = dock.offsetHeight;
        scroll.style.removeProperty("max-height");
        scroll.style.removeProperty("overflow-y");
        const rect = scroll.getBoundingClientRect();
        const fixed = visible && rect.top < window.innerHeight - height && rect.bottom > window.innerHeight - height;
        dock.classList.toggle("platform-table-dock-fixed", fixed);
        if (fixed) {
          const left = Math.max(0, rect.left), width2 = Math.max(0, Math.min(window.innerWidth, rect.right) - left);
          if (dock.style.left !== left + "px") dock.style.left = left + "px";
          if (dock.style.width !== width2 + "px") dock.style.width = width2 + "px";
          if (shell.style.paddingBottom !== height + "px") shell.style.paddingBottom = height + "px";
        } else {
          dock.style.removeProperty("left");
          dock.style.removeProperty("width");
          shell.style.removeProperty("padding-bottom");
        }
        const width = Math.max(0, scroll.scrollWidth - scroll.clientWidth) + bottom.clientWidth + "px";
        if (spacer.style.width !== width) spacer.style.width = width;
        const geometry = [scroll.scrollWidth, scroll.clientWidth, bottom.clientWidth].join(":");
        if (state.geometry !== geometry) {
          state.geometry = geometry;
          state.sync(state.driver || scroll);
        }
      }
      function bindScroll(state) {
        const { bottom, scroll } = state;
        state.sync = (from) => {
          const to = from === bottom ? scroll : bottom;
          const fromRange = from.scrollWidth - from.clientWidth, toRange = to.scrollWidth - to.clientWidth;
          const value = fromRange > 0 ? from.scrollLeft / fromRange * Math.max(0, toRange) : 0;
          if (Math.abs(to.scrollLeft - value) > 0.5) {
            to.scrollLeft = value;
            state.expected.set(to, to.scrollLeft);
          }
        };
        for (const node of [bottom, scroll]) {
          node.addEventListener("scroll", () => {
            const expected = state.expected.get(node);
            state.expected.delete(node);
            if (expected !== void 0 && Math.abs(node.scrollLeft - expected) < 0.5) return;
            state.driver = node;
            state.sync(node);
          }, { passive: true });
          for (const event of ["pointerdown", "wheel", "touchstart", "keydown"]) node.addEventListener(event, () => {
            state.driver = node;
            state.expected.delete(node);
          }, { passive: true });
        }
        const resize = new ResizeObserver(schedule);
        resize.observe(state.table);
        resize.observe(state.shell);
        state.resize = resize;
      }
      window.PlatformOrderTable = { attach(shell) {
        const table = shell.querySelector("table"), scroll = shell.querySelector(".platform-table-scroll");
        const dock = shell.querySelector(".platform-table-dock"), bottom = dock.querySelector(".platform-table-bottom-scroll");
        const state = { table, shell, scroll, dock, bottom, spacer: bottom.firstElementChild, expected: /* @__PURE__ */ new WeakMap(), vue: true };
        states.set(table, state);
        bindScroll(state);
        positionDock(state);
        return () => {
          state.resize.disconnect();
          states.delete(table);
        };
      } };
      function mount(table) {
        if (table.hasAttribute("data-vue-owned") || states.has(table) || !table.tHead || table.closest(excluded)) return;
        const shell = document.createElement("div");
        shell.className = "platform-table-shell";
        const scroll = document.createElement("div");
        scroll.className = "platform-table-scroll";
        scroll.tabIndex = 0;
        scroll.setAttribute("role", "region");
        scroll.setAttribute("aria-label", "订单列表");
        const bottom = document.createElement("div"), spacer = document.createElement("div");
        bottom.className = "platform-table-bottom-scroll";
        bottom.hidden = true;
        bottom.tabIndex = 0;
        bottom.setAttribute("role", "region");
        bottom.setAttribute("aria-label", "列表底部横向滚动条");
        bottom.append(spacer);
        const dock = document.createElement("div");
        dock.className = "platform-table-dock";
        dock.append(bottom);
        table.before(shell);
        shell.append(scroll, dock);
        scroll.append(table);
        const state = { table, shell, scroll, dock, bottom, spacer, expected: /* @__PURE__ */ new WeakMap(), driver: null, dirty: true };
        states.set(table, state);
        bindScroll(state);
        table.addEventListener("platform:pagechange", () => {
          if (table.dataset.pageScroll === "1") {
            delete table.dataset.pageScroll;
            requestAnimationFrame(() => shell.scrollIntoView({ block: "start" }));
          }
          schedule();
        });
        shell.addEventListener("click", (event) => {
          if (event.target.closest(".return-paging button,.admin-return-paging button")) requestAnimationFrame(() => shell.scrollIntoView({ block: "start" }));
        });
        measure(state);
      }
      function scan() {
        queued = false;
        observer.disconnect();
        for (const [table, state] of states) if (!table.isConnected) {
          state.resize.disconnect();
          states.delete(table);
          if (!state.vue && state.shell.isConnected) state.shell.remove();
        }
        document.querySelectorAll("table").forEach(mount);
        states.forEach(measure);
        observer.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["hidden", "class"] });
      }
      function schedule() {
        if (!queued) {
          queued = true;
          requestAnimationFrame(scan);
        }
      }
      const observer = new MutationObserver((records) => {
        for (const { target } of records) {
          const table = target.closest?.("table");
          if (states.has(table)) states.get(table).dirty = true;
        }
        if (records.some(({ target }) => !target.closest?.(".platform-table-dock,.platform-cell-tooltip") && !target.matches?.(".platform-table-shell"))) schedule();
      });
      let scrollQueued = false;
      function scheduleDock() {
        if (scrollQueued) return;
        scrollQueued = true;
        requestAnimationFrame(() => {
          scrollQueued = false;
          states.forEach((state) => {
            if (state.table.isConnected) positionDock(state);
          });
        });
      }
      window.addEventListener("resize", () => {
        states.forEach((state) => state.dirty = true);
        schedule();
      }, { passive: true });
      document.addEventListener("scroll", (event) => {
        if (!event.target.closest?.(".platform-table-scroll,.platform-table-bottom-scroll,.sheet,.modal,dialog")) scheduleDock();
      }, { capture: true, passive: true });
      scan();
    })();
  }
  install();
})();
