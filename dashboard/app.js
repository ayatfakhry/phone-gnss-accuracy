(function () {
  "use strict";
  var D = JSON.parse(document.getElementById("data").textContent);
  var NS = "http://www.w3.org/2000/svg";
  var tip = document.getElementById("tip");

  function $(id) { return document.getElementById(id); }
  function f2(v) { return v == null ? "–" : v.toFixed(2); }
  function el(name, attrs, parent) {
    var n = document.createElementNS(NS, name);
    for (var k in attrs) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  }
  function text(parent, x, y, s, cls, anchor) {
    var t = el("text", { x: x, y: y, "text-anchor": anchor || "start" }, parent);
    if (cls) t.setAttribute("class", cls);
    t.textContent = s;
    return t;
  }
  function svg(w, h, label) {
    var s = el("svg", { viewBox: "0 0 " + w + " " + h, role: "img", "aria-label": label });
    return s;
  }
  function src() {
    return Array.prototype.slice.call(arguments).map(function (s) {
      return "<code>" + s.source.replace(/&/g, "&amp;").replace(/[<]/g, "&lt;") + "</code>";
    }).join(" ");
  }
  function showTip(evt, html) {
    tip.innerHTML = html;
    tip.hidden = false;
    var x = evt.clientX + 14, y = evt.clientY + 14;
    var r = tip.getBoundingClientRect();
    if (x + r.width > window.innerWidth - 8) x = evt.clientX - r.width - 14;
    if (y + r.height > window.innerHeight - 8) y = evt.clientY - r.height - 14;
    tip.style.left = x + "px";
    tip.style.top = y + "px";
  }
  function hideTip() { tip.hidden = true; }
  function hover(node, html) {
    node.addEventListener("mousemove", function (e) { showTip(e, html); });
    node.addEventListener("mouseleave", hideTip);
    node.setAttribute("tabindex", "0");
    node.addEventListener("focus", function () {
      var r = node.getBoundingClientRect();
      showTip({ clientX: r.right, clientY: r.top }, html);
    });
    node.addEventListener("blur", hideTip);
  }
  function niceMax(v) {
    var steps = [5, 10, 15, 20, 30, 40, 60, 80, 100];
    for (var i = 0; i < steps.length; i++) if (v <= steps[i]) return steps[i];
    return Math.ceil(v / 50) * 50;
  }
  var CHIP = "var(--chip)", RAW = "var(--raw)", GPS = "var(--gps)";

  var H = D.headline, M = D.matched, C = D.counts;

  // ---------- hero ----------
  $("kicker").textContent = "Google's Android raw GNSS drives, 2020: " + C.sessions.value + " drives, " +
    C.device_runs.value + " phone recordings, " + C.devices.length + " phone models, NovAtel SPAN reference.";
  $("lede").innerHTML = "In open sky the phones' own fixes had a median error of <b>" + f2(H.open_chipset.value) +
    " m</b>. A position computed independently from the same phones' raw satellite measurements landed at <b>" +
    f2(H.open_spp_l1.value) + " m</b>: worse on most drives, but steadier on the drive where the phone's own fix broke down.";
  $("ruler-src").innerHTML = "Median of per-run horizontal RMS error. " + src(H.open_chipset, H.open_spp_l1, H.urban_chipset, H.urban_spp_l1);
  $("status").innerHTML = D.v02_present
    ? "These are the v0.2 numbers. The sections further down show the v0.1 run, and the pre-registered checks for the rerun are evaluated <a href=\"#rerun\">below</a>."
    : "These are the numbers from the first run (v0.1). A code review found defects that affect the raw solution; they are fixed in v0.2 and the rerun is pending. <a href=\"#review\">What was found</a>.";

  (function ruler() {
    var w = 900, rows = [["Open sky, Mountain View", "open"], ["Urban, San Francisco", "urban"]];
    var h = 54 + rows.length * 56, x0 = 190, x1 = w - 20;
    var max = niceMax(Math.max(H.open_spp_l1.value, H.urban_spp_l1.value) * 1.15);
    var s = svg(w, h, "Median horizontal error in metres, phone fix versus raw solution, by environment");
    function X(v) { return x0 + (v / max) * (x1 - x0); }
    el("rect", { x: x0, y: 10, width: x1 - x0, height: 18, fill: "var(--tape)", rx: 2 }, s);
    for (var m = 0; m <= max; m += 0.5) {
      var major = Math.abs(m - Math.round(m)) < 1e-9;
      el("line", { x1: X(m), x2: X(m), y1: 10, y2: major ? 24 : 18, stroke: "#5a4a00", "stroke-width": major ? 1.2 : 0.8 }, s);
      if (major) text(s, X(m), 42, m + " m", "lbl", "middle");
    }
    rows.forEach(function (r, i) {
      var y = 76 + i * 56, c = H[r[1] + "_chipset"].value, p = H[r[1] + "_spp_l1"].value;
      text(s, 0, y + 4, r[0], "strong");
      el("line", { x1: x0, x2: x1, y1: y, y2: y, class: "grid" }, s);
      el("line", { x1: X(c), x2: X(p), y1: y, y2: y, stroke: "#9aa5b5", "stroke-width": 2 }, s);
      [[c, CHIP, "Chipset"], [p, RAW, "Raw L1 solution"]].forEach(function (d) {
        var dot = el("circle", { cx: X(d[0]), cy: y, r: 8, fill: d[1], stroke: "#fff", "stroke-width": 2 }, s);
        text(s, X(d[0]), y - 14, f2(d[0]) + " m", "strong", "middle");
        hover(dot, d[2] + ", " + r[0] + ": median " + f2(d[0]) + " m over " + H[r[1] + (d[2] === "Chipset" ? "_chipset_n" : "_spp_l1_n")].value + " runs");
      });
    });
    $("ruler").appendChild(s);
  })();

  // ---------- run by run ----------
  (function dumbbell() {
    var runs = D.runs.filter(function (r) { return r.matched_n > 0; })
      .sort(function (a, b) { return a.matched_spp - b.matched_spp; });
    $("runs-text").innerHTML = "Both solutions scored only at the moments when the phone reported a fix, against the reference at that same moment: " +
      M.pairs.value.toLocaleString("en-US") + " matched pairs in " + M.runs.value + " runs. Median RMS " + f2(M.chipset_median_rms.value) +
      " m for the phone's fix and " + f2(M.spp_l1_median_rms.value) + " m for the raw solution; median 95th percentile " +
      f2(M.chipset_median_p95.value) + " m and " + f2(M.spp_l1_median_p95.value) + " m.";
    $("runs-src").innerHTML = src(M.pairs, M.runs, M.chipset_median_rms, M.spp_l1_median_rms) + " and per-run <code>matched_*_rms</code>";
    var w = 900, rowH = 19, top = 34, x0 = 230, x1 = w - 24, h = top + runs.length * rowH + 14;
    var max = niceMax(Math.max.apply(null, runs.map(function (r) { return Math.max(r.matched_spp, r.matched_chipset); })));
    function X(v) { return x0 + (v / max) * (x1 - x0); }
    var s = svg(w, h, "Per-run RMS error for the phone fix and the raw solution, " + runs.length + " runs");
    for (var m = 0; m <= max; m += max > 20 ? 5 : 2) {
      el("line", { x1: X(m), x2: X(m), y1: top - 8, y2: h - 10, class: m === 0 ? "base" : "grid" }, s);
      text(s, X(m), top - 14, m + " m", null, "middle");
    }
    runs.forEach(function (r, i) {
      var y = top + i * rowH + 6;
      text(s, x0 - 12, y + 4, r.date.slice(5) + " " + r.drive + "  " + r.short, "lbl", "end");
      el("line", { x1: X(r.matched_chipset), x2: X(r.matched_spp), y1: y, y2: y, stroke: "#b7c0cc", "stroke-width": 2 }, s);
      el("circle", { cx: X(r.matched_chipset), cy: y, r: 5, fill: CHIP, stroke: "#fff", "stroke-width": 2 }, s);
      el("circle", { cx: X(r.matched_spp), cy: y, r: 5, fill: RAW, stroke: "#fff", "stroke-width": 2 }, s);
      var hit = el("rect", { x: 0, y: y - rowH / 2, width: w, height: rowH, class: "hit" }, s);
      hover(hit, "<b>" + r.session + "</b><br>" + r.device_label + "<br>Chipset " + f2(r.matched_chipset) + " m, raw L1 " +
        f2(r.matched_spp) + " m<br>" + r.matched_n.toLocaleString("en-US") + " matched epochs");
    });
    $("dumbbell").appendChild(s);
  })();

  // ---------- burst ----------
  (function trace() {
    var B = D.burst, cap = 60;
    var above = B.chipset.filter(function (p) { return p[1] > 10; });
    var over = B.chipset.filter(function (p) { return p[1] > cap; }).length;
    var t1 = above.length ? above[0][0] : null, t2 = above.length ? above[above.length - 1][0] : null;
    $("burst-text").innerHTML = "On " + B.session + " (" + B.device + "), the phone's fix drifted more than 10 m off in " +
      above.length + " of its samples between " + Math.round(t1 / 60) + " and " + Math.round(t2 / 60) +
      " minutes into the drive, peaking at " + Math.round(B.chipset_max.value) + " m. The raw solution's RMS for the whole drive was " +
      f2(B.spp_rms.value) + " m against " + f2(B.chipset_rms.value) + " m for the phone. Values above " + cap +
      " m (" + over + " chipset samples) are drawn at the top edge.";
    $("burst-src").innerHTML = src(B.chipset_max, B.spp_rms, B.chipset_rms);
    var w = 900, h = 320, x0 = 48, x1 = w - 16, y0 = h - 34, y1 = 12;
    var tmax = Math.max(B.chipset[B.chipset.length - 1][0], B.spp_l1[B.spp_l1.length - 1][0]);
    function X(t) { return x0 + (t / tmax) * (x1 - x0); }
    function Y(v) { return y0 - (Math.min(v, cap) / cap) * (y0 - y1); }
    var s = svg(w, h, "Horizontal error over time for the phone fix and the raw solution");
    for (var v = 0; v <= cap; v += 10) {
      el("line", { x1: x0, x2: x1, y1: Y(v), y2: Y(v), class: v === 0 ? "base" : "grid" }, s);
      text(s, x0 - 8, Y(v) + 4, v + "", null, "end");
    }
    for (var m = 0; m * 60 <= tmax; m += 5) {
      text(s, X(m * 60), h - 14, m + " min", null, "middle");
    }
    function path(ser) {
      return ser.map(function (p, i) { return (i ? "L" : "M") + X(p[0]).toFixed(1) + " " + Y(p[1]).toFixed(1); }).join("");
    }
    el("path", { d: path(B.spp_l1), fill: "none", stroke: RAW, "stroke-width": 1.5, "stroke-linejoin": "round" }, s);
    el("path", { d: path(B.chipset), fill: "none", stroke: CHIP, "stroke-width": 2, "stroke-linejoin": "round" }, s);
    text(s, x0 + 6, y1 + 10, "horizontal error, m", null, "start");
    var cross = el("line", { x1: 0, x2: 0, y1: y1, y2: y0, stroke: "#8b96a8", "stroke-dasharray": "3 3", visibility: "hidden" }, s);
    var hit = el("rect", { x: x0, y: y1, width: x1 - x0, height: y0 - y1, class: "hit" }, s);
    function nearest(ser, t) {
      var lo = 0, hi = ser.length - 1;
      while (hi - lo > 1) { var mid = (lo + hi) >> 1; if (ser[mid][0] <= t) lo = mid; else hi = mid; }
      return Math.abs(ser[lo][0] - t) <= Math.abs(ser[hi][0] - t) ? ser[lo] : ser[hi];
    }
    hit.addEventListener("mousemove", function (e) {
      var r = s.getBoundingClientRect(), sx = (e.clientX - r.left) * (w / r.width);
      var t = Math.max(0, Math.min(tmax, ((sx - x0) / (x1 - x0)) * tmax));
      var c = nearest(B.chipset, t), p = nearest(B.spp_l1, t);
      cross.setAttribute("x1", X(t)); cross.setAttribute("x2", X(t)); cross.setAttribute("visibility", "visible");
      showTip(e, (t / 60).toFixed(1) + " min<br>Chipset " + f2(c[1]) + " m<br>Raw L1 " + f2(p[1]) + " m");
    });
    hit.addEventListener("mouseleave", function () { cross.setAttribute("visibility", "hidden"); hideTip(); });
    $("trace").appendChild(s);
  })();

  // ---------- Galileo ----------
  (function slope() {
    var G = D.galileo;
    $("gal-text").innerHTML = "On a subset of " + G.n_sessions + " drives (" + G.n_runs + " phone recordings), the raw solution was run twice with identical settings, " +
      "once with GPS alone and once with GPS and Galileo. The median RMS went from " + f2(G.median_gps.value) + " m to " + f2(G.median_gps_gal.value) +
      " m, and Galileo helped in " + G.n_better + " of " + G.n_runs + " recordings. The exceptions are all on " + G.worse_day.join(", ") +
      ", where every phone got worse. v0.1 did not apply Galileo group delays and placed satellites at slightly wrong transmit times, so whether that day survives the fixes is one of the pre-registered checks.";
    $("gal-src").innerHTML = src(G.median_gps, G.median_gps_gal);
    var runs = G.runs, w = 900, rowH = 24, top = 34, x0 = 230, x1 = w - 24, h = top + runs.length * rowH + 10;
    var max = niceMax(Math.max.apply(null, runs.map(function (r) { return Math.max(r.gps, r.gps_gal); })));
    function X(v) { return x0 + (v / max) * (x1 - x0); }
    var s = svg(w, h, "GPS only versus GPS and Galileo, per recording");
    for (var m = 0; m <= max; m += 2) {
      el("line", { x1: X(m), x2: X(m), y1: top - 8, y2: h - 6, class: m === 0 ? "base" : "grid" }, s);
      text(s, X(m), top - 14, m + " m", null, "middle");
    }
    runs.forEach(function (r, i) {
      var y = top + i * rowH + 8, worse = r.gps_gal >= r.gps;
      text(s, x0 - 12, y + 4, r.session.slice(5, 10) + " " + r.session.slice(14) + "  " + r.short, worse ? "strong" : "lbl", "end");
      el("line", { x1: X(r.gps), x2: X(r.gps_gal), y1: y, y2: y, stroke: worse ? "var(--ink-2)" : "#b7c0cc", "stroke-width": 2 }, s);
      el("circle", { cx: X(r.gps), cy: y, r: 5.5, fill: GPS, stroke: "#fff", "stroke-width": 2 }, s);
      el("circle", { cx: X(r.gps_gal), cy: y, r: 5.5, fill: RAW, stroke: "#fff", "stroke-width": 2 }, s);
      var hit = el("rect", { x: 0, y: y - rowH / 2, width: w, height: rowH, class: "hit" }, s);
      hover(hit, "<b>" + r.session + "</b><br>" + r.device_label + "<br>GPS only " + f2(r.gps) + " m<br>GPS and Galileo " + f2(r.gps_gal) + " m");
    });
    $("slope").appendChild(s);
  })();

  // ---------- audit and pre-registered checks ----------
  D.audit.forEach(function (a) {
    var li = document.createElement("li");
    li.innerHTML = "<span class=\"id\">" + a.id + "</span><div><h3></h3><p class=\"eff\"></p><p class=\"ev\"></p></div>";
    li.querySelector("h3").textContent = a.what;
    li.querySelector(".eff").textContent = a.effect;
    li.querySelector(".ev").textContent = "Test: " + a.evidence;
    $("audit").appendChild(li);
  });
  D.prereg.forEach(function (p) {
    var li = document.createElement("li");
    var cls = p.status.replace(/ /g, "-");
    li.innerHTML = "<span class=\"id\">" + p.id + "</span><span class=\"t\"></span><span class=\"pill " + cls + "\"></span><span class=\"detail\"></span>";
    li.querySelector(".t").textContent = p.title;
    li.querySelector(".pill").textContent = p.status;
    li.querySelector(".detail").textContent = p.detail;
    $("prereg").appendChild(li);
  });
  if (D.comparison) {
    var t = "<h3>Median per-run RMS, v0.1 against v0.2 (m)</h3><div class=\"table-wrap compare\"><table><thead><tr><th>Environment</th><th>Method</th><th class=\"num\">v0.1</th><th class=\"num\">v0.2</th></tr></thead><tbody>";
    D.comparison.forEach(function (c) {
      t += "<tr><td>" + c.env + "</td><td>" + c.method + "</td><td class=\"num\">" + f2(c.v01) + "</td><td class=\"num\">" + f2(c.v02) + "</td></tr>";
    });
    $("compare").innerHTML = t + "</tbody></table></div>";
  }

  // ---------- table ----------
  (function table() {
    var tbody = document.querySelector("#runs-table tbody"), fEnv = $("f-env"), fDev = $("f-dev");
    var devs = {};
    D.runs.forEach(function (r) { devs[r.device] = r.device_label; });
    Object.keys(devs).sort().forEach(function (d) {
      var o = document.createElement("option"); o.value = d; o.textContent = devs[d]; fDev.appendChild(o);
    });
    var sortKey = "session", dir = 1;
    function render() {
      var rows = D.runs.filter(function (r) {
        return (!fEnv.value || r.env === fEnv.value) && (!fDev.value || r.device === fDev.value);
      }).slice().sort(function (a, b) {
        var x = a[sortKey], y = b[sortKey];
        if (x == null) return 1; if (y == null) return -1;
        return (x < y ? -1 : x > y ? 1 : 0) * dir;
      });
      tbody.innerHTML = rows.map(function (r) {
        return "<tr><td>" + r.session + "</td><td>" + r.device_label + "</td><td class=\"num\">" + f2(r.chipset) +
          "</td><td class=\"num\">" + f2(r.spp_l1) + "</td><td class=\"num\">" + (r.fix_rate == null ? "–" : (r.fix_rate * 100).toFixed(1) + "%") +
          "</td><td class=\"num\">" + (r.sats_l1 == null ? "–" : r.sats_l1) + "</td></tr>";
      }).join("");
      $("f-count").textContent = rows.length + " of " + D.runs.length + " runs";
    }
    document.querySelectorAll("#runs-table th").forEach(function (th) {
      th.addEventListener("click", function () {
        var k = th.getAttribute("data-k");
        dir = sortKey === k ? -dir : 1; sortKey = k;
        document.querySelectorAll("#runs-table th").forEach(function (o) { o.removeAttribute("aria-sort"); });
        th.setAttribute("aria-sort", dir > 0 ? "ascending" : "descending");
        render();
      });
    });
    fEnv.addEventListener("change", render);
    fDev.addEventListener("change", render);
    render();
  })();
})();
