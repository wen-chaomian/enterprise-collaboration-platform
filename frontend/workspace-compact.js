(function() {
  "use strict";
  function install() {
    (() => {
      const attached = /* @__PURE__ */ new WeakSet();
      let pending = false;
      function update() {
        pending = false;
        document.querySelectorAll(".platform-sidebar-toggle,#workspace #collapse").forEach((button) => {
          const root = button.closest(".shell,#appView,#workspace"), aside = root?.querySelector(":scope>aside");
          if (!aside) return;
          const owner = button.closest("main");
          if (owner && !owner.getClientRects().length) {
            const visibleMain = [...root.querySelectorAll(":scope>main")].find((main) => main.getClientRects().length);
            if (visibleMain) visibleMain.prepend(button);
          }
          if (!attached.has(button)) {
            attached.add(button);
            button.classList.add("workspace-edge-toggle");
            button.type = "button";
            new ResizeObserver(schedule).observe(aside);
            button.addEventListener("click", schedule);
          }
          const visible = root.getClientRects().length > 0, phone = innerWidth <= 760;
          const collapsed = root.classList.contains("platform-sidebar-collapsed") || document.body.classList.contains("collapsed");
          const label = collapsed ? "展开栏目" : "收起栏目";
          const text = phone ? "☰" : collapsed ? "›" : "‹";
          if (button.textContent !== text) button.textContent = text;
          button.title = label;
          button.setAttribute("aria-label", label);
          button.setAttribute("aria-expanded", String(!collapsed));
          button.style.setProperty("--sidebar-edge", Math.max(0, aside.getBoundingClientRect().right - 12) + "px");
          button.style.visibility = visible ? "visible" : "hidden";
        });
      }
      function schedule() {
        if (!pending) {
          pending = true;
          requestAnimationFrame(update);
        }
      }
      new MutationObserver(schedule).observe(document.documentElement, { subtree: true, childList: true, attributes: true, attributeFilter: ["class", "hidden"] });
      window.addEventListener("resize", schedule, { passive: true });
      window.addEventListener("scroll", schedule, { passive: true });
      schedule();
    })();
  }
  install();
})();
