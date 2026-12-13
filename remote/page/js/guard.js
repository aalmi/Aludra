// Loaded before the modules, written for old browsers too: if the scripts of the page cannot
// run (a browser that is too old, see remote/README.md), the page says so instead of staying
// at "wird geladen". A script that could not be loaded says nothing about the browser (the
// service was restarting, the network was gone a moment): the page says that the frame is out
// of reach and loads anew once it answers.
// The sentences: those of the language the page showed last, which js/texts.js keeps in the
// browser (`beforeScripts` of js/texts/<language>.json, with direction and code), else the German
// ones of index.html (data-outdated, data-unreachable, and the text of #boot). The language and
// direction of the document follow at once, so that the start is not drawn the wrong way round.
(function () {
  "use strict";
  // What js/texts.js kept. Nothing where the browser keeps nothing (a private window).
  function remembered() {
    try {
      return JSON.parse(window.localStorage.getItem("aludra-language") || "{}") || {};
    } catch (error) {
      return { unreadable: String(error) };
    }
  }
  var kept = remembered();
  var before = kept.before && typeof kept.before === "object" ? kept.before : {};
  if (typeof kept.language === "string") document.documentElement.lang = kept.language;
  if (kept.direction === "rtl") document.documentElement.dir = "rtl";
  // What went wrong from the first script on: errors, rejected promises nobody handled and what
  // the Content-Security-Policy refused. Read by the Safari tests, whose WebDriver can put a
  // watcher of its own into the page only after the start (remote/tests/lib/webdriver_page.mjs).
  var noted = window.aludraErrors = [];
  function said(value) {
    return value && value.message ? value.message + (value.stack ? " | " + value.stack : "") : String(value);
  }
  var RETRY_MS = 3000;
  var asking = false;
  var told = false;
  // Says `which` sentence (outdated, unreachable) instead of "wird geladen", false once the
  // scripts run.
  function tell(which) {
    var boot = document.getElementById("boot");
    if (!boot || window.aludra) return false;
    told = true;
    boot.textContent = typeof before[which] === "string" ? before[which] : boot.getAttribute("data-" + which);
    return true;
  }
  // Asks for the document until the frame answers, then loads the page anew.
  function askAgain() {
    var request = new XMLHttpRequest();
    request.open("GET", window.location.pathname);
    request.timeout = RETRY_MS;
    request.onload = function () {
      window.location.reload();
    };
    request.onerror = request.ontimeout = function () {
      setTimeout(askAgain, RETRY_MS);
    };
    request.send();
  }
  function unreachable() {
    if (!tell("unreachable") || asking) return;
    asking = true;
    setTimeout(askAgain, RETRY_MS);
  }
  // Also when the scripts ran but could not load their texts (js/main.js).
  window.aludraUnreachable = unreachable;
  // "wird geladen" in the language of last time, once the document stands.
  document.addEventListener("DOMContentLoaded", function () {
    var boot = document.getElementById("boot");
    if (boot && !window.aludra && !told && typeof before.loading === "string") {
      boot.textContent = before.loading;
    }
  });
  // A module the browser cannot read is reported as an error of the page, one it cannot load as
  // an error of its script element. A picture, a font or a style sheet that did not load says
  // nothing about the browser (their errors pass here on their way to the element).
  function judge(event) {
    var target = event.target;
    if (target === window) {
      noted.push(said(event.error || event.message));
      tell("outdated");
    } else if (target && target.tagName === "SCRIPT") {
      noted.push("script not loaded: " + target.src);
      unreachable();
    }
  }
  window.addEventListener("error", judge, true);
  window.addEventListener("unhandledrejection", function (event) {
    noted.push("unhandled rejection: " + said(event.reason));
  });
  document.addEventListener("securitypolicyviolation", function (event) {
    noted.push("refused by the Content-Security-Policy: " + event.violatedDirective + " " + event.blockedURI);
  });
  // A browser without modules reports nothing at all.
  window.addEventListener("load", function () {
    if (!("noModule" in document.createElement("script"))) tell("outdated");
  });
})();
