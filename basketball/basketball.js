(function () {
  "use strict";

  var DATA_URL = "/basketball/data.json";
  var PHOTO_BASE = "/basketball/players/";
  var TABS = [
    { id: "ozet", label: "Takım Özeti" },
    { id: "verimlilik", label: "Verimlilik ve Şut" },
    { id: "oyun", label: "Oyun Kurma" },
    { id: "onoff", label: "On/Off ve Dört Faktör" },
    { id: "kadro", label: "Kadrolar" },
    { id: "clutch", label: "Clutch" },
    { id: "ribaund", label: "Ribaund ve Durum" },
    { id: "etki", label: "Etki ve Şut Haritası" }
  ];

  var state = {
    data: null,
    tab: "ozet",
    per40: false,
    sort: {},
    lineupSize: "twoMan",
    lineupMin: 8,
    lineupPlayer: "",
    assistPasser: "",
    assistScorer: "",
    shotPlayer: "",
    shotResult: "all",
    shotZone: "all",
    gameLogOpen: false
  };

  var els = {
    status: document.getElementById("status"),
    panels: document.getElementById("panels"),
    tabs: document.getElementById("tabs"),
    heroKpis: document.getElementById("hero-kpis"),
    heroLede: document.getElementById("hero-lede"),
    drawer: document.getElementById("player-drawer"),
    backdrop: document.getElementById("drawer-backdrop")
  };

  function n(value, digits) {
    if (value === null || value === undefined || value === "") return "0";
    var num = Number(value);
    if (!isFinite(num)) return "0";
    var d = digits === undefined ? 1 : digits;
    return num.toLocaleString("tr-TR", { minimumFractionDigits: d, maximumFractionDigits: d });
  }

  function ni(value) {
    return n(value, 0);
  }

  function pct(value) {
    return n(value, 1) + "%";
  }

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

  function photo(slug) {
    return PHOTO_BASE + slug + ".webp";
  }

  function positionTr(pos) {
    if (pos === "Guard") return "Guard";
    if (pos === "Forward") return "Forvet";
    if (pos === "Center") return "Pivot";
    return pos || "";
  }

  function playerBySlug(slug) {
    return state.data.players.find(function (p) { return p.slug === slug; });
  }

  function playerById(id) {
    return state.data.players.find(function (p) { return p.id === id; });
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function sortState(key, fallbackKey, fallbackDir) {
    if (!state.sort[key]) state.sort[key] = { key: fallbackKey, dir: fallbackDir || "desc" };
    return state.sort[key];
  }

  function applySort(rows, spec, getter) {
    var dir = spec.dir === "asc" ? 1 : -1;
    return rows.slice().sort(function (a, b) {
      var av = getter(a, spec.key);
      var bv = getter(b, spec.key);
      if (typeof av === "string" || typeof bv === "string") {
        return String(av).localeCompare(String(bv), "tr") * dir;
      }
      av = Number(av) || 0;
      bv = Number(bv) || 0;
      if (av === bv) return 0;
      return av > bv ? dir : -dir;
    });
  }

  function th(table, key, label, left) {
    var spec = sortState(table, key);
    var sorted = spec.key === key ? " sorted" : "";
    var content = window.BB ? BB.head(label) : label;
    return '<th class="' + (left ? "left " : "") + sorted + '" data-table="' + table + '" data-key="' + key + '">' + content + "</th>";
  }

  function metric(text, key) {
    return window.BB ? BB.label(text, key) : text;
  }

  function playerBtn(player) {
    return (
      '<button type="button" class="player-cell" data-player="' + escapeHtml(player.slug) + '" style="background:none;border:0;padding:0;cursor:pointer;color:inherit;text-align:left">' +
      '<img src="' + photo(player.slug) + '" alt="' + escapeHtml(player.name) + '" width="32" height="32">' +
      "<span>" + escapeHtml(player.name) + "</span></button>"
    );
  }

  function kpi(label, value) {
    return '<div class="kpi"><b>' + value + "</b><span>" + metric(label) + "</span></div>";
  }

  function renderHero() {
    var d = state.data;
    var s = d.team.summary;
    var rec = d.meta.record;
    els.heroLede.textContent =
      d.meta.team + ", " + d.meta.season + " EuroLeague sezonunda " + d.meta.gamesCount +
      " maçta " + rec.wins + "-" + rec.losses + " yaptı. Hücumda " + ni(s.ptsFor) +
      " sayı üretti, savunmada " + ni(s.ptsAgainst) + " sayı yedi.";
    els.heroKpis.innerHTML = [
      kpi("Derece", rec.wins + "-" + rec.losses),
      kpi("ORtg", n(s.ortg, 2)),
      kpi("DRtg", n(s.drtg, 2)),
      kpi("Net Rating", signed(s.netRtg, 2)),
      kpi("Pace", n(s.pace, 2)),
      kpi("ATO PPP", n(d.team.situational.ato.ppp, 3))
    ].join("");
  }

  function renderTabs() {
    els.tabs.innerHTML = TABS.map(function (tab) {
      var selected = tab.id === state.tab;
      return '<button type="button" class="tab" role="tab" id="tab-' + tab.id + '" data-tab="' + tab.id +
        '" aria-selected="' + selected + '" aria-controls="panel-' + tab.id + '">' + tab.label + "</button>";
    }).join("");
  }

  function quarterBars(quarters) {
    var keys = ["Q1", "Q2", "Q3", "Q4", "OT"];
    var max = 1;
    keys.forEach(function (k) {
      max = Math.max(max, Math.abs(quarters[k].plusMinus || 0));
    });
    return '<div class="q-bars">' + keys.map(function (k) {
      var pm = quarters[k].plusMinus || 0;
      var width = (Math.abs(pm) / max) * 50;
      var fill = pm >= 0
        ? '<i class="q-fill pos" style="width:' + width + '%"></i>'
        : '<i class="q-fill neg" style="width:' + width + '%"></i>';
      return '<div class="q-row"><span>' + k + '</span><div class="q-track">' + fill +
        '<i class="q-mid"></i></div><strong class="' + clsSigned(pm) + '">' + signed(pm, 0) + "</strong></div>";
    }).join("") + "</div>";
  }

  function renderOverview() {
    var d = state.data;
    var s = d.team.summary;
    var c = d.team.clutch;
    var sit = d.team.situational;
    var games = d.games.map(function (g) {
      var ha = g.homeAway === "H" ? "İç saha" : "Deplasman";
      var ot = g.isOT ? " · Uzatma" : "";
      return '<div class="game"><span class="muted">H' + g.round + "</span><span class=\"hide-sm muted\">" +
        escapeHtml(g.date) + "</span><span>" + ha + " · " + escapeHtml(g.opponent) + ot +
        '</span><strong>' + g.fbScore + "-" + g.oppScore + '</strong><span class="badge ' + g.result + '">' +
        (g.result === "W" ? "G" : "M") + "</span></div>";
    }).join("");

    return (
      '<section class="panel' + (state.tab === "ozet" ? " is-on" : "") + '" id="panel-ozet" role="tabpanel">' +
      "<h2>Takım Özeti ve 19 Maçlık Sezon</h2>" +
      '<p class="hint">Hücum ve savunma reytingleri 100 pozisyon başınadır. Clutch tanımı: 4. çeyreğin son 2 dakikası ve tüm uzatmalar, skor farkı 5 sayı veya daha az.</p>' +
      '<div class="grid-3">' +
      kpiCard(metric("Maç başı sayı"), n(d.team.ppg, 1), "Rakip " + n(d.team.oppPpg, 1)) +
      kpiCard(metric("Maç başı fark"), signed(d.team.marginPg, 1), "Toplam +/- " + signed(s.plusMinus, 0)) +
      kpiCard(metric("Pozisyon"), ni(s.possOff) + " / " + ni(s.possDef), "Hücum / savunma") +
      "</div>" +
      '<div class="grid-2" style="margin-top:1rem">' +
      '<div class="card"><h3>Çeyrek ' + metric("+/-") + " dağılımı</h3>" + quarterBars(d.team.quarters) +
      '<p class="note">Q1 ' + signed(d.team.quarters.Q1.plusMinus, 0) +
      ", Q2 " + signed(d.team.quarters.Q2.plusMinus, 0) +
      ", Q3 " + signed(d.team.quarters.Q3.plusMinus, 0) +
      ", Q4 " + signed(d.team.quarters.Q4.plusMinus, 0) +
      ", OT " + signed(d.team.quarters.OT.plusMinus, 0) + ".</p></div>" +
      '<div class="card"><h3>' + metric("Clutch") + " özeti</h3>" +
      "<p>" + c.games + " maçta clutch süresi oluştu. " + n(c.min, 1) + " dakikada " + ni(c.pts) +
      " sayı, TS% " + pct(c.tsPct) + ", +/- " + signed(c.plusMinus, 0) + ".</p>" +
      "<p>FG " + ni(c.fgm) + "/" + ni(c.fga) + " (" + pct(c.fgPct) + "), 3P " + ni(c.fg3m) + "/" + ni(c.fg3a) +
      " (" + pct(c.fg3Pct) + "), FT " + ni(c.ftm) + "/" + ni(c.fta) + " (" + pct(c.ftPct) + ").</p>" +
      "<p>AST " + ni(c.ast) + ", TOV " + ni(c.tov) + ", STL " + ni(c.stl) + ", BLK " + ni(c.blk) + ".</p>" +
      "<p>ATO: " + ni(sit.ato.poss) + " pozisyon, " + ni(sit.ato.pts) + " sayı, PPP " + n(sit.ato.ppp, 3) + ".</p>" +
      "</div></div>" +
      '<div class="card" style="margin-top:1rem"><h3>19 maçlık fikstür</h3>' +
      '<div class="toolbar"><button type="button" class="switch" id="toggle-log" aria-pressed="' + state.gameLogOpen + '">' +
      (state.gameLogOpen ? "Maç listesini gizle" : "Maç listesini aç") + "</button></div>" +
      (state.gameLogOpen ? '<div class="game-log">' + games + "</div>" : '<p class="note">Liste kapalı. 19 maçın skorları, saha bilgisi ve uzatma durumu burada açılır.</p>') +
      "</div></section>"
    );
  }

  function kpiCard(title, value, sub) {
    return '<div class="card"><h3>' + title + "</h3><b style=\"font-size:1.4rem\">" + value + "</b><p class=\"note\">" + sub + "</p></div>";
  }

  function efficiencyRows() {
    var spec = sortState("eff", "min", "desc");
    return applySort(state.data.players, spec, function (p, key) {
      if (key === "name") return p.name;
      if (state.per40 && p.efficiency.per40[key] !== undefined) return p.efficiency.per40[key];
      if (p.traditional[key] !== undefined) return p.traditional[key];
      if (p.efficiency[key] !== undefined) return p.efficiency[key];
      if (key === "ast2") return p.assisted.fg2.assistedPct;
      if (key === "un2") return p.assisted.fg2.unassistedPct;
      if (key === "ast3") return p.assisted.fg3.assistedPct;
      if (key === "un3") return p.assisted.fg3.unassistedPct;
      if (key === "rim") return p.shotZones.rim.freqPct;
      if (key === "paint") return p.shotZones.paint.freqPct;
      if (key === "mid") return p.shotZones.midRange.freqPct;
      if (key === "three") return p.shotZones.three.freqPct;
      return 0;
    });
  }

  function renderEfficiency() {
    var rows = efficiencyRows().map(function (p) {
      var t = p.traditional;
      var e = p.efficiency;
      var per = e.per40;
      var main = state.per40
        ? "<td>" + n(per.pts, 1) + "</td><td>" + n(per.reb, 1) + "</td><td>" + n(per.ast, 1) + "</td><td>" + n(per.stl, 1) + "</td><td>" + n(per.blk, 1) + "</td><td>" + n(per.tov, 1) + "</td><td>" + n(per.pir, 1) + "</td>"
        : "<td>" + ni(t.gp) + "</td><td>" + n(t.min, 1) + "</td><td>" + n(t.mpg, 1) + "</td><td>" + n(t.ppg, 1) + "</td>";
      return "<tr data-player=\"" + p.slug + "\"><td class=\"left\">" + playerBtn(p) + "</td>" + main +
        "<td>" + pct(e.tsPct) + "</td><td>" + pct(e.efgPct) + "</td><td>" + pct(e.threePAr) + "</td><td>" + pct(e.ftr) +
        "</td><td>" + pct(e.usgPct) + "</td><td>" + pct(p.assisted.fg2.assistedPct) + "</td><td>" + pct(p.assisted.fg2.unassistedPct) +
        "</td><td>" + pct(p.assisted.fg3.assistedPct) + "</td><td>" + pct(p.assisted.fg3.unassistedPct) +
        "</td><td>" + pct(p.shotZones.rim.freqPct) + "</td><td>" + pct(p.shotZones.paint.freqPct) +
        "</td><td>" + pct(p.shotZones.midRange.freqPct) + "</td><td>" + pct(p.shotZones.three.freqPct) + "</td></tr>";
    }).join("");

    var heads = state.per40
      ? th("eff", "pts", "PTS/40") + th("eff", "reb", "REB/40") + th("eff", "ast", "AST/40") + th("eff", "stl", "STL/40") + th("eff", "blk", "BLK/40") + th("eff", "tov", "TOV/40") + th("eff", "pir", "PIR/40")
      : th("eff", "gp", "GP") + th("eff", "min", "MIN") + th("eff", "mpg", "MPG") + th("eff", "ppg", "PPG");

    return (
      '<section class="panel' + (state.tab === "verimlilik" ? " is-on" : "") + '" id="panel-verimlilik" role="tabpanel">' +
      "<h2>Verimlilik ve Şut Profili</h2>" +
      '<p class="hint">Satıra tıklayınca oyuncu derinlemesine paneli açılır. Assisted ve Unassisted oranları 2 sayılık ve 3 sayılık isabetler içindir. Şut bölgeleri Rim, Paint, Mid-Range ve 3P frekansıdır.</p>' +
      '<div class="toolbar"><button type="button" class="switch" id="toggle-per40" aria-pressed="' + state.per40 + '">Per-40</button></div>' +
      '<div class="table-wrap"><table><thead><tr>' + th("eff", "name", "Oyuncu", true) + heads +
      th("eff", "tsPct", "TS%") + th("eff", "efgPct", "eFG%") + th("eff", "threePAr", "3PAr") + th("eff", "ftr", "FTr") + th("eff", "usgPct", "USG%") +
      th("eff", "ast2", "Ast% 2P") + th("eff", "un2", "Unast% 2P") + th("eff", "ast3", "Ast% 3P") + th("eff", "un3", "Unast% 3P") +
      th("eff", "rim", "Rim") + th("eff", "paint", "Paint") + th("eff", "mid", "Mid") + th("eff", "three", "3P") +
      "</tr></thead><tbody>" + rows + "</tbody></table></div></section>"
    );
  }

  function renderPlaymaking() {
    var spec = sortState("play", "pointsCreated", "desc");
    var rows = applySort(state.data.players, spec, function (p, key) {
      if (key === "name") return p.name;
      if (key === "ppp") return p.efficiency.ppp;
      if (key === "pointsCreated") return p.playmaking.pointsCreated.totalPtsCreated;
      if (key === "ast2p") return p.playmaking.pointsCreated.ast2p;
      if (key === "ast3p") return p.playmaking.pointsCreated.ast3p;
      if (key === "ast") return p.traditional.ast;
      if (key === "tov") return p.traditional.tov;
      return p.playmaking[key];
    }).map(function (p) {
      var pm = p.playmaking;
      return "<tr data-player=\"" + p.slug + "\"><td class=\"left\">" + playerBtn(p) + "</td><td>" + pct(pm.astPct) +
        "</td><td>" + pct(pm.tovPct) + "</td><td>" + n(pm.astTo, 2) + "</td><td>" + ni(pm.pointsCreated.totalPtsCreated) +
        "</td><td>" + n(p.efficiency.ppp, 3) + "</td><td>" + ni(pm.pointsCreated.ast2p) + "</td><td>" + ni(pm.pointsCreated.ast3p) +
        "</td><td>" + ni(p.traditional.ast) + "</td><td>" + ni(p.traditional.tov) + "</td></tr>";
    }).join("");

    var edges = state.data.assistNetwork.filter(function (e) {
      if (state.assistPasser && e.passerSlug !== state.assistPasser) return false;
      if (state.assistScorer && e.scorerSlug !== state.assistScorer) return false;
      return true;
    }).sort(function (a, b) { return b.pointsCreated - a.pointsCreated; });

    var options = state.data.players.map(function (p) {
      return '<option value="' + p.slug + '">' + escapeHtml(p.name) + "</option>";
    }).join("");

    var cards = edges.map(function (e) {
      return '<article class="assist-card"><img src="' + photo(e.passerSlug) + '" alt="' + escapeHtml(e.passerName) +
        '"><div><strong>' + escapeHtml(e.passerName) + " → " + escapeHtml(e.scorerName) +
        "</strong><span>" + ni(e.totalAssists) + " asist · 2P " + ni(e.ast2p) + " · 3P " + ni(e.ast3p) +
        " · FT " + ni(e.astFt) + " · " + ni(e.pointsCreated) + " sayı</span></div><img src=\"" + photo(e.scorerSlug) +
        '" alt="' + escapeHtml(e.scorerName) + '"></article>';
    }).join("");

    return (
      '<section class="panel' + (state.tab === "oyun" ? " is-on" : "") + '" id="panel-oyun" role="tabpanel">' +
      "<h2>Oyun Kurma ve Asist Ağı</h2>" +
      '<p class="hint">Points Created, oyuncunun kendi sayıları ile asistlerinden doğan sayıları toplar. PPP, kullanılan pozisyon başına üretilen sayıdır.</p>' +
      '<div class="table-wrap"><table><thead><tr>' + th("play", "name", "Oyuncu", true) + th("play", "astPct", "AST%") +
      th("play", "tovPct", "TOV%") + th("play", "astTo", "AST/TO") + th("play", "pointsCreated", "Points Created") +
      th("play", "ppp", "PPP") + th("play", "ast2p", "Ast 2P") + th("play", "ast3p", "Ast 3P") +
      th("play", "ast", "AST") + th("play", "tov", "TOV") +
      "</tr></thead><tbody>" + rows + "</tbody></table></div>" +
      '<div class="card" style="margin-top:1rem"><h3>Asist Ağı</h3>' +
      '<div class="toolbar"><label>Pasör <select id="assist-passer"><option value="">Tümü</option>' + options +
      '</select></label><label>Bitirici <select id="assist-scorer"><option value="">Tümü</option>' + options +
      "</select></label><span class=\"note\">" + edges.length + " bağlantı</span></div>" +
      '<div class="assist-grid">' + (cards || '<p class="note">Bu filtrede asist bağlantısı yok.</p>') + "</div></div></section>"
    );
  }

  function renderOnOff() {
    var spec = sortState("onoff", "netDiff", "desc");
    var rows = applySort(state.data.players, spec, function (p, key) {
      if (key === "name") return p.name;
      if (key === "onMin") return p.onOff.on.min;
      if (key === "onOrtg") return p.onOff.on.ortg;
      if (key === "offOrtg") return p.onOff.off.ortg;
      if (key === "onDrtg") return p.onOff.on.drtg;
      if (key === "offDrtg") return p.onOff.off.drtg;
      if (key === "netDiff") return p.onOff.diff.netRtg;
      if (key === "paceOn") return p.onOff.on.pace;
      if (key === "paceOff") return p.onOff.off.pace;
      return 0;
    }).map(function (p) {
      var o = p.onOff;
      return "<tr data-player=\"" + p.slug + "\"><td class=\"left\">" + playerBtn(p) + "</td><td>" + n(o.on.min, 1) +
        "</td><td>" + n(o.on.ortg, 2) + "</td><td>" + n(o.off.ortg, 2) + "</td><td>" + n(o.on.drtg, 2) +
        "</td><td>" + n(o.off.drtg, 2) + "</td><td class=\"" + clsSigned(o.diff.netRtg) + "\">" + signed(o.diff.netRtg, 2) +
        "</td><td>" + n(o.on.pace, 2) + "</td><td>" + n(o.off.pace, 2) + "</td></tr>";
    }).join("");

    var tf = state.data.team.summary.teamFourFactors;
    var of = state.data.team.summary.oppFourFactors;
    function ffRow(label, a, b, oppKey) {
      return "<tr><td class=\"left\">" + metric(label) + "</td><td>" + pct(a) + "</td><td>" + pct(b) + "</td></tr>";
    }

    return (
      '<section class="panel' + (state.tab === "onoff" ? " is-on" : "") + '" id="panel-onoff" role="tabpanel">' +
      "<h2>On/Off ve Dört Faktör</h2>" +
      '<p class="hint">On, oyuncu sahadayken; Off, oyuncu dışarıdayken takım reytingidir. Net Rating farkı On eksi Off değeridir. Dört faktör: eFG%, TOV%, ORB%, FTr.</p>' +
      '<div class="table-wrap"><table><thead><tr>' + th("onoff", "name", "Oyuncu", true) + th("onoff", "onMin", "On MIN") +
      th("onoff", "onOrtg", "On ORtg") + th("onoff", "offOrtg", "Off ORtg") + th("onoff", "onDrtg", "On DRtg") +
      th("onoff", "offDrtg", "Off DRtg") + th("onoff", "netDiff", "Net fark") + th("onoff", "paceOn", "On Pace") +
      th("onoff", "paceOff", "Off Pace") + "</tr></thead><tbody>" + rows + "</tbody></table></div>" +
      '<div class="card" style="margin-top:1rem"><h3>Takım ve rakip ' + metric("Four Factors") + "</h3>" +
      '<div class="table-wrap"><table><thead><tr><th class="left">' + metric("Faktör") + "</th><th>Fenerbahçe</th><th>Rakip</th></tr></thead><tbody>" +
      ffRow("eFG%", tf.efgPct, of.efgPct) + ffRow("TOV%", tf.tovPct, of.tovPct) +
      ffRow("ORB%", tf.orbPct, of.orbPct) + ffRow("FTr", tf.ftr, of.ftr) +
      "</tbody></table></div></div></section>"
    );
  }

  function lineupPlayers(lineup) {
    return lineup.players.map(function (p) {
      return '<img class="mini" src="' + photo(p.slug) + '" alt="' + escapeHtml(p.name) + '" title="' + escapeHtml(p.name) + '">';
    }).join("");
  }

  function renderLineups() {
    var spec = sortState("lineup", "min", "desc");
    var list = state.data.lineups[state.lineupSize].filter(function (lu) {
      if (lu.min < Number(state.lineupMin)) return false;
      if (state.lineupPlayer && !lu.players.some(function (p) { return p.slug === state.lineupPlayer; })) return false;
      return true;
    });
    var rows = applySort(list, spec, function (lu, key) {
      if (key === "poss") return lu.possOff;
      return lu[key];
    }).map(function (lu) {
      var names = lu.players.map(function (p) { return p.name; }).join(", ");
      return "<tr><td class=\"left\"><div class=\"player-cell\"><span class=\"faces\">" + lineupPlayers(lu) +
        "</span><span>" + escapeHtml(names) + "</span></div></td><td>" + n(lu.min, 1) + "</td><td>" + ni(lu.possOff) +
        "</td><td>" + n(lu.ortg, 2) + "</td><td>" + n(lu.drtg, 2) + "</td><td class=\"" + clsSigned(lu.netRtg) + "\">" +
        signed(lu.netRtg, 2) + "</td><td class=\"" + clsSigned(lu.plusMinus) + "\">" + signed(lu.plusMinus, 0) +
        "</td><td>" + pct(lu.teamEfgPct) + "</td><td>" + pct(lu.oppEfgPct) + "</td></tr>";
    }).join("");

    var options = state.data.players.map(function (p) {
      return '<option value="' + p.slug + '">' + escapeHtml(p.name) + "</option>";
    }).join("");

    return (
      '<section class="panel' + (state.tab === "kadro" ? " is-on" : "") + '" id="panel-kadro" role="tabpanel">' +
      "<h2>2'li, 3'lü ve 5'li Kadrolar</h2>" +
      '<p class="hint">Kadrolar play-by-play üzerinden yeniden kuruldu. Ortalama sapma ' +
      n(state.data.meta.lineupReconstructionAccuracy.avgAbsDiffSeconds, 2) + " saniye.</p>" +
      '<div class="toolbar">' +
      '<button type="button" class="switch lineup-size" data-size="twoMan" aria-pressed="' + (state.lineupSize === "twoMan") + '">2\'li</button>' +
      '<button type="button" class="switch lineup-size" data-size="threeMan" aria-pressed="' + (state.lineupSize === "threeMan") + '">3\'lü</button>' +
      '<button type="button" class="switch lineup-size" data-size="fiveMan" aria-pressed="' + (state.lineupSize === "fiveMan") + '">5\'li</button>' +
      '<label>Min dakika <input id="lineup-min" type="number" min="0" step="1" value="' + state.lineupMin + '"></label>' +
      '<label>Oyuncu içerir <select id="lineup-player"><option value="">Tümü</option>' + options + "</select></label>" +
      '<span class="note">' + list.length + " kombinasyon</span></div>" +
      '<div class="table-wrap"><table><thead><tr><th class="left">Kadro</th>' + th("lineup", "min", "MIN") +
      th("lineup", "poss", "Poss") + th("lineup", "ortg", "ORtg") + th("lineup", "drtg", "DRtg") +
      th("lineup", "netRtg", "Net Rating") + th("lineup", "plusMinus", "+/-") +
      th("lineup", "teamEfgPct", "eFG%") + th("lineup", "oppEfgPct", "Opp eFG%") +
      "</tr></thead><tbody>" + (rows || '<tr><td class="left" colspan="9">Bu filtrede kadro yok.</td></tr>') +
      "</tbody></table></div></section>"
    );
  }

  function renderClutch() {
    var spec = sortState("clutch", "min", "desc");
    var rows = applySort(state.data.players, spec, function (p, key) {
      if (key === "name") return p.name;
      if (key === "gp") return p.clutch.games;
      return p.clutch[key];
    }).map(function (p) {
      var c = p.clutch;
      return "<tr data-player=\"" + p.slug + "\"><td class=\"left\">" + playerBtn(p) + "</td><td>" + ni(c.games) +
        "</td><td>" + n(c.min, 1) + "</td><td>" + ni(c.pts) + "</td><td>" + pct(c.fgPct) + "</td><td>" + pct(c.fg3Pct) +
        "</td><td>" + pct(c.ftPct) + "</td><td>" + pct(c.tsPct) + "</td><td>" + pct(c.usgPct) + "</td><td>" + ni(c.ast) +
        "</td><td>" + ni(c.tov) + "</td><td>" + ni(c.stl) + "</td><td>" + ni(c.blk) +
        "</td><td class=\"" + clsSigned(c.plusMinus) + "\">" + signed(c.plusMinus, 0) + "</td></tr>";
    }).join("");

    return (
      '<section class="panel' + (state.tab === "clutch" ? " is-on" : "") + '" id="panel-clutch" role="tabpanel">' +
      "<h2>Clutch: Son 2 Dakika ve Uzatmalar, fark 5 sayı veya daha az</h2>" +
      '<p class="hint">Clutch tanımı: 4. çeyreğin son 2 dakikası ve tüm uzatmalar, skor farkı 5 sayı veya daha az.</p>' +
      '<div class="table-wrap"><table><thead><tr>' + th("clutch", "name", "Oyuncu", true) + th("clutch", "gp", "GP") +
      th("clutch", "min", "MIN") + th("clutch", "pts", "PTS") + th("clutch", "fgPct", "FG%") + th("clutch", "fg3Pct", "3P%") +
      th("clutch", "ftPct", "FT%") + th("clutch", "tsPct", "TS%") + th("clutch", "usgPct", "USG%") +
      th("clutch", "ast", "AST") + th("clutch", "tov", "TOV") + th("clutch", "stl", "STL") + th("clutch", "blk", "BLK") +
      th("clutch", "plusMinus", "+/-") + "</tr></thead><tbody>" + rows + "</tbody></table></div></section>"
    );
  }

  function renderDefense() {
    var spec = sortState("def", "min", "desc");
    var rows = applySort(state.data.players, spec, function (p, key) {
      if (key === "name") return p.name;
      if (key === "min") return p.traditional.min;
      if (p.reboundingDefense[key] !== undefined) return p.reboundingDefense[key];
      if (key === "pf") return p.traditional.pf;
      if (key === "pfd") return p.traditional.pfd;
      if (key === "ato") return p.situational.ato.ppp;
      if (key === "sc") return p.situational.secondChance.pts;
      if (key === "pot") return p.situational.pointsOffTurnovers.pts;
      if (key === "q1") return p.quarters.Q1.plusMinus;
      if (key === "q2") return p.quarters.Q2.plusMinus;
      if (key === "q3") return p.quarters.Q3.plusMinus;
      if (key === "q4") return p.quarters.Q4.plusMinus;
      if (key === "ot") return p.quarters.OT.plusMinus;
      return 0;
    }).map(function (p) {
      var r = p.reboundingDefense;
      var s = p.situational;
      return "<tr data-player=\"" + p.slug + "\"><td class=\"left\">" + playerBtn(p) + "</td><td>" + pct(r.orbPct) +
        "</td><td>" + pct(r.drbPct) + "</td><td>" + pct(r.trbPct) + "</td><td>" + pct(r.stlPct) + "</td><td>" + pct(r.blkPct) +
        "</td><td>" + ni(p.traditional.pf) + "</td><td>" + ni(p.traditional.pfd) + "</td><td>" + ni(r.and1s) +
        "</td><td>" + n(s.ato.ppp, 3) + "</td><td>" + ni(s.secondChance.pts) + "</td><td>" + ni(s.pointsOffTurnovers.pts) +
        "</td><td class=\"" + clsSigned(p.quarters.Q1.plusMinus) + "\">" + signed(p.quarters.Q1.plusMinus, 0) +
        "</td><td class=\"" + clsSigned(p.quarters.Q2.plusMinus) + "\">" + signed(p.quarters.Q2.plusMinus, 0) +
        "</td><td class=\"" + clsSigned(p.quarters.Q3.plusMinus) + "\">" + signed(p.quarters.Q3.plusMinus, 0) +
        "</td><td class=\"" + clsSigned(p.quarters.Q4.plusMinus) + "\">" + signed(p.quarters.Q4.plusMinus, 0) +
        "</td><td class=\"" + clsSigned(p.quarters.OT.plusMinus) + "\">" + signed(p.quarters.OT.plusMinus, 0) + "</td></tr>";
    }).join("");

    var sit = state.data.team.situational;
    return (
      '<section class="panel' + (state.tab === "ribaund" ? " is-on" : "") + '" id="panel-ribaund" role="tabpanel">' +
      "<h2>Ribaund, Savunma, Faul ve Durumsal</h2>" +
      '<p class="hint">Takım ATO PPP ' + n(sit.ato.ppp, 3) + ", ikinci şans " + ni(sit.secondChance.pts) +
      " sayı, top kaybından " + ni(sit.pointsOffTurnovers.pts) + " sayı. Çeyrek sütunları oyuncu +/- değeridir.</p>" +
      '<div class="table-wrap"><table><thead><tr>' + th("def", "name", "Oyuncu", true) +
      th("def", "orbPct", "ORB%") + th("def", "drbPct", "DRB%") + th("def", "trbPct", "TRB%") +
      th("def", "stlPct", "STL%") + th("def", "blkPct", "BLK%") + th("def", "pf", "PF") + th("def", "pfd", "PFD") +
      th("def", "and1s", "And-1") + th("def", "ato", "ATO PPP") + th("def", "sc", "Second-Chance") +
      th("def", "pot", "Points off TOV") + th("def", "q1", "Q1") + th("def", "q2", "Q2") +
      th("def", "q3", "Q3") + th("def", "q4", "Q4") + th("def", "ot", "OT") +
      "</tr></thead><tbody>" + rows + "</tbody></table></div></section>"
    );
  }

  function collectShots(playerSlug) {
    var shots = [];
    state.data.players.forEach(function (p) {
      if (playerSlug && p.slug !== playerSlug) return;
      p.shots.forEach(function (s) {
        shots.push({ player: p, shot: s });
      });
    });
    return shots.filter(function (item) {
      if (state.shotResult === "make" && !item.shot.made) return false;
      if (state.shotResult === "miss" && item.shot.made) return false;
      if (state.shotZone !== "all" && item.shot.zone !== state.shotZone) return false;
      return true;
    });
  }

  function courtSvg(shots, svgId) {
    var marks = shots.map(function (item) {
      var s = item.shot;
      var color = s.made ? "#10B981" : "#F43F5E";
      var r = s.made ? 7 : 6;
      return '<circle cx="' + s.x + '" cy="' + (-s.y) + '" r="' + r + '" fill="' + color +
        '" fill-opacity="0.82" data-made="' + s.made + '"><title>' + escapeHtml(item.player.name) + " · " +
        (s.made ? "isabet" : "kaçan") + " · " + s.zone + " · " + s.pts + " sayı</title></circle>";
    }).join("");

    return (
      '<svg id="' + svgId + '" viewBox="-780 -1280 1560 1480" role="img" aria-label="FIBA yarı saha şut haritası">' +
      '<rect x="-750" y="-1242.5" width="1500" height="1400" fill="#111114" stroke="rgba(255,255,255,0.28)" stroke-width="4"/>' +
      '<path d="M -660 157.5 L -660 -141.5 A 675 675 0 0 1 660 -141.5 L 660 157.5" fill="none" stroke="rgba(255,255,255,0.28)" stroke-width="4"/>' +
      '<rect x="-245" y="-422.5" width="490" height="580" fill="none" stroke="rgba(255,255,255,0.28)" stroke-width="4"/>' +
      '<circle cx="0" cy="-422.5" r="180" fill="none" stroke="rgba(255,255,255,0.28)" stroke-width="4"/>' +
      '<path d="M -125 0 A 125 125 0 0 0 125 0" fill="none" stroke="rgba(255,255,255,0.28)" stroke-width="4"/>' +
      '<line x1="-90" y1="37.5" x2="90" y2="37.5" stroke="#FAFAFA" stroke-width="5"/>' +
      '<circle cx="0" cy="0" r="22.5" fill="none" stroke="#6366F1" stroke-width="4"/>' +
      '<path d="M -180 -1242.5 A 180 180 0 0 0 180 -1242.5" fill="none" stroke="rgba(255,255,255,0.28)" stroke-width="4"/>' +
      marks +
      "</svg>"
    );
  }

  function zoneSummary(shots) {
    var zones = { rim: { m: 0, a: 0 }, paint: { m: 0, a: 0 }, midRange: { m: 0, a: 0 }, three: { m: 0, a: 0 } };
    shots.forEach(function (item) {
      var z = zones[item.shot.zone] || zones.midRange;
      z.a += 1;
      if (item.shot.made) z.m += 1;
    });
    var labels = { rim: "Rim", paint: "Paint", midRange: "Mid-Range", three: "3P" };
    return Object.keys(zones).map(function (k) {
      var z = zones[k];
      var p = z.a ? (z.m / z.a) * 100 : 0;
      return '<div class="zone-row"><span>' + metric(labels[k]) + '</span><div class="bar"><i style="width:' + p +
        '%"></i></div><span>' + ni(z.m) + "/" + ni(z.a) + " · " + pct(p) + "</span></div>";
    }).join("");
  }

  function renderImpact() {
    var spec = sortState("impact", "pie", "desc");
    var rows = applySort(state.data.players, spec, function (p, key) {
      if (key === "name") return p.name;
      return p.composite[key];
    }).map(function (p) {
      var c = p.composite;
      return "<tr data-player=\"" + p.slug + "\"><td class=\"left\">" + playerBtn(p) + "</td><td>" + n(c.pie, 2) +
        "</td><td>" + n(c.avgGameScore, 2) + "</td><td>" + n(c.totalGameScore, 1) + "</td><td>" + signed(c.offRapm, 2) +
        "</td><td>" + signed(c.defRapm, 2) + "</td><td class=\"" + clsSigned(c.totalRapm) + "\">" + signed(c.totalRapm, 2) +
        "</td></tr>";
    }).join("");

    var options = state.data.players.map(function (p) {
      return '<option value="' + p.slug + '">' + escapeHtml(p.name) + "</option>";
    }).join("");
    var shots = collectShots(state.shotPlayer);
    var made = shots.filter(function (s) { return s.shot.made; }).length;

    return (
      '<section class="panel' + (state.tab === "etki" ? " is-on" : "") + '" id="panel-etki" role="tabpanel">' +
      "<h2>Bileşik Etki ve İnteraktif Şut Haritası</h2>" +
      '<p class="hint">PIE, oyuncunun takım olaylarındaki payını ölçer. Game Score tek maçlık kutu skor etkisini özetler. RAPM, ridge düzenlileştirmeli artı eksi modelidir (lambda=1500, 19 maç). Örneklem küçük olduğu için On/Off ve PIE ile birlikte okunmalıdır.</p>' +
      '<div class="table-wrap"><table><thead><tr>' + th("impact", "name", "Oyuncu", true) + th("impact", "pie", "PIE") +
      th("impact", "avgGameScore", "Ort. Game Score") + th("impact", "totalGameScore", "Toplam Game Score") +
      th("impact", "offRapm", "Off RAPM") + th("impact", "defRapm", "Def RAPM") + th("impact", "totalRapm", "RAPM") +
      "</tr></thead><tbody>" + rows + "</tbody></table></div>" +
      '<div class="card" style="margin-top:1rem"><h3>Şut haritası</h3>' +
      '<p class="note">Harita, resmi COORD_X ve COORD_Y değerleriyle ' + ni(state.data.meta.totalShotsTracked) +
      " şutu FIBA yarı sahasına yerleştirir. Filtre sonrası " + shots.length + " şut, " + made + " isabet.</p>" +
      '<div class="toolbar">' +
      '<label>Oyuncu <select id="shot-player"><option value="">Tüm takım</option>' + options + "</select></label>" +
      '<label>Sonuç <select id="shot-result"><option value="all">Tümü</option><option value="make">İsabet</option><option value="miss">Kaçan</option></select></label>' +
      '<label>Bölge <select id="shot-zone"><option value="all">Tümü</option><option value="rim">Rim</option><option value="paint">Paint</option><option value="midRange">Mid-Range</option><option value="three">3P</option></select></label>' +
      "</div>" +
      '<div class="court-layout"><div class="court-box">' + courtSvg(shots, "team-court") +
      '<div class="legend"><span><i class="dot" style="background:#10B981"></i>İsabet</span><span><i class="dot" style="background:#F43F5E"></i>Kaçan</span></div></div>' +
      '<div class="zone-list">' + zoneSummary(shots) + "</div></div></div></section>"
    );
  }

  function renderPanels() {
    if (window.BB) BB.hide();
    els.panels.innerHTML =
      renderOverview() + renderEfficiency() + renderPlaymaking() + renderOnOff() +
      renderLineups() + renderClutch() + renderDefense() + renderImpact();
    restoreControls();
  }

  function restoreControls() {
    var passer = document.getElementById("assist-passer");
    var scorer = document.getElementById("assist-scorer");
    var lineupPlayer = document.getElementById("lineup-player");
    var shotPlayer = document.getElementById("shot-player");
    var shotResult = document.getElementById("shot-result");
    var shotZone = document.getElementById("shot-zone");
    if (passer) passer.value = state.assistPasser;
    if (scorer) scorer.value = state.assistScorer;
    if (lineupPlayer) lineupPlayer.value = state.lineupPlayer;
    if (shotPlayer) shotPlayer.value = state.shotPlayer;
    if (shotResult) shotResult.value = state.shotResult;
    if (shotZone) shotZone.value = state.shotZone;
  }

  function openPlayer(slug) {
    var p = playerBySlug(slug);
    if (!p) return;
    var partners = state.data.assistNetwork.filter(function (e) {
      return e.passerSlug === slug || e.scorerSlug === slug;
    }).sort(function (a, b) { return b.pointsCreated - a.pointsCreated; }).slice(0, 6);
    var partnerHtml = partners.map(function (e) {
      var other = e.passerSlug === slug ? e.scorerName : e.passerName;
      var role = e.passerSlug === slug ? "bitirici" : "pasör";
      return "<li>" + escapeHtml(other) + " · " + role + " · " + ni(e.totalAssists) + " asist · " + ni(e.pointsCreated) + " sayı</li>";
    }).join("") || "<li>Asist bağlantısı yok.</li>";

    var prevPlayer = state.shotPlayer;
    var prevResult = state.shotResult;
    var prevZone = state.shotZone;
    state.shotPlayer = slug;
    state.shotResult = "all";
    state.shotZone = "all";
    var shots = collectShots(slug);
    state.shotPlayer = prevPlayer;
    state.shotResult = prevResult;
    state.shotZone = prevZone;

    els.drawer.hidden = false;
    els.backdrop.hidden = false;
    els.drawer.innerHTML =
      '<div class="drawer-head"><img src="' + photo(p.slug) + '" alt="' + escapeHtml(p.name) + '">' +
      '<div><h2 id="drawer-title">' + escapeHtml(p.name) + "</h2><p class=\"note\">#" + escapeHtml(p.jersey) +
      " · " + escapeHtml(positionTr(p.position)) + " · " + ni(p.heightCm) + " cm · " + escapeHtml(p.country) + "</p></div>" +
      '<button type="button" class="close" id="drawer-close">Kapat</button></div>' +
      '<div class="stat-pills">' +
      "<div><b>" + n(p.traditional.ppg, 1) + "</b><span>" + metric("PPG") + "</span></div>" +
      "<div><b>" + n(p.traditional.mpg, 1) + "</b><span>" + metric("MPG") + "</span></div>" +
      "<div><b>" + pct(p.efficiency.tsPct) + "</b><span>" + metric("TS%") + "</span></div>" +
      "<div><b>" + pct(p.efficiency.usgPct) + "</b><span>" + metric("USG%") + "</span></div>" +
      "<div><b>" + n(p.composite.pie, 2) + "</b><span>" + metric("PIE") + "</span></div>" +
      "<div><b>" + signed(p.composite.totalRapm, 2) + "</b><span>" + metric("RAPM") + "</span></div></div>" +
      "<h3>" + metric("On/Off") + "</h3><p>" + metric("On ORtg") + " " + n(p.onOff.on.ortg, 2) + ", " + metric("Off ORtg") + " " + n(p.onOff.off.ortg, 2) +
      ", " + metric("On DRtg") + " " + n(p.onOff.on.drtg, 2) + ", " + metric("Off DRtg") + " " + n(p.onOff.off.drtg, 2) +
      ", " + metric("Net fark") + " " + signed(p.onOff.diff.netRtg, 2) + ".</p>" +
      "<h3>" + metric("Clutch") + "</h3><p>" + ni(p.clutch.games) + " maç, " + n(p.clutch.min, 1) + " dk, " + ni(p.clutch.pts) +
      " sayı, " + metric("TS%") + " " + pct(p.clutch.tsPct) + ", " + metric("+/-") + " " + signed(p.clutch.plusMinus, 0) + ".</p>" +
      "<h3>Çeyrek " + metric("+/-") + "</h3>" + quarterBars(p.quarters) +
      "<h3>Asist ortakları</h3><ul>" + partnerHtml + "</ul>" +
      "<h3>Kişisel şut haritası</h3><div class=\"court-box\">" + courtSvg(shots, "player-court") + "</div>" +
      '<div class="zone-list" style="margin-top:0.7rem">' + zoneSummary(shots) + "</div>";
    document.getElementById("drawer-close").addEventListener("click", closePlayer);
  }

  function closePlayer() {
    els.drawer.hidden = true;
    els.backdrop.hidden = true;
    els.drawer.innerHTML = "";
  }

  function setTab(id) {
    state.tab = id;
    if (location.hash !== "#" + id) history.replaceState(null, "", "#" + id);
    renderTabs();
    renderPanels();
  }

  function onClick(ev) {
    var tab = ev.target.closest("[data-tab]");
    if (tab) {
      setTab(tab.getAttribute("data-tab"));
      return;
    }
    if (ev.target.closest(".metric-info")) return;
    var sortTh = ev.target.closest("th[data-table]");
    if (sortTh) {
      var table = sortTh.getAttribute("data-table");
      var key = sortTh.getAttribute("data-key");
      var spec = sortState(table, key);
      if (spec.key === key) spec.dir = spec.dir === "desc" ? "asc" : "desc";
      else {
        spec.key = key;
        spec.dir = key === "name" ? "asc" : "desc";
      }
      renderPanels();
      return;
    }
    var player = ev.target.closest("[data-player]");
    if (player && !ev.target.closest(".assist-card")) {
      openPlayer(player.getAttribute("data-player"));
      return;
    }
    if (ev.target.id === "toggle-per40") {
      state.per40 = !state.per40;
      renderPanels();
      return;
    }
    if (ev.target.id === "toggle-log") {
      state.gameLogOpen = !state.gameLogOpen;
      renderPanels();
      return;
    }
    var sizeBtn = ev.target.closest(".lineup-size");
    if (sizeBtn) {
      state.lineupSize = sizeBtn.getAttribute("data-size");
      renderPanels();
    }
  }

  function onChange(ev) {
    if (ev.target.id === "assist-passer") {
      state.assistPasser = ev.target.value;
      renderPanels();
    } else if (ev.target.id === "assist-scorer") {
      state.assistScorer = ev.target.value;
      renderPanels();
    } else if (ev.target.id === "lineup-min") {
      state.lineupMin = ev.target.value;
      renderPanels();
    } else if (ev.target.id === "lineup-player") {
      state.lineupPlayer = ev.target.value;
      renderPanels();
    } else if (ev.target.id === "shot-player") {
      state.shotPlayer = ev.target.value;
      renderPanels();
    } else if (ev.target.id === "shot-result") {
      state.shotResult = ev.target.value;
      renderPanels();
    } else if (ev.target.id === "shot-zone") {
      state.shotZone = ev.target.value;
      renderPanels();
    }
  }

  function bind() {
    document.addEventListener("click", onClick);
    document.addEventListener("change", onChange);
    document.addEventListener("input", function (ev) {
      if (ev.target.id === "lineup-min") onChange(ev);
    });
    els.backdrop.addEventListener("click", closePlayer);
    document.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape") closePlayer();
    });
  }

  function boot() {
    bind();
    var hash = (location.hash || "").replace("#", "");
    if (TABS.some(function (t) { return t.id === hash; })) state.tab = hash;
    fetch(DATA_URL).then(function (res) {
      if (!res.ok) throw new Error("data.json yüklenemedi");
      return res.json();
    }).then(function (data) {
      state.data = data;
      els.status.hidden = true;
      renderHero();
      renderTabs();
      renderPanels();
    }).catch(function (err) {
      els.status.textContent = "Veri yüklenemedi: " + err.message;
    });
    var lastScore = document.getElementById("last-game-score");
    if (lastScore) {
      fetch("/basketball/games/r20-panathinaikos/data.json").then(function (res) {
        return res.ok ? res.json() : null;
      }).then(function (game) {
        if (!game || !game.meta) return;
        lastScore.textContent = game.meta.scoreFb + "-" + game.meta.scoreOpp;
      }).catch(function () {});
    }
  }

  boot();
})();
