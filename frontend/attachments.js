(function() {
  "use strict";
  function install() {
    (function() {
      let workspaceRequest;
      function useRequest(request) {
        workspaceRequest = request;
        return () => {
          if (workspaceRequest === request) workspaceRequest = null;
        };
      }
      const types = { apng: "image/apng", jxl: "image/jxl", jp2: "image/jp2", jpf: "image/jpx", jpx: "image/jpx", psd: "image/vnd.adobe.photoshop", tga: "image/x-tga", pcx: "image/x-pcx", pnm: "image/x-portable-anymap", ppm: "image/x-portable-pixmap", pgm: "image/x-portable-graymap", pbm: "image/x-portable-bitmap", xbm: "image/x-xbitmap", xpm: "image/x-xpixmap", cur: "image/x-icon", emf: "image/emf", wmf: "image/wmf", raw: "image/x-raw", dng: "image/x-adobe-dng", cr2: "image/x-canon-cr2", cr3: "image/x-canon-cr3", nef: "image/x-nikon-nef", arw: "image/x-sony-arw", raf: "image/x-fuji-raf", orf: "image/x-olympus-orf", rw2: "image/x-panasonic-rw2", jpg: "image/jpeg", jpeg: "image/jpeg", jpe: "image/jpeg", ipg: "image/jpeg", png: "image/png", gif: "image/gif", webp: "image/webp", bmp: "image/bmp", avif: "image/avif", heic: "image/heic", heif: "image/heif", tif: "image/tiff", tiff: "image/tiff", ico: "image/x-icon", svg: "image/svg+xml", jfif: "image/jpeg", pdf: "application/pdf" };
      const accept = "image/*,application/pdf," + Object.keys(types).map((x) => "." + x).join(",");
      const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
      const mime = (file) => types[String(file.name || "").split(".").pop().toLowerCase()] || (/^(image\/[\w.+-]+|application\/pdf)$/.test(file.type || "") ? file.type : "");
      const supports = (file) => !!mime(file);
      const reference = (item) => typeof item?.data === "string" && item.data.startsWith("/api/attachment?");
      const valid = (item) => reference(item) || typeof item?.data === "string" && /^data:(image\/[\w.+-]+|application\/pdf);base64,[A-Za-z0-9+/]+={0,2}$/.test(item.data);
      const pdf = (item) => item.data?.startsWith("data:application/pdf;") || reference(item) && /\.pdf$/i.test(item.name || "");
      const decodable = (item) => /^data:image\/(jpeg|jpg|png|gif|webp|avif|bmp|svg\+xml|x-icon);/.test(item.data || "");
      function read(file) {
        return new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onerror = () => reject(Error("文件读取失败"));
          reader.onload = () => resolve(String(reader.result));
          reader.readAsDataURL(file);
        });
      }
      const MAX_FILE_BYTES = 20 * 1024 * 1024;
      const byteSize = (data) => {
        const b = data.slice(data.indexOf(",") + 1);
        return b.length * 3 / 4 - (b.endsWith("==") ? 2 : b.endsWith("=") ? 1 : 0);
      };
      async function prepare(file, limit = MAX_FILE_BYTES) {
        if (file.size > limit) throw Error("单个图片/PDF不能超过" + limit / 1024 / 1024 + "MB");
        const type = mime(file);
        if (!type) throw Error("请选择图片/PDF文件");
        let data = await read(file);
        data = "data:" + type + ";base64," + data.split(",").slice(1).join(",");
        if (type.startsWith("image/") && !["image/gif", "image/svg+xml"].includes(type)) {
          data = await new Promise((resolve) => {
            const image = new Image();
            image.onerror = () => resolve(data);
            image.onload = () => {
              try {
                const scale = Math.min(1, 1600 / Math.max(image.width, image.height)), canvas = document.createElement("canvas");
                canvas.width = Math.max(1, Math.round(image.width * scale));
                canvas.height = Math.max(1, Math.round(image.height * scale));
                canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
                const compressed = canvas.toDataURL("image/jpeg", 0.78);
                resolve(compressed.length < data.length ? compressed : data);
              } catch {
                resolve(data);
              }
            };
            image.src = data;
          });
        }
        if (byteSize(data) > limit) throw Error("单个图片/PDF不能超过" + limit / 1024 / 1024 + "MB");
        const result = { name: file.name, type: data.slice(5, data.indexOf(";")), data };
        if (!valid(result)) throw Error("文件格式不正确");
        return result;
      }
      function content(item) {
        if (reference(item) && !pdf(item)) return `<span data-attachment-load="${esc(item.data)}" data-attachment-name="${esc(item.name || "附件")}" class="attachment-file-icon">加载预览…</span>`;
        return decodable(item) ? `<img src="${esc(item.data)}" alt="${esc(item.name || "附件")}" loading="lazy">` : `<span class="attachment-file-icon">${pdf(item) ? "PDF" : "图片文件"}</span>`;
      }
      let galleryId = 0;
      function html(items = []) {
        const group = "attachments-" + ++galleryId;
        return items.filter(valid).map((item) => `<button type="button" class="attachment-thumb" data-attachment-group="${group}" data-attachment-data="${esc(item.data)}" data-attachment-name="${esc(item.name || "附件")}">${content(item)}<span class="attachment-name">${esc(item.name || "附件")}</span></button>`).join("");
      }
      function thumbnail(item, label, items = [item]) {
        const node = document.createElement("button");
        node.type = "button";
        node.className = "attachment-thumb";
        node.setAttribute("aria-label", label || "查看 " + (item.name || "附件"));
        node.innerHTML = valid(item) ? content(item) + `<span class="attachment-name">${esc(item.name || "附件")}</span>` : esc(item.name || "附件");
        node.onclick = () => preview(item, label, items);
        return node;
      }
      function preview(item, label, items = [item]) {
        return openGallery(items, Math.max(0, items.indexOf(item)), label);
      }
      function imageZoom(body, image, controls) {
        const viewport = document.createElement("div");
        viewport.className = "media-image-viewport";
        viewport.setAttribute("aria-label", "图片：滚轮缩放，按住拖动");
        viewport.tabIndex = 0;
        body.append(viewport);
        viewport.append(image);
        image.draggable = false;
        const bar = document.createElement("span");
        bar.className = "media-image-tools";
        bar.innerHTML = '<button type="button" aria-label="缩小图片">−</button><output aria-label="图片缩放比例">100%</output><button type="button" aria-label="放大图片">＋</button><button type="button">还原</button>';
        controls.append(bar);
        const [minus, plus, reset] = bar.querySelectorAll("button"), percent = bar.querySelector("output");
        let scale = 1, x = 0, y = 0, width = 0, height = 0, drag = null, disposed = false;
        function paint() {
          const maxX = Math.max(0, (width * scale - viewport.clientWidth) / 2), maxY = Math.max(0, (height * scale - viewport.clientHeight) / 2);
          x = Math.max(-maxX, Math.min(maxX, x));
          y = Math.max(-maxY, Math.min(maxY, y));
          image.style.transform = `translate(calc(-50% + ${x}px),calc(-50% + ${y}px)) scale(${scale})`;
          percent.textContent = Math.round(scale * 100) + "%";
          minus.disabled = scale <= 0.25;
          plus.disabled = scale >= 5;
          viewport.style.cursor = drag ? "grabbing" : maxX || maxY ? "grab" : "default";
        }
        function fit() {
          if (disposed || !image.naturalWidth) return;
          const ratio = Math.min(1, viewport.clientWidth / image.naturalWidth, viewport.clientHeight / image.naturalHeight);
          width = image.naturalWidth * ratio;
          height = image.naturalHeight * ratio;
          image.style.width = width + "px";
          image.style.height = height + "px";
          paint();
        }
        function zoom(value, px = 0, py = 0) {
          const next = Math.max(0.25, Math.min(5, value));
          x = px - (px - x) * next / scale;
          y = py - (py - y) * next / scale;
          scale = next;
          paint();
        }
        minus.onclick = () => zoom(scale / 1.25);
        plus.onclick = () => zoom(scale * 1.25);
        reset.onclick = () => {
          scale = 1;
          x = y = 0;
          paint();
        };
        viewport.addEventListener("wheel", (e) => {
          if (!width) return;
          e.preventDefault();
          e.stopPropagation();
          const r = viewport.getBoundingClientRect();
          zoom(scale * Math.exp(-Math.max(-100, Math.min(100, e.deltaY * (e.deltaMode === 1 ? 16 : 1))) * 2e-3), e.clientX - r.left - r.width / 2, e.clientY - r.top - r.height / 2);
        }, { passive: false });
        viewport.addEventListener("pointerdown", (e) => {
          if (e.button !== 0 || drag || !width) return;
          e.preventDefault();
          drag = { id: e.pointerId, x: e.clientX, y: e.clientY, originX: x, originY: y };
          viewport.setPointerCapture(e.pointerId);
          paint();
        });
        viewport.addEventListener("pointermove", (e) => {
          if (drag?.id !== e.pointerId) return;
          x = drag.originX + e.clientX - drag.x;
          y = drag.originY + e.clientY - drag.y;
          paint();
        });
        const stop = (e) => {
          if (drag?.id === e.pointerId) {
            drag = null;
            paint();
          }
        };
        viewport.addEventListener("pointerup", stop);
        viewport.addEventListener("pointercancel", stop);
        viewport.addEventListener("lostpointercapture", stop);
        viewport.addEventListener("keydown", (e) => {
          if (["+", "=", "-", "0"].includes(e.key)) {
            e.preventDefault();
            if (e.key === "0") reset.click();
            else zoom(scale * (e.key === "-" ? 0.8 : 1.25));
          }
        });
        image.addEventListener("load", fit);
        const resize = new ResizeObserver(fit);
        resize.observe(viewport);
        if (image.complete) fit();
        return () => {
          disposed = true;
          resize.disconnect();
          image.removeEventListener("load", fit);
          bar.remove();
        };
      }
      function openGallery(items, index = 0, label = "附件预览") {
        items = [...items];
        if (!items.length) return;
        const dialog = document.createElement("dialog");
        dialog.className = "attachment-dialog media-gallery-dialog";
        dialog.setAttribute("aria-label", label || "附件预览");
        dialog.innerHTML = '<div class="media-gallery-heading"><h2></h2><button type="button" aria-label="关闭预览">×</button></div><div class="media-gallery-stage"><button type="button" class="media-gallery-arrow" data-prev aria-label="上一张">‹</button><div class="media-gallery-content" aria-live="polite"></div><button type="button" class="media-gallery-arrow" data-next aria-label="下一张">›</button></div><div class="media-gallery-controls"><span data-position></span><a hidden>下载附件</a></div>';
        const body = dialog.querySelector(".media-gallery-content"), heading = dialog.querySelector("h2"), prev = dialog.querySelector("[data-prev]"), next = dialog.querySelector("[data-next]"), position = dialog.querySelector("[data-position]"), link = dialog.querySelector("a");
        let generation = 0, url = null, closed = false, disposeImage = null, playTimer = null;
        function clear() {
          clearTimeout(playTimer);
          disposeImage?.();
          disposeImage = null;
          const player = body.querySelector("video");
          if (player) {
            player.pause();
            player.removeAttribute("src");
            player.load();
          }
          body.replaceChildren();
          if (url) {
            URL.revokeObjectURL(url);
            url = null;
          }
          link.hidden = true;
          link.removeAttribute("href");
          dialog.querySelector("[data-original-download]")?.remove();
          dialog.querySelector("[data-video-fallback]")?.remove();
        }
        async function show(value, format = "mp4") {
          index = value;
          const ticket = ++generation;
          clear();
          const source = items[index];
          heading.textContent = source.name || label || "附件预览";
          position.textContent = `${index + 1} / ${items.length}`;
          if (source.download) {
            const original = document.createElement("button");
            original.type = "button";
            original.dataset.originalDownload = "";
            original.textContent = "下载原文件";
            original.onclick = async () => {
              original.disabled = true;
              try {
                const blob = await source.download(), downloadUrl = URL.createObjectURL(blob), a = document.createElement("a");
                a.href = downloadUrl;
                a.download = source.name || "视频";
                document.body.append(a);
                a.click();
                a.remove();
                setTimeout(() => URL.revokeObjectURL(downloadUrl), 6e4);
              } catch (error) {
                original.textContent = "下载失败，点击重试";
              } finally {
                original.disabled = false;
              }
            };
            dialog.querySelector(".media-gallery-controls").append(original);
          }
          const video = !!source.video;
          prev.setAttribute("aria-label", video ? "上一个视频" : "上一张");
          next.setAttribute("aria-label", video ? "下一个视频" : "下一张");
          prev.disabled = index === 0;
          next.disabled = index === items.length - 1;
          body.textContent = "正在加载…";
          try {
            let item = source.load ? await source.load({ format, isCurrent: () => !closed && ticket === generation, onStatus: (text) => {
              if (!closed && ticket === generation) body.textContent = text;
            } }) : source;
            if (closed || ticket !== generation) return;
            if (reference(item)) {
              const request = workspaceRequest || window.attachmentRequest || (typeof apiRequest === "function" ? apiRequest : typeof api === "function" ? api : null);
              if (!request) throw Error("请重新登录后查看附件");
              item = { ...item, data: await request(item.data) };
            }
            if (closed || ticket !== generation) return;
            let blob;
            if (item instanceof Blob) blob = item;
            else {
              if (!valid(item) || reference(item)) throw Error("附件读取失败");
              const type = item.data.slice(5, item.data.indexOf(";")), bytes = Uint8Array.from(atob(item.data.split(",")[1]), (c) => c.charCodeAt(0));
              blob = new Blob([bytes], { type });
            }
            url = URL.createObjectURL(blob);
            body.replaceChildren();
            link.href = url;
            link.download = source.video ? (source.name || "视频").replace(/\.(mov|mp4)$/i, "") + "." + format : source.name || item.name || "附件";
            link.textContent = source.video ? "下载播放版本" : "下载附件";
            link.hidden = false;
            if (video || blob.type.startsWith("video/")) {
              const player = document.createElement("video");
              player.controls = true;
              player.playsInline = true;
              player.preload = "metadata";
              player.src = url;
              body.append(player);
              const fallback = () => {
                if (ticket !== generation || closed) return;
                if (source.load && format === "mp4") {
                  show(index, "webm");
                  return;
                }
                const hint = document.createElement("p");
                hint.textContent = "当前浏览器无法播放，可下载视频查看。";
                body.append(hint);
              };
              player.onerror = fallback;
              if (source.load && format === "mp4") {
                const switcher = document.createElement("button");
                switcher.type = "button";
                switcher.dataset.videoFallback = "";
                switcher.textContent = "切换兼容播放";
                switcher.onclick = fallback;
                dialog.querySelector(".media-gallery-controls").append(switcher);
                player.onplay = () => {
                  clearTimeout(playTimer);
                  playTimer = setTimeout(() => {
                    if (!player.paused && player.readyState < 2) fallback();
                  }, 8e3);
                };
                player.onplaying = () => clearTimeout(playTimer);
              }
            } else if (blob.type === "application/pdf") {
              const frame = document.createElement("iframe");
              frame.title = "PDF预览";
              frame.src = url;
              body.append(frame);
            } else {
              const image = document.createElement("img");
              image.alt = source.name || "图片";
              disposeImage = imageZoom(body, image, dialog.querySelector(".media-gallery-controls"));
              image.src = url;
              image.onerror = () => {
                if (ticket === generation) {
                  disposeImage?.();
                  disposeImage = null;
                  body.textContent = "当前浏览器无法预览此格式，可下载附件查看。";
                }
              };
            }
          } catch (error) {
            if (closed || ticket !== generation) return;
            body.textContent = error.message || "附件加载失败";
            const retry = document.createElement("button");
            retry.type = "button";
            retry.textContent = "重新加载";
            retry.onclick = () => show(index);
            body.append(retry);
          }
        }
        prev.onclick = () => {
          if (index > 0) show(index - 1);
        };
        next.onclick = () => {
          if (index < items.length - 1) show(index + 1);
        };
        dialog.querySelector(".media-gallery-heading button").onclick = () => dialog.close();
        dialog.addEventListener("cancel", (event) => event.preventDefault());
        dialog.addEventListener("keydown", (event) => {
          if (event.key === "Escape") {
            event.preventDefault();
            event.stopPropagation();
          }
        });
        dialog.addEventListener("close", () => {
          closed = true;
          generation++;
          clear();
          dialog.remove();
        }, { once: true });
        document.body.append(dialog);
        dialog.showModal();
        show(index);
        return dialog;
      }
      document.addEventListener("click", (e) => {
        const button = e.target.closest("[data-attachment-data]");
        if (!button) return;
        const nodes = button.dataset.attachmentGroup ? [...document.querySelectorAll('[data-attachment-group="' + button.dataset.attachmentGroup + '"]')] : [button];
        openGallery(nodes.map((node) => ({ name: node.dataset.attachmentName, data: node.dataset.attachmentData })), nodes.indexOf(button));
      });
      const style = document.createElement("style");
      style.textContent = ".attachment-thumb{position:static!important;display:inline-flex;vertical-align:top;flex-direction:column;align-items:center;gap:6px;max-width:150px;padding:8px!important;border:1px solid #dce3ed!important;border-radius:9px!important;background:#fff!important;color:#234!important;cursor:zoom-in}.attachment-thumb img{width:120px!important;height:90px!important;object-fit:cover}.attachment-file-icon{display:grid;place-items:center;width:120px;height:90px;background:#edf4ff;border-radius:6px;color:#1769e0;font-weight:bold}.attachment-name{font-size:12px;max-width:130px;overflow-wrap:anywhere}.attachment-dialog{box-sizing:border-box;width:min(1100px,96vw);max-width:96vw;max-height:94vh;padding:24px;border:0;border-radius:14px;overflow:auto}.attachment-dialog::backdrop{background:#0f172acc}.attachment-dialog h2{font-size:18px;padding-right:70px;overflow-wrap:anywhere}.attachment-dialog>button{position:sticky;top:0;float:right;margin-top:-42px;padding:8px 16px}.attachment-dialog>img{display:block;max-width:100%;height:auto;margin:16px auto}.attachment-dialog iframe{display:block;width:100%;height:72vh;border:0;margin-top:16px}.attachment-dialog>a{display:block;color:#1769e0;margin:12px 0}";
      document.head.appendChild(style);
      const galleryStyle = document.createElement("style");
      galleryStyle.textContent = ".media-gallery-dialog{padding:0!important;overflow:hidden!important;width:min(1100px,96vw);height:min(850px,92vh);max-height:92vh}.media-gallery-dialog[open]{display:flex;flex-direction:column}.media-gallery-heading{display:flex;align-items:center;gap:16px;padding:14px 20px;border-bottom:1px solid #e1e7f0;flex-shrink:0}.media-gallery-heading h2{flex:1;min-width:0;margin:0!important;padding:0!important;font-size:17px;overflow-wrap:anywhere}.media-gallery-dialog button{position:static!important;float:none!important;margin:0!important;min-width:40px;padding:8px 14px!important;border:1px solid #cbd8e8;border-radius:8px;background:#fff;color:#245582;cursor:pointer;font:inherit}.media-gallery-dialog button:disabled{opacity:.4;cursor:default}.media-gallery-heading button{flex:0 0 auto;font-size:22px;line-height:24px}.media-gallery-stage{display:grid;grid-template-columns:64px minmax(0,1fr) 64px;flex:1;min-height:0;background:#f3f5f8;align-items:stretch}.media-gallery-dialog .media-gallery-arrow{align-self:center;justify-self:center;width:52px;height:76px;min-width:0;padding:0!important;border:0!important;background:#e4eaf2;color:#244b76;font-size:56px;line-height:1;border-radius:12px}.media-gallery-dialog .media-gallery-arrow:hover:not(:disabled){background:#d3e3f8;color:#1769e0}.media-gallery-dialog .media-gallery-arrow:focus-visible{outline:2px solid #1769e0;outline-offset:2px}.media-gallery-content{min-width:0;min-height:0;overflow:auto;display:flex;flex-direction:column;align-items:center;justify-content:center;background:#f3f5f8;padding:12px}.media-gallery-content img,.media-gallery-content video{display:block;max-width:100%;max-height:100%;object-fit:contain;margin:0}.media-gallery-content video{width:100%;height:100%;min-height:180px;flex:1;object-fit:contain;background:#101827}.media-gallery-content iframe{width:100%;height:100%;border:0;margin:0}.media-gallery-controls{display:flex;align-items:center;justify-content:center;gap:14px;padding:12px;flex-shrink:0;flex-wrap:wrap;border-top:1px solid #e1e7f0}.media-gallery-controls a{color:#1769e0;font-size:14px}.media-gallery-controls [data-position]{min-width:50px;text-align:center;color:#536780;font-size:14px}@media(max-width:600px){.media-gallery-stage{grid-template-columns:44px minmax(0,1fr) 44px}.media-gallery-dialog .media-gallery-arrow{width:38px;height:64px;font-size:46px}.media-gallery-content{padding:6px}}";
      galleryStyle.textContent += ".media-image-viewport{position:relative;flex:1;width:100%;min-height:0;overflow:hidden;touch-action:none;user-select:none}.media-gallery-content .media-image-viewport img{position:absolute;left:50%;top:50%;max-width:none;max-height:none;transform-origin:center;pointer-events:auto;user-select:none}.media-image-tools{display:inline-flex;align-items:center;gap:8px}.media-image-tools output{min-width:48px;text-align:center;font-size:13px;color:#536780}";
      document.head.append(galleryStyle);
      if (document.querySelectorAll && typeof MutationObserver !== "undefined") {
        let scan = function() {
          document.querySelectorAll("[data-attachment-load]").forEach((node) => {
            if (seen.has(node)) return;
            seen.add(node);
            if (observer) observer.observe(node);
            else queue.push(node);
          });
          run();
        };
        const seen = /* @__PURE__ */ new WeakSet(), queue = [];
        let active = 0;
        async function run() {
          while (active < 4 && queue.length) {
            const node = queue.shift();
            if (!node.isConnected || !node.getClientRects().length) continue;
            active++;
            (async () => {
              try {
                const request = workspaceRequest || window.attachmentRequest || (typeof apiRequest === "function" ? apiRequest : typeof api === "function" ? api : null);
                if (!request) throw Error("请重新登录后查看附件");
                const item = { name: node.dataset.attachmentName, data: await request(node.dataset.attachmentLoad + "&preview=1", { feedback: false }) };
                if (!node.isConnected) return;
                if (item.data === null) {
                  node.textContent = "点击查看原图";
                  return;
                }
                if (!valid(item) || reference(item)) throw Error("附件预览读取失败");
                node.classList.remove("attachment-file-icon");
                node.innerHTML = content(item);
                const img = node.querySelector("img");
                if (img) img.onerror = () => {
                  node.classList.add("attachment-file-icon");
                  node.textContent = "点击预览/下载";
                };
              } catch (error) {
                if (node.isConnected) {
                  node.textContent = "预览失败，点击重试";
                  node.title = error.message;
                  node.dataset.previewFailed = "1";
                }
              } finally {
                active--;
                run();
              }
            })();
          }
        }
        const observer = typeof IntersectionObserver === "undefined" ? null : new IntersectionObserver((entries) => {
          for (const entry of entries) if (entry.isIntersecting) {
            observer.unobserve(entry.target);
            queue.push(entry.target);
          }
          run();
        }, { rootMargin: "100px" });
        document.addEventListener("click", (event) => {
          const node = event.target.closest("[data-preview-failed]");
          if (!node) return;
          event.preventDefault();
          event.stopImmediatePropagation();
          delete node.dataset.previewFailed;
          node.textContent = "加载预览…";
          queue.push(node);
          run();
        }, true);
        new MutationObserver(scan).observe(document.documentElement, { childList: true, subtree: true });
        scan();
      }
      window.AttachmentFiles = { useRequest, accept, mime, supports, valid, pdf, prepare, html, thumbnail, preview, openGallery };
    })();
    (function() {
      if (!document.querySelectorAll || typeof MutationObserver === "undefined") return;
      const selector = 'input[type="file"]', states = /* @__PURE__ */ new WeakMap(), owners = /* @__PURE__ */ new WeakMap(), uploads = /* @__PURE__ */ new Set();
      let active = null;
      const message = (text) => window.PlatformUI?.message ? PlatformUI.message(text) : window.alert(text);
      const imageInput = (input) => input.matches?.(selector) && /image\/|application\/pdf|\.jpg|\.png/i.test(input.accept) && !input.hasAttribute("capture") && !input.hasAttribute("data-custom-upload");
      function visible(state) {
        const dialog = document.querySelector("dialog[open]");
        return state.input.isConnected && state.zone.getClientRects().length > 0 && getComputedStyle(state.zone).visibility !== "hidden" && (!dialog || dialog.contains(state.zone));
      }
      function busy(state) {
        const scope = state.input.closest(".modal,.sheet") || state.input.closest("form") || state.root;
        return state.input.disabled || !!scope.querySelector('button[aria-busy="true"],button[type="submit"]:disabled,button.primary:disabled,button.submit:disabled');
      }
      function owner(target) {
        for (let node = target?.nodeType === 1 ? target : target?.parentElement; node; node = node.parentElement) {
          const state = owners.get(node) || states.get(node);
          if (state && visible(state)) return state;
        }
        return null;
      }
      function activate(state) {
        if (active && active !== state) active.zone.classList.remove("attachment-upload-active");
        active = state;
        if (state) state.zone.classList.add("attachment-upload-active");
      }
      function assign(input, files) {
        const transfer = new DataTransfer();
        for (const file of files) transfer.items.add(file);
        input.files = transfer.files;
      }
      const previews = { feeFiles: ["feeProofList"], feeInvoiceFiles: ["feeInvoiceList"], offlineFiles: ["offlineProofs"], offlineContractFiles: ["offlineContractImages"], offlineInvoiceFiles: ["offlineInvoiceImages"], damageImages: ["storedPhotoList", "damageImagesPreview"], supplierImages: ["supplierImagesPreview"] };
      const buttons = { feeFiles: "feeUploadButton", feeInvoiceFiles: "feeInvoiceUpload", offlineFiles: "offlineUpload", offlineContractFiles: "offlineContractUpload", offlineInvoiceFiles: "offlineInvoiceUpload" };
      function attachPreviews(state) {
        const nodes = (previews[state.input.id] || []).map((id) => document.getElementById(id));
        const previewSelector = state.input.dataset.uploadPreview;
        if (previewSelector) nodes.push(state.root.parentElement?.querySelector(previewSelector));
        else if (state.input.hasAttribute("data-fault-images")) nodes.push(state.root.parentElement?.querySelector("[data-fault-list]"));
        for (const node of nodes) if (node && !state.zone.contains(node)) state.zone.appendChild(node);
      }
      function releaseURLs(state) {
        for (const url of state.urls) URL.revokeObjectURL(url);
        state.urls = [];
      }
      function renderSelected(state) {
        releaseURLs(state);
        const files = state.input.hasAttribute("data-managed-preview") ? [] : [...state.input.files];
        state.list.replaceChildren();
        if (!files.length) return;
        for (const [index, file] of files.entries()) {
          const item = document.createElement("div"), preview = document.createElement("button"), name = document.createElement("span"), remove = document.createElement("button");
          item.className = "attachment-upload-file";
          name.textContent = file.name;
          remove.type = "button";
          remove.className = "attachment-upload-remove";
          remove.textContent = "移除";
          preview.type = "button";
          preview.className = "attachment-upload-preview";
          preview.setAttribute("aria-label", "预览 " + file.name);
          if (AttachmentFiles.mime(file).startsWith("image/")) {
            const img = document.createElement("img"), url = URL.createObjectURL(file);
            state.urls.push(url);
            img.src = url;
            img.alt = file.name;
            preview.append(img);
            img.onerror = () => {
              img.remove();
              preview.textContent = "图片文件";
            };
          } else preview.textContent = "PDF";
          preview.onclick = async (event) => {
            event.preventDefault();
            try {
              AttachmentFiles.openGallery(files.map((f) => ({ name: f.name, load: () => AttachmentFiles.prepare(f) })), index);
            } catch (error) {
              message(error.message);
            }
          };
          remove.setAttribute("aria-label", "移除 " + file.name);
          remove.onclick = (event) => {
            event.preventDefault();
            if (busy(state)) return message("正在处理，请稍候再添加/移除图片");
            assign(state.input, [...state.input.files].filter((_, i) => i !== index));
            renderSelected(state);
            state.input.dispatchEvent(new Event("input", { bubbles: true }));
          };
          item.append(preview, name, remove);
          state.list.appendChild(item);
        }
      }
      function add(state, files) {
        if (!visible(state)) return;
        if (busy(state)) return message("正在处理，请稍候再添加图片");
        if (!files.length) return message("没有读取到图片文件，请在微信中复制图片后粘贴，/保存图片后上传");
        if (files.some((file) => !file.size || !AttachmentFiles.supports(file))) return message("请选择图片/ PDF 文件，暂不支持文件夹/图片链接");
        const combined = [...state.input.files, ...files], limit = Number(state.input.dataset.uploadLimit) || 50;
        if (combined.length > limit) return message(`此处最多上传 ${limit} 份附件`);
        try {
          assign(state.input, combined);
        } catch {
          return message("浏览器未能接收文件，请使用上传按钮选择图片");
        }
        activate(state);
        state.input.dispatchEvent(new Event("change", { bubbles: true }));
        state.input.dispatchEvent(new Event("input", { bubbles: true }));
      }
      function transferFiles(transfer) {
        const files = [...transfer?.files || []];
        if (files.length) return files;
        return [...transfer?.items || []].filter((item) => item.kind === "file").map((item) => item.getAsFile()).filter(Boolean);
      }
      function enhance(input) {
        if (!imageInput(input)) return;
        if (states.has(input)) {
          attachPreviews(states.get(input));
          return;
        }
        const root = input.closest(".fee-proof-box,.offline-section,label") || input.parentElement;
        const zone = document.createElement("div"), hint = document.createElement("div"), list = document.createElement("div");
        zone.className = "attachment-upload-zone";
        zone.tabIndex = 0;
        zone.setAttribute("role", "group");
        zone.setAttribute("aria-label", "图片框：支持预览、粘贴和拖拽上传");
        hint.className = "attachment-upload-hint";
        hint.textContent = "将图片拖到框内，/点击空白处粘贴（Ctrl+V / ⌘V）";
        list.className = "attachment-upload-list";
        list.setAttribute("aria-live", "polite");
        zone.append(hint, list);
        input.after(zone);
        input.hidden = true;
        root.classList.add("attachment-upload-field");
        const state = { input, zone, list, root, urls: [] };
        states.set(input, state);
        uploads.add(state);
        owners.set(zone, state);
        let button = document.getElementById(buttons[input.id] || "");
        if (!button) {
          button = document.createElement("button");
          button.type = "button";
          button.textContent = "上传图片";
          button.setAttribute("aria-label", "上传图片");
          button.onclick = () => {
            if (!busy(state)) input.click();
            else message("正在处理，请稍候再添加图片");
          };
          input.before(button);
        }
        button.classList.add("attachment-upload-button");
        button.addEventListener("click", (event) => event.preventDefault());
        for (const label of new Set([...input.labels || [], input.closest("label")].filter(Boolean))) label.addEventListener("click", (event) => {
          if (event.target === input || event.target.closest?.("button,a,input,select,textarea")) return;
          event.preventDefault();
        });
        if (root.querySelectorAll('input[type="file"][accept*="image/"]').length === 1) owners.set(root, state);
        zone.addEventListener("click", (event) => {
          event.preventDefault();
          if (event.target.closest("button,a")) return;
          activate(state);
          zone.focus();
        });
        input.addEventListener("click", () => activate(state));
        input.addEventListener("change", () => {
          activate(state);
          queueMicrotask(() => renderSelected(state));
        });
        attachPreviews(state);
        renderSelected(state);
      }
      function scan(root = document) {
        if (root.nodeType !== 1 && root.nodeType !== 9) return;
        if (imageInput(root)) enhance(root);
        root.querySelectorAll(selector).forEach(enhance);
      }
      document.addEventListener("pointerdown", (event) => activate(owner(event.target)), true);
      document.addEventListener("focusin", (event) => activate(owner(event.target)), true);
      document.addEventListener("paste", (event) => {
        const files = transferFiles(event.clipboardData);
        if (!files.length) return;
        let state = owner(event.target) || (active && visible(active) ? active : null);
        if (!state) {
          const available = [...document.querySelectorAll(selector)].map((input) => states.get(input)).filter((s) => s && visible(s));
          if (available.length === 1) state = available[0];
        }
        if (!state) return message("请先点击对应的图片上传区，再粘贴图片");
        event.preventDefault();
        add(state, files);
      });
      function fileDrag(event) {
        return [...event.dataTransfer?.types || []].includes("Files");
      }
      document.addEventListener("dragover", (event) => {
        const state = owner(event.target);
        if (!state && !fileDrag(event)) return;
        if (event.target.closest?.(".order-video-editor")) return;
        event.preventDefault();
        if (event.dataTransfer) event.dataTransfer.dropEffect = state && !busy(state) ? "copy" : "none";
        if (state) state.zone.classList.add("attachment-upload-drag");
      });
      document.addEventListener("dragleave", (event) => {
        const state = owner(event.target);
        if (state && !state.root.contains(event.relatedTarget)) state.zone.classList.remove("attachment-upload-drag");
      });
      document.addEventListener("drop", (event) => {
        const state = owner(event.target);
        document.querySelectorAll(".attachment-upload-drag").forEach((node) => node.classList.remove("attachment-upload-drag"));
        if (event.target.closest?.(".order-video-editor")) return;
        if (!state && !fileDrag(event)) return;
        event.preventDefault();
        if (!state) return message("请将文件拖到对应的图片上传区");
        add(state, transferFiles(event.dataTransfer));
      });
      document.addEventListener("reset", (event) => setTimeout(() => event.target.querySelectorAll(selector).forEach((input) => {
        const state = states.get(input);
        if (state) renderSelected(state);
      }), 0));
      const observer = new MutationObserver((records) => {
        for (const record of records) for (const node of record.addedNodes) scan(node);
        for (const state of uploads) {
          if (!state.input.isConnected) {
            releaseURLs(state);
            uploads.delete(state);
            if (active === state) activate(null);
          } else attachPreviews(state);
        }
      });
      observer.observe(document.documentElement, { childList: true, subtree: true });
      scan();
      const style = document.createElement("style");
      style.textContent = ".attachment-upload-field input[type=file][hidden]{display:none!important}.fee-proof-box.attachment-upload-field{border:0;background:transparent;padding:0}.attachment-upload-zone{display:block;box-sizing:border-box;width:100%;min-height:130px;margin:12px 0;padding:16px;border:1px solid #cbd7e7;border-radius:10px;background:#fff;color:#536780;font-size:13px;line-height:1.6;cursor:text;transition:background .15s,border-color .15s}.attachment-upload-hint{text-align:center;color:#8a94a6;padding:12px 0}.attachment-upload-zone:focus,.attachment-upload-active{outline:0;border-color:#1769e0;box-shadow:0 0 0 1px #1769e0}.attachment-upload-drag{background:#edf5ff;border-color:#1769e0}.attachment-upload-button{display:inline-flex;align-items:center;gap:7px;margin-top:8px;padding:9px 13px;border:1px solid #cdddf5;border-radius:9px;background:#fff;color:#1769e0;cursor:pointer}.attachment-upload-list{display:grid;grid-template-columns:repeat(auto-fill,minmax(130px,1fr));gap:12px}.attachment-upload-file{display:flex;flex-direction:column;align-items:center;gap:5px;max-width:160px;font-size:12px}.attachment-upload-file span{overflow-wrap:anywhere;max-width:100%}.attachment-upload-file button{border:0;cursor:pointer}.attachment-upload-remove{background:transparent;color:#1769e0;padding:4px 8px}.attachment-upload-preview{display:grid;place-items:center;width:100%;height:100px;padding:0;background:#edf4ff;border-radius:8px;color:#1769e0}.attachment-upload-preview img{display:block;width:100%;height:100%;object-fit:cover;border-radius:8px}.attachment-upload-zone .fee-proof-grid,.attachment-upload-zone .offline-proofs,.attachment-upload-zone .damage-gallery,.attachment-upload-zone .fault-photo-grid{margin-top:8px}";
      document.head.appendChild(style);
      window.AttachmentFiles.enhanceUploads = scan;
    })();
  }
  install();
})();
