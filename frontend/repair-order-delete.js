(function() {
  "use strict";
  function install() {
    window.RepairOrderDelete = (() => {
      let busy = false;
      const dialog = document.createElement("dialog");
      dialog.setAttribute("aria-label", "删除维修单");
      dialog.style.cssText = "width:min(460px,92vw);box-sizing:border-box;border:0;border-radius:14px;padding:24px;color:#172033";
      dialog.addEventListener("cancel", (event) => event.preventDefault());
      document.body.append(dialog);
      async function open(id, request, onDeleted) {
        if (busy || dialog.open) return;
        busy = true;
        try {
          const order = await request("/api/orders/" + encodeURIComponent(id));
          if (!order) throw Error("订单已删除，请刷新列表");
          if (order.status === 4) throw Error("已完结订单仅管理员可以删除");
          dialog.innerHTML = '<button type="button" data-close aria-label="关闭删除确认" style="float:right">×</button><h2>删除维修单</h2><p data-number></p><p>确认删除此维修单？删除后订单将不再显示，也不再计入统计。</p><p data-error role="alert" style="color:#b42318"></p><button type="button" data-confirm style="margin-top:16px;padding:10px 18px;background:#b42318;color:white;border:0;border-radius:8px">确认删除</button>';
          dialog.querySelector("[data-number]").textContent = "快递单号：" + order.trackingNo;
          dialog.querySelector("[data-close]").onclick = () => {
            if (!busy) dialog.close();
          };
          dialog.querySelector("[data-confirm]").onclick = async () => {
            if (busy) return;
            busy = true;
            dialog.querySelectorAll("button").forEach((b) => b.disabled = true);
            try {
              await request("/api/orders/" + encodeURIComponent(id) + "/delete", { method: "POST", headers: { "If-Match": order.version }, body: JSON.stringify({ confirm: true }) });
              dialog.close();
              await onDeleted(id);
              PlatformUI.success("维修单已删除");
            } catch (error) {
              dialog.querySelector("[data-error]").textContent = error.message;
            } finally {
              busy = false;
              dialog.querySelectorAll("button").forEach((b) => b.disabled = false);
            }
          };
          dialog.showModal();
        } catch (error) {
          PlatformUI.error(error.message);
        } finally {
          busy = false;
        }
      }
      return { open };
    })();
  }
  install();
})();
