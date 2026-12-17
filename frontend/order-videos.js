(function() {
  "use strict";
  const sizeLabel = (bytes) => Number(bytes) < 1024 * 1024 ? Math.max(1, Math.round(Number(bytes) / 1024)) + " KB" : (Number(bytes) / 1024 / 1024).toFixed(1) + " MB";
  const vueDrafts = /* @__PURE__ */ new WeakMap();
  function validateNewVideos(items, files) {
    const newFiles = [], known = new Set(items.map((x) => {
      const f = x.meta || x.file;
      return JSON.stringify([f.name, Number(f.size)]);
    }));
    for (const file of files) {
      const key = JSON.stringify([file.name, Number(file.size)]);
      if (!known.has(key)) {
        known.add(key);
        newFiles.push(file);
      }
    }
    if (!newFiles.length) return { added: [], error: files.length ? "该视频已添加，无需重复上传" : "" };
    if (items.length + newFiles.length > 3) return { added: [], error: "新旧视频合计最多3段" };
    if (newFiles.some((f) => !f.size || f.size > 150 * 1024 * 1024)) return { added: [], error: "每段视频须大于0且不超过150MB" };
    if (newFiles.some((f) => !/\.(mp4|mov)$/i.test(f.name))) return { added: [], error: "请上传MP4/MOV视频" };
    return { added: newFiles, error: "" };
  }
  function install() {
    (function() {
      let config = { base: "", token: () => "" };
      const editors = /* @__PURE__ */ new WeakMap(), urls = /* @__PURE__ */ new Map();
      const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
      function editor(items = [], label = "检测视频") {
        return `<div class="order-video-editor" data-videos="${esc(JSON.stringify(items))}"><label>${esc(label)}（最多3个，每个150MB）<input type="file" accept="video/mp4,video/quicktime,.mp4,.mov" multiple data-video-input hidden></label><button type="button" data-video-pick>上传视频</button><div class="video-upload-zone" tabindex="0" role="group" aria-label="视频拖拽上传区"><div class="video-upload-hint">将视频拖到框内，或点击上传视频（MP4 / MOV）</div><div data-video-list></div></div><p class="video-status" role="status"></p></div>`;
      }
      function mount(root) {
        for (const host of root.querySelectorAll(".order-video-editor")) {
          let add = function(files) {
            if (busy()) return PlatformUI.message("正在处理，请稍候再添加视频");
            const { added: newFiles, error } = validateNewVideos(state.items, files);
            if (error) return PlatformUI.message(error);
            if (!newFiles.length) return;
            state.items.push(...newFiles.map((file) => ({ file })));
            draw(state);
            host.dispatchEvent(new Event("input", { bubbles: true }));
          };
          if (host.hasAttribute("data-vue-video") || editors.has(host)) continue;
          const state = { host, items: JSON.parse(host.dataset.videos || "[]").map((meta) => ({ meta })) };
          editors.set(host, state);
          const input = host.querySelector("[data-video-input]"), zone = host.querySelector(".video-upload-zone");
          const busy = () => input.disabled || !!host.closest("form,.sheet,.modal")?.querySelector('button[aria-busy="true"],button[type="submit"]:disabled');
          host.querySelector("[data-video-pick]").onclick = () => {
            if (!busy()) input.click();
          };
          input.addEventListener("change", () => {
            const files = [...input.files];
            input.value = "";
            add(files);
          });
          host.addEventListener("dragover", (event) => {
            if (![...event.dataTransfer?.types || []].includes("Files")) return;
            event.preventDefault();
            event.stopPropagation();
            event.dataTransfer.dropEffect = busy() ? "none" : "copy";
            if (!busy()) zone.classList.add("video-upload-drag");
          });
          host.addEventListener("drop", (event) => {
            if (![...event.dataTransfer?.types || []].includes("Files")) return;
            event.preventDefault();
            event.stopPropagation();
            zone.classList.remove("video-upload-drag");
            add([...event.dataTransfer.files]);
          });
          host.addEventListener("dragleave", (event) => {
            if (!host.contains(event.relatedTarget)) zone.classList.remove("video-upload-drag");
          });
          draw(state);
        }
      }
      function draw(state) {
        const list = state.host.querySelector("[data-video-list]");
        list.innerHTML = "";
        state.items.forEach((entry, index) => {
          const row = document.createElement("div");
          row.className = "video-file";
          const name = document.createElement("span");
          const item = entry.meta || entry.file;
          name.textContent = `${item.name} · ${sizeLabel(item.size)}`;
          const remove = document.createElement("button");
          remove.type = "button";
          remove.textContent = "移除";
          remove.onclick = () => {
            state.items.splice(index, 1);
            draw(state);
            state.host.dispatchEvent(new Event("input", { bubbles: true }));
          };
          row.append(name, remove);
          list.append(row);
        });
      }
      function capture(root) {
        const host = root?.querySelector(".order-video-editor");
        const read = host && vueDrafts.get(host);
        if (read) return { host, items: [...read()] };
        const state = host && editors.get(host);
        return state ? { host, items: [...state.items] } : null;
      }
      async function request(path, options = {}) {
        const controller = new AbortController(), timer = setTimeout(() => controller.abort(), 18e4);
        try {
          const response = await fetch(config.base + path, { ...options, signal: controller.signal, headers: { Authorization: "Bearer " + config.token(), ...options.headers || {} } });
          if (response.status === 202) return null;
          if (!response.ok) {
            let message = "视频请求失败";
            try {
              message = (await response.json()).message || message;
            } catch {
            }
            throw Error(message);
          }
          return options.method === "POST" ? (await response.json()).data : await response.blob();
        } catch (e) {
          if (e.name === "AbortError") throw Error("视频传输超时，请检查网络后重试");
          throw e;
        } finally {
          clearTimeout(timer);
        }
      }
      async function prepare(draft, oid, kind) {
        if (!draft) return void 0;
        const status = draft.host.querySelector(".video-status");
        try {
          const version = oid != null && !kind ? config.orderVersion?.(oid) : null;
          const result = [];
          for (let index = 0; index < draft.items.length; index++) {
            const item = draft.items[index];
            if (!item.meta) {
              if (oid != null && !kind && !version) throw Error("未取得订单版本，请重新打开订单后上传；当前输入已保留");
              status.textContent = `正在上传视频 ${index + 1}/${draft.items.length}…`;
              item.meta = await request((kind === "return-deduction" ? "/api/return-orders/" + encodeURIComponent(oid) + "/deduction-videos" : kind === "return" ? "/api/return-videos" : oid == null ? "/api/fault-videos" : "/api/orders/" + encodeURIComponent(oid) + "/videos") + "?name=" + encodeURIComponent(item.file.name), { method: "POST", headers: { "Content-Type": item.file.type || "application/octet-stream", ...version ? { "If-Match": version } : {} }, body: item.file });
            }
            result.push(item.meta);
          }
          status.textContent = "";
          return result;
        } catch (e) {
          status.textContent = e.message;
          throw e;
        }
      }
      function gallery(oid, items = [], label = "检测视频", kind = "orders") {
        if (!items.length) return "";
        return `<div class="order-video-gallery"><h3>${esc(label)}</h3>${items.map((item) => `<div class="order-video-card"><div class="video-file"><span>${esc(item.name)} · ${sizeLabel(item.size)}</span><button type="button" data-video-name="${esc(item.name)}" data-play-order-video="${esc(item.id)}" data-order-id="${esc(oid)}" data-video-kind="${esc(kind)}">查看视频</button></div><div class="video-player"></div></div>`).join("")}</div>`;
      }
      function faultGallery(order) {
        const photos = (order.faultImages || []).filter((p) => window.AttachmentFiles?.valid(p));
        if (!order.faultDetail && !photos.length && !(order.faultVideos || []).length) return "";
        return `<section class="fault-details"><h3>故障详情</h3><p class="video-play-hint">客服提供</p>${order.faultDetail ? `<p class="fault-description">${esc(order.faultDetail)}</p>` : ""}<div class="fault-photo-grid">${window.AttachmentFiles?.html(photos) || ""}</div>${gallery(order.id, order.faultVideos || [], "故障视频")}</section>`;
      }
      function release(root) {
        for (const [node, url] of urls) if (root.contains(node)) {
          URL.revokeObjectURL(url);
          urls.delete(node);
        }
      }
      document.addEventListener("click", (event) => {
        const button = event.target.closest("[data-play-order-video]");
        if (!button || button.disabled) return;
        const buttons = [...button.closest(".order-video-gallery").querySelectorAll("[data-play-order-video]")];
        AttachmentFiles.openGallery(buttons.map((node) => ({ name: node.dataset.videoName || "视频", video: true, download: () => request((node.dataset.videoKind === "finance-repairs" ? "/api/finance-orders/repairs/" : node.dataset.videoKind === "finance-returns" ? "/api/finance-orders/returns/" : node.dataset.videoKind === "return-orders" ? "/api/return-orders/" : "/api/orders/") + encodeURIComponent(node.dataset.orderId) + "/videos/" + encodeURIComponent(node.dataset.playOrderVideo)), load: async ({ isCurrent = () => true, onStatus = () => {
        }, format = "mp4" } = {}) => {
          const path = (node.dataset.videoKind === "finance-repairs" ? "/api/finance-orders/repairs/" : node.dataset.videoKind === "finance-returns" ? "/api/finance-orders/returns/" : node.dataset.videoKind === "return-orders" ? "/api/return-orders/" : "/api/orders/") + encodeURIComponent(node.dataset.orderId) + "/videos/" + encodeURIComponent(node.dataset.playOrderVideo);
          for (let attempt = 0; attempt < 600 && isCurrent(); attempt++) {
            const blob = await request(path + "?playback=1&format=" + encodeURIComponent(format));
            if (blob) return blob;
            onStatus("正在准备兼容视频，首次打开可能需要稍等…");
            await new Promise((resolve) => setTimeout(resolve, 2e3));
          }
          throw Error("视频准备超时，请稍后重新加载");
        } })), buttons.indexOf(button), "视频预览");
      });
      new MutationObserver(() => {
        for (const [node, url] of urls) if (!node.isConnected) {
          URL.revokeObjectURL(url);
          urls.delete(node);
        }
      }).observe(document.body, { childList: true, subtree: true });
      const uploadStyle = document.createElement("style");
      uploadStyle.textContent = ".order-video-editor input[hidden]{display:none!important}.order-video-editor [data-video-pick]{display:inline-flex;margin-top:8px;padding:9px 13px;border:1px solid #cdddf5;border-radius:9px;background:#fff;color:#1769e0;font:inherit;cursor:pointer}.video-upload-zone{box-sizing:border-box;min-height:130px;margin:12px 0;padding:16px;border:1px solid #cbd7e7;border-radius:10px;background:#fff;font-size:13px;line-height:1.6}.video-upload-hint{text-align:center;color:#8a94a6;padding:12px 0}.video-upload-zone:focus,.video-upload-drag{outline:0;border-color:#1769e0;background:#edf5ff}";
      document.head.appendChild(uploadStyle);
      const style = document.createElement("style");
      style.textContent = ".order-video-editor{margin:16px 0}.video-file{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:10px 0}.video-file span{overflow-wrap:anywhere;min-width:0;flex:1}.video-file button{flex-shrink:0;border:1px solid #cbd8e8;border-radius:8px;background:#fff;color:#1769e0;padding:8px 12px;font:inherit}.video-status,.video-play-hint{font-size:13px;color:#69798f}.order-video-gallery{margin:18px 0}.order-video-card{border:1px solid #dfe7f1;border-radius:12px;padding:12px;margin:10px 0}.video-player video{display:block;width:100%;max-height:420px;background:#172033;border-radius:8px}.video-player a{display:inline-block;margin:4px 0;color:#1769e0}";
      style.textContent += ".fault-details{margin:18px 0;padding:16px;border:1px solid #dfe7f1;border-radius:12px}.fault-description{white-space:pre-wrap;overflow-wrap:anywhere}.fault-photo-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px}.fault-photo{padding:0;border:1px solid #dfe7f1;border-radius:8px;overflow:hidden;background:white;cursor:zoom-in}.fault-photo img{display:block;width:100%;height:110px;object-fit:cover}.fault-photo-dialog{max-width:94vw;max-height:94vh;border:0;border-radius:12px;padding:16px}.fault-photo-dialog::backdrop{background:#0009}.fault-photo-dialog img{display:block;max-width:85vw;max-height:78vh;object-fit:contain}.fault-photo-dialog button{display:block;margin:0 0 12px auto;padding:8px 20px}";
      document.head.appendChild(style);
      window.OrderVideos = { configure: (options) => {
        config = { ...config, ...options };
      }, editor, mount, capture, prepare, gallery, faultGallery, release };
    })();
  }
  install();
})();
