(function () {
  "use strict";

  var DATA_URL = "/basketball/wins_losses_analysis.json";
  var PHOTO_BASE = "/basketball/players/";
  var mode = document.body.getAttribute("data-mode") === "losses" ? "losses" : "wins";
  var state = {
    data: null,
    sort: { key: "onNetRtg", dir: "desc" },
    lineupSize: "5",
    lineupView: mode === "losses" ? "worst" : "top",
    venue: "all",
    query: "",
    margin: "all"
  };

  var els = {
    status: document.getElementById("status"),
    app: document.getElementById("app"),
    heroKpis: document.getElementById("hero-kpis"),
    heroLede: document.getElementById("hero-lede")
  };

  function n(value, digits) {
    var num = Number(value);
    if (!isFinite(num)) return "0";
    var d = digits === undefined ? 1 : digits;
    return num.toLocaleString("tr-TR", { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  function ni(value) { return n(value, 0); }
  function pct(value) { return n(value, 1) + "%"; }
  function signed(value, digits) {
    var num = Number(value) || 0;
    var txt = n(Math.abs(num), digits === undefined ? 1 : digits);
    if (num > 0) return "+" + txt;
    if (num < 0) return "-" + txt;
    return txt;
  }
  function clsSigned(value) {
    var num = Number(value) || 0;
    if (num > 0) return "pos";
    if (num < 0) return "neg";
    return "";
  }
  function photo(slug) { return PHOTO_BASE + slug + ".webp"; }
  function escapeHtml(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/\u2014/g, ", ")
      .replace(/\u2013/g, "-");
  }
  function metric(text, key) {
    return window.BB ? BB.label(text, key) : text;
  }
  function metricHead(text, key) {
    return window.BB ? BB.head(text, key) : text;
  }
  function kpi(label, value) {
    return '<div class="kpi"><b>' + value + "</b><span>" + metric(label) + "</span></div>";
  }
  function faces(players) {
    return '<span class="faces">' + players.map(function (p) {
      return '<img class="mini" src="' + photo(p.slug) + '" alt="' + escapeHtml(p.name) + '" title="' + escapeHtml(p.name) + '">';
    }).join("") + "</span>";
  }
  function names(players) {
    return players.map(function (p) { return p.name; }).join(", ");
  }

  function compareRow(label, winVal, lossVal, digits, suffix, metricKey) {
    var w = Number(winVal) || 0;
    var l = Number(lossVal) || 0;
    var max = Math.max(Math.abs(w), Math.abs(l), 0.01);
    var suf = suffix || "";
    return '<div class="compare-row"><span>' + metric(label, metricKey || label) + '</span><div class="compare-track"><i class="w" style="width:' +
      (Math.abs(w) / max * 100) + '%"></i></div><strong>' + n(w, digits) + suf +
      '</strong><strong>' + n(l, digits) + suf + "</strong></div>";
  }

  function renderHero() {
    var d = state.data;
    var rec = d.meta.record;
    var w = d.macroComparison.wins;
    var l = d.macroComparison.losses;
    if (mode === "wins") {
      els.heroLede.textContent =
        "Fenerbahçe Tarfin 14 galibiyette DRtg " + n(w.drtg, 2) + " ile oynadı. Evinde " +
        rec.homeWins + "-" + rec.homeLosses + " yaptı ve sürenin %" + n(w.gameFlow.avgTimeLeadingPct, 1) +
        " kadarında önde kaldı.";
      els.heroKpis.innerHTML = [
        kpi("Derece", rec.wins + "-" + rec.losses),
        kpi("İç saha", rec.homeWins + "-" + rec.homeLosses),
        kpi("Galibiyet DRtg", n(w.drtg, 2)),
        kpi("Mağlubiyet DRtg", n(l.drtg, 2)),
        kpi("Önde süre", pct(w.gameFlow.avgTimeLeadingPct)),
        kpi("3P%", pct(w.shooting.fg3Pct))
      ].join("");
    } else {
      els.heroLede.textContent =
        "5 mağlubiyetin tamamı deplasmanda geldi. DRtg " + n(l.drtg, 2) +
        " oldu, rakipler maç başı " + n(l.oppPpg, 1) + " sayı attı ve Fenerbahçe sürenin %" +
        n(l.gameFlow.avgTimeTrailingPct, 1) + " kadarında geride kaldı.";
      els.heroKpis.innerHTML = [
        kpi("Mağlubiyet", String(rec.losses)),
        kpi("Deplasman", rec.awayWins + "-" + rec.awayLosses),
        kpi("DRtg", n(l.drtg, 2)),
        kpi("Rakip PPG", n(l.oppPpg, 1)),
        kpi("Geride süre", pct(l.gameFlow.avgTimeTrailingPct)),
        kpi("3P%", pct(l.shooting.fg3Pct))
      ].join("");
    }
  }

  function renderMacro() {
    var w = state.data.macroComparison.wins;
    var l = state.data.macroComparison.losses;
    var qKeys = ["Q1", "Q2", "Q3", "Q4"];
    var html = '<section class="section"><h2>Galibiyet ve Mağlubiyet Karşılaştırması</h2>' +
      '<p class="hint">İndigo çubuk galibiyet, gül çubuk mağlubiyet değeridir. Dört faktör, şut bölgeleri, çeyrek farkı ve durumsal üretim yan yana durur.</p>' +
      '<p class="callout">Galibiyetlerde DRtg ' + n(w.drtg, 2) + ', mağlubiyetlerde ' + n(l.drtg, 2) +
      '. DRtg 110 altında 11-0. Galibiyetlerde önde süre ' + pct(w.gameFlow.avgTimeLeadingPct) +
      ', Q1 ' + signed(w.quarters.Q1.avgPlusMinus, 1) + '/maç, Q3 ' + signed(w.quarters.Q3.avgPlusMinus, 1) +
      '/maç, 3P% ' + pct(w.shooting.fg3Pct) + ', asistli isabet ' + pct(w.shooting.assistedPct) +
      ', POT ' + n(w.situational.potPpg, 1) + ' PPG. Mağlubiyetlerde geride süre ' +
      pct(l.gameFlow.avgTimeTrailingPct) + ', 3P% ' + pct(l.shooting.fg3Pct) +
      ', Q2 3P% ' + pct(l.quarters.Q2.fbFg3Pct) + ', TOV% ' + pct(l.teamFourFactors.tovPct) +
      ', rakip ORB% ' + pct(l.oppFourFactors.orbPct) + ', clutch +/- ' + signed(l.situational.clutch.plusMinus, 0) + '.</p>' +
      '<div class="grid-2"><div class="card"><h3>Hücum ve savunma</h3>' +
      compareRow("PPG", w.ppg, l.ppg, 1) +
      compareRow("Rakip PPG", w.oppPpg, l.oppPpg, 1) +
      compareRow("ORtg", w.ortg, l.ortg, 2) +
      compareRow("DRtg", w.drtg, l.drtg, 2) +
      compareRow("Net", w.netRtg, l.netRtg, 2) +
      compareRow("Pace", w.pace, l.pace, 2) +
      "</div><div class=\"card\"><h3>Dört faktör: Fenerbahçe</h3>" +
      compareRow("eFG%", w.teamFourFactors.efgPct, l.teamFourFactors.efgPct, 1, "%") +
      compareRow("TOV%", w.teamFourFactors.tovPct, l.teamFourFactors.tovPct, 1, "%") +
      compareRow("ORB%", w.teamFourFactors.orbPct, l.teamFourFactors.orbPct, 1, "%") +
      compareRow("FTr", w.teamFourFactors.ftr, l.teamFourFactors.ftr, 1, "%") +
      "</div><div class=\"card\"><h3>Dört faktör: Rakip</h3>" +
      compareRow("eFG%", w.oppFourFactors.efgPct, l.oppFourFactors.efgPct, 1, "%", "Rakip eFG%") +
      compareRow("TOV%", w.oppFourFactors.tovPct, l.oppFourFactors.tovPct, 1, "%", "Rakip TOV%") +
      compareRow("ORB%", w.oppFourFactors.orbPct, l.oppFourFactors.orbPct, 1, "%", "Rakip ORB%") +
      compareRow("FTr", w.oppFourFactors.ftr, l.oppFourFactors.ftr, 1, "%", "Rakip FTr") +
      "</div><div class=\"card\"><h3>Şut bölgeleri FG%</h3>" +
      compareRow("Rim", w.shotZones.rim.fgPct, l.shotZones.rim.fgPct, 1, "%") +
      compareRow("Paint", w.shotZones.paint.fgPct, l.shotZones.paint.fgPct, 1, "%") +
      compareRow("Mid", w.shotZones.midRange.fgPct, l.shotZones.midRange.fgPct, 1, "%") +
      compareRow("3P", w.shotZones.three.fgPct, l.shotZones.three.fgPct, 1, "%") +
      "</div></div>";

    html += '<div class="grid-2" style="margin-top:1rem"><div class="card"><h3>Çeyrek +/- maç başı</h3>' +
      qKeys.map(function (q) {
        return compareRow(q, w.quarters[q].avgPlusMinus, l.quarters[q].avgPlusMinus, 1);
      }).join("") +
      (l.quarters.OT ? compareRow("OT", 0, l.quarters.OT.avgPlusMinus, 1) : "") +
      "</div><div class=\"card\"><h3>Durumsal üretim</h3>" +
      compareRow("ATO PPP", w.situational.ato.ppp, l.situational.ato.ppp, 2) +
      compareRow("2. şans PPG", w.situational.secondChancePpg, l.situational.secondChancePpg, 1) +
      compareRow("POT PPG", w.situational.potPpg, l.situational.potPpg, 1) +
      compareRow("Fastbreak PPG", w.situational.fastbreakPpg, l.situational.fastbreakPpg, 1) +
      compareRow("Clutch +/-", w.situational.clutch.plusMinus, l.situational.clutch.plusMinus, 0) +
      compareRow("Asistli %", w.shooting.assistedPct, l.shooting.assistedPct, 1, "%") +
      "</div></div>";

    html += '<div class="card" style="margin-top:1rem"><h3>Eşik tablosu</h3><div class="table-wrap"><table class="mini-table"><thead><tr><th class="left">' + metricHead("Durum") + "</th><th>" + metricHead("G") + "</th><th>" + metricHead("M") + "</th><th>" + metricHead("Galibiyet %") + "</th></tr></thead><tbody>" +
      state.data.macroComparison.thresholds.map(function (t) {
        return "<tr><td class=\"left\">" + escapeHtml(t.label) + "</td><td>" + ni(t.wins) + "</td><td>" + ni(t.losses) + "</td><td>" + pct(t.winPct) + "</td></tr>";
      }).join("") + "</tbody></table></div></div></section>";
    return html;
  }

  function renderDrivers() {
    var list = mode === "wins" ? state.data.keyDrivers.winBlueprint : state.data.keyDrivers.lossAnatomy;
    var title = mode === "wins" ? "6 Galibiyet Şablonu" : "6 Mağlubiyet Anatomisi";
    return '<section class="section"><h2>' + title + "</h2><div class=\"driver-grid\">" +
      list.map(function (item) {
        return '<article class="driver"><h3>' + escapeHtml(item.title) + '</h3><span class="metric-pill">' +
          escapeHtml(item.metricHighlight) + "</span><p>" + escapeHtml(item.summary) + "</p><ul>" +
          item.evidence.map(function (e) { return "<li>" + escapeHtml(e) + "</li>"; }).join("") +
          "</ul></article>";
      }).join("") + "</div></section>";
  }

  function playerRows() {
    var rows = state.data.playerSplits.slice();
    var key = state.sort.key;
    var dir = state.sort.dir === "asc" ? 1 : -1;
    rows.sort(function (a, b) {
      var av, bv;
      if (key === "name") return a.name.localeCompare(b.name, "tr") * dir;
      if (key === "netDrop") {
        av = (a.losses.onNetRtg || 0) - (a.wins.onNetRtg || 0);
        bv = (b.losses.onNetRtg || 0) - (b.wins.onNetRtg || 0);
      } else if (key.indexOf("w.") === 0) {
        av = a.wins[key.slice(2)]; bv = b.wins[key.slice(2)];
      } else if (key.indexOf("l.") === 0) {
        av = a.losses[key.slice(2)]; bv = b.losses[key.slice(2)];
      } else {
        av = a.winMinusLoss[key]; bv = b.winMinusLoss[key];
      }
      av = Number(av) || 0; bv = Number(bv) || 0;
      return av === bv ? 0 : (av > bv ? dir : -dir);
    });
    return rows;
  }

  function th(key, label, left) {
    var sorted = state.sort.key === key ? " sorted" : "";
    return '<th class="' + (left ? "left " : "") + sorted + '" data-sort="' + key + '">' + metricHead(label) + "</th>";
  }

  function renderPlayers() {
    var title = mode === "wins" ? "Oyuncu Galibiyet ve Mağlubiyet Splitleri" : "Mağlubiyetlerde Düşen Oyuncular";
    var powell = state.data.playerSplits.find(function (p) { return p.slug === "dwight-powell"; });
    var larkin = state.data.playerSplits.find(function (p) { return p.slug === "shane-larkin"; });
    var shields = state.data.playerSplits.find(function (p) { return p.slug === "shavon-shields"; });
    var bingham = state.data.playerSplits.find(function (p) { return p.slug === "marcus-bingham"; });
    var note = "";
    if (mode === "losses" && powell && larkin && shields && bingham) {
      note = '<p class="callout">Larkin Net Rating salınımı ' + signed(larkin.winMinusLoss.onNetRtg, 1) +
        ". Shields TS% " + pct(shields.wins.tsPct) + " seviyesinden " + pct(shields.losses.tsPct) +
        " seviyesine indi. Bingham mağlubiyet Net Rating " + signed(bingham.losses.onNetRtg, 1) +
        ". Powell 5 mağlubiyetin " + (5 - powell.losses.gp) + " tanesinde yoktu, " + powell.losses.gp + " maç oynadı.</p>";
    }
    var rows = playerRows().map(function (p) {
      return "<tr><td class=\"left\"><span class=\"player-cell\"><img src=\"" + photo(p.slug) + "\" alt=\"" +
        escapeHtml(p.name) + "\"><span>" + escapeHtml(p.name) + "</span></span></td>" +
        "<td>" + ni(p.wins.gp) + "</td><td>" + n(p.wins.ppg, 1) + "</td><td>" + pct(p.wins.tsPct) + "</td><td>" + pct(p.wins.fg3Pct) +
        "</td><td>" + pct(p.wins.usgPct) + "</td><td class=\"" + clsSigned(p.wins.onNetRtg) + "\">" + signed(p.wins.onNetRtg, 1) +
        "</td><td>" + ni(p.losses.gp) + "</td><td>" + n(p.losses.ppg, 1) + "</td><td>" + pct(p.losses.tsPct) + "</td><td>" + pct(p.losses.fg3Pct) +
        "</td><td>" + pct(p.losses.usgPct) + "</td><td class=\"" + clsSigned(p.losses.onNetRtg) + "\">" + signed(p.losses.onNetRtg, 1) +
        "</td><td class=\"" + clsSigned(p.winMinusLoss.ppg) + "\">" + signed(p.winMinusLoss.ppg, 1) +
        "</td><td class=\"" + clsSigned(p.winMinusLoss.tsPct) + "\">" + signed(p.winMinusLoss.tsPct, 1) +
        "</td><td class=\"" + clsSigned(p.winMinusLoss.onNetRtg) + "\">" + signed(p.winMinusLoss.onNetRtg, 1) + "</td></tr>";
    }).join("");
    return '<section class="section"><h2>' + title + "</h2>" + note +
      '<div class="table-wrap"><table><thead><tr>' + th("name", "Oyuncu", true) +
      th("w.gp", "G GP") + th("w.ppg", "G PPG") + th("w.tsPct", "G TS%") + th("w.fg3Pct", "G 3P%") + th("w.usgPct", "G USG%") + th("w.onNetRtg", "G Net") +
      th("l.gp", "M GP") + th("l.ppg", "M PPG") + th("l.tsPct", "M TS%") + th("l.fg3Pct", "M 3P%") + th("l.usgPct", "M USG%") + th("l.onNetRtg", "M Net") +
      th("ppg", "Δ PPG") + th("tsPct", "Δ TS%") + th("onNetRtg", "Δ Net") +
      "</tr></thead><tbody>" + rows + "</tbody></table></div></section>";
  }

  function currentLineups() {
    var splits = state.data.lineupSplits;
    if (mode === "wins") {
      if (state.lineupSize === "2") return splits.wins.top2Man;
      if (state.lineupSize === "3") return splits.wins.top3Man;
      return splits.wins.top5Man;
    }
    if (state.lineupView === "best") return splits.losses.best5ManInLosses;
    if (state.lineupSize === "2") return splits.losses.worst2Man;
    if (state.lineupSize === "3") return splits.losses.worst3Man;
    return splits.losses.worst5Man;
  }

  function renderLineups() {
    var title = mode === "wins" ? "Kazandıran Kadrolar" : "Mağlubiyetlerde Zorlanan Kadrolar";
    var rows = currentLineups().map(function (lu) {
      return "<tr><td class=\"left\"><div class=\"player-cell\">" + faces(lu.players) + "<span>" + escapeHtml(names(lu.players)) +
        "</span></div></td><td>" + n(lu.min, 1) + "</td><td>" + n(lu.ortg, 2) + "</td><td>" + n(lu.drtg, 2) +
        "</td><td class=\"" + clsSigned(lu.netRtg) + "\">" + signed(lu.netRtg, 2) +
        "</td><td class=\"" + clsSigned(lu.plusMinus) + "\">" + signed(lu.plusMinus, 0) + "</td></tr>";
    }).join("");
    var extra = "";
    if (mode === "losses") {
      extra = '<button type="button" class="switch" data-lineup-view="worst" aria-pressed="' + (state.lineupView === "worst") + '">Zorlananlar</button>' +
        '<button type="button" class="switch" data-lineup-view="best" aria-pressed="' + (state.lineupView === "best") + '">Mağlubiyette artı veren 5\'liler</button>';
    }
    return '<section class="section"><h2>' + title + "</h2>" +
      '<div class="toolbar">' +
      '<button type="button" class="switch" data-lineup-size="2" aria-pressed="' + (state.lineupSize === "2" && !(mode === "losses" && state.lineupView === "best")) + '">2\'li</button>' +
      '<button type="button" class="switch" data-lineup-size="3" aria-pressed="' + (state.lineupSize === "3" && !(mode === "losses" && state.lineupView === "best")) + '">3\'lü</button>' +
      '<button type="button" class="switch" data-lineup-size="5" aria-pressed="' + (state.lineupSize === "5" && !(mode === "losses" && state.lineupView === "best")) + '">5\'li</button>' +
      extra + "</div>" +
      '<div class="table-wrap"><table><thead><tr><th class="left">Kadro</th><th>' + metricHead("MIN") + "</th><th>" + metricHead("ORtg") + "</th><th>" + metricHead("DRtg") + "</th><th>" + metricHead("Net Rating") + "</th><th>" + metricHead("+/-") + "</th></tr></thead><tbody>" +
      rows + "</tbody></table></div></section>";
  }

  function flowSvg(game) {
    var tl = game.gameFlow.scoreTimeline || [];
    if (!tl.length) return "";
    var tmax = tl[tl.length - 1].t || 40;
    var maxAbs = 8;
    tl.forEach(function (p) { maxAbs = Math.max(maxAbs, Math.abs(p.diff || 0)); });
    var W = 640, H = 220, L = 36, R = 12, T = 16, B = 28;
    var innerW = W - L - R, innerH = H - T - B;
    function x(t) { return L + (t / tmax) * innerW; }
    function y(diff) { return T + innerH / 2 - (diff / maxAbs) * (innerH / 2 - 6); }
    var zero = y(0);
    var pts = tl.map(function (p) { return x(p.t).toFixed(1) + "," + y(p.diff).toFixed(1); }).join(" ");
    var areaPos = "M " + x(tl[0].t).toFixed(1) + " " + zero;
    var areaNeg = areaPos;
    tl.forEach(function (p) {
      var yy = y(Math.max(p.diff, 0));
      areaPos += " L " + x(p.t).toFixed(1) + " " + yy.toFixed(1);
      yy = y(Math.min(p.diff, 0));
      areaNeg += " L " + x(p.t).toFixed(1) + " " + yy.toFixed(1);
    });
    areaPos += " L " + x(tl[tl.length - 1].t).toFixed(1) + " " + zero + " Z";
    areaNeg += " L " + x(tl[tl.length - 1].t).toFixed(1) + " " + zero + " Z";
    var marks = [10, 20, 30, 40];
    if (tmax > 40) marks.push(45);
    var qlines = marks.filter(function (m) { return m <= tmax + 0.01; }).map(function (m) {
      return '<line x1="' + x(m) + '" y1="' + T + '" x2="' + x(m) + '" y2="' + (H - B) + '" stroke="rgba(255,255,255,0.12)"/>' +
        '<text x="' + x(m) + '" y="' + (H - 8) + '" fill="#A1A1AA" font-size="10" text-anchor="middle">' + (m === 45 ? "OT" : "Q" + (m / 10)) + "</text>";
    }).join("");
    return '<svg class="flow-chart" viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="' +
      escapeHtml(game.opponent) + ' skor akışı">' +
      '<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#111114"/>' +
      qlines +
      '<line x1="' + L + '" y1="' + zero + '" x2="' + (W - R) + '" y2="' + zero + '" stroke="rgba(99,102,241,0.55)"/>' +
      '<path d="' + areaPos + '" fill="rgba(16,185,129,0.22)"/>' +
      '<path d="' + areaNeg + '" fill="rgba(244,63,94,0.24)"/>' +
      '<polyline points="' + pts + '" fill="none" stroke="#FAFAFA" stroke-width="2"/>' +
      '<text x="8" y="' + (y(maxAbs) + 4) + '" fill="#10B981" font-size="10">+' + maxAbs + "</text>" +
      '<text x="8" y="' + (y(-maxAbs) + 4) + '" fill="#F43F5E" font-size="10">-' + maxAbs + "</text>" +
      "</svg>";
  }

  function runCard(run, bad) {
    var lineup = run.primaryLineup || run.primaryFbLineup || [];
    var contrib = (run.keyContributors || []).map(function (c) {
      return escapeHtml(c.name) + " " + ni(c.pts) + " sayı, " + ni(c.ast) + " asist";
    }).join("; ");
    var scorers = (run.oppScorers || []).map(function (c) {
      return escapeHtml(c.name) + " " + ni(c.pts);
    }).join(", ");
    var br = run.breakdown;
    var breakdown = br
      ? "FB top kaybı " + ni(br.fbTov) + ", FB kaçan şut " + ni(br.fbMissedFg) +
        ", rakip 3P " + ni(br.oppFg3m) + ", rakip hücum ribaundu " + ni(br.oppOrb) + ", rakip FT " + ni(br.oppFtm)
      : "";
    return '<article class="run' + (bad ? " bad" : "") + '"><strong>' + escapeHtml(run.quarter) +
      (run.endQuarter && run.endQuarter !== run.quarter ? " / " + escapeHtml(run.endQuarter) : "") +
      " · " + escapeHtml(run.startClock) + " - " + escapeHtml(run.endClock) +
      "</strong><p>Seri " + ni(run.fbPts) + "-" + ni(run.oppPts) + ", net " + signed(run.fbPts - run.oppPts, 0) +
      ", süre " + ni(run.durationSec) + " sn, skor " + escapeHtml(run.startScore) + " -> " + escapeHtml(run.endScore) +
      "</p><div class=\"player-cell\">" + faces(lineup) + "<span>" + escapeHtml(names(lineup)) + "</span></div>" +
      (contrib ? "<p class=\"note\">Katkı: " + contrib + "</p>" : "") +
      (scorers ? "<p class=\"note\">Rakip skor: " + scorers + "</p>" : "") +
      (breakdown ? "<p class=\"note\">" + breakdown + "</p>" : "") +
      "</article>";
  }

  function metricTable(game) {
    var fb = game.fourFactors.fb;
    var opp = game.fourFactors.opp;
    var z = game.shotZones;
    var s = game.situational;
    return '<div class="grid-2"><div class="card"><h3>' + metric("Four Factors") + " ve şut</h3>" +
      "<p>" + metric("ORtg") + " " + n(game.fourFactors.ortg, 2) + ", " + metric("DRtg") + " " + n(game.fourFactors.drtg, 2) +
      ", " + metric("Net") + " " + signed(game.fourFactors.netRtg, 2) + ", " + metric("Pace") + " " + n(game.fourFactors.pace, 1) + ".</p>" +
      "<p>FB " + metric("eFG%") + " " + pct(fb.efgPct) + ", " + metric("TOV%") + " " + pct(fb.tovPct) + ", " + metric("ORB%") + " " + pct(fb.orbPct) + ", " + metric("FTr") + " " + pct(fb.ftr) +
      ". " + metric("Rakip eFG%", "Rakip eFG%") + " " + pct(opp.efgPct) + ", " + metric("TOV%", "Rakip TOV%") + " " + pct(opp.tovPct) + ", " + metric("ORB%", "Rakip ORB%") + " " + pct(opp.orbPct) + ", " + metric("FTr", "Rakip FTr") + " " + pct(opp.ftr) + ".</p>" +
      "<p>" + metric("Rim") + " " + ni(z.rim.fgm) + "/" + ni(z.rim.fga) + " (" + pct(z.rim.fgPct) + "), " + metric("Paint") + " " + ni(z.paint.fgm) + "/" + ni(z.paint.fga) +
      " (" + pct(z.paint.fgPct) + "), " + metric("Mid") + " " + ni(z.midRange.fgm) + "/" + ni(z.midRange.fga) + " (" + pct(z.midRange.fgPct) +
      "), " + metric("3P") + " " + ni(z.three.fgm) + "/" + ni(z.three.fga) + " (" + pct(z.three.fgPct) + ").</p></div>" +
      '<div class="card"><h3>Durumsal ve clutch</h3>' +
      "<p>" + metric("ATO") + " " + ni(s.ato.pts) + " sayı / " + ni(s.ato.poss) + " pozisyon, " + metric("PPP") + " " + n(s.ato.ppp, 2) +
      ". " + metric("2. Şans") + " " + ni(s.secondChancePts) + " sayı. " + metric("POT") + " " + ni(s.potPts) +
      " sayı. Hızlı hücum " + ni(s.fastbreakPts) + " sayı.</p>" +
      "<p>" + metric("Clutch") + ": " + (s.clutch.hasClutch ? (ni(s.clutch.ptsFor) + "-" + ni(s.clutch.ptsAgainst) + ", " + metric("+/-") + " " + signed(s.clutch.plusMinus, 0)) : "bu maçta clutch penceresi yok") +
      ".</p></div></div>";
  }

  function lineupMini(list, title) {
    return "<div class=\"card\"><h3>" + title + "</h3>" + list.map(function (lu) {
      return '<div class="player-cell" style="margin:0.35rem 0">' + faces(lu.players) + "<span>" +
        escapeHtml(names(lu.players)) + " · " + n(lu.min, 1) + " dk · " + signed(lu.plusMinus, 0) +
        " · Net " + signed(lu.netRtg, 1) + "</span></div>";
    }).join("") + "</div>";
  }

  function peopleCards(list, withPhoto) {
    return '<div class="people">' + list.map(function (p) {
      var img = withPhoto && p.slug ? '<img src="' + photo(p.slug) + '" alt="' + escapeHtml(p.name) + '">' : "";
      return '<div class="person">' + img + "<div><b>" + escapeHtml(p.name) + "</b><span>" +
        ni(p.pts) + " sayı, " + ni(p.reb) + " rib, " + ni(p.ast) + " ast, PIR " + ni(p.pir) +
        (p.tsPct != null ? ", TS% " + pct(p.tsPct) : "") + "</span></div></div>";
    }).join("") + "</div>";
  }

  function filteredGames() {
    var games = mode === "wins" ? state.data.wins : state.data.losses;
    return games.filter(function (g) {
      if (state.venue === "H" && g.homeAway !== "H") return false;
      if (state.venue === "A" && g.homeAway !== "A") return false;
      if (state.margin === "close" && Math.abs(g.margin) >= 10) return false;
      if (state.margin === "wide" && Math.abs(g.margin) < 10) return false;
      if (state.query) {
        var q = state.query.toLocaleLowerCase("tr");
        if (g.opponent.toLocaleLowerCase("tr").indexOf(q) === -1) return false;
      }
      return true;
    });
  }

  function gameCard(game, open) {
    var ha = game.homeAway === "H" ? "Ev" : "Deplasman";
    var qs = game.quarterScores;
    var qtxt = qs.fb.map(function (v, i) { return v + "-" + qs.opp[i]; }).join(" · ");
    var gf = game.gameFlow;
    var narr = game.narrative || {};
    var body =
      '<div class="game-body">' +
      "<p>Çeyrekler: " + qtxt + (game.isOT ? " · Uzatma" : "") +
      ". Önde %" + n(gf.timeLeadingPct, 1) + ", geride %" + n(gf.timeTrailingPct, 1) +
      ", liderlik değişimi " + ni(gf.leadChanges) +
      ". En büyük fark +" + ni(gf.maxLead.pts) + " (" + escapeHtml(gf.maxLead.quarter) + " " + escapeHtml(gf.maxLead.clock) +
      "), en büyük geri düşüş -" + ni(gf.maxDeficit.pts) + " (" + escapeHtml(gf.maxDeficit.quarter) + " " + escapeHtml(gf.maxDeficit.clock) + ").</p>" +
      '<div class="flow-box">' + flowSvg(game) + "</div>" +
      '<div class="narrative"><h3>' + escapeHtml(narr.headline) + "</h3><p>" +
      escapeHtml(narr.howItHappened).replace(/\n\n/g, "</p><p>") +
      '</p><p class="callout"><strong>Kırılma anı: </strong>' + escapeHtml(narr.turningPoint) + "</p><ul>" +
      (narr.tacticalFactors || []).map(function (f) { return "<li>" + escapeHtml(f) + "</li>"; }).join("") +
      "</ul></div>" +
      "<h3>Kırılma serileri</h3><div class=\"grid-2\"><div><p class=\"note\">Fenerbahçe serileri</p>" +
      (game.bestFbRuns || []).map(function (r) { return runCard(r, false); }).join("") +
      "</div><div><p class=\"note\">Rakip serileri</p>" +
      (game.worstOppRuns || []).map(function (r) { return runCard(r, true); }).join("") +
      "</div></div>" +
      metricTable(game) +
      '<div class="grid-2">' + lineupMini(game.bestLineups || [], "En iyi 5'liler") +
      lineupMini(game.worstLineups || [], "En kötü 5'liler") + "</div>" +
      "<h3>Fenerbahçe'nin öne çıkan 3 oyuncusu</h3>" + peopleCards(game.topPerformers || [], true) +
      "<h3>Rakibin en tehlikeli 2 ismi</h3>" + peopleCards(game.oppTopThreats || [], false) +
      "</div>";

    if (mode === "losses") {
      return '<article class="game-card" id="game-' + game.gameCode + '"><div class="game-head"><div><strong>H' +
        game.round + " · " + escapeHtml(game.date) + " · " + escapeHtml(game.opponent) +
        '</strong> <span class="ha">' + ha + "</span><div class=\"note\">" + escapeHtml(narr.headline) +
        "</div></div><strong>" + game.fbScore + "-" + game.oppScore + " (" + signed(game.margin, 0) + ")</strong></div>" +
        body + "</article>";
    }
    return '<details class="game-card" id="game-' + game.gameCode + '"' + (open ? " open" : "") + "><summary><div><strong>H" +
      game.round + " · " + escapeHtml(game.date) + " · " + escapeHtml(game.opponent) +
      '</strong> <span class="ha">' + ha + "</span><div class=\"note\">" + escapeHtml(narr.headline) +
      "</div></div><strong>" + game.fbScore + "-" + game.oppScore + " (" + signed(game.margin, 0) + ")</strong></summary>" +
      body + "</details>";
  }

  function renderGames() {
    var games = filteredGames();
    var title = mode === "wins" ? "14 Galibiyetin Maç Maç Adli Analizi" : "5 Mağlubiyetin Maç Maç Adli İncelemesi";
    var jumps = "";
    if (mode === "losses") {
      jumps = '<div class="jump-pills">' + state.data.losses.map(function (g) {
        return '<a href="#game-' + g.gameCode + '">H' + g.round + " " + escapeHtml(g.opponent) + " " + g.fbScore + "-" + g.oppScore + "</a>";
      }).join("") + "</div>";
    }
    var filters = mode === "wins"
      ? '<div class="toolbar">' +
        '<label>Saha <select id="filter-venue"><option value="all">Tümü</option><option value="H">Ev</option><option value="A">Deplasman</option></select></label>' +
        '<label>' + metric("Fark") + ' <select id="filter-margin"><option value="all">Tümü</option><option value="close">Tek haneli</option><option value="wide">Çift haneli</option></select></label>' +
        '<label>Rakip <input id="filter-query" type="search" placeholder="Rakip ara" value="' + escapeHtml(state.query) + '"></label>' +
        '<span class="note">' + games.length + " maç</span></div>"
      : "";
    return '<section class="section" id="maclar"><h2>' + title + "</h2>" + jumps + filters +
      '<div class="game-stack">' + games.map(function (g) { return gameCard(g, mode === "losses"); }).join("") +
      (games.length ? "" : '<p class="note">Bu filtrede maç yok.</p>') +
      "</div></section>";
  }

  function render() {
    if (window.BB) BB.hide();
    els.app.innerHTML = renderMacro() + renderDrivers() + renderPlayers() + renderLineups() + renderGames();
    var venue = document.getElementById("filter-venue");
    var margin = document.getElementById("filter-margin");
    if (venue) venue.value = state.venue;
    if (margin) margin.value = state.margin;
  }

  function onClick(ev) {
    if (ev.target.closest(".metric-info")) return;
    var sortTh = ev.target.closest("th[data-sort]");
    if (sortTh) {
      var key = sortTh.getAttribute("data-sort");
      if (state.sort.key === key) state.sort.dir = state.sort.dir === "desc" ? "asc" : "desc";
      else {
        state.sort.key = key;
        state.sort.dir = key === "name" ? "asc" : "desc";
      }
      render();
      return;
    }
    var sizeBtn = ev.target.closest("[data-lineup-size]");
    if (sizeBtn) {
      state.lineupSize = sizeBtn.getAttribute("data-lineup-size");
      if (mode === "losses") state.lineupView = "worst";
      render();
      return;
    }
    var viewBtn = ev.target.closest("[data-lineup-view]");
    if (viewBtn) {
      state.lineupView = viewBtn.getAttribute("data-lineup-view");
      render();
    }
  }

  function onChange(ev) {
    if (ev.target.id === "filter-venue") {
      state.venue = ev.target.value;
      render();
    } else if (ev.target.id === "filter-margin") {
      state.margin = ev.target.value;
      render();
    }
  }

  function boot() {
    document.addEventListener("click", onClick);
    document.addEventListener("change", onChange);
    document.addEventListener("input", function (ev) {
      if (ev.target.id === "filter-query") {
        state.query = ev.target.value;
        render();
        var input = document.getElementById("filter-query");
        if (input) {
          input.focus();
          input.setSelectionRange(input.value.length, input.value.length);
        }
      }
    });
    fetch(DATA_URL).then(function (res) {
      if (!res.ok) throw new Error("wins_losses_analysis.json yüklenemedi");
      return res.json();
    }).then(function (data) {
      state.data = data;
      els.status.hidden = true;
      renderHero();
      render();
    }).catch(function (err) {
      els.status.textContent = "Veri yüklenemedi: " + err.message;
    });
  }

  boot();
})();
