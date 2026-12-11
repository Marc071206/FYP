(function () {
  "use strict";
  if ("scrollRestoration" in history) history.scrollRestoration = "manual";
  // Keep the position only when a form submit (filters, sorting, add/update actions)
  // or a reload brings the user back to the same page. Opening a page from a link
  // or coming back to it later always starts at the top.
  var key = "techstore-scroll:" + location.pathname;
  var reloadKey = "techstore-scroll-reload:" + location.pathname;
  var shouldStartAtTop = (
    /^\/products\/\d+\/$/.test(location.pathname) ||
    /^\/pcbuilder\/build\/\d+\/$/.test(location.pathname)
  );

  var maxAgeMs = 15000;
  function currentY() {
    return (window.scrollY || window.pageYOffset || 0) + "|" + Date.now();
  }
  function parseSaved(value) {
    if (value === null) return null;
    var parts = String(value).split("|");
    var savedAt = parseInt(parts[1], 10);
    if (!Number.isFinite(savedAt) || Date.now() - savedAt > maxAgeMs) return null;
    return parts[0];
  }
  function saveForSubmit() {
    try { sessionStorage.setItem(key, currentY()); } catch (error) {}
  }
  function saveForReload() {
    try { sessionStorage.setItem(reloadKey, currentY()); } catch (error) {}
  }
  function isReload() {
    try {
      var entries = performance.getEntriesByType("navigation");
      if (entries && entries.length) return entries[0].type === "reload";
      return performance.navigation && performance.navigation.type === 1;
    } catch (error) { return false; }
  }
  function takeSaved() {
    var saved = null;
    try {
      saved = parseSaved(sessionStorage.getItem(key));
      var reloadSaved = parseSaved(sessionStorage.getItem(reloadKey));
      if (saved === null && isReload()) saved = reloadSaved;
      sessionStorage.removeItem(key);
      sessionStorage.removeItem(reloadKey);
    } catch (error) {}
    return saved;
  }

  function restoreScrollPosition(event) {
    // A page restored from the back/forward cache keeps its own state.
    if (event && event.persisted) return;
    var saved = takeSaved();
    if (shouldStartAtTop || location.hash || saved === null) {
      if (!location.hash) window.scrollTo(0, 0);
      return;
    }
    var y = parseInt(saved, 10);
    if (!Number.isFinite(y) || y < 0) return;
    var restore = function () {
      window.scrollTo(0, y);
      window.setTimeout(function () { window.scrollTo(0, y); }, 120);
    };
    requestAnimationFrame(function () { requestAnimationFrame(restore); });
  }

  window.addEventListener("pageshow", restoreScrollPosition);
  window.addEventListener("pagehide", saveForReload);
  document.addEventListener("submit", saveForSubmit, true);
})();
