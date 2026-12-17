(function() {
  "use strict";
  function install() {
    window.OrderCommunication = /* @__PURE__ */ (() => {
      const escape = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
      function cell(order) {
        const latest = order.latestCommunication;
        const badge = order.unreadMessageCount ? `<span class="communication-unread">新沟通 ${order.unreadMessageCount}</span>` : "";
        if (!latest) return "";
        return `<div class="communication-cell">${badge}<span class="communication-text" tabindex="0" data-full-text="${escape(latest.text)}">${escape(latest.text)}</span><small>${escape(latest.operator || "")} · ${escape(window.BeijingTime?.display(latest.time) || latest.time || "")}</small></div>`;
      }
      function compare(a, b) {
        const urgent = Number(!!b.urgent) - Number(!!a.urgent);
        if (urgent) return urgent;
        if (a.urgent && b.urgent) {
          const priority = String(b.urgentAt || "").localeCompare(String(a.urgentAt || ""));
          if (priority) return priority;
        }
        return String(b.updatedAt || b.createdAt || "").localeCompare(String(a.updatedAt || a.createdAt || "")) || String(b.id).localeCompare(String(a.id));
      }
      function timeSorter(field) {
        let direction = -1, active = false, baseline = /* @__PURE__ */ new Map();
        const stamp = (x) => JSON.stringify([x.updatedAt || x.updated_at || x.createdAt || x.created_at || "", x.logs?.length || 0, x.serviceMessages?.length || 0, x.repairAudit?.length || 0, x.billingAudit?.length || 0]);
        const pending2 = (x) => !!(x.hasUnreadUpdate || x.unreadMessageCount || !baseline.has(x.id) || stamp(x) !== baseline.get(x.id));
        return {
          get direction() {
            return direction;
          },
          get active() {
            return active;
          },
          toggle(rows) {
            if (!active) {
              active = true;
              direction = -1;
            } else if (direction === -1) direction = 1;
            else active = false;
            baseline = new Map(rows.map((x) => [x.id, stamp(x)]));
          },
          compare(a, b) {
            if (!active) return compare(a, b);
            const urgent = Number(!!b.urgent) - Number(!!a.urgent);
            if (urgent) return urgent;
            if (a.urgent && b.urgent) return compare(a, b);
            const changes = Number(pending2(b)) - Number(pending2(a));
            if (changes) return changes;
            if (pending2(a) && pending2(b)) return compare(a, b);
            const left = a[field] || "", right = b[field] || "";
            if (!left || !right) return Number(!left) - Number(!right) || String(b.id).localeCompare(String(a.id));
            return String(left).localeCompare(String(right)) * direction || String(b.id).localeCompare(String(a.id));
          }
        };
      }
      const pending = /* @__PURE__ */ new Map();
      async function read(order, request, lookup, render) {
        if (!order?.unreadMessageCount && !order?.hasUnreadUpdate && !order?.repairPlanUnread || !order.messageReadDigest) return;
        const key = order.id + ":" + order.messageReadDigest + ":" + (order.updateReadCount || 0) + ":" + (order.repairPlanRevision || 0);
        if (pending.has(key)) return pending.get(key);
        const task = (async () => {
          try {
            const result = await request("/api/orders/" + encodeURIComponent(order.id) + "/messages-read", {
              method: "POST",
              feedback: false,
              body: JSON.stringify({ count: order.messageReadCount, digest: order.messageReadDigest, updateCount: order.updateReadCount || 0, planRevision: order.repairPlanRevision || 0 })
            });
            for (const target of /* @__PURE__ */ new Set([order, lookup(order.id)])) {
              if (target?.messageReadDigest === result.messageReadDigest) target.unreadMessageCount = result.unreadMessageCount;
              if (target && target.repairPlanRevision === result.repairPlanRevision) target.repairPlanUnread = result.repairPlanUnread;
              if (target && target.updateReadCount === result.updateReadCount) target.hasUnreadUpdate = result.hasUnreadUpdate;
            }
            render();
          } catch (error) {
            window.PlatformUI?.error(error.message || "未能保存阅读状态，请重新打开完整档案");
          } finally {
            pending.delete(key);
          }
        })();
        pending.set(key, task);
        return task;
      }
      const updateBadge = (order) => order.hasUnreadUpdate ? '<span class="communication-unread order-update-badge">待处理</span>' : "";
      function repairResultText(order) {
        if (order.repairOutcome) return order.repairOutcome;
        const status = order.feeReconfirm && order.feeResumeStatus >= 0 ? order.feeResumeStatus : order.status;
        return [3, 4, 11].includes(status) || [9, 10].includes(status) && !!order.supplierResult ? "已完成" : "未完成";
      }
      return { cell, compare, read, updateBadge, timeSorter, repairResultText };
    })();
    (() => {
      const tip = document.createElement("div");
      tip.className = "order-text-preview";
      tip.setAttribute("role", "tooltip");
      tip.id = "orderTextPreview";
      tip.hidden = true;
      document.body.append(tip);
      let target = null;
      const hide = () => {
        target?.removeAttribute("aria-describedby");
        target = null;
        tip.hidden = true;
      };
      const show = (el) => {
        if (!el) return;
        hide();
        target = el;
        tip.textContent = el.dataset.fullText;
        tip.hidden = false;
        el.setAttribute("aria-describedby", tip.id);
        const r = el.getBoundingClientRect(), above = r.top - 13, below = innerHeight - r.bottom - 13, up = above > below;
        tip.style.maxHeight = Math.max(40, Math.min(innerHeight * 0.7, up ? above : below)) + "px";
        const w = tip.offsetWidth, h = tip.offsetHeight;
        tip.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 8)) + "px";
        tip.style.top = Math.max(8, up ? r.top - h - 5 : r.bottom + 5) + "px";
      };
      document.addEventListener("pointerover", (e) => {
        const el = e.target.closest("[data-full-text]");
        if (el && el !== target) show(el);
      });
      document.addEventListener("pointerout", (e) => {
        if (target && !target.contains(e.relatedTarget) && !tip.contains(e.relatedTarget)) hide();
      });
      document.addEventListener("focusin", (e) => show(e.target.closest("[data-full-text]")));
      tip.addEventListener("pointerleave", hide);
      document.addEventListener("focusout", hide);
      document.addEventListener("scroll", (e) => {
        if (target && !tip.contains(e.target)) {
          const r = target.getBoundingClientRect();
          if (r.bottom < 0 || r.top > innerHeight || r.right < 0 || r.left > innerWidth) hide();
          else show(target);
        }
      }, true);
      window.addEventListener("resize", hide);
      document.addEventListener("keydown", (e) => {
        if (e.key === "Escape") hide();
      });
      const style = document.createElement("style");
      style.textContent = ".order-text-preview{box-sizing:border-box;position:fixed;z-index:10000;max-width:min(560px,calc(100vw - 16px));max-height:70vh;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;padding:12px 16px;border:1px solid #cdd9e9;border-radius:9px;background:#fff;color:#172033;box-shadow:0 6px 24px #17203333;font-size:14px;line-height:1.6;pointer-events:auto}.order-text-preview[hidden]{display:none}";
      document.head.append(style);
      let frame = 0;
      const fit = () => {
        frame = 0;
        document.querySelectorAll(".repair-long-content").forEach((box) => {
          const text = box.querySelector(".repair-diagnosis-text,.communication-text");
          if (!text) return;
          const other = [...box.querySelectorAll(".communication-unread,small")].reduce((n, el) => n + el.getBoundingClientRect().height + 4, 0), line = parseFloat(getComputedStyle(text).lineHeight) || 22;
          const lines = Math.max(1, Math.floor((box.clientHeight - other) / line));
          if (text.style.webkitLineClamp !== String(lines)) text.style.webkitLineClamp = String(lines);
        });
      };
      const queue = () => {
        if (!frame) frame = requestAnimationFrame(fit);
      };
      new MutationObserver(queue).observe(document.body, { childList: true, subtree: true });
      new ResizeObserver(queue).observe(document.body);
      window.addEventListener("resize", queue);
    })();
  }
  install();
})();
