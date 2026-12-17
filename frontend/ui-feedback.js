(function() {
  "use strict";
  function install() {
    window.PlatformUI = (() => {
      let sendJSON = async (url, options) => {
        const response = await fetch(url, options);
        return { status: response.status, ok: response.ok, data: await response.json() };
      };
      let pending = 0, status, toast, toastTimer, messageVersion = 0;
      const dialogStack = [];
      function mountFeedback(records = []) {
        const open = Array.from(document.querySelectorAll?.("dialog[open]") || []);
        for (let i = dialogStack.length - 1; i >= 0; i--) if (!open.includes(dialogStack[i])) dialogStack.splice(i, 1);
        for (const record of records) {
          if (record.attributeName === "open" && open.includes(record.target)) {
            const index = dialogStack.indexOf(record.target);
            if (index >= 0) dialogStack.splice(index, 1);
            dialogStack.push(record.target);
          }
        }
        for (const dialog of open) if (!dialogStack.includes(dialog)) dialogStack.push(dialog);
        const host = dialogStack.at(-1) || document.body;
        for (const node of [toast, status]) if (node && node.parentNode !== host) host.appendChild(node);
      }
      if (typeof MutationObserver !== "undefined") {
        new MutationObserver(mountFeedback).observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ["open"] });
      }
      function message(text, { duration = 5e3, tone = "info" } = {}) {
        const version = ++messageVersion;
        clearTimeout(toastTimer);
        if (!toast) {
          toast = document.createElement("div");
          toast.className = "platform-toast";
          toast.setAttribute("aria-atomic", "true");
        }
        mountFeedback();
        toast.setAttribute("role", tone === "error" ? "alert" : "status");
        toast.setAttribute("data-tone", tone);
        toast.textContent = String(text || "");
        toast.hidden = !text;
        if (text) toastTimer = setTimeout(() => {
          if (version === messageVersion) toast.hidden = true;
        }, duration);
      }
      const success = (text) => message(text, { duration: 3e3, tone: "success" });
      const error = (text) => message(text, { duration: 6e3, tone: "error" });
      function progress(text) {
        if (!status) {
          status = document.createElement("div");
          status.setAttribute("role", "status");
          status.style.cssText = "position:fixed;bottom:70px;left:50%;transform:translateX(-50%);z-index:10000;padding:10px 16px;border-radius:10px;background:#172033;color:white;max-width:90vw;pointer-events:none";
        }
        mountFeedback();
        status.textContent = text;
        status.hidden = !text;
      }
      const flights = /* @__PURE__ */ new Map(), uncertain = /* @__PURE__ */ new Map();
      function request(url, options = {}) {
        const method = (options.method || "GET").toUpperCase();
        const signature = JSON.stringify([url, method, options.headers || {}, options.body || ""]);
        if (flights.has(signature)) return flights.get(signature);
        const task = send(url, options, method, signature);
        flights.set(signature, task);
        task.then(() => flights.delete(signature), () => flights.delete(signature));
        return task;
      }
      async function send(url, options, method, signature) {
        const write = !["GET", "HEAD"].includes(method), visible = write && options.feedback !== false || options.feedback === true;
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), options.timeout || 3e4);
        if (visible) {
          pending++;
          progress("正在处理，请稍候…");
        }
        const headers = { ...options.headers || {} };
        const create = method === "POST" && /\/api\/(offline-orders|orders|payment-requests|refunds)$/.test(url);
        let storageKey;
        if (create && !headers["Idempotency-Key"]) {
          let key = uncertain.get(signature);
          try {
            if (globalThis.crypto?.subtle) {
              const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(signature));
              storageKey = "submission:" + Array.from(new Uint8Array(digest), (x) => x.toString(16).padStart(2, "0")).join("");
              key = key || sessionStorage.getItem(storageKey);
            }
          } catch (_) {
          }
          key = key || (globalThis.crypto?.randomUUID?.() || Date.now().toString(36) + "_" + Math.random().toString(36).slice(2) + "_" + Math.random().toString(36).slice(2));
          headers["Idempotency-Key"] = key;
          uncertain.set(signature, key);
          try {
            if (storageKey) sessionStorage.setItem(storageKey, key);
          } catch (_) {
          }
        }
        const forget = () => {
          uncertain.delete(signature);
          try {
            if (storageKey) sessionStorage.removeItem(storageKey);
          } catch (_) {
          }
        };
        try {
          const response = await sendJSON(url, { ...options, headers, signal: controller.signal });
          const result = response.data;
          if (!response.ok || !result.ok) {
            const error2 = Object.assign(new Error(result.message || `请求失败（${response.status}）`), { status: response.status });
            if (response.status < 500) forget();
            throw error2;
          }
          forget();
          if (result.data?._page) {
            const page = result.data;
            if (page.nextOffset === null) return page.items;
            const next = url.replace(/([?&])(offset|snapshot)=[^&]*/g, "$1").replace(/[?&]$/, "");
            const tail = await request(next + (next.includes("?") ? "&" : "?") + "offset=" + page.nextOffset + "&snapshot=" + encodeURIComponent(page.snapshot), options);
            return page.items.concat(tail);
          }
          return result.data;
        } catch (error2) {
          if (controller.signal.aborted) throw new Error(write ? "请求超时，提交结果尚未确认；重试同一内容将核对上次提交，避免重复建单" : "请求超时，请检查网络后重试");
          if (error2 instanceof TypeError || error2.code === "ERR_NETWORK") throw new Error(write ? "连接中断，结果尚未确认；请保留内容后重试/核对记录" : "无法连接服务器，请检查网络");
          throw error2;
        } finally {
          clearTimeout(timer);
          if (visible) {
            pending--;
            if (!pending) progress("");
          }
        }
      }
      async function run(button, task) {
        if (button?.getAttribute("aria-busy") === "true") return;
        const disabled = button?.disabled;
        if (button) {
          button.disabled = true;
          button.setAttribute("aria-busy", "true");
        }
        try {
          return await task();
        } finally {
          if (button) {
            button.disabled = disabled;
            button.removeAttribute("aria-busy");
          }
        }
      }
      const style = document.createElement("style");
      style.textContent = '.platform-toast{position:fixed;top:24px;left:50%;transform:translateX(-50%);z-index:20000;box-sizing:border-box;max-width:min(560px,calc(100vw - 32px));padding:13px 20px;border:1px solid #dce5f2;border-radius:12px;background:#f4f8ff;color:#25436b;box-shadow:0 8px 28px #182c4b24;font-size:15px;line-height:1.6;white-space:pre-wrap;overflow-wrap:anywhere;pointer-events:none}.platform-toast[hidden]{display:none}.platform-toast[data-tone=success]{background:#edf9f1;border-color:#b9e3c9;color:#17633b}.platform-toast[data-tone=error]{background:#fff3f1;border-color:#f3cbc5;color:#9e3025}button[aria-busy="true"]::after{content:" 处理中…"}button:disabled{opacity:.6;cursor:wait}';
      document.head.appendChild(style);
      return { request, run, message, success, error, useTransport(transport) {
        sendJSON = transport;
      } };
    })();
    if (document.body.dataset.workspace !== "contract") {
      (() => {
        if (!document.addEventListener || !document.querySelectorAll || typeof MutationObserver === "undefined") return;
        const original = /* @__PURE__ */ new WeakMap();
        const isNumber = (node) => node?.matches?.('input[type="number"]');
        function check(input) {
          if (!isNumber(input) || input.closest(".contract-original,.contract-original-dialog,.el-overlay")) return;
          const value = input.value;
          if (input.hasAttribute("data-payment-decimal") && ["finance", "purchase", "cashier"].includes(document.body.dataset.workspace)) {
            input.step = "0.01";
            input.inputMode = "decimal";
            input.setCustomValidity(value !== "" && (!/^\d{1,9}(?:\.\d{1,2})?$/.test(value) || Number(value) <= 0) ? "付款金额须大于0，最多9位整数和2位小数" : "");
            return;
          }
          if (input.hasAttribute("data-record-decimal") && document.body.dataset.workspace === "purchase") {
            input.step = "0.0001";
            input.inputMode = "decimal";
            input.setCustomValidity(value !== "" && (!/^\d+(?:\.\d{1,4})?$/.test(value) || Number(value) > 1e9) ? "单价和数量最多4位小数且不超过10亿" : "");
            return;
          }
          const legacy = original.get(input);
          const unchanged = legacy !== void 0 && value !== "" && Number(value) === legacy;
          input.step = unchanged && !Number.isInteger(legacy) ? "any" : "1";
          input.setCustomValidity(value !== "" && (!/^\d+(?:\.0+)?$/.test(value) || !Number.isSafeInteger(Number(value))) && !unchanged ? "金额和数量只允许填写整数，不支持小数" : "");
        }
        function prepare() {
          document.querySelectorAll('input[type="number"]').forEach((input) => {
            if (original.has(input) || input.closest(".contract-original,.contract-original-dialog,.el-overlay")) return;
            const value = input.value;
            original.set(input, value === "" ? void 0 : Number(value));
            if (value !== "" && Number.isInteger(Number(value))) input.value = String(Number(value));
            input.inputMode = "numeric";
            if (!input.hasAttribute("min")) input.min = "0";
            check(input);
          });
        }
        document.addEventListener("wheel", () => {
          if (isNumber(document.activeElement)) document.activeElement.blur();
        }, { capture: true, passive: true });
        document.addEventListener("input", (event) => check(event.target), true);
        document.addEventListener("change", (event) => check(event.target), true);
        const style = document.createElement("style");
        style.textContent = "input[type=number]{-moz-appearance:textfield;appearance:textfield}input[type=number]::-webkit-inner-spin-button,input[type=number]::-webkit-outer-spin-button{-webkit-appearance:none;margin:0}";
        document.head.appendChild(style);
        new MutationObserver(prepare).observe(document.documentElement, { childList: true, subtree: true });
        prepare();
      })();
      (() => {
        if (!document.querySelector || typeof MutationObserver === "undefined") return;
        const controls = /* @__PURE__ */ new WeakMap();
        function mount() {
          const aside = document.querySelector(".shell>aside,#appView>aside");
          if (!aside) return;
          aside.querySelectorAll("nav button,nav a").forEach((item) => {
            const label = item.textContent.trim();
            if (item.dataset.shortLabel !== label.slice(0, 2)) {
              item.dataset.shortLabel = label.slice(0, 2);
              item.title = label;
              item.setAttribute("aria-label", label);
            }
          });
          const root = aside.parentElement;
          const main = [...root.querySelectorAll(":scope>main")].find((node) => node.getClientRects().length) || root.querySelector("main");
          if (!main) return;
          const existing = controls.get(aside);
          if (existing) {
            if (!existing.isConnected) main.prepend(existing);
            return;
          }
          aside.dataset.collapsible = "true";
          aside.id = aside.id || "platformSidebar";
          const button = document.createElement("button");
          button.type = "button";
          button.className = "platform-sidebar-toggle";
          button.setAttribute("aria-controls", aside.id);
          const storageKey = "sidebarCollapsed:" + document.body.dataset.workspace;
          let collapsed = false;
          try {
            collapsed = localStorage.getItem(storageKey) === "1";
          } catch (_) {
          }
          const desktopWidth = aside.classList.contains("workspace-sidebar") ? 1e3 : root.classList.contains("shell") ? 801 : 761;
          function render() {
            const topbar = window.matchMedia("(min-width: 1001px)").matches;
            const sidebarCollapsed = !topbar && collapsed;
            root.classList.toggle("platform-sidebar-collapsed", sidebarCollapsed);
            root.classList.toggle("platform-fixed-sidebar", !topbar && (sidebarCollapsed || window.innerWidth >= desktopWidth));
            button.textContent = sidebarCollapsed ? "☰ 展开栏目" : "‹ 收起栏目";
            button.setAttribute("aria-expanded", String(!sidebarCollapsed));
          }
          window.addEventListener("resize", render, { passive: true });
          button.onclick = () => {
            collapsed = !collapsed;
            render();
            try {
              localStorage.setItem(storageKey, collapsed ? "1" : "0");
            } catch (_) {
            }
          };
          controls.set(aside, button);
          main.prepend(button);
          render();
        }
        const style = document.createElement("style");
        style.textContent = `
    .platform-sidebar-toggle{display:block;margin:0 0 16px;padding:7px 12px;border:1px solid #dce3ed;border-radius:8px;background:#fff;color:#46617e;font-size:13px;cursor:pointer}
    .shell.platform-sidebar-collapsed,#appView.platform-sidebar-collapsed{display:grid!important;grid-template-columns:64px minmax(0,1fr)!important}
    .platform-sidebar-collapsed>aside{display:flex!important;position:sticky!important;top:0!important;width:64px!important;box-sizing:border-box;height:100vh;padding:18px 6px!important;overflow-y:auto;overflow-x:hidden;flex-direction:column;grid-column:1;grid-row:1}
    .platform-sidebar-collapsed>aside>:not(nav){display:none!important}
    .platform-sidebar-collapsed>aside nav{display:flex!important;position:static!important;flex-direction:column;gap:8px;margin:0!important;padding:0!important;width:100%;background:transparent;border:0}
    .platform-sidebar-collapsed>aside nav button,.platform-sidebar-collapsed>aside nav a{display:block;box-sizing:border-box;width:100%;min-height:44px;padding:12px 2px!important;margin:0!important;font-size:0!important;text-align:center;white-space:nowrap;border-radius:8px;cursor:pointer}
    .platform-sidebar-collapsed>aside nav [hidden]{display:none!important}
    .platform-sidebar-collapsed>aside nav button>*,.platform-sidebar-collapsed>aside nav a>*{display:none!important}
    .platform-sidebar-collapsed>aside nav [data-short-label]::before{content:attr(data-short-label);font-size:13px}
    .platform-sidebar-collapsed>main{grid-column:2;grid-row:1;margin-left:0!important;min-width:0;width:auto!important}
    .platform-sidebar-collapsed .workspace-main{max-width:none}.shell>main,#appView>main{min-width:0}
    /* Keep navigation within the viewport, independent of the order list height.
       Only the menu scrolls when vertical space is limited; footer links stay visible. */
    .platform-fixed-sidebar>aside{display:flex!important;position:sticky!important;top:0!important;align-self:start;box-sizing:border-box;height:100vh;height:100dvh;max-height:100dvh;min-height:0;overflow:hidden!important;flex-direction:column}
    .platform-fixed-sidebar>aside.workspace-sidebar{position:fixed!important}
    .platform-fixed-sidebar.platform-sidebar-collapsed>aside.workspace-sidebar{position:sticky!important}
    .platform-fixed-sidebar>aside>*{flex-shrink:0}
    .platform-fixed-sidebar>aside>nav{flex:0 1 auto;min-height:0;overflow-y:auto;overflow-x:hidden;overscroll-behavior-y:contain}
    .platform-fixed-sidebar>aside>nav button,.platform-fixed-sidebar>aside>nav a{flex-shrink:0}
    .platform-fixed-sidebar>aside>.update-log-entry{flex-shrink:0;margin-top:auto}
  `;
        document.head.appendChild(style);
        new MutationObserver(mount).observe(document.documentElement, { childList: true, subtree: true });
        mount();
      })();
      (() => {
        if (!window.addEventListener || !document.addEventListener) return;
        const closingButton = (target) => {
          const button = target?.closest?.('button,[role="button"]');
          if (!button) return false;
          const label = (button.getAttribute("aria-label") || button.textContent || "").trim();
          return /^(关闭|取消|返回)(?:.*)$/.test(label) || ["×", "✕", "✖"].includes(label);
        };
        window.addEventListener("keydown", (event) => {
          if (event.key === "Escape") event.target?.dispatchEvent(new CustomEvent("platform-dismiss-popover", { bubbles: true }));
          if (event.key === "Escape" || ["Enter", " "].includes(event.key) && closingButton(event.target)) {
            event.preventDefault();
            event.stopImmediatePropagation();
          }
        }, true);
        window.addEventListener("keyup", (event) => {
          if (event.key === "Escape") {
            event.preventDefault();
            event.stopImmediatePropagation();
          }
        }, true);
        document.addEventListener("cancel", (event) => {
          if (event.target?.tagName === "DIALOG") {
            event.preventDefault();
            event.stopImmediatePropagation();
          }
        }, true);
        document.addEventListener("click", (event) => {
          if (event.isTrusted && event.detail === 0 && closingButton(event.target)) {
            event.preventDefault();
            event.stopImmediatePropagation();
          }
        }, true);
      })();
      (() => {
        if (!document.querySelectorAll || typeof MutationObserver === "undefined") return;
        const states = /* @__PURE__ */ new WeakMap();
        let dragging = null, queued = false, suppressClickUntil = 0;
        const area = document.body.dataset.workspace;
        const profiles = /* @__PURE__ */ new Map();
        function credentials() {
          try {
            return JSON.parse(sessionStorage.getItem({ admin: "admin_session", service: "after_sales_session_v1", repair: "repair_session", supplier: "supplier_session", finance: "finance_workspace_session", cashier: "cashier_workspace_session", purchase: "purchase_workspace_session", tax: "tax_workspace_session" }[area]) || "null");
          } catch (_) {
            return null;
          }
        }
        function profile(owner) {
          let result = profiles.get(owner);
          if (result) return result;
          result = { layouts: {}, edited: /* @__PURE__ */ new Set(), revision: 0, queue: Promise.resolve() };
          profiles.set(owner, result);
          const auth = credentials();
          if (!auth?.token) return result;
          fetch((localStorage.getItem("after_sales_api_base") || "") + "/api/me/table-layouts?platform=" + encodeURIComponent(area), { headers: { Authorization: "Bearer " + auth.token } }).then(async (response) => {
            if (!response.ok) throw Error();
            const value = await response.json();
            if (!value.ok) throw Error();
            for (const [key, layout] of Object.entries(value.data || {})) if (!result.edited.has(key)) result.layouts[key] = layout;
            result.revision++;
            scan();
          }).catch(() => {
            result.failed = true;
          });
          return result;
        }
        function persist(state) {
          const value = { order: [...state.order], gaps: { ...state.gaps } }, cache = profile(state.owner), auth = credentials();
          cache.edited.add(state.tableKey);
          cache.layouts[state.tableKey] = value;
          try {
            localStorage.setItem(state.storageKey, JSON.stringify(state.order));
            localStorage.setItem(state.storageKey + ":layout", JSON.stringify(value));
          } catch (_) {
          }
          if (!auth?.token) return;
          const body = JSON.stringify({ platform: area, tableKey: state.tableKey, layout: value });
          cache.queue = cache.queue.then(async () => {
            const response = await fetch((localStorage.getItem("after_sales_api_base") || "") + "/api/me/table-layouts", { method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer " + auth.token }, body });
            const result = await response.json();
            if (!response.ok || !result.ok) throw Error();
          }).catch(() => window.PlatformUI?.error("列表设置暂未同步到账号，请重新拖动保存"));
        }
        function validOrder(order, keys) {
          return Array.isArray(order) && order.length === keys.length && new Set(order).size === keys.length && order.every((k) => keys.includes(k));
        }
        function applyGap(cell, gap) {
          if (!cell.dataset.baseColumnPadding) cell.dataset.baseColumnPadding = String(parseFloat(getComputedStyle(cell).paddingLeft) || 0);
          gap = Math.max(4 - Number(cell.dataset.baseColumnPadding), gap);
          cell.dataset.columnGap = String(gap);
          const value = Number(cell.dataset.baseColumnPadding) + gap + "px";
          if (cell.style.paddingLeft !== value) cell.style.setProperty("padding-left", value, "important");
        }
        function account() {
          const area2 = document.body.dataset.workspace;
          const sessionKey = { admin: "admin_session", service: "after_sales_session_v1", repair: "repair_session", supplier: "supplier_session", finance: "finance_workspace_session", cashier: "cashier_workspace_session", purchase: "purchase_workspace_session", tax: "tax_workspace_session" }[area2];
          for (const key of sessionKey ? [sessionKey] : []) {
            try {
              const user = JSON.parse(sessionStorage.getItem(key) || "null");
              if (user?.account) return user.account;
            } catch (_) {
            }
          }
          try {
            if (typeof currentUser !== "undefined") return currentUser.account || currentUser.id || "default";
          } catch (_) {
          }
          try {
            if (typeof session !== "undefined") return session?.account || session?.id || "default";
          } catch (_) {
          }
          return "default";
        }
        function reorder(parent, keys) {
          const children = [...parent.children];
          if (children.length !== keys.length || children.some((x) => !x.dataset.columnKey || x.colSpan > 1 || x.rowSpan > 1)) return;
          const byKey = new Map(children.map((x) => [x.dataset.columnKey, x]));
          if (keys.some((key) => !byKey.has(key))) return;
          keys.forEach((key, index) => {
            if (parent.children[index] !== byKey.get(key)) parent.insertBefore(byKey.get(key), parent.children[index] || null);
          });
        }
        function prepare(table) {
          if (table.closest(".vue-guide-steps")) return;
          if (!table.tHead || table.tHead.rows.length !== 1) return;
          const head = table.tHead.rows[0];
          let headers = [...head.cells];
          if (headers.length < 2 || headers.some((x) => x.colSpan > 1 || x.rowSpan > 1)) return;
          let state = states.get(table);
          const owner = account();
          if (state && state.owner !== owner) {
            reorder(head, state.keys);
            headers = [...head.cells];
            state = null;
          }
          if (!state || state.head !== head || headers.some((x) => !x.dataset.columnKey)) {
            const keys = headers.map((th, i) => th.dataset.columnKey || th.dataset.columnId || (th.textContent.trim().replace(/[↑↓↕]/g, "").trim() || th.querySelector("input")?.getAttribute("aria-label") || "列") + ":" + i);
            const identity = table.id || table.tBodies[0]?.id || table.getAttribute("aria-label") || table.closest("[id]")?.id || "table";
            const storageKey = "tableColumns:" + (area === "service" ? "/service/demo.html" : "/" + area) + ":" + account() + ":" + identity + ":" + JSON.stringify(keys);
            let order = [...keys];
            try {
              const saved = JSON.parse(localStorage.getItem(storageKey) || "null");
              if (Array.isArray(saved) && saved.length === keys.length && new Set(saved).size === keys.length && saved.every((k) => keys.includes(k))) order = saved;
            } catch (_) {
            }
            const tableKey = identity + ":" + JSON.stringify([...keys].sort());
            let gaps = {};
            try {
              const saved = JSON.parse(localStorage.getItem(storageKey + ":layout") || "null");
              if (saved && validOrder(saved.order, keys)) {
                order = saved.order;
                gaps = saved.gaps || {};
              }
            } catch (_) {
            }
            state = { head, keys, order, gaps, storageKey, tableKey, owner, profileRevision: -1 };
            states.set(table, state);
            table.classList.add("platform-reorder-table");
            headers.forEach((th, i) => {
              th.dataset.columnKey = keys[i];
              th.dataset.platformColumnIndex = i + 1;
              th.draggable = true;
              th.title = (th.title ? th.title + "；" : "") + "拖到其他标题调整顺序，在空白处松开调整间距";
            });
          }
          const cache = profile(owner);
          if (state.profileRevision !== cache.revision) {
            const saved = cache.layouts[state.tableKey];
            if (saved && validOrder(saved.order, state.keys)) {
              state.order = [...saved.order];
              state.gaps = { ...saved.gaps };
            }
            state.profileRevision = cache.revision;
          }
          const actionKeys = headers.filter((th) => th.textContent.trim() === "操作").map((th) => th.dataset.columnKey);
          const noWrapKeys = new Set(headers.filter((th) => th.dataset.wrap !== "true" && !/评价|说明|描述|备注|原因|措施/.test(th.textContent) && /负责人|归属客服|维修单位|供应商|状态|退货申请人|角色.*单位/.test(th.textContent)).map((th) => th.dataset.columnKey));
          state.order = [...state.order.filter((key) => !actionKeys.includes(key)), ...actionKeys];
          headers.forEach((th) => {
            const action = actionKeys.includes(th.dataset.columnKey);
            th.classList.toggle("platform-action-cell", action);
            th.classList.toggle("platform-nowrap-cell", noWrapKeys.has(th.dataset.columnKey));
            th.draggable = !action;
            applyGap(th, action ? 0 : Math.max(-64, Math.min(1200, Number(state.gaps[th.dataset.columnKey]) || 0)));
            if (action) th.title = "操作栏固定在右侧";
          });
          for (const body of [...table.tBodies, ...table.tFoot ? [table.tFoot] : []]) for (const row of body.rows) {
            const cells = [...row.cells];
            if (cells.length !== state.keys.length || cells.some((x) => x.colSpan > 1 || x.rowSpan > 1)) continue;
            cells.forEach((cell, i) => {
              if (!cell.dataset.columnKey) {
                cell.dataset.columnKey = state.keys[i];
                cell.dataset.platformColumnIndex = i + 1;
              }
            });
            cells.forEach((cell) => {
              cell.classList.toggle("platform-action-cell", actionKeys.includes(cell.dataset.columnKey));
              cell.classList.toggle("platform-nowrap-cell", noWrapKeys.has(cell.dataset.columnKey));
            });
            cells.forEach((cell) => applyGap(cell, actionKeys.includes(cell.dataset.columnKey) ? 0 : Math.max(-64, Math.min(1200, Number(state.gaps[cell.dataset.columnKey]) || 0))));
            reorder(row, state.order);
          }
          for (const group of table.querySelectorAll(":scope>colgroup")) {
            if (group.children.length !== state.keys.length) continue;
            [...group.children].forEach((col, i) => {
              if (!col.dataset.columnKey) col.dataset.columnKey = state.keys[i];
            });
            reorder(group, state.order);
          }
          reorder(head, state.order);
        }
        const observer = new MutationObserver(() => {
          if (!queued) {
            queued = true;
            queueMicrotask(scan);
          }
        });
        function scan() {
          queued = false;
          observer.disconnect();
          document.querySelectorAll("table").forEach(prepare);
          observer.observe(document.documentElement, { childList: true, subtree: true });
        }
        document.addEventListener("dragstart", (event) => {
          const th = event.target.closest?.('th[draggable="true"]');
          if (!th || th.classList.contains("platform-action-cell") || event.target.closest("input,select,textarea")) return;
          const table = th.closest("table"), state = states.get(table);
          if (!state) return;
          dragging = { table, key: th.dataset.columnKey, startX: event.clientX, scrollLeft: table.closest(".platform-table-scroll")?.scrollLeft || 0 };
          th.classList.add("platform-column-dragging");
          event.dataTransfer.effectAllowed = "move";
          event.dataTransfer.setData("text/plain", dragging.key);
        });
        function titleAt(x, y, table) {
          for (const th of table.tHead.rows[0].cells) {
            if (th.classList.contains("platform-action-cell")) continue;
            const walker = document.createTreeWalker(th, NodeFilter.SHOW_TEXT);
            let text;
            while (text = walker.nextNode()) {
              if (!text.textContent.trim()) continue;
              const range = document.createRange();
              range.selectNodeContents(text);
              if ([...range.getClientRects()].some((r) => x >= r.left - 5 && x <= r.right + 5 && y >= r.top - 8 && y <= r.bottom + 8)) return th;
            }
          }
          return null;
        }
        document.addEventListener("dragover", (event) => {
          if (!dragging) return;
          const head = dragging.table.tHead.getBoundingClientRect(), rect = dragging.table.closest(".platform-table-scroll")?.getBoundingClientRect() || head;
          if (event.clientY < head.top - 12 || event.clientY > head.bottom + 12 || event.clientX < rect.left || event.clientX > rect.right) return;
          event.preventDefault();
          event.dataTransfer.dropEffect = "move";
          const target = titleAt(event.clientX, event.clientY, dragging.table);
          dragging.table.querySelectorAll(".platform-column-target").forEach((x) => x.classList.remove("platform-column-target"));
          if (target && target.dataset.columnKey !== dragging.key) target.classList.add("platform-column-target");
        });
        document.addEventListener("drop", (event) => {
          if (!dragging) return;
          const table = dragging.table, head = table.tHead.getBoundingClientRect(), rect = table.closest(".platform-table-scroll")?.getBoundingClientRect() || head;
          if (event.clientY < head.top - 12 || event.clientY > head.bottom + 12 || event.clientX < rect.left || event.clientX > rect.right) return;
          if (event.target.closest?.(".platform-action-cell")) return;
          event.preventDefault();
          const state = states.get(table);
          if (state.owner !== account()) return;
          const target = titleAt(event.clientX, event.clientY, table), from = state.order.indexOf(dragging.key), to = target ? state.order.indexOf(target.dataset.columnKey) : -1;
          if (from >= 0 && to >= 0 && from !== to) {
            state.order.splice(from, 1);
            state.order.splice(to, 0, dragging.key);
          } else {
            const dx = event.clientX - dragging.startX + (table.closest(".platform-table-scroll")?.scrollLeft || 0) - dragging.scrollLeft;
            const columnCells = [...table.querySelectorAll("th,td")].filter((cell) => cell.dataset.columnKey === dragging.key);
            const minimum = Math.max(-64, ...columnCells.map((cell) => 4 - Number(cell.dataset.baseColumnPadding || 0)));
            state.gaps[dragging.key] = Math.max(minimum, Math.min(1200, Math.round((state.gaps[dragging.key] || 0) + dx)));
          }
          persist(state);
          scan();
          window.dispatchEvent(new Event("resize"));
          suppressClickUntil = performance.now() + 350;
          dragging = null;
          document.querySelectorAll(".platform-column-dragging,.platform-column-target").forEach((x) => x.classList.remove("platform-column-dragging", "platform-column-target"));
        });
        document.addEventListener("dragend", () => {
          dragging = null;
          document.querySelectorAll(".platform-column-dragging,.platform-column-target").forEach((x) => x.classList.remove("platform-column-dragging", "platform-column-target"));
        });
        document.addEventListener("click", (event) => {
          if (performance.now() < suppressClickUntil && event.target.closest?.("th")) {
            event.preventDefault();
            event.stopImmediatePropagation();
          }
        }, true);
        const style = document.createElement("style");
        style.textContent = '.platform-reorder-table th[draggable="true"]{cursor:grab}.platform-reorder-table th[draggable="true"]:active{cursor:grabbing}.platform-column-dragging{opacity:.45}.platform-column-target{outline:2px solid #1769e0;outline-offset:-2px}.platform-reorder-table th:not(.platform-action-cell),.platform-reorder-table td:not(.platform-action-cell){position:static;box-shadow:none}';
        document.head.appendChild(style);
        scan();
      })();
      (() => {
        if (typeof MutationObserver === "undefined") return;
        let queued = false;
        function scan() {
          queued = false;
          observer.disconnect();
          document.querySelectorAll("label").forEach((label) => {
            const control = label.control || label.querySelector("input,select,textarea");
            const walker = document.createTreeWalker(label, NodeFilter.SHOW_TEXT), texts = [];
            while (walker.nextNode()) {
              const node = walker.currentNode;
              if (node.parentElement.closest("input,select,textarea,button,small,.unit-combobox,.upload-zone")) continue;
              if (control && control.compareDocumentPosition(node) & Node.DOCUMENT_POSITION_FOLLOWING) continue;
              texts.push(node);
            }
            let marked = false;
            for (const node of texts) {
              const value = node.data.replace(/[（(]\s*(?:选填|非必填)\s*[）)]/g, "").replace(/\s*[*＊★]+\s*$/u, " *");
              if (value.includes("*")) marked = true;
              if (node.data !== value) node.data = value;
            }
            if (control?.required && !marked) {
              const caption = texts.find((node) => node.data.trim());
              if (caption) caption.data = caption.data.trimEnd() + " *";
            }
          });
          observer.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["required"] });
        }
        const observer = new MutationObserver(() => {
          if (!queued) {
            queued = true;
            queueMicrotask(scan);
          }
        });
        scan();
      })();
    }
    for (const key of Object.keys(sessionStorage)) if (key.startsWith("platform_login_tab:")) sessionStorage.removeItem(key);
    window.PlatformLogin = { save() {
    }, restore() {
    }, passwordChanged() {
    } };
  }
  install();
})();
