(function () {
  "use strict";
  if ("scrollRestoration" in history) history.scrollRestoration = "manual";
  // Keep the position when a GET form changes sorting or filters on the same page.
  var key = "techstore-scroll:" + location.pathname;
  var isProductDetail = /^\/products\/\d+\/$/.test(location.pathname);
  if (isProductDetail) {
    try { sessionStorage.removeItem(key); } catch (error) {}
    window.scrollTo(0, 0);
  }
  function saveScrollPosition() {
    try { sessionStorage.setItem(key, String(window.scrollY || window.pageYOffset || 0)); } catch (error) {}
  }
  function restoreScrollPosition() {
    if (isProductDetail) {
      window.scrollTo(0, 0);
      return;
    }
    if (location.hash) return;
    try {
      var saved = sessionStorage.getItem(key);
      if (saved === null) return;
      var y = parseInt(saved, 10);
      if (!Number.isFinite(y) || y < 0) return;
      var restore = function () {
        window.scrollTo(0, y);
        window.setTimeout(function () { window.scrollTo(0, y); }, 120);
      };
      requestAnimationFrame(function () { requestAnimationFrame(restore); });
    } catch (error) {}
  }
  window.addEventListener("pagehide", saveScrollPosition);
  window.addEventListener("beforeunload", saveScrollPosition);
  window.addEventListener("pageshow", restoreScrollPosition);
  document.addEventListener("submit", saveScrollPosition, true);
  document.addEventListener("visibilitychange", function () { if (document.visibilityState === "hidden") saveScrollPosition(); });
})();
