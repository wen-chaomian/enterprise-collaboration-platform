(function() {
  "use strict";
  function install() {
    window.RepairDrafts = (() => {
      let request, user, changed, source, preview, busy = false, revision = 0;
      const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
      const style = document.createElement("style");
      style.textContent = ".draft-mask{position:fixed;inset:0;z-index:1200;background:#17203380;display:grid;place-items:center}.draft-mask[hidden]{display:none}.draft-modal{background:white;border-radius:16px;width:900px;max-width:94vw;max-height:90vh;display:flex;flex-direction:column;color:#172033}.draft-header{display:flex;justify-content:space-between;align-items:center;padding:18px 22px;border-bottom:1px solid #e3e9f1}.draft-header h2{margin:0;font-size:20px}.draft-header button{border:1px solid #dce2ea;background:white;border-radius:8px;width:36px;height:36px;cursor:pointer}.draft-body{overflow:auto;padding:22px}.draft-body input,.draft-body select{font:inherit;padding:10px;border:1px solid #dce2ea;border-radius:8px;box-sizing:border-box}.draft-query{display:flex;gap:12px}.draft-query input{flex:1;min-width:0}.draft-query button,.draft-confirm{background:#1769e0;color:white;border:0;border-radius:8px;padding:10px 16px;cursor:pointer}.draft-comparison{display:grid;grid-template-columns:1fr 1fr;gap:18px}.draft-record{min-width:0;background:#f6f8fc;border-radius:12px;padding:16px;margin:16px 0}.draft-record p{white-space:pre-wrap;overflow-wrap:anywhere;color:#172033;line-height:1.6;margin:8px 0}.draft-record h3{margin:0 0 10px}.draft-warning{color:#a55e00;background:#fff2d8;padding:12px;border-radius:8px}.draft-conflict{display:block;margin:12px 0}.draft-error{color:#b42318;margin-top:12px}.draft-modal button:disabled{opacity:.5;cursor:default}@media(max-width:650px){.draft-comparison{grid-template-columns:1fr}}";
      document.head.append(style);
      const mask = document.createElement("div");
      mask.className = "draft-mask";
      mask.hidden = true;
      mask.innerHTML = '<section class="draft-modal" role="dialog" aria-modal="true" aria-labelledby="draftTitle"><div class="draft-header"><h2 id="draftTitle">补填快递单号</h2><button type="button" aria-label="关闭">×</button></div><div class="draft-body"></div></section>';
      document.body.append(mask);
      const body = mask.querySelector(".draft-body"), title = mask.querySelector("h2"), close = mask.querySelector(".draft-header button");
      close.onclick = () => {
        if (busy) return;
        revision++;
        window.OrderVideos?.release(body);
        mask.hidden = true;
        body.innerHTML = "";
      };
      function record(item, label) {
        const facts = [["原编号", item.id], ["快递单号", item.pendingTracking ? "待补单号" : item.trackingNo], ["建立时间", item.createdAt], ["维修单位", item.supplierName], ["产品", item.product], ["客户", item.customer], ["客户渠道", item.customerChannel], ["客户标识", item.customerId], ["电话", item.phone], ["收件信息", item.address], ["签收日期", item.receivedDate], ["原因", item.reason], ["故障描述", item.faultDetail], ["备注", item.note], ["内部备注", item.servicePrivateNote], ["归属客服", item.ownerService], ["检测说明", item.diagnosis || item.supplierDiagnosis], ["维修结果", item.result || item.supplierResult]];
        return `<article class="draft-record"><h3>${esc(label)}</h3>${facts.filter(([, v]) => v).map(([k, v]) => `<p><b>${esc(k)}：</b>${esc(v)}</p>`).join("")}${AttachmentFiles.html(item.faultImages || [])}${window.OrderVideos?.gallery(item.id, item.faultVideos || [], "故障视频") || ""}</article>`;
      }
      function error(message) {
        body.querySelector(".draft-error").textContent = message;
      }
      async function run(action) {
        if (busy) return;
        busy = true;
        close.disabled = true;
        body.querySelectorAll("button").forEach((b) => b.disabled = true);
        try {
          await action();
        } catch (e) {
          error(e.message || "操作失败，请重试");
        } finally {
          busy = false;
          close.disabled = false;
          body.querySelectorAll("button").forEach((b) => b.disabled = false);
          const confirm2 = body.querySelector(".draft-confirm");
          if (confirm2) confirm2.disabled = !!preview?.requiresAdmin && user().role !== "admin";
        }
      }
      async function open(id) {
        if (busy) return;
        window.OrderVideos?.release(body);
        const ticket = ++revision;
        mask.hidden = false;
        title.textContent = "补填快递单号";
        body.innerHTML = '<p>正在读取…</p><p class="draft-error" role="status"></p>';
        preview = null;
        await run(async () => {
          source = await request("/api/orders/" + encodeURIComponent(id));
          if (ticket !== revision) return;
          if (!source?.pendingTracking || source.mergedInto) throw Error("该预登记记录已处理，请刷新列表");
          body.innerHTML = '<div class="draft-query"><input aria-label="快递单号" maxlength="100" placeholder="填写实际快递单号"><button type="button">查询并核对</button></div><div class="draft-result"></div><p class="draft-error" role="status"></p>';
          body.querySelector(".draft-query button").onclick = lookup;
          body.querySelector("input").oninput = () => {
            preview = null;
            body.querySelector(".draft-result").innerHTML = "";
            error("");
          };
        });
      }
      async function lookup() {
        await run(async () => {
          const number = body.querySelector("input").value.trim();
          if (!number) throw Error("请填写快递单号");
          preview = await request("/api/orders/" + source.id + "/bind-tracking", { method: "POST", headers: { "If-Match": source.version }, body: JSON.stringify({ trackingNo: number }) });
          preview.number = number;
          const target = preview.existing, admin = user().role === "admin", canResolve = ["service", "admin"].includes(user().role);
          body.querySelector(".draft-result").innerHTML = `<div class="draft-comparison">${record(preview.draft, "客服预登记")}${target ? record(target, "已有维修单") : '<div class="draft-record">未发现同单号订单，确认后将进入维修流程。</div>'}</div>${preview.conflicts.length || preview.warnings.length ? `<p class="draft-warning">${!preview.requiresAdmin || admin ? "请核对以下冲突。原资料仍保留在预登记档案中。" : "订单存在特殊情况，请管理员从维修订单管理中处理。"}${preview.warnings.map(esc).map((x) => "<br>" + x).join("")}</p>` : ""}${preview.conflicts.map((c) => `<label class="draft-conflict"><b>${esc(c.label)}</b><p>预登记：${esc(c.draft)}<br>已有订单：${esc(c.existing)}</p>${canResolve ? `<select data-resolution="${esc(c.key)}"><option value="">请选择保留哪份资料</option><option value="existing">保留已有维修单资料</option><option value="draft">使用预登记资料</option></select>` : ""}</label>`).join("")}<button type="button" class="draft-confirm">${target ? "确认关联为同一订单" : "确认补填并进入维修流程"}</button>`;
          body.querySelector(".draft-confirm").onclick = confirm;
          error("");
        });
      }
      async function confirm() {
        await run(async () => {
          if (!preview) return;
          const resolutions = {};
          for (const select of body.querySelectorAll("[data-resolution]")) {
            if (!select.value) throw Error("请逐项确认冲突资料");
            resolutions[select.dataset.resolution] = select.value;
          }
          await request("/api/orders/" + source.id + "/bind-tracking", { method: "POST", headers: { "If-Match": source.version }, body: JSON.stringify({ trackingNo: preview.number, confirm: true, targetId: preview.existing?.id || "", targetVersion: preview.existing?.version || "", resolutions }) });
          mask.hidden = true;
          revision++;
          PlatformUI.success(preview.existing ? "已关联，双方资料和原维修进度已保留" : "单号已补填，已进入维修流程");
          await changed();
        });
      }
      async function archive(id) {
        if (busy) return;
        window.OrderVideos?.release(body);
        const ticket = ++revision;
        mask.hidden = false;
        title.textContent = "原预登记记录";
        body.innerHTML = '<p>正在读取…</p><p class="draft-error" role="status"></p>';
        await run(async () => {
          const item = await request("/api/orders/" + encodeURIComponent(id));
          if (ticket !== revision) return;
          body.innerHTML = record(item, "原预登记资料") + (item.logs || []).map((l) => `<p>${esc(l.time)} · ${esc(l.operator)} · ${esc(l.text)}</p>`).join("") + '<p class="draft-error" role="status"></p>';
        });
      }
      function mount(options) {
        ({ request, user, changed } = options);
        if (user()?.role === "admin") window.OrderVideos?.configure({ token: () => user()?.token || "" });
      }
      return { mount, open, archive };
    })();
  }
  install();
})();
