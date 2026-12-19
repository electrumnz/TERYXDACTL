// Site menu for the online copy (GitHub Pages): one slim tab on the left edge that opens a list of
// every page (dash, simulator, wiring, 3D model, phone remote), so you can jump between them
// on a phone.
//
// It never shows on the real Teryx: only on *.github.io (or with ?nav=1 for testing), never inside
// an iframe (the simulator's dash and wiring frames), never with ?kiosk or ?rig, and never in the
// Android remote app. ?nav=0 hides it.
//
// Plain script, no module, so it can't stop a page from starting if something here goes wrong.
(function () {
  "use strict";
  var q = new URLSearchParams(location.search);
  var online = /\.github\.io$/i.test(location.hostname);
  var wanted = q.get("nav") === "1" || (online && q.get("nav") !== "0");
  var inFrame = false;
  try { inFrame = window.top !== window.self; } catch (e) { inFrame = true; }
  if (!wanted || inFrame || q.has("kiosk") || q.has("rig") || window.TeryxApp) return;

  // Links are worked out from where this script lives (<root>/js/site-nav.js), so the menu works
  // on Pages (/TERYXDACTL/) and on a local copy alike.
  var me = document.currentScript && document.currentScript.src;
  var root = me ? me.replace(/[?#].*$/, "").replace(/js\/site-nav\.js$/, "") : location.origin + "/";

  var PAGES = [
    { id: "dash", label: "Dash", sub: "the demo dash", href: "" },
    { id: "rig", label: "Simulator", sub: "whole Teryx, real firmware", href: "rig/" },
    { id: "model", label: "3D model", sub: "parts, motor fit, physics", href: "model/" },
    { id: "printed-dash", label: "Printed dash", sub: "the T. rex leather dash", href: "printed-dash/" },
    { id: "wiring", label: "Wiring", sub: "whole vehicle drawing", href: "wiring/" },
    { id: "remote", label: "Phone remote", sub: "RC and winch", href: "remote.html" },
  ];
  var path = location.pathname.replace(/index\.html$/, "");
  var rootPath = new URL(root).pathname;
  var here = path.slice(rootPath.length);
  // The remote saved to a phone's home screen runs full screen as an app: keep it clean.
  var standalone = window.matchMedia && matchMedia("(display-mode: standalone), (display-mode: fullscreen)").matches;
  if (/^remote/.test(here) && (standalone || navigator.standalone === true)) return;
  function isHere(p) {
    if (p.id === "dash") return here === "";
    if (p.id === "remote") return /^remote(\.html|\/)/.test(here);
    return here.indexOf(p.href) === 0;
  }

  var css = [
    /* a slim tab on the left edge, half way down: clear of every page's header and buttons */
    ".tnav-tab{position:fixed;left:0;top:50%;transform:translateY(-50%);z-index:2147483000;",
    "width:20px;height:72px;padding:0;border:0;border-radius:0 12px 12px 0;",
    "background:rgba(12,10,7,.6);color:#ff7a1a;font:700 14px/1 system-ui,sans-serif;",
    "opacity:.65;cursor:pointer;-webkit-tap-highlight-color:transparent;touch-action:manipulation;",
    "backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px);box-shadow:2px 0 10px rgba(0,0,0,.35);",
    "margin-left:env(safe-area-inset-left,0px)}",
    ".tnav-tab:hover,.tnav-tab:focus-visible{opacity:1}",
    /* invisible extra hit area so the slim tab is still easy to tap */
    ".tnav-tab::after{content:'';position:absolute;inset:-10px -16px -10px 0}",
    ".tnav-veil{position:fixed;inset:0;z-index:2147483001;background:rgba(0,0,0,.45);display:none}",
    ".tnav-veil.open{display:block}",
    ".tnav-sheet{position:absolute;top:calc(8px + env(safe-area-inset-top,0px));left:50%;transform:translateX(-50%);",
    "width:min(92vw,420px);max-height:calc(100% - 16px);overflow:auto;background:#15120e;color:#f3ece0;",
    "border:1px solid #3a3226;border-radius:14px;padding:6px;box-shadow:0 10px 40px rgba(0,0,0,.6);",
    "font:15px/1.25 system-ui,sans-serif}",
    ".tnav-sheet a{display:flex;align-items:center;gap:12px;min-height:48px;padding:6px 12px;border-radius:10px;",
    "color:inherit;text-decoration:none}",
    ".tnav-sheet a:active,.tnav-sheet a:hover{background:#2a241b}",
    ".tnav-sheet a.here{background:#ff7a1a;color:#120d06}",
    ".tnav-sheet a.here small{color:#3b2408}",
    ".tnav-sheet a span{display:flex;flex-direction:column}",
    ".tnav-sheet small{color:#a59a88;font-size:12px}",
    ".tnav-sheet .tnav-foot{display:flex;justify-content:space-between;align-items:center;padding:6px 12px 4px;",
    "color:#a59a88;font-size:12px}",
    ".tnav-sheet button{font:inherit;font-size:12px;color:#f3ece0;background:#2a241b;border:0;border-radius:8px;",
    "min-height:36px;padding:0 12px;cursor:pointer}",
    "@media print{.tnav-tab,.tnav-veil{display:none!important}}",
  ].join("");

  function build() {
    if (document.getElementById("tnav-tab")) return;
    var st = document.createElement("style");
    st.textContent = css;
    document.head.appendChild(st);

    var current = PAGES.filter(isHere)[0];
    var tab = document.createElement("button");
    tab.id = "tnav-tab";
    tab.className = "tnav-tab";
    tab.type = "button";
    tab.setAttribute("aria-haspopup", "true");
    tab.setAttribute("aria-label", "Pages menu");
    tab.innerHTML = "&#9776;";
    tab.title = "Pages" + (current ? " (now on " + current.label + ")" : "");

    var veil = document.createElement("div");
    veil.className = "tnav-veil";
    var sheet = document.createElement("nav");
    sheet.className = "tnav-sheet";
    sheet.setAttribute("aria-label", "Teryx pages");
    PAGES.forEach(function (p) {
      var a = document.createElement("a");
      a.href = root + p.href;
      if (p === current) { a.className = "here"; a.setAttribute("aria-current", "page"); }
      a.innerHTML = "<span><b></b><small></small></span>";
      a.querySelector("b").textContent = p.label;
      a.querySelector("small").textContent = p.sub;
      sheet.appendChild(a);
    });
    var foot = document.createElement("div");
    foot.className = "tnav-foot";
    foot.innerHTML = "<span>Teryx OS online</span>";
    var hide = document.createElement("button");
    hide.type = "button";
    hide.textContent = "Hide tab";
    hide.title = "Hides the tab until you reload the page";
    foot.appendChild(hide);
    sheet.appendChild(foot);
    veil.appendChild(sheet);

    function open(on) {
      veil.classList.toggle("open", on);
      tab.setAttribute("aria-expanded", on ? "true" : "false");
    }
    tab.addEventListener("click", function (e) { e.stopPropagation(); open(true); });
    veil.addEventListener("click", function (e) { if (e.target === veil) open(false); });
    hide.addEventListener("click", function () { open(false); tab.style.display = "none"; });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") open(false); });

    document.body.appendChild(tab);
    document.body.appendChild(veil);
  }
  if (document.body) build();
  else document.addEventListener("DOMContentLoaded", build);
})();
