(function() {
  "use strict";
  function install() {
    window.BeijingTime = {
      display(value) {
        return String(value ?? "").replace(/^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?$/, "$1 $2");
      },
      parse(value) {
        const text = String(value || "").trim();
        if (!text) return NaN;
        if (/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}(:\d{2})?$/.test(text)) return Date.parse(text.replace(" ", "T") + (text.length === 16 ? ":00" : "") + "+08:00");
        if (/^\d{4}-\d{2}-\d{2}$/.test(text)) return Date.parse(text + "T00:00:00+08:00");
        return /(?:Z|[+-]\d{2}:?\d{2})$/i.test(text) ? Date.parse(text) : NaN;
      },
      date(value = Date.now()) {
        return new Date(value + 8 * 36e5).toISOString().slice(0, 10);
      },
      period(value, mode) {
        const time = this.parse(value);
        if (!Number.isFinite(time)) return "时间未记录";
        const date = new Date(time + 8 * 36e5);
        if (mode === "month") return date.toISOString().slice(0, 7);
        date.setUTCDate(date.getUTCDate() - (date.getUTCDay() + 6) % 7);
        return date.toISOString().slice(0, 10) + " 起";
      }
    };
  }
  install();
})();
