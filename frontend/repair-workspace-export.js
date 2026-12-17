(function() {
  "use strict";
  function install() {
    window.RepairWorkspaceExport = async function(button, request, kind, selection) {
      if (button.disabled) return;
      const label = button.textContent;
      button.disabled = true;
      button.textContent = "正在导出…";
      try {
        const file = await request("/api/repair-workspace-export", { method: "POST", body: JSON.stringify({ kind, ...selection }) });
        const bytes = Uint8Array.from(atob(file.content), (c) => c.charCodeAt(0));
        const url = URL.createObjectURL(new Blob([bytes], { type: file.mimeType }));
        const link = document.createElement("a");
        link.href = url;
        link.download = file.filename;
        document.body.append(link);
        link.click();
        link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 1e4);
        PlatformUI.success("已导出 " + file.orderCount + " 条订单");
      } catch (e) {
        PlatformUI.error(e.message || "导出失败，请重试");
      } finally {
        button.disabled = false;
        button.textContent = label;
      }
    };
  }
  install();
})();
