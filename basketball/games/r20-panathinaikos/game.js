(function () {
  "use strict";

  var DATA_URL = "/basketball/games/r20-panathinaikos/data.json";
  var PHOTO_BASE = "/basketball/players/";

  var els = {
    status: document.getElementById("status"),
    app: document.getElementById("app"),
    heroKpis: document.getElementById("hero-kpis"),
    heroLede: document.getElementById("hero-lede"),
    heroTitle: document.getElementById("hero-title"),
    heroEyebrow: document.getElementById("hero-eyebrow"),
    scoreboard: document.getElementById("scoreboard")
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
  function clsDelta(value, direction) {
    var num = Number(value) || 0;
    if (!num) return "";
    if (direction === "lower") return num < 0 ? "pos" : "neg";
    if (direction === "higher") return num > 0 ? "pos" : "neg";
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
    return window.BB ? BB.label(text, key || text) : escapeHtml(text);
  }
  function metricHead(text, key) {
    return window.BB ? BB.head(text, key || text) : escapeHtml(text);
  }
  function kpi(label, value, key) {
    return '<div class="kpi"><b>' + value + "</b><span>" + metric(label, key || label) + "</span></div>";
  }
  function rankText(row) {
    if (!row || row.rank == null) return "";
    return row.rank + "/" + row.of;
  }
  function valueOf(row) {
    var suf = row.suffix || "";
    var digits = row.digits == null ? 1 : row.digits;
    return n(row.game, digits) + suf;
  }
  function seasonOf(row) {
    var suf = row.suffix || "";
    var digits = row.digits == null ? 1 : row.digits;
    return n(row.season, digits) + suf;
  }

  function renderHero(d) {
    var m = d.meta;
    var live = m.status.live;
    els.heroEyebrow.textContent = "EuroLeague · " + m.round + ". hafta · " + m.venueLabel;
    els.heroTitle.textContent = m.team + " - " + m.opponentShort;
    var windowNote = m.window === "firstHalf"
      ? " Karşılaştırma, önceki 19 maçın ilk yarı kesitiyle yapılır."
      : " Karşılaştırma, önceki 19 maçın tamamlanmış kesitiyle yapılır.";
    els.heroLede.textContent =
      m.dateLabel + " · " + m.opponent + ". " + m.status.badge + "." + windowNote;
    els.scoreboard.innerHTML =
      '<div class="score-main"><strong>' + ni(m.scoreFb) + "-" + ni(m.scoreOpp) + "</strong>" +
      '<span class="status-badge ' + escapeHtml(m.status.code) + '">' + escapeHtml(m.status.badge) + "</span></div>" +
      '<p class="note">' + escapeHtml(m.dateLabel) + " · " + escapeHtml(m.venueLabel) +
      (m.attendance ? " · " + escapeHtml(String(m.attendance)) + " seyirci" : "") + "</p>";
    var ortg = d.comparisons.find(function (c) { return c.key === "ortg"; }) || {};
    var drtg = d.comparisons.find(function (c) { return c.key === "drtg"; }) || {};
    var pace = d.comparisons.find(function (c) { return c.key === "pace"; }) || {};
    var efg = d.comparisons.find(function (c) { return c.key === "efgPct"; }) || {};
    els.heroKpis.innerHTML = [
      kpi("Skor", ni(m.scoreFb) + "-" + ni(m.scoreOpp), "Sayı"),
      kpi("Derece", (m.record && m.record.label) || "-", "Derece"),
      kpi("ORtg", n(d.rates.ortg, 1), "ORtg"),
      kpi("DRtg", n(d.rates.drtg, 1), "DRtg"),
      kpi("Pace", n(d.rates.pace, 1), "Pace"),
      kpi("eFG%", pct(d.rates.efgPct), "eFG%")
    ].join("");
    if (live) {
      els.heroLede.textContent += " Maç bitince aynı sayfa maç sonu verisiyle güncellenir.";
    }
  }

  function insightSection(d) {
    var items = (d.insights || []).map(function (t) {
      return "<li>" + escapeHtml(t) + "</li>";
    }).join("");
    return '<section class="section" id="farklar"><h2>Bu maçta neler farklıydı?</h2>' +
      '<p class="hint">Maddeler, bu maçın önceki 19 maç ortalamasından en çok ayrıldığı ölçülerdir. Yalnızca hesaplanan farklar yazılır.</p>' +
      '<div class="card"><ul class="insight-list">' + items + "</ul></div></section>";
  }

  function comparisonTable(d) {
    var rows = d.comparisons.map(function (c) {
      return "<tr><td class=\"left\">" + metric(c.label, c.label) + "</td><td>" + valueOf(c) +
        "</td><td>" + seasonOf(c) + '</td><td class="' + clsDelta(c.delta, c.direction) + '">' +
        signed(c.delta, c.digits) + (c.suffix || "") + "</td><td>" + rankText(c) +
        "</td><td>" + n(c.percentile, 1) + "</td></tr>";
    }).join("");
    return '<section class="section" id="karsilastirma"><h2>Maç ve sezon karşılaştırması</h2>' +
      '<p class="hint">Sıra, 20 maç içindeki yerdir. 1 en iyi veya en yüksek değerdir. Yüzdelik, bu maçtan daha kötü kalan maçların payıdır.</p>' +
      '<div class="table-wrap"><table><thead><tr>' +
      "<th class=\"left\">" + metricHead("Ölçü", "Faktör") + "</th>" +
      "<th>" + metricHead("Bu maç", "Bu maç") + "</th>" +
      "<th>" + metricHead("Sezon", "Sezon") + "</th>" +
      "<th>" + metricHead("Fark", "Delta") + "</th>" +
      "<th>" + metricHead("Sıra", "Sıra") + "</th>" +
      "<th>" + metricHead("Yüzdelik", "Yüzdelik") + "</th>" +
      "</tr></thead><tbody>" + rows + "</tbody></table></div></section>";
  }

  function factorBars(title, rows) {
    var html = rows.map(function (c) {
      var max = Math.max(Math.abs(c.game), Math.abs(c.season), 1);
      return '<div class="factor-row"><span>' + metric(c.label, c.key.indexOf("opp") === 0 ? "Rakip " + c.label : c.label) +
        '</span><div class="factor-tracks"><div class="bar"><i style="width:' + (Math.abs(c.game) / max * 100) +
        '%"></i></div><div class="bar season"><i style="width:' + (Math.abs(c.season) / max * 100) +
        '%"></i></div></div><strong>' + valueOf(c) + '</strong><span class="muted">' + seasonOf(c) +
        '</span><span class="' + clsDelta(c.delta, c.direction) + '">' + signed(c.delta, 1) +
        (c.suffix || "") + "</span></div>";
    }).join("");
    return '<div class="card"><h3>' + title + "</h3>" +
      '<p class="note">İndigo çubuk bu maç, soluk çubuk sezon ortalamasıdır.</p>' + html + "</div>";
  }

  function fourFactors(d) {
    return '<section class="section" id="dort-faktor"><h2>' + metric("Dört faktör", "Four Factors") +
      "</h2><p class=\"hint\">Takım ve rakip için eFG%, TOV%, ORB% ve serbest atış oranı. Çubuklar bu maçı sezon ortalamasıyla yan yana koyar.</p>" +
      '<div class="grid-2">' + factorBars("Fenerbahçe Tarfin", d.fourFactors.team) +
      factorBars("Rakip", d.fourFactors.opp) + "</div></section>";
  }

  function startersSection(d) {
    var today = d.starters.map(function (p) {
      return '<div class="person"><img src="' + photo(p.slug) + '" alt="' + escapeHtml(p.name) +
        '"><div><b>' + escapeHtml(p.name) + "</b><span>İlk beş</span></div></div>";
    }).join("");
    var abs = (d.roster.absent || []).map(function (p) {
      return '<div class="person"><img src="' + photo(p.slug) + '" alt="' + escapeHtml(p.name) +
        '"><div><b>' + escapeHtml(p.name) + "</b><span>kadroda yok</span></div></div>";
    }).join("");
    var dnp = (d.roster.dnp || []).map(function (p) {
      return '<div class="person"><img src="' + photo(p.slug) + '" alt="' + escapeHtml(p.name) +
        '"><div><b>' + escapeHtml(p.name) + "</b><span>DNP</span></div></div>";
    }).join("");
    var freq = d.lineupFrequency.map(function (lu) {
      return "<tr" + (lu.sameAsToday ? ' class="is-today"' : "") + "><td class=\"left\">" +
        escapeHtml(lu.names.join(", ")) + "</td><td>" + ni(lu.count) + "</td><td>" +
        (lu.sameAsToday ? "Bu maç" : "") + "</td></tr>";
    }).join("");
    var games = d.lineups.map(function (g) {
      var names = g.starters.map(function (p) { return p.name; }).join(", ");
      return "<tr" + (g.current ? ' class="is-today"' : "") + "><td>" + ni(g.round) +
        "</td><td class=\"left\">" + escapeHtml(g.opponent) + "</td><td>" + escapeHtml(g.score) +
        "</td><td class=\"left\">" + escapeHtml(names) + "</td><td>" +
        (g.sameAsToday ? "Aynı beş" : "") + "</td></tr>";
    }).join("");
    return '<section class="section" id="ilk-bes"><h2>İlk beş karşılaştırması</h2>' +
      '<p class="hint">Bugünün ilk beşi ve sezonun 20 maçındaki başlangıç kadroları. Aynı beşin kaç kez başladığı ayrıca sayılır.</p>' +
      '<div class="card"><h3>Bu maçın ilk beşi</h3><div class="people">' + today + "</div></div>" +
      '<div class="grid-2" style="margin-top:1rem"><div class="card"><h3>Kadro notları</h3><div class="people">' +
      abs + dnp + "</div></div>" +
      '<div class="card"><h3>İlk beş sıklığı</h3><div class="table-wrap"><table class="mini-table"><thead><tr>' +
      "<th class=\"left\">" + metricHead("İlk beş", "İlk beş") + "</th><th>" + metricHead("Maç", "GP") +
      "</th><th></th></tr></thead><tbody>" + freq + "</tbody></table></div></div></div>" +
      '<div class="card" style="margin-top:1rem"><h3>20 maçın ilk beşleri</h3><div class="table-wrap"><table><thead><tr>' +
      "<th>" + metricHead("Hafta", "Hafta") + "</th><th class=\"left\">Rakip</th><th>Skor</th>" +
      "<th class=\"left\">" + metricHead("İlk beş", "İlk beş") + "</th><th></th>" +
      "</tr></thead><tbody>" + games + "</tbody></table></div></div></section>";
  }

  function splitsSection(d) {
    function block(title, row, ptsKey) {
      return '<div class="card"><h3>' + title + "</h3>" +
        '<div class="stat-pills">' +
        "<div><b>" + n(row.game.min, 1) + "</b><span>" + metric("Dakika", "MIN") + "</span></div>" +
        "<div><b>" + ni(row.game.pts) + "</b><span>" + metric("Sayı", "PTS") + "</span></div>" +
        '<div><b class="' + clsSigned(row.game.plusMinus) + '">' + signed(row.game.plusMinus, 1) +
        "</b><span>" + metric("+/-") + "</span></div></div>" +
        "<p>Sezon ortalaması: " + n(row.season.min, 1) + " dk, " + n(row.season.pts, 1) +
        " sayı, +/- " + signed(row.season.plusMinus, 1) + ".</p>" +
        "<p>Fark: " + signed(row.delta.min, 1) + " dk, " + signed(row.delta.pts, 1) +
        " sayı, +/- " + signed(row.delta.plusMinus, 1) + ". Sayı sırası " +
        row.rankPts.rank + "/" + row.rankPts.of + ".</p></div>";
    }
    return '<section class="section" id="rotasyon"><h2>İlk beş ve bench ayrımı</h2>' +
      '<p class="hint">İlk beş, maça başlayan beş oyuncudur. Yedekler, sonradan giren oyunculardır. +/- oyuncu artı eksilerinin ortalamasıdır.</p>' +
      '<div class="grid-2">' + block("İlk beş", d.splits.starters, "starterPts") +
      block("Yedekler", d.splits.bench, "benchPts") + "</div></section>";
  }

  function playersSection(d) {
    var liveHalf = d.meta.window === "firstHalf";
    var rows = d.players.map(function (p) {
      var g = p.game;
      var base = liveHalf ? p.windowSeason : p.season;
      var name = '<span class="player-cell"><img src="' + photo(p.slug) + '" alt="' +
        escapeHtml(p.name) + '"><span>' + escapeHtml(p.name) +
        (g.starter ? " · İlk beş" : "") + (g.dnp ? " · DNP" : "") + "</span></span>";
      return "<tr><td class=\"left\">" + name + "</td><td>" + escapeHtml(g.minLabel) +
        "</td><td>" + n(base.min, 1) + "</td><td>" + ni(g.pts) + "</td><td>" + n(p.season.pts, 1) +
        "</td><td>" + pct(g.tsPct) + "</td><td>" + pct(p.season.tsPct) +
        "</td><td>" + pct(g.usgPct) + "</td><td>" + pct(p.season.usgPct) +
        '</td><td class="' + clsSigned(g.plusMinus) + '">' + signed(g.plusMinus, 0) +
        "</td><td>" + signed(p.season.plusMinus, 1) +
        '</td><td class="' + clsDelta(p.delta.pts, "higher") + '">' + signed(p.delta.pts, 1) +
        "</td></tr>";
    }).join("");
    var hint = liveHalf
      ? "Dakika ve sayı farkı, oyuncunun önceki maçlardaki ilk yarı ortalamasına göredir. TS%, USG% ve sezon sütunları tam maç ortalamasıdır."
      : "Sezon sütunları, oyuncunun önceki maçlardaki maç başı ortalamasıdır. Fark, bu maç eksi sezon ortalamasıdır.";
    return '<section class="section" id="oyuncular"><h2>Oyuncu tablosu</h2><p class="hint">' + hint +
      '</p><div class="table-wrap"><table><thead><tr>' +
      "<th class=\"left\">Oyuncu</th>" +
      "<th>" + metricHead("MIN", "MIN") + "</th>" +
      "<th>" + metricHead(liveHalf ? "İlk yarı MIN" : "Sezon MIN", "MIN") + "</th>" +
      "<th>" + metricHead("PTS", "PTS") + "</th>" +
      "<th>" + metricHead("Sezon PTS", "PPG") + "</th>" +
      "<th>" + metricHead("TS%", "TS%") + "</th>" +
      "<th>" + metricHead("Sezon TS%", "TS%") + "</th>" +
      "<th>" + metricHead("USG%", "USG%") + "</th>" +
      "<th>" + metricHead("Sezon USG%", "USG%") + "</th>" +
      "<th>" + metricHead("+/-", "+/-") + "</th>" +
      "<th>" + metricHead("Sezon +/-", "+/-") + "</th>" +
      "<th>" + metricHead("Fark", "Delta") + "</th>" +
      "</tr></thead><tbody>" + rows + "</tbody></table></div></section>";
  }

  function quartersSection(d) {
    var rows = d.quarters.map(function (q) {
      if (!q.played) {
        return "<tr><td class=\"left\">" + q.q + "</td><td colspan=\"7\" class=\"muted left\">Henüz oynanmadı. Sezon ortalaması " +
          n(q.seasonFb, 1) + "-" + n(q.seasonOpp, 1) + ".</td></tr>";
      }
      return "<tr><td class=\"left\">" + metric(q.q, q.q) + "</td><td>" + ni(q.fb) + "</td><td>" +
        n(q.seasonFb, 1) + '</td><td class="' + clsDelta(q.deltaFb, "higher") + '">' + signed(q.deltaFb, 1) +
        "</td><td>" + ni(q.opp) + "</td><td>" + n(q.seasonOpp, 1) +
        '</td><td class="' + clsDelta(q.deltaOpp, "lower") + '">' + signed(q.deltaOpp, 1) +
        "</td><td>" + (q.rankFb ? q.rankFb.rank + "/20" : "") + "</td></tr>";
    }).join("");
    return '<section class="section" id="ceyrek"><h2>Çeyrek çeyrek skor</h2>' +
      '<p class="hint">Her çeyrek, önceki 19 maçın aynı çeyrek ortalamasıyla karşılaştırılır.</p>' +
      '<div class="table-wrap"><table><thead><tr>' +
      "<th class=\"left\">Çeyrek</th>" +
      "<th>" + metricHead("FB", "Sayı") + "</th>" +
      "<th>" + metricHead("Sezon FB", "Sezon") + "</th>" +
      "<th>" + metricHead("Fark", "Delta") + "</th>" +
      "<th>" + metricHead("Rakip", "Rakip sayı") + "</th>" +
      "<th>" + metricHead("Sezon rakip", "Sezon") + "</th>" +
      "<th>" + metricHead("Fark", "Delta") + "</th>" +
      "<th>" + metricHead("Sıra", "Sıra") + "</th>" +
      "</tr></thead><tbody>" + rows + "</tbody></table></div></section>";
  }

  function courtSvg(shots) {
    var marks = shots.map(function (s) {
      var color = s.made ? "#10B981" : "#F43F5E";
      var r = s.made ? 7 : 6;
      return '<circle cx="' + s.x + '" cy="' + (-s.y) + '" r="' + r + '" fill="' + color +
        '" fill-opacity="0.82"><title>' + escapeHtml(s.player) + " · " +
        (s.made ? "isabet" : "kaçan") + " · " + s.zone + "</title></circle>";
    }).join("");
    return (
      '<svg viewBox="-780 -1280 1560 1480" role="img" aria-label="Bu maçın şut haritası">' +
      '<rect x="-750" y="-1242.5" width="1500" height="1400" fill="#111114" stroke="rgba(255,255,255,0.28)" stroke-width="4"/>' +
      '<path d="M -660 157.5 L -660 -141.5 A 675 675 0 0 1 660 -141.5 L 660 157.5" fill="none" stroke="rgba(255,255,255,0.28)" stroke-width="4"/>' +
      '<rect x="-245" y="-422.5" width="490" height="580" fill="none" stroke="rgba(255,255,255,0.28)" stroke-width="4"/>' +
      '<circle cx="0" cy="-422.5" r="180" fill="none" stroke="rgba(255,255,255,0.28)" stroke-width="4"/>' +
      '<path d="M -125 0 A 125 125 0 0 0 125 0" fill="none" stroke="rgba(255,255,255,0.28)" stroke-width="4"/>' +
      '<line x1="-90" y1="37.5" x2="90" y2="37.5" stroke="#FAFAFA" stroke-width="5"/>' +
      '<circle cx="0" cy="0" r="22.5" fill="none" stroke="#6366F1" stroke-width="4"/>' +
      marks + "</svg>"
    );
  }

  function shotsSection(d) {
    var zones = d.zones.map(function (z) {
      return '<div class="zone-row"><span>' + metric(z.label, z.label) +
        '</span><div class="bar"><i style="width:' + z.game.fgPct + '%"></i></div><span>' +
        ni(z.game.fgm) + "/" + ni(z.game.fga) + " · " + pct(z.game.fgPct) +
        ' · sezon ' + pct(z.season.fgPct) +
        ' · <span class="' + clsDelta(z.deltaFgPct, "higher") + '">' + signed(z.deltaFgPct, 1) +
        "%</span></span></div>";
    }).join("");
    return '<section class="section" id="sut"><h2>Şut haritası ve bölge dağılımı</h2>' +
      '<p class="hint">Solda bu maçın şut koordinatları, sağda sezon bölge isabeti ve farkı vardır. Yeşil isabet, gül kaçan şuttur.</p>' +
      '<div class="court-layout"><div class="court-box">' + courtSvg(d.shots) +
      '<div class="legend"><span><i class="dot" style="background:#10B981"></i>İsabet</span>' +
      '<span><i class="dot" style="background:#F43F5E"></i>Kaçan</span></div></div>' +
      '<div class="card"><h3>Bölge ' + metric("FG%", "FG%") + '</h3><div class="zone-list">' +
      zones + "</div></div></div></section>";
  }

  function timelineSvg(points) {
    if (!points.length) return "<p class=\"note\">Skor akışı için yeterli olay yok.</p>";
    var w = 720, h = 240, pad = 28;
    var maxT = Math.max.apply(null, points.map(function (p) { return p.t; })) || 1;
    var maxS = Math.max.apply(null, points.map(function (p) { return Math.max(p.fb, p.opp); })) || 1;
    function x(t) { return pad + (t / maxT) * (w - pad * 2); }
    function y(s) { return h - pad - (s / maxS) * (h - pad * 2); }
    var fb = points.map(function (p, i) { return (i ? "L" : "M") + x(p.t) + " " + y(p.fb); }).join(" ");
    var opp = points.map(function (p, i) { return (i ? "L" : "M") + x(p.t) + " " + y(p.opp); }).join(" ");
    return '<svg viewBox="0 0 ' + w + " " + h + '" role="img" aria-label="Skor akışı">' +
      '<path d="' + fb + '" fill="none" stroke="#6366F1" stroke-width="2.5"/>' +
      '<path d="' + opp + '" fill="none" stroke="#F43F5E" stroke-width="2.5"/>' +
      "</svg>";
  }

  function timelineSection(d) {
    var runs = (d.runs || []).map(function (r) {
      return '<div class="run' + (r.side === "OPP" ? " bad" : "") + '"><b>' +
        escapeHtml(r.team) + " " + ni(r.pts) + "-0 seri</b><p class=\"note\">" +
        escapeHtml(r.fromScore) + " skorundan " + escapeHtml(r.toScore) + " skoruna, " +
        escapeHtml(r.q) + " " + escapeHtml(r.clock || "") + ".</p></div>";
    }).join("") || '<p class="note">6 sayı ve üzeri seri yok.</p>';
    return '<section class="section" id="akis"><h2>Skor ve seri akışı</h2>' +
      '<p class="hint">Çizgi, play-by-play skorunu zaman içinde gösterir. İndigo Fenerbahçe, gül rakiptir.</p>' +
      '<div class="grid-2"><div class="flow-box">' + timelineSvg(d.timeline) +
      '<div class="legend"><span><i class="dot" style="background:#6366F1"></i>Fenerbahçe</span>' +
      '<span><i class="dot" style="background:#F43F5E"></i>Rakip</span></div></div>' +
      '<div class="card"><h3>Seriler</h3>' + runs + "</div></div></section>";
  }

  function render(d) {
    renderHero(d);
    els.app.innerHTML =
      insightSection(d) +
      comparisonTable(d) +
      startersSection(d) +
      fourFactors(d) +
      splitsSection(d) +
      playersSection(d) +
      quartersSection(d) +
      shotsSection(d) +
      timelineSection(d);
  }

  fetch(DATA_URL).then(function (res) {
    if (!res.ok) throw new Error("data.json yüklenemedi");
    return res.json();
  }).then(function (data) {
    els.status.hidden = true;
    render(data);
  }).catch(function (err) {
    els.status.textContent = "Veri yüklenemedi: " + err.message;
  });
})();
