/* Loaded in <head> (before paint) so there is no flash. Mode: "system" (default) | "light" | "dark". */
(function () {
  var mq = matchMedia("(prefers-color-scheme: dark)");
  var q = new URLSearchParams(location.search).get("theme");   // ?theme=light|dark|system saves the choice
  if (q === "light" || q === "dark") localStorage.setItem("theme", q); else if (q === "system") localStorage.removeItem("theme");
  function apply() {
    var m = localStorage.getItem("theme") || "system";
    var eff = m === "system" ? (mq.matches ? "dark" : "light") : m;
    document.documentElement.dataset.theme = eff;
    var meta = document.querySelector('meta[name="theme-color"]'); if (meta) meta.content = eff === "dark" ? "#09090b" : "#f7f7f9";
  }
  window.applyTheme = apply; apply();
  mq.addEventListener("change", apply);
})();
