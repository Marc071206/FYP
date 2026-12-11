(function () {
  "use strict";
  // When "Remember me" was not ticked, the login should end once the user has
  // closed every tab of the site. Browsers that keep running in the background
  // or restore the last session would otherwise keep the session cookie alive.
  //
  // Every open tab records "the site is open" in localStorage. A page that
  // loads after no tab has recorded anything for a while logs the user out.

  var HEARTBEAT_KEY = "techstore-site-open-at";
  var HEARTBEAT_MS = 15000;
  // Hidden tabs may run timers only about once a minute, so allow more than that.
  var CLOSED_AFTER_MS = 90000;

  var root = document.documentElement;
  var guarded = root.getAttribute("data-session-guard") === "1";

  function now() { return Date.now(); }

  function readHeartbeat() {
    try {
      var value = parseInt(localStorage.getItem(HEARTBEAT_KEY), 10);
      return Number.isFinite(value) ? value : null;
    } catch (error) { return null; }
  }

  function writeHeartbeat() {
    try { localStorage.setItem(HEARTBEAT_KEY, String(now())); } catch (error) {}
  }

  function logOut() {
    root.style.visibility = "hidden";
    var logoutUrl = root.getAttribute("data-logout-url");
    var loginUrl = root.getAttribute("data-login-url");
    var tokenMeta = document.querySelector('meta[name="csrf-token"]');
    var next = location.pathname + location.search;
    var goToLogin = function () {
      location.replace(loginUrl + "?next=" + encodeURIComponent(next));
    };
    fetch(logoutUrl, {
      method: "POST",
      credentials: "same-origin",
      headers: { "X-CSRFToken": tokenMeta ? tokenMeta.content : "" }
    }).then(goToLogin, goToLogin);
  }

  if (guarded) {
    var last = readHeartbeat();
    if (last === null || now() - last > CLOSED_AFTER_MS) {
      logOut();
      return;
    }
  }

  writeHeartbeat();
  window.setInterval(writeHeartbeat, HEARTBEAT_MS);
  window.addEventListener("pagehide", writeHeartbeat);
  document.addEventListener("visibilitychange", writeHeartbeat);
})();
